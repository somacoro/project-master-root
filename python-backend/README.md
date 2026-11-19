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
GET /health, POST /sessions（`learner_id`: no_update / no_separation / explicit_retained_delta）, GET /sessions/{id}/state,
POST /sessions/{id}/proposals（status: proposed / knowledge_recorded / clarification_required / failed）, POST /sessions/{id}/feedback。
各応答の `research` は Unity 研究者パネル用（特徴・全方式の重み・根拠・監査）。reset は未実装。

## 解釈器
既定は限定規則のモック `mock-rule-v1`（自由な自然言語理解ではない）。LLM adapter（`llm_interpreter.py`, OpenAI Chat Completions 互換）は
`config.llm` の provider=`openai_chat`・model・max_calls がすべて設定され、環境変数 `OPENAI_API_KEY` がある場合だけ有効。現在は未接続。

## 設定
`config/default_config.json`（config_version）。特徴は `partial-shade-central-v1`（6特徴中2つ）。値はすべて暫定で、理由は doc/plan.md と doc/10 に記録。
