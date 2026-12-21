"""pw-dev-v22（入口）: 実 LLM 自然対話に向けた局所修正・実施準備・無送信の確認。
このスクリプトと、ここから読み込む v22 の分析スクリプトは研究 API を使わない（PLAZA_API_DISABLED=1。実送信は無効。実台帳に書かない）。

  python analysis/spatial_step2_pw_v22.py init | progress | <cmd>   （<cmd> は下の UNITS の再開コマンド。実体は spatial_step2_pw_v22_*.py）

共通の部品（保存の前の検査・条件の一度だけの書き込み・進捗・標準出力の検査・作業単位）は v21 の入口を別の名前空間で読み、保存先・作業単位・版の鍵・目印だけを v22 に替える
（v21 のファイル・保存先は変えない。v21 の規則はそのまま: 通常領域へ書く前に検査し、一致があれば書かずに止める。既知の一致の登録は使わない）。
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
    """v21 の入口の写し（別の名前空間）。sys.modules の spatial_step2_pw_v21 とは別の実体なので、保存先を替えても v21 の側に影響しない。"""
    name = "spatial_step2_pw_v22_base"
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
OUT22, OUT21, OUT20 = PW / "v22", PW / "v21", PW / "v20"
PROT = OUT22 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
PERSONA_PROT = PROT / "persona_and_evaluator_only"
RUN_ID = "pw-v22-20261222a"
RUN22 = OUT22 / "runs" / RUN_ID
EVAL_DIR = RUN22 / "evaluator_only"
PROGRESS = RUN22 / "progress.json"
PREREG = PROT / "prereg_v22.sha256"
POSTHOC = PROT / "posthoc_additions_v22.json"
DEVTRIALS = PROT / "dev_trials_v22.jsonl"
TMP = Path(os.environ.get("PW22_TMP") or "/private/tmp/claude-501/s/738459931906/scratchpad/v22")
PRIVATE_PARTS = B.PRIVATE_PARTS
GROUP_DIR = B.GROUP_DIR
PERSONA_PROT21, EVAL_PROT21 = OUT21 / "protocol" / "persona_and_evaluator_only", OUT21 / "protocol" / "evaluator_only"        # v21 の本人役の資料・評価側の参考（読むだけ）
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v22.py"
UNITS = [
    ("V22-0_start", "開始状態・依頼の写し・v21 の終了時の版と終了後の訂正の区別・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v22/protocol/v22_protocol.py; 同 write_prereg_v22.py"),
    ("V22-1_ifail", "【3】① I′ の技術失敗での停止（2 試行・未完了・再開後の試行の上限・正常な空などとの区別）", ["V22-0_start"], f"{PY} {S} ifail"),
    ("V22-2_resume", "【3】② 条件を変えた再開で旧い状態を引き継がないこと（状態の読み込みの前の照合）と、同じ条件での再開", ["V22-1_ifail"], f"{PY} {S} resume"),
    ("V22-3_fhform", "【3】③ FH の操作形式の明示と、形式・下位の欄の型の不正、検証中の例外での記録の保持", ["V22-0_start"], f"{PY} {S} fhform"),
    ("V22-4_boundary", "【3】④ 公開発話の再利用と私的資料の直接の混入の区別（由来の照合）、違反・不一致の後に後続を始めないこと", ["V22-1_ifail"], f"{PY} {S} boundary"),
    ("V22-5_evalref", "【2】既存木・新植を分けた参考項目の対応と、訂正・撤回と単なる逆向きの比較の照合", ["V22-0_start"], f"{PY} {S} evalref"),
    ("V22-6_trace", "【1】・【2】必要条件なしの実施予定条件での、発話から独立評価までの試行ごとの追跡（FH・B、共通の参照候補集合、未反映の切り分け、調整過程の候補）", ["V22-2_resume", "V22-3_fhform", "V22-4_boundary", "V22-5_evalref"], f"{PY} {S} trace"),
    ("V22-7_exec", "【4】実施用の処理の無送信の通し（送信の直前の偽の HTTP・模擬の承認・隔離した模擬台帳・費用停止・課金不明・中断と再開）", ["V22-6_trace"], f"{PY} {S} exec"),
    ("V22-8_plan", "【5】接続確認・予備実験・本比較の条件案と見積り（未採用。実行しない）", ["V22-7_exec"], f"{PY} {S} plan"),
    ("V22-9_docs", "【6】方法・結果書、正本、研究管理用原稿の更新", ["V22-8_plan"], "（文書の編集）"),
    ("V22-10_verify", "【6】終了時の照合・U10 の最終走査・最終の manifest", ["V22-9_docs"], f"{PY} {S} u10; {PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)

for k_, v_ in dict(OUT21=OUT22, PROT=PROT, EVAL_PROT=EVAL_PROT, PERSONA_PROT=PERSONA_PROT, RUN_ID=RUN_ID, RUN21=RUN22, EVAL_DIR=EVAL_DIR, PROGRESS=PROGRESS, PREREG=PREREG, POSTHOC=POSTHOC, DEVTRIALS=DEVTRIALS, TMP=TMP,
                   UNITS=UNITS, S=S, FILES=FILES).items():
    setattr(B, k_, v_)


def _eval_ids():
    """v21・v22 の評価側の資料の識別値・文（評価側と本人役の保存先のファイルから実行時に読む。コードには置かない）。"""
    out = []
    for d_ in (EVAL_PROT21, PERSONA_PROT21, EVAL_PROT, PERSONA_PROT):
        for p in sorted(d_.glob("*.json")) if d_.exists() else []:
            try:
                d = V.load(p)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict):
                out += [str(x) for x in (d.get("marker_ids") or [])] + [str(x) for x in (d.get("marker_texts") or [])]
    return out


def markers(with_groups=True):
    """v21 までの目印＋v22 の接頭辞＋v21・v22 の評価側の資料の識別値＋1〜7 班の説明文（全文・見出し・各文）。"""
    return _markers21(with_groups) + ["EV" + "22-", "EXP" + "22-"]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = _version_key21(analysis_files)
    out["impl22"] = V._dir_sha(pk / "consensus_w22")
    return out


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: v22 の分析スクリプトと consensus_w22 の実装だけ。"""
    out = set(Path(x) for x in extra) | set((HERE.parent / "plaza_backend/consensus_w22").glob("*.py"))
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f and f.endswith(".py") and "pw_v22" in Path(f).name:
            out.add(Path(f))
    return sorted(out)


