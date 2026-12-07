"""人物別の記録（person-pref-v1）と、すべての更新操作の検証。

記録を分ける（混ぜない）:
- candidates     … 理想図から観測した関係（画像由来の候補）。本人が確認するまで希望ではない。測定幅は本人の許容範囲ではない。
- wishes         … 本人の希望（希望帯）。本人の発言・操作（候補の確認を含む）から作る。帯の外を禁止する意味は持たない。
- hard_limits    … 本人が明示した不可条件（「絶対に〜は嫌」）。
- accept_conds   … 本人が明示した許容条件（「〜までなら受け入れられる」）。希望帯とは別。
- importance     … 本人が述べた重要度（述べていなければ記録しない＝unknown）。数値の重みへの写像は生成器の設定。
- op_targets     … 今回の操作目標（「もう少し右」等の相対訂正）。次の共有案1回にだけ使い、持続的な希望にしない。
- unsupported    … 解釈したが未対応の意味（「不規則がよい」等）。距離・対称の否定などへ勝手に変換しない。
- clarifications … 人物・対象・意味が曖昧で状態を更新しなかった発話と、確認の問い。
- reactions      … 共有案への反応（受容・修正要求・保留・無回答）。proposal_id と記録の版を持つ。希望は変えない。

検証（全操作）: 操作者が記録の所有者であること、作成時に ID・所有者・版・履歴などシステムの欄を与えないこと、
変更できる欄だけを変えること、参照する物体が共有の場面にあり、スロットは操作者自身のものであること。
他人の希望と異なる希望は併存させ、他人の希望の反証・撤回として扱わない。
"""
import copy
import hashlib
import json

from . import PREF_VERSION
from .model import image_ref
from .relations2 import QUANTITIES, TYPES, ref_ids

SYSTEM_FIELDS = {"wish_id", "limit_id", "cond_id", "target_id", "candidate_id", "owner", "person_id", "pref_id", "version",
                 "history", "status", "created_at_event"}
CHANGEABLE = {"bands", "scope", "durability"}
RESPONSES = ("accept", "request_change", "hold", "no_response")
IMPORTANCE_LEVELS = ("high", "normal", "low")


class OpRejected(Exception):
    def __init__(self, code, detail):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


# ------------------------------------------------------------- 画像由来の候補（ステップ1の関係JSON → 候補）
def _band_from_coarse(q, qname):
    c = q["coarse"]
    unit = q["unit"]
    if q.get("period"):
        return {"center": c["center"], "halfwidth": c["halfwidth"], "period": q["period"], "unit": "deg",
                "source": "short_text_granularity", "label": c.get("label")}
    lo = c["center"] - c["halfwidth"]
    return {"lo": None if lo <= 0 else round(lo, 4), "hi": round(c["center"] + c["halfwidth"], 4), "unit": unit,
            "source": "short_text_granularity", "label": c.get("label")}


