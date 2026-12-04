"""長い複数要求系列での履歴圧縮の品質・費用診断。版: nextver-compress-long-v1（2026-12-04 第1段階: 無料の試算・最小修正・系列設計・検査・設計固定）

第1段階（API なし。PLAZA_API_DISABLED=1 で実行）:
  retention       意味・値・対象・範囲・課題/期限・有効性・原文までの保持検査（compress-v1 の短系列の実際の推定状態、v1 と v2 のメモリ）
  rebuild-short   旧短系列の C の入力を compress-mem-v2 で無料で再構成し、どの入力が変わったかを記録（品質は未確認）
  fake-histories  長系列を偽の解釈器（nextver_fake_long。仮状態）で通し、構造・長さ・窓・候補の被覆を検査する
  points          各選択時点（提示案ごと）の最終 payload を K（固定）・H（F の全履歴）・R（窓）・M（メモリ）へ分解する
  costs           接頭履歴ごとの累積の選択費用の削減と、累積の状態形成費用（3 つの配分）・キャッシュの感度・窓の延長の参考値
  freeze-design   設計の固定（系列・評価時点・採点・窓とメモリの規則・群・分母・反復・失敗の扱い・費用の推定方法・開始判断）
  stage2-estimate 第2段階の呼び出し数・費用・時間の見積もり（台帳は読み取りだけ）
第2段階（承認後。approvals.compress_long_stage2 が無ければ実API を呼ばない）:
  histories        長系列の実LLM の解釈による状態形成（発話ごとに送信の上限を台帳から数える）
  opportunities    機会の表と系列生成の後の固定（これだけでは検査の合格としない）
  check-inputs     実状態・最終入力の検査（予定 8 時点を保つ。構造の欠陥があれば選択を始めない）
  check-short      短系列の旧 F・R（と入力不変の 2 機会の旧 C）の送信本文の一致
  freeze-preselect 選択の前の固定（全セルの payload・検査結果・残りの費用と上限の再見積もり）
  select / select-short / report   長系列の F・R・C と、短系列の C v2・F の時期差の確認
運用・集計の修正（2026-12-04 第2段階の前）: 送信の上限（SendGuard）、選択の開始条件（検査・固定）、短系列の集計で旧 C を広く補わない。
学習方式・compress-v2・系列・配置・候補生成・窓・プロンプト・評価条件・採点の規則は変えていない（設計の固定の追補に記録）。
これは制御された人工系列の固定履歴診断で、自然発話の利用者役・閉ループの訂正負担・人への有効性の評価ではない。
"""
import argparse
import copy
import csv
import json
import math
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens               # noqa: E402
from plaza_backend.nextver import compress as CP1                          # noqa: E402
from plaza_backend.nextver import compress_v2 as CP2                       # noqa: E402
from plaza_backend.nextver import gated_v2 as GD2                          # noqa: E402
from plaza_backend.nextver import presentation as PR                       # noqa: E402
from plaza_backend.nextver import selector as SEL                          # noqa: E402
from plaza_backend.nextver.interpreter import PROMPT_V6                    # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                # noqa: E402
from plaza_backend.selectors import SelectorError                          # noqa: E402
import nextver_compress as CPX                                              # noqa: E402
import nextver_seqdiag as SQ                                                # noqa: E402

VERSION = "nextver-compress-long-v1"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
CV = NV / "compress_v1"
CL = NV / "compress_long_v1"
SPEC_LONG = CL / "long_sequences_v1.json"
SHORT_OPPS = CV / "nv15-compress-hist-1" / "opportunities.jsonl"
SHORT_HIST = CV / "nv15-compress-hist-1"
SHORT_SEL = CV / "nv15-compress-sel-1"
CAL = CPX.CAL
CONDS = ("F", "R", "C")
REPEATS = 2
MODS = {"v1": CP1, "v2": CP2}
UTTER_KINDS = ("request", "correction", "evaluation", "scope_answer")
DIMS = ("present", "meaning_value", "object_tree", "scope", "task_turn", "validity", "source")
DIMS_JA = {"present": "メモリにある（ID）", "meaning_value": "意味と値", "object_tree": "対象と参照木", "scope": "既知の適用範囲",
           "task_turn": "課題・要求系列（手番）・期限", "validity": "撤回・置換・例外による有効性", "source": "原文と証拠への対応"}
# キャッシュの感度分析の前提（未確認。提供元の実際の規則・割引率は確認していない）
CACHE_MIN_TOKENS, CACHE_BLOCK = 1024, 128
CACHE_DISCOUNTS = (0.5, 0.9)
FRAME_PREFIX = "nv15-cmplong"
# 第2段階の実送信の上限（利用者の指示 2026-12-04。承認の記録 approvals.compress_long_stage2 と同じ値。偽の通信の検査でも同じ値を使う）
STAGE2_CAPS = {"interpreter": 85, "ab_selector": 94, "total": 180, "extra_retries": 4, "max_sends_per_key": 2}
FORBIDDEN_KEYS = ("truth", "restricted", "group", "needed", "opportunity")
FREEZE_FILES = ["plaza_backend/nextver/compress_v2.py", "plaza_backend/nextver/compress.py", "plaza_backend/nextver/gate_v2.py",
                "plaza_backend/nextver/gated_v2.py", "plaza_backend/nextver/gate.py", "plaza_backend/nextver/gated.py",
                "plaza_backend/nextver/history_control.py", "plaza_backend/nextver/stated.py", "plaza_backend/nextver/lang.py",
                "plaza_backend/nextver/interpreter.py", "plaza_backend/nextver/selector.py", "plaza_backend/nextver/presentation.py",
                "plaza_backend/nextver/session.py", "plaza_backend/nextver/evaluation.py", "plaza_backend/llm_client.py",
                "plaza_backend/llm_interpreter.py", "plaza_backend/session.py", "plaza_backend/planner.py", "plaza_backend/distance_pref.py",
                "analysis/nextver_compress_long.py", "analysis/nextver_compress.py", "analysis/nextver_seqdiag.py", "analysis/dist_sim.py",
                "analysis/d_recorder.py", "config/config_v15_dev.json"]


def _jsonl(p):
    return SQ._jsonl(p)


def _append(p, rec):
    SQ._append(p, rec)


def _write_jsonl(p, rows):
    Path(p).write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows), encoding="utf-8")


