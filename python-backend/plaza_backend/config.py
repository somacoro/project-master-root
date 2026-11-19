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
