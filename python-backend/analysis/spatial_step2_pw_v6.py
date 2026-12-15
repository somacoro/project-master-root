"""pw-dev-v6 §3: R2 の前の局所修正の、最小の反例と修正前後の確認（無料・送信なし）。

  ① 一時的な優先関係と重複（records5 → records6）
  ② 条件つきの複数範囲（iprime3.to_events → convert6.to_events6）
  ③ 旧案と最新案の反応（reactions5 → reactions6）
  回帰: 規則の経路での L字型・通常形の 3 発話条件の選択が、v4・v5 の保存結果と同じ（340 候補・集合ハッシュ一致）。
発話は開発用に研究者（開発担当）が書いたもので、v5 の評価例・R2 の対話の発話は使わない。I′ の出力はモック（実LLMではない）。
保存: doc/.../pref_weights/v6/runs/pw-v6-20261215a/support/local/。v5 以前の保存先には書かない。
"""
import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_v4 as V4  # noqa: E402
import spatial_step2_pw_v5 as V5  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import reactions5 as RX5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w5.records5 import RecordStore5  # noqa: E402
from plaza_backend.consensus_w6 import convert6 as C6  # noqa: E402
from plaza_backend.consensus_w6 import pipeline6 as P6  # noqa: E402
from plaza_backend.consensus_w6 import reactions6 as RX6  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402

RUN_ID = "pw-v6-20261215a"
OUT = PW.OUT / "v6"
RUN = OUT / "runs" / RUN_ID
SUP, AUD = RUN / "support", RUN / "audit"
ev3, sc3, cmp3 = V5.ev3, V5.sc3, V5.cmp3
CUR, PREV, UNK = V5.CUR, V5.PREV, V5.UNK
MODES = ("A", "B", "E")


def jdump(path, obj):
    V5.jdump(path, obj)


def r4(d):
    return {k: round(v, 4) for k, v in sorted((d or {}).items())}


# ------------------------------------------------------------------ 共通: 同じ事前状態に、発話の列（I′ の出力の形）を、指定の変換と記録で適用する
def apply_seq(ctxkey, seq, store_cls, interp, store_settings=None):
    """seq: [{"uid","person","text","out"（I′ の出力の形）,"base"（省略時は文脈の基準案）,"resend"（同じ発話IDの再送）}]。
    戻り値: 記録・重み（その巡・次の巡）・使わなかったその場の優先。"""
    ctx = V5.contexts()[ctxkey]
    cx = ctx["cx"]
    log = EventLog5.from_json(ctx["log_prior"])
    how = []
    for s in seq:
        u = {"utterance_id": s["uid"], "person": s["person"], "text": s["text"], "base_proposal_id": s.get("base") or ctx["base"]}
        res = interp(s["out"], u, cx["X"], cx["vocab"], cx["order"])
        rows, h = log.confirm5(u, res["events"], "iprime_mock", I3.IPRIME3_VERSION, store_cls.version, res["validation"])
        how.append({"uid": s["uid"], "confirm": h, "n_events": len(res["events"]), "rejected": [x["errors"] for x in res["validation"]["rejected"]],
                    "events": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": ((e.get("target") or {}).get("scope") or {}).get("label") or ((e.get("target") or {}).get("scope") or {}).get("kind") or "site",
                                "valid": (e.get("valid") or {}).get("scope"), "direction": e.get("direction"), "comparison": e.get("comparison"), "condition": e.get("condition"),
                                "relation": (e.get("target") or {}).get("relation"), "unresolved": e.get("unresolved_parts"), "reaction": e.get("reaction"),
                                "proposal_id": (e.get("target") or {}).get("proposal_id"), "persistence_unresolved": e.get("persistence_unresolved")} for e in res["events"]]})
    st = store_cls(ctx["persons"], dict(ctx["settings"].get("store") or {}, **(store_settings or {})))
    classes = []
    for row in log.rows:
        classes.append(st.apply_event(row)["class"])
    base = ctx["base"]
    nxt = f"P{int(base[1:]) + 1:03d}"
    out = {"confirm": how, "n_events_applied": len(st.applied_event_ids), "skipped_duplicates": len(st.skipped), "persons": {}}
    for q in ctx["persons"]:
        now = {m: st.person_model(q, m, base) for m in MODES}
        nx = {m: st.person_model(q, m, nxt) for m in MODES}
        sig = st._sig(q)
        out["persons"][q] = {"weights_now": {m: r4(now[m]["weights"]) for m in MODES}, "weights_next": {m: r4(nx[m]["weights"]) for m in MODES},
                             "comparisons": sig["comparisons"], "situational_recorded": sig["situational"], "situational_applied_now": now["B"]["situational_applied"],
                             "situational_applied_next": nx["B"]["situational_applied"], "situational_set_aside": now["B"].get("situational_set_aside"),
                             "situational_conflicts": now["B"].get("situational_conflicts"), "active_wishes": sig["active_wish_keys"], "held": sig["held_wish_keys"],
                             "n_conditional": len(st.p[q].lists["conditional"]), "n_clarification": len(st.p[q].lists["clarification"])}
    out["classes_new"] = classes[len(EventLog5.from_json(ctx["log_prior"]).rows):]
    return out


