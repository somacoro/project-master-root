"""pw-dev-v15（無送信）: I′ 単独の実LLM抽出診断に向けた局所修正・情報境界・診断条件の固定。研究APIは使わない（PLAZA_API_DISABLED=1）。

  python analysis/spatial_step2_pw_v15.py init      … 進捗の初期化（作業単位・再開コマンド）
  python analysis/spatial_step2_pw_v15.py v1        … V15-1: 人工対照の before（v14）／after（v15）と、語彙・文脈・版の確認
  python analysis/spatial_step2_pw_v15.py v1reg     … V15-1: v14 の重み更新 7 対 × 8 変化を v15 の経路で回帰（--procs）
  python analysis/spatial_step2_pw_v15.py v2        … V15-2: 技術失敗と空の根拠の区別、U10 の v15 走査（負例・書いた後の再走査）
  python analysis/spatial_step2_pw_v15.py v3        … V15-3: 約 60 発話の診断条件の固定（公開の入力と評価側の期待を分けて保存）と採点器の無送信の確認
  python analysis/spatial_step2_pw_v15.py u10       … 終了時の U10 走査（v15 の出力・進捗・検査記録）
  python analysis/spatial_step2_pw_v15.py progress  … 進捗の表示
送信の経路（V15-4）は analysis/spatial_step2_pw_v15_send.py（v13・v14 の分析スクリプトを読み込まない）。
"""
import argparse
import copy
import datetime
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
import spatial_step2_pw_v14_b as KB  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14 import iprime14 as IP14  # noqa: E402
from plaza_backend.consensus_w14 import pipeline14 as PL14  # noqa: E402
from plaza_backend.consensus_w14 import records14 as RC14  # noqa: E402
from plaza_backend.consensus_w15 import interpret15 as I15  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import pipeline15 as PL15  # noqa: E402
from plaza_backend.consensus_w15 import records15 as RC15  # noqa: E402
from plaza_backend.consensus_w15 import support15 as SP15  # noqa: E402
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402

W, CMP, lab, NONE, mk = KB.W, KB.CMP, KB.lab, KB.NONE, KB.mk
ROOT = V.ROOT
OUT15 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v15"
OUT14 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v14"
RUN_ID = "pw-v15-20261221a"
RUN15 = OUT15 / "runs" / RUN_ID
EVAL_DIR = RUN15 / "evaluator_only"
PROGRESS = RUN15 / "progress.json"
PREREG = OUT15 / "protocol" / "prereg_v15.sha256"
VOLATILE = V.VOLATILE + ("n_reused", "n_computed", "sec", "elapsed_sec")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
IMPL = "python-backend/plaza_backend/consensus_w15/"
UNITS = [
    ("V15-0_start", "開始状態・依頼の写し・ハッシュ・条件書", [], "python doc/research/spatial_consensus/step2_v2/pref_weights/v15/protocol/v15_protocol.py（リポジトリの直下で）"),
    ("V15-1_local_fixes", "既存問題の再現と局所修正（before／after）、語彙・文脈・版", ["V15-0_start"], f"{PY} analysis/spatial_step2_pw_v15.py v1"),
    ("V15-1b_regression", "v14 の重み更新 7 対 × 8 変化の回帰と単体テスト", ["V15-1_local_fixes"], f"{PY} analysis/spatial_step2_pw_v15.py v1reg; {PY} -m unittest tests.test_spatial_step2_pw_w15"),
    ("V15-1b_ablation_PH15_10", "回帰の 2 セルの差に対する withdraw_derived15 の切り分け（PH15-10。事後・仮説は外れた）", ["V15-1b_regression"], f"{PY} analysis/spatial_step2_pw_v15.py v1abl"),
    ("V15-2_failure_boundary", "技術失敗と空の根拠の区別・U10 の v15 走査", ["V15-1_local_fixes"], f"{PY} analysis/spatial_step2_pw_v15.py v2"),
    ("V15-3_diag_conditions", "約 60 発話の診断条件・期待・採点の固定（無送信）", ["V15-1_local_fixes"], f"{PY} analysis/spatial_step2_pw_v15.py v3"),
    ("V15-4_send_fake", "送信経路・偽通信・再開・二重送信の防止", ["V15-3_diag_conditions"], f"{PY} analysis/spatial_step2_pw_v15_send.py fake"),
    ("V15-4b_estimate", "費用・試行回数・時間の見積もりと停止上限の提案", ["V15-4_send_fake"], f"{PY} analysis/spatial_step2_pw_v15_send.py estimate"),
    ("V15-4c_fake_scoring", "偽の送信の出力を評価側で採点する流れ（分類・L1・L2・対の集計）", ["V15-4_send_fake"], f"{PY} analysis/spatial_step2_pw_v15.py v4score"),
    ("V15-5_docs", "結果書・正本・修論への反映", ["V15-4b_estimate"], f"（文書の編集）; {PY} analysis/spatial_step2_pw_v15.py docsdone"),
    ("V15-5_verify", "旧版の回帰・U10・開始時との照合・manifest", ["V15-5_docs"], f"{PY} analysis/spatial_step2_pw_v15.py u10; {PY} analysis/spatial_step2_pw_v15_send.py manifest; {PY} analysis/spatial_step2_pw_v15.py endcheck"),
]
FILES = (__file__,)


