"""pw-dev-v25（入口）: v24 の終了後の再照合を踏まえた局所修正・評価方法の確認・無送信の統合確認と、条件を満たした場合の I′ 単独の実抽出診断（5 発話）。

このスクリプトと、ここから読み込む v25 の分析スクリプトは、既定で送信しない（PLAZA_API_DISABLED=1）。実送信をするのは spatial_step2_pw_v25_real.py の run の命令だけで、
実の承認記録・実行の許可（PLAZA_STEP2_REAL_API が実行 ID と一致）・PLAZA_API_DISABLED の未設定・全ての照合がそろわなければ始まらない。

  python analysis/spatial_step2_pw_v25.py init | progress | <cmd>   （<cmd> は下の UNITS の再開コマンド。実体は spatial_step2_pw_v25_*.py）

共通の部品（保存の前の検査・条件の一度だけの書き込み・進捗・標準出力の検査・作業単位）は v21 の入口を別の名前空間で読み、保存先・作業単位・版の鍵・目印だけを v25 に替える（v24 と同じ方法。旧版のファイルは変えない）。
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
    """v21 の入口の写し（別の名前空間）。sys.modules の spatial_step2_pw_v21〜v24 の写しとは別の実体なので、保存先を替えても v21 の側に影響しない。"""
    name = "spatial_step2_pw_v25_base"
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
OUT25, OUT24, OUT23, OUT22, OUT21, OUT20 = PW / "v25", PW / "v24", PW / "v23", PW / "v22", PW / "v21", PW / "v20"
PROT = OUT25 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
PERSONA_PROT = PROT / "persona_and_evaluator_only"
RUN_ID = "pw-v25-20261222a"
RUN25 = OUT25 / "runs" / RUN_ID
EVAL_DIR = RUN25 / "evaluator_only"
PROGRESS = RUN25 / "progress.json"
PREREG = PROT / "prereg_v25.sha256"
POSTHOC = PROT / "posthoc_additions_v25.json"
DEVTRIALS = PROT / "dev_trials_v25.jsonl"
TMP = Path(os.environ.get("PW25_TMP") or "/private/tmp/claude-501/s/487747633275/scratchpad/v25")
PRIVATE_PARTS = B.PRIVATE_PARTS
GROUP_DIR = B.GROUP_DIR
PERSONA_PROT21, EVAL_PROT21 = OUT21 / "protocol" / "persona_and_evaluator_only", OUT21 / "protocol" / "evaluator_only"        # v21 の本人役の資料・評価側の参考（読むだけ）
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v25.py"
UNITS = [
    ("V25-0_start", "【1】開始状態・依頼の写し・v24 の終了時の版と終了後の訂正の区別・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v25/protocol/v25_protocol.py; 同 write_prereg_v25.py"),
    ("V25-1_fail", "【2】実送信の失敗の分類（出力上限の打切り・正常な空・形式不正・通信・認証・内部例外）と停止・再開", ["V25-0_start"], f"{PY} {S} fail"),
    ("V25-2_match", "【3】案の ID・提示・反応先を区別した照合（変更なしの案が続く場合・違反の対照・複数の対話の保存先）", ["V25-0_start"], f"{PY} {S} match"),
    ("V25-3_wishes", "【4】公開希望の独立評価（公開発話 22 件の読み直し・規則の局所修正・変更前後の対応・配置の測定）", ["V25-0_start"], f"{PY} {S} wishes"),
    ("V25-4_paving", "【4】舗装の 3 つの面積・各役に実際に渡した情報・本人役の公開数量の表示案", ["V25-0_start"], f"{PY} {S} paving"),
    ("V25-5_integ", "【5】無送信の統合確認（今回の変更に関係する経路だけの代表例）", ["V25-1_fail", "V25-2_match", "V25-3_wishes"], f"{PY} {S} integ"),
    ("V25-6_ready", "【6】・【7】I′ 単独の診断の準備（5 発話の入力の復元・期待・見積り・開始条件）", ["V25-1_fail", "V25-5_integ"], f"{PY} {S} ready"),
    ("V25-7_diag", "【7】I′ 単独の実抽出診断（5 論理呼び出し・最大 10 試行・停止上限 1.20 米ドル）", ["V25-6_ready"], "（承認記録がある時だけ）analysis/spatial_step2_pw_v25_real.py。手順は結果書"),
    ("V25-8_diageval", "【8】診断の結果の対応づけ（原応答 → 希望 → 記録 → 採点への適用可能性）", ["V25-7_diag"], f"{PY} {S} diageval"),
    ("V25-9_docs", "【8】・【9】本比較の評価の設計案・B 単独の対話の提案・方法結果書・正本・研究管理用原稿", ["V25-8_diageval"], "（文書の編集）"),
    ("V25-10_verify", "【9】終了時の照合・U10 の最終走査・最終の manifest", ["V25-9_docs"], f"{PY} {S} u10; {PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)

for k_, v_ in dict(OUT21=OUT25, PROT=PROT, EVAL_PROT=EVAL_PROT, PERSONA_PROT=PERSONA_PROT, RUN_ID=RUN_ID, RUN21=RUN25, EVAL_DIR=EVAL_DIR, PROGRESS=PROGRESS, PREREG=PREREG, POSTHOC=POSTHOC, DEVTRIALS=DEVTRIALS, TMP=TMP,
                   UNITS=UNITS, S=S, FILES=FILES).items():
    setattr(B, k_, v_)


def _eval_ids():
    """v21〜v25 の評価側の資料の識別値・文（評価側と本人役の保存先のファイルから実行時に読む。コードには置かない）。"""
    out = []
    for d_ in (EVAL_PROT21, PERSONA_PROT21, OUT22 / "protocol" / "evaluator_only", OUT23 / "protocol" / "evaluator_only", OUT24 / "protocol" / "evaluator_only", EVAL_PROT, PERSONA_PROT):
        for p in sorted(d_.glob("*.json")) if d_.exists() else []:
            try:
                d = V.load(p)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict):
                out += [str(x) for x in (d.get("marker_ids") or [])] + [str(x) for x in (d.get("marker_texts") or [])]
    return out


def markers(with_groups=True):
    """v21 までの目印＋v22〜v25 の接頭辞＋v21〜v25 の評価側の資料の識別値＋1〜7 班の説明文（全文・見出し・各文）。"""
    return _markers21(with_groups) + [a + b for b in ("22-", "23-", "24-", "25-") for a in ("EV", "EXP")]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = _version_key21(analysis_files)
    out["impl22"] = V._dir_sha(pk / "consensus_w22")
    out["impl23"] = V._dir_sha(pk / "consensus_w23")
    out["impl24"] = V._dir_sha(pk / "consensus_w24")
    out["impl25"] = V._dir_sha(pk / "consensus_w25") if (pk / "consensus_w25").exists() else None
    return out


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: v25 の分析スクリプトと consensus_w25 の実装だけ。"""
    out = set(Path(x) for x in extra) | set((HERE.parent / "plaza_backend/consensus_w25").glob("*.py"))
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f and f.endswith(".py") and "pw_v25" in Path(f).name:
            out.add(Path(f))
    return sorted(out)


