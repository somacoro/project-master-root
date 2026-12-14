"""pw-dev-v4: 同点規則の事後の感度確認、優先発話を変えた 36 通りの探索的比較、実LLM接続前の局所修正、I′ 新版と R2 の無送信確認（2026-12-14）。API 0。

  python analysis/spatial_step2_pw_v4.py tie        # §1 v3 比較3の同点規則（実際に使った候補順 対 事前保存した tie-public-change-v1）
  python analysis/spatial_step2_pw_v4.py prereg     # §2・§3 の発話・期待する意味・抽出規則・比較条件・採点方法を保存（追加結果を見る前）
  python analysis/spatial_step2_pw_v4.py priority   # §2・§3 4条件×3発話条件×3方式＝36通りの次案選択と、公開希望・推定効用・模擬効用の区別
  python analysis/spatial_step2_pw_v4.py local      # §4 確定イベントの再生・数量と対象と範囲の検証・復元の読み分け・本人役の入力
  python analysis/spatial_step2_pw_v4.py iprime     # §5-1 I′ 新版の仕様・検証・モックでの接続確認（送信なし）
  python analysis/spatial_step2_pw_v4.py r2dry      # §5-2 R2 の無送信の要求本文・終了規則・見積り（送信なし）
  python analysis/spatial_step2_pw_v4.py all
v3 以前のコード・保存結果・事前固定は読むだけで変えない。結果は doc/.../pref_weights/v4/runs/<RUN_ID>/ に置く。
支援側の記録（support/）、評価側だけの記録（evaluator_only/）、本人役だけの記録（persona_only/）、監査（audit/）を別の保存先にする。
"""
import argparse
import copy
import hashlib
import inspect
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_followup as FU  # noqa: E402
import spatial_step2_pw_v2 as V2  # noqa: E402
import spatial_step2_pw_v3 as V3  # noqa: E402  （v3 の関数は読み込んで呼ぶだけ。v3 の保存先には書かない）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import evaluate_w as EW  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import weights as WT  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w3.extract3 import Extractor3  # noqa: E402
from plaza_backend.consensus_w3.records3 import RecordStore3  # noqa: E402
from plaza_backend.consensus_w4 import PW4_VERSION  # noqa: E402
from plaza_backend.consensus_w4 import dialogue4 as D4  # noqa: E402
from plaza_backend.consensus_w4 import iprime2 as I2  # noqa: E402
from plaza_backend.consensus_w4 import pipeline4 as P4  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w4 import select4 as S4  # noqa: E402
from plaza_backend.consensus_w4.eventlog import EventLog, EventLogError  # noqa: E402
from plaza_backend.consensus_w4.extract4 import Extractor4  # noqa: E402
from plaza_backend.consensus_w4.records4 import RecordStore4  # noqa: E402

RUN_ID = "pw-v4-20261214a"
OUT = PW.OUT / "v4"
RUN = OUT / "runs" / RUN_ID
SUP, EVD, AUD, PER = RUN / "support", RUN / "evaluator_only", RUN / "audit", RUN / "persona_only"
PROTO = OUT / "protocol"
V3RUN = PW.OUT / "v3" / "runs" / "pw-v3-20261214a"
ITEMS4 = ("lawn_area", "event_area", "seats", "rest_seats")
TIE_PREREG = "tie-public-change-v1"
TIE_LEGACY = "candidate_order"


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rel(p):
    return str(Path(p).relative_to(PW.ROOT))


def feats(c):
    return {k: c["features"][k] for k in ITEMS4}


def change_word(v, vb):
    if v is None or vb is None:
        return None
    return "improve" if v > vb + 1e-9 else "worsen" if v < vb - 1e-9 else "maintain"


def wish_changes(ev, wishes, cand, base):
    """有効で評価できる希望ごとの、基準案からの変化（公開の配置から数えた値）。"""
    out = []
    for w in wishes:
        v, vb = ev.value(cand, w["item"], w["scope"]), ev.value(base, w["item"], w["scope"])
        out.append({"person": w["person"], "item": w["item"], "scope_key": w["scope_key"], "base_value": vb, "value": v, "change": change_word(v, vb)})
    return out


# ==================================================================================== §1 比較3の同点規則の事後の感度確認
def tie_scene(sid, region):
    """v3 の correction_support と同じ場面・候補・記録を作り、P003 と P004 の同点規則だけを変える。"""
    S0 = V2.saved(sid)
    p2 = V3.constructed_p2(S0, region)
    scene = S0["scene"]
    st2 = SW.State.from_json(p2["state"])
    c3, _ = CG.generate(scene, st2, "P3_", 2, None, "P002")
    base3 = next(c for c in c3 if c["n_edits"] == 0)
    by3 = {c["cand_id"]: c for c in c3}
    methods = ("A", "B", "Bplus", "E")
    rules = {"legacy": {"tie_rule": TIE_LEGACY}, "prereg": {"tie_rule": TIE_PREREG}}
    sup = {"scene": sid, "n_P003_candidates": len(c3), "P003_candidate_set_hash": CA.candidate_set_hash(c3), "seqs": {}}
    ledger, ectx = [], {}
    for qname, q in V3.CORRECTION_SEQS.items():
        S, scene, ev, props, X = V3.ctx_for(sid, {"P002": (dict(p2, cand_id="P002"), "P001")})
        store = RecordStore3(["G3", "G4"])
        V3.feed(store, X, ev, props, V3.input_phase())
        V3.feed(store, X, ev, props, [{"person": "G4", "uid": f"G4-q-{i}", "text": t, "base": "P002"} for i, t in enumerate(q["texts"])])
        og = store.op_goals_active("P002")
        wishes = P3.wish_table(store, ["G3", "G4"], "P002")
        w_next = {m: store.person_model("G4", m, "P003")["weights"] for m in methods}
        row = {"n_op_goals": len(og), "P003": {}, "P004": {}}
        p3_of_rule = {}
        for rname, rs in rules.items():
            per = {}
            for m in methods:
                pms = {p: store.person_model(p, m, "P002") for p in ("G3", "G4")}
                r = S3.score3(ev, c3, pms, og, base3, rs)
                ledger.append({"scene": sid, "seq": qname, "call": f"P003:{rname}:{m}", "declared_for_this_condition": rs["tie_rule"], "effective": r["settings"]["tie_rule"],
                               "preregistered_primary": TIE_PREREG, "matches_prereg": r["settings"]["tie_rule"] == TIE_PREREG})
                c = by3[r["chosen"]]
                st_c, alog = SW.apply_edits(scene, st2, c["ops"])
                f_c = scene.features(st_c)
                f_c.pop("_masks", None)
                per[m] = {"chosen": r["chosen"], "n_ties": r["n_ties"], "ties": r["ties"][:12], "physical_key": c["physical_key"], "ops_text": FU.ops_text(c), "features": feats(c),
                          "op_unmet": r["by_id"][r["chosen"]]["op_unmet"], "total": r["by_id"][r["chosen"]]["total"],
                          "applied_all": all(l["result"] == "applied" for l in alog), "recomputed_matches": all(f_c[k] == c["features"][k] for k in ITEMS4),
                          "wish_changes_vs_P002": wish_changes(ev, wishes, c, base3)}
            row["P003"][rname] = per
            p3_of_rule[rname] = per["B"]["chosen"]         # v3 と同じく、P003 は方式 B の選択を適用する
        row["P003_same_layout_across_rules"] = {m: row["P003"]["legacy"][m]["physical_key"] == row["P003"]["prereg"][m]["physical_key"] for m in methods}
        row["P003_same_features_across_rules"] = {m: row["P003"]["legacy"][m]["features"] == row["P003"]["prereg"][m]["features"] for m in methods}
        row["P003_same_across_methods"] = {rname: len({v["chosen"] for v in per.values()}) == 1 for rname, per in row["P003"].items()}
        # P004: 各規則で選ばれた P003 を基準に、G4 単独の第一候補を両方の規則で求める
        c4_cache, ectx[qname] = {}, {}
        for r3 in rules:
            pid = p3_of_rule[r3]
            if pid not in c4_cache:
                st3 = SW.State.from_json(by3[pid]["state"])
                c4, _ = CG.generate(scene, st3, "P4_", 2, None, "P003")
                c4_cache[pid] = (c4, next(c for c in c4 if c["n_edits"] == 0))
            c4, base4 = c4_cache[pid]
            by4 = {c["cand_id"]: c for c in c4}
            for r4, rs in rules.items():
                nxt = {}
                for m in methods:
                    pm = {"G4": store.person_model("G4", m, "P003")}
                    r = S3.score3(ev, c4, pm, [], base4, rs)
                    ledger.append({"scene": sid, "seq": qname, "call": f"P004:P003={r3}:{r4}:{m}", "declared_for_this_condition": rs["tie_rule"], "effective": r["settings"]["tie_rule"],
                                   "preregistered_primary": TIE_PREREG, "matches_prereg": r["settings"]["tie_rule"] == TIE_PREREG})
                    c = by4[r["chosen"]]
                    nxt[m] = {"alone_top": r["chosen"], "alone_ties": r["ties"][:20], "n_ties": r["n_ties"], "features": feats(c), "physical_key": c["physical_key"], "ops_text": FU.ops_text(c),
                              "wish_changes_vs_P003": wish_changes(ev, [w for w in wishes if w["person"] == "G4"], c, base4)}
                key = f"P003_{r3}__P004_{r4}"
                row["P004"][key] = {"P003_base": pid, "P003_base_features": feats(by3[pid]), "n_P004_candidates": len(c4), "P004_candidate_set_hash": CA.candidate_set_hash(c4), "alone_top": nxt}
                ectx[qname][key] = {"c4": c4, "w_next": w_next, "nxt": nxt}
        row["G4_weights_next_turn"] = w_next
        row["P003_base_differs_between_rules"] = p3_of_rule["legacy"] != p3_of_rule["prereg"]
        sup["seqs"][qname] = row
    return sup, ledger, {"S": S0, "ectx": ectx}


def tie_evaluate(sid, cx):
    """評価側: v3 の correction_evaluate をそのまま使い、同点規則の条件ごとに P004 の判定を出す。保持案対の予測は選択した配置を使わない別経路。"""
    out = {"_label": "評価側だけ（模擬の真の選好は実在の班と区別した既存の設定。支援側へ戻さない）", "scene": sid, "conditions": {}}
    keys = sorted(next(iter(cx["ectx"].values())))
    for key in keys:
        c = {"S": cx["S"], "ctx": {q: cx["ectx"][q][key] for q in V3.CORRECTION_SEQS}}
        out["conditions"][key] = V3.correction_evaluate(sid, None, c)
    return out


def tie():
    t0 = time.time()
    saved_sup = load(V3RUN / "support" / "compare" / "comparison3_corrections.json")["scenes"]
    saved_ev = load(V3RUN / "evaluator_only" / "compare" / "comparison3_evaluation.json")["scenes"]
    prereg = load(PW.OUT / "v3" / "protocol" / "prereg_pw_v3_compare.json")
    methods = ("A", "B", "Bplus", "E")
    summary = {"prereg_tie_rule": prereg["tie_rule"], "v3_code_used": "spatial_step2_pw_v3.py の select_block と correction_support が LEGACY（候補順）を指定（12/14 の再照合で確認済み）",
               "status": "事前条件との差に関する事後の感度確認。v3 の結果・事前固定は置き換えない", "scenes": {}}
    all_ledger = []
    for sid, region in (("sk_center_limited", "R_lawn_c"), ("sk_split_path", "R_lawn_w")):
        sup, ledger, cx = tie_scene(sid, region)
        evd = tie_evaluate(sid, cx)
        all_ledger += ledger
        B.save_support(SUP / "tie" / f"tie_sensitivity_{sid}.json", sup)
        jdump(EVD / "tie" / f"tie_evaluation_{sid}.json", evd)
        sc = {"n_P003_candidates": sup["n_P003_candidates"], "seqs": {}}
        for q, row in sup["seqs"].items():
            sv = saved_sup[sid]["seqs"][q]
            as_run = "P003_legacy__P004_legacy"
            repro = {"P003_chosen": {m: row["P003"]["legacy"][m]["chosen"] == sv["P003_selection"][m]["chosen"] for m in methods},
                     "P003_n_ties": {m: row["P003"]["legacy"][m]["n_ties"] == sv["P003_selection"][m]["n_ties"] for m in methods},
                     "P004_alone_top": {m: row["P004"][as_run]["alone_top"][m]["alone_top"] == sv["P004_alone_top"][m]["alone_top"] for m in methods},
                     "n_P004_candidates": row["P004"][as_run]["n_P004_candidates"] == sv["n_P004_candidates"],
                     "weights_next_turn": row["G4_weights_next_turn"] == sv["G4_weights_next_turn"]}
            e_run = evd["conditions"][as_run]["seqs"][q]
            e_pre = evd["conditions"]["P003_prereg__P004_prereg"]["seqs"][q]
            e_saved = saved_ev[sid]["seqs"][q]
            repro["evaluation_identical_to_saved"] = e_run == e_saved
            pairs_same = all(e_pre["per_truth"][t]["heldout_pairs"] == e_saved["per_truth"][t]["heldout_pairs"] for t in e_saved["per_truth"])
            nxt_diff = []
            for key in evd["conditions"]:
                for t, pt in evd["conditions"][key]["seqs"][q]["per_truth"].items():
                    for m in methods:
                        a, b = e_saved["per_truth"][t]["next_candidate_set"][m], pt["next_candidate_set"][m]
                        if key != as_run and (a["outcome"] != b["outcome"] or abs(a["regret"] - b["regret"]) > 1e-9):
                            nxt_diff.append({"condition": key, "truth": t, "method": m, "as_run": [a["outcome"], a["regret"]], "this": [b["outcome"], b["regret"]]})
            sc["seqs"][q] = {
                "reproduces_saved_v3": repro, "all_reproduced": all(all(v.values()) if isinstance(v, dict) else v for v in repro.values()),
                "P003": {r: {m: {k: row["P003"][r][m][k] for k in ("chosen", "n_ties", "ops_text", "features", "op_unmet")} for m in methods} for r in ("legacy", "prereg")},
                "P003_same_layout_across_rules": row["P003_same_layout_across_rules"], "P003_same_features_across_rules": row["P003_same_features_across_rules"],
                "P003_same_across_methods": row["P003_same_across_methods"], "P003_base_differs_between_rules": row["P003_base_differs_between_rules"],
                "P003_wish_changes_differ": {m: row["P003"]["legacy"][m]["wish_changes_vs_P002"] != row["P003"]["prereg"][m]["wish_changes_vs_P002"] for m in methods},
                "P004": {key: {"P003_base": v["P003_base"], "n_candidates": v["n_P004_candidates"],
                               "alone": {m: {k: v["alone_top"][m][k] for k in ("alone_top", "n_ties", "ops_text", "features")} for m in methods}} for key, v in row["P004"].items()},
                "heldout_pairs_identical_to_saved_under_prereg": pairs_same, "next_set_outcome_differences_vs_as_run": nxt_diff}
        summary["scenes"][sid] = sc
    n_calls = len(all_ledger)
    summary["effective_settings"] = {"n_selection_calls": n_calls, "n_effective_equals_declared_for_condition": sum(1 for x in all_ledger if x["effective"] == x["declared_for_this_condition"]),
                                     "n_matching_prereg_primary": sum(1 for x in all_ledger if x["matches_prereg"]),
                                     "note": "v3 の実行に当たるのは legacy の呼び出し。事前保存の主規則と一致するのは prereg の呼び出しだけ"}
    B.save_support(SUP / "tie" / "effective_settings_ledger.json", {"ledger": all_ledger})
    summary["elapsed_sec"] = round(time.time() - t0, 1)
    jdump(AUD / "tie_summary.json", summary)
    for sid, sc in summary["scenes"].items():
        for q, v in sc["seqs"].items():
            print(sid, q, "repro", v["all_reproduced"], "P003 legacy/prereg", {m: (v["P003"]["legacy"][m]["chosen"], v["P003"]["legacy"][m]["n_ties"], v["P003"]["prereg"][m]["chosen"]) for m in methods},
                  "sameLayout", v["P003_same_layout_across_rules"], "sameFeat", v["P003_same_features_across_rules"], "pairsSame", v["heldout_pairs_identical_to_saved_under_prereg"])
            for key, pv in v["P004"].items():
                print("    ", key, pv["P003_base"], pv["n_candidates"], {m: (a["alone_top"], a["n_ties"], a["features"]["lawn_area"], a["features"]["seats"]) for m, a in pv["alone"].items()})
            print("     next diffs", len(v["next_set_outcome_differences_vs_as_run"]), v["next_set_outcome_differences_vs_as_run"][:6])
    print(summary["effective_settings"], "elapsed", summary["elapsed_sec"])
    return summary


