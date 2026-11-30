"""本比較D の共通処理: 凍結の照合、予算の門、配置・ペルソナの読み込み。設定: doc/research/eval_v2/D_settings.json

予算: doc/research/eval_v2/budget_D.json の approved_additional_usd が null の間は、実APIを始めない（利用者だけが書き換える）。
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import apply_api_profile, ledger_path, load_config      # noqa: E402
from plaza_backend.llm_client import Ledger                                        # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BACK = ROOT / "python-backend"
EV = ROOT / "doc" / "research" / "eval_v2"
SETTINGS, BUDGET, FREEZE = EV / "D_settings.json", EV / "budget_D.json", EV / "freeze_v12.json"


def settings():
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prompt_hashes():
    from plaza_backend import llm_interpreter, persona, selectors
    h = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()
    return {**{k: h(v) for k, v in llm_interpreter.PROMPTS.items()}, "hist-select-v1": h(selectors.SYSTEM_PROMPT),
            "persona-prompt-v1": h(persona.SYSTEM)}


def frozen_files():
    """凍結の対象（規則・設定・プロンプトを含むコード・D のランナーと指標・入力データ）。結果や文書の本文は含めない。"""
    fs = sorted((BACK / "plaza_backend").glob("*.py"))
    fs += [BACK / "run_server.py", BACK / "config" / "catalog.json", BACK / "config" / "frozen" / "config_v12_2026-11-26.json"]
    fs += [BACK / "analysis" / n for n in ("d_common.py", "run_D1.py", "run_D2.py", "summarize_D.py", "dialogue_metrics.py", "p3_metric.py",
                                          "persona_experiment.py", "b_llm_comparison.py", "b_comparison.py")]
    fs += [BACK / "personas" / n for n in ("personas_v2.json", "personas_eval_v2.json")]
    fs += [EV / "layouts_eval_v2.json", SETTINGS, EV / "plan_D_fixed_2026-11-26.md"]
    fs += sorted((ROOT / "unity-client/Assets/Plaza/Scripts").glob("*.cs"))
    return fs


def check_freeze():
    """(一致したか, 違いの一覧)。凍結後に1つでも変わっていたら実行しない。"""
    fz = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = {str(p.relative_to(ROOT)): sha(p) for p in frozen_files()}
    diff = [k for k in sorted(set(now) | set(fz["files"])) if now.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k, v in prompt_hashes().items() if fz["prompts"].get(k) != v]
    return not diff, diff, fz["freeze_id"]


def load_frozen_config():
    s = settings()
    cfg = load_config(BACK / s["config"])
    cfg["llm"]["prompt_version"] = s["prompt_version"]
    return cfg


def open_run(part, run_id, approve_usd):
    """実APIの開始条件をすべて確かめ、予算を絞った設定を返す。満たさなければ終了する。"""
    s = settings()
    ok, diff, fid = check_freeze()
    if not ok:
        sys.exit("凍結した版と違うため開始しない: " + ", ".join(diff[:10]))
    b = json.loads(BUDGET.read_text(encoding="utf-8"))
    if not b.get("approved_additional_usd"):
        sys.exit("budget_D.json が未承認（approved_additional_usd が null）のため開始しない")
    if not approve_usd:
        sys.exit("--approve-cost-usd が無いため開始しない")
    if part in s["human_checks"]["required_for"] and not b.get("human_checks_done"):
        sys.exit("人手の確認（ペルソナ本文）が未完了のため開始しない: budget_D.json の human_checks_done")
    cfg = apply_api_profile(load_frozen_config(), s["profile"], run_id=run_id)
    used = Ledger(ledger_path(cfg), cfg["api"]).totals()["cost_usd"]
    total_cap = b["ledger_at_approval_usd"] + b["approved_additional_usd"]
    cfg["api"]["budget_usd_total"] = min(total_cap, used + approve_usd)
    return cfg, {"freeze_id": fid, "part": part, "used_before_usd": used, "total_cap_usd": total_cap,
                 "run_cap_usd": cfg["api"]["budget_usd_total"], "prompts": prompt_hashes()}


def eval_layouts(ids=None):
    d = json.loads((EV / "layouts_eval_v2.json").read_text(encoding="utf-8"))
    return [l for l in d["layouts"] if ids is None or l["layout_id"] in ids]


def dev_layouts():
    from b_comparison import layouts
    return layouts()


def run_records(cfg, run_id):
    return [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == run_id]


def api_summary(cfg, run_id):
    recs = run_records(cfg, run_id)
    return {"calls": len(recs), "errors": sum(1 for x in recs if x.get("status") != "ok"),
            "cost_usd": round(sum((x.get("cost_usd") or 0) for x in recs), 6),
            "cost_reserved_usd": round(sum((x.get("cost_reserved_usd") or 0) for x in recs), 6),
            "by_role": {r: round(sum((x.get("cost_usd") or 0) for x in recs if x.get("role") == r), 6) for r in sorted({x.get("role") for x in recs})}}


def mock_history_config(cfg):
    c = copy.deepcopy(cfg)
    c["history_llm"].update(provider="mock_first", model="mock", allow_mock=True)
    return c


def write_csv(path, rows):
    import csv
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
