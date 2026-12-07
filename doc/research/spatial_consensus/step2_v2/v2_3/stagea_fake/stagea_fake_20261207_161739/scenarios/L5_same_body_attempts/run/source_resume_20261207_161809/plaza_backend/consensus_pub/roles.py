"""役割 P・I・G の入出力契約（roles-contract-v1）と実装。E（評価）は evaluate_pub.py。

  P_i 利用者役: 入力 = 本人の私的情報（理想配置・理想図・私的関係・私的条件・反応の規則）＋公開の状況。他者の私的情報は入れない。
               出力 = pub-p-out-v1 {"acts":[{text, selected, reaction, proposal_id, ops(診断のみ)}], "private_note"}。
               公開化は boundary.publicize_p_output が行う（private_note 等は支援側へ行かない）。
  I 解釈:      入力 = 公開発話（話者・文・選択 ID）、公開の場面、最新の公開の案、話者本人の公開由来の記録。
               出力 = {"status", "ops", "clarification", "unsupported", "notes", "rules"}。ops は boundary.sanitize_public_op と
               同じ検証を通し、actor は話者に固定する。
  G 生成:      入力 = 公開の場面・基準配置・公開由来の状態（全員の有効な記録）・設定。出力 = {"status", "layout", "search_state", ...}。
               どの生成器の出力も generator_pub.validate_g_output（公開 ID・既存の幾何検証）を通す。
  G_full_history（主比較の候補「全履歴 LLM」の入力形式）: 公開の場面・全公開イベント・過去の公開の案。理想図・私的情報は入れない。

モックと将来の実 API は同じ入力生成（check_role_input）・同じ出力検証を通る。LLMRoleAdapter は送信口（transport）を差し替える構成で、
既定の NoNetworkTransport は送信しない（今回 API は未承認）。送信した payload は役割ごとの記録へ保存する（I・G は支援側、P は利用者役側）。
"""
import copy
import json
import re
import time
import uuid

from ..consensus.model import SharedScene
from ..consensus.parse_ja import parse as parse_v1
from . import PARSE_WRAP_VERSION, PROMPT_DRAFT_VERSION, ROLES_VERSION
from .boundary import PRIVATE_KEY_DENYLIST, TEXT_MAX, _finite, _walk_keys, build_public_context, sanitize_public_op
from .generator_pub import numeric_generate
from .llm_io import classify_failure, FAILURE_CLASS_VERSION  # noqa: E402  v2.2
from .llm_io import (BudgetStop, FakeChatTransport, NoNetworkTransport, TransportError, build_chat_request, elapsed_ms,  # noqa: F401
                     estimate_input_tokens, now_iso, sha256_text)
from .schema import check_against_records

ROLE_INPUT_KEYS = {
    "I": ("role", "contract", "event", "scene_public", "current_proposal", "speaker_records", "issued_proposal_ids"),
    "G": ("role", "contract", "proposal_id", "round", "based_on", "scene_public", "base_layout", "state_view", "params"),
    "G_full_history": ("role", "contract", "proposal_id", "round", "scene_public", "public_history", "proposals"),
    "P": ("role", "contract", "person_id", "private", "public"),
}
INTERPRETER_ONLY_OPS = ("record_clarification", "record_unsupported")
CHANGE_MARKER = re.compile(r"^(?:やっぱり|やはり)[、,\s]*")
RULE_RX = re.compile(r"^[\w.+:\-]{1,64}$")


def check_role_input(role, inp):
    """役割の入力の欄を検証する。I・G は私的情報の欄名を含めば拒否（多重の防御）。"""
    probs = []
    extra = sorted(set(inp) - set(ROLE_INPUT_KEYS[role]))
    if extra:
        probs.append(f"unknown keys for role {role}: {extra}")
    if role != "P":
        for path, k in _walk_keys(inp):
            if k in PRIVATE_KEY_DENYLIST:
                probs.append(f"private key name {path}")
    if probs:
        raise ValueError("; ".join(probs))


