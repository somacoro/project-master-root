"""pw-dev-v17（評価側）: I′ 単独の実LLM 抽出診断の最終点検・一括採点・分析。このスクリプトは研究APIを使わない（PLAZA_API_DISABLED=1）。

  python analysis/spatial_step2_pw_v17.py init      … 進捗の初期化（作業単位・再開コマンド）
  python analysis/spatial_step2_pw_v17.py v1        … V17-1: 期待・指示文・採点の最終点検（重点 10 発話の変種・変換の文脈・v16 との差・分母への影響）。diag17 を固定
  python analysis/spatial_step2_pw_v17.py mock      … V17-2 の材料: 模擬の保存応答 M3・M3x（評価側。期待から作るので実LLM の応答ではない）
  python analysis/spatial_step2_pw_v17.py v2        … V17-2: M3・M3x の L1〜L4 の一括採点・入力の変化の伝わり方・拒否と頑健さの確認
  python analysis/spatial_step2_pw_v17.py score --run DIR --source SRC --design PATH --label NAME  … 指定した run の L1〜L4 の一括採点（実応答にも使う）
  python analysis/spatial_step2_pw_v17.py v3        … V17-3: v16 の L1 許容・L2 不合格の 5 変種の切り分け・D15-30 の候補の芝生の広さ（事後の補足）
  python analysis/spatial_step2_pw_v17.py u10       … V17-5: U10 の生の走査・既知の一致の確認・書いた後の再走査
  python analysis/spatial_step2_pw_v17.py endcheck  … V17-8: 終了時の照合
  python analysis/spatial_step2_pw_v17.py progress  … 進捗の表示
送信の経路は analysis/spatial_step2_pw_v17_send.py（旧版の分析スクリプトを読み込まない。評価側の保存先を読まない）。
"""
import argparse
import copy
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v15 as K  # noqa: E402
import spatial_step2_pw_v15_c as C15  # noqa: E402
import spatial_step2_pw_v16_diag as DG16  # noqa: E402
import spatial_step2_pw_v17_diag as DG  # noqa: E402

sys.argv = _ARGV
from plaza_backend import llm_client as LC  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w15 import interpret15 as I15  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import records15 as RC15  # noqa: E402
from plaza_backend.consensus_w15 import score15 as SC15  # noqa: E402
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w16 import score16 as SC16  # noqa: E402
from plaza_backend.consensus_w17 import score17 as SC  # noqa: E402
from plaza_backend.consensus_w17 import send17 as SD  # noqa: E402

V, KB = K.V, K.KB
ROOT = V.ROOT
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
OUT17, OUT16 = PW / "v17", PW / "v16"
PROT, PROT16 = OUT17 / "protocol", OUT16 / "protocol"
EVAL_PROT, EVAL_PROT16 = PROT / "evaluator_only", PROT16 / "evaluator_only"
RUN_ID = "pw-v17-20261221a"
RUN17 = OUT17 / "runs" / RUN_ID
EVAL_DIR = RUN17 / "evaluator_only"
PROGRESS = RUN17 / "progress.json"
PREREG = PROT / "prereg_v17.sha256"
INPUTS = PROT16 / "diag16_inputs.json"
EXPECTED = EVAL_PROT / "diag17_expected.json"
PLAN17 = PROT / "diag17_plan.json"
DESIGN17 = PROT / "send" / "design17.json"
VOLATILE = V.VOLATILE + ("n_reused", "n_computed", "sec", "elapsed_sec")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
IMPL = "python-backend/plaza_backend/consensus_w17/"
UNITS = [
    ("V17-0_start", "開始状態・依頼の写し・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v17/protocol/v17_protocol.py; 同 write_prereg_v17.py"),
    ("V17-1_spec", "期待・指示文・採点の最終点検（重点 10 発話）・別版の修正・変換の文脈", ["V17-0_start"], f"{PY} analysis/spatial_step2_pw_v17.py v1 --procs 6"),
    ("V17-4_send", "送信・精算・停止・再開（偽の送信口・模擬台帳・模擬の承認）と実送信の入口からの通しの経路", ["V17-1_spec"],
     f"{PY} analysis/spatial_step2_pw_v17_send.py design; {PY} analysis/spatial_step2_pw_v17_send.py fake"),
    ("V17-2a_mock", "模擬の保存応答 M3（M2 と別の構成）と一部の応答を変えた M3x", ["V17-4_send"], f"{PY} analysis/spatial_step2_pw_v17.py mock"),
    ("V17-2_batch", "指定した run からの L1〜L4・対・集計の一括採点・拒否と頑健さの確認", ["V17-2a_mock"], f"{PY} analysis/spatial_step2_pw_v17.py v2 --procs 6"),
    ("V17-3_followup", "v16 の L1 許容・L2 不合格の 5 変種の切り分けと D15-30 の候補の芝生の広さ（事後の補足）", ["V17-1_spec"], f"{PY} analysis/spatial_step2_pw_v17.py v3"),
    ("V17-5_fix", "最終条件の固定・U10 の最終走査・見積り・承認記録", ["V17-2_batch", "V17-4_send"],
     f"{PY} analysis/spatial_step2_pw_v17.py u10; {PY} analysis/spatial_step2_pw_v17_send.py estimate; {PY} analysis/spatial_step2_pw_v17.py final; {PY} analysis/spatial_step2_pw_v17_send.py approve --run-id pw-i16-20261221a; {PY} analysis/spatial_step2_pw_v17.py u10（書いた後の再走査）"),
    ("V17-6_real", "承認の範囲での実抽出（60 発話・各 1 回）と封", ["V17-5_fix"],
     "env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=pw-i16-20261221a /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py real --run-id pw-i16-20261221a --approval ../doc/research/spatial_consensus/step2_v2/pref_weights/v17/protocol/approval/approval_pw-i16-20261221a.json（再開も同じコマンド）"),
    ("V17-7_analysis", "実応答の採点（事前に固定した版）と分析", ["V17-6_real"],
     f"{PY} analysis/spatial_step2_pw_v17_send.py seal --run-id pw-i16-20261221a; {PY} analysis/spatial_step2_pw_v17.py analysis --procs 6（中で score と同じ batch_score を実応答に適用）"),
    ("V17-8_docs", "結果書・修論・正本の更新", ["V17-7_analysis"], "（文書の編集）"),
    ("V17-8_verify", "終了時の照合・最終の manifest", ["V17-8_docs"], f"{PY} analysis/spatial_step2_pw_v17.py endcheck; {PY} analysis/spatial_step2_pw_v17.py manifest（最後に 1 回）"),
]
FILES = (__file__, DG.__file__)


# ==================================================================================== 共通
def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    return {"impl17": V._dir_sha(pk / "consensus_w17"), "impl16": V._dir_sha(pk / "consensus_w16"), "impl15": V._dir_sha(pk / "consensus_w15"),
            "deps": {d: V._dir_sha(pk / d) for d in ("consensus_w14", "consensus_w13", "consensus_w12", "consensus_w10", "consensus_w5", "consensus_pub")},
            "analysis": {Path(f).name: V.file_sha(f)[:16] for f in analysis_files}, "prereg": prereg_sha()[:16]}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj):
    """確定した出力は上書きしない（内容が違えば *.rerunN.json）。"""
    p = RUN17 / rel
    canon = lambda x: json.dumps(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=str))), ensure_ascii=False, sort_keys=True)  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return str(p.relative_to(RUN17)), "new"
    if canon(V.load(p)) == canon(obj):
        return str(p.relative_to(RUN17)), "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN17)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN17)), "same_as_saved"
        n += 1


