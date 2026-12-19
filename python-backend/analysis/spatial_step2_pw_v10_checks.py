"""pw-dev-v10: 人工対照と照合の診断（新規の研究 API は使わない。送信 0 回）。spatial_step2_pw_v10.py の共通部品を使う。

  unmet      … E2: 意味上同等な未達条件の数え方（人工対照 U1〜U8）
  routes     … E3: 取得経路 ①〜④ ごとの取得・記録（r2B の round0〜6 の 14 発話と、模擬の出力）
  suff       … E4: 十分性の測定量の対応（人工対照 S1〜S5）と、記録の不変条件
  lifecycle  … E5: 希望の追加・変更・撤回の時に残る記録と無効になる記録
  area       … E10: イベントに使える広さの範囲の照合（全域と中央）。r2b の出力を読む
  multiround … E14: 選んだ案を次巡の基準案にする人工の複数巡の例
  weights    … E15: 既存の A・B・E の重み更新と選択の経路（v7 の統制診断の再現）
  u10        … 入力と状態の境界の無料確認
  manifest   … 終了時の照合
診断の条件は protocol/prereg_v10.json。模擬の抽出出力は開発担当が出力仕様に沿って書いたもので、実LLM の抽出ではない。
"""
import argparse
import copy
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v10 as V10  # noqa: E402

sys.argv = _ARGV
V7, V8, V9, R = V10.V7, V10.V8, V10.V9, V10.R
ROOT, OUT10, RUN10, RUN_ID, RUN9 = V10.ROOT, V10.OUT10, V10.RUN10, V10.RUN_ID, V10.RUN9
PERSONS, MODES, DIDS = V10.PERSONS, V10.MODES, V10.DIDS
jdump, load, sha_obj, prereg_sha, file_sha = V10.jdump, V10.load, V10.sha_obj, V10.prereg_sha, V10.file_sha
run10, mock_apply10, ev_view10, geo_of, rows_sha, ops_text = V10.run10, V10.mock_apply10, V10.ev_view10, V10.geo_of, V10.rows_sha, V10.ops_text
SITE, lab, sel_settings = V9.SITE, V9.lab, V9.sel_settings
mk = V8._mk

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w2 import wishset2 as W2  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402
from plaza_backend.consensus_w9 import move9 as MV9  # noqa: E402
from plaza_backend.consensus_w10 import conditions10 as CD10  # noqa: E402
from plaza_backend.consensus_w10 import fulltext10 as FT  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w10.records10 import RecordStore10  # noqa: E402
from plaza_backend.consensus_w10.rules10 import rules10  # noqa: E402

NONE = {"type": "none", "labels": [], "logic": None, "text": None}
BENCH_TEXT = "南西の階段そばのベンチ"


def store10_at(did, k, upto_inclusive=True, cascade=False):
    """保存した確定イベントを、round k まで適用した記録（RecordStore10）。v6 のログは読むだけ。"""
    st = V7.dialogue(did)["state"]
    rounds = {u["utterance_id"]: int(u["round"][5:]) for u in st["utterances"]}
    store = RecordStore10(PERSONS, R.env()["settings"].get("store"), cascade=cascade)
    for row in V8.event_rows(did):
        j = rounds[row["utterance_id"]]
        if j < k or (upto_inclusive and j == k):
            store.apply_event(copy.deepcopy(row))
    return store


def cond_brief(c):
    return {kk: c.get(kk) for kk in ("source", "record_kind", "person", "item", "scope_key", "key", "met", "applies", "skipped", "value", "utterance_id") if c.get(kk) is not None}


# ==================================================================================== E2: 意味上同等な未達条件の数え方
E2_CASES = {
    "U1": ("同じ人物の同じ条件が、継続的な最低水準と今回の操作目標の両方にある", "dedup で 1 件"),
    "U2": ("別人の同じ条件", "統合しない"),
    "U3": ("別の項目（座席と木の近くの席）", "統合しない"),
    "U4": ("別の範囲（全域と南）", "統合しない"),
    "U5": ("単なる包含関係（12 席以上と 10 席以上）", "統合しない"),
    "U6": ("単位の類が違う（台と席。項目も別になる）", "統合しない"),
    "U7": ("参照案の違う相対的な条件（条件の鍵を直接作って確かめる）", "統合しない"),
    "U8": ("無条件の最低水準と、同じ項目・範囲の条件付きの希望（対象を移動する時だけ）", "統合しない。対象を移動しない候補では条件付きの側を数えない"),
}


def _e2_items(case):
    q = lambda n, u="席": {"value": n, "unit": u, "mode": "total"}  # noqa: E731
    g3_level = mk(type="wish", span="12席以上ほしい", item="seats", scope=SITE, direction="+", quantity=q(12), persistence="persistent")
    goal = lambda span, n, item="seats", scope=SITE, u="席": mk(type="op_request", span=span, item=item, scope=scope, direction="+", quantity=q(n, u), persistence="this_turn")  # noqa: E731
    return {"U1": [("G3", "G3-u0", [g3_level]), ("G3", "G3-u1", [goal("全体で12席以上にしてほしい", 12)])],
            "U2": [("G3", "G3-u1", [goal("全体で12席以上にしてほしい", 12)]), ("G4", "G4-u1", [goal("全体で12席以上にしてほしい", 12)])],
            "U3": [("G3", "G3-u1", [goal("全体で12席以上にしてほしい", 12), goal("木の近くの席は12席以上にしてほしい", 12, item="rest_seats")])],
            "U4": [("G3", "G3-u0", [g3_level]), ("G3", "G3-u1", [goal("南側は12席以上にしてほしい", 12, scope=lab("南"))])],
            "U5": [("G3", "G3-u0", [g3_level]), ("G3", "G3-u1", [goal("全体で10席以上にしてほしい", 10)])],
            "U6": [("G3", "G3-u1", [goal("全体で12席以上にしてほしい", 12), goal("ベンチは12台にしてほしい", 12, item="bench_count", u="台")])],
            "U8": [("G3", "G3-u0", [mk(type="wish", span="南側は9席以上ほしい", item="seats", scope=lab("南"), direction="+", quantity=q(9), persistence="persistent")]),
                   ("G3", "G3-u1", [mk(type="wish", span=f"{BENCH_TEXT}を移すなら、南側の席は減らさないでほしい", item="seats", scope=lab("南"), direction="maintain", persistence="conditional",
                                       condition_text=f"{BENCH_TEXT}を移すなら")])]}[case]


def cmd_unmet(a):
    t0 = time.time()
    did, k, base_id = "r2B", 2, "P002"
    cx = V7.context_at(did, k)
    cands = V7.get_set(did, k)
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    by = {c["cand_id"]: c for c in cands}
    out = {"version": "pw-v10-unmet-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "artificial",
           "context": {"dialogue": did, "base": base_id, "n_candidates": len(cands), "base_features": {f: base_cand["features"][f] for f in V7.FEATS},
                       "note": "効用は、保存した確定イベント（round2 まで）から作った人物モデル（方式 B）。その上に、模擬の出力から作った人工の条件だけを足す"},
           "key_definition": "（比較演算子, 人物, 測定量, 項目, 範囲の鍵, 単位の類, 閾値, 参照案, 適用条件）", "cases": {}}
    for case, (label, expect) in E2_CASES.items():
        if case == "U7":
            c1 = {"source": "op_goal", "ev_id": "x1", "utterance_id": "G3-u1", "met": False, "key": ("gt", "G3", "count", "seats", "site", "seat", 9.0, "P002", None)}
            c2 = {"source": "level", "ev_id": "x2", "utterance_id": "G3-u0", "met": False, "key": ("gt", "G3", "count", "seats", "site", "seat", 9.0, "P001", None)}
            c3 = dict(c2, ev_id="x3", key=c1["key"])
            n_diff, n_same = CD10.count_unmet([c1, c2]), CD10.count_unmet([c1, c3])
            out["cases"][case] = {"label": label, "expected": expect, "how": "条件の鍵を直接作った（保存記録の round2 では、参照案の違う相対的な条件を自然に作れないため）",
                                  "different_reference": {"each": n_diff["each"], "dedup": n_diff["dedup"]}, "same_reference_control": {"each": n_same["each"], "dedup": n_same["dedup"]},
                                  "merged": n_diff["dedup"] < n_diff["each"], "as_expected": n_diff["dedup"] == 2 and n_same["dedup"] == 1}
            continue
        rl = {"level": True, "unit": True}
        if case == "U8":
            rl.update(cond_wish="on")
        store = store10_at(did, k)
        applied = []
        for person, uid, items in _e2_items(case):
            r_ = mock_apply10(store, cx, person, uid, base_id, items, rules=rl)
            applied.append({"person": person, "utterance_id": uid, "text": r_["utterance"]["text"], "events": r_["events"], "classes": r_["classes"], "validation": r_["validation"]})
        pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
        og, lv = store.op_goals_active(base_id), store.levels_active()
        extra = None
        if case == "U8":
            extra, _ = MV10.conditions10(cx["scene"], cx["ev"], base_cand, store, base_id, rules10(**rl), {})
        res = {}
        for cm in ("each", "dedup"):
            r = S10.score10(cx["ev"], cands, pms, og, base_cand, sel_settings(), levels=lv, rules=dict(rl, unmet_count=cm), base_id=base_id, extra_conditions=extra)
            res[cm] = r
        r = res["each"]
        nb = r["by_id"][base_cand["cand_id"]]
        d = {"label": label, "expected": expect, "applied": applied, "n_op_goals": len(og), "n_levels": len(lv),
             "no_edit": {"each": nb["unmet_each"], "dedup": nb["unmet_dedup"], "dedup_v9_key": nb["unmet_dedup_v9_key"], "conditions": [cond_brief(c) for c in nb["conditions"]], "duplicates": nb["unmet_duplicates"]},
             "n_candidates_each_ne_dedup": sum(1 for x in r["rows"] if x["unmet_each"] != x["unmet_dedup"]), "same_choice": res["each"]["chosen"] == res["dedup"]["chosen"],
             "chosen": {cm: {"cand_id": res[cm]["chosen"], "ops_text": ops_text(by[res[cm]["chosen"]]), "unmet": res[cm]["rows"][0]["unmet_total"]} for cm in ("each", "dedup")}}
        d["merged"] = d["n_candidates_each_ne_dedup"] > 0
        if case == "U8":
            tid = "bench#3"
            mv = [x for x in r["rows"] if M7.moved_to(by[x["cand_id"]], tid) is not None]
            stay = [x for x in r["rows"] if M7.moved_to(by[x["cand_id"]], tid) is None]
            cs = lambda x: next(c for c in x["conditions"] if c["source"] == "cond10")  # noqa: E731
            probe = next((x for x in mv if cs(x)["met"] is False and any(c["source"] == "level" and c["met"] is False for c in x["conditions"])), None)
            d["conditional"] = {"target_id": tid, "n_candidates_moving_target": len(mv), "n_not_moving": len(stay),
                                "not_moving_all_not_applicable": all(cs(x)["applies"] is False and cs(x)["met"] is None for x in stay),
                                "moving_met": sum(1 for x in mv if cs(x)["met"] is True), "moving_unmet": sum(1 for x in mv if cs(x)["met"] is False),
                                "probe_both_unmet": None if probe is None else {"cand_id": probe["cand_id"], "ops_text": ops_text(by[probe["cand_id"]]), "each": probe["unmet_each"], "dedup": probe["unmet_dedup"],
                                                                                 "conditions": [cond_brief(c) for c in probe["conditions"]]},
                                "cond_vs_unconditional": store.cond_vs_unconditional("G3")}
            d["as_expected"] = (not d["merged"]) and d["conditional"]["not_moving_all_not_applicable"] and (probe is None or probe["unmet_each"] == probe["unmet_dedup"])
        else:
            d["as_expected"] = d["merged"] if case == "U1" else not d["merged"]
        out["cases"][case] = d
    out["all_as_expected"] = all(v["as_expected"] for v in out["cases"].values())
    out["posthoc"] = {"r1A_round2": "E1 の回帰（regress/regress_summary.json の v9_D3_r1A_round2）で、変更なしの候補の未達が記録ごと 2 件・同等は 1 件であることを確かめた", "r2B": "E9 の各条件の未達数の内訳（each・dedup・v9 の鍵）は r2b/ の各ファイルにある"}
    out["wall_sec"] = round(time.time() - t0, 1)
    jdump(RUN10 / "unmet" / "unmet.json", out)
    for c_, v in out["cases"].items():
        print(c_, v["label"], "| 変更なし each/dedup:", v.get("no_edit", {}).get("each"), v.get("no_edit", {}).get("dedup"), "| 統合:", v["merged"], "| 期待どおり:", v["as_expected"])
    print(json.dumps({"all_as_expected": out["all_as_expected"], "U8": {kk: vv for kk, vv in out["cases"]["U8"]["conditional"].items() if kk not in ("probe_both_unmet", "cond_vs_unconditional")}}, ensure_ascii=False))


