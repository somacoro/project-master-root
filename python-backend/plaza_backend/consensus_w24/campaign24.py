"""対話の逐次実行（pw-campaign-v24、開発版・未採用）。campaign23 から analysis/spatial_step2_pw_v24_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。順番は campaign23 と同じ。

差: ①停止の理由に、予期しない内部例外（internal_exception）を含める（次の方式を始めない） ②復元の中の照合が合わない時（台帳へ書く前の停止）を、想定した停止として戻す ③段階を特定していない所で起きた例外も、内部例外として試行の記録と停止に残す
"""
import json
import traceback
from pathlib import Path

from ..consensus_w22 import campaign22 as CP22
from ..consensus_w22 import control22 as CT22
from ..consensus_w14 import runner14 as RN
from . import CAMPAIGN24_VERSION
from . import control24 as CT

RunLocked24 = CP22.RunLocked22


def run_campaign24(run_dir, control, plan, make_transport, run_dialogue):
    """plan: [(対話, [方式, …])]。make_transport(): Transport24（この時点では何も書かない）。戻り値は campaign22 と同じ形＋stage・preflight。"""
    todo = [(d, m) for d, ms in plan for m in ms]
    names = [f"{d}|{m}" for d, m in todo]
    out = {"version": CAMPAIGN24_VERSION, "run_id": control.run_id, "dialogues": {}, "halted": None, "not_started": list(names), "opened": None, "stage": "preflight"}
    with CP22.RunLock22(run_dir):
        T = make_transport()
        try:
            out["preflight"] = T.preflight()
        except CT.PreflightStop24 as e:
            h = control.halted()
            return dict(out, halted=h or {"reason": e.reason, "problems": e.problems[:8], "persisted": False, "note": "保存した条件・状態・応答・台帳は変えていない。合わないまま動かすたびに止まる"}, problems=e.problems[:8])
        try:
            out["opened"] = control.open()
        except CT22.ConditionMismatch22 as e:
            return dict(out, stage="open", halted={"reason": "condition_mismatch", "where": e.where, "keys": e.keys, "persisted": False})
        try:
            out["recover"], out["stage"] = T.recover24(), "run"
        except RN.StopRun as e:                                   # 台帳へ書く前の照合に合わない（停止は保存済み。送信は始めない）
            return dict(out, stage="recover", halted=control.halted() or {"reason": str(e).split(":")[0], "persisted": False})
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
                try:
                    why = str(T.internal_fault24("dialogue", e, {"dialogue": d, "method": m})).split(":")[0]
                except Exception:  # noqa: BLE001  記録そのものができない時も、停止だけは残す
                    why = "unhandled_exception"
                    control.halt(why, type(e).__name__, dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": why, "detail": type(e).__name__, "where": [f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-4:]]}
                break
            t = s.get("terminated") or {}
            out["dialogues"][f"{d}|{m}"] = {k: t.get(k) for k in ("reason", "class", "role", "person", "round", "failure_kind", "proposal_id", "detail", "n_proposals") if t.get(k) is not None}
            if t.get("reason") in CT.HALT_REASONS24 and not control.halted():
                control.halt(t["reason"], t.get("detail"), dialogue=d, method=m)
        out["halted"] = control.halted()
        out["not_started"] = [n for n in names if n not in out["dialogues"]]
        out["totals"] = {"n_attempts": T.n_attempts(), "spent_usd": T.spent_usd(), "open_reserved_usd": T.open_reserved_usd(), "reserved_total_usd": T.reserved_total_usd(), "billing_unknown": T.billing_unknown_total(), "logical_calls": T.logical_calls()}
        with open(Path(run_dir) / "campaign_history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
        (Path(run_dir) / "campaign_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return out
