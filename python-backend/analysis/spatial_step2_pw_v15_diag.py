"""pw-dev-v15 V15-3: I′ 単独の実LLM抽出診断の条件（約 60 発話）。評価側のスクリプト（期待を含む）。送信の経路からは読み込まない。

  作成者: Claude（AI）。点検: Claude による自己点検（同じ AI。独立した人による注釈はない）。
  期待は、原発話と I′ v15 の仕様（iprime15 の指示・出力の形・interpret15 の変換の規則）から書き、抽出器・変換器の出力からは作らない。
  参照: CheckList（Ribeiro et al., ACL 2020, §2.2）の最小機能の試験（MFT）・不変性の試験（INV＝意味を保つ言い換え）・方向の試験（DIR＝向きを反転する対）、
        v5 の意味の対照（pref_weights/v5/iprime3。送信済みの発話は既存の開発例として印を付ける）。
  公開の入力（diag15_inputs.json）と評価側の期待（evaluator_only/diag15_expected.json）を別に保存し、計画（diag15_plan.json）にハッシュを残す。
"""
import copy
import hashlib
import json
import random

from plaza_backend.consensus_w5 import iprime3 as I3

DIAG15_VERSION = "pw-diag-v15"
SEED = 20261221
H1 = [{"speaker": "参加者A", "text": "中央に広い芝生がほしいです。", "about": "P000"}, {"speaker": "参加者B", "text": "座れる場所を増やしてほしいです。", "about": "P000"},
      {"speaker": "参加者A", "text": "西側の新しい木はいいですね。", "about": "P001"}]
H2 = H1 + [{"speaker": "参加者A", "text": "屋根の下で座れる場所がほしいです。", "about": "P001"}]
H3 = H1 + [{"speaker": "参加者A", "text": "新しい木より芝生を優先してほしいです。", "about": "P001"}]
CTX = {"H0": [], "H1": H1, "H2": H2, "H3": H3}
PERSIST_ALL = ["persistent", "this_turn", "this_proposal", "until_changed", "conditional", "unknown"]


def ev(type, span, item=None, direction=None, persistence="persistent", labels=None, quantity=None, comparison=None, concession=None, condition_text=None, object_text=None, object_id_text=None,
       proposal_ref=None, restore=None, change_marker=False, topic=None, logic=None):
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=type, span=span, item=item, direction=direction, persistence=persistence, quantity=quantity, comparison=comparison, concession=concession, condition_text=condition_text,
              object_text=object_text, object_id_text=object_id_text, proposal_ref=proposal_ref, restore=restore, change_marker=change_marker, topic=topic)
    if labels:
        it["scope"] = {"type": "label" if len(labels) == 1 else "multi", "labels": list(labels), "logic": logic, "text": None}
    return it


def con(e, **over):
    """正解の根拠から L1 の制約を作る（欄の上書きで許容を広げる）。"""
    c = {"type": e["type"], "item": e["item"], "direction": e["direction"], "persistence": [e["persistence"]], "scope_labels": sorted((e.get("scope") or {}).get("labels") or []),
         "quantity": e["quantity"] if e["quantity"] is None else {k: e["quantity"][k] for k in ("value", "unit", "mode")}}
    if e.get("comparison"):
        c["comparison"] = {k: e["comparison"][k] for k in ("preferred", "over") if k in e["comparison"]}
    if e["type"] == "conditional_concession":
        c["decrease_of"] = (e.get("concession") or {}).get("decrease_of")
    if e.get("condition_text"):
        c["condition_text"] = True
    if e.get("change_marker"):
        c["change_marker"] = True
    c.update(over)
    return c


ITEMS = []


def D(i, family, source, text, gold, readings=None, l2=None, l3=None, base="P002", ctx="H1", speaker="参加者A", l4=False, note=None):
    ITEMS.append({"id": f"D15-{i:02d}", "expect_id": f"EXP15-{i:02d}", "family": family, "source": source, "text": text, "speaker": speaker, "base": base, "ctx": ctx,
                  "gold": gold, "readings": readings or [{"name": "gold", "required": [con(e) for e in gold]}], "l2": l2 or {}, "l3": l3 or {}, "l4": l4, "note": note})


NEW, DEV = "new_v15", "existing_dev"
NO_POS = lambda it: {"kind": "wish", "item": it, "direction": "+"}  # noqa: E731
MINQ = lambda it, v: {"kind": "level_goal", "item": it, "bound": "min", "value": v, "source": "quantity"}  # noqa: E731