# ==================================================================================== §2・§3 優先発話を変えた 36 通り（条件の事前保存）
PART = {"source_variant": "large", "name": "large_slotsafe"}
PRIORITY_TEXTS = {
    "U0_none": None,
    "U1_lawn_first": "座席を増やすことより芝生を広くすることを重視したい",
    "U2_seats_first": "芝生を広くすることより座席を増やすことを重視したい",
}
PRIORITY_EXPECT = {
    "U0_none": {"events": [], "comparison": None, "weights_note": "対象者の重みは A・B・E とも等しい（優先関係の証拠がない。3方式が同じ重みになるのは構成上の帰結）"},
    "U1_lawn_first": {"events": ["importance_comparison"], "comparison": {"preferred": "lawn_area", "over": "seats"},
                      "weights_note": "B: 芝生 0.6333・座席 0.3667（v0 の格子と尤度）、E: 芝生 2/3・座席 1/3、A: 等重み"},
    "U2_seats_first": {"events": ["importance_comparison"], "comparison": {"preferred": "seats", "over": "lawn_area"},
                       "weights_note": "B: 座席 0.6333・芝生 0.3667、E: 座席 2/3・芝生 1/3、A: 等重み"},
}
CONDS = {
    "SK_normal": {"label": "境南・通常形", "family": "sakai", "env": "sakai_v3", "partial": False, "target": "G4", "other": "G3", "uid": "G4-c1", "v3_run": "SK_v3slots_from_same_P001"},
    "SK_partial": {"label": "境南・部分形あり", "family": "sakai", "env": "sakai_v3", "partial": True, "target": "G4", "other": "G3", "uid": "G4-c1", "v3_run": "SK_v3slots_partial_from_same_P001"},
    "LS_normal": {"label": "L字型・通常形", "family": "lsite", "env": "lsite_TBG", "partial": False, "target": "PA", "other": "PB", "uid": "PA-c1", "v3_run": "LS_TBG"},
    "LS_partial": {"label": "L字型・部分形あり", "family": "lsite", "env": "lsite_TBG", "partial": True, "target": "PA", "other": "PB", "uid": "PA-c1", "v3_run": "LS_TBG_partial"},
}
MODES = ("A", "B", "E")
METRICS36 = {
    "m1_focus_physical": "① 公開発話で重視された項目（U1＝芝生、U2＝座席）について、対象者の希望の対象範囲で数えた物理量の、P001 から選ばれた案への変化（改善・維持・悪化と値）。"
                         "U0 は重点項目を仮定せず、芝生と座席の両方の変化を示す",
    "m2_own_other_wishes": "② 対象者の他の有効で評価できる公開希望（非重点項目）の変化",
    "m3_others_wishes": "③ 他者の有効で評価できる公開希望それぞれの変化（維持・改善・悪化）。未確定で保留中の希望は達成・維持に数えず、除外した項目と理由を記録する。"
                        "他者に評価できる希望が一つもない時は『判定する項目なし』として区別する",
    "m4_estimated_utility": "④ 支援側の推定効用（各方式が自分の重みで計算した値）と、同じ重み（A の等重み・B の重み・E の重み）で全方式の選択案を再評価した値。"
                            "各方式が自分の重みで出した効用の大小だけで方式の優劣を言わない",
    "m5_simulated_utility": "⑤ 評価側の既存の模擬選好による各人の効用（評価側だけ。境南は PS_a・PS_b、L字型は LSITE_TRUTHS。発話条件・方式で変えない）と、項目別の内訳",
    "m6_acceptance": "⑥ 明示された許容条件・受容反応。今回の機構比較には本人役の反応がないので『未評価』",
    "levels_when_priority_stated": ["L1 重点項目が改善した", "L2 L1 かつ 他者の評価できる希望が全て維持された（悪化なし）", "L3 L2 かつ 本人の非重点項目も維持された"],
    "denominators": {"selections": 36, "with_stated_priority": 24, "without_priority": 12,
                     "note": "36 通りは独立した 36 対話・36 標本ではない（4条件の候補集合を 3発話条件×3方式で再利用）。U0 の 12 通りは重点項目を前提にした同時達成の分母に入れない"},
    "split": "各指標を、P001 から次案への変化 と、同じ発話条件での A に対する B・E の追加の差 に分けて記録する",
    "explanations": ["重点項目を改善できる候補が存在しない", "候補はあるが、他の希望も維持できる候補がない", "同時達成候補はあるが選択されない", "本人単独の選択が変わる",
                     "他者との効用集約によって共有選択が変わらない", "本人単独の順位が同じでも、効用差の大きさによって共有選択が変わる"],
    "not_claimed": "候補集合内で見つからないことを、物理的な両立不能とは扱わない。受容・満足は未評価",
}


def cond_inputs(ckey, ukey, envs=None, norms=None):
    """1条件の公開入力（v3 の比較2と同じ環境・設定・基準案 P001。2巡目の対象者の優先発話だけを変える）。"""
    c = CONDS[ckey]
    envs = envs or V3.env_table()
    spec = envs[c["env"]][0]
    if norms is None:
        norms = {"sakai": EnvScene(envs["sakai_base"][0]).normalization(), "lsite": EnvScene(ENVS.lsite()).normalization()}
    v3 = load(V3RUN / "support" / "candgen" / f"run_{c['v3_run']}.json")
    if c["family"] == "sakai":
        persons, script = ["G3", "G4"], V3.SAKAI_SCRIPT
        ops1 = load(V3RUN / "support" / "candgen" / "run_SK_v2slots.json")["rounds"][0]["chosen"]["ops"]
    else:
        persons, script = ["PA", "PB"], V3.LSITE_SCRIPT
        ops1 = v3["rounds"][0]["chosen"]["ops"]
    p1 = [{"proposal_id": "P001", "state": v3["rounds"][0]["state_after"], "ops": ops1, "base_proposal_id": "P000"}]
    utts = V3.utt([tuple(x) for x in script["round0"]], "round0")
    for p, uid, text in script["round1"]:
        if uid == c["uid"]:
            if PRIORITY_TEXTS[ukey] is not None:
                utts.append({"person": p, "utterance_id": uid, "text": PRIORITY_TEXTS[ukey], "round": "round1"})
        else:
            utts.append({"person": p, "utterance_id": uid, "text": text, "round": "round1"})
    settings = V3.base_settings(persons, norms[c["family"]], **({"lawn_partial": dict(PART)} if c["partial"] else {}))
    return spec, utts, p1, settings, v3


def vocab_check():
    """事前保存の前に確かめるのは抽出の種類・項目・比較の向きだけ（選択は走らせない）。"""
    envs = V3.env_table()
    out = {}
    for fam, env in (("sakai", "sakai_v3"), ("lsite", "lsite_TBG")):
        sc = EnvScene(envs[env][0])
        ev = S3.Evaluator3(sc, sc.normalization())
        X = Extractor3(sc, ev.rv.scopes)
        out[fam] = {k: [{"kind": e["kind"], "comparison": e.get("comparison"), "rule": e.get("rule")} for e in X.extract(t, "X", "u", "P001")] if t else []
                    for k, t in PRIORITY_TEXTS.items()}
    return out


def prereg():
    pkg3, pkg4 = HERE.parent / "plaza_backend" / "consensus_w3", HERE.parent / "plaza_backend" / "consensus_w4"
    code = {f"plaza_backend/consensus_w3/{f.name}": file_sha(f) for f in sorted(pkg3.glob("*.py"))}
    code.update({f"plaza_backend/consensus_w4/{f.name}": file_sha(f) for f in sorted(pkg4.glob("*.py"))})
    vc = vocab_check()
    ok = all([e["kind"] for e in vc[f][k]] == PRIORITY_EXPECT[k]["events"] and all(e["comparison"] == PRIORITY_EXPECT[k]["comparison"] for e in vc[f][k]) for f in vc for k in PRIORITY_TEXTS)
    v3pr = PW.OUT / "v3" / "protocol" / "prereg_pw_v3_compare.json"
    pub = {
        "version": "pw-v4-prereg-priority36-v1", "fixed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "status": "既に結果を確認した場面・候補を使う探索的な機構分析の条件。独立した確認実験ではない。段階B・v3 の条件と結果は変えない。正式な主比較・評価指標の採用ではない",
        "question": "同じ基準案・候補集合・集約・編集費用・同点規則のもとで、対象者の優先発話（なし・芝生優先・座席優先）だけを変えた時、A・B・E の次案選択がどう変わるか、変わらない時の理由は何か",
        "seen_before_fixing": ["v3 の比較2（4条件・芝生優先）の選択・候補数・候補集合のハッシュ・希望ごとの集計", "v3 の人工的な重みの掃引（境南は19点で同じ案、L字型は芝生の比 0.45 と 0.5 の間で共有案が切り替わる）",
                               "v3 結果書§5 の P002_00108・P002_00128 の事後照合", "今回の §1（比較3の同点規則の感度確認）", "優先発話3種の抽出の種類・項目・比較の向きだけ（語彙の確認。下の vocabulary_check）"],
        "predictable_from_seen": "v3 の掃引から、L字型の座席優先では B・E の共有案が A と分かれうること、境南では分かれないことは予想できる。したがって確認実験ではなく探索的な機構分析として扱う",
        "not_seen_before_fixing": ["優先表明なし・座席優先の公開発話を通常の抽出経路で処理した時の記録・重み・選択", "各方式の選択案の独立適用の照合", "36 通りの物理量・他者の希望の変化", "新しい選択案の評価側の模擬効用"],
        "conditions": {k: {kk: v[kk] for kk in ("label", "env", "partial", "target", "other", "uid", "v3_run")} for k, v in CONDS.items()},
        "utterance_conditions": {k: {"text": t, "expected": PRIORITY_EXPECT[k]} for k, t in PRIORITY_TEXTS.items()},
        "utterance_rule": "対象者の2巡目の発話（境南 G4-c1、L字型 PA-c1）だけを差し替える。U0 はその発話を置かない（発話IDごと無い）。1巡目の発話（芝生・座席の基本希望）、他者の発話（G3-c1・PB-c1）、発話の順序は v3 のまま",
        "why_u0_is_omission": "v0 の『芝生も座れる場所も欲しい』を使うと、L字型の PA に敷地全体の芝生の希望が新しく加わり、希望の集合が変わる（優先発話以外の差の混入）。そのため優先表明なしは発話を置かない形にした。新しい十分性・操作目標は加えない",
        "extraction": {"path": "公開発話 → consensus_w3.extract3（限定日本語の規則）→ records3（通常の抽出経路。制御用の構造化イベントは使わない）", "vocabulary_check": vc, "vocabulary_check_matches_expected": ok},
        "methods": {"A": "等重み", "B": "明示的な優先発話によるベイズ更新（v0 の尤度・格子 0.1、反復は1回）", "E": "固定順位重み（records3.rank_weights）"},
        "held_fixed": ["基準案 P001（v3 の保存済みの配置）", "人物別の希望項目と範囲", "十分性・操作目標（どの条件にも無い）", "編集権限（1案最大2編集）", "候補生成規則（candgen3.generate・予算は既定）",
                       "評価尺度（v3 と同じ固定の正規化）", "人物間集約 compromise-v1・編集費用 λ=1e-4", "同点規則 tie-public-change-v1（v3 の比較2と同じ。従来の候補順の選択も記録）",
                       "未確定の扱い hold_renorm・矛盾の扱い keep_both_and_flag"],
        "reproduction_checks": ["基準配置 P001 の指紋が v3 の保存値と一致", "候補数と候補集合のハッシュが v3 の保存値と一致（候補本体は保存されていないので、同じ入力・生成規則から作り直して照合）",
                                "U1（既存の芝生優先）の A・B・E の選択が v3 の保存値と一致", "同じ条件内の3発話条件・3方式で候補集合のハッシュが同じ", "優先発話以外の入力が同じ（発話・設定・案・環境の指紋）"],
        "on_mismatch": "一致しない時は原因と影響を記録し、既存条件の再現と新しい条件を混同しない",
        "path_to_trace": ["公開発話", "抽出された希望・優先関係", "人物別記録の変更前後", "重み仮説・事後分布・選択時の実効重み", "各候補の項目別満足度と人物別推定効用", "本人単独の順位",
                          "人物間集約後の順位・編集費用", "共有案の選択", "方式ごとの独立適用と物理量の再計算"],
        "metrics": METRICS36,
        "evaluator_side": "既存の模擬設定を発話条件・方式で変えない。設定は評価側だけの保存先に置く（prereg_pw_v4_evaluator_only.json）。L字型は固定された仮定の下での参考値、境南の PS_a・PS_b は評価設定への依存を調べる参考値",
        "weights_sweep_distinction": "実際の公開発話から得た重み（今回の 36 通り）と、人工的な重みの掃引（v3 の保存値と、今回の2案の切替点の計算）は別に記録する",
        "example_pair": "L字型・通常形の P002_00108 と P002_00128 を、数値的な効用差を扱う意味の説明例として使う（v3 の保存値と照合する）",
        "v3_prereg_sha256": file_sha(v3pr), "code_sha256_at_fixing": code,
        "analysis_script_note": "解析スクリプト spatial_step2_pw_v4.py は、この保存の後にも §4・§5・図のために編集する。条件（発話・条件・方式・指標）が保存時と同じことは check_prereg36 で照合する",
    }
    jdump(PROTO / "prereg_pw_v4_priority36.json", pub)
    jdump(PROTO / "prereg_pw_v4_evaluator_only.json", {
        "_label": "評価側だけ（支援側の関数は読まない）", "fixed_at": pub["fixed_at"],
        "rule": "既存の模擬設定をそのまま使う。発話条件・方式に応じて変えない。新しい模擬選好・評価関数は足さない",
        "lsite": {"source": "spatial_step2_pw_v3.LSITE_TRUTHS / lsite_truths()（v3 の prereg_pw_v3_evaluator_only.json と同じ）", "value": V3.LSITE_TRUTHS},
        "sakai": "consensus_w2.sakaiminami_private.PRIVATE_SETTINGS の PS_a・PS_b（原資料の重みではない。重みと飽和点の両方が違うので、差を重み単独の効果と読まない）",
        "known_inconsistencies_to_report": [
            "L字型の PA の模擬重みは芝生 0.7・座席 0.3 で固定。芝生優先の発話とは向きが合い、座席優先とは逆、優先表明なしでは発話にない優先を仮定している",
            "L字型の PA の公開希望は南側の芝生（用途領域）だが、模擬効用は敷地全体の芝生の特徴量を使う（この環境では芝生領域が一つなので値は同じ）",
            "L字型の PB の公開希望は東側の木の近くの席だが、模擬効用は敷地全体の rest_seats・seats を使う。中央の座席の希望は未確定で、模擬設定にも対応する項目がない",
            "境南の G3 の公開希望は中央のイベント空間・西側の木の近くの席だが、模擬効用は敷地全体の event_area・rest_seats を使う",
            "座席の飽和点（境南 G4: PS_a 9 席・PS_b 21 席、L字型 PA: 12 席）は発話から決まらない研究者の仮定"]})
    print("prereg saved", file_sha(PROTO / "prereg_pw_v4_priority36.json")[:16], file_sha(PROTO / "prereg_pw_v4_evaluator_only.json")[:16], "vocab ok", ok)
    print(json.dumps(vc, ensure_ascii=False))
    return pub


def check_prereg36():
    f = PROTO / "prereg_pw_v4_priority36.json"
    if not f.exists():
        raise SystemExit("prereg が無い。先に `prereg` を実行する")
    pr = load(f)
    norm_ = lambda o: json.loads(json.dumps(o, ensure_ascii=False))  # noqa: E731
    now = {k: file_sha(HERE.parent / k) for k in pr["code_sha256_at_fixing"] if (HERE.parent / k).exists()}
    same = {"utterance_texts": {k: v["text"] for k, v in pr["utterance_conditions"].items()} == norm_(PRIORITY_TEXTS),
            "utterance_expectations": {k: v["expected"] for k, v in pr["utterance_conditions"].items()} == norm_(PRIORITY_EXPECT),
            "conditions": pr["conditions"] == norm_({k: {kk: v[kk] for kk in ("label", "env", "partial", "target", "other", "uid", "v3_run")} for k, v in CONDS.items()}),
            "metrics": pr["metrics"] == norm_(METRICS36), "methods": sorted(pr["methods"]) == sorted(MODES),
            "tie_rule_declared": any(TIE_PREREG in x for x in pr["held_fixed"]), "lawn_partial": norm_(PART) == {"source_variant": "large", "name": "large_slotsafe"}}
    return {"prereg_sha256": file_sha(f), "fixed_at": pr["fixed_at"], "conditions_unchanged": same, "all_conditions_unchanged": all(same.values()),
            "code_changed_after_fixing": sorted(k for k, v in pr["code_sha256_at_fixing"].items() if now.get(k) != v)}


# ==================================================================================== §2・§3 36 通りの次案選択
FOCUS_OF = {"U0_none": None, "U1_lawn_first": "lawn_area", "U2_seats_first": "seats"}


def _prop(scene, state_json, pid):
    st = SW.State.from_json(state_json)
    f = scene.features(st)
    f.pop("_masks", None)
    return {"cand_id": pid, "state": st.to_json(), "features": f, "physical_key": CA.physical_key(st)}


def posterior_detail(store, person, pm):
    """対象者の重み仮説と事後分布の要約（B）。"""
    ps = store.p[person]
    comps = [{"ev_id": c["ev_id"], "preferred": c["preferred"], "over": c["over"]} for c in ps.active_comparisons()]
    post = WT.posterior(pm["items_evaluable"], comps, store.settings)
    H, q = post["H"], post["post"]
    out = {"items": post["items"], "n_hypotheses": len(H), "hypothesis_space": store.settings["hypothesis_space"], "grid_step": store.settings["grid_step"],
           "luce_beta": store.settings["luce_beta"], "comparisons_applied": comps, "expected_weights": post["expected"],
           "prior_expected": {it: round(sum(h[it] for h in H) / len(H), 10) for it in post["items"]} if H else {},
           "hypotheses": [{"w": h, "prior": round(1.0 / len(H), 6), "posterior": round(x, 6)} for h, x in zip(H, q)] if len(H) <= 12 else None}
    for c in comps:
        out.setdefault("posterior_mass_preferred_gt_over", {})[f"{c['preferred']}>{c['over']}"] = round(sum(x for h, x in zip(H, q) if h[c["preferred"]] > h[c["over"]]), 6)
    return out


