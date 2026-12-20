"""全履歴LLM方式 FH の公開入力・出力の検証・適用（pw-fh-v12、開発版・未採用）。模擬応答での無送信接続に使う（実 API は呼ばない）。

段階B の FH（consensus_pub の G_full_history）は、固定した 3 台のベンチの全配置を自由座標で返す形式だった。統合版の比較では、提案方式（B など）と
同じ公開環境・同じ編集権限（permissions12）・同じ置き場で比べるため、FH が共通の編集操作を直接組み合わせて返す形式にした（fh-edit-v12）。
  入力（FH に渡すもの）: 敷地・出入口・目印、領域と形の候補、物体（ID・種類・位置・置き場）、置き場（ID・種類・位置・向き）、編集できる操作と上限、
                         公開の発話・提示した案（編集の内容と配置）・反応（明示の受容・反応の欄）、今の配置、巡の番号
  渡さないもの: 人物別の効用関数・推定重み・事後分布・提案方式の内部記録・候補の順位・評価側の私的条件・理想図（check_input で検査する）
  出力: {"status": "proposed"|"no_change"|"no_agreement", "ops": [...], "reason": str|null}。ops は
        {"op":"add_object","type":t,"slot":置き場ID} / {"op":"move_object","id":物体ID,"slot":置き場ID} / {"op":"remove_object","id":物体ID} / {"op":"set_region_variant","id":領域ID,"variant":形の名前}
        自由座標は使わない（座標を書いた時は置き場の座標と一致しなければ無効）
  失敗の扱い: JSON・形式の誤りは 1 巡 2 回まで試す。尽きたら technical_failure で対話を終える。編集が権限・幾何で無効なら再試行せず、その巡は配置なしの提示＋公開の注記（段階B と同じ）
"""
import copy
import hashlib
import json

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_pub import boundary as PB
from . import permissions12 as PM

FH12_VERSION = "pw-fh-v12"
INPUT_KEYS = ("role", "contract", "round", "site", "regions", "objects", "slots", "permission", "history", "proposals", "current_proposal_id")
OUTPUT_STATUS = ("proposed", "no_change", "no_agreement")
CONTRACT = ("公開の履歴（全員の発話・提示した案・反応）と今の配置から、次に提示する配置の編集を提案する。編集は permission の操作だけを、置き場 ID・形の名前・物体 ID で組み合わせる。"
            "1 案の編集は normal_max_edits 以下。自由座標は使わない。出力は JSON {status, ops, reason}。")
FORBIDDEN_EXTRA = ("weights", "posterior", "utility", "records", "candidates", "rank", "private", "ideal", "evaluator", "persona_spec", "conditions_private")


