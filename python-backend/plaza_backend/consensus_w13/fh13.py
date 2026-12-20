"""全履歴LLM方式 FH の公開入力・終了判定・編集の検証（pw-fh-v13、開発版・未採用）。模擬応答だけで動かす（実 API は呼ばない）。

v12（fh12）との違い
  1. 編集の検証は提案方式の候補生成と同じ関数（fhops13.validate_fh_ops → permissions13.apply13。前半の共通権限・置き場・幾何・個体別の制限・屋根・ステージ・舗装の規則）
  2. 入力は fhops13.op_spec_for_fh（種類ごとの寸法・形・権限・移動と撤去ができる物体・空いた置き場）と、置き場の座標・向き・族、領域の形の候補、過去の提示案の配置（物体 ID・種類・位置・向き・置き場、領域の形）と編集・反応
  3. 終了判定: 同じ最新有効案（実際に提示した配置のある案。有効な現状維持 no_change を含む）への全員の明示受容だけで合意終了。
     無効な編集・配置のない出力（no_agreement）・技術失敗の案は有効案にしない。直前の提示が配置のない案だった巡の受容は、どの案の受容にも数えない（反応を無効な案の ID に付け替えない）。
     旧案への受容・条件付き受容・保留・受容と変更要求の併存は数えない。初期配置（P000）は提示案ではないので、受容しても終了しない
  4. 入力の境界の検査（決められた鍵・禁止の鍵・私的条件の文字列・提案方式の内部情報）に不合格なら、応答関数を呼ぶ前に止める（boundary_stop）。v12 の固定の成功値は使わない
  5. 保存した出力の再生は、巡・試行・入力ハッシュが一致する時だけ（一致しなければ再生しない）
"""
import copy
import hashlib
import json

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_pub import boundary as PB
from ..consensus_w12 import fh12 as FH12
from . import fhops13 as FO
from . import permissions13 as P13

FH13_VERSION = "pw-fh-v13"
INPUT_KEYS = ("role", "contract", "round", "site", "regions", "objects", "slots", "operations", "history", "proposals", "current_proposal_id", "latest_valid_proposal_id")
FORBIDDEN_EXTRA = FH12.FORBIDDEN_EXTRA + ("method", "mode", "scores", "selected", "top_candidates", "person_model", "expected_weights", "hypotheses")
CONTRACT = ("公開の履歴（全員の発話・提示した案と配置・反応）と今の配置から、次に提示する配置の編集を提案する。編集は operations の操作だけを、置き場 ID・形の名前・物体 ID で組み合わせる。"
            "1 案の編集は normal_max_edits 以下。自由座標・自由な向きは使わない。追加する物体の ID は書かない。出力は JSON {status, ops, reason}（status は proposed・no_change・no_agreement）。")
REACTIONS = ("accept", "conditional_accept", "hold", "reject", "accept_with_change", None)


def _layout(st):
    return {"objects": [{"id": o["id"], "type": o["type"], "x": o["x"], "z": o["z"], "yaw_deg": o.get("yaw_deg", 0.0), "slot": o.get("slot")} for o in sorted(st.objects.values(), key=lambda o: o["id"])],
            "regions": {r["id"]: r.get("variant") for r in sorted(st.regions.values(), key=lambda r: r["id"]) if r.get("variants")}}


