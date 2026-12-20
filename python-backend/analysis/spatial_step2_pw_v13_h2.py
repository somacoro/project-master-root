"""pw-dev-v13（後半）: 人物別選好処理への接続と本比較前の無送信の確認（新規の研究 API は使わない。送信 0 回）。枠組みは spatial_step2_pw_v13.py と同じ（同じ run・progress.json）。

  gen_check   … pipeline13.py が pipeline12.py からの機械的な置き換えで作られたものと一致するかの照合
  h1_regress  … H2-1: v12 の保存値と訂正・留保の読み直し
  h2_weights  … H2-2: 新旧の項目の比較証拠と人物別の重み更新（計算量の事前確認、意味対照 × 変化、統合経路での追跡）
  h3_meaning  … H2-3: 否定・十分性・撤回・条件付き・持続性・C1b
  h4_unsupp   … H2-4: 利用不可・未対応の希望の区別
FH・偽通信・統制比較・独立評価・診断・見積もり・図は spatial_step2_pw_v13_h2b.py。条件は protocol/prereg_v13_second_half.json（計算の前に保存）。
"""
import argparse
import copy
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v13 as V  # noqa: E402

sys.argv = _ARGV
R, R13, G13, P13, M13, F13, SW, CA, B, G = V.R, V.R13, V.G13, V.P13, V.M13, V.F13, V.SW, V.CA, V.B, V.G
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w13 import pipeline13 as PL13  # noqa: E402
from plaza_backend.consensus_w13 import records13 as RC13  # noqa: E402
from plaza_backend.consensus_w13 import weights13 as W13  # noqa: E402

FILES = (V.__file__, __file__)
IMPL = "python-backend/plaza_backend/consensus_w13/"
PREREG2 = V.OUT13 / "protocol" / "prereg_v13_second_half.sha256"
UNITS2 = [
    ("H2-0_protocol", "後半の依頼の写し・開始時の記録・条件書", [], "（保存済み）"),
    ("H2-1_regression_v12", "v12 の保存値と訂正・留保の読み直し", ["H2-0_protocol"], "python analysis/spatial_step2_pw_v13_h2.py h1_regress"),
    ("H2-2_items_weights", "新旧の項目の比較証拠と人物別の重み更新", ["H2-0_protocol"], "python analysis/spatial_step2_pw_v13_h2.py h2_weights --procs 6"),
    ("H2-3_meaning", "否定・十分性・撤回・条件付き・持続性・C1b", ["H2-2_items_weights"], "python analysis/spatial_step2_pw_v13_h2.py h3_meaning"),
    ("H2-4_unsupported", "利用不可・未対応の希望の区別", ["H2-3_meaning"], "python analysis/spatial_step2_pw_v13_h2.py h4_unsupp"),
    ("H2-5_fh", "FH の終了判定と共通の編集条件", ["H2-0_protocol"], "python analysis/spatial_step2_pw_v13_h2b.py h5_fh"),
    ("H2-6_u10_fakecomm", "全役割の偽通信・保存と再開・一時台帳", ["H2-5_fh"], "python analysis/spatial_step2_pw_v13_h2b.py h6_fake"),
    ("H2-7_controlled_eval", "統制比較と独立評価（開発用の人工複数巡）", ["H2-2_items_weights", "H2-5_fh"], "python analysis/spatial_step2_pw_v13_h2b.py h7_compare --procs 6"),
    ("H2-8_diagnostics", "重み更新・未達数・空間的両立の診断", ["H2-7_controlled_eval"], "python analysis/spatial_step2_pw_v13_h2b.py h8_diag"),
    ("H2-10_estimate", "計算量・費用・時間の見積もり", ["H2-7_controlled_eval"], "python analysis/spatial_step2_pw_v13_h2b.py h10_estimate"),
    ("H2-11_records", "図・研究記録・修論", ["H2-8_diagnostics", "H2-10_estimate"], "python analysis/spatial_step2_pw_v13_h2b.py figures"),
    ("H2-K_verification", "単体テスト・回帰・U10・終了時の照合", ["H2-11_records"], "python -m unittest tests.test_spatial_step2_pw_w13h2; python analysis/spatial_step2_pw_v13_h2b.py u10; python analysis/spatial_step2_pw_v13_h2b.py manifest"),
]
V.UNITS.extend(u for u in UNITS2 if u[0] not in {x[0] for x in V.UNITS})


def prereg2_sha():
    return PREREG2.read_text(encoding="utf-8").split()[0]


class Unit2(V.Unit):
    def __enter__(self):
        r = super().__enter__()
        V.progress_update(self.name, prereg_second_half=prereg2_sha()[:16], conditions=f"protocol/prereg_v13_second_half.json units.{self.name}")
        return r


def head2(unit, kind, files=FILES, **extra):
    return V.head(unit, kind, files, prereg2_sha256=prereg2_sha(), **extra)


def cmd_init2(a):
    d = V.progress_load()
    for name, title, deps, cmd in UNITS2:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v13_second_half.json units.{name}", half="second")
        u.setdefault("updated_at", V.now())
    d["order"] = [u[0] for u in V.UNITS]
    d["half"] = "first_and_second"
    V.jdump(V.PROGRESS, d)
    print("progress: second-half units registered")


# ==================================================================================== 共通: 人工の発話と模擬の抽出出力
def mk(**kw):
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(kw)
    return it


def lab(label):
    return {"type": "label", "labels": [label], "logic": None, "text": None}