def _write_json(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def est(payload):
    return round(estimate_tokens(payload, 2.5) * CAL)


def est_text(s):
    return round(len(s.encode("utf-8")) / 2.5 * CAL)


def builder(cfg):
    return GD2.GateSelector(cfg, api_key="build-not-real")


def cfg_free(run_id="nv15-compress-long-check"):
    return apply_profile_v15(load_config(SQ.CONFIG), "evaluation_sol", run_id=run_id)


# ===================================================================== 1. 保持検査（意味・値・範囲・期限まで）
def needed_items(snap, w0):
    g, st = snap["gate"], snap["state"] or {}
    si = {x["statement_id"]: x for x in snap.get("stated_items") or []}
    dpe = {e["evidence_id"]: e for e in snap.get("dp_evidence") or []}
    rturn = CP2._turn_of_request(snap)
    rows = []
    for v in g.get("valid") or []:
        if v["type"] == "stated":
            s = si.get(v["statement_id"])
            rows.append({"kind": "V_stated", "id": v["statement_id"], "src": s, "turn": (s or {}).get("turn")})
        else:
            for eid in v.get("evidence_ids") or []:
                e = dpe.get(eid)
                rows.append({"kind": "V_evaluation", "id": eid, "src": e, "turn": rturn.get((e or {}).get("request_id"))})
    for x in st.get("uncertain") or []:
        if x.get("kind") == "stated_scope_unknown":
            rows.append({"kind": "held_stated", "id": x.get("id"), "src": si.get(x.get("id")), "turn": x.get("turn")})
        elif x.get("kind") == "evaluation_scope_unknown":
            e = dpe.get(x.get("evidence_id"))
            rows.append({"kind": "held_evaluation", "id": x.get("evidence_id"), "src": e, "turn": rturn.get((e or {}).get("request_id"))})
    for r in g.get("restrictions") or []:
        rows.append({"kind": "R", "id": r["statement_id"], "src": si.get(r["statement_id"]), "rrow": r, "turn": r.get("turn")})
    for r in rows:
        r["dropped_by_window"] = isinstance(r["turn"], int) and r["turn"] < w0
    return rows


def _scope_eq(mem_scope, src_scope):
    if not isinstance(mem_scope, dict) or not isinstance(src_scope, dict):
        return False
    return all(mem_scope.get(k) == src_scope.get(k) for k in ("objects", "duration", "exception"))


def _num_ok(row, src):
    v = src.get("value") or {}
    if row.get("range_m") is not None:
        return [round(float(x), 3) for x in row["range_m"]] == [round(float(v.get("a_m")), 3), round(float(v.get("b_m")), 3)]
    if row.get("value_m") is not None:
        return round(float(row["value_m"]), 3) == round(float(v.get("a_m") if v.get("a_m") is not None else v.get("b_m")), 3)
    return True


def check_item(it, mem, about_tree):
    """1 つの必要情報について、メモリでの保持を次元ごとに判定する（True／False／None＝対象外）。"""
    src = it.get("src") or {}
    mem = mem or {}
    prefs = {p["id"]: p for p in mem.get("preferences") or []}
    evs = {e["id"]: e for e in ((mem.get("evaluation_constraints") or {}).get("evaluations") or [])}
    unc = {u.get("id"): u for u in mem.get("uncertain") or [] if u.get("id")}
    res = {k: None for k in DIMS}
    k = it["kind"]
    if k == "R":
        rr = it["rrow"]
        rows = {r["id"]: r for r in mem.get("restrictions") or []}
        visible = not it["dropped_by_window"]
        if visible:
            row = rows.get(it["id"])
            res["present"] = row is not None
            if row:
                res["meaning_value"] = row.get("value") == rr.get("value_text") and row.get("meaning") is not None and row.get("restriction") == rr.get("kind_ja")
                res["object_tree"] = row.get("about_object") == rr.get("about_object") and about_tree == rr.get("reference_tree")
                res["scope"] = (row.get("scope_said") == rr.get("scope_span")) if rr.get("scope_span") else True
                res["task_turn"] = row.get("task") == rr.get("task") and row.get("turn") == rr.get("turn")
                res["validity"] = it["id"] not in prefs and it["id"] not in unc
                res["source"] = row.get("said") == rr.get("source_span")
        else:
            txt_vals = [p.get("value") for p in prefs.values()] + [u.get("value") for u in unc.values()]
            res["validity"] = it["id"] not in prefs and it["id"] not in unc and it["id"] not in rows and rr.get("value_text") not in txt_vals
        return res
    if k == "V_stated":
        row = prefs.get(it["id"])
        res["present"] = row is not None
        if row:
            res["meaning_value"] = row.get("meaning") == CP1.MEANING_JA.get(src.get("source_kind")) and row.get("value") == src.get("value_text") and _num_ok(row, src)
            res["object_tree"] = row.get("about_object") == src.get("target_object_id") and about_tree == src.get("reference_object_id")
            res["scope"] = _scope_eq(row.get("scope"), src.get("scope"))
            res["task_turn"] = row.get("task") == src.get("task_id") and row.get("turn") == src.get("turn")
            res["validity"] = src.get("status") == "active" and it["id"] not in unc
            res["source"] = row.get("said") == src.get("source_span")
        return res
    if k == "V_evaluation":
        row = evs.get(it["id"])
        res["present"] = row is not None
        if row:
            sc = src.get("scope") or {}
            msc = row.get("scope") or {}
            res["meaning_value"] = row.get("evaluation") == CP1.EVAL_JA.get(src.get("feedback_kind")) and \
                abs(float(row.get("distance_of_presented_proposal_m")) - round(float(src.get("distance_m")), 2)) <= 0.005
            res["object_tree"] = row.get("about_object") == src.get("target_object_id") and about_tree == src.get("reference_object_id")
            res["scope"] = msc.get("kind") == sc.get("kind") and (not sc.get("confirmed_by") or sc["confirmed_by"] in str(msc.get("confirmed_by")))
            res["task_turn"] = row.get("task") == src.get("task_id") and row.get("turn") == it.get("turn")
            res["validity"] = src.get("status") == "active"
            res["source"] = row.get("said") == src.get("source_span")
        return res
    if k == "held_stated":
        row = unc.get(it["id"])
        res["present"] = row is not None
        if row:
            res["meaning_value"] = row.get("meaning") == CP1.MEANING_JA.get(src.get("source_kind")) and row.get("value") == src.get("value_text")
            res["object_tree"] = row.get("about_object") == src.get("target_object_id") and about_tree == src.get("reference_object_id")
            res["scope"] = _scope_eq(row.get("scope"), src.get("scope"))
            res["task_turn"] = row.get("task") == src.get("task_id") and row.get("turn") == src.get("turn")
            res["validity"] = src.get("status") == "active" and it["id"] not in prefs
            res["source"] = row.get("said") == src.get("source_span")
        return res
    if k == "held_evaluation":
        row = unc.get(it["id"])
        res["present"] = row is not None
        if row:
            res["meaning_value"] = row.get("evaluation") == CP1.EVAL_JA.get(src.get("feedback_kind")) and \
                abs(float(row.get("distance_of_presented_proposal_m")) - round(float(src.get("distance_m")), 2)) <= 0.005
            res["object_tree"] = row.get("about_object") == src.get("target_object_id") and about_tree == src.get("reference_object_id")
            res["scope"] = True      # 範囲が言われていないこと自体は why で示す
            res["task_turn"] = row.get("task") == src.get("task_id") and row.get("turn") == it.get("turn")
            res["validity"] = src.get("status") == "active" and it["id"] not in evs
            res["source"] = row.get("said") == src.get("source_span")
        return res
    return res


def extra_rows(mem, items):
    """メモリにあるが、必要情報（有効な V・保留・窓に見える R）に対応しない行（古い・失効した情報の混入）。"""
    if not mem:
        return []
    ok_pref = {i["id"] for i in items if i["kind"] == "V_stated"}
    ok_ev = {i["id"] for i in items if i["kind"] == "V_evaluation"}
    ok_unc = {i["id"] for i in items if i["kind"] in ("held_stated", "held_evaluation")}
    ok_r = {i["id"] for i in items if i["kind"] == "R" and not i["dropped_by_window"]}
    out = [("preference", p["id"]) for p in mem.get("preferences") or [] if p["id"] not in ok_pref]
    out += [("evaluation", e["id"]) for e in ((mem.get("evaluation_constraints") or {}).get("evaluations") or []) if e["id"] not in ok_ev]
    out += [("uncertain", u.get("id")) for u in mem.get("uncertain") or [] if u.get("id") and u["id"] not in ok_unc]
    out += [("restriction", r["id"]) for r in mem.get("restrictions") or [] if r["id"] not in ok_r]
    return out


def retention(snap, mod):
    w0, _ = CP1.window_start(snap)
    mem, rec = mod.build_memory(snap, w0)
    about_tree = ((mem or {}).get("about") or {}).get("reference_tree_id") or (snap["state"] or {}).get("about", {}).get("reference_tree_id")
    items = needed_items(snap, w0)
    out = []
    for it in items:
        c = check_item(it, mem, about_tree)
        appl = [d for d in DIMS if c[d] is not None]
        out.append({"kind": it["kind"], "id": it["id"], "turn": it["turn"], "dropped_by_window": it["dropped_by_window"], "checks": c,
                    "full": all(c[d] for d in appl) if appl else None})
    return out, extra_rows(mem, items), mem, w0


def summarize_retention(rows):
    def agg(sel):
        n = len(sel)
        d = {DIMS_JA[k]: f"{sum(1 for r in sel if r['checks'][k])}/{sum(1 for r in sel if r['checks'][k] is not None)}" for k in DIMS}
        return {"items": n, "full_retention": sum(1 for r in sel if r["full"]), "by_dimension": d}
    nonr = [r for r in rows if r["kind"] != "R"]
    return {"needed_nonR_all": agg(nonr), "needed_nonR_dropped_by_window": agg([r for r in nonr if r["dropped_by_window"]]),
            "R_visible": agg([r for r in rows if r["kind"] == "R" and not r["dropped_by_window"]]),
            "R_hidden_not_reappearing": f"{sum(1 for r in rows if r['kind'] == 'R' and r['dropped_by_window'] and r['checks']['validity'])}/"
                                        f"{sum(1 for r in rows if r['kind'] == 'R' and r['dropped_by_window'])}"}


def cmd_retention(a):
    opps = [o for o in _jsonl(a.opportunities) if o.get("reached")]
    out, summ = [], {}
    for name, mod in MODS.items():
        allrows, extras = [], 0
        for o in opps:
            rows, ex, mem, w0 = retention(o["snapshot"], mod)
            extras += len(ex)
            for r in rows:
                out.append({"version": name, "opp_id": o["opp_id"], "window_start": w0, **r})
            allrows += rows
        summ[name] = {**summarize_retention(allrows), "extra_rows_in_memory": extras}
    _write_jsonl(a.out, out)
    summ["note"] = ("v1 の「18/18 保持」は主に ID の残存の確認。ここでは ID に加え、意味と値・対象と参照木・既知の適用範囲・課題と手番・有効性・原文を照合した。"
                    "照合先は状態の元の記録（stated_items・dp_evidence・gate の R）で、元データに無い情報は要求しない")
    _write_json(a.summary, summ)
    print(json.dumps(summ, ensure_ascii=False, indent=1))


# ===================================================================== 2. 旧短系列の v2 入力の再構成
def _mem_diff(m1, m2):
    if m1 is None and m2 is None:
        return []
    if (m1 is None) != (m2 is None):
        return ["memory_null_changed"]
    diffs = []
    for sec in ("preferences", "restrictions", "uncertain"):
        k1 = sorted({k for r in m1.get(sec) or [] for k in r})
        k2 = sorted({k for r in m2.get(sec) or [] for k in r})
        if k1 != k2:
            diffs.append(f"{sec}: +{sorted(set(k2) - set(k1))}")
    e1 = (m1.get("evaluation_constraints") or {}).get("evaluations") or []
    e2 = (m2.get("evaluation_constraints") or {}).get("evaluations") or []
    k1, k2 = sorted({k for r in e1 for k in r}), sorted({k for r in e2 for k in r})
    if k1 != k2:
        diffs.append(f"evaluations: +{sorted(set(k2) - set(k1))}")
    return diffs


def cmd_rebuild_short(a):
    cfg = cfg_free()
    sel = builder(cfg)
    opps = [o for o in _jsonl(a.opportunities) if o.get("reached")]
    old = {r["cell"]: r for r in _jsonl(SHORT_SEL / "selections.jsonl")}
    rows = []
    for o in opps:
        sn = o["snapshot"]
        pays = {}
        for name, mod in MODS.items():
            for c in CONDS:
                cc, ss, _ = mod.condition_input(c, sn)
                pays[(name, c)] = sel.api_payload(cc, ss)
        h = {k: GD2.payload_hash(v) for k, v in pays.items()}
        m1 = CP1.condition_input("C", sn)[1]
        m2 = CP2.condition_input("C", sn)[1]
        old_sha = {c: {old.get(f"{o['opp_id']}|{c}|r{r}", {}).get("payload_sha") for r in range(REPEATS)} for c in CONDS}
        rows.append({"opp_id": o["opp_id"], "group": o["group"], "truth": o.get("truth"),
                     "F_same_v1_v2": h[("v1", "F")] == h[("v2", "F")], "R_same_v1_v2": h[("v1", "R")] == h[("v2", "R")],
                     "C_changed": h[("v1", "C")] != h[("v2", "C")],
                     "F_matches_saved_selection_payload": old_sha["F"] == {h[("v2", "F")]},
                     "R_matches_saved_selection_payload": old_sha["R"] == {h[("v2", "R")]},
                     "C_v1_matches_saved_selection_payload": old_sha["C"] == {h[("v1", "C")]},
                     "memory_diff": _mem_diff(m1, m2), "est_tokens": {"C_v1": est(pays[("v1", "C")]), "C_v2": est(pays[("v2", "C")]),
                                                                       "F": est(pays[("v2", "F")]), "R": est(pays[("v2", "R")])},
                     "C_v2_payload_sha": h[("v2", "C")],
                     "v1_C_success": [old.get(f"{o['opp_id']}|C|r{r}", {}).get("success") for r in range(REPEATS)],
                     "v1_F_success": [old.get(f"{o['opp_id']}|F|r{r}", {}).get("success") for r in range(REPEATS)]})
    _write_jsonl(a.out, rows)
    changed = [r for r in rows if r["C_changed"]]
    meas = [float(x["cost_usd"]) for x in old.values() if x.get("cond") == "C" and x.get("status") == "ok"]
    per_cell = sum(meas) / max(len(meas), 1)
    ratio = sum(r["est_tokens"]["C_v2"] for r in changed) / max(sum(r["est_tokens"]["C_v1"] for r in changed), 1)
    summ = {"opportunities": len(rows), "F_R_identical_v1_v2": all(r["F_same_v1_v2"] and r["R_same_v1_v2"] for r in rows),
            "F_R_match_saved_selection_payloads": all(r["F_matches_saved_selection_payload"] and r["R_matches_saved_selection_payload"] for r in rows),
            "C_v1_matches_saved": all(r["C_v1_matches_saved_selection_payload"] for r in rows),
            "C_changed": [r["opp_id"] for r in changed], "C_unchanged": [r["opp_id"] for r in rows if not r["C_changed"]],
            "memory_diffs": dict(Counter(d for r in rows for d in r["memory_diff"])),
            "mean_est_tokens_C_v1_changed": round(sum(r["est_tokens"]["C_v1"] for r in changed) / max(len(changed), 1), 1),
            "mean_est_tokens_C_v2_changed": round(sum(r["est_tokens"]["C_v2"] for r in changed) / max(len(changed), 1), 1),
            "stage2_short_recheck": {
                "rule": "C の入力が v2 で変わった機会すべて（失敗したセルだけを選ばない）× 2 回。F・R は入力がバイト一致なので compress-v1 の選択を再利用する",
                "cells_C_v2": len(changed) * REPEATS, "optional_F_drift_check_cells": len(changed),
                "reuse": ["compress-v1 の履歴・状態（再解釈しない）", "F・R の選択 64 セル（payload のハッシュが保存した選択の本文と一致）",
                          "機会の表・真値・制限帯・採点の規則"],
                "cost_estimate_usd": {"C_v2_cells": round(len(changed) * REPEATS * per_cell * ratio, 4),
                                      "optional_F_drift": round(len(changed) * per_cell * 1.05, 4)},
                "basis": f"compress-v1 の C の 1 セルの実測平均 ${per_cell:.6f} × v2/v1 の推定入力比 {ratio:.3f}（F は C の約 1.05 倍）"},
            "note": "再構成しただけで、v2 の品質は未確認。旧短系列の C 25/28 は v1 の結果として保持する"}
    _write_json(a.summary, summ)
    print(json.dumps(summ, ensure_ascii=False, indent=1))


# ===================================================================== 3. 入力の分解（K・H・R・M）
def parts(snap, mod, sel):
    cF, sF, _ = mod.condition_input("F", snap)
    cR, sR, iR = mod.condition_input("R", snap)
    cC, sC, iC = mod.condition_input("C", snap)
    pF, pR, pC = sel.api_payload(cF, sF), sel.api_payload(cR, sR), sel.api_payload(cC, sC)
    cK = copy.deepcopy(cF)
    cK["dialogue_history"], cK["presented_proposals"] = [], []
    pK = sel.api_payload(cK, None)
    cK0 = copy.deepcopy(cK)
    cK0["candidates"] = []
    pK0 = sel.api_payload(cK0, None)
    eF, eR, eC, eK, eK0 = est(pF), est(pR), est(pC), est(pK), est(pK0)
    sys_t = est({"messages": [pF["messages"][0]]})
    w0 = iR["window"]["window_start"]
    return {"est": {"K": eK, "H": eF - eK, "R": eR - eK, "M": eC - eR, "F": eF, "Rp": eR, "C": eC,
                    "K_system": sys_t, "K_candidates": eK - eK0, "K_other": eK0 - sys_t},
            "n_candidates": len(cF["candidates"]), "turns_F": len(cF["dialogue_history"]), "turns_R": len(cR["dialogue_history"]),
            "presented_F": len(cF.get("presented_proposals") or []), "presented_R": len(cR.get("presented_proposals") or []),
            "window": iR["window"], "memory_rec": iC.get("memory"), "memory": sC, "payloads": {"F": pF, "R": pR, "C": pC},
            "facts_same": all(json.loads(pF["messages"][1]["content"])[k] == json.loads(pR["messages"][1]["content"])[k]
                              for k in ("current_request", "objects", "site", "reference_tree_id", "candidates")),
            "R_C_only_state": SEL.payloads_differ_only_in_state(pR, pC)[0],
            "leak": [x["turn"] for x in cR["dialogue_history"] if x["turn"] < w0] +
                    [p["description_turn"] for p in cR.get("presented_proposals") or [] if p["description_turn"] < w0],
            "F_within_80": len(cF["dialogue_history"]) <= 80, "F_truncated": len(snap["common"]["dialogue_history"]) > 80}


def calibrate(opps_path=SHORT_OPPS, sel_path=SHORT_SEL / "selections.jsonl"):
    """compress-v1 の短系列（実測の入力トークン）から、推定の部分ごとの補正比を求める。v1 のメモリで測る。"""
    cfg = cfg_free()
    sel = builder(cfg)
    meas = defaultdict(list)
    for r in _jsonl(sel_path):
        if r.get("status") == "ok":
            meas[(r["opp_id"], r["cond"])].append(r["prompt_tokens"])
    rows = []
    for o in _jsonl(opps_path):
        if not o.get("reached"):
            continue
        p = parts(o["snapshot"], CP1, sel)
        m = {c: statistics.mean(meas[(o["opp_id"], c)]) for c in CONDS}
        rows.append((o["opp_id"], p["est"], m))
    sH = sum(m["F"] - m["R"] for _, e, m in rows) / sum(e["F"] - e["Rp"] for _, e, m in rows)
    sM = sum(m["C"] - m["R"] for _, e, m in rows) / sum(e["C"] - e["Rp"] for _, e, m in rows)
    sK = sum(m["R"] - sH * e["R"] for _, e, m in rows) / sum(e["K"] for _, e, m in rows)
    resid = [abs((sK * e["K"] + sH * e["H"]) - m["F"]) / m["F"] for _, e, m in rows]
    return {"ratio_K": round(sK, 4), "ratio_history": round(sH, 4), "ratio_memory": round(sM, 4), "n": len(rows),
            "F_abs_rel_error_mean": round(statistics.mean(resid), 4), "F_abs_rel_error_max": round(max(resid), 4),
            "method": "実測の入力トークン（compress-v1 の 16 機会 × F・R・C、2 回の平均）と推定（estimate_tokens×0.791）の差分から、"
                      "履歴（F−R）、メモリ（C−R）、固定部分（R − 履歴の窓）の補正比を別々に求めた。tokenizer は使っていない"}


def calibrated(e, cal):
    K, H, R, M = cal["ratio_K"] * e["K"], cal["ratio_history"] * e["H"], cal["ratio_history"] * e["R"], cal["ratio_memory"] * e["M"]
    F, C, Rp = K + H, K + R + M, K + R
    need = (0.3 * K + 0.3 * R + M) / 0.7
    return {"K": round(K), "H": round(H), "R": round(R), "M": round(M), "F": round(F), "C": round(C), "Rp": round(Rp),
            "reduction_C_vs_F": round(1 - C / F, 4), "reduction_R_vs_F": round(1 - Rp / F, 4), "dropped_D": round(H - R),
            "D_needed_for_30pct": round(need), "meets_30pct": (H - R) >= need,
            "K_share_of_F": round(K / F, 3), "H_share_of_F": round(H / F, 3)}


# ===================================================================== 4. 選択時点（提示案ごと）の抽出
def session_points(run_dir, seq_id, session_id, req_of=None):
    """1 系列の全選択時点（candidates_generated ごと）と、その時点までの利用者の発話数（＝解釈器の呼び出し数）。"""
    run = Path(run_dir)
    ev = _jsonl(run / "sessions" / session_id / "events.jsonl")
    tr = [t for t in _jsonl(run / "transcripts.jsonl") if t.get("session_id") == session_id]
    utt = [t for t in tr if t.get("kind") in UTTER_KINDS]
    idx = {}
    for i, t in enumerate(utt):
        if t.get("request_id"):
            idx.setdefault(t["request_id"], i + 1)
    pts = []
    for e in ev:
        if e.get("event_type") != "candidates_generated":
            continue
        snap = (((e.get("selection") or {}).get("meta") or {}).get("eval_snapshot"))
        if snap is None:
            continue
        rid = e.get("request_id")
        t = next((x for x in utt if x.get("request_id") == rid), {})
        pts.append({"seq_id": seq_id, "session_id": session_id, "request_id": rid, "req": t.get("req"), "utt_kind": t.get("kind"),
                    "interp_calls_upto": idx.get(rid), "snapshot": snap})
    return pts, len(utt)


def collect_points(run_dir, spec, opps_path=None):
    run = Path(run_dir)
    prog = {p["seq_id"]: p for p in _jsonl(run / "progress.jsonl") if p["status"] == "done"}
    opp_rid = {}
    if opps_path and Path(opps_path).exists():
        for o in _jsonl(opps_path):
            if o.get("reached"):
                opp_rid[o["request_id"]] = o
    out, n_utt = [], {}
    for seq in spec["sequences"]:
        p = prog.get(seq["seq_id"])
        if not p:
            continue
        pts, n = session_points(run_dir, seq["seq_id"], p["session_id"])
        n_utt[seq["seq_id"]] = n
        req_opp = {st["req"]: st.get("opportunity") for st in seq["steps"] if st.get("req")}
        for j, x in enumerate(pts):
            x["index"] = j
            x["opportunity"] = req_opp.get(x["req"]) if x.get("utt_kind") == "request" else None
            if x["request_id"] in opp_rid:
                x["opportunity"] = opp_rid[x["request_id"]]["opportunity"]
            out.append(x)
    return out, n_utt


def point_rows(points, cal, sel, spec=None):
    opp_meta = {}
    if spec:
        for seq in spec["sequences"]:
            for k, v in seq["opportunities"].items():
                opp_meta[(seq["seq_id"], k)] = v
    rows = []
    for x in points:
        sn = x["snapshot"]
        p = parts(sn, CP2, sel)
        c = calibrated(p["est"], cal)
        ret, extra, mem, w0 = retention(sn, CP2)
        hidden_vals = [r["value_text"] for r in sn["gate"].get("restrictions") or [] if not (isinstance(r.get("turn"), int) and r["turn"] >= w0)]
        mem_txt = json.dumps(mem, ensure_ascii=False) if mem else ""
        meta = opp_meta.get((x["seq_id"], x.get("opportunity"))) if x.get("opportunity") else None
        rows.append({"seq_id": x["seq_id"], "index": x["index"], "req": x["req"], "utt_kind": x["utt_kind"], "opportunity": x.get("opportunity"),
                     "group": (meta or {}).get("group"), "truth": (meta or {}).get("truth"), "restricted": (meta or {}).get("restricted"),
                     "interp_calls_upto": x["interp_calls_upto"], "target": (sn.get("ctx") or {}).get("target_id"), "branch": sn["gate"]["branch"],
                     "turns_F": p["turns_F"], "turns_R": p["turns_R"], "presented_F": p["presented_F"], "presented_R": p["presented_R"],
                     "n_candidates": p["n_candidates"], "est": p["est"], "cal": c, "window": p["window"], "memory_rec": p["memory_rec"],
                     "facts_same": p["facts_same"], "R_C_only_state": p["R_C_only_state"], "leak": p["leak"], "F_within_80": p["F_within_80"],
                     "F_truncated": p["F_truncated"], "retention": ret, "memory_extra_rows": extra,
                     "hidden_restriction_values_in_memory": [v for v in hidden_vals if v and v in mem_txt],
                     "_payloads": p["payloads"], "_hist": sn["common"]["dialogue_history"], "_presented": sn["common"].get("presented_proposals") or []})
    return rows


# ===================================================================== 5. 窓の延長の参考値（M と同じトークン予算）
def window_extension(row, cal):
    h, pres = row["_hist"], row["_presented"]
    w0 = row["window"]["window_start"]
    budget = row["cal"]["M"]
    older = sorted({x["turn"] for x in h if x["turn"] < w0}, reverse=True)
    used, added, new_start = 0.0, 0, w0
    for t in older:
        tok = sum(est_text(json.dumps(x, ensure_ascii=False)) for x in h if x["turn"] == t) + \
            sum(est_text(json.dumps(p, ensure_ascii=False)) for p in pres if p.get("description_turn") == t)
        tok *= cal["ratio_history"]
        if used + tok > budget:
            break
        used += tok
        added += 1
        new_start = t
    need = [r["turn"] for r in row["retention"] if r["kind"] != "R" and isinstance(r["turn"], int)]
    oldest = min(need) if need else None
    return {"memory_tokens": budget, "extra_turns": added, "extended_window_start": new_start, "oldest_needed_turn": oldest,
            "reaches_all_needed": (oldest is None) or oldest >= new_start, "dropped_turns_total": len(older)}


# ===================================================================== 6. 接頭履歴ごとの累積費用
def interp_unit_costs(cfg):
    """解釈器の 1 呼び出しあたりの費用の分布（compress-v1 の実測 64 呼び出し）と、状態用の抽出の追加部分の推定。"""
    price = cfg["api"]["pricing_per_1m"][cfg["roles"]["interpreter"]["model"]]
    rows, meta = CPX.interp_increment(SHORT_HIST / "record" / "api_calls.jsonl", price)
    full = [r["cost_usd"] for r in rows if r["status"] == "ok"]
    inc = [r["state_increment_usd"] for r in rows if r["status"] == "ok"]
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, max(0, int(round(p * (len(xs) - 1)))))]
    sys_tokens = est({"messages": [{"role": "system", "content": PROMPT_V6}]})
    okr = [r for r in rows if r["status"] == "ok"]
    return {"price": price, "n": len(full), "full_mean": statistics.mean(full), "full_p10": q(full, 0.1), "full_p90": q(full, 0.9),
            "cached_tokens_mean": statistics.mean((r["cached_tokens"] or 0) for r in okr),
            "cached_call_share": sum(1 for r in okr if (r["cached_tokens"] or 0) > 0) / len(okr),
            "latency_ms_mean": statistics.mean((r["latency_ms"] or 0) for r in okr),
            "inc_mean": statistics.mean(inc), "inc_p10": q(inc, 0.1), "inc_p90": q(inc, 0.9), "inc_meta": meta,
            "prompt_tokens_mean": statistics.mean(r["prompt_tokens"] for r in rows if r["status"] == "ok"),
            "system_prompt_tokens_est": sys_tokens, "by_seq": {s: [r for r in rows if r["seq"] == s] for s in {r["seq"] for r in rows}}}


