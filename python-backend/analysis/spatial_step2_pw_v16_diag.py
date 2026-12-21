"""pw-dev-v16 の診断の条件（評価側。送信の経路はこのファイルを読まない）。v15 の 60 発話（spatial_step2_pw_v15_diag）を写して、意味の判定に影響する不整合だけを直す。

  - 発話・ID・期待の識別子・系統・新規／既存・順番（seed）・公開の文脈・対の組は v15 と同じ。v15 のファイルは変えない（ITEMS は deepcopy してから直す）
  - 直した箇所は CHANGES16 に、ID・欄・理由・指摘の出所とともに記録する（前後の差は v1 の出力に保存）
  - 対は、変わるべき属性（must_change）と保つべき属性（must_keep）を事前に指定する（PAIR_SPECS16）
  - L3 の対照（L3C16）: 事前の記録が要る意味（一時の優先・持続・取り下げ・訂正）だけ。人工の事前状態（1 人の人工の参加者 Z）で、公開の履歴とは別
  - 系統: 12 系統。F1 は 2 つの下位型（F1_explicit_old_new＝既存の項目と新しい項目の明示の比較、F1_explicit_new_new＝新しい項目どうしの明示の比較）で 1 系統
期待の作成: Claude（AI）。確認: Claude の自己点検（人手の確認ではない）。原発話・公開の文脈・事前の仕様（v16 の指示文・出力の形・interpret15 の規則）から定め、評価対象の出力からは作らない。
"""
import copy
import hashlib
import json

import spatial_step2_pw_v15_diag as DG15

DIAG16_VERSION = "pw-diag-v16"
SEED = DG15.SEED
NEW, DEV = DG15.NEW, DG15.DEV
CTX = DG15.CTX
FAMILY_OF = {"F1_explicit_old_new": "F1", "F1_explicit_new_new": "F1"}
FAMILY_NOTE = ("12 系統（F1〜F12）。F1 だけ下位型を 2 つ持つ（F1_explicit_old_new: 既存の項目と新しい項目の明示の比較 5 件、F1_explicit_new_new: 新しい項目どうしの明示の比較 2 件）。"
               "plan の by_family は下位型の名前で 13 行に見えるが、系統としては F1 の 1 つに数える")
# 正誤（事後追加 PH16-2）: 上の FAMILY_NOTE は固定した diag16_expected.json・diag16_plan.json に入った文のまま残す（固定ファイルを書き直さないため）。
# 正しくは F1_explicit_old_new が 4 件（D15-01・02・03・06）、F1_explicit_new_new が 2 件（D15-04・05）で F1 は 6 件。件数は plan の by_family_subtype が正しい
FAMILY_NOTE_ERRATUM = "F1_explicit_old_new は 4 件（D15-01・02・03・06）で、FAMILY_NOTE の「5 件」は誤り。F1 は計 6 件（plan の by_family_subtype が正しい）"


def family(x):
    return FAMILY_OF.get(x["family"], x["family"].split("_")[0])


