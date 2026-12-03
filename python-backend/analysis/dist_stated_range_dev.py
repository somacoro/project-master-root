"""述べられた距離（数値範囲・目標）の意味を分けて保持する案の、固定した履歴・候補での開発診断。版: dist-stated-range-dev-v1（2026-12-03、無料）。
  python analysis/dist_stated_range_dev.py <run_dir> [--diag <failure_diag_dir>] [--out <dir>]

**評価中の方式（S・設定 v14）は変えない。** 保存済みの実API記録（C2 等）の履歴・候補を次版の開発データとして読み、別の結果先へ書く。
変更後の実対話の成功率・訂正負担ではない（履歴は固定。案が変われば利用者役の次の発話も変わる）。数値の読み取りの追加だけで研究目的
（通常の指示・訂正から学び、LLM による後続の判断を改善する）を達成したとは扱わない。

1. 発話を文に分け、距離の言明を意味で分ける（Claude の規則による粗い自動分類。人の確認前）:
   - operation_target   今回の操作目標（「このベンチを3〜4m離してください」「4mくらいまで寄せて」）。その要求の中だけ
   - preferred_band     適用範囲を伴う希望帯（「普段は3〜4mくらいが好き」=一般、「今回の展示だけ、もう一つのベンチも5〜6m」=課題）
   - acceptance_statement その範囲への受容の言明（「3〜4mならどこでもよい」）
   - relative_wish      現在案に対する相対的な希望（「もう少し近づけて」「あと1mほど寄せて」）。受容境界は作らない
   - distance_evaluation_numeric 数値つきの評価（「5.6mだとまだ遠い」。既存の評価の経路）
   - current_distance_description 今の距離の説明（「今は木から8.4mある」）。目標ではない
   希望帯の範囲: 一般は明示の手掛かり（普段・いつも・ほかのベンチも 等）がある時だけ。好み・落ち着く等の語だけなら範囲不明（持ち越さない）
   保持する項目: 原文、文、source_kind（意味）、対象（このベンチ／もう一つのベンチ／不明）、参照（木）、適用範囲（cue つき）、期限。
2. 機会（最初の委任、区間が定義され到達したもの）ごとに、保存した候補を次の型で採点し直す（S の式 α×区間外距離＋λ×変更コスト）:
   - V0 現行: 記録された使用証拠だけ（記録の選択と一致することを確かめる）
   - V1 意味を分けた保持（一つのモデル化）: V0 ＋ 適用できる希望帯・受容の言明（一般=以後、課題=同じ課題）と、委任の発話そのものに
        含まれる範囲（その要求の操作目標）を、両端 acceptable（L ≤ a、b ≤ U）として足す。同じ発話の二端点は1つの言明として数える
        （推定は制約の集合なので数え方で変わらない）。操作目標（他の物体・他の要求）・相対的希望は足さない
   - V1R V1 ＋ 順位付けの変更: 適用できる帯の中に候補があれば帯の中だけから選ぶ（帯の中では全仮説で罰 0 になるので、変更コストで選ぶ）
   - V2 素朴: V0 ＋ 機会より前の全ての数値範囲を、意味・範囲・期限を問わず acceptable にする（誤転用の危険を見るための比較）
3. 記録: 改善・悪化・不変、帯の中の候補の有無、帯の内外の候補の罰と変更コスト、矛盾・格子による推定不能、
   保持だけで直る（V1 で成功）か、順位付けにも変更が要る（V1 は失敗・V1R で成功）か。
"""
import argparse
import collections
import csv
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend import distance_pref as DP              # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config   # noqa: E402

