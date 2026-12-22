"""実行の固定・承認・台帳・保存物の帰属の事前照合（pw-control-v23、開発版・未採用）。control22・transport21/22 は変えない。

control22 からの差:
  1. 実行 ID と実施単位を実行条件に入れる（identity）。対話の状態の署名にも入るので、別の実行・別の単位の状態を読み込めない
  2. preflight23: 承認記録・実行 ID・実施単位・条件・上限・台帳の起点・試行の記録と保存応答と台帳の行の帰属を、旧状態や保存応答の利用、復元に伴う書込み、台帳への同期より前に、読むだけで照合する。
     合わなければ何も書かずに止める（条件が合わないまま動かすたびに止まる）
  3. 承認記録: 模擬（mode="fake"）と実（mode="real"）を分ける。実の承認は、この依頼で認められた 2 単位の上限（UNIT_LIMITS23）を超える設計を受け付けない
  4. halt.json に実行 ID を入れ、試行の記録に残した停止の理由から、保存の前に中断した停止を立て直す（transport23.recover23）
"""
import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

from ..consensus_pub import llm_io as IO
from ..consensus_w13 import roles13 as RL13
from ..consensus_w17 import send17 as S17
from ..consensus_w21 import transport21 as T21
from ..consensus_w22 import control22 as CT22
from ..consensus_w22 import transport22 as T22
from . import CONTROL23_VERSION

FAKE_RUN_PREFIX23, REAL_RUN_PREFIX23 = "fake-nd23-", "nd23-"
# 2026-12-22 の依頼【6】で条件付きに認められた 2 単位の上限（増やさない・流用しない）
UNIT_LIMITS23 = {"connect": {"approved_usd": 0.72, "max_attempts": 6, "logical_calls": {"P": 1, "I": 1, "FH": 1}},
                 "pilot": {"approved_usd": 13.97, "max_attempts": 148, "logical_calls": {"P": 42, "I": 22, "FH": 10}}}
MODEL23, EFFORT23 = "gpt-6.2-sol", "low"
OUTPUT_CAPS23 = {"P": 1000, "I": 1200, "FH": 1500}
ACCOUNTED = ("settled", "billing_unknown")


class PreflightStop23(RuntimeError):
    def __init__(self, reason, problems):
        super().__init__(f"{reason}: {'; '.join(map(str, problems))[:300]}")
        self.reason, self.problems = reason, list(problems)


class Journal23(RL13.TempLedger):
    """試行の記録。全ての行に実行 ID を入れる（適用の記録も含む）。読めない行は、書き換えずに bad として持つ。"""

    def __init__(self, path, run_id):
        self.path, self.run_id, self.rows, self.bad = Path(path), run_id, [], []
        if self.path.exists():
            for i, l in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
                if l.strip():
                    try:
                        self.rows.append(json.loads(l))
                    except ValueError:
                        self.bad.append(i)

    def add(self, row):
        super().add(dict(row, run_id=row.get("run_id") or self.run_id))


def read_jsonl23(path):
    rows, bad, p = [], [], Path(path)
    for i, l in enumerate(p.read_text(encoding="utf-8").splitlines() if p.exists() else [], 1):
        if l.strip():
            try:
                rows.append(json.loads(l))
            except ValueError:
                bad.append(i)
    return rows, bad


