"""配置の内容の鍵（pw-keys-v14、開発版・未採用）。支援側（適用・提示・実行処理）と評価側（evaluate14）が同じ定義を使うための中立のモジュール。
支援側は評価側のモジュール（evaluate14）を読み込まない。
"""
import hashlib
import json

from ..consensus_w import scene_w as SW


def state_key(state):
    """配置の内容の鍵（物体 ID を含む）。同じ物理配置でも物体の ID（＝由来の判定の材料）が違えば別の鍵になる。"""
    d = state.to_json() if isinstance(state, SW.State) else state
    objs = sorted(({k: (round(v, 6) if isinstance(v, float) else v) for k, v in o.items()} for o in d["objects"]), key=lambda o: o["id"])
    regs = sorted(d["regions"], key=lambda r: r["id"])
    return hashlib.sha256(json.dumps({"o": objs, "r": regs}, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:24]
