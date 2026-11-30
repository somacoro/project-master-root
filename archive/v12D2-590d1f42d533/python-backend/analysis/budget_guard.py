"""今回の許可額（doc/research/scope_v3/budget.json）と既存総額の両方を守る。全役割・再試行・予備計上を台帳で合算する。"""
import json
from pathlib import Path

from plaza_backend.config import ledger_path
from plaza_backend.llm_client import Ledger

FILE = Path(__file__).resolve().parents[2] / "doc" / "research" / "scope_v3" / "budget.json"


def apply(cfg, run_cap):
    """cfg の総額上限を min(既存総額, 今回の絶対上限, 使用済み＋run_cap) に絞る。広げることはしない。"""
    b = json.loads(FILE.read_text(encoding="utf-8"))
    used = Ledger(ledger_path(cfg), cfg["api"]).totals()["cost_usd"]
    cap = min(cfg["api"]["budget_usd_total"], b["absolute_cap_usd"], used + run_cap)
    cfg["api"]["budget_usd_total"] = cap
    return {"used_before_usd": used, "effective_total_cap_usd": cap, "remaining_of_approval_usd": round(b["absolute_cap_usd"] - used, 6)}
