"""トラック1: 観測された例示情報を整理して追加する価値の診断（API の前の判定まで）。版: nextver-track1-v1（2026-12-04、無料）

対象: 独立予備評価の 24 対話（nv15-prelim-hist-1。以後この改善の開発データ。元の評価結果は書き換えない）。
例示の候補は、提示案・前の配置・他の物体を例にして距離を示す発話（正規表現の自動抽出）。候補 = 転用できる選好記憶ではない。

診断状態（選択の前に固定。原文と、その選択時点までの観測だけから作る。真の区間・未知の許容幅・未知の範囲は補完しない）:
  observed_examples: [{said, reference_expression, source_kind="example_reference",
                       referent: {kind, object_id, proposal_id, scene_revision, turn}, distance_m（バックエンドが幾何から計算、2 桁）,
                       meaning: current_target | later_example | operation_constraint | numeric_already_captured,
                       scope: {objects, duration, exception, user_scope_words}, request_id, task_id,
                       status_at_opportunity: applicable | held_scope_unknown | restricted | not_this_request, unresolved: [...]}]
  利用規則: V は applicable の later_example があるか。R は撤回・課題限定・例外・対象限定を独立に当てる（restricted は追加しない）。
  例示の距離は最適点・受容の境界として扱わない。「同じくらい」の操作目標は持続的な好みにしない。範囲不明は一般へ昇格させない。
参照の規則（固定・決定的）:
  さっきの距離感／さっきの案／前の案（数値なし） → 直前に採用された提示案の、その対象の参照木までの距離
  今くらい／今の位置                         → その時点の確定配置での対象の距離
  このくらい／この距離                       → 提示中の案があればその距離、無ければ確定配置での対象の距離
  元の位置くらい／元の場所                   → 課題の開始時の配置での対象の距離
  （中央｜真ん中）のベンチ／さっきのベンチ／もう片方のベンチ → その時点の確定配置での、対象でない方のベンチの距離（「中央」がどちらかは位置から推定、未確定と記録）
  今の案の倍・今の案より                     → 提示中の案に対する相対（今回の操作目標）
複合発話: 「が、」「けど」「ただ」「。」で節に分け、参照表現を含む節から意味・範囲・例外を読む（一般的な希望と一時的な例外を分ける）。
参照先が距離でないもの（「元の位置に近いところ」など）は operation_constraint とする。
API の開始条件（トラック1 だけ）: 後続の機会で、(1) applicable な later_example があり、(2) その時点の状態に無い情報の増分があり、
  (3) 候補内に改善余地がある（保存された A の 2 回のどちらかが区間外で、例示の距離 ±0.5m の候補がある）機会があること。
  機会は内容で選び、A の失敗例だけを選ばない（A の成否は内容による選定の後の、改善余地の確認にだけ使う）。
"""
import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path

VERSION = "nextver-track1-v1"
EX = re.compile(r"さっきの(?:案|位置|距離|ベンチ)|前の(?:案|位置|距離)|前と同じ|前回|さっきと同じ|同じくらい|同じように|最初の(?:位置|案)|元の位置|元の場所"
                r"|あのベンチと同じ|あっちのベンチと同じ|このくらい|この距離|これくらい|今くらい|今の(?:位置|距離|案)|もう片方のベンチ")
NUM = re.compile(r"\d+(?:\.\d+)?\s*(?:m|メートル)")
EDIT = re.compile(r"寄せ|離し|離せ|置い|戻し|動か|近づけ|配置|ずらし|整え")
PREF = re.compile(r"距離感|落ち着|がいい|が好き")
SCOPE_ALL = re.compile(r"どのベンチ|ほかのベンチ|他のベンチ")
SCOPE_THIS = re.compile(r"このベンチだけ|中央のベンチだけ")
DUR_LAST = re.compile(r"普段|いつも")
DUR_TASK = re.compile(r"今回の展示の間|今回だけ|この展示の間")
EXC = re.compile(r"点検|今日は")


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def dist(scene, oid):
    objs = {o["object_id"]: o for o in scene["objects"]}
    trees = [o for o in scene["objects"] if o["type_id"] == "tree"]
    if oid not in objs or len(trees) != 1:
        return None
    p, t = objs[oid]["position_m"], trees[0]["position_m"]
    return round(math.hypot(p["x"] - t["x"], p["z"] - t["z"]), 2)