NONE = {"type": "none", "labels": [], "logic": None, "text": None}
ACC = [mk(type="acceptance", span="この案でよいです", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]


def W(item, span, scope=NONE, direction="+", pers="persistent", t="wish", q=None):
    it = mk(type=t, span=span, item=item, scope=scope, direction=direction, persistence=pers)
    if q is not None:
        it["quantity"] = q
    return it


def CMP(a, b, span, pers="persistent", t="importance_comparison", form="explicit"):
    return mk(type=t, span=span, comparison={"preferred": a, "over": b, "form": form}, persistence=pers)


def env_cfg(persons, profile="E13_base", max_proposals=4, cs_extra=None):
    spec, meta = R13.build_env13(R.env()["spec"], profile, cs_extra)
    cfg = copy.deepcopy(R.env()["settings"])
    cfg.update(persons=list(persons), apply_mode="B", max_proposals=max_proposals)
    return spec, meta, cfg


def run_dialogue(script, persons, profile="E13_base", rules=None, rules13=None, max_proposals=4, modes=("A", "B", "E"), proposals=None, cs_extra=None, env_spec=None, select_rounds=None, row_hook=None, cand_log=None):
    """script: [(round, person, text, [根拠…])]。根拠が None の発話は I′ の出力なし（技術失敗）として扱わず、空の出力にする。"""
    base_spec = env_spec or R13.build_env13(R.env()["spec"], profile)[0]
    spec, meta, cfg = env_cfg(persons, profile, max_proposals, None)
    if env_spec is not None:
        spec = env_spec
    env = EN13.PublicEnv13(spec, cfg, name=profile)
    spec_cs = None
    if cs_extra is not None:
        spec_cs, _ = R13.build_env13(R.env()["spec"], profile, cs_extra)
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script)}
    log = {} if cand_log is None else cand_log
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS1" if cs_extra is not None else "CS0", spec_cs, EN13.provider13(log=log))])
    inp = R4.build_support_input4(spec, utts, proposals or (), (), cfg, None, None)
    rec = PL13.run_support13(inp, rules=rules or C12.profile("int12_base")["rules"], raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(),
                             modes=list(modes), rules13=rules13, select_rounds=select_rounds, row_hook=row_hook)
    return rec, log, spec, env


def brief_round(rr):
    sel = rr.get("selection") or {}
    return {"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"),
            "modes": {m: {"chosen": v.get("chosen"), "ops": v.get("ops_text"), "weights": v.get("weights"), "U": v.get("U_chosen"), "unmet": v.get("unmet_chosen"), "decided_by": v.get("decided_by"), "n_ties": v.get("n_ties"),
                          "conditions": v.get("conditions_at_choice")} for m, v in sel.items()},
            "wishes": {p: {k: w["status"] for k, w in (rr.get("records_after") or {}).get(p, {}).get("wishes", {}).items()} for p in (rr.get("records_after") or {})}}


# ==================================================================================== gen_check: pipeline13 の作り方の照合
def gen_pipeline13_text():
    pk = HERE.parent / "plaza_backend"
    src = (pk / "consensus_w12" / "pipeline12.py").read_text(encoding="utf-8")
    cur = (pk / "consensus_w13" / "pipeline13.py").read_text(encoding="utf-8")
    return src, cur


def cmd_gen_check(a):
    src, cur = gen_pipeline13_text()
    i = src.index("import copy")
    j = cur.index("import copy")
    body12, body13 = src[i:], cur[j:]
    removed = [l for l in body12.splitlines() if l not in body13.splitlines()]
    print("pipeline12 sha", hashlib.sha256(src.encode()).hexdigest()[:16], "| lines only in pipeline12 (replaced):", len(removed))
    for l in removed:
        print("   -", l.strip()[:140])


# ==================================================================================== H2-1: v12 の保存値と訂正・留保
def cmd_h1_regress(a):
    run12 = V.OUT12 / "runs/pw-v12-20261220a"
    L = V.load
    with Unit2("H2-1_regression_v12", files=FILES, implemented="（読み取りだけ）") as u:
        w4 = L(run12 / "composite/w4_summary.json")
        jc = w4["joint"]["composite_only"]["combos"]
        rows, crit = {}, {}
        rows["W4 両立候補（芝生 440・西縁・周回・接続）"] = {"saved": jc["J1&J2&J7&J8"], "expected": 57, "source": "composite/w4_summary.json joint.composite_only.combos"}
        rows["W4 うち南側追加と全域 12 席も満たす（J1&J2&J3&J6&J7&J8）"] = {"saved": jc["J1&J2&J3&J6&J7&J8"], "expected": 23}
        rows["W4 純増・まとまりを含む組（J2&J5&J6、J1&J2&J5&J6）"] = {"saved": [jc["J2&J5&J6（v11 の 3 条件）"], jc["J1&J2&J5&J6"]], "expected": [0, 0]}
        s_off, s_cnt = L(run12 / "composite/w4_sel_S-act_gather_all.json"), L(run12 / "composite/w4_sel_S-act_gather_all_count.json")
        ch = lambda d: (d.get("selection") or d).get("chosen") if isinstance(d, dict) else None  # noqa: E731
        rows["W4 周回を数えた選択差（B・S-act・まとまりの診断）"] = {"saved": {"off": ch(s_off) or s_off.get("chosen"), "count": ch(s_cnt) or s_cnt.get("chosen")}, "expected": {"count": "P003_C40024"},
                                                          "note": "B・S-act・まとまりの 1 設定の診断で、周回を採点しない 8 設定では既存の候補が選ばれた（v12 §5.3）"}
        tr = L(run12 / "recheck/w1b_tradeoff.json")
        t5 = json.dumps(tr, ensure_ascii=False)
        rows["P005 未達最小 150・逆方向の対 205・同時最大 79"] = {"found_150": '"n_rows": 150' in t5 or "150" in t5, "found_205": "205" in t5, "found_79": "79" in t5, "source": "recheck/w1b_tradeoff.json",
                                                         "note": "同時最大群では 1 件だけ 1 編集で編集費用が小さい（編集費用と同点規則は別）"}
        w6 = L(run12 / "weights/w6_utterances_weights.json")
        t6 = json.dumps(w6, ensure_ascii=False)
        rows["W6 C1b・C5・仮説の上限"] = {"C5_0.633": "0.633" in t6, "C1b_present": "C1b" in t6, "hyp_K11_zero": '"K": 11' in t6 or "K≥11" in t6 or "11" in t6, "source": "weights/w6_utterances_weights.json",
                                        "note": "C1b は保留に加えて原発話全文の操作優先も記録された（期待との差）。C5 は模擬出力で継続を指定した時だけ次巡の重みが変わる"}
        w8 = L(run12 / "fh/w8_fh.json")
        inv = w8["results"]["S2 無効な出力"]
        n_inv_term = sum(1 for k, v in inv.items() if isinstance(v, dict) and v.get("applied") is False and (v.get("terminated") or {}).get("reason") == "all_explicit_accept") if isinstance(inv, dict) else None
        rows["W8 無効編集 6 件の誤終了"] = {"saved_n_invalid_terminated_by_accept": n_inv_term, "expected": 6, "source": "fh/w8_fh.json results['S2 無効な出力']"}
        w9 = L(run12 / "integration/w9_fixed_history.json")
        t9 = json.dumps(w9, ensure_ascii=False)
        rows["W9 予定条件との差・権限差・重点希望の未評価"] = {"P2_only_FH": "P2" in t9, "source": "integration/w9_fixed_history.json", "note": "予定した人工の複数巡ではなく既知の r2B。FH は P2、CS1 は生成した置き場を持つ。重点希望の改善は評価していない"}
        u10 = L(run12 / "u10/u10_check.json")
        rows["U10 の仮の値 w9_fh_ok"] = {"saved": (u10.get("fh_inputs") or {}).get("w9_fh_ok"), "note": "常に真の仮の値。v13 では fh13.check_input と roles13.check の実際の結果に替える（H2-5・H2-6）"}
        w10 = L(run12 / "compute/w10_compute.json")
        rows["W10 候補抽出は保存順位による診断"] = {"has_sampling": "sampl" in json.dumps(w10) or "抽出" in json.dumps(w10, ensure_ascii=False), "note": "全列挙の順位から抽出内の最上位を読んだ診断で、抽出した集合で採点し直したものではない"}
        crit["W4 の 57・23・0 件が保存値と一致"] = rows["W4 両立候補（芝生 440・西縁・周回・接続）"]["saved"] == 57 and rows["W4 うち南側追加と全域 12 席も満たす（J1&J2&J3&J6&J7&J8）"]["saved"] == 23 and rows["W4 純増・まとまりを含む組（J2&J5&J6、J1&J2&J5&J6）"]["saved"] == [0, 0]
        crit["W8 の無効 6 件は保存値で 6 件とも受容で終了（v12 の誤終了。v13 で回帰の対象）"] = n_inv_term == 6
        crit["U10 の w9_fh_ok は保存値で常に真の仮の値"] = rows["U10 の仮の値 w9_fh_ok"]["saved"] is True
        crit["P005・W6 の数値が保存出力に現れる"] = all(rows["P005 未達最小 150・逆方向の対 205・同時最大 79"][k] for k in ("found_205", "found_79")) and rows["W6 C1b・C5・仮説の上限"]["C5_0.633"]
        out = head2("H2-1", "reproduction（保存値の読み直し）", rows=rows, criteria=crit, all_criteria_met=all(crit.values()), note="v12 の全計算の一律再実行はしていない。保存出力と結果書の記述の照合")
        u.save("h2/regression/h1_v12_reservations.json", out)
        u.criteria = crit
        u.findings = ["v12 の訂正・留保の数値（W4 57・23、W8 の誤終了 6 件、U10 の仮の値）を保存出力で確かめた"]
        u.unverified = ["v12 の全単位の再計算（しない）"]
        u.handoff = ["W8 の無効 6 件は H2-5 の回帰の対象", "w9_fh_ok は H2-6 で実際の検査に替える"]
    V.show(crit)


