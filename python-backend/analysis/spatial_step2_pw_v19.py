"""pw-dev-v19（評価側の入口）: v18 の再照合後の局所修正・修論用の無送信の統制比較・実 LLM 自然対話の実行準備。
このスクリプトと、ここから読み込む v19 の分析スクリプトは研究 API を使わない（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない）。

  python analysis/spatial_step2_pw_v19.py init       … 進捗の初期化（作業単位・再開コマンド）
  python analysis/spatial_step2_pw_v19.py progress   … 進捗の表示
  python analysis/spatial_step2_pw_v19.py <cmd>      … 各作業単位（下の UNITS の再開コマンド。実体は spatial_step2_pw_v19_*.py）

確定した出力は上書きしない（内容が変われば *.rerunN.json）。条件の固定ファイル（protocol/）は一度だけ書く。評価側の詳細は evaluator_only/ にだけ置く。
"""
import argparse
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
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v15 as K  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402

V, KB = K.V, K.KB
ROOT = V.ROOT
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
OUT19, OUT18, OUT17 = PW / "v19", PW / "v18", PW / "v17"
PROT = OUT19 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
RUN_ID = "pw-v19-20261221a"
RUN19 = OUT19 / "runs" / RUN_ID
EVAL_DIR = RUN19 / "evaluator_only"
PROGRESS = RUN19 / "progress.json"
PREREG = PROT / "prereg_v19.sha256"
POSTHOC = PROT / "posthoc_additions_v19.json"
VOLATILE = V.VOLATILE + ("n_reused", "n_computed", "sec", "elapsed_sec", "sec_by_part", "timing")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v19.py"
UNITS = [
    ("V19-0_start", "開始状態・依頼の写し・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v19/protocol/v19_protocol.py; 同 write_prereg_v19.py"),
    ("V19-1_cs1apply", "v19 の CS1 の適用失敗の原因と、検査を弱めない別版（apply19・pipeline19）の局所確認", ["V19-0_start"], f"{PY} {S} cs1apply"),
    ("V19-1b_rank", "v19 の保全表からの事後集計の再現（順位変化・厳密な逆転・同点・最上位群・第一候補）", ["V19-0_start"], f"{PY} {S} rank"),
    ("V19-2_sem", "意味処理の局所修正（Q9r の再確認・数量の経路・回帰）", ["V19-1_cs1apply"], f"{PY} {S} sem"),
    ("V19-3_eval", "独立評価（F18 の測定までの対照・重点の特定・改善機会と分母①〜⑥・C1/C6 の回帰・理想配置との差の現状）", ["V19-2_sem"], f"{PY} {S} evalchk"),
    ("V19-5_env", "公開環境と候補生成の必要最小限の確認（屋根の下の交流空間・芝生と舗装の両立・ステージと中央広場）", ["V19-3_eval"], f"{PY} {S} envchk"),
    ("V19-4a_fix", "統制比較の確認用条件の固定（方式の選択結果を見る前）", ["V19-1_cs1apply", "V19-2_sem", "V19-3_eval", "V19-5_env"], f"{PY} {S} confirm_fix"),
    ("V19-4b_opp", "確認用条件の候補列挙と改善機会の判定（方式の選択の前。②③の分母）", ["V19-4a_fix"], f"{PY} {S} confirm_opp --procs 6（済んだ履歴・CS は再利用）"),
    ("V19-4c_run", "統制比較の実行（CS0・CS1 × A・B・E。履歴・CS・適用方式ごとに確定保存）", ["V19-4b_opp"], f"{PY} {S} confirm_run --procs 6（済んだ区画は再利用）"),
    ("V19-4d_agg", "統制比較の集計・機構の追跡・図", ["V19-4c_run"], f"{PY} {S} confirm_agg; {PY} {S} confirm_fig"),
    ("V19-6_runner", "自然対話の実行処理（本人役の指示文案・共通終了・無効案の共通規則・試行の数え方）の無送信確認", ["V19-2_sem", "V19-3_eval"], f"{PY} {S} runner"),
    ("V19-7_send", "同じ最終送信予定本文からの見積り・予約・停止判定・境界検査、通算の偽通信、U10、費用と時間", ["V19-6_runner"], f"{PY} {S} fake; {PY} {S} u10; {PY} {S} estimate"),
    ("V19-8_docs", "結果書・修論・正本の更新", ["V19-4d_agg", "V19-7_send"], "（文書の編集）"),
    ("V19-9_verify", "終了時の照合・最終の manifest", ["V19-8_docs"], f"{PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)


# ==================================================================================== 共通
def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0] if PREREG.exists() else None


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = {f"impl{n}": V._dir_sha(pk / f"consensus_w{n}") for n in (19, 18, 17, 16, 15, 14, 13) if (pk / f"consensus_w{n}").exists()}
    out["deps"] = {d: V._dir_sha(pk / d) for d in ("consensus_w12", "consensus_w10", "consensus_w5", "consensus_pub")}
    out["analysis"] = {Path(f).name: V.file_sha(f)[:16] for f in analysis_files}
    out["prereg"] = (prereg_sha() or "")[:16]
    return out


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj):
    """確定した出力は上書きしない（内容が違えば *.rerunN.json）。"""
    p = RUN19 / rel
    canon = lambda x: json.dumps(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=str))), ensure_ascii=False, sort_keys=True)  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return str(p.relative_to(RUN19)), "new"
    if canon(V.load(p)) == canon(obj):
        return str(p.relative_to(RUN19)), "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN19)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN19)), "same_as_saved"
        n += 1


