# 発表用の図表と場面画像

作成日: 2026-12-02。実験の追加実行は行わず、保存済み記録の集計図と説明用の概念図を用意した。SVGはベクトル図、PNGは貼り付け用。同じ図を二つの形式で保存している。

| ファイル | 用途 | 根拠・キャプション |
|---|---|---|
| [c2_paired_success.svg](c2_paired_success.svg) / [PNG](c2_paired_success.png) | 本編8 | 「C2途中結果。4条件がそろったR1〜R4×3配置の12ブロック、受容区間あり21機会／条件の記述集計。N2、S2、H16、M11。C3未実行・事前登録の判定なし。」 |
| [c2_paired_success_data.json](c2_paired_success_data.json) | 図の数値・出典照合 | 元CSVの抽出条件、件数、元ファイルのSHA-256を記録 |
| [method_flow.svg](method_flow.svg) / [PNG](method_flow.png) | 本編5 | 「現行方式の処理。LLMは意味の構造化、距離計算・推定・Sの候補選択はPython。」概念図で実験結果ではない |
| [scope_example.svg](scope_example.svg) / [PNG](scope_example.png) | 本編2 | 「同じ距離評価でも、明言された適用範囲によって別物体へ持ち越せるかが異なる。」作成した例示であり実ログ引用ではない |
| [legacy_scene_preview.png](legacy_scene_preview.png) | 本編1の任意の参考画像 | 「旧版の場面表示」。現行距離UIのスクリーンショット、実機の確認、人実験の証拠として使わない |
| [legacy_scene_provenance.json](legacy_scene_provenance.json) | 旧画像の由来 | 元画像パスとハッシュ、撮影日時・現行版との一致が未確認であることを記録 |

## 結果図の読み方

元データは[opportunity_stages.csv](../../../research/distance_v1/dist-C2-t0/failure_diag_v1/opportunity_stages.csv)、結果の説明は[C2結果§3.2](../../../research/distance_v1/c2_results_2026-12-02.md)。`persona∈R1〜R4`、`trial=t0`、`defined=1`を抽出し、各条件21機会・成功2/2/16/11を再計数した。対応するのはペルソナ・配置のブロックであり、各条件の発話履歴が同一という意味ではない。

33機会を分母とする予定全体の集計と混ぜない。Hは予定全体では17/33、図では16/21。図は記述用で、信頼区間・有意差を新たに算出していない。実利用者の人数・成功率でもない。英語ラベルのSは数式選択、H/MはLLM選択を表す。

## 再生成

リポジトリ直下で、ReportLabを含むPython環境を使って実行する。

```sh
/Users/coro/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 doc/presentations/2026-12-08/assets/generate_assets.py
/Users/coro/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node doc/presentations/2026-12-08/assets/render_assets.mjs
```

1本目はSVG・集計JSON・旧画像のコピーを作る。2本目はローカルのsharpを使ってSVGをPNGへ変換する。別環境では同じライブラリを利用できる実行パスへ読み替える。元CSVが更新された場合、期待件数との照合で停止するため、数値・対象範囲を確認してから図を更新する。

論文の図を転載した素材は含めていない。使用する場合は各論文メモの一次資料から図番号と出典を確認する。現行Unity画面を新しく撮影した画像はまだ含まない。