VERSION = "dist-stated-range-dev-v1"
B2 = "bench-002"
NUM = r"(\d+(?:\.\d+)?)"
UNIT = r"\s*(?:m|メートル)"
RANGE = re.compile(NUM + r"\s*(?:m|メートル)?\s*[〜~～\-－]\s*" + NUM + UNIT)
POINT = re.compile(NUM + UNIT)
EVAL_AFTER = re.compile(r"^\s*(?:くらい|ほど)?\s*(?:だと|では|でも|で|は|も)?\s*(?:、)?\s*(?:まだ|少し|ちょっと|もう)?\s*(?:木に|木から)?\s*(?:遠|近|離れすぎ|足り|ちょうど|いい|よい)")
REL_AROUND = re.compile(r"(あと|さらに|もう)\s*$")
REL_AFTER = re.compile(r"^\s*(?:ほど|くらい|ぐらい)?\s*(?:だけ)?\s*(?:木に|木の方へ|木の方に|木と反対の方向に|奥に|手前に|右に|左に)?\s*(?:寄せ|近づけ|離し|動かし|ずら)")
ONE_SIDED = re.compile(r"^\s*(?:以上|以下|より)")
ACCEPT = re.compile(r"(なら|であれば|の間なら|の範囲なら)\s*(?:どこでも|どちらでも|どこに置いても)?\s*(?:いい|よい|良い|大丈夫|構いません|構わない|かまいません|OK)")
PREF = re.compile(r"普段|いつも|ふだん|日頃|好み|好き|落ち着|どのベンチでも")
# 一般の範囲は明示の手掛かりがある時だけ（好み・落ち着く等の語だけでは範囲不明＝持ち越さない）
GENERAL = re.compile(r"普段|いつも|ふだん|日頃|どのベンチでも|どのベンチも|ほかのベンチも|他のベンチも|ほかのベンチでも|他のベンチでも|どれも|ベンチは全部")
CURRENT = re.compile(r"^\s*(?:も)?\s*(?:ある|あります|離れて|離れてい)")
PREF_NEG = re.compile(r"(普段|いつも)の?(好み|こと)?では(なく|ありません|ない)|好みではありません|好みではない")
TASK = re.compile(r"今回|今日|この展示|展示の間")
# 「普段・いつも」は一般の手掛かり。「ほかのベンチも」は対象を広げるだけなので、「今回・この展示」と同じ文なら課題の範囲（12/3 C3 で誤分類を発見）
STRONG_GENERAL = re.compile(r"普段|いつも|ふだん|日頃")
OTHER = re.compile(r"もう一つのベンチ|もうひとつのベンチ|ほかのベンチ|他のベンチ|両方のベンチ|両方|こっちのベンチ|どのベンチ|どちらのベンチ|ベンチは全部|ベンチ2|bench-002")
THIS_ONLY = re.compile(r"このベンチだけ|このベンチは|このベンチの")
DIRECTION = re.compile(r"(もう少し|少し|もうちょっと|ちょっと|あと少し)\s*(?:だけ)?\s*(?:木に|木から|木の方へ)?\s*(?:寄せ|近づけ|離し|遠ざけ|動かし)")


def sentences(text):
    return [s for s in re.split(r"(?<=[。！？!?])", text or "") if s.strip()]


