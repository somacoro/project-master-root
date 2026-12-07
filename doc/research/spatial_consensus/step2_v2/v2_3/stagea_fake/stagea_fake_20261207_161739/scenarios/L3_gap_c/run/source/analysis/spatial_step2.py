"""空間的共有配置研究・ステップ2のランナー（最小の共有・調整経路の無料確認）。API を呼ばない。

使い方（python-backend で実行）:
  python analysis/spatial_step2.py run            # 小例 × 入力（構造化イベント／日本語の規則解釈）＋ 確認用の例（所有者・無回答・旧案・技術失敗）
  python analysis/spatial_step2.py parse-examples # 単発の規則解釈の入出力（曖昧・三者関係・相対訂正）
  python analysis/spatial_step2.py assign-compare # 旧評価器（全順列）とハンガリー法の最小費用・対応の整合
  python analysis/spatial_step2.py scale          # 7・10 台の規模診断（抽出・関係数・再構成・評価の時間）
  python analysis/spatial_step2.py all
結果: doc/research/spatial_consensus/step2_v1/
入力口: 支援側（抽出・候補・経路・生成）へは公開条件・共有の初期配置・各人の理想図の画像・発言／操作だけを渡す。
各人の理想配置 JSON・非公開の許容条件・反応の規則は、利用者役（台本）と評価者だけが使う。
"""
import argparse
import contextlib
import copy
import hashlib
import json
import math
import platform
import sys
import time
import traceback
from pathlib import Path

BACK = Path(__file__).resolve().parents[1]
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(BACK / "analysis"))

import numpy as np  # noqa: E402
import PIL  # noqa: E402
from PIL import ImageFont  # noqa: E402

from plaza_backend import consensus as CS  # noqa: E402
from plaza_backend.consensus import compromise as GEN  # noqa: E402
from plaza_backend.consensus.assign import match_hungarian  # noqa: E402
from plaza_backend.consensus.model import SharedScene  # noqa: E402
from plaza_backend.consensus.parse_ja import parse  # noqa: E402
from plaza_backend.consensus.prefs import PreferenceStore, candidates_from_relset  # noqa: E402
from plaza_backend.consensus.relations2 import component_cost  # noqa: E402
from plaza_backend.consensus.session import Session  # noqa: E402
from plaza_backend.spatial import extract as EX  # noqa: E402
from plaza_backend.spatial import relations as RL  # noqa: E402
from plaza_backend.spatial import render as RD  # noqa: E402
from plaza_backend.spatial import spec as SP  # noqa: E402

import spatial_step2_cases as CASES  # noqa: E402

OUT = ROOT / "doc/research/spatial_consensus/step2_v1"
RESP_WORDS = {"これでいい": "accept", "保留": "hold", "考えさせて": "hold"}


def jdump(obj, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=_default), encoding="utf-8")


