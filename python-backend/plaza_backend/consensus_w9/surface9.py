"""地表の属性と、地表の種類別のまとまった利用可能面積（pw-surface-usable-area-v1、開発版・未採用）。

既存の環境・特徴量・候補生成・採点のコードは変えない。既存の 4 項目（芝生の広さ・イベントに使える広さ・座席・木の近くの席）の値も変えない。
ここで足すのは、同じ配置（state）を別の見方で数える処理だけである。

背景: 既存の event_area は、用途 lawn と paving の和集合から通路・植栽・除外する用途・物体を除き、幅 6 m の開口の最大連結成分を数える。
      芝生も「土の広場（用途 paving で近似）」も同じに数えるので、芝生の形を変えても値が変わらず、芝生の希望と舗装の希望の対立が評価値に現れない。

地表の属性（領域ごと。四つ）: 土 soil ／ 芝生 lawn ／ 硬質舗装 paved ／ 不明 unknown
  決め方（上から順）: 1. 領域の surface の欄  2. 環境ごとの注記表（公開の環境定義の出典を根拠にした注記）  3. 用途が lawn なら芝生  4. それ以外は不明
  用途 paving は「イベントに使える面」という用途の名前で、硬質舗装を意味しない。注記のない paving は「不明」にする。
重なり（層の規則）: 領域が重なるセルは上の層を一つだけ採る。
  除外する用途（outside・facility）＞ 通路・植栽 ＞ 芝生 ＞ 硬質舗装 ＞ 土 ＞ 不明。同じ層は領域 ID の並びで後のものを採る。芝生と舗装を重複して数えない。
数えるセル: 用途がイベントに数える用途（settings.event_uses）の領域と、人工の地表の層だけ。除外する用途・通路・植栽が上にあるセルは数えない。
まとまった利用可能面積: 対象の地表のセル − 物体（既存の余白 obstacle_clearance_m）→ 対象範囲で切る → 幅 min_width の正方形の開口 → 4 近傍の最大連結成分。
  範囲で切ってから幅と連結を見る（既存の範囲つきのイベント面積 M1 と同じ順）。
人工の環境条件: 硬質舗装が要る時は、既存の環境を変えず、地表の層（overlay）を別に足す。どこを舗装にするかは研究者の設定である。
閾値（幅 6 m・余白 0.5 m・格子 0.5 m・4 近傍・尺度）は研究者の設定で、本人の必須条件ではない。
"""
import copy
import re

import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w2.geo import scope_mask
from ..consensus_w7.fast7 import largest_component_fast

SURFACE9_VERSION = "pw-surface-usable-area-v1"
SURFACES = ("soil", "lawn", "paved", "unknown")
SURFACE_JA = {"soil": "土", "lawn": "芝生", "paved": "硬質舗装", "unknown": "不明"}
CODE = {"soil": 1, "lawn": 2, "paved": 3, "unknown": 4}
LAYER = {"excluded": 100, "blocked_use": 90, "lawn": 50, "paved": 20, "soil": 10, "unknown": 5}
BLOCKED_USES = ("path", "planting")
SURFACE_ITEMS = {"surf_soil": ("soil",), "surf_lawn": ("lawn",), "surf_paved": ("paved",), "surf_unknown": ("unknown",), "surf_any": SURFACES}
ITEM_LABELS = {"surf_soil": "土のまとまった利用可能面積", "surf_lawn": "芝生のまとまった利用可能面積", "surf_paved": "硬質舗装のまとまった利用可能面積",
               "surf_unknown": "地表が不明の面のまとまった利用可能面積", "surf_any": "地表を問わないまとまった利用可能面積（既存の event_area と同じ値）"}
# 環境ごとの注記（公開の環境定義の出典だけを根拠にする。班の図・説明 JSON は根拠にしない）
ANNOTATIONS = {
    "sakaiminami_approx": {"R_ground": {"surface": "soil", "basis": "既存の環境定義（consensus_w2/sakaiminami.py）の公開の出典: 市の募集チラシの『芝生広場が現状は土の広場』と、領域のラベル『土の広場（近似）』。"
                                                                   "用途 paving は『イベントに使える面』の近似で、硬質舗装ではない"}},
}


def region_surface(region, annotations=None):
    """領域の地表の属性と、その出所。"""
    if region.get("surface") in SURFACES:
        return region["surface"], "region_field"
    a = (annotations or {}).get(region["id"])
    if a and a.get("surface") in SURFACES:
        return a["surface"], "environment_annotation"
    if region.get("use") == "lawn":
        return "lawn", "use_lawn"
    return "unknown", "no_attribute"


