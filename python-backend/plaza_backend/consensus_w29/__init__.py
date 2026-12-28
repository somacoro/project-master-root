"""pw-dev-v29（開発版。今回の実施版。恒久採用は未決定）: 人物別の満足度・維持と許容の解釈・再要求の補正・選択の規則。v28 以前のモジュールは変えない。

  satisfaction29 … 満足度の式  criteria29 … 人物ごとの有効な評価の一覧・明示必須  weights29 … 比較由来の重みと再要求の補正  rerequest29 … 再要求の根拠
  select29 … 採点と選択（候補の配列）  live29 … 実行時の接続（値の測定・改善機会の記録）  interpret29・records29 … 新しい根拠（部分維持・肯定・㎡の数量）の受け側と記録
  iprime29 … I′ の指示・語彙  persona29 … 本人役の順位  pipeline29・support29・downstream29 … v28 から機械的に作った接続（analysis/spatial_step2_pw_v29_gen.py）
  control29・runner29・transport29 … 承認・上限・停止と送信  evaluate29 … 評価側だけの集計（支援側へ戻さない）
"""
INTERPRET29_VERSION = "pw-interpret-v29"
RECORDS29_VERSION = "pw-records-v29"
IPRIME29_VERSION = "pw-iprime-v29"
PERSONA29_VERSION = "pw-persona-v29"
CONTROL29_VERSION = "pw-control-v29"
RUNNER29_VERSION = "pw-runner-v29"
TRANSPORT29_VERSION = "pw-transport-v29"
EVALUATE29_VERSION = "pw-evaluate-v29"
