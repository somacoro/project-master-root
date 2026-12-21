"""pw-dev-v21: 希望の記録と一時的な優先の局所修正（依頼【3】。V21-3）。研究 API を使わない（台本の本人役・模擬の I′・実際の runner20・support21・pipeline21・候補生成・選択・適用）。

  records       … ① 数量のない今回限りの操作の依頼（PH20-1）: 解釈 → 事象 → 人物別記録 → 達成条件 → 期限切れと未達の記録 → 評価側の判定、を 8 対話で確かめる（v20 の保存した状態との回帰を含む）
                  ② 一時的な優先（PH20-3）: 表明の巡・基準案・配置のない試行・次の有効案・変更なしの有効案・言い直し・継続の優先、を 5 対話で確かめ、支援側の適用期間と評価側の判定（v20・v21）を比べる
                  ③ v20 の数量の読みの 6 形: 誤った水準を当てなかったことと、数量の意味まで判定できたことの区別
  records_trial … 条件を書く前の試し（一時領域。結果は dev_trials に件数だけ残す）
"""
import copy
import hashlib
import json
import logging
import os
import shutil
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ（台本の部品・模擬の本人役）
import spatial_step2_pw_v21 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w18 import evaluate18 as E18  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import evaluate20 as E20  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w21 import evaluate21 as E21  # noqa: E402
from plaza_backend.consensus_w21 import interpret21 as I21  # noqa: E402
from plaza_backend.consensus_w21 import support21 as SP21  # noqa: E402

R18, R19 = TU.R18, TU.R19
V, KB, H = M.V, R18.KB, R18.H
T, W = R18.T, R18.W
OPEN, RX, RY, ACCEPT = R18.OPEN, R18.RX, R18.RY, R18.ACCEPT
FILES_R = M.FILES + (__file__,)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v21_rec.py", "python-backend/analysis/spatial_step2_pw_v21_gen.py", "python-backend/plaza_backend/consensus_w21/interpret21.py", "python-backend/plaza_backend/consensus_w21/pipeline21.py",
          "python-backend/plaza_backend/consensus_w21/support21.py", "python-backend/plaza_backend/consensus_w21/evaluate21.py")
TMP3 = M.TMP / "v3_records"
RUN20 = M.OUT20 / "runs" / "pw-v20-20261222a"

TT_PLUS = TU.TT_X
TT_MINUS = T("今回は新しい木を減らしてほしいです。", [W("planted_trees", "今回は新しい木を減らしてほしい", direction="-", pers="this_turn", t="op_request")], "request_change")
TT_QMINUS = T("今回は屋根の下の席を2席減らしてほしいです。", [W("covered_seats", "今回は屋根の下の席を2席減らしてほしい", direction="-", pers="this_turn", t="op_request", q={"value": 2, "unit": "席", "mode": "delta"})], "request_change")
TT_MAINTAIN = T("今回は屋根の下の席を今のままにしてほしいです。", [W("covered_seats", "今回は屋根の下の席を今のままにしてほしい", direction="maintain", pers="this_turn", t="op_request")], "request_change")
DOUBLE = T("屋根の下で座れる場所がほしいです。今回はまず屋根の下の席を増やしてほしいです。",
           [W("covered_seats", "屋根の下で座れる場所がほしい"), W("covered_seats", "今回はまず屋根の下の席を増やしてほしい", pers="this_turn", t="op_request")], "request_change")
REPEAT = T("今回はもう一度、屋根の下の席を増やしてほしいです。", [W("covered_seats", "今回はもう一度、屋根の下の席を増やしてほしい", pers="this_turn", t="op_request")], "request_change")
SIT = TU.SIT_X
SIT_REV = T("やっぱり今回は屋根の下の席より中央の芝生を優先してほしいです。", [H.CMP("lawn_area", "covered_seats", "やっぱり今回は屋根の下の席より中央の芝生を優先してほしい", "this_turn", "situational_priority")], "request_change")
PERSIST = T("今後も中央の芝生より屋根の下の席を優先してほしいです。", [H.CMP("covered_seats", "lawn_area", "今後も中央の芝生より屋根の下の席を優先してほしい", "persistent", "importance_comparison")], "request_change")
YS = [OPEN["Y"], RY[0], RY[0], ACCEPT, ACCEPT, ACCEPT]


def XS(*lines):
    return [OPEN["X"]] + list(lines) + [ACCEPT] * (6 - 1 - len(lines))


SCRIPTS21 = {"tt_plus": {"X": XS(TT_PLUS, RX[1]), "Y": YS}, "tt_minus": {"X": XS(TT_MINUS, RX[1]), "Y": YS}, "ttq": TU.SCRIPTS20["ttq"], "normal": TU.SCRIPTS20["normal"], "double_repeat": {"X": XS(DOUBLE, REPEAT), "Y": YS},
             "qty_minus": {"X": XS(TT_QMINUS, RX[1]), "Y": YS}, "tt_maintain": {"X": XS(TT_MAINTAIN, RX[1]), "Y": YS}, "sit": {"X": XS(SIT, RX[1]), "Y": YS}, "sit_rev": {"X": XS(SIT, SIT_REV), "Y": YS}, "persist": {"X": XS(PERSIST, RX[1]), "Y": YS}}
# 対話: (名前, 台本, 注入 {試行 ID: no_candidates・base_only})
D_CASES = [("D1_tt_plus", "tt_plus", {}), ("D2_tt_plus_nolayout", "tt_plus", {"P002": "no_candidates"}), ("D3_tt_plus_nochange", "tt_plus", {"P002": "base_only"}), ("D4_tt_minus_count", "tt_minus", {}),
           ("D5_ttq_regression", "ttq", {}), ("D6_normal_regression", "normal", {}), ("D7_double_repeat", "double_repeat", {}), ("D8_tt_maintain", "tt_maintain", {}), ("D9_qty_minus_upstream", "qty_minus", {})]
