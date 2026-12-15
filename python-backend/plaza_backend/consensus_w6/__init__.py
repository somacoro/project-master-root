"""pw-dev-v6（開発版・未採用。R2 の実験限定の規則を含む）。v5（consensus_w5）以前は変更せずに読み込み、次を別の版として足す。

  records6   … その場の優先（今回限り・持続性が未確定の比較）の重複と言い直しの扱い。同じ向きの優先関係を、同じ巡に複数回掛けない
  convert6   … I′ の出力からイベントへの変換の局所修正（条件つきの複数範囲の希望を、無条件の継続希望にしない）。I′ の指示文・出力仕様・検証は v5 のまま
  reactions6 … 反応を対象の案ごとに分ける（旧案への保留・修正要求は、最新案への明示受容を妨げない。対象が決まらない反応は判定不能として受容に数えない）
  pipeline6  … 上を通す支援処理（公開入力だけ）。候補 0 件・評価できる希望のない人物を記録する。方式ごとの内訳（人物別の効用・集約・編集費用）を巡ごとに保存する
  persona6   … 本人役の入力・指示文・画像つきの要求本文・出力の読み取り（方式名・重み・候補・採点・他人の私的根拠は入力の経路にない）
  dialogue6  … R2 の対話（初発の共有と方式別の分岐、提示の時点での保存、各案への反応の取得、第4案の記録、最大案数、再開）
変えないもの: ベイズ更新の規則・尤度・重みの初期分布・人物間の集約・候補生成・評価の尺度・I′ の指示文（pw-iprime-v3）。
"""
PW6_VERSION = "pw-dev-v6"
RECORDS6_VERSION = "pw-records-v6"
CONVERT6_VERSION = "pw-convert-conditional-multi-v1"
REACTIONS6_VERSION = "pw-reactions-termination-v2"
PIPELINE6_VERSION = "pw-pipeline-replay-v3"
PERSONA6_VERSION = "pw-persona-r2-v1"
DIALOGUE6_VERSION = "pw-dialogue-r2-v1"
