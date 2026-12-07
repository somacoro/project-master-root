# ステップ2 v1: 個人別の希望 → 共有・調整 → 共有案（最小経路）

> **2026-12-06の位置付け**: このフォルダは2026-12-05の旧情報条件による開発接続確認。理想図由来候補を支援側が持つため、新しい非公開理想図条件の主実験に適合済みではない。実装・結果の本文を保持し、現行の入力条件と実行前ゲートは[比較計画](comparison_plan_and_api_estimate.md)、改修・比較タスクは[研究計画](../research_plan.md#tasks)を参照する。

作成: 2026-12-05。**二人・ベンチ2〜3台（＋露店1）の最小例で、希望の記録・共有案の生成・反応・再提案・終了を一周させた実装と無料確認の記録**。API 呼び出し 0、新規課金 0。

## これは何で、何ではないか

- 構造化イベントと、表現を限定した日本語規則（ja-rules-v1）で動かした**接続確認**。利用者役は台本（規則）で、反応も台本で決めた。
- **ステップ2の性能評価・合意形成支援の有効性の検証ではない**。比較条件・ペルソナでの比較は未実施（計画と見積りは [comparison_plan_and_api_estimate.md](comparison_plan_and_api_estimate.md)）。
- 構造化入力・台本・規則解釈の成功を、自然な対話での理解性能と報告しない。日本語規則で否定や向きの訂正を逆・別の意味に読む誤りを開発中に見つけて直した（[dev_changes.md](dev_changes.md) C7・C8）ことも、規則解釈の限界の例として残す。
- ステップ1の例（5配置）と、このフォルダの5例・解釈例は、以後すべて**開発データ**。比較には新しい例を実行前に固定して使う。

## 文書

| 文書 | 内容 |
|---|---|
| [method.md](method.md) | 入出力、記録の型、関係の定義、目的関数・制約・最適化、対応づけ、評価、式とコードの対応、参考／自前／再実装／未検証の区別、文献表 |
| [results_2026-12-05.md](results_2026-12-05.md) | 5例の通し確認と6項目、規則解釈、割当（ハンガリー法）の整合、規模診断、Unity 表示確認、テスト、開始時との照合 |
| [dev_changes.md](dev_changes.md) | 開発中の方法・規則・例の修正（理由と影響） |
| [comparison_plan_and_api_estimate.md](comparison_plan_and_api_estimate.md) | 12/16 までの比較の条件・固定事項、LLM／ペルソナ接続の入出力・プロンプト案・呼び出し・見積り・開始条件（未承認） |
| [unity_display/README.md](unity_display/README.md) | 共有案・復元配置の Unity 表示確認（一時複製の専用テスト） |

## コードと入力口（すべて新規。既存ファイルは変更していない）

| 役割 | ファイル |
|---|---|
| 版の定数 | `python-backend/plaza_backend/consensus/__init__.py` |
| 共有シーンと物体対応（obj-corr-v1） | `.../consensus/model.py` |
| 個人別の記録（person-pref-v1）・所有者検証・候補 | `.../consensus/prefs.py` |
| 関係の測定（pref-rel-v1、三者関係 between を含む） | `.../consensus/relations2.py` |
| 共有案の生成（compromise-v1。再構成器とは別） | `.../consensus/compromise.py` |
| 限定した日本語規則（ja-rules-v1） | `.../consensus/parse_ja.py` |
| 反応・再提案・終了（consensus-session-v1） | `.../consensus/session.py` |
| 一対一対応（assign-hungarian-v1）と評価 v2（step1-eval-v2） | `.../consensus/assign.py`・`evaluate2.py` |
| 例・台本・利用者役の規則 | `python-backend/analysis/spatial_step2_cases.py` |
| ランナー | `python-backend/analysis/spatial_step2.py`（run / parse-examples / assign-compare / scale / unity-export） |
| テスト | `python-backend/tests/test_spatial_step2.py`（17件） |

旧研究の凍結（`plaza_backend/*.py` 非再帰）とステップ1の凍結 sc1（`plaza_backend/spatial/*.py`・ステップ1のランナー・例）の列挙に入らないよう、新設は `plaza_backend/consensus/` と新しいランナーに置いた。ステップ1の抽出・関係・再構成・評価器・描画は**読むだけ**で使い、変えていない（照合は [results §8](results_2026-12-05.md#8-開始時との照合と変えていないもの)）。

## フォルダ

| パス | 内容 |
|---|---|
| `cases/<case>/public/` | 支援側が受け取るもの: 公開条件 `spec.json`、共有の初期配置 `shared_initial.json`、各人の理想図 `ideal_<p>.png`（画像だけ） |
| `cases/<case>/evaluator_only/` | 利用者役・評価者だけが読むもの: 理想配置 JSON と非公開の許容条件 `person_<p>.json`、ラベル付きの図 |
| `runs/run_20261205_035304/` | **最終の実行**（以下の結果はこれ）。`summary.md`・`results.json`・`run_log.json`・`env.json`（版・パラメータ・コードのハッシュ）・`parse_comparison.json`、例ごとの `structured/`・`ja/`（`session.json` に全イベント・案・記録、`evaluation.json`、図） |
| `runs/run_20261205_0336*`〜`0351*` | 開発中の実行（修正前の記録。[dev_changes.md](dev_changes.md) と対応） |
| `parse_examples/` | 単発の解釈例 11 件の入出力 |
| `assign_compare/` | 旧の全順列とハンガリー法の整合 |
| `scale_diag/`・`scale_diag_v1_1/` | 規模診断（v1 は元配置の作成誤りを含むまま保存、v1.1 で修正。[results §5](results_2026-12-05.md#5-規模の診断7台10台)） |
| `unity_display/` | 表示用の配置 JSON、一時複製の PlayMode テストの結果・画像・テストのコード |
| `test_logs/` | 今回のテストのログ（ステップ2 17件、ステップ1 17件、バックエンド全体 472件） |

## 12/8 に示せるもの（実装済みの範囲）

- 一部が競合する二人の例（s2_partial）: `runs/run_20261205_035304/s2_partial/structured/panel_P001_small.png` → `panel_P002_small.png`（A の理想図・B の理想図・共有案）。A の「露店を木1にもう少し近づけて」で露店と木1の距離が 3.75 m → 3.47 m になり、両者の希望（A ≤2.5 m、B ≥5 m）は未充足のまま、非公開の許容条件の範囲で両者が受容した。
- 不可条件が両立しない例（s2_hard_keep）: 案を出さず `no_agreement`（`hard_limits_incompatible`）と確認の問いを記録し、上限で終了。
- Unity での表示（一時複製・コードによる表示切替）: `unity_display/capture/s2_partial_P002_agreed_primitive_oblique.png` ほか。実際の F8 キー・作業中の Editor での表示は未確認。

## 再現

```
cd python-backend
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2.py run              # 5例×構造化/日本語＋確認用の例
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2.py parse-examples
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2.py assign-compare
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2.py scale --scale-version v1.1
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2.py unity-export      # 最新の run を使う
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python -m unittest tests.test_spatial_step2 -v
```

`run` は実行のたびに `runs/run_<時刻>/` を新しく作る（上書きしない）。生成器は乱数の種を固定しており、同じコードなら同じ案になる（最終の実行の直前の2回と、案・終了が一致することを確認）。Unity の表示確認の手順は [unity_display/README.md](unity_display/README.md)。