S_CASES = [("S1_sit_normal", "sit", {}), ("S2_sit_nolayout", "sit", {"P002": "no_candidates"}), ("S3_sit_nochange", "sit", {"P002": "base_only"}), ("S4_sit_nolayout_reversal", "sit_rev", {"P002": "no_candidates"}),
           ("S5_persistent", "persist", {})]
QFORMS = [("QD04_wish_delta", "新しい木をあと1本植えてほしいです。", "増分"), ("QD11_op_delta_hon", "今回は新しい木をあと1本植えてほしいです。", "増分"), ("QD12_op_per_scope_bench_real", "東側にも西側にもベンチを1台ずつ置いてほしいです。", "単位（台数と席数）"),
          ("QD23_op_min_bench_old", "今回はベンチを少なくとも3台にしてほしいです。", "単位（台数と席数）"), ("QD13_op_per_scope_tree", "東側にも西側にも屋根を1基ずつ置いてほしいです。", "範囲ごと"), ("QD20_wish_maintain", "新しい木は今の数のままにしてほしいです。", "維持")]

COND = {
    "request": "【3】（RES-03・IMP-03・IMP-04）",
    "purpose": "① 数量のない今回限りの操作の依頼が事象・記録・拒否のどれにも残らない経路（PH20-1）を別版で直し、解釈から評価までを確かめる。② 一時的な優先の有効期間（PH20-3）を、支援側の適用の記録と、公開履歴だけからの評価側の判定で比べる。③ v20 の数量の読みの 6 形の区別",
    "materials": {"path": "台本の本人役（TU.persona_mock20）・模擬の I′（台本の構造化出力）・runner20・support21（pipeline21・interpret21）・CS0・方式 B。応答は模擬で、選択・適用は実処理",
                  "v20_saved": "runs/pw-v20-20261222a/v2・v2b の保存した状態（読むだけ。C09・C10・C11・C01・T01 の B）", "public_private": "評価側の判定は公開の欄（発話・試行の記録・提示した配置）と公開の測定だけ。支援側の内部記録は比較の相手としてだけ使う"},
    "fix": {"interpret21": "op_request（v13 の項目）で事象のないもの: 数量なし・向き＋／−／維持・基準案の値を測れる → op_goal（goal_type=direction。数量は補わない。基準案より大きい／小さい／下回らないで判定）。それ以外 → held13（保留の記録。適用しない）",
            "support_rule_kept": "今回限りの依頼・一時的な優先は、発話の時点の基準案が処理の基準案である間だけ有効（v20 までと同じ）。発話の時点と適用期間の記録を足した（this_turn_timeline21）",
            "evaluate21": "評価側の今回限りの表明の有効期間: 述べた巡の試行から次の有効案まで（配置のない試行をまたぐ）。v20 までは述べた巡だけ"},
    "dialogues": {"D": [{"name": c[0], "script": c[1], "inject": c[2]} for c in D_CASES], "S": [{"name": c[0], "script": c[1], "inject": c[2]} for c in S_CASES]},
    "expected": {
        "D1_tt_plus": "巡 1 の X の依頼が向き付きの依頼（＋）になり、P002 の選択の達成条件に入る。P002（有効案）の後の選択には入らない。継続の希望・水準は作らない",
        "D2_tt_plus_nolayout": "P002 が候補なし。依頼は P003 の選択（同じ基準案 P001）の達成条件に入り、P003 の後は入らない",
        "D3_tt_plus_nochange": "P002 が変更なしの有効案。依頼は P002 の選択の達成条件に入り、P003 の選択には入らない。P002 の時点の未達の記録に残る",
        "D4_tt_minus_count": "数える項目の減少の依頼（数量なし）が向き付きの依頼（−）になる",
        "D5_ttq_regression": "数量つきの依頼は v21 で足す事象がなく、提案の配置の鍵が v20 の保存した T01（B）と同じ",
        "D6_normal_regression": "今回限りの依頼のない対話は v21 で足す事象がなく、提案の配置の鍵が v20 の保存した C01（B）と同じ",
        "D7_double_repeat": "同じ発話の継続の希望と今回限りの依頼: 依頼は 1 件だけ足され、継続の希望の事象は v20 と同じ数。次の巡の同じ依頼は、新しい基準案に 1 件だけ（前の基準案の依頼は使われない）",
        "D8_tt_maintain": "維持の今回限りの依頼（数量なし）が向き付きの依頼（維持。基準案を下回らない）になる",
        "D9_qty_minus_upstream": "数量つきの減少の依頼は、上流（interpret15 の単位の規則）で未対応の記録になる。v21 は何も足さず、op_goal は作らない（条件の前の試しで分かった。黙って落ちる形ではない）",
        "function_controls": "解釈の関数の対照: 基準案の値を測れない依頼 → 保留の記録（held13）。既に事象がある依頼 → 足さない。継続の希望（wish）→ 足さない",
        "v20_silent": "v20 の保存した C09・C10 では、巡 1 の X の依頼の事象 0・記録 0（PH20-1 の再確認）",
        "S1_sit_normal": "支援側: P002 の選択で有効、P003 の選択で無効。評価側（v21・v20 とも）: 巡 1 で重点、巡 2 で重点でない",
        "S2_sit_nolayout": "支援側: P002（候補なし）・P003 の選択とも有効。評価側 v21: 巡 1・2 とも重点（巡 2 は持ち越し）。評価側 v20: 巡 2 は重点でない（支援側との不一致）",
        "S3_sit_nochange": "支援側: P002 の選択で有効、P003 で無効（変更なしの有効案で期限切れ）。評価側 v21: 巡 2 は重点でない",
        "S4_sit_nolayout_reversal": "評価側 v21: 巡 2 の重点は言い直した側（中央の芝生）。支援側の扱いはそのまま記録し、評価側と違えば不一致として保存する（期待は置かない）",
        "S5_persistent": "継続の優先: 支援側は P002・P003 の選択とも比較を使う。評価側は巡 1・2 とも重点（継続）",
        "qforms": "6 形とも評価側は数量の水準を当てない（5 形は向きだけ、1 形は維持）。数量の意味（増分・範囲ごと・台数）までの判定は 6 形のどれも行っていない"},
    "criteria": ["R1 v20 の保存した C09・C10 で、数量のない今回限りの依頼の事象・記録が 0（PH20-1 の経路の再確認）", "R2 D1〜D4・D8: 依頼が向き付きの今回限りの依頼になり、期待した選択の達成条件に入り、次の有効案の後は入らない（数量を補わない）",
                 "R3 D9: 数量つきの減少の依頼が上流の未対応の記録に残り、v21 は足さない。関数の対照 3 件が期待どおり。9 対話の全ての op_request が、事象（依頼・未対応・保留・不採用）のどれかに残る",
                 "R4 D5・D6: 足す事象がなく、提案の配置の鍵の列が v20 の保存値と同じ（回帰）", "R5 D7: 今回限りの依頼は基準案ごとに 1 件で、継続の希望に変わらない（継続の希望・水準の事象の数は interpret21 を切った時と同じ）",
                 "R6 D1〜D4・D7・D8: 評価側の判定（公開の発話と測定だけ）が全ての今回限りの依頼にあり、支援側の未達の記録との一致・不一致を保存した", "R7 S1〜S3・S5: 支援側の適用期間が期待どおり（次の有効案まで有効・変更なしの有効案で期限切れ）で、発話の時点と適用期間の記録がある",
                 "R8 S1〜S3・S5: 評価側 v21 の判定が期待どおり。S2 で v20 の評価側と支援側の不一致を再現し、v21 で一致する", "R9 S4: 言い直しの後の評価側 v21 の重点が言い直した側になり、支援側との一致・不一致を保存した",
                 "R10 6 形の区別: 全てで水準を当てず、数量の意味までの判定をしていないことを表にした", "R11 全ての対話が終了し、技術失敗・状態不一致がない"],
    "not_claimed": "模擬の構造化出力での機構の確認。実 LLM の抽出がこの形（op_request・this_turn）を出すかは別。有効期間の規則・向き付きの依頼の採用は判断事項。数量処理・満足度関数は変えていない",
}