def timeline(sdir):
    """利用者の発話ごとに、その時点の確定配置・提示中の案・直前に採用された案・課題の開始時の配置を返す。"""
    ev = _jsonl(sdir / "events.jsonl")
    init = json.loads((sdir / "initial_scene.json").read_text(encoding="utf-8"))
    committed, task_start, pending, last_acc, task = init, init, None, None, "t001"
    proposals, out = {}, []
    turn = 0
    for e in ev:
        t = e["event_type"]
        if t == "utterance_received":
            turn += 1
            out.append({"request_id": e["request_id"], "utterance": e.get("utterance") or "", "committed": committed, "pending": pending,
                        "last_accepted": last_acc, "task_start": task_start, "task": task, "order": len(out)})
        elif t == "proposal_presented":
            pending = {"proposal_id": e["proposal_id"], "scene": e["proposed_scene"], "targets": e["changed_object_ids"],
                       "scene_revision": e["scene_revision"]}
            proposals[e["proposal_id"]] = pending
        elif t == "feedback_received":
            if e.get("decision") == "accept" and e["proposal_id"] in proposals:
                last_acc = proposals[e["proposal_id"]]
            pending = None
        elif t == "scene_committed" and e.get("proposal_id") in proposals:
            committed = proposals[e["proposal_id"]]["scene"]
        elif t == "task_ended":
            task = e.get("new_task_id") or task
        elif t == "layout_restored":
            sc = json.loads(json.dumps(committed))
            for o in sc["objects"]:
                if o["object_id"] in e["after"]:
                    o["position_m"] = e["after"][o["object_id"]]["position_m"]
            committed, task_start, pending = sc, sc, None
    return out


def resolve(u, ctx, target):
    """参照の規則（冒頭）。戻り値 (reference_expression, referent dict, distance_m, unresolved list)。"""
    m = EX.search(u)
    expr = m.group(0) if m else None
    others = [o["object_id"] for o in ctx["committed"]["objects"] if o["type_id"] == "bench" and o["object_id"] != target]
    unresolved = []
    if re.search(r"中央のベンチ|真ん中のベンチ|さっきのベンチ|もう片方のベンチ", u):
        if len(others) != 1:
            unresolved.append("other_bench_ambiguous")
        oid = others[0] if others else None
        if re.search(r"中央|真ん中", u):
            unresolved.append("center_bench_identity_inferred_from_position")
        return expr, {"kind": "other_object_current", "object_id": oid, "scene_revision": ctx["committed"].get("scene_revision")}, \
            (dist(ctx["committed"], oid) if oid else None), unresolved
    if re.search(r"今の案の倍|今の案より", u):
        return expr, {"kind": "current_proposal_relative", "proposal_id": (ctx["pending"] or {}).get("proposal_id")}, None, ["relative_not_a_distance"]
    if re.search(r"さっきの距離感|さっきの案|前の案", u) and not NUM.search(u):
        la = ctx["last_accepted"]
        if not la:
            return expr, {"kind": "last_accepted_proposal"}, None, ["no_accepted_proposal_before"]
        oid = la["targets"][0] if len(la["targets"]) == 1 else None
        return expr, {"kind": "last_accepted_proposal", "proposal_id": la["proposal_id"], "object_id": oid, "scene_revision": la["scene_revision"]}, \
            (dist(la["scene"], oid) if oid else None), []
    if re.search(r"元の位置くらい|元の場所くらい|元の位置くらいの", u):
        return expr, {"kind": "task_start_position", "object_id": target}, dist(ctx["task_start"], target), []
    if re.search(r"今くらい|今の位置", u):
        return expr, {"kind": "current_committed", "object_id": target, "scene_revision": ctx["committed"].get("scene_revision")}, \
            dist(ctx["committed"], target), []
    if re.search(r"このくらい|この距離", u):
        if ctx["pending"]:
            return expr, {"kind": "presented_proposal", "proposal_id": ctx["pending"]["proposal_id"], "object_id": target,
                          "scene_revision": ctx["pending"]["scene_revision"]}, dist(ctx["pending"]["scene"], target), []
        return expr, {"kind": "current_committed", "object_id": target}, dist(ctx["committed"], target), []
    return expr, {"kind": "not_a_distance_example"}, None, ["reference_is_operation_constraint_or_comparison"]