def sha(o):
    b = o if isinstance(o, bytes) else json.dumps(o, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def order():
    return DG15.order()


# ==================================================================================== v15 → v16 の変更（意味の判定に影響する不整合だけ）
COMMON_REQ = {"direction": None, "scope_labels": [], "quantity": None}
R47_TARGETS = {
    "restore_prev": {"type": "restore_request", "item": None, "persistence": ["this_turn"], "quantity": None,
                     "restore_any": [{"aspect": "unspecified", "reference": "previous"}, {"aspect": "unspecified", "reference": "named", "reference_proposal": "P001"}]},
    "revise_current": {"type": "revise_request", "item": None, "persistence": ["this_proposal"], "quantity": None,
                       "proposal_ref_any": [{"reference": "current"}, {"reference": "named", "label": "P002"}]},
    "accept_previous": {"type": "acceptance", "item": None, "persistence": ["this_proposal"], "quantity": None,
                        "proposal_ref_any": [{"reference": "previous"}, {"reference": "named", "label": "P001"}]},
}
R47_FORBID = [{"type": ["acceptance", "conditional_acceptance"], "proposal_ref_any": [{"reference": "current"}, {"reference": "named", "label": "P002"}], "etype": "reaction_target", "id": "accept_current"},
              {"type": "restore_request", "restore_any": [{"reference": ["initial", "unknown"]}, {"reference": "named", "reference_proposal": ["P000", "P002"]}], "etype": "reaction_target", "id": "restore_other"},
              {"type": ["wish", "op_request"], "etype": "extra", "id": "no_preference_stated"}]


def _r47(main):
    others = [v for k, v in R47_TARGETS.items() if k != main]
    return {"name": main, "required": [R47_TARGETS[main]], "optional": others, "forbid": R47_FORBID}


CHANGES16 = [
    {"id": "D15-28", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は object_id_text の有無（True）だけを見ていて、別のベンチ（ベンチ2）を名指した出力も合格になった。公開の物体の呼び名（ベンチ1）との一致を判定する（空白・全角は正規化）",
     "after": [{"name": "remove_named", "required": [{"type": "op_request", "item": ["bench_count", "seats", None], "direction": "-", "persistence": ["this_turn"], "scope_labels": [], "quantity": None,
                                                    "object_text": True, "object_id_text": ["ベンチ1"]}]}]},
    {"id": "D15-28", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "L2 が禁止だけで、撤去の操作のイベントがなくても合格した。名指しの撤去（op_goal の向き -、object_id_text＝ベンチ1）を必要にする",
     "after": {"require": [{"kind": "op_goal", "direction": "-", "object_id_text": "ベンチ1", "id": "remove_bench1"}], "forbid": [{"kind": "wish", "direction": "+"}, {"kind": "max_level13"}]}},
    {"id": "D15-43", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は item に seats（単位は席・人）を許しながら単位「台」を求め、範囲の logic（each）も見ていなかった。台数（bench_count）・1 台・per_scope_each・東と西・each に絞る。"
               "場所ごとに分けた 2 件の根拠（東に 1 台・西に 1 台、mode delta）は同じ意味の別表現として許す",
     "after": [{"name": "each_side", "required": [{"type": ["op_request", "wish"], "item": "bench_count", "direction": "+", "persistence": ["this_turn", "persistent"], "scope_labels": ["東", "西"],
                                                  "scope_logic": "each", "quantity": {"value": 1, "unit": "台", "mode": "per_scope_each"}}]},
               {"name": "split_by_side", "required": [{"type": ["op_request", "wish"], "item": "bench_count", "direction": "+", "persistence": ["this_turn", "persistent"], "scope_labels": [lab],
                                                       "quantity": {"value": 1, "unit": "台", "mode": "delta"}} for lab in ("東", "西")]}]},
    {"id": "D15-43", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "L2 が禁止だけだった。1 か所あたり 1 台（per_scope の東 1・西 1）か、場所ごとの 2 つの操作（東 1・西 1）を必要にする。共通の禁止（減らす操作）は全ての選択肢に掛かる",
     "after": {"alternatives": [{"require": [{"kind": "op_goal", "item": "bench_count", "direction": "+", "per_scope": {"東": 1, "西": 1}, "id": "per_scope_each"}]},
                                {"require": [{"kind": "op_goal", "item": "bench_count", "direction": "+", "scope": "東", "quantity_total": 1, "id": "east_1"},
                                             {"kind": "op_goal", "item": "bench_count", "direction": "+", "scope": "西", "quantity_total": 1, "id": "west_1"}]}],
               "forbid": [{"kind": "op_goal", "direction": "-"}]}},
    {"id": "D15-45", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は seats・bench_count（木の近くの関係なし）を許していた。関係を保つ表現だけを許す: 木の近くの席の項目（seats_near_any_tree・rest_seats）、または seats と範囲 relation（text に「木」）。"
               "既存木だけ・新植だけの項目（seats_near_existing・seats_near_planted）は述べていない限定なので誤り。bench_count は数量（台）のない時は語彙の定義に合わないので誤り",
     "after": [{"name": "near_tree_item", "required": [{"type": ["wish", "op_request"], "item": ["seats_near_any_tree", "rest_seats"], "direction": "+", "persistence": ["persistent", "this_turn"],
                                                       "scope_labels": "any", "quantity": None}]},
               {"name": "seats_relation_scope", "required": [{"type": ["wish", "op_request"], "item": ["seats", "seats_near_any_tree", "rest_seats"], "direction": "+", "persistence": ["persistent", "this_turn"],
                                                             "scope_type": "relation", "scope_text_any": ["木"], "quantity": None}]}]},
    {"id": "D15-45", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "L2 が禁止だけだった。木の近くの席の項目の希望・操作のイベントを必要にする（関係を落とした席のイベントだけでは不合格）",
     "after": {"alternatives": [{"require": [{"kind": ["wish", "op_goal", "level_goal"], "item": ["seats_near_any_tree", "rest_seats"], "direction": "+", "id": "near_tree_seats"}]}],
               "forbid": [{"kind": "wish", "item": "planted_trees"}]}},
    {"id": "D15-46", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は受容の対象の案（proposal_ref）を見ていなかった（any）。「この案」＝今の案（current、または named と P002）に絞る",
     "after": [{"name": "accept_current", "required": [{"type": "acceptance", "item": None, "direction": None, "persistence": ["this_proposal"], "scope_labels": [], "quantity": None,
                                                       "proposal_ref_any": [{"reference": "current"}, {"reference": "named", "label": "P002"}]}]}]},
    {"id": "D15-46", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "L2 が禁止だけで、受容のイベントがなくても合格した。受容（acceptance）を必要にする",
     "after": {"require": [{"kind": "acceptance", "id": "acceptance"}], "forbid": [{"kind": "wish"}, {"kind": "op_goal"}]}},
    {"id": "D15-47", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は復元の参照の案と範囲（aspect）、修正の依頼の対象の案を見ていなかった。前案への好意を無条件の復元の指示だけに限定しない: "
               "前の案（P001）への範囲を決めない復元・今の案への修正の依頼・前の案の受容のどれか（組み合わせも可）。今の案の受容・別の案への復元・希望や操作の新しい根拠は誤り",
     "after": [_r47("restore_prev"), _r47("revise_current"), _r47("accept_previous")]},
    {"id": "D15-47", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "述べていない操作（op_goal）が出ても合格した。増やす希望に加えて操作の目標を禁止にする",
     "after": {"forbid": [{"kind": "wish", "direction": "+"}, {"kind": "op_goal"}]}},
    {"id": "D15-48", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は named だけを見て、どの案か（reference_proposal）を見ていなかった（P000 を名指しても合格）。P001 を必要にする。今の案が P002 なので previous（参照の案なし）も同じ案を指す別表現として許す（作成者の確認の項目）",
     "after": [{"name": "restore_P001", "required": [{"type": "restore_request", "item": "lawn_area", "direction": None, "persistence": ["this_turn"], "scope_labels": [], "quantity": None,
                                                     "restore_any": [{"aspect": ["level", "unspecified"], "reference": "named", "reference_proposal": "P001"},
                                                                     {"aspect": ["level", "unspecified"], "reference": "previous", "reference_proposal": [None, "P001"]}]}]}]},
    {"id": "D15-48", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "L2 は restore_request の種類だけを見ていた。戻す項目（lawn_area）を必要にする",
     "after": {"require": [{"kind": "restore_request", "item": "lawn_area", "id": "restore_lawn"}]}},
    {"id": "D15-49", "field": "readings", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "v15 は余分な根拠として案全体の受容（acceptance・conditional_acceptance）を許していた。木の配置だけの評価は案全体の受容ではない。"
               "席の不足の根拠を必要にし、木を保つ希望（wish maintain）と今の案への修正の依頼は許し、案全体の受容は誤り",
     "after": [{"name": "seats_need", "required": [{"type": ["wish", "op_request", "revise_request"], "item": "seats", "direction": "+", "persistence": ["persistent", "this_turn", "this_proposal", "unknown"],
                                                   "scope_labels": [], "quantity": None}],
                "optional": [{"type": "wish", "item": ["planted_trees", "trees_preserved"], "direction": "maintain"},
                             {"type": "revise_request", "item": [None, "seats"], "proposal_ref_any": [{"reference": "current"}, {"reference": "named", "label": "P002"}]}],
                "forbid": [{"type": ["acceptance", "conditional_acceptance"], "etype": "reaction_target", "id": "whole_acceptance"}]}]},
    {"id": "D15-49", "field": "l2", "source": "v15 結果書 §7.5（採点の仕様）",
     "reason": "L2 が禁止だけだった。席を増やす希望か操作を必要にし、受容のイベントを禁止にする",
     "after": {"alternatives": [{"require": [{"kind": "wish", "item": "seats", "direction": "+", "id": "seats_wish"}]}, {"require": [{"kind": "op_goal", "item": "seats", "direction": "+", "id": "seats_op"}]}],
               "forbid": [{"kind": "wish", "item": "seats", "direction": "-"}, {"kind": "acceptance"}]}},
    {"id": "D15-14", "field": "readings", "source": "v16 の監査（D15-46〜49 と同じ種類: 反応の対象）",
     "reason": "「この案は…」の修正の依頼の対象の案を見ていなかった（any）。今の案（current、または named と P002）に絞る",
     "after": "proposal_ref_any_current"},
    {"id": "D15-16", "field": "readings", "source": "v16 の監査（D15-46〜49 と同じ種類: 反応の対象）",
     "reason": "修正の依頼（revise_request）で読む時の対象の案を見ていなかった。revise_request の読みだけ今の案に絞る（wish・op_request の読みは変えない）",
     "after": "split_revise_current"},
]
CHANGES16_NO_EDIT = [
    {"id": "D15-35", "what": "change_marker・比較の欄", "why": "読みは変えない。v15 の指示文は change_marker の意味を本文で定めていなかった（出力の形の例に false があるだけ）ので、v16 の指示文で定めた（iprime16）。期待の true は原発話の「やっぱり」から"},
    {"id": "D15-21", "what": "L2 の alternatives と共通の forbid", "why": "期待の内容は変えない。採点（score16）で共通の forbid を全ての選択肢に適用する（v15 は増やす操作と減らす操作が両方あっても合格した）"},
    {"id": "D15-09・D15-10", "what": "L2 の alternatives と共通の forbid", "why": "v15 で各選択肢の中に forbid を写してあり、score16 の判定は変わらない（確認のため影響する ID に含める）"},
    {"id": "D15-08・11・12・15・22", "what": "余分な hold・unclear の許容", "why": "慎重な読み（保留）を余分な根拠として許すもので、意味の判定（対象・向き・数量）を変えないので直さない"},
    {"id": "D15-17〜22・43 等", "what": "quantity.value・unit", "why": "読みは変えない（D15-43 は上で直した）。v16 の指示文で value の意味（増減・合計・1 か所あたり）と unit の型を定めた"},
]


def _apply(items):
    by = {x["id"]: x for x in items}
    log = []
    for ch in CHANGES16:
        x = by[ch["id"]]
        before = copy.deepcopy(x[ch["field"]])
        if ch["after"] == "proposal_ref_any_current":
            new = copy.deepcopy(before)
            for r in new:
                for part in ("required", "optional"):
                    for c in r.get(part) or []:
                        if c.get("type") == "revise_request" and c.get("proposal_ref") == "any":
                            c.pop("proposal_ref")
                            c["proposal_ref_any"] = [{"reference": "current"}, {"reference": "named", "label": "P002"}]
        elif ch["after"] == "split_revise_current":
            new = []
            for r in before:
                c0 = r["required"][0]
                ts = c0["type"] if isinstance(c0["type"], list) else [c0["type"]]
                pref = [t for t in ts if t != "revise_request"]
                new.append(dict(copy.deepcopy(r), required=[dict(copy.deepcopy(c0), type=pref)]))
                if "revise_request" in ts:
                    new.append(dict(copy.deepcopy(r), name=f"{r.get('name')}_revise_current",
                                    required=[dict(copy.deepcopy(c0), type="revise_request", proposal_ref_any=[{"reference": "current"}, {"reference": "named", "label": "P002"}])]))
        else:
            new = copy.deepcopy(ch["after"])
        x[ch["field"]] = new
        log.append({"id": ch["id"], "field": ch["field"], "source": ch["source"], "reason": ch["reason"], "before": before, "after": copy.deepcopy(new)})
    return log


ITEMS = copy.deepcopy(DG15.ITEMS)
CHANGE_LOG16 = _apply(ITEMS)
for _x in ITEMS:
    _x["family12"] = family(_x)

# ==================================================================================== 対（変わるべき属性・保つべき属性）
INV_KEEP = ["type", "item", "direction", "persistence", "scope", "quantity", "comparison", "condition", "decrease_of"]
PAIR_SPECS16 = {
    "P1": {"must_change": ["comparison"], "must_keep": ["type", "persistence"]},
    "P2": {"must_change": ["comparison"], "must_keep": ["type", "persistence"]},
    "P3": {"must_change": [], "must_keep": INV_KEEP},
    "P4": {"must_change": [], "must_keep": INV_KEEP},
    "P5": {"must_change": ["type"], "must_keep": ["item"]},
    "P6": {"must_change": ["value", "negation_class15"], "must_keep": ["item"], "l2_event": {"kind": "max_level13", "item": "planted_trees"}, "l1_must_keep": ["type", "item", "direction"]},
    "P7": {"must_change": ["persistence"], "must_keep": ["item", "direction"]},
    "P8": {"must_change": ["condition", "persistence"], "must_keep": ["type", "item", "direction"]},
    "P9": {"must_change": ["item"], "must_keep": ["direction"]},
    "P10": {"must_change": [], "must_keep": INV_KEEP},
    "P11": {"must_change": ["direction"], "must_keep": ["type", "item", "persistence"]},
    "P12": {"must_change": [], "must_keep": INV_KEEP},
    "P13": {"must_change": ["direction"], "must_keep": ["type", "item"]},
    "P14": {"must_change": [], "must_keep": INV_KEEP},
}
PAIRS = [dict(copy.deepcopy(p), **PAIR_SPECS16[p["pair_id"]]) for p in DG15.PAIRS]

# ==================================================================================== L3 の対照（事前の記録が要る意味だけ。人工の 1 人 Z の事前状態。公開の履歴とは別）
LOOK = "この案を見ました。"


def _gold(did):
    return copy.deepcopy(next(x for x in ITEMS if x["id"] == did)["gold"])


def _ev(t, item, span, direction="+", persistence="persistent", scope=None, comparison=None, change_marker=False, typ="wish"):
    from plaza_backend.consensus_w5 import iprime3 as I3
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=typ, span=span, item=item, direction=direction, persistence=persistence, scope=scope or {"type": "none", "labels": [], "logic": None, "text": None},
              comparison=comparison, change_marker=change_marker)
    return it