def write_once(p, obj):
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    if p.exists():
        if p.read_text(encoding="utf-8") == body:
            return "same"
        raise SystemExit(f"{p} は既にあり内容が違う（条件の固定ファイルは上書きしない。版を分けること）")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return "new"


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def markers():
    """U10 の目印（v16 と同じ＋v17 の識別子の接頭辞）。この関数の戻り値は共通の記録に書かない。"""
    return K.markers() + ["EXP16-", "EXP17-"]


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・running・done・failed・held。findings・unverified・handoff は件数・状態・安全な識別子だけ（評価側の詳細は evaluator_only/）。"
                    "done でも版の鍵が今と違えば出力を再利用しない。resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN17.mkdir(parents=True, exist_ok=True)
    mk_ = markers()
    for k in ("findings", "unverified", "handoff"):
        if k in info and info[k]:
            safe, detail = U10.safe_findings(info[k], mk_)
            if detail:
                EVAL_DIR.mkdir(parents=True, exist_ok=True)
                with open(EVAL_DIR / "progress_detail.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": now(), "unit": unit, "field": k, "lines": detail}, ensure_ascii=False) + "\n")
            info[k] = safe
    with open(RUN17 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        u = d["units"].setdefault(unit, {"history": []})
        if status is not None:
            u["status"] = status
            u["history"].append({"at": now(), "status": status})
        u["updated_at"] = now()
        u.update(info)
        V.jdump(PROGRESS, d)
        fcntl.flock(lk, fcntl.LOCK_UN)


class Unit:
    def __init__(self, name, files=FILES, impl_files=(), implemented=None):
        self.name, self.files, self.impl_files, self.implemented = name, files, impl_files, implemented

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.findings, self.unverified, self.handoff, self.criteria = [], [], [], [], {}
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files),
                        resume={"position": "この単位の最初から", "command": cmd}, changed_files=sorted(self.impl_files), implemented=self.implemented,
                        conditions=f"protocol/prereg_v17.json units.{self.name}", error=None)
        return self

    def save(self, rel, obj):
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN17 / rel2

    def save_eval(self, rel, obj):
        return self.save(f"evaluator_only/{rel}", obj)

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        ok = all(self.criteria.values()) if self.criteria else None
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, error=None,
                            criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
                            all_criteria_met=ok, findings=self.findings, unverified=self.unverified, handoff=self.handoff, version_key=version_key(self.files),
                            resume={"position": "完了。作り直す時はこの単位のコマンドを実行する（確定した出力は上書きせず、内容が変われば *.rerunN.json）", "command": cmd})
        else:
            progress_update(self.name, "failed", running=None, outputs=self.outputs, elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:800],
                            resume={"position": "失敗した単位の最初から", "command": cmd})
        return False


