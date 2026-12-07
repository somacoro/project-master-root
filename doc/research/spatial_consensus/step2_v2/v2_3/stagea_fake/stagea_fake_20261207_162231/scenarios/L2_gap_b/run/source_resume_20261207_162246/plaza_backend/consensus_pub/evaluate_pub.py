"""評価者 E（評価専用）。私的理想・私的条件・利用者役の生出力・支援側の記録を読み、評価専用の結果を出す。
結果・採点・私的条件を支援側の生成・修正へ戻さない（この関数は支援側のどこからも呼ばれない）。

出す列（合計だけで合意と呼ばないよう分ける。比較計画 §4）:
  各ラウンド×人物: 案の状態、公開反応、私的条件の充足（E のみ）、受容と私的条件の不一致、理想との差（平均・最大、代理指標）、
                   公開希望の充足数（支援側の表を転記）。
  忠実度（RES-04 の点検の最小版）:
    記録の忠実度 … 支援側に形成された本人の希望・不可条件・許容条件が、本人の理想配置（JSON）で成り立つか。交換可能な物体は
                   「本人の記録が最も多く成り立つ対応」で評価する（評価専用の対応で、対話中の ID を付け替えない）。
    画像経由     … 同じ判定を、本人の理想図からステップ1の抽出器で読んだ配置でも行う（P／E 側での画像基盤の利用）。
    反応の忠実度 … accept と私的条件の充足の一致。accept なのに私的条件を満たさない、満たすのに accept しない、を分けて数える。
  忠実度の違反は除外しない（成績に都合よく除かない方針。比較計画 §3）。
v2.1（2026-12-07、RES-04/06 の草案）: 受容方針（policy）を引数にし、方針への違反だけを違反として数える。不一致の4区分は方針と別に
  残す。採用前なので、4通りの方針（必要条件か・充足時の受容が必須か）すべての違反数も並べる。無回答は原因（P の技術失敗・意図的な
  無発話・act 上限で落ちた反応・反応なしの発話）を分けて数える（p_turns を渡したとき）。次の列は自動では評価しない（未評価と明記）:
  P の発話が本人の私的根拠に沿うか（E の判断・著者の抜き取りが必要）。I が公開発話を正しく記録したかは gold がある開発発話だけ。
"""
import copy
import itertools

from ..consensus import compromise as V1
from ..consensus.assign import match_hungarian
from ..consensus.prefs import item_slots
from .generator_pub import scene_from_public

SAT_TOL = V1.PARAMS["sat_tol"]
DEFAULT_POLICY = {"version": "p-accept-policy-v1-draft", "accept_requires_condition": True, "accept_required_when_condition": False,
                  "note": "draft (not adopted): the private condition is necessary for acceptance; accepting a satisfying proposal is optional"}
POLICY_VARIANTS = {f"requires={a}|required_when_ok={b}": {"accept_requires_condition": a, "accept_required_when_condition": b}
                   for a in (True, False) for b in (True, False)}


def policy_violation(category, policy):
    """反応と私的条件の4区分 → 方針への違反か（方針が無ければ違反と呼ばない）。"""
    if category == "accept_but_private_not_ok":
        return bool(policy["accept_requires_condition"])
    if category == "not_accept_but_private_ok":
        return bool(policy["accept_required_when_condition"])
    return False


def _items(records, kind, key):
    return [{"id": r[key], "kind": kind, "weight": 1.0, "components": r["components"], "slots": item_slots(r["components"])}
            for r in records]


def _person_records(store_snap, person):
    out = {}
    for table, kind, key in (("wishes", "wish", "wish_id"), ("hard_limits", "hard", "limit_id"), ("accept_conds", "accept", "cond_id")):
        recs = [r for r in store_snap[table].values() if r["owner"] == person and r["status"] == "active"]
        out[kind] = _items(recs, kind, key)
    return out


def _layouts_from_ideal(scene, ideal_objs):
    """理想配置（本人の ID）→ 共有 ID の配置の候補（交換可能な物体の全対応。件数が合わない種類は対応できる範囲で）。"""
    by_type = {}
    for o in ideal_objs:
        by_type.setdefault(o["type"], []).append(o)
    fixed = []
    for i in scene.named:
        cand = [o for o in ideal_objs if o["id"] == i]
        if cand:
            fixed.append({"id": i, "type": scene.movables[i], "x": cand[0]["x"], "z": cand[0]["z"], "yaw_deg": cand[0]["yaw_deg"]})
    per_type = []
    for t, shared in sorted(scene.groups.items()):
        ideal = by_type.get(t, [])
        if len(ideal) < len(shared):
            ideal = ideal + [None] * (len(shared) - len(ideal))
        per_type.append([(t, shared, perm) for perm in itertools.permutations(ideal, len(shared))])
    for combo in itertools.product(*per_type) if per_type else [()]:
        lay = list(fixed)
        ok = True
        for t, shared, perm in combo:
            for sid, o in zip(shared, perm):
                if o is None:
                    ok = False
                    break
                lay.append({"id": sid, "type": t, "x": o["x"], "z": o["z"], "yaw_deg": o["yaw_deg"]})
        if ok:
            yield lay


