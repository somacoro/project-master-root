"""pw-dev-v18（評価側）: v17 の実応答・期待・空の根拠の事後追跡（依頼【1】）と、意味処理の局所修正の対照（依頼【2】）。研究 API を使わない。

  trace … V18-1: 代表 5 例 × 経路（実応答・期待・空の根拠・切り分け）を、同じ人工履歴と候補条件で、構造化出力 → イベント → 記録 → 重み → 候補 → 選択 → 物理量まで追う。
            次巡（新しい根拠のない巡）と、先行記録つきの対照 3 例（D15-33・35・16）を含む。既存の発話を使う事後分析で、新しい対話・独立した確認用の実験ではない
  sem   … V18-2: 意味処理の局所修正（別版 interpret18・records18）の前後の対照（spatial_step2_pw_v18_sem.py）
v17 の採点値・原分類（same_as_expected）は変えない。
"""
import copy
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v17 as M17  # noqa: E402  v17 の人工履歴・対照・RULES_OFF（読むだけ。v17 の run へは書かない）
import spatial_step2_pw_v18 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import pipeline15 as PL15  # noqa: E402
from plaza_backend.consensus_w17 import score17 as SC17  # noqa: E402

K, V, KB = M17.K, M17.V, M17.KB
RUN18, EVAL_DIR, ROOT = M.RUN18, M.EVAL_DIR, M.ROOT
FILES_A = M.FILES + (__file__,)
IMPL_A = "python-backend/analysis/spatial_step2_pw_v18_a.py"
REAL_RUN = M.OUT17 / "runs" / "pw-i16-20261221a"
EXPECTED17 = M.OUT17 / "protocol" / "evaluator_only" / "diag17_expected.json"
DETAIL17 = M.OUT17 / "runs" / "pw-v17-20261221a" / "evaluator_only" / "score" / "real" / "score_detail.json"
REPS = ("D15-01", "D15-09", "D15-23", "D15-30", "D15-36")
CONTROLS = {"D15-33": "L3C16-1", "D15-35": "L3C16-4", "D15-16": "L3C17-5"}
TRACK = (("lawn_area", None), ("seats", None), ("event_area", None), ("planted_trees", None), ("planted_trees", "西"), ("roof_count", None), ("covered_seats", None))
# 対象の発話の意味から決めた「対象の量」と向き（結果を見る前に固定。v17 の期待の解釈の項目と同じ）。goal＝達成条件を作る種類か、reference＝参考の量か
TARGETS = {
    "D15-01": {"meaning": "継続の重要度の比較（新しい木＞芝生）", "kind": "comparison", "q": [("planted_trees", None, "+", "reference"), ("lawn_area", None, "+", "reference")]},
    "D15-09": {"meaning": "条件つきの表明（席を削ってまで新しい木を増やさなくていい）", "kind": "conditional_protect", "q": [("seats", None, "keep", "reference"), ("planted_trees", None, "no_increase_needed", "reference")]},
    "D15-23": {"meaning": "不要（木は増やさなくていい）", "kind": "not_required", "q": [("planted_trees", None, "no_increase_needed", "reference")]},
    "D15-30": {"meaning": "今回だけの操作の依頼（芝生を広げる）", "kind": "op_request", "q": [("lawn_area", None, "+", "goal")]},
    "D15-36": {"meaning": "条件つきの希望（イベントの時だけ屋根）", "kind": "conditional_wish", "q": [("roof_count", None, "+", "reference")]},
    "D15-33": {"meaning": "今回だけの優先（屋根の下の席＞新しい木）", "kind": "situational", "q": [("covered_seats", None, "+", "reference"), ("planted_trees", None, "+", "reference")]},
    "D15-35": {"meaning": "訂正（やっぱり 新しい木＞芝生）", "kind": "correction", "q": [("planted_trees", None, "+", "reference"), ("lawn_area", None, "+", "reference")]},
    "D15-16": {"meaning": "同じ希望の再要求（屋根の下の席）", "kind": "rerequest", "q": [("covered_seats", None, "+", "reference")]},
}
PATHS = {
    "real": "保存した実応答の構造化出力（対象の発話だけ。規則の補いあり）",
    "expected": "評価側の期待の解釈（規則の補いあり）",
    "empty": "空の根拠（構造化根拠を除く。公開の原発話への規則の補いは働く）",
    "real_rules_off": "実応答の構造化出力・規則の補いを止める（RULES_OFF。対話の全発話に掛かる）",
    "empty_rules_off": "空の根拠・規則の補いを止める（構造化根拠も規則の補いも除く。RULES_OFF は全発話に掛かる）",
    "no_utterance": "対象の発話を使わない（対象の巡を『この案を見ました。』・根拠なしに置き換える＝発話由来の追加情報なし）",
    "no_utterance_rules_off": "対象の発話を使わず、規則の補いも止める（RULES_OFF の経路の基準）",
}
RULES_OFF_LIMIT = ("RULES_OFF は fulltext_fill・fulltext13・stage_place_fill と、全文からの意味・優先の読みを止める。interpret12 の物体の全文の読み（object_fulltext）・間接表現の保留（nat_hold）・撤去の依頼の読み（remove_request）・"
                   "操作の依頼の範囲の文からの優先・置き場の読み（R2）は止まらない。規則の補いを完全に除く切替は v17 までにない（v18 の interpret18 で rule_events を落とす切替を足す。V18-2）")


