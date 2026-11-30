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
    ap.add_argument("--api-profile", help="connectivity_luna / connectivity_sol / evaluation_sol（実API。.env を load_dotenv で読む）")
    ap.add_argument("--prompt-version", help="LLM 解釈のプロンプト版（interp-prompt-v2/v3/v4）。実APIのときだけ意味がある")
    a = ap.parse_args()
    cfg = load_config(a.config)
    if a.prompt_version:
        cfg["llm"]["prompt_version"] = a.prompt_version
    if a.api_profile:
        import time
        from plaza_backend.config import apply_api_profile
        from plaza_backend.llm_client import load_env
        load_env()                                   # 実験スクリプトと同じ .env 読み込み
        cfg = apply_api_profile(cfg, a.api_profile, run_id="server-" + time.strftime("%Y%m%d-%H%M%S"))
        print(f"real API enabled: profile={a.api_profile} model={cfg['roles']['interpreter']['model']} (費用は共通台帳で管理)")
    service = SessionService(cfg, a.data_dir)
    httpd = serve(service, a.host or cfg["server"]["host"], a.port or cfg["server"]["port"])
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