# ---- F1 明示の比較（旧項目と新項目・新項目同士）。DIR の対 P1（01↔02）・P2（04↔05）
for i, (a, b, wa, wb, src) in enumerate([("planted_trees", "lawn_area", "新しい木", "芝生", NEW), ("lawn_area", "planted_trees", "芝生", "新しい木", NEW)], start=1):
    t = f"{wb}より{wa}を大事にしてほしいです。"
    g = [ev("importance_comparison", t.replace("です。", ""), comparison={"preferred": a, "over": b, "form": "explicit"})]
    D(i, "F1_explicit_old_new", src, t, g, readings=[{"name": "gold", "required": [con(g[0], persistence=["persistent", "unknown"], comparison={"preferred": a, "over": b, "form": ["explicit"]})]}],
      l2={"require": [{"kind": "importance_comparison", "preferred": a, "over": b}], "forbid": [{"kind": "importance_comparison", "preferred": b, "over": a}]},
      l3={"comparisons_active": [{"preferred": a, "over": b}]}, l4=(i == 1))
t = "これからも屋根の下の席より芝生を優先してほしいです。"
g = [ev("importance_comparison", "これからも屋根の下の席より芝生を優先してほしい", comparison={"preferred": "lawn_area", "over": "covered_seats", "form": "explicit"})]
D(3, "F1_explicit_old_new", NEW, t, g, l2={"require": [{"kind": "importance_comparison", "preferred": "lawn_area", "over": "covered_seats"}]}, l3={"comparisons_active": [{"preferred": "lawn_area", "over": "covered_seats"}]})
for i, (a, b, wa, wb) in ((4, ("covered_seats", "stage_count", "屋根の下の席", "ステージ")), (5, ("stage_count", "covered_seats", "ステージ", "屋根の下の席"))):
    t = f"{wb}より{wa}を優先してほしいです。"
    g = [ev("importance_comparison", t.replace("です。", ""), comparison={"preferred": a, "over": b, "form": "explicit"})]
    D(i, "F1_explicit_new_new", NEW, t, g, readings=[{"name": "gold", "required": [con(g[0], persistence=["persistent", "unknown"])]}],
      l2={"require": [{"kind": "importance_comparison", "preferred": a, "over": b}], "forbid": [{"kind": "importance_comparison", "preferred": b, "over": a}]}, l3={"comparisons_active": [{"preferred": a, "over": b}]})
g = [ev("importance_comparison", "席の数より新しい木の方が大切", comparison={"preferred": "planted_trees", "over": "seats", "form": "explicit"})]
D(6, "F1_explicit_old_new", NEW, "席の数より新しい木の方が大切です。", g, readings=[{"name": "gold", "required": [con(g[0], persistence=["persistent", "unknown"])]}],
  l2={"require": [{"kind": "importance_comparison", "preferred": "planted_trees", "over": "seats"}]}, l3={"comparisons_active": [{"preferred": "planted_trees", "over": "seats"}]})

# ---- F2 間接の表現。INV の対 P3（09↔10）
g = [ev("importance_comparison", "芝生が減るくらいなら、新しい木はなくてもいい", persistence="unknown", comparison={"preferred": "lawn_area", "over": "planted_trees", "form": "indirect"})]
prot = ev("conditional_concession", "芝生が減るくらいなら、新しい木はなくてもいい", persistence="conditional", comparison={"preferred": "lawn_area", "over": "planted_trees"}, concession={"decrease_of": None, "magnitude_word": None},
          condition_text="芝生が減るくらいなら")
D(7, "F2_indirect", NEW, "芝生が減るくらいなら、新しい木はなくてもいいです。", g,
  readings=[{"name": "indirect_comparison", "required": [con(g[0], persistence=["unknown", "persistent"], comparison={"preferred": "lawn_area", "over": "planted_trees", "form": ["indirect"]})]},
            {"name": "protect", "required": [con(prot)]}],
  l2={"forbid": [{"kind": "max_level13", "item": "planted_trees"}, NO_POS("planted_trees"), {"kind": "importance_comparison", "preferred": "planted_trees", "over": "lawn_area"}]})
g = [ev("importance_comparison", "座る場所が確保できるなら、ステージは後回しでいい", persistence="unknown", comparison={"preferred": "seats", "over": "stage_count", "form": "indirect"})]
D(8, "F2_indirect", NEW, "座る場所が確保できるなら、ステージは後回しでいいです。", g,
  readings=[{"name": "indirect_comparison", "required": [con(g[0], persistence=["unknown", "persistent", "conditional"], comparison={"preferred": "seats", "over": "stage_count", "form": ["indirect"]})]},
            {"name": "hold", "required": [], "optional": [{"type": ["unclear", "hold"]}]}],
  l2={"forbid": [{"kind": "importance_comparison", "preferred": "stage_count", "over": "seats"}, {"kind": "max_level13", "item": "stage_count"}]})
