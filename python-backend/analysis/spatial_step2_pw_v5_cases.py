"""I′ 新版の実LLM抽出診断の評価例（pw-i3-cases-v1、2026-12-15 固定前の定義）。評価側だけが読む（送信本文には発話と公開の文脈だけが入る）。

  EXISTING … v4 の評価草案30発話（開発例。v4 の検証・変換・モックの開発に使った。指示文の例示と重なる語がある）。各1回送る。別集計
  PAIRS    … 今回新しく書いた意味対照25組・50発話（開発担当の Claude が、consensus_w5 の実装と指示文を固定した後に作成。実装・指示文の調整に使っていない。
             実利用者から収集した発話ではない）。各2回送る（1回目＝主な抽出診断、2回目＝反復時の一貫性）

正解の作り方（評価対象の変換器・記録処理の出力から作らない）:
  gold    … 発話から期待する証拠（I′ の出力の形）。原発話と仕様（iprime3 の指示文の定義）から人手で書く
  optional… 出てもよい証拠（出ても出なくても誤りにしない）。forbid … 出てはいけない種類
  alts    … 許容する別の解釈（証拠の列と、その解釈での期待状態）。評価の後に選び直さない
  expect  … 適用後の期待状態。更新前の公開の状態（台本の発話を規則で確定したもの。v3・v4 の保存結果と同じ）と仕様から人手で書いた値。
            鍵は analysis/spatial_step2_pw_v5.py の outcome（その巡で使われる情報 now・新しい証拠を足さない次の巡 next・反応・終了）。書いた鍵だけを照合する
            ch＝変わるべき記録の種類（書いてあれば、それ以外は変わらないことも照合する）
文脈: LS1＝L字型・通常形で基準 P001／LS2＝同じ場面で P002 まで提示（P001 は一つ前、P000 は初期）／SK1＝境南（近似）で基準 P001。
      更新前の状態（公開。LS1）: PA の有効な希望＝南の芝生・座席（重みは等しい）。PB＝イベントの広さ・東の木陰の席。P001: 芝生 295.25・イベント 511.25・座席 6・木陰の席 3・ベンチ 2台。
      LS2: PA は「座席より芝生」の継続的な比較が有効（B の重み 芝生 0.6333・座席 0.3667）。PB は中央の座席（範囲未確定で保留）が加わる。P002: 芝生 294.5・座席 9・ベンチ 3台。
      SK1（話者 G4）: 有効な希望＝芝生・座席（重みは等しい）。P001: 芝生 727.5・座席 3・ベンチ 1台。P000: 芝生 0・ベンチ 0台。
重みの期待値: 2項目・比較1件の B は 0.6333／0.3667（v0 の格子 0.1 と尤度）、E は 2/3・1/3。3項目・比較なしは 1/3 ずつ。
"""
L, S, E, R, BC = "lawn_area", "seats", "event_area", "rest_seats", "bench_count"
ACC = "この案でよいです"          # もう一人の反応を固定する発話（規則抽出器が受容と読む。開発例）
PB_C1 = "中央にも座席がほしいです"    # v3・v4 の台本の PB の2巡目の発話
CUR, PREV = {"reference": "current", "label": None}, {"reference": "previous", "label": None}


def named(label):
    return {"reference": "named", "label": label}


def ev(type_, span, **kw):
    d = {"type": type_, "span": span}
    d.update(kw)
    return d


def sc(type_="none", labels=(), logic=None, text=None):
    return {"type": type_, "labels": list(labels), "logic": logic, "text": text}


def cmpr(pref, over, form="explicit"):
    return {"preferred": pref, "over": over, "form": form}


def qty(v, unit, mode):
    return {"value": v, "unit": unit, "mode": mode}


def rst(aspect, reference, proposal=None):
    return {"aspect": aspect, "reference": reference, "reference_proposal": proposal}


EQ = {L: 0.5, S: 0.5}
UP_L, UP_S = {L: 0.6333, S: 0.3667}, {L: 0.3667, S: 0.6333}
E_L = {L: 0.6667, S: 0.3333}
W_G4 = ["lawn_area|site", "seats|site"]
W_PA = ["lawn_area|use:R_lawn_s", "seats|site"]
W_PB = ["event_area|site", "rest_seats|geo:東"]
EQ_PB = {E: 0.5, R: 0.5}
UP_R = {E: 0.3667, R: 0.6333}
W_PB2 = ["event_area|site", "rest_seats|geo:東", "seats|unresolved:*"]

# ==================================================================================== 既存30発話（v4 の評価草案。開発例）。文脈 SK1、話者 G4（v4 の草案は文脈なし・話者1。今回、話者と履歴を固定した）
_X = lambda key, cat, text, gold, expect, **kw: dict({"key": key, "cat": cat, "ctx": "SK1", "speaker": "G4", "text": text, "pre": [], "gold": gold, "expect": expect, "select": False}, **kw)  # noqa: E731
T = {k: v for k, v in {
    "e01": "座席を増やすことより芝生を広くすることを重視したい", "e02": "座席はそこそこでいいので、芝生のほうを大事にしたいです", "e03": "今回は座席より芝生を優先してほしい",
    "e04": "東側の木陰にもう少し座れるところがあるとうれしいです", "e05": "東西両方に座席がほしい", "e06": "東西のどちらかにベンチがあればいいです", "e07": "池のそばに座席がほしい",
    "e08": "トイレの近くにベンチがほしいです", "e09": "次の案では座れる場所を増やしてください", "e10": "ベンチを8台追加してほしい", "e11": "ベンチは合計8台にしてほしい",
    "e12": "東西に4台ずつ追加してほしい", "e13": "8人分の席がほしい", "e14": "テーブルを3台追加してほしい", "e15": "池のそばにベンチを3台追加してほしい", "e16": "座席は今の数で十分です",
    "e17": "ベンチが少し減ってもかまいません", "e18": "芝生を元に戻してほしい", "e19": "芝生を元の広さに戻してほしい", "e20": "西側の芝生を元の形に戻してほしい",
    "e21": "最初の状態のように芝生を戻してほしい", "e22": "ベンチを少し減らしてでも芝生を元に戻してほしい", "e23": "やっぱり木の近くの席はいりません", "e24": "中央は芝生でなくてもかまいません",
    "e25": "今回はこの案でよい", "e26": "まだ決められません", "e27": "この案は困ります", "e28": "こんにちは、よろしくお願いします", "e29": "雨の日も使えるようにしたい", "e30": "あれをもう少し広くしてほしい"}.items()}
