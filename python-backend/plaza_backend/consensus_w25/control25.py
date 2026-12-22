"""I′ 単独の実抽出診断の、実行の固定・承認・停止の照合（pw-control-v25、開発版・未採用）。control24 の照合（保存物・帰属・台帳・生の応答）はそのまま使い、承認の根拠と上限だけを今回の依頼に替える。

  単位は一つ（iprime_diag）: I′ だけ・5 論理呼び出し・各最大 2 試行・計 10 試行・停止上限 1.20 米ドル・出力上限 4,000。v24 の承認記録・上限・残額は受け付けない（実行 ID の接頭辞・依頼の写し・台帳の起点が違う）
  条件の identity に、5 件の送信予定本文（inputs_sha256）と、事前の期待・評価基準（criteria_sha256）のハッシュを入れる。どちらかが変われば承認に合わない
"""
import json
from pathlib import Path

from ..consensus_w17 import send17 as S17
from ..consensus_w21 import transport21 as T21
from ..consensus_w22 import control22 as CT22
from ..consensus_w23 import control23 as CT23
from ..consensus_w24 import control24 as CT24
from ..consensus_w24 import send24 as SD
from . import CONTROL25_VERSION

ROOT25 = CT24.ROOT24
FAKE_RUN_PREFIX25, REAL_RUN_PREFIX25 = "fake-nd25-", "nd25-"
UNIT25 = "iprime_diag"
UNIT_LIMITS25 = {UNIT25: {"approved_usd": 1.20, "max_attempts": 10, "logical_calls": {"I": 5}}}                 # 2026-12-22 の pw-dev-v25 の依頼【7】（増やさない・流用しない）
MODEL25, EFFORT25, OUTPUT_CAP25 = "gpt-6.2-sol", "low", 4000
REQUEST25 = "doc/research/spatial_consensus/step2_v2/pref_weights/v25/protocol/request_pw_v25_2026-12-22.md"
IDENTITY_KEYS25 = ("run_id", "unit", "request_path", "request_sha256", "implementation_version", "inputs_sha256", "criteria_sha256", "source_run_id")
BASIS_KEYS25 = ("request_path", "request_sha256", "section", "delegation")
HALT_REASONS25 = dict(CT24.HALT_REASONS24, first_check_failed="最初の発話の確認が成立しない（残る発話を送らない）", source_mismatch="旧い実行の公開発話の由来が照合に合わない")


def identity25(run_id, code, inputs_sha256, criteria_sha256, source_run_id, request_path=REQUEST25):
    p = ROOT25 / request_path
    return {"run_id": run_id, "unit": UNIT25, "request_path": str(request_path), "request_sha256": CT24.file_sha24(p) if p.exists() else None, "implementation_version": CT24.implementation_version24(code),
            "inputs_sha256": inputs_sha256, "criteria_sha256": criteria_sha256, "source_run_id": source_run_id}


def run_conditions25(common, dialogues, identity):
    return {**CT22.run_conditions22(common, dialogues), "control_version": CONTROL25_VERSION, "identity": dict(identity)}


