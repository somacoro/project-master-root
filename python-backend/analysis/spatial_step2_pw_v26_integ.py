"""pw-dev-v26 V26-6: 修正に関係する統合確認（対話の実行系での通し・中断と再開・ID の照合・重複計上・情報境界・変更のない処理との対応）。模擬の送信だけで、研究 API を使わない。"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
import spatial_step2_pw_v25_refs as RF  # noqa: E402  読むだけ

sys.argv = _ARGV
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402
from plaza_backend.consensus_w26 import support26 as SP26  # noqa: E402

V, SM, UNIT = M.V, L.SM, "V26-6_integ"
FILES_I = M.FILES + (L.__file__, __file__, I26.__file__, SP26.__file__)
IMPL_I = ("python-backend/analysis/spatial_step2_pw_v26_integ.py", "python-backend/plaza_backend/consensus_w26/support26.py")
SUPPORT = ("places26.py", "interpret26.py", "pipeline26.py", "downstream26.py", "support26.py")
EVAL_ONLY = ("paving26", "trace26", "cases26", "evaluate26", "evaluate25", "evaluate18", "wish_register", "_expect")
ACC = {"type": "acceptance", "span": "この案で賛成です。", "scope": {"type": "none", "labels": [], "logic": None, "text": None}, "persistence": "this_proposal", "proposal_ref": {"reference": "current", "label": None}, "change_marker": False, "understanding": "full"}
CRASH_RC = {"after_response_saved": SM.T25.CRASH_CODES24["after_response_saved"]}
COND = {"request": "【7】", "prereg": "prereg_v26.json の units.V26-6_integ",
        "dialogue": "模擬の本人役が、保存した初発の公開発話（X・Y）を述べ、I′ の模擬が v25 の保存応答を返す。方式 B・提案 1 件。次の巡は 2 人とも受容（人工）。支援処理は support26（規則は全て有効）。送信は偽の通信・隔離した台帳だけ。B の自然対話ではない",
        "runs": {"A": "中断なし", "R": "round0-Y の応答を保存した直後に別プロセスごと落とし、同じ保存先で再開"},
        "all_five": "保存応答 5 件を 1 つの記録に続けて入れ、重複の計上だけを見る（選択はしない。続いた B の対話とは扱わない）", "body_check": "5 発話の I′ の送信予定本文のハッシュが、v25 で固定した値（v6_ready）と同じ（指示文・仕様・語彙の変更なし）",
        "reused": {"失敗の区分・停止・再開（9 事例ほか）": "v25 V25-1（2 回目の不合格と再実行の記録を含む）", "照合の違反の対照": "v25 V25-2", "境界の違反 9 種": "v25 V25-5（1・2 回目の I6 不合格の記録を含む）", "送信・承認・台帳": "v25 V25-6。v26 で変えていない（consensus_w25 と w24 のハッシュが開始時と同じ）"},
        "criteria": ["I1 規則を全て無効で旧保存値と一致（V26-1 の R1）", "I2 対話の実行系で動かした記録・重み・選択が、下流だけの計算（r0_on）と同じ", "I3 複数場所・同じ希望の重複計上がない（重みは項目ごとに 1 つ・比較 0・同じ水準は 1 件として数える）", "I4 中断して再開した結果が中断なしと同じで、応答を得た呼び出しを送り直さない。基準案・提示案・反応先の照合が全て成立",
                     "I5 支援側の部品が評価側の部品・資料を読み込まない。保存物の走査に一致がない。実台帳が開始時と同じ", "I6 I′ の送信予定本文が v25 と同じ。変更のない処理は、対応する旧い確認記録がある"]}


def scripts():
    texts = {u["utterance_id"]: u["text"] for u in SM.source_state()["utterances"]}
    turn = lambda uid: {"text": texts[uid], "evidence": L.evidence(uid), "choice": None}  # noqa: E731
    acc = {"text": "この案で賛成です。", "evidence": [ACC], "choice": "accept"}
    return {p: [turn(f"round0-{p}"), dict(acc)] for p in L.PERSONS}


def textmap():
    return {t["text"]: t["evidence"] for ts in scripts().values() for t in ts}


def build(d, crash=None):
    o = {"plan": [["N1x3_r1", ["B"]]], "max_proposals": 1, "support": "real", "save_bodies": True, "model_over": {"I": {"max_completion_tokens": SM.CT.OUTPUT_CAP25}}}      # 土台の v24 の構成は 1,200。v25 と同じ上限に合わせる
    if crash:
        o["crash"] = crash
    return SM.Sim25(Path(d), o, scripts(), textmap(), make_support=lambda S, dl, m: SP26.make_support26(S.E, SM.EN.KB.INT12, cs_name=S.E["cs"], spec_cs=None, modes=("B",), iprime_version=IP16.IPRIME16_VERSION, origin="mock", row_hook=SM.table_hook25(Path(d), dl, m), rules26=I26.RULES26_ON))


def run_one(x):
    name, root = x
    d = Path(root) / name
    rc = None
    if name == "R":
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "child", str(d), json.dumps({"point": "after_response_saved", "role": "I", "nth": 2})], cwd=str(HERE.parent), env=dict(os.environ, PLAZA_API_DISABLED="1"), capture_output=True, text=True, stdin=subprocess.DEVNULL)
        rc = p.returncode
        if not (d / "ledgers/journal.jsonl").exists():
            raise RuntimeError(p.stderr[-1500:])
    s = build(d)
    r = s.run()
    st = V.load(d / "states/N1x3_r1_B_state.json")
    ref = next(x for x in (V.load(p) for p in RF.DIR.glob("*.json")) if x["first_base"] == "P000")
    tab = SM.load_table25(d, "N1x3_r1", "B", "P001")
    m = SM.MT25.match_attempt25(st, 0, ref, tab, s.E["sc"], s.E["st0"], L.PERSONS, "B", SM.persona_bodies25(d, "B", "N1x3_r1"))
    tr = st["support_trace"]["P001"]
    j = SM.rows(d / "ledgers/journal.jsonl")
    ok = [f"{x['call_id']}:{x['attempt']}" for x in j if x.get("status") == "ok"]
    p1 = next(p for p in st["proposals"] if p["proposal_id"] == "P001")
    return name, {"crash_rc": rc, "halted": (r["halted"] or {}).get("reason"), "terminated": st["terminated"], "http_calls": len(SM.rows(d / "final_bodies/http_log.jsonl")), "ok_calls": len(ok), "ok_unique": len(set(x.rsplit(":", 1)[0] for x in ok)) == len(ok), "match": {k: m[k]["status"] for k in ("base_id", "reference_set", "named", "candidates", "applied", "presented", "reaction")}, "not_matched": m["not_matched"],
                  "cand_id": p1.get("cand_id"), "ops_text": p1.get("ops_text"), "state_sha": M.sig16(p1["state"]), "base_of_P001": p1.get("base_proposal_id"), "weights": tr["weights"]["B"], "table_weights_same": tab["weights"] == tr["weights"]["B"], "conditions": tr["conditions_at_choice"]["B"], "normalized26": [[x["utterance_id"], [y["rule"] for y in x.get("normalized26") or []]] for x in tr["interpretation"]],
                  "reactions": {u["utterance_id"]: [u["reaction_choice"], u["reaction_to"]] for u in st["utterances"] if u["reaction_choice"]}, "scan_ok": s.saved_scan()["ok"], "versions": st["proposals"][0].get("provenance") or {}}


def all_five():
    rec = L.interpret_only(L.UTTS, L.ON)
    r = rec["rounds"][-1]
    out = {}
    for p in L.PERSONS:
        a, d = r["records_after"][p], r["records_detail26"][p]
        act = [w for w in d["wishes"] if w["status"] == "active"]
        keys = [(w["item"], w["key"]) for w in act]
        lv = [(x["target"]["item"], (x["target"].get("scope") or {}).get("label"), x["level"]["bound"], x["level"]["value"], x["utterance_id"]) for x in d["levels"]]
        out[p] = {"active": sorted(map(list, keys)), "unique_keys": len(set(keys)) == len(keys), "restated": {f"{w['item']}|{w['key']}": w["utterance_ids"] for w in act if len(w["utterance_ids"]) > 1}, "weights": a.get("weights_B"), "weight_keys": sorted(a.get("weights_B") or {}), "items": sorted({w["item"] for w in act}), "levels": sorted(map(list, lv), key=str), "n_comparisons": d["n_comparisons"]}
    return out


def static_imports():
    pk = HERE.parent / "plaza_backend/consensus_w26"
    out = {}
    for f in SUPPORT:
        t = (pk / f).read_text(encoding="utf-8")
        out[f] = sorted(e for e in EVAL_ONLY if re.search(rf"^\s*(?:from|import)\b.*\b{re.escape(e)}\b", t, re.M))
    return out


def body_check():
    x = json.dumps(V.load(M.latest(M.RUN25 / "v6/v6_ready.json")), ensure_ascii=False)
    t = SM.inputs_table(SM.inputs25(L.env()))
    return {u: {"final_sha16": v["final_sha"][:16], "same_as_v25": v["final_sha"] in x} for u, v in t.items()}


def cmd_integ(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_I, impl_files=IMPL_I, implemented="対話の実行系（support26）での通し・中断と再開・照合・重複計上・境界") as u:
        led0 = V.file_sha(SM.REAL_LEDGER)
        M.TMP.mkdir(parents=True, exist_ok=True)
        root = tempfile.mkdtemp(prefix="pw26integ_", dir=str(M.TMP))
        r0 = L.run_jobs(["r0_on"], 1)["r0_on"]
        with ProcessPoolExecutor(2) as ex:
            res = dict(ex.map(run_one, [("A", root), ("R", root)]))
        five, imp, body = all_five(), static_imports(), body_check()
        v1 = V.load(M.latest(M.RUN26 / "v1/v1_repro.json"))
        ss = V.load(M.PROT / "start_state_pw_v26.json")
        same_code = all(V.file_sha(M.ROOT / p) == h for p, h in ss["code_sha256"].items() if "consensus_w24/" in p or "consensus_w25/" in p)
        old = V.load(M.RUN25 / "progress.json")["units"]
        reused = {k: {"status": old[k]["status"], "criteria": (old[k].get("criteria") or {})} for k in ("V25-1_fail", "V25-2_match", "V25-5_integ", "V25-6_ready")}
        a_, r_ = res["A"], res["R"]
        same = {k: a_[k] == r_[k] for k in ("cand_id", "ops_text", "state_sha", "weights", "conditions", "reactions", "http_calls", "match", "terminated")}
        c = COND["criteria"]
        u.criteria = {c[0]: all(all(v.values()) for v in v1["compare"].values()), c[1]: a_["weights"] == r0["weights"] and [q for q in r0["chosen"].split("_")[1:]] == [q for q in a_["cand_id"].split("_")[1:]], c[2]: all(v["unique_keys"] and v["weight_keys"] == v["items"] and v["n_comparisons"] == 0 for v in five.values()),
                      c[3]: all(same.values()) and r_["crash_rc"] == CRASH_RC["after_response_saved"] and not a_["not_matched"] and not r_["not_matched"] and a_["ok_unique"] and r_["ok_unique"] and not a_["halted"] and not r_["halted"], c[4]: not any(imp.values()) and a_["scan_ok"] and r_["scan_ok"] and V.file_sha(SM.REAL_LEDGER) == led0 == ss["ledger"]["sha256"],
                      c[5]: all(v["same_as_v25"] for v in body.values()) and same_code and all(v["status"] == "done" for v in reused.values())}
        u.save("v6/v6_integ.json", M.head(UNIT, "integration_mock", FILES_I, criteria=dict(u.criteria), runs=res, same_after_resume=same, all_five=five, support_imports=imp, iprime_bodies=body, reused=reused, old_code_same=same_code, real_ledger_same=V.file_sha(SM.REAL_LEDGER) == led0,
                                           note="模擬の本人役・保存応答の再入力による機構の確認。B の自然対話ではない"))
        u.findings = [f"通し（B・提案 1 件）: 選択 {a_['ops_text']}・照合 {a_['match']}", f"中断と再開の一致 {same}"]
        shutil.rmtree(root)
    M.show(u.criteria)
    print(json.dumps({"runs": res, "same": same, "five": five, "imp": imp, "body": body, "reused": reused}, ensure_ascii=False)[:6000])


COMMANDS = {"integ": cmd_integ}
if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "child":
    build(sys.argv[2], json.loads(sys.argv[3])).run()
