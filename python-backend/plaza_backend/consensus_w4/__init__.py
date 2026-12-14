"""pw-dev-v4（開発版・未採用）。v3（consensus_w3）は変更せずに読み込み、次を別の版として足す。

  eventlog   … 確定済みイベントの記録と再生（発話ID・人物ID・基準案ID・イベントID・抽出元・版の対応）
  extract4   … 数量・対象・範囲の検証（未対応の物体・未定義の場所を敷地全体のベンチ追加に変換しない）と、復元の読み分け（水準／場所・形）
  records4   … イベントIDごとに一度だけ適用する記録。使えない操作目標で既存の十分性・希望を置き換えない
  select4    … 復元の読み分けを扱う採点と、各選択処理へ実際に渡った設定（実効設定）の記録
  pipeline4  … 確定イベントを再生する支援処理（公開入力だけ）。方式ごとに選んだ案を同じ基準配置から独立に適用して照合する
  roles      … 役割別の入力（支援側・本人役・評価側）。本人役の入力から方式名・重み・順位・採点などの内部設定を除く
  iprime2    … 実LLM抽出器 I′ の新版の入出力仕様・指示文案・検証・イベントへの変換（今回は送信しない）
  dialogue4  … 最大案数・受容による終了・途中時点の保存を持つ対話ループの骨組み（本人役・I′ は注入する関数。今回は台本とモックだけ）
"""
PW4_VERSION = "pw-dev-v4"
EVENTLOG_VERSION = "pw-eventlog-v1"
EXTRACT4_VERSION = "pw-extract-validate-v1"
RECORDS4_VERSION = "pw-records-v4"
SELECT4_VERSION = "pw-select-restore-aspect-v1"
PIPELINE4_VERSION = "pw-pipeline-replay-v1"
ROLES_VERSION = "pw-roles-u10-v2"
IPRIME2_VERSION = "pw-iprime-v2-spec-draft"
DIALOGUE4_VERSION = "pw-dialogue-loop-v1"