def approval_problems25(approval, run_id, design, ledger_path, known_attempts=None, mode="fake"):
    """戻り値: (問題の一覧, 台帳の照合の結果)。外部と通信しない。"""
    if mode not in ("fake", "real"):
        raise ValueError(mode)
    if approval is None:
        return ["approval record missing"], None
    probs = [f"missing {k}" for k in T21.APPROVAL_KEYS21 + ("basis", "implementation_version", "conditions_sha256") if approval.get(k) in (None, "")]
    if not probs:
        probs = [f"missing basis.{k}" for k in BASIS_KEYS25 if not (isinstance(approval["basis"], dict) and approval["basis"].get(k))]
    if probs:
        return probs, None
    want, prefix = (True, FAKE_RUN_PREFIX25) if mode == "fake" else (False, REAL_RUN_PREFIX25)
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
    if any(not ident.get(k) for k in IDENTITY_KEYS25) or ident.get("run_id") != run_id or ident.get("unit") != design["unit"]:
        probs.append("run conditions belong to another run or execution unit")
    if (b["request_path"], b["request_sha256"]) != (ident.get("request_path"), ident.get("request_sha256")) or ident.get("request_path") != REQUEST25:
        probs.append("approval is based on another request document")
    p = ROOT25 / str(ident.get("request_path"))
    if not p.exists() or CT24.file_sha24(p) != ident.get("request_sha256"):
        probs.append("request document is missing or was changed")
    if approval["implementation_version"] != ident.get("implementation_version") or CT24.implementation_version24(cond.get("code") or {}) != ident.get("implementation_version"):
        probs.append("implementation version differs from the approved one")
    if approval["conditions_sha256"] != CT22.sha22(CT22.key_hashes22(cond)):
        probs.append("run conditions differ from the approved ones")
    c = design["caps"]
    for k in ("approved_usd", "max_attempts", "max_billing_unknown"):
        if float(approval[k]) != float(c[k]):
            probs.append(f"{k} differs from the design cap")
    probs += limit_problems25(design)
    la = None
    if ledger_path is None or not Path(ledger_path).exists():
        probs.append("ledger unavailable")
    else:
        la = S17.ledger_attribution(ledger_path, S17.baseline_of(approval), run_id, known_attempts)
        probs += la["problems"]
    return probs, la


def limit_problems25(design):
    """上限・モデル設定が依頼の値を超えない・違わないこと（模擬の実行にも同じ検査を当てる）。"""
    c, lim, out = design["caps"], UNIT_LIMITS25.get(design["unit"]), []
    if lim is None:
        return ["execution unit is not one of the approved units"]
    if float(c["approved_usd"]) > lim["approved_usd"] + 1e-12 or int(c["max_attempts"]) > lim["max_attempts"] or int(c["max_billing_unknown"]) > 2 or int(c.get("max_transport_attempts_per_call") or 99) > 2:
        out.append("design caps exceed the limits of the approved unit")
    lc = c.get("logical_calls") or {}
    if set(lc) != {"I"} or int(lc["I"]) > lim["logical_calls"]["I"]:
        out.append("logical call limits exceed the approved unit")
    if design["budget_rule"] != "A":
        out.append("budget rule is not A")
    mc = design["conditions"].get("model_cfg") or {}
    if set(mc) != {"I"}:
        out.append("model settings must be for the interpreter only")
    for r, m in mc.items():
        if m.get("model") != MODEL25 or m.get("reasoning_effort") != EFFORT25 or int(m.get("max_completion_tokens") or 0) != OUTPUT_CAP25 or m.get("service_tier") != SD.SERVICE_TIER24:
            out.append(f"model settings of role {r} differ from the approved ones")
    return out


class Gate25(CT24.Gate24):
    def problems(self, known_attempts):
        return approval_problems25(self.approval, self.run_id, self.design, self.ledger_path, known_attempts, self.mode)

    def row(self, attempt_id, status, role, dialogue, method, cost_usd=0.0, cost_reserved_usd=0.0, **kw):
        """台帳の行の形と鍵・二重の行の防止は Gate23 と同じ。段階・単価の規則の名前だけを今回のものにする。"""
        return CT23.Gate23.row(self, attempt_id, status, role, dialogue, method, cost_usd=cost_usd, cost_reserved_usd=cost_reserved_usd, **dict(
            kw, phase="step2_pw_v25_iprime_diag", pricing_rule="nd25-conservative（入力 2.75・出力 11.00 米ドル/100 万。標準の処理。キャッシュ書込みと地域加算を全てに見込む）"))


class RunControl25(CT24.RunControl24):
    def identity(self):
        return dict(super().identity(), version=CONTROL25_VERSION)

    def halt(self, reason, detail=None, **where):
        first = not self.hp.exists()
        row = super().halt(reason, detail, **where)
        if first and row.get("meaning") is None and reason in HALT_REASONS25:
            row = dict(row, meaning=HALT_REASONS25[reason])
            self.hp.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return row