def _sha(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def textmap21():
    m = TU.textmap20()
    for sc in SCRIPTS21.values():
        for ts in sc.values():
            for t in ts:
                if t.get("text"):
                    m[t["text"]] = t["evidence"]
    return m


def run_one21(args):
    """一つの対話（方式 B）を実行する。rules21: interpret21 の切替（D7 の比較用）。"""
    case, script_key, inject, run_dir, rules21 = args
    run_dir = Path(run_dir)
    t0 = time.time()
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"{case}.jsonl")
    T_ = RN19.Transport19(ledger, R18.markers18(), max_attempts=2, budget=R19.BUDGET0)
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{case}.jsonl")
    ii = R18.make_render18(run_dir, case)(R18.env18()["st0"], "P000")
    keep = []
    sup = SP21.make_support21(R18.env18(), KB.INT12, cs_name="CS0", spec_cs=None, iprime_version=IP16.IPRIME16_VERSION, origin="mock", keep=keep, inject=inject, rules21=rules21)
    resp = {"P": rec.wrap("P", TU.persona_mock20(SCRIPTS21[script_key])), "I": rec.wrap("I", R18.iprime_mock18(textmap21())), "FH": rec.wrap("FH", R19.fh_mock19())}
    cfg = R18.make_cfg18(case, "B", "early", run_dir, rec, ii, max_proposals=10, responders=resp, support=sup)
    cfg["meta_base"] = dict(cfg["meta_base"], impl=RN20.RUNNER20_VERSION, condition="v21-records-check")
    cfg["initial_state_key"] = R19.KY.state_key(R19.SW.State.from_json(R18.env18()["st0"]))
    cfg["max_consecutive_no_layout"] = 2
    R = RN20.Runner20(cfg, T_)
    s = R.run()
    return case, {"terminated": s["terminated"], "sec": round(time.time() - t0, 1), "support_sec": [k_["sec"] for k_ in keep], "state_path": str(run_dir / "states" / f"{case}_B_state.json")}


def load_state(run_dir, case):
    return json.loads((Path(run_dir) / "states" / f"{case}_B_state.json").read_text(encoding="utf-8"))


def conds_x(tr, person="X"):
    """選択の時点の達成条件のうち、今回限りの依頼（op_goal）の行。"""
    cc = (tr.get("conditions_at_choice") or {}).get("B")
    rows = cc if isinstance(cc, list) else (cc or {}).get("conditions") or (cc or {}).get("rows") or []
    return [{"record_kind": c.get("record_kind"), "item": c.get("item"), "scope_key": c.get("scope_key"), "met": c.get("met"), "skipped": c.get("skipped"), "utterance_id": c.get("utterance_id"), "valid": c.get("valid")}
            for c in rows if isinstance(c, dict) and c.get("source") == "op_goal" and c.get("person") == person]


