"""pw-dev-v22【2】: 評価側の参考項目の対応（既存木・新植）と、訂正・撤回・単なる逆向きの比較の照合（V22-5 evalref）。研究 API を使わない。"""
import copy
import json
import math
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ（台本）
import spatial_step2_pw_v22 as M  # noqa: E402
import spatial_step2_pw_v22_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402

V, EN, R18 = M.V, SM.EN, SM.R18
H, T, W, mk = R18.H, R18.T, R18.W, R18.mk
FILES_R = M.FILES + (__file__, SM.__file__)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v22_ref.py", "python-backend/plaza_backend/consensus_w22/evaluate22.py")
TMPR = M.TMP / "ref"
REF22 = M.EVAL_PROT / "eval_reference_v22.json"
D = "N1x3_rev"


def build_reference():
    """v21 の評価側の参考項目の写しに、木の由来の対応だけを直したもの（評価側の保存先に一度だけ書く）。"""
    d = copy.deepcopy(V.load(M.EVAL_PROT21 / "eval_reference_v21.json"))
    a, b = "EV" + "21-", "EV" + "22-"
    changed = []
    for g, items in d["groups"].items():
        for it in items:
            it["id"] = it["id"].replace(a, b)
            if g == "1" and it["id"].endswith("-5"):
                it["measure_v21"] = it["measure"]
                it["measure"] = {"item": "seats_near_existing", "scope": "東"}
                it["note"] = (it.get("note") or "") + "。v22: 対象は既存の木なので、新植の木を含む rest_seats から、初期配置の木だけを数える seats_near_existing に替えた（距離 3.5 m・範囲の判定は同じ）"
                changed.append({"group": g, "suffix": "-5", "from": "rest_seats", "to": "seats_near_existing"})
    d.update(version="pw-eval-reference-v22", marker_ids=[x.replace(a, b) for x in d["marker_ids"]], derived_from="v21/protocol/evaluator_only/eval_reference_v21.json（変えていない）", changes=changed)
    M.write_once(REF22, d, normal=False)
    return V.load(REF22)


# ------------------------------------------------------------------------------------ 木の由来の対照
def layouts(E):
    """既存木のみ・新植のみ・両方・西だけ・距離の外の配置（公開の置き場と編集の検証を通したもの）。"""
    sc, st0 = E["sc"], E["st0"]
    slots = sc.spec["slots"]
    trees = [(o["x"], o["z"]) for o in st0["objects"] if o["type"] == "tree"]
    dmin = lambda s, ts: min(math.hypot(s["x"] - x, s["z"] - z) for x, z in ts)  # noqa: E731
    ben, pt = [s for s in slots if s.get("for_type", "bench") == "bench"], [s for s in slots if s.get("for_type") == "tree"]

    def ap(ops):
        r = P13.apply13(sc, st0, ops)
        return r["state"].to_json() if r["ok"] else None
    B = lambda s: {"op": "add_object", "type": "bench", "slot": s["id"]}  # noqa: E731
    Tt = lambda s: {"op": "add_object", "type": "tree", "slot": s["id"]}  # noqa: E731
    mid = E["scopes"]["東"]["rect"][0]
    east, west = [s for s in ben if s["x"] > mid], [s for s in ben if s["x"] < mid]
    pick = lambda cands: next((x for x in cands if x[1] is not None), (None, None))  # noqa: E731
    ex_e = pick((([B(s)], ap([B(s)])) for s in east if dmin(s, trees) <= 3.5))
    ex_w = pick((([B(s)], ap([B(s)])) for s in west if dmin(s, trees) <= 3.5))
    far = pick((([B(s)], ap([B(s)])) for s in east if dmin(s, trees) > 3.5))
    pl = pick((([Tt(t), B(s)], ap([Tt(t), B(s)])) for t in pt for s in east if dmin(s, trees) > 3.5 and math.hypot(s["x"] - t["x"], s["z"] - t["z"]) <= 3.5))
    both = pick((([Tt(t), B(s)], ap([Tt(t), B(s)])) for t in pt for s in east if dmin(s, trees) <= 3.5 and math.hypot(s["x"] - t["x"], s["z"] - t["z"]) <= 3.5))
    return {"base": ([], st0), "existing_only_east": ex_e, "planted_only_east": pl, "both_east": both, "existing_only_west": ex_w, "east_far_from_any_tree": far}


