# python-backend

標準ライブラリのみ（Python 3.13.5 で確認）。追加インストール不要。

## 起動
```
cd python-backend
python3 run_server.py            # http://127.0.0.1:8765
```
オプション: `--port`, `--data-dir`, `--config`。確定状態・根拠・重み・ログは `data/sessions/<session_id>/`（git管理外）。

## テスト
```
python3 -m unittest discover -s tests -t .
```

## 学習方式の比較（同じ採用記録を3方式へ再生）
```
python3 -m plaza_backend.replay data/sessions/<session_id> [--out result.json]
```

## API
GET /health, POST /sessions（`learner_id`: no_update / no_separation / explicit_retained_delta（既定）/ explicit_net_delta（案A, 比較用））, GET /sessions/{id}/state,
POST /sessions/{id}/proposals（status: proposed / knowledge_recorded / clarification_required / failed）, POST /sessions/{id}/feedback。
各応答の `research` は Unity 研究者パネル用（特徴・全方式の重み・根拠・監査）。reset は未実装。

## 解釈器
既定は限定規則のモック `mock-rule-v1`（自由な自然言語理解ではない）。LLM adapter（`llm_interpreter.py`, OpenAI Chat Completions 互換）は
`config.llm` の provider=`openai_chat`・model・max_calls がすべて設定され、環境変数 `OPENAI_API_KEY` がある場合だけ有効。現在は未接続。

## 設定
`config/default_config.json`（config_version）。特徴は `partial-shade-central-v1`（6特徴中2つ）。値はすべて暫定で、理由は doc/plan.md と doc/10 に記録。

## 分析スクリプト（方式は変更しない）
- `python3 analysis/repro_learning_issues.py` → doc/research/repro_2026-11-21（既定方式の問題の再現）
- `python3 analysis/compare_net_delta.py` → doc/experiments/net_delta_comparison（案Aとの比較、事前登録の判定）
- `python3 -m plaza_backend.experiment` → doc/experiments/learner_comparison（3方式比較。2026-11-19 の結果を再生成するので上書きに注意）

## 選択条件・予備実験（2026-11-21）
- POST /sessions に `selection_condition`（no_preference / history_llm / explicit_state）と `meta`（participant_id, task_id, condition_code, ui_mode）。history_llm は `config.history_llm`（provider=openai_chat, model, max_calls）が未設定ならセッション開始時に `not_configured`。
- `config/test_history_mock.json`: 履歴LLMをモック（先頭候補）にしたテスト・デモ用設定。評価に使わない。
- GET /pilot/tasks/{T0..T3}: 予備実験の課題配置とカード（評価用の好みは含まない）。
- `python3 analysis/b_comparison.py --split tuning|evaluation` → doc/experiments/b_comparison（B比較）
- `python3 analysis/pilot_analysis.py` / `python3 analysis/pilot_rehearsal.py` → 予備実験の集計・自動リハーサル

## 選好状態の形成（2026-11-25）
- 既定 config は v8。旧規則は `config/frozen/config_v7_2026-11-21.json`（版キーが無いので従来どおり動く）。
- 実APIを止める: 環境変数 `PLAZA_API_DISABLED=1`（実通信だけを止める。偽transportのテストは動く）。
- テスト: `python3 -m unittest discover -s tests`。`test.py` はテストではなく実APIの接続スクリプト。
- 無課金の分析: `analysis/state_formation_analysis.py`、`fixed_scenarios.py`、`correction_consistency.py`、`feature_mismatch.py`、`persona_reconstruct.py`。
- 実API（承認後のみ）: `analysis/interp_dev_replay.py --run --approve-cost-usd …`、`analysis/persona_experiment.py … --approve-cost-usd …`。明示の方式は条件 `explicit_state@explicit_direct_state` のように指定できる。記録は `<run>/sessions/` に残る。

## 保持範囲 scope_v3（2026-11-25、config v10）
- 一般的好み・課題方針・今回だけ・範囲不明を分ける。課題の終了は `POST /sessions/{id}/task/reset`。旧規則は `config/frozen/`（v7〜v9）。
- 無課金: `analysis/scope_scenarios.py`、`scope_shadow.py`、`scope_dialog_report.py`、`p3_metric.py`。実API（承認後のみ）: `scope_eval.py --run`、`persona_experiment.py --prompt-version …`（今回の許可額は `doc/research/scope_v3/budget.json`）。

## 2026-11-26 v12
- 起動は従来どおり `python3 run_server.py`（既定 config は v12）。v10 に戻す: `--config config/frozen/config_v10_2026-11-26.json`。Unity の履歴LLM モック: `--config config/test_history_mock_v12.json`。
- 通信断の確認用の中継: `python3 analysis/fault_proxy.py`（8766→8765）。
- 固定シナリオ: `PLAZA_API_DISABLED=1 python3 analysis/v12_fixed_scenarios.py --out <新しい名前>`。
- 本比較D: `analysis/freeze_D.py`（照合）、`run_D1.py`、`run_D2.py`、`summarize_D.py`。予算未承認なら開始しない。`--offline-check` は API を使わない動作確認。