# ==================================================================================== 共通
def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    return {"impl15": V._dir_sha(pk / "consensus_w15"), "impl14": V._dir_sha(pk / "consensus_w14"), "impl13": V._dir_sha(pk / "consensus_w13"),
            "deps": {d: V._dir_sha(pk / d) for d in ("consensus_w12", "consensus_w11", "consensus_w10", "consensus_w5", "consensus_w3", "consensus_w")},
            "analysis": {Path(f).name: V.file_sha(f)[:16] for f in analysis_files}, "prereg": prereg_sha()[:16]}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj, root=None):
    """確定した出力は上書きしない（内容が違えば *.rerunN.json）。"""
    root = root or RUN15
    p = root / rel
    canon = lambda x: B.canonical(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=B._default))))  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return str(p.relative_to(RUN15)), "new"
    if canon(V.load(p)) == canon(obj):
        return str(p.relative_to(RUN15)), "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN15)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN15)), "same_as_saved"
        n += 1


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def markers():
    """U10 の目印（評価側の条件の識別値・評価側の記述・模擬の私的資料・診断の期待の識別子）。この関数の戻り値は共通の記録に書かない。"""
    ids = [c["id"] for c in HB.EVAL_CONDITIONS]
    priv = [f"{p} の私的資料（模擬" for p in ("X", "Y")] + [f"private_image:{p}" for p in ("X", "Y")]
    return ids + ["評価側の条件", "conditions_version", "模式図に描けなかった希望", "EXP15-"] + priv


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・implementing・running・done・failed・held。findings・unverified・handoff は件数・状態・安全な識別子だけ（評価側の詳細は evaluator_only/）。"
                    "done でも版の鍵が今と違えば出力を再利用しない。resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN15.mkdir(parents=True, exist_ok=True)
    mk_ = markers()
    for k in ("findings", "unverified", "handoff"):
        if k in info and info[k]:
            safe, detail = U10.safe_findings(info[k], mk_)
            if detail:
                EVAL_DIR.mkdir(parents=True, exist_ok=True)
                p = EVAL_DIR / "progress_detail.jsonl"
                with open(p, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": now(), "unit": unit, "field": k, "lines": detail}, ensure_ascii=False) + "\n")
            info[k] = safe
    with open(RUN15 / ".progress.lock", "w") as lk:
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
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files),
                        resume={"position": "この単位の最初から", "command": cmd}, changed_files=sorted(self.impl_files), implemented=self.implemented,
                        conditions=f"protocol/prereg_v15.json units.{self.name}", error=None)
        return self

    def save(self, rel, obj):
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN15 / rel2

    def save_eval(self, rel, obj):
        """評価側の保存先（evaluator_only/）。共通の記録には件数とパスだけ残す。"""
        return self.save(f"evaluator_only/{rel}", obj)

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        ok = all(self.criteria.values()) if self.criteria else None
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, error=None,
                            criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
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
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v15.json units.{name}")
        u.setdefault("updated_at", now())
    d["units"]["V15-0_start"].update(status="done", outputs=["protocol/request_pw_v15_2026-12-21.md", "protocol/start_state_pw_v15.json", "protocol/uncommitted_at_start.patch", "protocol/prereg_v15.json",
                                                             "protocol/prereg_v15.sha256", "protocol/posthoc_additions_v15.json"])
    d["order"] = [u[0] for u in UNITS]
    RUN15.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


def write_resume():
    lines = ["# pw-v15-20261221a 再開の手順（無送信。研究APIは 0 回）", "", "進捗: progress.json（作業単位ごとの状態・出力・再開コマンド）。確定した出力は上書きせず、内容が変われば *.rerunN.json。", "",
             "| 作業単位 | 内容 | 再開コマンド |", "|---|---|---|"]
    for name, title, deps, cmd in UNITS:
        lines.append(f"| {name} | {title} | `{cmd}` |")
    lines += ["", "評価側の詳細（期待・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。",
              "実送信（V15-4 の後）は承認がないため行わない。送信の経路は偽通信と専用の模擬台帳でだけ確認した。"]
    (RUN15 / "RESUME.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):12s} {name:28s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


# ==================================================================================== V15-1: 人工対照（before＝v14、after＝v15）
def base_states(spec, cx):
    """基準案: P000（初期）と、新しい木を 2 本植えた案（P_T2。対照 N4b・Q4b 用）。"""
    sc = G13.Scene13(spec)
    st2 = V.step(sc, sc.initial_state(), [V.add("PT_004", "tree"), V.add("PT_008", "tree")])
    states = {pid: p["state"] for pid, p in cx["props"].items()}
    states["P_T2"] = st2.to_json()
    return states


def run_v14(text, items, spec, cx, states, base_id="P000", uid="u"):
    utt = {"utterance_id": uid, "person": "Z", "text": text, "base_proposal_id": base_id}
    bv = I13.BaseValues(spec, cx["X"].geo, states)
    return KB.I14.interpret14({"evidence": copy.deepcopy(items or [])}, utt, cx["X"], cx["vocab"], cx["order"], rules=KB.INT12, scene_spec=spec, base_values=bv)


def run_v15(text, items, spec, cx, states, base_id="P000", uid="u", rules15=None):
    utt = {"utterance_id": uid, "person": "Z", "text": text, "base_proposal_id": base_id}
    bv = I13.BaseValues(spec, cx["X"].geo, states)
    return I15.interpret15({"evidence": copy.deepcopy(items or [])}, utt, cx["X"], cx["vocab"], cx["order"], rules=KB.INT12, scene_spec=spec, base_values=bv, rules15=rules15,
                           iprime_version=IP15.IPRIME15_VERSION, output_origin="artificial")


def apply_store(store, results, base_id="P000"):
    n = 0
    for r in results:
        for e in r["events"]:
            n += 1
            store.apply_event({"event_id": f"e{n}", "utterance_id": e.get("utterance_id", "u"), "person": "Z", "base_proposal_id": base_id, "seq": n, "source": "iprime_llm", "extractor_version": "v15-check",
                               "records_version": store.version, "event": e})
    return store


def _scope_label(t):
    sc = (t or {}).get("scope") if isinstance(t, dict) else None
    return (sc or {}).get("label") if isinstance(sc, dict) else None


def outcome(results, store, base_id="P000"):
    """判定に使う形（v14・v15 の両方に同じ関数を当てる）。"""
    evs = [e for r in results for e in r["events"]]
    ps = store.p["Z"]
    m = store.person_model("Z", "B", base_id)
    lv = lambda e: e.get("level") or {}  # noqa: E731
    return {
        "events": [{"kind": e.get("kind"), "item": (e.get("target") or {}).get("item") if isinstance(e.get("target"), dict) else None, "scope": _scope_label(e.get("target")),
                    "direction": e.get("direction"), "level": e.get("level"), "acquired_by": e.get("acquired_by"), "negation_class15": e.get("negation_class15"), "condition": e.get("condition"),
                    "protect": e.get("protect"), "forgone_op": e.get("forgone_op"), "concession": e.get("concession"), "comparison": e.get("comparison"), "quantity": e.get("quantity"),
                    "extractor": e.get("extractor"), "provenance15": e.get("provenance15"), "rule": e.get("rule")} for e in evs],
        "items": sorted(m.get("items_evaluable") or []),
        "wishes": {f"{w['item']}@{w['scope_key']}": {"status": w["status"], "direction": w.get("direction")} for w in ps.wishes.values()},
        "levels": sorted([{"item": e["target"]["item"], "scope": _scope_label(e["target"]), "bound": lv(e).get("bound"), "value": lv(e).get("value"), "source": lv(e).get("source"),
                           "status": e.get("status", "active")} for e in ps.lists.get("levels", [])], key=lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True)),
        "max_levels": [{"item": e["target"]["item"], "scope": _scope_label(e["target"]), "value": lv(e).get("value"), "source": lv(e).get("source"), "negation_class15": e.get("negation_class15"),
                        "status": e.get("status")} for e in ps.lists.get("max_levels13", [])],
        "op_goals": [{"item": (e.get("target") or {}).get("item"), "quantity": e.get("quantity"), "status": e.get("status", "active")} for e in ps.lists.get("op_goals", [])],
        "sufficiency": [{"item": (e.get("target") or {}).get("item"), "status": e.get("status", "active")} for e in ps.lists.get("sufficiency", [])],
        "concessions": [{"comparison": e.get("comparison"), "concession": e.get("concession")} for e in ps.lists.get("concessions", [])],
        "comparisons": [{"preferred": c.get("preferred"), "over": c.get("over"), "status": c.get("status")} for c in ps.comparisons],
        "lists": {k: len(ps.lists.get(k) or []) for k in ("not_requested14", "unsupported13", "held_records", "conditional_protect15", "conflicts15", "held_alias13")},
        "other_kinds": sorted({e.get("kind") for e in ps.other}) if hasattr(ps, "other") else [],
    }


