"""空間的共有配置研究・ステップ2 v2（公開／非公開の情報境界つきの共有・調整経路）。2026-12-06 新設。

採用済みの情報条件（決定記録 U10、比較計画 §1 information-boundary）を実装する次版。
旧版 plaza_backend/consensus/（ステップ2 v1、12/5 の旧情報条件）は変更せず、測定・幾何・目的関数・規則解釈を import して再利用する。
旧凍結の列挙（plaza_backend/*.py・plaza_backend/spatial/*.py の非再帰 glob、compress_long の明示リスト）に入らないよう、別サブパッケージに置く。

  boundary.py   … 公開イベント（許可項目から再構成）・システムイベント・P 出力の公開化・公開操作の検証・支援側の保存形式と読込検証
  store_pub.py  … 人物別の記録 v2（公開由来だけ。反復／明示的変更／別希望／不明確を区別し、再送を増幅しない）
  generator_pub.py … 共有案の生成 v2（目的関数は compromise-v1 のまま。探索未発見・確認できた条件矛盾・証明された不能・幾何違反・技術失敗を区別）
  roles.py      … 役割 P（利用者役）・I（解釈）・G（生成）・E（評価）の入出力契約、モック／規則の実装、将来の LLM 接続口（送信なし）
  session_pub.py … 公開イベントだけを受け付ける経路・終了規則・保存と復元
  prompts.py    … LLM 役割のプロンプト案（未固定・未送信）
  schema.py     … 公開操作のスキーマ（v2.1、12/7）
  llm_io.py     … 実際の送信形・送信口（承認ゲート付き）・呼び出しの記録・上限（v2.1、12/7）
"""
BOUNDARY_VERSION = "pub-boundary-v1.1"      # v1.1（12/7）: 操作スキーマの検証・act 上限の監査（v1 は source_snapshot_v2_0）
PREF_VERSION = "person-pref-v2.1"           # v2.1（12/7）: 関係と帯を結び付けた言い直し・変更の判定、変更の成分番号の検証
GEN_VERSION = "compromise-v2.1"             # 目的関数は compromise-v1（変更なし）。v2.1（12/7）: search_state に内部探索候補の要約ハッシュを追加
SESSION_VERSION = "consensus-session-v2.3"  # v2.3（12/7）: ラウンドを閉じた時点の終了値の出所（明示・I・システム）と根拠イベントIDを記録（v2.2: 失敗の分類を終了の記録まで保持）
ROLES_VERSION = "roles-contract-v1.1"       # v1.1（12/7）: I の出力契約 i-llm-out-v1・試行予算の共有・LLM 利用者役
PARSE_WRAP_VERSION = "ja-rules-v1+change-marker-v1"  # 規則解釈 ja-rules-v1（変更なし）＋「やっぱり」等の明示的変更の印
PROMPT_DRAFT_VERSION = "llm-role-prompts-draft-v1"   # v1（12/7）: 操作スキーマと例・出力契約・通知の規則・受容方針を明記。未固定・未送信
OP_SCHEMA_VERSION = "pub-op-schema-v1"      # 公開操作のスキーマ（schema.py）
CMP_INPUT_VERSION = "cmp-input-v1-draft"    # 比較入力（FH・RG・P の入力項目）の採用前の草案
NOTICE_RULE_VERSION = "notice-rule-v1-draft"  # 通知・確認の共通規則（採用前の草案）
LLM_IO_VERSION = "llm-io-v1.2"              # 送信形・送信口・呼び出しの記録・上限（llm_io.py）。v1.2（12/7 v2.3）: 試行ID（予約＝送信記録＝台帳）・試行ごとの精算記録・再開時の台帳照合（v1.1: 失敗の分類・予約の上界）
FAILURE_CLASS_VERSION = "failure-class-v1"   # 失敗の分類（llm_io.classify_failure）
RESERVATION_RULE_VERSION = "bytes-upper-bound-v1"  # 予約の入力上界（llm_io.input_token_upper_bound）
PERSONA_POLICY_VERSION = "p-accept-policy-v1-draft"  # 利用者役の受容方針の草案（必要条件・充足時の受容は任意）
