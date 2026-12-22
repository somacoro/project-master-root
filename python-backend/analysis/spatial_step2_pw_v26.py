"""pw-dev-v26（入口）: v25 の保存応答 5 件を使った、希望の追跡・受け側の局所修正・舗装の測定・代表例の候補の比較（全て無送信）。

このスクリプトと、ここから読み込む v26 の分析スクリプトは送信しない（PLAZA_API_DISABLED=1。実送信の命令は v26 にない）。

  python analysis/spatial_step2_pw_v26.py init | progress | <cmd>   （<cmd> は下の UNITS の再開コマンド。実体は spatial_step2_pw_v26_*.py）

共通の部品（保存の前の検査・条件の一度だけの書き込み・進捗・標準出力の検査・作業単位）は v21 の入口を別の名前空間で読み、保存先・作業単位・版の鍵・目印だけを v26 に替える（v25 と同じ方法。旧版のファイルは変えない）。
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)


def _load_base():
    """v21 の入口の写し（別の名前空間）。sys.modules の spatial_step2_pw_v21〜v25 の写しとは別の実体なので、保存先を替えても v21 の側に影響しない。"""
    name = "spatial_step2_pw_v26_base"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, HERE / "spatial_step2_pw_v21.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


B = _load_base()
V, K, KB, U10 = B.V, B.K, B.KB, B.U10
ROOT, PW = B.ROOT, B.PW
OUT26, OUT25, OUT24, OUT23, OUT22, OUT21, OUT20 = PW / "v26", PW / "v25", PW / "v24", PW / "v23", PW / "v22", PW / "v21", PW / "v20"
PROT = OUT26 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
PERSONA_PROT = PROT / "persona_and_evaluator_only"
RUN_ID = "pw-v26-20261222a"
RUN26 = OUT26 / "runs" / RUN_ID
RUN25 = OUT25 / "runs" / "pw-v25-20261222a"          # 読むだけ
EVAL_DIR = RUN26 / "evaluator_only"
PROGRESS = RUN26 / "progress.json"
PREREG = PROT / "prereg_v26.sha256"
POSTHOC = PROT / "posthoc_additions_v26.json"
DEVTRIALS = PROT / "dev_trials_v26.jsonl"
TMP = Path(os.environ.get("PW26_TMP") or "/private/tmp/claude-501/s/487747633275/scratchpad/v26")
PRIVATE_PARTS = B.PRIVATE_PARTS
GROUP_DIR = B.GROUP_DIR
PERSONA_PROT21, EVAL_PROT21 = OUT21 / "protocol" / "persona_and_evaluator_only", OUT21 / "protocol" / "evaluator_only"        # v21 の本人役の資料・評価側の参考（読むだけ）
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v26.py"
UNITS = [
    ("V26-0_start", "【1】開始状態・依頼の写し・v25 の終了時の版と終了後の訂正の区別・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v26/protocol/v26_protocol.py; 同 write_prereg_v26.py"),
    ("V26-1_repro", "【2】v25 の保存値の再現と、根拠の番号ごとの追跡", ["V26-0_start"], f"{PY} {S} repro"),
    ("V26-2_recv", "【3】公開語彙と受け側の対応・受け側の局所修正・対照", ["V26-1_repro"], f"{PY} {S} recv"),
    ("V26-2b_recheck", "【3】V26-2 の対照の入力・比べ方・追跡の表を直した再確認（1 回目の判定は残す）", ["V26-2_recv"], f"{PY} {S} recv2"),
    ("V26-3_paving", "【4】舗装の測定の区別と、CS2 の候補の制約", ["V26-0_start"], f"{PY} {S} paving"),
    ("V26-3b_lawn", "【4】舗装 × 芝生の組ごとの測り直し（V26-3 の件数の訂正）", ["V26-3_paving"], f"{PY} {S} paving2"),
    ("V26-4_eval", "【5】時点・不要・数量・交流の測り方と、希望ごとの処理の表", ["V26-2b_recheck"], f"{PY} {S} eval"),
    ("V26-5_cases", "【6】代表例の 3 案の比較・原因の区別・重みが影響する余地", ["V26-2b_recheck", "V26-3_paving"], f"{PY} {S} cases"),
    ("V26-6_integ", "【7】単体・回帰・保存再開・ID の照合・情報境界", ["V26-2_recv"], f"{PY} {S} integ"),
    ("V26-7f_figs", "【8】代表例の配置図", ["V26-5_cases"], f"{PY} {S} figs"),
    ("V26-7_docs", "【8】方法・結果書、正本、研究管理用原稿、配置図", ["V26-5_cases", "V26-6_integ"], "（文書の編集）"),
    ("V26-8_verify", "【8】終了時の照合・U10 の最終走査・最終の manifest", ["V26-7_docs"], f"{PY} {S} u10; {PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)

for k_, v_ in dict(OUT21=OUT26, PROT=PROT, EVAL_PROT=EVAL_PROT, PERSONA_PROT=PERSONA_PROT, RUN_ID=RUN_ID, RUN21=RUN26, EVAL_DIR=EVAL_DIR, PROGRESS=PROGRESS, PREREG=PREREG, POSTHOC=POSTHOC, DEVTRIALS=DEVTRIALS, TMP=TMP,
                   UNITS=UNITS, S=S, FILES=FILES).items():
    setattr(B, k_, v_)


def _eval_ids():
    """v21〜v26 の評価側の資料の識別値・文（評価側と本人役の保存先のファイルから実行時に読む。コードには置かない）。"""
    out = []
    for d_ in (EVAL_PROT21, PERSONA_PROT21, OUT22 / "protocol" / "evaluator_only", OUT23 / "protocol" / "evaluator_only", OUT24 / "protocol" / "evaluator_only", OUT25 / "protocol" / "evaluator_only", OUT25 / "protocol" / "persona_and_evaluator_only", EVAL_PROT, PERSONA_PROT):
        for p in sorted(d_.glob("*.json")) if d_.exists() else []:
            try:
                d = V.load(p)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict):
                out += [str(x) for x in (d.get("marker_ids") or [])] + [str(x) for x in (d.get("marker_texts") or [])]
    return out


def markers(with_groups=True):
    """v21 までの目印＋v22〜v26 の接頭辞＋v21〜v26 の評価側の資料の識別値＋1〜7 班の説明文（全文・見出し・各文）。"""
    return _markers21(with_groups) + [a + b for b in ("22-", "23-", "24-", "25-", "26-") for a in ("EV", "EXP")]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = _version_key21(analysis_files)
    out["impl22"] = V._dir_sha(pk / "consensus_w22")
    out["impl23"] = V._dir_sha(pk / "consensus_w23")
    out["impl24"] = V._dir_sha(pk / "consensus_w24")
    out["impl25"] = V._dir_sha(pk / "consensus_w25")
    out["impl26"] = V._dir_sha(pk / "consensus_w26") if (pk / "consensus_w26").exists() else None
    return out


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: v26 の分析スクリプトと consensus_w26 の実装だけ。"""
    out = set(Path(x) for x in extra) | set((HERE.parent / "plaza_backend/consensus_w26").glob("*.py"))
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f and f.endswith(".py") and "pw_v26" in Path(f).name:
            out.add(Path(f))
    return sorted(out)