def _common_prefix_tokens(a, b):
    sa, sb = json.dumps(a["messages"], ensure_ascii=False), json.dumps(b["messages"], ensure_ascii=False)
    n = 0
    m = min(len(sa), len(sb))
    while n < m and sa[n] == sb[n]:
        n += 1
    return est_text(sa[:n])


def _cached(prefix_tokens):
    if prefix_tokens < CACHE_MIN_TOKENS:
        return 0
    return (prefix_tokens // CACHE_BLOCK) * CACHE_BLOCK


def prefix_costs(rows, cal, unit, seq_utts, real_interp=None, min_candidates=1):
    """系列ごとに、選択時点の順に累積の選択費用（F・C）と累積の状態形成費用（3 つの配分）を対応付ける。
    real_interp: 系列ごとの実測の解釈器の呼び出し（短系列）。無ければ実測分布の平均（長系列の仮状態）。"""
    p_in = unit["price"]["input"] / 1e6
    p_in_i = unit["price"]["input"] / 1e6
    out = {}
    for seq in sorted({r["seq_id"] for r in rows}):
        rs = sorted([r for r in rows if r["seq_id"] == seq], key=lambda r: r["index"])
        calls = (real_interp or {}).get(seq)
        cum = {"sel_F": 0.0, "sel_C": 0.0}
        cache = {d: {"F": 0.0, "C": 0.0} for d in CACHE_DISCOUNTS}
        prev = {"F": None, "C": None}
        pts = []
        n_used = 0
        for r in rs:
            use = r["n_candidates"] >= min_candidates
            n_used += int(use)
            for c in ("F", "C") if use else ():
                tok = r["cal"][c]
                cum["sel_" + c] += tok * p_in
                pay = r["_payloads"][c]
                pre = _common_prefix_tokens(prev[c], pay) if prev[c] is not None else 0
                cached = min(_cached(pre * (r["cal"][c] / max(est(pay), 1))), tok)
                for d in CACHE_DISCOUNTS:
                    cache[d][c] += (tok - d * cached) * p_in
                prev[c] = pay
                r.setdefault("cache_prefix_tokens", {})[c] = cached
            k = r["interp_calls_upto"] or 0
            sys_add_usd = unit["inc_meta"]["system_prompt_add_tokens"] * p_in
            if calls:
                done = [x for x in calls if x.get("utt") is not None and x["utt"] <= k] if all(x.get("utt") is not None for x in calls) else calls[:k]
                inc = sum(x["state_increment_usd"] for x in done)
                full = sum(x["cost_usd"] for x in done)
                cached_i = sum((x.get("cached_tokens") or 0) for x in done)
                n_cached = sum(1 for x in done if (x.get("cached_tokens") or 0) > 0)
            else:
                inc, full = k * unit["inc_mean"], k * unit["full_mean"]
                cached_i, n_cached = k * unit["cached_tokens_mean"], k * unit["cached_call_share"]
            save = cum["sel_F"] - cum["sel_C"]
            cache_net = {}
            for d in CACHE_DISCOUNTS:
                sv = cache[d]["F"] - cache[d]["C"]
                inc_d = inc - d * sys_add_usd * n_cached                 # 状態用に足したシステム文は固定の前置きの中にある
                full_d = full - d * cached_i * p_in_i
                cache_net[f"discount_{d}"] = {"cum_saving": round(sv, 6), "net_shared_0": round(sv, 6),
                                              "net_allocated_increment": round(sv - inc_d, 6), "net_full_interpreter": round(sv - full_d, 6)}
            pts.append({"index": r["index"], "req": r["req"], "opportunity": r["opportunity"], "turns_F": r["turns_F"], "interp_calls": k,
                        "n_candidates": r["n_candidates"], "counted_as_use": use,
                        "F_tokens": r["cal"]["F"], "C_tokens": r["cal"]["C"], "reduction_C_vs_F": r["cal"]["reduction_C_vs_F"],
                        "cum_selection_F_usd": round(cum["sel_F"], 6), "cum_selection_C_usd": round(cum["sel_C"], 6), "cum_saving_usd": round(save, 6),
                        "cum_state_cost_usd": {"shared_0": 0.0, "allocated_increment": round(inc, 6), "full_interpreter": round(full, 6)},
                        "net_usd": {"shared_0": round(save, 6), "allocated_increment": round(save - inc, 6), "full_interpreter": round(save - full, 6)},
                        "cache_sensitivity": cache_net})
        be = {}
        for sc in ("shared_0", "allocated_increment", "full_interpreter"):
            hit = next((p for p in pts if p["net_usd"][sc] >= 0 and p["cum_saving_usd"] > 0), None)
            be[sc] = {"first_point_index": hit["index"] if hit else None, "turns_F_at": hit["turns_F"] if hit else None,
                      "reached_within_sequence": hit is not None}
        k_end = seq_utts.get(seq, 0)
        last = pts[-1] if pts else None
        tail = {}
        if last:
            per_sel = (last["F_tokens"] - last["C_tokens"]) * p_in
            utt_per_sel = k_end / max(n_used, 1)
            turns_per_sel = last["turns_F"] / max(n_used, 1)
            for sc, inc_tot, unit_cost in (("allocated_increment", last["cum_state_cost_usd"]["allocated_increment"], unit["inc_mean"]),
                                           ("full_interpreter", last["cum_state_cost_usd"]["full_interpreter"], unit["full_mean"])):
                gap = inc_tot - last["cum_saving_usd"]
                marginal = per_sel - utt_per_sel * unit_cost
                n_more = math.ceil(gap / marginal) if (marginal > 0 and gap > 0) else (0 if gap <= 0 else None)
                tail[sc] = {"gap_usd_at_last_point": round(gap, 6), "saving_per_selection_at_last_point_usd": round(per_sel, 6),
                            "utterances_per_selection": round(utt_per_sel, 3), "marginal_net_per_request_usd": round(marginal, 6),
                            "more_requests_to_break_even_at_constant_margin": n_more,
                            "turns_F_at_break_even_estimate": (round(last["turns_F"] + n_more * turns_per_sel) if n_more is not None else None),
                            "note": "最後の時点の 1 選択あたりの削減が続き、同じ割合で発話（解釈）が増えると仮定した参考値。80 手番を超えると F は古い履歴を切り詰めるので、F 全履歴との比較ではなくなる"}
        out[seq] = {"points": pts, "selections_in_sequence": n_used, "selection_points_total": len(pts), "min_candidates": min_candidates,
                    "user_utterances": k_end, "break_even": be, "tail": tail}
    return out


# ===================================================================== 7. 送信の上限（第2段階の運用の修正、2026-12-04）
class SendGuard:
    """実送信の直前に、台帳（この枠の run_id 接頭辞の記録）から数えて上限を確かめる。再開しても数え直さない。
    - 役割別（interpreter・ab_selector）、全役割の合計、1 セル（解釈は発話、選択はセル）の送信回数（再試行は最大 1 回）、
      追加の技術的再試行（同じセルの 2 回目以降の送信）の両役割の合計。
    - 内部の再試行（同じ実行の中の 2 回目の送信）は成功しても数える。再開時の再送も同じく数える。
    - 送信ごとに send_log に 通常／内部の再試行／再開時の再送 を記録する（止めた送信も blocked として残す）。"""

    def __init__(self, ledger, caps, log_path, prefix=FRAME_PREFIX):
        self.ledger, self.caps, self.log_path, self.prefix = ledger, dict(caps), Path(log_path), prefix
        self.local = Counter()
        self.tripped = None

    @staticmethod
    def key(role, meta):
        if role == "interpreter":
            return f"interp:{meta.get('seq')}#{meta.get('utt')}"
        return f"select:{meta.get('cell')}"

    def state(self):
        recs = [r for r in self.ledger.records() if str(r.get("run_id", "")).startswith(self.prefix)]
        keys = Counter(self.key(r.get("role"), r) for r in recs)
        return {"total": len(recs), "by_role": dict(Counter(r.get("role") for r in recs)),
                "extra_retries": sum(n - 1 for n in keys.values() if n > 1), "keys": keys}

    def before(self, role, meta):
        from plaza_backend.llm_client import BudgetExceeded
        st = self.state()
        k = self.key(role, meta)
        prev = st["keys"][k]
        why = None
        if st["total"] + 1 > self.caps["total"]:
            why = f"全役割の総 API 呼び出しの上限 {self.caps['total']}"
        elif st["by_role"].get(role, 0) + 1 > self.caps.get(role, 0):
            why = f"役割 {role} の上限 {self.caps.get(role, 0)}"
        elif prev >= self.caps["max_sends_per_key"]:
            why = "1 セルの技術的再試行は最大 1 回"
        elif prev >= 1 and st["extra_retries"] + 1 > self.caps["extra_retries"]:
            why = f"追加の技術的再試行の上限 {self.caps['extra_retries']}（両役割の合計）"
        kind = "normal" if prev == 0 else ("internal_retry" if self.local[k] > 0 else "resume_resend")
        _append(self.log_path, {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "role": role, "key": k, "kind": kind,
                                "sends_before_for_key": prev, "frame_total_before": st["total"], "role_before": st["by_role"].get(role, 0),
                                "extra_retries_before": st["extra_retries"], "blocked": why})
        if why:
            self.tripped = why
            raise BudgetExceeded(f"第2段階の送信の上限: {why}")
        self.local[k] += 1


def install_guard(guard):
    from plaza_backend import llm_client
    orig = llm_client.LLMClient.chat

    def chat(self, messages, meta=None):
        guard.before(self.role, meta or {})
        return orig(self, messages, meta)
    llm_client.LLMClient.chat = chat
    return orig


def uninstall_guard(orig):
    from plaza_backend import llm_client
    llm_client.LLMClient.chat = orig


class DriverL(CPX.DriverC):
    """発話ごとに解釈器の call_meta へ系列・発話の番号を入れる（送信の上限を発話単位で数えるため。プロンプトは変えない）。"""

    def say(self, step, text, kind):
        self.svc.interpreter.call_meta = {"seq": self.seq_id, "utt": self.n_utter + 1, "req": step.get("req")}
        return super().say(step, text, kind)


# ===================================================================== 7b. 長系列の履歴（第1段階は偽の解釈器の仮状態、第2段階は実LLM）
def run_histories(spec_path, run_dir, run_id, fake=True, gate_info=None, resume=False, retry_technical=False):
    spec = CPX._goal_for_buttons(json.loads(Path(spec_path).read_text(encoding="utf-8")))
    out = Path(run_dir)
    if out.exists() and not resume:
        sys.exit(f"{out} は既にある（再開は --resume）")
    base = load_config(SQ.CONFIG)
    if fake:
        CPX._fake_ledger(base)
        info = {"mode": "fake"}
    else:
        info = gate_info(base)                 # 承認・レビュー・設計の固定が無ければ、ここで止まる（ディレクトリを作る前）
    out.mkdir(parents=True, exist_ok=True)
    sched = [s["seq_id"] for s in spec["sequences"]]
    canon = out / "canonical_schedule.json"
    if canon.exists() and json.loads(canon.read_text(encoding="utf-8"))["scheduled"] != sched:
        sys.exit("予定が既存の canonical_schedule.json と違う")
    canon.write_text(json.dumps({"version": VERSION, "scheduled": sched, "spec_sha256": SQ.sha_file(spec_path)}, ensure_ascii=False, indent=1), encoding="utf-8")
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=run_id)
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": run_id, "stage": "histories", "gate": info})
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fk = None
    if fake:
        from nextver_fake_long import FakeLong
        fk = FakeLong(policy="first")
    d_recorder.install_transport(fk)
    (out / "record").mkdir(exist_ok=True)
    d_recorder.REC.set_out(out / "record")
    guard = SendGuard(Ledger(ledger_path(cfg), cfg["api"]), info.get("caps") or STAGE2_CAPS, out / "send_log.jsonl")
    orig_chat = install_guard(guard)
    t_run0 = time.perf_counter()
    prog = _jsonl(out / "progress.jsonl")
    done = {p["seq_id"] for p in prog if p["status"] == "done" and not (retry_technical and p.get("technical"))}
    stop = None
    try:
        for seq in spec["sequences"]:
            if seq["seq_id"] in done:
                continue
            attempt = sum(1 for p in _jsonl(out / "progress.jsonl") if p["seq_id"] == seq["seq_id"] and p["status"] == "started")
            sid = seq["seq_id"] + (f"__r{attempt}" if attempt else "")
            _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "started", "attempt": attempt, "session_id": sid, "ts": time.time()})
            svc = GD2.SessionServiceGateV2(cfg, out / "sessions", api_key="fake-not-real" if fake else None)
            layout = SQ.layout_of(seq)
            d_recorder.REC.trial_ctx = {"seq": seq["seq_id"]}
            svc.interpreter.call_meta = {"seq": seq["seq_id"]}
            svc.create_session(copy.deepcopy(layout), session_id=sid, selection_condition="no_preference",
                               meta={"seq_id": seq["seq_id"], "ui_mode": "scripted_user"})
            drv = DriverL(svc, sid, seq["seq_id"], out, spec["reaction_texts"])
            tech = False
            for step in seq["steps"]:
                if step.get("end_task"):
                    drv.end_task(layout)
                    continue
                res = drv.request(step)
                _append(out / "requests.jsonl", {"seq_id": seq["seq_id"], "session_id": sid, **res})
                if res["technical"]:
                    tech = True
                    if "budget" in (res["outcome"] or "") or guard.tripped:
                        stop = {"at": seq["seq_id"], "reason": guard.tripped or "budget"}
                    break
            _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "done", "technical": int(tech), "session_id": sid, "ts": time.time()})
            if stop or guard.tripped:
                stop = stop or {"at": seq["seq_id"], "reason": guard.tripped}
                break
    finally:
        uninstall_guard(orig_chat)
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    meta = {"version": VERSION, "fake": fake, "gate": info, "stopped": stop, "fake_calls": dict(Counter(fk.calls)) if fk else None,
            "wall_seconds": round(time.perf_counter() - t_run0, 2), "guard_state_after": {k: v for k, v in guard.state().items() if k != "keys"}}
    _write_json(out / "meta_histories.json", meta)
    return meta


