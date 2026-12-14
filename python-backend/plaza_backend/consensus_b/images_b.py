"""P への画像提示の開発版（p-image-input-dev-v0、v2.5-dev、2026-12-08）。開発専用・未採用・未送信。

- 俯瞰図: ステップ1の統制図（spatial.render.render_diagram、文字なし）。関係抽出はこの俯瞰図から確認済みの経路
  （extract → grounded_from_observation → build_relations）で行う。斜め画像からは抽出しない。
- 固定斜め画像: 同じ場面（同じ物体の配置）を、固定したカメラ（位置・注視点・画角・解像度を CAMERA_DEV に記録）から
  単純な透視投影と画家のアルゴリズム（奥から描く・裏面を描かない）で描く。Unity 本体は使わない。全物体の写り込み
  （画面内・遮られずに見える画素）を物体 ID の塗り分け画像で数える。
- 要求本文: 凍結版の build_chat_request（consensus_pub.llm_io）で作った本文の user を、[凍結版の JSON 文字列, 画像ごとの説明文,
  画像（data URL）] の部品列へ置き換える。凍結版 LLMRoleAdapter.call の送信・記録・再試行の流れはそのまま使い、本文の組み立て
  だけを ImageRoleAdapter.call の間だけ差し替える（roles モジュールの名前を一時的に置き換え、終わったら必ず戻す。単一スレッド前提の
  開発用の仕組み）。system の指示文（P の凍結版プロンプト）は変えない。
- 境界（U10）: P へは本人の理想画像（本人だけ）と現在の公開配置の画像（初期は初期配置、その後は現在の案）だけを付ける。
  他者の理想・評価側の判定・照合・証拠配置は付けない。I・G（支援側）の本文には画像を付けない。
- 主張の範囲: 『正しい画像を本文へ渡せる』まで。P が画像を正しく理解したかは未検証。画像採点の LLM は作らない。
"""
import base64
import copy
import hashlib
import io
import json
import math

import numpy as np
from PIL import Image, ImageDraw

from ..consensus_pub import llm_io as IO
from ..consensus_pub import roles as ROLES
from ..spatial import render as RD
from ..spatial.spec import PALETTE
from . import IMAGE_DEV_VERSION

CAMERA_DEV = {"camera_version": "oblique-camera-dev-v0", "position_m": [10.0, 15.0, -10.0], "target_m": [10.0, 0.0, 5.5],
              "hfov_deg": 60.0, "size_px": [1280, 720], "projection": "pinhole perspective; world x=east, y=up, z=north",
              "draw": "painter's algorithm (objects far-to-near by footprint centre, faces far-to-near within an object, front band last), back faces culled; tree as 1.0 m octagonal column (5.0 m), "
                      "bench as box (2.0 x 0.8 x 1.0 m) with a blue band on the front face (local +z), ground grid 1 m",
              "visibility_rule": "every object: all projected vertices inside the frame with positive depth, and visible pixels "
                                 ">= max(150, 0.25 x pixels when drawn alone)"}
IMAGE_DETAIL_DEV = "high"
SHADE = {"top": 1.0, "side_a": 0.78, "side_b": 0.62}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ------------------------------------------------------------------ 固定斜め画像
def _cam(camera):
    C = np.array(camera["position_m"], float)
    T = np.array(camera["target_m"], float)
    f = T - C
    f /= np.linalg.norm(f)
    up = np.array([0.0, 1.0, 0.0])
    r = np.cross(up, f)
    r /= np.linalg.norm(r)
    u = np.cross(f, r)
    W, H = camera["size_px"]
    foc = (W / 2.0) / math.tan(math.radians(camera["hfov_deg"]) / 2.0)
    return C, f, r, u, foc, W, H


def _project(P, cam):
    C, f, r, u, foc, W, H = cam
    d = np.asarray(P, float) - C
    X, Y, Z = d @ r, d @ u, d @ f
    return (W / 2.0 + foc * X / Z, H / 2.0 - foc * Y / Z, Z)


def _shade(col, k):
    return tuple(int(round(c * k)) for c in col)


