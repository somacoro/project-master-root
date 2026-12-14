"""数量・対象・範囲の検証と、復元の読み分け（pw-extract-validate-v1、開発版）。v3 の規則（extract3）は変えずに呼び、その結果を検証して直す。

v3 で確認した問題（v4 の開始時に実行して確かめた）:
  「テーブルを3台追加してほしい」「池のそばにベンチを3台追加してほしい」「木の近くにベンチを2台追加してほしい」が、
  どれも「敷地全体でベンチを n 台追加」の使える操作目標になっていた（対象の物体・場所・関係を黙って落としていた）。
数量つきの依頼の検証（区別して記録する。未確定の操作は実行しない＝usable=False。確認できた部分は confirmed_parts に残す）:
  対象の物体 … 数の直前の名詞がベンチ・座席の語でない、または未対応の語彙（テーブル・ステージ等）がある → 種類 unsupported（ベンチの追加に変換しない）
               物体を述べていない（「あと3台」）→ 公開のカタログで追加できる種類が1つだけなら、その種類と仮定して仮定を記録する。複数なら未確定
  場所       … 定義済みの範囲・領域ラベルにない場所の言葉（「池のそば」）→ 範囲が未確定（敷地全体にしない）
  関係       … 「木の近くに」「トイレの近くに」など、数量と組になった近接関係 → 台数の範囲つきの数え方がないので未確定（落とさない）
  数量の種類 … add_count（追加の台数）／total_count（合計の台数）／add_seats・total_seats（座席数）／per_scope_count・per_scope_seats（範囲ごと）／
               capacity_unresolved（n 人分。追加か合計か決まらない）／object_unsupported／scope_unresolved／relation_unresolved
復元の依頼の読み分け（restore_aspect）:
  level          … 「元の広さ・数に戻して」。項目の値を基準案の水準まで戻す（v3 の判定。場所・形は問わない）
  shape_location … 「元の形・位置に戻して」。基準案から変わった領域を、基準案での形の候補に戻す
  unspecified    … 「元に戻して」だけ。両方の読みを記録する（どちらで数えるかは採点側の設定 restore_reading。既定は v3 と同じ level）
  何を復元できるか: 対象の項目が領域の形で編集するもの（芝生）で、基準案と現在案の公開の配置を比べて形の候補が変わった領域が特定できる時、
                    その領域を基準案の形の候補に戻すことを目標にできる（shape_usable）。範囲を述べていればその領域だけ。
  保留するもの    : 基準案がない／基準案と現在案で形の変わった領域がない／対象が物体（ベンチ）で位置の復元が未実装 → 形・場所の復元は保留し、理由を記録する
  基準案          : 既定は一つ前の案（仮定を記録）。「最初の状態」「n 番目の案」「P00n」を述べていればその案。存在しなければ保留
"""
import re

from ..consensus_w import evidence as EV
from ..consensus_w2 import extract2 as X2
from ..consensus_w2.geo import norm_label
from ..consensus_w3 import extract3 as X3
from . import EXTRACT4_VERSION