def clause_of(u, expr):
    parts = re.split(r"(?<=が、)|(?<=けど、)|(?<=けれど、)|(?=ただ)|(?<=。)", u)
    return next((p for p in parts if expr and expr in p), u)


PREF_STMT = re.compile(r"落ち着|が好き|がいいんです|がいいです|が良いです|がいいん")
REQUEST = re.compile(r"ください|できますか|もらえますか|お願いします|戻して")


def classify(u, has_stated):
    """意味の分類（固定）。数値・数値の記録がある → numeric_already_captured。好みの言明（落ち着く・がいい）→ later_example。
    「〜くらいの距離感にできますか」のような依頼で範囲の言葉が無い → current_target。範囲の言葉＋依頼 → later_example。"""
    if NUM.search(u) or has_stated:
        return "numeric_already_captured"
    scope_words = bool(SCOPE_ALL.search(u) or DUR_LAST.search(u) or DUR_TASK.search(u))
    if PREF_STMT.search(u):
        return "later_example"
    if "距離感" in u:
        return "later_example" if scope_words else ("current_target" if REQUEST.search(u) else "later_example")
    if re.search(r"今の案の倍|今の案より", u) or EDIT.search(u):
        return "current_target" if re.search(r"同じくらい|くらいの距離感|くらい木|くらいに|倍", u) else "operation_constraint"
    return "operation_constraint"


def scope_of(u):
    objects = "all_benches" if SCOPE_ALL.search(u) else "this_object" if SCOPE_THIS.search(u) else "unknown"
    duration = "lasting" if DUR_LAST.search(u) else "this_task" if DUR_TASK.search(u) else "unknown"
    words = [m.group(0) for rx in (SCOPE_ALL, SCOPE_THIS, DUR_LAST, DUR_TASK, EXC) for m in [rx.search(u)] if m]
    return {"objects": objects, "duration": duration, "exception": bool(EXC.search(u)), "user_scope_words": words}


def status_at(ex, opp_task, opp_target):
    sc = ex["scope"]
    if ex["meaning"] != "later_example":
        return "not_this_request"
    if sc["exception"]:
        return "restricted"
    if sc["objects"] == "unknown" or sc["duration"] == "unknown":
        return "held_scope_unknown"
    if sc["duration"] == "this_task" and opp_task != ex["task_id"]:
        return "restricted"
    if sc["objects"] == "this_object" and opp_target != ex["referent"].get("object_id"):
        return "restricted"
    return "applicable"