def _box_faces(cx, cz, yaw, hx, hz, h, col, oid, front=False):
    """世界座標の箱（底面 footprint・高さ h）の面。yaw は geom.footprint と同じ規約（local +z が前）。"""
    rad = math.radians(yaw)
    c, s = math.cos(rad), math.sin(rad)

    def w(lx, lz, y):
        return (cx + lx * c + lz * s, y, cz - lx * s + lz * c)
    base = [(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)]
    faces = [{"pts": [w(lx, lz, h) for lx, lz in base], "col": col, "k": SHADE["top"], "oid": oid, "n": (0.0, 1.0, 0.0)}]
    for i in range(4):
        a, b = base[i], base[(i + 1) % 4]
        pts = [w(a[0], a[1], 0.0), w(b[0], b[1], 0.0), w(b[0], b[1], h), w(a[0], a[1], h)]
        mx, mz = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        n = (mx * c + mz * s, 0.0, -mx * s + mz * c)
        nn = math.hypot(n[0], n[2]) or 1.0
        faces.append({"pts": pts, "col": col, "k": SHADE["side_a"] if i % 2 == 0 else SHADE["side_b"], "oid": oid,
                      "n": (n[0] / nn, 0.0, n[2] / nn)})
    if front:       # 前面（local +z）の帯: 上端から 0.25h
        y0 = 0.75 * h
        pts = [w(hx, hz + 1e-3, y0), w(-hx, hz + 1e-3, y0), w(-hx, hz + 1e-3, h), w(hx, hz + 1e-3, h)]
        n = (s, 0.0, c)
        faces.append({"pts": pts, "col": PALETTE["front"], "k": 1.0, "oid": oid, "n": n, "overlay": True})
        tb = [w(-hx, hz - 0.2, h + 1e-3), w(hx, hz - 0.2, h + 1e-3), w(hx, hz, h + 1e-3), w(-hx, hz, h + 1e-3)]
        faces.append({"pts": tb, "col": PALETTE["front"], "k": 1.0, "oid": oid, "n": (0.0, 1.0, 0.0), "overlay": True})
    return faces


