"""画像生成器（俯瞰の配置図）と、人が見るための復元・比較画像。

render_diagram は元配置（正解）JSONの物体を読む唯一の画像生成口。出力画像には文字・メタデータを入れない
（抽出器が画素以外から正解を得られないようにする）。人が読むラベル付き画像は別ファイルにする。
Unity の描画ではなく独立した2D俯瞰描画（座標・寸法・向きの定義は geom.py と既存 geometry.py に揃える）。
"""
import io

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import geom
from .spec import PALETTE, PLAZA_H, PLAZA_W


def _to_px(spec, ss):
    g = spec["image"]
    s, m = g["px_per_m"] * ss, g["margin_px"] * ss

    def f(x, z):
        return (m + x * s, m + (PLAZA_H - z) * s)
    return f


def _draw_base(d, spec, ss, grid=True):
    g = spec["image"]
    to = _to_px(spec, ss)
    x0, y0 = to(0, PLAZA_H)
    x1, y1 = to(PLAZA_W, 0)
    d.rectangle([x0, y0, x1, y1], fill=PALETTE["ground"])
    if grid:
        for i in range(1, int(PLAZA_W)):
            u, _ = to(i, 0)
            d.line([(u, y0), (u, y1)], fill=PALETTE["grid"], width=ss)
        for j in range(1, int(PLAZA_H)):
            _, v = to(0, j)
            d.line([(x0, v), (x1, v)], fill=PALETTE["grid"], width=ss)
    return to


def _draw_boundary(d, spec, ss):
    to = _to_px(spec, ss)
    w = 4 * ss                      # 境界線の幅 4px（辺の中心線上に描く）
    h = w / 2.0
    x0, y0 = to(0, PLAZA_H)
    x1, y1 = to(PLAZA_W, 0)
    for a, b in (((x0 - h, y0 - h), (x1 + h, y0 + h)), ((x0 - h, y1 - h), (x1 + h, y1 + h)),
                 ((x0 - h, y0 - h), (x0 + h, y1 + h)), ((x1 - h, y0 - h), (x1 + h, y1 + h))):
        d.rectangle([a[0], a[1], b[0] - 1, b[1] - 1], fill=PALETTE["boundary"])


def _draw_object(d, o, spec, ss, colors=None, outline_w=1.5, front=True):
    to = _to_px(spec, ss)
    t = o["type"]
    dims = spec["types"][t]["dims_m"]
    cols = colors or PALETTE
    if t == "tree":
        r = dims["x"] / 2.0
        u, v = to(o["x"], o["z"])
        rp = r * spec["image"]["px_per_m"] * ss
        d.ellipse([u - rp, v - rp, u + rp, v + rp], fill=cols["tree"])
        d.ellipse([u - rp, v - rp, u + rp, v + rp], outline=cols["outline"], width=max(1, int(round(outline_w * ss))))
        return
    poly = [to(x, z) for x, z in geom.footprint(o["x"], o["z"], o["yaw_deg"], dims)]
    d.polygon(poly, fill=cols[t])
    if front and o.get("draw_front", True):
        band = spec["legend"][t]["front_marker"]["band_m"]
        hx, hz = dims["x"] / 2.0, dims["z"] / 2.0
        loc = [(-hx, hz - band), (hx, hz - band), (hx, hz), (-hx, hz)]
        d.polygon([to(*geom.local_to_world(o["x"], o["z"], o["yaw_deg"], lx, lz)) for lx, lz in loc], fill=cols["front"])
    d.line(poly + [poly[0]], fill=cols["outline"], width=max(1, int(round(outline_w * ss))), joint="curve")


def _save_plain(img, path):
    """メタデータ（tEXt 等）を付けずに保存する。"""
    path = str(path)
    if path.lower().endswith((".jpg", ".jpeg")):
        img.save(path, format="JPEG", quality=95)
    else:
        img.save(path, format="PNG", optimize=True)


def degrade_image(img, seed, blur=0.7, noise_sigma=5.0, jpeg_quality=75):
    """劣化版（ぼかし・ノイズ・JPEG圧縮）。統制図の頑健性確認用で、自然画像の模擬ではない。"""
    img = img.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(img).astype(np.float32)
    rng = np.random.default_rng(seed)
    a = np.clip(a + rng.normal(0, noise_sigma, a.shape), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, format="JPEG", quality=jpeg_quality)
    buf.seek(0)
    out = Image.open(buf)
    out.load()
    return out.convert("RGB")


