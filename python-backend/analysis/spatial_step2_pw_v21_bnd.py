"""pw-dev-v21: 情報境界と保存処理（依頼【1】。V21-1）。研究 API を使わない。

  boundary … (1) v20 の trace（PH20-5）の、評価側の識別値が通常領域の保存物・標準出力に出る経路を、旧版のソースの静的な確認で特定する（旧版は再実行しない）
             (2) 別版の再生成: v20 の回帰の計算（関数だけを呼ぶ。保存・出力はしない）の結果を、保存の前に評価側の詳細と通常領域の集計に分ける
             (3) 書き込みの前の検査の違反対照（通常領域の関数に、識別値つきの内容を渡す。砂場の保存先で行い、実際の記録には書かない）
             (4) 走査の正常対照（v21 の通常領域）と違反対照（13 形式。評価側の一時領域）。時点は生成直後・再開後・最終保存後
             (5) PH20-6（開始時の差分）・PH20-8（ソースの写しの中の一致の登録）の確認
"""
import gzip
import hashlib
import json
import lzma
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v21 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402
from plaza_backend.consensus_w21 import boundary21 as B21  # noqa: E402

V = M.V
ROOT = M.ROOT
FILES_B = M.FILES + (__file__,)
IMPL_B = ("python-backend/analysis/spatial_step2_pw_v21.py", "python-backend/analysis/spatial_step2_pw_v21_bnd.py", "python-backend/plaza_backend/consensus_w21/__init__.py", "python-backend/plaza_backend/consensus_w21/boundary21.py")
TRACE20 = HERE / "spatial_step2_pw_v20_trace.py"
RUN20 = M.OUT20 / "runs" / "pw-v20-20261222a"
TMP1 = M.TMP / "v1_boundary"
FORMS = ("saved_json_value", "saved_json_key", "stdout_log", "progress", "exception_text", "resume_record", "resume_state", "gz_json", "xz_json", "tar_xz_member", "diff_text", "conditions_json", "source_snapshot")
WRITE_GUARDS = ("save_result", "conditions", "source_snapshot", "dev_trial", "posthoc", "progress_findings", "progress_error", "stdout", "write_once", "resume")