def paved_overlay(layer_id, shape, basis):
    """人工の環境条件としての硬質舗装の層（既存の環境・配置は変えない）。"""
    return {"id": layer_id, "surface": "paved", "shape": copy.deepcopy(shape), "artificial": True, "basis": basis}


class SurfaceModel:
    """場面（公開）と配置から、セルごとの地表と、地表の種類別のまとまった利用可能面積を数える。"""
    version = SURFACE9_VERSION

    def __init__(self, scene, annotations=None, overlays=None, min_width_m=None, scopes=None):
        self.scene = scene
        self.annotations = dict(ANNOTATIONS.get(scene.id, {}) if annotations is None else annotations)
        self.overlays = [copy.deepcopy(o) for o in (overlays or [])]
        self.min_width_m = float(scene.st["event_min_width_m"] if min_width_m is None else min_width_m)
        self.scopes = scopes                     # 地理的範囲の定義（geo.geo_scopes の戻り値）。None なら範囲つきの値は数えない
        self.excluded_uses = tuple(getattr(scene, "excluded_uses", ()) or ())
        self.event_uses = tuple(scene.st["event_uses"])
        self._shape_masks = {}
        self._scope_masks = {}

    # ---------------------------------------------------------------- 設定の要約（保存用）
    def describe(self, state=None):
        st = state or self.scene.initial_state()
        regs = []
        for r in sorted(st.regions.values(), key=lambda r: r["id"]):
            s, src = region_surface(r, self.annotations)
            regs.append({"id": r["id"], "use": r["use"], "labels": r.get("labels"), "surface": s, "surface_source": src, "layer": self._layer(r["use"], s),
                         "countable": r["use"] in self.event_uses, "basis": (self.annotations.get(r["id"]) or {}).get("basis")})
        return {"version": self.version, "scene_id": self.scene.id, "min_width_m": self.min_width_m, "obstacle_clearance_m": self.scene.st["obstacle_clearance_m"], "grid_m": self.scene.grid.c,
                "connectivity": "4-neighbour", "event_uses": list(self.event_uses), "excluded_uses": list(self.excluded_uses), "blocked_uses": list(BLOCKED_USES), "layer_order": LAYER,
                "regions": regs, "overlays": [{k: o.get(k) for k in ("id", "surface", "shape", "artificial", "basis")} | {"layer": LAYER[o["surface"]]} for o in self.overlays]}

    # ---------------------------------------------------------------- セルごとの地表
    def _layer(self, use, surface):
        if use in self.excluded_uses:
            return LAYER["excluded"]
        if use in BLOCKED_USES:
            return LAYER["blocked_use"]
        return LAYER[surface]

    def _mask_of_shape(self, shape):
        k = SW.sha(shape)
        m = self._shape_masks.get(k)
        if m is None:
            m = self._shape_masks[k] = self.scene.grid.poly_mask(SW.shape_poly(shape))
        return m

    def surface_map(self, state):
        """セルごとの地表のコード（0＝数えない、1 土、2 芝生、3 硬質舗装、4 不明）。上の層を一つだけ採る。"""
        layers = []
        for r in state.regions.values():
            s, _ = region_surface(r, self.annotations)
            lay = self._layer(r["use"], s)
            if lay >= LAYER["blocked_use"]:
                layers.append((lay, r["id"], 0, r["shape"]))                 # 除外する用途・通路・植栽: その下の地表を数えない
            elif r["use"] in self.event_uses:
                layers.append((lay, r["id"], CODE[s], r["shape"]))
            # それ以外の用途の領域は塗らない（既存の event_area と同じく、下にある数える用途の面をそのまま数える）
        for o in self.overlays:
            layers.append((LAYER[o["surface"]], f"~overlay:{o['id']}", CODE[o["surface"]], o["shape"]))
        out = np.zeros(self.scene.grid.X.shape, dtype=np.int8)
        for lay, _, code, shape in sorted(layers, key=lambda t: (t[0], t[1])):      # 下の層から塗り、上の層で上書きする
            out[self._mask_of_shape(shape)] = code
        return out

    def _scope_mask(self, label):
        if label is None:
            return None
        if label not in self._scope_masks:
            sc = (self.scopes or {}).get(label)
            self._scope_masks[label] = None if sc is None or sc.get("unresolved") else scope_mask(self.scene, sc)
        return self._scope_masks[label]

    def scope_resolved(self, label):
        return label is None or self._scope_mask(label) is not None

    # ---------------------------------------------------------------- 面積
    def area(self, state, surfaces, scope_label=None, min_width_m=None, with_mask=False):
        """地表の集合 surfaces のまとまった利用可能面積。戻り値: usable（m²）・raw_total（m²）・absent（対象の地表のセルが範囲に一つもない）ほか。
        範囲が未確定なら None。"""
        if not self.scope_resolved(scope_label):
            return None
        g = self.scene.grid
        w = self.min_width_m if min_width_m is None else float(min_width_m)
        smap = self.surface_map(state)
        target = np.isin(smap, [CODE[s] for s in surfaces])
        sm = self._scope_mask(scope_label)
        if sm is not None:
            target = target & sm
        raw = float(target.sum()) * g.cell_area
        obst = self.scene.obstacle_mask(state, self.scene.st["obstacle_clearance_m"])
        free = target & ~obst
        opened = SW.opening_square(free, w, g.c)
        n, cc = largest_component_fast(opened)
        out = {"usable": round(n * g.cell_area, 4), "raw_total": round(raw, 4), "free_total": round(float(free.sum()) * g.cell_area, 4),
               "opened_total": round(float(opened.sum()) * g.cell_area, 4), "absent": bool(raw == 0.0), "min_width_m": w, "scope": scope_label or "site", "surfaces": list(surfaces)}
        if with_mask:
            out["_mask"] = cc
        return out

    def table(self, state, scope_labels=(None,)):
        """地表ごとの usable・raw_total を、範囲ごとに並べる。"""
        out = {}
        for lab in scope_labels:
            row = {}
            for item, surfs in SURFACE_ITEMS.items():
                a = self.area(state, surfs, lab)
                row[item] = None if a is None else {"usable": a["usable"], "raw_total": a["raw_total"], "absent": a["absent"]}
            out[lab or "site"] = row
        return out


