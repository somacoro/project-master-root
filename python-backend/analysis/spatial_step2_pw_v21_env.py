"""pw-dev-v21 の共通の部品: 採用候補の公開環境（候補集合の定義を実行環境そのものにする）と、対話の設定。研究 API を使わない。

v20 までは、対話の実行環境（本人役・FH に見せる場面、FH の編集の検証、公開配置図の描画）は E13_base（CS0 の形の候補）のままで、B の候補集合だけを CS1・CS2 の定義から作っていた。
FH と B を同じ公開環境・同じ編集対象・同じ権限・同じ幾何条件で比べるために、v21 では公開環境そのものを候補集合の定義（CS2 なら舗装の形 49 を足した定義）から作る（env21）。
本人役・FH に見せる公開の場面の説明は、内部の環境の名前や模擬の語を含まない文にする（scene_description21）。
"""
import copy
import logging
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_run as R19  # noqa: E402  読むだけ
import spatial_step2_pw_v20_env as EV20  # noqa: E402  読むだけ（cs2_extra・ITEMS）
import spatial_step2_pw_v21 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14 import iprime14 as IP14  # noqa: E402
from plaza_backend.consensus_w14 import keys14 as KY  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w18 import render18 as RD18  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w21 import fh21 as FH21  # noqa: E402
from plaza_backend.consensus_w21 import support21 as SP21  # noqa: E402

R18 = R19.R18
V, KB, H = M.V, R18.KB, R18.H
PERSONS = R18.PERSONS
_E21, _PLT = {}, {}


def scene_description21(spec):
    s = spec["site"]
    lm = "、".join(f"{x['name']}（{ {'N': '北', 'S': '南', 'E': '東', 'W': '西', 'E/SE': '東〜南東', 'N（北西寄り）': '北西'}.get(x['side'], x['side']) }）" for x in s.get("landmarks") or [])
    return f"広場（東西 {s['width_m']:g} m・南北 {s['depth_m']:g} m）の配置を、参加者で話し合います。周りと敷地の中の目印: {lm}。"


def cs_extra(cs):
    return None if cs == "CS0" else (EV20.CS.cs1_extra() if cs == "CS1" else EV20.cs2_extra())


def env21(cs="CS2"):
    """公開環境（候補集合の定義を含む spec から、場面・初期配置・語彙・測定器を作る）。"""
    if cs not in _E21:
        spec, meta, cfg = H.env_cfg(PERSONS, "E13_base", None, cs_extra(cs))
        sc = G13.Scene13(spec)
        scopes = V.fixed_scopes()
        voc = IP14.vocab14(sc, scopes)
        perms = (spec.get("rules13") or {}).get("types") or {}
        _E21[cs] = dict(cs=cs, spec=spec, cfg=cfg, sc=sc, st0=sc.initial_state().to_json(), vocab14=voc, env_key=R13.env_key13(spec), permission=M.sig16(perms), scopes=scopes, vocab15=IP15.vocab15(sc, scopes),
                        measurer=EV14.Measurer(sc, scopes, V.surface_model(sc)),
                        public_scene={"description": scene_description21(spec), "edit_permissions": voc["edit_permissions"], "per_proposal_max_edits": ((spec.get("rules13") or {}).get("per_proposal") or {}).get("normal_max_edits")})
    return _E21[cs]


def quantities21(E):
    def f(state_json):
        out = {}
        for item, label, unit in RD18.QUANTITY_ITEMS:
            v = E["measurer"].value(state_json, item, None)
            if v is not None:
                out[item] = {"label": label, "value": round(float(v), 1), "unit": unit}
        return out
    return f


def make_render21(E, run_dir, sub):
    if "plt" not in _PLT:
        import spatial_step2_pw_report as RP
        import spatial_step2_pw_v3_report as V3R
        _PLT.update(plt=RP._plt(), draw=V3R.draw_env)
    sc = E["sc"]
    run_dir = Path(run_dir)
    q = quantities21(E)

    def f(stj, nid, quant=None):
        st = SW.State.from_json(stj)
        row = RD18.render_public18(sc, st, run_dir / "images" / sub / f"{nid}_{KY.state_key(st)[:12]}.png", f"公開の配置 {nid}" if nid != "P000" else "公開の初期配置 P000", _PLT["draw"], _PLT["plt"], G13.Scene13,
                                   quant if quant is not None else q(stj))
        return dict(row, path=str(Path(row["path"]).resolve().relative_to(run_dir.resolve())))
    return f


