import json
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_config(path=None):
    path = Path(path) if path else BACKEND_ROOT / "config" / "default_config.json"
    return load_json(path)


def load_catalog(config):
    return load_json(BACKEND_ROOT / config["catalog_path"])


def apply_api_profile(config, profile, run_id=None):
    """実API用のプロファイルを適用した設定の複製を返す（3役割に同じモデル・生成設定）。"""
    import copy
    import os
    c = copy.deepcopy(config)
    prof = c["api_profiles"][profile]
    for role in c["roles"].values():
        role["model"] = prof["model"]
    c["api"]["phase"] = prof["phase"]
    c["api"]["profile"] = profile
    if run_id:
        c["api"]["run_id"] = run_id
    c["llm"].update({"provider": "openai_chat", "model": prof["model"], "max_calls": c["api"]["max_calls_total"]})
    c["history_llm"].update({"provider": "openai_chat", "model": prof["model"], "max_calls": c["api"]["max_calls_total"]})
    if "context_memory_llm" in c:          # v13: 条件 M も同じモデル・呼び出し上限
        c["context_memory_llm"].update({"provider": "openai_chat", "model": prof["model"], "max_calls": c["api"]["max_calls_total"]})
    c["config_version"] = c["config_version"] + "+" + profile
    return c


def ledger_path(config):
    """台帳の場所（テストでは環境変数 PLAZA_API_LEDGER で一時ファイルへ）。"""
    import os
    return os.environ.get("PLAZA_API_LEDGER") or str(BACKEND_ROOT / config["api"]["ledger_path"])
