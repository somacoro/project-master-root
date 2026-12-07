"""公開／非公開の境界（pub-boundary-v1）。採用済み条件 U10・比較計画 §1 の実装。

原則（比較計画 §1 の「改修／監査条件」を実装上の規則にしたもの）:
1. 支援側（解釈 I・人物別の状態・生成 G・保存）へ入る利用者由来の情報は PublicEvent だけ。PublicEvent はこのモジュールの関数が
   許可項目（話者・発話文・選択した公開 ID・明示の反応と対象の案 ID・診断用の公開操作）から新しく組み立てる。
   生の P 応答・private_note・未知の付加フィールドを一度支援側へ渡してから削る方式にはしない。
2. 話者は実行器が決める（P の出力の actor／speaker を使わない）。P が書いた actor=system・system_ops・未知の op は昇格させない。
   システムの操作（提案・ラウンドの締め・故障の注入）は SystemEvent として実行器だけが作る。
3. 落とした項目・拒否した理由（キー名を含む）は評価側専用の監査記録へ返し、支援側の履歴には残さない
   （拒否の記録から私的情報が支援側へ入らないようにするため）。
4. 支援側の保存形式は許可キーだけ。読込時にも同じ検証を行い、私的情報の欄名を含む記録は読み込まない（多重の防御）。
5. 公開の場面（敷地・在庫・共有 ID・人物一覧・公開初期配置）は事例の公開欄だけから作り、私的理想から補完しない（実行器側の責務。
   build_public_context は公開の場面だけを引数に取る）。
本人が実際に発話した内容は正規の公開情報であり、ここでは捨てない（発話文は加工せず渡す）。
"""
import copy
import hashlib
import json
import math
import re

from ..consensus.parse_ja import STEP_RULE, VIEW_FRAME
from ..consensus.relations2 import QUANTITIES, TYPES
from . import BOUNDARY_VERSION
from .schema import MAX_COMPONENTS, check_band, check_record_ref, check_rel, quantities_for

_SEAL = object()

PERSON_OPS = ("add_wish", "add_hard_limit", "add_accept_cond", "add_op_target", "change_wish", "withdraw_wish",
              "withdraw_hard_limit", "withdraw_accept_cond", "set_importance", "reaction")
REACTIONS = ("accept", "request_change", "hold")         # no_response はシステムだけが記録する
BAND_KEYS = ("lo", "hi", "center", "halfwidth", "period", "unit", "source", "stated_value")
BAND_SOURCES = ("stated", "stated_value_with_system_criterion", "system_criterion", "word_sector", "system_step_rule")
UNITS = ("m", "deg", "frac")
AXIS_KINDS = ("line_x", "line_z")
DIRECTION_WORDS = ("右", "左", "上", "下", "北", "南", "東", "西", "離す", "近づける")
TEXT_MAX = 400
ALL_QUANTITIES = sorted({q for qs in QUANTITIES.values() for q in qs})
ID_RX = re.compile(r"^[A-Za-z0-9_]{1,16}:[what]\d{3}$")

# 私的情報の欄名（支援側の保存・読込で見つかれば拒否する。多重の防御で、これだけに依存しない）
PRIVATE_KEY_DENYLIST = ("private", "private_note", "ideal", "ideal_layout", "ideal_image", "private_conditions", "private_relations",
                        "conditions", "policy", "script", "raw_output", "raw", "evaluation", "fidelity", "ideal_match", "e_only")