_markers21, _version_key21 = B.markers, B.version_key
B._eval_ids, B.markers, B.version_key, B.unit_source_files = _eval_ids, markers, version_key, unit_source_files
MARKER_CACHE = {}

BoundaryBlocked, INCIDENTS, PHRASE = B.BoundaryBlocked, B.INCIDENTS, B.PHRASE
hit_indexes, check_normal, save_result, latest, write_once, snapshot_sources, conditions, conditions_exist = B.hit_indexes, B.check_normal, B.save_result, B.latest, B.write_once, B.snapshot_sources, B.conditions, B.conditions_exist
dev_trial, progress_load, progress_update, StdoutGuard, Unit, head, show, write_resume, cmd_progress = B.dev_trial, B.progress_load, B.progress_update, B.StdoutGuard, B.Unit, B.head, B.show, None, B.cmd_progress


def write_resume():
    """v21 の書き方のまま、承認・版の記述だけを v26 の状態に合わせる。"""
    _write_resume21()
    p = RUN26 / "RESUME.md"
    t = p.read_text(encoding="utf-8")
    for x, y in (("実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。", "実送信の経路は呼び出さない。実台帳に書かない。v17・v23・v24・v25 の承認は使用済みで再利用しない。"),
                 ("旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。", "旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v23・v24・v25 の exec・ready・実送信の命令は再実行しない。"), ("その時点の v21 のソース", "その時点の v26 のソース"), ("dev_trials_v21", "dev_trials_v26"), ("posthoc_additions_v21", "posthoc_additions_v26")):
        t = t.replace(x, y)
    check_normal(t, "resume", "RESUME.md")
    p.write_text(t, encoding="utf-8")


_write_resume21 = B.write_resume
B.write_resume = write_resume
prereg_sha, now, file_sha16, sig16, loaded_versions, versions_changed, rel_root = B.prereg_sha, B.now, B.file_sha16, B.sig16, B.loaded_versions, B.versions_changed, B.rel_root
group_descriptions = B.group_descriptions


def posthoc_add(entry):
    if not POSTHOC.exists():
        V.jdump(POSTHOC, {"version": "posthoc-pw-v26", "rule": "事前登録（prereg_v26.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []})
    return B.posthoc_add(entry)


def cmd_init(a=None):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V26-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v26.json")
    m = ss["v25_manifest_vs_now"]
    pv = "doc/research/spatial_consensus/step2_v2/pref_weights/v26/protocol/"
    st.update(outputs=["protocol/request_pw_v26_2026-12-22.md", "protocol/start_state_pw_v26.json", "protocol/evaluator_only/docs_at_start_pw_v26.json.gz", "protocol/uncommitted_at_start.txt", "protocol/prereg_v26.json", "protocol/prereg_v26.sha256"],
              changed_files=[pv + "v26_protocol.py", pv + "write_prereg_v26.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v24 まで。v25 は未コミット）", f"v25 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN26.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


SUB = {"repro": "trace", "recv": "recv", "recv2": "recv2", "paving": "paving", "paving2": "paving2", "eval": "eval", "cases": "cases", "integ": "integ", "figs": "figs", "u10": "end", "endcheck": "end", "manifest": "end"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(set(SUB) | {"init", "progress"}))
    ap.add_argument("--procs", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "progress":
        return cmd_progress(a)
    import importlib
    return importlib.import_module(f"spatial_step2_pw_v26_{SUB[a.cmd]}").COMMANDS[a.cmd](a)


if __name__ == "__main__":
    sys.modules.setdefault("spatial_step2_pw_v26", sys.modules["__main__"])
    main()
