"""pw-dev-v10（担当 S）: 地表別評価の対話処理への接続（E12）と、公開環境の定義と候補集合の分離（E13）の、無送信の確認（新規の研究 API は使わない。送信 0 回）。

  connect   … E12-A: v9 の 4 班型 × 5 班型の機構確認（Sa・Sb_R2・Sb_R3・Sc × T0・T1）を、対話処理（run_support10）の経路で通し、v9 の保存値と照合する
  switch    … E12-B: 同じ公開環境の中で評価項目だけを切り替える 2×2（環境 E0／EP_center × H5 の項目 event_area／surf_paved）と、明示された許容条件（人工）
  dialogue  … E12-C: 地表の希望の記録・変更・撤回を、選んだ案を次の基準案にする対話処理で通す人工の 3 巡（D-off・D-core・D-ext・D-art）
  regress   … E12-D: 規則 surface を切ると既存の値・選択が変わらないこと、入れても地表の語のない発話では変わらないこと
  defs      … E13-A: 候補の形・置き場を足した時に変わる評価定義の値（CS0・CS1a・CS1b・CS1）
  cs        … E13-B: 公開環境の定義を凍結した時と、候補集合の spec から作り直した時の、共通候補の値の一致（CS0 ⊂ CS1）
  meaning   … E13-C: 評価範囲の一貫性と、原発話の意味との対応（定義の側の整理）
  all       … 上の全て
発話は開発担当が書いた人工の文と、出力仕様に沿って書いた模擬の抽出出力で、実LLM の抽出でも本人役の反応でもない。
条件は protocol/prereg_v10.json の E12・E13 と protocol/prereg_v10_surface.json（計算の前に保存）。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v10/runs/pw-v10-20261219a/surface/ と env/。v9 以前の保存先には書かない。旧版のコードは変えない。
"""
import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.setdefault("PW_V7_SCRATCH", os.environ.get("PW_V10_SCRATCH", os.environ.get("PW_V9_SCRATCH", "/private/tmp/claude-501/s/285078672794/scratchpad/v8_work")))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v7 as V7  # noqa: E402  （R2 の公開環境・保存記録・候補集合を再利用する。v7 の出力先には書かない）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w9 import surface9 as SF9  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w10 import surface10 as SF10  # noqa: E402
from plaza_backend.consensus_w10.records10 import RecordStore10  # noqa: E402

sys.argv = _ARGV
R = V7.R
OUT10 = V7.PW.OUT / "v10"
RUN_ID = "pw-v10-20261219a"
RUN = OUT10 / "runs" / RUN_ID
SDIR, EDIR = RUN / "surface", RUN / "env"
V9S = V7.PW.OUT / "v9" / "runs" / "pw-v9-20261219a" / "surface"
MODES = ("A", "B", "E")
PERSONS_M = ["H4", "H5"]
jdump, load, sha_obj = V7.jdump, V7.load, V7.sha_obj
UTT = {"H4": "中央に広い芝生の広場がほしいです", "H5": "中央に、催しに使える広くて平らな舗装の広場がほしいです"}       # v9 と同じ人工の文
TIME_POINTS = {"T0": ("r1A", 0, "公開の初期配置 P000（ベンチなし・芝生なし）。候補は R2 の r1A の round0 の集合"), "T1": ("r2B", 2, "r2B の実際の提示案 P002（ベンチ 3 台・芝生「大」）。候補は r2B の round2 の集合")}
SHAPE_JA = {"none": "なし", "small": "小", "mid": "中", "large": "大", "octagon": "八角形", "wide": "広（人工の追加候補）"}


def prereg_sha():
    return {n: (OUT10 / "protocol" / f"{n}.sha256").read_text(encoding="utf-8").split()[0] for n in ("prereg_v10", "prereg_v10_surface")}


def head(version, kind):
    return {"version": version, "kind": kind, "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "owner": "担当 S"}


# ==================================================================================== 共通: 公開環境・模擬の抽出出力・入力
_ENVS = {}


def envs():
    if not _ENVS:
        e = R.env()
        _ENVS["E0"] = SF10.PublicEnv(e["spec"], e["settings"], name="E0")
        _ENVS["EP_center"] = SF10.PublicEnv(e["spec"], e["settings"], name="EP_center", with_paved_center=True)
    return _ENVS


def cfg_m(**kw):
    c = copy.deepcopy(R.env()["settings"])
    c.update(persons=list(PERSONS_M), apply_mode="B", max_proposals=10)
    c.update(kw)
    return c


def mock(type_, span, item=None, label=None, direction=None, persistence="persistent", **kw):
    """出力仕様（pw-iprime-v3）に沿った模擬の抽出出力の 1 件（実LLM の抽出ではない）。"""
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=type_, span=span, item=item, direction=direction, persistence=persistence)
    if label:
        it["scope"] = {"type": "label", "labels": [label], "logic": None, "text": None}
    it.update(kw)
    return it


def center_scope(env):
    return {"kind": "geographic", "label": "中央", "basis": env.scopes["中央"]["basis"]}


def make_input(utts, props=(), empty_rounds=(), spec=None, cfg=None):
    c = cfg or cfg_m()
    if empty_rounds:
        c = dict(c, empty_rounds=list(empty_rounds))
    return R4.build_support_input4(spec or R.env()["spec"], utts, list(props), (), c, None, None)


def variant_of(cand_or_state):
    st = cand_or_state.get("state", cand_or_state)
    r = next((r for r in st["regions"] if r["use"] == "lawn"), None)
    return (r or {}).get("variant")


def ops_text(c):
    return V7.P6.P3.ops_text(c["ops"]) if c.get("ops") else "（変更なし）"


class Measure:
    """同じ候補の測定値（採点に使う項目とは独立に、全ての量を同じ定義で数える）。E0 と EP_center の地表別の値を並べる。"""

    def __init__(self, cx):
        self.ev = cx["ev"]
        es = envs()
        self.center = center_scope(es["E0"])
        self.sev = {n: P10.surface_evaluator(self.ev, cx["scene"], es[n].surface()) for n in ("E0", "EP_center")}
        self._c = {}

    def of(self, c):
        k = c.get("physical_key") or c["cand_id"]
        if k not in self._c:
            f = c["features"]
            row = {"lawn_variant": variant_of(c), "lawn_area": f["lawn_area"], "event_area_site": f["event_area"], "event_area_center": self.ev.value(c, "event_area", self.center),
                   "seats": f["seats"], "bench_count": f["bench_count"]}
            for n, sev in self.sev.items():
                row[n] = {it: sev.value(c, it, self.center) for it in ("surf_soil", "surf_lawn", "surf_paved", "surf_unknown", "surf_any")}
                row[n]["surf_any_site"] = sev.value(c, "surf_any", None)
            self._c[k] = row
        return self._c[k]


def person_view(row):
    return {p: {"U": v["U"], "s": v["s"], "w": v["w"], "values": {k: [{kk: d.get(kk) for kk in ("scope_key", "value", "s") if d.get(kk) is not None} for d in ds] for k, ds in v["detail"].items()}}
            for p, v in row["per_person"].items()}


def row_view(x, c, meas):
    return {"cand_id": x["cand_id"], "rank": x["rank"], "n_edits": x["n_edits"], "ops_text": ops_text(c), "lawn_variant": variant_of(c), "F": x["F"], "M": x["M"], "total": x["total"],
            "unmet_total": x.get("unmet_total"), "per_person": person_view(x), "measured": meas.of(c),
            "conditions": [{kk: cc.get(kk) for kk in ("source", "record_kind", "person", "item", "scope_key", "met", "value", "shortage") if cc.get(kk) is not None} for cc in x.get("conditions") or []]}


def point_setup(tid):
    did, k, label = TIME_POINTS[tid]
    rr = V7.dialogue(did)["rounds"][f"round{k}"]
    base_id = rr["base"]
    cands = V7.get_set(did, k)
    utts = [{"utterance_id": f"{p}-s01", "person": p, "text": UTT[p], "round": f"round{k}", "base_proposal_id": base_id} for p in PERSONS_M]
    return {"tid": tid, "did": did, "k": k, "label": label, "base_id": base_id, "cands": cands, "set_hash": CA.candidate_set_hash(cands), "saved_set_hash": rr["candidates"]["set_hash"],
            "utts": utts, "props": V7.props_upto(did, k), "empty": [f"round{j}" for j in range(k)]}


R1_OUT = {"H4-s01": {"evidence": [mock("wish", UTT["H4"], "lawn_area", "中央", "+")]}, "H5-s01": {"evidence": [mock("wish", UTT["H5"], "event_area", "中央", "+")]}}


def run_point(pt, env, rules, raw_outputs, artificial=None, hook=None):
    def cand(base_id, next_id, base_state, cx, named_ids=()):
        return pt["cands"], {"source": "R2 の保存した候補集合（旧版の規則で作り直し、保存した集合ハッシュと照合）", "set_hash": pt["set_hash"]}
    inp = make_input(pt["utts"], pt["props"], pt["empty"])
    rec = P10.run_support10(inp, rules=rules, raw_outputs=raw_outputs, event_source="reinterpret", cand_provider=cand, context_provider=env.context_provider(R.env()["spec"], cfg_m()),
                            select_rounds={pt["k"]}, artificial_events=artificial, row_hook=hook, surface=env.surface())
    rr = next(r for r in rec["rounds"] if r["round"] == f"round{pt['k']}")
    return rec, rr