def trace_case(ckey, ukey, envs, norms, cache):
    c = CONDS[ckey]
    spec, utts, p1, settings, v3 = cond_inputs(ckey, ukey, envs, norms)
    inp = B.build_support_input(spec, utts, proposals=p1, settings_public=settings)
    rec = P3.run_support(inp)                       # v3 の通常の経路（選択の正本。ここは v3 のコードをそのまま通す）
    r0, r1 = rec["rounds"][0], rec["rounds"][1]
    target, other, persons = c["target"], c["other"], settings["persons"]
    # ---- 同じ部品（extract3・records3・candgen3・select3）で、途中の値を追跡する
    scene = EnvScene(spec)
    if c["partial"]:
        spec2, _ = CG.partial_lawn_variants(spec, **PART)
        scene = EnvScene(spec2)
    ev = S3.Evaluator3(scene, settings["norm"])
    store = RecordStore3(persons, settings["store"])
    props = {"P000": _prop(scene, scene.initial_state().to_json(), "P000"), "P001": _prop(scene, p1[0]["state"], "P001")}
    prev = {"P000": None, "P001": "P000"}
    X = Extractor3(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None, prev_of=lambda pid: prev.get(pid))
    steps = []
    for u in utts:
        b = "P000" if u["round"] == "round0" else "P001"
        before = {q: store._sig(q) for q in persons}
        evs = X.extract(u["text"], u["person"], u["utterance_id"], b)
        cls = [store.apply(dict(e, person=u["person"]))["class"] for e in evs]
        after = {q: store._sig(q) for q in persons}
        steps.append({"round": u["round"], "person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base_proposal_id": b, "classes": cls,
                      "events": [P3._ev_brief(e) for e in evs],
                      "record_changed": {q: {k: {"before": before[q][k], "after": after[q][k]} for k in before[q] if before[q][k] != after[q][k]} for q in persons if before[q] != after[q]}})
    base_state = SW.State.from_json(props["P001"]["state"])
    if c["partial"]:
        base_state = CG.add_variant_to_state(base_state, scene.spec, PART["name"])
    if ckey not in cache:
        cands, meta = CG.generate(scene, base_state, "P002_", settings["gen"]["max_edits"], settings["gen"]["budget"], "P001")
        cache[ckey] = (cands, meta)
    cands, meta = cache[ckey]
    by = {x["cand_id"]: x for x in cands}
    base_cand = next(x for x in cands if x["n_edits"] == 0)
    og = store.op_goals_active("P001")
    wishes = P3.wish_table(store, persons, "P001")
    held = {q: store.person_model(q, "B", "P001")["held"] for q in persons}
    sel_settings = {"tie_rule": settings["tie_rule"]}
    vals = {x["cand_id"]: [ev.value(x, w["item"], w["scope"]) for w in wishes] for x in cands}
    bvals = [ev.value(base_cand, w["item"], w["scope"]) for w in wishes]
    modes, scores, results = {}, {}, {}
    for mode in MODES:
        pms = {q: store.person_model(q, mode, "P001") for q in persons}
        r = S3.score3(ev, cands, pms, og, base_cand, sel_settings)
        ra = {q: S3.score3(ev, cands, {q: pms[q]}, [], base_cand, sel_settings) for q in persons}
        results[mode] = (pms, r, ra)
        ch = by[r["chosen"]]
        st_m, alog = SW.apply_edits(scene, base_state, ch["ops"])            # 方式ごとに、同じ基準配置から独立に適用する
        f_m = scene.features(st_m)
        f_m.pop("_masks", None)
        row = r["by_id"][r["chosen"]]
        modes[mode] = {
            "weights": {q: pms[q]["weights"] for q in persons}, "held": {q: pms[q]["held"] for q in persons},
            "comparisons_applied": {q: pms[q]["comparisons_applied"] for q in persons}, "comparisons_set_aside": {q: pms[q]["comparisons_set_aside"] for q in persons},
            "posterior": posterior_detail(store, target, pms[target]) if mode == "B" else None,
            "effective_settings": S4.effective_from_score3(r, pms, len(cands), 0.0, og),
            "shared": {"chosen": r["chosen"], "chosen_legacy_order": r["chosen_legacy"], "tie_rule_changed_choice": r["tie_rule_changed_choice"], "n_ties": r["n_ties"], "ties": r["ties"][:12],
                       "decided_by": S3.decided_by(r), "top5": [S3.brief(x) for x in r["rows"][:5]], "ops_text": P3.ops_text(ch["ops"]), "n_edits": ch["n_edits"],
                       "F": row["F"], "M": row["M"], "total": row["total"], "U": {q: row["per_person"][q]["U"] for q in persons},
                       "s": {q: row["per_person"][q]["s"] for q in persons}, "features": feats(ch), "regional": P3.regional(ev, ch)},
            "alone": {q: {"chosen": ra[q]["chosen"], "n_ties": ra[q]["n_ties"], "ops_text": P3.ops_text(by[ra[q]["chosen"]]["ops"]), "features": feats(by[ra[q]["chosen"]]),
                          "alone_rank_of_shared_choice": ra[q]["rank"][r["chosen"]], "shared_rank_of_alone_choice": r["rank"][ra[q]["chosen"]]} for q in persons},
            "applied_independently": {"applied_all": all(l["result"] == "applied" for l in alog), "features_after": {k: f_m[k] for k in ITEMS4 + ("bench_count",)},
                                      "recomputed_matches_candidate": all(f_m[k] == ch["features"][k] for k in ITEMS4), "physical_key_after": CA.physical_key(st_m),
                                      "physical_key_matches_candidate": CA.physical_key(st_m) == ch["physical_key"], "geometry_violations_after": len(f_m.get("geometry_violations") or []),
                                      "geometry_violations_candidate": len(ch["features"].get("geometry_violations") or []), "state_after": st_m.to_json()},
            "wish_changes": wish_changes(ev, wishes, ch, base_cand),
            "matches_v3_pipeline_choice": r["chosen"] == r1["selection"][mode]["chosen"]}
        if "s_by_person_item" not in scores:        # 項目別の満たされ方 s は重みによらない（方式・発話条件で同じ）。候補ごとに一度だけ保存する
            scores["s_by_person_item"] = {q: {k: [r["by_id"][x["cand_id"]]["per_person"][q]["s"][k] for x in cands] for k in sorted(pms[q]["weights"])} for q in persons}
        scores[mode] = {"U": {q: [r["by_id"][x["cand_id"]]["per_person"][q]["U"] for x in cands] for q in persons}, "total": [r["by_id"][x["cand_id"]]["total"] for x in cands],
                        "F": [r["by_id"][x["cand_id"]]["F"] for x in cands], "M": [r["by_id"][x["cand_id"]]["M"] for x in cands],
                        "shared_rank": [r["rank"][x["cand_id"]] for x in cands], "alone_rank": {q: [ra[q]["rank"][x["cand_id"]] for x in cands] for q in persons}}
    # ---- 重点項目・他者の希望・本人の非重点項目の候補内での成立（選択の後に照合する。必須制約ではない）
    focus = FOCUS_OF[ukey]
    tally = None
    if focus:
        fi = [i for i, w in enumerate(wishes) if w["person"] == target and w["item"] == focus]
        oth = [i for i, w in enumerate(wishes) if w["person"] != target]
        own = [i for i, w in enumerate(wishes) if w["person"] == target and w["item"] != focus]
        imp = [cid for cid, v in vals.items() if fi and all(v[i] > bvals[i] + 1e-9 for i in fi)]
        l2 = [cid for cid in imp if all(vals[cid][i] >= bvals[i] - 1e-9 for i in oth)]
        l3 = [cid for cid in l2 if all(vals[cid][i] >= bvals[i] - 1e-9 for i in own)]
        tally = {"focus_item": focus, "focus_wishes": [wishes[i]["scope_key"] for i in fi], "n_candidates": len(cands), "n_L1_focus_improves": len(imp), "n_L2_and_others_maintained": len(l2),
                 "n_L3_and_own_nonfocus_maintained": len(l3), "others_evaluable_wishes": [f"{wishes[i]['person']}:{wishes[i]['item']}|{wishes[i]['scope_key']}" for i in oth],
                 "no_items_to_judge_for_others": not oth, "by_mode": {}}
        for mode in MODES:
            _, r, _ = results[mode]
            chs = r["chosen"]
            st = ("no_candidate_improves_focus" if not imp else "no_candidate_keeps_others" if not l2 else "L3_chosen" if chs in l3 else "L2_chosen_own_nonfocus_worsens" if chs in l2 else
                  "L1_chosen_others_worsen" if chs in imp else "L3_exists_not_chosen" if l3 else "L2_exists_not_chosen")
            tally["by_mode"][mode] = {"chosen": chs, "L1": chs in imp, "L2": chs in l2, "L3": chs in l3, "status": st,
                                      "best_rank_L1": min((r["rank"][x] for x in imp), default=None), "best_rank_L2": min((r["rank"][x] for x in l2), default=None),
                                      "best_rank_L3": min((r["rank"][x] for x in l3), default=None)}
    case = {"condition": ckey, "utterance_condition": ukey, "label": c["label"], "target": target, "other": other, "input_fingerprint": B.fingerprint(inp),
            "input_fingerprint_without_target_priority_utterance": B.fingerprint(dict(inp, utterances=[u for u in inp["utterances"] if u["utterance_id"] != c["uid"]])),
            "base": {"proposal_id": "P001", "physical_key": r0["physical_key_after"], "features": r0["features_after"], "matches_v3_saved": r0["physical_key_after"] == v3["rounds"][0]["physical_key_after"]},
            "utterance_trace": steps, "wishes_evaluable": [{k: w[k] for k in ("person", "item", "scope_key", "wish_id")} for w in wishes], "held_wishes_excluded": held,
            "op_goals": len(og), "candidates": {"n": len(cands), "set_hash_trace": CA.candidate_set_hash(cands), "set_hash_v3_pipeline": r1["candidates"]["set_hash"],
                                                "set_hash_v3_saved": v3["rounds"][1]["candidates"]["set_hash"], "n_v3_saved": v3["rounds"][1]["candidates"]["n"], "truncated": meta["truncated"]},
            "modes": modes, "focus_tally": tally, "acceptance": "未評価（今回の機構比較には本人役の反応がない）",
            "v3_pipeline": {"chosen": {m: r1["selection"][m]["chosen"] for m in MODES}, "apply_mode": r1["apply_mode"], "elapsed_sec": rec["elapsed_sec"]}}
    return case, scores, (store, ev, cands, og, base_cand, persons, sel_settings)


def sim_detail(features, t):
    """評価側の模擬効用の内訳（項目ごとの 重み × 満足曲線の値）。"""
    parts = {k: {"weight": w, "curve_value": round(EW.true_curve(features[k], t["curves"][k]), 6), "target": t["curves"][k].get("target"), "feature": features[k],
                 "contribution": round(w * EW.true_curve(features[k], t["curves"][k]), 6)} for k, w in t["weights"].items()}
    return {"U": round(sum(p["contribution"] for p in parts.values()), 6), "items": parts}


def pair_analysis(ckey, cases, ctx):
    """同じ条件内で共有案が分かれた時の、2案の比較（各方式の重みでの 対象者・他者の効用差、F+M の差、本人単独の順位）と、人工的な重みの切替点。"""
    c = CONDS[ckey]
    target, other = c["target"], c["other"]
    store, ev, cands, og, base_cand, persons, sel_settings = ctx
    by = {x["cand_id"]: x for x in cands}
    wl = P3.wish_table(store, persons, "P001")          # 範囲の実体つきの希望の一覧（3発話条件で同じ）
    distinct = sorted({cases[u]["modes"][m]["shared"]["chosen"] for u in cases for m in MODES})
    if len(distinct) < 2:
        return {"distinct_shared_choices": distinct, "pairs": []}
    pairs = []
    for i in range(len(distinct)):
        for j in range(i + 1, len(distinct)):
            x, y = distinct[i], distinct[j]
            rows = []
            for u in cases:
                for m in MODES:
                    md = cases[u]["modes"][m]
                    w_t = md["weights"][target]
                    ux, uy = _u_of(ev, by[x], w_t, wl, target), _u_of(ev, by[y], w_t, wl, target)
                    ox, oy = _u_of(ev, by[x], md["weights"][other], wl, other), _u_of(ev, by[y], md["weights"][other], wl, other)
                    tx, ty = _total(ux, ox, by[x]["n_edits"]), _total(uy, oy, by[y]["n_edits"])
                    rows.append({"utterance_condition": u, "mode": m, "target_weights": w_t, "U_target": {"x": round(ux, 9), "y": round(uy, 9), "x_minus_y": round(ux - uy, 9)},
                                 "U_other": {"x": round(ox, 9), "y": round(oy, 9), "x_minus_y": round(ox - oy, 9)},
                                 "F_plus_M": {"x": tx, "y": ty, "x_minus_y": round(tx - ty, 9)}, "lower_cost": "x" if tx < ty else "y" if ty < tx else "tie",
                                 "shared_choice_of_this_selection": md["shared"]["chosen"]})
            s_x = {k: round(ev.s_of(v, k), 6) for k, v in feats(by[x]).items()}
            pairs.append({"x": x, "y": y, "x_ops": P3.ops_text(by[x]["ops"]), "y_ops": P3.ops_text(by[y]["ops"]), "x_features": feats(by[x]), "y_features": feats(by[y]),
                          "x_n_edits": by[x]["n_edits"], "y_n_edits": by[y]["n_edits"], "s_site_scale_x": s_x, "s_site_scale_y": {k: round(ev.s_of(v, k), 6) for k, v in feats(by[y]).items()},
                          "rows": rows, "target_order_same_in_all_rows": len({r["U_target"]["x_minus_y"] > 0 for r in rows}) == 1,
                          "lower_cost_changes_across_rows": len({r["lower_cost"] for r in rows}) > 1})
    return {"distinct_shared_choices": distinct, "pairs": pairs}


def _u_of(ev, cand, weights, wishes, person):
    """1案の人物別の推定効用（範囲つきの希望を parent-mean で数える。十分性・未確定の置き換えは今回の条件に無い）。"""
    subs = {}
    for w in wishes:
        if w["person"] == person:
            subs.setdefault(w["item"], []).append(w)
    U = 0.0
    for k, wk in weights.items():
        vs = [ev.s_of(ev.value(cand, k, sb["scope"]), k) for sb in subs.get(k, [])]
        U += wk * (sum(vs) / len(vs) if vs else 0.0)
    return U


def _total(u_a, u_b, n_edits):
    from plaza_backend.consensus_w import select as SL0
    agg = SL0.SETTINGS["aggregation"]
    Ds = [round(1.0 - round(u_a, 9), 9), round(1.0 - round(u_b, 9), 9)]
    F = agg["mean_weight"] * (sum(Ds) / 2) + agg["max_weight"] * SL0.smoothmax(Ds, agg["softmax_tau"])
    return round(round(F, 9) + round(SL0.SETTINGS["lambda_edit"] * n_edits, 9), 9)


