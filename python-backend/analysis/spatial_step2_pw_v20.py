"""pw-dev-v20（評価側の入口）: v19 後の照合と、統合版による実 LLM 自然対話の実行準備・局所修正・無送信検証。
このスクリプトと、ここから読み込む v20 の分析スクリプトは研究 API を使わない（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない）。

  python analysis/spatial_step2_pw_v20.py init       … 進捗の初期化（作業単位・再開コマンド）
  python analysis/spatial_step2_pw_v20.py progress   … 進捗の表示
  python analysis/spatial_step2_pw_v20.py <cmd>      … 各作業単位（下の UNITS の再開コマンド。実体は spatial_step2_pw_v20_*.py）

確定した出力は上書きしない（内容が変われば *.rerunN.json）。条件の固定ファイル（protocol/）は一度だけ書く。評価側の詳細は evaluator_only/ にだけ置く。

v19 からの変更（依頼【1】の「版違いを黙って再利用しない」）:
  - 条件を書く時（conditions()）に、その時点の分析スクリプトと実装モジュールの本文の写しを protocol/conditions/<単位>.sources.json.gz に保存する（復元できる固定時のソース）
  - 作業単位の開始時に、実際に読み込まれている実装・分析のファイルのハッシュを記録し（loaded_versions）、終了時のファイルと照合する。違えば基準「実行中に版が変わっていない」が不合格になる
  - キャッシュの鍵を支援側（公開入力・支援側の実装）と評価側（評価側の資料・支援側の出力のハッシュ）に分ける（support_key・eval_key）。支援側の鍵に評価側の資料を入れない
"""
import argparse
import datetime
import gzip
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
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v15 as K  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402