# ------------------------------------------------------------------ I: 規則（ja-rules-v1）
class _RecordsView:
    """parse_ja が使う store.last_of を、I 入力の「話者本人の記録」だけで提供する。"""

    def __init__(self, records):
        self.r = records

    def last_of(self, person, table="wishes"):
        own = [x for x in self.r.get(table, []) if x["owner"] == person]
        return own[-1] if own else None


NONFATAL_ISSUES = ("dropped_key",)


def _validate_interpreter_ops(ops, event, ctx, records=None, with_fatal=False):
    """解釈器の出力した操作を公開操作の検証に通す（規則でも LLM でも同じ）。

    v1.1: 非辞書・空・未知の種類・必須項目の欠落など、どれか1つでも形式不正（fatal）なら呼び出し側は何も適用しない。
    未知の欄だけ（dropped_key）は形式不正にしない（確定した情報を捨てない）。records（話者本人の有効な記録）があれば、
    変更・撤回・重要度の対象の存在と変更の成分番号・量も検証する。戻り値: (操作, 問題) または with_fatal で (操作, 問題, fatal)。"""
    out, issues, fatal = [], [], False
    if not isinstance(ops, list):
        issues.append({"issue": "ops_not_list"})
        return (out, issues, True) if with_fatal else (out, issues)
    for k, op in enumerate(ops):
        if not isinstance(op, dict):
            issues.append({"op": k, "issue": "op_not_object"})
            fatal = True
            continue
        kind = op.get("op")
        if kind in INTERPRETER_ONLY_OPS:
            pl = op.get("payload")
            pl = {} if pl is None else pl
            if not isinstance(pl, dict):
                issues.append({"op": k, "issue": "payload_not_object"})
                fatal = True
                continue
            if op.get("actor") not in (None, event["speaker"]):
                issues.append({"op": k, "issue": "actor_is_not_the_speaker"})
                fatal = True
                continue
            clean = {"op": kind, "actor": event["speaker"], "payload": {}}
            keys = ("reason", "question") if kind == "record_clarification" else ("meaning", "needed")
            bad = False
            for key in keys:
                v = pl.get(key)
                if v is None or (isinstance(v, str) and len(v) <= 600):
                    clean["payload"][key] = v
                else:
                    bad = True
            extra = sorted(set(pl) - set(keys))
            if extra:
                issues.append({"op": k, "issue": "dropped_key", "keys": extra})
            if bad:
                issues.append({"op": k, "issue": "bad_value"})
                fatal = True
                continue
        else:
            clean, iss = sanitize_public_op(op, event["speaker"], event["utterance_id"], ctx)
            issues += [dict(i, op=k) for i in iss]
            if clean is None:
                fatal = True
                continue
            if records is not None:
                rp = check_against_records(clean, records)
                if rp:
                    issues += [dict(i, op=k) for i in rp]
                    fatal = True
                    continue
        rule = op.get("parse_rule")
        if isinstance(rule, str) and RULE_RX.match(rule):
            clean["parse_rule"] = rule
        out.append(clean)
    return (out, issues, fatal) if with_fatal else (out, issues)


def ctx_from_i_input(i_input):
    """I 入力だけから公開の検証用の文脈を作る（LLM 出力の検証で使う。境界の外の情報を参照しない）。"""
    ctx = build_public_context(i_input["scene_public"])
    ctx["proposal_ids"] = list(i_input.get("issued_proposal_ids") or [])
    ctx["current_proposal_id"] = (i_input.get("current_proposal") or {}).get("proposal_id")
    return ctx


