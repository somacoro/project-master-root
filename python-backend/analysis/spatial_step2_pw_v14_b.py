"""pw-dev-v14（解釈・I′・尺度・適用）。枠組み（run・progress・保存）は spatial_step2_pw_v14.py と同じ。

  k3_meaning … V14-3: 希望の意味・取得経路・達成条件の修正（interpret14・records14・pipeline14）
  k4_iprime  … V14-4: I′ 新版（iprime14）と重み更新（模擬応答）
  k5_scale   … V14-5: 重み・尺度・未達数・配置選択の診断
  k6_apply   … V14-6: 編集の検証・適用・提示・配置図の一致
"""
import argparse
import copy
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v14 as K  # noqa: E402

sys.argv = _ARGV
V, H, HB = K.V, K.H, K.HB
SW, CA, B, G13, P13, R13 = K.SW, K.CA, K.B, K.G13, K.P13, K.R13
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as M13  # noqa: E402
from plaza_backend.consensus_w13 import pipeline13 as PL13  # noqa: E402
from plaza_backend.consensus_w14 import apply14 as A14  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14 import interpret14 as I14  # noqa: E402
from plaza_backend.consensus_w14 import pipeline14 as PL14  # noqa: E402
from plaza_backend.consensus_w14 import records14 as RC14  # noqa: E402

FILES = (K.__file__, __file__)
IMPL = "python-backend/plaza_backend/consensus_w14/"
W, CMP, ACC, lab, NONE, mk = H.W, H.CMP, H.ACC, H.lab, H.NONE, H.mk
INT12 = C12.profile("int12_base")["rules"]


def Unit(name, **kw):
    return K.Unit(name, files=FILES, **kw)


def run_dialogue14(script, persons, profile="E13_base", rules=None, rules13=None, rules14=None, max_proposals=4, modes=("A", "B", "E"), proposals=None, cs_extra=None, select_rounds=None, row_hook=None, cand_log=None, v13=False):
    """H.run_dialogue と同じ組み立てで、pipeline14（v13=True なら pipeline13）を通す。"""
    spec, meta, cfg = H.env_cfg(persons, profile, max_proposals, None)
    env = EN13.PublicEnv13(spec, cfg, name=profile)
    spec_cs = None
    if cs_extra is not None:
        spec_cs, _ = R13.build_env13(H.R.env()["spec"], profile, cs_extra)
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script)}
    log = {} if cand_log is None else cand_log
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS1" if cs_extra is not None else "CS0", spec_cs, EN13.provider13(log=log))])
    inp = R4.build_support_input4(spec, utts, proposals or (), (), cfg, None, None)
    kw = dict(rules=rules or INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=list(modes), rules13=rules13,
              select_rounds=select_rounds, row_hook=row_hook)
    rec = PL13.run_support13(inp, **kw) if v13 else PL14.run_support14(inp, rules14=rules14, **kw)
    return rec, log, spec, env


def ctx(persons=("Z",)):
    spec, meta, cfg = H.env_cfg(list(persons), "E13_base", 1)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    cx = env.context(None, cfg, [])
    return spec, cx


def interp_both(text, items, spec, cx, rules13=None, rules14=None, base_id="P000", states=None):
    utt = {"utterance_id": "u", "person": "Z", "text": text, "base_proposal_id": base_id}
    bv = I13.BaseValues(spec, cx["X"].geo, states or {pid: p["state"] for pid, p in cx["props"].items()})
    r13 = I13.interpret13({"evidence": copy.deepcopy(items or [])}, utt, cx["X"], cx["vocab"], cx["order"], rules=INT12, scene_spec=spec, rules13=rules13, base_values=bv)
    r14 = I14.interpret14({"evidence": copy.deepcopy(items or [])}, utt, cx["X"], cx["vocab"], cx["order"], rules=INT12, scene_spec=spec, rules13=rules13, base_values=bv, rules14=rules14)
    return r13, r14


def ev_brief(evs):
    out = []
    for e in evs:
        t = e.get("target") or {}
        out.append({"kind": e.get("kind"), "item": t.get("item") if isinstance(t, dict) else None, "scope": ((t.get("scope") or {}).get("label") if isinstance(t, dict) and isinstance(t.get("scope"), dict) else None),
                    "direction": e.get("direction"), "level": e.get("level"), "acquired_by": e.get("acquired_by"), "rule": e.get("rule"), "span": e.get("span"), "reason": e.get("reason"),
                    "negation_class14": e.get("negation_class14"), "level_origin14": e.get("level_origin14"), "kind_original14": e.get("kind_original14"), "comparison": e.get("comparison")})
    return out


def kinds(evs, kind, item=None):
    return [e for e in ev_brief(evs) if e["kind"] == kind and (item is None or e["item"] == item)]


def last_round_records(rec, person):
    return rec["rounds"][-1].get("records_after", {}).get(person, {})


def exp_of(rec, person, typ):
    """対話の終わりの記録の一覧（records_export）から種類 typ の行。v14 は最低水準の由来と記録だけの種類を含む。"""
    return [r for r in (rec.get("records_export") or {}).get(person, []) if r["type"] == typ]


def level_strings(d):
    """records_after の最低水準の要約（'item|scope:bound>=v:status'）→ (item, 範囲のラベル, status)。"""
    out = []
    for x in d.get("levels") or []:
        key, bv, st = x.rsplit(":", 2)
        item, sk = key.split("|", 1)
        out.append((item, sk.split(":", 1)[1] if ":" in sk else None, st))
    return sorted(set(out), key=str)


# ==================================================================================== V14-3: 意味・取得経路・達成条件
STAGE_CASES = [
    ("link_structured", "中央とつながるステージがほしいです。", [W("stage_center_link", "中央とつながるステージがほしい")], {"wish": ["stage_center_link"], "not": ["stage_count"]}),
    ("link_fulltext_only", "中央とつながるステージがほしいです。", None, {"wish": ["stage_center_link"], "not": ["stage_count"]}),
    ("place_structured", "中央にステージを置きたいです。", [W("stage_count", "中央にステージを置きたい", lab("中央"))], {"wish": ["stage_count"], "not": ["stage_center_link"]}),
    ("place_fulltext_only", "中央にステージを置きたいです。", None, {"wish": ["stage_count"], "not": ["stage_center_link"]}),
    ("both_structured", "中央にステージを置いて、広場とつながるようにしたいです。", [W("stage_count", "中央にステージを置いて", lab("中央")), W("stage_center_link", "広場とつながるようにしたい")], {"wish": ["stage_count", "stage_center_link"], "not": []}),
    ("both_fulltext_only", "中央にステージを置いて、広場とつながるようにしたいです。", None, {"wish": ["stage_count", "stage_center_link"], "not": []}),
]
NEG_CASES = [
    ("not_requested", "木は増やさなくていいです。", {"max_level": False, "kind": "not_requested14"}),
    ("conditional_not_needed", "席を削ってまで新しい木を増やさなくていいです。", {"max_level": False, "kind": "held_interpretation"}),
    ("sufficiency", "今の木の本数で十分です。", {"max_level": False, "kind": "sufficiency"}),
    ("prohibit_add", "木を植えないでほしいです。", {"max_level": True, "kind": "max_level13", "source_has": "prohibit_add"}),
    ("absence_roof", "屋根はいらないです。", {"max_level": True, "kind": "max_level13"}),
    ("remove_request_tree", "あの木を撤去してほしいです。", {"max_level": False, "kind": "held13"}),
    ("remove_request_roof", "屋根を撤去してほしいです。", {"max_level": False, "kind": "held13"}),
    ("same_utterance_independent", "中央に広い芝生がほしいです。席を削ってまで新しい木を増やさなくていいです。", {"max_level": False, "kind": "held_interpretation", "keep_item": "lawn_area"}),
]
# 結果を見た後の試験入力の訂正（posthoc_additions_v14.json）: 同じ発話の独立した希望は構造化出力（①）で与える（旧 4 項目の芝生には全文の規則がない）
NEG_ITEMS = {"same_utterance_independent": [W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]}