I5 = I3.interpret
I6 = C6.interpret6


def cmp_ev(span, pref, over, persistence="persistent", type_="importance_comparison", change=False):
    return ev3(type_, span, comparison=cmp3(pref, over), persistence=persistence, change_marker=change)


# ==================================================================================== ① 一時的な優先関係と重複
T_PERSIST = "基本的に、芝生の広さより座席の数を重視したいです"
T_SITU = "今回は、芝生の広さより座席の数を優先してください"
T_SITU2 = "くり返しになりますが、今回は芝生より座席を優先でお願いします"
T_SITU_OPP = "今回は、座席の数より芝生の広さを優先してください"
T_SITU_OPP_CH = "やっぱり今回は、座席の数より芝生の広さを優先してください"
T_UNK = "この案を見ると、芝生の広さより座席の数のほうが気になります"
T_UNK2 = "やはりこの案では、芝生より座席のほうが気になります"
T_CHANGE = "やっぱり、座席の数より芝生の広さを重視したいです"
T_WITHDRAW = "座席を増やす希望は取り下げます"


def P(span):
    return cmp_ev(span, "seats", "lawn_area")


def S(span, pref="seats", over="lawn_area", change=False):
    return cmp_ev(span, pref, over, "this_turn", "situational_priority", change)


def U(span):
    return cmp_ev(span, "seats", "lawn_area", "unknown")


CASES1 = {
    "a_persistent_once": [("u1", T_PERSIST, [P(T_PERSIST)])],
    "b_persistent_restated": [("u1", T_PERSIST, [P(T_PERSIST)]), ("u2", "前にも言いましたが、芝生の広さより座席の数を重視したいです", [P("芝生の広さより座席の数を重視したいです")])],
    "c_same_utterance_resent": [("u1", T_PERSIST, [P(T_PERSIST)]), ("u1", T_PERSIST, [P(T_PERSIST)])],
    "d_situational_twice_same_turn": [("u1", T_SITU, [S(T_SITU)]), ("u2", T_SITU2, [S("今回は芝生より座席を優先でお願いします")])],
    "e_persistent_plus_same_situational": [("u1", T_PERSIST, [P(T_PERSIST)]), ("u2", T_SITU, [S(T_SITU)])],
    "f_unknown_persistence_twice": [("u1", T_UNK, [U(T_UNK)]), ("u2", T_UNK2, [U("この案では、芝生より座席のほうが気になります")])],
    "g_situational_once": [("u1", T_SITU, [S(T_SITU)])],
    "h_persistent_and_opposite_situational": [("u1", T_PERSIST, [P(T_PERSIST)]), ("u2", T_SITU_OPP, [S(T_SITU_OPP, "lawn_area", "seats")])],
    "i_situational_changed_same_turn": [("u1", T_SITU, [S(T_SITU)]), ("u2", T_SITU_OPP_CH, [S("今回は、座席の数より芝生の広さを優先してください", "lawn_area", "seats", change=True)])],
    "j_persistent_changed": [("u1", T_PERSIST, [P(T_PERSIST)]), ("u2", T_CHANGE, [cmp_ev("座席の数より芝生の広さを重視したいです", "lawn_area", "seats", change=True)])],
    "k_persistent_then_wish_withdrawn": [("u1", T_PERSIST, [P(T_PERSIST)]), ("u2", T_WITHDRAW, [ev3("withdrawal", T_WITHDRAW, item="seats", persistence="persistent")])],
    "l_one_utterance_two_identical_evidence": [("u1", T_SITU, [S(T_SITU), S("芝生の広さより座席の数を優先してください")])],
    "m_situational_then_persistent_same_turn": [("u1", T_SITU, [S(T_SITU)]), ("u2", T_PERSIST, [P(T_PERSIST)])],
}
EXPECT1 = {      # 修正後（v6）に期待する、対象者 PA の B の重み（その巡, 次の巡）の座席
    "a_persistent_once": (0.6333, 0.6333), "b_persistent_restated": (0.6333, 0.6333), "c_same_utterance_resent": (0.6333, 0.6333),
    "d_situational_twice_same_turn": (0.6333, 0.5), "e_persistent_plus_same_situational": (0.6333, 0.6333), "f_unknown_persistence_twice": (0.6333, 0.5),
    "g_situational_once": (0.6333, 0.5), "h_persistent_and_opposite_situational": (0.5, 0.6333), "i_situational_changed_same_turn": (0.3667, 0.5),
    "j_persistent_changed": (0.3667, 0.3667), "l_one_utterance_two_identical_evidence": (0.6333, 0.5), "m_situational_then_persistent_same_turn": (0.6333, 0.6333)}


