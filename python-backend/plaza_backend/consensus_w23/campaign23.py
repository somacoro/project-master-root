"""対話の逐次実行（pw-campaign-v23、開発版・未採用）。campaign22 は変えない。

campaign22 からの差（順番）:
  鎖錠 → 事前照合（読むだけ。合わなければ何も書かずに戻る） → 条件・識別の記録（最初だけ） → 会計の復元（保存応答の精算・留保・台帳の行。送信はしない） → 保存の前に中断した停止の立て直し → 停止していれば始めない → 対話
  v22 は、停止後の再開では復元そのものを行わなかった（精算済みの費用が台帳に入らないことがある）。v23 は、停止していても会計だけは復元し、送信は始めない。
"""
import json
import traceback
from pathlib import Path

from ..consensus_w22 import campaign22 as CP22
from ..consensus_w22 import control22 as CT22
from . import CAMPAIGN23_VERSION
from . import control23 as CT

RunLocked23 = CP22.RunLocked22


def run_campaign23(run_dir, control, plan, make_transport, run_dialogue):
    """plan: [(対話, [方式, …])]。make_transport(): Transport23（この時点では何も書かない）。戻り値は campaign22 と同じ形＋stage・preflight。"""
    todo = [(d, m) for d, ms in plan for m in ms]
    names = [f"{d}|{m}" for d, m in todo]
    out = {"version": CAMPAIGN23_VERSION, "run_id": control.run_id, "dialogues": {}, "halted": None, "not_started": list(names), "opened": None, "stage": "preflight"}
    with CP22.RunLock22(run_dir):
        T = make_transport()
        try:
            out["preflight"] = T.preflight()
        except CT.PreflightStop23 as e:
            h = control.halted()
            return dict(out, halted=h or {"reason": e.reason, "problems": e.problems[:8], "persisted": False, "note": "保存した条件・状態・応答・台帳は変えていない。合わないまま動かすたびに止まる"}, problems=e.problems[:8])
        try:
            out["opened"] = control.open()
        except CT22.ConditionMismatch22 as e:
            return dict(out, stage="open", halted={"reason": "condition_mismatch", "where": e.where, "keys": e.keys, "persisted": False})
        out["recover"], out["stage"] = T.recover23(), "run"
        for d, m in todo:
            if control.halted():
                break
            try:
                s = run_dialogue(d, m, T)
            except CT22.ConditionMismatch22 as e:
                control.halt("condition_mismatch", {"where": e.where, "keys": e.keys}, dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": "condition_mismatch", "where": e.where, "keys": e.keys}
                break
            except Exception as e:  # noqa: BLE001  想定していない例外: 種類を記録して止める（後続を始めない）
                control.halt("unhandled_exception", type(e).__name__, dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": "unhandled_exception", "detail": type(e).__name__, "where": [f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-4:]]}
                break
            t = s.get("terminated") or {}
            out["dialogues"][f"{d}|{m}"] = {k: t.get(k) for k in ("reason", "class", "role", "person", "round", "failure_kind", "proposal_id", "detail", "n_proposals") if t.get(k) is not None}
            if t.get("reason") in CT22.HALT_REASONS22 and not control.halted():
                control.halt(t["reason"], t.get("detail"), dialogue=d, method=m)
        out["halted"] = control.halted()
        out["not_started"] = [n for n in names if n not in out["dialogues"]]
        out["totals"] = {"n_attempts": T.n_attempts(), "spent_usd": T.spent_usd(), "open_reserved_usd": T.open_reserved_usd(), "reserved_total_usd": T.reserved_total_usd(), "billing_unknown": T.billing_unknown_total(), "logical_calls": T.logical_calls()}
        with open(Path(run_dir) / "campaign_history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
        (Path(run_dir) / "campaign_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return out
