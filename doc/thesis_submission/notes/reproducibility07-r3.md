# 第7稿修正版3　改訂箇所の出典と照合方法

2026年12月23日。印刷ページを使用。作業原稿の notes/ から参照する。[07-r2の出典記録](reproducibility07-r2.md)を引き継ぎ、ここでは差分に限る。[照合値90件](inputs-draft07-r3.sha256)のパスはリポジトリ直下が基準。研究コードの実行や候補の再採点は行わず、以下の保存値を照合した。

## 6.4節 p.39 と表4.3 p.17

基点は [旧本人役対話の保存先](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/)。[結果書](../../research/spatial_consensus/step2_v2/pref_weights/v6/results_v6_2026-12-15.md)の「評価に入った希望」と単位の検証の説明を参照した。対話は r1A、r1B、r2A、r2B、r3A、r3B の各10巡。反復ごとに初発を共有し、実際の対話はAかBで進めた。同じ履歴に対する三方式の採点を独立した対話として数えない。

- [対話別の採点](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/score_by_dialogue.json) の `abe_by_round[].weights` を方式ごとに人物と項目で数えた。`dialogues/<対話>/support/rounds/round0.json` ～ `round9.json` の `round.selection` 内で各方式の重みと選択案の人物別の採点も照合。三方式のそれぞれでG3は seats のみ60巡（重み1）、G4は lawn_area のみ31巡（1）、lawn_area と seats が29巡（各0.5）。終了時だけならG4は3対話ずつで、結果書と整合する。rest_seats はいずれの方式でも両者とも0巡。項目名 seats は各発話に応じた評価範囲を持つ。
- 初発は `support/outputs/r{1,2,3}-open_I_G3-open.json`、検証は `openings/r{1,2,3}.json`。東西の木の近くに各3席以上を求めた。実装は python-backend/plaza_backend/ 以下の `consensus_w5/iprime3.py` の UNIT_ITEM と E6（46、253–254行）。「席」は seats に対応し、rest_seats との組合せを除外する。後の保持例は `dialogues/r1B/support/rounds/round2.json` の `round.records_after.G3.wishes` の東西の maintain。維持の方向には満足度が定義されない（`consensus_w2/extract2.py` 72行付近）。人物別モデルから評価に渡す箇所は `consensus_w6/pipeline6.py` 147–155行。
- 私的条件の充足は対話別採点の最終案 `proposals[-1].per_person.G3.private_conditions.conditions` の G3-c2・G3-c3 で別に確認した。東西それぞれの閾値は3、6対話とも両方で達成。表4.3の69席は境南の尺度の上限。実際に重みを付けた項目にも、本人役の必要数量にも読み替えない。この結論は当時の6対話の選択に限る。保存対話の別条件での事後再評価には適用しない。

## 梗概 ii・iii・iv、本文 pp.2、6

- ii・iv と表6.8（p.38）は[集約設定の事後分析](../../research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md)と照合。L字型の36発話で、元の τ＝0.05 は B–E の選択差0、τ＝0.025 は2、厳密最大は A–B の選択差0。21発話は方式間で評価入力等が共通、15発話は候補別再計算。同じ集約設定での方式間の一致を述べている。
- iii は第5章5.1節と第6章6.1節に対応。5種類各5対の作例を使い、許容した解釈と発話ごとに照合した。作例の対をまとめて入力したことや、自由対話一般の精度を意味しない。
- 第1章1.2節・第2章2.4節の例は、[L字型の発話別記録](../../research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_rows.json) の主評価で PB が rest_seats を優先した2発話（P09b・P20a）と図6.1、表6.2、pp.32–33、結論p.49に対応。等重みで選んだ案に比べて東の木の近くは9席のまま、PAの総座席数は3席増え、PBのイベント面積は39 m²減った。直前案からなら木の近くは3席から9席へ増えた。境南の6対話とは別の環境である。

## 既存の引用との対応

- [Konishiら・文献12](https://aclanthology.org/2026.findings-acl.1398.pdf#page=3) 3.2–3.3節、式(4)・(5)。数値提案と発話による相手の選好推定。本研究の支援側が選んだ案は本人の提案として重み更新に使わない。未公刊修論の表5・式(9)は[別の参照元](review04-r1.md)。
- [Ghavamiら・文献18](https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf#page=4) 3.2節、式(4)、4.2節、5節。土地利用案の選択と適地度から利得等への係数を推定し、案の修正や他者の受容確率の提示を支援する。入力、推定対象、選択への利用を区別した。
- [Hanら・文献22](https://doi.org/10.1109/TVCG.2026.3679103) は手元の原論文「Han_XRオフィス共同設計.pdf」pp.4453–4454、4457で折衷案の提案と参加者による家具操作を確認。原文のSHA-256は 590f5ea7e2bed572c18f69c095090824d0f96bf5e8a07ebc12937c835f252cb3。
- [Zhouら・文献24](https://arxiv.org/pdf/2402.17161#page=6) は住民役の議論、計画者役による修正、式(5)の土地利用の種類と距離による満足度に対応。以上の比較は本文で既に扱う研究の範囲に限る。文献の追加や優先権の判定はしていない。