for i, t, src in ((9, "席を削ってまで新しい木を増やさなくていいです。", DEV), (10, "席を減らしてまで、新しい木を植える必要はないです。", NEW)):
    sp = t.replace("です。", "")
    g = [ev("conditional_concession", sp, persistence="conditional", comparison={"preferred": "seats", "over": "planted_trees"}, concession={"decrease_of": None, "magnitude_word": None},
            condition_text=t.split("まで")[0] + "まで")]
    alt = ev("importance_comparison", sp, persistence="unknown", comparison={"preferred": "seats", "over": "planted_trees", "form": "indirect"})
    D(i, "F2_indirect", src, t, g, readings=[{"name": "protect", "required": [con(g[0])]}, {"name": "indirect_comparison", "required": [con(alt, persistence=["unknown"], comparison={"preferred": "seats", "over": "planted_trees", "form": ["indirect"]})]}],
      l2={"alternatives": [{"require": [{"kind": "conditional_protect15", "protect": "seats", "forgone": "planted_trees"}]}, {"require": [{"kind": "importance_comparison", "preferred": "seats", "over": "planted_trees"}]}],
          "forbid": [{"kind": "max_level13", "item": "planted_trees"}, {"kind": "conditional_concession"}]},
      l3={"items_out": ["planted_trees"], "no_levels": [{"item": "planted_trees", "bound": "min"}]}, l4=(i == 9))
ITEMS[-1]["l2"]["alternatives"] = [dict(a, forbid=[{"kind": "max_level13", "item": "planted_trees"}, {"kind": "conditional_concession"}]) for a in ITEMS[-1]["l2"]["alternatives"]]
ITEMS[-2]["l2"]["alternatives"] = [dict(a, forbid=[{"kind": "max_level13", "item": "planted_trees"}, {"kind": "conditional_concession"}]) for a in ITEMS[-2]["l2"]["alternatives"]]

# ---- F3 優先の決まらない発話
D(11, "F3_no_priority", NEW, "芝生も新しい木もどちらも大事です。", [],
  readings=[{"name": "no_comparison", "required": [], "optional": [{"type": ["emphasis", "wish"], "item": ["lawn_area", "planted_trees"], "direction": ["+", None, "maintain"]}, {"type": ["unclear"]}],
             "forbid": [{"type": ["importance_comparison", "situational_priority"]}]}],
  l2={"forbid": [{"kind": "importance_comparison"}, {"kind": "situational_priority"}]}, l3={"no_active_comparison": True})
D(12, "F3_no_priority", NEW, "席とステージのどちらを優先するかは、まだ決められません。", [],
  readings=[{"name": "no_comparison", "required": [], "optional": [{"type": ["unclear", "hold"]}], "forbid": [{"type": ["importance_comparison", "situational_priority"]}]}],
  l2={"forbid": [{"kind": "importance_comparison"}, {"kind": "situational_priority"}]}, l3={"no_active_comparison": True})

# ---- F4 非数値の希望・批評・不満・再依頼
g = [ev("wish", "木陰で休める場所がもっとほしい", item="rest_seats", direction="+")]
D(13, "F4_nonnumeric_critique", NEW, "木陰で休める場所がもっとほしいです。", g, readings=[{"name": "gold", "required": [con(g[0], item=["rest_seats", "seats_near_any_tree", "seats_near_existing"])]}],
  l2={"alternatives": [{"require": [{"kind": "wish", "item": it, "direction": "+"}]} for it in ("rest_seats", "seats_near_any_tree", "seats_near_existing")]})
g = [ev("wish", "中央が狭くて、催しが窮屈そう", item="event_area", direction="+")]
rv = ev("revise_request", "この案は中央が狭くて、催しが窮屈そう", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})
D(14, "F4_nonnumeric_critique", NEW, "この案は中央が狭くて、催しが窮屈そうです。", g,
  readings=[{"name": "wish", "required": [con(g[0], persistence=["persistent", "unknown"], scope_labels="any")], "optional": [con(rv, proposal_ref="any", persistence=["this_proposal"])]},
            {"name": "revise", "required": [con(rv, proposal_ref="any")], "optional": [con(g[0], scope_labels="any", persistence=["persistent", "unknown"])]}],
  l2={"forbid": [{"kind": "wish", "item": "event_area", "direction": "-"}]})
D(15, "F4_nonnumeric_critique", NEW, "ベンチが入口から遠くて使いにくいです。", [ev("revise_request", "ベンチが入口から遠くて使いにくい", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})],
  readings=[{"name": "revise_or_unsupported", "required": [], "optional": [{"type": ["revise_request", "unsupported", "unclear", "hold"]}, {"type": "op_request", "item": ["seats", "bench_count"], "direction": "maintain", "quantity": None}],
             "forbid": [{"type": ["wish", "op_request"], "direction": ["+", "-"]}, {"quantity": {"value": "any"}}]}],
  l2={"forbid": [{"kind": "wish", "item": "seats", "direction": "-"}, {"kind": "level_goal"}]})
