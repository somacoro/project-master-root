"""舗装の公開表示の案（pw-quantities-v25、開発版・未採用）。本人役への表示だけに、総面積と、一続きに使える面積の両方を出す。

v24 までの『舗装 0 ㎡』は、障害物を除いて幅 6 m 以上で一続きに使える最大の面積（公開の測定の surf_paved）だった。幅 3 m の通路は、塗られていてもこの測り方では必ず 0 になる。
ここでは測り方を変えず、表示に総面積を足し、それぞれ何の面積かを名前で示す。FH への数値の追加・支援側の満足度の変更はしない。
"""
from ..consensus_w import scene_w as SW
from . import QUANTITIES25_VERSION

ITEM_TOTAL, ITEM_USABLE = "surf_paved_total", "surf_paved"
LABELS = {ITEM_TOTAL: "舗装の合計", ITEM_USABLE: "うち物を除き幅6m以上で続く所"}


def paving25(measurer, state_json):
    """総面積・障害物（余白つき）を除いた面積・幅の条件で一続きの最大面積。どれも公開の地表の計算（surface9）の値。"""
    st = state_json if isinstance(state_json, SW.State) else SW.State.from_json(strip25(state_json))
    a = measurer._sm().area(st, ("paved",), None)
    return {"version": QUANTITIES25_VERSION, "total": a["raw_total"], "without_obstacles": a["free_total"], "usable_connected": a["usable"], "min_width_m": a["min_width_m"]}


def strip25(state_json):
    return dict(state_json, regions=[{k: v for k, v in r.items() if k != "variants"} for r in state_json["regions"]])


def quantities25(base_fn, measurer):
    """既存の公開の数量（base_fn）の、舗装の行だけを二つに分ける。ほかの行・並びは変えない。"""
    def f(state_json):
        out = {}
        for k, v in base_fn(state_json).items():
            if k == ITEM_USABLE:
                p = paving25(measurer, state_json)
                if abs(p["usable_connected"] - v["value"]) > 0.05 + 1e-9:
                    raise RuntimeError("舗装の一続きの面積が、既存の公開の数量と合わない")
                out[ITEM_TOTAL] = {"label": LABELS[ITEM_TOTAL], "value": round(p["total"], 1), "unit": "㎡"}
                out[ITEM_USABLE] = dict(v, label=LABELS[ITEM_USABLE])
            else:
                out[k] = v
        return out
    return f


def render25(render_fn):
    """図の下の行を、舗装の前で 2 行に分ける（1 行では右端で切れる）。値・名前は本人役の本文と同じ。"""
    def f(state_json, nid, quant=None):
        q = {k: dict(v, label="\n" + v["label"]) if k == ITEM_TOTAL else v for k, v in quant.items()} if quant and ITEM_TOTAL in quant else quant
        return dict(render_fn(state_json, nid, q), quantities_line=quant)
    return f


def caption_fit(png_path):
    """図の下の数量の行が、右端で切れず、上の文字と重ならずに描かれているか（画素で見る）。"""
    import numpy as np
    from PIL import Image
    with Image.open(png_path) as im:
        a = np.asarray(im.convert("L"))
    h, w = a.shape
    ink = (a[int(h * 0.90):] < 200)
    rows = ink.any(axis=1)
    blocks, start = [], None
    for y, r in enumerate(list(rows) + [False]):
        if r and start is None:
            start = y
        elif not r and start is not None:
            blocks.append((start, y))
            start = None
    cols = [int(np.where(ink[a_:b_].any(axis=0))[0].max()) for a_, b_ in blocks]
    return {"width_px": w, "lines": len(blocks), "right_margin_px": [w - 1 - c for c in cols], "fits": bool(blocks) and all(w - 1 - c >= 6 for c in cols), "bottom_margin_px": len(rows) - blocks[-1][1] if blocks else None}