def _tree_faces(x, z, r, h, oid, n_side=8):
    faces = []
    ring = [(x + r * math.cos(2 * math.pi * k / n_side), z + r * math.sin(2 * math.pi * k / n_side)) for k in range(n_side)]
    faces.append({"pts": [(a, h, b) for a, b in ring], "col": PALETTE["tree"], "k": 1.0, "oid": oid, "n": (0.0, 1.0, 0.0)})
    for k in range(n_side):
        a, b = ring[k], ring[(k + 1) % n_side]
        mx, mz = (a[0] + b[0]) / 2 - x, (a[1] + b[1]) / 2 - z
        nn = math.hypot(mx, mz)
        faces.append({"pts": [(a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (b[0], h, b[1]), (a[0], h, a[1])], "col": PALETTE["tree"],
                      "k": 0.62 + 0.3 * (0.5 + 0.5 * math.cos(2 * math.pi * k / n_side)), "oid": oid, "n": (mx / nn, 0.0, mz / nn)})
    return faces


def _object_faces(o, spec):
    dims = spec["types"][o["type"]]["dims_m"]
    if o["type"] == "tree":
        fs = _tree_faces(o["x"], o["z"], dims["x"] / 2.0, dims["y"], o["id"])
    else:
        fs = _box_faces(o["x"], o["z"], o.get("yaw_deg") or 0.0, dims["x"] / 2.0, dims["z"] / 2.0, dims["y"], PALETTE[o["type"]], o["id"],
                        front=o.get("draw_front", True))
    for fc in fs:
        fc["foot"] = (o["x"], 0.0, o["z"])
    return fs


def _visible_faces(faces, cam):
    C = cam[0]
    out = []
    for fc in faces:
        P = np.array(fc["pts"], float)
        ctr = P.mean(0)
        if np.dot(np.array(fc["n"]), C - ctr) <= 0:
            continue
        uv = [_project(p, cam) for p in fc["pts"]]
        if any(z <= 0 for _, _, z in uv):
            continue
        depth = float(np.linalg.norm(ctr - C))
        out.append(dict(fc, uv=[(a, b) for a, b, _ in uv], depth=depth, zs=[z for _, _, z in uv],
                        obj_depth=float(np.linalg.norm(np.array(fc["foot"], float) - C))))
    return out


def _draw(faces, cam, spec, mask_ids=None, ground=True):
    C, f, r, u, foc, W, H = cam
    img = Image.new("RGB" if mask_ids is None else "I", (W, H), (250, 250, 250) if mask_ids is None else 0)
    d = ImageDraw.Draw(img)
    pw, ph = spec["plaza"]["width_m"], spec["plaza"]["depth_m"]
    if ground:
        g = [_project(p, cam) for p in ((0, 0, 0), (pw, 0, 0), (pw, 0, ph), (0, 0, ph))]
        d.polygon([(a, b) for a, b, _ in g], fill=PALETTE["ground"] if mask_ids is None else 0)
        if mask_ids is None:
            for i in range(1, int(pw)):
                a, b = _project((i, 0, 0), cam), _project((i, 0, ph), cam)
                d.line([(a[0], a[1]), (b[0], b[1])], fill=PALETTE["grid"], width=1)
            for j in range(1, int(ph)):
                a, b = _project((0, 0, j), cam), _project((pw, 0, j), cam)
                d.line([(a[0], a[1]), (b[0], b[1])], fill=PALETTE["grid"], width=1)
            edge = [_project(p, cam) for p in ((0, 0, 0), (pw, 0, 0), (pw, 0, ph), (0, 0, ph), (0, 0, 0))]
            d.line([(a, b) for a, b, _ in edge], fill=PALETTE["boundary"], width=3)
    # 物体ごとに奥から描き（足元の中心と視点の距離）、物体の中では面を奥から、最後に前面の帯（overlay）を描く
    for fc in sorted(faces, key=lambda fc: (-fc["obj_depth"], 1 if fc.get("overlay") else 0, -fc["depth"])):
        if mask_ids is None:
            d.polygon(fc["uv"], fill=_shade(fc["col"], fc["k"]), outline=PALETTE["outline"])
        else:
            d.polygon(fc["uv"], fill=mask_ids[fc["oid"]])
    return img


def render_oblique(objects, spec, out_path=None, camera=None):
    """objects: [{id,type,x,z,yaw_deg,draw_front}]（固定物を含む全物体）。戻り値: (画像, 写り込みの記録)。"""
    camera = camera or CAMERA_DEV
    cam = _cam(camera)
    W, H = camera["size_px"]
    faces = []
    for o in objects:
        faces += _object_faces(o, spec)
    vis_faces = _visible_faces(faces, cam)
    img = _draw(vis_faces, cam, spec)
    ids = {o["id"]: k + 1 for k, o in enumerate(objects)}
    mask = np.asarray(_draw(vis_faces, cam, spec, mask_ids=ids))
    rows = []
    for o in objects:
        allv = [_project(p, cam) for fc in _object_faces(o, spec) for p in fc["pts"]]
        inside = all(0 <= a < W and 0 <= b < H and z > 0 for a, b, z in allv)
        alone = np.asarray(_draw(_visible_faces(_object_faces(o, spec), cam), cam, spec, mask_ids=ids, ground=False))
        n_alone = int((alone == ids[o["id"]]).sum())
        n_vis = int((mask == ids[o["id"]]).sum())
        need = max(150, int(math.ceil(0.25 * n_alone)))
        rows.append({"id": o["id"], "type": o["type"], "in_frame": inside, "pixels_alone": n_alone, "pixels_visible": n_vis,
                     "visible_fraction": round(n_vis / n_alone, 4) if n_alone else None, "required_pixels": need,
                     "visible": inside and n_vis >= need})
    rec = {"view": "oblique", "camera": camera, "size_px": [W, H], "objects": rows, "all_visible": all(r["visible"] for r in rows)}
    if out_path:
        img.save(str(out_path), format="PNG", optimize=True)
    return img, rec


# ------------------------------------------------------------------ 画像の台帳（場面ごと）
class ImageRegistry:
    """画像の記録（所有者・公開／非公開・場面・案 ID・版・視点・ハッシュ・保存先）。本文の画像との照合に使う（評価側・支援側の記録）。"""

    def __init__(self, out_dir, spec, anchors, scene_id, views=("overhead", "oblique")):
        self.out_dir, self.spec, self.anchors, self.scene_id, self.views = out_dir, spec, anchors, scene_id, tuple(views)
        self.records = {}
        self.blobs = {}
        self.visibility = {}

    def _render(self, key, layout, view, path):
        objs = [dict(a, draw_front=True, yaw_deg=a.get("yaw_deg") or 0.0) for a in self.anchors] + \
               [dict(o, draw_front=True) for o in layout]
        if view == "overhead":
            img = RD.render_diagram(objs, self.spec, None)
            vis = {"view": "overhead", "note": "ステップ1の統制図（全体を正射影で描く）。抽出はこの画像から"}
        else:
            img, vis = render_oblique(objs, self.spec)
        b = png_bytes(img)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b)
        return b, vis, img.size

    def add(self, cls, owner, layout, version, proposal_id=None):
        """cls: private_ideal | public_layout。version: 'ideal' | 'initial' | 案 ID。"""
        out = []
        for view in self.views:
            ref = f"{'ideal-' + owner if cls == 'private_ideal' else 'pub-' + version}-{view}"
            if ref in self.records:
                out.append(self.records[ref])
                continue
            sub = "private" if cls == "private_ideal" else "public"
            path = self.out_dir / sub / f"{ref}.png"
            b, vis, size = self._render(ref, layout, view, path)
            h = sha256_bytes(b)
            rec = {"image_ref": ref, "class": cls, "owner": owner, "scene_id": self.scene_id, "proposal_id": proposal_id,
                   "layout_version": version, "view": view, "sha256": h, "bytes": len(b), "width_px": size[0], "height_px": size[1],
                   "path": str(path), "layout_digest": sha256_bytes(json.dumps(sorted(layout, key=lambda o: o["id"]), sort_keys=True).encode()),
                   "visibility_all": vis.get("all_visible") if view == "oblique" else True}
            self.records[ref] = rec
            self.blobs[h] = b
            self.visibility[ref] = vis
            out.append(rec)
        return out