def write_once(p, obj):
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    if p.exists():
        if p.read_text(encoding="utf-8") == body:
            return "same"
        raise SystemExit(f"{p} は既にあり内容が違う（条件の固定ファイルは上書きしない。版を分けること）")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return "new"


def conditions(unit, obj):
    """作業単位の条件（対象・期待・分母）を、結果を見る前に一度だけ書く。protocol/conditions/<unit>.json。既にあれば同じ内容かを確かめる（時刻は除く）。"""
    p = PROT / "conditions" / f"{unit}.json"
    if p.exists():
        old = V.load(p)
        if {k: v for k, v in old.items() if k != "recorded_at"} != json.loads(json.dumps(dict(obj, unit=unit), ensure_ascii=False)):
            raise SystemExit(f"{p} は既にあり内容が違う（条件は結果を見る前に一度だけ書く。足す時は posthoc_additions_v19.json）")
        return p
    p.parent.mkdir(parents=True, exist_ok=True)
    V.jdump(p, dict(obj, unit=unit, recorded_at=now()))
    return p


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def markers():
    """U10 の目印（v18 と同じ＋v19 の識別子の接頭辞）。この関数の戻り値は共通の記録に書かない。"""
    return K.markers() + ["EXP16-", "EXP17-", "EXP18-", "EXP19-"]


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・running・done・failed・held。findings・unverified・handoff は件数・状態・安全な識別子だけ（評価側の詳細は evaluator_only/）。"
                    "done でも版の鍵が今と違えば出力を再利用しない。resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN19.mkdir(parents=True, exist_ok=True)
    mk_ = markers()
    for k in ("findings", "unverified", "handoff"):
        if k in info and info[k]:
            safe, detail = U10.safe_findings(info[k], mk_)
            if detail:
                EVAL_DIR.mkdir(parents=True, exist_ok=True)
                with open(EVAL_DIR / "progress_detail.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": now(), "unit": unit, "field": k, "lines": detail}, ensure_ascii=False) + "\n")
            info[k] = safe
    with open(RUN19 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        u = d["units"].setdefault(unit, {"history": []})
        if status is not None:
            u["status"] = status
            u["history"].append({"at": now(), "status": status})
        u["updated_at"] = now()
        u.update(info)
        tmp = PROGRESS.with_name(f"progress.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, PROGRESS)
        fcntl.flock(lk, fcntl.LOCK_UN)


class Unit:
    def __init__(self, name, files=FILES, impl_files=(), implemented=None):
        self.name, self.files, self.impl_files, self.implemented = name, files, impl_files, implemented

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.findings, self.unverified, self.handoff, self.criteria = [], [], [], [], {}
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files),
                        resume={"position": "この単位の最初から（済んだ区画・条件は再利用）", "command": cmd}, changed_files=sorted(self.impl_files), implemented=self.implemented,
                        conditions=f"protocol/conditions/{self.name}.json", error=None)
        return self

    def save(self, rel, obj):
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN19 / rel2

    def save_eval(self, rel, obj):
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
                            resume={"position": "失敗した単位の最初から（済んだ区画・条件は再利用）", "command": cmd})
        return False


