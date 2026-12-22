"""最終送信予定本文と予約額（v23、開発版・未採用）。本文の作り方は v22 と同じ（要求の中身は変えない）。変えるのは予約に使う入力の上界・単価と、由来の照合だけ。

入力の上界: 文の UTF-8 バイト数＋メッセージごと 16＋1 送信 64（バイト単位の符号化では 1 トークンは 1 バイト以上）＋画像 1 枚あたり IMAGE_TOKENS23。
  画像のトークンは、gpt-6.2-sol の換算表が公式資料にない（2026-12-22 確認）。同じ系列のモデルの表では detail=high の最大が 1 枚 3,000 で、v19〜v22 はこの値を使っていた。保証値ではないので 2 倍の 6,000 を予約に使い、実際の使用量が上界を超えたら停止する
単価（1 トークン）: 入力 2.75e-6（キャッシュ書込み 30 分 2.50 米ドル/100 万 × 地域加算 10%）、出力 11e-6（10.00 米ドル/100 万 × 10%）。標準の入力 2.00・キャッシュ読取り 0.10 より高いので、どの扱いでも精算額は実額以上になる
  （12 時間のキャッシュ書込みは既定でない。272K トークンを超える入力の単価は、上界が 272K 未満の本文だけを送るので当たらない）
"""
import hashlib
import json

from ..consensus_w19 import runner19 as RN19
from ..consensus_w22 import send22 as SD22
from . import boundary23 as BD

IMAGE_TOKENS23 = 6000
PRICE23 = {"in": 2.75e-6, "out": 11e-6}
PRICE_STANDARD23 = {"in": 2.0e-6, "cached_read": 0.1e-6, "cache_write_30m": 2.5e-6, "out": 10e-6}
LONG_CONTEXT = 272000


def build_request23(role, body, **kw):
    fr = SD22.build_request22(role, body, **kw)
    b = fr["input_tokens_bound"] + (IMAGE_TOKENS23 - RN19.IMAGE_TOKENS19) * int(fr.get("n_images") or 0)
    return dict(fr, input_tokens_bound=b, input_tokens_bound_v22=fr["input_tokens_bound"])


def scan_final23(fr, markers_by_owner, persons, role, self_person, log, cur_round, own_figure_sha=None, research_figure_shas=(), original_figure_shas=(), eval_markers=()):
    """v22 と同じ検査（本文の全体・評価側の識別値・方式の語・開発用の語・画像の持ち主）。人物の私的資料の目印の一致だけ、並びで由来を照合する。"""
    from ..consensus_w21 import send21 as SD21
    flat = [m for q, ms in markers_by_owner.items() for m in ms if not (role == "P" and q == self_person)]
    sc = SD21.scan_final21(fr, flat, role, own_figure_sha, research_figure_shas, original_figure_shas, eval_markers)
    raw = SD21._text_parts(fr, "all")
    pv = BD.split_hits23(markers_by_owner, persons, role, self_person, SD22.user_json22(fr), raw, log, cur_round) if sc["marker_hits"] else {"version": BD.BOUNDARY23_VERSION, "explained": [], "unexplained": []}
    un = [x["marker"] for x in pv["unexplained"]]
    ok = not un and not sc["eval_marker_hits"] and not sc["method_words"] and not sc["dev_words"] and not sc["images"]["problems"]
    return dict(sc, version=BD.BOUNDARY23_VERSION, ok=ok, marker_hits=un, n_marker_hits_raw=len(sc["marker_hits"]), provenance=pv)


def usage_problem23(u, text):
    """精算に必要な使用量の欠落・不整合。どれかがあれば、費用を 0 や一部だけで精算せず、課金不明として留保する。"""
    if not isinstance(u, dict) or not u:
        return "usage_missing"
    ok = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0  # noqa: E731
    pt, ct = u.get("prompt_tokens"), u.get("completion_tokens")
    if not ok(pt) or pt == 0:
        return "usage_partial:prompt_tokens"
    if not ok(ct):
        return "usage_partial:completion_tokens"
    if ct == 0 and text:
        return "usage_inconsistent:completion_tokens_zero_with_text"
    tt = u.get("total_tokens")
    if tt is not None and (not ok(tt) or tt != pt + ct):
        return "usage_inconsistent:total_tokens"
    return None


def cost_estimate23(u):
    """使用量と標準の単価からの推定（参考。精算・停止の判定には使わない）。キャッシュ読取りは分かる時だけ分ける。"""
    if not u:
        return None
    pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
    c = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    lo = (pt - c) * PRICE_STANDARD23["in"] + c * PRICE_STANDARD23["cached_read"] + ct * PRICE_STANDARD23["out"]
    hi = (pt - c) * PRICE_STANDARD23["cache_write_30m"] + c * PRICE_STANDARD23["cached_read"] + ct * PRICE_STANDARD23["out"]
    return {"standard_no_cache_write": round(lo, 8), "standard_all_uncached_as_cache_write": round(hi, 8)}


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)
