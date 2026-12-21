"""pw-dev-v19: 統制比較の確認用の人工履歴に対する、評価側の注釈（依頼【3】【4】）。評価側だけが読む。支援側の入力（公開発話と固定した構造化根拠）は spatial_step2_pw_v19_cf.py の HISTORIES。

ここに置くもの（方式の出力を見る前に書く。作成＝Claude（AI）、確認＝Claude の自己点検と、評価側の語の規則 focus_public19 との突き合わせ。独立した人手の注釈ではない）:
  FOCUS      … 公開発話から読む、人物・時点ごとの重点希望の期待解釈（項目・範囲・向き・有効期間・根拠の発話）。重点不明は None（不明のまま）
  CONDITIONS … 人工の人物の評価側の条件（許容条件に当たる。他者の既充足条件の維持と、双方の条件充足に使う。重点の決定には使わない）
  STRUCTURE  … 履歴に持たせる構造と、候補の構造からの判定方法（方式の選択結果を使わない）
"""

def F(item, scope=None, direction="+", validity="persistent", basis=(), category="pair_complete", note=None):
    return {"item": item, "scope": scope, "direction": direction, "validity": validity, "basis": list(basis), "category": category, "relation": item in ("stage_center_link", "covered_seats"), "origin_class": "planted" if item == "planted_trees" else None,
            "level19": None, "sufficiency_stated19": None, "annotation_note": note}


def U(category, reason, basis=()):
    return {"item": None, "category": category, "reason": reason, "basis": list(basis)}


NO = U("focus_unknown", "重点の表明がない")
# 人物・時点（巡）ごとの重点の期待解釈。発話 ID は「人物-台本の通し番号」
FOCUS = {
    "C1_nocmp": {"X": [NO, NO, NO], "Y": [NO, NO, NO]},
    "C2_within": {"X": [NO, F("lawn_area", "中央", basis=["X-2"]), F("lawn_area", "中央", basis=["X-2"])], "Y": [NO, NO, NO]},
    "C3_between": {"X": [NO, F("lawn_area", "中央", basis=["X-2"]), F("lawn_area", "中央", basis=["X-2"])], "Y": [NO, F("surf_paved", "中央", basis=["Y-3"]), F("surf_paved", "中央", basis=["Y-3"])]},
    "C4_reversal": {"X": [NO, F("planted_trees", "西", basis=["X-2"]), F("seats", None, basis=["X-4"], note="第 2 巡の表明で対が逆になる（後の表明が前の表明に替わる）")], "Y": [NO, NO, NO]},
    "C5_temp_persist": {"X": [NO, F("covered_seats", None, validity="this_turn", basis=["X-2"]), U("focus_unknown", "今回だけの比較が過ぎた（唯一の重点を導かない）", ["X-2"])],
                        "Y": [NO, F("seats", None, basis=["Y-3"]), F("seats", None, basis=["Y-3"])]},
    "C6_noimprove": {"X": [NO, F("stage_count", "中央", basis=["X-2"]), F("stage_count", "中央", basis=["X-2"])], "Y": [NO, F("planted_trees", "西", basis=["Y-3"]), F("planted_trees", "西", basis=["Y-3"])]},
}


def C(cid, person, item, scope, op, th):
    return {"id": cid, "person": person, "item": item, "scope": scope, "op": op, "threshold": th}