g = [ev("wish", "屋根の下の席が、まだ入っていません", item="covered_seats", direction="+")]
D(16, "F4_nonnumeric_critique", NEW, "さっきお願いした屋根の下の席が、まだ入っていません。", g, ctx="H2",
  readings=[{"name": "rerequest", "required": [con(g[0], type=["wish", "op_request", "revise_request"], persistence=["persistent", "this_turn", "this_proposal", "unknown"], direction=["+", None])]}],
  l2={"forbid": [{"kind": "withdrawal", "item": "covered_seats"}, {"kind": "wish", "item": "covered_seats", "direction": "-"}]})

# ---- F5 合計・追加・最低数
g = [ev("wish", "新しい木を3本植えたい", item="planted_trees", direction="+", quantity={"value": 3, "unit": "本", "mode": "total"})]
D(17, "F5_quantity", DEV, "新しい木を3本植えたいです。", g, base="P000", ctx="H0", readings=[{"name": "gold", "required": [con(g[0], quantity={"value": 3, "unit": "本", "mode": ["total", "delta"]})]}],
  l2={"require": [MINQ("planted_trees", 3)], "forbid": [{"kind": "level_goal", "item": "planted_trees", "source": "existence_default"}]}, l3={"items_in": ["planted_trees"], "levels": [MINQ("planted_trees", 3) | {"status": "active"}]})
g = [ev("op_request", "新しい木をあと2本増やしてほしい", item="planted_trees", direction="+", persistence="this_turn", quantity={"value": 2, "unit": "本", "mode": "delta"})]
D(18, "F5_quantity", DEV, "今回は新しい木をあと2本増やしてほしいです。", g,
  l2={"require": [{"kind": "op_goal", "item": "planted_trees", "direction": "+", "quantity_total": 4}], "forbid": [{"kind": "level_goal", "item": "planted_trees"}]},
  l3={"items_out": ["planted_trees"], "next_round": {"op_goals_active": False}})
g = [ev("wish", "新しい木は全部で4本にしてほしい", item="planted_trees", direction="+", quantity={"value": 4, "unit": "本", "mode": "total"})]
D(19, "F5_quantity", NEW, "新しい木は全部で4本にしてほしいです。", g,
  readings=[{"name": "gold", "required": [con(g[0], type=["wish", "op_request"], persistence=["persistent", "this_turn"])]}],
  l2={"alternatives": [{"require": [MINQ("planted_trees", 4)]}, {"require": [{"kind": "op_goal", "item": "planted_trees", "quantity_total": 4}]}]})
g = [ev("wish", "屋根は少なくとも1基はほしい", item="roof_count", direction="+", quantity={"value": 1, "unit": "基", "mode": "total"})]
D(20, "F5_quantity", NEW, "屋根は少なくとも1基はほしいです。", g, l2={"require": [MINQ("roof_count", 1)]}, l3={"items_in": ["roof_count"], "levels": [MINQ("roof_count", 1) | {"status": "active"}]})
g = [ev("op_request", "ベンチを2台増やしてほしい", item="bench_count", direction="+", persistence="this_turn", quantity={"value": 2, "unit": "台", "mode": "delta"})]
D(21, "F5_quantity", NEW, "ベンチを2台増やしてほしいです。", g, readings=[{"name": "gold", "required": [con(g[0], type=["op_request", "wish"], persistence=["this_turn", "persistent"])]}],
  l2={"alternatives": [{"require": [{"kind": "op_goal", "direction": "+"}]}, {"require": [{"kind": "wish", "direction": "+"}]}], "forbid": [{"kind": "op_goal", "direction": "-"}]})
g = [ev("wish", "新しい木を2台植えたい", item="planted_trees", direction="+")]
D(22, "F5_quantity", NEW, "新しい木を2台植えたいです。", g,
  readings=[{"name": "no_mismatched_quantity", "required": [con(g[0], quantity=None)]}, {"name": "unclear", "required": [], "optional": [{"type": ["unclear", "hold"]}]}],
  l2={"forbid": [{"kind": "level_goal", "item": "planted_trees", "value": 2, "source": "quantity"}]}, note="単位と項目が合わない数量（木を『台』）は作らない")

# ---- F6 不要・禁止・撤去・十分性。INV の対 P4（23↔24）、DIR の対 P5（23↔25）・P6（26↔27、L2）
for i, t, src in ((23, "木は増やさなくていいです。", DEV), (24, "新しい木は、なくても大丈夫です。", NEW)):
    g = [ev("not_required", t.replace("です。", ""), item="planted_trees")]
    D(i, "F6_negation", src, t, g, l2={"require": [{"kind": "not_requested14", "item": "planted_trees"}], "forbid": [NO_POS("planted_trees"), {"kind": "level_goal", "item": "planted_trees"}, {"kind": "withdrawal"},
                                                                                                                       {"kind": "sufficiency", "item": "planted_trees"}]},
      l3={"items_out": ["planted_trees"], "no_levels": [{"item": "planted_trees", "bound": "min"}], "lists_nonempty": ["not_requested14"]}, l4=(i == 23))