def sig(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def real_rows():
    out = {}
    for ln in open(REAL_RUN / "outputs.jsonl", encoding="utf-8"):
        if ln.strip():
            r = json.loads(ln)
            out[r["call_key"]] = r
    return out


def real_evidence(row):
    c = SC17.classify_row17(row)
    att = (row.get("attempts") or [{}])[-1]
    return c.get("evidence"), {"class": c.get("class"), "run_id": "pw-i16-20261221a", "call_key": row.get("call_key"), "call_id": row.get("call_id"), "attempt_id": att.get("attempt_id"),
                               "raw_sha256": hashlib.sha256((row["final"].get("raw") or "").encode("utf-8")).hexdigest(), "request_sha256": row.get("request_sha256"), "response_model": row["final"].get("response_model"),
                               "stored_output_origin": row.get("output_origin")}


# ------------------------------------------------------------------------------------ 対話の実行（pipeline15。v17 の L4・L3 の対照と同じ組み立て＋候補の表の取り出し）
def run15(script, rules_kw=None, modes=("A", "B", "E"), max_proposals=4, hook=None):
    spec, meta, cfg = K.H.env_cfg(["Z"], "E13_base", max_proposals, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script) if items is not None}
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS0", None, EN13.provider13(log={}))])
    inp = R4.build_support_input4(spec, utts, (), (), cfg, None, None)
    kw = dict(rules_kw or {"rules": KB.INT12})
    return PL15.run_support15(inp, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=list(modes),
                              iprime_version=IP15.IPRIME15_VERSION, output_origin="artificial", row_hook=hook, **kw)


def _value(ev_use, scopes, c, item, lab):
    if lab is None and item in c["features"]:
        return c["features"][item]
    try:
        return ev_use.value(c, item, scopes.get(lab) if lab else None)
    except Exception as e:  # noqa: BLE001  測定できない項目は None（評価不能）として残す
        return None


def make_hook(store):
    scopes = V.fixed_scopes()

    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        by = {c["cand_id"]: c for c in cands}
        tab = []
        for x in r["rows"]:
            c = by[x["cand_id"]]
            tab.append({"cand_id": x["cand_id"], "rank": x["rank"], "n_edits": x["n_edits"], "unmet": x["unmet_total"], "total": round(x["total"], 9), "U": round(x["per_person"]["Z"]["U"] if "U" in x["per_person"]["Z"] else sum(
                x["per_person"]["Z"]["w"].get(k, 0) * v for k, v in x["per_person"]["Z"]["s"].items()), 9), "s": dict(x["per_person"]["Z"]["s"]), "geom": x["geom"],
                "v": {f"{it}@{lab}": _value(ev_use, scopes, c, it, lab) for it, lab in TRACK}})
        store[cx["round"]] = {"chosen": r["chosen"], "base": base_cand["cand_id"], "rows": tab, "n_ties": r["n_ties"]}
        return None
    return hook


def _target_analysis(tab, q):
    """対象の量ごとに、基準案からの改善候補の有無・選んだ案の値・改善候補が選ばれなかった理由。tab は選択の順（rank の昇順）。"""
    rows = sorted(tab["rows"], key=lambda x: x["rank"])
    base = next((x for x in rows if x["cand_id"] == tab["base"]), None)
    ch = next(x for x in rows if x["cand_id"] == tab["chosen"])
    out = []
    for item, lab, direction, role in q:
        key = f"{item}@{lab}"
        vb, vc = (base or {}).get("v", {}).get(key), ch["v"].get(key)
        vals = [x["v"].get(key) for x in rows]
        if vb is None or any(v is None for v in vals):
            out.append({"quantity": key, "direction": direction, "role": role, "status": "not_evaluable", "base": vb, "chosen": vc})
            continue
        d = {"quantity": key, "direction": direction, "role": role, "base": vb, "chosen": vc, "chosen_delta": round(vc - vb, 6), "max": max(vals), "min": min(vals), "n_candidates": len(rows)}
        if direction == "+":
            imp = [x for x in rows if x["v"][key] > vb + 1e-9]
            d.update(n_improving=len(imp), chosen_improves=vc > vb + 1e-9)
            if not imp:
                d["status"] = "no_improving_candidate"
            elif d["chosen_improves"]:
                d["status"] = "improved"
            else:
                b = imp[0]                                     # 選択の順で最上位の改善候補
                d["status"] = "improving_candidate_not_chosen"
                d["best_improving"] = {"cand_id": b["cand_id"], "rank": b["rank"], "value": b["v"][key], "unmet": b["unmet"], "total": b["total"], "U": b["U"], "n_edits": b["n_edits"], "s": b["s"]}
                d["chosen_row"] = {"cand_id": ch["cand_id"], "unmet": ch["unmet"], "total": ch["total"], "U": ch["U"], "n_edits": ch["n_edits"], "s": ch["s"]}
                if b["geom"] > ch["geom"]:
                    why = "geometry"
                elif b["unmet"] > ch["unmet"]:
                    why = "unmet_count_priority（改善候補は未達の条件が多い）"
                elif b["total"] > ch["total"] + 1e-9:
                    lower = sorted(k for k in ch["s"] if b["s"].get(k, 0) < ch["s"][k] - 1e-9)
                    why = "utility（同じ未達数で、改善候補は総合の値が悪い。下がる満足度: " + "・".join(lower) + "）"
                elif b["n_edits"] > ch["n_edits"]:
                    why = "fewer_edits（同じ未達数・同じ総合の値で、編集の少ない方）"
                else:
                    why = "tie_rule（同点の規則）"
                d["why_not_chosen"] = why
        else:                                                  # keep・no_increase_needed: 選んだ案が増やしたか・減らしたかと、変えない候補の最上位
            same = [x for x in rows if abs(x["v"][key] - vb) < 1e-9]
            inc = vc > vb + 1e-9
            dec = vc < vb - 1e-9
            d.update(n_unchanged=len(same), chosen_increases=inc, chosen_decreases=dec, status="changed_by_choice" if (inc or dec) else "unchanged")
            if (inc or dec) and same:
                b = same[0]
                d["best_unchanged"] = {"cand_id": b["cand_id"], "rank": b["rank"], "unmet": b["unmet"], "total": b["total"], "U": b["U"], "n_edits": b["n_edits"], "s": b["s"]}
                d["chosen_row"] = {"cand_id": ch["cand_id"], "unmet": ch["unmet"], "total": ch["total"], "U": ch["U"], "n_edits": ch["n_edits"], "s": ch["s"]}
                d["why_changed"] = ("unmet_count_priority（変えない候補は未達の条件が多い）" if b["unmet"] > ch["unmet"] else
                                    "utility（同じ未達数で、変えない候補は総合の値が悪い。上がる満足度: " + "・".join(sorted(k for k in ch["s"] if ch["s"][k] > b["s"].get(k, 0) + 1e-9)) + "）" if b["total"] > ch["total"] + 1e-9 else "tie_or_edits")
        out.append(d)
    return out