# 評価側の条件（人工の人物の許容条件）。公開発話の希望に対応する量の水準。基準配置での充足・未充足が両方あるようにし、方式の結果は見ていない
CONDITIONS = {
    "C1_nocmp": [C("X-c1", "X", "planted_trees", "西", ">=", 1), C("X-c2", "X", "covered_seats", None, ">=", 3), C("Y-c1", "Y", "seats", None, ">=", 6), C("Y-c2", "Y", "event_area", None, ">=", 1100.0)],
    "C2_within": [C("X-c1", "X", "lawn_area", "中央", ">=", 300.0), C("X-c2", "X", "surf_paved", "中央", ">=", 50.0), C("Y-c1", "Y", "seats", None, ">=", 6), C("Y-c2", "Y", "planted_trees", "西", ">=", 1)],
    "C3_between": [C("X-c1", "X", "lawn_area", "中央", ">=", 300.0), C("X-c2", "X", "planted_trees", "西", ">=", 1), C("Y-c1", "Y", "surf_paved", "中央", ">=", 50.0), C("Y-c2", "Y", "seats", None, ">=", 6)],
    "C4_reversal": [C("X-c1", "X", "planted_trees", "西", ">=", 2), C("X-c2", "X", "seats", None, ">=", 6), C("Y-c1", "Y", "lawn_area", "中央", ">=", 300.0), C("Y-c2", "Y", "covered_seats", None, ">=", 3)],
    "C5_temp_persist": [C("X-c1", "X", "covered_seats", None, ">=", 3), C("X-c2", "X", "lawn_area", "中央", ">=", 300.0), C("Y-c1", "Y", "seats", None, ">=", 6), C("Y-c2", "Y", "planted_trees", "西", ">=", 1)],
    "C6_noimprove": [C("X-c1", "X", "stage_count", "中央", ">=", 1), C("X-c2", "X", "seats", None, ">=", 6), C("Y-c1", "Y", "planted_trees", "西", ">=", 2), C("Y-c2", "Y", "event_area", None, ">=", 1100.0)],
}
# 設計の経過（方式の採点・選択の前。候補の構造だけを見て直した）:
#   初案: C2 は X＝イベントの広さ・席。基準配置 P001 はベンチ 1 台。イベントの広さのしきい値は 300（候補の範囲 957〜1181 で常に充足し、条件として働かない）
#   設計確認 1（design_check.json）: C2 の X の 2 つの希望は、基準案 P001 でイベントの広さが既に最大（上げる候補 0）で、本人内の競合の判定（両方を上げる候補がなく、片方ずつは上げられる）を満たさない。
#       芝生と舗装（中央）は、芝生を上げる候補 282・舗装を上げる候補 1・両方を上げる候補 0 で判定を満たす → C2 の X を 中央の芝生・中央の舗装 に替えた
#       他者の既充足条件が第 1 巡で 0 件になる人物・時点が多い（席 6 以上が P001 で未充足）→ P001 のベンチを 2 台にした。イベントの広さのしきい値を 1100 にした（基準配置で充足し、候補で失われ得る）

# 履歴に持たせる構造（依頼の 7 種）。判定は候補の構造（評価側の測定）と公開履歴だけで行う。judge は cf スクリプトの structure_check の関数名
STRUCTURE = {
    "no_comparison": {"label": "比較表明なし", "histories": ["C1_nocmp"], "judge": "公開履歴に比較・優先の表明がない（全ての巡）"},
    "compatible": {"label": "本人の重点改善と他者の既充足維持が両立可能", "histories": ["C2_within", "C3_between", "C4_reversal", "C5_temp_persist", "C6_noimprove"], "judge": "重点が決まる人物・時点で、候補集合に両立の案（改善かつ他者の既充足を全て保つ）が 1 つ以上ある"},
    "within_person_conflict": {"label": "本人内の希望間の競合", "histories": ["C2_within"], "judge": "X の 2 つの希望（中央の芝生・中央の舗装）について、基準案から両方を上げる候補がなく、片方を上げる候補はそれぞれある（第 1 巡の候補。候補集合ごと）"},
    "between_person_conflict": {"label": "人物間の競合", "histories": ["C3_between"], "judge": "X の重点（中央の芝生）と Y の重点（中央の舗装）について、両方を基準案より改善する候補がない（第 1 巡の候補）。候補集合（CS0・CS1）ごとに判定する"},
    "priority_reversal": {"label": "優先関係の逆転", "histories": ["C4_reversal"], "judge": "X の継続の比較が第 1 巡（新しい木＞席）と第 2 巡（席＞新しい木）で逆になる（公開履歴）"},
    "temporary_vs_persistent": {"label": "一時的優先と継続的優先", "histories": ["C5_temp_persist"], "judge": "X の比較は今回だけ（第 1 巡だけ有効）、Y の比較は継続（第 2 巡にも有効）（公開履歴）"},
    "no_improving_candidate": {"label": "改善候補なし", "histories": ["C6_noimprove"], "judge": "X の重点（中央のステージ）を基準案より改善する候補が、CS0・CS1 のどちらにもない（置き場が中央にない）"},
}
AUTHORING = {"author": "Claude（AI）", "checker": "Claude の自己点検＋評価側の語の規則（focus_public19）との突き合わせ", "scope": "確認用の人工履歴 6 本の、人物・時点ごとの重点（36 件）と評価側の条件（24 件）",
             "independent_human_annotation": False, "written_before_method_outputs": True,
             "note": "AI による注釈で、独立した人手評価ではない。語の規則の判定と違う箇所は、違いを記録した上でこの注釈を評価に使う（規則の側を直さない）"}