def check1():
    out = {"context": "L字型・通常形、基準 P001。対象者 PA の有効な希望: 南の芝生・座席（2 項目。比較 1 件の B の重みは 0.6333／0.3667）", "cases": {}}
    for name, seq in CASES1.items():
        s = [{"uid": uid, "person": "PA", "text": t, "out": {"evidence": copy.deepcopy(evs)}} for uid, t, evs in seq]
        v5 = apply_seq("LS1", s, RecordStore5, I5)
        v6 = apply_seq("LS1", s, RecordStore6, I6)
        v6off = apply_seq("LS1", s, RecordStore6, I6, {"situational_dedup": False})
        pa5, pa6 = v5["persons"]["PA"], v6["persons"]["PA"]
        row = {"utterances": [t for _, t, _ in seq],
               "v5": {"wB_now": pa5["weights_now"]["B"], "wB_next": pa5["weights_next"]["B"], "wE_now": pa5["weights_now"]["E"], "comparisons": pa5["comparisons"],
                      "situational_applied_now": len(pa5["situational_applied_now"]), "situational_applied_next": len(pa5["situational_applied_next"]), "confirm": [c["confirm"] for c in v5["confirm"]],
                      "classes": v5["classes_new"]},
               "v6": {"wB_now": pa6["weights_now"]["B"], "wB_next": pa6["weights_next"]["B"], "wE_now": pa6["weights_now"]["E"], "comparisons": pa6["comparisons"],
                      "situational_applied_now": len(pa6["situational_applied_now"]), "situational_applied_next": len(pa6["situational_applied_next"]),
                      "set_aside": pa6["situational_set_aside"], "conflicts": pa6["situational_conflicts"], "confirm": [c["confirm"] for c in v6["confirm"]], "classes": v6["classes_new"]},
               "v6_with_dedup_off_equals_v5": v6off["persons"]["PA"]["weights_now"] == pa5["weights_now"] and v6off["persons"]["PA"]["weights_next"] == pa5["weights_next"],
               "changed_by_fix": pa5["weights_now"]["B"] != pa6["weights_now"]["B"] or pa5["weights_next"]["B"] != pa6["weights_next"]["B"],
               "other_person_unchanged": v5["persons"]["PB"]["weights_now"] == v6["persons"]["PB"]["weights_now"]}
        if name in EXPECT1:
            now, nxt = EXPECT1[name]
            row["expected_v6_seats_B"] = {"now": now, "next": nxt}
            row["v6_as_expected"] = abs(pa6["weights_now"]["B"].get("seats", -1) - now) < 5e-4 and abs(pa6["weights_next"]["B"].get("seats", -1) - nxt) < 5e-4
        else:
            row["v6_as_expected"] = pa6["weights_now"]["B"] == {"lawn_area": 1.0} and pa6["active_wishes"] == ["lawn_area|use:R_lawn_s"]      # k: 取り下げで座席が項目から外れる
        out["cases"][name] = row
    c = out["cases"]
    out["checks"] = {
        "all_v6_as_expected": all(r["v6_as_expected"] for r in c.values()),
        "dedup_off_reproduces_v5_everywhere": all(r["v6_with_dedup_off_equals_v5"] for r in c.values()),
        "persistent_repeat_not_multiplied_v5_and_v6": c["b_persistent_restated"]["v5"]["wB_now"] == c["a_persistent_once"]["v5"]["wB_now"] == c["b_persistent_restated"]["v6"]["wB_now"],
        "resend_same_id_not_applied_twice": c["c_same_utterance_resent"]["v6"]["confirm"][1] != "confirmed" and c["c_same_utterance_resent"]["v6"]["wB_now"] == c["a_persistent_once"]["v6"]["wB_now"],
        "counterexample_d_v5_multiplies_twice": c["d_situational_twice_same_turn"]["v5"]["wB_now"]["seats"] > 0.69 and c["d_situational_twice_same_turn"]["v6"]["wB_now"]["seats"] < 0.64,
        "counterexample_e_v5_multiplies_twice": c["e_persistent_plus_same_situational"]["v5"]["wB_now"]["seats"] > 0.69 and c["e_persistent_plus_same_situational"]["v6"]["wB_now"]["seats"] < 0.64,
        "counterexample_f_v5_multiplies_twice": c["f_unknown_persistence_twice"]["v5"]["wB_now"]["seats"] > 0.69 and c["f_unknown_persistence_twice"]["v6"]["wB_now"]["seats"] < 0.64,
        "counterexample_l_one_utterance_two_evidence": c["l_one_utterance_two_identical_evidence"]["v5"]["wB_now"]["seats"] > 0.69 and c["l_one_utterance_two_identical_evidence"]["v6"]["wB_now"]["seats"] < 0.64,
        "this_turn_applies_then_expires": c["g_situational_once"]["v6"]["wB_now"]["seats"] > 0.63 and c["g_situational_once"]["v6"]["wB_next"]["seats"] == 0.5 and c["g_situational_once"]["v6"]["situational_applied_next"] == 0,
        "opposite_without_change_marker_unchanged_and_flagged": c["h_persistent_and_opposite_situational"]["v5"]["wB_now"] == c["h_persistent_and_opposite_situational"]["v6"]["wB_now"]
        and bool(c["h_persistent_and_opposite_situational"]["v6"]["conflicts"]),
        "change_marker_supersedes_same_turn": c["i_situational_changed_same_turn"]["v5"]["wB_now"]["seats"] == 0.5 and c["i_situational_changed_same_turn"]["v6"]["wB_now"]["seats"] < 0.37,
        "persistent_change_unchanged": c["j_persistent_changed"]["v5"]["wB_now"] == c["j_persistent_changed"]["v6"]["wB_now"],
        "withdrawal_unchanged": c["k_persistent_then_wish_withdrawn"]["v5"]["wB_now"] == c["k_persistent_then_wish_withdrawn"]["v6"]["wB_now"],
        "E_weights_not_affected_by_duplicates": c["d_situational_twice_same_turn"]["v5"]["wE_now"] == c["d_situational_twice_same_turn"]["v6"]["wE_now"],
        "other_person_never_changed": all(r["other_person_unchanged"] for r in c.values())}
    out["checks"]["all_ok"] = all(out["checks"].values())
    out["not_changed_and_reported"] = ("変更の印のない逆向き（継続的な比較と逆のその場の優先。h）は、v5 と同じく両方を掛けて打ち消す（その巡 0.5／0.5、次の巡は継続的な比較だけ）。"
                                       "その巡だけ新しい優先を採るか、確認待ちにするかは尤度の扱いに関わるので変えず、印（conflicts）を残した。相談事項")
    jdump(SUP / "local" / "1_situational_duplicates.json", out)
    return out