COND = {
    "request": "【1】（IMP-01・IMP-05）",
    "purpose": "PH20-5 の再生成の経路を特定し、別版で保存の前に評価側の詳細と通常領域の集計を分ける。標準出力・進捗・例外・再開用の記録・圧縮保存物・差分・条件書・ソースの写しを走査の対象にし、正常対照と違反対照で確かめる。PH20-6・PH20-8 の既知の一致の扱いを確かめる",
    "materials": {"old_code": "python-backend/analysis/spatial_step2_pw_v20_trace.py（読むだけ。trace の命令は実行しない。回帰の計算の関数 regression_v19 だけを呼ぶ。この関数は保存も出力もしない）",
                  "v20_saved": ["runs/pw-v20-20261222a/v3/v3_trace.redacted.json（通常領域。PH20-5 で置いた件数だけの版）", "runs/pw-v20-20261222a/evaluator_only/v3/（評価側。読むだけ）"],
                  "markers": "v20 までの目印＋v18〜v20 の評価側の模擬の識別値＋v21 の接頭辞と評価側の資料の識別値＋1〜7 班の説明文・見出し。目印の文字列は記録に書かない（番号とハッシュだけ）",
                  "public_private": "評価側: 識別値の一覧・条件ごとの値・違反対照のファイル・止めた内容（evaluator_only/）。通常領域: 件数・位置・ハッシュ"},
    "denominators": {"static_paths": "旧版のソースで、識別値の一覧を作る文・通常領域へ保存する文・標準出力へ出す文の 3 か所", "regen_cells": "v19 の C5 第 1 巡・C1 第 2 巡 × CS0・CS1 × A・B・E ＝ 12 区画",
                     "write_guards": list(WRITE_GUARDS), "scan_forms": list(FORMS), "stages": ["生成直後", "再開後", "最終保存後"], "marker_kinds": ["v18〜v20 の評価側の模擬の識別値", "v21 の接頭辞", "班の説明文", "模擬の私的資料の目印"]},
    "expected": {"static": "3 か所とも見つかる（PH20-5 の経路が旧版のソースに残っている）", "regen": "通常領域の集計に一致 0・標準出力で止めた行 0。区画ごとの same_as_saved・充足数・人物ごとの件数が v20 の件数だけの版と同じ",
                 "write_guards": "10 種の全てで通常領域に書かずに止まる（または件数だけの文に替わる）。砂場の通常領域の走査で一致 0", "scan_violation": "13 形式の全てを検出", "scan_normal": "3 時点の全てで一致 0（既知の登録を使わない）",
                 "resume": "評価側の保存の後・通常領域の保存の前で止めた子プロセスの再開で、通常領域の集計が中断なしと同じ。再計算をしない（評価側の保存を再利用）",
                 "ph20_6": "v20 の移した差分の圧縮ファイルのハッシュが参照の記録と同じで、展開後のハッシュが元と同じ。v21 の開始時の差分に評価側の保存先のパスがない",
                 "ph20_8": "v20 の登録の規則では、.py の写しの中の識別値は既知になり、班の説明文・.py 以外の中身は未知のまま。v21 の検査では .py の写しの中の識別値も書く前に止まる。v21 のソースの写しに一致 0"},
    "criteria": ["B1 旧版のソースに、識別値の一覧を通常領域の保存と標準出力へ渡す経路がある（静的な確認。旧版は再実行しない）", "B2 v20 の通常領域に識別値つきの保存物がなく、件数だけの版と評価側の全体がある",
                 "B3 別版の再生成で、通常領域の集計に一致がなく、値が v20 の件数だけの版と同じ（12 区画）", "B4 書き込みの前の検査の違反対照が 10 種とも止まり、砂場の通常領域に一致がない",
                 "B5 走査の違反対照 13 形式を全て検出する", "B6 目印の種類ごとの違反対照を全て検出する", "B7 正常対照（生成直後）: v21 の通常領域・圧縮保存物・差分に一致がない（既知の登録なし）",
                 "B8 再開後: 再開の出力が中断なしと同じで、再開の後の走査に一致がない", "B9 PH20-6: v20 の移した差分のハッシュが合い、v21 の開始時の差分に評価側の保存先のパスがない",
                 "B10 PH20-8: v20 の規則の範囲を違反対照で確かめ（説明文・.py 以外は未知）、v21 は .py の写しの中の識別値も止める。v21 のソースの写しに一致がない", "B11 最終保存後: 結果を保存した後の再走査に一致がない"],
    "run_version": "条件を書いた時点の v21 のソースの写し（V21-1_boundary.sources.json.gz）と version_key_at_fix",
    "not_claimed": "無送信の保存物と出力の確認。外部送信の有無は対象外（v20 の結果書のとおり、外部送信の発生を示す記録はない）",
}


def _sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def static_paths():
    """旧版のソースの静的な確認（行番号と行のハッシュ。行の文字は記録しない）。"""
    lines = TRACE20.read_text(encoding="utf-8").splitlines()
    key = lambda *ws: [{"lineno": i + 1, "line_sha16": _sha(ln)[:16]} for i, ln in enumerate(lines) if all(w in ln for w in ws)]  # noqa: E731
    return {"file": M.rel_root(TRACE20), "file_sha16": M.file_sha16(TRACE20),
            "ids_list_built": key('"newly_met": [r["id"]', '"lost": [r["id"]'),                      # 識別値の一覧を作る
            "ids_into_normal_summary": key('out["regression_v19"]', '["lost"]', '["newly_met"]'),    # 通常領域に書く要約へ入れる
            "normal_save": key('u.save("v3/v3_trace.json"'),                                         # 通常領域へ保存
            "stdout_print": key("print(json.dumps(", '"regression_v19"')}                           # 標準出力


def person_of_factory(TR):
    ann = TR.CF.annotations()
    m = {}
    for a in ann.values():
        for c in a["conditions"]:
            m[c["id"]] = c["person"]
    return lambda i: m.get(i, "?")


def _noclobber(p, obj):
    """確定した出力は上書きしない（同じ内容ならそのまま、違えば *.rerunN.json）。戻り値: 書いた・既にあるパス。"""
    canon = lambda x: json.dumps(json.loads(json.dumps(x, ensure_ascii=False, default=str)), ensure_ascii=False, sort_keys=True)  # noqa: E731
    q, n = p, 0
    while q.exists():
        if canon(V.load(q)) == canon(obj):
            return q
        n += 1
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
    V.jdump(q, obj)
    return q