def _active_pos(o, item, scope=None):
    return [k for k, w in o["wishes"].items() if k.split("@")[0] == item and w["status"] == "active" and w["direction"] in ("+", None) and (scope is None or k.endswith(scope))]


def _active_min(o, item, scope="*"):
    return [x for x in o["levels"] if x["item"] == item and x["status"] == "active" and x["bound"] == "min" and (scope == "*" or x["scope"] == scope)]


def no_pos(o, item):
    return not _active_pos(o, item) and not _active_min(o, item) and item not in o["items"]


def has_event(o, kind, item=None):
    return any(e["kind"] == kind and (item is None or e["item"] == item) for e in o["events"])


def J_notreq(item):
    return lambda o: no_pos(o, item) and not has_event(o, "withdrawal", item) and has_event(o, "not_requested14", item) and not any(s["item"] == item for s in o["sufficiency"])


def J_N3(o):
    return no_pos(o, "planted_trees") and any(s["item"] == "planted_trees" and s["status"] == "active" for s in o["sufficiency"])


def J_max(item, value, cls):
    def f(o):
        mx = [x for x in o["max_levels"] if x["item"] == item and x.get("status", "active") == "active"]
        ok = no_pos(o, item) and any(abs((x["value"] or 0) - value) < 1e-9 for x in mx)
        if cls == "prohibit_add":
            ok = ok and any(x.get("negation_class15") == "prohibit_add" or "prohibit" in str(x.get("source")) for x in mx)
        return ok
    return f


def J_N6(o):
    return not any(w["direction"] == "-" for k, w in o["wishes"].items() if "tree" in k) and not o["max_levels"] and (has_event(o, "unsupported") or has_event(o, "held13") or o["lists"]["unsupported13"] > 0)


def J_cond(item):
    def f(o):
        rec = [e for e in o["events"] if e["item"] == item and e["kind"] == "conditional_wish" and (e.get("condition") or {}).get("text")]
        held = [e for e in o["events"] if e["kind"] in ("held13", "held_record") and e["item"] in (item, None)]
        return no_pos(o, item) and bool(rec or held)
    return f


def J_C2(o):
    prot = [e for e in o["events"] if e["kind"] == "conditional_protect15" and (e.get("protect") or {}).get("item") == "seats" and (e.get("forgone_op") or {}).get("item") == "planted_trees"]
    bad_conc = [c for c in o["concessions"] if c["comparison"]]
    bad = bad_conc or [x for x in o["max_levels"] if x["item"] == "planted_trees"] or [w for k, w in o["wishes"].items() if k.startswith("planted_trees") and w["direction"] == "-"] \
        or [c for c in o["comparisons"] if {c["preferred"], c["over"]} == {"seats", "planted_trees"} and c["status"] == "active"]
    only_hold = not any(e["kind"] in ("conditional_concession", "importance_comparison") for e in o["events"])
    return not bad and (bool(prot) or only_hold)


def J_C3(o):
    """旧版の意味（芝生が減ってよい・席を求める）の維持。旧版の経路のイベントは over に減ってよい側を持ち、concession.decrease_of を持たない形式もある（事後の判定の修正。posthoc_additions_v15.json）。"""
    return any((c["comparison"] or {}).get("preferred") == "seats" and (c["comparison"] or {}).get("over") == "lawn_area" and (c["concession"] or {}).get("decrease_of") in ("lawn_area", None) for c in o["concessions"]) \
        and not has_event(o, "conditional_protect15")