def active_wishes(rr):
    out = {}
    for p in PERSONS_M:
        ws = rr["records_after"][p]["wishes"]
        out[p] = sorted(f"{k}|{w['direction']}|{w['status']}" for k, w in ws.items())
    return out


# ==================================================================================== E12-A: v9 の機構確認を対話処理の経路で再現する
A_SCHEMES = {"Sa": ("E0", {}, "R1", None), "Sb_R2": ("EP_center", {"surface": True}, "R1", None), "Sb_R3": ("EP_center", {"surface": True}, "R3", "surf_paved"), "Sc": ("E0", {"surface": True}, "R3", "surf_paved")}


def cmd_connect(a):
    t0 = time.time()
    ref = load(V9S / "mechanism_4x5.json")
    es = envs()
    rows, pts = [], []
    for tid in TIME_POINTS:
        pt = point_setup(tid)
        rp = next(p for p in ref["points"] if p["time_point"] == tid)
        prow = {"time_point": tid, "label": pt["label"], "base": pt["base_id"], "n_candidates": len(pt["cands"]), "set_hash_matches_saved": pt["set_hash"] == pt["saved_set_hash"], "schemes": {}}
        for sname, (ename, rules, route, item) in A_SCHEMES.items():
            env = es[ename]
            if route == "R1":
                raw, art = R1_OUT, None
            else:           # ④: H5 の地表別の希望を人工に与える（H5 の模擬の抽出出力は根拠なし）
                raw = {"H4-s01": R1_OUT["H4-s01"], "H5-s01": {"evidence": []}}
                art = {"H5-s01": [SF10.surface_event("H5", "H5-s01", pt["base_id"], item, center_scope(env), span=UTT["H5"])]}
            rec, rr = run_point(pt, env, rules, raw, art)
            v9 = rp["schemes"][sname]
            by = {c["cand_id"]: c for c in pt["cands"]}
            per = {}
            for m in MODES:
                s = rr["selection"][m]
                r9 = v9["by_mode"][m]["chosen"]
                ok = {"chosen": s["chosen"] == r9["cand_id"], "total": s["total_chosen"] == r9["total"], "U": s["U_chosen"] == {p: r9["per_person"][p]["U"] for p in PERSONS_M},
                      "n_ties": s["n_ties"] == v9["by_mode"][m]["n_ties"], "weights": s["weights"] == v9["by_mode"][m]["weights"]}
                per[m] = {"chosen": s["chosen"], "lawn_variant": variant_of(by[s["chosen"]]), "ops_text": s["ops_text"] or "（変更なし）", "total": s["total_chosen"], "U": s["U_chosen"], "v9_chosen": r9["cand_id"], "equal": ok,
                          "all_equal": all(ok.values())}
                rows.append({"time_point": tid, "scheme": sname, "mode": m, "all_equal": all(ok.values())})
            wishes = active_wishes(rr)
            v9w = {p: sorted(w.rsplit("|", 1)[0] for w in v9["records"][p]["active_wishes"]) for p in PERSONS_M}
            mine = {p: sorted(w.rsplit("|", 1)[0] for w in wishes[p] if w.endswith("|active")) for p in PERSONS_M}
            prow["schemes"][sname] = {"environment": ename, "rules": rec["rules"]["changed_from_v6"], "route": {"R1": "①（構造化項目）" + ("＋②（地表の語の付け替え）" if rules.get("surface") else ""), "R3": "④（人工のイベント）"}[route],
                                      "by_mode": per, "modes_agree": rr["modes_agree"], "active_wishes": wishes, "active_wish_items_equal_v9": mine == v9w,
                                      "interpretation": [{"utterance_id": x["utterance_id"], "added_surface": (x.get("added") or {}).get("surface")} for x in rec["interpretation"]],
                                      "artificial": rec["artificial"]["events"], "surface_layers": rec["surface"]}
        pts.append(prow)
    out = dict(head("pw-v10-surface-connect-v1", "reproduction（v9 の保存値を、対話処理の経路で再現する確認）"), reference="v9/runs/pw-v9-20261219a/surface/mechanism_4x5.json",
               n=len(rows), n_equal=sum(1 for r in rows if r["all_equal"]), all_equal=all(r["all_equal"] for r in rows), wishes_equal=all(s["active_wish_items_equal_v9"] for p in pts for s in p["schemes"].values()),
               rows=rows, points=pts, wall_sec=round(time.time() - t0, 1),
               note="v9 は記録（RecordStore6 に地表の項目を足したクラス）と採点（score5）を診断の中で直接呼んでいた。ここでは同じ入力を、公開の入力実体 → run_support10（interpret10・RecordStore10・score10）の経路で通した")
    jdump(SDIR / "connect_reproduction.json", out)
    print(json.dumps({"connect": f"{out['n_equal']}/{out['n']}", "wishes_equal": out["wishes_equal"], "sec": out["wall_sec"]}, ensure_ascii=False))
    return out


# ==================================================================================== E12-B: 同じ公開環境の中で評価項目だけを切り替える 2×2
B_CELLS = {
    "E0×event_area": ("E0", {}, None), "E0×surf_paved": ("E0", {"surface": True}, None), "EP_center×event_area": ("EP_center", {}, None), "EP_center×surf_paved": ("EP_center", {"surface": True}, None),
    "EP_center×surf_paved+min500": ("EP_center", {"surface": True, "level": True}, 500.0), "EP_center×surf_paved+min600": ("EP_center", {"surface": True, "level": True}, 600.0),
}
TOL = (500.0, 600.0)


def _switch_hook(pt, meas, store_out):
    def hook(mode, r, cands, base_cand, ev_use, ctx):
        by = {c["cand_id"]: c for c in cands}
        rows = r["rows"]
        bs = r["by_id"][base_cand["cand_id"]]
        top = rows[0]
        classes = {k: 0 for k in SF10.CHANGE_CLASSES}
        best_by_class = {}
        tol = {str(int(t)): {"n_meeting": 0, "n_meeting_and_H4_improves": 0, "n_meeting_and_H4_not_worse": 0} for t in TOL}
        for x in rows:
            d4, d5 = x["per_person"]["H4"]["U"] - bs["per_person"]["H4"]["U"], x["per_person"]["H5"]["U"] - bs["per_person"]["H5"]["U"]
            cl = SF10.classify_change(d4, d5)
            classes[cl] += 1
            if cl not in best_by_class:
                best_by_class[cl] = {"cand_id": x["cand_id"], "rank": x["rank"], "lawn_variant": variant_of(by[x["cand_id"]]), "ops_text": ops_text(by[x["cand_id"]]), "dU": {"H4": round(d4, 9), "H5": round(d5, 9)}}
            pv = meas.of(by[x["cand_id"]])["EP_center"]["surf_paved"]
            for t in TOL:
                if pv >= t - 1e-9:
                    tol[str(int(t))]["n_meeting"] += 1
                    tol[str(int(t))]["n_meeting_and_H4_improves"] += int(d4 > 1e-9)
                    tol[str(int(t))]["n_meeting_and_H4_not_worse"] += int(d4 > -1e-9)
        cap = {}
        for p in PERSONS_M:
            us = [x["per_person"][p]["U"] for x in rows]
            cap[p] = {"U_base": bs["per_person"][p]["U"], "U_max_in_candidates": max(us), "U_min_in_candidates": min(us), "base_at_candidate_max": bs["per_person"][p]["U"] >= max(us) - 1e-12,
                      "base_at_scale_cap": bs["per_person"][p]["U"] >= 1.0 - 1e-12, "constant_over_candidates": max(us) - min(us) < 1e-12}
        shape_only = [x for x in rows if by[x["cand_id"]]["n_edits"] <= 1 and all(o["op"] == "set_region_variant" for o in by[x["cand_id"]]["ops"])]
        return {"chosen": row_view(top, by[top["cand_id"]], meas), "no_edit": row_view(bs, base_cand, meas), "decided_by": S10.decided_by10(r), "n_ties": r["n_ties"],
                "shape_only_candidates": sorted((row_view(x, by[x["cand_id"]], meas) for x in shape_only), key=lambda v: v["cand_id"]),
                "change_classes_vs_base": classes, "best_by_change_class": best_by_class, "cap": cap, "tolerance_on_measured_paved": tol, "rows_digest": V7.rows_digest(r),
                "values_by_person_item": {p: sorted({d.get("value") for x in rows for ds in x["per_person"][p]["detail"].values() for d in ds if d.get("value") is not None})[:1] +
                                          sorted({d.get("value") for x in rows for ds in x["per_person"][p]["detail"].values() for d in ds if d.get("value") is not None})[-1:] for p in PERSONS_M}}
    return hook