def summarize(s):
    """状態から、今回限りの項目に関わる記録を取り出す（通常領域に書ける形）。"""
    tr = s["support_trace"]
    calls = {}
    for nid in sorted(tr):
        t = tr[nid]
        calls[nid] = {"base": t["plan"][-1]["base_id"], "interpretation": [{"utterance_id": x["utterance_id"], "n_events": x.get("n_events"), "added21": x.get("added21")} for x in t["interpretation"]],
                      "op_goal_conditions_X": conds_x(t), "n_candidates": (t.get("candidates") or {}).get("n"), "candidate_set": t.get("candidate_set"),
                      "unmet_expired": [{k: r.get(k) for k in ("person", "item", "utterance_id", "record_kind", "value", "from_proposal", "chosen_proposal", "round", "status")} for r in (t.get("unmet_expired") or {}).get("rows") or []],
                      "effective_X": {k: ((t.get("effective_this_turn") or {}).get("X") or {}).get("used_in_selection", {}).get(k) for k in ("op_goals_usable", "situational_applied", "comparisons_applied", "situational_conflicts", "situational_set_aside")},
                      "weights_B_X": ((t.get("weights") or {}).get("B") or {}).get("X"), "chosen": (t.get("chosen") or {}).get("B")}
    last = tr[sorted(tr)[-1]] if tr else {}
    return {"attempts": [{"proposal_id": a["proposal_id"], "round": a["round"], "class": a["class"], "valid": a["valid"], "base": a["base"]} for a in s["attempt_log"]],
            "proposal_state_keys": [p.get("state_key") for p in s["proposals"]], "terminated": (s.get("terminated") or {}).get("reason"), "calls": calls, "timeline": last.get("this_turn_timeline21"),
            "records_X_op": [r for r in (last.get("records_export") or {}).get("X") or [] if isinstance(r, dict) and r.get("type") in ("op_goal", "held", "unsupported", "held13")]}


def measurer():
    E = R18.env18()
    return E["measurer"], E["st0"]


def eval_requests(s):
    Mz, st0 = measurer()
    from plaza_backend.consensus_w import scene_w as SW
    props = [dict(p, state=SW.State.from_json(p["state"]) if p.get("state") else None) for p in s["proposals"]]
    return E21.this_turn_requests21(E18.wishes_of, s["utterances"], "X", s["attempt_log"], props, SW.State.from_json(st0), Mz)


def eval_focus(s):
    n = max(int(a["round"][5:]) for a in s["attempt_log"]) + 1 if s["attempt_log"] else 1
    return E21.focus_timeline21([u for u in s["utterances"] if u.get("text")], "X", s["attempt_log"], n)


def v20_silent():
    out = {}
    for case in ("C09_thisturn_nolayout", "C10_thisturn_nochange"):
        s = json.loads((RUN20 / "v2" / "sim" / "main" / "states" / f"{case}_B_state.json").read_text(encoding="utf-8"))
        per = {}
        for aid, tr in s["support_trace"].items():
            it = next((x for x in tr["interpretation"] if x["utterance_id"] == "round1-X"), None)
            per[aid] = {"n_events": (it or {}).get("n_events"), "records": sum(1 for q in ("X", "Y") for r in tr["records_export"].get(q) or [] if "round1-X" in (r.get("utterance_ids") or []) or r.get("utterance_id") == "round1-X")}
        out[case] = per
    return out


def run_cases(cases, base, procs, rules21=None):
    from multiprocessing import Pool
    tasks = [(c[0], c[1], c[2], str(base), rules21) for c in cases]
    res = {}
    with Pool(min(procs, len(tasks))) as pool:
        for case, r in pool.imap_unordered(run_one21, tasks, chunksize=1):
            res[case] = r
            print(f"  {case}: {(r['terminated'] or {}).get('reason')} {r['sec']}s", flush=True)
    return res


def qforms():
    rows = []
    for qid, text, form in QFORMS:
        u = [{"utterance_id": "round0-X", "person": "X", "round": 0, "text": text}]
        fp = E20.focus_public20(u, "X", 0)
        w = (fp.get("wishes") or [{}])[0]
        lvl, why = E20.level_if_focus(w) if w else (None, None)
        lvl_unguarded, _ = E20.level_if_focus(w, guarded=False) if w else (None, None)
        rows.append({"id": qid, "form": form, "item": w.get("item"), "direction": w.get("direction"), "quantity_in_text": bool(w.get("quantity")), "guard": w.get("level_guard20"), "maintain_read": w.get("direction") == "maintain",
                     "level_applied": lvl is not None, "level_without_guard": lvl_unguarded, "wrong_level_avoided": lvl is None, "evaluator_judges": "maintain（基準案を下回らない）" if w.get("direction") == "maintain" else "direction_only（向きの変化）",
                     "quantity_meaning_judged": False})
    return rows


def _d_checks(name, sm, ev):
    c = sm["calls"]
    r1 = lambda nid: next((x for x in (c.get(nid) or {}).get("interpretation") or [] if x["utterance_id"] == "round1-X"), {})  # noqa: E731
    added = lambda nid, act: [a for a in (r1(nid).get("added21") or []) if a.get("action") == act]  # noqa: E731
    has = lambda nid: [x for x in (c.get(nid) or {}).get("op_goal_conditions_X") or [] if x.get("utterance_id") == "round1-X"]  # noqa: E731
    out = {"added_round1": r1("P002").get("added21"), "cond_P002": has("P002"), "cond_P003": has("P003"), "cond_P004": has("P004"), "eval": ev}
    if name == "D1_tt_plus":
        out["ok"] = bool(added("P002", "direction_goal")) and len(has("P002")) == 1 and has("P002")[0]["record_kind"] == "direction" and not has("P003") and sm["attempts"][1]["valid"]
    elif name == "D2_tt_plus_nolayout":
        out["ok"] = bool(added("P002", "direction_goal")) and sm["attempts"][1]["class"] == "no_candidates" and len(has("P003")) == 1 and not has("P004")
    elif name == "D3_tt_plus_nochange":
        exp = [r for r in (c.get("P002") or {}).get("unmet_expired") or [] if r.get("utterance_id") == "round1-X"]
        out["unmet_expired_P002"] = exp
        out["ok"] = bool(added("P002", "direction_goal")) and sm["attempts"][1]["class"] == "no_change" and len(has("P002")) == 1 and not has("P003")
    elif name == "D4_tt_minus_count":
        a = added("P002", "direction_goal")
        out["ok"] = bool(a) and a[0]["direction"] == "-" and len(has("P002")) == 1 and not has("P003")
    elif name == "D8_tt_maintain":
        a = added("P002", "direction_goal")
        out["ok"] = bool(a) and a[0]["direction"] == "maintain" and len(has("P002")) == 1 and not has("P003")
    return out