# ==================================================================================== ② 条件つきの複数範囲
T2 = {"a_each": "催しの日だけ、東と西のそれぞれに座れる場所を増やしてほしいです", "b_either": "催しの日だけ、東か西のどちらかに座れる場所を増やしてほしいです",
      "c_single": "催しの日だけ、東に座れる場所を増やしてほしいです", "d_each_no_condition_text": "場合によっては、東と西のそれぞれに座れる場所を増やしてほしいです",
      "e_unconditional_each": "東と西のそれぞれに座れる場所を増やしてほしいです"}


def _w(span, scope, persistence, cond=None):
    return ev3("wish", span, item="seats", scope=scope, direction="+", persistence=persistence, condition_text=cond)


CASES2 = {"a_each": _w(T2["a_each"], sc3("multi", ["東", "西"], "each"), "conditional", "催しの日だけ"),
          "b_either": _w(T2["b_either"], sc3("multi", ["東", "西"], "either"), "conditional", "催しの日だけ"),
          "c_single": _w(T2["c_single"], sc3("label", ["東"]), "conditional", "催しの日だけ"),
          "d_each_no_condition_text": _w(T2["d_each_no_condition_text"], sc3("multi", ["東", "西"], "each"), "conditional", None),
          "e_unconditional_each": _w(T2["e_unconditional_each"], sc3("multi", ["東", "西"], "each"), "persistent", None)}


