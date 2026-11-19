"""起動: python run_server.py [--config path] [--port N] [--data-dir path]"""
import argparse

from plaza_backend.config import load_config
from plaza_backend.server import serve
from plaza_backend.session import SessionService


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--data-dir")
    a = ap.parse_args()
    cfg = load_config(a.config)
    service = SessionService(cfg, a.data_dir)
    httpd = serve(service, a.host or cfg["server"]["host"], a.port or cfg["server"]["port"])
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