def public_input(spec, state, history, proposals, prof, round_k, current_pid):
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    p = PM.profile(prof)
    regions = []
    for r in sorted(st.regions.values(), key=lambda r: r["id"]):
        regions.append({"id": r["id"], "use": r["use"], "labels": r.get("labels"), "surface": r.get("surface"), "current_variant": r.get("variant"),
                        "variants": {k: v for k, v in (r.get("variants") or {}).items()} if r.get("variants") else None, "shape_now": r.get("shape")})
    ops_allowed = sorted({c.replace(":named", "") for c in p["ops"]})
    return {"role": "FH_v12", "contract": CONTRACT, "round": round_k,
            "site": {"width_m": spec["site"]["width_m"], "depth_m": spec["site"]["depth_m"], "entries": spec["site"].get("entries"), "landmarks": spec["site"].get("landmarks")},
            "regions": regions, "objects": [{"id": o["id"], "type": o["type"], "x": o["x"], "z": o["z"], "yaw_deg": o.get("yaw_deg", 0.0), "slot": o.get("slot")} for o in sorted(st.objects.values(), key=lambda o: o["id"])],
            "slots": [{"id": s["id"], "for_type": s.get("for_type", "bench"), "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0), "family": s.get("family")} for s in spec.get("slots") or []],
            "permission": {"operations": ops_allowed, "normal_max_edits": p["normal_max_edits"], "max_count": {t: v.get("max_count") for t, v in spec["edit_permission"]["types"].items()},
                           "note": "型を限った 3 編集は、提案方式の記録（名指しの対象）に依るので FH には渡さない"},
            "history": copy.deepcopy(history), "proposals": copy.deepcopy(proposals), "current_proposal_id": current_pid}


def check_input(inp, markers=()):
    """FH の入力の境界: 決められた鍵だけ、禁止の鍵（段階B の denylist と v12 の追加）がない、私的条件の文字列がない。"""
    extra = sorted(set(inp) - set(INPUT_KEYS))
    keys = {k for _, k in PB._walk_keys(inp)}
    deny = sorted(k for k in keys if k in PB.PRIVATE_KEY_DENYLIST or any(f == k for f in FORBIDDEN_EXTRA))
    text = json.dumps(inp, ensure_ascii=False)
    hits = [hashlib.sha256(m.encode()).hexdigest()[:12] for m in markers if m and m in text]
    return {"ok": not extra and not deny and not hits, "extra_keys": extra, "denied_keys": deny, "private_marker_hits": hits}


def parse_output(text):
    """JSON と形式の検査。戻り値: (出力 or None, 誤りの種類 or None)。"""
    try:
        d = json.loads(text) if isinstance(text, str) else text
    except Exception:
        return None, "invalid_json"
    if not isinstance(d, dict) or d.get("status") not in OUTPUT_STATUS:
        return None, "schema_status"
    ops = d.get("ops") or []
    if not isinstance(ops, list):
        return None, "schema_ops"
    for o in ops:
        if not isinstance(o, dict) or o.get("op") not in ("add_object", "move_object", "remove_object", "set_region_variant"):
            return None, "schema_op"
        need = {"add_object": ("type", "slot"), "move_object": ("id", "slot"), "remove_object": ("id",), "set_region_variant": ("id", "variant")}[o["op"]]
        if any(o.get(k) in (None, "") for k in need):
            return None, f"schema_missing:{o['op']}"
    if d["status"] != "proposed" and ops:
        return None, "schema_ops_with_non_proposal"
    return {"status": d["status"], "ops": ops, "reason": d.get("reason")}, None


def apply_output(scene, state, out, prof, violations=None):
    """編集を置き場の座標で埋め、権限・適用・幾何を検査する。戻り値: {ok, state, ops, failure, detail}。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    if out["status"] != "proposed":
        return {"ok": True, "state": st, "ops": [], "failure": None, "detail": out["status"]}
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    ops = []
    for o in out["ops"]:
        o = dict(o)
        if o["op"] in ("add_object", "move_object"):
            s = slots.get(o["slot"])
            if s is None:
                return {"ok": False, "state": st, "ops": out["ops"], "failure": "edit_invalid", "detail": [f"no_public_slot:{o['slot']}"]}
            if ("x" in o and abs(o["x"] - s["x"]) > 1e-6) or ("z" in o and abs(o["z"] - s["z"]) > 1e-6):
                return {"ok": False, "state": st, "ops": out["ops"], "failure": "edit_invalid", "detail": [f"coordinates_differ_from_slot:{o['slot']}"]}
            o.update(x=s["x"], z=s["z"], yaw_deg=s.get("yaw_deg", 0.0))
        ops.append(o)
    ops = PM.assign_ids(st, ops)
    chk = PM.check(scene, st, ops, prof, ())
    if not chk["ok"]:
        return {"ok": False, "state": st, "ops": ops, "failure": "edit_invalid", "detail": chk["reasons"]}
    new, log = SW.apply_edits(scene, st, ops)
    bad = [l for l in log if l["result"] != "applied"]
    if bad:
        return {"ok": False, "state": st, "ops": ops, "failure": "edit_rejected", "detail": [l.get("reason") for l in bad]}
    v = (violations or (lambda sc, s: sc.geometry_violations(s)))(scene, new)
    if v:
        return {"ok": False, "state": st, "ops": ops, "failure": "geometry_violation", "detail": v}
    return {"ok": True, "state": new, "ops": ops, "failure": None, "detail": None}


def run_fh12(scene, rounds, responder, prof, markers=(), attempts=2, saved_log=None, max_proposals=10, violations=None):
    """固定した公開の発話（rounds: [{round, utterances:[{person,text,reaction?}]}]）の上で、FH の提案を巡ごとに作って適用する。
    responder(input, attempt) → 文字列。saved_log があれば、その巡の保存した出力を再生し、responder を呼ばない（保存と再開）。"""
    st = scene.initial_state()
    history, proposals, log = [], [], []
    calls = 0
    pid = "P000"
    term = None
    for k, rd in enumerate(rounds):
        for u in rd["utterances"]:
            history.append({"round": rd["round"], "speaker": u["person"], "text": u["text"], "reaction_to": pid if u.get("reaction") else None, "reaction_choice": u.get("reaction")})
        persons = sorted({u["person"] for r_ in rounds for u in r_["utterances"]})
        acc = {u["person"] for u in rd["utterances"] if u.get("reaction") == "accept"}
        if pid != "P000" and acc >= set(persons):
            term = {"reason": "all_explicit_accept", "proposal_id": pid, "round": rd["round"]}
            log.append({"round": rd["round"], "terminated": term})
            break
        if len(proposals) >= max_proposals:
            term = {"reason": "max_proposals"}
            break
        inp = public_input(scene.spec, st, history, proposals, prof, k, pid)
        bound = check_input(inp, markers)
        rec = {"round": rd["round"], "input_sha": hashlib.sha256(json.dumps(inp, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16], "boundary": bound, "attempts": []}
        out, err = None, None
        replay = saved_log[k] if saved_log is not None and k < len(saved_log) and saved_log[k].get("round") == rd["round"] and "attempts" in saved_log[k] else None
        for a in range(attempts):
            if replay is not None:
                raw = replay["attempts"][a]["raw"] if a < len(replay["attempts"]) else None
            else:
                calls += 1
                raw = responder(inp, a)
            if raw is None:
                rec["attempts"].append({"raw": None, "error": "no_output"})
                err = "no_output"
                continue
            out, err = parse_output(raw)
            rec["attempts"].append({"raw": raw, "error": err})
            if out is not None:
                break
        rec["replayed"] = replay is not None
        if out is None:
            term = {"reason": "technical_failure", "round": rd["round"], "failure": err}
            rec["terminated"] = term
            log.append(rec)
            break
        res = apply_output(scene, st, out, prof, violations)
        nid = f"P{len(proposals) + 1:03d}"
        if res["ok"]:
            st = res["state"]
            proposals.append({"proposal_id": nid, "base_proposal_id": pid, "has_layout": True, "ops": res["ops"], "status": out["status"], "physical_key": CA.physical_key(st)})
        else:
            proposals.append({"proposal_id": nid, "base_proposal_id": pid, "has_layout": False, "notice": f"提案の編集が無効（{res['failure']}）", "physical_key": CA.physical_key(st)})
        pid = nid
        rec.update(output=out, applied=res["ok"], failure=res["failure"], detail=res["detail"], proposal_id=nid, physical_key_after=CA.physical_key(st))
        log.append(rec)
    return {"version": FH12_VERSION, "proposals": proposals, "log": log, "terminated": term, "final_state": st.to_json(), "responder_calls": calls}
