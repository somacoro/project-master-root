"""送信処理（pw-transport-v25、開発版・未採用）。transport24 から analysis/spatial_step2_pw_v25_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。順番・予約・精算・停止・再試行の規則は transport24 と同じ。

transport24 からの差（2 点だけ）:
  1. 失敗・停止の行に、区分（failure_class。failure25）を足す。行の status は変えない
  2. 公開発話の由来の照合に、この実行の記録に加えて、照合済みの旧い実行の公開発話の記録（sources。source25）を使える。検査の対象・目印・規則は変えない。sources がなければ transport24 と同じ

以下は transport24 の説明。

transport23 からの差:
  1. 応答の検証関数の中の例外を、LLM の形式不正として送り直さない。応答と精算（または留保）を残し、停止（internal_exception）を試行の記録と halt.json に保存する。検証・適用・支援処理の内部例外も同じ入口（internal_fault24）で止める
  2. 応答の処理区分（service_tier）を保存し、要求した区分と違う・入っていない時は、設定の異常として止める。その試行の費用は、最も高い区分の倍率までの最大額で課金不明として留保する
  3. 生の応答の本体は限定領域（persona_and_evaluator_only/ledgers/raw_responses.jsonl）に先に保存し、通常の領域（ledgers/responses.jsonl）には使用量などと参照（ハッシュ・文字数・場所）だけを置く。
     試行の記録に残す応答は、本人役は公開の欄（発話・明示反応）だけ、解釈器・FH は検証に合格した文だけ。形式不正の応答は種類と参照だけ
  4. 保存した応答の再利用の前と、台帳へ書く前にも、実行 ID・実施単位・実行版・条件・承認の根拠・台帳の起点・この実行の行の対応を照合する（control24.verify24）。合わなければ書かずに止める
  5. 画像の入力の上界の根拠が当てはまらない大きさの画像は送らない（安全な予約額を確保できない）
"""
import hashlib
import json
import os
from pathlib import Path

from ..consensus_pub import llm_io as IO
from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w19 import runner19 as RN19
from ..consensus_w21 import send21 as SD21
from ..consensus_w21 import transport21 as T21
from ..consensus_w22 import transport22 as T22
from ..consensus_w23 import boundary23 as BD
from ..consensus_w24 import control24 as CT
from ..consensus_w24 import faults24 as FT
from ..consensus_w24 import send24 as SD
from . import TRANSPORT25_VERSION
from . import failure25 as FL

CRASH_CODES24 = dict(T22.CRASH_CODES22, after_account_row_before_halt=28, after_stop_row_before_halt=29, after_raw_before_reference=30, after_fault_row_before_halt=31)
CLOSED, OUTCOMES = T22.CLOSED, T22.OUTCOMES
RESP_KEYS = ("text", "usage", "request_id", "model", "finish_reason", "latency_ms", "service_tier")


def body_for_log24(fr):
    """保存用の要求本文: 画像のデータを、その SHA-256 とバイト数に替える（ほかは送った本文と同じ）。"""
    import base64
    import copy
    q = copy.deepcopy(fr["request"])
    for m in q["messages"]:
        for part in m["content"] if isinstance(m["content"], list) else []:
            if part.get("type") == "image_url":
                b = base64.b64decode(part["image_url"]["url"].split(",", 1)[1])
                part["image_url"]["url"] = f"sha256:{hashlib.sha256(b).hexdigest()} bytes:{len(b)}"
    return q