class _BV:
    """関数の対照用の基準案の値（固定値）。"""

    def __init__(self, v):
        self.v = v

    def value(self, X, base, item, sc):
        return self.v


def function_controls():
    """解釈の関数（interpret21.silent_op_requests21）の対照。範囲のない依頼だけを使う（文脈 X を使わない）。"""
    utt = {"utterance_id": "round1-X", "person": "X", "text": TT_PLUS["text"], "base_proposal_id": "P001"}
    req = {"evidence": copy.deepcopy(TT_PLUS["evidence"])}
    a1, _ = I21.silent_op_requests21(req, utt, None, None, _BV(None), [])
    a2, _ = I21.silent_op_requests21(req, utt, None, None, _BV(0.0), [{"utterance_id": "round1-X", "kind": "unsupported13", "span": TT_PLUS["evidence"][0]["span"], "target": {"item": "covered_seats"}}])
    a3, _ = I21.silent_op_requests21({"evidence": [W("covered_seats", "屋根の下の席を増やしてほしい")]}, dict(utt, text="屋根の下の席を増やしてほしいです。"), None, None, _BV(0.0), [])
    a4, _ = I21.silent_op_requests21({"evidence": copy.deepcopy(TT_MAINTAIN["evidence"])}, dict(utt, text=TT_MAINTAIN["text"]), None, None, _BV(2.0), [])
    return {"base_value_unavailable_is_held": len(a1) == 1 and a1[0]["kind"] == "held13" and a1[0]["usable"] is False and "base_value_unavailable" in a1[0]["detail"],
            "already_handled_adds_nothing": a2 == [], "persistent_wish_adds_nothing": a3 == [],
            "maintain_is_direction_goal": len(a4) == 1 and a4[0]["kind"] == "op_goal" and a4[0]["goal_type"] == "direction" and a4[0]["direction"] == "maintain" and a4[0].get("quantity") is None}


def sup_state(v):
    eff = v["effective_X"]
    if not (eff.get("situational_applied") or eff.get("comparisons_applied")):
        return "none"
    if eff.get("situational_conflicts"):
        return "conflict_neutral"
    wx = v["weights_B_X"] or {}
    if wx and len({round(x, 9) for x in wx.values()}) > 1:
        return "favours:" + max(wx, key=wx.get)
    return "applied_item_unknown"


def analyse(res_dir, d_res, s_res, d7_off=None):
    out = {"D": {}, "S": {}}
    states = {}
    for name, _, _ in D_CASES + S_CASES:
        states[name] = load_state(res_dir, name)
    for name, _, _ in D_CASES:
        s = states[name]
        sm = summarize(s)
        ev = eval_requests(s)
        row = {"summary": {k: sm[k] for k in ("attempts", "terminated", "proposal_state_keys")}, "calls": {nid: {k: v[k] for k in ("base", "interpretation", "op_goal_conditions_X", "unmet_expired", "n_candidates")} for nid, v in sm["calls"].items()},
               "timeline_stated": (sm["timeline"] or {}).get("stated"), "evaluator_requests": ev}
        last = s["support_trace"][sorted(s["support_trace"])[-1]]
        row["records_round1_X"] = [{k: r.get(k) for k in ("type", "goal_type", "direction", "reason", "rule", "valid")} for r in (last.get("records_export") or {}).get("X") or []
                                   if isinstance(r, dict) and ("round1-X" in (r.get("utterance_ids") or []) or r.get("utterance_id") == "round1-X")]
        row["check"] = _d_checks(name, sm, ev)
        all_added = [a for v in sm["calls"].values() for x in v["interpretation"] for a in (x.get("added21") or [])]
        row["n_added21_unique"] = len({(a["utterance_id"], a["item"], a["action"]) for a in all_added})
        out["D"][name] = row
    for name, _, _ in S_CASES:
        s = states[name]
        sm = summarize(s)
        ft = eval_focus(s)
        sup = {nid: {"base": v["base"], "situational_applied": bool(v["effective_X"].get("situational_applied")), "comparisons_applied": bool(v["effective_X"].get("comparisons_applied")), "conflicts": v["effective_X"].get("situational_conflicts"),
                     "set_aside": v["effective_X"].get("situational_set_aside"), "weights_B_X": v["weights_B_X"], "state": sup_state(v)} for nid, v in sm["calls"].items()}
        rows = []
        for nid in sorted(sup):
            k = int(nid[1:]) - 1
            if k < 1 or k >= len(ft):
                continue
            f = ft[k]
            ss = sup[nid]["state"]
            ev = lambda x: ("favours:" + x["item"]) if x["item"] else "none"  # noqa: E731
            ag = lambda x: ss == ev(x) or (ss == "applied_item_unknown" and ev(x) != "none")  # noqa: E731
            rows.append({"attempt": nid, "step_round": k, "support_base": sup[nid]["base"], "support_priority_used": sup[nid]["situational_applied"] or sup[nid]["comparisons_applied"], "support_state": ss,
                         "eval_v21": {"item": f["v21"]["item"], "category": f["v21"]["category"], "validity": f["v21"]["validity"], "carried": f["v21"]["carried"], "window": f["v21"]["window"]["from_round"]},
                         "eval_v20": {"item": f["v20"]["item"], "category": f["v20"]["category"], "validity": f["v20"]["validity"]},
                         "agree_v21": ag(f["v21"]), "agree_v20": ag(f["v20"])})
        out["S"][name] = {"attempts": sm["attempts"], "terminated": sm["terminated"], "support": sup, "timeline_stated": (sm["timeline"] or {}).get("stated"), "rows": rows}
    return out, states