def regen(base_run, crash=None, reuse=True):
    """別版の再生成（再開できる）。base_run の下に、evaluator_only/v1/v1_regression_v19.json（評価側の詳細）と v1/v1_regression_public.json（通常領域の集計）を書く。"""
    base_run = Path(base_run)
    st_p = base_run / "v1" / "regen_state.json"
    ev_p = base_run / "evaluator_only" / "v1" / "v1_regression_v19.json"
    pub_p = base_run / "v1" / "v1_regression_public.json"
    st = V.load(st_p) if st_p.exists() else {"step": "start"}
    recomputed = False
    if st.get("eval_file"):
        ev_p = ev_p.with_name(st["eval_file"])
    if reuse and st.get("step") in ("eval_saved", "done") and ev_p.exists() and _sha(ev_p.read_bytes()) == st.get("eval_sha256"):
        ev = V.load(ev_p)["cells"]
        pub = V.load(ev_p)["public_summary_source"]
    else:
        _a = sys.argv[:]
        sys.argv = [sys.argv[0]]
        import spatial_step2_pw_v20_trace as TR  # noqa: E402  関数だけを使う（trace の命令は呼ばない）
        sys.argv = _a
        reg, same_all = TR.regression_v19()
        pub, ev = B21.split_regression21(reg, person_of_factory(TR))
        recomputed = True
        ev_p = _noclobber(ev_p, {"kind": "regression_v19_evaluator_detail", "cells": ev, "public_summary_source": pub, "same_all": same_all})
        V.jdump(st_p, {"step": "eval_saved", "eval_sha256": _sha(ev_p.read_bytes()), "n_cells": len(ev), "eval_file": ev_p.name})
    if crash == "after_eval_save":
        os._exit(23)
    txt = json.dumps(pub, ensure_ascii=False)
    hs = M.hit_indexes(txt)
    if hs:
        raise M.BoundaryBlocked(f"regen: 通常領域の集計に一致 {len(hs)} 種")
    pub_p = _noclobber(pub_p, {"kind": "regression_v19_public_summary", "n_cells": len(pub), "cells": pub})
    V.jdump(st_p, dict(V.load(st_p), step="done", public_sha256=_sha(pub_p.read_bytes()), public_file=pub_p.name))
    return {"recomputed": recomputed, "n_cells": len(pub), "public": pub, "public_path": pub_p}


def child_main(argv):
    """子プロセス（中断と再開の確認）。標準出力は検査つき。"""
    base, crash = argv[0], (argv[1] if len(argv) > 1 and argv[1] != "-" else None)
    g = M.StdoutGuard(sys.stdout, "stdout", record=False)
    sys.stdout = g
    r = regen(base, crash=crash)
    print(json.dumps({"recomputed": r["recomputed"], "n_cells": r["n_cells"], "public_sha16": _sha(json.dumps(r["public"], ensure_ascii=False, sort_keys=True))[:16]}, ensure_ascii=False))
    g.close_guard()
    sys.stdout = g.inner
    print(json.dumps({"stdout_blocked": g.n_blocked}))


def child(base, crash=None):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "child", str(base), crash or "-"], capture_output=True, text=True, cwd=HERE.parent, env=env)
    return {"returncode": r.returncode, "stdout": r.stdout, "stderr_tail": "\n".join(x for x in r.stderr.splitlines() if "findfont" not in x)[-300:] or None}


