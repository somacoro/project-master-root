"""最終送信予定本文と予約額（pw-send-v24、開発版・未採用）。send23 は変えない。本文の文・画像は v23 と同じ。差は次の 2 点。

1. 処理区分: 要求に service_tier="default"（標準の処理・標準の料金）を明示する。明示しないと既定の auto になり、プロジェクトの設定しだいで Fast（2 倍の料金）になりうる。
   明示すると、応答に実際に使われた区分が入る（公式資料、2026-12-22 確認）。応答の区分が default でない・入っていない時は、設定の異常として止め、最も高い区分の倍率で留保する（transport24）
2. 画像の入力の上界: 1 枚 26,000 トークン（v23 は 6,000 の試算値）。
   gpt-6.2-sol は、公式資料の画像の換算表（パッチの倍率・タイル）にない。そこで、公式資料にある全ての換算規則を、実際に送る画像の大きさ（819×819・detail=high）に当てた値の最大を使う。
     パッチ式: 32px のパッチが 26×26＝676（どの detail・上限でも拡大されない）。表の倍率の最大 2.46 で 1,663
     タイル式: 短辺を 768 に縮小して 512px のタイルが 4 枚。最大は gpt-4o-mini の 2,833＋4×5,667＝25,501
   26,000 は、パッチ式なら倍率 38 までを含む。上界は画像の大きさに依存するので、パッチ数が 676 を超える画像は送らない（安全な予約額が確保できないとして止める）
文の部分の上界（UTF-8 のバイト数＋メッセージごと 16＋1 送信 64）と単価（入力 2.75・出力 11.00 米ドル/100 万）は v23 と同じ。標準の処理・272K トークン以下・30 分のキャッシュ書込み（2.50）・地域加算 10% のどれが当たっても、精算額は実額以上になる。
"""
import copy
import json
import math

from ..consensus_w19 import runner19 as RN19
from ..consensus_w23 import boundary23 as BD
from ..consensus_w23 import send23 as SD23

IMAGE_TOKENS24, IMAGE_PATCHES24 = 26000, 676
SERVICE_TIER24 = "default"
TIER_WORST_MULTIPLIER24 = 3.0                                     # Ultrafast（標準の 3 倍。公式の料金表）
PRICE24 = dict(SD23.PRICE23)
PRICE_STANDARD24, LONG_CONTEXT24 = dict(SD23.PRICE_STANDARD23), SD23.LONG_CONTEXT
scan_final24, usage_problem24, cost_estimate24 = SD23.scan_final23, SD23.usage_problem23, SD23.cost_estimate23


def patches24(size):
    w, h = size
    return math.ceil(w / 32) * math.ceil(h / 32)


def image_bound_table24(size):
    """公式資料の換算規則を、この大きさの画像（detail=high）に当てた値（トークン）。根拠の記録用。"""
    w, h = size
    p = patches24(size)
    s = min(1.0, 2048 / max(w, h))
    w2, h2 = w * s, h * s
    s2 = min(1.0, 768 / min(w2, h2))
    tiles = math.ceil(w2 * s2 / 512) * math.ceil(h2 * s2 / 512)
    patch = {f"patch×{m}": math.ceil(p * m) for m in (1.0, 1.2, 1.5, 1.62, 1.72, 2.46)}
    tile = {f"tile {b}+{t}×n（{n}）": b + t * tiles for b, t, n in ((85, 170, "gpt-4o など"), (2833, 5667, "gpt-4o-mini"), (75, 150, "o1 など"), (70, 140, "gpt-5 など"))}
    return {"size": list(size), "patches": p, "tiles": tiles, "tokens": {**patch, **tile}, "max": max(list(patch.values()) + list(tile.values()))}


def build_request24(role, body, **kw):
    fr = SD23.SD22.build_request22(role, body, **kw)
    tier = ((kw.get("model_cfg") or {}).get(role) or {}).get("service_tier") or SERVICE_TIER24
    req = dict(fr["request"], service_tier=tier)
    log_req = copy.deepcopy({k: v for k, v in req.items() if k != "messages"})
    log_req["messages"] = copy.deepcopy(req["messages"]) if not fr.get("n_images") else _placeholder(req["messages"], fr["images"])
    n = int(fr.get("n_images") or 0)
    ptc = [patches24(i["size"]) for i in fr.get("images") or []]
    return dict(fr, request=req, final_sha=RN19.sha19(req), log_sha=RN19.sha19(log_req), request_bytes=len(json.dumps(req, ensure_ascii=False).encode("utf-8")), service_tier=tier, input_tokens_bound=fr["input_tokens_bound"] + (IMAGE_TOKENS24 - RN19.IMAGE_TOKENS19) * n,
                input_tokens_bound_v22=fr["input_tokens_bound"], image_patches=ptc, image_bound_ok=all(p <= IMAGE_PATCHES24 for p in ptc))


def _placeholder(messages, images):
    ms = copy.deepcopy(messages)
    parts = [p for m in ms if isinstance(m["content"], list) for p in m["content"] if p.get("type") == "image_url"]
    for p, i in zip(parts, images):
        p["image_url"]["url"] = f"data:image/png;base64,<image sha256={i['sha256']}>"
    return ms


def tier_problem24(expected, got):
    """応答の処理区分が、要求した区分と違う・分からない。"""
    if got == expected:
        return None
    return "service_tier_missing" if got is None else f"service_tier_differs:{str(got)[:24]}"