class RuleInterpreter:
    """ja-rules-v1（旧版の規則、変更なし）＋明示的変更の印（「やっぱり」「やはり」で始まる発話の希望追加を intent=change にする）。"""
    name = "rules"
    version = PARSE_WRAP_VERSION

    def interpret(self, i_input):
        check_role_input("I", i_input)
        ev = i_input["event"]
        scene = SharedScene(i_input["scene_public"]["spec"], i_input["scene_public"]["initial_layout"])
        text = ev.get("text")
        if not text:
            return {"status": "no_text", "ops": [], "notes": [], "rules": [], "interpreter": self.version}
        m = CHANGE_MARKER.match(text)
        body = text[m.end():] if m else text
        cur = i_input.get("current_proposal") or {}
        ctx = {"utterance_id": ev["utterance_id"], "event_id": ev["event_id"], "selected": ev.get("selected"),
               "proposal_id": cur.get("proposal_id") if cur.get("status") != "technical_failure" else None,
               "proposal_layout": cur.get("layout")}
        pr = parse_v1(body, ev["speaker"], scene, _RecordsView(i_input["speaker_records"]), ctx)
        ops = pr["ops"]
        if m:
            for op in ops:
                if op["op"] in ("add_wish", "add_hard_limit", "add_accept_cond"):
                    op["payload"]["intent"] = "change"
        return {"status": pr["status"], "ops": ops, "notes": pr.get("notes", []) + (["change marker (やっぱり/やはり)"] if m else []),
                "rules": pr.get("rules", []), "clarification": pr.get("clarification"), "interpreter": self.version,
                "normalized": pr.get("normalized")}


class StructuredDiagnosticInterpreter:
    """診断用: 公開イベントに付いた構造化の公開操作（境界で検証済み）をそのまま使う。発話の解釈損失を除いた診断であり主方式ではない。"""
    name = "structured_diagnostic"
    version = "structured-pass-v1"

    def interpret(self, i_input):
        check_role_input("I", i_input)
        ops = copy.deepcopy(i_input["event"].get("public_ops") or [])
        for op in ops:
            op["parse_rule"] = "structured:gold"
        return {"status": "ok" if ops else "no_ops", "ops": ops, "notes": [], "rules": ["structured"], "interpreter": self.version}


# ------------------------------------------------------------------ G: 数値生成器
class NumericGenerator:
    name = "numeric_compromise"
    version = "compromise-v2.1"
    input_kind = "G"

    def __init__(self, params=None):
        self.params = params or {}

    def generate(self, g_input):
        check_role_input("G", g_input)
        return numeric_generate(g_input)


# ------------------------------------------------------------------ LLM 接続口（v1.1。送信口は llm_io。今回は実 API 未承認）
class RecordingFakeTransport:
    """テスト・無料確認用（v2.0 との互換）: 送られた本文（実際の送信形）を記録し、responder(本文) の文字列を返す。usage は無い。"""
    name = "fake"
    real = False

    def __init__(self, responder):
        self.responder = responder
        self.sent = []

    def send(self, request):
        self.sent.append(json.loads(json.dumps(request, ensure_ascii=False)))
        return self.responder(request)


def compact_role_input(role_input):
    """LLM へ送る形への決定的な変換（役割入力だけから作る）。公開仕様のうち描画用の凡例・画素の規約を除き、敷地・固定物・在庫・寸法・
    座標系の短い定義だけを残す。新しい情報を足さない（境界の外の情報を参照しない）。"""
    out = copy.deepcopy(role_input)
    sp = (out.get("scene_public") or {}).get("spec")
    if isinstance(sp, dict):
        out["scene_public"]["spec"] = {
            "plaza": {"width_m": sp["plaza"]["width_m"], "depth_m": sp["plaza"]["depth_m"]},
            "fixed_anchors": sp["fixed_anchors"], "movable_inventory": sp["movable_inventory"],
            "types": {t: {"dims_m": v["dims_m"]} for t, v in sp["types"].items()},
            "coordinates": "x=east(right), z=north(up), origin=south-west corner, metres; yaw/bearing: 0=north, 90=east, clockwise",
            "public_points": sp.get("public_points", [])}
    pub = out.get("public")
    if isinstance(pub, dict) and isinstance((pub.get("scene_public") or {}).get("spec"), dict):
        pub["scene_public"] = compact_role_input({"scene_public": pub["scene_public"]})["scene_public"]
    return out


