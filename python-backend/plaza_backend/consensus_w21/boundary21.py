"""情報境界の補助（pw-boundary-v21、開発版・未採用）。評価側の目印は引数で受け取り、このモジュールは持たない。

v20 からの差（依頼【1】）:
  1. 評価の結果を、保存の前に「評価側の詳細」と「通常領域の集計」に分ける（split_regression21・count_ids21）。
     v20 の trace は、回帰の結果の中の評価側の識別値の一覧を通常領域の保存物と標準出力に出していた（PH20-5。v20 は保存の後で移した）
  2. 圧縮保存物（.gz・.xz・.tar.*）を展開して走査する（expand21）。差分の文（git diff）も走査の対象にする（scan_text21）
  3. 走査の結果は、目印の文字列を含めずに返す（位置・目印の番号・ファイルのハッシュ）
"""
import gzip
import hashlib
import io
import json
import lzma
import tarfile
from pathlib import Path

from ..consensus_w15 import u10_15 as U15
from ..consensus_w16 import u10_16 as U16
from . import BOUNDARY21_VERSION

TEXT_SUFFIXES = (".json", ".jsonl", ".md", ".txt", ".py", ".patch", ".log", ".csv", ".sha256", ".svg")
PRIVATE_PARTS21 = ("evaluator_only", "persona_and_evaluator_only")     # 通常領域に含めない保存先（評価側・本人役の私的資料）


def count_ids21(ids, person_of):
    """識別値の一覧を、人物ごとの件数に替える（識別値は返さない）。person_of: fn(識別値) → 人物。"""
    out = {}
    for x in ids:
        q = person_of(x)
        out[q] = out.get(q, 0) + 1
    return out


def split_regression21(reg, person_of):
    """v19 の回帰の結果（区画ごと）を、通常領域の集計と評価側の詳細に分ける。集計には識別値・条件ごとの値を入れない。"""
    pub, ev = {}, {}
    for cell, v in reg.items():
        ac = v["artificial_conditions"]
        pub[cell] = {"same_as_saved": v["same_as_saved"], "chosen_ops_text": v.get("chosen_ops_text"), "focus_improvement": v.get("focus_improvement"), "acceptance": v.get("acceptance"),
                     "artificial_conditions": {"n": ac["n"], "n_met_next": ac["n_met_next"], "n_newly_met_by_person": count_ids21(ac["newly_met"], person_of), "n_lost_by_person": count_ids21(ac["lost"], person_of),
                                               "n_unmet_next": len(ac.get("unmet_next") or [])}}
        ev[cell] = v
    return pub, ev


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def expand21(root, tmp, exclude_parts=PRIVATE_PARTS21):
    """root 以下の圧縮保存物（.xz・.tar.xz・.tar.gz・.tgz）を tmp に展開する（.gz は走査の関数が直接読む）。戻り値: [{archive, member, path}]。画像などは展開しない。"""
    root, tmp = Path(root), Path(tmp)
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(x in p.relative_to(root).parts for x in exclude_parts):
            continue
        rel = str(p.relative_to(root))
        name = p.name
        if name.endswith((".tar.xz", ".tar.gz", ".tgz")):
            with tarfile.open(p, "r:*") as tf:
                for m in tf.getmembers():
                    if not m.isfile() or m.name.startswith(("/", "..")) or ".." in Path(m.name).parts:
                        continue
                    if not m.name.endswith(TEXT_SUFFIXES + (".gz",)):
                        continue
                    dst = tmp / (rel + "!") / m.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(tf.extractfile(m).read())
                    out.append({"archive": rel, "member": m.name, "path": str(dst)})
        elif name.endswith(".xz"):
            inner = name[:-3]
            if not inner.endswith(TEXT_SUFFIXES):
                continue
            dst = tmp / (rel + "!") / inner
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(lzma.decompress(p.read_bytes()))
            out.append({"archive": rel, "member": inner, "path": str(dst)})
    return out