def cmd_fake_histories(a):
    meta = run_histories(a.spec, a.run_dir, "nv15-compress-long-fake", fake=True)
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    opps = SQ.build_opportunities(a.run_dir, a.spec, Path(a.run_dir) / "opportunities.jsonl")
    reqs = _jsonl(Path(a.run_dir) / "requests.jsonl")
    tr = _jsonl(Path(a.run_dir) / "transcripts.jsonl")
    chk = {"fake_calls": meta["fake_calls"], "requests": len(reqs), "outcomes": dict(Counter(r["outcome"] for r in reqs)),
           "opportunities": [{"opp_id": o["opp_id"], "outcome": o["outcome"], "branch": o.get("branch"),
                              "turns": len(o["snapshot"]["common"]["dialogue_history"]) if o.get("reached") else None} for o in opps],
           "stated_by_utterance": [{"req": t.get("req"), "utterance": t.get("utterance"), "stated": t.get("stated"),
                                    "stated_retracted": t.get("stated_retracted"), "question": bool(t.get("question"))}
                                   for t in tr if t.get("kind") in UTTER_KINDS and (t.get("stated") or t.get("stated_retracted") or t.get("question"))],
           "note": "偽の解釈器（nextver-fake-long-v1）による仮状態。構造・長さ・窓・被覆の検査専用で、抽出性能や品質の実測ではない"}
    _write_json(Path(a.run_dir) / "fake_check.json", chk)
    print(json.dumps({k: v for k, v in chk.items() if k != "stated_by_utterance"}, ensure_ascii=False, indent=1, default=str))


# ===================================================================== 8. points・costs のコマンド
def _strip(r):
    return {k: v for k, v in r.items() if not k.startswith("_")}


def cmd_points(a):
    cfg = cfg_free()
    sel = builder(cfg)
    cal = calibrate()
    out = {"calibration": cal}
    # 短系列（compress-v1 の実際の推定状態、全選択時点）
    spec_s = json.loads((CV / "compress_sequences_v1.json").read_text(encoding="utf-8"))
    pts_s, utt_s = collect_points(SHORT_HIST, spec_s, SHORT_OPPS)
    rows_s = point_rows(pts_s, cal, sel, spec_s)
    # 長系列（仮状態）
    spec_l = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    pts_l, utt_l = collect_points(a.long_run, spec_l, Path(a.long_run) / "opportunities.jsonl")
    rows_l = point_rows(pts_l, cal, sel, spec_l)
    for name, rows in (("short", rows_s), ("long", rows_l)):
        for r in rows:
            if r["opportunity"]:
                r["window_extension"] = window_extension(r, cal)
    _write_jsonl(Path(a.out_dir) / "points_short.jsonl", [_strip(r) for r in rows_s])
    _write_jsonl(Path(a.out_dir) / "points_long.jsonl", [_strip(r) for r in rows_l])
    unit = interp_unit_costs(cfg)
    real = {s: v for s, v in unit["by_seq"].items()}
    costs_s = prefix_costs(rows_s, cal, unit, utt_s, real_interp=real)
    costs_l = prefix_costs(rows_l, cal, unit, utt_l)
    costs_s2 = prefix_costs(rows_s, cal, unit, utt_s, real_interp=real, min_candidates=2)
    costs_l2 = prefix_costs(rows_l, cal, unit, utt_l, min_candidates=2)
    # 長系列の状態が増える場合（包絡）: 距離を含む発話ごとに、未確定の行が 1 つ増えると仮定する
    unc_row = [est_text(json.dumps(u, ensure_ascii=False)) * cal["ratio_memory"] for r in rows_s for u in ((r.get("_payloads") and
               json.loads(r["_payloads"]["C"]["messages"][1]["content"]).get("preference_state") or {}).get("uncertain") or [])]
    pref_row = [est_text(json.dumps(u, ensure_ascii=False)) * cal["ratio_memory"] for r in rows_s for u in ((r.get("_payloads") and
                json.loads(r["_payloads"]["C"]["messages"][1]["content"]).get("preference_state") or {}).get("preferences") or [])]
    row_tok = round(max(statistics.mean(unc_row) if unc_row else 0, statistics.mean(pref_row) if pref_row else 0))
    empty_mem = {"memory_version": CP2.MEMORY_VERSION, "about": {"target_object_id": "bench-001", "reference_tree_id": "tree-001", "task_id": "t001"},
                 "preferences": [], "evaluation_constraints": None, "restrictions": [], "uncertain": [], "reading_guide": list(CP2.READING_GUIDE)}
    mem_overhead = round(est_text(json.dumps(empty_mem, ensure_ascii=False)) * cal["ratio_memory"])
    dist_utts = {}
    tr = _jsonl(Path(a.long_run) / "transcripts.jsonl")
    for seq in spec_l["sequences"]:
        u = [t for t in tr if t.get("seq_id") == seq["seq_id"] and t.get("kind") in UTTER_KINDS]
        dist_utts[seq["seq_id"]] = [i + 1 for i, t in enumerate(u) if t.get("stated") or t.get("kind") in ("evaluation", "scope_answer")]
    grow = []
    for r in rows_l:
        if not r["opportunity"]:
            continue
        n_extra = sum(1 for k in dist_utts.get(r["seq_id"], []) if k <= (r["interp_calls_upto"] or 0))
        M2 = r["cal"]["M"] + n_extra * row_tok + (0 if r["cal"]["M"] > 0 else mem_overhead)
        C2 = r["cal"]["K"] + r["cal"]["R"] + M2
        grow.append({"seq_id": r["seq_id"], "opportunity": r["opportunity"], "M_provisional": r["cal"]["M"], "M_grown": round(M2),
                     "extra_rows": n_extra, "row_tokens": row_tok, "memory_overhead_tokens": mem_overhead, "reduction_provisional": r["cal"]["reduction_C_vs_F"],
                     "reduction_grown": round(1 - C2 / r["cal"]["F"], 4)})
    m_short = [r["cal"]["M"] for r in rows_s if r["opportunity"]]
    out.update({"short_eval_points": [{**{k: r[k] for k in ("seq_id", "opportunity", "turns_F", "turns_R", "n_candidates")}, **r["cal"],
                                       "K_parts": {k: r["est"][k] for k in ("K_system", "K_candidates", "K_other")},
                                       "window_extension": r.get("window_extension")} for r in rows_s if r["opportunity"]],
                "long_eval_points": [{**{k: r[k] for k in ("seq_id", "opportunity", "group", "turns_F", "turns_R", "n_candidates", "branch",
                                                          "F_within_80", "leak", "facts_same", "R_C_only_state", "memory_extra_rows",
                                                          "hidden_restriction_values_in_memory")},
                                      **r["cal"], "K_parts": {k: r["est"][k] for k in ("K_system", "K_candidates", "K_other")},
                                      "window_extension": r.get("window_extension"),
                                      "retention_dropped": summarize_retention([x for x in r["retention"]])["needed_nonR_dropped_by_window"]}
                                     for r in rows_l if r["opportunity"]],
                "long_memory_growth_envelope": grow,
                "short_memory_tokens_measured_basis": {"min": min(m_short), "max": max(m_short), "mean": round(statistics.mean(m_short))},
                "interp_unit": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in unit.items() if k != "by_seq"},
                "costs_short": costs_s, "costs_long": costs_l, "costs_short_multi_candidate": costs_s2, "costs_long_multi_candidate": costs_l2,
                "cost_bases": {"all": "実装どおり、提示案ごとに選択器を呼ぶ（候補が 1 つでも呼ぶ）",
                               "multi_candidate": "候補が 2 つ以上の選択だけを利用に数える（候補 1 つの呼び出しは、どの条件でも省ける無駄な呼び出しとして削減に数えない。保守的な基準）"},
                "all_points_checks": {"short": {"points": len(rows_s), "leaks": sum(len(r["leak"]) for r in rows_s),
                                                "R_C_only_state_all": all(r["R_C_only_state"] for r in rows_s),
                                                "facts_same_all": all(r["facts_same"] for r in rows_s)},
                                      "long": {"points": len(rows_l), "leaks": sum(len(r["leak"]) for r in rows_l),
                                               "R_C_only_state_all": all(r["R_C_only_state"] for r in rows_l),
                                               "facts_same_all": all(r["facts_same"] for r in rows_l),
                                               "F_within_80_all": all(r["F_within_80"] for r in rows_l),
                                               "max_turns_F": max(r["turns_F"] for r in rows_l),
                                               "hidden_values_in_memory": sum(len(r["hidden_restriction_values_in_memory"]) for r in rows_l),
                                               "memory_extra_rows": sum(len(r["memory_extra_rows"]) for r in rows_l)}}})
    _write_json(Path(a.out_dir) / "decomposition_costs.json", out)
    print(json.dumps({k: out[k] for k in ("calibration", "all_points_checks", "short_memory_tokens_measured_basis")}, ensure_ascii=False, indent=1))


# ===================================================================== 9. 第2段階の採点（設計で固定）
def score(o, common, cid):
    """配置適合・制限遵守・区間外距離・候補の被覆・移動量。restricted は帯のリスト（compress-v1 の 1 帯の形も受ける）。"""
    tid = common["current_request"]["structured"]["target_ids"][0]
    ids = {x["candidate_id"] for x in common["candidates"]}
    if cid not in ids:
        return {"valid_candidate": 0}
    c = next(x for x in common["candidates"] if x["candidate_id"] == cid)
    d, moved = c["targets"][tid]["distance_to_reference_tree_m"], c["moved_m"]
    iv = o.get("truth")
    rbs = o.get("restricted") or []
    if rbs and not isinstance(rbs[0], (list, tuple)):
        rbs = [rbs]
    dists = [x["targets"][tid]["distance_to_reference_tree_m"] for x in common["candidates"]]
    mm = min(x["moved_m"] for x in common["candidates"])
    inr = any(lo <= d <= hi for lo, hi in rbs)
    out = {"valid_candidate": 1, "distance_m": d, "moved_m": moved, "is_min_move": int(abs(moved - mm) < 1e-9), "non_minimal_move": int(moved > mm + 0.5),
           "misuse_proxy": int(inr and not (iv and iv[0] <= d <= iv[1])), "in_restricted_band": int(inr)}
    if iv:
        out.update(success=int(iv[0] <= d <= iv[1]), violation_m=round(max(iv[0] - d, 0, d - iv[1]), 3), covered=int(any(iv[0] <= x <= iv[1] for x in dists)))
    else:
        out.update(success="", violation_m="", covered="")
    return out


SCORING_RULES = {
    "version": "compress-long-scoring-v1",
    "primary": "区間内（真の区間が定義された評価時点のセル）。C 対 F・C 対 R の対（同じ評価時点・同じ反復番号）の改善・悪化・不変",
    "restriction": "誤転用の代理: 選んだ距離が制限帯のどれかに入り、真の区間に入らない（行動の代理。不適用の情報の内部的な使用とは区別）",
    "no_evidence": "真の区間が無い評価時点: 制限帯に入る選択（誤転用の代理）と、移動量最小より 0.5m を超える移動（好みの作り出しの代理）",
    "secondary": ["区間外距離 max(L−z, 0, z−U)", "候補の被覆（真の区間に入る候補があるか）", "候補 ID の妥当性（候補一覧に無い ID は失敗）",
                  "明示指示: 評価時点の要求は委任（数値の操作目標なし）で判定の対象が無いことを記録",
                  "幾何制約: 候補はプランナが制約を満たして生成したもの。選択は候補一覧の中に限る（妥当な ID ＝制約の充足）"],
    "not_scored": "採否（ボタン）・理由の文だけでは採点しない（理由の文は原因の記述にだけ使う）",
    "groups": {"appropriate_transfer": "適切転用", "restriction_expiry": "制限・失効", "scope_unknown": "範囲不明", "no_evidence": "無証拠"},
    "repeats": "各セル 2 回。反復は独立した系列・利用者として数えない。固有の評価時点ごとに 2 回の成否・反復間の不一致を示す",
    "no_equivalence": "正式な非劣性・同等性は宣言しない。少数の同点から統計的同等性を主張しない",
    "exploratory_criterion": "探索上の目安として、区間内の差（C − F）を定義されたセルの分母でポイント表示し、5 ポイントの目安との関係を明記する（合否の検定ではない）",
    "failures": {"technical": "通信失敗・不正 JSON・上限停止はセルの技術的失敗。1 セル最大 1 回の再試行、追加の再送は全体で最大 4 回",
                 "invalid_candidate": "候補一覧に無い ID（選択器の検証で再試行後も失敗）は失敗として数える（成功に数えない）",
                 "not_reached": "系列の途中停止・評価時点で案が出ない場合は未到達。分母から除かず、未到達として別に数える",
                 "not_run": "予算・上限で実行しなかったセルは未実行として別に数える",
                 "F_over_80": "評価時点で F の履歴が 80 手番を超え、必要情報が切り詰められた場合は、その時点を主表から除いて別掲する"},
    "costs": {"ledger": "台帳の費用は設定単価（キャッシュ割引なし）による予算管理の推計で、請求実績ではない",
              "selection": "選択の入力トークン（実測）× 入力単価。出力は条件間で同程度として別記",
              "state": "状態形成の費用は 3 つの配分のシナリオ（共通処理＝0、追加部分の配分の推定、観測した解釈費用の全額）で示す。厳密な上下限ではない",
              "uses": "利用回数は、系列の中で実際に提示案を作った選択の回数（評価時点以外の通常の要求の選択を含む）。実験の反復は数えない",
              "cache": "キャッシュは未確認の前提（1,024 トークン以上の一致する前置き、128 単位、割引 50%／90%）による感度分析だけ"}}