DEFAULT_MODEL_CFG = {"model": "(unset)", "max_completion_tokens": 1000, "reasoning_effort": None}


class LLMRoleAdapter:
    """1つの役割の LLM 呼び出し（v1.1）。入力は check_role_input を通した辞書だけ。

    1呼び出しの試行は最大 max_attempts（既定 2）で、通信の失敗（TransportError）・不正 JSON・出力スキーマの違反が同じ予算を使う。
    意味の結果（未対応・確認・部分理解）は正しい出力であり再試行しない。BudgetStop（上限）は送信せずに外へ伝える。
    試行ごとに CallLog（P は利用者役・評価者側、I・G は支援側）へ、送った本文・応答・検証・誤り・usage・費用の推定・課金不明を書く。"""

    def __init__(self, role, transport, prompt, model_cfg, validator, retries_invalid=None, payload_log=None, max_attempts=2,
                 call_log=None, budget=None, prompt_version=PROMPT_DRAFT_VERSION, meta=None, input_tokens_fn=None):
        self.role, self.transport, self.prompt = role, transport, prompt
        self.model_cfg = dict(DEFAULT_MODEL_CFG, **(model_cfg or {}))
        self.validator = validator
        self.max_attempts = 1 + retries_invalid if retries_invalid is not None else max_attempts
        self.payload_log = payload_log if payload_log is not None else []
        self.call_log, self.budget, self.prompt_version = call_log, budget, prompt_version
        self.meta = dict(meta or {})
        self.calls = 0
        self.input_tokens_fn = input_tokens_fn      # v2.2: 予約に使う入力トークン（既定は推定。段階Aは上界 input_token_upper_bound）

    def call(self, role_input, meta=None):
        check_role_input(self.role, role_input)
        request = build_chat_request(self.model_cfg, self.prompt, compact_role_input(role_input))
        est_in = estimate_input_tokens(request)
        res_in = self.input_tokens_fn(request) if self.input_tokens_fn else est_in
        self.calls += 1
        base = dict(self.meta, **(meta or {}), role=self.role, call_no=self.calls, prompt_version=self.prompt_version,
                    prompt_sha256=sha256_text(self.prompt), model=self.model_cfg["model"], transport=getattr(self.transport, "name", "?"),
                    est_input_tokens=est_in, reserved_input_tokens=res_in, max_completion_tokens=self.model_cfg["max_completion_tokens"],
                    request_sha256=sha256_text(json.dumps(request, sort_keys=True, ensure_ascii=False)))
        errors, last_kind, att_fail = [], None, []
        for attempt in range(1, self.max_attempts + 1):
            rec = dict(base, attempt=attempt, started_at=now_iso(), request=request)
            self.payload_log.append({"role": self.role, "attempt": attempt, "payload": copy.deepcopy(request)})
            rid = None
            if self.budget is not None:
                try:
                    rid, worst = self.budget.reserve(self.model_cfg["model"], res_in, self.model_cfg["max_completion_tokens"], meta=base)
                except BudgetStop as e:
                    self._log(dict(rec, status="not_sent", stop_reason=e.reason, stop_detail=e.detail))
                    raise
                rec["reserved_usd"] = round(worst, 8)
            # v2.3: 試行ID。予約のIDと同じ値を送信記録と（台帳つきの送信口なら）共有台帳の行にも書き、試行単位で照合する。
            # 同じ本文の別の正規の試行（再試行・再実行）は別のIDになる。
            rec["attempt_id"] = rid or uuid.uuid4().hex[:12]
            if hasattr(self.transport, "set_attempt"):
                self.transport.set_attempt({"attempt_id": rec["attempt_id"], "reserved_usd": rec.get("reserved_usd"),
                                            "reserved_input_tokens": res_in, "reserved_output_tokens": self.model_cfg["max_completion_tokens"],
                                            "attempt": attempt, "meta": {k: base.get(k) for k in ("run_id", "stage", "item_id", "case_id",
                                                                                                    "condition", "variant", "turn", "person",
                                                                                                    "role", "call_no", "request_sha256")}})
            t0 = time.perf_counter()
            try:
                resp = self.transport.send(request)
            except TransportError as e:
                settle = self.budget.settle(rid, None, billing_unknown=e.billing_unknown, sent=e.kind != "not_configured") if rid else {}
                kind = "transport"
                errors.append(f"transport:{e.kind}: {e}")
                self._log(dict(rec, status="transport_error", error={"kind": e.kind, "message": str(e)[:300], "status": e.status},
                               billing_unknown=e.billing_unknown, latency_ms=elapsed_ms(t0), budget=settle,
                               retry_reason=f"transport:{e.kind}" if attempt < self.max_attempts else None,
                               abort_reason="attempts_exhausted" if attempt == self.max_attempts else None))
                last_kind = kind
                att_fail.append({"attempt": attempt, "kind": "transport", "transport_kind": e.kind, "billing_unknown": e.billing_unknown,
                                 "status": e.status})
                continue
            except Exception as e:      # v2.2: 送信口の想定外の例外。送信の有無が分からないので予約額を留保し、記録してから外へ伝える
                settle = self.budget.settle(rid, None, billing_unknown=True) if rid else {}
                self._log(dict(rec, status="exception", error={"kind": "exception", "type": type(e).__name__, "message": str(e)[:300]},
                               billing_unknown=True, latency_ms=elapsed_ms(t0), budget=settle, abort_reason="exception"))
                raise
            if isinstance(resp, str):          # 互換: 文字列だけを返す送信口（usage 無し）
                resp = {"text": resp, "usage": None, "request_id": None}
            usage = resp.get("usage")
            billing_unknown = not (usage and usage.get("prompt_tokens"))
            settle = self.budget.settle(rid, usage, billing_unknown=billing_unknown) if rid else {}
            u = usage or {}
            rec.update(status="received", response_text=resp.get("text"), request_id=resp.get("request_id"),
                       response_model=resp.get("model"), finish_reason=resp.get("finish_reason"), latency_ms=elapsed_ms(t0),
                       usage={"input": u.get("prompt_tokens"), "output": u.get("completion_tokens"),
                              "reasoning": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                              "cached": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "fake": u.get("fake")} if usage else None,
                       billing_unknown=billing_unknown, budget=settle)
            try:
                obj = json.loads(resp.get("text") or "")
            except (TypeError, ValueError) as e:
                errors.append(f"json: {e}")
                last_kind = "format_invalid"
                att_fail.append({"attempt": attempt, "kind": "format_invalid", "detail": "json"})
                self._log(dict(rec, validation={"ok": False, "stage": "json", "error": str(e)[:200]},
                               retry_reason="json" if attempt < self.max_attempts else None,
                               abort_reason="attempts_exhausted" if attempt == self.max_attempts else None))
                continue
            ok, why = self.validator(obj, role_input)
            if ok:
                self._log(dict(rec, validation={"ok": True, "notes": why}))
                return {"ok": True, "output": obj, "attempts": attempt, "errors": errors, "notes": why}
            errors.append(f"schema: {why}")
            last_kind = "format_invalid"
            att_fail.append({"attempt": attempt, "kind": "format_invalid", "detail": "schema"})
            self._log(dict(rec, validation={"ok": False, "stage": "schema", "error": why},
                           retry_reason="schema" if attempt < self.max_attempts else None,
                           abort_reason="attempts_exhausted" if attempt == self.max_attempts else None))
        failure = {"role": self.role, "final_class": classify_failure(att_fail), "rule": FAILURE_CLASS_VERSION, "attempts": att_fail,
                   "call_no": self.calls}
        return {"ok": False, "output": None, "attempts": self.max_attempts, "errors": errors, "failure_kind": last_kind, "failure": failure}

    def _log(self, rec):
        if self.call_log is not None:
            self.call_log.write(rec)


