"""pw-dev-v27（入口）: v19 の評価側注釈なしの再計算の補足と、自動の存在下限が選択に与えた影響の限定的な診断（全て無送信・事後分析）。

このスクリプトと、ここから読み込む v27 の分析スクリプトは送信しない（PLAZA_API_DISABLED=1。実送信の命令は v27 にない）。

  python analysis/spatial_step2_pw_v27.py init | progress | <cmd>   （<cmd> は下の UNITS の再開コマンド。実体は spatial_step2_pw_v27_*.py）

共通の部品（保存の前の検査・条件の一度だけの書き込み・進捗・標準出力の検査・作業単位）は v21 の入口を別の名前空間で読み、保存先・作業単位・版の鍵・目印だけを v27 に替える（v26 と同じ方法。旧版のファイルは変えない）。支援側の実装（plaza_backend）は足していない。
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
    """v21 の入口の写し（別の名前空間）。sys.modules の spatial_step2_pw_v21〜v26 の写しとは別の実体なので、保存先を替えても v21 の側に影響しない。"""
    name = "spatial_step2_pw_v27_base"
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
OUT27, OUT26, OUT25, OUT24, OUT23, OUT22, OUT21, OUT20, OUT19 = PW / "v27", PW / "v26", PW / "v25", PW / "v24", PW / "v23", PW / "v22", PW / "v21", PW / "v20", PW / "v19"
PROT = OUT27 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
PERSONA_PROT = PROT / "persona_and_evaluator_only"
RUN_ID = "pw-v27-20261223a"
RUN27 = OUT27 / "runs" / RUN_ID
RUN26 = OUT26 / "runs" / "pw-v26-20261222a"          # 読むだけ
RUN20 = OUT20 / "runs" / "pw-v20-20261222a"          # 読むだけ
RUN19 = OUT19 / "runs" / "pw-v19-20261221a"          # 読むだけ
RUN25 = OUT25 / "runs" / "pw-v25-20261222a"          # 読むだけ
EVAL_DIR = RUN27 / "evaluator_only"
PROGRESS = RUN27 / "progress.json"
PREREG = PROT / "prereg_v27.sha256"
POSTHOC = PROT / "posthoc_additions_v27.json"
DEVTRIALS = PROT / "dev_trials_v27.jsonl"
TMP = Path(os.environ.get("PW27_TMP") or "/private/tmp/claude-501/s/487747633275/scratchpad/v27")
PRIVATE_PARTS = B.PRIVATE_PARTS
GROUP_DIR = B.GROUP_DIR
PERSONA_PROT21, EVAL_PROT21 = OUT21 / "protocol" / "persona_and_evaluator_only", OUT21 / "protocol" / "evaluator_only"        # v21 の本人役の資料・評価側の参考（読むだけ）
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v27.py"
UNITS = [
    ("V27-0_start", "【0】開始状態・依頼の写し・v26 の終了時の版と終了後の訂正の区別・一時領域の採点表の所在とハッシュ・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v27/protocol/v27_protocol.py; 同 write_prereg_v27.py"),
    ("V27-1_noanno", "【1】v19 の統制比較の、評価側の注釈を読ませない再計算（残り 9 区画・27 表。区画ごとに保存・再開）", ["V27-0_start"], f"{PY} {S} noanno"),
    ("V27-1b_compare", "【1】保存表との照合（選択側と別のプロセス）と、12 区画 36 表の照合状況の表", ["V27-1_noanno"], f"{PY} {S} compare"),
    ("V27-2a_tables", "【2】v26 の一時領域の採点表と、保存済みの要約・代表候補の対応。採点に要る欄だけの圧縮保存", ["V27-0_start"], f"{PY} {S} tables"),
    ("V27-2_floor", "【2】未達数に入る条件の由来、自動の存在下限だけを優先から除く場合の第一候補の論証、初発の内訳", ["V27-2a_tables"], f"{PY} {S} floor"),
    ("V27-3_docs", "【4】方法・結果書、研究管理文書、修論の研究管理用原稿", ["V27-1b_compare", "V27-2_floor"], "（文書の編集）"),
    ("V27-4_verify", "【5】終了時の照合・U10 の最終走査・最終の manifest", ["V27-3_docs"], f"{PY} {S} u10; {PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)

for k_, v_ in dict(OUT21=OUT27, PROT=PROT, EVAL_PROT=EVAL_PROT, PERSONA_PROT=PERSONA_PROT, RUN_ID=RUN_ID, RUN21=RUN27, EVAL_DIR=EVAL_DIR, PROGRESS=PROGRESS, PREREG=PREREG, POSTHOC=POSTHOC, DEVTRIALS=DEVTRIALS, TMP=TMP,
                   UNITS=UNITS, S=S, FILES=FILES).items():
    setattr(B, k_, v_)


def _eval_ids():
    """v21〜v27 の評価側の資料の識別値・文（評価側と本人役の保存先のファイルから実行時に読む。コードには置かない）。"""
    out = []
    for d_ in (EVAL_PROT21, PERSONA_PROT21, OUT22 / "protocol" / "evaluator_only", OUT23 / "protocol" / "evaluator_only", OUT24 / "protocol" / "evaluator_only", OUT25 / "protocol" / "evaluator_only", OUT25 / "protocol" / "persona_and_evaluator_only", OUT26 / "protocol" / "evaluator_only", EVAL_PROT, PERSONA_PROT):
        for p in sorted(d_.glob("*.json")) if d_.exists() else []:
            try:
                d = V.load(p)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(d, dict):
                out += [str(x) for x in (d.get("marker_ids") or [])] + [str(x) for x in (d.get("marker_texts") or [])]
    return out


def markers(with_groups=True):
    """v21 までの目印＋v22〜v27 の接頭辞＋v21〜v27 の評価側の資料の識別値＋1〜7 班の説明文（全文・見出し・各文）。"""
    return _markers21(with_groups) + [a + b for b in ("22-", "23-", "24-", "25-", "26-", "27-") for a in ("EV", "EXP")]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = _version_key21(analysis_files)
    out["impl22"] = V._dir_sha(pk / "consensus_w22")
    out["impl23"] = V._dir_sha(pk / "consensus_w23")
    out["impl24"] = V._dir_sha(pk / "consensus_w24")
    out["impl25"] = V._dir_sha(pk / "consensus_w25")
    out["impl26"] = V._dir_sha(pk / "consensus_w26")
    return out


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: v27 の分析スクリプトだけ。"""
    out = set(Path(x) for x in extra)
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f and f.endswith(".py") and "pw_v27" in Path(f).name:
            out.add(Path(f))
    return sorted(out)


