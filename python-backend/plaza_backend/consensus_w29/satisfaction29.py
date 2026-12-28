"""項目別の満足度の式（pw-satisfaction-v29、開発版・未採用）。値 n は 1 つでも配列でもよい。測れない値（nan）はそのまま nan を返す。

区別する量: 物理上限 N（環境で置ける・取れる最大）／評価尺度の上限 H（既存の固定線形尺度の分母）／本人の目標・十分量 q／基準案の量 a。
N が分からない式は None を返す（候補の最大値・尺度 H・現在量で代用しない）。
"""
import numpy as np


def _a(n):
    return np.asarray(n, dtype=float)


def rise(n, q):
    """数量目標・十分量に向かう増加: min(n/q,1)。q>0。"""
    if not q > 0:
        raise ValueError("増加の式に 0 以下の目標は入れない（ゼロの希望は上限 0 で扱う）")
    return np.minimum(_a(n) / float(q), 1.0)


def upper(n, q, N):
    """q 以下を望む: 1−min(1,max(0,n−q)/(N−q))。q≥N なら範囲内は全て 1。N 不明は None。"""
    if N is None:
        return None
    if q < 0:
        raise ValueError("上限の目標は 0 以上")
    n = _a(n)
    if q >= N:
        return np.where(np.isnan(n), np.nan, 1.0)
    return 1.0 - np.minimum(1.0, np.maximum(0.0, n - q) / (float(N) - q))


def exact(n, q, N):
    """ちょうど q を望む: 1−|n−q|/N。0≤q≤N、N>0。N 不明・N=0・q>N は None（理由は呼び出し側で残す）。"""
    if N is None or not N > 0 or not 0 <= q <= N:
        return None
    return 1.0 - np.abs(_a(n) - q) / float(N)


def less(n, N):
    """少ないほどよい: 1−n/N。N 不明・N=0 は None。"""
    if N is None or not N > 0:
        return None
    return 1.0 - _a(n) / float(N)


def linear(n, H):
    """既存の固定線形尺度 clip(n/H,0,1)。"""
    n = _a(n)
    if not H or H <= 0:
        return np.where(np.isnan(n), np.nan, 0.0)
    return np.clip(n / float(H), 0.0, 1.0)


def keep(n, a):
    """現在量の維持: min(n/a,1)。a>0。a=0 は評価しない（None）。"""
    return None if a is None or not a > 0 else rise(n, a)


def remain(n, a):
    """部分維持の代理: 1[n>0]。基準の量 a>0 の時だけ。十分性は表さない（1㎡ と 400㎡ を区別しない）。"""
    n = _a(n)
    return None if a is None or not a > 0 else np.where(np.isnan(n), np.nan, (n > 1e-9).astype(float))


def after_decrease(a, u):
    """「u 減らしたい」の操作後の量。u>a は矛盾として None。"""
    return None if u > a else a - u
