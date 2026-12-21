"""承認つきの実行処理への接続（pw-transport-v21、開発版・未採用）。実通信の処理は持たない（送信口は偽の送信口だけ。実送信口は接続していない）。

Transport18〜20 からの差（依頼【7】）:
  1. 応答の再利用の鍵に、最終送信予定本文の署名（モデル・出力上限・指示文・画像の実物・本文のハッシュ）を入れる。
     v18〜v20 の鍵は本文（公開・私的の入力）と対話の条件だけで、指示文・モデル・出力上限を変えても保存した応答を再利用しえた
  2. 実行単位の設計（design21）と承認記録の照合（Gate21）: 承認記録の欄・実行 ID・設計のハッシュ・台帳の帰属（承認時点の行＋同じ実行 ID の正当な追記だけ）を、試行ごとに送信の前に確かめる。
     設計は、モデル・指示文・画像・場面・方式・上限・費用停止の規則のハッシュを持つ。本文が設計と合わない時（指示文・モデル・出力上限・画像）は送らない
  3. 費用停止の規則を選べる: A＝精算済み＋課金不明の留保＋次の予約の上界が上限を超える試行を送らない（第一候補。v18 以来の実装と同じ）、B＝予約額の累計＋次の予約の上界が上限を超える試行を送らない
  4. 台帳は 2 つ: 試行の記録（TempLedger。予約・精算・再利用・停止）と、実台帳と同じ形式の隔離した模擬台帳（1 試行 1 行。run_id・attempt_id・cost_usd・cost_reserved_usd）。
     試行の記録 → 模擬台帳の順に書き、その間で中断した時は再開の最初に欠けた行を補う（二重に書かない）
  5. 送信口（port）は引数で受け取る。v21 にあるのは偽の送信口（FakePort21: 本文のハッシュ・バイト数・鍵だけを記録）だけ。mode="real" は NotConnected21 で止まる
"""
import copy
import hashlib
import json
import os
from pathlib import Path

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w17 import send17 as S17
from ..consensus_w18 import runner18 as RN18
from ..consensus_w19 import runner19 as RN19
from . import send21 as SD21

TRANSPORT21_VERSION = "pw-transport-v21"
FAKE_RUN_PREFIX = "fake-nd-"                     # 無送信の確認の実行 ID の接頭辞（実送信の実行 ID とは別。実の承認を偽の実行に、偽の承認を実の実行に流用できない）
APPROVAL_KEYS21 = ("approved_usd", "approved_by", "approved_at", "quote", "run_id", "unit", "design_sha256", "ledger_at_approval_usd", "ledger_rows_at_approval", "ledger_sha256_at_approval", "max_attempts", "max_billing_unknown", "budget_rule", "mock")
BUDGET_RULES21 = {"A": "精算済み＋課金不明の留保＋次の予約の上界 ≤ 上限", "B": "予約額の累計＋次の予約の上界 ≤ 上限"}
SETTLED = ("ok", "no_output", "invalid_output")


class NotConnected21(RuntimeError):
    """実送信口は v21 では接続していない。"""


class ApprovalStop21(RN.StopRun):
    pass


