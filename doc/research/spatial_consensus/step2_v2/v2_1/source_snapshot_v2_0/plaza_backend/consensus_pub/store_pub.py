"""人物別の記録 v2（person-pref-v2）。公開由来の操作だけで作り、旧 v1 の検証（所有者・システム欄・参照・単位・出所）を継承する。

v1（plaza_backend/consensus/prefs.py、変更なし）との違い:
- 理想図由来の候補（candidates）を持たない。add_candidates / confirm_candidate / reject_candidate は拒否する（新主実験の支援経路では使わない）。
- 同じ人物が同じ関係（種類・対象・基準・量の組。存在量化のスロット名は正規化）を再び述べたときの区別（IMP-03 の最小修正）:
    restated         … 帯まで同じ: 新しい項目を足さず、元の希望に「再言及」の記録だけを追加する（重み・平均の分母を変えない）。
    explicit_change  … 発話に明示的な変更の印（「やっぱり」等、解釈器が intent=change を付ける）があり、同じ関係の有効な希望が1つ:
                       帯を変更し、旧値・新値・出所を履歴に残す。
    unclear          … 印が無いのに帯が違う: 変更か別の希望か分からないので状態を変えず、確認の問いを記録する（勝手に上書き・追加しない）。
    new              … 同じ関係の有効な希望が無い: 新しい希望。
  一般的な同義判定（言い換え・関係の分解の同値）、群の分解に対する重み、本人内・人物間の重みの意味は RES-05 の設計事項で、ここでは扱わない。
- 不可条件・許容条件も、帯まで同じ再言及は項目を増やさない（同じ規則）。今回の操作目標は、同じ案を基準にした同じ内容を1回だけ数える。
- 起源（origin）は公開の発話 ID・発話文・解釈規則だけ。観測値・画像・私的な理由を持たない。
- snapshot / restore（保存と復元）。
"""
import copy

from ..consensus.prefs import OpRejected, PreferenceStore
from . import PREF_VERSION

TABLES = {"add_wish": ("wishes", "wish_id", "w"), "add_hard_limit": ("hard_limits", "limit_id", "h"),
          "add_accept_cond": ("accept_conds", "cond_id", "a")}


def _norm_ref(ref, slot_map):
    if ref.get("kind") == "slot":
        if ref["id"] not in slot_map:
            slot_map[ref["id"]] = f"slot:{ref['type']}:{len(slot_map) + 1}"
        return slot_map[ref["id"]]
    if ref.get("kind") == "point":
        return f"point:{ref['id']}"
    return f"object:{ref['id']}"


def relation_key(components):
    """希望の関係の鍵（帯を除く）。スロット名は出現順に正規化する。"""
    slot_map = {}
    out = []
    for c in components:
        rel = c["rel"]
        k = [rel["type"]]
        for key in ("subject", "reference"):
            if rel.get(key):
                k.append(f"{key}={_norm_ref(rel[key], slot_map)}")
        for key in ("members", "ends"):
            if rel.get(key):
                k.append(f"{key}=" + ",".join(sorted(_norm_ref(r, slot_map) for r in rel[key])))
        if rel.get("axis") is not None:
            a = rel["axis"]
            k.append("axis=" + (a if isinstance(a, str) else f"{a.get('kind')}:{a.get('value')}"))
        k.append("q=" + ",".join(sorted(c["bands"])))
        out.append("|".join(k))
    return tuple(sorted(out))


def band_key(components):
    out = []
    for c in components:
        for qn, b in sorted(c["bands"].items()):
            out.append((qn, tuple((k, b.get(k)) for k in ("lo", "hi", "center", "halfwidth", "period", "unit"))))
    return tuple(sorted(out, key=repr))


