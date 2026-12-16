"""pw-dev-v7（開発版・未採用）。v6（consensus_w6）以前は変更せずに読み込み、次を別の版として足す。新規の研究 API は使わない（保存した記録の再生と無送信の確認だけ）。

  fast7      … 結果を変えない高速化（最大連結成分の計算、範囲つきの芝生の値だけを数える経路）。旧版と同じ値になることを照合してから使う
  interpret7 … I′ の出力の検証と変換の局所修正（木の近くの席の単位「席」、最低水準・現在量の維持の読み取り、個別の物体の移動の依頼）。I′ の指示文・出力仕様は v5 のまま
  records7   … 人物別の記録に、最低水準・維持の下限（水準）と、個別の物体の移動の依頼を足す。重みの更新・尤度・重み仮説は v6 のまま
  select7    … 水準の未達数と移動の操作目標を、操作目標の未達数と同じ段で数える採点。効用・集約 F・編集費用 M・評価尺度・同点規則は v5 のまま
  reactions7 … 受容の判定（既出希望の再言及・今後の変更についての条件・新しい変更要求・既出と確認できない内容を分ける）
  move7      … 個別のベンチの特定（公開の目印からの距離）と、移動の診断（向き・芝生の縁・木の近くの席・南の席・周囲の空き）
  context7   … 公開の場面・設定・提示済みの案から、評価器と解釈の文脈を作る（fast の有無を選べる）
変えないもの: ベイズ更新の規則・尤度・重みの初期分布・人物間の集約・編集費用・評価の尺度・候補生成の基本規則・I′ の指示文（pw-iprime-v3）。
"""
PW7_VERSION = "pw-dev-v7"
FAST7_VERSION = "pw-fast-equal-v1"
INTERPRET7_VERSION = "pw-interpret-unit-level-move-v1"
RECORDS7_VERSION = "pw-records-v7"
SELECT7_VERSION = "pw-select-level-move-v1"
REACTIONS7_VERSION = "pw-reactions-restatement-v1"
MOVE7_VERSION = "pw-move-diagnostic-v1"