RX_NUM = re.compile(r"(?P<n>\d+)\s*(?P<u>台|席|人|基|脚|個|本|つ)")
BENCH_WORDS = re.compile(r"ベンチ|座席|座れる場所|座る場所|椅子|いす|席")
NON_OBJECT = ("合計", "全部", "追加", "今回", "次回", "東西", "両方", "全体", "案")
RX_OBJ_BEFORE_NUM = re.compile(r"(?P<obj>[一-龠ァ-ヶーA-Za-z]{2,}?)(?:を|が|は|も)?(?:あと|さらに|もう|合計で?|全部で|計)?\d+\s*(?:台|基|脚|個|本|つ)")
RX_TREE_NEAR = re.compile(r"(?:木|樹木|木陰)の?(?:近く|そば|下|陰|周り|まわり)")
RX_ASPECT_LEVEL = re.compile(r"(?:元|前)の(?:広さ|数|面積|台数|席数)|同じ(?:広さ|数)")
RX_ASPECT_SHAPE = re.compile(r"(?:元|前)の(?:形|位置|場所|配置)|元あった(?:場所|位置)|同じ(?:場所|位置|形)")
RX_REF_INITIAL = re.compile(r"最初の(?:状態|配置|案)|初めの(?:状態|配置)|初期(?:状態|配置)")
RX_REF_NAMED = re.compile(r"P0*(?P<a>\d+)(?!\d)|(?P<b>\d+)(?:番目|つ目)の案|第(?P<c>\d+)案")
REGION_ITEMS = {"lawn_area": "lawn"}        # 領域の形の候補で編集する項目 → 用途
QUANTITY_CLASSES = ("add_count", "total_count", "add_seats", "total_seats", "per_scope_count", "per_scope_seats", "capacity_unresolved",
                    "object_unsupported", "scope_unresolved", "relation_unresolved", "object_unresolved")


