# 第3・4章の出典と照合範囲

提出本文外の作業用メモ。2026年12月21日参照、リポジトリHEADは `e0faa65a78bfbd7937fe8bea7665b3e0ccc53f13`。既存原稿 [第3章](../../thesis_draft/sc_ch3_image_foundation.md)、[第4章](../../thesis_draft/sc_ch4_method_boundary.md) を手掛かりに、課題の導入、観察、提案方式の順で再構成した。下記は [研究資料](../../research/spatial_consensus/) からの相対パス。括弧内は参照時の SHA-256 先頭16桁で、未追跡の結果もあるためコミットのみを版同定に用いない。実験や研究コードの再実行は行っていない。

## 3.1〜3.2 情報の区別と空間関係

- 冒頭の催しと観覧の場面は説明用の仮定。私的条件、公開情報と評価の分離は `step2_v2/method.md` §18 および `step2_v2/stage_b/results_2026-12-08.md`。本人役への情報提示は初期比較で文章、後の第5章の対話では模式図と公開図を含む。
- [統制図の結果](../../research/spatial_consensus/step1_v1/results_2026-12-04.md)（`7986c7876b718c27`）§§1–3,6、`step1_v1/runs/confirm_20261204_200416/summary.md`（`7266715d96e4c0b7`）。確認用の5場面×画質2種。最大位置誤差0.0034 mは細かい関係からの復元。粗い場合の0.45〜2.84 mは解どうしの広がりで，採用した別配置と元図との差0.23〜2.30 mとは別。延べ32個中30個は同じ物体の画質違いも含む。

## 3.3 初期方式

- [初期方式の結果](../../research/spatial_consensus/step2_v2/stage_b/results_2026-12-08.md)（`71b6033aa97e40c0`）§§1–2、同 `report/aggregate.json`（`b21cc6113900788f`）。表 `tab:early-dialogue` は予定16対話の主指標。4固定履歴の補助診断は含まない。[原記録との再照合](../../research/spatial_consensus/experiments.md#sc2b-review-20261215) を併読。別反復での「未記録」という一括説明や、再生成で向きだけを除いたという解釈を採らない。
- 発話と配置は `step2_v2/stage_b/main_real/s2B-main-20261208a/groups/` 以下の次のファイルを参照。発話の引用部分では句読点を含め原文を維持。図 `fig:early-bench` は [TikZ原図](../figures/method_bench.tex) で再構成した説明図であり、実験時の提示図ではない。
  - `b2_shared_distance__r1/RG/support/support_record.json`（`ff146e8d3572a2dd`）の `scene_public.spec`、`proposals` の P001/P002、`events` の A-r1-1 後半。中心 (10,5)、ベンチ3 (11.6718,9.2443) → (10,7.8)、南向き。最初の中心距離は約4.56 m。未到達の反復2と混同しない。
  - `b2_shared_distance__r1/FH/support/support_record.json`（`9df64af0ceee8adc`）の P001、ベンチ3 (10,7.5)。
  - `b4_partial_initial__r1/RG/support/support_record.json`（`c1276be37e21a95b`）の初案後の発話、記録と P004。ベンチ1の方位51.788°。重複の併存を示す記述であり、局所再計算の数値は本文に含めない。

- RGの8対話の生成入力16件の重要度指定は `step2_v2/pref_weights/stageb_trace/stageb_importance_trace.json` の `counts.G_inputs` と `counts.G_importance_nonempty` で確認。受容条件の登録や希望の反復とは別に集計されている。

## 4.1〜4.5 提案手法

基準は `step2_v2/pref_weights/v6/r2/protocol/design.json`（`24f4a50f652ea055`）および同 `v6/method_pw_v6.md`。対話時の規則を説明し、保存履歴に別の解釈を適用した場合と区別した。以下の実装パスは [plaza_backend](../../../python-backend/plaza_backend/) を起点とする。

- 図 `fig:method-flow` は [処理の概念図](../figures/method_flow.tex)。`consensus_w6/pipeline6.py` では実際には発話の記録更新と終了判定が候補の生成・再利用に先立つ。表 `tab:method-record` と本文の説明用発話は規則の例。抽出・記録は `consensus_w5/{ingest,iprime3,eventlog5,records5}.py`、`consensus_w3/records3.py`、`consensus_w6/{convert6,records6,reactions6}.py`。対話時には下限を独立の未達数に含めない。
- 重みの式は `consensus_w/weights.py`、`consensus_w3/records3.py` の `rank_weights`、`consensus_w6/records6.py`。同じ向きの当巡の優先を重複させない規則は対話時の条件。参照文献の小西修論は表5の論点の比較と式(9)の順位重みを区別する。
- 抽出発話と代入例は [代表例](../../research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_representative.json)（`af89d9bd462a603b`）の `P09b#1`、`c090`、話者PB。言語モデルでの抽出は既存の発話対実験、配置の採点は後の再評価。比較のない状態から `rest_seats>event_area` が1件加わる。式 `eq:method-utility-example` はAが選んだ P002_00128 をBの重みで評価する説明計算。9席と530.5 m²は `reference_wishes_llm.A` のPBの値。Bが選ぶのは別の案である。この事例は本人役との対話ではない。
- 測定と置き場は `consensus_w/{scene_w,scenes_pw}.py`、`consensus_w2/{geo,sakaiminami}.py`、`consensus_w3/{env,envs,slots3,candgen3}.py`。共通設定は `SETTINGS_COMMON`。実行時の設定と探索の上限は上記 `design.json` を優先。図や配置の例は3D表示を用いていない。
- 満足度、人物間の集約、同点処理は `consensus_w/select.py`、`consensus_w3/select3.py`、`consensus_w5/select5.py`。二人の効用 (0.9,0.3) と (0.6,0.6) は集約の説明用の人工例。後の候補生成拡張や最低水準の扱いをこの規則へ遡及させない。

次の更新では、対象の対話が同じ規則で行われたものかを確かめる。変更した規則の再評価は、第5章の条件と第6章の結果に対応づけて追記する。新方式を既存の対話に使ったように書き換えない。