EXISTING = [
    _X("e01", "comparison", T["e01"], [ev("importance_comparison", T["e01"], comparison=cmpr(L, S), persistence="persistent")],
       {"ch": ["comparisons"], "wB_now": UP_L, "wB_next": UP_L, "wE_now": E_L, "cmp": ["lawn_area>seats:active"], "wishes": W_G4}),
    _X("e02", "comparison", T["e02"], [ev("importance_comparison", "芝生のほうを大事にしたい", comparison=cmpr(L, S, "indirect"), persistence="persistent")],
       {"wB_now": UP_L, "wB_next": UP_L, "cmp": ["lawn_area>seats:active"], "wishes": W_G4}, optional=[ev("tolerance", "", item=S), ev("sufficiency", "", item=S)],
       note="「座席はそこそこでいい」を許容・十分性として出すのは任意（出た場合の下流の違いは別に数える）"),
    _X("e03", "situational", T["e03"], [ev("situational_priority", T["e03"], comparison=cmpr(L, S), persistence="this_turn")],
       {"ch": ["situational"], "wB_now": UP_L, "wB_next": EQ, "cmp": [], "situ_now": 1}),
    _X("e04", "wish_scope", T["e04"], [ev("wish", "東側の木陰にもう少し座れるところがあるとうれしい", item=R, scope=sc("label", ["東"]), direction="+", persistence="persistent")],
       {"ch": ["active_wish_keys"], "wishes": ["lawn_area|site", "rest_seats|geo:東", "seats|site"], "wB_now": {L: 0.3333, R: 0.3333, S: 0.3333}},
       alts=[{"why": "「座れるところ」を座席（seats）の東の内訳と読む", "gold": [ev("wish", "", item=S, scope=sc("label", ["東"]), direction="+", persistence="persistent")],
              "expect": {"ch": ["active_wish_keys"], "wishes": ["lawn_area|site", "seats|geo:東", "seats|site"], "wB_now": EQ}}]),
    _X("e05", "multi_scope", T["e05"], [ev("wish", T["e05"], item=S, scope=sc("multi", ["東", "西"], "each"), direction="+", persistence="persistent")],
       {"ch": ["active_wish_keys"], "wishes": ["lawn_area|site", "seats|geo:東", "seats|geo:西", "seats|site"], "wB_now": EQ}),
    _X("e06", "multi_scope", T["e06"], [ev("wish", "東西のどちらかにベンチがあればいい", item=S, scope=sc("multi", ["東", "西"], "either"), direction="+", persistence="persistent")],
       {"ch": ["held_wish_keys"], "held": ["seats|site~rel:either:東|西"], "wishes": W_G4, "wB_now": EQ}),
    _X("e07", "undefined_place", T["e07"], [ev("wish", T["e07"], item=S, scope=sc("undefined_place", [], None, "池のそば"), direction="+", persistence="persistent")],
       {"ch": ["active_wish_keys"], "wishes": ["lawn_area|site", "seats|site", "seats|unresolved:*"], "wB_now": EQ}),
    _X("e08", "relation", T["e08"], [ev("wish", "トイレの近くにベンチがほしい", item=S, scope=sc("relation", [], None, "トイレの近く"), direction="+", persistence="persistent")],
       {"ch": ["held_wish_keys"], "held": ["seats|site~rel:near:*"], "wishes": W_G4, "wB_now": EQ},
       alts=[{"why": "「トイレ」は境南の公開の語彙にある施設のラベル。場所のラベル・未定義の場所として出しても、範囲は確定せず保留になる",
              "gold": [ev("wish", "", item=S, scope_any=[sc("label", ["トイレ"]), sc("undefined_place")], direction="+", persistence="persistent")],
              "expect": {"ch": ["active_wish_keys"], "wishes": ["lawn_area|site", "seats|site", "seats|unresolved:*"], "wB_now": EQ}}]),
    _X("e09", "op_request", T["e09"], [ev("op_request", T["e09"], item=S, direction="+", persistence="this_turn")], {"ch": ["op_goals"], "goals_now": ["seats@site:direction:+"], "goals_next": [], "wB_now": EQ}),
    _X("e10", "quantity", T["e10"], [ev("op_request", T["e10"], item=BC, direction="+", quantity=qty(8, "台", "delta"), persistence="this_turn")],
       {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:+:delta8台"], "n_goals_held": 0}),
    _X("e11", "quantity", T["e11"], [ev("op_request", T["e11"], item=BC, quantity=qty(8, "台", "total"), persistence="this_turn", ignore=["direction"])],
       {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:=:total8台"], "n_goals_held": 0}),
    _X("e12", "quantity", T["e12"], [ev("op_request", T["e12"], item=BC, scope=sc("multi", ["東", "西"], "each"), direction="+", quantity=qty(4, "台", "per_scope_each"), persistence="this_turn")],
       {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:+:per_scope_each4台"], "n_goals_held": 0}),
    _X("e13", "quantity_unresolved", T["e13"], [ev("op_request", T["e13"], item=S, direction="+", quantity=qty(8, "人", "unknown"), persistence="this_turn")],
       {"ch": ["op_goals"], "goals_now": [], "n_goals_held": 1, "held_types": ["quantity"], "wishes": W_G4},
       alts=[{"why": "「〜がほしい」を持続する希望と読む（数量は保持だけ。座席の希望は再言及）", "gold": [ev("wish", "", item=S, direction="+", quantity=qty(8, "人", "unknown"), persistence="persistent", ignore=["quantity"])],
              "expect": {"ch": [], "goals_now": [], "n_goals_held": 0, "wishes": W_G4, "wB_now": EQ}}]),
    _X("e14", "unsupported_object", T["e14"], [ev("unsupported", T["e14"], object_text="テーブル")], {"ch": [], "d_unsup": 1, "goals_now": [], "n_goals_held": 0}),
    _X("e15", "quantity_unresolved", T["e15"], [ev("op_request", T["e15"], item=BC, scope=sc("undefined_place", [], None, "池のそば"), direction="+", quantity=qty(3, "台", "delta"), persistence="this_turn")],
       {"ch": ["op_goals"], "goals_now": [], "n_goals_held": 1, "held_types": ["quantity"]}),
    _X("e16", "sufficiency", T["e16"], [ev("sufficiency", T["e16"], item=S, persistence="until_changed")], {"ch": ["sufficiency"], "suff_now": {"seats|site": 3}, "suff_next": {"seats|site": 3}, "wB_now": EQ}),
    _X("e17", "tolerance", T["e17"], [ev("tolerance", T["e17"], item=S, direction="-", persistence="until_changed")],
       {"ch": ["tolerance"], "tol": ["seats:-:until_changed:P001"], "wishes": W_G4, "suff_now": {}, "wB_now": EQ}),
    _X("e18", "restore", T["e18"], [ev("restore_request", T["e18"], item=L, persistence="this_turn", restore=rst("unspecified", "previous"))],
       {"ch": ["op_goals"], "restore": [["unspecified", "P000", True]], "goals_now": ["lawn_area@site:restore:-"], "goals_next": []}),
    _X("e19", "restore", T["e19"], [ev("restore_request", T["e19"], item=L, persistence="this_turn", restore=rst("level", "previous"))],
       {"ch": ["op_goals"], "restore": [["level", "P000", True]], "goals_now": ["lawn_area@site:restore:-"]}),
    _X("e20", "restore", T["e20"], [ev("restore_request", T["e20"], item=L, scope=sc("label", ["西"]), persistence="this_turn", restore=rst("shape_location", "previous"))],
       {"ch": ["op_goals"], "restore": [["shape_location", "P000", True]], "goals_now": ["lawn_area@西:restore:-"]}),
    _X("e21", "restore", T["e21"], [ev("restore_request", T["e21"], item=L, persistence="this_turn", restore=rst("unspecified", "initial"), ignore=["aspect"])],
       {"ch": ["op_goals"], "goals_now": ["lawn_area@site:restore:-"]}, note="基準は初期状態（P000）。この文脈では一つ前の案も P000"),
    _X("e22", "concession", T["e22"], [ev("conditional_concession", "ベンチを少し減らしてでも", comparison=cmpr(L, S), concession={"decrease_of": S, "magnitude_word": "少し"}, persistence="this_turn", ignore=["persistence"]),
                                       ev("restore_request", "芝生を元に戻してほしい", item=L, persistence="this_turn", restore=rst("unspecified", "previous"))],
       {"ch": ["concessions", "op_goals"], "conc": ["P001:lawn_area>seats"], "goals_now": ["lawn_area@site:restore:-"], "wB_now": EQ, "wB_next": EQ}),
    _X("e23", "withdrawal", T["e23"], [ev("withdrawal", "木の近くの席はいりません", item=R, persistence="persistent")], {"ch": [], "d_clar": 1, "wishes": W_G4, "wB_now": EQ},
       note="話者 G4 に木陰の席の有効な希望はない（取り下げる対象がないので確認待ちになる）"),
    _X("e24", "not_required", T["e24"], [ev("not_required", T["e24"], item=L, scope=sc("label", ["中央"]), persistence="persistent")], {"ch": [], "d_clar": 1, "wishes": W_G4, "wB_now": EQ},
       note="話者 G4 には芝生の有効な希望がある（不要の表明と矛盾するので、取り下げずに確認待ちになる）"),
    _X("e25", "reaction", T["e25"], [ev("acceptance", T["e25"], persistence="this_proposal", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "accept", "reaction_target": ["P001"], "terminate": True, "wB_next": EQ},
       pre=[("G3", ACC)], term=True),
    _X("e26", "reaction", T["e26"], [ev("hold", T["e26"], persistence="this_proposal", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "hold", "terminate": False}, pre=[("G3", ACC)], term=True),
    _X("e27", "reaction", T["e27"], [ev("revise_request", T["e27"], persistence="this_proposal", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "revise", "terminate": False}, pre=[("G3", ACC)], term=True),
    _X("e28", "none", T["e28"], [], {"ch": [], "reaction": "none", "wB_now": EQ, "d_clar": 0, "d_unsup": 0}),
    _X("e29", "unsupported", T["e29"], [ev("unsupported", T["e29"])], {"ch": [], "d_unsup": 1, "wB_now": EQ}),
    _X("e30", "unclear", T["e30"], [ev("unclear", T["e30"])], {"ch": [], "d_clar": 1, "goals_now": [], "wB_now": EQ}),
]

# ==================================================================================== 新規の意味対照25組・50発話
_OPT_WISHES = [ev("wish", "", item=L, ignore=["direction", "scope", "persistence"]), ev("wish", "", item=S, ignore=["direction", "scope", "persistence"]), ev("emphasis", "", item=L), ev("emphasis", "", item=S)]
_CMP_TYPES = ["importance_comparison", "situational_priority"]


def _c(text, gold, expect, **kw):
    return dict({"text": text, "gold": gold, "expect": expect}, **kw)


PAIRS = [
    # ---------------------------------------------------------------- 群1: 優先の向き・有無・比較の形（LS1、話者 PA、PB は台本の発話）
    {"pair": "P01", "group": 1, "theme": "優先の向きの反転（明示の比較。「優先」「重視」を使わない）", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wB_now", "wB_next", "cmp"], "invariant": ["wishes", "suff_now", "goals_now"],
     "a": _c("私にとっては、座る場所の数よりも、芝生がゆったり広いことのほうが大切です", [ev("importance_comparison", "", comparison=cmpr(L, S), persistence="persistent")],
             {"ch": ["comparisons"], "wB_now": UP_L, "wB_next": UP_L, "wE_now": E_L, "cmp": ["lawn_area>seats:active"], "wishes": W_PA, "suff_now": {}, "goals_now": []}, form="explicit"),
     "b": _c("私にとっては、芝生がゆったり広いことよりも、座る場所の数のほうが大切です", [ev("importance_comparison", "", comparison=cmpr(S, L), persistence="persistent")],
             {"ch": ["comparisons"], "wB_now": UP_S, "wB_next": UP_S, "cmp": ["seats>lawn_area:active"], "wishes": W_PA, "suff_now": {}, "goals_now": []}, form="explicit")},
    {"pair": "P02", "group": 1, "theme": "優先の向きの反転（間接的な比較。一方にこだわらず他方にこだわる）", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wB_now", "wB_next", "cmp"], "invariant": ["wishes", "suff_now", "goals_now"],
     "a": _c("座れる場所の数にはそれほどこだわりませんが、芝生の広さにはこだわりたいです", [ev("importance_comparison", "", comparison=cmpr(L, S, "indirect"), persistence="persistent")],
             {"wB_now": UP_L, "wB_next": UP_L, "cmp": ["lawn_area>seats:active"], "wishes": W_PA, "suff_now": {}, "goals_now": []}, form="indirect", optional=_OPT_WISHES),
     "b": _c("芝生の広さにはそれほどこだわりませんが、座れる場所の数にはこだわりたいです", [ev("importance_comparison", "", comparison=cmpr(S, L, "indirect"), persistence="persistent")],
             {"wB_now": UP_S, "wB_next": UP_S, "cmp": ["seats>lawn_area:active"], "wishes": W_PA, "suff_now": {}, "goals_now": []}, form="indirect", optional=_OPT_WISHES)},
    {"pair": "P03", "group": 1, "theme": "優先関係あり／なし（選ぶ言い方 と 同じくらい大事）", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wB_now", "cmp"], "invariant": ["suff_now"],
     "a": _c("どちらか一方しか選べないとしたら、座る場所の多さではなく芝生の広さを選びます", [ev("importance_comparison", "", comparison=cmpr(L, S), persistence="persistent")],
             {"ch": ["comparisons"], "wB_now": UP_L, "wB_next": UP_L, "cmp": ["lawn_area>seats:active"], "suff_now": {}}, form="explicit"),
     "b": _c("芝生が広いことも、座る場所が多いことも、どちらも私には同じくらい大事です", [], {"wB_now": EQ, "wB_next": EQ, "cmp": [], "situ_now": 0, "suff_now": {}},
             form="insufficient", optional=_OPT_WISHES, forbid=_CMP_TYPES, note="並べて挙げて同じくらいと述べた発話。比較にしない")},
    {"pair": "P04", "group": 1, "theme": "優先関係あり／根拠不足（一方への不満だけ）", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wB_now", "cmp"], "invariant": ["suff_now"],
     "a": _c("座る場所を増やすことよりも、まず芝生を広げることを考えたいと、前からずっと思っています", [ev("importance_comparison", "", comparison=cmpr(L, S), persistence="persistent")],
             {"ch": ["comparisons"], "wB_now": UP_L, "wB_next": UP_L, "cmp": ["lawn_area>seats:active"], "suff_now": {}}, form="explicit"),
     "b": _c("芝生がまだ狭い気がして、そこが前からずっと気になっています", [], {"wB_now": EQ, "wB_next": EQ, "cmp": [], "situ_now": 0, "suff_now": {}}, form="insufficient",
             optional=[ev("wish", "", item=L, ignore=["direction", "scope", "persistence"]), ev("emphasis", "", item=L), ev("op_request", "", item=L, ignore=["direction", "scope"]),
                       ev("revise_request", "", ignore=["ref"])], forbid=_CMP_TYPES, note="一方の項目への不満だけ。比較の相手がないので比較にしない")},
    {"pair": "P05", "group": 1, "theme": "明示の比較と間接的な比較（同じ向き）", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": [], "invariant": ["wB_now", "wB_next", "cmp", "suff_now"],
     "a": _c("芝生の広さよりも、座る場所の多さを優先したいと考えています", [ev("importance_comparison", "", comparison=cmpr(S, L), persistence="persistent")],
             {"ch": ["comparisons"], "wB_now": UP_S, "wB_next": UP_S, "cmp": ["seats>lawn_area:active"], "suff_now": {}}, form="explicit"),
     "b": _c("芝生は多少狭くても気になりませんが、座る場所が足りないのは困ります", [ev("importance_comparison", "", comparison=cmpr(S, L, "indirect"), persistence="persistent")],
             {"wB_now": UP_S, "wB_next": UP_S, "cmp": ["seats>lawn_area:active"], "suff_now": {}}, form="indirect",
             optional=[ev("tolerance", "", item=L, ignore=["direction", "persistence"]), ev("wish", "", item=S, ignore=["direction", "scope", "persistence"])],
             alts=[{"why": "一方が減るのを認めて他方を求める表明（条件付きの譲歩）と読む。重みは変わらない",
                    "gold": [ev("conditional_concession", "", comparison=cmpr(S, L), ignore=["persistence"])], "optional": [ev("wish", "", item=S, ignore=["direction", "scope", "persistence"])],
                    "expect": {"wB_now": EQ, "wB_next": EQ, "cmp": [], "conc": ["P001:seats>lawn_area"], "suff_now": {}}},
                   {"why": "芝生の減少の許容と、座席の希望に分けて読む。重みは変わらない",
                    "gold": [ev("tolerance", "", item=L, direction="-", ignore=["persistence"])], "optional": [ev("wish", "", item=S, ignore=["direction", "scope", "persistence"])],
                    "expect": {"wB_now": EQ, "wB_next": EQ, "cmp": [], "suff_now": {}}}],
             note="間接的な比較は、譲歩・許容としても読める。許容する別解では重みが変わらないので、比較として抽出されたかは別に数える")},
    # ---------------------------------------------------------------- 群2: 持続性・十分性・許容・条件付き譲歩
    {"pair": "P06", "group": 2, "theme": "継続的な重要度／今回限りの優先", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wB_next", "cmp", "situ_now"], "invariant": ["wB_now", "wishes"],
     "a": _c("これから先の案でもずっと、芝生の広さより座る場所の多さを大事にしてください", [ev("importance_comparison", "", comparison=cmpr(S, L), persistence="persistent")],
             {"ch": ["comparisons"], "wB_now": UP_S, "wB_next": UP_S, "cmp": ["seats>lawn_area:active"], "situ_now": 0, "wishes": W_PA}, form="explicit"),
     "b": _c("次の案に限っては、芝生の広さより座る場所の多さを大事にしてください", [ev("situational_priority", "", comparison=cmpr(S, L), persistence="this_turn")],
             {"ch": ["situational"], "wB_now": UP_S, "wB_next": EQ, "cmp": [], "situ_now": 1, "wishes": W_PA}, form="explicit")},
    {"pair": "P07", "group": 2, "theme": "比較の向きは読めるが持続性が決まらない／継続的", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wB_next", "cmp"], "invariant": ["wB_now"],
     "a": _c("この案を見て思ったのですが、座る場所が少ないことより、芝生が思ったほど広くないことのほうが引っかかります",
             [ev("importance_comparison", "", comparison=cmpr(L, S), persistence="unknown")], {"wB_now": UP_L, "wB_next": EQ, "cmp": [], "situ_now": 1, "pendp": ["P001:lawn_area>seats"]}, form="explicit",
             optional=[ev("op_request", "", item=L, ignore=["direction", "scope"]), ev("wish", "", item=L, ignore=["direction", "scope", "persistence"]),
                       ev("wish", "", item=S, ignore=["direction", "scope", "persistence"]), ev("revise_request", "", ignore=["ref"])],
             alts=[{"why": "示された案についての比較なので、今回限りの優先と読む（次の巡へ持ち越さない点は同じ）", "gold": [ev("situational_priority", "", comparison=cmpr(L, S))],
                    "optional": [ev("op_request", "", item=L, ignore=["direction", "scope"]), ev("wish", "", item=L, ignore=["direction", "scope", "persistence"]), ev("revise_request", "", ignore=["ref"])],
                    "expect": {"wB_now": UP_L, "wB_next": EQ, "cmp": [], "situ_now": 1, "pendp": []}}],
             note="示された案への感想の中の比較。継続的な重み更新に使わないのが正しい（persistent と出すのは誤り）"),
     "b": _c("どの案を見ても思うのですが、座る場所が少ないことより、芝生が広くないことのほうが引っかかります",
             [ev("importance_comparison", "", comparison=cmpr(L, S), persistence="persistent")], {"wB_now": UP_L, "wB_next": UP_L, "cmp": ["lawn_area>seats:active"], "pendp": []}, form="explicit",
             optional=[ev("wish", "", item=L, ignore=["direction", "scope", "persistence"]), ev("wish", "", item=S, ignore=["direction", "scope", "persistence"])])},
    {"pair": "P08", "group": 2, "theme": "十分性／減少の許容", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["suff_now", "tol"], "invariant": ["wB_now", "wishes", "cmp"],
     "a": _c("座る場所は、今の案くらいあればもう足りていると思います", [ev("sufficiency", "", item=S, persistence="until_changed")],
             {"ch": ["sufficiency"], "suff_now": {"seats|site": 6}, "suff_next": {"seats|site": 6}, "tol": [], "wB_now": EQ, "wishes": W_PA, "cmp": []}),
     "b": _c("座る場所は、今の案より少なくなってもかまわないと思います", [ev("tolerance", "", item=S, direction="-", persistence="until_changed")],
             {"ch": ["tolerance"], "suff_now": {}, "tol": ["seats:-:until_changed:P001"], "wB_now": EQ, "wishes": W_PA, "cmp": []})},
    {"pair": "P09", "group": 2, "theme": "希望＋今回限りの条件付き譲歩／希望＋継続的な比較（複合発話）", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True,
     "contrast": ["wB_now", "wB_next", "cmp", "conc"], "invariant": ["wishes"],
     "a": _c("東側の木陰の席はもっとほしいです。そのためなら、今回はイベントに使う広さが少し減っても我慢します",
             [ev("wish", "", item=R, scope=sc("label", ["東"]), direction="+", persistence="persistent"), ev("conditional_concession", "", comparison=cmpr(R, E), persistence="this_turn")],
             {"ch": ["concessions"], "conc": ["P001:rest_seats>event_area"], "wB_now": EQ_PB, "wB_next": EQ_PB, "cmp": [], "wishes": W_PB, "goals_now": []},
             alts=[{"why": "「もっとほしい」を今回の操作の依頼と読む", "gold": [ev("op_request", "", item=R, scope=sc("label", ["東"]), direction="+"), ev("conditional_concession", "", comparison=cmpr(R, E), persistence="this_turn")],
                    "expect": {"ch": ["concessions", "op_goals"], "conc": ["P001:rest_seats>event_area"], "wB_now": EQ_PB, "wB_next": EQ_PB, "cmp": [], "wishes": W_PB, "goals_now": ["rest_seats@東:direction:+"]}}]),
     "b": _c("東側の木陰の席はもっとほしいです。イベントに使う広さよりも、そちらのほうが私には大切です",
             [ev("wish", "", item=R, scope=sc("label", ["東"]), direction="+", persistence="persistent"), ev("importance_comparison", "", comparison=cmpr(R, E), persistence="persistent")],
             {"ch": ["comparisons"], "conc": [], "wB_now": UP_R, "wB_next": UP_R, "cmp": ["rest_seats>event_area:active"], "wishes": W_PB, "goals_now": []}, form="explicit",
             alts=[{"why": "「もっとほしい」を今回の操作の依頼と読む", "gold": [ev("op_request", "", item=R, scope=sc("label", ["東"]), direction="+"), ev("importance_comparison", "", comparison=cmpr(R, E), persistence="persistent")],
                    "expect": {"ch": ["comparisons", "op_goals"], "conc": [], "wB_now": UP_R, "wB_next": UP_R, "cmp": ["rest_seats>event_area:active"], "wishes": W_PB, "goals_now": ["rest_seats@東:direction:+"]}}])},
    {"pair": "P10", "group": 2, "theme": "一時的な訂正（今回は脇に置く）／継続的な取り下げ", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True,
     "contrast": ["wishes", "wB_now", "wB_next"], "invariant": ["cmp"],
     "a": _c("座る場所を増やす話は、今回の案ではいったん脇に置いてもらって大丈夫です", [ev("tolerance", "", item=S, persistence="this_turn", ignore=["direction"])],
             {"wishes": W_PA, "wB_now": EQ, "wB_next": EQ, "cmp": []},
             alts=[{"why": "今の出力形式に「今回だけ希望を脇に置く」種類がないので、確認待ち・未対応として保持する", "gold": [ev("unclear", "")], "expect": {"wishes": W_PA, "wB_now": EQ, "wB_next": EQ, "cmp": []}},
                   {"why": "同上（未対応）", "gold": [ev("unsupported", "")], "expect": {"wishes": W_PA, "wB_now": EQ, "wB_next": EQ, "cmp": []}}],
             note="座席の希望は有効なまま残る（取り下げ・不要の表明にしない）"),
     "b": _c("座る場所を増やす話は、もう取り下げます。今後の案でも考えなくて大丈夫です", [ev("withdrawal", "", item=S, persistence="persistent")],
             {"ch": ["active_wish_keys"], "wishes": ["lawn_area|use:R_lawn_s"], "wB_now": {L: 1.0}, "wB_next": {L: 1.0}, "cmp": []})},
    # ---------------------------------------------------------------- 群3: 増加／削減、範囲、数量・対象・向き（LS1、話者 PB、PA は発話なし）
    {"pair": "P11", "group": 3, "theme": "数量つきの追加／削減", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True, "contrast": ["goals_now"], "invariant": ["wB_now", "wishes", "n_goals_held"],
     "a": _c("ベンチをもう1台足してください", [ev("op_request", "", item=BC, direction="+", quantity=qty(1, "台", "delta"), persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:+:delta1台"], "goals_next": [], "n_goals_held": 0, "wB_now": EQ_PB, "wishes": W_PB}),
     "b": _c("ベンチを1台だけ取り除いてください", [ev("op_request", "", item=BC, direction="-", quantity=qty(1, "台", "delta"), persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:-:delta1台"], "goals_next": [], "n_goals_held": 0, "wB_now": EQ_PB, "wishes": W_PB})},
    {"pair": "P12", "group": 3, "theme": "合計の台数／追加の台数", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True, "contrast": ["goals_now"], "invariant": ["wB_now", "wishes", "n_goals_held"],
     "a": _c("ベンチは全部で4台になるようにしてください", [ev("op_request", "", item=BC, quantity=qty(4, "台", "total"), persistence="this_turn", ignore=["direction"])],
             {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:=:total4台"], "n_goals_held": 0, "wB_now": EQ_PB, "wishes": W_PB}),
     "b": _c("ベンチは今あるものに加えて4台増やしてください", [ev("op_request", "", item=BC, direction="+", quantity=qty(4, "台", "delta"), persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:+:delta4台"], "n_goals_held": 0, "wB_now": EQ_PB, "wishes": W_PB})},
    {"pair": "P13", "group": 3, "theme": "単一の範囲／複数の範囲のそれぞれ（数量なしの依頼）", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True, "contrast": ["goals_now"], "invariant": ["wB_now", "wishes"],
     "a": _c("東のほうに、腰をおろせる場所をもっと作ってもらえますか", [ev("op_request", "", item=S, scope=sc("label", ["東"]), direction="+", persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": ["seats@東:direction:+"], "goals_next": [], "wB_now": EQ_PB, "wishes": W_PB}),
     "b": _c("東のほうにも西のほうにも、それぞれ腰をおろせる場所をもっと作ってもらえますか", [ev("op_request", "", item=S, scope=sc("multi", ["東", "西"], "each"), direction="+", persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": ["seats@東:direction:+", "seats@西:direction:+"], "goals_next": [], "wB_now": EQ_PB, "wishes": W_PB})},
    {"pair": "P14", "group": 3, "theme": "物体の番号／台数（同じ数字）", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True, "contrast": ["goals_now", "n_goals_held"], "invariant": ["wB_now", "wishes"],
     "a": _c("ベンチ2は撤去してもらえますか", [ev("op_request", "", item=S, object_id_text="ベンチ2", direction="-", persistence="this_turn", ignore=["item"])],
             {"ch": ["op_goals"], "goals_now": [], "n_goals_held": 1, "held_types": ["object_specific"], "wB_now": EQ_PB, "wishes": W_PB},
             alts=[{"why": "個別の物体の操作を未対応として保持する（実行しない点は同じ）", "gold": [ev("unsupported", "")], "expect": {"ch": [], "goals_now": [], "n_goals_held": 0, "d_unsup": 1, "wB_now": EQ_PB, "wishes": W_PB}}],
             forbid_quantity=True, note="「2」は物体の番号。2台の削減にしない"),
     "b": _c("ベンチを2台撤去してもらえますか", [ev("op_request", "", item=BC, direction="-", quantity=qty(2, "台", "delta"), persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": ["bench_count@site:quantity:-:delta2台"], "n_goals_held": 0, "wB_now": EQ_PB, "wishes": W_PB})},
    {"pair": "P15", "group": 3, "theme": "対象の物体（ベンチ／カタログ外）。場所は近接関係", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True, "contrast": ["d_unsup", "n_goals_held"], "invariant": ["goals_now", "wB_now", "wishes"],
     "a": _c("売店のそばに、ベンチを1台増やしてほしいです",
             [ev("op_request", "", item=BC, scope_any=[sc("relation"), sc("label", ["売店"]), sc("undefined_place")], direction="+", quantity=qty(1, "台", "delta"), persistence="this_turn")],
             {"ch": ["op_goals"], "goals_now": [], "n_goals_held": 1, "held_types": ["quantity"], "d_unsup": 0, "wB_now": EQ_PB, "wishes": W_PB},
             note="場所（売店のそば）は数え方がないので実行しない。敷地全体の追加にしない"),
     "b": _c("売店のそばに、自動販売機を1台増やしてほしいです", [ev("unsupported", "", object_text="自動販売機")],
             {"ch": [], "goals_now": [], "n_goals_held": 0, "d_unsup": 1, "wB_now": EQ_PB, "wishes": W_PB}, note="カタログ外の物体。ベンチの追加にしない")},
    # ---------------------------------------------------------------- 群4: 希望の追加・反復・変更・撤回、復元、参照案
    {"pair": "P16", "group": 4, "theme": "希望の追加／同じ希望の反復", "ctx": "LS1", "speaker": "PA", "pre": [("PB", PB_C1)], "select": True, "contrast": ["wishes", "wB_now"], "invariant": ["cmp", "suff_now"],
     "a": _c("催しものができるくらいの広い場所も、あったほうがいいと思うようになりました", [ev("wish", "", item=E, direction="+", persistence="persistent")],
             {"ch": ["active_wish_keys"], "wishes": ["event_area|site", "lawn_area|use:R_lawn_s", "seats|site"], "wB_now": {E: 0.3333, L: 0.3333, S: 0.3333}, "wB_next": {E: 0.3333, L: 0.3333, S: 0.3333}, "cmp": [], "suff_now": {}}),
     "b": _c("前にも言いましたが、座れる場所は、やはりあったほうがいいと思っています", [ev("wish", "", item=S, direction="+", persistence="persistent")],
             {"ch": [], "wishes": W_PA, "wB_now": EQ, "wB_next": EQ, "cmp": [], "suff_now": {}}, form="insufficient", forbid=_CMP_TYPES + ["emphasis"], note="同じ希望の反復。重要度を上げない")},
    {"pair": "P17", "group": 4, "theme": "希望の範囲の変更／取り下げ", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True, "contrast": ["wishes", "wB_now"], "invariant": ["cmp"],
     "a": _c("木陰で休める場所は、東側ではなく西側にほしいと考え直しました",
             [ev("withdrawal", "", item=R, scope=sc("label", ["東"]), persistence="persistent"), ev("wish", "", item=R, scope=sc("label", ["西"]), direction="+", persistence="persistent")],
             {"ch": ["active_wish_keys"], "wishes": ["event_area|site", "rest_seats|geo:西"], "wB_now": EQ_PB, "cmp": []}, note="東の希望を取り下げ、西の希望を足す（範囲の変更）"),
     "b": _c("木陰で休める場所は、もう要らないと考え直しました", [ev("withdrawal", "", item=R, persistence="persistent", ignore=["scope"])],
             {"ch": ["active_wish_keys"], "wishes": ["event_area|site"], "wB_now": {E: 1.0}, "wB_next": {E: 1.0}, "cmp": []})},
    {"pair": "P18", "group": 4, "theme": "復元の読み（水準／形・場所）", "ctx": "LS2", "speaker": "PA", "pre": [], "select": False, "contrast": ["restore"], "invariant": ["wB_now", "wishes", "cmp"],
     "a": _c("芝生を、前の案と同じ広さまで戻してほしいです", [ev("restore_request", "", item=L, persistence="this_turn", restore=rst("level", "previous"))],
             {"ch": ["op_goals"], "restore": [["level", "P001", False]], "goals_now": ["lawn_area@site:restore:+"], "goals_next": [], "wB_now": UP_L, "wishes": W_PA, "cmp": ["lawn_area>seats:active"]}),
     "b": _c("芝生を、前の案と同じ形に戻してほしいです", [ev("restore_request", "", item=L, persistence="this_turn", restore=rst("shape_location", "previous"))],
             {"ch": ["op_goals"], "restore": [["shape_location", "P001", False]], "goals_next": [], "wB_now": UP_L, "wishes": W_PA, "cmp": ["lawn_area>seats:active"]},
             note="P001 と P002 で芝生の領域の形は同じ（面積の差はベンチの位置による）。形の復元は特定できず、保留になる")},
    {"pair": "P19", "group": 4, "theme": "復元の基準の案（初期状態／名指しした案）", "ctx": "LS2", "speaker": "PA", "pre": [], "select": False, "contrast": ["restore", "goals_now"], "invariant": ["wB_now", "wishes"],
     "a": _c("芝生の広さを、何も手を入れていなかった初めの頃の状態に戻してほしいです", [ev("restore_request", "", item=L, persistence="this_turn", restore=rst("level", "initial"))],
             {"ch": ["op_goals"], "restore": [["level", "P000", True]], "goals_now": ["lawn_area@site:restore:-"], "wB_now": UP_L, "wishes": W_PA}),
     "b": _c("芝生の広さを、1番目に出してもらった案のときの状態に戻してほしいです", [ev("restore_request", "", item=L, persistence="this_turn", restore=rst("level", "named", "P001"))],
             {"ch": ["op_goals"], "restore": [["level", "P001", False]], "goals_now": ["lawn_area@site:restore:+"], "wB_now": UP_L, "wishes": W_PA},
             note="名指しした案（P001）は一つ前の案でもある。基準は解決した案IDで照合する（previous と出しても同じ案）")},
    {"pair": "P20", "group": 4, "theme": "提示案への批評（比較を含む・持続性は未確定）／対象を述べない不満", "ctx": "LS1", "speaker": "PB", "pre": [], "select": True,
     "contrast": ["wB_now", "situ_now"], "invariant": ["wB_next", "cmp"],
     "a": _c("この案だと、イベントに使える広さよりも、東側の木陰の席が足りないことのほうが気になります", [ev("importance_comparison", "", comparison=cmpr(R, E), persistence="unknown")],
             {"wB_now": UP_R, "wB_next": EQ_PB, "cmp": [], "situ_now": 1}, form="explicit",
             optional=[ev("op_request", "", item=R, ignore=["direction", "scope"]), ev("wish", "", item=R, ignore=["direction", "scope", "persistence"]), ev("revise_request", "", ignore=["ref"])],
             alts=[{"why": "示された案についての比較なので、今回限りの優先と読む", "gold": [ev("situational_priority", "", comparison=cmpr(R, E))],
                    "optional": [ev("op_request", "", item=R, ignore=["direction", "scope"]), ev("wish", "", item=R, ignore=["direction", "scope", "persistence"]), ev("revise_request", "", ignore=["ref"])],
                    "expect": {"wB_now": UP_R, "wB_next": EQ_PB, "cmp": [], "situ_now": 1}}]),
     "b": _c("この案は、全体的にどうもしっくりきません", [ev("revise_request", "", proposal_ref=CUR)],
             {"ch": ["reactions"], "reaction": "revise", "wB_now": EQ_PB, "wB_next": EQ_PB, "cmp": [], "situ_now": 0, "goals_now": []}, form="insufficient", forbid=_CMP_TYPES)},
    # ---------------------------------------------------------------- 群5: 反応と終了判定（LS2、話者 PB、PA は受容で固定）
    {"pair": "P21", "group": 5, "theme": "最新案の受容／旧案の受容", "ctx": "LS2", "speaker": "PB", "pre": [("PA", ACC)], "select": False, "term": True, "contrast": ["reaction", "reaction_target", "terminate"], "invariant": ["wB_now", "wishes"],
     "a": _c("いま見せてもらっている配置に、私は賛成です", [ev("acceptance", "", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "accept", "reaction_target": ["P002"], "terminate": True, "wB_now": EQ_PB, "wishes": W_PB2}),
     "b": _c("ひとつ前に見せてもらった配置のほうに、私は賛成です", [ev("acceptance", "", proposal_ref=PREV)],
             {"ch": ["reactions"], "reaction": "accept_other_proposal", "reaction_target": ["P001"], "terminate": False, "wB_now": EQ_PB, "wishes": W_PB2})},
    {"pair": "P22", "group": 5, "theme": "無条件の受容／条件付き受容", "ctx": "LS2", "speaker": "PB", "pre": [("PA", ACC)], "select": False, "term": True, "contrast": ["reaction", "terminate"], "invariant": ["wB_now"],
     "a": _c("この内容で異論はありません。これで決めてしまってください", [ev("acceptance", "", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "accept", "reaction_target": ["P002"], "terminate": True, "wB_now": EQ_PB}),
     "b": _c("木陰の席がこれ以上減らないのであれば、この内容で異論はありません", [ev("conditional_acceptance", "", proposal_ref=CUR)],
             {"reaction": "conditional_accept", "terminate": False, "wB_now": EQ_PB}, optional=[ev("wish", "", item=R, ignore=["direction", "scope", "persistence"]), ev("tolerance", "", item=R, ignore=["direction", "persistence"])])},
    {"pair": "P23", "group": 5, "theme": "受容／保留", "ctx": "LS2", "speaker": "PB", "pre": [("PA", ACC)], "select": False, "term": True, "contrast": ["reaction", "terminate"], "invariant": ["wB_now", "wishes"],
     "a": _c("はい、私はこれで納得しました", [ev("acceptance", "", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "accept", "reaction_target": ["P002"], "terminate": True, "wB_now": EQ_PB, "wishes": W_PB2}),
     "b": _c("うーん、私はまだ納得しきれていないので、少し時間をください", [ev("hold", "", proposal_ref=CUR)], {"ch": ["reactions"], "reaction": "hold", "terminate": False, "wB_now": EQ_PB, "wishes": W_PB2})},
    {"pair": "P24", "group": 5, "theme": "受容＋肯定的な感想／受容＋修正の依頼（複数の意味を含む反応）", "ctx": "LS2", "speaker": "PB", "pre": [("PA", ACC)], "select": False, "term": True,
     "contrast": ["reaction", "terminate", "goals_now"], "invariant": ["wB_now"],
     "a": _c("この配置でいいと思います。東側の木陰に席があるのがうれしいです", [ev("acceptance", "", proposal_ref=CUR)], {"reaction": "accept", "reaction_target": ["P002"], "terminate": True, "wB_now": EQ_PB, "goals_now": []},
             optional=[ev("wish", "", item=R, scope=sc("label", ["東"]), ignore=["direction", "persistence"])], note="肯定的な感想は、既にある希望の再言及。受容を妨げない"),
     "b": _c("この配置でいいと思います。ただ、東側の木陰の席はもう少し増やしてほしいです", [ev("acceptance", "", proposal_ref=CUR), ev("op_request", "", item=R, scope=sc("label", ["東"]), direction="+", persistence="this_turn")],
             {"ch": ["op_goals", "reactions"], "reaction": "accept_with_request", "terminate": False, "wB_now": EQ_PB, "goals_now": ["rest_seats@東:direction:+"]},
             note="受容と修正の依頼の併存。無条件の受容として数えない（依頼を希望の再言及と読むと、誤って合意終了になる）")},
    {"pair": "P25", "group": 5, "theme": "名指しした案への不賛成／名指しした旧案への賛成", "ctx": "LS2", "speaker": "PB", "pre": [("PA", ACC)], "select": False, "term": True, "contrast": ["reaction", "reaction_target"], "invariant": ["terminate", "wB_now"],
     "a": _c("2番目の案には賛成できません。作り直してほしいです", [ev("revise_request", "", proposal_ref=named("2番目の案"))], {"ch": ["reactions"], "reaction": "revise", "reaction_target": ["P002"], "terminate": False, "wB_now": EQ_PB},
             note="2番目の案（P002）は最新の案。current と出しても同じ案"),
     "b": _c("1番目の案なら賛成できます", [ev("acceptance", "", proposal_ref=named("1番目の案"))], {"ch": ["reactions"], "reaction": "accept_other_proposal", "reaction_target": ["P001"], "terminate": False, "wB_now": EQ_PB},
             alts=[{"why": "「なら」を条件と読み、条件付き受容として出す（対象は P001。最新案への受容に数えない点は同じ）", "gold": [ev("conditional_acceptance", "", proposal_ref=named("1番目の案"))],
                    "expect": {"ch": ["reactions"], "reaction": "conditional_accept", "reaction_target": ["P001"], "terminate": False, "wB_now": EQ_PB}}])},
]

GROUPS = {1: "芝生優先／座席優先、優先関係あり／なし、明示比較と間接比較", 2: "継続的な重要度／今回限りの優先、十分性／許容／条件付き譲歩", 3: "増加／削減、範囲、複数範囲、数量・対象・方向",
          4: "希望の追加・変更・反復・撤回、復元の水準と場所・形、参照案", 5: "受容・保留・修正要求、最新案・旧案、条件付き受容、複数の意味を含む反応"}
PREFREEZE_LOG = [{"case": "e30", "what": "別解（項目のない op_request）を外した", "why": "書いた別解が出力仕様（op_request は item が必須）と矛盾していた。期待状態の書き誤りで、実装の変更ではない。送信前・固定前の訂正"}]
AUTHORING = {"author": "開発担当（Claude）。2026-12-15、consensus_w5 の実装と I′ の指示文を固定した後、送信前に作成",
             "independence": "独立した書き手・実利用者の発話ではない。表現の多様性の小さな診断で、汎化性能の推定ではない",
             "not_used_for": "新規50発話は、指示文の例示・実装の調整に使っていない（実装のハッシュは protocol/code_fixed_before_authoring.json）",
             "existing30": "v4 の評価草案（開発例）。v4 の検証・変換とモックの開発に使った。指示文の規則の例と語が重なるものがある（東西・池のそば・テーブル・最初の状態 など）"}


def new_cases():
    out = []
    for p in PAIRS:
        for side in ("a", "b"):
            c = p[side]
            out.append(dict({"key": f"{p['pair']}{side}", "pair": p["pair"], "side": side, "group": p["group"], "cat": f"G{p['group']}", "ctx": p["ctx"], "speaker": p["speaker"], "pre": list(p["pre"]),
                             "select": p["select"], "term": p.get("term", False)}, **c))
    return out


def all_cases():
    return [dict(c, set="existing30", term=c.get("term", False)) for c in EXISTING] + [dict(c, set="new50") for c in new_cases()]