class Transport25(T22.Transport22):
    def __init__(self, *a, **kw):
        self._ready, self.body_sink, self.sources = False, kw.pop("body_sink", None), kw.pop("sources", None) or {}
        super().__init__(*a, **kw)

    def recover22(self):                                         # 親の初期化からは何もしない
        return None

    def preflight(self):
        r = CT.preflight24(self.control, self.ledger, self.rp, self.raw_path)
        self._ready = "preflight"
        return r

    # ------------------------------------------------------------------ 生の応答・照合・内部例外
    @property
    def raw_path(self):
        return Path(self.control.dir) / CT.RAW_REL24

    def responses(self):
        """試行 ID → 生の応答（限定領域の本体）。"""
        return {r["attempt_id"]: r for r in CT.read_jsonl24(self.raw_path)[0]}

    @staticmethod
    def text_ref24(text):
        t = text or ""
        return {"text_sha256": hashlib.sha256(t.encode("utf-8", "surrogatepass")).hexdigest(), "text_chars": len(t), "text_ref": "raw_responses（限定領域。attempt_id で引く）"}

    def _append(self, path, row):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", errors="surrogatepass") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def _reference_row(self, raw):
        r = raw["response"]
        return dict({k: v for k, v in raw.items() if k != "response"}, response=dict({k: r.get(k) for k in RESP_KEYS if k != "text"}, **self.text_ref24(r.get("text"))))

    def _save_raw24(self, aid, role, tag, final_sha, resp):
        raw = {"attempt_id": aid, "run_id": self.run_id, "role": role, **tag, "final_sha": final_sha, "response": {k: resp.get(k) for k in RESP_KEYS}}
        self._append(self.raw_path, raw)
        self._crash("after_raw_before_reference", role)
        self._append(self.rp, self._reference_row(raw))

    def _verify24(self, where, tag, call_id, role):
        """保存した応答の再利用・台帳への同期の直前の照合。合わなければ、停止を保存して止める（台帳・応答は変えない）。"""
        if self.control is None:
            return
        probs = CT.verify24(self.control, self.ledger, self.rp, self.raw_path)
        if probs:
            why = CT.worst_reason24(probs)
            self._stop22(tag, call_id, 0, role, "verification_failed", f"{where}: " + "; ".join(str(p) for _, p in probs)[:240], T21.ApprovalStop21(f"{why}:{where}"), halt=why, where=where)

    def internal_fault24(self, stage, e, tag, role=None, call_id=None, attempt=0, **extra):
        """内部例外の記録と停止の保存。戻り値: 送出する例外（InternalFault24）。"""
        info = e if isinstance(e, dict) else FT.describe24(e)
        self._w(tag, call_id, attempt, role, "internal_fault", stage=stage, halt=FT.REASON24, **info, **extra)
        self._crash("after_fault_row_before_halt", role)
        self._halt(FT.REASON24, f"{stage}:{info.get('error_type')} {info.get('where')}", tag, call_id)
        return FT.InternalFault24(stage, info)

    @staticmethod
    def public_part24(obj):
        """本人役の応答のうち、公開される欄だけ（発話と明示反応）。ほかの欄は件数も含めて限定領域の本体にだけ残る。"""
        out = {k: obj[k] for k in ("utterance",) if k in obj}
        if "reaction" in obj:
            rx = obj["reaction"]
            out["reaction"] = {k: rx.get(k) for k in ("choice", "to")} if isinstance(rx, dict) else rx
        return out

    def _outcome(self, tag, base, call_id, a, role, resp, validate):
        """保存済みの生の応答の復号と検証。形式不正は種類と参照だけを残して次の試行へ。検証関数の中の例外は、形式不正と区別して止める。"""
        text, fin, ref = resp.get("text"), resp.get("finish_reason"), self.text_ref24(resp.get("text"))
        if not text:
            self._w(tag, call_id, a, role, "no_output", error=f"empty_content:finish_reason={fin}", **base)
            return None
        if fin not in (None, "stop"):
            self._w(tag, call_id, a, role, "invalid_output", error=f"finish_reason:{fin}", response_ref=ref, **base)
            return None
        try:
            obj, err = T22.decode22(role, text)
            if err is None and validate is not None:
                err = validate(obj)
        except Exception as e:  # noqa: BLE001
            raise self.internal_fault24("response_validator", e, tag, role=role, call_id=call_id, attempt=a, response_ref=ref) from e
        if err:
            self._w(tag, call_id, a, role, "invalid_output", error=str(err)[:200], response_ref=ref, **base)
            return None
        obj = self.public_part24(obj) if role == "P" else obj
        self._w(tag, call_id, a, role, "ok", response=obj, response_ref=ref, **base)
        return obj

    # ------------------------------------------------------------------ 会計
    def logical_calls(self):
        out = {}
        for (c, _), v in self._attempts().items():
            if "released_not_sent" not in v:
                out.setdefault(v["reserved"].get("role"), set()).add(c)
        return {k: len(v) for k, v in sorted(out.items())}

    def _halt_row(self, r):
        """試行の記録の行が示す停止の理由（なければ None）。"""
        if r.get("halt"):
            return r["halt"]
        return "bound_exceeded" if r.get("status") in ("settled", "billing_unknown") and r.get("bound_exceeded") else None

    def _stop22(self, tag, call_id, a, role, status, why, exc, halt=None, **extra):
        self._w(tag, call_id, a, role, status, why=why, halt=halt, **extra)
        self._crash("after_stop_row_before_halt", role)
        if halt:
            self._halt(halt, why, tag, call_id)
        raise exc

    def _crash(self, point, role):
        if self.crash.get("point") == point and self.crash.get("role") in (None, role) and self.n_sent >= self.crash.get("nth", 1):
            os._exit(CRASH_CODES24[point])

    def _w(self, tag, call_id, attempt, role, status, **kw):
        if kw.get("halt") is None:
            kw.pop("halt", None)
        c = FL.outcome_class25(status, error=kw.get("error"), why=kw.get("why"), http_status=kw.get("http_status"), halt=kw.get("halt"))
        if c is not None:
            kw["failure_class"] = c
        return super()._w(tag, call_id, attempt, role, status, **kw)

    def _settle(self, tag, call_id, a, role, resp, bound, wc, on_resume=False, max_out=None):
        u, extra = resp.get("usage"), ({"written_on_resume": True} if on_resume else {})
        bad = SD.usage_problem24(u, resp.get("text"))
        u = u if isinstance(u, dict) else {}
        num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None  # noqa: E731
        pt, ct = num(u.get("prompt_tokens")), num(u.get("completion_tokens"))
        over = bool((pt is not None and pt > bound) or (max_out is not None and ct is not None and ct > max_out))
        tier_bad = None if self._tier_expected(role) is None else SD.tier_problem24(self._tier_expected(role), resp.get("service_tier"))
        info = {"service_tier": resp.get("service_tier"), "prompt_tokens": pt, "completion_tokens": ct, "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                "finish_reason": resp.get("finish_reason"), "response_model": resp.get("model"), "latency_ms": resp.get("latency_ms"), "fake_usage": bool(u.get("fake"))}
        pin, pout = self.budget["price_in"], self.budget["price_out"]
        if bad or tier_bad:
            mul = SD.TIER_WORST_MULTIPLIER24 if tier_bad else 1.0             # 処理区分が分からない・違う時は、最も高い区分の料金までを見込む
            held = round(max(wc, (max(pt or 0, bound) * pin + max(ct or 0, max_out or 0) * pout) * mul), 10)
            self._w(tag, call_id, a, role, "billing_unknown", held_usd=held, why=";".join(x for x in (bad, tier_bad) if x), bound_exceeded=over, usage_seen=sorted(u), halt="transport_auth_config" if tier_bad else None, **info, **extra)
            st = {"unknown": True, "bound_exceeded": over}
        else:
            cost = round(pt * pin + ct * pout, 10)
            self._w(tag, call_id, a, role, "settled", settled_usd=cost, bound_exceeded=over, cost_estimate_standard=SD.cost_estimate24(u), **info, **extra)
            st = {"unknown": False, "cost": cost, "bound_exceeded": over, "info": info, "aid": f"{call_id}:{a}"}
        self._crash("after_account_row_before_halt", role)
        if over:
            self._halt("bound_exceeded", f"prompt_tokens={pt} bound={bound} completion_tokens={ct} max_out={max_out}", tag, call_id)
        elif tier_bad:
            self._halt("transport_auth_config", tier_bad, tag, call_id)
        elif bad and self.billing_unknown_total() >= self.max_billing_unknown:
            self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", tag, call_id)
        return dict(st, tier_problem=tier_bad)

    def _tier_expected(self, role):
        return (self.model_cfg.get(role) or {}).get("service_tier")

    def _gate_sync(self, on_resume=False):
        if self.gate is None:
            return 0
        have = {r.get("attempt_id") for r in self.gate.rows() if r.get("run_id") == self.run_id}
        n, extra = 0, ({"written_on_resume": True} if on_resume else {})
        todo = [(c, a, v) for (c, a), v in self._attempts().items() if f"{c}:{a}" not in have and (v.get("settled") or v.get("billing_unknown")) is not None]
        if todo:
            v0 = todo[0][2]["reserved"]
            self._verify24("ledger_sync", {k: v0.get(k) for k in ("dialogue", "method", "round", "person")}, todo[0][0], v0.get("role"))
        for c, a, v in todo:
            aid = f"{c}:{a}"
            r = v.get("settled") or v.get("billing_unknown")
            r0 = v["reserved"]
            com = dict({k: r.get(k) for k in ("prompt_tokens", "completion_tokens", "cached_tokens", "reasoning_tokens", "finish_reason", "response_model", "latency_ms", "fake_usage", "service_tier")}, est_input_tokens=r0.get("input_tokens_bound"), worst_case_usd=r0.get("reserved_usd"),
                       request_sha256=r0.get("final_sha"), round=r0.get("round"), person=r0.get("person"), transport=getattr(self.port, "name", None), output_origin="real_llm" if getattr(self.port, "real", False) else "mock", **extra)
            if "settled" in v:
                n += self.gate.row(aid, "ok", r.get("role"), r.get("dialogue"), r.get("method"), cost_usd=r["settled_usd"], sent=True, billing_unknown=False, cost_estimate_standard=r.get("cost_estimate_standard"), **com)
            else:
                n += self.gate.row(aid, "uncertain_hold", r.get("role"), r.get("dialogue"), r.get("method"), cost_reserved_usd=r.get("held_usd") or 0.0, sent="unknown", billing_unknown=True, why=r.get("why"), http_status=r.get("http_status"), **com)
        return n

    def recover24(self):
        """事前照合の後の復元: 未送信の予約の解放、保存応答からの精算、留保、台帳の行、停止の立て直し。送信はしない。"""
        if self._ready != "preflight":
            raise T22.NotConnected22("preflight() の前に復元しない")
        note = {"released_not_sent": 0, "settled_from_saved_response": 0, "held_unknown": 0, "halt_restored": None}
        resps = self.responses()
        have_ref = {r.get("attempt_id") for r in CT.read_jsonl24(self.rp)[0]}
        for aid, raw in resps.items():                               # 本体の保存の後・参照の行の前の中断: 参照の行を足す
            if aid not in have_ref:
                self._append(self.rp, self._reference_row(raw))
                note["reference_rows_added"] = note.get("reference_rows_added", 0) + 1
        for (c, a), v in sorted(self._attempts().items()):
            if any(s in v for s in CLOSED):
                continue
            r0 = v["reserved"]
            tag = {k: r0.get(k) for k in ("dialogue", "method", "round", "person")}
            if "send_begin" not in v:
                self._w(tag, c, a, r0["role"], "released_not_sent", why="reserved_but_send_not_begun", written_on_resume=True)
                note["released_not_sent"] += 1
            elif f"{c}:{a}" in resps:
                self._settle(tag, c, a, r0["role"], resps[f"{c}:{a}"]["response"], r0["input_tokens_bound"], r0["reserved_usd"], on_resume=True, max_out=r0.get("max_out"))
                note["settled_from_saved_response"] += 1
            else:
                self._w(tag, c, a, r0["role"], "billing_unknown", held_usd=r0["reserved_usd"], why="send_begun_without_saved_response", written_on_resume=True)
                note["held_unknown"] += 1
        note["gate_rows_added"] = self._gate_sync(on_resume=True)
        before = self.control.halted() if self.control is not None else None
        if before is None:
            for r in self.ledger.rows:
                h = self._halt_row(r)
                if h:
                    self._halt(h, f"restored_from_journal: {r.get('status')} {str(r.get('why'))[:120]}", {k: r.get(k) for k in ("dialogue", "method", "round", "person")}, r.get("call_id"))
                    break
            if self.billing_unknown_total() >= self.max_billing_unknown:
                self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", {}, None)
            now = self.control.halted() if self.control is not None else None
            note["halt_restored"] = now["reason"] if now else None
        self._ready, self.recover_note = True, note
        return note

    # ------------------------------------------------------------------ 送信
    def _pre_send(self, tag, base, call_id, a, role, fr, wc, person, body):
        if self.gate is not None:
            lim = (self.gate.design["caps"].get("logical_calls") or {}).get(role)
            mine = {c for (c, _), v in self._attempts().items() if v["reserved"].get("role") == role and "released_not_sent" not in v} | {call_id}
            if lim is not None and len(mine) > int(lim):
                self._stop22(tag, call_id, a, role, "cap_reached", f"logical calls of role {role} > {lim}", RN.StopRun("cap_reached"), halt="cap_reached", **base, by="logical_calls")
        if self.gate is not None and fr.get("service_tier") != ((self.gate.design["conditions"].get("model_cfg") or {}).get(role) or {}).get("service_tier"):
            self._stop22(tag, call_id, a, role, "approval_stop", ["request differs from the design: service_tier"], T21.ApprovalStop21("approval_stop:design_mismatch"), halt="approval_stop", **base)
        if not fr.get("image_bound_ok", True):
            self._stop22(tag, call_id, a, role, "budget_cap_reached", f"image is larger than the size the input bound was derived for: {fr.get('image_patches')} patches", RN.StopRun("budget_cap_reached"), halt="budget_cap_reached", **base)
        if fr["input_tokens_bound"] > SD.LONG_CONTEXT24:
            self._stop22(tag, call_id, a, role, "budget_cap_reached", "input bound is over the short-context price range", RN.StopRun("budget_cap_reached"), halt="budget_cap_reached", **base)
        super()._pre_send(tag, base, call_id, a, role, fr, wc, person, body)

    def _transport_error(self, tag, base, call_id, a, role, wc, e):
        err = {k: v for k, v in (getattr(self.port, "last_error", None) or {}).items()} or None
        auth = e.kind in T22.AUTH_KINDS
        if e.kind in T22.NOT_SENT_KINDS:
            self._w(tag, call_id, a, role, "released_not_sent", why=e.kind, halt="transport_auth_config", **base)
            self._halt("transport_auth_config", e.kind, tag, call_id)
            raise RN.StopRun(f"transport_auth_config:{e.kind}")
        self._w(tag, call_id, a, role, "billing_unknown", held_usd=wc, why=f"transport:{e.kind}", http_status=e.status, api_error=err, halt="transport_auth_config" if auth else None, **base)
        if auth:
            self._halt("transport_auth_config", e.kind, tag, call_id)
        elif self.billing_unknown_total() >= self.max_billing_unknown:
            self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", tag, call_id)
        self._gate_sync()
        raise RN.StopRun(f"transport_auth_config:{e.kind}" if auth else "billing_unknown_limit" if self.billing_unknown_total() >= self.max_billing_unknown else "billing_unknown")

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        """responder は使わない（応答は送信口から受け取る）。"""
        if self._ready is not True:
            raise T22.NotConnected22("事前照合と復元の前に送らない")
        h = self.control.halted() if self.control is not None else None
        if h:
            raise RN.StopRun(f"run_halted:{h['reason']}")
        tag = {k: meta.get(k) for k in ("dialogue", "method", "round", "person")}
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        ctx = self.dialogue_ctx(tag["dialogue"]) if self.dialogue_ctx is not None else {"markers": self.markers, "figure_owner": self.figure_owner}
        mk, owner_of = ctx["markers"], ctx["figure_owner"]
        fr = SD.build_request24(role, body, figure_bytes=self.figure_bytes, model_cfg=self.model_cfg, prompts=self.prompts)
        own = next((s for s, p in owner_of.items() if p == self_person), None) if role == "P" else None
        cur = tag["round"] if isinstance(tag["round"], int) else 0
        log = BD.public_log23(self.ledger.rows, tag["dialogue"], tag["method"], self.run_id) + list(self.sources.get((tag["dialogue"], tag["method"])) or [])          # 旧い実行の公開発話は、照合済みの記録だけ
        sc = SD.scan_final24(fr, mk, self.persons, role, self_person, log, cur, own, self.research_figure_shas, self.original_figure_shas, self.eval_markers)
        wc, bound = RN19.worst_case_usd19(fr, {"in": self.budget["price_in"], "out": self.budget["price_out"]}), fr["input_tokens_bound"]
        rec = {"call_id": call_id, "role": role, "final_sha": fr["final_sha"], "log_sha": fr["log_sha"], "system_sha": fr["system_sha"], "text_bytes": fr["text_bytes"], "n_images": fr["n_images"], "images": fr["images"], "input_tokens_bound": bound,
               "input_tokens_bound_v22": fr["input_tokens_bound_v22"], "max_out": fr["max_out"], "worst_case_usd": wc, "scan": sc, "request_bytes": fr.get("request_bytes"), "run_id": self.run_id, **tag, "call_no": meta.get("call_no")}
        self.final[call_id] = rec
        if self.final_log:
            Path(self.final_log).parent.mkdir(parents=True, exist_ok=True)
            with open(self.final_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        if not sc["ok"]:
            self._stop22(tag, call_id, 0, role, "stopped_before_call", "final_body_boundary", RL13.BoundaryStop(f"{role}: 最終送信予定本文の境界の検査に不合格"), halt="boundary_stop", final_sha=fr["final_sha"],
                         boundary={"marker_hits": len(sc["marker_hits"]), "eval_marker_hits": len(sc["eval_marker_hits"]), "method_words": sc["method_words"], "dev_words": sc["dev_words"], "image_problems": sc["images"]["problems"],
                                   "unexplained": sc["provenance"]["unexplained"]})
        if self.body_sink is not None:
            self.body_sink(role, tag, fr["final_sha"], body_for_log24(fr))
        ok_marks = {x["marker"] for x in sc["provenance"]["explained"]}
        marks = {q: [m for m in ms if not (m and hashlib.sha256(m.encode("utf-8")).hexdigest()[:10] in ok_marks and q in self.persons)] for q, ms in mk.items()}
        chk = RN.for_check(body)
        if role == "P":
            ptxt = json.dumps(chk.get("private"), ensure_ascii=False)
            other = [f"{q}:{len(m)}" for q, ms in mk.items() if q != self_person for m in ms if m and m in ptxt]
            b = RL13.check(role, dict(chk, private={"own_private_sha": RL13.sha(chk.get("private"))}), marks, self_person)
            b = dict(b, input_sha=RL13.sha(chk), private_marker_hits=b["private_marker_hits"] + other, ok=b["ok"] and not other)
        else:
            b = RL13.check(role, chk, marks, self_person)
        if not b["ok"]:
            self._stop22(tag, call_id, 0, role, "stopped_before_call", "input_boundary", RL13.BoundaryStop(f"{role}: 境界の検査に不合格"), halt="boundary_stop", input_sha=b["input_sha"],
                         boundary={k: b[k] for k in ("extra_keys", "denied_keys", "private_marker_hits", "method_markers")})
        base = {"input_sha": b["input_sha"], "final_sha": fr["final_sha"], "request_signature": SD21.request_signature21(fr)}
        rk = RL13.reuse_key(dict(meta, condition=f"{meta.get('condition')}|run:{self.run_id}|req:{base['request_signature'][:24]}"), b["input_sha"])
        base["reuse_key"] = rk
        ret = lambda st, resp, n: {"status": st, "response": resp, "attempts": n, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"], "final_sha": fr["final_sha"], "input_tokens_bound": bound}  # noqa: E731
        prev = self.ledger.ok_row(call_id)
        if prev is not None:
            self._verify24("reuse_saved_response", tag, call_id, role)
            if prev.get("reuse_key") == rk:
                self._w(tag, call_id, prev["attempt"], role, "replayed", response=prev.get("response"), **base)
                return ret("replayed", prev.get("response"), 0)
            self._stop22(tag, call_id, 0, role, "reuse_rejected", "saved response was made for another request (same call, different body or conditions)", T21.ApprovalStop21("condition_mismatch:saved_response"), halt="condition_mismatch", **base, saved_reuse_key=prev.get("reuse_key"))
        resps = None                                                   # 会計済みで結果の記録がない試行（応答の保存の後の中断）は、保存した応答から続ける。別の本文への応答は使わない
        for (c, a), v in sorted(self._attempts(call_id).items()):
            if ("settled" in v or "billing_unknown" in v) and not any(s in v for s in OUTCOMES):
                resps = resps if resps is not None else self.responses()
                if f"{c}:{a}" in resps:
                    if v["reserved"].get("reuse_key") != rk:
                        self._stop22(tag, call_id, 0, role, "reuse_rejected", "saved response was made for another request", T21.ApprovalStop21("condition_mismatch:saved_response"), halt="condition_mismatch", **base, saved_reuse_key=v["reserved"].get("reuse_key"))
                    self._verify24("reuse_saved_response", tag, call_id, role)
                    obj = self._outcome(tag, base, call_id, a, role, resps[f"{c}:{a}"]["response"], validate)
                    if obj is not None:
                        return ret("ok", obj, a)
        while True:
            atts = self._attempts(call_id)
            if any("billing_unknown" in v and "ok" not in v for v in atts.values()):
                self._stop22(tag, call_id, 0, role, "blocked_billing_unknown", "an attempt of this call is held as billing_unknown (not resent)", RN.StopRun("billing_unknown_pending"), **base)
            used = sum(1 for v in atts.values() if "released_not_sent" not in v)
            if used >= self.max_attempts:
                self._w(tag, call_id, used, role, "technical_failure", **base)
                return ret("technical_failure", None, used)
            a = len(atts) + 1
            self._pre_send(tag, base, call_id, a, role, fr, wc, self_person, body)
            aid = f"{call_id}:{a}"
            self._w(tag, call_id, a, role, "reserved", reserved_usd=wc, input_tokens_bound=bound, max_out=fr["max_out"], **base)
            self.n_sent += 1
            self._crash("after_reserve", role)
            self._w(tag, call_id, a, role, "send_begin", final_sha=fr["final_sha"])
            self._crash("after_send_begin", role)
            try:
                resp = self.port.send(fr["request"])
            except IO.TransportError as e:
                self._transport_error(tag, base, call_id, a, role, wc, e)
            self._crash("after_http_before_save", role)
            self._save_raw24(aid, role, tag, fr["final_sha"], resp)
            self._crash("after_response_saved", role)
            st = self._settle(tag, call_id, a, role, resp, bound, wc, max_out=fr["max_out"])
            self._crash("after_settle_before_ledger", role)
            self._gate_sync()
            self._crash("after_ledger_before_outcome", role)
            obj = self._outcome(tag, base, call_id, a, role, resp, validate)
            self._crash("after_outcome", role)
            if st["bound_exceeded"]:
                raise RN.StopRun("bound_exceeded")
            if st.get("tier_problem"):                                 # 処理区分の異常: 応答は保存してあるが、対話を続けない
                raise RN.StopRun(f"transport_auth_config:{st['tier_problem']}")
            if st["unknown"] and obj is None:                          # 課金不明の試行の応答が使えない時も、送り直さない
                raise RN.StopRun("billing_unknown_limit" if self.billing_unknown_total() >= self.max_billing_unknown else "billing_unknown")
            if obj is not None:
                return ret("ok", obj, a)


__all__ = ["TRANSPORT25_VERSION", "Transport25", "CRASH_CODES24"]