def cmd_records(a):
    M.conditions("V21-3_records", COND)
    with M.Unit("V21-3_records", files=FILES_R, impl_files=IMPL_R, implemented="interpret21（数量のない今回限りの依頼）・pipeline21・support21（発話の時点と適用期間の記録）・evaluate21（評価側の有効期間）") as u:
        crit = {}
        base = TMP3 / "main"
        if base.exists():
            shutil.rmtree(base)
        res = run_cases(D_CASES + S_CASES, base, a.procs)
        off = TMP3 / "d7_off"
        if off.exists():
            shutil.rmtree(off)
        res_off = run_cases([c for c in D_CASES if c[0] == "D7_double_repeat"], off, 1, rules21={"silent_op_request": False})
        out, states = analyse(base, res, res)
        D, S = out["D"], out["S"]
        vs = v20_silent()
        out["v20_silent"] = vs
        crit[COND["criteria"][0]] = all(v["n_events"] == 0 and v["records"] == 0 for case in vs.values() for v in case.values())
        DIR = ("D1_tt_plus", "D2_tt_plus_nolayout", "D3_tt_plus_nochange", "D4_tt_minus_count", "D8_tt_maintain")
        crit[COND["criteria"][1]] = all(D[n]["check"]["ok"] for n in DIR) and all(a_.get("base_value") is not None and "quantity" not in a_ for n in DIR for a_ in (D[n]["check"]["added_round1"] or [])) and all(
            r_.get("quantity") is None for n in DIR for r_ in D[n]["records_round1_X"] if r_.get("type") == "op_goal")
        d9 = D["D9_qty_minus_upstream"]
        fc = function_controls()
        out["function_controls"] = fc
        # 全ての op_request が、事象のどれかに残るか: I′ の構造化出力の op_request の数と、interpret21 の後の対応（足した事象か、既にあった事象）を数える
        cov = {}
        for name, _, _ in D_CASES:
            s = states[name]
            n_req = n_left = 0
            for uid, ip in s["iprime"].items():
                for it in (json.loads(ip["raw"]).get("evidence") if ip.get("raw") else []) or []:
                    if it.get("type") == "op_request":
                        n_req += 1
                        last = s["support_trace"][sorted(s["support_trace"])[-1]]
                        x = next((x for x in last["interpretation"] if x["utterance_id"] == uid), {})
                        recs = [r for r in (last["records_export"].get(uid.split("-")[1]) or []) if isinstance(r, dict) and (uid in (r.get("utterance_ids") or []) or r.get("utterance_id") == uid)]
                        if (x.get("added21") or []) or recs or (x.get("n_rejected") or 0) > 0:
                            n_left += 1
            cov[name] = {"n_op_requests": n_req, "n_left_in_records": n_left}
        out["op_request_coverage"] = cov
        crit[COND["criteria"][2]] = (d9["n_added21_unique"] == 0 and any(r_.get("type") == "unsupported13" for r_ in d9["records_round1_X"]) and not any(r_.get("type") == "op_goal" for r_ in d9["records_round1_X"])
                                     and all(fc.values()) and all(v["n_op_requests"] == v["n_left_in_records"] and v["n_op_requests"] >= 0 for v in cov.values()))
        k20 = {"D5_ttq_regression": ("v2b", "T01_ttq_normal"), "D6_normal_regression": ("v2", "C01_normal")}
        reg = {}
        for n, (d, c) in k20.items():
            s20 = json.loads((RUN20 / d / "sim" / "main" / "states" / f"{c}_B_state.json").read_text(encoding="utf-8"))
            reg[n] = {"v20_case": c, "same_state_keys": [p.get("state_key") for p in s20["proposals"]] == D[n]["summary"]["proposal_state_keys"], "n_proposals": len(s20["proposals"]), "n_added21": D[n]["n_added21_unique"],
                      "same_termination": (s20.get("terminated") or {}).get("reason") == D[n]["summary"]["terminated"]}
        out["regression_v20"] = reg
        crit[COND["criteria"][3]] = all(v["same_state_keys"] and v["n_added21"] == 0 and v["same_termination"] for v in reg.values())
        s_on, s_off = states["D7_double_repeat"], load_state(off, "D7_double_repeat")
        d7 = D["D7_double_repeat"]
        ev_on = {nid: next((x.get("n_events") for x in t["interpretation"] if x["utterance_id"] == "round1-X"), None) for nid, t in s_on["support_trace"].items()}
        ev_off = {nid: next((x.get("n_events") for x in t["interpretation"] if x["utterance_id"] == "round1-X"), None) for nid, t in s_off["support_trace"].items()}
        g2 = [c for c in d7["calls"].get("P002", {}).get("op_goal_conditions_X", [])]
        g3 = [c for c in d7["calls"].get("P003", {}).get("op_goal_conditions_X", [])]
        out["D7"] = {"n_events_round1_on": ev_on.get("P002"), "n_events_round1_off": ev_off.get("P002"), "op_goal_conditions_P002": g2, "op_goal_conditions_P003": g3,
                     "added_round1": d7["check"]["added_round1"], "added_round2": next((x.get("added21") for x in s_on["support_trace"].get("P003", {}).get("interpretation", []) if x["utterance_id"] == "round2-X"), None)}
        crit[COND["criteria"][4]] = (ev_on.get("P002") == (ev_off.get("P002") or 0) + 1 and len(g2) == 1 and g2[0]["utterance_id"] == "round1-X" and len(g3) == 1 and g3[0]["utterance_id"] == "round2-X"
                                     and all(c["record_kind"] == "direction" for c in g2 + g3))
        cmp_ = {}
        for n in DIR + ("D7_double_repeat",):
            evs = D[n]["evaluator_requests"]
            rows = []
            for e in evs:
                nv = e["next_valid"]
                sup_c = [c for c in (D[n]["calls"].get(nv) or {}).get("op_goal_conditions_X", []) if c.get("utterance_id") == e["utterance_id"]] if nv else []
                sup_met = sup_c[0]["met"] if sup_c else None
                ev_met = (e["outcome"] in ("improved", "unchanged")) if e["direction"] == "maintain" else (e["outcome"] == "improved")
                rows.append({"utterance_id": e["utterance_id"], "item": e["item"], "direction": e["direction"], "evaluator_outcome": e["outcome"], "support_met_at_next_valid": sup_met, "agree": ((sup_met is True) == ev_met) if sup_met is not None else None})
            cmp_[n] = rows
        out["support_vs_evaluator_requests"] = cmp_
        crit[COND["criteria"][5]] = all(rows and all(r["evaluator_outcome"] in ("improved", "unchanged", "worsened", "no_valid_proposal", "unmeasurable") for r in rows) for rows in cmp_.values())
        exp_sup = {"S1_sit_normal": {"P002": True, "P003": False}, "S2_sit_nolayout": {"P002": True, "P003": True}, "S3_sit_nochange": {"P002": True, "P003": False}, "S5_persistent": {"P002": True, "P003": True}}
        got_sup = {n: {r["attempt"]: r["support_priority_used"] for r in S[n]["rows"] if r["attempt"] in ("P002", "P003")} for n in exp_sup}
        out["support_expected_vs_got"] = {n: {"expected": exp_sup[n], "got": got_sup[n]} for n in exp_sup}
        crit[COND["criteria"][6]] = got_sup == exp_sup and all(any(x.get("applicable_rounds") for x in (S[n]["timeline_stated"] or [])) for n in ("S1_sit_normal", "S2_sit_nolayout", "S3_sit_nochange"))
        exp_ev = {"S1_sit_normal": {"P002": True, "P003": False}, "S2_sit_nolayout": {"P002": True, "P003": True}, "S3_sit_nochange": {"P002": True, "P003": False}, "S5_persistent": {"P002": True, "P003": True}}
        got21 = {n: {r["attempt"]: bool(r["eval_v21"]["item"]) for r in S[n]["rows"] if r["attempt"] in ("P002", "P003")} for n in exp_ev}
        got20 = {n: {r["attempt"]: bool(r["eval_v20"]["item"]) for r in S[n]["rows"] if r["attempt"] in ("P002", "P003")} for n in exp_ev}
        s2 = {r["attempt"]: r for r in S["S2_sit_nolayout"]["rows"]}
        out["evaluator_expected_vs_got"] = {n: {"expected": exp_ev[n], "v21": got21[n], "v20": got20[n]} for n in exp_ev}
        crit[COND["criteria"][7]] = got21 == exp_ev and s2["P003"]["agree_v21"] and not s2["P003"]["agree_v20"] and s2["P003"]["eval_v21"]["carried"] is True
        s4 = {r["attempt"]: r for r in S["S4_sit_nolayout_reversal"]["rows"]}
        out["S4"] = {"rows": S["S4_sit_nolayout_reversal"]["rows"], "support": S["S4_sit_nolayout_reversal"]["support"]}
        crit[COND["criteria"][8]] = "P003" in s4 and s4["P003"]["eval_v21"]["item"] == "lawn_area" and s4["P003"]["agree_v21"] in (True, False)
        qf = qforms()
        out["qforms"] = qf
        crit[COND["criteria"][9]] = len(qf) == 6 and all(r["wrong_level_avoided"] and not r["quantity_meaning_judged"] for r in qf) and sum(1 for r in qf if r["maintain_read"]) == 1 and all(r["level_without_guard"] is not None for r in qf if not r["maintain_read"])
        bad = {n: v["terminated"] for n, v in {**res, **res_off}.items() if (v["terminated"] or {}).get("reason") != "all_explicit_accept"}
        out["terminated"] = {n: (v["terminated"] or {}).get("reason") for n, v in res.items()}
        crit[COND["criteria"][10]] = not bad
        out["mismatches"] = {"support_vs_evaluator_v21": [dict(r, dialogue=n) for n in S for r in S[n]["rows"] if not r["agree_v21"]], "support_vs_evaluator_v20": [dict(r, dialogue=n) for n in S for r in S[n]["rows"] if not r["agree_v20"]],
                             "request_outcome": [dict(r, dialogue=n) for n, rows in cmp_.items() for r in rows if r["agree"] is False]}
        out["timing"] = {n: {"sec": v["sec"], "support_sec": v["support_sec"]} for n, v in res.items()}
        # 状態の保存（圧縮。画像は入れない）
        arc = M.RUN21 / "v3" / "v3_states.tar.xz"
        arc.parent.mkdir(parents=True, exist_ok=True)
        if not arc.exists():
            with tarfile.open(arc, "w:xz") as tf:
                for d_, nm in ((base, "main"), (off, "d7_off")):
                    for p in sorted((d_ / "states").glob("*_state.json")) + sorted((d_ / "ledgers").glob("*.jsonl")):
                        tf.add(p, arcname=f"{nm}/{p.parent.name}/{p.name}")
        u.outputs.append({"path": f"runs/{M.RUN_ID}/v3/v3_states.tar.xz", "how": "archive"})
        u.criteria = crit
        u.save("v3/v3_records.json", M.head("V21-3_records", "this_turn_requests_and_temporary_priority", FILES_R, criteria=crit, **out))
        u.findings = [f"向き付きの依頼になった対話 {sum(1 for n in DIR if D[n]['check']['ok'])}/{len(DIR)}", f"回帰（v20 と同じ配置の鍵） {sum(1 for v in reg.values() if v['same_state_keys'])}/2",
                      f"支援側と評価側の不一致: v21 {len(out['mismatches']['support_vs_evaluator_v21'])}・v20 {len(out['mismatches']['support_vs_evaluator_v20'])}", f"依頼の結果の不一致 {len(out['mismatches']['request_outcome'])}"]
        u.unverified = ["実 LLM の I′ が、数量のない今回限りの依頼を op_request・this_turn として出すか", "数量の意味（増分・範囲ごと・台数）の評価側の判定", "方式 A・E・FH での同じ対照（B だけで確かめた）"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("v20_silent", "regression_v20", "function_controls", "D7", "support_vs_evaluator_requests", "support_expected_vs_got", "evaluator_expected_vs_got", "S4", "mismatches", "op_request_coverage", "terminated")}, ensure_ascii=False, default=str)[:7000])


