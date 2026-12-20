"""本比較に向けた空間表現・編集権限・追加物体・候補生成の開発版（pw-dev-v13 前半。未採用）。v12 以前のファイルは変えず、別版として足す。

  registry13    … 物体の種類の共通定義（登録・寸法・形・被覆・接頭辞・測定できる項目）、環境ごとの利用可否と編集権限（種類別・個体別）、置き場の生成（固定の公開環境だけから作る）
  geometry13    … 部品（地上の占有・上部の被覆）つきの幾何。参照実装 RefScene13 と、同じ値を返す高速版 Scene13。屋根・ステージ・舗装の規則
  permissions13 … 編集の検証・適用・列挙・公開操作仕様。候補生成・編集の適用・FH 形式の編集の検証が同じ関数を通る。ID の台帳と由来
  measures13    … 中央への到達と通過（通常の面・舗装の面）、木の由来別の近傍席、屋根の被覆、ステージと中央の利用空間、設置可能空間。項目表 ITEMS13 と評価器 Evaluator13
  fhops13       … FH に渡す公開操作仕様と、FH 形式の編集の検証（permissions13 を通す）。FH の終了判定・実行は後半

後半（新規項目の解釈・重み更新、FH の終了判定、比較実行、偽通信）が接続する点は registry13.HANDOFF に列挙する。
"""
VERSION = "pw-dev-v13"
REGISTRY13_VERSION = "pw-registry-v13"
GEOMETRY13_VERSION = "pw-geometry-v13"
PERMISSION13_VERSION = "pw-permission-v13"
MEASURES13_VERSION = "pw-measures-v13"
FHOPS13_VERSION = "pw-fhops-v13"