SUPPORT_SNAPSHOT_KEYS = ("schema", "boundary_version", "session_version", "pref_version", "gen_version", "scene_public", "persons",
                         "max_rounds", "gen_params", "status", "end", "round_no", "last_layout", "last_layout_pid", "proposals",
                         "rounds", "events", "store", "role_io", "reaction_mark", "seen_events", "fail_next")


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def digest(obj):
    return hashlib.sha256(canon(obj).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ 公開の場面
def build_public_context(scene_public):
    """scene_public: {"spec": 公開仕様, "initial_layout": 公開初期配置, "persons": 人物ID}（事例の公開欄だけから作る）。"""
    spec = scene_public["spec"]
    movables = {o["id"]: o["type"] for o in scene_public["initial_layout"]}
    named = set()
    for inv in spec["movable_inventory"]:
        if inv.get("ids") and inv["count"] == 1:
            named.update(inv["ids"])
    groups = sorted({t for i, t in movables.items() if i not in named})
    return {"persons": list(scene_public["persons"]), "movable_ids": sorted(movables), "movable_types": movables,
            "anchor_ids": sorted(a["id"] for a in spec["fixed_anchors"]),
            "points": {p["id"]: {"x": p["x"], "z": p["z"]} for p in spec["public_points"]},
            "axis_ids": sorted(a["id"] for a in spec.get("public_axes", [])), "slot_types": groups,
            "proposal_ids": [], "current_proposal_id": None}


# ------------------------------------------------------------------ イベント
class _Event:
    __slots__ = ("_d",)
    KIND_SET = ()

    def __init__(self, d, _seal=None):
        if _seal is not _SEAL:
            raise TypeError(f"{type(self).__name__} is built only by plaza_backend.consensus_pub.boundary")
        object.__setattr__(self, "_d", d)

    def __setattr__(self, k, v):
        raise AttributeError("events are immutable")

    @property
    def kind(self):
        return self._d["kind"]

    @property
    def event_id(self):
        return self._d["event_id"]

    def get(self, k, default=None):
        return copy.deepcopy(self._d.get(k, default))

    def to_json(self):
        return copy.deepcopy(self._d)


class PublicEvent(_Event):
    """利用者由来で支援側へ渡せる唯一のイベント（kind=utterance）。"""


class SystemEvent(_Event):
    """実行器だけが作るシステムのイベント（propose / close_round / inject_failure / note）。"""


SYSTEM_KINDS = ("propose", "close_round", "inject_failure", "note")
SYSTEM_NOTES = ("input_phase_end", "round_start", "restored_from_snapshot")


def system_event(kind, event_id, what=None):
    if kind not in SYSTEM_KINDS:
        raise ValueError(f"unknown system event {kind}")
    d = {"kind": kind, "event_id": str(event_id), "boundary_version": BOUNDARY_VERSION}
    if kind == "inject_failure":
        d["what"] = "test"                  # 故障の内容は固定（任意文字列を支援側へ入れない）
    if kind == "note":
        if what not in SYSTEM_NOTES:
            raise ValueError("note must be one of SYSTEM_NOTES")
        d["what"] = what
    return SystemEvent(d, _seal=_SEAL)


def _clean_text(text, issues, where):
    if text is None:
        return None
    if not isinstance(text, str):
        issues.append({"where": where, "issue": "text_not_string"})
        return None
    t = text.strip()
    if not t:
        return None
    if len(t) > TEXT_MAX:
        issues.append({"where": where, "issue": "text_too_long", "max": TEXT_MAX})
        return None
    return t


def make_utterance_event(speaker, event_id, ctx, text=None, selected=None, reaction_choice=None, reaction_to=None,
                         public_ops=None, issues=None):
    """許可項目だけから公開イベントを作る。issues（評価側専用）へ落とした項目を記録する。"""
    issues = [] if issues is None else issues
    if speaker not in ctx["persons"]:
        raise ValueError("speaker must be a public participant id (set by the runner)")
    d = {"kind": "utterance", "event_id": str(event_id), "utterance_id": str(event_id), "speaker": speaker,
         "boundary_version": BOUNDARY_VERSION}
    t = _clean_text(text, issues, "text")
    if t is not None:
        d["text"] = t
    if selected is not None:
        if isinstance(selected, str) and (selected in ctx["movable_ids"] or selected in ctx["anchor_ids"]):
            d["selected"] = selected
        else:
            issues.append({"where": "selected", "issue": "not_a_public_object_id"})
    if reaction_choice is not None:
        if reaction_choice in REACTIONS:
            d["reaction_choice"] = reaction_choice
            pid = reaction_to if reaction_to is not None else ctx.get("current_proposal_id")
            if pid in ctx["proposal_ids"]:
                d["reaction_to"] = pid
            else:
                issues.append({"where": "reaction_to", "issue": "not_an_issued_proposal_id"})
                d.pop("reaction_choice")
        else:
            issues.append({"where": "reaction_choice", "issue": "not_in_enum"})
    if public_ops is not None:
        ops = []
        for k, op in enumerate(public_ops if isinstance(public_ops, list) else []):
            clean, iss = sanitize_public_op(op, speaker, d["utterance_id"], ctx)
            for i in iss:
                issues.append(dict(i, where=f"public_ops[{k}].{i.get('where', '')}"))
            if clean is not None:
                ops.append(clean)
        if not isinstance(public_ops, list):
            issues.append({"where": "public_ops", "issue": "not_a_list"})
        d["public_ops"] = ops
    if "text" not in d and "reaction_choice" not in d and not d.get("public_ops"):
        return None
    return PublicEvent(d, _seal=_SEAL)


def publicize_p_output(raw, person_id, event_ids, ctx, allow_ops=False, act_cap=None):
    """P_i の生出力 → 公開イベント列と、評価側専用の監査。

    P の出力契約（pub-p-out-v1）: {"acts": [{"text", "selected", "reaction", "proposal_id", "ops"(診断のみ)}], "private_note": ...}
    acts の許可項目以外（private_note・未知のキー・actor・system_ops 等）は支援側へ渡さない。
    v1.1: act_cap（設定。既定は上限なし、段階Aの設定は3）を超えた act は公開せず、監査に over_cap として内容の要約
    （文の有無・反応）を残す。落とした受容・発話は成功に数えない（dropped_reactions を集計に使う）。"""
    audit = {"person": person_id, "boundary_version": BOUNDARY_VERSION, "dropped_top_keys": [], "act_issues": [], "n_acts": 0,
             "n_events": 0, "act_cap": act_cap, "over_cap": [], "dropped_reactions": [], "invalid_acts": 0}
    if not isinstance(raw, dict):
        audit["act_issues"].append({"issue": "raw_not_object"})
        return [], audit
    audit["dropped_top_keys"] = sorted(k for k in raw if k != "acts")
    acts = raw.get("acts")
    if not isinstance(acts, list):
        audit["act_issues"].append({"issue": "acts_not_list"})
        return [], audit
    audit["n_acts"] = len(acts)
    events = []
    allowed = {"text", "selected", "reaction", "proposal_id"} | ({"ops"} if allow_ops else set())
    for k, act in enumerate(acts):
        issues = []
        if act_cap is not None and k >= act_cap:
            a = act if isinstance(act, dict) else {}
            audit["over_cap"].append({"act": k, "has_text": bool(a.get("text")), "reaction": a.get("reaction")})
            if a.get("reaction"):
                audit["dropped_reactions"].append({"act": k, "reaction": a.get("reaction")})
            continue
        if not isinstance(act, dict):
            audit["act_issues"].append({"act": k, "issue": "act_not_object"})
            audit["invalid_acts"] += 1
            continue
        for key in sorted(set(act) - allowed):
            issues.append({"where": key, "issue": "dropped_key" if key != "ops" else "ops_not_allowed_in_this_mode"})
        if k >= len(event_ids):
            audit["act_issues"].append({"act": k, "issue": "no_event_id_assigned"})
            continue
        ev = make_utterance_event(person_id, event_ids[k], ctx, text=act.get("text"), selected=act.get("selected"),
                                  reaction_choice=act.get("reaction"), reaction_to=act.get("proposal_id"),
                                  public_ops=act.get("ops") if allow_ops and "ops" in act else None, issues=issues)
        if issues:
            audit["act_issues"].append({"act": k, "issues": issues})
            if act.get("reaction") is not None and (ev is None or "reaction_choice" not in ev.to_json()):
                audit["dropped_reactions"].append({"act": k, "reaction": act.get("reaction"), "why": "invalid_reaction_or_target"})
        if ev is None:
            audit["invalid_acts"] += 1 if issues else 0
        if ev is not None:
            events.append(ev)
    audit["n_events"] = len(events)
    return events, audit


# ------------------------------------------------------------------ 公開操作（診断用の構造化入力・解釈器の出力の両方に同じ検証）
def _clean_ref(ref, speaker, utterance_id, ctx, issues, slot_map):
    if not isinstance(ref, dict):
        issues.append({"where": "ref", "issue": "ref_not_object"})
        return None
    k = ref.get("kind")
    extra = sorted(set(ref) - {"kind", "id", "type", "x", "z", "label"})
    if extra:
        issues.append({"where": "ref", "issue": "dropped_key", "keys": extra})
    if k == "object":
        i = ref.get("id")
        if i in ctx["movable_ids"] or i in ctx["anchor_ids"]:
            return {"kind": "object", "id": i}
        issues.append({"where": "ref.id", "issue": "not_a_public_object_id"})
        return None
    if k == "point":
        i = ref.get("id")
        if i in ctx["points"]:
            p = ctx["points"][i]
            return {"kind": "point", "id": i, "x": p["x"], "z": p["z"]}      # 座標は公開仕様から取り直す
        issues.append({"where": "ref.id", "issue": "not_a_public_point"})
        return None
    if k == "slot":
        t = ref.get("type")
        sid = ref.get("id")
        if t not in ctx["slot_types"]:
            issues.append({"where": "ref.type", "issue": "no_interchangeable_group"})
            return None
        if not (isinstance(sid, str) and sid.startswith(f"{speaker}:")):
            issues.append({"where": "ref.id", "issue": "slot_not_owned_by_speaker"})
            return None
        if sid not in slot_map:      # スロット名は発話 ID から作り直す（P が選んだ文字列を残さない）
            slot_map[sid] = f"{speaker}:{utterance_id}:s{len(slot_map) + 1}"
        return {"kind": "slot", "id": slot_map[sid], "type": t}
    issues.append({"where": "ref.kind", "issue": "bad_kind"})
    return None


def _clean_band(qn, band, issues):
    if not isinstance(band, dict):
        issues.append({"where": f"bands.{qn}", "issue": "band_not_object"})
        return None
    extra = sorted(set(band) - set(BAND_KEYS) - {"label"})
    if extra:
        issues.append({"where": f"bands.{qn}", "issue": "dropped_key", "keys": extra})
    out = {}
    for key in ("lo", "hi", "center", "halfwidth", "period", "stated_value"):
        v = band.get(key)
        if v is None:
            if key in ("lo", "hi") and key in band:
                out[key] = None
            continue
        if not _finite(v):
            issues.append({"where": f"bands.{qn}.{key}", "issue": "not_finite_number"})
            return None
        out[key] = float(v)
    if band.get("unit") not in UNITS:
        issues.append({"where": f"bands.{qn}.unit", "issue": "bad_unit"})
        return None
    out["unit"] = band["unit"]
    if band.get("source") not in BAND_SOURCES:
        issues.append({"where": f"bands.{qn}.source", "issue": "source_not_allowed"})
        return None
    out["source"] = band["source"]
    if "period" not in out:
        out.setdefault("lo", None)
        out.setdefault("hi", None)
    return out


def _clean_components(comps, speaker, utterance_id, ctx, issues, slot_map):
    if not isinstance(comps, list) or not comps:
        issues.append({"where": "components", "issue": "missing"})
        return None
    if len(comps) > MAX_COMPONENTS:       # v1.1: 成分数の上限（schema）
        issues.append({"where": "components", "issue": "too_many_components", "max": MAX_COMPONENTS})
        return None
    out = []
    for c in comps:
        if not isinstance(c, dict) or not isinstance(c.get("rel"), dict) or not isinstance(c.get("bands"), dict):
            issues.append({"where": "component", "issue": "bad_shape"})
            return None
        extra = sorted(set(c) - {"rel", "bands"})
        if extra:
            issues.append({"where": "component", "issue": "dropped_key", "keys": extra})
        rel = c["rel"]
        t = rel.get("type")
        if t not in TYPES:
            issues.append({"where": "rel.type", "issue": "unknown_relation_type"})
            return None
        extra = sorted(set(rel) - {"type", "subject", "reference", "members", "ends", "axis"})
        if extra:
            issues.append({"where": "rel", "issue": "dropped_key", "keys": extra})
        r = {"type": t}
        for key in ("subject", "reference"):
            if rel.get(key) is not None:
                cr = _clean_ref(rel[key], speaker, utterance_id, ctx, issues, slot_map)
                if cr is None:
                    return None
                r[key] = cr
        for key in ("members", "ends"):
            if rel.get(key) is not None:
                if not isinstance(rel[key], list):
                    issues.append({"where": f"rel.{key}", "issue": "not_list"})
                    return None
                lst = [_clean_ref(x, speaker, utterance_id, ctx, issues, slot_map) for x in rel[key]]
                if any(x is None for x in lst):
                    return None
                r[key] = lst
        if "axis" in rel:
            a = rel["axis"]
            if a is None or (isinstance(a, str) and a in AXIS_KINDS + ("x", "z")):
                r["axis"] = a
            elif isinstance(a, dict) and a.get("kind") in AXIS_KINDS:
                v = a.get("value")
                if v is not None and not _finite(v):
                    issues.append({"where": "rel.axis.value", "issue": "not_finite_number"})
                    return None
                aid = a.get("id")
                if aid is not None and aid not in ctx["axis_ids"]:
                    issues.append({"where": "rel.axis.id", "issue": "not_a_public_axis"})
                    return None
                r["axis"] = {"kind": a["kind"], "value": None if v is None else float(v), "id": aid}
            else:
                issues.append({"where": "rel.axis", "issue": "bad_axis"})
                return None
        probs = check_rel(r, ctx)          # v1.1: 種類ごとの必須参照・参照の種類・対象数・軸（schema.REL_SPEC）
        if probs:
            issues.extend(probs)
            return None
        qs = quantities_for(r)
        bands = {}
        if not c["bands"]:
            issues.append({"where": "bands", "issue": "component_without_bands"})
            return None
        for qn, b in c["bands"].items():
            if qn not in qs:
                issues.append({"where": f"bands.{qn}", "issue": "unknown_quantity"})
                return None
            cb = _clean_band(qn, b, issues)
            if cb is None:
                return None
            probs = check_band(qn, qs[qn], cb)     # v1.1: 単位・lo≤hi・角度の形・非負・値の範囲
            if probs:
                issues.extend(probs)
                return None
            bands[qn] = cb
        out.append({"rel": r, "bands": bands})
    return out


def sanitize_public_op(op, speaker, utterance_id, ctx):
    """人物の操作を許可項目だけから組み立て直す。戻り値: (操作 or None, 問題の list（評価側専用）)。
    actor は話者に固定し、P／解釈器が別の actor（system を含む）を書いた操作は拒否する。"""
    issues = []
    if not isinstance(op, dict):
        return None, [{"where": "op", "issue": "op_not_object"}]
    kind = op.get("op")
    if kind not in PERSON_OPS:
        return None, [{"where": "op", "issue": "op_kind_not_allowed_for_persons"}]
    if op.get("actor") not in (None, speaker):
        return None, [{"where": "actor", "issue": "actor_is_not_the_speaker"}]
    extra = sorted(set(op) - {"op", "actor", "payload", "wish_id", "limit_id", "cond_id", "utterance_id", "event_id", "text",
                              "parse_rule"})
    if extra:
        issues.append({"where": "op", "issue": "dropped_key", "keys": extra})
    clean = {"op": kind, "actor": speaker}
    for key in ("wish_id", "limit_id", "cond_id"):
        if op.get(key) is not None:
            if isinstance(op[key], str) and ID_RX.match(op[key]):
                clean[key] = op[key]
            else:
                return None, issues + [{"where": key, "issue": "bad_record_id"}]
    probs = check_record_ref(kind, clean, speaker)     # v1.1: 変更・撤回・重要度の対象 ID の必須・種類・所有者
    if probs:
        return None, issues + probs
    pl = op.get("payload")
    pl = {} if pl is None else pl
    if not isinstance(pl, dict):
        return None, issues + [{"where": "payload", "issue": "not_object"}]
    allowed = {"components", "scope", "durability", "intent", "base", "direction", "magnitude", "changes", "level", "response",
               "proposal_id"}
    extra = sorted(set(pl) - allowed)
    if extra:
        issues.append({"where": "payload", "issue": "dropped_key", "keys": extra})
    cp = {}
    slot_map = {}
    if kind in ("add_wish", "add_hard_limit", "add_accept_cond", "add_op_target"):
        comps = _clean_components(pl.get("components"), speaker, utterance_id, ctx, issues, slot_map)
        if comps is None:
            return None, issues
        cp["components"] = comps
        sc = pl.get("scope")
        if isinstance(sc, dict) and sc.get("status") in ("stated", "unknown"):
            objs = [i for i in (sc.get("objects") or []) if i in ctx["movable_ids"] or i in slot_map]
            cp["scope"] = {"status": sc["status"], "objects": [slot_map.get(i, i) for i in objs]}
        if pl.get("durability") in ("task", "this_request"):
            cp["durability"] = pl["durability"]
        if pl.get("intent") in ("unspecified", "change"):
            cp["intent"] = pl["intent"]
        if kind == "add_op_target":
            b = pl.get("base") or {}
            if b.get("proposal_id") not in ctx["proposal_ids"]:
                return None, issues + [{"where": "base.proposal_id", "issue": "not_an_issued_proposal_id"}]
            vals = {k: float(v) for k, v in (b.get("values") or {}).items() if isinstance(k, str) and _finite(v)}
            cp["base"] = {"proposal_id": b["proposal_id"], "values": vals}
            d = pl.get("direction") or {}
            if isinstance(d, dict):
                dd = {}
                if d.get("word") in DIRECTION_WORDS:
                    dd["word"] = d["word"]
                if d.get("axis") in ("x", "z"):
                    dd["axis"] = d["axis"]
                if d.get("sign") in (1, -1):
                    dd["sign"] = d["sign"]
                if d.get("quantity") in ("distance_m",):
                    dd["quantity"] = d["quantity"]
                if d.get("frame") == VIEW_FRAME:
                    dd["frame"] = VIEW_FRAME
                cp["direction"] = dd
            m = pl.get("magnitude") or {}
            cp["magnitude"] = {"status": "stated" if isinstance(m, dict) and m.get("status") == "stated" else "unspecified"}
            if isinstance(m, dict) and m.get("system_rule") == STEP_RULE:     # システムの既定（本人の述べた量ではない）だけ残す
                cp["magnitude"]["system_rule"] = copy.deepcopy(STEP_RULE)
    elif kind == "change_wish":
        ch = pl.get("changes")
        if not isinstance(ch, dict):
            return None, issues + [{"where": "changes", "issue": "missing"}]
        cch = {}
        if "bands" in ch:
            if not isinstance(ch["bands"], dict):
                return None, issues + [{"where": "changes.bands", "issue": "not_object"}]
            cb = {}
            for idx, bands in ch["bands"].items():
                if not str(idx).isdigit() or not isinstance(bands, dict):
                    return None, issues + [{"where": "changes.bands", "issue": "bad_index"}]
                cbb = {}
                for qn, b in bands.items():
                    if qn not in ALL_QUANTITIES:
                        return None, issues + [{"where": "changes.bands", "issue": "unknown_quantity"}]
                    x = _clean_band(qn, b, issues)
                    if x is None:
                        return None, issues
                    cbb[qn] = x
                cb[str(idx)] = cbb
            cch["bands"] = cb
        extra = sorted(set(ch) - {"bands"})
        if extra:
            issues.append({"where": "changes", "issue": "dropped_key", "keys": extra})
        if not cch.get("bands"):          # v1.1: 帯の変更が無い change_wish は空の操作（範囲・持続の変更は公開経路で未対応）
            return None, issues + [{"where": "changes.bands", "issue": "no_supported_change"}]
        cp["changes"] = cch
    elif kind == "set_importance":
        if pl.get("level") not in ("high", "normal", "low"):
            return None, issues + [{"where": "level", "issue": "not_in_enum"}]
        cp["level"] = pl["level"]
    elif kind == "reaction":
        if pl.get("response") not in REACTIONS:
            return None, issues + [{"where": "response", "issue": "not_in_enum"}]
        if pl.get("proposal_id") not in ctx["proposal_ids"]:
            return None, issues + [{"where": "proposal_id", "issue": "not_an_issued_proposal_id"}]
        cp["response"] = pl["response"]
        cp["proposal_id"] = pl["proposal_id"]
    clean["payload"] = cp
    return clean, issues


# ------------------------------------------------------------------ 支援側の保存・読込
def _walk_keys(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield f"{path}.{k}", k
            yield from _walk_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_keys(v, f"{path}[{i}]")


def check_support_snapshot(snap):
    """支援側の保存記録の検証（読込時）。戻り値: 問題の list（空なら読込可）。"""
    probs = []
    if not isinstance(snap, dict) or snap.get("schema") != "pub-support-snapshot-v1":
        return ["schema"]
    extra = sorted(set(snap) - set(SUPPORT_SNAPSHOT_KEYS))
    if extra:
        probs.append(f"unknown top-level keys: {extra}")
    for path, k in _walk_keys(snap):
        if k in PRIVATE_KEY_DENYLIST:
            probs.append(f"private key name at {path}")
    for e in snap.get("events", []):
        ev = e.get("event") or {}
        if ev.get("kind") == "utterance":
            extra = sorted(set(ev) - {"kind", "event_id", "utterance_id", "speaker", "text", "selected", "reaction_choice",
                                      "reaction_to", "public_ops", "boundary_version"})
            if extra:
                probs.append(f"event {ev.get('event_id')}: non-public keys {extra}")
    return probs


def event_from_snapshot(d, ctx):
    """保存した公開イベントを、同じ許可項目の検証を通して作り直す（ログ再読込）。"""
    if d.get("kind") in SYSTEM_KINDS:
        return system_event(d["kind"], d["event_id"], d.get("what") if d["kind"] == "note" else None)
    issues = []
    ev = make_utterance_event(d.get("speaker"), d.get("event_id"), ctx, text=d.get("text"), selected=d.get("selected"),
                              reaction_choice=d.get("reaction_choice"), reaction_to=d.get("reaction_to"),
                              public_ops=d.get("public_ops"), issues=issues)
    if issues:
        raise ValueError(f"saved event {d.get('event_id')} does not pass the public filter: {issues}")
    return ev


def scan_for(obj, needles):
    """canon 化した JSON（またはテキスト）に含まれる各文字列の出現数。"""
    s = obj if isinstance(obj, str) else canon(obj)
    return {n: s.count(n) for n in needles}
