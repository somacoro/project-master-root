"""選択した候補の適用（pw-apply-v14、開発版・未採用）。

v13 の pipeline13 は選択の後、候補生成で使った permissions13.apply13 ではなく旧来の scene_w.apply_edits で編集を順に適用し、
一部の操作が不成立でもその配置を次案にしていた（applied_all を記録するだけ）。ここでは:
  1. 候補の env_key が今の環境の鍵と違えば適用しない（stale_env）
  2. 提示済みの全ての案から ID の台帳を作り直し、apply13 で組合せとして検証・適用する（一部だけの適用をしない）
  3. 適用後の配置の内容の鍵（keys14.state_key。評価側と同じ定義。物体 ID を含む）が、採点した候補の配置と一致する時だけ次案にする
失敗した時は None を返し、理由を記録する（基準案を次案にしない）。
"""
from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w13 import permissions13 as P13
from ..consensus_w13 import registry13 as R13
from .keys14 import state_key

APPLY14_VERSION = "pw-apply-v14"


def apply_chosen14(scene, base_state, cand, history_states=(), named=()):
    st0 = base_state if isinstance(base_state, SW.State) else SW.State.from_json(base_state)
    ek = R13.env_key13(scene.spec)
    if cand.get("env_key") is not None and cand["env_key"] != ek:
        return None, [], {"ok": False, "reason": "stale_env", "cand_env_key": cand.get("env_key"), "env_key": ek, "version": APPLY14_VERSION}
    led = P13.IdLedger.from_history(scene.spec, list(history_states) + [st0])
    res = P13.apply13(scene, st0, cand["ops"], named, led, check_geometry=True)
    if not res["ok"]:
        return None, [{"op": o, "result": "rejected", "reason": res["failure"]} for o in cand["ops"]], {"ok": False, "reason": res["failure"], "stage": res["stage"], "detail": res["detail"], "version": APPLY14_VERSION}
    k_app = state_key(res["state"])
    k_cand = state_key(SW.State.from_json(cand["state"])) if cand.get("state") is not None else None
    if k_cand is not None and k_app != k_cand:
        return None, [{"op": o, "result": "rejected", "reason": "state_mismatch"} for o in cand["ops"]], {"ok": False, "reason": "state_mismatch", "state_key_applied": k_app, "state_key_candidate": k_cand, "version": APPLY14_VERSION}
    return res["state"], [{"op": o, "result": "applied"} for o in res["ops"]], {"ok": True, "state_key": k_app, "physical_key": CA.physical_key(res["state"]), "env_key": ek, "version": APPLY14_VERSION}


def legacy_apply(scene, base_state, ops):
    """v13 の pipeline13 と同じ旧来の適用（照合用）。"""
    st0 = base_state if isinstance(base_state, SW.State) else SW.State.from_json(base_state)
    return SW.apply_edits(scene, st0, ops)
