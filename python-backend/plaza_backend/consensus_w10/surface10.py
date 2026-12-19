"""公開環境の定義と候補集合の分離、および地表別の評価の対話処理への接続の部品（pw-env-candidates-v1、開発版・未採用）。

既存の環境・特徴量・候補生成・採点のコードは変えない。v9 の surface9（地表の属性・地表別の面積・評価器の包み・記録の混ぜ込み・根拠部分の地表の語）はそのまま使う。

1. 公開環境の定義（PublicEnv）と、探索に使う候補集合（候補の spec）を分ける。
   既存の実装では、評価の定義の一部が「候補として用意した形・置き場」から計算される（definition_values で値を出せる）:
     地理的範囲「中央」        … 「中央」ラベルの領域（芝生）の、初期の形と全ての形の候補の外接矩形（consensus_w2/geo.py）
     尺度の上限 lawn_area      … 芝生の形の候補の最大の面積（scene_w.Scene.normalization の max_lawn_variant_area）
     尺度の上限 event_area     … 数える用途の領域の和集合（芝生は全ての形の候補を含む）から通路・植栽を除いた面積（usable_area）
     尺度の上限 rest_seats     … 木の近くの置き場の数 × 定員（rest_slots_x_capacity）
     人工の舗装の層（EP_center）… 「中央」の矩形から作る。地表別の項目の尺度の上限は event_area と同じ値を使う
   形の候補や置き場を足すと、これらが意図せず変わる。PublicEnv は、基準の環境定義から範囲・尺度・地表の層を一度だけ決めて凍結し、
   候補集合の spec で文脈（評価器と解釈の文脈）を作る時に注入する。候補集合の spec が環境定義と違ってよいのは、領域の形の候補と置き場だけである。
   固定するもの   : 敷地の矩形、除外する用途の領域・通路・植栽、木、出入口・目印、設定（幅・余白・定員など）、編集権限、地理的範囲、地表の層、尺度
   編集で変わるもの: 形の候補を持つ領域（芝生）の現在の形、ベンチの有無と位置
   「範囲が候補集合の間で一貫していること」（凍結で保証する）と、「その範囲が原発話の意味に対応していること」（scope_capacity・quantity_vs_scope で別に見る）は別である。
   範囲の定義は自動で変えない。
2. 地表の希望の付け替えの拡張（retarget_event。コアには未反映）。
   surface9.retarget_event_surface は希望（wish）だけを付け替える。撤回（withdrawal）・不要の表明（not_required）は event_area のまま残るので、
   付け替えた地表別の希望を根拠部分の語だけからは取り下げられない。retarget_event は、同じ語の類型の規則で、撤回・不要の表明も地表別の項目に付け替える
   （否定の形「舗装はいりません」「舗装でなく」も対象の語として読む）。最低水準・維持の下限・十分性は、基準量の計算に評価器が要るので、ここでは付け替えない（未対応）。
   extended_retarget(interpret10) は、この拡張を一時的に当てるための文脈管理で、診断の中だけで使う（コアのファイルは変えない）。
3. 人工のイベント（取得経路 ④）の部品（surface_event）と、基準案からの変化の区分（classify_change）。
閾値（幅 6 m・余白 0.5 m・格子 0.5 m・尺度）は研究者の設定で、本人の必須条件ではない。人工の舗装の層は研究者の設定で、実資料の記載ではない。
"""
import contextlib
import copy
import re

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w2 import geo as G
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene
from ..consensus_w4.extract4 import Extractor4
from ..consensus_w5 import iprime3 as I3
from ..consensus_w7 import fast7 as F7
from ..consensus_w9 import surface9 as SF9

