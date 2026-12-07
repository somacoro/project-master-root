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
v2.1（2026-12-07、IMP-03/04 の小修正）:
- 言い直しの判定と明示的変更の対応を、成分ごとの（関係, 帯）の組で行う（item_key・_map_components）。v2 は関係の集合と帯の集合を
  別々に並べ、明示的変更を配列の順で対応させたため、複数成分で帯の取り違え・誤った言い直し判定が起こり得た。
- change_wish の範囲外の成分番号・種類に無い量を拒否する。想定外の例外も rejected（internal_error）で返す。
"""
import copy

from ..consensus.prefs import OpRejected, PreferenceStore
from . import PREF_VERSION

TABLES = {"add_wish": ("wishes", "wish_id", "w"), "add_hard_limit": ("hard_limits", "limit_id", "h"),
          "add_accept_cond": ("accept_conds", "cond_id", "a")}


def _norm_ref(ref, slot_map):
    if ref.get("kind") == "slot":
        if slot_map is None:                       # スロット名を伏せた鍵（並べ替えの基準に使う）
            return f"slot:{ref['type']}"
        if ref["id"] not in slot_map:
            slot_map[ref["id"]] = f"slot:{ref['type']}:{len(slot_map) + 1}"
        return slot_map[ref["id"]]
    if ref.get("kind") == "point":
        return f"point:{ref['id']}"
    return f"object:{ref['id']}"


def _rel_key(c, slot_map):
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
    return "|".join(k)


def _band_tuple(c):
    return tuple((qn, tuple((k, b.get(k)) for k in ("lo", "hi", "center", "halfwidth", "period", "unit")))
                 for qn, b in sorted(c["bands"].items()))


def keyed_components(components):
    """成分ごとの (関係の鍵, 帯) の組（person-pref-v2.1）。関係と帯を成分の中で結び付けたまま扱う。

    スロット名は、スロット名を伏せた鍵と帯で成分を並べた順に正規化する（成分の並べ替えで鍵が変わらないように）。
    同じ伏せた鍵と帯の成分が複数ある場合の並びは入力順に依存する（交換可能な同一成分なので意味は同じ）。"""
    order = sorted(range(len(components)), key=lambda i: (_rel_key(components[i], None), repr(_band_tuple(components[i]))))
    slot_map = {}
    out = [None] * len(components)
    for i in order:
        out[i] = (_rel_key(components[i], slot_map), _band_tuple(components[i]))
    return out


def relation_key(components):
    """希望の関係の鍵（帯を除く、成分の多重集合）。"""
    return tuple(sorted(k for k, _ in keyed_components(components)))


def item_key(components):
    """関係と帯を結び付けた鍵（成分ごとの組の多重集合）。言い直しの判定に使う。v2 の band_key（帯だけを別に並べる）は
    複数成分で帯の取り違えを言い直しと誤判定したため置き換えた。"""
    return tuple(sorted(keyed_components(components), key=repr))


def band_key(components):
    """互換用（v2 の名前）。v2.1 では item_key と同じ（関係と帯を結び付けた鍵）。"""
    return item_key(components)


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
        if kind == "change_wish":
            return self._change_wish_v21(op)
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
        rk, ik = relation_key(comps), item_key(comps)
        same = [r for r in table.values() if r["owner"] == actor and r["status"] == "active" and relation_key(r["components"]) == rk]
        intent = payload.get("intent", "unspecified")
        ctx = self._ctx(op)
        exact = [r for r in same if item_key(r["components"]) == ik]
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
            mapping = self._map_components(w["components"], comps)
            if mapping is None:          # 同じ関係の成分が複数あり、どれをどれに対応させるか決まらない
                self._clarify(op, "change_component_ambiguous", "同じ関係が複数あります。どれをどう変えるか教えてください。")
                self._classify(op, "unclear", candidates=[w["wish_id"]])
                return {"recorded": "clarification", "classification": "unclear"}
            old = [copy.deepcopy(c["bands"]) for c in w["components"]]
            new_comps = copy.deepcopy(w["components"])
            for i_old, j_new in mapping.items():          # 関係の鍵で対応（配列の順では対応させない）
                new_comps[i_old]["bands"] = copy.deepcopy(comps[j_new]["bands"])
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

    @staticmethod
    def _map_components(old_comps, new_comps):
        """旧成分 → 新成分の対応（関係の鍵で）。関係の鍵が成分の中で重複すれば None（あいまい）。"""
        ko = [k for k, _ in keyed_components(old_comps)]
        kn = [k for k, _ in keyed_components(new_comps)]
        if len(set(ko)) != len(ko) or len(set(kn)) != len(kn) or sorted(ko) != sorted(kn):
            return None
        return {i: kn.index(k) for i, k in enumerate(ko)}

    def _change_wish_v21(self, op):
        """change_wish（v2.1）: 範囲外の成分番号・その成分の種類に無い量を OpRejected にする（v1 は IndexError が外へ抜けた）。"""
        from .schema import quantities_for
        w = self.wishes.get(op.get("wish_id"))
        self._check_owner(w, op.get("actor"), f"wish {op.get('wish_id')}")
        bands = ((op.get("payload") or {}).get("changes") or {}).get("bands")
        if isinstance(bands, dict):
            for idx, bb in bands.items():
                if not str(idx).isdigit() or not 0 <= int(idx) < len(w["components"]):
                    raise OpRejected("bad_component_index", f"{idx} (wish has {len(w['components'])} components)")
                qs = quantities_for(w["components"][int(idx)]["rel"])
                for qn in (bb or {}):
                    if qn not in qs:
                        raise OpRejected("bad_quantity", f"component {idx} ({w['components'][int(idx)]['rel']['type']}) has no {qn}")
        return super()._apply(op)

    def apply(self, op):
        """v2.1: 想定外の例外も外へ抜けさせず rejected（internal_error）として返す（呼び出し側が作業用の状態ごと破棄する）。"""
        try:
            return super().apply(op)
        except Exception as e:      # noqa: BLE001  OpRejected 以外（実装の誤り）。状態は呼び出し側の作業用コピーごと捨てる
            return self._record(op, {"status": "rejected", "code": "internal_error", "detail": f"{type(e).__name__}: {e}"[:300]})

    def _add_op_target_v2(self, op):
        actor = op.get("actor")
        self._check_actor(actor)
        payload = op.get("payload") or {}
        comps = payload.get("components") or []
        base = (payload.get("base") or {}).get("proposal_id")
        for t in self.op_targets.values():
            if t["owner"] == actor and t["status"] == "pending" and t["base"].get("proposal_id") == base \
                    and item_key(t["components"]) == item_key(comps):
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