_markers21, _version_key21 = B.markers, B.version_key
B._eval_ids, B.markers, B.version_key, B.unit_source_files = _eval_ids, markers, version_key, unit_source_files
MARKER_CACHE = {}

BoundaryBlocked, INCIDENTS, PHRASE = B.BoundaryBlocked, B.INCIDENTS, B.PHRASE
hit_indexes, check_normal, save_result, latest, write_once, snapshot_sources, conditions, conditions_exist = B.hit_indexes, B.check_normal, B.save_result, B.latest, B.write_once, B.snapshot_sources, B.conditions, B.conditions_exist
dev_trial, progress_load, progress_update, StdoutGuard, Unit, head, show, write_resume, cmd_progress = B.dev_trial, B.progress_load, B.progress_update, B.StdoutGuard, B.Unit, B.head, B.show, None, B.cmd_progress


def write_resume():
    """v21 の書き方のまま、承認・版の記述だけを v27 の状態に合わせる。"""
    _write_resume21()
    p = RUN27 / "RESUME.md"
    t = p.read_text(encoding="utf-8")
    for x, y in (("実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。", "実送信の経路は呼び出さない。実台帳に書かない。v17・v23・v24・v25 の承認は使用済みで再利用しない。"),
                 ("旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。", "旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v23・v24・v25 の exec・ready・実送信の命令は再実行しない。"), ("その時点の v21 のソース", "その時点の v27 のソース"), ("dev_trials_v21", "dev_trials_v27"), ("posthoc_additions_v21", "posthoc_additions_v27")):
        t = t.replace(x, y)
    check_normal(t, "resume", "RESUME.md")
    p.write_text(t, encoding="utf-8")


_write_resume21 = B.write_resume
B.write_resume = write_resume
prereg_sha, now, file_sha16, sig16, loaded_versions, versions_changed, rel_root = B.prereg_sha, B.now, B.file_sha16, B.sig16, B.loaded_versions, B.versions_changed, B.rel_root
group_descriptions = B.group_descriptions


def posthoc_add(entry):
    if not POSTHOC.exists():
        V.jdump(POSTHOC, {"version": "posthoc-pw-v27", "rule": "事前登録（prereg_v27.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []})
    return B.posthoc_add(entry)


def cmd_init(a=None):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V27-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v27.json")
    m = ss["v26_manifest_vs_now"]
    pv = "doc/research/spatial_consensus/step2_v2/pref_weights/v27/protocol/"
    st.update(outputs=["protocol/request_pw_v27_2026-12-23.md", "protocol/start_state_pw_v27.json", "protocol/evaluator_only/docs_at_start_pw_v27.json.gz", "protocol/uncommitted_at_start.txt", "protocol/prereg_v27.json", "protocol/prereg_v27.sha256"],
              changed_files=[pv + "v27_protocol.py", pv + "write_prereg_v27.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v26 まで）", f"v26 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN27.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


SUB = {"noanno": "cmp", "compare": "cmp", "tables": "floor", "floor": "floor", "u10": "end", "endcheck": "end", "manifest": "end"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(set(SUB) | {"init", "progress"}))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "progress":
        return cmd_progress(a)
    import importlib
    return importlib.import_module(f"spatial_step2_pw_v27_{SUB[a.cmd]}").COMMANDS[a.cmd](a)


if __name__ == "__main__":
    sys.modules.setdefault("spatial_step2_pw_v27", sys.modules["__main__"])
    main()
