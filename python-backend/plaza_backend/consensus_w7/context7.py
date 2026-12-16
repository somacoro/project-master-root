"""公開の場面・設定・提示済みの案から、評価器と解釈の文脈を作る（v5 の pipeline5.build_context・ingest.public_context と同じ内容。fast の有無を選べる）。

fast=False は旧版のクラス（EnvScene・Evaluator3）をそのまま使う。fast=True は fast7 の派生クラスを使う（同じ値。照合は analysis/spatial_step2_pw_v7.py timing）。
"""
from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene
from ..consensus_w4.extract4 import Extractor4
from ..consensus_w5 import iprime3 as I3
from . import fast7 as F7


def build_context7(scene_public, settings_public, proposals=(), fast=True):
    cfg = settings_public
    cls = F7.FastEnvScene if fast else EnvScene
    scene = cls(scene_public)
    partial_info = None
    if cfg.get("lawn_partial"):
        spec2, partial_info = CG.partial_lawn_variants(scene_public, **cfg["lawn_partial"])
        scene = cls(spec2)
    norm = cfg.get("norm") or scene.normalization()
    ev = F7.fast_evaluator(scene, norm) if fast else S3.Evaluator3(scene, norm)
    state = scene.initial_state()
    f0 = scene.features(state)
    f0.pop("_masks", None)
    props = {"P000": {"cand_id": "P000", "state": state.to_json(), "features": f0, "physical_key": CA.physical_key(state)}}
    prev = {"P000": None}
    last = "P000"
    for g in proposals or []:
        gst = SW.State.from_json(g["state"])
        gf = scene.features(gst)
        gf.pop("_masks", None)
        props[g["proposal_id"]] = {"cand_id": g["proposal_id"], "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
        prev[g["proposal_id"]] = g.get("base_proposal_id") or last
        last = g["proposal_id"]
    X = Extractor4(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None,
                   prev_of=lambda pid: prev.get(pid), state_fn=lambda pid: props[pid]["state"] if pid in props else None)
    order = [g["proposal_id"] for g in proposals or []]
    latest = order[-1] if order else "P000"
    return {"scene": scene, "ev": ev, "norm": norm, "props": props, "prev": prev, "X": X, "partial_info": partial_info, "f0": f0, "initial_state": state,
            "vocab": I3.public_vocabulary(scene, ev.rv.scopes), "order": order, "latest": latest, "objects": I3.object_labels(props[latest]["state"]), "fast": bool(fast)}