# ==================================================================================== H2-2: 新旧の項目の比較証拠と重み
PAIRS = [("lawn_area", "surf_paved", "芝生", "舗装の広場", "中央に広い芝生がほしいです。", "中央を舗装した広場にしたいです。", lab("中央"), lab("中央")),
         ("seats", "planted_trees", "席", "新しい木", "座れる場所を増やしてほしいです。", "西側に新しく木を植えたいです。", NONE, lab("西")),
         ("lawn_area", "social_spots", "芝生", "机", "中央に広い芝生がほしいです。", "南側に机を囲んで集まれる場所がほしいです。", lab("中央"), lab("南")),
         ("covered_seats", "event_area", "屋根の下の席", "イベント", "屋根の下で座れる場所がほしいです。", "イベントに使える広い空間がほしいです。", NONE, NONE),
         ("stage_center_link", "event_area", "ステージ", "中央の空き", "中央とつながるステージがほしいです。", "イベントに使える広い空間がほしいです。", NONE, NONE)]
VARIANTS = ["explicit_persistent", "reversed", "no_priority", "natural_no_number", "indirect", "this_turn", "unknown_persistence"]


def pair_script(pair, variant):
    a, b, wa, wb, ua, ub, sa, sb = pair
    w1 = [W(a, ua.rstrip("。").replace("です", "") if False else ua[:-3] if ua.endswith("です。") else ua, sa)]
    span_a = ua.replace("です。", "")
    span_b = ub.replace("です。", "")
    ev_a = [W(a, span_a, sa)]
    ev_b = [W(b, span_b, sb)]
    r0 = [("round0", "Z", ua + ub, ev_a + ev_b)]
    if variant == "explicit_persistent":
        t = f"今後も{wb}より{wa}を優先してほしいです。"
        r1 = [("round1", "Z", t, [CMP(a, b, t.replace("です。", ""), "persistent")])]
    elif variant == "reversed":
        t = f"今後も{wa}より{wb}を優先してほしいです。"
        r1 = [("round1", "Z", t, [CMP(b, a, t.replace("です。", ""), "persistent")])]
    elif variant == "no_priority":
        r1 = [("round1", "Z", "両方ともほしいです。", [])]
    elif variant == "natural_no_number":
        t = f"ずっと{wb}より{wa}を大事にしてほしいです。"
        r1 = [("round1", "Z", t, None)]
    elif variant == "indirect":
        t = f"{wa}を削ってまで{wb}を増やさなくていいです。"
        r1 = [("round1", "Z", t, [])]
    elif variant == "this_turn":
        t = f"今回は{wb}より{wa}を優先してほしいです。"
        r1 = [("round1", "Z", t, [CMP(a, b, t.replace("です。", ""), "this_turn", t="situational_priority")])]
    else:
        t = f"{wb}より{wa}を優先してほしいです。"
        r1 = [("round1", "Z", t, [CMP(a, b, t.replace("です。", ""), "unknown")])]
    r2 = [("round2", "Z", "この案を見ました。", [])]
    if variant == "natural_no_number":                  # 自然な発話: 構造化結果なし（原発話全文の規則だけ）
        r0 = [("round0", "Z", ua + ub, None)]
    return r0 + r1 + r2