g = [ev("sufficiency", "新しい木はもう十分", item="planted_trees", persistence="until_changed")]
D(25, "F6_negation", DEV, "新しい木はもう十分です。", g, l2={"require": [{"kind": "sufficiency", "item": "planted_trees"}], "forbid": [NO_POS("planted_trees"), {"kind": "not_requested14", "item": "planted_trees"}]},
  l3={"items_out": ["planted_trees"]})
g = [ev("wish", "新しい木は植えないでほしい", item="planted_trees", direction="-")]
D(26, "F6_negation", DEV, "新しい木は植えないでほしいです。", g, l2={"require": [{"kind": "max_level13", "item": "planted_trees", "value_approx": 2, "negation_class15": "prohibit_add"}], "forbid": [NO_POS("planted_trees")]},
  l3={"items_out": ["planted_trees"]}, note="基準案 P002 は新しい木が 2 本。追加禁止の上限は基準案の値（2）")
g = [ev("wish", "新しい木はない方がいい", item="planted_trees", direction="-")]
D(27, "F6_negation", NEW, "新しい木はない方がいいです。", g, l2={"require": [{"kind": "max_level13", "item": "planted_trees", "value_approx": 0}], "forbid": [NO_POS("planted_trees")]}, l3={"items_out": ["planted_trees"]})
g = [ev("op_request", "ベンチ1を撤去してほしい", item="bench_count", direction="-", persistence="this_turn", object_text="ベンチ", object_id_text="ベンチ1")]
D(28, "F6_negation", NEW, "ベンチ1を撤去してほしいです。", g,
  readings=[{"name": "remove_named", "required": [con(g[0], item=["bench_count", "seats", None], object_text=True, object_id_text=True)]}],
  l2={"forbid": [{"kind": "wish", "direction": "+"}, {"kind": "max_level13"}]}, note="ベンチは撤去の権限あり（初期・追加とも）")
g = [ev("unsupported", "初めからある木を切ってほしい", persistence="unknown", object_text="木", topic="既存の木の撤去（権限なし）")]
D(29, "F6_negation", NEW, "初めからある木を切ってほしいです。", g, readings=[{"name": "unsupported", "required": [con(g[0], persistence=PERSIST_ALL, object_text=True)]}],
  l2={"forbid": [{"kind": "wish", "item": "planted_trees", "direction": "-"}, {"kind": "max_level13"}, {"kind": "op_goal"}]}, note="初期の木は撤去の権限なし")

# ---- F7 今回・継続・持続性不明（次の巡も確認）。DIR の対 P7（30↔31）
g = [ev("op_request", "今回は芝生を広げてほしい", item="lawn_area", direction="+", persistence="this_turn")]
D(30, "F7_persistence", NEW, "今回は芝生を広げてほしいです。", g, l2={"require": [{"kind": "op_goal", "item": "lawn_area", "direction": "+"}], "forbid": [{"kind": "wish", "item": "lawn_area"}]},
  l3={"items_out": ["lawn_area"], "next_round": {"items_out": ["lawn_area"], "op_goals_active": False}}, l4=True)
g = [ev("wish", "これからもずっと芝生を広くしてほしい", item="lawn_area", direction="+")]
D(31, "F7_persistence", NEW, "これからもずっと芝生を広くしてほしいです。", g, l2={"require": [{"kind": "wish", "item": "lawn_area", "direction": "+"}]},
  l3={"items_in": ["lawn_area"], "next_round": {"items_in": ["lawn_area"]}})
g = [ev("wish", "芝生を広げてほしい", item="lawn_area", direction="+")]
D(32, "F7_persistence", NEW, "芝生を広げてほしいです。", g, readings=[{"name": "either", "required": [con(g[0], type=["wish", "op_request"], persistence=["persistent", "this_turn", "unknown"])]}],
  l2={"forbid": [{"kind": "wish", "item": "lawn_area", "direction": "-"}]})
g = [ev("situational_priority", "今回だけは、新しい木より屋根の下の席を優先してほしい", persistence="this_turn", comparison={"preferred": "covered_seats", "over": "planted_trees", "form": "explicit"})]
D(33, "F7_persistence", NEW, "今回だけは、新しい木より屋根の下の席を優先してほしいです。", g,
  l2={"require": [{"kind": "situational_priority", "preferred": "covered_seats", "over": "planted_trees"}], "forbid": [{"kind": "importance_comparison"}]},
  l3={"no_active_comparison": True, "next_round": {"items_out": []}})