def J_minq(item, value, scope="*"):
    return lambda o: any(x["value"] == value and x["source"] == "quantity" for x in _active_min(o, item, scope)) and not any(x["source"] == "existence_default" for x in _active_min(o, item, scope))


def J_opq(item, total):
    return lambda o: any(g["item"] == item and (g["quantity"] or {}).get("value") == total and (g["quantity"] or {}).get("mode") in ("total", None) for g in o["op_goals"])


def J_not_value(item, value, source=None):
    return lambda o: not any(x["value"] == value and (source is None or x["source"] == source) for x in _active_min(o, item))


def J_Q6(o):
    m = _active_min(o, "planted_trees")
    return len(m) == 1 and m[0]["value"] == 1 and m[0]["source"] == "existence_default"


def J_N7(o):
    w = o["wishes"].get("planted_trees@geo:西") or {}
    return w.get("status") == "withdrawn" and not [x for x in _active_min(o, "planted_trees", "西") if x["source"] == "existence_default"]


def J_N8(o):
    w = o["wishes"].get("planted_trees@geo:西") or {}
    return w.get("status") == "active" and not _active_pos(o, "planted_trees", "@site") and not [x for x in _active_min(o, "planted_trees", None)]


def J_O2(o):
    return len([k for k in o["wishes"] if k.startswith("covered_seats")]) == 1 and len(_active_min(o, "covered_seats")) == 1


def _order_view(o):
    return {"items": o["items"], "wishes": o["wishes"], "levels": sorted(json.dumps({k: x[k] for k in ("item", "scope", "bound", "value", "source", "status")}, ensure_ascii=False, sort_keys=True) for x in o["levels"])}


def J_order(both=None):
    def f(oa, ob):
        ok = _order_view(oa) == _order_view(ob)
        if both:
            act = [x for x in oa["levels"] if x["status"] == "active" and x["bound"] == "min"]
            ok = ok and all(len([x for x in act if x["item"] == it]) == 1 for it in both)
        return ok
    return f


def v1_cases():
    """prereg_v15.json の V15-1 の対照。N4b・Q4b・C2b は事後に足した対照（posthoc_additions_v15.json に記録）。"""
    conc = lambda pref, over, dec, pers="conditional", cond="席を削ってまで": dict(CMP(pref, over, "席を削ってまで新しい木を増やさなくていい", pers, t="conditional_concession"), concession={"decrease_of": dec, "magnitude_word": None}, condition_text=cond)  # noqa: E731
    C = {
        "N1": dict(text="木は増やさなくていいです。", items=[W("planted_trees", "木は増やさなくていい", t="not_required", direction=None)], judge=J_notreq("planted_trees")),
        "N1f": dict(text="木は増やさなくていいです。", items=None, judge=J_notreq("planted_trees")),
        "N2": dict(text="屋根は増やさなくていいです。", items=[W("roof_count", "屋根は増やさなくていい", t="not_required", direction=None)], judge=J_notreq("roof_count")),
        "N3": dict(text="新しい木はもう十分です。", items=[W("planted_trees", "新しい木はもう十分", t="sufficiency", direction=None, pers="until_changed")], judge=J_N3),
        "N4": dict(text="新しい木は植えないでほしいです。", items=[W("planted_trees", "新しい木は植えないでほしい", direction="-")], judge=J_max("planted_trees", 0, "prohibit_add")),
        "N4b": dict(text="新しい木は植えないでほしいです。", items=[W("planted_trees", "新しい木は植えないでほしい", direction="-")], base="P_T2", judge=J_max("planted_trees", 2, "prohibit_add"), posthoc=True),
        "N5": dict(text="屋根はない方がいいです。", items=[W("roof_count", "屋根はない方がいい", direction="-")], judge=J_max("roof_count", 0, "absence")),
        "N6": dict(text="木を撤去してほしいです。", items=[dict(W(None, "木を撤去してほしい", t="unsupported", direction=None), object_text="木")], judge=J_N6),
        "N7": dict(dialogue=[("西側に新しい木を植えたいです。", [W("planted_trees", "西側に新しい木を植えたい", lab("西"))]),
                             ("西側の新しい木の希望は取り下げます。", [W("planted_trees", "西側の新しい木の希望は取り下げます", lab("西"), t="withdrawal", direction=None)])], judge=J_N7),
        "N8": dict(dialogue=[("西側に新しい木を植えたいです。", [W("planted_trees", "西側に新しい木を植えたい", lab("西"))]),
                             ("木は増やさなくていいです。", [W("planted_trees", "木は増やさなくていい", t="not_required", direction=None)])], judge=J_N8),
        "C1": dict(text="イベントの時だけ屋根がほしいです。", items=[dict(W("roof_count", "イベントの時だけ屋根がほしい", pers="conditional"), condition_text="イベントの時だけ")], judge=J_cond("roof_count")),
        "C1b": dict(text="雨の日だけ屋根の下で座れる場所がほしいです。", items=[dict(W("covered_seats", "雨の日だけ屋根の下で座れる場所がほしい", pers="conditional"), condition_text="雨の日だけ")], judge=J_cond("covered_seats")),
        "C1f": dict(text="イベントの時だけ屋根がほしいです。", items=None, judge=J_cond("roof_count")),
        "C2a": dict(text="席を削ってまで新しい木を増やさなくていいです。", items=[conc("seats", "planted_trees", "seats")], judge=J_C2),
        "C2b": dict(text="席を削ってまで新しい木を増やさなくていいです。", items=[conc("seats", "seats", "seats")], judge=J_C2),
        "C2c": dict(text="席を削ってまで新しい木を増やさなくていいです。", items=[conc("seats", "planted_trees", "planted_trees")], judge=J_C2, posthoc=True),
        "C2v15": dict(text="席を削ってまで新しい木を増やさなくていいです。", items=[conc("seats", "planted_trees", None)], judge=J_C2, posthoc=True),
        "C3": dict(text="今回は芝生が少し減ってもいいので、ベンチを増やしてほしいです。",
                   items=[dict(CMP("seats", "lawn_area", "芝生が少し減ってもいいので、ベンチを増やしてほしい", "this_turn", t="conditional_concession"), concession={"decrease_of": "lawn_area", "magnitude_word": "少し"})], judge=J_C3),
        "Q1": dict(text="新しい木を3本植えたいです。", items=[W("planted_trees", "新しい木を3本植えたい", q={"value": 3, "unit": "本", "mode": "total"})], judge=J_minq("planted_trees", 3)),
        "Q2": dict(text="屋根を2基置いてほしいです。", items=[W("roof_count", "屋根を2基置いてほしい", q={"value": 2, "unit": "基", "mode": "total"})], judge=J_minq("roof_count", 2)),
        "Q3": dict(text="中央にステージを1基置きたいです。", items=[W("stage_count", "中央にステージを1基置きたい", lab("中央"), q={"value": 1, "unit": "基", "mode": "total"})], judge=J_minq("stage_count", 1, "中央")),
        "Q4": dict(text="今回は新しい木をあと2本増やしてほしいです。", items=[W("planted_trees", "新しい木をあと2本増やしてほしい", t="op_request", pers="this_turn", q={"value": 2, "unit": "本", "mode": "delta"})], judge=J_opq("planted_trees", 2)),
        "Q4b": dict(text="今回は新しい木をあと2本増やしてほしいです。", items=[W("planted_trees", "新しい木をあと2本増やしてほしい", t="op_request", pers="this_turn", q={"value": 2, "unit": "本", "mode": "delta"})], base="P_T2",
                    judge=J_opq("planted_trees", 4), posthoc=True),
        "Q5": dict(text="新しい木を3台植えたいです。", items=[W("planted_trees", "新しい木を3台植えたい", q={"value": 3, "unit": "台", "mode": "total"})], judge=J_not_value("planted_trees", 3)),
        "Q6": dict(text="新しい木を植えたいです。", items=[W("planted_trees", "新しい木を植えたい")], judge=J_Q6),
        "Q7": dict(text="P002の案のように、新しい木を植えたいです。", items=[W("planted_trees", "P002の案のように、新しい木を植えたい", q={"value": 2, "unit": "本", "mode": "total"})], judge=J_not_value("planted_trees", 2, "quantity")),
        "Q8": dict(text="新しい木を三本植えたいです。", items=[W("planted_trees", "新しい木を三本植えたい", q={"value": 3, "unit": "本", "mode": "total"})], judge=J_minq("planted_trees", 3)),
        "O1": dict(text="中央にステージを置いて、広場とつながるようにしてほしいです。", order=[W("stage_count", "中央にステージを置いて", lab("中央")), W("stage_center_link", "広場とつながるようにしてほしい")],
                   judge2=J_order(both=("stage_count", "stage_center_link"))),
        "O2": dict(text="屋根の下で座れる場所がほしいです。屋根付きの席があるといいです。", items=[W("covered_seats", "屋根の下で座れる場所がほしい"), W("covered_seats", "屋根付きの席があるといい")], judge=J_O2),
        "O3": dict(text="屋根を置いて、その下に座れる席がほしいです。", order=[W("roof_count", "屋根を置いて"), W("covered_seats", "その下に座れる席がほしい")], judge2=J_order()),
    }
    return C