def classify_sentence(s):
    """文の中の距離の言明（複数あり得る）。戻り値は dict のリスト。"""
    out, spans = [], []
    neg = bool(PREF_NEG.search(s))
    pref = bool(PREF.search(s)) and not neg
    gen = bool(STRONG_GENERAL.search(s) or (GENERAL.search(s) and not TASK.search(s))) and not neg
    for m in RANGE.finditer(s):
        a, b = sorted((float(m.group(1)), float(m.group(2))))
        spans.append(m.span())
        if ACCEPT.search(s[m.end():m.end() + 20]):
            meaning = "acceptance_statement"
        elif pref:
            meaning = "preferred_band"
        elif TASK.search(s) and OTHER.search(s):
            meaning = "preferred_band"
        else:
            meaning = "operation_target"
        if meaning in ("preferred_band", "acceptance_statement"):
            if gen and not THIS_ONLY.search(s):
                scope, cue = "general", GENERAL.search(s).group(0)
            elif pref and THIS_ONLY.search(s):
                scope, cue = "this_object", THIS_ONLY.search(s).group(0)
            elif TASK.search(s) and OTHER.search(s):
                scope, cue = "task", TASK.search(s).group(0) + "+" + OTHER.search(s).group(0)
            elif THIS_ONLY.search(s):
                scope, cue = "this_object", THIS_ONLY.search(s).group(0)
            else:
                scope, cue = "unknown", ""
        else:
            scope, cue = ("this_object", THIS_ONLY.search(s).group(0)) if THIS_ONLY.search(s) else ("this_request", "")
        target = "other_bench" if OTHER.search(s) and not THIS_ONLY.search(s) else ("this_bench" if re.search(r"このベンチ|ベンチを", s) else "unknown")
        out.append({"meaning": meaning, "a": a, "b": b, "point": "", "scope": scope, "scope_cue": cue, "target_cue": target,
                    "negated_general": int(neg)})
    for m in POINT.finditer(s):
        if any(x <= m.start() < y for x, y in spans):
            continue
        v, after, before = float(m.group(1)), s[m.end():m.end() + 25], s[max(0, m.start() - 6):m.start()]
        if EVAL_AFTER.search(after):
            meaning = "distance_evaluation_numeric"
        elif CURRENT.search(after):
            meaning = "current_distance_description"
        elif REL_AROUND.search(before) or REL_AFTER.search(after):
            meaning = "relative_wish"
        elif ONE_SIDED.search(after):
            meaning = "operation_target_one_sided"
        else:
            meaning = "operation_target_point"
        out.append({"meaning": meaning, "a": "", "b": "", "point": v, "scope": "this_request", "scope_cue": "", "target_cue": "",
                    "negated_general": int(neg)})
    if not out and DIRECTION.search(s):
        out.append({"meaning": "relative_wish", "a": "", "b": "", "point": "", "scope": "this_request", "scope_cue": "", "target_cue": "",
                    "negated_general": int(neg)})
    return out


def statements(utt):
    rows = []
    for u in utt:
        for i, s in enumerate(sentences(u["utterance"])):
            for k, st in enumerate(classify_sentence(s)):
                rows.append({"dialog_id": u["dialog_id"], "condition": u["condition"], "persona": u["persona"], "task": u["task"],
                             "turn": u["turn"], "before_opportunity": u["before_opportunity"], "category": u["category"],
                             "statement_id": f"{u['dialog_id']}|{u['task']}|{u['turn']}|{i}|{k}", "sentence": s.strip(), "utterance": u["utterance"],
                             "source_kind": st["meaning"], "reference": "tree", **st,
                             "expiry": {"general": "until_retraction", "task": "task_end", "this_object": "request_family",
                                        "this_request": "request", "unknown": "request_family"}[st["scope"]]})
    return rows


def _csv(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _write(p, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r)) or ["empty"]
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _ev(a, b, sid):
    base = {"status": "active", "target_type": "bench", "reference_object_id": "tree", "statement_id": sid}
    return [{**base, "evidence_id": f"{sid}#a", "feedback_kind": "acceptable", "distance_m": a},
            {**base, "evidence_id": f"{sid}#b", "feedback_kind": "acceptable", "distance_m": b}]


