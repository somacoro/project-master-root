"""pw-dev-v28（開発版。今回の実施版。恒久採用は未決定）: 選択規則②（自動の存在下限を順位用の未達数から除く）と、受け側・実行処理の局所修正。v27 以前のモジュールは変えない。

  origin28    … 最低水準の由来の分類（発話の節・構造化根拠・生成経路）
  interpret28 … I′ の応答の受け側の局所修正（許容・非必須・単独の重視・台数・部分棄却・由来の付与）
  records28   … 人物別記録（明示の水準を、自動の存在下限・弱い言い直しで置き換えない）
  select28    … 選択規則②の順位（①の未達数・①の第一候補も残す）
  pipeline28・support28・downstream28 … pipeline26・support26・downstream26 から機械的に作った接続（analysis/spatial_step2_pw_v28_gen.py）
  control28   … 予備と本比較の承認・上限（単位別と全体）・条件・停止
  match28     … B の採点表の保存と読み直し（①・②の両方）
  evaluate28  … 評価側だけの集計（支援側へは戻さない）
"""
ORIGIN28_VERSION = "pw-origin-v28"
INTERPRET28_VERSION = "pw-interpret-v28"
RECORDS28_VERSION = "pw-records-v28"
SELECT28_VERSION = "pw-select-v28"
CONTROL28_VERSION = "pw-control-v28"
MATCH28_VERSION = "pw-match-v28"
RUNNER28_VERSION = "pw-runner-v28"
TRANSPORT28_VERSION = "pw-transport-v28"
CAMPAIGN28_VERSION = "pw-campaign-v28"
EVALUATE28_VERSION = "pw-evaluate-v28"