def candidates_from_relset(relset, owner, ideal_image_id, scene, sentences=None):
    """ステップ1の関係（spatial-rel-v1）→ 候補（observed_unconfirmed）。"""
    by_rid = {}
    for s in (sentences or []):
        for rid in s["rids"]:
            by_rid[rid] = s["text"]
    out = []
    for r in relset["relations"]:
        t = r["type"]
        conv = None
        if t in ("distance", "direction", "direction_local", "faces"):
            ref = r["reference"]
            rr = image_ref(owner, ref["id"], scene) if ref["kind"] == "object" else \
                {"kind": "point", "id": ref["id"], "x": ref["x"], "z": ref["z"], "label": ref.get("label")}
            conv = {"type": t, "subject": image_ref(owner, r["subject"], scene), "reference": rr}
        elif t == "orientation":
            conv = {"type": "orientation", "subject": image_ref(owner, r["subject"], scene)}
        elif t == "aligned":
            conv = {"type": "aligned", "members": [image_ref(owner, m, scene) for m in r["members"]], "axis": r["axis"]}
        elif t == "same_orientation":
            conv = {"type": "same_orientation", "members": [image_ref(owner, m, scene) for m in r["members"]]}
        elif t == "mirror_symmetric":
            conv = {"type": "mirror_group", "members": [image_ref(owner, m, scene) for m in r["members"]],
                    "axis": {"kind": r["axis"]["kind"], "value": r["axis"]["value"], "id": r["axis"]["id"]}}
        elif t == "point_symmetric":
            c = r["center"]
            conv = {"type": "point_symmetric", "members": [image_ref(owner, m, scene) for m in r["members"]],
                    "center": {"kind": "point", "id": c["id"], "x": c["x"], "z": c["z"]}}
        if conv is None:
            continue
        qmap = {"mirror_group": {"pos_residual_m": "pos_residual_m", "yaw_residual_deg": "yaw_residual_deg"}}.get(conv["type"])
        bands = {}
        for qn, q in r["quantities"].items():
            bands[(qmap or {}).get(qn, qn)] = _band_from_coarse(q, qn)
        out.append({
            "candidate_id": f"{owner}:c{len(out) + 1:03d}", "owner": owner, "status": "observed_unconfirmed",
            "source": {"kind": "ideal_image_observation", "ideal_image_id": ideal_image_id, "rid": r["rid"],
                       "rel_version": relset["rel_version"], "relation_type_v1": t, "observation_status": r.get("status")},
            "component": {"rel": conv, "bands": bands},
            "short_text": by_rid.get(r["rid"]),
            "observation": {qn: {"value": q["value"], "metric_interval": q["metric"], "note": "measurement/representation tolerance, "
                                 "not the person's acceptance range"} for qn, q in r["quantities"].items()},
        })
    return out