def priority():
    t0 = time.time()
    pr = check_prereg36()
    envs = V3.env_table()
    norms = {"sakai": EnvScene(envs["sakai_base"][0]).normalization(), "lsite": EnvScene(ENVS.lsite()).normalization()}
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    cache, table, summary = {}, [], {"prereg": pr, "conditions": {}}
    ev_all = {"_label": "評価側だけ（支援側へ戻さない）。既存の模擬設定を発話条件・方式で変えていない", "conditions": {}}
    ledger = []
    for ckey, c in CONDS.items():
        cases, ctx_u = {}, {}
        target, other = c["target"], c["other"]
        for ukey in PRIORITY_TEXTS:
            case, scores, ctx = trace_case(ckey, ukey, envs, norms, cache)
            cases[ukey], ctx_u[ukey] = case, ctx
            B.save_support(SUP / "priority" / f"case_{ckey}__{ukey}.json", case)
            B.save_support(SUP / "priority" / f"scores_{ckey}__{ukey}.json", {"candidate_order": [x["cand_id"] for x in cache[ckey][0]], "by_mode": scores})
            for m in MODES:
                e = case["modes"][m]["effective_settings"]
                ledger.append({"condition": ckey, "utterance_condition": ukey, "mode": m, "declared_tie_rule": TIE_PREREG, "effective_tie_rule": e["tie_rule"],
                               "match": e["tie_rule"] == TIE_PREREG, "effective": e})
        cands, meta = cache[ckey]
        B.save_support(SUP / "priority" / f"candidates_{ckey}.json", {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta,
                                                                    "candidates": [{"cand_id": x["cand_id"], "order": x["order"], "n_edits": x["n_edits"], "ops_text": P3.ops_text(x["ops"]), "ops": x["ops"],
                                                                                    "features": feats(x), "physical_key": x["physical_key"], "class": x["class"], "change": x["change"]} for x in cands]})
        # ---- 照合
        u1 = cases["U1_lawn_first"]
        v3 = load(V3RUN / "support" / "candgen" / f"run_{c['v3_run']}.json")["rounds"][1]
        checks = {"base_layout_matches_v3": all(cases[u]["base"]["matches_v3_saved"] for u in cases),
                  "n_candidates_matches_v3": all(cases[u]["candidates"]["n"] == v3["candidates"]["n"] for u in cases),
                  "candidate_hash_matches_v3_saved": all(cases[u]["candidates"]["set_hash_trace"] == v3["candidates"]["set_hash"] and cases[u]["candidates"]["set_hash_v3_pipeline"] == v3["candidates"]["set_hash"] for u in cases),
                  "U1_choice_matches_v3_saved": {m: u1["modes"][m]["shared"]["chosen"] == v3["selection"][m]["chosen"] for m in MODES},
                  "U1_weights_match_v3_saved": {m: u1["modes"][m]["weights"] == v3["selection"][m]["weights"] for m in MODES},
                  "same_candidate_set_within_condition": len({cases[u]["candidates"]["set_hash_trace"] for u in cases}) == 1,
                  "inputs_differ_only_by_priority_utterance": len({cases[u]["input_fingerprint_without_target_priority_utterance"] for u in cases}) == 1,
                  "other_person_records_identical": len({B.fingerprint([s for s in cases[u]["utterance_trace"] if s["person"] == other]) for u in cases}) == 1,
                  "trace_equals_v3_pipeline_choice": all(cases[u]["modes"][m]["matches_v3_pipeline_choice"] for u in cases for m in MODES),
                  "independent_apply_ok_all_modes": all(a["applied_all"] and a["recomputed_matches_candidate"] and a["physical_key_matches_candidate"] and a["geometry_violations_after"] == 0
                                                        for u in cases for a in [cases[u]["modes"][m]["applied_independently"] for m in MODES]),
                  "no_op_goals_in_any_case": all(cases[u]["op_goals"] == 0 for u in cases)}
        checks["all_ok"] = all(all(v.values()) if isinstance(v, dict) else v for v in checks.values())
        pa = pair_analysis(ckey, cases, ctx_u["U1_lawn_first"])
        # ---- 人工的な重みの掃引（実際の公開発話から得た重みとは別。U1 の記録を使い、比だけを置き換える）
        store, ev, cnds, og, base_cand, persons, sel_settings = ctx_u["U1_lawn_first"]
        sweep = P3.weight_sweep(store, ev, cnds, og, base_cand, persons, "P001", {"person": target, "items": ["lawn_area", "seats"], "grid": [round(0.01 * i, 2) for i in range(5, 96)]}, sel_settings)
        sw = {"_status": "人工的な重みの掃引（本人の推定値ではない）。0.05〜0.95 を 0.01 刻み", "person": target, "items": ["lawn_area", "seats"], "category": sweep.get("category"),
              "shared_choices": sweep.get("shared_choices"), "alone_choices": sweep.get("alone_choices"),
              "switches_shared": [{"between": [sweep["rows"][i - 1]["share_of_lawn_area"], sweep["rows"][i]["share_of_lawn_area"]], "from": sweep["rows"][i - 1]["shared"], "to": sweep["rows"][i]["shared"]}
                                  for i in range(1, len(sweep["rows"])) if sweep["rows"][i]["shared"] != sweep["rows"][i - 1]["shared"]],
              "switches_alone": [{"between": [sweep["rows"][i - 1]["share_of_lawn_area"], sweep["rows"][i]["share_of_lawn_area"]], "from": sweep["rows"][i - 1]["alone"], "to": sweep["rows"][i]["alone"]}
                                 for i in range(1, len(sweep["rows"])) if sweep["rows"][i]["alone"] != sweep["rows"][i - 1]["alone"]], "rows": sweep["rows"]}
        B.save_support(SUP / "priority" / f"pairs_and_sweep_{ckey}.json", {"pair_analysis": pa, "artificial_weight_sweep": sw})
        # ---- 評価側の模擬効用
        if c["family"] == "sakai":
            truths = {ps: {q: SKP.PRIVATE_SETTINGS[ps][q] for q in ("G3", "G4")} for ps in ("PS_a", "PS_b")}
        else:
            truths = {"lsite_sim": V3.lsite_truths(norms["lsite"])}
        evc = {"settings_used": truths, "selections": {}}
        for ukey, case in cases.items():
            for m in MODES:
                f_base, f_ch = case["base"]["features"], case["modes"][m]["applied_independently"]["features_after"]
                evc["selections"][f"{ukey}:{m}"] = {ps: {q: {"base": sim_detail(f_base, t[q]), "chosen": sim_detail(f_ch, t[q]),
                                                           "dU_vs_base": round(sim_detail(f_ch, t[q])["U"] - sim_detail(f_base, t[q])["U"], 6)} for q in t} for ps, t in truths.items()}
        for ukey in cases:
            for m in ("B", "E"):
                for ps in truths:
                    for q in truths[ps]:
                        a = evc["selections"][f"{ukey}:A"][ps][q]["chosen"]["U"]
                        evc["selections"][f"{ukey}:{m}"][ps][q]["dU_vs_A_same_utterance"] = round(evc["selections"][f"{ukey}:{m}"][ps][q]["chosen"]["U"] - a, 6)
        ev_all["conditions"][ckey] = evc
        # ---- 36 通りの表（支援側の公開の量と推定効用）
        for ukey, case in cases.items():
            a_md = case["modes"]["A"]
            for m in MODES:
                md = case["modes"][m]
                wc = md["wish_changes"]
                focus = FOCUS_OF[ukey]
                tl = (case["focus_tally"] or {}).get("by_mode", {}).get(m)
                table.append({
                    "condition": ckey, "label": c["label"], "utterance_condition": ukey, "mode": m, "target": target, "other": other,
                    "target_weights": md["weights"][target], "other_weights": md["weights"][other],
                    "shared_choice": md["shared"]["chosen"], "ops_text": md["shared"]["ops_text"], "n_ties": md["shared"]["n_ties"], "tie_rule_changed_choice": md["shared"]["tie_rule_changed_choice"],
                    "same_as_A": md["shared"]["chosen"] == a_md["shared"]["chosen"], "alone_choice_target": md["alone"][target]["chosen"],
                    "alone_same_as_A": md["alone"][target]["chosen"] == a_md["alone"][target]["chosen"],
                    "alone_rank_of_shared_choice_target": md["alone"][target]["alone_rank_of_shared_choice"], "shared_rank_of_alone_choice_target": md["alone"][target]["shared_rank_of_alone_choice"],
                    "features_base": {k: case["base"]["features"][k] for k in ITEMS4}, "features_after": {k: md["applied_independently"]["features_after"][k] for k in ITEMS4},
                    "m1_focus": None if not focus else [w for w in wc if w["person"] == target and w["item"] == focus],
                    "m1_no_focus_both_items": [w for w in wc if w["person"] == target] if not focus else None,
                    "m2_own_other_wishes": [w for w in wc if w["person"] == target and (focus is None or w["item"] != focus)] if focus else None,
                    "m3_others_wishes": [w for w in wc if w["person"] != target], "m3_excluded_held": case["held_wishes_excluded"],
                    "m4_estimated_U_own_weights": md["shared"]["U"], "m6_acceptance": "未評価",
                    "levels": None if not tl else {"L1": tl["L1"], "L2": tl["L2"], "L3": tl["L3"], "status": tl["status"], "best_rank_L3": tl["best_rank_L3"], "best_rank_L2": tl["best_rank_L2"]},
                    "n_L1": None if not focus else case["focus_tally"]["n_L1_focus_improves"], "n_L2": None if not focus else case["focus_tally"]["n_L2_and_others_maintained"],
                    "n_L3": None if not focus else case["focus_tally"]["n_L3_and_own_nonfocus_maintained"],
                    "applied_ok": md["applied_independently"]["applied_all"] and md["applied_independently"]["recomputed_matches_candidate"] and md["applied_independently"]["physical_key_matches_candidate"]})
        # 同じ重み・尺度での再評価（各方式の選択案を、A・B・E それぞれの重みで採点する）
        for ukey, case in cases.items():
            store_u, ev_u, cnds_u, og_u, base_u, persons_u, ss_u = ctx_u[ukey]
            by_u = {x["cand_id"]: x for x in cnds_u}
            re = {}
            for mm in MODES:
                pms = {q: store_u.person_model(q, mm, "P001") for q in persons_u}
                ids = sorted({case["modes"][m]["shared"]["chosen"] for m in MODES} | {base_u["cand_id"]})
                r = S3.score3(ev_u, [by_u[i] for i in ids], pms, og_u, base_u, ss_u)
                re[mm] = {i: {"U": {q: r["by_id"][i]["per_person"][q]["U"] for q in persons_u}, "total": r["by_id"][i]["total"]} for i in ids}
            for row in table:
                if row["condition"] == ckey and row["utterance_condition"] == ukey:
                    row["m4_estimated_U_reevaluated_by_weights_of"] = {mm: re[mm][row["shared_choice"]]["U"] for mm in MODES}
                    row["m4_estimated_U_base_by_weights_of"] = {mm: re[mm][base_u["cand_id"]]["U"] for mm in MODES}
        dist = {u: {m: cases[u]["modes"][m]["shared"]["chosen"] for m in MODES} for u in cases}
        summary["conditions"][ckey] = {"label": c["label"], "checks": checks, "n_candidates": len(cands), "shared": dist,
                                       "alone_target": {u: {m: cases[u]["modes"][m]["alone"][target]["chosen"] for m in MODES} for u in cases},
                                       "weights_target": {u: {m: cases[u]["modes"][m]["weights"][target] for m in MODES} for u in cases},
                                       "n_ties": {u: {m: cases[u]["modes"][m]["shared"]["n_ties"] for m in MODES} for u in cases},
                                       "ops": {u: {m: cases[u]["modes"][m]["shared"]["ops_text"] for m in MODES} for u in cases},
                                       "features_after": {u: {m: cases[u]["modes"][m]["applied_independently"]["features_after"] for m in MODES} for u in cases},
                                       "focus": {u: None if not cases[u]["focus_tally"] else {k: cases[u]["focus_tally"][k] for k in ("n_L1_focus_improves", "n_L2_and_others_maintained", "n_L3_and_own_nonfocus_maintained")}
                                                 | {"by_mode": {m: cases[u]["focus_tally"]["by_mode"][m]["status"] for m in MODES}} for u in cases},
                                       "distinct_shared_choices": pa["distinct_shared_choices"], "sweep": {k: sw[k] for k in ("category", "shared_choices", "alone_choices", "switches_shared", "switches_alone")},
                                       "pairs": [{k: p[k] for k in ("x", "y", "x_ops", "y_ops", "x_features", "y_features", "target_order_same_in_all_rows", "lower_cost_changes_across_rows")} for p in pa["pairs"]]}
    B.save_support(SUP / "priority" / "priority36_table.json", {"n_rows": len(table), "note": "36 通りは独立した 36 標本ではない（4条件の候補集合を 3発話条件×3方式で再利用）", "rows": table})
    B.save_support(SUP / "priority" / "effective_settings_ledger.json", {"n": len(ledger), "n_match_prereg_tie_rule": sum(1 for x in ledger if x["match"]), "ledger": ledger})
    jdump(EVD / "priority" / "evaluation36.json", ev_all)
    summary["effective_settings"] = {"n_shared_selection_calls": len(ledger), "n_match_declared_tie_rule": sum(1 for x in ledger if x["match"])}
    summary["counts"] = {"selections": len(table), "with_stated_priority": sum(1 for r in table if r["levels"] is not None), "without_priority": sum(1 for r in table if r["levels"] is None),
                         "shared_differs_from_A": sum(1 for r in table if r["mode"] != "A" and not r["same_as_A"]), "alone_differs_from_A": sum(1 for r in table if r["mode"] != "A" and not r["alone_same_as_A"]),
                         "L1": sum(1 for r in table if r["levels"] and r["levels"]["L1"]), "L2": sum(1 for r in table if r["levels"] and r["levels"]["L2"]),
                         "L3": sum(1 for r in table if r["levels"] and r["levels"]["L3"]), "applied_ok": sum(1 for r in table if r["applied_ok"])}
    summary["elapsed_sec"] = round(time.time() - t0, 1)
    jdump(AUD / "priority_summary.json", summary)
    for ckey, v in summary["conditions"].items():
        print("==", ckey, v["label"], "n", v["n_candidates"], "checks", v["checks"]["all_ok"], {k: x for k, x in v["checks"].items() if x is not True and k != "all_ok" and not (isinstance(x, dict) and all(x.values()))})
        for u in v["shared"]:
            print("  ", u, "w", {m: v["weights_target"][u][m] for m in MODES})
            print("     shared", v["shared"][u], "ties", v["n_ties"][u], "alone", v["alone_target"][u])
            print("     ops", v["ops"][u]["A"], "|", v["ops"][u]["B"], "|", v["ops"][u]["E"])
            print("     feat", {m: {k: v["features_after"][u][m][k] for k in ITEMS4} for m in MODES})
            print("     focus", v["focus"][u])
        print("   sweep", v["sweep"]["category"], v["sweep"]["switches_shared"], v["sweep"]["switches_alone"])
        print("   pairs", json.dumps(v["pairs"], ensure_ascii=False)[:900])
    print(summary["counts"], summary["effective_settings"], "elapsed", summary["elapsed_sec"])
    return summary


# ==================================================================================== §4 実LLM接続前の局所修正と無料確認
LOCAL_CANARY = {"method": "CANARY-METHOD-B-7d21f0aa", "P_G3": "CANARY-PERSONA-G3-51c9e2", "P_G4": "CANARY-PERSONA-G4-a07b3d", "evaluator": "CANARY-EVAL-e44f19c0",
                "num_G3": 713.90817, "num_G4": 29.41553, "num_eval": 0.27318465}
REPLAY_SCRIPT = {      # 研究者が書いた模擬の公開発話（実在の人物・班の発話ではない）。1巡目の2文は、規則抽出器の解釈と違う確定イベント（I′ のモック）を持つ
    1: {"PA": "座席はそこそこでいいので、芝生のほうを大事にしたいです", "PB": "東側の木陰にもう少し座れるところがあるとうれしいです"},
    2: {"PA": "この案でいいです", "PB": "座席を6席増やしてほしい"},
    3: {"PA": "この案でいいです", "PB": "この案でいいと思います"},
}
REPLAY_MOCK_IPRIME = {
    "PA-r1": {"evidence": [{"type": "importance_comparison", "span": "芝生のほうを大事にしたい", "comparison": {"preferred": "lawn_area", "over": "seats"}, "persistence": "persistent"}]},
    "PB-r1": {"evidence": [{"type": "wish", "span": "東側の木陰にもう少し座れるところがあるとうれしい", "item": "rest_seats", "scope": {"type": "label", "labels": ["東"], "logic": None, "text": "東側"},
                            "direction": "+", "persistence": "persistent"}]},
}


def _scripted(script):
    def fn(person, pi):
        return (script.get(pi["turn"]["proposal_index"]) or {}).get(person)
    return fn


def _mock_iprime(table):
    def fn(u, payload):
        return copy.deepcopy(table.get(u["utterance_id"]))
    return fn


def local_replay():
    """4-1 確定済みイベントの再生: 連続実行・中断して保存し再開・一度に全巡 の三通りで、記録・有効な希望・重み・候補・選択が一致するか。"""
    envs = V3.env_table()
    spec = envs["lsite_TBG"][0]
    norm = EnvScene(ENVS.lsite()).normalization()
    settings = V3.base_settings(["PA", "PB"], norm)
    opening = [{"person": p, "utterance_id": uid, "text": t} for p, uid, t in V3.LSITE_SCRIPT["round0"]]
    priv = {"PA": {"description": "（模擬）", "conditions_now": {}, "figure_refs": [], "source_note": "再生の確認用の空の私的根拠"},
            "PB": {"description": "（模擬）", "conditions_now": {}, "figure_refs": [], "source_note": "再生の確認用の空の私的根拠"}}

    def make():
        return D4.Dialogue4(spec, settings, priv, _scripted(REPLAY_SCRIPT), _mock_iprime(REPLAY_MOCK_IPRIME), max_proposals=10, checkpoint=4, allow_rules_fallback=True)
    # X: 連続実行
    dx = make()
    rx = dx.run(opening)
    # Y: 2案目への反応まで進めて中断 → 保存 → 読み込み → 再開
    dy = make()
    dy.run(opening, stop_after_k=2)
    f_state = SUP / "local" / "replay_saved_state.json"
    B.save_support(f_state, dy.state_json())
    dz = make()
    dz.load_state(B.load_support(f_state))
    rz = dz.run(opening)
    # W: 同じ公開発話・同じ確定イベントを、一度の呼び出しで全巡（提示済みの案を渡さない）
    inp_w = R4.build_support_input4(spec, dx.session._utterances, (), (), dict(settings, max_proposals=10), None, dx.log.to_json())
    rec_w = P4.run_support4(inp_w)
    sel_w = [{"next": r["next"], "candidate_set_hash": r["candidates"]["set_hash"], "chosen": {m: v["chosen"] for m, v in r["selection"].items()},
              "weights": {m: v["weights"] for m, v in r["selection"].items()}, "physical_key_after": r["physical_key_after"]} for r in rec_w["rounds"] if r.get("selection")]
    strip = lambda t: [{k: x[k] for k in ("next", "candidate_set_hash", "chosen", "weights", "physical_key_after")} for x in t]  # noqa: E731
    fx, fz = P4.fingerprint_outputs4(dx.last_record), P4.fingerprint_outputs4(dz.last_record)
    rounds_x = dx.last_record["rounds"]
    applied = [eid for r in rounds_x for u in r["utterances"] for eid in u["event_ids"]]
    r1 = rounds_x[1]
    rules_would = {}
    scene = EnvScene(spec)
    Xr = Extractor4(scene, S3.Evaluator3(scene, norm).rv.scopes)
    for u in r1["utterances"]:
        rules_would[u["utterance_id"]] = [P3._ev_brief(e) | {"rule": e.get("rule")} for e in Xr.extract(u["text"], u["person"], u["utterance_id"], "P001")]
    # v3 の経路との対照: 手入力イベントで確定した1巡目が、次の呼び出し（P001・P002 が提示済み）で規則の解釈に置き換わる
    scene3, X3x, vocab = dx._ctx()
    man = {}
    for uid, out in REPLAY_MOCK_IPRIME.items():
        person = uid.split("-")[0]
        man[uid] = I2.to_events(I2.validate(out, REPLAY_SCRIPT[1][person], vocab)["items"], X3x, person, uid, "P001")
    u3 = [dict(u) for u in dx.session._utterances]
    s3 = dict(settings, manual_events=man)
    props = dx.session._proposals
    a = P3.run_support(B.build_support_input(spec, [u for u in u3 if u["round"] in ("round0", "round1")], proposals=props[:1], settings_public=s3))
    b = P3.run_support(B.build_support_input(spec, [u for u in u3 if u["round"] in ("round0", "round1", "round2")], proposals=props[:2], settings_public=s3))
    v3_a = a["rounds"][1]["records_after"]["PA"]
    v3_b_sel = b["rounds"][2]["selection"]["B"]["weights"]["PA"]
    v3_b_classes = {u["utterance_id"]: (u["source"], u["classes"]) for u in b["rounds"][1]["utterances"]}
    # 改ざん・差し替え・再確定の検出
    neg = {}
    st = dy.state_json()
    bad = copy.deepcopy(st["event_log"])
    bad["events"][-1]["event"]["span"] = "書き換えた本文"
    neg["tampered_event_body_detected"] = _raises(lambda: EventLog.from_json(bad), EventLogError)
    bad2 = copy.deepcopy(st["event_log"])
    bad2["events"] = bad2["events"][:-1]
    neg["lost_event_detected"] = _raises(lambda: EventLog.from_json(bad2), EventLogError)
    lg = EventLog.from_json(st["event_log"])
    u0 = {"utterance_id": "PA-r1", "person": "PA", "text": REPLAY_SCRIPT[1]["PA"], "base_proposal_id": "P001"}
    neg["reinterpretation_refused"] = _raises(lambda: lg.confirm(u0, Xr.extract(u0["text"], "PA", "PA-r1", "P001"), "rules", Xr.version, RecordStore4.version), EventLogError)
    neg["changed_text_same_id_detected"] = _raises(lambda: lg.check_utterance(dict(u0, text="別の本文")), EventLogError)
    inp_err = R4.build_support_input4(spec, dx.session._utterances[:6], props[:1], (), dict(settings, on_missing_events="error"), None, None)
    neg["missing_events_raise_when_required"] = _raises(lambda: P4.run_support4(inp_err), EventLogError)
    stx = RecordStore4(["PA", "PB"])
    row = lg.events_for("PA-r1")[0]
    stx.apply_event(row)
    neg["duplicate_application_skipped"] = stx.apply_event(row)["class"] == "duplicate_skipped" and len(stx.p["PA"].comparisons) == 1
    out = {"script": REPLAY_SCRIPT, "mock_iprime_outputs": REPLAY_MOCK_IPRIME, "rules_would_extract_for_round1": rules_would,
           "confirmed_round1": {u["utterance_id"]: {"source": u["source"], "how": u["how"], "classes": u["classes"], "events": u["events"]} for u in r1["utterances"]},
           "continuous": {"terminated": rx["terminated"], "n_proposals": rx["n_proposals"], "selection_trace": strip(dx.selection_trace), "event_log": dx.last_record["event_log_summary"]},
           "resumed": {"interrupted_after_k": 2, "terminated": rz["terminated"], "n_proposals": rz["n_proposals"], "selection_trace": strip(dz.selection_trace), "event_log": dz.last_record["event_log_summary"]},
           "one_shot": {"terminated": rec_w["terminated"], "selection_trace": sel_w, "event_log": rec_w["event_log_summary"]},
           "fingerprints": {"continuous": fx, "resumed": fz},
           "checks": {"resume_fingerprints_identical": fx == fz, "resume_selection_trace_identical": strip(dx.selection_trace) == strip(dz.selection_trace),
                      "one_shot_selection_identical": sel_w == strip(dx.selection_trace), "terminated_identical": rx["terminated"] == rz["terminated"],
                      "event_log_fingerprint_identical": dx.log.fingerprint() == dz.log.fingerprint(),
                      "no_lost_events": sorted(applied) == sorted(r["event_id"] for r in dx.log.rows), "no_duplicate_application": len(applied) == len(set(applied)) and dx.last_record["event_log_summary"]["duplicate_applications_skipped"] == 0,
                      "round1_keeps_confirmed_interpretation": all(u["source"] == "iprime_mock" and u["how"] == "replayed_confirmed" for u in r1["utterances"]),
                      "round1_differs_from_rules": all([e["kind"] for e in rules_would[u["utterance_id"]]] != [e["kind"] for e in u["events"]] for u in r1["utterances"]),
                      "settings_ledger_no_mismatch": dx.last_record["settings_check"]["n_mismatch"] == 0},
           "v3_contrast": {"note": "v3 の pipeline3 は、提示済みの案がある巡を規則で読み直す。手入力イベントで確定した1巡目の解釈が、次の呼び出しで置き換わる",
                           "call_with_round1_live": {"PA_comparisons": v3_a["comparisons"], "PA_weights_B": v3_a["weights_B"], "PA_active_wishes": v3_a["active_wish_keys"]},
                           "next_call_round1_given": {"round1_utterances": v3_b_classes, "PA_comparisons": b["rounds"][1]["records_after"]["PA"]["comparisons"] if "records_after" in b["rounds"][1] else None,
                                                      "PA_weights_at_round2_selection": v3_b_sel},
                           "v4_PA_weights_at_round2_selection": dx.selection_trace[2]["weights"]["B"]["PA"] if len(dx.selection_trace) > 2 else None,
                           "v3_reinterprets": v3_b_sel != (dx.selection_trace[2]["weights"]["B"]["PA"] if len(dx.selection_trace) > 2 else None)},
           "negative_controls": neg}
    out["checks"]["all_ok"] = all(out["checks"].values()) and all(neg.values())
    B.save_support(SUP / "local" / "replay.json", out)
    return out