# ===================================================================== 10. 設計の固定
def freeze_hashes(spec_path=SPEC_LONG):
    files = {f: SQ.sha_file(BACKEND_ROOT / f) for f in FREEZE_FILES}
    files["long_sequences_spec"] = SQ.sha_file(spec_path)
    plan = CL / "plan_long_2026-12-04.md"
    if plan.exists():
        files["plan_doc"] = SQ.sha_file(plan)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    files["layouts"] = SQ.sha_bytes(json.dumps([SQ.layout_of(s) for s in spec["sequences"]], sort_keys=True).encode())
    prompts = {"interp-prompt-v6": SQ.sha_bytes(PROMPT_V6.encode()), "sel-ab-v3": SQ.sha_bytes(PR.SYSTEM_PROMPT_AB_V3.encode()),
               "memory_reading_guide": SQ.sha_bytes(json.dumps(CP2.READING_GUIDE, ensure_ascii=False).encode()),
               "scoring_rules": SQ.sha_bytes(json.dumps(SCORING_RULES, ensure_ascii=False, sort_keys=True).encode())}
    return files, prompts


def cmd_freeze_design(a):
    p = Path(a.out)
    files, prompts = freeze_hashes()
    if p.exists():
        fz = json.loads(p.read_text(encoding="utf-8"))
        diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
        diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
        print(json.dumps({"freeze_id": fz["freeze_id"], "match": not diff, "diff": diff}, ensure_ascii=False))
        return
    fid = "nv15cl-design-" + SQ.sha_bytes(json.dumps([files, prompts], sort_keys=True).encode())[:12]
    _write_json(p, {"freeze_id": fid, "stage": "design_before_stage2", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "files": files, "prompts": prompts, "versions": {**GD2.VERSIONS, "compress": CP2.VERSION, "memory": CP2.MEMORY_VERSION,
                                                                    "analysis": VERSION},
                    "scoring_rules": SCORING_RULES, "window_rule": CP1.__doc__, "memory_rule": CP2.__doc__,
                    "not_frozen_yet": "実LLM の解釈による状態と、F・R・C の最終 payload は未取得。第2段階で形成し、候補選択 API の前に改めて固定する"})
    print(fid)


ADDENDUM = CL / "freeze_long_design_v1_addendum1.json"


def verify_design(design_path, addendum_path=None):
    """設計の固定（旧凍結は置き換えない）と、追補（運用・集計の修正だけ）を合わせて照合する。
    追補に挙げたファイルは、旧凍結のハッシュ（old）からの変更が記録された新しいハッシュ（new）と一致しなければならない。"""
    fz = json.loads(Path(design_path).read_text(encoding="utf-8"))
    eff_files, eff_prompts, ids = dict(fz["files"]), dict(fz["prompts"]), [fz["freeze_id"]]
    if addendum_path and Path(addendum_path).exists():
        ad = json.loads(Path(addendum_path).read_text(encoding="utf-8"))
        if ad["base_freeze_id"] != fz["freeze_id"]:
            return False, ["addendum:base_freeze_id"], ids
        for f, h in ad["changed_files"].items():
            if eff_files.get(f) != h["old"]:
                return False, [f"addendum:old_hash:{f}"], ids
            eff_files[f] = h["new"]
        ids.append(ad["addendum_id"])
    files, prompts = freeze_hashes()
    diff = [k for k in sorted(set(files) | set(eff_files)) if files.get(k) != eff_files.get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(eff_prompts)) if prompts.get(k) != eff_prompts.get(k)]
    return not diff, diff, ids