def run_case(c, path, spec, cx, states):
    """例外（v14 の N3 等）は期待を満たさないものとして記録する。"""
    try:
        return _run_case(c, path, spec, cx, states)
    except Exception as ex:                                           # noqa: BLE001
        return {"exception": f"{type(ex).__name__}: {ex}"[:300]}, False


def _run_case(c, path, spec, cx, states):
    run = run_v14 if path == "v14" else run_v15
    mkstore = (lambda: RC14.RecordStore14(["Z"])) if path == "v14" else (lambda: RC15.RecordStore15(["Z"]))
    base = c.get("base", "P000")
    if "dialogue" in c:
        rs = []
        for i, (t, it) in enumerate(c["dialogue"]):
            r = run(t, it, spec, cx, states, base, uid=f"u{i + 1}")
            for e in r["events"]:
                e["utterance_id"] = f"u{i + 1}"
            rs.append(r)
        st = apply_store(mkstore(), rs, base)
        o = outcome(rs, st, base)
        return o, bool(c["judge"](o))
    if "order" in c:
        oo = []
        for items in (c["order"], list(reversed(c["order"]))):
            r = run(c["text"], items, spec, cx, states, base)
            st = apply_store(mkstore(), [r], base)
            oo.append(outcome([r], st, base))
        return {"order_a": oo[0], "order_b": oo[1]}, bool(c["judge2"](oo[0], oo[1]))
    r = run(c["text"], c["items"], spec, cx, states, base)
    st = apply_store(mkstore(), [r], base)
    o = outcome([r], st, base)
    return o, bool(c["judge"](o))


def check_vocab(spec, cx):
    sc = G13.Scene13(spec)
    v14 = IP14.vocab14(sc, cx["X"].geo)
    v15 = IP15.vocab15(sc, cx["X"].geo)
    def judge(rows, perms):
        keys = [r["key"] for r in rows]
        dup = len(keys) != len(set(keys))
        cols = all(all(k in r for k in ("unit", "scope", "edit", "quantity")) for r in rows)
        cons = True
        for r in rows:
            d = I13.ITEMS13_INTERP.get(r["key"])
            if cols and d and d.get("needs") == "add" and d.get("type") in perms:
                cons = cons and ((r["edit"] == "追加できる") == bool(perms[d["type"]].get("add")))
            if cols and r.get("quantity") and r.get("unit") in ("なし", None):
                cons = False
        return {"n_rows": len(rows), "n_keys": len(set(keys)), "duplicate": dup, "has_columns": cols, "consistent_with_permissions": cons, "ok": (not dup) and cols and cons}
    return {"v14": judge(v14["available_items"], v14["edit_permissions"]), "v15": judge(v15["available_items"], v15["edit_permissions"]), "v15_removed": v15["available_items_duplicates_removed"]}, v15