def _route(x):
    a = x.get("acquired_by")
    return "R1_structured" if a in (None, "R1") else str(a)


def _round_trace(rr, tab, target_uid, q):
    ra = rr["records_after"]["Z"]
    eff = rr["effective_this_turn"]["Z"]
    sel = (rr.get("selection") or {}).get("B")
    lists = ra.get("lists") or {}
    out = {"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"),
           "record_changes": [{"utterance_id": x.get("utterance_id"), "from_target": x.get("utterance_id") == target_uid, "kind": x.get("kind"), "class": x.get("class"), "item": (x.get("target") or {}).get("item"),
                               "scope": (x.get("target") or {}).get("scope"), "valid": x.get("valid"), "rule": x.get("rule"), "route": _route(x), "source": x.get("source")} for x in rr.get("record_changes") or []],
           "records": {"active_wish_keys": ra.get("active_wish_keys"), "held_wish_keys": ra.get("held_wish_keys"), "comparisons": ra.get("comparisons"), "situational": ra.get("situational"), "op_goals": ra.get("op_goals"),
                       "levels": ra.get("levels"), "sufficiency": ra.get("sufficiency"), "pending_persistence": ra.get("pending_persistence"),
                       "lists_nonempty": {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in lists.items() if v}, "not_requested14": lists.get("not_requested14"), "conflicts15": lists.get("conflicts15"), "conditional": lists.get("conditional"),
                       "conditional_protect15": lists.get("conditional_protect15"), "concessions": ra.get("concessions")},
           "effective": {"weights": eff["used_in_selection"].get("weights"), "active_wishes": eff["used_in_selection"].get("active_wishes"), "comparisons_applied": eff["used_in_selection"].get("comparisons_applied"),
                         "situational_applied": eff["used_in_selection"].get("situational_applied"), "op_goals_usable": eff["used_in_selection"].get("op_goals_usable"), "stored_not_used": eff.get("stored_not_used")}}
    if sel:
        out["selection"] = {"candidates": {k: rr["candidates"].get(k) for k in ("n", "set_hash")}, "chosen": sel["chosen"], "ops_text": sel["ops_text"], "features": sel["features"], "weights_B": sel["weights"].get("Z"),
                            "satisfaction": (sel.get("per_person_chosen") or {}).get("Z"), "U": sel["U_chosen"].get("Z"), "unmet": sel["unmet_chosen"], "decided_by": sel["decided_by"], "n_ties": sel["n_ties"],
                            "conditions_at_choice": [dict({k: c.get(k) for k in ("source", "record_kind", "item", "scope_key", "met", "value", "valid", "utterance_id")}, from_target=c.get("utterance_id") == target_uid)
                                                     for c in sel.get("conditions_at_choice") or []]}
        if tab is not None:
            ch = next(x for x in tab["rows"] if x["cand_id"] == tab["chosen"])
            bs = next((x for x in tab["rows"] if x["cand_id"] == tab["base"]), None)
            out["selection"]["tracked_values"] = {"chosen": ch["v"], "base": None if bs is None else bs["v"]}
            out["targets"] = _target_analysis(tab, q)
    return out


def _task(args):
    tid, did, path, prior, text, ev, rules_off, q = args
    script = [("round0", "Z", t, copy.deepcopy(e)) for t, e in prior] + [("round1", "Z", text, copy.deepcopy(ev)), ("round2", "Z", M17.LOOK, [])]
    target_uid = f"Z-{len(prior)}"
    store = {}
    t0 = time.time()
    rec = run15(script, rules_kw=M17.RULES_OFF if rules_off else None, hook=make_hook(store))
    rounds = [_round_trace(rr, store.get(rr["round"]), target_uid, q) for rr in rec["rounds"]]
    interp = [x for x in rec["interpretation"] if x.get("utterance_id") == target_uid]
    return tid, {"id": did, "path": path, "target_utterance_id": target_uid, "text_used": text, "n_evidence_given": len(ev or []), "rules_off": bool(rules_off), "pipeline_output_origin_param": "artificial",
                 "rounds": rounds, "interpretation_of_target": [{k: x.get(k) for k in ("how", "n_events", "n_rejected")} for x in interp], "terminated": rec.get("terminated"), "sec": round(time.time() - t0, 1)}


def l4_prior():
    W, lab = K.W, K.lab
    return [[t, [W(item, span, lab(pl)) if pl else W(item, span)]] for t, item, span, pl in M17.L4_HIST_TEXT]