class Extractor4(X3.Extractor3):
    """state_fn(proposal_id) → 公開の配置（復元で基準案と現在案を比べるのに使う）。"""
    version = EXTRACT4_VERSION

    def __init__(self, scene, geo_scopes, value_fn=None, prev_of=None, state_fn=None):
        super().__init__(scene, geo_scopes, value_fn=value_fn, prev_of=prev_of)
        self.state_fn = state_fn or (lambda pid: None)
        types = scene.spec.get("edit_permission", {}).get("types", {})
        self.addable_types = sorted(t for t, v in types.items() if v.get("add"))

    # ------------------------------------------------------------ 文ごと
    def _sentence(self, s, person, uid, base):
        out = []
        for e in super()._sentence(s, person, uid, base):
            if e.get("rule") == "Q1":
                e = self._validate_quantity(s, e, person, uid, base)
            elif e["kind"] == "restore_request":
                e = dict(e, **self._restore_detail(s, e), extractor=f"{e.get('extractor')}+{self.version}")
            out.append(e)
        return out

    # ------------------------------------------------------------ 数量
    def quantity_object(self, s):
        """数量の対象の物体。status: supported（ベンチ・座席の語）／unsupported（カタログ外）／unstated（述べていない）。"""
        for key, rx, label, need in EV.UNSUPPORTED:
            m = re.search(rx, s)
            if m:
                return {"status": "unsupported", "text": m.group(0), "catalog_key": key, "label": label, "need": need}
        m = RX_OBJ_BEFORE_NUM.search(s)
        if m and m.group("obj") not in NON_OBJECT and not any(m.group("obj").endswith(w) for w in NON_OBJECT):
            obj = m.group("obj")
            if BENCH_WORDS.search(obj):
                return {"status": "supported", "text": obj, "type": "bench"}
            if norm_label(obj) is None and not EV.find_region_labels(obj):
                return {"status": "unsupported", "text": obj, "catalog_key": None, "label": f"『{obj}』（公開のカタログにない物体）",
                        "need": "種類の登録（寸法・定員・置ける場所）と、その数え方"}
        if BENCH_WORDS.search(s):
            return {"status": "supported", "text": BENCH_WORDS.search(s).group(0), "type": "bench"}
        return {"status": "unstated", "text": None}

    def quantity_place(self, s):
        """場所の言葉。status: none／defined／undefined（定義済みのラベルにない）／relation（近接関係）。"""
        if RX_TREE_NEAR.search(s):
            return {"status": "relation", "relation": "near:tree", "text": RX_TREE_NEAR.search(s).group(0)}
        m = X2.RELATION.search(s)
        if m:
            return {"status": "relation", "relation": f"near:{m.group('A')}", "text": m.group(0)}
        m = X3.RX_PLACE.search(s)
        if m:
            if norm_label(m.group("P")) is None:
                return {"status": "undefined", "label": m.group("P"), "text": m.group(0)}
            return {"status": "relation", "relation": f"near:{m.group('P')}", "text": m.group(0)}
        return {"status": "defined" if EV.find_region_labels(s) else "none"}

    def _validate_quantity(self, s, e, person, uid, base):
        q = dict(e["quantity"])
        obj, place = self.quantity_object(s), self.quantity_place(s)
        confirmed = {"value": q["value"], "unit": q["unit"], "mode": q["mode"]}
        if obj["status"] == "unsupported":
            return self._base("unsupported", s, person, uid, base, "Q-object-unsupported", "this_turn",
                              target={"item": None, "object_text": obj["text"], "scope": None}, feature=obj.get("catalog_key") or "uncatalogued_object",
                              label=obj["label"], need=obj["need"], usable=False, quantity_class="object_unsupported",
                              quantity_request=dict(confirmed, object_text=obj["text"]), confirmed_parts=dict(confirmed, object_text=obj["text"]),
                              unresolved_parts=["object"], needs_clarification=f"『{obj['text']}』は公開のカタログにない（ベンチの追加に変換しない）",
                              note="カタログ外の物体の数量要望。台数だけを取り出してベンチの追加にしない")
        unresolved = []
        if obj["status"] == "unstated":
            if len(self.addable_types) == 1:
                q["object_resolution"] = {"status": "assumed_from_catalog", "type": self.addable_types[0],
                                          "basis": f"物体を述べていない。公開のカタログで追加できる種類は {self.addable_types} だけなので、その種類と仮定した（仮定を記録）"}
            else:
                q["object_resolution"] = {"status": "unresolved", "candidates": self.addable_types}
                unresolved.append("object")
        else:
            q["object_resolution"] = {"status": "stated", "type": obj["type"], "text": obj["text"]}
        confirmed["object"] = q["object_resolution"].get("type")
        scope = e["target"].get("scope")
        if place["status"] == "undefined":
            scope = {"kind": "unresolved", "label": place["label"], "reason": "label_not_defined",
                     "basis": f"『{place['label']}』は定義済みの地理的範囲・領域ラベルにない（敷地全体にしない）"}
            unresolved.append("scope")
        elif scope and scope.get("kind") == "unresolved":
            unresolved.append("scope")
        if place["status"] == "relation":
            q["relation"] = place["relation"]
            unresolved.append("relation")
        if not q.get("usable", True):
            unresolved.append("delta_or_total")
        if q["mode"] == "per_scope_each":
            for lab in q.get("per_scope") or {}:
                if self.geo.get(lab, {}).get("unresolved"):
                    unresolved.append(f"scope:{lab}")
        count = q["unit"] == "台"
        qclass = ("relation_unresolved" if "relation" in unresolved else "scope_unresolved" if any(u.startswith("scope") for u in unresolved) else
                  "object_unresolved" if "object" in unresolved else "capacity_unresolved" if q["mode"] == "capacity_unresolved" else
                  ("per_scope_count" if count else "per_scope_seats") if q["mode"] == "per_scope_each" else
                  ("add_count" if count else "add_seats") if q["mode"] == "delta" else ("total_count" if count else "total_seats"))
        usable = not unresolved
        q.update(usable=usable, scope=scope)
        why = {"scope": "場所が定義されていない", "relation": "近接関係つきの台数の数え方がない", "delta_or_total": q.get("needs_clarification") or "追加か合計かが決まらない",
               "object": "対象の物体が決まらない"}
        return dict(e, rule="Q1+V4", extractor=f"{e.get('extractor')}+{self.version}", target=dict(e["target"], scope=scope), quantity=q, usable=usable,
                    quantity_class=qclass, confirmed_parts=confirmed, unresolved_parts=unresolved,
                    needs_clarification=None if usable else "、".join(why.get(u.split(":")[0], u) for u in unresolved),
                    note="数量つきの今回の操作目標。未確定の部分がある時は実行せず、確認できた部分を保持する" if not usable else e.get("note"))

    # ------------------------------------------------------------ 復元
    def _named_reference(self, s):
        if RX_REF_INITIAL.search(s):
            return "P000", "named_initial"
        m = RX_REF_NAMED.search(s)
        if m:
            n = int(m.group("a") or m.group("b") or m.group("c"))
            return f"P{n:03d}", "named_proposal"
        return None, None

    def _restore_detail(self, s, e):
        item, sc, base = e["target"]["item"], e["target"].get("scope"), e["base_proposal_id"]
        aspect = "level" if RX_ASPECT_LEVEL.search(s) else "shape_location" if RX_ASPECT_SHAPE.search(s) else "unspecified"
        ref, ref_res = e.get("reference_proposal_id"), e.get("reference_resolution")
        named, named_res = self._named_reference(s)
        d = {"restore_aspect": aspect, "readings": ["level: 項目の値を基準案の水準まで戻す（場所・形は問わない）", "shape_location: 基準案から変わった領域を基準案の形に戻す"]}
        if named:
            ref, ref_res = named, named_res
            tv, cur = self._val(ref, item, sc), self._val(base, item, sc)
            scope_ok = not (sc and sc.get("kind") == "unresolved")
            ok = scope_ok and tv is not None and self.state_fn(ref) is not None
            d.update(reference_proposal_id=ref, reference_resolution=ref_res, target_value=tv, current_value=cur, usable=ok,
                     direction=None if tv is None or cur is None else ("+" if tv > cur else "-" if tv < cur else "maintain"),
                     needs_clarification=None if ok else "述べられた基準案が公開の履歴にない、または範囲が未確定")
        d.update(self.shape_detail(item, sc, base, ref))
        return d

    def shape_detail(self, item, sc, base, ref):
        """基準案 ref と現在案 base の公開の配置を比べ、形・場所の復元で何を目標にできるかを返す（規則抽出と I′ の両方から使う）。"""
        d = {}
        st_ref, st_cur = (self.state_fn(ref) if ref else None), self.state_fn(base)
        if st_ref is None or st_cur is None:
            d.update(shape_usable=False, shape_target=None, shape_hold_reason="reference_missing")
            return d
        if item in REGION_ITEMS:
            r_ref = {r["id"]: r for r in st_ref["regions"]}
            r_cur = {r["id"]: r for r in st_cur["regions"]}
            ids = [rid for rid, r in r_cur.items() if r.get("use") == REGION_ITEMS[item] and rid in r_ref]
            if sc and sc.get("kind") == "use_region":
                ids = [i for i in ids if i in sc["region_ids"]]
            changed = [{"id": rid, "ref_variant": r_ref[rid].get("variant"), "cur_variant": r_cur[rid].get("variant")} for rid in ids
                       if r_ref[rid].get("variant") != r_cur[rid].get("variant")]
            geo_only = bool(sc and sc.get("kind") == "geographic")
            d.update(changed_regions=changed, shape_target={c["id"]: c["ref_variant"] for c in changed} or None,
                     shape_usable=bool(changed) and not (sc and sc.get("kind") == "unresolved"),
                     shape_hold_reason=None if changed else "no_region_changed_between_reference_and_current",
                     shape_scope_note="地理的範囲（敷地の半分）は領域を一意に指さないので、形の変わった芝生領域の全てを対象にした" if geo_only and changed else None)
            return d
        o_ref = {o["id"]: o for o in st_ref["objects"] if o["type"] == "bench"}
        o_cur = {o["id"]: o for o in st_cur["objects"] if o["type"] == "bench"}
        d.update(changed_objects={"added": sorted(set(o_cur) - set(o_ref)), "removed": sorted(set(o_ref) - set(o_cur)),
                                  "moved": sorted(i for i in set(o_ref) & set(o_cur) if (o_ref[i]["x"], o_ref[i]["z"]) != (o_cur[i]["x"], o_cur[i]["z"]))},
                 shape_usable=False, shape_target=None, shape_hold_reason="object_position_restore_not_implemented")
        return d