I_STATUSES = ("ok", "partial", "clarification", "unsupported", "no_op")
I_OUT_KEYS = ("status", "ops", "clarification", "unsupported")


def validate_i_llm_output(obj, i_input):
    """I の LLM 出力（i-llm-out-v1）: {"status", "ops", "clarification", "unsupported"}。
    status と他の欄の整合、各操作の公開操作スキーマ（境界と同じ検証＋話者本人の記録との照合）を確かめる。違反は再試行の対象。
    未知の最上位の欄は形式不正にしない（落として記録する）。"""
    if not isinstance(obj, dict):
        return False, "output must be a JSON object"
    st = obj.get("status")
    if st not in I_STATUSES:
        return False, f"status must be one of {list(I_STATUSES)}"
    ops = obj.get("ops", [])
    if not isinstance(ops, list):
        return False, "ops must be a list"
    q, u = obj.get("clarification"), obj.get("unsupported")
    for name, v in (("clarification", q), ("unsupported", u)):
        if v is not None and not (isinstance(v, str) and 0 < len(v) <= 600):
            return False, f"{name} must be null or a non-empty string (<=600 chars)"
    rules = {"ok": ops and q is None and u is None, "partial": ops and u is not None and q is None,
             "clarification": not ops and q is not None, "unsupported": not ops and u is not None and q is None,
             "no_op": not ops and q is None and u is None}
    if not rules[st]:
        return False, f"fields inconsistent with status={st} (see the output contract)"
    if any(isinstance(op, dict) and op.get("op") in INTERPRETER_ONLY_OPS for op in ops):
        return False, "record_clarification/record_unsupported are not ops; use status and the clarification/unsupported fields"
    ev = i_input["event"]
    _, issues, fatal = _validate_interpreter_ops(ops, ev, ctx_from_i_input(i_input), records=i_input["speaker_records"], with_fatal=True)
    if fatal:
        return False, "invalid ops: " + json.dumps([i for i in issues if i.get("issue") not in NONFATAL_ISSUES], ensure_ascii=False)[:500]
    notes = []
    extra = sorted(set(obj) - set(I_OUT_KEYS))
    if extra:
        notes.append({"dropped_top_keys": extra})
    if issues:
        notes.append({"nonfatal_issues": issues})
    return True, notes or None


