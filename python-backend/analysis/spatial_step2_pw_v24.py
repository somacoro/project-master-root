"""pw-dev-v24（入口）: v23 で残った点の局所修正・実送信の開始と停止の修正・無送信の統合確認と、条件を満たした場合の接続確認・予備実験。

このスクリプトと、ここから読み込む v24 の分析スクリプトは、既定で送信しない（PLAZA_API_DISABLED=1）。実送信をするのは spatial_step2_pw_v24_real.py の real の命令だけで、
実の承認記録・実行の許可（PLAZA_STEP2_REAL_API が実行 ID と一致）・PLAZA_API_DISABLED の未設定・全ての照合がそろわなければ始まらない。

  python analysis/spatial_step2_pw_v24.py init | progress | <cmd>   （<cmd> は下の UNITS の再開コマンド。実体は spatial_step2_pw_v24_*.py）

共通の部品（保存の前の検査・条件の一度だけの書き込み・進捗・標準出力の検査・作業単位）は v21 の入口を別の名前空間で読み、保存先・作業単位・版の鍵・目印だけを v24 に替える（v23 と同じ方法。v21〜v23 のファイル・保存先は変えない）。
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
    """v21 の入口の写し（別の名前空間）。sys.modules の spatial_step2_pw_v21〜v23 の写しとは別の実体なので、保存先を替えても v21 の側に影響しない。"""
    name = "spatial_step2_pw_v24_base"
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
OUT24, OUT23, OUT22, OUT21, OUT20 = PW / "v24", PW / "v23", PW / "v22", PW / "v21", PW / "v20"
PROT = OUT24 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
PERSONA_PROT = PROT / "persona_and_evaluator_only"
RUN_ID = "pw-v24-20261222a"
RUN24 = OUT24 / "runs" / RUN_ID
EVAL_DIR = RUN24 / "evaluator_only"
PROGRESS = RUN24 / "progress.json"
PREREG = PROT / "prereg_v24.sha256"
POSTHOC = PROT / "posthoc_additions_v24.json"
DEVTRIALS = PROT / "dev_trials_v24.jsonl"
TMP = Path(os.environ.get("PW24_TMP") or "/private/tmp/claude-501/s/487747633275/scratchpad/v24")
PRIVATE_PARTS = B.PRIVATE_PARTS
GROUP_DIR = B.GROUP_DIR
PERSONA_PROT21, EVAL_PROT21 = OUT21 / "protocol" / "persona_and_evaluator_only", OUT21 / "protocol" / "evaluator_only"        # v21 の本人役の資料・評価側の参考（読むだけ）
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v24.py"
UNITS = [
    ("V24-0_start", "【1】開始状態・依頼の写し・v23 の終了時の版と終了後の訂正の区別・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/v24_protocol.py; 同 write_prereg_v24.py"),
    ("V24-1_prefs", "【2】① 優先だけの撤回を、対象の比較だけに限る（支援側・評価側）", ["V24-0_start"], f"{PY} {S} prefs"),
    ("V24-2_match", "【2】② 独立評価と実適用の対応（基準案・名指し ID・物理配置・候補別採点・適用結果の独立の照合）", ["V24-0_start"], f"{PY} {S} match"),
    ("V24-3_safety", "【3】実行と承認の対応・内部例外の停止・処理区分・原応答の隔離・停止の維持", ["V24-0_start"], f"{PY} {S} safety"),
    ("V24-4_exec", "【4】無送信での統合確認（開始・停止・再開・移行・実際の支援処理から独立評価まで）", ["V24-1_prefs", "V24-2_match", "V24-3_safety"], f"{PY} {S} exec"),
    ("V24-5_ready", "【4】・【5】実施前の確認（当日の公式資料・画像の入力上界・予約額・条件書と設計のハッシュ・見積り・開始条件）", ["V24-4_exec"], f"{PY} {S} ready"),
    ("V24-6_connect", "【6】接続確認（3 論理呼び出し・最大 6 試行・停止上限 1.00 米ドル。依頼の 0.72 から利用者の追加の指示で変更）", ["V24-5_ready"], "（承認記録がある時だけ）analysis/spatial_step2_pw_v24_real.py。手順は結果書"),
    ("V24-7_pilot", "【7】予備実験（境南 1 班×3 班の FH・B 各 1 対話・最大 148 試行・停止上限 13.97 米ドル）", ["V24-6_connect"], "（承認記録がある時だけ）analysis/spatial_step2_pw_v24_real.py。手順は結果書"),
    ("V24-8_eval", "【7】・【8】予備実験の独立評価・代表例・図", ["V24-7_pilot"], f"{PY} {S} evalpilot"),
    ("V24-9_docs", "【8】方法・結果書、正本、研究管理用原稿の更新", ["V24-5_ready"], "（文書の編集）"),
    ("V24-10_verify", "【8】終了時の照合・U10 の最終走査・最終の manifest", ["V24-9_docs"], f"{PY} {S} u10; {PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)

for k_, v_ in dict(OUT21=OUT24, PROT=PROT, EVAL_PROT=EVAL_PROT, PERSONA_PROT=PERSONA_PROT, RUN_ID=RUN_ID, RUN21=RUN24, EVAL_DIR=EVAL_DIR, PROGRESS=PROGRESS, PREREG=PREREG, POSTHOC=POSTHOC, DEVTRIALS=DEVTRIALS, TMP=TMP,
                   UNITS=UNITS, S=S, FILES=FILES).items():
    setattr(B, k_, v_)


def _eval_ids():
    """v21〜v24 の評価側の資料の識別値・文（評価側と本人役の保存先のファイルから実行時に読む。コードには置かない）。"""
    out = []
    for d_ in (EVAL_PROT21, PERSONA_PROT21, OUT22 / "protocol" / "evaluator_only", OUT23 / "protocol" / "evaluator_only", EVAL_PROT, PERSONA_PROT):
        for p in sorted(d_.glob("*.json")) if d_.exists() else []:
            try:
                d = V.load(p)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict):
                out += [str(x) for x in (d.get("marker_ids") or [])] + [str(x) for x in (d.get("marker_texts") or [])]
    return out


def markers(with_groups=True):
    """v21 までの目印＋v22〜v24 の接頭辞＋v21〜v24 の評価側の資料の識別値＋1〜7 班の説明文（全文・見出し・各文）。"""
    return _markers21(with_groups) + [a + b for b in ("22-", "23-", "24-") for a in ("EV", "EXP")]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = _version_key21(analysis_files)
    out["impl22"] = V._dir_sha(pk / "consensus_w22")
    out["impl23"] = V._dir_sha(pk / "consensus_w23")
    out["impl24"] = V._dir_sha(pk / "consensus_w24") if (pk / "consensus_w24").exists() else None
    return out


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: v24 の分析スクリプトと consensus_w24 の実装だけ。"""
    out = set(Path(x) for x in extra) | set((HERE.parent / "plaza_backend/consensus_w24").glob("*.py"))
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f and f.endswith(".py") and "pw_v24" in Path(f).name:
            out.add(Path(f))
    return sorted(out)