def analyze(hist, ab):
    opps = _jsonl(hist / "opportunities.jsonl")
    sel = _jsonl(ab / "selections.jsonl")
    rows, per_opp = [], []
    for sdir in sorted((hist / "sessions").iterdir()):
        did = sdir.name.replace("__", "/")
        st = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]
        stated_reqs = {it["request_id"] for it in st["stated"]["items"] if it["source_kind"] != "relative_wish"}   # 数値の記録がある要求
        tl = timeline(sdir)
        my = [o for o in opps if o["dialog_id"] == did]
        order = {x["request_id"]: x["order"] for x in tl}
        tgt_of = {}
        for e in _jsonl(sdir / "events.jsonl"):
            if e["event_type"] == "interpretation_completed":
                tgt_of[e["request_id"]] = (((e.get("interpretation") or {}).get("edit") or {}).get("resolved_target_ids") or [None])[0]
        for ctx in tl:
            u = ctx["utterance"]
            if not EX.search(u):
                continue
            target = tgt_of.get(ctx["request_id"])
            m0 = EX.search(u)
            clause = clause_of(u, m0.group(0) if m0 else None)
            expr, ref, d, unres = resolve(clause, ctx, target)          # 参照は、参照表現を含む節から解決する
            meaning = classify(clause, ctx["request_id"] in stated_reqs or bool(NUM.search(u)))
            if ref.get("kind") == "not_a_distance_example" and meaning == "later_example":
                meaning = "operation_constraint"
            ex = {"dialog_id": did, "request_id": ctx["request_id"], "said": u, "clause": clause, "reference_expression": expr,
                  "source_kind": "example_reference",
                  "referent": ref, "distance_m": d, "meaning": meaning, "scope": scope_of(clause), "task_id": ctx["task"], "target": target,
                  "unresolved": unres, "is_opportunity_request": any(o.get("opportunity_request_id") == ctx["request_id"] for o in my)}
            later = []
            for o in my:
                orid = o.get("opportunity_request_id")
                if not orid or order.get(orid, -1) <= ctx["order"]:
                    continue
                otask = "t001" if o["task"] == "task1" else "t002"
                ostat = status_at(ex, otask, "bench-002")
                row = {"example_request": ctx["request_id"], "opp_id": o["opp_id"], "reached": o["reached"], "status": ostat}
                if o["reached"]:
                    s = o["snapshot"]["state"]
                    eb = (s.get("estimated_boundaries") or {}).get("status")
                    row["state_has_V"] = bool(s.get("stated_by_user")) or eb in ("lower_side_only", "upper_side_only", "both_sides_constrained")
                    row["state_bands"] = [x.get("range_m") or x.get("value_m") for x in s.get("stated_by_user") or []]
                    a = [r for r in sel if r["opp_id"] == o["opp_id"] and r["condition"] == "llm_A_history" and r["status"] == "ok"]
                    row["A_success"] = [r["success"] for r in a]
                    row["A_distance"] = [r["distance_m"] for r in a]
                    tid = o["snapshot"]["common"]["current_request"]["structured"]["target_ids"][0]
                    near = [c["candidate_id"] for c in o["snapshot"]["common"]["candidates"]
                            if d is not None and abs(c["targets"][tid]["distance_to_reference_tree_m"] - d) <= 0.5]
                    row["candidates_near_example"] = len(near)
                    row["increment"] = ostat == "applicable" and d is not None and not (row["state_bands"] and any(
                        (isinstance(b, list) and b[0] <= d <= b[1]) or (isinstance(b, (int, float)) and abs(b - d) <= 0.5) for b in row["state_bands"]))
                    row["improvement_room"] = bool(near) and any(x == 0 for x in row["A_success"])
                    row["api_eligible"] = ostat == "applicable" and row["increment"] and row["improvement_room"]
                later.append(row)
                per_opp.append({**row, "example": u[:60]})
            ex["later_opportunities"] = later
            rows.append(ex)
    elig = sorted({r["opp_id"] for r in per_opp if r.get("api_eligible")})
    summ = {"version": VERSION, "example_utterances": len(rows), "families_note": "固有の要求系列ごとの数は inventory_2026-12-03.md（22 系列）",
            "meaning": dict(Counter(r["meaning"] for r in rows)),
            "later_examples": sum(1 for r in rows if r["meaning"] == "later_example"),
            "later_example_status_at_later_opps": dict(Counter(r["status"] for r in per_opp if any(
                x["meaning"] == "later_example" and x["request_id"] == r["example_request"] for x in rows))),
            "opportunity_pairs_applicable": sum(1 for r in per_opp if r["status"] == "applicable"),
            "with_increment": sum(1 for r in per_opp if r.get("increment")),
            "api_eligible_opportunities": elig}
    return rows, per_opp, summ


def main(argv=None):
    nv = Path(__file__).resolve().parents[2] / "doc" / "research" / "nextver_v15"
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(nv / "seqdiag_v2" / "track1"))
    a = ap.parse_args(argv)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, per, summ = analyze(nv / "nv15-prelim-hist-1", nv / "nv15-prelim-ab-1")
    (out / "example_candidates.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "example_opportunity_pairs.json").write_text(json.dumps(per, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))
    for r in rows:
        if r["meaning"] == "later_example":
            print(r["dialog_id"], r["reference_expression"], r["referent"].get("kind"), r["distance_m"], r["scope"], r["unresolved"],
                  [(x["opp_id"].split("|")[1], x["status"], x.get("state_bands"), x.get("A_success"), x.get("increment"), x.get("improvement_room"))
                   for x in r["later_opportunities"]])


if __name__ == "__main__":
    main()
