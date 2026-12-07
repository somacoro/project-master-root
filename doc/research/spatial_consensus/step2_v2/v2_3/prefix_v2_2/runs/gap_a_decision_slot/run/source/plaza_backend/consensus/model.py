"""共有の場面（shared-scene-v1）と、人物ごとの理想図の ID を共有 ID へ対応させる規則（obj-corr-v1）。

対応規則（obj-corr-v1）:
1. 固定アンカー（公開位置の樹木等）と名前付きの可動物体（在庫で count==1 かつ ids を持つ。例: 露店 S1）は、
   どの人物の理想図でも公開 ID が同じ意味を持つ。希望では {"kind":"object","id":"T1"} として共有 ID を直接参照する。
2. 交換可能な同種物体（ベンチ）は、理想図の ID（例: 画像の bench#2）が人物ごとに別の物を指す。
   - 画像由来の候補は「その人物の理想図のベンチ k」＝人物別のスロット "A:img:bench#2" を参照する。
     同じ人物の画像スロットどうしは別のベンチ（単射）として一括で共有ベンチへ対応させる。
   - 発話の「ベンチ1台」「ベンチ2台」は、その希望の中だけの存在量化のスロット（"A:w003:s1"）で、他の希望のスロットとは独立。
   - 共有案を見て「このベンチ」と選んだ場合だけ、共有 ID（例: bench#3）を直接参照する。
   スロットの共有 ID への対応は、共有案ごとに「その人物の不満が最小になる単射」を選ぶ（評価と生成で同じ規則）。
3. 他人のスロットを参照する希望・条件は作れない（所有者検証）。
"""
import copy

from . import CORR_VERSION, MODEL_VERSION

TYPE_JA = {"tree": "木", "bench": "ベンチ", "stall": "露店"}


class SharedScene:
    def __init__(self, spec, initial_layout, anchor_names=None):
        """spec: 公開条件（diagram-spec-v1）。initial_layout: 共有 ID の可動物体 [{id,type,x,z,yaw_deg}]。"""
        self.version = MODEL_VERSION
        self.corr_version = CORR_VERSION
        self.spec = spec
        self.anchors = {a["id"]: {"id": a["id"], "type": a["type"], "x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0}
                        for a in spec["fixed_anchors"]}
        self.named = set()
        for inv in spec["movable_inventory"]:
            if inv.get("ids") and inv["count"] == 1:
                self.named.update(inv["ids"])
        self.initial = {o["id"]: {"id": o["id"], "type": o["type"], "x": float(o["x"]), "z": float(o["z"]),
                                  "yaw": float(o.get("yaw_deg") or 0.0)} for o in initial_layout}
        self.movables = {i: o["type"] for i, o in self.initial.items()}
        self.groups = {}
        for i, t in sorted(self.movables.items()):
            if i not in self.named:
                self.groups.setdefault(t, []).append(i)
        self.points = {p["id"]: dict(p, kind="point") for p in spec["public_points"]}
        self.axes = {a["id"]: a for a in spec["public_axes"]}
        # 表示名（共有画面での呼び方）。木は公開 ID の番号、ベンチは共有 ID の番号。
        self.names = {}
        for i, a in self.anchors.items():
            self.names[i] = (anchor_names or {}).get(i) or f"{TYPE_JA.get(a['type'], a['type'])}{i.lstrip('T')}"
        for i, t in self.movables.items():
            if i in self.named:
                self.names[i] = f"{TYPE_JA.get(t, t)}{i}"
            else:
                self.names[i] = f"{TYPE_JA.get(t, t)}{i.split('#')[-1]}"

    def dims(self, t):
        return self.spec["types"][t]["dims_m"]

    def type_of(self, ref):
        if ref["kind"] == "object":
            if ref["id"] in self.anchors:
                return self.anchors[ref["id"]]["type"]
            return self.movables.get(ref["id"])
        if ref["kind"] == "slot":
            return ref.get("type")
        return None

    def validate_ref(self, ref, owner):
        """戻り値: None（有効）または問題の文字列。"""
        k = ref.get("kind")
        if k == "object":
            if ref.get("id") in self.anchors or ref.get("id") in self.movables:
                return None
            return f"unknown object {ref.get('id')}"
        if k == "point":
            p = self.points.get(ref.get("id"))
            if p is None or p["x"] != ref.get("x") or p["z"] != ref.get("z"):
                return f"unknown or altered public point {ref.get('id')}"
            return None
        if k == "slot":
            sid = ref.get("id") or ""
            if owner is None or not sid.startswith(f"{owner}:"):
                return f"slot {sid} does not belong to {owner}"
            if ref.get("type") not in self.groups:
                return f"slot {sid} has no interchangeable group of type {ref.get('type')}"
            return None
        return f"bad reference kind {k}"

    def obj(self, i):
        return {"kind": "object", "id": i}

    def point(self, i):
        p = self.points[i]
        return {"kind": "point", "id": i, "x": p["x"], "z": p["z"], "label": p.get("label", i)}

    def layout_lookup(self, layout):
        """layout: [{id,type,x,z,yaw_deg}] → P（アンカーを含む）。"""
        P = {i: {"x": a["x"], "z": a["z"], "yaw": a["yaw"]} for i, a in self.anchors.items()}
        for o in layout:
            P[o["id"]] = {"x": float(o["x"]), "z": float(o["z"]), "yaw": float(o.get("yaw_deg", o.get("yaw", 0.0)))}
        return P

    def initial_layout(self):
        return [{"id": i, "type": o["type"], "x": o["x"], "z": o["z"], "yaw_deg": o["yaw"]} for i, o in sorted(self.initial.items())]

    def describe(self):
        return {"model_version": self.version, "corr_version": self.corr_version,
                "anchors": sorted(self.anchors), "named_movables": sorted(self.named),
                "interchangeable_groups": copy.deepcopy(self.groups), "display_names": dict(self.names)}


def image_ref(owner, image_id_obj, scene):
    """理想図の ID → 参照（obj-corr-v1 の 1・2）。"""
    if image_id_obj in scene.anchors or image_id_obj in scene.named:
        return {"kind": "object", "id": image_id_obj}
    t = image_id_obj.split("#")[0]
    return {"kind": "slot", "id": f"{owner}:img:{image_id_obj}", "type": t}