class SurfaceEvaluator:
    """既存の評価器を包み、地表別の項目の値と満足度を足す。既存の項目は包む前の評価器にそのまま渡す（値を変えない）。"""

    def __init__(self, base_ev, model, norm_hi=None):
        self._ev = base_ev
        self.model = model
        if model.scopes is None:
            model.scopes = base_ev.rv.scopes
        hi = float(base_ev.norm["event_area"]["hi"] if norm_hi is None else norm_hi)
        self.surface_norm = {k: {"lo": 0.0, "hi": hi, "rule": "same_hi_as_event_area (researcher setting, fixed)"} for k in SURFACE_ITEMS}
        self._cache = {}
        self._state_cache = {}

    def __getattr__(self, name):               # scene・norm・rv・clipped など、既存の評価器の属性はそのまま見せる
        return getattr(self._ev, name)

    def _state(self, cand):
        k = cand.get("physical_key") or cand["cand_id"]
        st = self._state_cache.get(k)
        if st is None:
            st = self._state_cache[k] = SW.State.from_json(cand["state"])
        return st

    def detail(self, cand, item, scope=None):
        if scope is not None and scope.get("kind") not in (None, "site", "geographic"):
            return None                         # 用途領域・未確定の範囲では数えない
        lab = None if (scope is None or scope.get("kind") in (None, "site")) else scope["label"]
        key = (cand.get("physical_key") or cand["cand_id"], item, lab)
        if key not in self._cache:
            self._cache[key] = self.model.area(self._state(cand), SURFACE_ITEMS[item], lab)
        return self._cache[key]

    def value(self, cand, item, scope=None):
        if item in SURFACE_ITEMS:
            d = self.detail(cand, item, scope)
            return None if d is None else d["usable"]
        return self._ev.value(cand, item, scope)

    def s_of(self, v, item):
        if item in SURFACE_ITEMS:
            n = self.surface_norm[item]
            return 0.0 if n["hi"] <= n["lo"] else float(min(1.0, max(0.0, (v - n["lo"]) / (n["hi"] - n["lo"]))))
        return self._ev.s_of(v, item)