def render_diagram(objects, spec, out_path=None, degrade=None):
    """objects: [{id,type,x,z,yaw_deg,draw_front}]（正解を含む全物体）。抽出器への入力画像を作る。"""
    g = spec["image"]
    ss = 4
    W, H = g["width_px"], g["height_px"]
    img = Image.new("RGB", (W * ss, H * ss), PALETTE["margin"])
    d = ImageDraw.Draw(img)
    _draw_base(d, spec, ss)
    order = {"tree": 0, "stall": 1, "bench": 2}
    for o in sorted(objects, key=lambda o: order.get(o["type"], 9)):
        _draw_object(d, o, spec, ss)
    _draw_boundary(d, spec, ss)
    # 北の矢印（余白、広場の外）
    to = _to_px(spec, ss)
    u, v = to(PLAZA_W, PLAZA_H)
    ax, ay = u + 20 * ss, v + 10 * ss
    d.line([(ax, ay + 24 * ss), (ax, ay)], fill=(60, 60, 60), width=2 * ss)
    d.polygon([(ax - 5 * ss, ay + 8 * ss), (ax + 5 * ss, ay + 8 * ss), (ax, ay - 2 * ss)], fill=(60, 60, 60))
    img = img.resize((W, H), Image.Resampling.BOX)
    if degrade:
        img = degrade_image(img, **degrade)
    if out_path:
        _save_plain(img, out_path)
    return img


def _font(size=14):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def render_labeled(objects, spec, out_path, title=None, faint=None, links=None, notes=None):
    """人が見るための画像（ID・ラベル付き）。faint: 薄く重ねる別配置（例: 正解）、links: [(p, q)] の線。"""
    g = spec["image"]
    ss = 2
    W, H = g["width_px"], g["height_px"] + 40
    img = Image.new("RGB", (W * ss, H * ss), PALETTE["margin"])
    d = ImageDraw.Draw(img)
    _draw_base(d, spec, ss)
    if faint:
        fc = {k: tuple(int(255 - (255 - c) * 0.30) for c in v) for k, v in PALETTE.items()}
        fc["outline"] = (150, 150, 150)
        for o in faint:
            _draw_object(d, o, spec, ss, colors=fc, outline_w=1.0)
    order = {"tree": 0, "stall": 1, "bench": 2}
    for o in sorted(objects, key=lambda o: order.get(o["type"], 9)):
        _draw_object(d, o, spec, ss)
    _draw_boundary(d, spec, ss)
    to = _to_px(spec, ss)
    if links:
        for (x1, z1), (x2, z2) in links:
            d.line([to(x1, z1), to(x2, z2)], fill=(200, 0, 160), width=2 * ss)
    img = img.resize((W, H), Image.Resampling.BOX)
    d = ImageDraw.Draw(img)
    f = _font(14)
    to1 = _to_px(spec, 1)
    for o in objects:
        u, v = to1(o["x"], o["z"])
        lab = o.get("label") or o["id"]
        d.text((u + 6, v - 22), lab, fill=(10, 10, 10), font=f, stroke_width=2, stroke_fill=(255, 255, 255))
    if title:
        d.text((g["margin_px"], 8), title, fill=(10, 10, 10), font=_font(16))
    if notes:
        d.text((g["margin_px"], g["height_px"] - 6), notes, fill=(10, 10, 10), font=_font(13))
    img.save(str(out_path), format="PNG", optimize=True)
    return img


def side_by_side(paths, out_path, gap=12):
    ims = [Image.open(p).convert("RGB") for p in paths]
    h = max(i.height for i in ims)
    w = sum(i.width for i in ims) + gap * (len(ims) - 1)
    out = Image.new("RGB", (w, h), (255, 255, 255))
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + gap
    out.save(str(out_path), format="PNG", optimize=True)
    return out


def scale_down(path, out_path, factor=0.5):
    im = Image.open(path)
    im = im.resize((int(im.width * factor), int(im.height * factor)), Image.Resampling.LANCZOS)
    im.save(str(out_path), format="PNG", optimize=True)