SURFACE10_VERSION = "pw-env-candidates-v1"
R2, R3 = "R2_added_rule", "R3_artificial"
# 候補集合の spec が、環境定義と違ってよい欄（それ以外の違いは拒否する）
CANDIDATE_FIELDS = ("initial.regions[*].variants（形の候補の追加）", "slots（置き場の追加）")
EVAL_DEFINITION_SOURCES = [
    {"definition": "地理的範囲 東・西・南・北", "computed_from": "敷地の矩形の中線（中央通路がある場面は通路の端）", "depends_on_candidates": False, "code": "consensus_w2/geo.py geo_scopes"},
    {"definition": "地理的範囲 外周", "computed_from": "敷地の縁から 4.0 m（研究者の設定）", "depends_on_candidates": False, "code": "consensus_w2/geo.py geo_scopes"},
    {"definition": "地理的範囲 中央", "computed_from": "『中央』ラベルの領域（通路以外）の、初期の形と全ての形の候補の外接矩形", "depends_on_candidates": True, "how": "形の候補が外接矩形の外へ出ると広がる",
     "code": "consensus_w2/geo.py geo_scopes"},
    {"definition": "尺度の上限 lawn_area", "computed_from": "芝生の形の候補の最大の面積（max_lawn_variant_area）", "depends_on_candidates": True, "how": "より大きい形の候補を足すと上がり、同じ芝生の満足度が下がる",
     "code": "consensus_w/scene_w.py Scene.normalization"},
    {"definition": "尺度の上限 event_area", "computed_from": "数える用途の領域の和集合（芝生は全ての形の候補を含む）から通路・植栽を除いた面積（usable_area）", "depends_on_candidates": True,
     "how": "形の候補が、数える用途の地面の外へ出る時だけ変わる（地面の中に収まる候補では変わらない）", "code": "consensus_w/scene_w.py Scene.normalization"},
    {"definition": "尺度の上限 seats", "computed_from": "編集権限のベンチの上限 × 定員", "depends_on_candidates": False, "code": "consensus_w/scene_w.py Scene.normalization"},
    {"definition": "尺度の上限 rest_seats", "computed_from": "木の近くの置き場の数 × 定員（rest_slots_x_capacity）", "depends_on_candidates": True, "how": "木の近くの置き場を足すと上がる", "code": "consensus_w/scene_w.py Scene.normalization"},
    {"definition": "人工の舗装の層の領域（EP_center）", "computed_from": "『中央』の矩形", "depends_on_candidates": True, "how": "中央の矩形が広がると、舗装の領域も広がる", "code": "analysis（v9: models_for）／surface10.paved_center_layer"},
    {"definition": "地表別の項目の尺度の上限", "computed_from": "event_area の上限と同じ値", "depends_on_candidates": True, "how": "event_area の上限に連動する", "code": "consensus_w9/surface9.py SurfaceEvaluator"},
    {"definition": "置き場の属性（中央の内外・芝生の形の候補に覆われるか）", "computed_from": "置き場を作った時点の中央の矩形と形の候補（spec に保存済みの値）", "depends_on_candidates": True,
     "how": "形の候補を足しても保存済みの属性は更新されない（評価には使っていない。置き場の間引きにだけ使う）", "code": "consensus_w3/slots3.py"},
    {"definition": "特徴量（芝生・イベント・座席・木の近くの席の値そのもの）", "computed_from": "配置（領域の現在の形と物体）と設定", "depends_on_candidates": False, "code": "consensus_w/scene_w.py Scene.features"},
]


def _area_of_rect(rect):
    return round((rect[2] - rect[0]) * (rect[3] - rect[1]), 4)


def _scopes_json(scopes):
    out = {}
    for k, v in scopes.items():
        d = {kk: (list(vv) if isinstance(vv, tuple) else vv) for kk, vv in v.items() if kk in ("rect", "strict", "perimeter_m", "unresolved", "basis", "kind")}
        if "rect" in d:
            d["rect_area_m2"] = _area_of_rect(d["rect"])
        out[k] = d
    return out