def check2():
    out = {"context": "L字型・通常形、基準 P001。対象者 PA（有効な希望: 南の芝生・座席）。I′ の出力はモック", "cases": {}}
    for name, e in CASES2.items():
        s = [{"uid": "u1", "person": "PA", "text": T2[name], "out": {"evidence": [copy.deepcopy(e)]}}]
        v5 = apply_seq("LS1", s, RecordStore5, I5)
        v6 = apply_seq("LS1", s, RecordStore6, I6)
        pa5, pa6 = v5["persons"]["PA"], v6["persons"]["PA"]
        out["cases"][name] = {"utterance": T2[name],
                              "v5": {"events": v5["confirm"][0]["events"], "active_wishes": pa5["active_wishes"], "held": pa5["held"], "n_conditional": pa5["n_conditional"], "wB_now": pa5["weights_now"]["B"]},
                              "v6": {"events": v6["confirm"][0]["events"], "active_wishes": pa6["active_wishes"], "held": pa6["held"], "n_conditional": pa6["n_conditional"], "wB_now": pa6["weights_now"]["B"]},
                              "changed_by_fix": pa5["active_wishes"] != pa6["active_wishes"] or pa5["n_conditional"] != pa6["n_conditional"]}
    c = out["cases"]
    base_wishes = ["lawn_area|use:R_lawn_s", "seats|site"]
    out["checks"] = {
        "counterexample_a_v5_makes_unconditional_wishes": "seats|geo:東" in c["a_each"]["v5"]["active_wishes"] and all(e["kind"] == "wish" and e["valid"] == "persistent" for e in c["a_each"]["v5"]["events"]),
        "a_v6_keeps_condition_per_scope": c["a_each"]["v6"]["active_wishes"] == base_wishes and [e["kind"] for e in c["a_each"]["v6"]["events"]] == ["conditional_wish", "conditional_wish"]
        and all((e["condition"] or {}).get("text") == "催しの日だけ" and e["valid"] == "conditional" for e in c["a_each"]["v6"]["events"]),
        "b_v6_holds_logic_and_keeps_condition": c["b_either"]["v6"]["active_wishes"] == base_wishes and c["b_either"]["v6"]["events"][0]["kind"] == "conditional_wish"
        and "scope_logic" in (c["b_either"]["v6"]["events"][0]["unresolved"] or []),
        "b_v5_dropped_condition": c["b_either"]["v5"]["events"][0]["kind"] == "wish" and c["b_either"]["v5"]["events"][0]["valid"] == "persistent",
        "c_single_scope_unchanged": c["c_single"]["v5"]["events"] == c["c_single"]["v6"]["events"] and c["c_single"]["v6"]["events"][0]["kind"] == "conditional_wish",
        "d_missing_condition_text_is_held_not_unconditional": c["d_each_no_condition_text"]["v6"]["active_wishes"] == base_wishes
        and all("condition_text" in (e["unresolved"] or []) for e in c["d_each_no_condition_text"]["v6"]["events"]),
        "e_unconditional_multi_unchanged": c["e_unconditional_each"]["v5"]["events"] == c["e_unconditional_each"]["v6"]["events"] and "seats|geo:東" in c["e_unconditional_each"]["v6"]["active_wishes"],
        "weights_not_changed_by_conditional_in_v6": all(c[k]["v6"]["wB_now"] == {"lawn_area": 0.5, "seats": 0.5} for k in ("a_each", "b_either", "c_single", "d_each_no_condition_text"))}
    out["checks"]["all_ok"] = all(out["checks"].values())
    jdump(SUP / "local" / "2_conditional_multi_scope.json", out)
    return out


# ==================================================================================== ③ 旧案と最新案の反応
def _rx(type_, span, ref, **kw):
    return ev3(type_, span, proposal_ref=ref, persistence="this_proposal", **kw)