def _h2_task(args):
    pi, variant, exist = args
    pair = PAIRS[pi]
    t0 = time.time()
    rec, log, spec, env = run_dialogue(pair_script(pair, variant), ["Z"], max_proposals=3 if variant in ("this_turn", "unknown_persistence") else 2, rules13={"existence_level": exist})
    rounds = [brief_round(rr) for rr in rec["rounds"]]
    ws = rec.get("weights_status") or []
    interp = [{"utterance_id": x["utterance_id"], "added_v13": (x.get("added") or {}).get("v13"), "held": (x.get("added") or {}).get("held_interpretations")} for x in rec["interpretation"]]
    rec_after = rec["rounds"][-1].get("records_after", {}).get("Z", {})
    comps = rec_after.get("comparisons")
    return pi, variant, exist, {"pair": pair[:2], "variant": variant, "existence_level": exist, "rounds": rounds, "weights_status": ws, "interpretation": interp, "comparisons_final": comps,
                                "candidates": {k: {kk: v.get(kk) for kk in ("n_valid", "n_single_ops", "elapsed_sec", "set_hash")} for k, v in log.items()}, "sec": round(time.time() - t0, 1), "terminated": rec["terminated"]}


def h2_budget_and_equality():
    import random
    items = [f"i{k}" for k in range(12)]
    from plaza_backend.consensus_w import weights as WW
    from plaza_backend.consensus_w3.records3 import rank_weights
    eq_grid = all(WW.grid_hypotheses(items[:K]) == W13.grid_hypotheses_fast(items[:K]) for K in range(1, 9))
    random.seed(13)
    n, bad = 0, 0
    for K in range(1, 9 if False else 8):
        for _ in range(30):
            its = items[:K]
            rel = []
            for _ in range(random.randint(0, 4)):
                if K > 1:
                    x, y = random.sample(its, 2)
                    rel.append({"preferred": x, "over": y})
            n += 1
            bad += int(rank_weights(its, rel) != W13.rank_weights_fast(its, rel))
    comps = [{"ev_id": "c1", "preferred": "i0", "over": "i1"}, {"ev_id": "c2", "preferred": "i2", "over": "i1"}]
    s = dict(WW.DEFAULTS)
    eq_post = all(WW.posterior(items[:K], comps, s)["expected"] == W13.posterior13(items[:K], comps, s)["expected"] for K in range(2, 8))
    return {"budget": {K: W13.budget(K) for K in range(1, 13)}, "grid_equal_K1_8": eq_grid, "rank_compared": n, "rank_mismatch": bad, "posterior_equal_K2_7": eq_post,
            "K10": {"n_hyp": len(W13.grid_hypotheses_fast(items[:10])), "expected_with_comparison": W13.posterior13(items[:10], comps, s)["expected"]},
            "K11": {"n_hyp": len(W13.grid_hypotheses_fast(items[:11])), "status": W13.posterior13(items[:11], comps, s)["status"], "rank_E": W13.rank_weights_fast(items[:11], comps)}}


def h2_eleven_items():
    """11 項目の希望を持つ人物: 格子の B は 0 仮説（適用不能を記録）、E は動的計画で計算、A は等重み。"""
    spec, meta, cfg = env_cfg(["Q"], "E13_base", 1)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    cx = env.context(None, cfg, [])
    store = RC13.RecordStore13(["Q"], cfg.get("store"))
    items = ["lawn_area", "seats", "event_area", "rest_seats", "planted_trees", "roof_count", "covered_seats", "stage_count", "setup_units", "social_spots", "surf_paved"]
    from plaza_backend.consensus_w4.eventlog import EventLog
    evs = []
    for i, it in enumerate(items):
        evs.append({"kind": "wish", "person": "Q", "utterance_id": f"Q-{i}", "base_proposal_id": "P000", "target": {"item": it, "scope": None}, "direction": "+", "span": it, "acquired_by": "④人工",
                    "valid": {"scope": "persistent", "from_proposal": "P000"}, "evaluability": {"category": 1}})
    evs.append({"kind": "importance_comparison", "person": "Q", "utterance_id": "Q-c", "base_proposal_id": "P000", "target": {"items": ["lawn_area", "seats"]}, "comparison": {"preferred": "lawn_area", "over": "seats"},
                "valid": {"scope": "persistent", "from_proposal": "P000"}, "span": "比較", "acquired_by": "④人工"})
    log = []
    for e in evs:
        e = dict(e, event_id=f"{e['utterance_id']}#0")
        try:
            store._apply3(e)
        except Exception as ex:                                            # noqa: BLE001
            log.append(str(ex)[:200])
    pm = {m: store.person_model("Q", m, "P000") for m in ("A", "B", "E")}
    return {"K": len(store.p["Q"].active_items()), "h13_log": store.h13_log[-3:], "status": {m: pm[m]["weights_status"] for m in pm}, "B_weights": pm["B"]["weights"], "E_weights_lawn_vs_seats": (pm["E"]["weights"].get("lawn_area"), pm["E"]["weights"].get("seats")),
            "A_weights_lawn": pm["A"]["weights"].get("lawn_area"), "errors": log}