def cmd_trial(a):
    """条件を書く前の試し（一時領域）。--only で対話を選ぶ。"""
    names = [x for x in a.only.split(",") if x] or ["D1_tt_plus", "S2_sit_nolayout"]
    base = TMP3 / "trial"
    cases = [c for c in D_CASES + S_CASES if c[0] in names]
    for c in cases:
        for sub in ("states", "ledgers", "mock_calls"):
            for p in (base / sub).glob(f"{c[0]}*"):
                p.unlink()
    res = run_cases(cases, base, a.procs)
    for c in cases:
        s = load_state(base, c[0])
        sm = summarize(s)
        print(c[0], json.dumps({"attempts": sm["attempts"], "calls": {n: {k: v[k] for k in ("base", "interpretation", "op_goal_conditions_X", "unmet_expired", "effective_X", "weights_B_X")} for n, v in sm["calls"].items()},
                                "stated": (sm["timeline"] or {}).get("stated"), "records_X_op": sm["records_X_op"][:4], "eval_requests": eval_requests(s), "focus": eval_focus(s)}, ensure_ascii=False, default=str)[:6000])
    M.dev_trial("V21-3_records", f"対話の試し（一時領域）: {names}", {n: (res[n]["terminated"] or {}).get("reason") for n in res})


COND_B = {
    "request": "【3】①（PH20-1 の再確認の補足。PH21-2）",
    "purpose": "V21-3 の基準 R1 は、v20 の保存した状態の『事象の数』の欄を照合する書き方だったが、v20 の保存物にその欄がなく（値なし）、不合格になった（判定は変えない）。"
               "修正（interpret21）を切った同じ入力で、数量のない今回限りの依頼が事象・達成条件・記録のどれにも残らないことを再現し、v20 の保存物では記録が 0 であることだけを確かめる",
    "dialogue": {"name": "D1_tt_plus", "script": "tt_plus", "inject": {}, "rules21": {"silent_op_request": False}},
    "criteria": ["B1 修正を切った D1 で、巡 1 の X の依頼の発話の事象が 0・今回限りの依頼の達成条件が 0・この発話に由来する記録が 0（PH20-1 の再現）", "B2 修正を入れた D1（V21-3 の本実行）では、同じ発話の事象が 1・達成条件が 1・記録が 1",
                 "B3 v20 の保存した C09・C10 の全ての呼び出しで、この発話に由来する記録が 0（保存物に事象の数の欄がないことを明記）"],
}


