"""実行の固定・承認・台帳・保存物の帰属の照合（pw-control-v24、開発版・未採用）。control23 は変えない。

control23 からの差:
  1. 実行 ID・実施単位に加えて、依頼の原文（パスとハッシュ）と実行版（コードのハッシュのまとめ）を条件の identity に入れる。承認記録・設計・条件・今の依頼の写しの 4 つが同じ依頼・同じ版を指すことを照合する。旧い依頼・旧い承認・旧い版の記録は使えない。依頼の後の利用者の追加の指示（接続確認の停止上限）の原文も、同じ方法で照合する
  2. 承認記録に、依頼の該当箇所・委任条件（basis）と、承認の時点の実台帳の行数・累計・ハッシュを必須にする
  3. 停止の理由に、予期しない内部例外（internal_exception）を足す
  4. 照合を、承認記録の作成・実行の開始・再開（preflight24）に加えて、保存応答の再利用と台帳への同期の直前にも呼べる形にする（verify24）
  5. 生の応答の本体は限定領域、通常の領域には参照だけを置くので、両方の対応も確かめる
"""
import hashlib
import json
from pathlib import Path

from ..consensus_w17 import send17 as S17
from ..consensus_w21 import transport21 as T21
from ..consensus_w22 import control22 as CT22
from ..consensus_w23 import control23 as CT23
from . import CONTROL24_VERSION
from . import faults24 as FT
from . import send24 as SD

ROOT24 = Path(__file__).resolve().parents[3]
FAKE_RUN_PREFIX24, REAL_RUN_PREFIX24 = "fake-nd24-", "nd24-"
# 2026-12-22 の pw-dev-v24 の依頼【5】で条件付きに認められた 2 単位の上限（増やさない・流用しない）。接続確認の停止上限は、同日の利用者の追加の指示で 0.72 から 1.00 米ドルに変わった（ADDENDUM24）
ADDENDUM24 = "doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/request_addendum_pw_v24_2026-12-22_connect_cap.md"
UNIT_LIMITS24 = {"connect": {"approved_usd": 1.00, "max_attempts": 6, "logical_calls": {"P": 1, "I": 1, "FH": 1}},
                 "pilot": {"approved_usd": 13.97, "max_attempts": 148, "logical_calls": {"P": 42, "I": 22, "FH": 10}}}
MODEL24, EFFORT24, OUTPUT_CAPS24 = CT23.MODEL23, CT23.EFFORT23, dict(CT23.OUTPUT_CAPS23)
HALT_REASONS24 = dict(CT22.HALT_REASONS22, **{FT.REASON24: FT.MEANING24})
BASIS_KEYS24 = ("request_path", "request_sha256", "amendment_path", "amendment_sha256", "section", "delegation")
IDENTITY_KEYS24 = ("run_id", "unit", "request_path", "request_sha256", "amendment_path", "amendment_sha256", "implementation_version")
RAW_REL24 = Path("persona_and_evaluator_only") / "ledgers" / "raw_responses.jsonl"          # 生の応答の本体（本人役と評価側だけの領域）
PreflightStop24, Journal24, read_jsonl24, file_sha24 = CT23.PreflightStop23, CT23.Journal23, CT23.read_jsonl23, CT23.file_sha23


def implementation_version24(code):
    """実行版: コードのハッシュの表（common_conditions の code）を一つにまとめた値。"""
    return CT22.sha22(code)


def identity24(run_id, unit, request_path, code):
    p, q = ROOT24 / request_path, ROOT24 / ADDENDUM24
    return {"run_id": run_id, "unit": unit, "request_path": str(request_path), "request_sha256": file_sha24(p) if p.exists() else None, "amendment_path": ADDENDUM24, "amendment_sha256": file_sha24(q) if q.exists() else None, "implementation_version": implementation_version24(code)}


def run_conditions24(run_id, unit, common, dialogues, request_path):
    return {**CT22.run_conditions22(common, dialogues), "control_version": CONTROL24_VERSION, "identity": identity24(run_id, unit, request_path, common["code"])}