class LLMInterpreter:
    name = "llm"

    def __init__(self, adapter):
        self.adapter = adapter
        self.version = f"llm-interp:{adapter.prompt_version}"

    def interpret(self, i_input):
        r = self.adapter.call(i_input, meta={"event_id": i_input["event"]["event_id"]})
        if not r["ok"]:
            return {"status": "technical_failure", "failure_kind": r.get("failure_kind"), "failure": r.get("failure"), "ops": [],
                    "notes": r["errors"], "rules": [], "interpreter": self.version, "attempts": r["attempts"]}
        o = r["output"]
        st = o["status"]
        ops = copy.deepcopy(o.get("ops") or [])
        if st == "clarification":
            ops = [{"op": "record_clarification", "payload": {"reason": "llm_clarification", "question": o["clarification"]}}]
        elif st == "unsupported":
            ops = [{"op": "record_unsupported", "payload": {"meaning": o["unsupported"], "needed": None}}]
        elif st == "partial":
            ops = ops + [{"op": "record_unsupported", "payload": {"meaning": o["unsupported"], "needed": "partial understanding: not applied"}}]
        for op in ops:
            op.setdefault("parse_rule", "llm")
        return {"status": st, "ops": ops, "unsupported": o.get("unsupported"), "clarification": o.get("clarification"),
                "notes": r.get("notes") or [], "rules": ["llm"], "interpreter": self.version, "attempts": r["attempts"]}