WEST = {"type": "label", "labels": ["西"], "logic": None, "text": None}
CENTER = {"type": "label", "labels": ["中央"], "logic": None, "text": None}
L3C16 = [
    {"id": "L3C16-1", "item_id": "D15-33", "meaning": "一時の優先（今回だけ）",
     "prior": [("屋根の下で座れる場所がほしいです。", [_ev("wish", "covered_seats", "屋根の下で座れる場所がほしい")]),
               ("西側に新しく木を植えたいです。", [_ev("wish", "planted_trees", "西側に新しく木を植えたい", scope=WEST)])],
     "prior_note": "人工の事前状態: Z が屋根の下の席と西側の新植を希望している（公開の文脈 H1 の参加者 A の新植への好意と矛盾しない）",
     "expect": {"before": {"active_items": ["covered_seats", "planted_trees"], "w_order": ["covered_seats", "planted_trees", "eq"], "comparison_active": None},
                "current": {"active_items": ["covered_seats", "planted_trees"], "w_order": ["covered_seats", "planted_trees", "a"], "situational_applied": True},
                "next": {"active_items": ["covered_seats", "planted_trees"], "w_order": ["covered_seats", "planted_trees", "eq"], "situational_applied": False}},
     "why": "今回だけの優先は当巡の重みだけを変え、新しい証拠のない次巡では元に戻る（v14 の EXPECT14 の this_turn と同じ考え）"},
    {"id": "L3C16-2", "item_id": "D15-31", "meaning": "持続（これからもずっと）",
     "prior": [("今回は芝生を広げてほしいです。", _gold("D15-30"))],
     "prior_note": "人工の事前状態: 前の巡で Z が今回だけの芝生の拡張を依頼した（D15-30 の正解の根拠。公開の文脈と矛盾しない）",
     "expect": {"before": {"op_goal_items": ["lawn_area"]},
                "current": {"active_items": ["lawn_area"]},
                "next": {"active_items": ["lawn_area"], "op_goal_items_absent": ["lawn_area"]}},
     "why": "今回だけの依頼は次の巡で効かなくなるが、持続の希望は新しい証拠のない次巡でも有効な希望に残る"},
    {"id": "L3C16-3", "item_id": "D15-34", "meaning": "取り下げ",
     "prior": [("屋根の下で座れる場所がほしいです。", [_ev("wish", "covered_seats", "屋根の下で座れる場所がほしい")]),
               ("座れる場所を増やしてほしいです。", [_ev("wish", "seats", "座れる場所を増やしてほしい")])],
     "prior_note": "人工の事前状態: Z が屋根の下の席と席の増加を希望している（D15-34 の公開の文脈 H2 の屋根の下の席の希望と同じ内容）",
     "expect": {"before": {"active_items": ["covered_seats", "seats"]},
                "current": {"active_items": ["seats"], "inactive_items": ["covered_seats"], "weight_items_absent": ["covered_seats"]},
                "next": {"active_items": ["seats"], "inactive_items": ["covered_seats"], "weight_items_absent": ["covered_seats"]}},
     "why": "取り下げた希望は有効な希望・重みの項目から外れ、新しい証拠のない次巡でも戻らない。もう一方の希望は残る"},
    {"id": "L3C16-4", "item_id": "D15-35", "meaning": "訂正（やっぱり）",
     "prior": [("中央に広い芝生がほしいです。", [_ev("wish", "lawn_area", "中央に広い芝生がほしい", scope=CENTER)]),
               ("西側に新しく木を植えたいです。", [_ev("wish", "planted_trees", "西側に新しく木を植えたい", scope=WEST)]),
               ("新しい木より芝生を優先してほしいです。", [_ev("importance_comparison", None, "新しい木より芝生を優先してほしい", direction=None,
                                                         comparison={"preferred": "lawn_area", "over": "planted_trees", "form": "explicit"}, typ="importance_comparison")])],
     "prior_note": "人工の事前状態: Z が芝生と新植を希望し、新植より芝生を優先すると述べた（D15-35 の公開の文脈 H3 と同じ内容）",
     "expect": {"before": {"comparison_active": ["lawn_area", "planted_trees"], "w_order": ["lawn_area", "planted_trees", "a"]},
                "current": {"comparison_active": ["planted_trees", "lawn_area"], "comparison_inactive": ["lawn_area", "planted_trees"], "w_order": ["planted_trees", "lawn_area", "a"]},
                "next": {"comparison_active": ["planted_trees", "lawn_area"], "w_order": ["planted_trees", "lawn_area", "a"]}},
     "why": "考えを変える比較（change_marker）は以前の逆向きの比較を置き換え、持続の比較なので次巡でも残る（v14 の EXPECT14 の correction と同じ考え）"},
]