def head(unit, kind, files=FILES, **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


def posthoc_add(entry):
    d = V.load(POSTHOC) if POSTHOC.exists() else {"version": "posthoc-pw-v19", "rule": "事前登録（prereg_v19.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []}
    if any(x["id"] == entry["id"] for x in d["items"]):
        return "exists"
    d["items"].append(dict(entry, recorded_at=now()))
    V.jdump(POSTHOC, d)
    return "added"


def show(crit):
    for k, v in crit.items():
        print("OK " if v else "NG ", k)


def rel_root(p):
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def write_resume():
    lines = [f"# {RUN_ID} 再開の手順", "", "進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了）。確定した出力は上書きせず、内容が変われば *.rerunN.json。",
             "コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。v17 の承認は使用済みで再利用しない）。", "",
             "| 作業単位 | 内容 | 依存 | 再開コマンド |", "|---|---|---|---|"]
    for name, title, deps, cmd in UNITS:
        lines.append(f"| {name} | {title} | {'・'.join(deps) or '—'} | `{cmd}` |")
    lines += ["", "評価側の詳細（期待・独立判定・私的条件・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。",
              "作業単位の条件（対象・期待・分母）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書く。後から足した確認は protocol/posthoc_additions_v19.json。",
              "長い計算（confirm_opp・confirm_run）は履歴・CS・適用方式ごとに確定保存し、同じコマンドで続きから再開する。候補別の表は圧縮して evaluator_only/ に置く（一時領域だけに残さない）。"]
    RUN19.mkdir(parents=True, exist_ok=True)
    (RUN19 / "RESUME.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V19-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v19.json")
    m = ss["v18_manifest_vs_now"]
    st.update(outputs=["protocol/request_pw_v19_2026-12-21.md", "protocol/start_state_pw_v19.json", "protocol/uncommitted_at_start.patch", "protocol/prereg_v19.json", "protocol/prereg_v19.sha256"],
              changed_files=["doc/research/spatial_consensus/step2_v2/pref_weights/v19/protocol/v19_protocol.py", "doc/research/spatial_consensus/step2_v2/pref_weights/v19/protocol/write_prereg_v19.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v18 はコミット済み）", f"v18 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}（v19 は追記しない）"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN19.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):10s} {name:16s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


SUB = {"cs1apply": "spatial_step2_pw_v19_cs", "rank": "spatial_step2_pw_v19_cs", "sem": "spatial_step2_pw_v19_sem", "evalchk": "spatial_step2_pw_v19_ev", "envchk": "spatial_step2_pw_v19_ev",
       "confirm_fix": "spatial_step2_pw_v19_cf", "confirm_opp": "spatial_step2_pw_v19_cf", "confirm_run": "spatial_step2_pw_v19_cf", "confirm_agg": "spatial_step2_pw_v19_cf", "confirm_fig": "spatial_step2_pw_v19_fig",
       "runner": "spatial_step2_pw_v19_run", "runner2": "spatial_step2_pw_v19_run", "fake": "spatial_step2_pw_v19_run", "estimate": "spatial_step2_pw_v19_run", "u10": "spatial_step2_pw_v19_end", "endcheck": "spatial_step2_pw_v19_end", "manifest": "spatial_step2_pw_v19_end"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(set(SUB) | {"init", "progress"}))
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "progress":
        return cmd_progress(a)
    import importlib
    mod = importlib.import_module(SUB[a.cmd])
    return mod.COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