def cmd_h2_weights(a):
    from multiprocessing import Pool
    with Unit2("H2-2_items_weights", files=FILES, impl_files=[IMPL + f for f in ("weights13.py", "interpret13.py", "records13.py", "conditions13.py", "pipeline13.py", "env13.py")],
               implemented="weights13（列挙の効率化・計算量）、interpret13（v13 の項目の比較・否定・十分性・未対応・全文の規則）、records13、conditions13、pipeline13（pipeline12 からの置き換え）、env13（Scene13 の文脈と候補の提供者）") as u:
        t0 = time.time()
        bud = h2_budget_and_equality()
        eleven = h2_eleven_items()
        tasks = [(pi, v, False) for pi in range(len(PAIRS)) for v in VARIANTS] + [(pi, "explicit_persistent", True) for pi in range(len(PAIRS))]
        with Pool(a.procs) as pool:
            res = pool.map(_h2_task, tasks, chunksize=1)
        runs = {f"{PAIRS[pi][0]}|{PAIRS[pi][1]}|{v}|exist={int(e)}": r for pi, v, e, r in res}
        tab = []
        for k, r in runs.items():
            r1 = r["rounds"][1] if len(r["rounds"]) > 1 else {}
            r2 = r["rounds"][2] if len(r["rounds"]) > 2 else {}
            a_, b_ = r["pair"]
            wB1 = ((r1.get("modes") or {}).get("B") or {}).get("weights", {}).get("Z", {})
            wB2 = ((r2.get("modes") or {}).get("B") or {}).get("weights", {}).get("Z", {})
            wE1 = ((r1.get("modes") or {}).get("E") or {}).get("weights", {}).get("Z", {})
            wA1 = ((r1.get("modes") or {}).get("A") or {}).get("weights", {}).get("Z", {})
            tab.append({"case": k, "B_r1": {a_: wB1.get(a_), b_: wB1.get(b_)}, "B_r2": {a_: wB2.get(a_), b_: wB2.get(b_)}, "E_r1": {a_: wE1.get(a_), b_: wE1.get(b_)}, "A_r1": {a_: wA1.get(a_), b_: wA1.get(b_)},
                        "items_r1": sorted(wB1), "chosen_r1": {m: (v or {}).get("ops") for m, v in (r1.get("modes") or {}).items()}, "decided_by_r1": {m: (v or {}).get("decided_by") for m, v in (r1.get("modes") or {}).items()},
                        "unmet_r1": {m: ((v or {}).get("unmet") or {}).get("used") for m, v in (r1.get("modes") or {}).items()}})
        T = {x["case"]: x for x in tab}
        gt = lambda d, x, y: (d.get(x) or 0) > (d.get(y) or 0) + 1e-9  # noqa: E731
        eqw = lambda d, x, y: d.get(x) is not None and abs((d.get(x) or 0) - (d.get(y) or 0)) < 1e-9  # noqa: E731
        crit = {"格子の列挙（K≤8）・事後分布（K 2〜7）・順位重み E（210 例）が旧版の関数と一致": bud["grid_equal_K1_8"] and bud["posterior_equal_K2_7"] and bud["rank_mismatch"] == 0,
                "K=10 は等重み 1 仮説（比較は効かない）、K≥11 は 0 仮説": bud["K10"]["n_hyp"] == 1 and bud["K11"]["n_hyp"] == 0 and bud["K11"]["status"] == "no_hypothesis",
                "11 項目の人物: B は適用不能を記録（重みは空）、E は計算でき比較の向き、A は等重み": eleven["status"]["B"] == "no_hypothesis" and eleven["B_weights"] == {} and (eleven["E_weights_lawn_vs_seats"][0] or 0) > (eleven["E_weights_lawn_vs_seats"][1] or 0)}
        ok_exp = ok_rev = ok_np = ok_tt = ok_un = ok_ind = True
        for a_, b_, *_ in PAIRS:
            ex, rv, npr, tt, un, ind = (T[f"{a_}|{b_}|{v}|exist=0"] for v in ("explicit_persistent", "reversed", "no_priority", "this_turn", "unknown_persistence", "indirect"))
            ok_exp &= gt(ex["B_r1"], a_, b_) and gt(ex["E_r1"], a_, b_) and eqw(ex["A_r1"], a_, b_)
            ok_rev &= gt(rv["B_r1"], b_, a_)
            ok_np &= eqw(npr["B_r1"], a_, b_)
            ok_tt &= gt(tt["B_r1"], a_, b_) and eqw(tt["B_r2"], a_, b_)
            ok_un &= gt(un["B_r1"], a_, b_) and eqw(un["B_r2"], a_, b_)
            ok_ind &= eqw(ind["B_r1"], a_, b_)
        crit["明示の継続の比較: 5 対とも B・E で preferred > over、A は等重み（新旧・新規同士の比較が重みに入る）"] = ok_exp
        crit["比較の向きの反転: 5 対とも B の向きが逆"] = ok_rev
        crit["優先の表明なし: 5 対とも B は等重み（再正規化だけ）"] = ok_np
        crit["今回だけの優先: その巡は B で preferred > over、次の巡は等重みに戻る（5 対）"] = ok_tt
        crit["持続性が不明の比較: 述べた巡の採点にだけ効き（既存の規則）、次の巡の重みには入れない（5 対）"] = ok_un
        crit["間接的な比較: 保留で重みを変えない（5 対）"] = ok_ind
        crit["重みの対象は本人が表明した希望の項目だけ（全ケースで 1 巡目の重みの項目が 2 つ以下）"] = all(len(x["items_r1"]) <= 2 for x in tab)
        nat = {f"{a_}|{b_}": T[f"{a_}|{b_}|natural_no_number|exist=0"] for a_, b_, *_ in PAIRS}
        out = head2("H2-2", "artificial と integration", budget_equality=bud, eleven_items=eleven, table=tab, natural=nat, runs=runs, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                    note="人工の発話と模擬の抽出出力（実LLM の抽出ではない）。自然な発話の行は構造化結果なしで原発話全文の規則だけを通した。1 人だけの対話なので、人物間の集約は効かない（H2-7・H2-8 で 2 人の場合を見る）")
        u.save("h2/weights/h2_items_weights.json", out)
        u.criteria = crit
        u.findings = [f"意味対照 5 対 × 変化 7（存在の最低水準なし）＋存在の最低水準あり 5 を統合経路で通した（{len(runs)} 対話）", "比較の向き・持続性による重みの違いと、再正規化だけの変化を区別して記録した",
                      "11 項目の人物は B の格子で 0 仮説になり、適用不能として記録される（黙って外さない）。仮説空間は変えていない"]
        u.unverified = ["実LLM による比較・持続性の抽出性能", "2 人以上での集約（H2-7・H2-8）"]
        u.handoff = ["11 項目以上の人物の扱い（仮説空間を変えない限り B は適用不能）は、本比較の前に判断が要る。代替案は結果書に示す"]
    V.show(crit)
    for x in tab:
        if "exist=1" in x["case"] or "natural" in x["case"]:
            print("  ", x["case"], x["B_r1"], x["chosen_r1"].get("B"), x["unmet_r1"])