def build_tasks():
    exp = V.load(EXPECTED17)
    by = {x["id"]: x for x in exp["items"]}
    rows = real_rows()
    ctl = {c["id"]: c for c in exp["l3_controls"]}
    tasks, prov = [], {}
    for did in REPS:
        x, q = by[did], TARGETS[did]["q"]
        ev, pv = real_evidence(rows[did])
        prov[did] = pv
        prior = l4_prior()
        for path, e_, text, off in (("real", ev, x["text"], False), ("expected", x["gold"], x["text"], False), ("empty", [], x["text"], False), ("real_rules_off", ev, x["text"], True),
                                    ("empty_rules_off", [], x["text"], True), ("no_utterance", [], M17.LOOK, False), ("no_utterance_rules_off", [], M17.LOOK, True)):
            tasks.append((f"{did}__{path}", did, path, prior, text, e_, off, q))
    # D15-01: 継続の比較（実応答）と、当巡だけ・持続性不明の比較（人工の変種。実応答ではない）
    x = by["D15-01"]
    ev, _ = real_evidence(rows["D15-01"])
    for name, typ, pers in (("variant_this_turn", "situational_priority", "this_turn"), ("variant_unknown_persistence", "importance_comparison", "unknown")):
        e2 = copy.deepcopy(ev)
        e2[0].update(type=typ, persistence=pers)
        tasks.append((f"D15-01__{name}", "D15-01", name, l4_prior(), x["text"], e2, False, TARGETS["D15-01"]["q"]))
    for did, cid in CONTROLS.items():
        x, c = by[did], ctl[cid]
        ev, pv = real_evidence(rows[did])
        prov[did] = pv
        for path, e_, text in (("real", ev, x["text"]), ("expected", x["gold"], x["text"]), ("empty", [], x["text"]), ("no_utterance", [], M17.LOOK)):
            tasks.append((f"{did}__{path}", did, path, [[t, e] for t, e in c["prior"]], text, e_, False, TARGETS[did]["q"]))
    return tasks, prov, by, exp


TRACE_COND = {
    "purpose": "v17 の実応答・期待の解釈・空の根拠の 3 経路と切り分けを、同じ人工履歴・同じ候補条件で段ごとに追う事後分析（既存の発話。新しい対話・独立した確認用の実験ではない）",
    "representatives": list(REPS), "controls_with_prior_records": CONTROLS, "paths": PATHS, "d15_01_variants": {"variant_this_turn": "当巡だけの比較（situational_priority・this_turn）。人工の変種",
                                                                                                             "variant_unknown_persistence": "持続性が不明の比較。人工の変種"},
    "history": {"l4": "v17 の L4 と同じ人工の 1 人（Z）の 3 発話（中央の広い芝生・座れる場所・西側の新植）。対象の発話は第 1 巡、第 2 巡は『この案を見ました。』（新しい根拠なし）", "controls": "v16・v17 の対照（L3C16-1・L3C16-4・L3C17-5）の人工の事前の発話",
                "candidate_condition": "E13_base・CS0（provider13）・方式 B の選択で次の案を決める（v17 と同じ）。A・E の重みも同じ対話で記録する"},
    "targets_fixed_before_results": {k: {"meaning": v["meaning"], "kind": v["kind"], "quantities": [{"quantity": f"{i}@{l}", "direction": d, "role": r} for i, l, d, r in v["q"]]} for k, v in TARGETS.items()},
    "tracked_values_per_candidate": [f"{i}@{l}" for i, l in TRACK],
    "provenance_rule": {"evidence_of_target": {"real": "保存した実応答（run・呼び出し・応答のハッシュを記録）", "expected": "評価側の期待の解釈", "empty・no_utterance": "なし"},
                        "event_route": "R1_structured＝構造化出力の欄から、R2＝根拠の範囲の文への規則、R2F＝公開の原発話の全文への規則", "history": "人工の先行履歴（構造化の入力）",
                        "pipeline_param": "再生では pipeline15 の output_origin に artificial を渡す（v17 と同じ。発話ごとの由来は渡せない）。由来はこの追跡の欄で別に持つ"},
    "rules_off_limit": RULES_OFF_LIMIT,
    "classes": "prereg_v18.json units.V18-1_trace.classes（重ねて付ける。v17 の same_as_expected は原分類として残す）",
    "criteria": ["保存した実応答から読んだ根拠が、v17 の採点明細の根拠と 8 発話全てで同じ", "v17 の L4 の 3 経路（期待・実応答・空）の選択と重みを再現する（代表 5 例）", "代表 5 例の v17 の原分類は same_as_expected のまま（変えない）",
                 "同じ発話の経路の間で、第 1 巡の候補集合（件数・set_hash）が同じ（規則の補いを止めた経路は別に記録）", "代表 5 例の全てに、追跡の区分（期待との一致・空との差・記録の差・重みの差・達成条件・改善候補）が付く",
                 "対照 3 例の B の重み（発話前・当巡・次巡）が v17 結果書 §9.6 の値と同じ"],
    "denominators": {"representatives": 5, "paths_per_representative": 7, "d15_01_variants": 2, "controls": 3, "paths_per_control": 4, "dialogues": 5 * 7 + 2 + 3 * 4},
}


def _eq(a, b, f):
    return f(a) == f(b)


