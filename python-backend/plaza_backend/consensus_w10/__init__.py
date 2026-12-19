"""人物別の記録・個別の移動・地表別の評価を、同じ対話処理に接続する開発版（pw-dev-v10、開発版・未採用）。

v9 以前のコード（consensus〜consensus_w9）は変えない。v10 は v9 の規則（rules9）をそのまま含み、次を個別に切り替えられる形で足す。
規則を全て切ると v9（さらに v6・R2 の実行経路）と同じ結果になる（照合は analysis/spatial_step2_pw_v10.py regress と tests）。

  rules10      … 個別に切り替える規則の一覧と既定値（v9 の 8 規則＋v10 の規則）
  fulltext10   … 公開の原発話全文への追加解釈（取得経路 ③）。根拠部分を節の境界まで広げる読みと、技術失敗の発話の補い
  interpret10  … I′ の出力の検証と変換（v7 の単位・最低水準・維持・移動、v9 の希望の意味）＋ 操作間の優先・条件付きの希望の適用条件・十分性の測定量・地表の語
  records10    … 人物別の記録（v9 に、操作間の優先・条件付きの希望の適用条件・十分性の測定量・地表別の項目・撤回時の連動を足す）
  conditions10 … 達成条件の正規化（単位・測定量・適用条件を鍵に含める）と、未達の数え方
  move10       … 個別の移動・操作間の優先・移動する場合の条件付きの希望を、候補ごとの達成条件にする（move9 の判定を使う）
  select10     … 採点と選択（v9 に、対応する測定量の十分性・名指しの ID を含む同点の順・追加の達成条件を足す）
  pipeline10   … 対話の支援処理（公開の入力だけを受け取る）
  surface10    … 地表別の評価の接続と、公開環境の定義と候補集合の分離（別の担当が実装）
取得経路: ①R1_structured（保存済みの I′ の構造化結果）②R2_added_rule（公開された根拠部分への追加解釈）③R2F_full_text（公開の原発話全文への追加解釈）④R3_artificial（人工）
"""
VERSION = "pw-dev-v10"
RULES10_VERSION = "pw-rules-v10"
INTERPRET10_VERSION = "pw-interpret-integrated-v1"
RECORDS10_VERSION = "pw-records-v10"
SELECT10_VERSION = "pw-select-integrated-v1"
PIPELINE10_VERSION = "pw-pipeline-integrated-v1"