def normal_scan(tag, extra_text=None):
    """v21 の通常領域の走査（run・protocol。圧縮保存物は展開して走査）。差分の文も走査する。既知の登録は使わない。"""
    mk_ = M.markers()
    tmp = TMP1 / f"scan_{tag}"
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp)
    sc = B21.scan_scopes21({"v21_run": {"root": M.RUN21}, "v21_protocol": {"root": M.PROT}}, mk_, tmp)
    diff = subprocess.run(["git", "diff", "HEAD", "--", "doc/research", "doc/thesis_draft", "python-backend"], capture_output=True, text=True, cwd=ROOT).stdout
    dh = B21.scan_text21(diff, mk_, "git diff HEAD（追跡中の変更）")
    patch = (M.PROT / "uncommitted_at_start.patch").read_text(encoding="utf-8")
    ph = B21.scan_text21(patch, mk_, "protocol/uncommitted_at_start.patch")
    code = []
    for f in sorted((HERE.parent / "plaza_backend" / "consensus_w21").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v21*.py")) + sorted((HERE.parent / "tests").glob("test_spatial_step2_pw_w21*.py")):
        code += B21.scan_text21(f.read_text(encoding="utf-8"), mk_, M.rel_root(f))
    xt = B21.scan_text21(extra_text, mk_, "extra") if extra_text else []
    n = sum(v["n_hits"] + v["n_compressed_hits"] for v in sc["scopes"].values()) + len(dh) + len(ph) + len(code) + len(xt)
    return {"tag": tag, "n_markers": len(mk_), "scopes": {k: {q: v[q] for q in ("n_files_scanned", "n_hits", "n_compressed_members", "compressed_scanned", "n_compressed_hits")} for k, v in sc["scopes"].items()},
            "hits": {k: [{q: h.get(q) for q in ("path", "where", "marker_index")} for h in v["hits"] + v["compressed_hits"]] for k, v in sc["scopes"].items()},
            "diff": {"bytes": len(diff), "n_hits": len(dh)}, "start_patch": {"bytes": len(patch), "n_hits": len(ph)}, "v21_code": {"n_hits": len(code), "files": sorted({h["path"] for h in code})}, "extra_text_hits": len(xt), "n_hits_total": n}


class Sandbox:
    """書き込みの前の検査の違反対照のための砂場（M の保存先を一時領域へ向ける。実際の記録には書かない。止めた内容は評価側の保存先の controls/ へ）。"""

    def __init__(self, root):
        self.root = Path(root)

    def __enter__(self):
        self.keep = {k: getattr(M, k) for k in ("RUN21", "PROT", "EVAL_DIR", "EVAL_PROT", "PROGRESS", "POSTHOC", "DEVTRIALS")}
        M.RUN21 = self.root / "runs"
        M.PROT = self.root / "protocol"
        M.EVAL_DIR = self.keep["EVAL_DIR"] / "controls" / "sandbox_eval"
        M.EVAL_PROT = self.keep["EVAL_PROT"]
        M.PROGRESS = M.RUN21 / "progress.json"
        M.POSTHOC = M.PROT / "posthoc_additions_v21.json"
        M.DEVTRIALS = M.PROT / "dev_trials_v21.jsonl"
        return self

    def __exit__(self, *a):
        for k, v in self.keep.items():
            setattr(M, k, v)
        return False


def write_guard_controls(marker):
    """通常領域へ書く関数に、識別値つきの内容を渡す（v20 の trace と同じ形の要約を含む）。戻り値: {種類: 止まったか}。"""
    res = {}
    bad = {"regression_v19": {"C5|CS0|round1|A": {"same_as_saved": True, "lost": [], "newly_met": [marker]}}}
    sb = TMP1 / "sandbox"
    if sb.exists():
        import shutil
        shutil.rmtree(sb)

    def blocked(fn):
        try:
            fn()
        except M.BoundaryBlocked:
            return True
        return False
    with Sandbox(sb):
        M.RUN21.mkdir(parents=True, exist_ok=True)
        res["save_result"] = blocked(lambda: M.save_result("v3/v3_trace.json", bad))
        res["conditions"] = blocked(lambda: M.conditions("CTRL", {"expected": bad}))
        src = sb / "ctrl_src.py"
        src.write_text(f"IDS = ['{marker}']\n", encoding="utf-8")
        res["source_snapshot"] = blocked(lambda: M.snapshot_sources(M.PROT / "conditions" / "CTRL.sources.json.gz", [src]))
        src.unlink()
        res["dev_trial"] = blocked(lambda: M.dev_trial("CTRL", "試し", bad))
        res["posthoc"] = blocked(lambda: M.posthoc_add({"id": "CTRL-1", "finding": f"喪失 {marker}"}))
        res["write_once"] = blocked(lambda: M.write_once(M.PROT / "ctrl_once.json", bad))
        M.progress_update("CTRL", "running", findings=[f"喪失した条件 {marker}", "公開の文だけ"])
        M.progress_update("CTRL", "failed", error=f"KeyError: '{marker}'")
        pg = M.PROGRESS.read_text(encoding="utf-8")
        res["progress_findings"] = not U10.scan_text(json.dumps(V.load(M.PROGRESS)["units"]["CTRL"].get("findings"), ensure_ascii=False), [marker]) and "公開の文だけ" in pg
        res["progress_error"] = not U10.scan_text(json.dumps(V.load(M.PROGRESS)["units"]["CTRL"].get("error"), ensure_ascii=False), [marker])
        import io
        buf = io.StringIO()
        g = M.StdoutGuard(buf, "stdout")
        g.write("OK 基準\n")
        g.write(json.dumps(bad, ensure_ascii=False) + "\n")
        g.write(f"途中で切れた行 {marker}")
        g.close_guard()
        res["stdout"] = g.n_blocked == 2 and not U10.scan_text(buf.getvalue(), [marker]) and "OK 基準" in buf.getvalue()
        keep_units = M.UNITS
        M.UNITS = [("CTRL", f"題 {marker}", [], "cmd")]
        res["resume"] = blocked(M.write_resume)
        M.UNITS = keep_units
        mk_ = M.markers()
        sc = B21.scan_scopes21({"sandbox_normal": {"root": sb, "exclude_parts": ()}}, mk_, TMP1 / "scan_sandbox")
    n_files = sc["scopes"]["sandbox_normal"]["n_files_scanned"]
    return res, {"sandbox_normal_files_scanned": n_files, "sandbox_normal_hits": sc["scopes"]["sandbox_normal"]["n_hits"] + sc["scopes"]["sandbox_normal"]["n_compressed_hits"]}


def scan_violation_controls(marker, d):
    files = B21.make_violation_files21(d, marker)
    mk_ = M.markers()
    sc = B21.scan_scopes21({"violation": {"root": d, "exclude_parts": ()}}, mk_, TMP1 / "scan_violation")
    hit_paths = {h["path"] for h in sc["scopes"]["violation"]["hits"]} | {h["path"] for h in sc["scopes"]["violation"]["compressed_hits"]}
    per = {}
    for form, p in files.items():
        rel = str(Path(p).relative_to(d))
        per[form] = any(x == rel or x.startswith(rel + "!") for x in hit_paths) or bool(B21.scan_text21(Path(p).read_text(encoding="utf-8"), mk_, rel) if p.endswith((".patch", ".log", ".md")) else False)
    return per


def marker_kind_controls():
    """目印の種類ごとに 1 つ選び、通常領域の形の JSON に入れて検出されるか（評価側の一時領域）。"""
    kinds = {"v18〜v20 の評価側の模擬の識別値": ["Y-" + "c2"],
             "v21 の接頭辞": ["EXP" + "21-"], "班の説明文": M.group_descriptions()[:1], "模擬の私的資料の目印": ["private_image" + ":"]}
    out = {}
    for k, ms in kinds.items():
        if not ms:
            out[k] = None
            continue
        txt = json.dumps({"note": f"… {ms[0]} …"}, ensure_ascii=False)
        out[k] = bool(M.hit_indexes(txt))
    return out


def ph20_6():
    ptr = V.load(M.OUT20 / "protocol" / "uncommitted_at_start.patch.pointer.json")
    xz = ROOT / ptr["relocated_to"]
    ok_xz = xz.exists() and _sha(xz.read_bytes()) == ptr["relocated_sha256"]
    ok_rt = ok_xz and _sha(lzma.decompress(xz.read_bytes())) == ptr["original_sha256"]
    patch = (M.PROT / "uncommitted_at_start.patch").read_text(encoding="utf-8")
    paths = [ln.split(" b/", 1)[0][len("diff --git a/"):] for ln in patch.splitlines() if ln.startswith("diff --git ")]
    return {"v20_pointer_ok": ok_xz, "v20_roundtrip_ok": ok_rt, "v20_original_absent_in_normal": not (M.OUT20 / "protocol" / "uncommitted_at_start.patch").exists(),
            "v21_start_patch": {"bytes": len(patch.encode("utf-8")), "n_diffs": len(paths), "n_evaluator_only_paths": sum(1 for p in paths if "evaluator_only" in p), "n_v21_paths": sum(1 for p in paths if "/v21/" in p)}}


def ph20_8(marker):
    """v20 の登録の規則（spatial_step2_pw_v20_end.code_copy_registry）の範囲を違反対照で確かめ、v21 の検査と比べる。"""
    _a = sys.argv[:]
    sys.argv = [sys.argv[0]]
    import spatial_step2_pw_v20_end as EN20  # noqa: E402  読むだけ（規則の関数だけを使う）
    sys.argv = _a
    mk20 = EN20.markers20()
    d = M.EVAL_DIR / "controls" / "ph20_8"
    d.mkdir(parents=True, exist_ok=True)
    desc = M.group_descriptions()[0]
    cases = {"py_copy_with_eval_id": ("a.sources.json.gz", {"python-backend/analysis/x.py": f"IDS = ['{marker}']\n"}),
             "py_copy_with_group_description": ("b.sources.json.gz", {"python-backend/analysis/x.py": f"TEXT = '''{desc}'''\n"}),
             "non_py_member_with_eval_id": ("c.sources.json.gz", {"python-backend/analysis/x.py": "A = 1\n", "doc/notes.json": json.dumps({"id": marker})})}
    out = {}
    for name, (fn, body) in cases.items():
        p = d / fn
        p.write_bytes(gzip.compress(json.dumps(body, ensure_ascii=False).encode("utf-8")))
        hits = U16.raw_scan(d, mk20, exclude_parts=())["hits"]
        hits = [dict(h, path=str(d / h["path"])) for h in hits if h["path"] == fn]
        reg = EN20.code_copy_registry(hits, mk20)
        adj = U16.adjudicate(hits, reg)
        blocked21 = False
        try:
            for k, t in body.items():
                M.check_normal(t, "control_ph20_8", f"{name}:{k}", body={"case": name})
        except M.BoundaryBlocked:
            blocked21 = True
        out[name] = {"v20_hits": len(hits), "v20_known": len(adj["known"]), "v20_unknown": len(adj["unknown"]), "v21_blocked_before_write": blocked21}
    snaps = sorted((M.PROT / "conditions").glob("*.sources.json.gz"))
    mk_ = M.markers()
    n_snap_hits = sum(len(U10.scan_file(p, mk_, M.PROT)) for p in snaps)
    return {"cases": out, "v21_snapshots": {"n": len(snaps), "n_hits": n_snap_hits, "registry_used": False}}


def cmd_boundary(a):
    M.conditions("V21-1_boundary", COND)
    with M.Unit("V21-1_boundary", files=FILES_B, impl_files=IMPL_B, implemented="通常領域へ書く前の検査（spatial_step2_pw_v21.py）・保存の前の分離と圧縮保存物の走査（boundary21）・別版の再生成", expect_incidents=True) as u:
        crit, out = {}, {}
        TMP1.mkdir(parents=True, exist_ok=True)
        marker = "X-" + "c1"                                                                     # v20 の評価側の模擬の識別値の一つ（語を分けて組み立てる。記録には書かない）
        assert M.hit_indexes(marker), "違反対照の目印が目印の一覧にない"
        # (1) 旧版の静的な確認
        sp = static_paths()
        out["static_paths"] = sp
        crit[COND["criteria"][0]] = all(len(sp[k]) >= 1 for k in ("ids_list_built", "ids_into_normal_summary", "normal_save", "stdout_print"))
        # (2) v20 の保存物の現状
        red = V.load(RUN20 / "v3" / "v3_trace.redacted.json")
        red_hits = M.hit_indexes((RUN20 / "v3" / "v3_trace.redacted.json").read_text(encoding="utf-8"), allow_phrase=True)
        out["v20_saved"] = {"normal_file_with_ids_exists": (RUN20 / "v3" / "v3_trace.json").exists(), "redacted_hits": len(red_hits), "evaluator_full_exists": (RUN20 / "evaluator_only" / "v3" / "v3_trace.full.json").exists(),
                            "evaluator_full_sha_matches_redaction_record": _sha((RUN20 / "evaluator_only" / "v3" / "v3_trace.full.json").read_bytes()) == red["redaction"]["from_sha256"]}
        crit[COND["criteria"][1]] = (not out["v20_saved"]["normal_file_with_ids_exists"]) and not red_hits and out["v20_saved"]["evaluator_full_exists"] and out["v20_saved"]["evaluator_full_sha_matches_redaction_record"]
        # (3) 別版の再生成（実際の保存先。通常領域の集計は save_result の検査も通す）
        inc0 = len(M.INCIDENTS)
        r = regen(M.RUN21)
        pub = r["public"]
        print(json.dumps({"regression_v19": pub}, ensure_ascii=False)[:1500])                      # v20 と同じ場所での標準出力（集計だけ。検査つき）
        u.outputs.append({"path": f"runs/{M.RUN_ID}/v1/{r['public_path'].name}", "how": "regen"})
        cmp_ = {c: {"same_as_saved": pub[c]["same_as_saved"] == red["regression_v19"][c]["same_as_saved"], "n_met_next": pub[c]["artificial_conditions"]["n_met_next"] == red["regression_v19"][c]["n_met_next"],
                    "newly_met": pub[c]["artificial_conditions"]["n_newly_met_by_person"] == (red["regression_v19"][c].get("newly_met_count_by_person") or {}),
                    "lost": pub[c]["artificial_conditions"]["n_lost_by_person"] == (red["regression_v19"][c].get("lost_count_by_person") or {})} for c in pub}
        pub_txt = r["public_path"].read_text(encoding="utf-8")
        out["regen"] = {"n_cells": len(pub), "recomputed": r["recomputed"], "public_hits": len(M.hit_indexes(pub_txt)), "incidents_during_regen": len(M.INCIDENTS) - inc0, "same_as_v20_redacted": sum(all(v.values()) for v in cmp_.values()),
                        "same_all_as_v19_saved": all(v["same_as_saved"] for v in pub.values()), "public_sha16": _sha(json.dumps(pub, ensure_ascii=False, sort_keys=True))[:16]}
        crit[COND["criteria"][2]] = len(pub) == 12 and out["regen"]["public_hits"] == 0 and out["regen"]["incidents_during_regen"] == 0 and out["regen"]["same_as_v20_redacted"] == 12
        # (7) 正常対照（生成直後）
        s1 = normal_scan("after_generation")
        out["scan_after_generation"] = {k: s1[k] for k in ("scopes", "diff", "start_patch", "v21_code", "n_hits_total")}
        crit[COND["criteria"][6]] = s1["n_hits_total"] == 0
        n_normal_incidents = len(M.INCIDENTS)
        # (4) 書き込みの前の検査の違反対照
        wg, sbx = write_guard_controls(marker)
        out["write_guards"] = {"blocked": wg, "n": len(wg), "n_blocked": sum(1 for v in wg.values() if v), **sbx}
        crit[COND["criteria"][3]] = set(wg) == set(WRITE_GUARDS) and all(wg.values()) and sbx["sandbox_normal_hits"] == 0
        # (5) 走査の違反対照
        vd = M.EVAL_DIR / "controls" / "scan_forms"
        per = scan_violation_controls(marker, vd)
        out["scan_violation"] = {"per_form": per, "n": len(per), "n_detected": sum(1 for v in per.values() if v)}
        crit[COND["criteria"][4]] = set(per) == set(FORMS) and all(per.values())
        # (6) 目印の種類
        mkc = marker_kind_controls()
        out["marker_kinds"] = mkc
        crit[COND["criteria"][5]] = all(v is True for v in mkc.values())
        # (8) 再開後
        sb = TMP1 / "resume_run"
        if sb.exists():
            import shutil
            shutil.rmtree(sb)
        c1 = child(sb, "after_eval_save")
        mid = {"eval_saved": (sb / "evaluator_only" / "v1" / "v1_regression_v19.json").exists(), "public_saved": (sb / "v1" / "v1_regression_public.json").exists(), "state": V.load(sb / "v1" / "regen_state.json")["step"] if (sb / "v1" / "regen_state.json").exists() else None}
        c2 = child(sb)
        last = lambda s: json.loads([ln for ln in s.splitlines() if ln.startswith("{")][-2]) if len([ln for ln in s.splitlines() if ln.startswith("{")]) >= 2 else {}  # noqa: E731
        res2 = last(c2["stdout"])
        pub2 = V.load(sb / "v1" / "v1_regression_public.json")["cells"] if (sb / "v1" / "v1_regression_public.json").exists() else None
        sc_r = B21.scan_scopes21({"resume_normal": {"root": sb}}, M.markers(), TMP1 / "scan_resume")
        child_out_hits = len(M.hit_indexes(c1["stdout"] + c2["stdout"]))
        s2 = normal_scan("after_resume")
        out["resume"] = {"returncodes": [c1["returncode"], c2["returncode"]], "mid": mid, "resumed_without_recompute": res2.get("recomputed") is False, "same_public_as_uninterrupted": pub2 == pub,
                         "resume_normal_hits": sc_r["scopes"]["resume_normal"]["n_hits"] + sc_r["scopes"]["resume_normal"]["n_compressed_hits"], "child_stdout_hits": child_out_hits, "scan_after_resume_hits": s2["n_hits_total"],
                         "stderr": [c1["stderr_tail"], c2["stderr_tail"]]}
        crit[COND["criteria"][7]] = (c1["returncode"] == 23 and c2["returncode"] == 0 and mid == {"eval_saved": True, "public_saved": False, "state": "eval_saved"} and out["resume"]["resumed_without_recompute"]
                                     and out["resume"]["same_public_as_uninterrupted"] and out["resume"]["resume_normal_hits"] == 0 and child_out_hits == 0 and s2["n_hits_total"] == 0)
        # (9) PH20-6
        p6 = ph20_6()
        out["ph20_6"] = p6
        crit[COND["criteria"][8]] = p6["v20_pointer_ok"] and p6["v20_roundtrip_ok"] and p6["v20_original_absent_in_normal"] and p6["v21_start_patch"]["n_evaluator_only_paths"] == 0
        # (10) PH20-8
        p8 = ph20_8(marker)
        out["ph20_8"] = p8
        c8 = p8["cases"]
        crit[COND["criteria"][9]] = (c8["py_copy_with_eval_id"]["v20_known"] >= 1 and c8["py_copy_with_eval_id"]["v20_unknown"] == 0 and c8["py_copy_with_group_description"]["v20_unknown"] >= 1 and c8["non_py_member_with_eval_id"]["v20_unknown"] >= 1
                                     and all(v["v21_blocked_before_write"] for v in c8.values()) and p8["v21_snapshots"]["n_hits"] == 0)
        out["incidents"] = {"during_normal_phases": n_normal_incidents, "during_controls": len(M.INCIDENTS) - n_normal_incidents}
        u.criteria = crit
        p = u.save("v1/v1_boundary.json", M.head("V21-1_boundary", "boundary_and_save_guards", FILES_B, criteria=dict(crit), **out))
        # (11) 最終保存後
        s3 = normal_scan("after_final_save")
        crit[COND["criteria"][10]] = s3["n_hits_total"] == 0 and n_normal_incidents == 0
        u.save("verification/boundary_scan_after_save.json", M.head("V21-1_boundary", "scan_after_final_save", FILES_B, after=M.rel_root(p), scan={k: s3[k] for k in ("scopes", "diff", "start_patch", "v21_code", "n_hits_total")}, hits=s3["hits"],
                                                                 normal_phase_incidents=n_normal_incidents, criterion=crit[COND["criteria"][10]]))
        u.criteria = crit
        u.findings = [f"旧版の経路 {sum(len(sp[k]) for k in ('ids_into_normal_summary', 'normal_save', 'stdout_print'))} か所", f"再生成 {len(pub)} 区画・通常領域の一致 {out['regen']['public_hits']}",
                      f"書き込みの前の検査 {out['write_guards']['n_blocked']}/{out['write_guards']['n']}・走査の違反対照 {out['scan_violation']['n_detected']}/{out['scan_violation']['n']}",
                      f"正常対照の一致: 生成直後 {s1['n_hits_total']}・再開後 {s2['n_hits_total']}・最終保存後 {s3['n_hits_total']}"]
        u.unverified = ["実 LLM の応答を保存する経路（実行していない）", "v20 以前の run の再生成（旧版は再実行しない）"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("regen", "write_guards", "scan_violation", "marker_kinds", "resume", "ph20_6", "ph20_8", "incidents")}, ensure_ascii=False, default=str)[:4000])


COMMANDS = {"boundary": cmd_boundary}

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