def _summ(t, did):
    """1 経路の要約（第 1 巡＝当巡、第 2 巡＝次巡）。"""
    r1 = t["rounds"][1] if len(t["rounds"]) > 1 else None
    r2 = t["rounds"][2] if len(t["rounds"]) > 2 else None
    f = lambda r: None if r is None or "selection" not in r else {"ops": r["selection"]["ops_text"], "weights_B": r["selection"]["weights_B"], "features": r["selection"]["features"], "unmet": r["selection"]["unmet"]["used"],  # noqa: E731
                                                                   "tracked": (r["selection"].get("tracked_values") or {}).get("chosen")}
    rs = lambda r: None if r is None else {k: r["records"].get(k) for k in ("active_wish_keys", "comparisons", "situational", "op_goals", "levels", "not_requested14", "conflicts15", "conditional", "conditional_protect15")}  # noqa: E731
    return {"current": f(r1), "next": f(r2), "records_current": rs(r1), "records_next": rs(r2), "changes_from_target": [x for x in (r1 or {}).get("record_changes", []) if x["from_target"]],
            "effective_current": None if r1 is None else r1["effective"], "effective_next": None if r2 is None else r2["effective"],
            "goal_conditions_from_target": [c for c in ((r1 or {}).get("selection") or {}).get("conditions_at_choice", []) if c["from_target"]],
            "targets_current": (r1 or {}).get("targets"), "targets_next": (r2 or {}).get("targets")}