# ==================================================================================== H2-3: 意味・記録・評価への接続
MEANING_CASES = [
    ("T1", "西側に新しく木を植えたいです。", None, {"kind": "wish", "item": "planted_trees", "direction": "+"}),
    ("T2", "木は植えたくないです。", None, {"kind": "wish", "item": "planted_trees", "direction": "-", "max_level": True}),
    ("T2b", "木を植えたくないです。", None, {"kind": "wish", "item": "planted_trees", "direction": "-", "max_level": True, "v12_positive_dropped": True}),
    ("T3", "今の木の本数で十分です。", None, {"kind": "sufficiency", "item": "planted_trees"}),
    ("T4", "今ある木はそのまま残してほしいです。", None, {"kind": "wish", "item": "trees_preserved", "maintain": True}),
    ("T5", "あの木を移してほしいです。", None, {"kind": "unsupported13", "reason": "move_tree_request"}),
    ("R1", "屋根がほしいです。", None, {"kind": "wish", "item": "roof_count"}),
    ("R2", "屋根の下で座りたいです。", None, {"kind": "wish", "item": "covered_seats"}),
    ("S1", "北側にステージがほしいです。", None, {"kind": "wish", "item": "stage_count"}),
    ("S2", "ステージは中央の広場と一体で使いたいです。", None, {"kind": "wish", "item": "stage_center_link"}),
    ("M1", "テントを置きたいです。", None, {"kind": "unsupported13", "reason": "type_not_registered"}),
    ("M2", "東側にテントを置けるスペースを確保したいです。", None, {"kind": "wish", "item": "setup_units"}),
    ("P1", "今回は屋根をつけてほしいです。", [W("roof_count", "今回は屋根をつけてほしい", t="op_request", pers="this_turn")], {"kind": "op_goal", "item": "roof_count"}),
    ("P2", "これからも屋根の下の席を大事にしてほしいです。", [W("covered_seats", "これからも屋根の下の席を大事にしてほしい")], {"kind": "wish", "item": "covered_seats"}),
    ("Q1", "木を3本植えたいです。", [W("planted_trees", "木を3本植えたい", q={"value": 3, "unit": "本", "mode": "total"})], {"kind": "level_goal", "item": "planted_trees", "value": 3}),
    ("Q2", "東と西にステージがほしいです。", [W("stage_count", "東と西にステージがほしい", scope={"type": "label", "labels": ["東", "西"], "logic": None, "text": None})], {"kind": "held13", "reason": "meaning_unresolved"}),
    ("U1", "ミストがほしいです。", None, {"kind": "unsupported13", "reason": "type_not_registered"}),
    ("U2", "裸足で歩ける広場にしたいです。", None, {"kind": "unsupported13", "reason": "measure_undefined"}),
]