_markers21, _version_key21 = B.markers, B.version_key
B._eval_ids, B.markers, B.version_key, B.unit_source_files = _eval_ids, markers, version_key, unit_source_files
MARKER_CACHE = {}

BoundaryBlocked, INCIDENTS, PHRASE = B.BoundaryBlocked, B.INCIDENTS, B.PHRASE
hit_indexes, check_normal, save_result, latest, write_once, snapshot_sources, conditions, conditions_exist = B.hit_indexes, B.check_normal, B.save_result, B.latest, B.write_once, B.snapshot_sources, B.conditions, B.conditions_exist
dev_trial, progress_load, progress_update, StdoutGuard, Unit, head, show, write_resume, cmd_progress = B.dev_trial, B.progress_load, B.progress_update, B.StdoutGuard, B.Unit, B.head, B.show, None, B.cmd_progress


def write_resume():
    """v21 の書き方のまま、承認・版の記述だけを v25 の状態に合わせる。"""
    _write_resume21()
    p = RUN25 / "RESUME.md"
    t = p.read_text(encoding="utf-8")
    for x, y in (("全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）", "無送信（PLAZA_API_DISABLED=1）。実送信は、今回の依頼に基づく実の承認記録がある実行 ID の real の命令だけ（v23・v24 の実行 ID・承認記録は再利用しない）。停止した実行は再開しても停止のまま。手順は結果書"),
                 ("旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。", "旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v24 の exec・ready と実送信の命令は再実行しない。v25 の実の承認記録ができた後は ready を再実行しない。"), ("その時点の v21 のソース", "その時点の v25 のソース"), ("dev_trials_v21", "dev_trials_v25"), ("posthoc_additions_v21", "posthoc_additions_v25")):
        t = t.replace(x, y)
    check_normal(t, "resume", "RESUME.md")
    p.write_text(t, encoding="utf-8")


_write_resume21 = B.write_resume
B.write_resume = write_resume
prereg_sha, now, file_sha16, sig16, loaded_versions, versions_changed, rel_root = B.prereg_sha, B.now, B.file_sha16, B.sig16, B.loaded_versions, B.versions_changed, B.rel_root
group_descriptions = B.group_descriptions


def posthoc_add(entry):
    if not POSTHOC.exists():
        V.jdump(POSTHOC, {"version": "posthoc-pw-v25", "rule": "事前登録（prereg_v25.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []})
    return B.posthoc_add(entry)


def cmd_init(a=None):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V25-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v25.json")
    m = ss["v24_manifest_vs_now"]
    pv = "doc/research/spatial_consensus/step2_v2/pref_weights/v25/protocol/"
    st.update(outputs=["protocol/request_pw_v25_2026-12-22.md", "protocol/start_state_pw_v25.json", "protocol/evaluator_only/docs_at_start_pw_v25.json.gz", "protocol/uncommitted_at_start.txt", "protocol/prereg_v25.json", "protocol/prereg_v25.sha256"],
              changed_files=[pv + "v25_protocol.py", pv + "write_prereg_v25.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v23・v24 と v24 の終了後の再照合の保存のコミット）", f"v24 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}（v24 の終了時と同じ）"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN25.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


SUB = {"fail": "fail", "match": "match", "wishes": "wishes", "paving": "paving", "integ": "integ", "ready": "ready", "diageval": "diageval", "diagtrace": "diageval", "bplan": "diageval", "u10": "end", "endcheck": "end", "manifest": "end"}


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
    return importlib.import_module(f"spatial_step2_pw_v25_{SUB[a.cmd]}").COMMANDS[a.cmd](a)


if __name__ == "__main__":
    sys.modules.setdefault("spatial_step2_pw_v25", sys.modules["__main__"])
    main()
