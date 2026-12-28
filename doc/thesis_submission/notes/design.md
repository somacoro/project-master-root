# 第5章の出典と照合範囲

提出本文の作業用メモ。PDFには含めない。2026年12月21日参照、参照時のリポジトリHEADは `e0faa65a78bfbd7937fe8bea7665b3e0ccc53f13`。未追跡分を含む手元の保存記録を参照しているため、主要ファイルのSHA-256先頭16桁を併記した。研究プログラムは再実行していない。

以下の研究記録の相対パスは [選好重みの研究資料](../../research/spatial_consensus/step2_v2/pref_weights/) を起点とする。版の順と本文の順は異なる。記述に食い違いがある場合は [実験索引の訂正](../../research/spatial_consensus/experiments.md)、各実行の入力、出力、該当する採点処理を参照する。表「研究課題と評価の単位」は下記の条件から構成した。比較と評価の単位を示す表であり、実験数を合計しない。

## 5.1 発話解釈の検証

- `v5/method_pw_v5.md` §8、`v5/results_v5_2026-12-15.md` §§4–6、[訂正箇所](../../research/spatial_consensus/experiments.md#sc2pw-v5-review)。開発例30発話は境南のG4。新規50発話はL字型で、発話対P01からP25までを五群に分けた。本文のベンチ総数・増分の2文は `v5/iprime3/protocol/items_public.json` のP12a・P12b。ベンチ2台の基準案はLS1。
- `v5/iprime3/protocol/design.json`（`3d69b6207e157ce4`）と `v5/iprime3/evaluator_only/gold.json`（`692096ca37130835`）の `authoring`、各例の `gold`・`alts`・`expect` が作問者、許容解、更新状態の根拠。方法書の「人手」はそのまま引用しない。作問と期待値の作成は開発担当AIで、独立の人手注釈ではない。`v5/iprime3/evaluator_only/call_map.json`（`eff5b4523597f366`）では新規例22/50で確認反復の送信が先。主評価と確認の名称を固定し、送信時系列と区別する。
- 採点は `v5/iprime3/runs/pw-i3-20261215a/evaluator_only/` 内の `score_by_call.json`、`score_pairs.json`、`score_summary.json`。処理は `python-backend/analysis/spatial_step2_pw_v5.py` の `score_against`、`score_evidence`、`score_run`。比較する処理ごとに分母が異なる。抽出は50・50・30、発話対は25、配置の選択は主評価・確認それぞれ36、終了は新規各10と既存3。選択対象外の発話を失敗に含めない。

## 5.2 配置選択の比較

- `v6/method_pw_v6.md` §2、`v6/results_v6_2026-12-15.md` §2、`v6/supp_v5/evaluator_only/supp_rows.json`（`6a846762d25839e5`）、同 `supp_summary.json` と `supp_details_by_call.json`。指定36発話の2反復は同じ340候補を用いた事後再評価。事前の方式内の解釈比較と、事後の同じ解釈に基づく方式間比較を区別する。
- 差分の式は `python-backend/analysis/spatial_step2_pw_v6_supp.py` の `focus_of`、`reference_wishes`、`physical_on_reference`、`levels` と保存済みの物理量の読み方を整理した。14発話の重点項目は期待解釈で特定し、L1・L2・L3では比較先が直前案。等重み案との差は別に評価する。6席から9席の例は式の説明用の仮定。
- `v7/method_pw_v7.md` §7、`v7/results_v7_2026-12-16.md` §6、[訂正箇所](../../research/spatial_consensus/experiments.md#sc2pw-v7-review)。`v7/runs/pw-v7-20261216a/diag39/` の `diag39_rows_as_preregistered_2items.json`（`6b50c33578ee939b`）と `diag39_rows_main_3items.json`（`da569bc879bd0883`）を分ける。当初の「中央」は範囲未定義のため保留。全域の座席を足した3項目は人工の追加であり、27通りは独立した対話数ではない。340件と376件はいずれも同じL字型の第1案が基準。36格子点での選択と、ベイズ更新後の期待重みによる選択を混同しない。
- `v18/results_v18_2026-12-21.md` §§6.1–6.3、`v18/runs/pw-v18-20261221a/v5/v5_cs.json`、`v18/supplement/evaluator_only/rank_review_2026-12-21.json`（`d9fbf8e6881a50b4`）。後者と同じディレクトリに5履歴の候補表がある。CS0のBの提示案列を固定した再採点の事後照合。拡張CS1を調べたのはH_devだけ。14組は同一履歴・同一候補を含み、順位が変わる候補数、同点を除いた厳密な逆転対数、最上位群の構成、同点処理後の選択、編集適用は異なる量。H_devのCS1第1・2巡にある編集反映上の疑義を理由に、事後分析の範囲を採点結果までに限定した。独立評価や全対照の合格を主張しない。

## 5.3 本人役との対話

- 市の一次資料は武蔵野市環境部緑のまち推進課『[境南ふれあい広場公園 ふれあいWORKSHOP通信 No.3](https://www.city.musashino.lg.jp/_res/projects/default_project/_page_/001/046/026/WORKSHOP3.pdf)』（2024年11月14日発行）p.1の第3班・第4班。発行者はp.2。[市の開催記録](https://www.city.musashino.lg.jp/gomi_kankyo/midori_koen/1046026.html)では第3回が2024年10月13日。第3回の通信が掲載している第2回の班別ゾーニング案を参照した。文献キーは `musashino2024`。後日の整備案や個人の発話記録とは区別する。
- [班別資料の整理](../../ideal_image/sakaiminami/README.md)、`v6/method_pw_v6.md` §§4–6、`v6/r2/protocol/design.json`（`24f4a50f652ea055`）、`v6/r2/persona_and_evaluator_only/` の `G3/persona_spec.json`、`G4/persona_spec.json`、`assets.json`。表「実験で本人役に与えた受容の必要条件」の閾値は実験用。本人役には自作の模式図と公開案の俯瞰図を提示した。原資料の図の送信や3D表示を行ったと書かない。
- 実行は `v6/r2/runs/pw-r2-20261215b/`。照合基準は `v6/r2/protocol/collation_brief.md`、同 `design.json` の `collation_standard`。実行先の `evaluator_only/` に `score_summary.json`（`f626fce0ec77958e`）、`score_by_dialogue.json`、`chain_summary.json`、`utterance_rows.json`、`collation/`。採点は `python-backend/analysis/spatial_step2_pw_v6_r2_eval.py` の `score_dialogue`。初発は6件、提示案への反応は120件、抽出の技術失敗3件を除いた受容の照合対象は117件。対話と反応と全発話で分母が異なる。Eは計算のみ。AとBの各3対話は提示後の反応が異なり得る。AI照合と私的条件の充足は別の評価である。

## 5.4 履歴を固定した再評価

- 終了規則は `v7/results_v7_2026-12-16.md` §3と `v7/runs/pw-v7-20261216a/accept/evaluator_only/accept_summary.json`（`bc9ba22f00bfef81`）、同 `accept_rows.json`。実行時V0と変更後V1で提示案、発話、照合ラベルは同じ。新しい対話の結果とは数えない。
- ベンチ移動は `v10/results_v10_2026-12-19.md` §§1.5–1.7、5と `v10/runs/pw-v10-20261219a/r2b/rebuild/r2b_INT-C.json`（`4e331277781c424a`）。初発からの再構築を用い、当該巡だけの変更と区別する。距離閾値の根拠は `v9/results_v9_2026-12-19.md` §5、`python-backend/plaza_backend/consensus_w9/move9.py` の `EDGE_THETA_M` と `EDGE_TIE_M`。西辺への接近と移動後の位置関係の達成を分ける。
- 候補拡張は `v11/results_v11_2026-12-20.md` §§5–6、`v11/runs/pw-v11-20261219a/p002/p002_summary.json` と `v11/runs/pw-v11-20261219a/expand/expand_summary.json`（`1858b8353b198879`）。第2案のG3-k02における抽出失敗を残したX0、原文を補うX1、追加の解釈を変えたS-act・S-cond・S-netを区別する。既存5,479候補、対象を移動し2台を増設できる18,964候補、置き場を18か所増やした13,057候補。候補数は名指しされた個体を区別するため、物理配置の種類数と異なる。3条件の両立は通路の確保も全ての希望も保証しない。

本文に未実施の統合比較は含めない。今後の結果は同じ発話・候補条件に対する比較か、提示後に応答を取り直した対話かを確認し、対応する節の対象と分母を明記して追加する。