V, KB = K.V, K.KB
ROOT = V.ROOT
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
OUT20, OUT19, OUT18, OUT17 = PW / "v20", PW / "v19", PW / "v18", PW / "v17"
PROT = OUT20 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
RUN_ID = "pw-v20-20261222a"
RUN20 = OUT20 / "runs" / RUN_ID
EVAL_DIR = RUN20 / "evaluator_only"
PROGRESS = RUN20 / "progress.json"
PREREG = PROT / "prereg_v20.sha256"
POSTHOC = PROT / "posthoc_additions_v20.json"
VOLATILE = V.VOLATILE + ("n_reused", "n_computed", "sec", "elapsed_sec", "sec_by_part", "timing", "timing_sec", "support_sec", "cand_sec", "loaded_versions_at")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v20.py"
V19_COMMIT = "b07d192b1615083f08b2da569ad8c971c78eab42"
UNITS = [
    ("V20-0_start", "開始状態・依頼の写し・v19 のコミットの照合・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v20/protocol/v20_protocol.py; 同 v20_start_addendum.py; 同 write_prereg_v20.py"),
    ("V20-1_v19ver", "v19 の統制比較の版差（固定時と実行時のソースの復元と差分）、固定ファイルと実行入力の対応、評価側の注釈の参照経路の限定確認", ["V20-0_start"], f"{PY} {S} v19ver"),
    ("V20-2_turns", "実支援経路での巡・提案試行・有効案・再開の整合（runner20・support20・pipeline20）と、本人役・I′ の出力の区分", ["V20-0_start"], f"{PY} {S} turns"),
    ("V20-2b_turns_tt", "（補足）数量つきの今回だけの依頼で、配置のない試行・変更なしの有効案・中断と再開をまたぐ依頼の有効範囲と未達の記録（V20-2 の C09・C10 は依頼が事象にならず、この経路を通っていなかった）", ["V20-2_turns"], f"{PY} {S} turns_tt"),
    ("V20-3_trace", "公開発話から独立評価までの同一の模擬対話での接続、人物・時点ごとの評価記録、未反映の追跡の代表例、当巡限定の未達記録の照合", ["V20-2_turns"], f"{PY} {S} trace"),
    ("V20-3b_trace_focus", "（補足）重点が決まる模擬対話（V20-2 の C11。状況的な優先の表明）で、人物・時点の評価の機会・結果の連鎖と未反映の追跡を通す（V20-3 の模擬対話は全て重点不明だった）", ["V20-3_trace"], f"{PY} {S} trace_focus"),
    ("V20-4_env", "自然対話の場面（1 班×3 班・1 班×5 班）の希望の整理と、公開環境による舗装の形の最小限の拡張（開発条件。候補生成条件は結果の前に保存）", ["V20-0_start"], f"{PY} {S} envchk"),
    ("V20-5_dialog", "自然対話の比較条件案・本人役の指示文の受容方針の明確化・私的設定の区分・調整過程の評価基準（実行前に整理）", ["V20-2_turns", "V20-4_env"], f"{PY} {S} dialog"),
    ("V20-6_ideal", "理想配置との差の既存定義の確認と補助指標案（評価側の無送信対照）", ["V20-4_env"], f"{PY} {S} ideal"),
    ("V20-7_send", "実入力相当の最終送信予定本文（画像 2 枚を含む）・偽通信・U10・費用と時間の再計算", ["V20-2_turns", "V20-5_dialog"], f"{PY} {S} send; {PY} {S} estimate; {PY} {S} u10"),
    ("V20-8_judge", "本比較に進めるかの判定の整理（実装・局所確認・統合確認・無送信比較・実 LLM でしか分からないこと・判断待ち）", ["V20-1_v19ver", "V20-3_trace", "V20-6_ideal", "V20-7_send"], f"{PY} {S} judge"),
    ("V20-9_docs", "結果書・正本・研究管理用原稿の更新", ["V20-8_judge"], "（文書の編集）"),
    ("V20-10_verify", "終了時の照合・最終の manifest・U10 の最終再走査", ["V20-9_docs"], f"{PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)


# ==================================================================================== 共通
def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0] if PREREG.exists() else None


def file_sha16(p):
    return V.file_sha(p)[:16]


def impl_dirs():
    pk = HERE.parent / "plaza_backend"
    return {f"impl{n}": pk / f"consensus_w{n}" for n in (20, 19, 18, 17, 16, 15, 14, 13) if (pk / f"consensus_w{n}").exists()}


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = {k: V._dir_sha(d) for k, d in impl_dirs().items()}
    out["deps"] = {d: V._dir_sha(pk / d) for d in ("consensus_w12", "consensus_w10", "consensus_w5", "consensus_pub")}
    out["analysis"] = {Path(f).name: file_sha16(f) for f in analysis_files}
    out["prereg"] = (prereg_sha() or "")[:16]
    return out


def loaded_versions():
    """今このプロセスに読み込まれている実装（plaza_backend.*）と分析スクリプト（spatial_step2_*）のファイルのハッシュ。作業単位の開始時に記録し、終了時のファイルと照合する。"""
    out = {}
    for name, mod in sorted(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f or not (name.startswith("plaza_backend") or name.startswith("spatial_step2_") or name == "__main__"):
            continue
        p = Path(f)
        if p.suffix == ".py" and p.exists():
            try:
                out[str(p.resolve().relative_to(ROOT))] = file_sha16(p)
            except ValueError:
                out[str(p)] = file_sha16(p)
    return out


def versions_changed(start):
    """開始時に記録したファイルのうち、今のハッシュが違うもの。"""
    return sorted(k for k, v in start.items() if (ROOT / k).exists() and file_sha16(ROOT / k) != v)


def sig16(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def support_key(public_inputs, support_modules, task_version):
    """支援側のキャッシュの鍵: 公開入力・支援側の実装のファイルのハッシュ・区画の計算の版だけ。評価側の資料（注釈・私的条件・評価結果）を入れない。"""
    return sig16({"public": public_inputs, "impl": {str(m): file_sha16(m) for m in support_modules}, "task": task_version, "side": "support"})


def eval_key(eval_materials_sha, support_output_sha, eval_modules, task_version):
    """評価側のキャッシュの鍵: 評価側の資料のハッシュ・支援側の出力のハッシュ・評価の実装・区画の版。"""
    return sig16({"eval": eval_materials_sha, "support_output": support_output_sha, "impl": {str(m): file_sha16(m) for m in eval_modules}, "task": task_version, "side": "evaluator"})


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj):
    """確定した出力は上書きしない（内容が違えば *.rerunN.json）。"""
    p = RUN20 / rel
    canon = lambda x: json.dumps(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=str))), ensure_ascii=False, sort_keys=True)  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return str(p.relative_to(RUN20)), "new"
    if canon(V.load(p)) == canon(obj):
        return str(p.relative_to(RUN20)), "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN20)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN20)), "same_as_saved"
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