def cmd_switch(a):
    t0 = time.time()
    es = envs()
    pts = []
    for tid in TIME_POINTS:
        pt = point_setup(tid)
        cx = es["E0"].context(R.env()["spec"], cfg_m(), pt["props"])
        meas = Measure(cx)
        cells = {}
        for cname, (ename, rules, tolv) in B_CELLS.items():
            env = es[ename]
            art = None if tolv is None else {"H5-s01": [SF10.surface_event("H5", "H5-s01", pt["base_id"], "surf_paved", center_scope(env), kind="level_goal", level={"value": tolv},
                                                                         span=f"（人工の最低水準）硬質舗装のまとまりを {int(tolv)} m² 以上")]}
            rec, rr = run_point(pt, env, rules, R1_OUT, art, _switch_hook(pt, meas, None))
            sel = rr["selection"]
            cells[cname] = {"environment": ename, "rules": rec["rules"]["changed_from_v6"], "H5_item": next(iter(sel["B"]["weights"]["H5"]), None), "H4_item": next(iter(sel["B"]["weights"]["H4"]), None),
                            "tolerance_min_paved_m2": tolv, "artificial": rec["artificial"]["events"], "active_wishes": active_wishes(rr), "levels": rr["records_after"]["H5"].get("levels"),
                            "by_mode": {m: dict(sel[m]["diagnostic"], weights=sel[m]["weights"], unmet_chosen=sel[m]["unmet_chosen"]) for m in MODES}, "modes_agree": rr["modes_agree"],
                            "chosen": {m: sel[m]["chosen"] for m in MODES}}
        b = lambda c: cells[c]["by_mode"]["B"]  # noqa: E731
        eff = {
            "environment_only_with_event_area": {"cells": ["E0×event_area", "EP_center×event_area"], "same_choice": b("E0×event_area")["chosen"]["cand_id"] == b("EP_center×event_area")["chosen"]["cand_id"],
                                                 "same_all_rows": b("E0×event_area")["rows_digest"] == b("EP_center×event_area")["rows_digest"]},
            "environment_only_with_surf_paved": {"cells": ["E0×surf_paved", "EP_center×surf_paved"], "same_choice": b("E0×surf_paved")["chosen"]["cand_id"] == b("EP_center×surf_paved")["chosen"]["cand_id"],
                                                 "same_all_rows": b("E0×surf_paved")["rows_digest"] == b("EP_center×surf_paved")["rows_digest"]},
            "item_only_within_E0": {"cells": ["E0×event_area", "E0×surf_paved"], "same_choice": b("E0×event_area")["chosen"]["cand_id"] == b("E0×surf_paved")["chosen"]["cand_id"],
                                    "same_all_rows": b("E0×event_area")["rows_digest"] == b("E0×surf_paved")["rows_digest"]},
            "item_only_within_EP_center": {"cells": ["EP_center×event_area", "EP_center×surf_paved"], "same_choice": b("EP_center×event_area")["chosen"]["cand_id"] == b("EP_center×surf_paved")["chosen"]["cand_id"],
                                           "same_all_rows": b("EP_center×event_area")["rows_digest"] == b("EP_center×surf_paved")["rows_digest"]},
            "both_changed_v9_Sa_vs_Sb": {"cells": ["E0×event_area", "EP_center×surf_paved"], "same_choice": b("E0×event_area")["chosen"]["cand_id"] == b("EP_center×surf_paved")["chosen"]["cand_id"]},
        }
        pts.append({"time_point": tid, "label": pt["label"], "base": pt["base_id"], "n_candidates": len(pt["cands"]), "set_hash_matches_saved": pt["set_hash"] == pt["saved_set_hash"],
                    "base_measured": meas.of(next(c for c in pt["cands"] if c["n_edits"] == 0)), "cells": cells, "effects": eff,
                    "surf_any_equals_event_area_all_candidates": {n: sum(1 for c in pt["cands"] if meas.of(c)[n]["surf_any_site"] != c["features"]["event_area"]) == 0 for n in ("E0", "EP_center")}})
    out = dict(head("pw-v10-surface-switch-v1", "artificial（T0）と posthoc（T1）。各人 1 項目の機構確認で、ベイズ更新の有効性の確認ではない"), persons={"H4": "4 班型の人工の人物", "H5": "5 班型の人工の人物"}, utterances_artificial=UTT,
               factors={"environment": ["E0", "EP_center"], "H5_item": ["event_area@中央（規則 surface 切）", "surf_paved@中央（規則 surface 入。同じ発話・同じ模擬の抽出出力を ② で読む）"]},
               fixed="H5 の発話と模擬の抽出出力、H4 の希望、候補集合、評価範囲（凍結した中央）、尺度、集約、編集費用、同点規則、重みの方式",
               environments={n: es[n].describe() for n in es}, tolerance_note="許容条件の閾値 500・600 m² は、v9 の形の表を知った上で置いた人工の設定（④）", points=pts, wall_sec=round(time.time() - t0, 1))
    jdump(SDIR / "switch_2x2.json", out)
    for p in pts:
        print(p["time_point"], json.dumps({c: (v["by_mode"]["B"]["chosen"]["cand_id"], v["by_mode"]["B"]["chosen"]["lawn_variant"], v["by_mode"]["B"]["chosen"]["ops_text"], v["H5_item"], v["modes_agree"]) for c, v in p["cells"].items()}, ensure_ascii=False))
        print("   effects", json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "cells"} for k, v in p["effects"].items()}, ensure_ascii=False))
    return out


# ==================================================================================== E12-C: 記録・変更・撤回（選んだ案を次の基準案にする人工の 3 巡）
D_UTT = {"H4-d0": ("H4", 0, "中央に広い芝生の広場がほしいです"), "H5-d0": ("H5", 0, "中央に、催しに使える広くて平らな舗装の広場がほしいです"),
         "H4-d1": ("H4", 1, "中央の芝生は、もっと広くしてほしいです。"), "H5-d1": ("H5", 1, "やはり舗装の広場はいりません。土のままの広い広場がほしいです。"),
         "H4-d2": ("H4", 2, "この案でよいです。"), "H5-d2": ("H5", 2, "土の広場の希望は取り下げます。この案でよいです。")}
ACC = {"reference": "current", "label": None}
D_OUT = {
    "H4-d0": [mock("wish", "中央に広い芝生の広場がほしいです", "lawn_area", "中央", "+")],
    "H5-d0": [mock("wish", "中央に、催しに使える広くて平らな舗装の広場がほしいです", "event_area", "中央", "+")],
    "H4-d1": [mock("op_request", "中央の芝生は、もっと広くしてほしいです", "lawn_area", "中央", "+", persistence="this_turn")],
    "H5-d1": [mock("withdrawal", "やはり舗装の広場はいりません", "event_area", "中央", None, change_marker=True), mock("wish", "土のままの広い広場がほしいです", "event_area", "中央", "+")],
    "H4-d2": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)],
    "H5-d2": [mock("withdrawal", "土の広場の希望は取り下げます", "event_area", "中央", None, change_marker=True), mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)],
}
D_COND = {"D-off": "規則 surface 切（地表を区別しない。参照）", "D-core": "規則 surface 入・コアのまま（付け替えは希望だけ）",
          "D-ext": "規則 surface 入・担当 S の拡張（撤回・不要の表明も地表別の項目に付け替える）を当てた条件。コアには未反映", "D-art": "④: H5 の地表別のイベント（希望・撤回）を人工に与える"}