def scan_tree21(root, markers, exclude_parts=PRIVATE_PARTS21, extra_files=()):
    """u10_16.raw_scan と同じ範囲・判定（.gz は中身を読む）。"""
    return U16.raw_scan(root, markers, exclude_parts=exclude_parts, extra_files=extra_files)


def scan_text21(text, markers, label):
    """文（標準出力の記録・差分・例外の文など）の走査。戻り値: [{path, where, marker_index, value_sha256}]。"""
    return [{"path": label, "where": "<raw>", "marker_index": i, "value_sha256": _sha(text.encode("utf-8"))} for i in sorted(U15.scan_text(text, markers))]


def scan_scopes21(scopes, markers, tmp):
    """scopes: {名前: {root, exclude_parts, extra_files}}。各範囲について、そのままの走査と、圧縮保存物を展開した走査を行う。"""
    res = {}
    for name, sc in scopes.items():
        ex = tuple(sc.get("exclude_parts", PRIVATE_PARTS21))
        r = scan_tree21(sc["root"], markers, exclude_parts=ex, extra_files=sc.get("extra_files", ()))
        t = Path(tmp) / f"expand_{name}"
        members = expand21(sc["root"], t, exclude_parts=ex)
        rx = scan_tree21(t, markers, exclude_parts=()) if members else {"n_files_scanned": 0, "n_hits": 0, "hits": [], "files_with_hits": []}
        res[name] = {"n_files_scanned": r["n_files_scanned"], "n_hits": r["n_hits"], "hits": r["hits"], "n_compressed_members": len(members), "compressed_scanned": rx["n_files_scanned"],
                     "compressed_hits": rx["hits"], "n_compressed_hits": rx["n_hits"]}
    return dict(version=BOUNDARY21_VERSION, scopes=res)


def make_violation_files21(d, marker):
    """違反対照のファイル（目印を全ての形式で書く）。評価側の保存先・一時領域にだけ作る。戻り値: {形式: パス}。"""
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    def w(name, fn, data):  # noqa: E306
        p = d / fn
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_text(data, encoding="utf-8")
        out[name] = str(p)
    j = lambda o: json.dumps(o, ensure_ascii=False)  # noqa: E731
    w("saved_json_value", "saved/v.json", j({"regression": {"lost": [marker]}}))
    w("saved_json_key", "saved/k.json", j({marker: 1}))
    w("stdout_log", "logs/unit.log", f"OK 基準\n{j({'newly_met': [marker]})}\n")
    w("progress", "progress.json", j({"units": {"U": {"findings": [f"喪失 {marker}"], "error": None}}}))
    w("exception_text", "progress_err.json", j({"units": {"U": {"error": f"KeyError: '{marker}'"}}}))
    w("resume_record", "RESUME.md", f"# 再開\n- 続き: {marker}\n")
    w("resume_state", "state/regen_state.json", j({"step": "eval_saved", "pending": {"ids": [marker]}}))
    w("gz_json", "saved/z.json.gz", gzip.compress(j({"rows": [{"id": marker}]}).encode("utf-8")))
    w("xz_json", "saved/t.json.xz", lzma.compress(j({"rows": [{"id": marker}]}).encode("utf-8")))
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tf:
        b = j({"ledger": [{"note": marker}]}).encode("utf-8")
        ti = tarfile.TarInfo("case/ledger.jsonl")
        ti.size = len(b)
        tf.addfile(ti, io.BytesIO(b))
    w("tar_xz_member", "saved/records.tar.xz", buf.getvalue())
    w("diff_text", "diff/changes.patch", f"--- a/x.json\n+++ b/x.json\n@@ -1 +1 @@\n-{{}}\n+{{\"lost\": [\"{marker}\"]}}\n")
    w("conditions_json", "protocol/conditions/U.json", j({"unit": "U", "expected": {"ids": [marker]}}))
    w("source_snapshot", "protocol/conditions/U.sources.json.gz", gzip.compress(j({"python-backend/analysis/x.py": f"IDS = ['{marker}']\n"}).encode("utf-8")))
    return out