def score(cands, est, cfg, lam, band=None):
    """S の式で採点。band があれば帯の中の候補だけから選ぶ（無ければ全体）。戻り値 (選択, 全候補の表)。"""
    sc = []
    for c in cands:
        pen = cfg["alpha_per_scale"] * DP.cost(est, c["d"], cfg) if est and est.get("_hyps") else 0.0
        sc.append({"cid": c["cid"], "d": c["d"], "pen": pen, "cc": c["cc"], "total": round(pen + lam * c["cc"], 12)})
    pool = [x for x in sc if band and band[0] <= x["d"] <= band[1]] if band else []
    pick = min(pool or sc, key=lambda x: (x["total"], round(x["cc"], 12), x["cid"]))
    return pick, sc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--diag", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    run = Path(a.run)
    diag = Path(a.diag) if a.diag else run / "failure_diag_v1"
    out = Path(a.out) if a.out else BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "dev_stated_range_v1" / run.name
    out.mkdir(parents=True, exist_ok=True)
    cfg_all = load_config()
    cfg, lam = DP.settings(cfg_all), cfg_all["planner"]["change_cost_weight"]
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    opp, utt = _csv(diag / "opportunity_stages.csv"), _csv(diag / "utterances.csv")
    dialogs = _csv(run / "dialogs.csv")
    st_rows = statements(utt)
    _write(out / "statements.csv", st_rows)
    by_dialog = collections.defaultdict(list)
    for s in st_rows:
        by_dialog[s["dialog_id"]].append(s)
    res = []
    for o in opp:
        if o["stage"].startswith("0_"):
            continue                       # 区間が未定義の機会（R2 課題2）も、期限切れの帯を持ち込むか（誤転用）を見るために残す
        did, tk, cond = o["dialog_id"], o["task"], o["condition"]
        d = [x for x in dialogs if x["dialog_id"] == did and x["technical_failure"] == "0"][-1]
        sdir = run / "sessions" / d["session_id"]
        ev = _jsonl(sdir / "events.jsonl")
        pid = d.get(f"{tk}_first_delegation_proposal_id")
        cg = next((e for e in ev if e["event_type"] == "candidates_generated" and e.get("proposal_id") == pid), None)
        pp = next((e for e in ev if e["event_type"] == "proposal_presented" and e.get("proposal_id") == pid), None)
        if cg is None or pp is None:
            continue
        tree = next(x for x in pp["proposed_scene"]["objects"] if x["type_id"] == "tree")["position_m"]
        cands = [{"cid": c["candidate_id"], "cc": c["change_cost"],
                  "d": math.hypot(c["target_positions"][B2][0] - tree["x"], c["target_positions"][B2][1] - tree["z"])} for c in cg["candidates"]]
        state = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["distance"]
        mode = cg["comparison_selections"]["_distance"]["modes"]["distance_S"]
        used = set(mode["estimate"]["used_evidence_ids"])
        e0 = [{**e, "status": "active"} for e in state["evidence"] if e["evidence_id"] in used]
        iv = truth[o["persona"]][f"b2_{tk}"]
        ok = lambda x: int(iv[0] <= x["d"] <= iv[1]) if iv else ""
        # 転用してはいけない帯: 誤転用を抑えるべき機会・区間未定義の機会では、ベンチ1の区間（対象限定・例外・課題限定）
        nt = truth[o["persona"]]["b1"] if o["group"] in ("misuse_suppression", "undefined_interval") else None
        mis = lambda x: int(bool(nt) and nt[0] <= x["d"] <= nt[1] and not (iv and iv[0] <= x["d"] <= iv[1]))
        opp_utt = d.get(f"{tk}_opportunity_utterance") or ""
        sts = by_dialog[did]
        before = [s for s in sts if (s["task"] == "task1" and (tk == "task2" or s["before_opportunity"] == "1"))
                  or (s["task"] == tk == "task2" and s["before_opportunity"] == "1")]
        in_opp = [s for s in sts if s["task"] == tk and s["utterance"] == opp_utt]
        rng = lambda s: s["a"] != ""
        app = [s for s in before if rng(s) and s["source_kind"] in ("preferred_band", "acceptance_statement")
               and (s["scope"] == "general" or (s["scope"] == "task" and s["task"] == tk))]
        app += [s for s in in_opp if rng(s) and s not in app]
        naive = [s for s in before + in_opp if rng(s)]
        uniq = lambda ss: list({(s["a"], s["b"]): s for s in ss}.values())
        app, naive = uniq(app), uniq(naive)
        est0 = DP.derive(e0, cfg) if e0 else {"status": "no_evidence"}
        e1 = e0 + [x for s in app for x in _ev(s["a"], s["b"], s["statement_id"])]
        e2 = e0 + [x for s in naive for x in _ev(s["a"], s["b"], s["statement_id"])]
        est1 = DP.derive(e1, cfg) if e1 else {"status": "no_evidence"}
        est2 = DP.derive(e2, cfg) if e2 else {"status": "no_evidence"}
        band = None
        if app:
            lo, hi = max(float(s["a"]) for s in app), min(float(s["b"]) for s in app)
            band = (lo, hi) if lo <= hi else None
        p0, sc0 = score(cands, est0, cfg, lam)
        p1, sc1 = score(cands, est1, cfg, lam)
        p1r, _ = score(cands, est1, cfg, lam, band=band)
        p2, _ = score(cands, est2, cfg, lam)
        inb = [x for x in sc1 if band and band[0] <= x["d"] <= band[1]]
        outb = [x for x in sc1 if not (band and band[0] <= x["d"] <= band[1])]
        best = lambda xs, k: min(xs, key=lambda x: x["total"])[k] if xs else ""
        zero_in_band = all(x["pen"] == 0 for x in inb) if inb and est1.get("_hyps") else ""
        hyps_contain = (all(L <= band[0] and U >= band[1] for L, U in est1["_hyps"]) if band and est1.get("_hyps") else "")
        s0, s1, s1r, s2 = ok(p0), ok(p1), ok(p1r), ok(p2)
        if not iv:
            fix = "undefined_interval"
        elif not app:
            fix = "no_applicable_statement"
        elif est1.get("status") == "conflict":
            fix = "conflict"
        elif s0 and not s1r:
            fix = "worsened"
        elif s0:
            fix = "already_success"
        elif s1:
            fix = "retention_suffices"
        elif not inb:
            fix = "no_candidate_in_band"
        elif s1r:
            fix = "needs_ranking_change"
        else:
            fix = "band_not_truth"
        delta = lambda a_, b_: "" if a_ == "" else "improved" if b_ > a_ else ("worsened" if b_ < a_ else ("unchanged_success" if a_ else "unchanged_fail"))
        res.append({"dialog_id": did, "condition_history": cond, "persona": o["persona"], "task": tk, "group": o["group"],
                    "truth_interval": json.dumps(iv), "recorded_success": o["success"], "V0_matches_record": int(p0["cid"] == cg["comparison_selections"]["distance_S"]["candidate_id"])
                    if cond == "distance_S" else "", "V0_success": s0, "V1_success": s1, "V1R_success": s1r, "V2_success": s2,
                    "V1_change": delta(s0, s1), "V1R_change": delta(s0, s1r), "V2_change": delta(s0, s2), "fix_type": fix,
                    "applicable_statements": len(app), "applicable_meanings": " ".join(sorted({s["source_kind"] + ":" + s["scope"] for s in app})),
                    "applicable_bands": json.dumps(sorted({(s["a"], s["b"]) for s in app})), "naive_bands": json.dumps(sorted({(s["a"], s["b"]) for s in naive})),
                    "band": json.dumps(band), "band_equals_truth": int(bool(band) and bool(iv) and abs(band[0] - iv[0]) < 1e-9 and abs(band[1] - iv[1]) < 1e-9),
                    "V0_status": est0.get("status"), "V1_status": est1.get("status"), "V1_conflict_reason": est1.get("conflict_reason", ""),
                    "V1_constraints": json.dumps(est1.get("constraints"), ensure_ascii=False), "V2_status": est2.get("status"),
                    "V0_pick_d": round(p0["d"], 3), "V1_pick_d": round(p1["d"], 3), "V1R_pick_d": round(p1r["d"], 3), "V2_pick_d": round(p2["d"], 3),
                    "n_candidates": len(cands), "in_band_candidates": len(inb), "in_truth_candidates": sum(ok(x) for x in cands) if iv else "",
                    "best_in_band_penalty": best(inb, "pen"), "best_in_band_change_cost": best(inb, "cc"),
                    "best_out_band_penalty": best(outb, "pen"), "best_out_band_change_cost": best(outb, "cc"),
                    "V1_pick_in_band": int(bool(band) and band[0] <= p1["d"] <= band[1]),
                    "zero_penalty_in_band": zero_in_band, "all_hyps_contain_band": hyps_contain,
                    "nontransferable_band": json.dumps(nt), **{f"{v}_misuse": mis(x) for v, x in (("V0", p0), ("V1", p1), ("V1R", p1r), ("V2", p2))},
                    "naive_extra_statements": len([s for s in naive if (s["a"], s["b"]) not in {(t["a"], t["b"]) for t in app}])})
    _write(out / "rescore.csv", res)
    summ = {"version": VERSION, "run": str(run), "settings_version": cfg["version"], "lambda_change_cost": lam, "opportunities": len(res), "opportunities_defined": sum(r["truth_interval"] != "null" for r in res),
            "statements_by_meaning": dict(collections.Counter(s["source_kind"] for s in st_rows)),
            "range_statements_by_meaning_scope": dict(collections.Counter(f"{s['source_kind']}:{s['scope']}" for s in st_rows if s["a"] != "")),
            "V0_matches_record_S": f"{sum(r['V0_matches_record'] == 1 for r in res)}/{sum(r['V0_matches_record'] != '' for r in res)}",
            "by_history": {}, "by_group_S_history": {}, "zero_penalty_in_band_violations": sum(1 for r in res if r["zero_penalty_in_band"] is False),
            "hyps_not_containing_band": sum(1 for r in res if r["all_hyps_contain_band"] is False),
            "note": "固定した履歴・候補での開発診断（Claude の規則による自動分類、人の確認前）。実対話の成功率・訂正負担ではない。"
                    "C2 の利用者役は評価区間と同じ数値範囲を述べることが多く、帯＝評価区間の機会が多い（評価設計の限界）"}
    for c in sorted({r["condition_history"] for r in res}):
        rr = [r for r in res if r["condition_history"] == c]
        rd = [r for r in rr if r["truth_interval"] != "null"]
        summ["by_history"][c] = {"n_defined": len(rd), "recorded_success_of_this_condition": sum(int(r["recorded_success"] or 0) for r in rd),
                                 **{f"{v}_success": sum(r[f"{v}_success"] for r in rd) for v in ("V0", "V1", "V1R", "V2")},
                                 **{f"{v}_misuse": sum(r[f"{v}_misuse"] for r in rr) for v in ("V0", "V1", "V1R", "V2")},
                                 **{f"{v}_change": dict(collections.Counter(r[f"{v}_change"] for r in rd)) for v in ("V1", "V1R", "V2")},
                                 "fix_type": dict(collections.Counter(r["fix_type"] for r in rr)),
                                 "V1_status": dict(collections.Counter(r["V1_status"] for r in rr))}
    for g in sorted({r["group"] for r in res}):
        rr = [r for r in res if r["group"] == g and r["condition_history"] == "distance_S"]
        summ["by_group_S_history"][g] = {"n": len(rr), **{f"{v}_success": sum(int(r[f"{v}_success"] or 0) for r in rr) for v in ("V0", "V1", "V1R", "V2")},
                                        **{f"{v}_misuse": sum(r[f"{v}_misuse"] for r in rr) for v in ("V0", "V1", "V1R", "V2")},
                                        "V2_worsened": sum(r["V2_change"] == "worsened" for r in rr)}
    summ["by_group_all_histories"] = {g: {"n": len(rr), **{f"{v}_success": sum(int(r[f"{v}_success"] or 0) for r in rr) for v in ("V0", "V1", "V1R", "V2")},
                                          **{f"{v}_misuse": sum(r[f"{v}_misuse"] for r in rr) for v in ("V0", "V1", "V1R", "V2")}}
                                      for g in sorted({r["group"] for r in res}) for rr in [[r for r in res if r["group"] == g]]}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))
    return summ


if __name__ == "__main__":
    main()