def sha_obj(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def design21(unit, run_id, conditions, caps, budget_rule, dialogues):
    """実行単位の設計。conditions: モデル・指示文・画像・場面・方式などのハッシュ（呼び出し側が作る）。caps: approved_usd・max_attempts・max_billing_unknown・per_call_output_cap・max_transport_attempts_per_call。"""
    d = {"send_version": TRANSPORT21_VERSION, "unit": unit, "run_id": run_id, "conditions": copy.deepcopy(conditions), "conditions_sha256": sha_obj(conditions), "caps": copy.deepcopy(caps), "budget_rule": budget_rule,
         "dialogues": list(dialogues)}
    d["design_sha256"] = sha_obj(d)
    return d


def design_ok21(d):
    return isinstance(d, dict) and d.get("design_sha256") == sha_obj({k: v for k, v in d.items() if k != "design_sha256"})


def approval_problems21(approval, run_id, design, ledger_path, known_attempts=None, mode="fake"):
    """承認記録・実行 ID・設計・台帳の帰属の照合（外部と通信しない）。戻り値: (問題の一覧, 台帳の照合の結果)。"""
    if mode != "fake":
        raise NotConnected21("実送信の照合と実送信口は v21 では接続していない（無送信の確認だけ）")
    if approval is None:
        return ["approval record missing"], None
    probs = [f"missing {k}" for k in APPROVAL_KEYS21 if approval.get(k) in (None, "")]
    if probs:
        return probs, None
    if approval["mock"] is not True:
        probs.append("approval record is not a mock record (a real approval cannot be used for a fake run)")
    if not str(run_id).startswith(FAKE_RUN_PREFIX):
        probs.append(f"run_id does not start with {FAKE_RUN_PREFIX}")
    if approval["run_id"] != run_id:
        probs.append("run_id differs from the approved run_id")
    if design is None or not design_ok21(design):
        probs.append("design hash is inconsistent (design_sha256 does not match its content)")
        return probs, None
    if design["run_id"] != run_id:
        probs.append("run_id differs from the design run_id")
    if approval["design_sha256"] != design["design_sha256"]:
        probs.append("design hash differs from the approved one")
    if approval["unit"] != design["unit"]:
        probs.append("execution unit differs from the approved one")
    if approval["budget_rule"] != design["budget_rule"]:
        probs.append("budget rule differs from the approved one")
    c = design["caps"]
    for k in ("approved_usd", "max_attempts", "max_billing_unknown"):
        if float(approval[k]) != float(c[k]):
            probs.append(f"{k} differs from the design cap")
    la = None
    if ledger_path is None or not Path(ledger_path).exists():
        probs.append("ledger unavailable")
    else:
        la = S17.ledger_attribution(ledger_path, S17.baseline_of(approval), run_id, known_attempts)
        probs += la["problems"]
    return probs, la


def request_matches_design21(fr, role, design, own_figure_sha=None):
    """最終送信予定本文が設計の実行条件と合うか（モデル・出力上限・指示文・本人の図）。戻り値: 合わない点の一覧。"""
    c = design["conditions"]
    req = fr["request"]
    out = []
    mc = c["model_cfg"][role]
    if req.get("model") != mc["model"]:
        out.append("model")
    if int(req.get("max_completion_tokens")) != int(mc["max_completion_tokens"]):
        out.append("max_completion_tokens")
    if (req.get("reasoning_effort") or None) != (mc.get("reasoning_effort") or None):
        out.append("reasoning_effort")
    if fr["system_sha"] != c["system_sha"][role]:
        out.append("system_prompt")
    if role == "P":
        if own_figure_sha not in (c.get("figure_shas") or []):
            out.append("figure")
        parts = [p for m in req["messages"] if isinstance(m["content"], list) for p in m["content"] if p.get("type") == "image_url"]
        if any(p["image_url"].get("detail") != mc.get("image_detail", "high") for p in parts):
            out.append("image_detail")
        if len(parts) != int(mc.get("n_images", 2)):
            out.append("n_images")
    return out


class FakePort21:
    """偽の送信口。送る直前の本文を受け取り、ハッシュ・バイト数・鍵だけを記録する（本文・画像は持たない。通信しない）。"""

    kind = "fake"

    def __init__(self, path=None):
        self.received, self.path = [], path

    def receive(self, request, call_id, attempt, role, meta=None, run_id=None):
        row = {"call_id": call_id, "attempt": attempt, "attempt_id": f"{call_id}:{attempt}", "role": role, "run_id": run_id, "sha": RN19.sha19(request), "bytes": len(json.dumps(request, ensure_ascii=False).encode("utf-8")),
               "keys": sorted(request), "n_image_parts": sum(1 for m in request["messages"] if isinstance(m["content"], list) for p in m["content"] if p.get("type") == "image_url")}
        row.update({k: (meta or {}).get(k) for k in ("dialogue", "method", "round", "person")})
        self.received.append(row)
        if self.path:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


class Gate21:
    """承認つきの実行の照合と、実台帳と同じ形式の隔離した模擬台帳への記録。実台帳のパスは受け取らない（呼び出し側が隔離した模擬台帳を渡す。is_isolated で確かめる）。"""

    def __init__(self, design, approval, run_id, ledger_path, real_ledger_path=None, mode="fake"):
        self.design, self.approval, self.run_id, self.ledger_path, self.mode = design, approval, run_id, Path(ledger_path), mode
        if mode != "fake":
            raise NotConnected21("実送信の経路は v21 では接続していない")
        if real_ledger_path is not None and Path(real_ledger_path).resolve() == self.ledger_path.resolve():
            raise NotConnected21("実台帳を書き込み先にできない（隔離した模擬台帳だけ）")

    def rows(self):
        return [json.loads(ln) for ln in self.ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()] if self.ledger_path.exists() else []

    def problems(self, known_attempts):
        return approval_problems21(self.approval, self.run_id, self.design, self.ledger_path, known_attempts, self.mode)

    def record(self, attempt_id, status, role, dialogue, method, cost_usd=0.0, cost_reserved_usd=0.0, **kw):
        if any(r.get("run_id") == self.run_id and r.get("attempt_id") == attempt_id for r in self.rows()):
            return False                                               # 既にある（二重に書かない）
        with open(self.ledger_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"run_id": self.run_id, "attempt_id": attempt_id, "status": status, "role": role, "dialogue": dialogue, "method": method, "cost_usd": round(float(cost_usd), 10),
                                     "cost_reserved_usd": round(float(cost_reserved_usd), 10), "ledger_kind": "isolated_mock"}, **kw), ensure_ascii=False) + "\n")
        return True