# ------------------------------------------------------------------ 要求本文（画像つき）
def data_url(b):
    return "data:image/png;base64," + base64.b64encode(b).decode("ascii")


def build_chat_request_mm(model_cfg, system_prompt, compact_input, attachments, detail=IMAGE_DETAIL_DEV):
    """凍結版 build_chat_request の本文を作り、user を [JSON 文字列, (説明文, 画像)…] へ置き換える。他の欄（モデル・上限・形式・
    推論の設定）は凍結版のまま。attachments: [{"label", "bytes"}]。"""
    req = IO.build_chat_request(model_cfg, system_prompt, compact_input)
    parts = [{"type": "text", "text": req["messages"][1]["content"]}]
    for k, a in enumerate(attachments, 1):
        parts.append({"type": "text", "text": f"[画像{k}] {a['label']}"})
        parts.append({"type": "image_url", "image_url": {"url": data_url(a["bytes"]), "detail": detail}})
    req["messages"][1]["content"] = parts
    return req


class ImageRoleAdapter(ROLES.LLMRoleAdapter):
    """P 用。凍結版 LLMRoleAdapter.call をそのまま使い、本文の組み立てだけを画像つきへ差し替える（呼び出しの間だけ）。
    provider(role_input) → [{"label", "bytes", "meta"}]。添付の記録は attach_log へ（本文の照合用）。"""

    def __init__(self, *a, provider=None, detail=IMAGE_DETAIL_DEV, **kw):
        super().__init__(*a, **kw)
        self.provider, self.detail = provider, detail
        self.attach_log = []

    def call(self, role_input, meta=None):
        atts = self.provider(role_input) if self.provider else []
        self.attach_log.append({"call_no": self.calls + 1, "person": role_input.get("person_id"),
                                "attachments": [dict(a["meta"], label=a["label"]) for a in atts]})
        orig = ROLES.build_chat_request

        def builder(model_cfg, system_prompt, compact_input):
            return build_chat_request_mm(model_cfg, system_prompt, compact_input, atts, self.detail)
        ROLES.build_chat_request = builder
        try:
            return super().call(role_input, meta)
        finally:
            ROLES.build_chat_request = orig


