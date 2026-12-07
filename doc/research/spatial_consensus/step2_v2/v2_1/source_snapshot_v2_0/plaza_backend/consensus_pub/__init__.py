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
"""
BOUNDARY_VERSION = "pub-boundary-v1"        # 公開／非公開の境界（許可項目・公開化・読込検証）
PREF_VERSION = "person-pref-v2"             # 人物別の記録（公開由来、反復・変更の区別）
GEN_VERSION = "compromise-v2"               # 目的関数は compromise-v1、結果の状態分類を v2 に
SESSION_VERSION = "consensus-session-v2"    # 公開イベントのみ、再送の冪等、保存・復元
ROLES_VERSION = "roles-contract-v1"         # P/I/G/E の入出力契約
PARSE_WRAP_VERSION = "ja-rules-v1+change-marker-v1"  # 規則解釈 ja-rules-v1（変更なし）＋「やっぱり」等の明示的変更の印
PROMPT_DRAFT_VERSION = "llm-role-prompts-draft-v0"   # 未固定・未送信
