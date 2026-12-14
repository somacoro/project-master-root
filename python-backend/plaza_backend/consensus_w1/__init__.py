"""pw-dev-v0（consensus_w、事前固定 sha 674f28ae17ac45e1 の対象）を変えずに置く後続の開発版（2026-12-14、未採用）。

  sufficiency.py   … 明示された十分性（「今の座席数で十分」）の保持と、研究者が設定した暫定の満足度規則（suff-cap-v1）
  llm_extract.py   … R1: 実LLMによる証拠抽出器 I' の入力・出力形式・検証・規則形式への変換（支援側。公開情報だけ）
  r1_score.py      … R1: 正解イベントとの照合（評価側。支援側からは読まない）

consensus_w の版・ファイルは変更しない（v0 の確認例と事前固定を再現できるようにする）。
"""
W1_VERSION = "pw-dev-v1-followup"
SUFF_VERSION = "pw-suff-v1-dev"
LLM_EXTRACT_VERSION = "pw-llm-extract-v1"
R1_SCORE_VERSION = "pw-r1-score-v1"
