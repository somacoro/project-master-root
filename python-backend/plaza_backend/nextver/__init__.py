"""次版（v15-dev、2026-12-03）: 述べられた距離の意味を分けて保持し、同じ候補選択 LLM に状態を入れるか（A／B）を比べる。

現行 v14（plaza_backend/*.py・config/default_config.json・凍結 distP-31bce4a55a33）は変更しない。
このサブパッケージは凍結の対象（plaza_backend/*.py の glob）に入らないので、v14 の凍結の照合は通り続ける。

- stated.py   : 述べられた距離の記録（操作目標・希望帯・受容の言明・相対的希望・こだわりなし）、適用の規則、B に渡す状態
- lang.py     : 解釈器 interp-prompt-v6 の追加規則と、出力の検証（原文・数値・単位・範囲の対応）
- interpreter.py : LLMInterpreterV6（v5 の処理に stated_distances の検証を足す）
- selector.py : 候補選択 sel-ab-v1（A＝状態欄 null、B＝推定した状態）。共通の候補記述・入力の一致の検査
- session.py  : SessionServiceV15（条件 llm_A_history／llm_B_state、状態の保存・復元・課題終了、固定履歴の再構成に使う部品）
"""
NEXTVER_VERSION = "nextver-v15-dev-1"
