"""記録層（analysis/d_recorder.py）: 応答をそのまま返し、例外もそのまま上げ、認証ヘッダーを保存しない。API なし。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT
from plaza_backend import llm_client

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import d_recorder                                    # noqa: E402


class Recorder(unittest.TestCase):
    def setUp(self):
        self.orig = (llm_client.http_transport, llm_client.Ledger.append)
        self.tmp = tempfile.TemporaryDirectory()
        d_recorder.REC.__init__()
        d_recorder.REC.set_out(Path(self.tmp.name))

    def tearDown(self):
        llm_client.http_transport, llm_client.Ledger.append = self.orig
        self.tmp.cleanup()

    def test_passthrough_and_no_headers(self):
        res = {"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
        seen = []

        def base(url, headers, payload, timeout):
            seen.append(headers)
            if payload.get("fail"):
                raise llm_client.APIError("http_error", "HTTP 500", status=500)
            return res
        d_recorder.install_transport(base)
        led = llm_client.Ledger(Path(self.tmp.name) / "l.jsonl", {})
        out = llm_client.http_transport("u", {"Authorization": "Bearer SECRET"}, {"messages": []}, 1)
        self.assertIs(out, res)
        led.append({"call_id": "a"})
        with self.assertRaises(llm_client.APIError):
            llm_client.http_transport("u", {"Authorization": "Bearer SECRET"}, {"fail": True}, 1)
        led.append({"call_id": "b"})
        text = (Path(self.tmp.name) / "api_calls.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("SECRET", text)
        self.assertNotIn("Authorization", text)
        rows = [json.loads(l) for l in text.splitlines()]
        self.assertEqual([r["transport"]["outcome"] for r in rows], ["response", "exception"])
        self.assertEqual(seen[0]["Authorization"], "Bearer SECRET")     # 送る側のヘッダーは変えない


if __name__ == "__main__":
    unittest.main()