def validate_g_llm_output(obj, g_input):
    """FH・RL の出力（g-llm-out-v1）: {"status": "proposed"|"no_agreement", "layout": [{id,x,z,yaw_deg}], "reason": 文|null}。
    公開 ID の過不足・幾何は session の validate_g_output が検証する（ここでは形だけ）。"""
    if not isinstance(obj, dict) or obj.get("status") not in ("proposed", "no_agreement"):
        return False, "status must be proposed|no_agreement"
    if obj["status"] == "proposed":
        lay = obj.get("layout")
        if not isinstance(lay, list) or not lay:
            return False, "layout must be a non-empty list"
        for o in lay:
            if not isinstance(o, dict) or not isinstance(o.get("id"), str) or not all(_finite(o.get(k)) for k in ("x", "z", "yaw_deg")):
                return False, "each layout item needs id (string) and finite x, z, yaw_deg"
    if obj.get("reason") is not None and not isinstance(obj["reason"], str):
        return False, "reason must be a string or null"
    return True, None


class RoleCallFailed(RuntimeError):
    """LLM 役割の呼び出しが試行を使い切って失敗した（v2.2）。failure に失敗の分類（failure-class-v1）と試行ごとの種類を持つ。
    RuntimeError の下位なので、従来どおり session は技術失敗として扱い、分類を終了の記録まで保つ。"""

    def __init__(self, message, failure=None):
        super().__init__(message)
        self.failure = failure


class LLMGenerator:
    """主比較の候補「全履歴 LLM」等の生成器の接続口。出力は validate_g_output（公開 ID・幾何）を session で通す。"""
    name = "llm_generator"

    def __init__(self, adapter, input_kind="G_full_history"):
        if adapter.role != input_kind:
            raise ValueError("adapter role and input kind must match")
        self.adapter, self.input_kind = adapter, input_kind

    def generate(self, g_input):
        r = self.adapter.call(g_input, meta={"proposal_id": g_input["proposal_id"]})
        if not r["ok"]:
            raise RoleCallFailed(f"generator output invalid after {r['attempts']} attempts ({r.get('failure_kind')}): {r['errors']}",
                                 r.get("failure"))
        o = r["output"]
        if o["status"] == "no_agreement":
            return {"status": "declined_by_generator", "layout": None, "reason_claimed": str(o.get("reason") or "")[:600],
                    "search_state": {"searched": None, "note": "a claim by the generator, not a verified contradiction"}}
        out = {"status": "proposed", "layout": o["layout"], "search_state": {"searched": None, "generator": "llm"}}
        if o.get("reason"):
            out["reason_with_layout"] = str(o["reason"])[:600]     # 支援側の記録だけ（通知の規則で配置のある案には自由文を出さない）
        return out


P_OUT_KEYS = ("acts", "private_note")


def validate_p_llm_output(obj, p_input):
    """P の出力（pub-p-out-v1）の形: {"acts": [...], "private_note": 文}。個々の act の不正・上限超過は境界で記録して落とす
    （再試行しない）。最上位が壊れているときだけ再試行の対象。"""
    if not isinstance(obj, dict):
        return False, "output must be a JSON object"
    if not isinstance(obj.get("acts"), list):
        return False, "acts must be a list (use [] to say nothing)"
    return True, None


class LLMPersona:
    """LLM の利用者役 P_i。入力は check_role_input("P") を通した本人の私的ビュー＋公開の状況。出力は境界（publicize_p_output）が
    公開イベントへ作り直す。技術失敗（再試行の使い切り）は last_status=technical_failure として、意図的な無発話（acts=[]）と分ける。"""

    def __init__(self, person_id, adapter):
        if adapter.role != "P":
            raise ValueError("P adapter required")
        self.pid, self.adapter = person_id, adapter
        self.last_status, self.last_call = None, None

    def respond(self, p_input):
        try:
            r = self.adapter.call(p_input, meta={"person": self.pid})
        except BudgetStop:
            raise
        except Exception as e:      # noqa: BLE001  v2.2: 想定外の例外も P の技術失敗として扱い、対話を続ける（分類は exception）
            r = {"ok": False, "attempts": None, "errors": [f"{type(e).__name__}: {e}"[:300]], "failure_kind": "exception",
                 "failure": {"role": "P", "final_class": "exception", "rule": FAILURE_CLASS_VERSION, "attempts": [],
                             "exception_type": type(e).__name__}}
        self.last_call = {k: r.get(k) for k in ("ok", "attempts", "errors", "failure_kind", "failure")}
        if not r["ok"]:
            self.last_status = "technical_failure"
            return {"acts": []}
        self.last_status = "no_utterance" if not r["output"]["acts"] else "acts"
        return r["output"]