def definition_values(spec, settings_norm=None):
    """spec（公開の場面定義＋候補の形・置き場）から、候補に依存し得る評価定義の値を、既存の計算規則のまま出す（凍結しない場合に使われる値）。"""
    scene = F7.FastEnvScene(spec)
    scopes = G.geo_scopes(scene)
    norm_calc = scene.normalization()
    lawns = []
    for r in spec["initial"]["regions"]:
        if r.get("variants"):
            vs = {k: round(SW.shape_area(v), 4) for k, v in r["variants"].items()}
            lawns.append({"region_id": r["id"], "use": r["use"], "labels": r.get("labels"), "variants": vs, "max_variant_area": max(vs.values()), "bbox": list(G._bbox([r["shape"]] + list(r["variants"].values())))})
    center = scopes.get("中央") or {}
    return {"spec_hash": scene.spec_hash() if hasattr(scene, "spec_hash") else B.fingerprint(spec), "scopes": _scopes_json(scopes), "center_rect": list(center["rect"]) if center.get("rect") else None,
            "center_area_m2": _area_of_rect(center["rect"]) if center.get("rect") else None, "norm_computed_from_spec": norm_calc, "norm_in_settings": copy.deepcopy(settings_norm),
            "norm_used_without_freeze": copy.deepcopy(settings_norm) if settings_norm else norm_calc, "variant_regions": lawns, "n_slots": len(spec.get("slots") or []),
            "n_slots_near_tree": sum(1 for s in spec.get("slots") or [] if s.get("near_tree")),
            "paved_center_layer_rect": list(center["rect"]) if center.get("rect") else None, "surface_norm_hi": (settings_norm or norm_calc)["event_area"]["hi"]}


def paved_center_layer(scopes, layer_id="A_paved_center"):
    """人工の環境条件 EP_center: 地理的範囲『中央』の矩形を硬質舗装とする層（v9 と同じ）。scopes は凍結した範囲を渡す。"""
    x0, z0, x1, z1 = scopes["中央"]["rect"]
    return SF9.paved_overlay(layer_id, {"type": "rect", "x0": x0, "z0": z0, "x1": x1, "z1": z1},
                             "人工の環境条件 EP_center: 地理的範囲『中央』（凍結した矩形）を硬質舗装とする。研究者の設定で、班の図・説明 JSON・市の資料に基づく現況ではない")


def extend_candidates(spec, variants=None, slots=None):
    """候補集合の拡張（形の候補・置き場の追加だけ）。spec の写しを返す。variants: {領域 ID: {名前: 形}}、slots: 置き場の一覧。"""
    s = copy.deepcopy(spec)
    for rid, vs in (variants or {}).items():
        r = next(r for r in s["initial"]["regions"] if r["id"] == rid)
        r.setdefault("variants", {})
        for name, shape in vs.items():
            if name in r["variants"]:
                raise ValueError(f"variant {name} already exists in {rid}")
            r["variants"][name] = copy.deepcopy(shape)
    have = {x["id"] for x in s.get("slots") or []}
    for sl in slots or []:
        if sl["id"] in have:
            raise ValueError(f"slot {sl['id']} already exists")
        s.setdefault("slots", []).append(copy.deepcopy(sl))
    return s


