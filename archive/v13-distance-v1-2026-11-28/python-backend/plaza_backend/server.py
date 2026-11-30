"""標準ライブラリによる localhost HTTP/JSON サーバ（04のAPI初期案の一部）。"""
import json
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import SCHEMA_VERSION
from .scene import SceneError
from .selectors import SelectorError

ROUTES = [
    ("GET", re.compile(r"^/health$"), "health"),
    ("POST", re.compile(r"^/sessions$"), "create"),
    ("GET", re.compile(r"^/sessions/([\w\-]+)/state$"), "state"),
    ("POST", re.compile(r"^/sessions/([\w\-]+)/proposals$"), "propose"),
    ("POST", re.compile(r"^/sessions/([\w\-]+)/feedback$"), "feedback"),
    ("POST", re.compile(r"^/sessions/([\w\-]+)/task/reset$"), "task_reset"),
    ("POST", re.compile(r"^/sessions/([\w\-]+)/abort$"), "abort"),
    ("GET", re.compile(r"^/pilot/tasks/([\w\-]+)$"), "pilot_task"),
]

ERROR_STATUS = {"not_found": 404, "session_not_found": 404, "session_exists": 409, "schema_invalid": 400}


def pilot_task(task_id):
    """予備実験の課題（初期配置の差分と課題カード）。評価用の好みは返さない。"""
    from .config import BACKEND_ROOT
    tasks = json.loads((BACKEND_ROOT / "pilot" / "tasks.json").read_text(encoding="utf-8"))
    t = tasks["tasks"].get(task_id)
    if t is None:
        raise SceneError("not_found", f"unknown task {task_id}")
    return {"status": "ok", "task_id": task_id, "title": t["title"], "card_lines": t["card"],
            "phrase_examples": tasks["phrase_examples"], "version": tasks["version"],
            "positions": [{"object_id": k, "x": v[0], "z": v[1]} for k, v in t["layout"].items()]}


def make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self, method):
            for m, pat, name in ROUTES:
                match = pat.match(self.path.split("?")[0])
                if m == method and match:
                    break
            else:
                return self._send(404, {"status": "failed", "error": {"code": "not_found", "message": self.path}})
            try:
                body = {}
                if method == "POST":
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
                if name == "health":
                    res = {"status": "ok", "schema_version": SCHEMA_VERSION, "versions": service._versions()}
                elif name == "create":
                    res = service.create_session(body.get("scene") or {}, body.get("session_id"), body.get("request_id"),
                                                 body.get("learner_id") or None, body.get("selection_condition") or None,
                                                 body.get("meta") or None)
                elif name == "state":
                    res = service.state(match.group(1))
                elif name == "pilot_task":
                    res = pilot_task(match.group(1))
                elif name == "task_reset":
                    res = service.reset_task(match.group(1), body.get("request_id"), body.get("reason") or "task_reset")
                elif name == "abort":
                    res = service.abort(match.group(1), body.get("request_id"), body.get("reason") or "technical_failure",
                                        body.get("detail"))
                elif name == "propose":
                    res = service.propose(match.group(1), body)
                else:
                    res = service.feedback(match.group(1), body)
                self._send(200, res)
            except json.JSONDecodeError as e:
                self._send(400, {"status": "failed", "error": {"code": "schema_invalid", "message": str(e)}})
            except SelectorError as e:
                self._send(409, {"status": "failed", "error": {"code": e.code, "message": str(e)}})
            except SceneError as e:
                self._send(ERROR_STATUS.get(e.code, 400), {"status": "failed", "error": {"code": e.code, "message": str(e)}})
            except Exception as e:  # 確定状態は各処理内でのみ更新されるため、例外時は保持される
                traceback.print_exc()
                self._send(500, {"status": "failed", "error": {"code": "internal_error", "message": repr(e)}})

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def log_message(self, fmt, *args):
            print("[http]", fmt % args)

    return Handler


def serve(service, host, port):
    httpd = ThreadingHTTPServer((host, port), make_handler(service))
    print(f"plaza backend listening on http://{host}:{port}  data_dir={service.data_dir}")
    return httpd