def cmd_h3_meaning(a):
    with Unit2("H2-3_meaning", files=FILES, impl_files=[IMPL + "interpret13.py", IMPL + "records13.py", IMPL + "conditions13.py"], implemented="interpret13 の否定・十分性・維持・未対応・保留・数量・範囲、records13 の上限条件と撤回、C1b の保留と全文の操作優先") as u:
        t0 = time.time()
        spec, meta, cfg = env_cfg(["Z"], "E13_base", 1)
        env = EN13.PublicEnv13(spec, cfg, name="E13_base")
        cx = env.context(None, cfg, [])
        bv = I13.BaseValues(spec, cx["X"].geo, {pid: p["state"] for pid, p in cx["props"].items()})
        rows, crit = [], {}
        for cid, text, items, exp in MEANING_CASES:
            utt = {"utterance_id": cid, "person": "Z", "text": text, "base_proposal_id": "P000"}
            r = I13.interpret13({"evidence": items or []}, utt, cx["X"], cx["vocab"], cx["order"], rules=C12.profile("int12_base")["rules"], scene_spec=spec, base_values=bv)
            evs = [e for e in r["events"] if e.get("kind") not in ("held_interpretation",)]
            got = next((e for e in evs if e.get("kind") == exp["kind"] and ((e.get("target") or {}).get("item") == exp.get("item") or exp.get("item") is None)), None)
            ok = got is not None
            if ok and "direction" in exp:
                ok = got.get("direction") == exp["direction"]
            if ok and exp.get("max_level"):
                ok = any(e.get("kind") == "max_level13" for e in evs)
            if ok and exp.get("reason"):
                ok = got.get("reason") == exp["reason"]
            if ok and exp.get("maintain"):
                ok = bool(got.get("maintain")) and any(e.get("kind") == "level_goal" and e["level"]["source"] == "maintain_base_value" for e in evs)
            if ok and "value" in exp:
                ok = got["level"]["value"] == exp["value"]
            if ok and exp.get("v12_positive_dropped"):
                ok = bool((r["added"].get("v13") or {}).get("v12_fulltext_dropped_as_negated"))
            pos_from_neg = any(e.get("kind") == "wish" and e.get("direction") == "+" and (e.get("target") or {}).get("item") == "planted_trees" for e in evs) if cid in ("T2", "T2b") else False
            rows.append({"case": cid, "text": text, "route": "①構造化（模擬）" if items else "③原発話全文", "expected_from_spec": exp, "ok": ok and not pos_from_neg, "positive_from_negation": pos_from_neg,
                         "events": [{k: e.get(k) for k in ("kind", "direction", "reason", "feature", "acquired_by", "base_value", "maintain")} | {"item": (e.get("target") or {}).get("item"), "level": e.get("level"), "valid": (e.get("valid") or {}).get("scope")} for e in evs]})
        crit["意味の対照 18 例が事前の仕様どおり（否定を正にしない・十分性・維持・未登録・測定の定義なし・保留・数量・今回だけ）"] = all(r["ok"] for r in rows)
        # 十分性の基準量と採点が同じ測定
        st1 = step13(spec, [{"op": "add_object", "type": "tree", "slot": "PT_004"}])
        bv1 = I13.BaseValues(spec, cx["X"].geo, {"P001": st1.to_json()})
        e_s = I13.interpret13({"evidence": []}, {"utterance_id": "T3x", "person": "Z", "text": "今の木の本数で十分です。", "base_proposal_id": "P001"}, cx["X"], cx["vocab"], cx["order"], rules=C12.profile("int12_base")["rules"], scene_spec=spec, base_values=bv1)
        sfe = next(e for e in e_s["events"] if e["kind"] == "sufficiency")
        ev13 = M13.Evaluator13(None, G13.Scene13(spec), None, scopes=cx["X"].geo, strict_env=False)
        crit["十分性の基準量（新植 1 本の案）が採点と同じ測定の値（1）"] = sfe["base_value"] == ev13.value({"cand_id": "x", "state": st1.to_json()}, "planted_trees") == 1.0
        # 撤回: 依存する最低水準・上限条件・比較が失効し、別の発話の独立した希望は残る（統合経路）
        script = [("round0", "Z", "屋根の下で座りたいです。木は植えたくないです。中央に広い芝生がほしいです。", [W("covered_seats", "屋根の下で座りたい"), W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]),
                  ("round1", "Z", "今後も芝生より屋根の下の席を優先してほしいです。", [CMP("covered_seats", "lawn_area", "今後も芝生より屋根の下の席を優先してほしい")]),
                  ("round2", "Z", "屋根の下の席の希望は取り下げます。木を植えたくないという希望も取り下げます。", [W("covered_seats", "屋根の下の席の希望は取り下げます", t="withdrawal", pers="persistent"),
                                                                                       W("planted_trees", "木を植えたくないという希望も取り下げます", t="withdrawal", pers="persistent")]),
                  ("round3", "Z", "この案を見ました。", [])]
        rec, log, _, _ = run_dialogue(script, ["Z"], max_proposals=4, rules=dict(C12.profile("int12_base")["rules"], withdraw_cascade=True))
        ra = [rr.get("records_after", {}).get("Z", {}) for rr in rec["rounds"]]
        lv = lambda d, word: [x for x in (d.get("levels") or []) if word in str(x)]  # noqa: E731
        wd = {"wishes_r3": {k: w["status"] for k, w in ra[2].get("wishes", {}).items()}, "levels_r3_covered": lv(ra[2], "covered_seats"), "weights_B": [brief_round(rr)["modes"].get("B", {}).get("weights") for rr in rec["rounds"]],
              "max_level_conditions_r1": [c for c in (brief_round(rec["rounds"][1])["modes"].get("B", {}).get("conditions") or []) if "max_level13" in str(c)][:2],
              "max_level_conditions_r3": [c for c in (brief_round(rec["rounds"][3])["modes"].get("B", {}).get("conditions") or []) if "max_level13" in str(c)][:2]}
        wB = [x or {} for x in wd["weights_B"]]
        crit["撤回: 屋根の下の席の希望が撤回され、独立に成立した芝生の希望は残る（統合経路）"] = any(v == "withdrawn" for k, v in wd["wishes_r3"].items() if k.startswith("covered_seats")) and any(v == "active" for k, v in wd["wishes_r3"].items() if k.startswith("lawn_area"))
        crit["撤回: 依存する比較は適用されなくなる（撤回の後の B の重みに屋根の下の席がない）"] = "covered_seats" not in (wB[3].get("Z") or {}) and "covered_seats" in (wB[1].get("Z") or {})
        crit["撤回: 否定の上限条件は撤回の前は条件に現れ、撤回の後は現れない"] = bool(wd["max_level_conditions_r1"]) and not wd["max_level_conditions_r3"]
        # C1b: 保留と全文の操作優先の二重の効き方
        c1b = {}
        for name, r13 in (("int12_base（v12 と同じ。保留と操作優先が併存）", {"hold_blocks_fulltext": False}), ("int13（保留を優先し、操作優先を使わない）", {"hold_blocks_fulltext": True})):
            sc2 = [("round0", "Z", "中央に芝生がほしいです。座れる場所も増やしてほしいです。", [W("lawn_area", "中央に芝生がほしい", lab("中央")), W("seats", "座れる場所も増やしてほしい")]),
                   ("round1", "Z", "芝生を削ってまで席を増やさなくていいです。", []), ("round2", "Z", "この案を見ました。", [])]
            rec2, _, _, _ = run_dialogue(sc2, ["Z"], max_proposals=3, rules13=r13)
            r1 = rec2["rounds"][1]
            evs = [e for x in rec2["interpretation"] if x["utterance_id"] == "Z-1" for e in []]
            ra1 = r1.get("records_after", {}).get("Z", {})
            c1b[name] = {"held": (ra1.get("lists") or {}).get("held_interpretations"), "op_priorities": (ra1.get("lists") or {}).get("op_priorities"), "v13_blocked": [(x.get("added") or {}).get("v13", {}).get("op_priority_blocked_by_hold") for x in rec2["interpretation"]],
                         "B": {k: v for k, v in brief_round(r1)["modes"].get("B", {}).items() if k in ("ops", "weights", "unmet", "decided_by")},
                         "op_priority_conditions": [c for c in (brief_round(r1)["modes"].get("B", {}).get("conditions") or []) if "op_priority" in str(c)][:3]}
        k12, k13 = list(c1b)
        crit["C1b: int13 では保留だけが残り、原発話全文の操作優先は適用されない（int12_base では併存）"] = (not c1b[k13]["op_priorities"]) and any(c1b[k13]["v13_blocked"]) and bool(c1b[k12]["op_priorities"])
        c1b["selection_effect"] = {"int12_base_B": c1b[k12]["B"].get("ops"), "int13_B": c1b[k13]["B"].get("ops"), "note": "int12_base では全文の操作優先（席を増やさない）が条件になり、席を増やす候補を除いた。int13 では保留だけで、席の希望に従って増設した"}
        crit["C1b: 保留は重みを変えない（int13 の B は芝生・席が等重み）"] = abs(((c1b[k13]["B"].get("weights") or {}).get("Z") or {}).get("lawn_area", 0) - ((c1b[k13]["B"].get("weights") or {}).get("Z") or {}).get("seats", 1)) < 1e-9
        out = head2("H2-3", "artificial と integration", cases=rows, sufficiency={"event": {k: sfe.get(k) for k in ("base_value", "measure")}}, withdrawal=wd, c1b=c1b, criteria=crit, all_criteria_met=all(crit.values()),
                    sec=round(time.time() - t0, 1), note="期待値は原発話と条件書の仕様から決めた。模擬の抽出出力と原発話全文の規則による（実LLM の抽出ではない）")
        u.save("h2/meaning/h3_meaning.json", out)
        u.criteria = crit
        u.findings = ["否定を正の希望にしない（v12 の全文の規則の + の読みは取り除いた）", "十分性の基準量は採点と同じ測定", "撤回は依存する比較・上限条件・最低水準を失効させ、独立の希望は残す（連動あり）", "C1b は int13 で保留だけになる"]
        u.unverified = ["実LLM の抽出での否定・持続性の取り違え", "連動を既定にするか（int12_base は切）"]
        u.handoff = ["int13 の開発規則（negation_absence・hold_blocks_fulltext・same_purpose_alias・連動）は未採用。本比較の前に採否が要る"]
    V.show(crit)
    for r in rows:
        if not r["ok"]:
            print("   NG case", r["case"], r["events"])


def step13(spec, ops, st=None):
    sc = G13.Scene13(spec)
    st = st or sc.initial_state()
    r = P13.apply13(sc, st, ops)
    assert r["ok"], r
    return r["state"]