def public_input(scene, state, history, proposals, round_k, current_pid, latest_valid_pid):
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    spec = scene.spec
    regions = [{"id": r["id"], "use": r["use"], "labels": r.get("labels"), "surface": r.get("surface"), "current_variant": r.get("variant"), "variants": copy.deepcopy(r.get("variants")) if r.get("variants") else None,
                "shape_now": copy.deepcopy(r.get("shape"))} for r in sorted(st.regions.values(), key=lambda r: r["id"])]
    return {"role": "FH_v13", "contract": CONTRACT, "round": round_k,
            "site": {"width_m": spec["site"]["width_m"], "depth_m": spec["site"]["depth_m"], "entries": spec["site"].get("entries"), "landmarks": spec["site"].get("landmarks")},
            "regions": regions, "objects": _layout(st)["objects"],
            "slots": [{"id": s["id"], "for_type": s.get("for_type", "bench"), "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0), "family": s.get("family")} for s in spec.get("slots") or []],
            "operations": dict(FO.op_spec_for_fh(scene, st), geometry_details=geometry_details(scene)), "history": copy.deepcopy(history), "proposals": copy.deepcopy(proposals), "current_proposal_id": current_pid, "latest_valid_proposal_id": latest_valid_pid}


def geometry_details(scene):
    """提案方式の幾何検査と同じ規則の公開の説明（屋根の支柱と被覆、ステージの向きと正面、木・机の寸法、芝生と舗装の重なり）。数値は registry13 の研究者の設定から作る。"""
    g = ((scene.spec.get("rules13") or {}).get("settings")) or {}
    rf, sg = g.get("roof") or {}, g.get("stage") or {}
    return {"roof": {"cover_m": list(rf.get("dims_m") or []), "posts": f"四隅に {rf.get('post_m')} m 角の支柱（被覆の角から {rf.get('post_inset_m')} m 内側）。支柱は他の物体と重ならず、ベンチの正面の余地を塞ぐとそのベンチは使えない",
                     "covered_rule": "ベンチ・机の外形の四隅と中心が同じ一つの屋根の被覆の中にある時だけ屋根の下に数える", "not_under": "木の中心から %s m 以内・ステージ・芝生の上・他の屋根と重なる位置には置けない" % rf.get("tree_clear_m")},
            "stage": {"dims_m": list(sg.get("dims_m") or []), "front": "向き yaw の側が正面（ベンチと同じ）。置き場ごとに向きが決まっている（中央向き・外向き）", "link_rule": f"正面の帯（奥行き {sg.get('front_depth_m')} m）の {sg.get('link_min_ratio')} 以上が中央の利用空間に入ると、中央とつながる"},
            "lawn_paving": "舗装の領域と芝生の領域は重ねられない（両方の形の切替で 2 編集）", "yaw": "置き場の向きをそのまま使う（変えられない）"}


def check_input(inp, markers=()):
    """実際の入力の検査（固定の成功値ではない）。"""
    extra = sorted(set(inp) - set(INPUT_KEYS))
    keys = {k for _, k in PB._walk_keys(inp)}
    deny = sorted(k for k in keys if k in PB.PRIVATE_KEY_DENYLIST or k in FORBIDDEN_EXTRA)
    text = json.dumps(inp, ensure_ascii=False)
    hits = [hashlib.sha256(m.encode()).hexdigest()[:12] for m in markers if m and m in text]
    return {"ok": not extra and not deny and not hits, "extra_keys": extra, "denied_keys": deny, "private_marker_hits": hits, "input_sha": hashlib.sha256(json.dumps(inp, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]}


def parse_output(text):
    try:
        d = json.loads(text) if isinstance(text, str) else text
    except Exception:
        return None, "invalid_json"
    if not isinstance(d, dict) or d.get("status") not in FH12.OUTPUT_STATUS:
        return None, "schema_status"
    ops, err = FO.parse_ops(d.get("ops") or [])
    if ops is None:
        return None, err
    if d["status"] != "proposed" and ops:
        return None, "schema_ops_with_non_proposal"
    return {"status": d["status"], "ops": ops, "reason": d.get("reason")}, None


def termination(round_utts, persons, latest_presented, proposals):
    """終了判定。latest_presented: 直前に提示した案（dict）。戻り値: (終了の理由 or None, 内訳)。"""
    lp = latest_presented
    detail = {"latest_presented": lp["proposal_id"] if lp else None, "latest_presented_valid": bool(lp and lp.get("valid")), "reactions": {}}
    for u in round_utts:
        tgt = u.get("reaction_to") or (lp["proposal_id"] if lp else None)
        detail["reactions"][u["person"]] = {"reaction": u.get("reaction"), "reaction_to": tgt}
    if lp is None or lp["proposal_id"] == "P000":
        return None, dict(detail, why="提示した案がない（初期配置への受容では終わらない）")
    if not lp.get("valid"):
        return None, dict(detail, why="直前の提示は配置のない案（無効・no_agreement・技術失敗）。この巡の受容はどの案の受容にも数えない")
    ok = {p: (detail["reactions"].get(p) or {}).get("reaction") == "accept" and (detail["reactions"].get(p) or {}).get("reaction_to") == lp["proposal_id"] for p in persons}
    if all(ok.values()):
        return "all_explicit_accept", dict(detail, why=f"最新有効案 {lp['proposal_id']} への全員の明示受容")
    return None, dict(detail, why="全員の明示受容ではない（" + ", ".join(f"{p}:{(detail['reactions'].get(p) or {}).get('reaction')}→{(detail['reactions'].get(p) or {}).get('reaction_to')}" for p in persons) + "）")


def run_fh13(scene, rounds, responder, persons=None, markers=(), attempts=2, saved_log=None, max_proposals=10, extra_input=None):
    """固定の公開の発話（rounds: [{round, utterances:[{person, text, reaction?, reaction_to?}]}]）の上で、FH の提案を巡ごとに作って適用する。
    responder(input, attempt) → 文字列。extra_input は境界の検査の対照用（入力に混ぜる辞書）。"""
    persons = persons or sorted({u["person"] for r_ in rounds for u in r_["utterances"]})
    st = scene.initial_state()
    led = P13.IdLedger.from_history(scene.spec, [st])
    history, proposals, log = [], [], []
    calls, term = 0, None
    presented = None                                    # 直前に提示した案
    latest_valid = None
    for k, rd in enumerate(rounds):
        for u in rd["utterances"]:
            history.append({"round": rd["round"], "speaker": u["person"], "text": u["text"], "reaction": u.get("reaction"), "reaction_to": u.get("reaction_to") or (presented["proposal_id"] if presented else None)})
        reason, det = termination(rd["utterances"], persons, presented, proposals)
        if reason:
            term = {"reason": reason, "proposal_id": presented["proposal_id"], "round": rd["round"], "detail": det}
            log.append({"round": rd["round"], "terminated": term})
            break
        if len(proposals) >= max_proposals:
            term = {"reason": "max_proposals"}
            break
        inp = public_input(scene, st, history, [{k_: v for k_, v in p.items() if k_ != "_state"} for p in proposals], k, presented["proposal_id"] if presented else "P000", latest_valid["proposal_id"] if latest_valid else None)
        if extra_input:
            inp.update(copy.deepcopy(extra_input))
        bound = check_input(inp, markers)
        rec = {"round": rd["round"], "termination_check": det, "input_sha": bound["input_sha"], "boundary": bound, "attempts": [], "responder_called": False}
        if not bound["ok"]:
            term = {"reason": "boundary_stop", "round": rd["round"], "detail": {k_: bound[k_] for k_ in ("extra_keys", "denied_keys", "private_marker_hits")}}
            rec["terminated"] = term
            log.append(rec)
            break
        replay = None
        if saved_log is not None and k < len(saved_log) and saved_log[k].get("round") == rd["round"] and "attempts" in saved_log[k]:
            replay = saved_log[k] if saved_log[k].get("input_sha") == bound["input_sha"] else None
            rec["replay_rejected_input_mismatch"] = replay is None
        out, err = None, None
        for a in range(attempts):
            if replay is not None:
                raw = replay["attempts"][a]["raw"] if a < len(replay["attempts"]) else None
            else:
                calls += 1
                rec["responder_called"] = True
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
        nid = f"P{len(proposals) + 1:03d}"
        if out is None:
            proposals.append({"proposal_id": nid, "base_proposal_id": latest_valid["proposal_id"] if latest_valid else "P000", "kind": "technical_failure", "valid": False, "has_layout": False, "notice": "技術失敗（提案なし）"})
            term = {"reason": "technical_failure", "round": rd["round"], "failure": err}
            rec.update(terminated=term, proposal_id=nid)
            log.append(rec)
            break
        if out["status"] == "no_agreement":
            p = {"proposal_id": nid, "base_proposal_id": latest_valid["proposal_id"] if latest_valid else "P000", "kind": "no_agreement", "valid": False, "has_layout": False, "notice": "FH が合意案を出さなかった（配置なし）", "reason": out.get("reason")}
        elif out["status"] == "no_change":
            p = {"proposal_id": nid, "base_proposal_id": latest_valid["proposal_id"] if latest_valid else "P000", "kind": "no_change", "valid": True, "has_layout": True, "ops": [], "layout": _layout(st), "physical_key": CA.physical_key(st), "reason": out.get("reason")}
        else:
            res = FO.validate_fh_ops(scene, st, out["ops"], ledger=led)
            if res["ok"]:
                st = res["state"]
                led = led.with_state(st)
                p = {"proposal_id": nid, "base_proposal_id": latest_valid["proposal_id"] if latest_valid else "P000", "kind": "proposed", "valid": True, "has_layout": True, "ops": res["ops"], "layout": _layout(st), "physical_key": CA.physical_key(st), "reason": out.get("reason")}
            else:
                p = {"proposal_id": nid, "base_proposal_id": latest_valid["proposal_id"] if latest_valid else "P000", "kind": "invalid", "valid": False, "has_layout": False, "notice": f"提案の編集が無効（{res['failure']}）",
                     "failure": res["failure"], "detail": res["detail"] if res["stage"] != "geometry" else sorted({v["kind"] for v in res["detail"]}), "ops_proposed": out["ops"]}
        proposals.append(p)
        presented = p
        if p["valid"]:
            latest_valid = p
        rec.update(output=out, proposal=p["proposal_id"], kind=p["kind"], valid=p["valid"], physical_key_after=CA.physical_key(st))
        log.append(rec)
    return {"version": FH13_VERSION, "proposals": proposals, "log": log, "terminated": term, "final_state": st.to_json(), "responder_calls": calls, "latest_valid": latest_valid["proposal_id"] if latest_valid else None}