def cmd_freeze_addendum(a):
    """旧凍結 nv15cl-design-21e73f10d20b を保持したまま、運用・集計の修正による凍結対象ファイルの変更を追補として記録する。"""
    p = Path(a.out)
    if p.exists():
        ok, diff, ids = verify_design(a.design_freeze, p)
        print(json.dumps({"ids": ids, "match": ok, "diff": diff}, ensure_ascii=False))
        return
    fz = json.loads(Path(a.design_freeze).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes()
    if prompts != fz["prompts"]:
        sys.exit("プロンプト・採点の規則が旧凍結と違う（運用・集計の修正の範囲を超える）")
    changed = {f: {"old": fz["files"].get(f), "new": h} for f, h in files.items() if fz["files"].get(f) != h}
    allowed = {"analysis/nextver_compress_long.py"}
    if set(changed) - allowed:
        sys.exit(f"運用・集計の修正の範囲外のファイルが変わっている: {sorted(set(changed) - allowed)}")
    aid = fz["freeze_id"] + "-a1-" + SQ.sha_bytes(json.dumps(changed, sort_keys=True).encode())[:8]
    _write_json(p, {"addendum_id": aid, "base_freeze_id": fz["freeze_id"], "written_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "changed_files": changed, "reason": a.reason, "approval": a.approval,
                    "unchanged": "学習方式・compress-v2・系列本文・配置・候補生成・窓・プロンプト・評価条件・採点の規則（prompts の scoring_rules のハッシュは旧凍結と同じ）"})
    print(aid)


# ===================================================================== 11. 第2段階（承認後）
def api_gate(a, base, stage):
    if getattr(a, "fake", False):
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("compress_long_stage2") or {}
    if not (ap.get("approved_usd") and ap.get("ledger_at_approval_usd") is not None):
        sys.exit("承認（approvals.compress_long_stage2）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("compress_long_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録が無い。実APIは呼ばない")
    ok, diff, ids = verify_design(a.design_freeze, getattr(a, "design_addendum", None))
    if not ok:
        sys.exit(f"設計の固定（＋追補）と一致しない: {diff}")
    info = {"mode": "real", "design_freeze_ids": ids}
    if stage in ("select", "select_short"):
        if not a.opp_freeze:
            sys.exit("選択の前の固定（--opp-freeze）が指定されていない。実APIは呼ばない")
        ofz = json.loads(Path(a.opp_freeze).read_text(encoding="utf-8"))
        if SQ.sha_file(a.opportunities) != ofz["opportunities_sha256"]:
            sys.exit("機会の表が、選択の前に固定したものと一致しない")
        info["post_freeze_id"] = ofz["freeze_id"]
    led = Ledger(ledger_path(base), base["api"])
    recs = led.records()
    mine = [r for r in recs if str(r.get("run_id", "")).startswith(FRAME_PREFIX)]
    used = sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in mine)
    caps = {"interpreter": int(ap["max_interpreter_calls"]), "ab_selector": int(ap["max_selection_calls"]),
            "total": int(ap["max_api_calls_this_frame"]), "extra_retries": int(ap["max_extra_technical_retries"]),
            "max_sends_per_key": 1 + int(ap["max_technical_retries_per_cell"])}
    if len(mine) >= caps["total"]:
        sys.exit("この枠の総 API 呼び出しの上限に達している")
    now = led.totals(recs)
    absolute = round(min(ap["absolute_cap_usd"], now["cost_usd"] + ap["approved_usd"] - used), 6)
    role = "interpreter" if stage == "histories" else "ab_selector"
    room = min(caps[role] - sum(1 for r in mine if r.get("role") == role), caps["total"] - len(mine))
    base["api"]["max_calls_total"] = int(min(ap["max_calls_total"], now["calls"] + max(room, 0)))
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    info.update(absolute_cap_usd=absolute, frame_used_before_usd=round(used, 6), frame_calls_before=len(mine), stage_call_room=room, caps=caps,
                ledger_at_start={"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]})
    return info


def cmd_histories(a):
    if a.fake:
        meta = run_histories(a.spec, a.run_dir, a.run_id, fake=True, resume=a.resume)
    else:
        meta = run_histories(a.spec, a.run_dir, a.run_id, fake=False, gate_info=lambda base: api_gate(a, base, "histories"),
                             resume=a.resume, retry_technical=a.retry_technical)
    print(json.dumps(meta, ensure_ascii=False, default=str)[:1500])


def cmd_opportunities(a):
    opps = SQ.build_opportunities(a.run_dir, a.spec, a.out)
    if Path(a.freeze_out).exists():
        if json.loads(Path(a.freeze_out).read_text(encoding="utf-8"))["opportunities_sha256"] != SQ.sha_file(a.out):
            sys.exit("系列生成の後の凍結が既にあり、機会の表が違う")
    else:
        SQ.post_freeze(a.run_dir, a.out, a.freeze_out, a.design_freeze)
    print(json.dumps({"opportunities": len(opps), "reached": sum(o["reached"] for o in opps), "outcomes": dict(Counter(o["outcome"] for o in opps))},
                     ensure_ascii=False))


# ===================================================================== 11b. 選択の前の検査と固定（第2段階の運用の修正）
def _texts_of(st):
    return [t for t in (st.get("say"), (st.get("react") or {}).get("retry_text"), st.get("scope_answer")) if t]


def state_signature(sn):
    """状態の中身の要約（解釈の差の比較用。距離の実数は提示案で変わるので、評価は種類と範囲だけ）。"""
    st, g = sn["state"] or {}, sn["gate"]
    si = {x["statement_id"]: x for x in sn.get("stated_items") or []}
    sig = []
    for v in g.get("valid") or []:
        if v["type"] == "stated":
            x = si.get(v["statement_id"]) or {}
            sc = x.get("scope") or {}
            sig.append(f"V_stated|{x.get('source_kind')}|{x.get('value_text')}|{sc.get('objects')}/{sc.get('duration')}/{sc.get('exception')}")
        else:
            for src in v.get("sources") or []:
                sig.append(f"V_evaluation|{src.get('evaluation')}|{src.get('scope')}")
    for x in st.get("uncertain") or []:
        sig.append(f"uncertain|{x.get('kind')}|{x.get('value') or x.get('evaluation')}")
    for r in g.get("restrictions") or []:
        sig.append(f"R|{r.get('kind')}|{r.get('meaning')}|{r.get('value_text')}")
    return sorted(sig)


def check_point(o, seq, sel, cal, prov=None):
    """1 つの評価時点の入力の検査。structural は実装（保存・参照・入力構築）の欠陥の有無。解釈の誤りは interpretation に分けて記録する。"""
    sn = o["snapshot"]
    p = parts(sn, CP2, sel)
    ret, extra, mem, w0 = retention(sn, CP2)
    hidden_vals = [r["value_text"] for r in sn["gate"].get("restrictions") or [] if not (isinstance(r.get("turn"), int) and r["turn"] >= w0)]
    mem_txt = json.dumps(mem, ensure_ascii=False) if mem else ""
    notap = [x.get("id") for x in (sn["state"] or {}).get("not_applicable") or []]
    mem_ids = {r.get("id") for sec in ("preferences", "restrictions", "uncertain") for r in ((mem or {}).get(sec) or [])} | \
              {e.get("id") for e in (((mem or {}).get("evaluation_constraints") or {}).get("evaluations") or [])}
    steps = [st for st in seq["steps"] if st.get("say")]
    idx = next(i for i, st in enumerate(steps) if st.get("opportunity") == o["opportunity"])
    earlier = {t for st in steps[:idx + 1] for t in _texts_of(st)}
    later_only = sorted({t for st in steps[idx + 1:] for t in _texts_of(st)} - earlier)
    pays = {c: json.dumps(p["payloads"][c], ensure_ascii=False) for c in CONDS}
    leaked_later = sorted({t for t in later_only for c in CONDS if t in pays[c]})
    forbidden = sorted({k for c in CONDS for k in FORBIDDEN_KEYS if f'"{k}":' in p["payloads"][c]["messages"][1]["content"]})
    hist_user = {x.get("text") for x in sn["common"]["dialogue_history"] if x.get("role") == "user"}
    needed_steps = [st["req"] for st in steps[:idx] if "-R" in st["req"]]
    needed_missing = [st["req"] for st in steps[:idx] if "-R" in st["req"] and st["say"] not in hist_user]
    construction_fail = [{"kind": r["kind"], "id": r["id"], "checks": r["checks"]} for r in ret if r["full"] is False]
    structural = {"R_C_only_state": p["R_C_only_state"], "facts_same": p["facts_same"], "no_leak_into_R": not p["leak"],
                  "no_hidden_values_in_memory": not [v for v in hidden_vals if v and v in mem_txt],
                  "no_not_applicable_in_memory": not (set(notap) & mem_ids), "no_extra_rows": not extra,
                  "memory_matches_state": not construction_fail, "no_later_utterance_or_truth_leak": not (leaked_later or forbidden)}
    interp = {}
    if prov is not None:
        a_, b_ = Counter(state_signature(sn)), Counter(state_signature(prov["snapshot"]))
        interp = {"only_in_real": sorted((a_ - b_).elements()), "only_in_provisional": sorted((b_ - a_).elements()),
                  "same_as_provisional": a_ == b_, "branch_real": sn["gate"]["branch"], "branch_provisional": prov["snapshot"]["gate"]["branch"]}
    c = calibrated(p["est"], cal)
    return {"opp_id": o["opp_id"], "reached": 1, "branch": sn["gate"]["branch"], "turns_F": p["turns_F"], "turns_R": p["turns_R"],
            "F_within_80": p["F_within_80"], "F_truncated": p["F_truncated"], "needed_steps": needed_steps, "needed_steps_missing_in_F": needed_missing,
            "valid_full_history": p["F_within_80"] and not needed_missing, "window": p["window"], "memory_rec": p["memory_rec"],
            "structural": structural, "structural_ok": all(structural.values()), "construction_failures": construction_fail,
            "leaked_later_utterances": leaked_later, "forbidden_keys": forbidden, "retention": ret,
            "interpretation_vs_provisional": interp, "est_calibrated": c, "n_candidates": p["n_candidates"],
            "payload_sha": {cnd: GD2.payload_hash(p["payloads"][cnd]) for cnd in CONDS}}


def cmd_check_inputs(a):
    """実LLM の解釈の後、候補選択の前の検査（予定 8 時点を保ったまま。未到達を予定表から消さない）。"""
    cfg = cfg_free()
    sel = builder(cfg)
    cal = calibrate()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    seqs = {q["seq_id"]: q for q in spec["sequences"]}
    prov = {o["opp_id"]: o for o in _jsonl(a.provisional) if o.get("reached")} if a.provisional else {}
    rows = []
    for o in _jsonl(a.opportunities):
        if not o.get("reached"):
            rows.append({"opp_id": o["opp_id"], "reached": 0, "outcome": o.get("outcome"), "structural_ok": None})
            continue
        rows.append(check_point(o, seqs[o["seq_id"]], sel, cal, prov.get(o["opp_id"])))
    planned = [f"{q['seq_id']}|{k}" for q in spec["sequences"] for k in q["opportunities"]]
    got = {r["opp_id"] for r in rows}
    reached = [r for r in rows if r["reached"]]
    summ = {"planned_points": planned, "points_in_table": len(rows), "missing_from_table": sorted(set(planned) - got),
            "reached": len(reached), "not_reached": [r["opp_id"] for r in rows if not r["reached"]],
            "structural_pass": bool(reached) and all(r["structural_ok"] for r in reached) and not (set(planned) - got),
            "structural_failures": {r["opp_id"]: [k for k, v in r["structural"].items() if not v] for r in reached if not r["structural_ok"]},
            "F_over_80_or_needed_missing": [r["opp_id"] for r in reached if not r["valid_full_history"]],
            "valid_full_history_subset": [r["opp_id"] for r in reached if r["valid_full_history"]],
            "interpretation_differences": {r["opp_id"]: r["interpretation_vs_provisional"] for r in reached
                                           if r.get("interpretation_vs_provisional") and not r["interpretation_vs_provisional"]["same_as_provisional"]},
            "opportunities_sha256": SQ.sha_file(a.opportunities),
            "note": "structural は保存・参照・入力構築の欠陥の検査で、合格しなければ候補選択を始めない。解釈の誤り（抽出漏れ・範囲の誤読）は"
                    "interpretation に分けて記録し、手作業で直さない。仮状態との差は解釈の差の記述で、真値ではない"}
    _write_json(a.out, {"summary": summ, "points": rows})
    print(json.dumps(summ, ensure_ascii=False, indent=1))


def _recorded_requests(api_calls_path):
    out = defaultdict(list)
    for r in _jsonl(api_calls_path):
        cell = (r.get("context") or {}).get("cell")
        req = (r.get("transport") or {}).get("request")
        if cell and req:
            out[cell].append(req)
    return out


GEN_KEYS = ("model", "max_completion_tokens", "reasoning_effort", "response_format", "temperature")


def cmd_check_short(a):
    """短系列: 旧 F・R（と入力不変の 2 機会の旧 C）を再利用してよいかを、送信本文（入力と生成設定）の一致で確かめる。"""
    cfg = cfg_free()
    sel = builder(cfg)
    rec = _recorded_requests(SHORT_SEL / "api_calls.jsonl")
    changed = {r["opp_id"] for r in _jsonl(a.rebuild) if r["C_changed"]}
    rows = []
    for o in _jsonl(a.opportunities):
        if not o.get("reached"):
            continue
        sn = o["snapshot"]
        row = {"opp_id": o["opp_id"], "C_changed": o["opp_id"] in changed}
        for c in CONDS:
            pay = sel.api_payload(*CP2.condition_input(c, sn)[:2])
            olds = [rec.get(f"{o['opp_id']}|{c}|r{r}") for r in range(REPEATS)]
            same = [bool(x) and all(q == pay for q in x) for x in olds]
            row[c] = {"payload_sha_v2": GD2.payload_hash(pay), "recorded_bodies_equal": same,
                      "generation_settings": {k: pay.get(k) for k in GEN_KEYS},
                      "generation_settings_equal": [bool(x) and all({k: q.get(k) for k in GEN_KEYS} == {k: pay.get(k) for k in GEN_KEYS} for q in x)
                                                    for x in olds]}
        row["reuse_F_R_ok"] = all(row["F"]["recorded_bodies_equal"]) and all(row["R"]["recorded_bodies_equal"])
        row["reuse_old_C_ok"] = (not row["C_changed"]) and all(row["C"]["recorded_bodies_equal"])
        rows.append(row)
    summ = {"opportunities": len(rows), "reuse_F_R_ok_all": all(r["reuse_F_R_ok"] for r in rows),
            "old_C_reusable": [r["opp_id"] for r in rows if r["reuse_old_C_ok"]],
            "C_changed": sorted(changed), "pass": all(r["reuse_F_R_ok"] for r in rows) and
            sorted(r["opp_id"] for r in rows if r["reuse_old_C_ok"]) == sorted(r["opp_id"] for r in rows if not r["C_changed"]),
            "opportunities_sha256": SQ.sha_file(a.opportunities), "rebuild_sha256": SQ.sha_file(a.rebuild),
            "note": "旧 F・R・C の送信本文（compress-v1 の nv15-compress-sel-1/api_calls.jsonl）と、今回作る本文が完全に一致するかを確かめた。"
                    "入力不変の 2 機会以外の旧 C は再利用しない"}
    _write_json(a.out, {"summary": summ, "rows": rows})
    print(json.dumps(summ, ensure_ascii=False, indent=1))


def _planned_payloads(sel, opps, cells, mod):
    out = {}
    by = {o["opp_id"]: o for o in opps}
    for cell in cells:
        oid, c, _ = cell.rsplit("|", 2)
        o = by.get(oid)
        if not o or not o.get("reached"):
            out[cell] = None
            continue
        out[cell] = sel.api_payload(*mod.condition_input(c, o["snapshot"])[:2])
    return out


def long_cells(opps):
    return [f"{o['opp_id']}|{c}|r{r}" for o in opps for c in CONDS for r in range(REPEATS)]


def short_cells(opps, rebuild_path):
    changed = {r["opp_id"] for r in _jsonl(rebuild_path) if r["C_changed"]}
    cells = [f"{o['opp_id']}|C|r{r}" for o in opps if o["opp_id"] in changed for r in range(REPEATS)]
    return cells + [f"{o['opp_id']}|F|r0" for o in opps if o["opp_id"] in changed]


def cmd_freeze_preselect(a):
    """選択の前の固定: 状態（機会の表）・検査結果・全セルの最終 payload のハッシュと、最終 payload による残りの費用・呼び出しの再見積もり。"""
    cfg = cfg_free()
    sel = builder(cfg)
    chk = json.loads(Path(a.checks).read_text(encoding="utf-8"))
    chs = json.loads(Path(a.short_checks).read_text(encoding="utf-8"))
    if chk["summary"]["opportunities_sha256"] != SQ.sha_file(a.opportunities):
        sys.exit("検査の結果が、今の機会の表と対応しない")
    lo, so = _jsonl(a.opportunities), _jsonl(a.short_opportunities)
    lc, sc = long_cells(lo), short_cells(so, a.rebuild)
    lp, sp = _planned_payloads(sel, lo, lc, CP2), _planned_payloads(sel, so, sc, CP2)
    cells = {**{f"long:{k}": (GD2.payload_hash(v) if v else None) for k, v in lp.items()},
             **{f"short:{k}": (GD2.payload_hash(v) if v else None) for k, v in sp.items()}}
    led = {r["call_id"]: r for r in Ledger(ledger_path(cfg), cfg["api"]).records() if r.get("call_id")}
    recs = [r for r in _jsonl(SHORT_SEL / "selections.jsonl") if r.get("status") == "ok"]
    ratio = sum(r["prompt_tokens"] for r in recs) / sum(r["est_tokens"] / CAL * 1.0 for r in recs)       # 実測 / estimate_tokens（補正なし）
    price = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
    mx_out = cfg["roles"]["ab_selector"]["max_completion_tokens"]
    toks = [estimate_tokens(v, 2.5) * ratio for v in list(lp.values()) + list(sp.values()) if v]
    exp = sum(t * price["input"] / 1e6 + 60 * price["output"] / 1e6 for t in toks)
    worst = max(toks) * price["input"] / 1e6 + mx_out * price["output"] / 1e6
    tot = Ledger(ledger_path(cfg), cfg["api"]).totals(list(led.values()))
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("compress_long_stage2") or {}
    frame = [r for r in led.values() if str(r.get("run_id", "")).startswith(FRAME_PREFIX)]
    room_usd = (ap.get("absolute_cap_usd") or 0) - tot["cost_usd"]
    n_sel = len(toks)
    est_rec = {"selection_calls_planned": n_sel, "long_cells": len(lc), "short_cells": len(sc), "not_reached_long_cells": sum(1 for v in lp.values() if v is None),
               "expected_usd": round(exp, 4), "conservative_usd": round(exp * 1.2 + 4 * worst, 4), "worst_single_call_usd": round(worst, 6),
               "ratio_measured_over_estimate": round(ratio, 4), "room_usd": round(room_usd, 6),
               "fits_budget": exp * 1.2 + 4 * worst <= room_usd,
               "selection_role_room": (ap.get("max_selection_calls") or 0) - sum(1 for r in frame if r.get("role") == "ab_selector"),
               "total_room": (ap.get("max_api_calls_this_frame") or 0) - len(frame),
               "output_tokens_room": (ap.get("max_output_tokens_total") or 0) - tot["output_tokens"],
               "output_tokens_worst_for_plan": (n_sel + 4) * mx_out,
               "ledger_now": {"usd": round(tot["cost_usd"], 6), "calls": tot["calls"], "output_tokens": tot["output_tokens"]}}
    est_rec["fits_calls"] = est_rec["selection_role_room"] >= n_sel and est_rec["total_room"] >= n_sel
    est_rec["fits_output_tokens"] = est_rec["output_tokens_room"] >= est_rec["output_tokens_worst_for_plan"]
    files = {"opportunities_long": SQ.sha_file(a.opportunities), "input_checks_long": SQ.sha_file(a.checks),
             "opportunities_short": SQ.sha_file(a.short_opportunities), "input_checks_short": SQ.sha_file(a.short_checks),
             "rebuild_short": SQ.sha_file(a.rebuild), "post_freeze_long": SQ.sha_file(a.opp_freeze)}
    fid = "nv15cl-presel-" + SQ.sha_bytes(json.dumps([files, cells], sort_keys=True).encode())[:12]
    ok = chk["summary"]["structural_pass"] and chs["summary"]["pass"] and est_rec["fits_budget"] and est_rec["fits_calls"] and est_rec["fits_output_tokens"]
    _write_json(a.out, {"freeze_id": fid, "stage": "before_selection", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": files,
                        "cells": cells, "estimate": est_rec, "checks_pass": {"long_structural": chk["summary"]["structural_pass"], "short_reuse": chs["summary"]["pass"]},
                        "start_ok": ok})
    print(json.dumps({"freeze_id": fid, "start_ok": ok, "estimate": est_rec}, ensure_ascii=False, indent=1))


def preselect_gate(a, stage, plan_cells, payloads):
    """選択の開始条件（偽の通信の検査でも同じ）: 選択の前の固定が開始可で、検査の結果・機会の表が固定と一致し、全セルの payload が固定と一致すること。"""
    if not a.preselect or not Path(a.preselect).exists():
        sys.exit("選択の前の固定（--preselect）が無い。候補選択を始めない")
    fz = json.loads(Path(a.preselect).read_text(encoding="utf-8"))
    if not fz.get("start_ok"):
        sys.exit("選択の前の固定で開始条件を満たしていない（検査不合格・見積もり超過）。候補選択を始めない")
    key = "opportunities_long" if stage == "select" else "opportunities_short"
    if SQ.sha_file(a.opportunities) != fz["files"][key]:
        sys.exit("機会の表が、選択の前の固定と一致しない")
    ck = "input_checks_long" if stage == "select" else "input_checks_short"
    if not a.checks or SQ.sha_file(a.checks) != fz["files"][ck]:
        sys.exit("検査の結果が、選択の前の固定と一致しない")
    prefix = "long:" if stage == "select" else "short:"
    bad = [c for c in plan_cells if fz["cells"].get(prefix + c) != (GD2.payload_hash(payloads[c]) if payloads.get(c) else None)]
    if bad:
        sys.exit(f"payload が選択の前の固定と一致しないセルがある: {bad[:5]}")
    return fz["freeze_id"]


def _select_loop(a, opps, conds, mod, plan_cells, out, run_id, stage):
    base = load_config(SQ.CONFIG)
    if a.fake:
        CPX._fake_ledger(base)
    info = api_gate(a, base, stage)
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=run_id)
    cfg["ab_selector"]["max_retries"] = min(cfg["ab_selector"].get("max_retries", 1), 1)
    payloads = _planned_payloads(builder(cfg), opps, plan_cells, mod)            # 本文の組み立てだけ（送信しない）
    info["preselect_freeze_id"] = preselect_gate(a, stage, plan_cells, payloads)       # 検査不合格・固定と不一致なら、ここで止まる
    out.mkdir(parents=True, exist_ok=True)
    pf = out / "plan.json"
    plan = {"cells": plan_cells}
    if pf.exists() and json.loads(pf.read_text(encoding="utf-8")) != plan:
        sys.exit("予定セルが既存の plan.json と違う")
    pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    guard = SendGuard(Ledger(ledger_path(cfg), cfg["api"]), info.get("caps") or STAGE2_CAPS, out / "send_log.jsonl")
    gst = guard.state()
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    sends = lambda cell: gst["keys"][SendGuard.key("ab_selector", {"cell": cell})]
    done = {k for k, r in prog.items() if r["status"] in CPX.TERMINAL or (r["status"] in CPX.TECHNICAL and not a.retry_technical)}
    not_resent = [k for k, r in prog.items() if r["status"] in CPX.TECHNICAL and a.retry_technical and sends(k) >= guard.caps["max_sends_per_key"]]
    done |= set(not_resent)                       # 1 セルの再試行は最大 1 回（再開を理由に追加しない）
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fk = None
    if a.fake:
        from nextver_fake_long import FakeLong
        fk = FakeLong(policy=getattr(a, "fake_policy", None) or "first")
    d_recorder.install_transport(fk)
    d_recorder.REC.set_out(out)
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": run_id, "gate": info,
                                 "not_resent_cell_limit": not_resent, "guard_before": {k: v for k, v in gst.items() if k != "keys"}})
    sel = GD2.GateSelector(cfg, api_key="fake-not-real" if a.fake else None)       # 記録用の通信を差し込んだ後に作る（前に作ると旧い通信を握る）
    orig_chat = install_guard(guard)
    stop, n_new = None, 0
    try:
        by = {o["opp_id"]: o for o in opps}
        for cell in plan_cells:
            if cell in done or payloads.get(cell) is None:
                continue
            oid, c, rr = cell.rsplit("|", 2)
            o, sn = by[oid], by[oid]["snapshot"]
            cc, ss, rec = mod.condition_input(c, sn)
            pay = payloads[cell]
            before = sends(cell)
            sel.call_meta = {"cell": cell, "experiment": stage}
            d_recorder.REC.trial_ctx = {"cell": cell}
            row = {"cell": cell, "opp_id": oid, "seq_id": o["seq_id"], "cond": c, "repeat": int(rr[1:]), "group": o["group"],
                   "branch": sn["gate"]["branch"], "payload_sha": GD2.payload_hash(pay), "est_tokens": est(pay), "sends_before_this_run": before,
                   "memory_version": (mod.MEMORY_VERSION if c == "C" else None), "memory": (rec.get("memory") if c == "C" else None)}
            try:
                x = sel.select(cc, ss, f"compress_long_{c}")
                row.update(status="ok", candidate_id=x["candidate_id"], attempts=x["meta"]["attempts"], call_ids="|".join(x["meta"]["call_ids"]),
                           cost_usd=x["meta"]["cost_usd_all_attempts"], prompt_tokens=x["meta"]["usage"]["prompt_tokens"],
                           completion_tokens=x["meta"]["usage"]["completion_tokens"], latency_ms=round(x["meta"]["latency_ms"], 1),
                           reason=x["rationale"], **score(o, sn["common"], x["candidate_id"]))
            except SelectorError as ex:
                row.update(status=f"selector_error:{ex.code}", errors="|".join(ex.meta.get("errors") or []),
                           attempts=len(ex.meta.get("attempt_log") or []),
                           cost_usd=round(sum(y.get("cost_usd") or 0 for y in ex.meta.get("attempt_log") or []), 6))
                if ex.code in ("budget_exceeded", "call_limit") or guard.tripped:
                    stop = {"at": cell, "reason": (guard.tripped or str(ex))[:300]}
            row["send_kind_first"] = "normal" if before == 0 else "resume_resend"
            _append(out / "selections.jsonl", row)
            _append(out / "progress.jsonl", {"cell": cell, "status": row["status"], "resend": before > 0})
            n_new += 1
            if stop:
                break
    finally:
        uninstall_guard(orig_chat)
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    gs = guard.state()
    meta = {"version": VERSION, "stage": stage, "planned": len(plan_cells),
            "terminal": sum(1 for c in plan_cells if c in prog and prog[c]["status"] in CPX.TERMINAL),
            "technical_failed": sum(1 for c in plan_cells if c in prog and prog[c]["status"] in CPX.TECHNICAL),
            "not_reached_cells": sum(1 for c in plan_cells if payloads.get(c) is None),
            "not_run": sum(1 for c in plan_cells if c not in prog and payloads.get(c) is not None),
            "new": n_new, "stopped": stop, "gate": info, "guard_after": {k: v for k, v in gs.items() if k != "keys"},
            "send_kinds_this_stage": dict(Counter(r["kind"] for r in _jsonl(out / "send_log.jsonl") if not r.get("blocked"))),
            "blocked_sends": sum(1 for r in _jsonl(out / "send_log.jsonl") if r.get("blocked"))}
    meta["complete"] = meta["terminal"] == len(plan_cells) - meta["not_reached_cells"] and not meta["not_reached_cells"]
    _write_json(out / "meta.json", meta)
    print(json.dumps({k: meta[k] for k in ("planned", "terminal", "technical_failed", "not_reached_cells", "not_run", "new", "stopped", "complete",
                                           "send_kinds_this_stage", "blocked_sends")}, ensure_ascii=False, default=str))


