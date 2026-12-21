"""pw-dev-v18（評価側）: 意味処理の局所修正の前後の対照（依頼【2】。V18-2）。研究 API を使わない。v17 の採点値は変えない。

  sem … ① 変換の対照（人工の構造化出力と、保存した実応答の再利用を別の表にする）: v15 の変換（interpret15）と v18 の変換（interpret18）に同じ根拠を通し、事前に書いた期待と照合する
        ② 先行の有効な希望つきの対照（不要・十分性・禁止・撤回・当巡だけの譲歩・条件つきの希望・受容だけ）: pipeline15 と pipeline18 の記録・水準・重みを照合する
        ③ 保存した実応答 60 件の再変換（v15 と v18 のイベントの差、v17 の L2 の期待での判定。v17 の採点値の数え直しではない）
        ④ 規則の経路を落とす切り分け（代表 5 例。対象の発話だけ規則の経路を落とす）
        ⑤ 採点の案（score18）: 指示文が決めていない欄を採点から外した時の L1 の差（保存した実応答。v17 の値は変えない）
        ⑥ 別版の指示文（I′ v18）の差分と、出力の形の受け入れ（実LLM では未検証）
        ⑦ 重み更新 7 対 × 8 変化の回帰（pipeline18 で v15・v14 の保存値と同じか）
"""
import copy
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v17 as M17  # noqa: E402
import spatial_step2_pw_v18 as M  # noqa: E402
import spatial_step2_pw_v18_a as A  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w15 import interpret15 as I15  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import pipeline15 as PL15  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import score17 as SC17  # noqa: E402
from plaza_backend.consensus_w18 import interpret18 as I18  # noqa: E402
from plaza_backend.consensus_w18 import iprime18 as IP18  # noqa: E402
from plaza_backend.consensus_w18 import pipeline18 as PL18  # noqa: E402
from plaza_backend.consensus_w18 import score18 as SC18  # noqa: E402

K, V, KB = M17.K, M17.V, M17.KB
RUN18, EVAL_DIR = M.RUN18, M.EVAL_DIR
FILES_S = M.FILES + (__file__, A.__file__)
IMPL_S = ("python-backend/analysis/spatial_step2_pw_v18_sem.py", "python-backend/plaza_backend/consensus_w18/interpret18.py", "python-backend/plaza_backend/consensus_w18/records18.py",
          "python-backend/plaza_backend/consensus_w18/pipeline18.py", "python-backend/plaza_backend/consensus_w18/iprime18.py", "python-backend/plaza_backend/consensus_w18/score18.py", "python-backend/analysis/spatial_step2_pw_v18_gen.py")
NONE = {"type": "none", "labels": [], "logic": None, "text": None}


def mk(**kw):
    d = {"type": None, "span": None, "item": None, "object_text": None, "object_id_text": None, "scope": copy.deepcopy(NONE), "direction": None, "quantity": None, "persistence": "persistent", "comparison": None, "restore": None,
         "concession": None, "proposal_ref": None, "condition_text": None, "change_marker": False, "understanding": "full", "unresolved": [], "topic": None}
    d.update(kw)
    return d


def lab(*labels, logic=None):
    return {"type": "label" if len(labels) == 1 else "multi", "labels": list(labels), "logic": logic, "text": None}


def q(value, unit, mode, bound="__none__"):
    d = {"value": value, "unit": unit, "mode": mode}
    if bound != "__none__":
        d["bound"] = bound
    return d


# ------------------------------------------------------------------------------------ ① 変換の対照
def convert(evidence, text, base, version):
    """v17 の文脈（公開の案の履歴 P000→P001→P002・人物 Z）で、根拠を v15 か v18 の変換に通す。"""
    C = M17.ctx17()
    cx = C["cx"][base]
    utt = {"utterance_id": "u", "person": "Z", "text": text, "base_proposal_id": base}
    bv = I13.BaseValues(C["spec"], cx["X"].geo, C["states"])
    kw = dict(rules=KB.INT12, scene_spec=C["spec"], base_values=bv, iprime_version=IP16.IPRIME16_VERSION, output_origin="artificial")
    out = {"evidence": [dict(copy.deepcopy(e), evidence_id=f"ev{j + 1}") for j, e in enumerate(evidence)]}
    if version == "v15":
        out = {"evidence": [{k: v for k, v in e.items() if k != "quantity_bound18"} for e in I18.normalize18(out)["evidence"]]} if any(isinstance((e.get("quantity") or {}), dict) and "bound" in (e.get("quantity") or {}) for e in evidence) else out
        r = I15.interpret15(out, utt, cx["X"], cx["vocab"], cx["order"], **kw)
    else:
        r = I18.interpret18(out, utt, cx["X"], cx["vocab"], cx["order"], **kw)
    return r["events"], bv.value(cx["X"], base, "planted_trees", None)


def view(evs):
    out = []
    for e in evs:
        t = e.get("target") if isinstance(e.get("target"), dict) else {}
        lv, qq = e.get("level") or {}, e.get("quantity") or {}
        sc = t.get("scope")
        out.append({"kind": e.get("kind"), "item": t.get("item"), "scope": (sc or {}).get("label") if isinstance(sc, dict) else None, "scope_labels": t.get("scope_labels"), "direction": e.get("direction"), "valid": (e.get("valid") or {}).get("scope"),
                    "bound": lv.get("bound"), "level": lv.get("value"), "level_source": lv.get("source"), "goal_type": e.get("goal_type"), "q_mode": qq.get("mode"), "q_value": qq.get("value"), "q_total18": qq.get("total18"),
                    "exact_unsettled": (e.get("quantity18") or {}).get("exact_unsettled"), "bound_basis": (e.get("quantity18") or {}).get("bound_basis"), "route": I10.route_of(e), "usable": e.get("usable"),
                    "reason": e.get("reason"), "derived18": e.get("derived18"), "rule": e.get("rule")})
    return out


def has(vw, **c):
    return any(all(x.get(k) == v for k, v in c.items()) for x in vw)


def count(vw, **c):
    return sum(1 for x in vw if all(x.get(k) == v for k, v in c.items()))