def rebase_state(state, spec_cs):
    """配置（基準案）に、候補集合の spec の形の候補を持たせた写し（現在の形と物体は変えない）。候補の列挙は配置が持つ形の候補から行われるので、
    基本の候補集合で作られた配置から、拡張した候補集合で候補を作る時に使う。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    st = SW.State(list(st.objects.values()), list(st.regions.values()))
    for r in spec_cs["initial"]["regions"]:
        if r.get("variants") and r["id"] in st.regions:
            st.regions[r["id"]]["variants"] = copy.deepcopy(r["variants"])
    return st


def _strip_candidates(spec):
    """spec から、候補集合に属する欄（形の候補・置き場とその規則の記録）を除いた写し（環境定義の部分）。"""
    s = copy.deepcopy(spec)
    for r in s["initial"]["regions"]:
        r.pop("variants", None)
    for k in ("slots", "slots_rule"):
        s.pop(k, None)
    return s


class EnvMismatch(ValueError):
    pass


class PublicEnv:
    """公開環境の定義。基準の spec から地理的範囲・尺度・地表の層を一度だけ決めて凍結する。候補集合（形の候補・置き場）は別に渡す。"""
    version = SURFACE10_VERSION

    def __init__(self, spec, settings=None, surface_layers=None, annotations=None, name=None, with_paved_center=False):
        self.name = name or spec.get("scene_id")
        self.spec = copy.deepcopy(spec)
        self.settings = copy.deepcopy(settings or {})
        ref = F7.FastEnvScene(self.spec)
        self.scopes = G.geo_scopes(ref)                                               # 固定する地理的範囲
        norm = self.settings.get("norm")
        self.norm_source = "settings.norm（公開の設定に明記された尺度）" if norm else "基準の spec から計算（scene.normalization）"
        self.norm = copy.deepcopy(norm) if norm else ref.normalization()               # 固定する尺度
        layers = [copy.deepcopy(o) for o in (surface_layers or [])]
        if with_paved_center:
            layers.append(paved_center_layer(self.scopes))
        self.surface_layers = layers                                                  # 固定する地表の層（人工の層は artificial=True）
        self.annotations = None if annotations is None else copy.deepcopy(annotations)
        self.env_part = _strip_candidates(self.spec)
        self.fixed_regions = [{"id": r["id"], "use": r["use"], "labels": r.get("labels")} for r in self.spec["initial"]["regions"] if not r.get("variants")]
        self.editable_regions = [{"id": r["id"], "use": r["use"], "labels": r.get("labels"), "variants_in_base": sorted(r["variants"])} for r in self.spec["initial"]["regions"] if r.get("variants")]

    # ---------------------------------------------------------------- 記述
    def surface(self):
        """pipeline10.run_support10 の引数 surface（または文脈 cx["surface"]）に渡す、地表の定義。"""
        return {"overlays": [copy.deepcopy(o) for o in self.surface_layers], "annotations": copy.deepcopy(self.annotations), "norm_hi": self.norm["event_area"]["hi"]}

    def describe(self):
        return {"version": self.version, "name": self.name, "scene_id": self.spec.get("scene_id"), "fixed": {"scopes": _scopes_json(self.scopes), "norm": copy.deepcopy(self.norm), "norm_source": self.norm_source,
                                                                                                       "surface_layers": [{k: o.get(k) for k in ("id", "surface", "shape", "artificial", "basis")} for o in self.surface_layers],
                                                                                                       "surface_norm_hi": self.norm["event_area"]["hi"], "regions": self.fixed_regions,
                                                                                                       "n_trees": sum(1 for o in self.spec["initial"]["objects"] if o["type"] == "tree")},
                "editable": {"regions_with_shape_candidates": self.editable_regions, "objects": "ベンチ（追加・移動・撤去。編集権限の範囲）"},
                "candidate_fields": list(CANDIDATE_FIELDS), "fingerprint": self.fingerprint()}

    def fingerprint(self):
        return B.fingerprint({"env": self.env_part, "scopes": _scopes_json(self.scopes), "norm": self.norm, "layers": self.surface_layers, "annotations": self.annotations})

    # ---------------------------------------------------------------- 候補集合の spec の検査
    def check_candidate_spec(self, spec_cs):
        """候補集合の spec が、環境定義と形の候補・置き場以外で一致するか。戻り値: {ok, differences, added_variants, added_slots}。"""
        diffs = []
        a, b = self.env_part, _strip_candidates(spec_cs)
        for k in sorted(set(a) | set(b)):
            if B.canonical(a.get(k)) != B.canonical(b.get(k)):
                diffs.append(k)
        base_var = {r["id"]: set(r.get("variants") or {}) for r in self.spec["initial"]["regions"]}
        added_v, changed_v = {}, []
        for r in spec_cs["initial"]["regions"]:
            cur = r.get("variants") or {}
            old = next((x for x in self.spec["initial"]["regions"] if x["id"] == r["id"]), None)
            if old is None:
                continue
            for name in sorted(set(cur) - base_var.get(r["id"], set())):
                added_v.setdefault(r["id"], []).append(name)
            for name in sorted(set(cur) & base_var.get(r["id"], set())):
                if B.canonical(cur[name]) != B.canonical(old["variants"][name]):
                    changed_v.append(f"{r['id']}.{name}")
            if base_var.get(r["id"], set()) - set(cur):
                changed_v.append(f"{r['id']}: 基準の形の候補が欠けている")
        base_slots = {s["id"]: s for s in self.spec.get("slots") or []}
        cs_slots = {s["id"]: s for s in spec_cs.get("slots") or []}
        added_s = sorted(set(cs_slots) - set(base_slots))
        changed_s = sorted(k for k in set(cs_slots) & set(base_slots) if B.canonical({kk: cs_slots[k].get(kk) for kk in ("x", "z", "yaw_deg", "near_tree")}) != B.canonical({kk: base_slots[k].get(kk) for kk in ("x", "z", "yaw_deg", "near_tree")}))
        missing_s = sorted(set(base_slots) - set(cs_slots))
        ok = not diffs and not changed_v and not changed_s and not missing_s
        return {"ok": ok, "differences_in_env_part": diffs, "changed_base_variants": changed_v, "changed_base_slots": changed_s, "missing_base_slots": missing_s, "added_variants": added_v, "added_slots": added_s,
                "is_superset_of_base_candidates": ok}

    # ---------------------------------------------------------------- 文脈
    def context(self, spec_cs=None, settings=None, proposals=(), fast=True, freeze=True, surface_aware_values=True):
        """候補集合の spec で、評価器と解釈の文脈を作る（consensus_w7.context7.build_context7 と同じ内容）。freeze=True なら、凍結した範囲・尺度・地表の層を注入する。
        freeze=False は対照（範囲と地表の層を候補集合の spec から作り直す。尺度は settings に norm があればそれを使い、なければ spec から計算する）。"""
        spec_cs = self.spec if spec_cs is None else spec_cs
        cfg = dict(self.settings if settings is None else settings)
        if freeze:
            chk = self.check_candidate_spec(spec_cs)
            if not chk["ok"]:
                raise EnvMismatch(f"候補集合の spec が、公開環境の定義と形の候補・置き場以外で違う: {chk}")
        cls = F7.FastEnvScene if fast else EnvScene
        scene = cls(spec_cs)
        partial_info = None
        if cfg.get("lawn_partial"):
            spec2, partial_info = CG.partial_lawn_variants(spec_cs, **cfg["lawn_partial"])
            scene = cls(spec2)
        norm = copy.deepcopy(self.norm) if freeze else (cfg.get("norm") or scene.normalization())
        ev = F7.fast_evaluator(scene, norm) if fast else S3.Evaluator3(scene, norm)
        recomputed = _scopes_json(ev.rv.scopes)
        if freeze:                                    # 範囲の注入（評価器が作った範囲の辞書を、凍結した範囲で置き換える。範囲のマスクはまだ作られていない）
            ev.rv.scopes.clear()
            ev.rv.scopes.update(copy.deepcopy(self.scopes))
            ev.rv._masks.clear()
            layers = [copy.deepcopy(o) for o in self.surface_layers]
        else:
            layers = [paved_center_layer(ev.rv.scopes, o["id"]) if o.get("id") == "A_paved_center" else copy.deepcopy(o) for o in self.surface_layers]
        surface = {"overlays": layers, "annotations": copy.deepcopy(self.annotations), "norm_hi": norm["event_area"]["hi"]}
        state = scene.initial_state()
        f0 = scene.features(state)
        f0.pop("_masks", None)
        props = {"P000": {"cand_id": "P000", "state": state.to_json(), "features": f0, "physical_key": CA.physical_key(state)}}
        prev = {"P000": None}
        last = "P000"
        for g in proposals or []:
            gst = SW.State.from_json(g["state"])
            gf = scene.features(gst)
            gf.pop("_masks", None)
            props[g["proposal_id"]] = {"cand_id": g["proposal_id"], "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
            prev[g["proposal_id"]] = g.get("base_proposal_id") or last
            last = g["proposal_id"]
        ev_val = ev
        if surface_aware_values and layers is not None:
            model = SF9.SurfaceModel(scene, annotations=surface["annotations"], overlays=layers)
            ev_val = SF9.SurfaceEvaluator(ev, model, norm_hi=surface["norm_hi"])       # 解釈の文脈が基準案の値を引く時、地表別の項目も数えられるようにする
        X = Extractor4(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev_val.value(props[pid], item, sc) if pid in props else None,
                       prev_of=lambda pid: prev.get(pid), state_fn=lambda pid: props[pid]["state"] if pid in props else None)
        order = [g["proposal_id"] for g in proposals or []]
        latest = order[-1] if order else "P000"
        return {"scene": scene, "ev": ev, "norm": norm, "props": props, "prev": prev, "X": X, "partial_info": partial_info, "f0": f0, "initial_state": state,
                "vocab": I3.public_vocabulary(scene, ev.rv.scopes), "order": order, "latest": latest, "objects": I3.object_labels(props[latest]["state"]), "fast": bool(fast),
                "surface": surface, "env": {"name": self.name, "fingerprint": self.fingerprint(), "frozen": bool(freeze), "scopes_recomputed_from_candidate_spec": recomputed,
                                            "scopes_used": _scopes_json(ev.rv.scopes), "norm_used": copy.deepcopy(norm)}}

    def context_provider(self, spec_cs=None, settings=None, fast=True, freeze=True):
        """pipeline10.run_support10 の context_provider に渡す関数（提示済みの案の一覧 → 文脈）。"""
        def ctx(plist):
            return self.context(spec_cs, settings, plist, fast=fast, freeze=freeze)
        return ctx


# -------------------------------------------------------------------- 範囲の幾何的な上限（意味の対応の確認用）
def _fixed_only_state(scene):
    """固定の物体（木など、編集できない物体）だけを残した配置。芝生は初期の形のまま（イベントに使える広さは芝生も数えるので、形によらない）。"""
    st = scene.initial_state()
    perm = scene.spec.get("edit_permission", {}).get("types", {})
    keep = [o for o in st.objects.values() if not any((perm.get(o["type"]) or {}).get(k) for k in ("add", "remove", "move"))]
    return SW.State(keep, list(st.regions.values()))


def _capacity(scene, mask=None):
    st = _fixed_only_state(scene)
    g = scene.grid
    usable = scene.use_mask(st, tuple(scene.st["event_uses"])) & ~scene.use_mask(st, ("path", "planting"))
    if mask is not None:
        usable = usable & mask
    free = usable & ~scene.obstacle_mask(st, scene.st["obstacle_clearance_m"])
    n0, _ = F7.largest_component_fast(SW.opening_square(usable, scene.st["event_min_width_m"], g.c))
    n1, _ = F7.largest_component_fast(SW.opening_square(free, scene.st["event_min_width_m"], g.c))
    return {"countable_area_m2": round(float(usable.sum()) * g.cell_area, 4), "max_event_area_no_objects_m2": round(n0 * g.cell_area, 4),
            "max_event_area_fixed_objects_only_m2": round(n1 * g.cell_area, 4), "min_width_m": scene.st["event_min_width_m"]}


def scope_capacity(env, label, spec_cs=None):
    """地理的範囲 label の中で、面積の項目が取り得る幾何的な上限。戻り値: 矩形の面積、数える用途の面（通路・植栽・除外する用途を除く）の面積、
    幅の条件（開口）と連結を通した後の面積（物体なし／固定の物体だけ＝ベンチを 1 台も置かない時）。範囲が未確定なら None。"""
    sc = env.scopes.get(label)
    if sc is None or sc.get("unresolved"):
        return None
    scene = F7.FastEnvScene(env.spec if spec_cs is None else spec_cs)
    m = G.scope_mask(scene, sc)
    out = dict({"label": label, "basis": sc.get("basis"), "cells_m2": round(float(m.sum()) * scene.grid.cell_area, 4)}, **_capacity(scene, m))
    if "rect" in sc:
        out["rect"] = list(sc["rect"])
        out["rect_area_m2"] = _area_of_rect(sc["rect"])
    return out


def scope_capacity_site(env, spec_cs=None):
    scene = F7.FastEnvScene(env.spec if spec_cs is None else spec_cs)
    return dict({"label": "site"}, **_capacity(scene))


def quantity_vs_scope(env, item, label, value, spec_cs=None):
    """公開の発話にある数量（面積）が、その範囲の定義の下で満たし得るか。範囲の定義は変えない（照合だけ）。"""
    cap = scope_capacity(env, label, spec_cs) if label else None
    site = scope_capacity_site(env, spec_cs)
    return {"item": item, "label": label or "site", "stated_value": value, "scope_capacity": cap, "site_capacity": site,
            "satisfiable_within_scope": None if cap is None else bool(cap["max_event_area_fixed_objects_only_m2"] >= value - 1e-9),
            "satisfiable_site_wide": bool(site["max_event_area_fixed_objects_only_m2"] >= value - 1e-9),
            "note": "範囲の定義の下での幾何的な上限（ベンチを 1 台も置かない時の値）との比較。満たし得ない場合は、範囲の解釈に由来する未達であり得る。本人の意図した範囲は確定しない"}


# -------------------------------------------------------------------- 地表の語の付け替えの拡張（コアには未反映）
# 事後追加（条件書の保存後）: r2B の G3 の初発「中央は芝生にこだわらず、イベントに使えるまとまった空間を…」で、surface9 の規則が「芝生」を地表の希望の語として読み、
# イベントに使える広さの希望を surf_lawn に付け替えた（誤読）。「こだわらない」「でなくてもよい」「に限らない」の形を、その語を求めていない表現として読む。
RX_NOT_INSIST = re.compile(r"^(?:に(?:は)?こだわら|に(?:は)?限ら|でなくて(?:も)?(?:よ|い|構|かま))")


def surface_from_text10(span):
    """surface9.surface_from_text と同じ読みに、求めていない表現（RX_NOT_INSIST）を否定として足したもの。戻り値: {status, surface, matched}。"""
    span = span or ""
    hits = {}
    for s, rx in SF9.RX_SURFACE.items():
        for m in rx.finditer(span):
            rest = span[m.end():]
            if SF9.RX_NEG_AFTER.match(rest) or RX_NOT_INSIST.match(rest):
                hits.setdefault("_negated", []).append(m.group(0))
                continue
            hits.setdefault(s, []).append(m.group(0))
    kinds = [k for k in hits if k != "_negated"]
    if len(kinds) == 1:
        return {"status": "determined", "surface": kinds[0], "matched": hits}
    return {"status": "conflict" if len(kinds) > 1 else "undetermined", "surface": None, "matched": hits}


def surface_words(span):
    """根拠部分の地表の語を、否定の形も含めて読む（撤回・不要の表明の対象を決めるため）。戻り値: {status, surface, matched, negated}。"""
    span = span or ""
    hits, neg = {}, []
    for s, rx in SF9.RX_SURFACE.items():
        for m in rx.finditer(span):
            rest = span[m.end():]
            if SF9.RX_NEG_AFTER.match(rest) or RX_NOT_INSIST.match(rest):
                neg.append(m.group(0))
            hits.setdefault(s, [])
            if m.group(0) not in hits[s]:
                hits[s].append(m.group(0))
    kinds = sorted(hits)
    if len(kinds) == 1:
        return {"status": "determined", "surface": kinds[0], "matched": hits, "negated": neg}
    return {"status": "conflict" if len(kinds) > 1 else "undetermined", "surface": None, "matched": hits, "negated": neg}


def _retarget(ev, r, rule):
    if r["status"] != "determined":
        return dict(ev, surface_reading={"status": r["status"], "matched": r["matched"], "kept_item": "event_area", "rule": rule}), r
    sc = (ev["target"] or {}).get("scope")
    if sc is not None and sc.get("kind") not in (None, "site", "geographic"):
        return dict(ev, surface_reading={"status": "scope_not_supported", "matched": r["matched"], "kept_item": "event_area", "rule": rule}), r
    new = copy.deepcopy(ev)
    new["target"] = dict(new["target"], item=f"surf_{r['surface']}")
    new["retargeted_from"] = "event_area"
    new["acquired_by"] = R2
    new["surface_reading"] = {"status": "determined", "surface": r["surface"], "matched": r["matched"], "rule": rule}
    if r.get("negated"):
        new["surface_reading"]["negated"] = r["negated"]
    if ev.get("kind") == "wish":
        new["evaluability"] = {"category": 2 if sc else 1, "reason": f"地表別の項目 surf_{r['surface']}（開発版の評価）"}
    return new, r


def retarget_event(ev):
    """surface9.retarget_event_surface と同じ引数・戻り値の拡張版。
    希望（wish）: surface9 と同じ読みに、求めていない表現の否定を足す（surface_from_text10）。その表現がない根拠部分では surface9 と同じ結果になる。
    撤回・不要の表明（項目 event_area）: 根拠部分の地表の語が一つだけなら、否定の形でも、その地表別の項目に付け替える（surface_words）。
    それ以外のイベントは変えない。"""
    k = ev.get("kind")
    if (ev.get("target") or {}).get("item") != "event_area":
        return ev, None
    if k == "wish":
        if not _has_not_insist(ev.get("span")):
            return SF9.retarget_event_surface(ev)                 # 求めていない表現がなければ、surface9 の結果をそのまま返す
        return _retarget(ev, surface_from_text10(ev.get("span")), "surface10.surface_from_text10")
    if k in ("withdrawal", "not_required"):
        return _retarget(ev, surface_words(ev.get("span")), "surface10.surface_words")
    return ev, None


def _has_not_insist(span):
    span = span or ""
    return any(RX_NOT_INSIST.match(span[m.end():]) for rx in SF9.RX_SURFACE.values() for m in rx.finditer(span))


class _Shim:
    """interpret10 が参照する surface9 の名前のうち、付け替えの関数だけを拡張版に替えた見かけのモジュール。"""

    def __init__(self):
        self.retarget_event_surface = retarget_event

    def __getattr__(self, name):
        return getattr(SF9, name)


@contextlib.contextmanager
def extended_retarget(interpret10_module):
    """診断の中だけで、interpret10 の地表の付け替えを拡張版（retarget_event）に一時的に替える。コアのファイルは変えない。抜ける時に必ず元へ戻す。"""
    old = interpret10_module.SF9
    interpret10_module.SF9 = _Shim()
    try:
        yield
    finally:
        interpret10_module.SF9 = old


# -------------------------------------------------------------------- 人工のイベント（取得経路 ④）
def surface_event(person, utterance_id, base_proposal_id, item, scope=None, kind="wish", direction="+", level=None, span=None):
    """地表別の項目の人工のイベント。kind: wish／withdrawal／level_goal。run_support10 の artificial_events に渡す（取得経路 ④ として別に記録される）。"""
    if item not in SF9.SURFACE_ITEMS:
        raise ValueError(item)
    e = {"kind": kind, "span": span or f"（人工のイベント）{SF9.ITEM_LABELS[item]}", "person": person, "utterance_id": utterance_id, "base_proposal_id": base_proposal_id, "rule": "artificial",
         "extractor": "pw-v10-surface-artificial", "target": {"item": item, "scope": copy.deepcopy(scope)}, "acquired_by": R3}
    if kind == "wish":
        e.update(valid={"scope": "persistent", "from_proposal": base_proposal_id}, direction=direction, change_marker=False, evaluability={"category": 2 if scope else 1, "reason": f"地表別の項目 {item}（開発版の評価）"})
    elif kind == "withdrawal":
        e.update(valid={"scope": "persistent", "from_proposal": base_proposal_id}, change_marker=True)
    elif kind == "level_goal":
        e.update(valid={"scope": "persistent", "from_proposal": base_proposal_id}, level=dict({"bound": "min", "unit": "m2", "source": "artificial"}, **(level or {})),
                 not_inferred=["sufficiency（追加の利益の上限）", "importance（重要度）"])
    else:
        raise ValueError(kind)
    return e


# -------------------------------------------------------------------- 基準案からの変化の区分
CHANGE_CLASSES = ("双方の改善", "片方の改善と他方の維持", "一方の改善と他方の悪化", "双方の維持", "片方の悪化と他方の維持", "双方の悪化")


def classify_change(d_a, d_b, eps=1e-9):
    """2 人の推定効用の、基準案からの変化 (d_a, d_b) の区分。"""
    up = sum(1 for d in (d_a, d_b) if d > eps)
    down = sum(1 for d in (d_a, d_b) if d < -eps)
    if up == 2:
        return "双方の改善"
    if up == 1 and down == 0:
        return "片方の改善と他方の維持"
    if up == 1 and down == 1:
        return "一方の改善と他方の悪化"
    if up == 0 and down == 0:
        return "双方の維持"
    if down == 1:
        return "片方の悪化と他方の維持"
    return "双方の悪化"