def cmd_records_b(a):
    M.conditions("V21-3b_silent_repro", COND_B)
    with M.Unit("V21-3b_silent_repro", files=FILES_R, impl_files=IMPL_R, implemented="PH20-1 の再現の補足（修正を切った同じ入力）") as u:
        off = TMP3 / "d1_off"
        if off.exists():
            shutil.rmtree(off)
        run_cases([c for c in D_CASES if c[0] == "D1_tt_plus"], off, 1, rules21={"silent_op_request": False})
        s_off = load_state(off, "D1_tt_plus")
        main = V.load(M.latest("v3/v3_records.json"))
        t_off = s_off["support_trace"]["P002"]
        x_off = next(x for x in t_off["interpretation"] if x["utterance_id"] == "round1-X")
        rec_off = [r for r in (t_off["records_export"].get("X") or []) if isinstance(r, dict) and ("round1-X" in (r.get("utterance_ids") or []) or r.get("utterance_id") == "round1-X")]
        d1 = main["D"]["D1_tt_plus"]
        x_on = next(x for x in d1["calls"]["P002"]["interpretation"] if x["utterance_id"] == "round1-X")
        vs = v20_silent()
        out = {"off": {"n_events": x_off.get("n_events"), "op_goal_conditions": conds_x(t_off), "n_records": len(rec_off), "pipeline": t_off["pipeline"]},
               "on": {"n_events": x_on.get("n_events"), "n_op_goal_conditions": len(d1["calls"]["P002"]["op_goal_conditions_X"]), "n_records": len(d1["records_round1_X"])},
               "v20_saved": {c: {aid: v["records"] for aid, v in per.items()} for c, per in vs.items()}, "v20_saved_n_events_field": sorted({str(v["n_events"]) for per in vs.values() for v in per.values()})}
        crit = {COND_B["criteria"][0]: out["off"]["n_events"] == 0 and not out["off"]["op_goal_conditions"] and out["off"]["n_records"] == 0,
                COND_B["criteria"][1]: out["on"]["n_events"] == 1 and out["on"]["n_op_goal_conditions"] == 1 and out["on"]["n_records"] == 1,
                COND_B["criteria"][2]: all(v == 0 for per in out["v20_saved"].values() for v in per.values()) and out["v20_saved_n_events_field"] == ["None"]}
        u.criteria = crit
        u.save("v3/v3b_silent_repro.json", M.head("V21-3b_silent_repro", "ph20_1_reproduction_with_fix_disabled", FILES_R, criteria=crit, **out))
        u.findings = [f"修正を切った時の事象 {out['off']['n_events']}・記録 {out['off']['n_records']}、入れた時の事象 {out['on']['n_events']}・記録 {out['on']['n_records']}"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:1500])


COMMANDS = {"records": cmd_records, "records_trial": cmd_trial, "records_b": cmd_records_b}
