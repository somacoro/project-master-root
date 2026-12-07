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

from ..consensus.model import SharedScene
from ..consensus.parse_ja import parse as parse_v1
from . import PARSE_WRAP_VERSION, PROMPT_DRAFT_VERSION, ROLES_VERSION
from .boundary import PRIVATE_KEY_DENYLIST, _walk_keys, sanitize_public_op
from .generator_pub import numeric_generate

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


def _validate_interpreter_ops(ops, event, ctx):
    """解釈器の出力した操作を公開操作の検証に通す（規則でも LLM でも同じ）。"""
    out, issues = [], []
    for k, op in enumerate(ops):
        kind = op.get("op") if isinstance(op, dict) else None
        if kind in INTERPRETER_ONLY_OPS:
            pl = op.get("payload") or {}
            clean = {"op": kind, "actor": event["speaker"], "payload": {}}
            keys = ("reason", "question") if kind == "record_clarification" else ("meaning", "needed")
            for key in keys:
                v = pl.get(key)
                if v is None or (isinstance(v, str) and len(v) <= 600):
                    clean["payload"][key] = v
            if op.get("actor") not in (None, event["speaker"]):
                issues.append({"op": k, "issue": "actor_is_not_the_speaker"})
                continue
        else:
            clean, iss = sanitize_public_op(op, event["speaker"], event["utterance_id"], ctx)
            issues += [dict(i, op=k) for i in iss]
            if clean is None:
                continue
        rule = op.get("parse_rule") if isinstance(op, dict) else None
        if isinstance(rule, str) and RULE_RX.match(rule):
            clean["parse_rule"] = rule
        out.append(clean)
    return out, issues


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
    version = "compromise-v2"
    input_kind = "G"

    def __init__(self, params=None):
        self.params = params or {}

    def generate(self, g_input):
        check_role_input("G", g_input)
        return numeric_generate(g_input)


# ------------------------------------------------------------------ LLM 接続口（送信なし。今回は未承認）
class NoNetworkTransport:
    name = "no-network"

    def send(self, payload):
        raise RuntimeError("LLM API calls are not approved in this phase; no transport is configured")


class RecordingFakeTransport:
    """テスト・無料確認用: 送られた payload を記録し、決めた応答を返す（通信しない）。"""
    name = "fake"

    def __init__(self, responder):
        self.responder = responder
        self.sent = []

    def send(self, payload):
        self.sent.append(json.loads(json.dumps(payload, ensure_ascii=False)))
        return self.responder(payload)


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
    return out


class LLMRoleAdapter:
    """1つの役割の LLM 呼び出し。入力は check_role_input を通した辞書だけ。応答の JSON 検証・1回の再試行・技術失敗を共通化する。"""

    def __init__(self, role, transport, prompt, model_cfg, validator, retries_invalid=1, payload_log=None):
        self.role, self.transport, self.prompt, self.model_cfg = role, transport, prompt, dict(model_cfg)
        self.validator, self.retries_invalid = validator, retries_invalid
        self.payload_log = payload_log if payload_log is not None else []

    def call(self, role_input):
        check_role_input(self.role, role_input)
        payload = {"contract": ROLES_VERSION, "prompt_version": PROMPT_DRAFT_VERSION, "model": self.model_cfg,
                   "system": self.prompt, "input": compact_role_input(role_input)}
        errors = []
        for attempt in range(1 + self.retries_invalid):
            self.payload_log.append({"role": self.role, "attempt": attempt + 1, "payload": copy.deepcopy(payload)})
            text = self.transport.send(payload)
            try:
                obj = json.loads(text)
            except (TypeError, ValueError) as e:
                errors.append(f"json: {e}")
                continue
            ok, why = self.validator(obj, role_input)
            if ok:
                return {"ok": True, "output": obj, "attempts": attempt + 1}
            errors.append(f"schema: {why}")
        return {"ok": False, "output": None, "attempts": 1 + self.retries_invalid, "errors": errors}


def validate_i_llm_output(obj, i_input):
    if not isinstance(obj, dict) or not isinstance(obj.get("ops", []), list):
        return False, "ops must be a list"
    if set(obj) - {"ops", "clarification", "unsupported"}:
        return False, f"unknown keys {sorted(set(obj) - {'ops', 'clarification', 'unsupported'})}"
    return True, None


class LLMInterpreter:
    name = "llm"

    def __init__(self, adapter):
        self.adapter = adapter
        self.version = f"llm-interp:{PROMPT_DRAFT_VERSION}"

    def interpret(self, i_input):
        r = self.adapter.call(i_input)
        if not r["ok"]:
            return {"status": "technical_failure", "ops": [], "notes": r["errors"], "rules": [], "interpreter": self.version,
                    "attempts": r["attempts"]}
        o = r["output"]
        ops = list(o.get("ops") or [])
        status = "ok" if ops else "no_match"
        if o.get("clarification"):
            ops = [{"op": "record_clarification", "payload": {"reason": "llm_clarification", "question": str(o["clarification"])[:600]}}]
            status = "clarification"
        elif o.get("unsupported"):
            ops = [{"op": "record_unsupported", "payload": {"meaning": str(o["unsupported"])[:600], "needed": None}}]
            status = "unsupported"
        for op in ops:
            op.setdefault("parse_rule", "llm")
        return {"status": status, "ops": ops, "notes": [], "rules": ["llm"], "interpreter": self.version, "attempts": r["attempts"]}


def validate_g_llm_output(obj, g_input):
    if not isinstance(obj, dict) or obj.get("status") not in ("proposed", "no_agreement"):
        return False, "status must be proposed|no_agreement"
    if obj["status"] == "proposed" and not isinstance(obj.get("layout"), list):
        return False, "layout must be a list"
    return True, None


class LLMGenerator:
    """主比較の候補「全履歴 LLM」等の生成器の接続口。出力は validate_g_output（公開 ID・幾何）を session で通す。"""
    name = "llm_generator"

    def __init__(self, adapter, input_kind="G_full_history"):
        if adapter.role != input_kind:
            raise ValueError("adapter role and input kind must match")
        self.adapter, self.input_kind = adapter, input_kind

    def generate(self, g_input):
        r = self.adapter.call(g_input)
        if not r["ok"]:
            raise RuntimeError(f"generator output invalid after retry: {r['errors']}")
        o = r["output"]
        if o["status"] == "no_agreement":
            return {"status": "declined_by_generator", "layout": None, "reason_claimed": str(o.get("reason", ""))[:600],
                    "search_state": {"searched": None, "note": "a claim by the generator, not a verified contradiction"}}
        return {"status": "proposed", "layout": o["layout"], "search_state": {"searched": None, "generator": "llm"}}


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