def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    return False


QUANTITY_PROBES = ["ベンチを8台追加してほしい", "ベンチを合計8台にしてほしい", "座席を6席増やしてほしい", "東西に4台ずつ追加してほしい", "東西に4台ずつほしい", "8人分の席がほしい", "東側にベンチを2台追加してほしい",
                   "あと3台ほしい", "テーブルを3台追加してほしい", "遊具を2台追加してほしい", "池のそばにベンチを3台追加してほしい", "木の近くにベンチを2台追加してほしい", "トイレの近くにベンチを2台追加してほしい"]
QUANTITY_PIPE = {"Z0_none": None, "Z1_unsupported_object": "テーブルを3台追加してほしい", "Z2_undefined_place": "池のそばにベンチを3台追加してほしい",
                 "Z3_relation": "木の近くにベンチを2台追加してほしい", "Z4_usable_east": "東側にベンチを2台追加してほしい"}
SUFF_KEEP = {"S1_suff_then_unusable": ["座席は今の数で十分です", "8人分の席がほしい"], "S2_suff_then_usable": ["座席は今の数で十分です", "座席を6席増やしてほしい"],
             "S3_suff_then_unsupported": ["座席は今の数で十分です", "テーブルを3台追加してほしい"], "S4_suff_then_undefined_place": ["座席は今の数で十分です", "池のそばにベンチを3台追加してほしい"]}


def local_quantity():
    """4-2 数量・対象・範囲の検証: v3 と v4 の抽出の違い、選択への影響（未確定の操作を実行しない）、既存の十分性・希望の保持。"""
    envs = V3.env_table()
    spec = envs["sakai_v3"][0]
    scene = EnvScene(spec)
    norm = EnvScene(envs["sakai_base"][0]).normalization()
    ev = S3.Evaluator3(scene, norm)
    X3x, X4x = Extractor3(scene, ev.rv.scopes), Extractor4(scene, ev.rv.scopes)

    def brief(e):
        q = e.get("quantity") or e.get("quantity_request") or {}
        return {"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": ((e.get("target") or {}).get("scope") or {}).get("kind") or "site", "usable": e.get("usable"),
                "value": q.get("value"), "unit": q.get("unit"), "mode": q.get("mode"), "quantity_class": e.get("quantity_class"), "unresolved_parts": e.get("unresolved_parts"),
                "confirmed_parts": e.get("confirmed_parts"), "object": (q.get("object_resolution") or {}).get("status"), "needs_clarification": e.get("needs_clarification")}
    probes = {t: {"v3": [brief(e) for e in X3x.extract(t, "G3", "q", "P001")], "v4": [brief(e) for e in X4x.extract(t, "G3", "q", "P001")]} for t in QUANTITY_PROBES}
    silent_v3 = [t for t, r in probes.items() if r["v3"] and r["v3"][0]["kind"] == "op_goal" and r["v3"][0]["usable"] and r["v3"][0]["scope"] == "site" and r["v3"][0]["item"] == "bench_count"
                 and (not r["v3"][0].get("mode") == "per_scope_each") and r["v4"][0]["usable"] is False]
    # 選択への影響（境南の1巡目の後。G3 が2巡目に数量の依頼を述べる）
    v3run = load(V3RUN / "support" / "candgen" / "run_SK_v3slots_from_same_P001.json")
    p1 = [{"proposal_id": "P001", "state": v3run["rounds"][0]["state_after"], "ops": load(V3RUN / "support" / "candgen" / "run_SK_v2slots.json")["rounds"][0]["chosen"]["ops"], "base_proposal_id": "P000"}]
    base_utts = V3.utt([tuple(x) for x in V3.SAKAI_SCRIPT["round0"]], "round0")
    settings = V3.base_settings(["G3", "G4"], norm)
    pipe = {}
    for key, text in QUANTITY_PIPE.items():
        utts = list(base_utts) + ([{"person": "G3", "utterance_id": "G3-z1", "text": text, "round": "round1"}] if text else [{"person": "G4", "utterance_id": "G4-z0", "text": "座れる場所もほしいです", "round": "round1"}])
        if text:
            utts.append({"person": "G4", "utterance_id": "G4-z0", "text": "座れる場所もほしいです", "round": "round1"})
        r3 = P3.run_support(B.build_support_input(spec, utts, proposals=p1, settings_public=settings))["rounds"][1]
        r4 = P4.run_support4(R4.build_support_input4(spec, utts, p1, (), settings))["rounds"][1]
        pipe[key] = {"text": text,
                     "v3": {"events": [(u["utterance_id"], u["classes"], [e.get("usable") for e in u["events"]]) for u in r3["utterances"]], "op_goals": [(g["item"], g.get("quantity", {}) and g["quantity"].get("value"), g.get("usable")) for g in r3["op_goals"]],
                            "chosen": r3["chosen"]["ops_text"], "features_after": r3["features_after"], "op_goals_at_choice": r3["selection"]["B"]["op_goals_at_choice"]},
                     "v4": {"events": [(u["utterance_id"], u["classes"], [e.get("usable") for e in u["events"]]) for u in r4["utterances"]], "op_goals": [(g["item"], g.get("quantity", {}) and g["quantity"].get("value"), g.get("usable")) for g in r4["op_goals"]],
                            "chosen": r4["chosen"]["ops_text"], "features_after": r4["features_after"], "op_goals_at_choice": r4["selection"]["B"]["op_goals_at_choice"],
                            "records_G3_lists": r4["records_after"]["G3"]["lists"], "physical_key_after": r4["physical_key_after"]}}
    base_key = pipe["Z0_none"]["v4"]["physical_key_after"]
    # 既存の十分性・希望の保持
    keep = {}
    props = {"P000": _prop(scene, scene.initial_state().to_json(), "P000"), "P001": _prop(scene, p1[0]["state"], "P001")}
    for key, texts in SUFF_KEEP.items():
        row = {}
        for name, Store, Xc in (("v3", RecordStore3, Extractor3), ("v4", RecordStore4, Extractor4)):
            store = Store(["G3", "G4"])
            Xx = Xc(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None, prev_of=lambda pid: {"P001": "P000"}.get(pid))
            for u in base_utts:
                for e in Xx.extract(u["text"], u["person"], u["utterance_id"], "P000"):
                    store.apply(dict(e, person=u["person"]))
            wishes_before = store._sig("G3")["active_wish_keys"]
            cls = []
            for i, t in enumerate(texts):
                for e in Xx.extract(t, "G3", f"G3-k{i}", "P001"):
                    cls.append(store.apply(dict(e, person="G3"))["class"])
            sig = store._sig("G3")
            row[name] = {"classes": cls, "sufficiency": sig["sufficiency"], "sufficiency_active": any(x.endswith(":active") for x in sig["sufficiency"]),
                         "wishes_unchanged": sig["active_wish_keys"] == wishes_before, "n_clarification": len(store.p["G3"].lists["clarification"]),
                         "usable_op_goals": sum(1 for g in store.op_goals_active("P001") if g["usable"])}
        keep[key] = dict(row, texts=texts)
    out = {"probes": probes, "v3_silently_converted_to_site_bench_addition": silent_v3, "pipeline": pipe, "sufficiency_and_wishes": keep,
           "checks": {"unsupported_object_not_converted": probes["テーブルを3台追加してほしい"]["v4"][0]["kind"] == "unsupported" and probes["遊具を2台追加してほしい"]["v4"][0]["kind"] == "unsupported",
                      "undefined_place_not_executed": probes["池のそばにベンチを3台追加してほしい"]["v4"][0]["usable"] is False and probes["池のそばにベンチを3台追加してほしい"]["v4"][0]["scope"] == "unresolved",
                      "relation_not_dropped": probes["木の近くにベンチを2台追加してほしい"]["v4"][0]["usable"] is False,
                      "confirmed_parts_kept": probes["池のそばにベンチを3台追加してほしい"]["v4"][0]["confirmed_parts"] == {"value": 3, "unit": "台", "mode": "delta", "object": "bench"},
                      "classes_distinguished": [probes[t]["v4"][0]["quantity_class"] for t in QUANTITY_PROBES[:8]] == ["add_count", "total_count", "add_seats", "per_scope_count", "per_scope_count", "capacity_unresolved", "add_count", "add_count"],
                      "usable_quantities_unchanged_from_v3": all(probes[t]["v3"][0]["usable"] == probes[t]["v4"][0]["usable"] for t in QUANTITY_PROBES[:8]),
                      "unusable_requests_do_not_change_selection_v4": all(pipe[k]["v4"]["physical_key_after"] == base_key for k in ("Z1_unsupported_object", "Z2_undefined_place", "Z3_relation")),
                      "v3_selection_changed_by_unsupported_or_undefined": [k for k in ("Z1_unsupported_object", "Z2_undefined_place", "Z3_relation") if pipe[k]["v3"]["chosen"] != pipe["Z0_none"]["v3"]["chosen"]],
                      "usable_request_still_executed_v4": pipe["Z4_usable_east"]["v4"]["physical_key_after"] != base_key,
                      "sufficiency_kept_after_unusable_goal_v4": all(keep[k]["v4"]["sufficiency_active"] for k in ("S1_suff_then_unusable", "S3_suff_then_unsupported", "S4_suff_then_undefined_place")),
                      "sufficiency_lost_after_unusable_goal_v3": [k for k in keep if k != "S2_suff_then_usable" and not keep[k]["v3"]["sufficiency_active"]],
                      "usable_increase_request_supersedes_sufficiency_both": not keep["S2_suff_then_usable"]["v3"]["sufficiency_active"] and not keep["S2_suff_then_usable"]["v4"]["sufficiency_active"],
                      "wishes_unchanged_v4": all(keep[k]["v4"]["wishes_unchanged"] for k in keep)}}
    B.save_support(SUP / "local" / "quantity_validation.json", out)
    return out


RESTORE_TEXTS = {"T1_unspecified": "芝生を元に戻してほしい", "T2_level": "芝生を元の広さに戻してほしい", "T3_shape": "芝生を元の形に戻してほしい", "T4_west_scope": "西側の芝生を元に戻してほしい",
                 "T5_east_scope_unchanged": "東側の芝生を元の形に戻してほしい", "T6_object": "ベンチを元の位置に戻してほしい"}


def local_restore():
    """4-3 「元に戻して」の読み分け（水準の回復／元の場所・形の復元）。東西二広場で西の芝生を狭めた後の例（v3 と同じ構成した文脈）を使う。"""
    sid, region = "sk_split_path", "R_lawn_w"
    S0 = V2.saved(sid)
    p2 = V3.constructed_p2(S0, region)
    scene = S0["scene"]
    st2 = SW.State.from_json(p2["state"])
    c3, _ = CG.generate(scene, st2, "P3_", 2, None, "P002")
    base3 = next(c for c in c3 if c["n_edits"] == 0)
    by3 = {c["cand_id"]: c for c in c3}
    S, scene, ev, props, _ = V3.ctx_for(sid, {"P002": (dict(p2, cand_id="P002"), "P001")})
    prev = {"P000": None, "P001": "P000", "P002": "P001"}
    Xr = Extractor4(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None, prev_of=lambda pid: prev.get(pid),
                    state_fn=lambda pid: props[pid]["state"] if pid in props else None)
    regs = lambda st: {r["id"]: r.get("variant") for r in st["regions"] if r.get("use") == "lawn"}  # noqa: E731
    out = {"scene": sid, "context": {"P001_lawn_shapes": regs(props["P001"]["state"]), "P002_lawn_shapes": regs(props["P002"]["state"]), "P001_features": feats(props["P001"]),
                                      "P002_features": feats(props["P002"]), "P002_ops": FU.ops_text(p2), "n_P003_candidates": len(c3)}, "cases": {}}
    for key, text in RESTORE_TEXTS.items():
        store = RecordStore4(["G3", "G4"])
        for u in V3.input_phase():
            for e in Xr.extract(u["text"], u["person"], u["uid"], "P000"):
                store.apply(dict(e, person=u["person"]))
        evs = Xr.extract(text, "G4", "G4-t", "P002")
        for e in evs:
            store.apply(dict(e, person="G4"))
        og = store.op_goals_active("P002")
        g = next((x for x in og if x.get("goal_type") == "restore"), None)
        row = {"text": text, "extracted": [{k: e.get(k) for k in ("kind", "restore_aspect", "reference_proposal_id", "reference_resolution", "target_value", "current_value", "direction", "usable",
                                                                   "changed_regions", "changed_objects", "shape_target", "shape_usable", "shape_hold_reason", "shape_scope_note")}
                                             | {"item": e["target"]["item"], "scope": (e["target"].get("scope") or {}).get("kind") or "site"} for e in evs], "selection": {}}
        for reading in ("level", "shape_if_identifiable"):
            for tie in (TIE_PREREG, TIE_LEGACY):
                pms = {p: store.person_model(p, "B", "P002") for p in ("G3", "G4")}
                r = S4.score4(ev, c3, pms, og, base3, {"tie_rule": tie, "restore_reading": reading})
                c = by3[r["chosen"]]
                gs = next((x for x in r["by_id"][r["chosen"]]["op_goals"] if x.get("goal_type") == "restore"), {})
                row["selection"][f"{reading}|{tie}"] = {"chosen": r["chosen"], "n_ties": r["n_ties"], "ops_text": FU.ops_text(c), "features": feats(c), "lawn_shapes_after": regs(c["state"]),
                                                        "counted": gs.get("counted"), "met": gs.get("met"), "level_met": gs.get("level_met"), "shape_met": gs.get("shape_met"), "skipped": gs.get("skipped"),
                                                        "west_lawn_back_to_P001_shape": regs(c["state"]).get("R_lawn_w") == regs(props["P001"]["state"]).get("R_lawn_w"),
                                                        "effective_restore_reading": r["effective_settings"]["restore_reading"], "effective_tie_rule": r["effective_settings"]["tie_rule"]}
        out["cases"][key] = row
    c = out["cases"]
    k_lv, k_sh = f"level|{TIE_LEGACY}", f"shape_if_identifiable|{TIE_LEGACY}"
    out["checks"] = {
        "v3_level_reading_restores_value_by_east_under_candidate_order": c["T1_unspecified"]["selection"][k_lv]["level_met"] is True and not c["T1_unspecified"]["selection"][k_lv]["west_lawn_back_to_P001_shape"],
        "level_reading_choice_depends_on_tie_rule": c["T1_unspecified"]["selection"][k_lv]["chosen"] != c["T1_unspecified"]["selection"][f"level|{TIE_PREREG}"]["chosen"],
        "shape_reading_restores_west_shape_under_both_tie_rules": all(c["T1_unspecified"]["selection"][f"shape_if_identifiable|{t}"]["west_lawn_back_to_P001_shape"] for t in (TIE_PREREG, TIE_LEGACY)),
        "explicit_level_ignores_reading_setting": c["T2_level"]["selection"][k_sh]["counted"] == "level",
        "explicit_shape_ignores_reading_setting": c["T3_shape"]["selection"][k_lv]["counted"] == "shape" and c["T3_shape"]["selection"][k_lv]["west_lawn_back_to_P001_shape"],
        "scope_limits_target_region": (c["T4_west_scope"]["extracted"][0]["shape_target"] or {}) == {"R_lawn_w": regs(props["P001"]["state"])["R_lawn_w"]},
        "unchanged_region_shape_is_held": c["T5_east_scope_unchanged"]["extracted"][0]["shape_usable"] is False and c["T5_east_scope_unchanged"]["selection"][k_lv]["counted"] is None,
        "object_position_restore_is_held": c["T6_object"]["extracted"][0]["shape_hold_reason"] == "object_position_restore_not_implemented"}
    out["checks"]["all_ok"] = all(out["checks"].values())
    B.save_support(SUP / "local" / "restore_aspects.json", out)
    return out


