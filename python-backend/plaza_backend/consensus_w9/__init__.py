"""人物別の選好表現と空間編集を接続する開発版（pw-dev-v9、開発版・未採用）。

v6（R2 の実行経路）と v7（保存記録への別版）のコードは変えない。v9 は、v7 で確かめた改善候補を対話の処理へ個別に切り替えられる形で接続し、
希望の意味と満足度関数の対応、達成条件の重複の数え方、個別のベンチの移動と操作間の優先、地表の種類別の利用可能面積を足す。
規則を全て切った時は v6 と同じ結果になる（照合は analysis/spatial_step2_pw_v9.py replay と tests）。

  rules9      … 個別に切り替える規則の一覧と既定値
  interpret9  … I′ の出力の検証と変換（v7 の単位・最低水準・維持）＋ 希望の意味の追加解釈（取得した経路を記録する）
  records9    … 人物別の記録（v7 に、希望の意味・取得した経路・操作間の優先を足す）
  meaning9    … 存在の希望と、席のまとまりの代理評価（閾値は研究者の設定）
  conditions9 … 達成条件の正規化と、未達の数え方（記録ごと／同等の条件は 1 つ）
  select9     … 採点と選択（v7 の鍵に、数え方と代理評価を足す）
  pipeline9   … 対話の支援処理（公開の入力だけを受け取る）
  move9       … 個別のベンチの移動と操作間の優先（別の担当が実装）
  surface9    … 地表の属性と、地表の種類別のまとまった利用可能面積（別の担当が実装）
"""
VERSION = "pw-dev-v9"
RULES9_VERSION = "pw-rules-v9"
INTERPRET9_VERSION = "pw-interpret-meaning-v1"
RECORDS9_VERSION = "pw-records-v9"
SELECT9_VERSION = "pw-select-conditions-meaning-v1"
PIPELINE9_VERSION = "pw-pipeline-switchable-v1"
