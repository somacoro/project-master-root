"""実行の固定・承認・上限・停止の照合（pw-dev-v31）。control29.py から analysis/spatial_step2_pw_v31_gen.py で機械的に作った（直接は編集しない。v29 は変えていない）。

差: 上限・モデルの設定・照合の項目は v29 と同じ（1 対話 28 論理呼び出し・56 試行・4.00 米ドル、通算 8.00 米ドル・112 試行・56 論理呼び出し）。依頼・事前条件・実行 ID の接頭辞を v31 にし、実送信の承認には、著者の承認の本文（準備の依頼とは別の文書）を必須にした
"""
import json
from pathlib import Path

from ..consensus_w17 import send17 as S17
from ..consensus_w21 import transport21 as T21
from ..consensus_w22 import control22 as CT22
from ..consensus_w23 import control23 as CT23
from ..consensus_w24 import control24 as CT24
from ..consensus_w24 import send24 as SD
from . import CONTROL31_VERSION

ROOT31 = CT24.ROOT24
FAKE_RUN_PREFIX31, REAL_RUN_PREFIX31 = "fake-nd31-", "nd31-"
UNIT_LIMITS31 = {u: {"approved_usd": 4.00, "max_attempts": 56, "logical_calls": {"P": 14, "I": 14, "FH": 0}, "n_dialogues": 1, "max_proposals": 6} for u in ("d5", "d3")}
GLOBAL31 = {"cap_usd": 8.00, "max_attempts": 112, "max_logical_calls": 56, "max_billing_unknown": 2}
MODEL31, EFFORT31, OUTPUT_CAPS31 = "gpt-6.2-sol", {"P": "low", "I": "medium", "FH": "low"}, {"P": 1000, "I": 8000, "FH": 1500}
REQUEST31 = "doc/research/spatial_consensus/step2_v2/pref_weights/v31/protocol/request_pw_v31_2026-12-24.md"
PREREG31 = "doc/research/spatial_consensus/step2_v2/pref_weights/v31/protocol/prereg_v31.json"
IDENTITY_KEYS31 = ("run_id", "unit", "request_path", "request_sha256", "prereg_path", "prereg_sha256", "implementation_version", "inputs_sha256", "criteria_sha256")
BASIS_KEYS31 = ("approval_document", "request_path", "request_sha256", "prereg_sha256", "section", "delegation")
HALT_REASONS31 = dict(CT24.HALT_REASONS24)
file_sha31 = CT24.file_sha24


# ------------------------------------------------------------------------------------ 著者の承認の本文（v31）
APPROVAL_DOC31 = "doc/research/spatial_consensus/step2_v2/pref_weights/v31/protocol/approvals/author_approval_pw_v31.md"


def approval_document31(run_id, mode="real"):
    """実送信の承認の本文（著者の返答の写し）の場所とハッシュ。準備の依頼は 0 米ドルなので、承認の根拠にしない。"""
    p = ROOT31 / APPROVAL_DOC31
    return {"path": "mock", "sha256": "mock"} if mode == "fake" else {"path": APPROVAL_DOC31, "sha256": file_sha31(p) if p.exists() else None}


def document_problems31(basis, run_id, mode):
    d = basis.get("approval_document")
    if mode == "fake":
        return [] if d == approval_document31(run_id, "fake") else ["approval document is not the mock one"]
    p = ROOT31 / APPROVAL_DOC31
    if not isinstance(d, dict) or d.get("path") != APPROVAL_DOC31 or not p.exists() or d.get("sha256") != file_sha31(p):
        return ["author approval document is missing or was changed"]
    return [] if run_id in p.read_text(encoding="utf-8") else ["author approval document does not name this run_id"]


def identity31(run_id, unit, code, inputs_sha256, criteria_sha256, request_path=REQUEST31, prereg_path=PREREG31):
    p, q = ROOT31 / request_path, ROOT31 / prereg_path
    return {"run_id": run_id, "unit": unit, "request_path": str(request_path), "request_sha256": file_sha31(p) if p.exists() else None, "prereg_path": str(prereg_path), "prereg_sha256": file_sha31(q) if q.exists() else None,
            "implementation_version": CT24.implementation_version24(code), "inputs_sha256": inputs_sha256, "criteria_sha256": criteria_sha256}


def run_conditions31(common, dialogues, identity):
    return {**CT22.run_conditions22(common, dialogues), "control_version": CONTROL31_VERSION, "identity": dict(identity)}