def local_persona():
    """4-4 本人役への入力と U10: 許可項目・禁止鍵名・識別値。実送信なし。実際の入力の生成・保存・復元の経路を通す。"""
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    envs = V3.env_table()
    spec = envs["sakai_v3"][0]
    norm = EnvScene(envs["sakai_base"][0]).normalization()
    settings = dict(V3.base_settings(["G3", "G4"], norm), method_label=LOCAL_CANARY["method"])
    img = PW.ROOT / "doc" / "ideal_image" / "sakaiminami"
    desc = {g: json.loads((img / f"group{g[-1]}.json").read_text(encoding="utf-8")) for g in ("G3", "G4")}
    priv = {g: {"description": desc[g].get("description") or json.dumps(desc[g], ensure_ascii=False), "conditions_now": {"marker": LOCAL_CANARY[f"P_{g}"], "assumed_value": LOCAL_CANARY[f"num_{g}"],
                                                                                                                      "status": "研究者が置く仮定（未固定）。原資料に重み・許容条件はない"},
                "figure_refs": [f"persona_only/{g}/ideal_schematic.png"], "source_note": f"doc/ideal_image/sakaiminami/group{g[-1]}.json（本人役 {g} だけ）"} for g in ("G3", "G4")}
    script = {1: {p: t for p, uid, t in V3.SAKAI_SCRIPT["round1"]}, 2: {"G3": "この案でいいです", "G4": "まだ決められません"}, 3: {"G3": "この案でいいです", "G4": "この案でいいと思います"}}
    d = D4.Dialogue4(spec, settings, priv, _scripted(script), None, max_proposals=10, checkpoint=4)
    d.session.set_evaluator_private({"settings": SKP.PRIVATE_SETTINGS, "marker": LOCAL_CANARY["evaluator"], "assumed_value": LOCAL_CANARY["num_eval"]})
    res = d.run([{"person": p, "utterance_id": uid, "text": t} for p, uid, t in V3.SAKAI_SCRIPT["round0"]])
    sup_view = d.session.support_view()
    sel_rounds = [r for r in d.last_record["rounds"]]
    weights_seen = sorted({repr(w) for st in d.selection_trace for m in st["weights"].values() for pw in m.values() for w in pw.values() if repr(w) not in ("0.5",)})
    internal = [LOCAL_CANARY["method"], LOCAL_CANARY["evaluator"], repr(LOCAL_CANARY["num_eval"]), TIE_PREREG, "apply_mode", "hold_renorm", "consensus_w", "P002_0", "P003_0", "pw-select", "pw-records"] + weights_seen
    rows, saved = [], []
    for rec in d.persona_inputs:
        g, pi = rec["person"], rec["input"]
        o = "G4" if g == "G3" else "G3"
        others = [LOCAL_CANARY[f"P_{o}"], repr(LOCAL_CANARY[f"num_{o}"])]
        f = PER / g / f"persona_input_k{rec['k']}.json"
        fp = R4.save_persona(f, pi, other_markers=others + internal)
        back = R4.load_persona(f, other_markers=others + internal)
        saved.append(rel(f))
        rows.append({"k": rec["k"], "person": g, "valid": R4.validate_persona_input(pi), "top_keys": sorted(pi), "public_keys": sorted(pi["public"]), "own_keys": sorted(pi["own_private"]),
                     "n_utterances": len(pi["public"]["utterances"]), "n_proposals": len(pi["public"]["proposals"]), "bytes": len(B.canonical(pi).encode("utf-8")),
                     "own_marker_present": bool(B.scan_markers(pi, [LOCAL_CANARY[f"P_{g}"]])), "other_persona_markers": B.scan_markers(pi, others), "internal_markers": B.scan_markers(pi, internal),
                     "forbidden_keys": R4.persona_forbidden_keys(pi), "image_png_all_groups": B.scan_markers(pi, ["image.png"]), "save_load_identical": B.fingerprint(back) == fp})
    s3, s4 = set(_strings(desc["G3"])), set(_strings(desc["G4"]))
    sup_scan = {"persona_markers": B.scan_markers(sup_view, [LOCAL_CANARY["P_G3"], LOCAL_CANARY["P_G4"], repr(LOCAL_CANARY["num_G3"]), repr(LOCAL_CANARY["num_G4"])]),
                "evaluator_markers": B.scan_markers(sup_view, [LOCAL_CANARY["evaluator"], repr(LOCAL_CANARY["num_eval"])]),
                "group3_only_strings": B.scan_markers(sup_view, sorted(s3 - s4)), "group4_only_strings": B.scan_markers(sup_view, sorted(s4 - s3)), "image_png": B.scan_markers(sup_view, ["image.png"]),
                "method_marker_present_positive_control": bool(B.scan_markers(sup_view, [LOCAL_CANARY["method"]])), "valid": R4.validate_support_input4(sup_view)}
    sup_files = B.scan_path(SUP, [LOCAL_CANARY["P_G3"], LOCAL_CANARY["P_G4"], LOCAL_CANARY["evaluator"], repr(LOCAL_CANARY["num_G3"]), repr(LOCAL_CANARY["num_G4"]), repr(LOCAL_CANARY["num_eval"])])
    pi0 = d.persona_inputs[0]["input"]
    old = B.Session(spec, settings)        # v3 の persona_view（支援側の設定を丸ごと含む）との対照
    for u in d.session._utterances:
        old.add_utterance(u["person"], u["utterance_id"], u["text"], u.get("base_proposal_id"), u.get("round"))
    old.set_private("persona", {"G3": priv["G3"]})
    old_view = old.persona_view("G3")
    neg = {"extra_top_key_rejected": _raises(lambda: R4.validate_persona_input(dict(pi0, settings_public=settings)), R4.RoleBoundaryError),
           "internal_key_in_proposal_rejected": _raises(lambda: R4.validate_persona_input(dict(pi0, public=dict(pi0["public"], proposals=[dict(pi0["public"]["proposals"][0], rank=1)]))), R4.RoleBoundaryError),
           "nested_weight_key_rejected": _raises(lambda: R4.validate_persona_input(dict(pi0, own_private=dict(pi0["own_private"], conditions_now={"weights": {"lawn_area": 0.7}}))), R4.RoleBoundaryError),
           "other_persona_marker_refused_on_save": _raises(lambda: R4.save_persona(PER / "_negative_control" / "x.json", dict(pi0, own_private=dict(pi0["own_private"], description=LOCAL_CANARY["P_G4"])),
                                                                               other_markers=[LOCAL_CANARY["P_G4"]]), R4.RoleBoundaryError),
           "method_marker_refused_on_save": _raises(lambda: R4.save_persona(PER / "_negative_control" / "y.json", dict(pi0, turn={"proposal_index": 1, "note": LOCAL_CANARY["method"]}), other_markers=internal), R4.RoleBoundaryError),
           "undeclared_own_key_not_silently_dropped": _raises(lambda: R4.build_persona_input("G3", dict(priv["G3"], true_weights={"x": 1}), pi0["public"]["scene"], [], []), R4.RoleBoundaryError),
           "v3_persona_view_contains_method_settings": bool(B.scan_markers(old_view, [LOCAL_CANARY["method"], TIE_PREREG, "apply_mode"]))}
    out = {"dialogue": {"terminated": res["terminated"], "n_proposals": res["n_proposals"], "trace": res["trace"]}, "sent": 0, "transport": "なし（入力の生成・保存・復元と検査だけ）",
           "persona_inputs": rows, "persona_files": saved, "support_view_scan": sup_scan, "support_saved_files_scan": sup_files, "internal_markers_checked": internal, "negative_controls": neg,
           "persona_receives": ["自分の班の説明", "当該時点の自分の条件（研究者の仮定）", "自分の図への参照", "公開環境の説明", "公開発話", "提示された案の公開の配置・公開の数量", "何案目か"],
           "persona_never_receives": ["方式名・重み更新の方式", "実効重み", "候補の数・順位・ID", "推定効用", "同点規則・設定", "抽出イベント", "評価側の採点", "他人の私的根拠", "全班併記の図"],
           "checks": {"all_inputs_valid": all(r["valid"] for r in rows), "own_marker_in_every_own_input": all(r["own_marker_present"] for r in rows),
                      "no_other_persona_marker": not any(r["other_persona_markers"] for r in rows), "no_internal_marker": not any(r["internal_markers"] for r in rows),
                      "no_forbidden_keys": not any(r["forbidden_keys"] for r in rows), "no_image_png": not any(r["image_png_all_groups"] for r in rows),
                      "save_load_identical": all(r["save_load_identical"] for r in rows), "support_has_no_private_or_evaluator_marker": not sup_scan["persona_markers"] and not sup_scan["evaluator_markers"],
                      "support_has_no_group_specific_strings": not sup_scan["group3_only_strings"] and not sup_scan["group4_only_strings"], "support_files_clean": not sup_files,
                      "positive_control_method_marker_in_support": sup_scan["method_marker_present_positive_control"], "negative_controls_all_detected": all(neg.values())}}
    out["checks"]["all_ok"] = all(out["checks"].values())
    jdump(AUD / "persona_boundary_check.json", out)
    return out


def _strings(obj, n=10):
    out = []

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str) and len(o) >= n:
            out.append(o)
    walk(obj)
    return out