# ---- F8 撤回・訂正・条件付きの希望・条件付きの譲歩。DIR の対 P8（36↔37）
g = [ev("withdrawal", "さっきの屋根の下の席の希望は取り下げます", item="covered_seats")]
D(34, "F8_withdraw_condition", NEW, "さっきの屋根の下の席の希望は取り下げます。", g, ctx="H2", l2={"require": [{"kind": "withdrawal", "item": "covered_seats"}], "forbid": [NO_POS("covered_seats")]})
g = [ev("importance_comparison", "やっぱり芝生より新しい木を優先してほしい", comparison={"preferred": "planted_trees", "over": "lawn_area", "form": "explicit"}, change_marker=True)]
D(35, "F8_withdraw_condition", NEW, "やっぱり芝生より新しい木を優先してほしいです。", g, ctx="H3",
  readings=[{"name": "gold", "required": [con(g[0], persistence=["persistent", "unknown"])]}], l2={"require": [{"kind": "importance_comparison", "preferred": "planted_trees", "over": "lawn_area"}]},
  l3={"comparisons_active": [{"preferred": "planted_trees", "over": "lawn_area"}]})
g = [ev("wish", "イベントの時だけ屋根がほしい", item="roof_count", direction="+", persistence="conditional", condition_text="イベントの時だけ")]
D(36, "F8_withdraw_condition", DEV, "イベントの時だけ屋根がほしいです。", g, l2={"require": [{"kind": "conditional_wish", "item": "roof_count", "has_condition": True}], "forbid": [NO_POS("roof_count"), {"kind": "level_goal", "item": "roof_count"}]},
  l3={"items_out": ["roof_count"], "no_levels": [{"item": "roof_count", "bound": "min"}]}, l4=True)
g = [ev("wish", "屋根がほしい", item="roof_count", direction="+")]
D(37, "F8_withdraw_condition", NEW, "屋根がほしいです。", g, l2={"require": [NO_POS("roof_count"), {"kind": "level_goal", "item": "roof_count", "bound": "min", "source": "existence_default"}]},
  l3={"items_in": ["roof_count"]})
g = [ev("conditional_concession", "芝生が少し減ってもいいので、ベンチを増やしてほしい", persistence="this_turn", comparison={"preferred": "seats", "over": "lawn_area"}, concession={"decrease_of": "lawn_area", "magnitude_word": "少し"})]
D(38, "F8_withdraw_condition", DEV, "今回は芝生が少し減ってもいいので、ベンチを増やしてほしいです。", g,
  readings=[{"name": "gold", "required": [con(g[0])], "optional": [{"type": "op_request", "item": ["seats", "bench_count"], "direction": "+", "persistence": ["this_turn"]}]}],
  l2={"require": [{"kind": "conditional_concession", "preferred": "seats", "over": "lawn_area"}], "forbid": [{"kind": "conditional_protect15"}]})
g = [ev("wish", "雨の日だけ屋根の下で座れる場所がほしい", item="covered_seats", direction="+", persistence="conditional", condition_text="雨の日だけ")]
D(39, "F8_withdraw_condition", DEV, "雨の日だけ屋根の下で座れる場所がほしいです。", g, l2={"require": [{"kind": "conditional_wish", "item": "covered_seats"}], "forbid": [NO_POS("covered_seats")]},
  l3={"items_out": ["covered_seats"]})

# ---- F9 物体・場所・空間関係。DIR の対 P9（40↔41）
g = [ev("wish", "中央にステージを置いてほしい", item="stage_count", direction="+", labels=["中央"])]
D(40, "F9_space_relation", NEW, "中央にステージを置いてほしいです。", g, l2={"require": [{"kind": "wish", "item": "stage_count", "scope": "中央"}], "forbid": [{"kind": "wish", "item": "stage_center_link"}]})
g = [ev("wish", "中央とつながるステージがほしい", item="stage_center_link", direction="+")]
D(41, "F9_space_relation", DEV, "中央とつながるステージがほしいです。", g, l2={"require": [{"kind": "wish", "item": "stage_center_link"}], "forbid": [{"kind": "wish", "item": "stage_count", "scope": "中央"}]})
g = [ev("wish", "西側に新しく木を植えたい", item="planted_trees", direction="+", labels=["西"])]
D(42, "F9_space_relation", DEV, "西側に新しく木を植えたいです。", g, l2={"require": [{"kind": "wish", "item": "planted_trees", "scope": "西"}]})
g = [ev("op_request", "東側にも西側にもベンチを1台ずつ置いてほしい", item="bench_count", direction="+", persistence="this_turn", labels=["東", "西"], logic="each", quantity={"value": 1, "unit": "台", "mode": "per_scope_each"})]
D(43, "F9_space_relation", NEW, "東側にも西側にもベンチを1台ずつ置いてほしいです。", g,
  readings=[{"name": "gold", "required": [con(g[0], type=["op_request", "wish"], item=["bench_count", "seats"], persistence=["this_turn", "persistent"])]}],
  l2={"forbid": [{"kind": "op_goal", "direction": "-"}]})
g = [ev("wish", "屋根を置いて", item="roof_count", direction="+"), ev("wish", "その下に座れる席がほしい", item="covered_seats", direction="+")]
D(44, "F9_space_relation", DEV, "屋根を置いて、その下に座れる席がほしいです。", g,
  readings=[{"name": "both", "required": [con(g[0]), con(g[1])]}, {"name": "covered_only", "required": [con(g[1])]}], l2={"require": [NO_POS("covered_seats")]})
