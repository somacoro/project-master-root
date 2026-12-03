"""次版 v15-dev の費用見積もり（無料）。版: nextver-estimate-v1

- 単価の根拠: 台帳の C2・C3（dist-C2-t0・dist-C3-t1）の実測（役割・目的ごとの平均の入力・出力トークン、推定入力に対する実入力の比）。
- 入力の大きさ: 新しいプロンプト（interp-prompt-v6・sel-ab-v1）の実際の本文を、偽の固定履歴の診断の出力（snapshots）と同じ関数で組み立てて測る。
- 呼び出し数: 開発診断は事例ファイル（再構成で解釈する利用者発話の数・事例×条件×反復）。未見本評価は計画の数（下の PLAN_UNSEEN）。
- 保守的な必要量 = 期待値 × margin ＋ 再試行の予備。どれも承認前の見積もりで、請求額ではない。
"""
import argparse
import json
import math
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config      # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens                # noqa: E402

VERSION = "nextver-estimate-v1"
RUNS = ("dist-C2-t0", "dist-C3-t1")
# 未見本評価の計画（doc/research/nextver_v15/unseen_eval_plan.md と同じ数。結果を見る前に固定する案）
PLAN_UNSEEN = {"personas": 8, "layouts": 3, "tasks": 2, "fixed_history_source_condition": "N（好み利用なし。A・B と独立に履歴を作る）",
               "fixed_history_conditions": 3, "fixed_history_repeats": 2, "interactive_conditions": 2, "interactive_trials": 2,
               "c0_like_check_dialogs": 8, "dev_pilot_dialogs": 0}


def measured(cfg):
    led = Ledger(ledger_path(cfg), cfg["api"])
    g = defaultdict(list)
    for r in led.records():
        if r.get("run_id") in RUNS and r.get("status") == "ok":
            g[(r["role"], r.get("purpose"))].append(r)
    out = {}
    for (role, purpose), v in g.items():
        n = len(v)
        f = lambda k: sum(x.get(k) or 0 for x in v) / n
        out[f"{role}:{purpose}"] = {"n": n, "usd": f("cost_usd"), "prompt_tokens": f("prompt_tokens"), "completion_tokens": f("completion_tokens"),
                                    "est_input_tokens": f("est_input_tokens"), "ratio_actual_to_est": f("prompt_tokens") / f("est_input_tokens"),
                                    "max_completion_tokens": max(x["completion_tokens"] for x in v)}
    # 対話あたり（条件別）: 報告の費用 / 対話数
    per_dialog = {}
    for run in RUNS:
        rep = json.loads((BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / run / "report_v3" / "report.json").read_text(encoding="utf-8"))
        for c, b in rep["by_condition"].items():
            per_dialog.setdefault(c, []).append(b["aux_cost_usd"] / 18)
    out["per_dialog_usd"] = {c: sum(v) / len(v) for c, v in per_dialog.items()}
    return out


def price(cfg, model="gpt-6.2-sol"):
    return cfg["api"]["pricing_per_1m"][model]


def payload_tokens(snapshots_path, cases_path, cfg):
    """偽の診断の snapshots から、A・B・D の本文の推定入力トークン（台帳と同じ推定式）を測る。"""
    from plaza_backend.nextver import selector as SEL
    import nextver_fixed_history as FH
    snaps = json.loads(Path(snapshots_path).read_text(encoding="utf-8"))
    cases = {c["case_id"]: c for c in json.loads(Path(cases_path).read_text(encoding="utf-8"))["cases"]}
    est = defaultdict(list)
    for cid, s in snaps.items():
        common = s.get("common")
        if common is None:
            continue
        for name, st in (("A", None), ("B", s["state"]), ("D", FH.oracle_state(cases[cid], s["ctx"]))):
            msgs = [{"role": "system", "content": SEL.SYSTEM_PROMPT_AB},
                    {"role": "user", "content": json.dumps(SEL.build_user(common, st), ensure_ascii=False)}]
            est[name].append(estimate_tokens({"messages": msgs}, cfg["api"]["bytes_per_token_estimate"]))
    return {k: sum(v) / len(v) for k, v in est.items() if v}


def interp_ratio(cfg):
    """v6 と v5 の解釈器の本文の大きさの比（同じ発話・配置で組み立てる）。"""
    from plaza_backend.llm_interpreter import LLMInterpreter
    from plaza_backend.nextver.interpreter import LLMInterpreterV6
    from plaza_backend.nextver.session import apply_profile_v15
    from plaza_backend.config import apply_api_profile
    scene = json.loads((BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "dist-C2-t0" / "sessions" /
                        "R1__sim-303-0__history_llm__t0" / "initial_scene.json").read_text(encoding="utf-8"))
    c5 = apply_api_profile(load_config(), "evaluation_sol")
    c5["llm"]["prompt_version"] = "interp-prompt-v5"
    c6 = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol")
    u = "木の幹から3〜4mくらいが普段からの好みで、ほかのベンチも同じです。この案はまだ10.3m動くので、元の場所にもう少し近づけてもらえますか？"
    p5 = LLMInterpreter(c5, api_key="x")._request(scene, u, ["bench-002"], None, {"distance_question": None})
    p6 = LLMInterpreterV6(c6, api_key="x")._request(scene, u, ["bench-002"], None, {"distance_question": None})
    b = cfg["api"]["bytes_per_token_estimate"]
    return estimate_tokens(p6, b) / estimate_tokens(p5, b)


def call_cost(cfg, in_tokens, out_tokens):
    p = price(cfg)
    return in_tokens * p["input"] / 1e6 + out_tokens * p["output"] / 1e6