# ------------------------------------------------------------------ P: 台本の利用者役（モック）と再生
def _policy_pick(policy, rnd, cur, private_ok):
    specific = [r for r in policy if r.get("round") == rnd]
    if specific:
        return specific
    for r in policy:
        if "round" in r:
            continue
        if r.get("if_no_layout"):
            if not cur.get("layout"):
                return [r]
            continue
        if r.get("if_private"):
            if cur.get("layout") and private_ok:
                return [r]
            continue
        if r.get("else") and cur.get("layout"):
            return [r]
    return []


class ScriptedPersona:
    """台本の利用者役（P_i のモック）。本人の私的情報と公開の状況だけを見て、台本の発話・反応を返す。自然な利用者の模擬ではない。

    private: {"ideal": 理想配置, "conditions": {"desc", "fn"}, "script": 入力段階の発話, "policy": ラウンドの規則, ...}
    出力には評価者専用の private_note（私的条件の判定を含む）を付ける。境界で支援側へ渡らないことを確認するため。"""

    def __init__(self, person_id, private, select_fn=None, with_ops=False, resp_words=None):
        self.pid, self.private, self.select_fn, self.with_ops = person_id, private, select_fn, with_ops
        self.resp_words = resp_words or {}

    def respond(self, p_input):
        pub = p_input["public"]
        cur = pub.get("current_proposal") or {}
        acts = []
        if pub["phase"] == "input":
            todo = self.private.get("script", [])
            private_ok = None
        else:
            private_ok = bool(cur.get("layout")) and bool(self.private["conditions"]["fn"](cur["layout"], pub["anchors"]))
            todo = _policy_pick(self.private.get("policy", []), pub["round"], cur, private_ok)
        for r in todo:
            say = r.get("say", r.get("text"))
            if say is None:
                continue
            sel = None
            if r.get("select") and cur.get("layout") and self.select_fn:
                sel = self.select_fn(r["select"], cur["layout"], pub["anchors"])
            act = {"text": say, "selected": sel}
            if r.get("reaction"):
                act["reaction"] = r["reaction"]
            if self.with_ops:
                ctx = {"selected": sel, "layout": cur.get("layout"), "pid": cur.get("proposal_id")}
                if r.get("gold"):
                    ops = r["gold"](ctx)
                elif say in self.resp_words and ctx["pid"]:
                    ops = [{"op": "reaction", "actor": self.pid, "payload": {"proposal_id": ctx["pid"], "response": self.resp_words[say]}}]
                else:
                    ops = []
                for op in ops:
                    if (op.get("payload") or {}).get("proposal_id") == "{current}":
                        op["payload"]["proposal_id"] = ctx["pid"]
                act["ops"] = ops
            acts.append(act)
        return {"acts": acts, "private_note": f"[private] condition={self.private['conditions']['desc']} ok={private_ok}"}


class ReplayPersona:
    """公開履歴を固定した再生用の利用者役。公開の act は記録どおりに返し、私的情報（private_note など）だけ差し替えられる。"""

    def __init__(self, person_id, acts_by_turn, private, extra_raw=None):
        self.pid, self.acts_by_turn, self.private, self.extra_raw = person_id, acts_by_turn, private, extra_raw or {}
        self.k = 0

    def respond(self, p_input):
        acts = copy.deepcopy(self.acts_by_turn[self.k]) if self.k < len(self.acts_by_turn) else []
        self.k += 1
        out = {"acts": acts, "private_note": f"[private] replay; condition={self.private['conditions']['desc']}"}
        out.update(copy.deepcopy(self.extra_raw))
        return out