def _dialogue(name):
    env = envs()["EP_center"]
    cs = center_scope(env)
    utts = [{"utterance_id": uid, "person": p, "text": text, "round": f"round{k}"} for uid, (p, k, text) in D_UTT.items()]
    raw = {uid: {"evidence": copy.deepcopy(v)} for uid, v in D_OUT.items()}
    art, rules = None, {"surface": name != "D-off"}
    if name == "D-art":
        raw["H5-d0"] = {"evidence": []}
        raw["H5-d1"] = {"evidence": []}
        raw["H5-d2"] = {"evidence": [copy.deepcopy(D_OUT["H5-d2"][1])]}
        art = {"H5-d0": [SF10.surface_event("H5", "H5-d0", "P000", "surf_paved", cs, span=D_UTT["H5-d0"][2])],
               "H5-d1": [SF10.surface_event("H5", "H5-d1", "P001", "surf_paved", cs, kind="withdrawal", span="やはり舗装の広場はいりません"), SF10.surface_event("H5", "H5-d1", "P001", "surf_soil", cs, span="土のままの広い広場がほしいです")],
               "H5-d2": [SF10.surface_event("H5", "H5-d2", "P002", "surf_soil", cs, kind="withdrawal", span="土の広場の希望は取り下げます")]}
    meas = {}

    def hook(mode, r, cands, base_cand, ev_use, ctx):
        if ctx["round"] not in meas:
            meas[ctx["round"]] = Measure({"ev": ev_use._ev if hasattr(ev_use, "_ev") else ev_use, "scene": ctx["scene"]})
        m = meas[ctx["round"]]
        by = {c["cand_id"]: c for c in cands}
        top, bs = r["rows"][0], r["by_id"][base_cand["cand_id"]]
        return {"chosen": row_view(top, by[top["cand_id"]], m), "no_edit": row_view(bs, base_cand, m), "n_candidates": len(cands), "rows_digest": V7.rows_digest(r)}
    inp = make_input(utts)
    t0 = time.time()
    if name == "D-ext":
        with SF10.extended_retarget(I10):
            rec = P10.run_support10(inp, rules=rules, raw_outputs=raw, event_source="reinterpret", context_provider=env.context_provider(R.env()["spec"], cfg_m()), row_hook=hook, surface=env.surface())
        assert I10.SF9 is SF9
    else:
        rec = P10.run_support10(inp, rules=rules, raw_outputs=raw, event_source="reinterpret", context_provider=env.context_provider(R.env()["spec"], cfg_m()), artificial_events=art, row_hook=hook, surface=env.surface())
    rounds = []
    for rr in rec["rounds"]:
        sel = rr.get("selection")
        rounds.append({"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"),
                       "utterances": [{"utterance_id": u["utterance_id"], "person": u["person"], "text": u["text"], "interpretation": u["interpretation"]["status"], "classes": u["classes"],
                                       "events": [{kk: e.get(kk) for kk in ("kind", "item", "direction", "goal_type", "reaction") if e.get(kk) is not None} | {"scope": (e.get("scope") or {}).get("label")} for e in u["events"]]} for u in rr["utterances"]],
                       "record_changes": [{kk: c.get(kk) for kk in ("person", "utterance_id", "kind", "class")} | {"item": (c.get("target") or {}).get("item"), "changed_keys": sorted((c.get("changed") or {}))} for c in rr["record_changes"]],
                       "wishes": {p: {k: {"status": w["status"], "direction": w["direction"], "utterance_ids": w["utterance_ids"]} for k, w in rr["records_after"][p]["wishes"].items()} for p in PERSONS_M},
                       "weights": {p: rr["records_after"][p]["weights"] for p in PERSONS_M}, "reactions_to_base": rr["reactions_to_base"], "all_explicit_accept_of_base": rr["all_explicit_accept_of_base"],
                       "selection": None if not sel else {"n_candidates": rr["candidates"]["n"], "set_hash": rr["candidates"]["set_hash"], "by_mode": {m: sel[m]["chosen"] for m in MODES}, "modes_agree": rr["modes_agree"],
                                                          "B": dict(sel["B"]["diagnostic"], decided_by=sel["B"]["decided_by"], weights=sel["B"]["weights"], op_unmet=sel["B"]["op_unmet_chosen"]),
                                                          "adopted_given_proposal": rr.get("adopted_given_proposal"), "applied_all": rr.get("applied_all"), "chosen_ops": (rr.get("chosen") or {}).get("ops_text"),
                                                          "physical_key_after": rr.get("physical_key_after")}})
    # 選んだ案が次の基準案になっているか（次巡の基準案の配置＝前巡で適用した配置）
    chain = []
    for i, rr in enumerate(rec["rounds"][:-1]):
        nxt = rec["rounds"][i + 1]
        st = next((p for p in rec["proposals"] if p["proposal_id"] == nxt["base"]), None)
        chain.append({"round": rr["round"], "applied": rr.get("physical_key_after"), "next_round_base": nxt["base"], "next_base_physical_key": None if st is None else CA.physical_key(SW.State.from_json(st["state"])),
                      "same": st is not None and rr.get("physical_key_after") == CA.physical_key(SW.State.from_json(st["state"]))})
    return {"condition": name, "label": D_COND[name], "rules": rec["rules"]["changed_from_v6"], "environment": "EP_center", "artificial": rec["artificial"], "surface_layers": rec["surface"],
            "interpretation_surface": [{"utterance_id": x["utterance_id"], "surface": (x.get("added") or {}).get("surface")} for x in rec["interpretation"] if (x.get("added") or {}).get("surface")],
            "rounds": rounds, "chosen_becomes_next_base": chain, "terminated": rec["terminated"], "final_proposal_id": rec["final_proposal_id"], "n_proposals": len(rec["proposals"]),
            "duplicate_applications_skipped": rec["event_log_summary"]["duplicate_applications_skipped"], "records_export_H5": rec["records_export"]["H5"], "sec": round(time.time() - t0, 1)}


def cmd_dialogue(a):
    t0 = time.time()
    res = {n: _dialogue(n) for n in D_COND}

    def h5(name, i):
        return sorted(k for k, w in res[name]["rounds"][i]["wishes"]["H5"].items() if w["status"] == "active")

    def choice(name, i):
        s = res[name]["rounds"][i]["selection"]
        return None if not s else (s["B"]["chosen"]["cand_id"], s.get("physical_key_after"))
    n_r = min(len(v["rounds"]) for v in res.values())
    cmp_ = {"ext_vs_art": {"same_H5_active_wishes_by_round": [h5("D-ext", i) == h5("D-art", i) for i in range(n_r)], "same_choice_by_round": [choice("D-ext", i) == choice("D-art", i) for i in range(n_r)],
                           "same_all_rows_by_round": [(res["D-ext"]["rounds"][i]["selection"] or {}).get("B", {}).get("rows_digest") == (res["D-art"]["rounds"][i]["selection"] or {}).get("B", {}).get("rows_digest") for i in range(n_r)]},
            "core_vs_ext": {"H5_active_wishes_core": [h5("D-core", i) for i in range(n_r)], "H5_active_wishes_ext": [h5("D-ext", i) for i in range(n_r)], "same_choice_by_round": [choice("D-core", i) == choice("D-ext", i) for i in range(n_r)]},
            "off": {"H5_active_wishes": [h5("D-off", i) for i in range(n_r)]}}
    out = dict(head("pw-v10-surface-dialogue-v1", "artificial（人工の発話と模擬の抽出出力。本人役の反応ではない）"), environment=envs()["EP_center"].describe(), utterances_fixed_in_advance={k: v[2] for k, v in D_UTT.items()},
               mock_outputs={k: [{kk: it.get(kk) for kk in ("type", "span", "item", "direction", "persistence", "change_marker")} | {"scope": it["scope"]["labels"]} for it in v] for k, v in D_OUT.items()},
               conditions=D_COND, results=res, comparison=cmp_, all_chosen_become_next_base={n: all(c["same"] for c in v["chosen_becomes_next_base"]) for n, v in res.items()},
               terminated={n: v["terminated"] for n, v in res.items()}, wall_sec=round(time.time() - t0, 1),
               note="D-ext は、surface10.extended_retarget で interpret10 の付け替えを一時的に拡張版に替えた条件（コアのファイルは変えていない。実行後に元へ戻したことを確認している）")
    jdump(SDIR / "dialogue_records.json", out)
    for n, v in res.items():
        print(n, "|", " ; ".join(f"{r['round']}: base {r['base']} H5={sorted(k for k, w in r['wishes']['H5'].items() if w['status'] == 'active')} sel={None if not r['selection'] else (r['selection']['B']['chosen']['lawn_variant'], r['selection']['chosen_ops'])} term={r['terminated']}" for r in v["rounds"]), "| chain", out["all_chosen_become_next_base"][n])
    print(json.dumps(cmp_, ensure_ascii=False)[:900])
    return out