EXPECT_L = {"base": (0, 0, 0), "existing_only_east": (3, 3, 0), "planted_only_east": (3, 0, 3), "both_east": (3, 3, 3), "existing_only_west": (0, 0, 0), "east_far_from_any_tree": (0, 0, 0)}   # (rest_seats@東, seats_near_existing@東, seats_near_planted@東)
# ------------------------------------------------------------------------------------ 訂正・撤回・逆向き
SIT = TU.SIT_X                                                                 # 今回は中央の芝生より屋根の下の席を優先
C_ = lambda a, b, s, p, t, cm: dict(H.CMP(a, b, s, p, t), change_marker=cm)  # noqa: E731
REV_T, REV_U = "やっぱり今回は屋根の下の席より中央の芝生を優先してほしいです。", "今回は屋根の下の席より中央の芝生を優先してほしいです。"
PER = "今後も中央の芝生より屋根の下の席を優先してほしいです。"
PERC = "やっぱり今後は屋根の下の席より中央の芝生を優先してほしいです。"
WDR = "さっきの、屋根の下の席を優先という話は取り消します。"
X2 = {
    "V1_correction_marked": (SIT, T(REV_T, [C_("lawn_area", "covered_seats", REV_T.rstrip("。").replace("です", ""), "this_turn", "situational_priority", True)], "request_change")),
    "V2_correction_marker_missing": (SIT, T(REV_T, [C_("lawn_area", "covered_seats", REV_T.rstrip("。").replace("です", ""), "this_turn", "situational_priority", False)], "request_change")),
    "V3_unmarked_reversal": (SIT, T(REV_U, [C_("lawn_area", "covered_seats", REV_U.rstrip("。").replace("です", ""), "this_turn", "situational_priority", False)], "request_change")),
    "V4_priority_withdrawn": (SIT, T(WDR, [mk(type="withdrawal", span="屋根の下の席を優先という話は取り消します", item="covered_seats", persistence="persistent", change_marker=True)], "request_change")),
    "V5_persistent_then_this_turn": (T(PER, [C_("covered_seats", "lawn_area", PER.rstrip("。").replace("です", ""), "persistent", "importance_comparison", False)], "request_change"),
                                     T(REV_U, [C_("lawn_area", "covered_seats", REV_U.rstrip("。").replace("です", ""), "this_turn", "situational_priority", False)], "request_change")),
    "V6_persistent_corrected": (T(PER, [C_("covered_seats", "lawn_area", PER.rstrip("。").replace("です", ""), "persistent", "importance_comparison", False)], "request_change"),
                                T(PERC, [C_("lawn_area", "covered_seats", PERC.rstrip("。").replace("です", ""), "persistent", "importance_comparison", True)], "request_change"))}
EXPECT_R = {  # (支援側の巡 2 の状態, 評価側の逆向きの種類, 評価側の重点, 一致)
    "V1_correction_marked": ("favours:lawn_area", "explicit_correction", "lawn_area", True), "V2_correction_marker_missing": ("neutral", "explicit_correction", "lawn_area", False), "V3_unmarked_reversal": ("neutral", "unmarked_reversal", "lawn_area", False),
    "V6_persistent_corrected": ("favours:lawn_area", "explicit_correction", "lawn_area", True)}
COND = {
    "request": "【2】（RES-06・04、IMP-04）",
    "purpose": "(1) 既存木を対象とする参考項目を、新植を含まない測定量に対応させる別版を作り、既存木のみ・新植のみの配置で確かめる。(2) V21-3 の S4（言い直しの後の支援側と評価側の不一致）について、明示的な訂正・撤回と単なる逆向きの比較を分けて照合する",
    "measure_review": "rest_seats（scene_w: 最も近い木から 3.5 m 以内。木の由来を問わない）、seats_near_existing（measures13: 初期配置の木から 3.5 m 以内。移植したものを含む）、seats_near_planted（新植の木から 3.5 m 以内）。範囲はどれもベンチの中心の位置（東＝敷地の東西の中線より東）で判定し、木の位置では判定しない。この環境では既存木の移動・撤去は許されていないので、移植は起きない",
    "layouts": {"names": list(EXPECT_L), "expected (rest@東, existing@東, planted@東)": EXPECT_L}, "reference_change": "1 班の第 5 項目だけを seats_near_existing・東に替える。ほかの項目（木の由来を限らない 3 班・5 班の休憩の席、新植を対象とする 1 班の第 4 項目など）は変えない。v21 の参考項目と保存値は変えない",
    "reversal_cases": {k: {"round1": v[0]["text"], "round2": v[1]["text"], "marker_in_mock": bool(v[1]["evidence"][0].get("change_marker")), "expected": EXPECT_R.get(k, "期待を置かない（扱いを記録する）")} for k, v in X2.items()},
    "reversal_path": "台本の本人役・模擬の I′（変更の印は I′ v16 の指示文の規則『やっぱり・考えが変わってなどの時だけ true』に合わせる。V2 は印を落とした模擬）・runner22・support21（CS0・方式 B）。巡 1 の試行は候補なし（配置のない試行。V5・V6 は通常の試行）。巡 2 の試行で比べる",
    "criteria": ["F1 6 つの配置で、3 つの測定量が期待の値になる（既存木のみ・新植のみが区別される）", "F2 参考項目の別版で、新植のみの配置の第 5 項目が present にならず、既存木のみの配置では present になる。v21 の版では新植のみでも present になる", "F3 v21 の参考項目のファイルが変わっていない。別版の変更は 1 項目だけ",
                 "F4 V1・V2・V3・V6 の支援側の状態・評価側の種類と重点・一致が期待どおり（V2 が V21-3 の S4 の再現）", "F5 V4・V5 の支援側と評価側の扱いを記録し、不一致を保存した", "F6 V21-3 の S4 の模擬の抽出に変更の印がなかったことを、保存した条件の時点のソースで確かめた"],
    "not_claimed": "実 LLM の I′ が変更の印を正しく付けるかは未確認。逆向きの比較の扱い（打ち消すか、最後の表明を採るか）は研究判断で、どちらにも合わせていない"}