def record_fidelity(scene, store_snap, person, ideal_objs):
    items = _person_records(store_snap, person)
    flat = [it for v in items.values() for it in v]
    if not flat:
        return {"n_records": 0, "satisfied_on_ideal": 0, "records": []}
    best = None
    for lay in _layouts_from_ideal(scene, ideal_objs):
        res = V1.evaluate_items(scene, {person: flat}, lay, SAT_TOL)[person]
        n = sum(r["satisfied"] for r in res)
        if best is None or n > best[0]:
            best = (n, res)
    if best is None:
        return {"n_records": len(flat), "satisfied_on_ideal": None, "records": [], "note": "ideal lacks objects for the shared groups"}
    return {"n_records": len(flat), "satisfied_on_ideal": best[0],
            "records": [{"id": r["id"], "kind": r["kind"], "satisfied_on_ideal": r["satisfied"]} for r in best[1]],
            "note": "interchangeable objects matched to maximise the number of the person's records that hold on the ideal "
                    "(evaluation-only correspondence; dialogue IDs are not changed)"}


def evaluate_session(snap, persons_private, p_raw_log=None, image_layouts=None, policy=None, p_turns=None):
    """snap: 支援側の保存記録。persons_private: {p: {"ideal", "conditions": {"desc", "fn"}}}（E のみ）。
    image_layouts: {p: 本人の理想図から抽出した配置（本人の ID）}（P／E 側の画像基盤）。
    policy: 受容方針（既定 DEFAULT_POLICY、採用前の草案）。p_turns: {(round, person): P の手番の状態}（v2.1 のランナーが渡す）。"""
    policy = policy or DEFAULT_POLICY
    scene = scene_from_public(snap["scene_public"])
    spec = snap["scene_public"]["spec"]
    anchors = spec["fixed_anchors"]
    rows = []
    reaction_fid = {"accept_and_private_ok": 0, "accept_but_private_not_ok": 0, "not_accept_but_private_ok": 0,
                    "not_accept_and_private_not_ok": 0, "no_layout": 0, "cases": []}
    for summ in snap["rounds"]:
        prop = next(p for p in snap["proposals"] if p["proposal_id"] == summ["proposal_id"])
        lay = prop.get("layout")
        for p, priv in sorted(persons_private.items()):
            pp = (prop.get("per_person") or {}).get(p) or {}
            resp = summ["reactions"].get(p)
            r = {"round": summ["round"], "proposal_id": prop["proposal_id"], "proposal_status": prop["status"], "person": p,
                 "reaction": resp}
            if lay:
                ok = bool(priv["conditions"]["fn"](lay, anchors))
                mt = match_hungarian([dict(o, role="movable") for o in priv["ideal"]], lay, spec)
                errs = [x["pos_err_m"] for x in mt["pairs"]]
                r.update({"private_condition_ok": ok, "ideal_diff_mean_m": round(sum(errs) / len(errs), 3) if errs else None,
                          "ideal_diff_max_m": round(max(errs), 3) if errs else None,
                          "public_wishes_satisfied": pp.get("wishes_satisfied"), "public_wishes_active": pp.get("wishes_active"),
                          "accept_vs_private": ("accept_and_private_ok" if resp == "accept" and ok else
                                                "accept_but_private_not_ok" if resp == "accept" else
                                                "not_accept_but_private_ok" if ok else "not_accept_and_private_not_ok")})
                reaction_fid[r["accept_vs_private"]] += 1
                if r["accept_vs_private"] in ("accept_but_private_not_ok", "not_accept_but_private_ok"):
                    reaction_fid["cases"].append({"proposal_id": prop["proposal_id"], "person": p, "reaction": resp,
                                                  "private_condition_ok": ok})
            else:
                reaction_fid["no_layout"] += 1
            rows.append(r)
    fid = {}
    for p, priv in sorted(persons_private.items()):
        fid[p] = {"on_ideal_json": record_fidelity(scene, snap["store"], p, priv["ideal"])}
        if image_layouts and image_layouts.get(p):
            fid[p]["on_ideal_image_extraction"] = record_fidelity(scene, snap["store"], p, image_layouts[p])
    for r in rows:
        if "accept_vs_private" in r:
            r["policy_violation"] = policy_violation(r["accept_vs_private"], policy)
        if p_turns is not None and r["reaction"] == "no_response":
            r["no_response_cause"] = (p_turns.get((r["round"], r["person"])) or {}).get("cause", "unknown")
    cats = [r["accept_vs_private"] for r in rows if "accept_vs_private" in r]
    acceptance_policy = {"policy": policy, "violations": sum(policy_violation(c, policy) for c in cats), "n_with_layout": len(cats),
                         "violations_by_variant": {k: sum(policy_violation(c, v) for c in cats) for k, v in POLICY_VARIANTS.items()},
                         "note": "mismatch categories are kept separately; only mismatches the policy forbids are violations"}
    no_resp = {}
    for r in rows:
        if r["reaction"] == "no_response":
            k = r.get("no_response_cause", "not_given")
            no_resp[k] = no_resp.get(k, 0) + 1
    unevaluated = {"p_utterance_follows_private_grounds": "not evaluated automatically (needs E judgement / author spot check; "
                                                          "human_checks unchanged)"}
    return {"rows": rows, "end": copy.deepcopy(snap["end"]), "record_fidelity": fid, "reaction_fidelity": reaction_fid,
            "acceptance_policy": acceptance_policy, "no_response_causes": no_resp, "not_evaluated": unevaluated,
            "p_raw_outputs_logged": len(p_raw_log or []),
            "columns_note": "private_condition_ok / accept_vs_private / ideal_diff / record fidelity are evaluator-only; "
                            "they are never passed back to the support side"}
