import os
import tempfile

# テストの偽transport呼び出しで実際の費用台帳を汚さない
os.environ.setdefault("PLAZA_API_LEDGER", os.path.join(tempfile.mkdtemp(prefix="plaza_test_ledger_"), "ledger.jsonl"))