class Transport21(RN19.Transport19):
    """Transport18 の予約・精算・留保・上限・再利用の流れを保ち、上の 1〜5 を足した送信処理。
    figure_bytes: fn(sha256) → bytes。figure_owner: {sha256: 人物}。research_figure_shas・original_figure_shas: 研究用の図・原図の sha256。eval_markers: 評価側だけの識別値・語。
    gate: Gate21（None なら承認の照合なし＝本文の確認だけの実行）。budget_rule: "A"・"B"。run_id: 実行 ID（試行の記録と模擬台帳の行に書く）。"""

    def __init__(self, ledger, markers, figure_bytes, figure_owner, research_figure_shas=(), original_figure_shas=(), eval_markers=(), final_log=None, port=None, prompt=None, labels=None, gate=None, budget_rule="A", run_id=None, **kw):
        super().__init__(ledger, markers, **kw)
        self.figure_bytes, self.figure_owner = figure_bytes, figure_owner
        self.research_figure_shas, self.original_figure_shas, self.eval_markers = tuple(research_figure_shas), tuple(original_figure_shas), tuple(eval_markers)
        self.final_log, self.prompt, self.labels = final_log, prompt, labels
        self.port = port if port is not None else FakePort21()
        if getattr(self.port, "kind", None) != "fake":
            raise NotConnected21("v21 の送信口は偽の送信口だけ")
        if budget_rule not in BUDGET_RULES21:
            raise ValueError(budget_rule)
        self.gate, self.budget_rule, self.run_id = gate, budget_rule, run_id
        self.reconcile_note = self.reconcile()

    # ---------------------------------------------------------------- 台帳
    def reserved_total_usd(self):
        return round(sum(float(r.get("reserved_usd") or 0) for r in self.ledger.rows if r.get("status") == "reserved"), 8)

    def known_attempt_ids(self):
        return {f"{r['call_id']}:{r['attempt']}" for r in self.ledger.rows if r.get("status") == "reserved"}

    def reconcile(self):
        """試行の記録にあって模擬台帳に行がない精算・留保を補う（試行の記録 → 模擬台帳の間の中断）。"""
        if self.gate is None:
            return None
        have = {r.get("attempt_id") for r in self.gate.rows() if r.get("run_id") == self.run_id}
        n = 0
        for r in self.ledger.rows:
            aid = f"{r.get('call_id')}:{r.get('attempt')}"
            if r.get("status") in SETTLED and aid not in have:
                n += self.gate.record(aid, r["status"], r.get("role"), r.get("dialogue"), r.get("method"), cost_usd=r.get("settled_usd") or 0.0, written_on_resume=True)
                have.add(aid)
            elif r.get("status") == "billing_unknown" and aid not in have:
                n += self.gate.record(aid, "billing_unknown", r.get("role"), r.get("dialogue"), r.get("method"), cost_reserved_usd=r.get("held_usd") or 0.0, written_on_resume=True)
                have.add(aid)
        return {"rows_added_on_resume": n}

    # ---------------------------------------------------------------- 本文
    def _fr(self, role, body):
        return SD21.build_request21(role, body, figure_bytes=self.figure_bytes, model_cfg=self.model_cfg, prompt=self.prompt, labels=self.labels)

    def worst_case(self, role, body):
        fr = self._fr(role, body)
        self._last = fr
        return RN19.worst_case_usd19(fr, {"in": self.budget["price_in"], "out": self.budget["price_out"]}), fr["input_tokens_bound"]

    def _stop(self, tag, call_id, a, role, status, extra, exc):
        row = dict(tag)
        row.update(extra)
        row.update(call_id=call_id, attempt=a, role=role, status=status, run_id=self.run_id)
        self.ledger.add(row)
        raise exc

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        tag = {"dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person")}
        fr = self._fr(role, body)
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        flat = [m for q, ms in self.markers.items() for m in ms if not (role == "P" and q == self_person)]
        own = next((s for s, p in self.figure_owner.items() if p == self_person), None) if role == "P" else None
        sc = SD21.scan_final21(fr, flat, role, own, self.research_figure_shas, self.original_figure_shas, self.eval_markers)
        price = {"in": self.budget["price_in"], "out": self.budget["price_out"]}
        wc, tokens_in = RN19.worst_case_usd19(fr, price), fr["input_tokens_bound"]
        sig = SD21.request_signature21(fr)
        rec = {"call_id": call_id, "role": role, "final_sha": fr["final_sha"], "log_sha": fr["log_sha"], "system_sha": fr["system_sha"], "text_bytes": fr["text_bytes"], "n_images": fr["n_images"], "images": fr["images"],
               "input_tokens_bound": tokens_in, "max_out": fr["max_out"], "worst_case_usd": wc, "scan": sc, "request_bytes": fr.get("request_bytes"), "run_id": self.run_id,
               "dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person"), "call_no": meta.get("call_no")}
        self.final[call_id] = rec
        if self.final_log:
            Path(self.final_log).parent.mkdir(parents=True, exist_ok=True)
            with open(self.final_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        if not sc["ok"]:
            self.ledger.add(dict(tag, call_id=call_id, attempt=0, role=role, status="stopped_before_call", final_sha=fr["final_sha"], run_id=self.run_id,
                                 boundary={"final_body": {"marker_hits": len(sc["marker_hits"]), "eval_marker_hits": len(sc["eval_marker_hits"]), "method_words": sc["method_words"], "dev_words": sc["dev_words"], "image_problems": sc["images"]["problems"]}}))
            raise RL13.BoundaryStop(f"{role}: 最終送信予定本文の境界の検査に不合格")
        # v18 の本文の検査（鍵名・私的資料の目印）
        chk_body = RN.for_check(body)
        if role == "P":
            ptxt = json.dumps(chk_body.get("private"), ensure_ascii=False)
            other = [f"{q}:{len(m)}" for q, ms in self.markers.items() if q != self_person for m in ms if m and m in ptxt]
            b = RL13.check(role, dict(chk_body, private={"own_private_sha": RL13.sha(chk_body.get("private"))}), self.markers, self_person)
            b = dict(b, input_sha=RL13.sha(chk_body), private_marker_hits=b["private_marker_hits"] + other, ok=b["ok"] and not other)
        else:
            b = RL13.check(role, chk_body, self.markers, self_person)
        if not b["ok"]:
            bd = {k: b[k] for k in ("extra_keys", "denied_keys", "private_marker_hits", "method_markers")}
            self.ledger.add(dict(tag, call_id=call_id, attempt=0, role=role, status="stopped_before_call", input_sha=b["input_sha"], boundary=bd, run_id=self.run_id))
            raise RL13.BoundaryStop(f"{role}: 境界の検査に不合格（{ {k: len(v) for k, v in bd.items()} }）")
        base = {"input_sha": b["input_sha"], "final_sha": fr["final_sha"], "request_signature": sig, "run_id": self.run_id}
        rk = RL13.reuse_key(dict(meta, condition=f"{meta.get('condition')}|req:{sig[:24]}"), b["input_sha"])
        prev = self.ledger.ok_row(call_id)
        if prev is not None:
            if prev.get("reuse_key") == rk:
                self.ledger.add(dict(tag, **base, call_id=call_id, attempt=prev["attempt"], role=role, status="replayed", reuse_key=rk, response=prev.get("response")))
                return {"status": "replayed", "response": prev.get("response"), "attempts": 0, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"], "final_sha": fr["final_sha"], "input_tokens_bound": tokens_in}
            self.ledger.add(dict(tag, **base, call_id=call_id, attempt=0, role=role, status="reuse_rejected", reuse_key=rk, saved_reuse_key=prev.get("reuse_key")))
        mine = [r for r in self.ledger.rows if r.get("call_id") == call_id]
        if any(r["status"] == "billing_unknown" for r in mine):
            self._stop(tag, call_id, 0, role, "blocked_billing_unknown", dict(base, reuse_key=rk), RN.StopRun("billing_unknown_pending"))
        res = [r for r in mine if r["status"] == "reserved"]
        closed = {r.get("attempt") for r in mine if r["status"] in SETTLED + ("billing_unknown",)}
        open_res = [r for r in res if r.get("attempt") not in closed]
        if open_res:                                              # 予約だけで応答の記録がない。送ったかどうかが分からないので送り直さない
            r0 = open_res[-1]
            self.ledger.add(dict(tag, **base, call_id=call_id, attempt=r0["attempt"], role=role, status="billing_unknown", reuse_key=rk, held_usd=r0.get("reserved_usd"), why="unresolved_reservation_on_resume"))
            if self.gate is not None:
                self.gate.record(f"{call_id}:{r0['attempt']}", "billing_unknown", role, tag["dialogue"], tag["method"], cost_reserved_usd=r0.get("reserved_usd") or 0.0, why="unresolved_reservation_on_resume")
            raise RN.StopRun("billing_unknown_unresolved_reservation")
        done = sum(1 for r in mine if r["status"] in ("no_output", "invalid_output") and r.get("reuse_key") == rk)
        for a in range(done + 1, self.max_attempts + 1):
            if self.cap is not None and self.n_attempts() >= self.cap:
                self._stop(tag, call_id, a, role, "cap_reached", dict(base, reuse_key=rk, n_attempts=self.n_attempts()), RN.StopRun(f"cap_reached:{self.n_attempts()}"))
            if self.gate is not None:
                d = self.gate.design
                if tag["dialogue"] not in d["dialogues"]:
                    self._stop(tag, call_id, a, role, "approval_stop", dict(base, why=["dialogue is not in the approved execution unit"]), ApprovalStop21("approval_stop:dialogue"))
                mism = request_matches_design21(fr, role, d, own)
                if mism:
                    self._stop(tag, call_id, a, role, "approval_stop", dict(base, why=[f"request differs from the design: {x}" for x in mism]), ApprovalStop21("approval_stop:design_mismatch"))
                if self.budget.get("cap_usd") is None or abs(float(self.budget["cap_usd"]) - float(d["caps"]["approved_usd"])) > 1e-9 or self.budget_rule != d["budget_rule"]:
                    self._stop(tag, call_id, a, role, "approval_stop", dict(base, why=["stop cap or budget rule differs from the approved design"]), ApprovalStop21("approval_stop:cap_or_rule"))
                probs, _ = self.gate.problems(self.known_attempt_ids())
                if probs:
                    self._stop(tag, call_id, a, role, "approval_stop", dict(base, why=probs[:6], n_problems=len(probs)), ApprovalStop21("approval_stop:approval_or_ledger"))
                if self.n_attempts() >= int(d["caps"]["max_attempts"]):
                    self._stop(tag, call_id, a, role, "cap_reached", dict(base, reuse_key=rk, n_attempts=self.n_attempts(), by="design"), RN.StopRun(f"cap_reached:{self.n_attempts()}"))
                if self.billing_unknown_total() >= int(d["caps"]["max_billing_unknown"]):
                    self._stop(tag, call_id, a, role, "blocked_billing_unknown", dict(base, by="design"), RN.StopRun("billing_unknown_limit"))
            cap_usd = self.budget.get("cap_usd")
            if cap_usd is not None:
                used = self.spent_usd() if self.budget_rule == "A" else self.reserved_total_usd()
                if used + wc > cap_usd + 1e-12:
                    self._stop(tag, call_id, a, role, "budget_cap_reached", dict(base, reuse_key=rk, budget_rule=self.budget_rule, spent_usd=self.spent_usd(), reserved_total_usd=self.reserved_total_usd(), next_worst_case_usd=wc, cap_usd=cap_usd),
                               RN.StopRun("budget_cap_reached"))
            self.ledger.add(dict(tag, **base, call_id=call_id, attempt=a, role=role, status="reserved", reuse_key=rk, reserved_usd=wc, input_tokens_bound=tokens_in))
            self.n_sent += 1
            aid = f"{call_id}:{a}"
            if self.crash.get("point") == "after_reserve" and self.crash.get("role") == role and self.n_sent >= self.crash.get("nth", 1):
                os._exit(21)
            self.port.receive(fr["request"], call_id, a, role, meta, run_id=self.run_id)
            resp = responder(body, a)
            if self.crash.get("point") == "after_response_before_ledger" and self.crash.get("role") == role and self.n_sent >= self.crash.get("nth", 1):
                os._exit(22)
            if isinstance(resp, dict) and resp.get("billing_unknown"):
                self.ledger.add(dict(tag, **base, call_id=call_id, attempt=a, role=role, status="billing_unknown", reuse_key=rk, held_usd=wc))
                if self.gate is not None:
                    self.gate.record(aid, "billing_unknown", role, tag["dialogue"], tag["method"], cost_reserved_usd=wc)
                raise RN.StopRun("billing_unknown")
            settle = round(tokens_in * self.budget["price_in"] + (len(json.dumps(resp, ensure_ascii=False).encode("utf-8")) if resp is not None else 0) * self.budget["price_out"], 8)
            err = None if resp is None else (validate(resp) if validate else None)
            st = "no_output" if resp is None else ("invalid_output" if err else "ok")
            row = dict(tag, **base, call_id=call_id, attempt=a, role=role, status=st, reuse_key=rk, settled_usd=settle)
            if st == "invalid_output":
                row.update(error=str(err)[:200], response=resp)
            elif st == "ok":
                row.update(response=resp, usage_source="mock_estimate")
            self.ledger.add(row)
            if self.crash.get("point") == "after_journal_before_ledger" and self.crash.get("role") == role and self.n_sent >= self.crash.get("nth", 1):
                os._exit(24)                                       # 試験用: 試行の記録の後・模擬台帳の前の中断
            if self.gate is not None:
                self.gate.record(aid, st, role, tag["dialogue"], tag["method"], cost_usd=settle)
            if st == "ok":
                return {"status": "ok", "response": resp, "attempts": a, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"], "final_sha": fr["final_sha"], "input_tokens_bound": tokens_in}
        self.ledger.add(dict(tag, **base, call_id=call_id, attempt=self.max_attempts, role=role, status="technical_failure", reuse_key=rk))
        return {"status": "technical_failure", "response": None, "attempts": self.max_attempts, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"], "final_sha": fr["final_sha"], "input_tokens_bound": tokens_in}