def support21(E, keep=None, inject=None, rules21=None, modes=("A", "B", "E"), row_hook=None):
    """B（・A・E）の支援処理。公開環境の spec が候補集合の定義なので、候補の予定表には別の spec を渡さない（列挙の基準状態＝提示済みの案）。"""
    return SP21.make_support21(E, KB.INT12, cs_name=E["cs"], spec_cs=None, modes=modes, iprime_version=IP16.IPRIME16_VERSION, origin="mock", keep=keep, inject=inject, rules21=rules21, row_hook=row_hook)


def make_cfg21(E, group, method, run_dir, recorder, responders, private, support, max_proposals=10, stop_at=None, condition="v21-mock", scene_extra=None, fh_fn=None, validators=None):
    """runner20 の設定（make_cfg18・make_cfg19 と同じ鍵。場面・検証・描画・数量は env21 の公開環境から作る）。"""
    sc = E["sc"]
    run_dir = Path(run_dir)
    render = make_render21(E, run_dir, f"{group}/{method}")
    ii = make_render21(E, run_dir, group)(E["st0"], "P000")
    pub_scene = dict(E["public_scene"], description=E["public_scene"]["description"] + scene_extra) if scene_extra else E["public_scene"]
    return dict(dialogue=group, method=method, persons=PERSONS, scene=sc, initial_state=E["st0"], public_scene=pub_scene, vocab14=E["vocab14"], vocab15=E["vocab15"], scopes=E["scopes"], private=private, responders=responders,
                validators=validators or dict(R18.VALIDATORS18, FH=FH21.validator21), support_fn=support, fh_fn=fh_fn or FH21.make_fh21(sc), render_fn=render, image_bytes_fn=lambda row: (run_dir / row["path"]).read_bytes(),
                quantities_fn=quantities21(E), objects_fn=lambda stj: RD18.public_objects(sc, stj), changes_fn=R18.changes, initial_image=ii, store=str(run_dir / "states"), max_proposals=max_proposals, checkpoint_after=4,
                stop_at=stop_at, iprime={"version": IP16.IPRIME16_VERSION, "origin": "mock"},
                meta_base={"impl": RN20.RUNNER20_VERSION + "+" + SP21.SUPPORT21_VERSION, "condition": condition, "env_key": E["env_key"], "permission": E["permission"]},
                initial_state_key=KY.state_key(SW.State.from_json(E["st0"])), max_consecutive_no_layout=2)


def enumerate21(E, base_state_json=None, base_id="P000", named=()):
    """公開環境 E の候補の列挙（支援処理と同じ予定表・同じ作り方）。戻り値: (候補, 文脈, 要約)。評価側の改善機会の計算にも同じ関数を使う。"""
    import time
    from plaza_backend.consensus_w import candidates as CA
    from plaza_backend.consensus_w13 import env13 as EN13
    from plaza_backend.consensus_w19 import config19 as C19
    cfg = dict(E["cfg"], apply_mode="B", max_proposals=None)
    env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
    sched = C19.ScheduledEnv19(env, cfg, [(0, E["cs"], None, EN13.provider13(log={}))])
    plist = [] if base_id == "P000" else [{"proposal_id": base_id, "state": base_state_json, "base_proposal_id": "P000"}]
    cx = sched.context_provider()(plist)
    t0 = time.time()
    cands, m = sched.cand_provider()(base_id, f"P{int(base_id[1:]) + 1:03d}", SW.State.from_json(cx["props"][base_id]["state"]), cx, list(named))
    m.pop("enum_base_state19", None)
    return cands, cx, {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "truncated": m.get("truncated"), "excluded": m.get("excluded"), "sec": round(time.time() - t0, 2)}