def run_reversal(args):
    name, d = args
    r1, r2 = X2[name]
    script = {"X": [R18.OPEN["X"], r1, r2, R18.ACCEPT, R18.ACCEPT], "Y": [R18.OPEN["Y"], R18.RY[0], R18.RY[0], R18.ACCEPT, R18.ACCEPT]}
    tm = TU.textmap20()
    for t in (r1, r2):
        tm[t["text"]] = t["evidence"]
    inj = {} if name in ("V5_persistent_then_this_turn", "V6_persistent_corrected") else {"P002": "no_candidates"}
    s = SM.Sim22(d, {"plan": [[D, ["B"]]], "cs": "CS0", "support": "real", "max_proposals": 3}, script, tm, make_support=lambda S, dd, m: EN.support21(S.E, inject=inj, modes=("B",)))
    s.run()
    st = SM.state_of(d, D, "B")
    a = next(x for x in st["attempt_log"] if x["round"] == "round2")
    tr = st["support_trace"][a["proposal_id"]]
    eff = ((tr.get("effective_this_turn") or {}).get("X") or {}).get("used_in_selection") or {}
    w = ((tr.get("weights") or {}).get("B") or {}).get("X") or {}
    top = max(w, key=w.get) if w and max(w.values()) - min(w.values()) > 1e-9 else None
    texts = [u for u in st["utterances"] if u.get("text")]
    fp = EV22.focus22(texts, "X", 2, [x for x in st["attempt_log"] if EV22.rn(x["round"]) < 2])
    rv = fp["reversal22"]
    top = top or (next(iter(w)) if len(w) == 1 else None)
    sup = f"only:{top}" if len(w) == 1 else f"favours:{top}" if top else "neutral" if w else "no_weights"
    return name, {"support": {"weights_X": w, "state": sup, "situational_applied": bool(eff.get("situational_applied")), "conflicts": [c.get("kind") for c in eff.get("situational_conflicts") or []], "set_aside": [c.get("reason") for c in eff.get("situational_set_aside") or []],
                              "active_wish_items": sorted({r.get("item") for r in (tr.get("records_export") or {}).get("X") or [] if r.get("type") == "wish" and r.get("status", "active") == "active"} - {None})},
                  "evaluator": {"focus": fp.get("item"), "category": fp.get("category"), "validity": fp.get("validity"), "reversals": rv["rows"], "reading_unsettled": rv["reading_unsettled"], "withdrawn": fp.get("withdrawn")},
                  "agree": (top == fp.get("item")) if (top or fp.get("item")) else True, "attempts": [[x["proposal_id"], x["class"]] for x in st["attempt_log"]], "terminated": st["terminated"]["reason"]}