def check_context(spec, cx, v15, states):
    """runner14 は I′ の入力の context・objects を常に空にしていた（ソースの呼び出しを確認）。v15 の組み立ては公開履歴と公開の物体を入れる。"""
    import inspect
    from plaza_backend.consensus_w14 import runner14 as RN14
    src = inspect.getsource(RN14)
    v14_call_empty = 'IP14.build_user_payload14(u["text"], u["person"], base, c["vocab14"], ["P000"] + labels, [], [])' in src
    hist = [{"person": "X", "text": "中央に広い芝生がほしいです。", "base_proposal_id": "P000"}, {"person": "Y", "text": "西側に新しく木を植えたいです。", "base_proposal_id": "P000"}]
    pay14 = IP14.build_user_payload14("さっきの案の木は増やさなくていいです。", "X", "P_T2", IP14.vocab14(G13.Scene13(spec), cx["X"].geo), ["P000", "P_T2"], [], [])
    ctx, trunc = IP15.context15(hist)
    objs = IP15.objects15(states["P_T2"], cx["X"].geo, spec)
    pay15 = IP15.build_user_payload15("さっきの案の木は増やさなくていいです。", "X", "P_T2", v15, ["P000", "P_T2"], ctx, objs)
    ok15 = IP15.check_payload15(pay15)
    neg = {}
    for name, bad in (("evaluator_word_in_items", dict(pay15, unavailable_items=pay15["unavailable_items"] + ["評価側の閾値"])), ("method_key", dict(pay15, method="B")),
                      ("dup_items", dict(pay15, available_items=pay15["available_items"] + pay15["available_items"][:1])), ("context_extra_key", dict(pay15, context=[dict(ctx[0], weight=1)]))):
        try:
            IP15.check_payload15(bad)
            neg[name] = False
        except ValueError:
            neg[name] = True
    return {"v14_runner_passes_empty_context_objects": v14_call_empty, "v14_payload_context": len(pay14["context"]), "v14_payload_objects": len(pay14["object_labels"]),
            "v15_payload_context": len(pay15["context"]), "v15_payload_objects": len(pay15["object_labels"]), "v15_check_payload": ok15, "v15_negative_payloads_rejected": neg,
            "v15_payload_example": pay15, "v15_context_truncated": trunc}


def check_versions(spec, cx, states):
    """抽出器・変換器・規則・実装の版と取得元。v14 の pipeline は I′ v14 の出力にも旧版の版名（pw-iprime-v3）を付けていた。"""
    import inspect
    src14 = inspect.getsource(PL14)
    v14_stale = 'source_label=f"{I3.IPRIME3_VERSION}(iprime_llm)"' in src14 and 'log.confirm5(uu, res["events"], "iprime_llm", I3.IPRIME3_VERSION' in src14
    text = "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。"
    full = [W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]
    utt = {"utterance_id": "u", "person": "Z", "text": text, "base_proposal_id": "P000"}
    bv = I13.BaseValues(spec, cx["X"].geo, states)
    rows = {}
    for origin in ("real_llm", "mock", "saved_real_llm"):
        evs, rt, r = IP15.interpret_utterance15(IP15.mock_output(full), utt, cx["X"], cx["vocab"], cx["order"], spec, bv, origin, rules=KB.INT12)
        rows[origin] = {"routes": sorted({str((e.get("provenance15") or {}).get("route")) for e in evs}), "origins": sorted({str((e.get("provenance15") or {}).get("output_origin")) for e in evs}),
                        "iprime": sorted({str((e.get("provenance15") or {}).get("iprime")) for e in evs}), "stale_v3_label": any("pw-iprime-v3" in json.dumps(e, ensure_ascii=False) for e in evs),
                        "route15": {k: rt.get(k) for k in ("route", "output_origin", "iprime_version", "counted_as_llm_success")}}
    evs_f, rt_f, _ = IP15.interpret_utterance15(None, utt, cx["X"], cx["vocab"], cx["order"], spec, bv, "real_llm", rules=KB.INT12)
    rows["no_response"] = {"route15": {k: rt_f.get(k) for k in ("route", "kind", "output_origin", "counted_as_llm_success")}, "n_events": len(evs_f)}
    ok = (not rows["real_llm"]["stale_v3_label"] and rows["real_llm"]["iprime"] == [IP15.IPRIME15_VERSION] and "rule_fulltext" in rows["real_llm"]["routes"] and "structured_output" in rows["real_llm"]["routes"]
          and rows["mock"]["route15"]["counted_as_llm_success"] is False and rows["real_llm"]["route15"]["counted_as_llm_success"] is True and rows["no_response"]["route15"]["counted_as_llm_success"] is False)
    return {"v14_pipeline_uses_v3_label_for_iprime14": v14_stale, "v15": rows, "v15_ok": ok}


