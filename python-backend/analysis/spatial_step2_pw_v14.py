"""pw-dev-v14: v13 後の統合開発と本比較前の無送信の準備（新規の研究 API は使わない。送信 0 回）。

  init       … progress.json に作業単位を登録
  progress   … 進捗の表示
  k1_eval    … V14-1: 独立評価の測定の修正と、v13 H2-7 の保存結果の再評価（評価側の出力は evaluator_only/）
  k2_focus   … V14-2: 公開原発話からの重点の独立判定の対照と、分母の連鎖
他の単位は spatial_step2_pw_v14_b.py（解釈・I′・尺度・適用）と spatial_step2_pw_v14_c.py（統合実行・偽通信・見積もり・照合）。
条件は protocol/prereg_v14.json（実装と計算の前に保存）。保存後の変更は protocol/posthoc_additions_v14.json。
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v13 as V  # noqa: E402
import spatial_step2_pw_v13_h2 as H  # noqa: E402
import spatial_step2_pw_v13_h2b as HB  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import fhops13 as F13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402

ROOT = V.ROOT
OUT14 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v14"
RUN_ID = "pw-v14-20261221a"
RUN14 = OUT14 / "runs" / RUN_ID
PROGRESS = RUN14 / "progress.json"
PREREG = OUT14 / "protocol" / "prereg_v14.sha256"
RUN13 = V.RUN13
VOLATILE = V.VOLATILE + ("n_reused", "n_computed")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
UNITS = [
    ("V14-0_start", "開始状態・依頼の写し・ハッシュ・条件書", [], "python doc/research/spatial_consensus/step2_v2/pref_weights/v14/protocol/v14_protocol.py; …/v14_prereg.py（リポジトリの直下で）"),
    ("V14-1_eval_fix", "独立評価の測定の修正と v13 H2-7 の再評価", ["V14-0_start"], f"{PY} analysis/spatial_step2_pw_v14.py k1_eval"),
    ("V14-1b_support_side", "支援側の評価器（_Eval13）と参照測定の照合（C7）", ["V14-1_eval_fix"], f"{PY} analysis/spatial_step2_pw_v14.py k1_support"),
    ("V14-2_focus_denominators", "公開原発話からの重点の独立判定と分母の連鎖", ["V14-1_eval_fix"], f"{PY} analysis/spatial_step2_pw_v14.py k2_focus"),
    ("V14-3_meaning", "希望の意味・取得経路・達成条件の修正（interpret14・records14）", ["V14-0_start"], f"{PY} analysis/spatial_step2_pw_v14_b.py k3_meaning"),
    ("V14-4_iprime14", "I′ 新版と重み更新（模擬応答）", ["V14-3_meaning"], f"{PY} analysis/spatial_step2_pw_v14_b.py k4_iprime"),
    ("V14-5_scale_diag", "重み・尺度・未達数・配置選択の診断", ["V14-1_eval_fix"], f"{PY} analysis/spatial_step2_pw_v14_b.py k5_scale"),
    ("V14-6_apply_consistency", "編集の検証・適用・提示・配置図の一致", ["V14-0_start"], f"{PY} analysis/spatial_step2_pw_v14_b.py k6_apply"),
    ("V14-7_runner", "FH と共通比較条件・統合実行処理（無送信）", ["V14-3_meaning", "V14-6_apply_consistency"], f"{PY} analysis/spatial_step2_pw_v14_c.py k7_runner"),
    ("V14-8_u10_fake", "U10・偽通信・保存再開（プロセス再起動）", ["V14-7_runner"], f"{PY} analysis/spatial_step2_pw_v14_c.py k8_fake"),
    ("V14-9_design_estimate", "本比較の成立条件と費用・時間の見積もり", ["V14-7_runner"], f"{PY} analysis/spatial_step2_pw_v14_c.py k9_estimate"),
    ("V14-10_docs", "結果書・正本・修論への反映", ["V14-9_design_estimate"], "（文書の編集）"),
    ("V14-11_verify", "旧版の回帰・期待差・U10・開始時との照合・manifest", ["V14-10_docs"], f"{PY} -m unittest tests.test_spatial_step2_pw_w14; {PY} analysis/spatial_step2_pw_v14_c.py u10; {PY} analysis/spatial_step2_pw_v14_c.py manifest"),
]
FILES = (__file__,)


def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    return {"impl14": V._dir_sha(pk / "consensus_w14"), "impl13": V._dir_sha(pk / "consensus_w13"), "deps": {d: V._dir_sha(pk / d) for d in ("consensus_w12", "consensus_w11", "consensus_w10", "consensus_w9", "consensus_w3", "consensus_w")},
            "analysis": {Path(f).name: V.file_sha(f)[:16] for f in analysis_files}, "prereg": prereg_sha()[:16]}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj):
    """確定した出力は上書きしない（v13 の save_result と同じ規則。内容が違えば *.rerunN.json）。"""
    p = RUN14 / rel
    canon = lambda x: B.canonical(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=B._default))))  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return rel, "new"
    if canon(V.load(p)) == canon(obj):
        return rel, "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN14)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN14)), "same_as_saved"
        n += 1


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・implementing・running・done・failed・held。done でも版の鍵が今と違えば出力を再利用しない。findings＝判定できたこと、unverified＝未確認、handoff＝次の単位への引継ぎ、resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN14.mkdir(parents=True, exist_ok=True)
    with open(RUN14 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        u = d["units"].setdefault(unit, {"history": []})
        if status is not None:
            u["status"] = status
            u["history"].append({"at": now(), "status": status})
        u["updated_at"] = now()
        u.update(info)
        V.jdump(PROGRESS, d)
        fcntl.flock(lk, fcntl.LOCK_UN)


class Unit:
    def __init__(self, name, files=FILES, impl_files=(), implemented=None):
        self.name, self.files, self.impl_files, self.implemented = name, files, impl_files, implemented

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.findings, self.unverified, self.handoff, self.criteria = [], [], [], [], {}
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files), resume={"position": "この単位の最初から", "command": cmd},
                        changed_files=sorted(self.impl_files), implemented=self.implemented, conditions=f"protocol/prereg_v14.json units.{self.name}")
        return self

    def save(self, rel, obj):
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN14 / rel2

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        ok = all(self.criteria.values()) if self.criteria else None
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
                            all_criteria_met=ok, findings=self.findings, unverified=self.unverified, handoff=self.handoff, version_key=version_key(self.files),
                            resume={"position": "完了。作り直す時はこの単位のコマンドを実行する（確定した出力は上書きせず、内容が変われば *.rerunN.json）", "command": cmd})
        else:
            progress_update(self.name, "failed", running=None, outputs=self.outputs, elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:800],
                            resume={"position": "失敗した単位の最初から", "command": cmd})
        return False


def head(unit, kind, files=FILES, **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


def show(crit):
    for k, v in crit.items():
        print("OK " if v else "NG ", k)


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v14.json units.{name}")
        u.setdefault("updated_at", now())
    d["units"]["V14-0_start"].update(status="done", outputs=["protocol/request_pw_v14_2026-12-21.md", "protocol/start_state_pw_v14.json", "protocol/uncommitted_at_start.patch", "protocol/prereg_v14.json"])
    d["order"] = [u[0] for u in UNITS]
    V.jdump(PROGRESS, d)
    print("progress initialised:", PROGRESS)


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):12s} {name:28s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


# ==================================================================================== V14-1: 独立評価の測定の修正と v13 H2-7 の再評価
def h7_inputs():
    """v13 H2-7 の固定入力（公開発話・提示案・評価側の条件）と場面。"""
    props = V.load(RUN13 / "h2/compare/_history_proposals.json")
    conds = V.load(RUN13 / "evaluator_only/h7_evaluator_conditions.json")["conditions"]
    spec, _, cfg = H.env_cfg(["X", "Y"], "E13_base", 4)
    sc = G13.Scene13(spec)
    scopes = V.fixed_scopes()
    states = {"P000": sc.initial_state().to_json()}
    for p in props:
        states[p["proposal_id"]] = p["state"]
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(HB.DEV_SCRIPT)]
    return props, conds, spec, sc, scopes, states, utts


def regen_candidates(sc, props, states, k):
    """v13 の provider13 と同じ設定（提示済みの案から ID の台帳）で、時点 k の基準案からの候補を作り直す。"""
    base_id = "P000" if k == 0 else props[k - 1]["proposal_id"]
    led = P13.IdLedger.from_history(sc.spec, [states[p["proposal_id"]] for p in props[:max(k, 0)]] + [states["P000"]])
    cands, stat = P13.enumerate13(sc, SW.State.from_json(states[base_id]), f"{props[k]['proposal_id']}_", base_id, [], ledger=led)
    return base_id, cands, dict(stat, set_hash=CA.candidate_set_hash(cands))


def fh_next(sc, base_st, base_id, seen_utts, k):
    """v13 と同じ模擬 FH の出力を作り、無効なら invalid として返す（基準案に置き換えない）。"""
    history = [{"round": u_["round"], "speaker": u_["person"], "text": u_["text"], "reaction": None, "reaction_to": None} for u_ in seen_utts]
    inp = FH13.public_input(sc, base_st, history, [], k, base_id, base_id)
    out, perr = FH13.parse_output(HB.fh_mock_responder(sc)(inp, 0))
    if out is None:
        return {"kind": "technical_failure", "detail": perr}, None
    if out["status"] == "no_change":
        return {"kind": "no_change", "state": base_st.to_json(), "detail": None}, []
    res = F13.validate_fh_ops(sc, base_st, out["ops"])
    if not res["ok"]:
        return {"kind": "invalid", "detail": res.get("detail")}, ("invalid", res.get("detail"))
    return {"kind": "proposed", "state": res["state"].to_json()}, res["ops"]


def cmd_k1_eval(a):
    with Unit("V14-1_eval_fix", impl_files=("python-backend/plaza_backend/consensus_w14/evaluate14.py", "python-backend/plaza_backend/consensus_w14/__init__.py", "python-backend/analysis/spatial_step2_pw_v14.py"),
              implemented="evaluate14（内容の鍵の測定・参照測定・地表モデル・次案の種類・重点の出所・分母）") as u:
        t0 = time.time()
        props, conds, spec, sc, scopes, states, utts = h7_inputs()
        sm = V.surface_model(sc)
        crit, out = {}, {}
        saved = V.load(RUN13 / "h2/compare/h7_controlled_eval.rerun1.json")["results"]
        saved_eval = V.load(RUN13 / "evaluator_only/h7_independent_eval.rerun1.json")
        out["v13_evaluator_only_same_as_compare"] = saved_eval.get("fh_vs_b") == saved["fh_vs_b"] and saved_eval.get("denominators") == saved["denominators"]
        # --- 候補の再生成と、v13 の候補集合との照合
        cand_sets, regen = {}, {}
        for k in range(len(props)):
            base_id, cands, stat = regen_candidates(sc, props, states, k)
            cand_sets[k] = (base_id, cands)
            v13 = saved["history"]["cand_log"].get(base_id, {})
            regen[base_id] = {"n_valid": stat["n_valid"], "set_hash": stat["set_hash"], "v13_n_valid": v13.get("n_valid"), "v13_set_hash": v13.get("set_hash"), "same_set": stat["set_hash"] == v13.get("set_hash"),
                              "v13_eval_n_candidates": saved["fh_vs_b"][k]["n_candidates"]}
        out["candidate_regeneration"] = regen
        crit["候補を旧設定で再生成し、v13 の候補集合（件数・set_hash）と一致"] = all(r["same_set"] and r["n_valid"] == r["v13_eval_n_candidates"] for r in regen.values())
        # --- 測定: 内容の鍵（キャッシュ）と参照（キャッシュなし）
        M = EV14.Measurer(sc, scopes, sm)
        items = [(c["item"], c.get("scope")) for c in conds]
        tab, mism = {}, []
        for pid, st in states.items():
            for it, lab in items:
                v, r = M.value(st, it, lab), M.reference(st, it, lab)
                tab.setdefault(pid, {})[f"{it}@{lab}"] = v
                if v != r:
                    mism.append((pid, it, lab, v, r))
        out["proposal_values_fixed"] = tab
        out["proposal_values_mismatch_vs_reference"] = mism
        crit["C4 提示案 P000〜P003 の測定値が参照測定（キャッシュなし）と全件一致"] = not mism
        west = [tab[p]["planted_trees@西"] for p in ("P000", "P001", "P002", "P003")]
        out["B_west_planted_P000_P003"] = west
        crit["保存配置の B の西側新植 P000〜P003＝0・1・3・3 本と独立評価の値が一致"] = west == [0.0, 1.0, 3.0, 3.0]
        # --- 旧 evaluate13 の値（同じ入力で再現）
        from plaza_backend.consensus_w13 import evaluate13 as EV13
        old_rows = []
        for k, p in enumerate(props):
            base_id = cand_sets[k][0]
            e = EV13.evaluate_step(sc, conds, SW.State.from_json(states[base_id]), states[p["proposal_id"]], [], None, scopes)
            old_rows.append({r["id"]: (r["value_base"], r["value_next"]) for r in e["rows"]})
        saved_rows = [{r["id"]: (r["value_base"], r["value_next"]) for r in x["B_rows"]} for x in saved["fh_vs_b"]]
        out["v13_old_rows_reproduced"] = old_rows
        crit["旧 evaluate13 を同じ入力で動かすと、v13 の保存値（B の基準・次案の値）を再現する（不具合の再現）"] = [{k: list(v) for k, v in r.items()} for r in old_rows] == [{k: list(v) for k, v in r.items()} for r in saved_rows]
        # --- C2 巡間一致、C3 順序
        c2 = {}
        for k in range(len(props) - 1):
            nid = props[k]["proposal_id"]
            for it, lab in items:
                a1 = M.value(states[nid], it, lab)
                c2[f"{nid}|{it}@{lab}"] = a1 == tab[nid][f"{it}@{lab}"]
        crit["C2 同一案が前巡の次案と次巡の基準案で一致"] = all(c2.values())
        M2 = EV14.Measurer(sc, scopes, sm)
        rev = {pid: {f"{it}@{lab}": M2.value(states[pid], it, lab) for it, lab in reversed(items)} for pid in reversed(list(states))}
        crit["C3 評価順序（提示案の順・条件の順）を逆にしても一致"] = all(rev[p] == tab[p] for p in tab)
        # --- C1 候補の測定（全候補をキャッシュつきで、標本を参照で）
        cand_vals, c1_mism, c1_n = {}, [], 0
        t_meas = time.time()
        for k, (base_id, cands) in cand_sets.items():
            vals = []
            chosen_pk = CA.physical_key(SW.State.from_json(states[props[k]["proposal_id"]]))
            for j, c in enumerate(cands):
                row = {f"{it}@{lab}": M.value(c["state"], it, lab) for it, lab in items}
                vals.append(row)
                if j % 25 == 0 or c["physical_key"] == chosen_pk:
                    c1_n += 1
                    for it, lab in items:
                        r = M.reference(c["state"], it, lab)
                        if r != row[f"{it}@{lab}"]:
                            c1_mism.append((k, c["cand_id"], it, lab, row[f"{it}@{lab}"], r))
            cand_vals[k] = vals
        out["candidate_measure"] = {"n_candidates": {k: len(v) for k, v in cand_vals.items()}, "n_reference_checked": c1_n, "mismatch": c1_mism[:50], "n_mismatch": len(c1_mism), "sec": round(time.time() - t_meas, 1),
                                    "distinct_values": {k: {key: sorted({r[key] for r in v if r[key] is not None}) for key in v[0]} for k, v in cand_vals.items()}}
        crit["C1 候補（全件をキャッシュつきで測定、25 件ごとと選択案を参照で照合）で値が混ざらない"] = not c1_mism and c1_n > 0
        # --- C5 由来の区別（物理配置が同じ人工の 2 配置）
        init = sc.initial_state().to_json()
        t0b = next(o for o in init["objects"] if o["type"] == "tree")
        alt = json.loads(json.dumps(init))
        alt["objects"] = [o for o in alt["objects"] if o["id"] != t0b["id"]] + [dict(t0b, id="tree#n901", slot=None)]
        sA, sB = SW.State.from_json(init), SW.State.from_json(alt)
        c5 = {"physical_key_equal": CA.physical_key(sA) == CA.physical_key(sB), "state_key_differs": EV14.state_key(sA) != EV14.state_key(sB),
              "planted_trees": [M.value(sA, "planted_trees"), M.value(sB, "planted_trees")], "trees_preserved": [M.value(sA, "trees_preserved"), M.value(sB, "trees_preserved")],
              "reference": [M.reference(sA, "planted_trees"), M.reference(sB, "planted_trees")], "tree_id": t0b["id"],
              "old_evaluate13_mixed": [EV13.measure(EV13.M13.Evaluator13(None, sc, None, scopes=scopes, strict_env=False), sc, s, "planted_trees") for s in (sA, sB)]}
        ev_old = EV13.M13.Evaluator13(None, sc, None, scopes=scopes, strict_env=False)
        c5["old_evaluate13_same_evaluator"] = [EV13.measure(ev_old, sc, sA, "planted_trees"), EV13.measure(ev_old, sc, sB, "planted_trees")]
        out["C5_provenance"] = c5
        crit["C5 物理配置が同じで由来が違う 2 配置で、内容の鍵が異なり planted_trees・trees_preserved が区別される"] = c5["physical_key_equal"] and c5["state_key_differs"] and c5["planted_trees"] == [0.0, 1.0] and c5["planted_trees"] == c5["reference"] and c5["trees_preserved"][0] == c5["trees_preserved"][1] + 1
        # --- C6 本比較に要る測定（P000 の単独の操作の候補 ＋ 基準案）
        need = [("planted_trees", None), ("planted_trees", "西"), ("seats_near_planted", None), ("seats_near_existing", None), ("covered_seats", None), ("covered_social_spots", None), ("social_spots", None),
                ("stage_count", None), ("stage_center_link", None), ("setup_units", None), ("surf_paved", None), ("route_center_reach", None), ("route_center_through", None), ("route_center_through_paved", None),
                ("lawn_area", "中央"), ("lawn_area", None), ("seats", None), ("event_area", None)]
        base0 = cand_sets[0][1][0]
        singles = [c for c in cand_sets[0][1] if c["n_edits"] <= 1]
        c6, c6_m = {}, []
        M3 = EV14.Measurer(sc, scopes, sm)
        for it, lab in need:
            b = M3.value(states["P000"], it, lab)
            ch = 0
            unm = 0
            for c in singles:
                v = M3.value(c["state"], it, lab)
                r = M3.reference(c["state"], it, lab)
                if v != r:
                    c6_m.append((c["cand_id"], it, lab, v, r))
                if v is None:
                    unm += 1
                elif b is not None and abs(v - b) > 1e-9:
                    ch += 1
            c6[f"{it}@{lab}"] = {"base_P000": b, "n_single_candidates": len(singles), "n_changed_from_base": ch, "n_unmeasurable": unm}
        out["C6_measures_needed"] = c6
        out["C6_mismatch"] = c6_m[:30]
        crit["C6 本比較に要る測定が単独操作の候補で参照測定と一致（変化の有無は表に記録）"] = not c6_m
        out["C6_note"] = "E13_base の単独の操作（P000 から 1 編集）で値が変わらない項目は、1 編集では変化しない（舗装の領域がない等）か、置き場の制約による。変化の有無だけで測定の妥当性は判定しない"
        out["base0_is_base"] = base0["n_edits"] == 0
        # --- 再評価（測定の修正 → 失敗分類の修正 → 重点の出所の修正 を段階ごとに）
        stages = {}
        hist_utts = utts
        steps_by_stage = {s: {"B": [], "FH": []} for s in ("S1_measure_fixed", "S2_failure_classified", "S3_public_focus")}
        per_round = []
        for k, p in enumerate(props):
            base_id, cands = cand_sets[k]
            base_st = SW.State.from_json(states[base_id])
            cstates = [c["state"] for c in cands]
            seen = [x for x in hist_utts if int(x["round"][5:]) <= k]
            focus = {q: EV14.focus_public14(hist_utts, q, k) for q in ("X", "Y")}
            b_res = {"kind": "proposed", "state": states[p["proposal_id"]]}
            fh_res, fh_ops = fh_next(sc, base_st, base_id, seen, k)
            fh_as_v13 = fh_res if fh_res["kind"] != "invalid" else {"kind": "no_change", "state": base_st.to_json(), "detail": "v13 は無効案を基準案に置き換えた"}
            e1b = EV14.evaluate_step14(M, conds, base_st, b_res, cstates, None)
            e1f = EV14.evaluate_step14(M, conds, base_st, fh_as_v13, cstates, None, method_kind="direct")
            e2f = EV14.evaluate_step14(M, conds, base_st, fh_res, cstates, None, method_kind="direct")
            e3b = EV14.evaluate_step14(M, conds, base_st, b_res, cstates, focus)
            e3f = EV14.evaluate_step14(M, conds, base_st, fh_res, cstates, focus, method_kind="direct")
            steps_by_stage["S1_measure_fixed"]["B"].append(e1b)
            steps_by_stage["S1_measure_fixed"]["FH"].append(e1f)
            steps_by_stage["S2_failure_classified"]["B"].append(e1b)
            steps_by_stage["S2_failure_classified"]["FH"].append(e2f)
            steps_by_stage["S3_public_focus"]["B"].append(e3b)
            steps_by_stage["S3_public_focus"]["FH"].append(e3f)
            per_round.append({"round": f"round{k}", "base": base_id, "next_B": p["proposal_id"], "n_candidates": len(cands), "public_focus": {q: {kk: focus[q].get(kk) for kk in ("item", "scope", "category", "persistence", "basis", "reason")} for q in focus},
                              "FH_kind": fh_res["kind"], "FH_ops": fh_ops, "rows_B": [{kk: r[kk] for kk in ("id", "value_base", "value_next", "delta", "met_base", "met_next", "change", "lost_satisfied")} for r in e1b["rows"]],
                              "rows_FH": [{kk: r[kk] for kk in ("id", "value_base", "value_next", "delta", "met_base", "met_next", "change", "lost_satisfied")} for r in e2f["rows"]],
                              "private_B": e1b["private"], "private_FH_v13style": e1f["private"], "private_FH": e2f["private"], "public_B": e3b["public"], "public_FH": e3f["public"],
                              "secondary_B": e1b["secondary"], "secondary_FH_v13style": e1f["secondary"], "secondary_FH": e2f["secondary"]})
        for s, d in steps_by_stage.items():
            src = "public" if s == "S3_public_focus" else "private"
            stages[s] = {m: EV14.denominators14(v, src) for m, v in d.items()}
            stages[s]["secondary"] = {m: {"pass": sum(1 for e in v if e["secondary"].get("pass")), "pass_with_no_satisfied_at_base": sum(1 for e in v if e["secondary"].get("pass_with_no_satisfied_at_base")),
                                          "n_scored": sum(1 for e in v if e["secondary"].get("pass") is not None), "n_steps": len(v)} for m, v in d.items()}
        v13_den = saved["denominators"]
        out["v13_saved_denominators"] = v13_den
        out["v13_saved_secondary_pass"] = {m: sum(1 for x in saved["fh_vs_b"] if x[f"{m}_secondary"]["pass"]) for m in ("B", "FH")}
        out["stages"] = stages
        out["per_round"] = per_round
        # 変更前後の件数の表（人物・時点・物理量・理由）
        changes = []
        for k, (x_old, x_new) in enumerate(zip(saved["fh_vs_b"], per_round)):
            for m, old_key, new_key in (("B", "B_eval", "private_B"), ("FH", "FH_eval", "private_FH")):
                for q in ("X", "Y"):
                    o, n = x_old[old_key].get(q, {}), x_new[new_key].get(q, {})
                    diff = {kk: (o.get(kk), n.get(kk)) for kk in ("category", "focus_change", "n_opportunity", "n_joint", "selected_joint", "n_others_satisfied", "others_lost") if o.get(kk) != n.get(kk)}
                    if n.get("n_feasible_common") is not None:
                        diff["n_opportunity→n_feasible_common"] = (o.get("n_opportunity"), n.get("n_feasible_common"))
                    if diff:
                        changes.append({"round": f"round{k}", "method": m, "person": q, "diff_old_new": diff})
        out["changes_private_v13_vs_v14"] = changes
        crit["Y-c2（西の新植、B）の基準→次案が 0→1、1→3、3→3"] = [(r["rows_B"][3]["value_base"], r["rows_B"][3]["value_next"]) for r in per_round] == [(0.0, 1.0), (1.0, 3.0), (3.0, 3.0)]
        crit["FH（模擬）の巡 1 の無効案を基準案に置き換えず invalid_proposal に数える"] = per_round[1]["FH_kind"] == "invalid" and stages["S2_failure_classified"]["FH"]["excluded"].get("invalid_proposal", 0) == 2
        crit["測定の修正・失敗分類の修正・重点の出所の修正を段階ごとに別々に集計"] = set(stages) == {"S1_measure_fixed", "S2_failure_classified", "S3_public_focus"}
        out["measurer_stats"] = {"n_computed": M.n_computed, "n_reused": M.n_reused}
        res_eval = head("V14-1", "evaluator_only（v13 H2-7 の再評価）", fixed_inputs={"history": f"v13 runs/{V.RUN_ID}/h2/compare/_history_proposals.json", "conditions": f"v13 runs/{V.RUN_ID}/evaluator_only/h7_evaluator_conditions.json",
                                                                         "utterances": "spatial_step2_pw_v13_h2b.DEV_SCRIPT"}, results=out, criteria=crit, all_criteria_met=all(crit.values()),
                        note="評価側の出力（支援入力に使わない）。v13 の原出力は変えていない。段階 S1＝測定の修正だけ（失敗分類は v13 のまま＝無効案を基準案に置換）、S2＝無効案を除外、S3＝重点を公開原発話の独立判定に替える")
        u.save("evaluator_only/v13_reeval/h7_reeval.json", res_eval)
        u.criteria = crit
        u.findings = [f"B の西側新植 P000〜P003 の独立評価値 {west}（保存配置と一致）", f"v13 の分母（B）{ {k: v for k, v in v13_den['B'].items()} }", f"S1（測定の修正のみ）B: {stages['S1_measure_fixed']['B']}"[:600],
                      f"S2 FH: {stages['S2_failure_classified']['FH']}"[:600], f"S3（公開重点）B: {stages['S3_public_focus']['B']}"[:600]]
        u.unverified = ["支援側の _Eval13 の値と参照測定の照合（C7）は k1_support で行う"]
        print("sec", round(time.time() - t0, 1))
    show(crit)


def cmd_k1_support(a):
    """C7: 支援側（pipeline13 の _Eval13）の値と、評価側の参照測定の照合（H2-7 の履歴の追従、B だけ）。"""
    with Unit("V14-1b_support_side", implemented="C7 の追加確認（支援側の評価器の値と参照測定）") as u:
        props, conds, spec, sc, scopes, states, utts = h7_inputs()
        M = EV14.Measurer(sc, scopes, V.surface_model(sc))
        items = [("lawn_area", "中央"), ("covered_seats", None), ("seats", None), ("planted_trees", "西"), ("planted_trees", None), ("stage_center_link", None), ("route_center_through_paved", None), ("surf_paved", None)]
        res = {}

        def hook(mode, r, cands, base_cand, ev, ctx):
            if mode != "B":
                return None
            by = {c["cand_id"]: c for c in cands}
            pick = [c for c in cands[:300]] + [by[r["chosen"]]]
            mm, n = [], 0
            for c in pick:
                for it, lab in items:
                    sc_ = None if lab is None else (ev.scopes.get(lab) if it in EV14.OLD_SITE_ITEMS else {"kind": "geographic", "label": lab})
                    try:
                        v = ev.value(c, it, sc_)
                    except Exception as e:  # noqa: BLE001
                        v = f"error:{type(e).__name__}"
                    rref = M.reference(c["state"], it, lab)
                    n += 1
                    if not (isinstance(v, (int, float)) and rref is not None and abs(float(v) - rref) < 1e-6) and not (v is None and rref is None):
                        mm.append((c["cand_id"], it, lab, v, rref))
            res[ctx["round"]] = {"n_checked": n, "n_mismatch": len(mm), "mismatch": mm[:40], "chosen": r["chosen"]}
            return None
        H.run_dialogue(HB.DEV_SCRIPT, ["X", "Y"], max_proposals=4, modes=("B",), proposals=props, row_hook=hook)
        crit = {"C7 支援側の評価器（_Eval13）の値が参照測定と一致（各巡の先頭 300 件と選択案、8 項目）": bool(res) and all(v["n_mismatch"] == 0 for v in res.values())}
        u.save("evaluator_only/v13_reeval/c7_support_side.json", head("V14-1", "支援側の評価器と参照測定の照合", results=res, criteria=crit, items=[f"{i}@{l}" for i, l in items]))
        u.criteria = crit
        u.findings = [f"{k}: 照合 {v['n_checked']}、不一致 {v['n_mismatch']}" for k, v in res.items()]
    show(crit)


# ==================================================================================== V14-2: 公開原発話からの重点の独立判定と分母
FOCUS_CONTROLS = [
    # (名前, 発話 [(round, person, text)], 時点, 期待（評価側の規則から事前に決めた区分・項目・範囲）)
    ("明示の唯一の重点", [(0, "P", "中央に広い芝生がほしいです。座れる場所もほしいです。"), (0, "P", "芝生が一番大事です。")], 0, ("explicit_unique", "lawn_area", "中央")),
    ("明示比較・希望 2 つ（継続）", [(0, "P", "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。"), (1, "P", "今後も屋根の下の席より芝生を優先してほしいです。")], 2, ("pair_complete", "lawn_area", "中央")),
    ("明示比較・希望 3 つ", [(0, "P", "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。西側に新しく木を植えたいです。"), (1, "P", "今後も屋根の下の席より芝生を優先してほしいです。")], 1, ("focus_unknown", None, None)),
    ("間接比較", [(0, "P", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。"), (1, "P", "席を削ってまで新しい木を増やさなくていいです。")], 1, ("focus_unknown", None, None)),
    ("範囲つきの比較", [(0, "P", "西側に新しく木を植えたいです。中央に広い芝生がほしいです。"), (1, "P", "西側の木より中央の芝生を優先してほしいです。")], 1, ("pair_complete", "lawn_area", "中央")),
    ("反転", [(0, "P", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。"), (1, "P", "今後も木より席を優先してほしいです。"), (2, "P", "やっぱり今後は席より木を優先してほしいです。")], 2, ("pair_complete", "planted_trees", "西")),
    ("撤回", [(0, "P", "中央に広い芝生がほしいです。座れる場所もほしいです。"), (0, "P", "芝生が一番大事です。"), (1, "P", "芝生はもういいです。")], 1, ("focus_unknown", None, None)),
    ("持続性不明（述べた時点）", [(0, "P", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。"), (1, "P", "木より席を優先してほしいです。")], 1, ("pair_complete", "seats", None)),
    ("持続性不明（次の時点）", [(0, "P", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。"), (1, "P", "木より席を優先してほしいです。")], 2, ("unknown_persistence", None, None)),
    ("今回だけ（次の時点）", [(0, "P", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。"), (1, "P", "今回は木より席を優先してほしいです。")], 2, ("focus_unknown", None, None)),
    ("複数の唯一の重点", [(0, "P", "芝生が一番大事です。"), (0, "P", "特に席がほしいです。")], 0, ("multiple_focus", None, None)),
    ("表明なし", [(0, "P", "中央に広い芝生がほしいです。座れる場所もほしいです。")], 0, ("focus_unknown", None, None)),
]


def cmd_k2_focus(a):
    with Unit("V14-2_focus_denominators", implemented="evaluate14.focus_public14・evaluate_step14・denominators14（V14-1 と同じ実装）") as u:
        crit, rows = {}, []
        for name, script, step, exp in FOCUS_CONTROLS:
            utts = [{"utterance_id": f"P-{i}", "person": p, "round": f"round{r}", "text": t} for i, (r, p, t) in enumerate(script)]
            f = EV14.focus_public14(utts, "P", step)
            got = (f["category"], f.get("item"), f.get("scope"))
            rows.append({"name": name, "step": step, "expected": list(exp), "got": list(got), "ok": got == exp, "pairs": f["pairs"], "wish_items": f["wish_items"], "reason": f.get("reason")})
        crit[f"重点の独立判定の対照 {len(rows)} 件が事前の期待と一致"] = all(r["ok"] for r in rows)
        # H2-7 の時点ごとの公開重点
        props, conds, spec, sc, scopes, states, utts = h7_inputs()
        h7 = {f"round{k}": {q: {kk: EV14.focus_public14(utts, q, k).get(kk) for kk in ("item", "scope", "category", "persistence", "reason")} for q in ("X", "Y")} for k in range(len(props))}
        crit["H2-7 の X・Y の公開重点が規則どおり（巡 0 は両者不明、巡 1 は X 芝生＠中央・Y 席、巡 2 は X 芝生・Y 持続性不明）"] = (
            h7["round0"]["X"]["category"] == "focus_unknown" and h7["round0"]["Y"]["category"] == "focus_unknown" and h7["round1"]["X"]["item"] == "lawn_area" and h7["round1"]["X"]["scope"] == "中央"
            and h7["round1"]["Y"]["item"] == "seats" and h7["round2"]["X"]["item"] == "lawn_area" and h7["round2"]["Y"]["category"] == "unknown_persistence")
        # 分母の人工の対照（各区分が分母の連鎖のどこに入るか）
        M = EV14.Measurer(sc, scopes, V.surface_model(sc))
        base = sc.initial_state()
        c0 = [{"id": "Q-c1", "person": "Q", "item": "seats", "scope": None, "op": ">=", "threshold": 3.0, "kind": "level", "focus": True},
              {"id": "R-c1", "person": "R", "item": "lawn_area", "scope": "中央", "op": ">=", "threshold": 100.0, "kind": "level", "focus": True}]
        _, cands0 = regen_candidates(sc, props, states, 0)[:2]
        add_b = next(c for c in cands0 if c["n_edits"] == 1 and c["ops"][0]["op"] == "add_object" and c["ops"][0]["type"] == "bench")
        sample = [c["state"] for c in cands0[:400]]
        den_cases = {}
        for kind, nr in (("proposed", {"kind": "proposed", "state": add_b["state"]}), ("no_change", {"kind": "no_change", "state": base.to_json()}), ("invalid", {"kind": "invalid", "detail": "x"}),
                         ("no_agreement", {"kind": "no_agreement"}), ("technical_failure", {"kind": "technical_failure"}), ("missing", {"kind": "missing"}), ("not_run", {"kind": "not_run"})):
            e = EV14.evaluate_step14(M, c0, base, nr, sample, None, method_kind="direct")
            den_cases[kind] = {"private": {p: v["category"] for p, v in e["private"].items()}, "secondary": e["secondary"]}
        e_short = EV14.evaluate_step14(M, c0, base, {"kind": "no_change", "state": base.to_json()}, [], None)
        e_trunc = EV14.evaluate_step14(M, [dict(c0[0], item="covered_seats")], base, {"kind": "no_change", "state": base.to_json()}, [base.to_json()], None, candidate_info={"truncated": True})
        den_cases["no_candidates"] = {p: v["category"] for p, v in e_short["private"].items()}
        den_cases["truncated_no_room"] = {p: v["category"] for p, v in e_trunc["private"].items()}
        crit["無効案・合意案なし・技術失敗・欠測・未実行は評価可能に入らず、理由ごとに除外"] = all(set(den_cases[k]["private"].values()) == {EV14.EXCLUDE_KINDS[k]} for k in ("invalid", "no_agreement", "technical_failure", "missing", "not_run"))
        crit["有効な現状維持は評価可能に入り、変化なしとして扱う"] = all(v not in EV14.EXCL for v in den_cases["no_change"]["private"].values())
        crit["候補がない時は candidate_shortage、打ち切りがあり改善候補がない時は search_truncated"] = set(den_cases["no_candidates"].values()) == {"candidate_shortage"} and set(den_cases["truncated_no_room"].values()) == {"search_truncated"}
        out = head("V14-2", "評価側の規則の対照", focus_controls=rows, h7_public_focus=h7, denominator_cases=den_cases, criteria=crit,
                   note="期待は prereg_v14.json の focus_rules_evaluator から事前に決めた。評価側の規則は方式の解釈（interpret13）と独立に書いた")
        u.save("evaluator_only/focus/k2_focus_controls.json", out)
        u.criteria = crit
        u.findings = [f"{r['name']}: {r['got']}" for r in rows]
    show(crit)


COMMANDS = {"init": cmd_init, "progress": cmd_progress, "k1_eval": cmd_k1_eval, "k1_support": cmd_k1_support, "k2_focus": cmd_k2_focus}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