def cmd_evalref(a):
    from multiprocessing import Pool
    M.conditions("V22-5_evalref", COND)
    with M.Unit("V22-5_evalref", files=FILES_R, impl_files=IMPL_R, implemented="eval_reference_v22（評価側）・evaluate22（逆向きの表明の種類）") as u:
        c, crit, out = COND["criteria"], {}, {}
        h0 = V.file_sha(M.EVAL_PROT21 / "eval_reference_v21.json")
        ref22 = build_reference()
        ref21 = V.load(M.EVAL_PROT21 / "eval_reference_v21.json")
        E = EN.env21("CS2")
        Mz = E["measurer"]
        L, rows = layouts(E), {}
        g5 = {k: next(x for x in r["groups"]["1"] if x["id"].endswith("-5")) for k, r in (("v21", ref21), ("v22", ref22))}
        for n, (ops, st) in L.items():
            if st is None:
                rows[n] = {"error": "配置を作れない"}
                continue
            vals = tuple(int(Mz.value(st, it, "東")) for it in ("rest_seats", "seats_near_existing", "seats_near_planted"))
            res = {k: A21.reference_eval21(Mz, [it], E["st0"], st)[0]["result"] for k, it in g5.items()}
            rows[n] = {"ops": [o["op"] + ":" + str(o.get("type")) for o in ops or []], "values": vals, "expected": EXPECT_L[n], "existing_tree_item": res}
        out["layouts"] = rows
        crit[c[0]] = all(tuple(r.get("values") or ()) == EXPECT_L[n] for n, r in rows.items())
        crit[c[1]] = rows["planted_only_east"]["existing_tree_item"] == {"v21": "present", "v22": "absent"} and rows["existing_only_east"]["existing_tree_item"] == {"v21": "present", "v22": "present"}
        diff = [1 for g in ref21["groups"] for x, y in zip(ref21["groups"][g], ref22["groups"][g]) if x["measure"] != y["measure"]]
        out["reference"] = {"n_items": {g: len(x) for g, x in ref22["groups"].items()}, "n_changed": len(diff), "v21_file_unchanged": V.file_sha(M.EVAL_PROT21 / "eval_reference_v21.json") == h0, "d1_d2": "適用しない（図に物体の位置がない）",
                            "status_counts": {g: {s: sum(1 for i in x if i["status"] == s) for s in ("measurable", "proxy", "unmeasurable", "not_applicable")} for g, x in ref22["groups"].items()}, "tree_permissions": {k: E["public_scene"]["edit_permissions"]["tree"][k] for k in ("move", "remove")}}
        crit[c[2]] = out["reference"]["v21_file_unchanged"] and len(diff) == 1
        if TMPR.exists():
            shutil.rmtree(TMPR)
        with Pool(min(6, max(2, a.procs))) as pool:
            rv = dict(pool.imap_unordered(run_reversal, [(n, str(TMPR / n)) for n in X2], chunksize=1))
        out["reversals"] = {n: rv[n] for n in X2}
        ok = {}
        for n, (s, k, f, ag) in EXPECT_R.items():
            r = rv[n]
            ok[n] = r["support"]["state"] == s and [x["kind"] for x in r["evaluator"]["reversals"] if x["live"]] == [k] and r["evaluator"]["focus"] == f and r["agree"] == ag
        out["expected_ok"] = ok
        crit[c[3]] = all(ok.values())
        out["mismatches"] = [{"case": n, "support": r["support"]["state"], "evaluator_focus": r["evaluator"]["focus"], "evaluator_reversal": [x["kind"] for x in r["evaluator"]["reversals"]]} for n, r in rv.items() if not r["agree"]]
        crit[c[4]] = all(n in rv and rv[n]["terminated"] for n in ("V4_priority_withdrawn", "V5_persistent_then_this_turn"))
        import gzip
        src = json.load(gzip.open(M.OUT21 / "protocol/conditions/V21-3_records.sources.json.gz", "rt", encoding="utf-8"))["python-backend/analysis/spatial_step2_pw_v21_rec.py"]
        line = next(x for x in src.splitlines() if x.startswith("SIT_REV = "))
        ev = H.CMP("lawn_area", "covered_seats", "x", "this_turn", "situational_priority")
        out["v21_S4_fixture"] = {"source_line_has_marker": "change_marker" in line, "mock_change_marker": bool(ev.get("change_marker")), "text_has_correction_word": "やっぱり" in line}
        crit[c[5]] = not out["v21_S4_fixture"]["source_line_has_marker"] and not out["v21_S4_fixture"]["mock_change_marker"] and out["v21_S4_fixture"]["text_has_correction_word"]
        u.criteria = crit
        u.save("v5/v5_evalref.json", M.head("V22-5_evalref", "reference_items_and_reversals", FILES_R, criteria=crit, **out))
        u.findings = [f"参考項目の変更 {len(diff)} 件", f"逆向きの表明の不一致 {len(out['mismatches'])}/{len(rv)}"]
        u.unverified = ["実 LLM の I′ の変更の印", "逆向きの比較の扱い（研究判断）"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"evalref": cmd_evalref}