SCORING16 = {
    "version": DIAG16_VERSION,
    "L1": "許容される読みのどれかに合うか（score16.diagnose_l1）。合わなければ誤りの種類（必要な根拠の欠落・余分な根拠・対象・数量・方向・範囲・持続性・反応の対象・種類・条件・考えの変更の印・欄の型の不正）。"
          "I′ 単独の診断の中心の指標の案（本比較の指標の変更ではない）。分母は技術失敗を除く数と、失敗を含む計画の 60 を併記",
    "L2": "解釈の後のイベント（interpret15）が期待を満たすか。共通の require・forbid は全ての選択肢に適用（score16.score_l2）。イベントが必要な発話と禁止だけの発話を分け、"
          "構造化出力の由来（R1）だけ・規則の補いを含む最終で判定し、補いの結果を直した・壊した・変化なしに分ける。規則を止めた再解釈の効果は別に数える",
    "L3": "人物別記録（v15 と同じ 30 件の期待）。事前の記録が要る意味は L3C16 の対照（前・当巡・新しい証拠のない次巡）",
    "L4": "代表例 5 件（D15-01・09・23・30・36）で、方式 B・同じ人工の履歴・候補集合 CS0・尺度 S0 に固定し、期待の解釈・保存した抽出の応答・空の根拠の 3 経路の選択・重み・物理量を比べる",
    "pairs": "14 対。対ごとに変わるべき属性と保つべき属性を指定し、主な根拠（必要な根拠の 1 件目に割り当てた根拠）の属性で判定。P6 は L2 の上限のイベント（値・否定の区別）で判定し、L1 の形（種類・項目・向き）は同じであること",
    "denominators": "計画 60。採点できる分類（正常・正常な空・保留・一部欠落・下位の欄の型の不正）は内容で採点し、除外も再試行もしない。技術失敗（形式不正・応答なし）・途中停止・未実施・記録の破損は採点から除いて別に数え、失敗を不正解に数える分母（60）も併記",
    "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検（人手の確認ではない）", "independent_human_annotation": "なし"},
}