def local():
    t0 = time.time()
    rp, qv, rs, pb = local_replay(), local_quantity(), local_restore(), local_persona()
    summary = {"4-1_replay": rp["checks"] | {"negative_controls": rp["negative_controls"], "v3_reinterprets": rp["v3_contrast"]["v3_reinterprets"]},
               "4-2_quantity": qv["checks"] | {"v3_silently_converted": qv["v3_silently_converted_to_site_bench_addition"]},
               "4-3_restore": rs["checks"], "4-4_persona": pb["checks"] | {"negative_controls": pb["negative_controls"]}, "elapsed_sec": round(time.time() - t0, 1)}
    jdump(AUD / "local_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


# ==================================================================================== §5-1 I′ 新版（仕様・検証・モックでの接続確認。送信なし）
def _E(type_, span, **kw):
    d = {"type": type_, "span": span}
    d.update(kw)
    return d


def _S(type_="none", labels=(), logic=None, text=None):
    return {"type": type_, "labels": list(labels), "logic": logic, "text": text}


IPRIME_EVAL_DRAFT = [      # 研究者が書いた評価例の草案（実在の人物の発話ではない。未固定。実LLMには送っていない）。gold は期待する出力
    ("e01", "comparison", "座席を増やすことより芝生を広くすることを重視したい", [_E("importance_comparison", "座席を増やすことより芝生を広くすることを重視したい", comparison={"preferred": "lawn_area", "over": "seats"}, persistence="persistent")]),
    ("e02", "comparison", "座席はそこそこでいいので、芝生のほうを大事にしたいです", [_E("importance_comparison", "芝生のほうを大事にしたい", comparison={"preferred": "lawn_area", "over": "seats"}, persistence="persistent")]),
    ("e03", "situational", "今回は座席より芝生を優先してほしい", [_E("situational_priority", "今回は座席より芝生を優先してほしい", comparison={"preferred": "lawn_area", "over": "seats"}, persistence="this_turn")]),
    ("e04", "wish_scope", "東側の木陰にもう少し座れるところがあるとうれしいです", [_E("wish", "東側の木陰にもう少し座れるところがあるとうれしい", item="rest_seats", scope=_S("label", ["東"], None, "東側"), direction="+", persistence="persistent")]),
    ("e05", "multi_scope", "東西両方に座席がほしい", [_E("wish", "東西両方に座席がほしい", item="seats", scope=_S("multi", ["東", "西"], "each", "東西両方"), direction="+", persistence="persistent")]),
    ("e06", "multi_scope", "東西のどちらかにベンチがあればいいです", [_E("wish", "東西のどちらかにベンチがあればいい", item="seats", scope=_S("multi", ["東", "西"], "either", "東西のどちらか"), direction="+", persistence="persistent")]),
    ("e07", "undefined_place", "池のそばに座席がほしい", [_E("wish", "池のそばに座席がほしい", item="seats", scope=_S("undefined_place", [], None, "池のそば"), direction="+", persistence="persistent", understanding="partial", unresolved=["scope"])]),
    ("e08", "relation", "トイレの近くにベンチがほしいです", [_E("wish", "トイレの近くにベンチがほしい", item="seats", scope=_S("relation", [], None, "トイレの近く"), direction="+", persistence="persistent", understanding="partial", unresolved=["scope"])]),
    ("e09", "op_request", "次の案では座れる場所を増やしてください", [_E("op_request", "次の案では座れる場所を増やしてください", item="seats", direction="+", persistence="this_turn")]),
    ("e10", "quantity", "ベンチを8台追加してほしい", [_E("op_request", "ベンチを8台追加してほしい", item="bench_count", object_text="ベンチ", direction="+", quantity={"value": 8, "unit": "台", "mode": "delta"}, persistence="this_turn")]),
    ("e11", "quantity", "ベンチは合計8台にしてほしい", [_E("op_request", "ベンチは合計8台にしてほしい", item="bench_count", object_text="ベンチ", direction="+", quantity={"value": 8, "unit": "台", "mode": "total"}, persistence="this_turn")]),
    ("e12", "quantity", "東西に4台ずつ追加してほしい", [_E("op_request", "東西に4台ずつ追加してほしい", item="bench_count", scope=_S("multi", ["東", "西"], "each", "東西"), direction="+", quantity={"value": 4, "unit": "台", "mode": "per_scope_each"}, persistence="this_turn")]),
    ("e13", "quantity_unresolved", "8人分の席がほしい", [_E("op_request", "8人分の席がほしい", item="seats", direction="+", quantity={"value": 8, "unit": "人", "mode": "unknown"}, persistence="this_turn", understanding="partial", unresolved=["quantity.mode"])]),
    ("e14", "unsupported_object", "テーブルを3台追加してほしい", [_E("unsupported", "テーブルを3台追加してほしい", object_text="テーブル", quantity={"value": 3, "unit": "台", "mode": "delta"}, persistence="this_turn", topic="テーブルの追加")]),
    ("e15", "quantity_unresolved", "池のそばにベンチを3台追加してほしい", [_E("op_request", "池のそばにベンチを3台追加してほしい", item="bench_count", object_text="ベンチ", scope=_S("undefined_place", [], None, "池のそば"), direction="+", quantity={"value": 3, "unit": "台", "mode": "delta"}, persistence="this_turn", understanding="partial", unresolved=["scope"])]),
    ("e16", "sufficiency", "座席は今の数で十分です", [_E("sufficiency", "座席は今の数で十分です", item="seats", persistence="until_changed")]),
    ("e17", "tolerance", "ベンチが少し減ってもかまいません", [_E("tolerance", "ベンチが少し減ってもかまいません", item="seats", direction="-", persistence="until_changed")]),
    ("e18", "restore", "芝生を元に戻してほしい", [_E("restore_request", "芝生を元に戻してほしい", item="lawn_area", persistence="this_turn", restore={"aspect": "unspecified", "reference": "previous", "reference_proposal": None})]),
    ("e19", "restore", "芝生を元の広さに戻してほしい", [_E("restore_request", "芝生を元の広さに戻してほしい", item="lawn_area", persistence="this_turn", restore={"aspect": "level", "reference": "previous", "reference_proposal": None})]),
    ("e20", "restore", "西側の芝生を元の形に戻してほしい", [_E("restore_request", "西側の芝生を元の形に戻してほしい", item="lawn_area", scope=_S("label", ["西"], None, "西側"), persistence="this_turn", restore={"aspect": "shape_location", "reference": "previous", "reference_proposal": None})]),
    ("e21", "restore", "最初の状態のように芝生を戻してほしい", [_E("restore_request", "最初の状態のように芝生を戻してほしい", item="lawn_area", persistence="this_turn", restore={"aspect": "unspecified", "reference": "initial", "reference_proposal": None})]),
    ("e22", "concession", "ベンチを少し減らしてでも芝生を元に戻してほしい", [
        _E("conditional_concession", "ベンチを少し減らしてでも", comparison={"preferred": "lawn_area", "over": "seats"}, concession={"decrease_of": "seats", "magnitude_word": "少し"}, persistence="this_turn"),
        _E("restore_request", "芝生を元に戻してほしい", item="lawn_area", persistence="this_turn", restore={"aspect": "unspecified", "reference": "previous", "reference_proposal": None})]),
    ("e23", "withdrawal", "やっぱり木の近くの席はいりません", [_E("withdrawal", "木の近くの席はいりません", item="rest_seats", persistence="persistent", change_marker=True)]),
    ("e24", "not_required", "中央は芝生でなくてもかまいません", [_E("not_required", "中央は芝生でなくてもかまいません", item="lawn_area", scope=_S("label", ["中央"], None, "中央"), persistence="persistent")]),
    ("e25", "reaction", "今回はこの案でよい", [_E("acceptance", "今回はこの案でよい", persistence="this_proposal")]),
    ("e26", "reaction", "まだ決められません", [_E("hold", "まだ決められません", persistence="this_proposal")]),
    ("e27", "reaction", "この案は困ります", [_E("revise_request", "この案は困ります", persistence="this_proposal")]),
    ("e28", "none", "こんにちは、よろしくお願いします", []),
    ("e29", "unsupported", "雨の日も使えるようにしたい", [_E("unsupported", "雨の日も使えるようにしたい", persistence="persistent", topic="雨の日の利用")]),
    ("e30", "unclear", "あれをもう少し広くしてほしい", [_E("unclear", "あれをもう少し広くしてほしい", persistence="this_turn", understanding="none", unresolved=["item"], note="指示語の対象が決まらない")]),
]
IPRIME_BAD_OUTPUTS = {      # 検証が止めるべき出力（負の対照）
    "N1_span_not_in_utterance": ("ベンチを増やしたいです", {"evidence": [_E("wish", "座席を大幅に増やしたい", item="seats", direction="+", persistence="persistent")]}, "E2"),
    "N2_unknown_type": ("ベンチを増やしたいです", {"evidence": [_E("preference", "ベンチを増やしたい", item="seats", persistence="persistent")]}, "E3"),
    "N3_weight_field": ("座席より芝生を重視したい", {"evidence": [dict(_E("importance_comparison", "座席より芝生を重視したい", comparison={"preferred": "lawn_area", "over": "seats"}, persistence="persistent"), weight=0.8)]}, "E9"),
    "N4_quantity_not_in_utterance": ("ベンチを増やしたいです", {"evidence": [_E("op_request", "ベンチを増やしたい", item="bench_count", direction="+", quantity={"value": 6, "unit": "台", "mode": "delta"}, persistence="this_turn")]}, "E8"),
    "N5_unit_item_mismatch": ("ベンチを2台追加してほしい", {"evidence": [_E("op_request", "ベンチを2台追加してほしい", item="seats", direction="+", quantity={"value": 2, "unit": "台", "mode": "delta"}, persistence="this_turn")]}, "E6"),
    "N6_op_request_as_persistent": ("次の案では座れる場所を増やしてください", {"evidence": [_E("op_request", "次の案では座れる場所を増やしてください", item="seats", direction="+", persistence="persistent")]}, "E5"),
    "N7_comparison_same_item": ("芝生が一番大事です", {"evidence": [_E("importance_comparison", "芝生が一番大事", comparison={"preferred": "lawn_area", "over": "lawn_area"}, persistence="persistent")]}, "E4"),
    "N8_not_a_dict": ("ベンチを増やしたいです", ["wish"], "E1"),
}


def iprime_ctx(spec, settings, proposals):
    d = D4.Dialogue4(spec, settings, {}, lambda p, pi: None)
    d.session._proposals = copy.deepcopy(list(proposals))
    return d._ctx()


def iprime_downstream():
    """正しいイベントと誤ったイベントで、記録・重み・選択にどの差が出るか（L字型・通常形の2巡目。モックの出力。少数例）。"""
    envs = V3.env_table()
    spec, utts, p1, settings, _ = cond_inputs("LS_normal", "U1_lawn_first", envs)
    scene, X, vocab = iprime_ctx(spec, settings, p1)
    r0 = P4.run_support4(R4.build_support_input4(spec, [u for u in utts if u["round"] == "round0"], p1, (), settings))      # 1巡目は規則で確定
    log0 = r0["event_log"]
    text = {u["utterance_id"]: u for u in utts if u["round"] == "round1"}
    cmp_ok = _E("importance_comparison", "座席を増やすことより芝生を広くすることを重視したい", comparison={"preferred": "lawn_area", "over": "seats"}, persistence="persistent")
    pb_ok = _E("wish", "中央にも座席がほしい", item="seats", scope=_S("label", ["中央"], None, "中央"), direction="+", persistence="persistent")
    variants = {
        "G0_correct": {"PA-c1": [cmp_ok], "PB-c1": [pb_ok], "error": None},
        "W1_comparison_reversed": {"PA-c1": [dict(cmp_ok, comparison={"preferred": "seats", "over": "lawn_area"})], "PB-c1": [pb_ok], "error": "比較の向きの取り違え"},
        "W2_comparison_missed": {"PA-c1": [], "PB-c1": [pb_ok], "error": "比較の見落とし"},
        "W3_persistent_read_as_this_turn": {"PA-c1": [dict(cmp_ok, type="situational_priority", persistence="this_turn")], "PB-c1": [pb_ok], "error": "継続的な優先を今回限りと読む"},
        "W4_scope_dropped_to_site": {"PA-c1": [cmp_ok], "PB-c1": [dict(pb_ok, scope=_S())], "error": "場所の言葉を落として敷地全体の希望にする"},
        "W5_comparison_plus_extra_site_wish": {"PA-c1": [cmp_ok, _E("wish", "芝生を広くする", item="lawn_area", direction="+", persistence="persistent")], "PB-c1": [pb_ok],
                                               "error": "比較の文から、敷地全体の芝生の希望も作る"},
        "W6_hallucinated_quantity": {"PA-c1": [cmp_ok, _E("op_request", "座席を増やす", item="seats", direction="+", quantity={"value": 6, "unit": "席", "mode": "delta"}, persistence="this_turn")],
                                     "PB-c1": [pb_ok], "error": "発話にない数量を作る（検証で止まる想定）"},
        "W7_weight_field": {"PA-c1": [dict(cmp_ok, weight=0.9)], "PB-c1": [pb_ok], "error": "重みの欄を出力する（検証で止まる想定）"},
    }
    out = {"scene": "LS_normal（L字型・通常形、基準 P001、候補は v3 と同じ規則）", "utterances": {k: v["text"] for k, v in text.items()}, "variants": {}}
    for name, v in variants.items():
        log = EventLog.from_json(log0)
        val = {}
        for uid in ("PB-c1", "PA-c1"):
            u = {"utterance_id": uid, "person": text[uid]["person"], "text": text[uid]["text"], "base_proposal_id": "P001"}
            r = I2.interpret({"evidence": v[uid]}, u, X, vocab, source_label=f"{I2.IPRIME2_VERSION}(mock)")
            log.confirm(u, r["events"], "iprime_mock", I2.IPRIME2_VERSION, RecordStore4.version)
            val[uid] = {"n_evidence": len(v[uid]), "n_valid": len(r["validation"]["items"]), "rejected": [(x["index"], x["errors"]) for x in r["validation"]["rejected"]],
                        "events": [(e["kind"], (e.get("target") or {}).get("item"), ((e.get("target") or {}).get("scope") or {}).get("kind"), e.get("comparison")) for e in r["events"]]}
        rec = P4.run_support4(R4.build_support_input4(spec, utts, p1, (), dict(settings, on_missing_events="error"), None, log.to_json()))
        r1 = rec["rounds"][1]
        nxt = RecordStore4(settings["persons"], settings["store"])
        for row in EventLog.from_json(rec["event_log"]).rows:
            nxt.apply_event(row)
        out["variants"][name] = {"injected_error": v["error"], "validation": val, "classes": {u["utterance_id"]: u["classes"] for u in r1["utterances"]},
                                 "weights": {m: r1["selection"][m]["weights"] for m in MODES}, "held": r1["selection"]["B"]["held"],
                                 "shared": {m: r1["selection"][m]["chosen"] for m in MODES}, "ops": {m: r1["applied_by_mode"][m]["ops_text"] for m in MODES},
                                 "features_after": {m: {k: r1["applied_by_mode"][m]["features_after"][k] for k in ITEMS4} for m in MODES},
                                 "PA_weights_B_next_turn": nxt.person_model("PA", "B", "P002")["weights"], "PA_active_wishes": nxt._sig("PA")["active_wish_keys"],
                                 "PB_active_wishes": nxt._sig("PB")["active_wish_keys"], "event_sources": rec["event_log_summary"]["sources"]}
    g0 = out["variants"]["G0_correct"]
    for name, v in out["variants"].items():
        v["differs_from_correct"] = {"weights_B": v["weights"]["B"] != g0["weights"]["B"], "shared_choice_B": v["shared"]["B"] != g0["shared"]["B"], "shared_choice_E": v["shared"]["E"] != g0["shared"]["E"],
                                     "next_turn_weights": v["PA_weights_B_next_turn"] != g0["PA_weights_B_next_turn"],
                                     "active_wishes": (v["PA_active_wishes"], v["PB_active_wishes"]) != (g0["PA_active_wishes"], g0["PB_active_wishes"]),
                                     "stopped_by_validation": any(x["rejected"] for x in v["validation"].values())}
    # 規則の経路（v3 と同じ発話）と、正しいモックの出力が同じ選択になるか
    rule_rec = P4.run_support4(R4.build_support_input4(spec, utts, p1, (), settings))["rounds"][1]
    out["correct_mock_equals_rules_path"] = {m: rule_rec["selection"][m]["chosen"] == g0["shared"][m] for m in MODES}
    return out


def iprime():
    t0 = time.time()
    envs = V3.env_table()
    spec = envs["sakai_v3"][0]
    norm = EnvScene(envs["sakai_base"][0]).normalization()
    settings = V3.base_settings(["G3", "G4"], norm)
    v3run = load(V3RUN / "support" / "candgen" / "run_SK_v3slots_from_same_P001.json")
    p1 = [{"proposal_id": "P001", "state": v3run["rounds"][0]["state_after"], "ops": load(V3RUN / "support" / "candgen" / "run_SK_v2slots.json")["rounds"][0]["chosen"]["ops"], "base_proposal_id": "P000"}]
    scene, X, vocab = iprime_ctx(spec, settings, p1)
    spec_doc = {"version": I2.IPRIME2_VERSION, "status": "仕様の草案（未採用・未送信）。R1 の I′（pw-llm-extract-v1）とは入力・出力・対応する種類が違うので、R1 の成績をこの版の性能として使わない",
                "user_payload_keys": list(I2.USER_KEYS), "output_schema": I2.OUTPUT_SCHEMA, "system_prompt_draft": I2.SYSTEM_PROMPT_DRAFT,
                "validation_rules": {"E1": "出力の形（{\"evidence\": [...]}）", "E2": "span が発話の部分文字列", "E3": "列挙値（type・item・direction・persistence・scope.type・understanding）",
                                     "E4": "種類ごとの必須欄（item／comparison／restore）", "E5": "種類と持続性の整合（持続する希望と今回限りの操作を混ぜない）",
                                     "E6": "数量の形・単位と項目の整合（台＝bench_count、席・人＝seats）", "E7": "場所の語（公開の語彙にない語は未定義の場所として保留）",
                                     "E8": "数量の数字が発話にある", "E9": "許可外の欄（重み・効用・順位・配置案）", "on_error": "違反した証拠は記録に適用しない。他の証拠は保持し、発話に確認待ちを立てる"},
                "separation": ["抽出した証拠（LLM の出力）", "検証（iprime2.validate）", "イベントへの変換（iprime2.to_events。公開の場面と公開の案から範囲・基準量・復元の基準を引く）",
                               "人物別記録への適用（records4.apply_event。イベントIDごとに一度だけ）"],
                "example_public_vocabulary": vocab}
    jdump(PROTO / "iprime2_spec_draft.json", spec_doc)
    Xr = Extractor4(scene, X.geo, value_fn=X.value_fn, prev_of=X.prev_of, state_fn=X.state_fn)
    rows = []
    for eid, cat, text, gold in IPRIME_EVAL_DRAFT:
        u = {"utterance_id": eid, "person": "G3", "text": text, "base_proposal_id": "P001"}
        payload = I2.build_user_payload(text, "話者1", "P001", vocab, ["P001"], [])
        req = I2.build_request(payload)
        r = I2.interpret({"evidence": gold}, u, X, vocab, source_label=f"{I2.IPRIME2_VERSION}(gold)")
        store = RecordStore4(["G3", "G4"])
        cls = [store.apply(dict(e, person="G3"))["class"] for e in r["events"]]
        rules = Xr.extract(text, "G3", eid, "P001")
        rows.append({"id": eid, "category": cat, "utterance": text, "gold": gold, "gold_valid": r["validation"]["ok"], "gold_rejected": r["validation"]["rejected"], "warnings": r["validation"]["warnings"],
                     "events": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": ((e.get("target") or {}).get("scope") or {}).get("kind"), "usable": e.get("usable"),
                                 "restore_aspect": e.get("restore_aspect"), "reference": e.get("reference_proposal_id"), "comparison": e.get("comparison")} for e in r["events"]],
                     "record_classes": cls, "rules_v4_kinds": [e["kind"] for e in rules], "rules_same_kinds": sorted(e["kind"] for e in rules) == sorted(e["kind"] for e in r["events"]),
                     "request_bytes": len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8"))})
    jdump(PROTO / "iprime2_eval_draft.json", {"version": "pw-v4-iprime2-eval-draft-v1", "status": "評価例の草案（未固定・未送信）。研究者が書いた発話で、独立した書き手の発話ではない。実行前に見直して固定する",
                                              "n": len(rows), "by_category": {c: sum(1 for r in rows if r["category"] == c) for c in sorted({r["category"] for r in rows})},
                                              "items": [{k: r[k] for k in ("id", "category", "utterance", "gold")} for r in rows]})
    neg = {}
    for name, (text, outp, code) in IPRIME_BAD_OUTPUTS.items():
        v = I2.validate(outp, text, vocab)
        errs = v["output_errors"] + [e for x in v["rejected"] for e in x["errors"]]
        neg[name] = {"expected_code": code, "ok": v["ok"], "errors": errs, "detected": (not v["ok"]) and any(e.startswith(code) for e in errs), "n_applied": len(v["items"])}
    down = iprime_downstream()
    sysb = len(I2.SYSTEM_PROMPT_DRAFT.encode("utf-8"))
    out = {"spec": rel(PROTO / "iprime2_spec_draft.json"), "eval_draft": rel(PROTO / "iprime2_eval_draft.json"), "sent": 0, "transport": "なし（仕様・検証・モックだけ）",
           "gold_check": {"n": len(rows), "n_gold_valid": sum(1 for r in rows if r["gold_valid"]), "n_rules_v4_same_kinds": sum(1 for r in rows if r["rules_same_kinds"]),
                          "rules_differ_ids": [r["id"] for r in rows if not r["rules_same_kinds"]], "rows": rows,
                          "note": "gold は研究者が書いた期待出力で、LLM の成績ではない。規則抽出器との一致数は、限定日本語の規則が同じ種類のイベントを作る発話の数（語彙の範囲の目安）"},
           "negative_controls": neg, "all_negative_controls_detected": all(v["detected"] for v in neg.values()), "downstream": down,
           "request_size": {"system_prompt_bytes": sysb, "user_payload_bytes_mean": round(sum(r["request_bytes"] for r in rows) / len(rows) - sysb, 1),
                            "request_bytes_max": max(r["request_bytes"] for r in rows)}, "elapsed_sec": round(time.time() - t0, 1)}
    # 期待出力（gold）は評価の材料なので支援側の保存先に置かない（境界の検査が鍵名 gold を止める）。支援側にはモックの接続確認だけを置く
    B.save_support(SUP / "iprime" / "iprime2_downstream_mock.json", {"sent": 0, "downstream": down, "validation_negative_controls": neg, "request_size": out["request_size"]})
    jdump(AUD / "iprime2_spec_check.json", out)
    print("gold valid", out["gold_check"]["n_gold_valid"], "/", len(rows), "rules same kinds", out["gold_check"]["n_rules_v4_same_kinds"], "differ", out["gold_check"]["rules_differ_ids"])
    print("neg", {k: (v["detected"], v["n_applied"]) for k, v in neg.items()})
    for k, v in down["variants"].items():
        print(" ", k, v["injected_error"], "| wB", v["weights"]["B"]["PA"], v["weights"]["B"]["PB"], "| shared", v["shared"], "| next wB", v["PA_weights_B_next_turn"], "| diff", {a: b for a, b in v["differs_from_correct"].items() if b})
    print("correct==rules", down["correct_mock_equals_rules_path"], out["request_size"], "elapsed", out["elapsed_sec"])
    return out


# ==================================================================================== §5-2 R2 の準備（無送信の要求本文・終了規則・見積り）
R2_DESIGN_V4 = {
    "version": "pw-v4-r2-design-v3", "status": "未採用の実験設計案と無送信確認だけ。実行していない・実行条件と実行判断は確定していない",
    "personas": ["P_G3（境南 3班を参考にした模擬ペルソナ）", "P_G4（境南 4班を参考）"], "persona_note": "班別計画案を一人の模擬ペルソナに対応させる。重み・許容条件は原資料に無く、研究者の仮定として別に固定する",
    "methods_candidate": {"A": "等重み", "B": "発話更新（明示的な優先発話によるベイズ更新）"}, "method_note": "比較候補。主比較としての採否は未決（E を加えるかも未決）",
    "flow": ["反復ごとに、各人の初回公開発話を一度だけ生成し、A・B の両方の対話で共有する", "初案以降は、各方式が提示した案に応じて対話が分岐する", "両人の発話を一巡受け取ってから次案を提示する",
             "初案から最終案まで、各人の反応を取得する", "同じ最新の有効案への全員の明示受容で終了する。最大 10 案（候補）。4 案時点の状態を同じ対話の中で保存する"],
    "not_forced": "優先表明・訂正・譲歩・未合意を本人役へ強制しない（本人役の出力をそのまま公開発話にする）",
    "evaluation": "私的条件の充足は、独立した評価側が、保存された公開の記録と当該時点の私的条件から判定する（終了条件とは別の欄）",
    "persona_inputs": "roles.build_persona_input（自分の私的根拠・当該時点の条件・公開情報）。方式名・重み・候補順位・採点は渡さない。反復内の A・B の対話で本人役の指示文は同じ",
    "figures": {"candidate": "研究者作成の模式図（本人の理想の模式図 1 枚＋現在の公開配置図 1 枚を、本人役の各呼び出しに添える）",
                "group_originals": "班別原資料（groupN.png）の外部送信の利用条件は未確認。確認できるまでは使わない", "never": "全班併記の image.png は本人役・支援側に渡さない"},
    "max_proposals": {"candidate": 10, "checkpoint": 4}, "repetitions_candidate": 3,
}
R2_ASSUME_V4 = {"price_per_1M_usd": {"input": 2.5, "output": 10.0}, "price_basis": "R1 の計上と同じ保守的な単価（入力はすべて書き込み単価。gpt-6.2-sol・low）。実行前に単価表で再確認する",
                "text_token_rule": "consensus_pub.llm_io.estimate_input_tokens と同じ式（UTF-8 バイト数/2.5＋メッセージごとに 16）。上界はバイト数そのもの（＋余裕）",
                "output_tokens": {"P_typical": 250, "P_max": 1000, "I_typical": 450, "I_max": 1200}, "attempts_per_call_max": 2,
                "seconds_per_attempt": 7.4, "seconds_basis": "段階B の主比較 131 試行・964.6 秒（逐次）",
                "image_token_scenarios": "consensus_b.images_b.image_token_scenarios（low 固定 85／512px タイル／32px パッチ）。モデル別の式は未確認で、実測ではない"}
PERSONA_PROMPT_DRAFT = """あなたは、ある広場の配置を話し合う参加者の一人です。あなたにだけ見える「自分の希望の説明」と模式図をもとに、公開されている配置案について、自分の言葉で短く反応してください。

- 入力の own_private はあなただけの情報です。他の参加者や進行役には見えていません。伝えたいことは発話として述べてください。
- 入力の public は全員に見えている情報（広場の説明、これまでの発話、提示された案）です。
- いま示されている案（current_proposal_id）について、受け入れるなら受け入れると明示し、変えてほしい点があればそれを述べ、決められなければそう述べてください。無理に意見を変えたり、譲ったり、優先順位を付けたりする必要はありません。
- 自分の希望の説明に書かれていない数値や条件を作らないでください。
出力は次の形の JSON だけ: {"utterance": "（公開される発話。1〜3文）"}"""


def _render(scene, state, path, title, V3R, plt, slots=None):
    """本人役に見せる図の案（公開の配置か、本人だけの模式図）。置き場の印と、芝生の形の候補の輪郭は描かない（候補の位置は内部の情報として扱う）。"""
    scene_ns = EnvScene(dict(copy.deepcopy(scene.spec), slots=[]))
    state_ns = SW.State(list(state.objects.values()), [{k: v for k, v in r.items() if k != "variants"} for r in state.regions.values()])
    fig, ax = plt.subplots(1, 1, figsize=(6.0, 6.0))
    V3R.draw_env(ax, scene_ns, state_ns, title, slots=slots)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=128)
    plt.close(fig)
    from PIL import Image
    with Image.open(path) as im:
        return {"path": rel(path), "bytes": path.stat().st_size, "width_px": im.size[0], "height_px": im.size[1], "format": "PNG"}


