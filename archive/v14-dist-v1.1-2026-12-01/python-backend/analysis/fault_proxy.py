"""応答を失う状況を作る中継サーバ（テスト・手動確認専用、API不要）。

Unity/クライアント → この中継(8766) → 本物のサーバ(8765)。仕掛けた1回だけ、サーバには届けて処理させ、応答を返さずに切断する。
  仕掛ける: curl -X POST localhost:8766/__fault/drop_response/proposals     （proposals / feedback / task/reset / state / sessions）
  届く前に失う: curl -X POST localhost:8766/__fault/drop_request/proposals
  遅らせる: curl -X POST localhost:8766/__fault/delay_3/proposals            （3秒遅らせて返す）
  複数回: 末尾に ?n=2
使い方: python3 analysis/fault_proxy.py [--listen 8766] [--upstream http://127.0.0.1:8765]
"""
import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def make(upstream, listen, host="127.0.0.1"):
    faults, lock, log = [], threading.Lock(), []

    class H(BaseHTTPRequestHandler):
        def _take(self):
            with lock:
                for f in faults:
                    if f["match"] in self.path:
                        f["n"] -= 1
                        if f["n"] <= 0:
                            faults.remove(f)
                        return f["kind"]
            return None

        def _cut(self):
            self.close_connection = True
            try:
                self.connection.shutdown(2)
            except OSError:
                pass

        def _reply(self, code, data):
            try:
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass

        def _go(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
            if self.path.startswith("/__fault/"):
                path, _, q = self.path.partition("?")
                _, _, kind, match = path.split("/", 3)
                cnt = int(q.split("=")[1]) if q.startswith("n=") else 1
                with lock:
                    if kind == "clear":
                        faults.clear()
                    else:
                        faults.append({"kind": kind, "match": match, "n": cnt})
                return self._reply(200, json.dumps({"status": "ok", "faults": faults}).encode())
            kind = self._take()
            log.append((self.command, self.path, kind))
            if kind == "drop_request":
                return self._cut()
            rq = urllib.request.Request(upstream + self.path, data=body, method=self.command,
                                        headers={"Content-Type": self.headers.get("Content-Type") or "application/json"})
            try:
                with urllib.request.urlopen(rq, timeout=120) as r:
                    code, data = r.status, r.read()
            except urllib.error.HTTPError as e:
                code, data = e.code, e.read()
            except OSError:
                return self._cut()
            if kind == "drop_response":
                return self._cut()
            if kind and kind.startswith("delay_"):
                time.sleep(float(kind.split("_")[1]))
            self._reply(code, data)

        do_GET = do_POST = _go

        def log_message(self, fmt, *args):
            print("[fault-proxy]", fmt % args, flush=True)

    httpd = ThreadingHTTPServer((host, listen), H)
    httpd.request_log = log
    return httpd


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", type=int, default=8766)
    ap.add_argument("--upstream", default="http://127.0.0.1:8765")
    a = ap.parse_args()
    print(f"fault proxy http://127.0.0.1:{a.listen} -> {a.upstream}")
    make(a.upstream, a.listen).serve_forever()