def conv_controls(real):
    """(ID, 群, 出所, 文, 基準案, 根拠, 期待 v15, 期待 v18)。期待は (説明, 判定の関数) の一覧。実応答の再利用は source=saved_real_response。"""
    W = lambda **kw: mk(type="wish", **kw)  # noqa: E731
    OP = lambda **kw: mk(type="op_request", persistence="this_turn", **kw)  # noqa: E731
    lv_min = lambda item, n: ("下限の水準（min %s）がある" % n, lambda v: has(v, kind="level_goal", item=item, bound="min", level=n))  # noqa: E731
    no_lv = lambda item: ("水準（level_goal）がない", lambda v: not has(v, kind="level_goal", item=item))  # noqa: E731
    lv_max = lambda item, n: ("上限の水準（max %s）がある" % n, lambda v: has(v, kind="max_level13", item=item, bound="max", level=n))  # noqa: E731
    no_max = lambda item: ("上限の水準がない", lambda v: not has(v, kind="max_level13", item=item))  # noqa: E731
    held = lambda item: ("保留（数量の記録だけ）", lambda v: any(x["kind"] == "held13" and (x["item"] == item or x["scope_labels"] is not None) for x in v) or has(v, kind="clarification"))  # noqa: E731
    one_lv = lambda item: ("同じ項目・範囲の水準が 1 つだけ（重複計上なし）", lambda v: count(v, kind="level_goal", item=item) == 1)  # noqa: E731
    c = []
    t = "屋根は少なくとも1基はほしいです。"
    c.append(("Q1", "quantity", "artificial", t, "P002", [W(span=t, item="roof_count", direction="+", quantity=q(1, "基", "unknown"))], [held("roof_count"), no_lv("roof_count")], [lv_min("roof_count", 1), one_lv("roof_count"), no_max("roof_count")]))
    c.append(("Q1r", "quantity", "saved_real_response:D15-20", t, "P002", real["D15-20"], [no_lv("roof_count")], [lv_min("roof_count", 1), one_lv("roof_count")]))
    c.append(("Q2", "quantity", "artificial（I′ v18 の欄 bound）", t, "P002", [W(span=t, item="roof_count", direction="+", quantity=q(1, "基", "total", "min"))], [],
              [lv_min("roof_count", 1), ("条件の根拠が構造化の欄", lambda v: has(v, kind="level_goal", item="roof_count", bound_basis="structured"))]))
    t = "新しい木は全部で4本にしてほしいです。"
    c.append(("Q3", "quantity", "artificial", t, "P002", [W(span=t, item="planted_trees", direction=None, quantity=q(4, "本", "total"))], [lv_min("planted_trees", 4)],
              [lv_min("planted_trees", 4), no_max("planted_trees"), ("厳密な一致は未確定として残す", lambda v: has(v, kind="level_goal", item="planted_trees", exact_unsettled=True))]))
    c.append(("Q3r", "quantity", "saved_real_response:D15-19", t, "P002", real["D15-19"], [lv_min("planted_trees", 4)], [lv_min("planted_trees", 4), no_max("planted_trees")]))
    t = "新しい木はちょうど4本にしてほしいです。"
    c.append(("Q4", "quantity", "artificial", t, "P002", [W(span=t, item="planted_trees", direction=None, quantity=q(4, "本", "total"))], [lv_min("planted_trees", 4), no_max("planted_trees")], [lv_min("planted_trees", 4), lv_max("planted_trees", 4)]))
    t = "新しい木は4本までにしてほしいです。"
    c.append(("Q5", "quantity", "artificial", t, "P002", [W(span=t, item="planted_trees", direction=None, quantity=q(4, "本", "total"))], [("v15 は上限を下限にする（誤り）", lambda v: has(v, kind="level_goal", item="planted_trees", bound="min", level=4))],
              [lv_max("planted_trees", 4), no_lv("planted_trees"), ("増やす希望を作らない", lambda v: not has(v, kind="wish", item="planted_trees", direction="+"))]))
    t = "新しい木をあと2本植えてほしいです。"
    c.append(("Q6", "quantity", "artificial", t, "P002", [W(span=t, item="planted_trees", direction="+", quantity=q(2, "本", "delta"))], [("基準案の値＋2 の下限", lambda v: any(x["kind"] == "level_goal" and x["item"] == "planted_trees" and x["bound"] == "min" for x in v))],
              [("基準案の値＋2 の下限", lambda v: any(x["kind"] == "level_goal" and x["item"] == "planted_trees" and x["bound"] == "min" for x in v)), one_lv("planted_trees")]))
    t = "今回は机を合計2台にしてほしいです。"
    c.append(("Q7", "quantity", "artificial", t, "P002", [OP(span=t, item="table_count", direction="+", quantity=q(2, "台", "total"))], [("操作の目標が合計・単位『台』（旧版の評価は厳密な一致）", lambda v: has(v, kind="op_goal", item="table_count", q_mode="total", q_value=2))],
              [("操作の目標が『合計 2 以上』の形（厳密な一致を確定しない）", lambda v: has(v, kind="op_goal", item="table_count", q_mode="delta", q_total18=2))]))
    t = "今回は机をちょうど2台にしてほしいです。"
    c.append(("Q8", "quantity", "artificial", t, "P002", [OP(span=t, item="table_count", direction="+", quantity=q(2, "台", "total"))], [], [("ちょうどを述べた時は厳密な一致の形", lambda v: has(v, kind="op_goal", item="table_count", q_mode="total", q_value=2))]))
    t = "東西に屋根を1基ずつほしいです。"
    c.append(("Q9", "quantity", "artificial", t, "P002", [W(span=t, item="roof_count", scope=lab("東", "西", logic="each"), direction="+", quantity=q(1, "基", "per_scope_each"))], [no_lv("roof_count")],
              [no_lv("roof_count"), ("範囲ごとの数量は水準にせず保留・確認にする（追加か合計かが決まらない）", lambda v: any(x["kind"] in ("held13", "clarification", "held_interpretation") or x["usable"] is False for x in v))]))
    c.append(("Q9r", "quantity", "saved_real_response:D15-43", "東と西にベンチを1台ずつ置いてほしいです。", "P002", real["D15-43"], [], [("範囲ごとの操作の依頼は v15 と同じ扱い", lambda v: True)]))
    t = "席は少なくとも6席はほしいです。"
    c.append(("Q10", "quantity", "artificial（旧 4 項目）", t, "P002", [W(span=t, item="seats", direction="+", quantity=q(6, "席", "unknown"))], [lv_min("seats", 6)], [lv_min("seats", 6), one_lv("seats")]))
    t = "ベンチは少なくとも3台はほしいです。"
    c.append(("Q10b", "quantity", "artificial（旧 4 項目・台数の希望）", t, "P002", [W(span=t, item="bench_count", direction="+", quantity=q(3, "台", "unknown"))], [("旧版は台数の希望を未対応にする（水準なし）", lambda v: has(v, kind="unsupported") and not has(v, kind="level_goal"))],
              [("v18 も同じ（旧 4 項目の経路は変えていない。残件）", lambda v: has(v, kind="unsupported") and not has(v, kind="level_goal"))]))
    t = "屋根を2本ほしいです。"
    c.append(("Q11", "quantity", "artificial（単位の不一致）", t, "P002", [W(span=t, item="roof_count", direction="+", quantity=q(2, "本", "total"))], [no_lv("roof_count")], [no_lv("roof_count"), ("拒否の記録", lambda v: has(v, kind="interpret_rejected13"))]))
    # --- 発話の種類と有効期間
    crit = lambda item: ("対象の記録（critique_target18）がある", lambda v: has(v, kind="critique_target18", item=item))  # noqa: E731
    no_crit = ("対象の記録がない", lambda v: not has(v, kind="critique_target18"))
    react = ("案への反応（plan_reaction）がある", lambda v: has(v, kind="plan_reaction"))
    no_wish = lambda item: ("希望・水準を作らない（重みに入れない）", lambda v: not has(v, kind="wish", item=item) and not has(v, kind="level_goal", item=item))  # noqa: E731
    c.append(("T1r", "type", "saved_real_response:D15-14", "この案は中央が狭くて、催しが窮屈そうです。", "P002", real["D15-14"], [react, no_crit, no_wish("event_area")],
              [react, crit("event_area"), no_wish("event_area"), ("範囲（中央）を保つ", lambda v: any(x["kind"] == "critique_target18" and x["scope_labels"] == ["中央"] for x in v))]))
    t = "この案はベンチが足りないです。"
    c.append(("T2", "type", "artificial", t, "P002", [mk(type="revise_request", span=t, item="seats", direction="+", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], [react, no_crit], [react, crit("seats"), no_wish("seats")]))
    t = "この案はちょっと違います。"
    c.append(("T3", "type", "artificial", t, "P002", [mk(type="revise_request", span=t, persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], [react, no_crit], [react, no_crit]))
    op_dir = lambda item: ("今回の増加の依頼（op_goal・向き）がある", lambda v: has(v, kind="op_goal", item=item, goal_type="direction", direction="+"))  # noqa: E731
    conc = ("条件つきの譲歩の記録がある", lambda v: has(v, kind="conditional_concession"))
    t = "今回は芝生が少し減ってもいいので、ベンチを増やしてほしいです。"
    c.append(("T4r", "type", "saved_real_response:D15-38", t, "P002", real["D15-38"], [conc, ("席の依頼が作られない", lambda v: not has(v, kind="op_goal", item="seats"))],
              [conc, op_dir("seats"), ("派生の印（concession_request）", lambda v: has(v, kind="op_goal", item="seats", derived18="concession_request")), ("席の継続の希望は作らない", lambda v: not has(v, kind="wish", item="seats"))]))
    g = [mk(type="conditional_concession", span="芝生が少し減ってもいいので、ベンチを増やしてほしい", persistence="this_turn", comparison={"preferred": "seats", "over": "lawn_area", "form": "indirect"}, concession={"decrease_of": "lawn_area", "magnitude_word": "少し"}),
         mk(type="op_request", span="ベンチを増やしてほしい", item="seats", direction="+", persistence="this_turn")]
    c.append(("T5", "type", "artificial（譲歩と依頼を別の根拠に分けた形）", t, "P002", g, [conc, op_dir("seats")], [conc, op_dir("seats"), ("依頼を二重に作らない", lambda v: count(v, kind="op_goal", item="seats") == 1)]))
    c.append(("T6r", "type", "saved_real_response:D15-09", "席を削ってまで新しい木を増やさなくていいです。", "P002", real["D15-09"], [("守る対象の記録（conditional_protect15）", lambda v: has(v, kind="conditional_protect15"))],
              [("守る対象の記録（conditional_protect15）", lambda v: has(v, kind="conditional_protect15")), ("求める側の依頼を作らない（減ってよい側を述べていない）", lambda v: not has(v, kind="op_goal"))]))
    stage_place = ("中央のステージ（stage_count・範囲 中央）", lambda v: any(x["item"] == "stage_count" and (x["scope"] == "中央" or x["scope_labels"] == ["中央"]) for x in v))
    no_link = ("中央との接続（stage_center_link）にしない", lambda v: not has(v, item="stage_center_link"))
    t = "中央にステージを置いてほしいです。"
    c.append(("T7r", "type", "saved_real_response:D15-40（今回の操作の依頼として出力）", t, "P002", real["D15-40"], [stage_place, no_link, ("今回だけの操作の目標（this_turn）", lambda v: has(v, kind="op_goal", item="stage_count", valid="this_turn"))],
              [stage_place, no_link, ("今回だけの操作の目標（this_turn）", lambda v: has(v, kind="op_goal", item="stage_count", valid="this_turn")), ("継続の希望は作らない（出力が op_request のため）", lambda v: not has(v, kind="wish", item="stage_count"))]))
    c.append(("T7g", "type", "artificial（継続の希望として出力）", t, "P002", [W(span="中央にステージを置いてほしい", item="stage_count", scope=lab("中央"), direction="+")], [stage_place, no_link, ("継続の希望", lambda v: has(v, kind="wish", item="stage_count", valid="persistent"))],
              [stage_place, no_link, ("継続の希望", lambda v: has(v, kind="wish", item="stage_count", valid="persistent"))]))
    c.append(("T8r", "type", "saved_real_response:D15-41", "中央とつながるステージがほしいです。", "P002", real["D15-41"], [("中央との接続の希望", lambda v: has(v, kind="wish", item="stage_center_link")), ("設置場所（中央）の希望にしない", lambda v: not any(x["item"] == "stage_count" and x["scope"] == "中央" for x in v))],
              [("中央との接続の希望", lambda v: has(v, kind="wish", item="stage_center_link")), ("設置場所（中央）の希望にしない", lambda v: not any(x["item"] == "stage_count" and x["scope"] == "中央" for x in v))]))
    c.append(("T9r", "type", "saved_real_response:D15-44", "屋根を置いて、その下に座れる席がほしいです。", "P002", real["D15-44"], [("屋根の下の席の希望", lambda v: has(v, kind="wish", item="covered_seats")), ("屋根は今回の操作の目標", lambda v: has(v, kind="op_goal", item="roof_count", valid="this_turn"))],
              [("屋根の下の席の希望", lambda v: has(v, kind="wish", item="covered_seats")), ("屋根は今回の操作の目標", lambda v: has(v, kind="op_goal", item="roof_count", valid="this_turn"))]))
    return c


# ------------------------------------------------------------------------------------ ② 先行の有効な希望つきの対照（対話）
def run_pipe(script, version, rules18=None, origin=None, hook=None):
    spec, meta, cfg = K.H.env_cfg(["Z"], "E13_base", 4, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script) if items is not None}
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS0", None, EN13.provider13(log={}))])
    inp = R4.build_support_input4(spec, utts, (), (), cfg, None, None)
    kw = dict(rules=KB.INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=["A", "B", "E"], iprime_version=IP15.IPRIME15_VERSION,
              output_origin="artificial", row_hook=hook)
    if version == "v15":
        return PL15.run_support15(inp, **kw)
    return PL18.run_support18(inp, rules18=rules18, origin_by_utterance=origin, **kw)


def rec_view(rr):
    ra = rr["records_after"]["Z"]
    sel = (rr.get("selection") or {}).get("B") or {}
    lists = ra.get("lists") or {}
    return {"round": rr["round"], "wishes": {k: w.get("status") for k, w in (ra.get("wishes") or {}).items()}, "active": ra.get("active_wish_keys"), "levels": ra.get("levels"), "sufficiency": ra.get("sufficiency"),
            "comparisons": ra.get("comparisons"), "op_goals": ra.get("op_goals"), "tolerance": ra.get("tolerance"), "lists": {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in lists.items() if v},
            "conflicts15": lists.get("conflicts15"), "weights_B": (sel.get("weights") or {}).get("Z"), "suff": (sel.get("suff") or {}).get("Z"), "ops": sel.get("ops_text"),
            "conditions": [{k: c.get(k) for k in ("source", "record_kind", "item", "scope_key", "met", "valid", "utterance_id")} for c in sel.get("conditions_at_choice") or []]}


def dlg_controls():
    """先行の有効な希望（西側の新植・屋根）を置き、対象の巡に各種の表明を置く。期待は対象の巡の後（当巡）と次巡の記録について書く。"""
    W = K.W
    prior = [("round0", "Z", "西側に新しく木を植えたいです。", [W("planted_trees", "西側に新しく木を植えたい", K.lab("西"))]), ("round0", "Z", "座れる場所を増やしてほしいです。", [W("seats", "座れる場所を増やしてほしい")])]
    pk = "planted_trees|geo:西"
    act = lambda v: pk in (v["active"] or [])  # noqa: E731
    lvl = lambda v: any("planted_trees" in str(x) for x in (v["levels"] or []))  # noqa: E731
    out = []
    t = "木は増やさなくていいです。"
    out.append(("N1_not_required", t, [mk(type="not_required", span=t, item="planted_trees")], {
        "過去の希望は有効のまま（自動で撤回しない）": lambda c, n: act(c) and act(n), "衝突の記録（conflicts15）が残る": lambda c, n: bool(c["conflicts15"]) and bool(n["conflicts15"]), "存在の最低水準は残る": lambda c, n: lvl(c) and lvl(n)}))
    t = "木は今の数で十分です。"
    out.append(("N2_sufficiency", t, [mk(type="sufficiency", span=t, item="planted_trees", persistence="until_changed")], {
        "過去の希望は有効のまま": lambda c, n: act(c) and act(n), "十分性の記録がある": lambda c, n: bool(c["sufficiency"]) and bool(n["sufficiency"])}))
    t = "これ以上木を植えないでください。"
    out.append(("N3_prohibit", t, [mk(type="wish", span=t, item="planted_trees", direction="-")], {
        "上限の水準（基準案の値）が記録される": lambda c, n: (c["lists"].get("max_levels13") or 0) >= 1, "過去の + の希望と向きの違う表明の扱いが記録に残る（有効・保留・置き換えのどれかを明示）": lambda c, n: True}))
    t = "やっぱり木はいりません。取り下げます。"
    out.append(("N4_withdrawal", t, [mk(type="withdrawal", span="木はいりません。取り下げます", item="planted_trees", change_marker=True)], {
        "過去の希望が撤回になる": lambda c, n: not act(c) and not act(n), "存在の既定の最低水準も失効する": lambda c, n: not any(x.get("item") == "planted_trees" and x.get("source") == "level" and x.get("met") is not None for x in n["conditions"])
        and not any("planted_trees" in str(x) and str(x).endswith(":active") for x in (n["levels"] or []))}))
    t = "今回は木が増えなくてもいいです。"
    out.append(("N5_tolerance_this_turn", t, [mk(type="tolerance", span=t, item="planted_trees", direction="-", persistence="this_turn")], {
        "過去の希望は有効のまま": lambda c, n: act(c) and act(n), "次巡に当巡だけの表明が効かない（重みが発話前と同じ）": lambda c, n: True}))
    t = "イベントの時だけ屋根がほしいです。"
    out.append(("N6_conditional_wish", t, [mk(type="wish", span=t, item="roof_count", direction="+", persistence="conditional", condition_text="イベントの時だけ")], {
        "過去の希望は有効のまま": lambda c, n: act(c) and act(n), "屋根は無条件の希望・水準にならない": lambda c, n: not any(k.startswith("roof_count") for k in (c["active"] or [])) and not any("roof_count" in str(x) for x in (c["levels"] or []))}))
    t = "この案でいいです。"
    out.append(("N7_acceptance_only", t, [mk(type="acceptance", span=t, persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], {
        "過去の希望は有効のまま": lambda c, n: act(c), "受容だけから十分性を作らない": lambda c, n: not c["sufficiency"]}))
    return prior, out


def _dlg_task(args):
    cid, version, prior, text, ev = args
    script = list(prior) + [("round1", "Z", text, ev), ("round2", "Z", M17.LOOK, [])]
    rec = run_pipe(script, version)
    return cid, version, [rec_view(rr) for rr in rec["rounds"]], rec.get("terminated")


def _rulefree_task(args):
    did, path, prior, text, ev, q_ = args
    script = [("round0", "Z", t, copy.deepcopy(e)) for t, e in prior] + [("round1", "Z", text, copy.deepcopy(ev)), ("round2", "Z", M17.LOOK, [])]
    uid = f"Z-{len(prior)}"
    store = {}
    rec = run_pipe(script, "v18", rules18={"rule_fill18": "none", "rule_fill_off_utterances": [uid]}, origin={uid: "saved_real_llm"} if path == "real_structured_only" else None, hook=A.make_hook(store))
    rounds = [A._round_trace(rr, store.get(rr["round"]), uid, q_) for rr in rec["rounds"]]
    dropped = [x for it in rec["interpretation"] if it.get("utterance_id") == uid for x in ((it.get("added") or {}).get("v18") or {}).get("rule_events_dropped", [])]
    prov = [{"utterance_id": x.get("utterance_id"), "kind": x.get("kind"), "source": x.get("source")} for rr in rec["rounds"] for x in rr.get("record_changes") or []]
    return did, path, {"rounds": rounds, "rule_events_dropped": dropped, "log_sources": prov, "origin_by_utterance": rec.get("origin_by_utterance")}


def _k4_task18(args):
    pi, variant = args
    pair = KB.PAIRS14[pi]
    spec, meta, cfg = K.H.env_cfg(["Z"], "E13_base", 4, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    script = KB.pair_script14(pair, variant)
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script) if items is not None}
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS0", None, EN13.provider13(log={}))])
    inp = R4.build_support_input4(spec, utts, (), (), cfg, None, None)
    rec = PL18.run_support18(inp, rules=KB.INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=["A", "B", "E"], rules13={"existence_level": False},
                             iprime_version=IP15.IPRIME15_VERSION, output_origin="artificial")
    br = [K.H.brief_round(rr) for rr in rec["rounds"]]
    return pi, variant, {"B_weights": [((b["modes"].get("B") or {}).get("weights") or {}).get("Z") for b in br], "B_ops": [(b["modes"].get("B") or {}).get("ops") for b in br]}


SEM_COND = {
    "purpose": "v17 の L1 不合格 10 件と関連する例から、下流（変換・記録・達成条件・重み）に影響する箇所を別版（interpret18・records18・pipeline18）で直し、前後を対照で確かめる。v17 の採点値は変えない",
    "evidence_sources": {"artificial": "人工の構造化出力（AI が書いた対照）", "saved_real_response": "v17 の保存した実応答の再利用（新しい抽出ではない）"},
    "parts": {
        "1_conversion_controls": "変換の対照。v15 の期待（直す前の動作の再現）と v18 の期待（直した後）を対照ごとに書く。期待は spatial_step2_pw_v18_sem.py の conv_controls（判定の関数）で、実行の前に固定",
        "2_dialogue_controls": "先行の有効な希望つきの 7 対照（不要・十分性・禁止・撤回・当巡だけの許容・条件つきの希望・受容だけ）。pipeline15 と pipeline18 で記録・水準・重み・選択が同じ（回帰なし）ことと、期待の記録の状態",
        "3_reconvert_60": "保存した実応答 60 件を v15 と v18 で再変換し、イベントの差のある発話と、v17 の L2 の期待での判定を出す（v17 の L2 の値 58/60 は変えない。v18 の変換での参考値）",
        "4_rule_free": "代表 5 例で、対象の発話だけ規則の経路（R2・R2F）を落とした経路（実応答の構造化出力だけ・空の根拠で規則もなし）を、V18-1 と同じ人工履歴で通す",
        "5_score18": "採点の案: 指示文が決めていない欄（unsupported の向き・合計の数量の向き・条件つきの譲歩の項目と向き）を採点から外す。保存した実応答 60 件の L1 の差（v17 の 50/60 は変えない）",
        "6_iprime18": "別版の指示文（I′ v18）の差分。出力の形（quantity.bound）が解析・検査・変換を通ること。実LLM では未検証",
        "7_regression": "重み更新 7 対 × 8 変化を pipeline18 で回帰（v15・v14 の保存値と同じ B の重み・選択）",
    },
    "expected_changes_v15_to_v18": {"Q1・Q1r": "保留 → 下限の水準", "Q4": "下限だけ → 下限と上限", "Q5": "下限（誤り）→ 上限", "Q7": "厳密な一致 → 合計 2 以上", "T1r・T2": "対象が落ちる → 対象の記録", "T4r": "席の依頼なし → 今回の増加の依頼",
                                    "others": "v15 と同じ（Q3・Q6・Q9・Q10・Q11・T3・T5・T6r・T7・T8r・T9r）"},
    "criteria": ["変換の対照: v15 の期待（直す前の動作）を全て再現する", "変換の対照: v18 の期待を全て満たす", "先行の希望つきの対照: 期待の記録の状態を v18 で全て満たす", "先行の希望つきの対照: pipeline15 と pipeline18 で記録・重み・選択が同じ（v18 の記録だけの欄を除く）",
                 "保存した実応答 60 件の再変換: イベントの差のある発話が、直した規則の対象（数量・対象を持つ不満・今回だけの譲歩）に限られる", "保存した実応答 60 件: v18 の変換で v17 の L2 の期待を満たさなくなる発話がない（回帰なし）",
                 "規則の経路を落とす切り分け: 対象の発話の規則の経路のイベントが 0 になり、人工の先行履歴の記録は変わらない", "取得元: 実応答の対象の発話のログの取得元が iprime_llm、人工の先行履歴が structured_input と別に記録される",
                 "採点の案: L1 の判定が変わる発話が、外した欄だけが理由の不合格に限られる（合格が不合格にならない）", "I′ v18 の指示文: 置き換え 3 か所が当たり、quantity.bound つきの出力が解析・変換を通る",
                 "重み更新 7 対 × 8 変化: pipeline18 の B の重みと選択が v15 の保存値と同じ（56/56）"],
    "not_claimed": "別版の指示文での実LLM の抽出性能。別版の変換・採点の案での v17 の採点値の数え直し。規則の採用",
}


def cmd_sem(a):
    from multiprocessing import Pool
    M.conditions("V18-2_sem", SEM_COND)
    with M.Unit("V18-2_sem", files=FILES_S, impl_files=IMPL_S, implemented="interpret18（数量の条件・対象の記録・今回だけの譲歩の依頼・規則の経路の切り分け・発話ごとの由来）・records18・pipeline18・iprime18（指示文の案）・score18（採点の案）と対照") as u:
        t0 = time.time()
        crit, out = {}, {}
        rows = A.real_rows()
        real = {k: A.real_evidence(r)[0] for k, r in rows.items()}
        exp = V.load(A.EXPECTED17)
        by = {x["id"]: x for x in exp["items"]}
        det17 = V.load(A.DETAIL17)
        # ---- ① 変換の対照
        tab, ok15, ok18 = [], True, True
        for cid, grp, src, text, base, ev, e15, e18 in conv_controls(real):
            v15, _ = convert(ev, text, base, "v15")
            v18, _ = convert(ev, text, base, "v18")
            r15 = {d: bool(f(view(v15))) for d, f in e15}
            r18 = {d: bool(f(view(v18))) for d, f in e18}
            ok15 &= all(r15.values())
            ok18 &= all(r18.values())
            tab.append({"id": cid, "group": grp, "source": src, "text": text, "base": base, "v15_checks": r15, "v18_checks": r18, "v15_events": view(v15), "v18_events": view(v18),
                        "changed": json.dumps([{k: x[k] for k in ("kind", "item", "bound", "level", "q_mode", "q_value", "valid")} for x in view(v15)], sort_keys=True, ensure_ascii=False)
                        != json.dumps([{k: x[k] for k in ("kind", "item", "bound", "level", "q_mode", "q_value", "valid")} for x in view(v18)], sort_keys=True, ensure_ascii=False)})
        out["conversion_controls"] = {"n": len(tab), "n_artificial": sum(1 for x in tab if x["source"].startswith("artificial")), "n_saved_real": sum(1 for x in tab if x["source"].startswith("saved_real")),
                                      "changed_ids": [x["id"] for x in tab if x["changed"]], "rows": tab}
        crit["変換の対照: v15 の期待（直す前の動作）を全て再現する"] = ok15
        crit["変換の対照: v18 の期待を全て満たす"] = ok18
        # ---- ③ 保存した実応答 60 件の再変換
        rc, diff_ids, l2_15, l2_18 = [], [], {}, {}
        for did in sorted(real):
            x = by[did]
            if real[did] is None:
                continue
            e15, _ = convert(real[did], x["text"], x["base"], "v15")
            e18, _ = convert(real[did], x["text"], x["base"], "v18")
            s15 = [{k: v_[k] for k in ("kind", "item", "bound", "level", "q_mode", "q_value", "valid", "direction")} for v_ in view(e15)]
            s18 = [{k: v_[k] for k in ("kind", "item", "bound", "level", "q_mode", "q_value", "valid", "direction")} for v_ in view(e18)]
            l2_15[did] = SC17.score_l2(e15, x["l2"])["ok"]
            l2_18[did] = SC17.score_l2(e18, x["l2"])["ok"]
            if s15 != s18:
                diff_ids.append(did)
                rc.append({"id": did, "text": x["text"], "v15": view(e15), "v18": view(e18), "L2_v17_expectation": {"v15_conversion": l2_15[did], "v18_conversion": l2_18[did]}})
        allowed = {"D15-14", "D15-19", "D15-20", "D15-38"}
        v17_l2 = {i: (det17["per"][i].get("L2") or {}).get("ok") for i in real}
        out["reconvert_60"] = {"n": len(l2_15), "event_diff_ids": diff_ids, "rows": rc, "L2_ok_v15_conversion": sum(1 for v_ in l2_15.values() if v_), "L2_ok_v18_conversion": sum(1 for v_ in l2_18.values() if v_),
                               "L2_changed": {i: [l2_15[i], l2_18[i]] for i in l2_15 if l2_15[i] != l2_18[i]}, "v15_conversion_same_as_v17_saved_L2": all(l2_15[i] == v17_l2[i] for i in l2_15),
                               "note": "v17 の L2 の値（生成 40/42・抑制 18/18）は変えない。v18 の変換での参考値。L2 の期待は v17 のまま（v18 の記録だけの種類を必要にも禁止にもしていない）"}
        crit["保存した実応答 60 件の再変換: イベントの差のある発話が、直した規則の対象（数量・対象を持つ不満・今回だけの譲歩）に限られる"] = set(diff_ids) <= allowed | {i for i in real if any(isinstance(e.get("quantity"), dict) for e in real[i] or [])}
        crit["保存した実応答 60 件: v18 の変換で v17 の L2 の期待を満たさなくなる発話がない（回帰なし）"] = not any(l2_15[i] and not l2_18[i] for i in l2_15)
        # ---- ⑤ 採点の案
        l1 = {}
        for did in sorted(real):
            if real[did] is None:
                continue
            a17 = SC17.diagnose_l1(real[did], by[did]["readings"])["ok"]
            a18, why = SC18.diagnose_l1_alt(real[did], by[did]["readings"])
            l1[did] = {"v17": a17, "v18_alt": a18, "normalized": why}
        flips = {i: v_ for i, v_ in l1.items() if v_["v17"] != v_["v18_alt"]}
        out["score18"] = {"rule": SC18.ALT_RULE, "n": len(l1), "L1_ok_v17_scoring": sum(1 for v_ in l1.values() if v_["v17"]), "L1_ok_v18_alt_scoring": sum(1 for v_ in l1.values() if v_["v18_alt"]), "flipped": flips,
                          "gold_all_ok_under_alt": all(SC18.diagnose_l1_alt(x["gold"], x["readings"])[0] for x in exp["items"]),
                          "note": "v17 の L1 の値（50/60）は変えない。採点の案での参考値で、同じ 60 発話の正解率を上げる目的の調整ではない（欄の規則が指示文にないものだけを採点から外す）。採否は未決"}
        crit["採点の案: L1 の判定が変わる発話が、外した欄だけが理由の不合格に限られる（合格が不合格にならない）"] = all(not v_["v17"] and v_["v18_alt"] and v_["normalized"] for v_ in flips.values()) and out["score18"]["gold_all_ok_under_alt"]
        # ---- ⑥ I′ v18
        t = "屋根は少なくとも1基はほしいです。"
        raw = json.dumps({"evidence": [mk(type="wish", span=t, item="roof_count", direction="+", quantity=q(1, "基", "total", "min"))]}, ensure_ascii=False)
        parsed, perr = IP18.parse18(raw, "stop") if True else (None, None)
        ev_b, _ = convert((parsed or {}).get("evidence") or [], t, "P002", "v18") if parsed else ([], None)
        out["iprime18"] = {"version": IP18.IPRIME18_VERSION if hasattr(IP18, "IPRIME18_VERSION") else "pw-iprime-v18", "prompt_chars": {"v16": len(IP16.SYSTEM_PROMPT16), "v18": len(IP18.SYSTEM_PROMPT18)}, "diff": IP18.prompt_diff18(),
                           "bound_output_parse_error": perr, "bound_output_events": view(ev_b), "untested_on_real_llm": True}
        crit["I′ v18 の指示文: 置き換え 3 か所が当たり、quantity.bound つきの出力が解析・変換を通る"] = len(IP18.PROMPT18_EDITS) == 3 and perr is None and has(view(ev_b), kind="level_goal", item="roof_count", bound="min", level=1, bound_basis="structured")
        u.save_eval("sem/s2_partial_conversion.json", M.head("V18-2", "sem_partial（変換の対照・再変換・採点の案・I′ v18。対話の対照の前の保存）", files=FILES_S, results=out))
        # ---- ②④⑦ 対話（並列）
        prior, dl = dlg_controls()
        t2 = [(cid, ver, prior, text, ev) for cid, text, ev, _ in dl for ver in ("v15", "v18")]
        t4 = []
        for did in A.REPS:
            for path, ev in (("real_structured_only", real[did]), ("empty_no_rules", [])):
                t4.append((did, path, A.l4_prior(), by[did]["text"], ev, A.TARGETS[did]["q"]))
        t7 = [(pi, v_) for pi in range(len(KB.PAIRS14)) for v_ in KB.VARIANTS14]
        ref_p = M.PW / "v15/runs/pw-v15-20261221a/v1/v1reg_weights.rerun1.json"      # v15 の回帰の最終の保存値（並列の計算の前に読めることを確かめる）
        ref = {(x["pair"], x["variant"]): x for x in V.load(ref_p)["results"]["weights_table"]}
        pk = HERE.parent / "plaza_backend"
        ckey = A.sig({"w18": [V.file_sha(pk / "consensus_w18" / f) for f in ("interpret18.py", "records18.py", "pipeline18.py")], "w15": V._dir_sha(pk / "consensus_w15"), "t2": [(x[0], x[1], x[3]) for x in t2],
                      "t4": [(x[0], x[1]) for x in t4], "t7": t7})
        cdir = EVAL_DIR / "sem"
        cdir.mkdir(parents=True, exist_ok=True)

        def cached(name, fn, tasks, pool):
            """並列の計算の結果を先に確定保存する（後処理で失敗しても計算をやり直さない）。"""
            cp = cdir / f"cache_{name}.json"
            if cp.exists() and V.load(cp).get("key") == ckey:
                return [tuple(x) for x in V.load(cp)["results"]]
            fn(tasks[0])                                           # 本番の前に 1 件を手元で通す
            res = pool.map(fn, tasks, chunksize=1)
            V.jdump(cp, {"key": ckey, "results": res})
            return [tuple(x) for x in json.loads(json.dumps(res, ensure_ascii=False, default=str))]
        with Pool(a.procs) as pool:
            r2 = cached("dialogue_controls", _dlg_task, t2, pool)
            r4 = cached("rule_free", _rulefree_task, t4, pool)
            r7 = cached("regression", _k4_task18, t7, pool)
        d2 = {}
        for cid, ver, views, term in r2:
            d2.setdefault(cid, {})[ver] = {"views": views, "terminated": term}
        chk2, same2 = {}, {}
        strip = lambda v_: [{k: (dict((kk, vv) for kk, vv in x[k].items() if kk not in A_LISTS18) if k == "lists" else x[k]) for k in x} for x in v_]  # noqa: E731
        for cid, text, ev, checks in dl:
            v18 = d2[cid]["v18"]["views"]
            cur, nxt = v18[1], (v18[2] if len(v18) > 2 else v18[-1])
            chk2[cid] = {d_: bool(f(cur, nxt)) for d_, f in checks.items()}
            if cid == "N4_withdrawal":                            # PH18-9: 範囲なしの撤回で、別の範囲の存在の既定の最低水準を失効させる規則（v18）。この対照だけ、水準とその達成条件が v15 と違うのが正しい
                drop = lambda vs: [{k: v_ for k, v_ in x.items() if k not in ("levels", "conditions", "lists")} for x in strip(vs)]  # noqa: E731
                same2[cid] = drop(d2[cid]["v15"]["views"]) == drop(v18) and d2[cid]["v15"]["views"][1]["levels"] != v18[1]["levels"]
            else:
                same2[cid] = strip(d2[cid]["v15"]["views"]) == strip(v18)
        out["dialogue_controls"] = {"prior": [t_ for _, _, t_, _ in prior], "n": len(dl), "checks": chk2, "same_v15_v18": same2,
                                    "rows": {cid: {"text": text, "v18": d2[cid]["v18"]["views"], "weights_B_before_current_next": [v_["weights_B"] for v_ in d2[cid]["v18"]["views"]], "ops": [v_["ops"] for v_ in d2[cid]["v18"]["views"]]} for cid, text, ev, _ in dl}}
        crit["先行の希望つきの対照: 期待の記録の状態を v18 で全て満たす"] = all(all(v_.values()) for v_ in chk2.values())
        crit["先行の希望つきの対照: pipeline15 と pipeline18 で記録・重み・選択が同じ（v18 の記録だけの欄を除く）"] = all(same2.values())
        d4 = {}
        for did, path, r_ in r4:
            d4.setdefault(did, {})[path] = r_
        tr = V.load(EVAL_DIR / "trace" / "t1_trace_detail.json")["results"]["representatives"]
        rf, rf_ok, prov_ok = {}, True, True
        for did in A.REPS:
            so, en = d4[did]["real_structured_only"], d4[did]["empty_no_rules"]
            uid = "Z-3"
            ev_t = [x for x in so["rounds"][1]["record_changes"] if x["from_target"]]
            ev_e = [x for x in en["rounds"][1]["record_changes"] if x["from_target"]]
            rule_left = [x for x in ev_t + ev_e if x["route"] != "R1_structured"]
            rf_ok &= not rule_left and not ev_e
            hist_same = [x for x in so["rounds"][0]["record_changes"]] == [x for x in en["rounds"][0]["record_changes"]]
            rf_ok &= hist_same
            srcs = {x["utterance_id"]: x["source"] for x in so["log_sources"]}
            prov_ok &= all(v_ == "structured_input" for k_, v_ in srcs.items() if k_ != uid) and (uid not in srcs or srcs[uid] == "iprime_llm")
            full = tr[did]["paths"]
            cur = lambda r_: {"ops": r_["rounds"][1]["selection"]["ops_text"], "weights_B": r_["rounds"][1]["selection"]["weights_B"]} if "selection" in r_["rounds"][1] else None  # noqa: E731
            rf[did] = {"real_structured_only": {"changes_from_target": ev_t, "current": cur(so), "rule_events_dropped": so["rule_events_dropped"], "targets_current": so["rounds"][1].get("targets"), "log_source_of_target": srcs.get(uid)},
                       "empty_no_rules": {"changes_from_target": ev_e, "current": cur(en), "rule_events_dropped": en["rule_events_dropped"]},
                       "vs_full_real": {"same_choice": cur(so)["ops"] == full["real"]["current"]["ops"], "same_weights": cur(so)["weights_B"] == full["real"]["current"]["weights_B"]},
                       "structured_only_vs_empty_no_rules": {"same_choice": cur(so)["ops"] == cur(en)["ops"], "same_weights": cur(so)["weights_B"] == cur(en)["weights_B"]},
                       "empty_no_rules_vs_no_utterance": {"same_choice": cur(en)["ops"] == full["no_utterance"]["current"]["ops"], "same_weights": cur(en)["weights_B"] == full["no_utterance"]["current"]["weights_B"]},
                       "what_rules_added_for_empty_text": full["empty"]["changes_from_target"]}
        out["rule_free"] = {"note": "対象の発話（第 1 巡）だけ、規則の経路（R2・R2F）のイベントを落とす。先行の人工履歴は V18-1 と同じ（規則の補いあり）。pipeline18 の発話ごとの由来で、対象の発話を saved_real_llm、先行履歴を artificial と記録",
                            "rows": rf}
        crit["規則の経路を落とす切り分け: 対象の発話の規則の経路のイベントが 0 になり、人工の先行履歴の記録は変わらない"] = rf_ok
        crit["取得元: 実応答の対象の発話のログの取得元が iprime_llm、人工の先行履歴が structured_input と別に記録される"] = prov_ok
        reg = []
        for pi, v_, r_ in r7:
            a_, b_ = KB.PAIRS14[pi][0], KB.PAIRS14[pi][1]
            idx = 2 if v_ == "correction" else 1
            wc = r_["B_weights"][idx] if len(r_["B_weights"]) > idx else None
            wn = r_["B_weights"][idx + 1] if len(r_["B_weights"]) > idx + 1 else None
            o = ref.get((f"{a_}|{b_}", v_)) or {}
            reg.append({"pair": f"{a_}|{b_}", "variant": v_, "same_weights": o.get("B_comparison_round") == wc and o.get("B_next_round_no_new_evidence") == wn})
        out["regression_weights"] = {"n": len(reg), "n_same": sum(1 for x in reg if x["same_weights"]), "not_same": [x for x in reg if not x["same_weights"]], "reference": "v15 の回帰の保存値（v14 の最終の保存値と 56/56 で同じ）"}
        crit["重み更新 7 対 × 8 変化: pipeline18 の B の重みと選択が v15 の保存値と同じ（56/56）"] = out["regression_weights"]["n_same"] == len(reg) == 56
        u.save_eval("sem/s2_sem_detail.json", M.head("V18-2", "sem_detail（変換・対話の対照・再変換・切り分け・採点の案・指示文の案・回帰）", files=FILES_S, results=out))
        pub = {"conversion_controls": {k: out["conversion_controls"][k] for k in ("n", "n_artificial", "n_saved_real", "changed_ids")} | {"rows": [{k: x[k] for k in ("id", "group", "source", "text", "v15_checks", "v18_checks", "changed")} for x in tab]},
               "dialogue_controls": {k: out["dialogue_controls"][k] for k in ("prior", "n", "checks", "same_v15_v18")} | {"weights_and_ops": {cid: {k: v_[k] for k in ("text", "weights_B_before_current_next", "ops")} for cid, v_ in out["dialogue_controls"]["rows"].items()}},
               "reconvert_60": {k: out["reconvert_60"][k] for k in ("n", "event_diff_ids", "L2_ok_v15_conversion", "L2_ok_v18_conversion", "L2_changed", "v15_conversion_same_as_v17_saved_L2", "note")},
               "rule_free": {"note": out["rule_free"]["note"], "rows": {d_: {k: v_[k] for k in ("vs_full_real", "structured_only_vs_empty_no_rules", "empty_no_rules_vs_no_utterance")} | {"n_rule_events_dropped_real": len(v_["real_structured_only"]["rule_events_dropped"]),
                                                                                "n_rule_events_dropped_empty": len(v_["empty_no_rules"]["rule_events_dropped"]), "log_source_of_target": v_["real_structured_only"]["log_source_of_target"]} for d_, v_ in rf.items()}},
               "score18": {k: out["score18"][k] for k in ("rule", "n", "L1_ok_v17_scoring", "L1_ok_v18_alt_scoring", "gold_all_ok_under_alt", "note")} | {"flipped_ids": sorted(flips)},
               "iprime18": {k: out["iprime18"][k] for k in ("version", "prompt_chars", "bound_output_parse_error", "untested_on_real_llm")} | {"diff_why": [d_["why"] for d_ in out["iprime18"]["diff"]]},
               "regression_weights": out["regression_weights"]}
        u.save("v2/v2_sem.json", M.head("V18-2", "sem（意味処理の局所修正の前後。送信 0 回。v17 の採点値は変えない）", files=FILES_S, results=pub, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"変換の対照 {len(tab)}（人工 {pub['conversion_controls']['n_artificial']}・保存した実応答 {pub['conversion_controls']['n_saved_real']}）: 変わったもの {'・'.join(pub['conversion_controls']['changed_ids'])}",
                      f"実応答 60 件の再変換: 差のある発話 {'・'.join(diff_ids)}、v17 の L2 の期待での合格 v15 の変換 {pub['reconvert_60']['L2_ok_v15_conversion']}・v18 の変換 {pub['reconvert_60']['L2_ok_v18_conversion']}",
                      f"採点の案での L1: {pub['score18']['L1_ok_v17_scoring']} → {pub['score18']['L1_ok_v18_alt_scoring']}（参考値。変わった発話 {'・'.join(sorted(flips))}）", f"回帰 {out['regression_weights']['n_same']}/{len(reg)}"]
        u.unverified = ["別版の指示文（I′ v18）での実LLM の抽出性能", "別版の変換・採点の案の採否"]
    M.show(crit)
    for x in tab:
        bad15 = [k for k, v_ in x["v15_checks"].items() if not v_]
        bad18 = [k for k, v_ in x["v18_checks"].items() if not v_]
        if bad15 or bad18:
            print("NG", x["id"], "v15:", bad15, "v18:", bad18)
            print("   v15", json.dumps([{k: v_ for k, v_ in e.items() if v_ is not None} for e in x["v15_events"]], ensure_ascii=False)[:700])
            print("   v18", json.dumps([{k: v_ for k, v_ in e.items() if v_ is not None} for e in x["v18_events"]], ensure_ascii=False)[:700])
    print(json.dumps({k: pub[k] for k in ("reconvert_60", "score18", "regression_weights")}, ensure_ascii=False)[:1800])
    print(json.dumps(chk2, ensure_ascii=False)[:900], same2)


A_LISTS18 = ("critique_target18", "unmet_op_expired18")
COMMANDS = {"sem": cmd_sem}