# ------------------------------------------------------------------------------------ 今回全体の通算
def ledger_use31(ledger_path, start_rows):
    """開始時の起点より後の台帳の行から、実行 ID ごとの試行・額・課金不明・論理呼び出しを数える（読むだけ）。"""
    out = {"attempts": 0, "usd": 0.0, "billing_unknown": 0, "logical_calls": 0, "runs": {}}
    calls = set()
    for ln in [x for x in S17.ledger_lines(ledger_path) if x.strip()][int(start_rows):]:
        r = json.loads(ln)
        u = float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0)
        x = out["runs"].setdefault(str(r.get("run_id")), {"attempts": 0, "usd": 0.0, "billing_unknown": 0, "logical_calls": 0})
        unk = bool(r.get("billing_unknown"))
        new = r.get("call_id") not in calls
        calls.add(r.get("call_id"))
        for y in (out, x):
            y["attempts"] += 1
            y["usd"] = round(y["usd"] + u, 10)
            y["billing_unknown"] += int(unk)
            y["logical_calls"] += int(new)
    return out


def global_caps31(start, prior_runs, ledger_path):
    """設計に固定する通算の欄。prior_runs: この前に終えた今回の単位の実行 ID。"""
    u = ledger_use31(ledger_path, start["rows"])["runs"]
    zero = {"attempts": 0, "usd": 0.0, "billing_unknown": 0, "logical_calls": 0}
    return dict(GLOBAL31, start_rows=int(start["rows"]), start_usd=float(start["usd"]), start_sha256=start["sha256"], prior={r: u.get(r, zero) for r in prior_runs})


def global_problems31(design, run_id, ledger_path):
    g, out = design["caps"].get("global"), []
    if not isinstance(g, dict) or any(k not in g for k in (*GLOBAL31, "start_rows", "start_usd", "start_sha256", "prior")):
        return ["global caps are missing"]
    if any(float(g[k]) > float(GLOBAL31[k]) + 1e-12 for k in GLOBAL31):
        out.append("global caps exceed the approved ones")
    st = S17.prefix_state(ledger_path, g["start_rows"])
    if (st["rows"], st["sha256"]) != (g["start_rows"], g["start_sha256"]) or abs(st["usd"] - g["start_usd"]) > 1e-9:
        out.append("ledger differs from the starting point of this request")
    use = ledger_use31(ledger_path, g["start_rows"])
    foreign = sorted(set(use["runs"]) - set(g["prior"]) - {run_id})
    if foreign:
        out.append(f"ledger has rows of other runs after the starting point: {foreign[:3]}")
    for r, v in g["prior"].items():
        if use["runs"].get(r, {"attempts": 0, "usd": 0.0, "billing_unknown": 0, "logical_calls": 0}) != v:
            out.append(f"ledger rows of the earlier unit {r} differ from the design")
    p = {k: sum(v[k] for v in g["prior"].values()) for k in ("attempts", "usd", "billing_unknown", "logical_calls")}
    c = design["caps"]
    if p["usd"] + float(c["approved_usd"]) > g["cap_usd"] + 1e-9 or p["attempts"] + int(c["max_attempts"]) > g["max_attempts"] or p["billing_unknown"] + int(c["max_billing_unknown"]) > g["max_billing_unknown"]:
        out.append("unit caps plus the earlier units exceed the global caps")
    return out


def global_room31(design, ledger_path, open_reserved, next_usd):
    """次の送信の直前: 起点からの精算済み＋留保＋未精算の予約＋次の最大費用が、全体の上限を超えないか。戻り値: 超える時の説明か None。"""
    g = design["caps"]["global"]
    u = ledger_use31(ledger_path, g["start_rows"])
    tot = u["usd"] + float(open_reserved) + float(next_usd)
    if tot > g["cap_usd"] + 1e-9:
        return f"settled and held {u['usd']:.6f} + open {float(open_reserved):.6f} + next {float(next_usd):.6f} > {g['cap_usd']}"
    if u["attempts"] + 1 > g["max_attempts"]:
        return f"attempts {u['attempts']} + 1 > {g['max_attempts']}"
    return None


