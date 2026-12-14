"""pw-dev-v5（開発版・未採用）。v4（consensus_w4）以前は変更せずに読み込み、次を別の版として足す。

  iprime3    … 実LLM抽出器 I′ の新版（pw-iprime-v3）。入出力仕様・指示文・検証・イベントへの変換。
               数量と向き（追加・削減・合計・現在値の維持）、物体の番号、数字の根拠、複数範囲、反応の対象案、条件付き受容、
               比較の形（明示・間接）と持続性（継続・今回限り・未確定）、比較の相手のない重視を区別する
  eventlog5  … 確定イベントの記録に、発話ごとの解釈の状態（技術失敗・未対応・部分理解・矛盾・確認待ち）を足す
  records5   … 持続性が未確定の比較・比較の相手のない重視・下限の表明を、継続的な重み更新に使わずに保持する
  select5    … 削減の数量つき操作目標の達成判定（v3・v4 は追加だけ）
  reactions5 … 反応の対象案と、無条件の明示受容だけによる終了判定（旧案の受容・条件付き受容・保留や修正要求との併存・無回答・解釈失敗・技術失敗を受容にしない）
  pipeline5  … 上を通す支援処理（公開入力だけ）。終了判定の根拠を保存する
  ingest     … 履歴つきの I′ の入力生成と、出力の検証・変換・確定（実LLM診断と対話で同じ経路）
"""
PW5_VERSION = "pw-dev-v5"
IPRIME3_VERSION = "pw-iprime-v3"
EVENTLOG5_VERSION = "pw-eventlog-v2"
RECORDS5_VERSION = "pw-records-v5"
SELECT5_VERSION = "pw-select-quantity-direction-v1"
REACTIONS5_VERSION = "pw-reactions-termination-v1"
PIPELINE5_VERSION = "pw-pipeline-replay-v2"
INGEST_VERSION = "pw-ingest-history-v1"
