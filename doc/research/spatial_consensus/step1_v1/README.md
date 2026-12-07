# ステップ1 v1: 理想配置の俯瞰図 → 関係抽出 → 関係JSON・短文 → 配置再構成 → 評価

作成: 2026-12-04（夜）。**統制された俯瞰配置図での画像経路を実装・確認した記録**。API 呼び出しなし。

- 結果: [results_2026-12-04.md](results_2026-12-04.md)（完走と品質の判定、誤差、失敗、制限、課金が必要な範囲）
- 手法選定: [method_selection.md](method_selection.md)（参考論文・公式実装の URL、使うもの、区分、理由、制限）
- 次段階への引き継ぎ: [handoff/handoff_to_step2.md](handoff/handoff_to_step2.md)、スキーマ例 [handoff/preference_schema_example.json](handoff/preference_schema_example.json)

## コードと入力口

| 役割 | ファイル | 読むもの |
|---|---|---|
| 画像生成器 | `python-backend/plaza_backend/spatial/render.py` | 元配置（`cases/*/truth/layout.json`）と公開条件 |
| 画像抽出器 | `.../spatial/extract.py` | `cases/*/public/` の画像と公開条件だけ（メタデータ・ファイル名・ケースIDは使わない） |
| 関係・短文 | `.../spatial/relations.py` | 観測（または補助経路では配置JSON） |
| 再構成器 | `.../spatial/reconstruct.py` | 関係JSONと公開条件だけ（可動物体の座標が入っていれば拒否） |
| 評価器 | `.../spatial/evaluate.py` | 元配置と各出力 |
| 次段階のスキーマ | `.../spatial/preference.py` | 関係JSON |
| ランナー | `python-backend/analysis/spatial_step1.py` | — |
| テスト | `python-backend/tests/test_spatial_step1.py`（17件） | — |

既存の `plaza_backend/*.py`（旧研究の凍結対象）・通信DTO・本番設定・Unity は変更していない。凍結の列挙は `plaza_backend/*.py` を非再帰で照合するため、新設はサブパッケージ `spatial/` に置いた。

## フォルダ

| パス | 内容 |
|---|---|
| `cases/<case>/public/` | 公開条件 `spec.json`、入力画像 `input.png`（劣化版 `input_degraded.jpg`） |
| `cases/<case>/truth/` | 元配置 `layout.json`、事前の期待 `expected.json`、人が見るラベル付き画像（抽出器の入力ではない） |
| `protocol/` | 評価条件 `eval_protocol_step1_v1.json`（最初の実行前に固定）、開発中の方法修正 `dev_changes.md` |
| `freeze/` | 確認例の実行前の凍結（コード・評価条件・例のハッシュ）`freeze_sc1-576281ad27e1.json` |
| `runs/dev_20261204_200401/` | 開発例の最終実行 |
| `runs/confirm_20261204_200416/` | 確認例（凍結一致で1回だけ実行）。`posthoc_set_agreement.json` は凍結外の事後再集計 |
| `runs/*/<case>/<variant>/` | `observation.json`（抽出の原出力）、`relations.json`・`relations_text.txt`・`text_check.json`、`recon_metric.json`・`recon_coarse.json`（＋既存形式の `recon_*_scene.json`）、`eval.json`、画像（`extracted.png`・`recon_metric.png`・`compare_metric.png`・`input_vs_recon.png`・`recon_coarse_alt*.png`） |
| `runs/*/<case>/json_aux/` | JSON 補助経路（正解JSONから直接。別集計） |
| `runs/*/env.json`・`run_log.jsonl`・`results.json`・`summary.md` | 版・コードハッシュ・コマンド・ログ・集計 |
| `validation_checks/` | 欠損・NaN・漏洩・矛盾・衝突・敷地外・位置関係なしの入力層の確認 |
| `handoff/` | 次段階への引き継ぎ |

## 代表的な画像（12/8 に示せるもの）

- 入力と復元の並置: `runs/confirm_20261204_200416/cf_ring_stall/clean/input_vs_recon.png`（劣化版は `.../degraded/`）
- 元配置（薄色）と復元（濃色）の重ね合わせ: `runs/confirm_20261204_200416/cf_point_sym/clean/compare_metric.png`
- 短文レベル（coarse）の関係だけを満たす別配置: `runs/confirm_20261204_200416/cf_ambiguous/clean/recon_coarse_alt1.png`〜`alt3.png`、`cf_rows/clean/recon_coarse_alt*.png`
- 抽出した関係の短文: `runs/confirm_20261204_200416/cf_rows/clean/relations_text.txt`

画像はすべて独立した2D俯瞰描画で、Unity の画面ではない。

## 再現

[results §8](results_2026-12-04.md#8-再現手順) を参照。

## 追記（2026-12-05）

[結果 §9](results_2026-12-04.md#9-訂正補足2026-12-05-追記上の数値は書き換えていない) に読み違えやすい点の補足を追記した: 確認は独立な配置 5（主）＋劣化版 5（補助）、246/246 は抽出した関係レコードの値と復元の充足で再現率ではない、再構成の入力は関係 JSON（短文の自然言語解釈ではない）、保存した例の可動物体は最大 4、metric の関係はアンカーからの距離＋方位を含む、テストのログは当時保存していない（12/5 に再実行して保存）。ステップ2は [step2_v1](../step2_v1/README.md)。このフォルダのコード・例・凍結・原結果は変えていない。