def cmd_k3_meaning(a):
    with Unit("V14-3_meaning", impl_files=(IMPL + "interpret14.py", IMPL + "records14.py", IMPL + "apply14.py", IMPL + "pipeline14.py", "python-backend/analysis/spatial_step2_pw_v14_gen.py", "python-backend/analysis/spatial_step2_pw_v14_b.py"),
              implemented="interpret14（ステージの関係・含まれる全文の根拠の除去・保留と重なる読み・否定の区別・撤去の依頼・最低水準の由来）、records14、pipeline14（gen14 の機械的な置き換え）") as u:
        t0 = time.time()
        spec, cx = ctx()
        crit, out = {}, {}
        # (a) v13 H2-3 の 18 例の回帰（差の一覧）
        reg = []
        for cid, text, items, exp in H.MEANING_CASES:
            r13, r14 = interp_both(text, items, spec, cx)
            b13, b14 = ev_brief(r13["events"]), ev_brief(r14["events"])
            strip = lambda L: sorted(json.dumps({k: v for k, v in e.items() if k not in ("negation_class14", "level_origin14", "kind_original14")}, ensure_ascii=False, sort_keys=True, default=str) for e in L)  # noqa: E731
            same = strip(b13) == strip(b14)
            reg.append({"case": cid, "text": text, "same_as_v13": same, "v13": b13 if not same else None, "v14": b14 if not same else None, "v14_tags": [(e["kind"], e["negation_class14"], e["level_origin14"]) for e in b14 if e["negation_class14"] or e["level_origin14"]]})
        out["regression_meaning18"] = reg
        exp_diff = {"T2", "T2b"}                                   # 追加禁止の上限の出所（値は基準案 0 で同じ）
        changed = sorted(r["case"] for r in reg if not r["same_as_v13"])
        out["regression_changed_cases"] = changed
        crit["v13 の 18 例で、interpret14 の差は期待した例（T2・T2b の上限の出所）だけ"] = set(changed) <= exp_diff
        # (b) ステージ
        st_rows = []
        for name, text, items, exp in STAGE_CASES:
            r13, r14 = interp_both(text, items, spec, cx)
            w13 = sorted({e["item"] for e in kinds(r13["events"], "wish") if e["item"] in ("stage_count", "stage_center_link")})
            w14 = sorted({e["item"] for e in kinds(r14["events"], "wish") if e["item"] in ("stage_count", "stage_center_link")})
            l14 = sorted({(e["item"], e["scope"]) for e in kinds(r14["events"], "level_goal") if e["item"] in ("stage_count", "stage_center_link")})
            ok = set(exp["wish"]) <= set(w14) and not (set(exp["not"]) & set(w14))
            st_rows.append({"case": name, "text": text, "route": "①構造化（模擬）" if items else "③全文の規則だけ", "v13_wish_items": w13, "v14_wish_items": w14, "v14_levels": l14, "expected": exp, "ok": ok,
                            "v14_log": r14["added"]["v14"]["stage_relation"] + r14["added"]["v14"]["contained_dedup"]})
        out["stage_cases"] = st_rows
        crit["ステージ: 『中央とつながる』は接続だけ、『中央に置く』は設置場所だけ、二つの意味を別々に述べた時は両方（6 例）"] = all(r["ok"] for r in st_rows)
        # 統合経路: v13 の stage × イベント（明示継続）で、重み・比較・最低水準・未達数
        pair = H.PAIRS[4]
        integ = {}
        for tag, v13flag in (("v13", True), ("v14", False)):
            rec, log, _, _ = run_dialogue14(H.pair_script(pair, "explicit_persistent"), ["Z"], max_proposals=2, rules13={"existence_level": True}, v13=v13flag)
            br = [H.brief_round(rr) for rr in rec["rounds"]]
            ra = last_round_records(rec, "Z")
            integ[tag] = {"B_weights_r1": (br[1]["modes"].get("B") or {}).get("weights"), "B_unmet_r1": (br[1]["modes"].get("B") or {}).get("unmet"), "B_ops_r1": (br[1]["modes"].get("B") or {}).get("ops"),
                          "B_ops_r0": (br[0]["modes"].get("B") or {}).get("ops"), "B_unmet_r0": (br[0]["modes"].get("B") or {}).get("unmet"),
                          "wishes": {k: w["status"] for k, w in ra.get("wishes", {}).items()}, "comparisons": ra.get("comparisons"), "levels": [x for x in (ra.get("levels") or []) if "stage" in json.dumps(x, ensure_ascii=False)],
                          "conditions_r0": [c for c in ((br[0]["modes"].get("B") or {}).get("conditions") or []) if "stage" in json.dumps(c, ensure_ascii=False)][:6]}
        out["stage_integrated"] = integ
        w14r1 = (integ["v14"]["B_weights_r1"] or {}).get("Z") or {}
        crit["ステージ（統合経路）: v14 の B の重み項目に stage_count がなく、最低水準・条件にも stage_count@中央 がない"] = "stage_count" not in w14r1 and not any("stage_count" in json.dumps(x, ensure_ascii=False) for x in integ["v14"]["levels"] + integ["v14"]["conditions_r0"])
        # (c) 条件付きの否定・否定の区別
        neg = []
        for name, text, exp in NEG_CASES:
            r13, r14 = interp_both(text, NEG_ITEMS.get(name), spec, cx)
            m13 = kinds(r13["events"], "max_level13")
            m14 = kinds(r14["events"], "max_level13")
            got_kind = [e["kind"] for e in ev_brief(r14["events"])]
            ok = bool(m14) == exp["max_level"] and exp["kind"] in got_kind
            if ok and exp.get("source_has"):
                ok = any(exp["source_has"] in str((e["level"] or {}).get("source")) for e in m14)
            if ok and exp.get("keep_item"):
                ok = any(e["item"] == exp["keep_item"] for e in kinds(r14["events"], "wish"))
            neg.append({"case": name, "text": text, "v13_max_levels": [(e["item"], (e["level"] or {}).get("value")) for e in m13], "v14_max_levels": [(e["item"], (e["level"] or {}).get("value"), (e["level"] or {}).get("source")) for e in m14],
                        "v13_kinds": [e["kind"] for e in ev_brief(r13["events"])], "v14_kinds": got_kind, "v14_log": {k: v for k, v in r14["added"]["v14"].items() if v}, "expected": exp, "ok": ok})
        out["negation_cases"] = neg
        crit["否定の区別 8 例（要求しない・条件付き・十分・追加禁止・存在を望まない・撤去の依頼・同じ発話の独立した希望）が事前の仕様どおり"] = all(r["ok"] for r in neg)
        # 統合経路: 席と新植の間接比較（v13 では保留と新植 0 本以下の上限が併存し、未達 1）
        pair2 = H.PAIRS[1]
        ind = {}
        for tag, v13flag in (("v13", True), ("v14", False)):
            rec, log, _, _ = run_dialogue14(H.pair_script(pair2, "indirect"), ["Z"], max_proposals=2, rules13={"existence_level": False}, v13=v13flag)
            br = [H.brief_round(rr) for rr in rec["rounds"]]
            ra = last_round_records(rec, "Z")
            ind[tag] = {"B_r1": {k: (br[1]["modes"].get("B") or {}).get(k) for k in ("ops", "weights", "unmet", "decided_by")}, "lists_count_last": ra.get("lists"),
                        "max_levels13": exp_of(rec, "Z", "max_levels13") if not v13flag else (ra.get("lists") or {}).get("max_levels13"),
                        "held": exp_of(rec, "Z", "held_interpretations") if not v13flag else (ra.get("lists") or {}).get("held_interpretations"),
                        "held_alias14": exp_of(rec, "Z", "held_alias14") if not v13flag else None, "op_priorities": exp_of(rec, "Z", "op_priority")}
        out["indirect_integrated"] = ind
        crit["間接比較（統合経路）: v14 では保留だけが残り、新植の上限・操作優先がなく、選択案の未達が 0"] = not [x for x in (ind["v14"]["max_levels13"] or []) if x.get("status") == "active"] and not ind["v14"]["op_priorities"] and ((ind["v14"]["B_r1"]["unmet"] or {}).get("used") == 0)
        # (d) 存在の最低水準: v13 の exist=0 の 35 件（5 対 × 7 変化）の初巡の発話を、両版の解釈で
        ex = []
        for pi, pr in enumerate(H.PAIRS):
            for v in H.VARIANTS:
                scr = H.pair_script(pr, v)
                text, items = scr[0][2], scr[0][3]
                r13, r14 = interp_both(text, items, spec, cx, rules13={"existence_level": False})
                l13 = [(e["item"], e["rule"], (e["level"] or {}).get("source")) for e in kinds(r13["events"], "level_goal")]
                l14 = [(e["item"], e["rule"], (e["level"] or {}).get("source")) for e in kinds(r14["events"], "level_goal")]
                ex.append({"pair": f"{pr[0]}|{pr[1]}", "variant": v, "v13_levels": l13, "v14_levels": l14, "v14_dropped": r14["added"]["v14"]["existence_dropped"]})
        n13 = sum(1 for x in ex if any(s == "existence_default" for _, _, s in x["v13_levels"]))
        n14 = sum(1 for x in ex if any(s == "existence_default" for _, _, s in x["v14_levels"]))
        causes = sorted({(i, r) for x in ex for i, r, s in x["v13_levels"] if s == "existence_default"})
        out["existence_level"] = {"cases": ex, "n_v13_with_existence_default": n13, "n_v14_with_existence_default": n14, "v13_causes_item_rule": causes,
                                  "note": "初巡の発話の解釈だけ（統合経路の 35 対話の再実行ではない）。v13 の rules13.existence_level は interpret13 の events13 だけに効き、interpret12 の object_events（planted_trees・social_spots の + の希望）は existence_default の最低水準を作っていた"}
        crit["存在の最低水準を外す設定で、v14 は existence_default を両経路とも落とす（v13 で残った原因を特定）"] = n14 == 0 and n13 > 0
        # 数量を明示した最低条件は残る
        r13q, r14q = interp_both("木を3本植えたいです。", [W("planted_trees", "木を3本植えたい", q={"value": 3, "unit": "本", "mode": "total"})], spec, cx, rules13={"existence_level": False})
        crit["存在の最低水準を外しても、数量を明示した最低条件（木を 3 本）は残る"] = any((e["level"] or {}).get("value") == 3 and e["level_origin14"] == "quantity" for e in kinds(r14q["events"], "level_goal"))
        # H2-7 の CS0_noexist（v14・追従、B だけ）
        props = V.load(K.RUN13 / "h2/compare/_history_proposals.json")
        cap = {}
        rec, log, _, _ = run_dialogue14(HB.DEV_SCRIPT, ["X", "Y"], max_proposals=4, modes=("B",), proposals=props, rules13={"existence_level": False}, row_hook=HB._rowcap(cap))
        lv_all = [{"person": q, "item": x["item"], "scope_key": x["scope_key"], "source": x.get("source"), "value": x["value"], "status": x["status"], "base_proposal_id": x["base_proposal_id"]} for q in ("X", "Y") for x in exp_of(rec, q, "level")]
        lv = [{"round": rr["round"], "levels_summary": {q: (rr.get("records_after") or {}).get(q, {}).get("levels") for q in ("X", "Y")}, "chosen_ops": (H.brief_round(rr)["modes"].get("B") or {}).get("ops"),
               "unmet": (H.brief_round(rr)["modes"].get("B") or {}).get("unmet")} for rr in rec["rounds"][:3]]
        saved = V.load(K.RUN13 / "h2/compare/h7_controlled_eval.rerun1.json")["results"].get("evaluation_change")
        out["h7_noexist_v14"] = {"rounds": lv, "levels_all": lv_all, "v13_saved_evaluation_change": saved}
        exist_left = [x for x in lv_all if x["source"] == "existence_default"]
        crit["H2-7 の存在の最低水準なし（v14）で、巡 0〜2 の条件に existence_default の最低水準が残らない"] = not exist_left
        # (e) 撤回・十分性・持続性
        scr = [("round0", "Z", "屋根の下で座りたいです。西側に新しく木を植えたいです。南側にも新しく木を植えたいです。中央に広い芝生がほしいです。",
                [W("covered_seats", "屋根の下で座りたい"), W("planted_trees", "西側に新しく木を植えたい", lab("西")), W("planted_trees", "南側にも新しく木を植えたい", lab("南")), W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]),
               ("round1", "Z", "今後も芝生より屋根の下の席を優先してほしいです。", [CMP("covered_seats", "lawn_area", "今後も芝生より屋根の下の席を優先してほしい")]),
               ("round2", "Z", "屋根の下の席の希望は取り下げます。西側の木の希望も取り下げます。", [W("covered_seats", "屋根の下の席の希望は取り下げます", t="withdrawal"), W("planted_trees", "西側の木の希望も取り下げます", lab("西"), t="withdrawal")]),
               ("round3", "Z", "この案を見ました。", [])]
        rec, log, _, _ = run_dialogue14(scr, ["Z"], max_proposals=4, rules=dict(INT12, withdraw_cascade=True), rules13={"existence_level": True})
        ra = [rr.get("records_after", {}).get("Z", {}) for rr in rec["rounds"]]
        br = [H.brief_round(rr) for rr in rec["rounds"]]
        lv_items = level_strings
        wd = {"wishes_r3": {k: w["status"] for k, w in ra[3].get("wishes", {}).items()}, "levels_r1": lv_items(ra[1]), "levels_r3": lv_items(ra[3]), "B_weights": [(b["modes"].get("B") or {}).get("weights") for b in br],
              "conditions_r3": [c for c in ((br[3]["modes"].get("B") or {}).get("conditions") or [])][:10]}
        out["withdrawal_integrated"] = wd
        ws = wd["wishes_r3"]
        crit["撤回（統合経路）: 屋根の下の席と西の新植は撤回、南の新植・芝生は残る（範囲ごと）"] = any(v == "withdrawn" for k, v in ws.items() if k.startswith("covered_seats")) and any(v == "withdrawn" for k, v in ws.items() if k.startswith("planted_trees") and "西" in k) \
            and any(v == "active" for k, v in ws.items() if k.startswith("planted_trees") and "南" in k) and any(v == "active" for k, v in ws.items() if k.startswith("lawn_area"))
        L3 = wd["levels_r3"]
        crit["撤回（統合経路）: 撤回した希望から派生した最低水準（屋根の下の席・西の新植）は有効でなくなり、南の新植の最低水準は有効のまま"] = (
            not any(i == "covered_seats" and st == "active" for i, l, st in L3) and not any(i == "planted_trees" and l == "西" and st == "active" for i, l, st in L3)
            and any(i == "planted_trees" and l == "南" and st == "active" for i, l, st in L3) and any(i == "covered_seats" and st == "active" for i, l, st in wd["levels_r1"]))
        wb3 = ((wd["B_weights"][3] or {}).get("Z") or {})
        crit["撤回（統合経路）: 撤回後の B の重みに屋根の下の席がない（比較が失効）"] = "covered_seats" not in wb3 and "covered_seats" in (((wd["B_weights"][1] or {}).get("Z")) or {})
        # 受容だけから十分性を作らない、不満・再要求で重みを上げない、最低条件の充足で便益を 0 にしない
        r13a, r14a = interp_both("この案でよいです。", ACC, spec, cx)
        crit["受容だけから十分性を作らない"] = not kinds(r14a["events"], "sufficiency")
        scr2 = [("round0", "Z", "座れる場所を増やしてほしいです。中央に広い芝生がほしいです。", [W("seats", "座れる場所を増やしてほしい"), W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]),
                ("round1", "Z", "もっと座れる場所を増やしてほしいです。", [W("seats", "もっと座れる場所を増やしてほしい")]),
                ("round2", "Z", "まだ席が足りないです。もっと増やしてほしいです。", [W("seats", "もっと増やしてほしい")]), ("round3", "Z", "この案を見ました。", [])]
        rec2, _, _, _ = run_dialogue14(scr2, ["Z"], max_proposals=4)
        wB = [((H.brief_round(rr)["modes"].get("B") or {}).get("weights") or {}).get("Z") for rr in rec2["rounds"]]
        out["repeat_requests_weights_B"] = wB
        crit["再要求・不満の反復で B の重みが変わらない（比較証拠だけが重みを動かす）"] = all(w == wB[0] for w in wB if w is not None) and wB[0] is not None
        sc = G13.Scene13(spec)
        ev = M13.Evaluator13(None, sc, None, scopes=V.fixed_scopes(), strict_env=False)
        s_vals = [ev.s_of(v, "planted_trees") for v in (0, 1, 2, 3, 4)]
        out["utility_beyond_min_level"] = {"planted_trees_s_of_0_to_4": s_vals, "note": "最低水準 1 本を満たした後も、尺度の上限（3 本）まで満足度は増える。上限を超えると頭打ち"}
        crit["最低条件（1 本）を満たした後も、尺度の上限まで満足度が増える（便益を 0 にしない）"] = s_vals[1] < s_vals[2] < s_vals[3] and s_vals[3] == s_vals[4]
        # 十分性: 同じ人物・項目・範囲・測定量
        st1 = V.step(sc, sc.initial_state(), [V.add("PT_004", "tree")])
        r13s, r14s = interp_both("今の木の本数で十分です。", None, spec, cx, base_id="P001", states={"P001": st1.to_json()})
        sfe = kinds(r14s["events"], "sufficiency")
        meas = EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))
        crit["十分性の基準量が、採点・独立評価と同じ測定の値（新植 1 本）"] = bool(sfe) and next(e for e in r14s["events"] if e.get("kind") == "sufficiency")["base_value"] == meas.value(st1, "planted_trees") == 1.0
        # 名指しの対象の消失
        st_ = RC14.RecordStore14(["Z"])
        st_.moves_active = lambda base_id: [{"target": {"object_id": "bench#9"}, "move": {"resolution": {"unique": True}}}]
        crit["名指しの対象が基準案にない時、名指しから外して target_missing14 に記録"] = st_.named_targets("P001", sc.initial_state()) == [] and bool(st_.p["Z"].lists["target_missing14"])
        res = K.head("V14-3", "artificial と integration（模擬の構造化出力・全文の規則）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                     note="人工の発話と模擬の構造化出力（実LLM の抽出ではない）。期待は原発話と prereg_v14.json の仕様から決めた。v13 の原出力は変えていない")
        u.save("meaning/k3_meaning.json", res)
        u.criteria = crit
        u.findings = [f"v13 の 18 例で差のあった例: {changed}", f"存在の最低水準: v13 は 35 件中 {n13} 件で existence_default が残る（原因 {causes}）→ v14 は {n14} 件",
                      f"ステージ（統合）v13 の B の重み {integ['v13']['B_weights_r1']} → v14 {integ['v14']['B_weights_r1']}", f"間接比較（統合）v13 {ind['v13']['B_r1']} → v14 {ind['v14']['B_r1']}"]
        u.unverified = ["実LLM の構造化出力での意味の取得（模擬の出力だけ）", "条件付きの希望の対象 ID の消失は named_targets の単体の確認まで（統合経路の対話での確認はしていない）"]
    K.show(crit)


# ==================================================================================== V14-4: I′ 新版と重み更新（模擬応答）
from plaza_backend.consensus_w14 import iprime14 as IP14  # noqa: E402

PAIRS14 = H.PAIRS + [("covered_seats", "planted_trees", "屋根の下の席", "新しい木", "屋根の下で座れる場所がほしいです。", "西側に新しく木を植えたいです。", NONE, lab("西")),
                     ("stage_center_link", "surf_paved", "ステージ", "舗装の広場", "中央とつながるステージがほしいです。", "中央を舗装した広場にしたいです。", NONE, lab("中央"))]
VARIANTS14 = ["explicit_persistent", "reversed", "this_turn", "unknown_persistence", "indirect", "no_priority", "correction", "withdrawal"]
# 事前の仕様から決めた期待（B の格子・比較 1 件の期待重み。比較の巡＝1、新しい選好証拠のない次の巡＝2）
EXPECT14 = {"explicit_persistent": ("a", "a"), "reversed": ("b", "b"), "this_turn": ("a", "eq"), "unknown_persistence": ("a", "eq"), "indirect": ("eq", "eq"), "no_priority": ("eq", "eq"), "correction": ("a", "b"),
            "withdrawal": ("a", None)}                                   # 撤回: 比較の巡は a、次の巡で b の希望を取り下げると b は重みの項目から外れる（比較は脇に置かれる）。結果を見る前に決めた


def pair_script14(pair, variant):
    a, b, wa, wb, ua, ub, sa, sb = pair
    if variant == "correction":
        scr = H.pair_script(pair, "explicit_persistent")
        t = f"やっぱり今後は{wa}より{wb}を優先してほしいです。"
        it = CMP(b, a, t.replace("です。", ""), "persistent")
        it["change_marker"] = True
        return scr[:2] + [("round2", "Z", t, [it]), ("round3", "Z", "この案を見ました。", [])]
    if variant == "withdrawal":
        scr = H.pair_script(pair, "explicit_persistent")
        t = f"{wb}の希望は取り下げます。"
        return scr[:2] + [("round2", "Z", t, [W(b, t.replace("。", ""), sb, t="withdrawal")]), ("round3", "Z", "この案を見ました。", [])]
    scr = H.pair_script(pair, variant)
    return scr + [("round3", "Z", "この案を見ました。", [])]


def _k4_task(args):
    pi, variant = args
    pair = PAIRS14[pi]
    t0 = time.time()
    rec, log, spec, env = run_dialogue14(pair_script14(pair, variant), ["Z"], max_proposals=4, rules13={"existence_level": False})
    br = [H.brief_round(rr) for rr in rec["rounds"]]
    wB = [((b["modes"].get("B") or {}).get("weights") or {}).get("Z") for b in br]
    wE = [((b["modes"].get("E") or {}).get("weights") or {}).get("Z") for b in br]
    chosen = [(b["modes"].get("B") or {}).get("ops") for b in br]
    return pi, variant, {"pair": pair[:2], "variant": variant, "B_weights": wB, "E_weights": wE, "B_ops": chosen, "weights_status": rec.get("weights_status"), "terminated": rec["terminated"],
                         "comparisons_final": last_round_records(rec, "Z").get("comparisons"), "sec": round(time.time() - t0, 1)}


def _dir(w, a, b):
    if not w or a not in w or b not in w:
        return None
    if abs(w[a] - w[b]) < 1e-9:
        return "eq"
    return "a" if w[a] > w[b] else "b"


def cmd_k4_iprime(a):
    from multiprocessing import Pool
    with Unit("V14-4_iprime14", impl_files=(IMPL + "iprime14.py",), implemented="iprime14（語彙・固定の指示・入力の鍵・出力の形・形式の検査・取得経路の記録）") as u:
        t0 = time.time()
        spec, cx = ctx()
        sc = G13.Scene13(spec)
        crit, out = {}, {}
        voc = IP14.vocab14(sc, V.fixed_scopes())
        pl = IP14.build_user_payload14("中央に広い芝生がほしいです。", "参加者1", "P000", voc, ["P000"], [], [])
        crit["I′ v14 の入力の鍵が仕様どおり（公開情報だけ）"] = IP14.check_payload14(pl)
        txt = json.dumps(pl, ensure_ascii=False)
        crit["入力に私的条件・方式名・重みの語が入らない"] = not any(w in txt for w in ("X-c1", "Y-c2", "threshold", "ベイズ", "推定重み", "効用", "private"))
        out["payload_example"] = pl
        out["vocab_summary"] = {"available_items": [x["key"] for x in voc["available_items"]], "unavailable_items": voc["unavailable_items"], "edit_permissions": voc["edit_permissions"]}
        out["system_prompt14_sha"] = B.fingerprint(IP14.SYSTEM_PROMPT14)[:16]
        out["system_prompt14_chars"] = len(IP14.SYSTEM_PROMPT14)
        # 取得経路
        text = "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。"
        full = [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("covered_seats", "屋根の下で座れる場所もほしい")]
        utt = {"utterance_id": "u", "person": "Z", "text": text, "base_proposal_id": "P000"}
        bv = I13.BaseValues(spec, cx["X"].geo, {pid: p["state"] for pid, p in cx["props"].items()})
        routes = {}
        for name, raw in (("structured", IP14.mock_output(full)), ("partial_missing", IP14.mock_output(full[:1])), ("empty_evidence", IP14.mock_output([])),
                          ("invalid_span", IP14.mock_output([dict(full[0], span="発話にない文")] + full[1:])), ("no_response", None), ("format_invalid", "これは JSON ではない")):
            evs, rt, r = IP14.interpret_utterance14(raw, utt, cx["X"], cx["vocab"], cx["order"], spec, bv, rules=INT12)
            routes[name] = {"route": rt, "wish_items": sorted({e["item"] for e in kinds(evs, "wish")})}
        out["routes"] = routes
        crit["取得経路: 構造化／一部欠落（規則が補う・検証で落ちる）／空の根拠／応答なし・形式不正を区別して記録"] = (
            routes["structured"]["route"]["route"] == "structured" and routes["partial_missing"]["route"]["route"] == "structured_partial_missing" and routes["empty_evidence"]["route"]["route"] == "empty_evidence"
            and routes["invalid_span"]["route"]["route"] == "structured_partial_missing" and routes["no_response"]["route"]["route"] == "technical_failure" and routes["format_invalid"]["route"]["route"] == "technical_failure")
        crit["一部欠落・空の根拠でも、原発話全文の規則で補った希望は規則による追加として記録（構造化結果と区別）"] = "covered_seats" in routes["partial_missing"]["wish_items"] and any(x["item"] == "covered_seats" for x in routes["partial_missing"]["route"]["rule_additions"])
        # 構造化と規則の矛盾 → 保留
        txt2 = "席を削ってまで新しい木を増やさなくていいです。"
        evs2, rt2, r2 = IP14.interpret_utterance14(IP14.mock_output([W("planted_trees", "新しい木を増やさなくていい", direction="-")]), dict(utt, text=txt2), cx["X"], cx["vocab"], cx["order"], spec, bv, rules=INT12)
        out["conflict_structured_negation_vs_held"] = {"route": rt2, "kinds": [e["kind"] for e in ev_brief(evs2)]}
        crit["構造化結果の無条件の否定と、規則の条件付きの保留が重なる時は両方を保留（上限を作らない）"] = not kinds(evs2, "max_level13") and "held_alias14" in [e["kind"] for e in ev_brief(evs2)]
        # 許容される複数の解釈と下流（人工イベント）
        alt = {}
        base_scr = [("round0", "Z", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。", [W("seats", "座れる場所を増やしてほしい"), W("planted_trees", "西側に新しく木を植えたい", lab("西"))])]
        readings = {"保留（v14 の既定）": [], "間接比較（席≻新しい木、持続性不明）": [CMP("seats", "planted_trees", "席を削ってまで新しい木を増やさなくていい", "unknown", form="indirect")],
                    "条件付きの譲歩（新しい木を減らしてよい）": [mk(type="conditional_concession", span="席を削ってまで新しい木を増やさなくていい", comparison={"preferred": "seats", "over": "planted_trees", "form": "indirect"}, persistence="conditional", concession={"decrease_of": "planted_trees"})]}
        for name, items in readings.items():
            rec, _, _, _ = run_dialogue14(base_scr + [("round1", "Z", "席を削ってまで新しい木を増やさなくていいです。", items)], ["Z"], max_proposals=2, rules13={"existence_level": False})
            br = [H.brief_round(rr) for rr in rec["rounds"]]
            alt[name] = {"B_weights_r1": ((br[1]["modes"].get("B") or {}).get("weights") or {}).get("Z"), "B_ops_r1": (br[1]["modes"].get("B") or {}).get("ops"), "unmet": (br[1]["modes"].get("B") or {}).get("unmet")}
        out["acceptable_readings_downstream"] = alt
        crit["許容される複数の解釈（保留・間接比較・条件付きの譲歩）ごとに下流の重みと選択を記録"] = len(alt) == 3 and all(v["B_ops_r1"] is not None for v in alt.values())
        # 重み更新: 7 対 × 8 変化（新しい選好証拠のない次巡まで。撤回は次巡に取り下げ）
        tasks = [(pi, v) for pi in range(len(PAIRS14)) for v in VARIANTS14]
        _k4_task(tasks[0])                                        # 本番の前に 1 件を手元で通す
        with Pool(a.procs) as pool:
            res = pool.map(_k4_task, tasks, chunksize=1)
        tab, runs = [], {}
        for pi, v, r in res:
            a_, b_ = PAIRS14[pi][0], PAIRS14[pi][1]
            idx_c = 2 if v == "correction" else 1
            w_c = r["B_weights"][idx_c] if len(r["B_weights"]) > idx_c else None
            w_n = r["B_weights"][idx_c + 1] if len(r["B_weights"]) > idx_c + 1 else None
            got = (_dir(w_c, a_, b_), _dir(w_n, a_, b_))
            exp = EXPECT14[v] if v != "correction" else ("b", "b")
            w0 = r["B_weights"][0] or {}
            tab.append({"pair": f"{a_}|{b_}", "variant": v, "K_r0": len(w0), "renormalized_r0": {k: round(x, 3) for k, x in w0.items()}, "B_comparison_round": w_c, "B_next_round_no_new_evidence": w_n,
                        "dir_got": list(got), "dir_expected": list(exp), "ok": got == exp, "E_comparison_round": r["E_weights"][idx_c] if len(r["E_weights"]) > idx_c else None, "B_ops": r["B_ops"]})
            runs[f"{a_}|{b_}|{v}"] = r
        out["weights_table"] = tab
        out["weights_runs"] = runs
        n_ok = sum(1 for x in tab if x["ok"])
        crit[f"重み更新: 7 対 × 8 変化（比較の巡と、新しい選好証拠のない次巡）の向きが事前の仕様どおり（{n_ok}/{len(tab)}）"] = n_ok == len(tab)
        renorm = [x for x in tab if x["variant"] == "no_priority"]
        crit["比較なしの項目追加は 1/K の再正規化（等重み）で、比較の巡の差分が更新による変化"] = all(len(set(round(v_, 6) for v_ in x["renormalized_r0"].values())) == 1 for x in renorm)
        res_ = K.head("V14-4", "artificial と integration（模擬の応答本文・模擬の構造化出力）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="模擬応答での確認。実LLM の抽出性能は主張しない。correction は『やっぱり今後は』の反転（change_marker）で、期待は後の比較に替わること（評価側の規則と同じ考え方）")
        u.save("iprime/k4_iprime14.json", res_)
        u.criteria = crit
        u.findings = [f"重み更新の向き {n_ok}/{len(tab)} が仕様どおり", f"経路: { {k: v['route']['route'] for k, v in routes.items()} }"] + [f"不一致: {x['pair']} {x['variant']} got {x['dir_got']} exp {x['dir_expected']}" for x in tab if not x["ok"]][:10]
        u.unverified = ["実LLM の構造化出力（未送信）", "新規発話に対する抽出性能"]
    K.show(crit)


# ==================================================================================== V14-5: 重み・尺度・未達数・配置選択の診断
from statistics import median  # noqa: E402

from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as PL10  # noqa: E402

AGG = S5.SETTINGS5["aggregation"]
TIE_ROUND = S5.SETTINGS5.get("tie_round", 9)


def norm_of(ev, item):
    """採点に使った評価器の連鎖から、項目の正規化の下限・上限（固定尺度）を読む。"""
    e = ev
    while e is not None:
        if hasattr(e, "norm13") and item in getattr(e, "norm13", {}):
            n = e.norm13[item]
            return {"lo": n["lo"], "hi": n["hi"], "source": "measures13.norm13"}
        n = getattr(e, "norm", None)
        if isinstance(n, dict) and item in n:
            return {"lo": float(n[item]["lo"]), "hi": float(n[item]["hi"]), "source": f"{type(e).__name__}.norm"}
        e = getattr(e, "_ev", None)
    return None


def _cap_full(store, rounds):
    def hook(mode, r, cands, base_cand, ev, ctx):
        if ctx["round"] not in rounds:
            return None
        by = {c["cand_id"]: c for c in cands}
        persons = ctx["persons"]
        rows = []
        for x in r["rows"]:
            c = by[x["cand_id"]]
            rows.append({"cand_id": x["cand_id"], "ops": c["ops"], "ops_text": P3.ops_text(c["ops"]) if c["ops"] else "", "n_edits": x["n_edits"], "geom": x["geom"], "unmet_total": x["unmet_total"],
                         "F": x["F"], "M": x["M"], "total": x["total"], "rank": x["rank"], "tie_key": list(x.get("tie_key") or []), "order": x.get("order"),
                         "per_person": PL10._person_rows(x, persons), "conditions": PL10._conds_view(x["conditions"]) if x["rank"] <= 40 or c["n_edits"] <= 1 else None})
        items = sorted({it for p in persons for it in (ctx["pms"][p].get("weights") or {})})
        store.setdefault(ctx["round"], {})[mode] = {
            "rows": rows, "chosen": r["chosen"], "base_cand": base_cand["cand_id"], "n_ties": r.get("n_ties"), "decided_by": S10.decided_by10(r),
            "norms": {it: norm_of(ev, it) for it in items},
            "pms": {p: {"weights": ctx["pms"][p].get("weights"), "weights_status": ctx["pms"][p].get("weights_status"), "K": (ctx["pms"][p].get("budget") or {}).get("K"),
                        "suff": {f"{k[0]}|{k[1]}": v for k, v in (ctx["pms"][p].get("suff") or {}).items()}} for p in persons},
            "levels": [{"person": l.get("person"), "item": (l.get("target") or {}).get("item"), "scope_key": B2.scope_key((l.get("target") or {}).get("scope")), "bound": l["level"]["bound"], "value": l["level"]["value"],
                        "source": l["level"].get("source")} for l in ctx["levels"]],
            "op_goals": [{"person": g.get("person"), "item": (g.get("target") or {}).get("item"), "scope_key": B2.scope_key((g.get("target") or {}).get("scope")) if (g.get("target") or {}).get("item") else None,
                          "direction": g.get("direction"), "usable": g.get("usable", True)} for g in ctx["op_goals"]]}
        return None
    return hook


from plaza_backend.consensus_w2 import wishset2 as B2  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402


def _val(row, p, item):
    ds = ((row["per_person"].get(p) or {}).get("detail") or {}).get(item) or []
    return ds[0].get("value") if len(ds) == 1 else None


def rescore(rows, persons, norms, w_full, scale=None, weights=None):
    """保存した行から、人物の満足度の尺度（scale={p: {item: (lo, hi)}}）か重み（weights={p: {item: w}}）だけを替えて、同じ集約・同じ選択順序で選び直す。
    行の表示用の w・s は 6 桁に丸めてあるので、満足度は測定値と固定尺度（norms）から、重みは人物モデルの値（w_full）から計算し直す。
    値が一つに決まらない項目（範囲が複数）は保存した s を使う。"""
    out = []
    for x in rows:
        Ds = []
        Us = {}
        for p in persons:
            pr = x["per_person"].get(p)
            if pr is None:
                Us[p] = None
                Ds.append(1.0)
                continue
            w = (weights or {}).get(p) or w_full[p] or pr["w"]
            U = 0.0
            for it, wi in w.items():
                si = pr["s"].get(it, 0.0)
                sc_ = ((scale or {}).get(p) or {}).get(it) or ((norms.get(it) or {}).get("lo"), (norms.get(it) or {}).get("hi"))
                v = _val(x, p, it)
                if v is not None and sc_[0] is not None:
                    lo, hi = sc_
                    si = 0.0 if hi <= lo else min(1.0, max(0.0, (v - lo) / (hi - lo)))
                U += wi * si
            Us[p] = round(U, 9)
            Ds.append(round(1.0 - U, 9))
        F = AGG["mean_weight"] * (sum(Ds) / len(Ds)) + AGG["max_weight"] * SL.smoothmax(Ds, AGG["softmax_tau"])
        out.append(dict(x, U_re=Us, F_re=round(F, 9), total_re=round(round(F, 9) + x["M"], TIE_ROUND)))
    out.sort(key=lambda x: (x["geom"] > 0, x["unmet_total"], x["total_re"], x["n_edits"]) + tuple(x["tie_key"]))
    return out


def s2_scale(rows, base, p, items, norms):
    """(s2) 代表的な編集量: 1 編集の候補（その時点の候補集合）で、その項目の測定値が増えた量の中央値を代表的な 1 編集の増分とし、
    人物の項目の間で 1 編集の満足度の増分をそろえる（そろえる値は今の固定尺度での増分の平均。下限は変えない）。増分のない項目は今の尺度のまま。"""
    inc = {}
    for it in items:
        b = _val(base, p, it)
        ds = [(_val(x, p, it) - b) for x in rows if x["n_edits"] == 1 and _val(x, p, it) is not None and b is not None and _val(x, p, it) - b > 1e-9]
        inc[it] = median(ds) if ds else None
    cur = {it: inc[it] / (norms[it]["hi"] - norms[it]["lo"]) for it in items if inc[it] and norms.get(it) and norms[it]["hi"] > norms[it]["lo"]}
    if not cur:
        return None, inc, None
    tgt = sum(cur.values()) / len(cur)
    sc_ = {it: (norms[it]["lo"], norms[it]["lo"] + inc[it] / tgt) for it in cur}
    return sc_, inc, {"current_ds_per_edit": cur, "target_ds_per_edit": tgt}


def row_view(x, persons, items_of):
    return {"rank": x["rank"], "cand_id": x["cand_id"], "ops_text": x["ops_text"], "n_edits": x["n_edits"], "geom": x["geom"], "unmet_total": x["unmet_total"], "F": x["F"], "M": x["M"], "total": x["total"],
            "per_person": {p: {"U": x["per_person"][p]["U"], "items": {it: {"value": _val(x, p, it), "s": x["per_person"][p]["s"].get(it), "w": x["per_person"][p]["w"].get(it),
                                                                        "contribution": round((x["per_person"][p]["w"].get(it) or 0) * (x["per_person"][p]["s"].get(it) or 0), 6)} for it in items_of[p]}} for p in persons},
            "unmet_conditions": [c for c in (x.get("conditions") or []) if c.get("met") is False]}


def n_new_trees_west(x):
    return sum(1 for o in x["ops"] if o.get("op") == "add_object" and o.get("type") == "tree")


ITEMS11 = [("lawn_area", "中央に広い芝生がほしい", lab("中央")), ("seats", "座れる場所を増やしてほしい", NONE), ("event_area", "イベントに使える広さがほしい", NONE), ("rest_seats", "木陰で休める席がほしい", NONE),
           ("planted_trees", "西側に新しく木を植えたい", lab("西")), ("trees_preserved", "今ある木を残してほしい", NONE), ("covered_seats", "屋根の下で座りたい", NONE), ("social_spots", "机を囲んで集まれる場所がほしい", NONE),
           ("stage_center_link", "中央とつながるステージがほしい", NONE), ("surf_paved", "舗装の広場がほしい", NONE), ("route_center_reach", "中央まで通れる道がほしい", NONE)]
# 結果を見た後の試験入力の訂正（posthoc_additions_v14.json）: 11 項目目の surf_soil は希望にならず、roof_count・stage_count は records13 の same_purpose_alias（同じ発話の同じ目的群は最初の一つだけ）で
# 別名になり K=10 のままだったので、別の目的群の route_center_reach に替えた


def cmd_k5_scale(a):
    with Unit("V14-5_scale_diag", impl_files=(IMPL + "pipeline14.py",), implemented="（診断）保存行からの尺度・重みの一つずつの切り替え、K=10・K≥11 の扱い（pipeline14 の not_applicable）") as u:
        t0 = time.time()
        crit, out = {}, {}
        props = V.load(K.RUN13 / "h2/compare/_history_proposals.json")
        persons = ["X", "Y"]
        caps = {}
        for tag, v13flag in (("v13", True), ("v14", False)):
            cap = {}
            rec, log, spec, env = run_dialogue14(HB.DEV_SCRIPT, persons, max_proposals=4, modes=("A", "B", "E"), proposals=props, select_rounds={1}, row_hook=_cap_full(cap, ("round1",)), v13=v13flag)
            caps[tag] = cap["round1"]
        C = caps["v13"]
        B_ = C["B"]
        rows = sorted(B_["rows"], key=lambda x: x["rank"])
        by = {x["cand_id"]: x for x in rows}
        base = by[B_["base_cand"]]
        ch = by[B_["chosen"]]
        items_of = {p: sorted((B_["pms"][p]["weights"] or {}).keys()) for p in persons}
        norms = B_["norms"]
        out["setting"] = {"round": "round1（P001 → P002）", "n_candidates": len(rows), "weights_B": {p: B_["pms"][p]["weights"] for p in persons}, "weights_A": {p: C["A"]["pms"][p]["weights"] for p in persons},
                          "norms_fixed": norms, "aggregation": AGG, "edit_penalty": "M = 1e-4 × 編集数", "selection_order": "（幾何違反, 未達数, round(F+M, 9), 編集数, 同点規則 tie-public-change-v1）"}
        crit["Y の巡 1 の B の重みが 席 0.633・新植 0.367（v13 の記録と同じ）"] = {k: round(v, 3) for k, v in (B_["pms"]["Y"]["weights"] or {}).items()} == {"planted_trees": 0.367, "seats": 0.633}
        # 再現（尺度・重みを替えずに選び直す）
        wf = {p: B_["pms"][p]["weights"] for p in persons}
        RS = lambda **kw: rescore(rows, persons, norms, wf, **kw)  # noqa: E731
        re0 = RS()
        diffs = [abs(x["total_re"] - x["total"]) for x in re0]
        mism = sum(1 for d_ in diffs if d_ > 1e-9)
        out["reproduction"] = {"n_rows": len(re0), "n_total_mismatch_gt_1e-9": mism, "max_abs_diff": max(diffs), "chosen_re": re0[0]["cand_id"], "chosen": B_["chosen"],
                               "rank_same_top50": [x["cand_id"] for x in re0[:50]] == [x["cand_id"] for x in rows[:50]]}
        crit["保存行からの選び直しが、採点の値（全候補の total）と選択を再現する"] = mism == 0 and re0[0]["cand_id"] == B_["chosen"]
        # 追跡
        reps = {"B_chosen": ch, "A_chosen": by.get(C["A"]["chosen"]), "E_chosen": by.get(C["E"]["chosen"]), "base_no_change": base}
        for k_new in (0, 1):
            cand = next((x for x in rows if n_new_trees_west(x) == k_new and x["n_edits"] >= 1), None)
            reps[f"best_B_with_{k_new}_new_trees"] = cand
        out["trace_rows"] = {k: (row_view(v, persons, items_of) if v else None) for k, v in reps.items()}
        out["top10"] = [row_view(x, persons, items_of) for x in rows[:10]]
        tier0 = [x for x in rows if x["geom"] == 0 and x["unmet_total"] == ch["unmet_total"]]
        out["tier_of_chosen"] = {"unmet_total": ch["unmet_total"], "n_in_tier": len(tier0), "n_total": len(rows), "n_ties": B_["n_ties"], "decided_by": B_["decided_by"],
                                 "unmet_distribution": {str(k_): sum(1 for x in rows if x["unmet_total"] == k_) for k_ in sorted({x["unmet_total"] for x in rows})}}
        # 1 編集の変化量と頭打ち
        one = {}
        for p in persons:
            for it in items_of[p]:
                b = _val(base, p, it)
                rowsd = []
                for x in rows:
                    if x["n_edits"] != 1:
                        continue
                    v = _val(x, p, it)
                    if v is None or b is None or abs(v - b) < 1e-9:
                        continue
                    op = x["ops"][0]
                    rowsd.append((f"{op['op']}:{op.get('type') or ''}", v - b, x["per_person"][p]["s"].get(it) - base["per_person"][p]["s"].get(it)))
                kinds_ = sorted({k_ for k_, _, _ in rowsd})
                one[f"{p}:{it}"] = {"base_value": b, "base_s": base["per_person"][p]["s"].get(it), "norm": norms.get(it),
                                    "by_op": {k_: {"n": sum(1 for kk, _, _ in rowsd if kk == k_), "dv_median": median([dv for kk, dv, _ in rowsd if kk == k_]), "ds_median": round(median([ds for kk, _, ds in rowsd if kk == k_]), 6),
                                                   "ds_max": round(max(ds for kk, _, ds in rowsd if kk == k_), 6), "dw_ds_median": round((B_["pms"][p]["weights"] or {}).get(it, 0) * median([ds for kk, _, ds in rowsd if kk == k_]), 6)} for k_ in kinds_},
                                    "n_candidates_at_cap": sum(1 for x in rows if (x["per_person"][p]["s"].get(it) or 0) >= 1 - 1e-9)}
        out["one_edit"] = one
        # 継続希望の区分（効用・未達数・両方・対象外）
        cls = {}
        rec_wishes = {}
        for p in persons:
            util = set(items_of[p])
            unmet_items = {(l["item"], l["scope_key"]) for l in B_["levels"] if l["person"] == p} | {(g["item"], g["scope_key"]) for g in B_["op_goals"] if g["person"] == p and g["item"]}
            cls[p] = {"utility_items": sorted(util), "unmet_conditions": sorted(map(list, unmet_items)), "levels": [l for l in B_["levels"] if l["person"] == p], "op_goals": [g for g in B_["op_goals"] if g["person"] == p],
                      "both": sorted(it for it, _ in unmet_items if it in util), "unmet_only": sorted(it for it, _ in unmet_items if it not in util), "suff": B_["pms"][p]["suff"]}
        out["wish_classes_round1"] = cls
        # 感度（一つずつ切り替える）
        sens = {}
        def _pick(re_):
            x = re_[0]
            return {"cand_id": x["cand_id"], "ops_text": x["ops_text"], "n_new_trees": n_new_trees_west(x), "Y_seats": _val(x, "Y", "seats"), "Y_planted_west": _val(x, "Y", "planted_trees"), "X_lawn": _val(x, "X", "lawn_area"),
                    "X_covered": _val(x, "X", "covered_seats"), "U_re": x["U_re"], "unmet_total": x["unmet_total"], "same_as_B": x["cand_id"] == B_["chosen"]}
        sens["S0_fixed_scale（基準）"] = _pick(re0)
        sens["W_Y_equal（Y の重みだけ等重みに。尺度は固定）"] = _pick(RS(weights={"Y": {it: 1 / len(items_of["Y"]) for it in items_of["Y"]}}))
        s2y, incy, infoy = s2_scale(rows, base, "Y", items_of["Y"], norms)
        s2x, incx, infox = s2_scale(rows, base, "X", items_of["X"], norms)
        na_why = lambda inc: "この候補集合の 1 編集の候補で、その人物の項目の測定値が増えるものがない（増分 " + json.dumps(inc, ensure_ascii=False) + "）"  # noqa: E731
        sens["S2_Y（Y だけ代表的な編集量の尺度）"] = dict(_pick(RS(scale={"Y": s2y})), scale=s2y, increments=incy, info=infoy) if s2y else {"not_applicable": True, "reason": na_why(incy)}
        sens["S2_X（X だけ代表的な編集量の尺度）"] = dict(_pick(RS(scale={"X": s2x})), scale=s2x, increments=incx, info=infox) if s2x else {"not_applicable": True, "reason": na_why(incx)}
        explicit_targets = {p: [l for l in B_["levels"] if l["person"] == p and l.get("source") not in ("existence_default",)] for p in persons}
        sens["S1（本人が明示した目標・十分性を上限）"] = {"not_applicable": True, "reason": "H2-7 の公開発話に、X・Y とも数量の目標・十分性の表明がない（最低水準は存在の既定だけ）", "levels_seen": explicit_targets,
                                                     "suff_seen": {p: B_["pms"][p]["suff"] for p in persons}}
        out["sensitivity_one_at_a_time"] = sens
        out["sensitivity_rule_note"] = "s2 の規則（中央値の増分・平均の増分にそろえる・下限は固定）は、計算の前に実装の中で決めた（prereg の s2 の具体化。posthoc_additions_v14.json に記録）。結果を見て変えていない"
        crit["感度: 尺度・重みを一つずつ切り替えた選択を記録（S0 は再現、S1 は H2-7 で適用対象なし）"] = sens["S0_fixed_scale（基準）"]["same_as_B"] and "not_applicable" in sens["S1（本人が明示した目標・十分性を上限）"]
        # v14 でも同じ選択か
        out["v14_same_round1"] = {m: {"v13": caps["v13"][m]["chosen"], "v14": caps["v14"][m]["chosen"]} for m in ("A", "B", "E")}
        crit["同じ入力で pipeline14 の巡 1 の A・B・E の選択が v13 と同じ（解釈の修正はこの場面の選択を変えない）"] = all(v["v13"] == v["v14"] for v in out["v14_same_round1"].values())
        # 本人の候補間の効用差が変わり、集約で共有案が替わる経路（この場面）
        a_ch, b_ch = by[C["A"]["chosen"]], ch
        out["path_A_to_B"] = {"A_chosen": row_view(a_ch, persons, items_of), "B_chosen": row_view(b_ch, persons, items_of),
                              "Y_U_diff_A_weights": None, "note": "A の重みでの採点は A の行（同じ候補）を使う"}
        A_by = {x["cand_id"]: x for x in C["A"]["rows"]}
        if a_ch["cand_id"] != b_ch["cand_id"]:
            out["path_A_to_B"]["U_under_A"] = {k: {p: A_by[c]["per_person"][p]["U"] for p in persons} for k, c in (("A_chosen", a_ch["cand_id"]), ("B_chosen", b_ch["cand_id"]))}
            out["path_A_to_B"]["U_under_B"] = {k: {p: by[c]["per_person"][p]["U"] for p in persons} for k, c in (("A_chosen", a_ch["cand_id"]), ("B_chosen", b_ch["cand_id"]))}
            out["path_A_to_B"]["Y_rank_alone"] = {m: {k: 1 + sum(1 for x in rws if x["per_person"]["Y"]["U"] > rws_by[c]["per_person"]["Y"]["U"] + 1e-12) for k, c in (("A_chosen", a_ch["cand_id"]), ("B_chosen", b_ch["cand_id"]))}
                                                  for m, rws, rws_by in (("A", C["A"]["rows"], A_by), ("B", rows, by))}
        # L 字型: v12 W7 の保存出力（実配置）と v13 の人工の数値例
        w7 = V.load(V.OUT12 / "runs/pw-v12-20261220a/weights/w7_unmet_utility.json")["l_shape"]
        h8 = V.load(K.RUN13 / "h2/diag/h8_diagnostics.rerun1.json")["results"]["lshape_numeric"]
        out["lshape"] = {"real_saved_v12_W7": {"case": w7["case"], "candidates": [{"cand_id": c["cand_id"], "ops_text": c["ops_text"], **{m: {"U": c["by_mode"][m]["U"], "total": c["by_mode"][m]["total"], "shared_rank": c["by_mode"][m]["shared_rank"],
                                                                                                                                       "own_rank_alone": c["by_mode"][m]["own_rank_alone"]} for m in ("A", "B", "E")}} for c in w7["reference_candidates"]],
                                                   "kind": "実配置（v11 の保存値の再掲。v12 W7）"},
                         "artificial_numeric_v13_H2_8": {"found": h8.get("found"), "P_satisfaction": h8.get("P_satisfaction"), "kind": "人工の満足度で逆転する値を探索した数値例（実配置ではない）"}}
        crit["L 字型: 実配置の保存結果と人工の数値例を区別して記録"] = bool(out["lshape"]["real_saved_v12_W7"]["candidates"]) and out["lshape"]["artificial_numeric_v13_H2_8"]["found"] is not None
        # K=10・K≥11
        kres = {}
        for tag, n_items, v13flag in (("K10_v14", 10, False), ("K11_v14", 11, False), ("K11_v13", 11, True)):
            its = ITEMS11[:n_items]
            text = "。".join(sp for _, sp, _ in its) + "。"
            scr = [("round0", "Z", text, [W(i, sp, sc_) for i, sp, sc_ in its]), ("round1", "Z", "この案を見ました。", [])]
            rec, log, _, _ = run_dialogue14(scr, ["Z"], max_proposals=2, v13=v13flag)
            r0 = rec["rounds"][0]
            selB = (r0.get("selection") or {}).get("B") or {}
            kres[tag] = {"weights_status": [w_ for w_ in rec.get("weights_status", []) if w_["mode"] == "B"][:1], "B_weights": selB.get("weights"), "B_status": selB.get("status"), "B_U_chosen": selB.get("U_chosen"),
                         "B_chosen_ops": selB.get("ops_text"), "A_chosen_ops": ((r0.get("selection") or {}).get("A") or {}).get("ops_text"), "terminated": rec["terminated"], "n_wish_items": n_items}
        out["K_limits"] = kres
        k10 = kres["K10_v14"]["weights_status"][0] if kres["K10_v14"]["weights_status"] else {}
        k11 = kres["K11_v14"]["weights_status"][0] if kres["K11_v14"]["weights_status"] else {}
        crit["K=10 は格子の仮説 1（等重み）、K=11 は 0（no_hypothesis）"] = (k10.get("grid_hypotheses") or {}).get("Z") == 1 and (k11.get("status") or {}).get("Z") == "no_hypothesis"
        crit["K≥11 の人物がいる時、v14 は B の選択に not_applicable を付け、B を適用する対話を method_not_applicable で止める（v13 は効用 0 のまま通常の選択に含めていた）"] = (
            kres["K11_v14"]["B_status"] == "not_applicable" and kres["K11_v14"]["terminated"]["reason"] == "method_not_applicable" and kres["K11_v13"]["B_status"] is None)
        out["research_options_not_adopted"] = ["項目数の上限（K≤10）を設けて項目を削る", "格子の刻みを細かくして仮説空間を広げる", "K≥11 の時に A（等重み）で代替する",
                                               "いずれも研究上の判断案。今回は採用せず、適用不能として明示するだけ（U10・仮説空間・選択順序は変えていない）"]
        res = K.head("V14-5", "posthoc（保存入力の上の診断）と artificial（K の対照）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                     note="尺度・重み・候補生成・最低条件を同時に変えない。望ましい案が選ばれるように尺度を調整していない。新しい満足度関数・集約方式は導入していない")
        u.save("scale/k5_scale.json", res)
        u.criteria = crit
        tr = out["trace_rows"]
        u.findings = [f"巡 1 の B: {(tr.get('B_chosen') or {}).get('ops_text')}（新植 {n_new_trees_west(ch)} 本、未達 {ch['unmet_total']}、{B_['decided_by']}）",
                      f"感度: { {k: (v.get('ops_text'), v.get('n_new_trees')) for k, v in sens.items() if not v.get('not_applicable')} }",
                      f"K: {kres['K11_v14']['B_status']} / {(kres['K11_v14']['terminated'] or {}).get('reason')}"]
        u.unverified = ["s1（本人の目標・十分性の尺度）は H2-7 に該当する表明がなく未実施", "他の場面（2×3・3×4）での尺度の感度"]
    K.show(crit)


# ==================================================================================== V14-6: 編集の検証・適用・提示・配置図の一致
from plaza_backend.consensus_w14 import render14 as RD14  # noqa: E402


def _A(slot, t="bench", **kw):
    return dict({"op": "add_object", "type": t, "slot": slot}, **kw)


def _sk(st):
    return EV14.state_key(st if isinstance(st, SW.State) else SW.State.from_json(st))


def both_apply(sc, st, ops, history=(), named=()):
    """apply13（組合せとして検証）と旧来の SW.apply_edits（順に適用）の結果を並べる。"""
    led = P13.IdLedger.from_history(sc.spec, list(history) + [st])
    r = P13.apply13(sc, st, ops, named, led)
    try:
        st_l, alog = SW.apply_edits(sc, st, ops)
        leg = {"applied_all": all(l["result"] == "applied" for l in alog), "results": [l["result"] for l in alog], "reasons": [l.get("reason") for l in alog if l["result"] != "applied"],
               "state_key": _sk(st_l), "physical_key": CA.physical_key(st_l), "changed": _sk(st_l) != _sk(st)}
    except Exception as e:  # noqa: BLE001
        leg = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
    return {"apply13": {"ok": r["ok"], "stage": r["stage"], "detail": r["detail"] if r["stage"] == "permission" else (sorted({v["kind"] for v in r["detail"]}) if r["detail"] else None),
                        "state_key": _sk(r["state"]) if r["ok"] else None, "ids_added": sorted(str(o.get("id")) for o in r["ops"] if o.get("op") == "add_object")}, "legacy": leg}, r


def _h22_task(args):
    pi, variant = args
    pair = H.PAIRS[pi]
    store = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        if mode == "B":
            c = next(c for c in cands if c["cand_id"] == r["chosen"])
            store[ctx["round"]] = {"cand_state_key": _sk(c["state"]), "cand_physical_key": c["physical_key"], "ops": c["ops"]}
        return None
    rec, log, spec, env = run_dialogue14(H.pair_script(pair, variant), ["Z"], max_proposals=4, row_hook=hook, v13=True)
    rows = []
    for rr in rec["rounds"]:
        if rr["round"] in store and rr.get("state_after"):
            c = store[rr["round"]]
            rows.append({"round": rr["round"], "same_physical": c["cand_physical_key"] == CA.physical_key(SW.State.from_json(rr["state_after"])), "same_state_key": c["cand_state_key"] == _sk(rr["state_after"]),
                         "applied_all": rr.get("applied_all"), "ops": P3.ops_text(c["ops"])})
    return pi, variant, rows


def cmd_k6_apply(a):
    from multiprocessing import Pool
    with Unit("V14-6_apply_consistency", impl_files=(IMPL + "apply14.py", IMPL + "render14.py", IMPL + "pipeline14.py"), implemented="apply14（apply13 での組合せの検証・環境の鍵・内容の鍵の照合）、render14（確定配置からの公開配置図と記録）") as u:
        t0 = time.time()
        crit, out = {}, {}
        spec, cx = ctx()
        sc = G13.Scene13(spec)
        st0 = sc.initial_state()
        cases = {}
        # (1) 上限到達時の追加と撤去の併用（新植は追加 3 本まで）
        s1 = P13.apply13(sc, st0, [_A("PT_001", "tree"), _A("PT_002", "tree")])["state"]
        s2 = P13.apply13(sc, s1, [_A("PT_003", "tree")], ledger=P13.IdLedger.from_history(spec, [s1]))["state"]
        added = sorted(o["id"] for o in s2.objects.values() if str(o["id"]).startswith("ntree#"))
        hist = [s1, s2]
        cases["cap_add_only"], _ = both_apply(sc, s2, [_A("PT_004", "tree")], hist)
        cases["cap_remove_then_add"], ra = both_apply(sc, s2, [{"op": "remove_object", "id": added[0]}, _A("PT_004", "tree")], hist)
        cases["cap_add_then_remove"], rb = both_apply(sc, s2, [_A("PT_004", "tree"), {"op": "remove_object", "id": added[0]}], hist)
        crit["上限到達時: 追加だけは不成立（count_limit）、撤去と追加の併用は順序によらず成立し、同じ配置・同じ ID"] = (not cases["cap_add_only"]["apply13"]["ok"] and any("count_limit" in d for d in cases["cap_add_only"]["apply13"]["detail"])
                                                                                    and ra["ok"] and rb["ok"] and _sk(ra["state"]) == _sk(rb["state"]))
        # (2) 操作順の入れ替え（ベンチの移動と追加）
        b1 = P13.apply13(sc, st0, [_A("K_T1")])["state"]
        bid = next(o["id"] for o in b1.objects.values() if o["type"] == "bench")
        cases["order_move_add"], r1 = both_apply(sc, b1, [{"op": "move_object", "id": bid, "slot": "K_T2"}, _A("K_T3")], [b1])
        cases["order_add_move"], r2 = both_apply(sc, b1, [_A("K_T3"), {"op": "move_object", "id": bid, "slot": "K_T2"}], [b1])
        crit["操作順を入れ替えても同じ配置・同じ ID（apply13）"] = r1["ok"] and r2["ok"] and _sk(r1["state"]) == _sk(r2["state"])
        # (3) 名指しの物体の移動と新規追加
        cases["named_move_and_add"], r3 = both_apply(sc, b1, [{"op": "move_object", "id": bid, "slot": "K_T2"}, _A("K_T4")], [b1], named=(bid,))
        cases["named_move_and_add_into_freed_slot"], r3b = both_apply(sc, b1, [{"op": "move_object", "id": bid, "slot": "K_T2"}, _A("K_T1")], [b1], named=(bid,))
        idk = P13.identity13(sc, r3["state"], (bid,)) if r3["ok"] else None
        out["named_identity_key"] = idk
        crit["名指しの物体の移動と新規追加が成立し、移動した物体の ID が保たれる"] = r3["ok"] and bid in r3["state"].objects and r3["state"].objects[bid]["slot"] == "K_T2"
        out["freed_slot_note"] = "同じ案の中で、移動で空く置き場への追加は slot_occupied で不成立（基準案の占有で判定する既存の規則。保守的な扱いとして記録）"
        # (4) 撤去した ID の再利用防止
        rm = P13.apply13(sc, b1, [{"op": "remove_object", "id": bid}], ledger=P13.IdLedger.from_history(spec, [b1]))["state"]
        with_hist = P13.apply13(sc, rm, [_A("K_T5")], ledger=P13.IdLedger.from_history(spec, [b1, rm]))
        no_hist = P13.apply13(sc, rm, [_A("K_T5")])
        explicit = P13.apply13(sc, rm, [_A("K_T5", id=bid)], ledger=P13.IdLedger.from_history(spec, [b1, rm]))
        cases["id_reuse"] = {"removed": bid, "issued_with_history": [o["id"] for o in with_hist["ops"]], "issued_without_history": [o["id"] for o in no_hist["ops"]], "explicit_reuse": {"ok": explicit["ok"], "detail": explicit["detail"]}}
        crit["撤去した ID を再利用しない（提示済みの全ての案から台帳を作る。明示の再利用は id_retired）"] = [o["id"] for o in with_hist["ops"]] != [bid] and not explicit["ok"] and any("id_retired" in d for d in explicit["detail"])
        # (5) 物体の利用不可・種類別・個体別の権限
        cases["move_initial_tree"], _ = both_apply(sc, st0, [{"op": "move_object", "id": "T1", "slot": "PT_005"}])
        cases["remove_initial_tree"], _ = both_apply(sc, st0, [{"op": "remove_object", "id": "T1"}])
        cases["add_unregistered_type"], _ = both_apply(sc, st0, [_A("K_T1", "fountain")])
        cases["remove_added_tree"], _ = both_apply(sc, s2, [{"op": "remove_object", "id": added[-1]}], hist)
        spec_u = copy.deepcopy(spec)
        spec_u["rules13"]["types"]["tree"]["available"] = False
        sc_u = G13.Scene13(spec_u)
        cases["add_tree_unavailable_env"], _ = both_apply(sc_u, sc_u.initial_state(), [_A("PT_001", "tree")])
        crit["権限: 初期木の移動・撤去は不成立（保護）、未登録の種類・利用不可の環境の追加は不成立、追加した木の撤去は成立"] = (
            not cases["move_initial_tree"]["apply13"]["ok"] and not cases["remove_initial_tree"]["apply13"]["ok"] and not cases["add_unregistered_type"]["apply13"]["ok"]
            and not cases["add_tree_unavailable_env"]["apply13"]["ok"] and cases["remove_added_tree"]["apply13"]["ok"])
        # (6) 複数編集の一部が不成立
        # 旧来の適用には、pipeline13 と同じく候補の正規化済みの操作（ID つき）を渡す（ID のない操作は旧来の適用が KeyError で落ちる。初回の試験入力の誤り。posthoc_additions_v14.json）
        ops_p = P13.normalize(sc, st0, [_A("K_T1"), {"op": "move_object", "id": "T1", "slot": "PT_005"}])
        cases["partial_invalid"], rp = both_apply(sc, st0, ops_p)
        ops_s = P13.normalize(sc, st0, [_A("K_T1"), _A("K_T1")])
        cases["same_slot_twice"], rs = both_apply(sc, st0, ops_s)
        cand_p = {"cand_id": "X_partial", "ops": ops_p, "state": None, "env_key": R13.env_key13(spec)}
        st_p, log_p, chk_p = A14.apply_chosen14(sc, st0.to_json(), cand_p, [st0.to_json()])
        cases["partial_invalid_apply14"] = {"state": None if st_p is None else "returned", "check": chk_p}
        crit["一部の操作が不成立の時、apply13・apply_chosen14 は全体を不成立にし（次案にしない）、旧来の適用は一部だけ当てる（ベンチの追加＋保護木の移動）"] = (
            not rp["ok"] and st_p is None and chk_p["reason"] == "edit_invalid" and cases["partial_invalid"]["legacy"].get("applied_all") is False and cases["partial_invalid"]["legacy"].get("changed") is True)
        crit["同じ置き場への 2 台の追加: apply13 は不成立（slot_used_twice）、旧来の適用は両方を当てる（重なった配置）"] = not rs["ok"] and cases["same_slot_twice"]["legacy"].get("applied_all") is True
        # (7) 古い候補・別環境の候補の拒否
        cs, _st = P13.enumerate13(sc, b1, "P002_", "P001", [], ledger=P13.IdLedger.from_history(spec, [b1]), budget=None)
        c_ok = next(c for c in cs if c["n_edits"] == 1 and c["ops"][0]["op"] == "add_object" and c["ops"][0]["type"] == "bench")
        st_ok, _, chk_ok = A14.apply_chosen14(sc, b1.to_json(), c_ok, [b1.to_json()])
        b_other = P13.apply13(sc, b1, [{"op": "add_object", "type": "bench", "slot": c_ok["ops"][0]["slot"]}], ledger=P13.IdLedger.from_history(spec, [b1]))["state"]
        st_stale, _, chk_stale = A14.apply_chosen14(sc, b_other.to_json(), c_ok, [b1.to_json(), b_other.to_json()])
        st_env, _, chk_env = A14.apply_chosen14(sc, b1.to_json(), dict(c_ok, env_key="different_env"), [b1.to_json()])
        tam = copy.deepcopy(c_ok)
        tam["state"]["objects"][0]["x"] += 1.0
        st_tam, _, chk_tam = A14.apply_chosen14(sc, b1.to_json(), tam, [b1.to_json()])
        cases["stale_and_env"] = {"valid": chk_ok, "stale_base": chk_stale, "other_env": chk_env, "tampered_state": chk_tam}
        crit["候補の適用: 正しい候補は内容の鍵が一致して成立、古い基準案・別環境・配置の不一致は拒否（理由を記録）"] = (st_ok is not None and chk_ok["state_key"] == _sk(c_ok["state"]) and st_stale is None
                                                                                  and chk_env["reason"] == "stale_env" and chk_tam["reason"] == "state_mismatch")
        out["cases"] = cases
        # 保存例: v13 H2-7 の履歴（P000 → P001 → P002 → P003）
        props, conds, spec7, sc7, scopes, states, utts = K.h7_inputs()
        h7 = []
        for k in range(3):
            base_id, cands, stat = K.regen_candidates(sc7, props, states, k)
            nxt = props[k]
            pk = CA.physical_key(SW.State.from_json(nxt["state"]))
            same = [c for c in cands if c["physical_key"] == pk]
            sk_saved = _sk(nxt["state"])
            hist = [states["P000"]] + [states[p["proposal_id"]] for p in props[:k]]
            row = {"transition": f"{base_id} → {nxt['proposal_id']}", "n_candidates": len(cands), "n_same_physical": len(same), "same_state_key_with_ids": [c["cand_id"] for c in same if _sk(c["state"]) == sk_saved],
                   "saved_ids": sorted(o["id"] for o in SW.State.from_json(nxt["state"]).objects.values() if not str(o["id"]).startswith("T"))}
            if same:
                c = same[0]
                st_a, _, chk = A14.apply_chosen14(sc7, states[base_id], c, hist)
                st_l, alog = SW.apply_edits(sc7, SW.State.from_json(states[base_id]), c["ops"])
                row.update(cand_ops=P3.ops_text(c["ops"]), apply14=chk, legacy_applied_all=all(l["result"] == "applied" for l in alog), legacy_same_state_key=_sk(st_l) == sk_saved,
                           cand_ids=sorted(o["id"] for o in SW.State.from_json(c["state"]).objects.values() if not str(o["id"]).startswith("T")))
            h7.append(row)
        out["saved_h7_history"] = h7
        crit["v13 H2-7 の履歴の 3 回の遷移で、保存した次案と同じ物理配置の候補があり、その候補の内容の鍵（ID を含む）と apply_chosen14 の結果が一致"] = all(r_["n_same_physical"] >= 1 and r_["same_state_key_with_ids"] and r_.get("apply14", {}).get("ok") for r_ in h7)
        # 保存例: v13 H2-2 の 35 対話（pipeline13 の選択候補の配置と、旧来の適用の後の配置）
        tasks = [(pi, v) for pi in range(len(H.PAIRS)) for v in H.VARIANTS]
        _h22_task(tasks[0])
        with Pool(a.procs) as pool:
            res = pool.map(_h22_task, tasks, chunksize=1)
        rows = [dict(r_, pair=f"{H.PAIRS[pi][0]}|{H.PAIRS[pi][1]}", variant=v) for pi, v, rr in res for r_ in rr]
        out["saved_h22_dialogues"] = {"n_dialogues": len(res), "n_transitions": len(rows), "n_physical_mismatch": sum(1 for r_ in rows if not r_["same_physical"]),
                                      "n_state_key_mismatch": sum(1 for r_ in rows if not r_["same_state_key"]), "n_not_applied_all": sum(1 for r_ in rows if r_["applied_all"] is False),
                                      "mismatch_rows": [r_ for r_ in rows if not r_["same_state_key"] or r_["applied_all"] is False][:20]}
        crit["v13 H2-2 の 35 対話: 選択候補の配置と旧来の適用の後の配置の不一致を数えた（範囲を記録）"] = out["saved_h22_dialogues"]["n_transitions"] > 0
        # 配置図: 確定配置から生成し、記録と照合
        import spatial_step2_pw_report as RP
        import spatial_step2_pw_v3_report as V3R
        plt = RP._plt()
        img_dir = K.RUN14 / "apply/public_figures"
        imgs = {}
        for pid, stj in states.items():
            row1 = RD14.render_public(sc7, stj, img_dir / f"H2-7_{pid}.png", f"公開の配置 {pid}" if pid != "P000" else "公開の初期配置 P000", V3R.draw_env, plt, G13.Scene13)
            row2 = RD14.render_public(sc7, stj, img_dir / f"H2-7_{pid}.again.png", f"公開の配置 {pid}" if pid != "P000" else "公開の初期配置 P000", V3R.draw_env, plt, G13.Scene13)
            (img_dir / f"H2-7_{pid}.again.png").unlink()
            row1["path"] = str(Path(row1["path"]).relative_to(K.RUN14))
            imgs[pid] = {"row": row1, "reproducible_bytes": row1["sha256"] == row2["sha256"]}
        demo = P13.apply13(sc, P13.apply13(sc, st0, [_A("VG_g3_1_185"), _A("RF_VG_g3_1_185", "roof")])["state"], [_A("ST_N04_in", "stage"), _A("TB_K_T1", "table")])["state"]
        rowd = RD14.render_public(sc, demo, img_dir / "demo_roof_bench_stage_table.png", "公開の配置（屋根の下のベンチ・支柱・ステージの向き・机）", V3R.draw_env, plt, G13.Scene13)
        rowd["path"] = str(Path(rowd["path"]).relative_to(K.RUN14))
        imgs["demo_roof_bench_stage_table"] = {"row": rowd}
        chk = {pid: RD14.check_image(dict(v["row"], path=str(K.RUN14 / v["row"]["path"])), states[pid], sc7) for pid, v in imgs.items() if pid in states}
        out["images"] = {"rows": imgs, "check_at_presentation": chk, "image_condition": RD14.IMAGE_CONDITION14, "render_version": RD14.RENDER14_VERSION,
                         "not_drawn": "評価側の範囲（中央の円）・評価結果・方式名・達成判定・置き場の印", "titles": "公開の案のラベルだけ（既存の図の公開の測定値の行は従来どおり）",
                         "change_points_if_image_kind_changes": ["render14.render_public（図の生成）", "本人役の入力（persona_input の public に付ける画像の一覧）", "送信前監査（偽通信の本文の画像の数・ハッシュの照合）", "費用の見積もり（画像の枚数・解像度・detail）"]}
        crit["配置図: 確定配置から生成し、同じ配置の再描画で同じバイト列、記録の内容の鍵・環境の鍵・描画の版が提示時の配置と一致"] = all(v.get("reproducible_bytes") for k_, v in imgs.items() if k_ in states) and all(all(c.values()) for c in chk.values())
        out["three_d_note"] = "3D 描画・Unity・3D 画像の対話は行っていない。確定配置（物体 ID・種類・位置・向き・置き場）と公開環境の定義（registry13 の寸法・屋根の被覆と支柱の形・領域の形）から、事後の説明画像を作る材料は揃っている（寸法・形は registry13 の定義の参照）"
        res_ = K.head("V14-6", "artificial（場面の対照）と posthoc（v13 の保存例）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="v13 の原出力は変えていない。H2-2 は保存された対話の再実行（pipeline13・同じ入力）で、選択候補の配置と、旧来の適用の後の配置を比べた")
        u.save("apply/k6_apply.json", res_)
        u.criteria = crit
        u.findings = [f"H2-7 履歴: { [(r_['transition'], r_['n_same_physical'], bool(r_['same_state_key_with_ids'])) for r_ in h7] }",
                      f"H2-2: 遷移 {out['saved_h22_dialogues']['n_transitions']}、物理配置の不一致 {out['saved_h22_dialogues']['n_physical_mismatch']}、ID を含む不一致 {out['saved_h22_dialogues']['n_state_key_mismatch']}、一部不成立 {out['saved_h22_dialogues']['n_not_applied_all']}"]
        u.unverified = ["本比較の全場面（2×3・3×4）での適用の一致", "画像の見た目の判読（研究者の目視は未実施。自動の照合はバイト列と記録だけ）"]
    K.show(crit)


COMMANDS = {"k3_meaning": cmd_k3_meaning, "k4_iprime": cmd_k4_iprime, "k5_scale": cmd_k5_scale, "k6_apply": cmd_k6_apply}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