T3 = {
    "a_hold_prev_accept_cur": ("前の案は決めかねていましたが、この案は受け入れます", [_rx("hold", "前の案は決めかねていました", PREV), _rx("acceptance", "この案は受け入れます", CUR)]),
    "b_revise_prev_accept_cur": ("前の案には不満がありましたが、今の案でよいです", [_rx("revise_request", "前の案には不満がありました", PREV), _rx("acceptance", "今の案でよいです", CUR)]),
    "c_accept_and_hold_cur": ("この案でよい気もしますが、まだ決めかねています", [_rx("acceptance", "この案でよい気もします", CUR), _rx("hold", "まだ決めかねています", CUR)]),
    "d_accept_and_revise_cur": ("この案でよいですが、どこか直してほしい気もします", [_rx("acceptance", "この案でよいです", CUR), _rx("revise_request", "どこか直してほしい気もします", CUR)]),
    "e_conditional_only": ("ベンチがもう少し東に寄るなら、この案でよいです", [_rx("conditional_acceptance", "ベンチがもう少し東に寄るなら、この案でよいです", CUR, condition_text="ベンチがもう少し東に寄るなら")]),
    "f_accept_prev_only": ("前の案のほうならよかったです", [_rx("acceptance", "前の案のほうならよかったです", PREV)]),
    "g_accept_cur_hold_unknown": ("この案は受け入れます。ただ、あちらの案については保留です", [_rx("acceptance", "この案は受け入れます", CUR), _rx("hold", "あちらの案については保留です", UNK)]),
    "h_accept_unknown": ("あの案ならよいです", [_rx("acceptance", "あの案ならよいです", UNK)]),
    "j_accept_and_existing_wish": ("この案でよいです。座席は増やしたいと思っていました", [_rx("acceptance", "この案でよいです", CUR), ev3("wish", "座席は増やしたい", item="seats", direction="+", persistence="persistent")]),
    "k_accept_and_new_wish": ("この案でよいです。催しに使える広さも増やしたいです", [_rx("acceptance", "この案でよいです", CUR), ev3("wish", "催しに使える広さも増やしたいです", item="event_area", direction="+", persistence="persistent")]),
    "m_accept_cur_conditional_prev": ("前の案は席が増えるならよいと思っていましたが、この案は受け入れます",
                                      [_rx("conditional_acceptance", "前の案は席が増えるならよいと思っていました", PREV, condition_text="席が増えるなら"), _rx("acceptance", "この案は受け入れます", CUR)]),
    "n_hold_prev_only": ("前の案は決めかねていました", [_rx("hold", "前の案は決めかねていました", PREV)]),
}
EXPECT3 = {"a_hold_prev_accept_cur": "accept", "b_revise_prev_accept_cur": "accept", "c_accept_and_hold_cur": "accept_with_request", "d_accept_and_revise_cur": "accept_with_request",
           "e_conditional_only": "conditional_accept", "f_accept_prev_only": "accept_other_proposal", "g_accept_cur_hold_unknown": "reaction_target_unresolved", "h_accept_unknown": "accept_target_unresolved",
           "j_accept_and_existing_wish": "accept", "k_accept_and_new_wish": "accept_with_request", "m_accept_cur_conditional_prev": "accept", "n_hold_prev_only": "reaction_to_other_proposal_only"}
ACC = "この案でよいです"


def _status_pair(ctxkey, person, text, evidence, other_text=ACC, fail=None, no_utterance=False):
    """LS2（基準 P002・前の案 P001）で、対象者の発話を適用し、v5 と v6 の反応の状態と終了判定を比べる。もう一人は受容に固定。"""
    ctx = V5.contexts()[ctxkey]
    cx = ctx["cx"]
    other = [p for p in ctx["persons"] if p != person][0]
    res = {}
    for name, store_cls, interp, status_fn, decide in (("v5", RecordStore5, I5, RX5.person_status, RX5.decide), ("v6", RecordStore6, I6, RX6.person_status6, RX6.decide6)):
        log = EventLog5.from_json(ctx["log_prior"])
        st = store_cls(ctx["persons"], ctx["settings"].get("store"))
        for row in log.rows:
            st.apply_event(row)
        rows_by, cls_by, interp_by = {p: [] for p in ctx["persons"]}, {}, {p: {} for p in ctx["persons"]}
        uo = {"utterance_id": "O1", "person": other, "text": other_text, "base_proposal_id": ctx["base"]}
        ro, _ = log.confirm5(uo, cx["X"].extract(other_text, other, "O1", ctx["base"]), "rules", cx["X"].version, store_cls.version)
        for r in ro:
            cls_by[r["event_id"]] = st.apply_event(r)["class"]
        rows_by[other] = ro
        interp_by[other]["O1"] = log.status_of("O1")
        if not no_utterance:
            u = {"utterance_id": "T1", "person": person, "text": text, "base_proposal_id": ctx["base"]}
            if fail:
                log.fail(u, "iprime_mock", fail)
                rt = []
            else:
                r = interp({"evidence": copy.deepcopy(evidence)}, u, cx["X"], cx["vocab"], cx["order"])
                rt, _ = log.confirm5(u, r["events"], "iprime_mock", I3.IPRIME3_VERSION, store_cls.version, r["validation"])
                for x in rt:
                    cls_by[x["event_id"]] = st.apply_event(x)["class"]
            rows_by[person] = rt
            interp_by[person]["T1"] = log.status_of("T1")
        stt = {p: status_fn(rows_by[p], cls_by, ctx["base"], interp_by[p], bool(interp_by[p])) for p in ctx["persons"]}
        d = decide(ctx["base"], stt)
        res[name] = {"status": stt[person][0], "other_status": stt[other][0], "terminate": d["terminate"], "blocked_by": stt[person][1].get("blocked_by"),
                     "targets": [(e["event"].get("reaction") or e["event"]["kind"], (e["event"].get("target") or {}).get("proposal_id")) for e in rows_by[person] if e["event"]["kind"] in ("acceptance", "plan_reaction")]}
    return res