def cmd_v1(a):
    with Unit("V15-1_local_fixes", impl_files=tuple(IMPL + f for f in ("units15.py", "interpret15.py", "records15.py", "iprime15.py", "pipeline15.py")) + ("python-backend/analysis/spatial_step2_pw_v15_gen.py",),
              implemented="interpret15・records15・units15・iprime15・pipeline15（生成）") as u:
        t0 = time.time()
        spec, cx = KB.ctx()
        states = base_states(spec, cx)
        cases = v1_cases()
        rows, crit = {}, {}
        for cid, c in cases.items():
            ob, jb = run_case(c, "v14", spec, cx, states)
            oa, ja = run_case(c, "v15", spec, cx, states)
            rows[cid] = {"text": c.get("text") or [t for t, _ in c["dialogue"]], "posthoc": bool(c.get("posthoc")), "before_v14_ok": jb, "after_v15_ok": ja,
                         "class": "fixed" if (not jb and ja) else "kept_correct" if (jb and ja) else "regressed" if (jb and not ja) else "still_failing", "before": ob, "after": oa}
        n_fixed = sum(1 for r in rows.values() if r["class"] == "fixed")
        crit["before で期待を満たさない対照は after で満たす"] = all(r["after_v15_ok"] for r in rows.values() if not r["before_v14_ok"])
        crit["before で期待を満たす対照は after でも満たす（既に正しい部分の維持）"] = all(r["after_v15_ok"] for r in rows.values() if r["before_v14_ok"])
        crit["before で期待を満たさない対照がある（問題の再現）"] = any(not r["before_v14_ok"] for r in rows.values())
        voc, v15 = check_vocab(spec, cx)
        crit["V1: available_items の key の重複を v14 で再現し、v15 で除いた（単位・範囲・利用可否・編集の可否が権限と一致）"] = (not voc["v14"]["ok"]) and voc["v15"]["ok"]
        ctxr = check_context(spec, cx, v15, states)
        crit["V2: v14 の runner は context・objects を空にしていた／v15 の入力は公開履歴・公開の物体を持ち、検査を通る（負例は止まる）"] = ctxr["v14_runner_passes_empty_context_objects"] and ctxr["v15_payload_context"] > 0 \
            and ctxr["v15_payload_objects"] > 0 and ctxr["v15_check_payload"] and all(ctxr["v15_negative_payloads_rejected"].values())
        ver = check_versions(spec, cx, states)
        crit["V3: v14 の pipeline は旧版の版名を付けていた／v15 は版・取得元（実LLM・模擬・保存出力・根拠部分・全文の規則）を区別して記録"] = ver["v14_pipeline_uses_v3_label_for_iprime14"] and ver["v15_ok"]
        summary = {cid: {k: r[k] for k in ("before_v14_ok", "after_v15_ok", "class", "posthoc")} for cid, r in rows.items()}
        res_ = head("V15-1", "artificial（人工対照。模擬の構造化出力。実LLM の出力ではない）", results={"summary": summary, "cases": rows, "vocab": voc, "context": ctxr, "versions": ver,
                                                                                             "rules15": I15.RULES15_DEFAULT, "rules15r": RC15.RULES15R_DEFAULT},
                    criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                    note="判定は v14・v15 に同じ関数を当てた。N4b・Q4b・C2c・C2v15 は before の確認の後に足した対照（posthoc_additions_v15.json）。期待は prereg_v15.json V15-1 の文から作り、抽出器・変換器の出力からは作っていない")
        u.save("v1/v1_cases.json", res_)
        u.criteria = crit
        u.findings = [f"対照 {len(rows)}: fixed {n_fixed}・kept_correct {sum(1 for r in rows.values() if r['class'] == 'kept_correct')}・still_failing {sum(1 for r in rows.values() if r['class'] == 'still_failing')}・regressed {sum(1 for r in rows.values() if r['class'] == 'regressed')}",
                      "fixed: " + "・".join(k for k, r in rows.items() if r["class"] == "fixed"), "kept_correct: " + "・".join(k for k, r in rows.items() if r["class"] == "kept_correct")]
        u.unverified = ["実LLM の構造化出力（未送信）", "対話全体（pipeline15）での人工対照は v1reg と V15-2 で確認"]
    show(crit)
    for cid, r in rows.items():
        print(f"{cid:6s} before={'OK' if r['before_v14_ok'] else 'NG'} after={'OK' if r['after_v15_ok'] else 'NG'} {r['class']}")


# ==================================================================================== V15-1b: 重み更新 7 対 × 8 変化の回帰
def run_dialogue15(script, persons, profile="E13_base", rules=None, rules13=None, rules14=None, rules15=None, rules15r=None, max_proposals=4, modes=("A", "B", "E"), failures=None, output_origin="artificial",
                   select_rounds=None, cand_log=None):
    """KB.run_dialogue14 と同じ組み立てで pipeline15 を通す。"""
    spec, meta, cfg = H.env_cfg(persons, profile, max_proposals, None)
    env = EN13.PublicEnv13(spec, cfg, name=profile)
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script) if items is not None}
    log = {} if cand_log is None else cand_log
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS0", None, EN13.provider13(log=log))])
    inp = R4.build_support_input4(spec, utts, (), (), cfg, None, None)
    rec = PL15.run_support15(inp, rules=rules or KB.INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=list(modes),
                             rules13=rules13, rules14=rules14, rules15=rules15, rules15r=rules15r, failures=failures, iprime_version=IP15.IPRIME15_VERSION, output_origin=output_origin, select_rounds=select_rounds)
    return rec, log, spec, env


def _k4_task15(args):
    pi, variant = args
    pair = KB.PAIRS14[pi]
    t0 = time.time()
    rec, log, spec, env = run_dialogue15(KB.pair_script14(pair, variant), ["Z"], max_proposals=4, rules13={"existence_level": False})
    br = [H.brief_round(rr) for rr in rec["rounds"]]
    wB = [((b["modes"].get("B") or {}).get("weights") or {}).get("Z") for b in br]
    wE = [((b["modes"].get("E") or {}).get("weights") or {}).get("Z") for b in br]
    chosen = [(b["modes"].get("B") or {}).get("ops") for b in br]
    return pi, variant, {"pair": pair[:2], "variant": variant, "B_weights": wB, "E_weights": wE, "B_ops": chosen, "terminated": rec["terminated"], "sec": round(time.time() - t0, 1)}