# ------------------------------------------------------------------------------------ 承認
def approval_problems24(approval, run_id, design, ledger_path, known_attempts=None, mode="fake"):
    """戻り値: (問題の一覧, 台帳の照合の結果)。外部と通信しない。"""
    if mode not in ("fake", "real"):
        raise ValueError(mode)
    if approval is None:
        return ["approval record missing"], None
    probs = [f"missing {k}" for k in T21.APPROVAL_KEYS21 + ("basis", "implementation_version", "conditions_sha256") if approval.get(k) in (None, "")]
    if not probs:
        probs = [f"missing basis.{k}" for k in BASIS_KEYS24 if not (isinstance(approval["basis"], dict) and approval["basis"].get(k))]
    if probs:
        return probs, None
    want, prefix = (True, FAKE_RUN_PREFIX24) if mode == "fake" else (False, REAL_RUN_PREFIX24)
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
    if any(not ident.get(k) for k in IDENTITY_KEYS24) or ident.get("run_id") != run_id or ident.get("unit") != design["unit"]:
        probs.append("run conditions belong to another run or execution unit")
    if (b["request_path"], b["request_sha256"]) != (ident.get("request_path"), ident.get("request_sha256")):
        probs.append("approval is based on another request document")
    p = ROOT24 / str(ident.get("request_path"))
    if not p.exists() or file_sha24(p) != ident.get("request_sha256"):
        probs.append("request document is missing or was changed")
    if (b["amendment_path"], b["amendment_sha256"]) != (ident.get("amendment_path"), ident.get("amendment_sha256")):
        probs.append("approval is based on another amendment of the request")
    q = ROOT24 / str(ident.get("amendment_path"))
    if not q.exists() or file_sha24(q) != ident.get("amendment_sha256"):
        probs.append("amendment of the request is missing or was changed")
    if approval["implementation_version"] != ident.get("implementation_version") or implementation_version24(cond.get("code") or {}) != ident.get("implementation_version"):
        probs.append("implementation version differs from the approved one")
    if approval["conditions_sha256"] != CT22.sha22(CT22.key_hashes22(cond)):
        probs.append("run conditions differ from the approved ones")
    c = design["caps"]
    for k in ("approved_usd", "max_attempts", "max_billing_unknown"):
        if float(approval[k]) != float(c[k]):
            probs.append(f"{k} differs from the design cap")
    if mode == "real":
        probs += _real_limits(design)
    la = None
    if ledger_path is None or not Path(ledger_path).exists():
        probs.append("ledger unavailable")
    else:
        la = S17.ledger_attribution(ledger_path, S17.baseline_of(approval), run_id, known_attempts)
        probs += la["problems"]
    return probs, la


def _real_limits(design):
    c, lim, out = design["caps"], UNIT_LIMITS24.get(design["unit"]), []
    if lim is None:
        return ["execution unit is not one of the approved units"]
    if float(c["approved_usd"]) > lim["approved_usd"] + 1e-12 or int(c["max_attempts"]) > lim["max_attempts"] or int(c["max_billing_unknown"]) > 2 or int(c.get("max_transport_attempts_per_call") or 99) > 2:
        out.append("design caps exceed the limits of the approved unit")
    lc = c.get("logical_calls") or {}
    if set(lc) != set(lim["logical_calls"]) or any(int(lc[r]) > lim["logical_calls"][r] for r in lc if r in lim["logical_calls"]):
        out.append("logical call limits exceed the approved unit")
    if design["budget_rule"] != "A":
        out.append("budget rule is not A")
    mc = design["conditions"].get("model_cfg") or {}
    if set(mc) != {"P", "I", "FH"}:
        out.append("model settings are missing")
    for r, m in mc.items():
        if m.get("model") != MODEL24 or m.get("reasoning_effort") != EFFORT24 or int(m.get("max_completion_tokens") or 0) != OUTPUT_CAPS24.get(r) or m.get("service_tier") != SD.SERVICE_TIER24:
            out.append(f"model settings of role {r} differ from the approved ones")
    return out