# ==================================================================================== E12-D: 規則 surface を切った時・地表の語のない発話での不変
def cmd_regress(a):
    t0 = time.time()
    did, ks = "r2B", (2, 5)
    dl = V7.dialogue(did)
    raw = {u["utterance_id"]: V7.raw_output(did, u["utterance_id"]) for u in dl["state"]["utterances"]}

    def cand(base_id, next_id, base_state, cx, named_ids=()):
        k = int(base_id[1:])
        return V7.get_set(did, k), {"set_hash": V7.cand_key(did, k)[0]}
    e = R.env()
    env = SF10.PublicEnv(e["spec"], e["settings"], name="E0")
    digests = {}

    def hook(tag):
        def h(mode, r, cands, base_cand, ev_use, ctx):
            digests[(tag, ctx["round"], mode)] = V7.rows_digest(r)
            return None
        return h
    runs, retargets, g3_wishes = {}, {}, {}
    conds = (("off_old_context", {}, lambda plist: V7.context_at(did, len(plist)), False), ("off_frozen_env", {}, env.context_provider(e["spec"], e["settings"]), False),
             ("on_frozen_env", {"surface": True}, env.context_provider(e["spec"], e["settings"]), False), ("on_frozen_env_ext", {"surface": True}, env.context_provider(e["spec"], e["settings"]), True))
    for tag, rules, ctxp, ext in conds:
        kw = dict(rules=rules, raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctxp, select_rounds=set(ks), row_hook=hook(tag), surface=env.surface() if rules.get("surface") else None)
        if ext:
            with SF10.extended_retarget(I10):
                rec = P10.run_support10(V7.support_input_full(did, max(ks) + 1), **kw)
            assert I10.SF9 is SF9
        else:
            rec = P10.run_support10(V7.support_input_full(did, max(ks) + 1), **kw)
        runs[tag] = {rr["round"]: {m: rr["selection"][m]["chosen"] for m in MODES} for rr in rec["rounds"] if rr.get("selection")}
        retargets[tag] = [{"utterance_id": x["utterance_id"], "span": s_.get("span"), "item_after": s_.get("item"), "reading": s_.get("reading")} for x in rec["interpretation"] for s_ in ((x.get("added") or {}).get("surface") or [])]
        last = rec["rounds"][-1]["records_after"]["G3"]["wishes"]
        g3_wishes[tag] = {k_: {"status": w["status"], "direction": w["direction"]} for k_, w in last.items() if k_.startswith(("event_area", "surf_"))}
    saved = {f"round{k}": {m: dl["rounds"][f"round{k}"]["selection"][m]["chosen"] for m in MODES} for k in ks}
    tags = [c[0] for c in conds]
    rows = []
    for k in ks:
        for m in MODES:
            rn = f"round{k}"
            rows.append({"round": rn, "mode": m, "saved": saved[rn][m], "choice_equal_saved": {t: runs[t][rn][m] == saved[rn][m] for t in tags},
                         "all_rows_equal_to_off_old_context": {t: digests[(t, rn, m)] == digests[("off_old_context", rn, m)] for t in tags[1:]}})
    # 全候補で surf_any（全域）＝既存の event_area（E0・EP_center）
    cons = {}
    for tid in TIME_POINTS:
        pt = point_setup(tid)
        meas = Measure(envs()["E0"].context(e["spec"], cfg_m(), pt["props"]))
        cons[tid] = {n: {"n": len(pt["cands"]), "n_mismatch": sum(1 for c in pt["cands"] if meas.of(c)[n]["surf_any_site"] != c["features"]["event_area"])} for n in ("E0", "EP_center")}
    n_det = {t: sum(1 for x in retargets[t] if (x.get("reading") or {}).get("status") == "determined") for t in tags}
    out = dict(head("pw-v10-surface-regress-v1", "reproduction"), dialogue=did, rounds=[f"round{k}" for k in ks], rows=rows,
               n=len(rows), all_choices_equal_saved=all(all(r["choice_equal_saved"].values()) for r in rows), all_rows_equal=all(all(r["all_rows_equal_to_off_old_context"].values()) for r in rows),
               n_surface_retargets_in_r2B=n_det, surface_readings_in_r2B=retargets, G3_event_or_surface_wishes_at_end=g3_wishes, surf_any_vs_event_area=cons, wall_sec=round(time.time() - t0, 1),
               finding="規則 surface を入れると、r2B の G3 の初発の『中央は芝生にこだわらず、イベントに使えるまとまった空間を…』が、surface9 の語の規則で芝生の希望（surf_lawn@中央）に付け替えられた（誤読）。"
                       "この希望は向きが維持で効用に入らないので、採点と選択は変わらなかった。条件書の『r2B の event_area の希望には地表の語がない』という前提は誤りだった",
               posthoc_addition={"condition": "on_frozen_env_ext", "reason": "上の誤読を見た後に足した。surface10.retarget_event（求めていない表現『こだわらず』『でなくてもよい』『に限らず』を否定として読む拡張。コアには未反映）を当てた時に、付け替えが起きないことの確認"},
               note="off_old_context＝規則は全て切・既存の文脈（build_context7）。off_frozen_env＝規則は全て切・PublicEnv の凍結した文脈。on_frozen_env＝規則 surface 入（コアのまま）。on_frozen_env_ext＝規則 surface 入・拡張を当てた条件（事後追加）")
    jdump(SDIR / "regression.json", out)
    print(json.dumps({"regress_choices": out["all_choices_equal_saved"], "rows_equal": out["all_rows_equal"], "retargets": out["n_surface_retargets_in_r2B"], "readings": retargets["on_frozen_env"], "G3": g3_wishes, "surf_any": cons,
                      "sec": out["wall_sec"]}, ensure_ascii=False)[:2500])
    return out


# ==================================================================================== E13: 公開環境の定義と候補集合の分離
WIDE = {"type": "rect", "x0": 7.0, "z0": 7.0, "x1": 36.0, "z1": 34.0}          # 人工の追加候補（評価定義の確認用。採用する候補ではない）


def extra_slot(spec):
    """木の近くの置き場を 1 つ足す人工の候補。公開の木の位置から、既存の置き場の規則（木の中心から 2.25 m、向きは木と反対側）と同じ作り方で、
    既存の置き場と 3.0 m 以上離れ、ベンチを置いた時に利用でき幾何の違反がない最初の点を選ぶ（木の ID の順・東西北南の順）。"""
    import math
    have = [(s["x"], s["z"]) for s in spec["slots"]]
    scene = F7.FastEnvScene(spec)
    st0 = scene.initial_state()
    for t in sorted((o for o in spec["initial"]["objects"] if o["type"] == "tree"), key=lambda o: (len(o["id"]), o["id"])):
        for tag, dx, dz, yaw in (("E", 1, 0, 90.0), ("W", -1, 0, 270.0), ("N", 0, 1, 0.0), ("S", 0, -1, 180.0)):
            x, z = round(t["x"] + dx * 2.25, 2), round(t["z"] + dz * 2.25, 2)
            if not (0.9 <= x <= spec["site"]["width_m"] - 0.9 and 0.9 <= z <= spec["site"]["depth_m"] - 0.9):
                continue
            if min(math.hypot(x - a, z - b) for a, b in have) < 3.0:
                continue
            sl = {"id": f"K_X_{t['id']}{tag}", "x": x, "z": z, "yaw_deg": yaw, "near_tree": True, "note": f"人工の追加候補（{t['id']} の {tag} 側 2.25 m）", "family": "artificial_extra"}
            st, log = SW.apply_edits(F7.FastEnvScene(SF10.extend_candidates(spec, slots=[sl])), st0, [{"op": "add_object", "type": "bench", "slot": sl["id"], "x": x, "z": z, "yaw_deg": yaw, "id": "bench#1"}])
            if any(l["result"] != "applied" for l in log) or scene.geometry_violations(st):
                continue
            chk = scene.object_checks(st)
            if not all(c["available"] and c["near_tree"] for c in chk.values()):
                continue
            return sl
    raise RuntimeError("no extra slot found")


def cs_specs():
    spec = R.env()["spec"]
    sl = extra_slot(spec)
    return {"CS0": spec, "CS1a": SF10.extend_candidates(spec, variants={"R_lawn_c": {"wide": WIDE}}), "CS1b": SF10.extend_candidates(spec, slots=[sl]),
            "CS1": SF10.extend_candidates(spec, variants={"R_lawn_c": {"wide": WIDE}}, slots=[sl])}, sl


def cmd_defs(a):
    t0 = time.time()
    e = R.env()
    specs, sl = cs_specs()
    env = envs()["EP_center"]
    rows = {}
    for name, sp in specs.items():
        rows[name] = {"with_settings_norm": SF10.definition_values(sp, e["settings"].get("norm")), "check_against_env": env.check_candidate_spec(sp)}
    base = rows["CS0"]["with_settings_norm"]

    def diff(name):
        d = rows[name]["with_settings_norm"]
        out = {}
        if d["center_rect"] != base["center_rect"]:
            out["地理的範囲 中央"] = {"CS0": base["center_rect"], name: d["center_rect"], "area_m2": [base["center_area_m2"], d["center_area_m2"]]}
        for k in ("lawn_area", "event_area", "seats", "rest_seats"):
            if d["norm_computed_from_spec"][k]["hi"] != base["norm_computed_from_spec"][k]["hi"]:
                out[f"尺度の上限 {k}（場面から計算する場合）"] = {"CS0": base["norm_computed_from_spec"][k]["hi"], name: d["norm_computed_from_spec"][k]["hi"]}
            if d["norm_used_without_freeze"][k]["hi"] != base["norm_used_without_freeze"][k]["hi"]:
                out[f"尺度の上限 {k}（設定に尺度が明記されている場合）"] = {"CS0": base["norm_used_without_freeze"][k]["hi"], name: d["norm_used_without_freeze"][k]["hi"]}
        if d["paved_center_layer_rect"] != base["paved_center_layer_rect"]:
            out["人工の舗装の層の領域（中央の矩形から作る場合）"] = {"CS0": base["paved_center_layer_rect"], name: d["paved_center_layer_rect"]}
        for lab in ("東", "西", "南", "北", "外周"):
            if d["scopes"][lab] != base["scopes"][lab]:
                out[f"地理的範囲 {lab}"] = {"CS0": base["scopes"][lab], name: d["scopes"][lab]}
        if d["n_slots_near_tree"] != base["n_slots_near_tree"]:
            out["木の近くの置き場の数"] = {"CS0": base["n_slots_near_tree"], name: d["n_slots_near_tree"]}
        return out
    # 凍結した文脈では、どの候補集合でも定義が同じ
    frozen = {}
    for name, sp in specs.items():
        cx = env.context(sp, e["settings"])
        frozen[name] = {"scopes": cx["env"]["scopes_used"], "norm": cx["env"]["norm_used"], "surface_layers": [o["shape"] for o in cx["surface"]["overlays"]], "surface_norm_hi": cx["surface"]["norm_hi"],
                        "scopes_recomputed_center": (cx["env"]["scopes_recomputed_from_candidate_spec"].get("中央") or {}).get("rect")}
    out = dict(head("pw-v10-env-definitions-v1", "artificial（評価定義の確認用の人工の追加候補）"), definition_sources=SF10.EVAL_DEFINITION_SOURCES, candidate_sets={"CS0": "基本（芝生の形 5 種・置き場 35）", "CS1a": "＋芝生の形『wide』（7≦x≦36・7≦z≦34、783 m²）",
               "CS1b": f"＋木の近くの置き場 1 つ（{sl['id']} x={sl['x']} z={sl['z']}）", "CS1": "両方"}, added_variant={"wide": WIDE, "area_m2": SW.shape_area(WIDE)}, added_slot=sl,
               values=rows, changed_without_freeze={n: diff(n) for n in ("CS1a", "CS1b", "CS1")}, frozen_context=frozen,
               frozen_same_for_all_candidate_sets=all(B.canonical({k: v for k, v in frozen[n].items() if k != "scopes_recomputed_center"}) == B.canonical({k: v for k, v in frozen["CS0"].items() if k != "scopes_recomputed_center"}) for n in frozen),
               public_env=env.describe(), negative_control=_negative_control(env), wall_sec=round(time.time() - t0, 1),
               note="R2 の設定には尺度（settings.norm）が明記されているので、既存の文脈でも尺度は変わらない。尺度を設定に持たない環境では、場面から計算した値になり、候補の追加で変わる")
    jdump(EDIR / "definitions.json", out)
    print(json.dumps({"changed_without_freeze": {k: sorted(v) for k, v in out["changed_without_freeze"].items()}, "frozen_same": out["frozen_same_for_all_candidate_sets"], "neg": out["negative_control"]}, ensure_ascii=False))
    return out