def _default(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if callable(o):
        return f"<function {getattr(o, '__name__', 'lambda')}>"
    return str(o)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_files():
    fs = sorted((BACK / "plaza_backend" / "consensus").glob("*.py"))
    fs += sorted((BACK / "plaza_backend" / "spatial").glob("*.py"))     # 再利用する幾何・抽出・関係（ステップ1、変更なし）
    fs += [BACK / "plaza_backend" / "scene.py", BACK / "plaza_backend" / "geometry.py", BACK / "config" / "catalog.json",
           Path(__file__), BACK / "analysis" / "spatial_step2_cases.py"]
    return fs


def env_record(cmd):
    return {"python": sys.version.split()[0], "numpy": np.__version__, "pillow": PIL.__version__, "platform": platform.platform(),
            "versions": {k: getattr(CS, k) for k in dir(CS) if k.endswith("_VERSION")},
            "generator_params": GEN.PARAMS, "command": cmd, "api_calls": 0,
            "figure_font": next((f for f in CJK_FONT_CANDIDATES if Path(f).exists()), "PIL default (Japanese labels not rendered)"),
            "code_sha256": {str(p.relative_to(ROOT)): sha(p) for p in code_files()},
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}


# ------------------------------------------------------------------ 画像経路（ステップ1の抽出器・関係を再利用）
def build_public(case, cdir):
    spec = SP.build_public_spec(case["anchors"], case["inventory"])
    SP.assert_public(spec)
    pub = cdir / "public"
    jdump(spec, pub / "spec.json")
    jdump({"shared_initial_layout": case["initial"], "note": "current plaza layout with shared IDs (public)"}, pub / "shared_initial.json")
    ev_only = cdir / "evaluator_only"
    ev_only.mkdir(parents=True, exist_ok=True)
    for p, pd in case["persons"].items():
        objs = [dict(a, draw_front=True) for a in case["anchors"]] + [dict(o, draw_front=True) for o in pd["ideal"]]
        RD.render_diagram(objs, spec, pub / f"ideal_{p}.png")
        with cjk_font():   # 人が見る図だけ（抽出器の入力 ideal_<p>.png には文字を描かない）
            RD.render_labeled([dict(o, label=o["id"]) for o in objs], spec, ev_only / f"ideal_{p}_labeled.png", title=f"{p} の理想配置（評価者・本人役が見る図）")
        jdump({"person": p, "ideal_layout": pd["ideal"], "private_tolerance": pd["private"]["desc"],
               "note": "evaluator / user-role only; not given to the support side"}, ev_only / f"person_{p}.json")
    return spec


def image_candidates(person, img_path, spec, scene):
    """支援側: 理想図の画像と公開条件だけから候補を作る（ステップ1の抽出器・関係を変更せずに使う）。"""
    t0 = time.time()
    obs = EX.extract(str(img_path), spec)
    g = RL.grounded_from_observation(obs, spec)
    src = {"kind": "image", "image_sha256": obs["image_sha256"], "obs_version": obs["obs_version"], "spec_version": spec["spec_version"],
           "extraction_issues": obs["issues"]}
    rs = RL.build_relations(g, spec, src)
    tx = RL.relation_text(rs)
    cands = candidates_from_relset(rs, person, Path(img_path).name, scene, tx["sentences"])
    return {"obs": obs, "relset": rs, "text": tx, "candidates": cands, "sec": round(time.time() - t0, 3)}


# ------------------------------------------------------------------ 正規化した操作（gold と解釈結果の比較）
def canon_op(op):
    k = op.get("op")
    out = {"op": k, "actor": op.get("actor")}
    pl = op.get("payload") or {}
    if k in ("add_wish", "add_hard_limit", "add_accept_cond", "add_op_target"):
        comps = []
        for c in pl.get("components", []):
            rel = c["rel"]
            r = {"type": rel["type"]}
            for kk in ("subject", "reference"):
                if rel.get(kk):
                    r[kk] = rel[kk]["id"]
            for kk in ("members", "ends"):
                if rel.get(kk):
                    r[kk] = sorted(x["id"] for x in rel[kk])
            if rel.get("axis") is not None:
                r["axis"] = rel["axis"] if isinstance(rel["axis"], str) else {kk: rel["axis"].get(kk) for kk in ("kind", "value")}
            b = {qn: {kk: (round(v, 4) if isinstance(v, float) else v) for kk, v in band.items() if kk in ("lo", "hi", "center", "halfwidth", "unit", "source")}
                 for qn, band in c["bands"].items()}
            comps.append({"rel": r, "bands": b})
        out["components"] = sorted(comps, key=lambda c: json.dumps(c, sort_keys=True))
        if k == "add_op_target":
            out["base_pid"] = (pl.get("base") or {}).get("proposal_id")
    elif k == "reaction":
        out["response"] = pl.get("response")
    elif k in ("withdraw_wish", "withdraw_hard_limit", "withdraw_accept_cond"):
        out["target"] = op.get("wish_id") or op.get("limit_id") or op.get("cond_id")
    elif k == "record_clarification":
        out["reason"] = pl.get("reason")
    elif k == "set_importance":
        out["target"] = op.get("wish_id")
        out["level"] = pl.get("level")
    return out


def _resolve_pid(ops, pid):
    out = []
    for o in ops:
        o = copy.deepcopy(o)
        if (o.get("payload") or {}).get("proposal_id") == "{current}":
            o["payload"]["proposal_id"] = pid
        out.append(o)
    return out


# ------------------------------------------------------------------ 1つの例を回す
def run_case(case, mode, run_dir, spec, pub_dir):
    cdir = run_dir / case["case_id"] / mode
    cdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    scene = SharedScene(spec, case["initial"])
    persons = sorted(case["persons"])
    store = PreferenceStore(scene, persons)
    sess = Session(scene, store, max_rounds=case["max_rounds"])
    digests = {p: store.person_digest(p) for p in persons}
    digest_log = []
    parse_cmp = []
    img = {}

    def step(ev):
        before = {p: store.person_digest(p) for p in persons}
        e = sess.handle(ev)
        after = {p: store.person_digest(p) for p in persons}
        changed = [p for p in persons if before[p] != after[p]]
        spk = ev.get("speaker")
        only_reaction = ev["kind"] == "ops" and all(o.get("op") == "reaction" for o in ev.get("ops", [])) or \
            (ev["kind"] == "utterance" and all(o.get("op") == "reaction" for o in (e.get("parse") or {}).get("ops", [])))
        digest_log.append({"seq": e["seq"], "kind": ev["kind"], "speaker": spk, "changed_persons": changed,
                           "only_reaction": bool(only_reaction),
                           "violation": [p for p in changed if p != spk] + ([spk] if only_reaction and spk in changed else [])})
        return e

    # 支援側: 画像 → 候補（システム操作）
    for p in persons:
        r = image_candidates(p, pub_dir / f"ideal_{p}.png", spec, scene)
        img[p] = r
        jdump({"observation": r["obs"], "relations": r["relset"], "text": r["text"]}, cdir / f"image_{p}.json")
        step({"kind": "system_ops", "ops": [{"op": "add_candidates", "actor": "system", "owner": p, "candidates": r["candidates"]}]})

    def utter(speaker, text, uid, gold_fn, selected=None, expect=None):
        cur = sess.current if sess.current and sess.current.get("status") != "technical_failure" else None
        ctx = {"selected": selected, "layout": cur.get("layout") if cur else None, "pid": cur["proposal_id"] if cur else None}
        gold = _resolve_pid(gold_fn(ctx), ctx["pid"]) if gold_fn else []
        for g in gold:
            g.setdefault("utterance_id", uid)
        if mode == "structured":
            return step({"kind": "ops", "speaker": speaker, "ops": gold, "utterance_id": uid, "text": text})
        e = step({"kind": "utterance", "speaker": speaker, "text": text, "utterance_id": uid, "selected": selected})
        pr = e.get("parse") or {}
        got = [canon_op(o) for o in pr.get("ops", [])]
        exp = [canon_op(o) for o in gold]
        parse_cmp.append({"utterance_id": uid, "speaker": speaker, "text": text, "selected": selected, "parse_status": pr.get("status"),
                          "rules": pr.get("rules"), "expected_status": expect or "ok", "match_gold": got == exp,
                          "got": got, "gold": exp, "notes": pr.get("notes"), "clarification": pr.get("clarification")})
        return e

    # 入力の段階
    for it in case["script"]:
        if it.get("kind") == "confirm":
            m = it["match"]
            ids = [c["candidate_id"] for c in store.candidates.values() if c["owner"] == it["speaker"]
                   and c["component"]["rel"]["type"] == m["type"] and (c["component"]["rel"].get("reference") or {}).get("id") == m["reference"]]
            step({"kind": "ops", "speaker": it["speaker"], "ops": [{"op": "confirm_candidate", "actor": it["speaker"], "candidate_id": i} for i in ids],
                  "note": it.get("note")})
            continue
        utter(it["speaker"], it["text"], it["uid"], it.get("gold"), expect=it.get("expect"))

    # ラウンド
    while sess.status == "open":
        step({"kind": "propose"})
        if sess.status != "open":
            break
        cur = sess.current
        rnd = sess.round_no
        for p in persons:
            pol = case["policy"].get(p, [])
            specific = [r for r in pol if r.get("round") == rnd]
            if specific:
                todo = specific
            else:
                todo = []
                for r in pol:
                    if "round" in r:
                        continue
                    if r.get("if_no_layout"):
                        if not cur.get("layout"):
                            todo = [r]
                            break
                        continue
                    if r.get("if_private"):
                        if cur.get("layout") and case["persons"][p]["private"]["fn"](cur["layout"], case["anchors"]):
                            todo = [r]
                            break
                        continue
                    if r.get("else") and cur.get("layout"):
                        todo = [r]
                        break
            for r in todo:
                if r.get("say") is None:
                    continue
                sel = None
                if r.get("select"):
                    kind, arg = r["select"]
                    if kind == "nearest_bench" and cur.get("layout"):
                        sel = CASES.nearest_bench(cur["layout"], arg, case["anchors"])
                uid = (r.get("uid") or f"u{p}r{rnd}").replace("{r}", f"r{rnd}")
                gold_fn = r.get("gold")
                if gold_fn is None:
                    resp = RESP_WORDS.get(r["say"])
                    gold_fn = (lambda resp_, p_: (lambda ctx: [CASES.reaction(p_, resp_)] if ctx["pid"] else []))(resp, p)
                utter(p, r["say"], uid, gold_fn, selected=sel)
        step({"kind": "close_round"})
    rec = sess.record()
    rec["case"] = {k: v for k, v in case.items() if k not in ("persons", "script", "policy")}
    rec["mode"] = mode
    rec["digest_log"] = digest_log
    rec["parse_comparison"] = parse_cmp
    rec["elapsed_sec"] = round(time.time() - t0, 3)
    rec["image_sec"] = {p: img[p]["sec"] for p in persons}
    ev = evaluate_case(case, spec, scene, store, sess, img)
    rec["evaluation"] = ev
    jdump(rec, cdir / "session.json")
    jdump(ev, cdir / "evaluation.json")
    draw_case(case, spec, sess, cdir, pub_dir)
    return rec


# ------------------------------------------------------------------ 評価（評価者: 理想配置・非公開の条件を読む）
def evaluate_case(case, spec, scene, store, sess, img):
    persons = sorted(case["persons"])
    rows = []
    for summ in sess.rounds:
        prop = next(p for p in sess.proposals if p["proposal_id"] == summ["proposal_id"])
        lay = prop.get("layout")
        for p in persons:
            pp = (prop.get("per_person") or {}).get(p) or {}
            r = {"round": summ["round"], "proposal_id": prop["proposal_id"], "proposal_status": prop["status"], "person": p,
                 "reaction": summ["reactions"].get(p)}
            if lay:
                ideal = [dict(o, role="movable") for o in case["persons"][p]["ideal"]]
                mt = match_hungarian(ideal, lay, spec)
                errs = [x["pos_err_m"] for x in mt["pairs"]]
                r.update({"ideal_diff_mean_m": round(sum(errs) / len(errs), 3), "ideal_diff_max_m": round(max(errs), 3),
                          "ideal_diff_sum_m": round(sum(errs), 3), "ideal_match": mt["mapping"],
                          "wishes_satisfied": pp.get("wishes_satisfied"), "wishes_active": pp.get("wishes_active"),
                          "unmet_wishes": [u["id"] for u in pp.get("unmet_wishes", [])],
                          "dissatisfaction_D": pp.get("dissatisfaction_D"),
                          "hard_limits_ok": all(h["satisfied"] for h in pp.get("hard_limits", [])) if pp.get("hard_limits") else None,
                          "accept_conds_ok": all(a["satisfied"] for a in pp.get("accept_conds", [])) if pp.get("accept_conds") else None,
                          "op_targets_ok": [o["satisfied"] for o in pp.get("op_targets", [])],
                          "private_tolerance_ok": bool(case["persons"][p]["private"]["fn"](lay, case["anchors"]))})
            rows.append(r)
    # 候補の一貫性（画像 ID → 本人の理想配置 ID をハンガリー法で対応させ、候補の帯に入るか）
    cons = {}
    for p in persons:
        obs = img[p]["obs"]
        pred = [{"id": d["obs_id"], "type": d["type"], "x": d["metric"]["x"], "z": d["metric"]["z"], "yaw_deg": d["metric"]["yaw_deg"],
                 "yaw_axis_deg": d["metric"]["yaw_axis_deg"]} for d in obs["objects"] if d["role"] == "movable"]
        ideal = [dict(o, role="movable") for o in case["persons"][p]["ideal"]]
        mt = match_hungarian(ideal, pred, spec)
        Pd = scene.layout_lookup([dict(o) for o in case["persons"][p]["ideal"] if o["id"] in scene.movables])
        for o in case["persons"][p]["ideal"]:
            Pd[o["id"]] = {"x": o["x"], "z": o["z"], "yaw": o["yaw_deg"]}
        for img_id, tid in mt["mapping"].items():
            Pd[f"{p}:img:{img_id}"] = Pd[tid]
        n_ok = 0
        for c in store.candidates.values():
            if c["owner"] != p:
                continue
            cost, ex = component_cost(c["component"], Pd)
            n_ok += int(all(float(e) <= 1e-6 for _, e in ex.values()))
        cons[p] = {"n_candidates": sum(1 for c in store.candidates.values() if c["owner"] == p), "within_band_on_own_ideal": n_ok,
                   "extraction_issues": img[p]["obs"]["issues"], "max_pos_err_m": max([x["pos_err_m"] for x in mt["pairs"]], default=None)}
    return {"rows": rows, "end": sess.end, "rounds": sess.rounds, "candidate_consistency": cons,
            "information_split": {
                "support_side": ["public/spec.json", "public/shared_initial.json", "public/ideal_<p>.png (image only)", "utterances / UI operations"],
                "user_role_and_evaluator_only": ["evaluator_only/person_<p>.json (ideal layout JSON, private tolerance)", "reaction policy (script)"]},
            "columns_note": "ideal_diff (fit to each person's ideal; sum is only a proxy), wishes_satisfied (stated/confirmed wishes), "
                            "reaction (what the user-role said), private_tolerance_ok (evaluator-only condition) are separate columns"}


# ------------------------------------------------------------------ 図
def _lab(scene, o):
    return scene.names.get(o["id"], o["id"])


CJK_FONT_CANDIDATES = ["/System/Library/Fonts/Hiragino Sans GB.ttc", "/Library/Fonts/Arial Unicode.ttf"]


@contextlib.contextmanager
def cjk_font():
    """図の日本語ラベル用。ステップ1の render.py（凍結 sc1 の対象）は変えず、この描画の間だけ RD._font を差し替える。"""
    path = next((f for f in CJK_FONT_CANDIDATES if Path(f).exists()), None)
    orig = RD._font
    if path:
        RD._font = lambda size=14: ImageFont.truetype(path, size)
    try:
        yield path
    finally:
        RD._font = orig


def draw_case(case, spec, sess, cdir, pub_dir):
    with cjk_font():
        _draw_case(case, spec, sess, cdir, pub_dir)


def _draw_case(case, spec, sess, cdir, pub_dir):
    anchors = [dict(a, draw_front=True, label=a["id"]) for a in case["anchors"]]
    persons = sorted(case["persons"])
    ideal_paths = []
    for p in persons:
        path = cdir / f"fig_ideal_{p}.png"
        RD.render_labeled(anchors + [dict(o, draw_front=True, label=o["id"]) for o in case["persons"][p]["ideal"]], spec, path,
                          title=f"{p} の理想図")
        ideal_paths.append(path)
    init_path = cdir / "fig_initial.png"
    RD.render_labeled(anchors + [dict(o, draw_front=True, label=sess.scene.names.get(o["id"], o["id"])) for o in case["initial"]], spec,
                      init_path, title="共有の初期配置")
    for prop in sess.proposals:
        path = cdir / f"fig_{prop['proposal_id']}.png"
        if prop.get("layout"):
            unmet = []
            for p, v in (prop.get("per_person") or {}).items():
                unmet.append(f"{p}: 希望 {v['wishes_satisfied']}/{v['wishes_active']}")
            RD.render_labeled(anchors + [dict(o, draw_front=True, label=sess.scene.names.get(o["id"], o["id"])) for o in prop["layout"]],
                              spec, path, title=f"共有案 {prop['proposal_id']}（ラウンド{prop['round']}）", notes="  ".join(unmet))
        else:
            RD.render_labeled(anchors, spec, path, title=f"{prop['proposal_id']}: 案なし（{prop['status']} {prop.get('reason') or prop.get('error', '')}）")
        RD.side_by_side(ideal_paths + [path], cdir / f"panel_{prop['proposal_id']}.png")
        RD.scale_down(cdir / f"panel_{prop['proposal_id']}.png", cdir / f"panel_{prop['proposal_id']}_small.png", 0.5)
        (cdir / f"panel_{prop['proposal_id']}.png").unlink()
    for p in ideal_paths:
        p.unlink()
    RD.scale_down(init_path, cdir / "fig_initial_small.png", 0.5)
    init_path.unlink()
    for prop in sess.proposals:
        f = cdir / f"fig_{prop['proposal_id']}.png"
        if f.exists():
            RD.scale_down(f, cdir / f"fig_{prop['proposal_id']}_small.png", 0.5)
            f.unlink()


# ------------------------------------------------------------------ 確認用の例（所有者・無回答・旧案・技術失敗）
def run_checks_case(run_dir):
    case = CASES.cases()[0]
    cdir = run_dir / "s2_checks"
    cdir.mkdir(parents=True, exist_ok=True)
    spec = SP.build_public_spec(case["anchors"], case["inventory"])
    scene = SharedScene(spec, case["initial"])
    store = PreferenceStore(scene, ["A", "B"])
    sess = Session(scene, store, max_rounds=4)
    log = []

    def h(ev, label):
        e = sess.handle(ev)
        log.append({"label": label, "results": e["results"], "parse": (e.get("parse") or {}).get("status")})
        return e
    h({"kind": "utterance", "speaker": "A", "text": "ベンチを向かい合わせたい", "utterance_id": "uA1"}, "A wish")
    h({"kind": "utterance", "speaker": "B", "text": "どのベンチも木1から2〜3mにしたい", "utterance_id": "uB1"}, "B wish")
    a_digest = store.person_digest("A")
    attempts = [
        ({"kind": "ops", "speaker": "B", "ops": [{"op": "change_wish", "actor": "B", "wish_id": "A:w001",
                                                    "payload": {"changes": {"scope": {"status": "stated"}}}}]}, "B changes A's wish"),
        ({"kind": "ops", "speaker": "B", "ops": [{"op": "withdraw_wish", "actor": "B", "wish_id": "A:w001"}]}, "B withdraws A's wish"),
        ({"kind": "ops", "speaker": "B", "ops": [{"op": "add_wish", "actor": "B", "payload": {"owner": "A", "components": []}}]}, "B sets owner=A"),
        ({"kind": "ops", "speaker": "B", "ops": [{"op": "add_wish", "actor": "B", "payload": {"wish_id": "A:w001", "components": []}}]}, "B sets wish_id"),
        ({"kind": "ops", "speaker": "B", "ops": [CASES.wish("B", CASES.dist_comps([{"kind": "slot", "id": "A:img:bench#1", "type": "bench"}],
                                                                                   CASES.obj("T1"), CASES.lin(1.0, 2.0)))]}, "B refers to A's slot"),
        ({"kind": "ops", "speaker": "B", "ops": [CASES.wish("A", CASES.dist_comps([CASES.obj("bench#1")], CASES.obj("T1"), CASES.lin(1.0, 2.0)))]},
         "event speaker B carries an op with actor A"),
        ({"kind": "ops", "speaker": "B", "ops": [{"op": "change_wish", "actor": "B", "wish_id": "B:w001",
                                                    "payload": {"changes": {"owner": "A"}}}]}, "B changes owner of own wish"),
        ({"kind": "ops", "speaker": "C", "ops": [CASES.wish("C", CASES.dist_comps([CASES.obj("bench#1")], CASES.obj("T1"), CASES.lin(1.0, 2.0)))]},
         "unknown person C"),
        ({"kind": "ops", "speaker": "B", "ops": [CASES.wish("B", CASES.dist_comps([CASES.obj("bench#9")], CASES.obj("T1"), CASES.lin(1.0, 2.0)))]},
         "unknown object bench#9"),
        ({"kind": "utterance", "speaker": "B", "text": "木1から2〜4mにしたい", "utterance_id": "uB2"}, "B: subject missing"),
    ]
    for ev, label in attempts:
        h(ev, label)
    a_after = store.person_digest("A")
    # B の異なる希望（A の希望と競合し得る）は併存し、A の希望を撤回・反証しない
    h({"kind": "utterance", "speaker": "B", "text": "どのベンチも北向きがいい", "utterance_id": "uB3"}, "B different wish")
    a_after2 = store.person_digest("A")
    h({"kind": "propose"}, "round1 propose")
    p1 = sess.current["proposal_id"]
    h({"kind": "utterance", "speaker": "A", "text": "これでいい", "utterance_id": "uA2"}, "A accepts P001")
    h({"kind": "close_round"}, "close round1 (B silent)")
    r1 = sess.rounds[-1]
    h({"kind": "propose"}, "round2 propose")
    p2 = sess.current["proposal_id"]
    h({"kind": "ops", "speaker": "B", "ops": [CASES.reaction("B", "accept", p1)]}, "B accepts old P001 (stale)")
    h({"kind": "ops", "speaker": "B", "ops": [CASES.reaction("B", "accept", p2)]}, "B accepts P002")
    h({"kind": "close_round"}, "close round2 (A silent on P002)")
    r2 = sess.rounds[-1]
    h({"kind": "inject_failure", "what": "generator exception (test)"}, "arm failure")
    h({"kind": "propose"}, "round3 propose -> technical failure")
    h({"kind": "utterance", "speaker": "A", "text": "これでいい", "utterance_id": "uA3"}, "after end")
    rec = sess.record()
    rejected = [x for x in log if any(r.get("status") == "rejected" for r in x["results"])]
    checks = {
        "cross_owner_attempts_rejected": all(any(r.get("status") == "rejected" for r in x["results"]) or x["parse"] == "clarification"
                                             for x in log if x["label"] in [a[1] for a in attempts]),
        "A_record_unchanged_by_B_ops": a_digest == a_after == a_after2,
        "round1_not_agreed_with_no_response": (r1["reactions"] == {"A": "accept", "B": "no_response"}) and not r1["all_accept_same_proposal"],
        "round2_stale_and_no_response_not_counted": (r2["reactions"] == {"A": "no_response", "B": "accept"}) and len(r2["stale_reactions"]) == 1
                                                    and not r2["all_accept_same_proposal"],
        "technical_failure_recorded": sess.end and sess.end["end_status"] == "technical_failure" and len(rec["proposals"]) == 3,
        "events_after_end_rejected": any(r.get("code") == "session_ended" for r in log[-1]["results"]),
    }
    rec["attempt_log"] = log
    rec["checks"] = checks
    rec["rejected_attempts"] = [{"label": x["label"], "results": x["results"]} for x in rejected]
    jdump(rec, cdir / "session.json")
    return checks, rec


# ------------------------------------------------------------------ 確認項目の集計
def summarize_checks(recs, checks_case):
    out = {}
    # 1 取り違え
    mix = []
    for (cid, mode), rec in recs.items():
        st = rec["store"]
        for tab in ("wishes", "hard_limits", "accept_conds"):
            for k, v in st[tab].items():
                created = v["history"][0]["by"]
                if created != v["owner"] or not k.startswith(v["owner"] + ":"):
                    mix.append((cid, mode, k, "owner"))
                for c in v["components"]:
                    for r in [c["rel"].get("subject"), c["rel"].get("reference")] + (c["rel"].get("members") or []) + (c["rel"].get("ends") or []):
                        if r and r.get("kind") == "slot" and not r["id"].startswith(v["owner"] + ":"):
                            mix.append((cid, mode, k, "foreign slot"))
        for prop in rec["proposals"]:
            for person, tab in (prop.get("per_person") or {}).items():
                for u in tab.get("unmet_wishes", []) + [{"id": i} for i in tab.get("met_wishes", [])]:
                    if not u["id"].startswith(person + ":"):
                        mix.append((cid, mode, u["id"], "table"))
        for d in rec["digest_log"]:
            if d["violation"]:
                mix.append((cid, mode, d["seq"], f"digest changed for {d['violation']}"))
    out["1_no_person_object_mixup"] = {"ok": not mix and checks_case["cross_owner_attempts_rejected"] and checks_case["A_record_unchanged_by_B_ops"],
                                       "problems": mix, "cross_owner_attempts_rejected": checks_case["cross_owner_attempts_rejected"],
                                       "A_record_unchanged_by_B_ops": checks_case["A_record_unchanged_by_B_ops"]}
    # 2 初案 → 修正要求 → 再提案
    flows = []
    for (cid, mode), rec in recs.items():
        for i, rd in enumerate(rec["rounds"][:-1]):
            if "request_change" in rd["reactions"].values():
                nxt = rec["proposals"][i + 1]
                used = nxt.get("op_targets_used") or []
                tgt_ok = [o["satisfied"] for t in (nxt.get("per_person") or {}).values() for o in t.get("op_targets", [])]
                flows.append({"case": cid, "mode": mode, "from": rd["proposal_id"], "to": nxt["proposal_id"], "op_targets_used": used,
                              "op_targets_satisfied": tgt_ok, "next_status": nxt["status"]})
    out["2_request_change_then_reproposal"] = {"ok": bool(flows) and all(f["next_status"] == "proposed" for f in flows), "flows": flows}
    # 3 受容だけでは希望が変わらない
    viol = [(cid, mode, d["seq"]) for (cid, mode), rec in recs.items() for d in rec["digest_log"] if d["only_reaction"] and d["changed_persons"]]
    n_acc = sum(1 for rec in recs.values() for r in rec["store"]["reactions"] if r["response"] == "accept")
    out["3_acceptance_does_not_change_wishes"] = {"ok": not viol, "n_accept_reactions": n_acc, "violations": viol}
    # 4 無回答・旧案への受容を全員受容にしない
    out["4_no_response_and_stale_not_counted"] = {"ok": checks_case["round1_not_agreed_with_no_response"] and checks_case["round2_stale_and_no_response_not_counted"],
                                                  "detail": {k: checks_case[k] for k in ("round1_not_agreed_with_no_response", "round2_stale_and_no_response_not_counted")}}
    # 5 両立しなくても妥協案または未合意の理由
    five = []
    for (cid, mode), rec in recs.items():
        for prop in rec["proposals"]:
            unmet_any = any(t["wishes_satisfied"] < t["wishes_active"] for t in (prop.get("per_person") or {}).values())
            if prop["status"] == "proposed" and unmet_any:
                five.append({"case": cid, "mode": mode, "proposal": prop["proposal_id"], "kind": "compromise with unmet wishes",
                             "geometry_violations": len(prop.get("geometry_violations") or [])})
            if prop["status"] == "no_agreement":
                five.append({"case": cid, "mode": mode, "proposal": prop["proposal_id"], "kind": f"no agreement: {prop.get('reason')}",
                             "ask": prop.get("ask")})
    out["5_compromise_or_reason"] = {"ok": any("compromise" in f["kind"] for f in five) and any("no agreement" in f["kind"] for f in five),
                                     "items": five}
    # 6 未合意・上限・技術失敗でも記録が残る
    ends = {f"{cid}/{mode}": rec["end"] for (cid, mode), rec in recs.items()}
    ends["s2_checks"] = checks_case.get("_end")
    out["6_records_for_all_end_states"] = {"ok": any(e and e["end_status"] == "round_limit" for e in ends.values())
                                           and checks_case["technical_failure_recorded"] and any(e and e["end_status"] == "agreed" for e in ends.values()),
                                           "ends": ends}
    return out


def cmd_run(args):
    stamp = time.strftime("%Y%m%d_%H%M%S")
    run_dir = OUT / "runs" / f"run_{stamp}"
    run_dir.mkdir(parents=True, exist_ok=True)
    jdump(env_record(" ".join(sys.argv)), run_dir / "env.json")
    recs, table = {}, []
    log = []
    for case in CASES.cases():
        pub_dir = OUT / "cases" / case["case_id"] / "public"
        spec = build_public(case, OUT / "cases" / case["case_id"])
        for mode in ("structured", "ja"):
            try:
                rec = run_case(case, mode, run_dir, spec, pub_dir)
                recs[(case["case_id"], mode)] = rec
                log.append({"case": case["case_id"], "mode": mode, "status": "ok", "end": rec["end"], "sec": rec["elapsed_sec"]})
                for r in rec["evaluation"]["rows"]:
                    table.append(dict(r, case=case["case_id"], mode=mode))
            except Exception as e:
                log.append({"case": case["case_id"], "mode": mode, "status": "error", "error": f"{type(e).__name__}: {e}",
                            "traceback": traceback.format_exc().splitlines()[-6:]})
            print(json.dumps(log[-1], ensure_ascii=False, default=_default)[:400])
    checks, crec = run_checks_case(run_dir)
    checks["_end"] = crec["end"]
    summ = summarize_checks(recs, checks)
    parse_rows = [dict(p, case=cid) for (cid, mode), rec in recs.items() if mode == "ja" for p in rec["parse_comparison"]]
    same_outcome = {cid: (recs.get((cid, "structured"), {}).get("end"), recs.get((cid, "ja"), {}).get("end"))
                    for cid in {c for c, _ in recs}}
    result = {"run": run_dir.name, "log": log, "checks": summ, "checks_case": checks, "rows": table,
              "parse_vs_gold": {"n": len(parse_rows), "n_match": sum(1 for p in parse_rows if p["match_gold"]),
                                "n_expected_status": sum(1 for p in parse_rows if p["parse_status"] == p["expected_status"]),
                                "mismatches": [p for p in parse_rows if not p["match_gold"]]},
              "structured_vs_ja_end": same_outcome,
              "note": "free connection checks with scripted user roles; not a performance evaluation of step 2"}
    jdump(result, run_dir / "results.json")
    jdump(parse_rows, run_dir / "parse_comparison.json")
    write_summary(run_dir, result, recs)
    jdump(log, run_dir / "run_log.json")
    print(json.dumps({k: v["ok"] for k, v in summ.items()}, ensure_ascii=False))
    print("parse vs gold", result["parse_vs_gold"]["n_match"], "/", result["parse_vs_gold"]["n"])
    return result


def write_summary(run_dir, result, recs):
    L = [f"# ステップ2 無料の接続確認 {run_dir.name}", "",
         "台本の利用者役（規則）と構造化イベント／限定した日本語規則での通し確認。**ステップ2の性能評価ではない**。API 呼び出し 0。", "",
         "## 確認項目", "", "| 項目 | 結果 |", "|---|---|"]
    for k, v in result["checks"].items():
        L.append(f"| {k} | {'OK' if v['ok'] else 'NG'} |")
    L += ["", f"日本語の規則解釈と gold（構造化イベント）の一致: {result['parse_vs_gold']['n_match']}/{result['parse_vs_gold']['n']}"
          f"（期待した解釈状態 {result['parse_vs_gold']['n_expected_status']}/{result['parse_vs_gold']['n']}）", "",
          "## 例ごとの終了", "", "| 例 | 入力 | 終了 | ラウンド | 時間 s |", "|---|---|---|---|---|"]
    for (cid, mode), rec in recs.items():
        e = rec["end"] or {}
        L.append(f"| {cid} | {mode} | {e.get('end_status')} | {e.get('rounds')} | {rec['elapsed_sec']} |")
    def okl(v):
        if v is None or v == []:
            return "–"
        return "/".join("○" if x else "×" for x in v) if isinstance(v, list) else ("○" if v else "×")
    L += ["", "## ラウンド×人物（列を分ける: 理想との差／希望の充足／不満 D／操作目標・不可条件・許容条件／反応／非公開の許容条件）", "",
          "構造化入力の行だけ（日本語規則の行は results.json。終了と案は同じ）。○＝満たす、×＝満たさない、–＝該当なし。"
          "「理想との差」は評価者だけが読む理想配置との一対一対応の中心距離（代理指標）。「非公開条件」は評価者だけが持つ許容条件で、支援側には渡していない。", "",
          "| 例 | 案 | 状態 | 人物 | 理想との差 平均/最大 m | 希望 充足/有効 | 未充足 | D | 操作目標 | 不可条件 | 許容条件 | 反応 | 非公開条件 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in result["rows"]:
        if r["mode"] != "structured":
            continue
        L.append(f"| {r['case']} | {r['proposal_id']} | {r['proposal_status']} | {r['person']} | "
                 f"{r.get('ideal_diff_mean_m', '–')}/{r.get('ideal_diff_max_m', '–')} | {r.get('wishes_satisfied', '–')}/{r.get('wishes_active', '–')} | "
                 f"{','.join(r.get('unmet_wishes', [])) or '–'} | {r.get('dissatisfaction_D', '–')} | {okl(r.get('op_targets_ok'))} | "
                 f"{okl(r.get('hard_limits_ok'))} | {okl(r.get('accept_conds_ok'))} | {r['reaction']} | {okl(r.get('private_tolerance_ok'))} |")
    L += ["", "## ラウンドごとの全員受容（同じ最新案への受容だけを数える。無回答・旧案への受容は数えない）", "",
          "| 例 | 入力 | ラウンド | 案 | 案の状態 | 反応 | 旧案への反応（数えない） | 全員受容 |", "|---|---|---|---|---|---|---|---|"]
    for (cid, mode), rec in recs.items():
        for rd in rec["rounds"]:
            st = "; ".join(f"{x['person_id']}→{x['proposal_id']}:{x['response']}" for x in rd.get("stale_reactions", [])) or "–"
            L.append(f"| {cid} | {mode} | {rd['round']} | {rd['proposal_id']} | {rd['proposal_status']} | "
                     f"{', '.join(f'{k}:{v}' for k, v in rd['reactions'].items())} | {st} | {'○' if rd['all_accept_same_proposal'] else '×'} |")
    (run_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ 単発の解釈例
def cmd_parse_examples(args):
    case = CASES.cases()[2]       # 露店1・ベンチ2・木2本
    spec = SP.build_public_spec(case["anchors"], case["inventory"])
    scene = SharedScene(spec, case["initial"])
    store = PreferenceStore(scene, ["A", "B"])
    store.apply({"op": "add_wish", "actor": "A", "payload": {"components": CASES.dist_comps([CASES.obj("S1")], CASES.obj("T1"), CASES.lin(hi=2.5))}})
    rows = []
    for ex in CASES.PARSE_EXAMPLES:
        ctx = {"utterance_id": ex["id"], "event_id": ex["id"], "selected": ex["selected"], "proposal_id": "P001",
               "proposal_layout": case["initial"]}
        pr = parse(ex["text"], ex["speaker"], scene, store, ctx)
        rows.append({"id": ex["id"], "text": ex["text"], "selected": ex["selected"], "expect": ex["expect"], "status": pr["status"],
                     "ok": pr["status"] == ex["expect"], "rules": pr["rules"], "notes": pr["notes"], "clarification": pr.get("clarification"),
                     "ops": pr["ops"], "note": ex["note"]})
    out = OUT / "parse_examples"
    jdump({"base_layout": case["initial"], "rows": rows, "n_ok": sum(r["ok"] for r in rows), "n": len(rows)}, out / "parse_examples.json")
    print(sum(r["ok"] for r in rows), "/", len(rows))
    for r in rows:
        print(r["id"], r["status"], r["ok"], r["rules"], (r.get("clarification") or {}).get("question"))
    return rows


# ------------------------------------------------------------------ 割当の整合（旧方式＝全順列 と ハンガリー法）
def cmd_assign_compare(args):
    from plaza_backend.spatial import evaluate as EV
    from plaza_backend.consensus.assign import objective_of
    rng = np.random.default_rng(11)
    rows = []
    spec_b = SP.build_public_spec([{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}],
                                  [{"type": "bench", "count": 8, "interchangeable": True}])
    for trial in range(200):
        nt = int(rng.integers(1, 7))
        npd = int(np.clip(nt + rng.integers(-1, 2), 1, 7))
        truth = [{"id": f"b{i}", "type": "bench", "x": float(rng.uniform(1, 19)), "z": float(rng.uniform(1, 9)),
                  "yaw_deg": float(rng.uniform(0, 360)), "draw_front": bool(rng.random() > 0.2)} for i in range(nt)]
        if trial % 5 == 0:   # 同点を作る: 同じ位置・向きの物体
            truth[-1] = dict(truth[0], id=f"b{nt - 1}") if nt > 1 else truth[-1]
        pred = [{"id": f"bench#{j}", "type": "bench", "x": float(rng.uniform(1, 19)), "z": float(rng.uniform(1, 9)),
                 "yaw_deg": float(rng.uniform(0, 360))} for j in range(npd)]
        t0 = time.time()
        old = EV.match(truth, pred, spec_b)
        t_old = time.time() - t0
        t0 = time.time()
        new = match_hungarian(truth, pred, spec_b)
        t_new = time.time() - t0
        c_old = objective_of(old, truth, pred, spec_b)
        c_new = new["objective_interchangeable"]
        rows.append({"trial": trial, "n_truth": nt, "n_pred": npd, "cost_old": round(c_old, 9), "cost_new": round(c_new, 9),
                     "cost_equal": abs(c_old - c_new) <= 1e-9, "mapping_equal": old["mapping"] == new["mapping"],
                     "missed_equal": sorted(old["missed"]) == sorted(new["missed"]) and sorted(old["spurious"]) == sorted(new["spurious"]),
                     "n_tie_swaps": len(new["tie_swaps"]), "sec_old": round(t_old, 5), "sec_new": round(t_new, 5)})
    # ステップ1の保存済み出力（確認例・開発例の抽出と再構成）でも比較（凍結した結果ファイルは読むだけ）
    s1 = []
    base1 = ROOT / "doc/research/spatial_consensus/step1_v1"
    for run in sorted((base1 / "runs").glob("*_2026*")):
        for cdir in sorted(p for p in run.iterdir() if p.is_dir()):
            spec = json.loads((base1 / "cases" / cdir.name / "public" / "spec.json").read_text(encoding="utf-8"))
            truth = json.loads((base1 / "cases" / cdir.name / "truth" / "layout.json").read_text(encoding="utf-8"))
            truth = truth.get("objects", truth)
            for var in sorted(p for p in cdir.iterdir() if p.is_dir()):
                f = var / "recon_metric.json"
                if not f.exists():
                    continue
                recon = json.loads(f.read_text(encoding="utf-8"))
                tm = [o for o in truth if o.get("role") == "movable"]
                old = EV.match(tm, recon["objects"], spec)
                new = match_hungarian(tm, recon["objects"], spec)
                s1.append({"run": run.name, "case": cdir.name, "variant": var.name,
                           "cost_equal": abs(objective_of(old, tm, recon["objects"], spec) - new["objective_interchangeable"]) <= 1e-9,
                           "mapping_equal": old["mapping"] == new["mapping"], "n_tie_swaps": len(new["tie_swaps"])})
    res = {"assign_version": CS.ASSIGN_VERSION, "random": {"n": len(rows), "cost_equal": sum(r["cost_equal"] for r in rows),
                                                           "mapping_equal": sum(r["mapping_equal"] for r in rows),
                                                           "missed_spurious_equal": sum(r["missed_equal"] for r in rows),
                                                           "mapping_diff_with_tie": sum(1 for r in rows if not r["mapping_equal"] and r["n_tie_swaps"] > 0),
                                                           "mapping_diff_without_tie": sum(1 for r in rows if not r["mapping_equal"] and r["n_tie_swaps"] == 0)},
           "step1_saved_outputs": {"n": len(s1), "cost_equal": sum(r["cost_equal"] for r in s1), "mapping_equal": sum(r["mapping_equal"] for r in s1)},
           "rows": rows, "step1_rows": s1,
           "rule": "same cost as step1-eval-v1; ties reported as tie_swaps; missing/extra objects -> missed/spurious (same as v1)"}
    jdump(res, OUT / "assign_compare" / "assign_compare.json")
    print(json.dumps({k: v for k, v in res.items() if k in ("random", "step1_saved_outputs")}, ensure_ascii=False))
    return res


# ------------------------------------------------------------------ 規模診断
SCALE_VERSIONS = {
    "v1": {"dir": "scale_diag", "sym_x_max": 8.6,
           "note": "scale-cases-v1 (first run). sym7's truth layout overlapped (inner bench pair at x=8.6/11.4 vs stall S1 at x=10): "
                   "a case-construction error; result kept as recorded"},
    "v1.1": {"dir": "scale_diag_v1_1", "sym_x_max": 7.6,
             "note": "scale-cases-v1.1: only the symmetric generator rule changed so that the inner bench pair clears the stall "
                     "(x <= 10 - stall half 1.0 - bench half 1.0 - 0.4 m); irregular cases identical to v1 (same seed and order); "
                     "truth layouts are checked with the existing geometry validator before use"},
}


def scale_cases(version="v1.1"):
    """7台・10台の可動物体（ベンチ＋名前付きの露店1）× 対称／不規則。診断用で、性能が出るまで選び直さない。"""
    sym_x_max = SCALE_VERSIONS[version]["sym_x_max"]
    rng = np.random.default_rng(2026)
    C = []
    anchors = [{"id": "T1", "type": "tree", "x": 5.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 15.0, "z": 5.0},
               {"id": "T3", "type": "tree", "x": 10.0, "z": 8.6}]

    def sym(n):
        objs = []
        pairs = n // 2
        xs = np.linspace(2.0, sym_x_max, pairs)
        for k in range(pairs):
            z = 1.6 if k % 2 == 0 else 3.4
            objs.append({"id": f"b{2 * k + 1}", "type": "bench", "x": round(float(xs[k]), 3), "z": z, "yaw_deg": 0.0 if k % 2 == 0 else 180.0})
            objs.append({"id": f"b{2 * k + 2}", "type": "bench", "x": round(20.0 - float(xs[k]), 3), "z": z, "yaw_deg": 0.0 if k % 2 == 0 else 180.0})
        if n % 2:
            objs.append({"id": f"b{n}", "type": "bench", "x": 10.0, "z": 5.5, "yaw_deg": 0.0})
        return objs

    def irr(n):
        objs = []
        tries = 0
        while len(objs) < n and tries < 5000:
            tries += 1
            x, z = float(rng.uniform(1.5, 18.5)), float(rng.uniform(1.2, 8.8))
            y = float(rng.uniform(0, 360))
            ok = all(math.hypot(x - o["x"], z - o["z"]) > 2.4 for o in objs) and all(math.hypot(x - a["x"], z - a["z"]) > 1.8 for a in anchors)
            if ok:
                objs.append({"id": f"b{len(objs) + 1}", "type": "bench", "x": round(x, 3), "z": round(z, 3), "yaw_deg": round(y, 2)})
        return objs
    for n in (7, 10):
        for kind, fn in (("sym", sym), ("irr", irr)):
            mov = fn(n - 1) + [{"id": "S1", "type": "stall", "x": 10.0 if kind == "sym" else 17.5, "z": 1.8 if kind == "sym" else 8.4, "yaw_deg": 0.0 if kind == "sym" else 200.0}]
            C.append({"case_id": f"scale_{kind}{n}", "anchors": anchors, "movables": mov,
                      "inventory": [{"type": "bench", "count": n - 1, "interchangeable": True},
                                    {"type": "stall", "count": 1, "interchangeable": False, "ids": ["S1"]}]})
    return C


def cmd_scale(args):
    from plaza_backend.spatial import evaluate as EV
    from plaza_backend.spatial import reconstruct as RC
    from plaza_backend.consensus import evaluate2 as EV2
    ver = getattr(args, "scale_version", "v1.1")
    out_dir = OUT / SCALE_VERSIONS[ver]["dir"]
    rows = []
    for case in scale_cases(ver):
        cdir = out_dir / case["case_id"]
        spec = SP.build_public_spec(case["anchors"], case["inventory"])
        truth = [dict(a, role="anchor", draw_front=True) for a in case["anchors"]] + [dict(o, role="movable", draw_front=True) for o in case["movables"]]
        jdump({"objects": truth}, cdir / "truth_layout.json")
        jdump(spec, cdir / "spec.json")
        RD.render_diagram(truth, spec, cdir / "input.png")
        r = {"case": case["case_id"], "n_total_objects": len(truth), "n_movable": len(case["movables"]),
             "by_type": {t: sum(1 for o in truth if o["type"] == t) for t in sorted({o["type"] for o in truth})}}
        r["truth_geometry_violations"] = RC.geometry_violations(truth, spec)
        t0 = time.time()
        obs = EX.extract(str(cdir / "input.png"), spec)
        r["t_extract_s"] = round(time.time() - t0, 3)
        g = RL.grounded_from_observation(obs, spec)
        rs = RL.build_relations(g, spec, {"kind": "image"})
        r["n_relations"] = len(rs["relations"])
        r["relations_by_type"] = {t: sum(1 for x in rs["relations"] if x["type"] == t) for t in sorted({x["type"] for x in rs["relations"]})}
        r["extraction_issues"] = obs["issues"]
        jdump(rs, cdir / "relations.json")
        t0 = time.time()
        ev_ex = EV2.evaluate_extraction(obs, rs, truth, spec, {"issues": []})
        r["t_eval_extract_hungarian_s"] = round(time.time() - t0, 3)
        r["extract_pass"] = ev_ex["pass"]
        r["extract_max_pos_err_m"] = ev_ex["max_pos_err_m"]
        r["relations_within"] = f"{ev_ex['n_relations_within']}/{ev_ex['n_relations']}"
        for level in ("metric", "coarse"):
            t0 = time.time()
            rec = RC.reconstruct(rs, spec, level=level)
            r[f"t_recon_{level}_s"] = round(time.time() - t0, 2)
            r[f"recon_{level}_status"] = rec["status"]
            jdump({k: v for k, v in rec.items() if k not in ("alternatives",)}, cdir / f"recon_{level}.json")
            if rec.get("objects"):
                t0 = time.time()
                evr = EV2.evaluate_reconstruction(rec, rs, truth, spec, {"inventory_unplaced": {}}, level)
                r[f"t_eval_recon_{level}_hungarian_s"] = round(time.time() - t0, 3)
                r[f"recon_{level}_pass"] = evr["pass"]
                r[f"recon_{level}_max_pos_err_m"] = evr["max_pos_err_m"]
                if level == "metric":
                    RD.render_labeled([dict(o, draw_front=True, label=o["id"]) for o in rec["objects"] + rec.get("anchors", [])], spec,
                                      cdir / "recon_metric.png", faint=truth, title=f"{case['case_id']}: 復元（濃）と元配置（薄）")
                    RD.scale_down(cdir / "recon_metric.png", cdir / "recon_metric_small.png", 0.5)
                    (cdir / "recon_metric.png").unlink()
                    n_bench = r["by_type"].get("bench", 0)
                    if n_bench <= 8:
                        t0 = time.time()
                        tm = [o for o in truth if o.get("role") == "movable"]
                        EV.match(tm, rec["objects"], spec)
                        r["t_match_old_permutation_s"] = round(time.time() - t0, 3)
                    else:
                        r["t_match_old_permutation_s"] = None
                        r["old_permutation_note"] = f"not run: {n_bench}! = {math.factorial(n_bench):,} permutations per type"
        rows.append(r)
        print(json.dumps(r, ensure_ascii=False)[:600])
    jdump({"rows": rows, "scale_cases_version": ver, "version_note": SCALE_VERSIONS[ver]["note"],
           "note": "diagnostic only; cases were generated once (seed 2026) and not re-selected for performance; "
                                 "times on this machine (CPU, numpy), recon = step1 recon-opt-v1 unchanged (48 starts x 700 iters)"},
          out_dir / "scale_diag.json")
    return rows


def cmd_unity_export(args):
    """表示確認用: 合意した共有案と規模診断の復元を、既存の配置JSON（SceneState の objects、Unity の SceneDto と同じ項目）へ書き出す。
    既存の正規化・幾何検証（scene.normalize_scene / geometry.validate_scene、reconstruct.geometry_violations 経由）を通す。
    Unity 側の読込は一時複製の専用テストだけで行い、通信・研究 API は使わない。"""
    from plaza_backend.spatial import reconstruct as RC
    out_dir = OUT / "unity_display"
    runs = sorted((OUT / "runs").glob("run_*"))
    run = runs[-1]
    case_by_id = {c["case_id"]: c for c in CASES.cases()}
    items = []
    for cid in ("s2_compatible", "s2_partial"):
        sess = json.loads((run / cid / "structured" / "session.json").read_text(encoding="utf-8"))
        end = sess["end"]
        prop = next(p for p in sess["proposals"] if p["proposal_id"] == end["proposal_id"])
        case = case_by_id[cid]
        spec = SP.build_public_spec(case["anchors"], case["inventory"])
        objs = [dict(a, role="anchor", yaw_deg=0.0) for a in case["anchors"]] + \
               [dict(o, role="movable") for o in prop["layout"]]
        items.append({"name": f"{cid}_{end['proposal_id']}_{end['end_status']}", "source": str((run / cid / "structured" / "session.json").relative_to(ROOT)),
                      "spec": spec, "objs": objs})
    for cid in ("scale_sym10", "scale_irr10"):
        src = OUT / "scale_diag_v1_1" / cid / "recon_metric.json"
        rec = json.loads(src.read_text(encoding="utf-8"))
        spec = json.loads((OUT / "scale_diag_v1_1" / cid / "spec.json").read_text(encoding="utf-8"))
        objs = [dict(a, role="anchor") for a in rec["anchors"]] + [dict(o, role="movable") for o in rec["objects"]]
        items.append({"name": f"{cid}_recon_metric", "source": str(src.relative_to(ROOT)), "spec": spec, "objs": objs})
    rows = []
    for it in items:
        scene = RC.to_scene_json(it["objs"], it["spec"])
        scene.update({"session_id": "", "scene_revision": 0, "catalog_version": "basic-three-v1",
                      "note": "display check only (step2_v1); not a research session state"})
        jdump(scene, out_dir / "scenes" / f"{it['name']}.json")
        viol = RC.geometry_violations(it["objs"], it["spec"])
        rows.append({"name": it["name"], "source": it["source"], "n_objects": len(scene["objects"]),
                     "by_type": {t: sum(1 for o in scene["objects"] if o["type_id"] == t) for t in sorted({o["type_id"] for o in scene["objects"]})},
                     "backend_normalize_validate_violations": viol})
        print(json.dumps(rows[-1], ensure_ascii=False))
    jdump({"rows": rows, "run": str(run.relative_to(ROOT)),
           "note": "format check through the existing backend normalizer/validator; Unity display is checked separately (unity_display/README)"},
          out_dir / "export.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "parse-examples", "assign-compare", "scale", "unity-export", "all"])
    ap.add_argument("--scale-version", default="v1.1", choices=sorted(SCALE_VERSIONS),
                    help="v1 rewrites scale_diag/ (first run, kept); v1.1 writes scale_diag_v1_1/")
    a = ap.parse_args()
    if a.cmd in ("run", "all"):
        cmd_run(a)
    if a.cmd in ("parse-examples", "all"):
        cmd_parse_examples(a)
    if a.cmd in ("assign-compare", "all"):
        cmd_assign_compare(a)
    if a.cmd in ("scale", "all"):
        cmd_scale(a)
    if a.cmd in ("unity-export", "all"):
        cmd_unity_export(a)


if __name__ == "__main__":
    main()