def r2dry():
    import spatial_step2_pw_report as RP
    import spatial_step2_pw_v3_report as V3R
    from plaza_backend.consensus_b import images_b as IMGB
    from plaza_backend.consensus_pub import llm_io as LIO
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    plt = RP._plt()
    t0 = time.time()
    envs = V3.env_table()
    spec = envs["sakai_v3"][0]
    scene = EnvScene(spec)
    norm = EnvScene(envs["sakai_base"][0]).normalization()
    img_dir = PW.ROOT / "doc" / "ideal_image" / "sakaiminami"
    desc = {g: json.loads((img_dir / f"group{g[-1]}.json").read_text(encoding="utf-8")) for g in ("G3", "G4")}
    # ---- 本人だけの模式図（研究者作成。v2 の実現例＝構造化した希望から作った配置例を描く。本人役の保存先だけ）
    sb = EnvScene(envs["sakai_base"][0])
    ideal_fig = {}
    for g in ("G3", "G4"):
        real = SKP.realization(sb, f"group{g[-1]}")
        ideal_fig[g] = _render(sb, SW.State.from_json(real["state"]), PER / g / "ideal_schematic.png", f"あなた（{g}）だけに見える模式図（研究者作成の配置例。原図ではない）", V3R, plt)
    priv = {g: {"description": desc[g].get("description") or json.dumps(desc[g], ensure_ascii=False), "conditions_now": {"status": "研究者が置く仮定（未固定）。原資料に重み・許容条件はない"},
                "figure_refs": [ideal_fig[g]["path"]], "source_note": f"doc/ideal_image/sakaiminami/group{g[-1]}.json（本人役 {g} だけ）"} for g in ("G3", "G4")}
    # 無送信確認は要求本文の形と終了規則を見るためのものなので、候補生成の予算を小さくする（打ち切りあり。ここでの選択の内容は比較に使わない）
    dry_budget = {"max_candidates": 1500, "max_seconds": 30}
    settings = V3.base_settings(["G3", "G4"], norm, modes=["A", "B"], gen={"max_edits": 2, "budget": dry_budget})
    opening = [{"person": p, "utterance_id": uid, "text": t} for p, uid, t in V3.SAKAI_SCRIPT["round0"]]
    pub_figs = {}

    def figure_refs(session, person):
        out = {}
        for pr in session._proposals:
            pid = pr["proposal_id"]
            if pid not in pub_figs:
                pub_figs[pid] = _render(scene, SW.State.from_json(pr["state"]), SUP / "r2dry" / "public_figures" / f"{pid}.png", f"公開の配置 {pid}", V3R, plt)
            out[pid] = pub_figs[pid]["path"]
        return out
    # ---- 台本の反応で 3 通り（終了規則の確認）。本人役の入力と「送るとしたらこの本文」を組み立てる（送信しない）
    scripts = {"never_accept": {k: {"G3": "まだ決められません", "G4": "まだ決められません"} for k in range(1, 11)},
               "accept_at_3_and_5": {k: {"G3": "この案でいいです" if k >= 3 else "西側にも木の近くで休める場所がほしいです" if k == 1 else "まだ決められません",
                                         "G4": "この案でいいと思います" if k >= 5 else "座席を増やすことより芝生を広くすることを重視したい" if k == 1 else "まだ決められません"} for k in range(1, 11)},
               "one_never_accepts": {k: {"G3": "この案でいいです" if k >= 2 else "まだ決められません", "G4": "この案は困ります"} for k in range(1, 11)}}
    runs, req_rows, iprime_rows = {}, [], []
    s3, s4 = set(_strings(desc["G3"])), set(_strings(desc["G4"]))
    for name, sc_ in scripts.items():
        d = D4.Dialogue4(spec, settings, priv, _scripted(sc_), None, max_proposals=10, checkpoint=4, figure_refs_fn=figure_refs)
        res = d.run(opening)
        runs[name] = {"terminated": res["terminated"], "n_proposals": res["n_proposals"], "checkpoint_state": res["checkpoint_state"],
                      "final_reactions_recorded": bool((res["terminated"] or {}).get("final_reactions")),
                      "proposals": [{"k": t["k"], "proposal_id": t["proposal_id"], "ops_text": t["ops_text"], "features_after": t["features_after"]} for t in res["trace"] if t["event"] == "proposed"],
                      "reactions_by_round": [r.get("reactions_to_base") for r in d.last_record["rounds"]], "settings_check": d.last_record["settings_check"]}
        if name != "never_accept":
            continue
        scene_i, Xi, vocab = d._ctx()
        for rec in d.persona_inputs:            # 最大 10 案まで続いた場合の、本人役の各呼び出しの本文
            g, pi, k = rec["person"], rec["input"], rec["k"]
            cur = pi["public"]["current_proposal_id"]
            images = [{"label": "あなただけに見える模式図（自分の希望の配置例）", "path": PW.ROOT / ideal_fig[g]["path"], "class": "private_ideal_schematic"},
                      {"label": f"現在の公開配置（{cur}）", "path": PW.ROOT / pub_figs[cur]["path"], "class": "public_layout"}]
            req, meta = R4.build_persona_request(pi, PERSONA_PROMPT_DRAFT, images, model=None, max_completion_tokens=R2_ASSUME_V4["output_tokens"]["P_max"])
            red = R4.redact_request(req)
            jdump(PER / g / "requests" / f"persona_request_k{k:02d}.json", {"sent": False, "request": red, "images": meta})
            text_tokens = LIO.estimate_input_tokens(red)
            tb = len(json.dumps(red["messages"], ensure_ascii=False).encode("utf-8"))
            o = "G4" if g == "G3" else "G3"
            sizes = [(pub_figs[cur]["width_px"], pub_figs[cur]["height_px"]), (ideal_fig[g]["width_px"], ideal_fig[g]["height_px"])]
            req_rows.append({"k": k, "person": g, "n_images": len(meta), "image_classes": [m["class"] for m in meta], "image_bytes": [m["bytes"] for m in meta], "image_base64_chars": [m["base64_chars"] for m in meta],
                             "image_px": sizes, "text_bytes": tb, "text_tokens_estimate": text_tokens, "n_utterances_in_history": len(pi["public"]["utterances"]), "n_proposals_in_history": len(pi["public"]["proposals"]),
                             "image_tokens": {sc: sum(IMGB.image_token_scenarios(w, h)[sc] for w, h in sizes) for sc in ("low_fixed", "tile512_high", "patch32")},
                             "other_group_strings": B.scan_markers(red, sorted((s4 - s3) if g == "G3" else (s3 - s4))), "image_png_all_groups": B.scan_markers(red, ["image.png"]),
                             "group_original_png": B.scan_markers(red, ["group1.png", "group2.png", "group3.png", "group4.png"]),
                             "internal_markers": B.scan_markers(red, [TIE_PREREG, "apply_mode", "hold_renorm", "P002_0", "0.6333333333", "0.3666666667"])})
        for u in d.session._utterances:          # I′ の各呼び出しの本文（公開情報だけ）
            payload = I2.build_user_payload(u["text"], f"話者{['G3', 'G4'].index(u['person']) + 1}", u.get("base_proposal_id") or "P000", vocab,
                                            [p_["proposal_id"] for p_ in d.session._proposals if p_["proposal_id"] <= (u.get("base_proposal_id") or "P000")], [])
            rq = I2.build_request(payload)
            iprime_rows.append({"utterance_id": u["utterance_id"], "text_bytes": len(json.dumps(rq["messages"], ensure_ascii=False).encode("utf-8")), "text_tokens_estimate": LIO.estimate_input_tokens(rq)})
    # ---- 初回の公開発話を作る呼び出し（案の前。画像は本人の模式図＋公開の初期配置）
    p0 = _render(scene, scene.initial_state(), SUP / "r2dry" / "public_figures" / "P000.png", "公開の初期配置 P000", V3R, plt)
    first = {}
    for g in ("G3", "G4"):
        pi = R4.build_persona_input(g, priv[g], R4.public_scene_for_persona(spec), [], [], None, {"proposal_index": 0})
        req, meta = R4.build_persona_request(pi, PERSONA_PROMPT_DRAFT, [{"label": "あなただけに見える模式図", "path": PW.ROOT / ideal_fig[g]["path"], "class": "private_ideal_schematic"},
                                                                       {"label": "公開の初期配置（P000）", "path": PW.ROOT / p0["path"], "class": "public_layout"}])
        red = R4.redact_request(req)
        jdump(PER / g / "requests" / "persona_request_k00_opening.json", {"sent": False, "request": red, "images": meta})
        first[g] = {"text_bytes": len(json.dumps(red["messages"], ensure_ascii=False).encode("utf-8")), "text_tokens_estimate": LIO.estimate_input_tokens(red), "n_images": 2,
                    "image_tokens": {sc: IMGB.image_token_scenarios(p0["width_px"], p0["height_px"])[sc] + IMGB.image_token_scenarios(ideal_fig[g]["width_px"], ideal_fig[g]["height_px"])[sc]
                                     for sc in ("low_fixed", "tile512_high", "patch32")}}
    # ---- 見積り（別々に）: R2 の対話実験と、I′ 単独の実LLM診断
    A_ = R2_ASSUME_V4
    pr = A_["price_per_1M_usd"]
    by_k = {k: [r for r in req_rows if r["k"] == k] for k in range(1, 11)}
    i_tok = max(r["text_tokens_estimate"] for r in iprime_rows)

    def r2_estimate(K, reps=3, methods=2, image_scenario=None):
        dialogs = reps * methods
        n_first = reps * 2
        calls = {"P_first": n_first, "I_first": n_first, "P_reaction": dialogs * 2 * K, "I_reaction": dialogs * 2 * K}
        calls["total"] = sum(calls.values())
        img = (lambda r: r["image_tokens"][image_scenario]) if image_scenario else (lambda r: 0)
        in_P = sum(first[g]["text_tokens_estimate"] + (first[g]["image_tokens"][image_scenario] if image_scenario else 0) for g in ("G3", "G4")) * reps
        for k in range(1, K + 1):
            in_P += dialogs * sum(r["text_tokens_estimate"] + img(r) for r in by_k[k])
        nI = calls["I_first"] + calls["I_reaction"]
        in_I = nI * i_tok
        nP = calls["P_first"] + calls["P_reaction"]
        out_typ = nP * A_["output_tokens"]["P_typical"] + nI * A_["output_tokens"]["I_typical"]
        out_max = nP * A_["output_tokens"]["P_max"] + nI * A_["output_tokens"]["I_max"]
        typ = (in_P + in_I) * pr["input"] / 1e6 + out_typ * pr["output"] / 1e6
        worst = A_["attempts_per_call_max"] * ((in_P + in_I) * pr["input"] / 1e6 + out_max * pr["output"] / 1e6)
        return {"K": K, "repetitions": reps, "methods": methods, "dialogues": dialogs, "logical_calls": calls, "max_attempts": calls["total"] * A_["attempts_per_call_max"],
                "input_tokens": {"P": in_P, "I": in_I}, "output_tokens": {"typical": out_typ, "max_all_attempts": out_max * A_["attempts_per_call_max"]},
                "cost_usd": {"typical": round(typ, 2), "all_attempts_max_output": round(worst, 2)},
                "minutes_sequential": {"typical": round(calls["total"] * A_["seconds_per_attempt"] / 60, 1), "all_attempts": round(calls["total"] * A_["attempts_per_call_max"] * A_["seconds_per_attempt"] / 60, 1)}}
    est_r2 = {lab: {f"K{K}": r2_estimate(K, image_scenario=sc) for K in (4, 10)} for lab, sc in (("text_only", None), ("two_images_low", "low_fixed"), ("two_images_tile512", "tile512_high"), ("two_images_patch32", "patch32"))}
    n_eval = len(IPRIME_EVAL_DRAFT)
    ip_calls = n_eval * 3 + 40
    ip_in = ip_calls * i_tok
    est_ip = {"purpose": "I′ 新版（範囲・向き・数量・反応・復元・未確定の欄）の抽出が、固定した期待出力とどこまで一致するか、誤りが記録・重み・選択へどう伝わるかの診断。本人役・人での有効性は見ない",
              "targets": {"new_schema_examples": n_eval, "repetitions": 3, "r1_new_utterances_regression_once": 40, "note": "評価例は草案（未固定）。実行前に見直して固定する。R1 の 40 発話は新しい期待出力へ書き直す必要がある（未作成）"},
              "model_candidate": "gpt-6.2-sol・low・テキスト（R1 と同じ。候補）", "settings": {"max_completion_tokens": A_["output_tokens"]["I_max"], "response_format": "json_object", "images": "なし"},
              "logical_calls": ip_calls, "max_attempts": ip_calls * A_["attempts_per_call_max"], "input_tokens_per_call_estimate": i_tok,
              "cost_usd": {"typical": round(ip_in * pr["input"] / 1e6 + ip_calls * A_["output_tokens"]["I_typical"] * pr["output"] / 1e6, 2),
                           "all_attempts_max_output": round(A_["attempts_per_call_max"] * (ip_in * pr["input"] / 1e6 + ip_calls * A_["output_tokens"]["I_max"] * pr["output"] / 1e6), 2)},
              "stop_limit_candidate_usd": 6.0, "minutes_sequential": {"typical": round(ip_calls * A_["seconds_per_attempt"] / 60, 1), "all_attempts": round(ip_calls * 2 * A_["seconds_per_attempt"] / 60, 1)},
              "decisions_before_run": ["評価例・期待出力・採点規則（種類・項目・範囲・向き・数量・持続性ごとの一致）の固定", "R1 の新規 40 発話を新しい形式の期待出力へ書き直すか", "モデルと推論の設定", "停止上限と台帳の起点",
                                       "検証で止まった出力の扱い（再試行するか、確認待ちとして数えるか）"]}
    audit = {"sent": 0, "transport": "なし（要求本文の組み立てと検査だけ。送信関数を呼んでいない）", "n_persona_requests_built": len(req_rows) + 2, "n_iprime_requests_built": len(iprime_rows),
             "images_per_persona_call": sorted({r["n_images"] for r in req_rows}), "image_classes": sorted({c for r in req_rows for c in r["image_classes"]}),
             "other_group_strings_in_persona_requests": sum(1 for r in req_rows if r["other_group_strings"]), "image_png_all_groups_referenced": sum(1 for r in req_rows if r["image_png_all_groups"]),
             "group_original_png_referenced": sum(1 for r in req_rows if r["group_original_png"]), "internal_markers_in_persona_requests": sum(1 for r in req_rows if r["internal_markers"]),
             "history_growth_text_tokens": {k: max(r["text_tokens_estimate"] for r in by_k[k]) for k in (1, 4, 10)},
             "n_utterances_in_history": {k: max(r["n_utterances_in_history"] for r in by_k[k]) for k in (1, 4, 10)},
             "figures": {"ideal_schematic": ideal_fig, "public_P000": p0, "public_examples": {k: pub_figs[k] for k in sorted(pub_figs)[:3]}},
             "figure_policy": "履歴の案は文章（変更点と公開の数量）で渡し、図は現在の案の 1 枚だけにする（図を毎回全て添えない）"}
    audit["pass"] = (audit["other_group_strings_in_persona_requests"] == 0 and audit["image_png_all_groups_referenced"] == 0 and audit["group_original_png_referenced"] == 0
                     and audit["internal_markers_in_persona_requests"] == 0 and audit["images_per_persona_call"] == [2])
    est_r2_meta = {"purpose": "本人役の自然な発話と反応のもとで、等重み A と発話更新 B の提示案・受容・終了までの経過を記述する（小規模。方式の優劣の検定ではない）",
                   "targets": "2 ペルソナ × 反復 3（候補）× 方式 2 ＝ 6 対話。反復ごとに初回公開発話を共有", "model_candidate": "gpt-6.2-sol・low（本人役は画像入力あり、I′ はテキスト。候補）",
                   "stop_limit_candidate_usd": {"K4": 8.0, "K10": 20.0, "note": "未採用の案。$30 未満だが、研究条件が未決なので実行判断は今回しない"},
                   "decisions_before_run": ["主比較の方式（A・B。E を入れるか）と最大案数（4 か 10 か）", "本人役の私的条件（重み・許容条件の仮定）の固定", "図の利用条件（模式図だけで行うか）と画像の解像度・detail",
                                            "評価側の判定規則・分母・終了規則の事前固定", "I′ 新版の診断結果を見てから R2 に進むか", "反復数と乱数・温度の扱い", "停止上限・台帳の起点・再試行の規則"]}
    out = {"design": R2_DESIGN_V4, "assumptions": A_, "persona_prompt_draft": PERSONA_PROMPT_DRAFT, "no_send_audit": audit, "termination_dry_run": runs,
           "dry_run_generation_budget": dict(dry_budget, note="形式の確認用に小さくした。打ち切りがあるので、ここでの選択の内容は比較・主張に使わない。方式は R2 の候補の A・B だけ"),
           "persona_request_rows": req_rows, "opening_request": first, "iprime_request_tokens": {"max": i_tok, "mean": round(sum(r["text_tokens_estimate"] for r in iprime_rows) / len(iprime_rows), 1)},
           "estimates": {"R2_dialogue_experiment": dict(est_r2_meta, by_condition=est_r2), "Iprime_only_diagnosis": est_ip},
           "v3_estimate_note": "v3 の見積りは入力長を仮定（本人の説明 1,200・公開環境 2,200 トークンなど）で置いた。今回は、実際に組み立てた要求本文のバイト数から換算した（トークンの実測ではない）",
           "elapsed_sec": round(time.time() - t0, 1)}
    jdump(AUD / "r2_dry_run_v4.json", out)
    print(json.dumps({"audit": {k: v for k, v in audit.items() if k not in ("figures",)}, "runs": {k: {kk: v[kk] for kk in ("terminated", "n_proposals", "final_reactions_recorded")} | {"checkpoint": (v["checkpoint_state"] or {}).get("proposal_id")} for k, v in runs.items()},
                      "est_r2": {lab: {k: {"calls": v["logical_calls"]["total"], "attempts": v["max_attempts"], "cost": v["cost_usd"], "min": v["minutes_sequential"]} for k, v in e.items()} for lab, e in est_r2.items()},
                      "est_ip": {k: est_ip[k] for k in ("logical_calls", "max_attempts", "cost_usd", "minutes_sequential", "input_tokens_per_call_estimate")}, "first": first}, ensure_ascii=False, indent=1))
    return out


# ==================================================================================== main（各節は下に足す）
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["tie", "prereg", "priority", "local", "iprime", "r2dry", "all"])
    a = ap.parse_args()
    if a.cmd in ("tie", "all"):
        tie()
    if a.cmd in ("prereg",):
        prereg()
    if a.cmd in ("priority", "all"):
        priority()
    if a.cmd in ("local", "all"):
        local()
    if a.cmd in ("iprime", "all"):
        iprime()
    if a.cmd in ("r2dry", "all"):
        r2dry()


if __name__ == "__main__":
    main()
