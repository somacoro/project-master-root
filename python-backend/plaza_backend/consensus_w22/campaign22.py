"""対話の逐次実行と、止めた後に後続を始めない処理（pw-campaign-v22、開発版・未採用）。

v21 の通算は、境界違反（boundary_stop）を後続を止める理由に入れていなかったので、FH の対話が境界違反で止まった後に B の対話を始めた。停止の状態も保存していなかった。
v22: 停止の理由（control22.HALT_REASONS22）のどれかで止まったら、同じ場面の後続の方式・後続の対話を始めない。停止は halt.json に保存し、再起動しても解除しない。技術失敗・課金不明 1 件で止まった対話は未完了として残し、後続は続ける。
同じ実行の置き場を 2 つのプロセスが同時に使うこと（二重送信）は、ロックで止める。
"""
import fcntl
import json
import traceback
from pathlib import Path

from . import CAMPAIGN22_VERSION
from . import control22 as CT


class RunLocked22(RuntimeError):
    pass


class RunLock22:
    def __init__(self, run_dir):
        self.p = Path(run_dir) / ".run.lock"

    def __enter__(self):
        self.p.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.p, "a")
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise RunLocked22("この実行の置き場は別のプロセスが使っている（二重送信を避けるために始めない）") from None
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def run_campaign22(run_dir, control, plan, make_transport, run_dialogue):
    """plan: [(対話, [方式, …])]（この順に 1 つずつ）。make_transport(): 送信処理（中断からの復元を含む）。run_dialogue(対話, 方式, 送信処理) → 対話の状態。
    戻り値: {dialogues: {対話|方式: 終了}, halted, not_started}。停止・条件の不一致の時は、状態・応答を読む前に戻る。"""
    out = {"version": CAMPAIGN22_VERSION, "dialogues": {}, "halted": None, "not_started": [], "opened": None}
    todo = [(d, m) for d, ms in plan for m in ms]
    with RunLock22(run_dir):
        h = control.halted()
        if h:
            return dict(out, halted=h, not_started=[f"{d}|{m}" for d, m in todo], stage="before_open")
        try:
            out["opened"] = control.open()
        except CT.ConditionMismatch22 as e:
            return dict(out, halted={"reason": "condition_mismatch", "where": e.where, "keys": e.keys, "persisted": False, "note": "保存した実行条件・状態・記録は変えていない。条件を変えた実行は、新しい実行 ID と置き場で行う"},
                        not_started=[f"{d}|{m}" for d, m in todo], stage="open")
        T = make_transport()
        out["recover"] = T.recover_note
        for i, (d, m) in enumerate(todo):
            if control.halted():
                break
            try:
                s = run_dialogue(d, m, T)
            except CT.ConditionMismatch22 as e:
                control.halt("condition_mismatch", {"where": e.where, "keys": e.keys}, dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": "condition_mismatch", "where": e.where, "keys": e.keys}
                break
            except Exception as e:  # noqa: BLE001  想定していない例外: 記録して止める（後続を始めない）
                control.halt("unhandled_exception", f"{type(e).__name__}: {e}", dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": "unhandled_exception", "detail": traceback.format_exc()[-600:]}
                break
            t = s.get("terminated") or {}
            out["dialogues"][f"{d}|{m}"] = {k: t.get(k) for k in ("reason", "class", "role", "person", "round", "failure_kind", "proposal_id", "detail", "n_proposals") if t.get(k) is not None}
            if t.get("reason") in CT.HALT_REASONS22 and not control.halted():
                control.halt(t["reason"], t.get("detail"), dialogue=d, method=m)
        done = set(out["dialogues"])
        out["halted"] = control.halted()
        out["not_started"] = [f"{d}|{m}" for d, m in todo if f"{d}|{m}" not in done]
        out["totals"] = {"n_attempts": T.n_attempts(), "spent_usd": T.spent_usd(), "open_reserved_usd": T.open_reserved_usd(), "reserved_total_usd": T.reserved_total_usd(), "billing_unknown": T.billing_unknown_total()}
    (Path(run_dir) / "campaign_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return out