# ------------------------------------------------------------- 記録と操作
class PreferenceStore:
    def __init__(self, scene, persons):
        self.pref_version = PREF_VERSION
        self.scene = scene
        self.persons = list(persons)
        self.version = 0
        self.candidates, self.wishes, self.hard_limits, self.accept_conds = {}, {}, {}, {}
        self.importance, self.op_targets = {}, {}
        self.unsupported, self.clarifications, self.reactions, self.log = [], [], [], []
        self._n = {}

    # ---- 補助
    def _next(self, owner, kind):
        k = (owner, kind)
        self._n[k] = self._n.get(k, 0) + 1
        return f"{owner}:{kind}{self._n[k]:03d}"

    def _check_actor(self, actor):
        if actor not in self.persons:
            raise OpRejected("unknown_person", f"actor {actor!r} is not a participant")

    def _check_owner(self, rec, actor, what):
        if rec is None:
            raise OpRejected("not_found", what)
        if rec["owner"] != actor:
            raise OpRejected("not_owner", f"{actor} cannot modify {what} owned by {rec['owner']}")

    def _check_no_system_fields(self, payload):
        bad = sorted(SYSTEM_FIELDS & set(payload or {}))
        if bad:
            raise OpRejected("system_field", f"system-managed fields cannot be given: {bad}")

    def _check_components(self, comps, owner):
        if not comps:
            raise OpRejected("missing_value", "no relation components")
        for c in comps:
            rel = c.get("rel") or {}
            if rel.get("type") not in TYPES:
                raise OpRejected("unknown_relation_type", str(rel.get("type")))
            for k in ("subject", "reference"):
                if rel.get(k):
                    p = self.scene.validate_ref(rel[k], owner)
                    if p:
                        raise OpRejected("bad_reference", p)
            for m in (rel.get("members") or []) + (rel.get("ends") or []):
                p = self.scene.validate_ref(m, owner)
                if p:
                    raise OpRejected("bad_reference", p)
            qs = QUANTITIES[rel["type"]]
            if rel["type"] == "coord":
                qs = {f"{rel['axis']}_m": "m"}
            for qn, band in (c.get("bands") or {}).items():
                if qn not in qs:
                    raise OpRejected("bad_quantity", f"{rel['type']} has no quantity {qn}")
                if band.get("unit") != qs[qn]:
                    raise OpRejected("bad_unit", f"{qn}: {band.get('unit')} != {qs[qn]}")
                if band.get("period"):
                    if band.get("center") is None or band.get("halfwidth") is None:
                        raise OpRejected("missing_value", f"{qn}: angular band without center/halfwidth")
                elif band.get("lo") is None and band.get("hi") is None:
                    raise OpRejected("missing_value", f"{qn}: band without lo/hi")
                if not band.get("source"):
                    raise OpRejected("missing_provenance", f"{qn}: band source (stated / short_text_granularity / system_criterion ...) is required")
            if not c.get("bands"):
                raise OpRejected("missing_value", "component without bands")

    def _record(self, op, result):
        self.log.append({"seq": len(self.log) + 1, "store_version_after": self.version, "op": copy.deepcopy(op), "result": result})
        return result

    # ---- 入口
    def apply(self, op):
        try:
            res = self._apply(op)
            res = dict(res, status="applied")
        except OpRejected as e:
            res = {"status": "rejected", "code": e.code, "detail": e.detail}
        return self._record(op, res)

    def _apply(self, op):
        kind = op.get("op")
        actor = op.get("actor")
        ctx = {"event_id": op.get("event_id"), "utterance_id": op.get("utterance_id"), "parse_rule": op.get("parse_rule")}
        if kind == "add_candidates":
            if actor != "system":
                raise OpRejected("not_system", "image candidates are added by the image pipeline only")
            owner = op["owner"]
            self._check_actor(owner)
            ids = []
            for c in op["candidates"]:
                if c["owner"] != owner or c["candidate_id"] in self.candidates:
                    raise OpRejected("bad_candidate", c.get("candidate_id"))
                self._check_components([c["component"]], owner)
                self.candidates[c["candidate_id"]] = copy.deepcopy(c)
                ids.append(c["candidate_id"])
            self.version += 1
            return {"created": ids}
        self._check_actor(actor)
        payload = op.get("payload") or {}
        if kind in ("add_wish", "add_hard_limit", "add_accept_cond", "add_op_target"):
            self._check_no_system_fields(payload)
            comps = payload.get("components")
            self._check_components(comps, actor)
            if kind == "add_wish":
                wid = self._next(actor, "w")
                self.wishes[wid] = {
                    "wish_id": wid, "owner": actor, "version": 1, "status": "active", "components": copy.deepcopy(comps),
                    "scope": copy.deepcopy(payload.get("scope") or {"status": "unknown"}),
                    "durability": payload.get("durability", "task"),
                    "origin": dict(ctx, kind=op.get("origin_kind", "utterance"), text=op.get("text")),
                    "fields": {"band": sorted({b["source"] for c in comps for b in c["bands"].values()}),
                               "importance": "unknown", "tolerance": "unknown", "concession": "unknown",
                               "scope": (payload.get("scope") or {}).get("status", "unknown")},
                    "history": [dict(ctx, version=1, action="create", by=actor)]}
                self.version += 1
                return {"created": [wid]}
            if kind == "add_hard_limit":
                lid = self._next(actor, "h")
                self.hard_limits[lid] = {"limit_id": lid, "owner": actor, "version": 1, "status": "active",
                                         "components": copy.deepcopy(comps), "origin": dict(ctx, text=op.get("text")),
                                         "history": [dict(ctx, version=1, action="create", by=actor)]}
                self.version += 1
                return {"created": [lid]}
            if kind == "add_accept_cond":
                aid = self._next(actor, "a")
                self.accept_conds[aid] = {"cond_id": aid, "owner": actor, "version": 1, "status": "active",
                                          "components": copy.deepcopy(comps), "origin": dict(ctx, text=op.get("text")),
                                          "note": "acceptance condition stated by the person; separate from the wish band",
                                          "history": [dict(ctx, version=1, action="create", by=actor)]}
                self.version += 1
                return {"created": [aid]}
            # 今回の操作目標
            base = payload.get("base")
            if not base or not base.get("proposal_id"):
                raise OpRejected("missing_value", "operation target needs the base proposal")
            tid = self._next(actor, "t")
            self.op_targets[tid] = {"target_id": tid, "owner": actor, "status": "pending", "components": copy.deepcopy(comps),
                                    "base": copy.deepcopy(base), "direction": payload.get("direction"),
                                    "magnitude": copy.deepcopy(payload.get("magnitude")),
                                    "durability": "this_request", "origin": dict(ctx, text=op.get("text")),
                                    "note": "relative correction: used for the next proposal only; not stored as a lasting wish or tolerance"}
            self.version += 1
            return {"created": [tid]}
        if kind in ("confirm_candidate", "reject_candidate"):
            c = self.candidates.get(op.get("candidate_id"))
            self._check_owner(c, actor, f"candidate {op.get('candidate_id')}")
            if c["status"] != "observed_unconfirmed":
                raise OpRejected("bad_state", f"candidate {c['candidate_id']} is {c['status']}")
            if kind == "reject_candidate":
                c["status"] = "rejected_by_owner"
                c["decided"] = dict(ctx, by=actor)
                self.version += 1
                return {"updated": [c["candidate_id"]]}
            wid = self._next(actor, "w")
            self.wishes[wid] = {
                "wish_id": wid, "owner": actor, "version": 1, "status": "active", "components": [copy.deepcopy(c["component"])],
                "scope": {"status": "unknown", "note": "a single ideal image does not say where else this applies"},
                "durability": "task",
                "origin": dict(ctx, kind="image_candidate_confirmed", candidate_id=c["candidate_id"], source=copy.deepcopy(c["source"]),
                               short_text=c.get("short_text"), observation=copy.deepcopy(c["observation"])),
                "fields": {"band": ["short_text_granularity"], "importance": "unknown", "tolerance": "unknown",
                           "concession": "unknown", "scope": "unknown"},
                "history": [dict(ctx, version=1, action="create_from_candidate", by=actor)]}
            c["status"] = "confirmed"
            c["decided"] = dict(ctx, by=actor, wish_id=wid)
            self.version += 1
            return {"created": [wid], "updated": [c["candidate_id"]]}
        if kind == "change_wish":
            w = self.wishes.get(op.get("wish_id"))
            self._check_owner(w, actor, f"wish {op.get('wish_id')}")
            if w["status"] != "active":
                raise OpRejected("bad_state", f"wish {w['wish_id']} is {w['status']}")
            ch = payload.get("changes") or {}
            self._check_no_system_fields(ch)
            bad = sorted(set(ch) - CHANGEABLE)
            if bad:
                raise OpRejected("field_not_changeable", f"{bad} (changeable: {sorted(CHANGEABLE)}; a different relation is a new wish)")
            old = {k: copy.deepcopy(w[k] if k != "bands" else [c["bands"] for c in w["components"]]) for k in ch}
            if "bands" in ch:
                new_comps = copy.deepcopy(w["components"])
                for idx, bands in ch["bands"].items():
                    new_comps[int(idx)]["bands"] = dict(new_comps[int(idx)]["bands"], **bands)
                self._check_components(new_comps, actor)
                w["components"] = new_comps
                w["fields"]["band"] = sorted({b["source"] for c in new_comps for b in c["bands"].values()})
            for k in ("scope", "durability"):
                if k in ch:
                    w[k] = copy.deepcopy(ch[k])
            w["version"] += 1
            w["history"].append(dict(ctx, version=w["version"], action="change", by=actor, old=old, new=copy.deepcopy(ch)))
            self.version += 1
            return {"updated": [w["wish_id"]]}
        if kind in ("withdraw_wish", "withdraw_hard_limit", "withdraw_accept_cond"):
            table, key = {"withdraw_wish": (self.wishes, "wish_id"), "withdraw_hard_limit": (self.hard_limits, "limit_id"),
                          "withdraw_accept_cond": (self.accept_conds, "cond_id")}[kind]
            rec = table.get(op.get(key))
            self._check_owner(rec, actor, f"{key} {op.get(key)}")
            if rec["status"] != "active":
                raise OpRejected("bad_state", f"{op.get(key)} is {rec['status']}")
            rec["status"] = "withdrawn"
            rec["version"] += 1
            rec["history"].append(dict(ctx, version=rec["version"], action="withdraw", by=actor))
            self.version += 1
            return {"updated": [op.get(key)]}
        if kind == "set_importance":
            w = self.wishes.get(op.get("wish_id"))
            self._check_owner(w, actor, f"wish {op.get('wish_id')}")
            lvl = payload.get("level")
            if lvl not in IMPORTANCE_LEVELS:
                raise OpRejected("bad_value", f"importance level {lvl}")
            prev = self.importance.get(w["wish_id"])
            self.importance[w["wish_id"]] = {"wish_id": w["wish_id"], "owner": actor, "level": lvl, "origin": dict(ctx, text=op.get("text")),
                                             "previous": prev}
            w["fields"]["importance"] = "stated"
            w["history"].append(dict(ctx, version=w["version"], action="set_importance", by=actor, level=lvl))
            self.version += 1
            return {"updated": [w["wish_id"]]}
        if kind == "record_unsupported":
            self.unsupported.append(dict(ctx, owner=actor, text=op.get("text"), meaning=payload.get("meaning"),
                                         needed=payload.get("needed"), state_changed=False))
            return {"recorded": "unsupported"}
        if kind == "record_clarification":
            self.clarifications.append(dict(ctx, owner=actor, text=op.get("text"), reason=payload.get("reason"),
                                            question=payload.get("question"), state_changed=False))
            return {"recorded": "clarification"}
        if kind == "reaction":
            resp = payload.get("response")
            if resp not in RESPONSES:
                raise OpRejected("bad_value", f"response {resp}")
            if not payload.get("proposal_id"):
                raise OpRejected("missing_value", "reaction needs proposal_id")
            rec = dict(ctx, person_id=actor, proposal_id=payload["proposal_id"], response=resp, text=op.get("text"),
                       store_version=self.version, person_digest=self.person_digest(actor),
                       note="a reaction to a proposal; does not change the person's wishes")
            self.reactions.append(rec)
            return {"recorded": "reaction"}
        raise OpRejected("unknown_op", str(kind))

    # ---- 参照
    def person_digest(self, person):
        """本人の希望・不可条件・許容条件・重要度のハッシュ（受容の前後で変わらないことの確認に使う）。"""
        return _hash({"w": {k: v for k, v in self.wishes.items() if v["owner"] == person},
                      "h": {k: v for k, v in self.hard_limits.items() if v["owner"] == person},
                      "a": {k: v for k, v in self.accept_conds.items() if v["owner"] == person},
                      "i": {k: v for k, v in self.importance.items() if v["owner"] == person}})

    def active(self, person=None):
        def f(tab):
            return [copy.deepcopy(v) for v in tab.values() if v["status"] == "active" and (person is None or v["owner"] == person)]
        return {"wishes": f(self.wishes), "hard_limits": f(self.hard_limits), "accept_conds": f(self.accept_conds),
                "op_targets": [copy.deepcopy(v) for v in self.op_targets.values() if v["status"] == "pending" and (person is None or v["owner"] == person)],
                "importance": {k: v["level"] for k, v in self.importance.items() if person is None or v["owner"] == person}}

    def versions(self):
        return {"store_version": self.version,
                "wishes": {k: v["version"] for k, v in self.wishes.items() if v["status"] == "active"},
                "hard_limits": {k: v["version"] for k, v in self.hard_limits.items() if v["status"] == "active"},
                "accept_conds": {k: v["version"] for k, v in self.accept_conds.items() if v["status"] == "active"},
                "op_targets": sorted(k for k, v in self.op_targets.items() if v["status"] == "pending")}

    def consume_op_targets(self, proposal_id):
        for v in self.op_targets.values():
            if v["status"] == "pending":
                v["status"] = "used"
                v["used_by"] = proposal_id

    def last_of(self, person, table="wishes"):
        tab = {"wishes": self.wishes, "hard_limits": self.hard_limits, "accept_conds": self.accept_conds}[table]
        own = [v for k, v in tab.items() if v["owner"] == person and v["status"] == "active"]
        return own[-1] if own else None

    def dump(self):
        return {"pref_version": self.pref_version, "store_version": self.version, "persons": self.persons,
                "candidates": self.candidates, "wishes": self.wishes, "hard_limits": self.hard_limits,
                "accept_conds": self.accept_conds, "importance": self.importance, "op_targets": self.op_targets,
                "unsupported": self.unsupported, "clarifications": self.clarifications, "reactions": self.reactions}


def item_slots(components):
    """希望の構成要素が参照するスロット {slot_id: type}。"""
    out = {}
    for c in components:
        rel = c["rel"]
        for k in ("subject", "reference"):
            r = rel.get(k)
            if r and r.get("kind") == "slot":
                out[r["id"]] = r["type"]
        for r in (rel.get("members") or []) + (rel.get("ends") or []):
            if r.get("kind") == "slot":
                out[r["id"]] = r["type"]
    return out


def item_objects(components):
    ids = set()
    for c in components:
        ids.update(ref_ids(c["rel"]))
    return ids