# ==================================================================================== E3: 取得経路ごとの取得・記録
E3_RULES_2 = {"unit": True, "level": True, "maintain": True, "meaning_rule": True, "suff_map": "matched", "move": "relation", "op_priority": "edits", "cond_wish": "on", "dedup": "named_id"}
E3_RULES_3 = dict(E3_RULES_2, meaning_source="full_text", priority_source="full_text", fulltext_fill=True)
# 公開の原発話に該当の表現がある組（③の読みと目視で開発担当が付けた。分母）
E3_PRESENT = {
    "G4-open": ["L_lawn", "L_seats_site"], "G3-open": ["L_event", "L_seats_site", "L_rest", "MEAN_south"],
    "G4-k01": ["L_seats_site", "SUFF"], "G3-k01": ["L_seats_site", "L_rest", "MEAN_south"],
    "G4-k02": ["SUFF", "MOVE_req", "MOVE_dest"], "G3-k02": ["L_seats_site", "L_rest", "L_event", "COND_move"],
    "G4-k03": ["SUFF", "MOVE_req", "MOVE_dest"], "G3-k03": ["COND_move", "MEAN_south"],
    "G4-k04": ["SUFF", "MOVE_req", "MOVE_dest", "MEAN_south"], "G3-k04": ["COND_move", "MEAN_south"],
    "G4-k05": ["SUFF", "MOVE_req", "MOVE_dest", "PRIORITY"], "G3-k05": ["COND_move", "MEAN_south"],
    "G4-k06": ["SUFF", "MOVE_req", "MOVE_dest", "PRIORITY"], "G3-k06": ["COND_move", "MEAN_south"],
}
E3_ELEMENTS = {"L_seats_site": "全域の席数の最低水準・数量の依頼", "L_rest": "東西の木の近くの席の最低水準", "L_event": "イベントに使える広さの最低水準", "L_lawn": "芝生の広さの最低水準",
               "MEAN_south": "南側の座席の希望の意味（集まって座れる・残す）", "MOVE_req": "移動の依頼と対象", "MOVE_dest": "移動先の関係（芝生の縁）", "COND_move": "移動する場合の条件（移すなら）",
               "PRIORITY": "操作間の優先（増設より移動）", "SUFF": "十分性と測定量"}


def _e3_match(el, e):
    t = e.get("target") or {}
    it, sc = t.get("item"), (t.get("scope") or {}).get("label")
    k = e.get("kind")
    if el == "L_seats_site":
        return it == "seats" and sc is None and (k == "level_goal" or (k == "op_goal" and e.get("goal_type") == "quantity") or (k == "wish" and e.get("quantity_stated")))
    if el == "L_rest":
        return it == "rest_seats" and (k == "level_goal" or (k == "wish" and e.get("quantity_stated")) or (k == "op_goal" and e.get("goal_type") == "quantity"))
    if el == "L_event":
        return it == "event_area" and k in ("level_goal", "wish")
    if el == "L_lawn":
        return it == "lawn_area" and k in ("level_goal", "wish")
    if el == "MEAN_south":
        return it == "seats" and sc == "南" and k in ("wish", "conditional_wish", "op_goal")
    if el in ("MOVE_req", "MOVE_dest"):
        return k == "op_goal" and e.get("goal_type") in ("object_move", "object_specific") and not (e.get("move") or {}).get("conditional") and "なら" not in (e.get("span") or "")
    if el == "COND_move":
        return (k == "op_goal" and (e.get("move") or {}).get("conditional")) or (k == "conditional_wish") or (k in ("op_goal", "unsupported") and "移すなら" in (e.get("span") or ""))
    if el == "PRIORITY":
        return k == "op_priority"
    if el == "SUFF":
        return k == "sufficiency"
    return False


def _e3_brief(el, e):
    t = e.get("target") or {}
    d = {"kind": e["kind"], "item": t.get("item"), "scope": (t.get("scope") or {}).get("label") or ((t.get("scope") or {}).get("kind") if t.get("scope") else ("site" if t.get("item") else None)),
         "route": I10.route_of(e)}
    for kk in ("goal_type", "direction", "usable", "quantity_stated", "level", "priority"):
        if e.get(kk) is not None:
            d[kk] = e[kk]
    if e.get("quantity"):
        d["quantity"] = {x: e["quantity"].get(x) for x in ("value", "unit", "mode")}
    if e.get("meaning"):
        d["meaning"] = {"mode": e["meaning"]["mode"], "markers": e["meaning"]["markers"], "acquired_by": e["meaning"]["acquired_by"], "undetermined_reason": e["meaning"].get("undetermined_reason")}
    if e.get("move"):
        dest = e["move"].get("destination") or {}
        d["move"] = {"object_id": t.get("object_id"), "conditional": e["move"].get("conditional"), "dest": {x: dest.get(x) for x in ("text", "side", "toward", "lawn_edge", "near_tree", "passage_condition") if dest.get(x)}}
    if e.get("applies_when"):
        d["applies_when"] = {x: e["applies_when"].get(x) for x in ("type", "object_id", "reason") if e["applies_when"].get(x)}
        d["cond_measure"] = e.get("cond_measure")
    if e.get("suff_measure"):
        d["suff_measure"] = e["suff_measure"]["measure"]
    if e.get("add_scope"):
        d["add_scope"] = e["add_scope"].get("label")
    if e.get("fulltext"):
        d["fulltext"] = {x: e["fulltext"].get(x) for x in ("type", "in_conditional_sentence", "cond_scope", "scope_stated") if e["fulltext"].get(x) is not None}
    return d


def _e3_meaning_mocks(cx):
    """希望の意味の取得経路（模擬の出力）。根拠部分の切り方で落ちる語を、③（節の境界まで広げる）が拾えるかを見る。"""
    south = lab("南")
    cases = {"M01": ("座席を増やしたいです", "座席を増やしたいです"), "M03": ("座れる場所がほしいです", "座れる場所がほしいです"), "M04": ("人が集まって座れる場所がほしいです", "人が集まって座れる場所がほしいです"),
             "M04-short": ("南側に人が集まって座れる場所がほしいです", "座れる場所がほしいです"),
             "M04-other-clause": ("南側はみんなで集まれるように、座れる場所がほしいです", "座れる場所がほしいです")}
    out = {}
    for cid, (text, span) in cases.items():
        row = {"text": text, "span": span}
        for name, rl in (("①", {}), ("②", {"meaning_rule": True}), ("③", {"meaning_rule": True, "meaning_source": "full_text"})):
            store = RecordStore10(PERSONS, R.env()["settings"].get("store"))
            r_ = mock_apply10(store, cx, "G3", f"G3-{cid}", "P000", [mk(type="wish", span=span, item="seats", scope=south, direction="+", persistence="persistent")], rules=rl, text=text)
            e = r_["events"][0]
            row[name] = {"record": f"{e['kind']}:{e.get('item')}@{e.get('scope')}:{e.get('direction')}", "meaning": (e.get("meaning") or {}).get("mode"), "acquired_by": (e.get("meaning") or {}).get("acquired_by"),
                         "markers": (e.get("meaning") or {}).get("markers")}
        out[cid] = row
    return out