def cmd_trace(a):
    from multiprocessing import Pool
    M.conditions("V18-1_trace", TRACE_COND)
    with M.Unit("V18-1_trace", files=FILES_A, impl_files=(IMPL_A,), implemented="実応答・期待・空の根拠と切り分けの経路の段ごとの追跡（候補ごとの表・改善候補の有無・選ばれなかった理由・取得元と履歴の由来・次巡）") as u:
        t0 = time.time()
        tasks, prov, by, exp = build_tasks()
        det17 = V.load(DETAIL17)
        vk = sig(M.version_key(FILES_A))
        tdir = EVAL_DIR / "trace" / "tasks"
        tdir.mkdir(parents=True, exist_ok=True)
        done, todo = {}, []
        for t in tasks:
            p = tdir / f"{t[0]}.json"
            if p.exists() and V.load(p).get("version_key_sig") == vk:
                done[t[0]] = V.load(p)["trace"]
            else:
                todo.append(t)
        if a.only:
            todo = [t for t in todo if t[0].startswith(a.only)]
        if todo:
            tid, tr = _task(todo[0])                              # 本番の前に 1 件を手元で通す
            V.jdump(tdir / f"{tid}.json", {"version_key_sig": vk, "trace": tr})
            done[tid] = tr
            with Pool(a.procs) as pool:
                for tid, tr in pool.imap_unordered(_task, todo[1:], chunksize=1):
                    V.jdump(tdir / f"{tid}.json", {"version_key_sig": vk, "trace": tr})
                    done[tid] = tr
        M.progress_update("V18-1_trace", tasks_done=len(done), tasks_total=len(tasks))
        if len(done) < len(tasks):
            raise SystemExit(f"追跡の途中（{len(done)}/{len(tasks)}）。同じコマンドで続きから再開する")
        crit, per = {}, {}
        # --- 基準 1: 実応答の根拠の照合
        same_ev = {did: real_evidence(real_rows()[did])[0] == det17["per"][did]["evidence"] for did in list(REPS) + list(CONTROLS)}
        crit["保存した実応答から読んだ根拠が、v17 の採点明細の根拠と 8 発話全てで同じ"] = all(same_ev.values())
        repro, cls_all, same_set = {}, {}, {}
        for did in REPS:
            S = {p: _summ(done[f"{did}__{p}"], did) for p in PATHS}
            l4 = det17["l4"][did]
            repro[did] = all(S[p]["current"] is not None and S[p]["current"]["ops"] == l4[k]["ops_text"] and S[p]["current"]["weights_B"] == l4[k]["weights_B"]
                             for p, k in (("real", "target"), ("expected", "expected_interpretation"), ("empty", "empty_evidence")))
            sets = {p: done[f"{did}__{p}"]["rounds"][1]["selection"]["candidates"] for p in PATHS if len(done[f"{did}__{p}"]["rounds"]) > 1 and "selection" in done[f"{did}__{p}"]["rounds"][1]}
            same_set[did] = {"rules_on": len({json.dumps(sets[p], sort_keys=True) for p in ("real", "expected", "empty", "no_utterance") if p in sets}) == 1,
                             "rules_off": len({json.dumps(sets[p], sort_keys=True) for p in ("real_rules_off", "empty_rules_off", "no_utterance_rules_off") if p in sets}) == 1, "sets": sets}
            R, E, P0, N = S["real"], S["expected"], S["empty"], S["no_utterance"]
            cur = lambda s, k: None if s["current"] is None else s["current"][k]  # noqa: E731
            goals = R["goal_conditions_from_target"]
            tq = R["targets_current"] or []
            goal_q = [x for x in tq if x["role"] == "goal"]
            flags = {
                "v17_original_category": l4["chain"]["category"],
                "same_as_expected": {"choice": cur(R, "ops") == cur(E, "ops"), "weights": cur(R, "weights_B") == cur(E, "weights_B"), "records": R["records_current"] == E["records_current"],
                                     "changes_from_target": sig([{k: v for k, v in x.items()} for x in R["changes_from_target"]]) == sig([{k: v for k, v in x.items()} for x in E["changes_from_target"]]),
                                     "features": cur(R, "features") == cur(E, "features"), "next_round_choice": (R["next"] or {}).get("ops") == (E["next"] or {}).get("ops"),
                                     "next_round_weights": (R["next"] or {}).get("weights_B") == (E["next"] or {}).get("weights_B"), "next_round_records": R["records_next"] == E["records_next"]},
                "vs_empty": {"same_choice": cur(R, "ops") == cur(P0, "ops"), "same_weights": cur(R, "weights_B") == cur(P0, "weights_B"), "same_records": R["records_current"] == P0["records_current"],
                             "same_effective": R["effective_current"] == P0["effective_current"], "same_features": cur(R, "features") == cur(P0, "features"),
                             "empty_changes_from_target": P0["changes_from_target"], "next_round_same_choice": (R["next"] or {}).get("ops") == (P0["next"] or {}).get("ops"),
                             "next_round_same_weights": (R["next"] or {}).get("weights_B") == (P0["next"] or {}).get("weights_B"), "next_round_same_records": R["records_next"] == P0["records_next"]},
                "vs_no_utterance": {"same_choice": cur(R, "ops") == cur(N, "ops"), "same_weights": cur(R, "weights_B") == cur(N, "weights_B"), "same_records": R["records_current"] == N["records_current"],
                                    "same_features": cur(R, "features") == cur(N, "features"), "next_round_same_choice": (R["next"] or {}).get("ops") == (N["next"] or {}).get("ops")},
                "rules_off": {"real_same_choice_as_real": cur(S["real_rules_off"], "ops") == cur(R, "ops"), "real_same_weights_as_real": cur(S["real_rules_off"], "weights_B") == cur(R, "weights_B"),
                              "real_vs_empty_same_choice": cur(S["real_rules_off"], "ops") == cur(S["empty_rules_off"], "ops"), "real_vs_empty_same_records": S["real_rules_off"]["records_current"] == S["empty_rules_off"]["records_current"],
                              "empty_vs_no_utterance_same_choice": cur(S["empty_rules_off"], "ops") == cur(S["no_utterance_rules_off"], "ops"),
                              "empty_vs_no_utterance_same_records": S["empty_rules_off"]["records_current"] == S["no_utterance_rules_off"]["records_current"],
                              "empty_rules_off_changes_from_target": S["empty_rules_off"]["changes_from_target"]},
                "goal_from_utterance_present": bool(goals), "goal_met": [c["met"] for c in goals],
                "target_quantities": tq,
                "improvement": ("not_applicable（対象の発話は配置の量の達成条件を作らない種類。参考の量だけ記録）" if not goal_q else goal_q[0]["status"]),
            }
            cls_all[did] = flags
            per[did] = {"text": by[did]["text"], "target": TARGETS[did], "evidence_provenance": {"real": prov[did], "expected": "評価側の期待の解釈（diag17_expected）", "empty": "なし", "history": "人工の先行履歴（構造化の入力 3 発話）"},
                        "paths": S, "flags": flags}
        crit["v17 の L4 の 3 経路（期待・実応答・空）の選択と重みを再現する（代表 5 例）"] = all(repro.values())
        crit["代表 5 例の v17 の原分類は same_as_expected のまま（変えない）"] = all(cls_all[d]["v17_original_category"] == "same_as_expected" for d in REPS)
        crit["同じ発話の経路の間で、第 1 巡の候補集合（件数・set_hash）が同じ（規則の補いを止めた経路は別に記録）"] = all(v["rules_on"] for v in same_set.values())
        crit["代表 5 例の全てに、追跡の区分（期待との一致・空との差・記録の差・重みの差・達成条件・改善候補）が付く"] = all(all(k in cls_all[d] for k in ("same_as_expected", "vs_empty", "goal_from_utterance_present", "improvement", "target_quantities")) for d in REPS)
        # --- D15-01 の次巡: 継続（実応答）・当巡だけ・持続性不明
        d01 = {p: _summ(done[f"D15-01__{p}"], "D15-01") for p in ("real", "variant_this_turn", "variant_unknown_persistence", "no_utterance")}
        nxt = {p: {"weights_current": (v["current"] or {}).get("weights_B"), "weights_next": (v["next"] or {}).get("weights_B"), "choice_current": (v["current"] or {}).get("ops"), "choice_next": (v["next"] or {}).get("ops"),
                   "comparisons_current": v["records_current"]["comparisons"], "comparisons_next": (v["records_next"] or {}).get("comparisons"), "situational_current": v["records_current"]["situational"],
                   "situational_next": (v["records_next"] or {}).get("situational"), "applied_current": {k: v["effective_current"][k] for k in ("comparisons_applied", "situational_applied")},
                   "applied_next": None if v["effective_next"] is None else {k: v["effective_next"][k] for k in ("comparisons_applied", "situational_applied")},
                   "tracked_current": (v["current"] or {}).get("tracked"), "tracked_next": (v["next"] or {}).get("tracked")} for p, v in d01.items()}
        # --- 対照 3 例
        ctl = {}
        w96 = {"D15-33": ("covered_seats", [0.5, 0.633, 0.5]), "D15-35": ("planted_trees", [0.367, 0.633, 0.633]), "D15-16": ("covered_seats", [0.5, 0.5, 0.5])}
        ctl_ok = {}
        for did in CONTROLS:
            S = {p: _summ(done[f"{did}__{p}"], did) for p in ("real", "expected", "empty", "no_utterance")}
            tr = done[f"{did}__real"]
            wseq = [((r.get("selection") or {}).get("weights_B") or {}).get(w96[did][0]) for r in tr["rounds"][:3]]
            ctl_ok[did] = [None if x is None else round(x, 3) for x in wseq] == w96[did][1]
            ctl[did] = {"text": by[did]["text"], "control_id": CONTROLS[did], "target": TARGETS[did], "evidence_provenance": {"real": prov[did], "history": "人工の先行履歴（v16・v17 の対照の事前の発話）"},
                        "weights_B_before_current_next": {p: [((r.get("selection") or {}).get("weights_B")) for r in done[f"{did}__{p}"]["rounds"][:3]] for p in S},
                        "choice_before_current_next": {p: [((r.get("selection") or {}).get("ops_text")) for r in done[f"{did}__{p}"]["rounds"][:3]] for p in S},
                        "tracked_before_current_next": {p: [((r.get("selection") or {}).get("tracked_values") or {}).get("chosen") for r in done[f"{did}__{p}"]["rounds"][:3]] for p in ("real", "no_utterance")},
                        "paths": S, "weight_of_item_v17_review": {"item": w96[did][0], "values": wseq, "v17_review_values": w96[did][1]},
                        "real_vs_no_utterance": {"same_choice_current": (S["real"]["current"] or {}).get("ops") == (S["no_utterance"]["current"] or {}).get("ops"),
                                                 "same_choice_next": (S["real"]["next"] or {}).get("ops") == (S["no_utterance"]["next"] or {}).get("ops"),
                                                 "same_weights_current": (S["real"]["current"] or {}).get("weights_B") == (S["no_utterance"]["current"] or {}).get("weights_B"),
                                                 "same_weights_next": (S["real"]["next"] or {}).get("weights_B") == (S["no_utterance"]["next"] or {}).get("weights_B")},
                        "real_vs_empty": {"same_choice_current": (S["real"]["current"] or {}).get("ops") == (S["empty"]["current"] or {}).get("ops"),
                                          "same_weights_current": (S["real"]["current"] or {}).get("weights_B") == (S["empty"]["current"] or {}).get("weights_B"),
                                          "same_records_current": S["real"]["records_current"] == S["empty"]["records_current"]}}
        crit["対照 3 例の B の重み（発話前・当巡・次巡）が v17 結果書 §9.6 の値と同じ"] = all(ctl_ok.values())
        detail = {"representatives": per, "d15_01_next_round": nxt, "controls": ctl, "same_candidate_set": same_set, "real_evidence_same_as_v17_detail": same_ev, "v17_l4_reproduced": repro,
                  "paths": PATHS, "rules_off_limit": RULES_OFF_LIMIT, "history_note": M17.L4_HISTORY_NOTE}
        u.save_eval("trace/t1_trace_detail.json", M.head("V18-1", "posthoc_trace_detail（期待の解釈・候補ごとの集計を含む）", files=FILES_A, results=detail))
        # 共通の出力（期待の解釈の中身を含めない。実応答の由来・区分・数だけ）
        pub = {"representatives": {d: {"text": per[d]["text"], "meaning": TARGETS[d]["meaning"], "kind": TARGETS[d]["kind"], "real_response": {k: prov[d][k] for k in ("run_id", "call_key", "attempt_id", "raw_sha256", "class")},
                                       "flags": {k: v for k, v in cls_all[d].items() if k != "target_quantities"},
                                       "target_quantities": [{k: x.get(k) for k in ("quantity", "direction", "role", "status", "base", "chosen", "max", "n_improving", "n_unchanged", "chosen_improves", "chosen_increases", "chosen_decreases",
                                                                                   "why_not_chosen", "why_changed")} for x in cls_all[d]["target_quantities"]],
                                       "real_path": {"current": per[d]["paths"]["real"]["current"], "next": per[d]["paths"]["real"]["next"], "changes_from_target": per[d]["paths"]["real"]["changes_from_target"],
                                                     "goal_conditions_from_target": per[d]["paths"]["real"]["goal_conditions_from_target"]},
                                       "empty_path": {"current": per[d]["paths"]["empty"]["current"], "changes_from_target": per[d]["paths"]["empty"]["changes_from_target"]},
                                       "no_utterance_path": {"current": per[d]["paths"]["no_utterance"]["current"]}} for d in REPS},
               "d15_01_next_round": nxt,
               "controls": {d: {k: ctl[d][k] for k in ("text", "control_id", "weights_B_before_current_next", "choice_before_current_next", "tracked_before_current_next", "weight_of_item_v17_review", "real_vs_no_utterance", "real_vs_empty")}
                            | {"target_quantities_current": [{k: x.get(k) for k in ("quantity", "direction", "status", "base", "chosen", "max", "n_improving", "why_not_chosen")} for x in (ctl[d]["paths"]["real"]["targets_current"] or [])]}
                            for d in CONTROLS},
               "paths": PATHS, "rules_off_limit": RULES_OFF_LIMIT, "n_dialogues": len(tasks),
               "provenance_note": TRACE_COND["provenance_rule"], "note": "v17 の採点値・原分類は変えていない。追跡の区分は重ねて付けた事後の補い。人工履歴の上の 1 人（Z）の選択で、抽出性能・方式の優劣の評価ではない"}
        u.save("v1/v1_trace.json", M.head("V18-1", "posthoc_trace（実応答・期待・空の根拠と切り分け。送信 0 回）", files=FILES_A, results=pub, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"対話 {len(tasks)} 本（代表 5 × 経路 7・D15-01 の変種 2・対照 3 × 経路 4）", "改善の区分: " + "・".join(f"{d}={str(cls_all[d]['improvement'])[:28]}" for d in REPS),
                      "空の根拠と同じ選択: " + "・".join(f"{d}={cls_all[d]['vs_empty']['same_choice']}" for d in REPS), "対象の発話なしと同じ選択: " + "・".join(f"{d}={cls_all[d]['vs_no_utterance']['same_choice']}" for d in REPS)]
        u.unverified = ["人工履歴の上の 1 人の追跡で、実対話での再現ではない", "RULES_OFF で止まらない規則の読みがある（rules_off_limit）"]
    M.show(crit)
    for d in REPS:
        f = cls_all[d]
        print(d, "| exp:", f["same_as_expected"]["choice"], f["same_as_expected"]["records"], "| empty same choice/weights/records:", f["vs_empty"]["same_choice"], f["vs_empty"]["same_weights"], f["vs_empty"]["same_records"],
              "| no_utt same choice:", f["vs_no_utterance"]["same_choice"], "| goal:", f["goal_from_utterance_present"], f["goal_met"], "|", str(f["improvement"])[:40])
        for x in f["target_quantities"]:
            print("    ", {k: x.get(k) for k in ("quantity", "direction", "status", "base", "chosen", "max", "n_improving", "n_unchanged", "why_not_chosen", "why_changed")})
    print(json.dumps(nxt, ensure_ascii=False)[:1500])


COMMANDS = {"trace": cmd_trace}


# ==================================================================================== V18-1（事後の補足）: 取得元の付け直し（保存した追跡から。対話の再実行なし）
RX_RULE_DERIVED = __import__("re").compile(r"fulltext|indirect|op_priority|place_goal|remove_request|stage_place|interpret7|min_word")


def cmd_trace_prov(a):
    """PH18-7: 旧版の経路の表示（acquired_by の欄がないイベントを構造化由来と読む）は、空の根拠の経路で公開の原発話の規則が読んだイベントも『構造化由来』と表示する。
    対象の発話に構造化根拠を渡したかどうか（経路ごとに決まっている）と、イベントの規則の名前から、取得元を付け直す。"""
    tdir = EVAL_DIR / "trace" / "tasks"
    out, n_mis = {}, 0
    for did in list(REPS) + list(CONTROLS):
        row = {}
        for p in sorted(tdir.glob(f"{did}__*.json")):
            tr = V.load(p)["trace"]
            path = tr["path"]
            given = tr["n_evidence_given"] > 0
            evs = [x for x in tr["rounds"][1]["record_changes"] if x["from_target"]] if len(tr["rounds"]) > 1 else []
            fixed = []
            for x in evs:
                by_rule = bool(RX_RULE_DERIVED.search(str(x.get("rule") or "")))             # 規則の名前から: 全文・根拠の範囲の文への規則が読んだイベント
                origin = ("none_expected" if tr["text_used"] == M17.LOOK else "public_utterance_rule（構造化根拠なし。公開の原発話への規則）") if not given else \
                    ("public_utterance_rule（構造化根拠はあるが、このイベントは根拠の範囲・全文への規則が読んだ）" if by_rule else "structured_output")
                mis = x["route"] == "R1_structured" and (by_rule or not given)
                n_mis += int(mis)
                fixed.append({"kind": x["kind"], "item": x["item"], "rule": x["rule"], "route_as_recorded": x["route"], "origin18": origin, "recorded_route_misleading": mis,
                              "evidence_origin": {"real": "saved_real_llm_response", "real_rules_off": "saved_real_llm_response", "expected": "evaluator_expected_reading"}.get(path, "artificial_variant" if path.startswith("variant") else "none")})
            row[path] = {"structured_evidence_given": given, "events_from_target": fixed}
        out[did] = row
    res = {"rule": "取得元は、経路ごとに決まっている『対象の発話に構造化根拠を渡したか』から付け直した。構造化根拠なしの経路（空の根拠・規則を止めた空の根拠）のイベントは、全て公開の原発話への規則が読んだもの",
           "n_events_with_misleading_recorded_route": n_mis, "by_item": out,
           "history_origin": "先行の発話（第 0 巡）は人工の先行履歴（構造化の入力）。対象の発話（第 1 巡）の根拠の由来は evidence_origin の欄",
           "note": "pipeline15 の記録の source・extractor の欄は、対話の全体に 1 つの由来（artificial）を書く。発話ごとの由来を pipeline18 で渡せるようにした（V18-2）"}
    rel_, how = M.save_result("v1/v1_trace_provenance.json", M.head("V18-1", "posthoc_trace_provenance（取得元の付け直し。対話の再実行なし）", files=FILES_A, results=res))
    print(M.posthoc_add({"id": "PH18-8", "unit": "V18-1_trace", "kind": "事後の補足の修正（PH18-7 の最初の出力の後）", "when": "v1/v1_trace_provenance.json の最初の出力を見た後",
                         "what": "最初の付け直しは、構造化根拠を渡した経路のイベントを全て構造化由来としていた。実応答の経路でも、規則が読んだイベント（操作の優先・間接表現の保留など）がある。規則の名前（fulltext・indirect・op_priority など）から、イベントごとに付け直した",
                         "kept": "最初の出力はそのまま残す。作り直しは v1/v1_trace_provenance.rerun1.json", "affects_scores": False}))
    print(M.posthoc_add({"id": "PH18-7", "unit": "V18-1_trace", "kind": "事後の補足（V18-1 の保存した追跡の読み直しの後）", "when": "V18-1 の出力（v1/v1_trace.json）を読んだ後",
                         "what": "V18-1 の追跡の取得経路の欄（route）は、旧版の経路の表示（acquired_by の欄がないイベントを構造化由来と読む）をそのまま使っていて、空の根拠の経路で公開の原発話への規則が読んだイベント（比較・要求しない・条件つきの希望など）も『R1_structured』と表示していた。"
                                 "保存した追跡から、対象の発話に構造化根拠を渡したかどうかで取得元を付け直した（対話は再実行していない）。V18-1 の基準・区分・選択の比較には影響しない", "kept": "V18-1 の出力はそのまま残す", "affects_scores": False,
                         "output": f"runs/{M.RUN_ID}/{rel_}"}))
    M.progress_update("V18-1_trace", posthoc={"output": f"runs/{M.RUN_ID}/{rel_}", "how": how, "posthoc_id": "PH18-7", "n_misleading": n_mis})
    print(rel_, how, "misleading recorded routes:", n_mis)
    for did in REPS:
        print(did, {p: [(e["kind"], e["item"], e["rule"], e["origin18"][:24]) for e in v["events_from_target"]] for p, v in out[did].items() if p in ("real", "empty", "empty_rules_off")})


COMMANDS["trace_prov"] = cmd_trace_prov