def check3():
    out = {"context": "L字型・通常形、最新の案 P002・前の案 P001（LS2）。対象者 PA。もう一人（PB）は最新案への受容に固定。I′ の出力はモック", "cases": {}}
    for name, (text, evs) in T3.items():
        r = _status_pair("LS2", "PA", text, evs)
        out["cases"][name] = dict(r, utterance=text, expected_v6=EXPECT3[name], v6_as_expected=r["v6"]["status"] == EXPECT3[name], changed_by_fix=r["v5"]["status"] != r["v6"]["status"] or r["v5"]["terminate"] != r["v6"]["terminate"])
    out["cases"]["i1_no_response"] = dict(_status_pair("LS2", "PA", None, None, no_utterance=True), expected_v6="no_response")
    out["cases"]["i2_technical_failure"] = dict(_status_pair("LS2", "PA", "この案でよいです", None, fail="transport_transient"), expected_v6="technical_failure")
    for k in ("i1_no_response", "i2_technical_failure"):
        out["cases"][k]["v6_as_expected"] = out["cases"][k]["v6"]["status"] == out["cases"][k]["expected_v6"]
        out["cases"][k]["changed_by_fix"] = out["cases"][k]["v5"]["status"] != out["cases"][k]["v6"]["status"]
    both = _status_pair("LS2", "PA", ACC, [_rx("acceptance", ACC, CUR)])
    oth_old = _status_pair("LS2", "PA", ACC, [_rx("acceptance", ACC, CUR)], other_text="まだ決められません")
    out["cases"]["l1_both_accept_latest"] = dict(both, expected_v6="accept", v6_as_expected=both["v6"]["terminate"] is True and both["v6"]["status"] == "accept", changed_by_fix=False)
    out["cases"]["l2_other_holds"] = dict(oth_old, expected_v6="accept", v6_as_expected=oth_old["v6"]["terminate"] is False and oth_old["v6"]["status"] == "accept", changed_by_fix=False)
    c = out["cases"]
    out["checks"] = {
        "all_v6_as_expected": all(r["v6_as_expected"] for r in c.values()),
        "counterexample_a_v5_blocks_acceptance_by_old_hold": c["a_hold_prev_accept_cur"]["v5"]["status"] == "accept_with_request" and c["a_hold_prev_accept_cur"]["v5"]["terminate"] is False
        and c["a_hold_prev_accept_cur"]["v6"]["status"] == "accept" and c["a_hold_prev_accept_cur"]["v6"]["terminate"] is True,
        "counterexample_b_old_revise": c["b_revise_prev_accept_cur"]["v5"]["status"] == "accept_with_request" and c["b_revise_prev_accept_cur"]["v6"]["terminate"] is True,
        "counterexample_m_old_conditional": c["m_accept_cur_conditional_prev"]["v5"]["status"] == "accept_with_request" and c["m_accept_cur_conditional_prev"]["v6"]["terminate"] is True,
        "same_proposal_accept_and_hold_or_revise_never_terminates": not c["c_accept_and_hold_cur"]["v6"]["terminate"] and not c["d_accept_and_revise_cur"]["v6"]["terminate"],
        "conditional_acceptance_never_terminates": not c["e_conditional_only"]["v6"]["terminate"],
        "old_proposal_acceptance_never_terminates": not c["f_accept_prev_only"]["v6"]["terminate"],
        "unresolved_target_never_terminates": not c["g_accept_cur_hold_unknown"]["v6"]["terminate"] and not c["h_accept_unknown"]["v6"]["terminate"],
        "no_response_and_technical_failure_never_terminate": not c["i1_no_response"]["v6"]["terminate"] and not c["i2_technical_failure"]["v6"]["terminate"],
        "restating_existing_wish_does_not_block": c["j_accept_and_existing_wish"]["v6"]["terminate"] is True,
        "new_wish_blocks": not c["k_accept_and_new_wish"]["v6"]["terminate"],
        "all_accept_latest_terminates": c["l1_both_accept_latest"]["v6"]["terminate"] is True, "other_holding_blocks": c["l2_other_holds"]["v6"]["terminate"] is False}
    out["checks"]["all_ok"] = all(out["checks"].values())
    jdump(SUP / "local" / "3_reactions_by_target.json", out)
    return out