_markers21, _version_key21 = B.markers, B.version_key
B._eval_ids, B.markers, B.version_key, B.unit_source_files = _eval_ids, markers, version_key, unit_source_files
MARKER_CACHE = {}

BoundaryBlocked, INCIDENTS, PHRASE = B.BoundaryBlocked, B.INCIDENTS, B.PHRASE
hit_indexes, check_normal, save_result, latest, write_once, snapshot_sources, conditions, conditions_exist = B.hit_indexes, B.check_normal, B.save_result, B.latest, B.write_once, B.snapshot_sources, B.conditions, B.conditions_exist
dev_trial, progress_load, progress_update, StdoutGuard, Unit, head, show, write_resume, cmd_progress = B.dev_trial, B.progress_load, B.progress_update, B.StdoutGuard, B.Unit, B.head, B.show, None, B.cmd_progress


def write_resume():
    """v21 の書き方のまま、承認・版の記述だけを v24 の状態に合わせる。"""
    _write_resume21()
    p = RUN24 / "RESUME.md"
    t = p.read_text(encoding="utf-8")
    for x, y in (("全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）", "無送信（PLAZA_API_DISABLED=1）。実送信は、今回の依頼に基づく実の承認記録がある実行 ID の real の命令だけ（v23 の実行 ID・承認記録は再利用しない）。停止した実行は再開しても停止のまま。手順は結果書"),
                 ("旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。", "旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。実の承認記録ができた後は exec・ready を再実行しない。"), ("その時点の v21 のソース", "その時点の v24 のソース"), ("dev_trials_v21", "dev_trials_v24"), ("posthoc_additions_v21", "posthoc_additions_v24")):
        t = t.replace(x, y)
    check_normal(t, "resume", "RESUME.md")
    p.write_text(t, encoding="utf-8")


_write_resume21 = B.write_resume
B.write_resume = write_resume
prereg_sha, now, file_sha16, sig16, loaded_versions, versions_changed, rel_root = B.prereg_sha, B.now, B.file_sha16, B.sig16, B.loaded_versions, B.versions_changed, B.rel_root
group_descriptions = B.group_descriptions


def posthoc_add(entry):
    if not POSTHOC.exists():
        V.jdump(POSTHOC, {"version": "posthoc-pw-v24", "rule": "事前登録（prereg_v24.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []})
    return B.posthoc_add(entry)


def cmd_init(a=None):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V24-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v24.json")
    m = ss["v23_manifest_vs_now"]
    pv = "doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/"
    st.update(outputs=["protocol/request_pw_v24_2026-12-22.md", "protocol/start_state_pw_v24.json", "protocol/evaluator_only/docs_at_start_pw_v24.json.gz", "protocol/uncommitted_at_start.txt", "protocol/prereg_v24.json", "protocol/prereg_v24.sha256"],
              changed_files=[pv + "v24_protocol.py", pv + "write_prereg_v24.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v22 と終了後の再照合の保存のコミット。v23 は未コミットの別ファイル）", f"v23 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}（v23 の終了時と同じ）"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN24.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


SUB = {"prefs": "prefs", "match": "match", "safety": "safety", "exec": "exec", "ready": "ready", "evalpilot": "evalpilot", "u10": "end", "endcheck": "end", "manifest": "end"}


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
    return importlib.import_module(f"spatial_step2_pw_v24_{SUB[a.cmd]}").COMMANDS[a.cmd](a)


if __name__ == "__main__":
    sys.modules.setdefault("spatial_step2_pw_v24", sys.modules["__main__"])
    main()