def estimate(cases_path, snapshots_path, interp_calls_dev, margin=1.3):
    cfg = load_config()
    m = measured(cfg)
    ri = m["interpreter:interpret"]
    hs = m["history_selector:select_candidate"]
    r6 = interp_ratio(cfg)
    tok = payload_tokens(snapshots_path, cases_path, cfg)
    # 解釈器 v6: 実測の入力 × 本文の比。出力は stated_distances の分を足す（実測平均 × 1.5、上限は実測の最大の 2 倍以内）
    i_in, i_out = ri["prompt_tokens"] * r6, ri["completion_tokens"] * 1.5
    c_interp = call_cost(cfg, i_in, i_out)
    # A・B・D: 本文の推定トークン × 実測の比（H の選択）。出力は H の実測
    sel = {k: call_cost(cfg, v * hs["ratio_actual_to_est"], hs["completion_tokens"]) for k, v in tok.items()}
    cases = json.loads(Path(cases_path).read_text(encoding="utf-8"))["cases"]
    n = len(cases)
    dev = {"cases": n, "interpreter_calls_replay": interp_calls_dev, "selection_calls": n * 3 * 2,
           "usd_interpreter": interp_calls_dev * c_interp, "usd_A": n * 2 * sel["A"], "usd_B": n * 2 * sel["B"], "usd_D": n * 2 * sel["D"]}
    dev["usd_expected"] = dev["usd_interpreter"] + dev["usd_A"] + dev["usd_B"] + dev["usd_D"]
    dev["calls_expected"] = dev["interpreter_calls_replay"] + dev["selection_calls"]
    dev["output_tokens_expected"] = interp_calls_dev * i_out + dev["selection_calls"] * hs["completion_tokens"]
    dev["usd_conservative"] = dev["usd_expected"] * margin + 0.10 * dev["usd_expected"]      # 再試行・形式不正の予備 10%
    dev["cap_proposal_usd"] = math.ceil(dev["usd_conservative"] * 2) / 2
    # 未見本評価
    P = PLAN_UNSEEN
    cells = P["personas"] * P["layouts"]
    interp_per_dialog = 8.4                                        # C2・C3 の解釈器 1213 呼び出し / 144 対話
    per_dialog_N = m["per_dialog_usd"]["no_preference"] + interp_per_dialog * (c_interp - ri["usd"])
    # A・B の対話: H の対話の実測 ＋ 解釈器 v6 の増分 ＋ 選択（H の対話の選択は 1 対話あたり 216/36≈6 回）の B の本文の増分
    per_dialog_AB = m["per_dialog_usd"]["history_llm"] + interp_per_dialog * (c_interp - ri["usd"]) + 6 * (sel["B"] - hs["usd"])
    un = {"per_dialog_usd_N_v6": per_dialog_N, "per_dialog_usd_AB": per_dialog_AB, "fixed_history_creation_dialogs": cells, "usd_fixed_history_creation": cells * per_dialog_N,
          "state_extraction_interpreter_calls": cells * interp_per_dialog, "usd_state_extraction": cells * interp_per_dialog * c_interp,
          "fixed_history_selection_calls": cells * P["tasks"] * P["fixed_history_conditions"] * P["fixed_history_repeats"],
          "usd_fixed_history_selection": cells * P["tasks"] * P["fixed_history_repeats"] * (sel["A"] + sel["B"] + sel["D"]),
          "interactive_dialogs": cells * P["interactive_conditions"] * P["interactive_trials"],
          "usd_interactive": cells * P["interactive_conditions"] * P["interactive_trials"] * per_dialog_AB,
          "c0_like_check_dialogs": P["c0_like_check_dialogs"], "usd_c0_like_check": P["c0_like_check_dialogs"] * per_dialog_AB}
    un["usd_expected"] = sum(v for k, v in un.items() if k.startswith("usd_"))
    un["calls_expected"] = (cells * (per_dialog_calls := 23.0) + un["state_extraction_interpreter_calls"] + un["fixed_history_selection_calls"]
                            + (un["interactive_dialogs"] + un["c0_like_check_dialogs"]) * per_dialog_calls)
    un["usd_conservative"] = un["usd_expected"] * margin + 0.10 * un["usd_expected"]
    un["cap_proposal_usd"] = math.ceil(un["usd_conservative"])
    return {"version": VERSION, "basis": {"runs": RUNS, "interpreter_v5_per_call": ri, "history_selector_per_call": hs,
                                          "per_dialog_usd": m["per_dialog_usd"], "v6_to_v5_interpreter_payload_ratio": r6,
                                          "ab_payload_est_tokens": tok, "per_call_usd": {"interpreter_v6": c_interp, **sel},
                                          "margin": margin, "retry_reserve": 0.10},
            "dev_diagnosis": dev, "unseen_evaluation": un, "plan_unseen": P,
            "note": "見積もり（承認前）。単価は公式単価による概算で、請求額ではない。未見本評価の対話評価には次版の対話ランナーの実装が要る（未実装）"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--fake-dir", required=True, help="偽の固定履歴の診断の出力（snapshots.json と meta.json）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    meta = json.loads((Path(a.fake_dir) / "meta.json").read_text(encoding="utf-8"))
    res = estimate(a.cases, Path(a.fake_dir) / "snapshots.json", meta["fake_calls"]["interpreter"])
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"dev": {k: round(v, 3) if isinstance(v, float) else v for k, v in res["dev_diagnosis"].items()},
                      "unseen": {k: round(v, 2) if isinstance(v, float) else v for k, v in res["unseen_evaluation"].items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