# ==================================================================================== 回帰（v5 の経路と同じ選択になること）
def regression():
    envs = V4.V3.env_table()
    saved = V5.load(V4.SUP / "priority" / "priority36_table.json")
    rows = saved["rows"] if isinstance(saved, dict) and "rows" in saved else saved
    out = {"cases": {}}
    cache = {}
    for ukey in ("U0_none", "U1_lawn_first", "U2_seats_first"):
        spec, utts, p1, settings, _ = V4.cond_inputs("LS_normal", ukey, envs)
        rec6 = P6.run_support6(R4.build_support_input4(spec, utts, p1, (), dict(settings, on_missing_events="rules")), cand_cache=cache)
        rec5 = V5.P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=V5.CAND_CACHE)
        r6, r5 = rec6["rounds"][-1], rec5["rounds"][-1]
        out["cases"][ukey] = {"v6": {m: r6["selection"][m]["chosen"] for m in MODES}, "v5": {m: r5["selection"][m]["chosen"] for m in MODES},
                              "candidates": r6["candidates"]["n"], "set_hash": r6["candidates"]["set_hash"], "same_set_as_v5": r6["candidates"]["set_hash"] == r5["candidates"]["set_hash"],
                              "weights_same": all(r6["selection"][m]["weights"] == r5["selection"][m]["weights"] for m in MODES),
                              "F_same": all(abs(r6["selection"][m]["F_chosen"] - r5["selection"][m]["F_chosen"]) < 1e-12 for m in MODES),
                              "physical_same": all(r6["applied_by_mode"][m]["physical_key_after"] == r5["applied_by_mode"][m]["physical_key_after"] for m in MODES),
                              "settings_mismatch": rec6["settings_check"]["n_mismatch"]}
    c = out["cases"]
    out["checks"] = {"selection_same_as_v5": all(v["v6"] == v["v5"] for v in c.values()), "expected_pattern_yyy_yyy_yxx": [c[k]["v6"] for k in c] == [
        {"A": "P002_00128", "B": "P002_00128", "E": "P002_00128"}, {"A": "P002_00128", "B": "P002_00128", "E": "P002_00128"}, {"A": "P002_00128", "B": "P002_00108", "E": "P002_00108"}],
        "candidate_set_340_and_hash": all(v["candidates"] == 340 and v["set_hash"] == "0ac9662d5ea1cd3e" and v["same_set_as_v5"] for v in c.values()),
        "weights_F_physical_same": all(v["weights_same"] and v["F_same"] and v["physical_same"] for v in c.values()), "no_settings_mismatch": all(v["settings_mismatch"] == 0 for v in c.values())}
    out["checks"]["all_ok"] = all(out["checks"].values())
    jdump(SUP / "local" / "4_regression_v5_selection.json", out)
    return out


def local():
    t0 = time.time()
    a, b, c, d = check1(), check2(), check3(), regression()
    summary = {"1_situational_duplicates": a["checks"], "2_conditional_multi_scope": b["checks"], "3_reactions_by_target": c["checks"], "4_regression": d["checks"],
               "changed_by_fix": {"1": sorted(k for k, v in a["cases"].items() if v["changed_by_fix"]), "2": sorted(k for k, v in b["cases"].items() if v["changed_by_fix"]),
                                  "3": sorted(k for k, v in c["cases"].items() if v["changed_by_fix"])},
               "n_checks": sum(len(x["checks"]) - 1 for x in (a, b, c, d)), "all_ok": all(x["checks"]["all_ok"] for x in (a, b, c, d)), "elapsed_sec": round(time.time() - t0, 1)}
    jdump(AUD / "local_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["local"])
    a = ap.parse_args()
    local()