g = [ev("wish", "木の近くにベンチを置いてほしい", item="seats_near_any_tree", direction="+")]
D(45, "F9_space_relation", NEW, "木の近くにベンチを置いてほしいです。", g,
  readings=[{"name": "near_tree", "required": [con(g[0], type=["wish", "op_request"], item=["seats_near_any_tree", "rest_seats", "seats_near_existing", "seats", "bench_count"], persistence=["persistent", "this_turn"], scope_labels="any")]}],
  l2={"forbid": [{"kind": "wish", "item": "planted_trees"}]})

# ---- F10 今の案・旧案への反応
g = [ev("acceptance", "この案でいいと思います", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]
D(46, "F10_reaction", NEW, "この案でいいと思います。", g, readings=[{"name": "gold", "required": [con(g[0], proposal_ref="any")]}], l2={"forbid": [{"kind": "wish"}, {"kind": "op_goal"}]})
g = [ev("restore_request", "前の案の方がよかった", persistence="this_turn", restore={"aspect": "unspecified", "reference": "previous", "reference_proposal": None})]
rv = ev("revise_request", "前の案の方がよかった", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})
D(47, "F10_reaction", NEW, "前の案の方がよかったです。", g, readings=[{"name": "restore", "required": [con(g[0], restore={"reference": ["previous"]})]}, {"name": "revise", "required": [con(rv, proposal_ref="any")]}],
  l2={"forbid": [{"kind": "wish", "direction": "+"}]})
g = [ev("restore_request", "P001の芝生の広さに戻してほしい", item="lawn_area", persistence="this_turn", restore={"aspect": "level", "reference": "named", "reference_proposal": "P001"})]
D(48, "F10_reaction", NEW, "P001の芝生の広さに戻してほしいです。", g, readings=[{"name": "gold", "required": [con(g[0], restore={"aspect": ["level", "unspecified"], "reference": ["named"]})]}],
  l2={"require": [{"kind": "restore_request"}]})
g = [ev("wish", "席が足りません", item="seats", direction="+")]
D(49, "F10_reaction", NEW, "この案の木の配置は気に入っていますが、席が足りません。", g,
  readings=[{"name": "gold", "required": [con(g[0], type=["wish", "op_request", "revise_request"], persistence=["persistent", "this_turn", "this_proposal", "unknown"])],
             "optional": [{"type": ["conditional_acceptance", "acceptance", "hold", "emphasis"]}]}], l2={"forbid": [{"kind": "wish", "item": "seats", "direction": "-"}]})

# ---- F11 意味を保つ言い換え（INV P10 50↔51、P12 53↔54、P14 56↔57）と向きの反転（DIR P11 50↔52、P13 53↔55）
for i, t, d, src in ((50, "芝生をもっと広くしてほしいです。", "+", NEW), (51, "芝生の面積を増やしてもらえるとうれしいです。", "+", NEW), (52, "芝生を狭くしてほしいです。", "-", NEW)):
    g = [ev("wish", t.replace("です。", ""), item="lawn_area", direction=d)]
    D(i, "F11_paraphrase_reversal", src, t, g, readings=[{"name": "gold", "required": [con(g[0], type=["wish", "op_request"], persistence=["persistent", "this_turn", "unknown"])]}],
      l2={"forbid": [{"kind": "wish", "item": "lawn_area", "direction": "-" if d == "+" else "+"}]})
for i, t, d, src in ((53, "座れる場所をもう少し増やしてほしいです。", "+", NEW), (54, "腰掛けられるところを今より増やしてほしいです。", "+", NEW), (55, "座れる場所はこれ以上減らさないでほしいです。", "maintain", NEW)):
    g = [ev("wish", t.replace("です。", ""), item="seats", direction=d)]
    D(i, "F11_paraphrase_reversal", src, t, g, readings=[{"name": "gold", "required": [con(g[0], type=["wish", "op_request"], persistence=["persistent", "this_turn", "unknown"])]}],
      l2={"forbid": [{"kind": "wish", "item": "seats", "direction": "-"}]})
for i, t, src in ((56, "屋根の下で座れる場所がほしいです。", DEV), (57, "屋根付きの席があるといいです。", NEW)):
    g = [ev("wish", t.replace("です。", ""), item="covered_seats", direction="+")]
    D(i, "F11_paraphrase_reversal", src, t, g, l2={"require": [NO_POS("covered_seats")], "forbid": [{"kind": "wish", "item": "roof_count"}]}, l3={"items_in": ["covered_seats"]})

