"""選択した候補の適用（pw-apply-v19、開発版・未採用）。apply14 の検査は全て残し、基準状態の同一性の検査を足す。

v18 で分かったこと（H_dev・CS1・第 1・2 巡）: 候補集合を広げた設定（CS1）では、候補の列挙は「提示済みの基準案に、候補集合の spec の形の候補（regions[].variants）を
持たせた写し」（surface10.rebase_state。config12.ScheduledEnv の候補の提供者が内部で作る）から行う。一方 pipeline14〜18 の適用は、提示済みの基準案そのもの
（CS0 で作られた案なら CS0 の形の候補を持つ）に対して行っていた。配置の内容の鍵（keys14.state_key）は領域の variants の一覧を含むので、同じ物理配置・同じ物体 ID でも
鍵が合わず、apply14 が state_mismatch で止めた（検査は正しく働いた。列挙と適用の基準状態の不一致が原因）。

ここでは:
  1. 候補の env_key が今の環境の鍵と違えば適用しない（stale_env。v14 と同じ）
  2. 列挙時の基準状態（enum_base）が渡された時は、提示済みの基準案と「形の候補を除いた配置の鍵」（layout_key19: 物体・ID・領域の現在の形）が同じことを確かめる。違えば適用しない（enum_base_layout_mismatch）
  3. 列挙時の基準状態が持つ形の候補が、今の環境（scene.spec）の形の候補と同じことを確かめる。違えば適用しない（enum_base_variants_mismatch）
  4. 列挙時と同じ基準状態に apply13 で組合せとして適用する（v14 と同じ。一部だけの適用をしない）
  5. 適用後の配置の内容の鍵（keys14.state_key。variants を含む v14 と同じ定義）が、採点した候補の配置の鍵と一致する時だけ次案にする（state_mismatch。v14 と同じで、弱めていない）
enum_base がない時は v14 と同じ動作（提示済みの基準案に適用し、5 の検査で止まり得る）。失敗した時は None を返し、理由と両方の基準状態の鍵を記録する（基準案を次案にしない）。
"""
import hashlib
import json

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w13 import permissions13 as P13
from ..consensus_w13 import registry13 as R13
from ..consensus_w14.keys14 import state_key
from . import APPLY19_VERSION


def _state(x):
    return x if isinstance(x, SW.State) else SW.State.from_json(x)


def layout_key19(state):
    """形の候補（regions[].variants＝候補集合に属する注記）を除いた配置の鍵。物体（ID を含む）と、領域の現在の形・現在の variant 名は含む。"""
    d = _state(state).to_json()
    objs = sorted(({k: (round(v, 6) if isinstance(v, float) else v) for k, v in o.items()} for o in d["objects"]), key=lambda o: o["id"])
    regs = sorted(({k: v for k, v in r.items() if k != "variants"} for r in d["regions"]), key=lambda r: r["id"])
    return hashlib.sha256(json.dumps({"o": objs, "r": regs}, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:24]


def variants_sig19(regions):
    """領域ごとの形の候補の署名（数とハッシュ）。regions は配置の領域の一覧か、spec の initial.regions。"""
    out = {}
    for r in regions:
        v = r.get("variants")
        if v:
            out[r["id"]] = {"n": len(v), "sig": hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]}
    return out


def base_info19(scene, presented, enum_base):
    p = _state(presented)
    info = {"presented_state_key": state_key(p), "presented_layout_key": layout_key19(p), "presented_variants": variants_sig19(p.to_json()["regions"]),
            "env_variants": variants_sig19(scene.spec["initial"]["regions"]), "env_key": R13.env_key13(scene.spec)}
    if enum_base is not None:
        e = _state(enum_base)
        info.update(enum_state_key=state_key(e), enum_layout_key=layout_key19(e), enum_variants=variants_sig19(e.to_json()["regions"]), rebased=state_key(e) != state_key(p))
    return info


def apply_chosen19(scene, base_state, cand, history_states=(), named=(), enum_base=None):
    st_p = _state(base_state)
    ek = R13.env_key13(scene.spec)
    base = base_info19(scene, st_p, enum_base)
    if cand.get("env_key") is not None and cand["env_key"] != ek:
        return None, [], {"ok": False, "reason": "stale_env", "cand_env_key": cand.get("env_key"), "env_key": ek, "base": base, "version": APPLY19_VERSION}
    st0 = st_p
    if enum_base is not None:
        st0 = _state(enum_base)
        if base["enum_layout_key"] != base["presented_layout_key"]:
            return None, [], {"ok": False, "reason": "enum_base_layout_mismatch", "base": base, "version": APPLY19_VERSION,
                              "note": "候補の列挙に使った基準状態と、提示済みの基準案の配置（物体・ID・領域の現在の形）が違う"}
        if base["enum_variants"] != base["env_variants"]:
            return None, [], {"ok": False, "reason": "enum_base_variants_mismatch", "base": base, "version": APPLY19_VERSION,
                              "note": "候補の列挙に使った基準状態の形の候補が、今の環境（候補集合の spec）の形の候補と違う"}
    led = P13.IdLedger.from_history(scene.spec, list(history_states) + [st_p])
    res = P13.apply13(scene, st0, cand["ops"], named, led, check_geometry=True)
    if not res["ok"]:
        return None, [{"op": o, "result": "rejected", "reason": res["failure"]} for o in cand["ops"]], {"ok": False, "reason": res["failure"], "stage": res["stage"], "detail": res["detail"], "base": base, "version": APPLY19_VERSION}
    k_app = state_key(res["state"])
    k_cand = state_key(SW.State.from_json(cand["state"])) if cand.get("state") is not None else None
    if k_cand is not None and k_app != k_cand:
        return None, [{"op": o, "result": "rejected", "reason": "state_mismatch"} for o in cand["ops"]], {"ok": False, "reason": "state_mismatch", "state_key_applied": k_app, "state_key_candidate": k_cand,
                                                                                                         "layout_key_applied": layout_key19(res["state"]), "layout_key_candidate": layout_key19(cand["state"]), "base": base, "version": APPLY19_VERSION}
    return res["state"], [{"op": o, "result": "applied"} for o in res["ops"]], {"ok": True, "state_key": k_app, "layout_key": layout_key19(res["state"]), "physical_key": CA.physical_key(res["state"]), "env_key": ek,
                                                                                 "state_key_candidate": k_cand, "base": base, "apply_base": "enum_base" if enum_base is not None else "presented", "version": APPLY19_VERSION}