def file_sha23(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------ 承認
def approval_problems23(approval, run_id, design, ledger_path, known_attempts=None, mode="fake"):
    """戻り値: (問題の一覧, 台帳の照合の結果)。外部と通信しない。環境の指定（送信の許可）は送信口（realport23）が照合する。"""
    if mode not in ("fake", "real"):
        raise ValueError(mode)
    if approval is None:
        return ["approval record missing"], None
    probs = [f"missing {k}" for k in T21.APPROVAL_KEYS21 if approval.get(k) in (None, "")]
    if probs:
        return probs, None
    want, prefix = (True, FAKE_RUN_PREFIX23) if mode == "fake" else (False, REAL_RUN_PREFIX23)
    if approval["mock"] is not want:
        probs.append("approval record kind (mock/real) differs from the mode")
    if not str(run_id).startswith(prefix):
        probs.append(f"run_id does not start with {prefix}")
    if design is None or not T21.design_ok21(design):
        return probs + ["design hash is inconsistent (design_sha256 does not match its content)"], None
    if approval["run_id"] != run_id or design["run_id"] != run_id:
        probs.append("run_id differs from the approved run_id or the design run_id")
    if approval["design_sha256"] != design["design_sha256"]:
        probs.append("design hash differs from the approved one")
    if approval["unit"] != design["unit"] or approval["budget_rule"] != design["budget_rule"]:
        probs.append("execution unit or budget rule differs from the approved one")
    ident = design["conditions"].get("identity") or {}
    if ident.get("run_id") != run_id or ident.get("unit") != design["unit"]:
        probs.append("run conditions belong to another run or execution unit")
    c = design["caps"]
    for k in ("approved_usd", "max_attempts", "max_billing_unknown"):
        if float(approval[k]) != float(c[k]):
            probs.append(f"{k} differs from the design cap")
    if mode == "real":
        lim = UNIT_LIMITS23.get(design["unit"])
        if lim is None:
            probs.append("execution unit is not one of the approved units")
        else:
            if float(c["approved_usd"]) > lim["approved_usd"] + 1e-12 or int(c["max_attempts"]) > lim["max_attempts"] or int(c["max_billing_unknown"]) > 2 or int(c.get("max_transport_attempts_per_call") or 99) > 2:
                probs.append("design caps exceed the limits of the approved unit")
            lc = c.get("logical_calls") or {}
            if set(lc) != set(lim["logical_calls"]) or any(int(lc[r]) > lim["logical_calls"][r] for r in lc if r in lim["logical_calls"]):
                probs.append("logical call limits exceed the approved unit")
            if design["budget_rule"] != "A":
                probs.append("budget rule is not A")
            for r, m in (design["conditions"].get("model_cfg") or {}).items():
                if m.get("model") != MODEL23 or m.get("reasoning_effort") != EFFORT23 or int(m.get("max_completion_tokens") or 0) != OUTPUT_CAPS23.get(r):
                    probs.append(f"model settings of role {r} differ from the approved ones")
    la = None
    if ledger_path is None or not Path(ledger_path).exists():
        probs.append("ledger unavailable")
    else:
        la = S17.ledger_attribution(ledger_path, S17.baseline_of(approval), run_id, known_attempts)
        probs += la["problems"]
    return probs, la


class Gate23(T22.Gate22):
    """承認の照合と台帳への記録。mode="fake" は隔離した模擬台帳だけ、mode="real" は実台帳だけを受け付ける。"""

    def __init__(self, design, approval, run_id, ledger_path, real_ledger_path, mode="fake"):
        self.design, self.approval, self.run_id, self.ledger_path, self.mode = design, approval, run_id, Path(ledger_path), mode
        same = Path(real_ledger_path).resolve() == self.ledger_path.resolve()
        if mode not in ("fake", "real") or (mode == "fake" and (same or self.ledger_path.name == "api_ledger.jsonl")) or (mode == "real" and not same):
            raise T22.NotConnected22("台帳と実行の種類（模擬・実）が合わない")

    def problems(self, known_attempts):
        return approval_problems23(self.approval, self.run_id, self.design, self.ledger_path, known_attempts, self.mode)

    @contextmanager
    def _lock(self):
        with open(self.ledger_path.with_suffix(".lock"), "a") as f:           # 実台帳と同じ鍵のファイル（llm_client.Ledger.locked）
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def row(self, attempt_id, status, role, dialogue, method, cost_usd=0.0, cost_reserved_usd=0.0, **kw):
        mc = self.design["conditions"]["model_cfg"].get(role) or {}
        cid, n = attempt_id.rsplit(":", 1)
        row = {"ts": IO.now_iso(), "call_id": f"{self.run_id}:{cid}", "attempt_id": attempt_id, "ledger_row_rule": "ledger-row-v2", "run_id": self.run_id, "phase": "step2_pw_v23_nd", "stage": self.design["unit"], "role": role, "status": status, "model": mc.get("model"),
               "reasoning_effort": mc.get("reasoning_effort"), "max_completion_tokens": mc.get("max_completion_tokens"), "attempt": int(n), "item_id": cid, "dialogue": dialogue, "method": method, "cost_usd": round(float(cost_usd), 10), "cost_reserved_usd": round(float(cost_reserved_usd), 10),
               "pricing_rule": "nd23-conservative（入力 2.75・出力 11.00 米ドル/100 万。キャッシュ書込みと地域加算を全てに見込む）", "ledger_kind": "real" if self.mode == "real" else "isolated_mock", **kw}
        with self._lock():
            if any(r.get("run_id") == self.run_id and r.get("attempt_id") == attempt_id for r in self.rows()):
                return False
            with open(self.ledger_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
        return True


# ------------------------------------------------------------------------------------ 条件・停止
def run_conditions23(run_id, unit, common, dialogues):
    return {**CT22.run_conditions22(common, dialogues), "control_version": CONTROL23_VERSION, "identity": {"run_id": run_id, "unit": unit}}


class RunControl23(CT22.RunControl22):
    """run_conditions.json（条件）に加えて identity.json（実行 ID・実施単位・設計・承認記録・台帳の起点）を最初に一度だけ書く。"""

    def __init__(self, run_dir, cond, gate=None):
        super().__init__(run_dir, cond)
        self.gate, self.ip = gate, self.dir / "identity.json"
        self.run_id = (cond.get("identity") or {}).get("run_id")

    def identity(self):
        g = self.gate
        a = (g.approval or {}) if g is not None else {}
        return {"version": CONTROL23_VERSION, **self.cond["identity"], "conditions_sha256": self.sha256, "design_sha256": g.design["design_sha256"] if g is not None else None, "approval_sha256": CT22.sha22(a) if a else None,
                "mode": g.mode if g is not None else None, "ledger_baseline": S17.baseline_of(a) if a.get("ledger_rows_at_approval") is not None else None}

    def check_saved(self):
        """読むだけの照合。戻り値: [(理由, 問題)]。"""
        out = []
        left = [str(p.relative_to(self.dir)) for d in ("states", "ledgers") for p in (self.dir / d).rglob("*") if p.is_file() and (p.name.endswith("_state.json") or p.name in ("journal.jsonl", "responses.jsonl"))] if self.dir.exists() else []
        if self.cp.exists():
            try:
                old = json.loads(self.cp.read_text(encoding="utf-8"))
            except ValueError:
                return [("condition_mismatch", "run_conditions.json is unreadable")]
            if old.get("sha256") != self.sha256:
                out.append(("condition_mismatch", "run conditions differ: " + ", ".join(CT22.diff_keys22(old.get("keys") or {}, self.keys) or ["(sha256)"])))
            if self.ip.exists():
                try:
                    i0 = json.loads(self.ip.read_text(encoding="utf-8"))
                except ValueError:
                    return out + [("condition_mismatch", "identity.json is unreadable")]
                bad = CT22.diff_keys22(i0, self.identity())
                if bad:
                    out.append(("approval_stop" if set(bad) & {"approval_sha256", "ledger_baseline"} and "run_id" not in bad else "condition_mismatch", "identity differs: " + ", ".join(bad)))
            elif left:
                out.append(("condition_mismatch", "saved records exist without identity.json"))
        elif left or self.ip.exists():
            out.append(("condition_mismatch", "saved records exist without run_conditions.json: " + ", ".join(left[:4])))
        for p in sorted((self.dir / "states").glob("*_state.json")) if (self.dir / "states").exists() else []:
            d = p.name[: -len("_state.json")].rsplit("_", 1)[0]
            try:
                have = (json.loads(p.read_text(encoding="utf-8")).get("run_condition22") or {}).get("sha256")
            except ValueError:
                have = None
            if have != CT22.dialogue_condition22(self.cond, d)["sha256"]:
                out.append(("condition_mismatch", f"saved state {p.name} belongs to other conditions or another run"))
        h = self.halted()
        if h and h.get("run_id") != self.run_id:
            out.append(("condition_mismatch", "halt.json belongs to another run"))
        return out

    def open(self):
        r = super().open()
        if not self.ip.exists():
            self.ip.write_text(json.dumps(self.identity(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return r

    def halt(self, reason, detail=None, **where):
        return super().halt(reason, detail, **dict(where, run_id=self.run_id))


# ------------------------------------------------------------------------------------ 帰属
def ownership_problems23(run_id, journal, responses, bad_responses=(), ledger_rows=None):
    """試行の記録・保存応答・台帳の行の対応（読むだけ）。戻り値: [(理由, 問題)]。"""
    out = []
    if journal.bad or bad_responses:
        out.append(("ledger_mismatch", f"unreadable rows: journal {list(journal.bad)[:5]}, responses {list(bad_responses)[:5]}"))
    n = sum(1 for r in journal.rows if r.get("run_id") != run_id)
    if n:
        out.append(("condition_mismatch", f"{n} journal rows belong to another run or have no run_id"))
    res, closed = {}, {}
    for r in journal.rows:
        if (r.get("attempt") or 0) >= 1:
            aid = f"{r.get('call_id')}:{r.get('attempt')}"
            if r.get("status") == "reserved":
                res.setdefault(aid, []).append(r)
            elif r.get("status") in ACCOUNTED:
                closed.setdefault(aid, []).append(r)
    dup = [a for a, v in list(res.items()) + list(closed.items()) if len(v) > 1]
    if dup:
        out.append(("ledger_mismatch", f"{len(dup)} attempts are reserved or accounted twice"))
    if set(closed) - set(res):
        out.append(("ledger_mismatch", "an accounted attempt has no reservation"))
    seen = set()
    for r in responses:
        aid, why = r.get("attempt_id"), None
        if r.get("run_id") != run_id:
            why = "another run or no run_id"
        elif aid not in res:
            why = "no reservation in the journal"
        elif aid in seen:
            why = "duplicate"
        elif (r.get("role"), r.get("final_sha"), r.get("dialogue"), r.get("method"), r.get("round"), r.get("person")) != tuple(res[aid][0].get(k) for k in ("role", "final_sha", "dialogue", "method", "round", "person")):
            why = "role, dialogue or request differs from the reservation"
        seen.add(aid)
        if why:
            out.append(("condition_mismatch", f"saved response {str(aid)[:16]}…: {why}"))
    for r in ledger_rows or []:
        if r.get("run_id") != run_id:
            continue
        aid = r.get("attempt_id")
        if aid not in closed:
            out.append(("ledger_mismatch", f"ledger row {str(aid)[:16]}… has no accounted attempt in the journal"))
        else:
            c = closed[aid][0]
            if abs(float(r.get("cost_usd") or 0) - float(c.get("settled_usd") or 0)) > 1e-9 or abs(float(r.get("cost_reserved_usd") or 0) - float(c.get("held_usd") or 0)) > 1e-9:
                out.append(("ledger_mismatch", f"ledger row {str(aid)[:16]}… has another amount than the journal"))
    return out


def preflight23(control, journal, responses_path):
    """最初の書込みより前の照合。合わなければ PreflightStop23（何も書かない）。"""
    probs = control.check_saved()
    rs, bad = read_jsonl23(responses_path)
    g = control.gate
    lrows = g.rows() if g is not None else None
    probs += ownership_problems23(control.run_id, journal, rs, bad, lrows)
    if g is not None:
        known = {f"{r['call_id']}:{r['attempt']}" for r in journal.rows if r.get("status") == "reserved"}
        ps, _ = g.problems(known)
        probs += [("ledger_mismatch" if "ledger" in p else "approval_stop", p) for p in ps]
    if probs:
        order = ("approval_stop", "condition_mismatch", "ledger_mismatch")
        raise PreflightStop23(min((r for r, _ in probs), key=order.index), [p for _, p in probs])
    return {"ok": True, "n_journal": len(journal.rows), "n_responses": len(rs), "n_ledger_rows": len(lrows) if lrows is not None else None}