def _negative_control(env):
    """候補集合の spec が、形の候補・置き場以外で環境定義と違う時に拒否されること（木の位置・敷地の幅・除外する領域・設定を変えた spec）。"""
    spec = R.env()["spec"]
    out = {}
    for name, fn in (("tree_moved", lambda s: s["initial"]["objects"][0].update(x=s["initial"]["objects"][0]["x"] + 1.0)), ("site_width", lambda s: s["site"].update(width_m=s["site"]["width_m"] + 1.0)),
                     ("setting_min_width", lambda s: s["settings"].update(event_min_width_m=4.0)), ("base_variant_changed", lambda s: next(r for r in s["initial"]["regions"] if r.get("variants"))["variants"]["small"].update(x0=14.0)),
                     ("base_slot_removed", lambda s: s["slots"].pop())):
        s2 = copy.deepcopy(spec)
        fn(s2)
        chk = env.check_candidate_spec(s2)
        try:
            env.context(s2, R.env()["settings"])
            raised = False
        except SF10.EnvMismatch:
            raised = True
        out[name] = {"ok": chk["ok"], "rejected_by_context": raised}
    return out


def _models(cx, env, mode, base_id):
    """共通候補の比較に使う人物モデル: (a) 人工の H4・H5（lawn_area@中央の芝生領域、event_area@中央、surf_paved@中央）、(b) r2B の初発までの確定イベントから作った G3・G4。"""
    X = cx["X"]
    from plaza_backend.consensus_w2 import extract2 as X2
    from plaza_backend.consensus_w2 import wishset2 as W2
    lawn_sc = X2.resolve_scope(X.geo, X.regions, "中央", "lawn_area")
    cen = center_scope(env)
    pm_a = {"H4": {"weights": {"lawn_area": 1.0}, "subs": {"lawn_area": [{"scope": lawn_sc, "scope_key": W2.scope_key(lawn_sc), "wish_id": None}]}, "suff": {}},
            "H5": {"weights": {"event_area": 0.5, "surf_paved": 0.5}, "subs": {"event_area": [{"scope": cen, "scope_key": W2.scope_key(cen), "wish_id": None}], "surf_paved": [{"scope": cen, "scope_key": W2.scope_key(cen), "wish_id": None}]}, "suff": {}}}
    store = RecordStore10(V7.PERSONS, R.env()["settings"].get("store"))
    st = V7.dialogue("r2B")["state"]
    rounds = {u["utterance_id"]: int(u["round"][5:]) for u in st["utterances"]}
    for row in st["event_log"]["events"]:
        if rounds[row["utterance_id"]] == 0:
            store.apply_event(copy.deepcopy(row))
    pm_b = {p: store.person_model(p, mode, base_id) for p in V7.PERSONS}
    return {"H4H5_artificial": pm_a, "G3G4_r2B_openings": pm_b}