def head(unit, kind, files=FILES, **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


POSTHOC = PROT / "posthoc_additions_v17.json"


def posthoc_add(entry):
    d = V.load(POSTHOC) if POSTHOC.exists() else {"version": "posthoc-pw-v17", "rule": "事前登録（prereg_v17.json）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []}
    if any(x["id"] == entry["id"] for x in d["items"]):
        return "exists"
    d["items"].append(dict(entry, recorded_at=now()))
    V.jdump(POSTHOC, d)
    return "added"


def show(crit):
    for k, v in crit.items():
        print("OK " if v else "NG ", k)


def rel_root(p):
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v17.json units.{name}")
        u.setdefault("updated_at", now())
    st = d["units"]["V17-0_start"]
    if st.get("status") != "done":
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    st.update(outputs=["protocol/request_pw_v17_2026-12-21.md", "protocol/start_state_pw_v17.json", "protocol/uncommitted_at_start.patch", "protocol/prereg_v17.json", "protocol/prereg_v17.sha256"],
              changed_files=["doc/research/spatial_consensus/step2_v2/pref_weights/v17/protocol/v17_protocol.py", "doc/research/spatial_consensus/step2_v2/pref_weights/v17/protocol/write_prereg_v17.py"],
              findings=["開始時の HEAD は 716bc83（v16 はコミット済み。依頼文の「v16 未コミット」と違うことを開始状態に記録）", "v16 の manifest 415 行: 同じ 408・終了後の訂正で説明できる 7・説明できない 0",
                        "台帳 8,819 行・USD 68.2246355・pw-i16- の実行 ID なし"])
    d["order"] = [u[0] for u in UNITS]
    RUN17.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


def write_resume():
    lines = ["# pw-v17-20261221a 再開の手順", "", "進捗: progress.json（作業単位ごとの状態・出力・再開コマンド）。確定した出力は上書きせず、内容が変われば *.rerunN.json。", "",
             "| 作業単位 | 内容 | 依存 | 再開コマンド |", "|---|---|---|---|"]
    for name, title, deps, cmd in UNITS:
        lines.append(f"| {name} | {title} | {'・'.join(deps) or '—'} | `{cmd}` |")
    lines += ["", "評価側の詳細（期待・模擬の応答・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。",
              "開発版 v17（このディレクトリ、pw-v17-…）と実抽出の run（v17/runs/pw-i16-…）は別の ID・別のディレクトリ。実送信は承認記録・PLAZA_STEP2_REAL_API・PLAZA_API_DISABLED の解除がそろった時だけ。",
              "実送信の run を再開する時は同じコマンドをもう一度実行する（予算・試行の記録・台帳の照合で、送った試行は送り直さない。停止は再起動で解除しない）。",
              "条件の固定ファイル（protocol/diag17_*.json・send/design17.json・承認記録）は一度だけ書く。作り直す時は版を分ける。"]
    (RUN17 / "RESUME.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):10s} {name:22s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


# ==================================================================================== 変換の文脈（C17-8: 公開の案の履歴）と解釈
_CTX = {}


def ctx17():
    if not _CTX:
        spec, cx0 = KB.ctx()
        states = C15.base_states(spec)
        spec2, meta, cfg = KB.H.env_cfg(["Z"], "E13_base", 1)
        env = EN13.PublicEnv13(spec2, cfg, name="E13_base")
        h1 = {"proposal_id": "P001", "state": states["P001"], "base_proposal_id": "P000"}
        h2 = {"proposal_id": "P002", "state": states["P002"], "base_proposal_id": "P001"}
        hist = {"P000": [], "P001": [h1], "P002": [h1, h2]}
        _CTX.update(spec=spec, cx0=cx0, states=states, cx={b: env.context(None, cfg, h) for b, h in hist.items()})
    return _CTX


RULES_OFF = {"rules": dict(KB.INT12, fulltext_fill=False, meaning_source="span", priority_source="span"), "rules13": {"fulltext13": False}, "rules14": {"stage_place_fill": False}}
RULES_OFF_NOTE = ("RULES_OFF＝発話の全文から根拠を補う規則（fulltext_fill・fulltext13）・全文からの意味と優先の読み（meaning_source・priority_source を span に限る）・"
                  "段の場所の補い（stage_place_fill）を止めた再解釈。interpret15 の否定・充足・持続性の整合・確認（clarification）への振り分けなどの規則は止めない（構造化出力の欄から決まる部分は残る）")
FILL_NOTE = {"no_change": "R1 だけ（構造化出力の由来のイベントだけ）と、規則の補いを含む最終で、L2 の判定が同じ", "fixed": "R1 だけでは不合格、補いを含む最終で合格（補いが直した）",
             "broke": "R1 だけでは合格、補いを含む最終で不合格（補いが壊した）"}


def interp(evidence, x, off=False, context="public_history"):
    C = ctx17()
    cx = C["cx"][x["base"]] if context == "public_history" else C["cx0"]
    utt = {"utterance_id": "u", "person": "Z", "text": x["text"], "base_proposal_id": x["base"]}
    bv = I13.BaseValues(C["spec"], cx["X"].geo, C["states"])
    kw = RULES_OFF if off else {"rules": KB.INT12}
    return I15.interpret15({"evidence": copy.deepcopy(evidence or [])}, utt, cx["X"], cx["vocab"], cx["order"], scene_spec=C["spec"], base_values=bv, iprime_version=IP16.IPRIME16_VERSION,
                           output_origin="artificial", **kw)


def l2_detail(evidence, x, context="public_history", scorer=SC):
    r = interp(evidence, x, context=context)
    evs = r["events"]
    r1 = [e for e in evs if I10.route_of(e) == I10.R1]
    off = interp(evidence, x, off=True, context=context)["events"]
    exp = x["l2"]
    fin, r1d, offd = scorer.score_l2(evs, exp), scorer.score_l2(r1, exp), scorer.score_l2(off, exp)
    return {"requires_events": SC.l2_requires_events(exp), "final_ok": fin["ok"], "r1_only_ok": r1d["ok"], "rules_off_ok": offd["ok"], "fill_outcome": SC.fill_outcome(r1d["ok"], fin["ok"]),
            "routes": dict(Counter(I10.route_of(e) for e in evs)), "n_events": len(evs), "n_events_rules_off": len(off), "events": evs, "final_detail": fin["detail"]}


def l2_summary(per, ids):
    out = {}
    for grp, pred in (("requires_events", True), ("forbid_only", False)):
        g = [i for i in ids if per[i]["requires_events"] == pred]
        out[grp] = {"n": len(g), "r1_only_ok": sum(per[i]["r1_only_ok"] for i in g), "final_ok": sum(per[i]["final_ok"] for i in g), "rules_off_ok": sum(per[i]["rules_off_ok"] for i in g),
                    "fill": dict(Counter(per[i]["fill_outcome"] for i in g)), "final_fail_ids": [i for i in g if not per[i]["final_ok"]]}
    rc = Counter()
    for i in ids:
        rc.update(per[i]["routes"])
    out["event_origin_counts"] = dict(rc)
    out["note"] = ("イベントが必要な発話の合格＝必要なイベントの生成、禁止だけの発話の合格＝不適切な記録の抑制（意味の取得ではない）。"
                   "R1 だけ＝構造化出力の由来のイベント、最終＝規則の補いを含む、規則を止めた再解釈＝RULES_OFF")
    return out


def l3_item(evidence, x, context="public_history"):
    r = interp(evidence, x, context=context)
    return SC15.score_l3(C15.l3_view([r], x["base"]), x["l3"])


# ==================================================================================== L3 の対照・L4（人工の対話。サブプロセスで回す）
LOOK = "この案を見ました。"


def _items_of(lst):
    out = []
    for g in lst or []:
        if isinstance(g, dict):
            it = g.get("item") or (g.get("target") or {}).get("item")
        elif isinstance(g, str):
            parts = g.split("|")[0].split(":")
            it = parts[1] if len(parts) > 1 and re.fullmatch(r"P\d+", parts[0]) else parts[0]
        else:
            it = None
        if it:
            out.append(it)
    return sorted(set(out))


def round_view(rr):
    ra = rr["records_after"]["Z"]
    eff = rr["effective_this_turn"]["Z"]["used_in_selection"]
    active = sorted({k.split("|")[0] for k in ra.get("active_wish_keys") or []})
    all_items = {k.split("|")[0] for k in (ra.get("wishes") or {})}
    sel = rr["selection"]["B"]
    comps = []
    for c in ra.get("comparisons") or []:
        if isinstance(c, dict):
            comps.append([c.get("preferred"), c.get("over"), c.get("status", "active")])
        elif isinstance(c, str) and ">" in c:
            pair, _, stt = c.partition(":")
            a_, _, b_ = pair.partition(">")
            comps.append([a_, b_, stt or "active"])
    return {"round": rr["round"], "base": rr["base"], "active_items": active, "inactive_items": sorted(all_items - set(active)), "weights_B": (sel.get("weights") or {}).get("Z") or {},
            "comparisons": comps, "comparisons_applied": eff.get("comparisons_applied"), "situational_applied": bool(eff.get("situational_applied")),
            "op_goal_items": _items_of(eff.get("op_goals_usable")), "op_goal_records": _items_of(ra.get("op_goals")), "conditions_at_choice": sel.get("conditions_at_choice"),
            "chosen_ops": sel.get("ops_text"), "candidates": {k: rr["candidates"].get(k) for k in ("n", "set_hash")}}


def check_view(v, e):
    res = {}
    w = v["weights_B"]
    for k, want in e.items():
        if k == "active_items":
            res[k] = all(i in v["active_items"] for i in want)
        elif k == "inactive_items":
            res[k] = all(i in v["inactive_items"] for i in want)
        elif k == "w_order":
            a_, b_, rel_ = want
            wa, wb = w.get(a_, 0.0), w.get(b_, 0.0)
            res[k] = (wa > wb + 1e-9) if rel_ == "a" else (abs(wa - wb) < 1e-9)
        elif k == "comparison_active":
            act = [c[:2] for c in v["comparisons"] if c[2] in ("active", None)]
            res[k] = (not act) if want is None else (list(want) in act)
        elif k == "comparison_inactive":
            act = [c[:2] for c in v["comparisons"] if c[2] in ("active", None)]
            res[k] = list(want) not in act
        elif k == "situational_applied":
            res[k] = v["situational_applied"] == want
        elif k == "op_goal_items":
            res[k] = all(i in v["op_goal_items"] or i in v["op_goal_records"] for i in want)
        elif k == "op_goal_items_absent":
            res[k] = all(i not in v["op_goal_items"] for i in want)
        elif k == "weight_items_absent":
            res[k] = all(w.get(i, 0.0) == 0.0 for i in want)
        else:
            res[k] = None
    return res


def _l3c_task(args):
    """args: (対照 ID, 経路, 事前の発話と根拠, 対象の巡の文, 対象の巡の根拠)。経路 baseline_look は対象の巡を『この案を見ました。』（根拠なし）にする。"""
    cid, path, prior, text, ev = args
    script = [("round0", "Z", t, copy.deepcopy(e)) for t, e in prior] + [("round1", "Z", text, copy.deepcopy(ev)), ("round2", "Z", LOOK, [])]
    t0 = time.time()
    rec, log, spec, env = K.run_dialogue15(script, ["Z"], max_proposals=3, modes=("B",), output_origin="artificial")
    return cid, path, [round_view(rr) for rr in rec["rounds"]], round(time.time() - t0, 1)


L4_HISTORY_NOTE = ("L4 の履歴は人工の 1 人（Z）の 3 発話（中央の広い芝生・座れる場所・西側の新植）で、抽出の公開の入力（各発話の公開の文脈）とは違う（v16 と同じ）。"
                   "空の根拠の経路でも全文の規則（R2F）の補いは働く（空の根拠＝何も記録されない、ではない）")
L4_HIST_TEXT = [("中央に広い芝生がほしいです。", "lawn_area", "中央に広い芝生がほしい", "中央"), ("座れる場所を増やしてほしいです。", "seats", "座れる場所を増やしてほしい", None),
                ("西側に新しく木を植えたいです。", "planted_trees", "西側に新しく木を植えたい", "西")]


def _l4_task(args):
    did, path, text, ev = args
    W, lab = K.W, K.lab
    hist = [("round0", "Z", t, [W(item, span, lab(pl)) if pl else W(item, span)]) for t, item, span, pl in L4_HIST_TEXT]
    script = hist + [("round1", "Z", text, copy.deepcopy(ev))]
    t0 = time.time()
    rec, log, spec, env = K.run_dialogue15(script, ["Z"], max_proposals=3, modes=("B",), output_origin="artificial")
    rr = rec["rounds"][1] if len(rec["rounds"]) > 1 else None
    if rr is None:
        return did, path, {"round1": None, "sec": round(time.time() - t0, 1)}
    sel = rr["selection"]["B"]
    ra = rr["records_after"]["Z"]
    rc = [x for x in rr.get("record_changes") or [] if x.get("utterance_id") == f"Z-{len(hist)}"]
    return did, path, {"candidates": {k: rr["candidates"].get(k) for k in ("n", "set_hash")}, "weights_B": (sel.get("weights") or {}).get("Z"), "chosen": sel.get("chosen"),
                       "ops_text": sel.get("ops_text"), "features": sel.get("features"), "conditions_at_choice": sel.get("conditions_at_choice"),
                       "records": {"active_wish_keys": ra.get("active_wish_keys"), "comparisons": ra.get("comparisons"), "situational": ra.get("situational"), "op_goals": ra.get("op_goals")},
                       "record_changes_round1": [{"kind": x.get("kind"), "class": x.get("class"), "item": (x.get("target") or {}).get("item"), "acquired_by": x.get("acquired_by")} for x in rc],
                       "n_evidence_given": len(ev or []), "sec": round(time.time() - t0, 1)}


def l3c_args(c, path, ev, text):
    return (c["id"], path, [[t, copy.deepcopy(e)] for t, e in c["prior"]], text, copy.deepcopy(ev))


def l3c_judge(c, views):
    chk = {ph: check_view(views[i], c["expect"][ph]) for i, ph in enumerate(("before", "current", "next")) if i < len(views)}
    return chk, all(all(v for v in d.values()) for d in chk.values()) and len(views) == 3


def l4_compare(v):
    g, t, e = v.get("expected_interpretation"), v.get("target"), v.get("empty_evidence")
    out = {"same_candidate_set": len({x["candidates"]["set_hash"] for x in (g, t, e) if x}) == 1}
    if t:
        out.update(target_same_choice_as_expected=t["ops_text"] == g["ops_text"], target_same_choice_as_empty=t["ops_text"] == e["ops_text"],
                   target_same_weights_as_expected=t["weights_B"] == g["weights_B"], target_same_weights_as_empty=t["weights_B"] == e["weights_B"],
                   target_record_changes=len(t["record_changes_round1"]), expected_record_changes=len(g["record_changes_round1"]))
    out["empty_same_choice_as_expected"] = e["ops_text"] == g["ops_text"]
    out["empty_rule_fill_records"] = len(e["record_changes_round1"])
    return out


def l4_chain(did, v, ent):
    """解釈 → 記録 → 重み → 候補 → 選択 → 物理量の対応と、L4 の失敗の分類（事前登録の分類）。"""
    t, g, e = v.get("target"), v["expected_interpretation"], v["empty_evidence"]
    ch = {"interpretation": {"class": ent.get("class"), "L1_ok": (ent.get("L1") or {}).get("ok"), "error_types": (ent.get("L1") or {}).get("error_types")}}
    if not t:
        ch["category"] = "technical"
        return ch
    ch["records"] = {"target": t["record_changes_round1"], "expected": g["record_changes_round1"], "empty": e["record_changes_round1"]}
    ch["weights"] = {"target": t["weights_B"], "expected": g["weights_B"], "empty": e["weights_B"]}
    ch["candidates"] = {"n": t["candidates"]["n"], "set_hash": t["candidates"]["set_hash"]}
    ch["selection"] = {"target": t["ops_text"], "expected": g["ops_text"], "empty": e["ops_text"]}
    ch["physical"] = {"target": t["features"], "expected": g["features"], "empty": e["features"]}
    ch["conditions_at_choice"] = {"target": t["conditions_at_choice"], "expected": g["conditions_at_choice"]}
    rec_t = [r for r in t["record_changes_round1"]]
    met_t = [c.get("met") for c in t["conditions_at_choice"] or [] if c.get("utterance_id") == "Z-3"]
    if t["ops_text"] == g["ops_text"] and t["weights_B"] == g["weights_B"]:
        cat = "same_as_expected"
    elif not rec_t:
        cat = "not_recorded"
    elif t["ops_text"] == e["ops_text"] and t["weights_B"] == e["weights_B"]:
        cat = "recorded_not_reflected" if not met_t or not all(met_t) else "no_layout_change"
    elif t["ops_text"] == e["ops_text"]:
        cat = "no_layout_change"
    else:
        cat = "layout_changed_differently"
    ch["category"] = cat
    ch["target_conditions_from_round1_met"] = met_t
    ch["note"] = "改善候補の有無（候補集合の走査）は D15-30 だけ V17-3 で確かめた。ほかの代表例は選んだ候補が対象の巡の条件を満たしたか（met）までを示す"
    return ch


# ==================================================================================== 一括採点（指定した run。最新のファイルを自動で選ばない）
TECH = ("format_invalid", "no_response", "stopped_midway", "record_corrupt")
NUMERIC_NOTE = "数値あり＝正解の根拠に数量（quantity）がある発話"
PRIO_TYPES = {"importance_comparison": "comparison", "situational_priority": "situational", "conditional_concession": "concession", "emphasis": "emphasis"}


def prio_type(x):
    for g in x["gold"]:
        t = PRIO_TYPES.get(g.get("type"))
        if t == "comparison":
            return "comparison_" + ((g.get("comparison") or {}).get("form") or "unknown")
        if t:
            return t
    return "none"


def is_numeric(x):
    return any(isinstance(g.get("quantity"), dict) for g in x["gold"])


def failure_categories(ent, x):
    """事前登録（prereg_v17.json analysis_plan.failure_categories）の分類のうち L1〜L3 で決まるもの。L4 の分類は l4_chain。"""
    if not ent.get("scorable"):
        return ["technical"]
    cats = []
    L1 = ent.get("L1") or {}
    if L1.get("ok") is False:
        ets = set(L1.get("error_types") or [])
        if ent["class"] in ("normal_empty", "held") or ets <= {"missing"}:
            cats.append("not_extracted")
        if ets & {"extra", "unsettled_inference", "proxy_mapping", "forbidden_reading"}:
            cats.append("over_interpreted")
        if ets & {"target", "quantity", "direction", "scope", "persistence", "reaction_target", "type", "condition", "change_marker", "field_type_invalid", "other"}:
            cats.append("misread")
    elif L1.get("ok"):
        d = ent.get("L2d")
        if d and d["requires_events"] and not d["final_ok"]:
            cats.append("acquired_not_converted")
        if d and not d["requires_events"] and not d["final_ok"]:
            cats.append("over_interpreted_at_conversion")
        if ent.get("L3") and ent["L3"].get("ok") is False:
            cats.append("acquired_not_recorded")
    if ent.get("errors"):
        cats.append("scoring_or_conversion_error")
    return cats or ["ok"]


def tally(per, items, key):
    out = {}
    for x in items:
        k = key(x)
        e = per[x["id"]]
        o = out.setdefault(k, {"n_planned": 0, "n_scored": 0, "L1_ok": 0})
        o["n_planned"] += 1
        if e.get("scorable"):
            o["n_scored"] += 1
            o["L1_ok"] += int(bool((e.get("L1") or {}).get("ok")))
    return out


def fixed_expected_sha():
    p = PROT / "diag17.sha256"
    return [ln.split()[0] for ln in p.read_text(encoding="utf-8").splitlines() if ln.endswith("evaluator_only/diag17_expected.json")][0]


def batch_score(run_dir, source, design_path, expected_path=EXPECTED, slow=True, procs=6, fixed_paths=None):
    """run_dir（明示）の outputs.jsonl を、計画の 60 件で採点する（L1・L2・L3・対・L3 の対照・L4）。
    拒否（run 全体）: 出所・期待・入力・設計・封の不一致、別の run の行の混入。除外（その発話だけ）: 重複行・ハッシュの欠け・不一致・型の不正で採点が例外。
    戻り値: {"refused": [...]} または {"summary", "per", "pairs", "l3_controls", "l4"}。"""
    run_dir = Path(run_dir)
    problems = []
    mp = run_dir / "run_manifest.json"
    if not mp.exists():
        return {"refused": ["run_manifest.json missing"], "target": rel_root(run_dir)}
    rm = json.loads(mp.read_text(encoding="utf-8"))
    if rm.get("output_origin") != source:
        problems.append(f"source mismatch: run is {rm.get('output_origin')}, asked {source}")
    exp_sha = V.file_sha(expected_path)
    if exp_sha != fixed_expected_sha():
        problems.append("expected file hash differs from the fixed one")
    plan_sha = V.file_sha(PLAN17)
    if rm.get("inputs_sha256") != V.file_sha(INPUTS) or rm.get("plan_sha256") != plan_sha:
        problems.append("inputs/plan of the run differ from the fixed ones")
    dsg = None
    if not Path(design_path).exists():
        problems.append("design file missing")
    else:
        dsg = json.loads(Path(design_path).read_text(encoding="utf-8"))
        if not SD.design_ok(dsg):
            problems.append("design file is inconsistent (design_sha256 does not match its content)")
        elif dsg["design_sha256"] != rm.get("design_sha256"):
            problems.append("design of the run differs from the given design file")
    sp = run_dir / "run_seal.json"
    if not sp.exists():
        problems.append("run_seal.json missing (the run was not sealed after saving)")
    else:
        seal = json.loads(sp.read_text(encoding="utf-8"))
        bad = [n for n, h in seal["files_sha256"].items() if not (run_dir / n).exists() or V.file_sha(run_dir / n) != h]
        if bad:
            problems.append(f"files changed after sealing: {bad}")
    raw_lines = (run_dir / "outputs.jsonl").read_text(encoding="utf-8").splitlines() if (run_dir / "outputs.jsonl").exists() else []
    rows_by, corrupt_lines, mixed = {}, 0, []
    for ln in raw_lines:
        if not ln.strip():
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            corrupt_lines += 1
            continue
        ck = r.get("call_key") if isinstance(r, dict) else None
        if ck is None:
            corrupt_lines += 1
            continue
        cid = r.get("call_id") or ""
        if cid.rsplit(":", 1)[0] != rm.get("run_id_for_ledger") or (r.get("design_sha256") and r.get("design_sha256") != rm.get("design_sha256")):
            mixed.append(ck)
        rows_by.setdefault(ck, []).append(r)
    if mixed:
        problems.append(f"rows from another run/design mixed in: {sorted(set(mixed))[:5]}")
    if problems:
        return {"refused": problems, "target": rel_root(run_dir)}
    exp = V.load(expected_path)
    items = exp["items"]
    import spatial_step2_pw_v17_send as SS
    inp, plan, hashes = SS.load_inputs()
    calls = SS.build_calls(inp, plan)
    sha_by = {c["call_key"]: c["request_sha256"] for c in calls}
    if [c["request_sha256"] for c in calls] != [r_["request_sha256"] for r_ in dsg["requests"]]:
        return {"refused": ["request bodies rebuilt from the fixed inputs differ from the design"], "target": rel_root(run_dir)}
    per, cls, bill = {}, Counter(), Counter()
    for x in items:
        rs = rows_by.get(x["id"]) or []
        errs = []
        if len(rs) > 1:
            c = {"class": "duplicate_rows", "scorable": False, "billing": "unknown", "evidence": None, "detail": f"{len(rs)} rows"}
        elif rs and not rs[0].get("request_sha256"):
            c = {"class": "hash_missing", "scorable": False, "billing": SC.billing_state(rs[0]), "evidence": None, "detail": "request_sha256 missing"}
        elif rs and rs[0].get("request_sha256") != sha_by.get(x["id"]):
            c = {"class": "record_corrupt", "scorable": False, "billing": SC.billing_state(rs[0]), "evidence": None, "detail": "request_sha256 mismatch"}
        else:
            c, er = SC.safe_call(SC.classify_row17, rs[0] if rs else None)
            if er:
                c = {"class": "record_corrupt", "scorable": False, "billing": "unknown", "evidence": None, "detail": f"classification error {er}"}
        cls[c["class"]] += 1
        bill[c["billing"]] += 1
        ent = {"class": c["class"], "scorable": c["scorable"], "billing": c["billing"], "executed": bool(rs) and c["class"] != "not_executed",
               "n_attempts": len((rs[0] if rs else {}).get("attempts") or []) if len(rs) == 1 else None}
        if c["scorable"]:
            ev = c["evidence"] or []
            ent["evidence"] = ev
            d1, er = SC.safe_call(SC.diagnose_l1, ev, x["readings"])
            ent["L1"] = d1 if d1 else {"ok": False, "error_types": ["scoring_error"], "reading": None}
            if er:
                errs.append(dict(er, stage="L1"))
            if x["l2"]:
                l2, er = SC.safe_call(l2_detail, ev, x)
                if l2:
                    ent["L2"] = {"ok": l2["final_ok"]}
                    ent["L2d"] = {k: v for k, v in l2.items() if k != "events"}
                    ent["events"] = l2["events"]
                else:
                    errs.append(dict(er, stage="L2_conversion"))
                    ent["L2"] = {"ok": None}
            if x["l3"]:
                l3, er = SC.safe_call(l3_item, ev, x)
                ent["L3"] = l3 if l3 else {"ok": None}
                if er:
                    errs.append(dict(er, stage="L3"))
        else:
            ent["excluded"] = True
            ent["exclusion_reason"] = c["class"]
            if c["class"] in TECH and x["l2"]:
                fill = interp([], x)["events"]
                ent["rule_fill_after_failure"] = {"n_events": len(fill), "L2_ok": SC.score_l2(fill, x["l2"])["ok"], "counted_as_extraction_success": False}
        ent["errors"] = errs
        per[x["id"]] = ent
    for x in items:
        per[x["id"]]["failure"] = failure_categories(per[x["id"]], x)
    ids = [x["id"] for x in items]
    scored = [i for i in ids if per[i]["scorable"]]
    l1_ok = [i for i in scored if per[i]["L1"]["ok"]]
    et = Counter(t for i in scored if not per[i]["L1"]["ok"] for t in per[i]["L1"]["error_types"])
    l2ids = [i for i in scored if per[i].get("L2d")]
    l3ids = [i for i in scored if per[i].get("L3") and per[i]["L3"].get("ok") is not None]
    pairs = SC.aggregate_pairs17(exp["pairs"], per)
    l3c_out, l4_out = {}, {}
    if slow:
        from multiprocessing import Pool
        by = {x["id"]: x for x in items}
        t3, t4 = [], []
        for c in exp["l3_controls"]:
            e_ = per[c["item_id"]]
            if e_["scorable"]:
                t3.append(l3c_args(c, "target", e_["evidence"], by[c["item_id"]]["text"]))
            else:
                l3c_out[c["id"]] = {"item_id": c["item_id"], "status": "excluded", "exclusion": e_["class"]}
            if c.get("baseline") and not (fixed_paths or {}).get("l3c_baseline", {}).get(c["id"]):
                t3.append(l3c_args(c, "baseline_look", [], LOOK))
        for x in items:
            if x["l4"]:
                if not (fixed_paths or {}).get("l4", {}).get(x["id"]):
                    t4 += [(x["id"], "expected_interpretation", x["text"], x["gold"]), (x["id"], "empty_evidence", x["text"], [])]
                if per[x["id"]]["scorable"]:
                    t4.append((x["id"], "target", x["text"], per[x["id"]]["evidence"]))
        with Pool(procs) as pool:
            r3 = pool.map(_l3c_task, t3, chunksize=1)
            r4 = pool.map(_l4_task, t4, chunksize=1)
        base_views = dict((fixed_paths or {}).get("l3c_baseline") or {})
        tviews = {}
        for cid, path, views, sec in r3:
            if path == "baseline_look":
                base_views[cid] = views
            else:
                tviews[cid] = (views, sec)
        for c in exp["l3_controls"]:
            if c["id"] in tviews:
                views, sec = tviews[c["id"]]
                chk, ok = l3c_judge(c, views)
                row = {"item_id": c["item_id"], "meaning": c["meaning"], "status": "scored", "checks": chk, "ok": ok, "views": views, "sec": sec}
                if c.get("baseline"):
                    bv = base_views.get(c["id"])
                    row["baseline_compare"] = {"current_weights_same_as_baseline": bool(bv) and views[1]["weights_B"] == bv[1]["weights_B"],
                                               "next_weights_same_as_baseline": bool(bv) and views[2]["weights_B"] == bv[2]["weights_B"], "baseline_views": bv}
                    row["ok"] = ok and row["baseline_compare"]["current_weights_same_as_baseline"] and row["baseline_compare"]["next_weights_same_as_baseline"]
                l3c_out[c["id"]] = row
        l4 = {did: dict(v) for did, v in ((fixed_paths or {}).get("l4") or {}).items()}
        for did, path, r in r4:
            l4.setdefault(did, {})[path] = r
        for did, v in l4.items():
            v["compare"] = l4_compare(v)
            v["chain"] = l4_chain(did, v, per[did])
            per[did]["L4_category"] = v["chain"]["category"]
        l4_out = l4
    summ = {"target": {"run_dir": rel_root(run_dir), "source": source, "expected": rel_root(expected_path), "expected_sha256": exp_sha[:16], "score_version": SC.SCORE17_VERSION,
                       "outputs_sha256": V.file_sha(run_dir / "outputs.jsonl")[:16], "design_sha256": rm.get("design_sha256", "")[:16], "run_id_for_ledger": rm.get("run_id_for_ledger"),
                       "conversion_context": "public_history（C17-8）"},
            "n_planned": len(ids), "classification": dict(cls), "billing": dict(bill), "corrupt_lines_not_attributed": corrupt_lines,
            "denominators": {"planned": len(ids), "executed": sum(1 for i in ids if per[i]["executed"]), "technical_failure": sum(1 for i in ids if per[i]["class"] in TECH),
                             "not_executed": cls.get("not_executed", 0), "scored": len(scored), "exclusion_reasons": dict(Counter(per[i]["exclusion_reason"] for i in ids if per[i].get("excluded")))},
            "L1": {"n_ok": len(l1_ok), "denominator_scored": len(scored), "rate_scored": round(len(l1_ok) / len(scored), 4) if scored else None,
                   "denominator_planned": len(ids), "rate_planned": round(len(l1_ok) / len(ids), 4), "error_types": dict(et),
                   "by_source": tally(per, items, lambda x: x["source"]), "by_family12": tally(per, items, lambda x: x["family12"]),
                   "by_numeric": tally(per, items, lambda x: "numeric" if is_numeric(x) else "non_numeric"), "by_priority_relation": tally(per, items, prio_type),
                   "numeric_note": NUMERIC_NOTE},
            "L2": l2_summary({i: per[i]["L2d"] for i in l2ids}, l2ids) if l2ids else None,
            "L3": {"n": len(l3ids), "n_ok": sum(1 for i in l3ids if per[i]["L3"]["ok"]), "fail_ids": [i for i in l3ids if not per[i]["L3"]["ok"]],
                   "excluded_ids": [x["id"] for x in items if x["l3"] and not per[x["id"]]["scorable"]],
                   "error_ids": [x["id"] for x in items if x["l3"] and per[x["id"]]["scorable"] and (per[x["id"]].get("L3") or {}).get("ok") is None],
                   "note": "n＝採点した L3 の件数。excluded＝応答が採点できない（技術の失敗・未実行など）。error＝採点できる応答だが L3 の採点が例外（型の不正など。誤りは scoring_errors）"},
            "L3_controls": {cid: {k: v for k, v in d.items() if k not in ("views",)} for cid, d in l3c_out.items()} if slow else None,
            "L4": {did: {"compare": v["compare"], "category": v["chain"]["category"]} for did, v in l4_out.items()} if slow else None,
            "rule_fill_after_failure": {"n": sum(1 for i in ids if per[i].get("rule_fill_after_failure")), "L2_ok": sum(1 for i in ids if (per[i].get("rule_fill_after_failure") or {}).get("L2_ok")),
                                        "counted_as_extraction_success": 0},
            "pairs": {k: pairs[k] for k in ("n", "n_ok", "n_excluded", "by_relation", "excluded")},
            "failure_categories": dict(Counter(c for i in ids for c in per[i]["failure"])), "failure_by_item": {i: per[i]["failure"] for i in ids},
            "scoring_errors": {i: per[i]["errors"] for i in ids if per[i].get("errors")}}
    if l3c_out:
        for d in l3c_out.values():
            if isinstance(d.get("baseline_compare"), dict):
                d["baseline_compare"] = {k: v for k, v in d["baseline_compare"].items() if k != "baseline_views"}
    return {"summary": summ, "per": per, "pairs": pairs, "l3_controls": l3c_out, "l4": l4_out}


def strip_detail(res):
    """評価側の詳細（根拠・イベント・期待との照合の細部）。"""
    return {"per": {i: {k: v for k, v in e.items() if k != "events"} for i, e in res["per"].items()}, "pairs": res["pairs"], "l3_controls": res.get("l3_controls"), "l4": res.get("l4")}


def cmd_score(a):
    """指定した run の一括採点（V17-7 で実応答に使う。M3 などの確認にも使える）。結果は runs/pw-v17-20261221a/score/<label>/ に保存。"""
    t0 = time.time()
    res = batch_score(a.run, a.source, a.design, slow=not a.fast, procs=a.procs)
    lab = a.label or Path(a.run).name
    if "refused" in res:
        p, how = save_result(f"score/{lab}/score_refused.json", head("V17-score", "batch_scoring_refused", results=res, sec=round(time.time() - t0, 1)))
        print("REFUSED", res["refused"], p)
        return res
    p1, h1 = save_result(f"score/{lab}/score_summary.json", head("V17-score", "batch_scoring（指定した run。送信 0 回）", results=res["summary"], sec=round(time.time() - t0, 1)))
    p2, h2 = save_result(f"evaluator_only/score/{lab}/score_detail.json", strip_detail(res))
    print(p1, h1, p2, h2)
    print(json.dumps({k: res["summary"][k] for k in ("classification", "denominators", "L1", "pairs")}, ensure_ascii=False)[:2500])
    return res


# ==================================================================================== V17-1: 期待・指示文・採点の最終点検
L2_VARIANT_EXPECT = {("D15-47", "revise_current"): True, ("D15-47", "revise_named_P002"): True, ("D15-47", "unclear_hold"): True, ("D15-47", "revise_plus_unclear"): True,
                     ("D15-47", "accept_current"): False, ("D15-47", "accept_previous_full"): False, ("D15-47", "wish_lawn"): False,
                     ("D15-46", "gold"): True, ("D15-46", "accept_previous"): False, ("D15-48", "gold"): True, ("D15-48", "previous_rel"): True, ("D15-48", "restore_P000"): False}


def cmd_v1(a):
    from multiprocessing import Pool
    with Unit("V17-1_spec", files=FILES, impl_files=(IMPL + "score17.py", "python-backend/analysis/spatial_step2_pw_v17_diag.py", "python-backend/analysis/spatial_step2_pw_v17.py"),
              implemented="score17（範囲の場所の組・範囲の文の正規表現・確定しない推論・代理の項目・L2 の対象の案・1 件の例外で止めない）・diag17（v16 の期待の写しと 11 件の変更・L3 の対照 1 件）・変換の文脈（公開の案の履歴）") as u:
        t0 = time.time()
        crit, out = {}, {}
        e16, items, pairs, l3c, log = DG.build()
        by, by16 = {x["id"]: x for x in items}, {x["id"]: x for x in e16["items"]}
        # --- 1 公開の入力・送信本文・指示文は v16 と同じ
        inp = V.load(INPUTS)
        sha16 = {ln.split()[1]: ln.split()[0] for ln in (PROT16 / "diag16.sha256").read_text(encoding="utf-8").splitlines()}
        plan16 = V.load(PROT16 / "diag16_plan.json")
        crit["公開の入力（v16 の diag16_inputs.json）と v16 の計画・期待のファイルは v16 の固定のハッシュと同じ（v16 の条件は変えていない）"] = \
            V.file_sha(INPUTS) == sha16["diag16_inputs.json"] and V.file_sha(PROT16 / "diag16_plan.json") == sha16["diag16_plan.json"] and V.file_sha(EVAL_PROT16 / "diag16_expected.json") == sha16["evaluator_only/diag16_expected.json"]
        crit["指示文は I′ v16 のまま（SYSTEM_PROMPT16 のハッシュが v16 の計画と同じ）"] = DG.sha(IP16.SYSTEM_PROMPT16.encode()) == plan16["versions"]["system_prompt16_sha256"]
        # --- 2 期待の固定（v17）
        exp = {"version": DG.DIAG17_VERSION, "author": "Claude（AI）", "checker": "Claude による自己点検（同じ AI。人手の確認ではない）", "independent_human_annotation": "なし",
               "author_check": "なし（依頼【1】: 独立した複数人の評価・作成者の全件確認は今回の開始条件にしない）",
               "basis": "v16 の固定した期待（evaluator_only/diag16_expected.json）を写し、CHANGES17 の 11 件だけ直した。原発話・公開の文脈・公開の仕様（v16 の指示文・出力の形）から定め、評価対象の出力（LLM・模擬の応答）からは作っていない",
               "base_v16_expected_sha256": V.file_sha(EVAL_PROT16 / "diag16_expected.json"),
               "disclosures": ["D15-43・45・47・49 の L2 の期待は v16 で、正解の構造化出力を変換器に通したイベントを見た後に書いた（v16 で開示）",
                               "v17 の D15-46・47・48 の L2（C17-5〜7）も、正解と別表現・誤りの変種を変換器に通したイベントを見た後に書いた（LLM の応答は見ていない）",
                               "D15-35 の「やっぱり」は指示文の change_marker の説明の例の語にも含まれる。D15-35 の考えの変更の印の結果は、見たことのない語への一般化の確認にならない"],
               "items": items, "pairs": pairs, "l3_controls": l3c, "changes": log, "context_change": DG.CONTEXT_CHANGE17, "not_edited_but_checked": DG.CHANGES17_NO_EDIT,
               "family_note": e16.get("family_note")}
        st_exp = write_once(EXPECTED, exp)
        plan = {"version": DG.DIAG17_VERSION, "fixed_before_send": True, "n_items": len(items), "ids": [x["id"] for x in items], "order_seed": plan16["order_seed"], "order": plan16["order"],
                "by_family_subtype": plan16["by_family_subtype"], "by_family12": plan16["by_family12"], "family_note": plan16["family_note"], "by_source": plan16["by_source"],
                "n_pairs": len(pairs), "pairs_by_relation": plan16["pairs_by_relation"], "n_l3": sum(1 for x in items if x["l3"]), "n_l4": sum(1 for x in items if x["l4"]),
                "l4_ids": [x["id"] for x in items if x["l4"]], "n_l3_controls": len(l3c),
                "scoring": dict(plan16["scoring"], version=DG.DIAG17_VERSION, L1=plan16["scoring"]["L1"] + "。v17 で誤りの種類に原発話だけでは確定しない意味の確定・代理の項目への読み替えを足した",
                                L3="人物別記録（v15 と同じ 30 件の期待）。事前の記録が要る意味は対照 5 件（v16 の 4 件＋同じ希望の再要求）で、前・当巡・新しい証拠のない次巡",
                                conversion_context="評価側の変換に各発話の公開の案の履歴を渡す（C17-8）"),
                "versions": dict(plan16["versions"], score=SC.SCORE17_VERSION, diag=DG.DIAG17_VERSION, send=SD.SEND17_VERSION),
                "files": {"inputs（v16 のまま）": rel_root(INPUTS), "inputs_sha256": V.file_sha(INPUTS), "evaluator_only/diag17_expected.json": V.file_sha(EXPECTED)},
                "same_as_v16": {"order": True, "ids": [x["id"] for x in items] == plan16["ids"], "inputs": True, "system_prompt": True},
                "changes_ids": sorted({c["id"] for c in log}), "n_changes": len(log), "reserved_not_used": plan16["reserved_not_used"],
                "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検", "independent_human_annotation": "なし", "author_check": "なし"}}
        st_plan = write_once(PLAN17, plan)
        (PROT / "diag17.sha256").write_text("".join(f"{V.file_sha(PROT / n)}  {n}\n" for n in ("diag17_plan.json", "evaluator_only/diag17_expected.json")), encoding="utf-8")
        out["files"] = {"expected": st_exp, "plan": st_plan}
        crit["60 発話・12 系統・14 対・順番・新規 46／既存 14・L4 の代表例 5 件が v16 と同じ"] = len(items) == 60 and plan["order"] == plan16["order"] and len(pairs) == 14 \
            and plan["l4_ids"] == plan16["l4_ids"] and Counter(x["source"] for x in items) == Counter(x["source"] for x in e16["items"])
        # --- 3 変種（v17 の採点と v16 の採点）
        vrows = []
        for v in DG.variants17(items):
            x, x16 = by[v["id"]], by16[v["id"]]
            r17 = SC.diagnose_l1(v["evidence"], x["readings"])
            r16, er16 = SC.safe_call(SC16.diagnose_l1, v["evidence"], x16["readings"])
            row = {"id": v["id"], "kind": v["kind"], "label": v["label"], "expect_ok": v["expect_ok"], "v17_ok": r17["ok"], "v17_error_types": r17["error_types"], "expect_etype": v["expect_etype"],
                   "v17_as_expected": r17["ok"] == v["expect_ok"], "etype_as_expected": v["expect_etype"] is None or v["expect_etype"] in r17["error_types"],
                   "v16_ok": r16["ok"] if r16 else f"exception:{er16['error']}", "v16_error_types": r16["error_types"] if r16 else None}
            if x["l2"] and v["kind"] in ("correct", "alternative", "wrong", "unsettled", "proxy"):
                d, er = SC.safe_call(l2_detail, v["evidence"], x)
                d16, er2 = SC.safe_call(l2_detail, v["evidence"], x16, "empty_v16", SC16)
                row["L2_v17_public_history"] = d["final_ok"] if d else f"exception:{er['error']}"
                row["L2_v16_expect_v16_context"] = d16["final_ok"] if d16 else f"exception:{er2['error']}"
                if (v["id"], v["label"]) in L2_VARIANT_EXPECT:
                    row["L2_expect"] = L2_VARIANT_EXPECT[(v["id"], v["label"])]
                    row["L2_as_expected"] = row["L2_v17_public_history"] == row["L2_expect"]
            vrows.append(row)
        out["variants_l1"] = {"rows": vrows, "n": len(vrows), "by_kind": {k: {"n": sum(1 for r in vrows if r["kind"] == k), "v17_as_expected": sum(1 for r in vrows if r["kind"] == k and r["v17_as_expected"]),
                                                                          "v16_passed": sum(1 for r in vrows if r["kind"] == k and r["v16_ok"] is True)}
                                                                      for k in ("correct", "alternative", "wrong", "unsettled", "proxy", "undecidable")}}
        crit["変種: v17 の採点で正解・許容される別表現は全て合格、誤り・確定しない推論・代理の項目・判定不能は全て不合格"] = all(r["v17_as_expected"] for r in vrows)
        crit["変種: 不合格の主な誤りの種類を事前の見込みどおりに返す（範囲・確定しない推論・代理の項目・反応の対象・型の不正など）"] = all(r["etype_as_expected"] for r in vrows if not r["expect_ok"])
        crit["変種: v16 の採点は誤り・確定しない推論の一部を合格にし、許容すべき別表現の一部を不合格にしていた（直す前の状態の再現）"] = \
            any(r["v16_ok"] is True for r in vrows if r["kind"] in ("wrong", "unsettled")) and any(r["v16_ok"] is False for r in vrows if r["kind"] in ("alternative", "correct"))
        crit["L2 の変種（D15-46・47・48）: 公開の案の履歴の文脈で、対象の案（P002）・復元の参照の案（P001）を見て期待どおりに判定（今の案・前の案の受容は不合格）"] = \
            all(r.get("L2_as_expected") for r in vrows if "L2_expect" in r)
        # --- 4 60 の正解・変異
        gold_l1 = {x["id"]: SC.diagnose_l1(x["gold"], x["readings"])["ok"] for x in items}
        crit["正解の構造化出力は全 60 発話で v17 の L1 に合う"] = all(gold_l1.values())
        out["gold_l1_fail"] = [i for i, ok in gold_l1.items() if not ok]
        mut = {}
        for kind in C15.MUTATIONS:
            app, det = 0, 0
            for x in items:
                m = C15.mutate(x["gold"], kind)
                if m is None:
                    continue
                app += 1
                det += 0 if SC.diagnose_l1(m, x["readings"])["ok"] else 1
            mut[kind] = {"applicable": app, "detected": det}
        out["mutation"] = mut
        crit["変異（向き・比較・条件・持続性・数量・項目・空など）を v17 の採点で検出する（各変異で 1 件以上・空の根拠は必要な根拠のある全件）"] = all(v["detected"] > 0 for v in mut.values() if v["applicable"]) \
            and mut["empty_evidence"]["detected"] == sum(1 for x in items if all(r.get("required") for r in x["readings"]))
        # --- 5 変換の文脈（C17-8）: 空の履歴（v16）と公開の案の履歴（v17）の比較。正解の経路の L2・L3
        ctx_diff, gper, gper16ctx = [], {}, {}
        for x in items:
            a_ = interp(x["gold"], x, context="empty_v16")["events"]
            b_ = interp(x["gold"], x)["events"]
            if json.dumps(a_, ensure_ascii=False, sort_keys=True, default=str) != json.dumps(b_, ensure_ascii=False, sort_keys=True, default=str):
                ctx_diff.append(x["id"])
            if x["l2"]:
                gper[x["id"]] = l2_detail(x["gold"], x)
                gper16ctx[x["id"]] = l2_detail(x["gold"], x, context="empty_v16")
        C = ctx17()
        out["context"] = {"change": DG.CONTEXT_CHANGE17, "order": {b: C["cx"][b]["order"] for b in C["cx"]}, "order_v16": C["cx0"]["order"],
                          "prev_of_P002": C["cx"]["P002"]["X"].prev_of("P002"), "prev_of_P002_v16": C["cx0"]["X"].prev_of("P002"),
                          "gold_events_differ_ids": ctx_diff,
                          "gold_L2_differ_ids": [i for i in gper if gper[i]["final_ok"] != gper16ctx[i]["final_ok"]]}
        crit["変換の文脈: 公開の案の履歴（順番 P001・P002、P002 の前の案は P001）を渡し、正解のイベントが変わる発話を記録する（v16 の空の履歴との比較）"] = \
            C["cx"]["P002"]["order"] == ["P001", "P002"] and C["cx"]["P002"]["X"].prev_of("P002") == "P001" and isinstance(ctx_diff, list)
        gids = sorted(gper)
        out["L2_gold_path"] = l2_summary(gper, gids)
        out["L2_gold_path"]["final_fail_detail"] = {i: gper[i]["final_detail"] for i in gids if not gper[i]["final_ok"]}
        out["L2_gold_path_v16_context_with_v17_expect"] = l2_summary(gper16ctx, gids)
        out["L2_definitions"] = {"rules_off": RULES_OFF_NOTE, "fill_outcome": FILL_NOTE}
        crit["L2: イベントが必要な発話と禁止だけの発話を分け、R1 だけ・最終・規則を止めた再解釈を数え、補いの結果（直した・壊した・変化なし）を定義どおりに分ける"] = \
            out["L2_gold_path"]["requires_events"]["n"] > 0 and out["L2_gold_path"]["forbid_only"]["n"] > 0 and set(out["L2_gold_path"]["requires_events"]["fill"]) <= set(FILL_NOTE)
        l3 = {x["id"]: l3_item(x["gold"], x) for x in items if x["l3"]}
        l3v16 = {x["id"]: l3_item(x["gold"], x, context="empty_v16") for x in items if x["l3"]}
        out["L3_gold_path"] = {"n": len(l3), "n_ok": sum(1 for v in l3.values() if v["ok"]), "fail_ids": [i for i, v in l3.items() if not v["ok"]],
                               "v16_context_n_ok": sum(1 for v in l3v16.values() if v["ok"]), "differ_ids": [i for i in l3 if l3[i]["ok"] != l3v16[i]["ok"]]}
        crit["L3: 30 件の期待を保ち、正解の経路（公開の案の履歴）で判定する"] = len(l3) == 30
        # --- 6 L3 の対照（正解の経路）5 件と反復の基準
        tasks = [l3c_args(c, "expected", by[c["item_id"]]["gold"], by[c["item_id"]]["text"]) for c in l3c] + [l3c_args(c, "baseline_look", [], LOOK) for c in l3c if c.get("baseline")]
        with Pool(a.procs) as pool:
            r3 = pool.map(_l3c_task, tasks, chunksize=1)
        views_by = {(cid, path): views for cid, path, views, sec in r3}
        l3c_res = {}
        for c in l3c:
            vws = views_by[(c["id"], "expected")]
            chk, ok = l3c_judge(c, vws)
            row = {"item_id": c["item_id"], "meaning": c["meaning"], "checks": chk, "ok": ok}
            if c.get("baseline"):
                bv = views_by[(c["id"], "baseline_look")]
                row["baseline_compare"] = {"current_weights_same_as_baseline": vws[1]["weights_B"] == bv[1]["weights_B"], "next_weights_same_as_baseline": vws[2]["weights_B"] == bv[2]["weights_B"],
                                           "weights": {"current": vws[1]["weights_B"], "baseline_current": bv[1]["weights_B"]}}
                row["ok"] = ok and all(v for k, v in row["baseline_compare"].items() if k != "weights")
            l3c_res[c["id"]] = row
        out["L3_controls_gold_path"] = l3c_res
        crit["L3 の対照: 5 件（一時の優先・持続・取り下げ・訂正・同じ希望の再要求）を正解の経路で前・当巡・新しい証拠のない次巡まで確かめる（反復は基準の対話と重みを比べる）"] = \
            len(l3c_res) == 5 and "baseline_compare" in l3c_res["L3C17-5"]
        V.jdump(EVAL_DIR / "v1" / "l3c_gold_views.json", {"views": {f"{k[0]}|{k[1]}": v for k, v in views_by.items()}, "saved_at": now()})
        # --- 7 変更ごとの影響（分母・保存した模擬 M2 の判定の変化）
        m2_dir = OUT16 / "runs/pw-v16-20261221a/evaluator_only/mock_saved/M2"
        m2 = {}
        for r_ in SD.rows(m2_dir / "outputs.jsonl"):
            if isinstance(r_, dict) and r_.get("call_key"):
                m2[r_["call_key"]] = r_
        impact = []
        for cid_ in sorted({c["id"] for c in log}):
            x, x16 = by[cid_], by16[cid_]
            r_ = m2.get(cid_)
            c_ = SC.classify_row17(r_) if isinstance(r_, dict) and isinstance(r_.get("final"), dict) else {"class": "record_corrupt", "scorable": False, "evidence": None}
            row = {"id": cid_, "changes": [c["cid"] for c in log if c["id"] == cid_], "L2_group_v16": "requires_events" if SC.l2_requires_events(x16["l2"]) else ("forbid_only" if x16["l2"] else None),
                   "L2_group_v17": "requires_events" if SC.l2_requires_events(x["l2"]) else ("forbid_only" if x["l2"] else None), "n_readings_v16": len(x16["readings"]), "n_readings_v17": len(x["readings"]),
                   "M2_class": c_["class"]}
            if c_["scorable"]:
                ev = c_["evidence"] or []
                row["M2_L1_v16"] = SC16.diagnose_l1(ev, x16["readings"])["ok"]
                row["M2_L1_v17"] = SC.diagnose_l1(ev, x["readings"])["ok"]
            impact.append(row)
        out["change_impact"] = {"rows": impact, "denominators": "L1 の分母（計画 60・採点できる数）は応答の分類で決まり、期待の変更では変わらない。L2 の群の分母は D15-47 が禁止だけからイベントが必要へ移る。L3 の対照は 4→5 件。対は重点の発話を含まないので変わらない",
                                "L2_group_moves": [r["id"] for r in impact if r["L2_group_v16"] != r["L2_group_v17"]], "M2_L1_changed": [r["id"] for r in impact if "M2_L1_v16" in r and r["M2_L1_v16"] != r["M2_L1_v17"]]}
        crit["変更ごとに対象・理由・前後・分母への影響を保存する（L2 の群の移動・保存した模擬 M2 の判定の変化）"] = len(log) >= 10 and all(c.get("reason") and "before" in c and "after" in c for c in log)
        out["changes"] = {"n": len(log), "ids": sorted({c["id"] for c in log}), "rows": [{"cid": c["cid"], "id": c["id"], "field": c["field"], "source": c["source"], "reason": c["reason"]} for c in log],
                          "not_edited_but_checked": DG.CHANGES17_NO_EDIT, "context_change": DG.CONTEXT_CHANGE17["cid"]}
        out["authoring"] = {"author": "Claude（AI）", "checker": "Claude による自己点検（人手の確認ではない）", "independent_human_annotation": "なし", "author_check": "なし（開始条件にしない）",
                            "separation": "意味の一致（L1）・形式の適合（分類と欄の型）・変換後の利用可能性（L2・usable）を分けて判定する。原発話だけでは決まらない意味を確定した出力は unsettled_inference として不合格にし、"
                                          "複数の妥当な読みは読みとして並べて許容する"}
        res_ = head("V17-1", "spec（期待・指示文・採点の最終点検。無送信）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                    note="変種は採点器・変換器の確認で、LLM の抽出性能ではない。前後の期待の全文は evaluator_only/v1/v1_spec_detail.json")
        u.save("v1/v1_spec.json", res_)
        u.save_eval("v1/v1_spec_detail.json", {"changes": log, "variants": DG.variants17(items), "l2_gold": {i: {k: v for k, v in d.items() if k != "events"} for i, d in gper.items()},
                                               "l3_gold": l3, "l3_controls": l3c_res})
        u.criteria = crit
        u.findings = [f"変更 {len(log)} 件（{len(out['changes']['ids'])} 発話）＋変換の文脈 C17-8", f"変種 {len(vrows)} 件（v17 の見込みどおり {sum(r['v17_as_expected'] for r in vrows)}）",
                      f"正解のイベントが文脈で変わる発話 {ctx_diff}", f"L2 正解の経路: 必要 {out['L2_gold_path']['requires_events']['final_ok']}/{out['L2_gold_path']['requires_events']['n']}・禁止だけ {out['L2_gold_path']['forbid_only']['final_ok']}/{out['L2_gold_path']['forbid_only']['n']}",
                      f"L3 正解の経路 {out['L3_gold_path']['n_ok']}/{out['L3_gold_path']['n']}", "L3 の対照: " + ", ".join(f"{k}={'OK' if v['ok'] else 'NG'}" for k, v in l3c_res.items())]
        u.unverified = ["実LLM の構造化出力（未送信）", "期待の独立した人による注釈・作成者の確認（なし）"]
    show(crit)
    print(json.dumps(out["variants_l1"]["by_kind"], ensure_ascii=False))
    print(json.dumps({k: out[k] for k in ("context", "L2_gold_path", "L3_gold_path")}, ensure_ascii=False, default=str)[:3000])
    print(json.dumps(l3c_res, ensure_ascii=False, default=str)[:2000])
    print(json.dumps(out["change_impact"], ensure_ascii=False)[:2000])


COMMANDS = {"init": cmd_init, "progress": cmd_progress, "v1": cmd_v1, "score": cmd_score}


def main():
    try:
        import spatial_step2_pw_v17_b as P2
        COMMANDS.update(P2.COMMANDS)
    except ImportError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(set(COMMANDS) | {"v2", "v3", "mock", "u10", "final", "analysis", "posthoc", "endcheck", "manifest"}))
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--run", default=None)
    ap.add_argument("--source", default=None)
    ap.add_argument("--design", default=None)
    ap.add_argument("--label", default=None)
    ap.add_argument("--fast", action="store_true", help="score: L3 の対照・L4 を省く")
    a = ap.parse_args()
    if a.cmd not in COMMANDS:
        raise SystemExit(f"{a.cmd} は未実装（spatial_step2_pw_v17_b.py）")
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