def snapshot_sources(p, files):
    """ファイルの本文の写し（パス → 本文）を gzip で一度だけ書く。既にあれば、今の本文と同じかを返す（違っても上書きしない）。"""
    texts = {}
    for f in files:
        f = Path(f)
        try:
            key = str(f.resolve().relative_to(ROOT))
        except ValueError:
            key = str(f)
        texts[key] = f.read_text(encoding="utf-8")
    if p.exists():
        old = json.load(gzip.open(p, "rt", encoding="utf-8"))
        return {"path": str(p.relative_to(ROOT)), "status": "kept", "same_now": {k: old.get(k) == v for k, v in texts.items()}}
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt", encoding="utf-8") as g:
        json.dump(texts, g, ensure_ascii=False)
    return {"path": str(p.relative_to(ROOT)), "status": "new", "sha16": {k: hashlib.sha256(v.encode("utf-8")).hexdigest()[:16] for k, v in texts.items()}}


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: 読み込まれている v20 の分析スクリプトと consensus_w20 の実装、と extra。"""
    out = set(Path(x) for x in extra)
    for name, mod in sys.modules.items():
        f = getattr(mod, "__file__", None)
        if f and (name.startswith("spatial_step2_pw_v20") or name.startswith("plaza_backend.consensus_w20") or name == "__main__") and f.endswith(".py"):
            out.add(Path(f))
    pk = HERE.parent / "plaza_backend/consensus_w20"
    if pk.exists():
        out |= set(pk.glob("*.py"))
    return sorted(out)


def conditions(unit, obj, extra_sources=()):
    """作業単位の条件（対象・期待・分母）を、結果を見る前に一度だけ書く。protocol/conditions/<unit>.json。既にあれば同じ内容かを確かめる（時刻は除く）。
    初めて書く時に、その時点のソースの写し（<unit>.sources.json.gz）を残す。"""
    p = PROT / "conditions" / f"{unit}.json"
    if p.exists():
        old = V.load(p)
        if {k: v for k, v in old.items() if k not in ("recorded_at", "sources")} != json.loads(json.dumps(dict(obj, unit=unit), ensure_ascii=False)):
            raise SystemExit(f"{p} は既にあり内容が違う（条件は結果を見る前に一度だけ書く。足す時は posthoc_additions_v20.json）")
        return p
    p.parent.mkdir(parents=True, exist_ok=True)
    src = snapshot_sources(PROT / "conditions" / f"{unit}.sources.json.gz", unit_source_files(extra_sources))
    V.jdump(p, dict(obj, unit=unit, recorded_at=now(), sources={"snapshot": src["path"], "sha16": src.get("sha16")}))
    return p


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def markers():
    """U10 の目印（v19 と同じ＋v20 の識別子の接頭辞）。この関数の戻り値は共通の記録に書かない。"""
    return K.markers() + ["EXP16-", "EXP17-", "EXP18-", "EXP19-", "EXP20-", "EV20-"]


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・running・done・failed・held。findings・unverified・handoff は件数・状態・安全な識別子だけ（評価側の詳細は evaluator_only/）。"
                    "done でも版の鍵が今と違えば出力を再利用しない。resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル。"
                    "loaded_versions＝開始時に読み込まれていたファイルのハッシュ、versions_changed_during_unit＝終了時に違っていたファイル"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN20.mkdir(parents=True, exist_ok=True)
    mk_ = markers()
    for k in ("findings", "unverified", "handoff"):
        if k in info and info[k]:
            safe, detail = U10.safe_findings(info[k], mk_)
            if detail:
                EVAL_DIR.mkdir(parents=True, exist_ok=True)
                with open(EVAL_DIR / "progress_detail.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": now(), "unit": unit, "field": k, "lines": detail}, ensure_ascii=False) + "\n")
            info[k] = safe
    with open(RUN20 / ".progress.lock", "w") as lk:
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
        self.loaded = loaded_versions()
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files), loaded_versions=self.loaded,
                        resume={"position": "この単位の最初から（済んだ区画・条件は再利用）", "command": cmd}, changed_files=sorted(self.impl_files), implemented=self.implemented,
                        conditions=f"protocol/conditions/{self.name}.json", error=None)
        return self

    def save(self, rel, obj):
        if isinstance(obj, dict) and "loaded_versions" not in obj:
            obj = dict(obj, loaded_versions=self.loaded)
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN20 / rel2

    def save_eval(self, rel, obj):
        return self.save(f"evaluator_only/{rel}", obj)

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        changed = versions_changed(self.loaded)
        if self.criteria is not None and et is None:
            self.criteria["実行中に読み込んだ実装・分析のファイルが終了時と同じ（版が途中で変わっていない）"] = not changed
        ok = all(self.criteria.values()) if self.criteria else None
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, error=None, versions_changed_during_unit=changed,
                            criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
                            all_criteria_met=ok, findings=self.findings, unverified=self.unverified, handoff=self.handoff, version_key=version_key(self.files),
                            resume={"position": "完了。作り直す時はこの単位のコマンドを実行する（確定した出力は上書きせず、内容が変われば *.rerunN.json）", "command": cmd})
        else:
            progress_update(self.name, "failed", running=None, outputs=self.outputs, elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:800], versions_changed_during_unit=changed,
                            resume={"position": "失敗した単位の最初から（済んだ区画・条件は再利用）", "command": cmd})
        return False


def head(unit, kind, files=FILES, **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


def posthoc_add(entry):
    d = V.load(POSTHOC) if POSTHOC.exists() else {"version": "posthoc-pw-v20", "rule": "事前登録（prereg_v20.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []}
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
    lines = [f"# {RUN_ID} 再開の手順", "", "進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版）。確定した出力は上書きせず、内容が変われば *.rerunN.json。",
             "コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない）。", "",
             "| 作業単位 | 内容 | 依存 | 再開コマンド |", "|---|---|---|---|"]
    for name, title, deps, cmd in UNITS:
        lines.append(f"| {name} | {title} | {'・'.join(deps) or '—'} | `{cmd}` |")
    lines += ["", "評価側の詳細（期待・独立判定・私的条件・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。",
              "作業単位の条件（対象・期待・分母）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点のソースの写しを <単位>.sources.json.gz に残す。後から足した確認は protocol/posthoc_additions_v20.json。",
              "支援側のキャッシュ（公開入力と支援側の実装で鍵を作る）と評価側のキャッシュ（評価側の資料と支援側の出力のハッシュで鍵を作る）は別の場所・別の鍵。"]
    RUN20.mkdir(parents=True, exist_ok=True)
    (RUN20 / "RESUME.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V20-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v20.json")
    ad = V.load(PROT / "start_state_addendum_v20.json")
    m = ss["v19_manifest_vs_now"]
    st.update(outputs=["protocol/request_pw_v20_2026-12-22.md", "protocol/start_state_pw_v20.json", "protocol/uncommitted_at_start.patch", "protocol/docs_at_start.json.gz", "protocol/start_state_addendum_v20.json",
                       "protocol/prereg_v20.json", "protocol/prereg_v20.sha256"],
              changed_files=["doc/research/spatial_consensus/step2_v2/pref_weights/v20/protocol/v20_protocol.py", "doc/research/spatial_consensus/step2_v2/pref_weights/v20/protocol/v20_start_addendum.py",
                             "doc/research/spatial_consensus/step2_v2/pref_weights/v20/protocol/write_prereg_v20.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v18）。記録の 7 秒後に利用者が v19 をコミット（{ad['v19_commit'][:7]}）。コミットの {ad['n_changed_in_commit']} ファイルは全て開始時の記録と同じ（違い {len(ad['differ_from_start_record'])}）",
                        f"v19 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}（v20 は追記しない）"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN20.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):10s} {name:16s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


SUB = {"v19ver": "spatial_step2_pw_v20_ver", "turns": "spatial_step2_pw_v20_turns", "turns_tt": "spatial_step2_pw_v20_turns", "trace": "spatial_step2_pw_v20_trace", "trace_focus": "spatial_step2_pw_v20_trace", "envchk": "spatial_step2_pw_v20_env", "dialog": "spatial_step2_pw_v20_dlg",
       "ideal": "spatial_step2_pw_v20_ideal", "send": "spatial_step2_pw_v20_send", "estimate": "spatial_step2_pw_v20_send", "send_f6": "spatial_step2_pw_v20_send", "u10": "spatial_step2_pw_v20_end", "judge": "spatial_step2_pw_v20_end",
       "endcheck": "spatial_step2_pw_v20_end", "manifest": "spatial_step2_pw_v20_end"}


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