class SurfaceItemsMixin:
    """人物別の記録（WishStore2 の系統）に、地表別の項目の希望を保持できるようにする。既存の項目の扱いは変えない。
    既存の _new_wish は項目の名前の表（consensus_w.evidence.ITEMS）を引くので、地表別の項目の時だけここで記録を作る。"""

    def _new_wish(self, ps, ev, item, sc, action, status="active", key_sk=None):
        if item not in SURFACE_ITEMS:
            return super()._new_wish(ps, ev, item, sc, action, status, key_sk)
        from ..consensus_w2.wishset2 import scope_key
        sk = key_sk or scope_key(sc)
        rec = {"wish_id": f"{ps.person}:{item}@{sk}", "person": ps.person, "item": item, "label": ITEM_LABELS[item], "scope": sc, "scope_key": sk,
               "scope_basis": (sc or {}).get("basis", "範囲の言葉なし（敷地全体）"), "target_objects": (ev.get("target") or {}).get("objects"), "use": (sc or {}).get("use"),
               "relation": (ev.get("target") or {}).get("relation"), "direction": ev.get("direction", "+"), "condition": ev.get("condition"), "base_proposal_id": ev.get("base_proposal_id"),
               "utterance_ids": [ev.get("utterance_id")], "spans": [ev.get("span")], "status": status, "evaluability": ev.get("evaluability"),
               "acquired_by": ev.get("acquired_by"), "retargeted_from": ev.get("retargeted_from"),
               "history": [{"action": action, "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")}]}
        prior = ps.wishes.get((item, sk))
        if prior:
            rec["history"] = prior["history"] + rec["history"]
            rec["utterance_ids"] = prior["utterance_ids"] + rec["utterance_ids"]
            rec["previous_status"] = prior["status"]
        ps.wishes[(item, sk)] = rec
        return rec


def surface_store_class(base_cls):
    """既存の記録のクラスに、地表別の項目の保持を足したクラスを作る（既存のクラスは変えない）。"""
    return type(f"Surface{base_cls.__name__}", (SurfaceItemsMixin, base_cls), {"surface_version": SURFACE9_VERSION})


# -------------------------------------------------------------------- 追加の解釈規則（R2）: 根拠の部分の地表の語を読む
RX_SURFACE = {"paved": re.compile(r"舗装|タイル|石畳|固い地面|硬い地面"), "soil": re.compile(r"土の|土で|土のまま|土を"), "lawn": re.compile(r"芝生|芝地|草地|芝")}
RX_NEG_AFTER = re.compile(r"^(?:で(?:は)?な(?:い|く)|じゃな(?:い|く)|以外|は(?:いら|要ら|不要))")


def surface_from_text(span):
    """根拠の部分から地表の語を読む。戻り値: {status: determined／undetermined／conflict, surface, matched}。
    語の類型で判定する（個別の例文の分岐は持たない）。複数の類型に当たる時、当たらない時、直後に否定がある時は決めない。"""
    span = span or ""
    hits = {}
    for s, rx in RX_SURFACE.items():
        for m in rx.finditer(span):
            if RX_NEG_AFTER.match(span[m.end():]):
                hits.setdefault("_negated", []).append(m.group(0))
                continue
            hits.setdefault(s, []).append(m.group(0))
    kinds = [k for k in hits if k != "_negated"]
    if len(kinds) == 1:
        return {"status": "determined", "surface": kinds[0], "matched": hits}
    return {"status": "conflict" if len(kinds) > 1 else "undetermined", "surface": None, "matched": hits}


def retarget_event_surface(ev):
    """イベントに使える広さ（event_area）の希望のうち、根拠の部分に地表の語が一つだけあるものを、地表別の項目に付け替えた写しを返す（R2）。
    決められない時は元のイベントをそのまま返す（既存の評価のまま。印を付ける）。向き・範囲・有効期間・発話 ID・基準案は変えない。"""
    if ev.get("kind") != "wish" or (ev.get("target") or {}).get("item") != "event_area":
        return ev, None
    r = surface_from_text(ev.get("span"))
    if r["status"] != "determined":
        return dict(ev, surface_reading={"status": r["status"], "matched": r["matched"], "kept_item": "event_area"}), r
    sc = (ev["target"] or {}).get("scope")
    if sc is not None and sc.get("kind") not in (None, "site", "geographic"):
        return dict(ev, surface_reading={"status": "scope_not_supported", "matched": r["matched"], "kept_item": "event_area"}), r
    new = copy.deepcopy(ev)
    new["target"] = dict(new["target"], item=f"surf_{r['surface']}")
    new["retargeted_from"] = "event_area"
    new["acquired_by"] = "R2_added_rule"
    new["surface_reading"] = {"status": "determined", "surface": r["surface"], "matched": r["matched"], "rule": "surface_from_text"}
    new["evaluability"] = {"category": 2 if sc else 1, "reason": f"地表別の項目 surf_{r['surface']}（開発版の評価）"}
    return new, r