class PublicPreferenceStore(PreferenceStore):
    def __init__(self, scene, persons):
        super().__init__(scene, persons)
        self.pref_version = PREF_VERSION
        self.classifications = []      # 反復・変更・不明確の判定の記録（公開由来）

    # ------------------------------------------------------------ 入口
    def _apply(self, op):
        kind = op.get("op")
        if kind in ("add_candidates", "confirm_candidate", "reject_candidate"):
            raise OpRejected("not_in_public_path", "image-derived candidates are not used on the support side (U10)")
        if kind in TABLES:
            return self._add_v2(op)
        if kind == "add_op_target":
            return self._add_op_target_v2(op)
        return super()._apply(op)

    def _ctx(self, op):
        return {"event_id": op.get("event_id"), "utterance_id": op.get("utterance_id"), "parse_rule": op.get("parse_rule")}

    def _classify(self, op, cls, **kw):
        rec = dict(self._ctx(op), actor=op.get("actor"), op=op.get("op"), classification=cls, **kw)
        self.classifications.append(rec)
        return rec

    def _add_v2(self, op):
        actor = op.get("actor")
        self._check_actor(actor)
        payload = op.get("payload") or {}
        self._check_no_system_fields(payload)
        comps = payload.get("components")
        self._check_components(comps, actor)
        table_name, key_name, _ = TABLES[op["op"]]
        table = getattr(self, table_name)
        rk, bk = relation_key(comps), band_key(comps)
        same = [r for r in table.values() if r["owner"] == actor and r["status"] == "active" and relation_key(r["components"]) == rk]
        intent = payload.get("intent", "unspecified")
        ctx = self._ctx(op)
        exact = [r for r in same if band_key(r["components"]) == bk]
        if exact:
            r = exact[0]
            r.setdefault("restatements", []).append(dict(ctx, text=op.get("text"), intent=intent))
            r["history"].append(dict(ctx, version=r["version"], action="restate", by=actor,
                                     note="same relation and band stated again; no new item, no weight change"))
            self.version += 1
            self._classify(op, "restated", target=r[key_name])
            return {"updated": [r[key_name]], "classification": "restated"}
        if same and intent == "change":
            if len(same) > 1 or op["op"] != "add_wish":
                q = "どの希望を変えますか？" if len(same) > 1 else "この条件を変える操作は未対応です。取り消してから言い直してください。"
                self._clarify(op, "change_target_ambiguous" if len(same) > 1 else "change_of_condition_unsupported", q)
                self._classify(op, "unclear", candidates=[r[key_name] for r in same])
                return {"recorded": "clarification", "classification": "unclear"}
            w = same[0]
            old = [copy.deepcopy(c["bands"]) for c in w["components"]]
            new_comps = copy.deepcopy(w["components"])
            for c_old, c_new in zip(new_comps, comps):
                c_old["bands"] = copy.deepcopy(c_new["bands"])
            self._check_components(new_comps, actor)
            w["components"] = new_comps
            w["fields"]["band"] = sorted({b["source"] for c in new_comps for b in c["bands"].values()})
            w["version"] += 1
            w["history"].append(dict(ctx, version=w["version"], action="explicit_change", by=actor, text=op.get("text"),
                                     old=old, new=[c["bands"] for c in new_comps]))
            self.version += 1
            self._classify(op, "explicit_change", target=w["wish_id"])
            return {"updated": [w["wish_id"]], "classification": "explicit_change"}
        if same:
            self._clarify(op, "own_record_conflict",
                          "前に言った同じ関係の希望・条件と範囲が違います。前のものを変えますか、それとも別のものとして加えますか？")
            self._classify(op, "unclear", candidates=[r[key_name] for r in same])
            return {"recorded": "clarification", "classification": "unclear"}
        res = super()._apply(op)
        rid = res["created"][0]
        rec = table[rid]
        rec["origin"] = dict(ctx, kind="public_utterance", text=op.get("text"), intent=intent)
        if intent == "change":
            rec["origin"]["note"] = "change marker but no active record with the same relation: recorded as new"
        self._classify(op, "new", target=rid)
        return dict(res, classification="new")

    def _add_op_target_v2(self, op):
        actor = op.get("actor")
        self._check_actor(actor)
        payload = op.get("payload") or {}
        comps = payload.get("components") or []
        base = (payload.get("base") or {}).get("proposal_id")
        for t in self.op_targets.values():
            if t["owner"] == actor and t["status"] == "pending" and t["base"].get("proposal_id") == base \
                    and relation_key(t["components"]) == relation_key(comps) and band_key(t["components"]) == band_key(comps):
                t.setdefault("restatements", []).append(dict(self._ctx(op), text=op.get("text")))
                self.version += 1
                self._classify(op, "restated", target=t["target_id"])
                return {"updated": [t["target_id"]], "classification": "restated"}
        res = super()._apply(op)
        self._classify(op, "new", target=res["created"][0])
        return dict(res, classification="new")

    def _clarify(self, op, reason, question):
        self.clarifications.append(dict(self._ctx(op), owner=op.get("actor"), text=op.get("text"), reason=reason, question=question,
                                        state_changed=False))

    # ------------------------------------------------------------ 参照
    def dump(self):
        d = super().dump()
        d.pop("candidates", None)
        d["classifications"] = copy.deepcopy(self.classifications)
        return d

    def snapshot(self):
        return {"pref_version": self.pref_version, "persons": list(self.persons), "version": self.version,
                "wishes": copy.deepcopy(self.wishes), "hard_limits": copy.deepcopy(self.hard_limits),
                "accept_conds": copy.deepcopy(self.accept_conds), "importance": copy.deepcopy(self.importance),
                "op_targets": copy.deepcopy(self.op_targets), "unsupported": copy.deepcopy(self.unsupported),
                "clarifications": copy.deepcopy(self.clarifications), "reactions": copy.deepcopy(self.reactions),
                "log": copy.deepcopy(self.log), "classifications": copy.deepcopy(self.classifications),
                "counters": {f"{o}|{k}": n for (o, k), n in self._n.items()}}

    @classmethod
    def restore(cls, scene, snap):
        s = cls(scene, snap["persons"])
        if snap.get("pref_version") != PREF_VERSION:
            raise ValueError(f"snapshot pref_version {snap.get('pref_version')} != {PREF_VERSION}")
        s.version = snap["version"]
        for k in ("wishes", "hard_limits", "accept_conds", "importance", "op_targets", "unsupported", "clarifications", "reactions",
                  "log", "classifications"):
            setattr(s, k, copy.deepcopy(snap[k]))
        s._n = {tuple(k.split("|", 1)): n for k, n in snap["counters"].items()}
        return s
