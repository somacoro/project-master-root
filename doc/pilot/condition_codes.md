# 条件コード（研究者のみ。参加者に見せない）
参加者には条件コード A/B/C のみを示す。コードと条件の対応は参加者ごとに counterbalancing.csv の order 列で決める（例: order=BCA なら1課題目が B）。
コードの意味は全参加者で共通: A=好み利用なし（no_preference）、B=履歴LLM（history_llm）、C=明示的選好状態（explicit_state, learner=explicit_retained_delta）。
※ 履歴LLMが実APIで使えるまでは B を含む行を実施しない（モックで代用しない）。