def cmd_routes(a):
    t0 = time.time()
    did = "r2B"
    dl = V7.dialogue(did)
    old = EventLog5.from_json(dl["state"]["event_log"])
    spec = R.env()["spec"]
    rows = []
    for u in [x for x in dl["state"]["utterances"] if int(x["round"][5:]) <= 6]:
        uid, p, base = u["utterance_id"], u["person"], u["base_proposal_id"]
        cx = V7.context_at(did, int(base[1:]))
        uu = {"utterance_id": uid, "person": p, "text": u["text"], "base_proposal_id": base}
        out_raw = V7.raw_output(did, uid)
        st_json = cx["props"][base]["state"]
        ft = FT.read_utterance(u["text"], p, uid, base, cx["X"], spec, st_json)
        prio_full = I10.read_op_priority10(u["text"])
        row = {"utterance_id": uid, "person": p, "round": u["round"], "base": base, "iprime_status": old.status_of(uid)["status"], "text": u["text"],
               "elements_present": E3_PRESENT.get(uid, []),
               "full_text_reading": {"events": [_e3_brief(None, e) | {"span": e.get("span")} for e in ft["events"]], "conditional": [{kk: c.get(kk) for kk in ("object_text", "narrow_clause")} | {"object_id": c["resolution"].get("object_id")} for c in ft["conditional"]],
                                     "skipped": ft["skipped"], "op_priority": prio_full}}
        if out_raw is None:
            row["structured_items"] = None
            ev1, ev2, ev3 = [], [], [dict(e) for e in ft["events"]] + [{"kind": "op_priority", "priority": x["kind"], "add_scope": x["add_scope"], "acquired_by": I10.R2F, "target": {}} for x in prio_full]
        else:
            row["structured_items"] = [{kk: v for kk, v in it.items() if v not in (None, [], "", False) and kk not in ("understanding", "evidence_id")} for it in out_raw.get("evidence", [])]
            ev1 = I10.interpret10(out_raw, uu, cx["X"], cx["vocab"], cx["order"], rules={}, scene_spec=spec)["events"]
            ev2 = I10.interpret10(out_raw, uu, cx["X"], cx["vocab"], cx["order"], rules=E3_RULES_2, scene_spec=spec)["events"]
            ev3 = I10.interpret10(out_raw, uu, cx["X"], cx["vocab"], cx["order"], rules=E3_RULES_3, scene_spec=spec)["events"]
        row["by_element"] = {}
        for el in row["elements_present"]:
            r1, r2, r3 = [_e3_brief(el, e) for e in ev1 if _e3_match(el, e)], [_e3_brief(el, e) for e in ev2 if _e3_match(el, e)], [_e3_brief(el, e) for e in ev3 if _e3_match(el, e)]
            row["by_element"][el] = {"①": r1, "②": r2, "③": r3, "acquired": {"①": bool(r1), "②": bool(r2), "③": bool(r3)}}
        row["n_events"] = {"①": len(ev1), "②": len(ev2), "③": len(ev3)}
        rows.append(row)
    tally = {el: {"present": 0, "①": 0, "②": 0, "③": 0} for el in E3_ELEMENTS}
    for r in rows:
        for el, v in r["by_element"].items():
            tally[el]["present"] += 1
            for rt in ("①", "②", "③"):
                tally[el][rt] += int(v["acquired"][rt])
    # 記録への到達: INT-C と INT-C-ft で再構築した時の、round ごとの記録の写し（E9 の出力から読む。なければ、ここでは空にする）
    rec_reach = {}
    for name in ("INT-C", "INT-C-ft"):
        p_ = RUN10 / "r2b" / "rebuild" / f"r2b_{name}.json"
        if p_.exists():
            d = load(p_)
            rec_reach[name] = {rn: v["records"] for rn, v in d["rounds"].items()}
            rec_reach[name + ":fulltext"] = d.get("fulltext")
    cx0 = V7.context_at(did, 0)
    out = {"version": "pw-v10-routes-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "posthoc（発話の読み直し）と artificial（模擬の出力）", "dialogue": did,
           "routes": {"①": "保存した I′ の構造化結果を、v6 の変換（規則は全て切）で読んだ時のイベント", "②": "同じ構造化結果に、根拠部分への追加解釈を足した時のイベント（規則: " + json.dumps(E3_RULES_2, ensure_ascii=False) + "）",
                      "③": "②に、公開の原発話全文への追加解釈を足した時のイベント（意味と操作優先は原発話から読む。技術失敗の発話は fulltext10.read_utterance）", "④": "人工（E9 の TF・EXIST。別に記録）"},
           "elements": E3_ELEMENTS, "elements_present_note": "分母は、公開の原発話に該当の表現がある組。③の読みと目視で開発担当が付けた（E3_PRESENT）。観察の報告（「1,000 m²以上あり」など）は希望に数えていない",
           "denominator": {"n_utterances": len(rows), "n_utterance_element_pairs": sum(len(r["elements_present"]) for r in rows)}, "tally": tally, "utterances": rows,
           "records_reached_in_E9": rec_reach or "r2b の出力がまだない（r2b の後に routes を実行し直す）",
           "meaning_mocks": _e3_meaning_mocks(cx0),
           "selection_effect": "E9 の条件の対で見る（FT 対 V6、TF 対 V6、MEAN 対 V6、INT-C-ft 対 INT-C。r2b/r2b_summary.json の pairs と table）",
           "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN10 / "routes" / "routes.json", out)
    for el, v in tally.items():
        print(f"{el:13s} {E3_ELEMENTS[el]}: 該当 {v['present']} ① {v['①']} ② {v['②']} ③ {v['③']}")
    print(json.dumps({k_: {r_: (v[r_]["meaning"], v[r_]["acquired_by"]) for r_ in ("①", "②", "③")} for k_, v in out["meaning_mocks"].items()}, ensure_ascii=False))
    g = next(r for r in rows if r["utterance_id"] == "G3-k02")
    print("G3-k02 ③:", json.dumps(g["full_text_reading"]["events"], ensure_ascii=False)[:1500])
    for uid in ("G4-k05", "G4-k06"):
        g = next(r for r in rows if r["utterance_id"] == uid)
        print(uid, "PRIORITY:", json.dumps(g["by_element"].get("PRIORITY"), ensure_ascii=False)[:700])


# ==================================================================================== E4: 十分性の測定量の対応
E4_RULES = {"level": True, "maintain": True, "meaning_rule": True}
E4_CASES = {
    "S0": ("発話なし（対照）", None),
    "S1": ("全域の席数の十分性", mk(type="sufficiency", span="座席は全体で15席あるので十分です", item="seats", scope=NONE, quantity={"value": 15, "unit": "席", "mode": "total"}, persistence="until_changed")),
    "S2": ("南側の席数の十分性", mk(type="sufficiency", span="南側の席は15席あるので十分です", item="seats", scope=lab("南"), quantity={"value": 15, "unit": "席", "mode": "total"}, persistence="until_changed")),
    "S3": ("南側のまとまりの十分性", mk(type="sufficiency", span="南側の集まって座れる場所はもう十分です", item="seats", scope=lab("南"), persistence="until_changed")),
    "S4": ("測定量の語のない十分性", mk(type="sufficiency", span="南側はもう十分です", item="seats", scope=lab("南"), persistence="until_changed")),
    "S5": ("席数の語とまとまりの語が併存する十分性", mk(type="sufficiency", span="南側の集まって座れる席はもう十分です", item="seats", scope=lab("南"), persistence="until_changed")),
}


def cmd_suff(a):
    t0 = time.time()
    did, q, k = "r2B", "G3", 3
    rec = run10(did, E4_RULES, upto=2, event_source="reinterpret", select=False, with_cands=False)
    rows0 = EventLog5.from_json(rec["event_log"]).rows

    def fresh():
        st = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        for row in rows0:
            st.apply_event(copy.deepcopy(row))
        return st
    cx = V7.context_at(did, k)
    cands = V7.get_set(did, k)
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    by = {c["cand_id"]: c for c in cands}
    sk_south = W2.scope_key(V9.south_scope(did))
    grid = [(sm, me) for sm in ("legacy", "matched") for me in (False, True)]
    cases = {}
    for cid, (label, item) in E4_CASES.items():
        st = fresh()
        applied = None
        if item is not None:
            r_ = mock_apply10(st, cx, q, f"{q}-{cid}", "P003", [item], rules=dict(E4_RULES, suff_map="matched"))
            applied = {"text": r_["utterance"]["text"], "events": r_["events"], "classes": r_["classes"], "validation": r_["validation"]}
        pm = st.person_model(q, "B", "P003")
        d = {"label": label, "applied": applied, "sufficiency": {f"{kk[0]}|{kk[1]}": v for kk, v in pm["suff"].items()}, "suff_measure": {f"{kk[0]}|{kk[1]}": v["measure"] for kk, v in pm["suff_measure"].items()},
             "meaning": {f"{kk[0]}|{kk[1]}": v["mode"] for kk, v in pm["meaning"].items()}, "weights": pm["weights"], "grid": {}}
        for sm, me in grid:
            rl = dict(E4_RULES, suff_map=sm, meaning_eval=me)
            pms = {p: st.person_model(p, "B", "P003") for p in PERSONS}
            ctx = P10.suff_context(cx["ev"], cx["props"], pms, PERSONS) if sm == "matched" else {}
            r = S10.score10(cx["ev"], cands, pms, st.op_goals_active("P003"), base_cand, sel_settings(), levels=st.levels_active(), rules=rl, base_id="P003", suff_ctx=ctx)
            top = r["rows"][0]
            used = sorted({json.dumps(x, ensure_ascii=False, sort_keys=True) for row in r["rows"] for x in (row["per_person"][q].get("suff_used") or [])})
            unapplied = sorted({f"{k_}|{d_['scope_key']}:{d_['suff_unapplied']}" for row in r["rows"][:1] for k_, ds in row["per_person"][q]["detail"].items() for d_ in ds if d_.get("suff_unapplied")})
            d["grid"][f"{sm}/{'gathering' if me else 'linear'}"] = {"chosen": r["chosen"], "ops_text": ops_text(by[r["chosen"]]), "seats": by[r["chosen"]]["features"]["seats"], "U": {p: top["per_person"][p]["U"] for p in PERSONS},
                                                                 "G3_detail_chosen": P10._person_rows(top, [q])[q]["detail"], "suff_applied_to": [json.loads(x) for x in used], "suff_unapplied": unapplied,
                                                                 "gathering_base": {f"{kk[0]}:{kk[1]}|{kk[2]}": v for kk, v in ctx.items()} or None, "rows_sha256": sha_obj([{kk: x[kk] for kk in ("cand_id", "rank", "unmet_total", "total")} for x in r["rows"]])}
        cases[cid] = d
    for cid, d in cases.items():
        d["scoring_changed_vs_S0"] = {g: d["grid"][g]["rows_sha256"] != cases["S0"]["grid"][g]["rows_sha256"] for g in d["grid"]}
        d["selection_changed_vs_S0"] = {g: d["grid"][g]["chosen"] != cases["S0"]["grid"][g]["chosen"] for g in d["grid"]}
    exp = {"S1": {"measure": "count", "key": "seats|site"}, "S2": {"measure": "count", "key": f"seats|{sk_south}"}, "S3": {"measure": "gathering", "key": f"seats|{sk_south}"},
           "S4": {"measure": "undetermined", "key": f"seats|{sk_south}"}, "S5": {"measure": "undetermined", "key": f"seats|{sk_south}"}}
    crit = {"測定量の読み（S1・S2＝席数、S3＝まとまり、S4・S5＝未確定）": all(cases[c]["suff_measure"].get(v["key"]) == v["measure"] for c, v in exp.items()),
            "matched: 席数の十分性は、まとまりの評価に反映されない（S2 のまとまりの評価は S0 と同じ採点）": not cases["S2"]["scoring_changed_vs_S0"]["matched/gathering"],
            "matched: 席数の十分性は、同じ範囲の線形の評価に反映される（S2 の線形の評価は S0 と違う採点）": cases["S2"]["scoring_changed_vs_S0"]["matched/linear"],
            "matched: まとまりの十分性は、まとまりの評価にだけ反映される（S3）": cases["S3"]["scoring_changed_vs_S0"]["matched/gathering"] and not cases["S3"]["scoring_changed_vs_S0"]["matched/linear"],
            "matched: 測定量が未確定の十分性は、どの評価にも反映されない（S4・S5）": not any(cases[c]["scoring_changed_vs_S0"][g] for c in ("S4", "S5") for g in ("matched/linear", "matched/gathering")),
            "legacy（v9 まで）: 十分性はまとまりの評価に効かず、線形の評価には測定量を問わず効く（S3・S4）": all(not cases[c]["scoring_changed_vs_S0"]["legacy/gathering"] and cases[c]["scoring_changed_vs_S0"]["legacy/linear"] for c in ("S3", "S4")),
            "S1（全域の席数）は、G3 に全域の座席の評価項目がある時だけ採点に反映される": "参考（下の S1 の suff_applied_to を見る）"}
    # ---- 記録の不変条件（受容だけ・最低条件だけ・反復や不満だけ）
    inv = {}
    st = fresh()
    b0 = {m: st.person_model(q, m, "P003")["weights"] for m in MODES}
    s0 = dict(st.person_model(q, "B", "P003")["suff"])
    r_ = mock_apply10(st, cx, q, f"{q}-N1", "P003", [mk(type="acceptance", span="今回はこの案でよいです", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], rules=dict(E4_RULES, suff_map="matched"))
    inv["N1_受容だけから十分性を作らない"] = {"classes": r_["classes"], "sufficiency_unchanged": dict(st.person_model(q, "B", "P003")["suff"]) == s0, "weights_unchanged": all(st.person_model(q, m, "P003")["weights"] == b0[m] for m in MODES)}
    st = fresh()
    r_ = mock_apply10(st, cx, q, f"{q}-N2", "P003", [mk(type="wish", span="南側は6席以上ほしいです", item="seats", scope=lab("南"), direction="+", quantity={"value": 6, "unit": "席", "mode": "total"}, persistence="persistent")],
                      rules=dict(E4_RULES, suff_map="matched"))
    pm = st.person_model(q, "B", "P003")
    inv["N2_最低条件だけから十分性を作らない"] = {"classes": r_["classes"], "levels": [f"{e['target']['item']}|{W2.scope_key(e['target'].get('scope'))}:{e['level']['bound']}>={e['level']['value']}" for e in st.levels_active() if e["person"] == q],
                                              "sufficiency_unchanged": dict(pm["suff"]) == s0, "note": "最低条件を超える分の便益は、既定（beyond_min=linear）では尺度の上限まで線形のまま。頭打ち（cap）は診断条件で、どちらも確定ではない"}
    st = fresh()
    items = [mk(type="wish", span="南側にも人が集まって座れる場所をつくりたいです", item="seats", scope=lab("南"), direction="+", persistence="persistent"),
             mk(type="revise_request", span="このままでは賛成できません", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]
    cl = []
    for j in (1, 2, 3):
        r_ = mock_apply10(st, cx, q, f"{q}-N3-{j}", "P003", items, rules=dict(E4_RULES, suff_map="matched"))
        cl.append(r_["classes"])
    inv["N3_不満・再要求・反復だけでは重みを上げない"] = {"classes": cl, "weights_unchanged": all(st.person_model(q, m, "P003")["weights"] == b0[m] for m in MODES), "weights": {m: st.person_model(q, m, "P003")["weights"] for m in MODES}}
    out = {"version": "pw-v10-suff-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "artificial",
           "context": {"dialogue": did, "speaker": q, "base": "P003", "rules": E4_RULES, "n_candidates": len(cands),
                       "start_state": "r2B の round2 までの保存した I′ の応答を、規則（最低水準・維持・希望の意味）つきで読み直した記録。round3 の実際の発話は使わず、人工の発話 1 つ（模擬の抽出出力）に置き換えた（v9 の D6 と同じ始め方）"},
           "grid": "suff_map（legacy／matched）× G3 の南側の座席の評価（linear＝meaning_eval 切／gathering＝入）", "cases": cases, "criteria": crit,
           "all_criteria_met": all(v for v in crit.values() if isinstance(v, bool)), "invariants": inv,
           "all_invariants_hold": inv["N1_受容だけから十分性を作らない"]["sufficiency_unchanged"] and inv["N2_最低条件だけから十分性を作らない"]["sufficiency_unchanged"] and inv["N3_不満・再要求・反復だけでは重みを上げない"]["weights_unchanged"],
           "wall_sec": round(time.time() - t0, 1), "note": "模擬の抽出出力は開発担当が出力仕様に沿って書いたもので、実LLM の抽出ではない。まとまりの十分性の基準量は、述べた時の基準案（P003）での南側の最大のまとまりの席数"}
    jdump(RUN10 / "suff" / "suff.json", out)
    for cid, d in cases.items():
        print(cid, d["label"], "| 測定量", d["suff_measure"], "| 採点が S0 と違う:", d["scoring_changed_vs_S0"], "| 選択が違う:", d["selection_changed_vs_S0"])
    print(json.dumps(crit, ensure_ascii=False))
    print(json.dumps({k_: {kk: vv for kk, vv in v.items() if kk != "classes"} for k_, v in inv.items()}, ensure_ascii=False)[:900])


# ==================================================================================== E5: 希望の追加・変更・撤回の時に残る記録
E5_STEPS = [
    ("1 希望の追加（まとまり）", "G3", [mk(type="wish", span="南側に人が集まって座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent")]),
    ("2 最低水準", "G3", [mk(type="wish", span="南側は6席以上ほしいです", item="seats", scope=lab("南"), direction="+", quantity={"value": 6, "unit": "席", "mode": "total"}, persistence="persistent")]),
    ("3 十分性（席数）", "G3", [mk(type="sufficiency", span="南側の席は今の数で十分です", item="seats", scope=lab("南"), persistence="until_changed")]),
    ("4 条件付きの希望", "G3", [mk(type="wish", span=f"{BENCH_TEXT}を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{BENCH_TEXT}を移すなら")]),
    ("5 別人の同じ項目・範囲の希望", "G4", [mk(type="wish", span="南側にも座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent")]),
    ("6 別の範囲の希望と最低水準", "G3", [mk(type="wish", span="北側は3席以上ほしいです", item="seats", scope=lab("北"), direction="+", quantity={"value": 3, "unit": "席", "mode": "total"}, persistence="persistent")]),
    ("7 今回の操作目標", "G3", [mk(type="op_request", span="南側にベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")]),
    ("8 意味の再言及（まとまり）", "G3", [mk(type="wish", span="南側はみんなで集まって座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent")]),
    ("9 撤回", "G3", [mk(type="withdrawal", span="南側の座れる場所の希望は取り下げます", item="seats", scope=lab("南"), persistence="persistent")]),
]
E5_RULES = {"level": True, "maintain": True, "meaning_rule": True, "suff_map": "matched", "cond_wish": "on"}


def _e5_view(store, q, base):
    ps = store.p[q]
    return {"wishes": {f"{k[0]}|{k[1]}": w["status"] for k, w in sorted(ps.wishes.items())}, "meanings": [f"{m['item']}|{m['scope_key']}:{m['mode']}:{m['status']}" for m in ps.lists["meanings"]],
            "levels": [f"{e['target']['item']}|{W2.scope_key(e['target'].get('scope'))}:{e['level']['bound']}>={e['level']['value']}:{e.get('status')}" for e in ps.lists["levels"]],
            "sufficiency": [f"{e['target']['item']}|{W2.scope_key(e['target'].get('scope'))}={e.get('base_value')}:{e.get('status', 'active')}" for e in ps.lists["sufficiency"]],
            "suff_measures": [f"{x['item']}|{x['scope_key']}:{x['measure']}:{x['status']}" for x in ps.lists["suff_measures"]],
            "cond_conditions": [f"{x['item']}|{x['scope_key']}:{x['direction']}:{x['measure']}:{x['applies_when'].get('type')}:{x['status']}" for x in ps.lists["cond_conditions"]],
            "op_goals_active": [f"{g['target']['item']}|{W2.scope_key(g['target'].get('scope'))}:{g.get('direction')}" for g in store.op_goals_active(base) if g["person"] == q],
            "weights": {m: store.person_model(q, m, base)["weights"] for m in MODES}, "suff_in_model": {f"{kk[0]}|{kk[1]}": v for kk, v in store.person_model(q, "B", base)["suff"].items()},
            "meaning_in_model": {f"{kk[0]}|{kk[1]}": v["mode"] for kk, v in store.person_model(q, "B", base)["meaning"].items()}}


def cmd_lifecycle(a):
    t0 = time.time()
    did, k, base = "r2B", 2, "P002"
    cx = V7.context_at(did, k)
    out = {"version": "pw-v10-lifecycle-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "artificial", "rules": E5_RULES,
           "context": "空の記録から始め、r2B の公開の環境・基準案 P002 の上で、人工の発話（模擬の抽出出力）を順に適用する。撤回時の連動（withdraw_cascade）の切と入を比べる", "runs": {}}
    for cascade in (False, True):
        store = RecordStore10(PERSONS, R.env()["settings"].get("store"), cascade=cascade)
        steps = []
        for i, (label, person, items) in enumerate(E5_STEPS):
            r_ = mock_apply10(store, cx, person, f"{person}-L{i + 1}", base, items, rules=dict(E5_RULES, withdraw_cascade=cascade))
            steps.append({"step": label, "person": person, "text": r_["utterance"]["text"], "classes": r_["classes"], "events": r_["events"], "G3": _e5_view(store, "G3", base), "G4": _e5_view(store, "G4", base)})
        nxt = {"G3_op_goals_active_at_next_base": _e5_view(store, "G3", "P003")["op_goals_active"]}
        out["runs"]["cascade_on" if cascade else "cascade_off"] = {"steps": steps, "after_next_proposal": nxt, "export_G3": store.export_records("G3")}
    off, on = out["runs"]["cascade_off"]["steps"], out["runs"]["cascade_on"]["steps"]
    last_off, last_on, before = off[-1]["G3"], on[-1]["G3"], off[-2]["G3"]
    act = lambda xs: [x for x in xs if x.endswith(":active")]  # noqa: E731
    sk = "seats|geo:南"
    out["summary"] = {
        "意味の変化": {"after_step1": off[0]["G3"]["meanings"], "after_step2（数量と最低の語を伴う希望）": off[1]["G3"]["meanings"], "after_step8（まとまりの再言及）": off[7]["G3"]["meanings"],
                    "note": "同じ項目・範囲の希望の意味は 1 つだけが有効で、後の発話の読みが前の読みを置き換える（前の記録は superseded として残る）"},
        "撤回の前（step8 の後）の有効な記録": {"wish": before["wishes"].get(sk), "meanings": act(before["meanings"]), "levels": act(before["levels"]), "sufficiency": act(before["sufficiency"]), "cond_conditions": act(before["cond_conditions"])},
        "撤回の後・連動なし（v9 と同じ）": {"wish": last_off["wishes"].get(sk), "meanings": act(last_off["meanings"]), "levels": act(last_off["levels"]), "sufficiency": act(last_off["sufficiency"]), "cond_conditions": act(last_off["cond_conditions"]),
                                    "weights_B": last_off["weights"]["B"], "suff_in_model": last_off["suff_in_model"]},
        "撤回の後・連動あり": {"wish": last_on["wishes"].get(sk), "meanings": act(last_on["meanings"]), "levels": act(last_on["levels"]), "sufficiency": act(last_on["sufficiency"]), "cond_conditions": act(last_on["cond_conditions"]),
                          "weights_B": last_on["weights"]["B"], "suff_in_model": last_on["suff_in_model"]},
        "別の範囲（北）の記録は、どちらでも残る": {"off": [x for x in act(last_off["levels"]) if "geo:北" in x], "on": [x for x in act(last_on["levels"]) if "geo:北" in x], "wish_off": last_off["wishes"].get("seats|geo:北"), "wish_on": last_on["wishes"].get("seats|geo:北")},
        "別人（G4）の記録は、撤回の前後で変わらない": {"off": off[-1]["G4"] == off[-2]["G4"], "on": on[-1]["G4"] == on[-2]["G4"]},
        "今回の操作目標は次の基準案で失効する": out["runs"]["cascade_off"]["after_next_proposal"]["G3_op_goals_active_at_next_base"] == [] and bool(off[6]["G3"]["op_goals_active"]),
        "記録は消さない（状態と履歴に残る）": len(last_on["levels"]) == len(before["levels"]) and len(last_on["sufficiency"]) == len(before["sufficiency"])}
    out["wall_sec"] = round(time.time() - t0, 1)
    jdump(RUN10 / "lifecycle" / "lifecycle.json", out)
    print(json.dumps(out["summary"], ensure_ascii=False, indent=1)[:3500])


# ==================================================================================== E10: イベントに使える広さの範囲の照合（全域と中央）
INT_C = {"unit": True, "level": True, "maintain": True, "meaning_rule": True, "meaning_eval": True, "unmet_count": "dedup", "suff_map": "matched", "dedup": "named_id", "move": "relation", "op_priority": "edits", "cond_wish": "on"}
Q_RULES = {"unit": True, "level": True, "maintain": True}


def _stated_areas(text):
    import re
    return [float(x.replace(",", "")) for x in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*m²", text)]


def cmd_area(a):
    t0 = time.time()
    did = "r2B"
    dl = V7.dialogue(did)
    utt = {u["utterance_id"]: u for u in dl["state"]["utterances"]}
    raw_open = V7.raw_output(did, "G3-open")
    it_open = next(x for x in raw_open["evidence"] if x.get("item") == "event_area" and x.get("type") == "wish")
    old_rows = [r for r in V8.event_rows(did) if r["utterance_id"] == "G3-open" and (r["event"].get("target") or {}).get("item") == "event_area"]
    cx0 = V7.context_at(did, 0)
    center = cx0["ev"].rv.scopes["中央"]
    rect = center["rect"]
    g = cx0["scene"].grid
    cap_geo = (rect[2] - rect[0]) * (rect[3] - rect[1])
    # ---- 記録（単位・最低水準・維持を入れて初発から読み直した時の、G3 のイベント面積の記録）と、採点した範囲
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        if mode != "B":
            return None
        cx = V7.context_at(did, int(ctx["base_id"][1:]))
        by = {c["cand_id"]: c for c in cands}
        csc = V10.scope_of(cx, "中央", "event_area")
        site_v = {c["cand_id"]: c["features"]["event_area"] for c in cands}
        cen_v = {c["cand_id"]: ev.value(c, "event_area", csc) for c in cands}
        lv_event = [lv for lv in ctx["levels"] if lv["target"]["item"] == "event_area"]
        r_wo = S10.score10(ev, cands, ctx["pms"], ctx["op_goals"], base_cand, sel_settings(), levels=[lv for lv in ctx["levels"] if lv["target"]["item"] != "event_area"], rules=Q_RULES, base_id=ctx["base_id"])
        order_w, order_wo = [x["cand_id"] for x in r["rows"]], [x["cand_id"] for x in r_wo["rows"]]
        diff = {x["cand_id"]: x["unmet_total"] for x in r["rows"]}
        const = sorted({diff[x["cand_id"]] - x["unmet_total"] for x in r_wo["rows"]})
        g3 = r["rows"][0]["per_person"]["G3"]
        keep[ctx["round"]] = {"base": ctx["base_id"], "n_candidates": len(cands),
                              "site": {"base": site_v[base_cand["cand_id"]], "max_in_set": max(site_v.values()), "min_in_set": min(site_v.values()), "n_ge_1000": sum(1 for v in site_v.values() if v >= 1000)},
                              "center": {"base": cen_v[base_cand["cand_id"]], "max_in_set": max(cen_v.values()), "min_in_set": min(cen_v.values()), "n_ge_1000": sum(1 for v in cen_v.values() if v >= 1000)},
                              "G3_event_levels": [{"scope": (lv["target"].get("scope") or {}).get("label") or "site", "bound": lv["level"]["bound"], "value": lv["level"]["value"], "utterance_id": lv.get("utterance_id"), "source": lv["level"].get("source")} for lv in lv_event if lv["person"] == "G3"],
                              "levels_unmet_by_all_candidates": r.get("levels_unmet_by_all_candidates"), "event_level_unmet_by_all": all(any(c_["item"] == "event_area" and c_["source"] == "level" and c_["met"] is False for c_ in x["conditions"]) for x in r["rows"]) if lv_event else None,
                              "ranking_same_without_event_level": order_w == order_wo, "unmet_difference_values": const,
                              "G3_scored_items_at_choice": {k_: [{kk: d_.get(kk) for kk in ("scope_key", "value", "s")} for d_ in ds] for k_, ds in g3["detail"].items()}, "G3_weights": ctx["pms"]["G3"]["weights"],
                              "chosen_Q": {"cand_id": r["chosen"], "site": site_v[r["chosen"]], "center": cen_v[r["chosen"]]}}
        return None
    rec = run10(did, Q_RULES, upto=6, event_source="reinterpret", select_rounds={2, 3, 4, 5}, row_hook=hook)
    interp_open = next(x for x in rec["interpretation"] if x["utterance_id"] == "G3-open")
    # ---- 実際に提示した案（P002〜P006）の全域と中央の値、本人役が述べた値
    props = {p["proposal_id"]: p for p in dl["state"]["proposals"]}
    presented = {}
    for k in range(1, 7):
        pid = f"P{k:03d}"
        cx = V7.context_at(did, k)
        c = cx["props"][pid]
        presented[pid] = {"site": c["features"]["event_area"], "center": cx["ev"].value(c, "event_area", V10.scope_of(cx, "中央", "event_area")), "lawn_area": c["features"]["lawn_area"], "seats": c["features"]["seats"]}
    stated = {}
    for uid in ("G3-k01", "G3-k02", "G3-k03", "G3-k04", "G3-k05", "G3-k06"):
        u = utt[uid]
        vals = _stated_areas(u["text"])
        pid = u["base_proposal_id"]
        obs = [v for v in vals if abs(v - 1000) > 1e-9]
        stated[uid] = {"base": pid, "stated_m2": vals, "stated_observation": obs, "measured_site": presented[pid]["site"], "measured_center": presented[pid]["center"],
                       "matches_site": any(abs(v - presented[pid]["site"]) < 0.51 for v in obs), "matches_center": any(abs(v - presented[pid]["center"]) < 0.51 for v in obs)}
    # ---- P005 の候補集合（名指し ID）の中の同時達成
    joint = {}

    def hook5(mode, r, cands, base_cand, ev, ctx):
        if mode != "B":
            return None
        cx = V7.context_at(did, 5)
        south, csc = V10.scope_of(cx, "南"), V10.scope_of(cx, "中央", "event_area")
        east, west = V10.scope_of(cx, "東", "rest_seats"), V10.scope_of(cx, "西", "rest_seats")
        wishes = [w for w in MV10.wishes_from_store(ctx["store"], ctx["base_id"]) if w.get("usable") and w.get("target_id")]
        base_cl = M9.cluster_seats(ev, base_cand, south, 3.5)["max_seats"]
        flags = []
        for c in cands:
            ck = MV9.move_checks(ctx["scene"], ev, base_cand, c, wishes[0]) if wishes else {}
            cl = M9.cluster_seats(ev, c, south, 3.5)["max_seats"]
            flags.append({"seats12": c["features"]["seats"] >= 12, "restE3": ev.value(c, "rest_seats", east) >= 3, "restW3": ev.value(c, "rest_seats", west) >= 3, "event_site_1000": c["features"]["event_area"] >= 1000,
                          "event_center_1000": ev.value(c, "event_area", csc) >= 1000, "target_moved": bool(ck.get("c2_moved")), "edge_relation": bool(ck.get("c4_relation")), "cluster_keep_base": cl >= base_cl, "cluster_ge6": cl >= 6,
                          "no_add": not any(o["op"] == "add_object" for o in c["ops"])})
        n = lambda *ks: sum(1 for f in flags if all(f[k_] for k_ in ks))  # noqa: E731
        g3 = ("seats12", "restE3", "restW3")
        joint.update({"n_candidates": len(cands), "base_cluster_south": base_cl, "target": wishes[0]["target_id"] if wishes else None, "single": {k_: n(k_) for k_ in flags[0]},
                      "G3_counts_and_site_event": n(*g3, "event_site_1000"), "G3_counts_and_center_event": n(*g3, "event_center_1000"), "edge_relation_and_G3_site": n(*g3, "event_site_1000", "edge_relation"),
                      "edge_relation_and_cluster_keep_base": n("edge_relation", "cluster_keep_base"), "edge_relation_and_cluster_ge6": n("edge_relation", "cluster_ge6"),
                      "edge_relation_and_cluster_keep_base_and_G3_site": n(*g3, "event_site_1000", "edge_relation", "cluster_keep_base"),
                      "edge_relation_and_cluster_keep_base_and_G3_site_no_add": n(*g3, "event_site_1000", "edge_relation", "cluster_keep_base", "no_add"),
                      "edge_relation_no_add": n("edge_relation", "no_add"), "edge_relation_no_add_cluster_keep_base": n("edge_relation", "no_add", "cluster_keep_base"),
                      "note": "候補集合（P005 からの 2 編集まで、名指し ID を区別）の中での数。候補集合にないことは、物理的に両立できないことを意味しない"})
        return None
    run10(did, INT_C, upto=6, event_source="reinterpret", select_rounds={5}, row_hook=hook5)
    out = {"version": "pw-v10-area-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "posthoc", "dialogue": did,
           "sources": {"G3-open_text": utt["G3-open"]["text"], "iprime_structured_item": {kk: v for kk, v in it_open.items() if v not in (None, [], "", False)},
                       "v6_events": [{"kind": r["event"]["kind"], "scope": (r["event"]["target"].get("scope") or {}), "direction": r["event"].get("direction"), "evaluability": r["event"].get("evaluability"),
                                      "quantity_stated": r["event"].get("quantity_stated")} for r in old_rows],
                       "added_rule_levels_from_G3-open": [x for x in interp_open.get("levels", []) if x["item"] == "event_area"],
                       "note": "I′ の構造化結果は、範囲を「中央」、向きを「保つ」とし、数量の欄は空（面積は数量の欄の対象外）。1,000 m² は、追加規則（v7 の最低水準）が根拠部分の「数＋m²＋以上」から読んだ"},
           "center_scope": {"label": "中央", "rect": list(rect), "basis": center.get("basis"), "geometric_area_m2": round(cap_geo, 3), "grid_cell_m": g.c,
                            "note": "「中央」は、公開の場面定義の芝生の初期の形と形の候補の外接矩形。この範囲のイベントに使える広さは、範囲の面積を超えない"},
           "presented_proposals": presented, "stated_by_persona": stated, "by_round_Q": keep,
           "classification": {"範囲の解釈に由来する未達": "記録の範囲（中央）で 1,000 m² 以上は、範囲の面積の上限を超えるので、どの候補でも未達になる（by_round_Q の event_level_unmet_by_all）",
                              "順位への影響": "全候補で同じ判定なので、未達数は全候補で同じだけ増え、順位は変わらない（ranking_same_without_event_level）",
                              "本人役の発話との対応": "G3 が各案について述べた値は、全域の測定値と一致し、中央の測定値とは一致しない（stated_by_persona）。ただし、これは本人の意図した範囲が全域であることを示さない（初発は「中央は…」で始まる）",
                              "両立可能性": "P005 の候補集合の中での同時達成の数は joint_at_P005。全域の値で数えれば 1,000 m² 以上は多くの候補で満たされる"},
           "joint_at_P005": joint, "not_changed": "既存の範囲は変えていない。全域への読み替えも採用していない", "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN10 / "area" / "area.json", out)
    print(json.dumps(out["center_scope"], ensure_ascii=False))
    print(json.dumps(presented, ensure_ascii=False))
    print(json.dumps(stated, ensure_ascii=False))
    for rn, v in keep.items():
        print(rn, json.dumps({kk: v[kk] for kk in ("site", "center", "G3_event_levels", "event_level_unmet_by_all", "ranking_same_without_event_level", "unmet_difference_values", "G3_weights")}, ensure_ascii=False))
    print(json.dumps(joint, ensure_ascii=False))


# ==================================================================================== E14: 選んだ案を次巡の基準案にする人工の複数巡の例
def _mr_inputs():
    """round0 は公開の初期配置への発話（r2 の保存した初発と、その I′ の保存応答）。round1・2 は、開発担当が書いた人工の発話と模擬の抽出出力。旧対話の後続発話は使わない。"""
    dl = V7.dialogue("r2B")
    open_u = [u for u in dl["state"]["utterances"] if u["round"] == "round0"]
    acc = lambda span: [mk(type="acceptance", span=span, persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]  # noqa: E731
    art = [("round1", "G4", "G4-m1", [mk(type="op_request", span="ベンチ1を、西側の芝生の縁へ移してほしいです", object_text="ベンチ", object_id_text="ベンチ1", scope={"type": "undefined_place", "labels": [], "logic": None, "text": "西側の芝生の縁"},
                                         persistence="this_turn")]),
           ("round1", "G3", "G3-m1", [mk(type="wish", span="ベンチ1を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text="ベンチ1を移すなら")]),
           ("round2", "G4", "G4-m2", acc("この案でよいです")), ("round2", "G3", "G3-m2", acc("この案に賛成です"))]
    utts = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "text": u["text"]} for u in open_u]
    outs = {u["utterance_id"]: V7.raw_output("r2B", u["utterance_id"]) for u in open_u}
    for rn, p, uid, items in art:
        utts.append({"utterance_id": uid, "person": p, "round": rn, "text": "。".join(dict.fromkeys(i["span"] for i in items)) + "。"})
        outs[uid] = {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items)]}
    return utts, outs


def cmd_multiround(a):
    t0 = time.time()
    e = R.env()
    cfg = dict(copy.deepcopy(e["settings"]), apply_mode="B", max_proposals=R.CAPS_PLAN["max_proposals"], on_missing_events="error")
    utts, outs = _mr_inputs()
    inp = R4.build_support_input4(e["spec"], utts, (), (), cfg, None, None)
    rec = P10.run_support10(inp, rules=INT_C, raw_outputs=outs, event_source="reinterpret")
    rows = []
    for rr in rec["rounds"]:
        s = (rr.get("selection") or {}).get("B")
        rows.append({"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"), "adopted_given_proposal": rr.get("adopted_given_proposal"), "named_ids": rr.get("named_ids"),
                     "utterances": [{"utterance_id": u["utterance_id"], "base_proposal_id": u["base_proposal_id"], "how": u["how"], "classes": u["classes"], "status": u["interpretation"]["status"]} for u in rr["utterances"]],
                     "reactions_to_base": rr["reactions_to_base"], "n_candidates": (rr.get("candidates") or {}).get("n"), "candidate_dedup": ((rr.get("candidates") or {}).get("meta") or {}).get("dedup"),
                     "chosen": None if s is None else {"cand_id": s["chosen"], "ops_text": s["ops_text"] or "（変更なし）", "class": s["edit_class"], "unmet": s["unmet_chosen"], "U": s["U_chosen"], "conditions": s["conditions_at_choice"]},
                     "modes_agree": rr.get("modes_agree"), "applied_all": rr.get("applied_all"), "physical_key_after": rr.get("physical_key_after"), "identity_key_after": rr.get("identity_key_after"), "move": rr.get("move")})
    props = rec["proposals"]
    # 選んだ案が次巡の基準案になっているか: 次巡の文脈の基準案の物理配置の鍵が、前巡の適用後の鍵と一致する
    chain = []
    for i, p in enumerate(props):
        st = SW.State.from_json(p["state"])
        chain.append({"proposal_id": p["proposal_id"], "base_proposal_id": p["base_proposal_id"], "physical_key": CA.physical_key(st), "matches_round_state_after": CA.physical_key(st) == rec["rounds"][i].get("physical_key_after"),
                      "n_benches": sum(1 for o in st.objects.values() if o["type"] == "bench")})
    # 再生: 出来た案列を提示済みの案として、確定イベントから再生した時に、同じ選択になり、名指しの ID まで一致するか
    utts2 = [dict(u, base_proposal_id=next(x["base_proposal_id"] for rr in rec["rounds"] for x in rr["utterances"] if x["utterance_id"] == u["utterance_id"])) for u in utts]
    inp2 = R4.build_support_input4(e["spec"], utts2, props, (), cfg, None, rec["event_log"])
    gen = cfg.get("gen") or {}

    def provider(base_id, next_id, base_state, cx, named_ids=()):      # 再生でも「この処理なら何を選ぶか」を計算するための候補（実行時と同じ生成規則）
        if named_ids:
            return MV10.generate_named(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id, named_ids)
        return CG.generate(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
    rep = P10.run_support10(inp2, rules=INT_C, raw_outputs=outs, event_source="confirmed", cand_provider=provider)
    replay = []
    for rr in rep["rounds"]:
        s = (rr.get("selection") or {}).get("B")
        if s is not None:
            orig = next(x for x in rec["rounds"] if x["round"] == rr["round"])["selection"]["B"]
            replay.append({"round": rr["round"], "same_choice": s["chosen"] == orig["chosen"], "same_as_presented": s["same_as_presented"], "same_identity_as_presented": s["same_identity_as_presented"],
                           "n_candidates_with_presented_physical_layout": s["n_candidates_with_presented_physical_layout"]})
    crit = {"選んだ案が適用され、次巡の基準案になる": all(c["matches_round_state_after"] for c in chain) and [r_["base"] for r_ in rows] == ["P000"] + [c["proposal_id"] for c in chain][:len(rows) - 1],
            "次巡の発話は、選んだ案を基準案として確定される": all(u["base_proposal_id"] == r_["base"] for r_ in rows for u in r_["utterances"]),
            "名指しの対象が、新しい基準案の配置から決まる": rows[1]["named_ids"] == ["bench#1"] if len(rows) > 1 else False,
            "同じ発話を二重に適用しない": rec["event_log_summary"]["duplicate_applications_skipped"] == 0 and rep["event_log_summary"]["duplicate_applications_skipped"] == 0,
            "全員の受容で終了する": (rec["terminated"] or {}).get("reason") == "all_explicit_accept",
            "再生で同じ選択になり、提示済みの案と物理配置・名指しの ID の両方で一致する": len(replay) == len(props) and all(x["same_choice"] and x["same_as_presented"] and (x["same_identity_as_presented"] in (True, None)) for x in replay)
            and any(x["same_identity_as_presented"] is True for x in replay)}
    out = {"version": "pw-v10-multiround-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "artificial", "rules": INT_C,
           "design": "R2 の公開環境。round0 は公開の初期配置への発話（r2 の保存した初発と I′ の保存応答）。round1・2 は開発担当が書いた人工の発話と模擬の抽出出力で、v10 が選んだ案を基準案として確定した。旧対話（r2B）の後続発話は使っていない",
           "artificial_utterances": [u for u in utts if u["round"] != "round0"], "rounds": rows, "proposals_chain": chain, "terminated": rec["terminated"], "final_proposal_id": rec["final_proposal_id"],
           "replay_from_confirmed": replay, "criteria": crit, "all_criteria_met": all(crit.values()), "cond_vs_unconditional_G3": rec["cond_vs_unconditional"]["G3"], "wall_sec": round(time.time() - t0, 1),
           "note": "確かめたのは経路（選択 → 適用 → 次巡の基準案 → 候補生成 → 名指しの対象の特定 → 終了）で、人工の発話への選択の良し悪しではない。別の案への本人役の反応は観測していない"}
    jdump(RUN10 / "multiround" / "multiround.json", out)
    for r_ in rows:
        print(r_["round"], r_["base"], "→", r_["next"], "| 候補", r_["n_candidates"], r_["candidate_dedup"], "| 名指し", r_["named_ids"], "|", None if r_["chosen"] is None else (r_["chosen"]["ops_text"], r_["chosen"]["class"]["class"], r_["chosen"]["unmet"]), "| 終了", r_["terminated"])
    print(json.dumps(crit, ensure_ascii=False), json.dumps(replay, ensure_ascii=False))


# ==================================================================================== E15: 既存の A・B・E の重み更新と選択の経路（v7 の統制診断の再現）
INT_A = {"unit": True, "level": True, "maintain": True, "meaning_rule": True, "meaning_eval": True, "unmet_count": "dedup", "suff_map": "matched"}


def cmd_weights(a):
    import spatial_step2_pw_v3 as V3
    import spatial_step2_pw_v4 as V4
    from plaza_backend.consensus_w5 import pipeline5 as P5
    t0 = time.time()
    out = {"version": "pw-v10-weights-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "kind": "reproduction",
           "design": "v7 の統制診断（L 字型の敷地。人工の比較証拠を記録に適用し、A・B・E の重みと共有案を出す）の保存結果を、同じ入力を v10 の記録（RecordStore10）と採点（select10）に通して再現する。新しい比較はしない", "variants": {}}
    for tag, third in (("as_preregistered_2items", False), ("main_3items", True)):
        saved = load(V7.RUN7 / "diag39" / f"diag39_rows_{tag}.json")
        res = {}
        for skey, (ckey, n_exp, hash_exp, label) in V7.D39_SCENES.items():
            envs = V3.env_table()
            spec, utts, p1, settings, _ = V4.cond_inputs(ckey, "U0_none", envs)
            cache = {}
            rec = P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=cache)
            r1 = rec["rounds"][1]
            cands = next(v[0] for v in cache.values() if len(v[0]) == r1["candidates"]["n"])
            cx = P5.build_context(spec, settings, p1)
            ev = cx["ev"]
            persons = settings["persons"]
            log = EventLog5.from_json(rec["event_log"])
            tie = {"tie_rule": settings["tie_rule"]}
            base_cand = next(c for c in cands if c["n_edits"] == 0)
            rows = saved[skey]["rows"]
            n_ok = {"off": 0, "INT-A": 0}
            w_ok, bad = 0, []
            for row in rows:
                st = RecordStore10(persons, settings.get("store"))
                for r_ in log.rows:
                    st.apply_event(copy.deepcopy(r_))
                if third:
                    st.apply(copy.deepcopy(V7.D39_THIRD_WISH))
                for i, c in enumerate(row["comparisons"]):
                    a_, b_ = c.split(">")
                    st.apply(V7.d39_art_event(V7.D39_SPEAKER, i + 1, a_, b_, "P001"))
                ok_w = True
                got = {}
                for rname, rl in (("off", {}), ("INT-A", INT_A)):
                    same = True
                    for m in MODES:
                        pms = {p: st.person_model(p, m, "P001") for p in persons}
                        r = S10.score10(ev, cands, pms, [], base_cand, tie, levels=st.levels_active(), rules=rl, base_id="P001")
                        same = same and r["chosen"] == row["modes"][m]["chosen"] and r["rows"][0]["total"] == row["modes"][m]["total"]
                        got[(rname, m)] = r["chosen"]
                        if rname == "off":
                            ok_w = ok_w and all(abs(pms[p]["weights"][k_] - row["modes"][m]["weights"][p][k_]) < 1e-9 for p in persons for k_ in pms[p]["weights"])
                    n_ok[rname] += int(same)
                    if not same:
                        bad.append({"comparisons": row["comparisons"], "rules": rname, "v10": {m: got[(rname, m)] for m in MODES}, "v7": {m: row["modes"][m]["chosen"] for m in MODES}})
                w_ok += int(ok_w)
            res[skey] = {"label": label, "candidate_set_ok": len(cands) == n_exp and CA.candidate_set_hash(cands) == hash_exp, "n_evidence_sets": len(rows), "with_priority_statements": sum(1 for r_ in rows if r_["comparisons"]),
                         "without_priority_statements": sum(1 for r_ in rows if not r_["comparisons"]), "weights_equal_A_B_E": w_ok, "choice_and_total_equal_rules_off": n_ok["off"], "choice_and_total_equal_INT-A_rules": n_ok["INT-A"],
                         "n_sets_where_A_and_B_differ_in_v7": sum(1 for r_ in rows if r_["A_vs_B_shared_differs"]), "not_equal": bad}
        out["variants"][tag] = res
    out["all_equal"] = all(v["candidate_set_ok"] and v["weights_equal_A_B_E"] == v["n_evidence_sets"] and v["choice_and_total_equal_rules_off"] == v["n_evidence_sets"] and v["choice_and_total_equal_INT-A_rules"] == v["n_evidence_sets"]
                           for vv in out["variants"].values() for v in vv.values())
    out["wall_sec"] = round(time.time() - t0, 1)
    out["note"] = "INT-A の規則（単位・最低水準・維持・希望の意味・未達の数え方・十分性の対応）は、この入力に該当する記録がない時、重みと選択を変えないはずである。変わった入力があれば not_equal に残す"
    jdump(RUN10 / "weights" / "weights.json", out)
    print(json.dumps({t: {k_: {kk: vv for kk, vv in v.items() if kk != "not_equal"} for k_, v in vv_.items()} for t, vv_ in out["variants"].items()}, ensure_ascii=False))
    print("all_equal", out["all_equal"], out["wall_sec"])


# ==================================================================================== U10: 入力と状態の境界の無料確認
def cmd_u10(a):
    import ast
    import inspect
    t0 = time.time()
    spec = R.PERSONA_SPEC
    private = {p: [spec[p]["description"]] + [c["text"] for c in spec[p]["conditions"]] for p in PERSONS}
    markers = [m for p in PERSONS for m in private[p]]
    inputs = {}
    for did in DIDS:
        inp = V7.support_input_full(did)
        R4.validate_support_input4(inp)
        inputs[did] = {"top_keys": sorted(inp), "forbidden_keys": B.forbidden_keys(inp), "private_marker_hits": B.scan_markers(B.canonical(inp), markers), "fingerprint": B.fingerprint(inp)}
    e = R.env()
    utts, outs = _mr_inputs()
    inp_m = R4.build_support_input4(e["spec"], utts, (), (), dict(copy.deepcopy(e["settings"]), apply_mode="B"), None, None)
    art = {"validated": True, "forbidden_keys": B.forbidden_keys(inp_m), "private_marker_hits": B.scan_markers(B.canonical(inp_m), markers) + B.scan_markers(B.canonical(outs), markers)}
    sig = list(inspect.signature(P10.run_support10).parameters)
    origin = {"inp": "公開の入力実体（公開の環境・公開発話・提示済みの案・公開の設定・確定イベント）", "rules": "開発担当が指定する規則の切替（rules10）", "raw_outputs": "保存した I′ の応答（公開発話だけから作られた抽出結果）、または開発担当が書いた模擬の出力",
              "event_source": "確定イベントの再生か、保存した応答の読み直しかの指定", "reinterpret_round": "同", "cand_provider": "公開の環境と基準案から、旧版の列挙規則で作った候補集合（名指しの ID は公開の配置の物体 ID）", "select": "選択を計算するか", "fast": "計算の高速化",
              "meaning_settings": "代理評価の閾値（研究者の設定）", "artificial_events": "人工のイベント（④。公開の原発話にある要求を開発担当が与えたもの）", "meaning_overrides": "希望の意味の人工の指定（④）",
              "extra_conditions": "他のモジュールの達成条件（地表の診断などが公開の値から作る）", "modes": "重みの方式", "context_provider": "公開の環境・提示済みの案から作る文脈", "select_rounds": "選択を計算する巡",
              "suff_overrides": "十分性の基準量の診断条件（保存した確定イベントにある公開の値）", "row_hook": "診断用の集計（採点・選択は変えない）", "select_settings": "編集費用の係数と同点規則の切替（感度の診断）",
              "surface": "地表の層の定義（公開の環境定義の一部。研究者が足した舗装の層は artificial と明記）"}
    pkg = HERE.parent / "plaza_backend" / "consensus_w10"
    static = {}
    banned = ("persona", "private", "sakaiminami_private", "evaluator", "ideal", "gold", "collation")
    for f in sorted(pkg.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        imps = sorted({(n.module or "") + ":" + ",".join(x.name for x in n.names) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {x.name for n in ast.walk(tree) if isinstance(n, ast.Import) for x in n.names})
        calls = sorted({getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)} & {"open", "read_text", "read_bytes", "imread", "urlopen", "request", "post", "get_client"})
        static[f.name] = {"imports": imps, "banned_imports": [i for i in imps if any(b_ in i.lower() for b_ in banned)], "file_or_network_calls": calls}
    ft_args = {fn: list(inspect.signature(getattr(FT, fn)).parameters) for fn in ("widen_to_clauses", "read_utterance", "apply_policy")}
    hits, n_files = [], 0
    for f in sorted(list(RUN10.rglob("*.json")) + list((OUT10 / "protocol").glob("*.json"))):
        if "evaluator_only" in f.parts:
            continue
        n_files += 1
        t = f.read_text(encoding="utf-8", errors="ignore")
        for m in markers:
            if m in t:
                hits.append({"file": str(f.relative_to(OUT10)), "marker_sha": hashlib.sha256(m.encode()).hexdigest()[:12]})
    ev_only = sorted(str(f.relative_to(RUN10)) for f in RUN10.rglob("*") if f.is_file() and "evaluator_only" in f.parts)
    img = [str(f.relative_to(ROOT)) for f in sorted((ROOT / "python-backend" / "plaza_backend" / "consensus_w10").glob("*.py")) + sorted((ROOT / "python-backend" / "analysis").glob("spatial_step2_pw_v10*.py"))
           if "image.png" in f.read_text(encoding="utf-8") and f.name != "spatial_step2_pw_v10_checks.py"]
    out = {"version": "pw-v10-u10-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0,
           "confirmed_in_old_versions": ["v3〜v6: 支援処理の入力実体の検証、本人役の入力と支援側の入力の分離、送信直前の本文の監査、合成識別値による予行", "v6・R2: 実行時の全送信で、本人役への他者の私的条件・内部情報の混入が 0 件（当時の監査記録）",
                                         "v7〜v9: 無送信の再生で、同じ入力実体だけを使用。v9: run_support9 の 17 引数の出所、consensus_w9 の静的な確認、出力の走査"],
           "newly_confirmed_in_v10": {
               "support_inputs": {"n_dialogues": len(inputs), "all_validated": True, "any_forbidden_key": any(v["forbidden_keys"] for v in inputs.values()), "any_private_marker": any(v["private_marker_hits"] for v in inputs.values()), "by_dialogue": inputs,
                                  "artificial_multiround_input": art},
               "run_support10_arguments": {"names": sig, "origin": {k_: origin.get(k_, "（未記載）") for k_ in sig}, "all_documented": all(k_ in origin for k_ in sig), "new_in_v10": [k_ for k_ in sig if k_ in ("select_settings", "surface")]},
               "static_check_consensus_w10": {"n_modules": len(static), "any_banned_import": any(v["banned_imports"] for v in static.values()), "any_file_or_network_call": any(v["file_or_network_calls"] for v in static.values()), "by_module": static},
               "full_text_reader": {"functions": ft_args, "reads_only": "公開の原発話の本文、公開の場面定義、公開の配置、人物別の記録（公開発話に由来する記録）。発話 ID・人物名で分岐しない（tests の test_reader_does_not_look_at_ids）"},
               "new_records": {"op_priorities": "公開発話の語から読む", "cond_conditions": "I′ の condition_text（公開発話の一部）と公開の配置から決める", "suff_measures": "十分性の根拠部分（公開発話の一部）の語から読む", "named_ids": "公開の配置の物体 ID（公開の目印と配置から決める）",
                               "surface": "地表の層は公開の環境定義。研究者が足した舗装の層は artificial と明記し、班の資料の内容を入れない"},
               "outputs_scan": {"n_private_marker_strings": len(markers), "n_support_side_files_scanned": n_files, "hits": hits, "evaluator_only_files": ev_only},
               "image_png_not_used": {"files_mentioning_image_png": img, "note": "全班併記の image.png は、どの処理の入力にも使っていない"}},
           "not_checked": ["実送信時の境界（今回は送信 0 回）", "実LLM の抽出器への入力（今回は保存した応答と模擬の出力だけ）", "空間編集を拡張した後の環境定義に、班の資料の内容が混ざらないこと（今回は既存の環境と人工の舗装条件だけ）"],
           "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN10 / "u10" / "u10_check.json", out)
    n = out["newly_confirmed_in_v10"]
    print(json.dumps({"inputs_forbidden": n["support_inputs"]["any_forbidden_key"], "inputs_private": n["support_inputs"]["any_private_marker"], "artificial_input": art, "args_documented": n["run_support10_arguments"]["all_documented"], "n_args": len(sig),
                      "banned_import": n["static_check_consensus_w10"]["any_banned_import"], "file_or_net": {k_: v["file_or_network_calls"] for k_, v in static.items() if v["file_or_network_calls"]},
                      "banned": {k_: v["banned_imports"] for k_, v in static.items() if v["banned_imports"]}, "n_modules": len(static), "scan_files": n_files, "hits": hits, "evaluator_only": ev_only, "image_png": img}, ensure_ascii=False))


# ==================================================================================== 終了時の照合
def cmd_manifest(a):
    import datetime
    import glob
    import subprocess
    start = load(OUT10 / "protocol" / "start_state_pw_v10.json")
    code_now = {k_: (file_sha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["code_sha256"]}
    inp_now = {k_: (file_sha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["input_sha256"]}
    led = ROOT / start["ledger"]["path"]
    new_code = sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "python-backend/plaza_backend/consensus_w10/*.py")) + glob.glob(str(ROOT / "python-backend/analysis/spatial_step2_pw_v10*.py"))
                      + glob.glob(str(ROOT / "python-backend/tests/test_spatial_step2_pw_w10*.py")))
    outs = sorted(str(q.relative_to(ROOT)) for q in list(RUN10.rglob("*.json")) + list((OUT10 / "report").rglob("*")) + list((OUT10 / "protocol").glob("*")) if q.is_file() and q.name != "manifest.json")
    docs = sorted(set(start["docs_at_start"]) | {str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md"))} | {"doc/research/spatial_consensus/step2_v2/pref_weights/v10/results_v10_2026-12-19.md"})
    st = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True, text=True).stdout.split("\n")
    out = {"version": "pw-v10-manifest-v1", "run_id": RUN_ID, "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "prereg_parts": {q.name: q.read_text(encoding="utf-8").split()[0] for q in sorted((OUT10 / "protocol").glob("*.sha256"))},
           "git_head": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "git_head_at_start": start["git_head"],
           "old_code_unchanged": {"n": len(code_now), "all_same": all(code_now[k_] == v for k_, v in start["code_sha256"].items()), "changed": sorted(k_ for k_, v in start["code_sha256"].items() if code_now[k_] != v)},
           "old_inputs_unchanged": {"n": len(inp_now), "all_same": all(inp_now[k_] == v for k_, v in start["input_sha256"].items()), "changed": sorted(k_ for k_, v in start["input_sha256"].items() if inp_now[k_] != v),
                                    "includes": "v6（requests を除く）・v7・v8（supplement を含む）・v9 の保存物（protocol・runs・report）、v5 の evaluator_only、doc/ideal_image/sakaiminami"},
           "ledger": {"rows_at_start": start["ledger"]["rows"], "rows_now": sum(1 for _ in open(led, "rb")), "sha256_unchanged": file_sha(led) == start["ledger"]["sha256"]}, "api_calls_this_version": 0, "cost_usd": 0.0,
           "new_code_sha256": {k_: file_sha(ROOT / k_) for k_ in new_code}, "outputs_sha256": {k_: file_sha(ROOT / k_) for k_ in outs},
           "docs_now": {k_: {"sha256": file_sha(ROOT / k_), "changed_since_start": (k_ not in start["docs_at_start"]) or file_sha(ROOT / k_) != start["docs_at_start"][k_]["sha256"]} for k_ in docs if (ROOT / k_).exists()},
           "git_status_porcelain": [x for x in st if x],
           "how_to_rerun": ["cd python-backend", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v9.py gensets            # 候補集合 25 件を旧版の規則で作り直す（約 2 分。作業用の場所。v9 と同じ）",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10.py regress           # E1（約 7 分）", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10.py r2b               # E9（名指し ID の候補集合を作業用の場所に作る）",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py unmet      # E2", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py routes     # E3（r2b の後）",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py suff       # E4", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py lifecycle  # E5",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py area       # E10", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py multiround # E14",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py weights    # E15", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_move.py all       # E6〜E8・E11",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_surface.py all    # E12・E13（図は figure）",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_report.py         # 図",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_supplement.py     # 事後補足: P002 の両立可能性（12/19 の中断後に追加）", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py u10",
                            "PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w10 tests.test_spatial_step2_pw_w10_move tests.test_spatial_step2_pw_w10_surface",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_checks.py manifest"],
           "verification": {"rerun_comparison": "runs/pw-v10-20261219a/verification/rerun_comparison.json", "docs_at_start_check": "runs/pw-v10-20261219a/verification/docs_at_start_check.json", "unittest_log": "runs/pw-v10-20261219a/verification/unittest_v10.log", "final_rerun_log": "runs/pw-v10-20261219a/verification/final_rerun.log"},
           "note": "候補集合の本体は作業用の場所（環境変数 PW_V10_SCRATCH・PW_V10_CANDS）に置き、リポジトリには件数・集合ハッシュ・要約だけを残す。v9 以前の保存先には書いていない。v8・v9 の復元用の差分は作業ツリーに適用していない"}
    jdump(RUN10 / "manifest.json", out)
    print(json.dumps({k_: out[k_] for k_ in ("old_code_unchanged", "old_inputs_unchanged", "ledger", "api_calls_this_version")}, ensure_ascii=False), len(out["outputs_sha256"]), len(out["new_code_sha256"]))


COMMANDS = {"unmet": cmd_unmet, "routes": cmd_routes, "suff": cmd_suff, "lifecycle": cmd_lifecycle, "area": cmd_area, "multiround": cmd_multiround, "weights": cmd_weights, "u10": cmd_u10, "manifest": cmd_manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=6)
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