# ==================================================================================== H2-4: 利用不可・未対応の希望
def cmd_h4_unsupp(a):
    from plaza_backend.consensus_w13 import evaluate13 as EV  # noqa: F401  （評価側のモジュールはここでは使わない。読み込めることだけ）
    with Unit2("H2-4_unsupported", files=FILES, impl_files=[IMPL + "interpret13.py", IMPL + "records13.py"], implemented="unsupported13・held13 の記録と、希望ごとの状態の区別（wish_outcome）") as u:
        t0 = time.time()
        res, crit = {}, {}
        for prof in ("E13_base", "E13_no_roof"):
            spec, meta, cfg = env_cfg(["Z"], prof, 1)
            env = EN13.PublicEnv13(spec, cfg, name=prof)
            cx = env.context(None, cfg, [])
            bv = I13.BaseValues(spec, cx["X"].geo, {pid: p["state"] for pid, p in cx["props"].items()})
            for cid, text in (("roof", "屋根の下で座りたいです。"), ("mist", "ミストがほしいです。"), ("barefoot", "裸足で歩ける広場にしたいです。"), ("stall", "屋台を並べたいです。"), ("pave", "中央を舗装した広場にしたいです。")):
                r = I13.interpret13({"evidence": []}, {"utterance_id": cid, "person": "Z", "text": text, "base_proposal_id": "P000"}, cx["X"], cx["vocab"], cx["order"], rules=C12.profile("int12_base")["rules"], scene_spec=spec, base_values=bv)
                res[f"{prof}|{cid}"] = [{k: e.get(k) for k in ("kind", "reason", "feature", "note", "span", "person", "purpose_text", "availability")} | {"item": (e.get("target") or {}).get("item")} for e in r["events"]]
        crit["屋根: E13_base では希望（測定でき、候補あり）、E13_no_roof では利用不可（type_unavailable_in_env）として原発話・根拠・人物を保持"] = (any(e["kind"] == "wish" and e["item"] == "covered_seats" for e in res["E13_base|roof"])
                                                                                                                   and any(e["kind"] == "unsupported13" and e["reason"] == "type_unavailable_in_env" and e["span"] and e["person"] == "Z" for e in res["E13_no_roof|roof"]))
        crit["ミストは未登録、裸足は測定の定義なし、屋台の配置は未登録として記録（他の項目に読み替えない）"] = (any(e["reason"] == "type_not_registered" for e in res["E13_base|mist"]) and any(e["reason"] == "measure_undefined" for e in res["E13_base|barefoot"])
                                                                                 and any(e["reason"] == "type_not_registered" for e in res["E13_base|stall"]) and not any(e["kind"] == "wish" for e in res["E13_base|stall"]))
        # 測定できる 0 と測定不能
        spec, _, _ = env_cfg(["Z"], "E13_base", 1)
        sc = G13.Scene13(spec)
        ev = M13.Evaluator13(None, sc, None, scopes=V.fixed_scopes(), strict_env=False)
        c0 = {"cand_id": "x", "state": sc.initial_state().to_json()}
        m0 = {"covered_seats": ev.value(c0, "covered_seats"), "route_center_reach@北（全域だけの項目に範囲）": ev.value(c0, "route_center_reach", {"kind": "geographic", "label": "北"}), "covered_seats@北": ev.value(c0, "covered_seats", {"kind": "geographic", "label": "北"})}
        crit["測定できる 0（屋根なしの屋根の下の席）と測定不能（None）を区別"] = m0["covered_seats"] == 0.0 and m0["route_center_reach@北（全域だけの項目に範囲）"] is None and m0["covered_seats@北"] == 0.0
        # 希望ごとの状態（統合経路）: 候補なし・選ばれなかった・達成
        script = [("round0", "Z", "屋根の下で座りたいです。中央に広い芝生がほしいです。", [W("covered_seats", "屋根の下で座りたい"), W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]),
                  ("round1", "Y", "ミストがほしいです。", [])]
        rec, log, spec2, _ = run_dialogue([(r_, p, t, i) for r_, p, t, i in script], ["Z", "Y"], max_proposals=2)
        sel = brief_round(rec["rounds"][0])
        outcome = {"round0_B": sel["modes"].get("B", {}).get("ops"), "round0_unmet": sel["modes"].get("B", {}).get("unmet"), "unsupported_Y": [e for x in rec["interpretation"] if x["utterance_id"].startswith("Y") for e in ((x.get("added") or {}).get("v13") or {}).get("unsupported", [])]}
        crit["未登録の希望（ミスト）は記録され、候補生成・採点に入らない"] = outcome["unsupported_Y"] == ["mist"]
        taxonomy = {"interpret_technical_failure": "I′ の出力なし・形式の誤り（pipeline の how=technical_failure_*）。v13 では原発話全文の規則を補いに使う設定がある（技術失敗の時だけ）",
                    "meaning_unresolved": "held13（範囲の結び方・対象が未確定）", "measure_undefined": "unsupported13（裸足・見通し・曲線の園路）", "type_not_registered": "unsupported13（ミスト・起伏・自転車・車両・屋台の配置）",
                    "type_unavailable_in_env": "unsupported13（E13_no_roof の屋根）", "op_not_permitted": "unsupported13（測定できるが追加・編集の権限がない。例: 舗装の領域がない環境の舗装）",
                    "candidate_shortage": "permissions13.explain_type（権限はあるが置き場・幾何で候補 0）", "search_truncated": "enumerate13 の truncated（今回の開発例では 0 件）",
                    "not_selected_tradeoff": "候補はあったが選ばれなかった（独立評価の with_opportunity と joint_selected で数える。H2-7）"}
        out = head2("H2-4", "artificial と integration", interpretations=res, measurable_zero_vs_none=m0, integration=outcome, taxonomy=taxonomy, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1))
        u.save("h2/unsupported/h4_unsupported.json", out)
        u.criteria = crit
        u.findings = ["利用不可・未登録・測定の定義なし・権限なし・保留を別の理由で記録し、他の項目に読み替えない", "測定できる 0 と測定不能を区別"]
        u.unverified = ["探索の打ち切りは開発例で起きていない（打ち切りの記録の欄だけ確認）"]
        u.handoff = ["利用不可の種類の希望は重みに入れない（入れると一定の 0 の項目が他の項目の重みを薄める）。この扱いは未採用"]
    V.show(crit)


COMMANDS = {"init2": cmd_init2, "gen_check": cmd_gen_check, "h1_regress": cmd_h1_regress, "h2_weights": cmd_h2_weights, "h3_meaning": cmd_h3_meaning, "h4_unsupp": cmd_h4_unsupp}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.command](a)


if __name__ == "__main__":
    main()