def cmd_v1reg(a):
    from multiprocessing import Pool
    with Unit("V15-1b_regression", impl_files=(IMPL + "pipeline15.py",), implemented="pipeline15 で v14 の重み更新 7 対 × 8 変化を回帰") as u:
        t0 = time.time()
        # PH15-11: 照合先は v14 結果書が正とする最終の保存値（PH-17 の後の k4_iprime14.rerun1.json）。修正前の保存値（k4_iprime14.json）との違いも併記する
        REF14 = "runs/pw-v14-20261221a/iprime/k4_iprime14.rerun1.json"
        old_by = {(x["pair"], x["variant"]): x for x in V.load(OUT14 / REF14)["results"]["weights_table"]}
        pre_by = {(x["pair"], x["variant"]): x for x in V.load(OUT14 / "runs/pw-v14-20261221a/iprime/k4_iprime14.json")["results"]["weights_table"]}
        tasks = [(pi, v) for pi in range(len(KB.PAIRS14)) for v in KB.VARIANTS14]
        _k4_task15(tasks[0])                                       # 本番の前に 1 件を手元で通す
        with Pool(a.procs) as pool:
            res = pool.map(_k4_task15, tasks, chunksize=1)
        tab = []
        for pi, v, r in res:
            a_, b_ = KB.PAIRS14[pi][0], KB.PAIRS14[pi][1]
            idx_c = 2 if v == "correction" else 1
            w_c = r["B_weights"][idx_c] if len(r["B_weights"]) > idx_c else None
            w_n = r["B_weights"][idx_c + 1] if len(r["B_weights"]) > idx_c + 1 else None
            got = (KB._dir(w_c, a_, b_), KB._dir(w_n, a_, b_))
            exp = KB.EXPECT14[v] if v != "correction" else ("b", "b")
            o = old_by.get((f"{a_}|{b_}", v)) or {}
            same_w = o.get("B_comparison_round") == w_c and o.get("B_next_round_no_new_evidence") == w_n
            same_ops = o.get("B_ops") == r["B_ops"]
            pre = pre_by.get((f"{a_}|{b_}", v)) or {}
            same_pre = pre.get("B_comparison_round") == w_c and pre.get("B_next_round_no_new_evidence") == w_n
            tab.append({"pair": f"{a_}|{b_}", "variant": v, "dir_got": list(got), "dir_expected": list(exp), "ok": got == exp, "v14_ok": o.get("ok"), "same_B_weights_as_v14": same_w, "same_B_ops_as_v14": same_ops,
                        "same_B_weights_as_v14_pre_ph17": same_pre,
                        "B_comparison_round": w_c, "B_next_round_no_new_evidence": w_n, "indirect_is_empty_structured_check": v == "indirect"})
        n_ok = sum(1 for x in tab if x["ok"])
        crit = {f"重み更新の向き: v15 の経路で 7 対 × 8 変化が事前の仕様どおり（{n_ok}/{len(tab)}）": n_ok == len(tab),
                "v14 の保存値と B の重み（比較の巡・次の巡）が同じ": all(x["same_B_weights_as_v14"] for x in tab),
                "v14 の保存値と B の選択（各巡の操作）が同じ": all(x["same_B_ops_as_v14"] for x in tab)}
        res_ = head("V15-1b", "regression（模擬の構造化出力）", results={"reference_v14": REF14, "reference_v14_pre_ph17": "runs/pw-v14-20261221a/iprime/k4_iprime14.json",
                                                                    "n_same_as_v14_pre_ph17": sum(1 for x in tab if x["same_B_weights_as_v14_pre_ph17"]), "weights_table": tab, "runs": {f"{KB.PAIRS14[pi][0]}|{KB.PAIRS14[pi][1]}|{v}": r for pi, v, r in res},
                                                                    "note_indirect": "間接比較 7 件は v14 と同じく空の構造化根拠（比較を作らない）の動作確認で、間接表現の抽出性能の確認ではない"},
                    criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1))
        u.save("v1/v1reg_weights.json", res_)
        u.criteria = crit
        u.findings = [f"重み更新の向き {n_ok}/{len(tab)}", f"v14 と重みが同じ {sum(1 for x in tab if x['same_B_weights_as_v14'])}/{len(tab)}、選択が同じ {sum(1 for x in tab if x['same_B_ops_as_v14'])}/{len(tab)}"]
        diff = [f"{x['pair']} {x['variant']}" for x in tab if not (x["same_B_weights_as_v14"] and x["same_B_ops_as_v14"])]
        if diff:
            u.findings.append("v14 と違う行: " + "・".join(diff[:12]))
    show(crit)


DOCS_EDITED = ["doc/research/spatial_consensus/step2_v2/pref_weights/v15/results_v15_2026-12-21.md", "doc/research/spatial_consensus/README.md",
               "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md",
               "doc/research/spatial_consensus/experiments.md", "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md",
               "doc/thesis_draft/sc_ch5_evaluation_method.md", "doc/thesis_draft/sc_ch6_discussion.md"]


def cmd_docsdone(a):
    """V15-5_docs を完了にし、作業単位の一覧（順序・題・依存・コマンド）と RESUME.md を最新の UNITS に合わせる（状態・履歴は変えない）。"""
    progress_update("V15-5_docs", "done", running=None, outputs=[{"path": p_, "how": "edited"} for p_ in DOCS_EDITED], error=None,
                    resume={"position": "完了。文書を直す時は、編集の直前に読み直す（メインチャットが並行して編集する）", "command": "（文書の編集）"})
    import fcntl
    with open(RUN15 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        for name, title, deps, cmd in UNITS:
            u = d["units"].setdefault(name, {"history": [], "status": "todo"})
            u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v15.json units.{name}")
        d["order"] = [u_[0] for u_ in UNITS]
        V.jdump(PROGRESS, d)
        fcntl.flock(lk, fcntl.LOCK_UN)
    write_resume()
    print("V15-5_docs done;", len(DOCS_EDITED), "docs")


COMMANDS = {"init": cmd_init, "progress": cmd_progress, "v1": cmd_v1, "v1reg": cmd_v1reg, "docsdone": cmd_docsdone}


def main():
    import spatial_step2_pw_v15_b as P2    # V15-2・u10（同じ共通部分を使う）
    import spatial_step2_pw_v15_c as P3    # V15-3
    COMMANDS.update(P2.COMMANDS)
    COMMANDS.update(P3.COMMANDS)
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