# ------------------------------------------------------------------------------------ 承認
def approval_problems31(approval, run_id, design, ledger_path, known_attempts=None, mode="fake"):
    """戻り値: (問題の一覧, 台帳の照合の結果)。外部と通信しない。"""
    if mode not in ("fake", "real"):
        raise ValueError(mode)
    if approval is None:
        return ["approval record missing"], None
    probs = [f"missing {k}" for k in T21.APPROVAL_KEYS21 + ("basis", "implementation_version", "conditions_sha256", "global") if approval.get(k) in (None, "")]
    if not probs:
        probs = [f"missing basis.{k}" for k in BASIS_KEYS31 if not (isinstance(approval["basis"], dict) and approval["basis"].get(k))]
    if probs:
        return probs, None
    probs += document_problems31(approval["basis"], run_id, mode)
    want, prefix = (True, FAKE_RUN_PREFIX31) if mode == "fake" else (False, REAL_RUN_PREFIX31)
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
    cond = design["conditions"]
    ident, b = cond.get("identity") or {}, approval["basis"]
    if any(not ident.get(k) for k in IDENTITY_KEYS31) or ident.get("run_id") != run_id or ident.get("unit") != design["unit"]:
        probs.append("run conditions belong to another run or execution unit")
    if (b["request_path"], b["request_sha256"], b["prereg_sha256"]) != (ident.get("request_path"), ident.get("request_sha256"), ident.get("prereg_sha256")) or ident.get("request_path") != REQUEST31 or ident.get("prereg_path") != PREREG31:
        probs.append("approval is based on another request document or another preregistration")
    for k in ("request", "prereg"):
        p = ROOT31 / str(ident.get(f"{k}_path"))
        if not p.exists() or file_sha31(p) != ident.get(f"{k}_sha256"):
            probs.append(f"{k} document is missing or was changed")
    if approval["implementation_version"] != ident.get("implementation_version") or CT24.implementation_version24(cond.get("code") or {}) != ident.get("implementation_version"):
        probs.append("implementation version differs from the approved one")
    if approval["conditions_sha256"] != CT22.sha22(CT22.key_hashes22(cond)):
        probs.append("run conditions differ from the approved ones")
    c = design["caps"]
    for k in ("approved_usd", "max_attempts", "max_billing_unknown"):
        if float(approval[k]) != float(c[k]):
            probs.append(f"{k} differs from the design cap")
    if approval["global"] != c.get("global"):
        probs.append("global caps differ from the approved ones")
    probs += limit_problems31(design)
    la = None
    if ledger_path is None or not Path(ledger_path).exists():
        probs.append("ledger unavailable")
    else:
        la = S17.ledger_attribution(ledger_path, S17.baseline_of(approval), run_id, known_attempts)
        probs += la["problems"]
        try:
            probs += global_problems31(design, run_id, ledger_path)
        except ValueError:
            probs.append("ledger has an unreadable row after the starting point")
    return probs, la


def limit_problems31(design):
    """上限・モデル設定・対話の数が、依頼の値を超えない・違わないこと（模擬の実行にも同じ検査を当てる）。"""
    c, lim, out = design["caps"], UNIT_LIMITS31.get(design["unit"]), []
    if lim is None:
        return ["execution unit is not one of the approved units"]
    if float(c["approved_usd"]) > lim["approved_usd"] + 1e-12 or int(c["max_attempts"]) > lim["max_attempts"] or int(c["max_billing_unknown"]) > 2 or int(c.get("max_transport_attempts_per_call") or 99) > 2:
        out.append("design caps exceed the limits of the approved unit")
    lc = c.get("logical_calls") or {}
    if set(lc) != set(lim["logical_calls"]) or any(int(lc[r]) > lim["logical_calls"][r] for r in lc if r in lim["logical_calls"]):
        out.append("logical call limits exceed the approved unit")
    if design["budget_rule"] != "A":
        out.append("budget rule is not A")
    n = sum(len(d.get("methods") or []) for d in (design["conditions"].get("dialogues") or {}).values())
    if n > lim["n_dialogues"]:
        out.append("more dialogues than the approved unit")
    if int((design["conditions"].get("rules") or {}).get("max_proposals") or 99) > lim["max_proposals"]:
        out.append("more proposals than the approved unit")
    mc = design["conditions"].get("model_cfg") or {}
    if set(mc) != {"P", "I", "FH"}:
        out.append("model settings are missing")
    for r, m in mc.items():
        if m.get("model") != MODEL31 or m.get("reasoning_effort") != EFFORT31[r] or int(m.get("max_completion_tokens") or 0) != OUTPUT_CAPS31.get(r) or m.get("service_tier") != SD.SERVICE_TIER24:
            out.append(f"model settings of role {r} differ from the approved ones")
    return out


class Gate31(CT24.Gate24):
    def problems(self, known_attempts):
        return approval_problems31(self.approval, self.run_id, self.design, self.ledger_path, known_attempts, self.mode)

    def row(self, attempt_id, status, role, dialogue, method, cost_usd=0.0, cost_reserved_usd=0.0, **kw):
        return CT23.Gate23.row(self, attempt_id, status, role, dialogue, method, cost_usd=cost_usd, cost_reserved_usd=cost_reserved_usd, **dict(
            kw, phase=f"step2_pw_v31_{self.design['unit']}", pricing_rule="nd31-conservative（入力 2.75・出力 11.00 米ドル/100 万。標準の処理。キャッシュ書込みと地域加算を全てに見込む）"))


class RunControl31(CT24.RunControl24):
    def identity(self):
        return dict(super().identity(), version=CONTROL31_VERSION)
