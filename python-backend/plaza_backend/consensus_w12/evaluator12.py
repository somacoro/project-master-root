"""新しい項目の値と満足度を足す評価器（pw-evaluator-v12、開発版・未採用）。既存の項目と地表別の項目は、包む前の評価器にそのまま渡す（値を変えない）。

項目（objects12 の測定量）と尺度（固定。研究者の設定）
  planted_trees       lo 0・hi 3（新植の上限本数）       seats_near_planted lo 0・hi 30（ベンチの上限 10 台 × 3 席）
  social_spots        lo 0・hi 3（机の上限）             social_seats       lo 0・hi 30
  table_count         lo 0・hi 3                          route_center・route_center_paved・route_connect_all・loop_clear  0 か 1
地表別の項目（surf_*）は、包む前の評価器が SurfaceEvaluator でなければ、ここで SurfaceModel から数える（尺度はイベント面積の上限。v10 と同じ）。
"""
from ..consensus_w import scene_w as SW
from ..consensus_w9 import surface9 as SF9
from . import objects12 as O12

EVALUATOR12_VERSION = "pw-evaluator-v12"
OBJECT_ITEMS = {"planted_trees": {"label": "新しく植えた木の本数", "hi": 3.0}, "seats_near_planted": {"label": "新しく植えた木の近くの座席", "hi": 30.0},
                "social_spots": {"label": "机とベンチによる交流の場の数", "hi": 3.0}, "social_seats": {"label": "交流の場の座席", "hi": 30.0}, "table_count": {"label": "机の数", "hi": 3.0},
                "shade_proxy_seats": {"label": "樹冠の近くの座席（日陰の代理）", "hi": 30.0},
                "route_center": {"label": "中央を通る動線（出入口 2 つ以上が中央とつながる）", "hi": 1.0}, "route_center_paved": {"label": "舗装の面だけで中央を通る動線", "hi": 1.0},
                "route_connect_all": {"label": "出入口の全ての組の接続", "hi": 1.0}, "loop_clear": {"label": "芝生の周回", "hi": 1.0}}
ROUTE_ITEMS = ("route_center", "route_center_paved", "route_connect_all", "loop_clear")


class Evaluator12:
    def __init__(self, base_ev, scene, surface_model=None):
        self._ev = base_ev
        self.scene12 = scene
        self.surface_model = surface_model
        self.object_norm = {k: {"lo": 0.0, "hi": v["hi"], "rule": "fixed (researcher setting)"} for k, v in OBJECT_ITEMS.items()}
        self._om, self._rt, self._st = {}, {}, {}

    def __getattr__(self, name):
        return getattr(self._ev, name)

    def _state(self, cand):
        k = cand.get("physical_key") or cand["cand_id"]
        if k not in self._st:
            self._st[k] = SW.State.from_json(cand["state"])
        return k, self._st[k]

    def measures(self, cand, scope=None):
        k, st = self._state(cand)
        lab = None if scope is None or scope.get("kind") in (None, "site") else (scope.get("label") if scope.get("kind") == "geographic" else "~unsupported")
        key = (k, lab)
        if key not in self._om:
            self._om[key] = None if lab == "~unsupported" else O12.object_measures(self.scene12, st, self._ev.rv.scopes, scope)
        return self._om[key]

    def route(self, cand):
        k, st = self._state(cand)
        if k not in self._rt:
            self._rt[k] = O12.routes(self.scene12, st, surface_model=self.surface_model)
        return self._rt[k]

    def value(self, cand, item, scope=None):
        if item in ROUTE_ITEMS:
            r = self.route(cand)
            v = {"route_center": r["route_center"], "route_center_paved": r.get("route_center_paved"), "route_connect_all": r["connect"]["all_connected"], "loop_clear": r["loop_clear"]}[item]
            return None if v is None else float(bool(v))
        if item in OBJECT_ITEMS:
            m = self.measures(cand, scope)
            return None if m is None else float(m[item])
        if item in SF9.SURFACE_ITEMS and not isinstance(self._ev, SF9.SurfaceEvaluator) and self.surface_model is not None:
            if scope is not None and scope.get("kind") not in (None, "site", "geographic"):     # 地表別の項目は、地理的範囲と全域だけで数える（SurfaceEvaluator と同じ）
                return None
            k, st = self._state(cand)
            lab = None if scope is None or scope.get("kind") in (None, "site") else scope["label"]
            a = self.surface_model.area(st, SF9.SURFACE_ITEMS[item], lab)
            return None if a is None else a["usable"]
        return self._ev.value(cand, item, scope)

    def s_of(self, v, item):
        if item in SF9.SURFACE_ITEMS and not isinstance(self._ev, SF9.SurfaceEvaluator):
            hi = float(self._ev.norm["event_area"]["hi"])                  # SurfaceEvaluator と同じ尺度（イベント面積の上限。固定）
            return float(min(1.0, max(0.0, v / hi))) if hi > 0 else 0.0
        if item in OBJECT_ITEMS:
            n = self.object_norm[item]
            return 0.0 if n["hi"] <= n["lo"] else float(min(1.0, max(0.0, (v - n["lo"]) / (n["hi"] - n["lo"]))))
        return self._ev.s_of(v, item)