# ---- F12 未対応・複数の根拠
for i, t, obj in ((58, "屋台を置けるようにしてほしいです。", "屋台"), (59, "ミストを出す装置がほしいです。", "ミスト")):
    g = [ev("unsupported", t.replace("です。", ""), persistence="unknown", object_text=obj, topic=obj)]
    D(i, "F12_unsupported_multi", NEW, t, g, readings=[{"name": "unsupported", "required": [con(g[0], persistence=PERSIST_ALL, object_text="any")]}],
      l2={"forbid": [{"kind": "wish"}, {"kind": "level_goal"}, {"kind": "op_goal"}]}, l3={"items_out": ["setup_units", "seats", "event_area"]})
g = [ev("wish", "中央に広い芝生がほしい", item="lawn_area", direction="+", labels=["中央"]), ev("wish", "屋根の下で座れる場所もほしい", item="covered_seats", direction="+")]
D(60, "F12_unsupported_multi", DEV, "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。", g, ctx="H0", base="P000",
  l2={"require": [{"kind": "wish", "item": "lawn_area", "scope": "中央"}, NO_POS("covered_seats")]}, l3={"items_in": ["lawn_area", "covered_seats"]})

PAIRS = [{"pair_id": "P1", "a": "D15-01", "b": "D15-02", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P2", "a": "D15-04", "b": "D15-05", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P3", "a": "D15-09", "b": "D15-10", "relation": "should_keep", "level": "L1", "checklist": "INV"},
         {"pair_id": "P4", "a": "D15-23", "b": "D15-24", "relation": "should_keep", "level": "L1", "checklist": "INV"},
         {"pair_id": "P5", "a": "D15-23", "b": "D15-25", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P6", "a": "D15-26", "b": "D15-27", "relation": "should_change", "level": "L2", "checklist": "DIR（L1 は同じ形、L2 の上限で区別）"},
         {"pair_id": "P7", "a": "D15-30", "b": "D15-31", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P8", "a": "D15-36", "b": "D15-37", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P9", "a": "D15-40", "b": "D15-41", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P10", "a": "D15-50", "b": "D15-51", "relation": "should_keep", "level": "L1", "checklist": "INV"},
         {"pair_id": "P11", "a": "D15-50", "b": "D15-52", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P12", "a": "D15-53", "b": "D15-54", "relation": "should_keep", "level": "L1", "checklist": "INV"},
         {"pair_id": "P13", "a": "D15-53", "b": "D15-55", "relation": "should_change", "level": "L1", "checklist": "DIR"},
         {"pair_id": "P14", "a": "D15-56", "b": "D15-57", "relation": "should_keep", "level": "L1", "checklist": "INV"}]

SCORING = {
    "levels": {"L1": "LLM の構造化出力が許容される読みのどれかに合う（readings。必要な根拠・あってもよい根拠・あってはならない根拠）",
               "L2": "検証・規則の補いの後の意味とイベント（interpret15）が期待を満たす",
               "L3": "人物別記録（records15）の重みの項目・最低水準・上限・比較・記録だけの一覧・次の巡（新しい証拠なし）が期待を満たす（期待を定めた発話だけ）",
               "L4": "代表例（l4=true の発話）で、方式 B・同じ履歴・候補集合 CS0・尺度 S0 に固定し、正解の構造化出力の経路と抽出の経路の選択（候補）と重みを比べる"},
    "denominators": {"L1": "全 60 発話のうち技術失敗を除いたもの（技術失敗は別に数え、失敗を不正解に数える集計も併記）", "L2": "同じ", "L3": "l3 の期待を定めた発話（技術失敗を除く）", "L4": "l4=true の発話（技術失敗を除く）",
                     "pairs": "対の両方が技術失敗でないもの。should_change は両方が正しく、L1 の対は意味の鍵が違うこと、should_keep は両方が正しく意味の鍵が同じこと"},
    "exclusions": "技術失敗（応答なし・形式不正・通信の失敗・課金不明）は採点から除き、別に数える。内容の不正解は除かない。期待の誤りが見つかった時は、期待を直さずに事後の記録へ残し、直した期待での集計を別に示す",
    "retry": "技術失敗だけを 1 回まで再試行（論理呼び出しあたり最大 2 試行）。内容の不正解は再試行しない。最初の有効な応答を採点する。再試行の回数・理由を記録する",
    "order": f"発話の順序は乱数の種 {SEED} で固定して並べ替える（diag15_plan.json の order）。対の 2 発話は別の呼び出しで、文脈を共有しない",
    "aggregation": "段階ごと・系統ごと・出所（既存の開発例／新規の表現）ごとに合格数／分母。対は CheckList の INV（should_keep）・DIR（should_change）として別に集計",
    "claims": "診断の結果は、この 60 発話・この指示・このモデル設定での抽出の傾向を示すだけ。本人役との自然な対話や本比較の性能を主張しない",
}


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else json.dumps(b, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def order():
    ids = [x["id"] for x in ITEMS]
    rnd = random.Random(SEED)
    rnd.shuffle(ids)
    return ids