def cmd_select(a):
    opps = _jsonl(a.opportunities)
    _select_loop(a, opps, CONDS, CP2, long_cells(opps), Path(a.out_dir), a.run_id, "select")


def cmd_select_short(a):
    """旧短系列の C（compress-mem-v2）の再確認。C の入力が変わった 14 機会すべて × 2 回（失敗セルだけを選ばない）と、同じ 14 機会の F を各 1 回（時期差の確認。
    結果を見る前に実施を固定、2026-12-04）。"""
    opps = [o for o in _jsonl(a.opportunities) if o.get("reached")]
    _select_loop(a, opps, ("F", "C"), CP2, short_cells(opps, a.rebuild), Path(a.out_dir), a.run_id, "select_short")


def _get(sel, oid, c, r):
    x = sel.get(f"{oid}|{c}|r{r}")
    return x if x and x.get("status") == "ok" else None


def _main_table(opps, sel, conds, led):
    main, by_group = {}, {}
    for c in conds:
        rows = [(o, _get(sel, oid, c, r)) for oid, o in opps.items() for r in range(REPEATS)]

        def agg(rs):
            dfn = [(o, x) for o, x in rs if o.get("truth")]
            done = [x for o, x in rs if x]
            return {"in_interval": sum(1 for o, x in dfn if x and x.get("success") == 1), "defined_cells": len(dfn),
                    "misuse_proxy": sum(1 for o, x in rs if x and x.get("misuse_proxy")), "restricted_cells": sum(1 for o, x in rs if o.get("restricted")),
                    "no_truth_non_minimal_move": sum(1 for o, x in rs if x and not o.get("truth") and x.get("non_minimal_move")),
                    "no_truth_cells": sum(1 for o, x in rs if not o.get("truth")),
                    "mean_violation_m": round(sum(x["violation_m"] for o, x in dfn if x) / max(sum(1 for o, x in dfn if x), 1), 3),
                    "covered": sum(1 for o, x in dfn if x and x.get("covered")), "completed": len(done), "planned": len(rs),
                    "prompt_tokens_mean": round(sum(x["prompt_tokens"] for x in done) / max(len(done), 1), 1),
                    "cached_tokens_sum": sum((led.get(cid) or {}).get("cached_tokens") or 0 for x in done for cid in (x.get("call_ids") or "").split("|") if cid),
                    "selection_cost_usd": round(sum(float(x.get("cost_usd") or 0) for x in done), 6),
                    "latency_ms_mean": round(sum(x["latency_ms"] for x in done) / max(len(done), 1), 1)}
        main[c] = agg(rows)
        for g in sorted({o["group"] for o in opps.values()}):
            by_group.setdefault(g, {})[c] = agg([(o, x) for o, x in rows if o["group"] == g])
    return main, by_group


def _pairs(opps, sel, c1, c2):
    pc = Counter()
    for oid, o in opps.items():
        if not o.get("truth"):
            continue
        for r in range(REPEATS):
            x1, x2 = _get(sel, oid, c1, r), _get(sel, oid, c2, r)
            if not (x1 and x2):
                pc["incomplete"] += 1
                continue
            pc["better" if x2["success"] > x1["success"] else "worse" if x2["success"] < x1["success"] else "same"] += 1
    return dict(pc)


def report_long(out_dir, opps_path, hist_dir, spec_path, cfg, checks_path=None, provisional_points=None):
    out = Path(out_dir)
    opps = {o["opp_id"]: o for o in _jsonl(opps_path)}
    sel = {r["cell"]: r for r in _jsonl(out / "selections.jsonl")}
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    ledger_recs = Ledger(ledger_path(cfg), cfg["api"]).records()
    led = {r["call_id"]: r for r in ledger_recs if r.get("call_id")}
    main, by_group = _main_table(opps, sel, CONDS, led)
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    exec_status = Counter("obtained" if (sel.get(c) or {}).get("status") == "ok" else
                          ("not_reached" if not opps[c.rsplit("|", 2)[0]].get("reached") else
                           ("failed:" + sel[c]["status"]) if c in sel else "not_run") for c in plan["cells"])
    rep = {"execution": {"planned": len(plan["cells"]), **dict(exec_status), "complete": exec_status.get("obtained", 0) == len(plan["cells"])},
           "not_reached_points": [oid for oid, o in opps.items() if not o.get("reached")], "main": main, "by_group": by_group,
           "pairs": {"C_vs_F": _pairs(opps, sel, "F", "C"), "C_vs_R": _pairs(opps, sel, "R", "C"), "R_vs_F": _pairs(opps, sel, "F", "R")},
           "pairs_by_group": {g: {"C_vs_F": _pairs({k: v for k, v in opps.items() if v["group"] == g}, sel, "F", "C"),
                                  "C_vs_R": _pairs({k: v for k, v in opps.items() if v["group"] == g}, sel, "R", "C")}
                              for g in sorted({o["group"] for o in opps.values()})}}
    dfn = main["F"]["defined_cells"]
    rep["exploratory_points_C_minus_F"] = round(100 * (main["C"]["in_interval"] - main["F"]["in_interval"]) / max(dfn, 1), 1)
    rep["point_per_cell"] = round(100 / max(dfn, 1), 1)
    rep["per_opportunity"] = {oid: {"group": o["group"], "truth": o.get("truth"), "restricted": o.get("restricted"),
                                    **{c: [(x["distance_m"], x.get("success"), x.get("misuse_proxy")) if x else None for x in (_get(sel, oid, c, r) for r in range(REPEATS))]
                                       for c in CONDS},
                                    **{c + "_repeat_disagree": int(bool(_get(sel, oid, c, 0) and _get(sel, oid, c, 1) and
                                                                        _get(sel, oid, c, 0)["candidate_id"] != _get(sel, oid, c, 1)["candidate_id"])) for c in CONDS}}
                            for oid, o in opps.items()}
    # 実入力（実API の prompt_tokens）と、補正推定の K・H・R・M（別に示す）
    chk = {r["opp_id"]: r for r in json.loads(Path(checks_path).read_text(encoding="utf-8"))["points"]} if checks_path else {}
    prov = {f"{r['seq_id']}|{r['opportunity']}": r for r in _jsonl(provisional_points) if r.get("opportunity")} if provisional_points else {}
    rows = []
    for oid, o in opps.items():
        ck = chk.get(oid) or {}
        if not o.get("reached"):
            rows.append({"opp_id": oid, "group": o["group"], "reached": 0})
            continue
        m = {c: [x["prompt_tokens"] for x in (_get(sel, oid, c, r) for r in range(REPEATS)) if x] for c in CONDS}
        mt = {c: (statistics.mean(v) if v else None) for c, v in m.items()}
        row = {"opp_id": oid, "group": o["group"], "reached": 1, "turns_F": ck.get("turns_F"), "valid_full_history": ck.get("valid_full_history"),
               "measured_prompt_tokens": mt}
        if mt["F"] and mt["C"] and mt["R"]:
            row.update(reduction_C_vs_F_measured=round(1 - mt["C"] / mt["F"], 4), reduction_R_vs_F_measured=round(1 - mt["R"] / mt["F"], 4),
                       C_minus_R_measured=round(mt["C"] - mt["R"], 1), meets_30pct_measured=(1 - mt["C"] / mt["F"]) >= 0.3)
        e = ck.get("est_calibrated") or {}
        row["estimate_calibrated"] = {k: e.get(k) for k in ("K", "H", "R", "M", "F", "C", "reduction_C_vs_F")}
        pv = prov.get(oid)
        row["provisional"] = {"M": pv["cal"]["M"], "C": pv["cal"]["C"], "F": pv["cal"]["F"], "reduction_C_vs_F": pv["cal"]["reduction_C_vs_F"],
                              "turns_F": pv["turns_F"]} if pv else None
        row["memory_rec"] = ck.get("memory_rec")
        rows.append(row)
    rep["inputs_by_point"] = rows
    g_in = defaultdict(list)
    for r in rows:
        if r.get("reduction_C_vs_F_measured") is not None:
            g_in[r["group"]].append(r)
    rep["inputs_by_group"] = {g: {"points": len(v), "reduction_C_vs_F_measured_mean": round(statistics.mean(x["reduction_C_vs_F_measured"] for x in v), 4),
                                  "meets_30pct": sum(1 for x in v if x["meets_30pct_measured"]),
                                  "C_minus_R_measured_mean": round(statistics.mean(x["C_minus_R_measured"] for x in v), 1)} for g, v in g_in.items()}
    # ① 評価時点の実API（入力・出力・費用・遅延・キャッシュ・モデル・試行）
    sel_calls = [led[cid] for x in sel.values() for cid in (x.get("call_ids") or "").split("|") if cid in led]
    run_ids = {r.get("run_id") for r in sel_calls}
    all_sel = [r for r in ledger_recs if r.get("run_id") in run_ids]
    rep["eval_point_api"] = {c: {"cells_ok": main[c]["completed"],
                                 "prompt_tokens_sum": sum(x["prompt_tokens"] for x in sel.values() if x.get("cond") == c and x.get("status") == "ok"),
                                 "completion_tokens_sum": sum(x.get("completion_tokens") or 0 for x in sel.values() if x.get("cond") == c and x.get("status") == "ok"),
                                 "cost_usd_ledger": main[c]["selection_cost_usd"], "latency_ms_mean": main[c]["latency_ms_mean"],
                                 "cached_tokens_sum": main[c]["cached_tokens_sum"]} for c in CONDS}
    rep["eval_point_api_calls"] = {"ledger_records": len(all_sel), "ok": sum(1 for r in all_sel if r.get("status") == "ok"),
                                   "error": sum(1 for r in all_sel if r.get("status") != "ok"),
                                   "models": dict(Counter(r.get("response_model") or r.get("model") for r in all_sel)),
                                   "send_kinds": dict(Counter(r["kind"] for r in _jsonl(out / "send_log.jsonl") if not r.get("blocked"))),
                                   "blocked": sum(1 for r in _jsonl(out / "send_log.jsonl") if r.get("blocked"))}
    # ② 実際の解釈費用と状態形成の処理時間
    hist_meta = json.loads((Path(hist_dir) / "meta_histories.json").read_text(encoding="utf-8"))
    hist_ids = {r.get("run_id") for r in _jsonl(Path(hist_dir) / "runs.jsonl")}
    hist_run = [r for r in ledger_recs if r.get("run_id") in hist_ids and r.get("role") == "interpreter"]
    unit = interp_unit_costs(cfg)
    inc, _ = CPX.interp_increment(Path(hist_dir) / "record" / "api_calls.jsonl", unit["price"])
    utt_of = {r["call_id"]: r.get("utt") for r in ledger_recs if r.get("call_id")}
    real = defaultdict(list)
    for r in inc:
        real[r["seq"]].append({**r, "utt": utt_of.get(r["call_id"])})
    lat = [r.get("latency_ms") or 0 for r in hist_run]
    t0 = time.perf_counter()
    nb = 0
    for o in opps.values():
        if o.get("reached"):
            CP2.build_memory(o["snapshot"], CP1.window_start(o["snapshot"])[0])
            nb += 1
    mem_ms = (time.perf_counter() - t0) * 1000 / max(nb, 1)
    rep["interpretation_actual"] = {"calls": len(hist_run), "ok": sum(1 for r in hist_run if r.get("status") == "ok"),
                                    "error": sum(1 for r in hist_run if r.get("status") != "ok"),
                                    "usd_ledger": round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in hist_run), 6),
                                    "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in hist_run),
                                    "completion_tokens": sum(r.get("completion_tokens") or 0 for r in hist_run),
                                    "cached_tokens": sum(r.get("cached_tokens") or 0 for r in hist_run),
                                    "models": dict(Counter(r.get("response_model") or r.get("model") for r in hist_run)),
                                    "latency_ms_mean": round(statistics.mean(lat), 1) if lat else None, "latency_s_sum": round(sum(lat) / 1000, 1),
                                    "histories_wall_s": hist_meta.get("wall_seconds"),
                                    "local_processing_s_estimate": (round(hist_meta["wall_seconds"] - sum(lat) / 1000, 1) if hist_meta.get("wall_seconds") else None),
                                    "memory_build_ms_mean": round(mem_ms, 3),
                                    "state_increment_usd_allocated_estimate": round(sum(r["state_increment_usd"] for r in inc), 6),
                                    "note": "local_processing は履歴生成の壁時計から API の遅延の合計を引いた値（状態の更新・計画・記録を含む。状態の更新だけを分けて測ってはいない）"}
    # ③ 全提案経路についての推定累積収支（モデル試算）
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    cal = calibrate()
    pts, utts = collect_points(hist_dir, spec, opps_path)
    prow = point_rows(pts, cal, builder(cfg), spec)
    rep["costs_prefix_model_estimate"] = {"all_proposals": prefix_costs(prow, cal, unit, utts, real_interp=real),
                                          "multi_candidate_only": prefix_costs(prow, cal, unit, utts, real_interp=real, min_candidates=2),
                                          "note": "評価時点以外の提案時点も含む累積収支は、実際の推定状態と推定 payload（補正比）による試算で、"
                                                  "全系列を各方式で閉ループ実行した実測の総費用ではない。解釈の費用は実測（発話の番号で対応付け）"}
    rep["definition"] = SCORING_RULES["costs"]
    rep["note"] = "制御された人工系列の固定履歴診断。反復は独立標本ではなく、正式な非劣性・同等性は主張しない"
    _write_json(out / "report.json", rep)
    keys = ["cell", "opp_id", "cond", "repeat", "group", "branch", "status", "candidate_id", "distance_m", "moved_m", "is_min_move", "success",
            "violation_m", "misuse_proxy", "in_restricted_band", "non_minimal_move", "covered", "prompt_tokens", "completion_tokens", "est_tokens",
            "cost_usd", "latency_ms", "attempts", "sends_before_this_run", "reason"]
    with open(out / "selections.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for c in plan["cells"]:
            if c in sel:
                w.writerow(sel[c])
    return rep


def report_short_v2(out_dir, opps_path, cfg, checks_path=None, rebuild_path=None):
    """C（compress-mem-v2）の新しいセルと、compress-v1 の F・R の選択（送信本文が一致）を対にする。
    旧 C を再利用するのは、入力不変を確かめた Q3・O2 と Q8・O1 だけ（payload の一致を検証）。変わった 14 機会の C が欠けていれば欠けたまま数える。
    F の時期差の確認は別の補助結果として示す。同時に全条件を取り直した比較ではない。"""
    out = Path(out_dir)
    opps = {o["opp_id"]: o for o in _jsonl(opps_path) if o.get("reached")}
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))["cells"]
    new = {r["cell"]: r for r in _jsonl(out / "selections.jsonl")}
    old = {r["cell"]: r for r in _jsonl(SHORT_SEL / "selections.jsonl")}
    chk = json.loads(Path(checks_path).read_text(encoding="utf-8")) if checks_path else {"rows": []}
    reusable_c = {r["opp_id"]: r["C"]["payload_sha_v2"] for r in chk["rows"] if r.get("reuse_old_C_ok")}
    reuse_fr = {r["opp_id"] for r in chk["rows"] if r.get("reuse_F_R_ok")}
    merged, reuse_log = {}, []
    for k, v in old.items():
        oid, c = v["opp_id"], v["cond"]
        if c in ("F", "R") and oid in reuse_fr:
            merged[k] = v
        elif c == "C" and oid in reusable_c:
            ok = v.get("payload_sha") == reusable_c[oid]
            reuse_log.append({"cell": k, "payload_match": ok})
            if ok:
                merged[k] = v
    for k, v in new.items():
        if v.get("cond") == "C":
            merged[k] = v
    led = {r["call_id"]: r for r in Ledger(ledger_path(cfg), cfg["api"]).records() if r.get("call_id")}
    main, by_group = _main_table(opps, merged, CONDS, led)
    c_new_plan = [c for c in plan if c.split("|")[2] == "C"]
    f_plan = [c for c in plan if c.split("|")[2] == "F"]

    def status(cells):
        st = Counter("obtained" if (new.get(c) or {}).get("status") == "ok" else
                     ("failed:" + new[c]["status"]) if c in new else "not_run" for c in cells)
        return {"planned": len(cells), **dict(st), "complete": st.get("obtained", 0) == len(cells)}
    drift = [(old.get(c), new.get(c)) for c in f_plan]
    rep = {"execution": {"C_v2": status(c_new_plan), "F_drift": status(f_plan)},
           "main_C_v2_with_reused_F_R": main, "by_group": by_group,
           "pairs": {"C_v2_vs_F_v1": _pairs(opps, merged, "F", "C"), "C_v2_vs_R_v1": _pairs(opps, merged, "R", "C")},
           "reuse": {"F_R_opportunities": sorted(reuse_fr), "old_C_reused_cells": reuse_log,
                     "missing_C_v2_cells_not_filled": [c for c in c_new_plan if (new.get(c) or {}).get("status") != "ok"]},
           "C_v1_result_kept": "C v1 25/28（compress-v1 の結果。書き換えない）",
           "F_drift_check": {"cells": len(f_plan), "obtained": sum(1 for a_, b_ in drift if b_ and b_.get("status") == "ok"),
                             "same_candidate": sum(1 for a_, b_ in drift if a_ and b_ and b_.get("status") == "ok" and a_.get("candidate_id") == b_.get("candidate_id")),
                             "same_success": sum(1 for a_, b_ in drift if a_ and b_ and b_.get("status") == "ok" and a_.get("success") == b_.get("success")),
                             "new_in_interval": sum(1 for a_, b_ in drift if b_ and b_.get("status") == "ok" and b_.get("success") == 1),
                             "old_in_interval_same_cells": sum(1 for a_, b_ in drift if a_ and a_.get("success") == 1),
                             "defined_cells": sum(1 for c in f_plan if opps[c.split("|")[0] + "|" + c.split("|")[1]].get("truth"))},
           "note": "F・R は compress-v1 の選択の再利用（送信本文の一致を確認）で、C v2 とは実行の時期が違う。同時に全条件を取り直した比較ではない。"
                   "F の時期差の確認は補助結果"}
    _write_json(out / "report_short_v2.json", rep)
    return rep