def p_image_provider(registry, ideal_refs):
    """P の入力から添付を決める: 本人の理想画像（person_id で引く）＋現在の公開配置の画像（現在の案 ID。無ければ初期配置）。
    現在の案に配置が無いときは、直前の有効な配置（台帳の最新）を付け、その旨を説明文に書く（開発版の規則案）。"""
    last_valid = {"version": "initial", "proposal_id": None}

    def provider(role_input):
        p = role_input["person_id"]
        pub = role_input["public"]
        out = []
        for rec in ideal_refs[p]:
            out.append({"label": f"あなた（{p}）だけに見える理想の配置（{'真上から' if rec['view'] == 'overhead' else '固定した斜めの視点'}）",
                        "bytes": registry.blobs[rec["sha256"]], "meta": {k: rec[k] for k in ("image_ref", "class", "owner", "view",
                                                                                              "sha256", "layout_version", "proposal_id")}})
        cur = pub.get("current_proposal") or {}
        if cur.get("proposal_id") and cur.get("layout"):
            recs = registry.add("public_layout", None, cur["layout"], cur["proposal_id"], cur["proposal_id"])
            last_valid.update(version=cur["proposal_id"], proposal_id=cur["proposal_id"])
            what = f"現在の共有案 {cur['proposal_id']}"
        elif cur.get("proposal_id"):
            ver = last_valid["version"]
            recs = [registry.records[f"pub-{ver}-{v}"] for v in registry.views]
            what = f"案 {cur['proposal_id']} には配置が無いため、直前の有効な配置（{ver}）"
        else:
            recs = registry.add("public_layout", None, pub["scene_public"]["initial_layout"], "initial", None)
            what = "公開の初期配置"
        for rec in recs:
            out.append({"label": f"全員に同じ公開画像: {what}（{'真上から' if rec['view'] == 'overhead' else '固定した斜めの視点'}）",
                        "bytes": registry.blobs[rec["sha256"]], "meta": {k: rec[k] for k in ("image_ref", "class", "owner", "view",
                                                                                              "sha256", "layout_version", "proposal_id")}})
        return out
    return provider


def mm_to_text_request(request):
    """偽の応答器用: 画像つき本文の user を、先頭の JSON 文字列だけへ戻した写し（凍結版の偽応答器へ渡す）。"""
    r = copy.deepcopy(request)
    c = r["messages"][1]["content"]
    if isinstance(c, list):
        r["messages"][1]["content"] = next(p["text"] for p in c if p.get("type") == "text")
    return r


def inspect_body(body):
    """送信直前の本文を分解する: 先頭の JSON、説明文、画像（data URL を復号して sha256・PNG の寸法）。"""
    c = body["messages"][1]["content"]
    if not isinstance(c, list):
        return {"multimodal": False, "json": json.loads(c), "images": [], "labels": []}
    js, imgs, labels = None, [], []
    for k, p in enumerate(c):
        if p.get("type") == "text":
            if js is None:
                js = json.loads(p["text"])
            else:
                labels.append(p["text"])
        elif p.get("type") == "image_url":
            url = p["image_url"]["url"]
            head, b64 = url.split(",", 1)
            b = base64.b64decode(b64)
            im = Image.open(io.BytesIO(b))
            imgs.append({"part": k, "mime": head, "sha256": sha256_bytes(b), "bytes": len(b), "size": list(im.size),
                         "detail": p["image_url"].get("detail")})
    return {"multimodal": True, "json": js, "images": imgs, "labels": labels}


def redact_body(body):
    """保存用: data URL を sha256・バイト数へ置き換えた写し（画像本体は台帳の PNG として別に保存する）。"""
    r = copy.deepcopy(body)
    c = r["messages"][1]["content"]
    if isinstance(c, list):
        for p in c:
            if p.get("type") == "image_url":
                b = base64.b64decode(p["image_url"]["url"].split(",", 1)[1])
                p["image_url"]["url"] = f"data:image/png;base64,<omitted sha256={sha256_bytes(b)} bytes={len(b)}>"
    return r


def image_token_scenarios(w, h):
    """画像1枚の入力トークンの見込み（モデル別の公式が未確認のための幅。実測ではない）。
    tile-512: 長辺 2048・短辺 768 へ縮めた後の 512px タイル数×170＋85（公開資料にある一部モデルの式）。
    patch-32: 32px パッチ数（上限 1536）。low: 85。"""
    s = min(1.0, 2048.0 / max(w, h))
    w1, h1 = w * s, h * s
    s2 = min(1.0, 768.0 / min(w1, h1))
    w2, h2 = w1 * s2, h1 * s2
    tiles = math.ceil(w2 / 512) * math.ceil(h2 / 512)
    patches = min(1536, math.ceil(w / 32) * math.ceil(h / 32))
    return {"low_fixed": 85, "tile512_high": 85 + 170 * tiles, "patch32": patches, "note": "model-specific formula unconfirmed"}


VERSION = IMAGE_DEV_VERSION