def _cs_point(tag, base_state_json, base_id, next_id):
    e = R.env()
    specs, sl = cs_specs()
    env = envs()["EP_center"]
    gen = e["settings"]["gen"]
    out = {"base": base_id, "tag": tag, "candidate_sets": {}, "contexts": {}}
    sets, ctxs = {}, {}
    for name in ("CS0", "CS1"):
        sp = specs[name]
        scene = F7.FastEnvScene(sp)
        st = SF10.rebase_state(SW.State.from_json(base_state_json) if base_state_json else scene.initial_state(), sp)
        t0 = time.time()
        cands, meta = CG.generate(scene, st, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
        sets[name] = cands
        out["candidate_sets"][name] = {"n": len(cands), "n_physical_layouts": len({c["physical_key"] for c in cands}), "set_hash": CA.candidate_set_hash(cands), "truncated": meta.get("truncated"), "sec": round(time.time() - t0, 1),
                                       "n_with_variant_wide": sum(1 for c in cands if variant_of(c) == "wide"), "n_using_added_slot": sum(1 for c in cands if any(o.get("slot") == sl["id"] for o in c["ops"]))}
    k0 = {c["physical_key"]: c for c in sets["CS0"]}
    k1 = {c["physical_key"]: c for c in sets["CS1"]}
    common = sorted(set(k0) & set(k1))
    out["n_common"] = len(common)
    out["CS0_subset_of_CS1"] = set(k0) <= set(k1)
    props = [] if not base_state_json else None
    kinds = {"frozen": lambda sp: env.context(sp, e["settings"]), "naive_scopes": lambda sp: env.context(sp, e["settings"], freeze=False),
             "naive_all": lambda sp: env.context(sp, {k: v for k, v in e["settings"].items() if k != "norm"}, freeze=False)}
    FIELDS_F = ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")
    for kind, mk in kinds.items():
        cxs = {n: mk(specs[n]) for n in ("CS0", "CS1")}
        evs = {n: P10.surface_evaluator(cxs[n]["ev"], cxs[n]["scene"], cxs[n]["surface"]) for n in cxs}
        cen = center_scope(env)
        mism = {"features": 0, "scoped_values": 0, "surface_values": 0, "satisfaction_or_utility": {}, "F": {}, "M": {}, "total": {}}
        examples = {}
        scoped_items = [("event_area", "中央"), ("seats", "中央"), ("lawn_area", "中央"), ("seats", "東"), ("seats", "西"), ("seats", "南"), ("seats", "北"), ("rest_seats", "東"), ("rest_seats", "西")]
        surf_items = [("surf_paved", "中央"), ("surf_lawn", "中央"), ("surf_soil", "中央"), ("surf_any", None)]
        for pk in common:
            a, b = k0[pk], k1[pk]
            if any(a["features"][f] != b["features"][f] for f in FIELDS_F):
                mism["features"] += 1
            va = {f"{it}@{lab}": evs["CS0"].value(a, it, {"kind": "geographic", "label": lab}) for it, lab in scoped_items}
            vb = {f"{it}@{lab}": evs["CS1"].value(b, it, {"kind": "geographic", "label": lab}) for it, lab in scoped_items}
            if va != vb:
                mism["scoped_values"] += 1
                examples.setdefault("scoped_values", {"cand_CS0": a["cand_id"], "cand_CS1": b["cand_id"], "diff": {k_: [va[k_], vb[k_]] for k_ in va if va[k_] != vb[k_]}})
            sa = {f"{it}@{lab or 'site'}": evs["CS0"].value(a, it, None if lab is None else {"kind": "geographic", "label": lab}) for it, lab in surf_items}
            sb = {f"{it}@{lab or 'site'}": evs["CS1"].value(b, it, None if lab is None else {"kind": "geographic", "label": lab}) for it, lab in surf_items}
            if sa != sb:
                mism["surface_values"] += 1
                examples.setdefault("surface_values", {"cand_CS0": a["cand_id"], "cand_CS1": b["cand_id"], "diff": {k_: [sa[k_], sb[k_]] for k_ in sa if sa[k_] != sb[k_]}})
        ranks = {}
        for mode in MODES:
            for mname in ("H4H5_artificial", "G3G4_r2B_openings"):
                res = {}
                for n in ("CS0", "CS1"):
                    pms = _models(cxs[n], env, mode, base_id)[mname]
                    base_c = next(c for c in sets[n] if c["n_edits"] == 0)
                    res[n] = S10.score10(evs[n], sets[n], pms, None, base_c, {"tie_rule": e["settings"]["tie_rule"]}, rules={}, base_id=base_id)
                d = {"U_or_s": 0, "F": 0, "M": 0, "total": 0}
                for pk in common:
                    ra, rb = res["CS0"]["by_id"][k0[pk]["cand_id"]], res["CS1"]["by_id"][k1[pk]["cand_id"]]
                    if {p: (v["U"], v["s"]) for p, v in ra["per_person"].items()} != {p: (v["U"], v["s"]) for p, v in rb["per_person"].items()}:
                        d["U_or_s"] += 1
                        examples.setdefault(f"utility:{mname}", {"cand_CS0": ra["cand_id"], "U_CS0": {p: v["U"] for p, v in ra["per_person"].items()}, "U_CS1": {p: v["U"] for p, v in rb["per_person"].items()},
                                                                 "s_CS0": {p: v["s"] for p, v in ra["per_person"].items()}, "s_CS1": {p: v["s"] for p, v in rb["per_person"].items()}})
                    d["F"] += int(ra["F"] != rb["F"])
                    d["M"] += int(ra["M"] != rb["M"])
                    d["total"] += int(ra["total"] != rb["total"])
                key = f"{mname}:{mode}"
                mism["satisfaction_or_utility"][key], mism["F"][key], mism["M"][key], mism["total"][key] = d["U_or_s"], d["F"], d["M"], d["total"]
                c0, c1 = res["CS0"]["chosen"], res["CS1"]["chosen"]
                by1 = {c["cand_id"]: c for c in sets["CS1"]}
                by0 = {c["cand_id"]: c for c in sets["CS0"]}
                rank_common_same = [k0[pk]["cand_id"] for pk in sorted(common, key=lambda q: res["CS0"]["rank"][k0[q]["cand_id"]])] == [k0[pk]["cand_id"] for pk in sorted(common, key=lambda q: res["CS1"]["rank"][k1[q]["cand_id"]])]
                ranks[key] = {"chosen_CS0": c0, "chosen_CS0_ops": ops_text(by0[c0]), "chosen_CS1": c1, "chosen_CS1_ops": ops_text(by1[c1]), "chosen_CS1_is_common_candidate": by1[c1]["physical_key"] in k0,
                              "same_first_choice_layout": by0[c0]["physical_key"] == by1[c1]["physical_key"], "relative_order_of_common_candidates_same": rank_common_same,
                              "total_first": [res["CS0"]["by_id"][c0]["total"], res["CS1"]["by_id"][c1]["total"]]}
        n_all_zero = (mism["features"] == 0 and mism["scoped_values"] == 0 and mism["surface_values"] == 0 and not any(mism["satisfaction_or_utility"].values()) and not any(mism["F"].values())
                      and not any(mism["M"].values()) and not any(mism["total"].values()))
        above = {it: sum(1 for c in sets["CS1"] if c["features"][it] > cxs["CS1"]["norm"][it]["hi"] + 1e-9) for it in ("lawn_area", "event_area", "seats", "rest_seats")}
        out["contexts"][kind] = {"n_CS1_candidates_above_norm_hi": above, "definitions_used": {n: {"center_rect": (cxs[n]["env"]["scopes_used"].get("中央") or {}).get("rect"), "norm_hi": {k_: v["hi"] for k_, v in cxs[n]["env"]["norm_used"].items()},
                                                          "paved_layer": [o["shape"] for o in cxs[n]["surface"]["overlays"]], "surface_norm_hi": cxs[n]["surface"]["norm_hi"]} for n in cxs},
                                 "n_common": len(common), "mismatch_counts": mism, "all_fields_equal_on_common": n_all_zero, "examples": examples, "ranking": ranks}
    return out


def cmd_cs(a):
    t0 = time.time()
    p002 = next(p for p in V7.dialogue("r2B")["state"]["proposals"] if p["proposal_id"] == "P002")
    pts = [_cs_point("P000（公開の初期配置。ベンチなし）", None, "P000", "P001"), _cs_point("r2B の P002（ベンチ 3 台・芝生「大」）", p002["state"], "P002", "P003")]
    saved = {"P000": V7.cand_key("r1A", 0)[0], "P002": V7.cand_key("r2B", 2)[0]}
    for p in pts:
        p["CS0_set_hash_equals_saved_R2_set"] = p["candidate_sets"]["CS0"]["set_hash"] == saved[p["base"]]
    out = dict(head("pw-v10-env-cs-v1", "artificial（CS1 は評価定義の確認用の人工の拡張候補）"), candidate_sets={"CS0": "基本（芝生の形 5 種・置き場 35）", "CS1": "CS0 ＋ 芝生の形『wide』＋ 木の近くの置き場 1 つ"},
               contexts={"frozen": "PublicEnv で凍結した範囲・尺度・地表の層", "naive_scopes": "範囲と舗装の層を CS1 の spec から作り直す（尺度は設定の値のまま）", "naive_all": "範囲・舗装の層・尺度を全て CS1 の spec から作り直す"},
               compared_fields=["特徴量", "範囲つきの値（中央のイベント・席・芝生、東西南北の席、東西の木の近くの席）", "地表別の面積（中央の硬質舗装・芝生・土、全域の地表を問わない面）", "満足度と人物別の推定効用（A・B・E × 2 組の人物モデル）", "集約値 F", "編集費用 M", "総費用"],
               points=pts, frozen_all_equal=all(p["contexts"]["frozen"]["all_fields_equal_on_common"] for p in pts), wall_sec=round(time.time() - t0, 1),
               posthoc_addition={"field": "n_CS1_candidates_above_norm_hi", "reason": "凍結した尺度では、追加した形『wide』の芝生の広さ（783 m²）が上限 729 m² を超え、満足度が 1 で頭打ちになることに、結果を見て気づいたため、件数を足した"},
               note="共通候補は物理配置の鍵で対応付けた。候補の追加による順位・第一候補の変化は許容し、ranking に記録した")
    jdump(EDIR / "cs_consistency.json", out)
    for p in pts:
        print(p["base"], p["candidate_sets"]["CS0"]["n"], p["candidate_sets"]["CS1"]["n"], "common", p["n_common"], "subset", p["CS0_subset_of_CS1"], "CS0=saved", p["CS0_set_hash_equals_saved_R2_set"])
        for kind, v in p["contexts"].items():
            m = v["mismatch_counts"]
            print("   ", kind, "equal" if v["all_fields_equal_on_common"] else "DIFF", {"feat": m["features"], "scoped": m["scoped_values"], "surf": m["surface_values"], "U": m["satisfaction_or_utility"], "F": m["F"], "M": m["M"]})
    return out


def cmd_meaning(a):
    t0 = time.time()
    e = R.env()
    env = envs()["E0"]
    specs, _ = cs_specs()
    labels = ("中央", "東", "西", "南", "北", "外周")
    cons = {}
    for lab in labels:
        f0 = env.context(specs["CS0"], e["settings"])["env"]["scopes_used"][lab]
        f1 = env.context(specs["CS1"], e["settings"])["env"]["scopes_used"][lab]
        n1 = env.context(specs["CS1"], e["settings"], freeze=False)["env"]["scopes_used"][lab]
        cons[lab] = {"frozen_CS0": f0.get("rect") or f0.get("perimeter_m"), "frozen_CS1": f1.get("rect") or f1.get("perimeter_m"), "consistent_when_frozen": f0 == f1,
                     "recomputed_from_CS1": n1.get("rect") or n1.get("perimeter_m"), "consistent_without_freeze": f0 == n1}
    caps = {lab: SF10.scope_capacity(env, lab) for lab in labels}
    caps["site"] = SF10.scope_capacity_site(env)
    g3_open = next(u["text"] for u in V7.dialogue("r2B")["state"]["utterances"] if u["utterance_id"] == "G3-open")
    g4_open = next(u["text"] for u in V7.dialogue("r2B")["state"]["utterances"] if u["utterance_id"] == "G4-open")
    assert "1,000 m²以上" in g3_open and "中央" in g3_open and "440 m²以上" in g4_open
    lawn_max = max(SF10.definition_values(specs["CS0"])["variant_regions"][0]["variants"].values())
    cases = [dict(SF10.quantity_vs_scope(env, "event_area", "中央", 1000.0), utterance_id="G3-open（r2B。公開の原発話）", phrase="中央は芝生にこだわらず、イベントに使えるまとまった空間を1,000 m²以上残したい",
                  scope_in_record="I′ の構造化結果は範囲＝中央（地理的範囲）。v7 以降の追加規則の最低水準も中央・1,000 m²"),
             dict(SF10.quantity_vs_scope(env, "event_area", None, 1000.0), utterance_id="G3-open（同じ句を、範囲を敷地全体として数えた場合の参考）", phrase="（同上）", scope_in_record="参考。記録の範囲は変えていない"),
             {"item": "lawn_area", "label": "中央（芝生領域 R_lawn_c そのもの。編集で形が変わる領域）", "stated_value": 440.0, "utterance_id": "G4-open（r2B。公開の原発話）", "phrase": "中央に440 m²以上のまとまった芝生を設けて",
              "scope_in_record": "芝生は『中央』ラベルの芝生領域そのもの（use_region）を指す。地理的範囲の中央ではない", "capacity": {"max_lawn_variant_area_m2": lawn_max, "norm_hi_lawn_area": env.norm["lawn_area"]["hi"]},
              "satisfiable_within_scope": bool(lawn_max >= 440.0), "satisfiable_site_wide": None, "note": "上限は芝生の形の候補の最大の面積で、候補集合に依存する（形の候補を足すと上がる）"}]
    out = dict(head("pw-v10-env-scope-meaning-v1", "posthoc（定義の整理。r2B の測定値の照合はメインの E10）"),
               two_questions={"consistency": "評価範囲が候補集合の間で一貫しているか（凍結で保証できる。候補の追加で変わるのは中央だけ）", "correspondence": "その範囲が、原発話の意味に対応しているか（凍結しても保証されない。別に確かめる）"},
               consistency=cons, definition_of_center={"basis": env.scopes["中央"]["basis"], "rect": list(env.scopes["中央"]["rect"]), "depends_on": "芝生の形の候補（編集で変形する対象の領域の候補）",
                                                       "note": "『中央』は、独立した地理的な定義ではなく、芝生の形の候補の外接矩形として決まっている。固定する地理的範囲（東西南北・外周）とは決まり方が違う"},
               capacity=caps, quantity_cases=cases,
               fixed_vs_editable={"fixed_geographic": ["東", "西", "南", "北", "外周", "中央（凍結した矩形）"], "editable_use_region": ["芝生領域 R_lawn_c（『中央の芝生』はこの領域そのものを指す。形は編集で変わる）"],
                                  "note": "同じ『中央』の語でも、芝生の広さは編集で変形する領域（use_region）、イベントに使える広さ・席は固定した地理的範囲（geographic）で数える"},
               not_done=["範囲の定義を自動で変えること", "本人の意図した範囲の確定", "中央の別の定義（敷地の中心からの距離など）の実装"], wall_sec=round(time.time() - t0, 1))
    jdump(EDIR / "scope_meaning.json", out)
    print(json.dumps({"consistency": {k: (v["consistent_when_frozen"], v["consistent_without_freeze"]) for k, v in cons.items()}, "center_cap": caps["中央"], "site_cap": caps["site"],
                      "cases": [(c["label"], c["stated_value"], c["satisfiable_within_scope"], c["satisfiable_site_wide"]) for c in cases]}, ensure_ascii=False))
    return out


def cmd_figure(a):
    """E12-B の T1（r2B の P002 を基準案にした時点）の 2×2 を、同じ視点・縮尺で描く。保存した switch_2x2.json の選択案を、候補集合から引いて描く。"""
    import numpy as np
    import spatial_step2_pw_report as RP
    plt = RP._plt()
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch, Polygon
    C = RP.C
    sw = load(SDIR / "switch_2x2.json")
    pt_saved = next(p for p in sw["points"] if p["time_point"] == "T1")
    pt = point_setup("T1")
    by = {c["cand_id"]: c for c in pt["cands"]}
    es = envs()
    cx = es["E0"].context(R.env()["spec"], cfg_m(), pt["props"])
    scene, ev = cx["scene"], cx["ev"]
    models = {n: P10.surface_evaluator(ev, scene, es[n].surface()).model for n in es}
    cen = es["E0"].scopes["中央"]["rect"]
    cmap = ListedColormap(["#f2f2f2", "#d9c3a0", "#9ccf8a", "#c9c9d6", "#e5e5e5"])     # 0 数えない, 1 土, 2 芝生, 3 硬質舗装, 4 不明
    base = next(c for c in pt["cands"] if c["n_edits"] == 0)
    cols = [("基準案 P002", None), ("H5 の項目＝イベントに使える広さ（中央）", "event_area"), ("H5 の項目＝硬質舗装のまとまり（中央）", "surf_paved")]
    fig, axes = plt.subplots(2, 3, figsize=(12.6, 8.9))
    xs, zs = None, None
    for i, ename in enumerate(("E0", "EP_center")):
        m = models[ename]
        for j, (title, item) in enumerate(cols):
            ax = axes[i][j]
            if item is None:
                c, cell = base, None
            else:
                cell = pt_saved["cells"][f"{ename}×{item}"]["by_mode"]["B"]
                c = by[cell["chosen"]["cand_id"]]
            st = SW.State.from_json(c["state"])
            smap = m.surface_map(st)
            ax.imshow(smap, origin="lower", extent=(0, scene.W, 0, scene.H), cmap=cmap, vmin=0, vmax=4, interpolation="nearest")
            if xs is None:
                xs, zs = np.linspace(0, scene.W, smap.shape[1]), np.linspace(0, scene.H, smap.shape[0])
            if item == "surf_paved":
                mask = m.area(st, ("paved",), "中央", with_mask=True)["_mask"]
            else:
                mask = ev.rv.event_in_scope(c, "中央")["_cc1"]
            if mask.any():
                ax.contour(xs, zs, mask.astype(float), levels=[0.5], colors=[C["blue"]], linewidths=2.0)
            ax.add_patch(Polygon([(cen[0], cen[1]), (cen[2], cen[1]), (cen[2], cen[3]), (cen[0], cen[3])], closed=True, fill=False, ls="--", lw=0.9, ec="#555555"))
            for o in st.objects.values():
                if o["type"] == "tree":
                    ax.plot(o["x"], o["z"], "o", ms=3.0, color="#3f7f3f")
                else:
                    ax.add_patch(Polygon(SW.object_poly(o)[0], closed=True, fc="#8a5a2b", ec="#4d3217", lw=0.6))
            ax.set_xlim(0, scene.W)
            ax.set_ylim(0, scene.H)
            ax.set_aspect("equal")
            ax.set_xticks([])
            ax.set_yticks([])
            ax.grid(False)
            for s_ in ("top", "right", "left", "bottom"):
                ax.spines[s_].set_visible(False)
            if cell is None:
                ax.set_title(f"{title}（芝生「{SHAPE_JA[variant_of(c)]}」、ベンチ {c['features']['bench_count']} 台）", fontsize=8.4, loc="left", color=C["text"])
                txt = f"芝生 {c['features']['lawn_area']:,.1f} m²／中央のイベント面積 {pt_saved['base_measured']['event_area_center']:,.2f} m²\n中央の硬質舗装 {pt_saved['base_measured'][ename]['surf_paved']:,.2f} m²"
            else:
                ch = cell["chosen"]
                how = "変更なし" if not c["ops"] else "芝生の形を変更"
                ax.set_title(f"{title}\n選択: 芝生「{SHAPE_JA[ch['lawn_variant']]}」（{how}）", fontsize=8.4, loc="left", color=C["text"])
                h5v = ch["per_person"]["H5"]["values"][item][0]["value"]
                txt = (f"H4 芝生 {ch['measured']['lawn_area']:,.1f} m²（推定効用 {ch['per_person']['H4']['U']:.3f}）\nH5 {'イベント面積' if item == 'event_area' else '硬質舗装'} {h5v:,.2f} m²（推定効用 {ch['per_person']['H5']['U']:.3f}）"
                       f"／総費用 {ch['total']:.4f}")
            ax.text(0.0, -0.03, txt, transform=ax.transAxes, ha="left", va="top", fontsize=7.8, color=C["text"])
        axes[i][0].set_ylabel("既存の環境（E0）\n地面＝土" if ename == "E0" else "人工の条件（EP_center）\n中央を硬質舗装とする", fontsize=8.6, color=C["text"])
    h = [Patch(facecolor="#d9c3a0", label="土"), Patch(facecolor="#9ccf8a", label="芝生"), Patch(facecolor="#c9c9d6", label="硬質舗装（研究者が置いた人工の層）"), Patch(facecolor="#f2f2f2", edgecolor="#bbbbbb", label="数えない（敷地の外・トイレ）"),
         Patch(facecolor="none", edgecolor=C["blue"], lw=2.0, label="H5 の項目として数えた面の輪郭（幅 6 m の開口の最大のまとまり。基準案の列はイベント面積）"), Patch(facecolor="none", edgecolor="#555555", ls="--", label="地理的範囲「中央」（固定した矩形）"),
         Patch(facecolor="#8a5a2b", label="ベンチ")]
    fig.legend(handles=h, fontsize=7.6, ncol=3, loc="lower center", frameon=False, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("同じ候補集合・同じ発話で、公開環境（行）と H5 の評価項目（列）だけを替えた時の選択（r2B の P002 を基準案にした時点。人工の人物 H4・H5 の機構確認。\n"
                 "各人 1 項目で、A・B・E は同じ案。閾値は研究者の設定）", fontsize=9.2, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.07, 1, 0.94), h_pad=3.4)
    FIG = OUT10 / "report" / "figures"
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "v10_surface_switch_2x2.png", dpi=170)
    plt.close(fig)
    print("figure", FIG / "v10_surface_switch_2x2.png")


def cmd_all(a):
    t0 = time.time()
    for name in ("regress", "connect", "switch", "dialogue", "defs", "cs", "meaning"):
        COMMANDS[name](a)
    print("all done", round(time.time() - t0, 1), "sec")


COMMANDS = {"figure": cmd_figure, "connect": cmd_connect, "switch": cmd_switch, "dialogue": cmd_dialogue, "regress": cmd_regress, "defs": cmd_defs, "cs": cmd_cs, "meaning": cmd_meaning, "all": cmd_all}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