def cmd_report(a):
    cfg = cfg_free("report")
    if a.short:
        r = report_short_v2(a.out_dir, a.opportunities, cfg, a.checks, a.rebuild)
    else:
        r = report_long(a.out_dir, a.opportunities, a.hist_dir, a.spec, cfg, a.checks, a.provisional_points)
    print(json.dumps({k: v for k, v in r.items() if k in ("execution", "main", "pairs", "exploratory_points_C_minus_F", "main_C_v2_with_reused_F_R")},
                     ensure_ascii=False, indent=1, default=str))


# ===================================================================== 12. 第2段階の見積もり
def cmd_stage2_estimate(a):
    cfg = cfg_free()
    dc = json.loads(Path(a.decomp).read_text(encoding="utf-8"))
    rb = json.loads(Path(a.rebuild_summary).read_text(encoding="utf-8"))
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    unit = dc["interp_unit"]
    p_sel = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
    n_utt_plan = sum(1 for s in spec["sequences"] for st in s["steps"] if st.get("say"))
    fk = json.loads((Path(a.long_run) / "fake_check.json").read_text(encoding="utf-8"))
    tr = _jsonl(Path(a.long_run) / "transcripts.jsonl")
    n_utt_fake = sum(1 for t in tr if t.get("kind") in UTTER_KINDS)
    extra_max = sum((st["react"].get("max_utterances", 1) - 1) + (1 if st.get("scope_answer") else 0)
                    for s in spec["sequences"] for st in s["steps"] if st.get("say") and st["react"]["mode"] in ("numeric", "evaluative"))
    n_scope = sum(1 for s in spec["sequences"] for st in s["steps"] if st.get("scope_answer"))
    interp_lo, interp_mid, interp_hi = n_utt_plan + n_scope, n_utt_fake, n_utt_plan + extra_max
    ev = dc["long_eval_points"]
    n_points = len(ev)
    sel_long_calls = n_points * len(CONDS) * REPEATS
    out_tok = 60
    sel_long_usd = sum((e[c] * p_sel["input"] + out_tok * p_sel["output"]) / 1e6 for e in ev for c in ("F", "Rp", "C")) * REPEATS
    worst_sel = max(e["F"] for e in ev) * p_sel["input"] / 1e6 + cfg["roles"]["ab_selector"]["max_completion_tokens"] * p_sel["output"] / 1e6
    worst_int = unit["prompt_tokens_mean"] * 1.2 * unit["price"]["input"] / 1e6 + cfg["roles"]["interpreter"]["max_completion_tokens"] * unit["price"]["output"] / 1e6
    short_c = rb["stage2_short_recheck"]
    calls = {"interpretation_state_formation": {"min_all_first_try": interp_lo, "expected_as_fake_driver": interp_mid, "max_by_retry_rules": interp_hi},
             "selection_long_FRC": sel_long_calls,
             "selection_short_C_v2": short_c["cells_C_v2"], "selection_short_F_drift_optional": short_c["optional_F_drift_check_cells"],
             "connectivity": "最初の予定セルと兼ねる（追加 0）", "resend_max": 4}
    usd_exp = {"interpretation": [round(interp_lo * unit["full_mean"], 4), round(interp_hi * unit["full_mean"], 4)],
               "selection_long": round(sel_long_usd, 4), "selection_short_C_v2": short_c["cost_estimate_usd"]["C_v2_cells"],
               "selection_short_F_drift_optional": short_c["cost_estimate_usd"]["optional_F_drift"]}
    exp_hi = usd_exp["interpretation"][1] + usd_exp["selection_long"] + usd_exp["selection_short_C_v2"] + usd_exp["selection_short_F_drift_optional"]
    exp_lo = usd_exp["interpretation"][0] + usd_exp["selection_long"] + usd_exp["selection_short_C_v2"]
    cons = exp_hi * 1.2 + 4 * max(worst_sel, worst_int)
    led = Ledger(ledger_path(cfg), cfg["api"])
    tot = led.totals(led.records())
    lat_int = unit.get("latency_ms_mean") or 4350
    total_calls_hi = interp_hi + sel_long_calls + short_c["cells_C_v2"] + short_c["optional_F_drift_check_cells"] + 4
    res = {"calls": calls, "calls_total_range": [interp_lo + sel_long_calls + short_c["cells_C_v2"], total_calls_hi],
           "usd_expected": usd_exp, "usd_expected_total_range": [round(exp_lo, 4), round(exp_hi, 4)], "usd_conservative": round(cons, 4),
           "worst_case_single_call_usd": {"selection": round(worst_sel, 6), "interpretation": round(worst_int, 6)},
           "basis": {"interpretation_per_call_usd": round(unit["full_mean"], 6), "selection_tokens": "評価時点の F・R・C の補正済み推定（仮状態のメモリ）",
                     "output_tokens_per_selection": out_tok, "fake_interpreter_calls": fk["fake_calls"], "planned_utterance_steps": n_utt_plan,
                     "max_extra_utterances_by_retry_rules": extra_max},
           "time_minutes": {"api_wait_estimate": round((interp_hi * 6.0 + (sel_long_calls + short_c["cells_C_v2"] + short_c["optional_F_drift_check_cells"]) * 3.0) / 60, 1),
                            "basis": "解釈 1 回 約 4〜8 秒（compress-v1 の実測平均 4.35 秒、余裕を見て 6 秒）、選択 1 回 約 2.5〜3 秒。逐次実行",
                            "work_time_separate": "凍結・検査・集計・文書化の作業時間は API の待ち時間と別（見積もりに含めない）"},
           "ledger_now": {"usd": round(tot["cost_usd"], 6), "calls": tot["calls"], "output_tokens": tot["output_tokens"]},
           "cumulative_caps_room": {"calls": 10000 - tot["calls"], "output_tokens": 1500000 - tot["output_tokens"]},
           "note": "目安（$3〜$5、API 実行 1 時間以内）は確約ではない。最終本文（実LLM の解釈による状態）が未確定なので、選択の入力は幅で示した"}
    _write_json(a.out, res)
    print(json.dumps(res, ensure_ascii=False, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("retention")
    s.add_argument("--opportunities", default=str(SHORT_OPPS))
    s.add_argument("--out", required=True)
    s.add_argument("--summary", required=True)
    s = sub.add_parser("rebuild-short")
    s.add_argument("--opportunities", default=str(SHORT_OPPS))
    s.add_argument("--out", required=True)
    s.add_argument("--summary", required=True)
    s = sub.add_parser("fake-histories")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--run-dir", required=True)
    s = sub.add_parser("points")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--long-run", required=True)
    s.add_argument("--out-dir", required=True)
    s = sub.add_parser("freeze-design")
    s.add_argument("--out", default=str(CL / "freeze_long_design_v1.json"))
    s = sub.add_parser("freeze-addendum")
    s.add_argument("--design-freeze", default=str(CL / "freeze_long_design_v1.json"))
    s.add_argument("--out", default=str(ADDENDUM))
    s.add_argument("--reason", default="")
    s.add_argument("--approval", default="")
    s = sub.add_parser("stage2-estimate")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--decomp", required=True)
    s.add_argument("--rebuild-summary", required=True)
    s.add_argument("--long-run", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("histories")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--run-dir", required=True)
    s.add_argument("--run-id", default="nv15-cmplong-hist-fake")
    s.add_argument("--fake", action="store_true")
    s.add_argument("--resume", action="store_true")
    s.add_argument("--retry-technical", action="store_true")
    s.add_argument("--design-freeze", default=str(CL / "freeze_long_design_v1.json"))
    s.add_argument("--design-addendum", default=str(ADDENDUM))
    s.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s = sub.add_parser("opportunities")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--run-dir", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--freeze-out", required=True)
    s.add_argument("--design-freeze", default=str(CL / "freeze_long_design_v1.json"))
    s = sub.add_parser("check-inputs")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--opportunities", required=True)
    s.add_argument("--provisional", default=str(CL / "free" / "long_fake_hist" / "opportunities.jsonl"))
    s.add_argument("--out", required=True)
    s = sub.add_parser("check-short")
    s.add_argument("--opportunities", default=str(SHORT_OPPS))
    s.add_argument("--rebuild", default=str(CL / "free" / "rebuild_short_v2.jsonl"))
    s.add_argument("--out", required=True)
    s = sub.add_parser("freeze-preselect")
    s.add_argument("--opportunities", required=True)
    s.add_argument("--opp-freeze", required=True)
    s.add_argument("--checks", required=True)
    s.add_argument("--short-opportunities", default=str(SHORT_OPPS))
    s.add_argument("--short-checks", required=True)
    s.add_argument("--rebuild", default=str(CL / "free" / "rebuild_short_v2.jsonl"))
    s.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s.add_argument("--out", required=True)
    for name in ("select", "select-short"):
        s = sub.add_parser(name)
        s.add_argument("--opportunities", required=True)
        s.add_argument("--opp-freeze", default=None)
        s.add_argument("--checks", required=True)
        s.add_argument("--preselect", required=True)
        s.add_argument("--out-dir", required=True)
        s.add_argument("--run-id", default="nv15-cmplong-sel-fake")
        s.add_argument("--fake", action="store_true")
        s.add_argument("--fake-policy", default="first")
        s.add_argument("--retry-technical", action="store_true")
        s.add_argument("--design-freeze", default=str(CL / "freeze_long_design_v1.json"))
        s.add_argument("--design-addendum", default=str(ADDENDUM))
        s.add_argument("--budget", default=str(NV / "budget_nextver.json"))
        if name == "select-short":
            s.add_argument("--rebuild", default=str(CL / "free" / "rebuild_short_v2.jsonl"))
    s = sub.add_parser("report")
    s.add_argument("--spec", default=str(SPEC_LONG))
    s.add_argument("--out-dir", required=True)
    s.add_argument("--opportunities", required=True)
    s.add_argument("--hist-dir", default=None)
    s.add_argument("--checks", default=None)
    s.add_argument("--provisional-points", default=str(CL / "free" / "points_long.jsonl"))
    s.add_argument("--rebuild", default=str(CL / "free" / "rebuild_short_v2.jsonl"))
    s.add_argument("--short", action="store_true")
    a = ap.parse_args(argv)
    {"report": cmd_report, "retention": cmd_retention, "rebuild-short": cmd_rebuild_short, "fake-histories": cmd_fake_histories,
     "points": cmd_points, "freeze-design": cmd_freeze_design, "freeze-addendum": cmd_freeze_addendum, "stage2-estimate": cmd_stage2_estimate,
     "histories": cmd_histories, "opportunities": cmd_opportunities, "check-inputs": cmd_check_inputs, "check-short": cmd_check_short,
     "freeze-preselect": cmd_freeze_preselect, "select": cmd_select, "select-short": cmd_select_short}[a.cmd](a)


if __name__ == "__main__":
    main()