class Gate24(CT23.Gate23):
    """承認の照合と台帳への記録。台帳の鍵・行の形式・二重の行の防止は Gate23 と同じ。"""

    def problems(self, known_attempts):
        return approval_problems24(self.approval, self.run_id, self.design, self.ledger_path, known_attempts, self.mode)

    def row(self, attempt_id, status, role, dialogue, method, cost_usd=0.0, cost_reserved_usd=0.0, **kw):
        return super().row(attempt_id, status, role, dialogue, method, cost_usd=cost_usd, cost_reserved_usd=cost_reserved_usd, **dict(
            kw, phase="step2_pw_v24_nd", pricing_rule="nd24-conservative（入力 2.75・出力 11.00 米ドル/100 万。標準の処理。キャッシュ書込みと地域加算を全てに見込む）"))


# ------------------------------------------------------------------------------------ 条件・停止
class RunControl24(CT23.RunControl23):
    def identity(self):
        a = ((self.gate.approval or {}) if self.gate is not None else {})
        return dict(super().identity(), version=CONTROL24_VERSION, approval_basis=a.get("basis"))

    def check_saved(self):
        out = super().check_saved()
        if (self.dir / RAW_REL24).exists() and not (self.cp.exists() and self.ip.exists()):
            out.append(("condition_mismatch", "saved raw responses exist without run_conditions.json or identity.json"))
        return out

    def halt(self, reason, detail=None, **where):
        first = not self.hp.exists()
        row = super().halt(reason, detail, **where)
        if first and row.get("meaning") is None and reason in HALT_REASONS24:
            row = dict(row, meaning=HALT_REASONS24[reason])
            self.hp.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return row


# ------------------------------------------------------------------------------------ 照合


def raw_index_problems24(run_dir, index, raw, bad_raw=()):
    """通常領域の参照の行と、限定領域の生の応答の対応。戻り値: [(理由, 問題)]。"""
    out, by = [], {}
    if bad_raw:
        out.append(("ledger_mismatch", f"unreadable raw response rows: {list(bad_raw)[:5]}"))
    for r in raw:
        if r.get("attempt_id") in by:
            out.append(("condition_mismatch", f"raw response {str(r.get('attempt_id'))[:16]}… appears twice"))
        by[r.get("attempt_id")] = r
    for r in index:
        q, x = by.get(r.get("attempt_id")), r.get("response") or {}
        if q is None:
            out.append(("condition_mismatch", f"response reference {str(r.get('attempt_id'))[:16]}… has no raw response"))
        elif hashlib.sha256((q["response"].get("text") or "").encode("utf-8", "surrogatepass")).hexdigest() != x.get("text_sha256") or any(q.get(k) != r.get(k) for k in ("run_id", "role", "final_sha", "dialogue", "method", "round", "person")):
            out.append(("condition_mismatch", f"response reference {str(r.get('attempt_id'))[:16]}… differs from the raw response"))
    return out


def verify24(control, journal, responses_path, raw_path):
    """実行 ID・実施単位・実行版・条件・承認の根拠・台帳の起点・この実行の試行と応答と台帳の行の対応。読むだけ。戻り値: [(理由, 問題)]。"""
    probs = control.check_saved()
    raw, bad = read_jsonl24(raw_path)
    idx, bad_i = read_jsonl24(responses_path)
    g = control.gate
    lrows = g.rows() if g is not None else None
    probs += CT23.ownership_problems23(control.run_id, journal, raw, list(bad) + list(bad_i), lrows)
    probs += raw_index_problems24(control.dir, idx, raw, bad)
    if g is not None:
        known = {f"{r['call_id']}:{r['attempt']}" for r in journal.rows if r.get("status") == "reserved"}
        ps, _ = g.problems(known)
        probs += [("ledger_mismatch" if "ledger" in p else "approval_stop", p) for p in ps]
    return probs


def worst_reason24(probs):
    order = ("approval_stop", "condition_mismatch", "ledger_mismatch")
    return min((r for r, _ in probs), key=order.index)


def preflight24(control, journal, responses_path, raw_path):
    """最初の書込みより前の照合。合わなければ PreflightStop24（何も書かない）。"""
    probs = verify24(control, journal, responses_path, raw_path)
    if probs:
        raise PreflightStop24(worst_reason24(probs), [p for _, p in probs])
    return {"ok": True, "n_journal": len(journal.rows), "n_responses": len(read_jsonl24(raw_path)[0]), "n_ledger_rows": len(control.gate.rows()) if control.gate is not None else None}