_markers21, _version_key21 = B.markers, B.version_key
B._eval_ids, B.markers, B.version_key, B.unit_source_files = _eval_ids, markers, version_key, unit_source_files
MARKER_CACHE = {}

BoundaryBlocked, INCIDENTS, PHRASE = B.BoundaryBlocked, B.INCIDENTS, B.PHRASE
hit_indexes, check_normal, save_result, latest, write_once, snapshot_sources, conditions, conditions_exist = B.hit_indexes, B.check_normal, B.save_result, B.latest, B.write_once, B.snapshot_sources, B.conditions, B.conditions_exist
dev_trial, progress_load, progress_update, StdoutGuard, Unit, head, show, write_resume, cmd_progress = B.dev_trial, B.progress_load, B.progress_update, B.StdoutGuard, B.Unit, B.head, B.show, B.write_resume, B.cmd_progress
prereg_sha, now, file_sha16, sig16, loaded_versions, versions_changed, rel_root = B.prereg_sha, B.now, B.file_sha16, B.sig16, B.loaded_versions, B.versions_changed, B.rel_root
group_descriptions = B.group_descriptions


def posthoc_add(entry):
    if not POSTHOC.exists():
        V.jdump(POSTHOC, {"version": "posthoc-pw-v22", "rule": "事前登録（prereg_v22.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []})
    return B.posthoc_add(entry)


def cmd_init(a=None):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V22-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v22.json")
    m = ss["v21_manifest_vs_now"]
    st.update(outputs=["protocol/request_pw_v22_2026-12-22.md", "protocol/start_state_pw_v22.json", "protocol/docs_at_start_pw_v22.json.gz", "protocol/uncommitted_at_start.patch", "protocol/prereg_v22.json", "protocol/prereg_v22.sha256"],
              changed_files=["doc/research/spatial_consensus/step2_v2/pref_weights/v22/protocol/v22_protocol.py", "doc/research/spatial_consensus/step2_v2/pref_weights/v22/protocol/write_prereg_v22.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v20 の保存のコミット）。v21 と終了後の訂正は未コミット", f"v21 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}（v22 は追記しない）"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN22.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


SUB = {"ifail": "fix", "resume": "fix", "fhform": "fix", "boundary": "fix", "evalref": "ref", "trace": "trace", "exec": "exec", "plan": "plan", "u10": "end", "endcheck": "end", "manifest": "end", "judge": "end"}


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
    return importlib.import_module(f"spatial_step2_pw_v22_{SUB[a.cmd]}").COMMANDS[a.cmd](a)


if __name__ == "__main__":
    sys.modules.setdefault("spatial_step2_pw_v22", sys.modules["__main__"])
    main()
