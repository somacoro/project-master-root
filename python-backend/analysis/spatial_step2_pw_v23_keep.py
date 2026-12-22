"""pw-dev-v23【0】: v22 の一時領域に残っていた候補別採点表 7 件と、照合に必要な最小限の状態記録の保全。再計算はしない（v22 の結果書の再照合節にあるハッシュと合うものだけを写す）。

保存先は v23/supplement_v22_trace/。採点表は中身が同じもの（T1 と T3）を 1 つにまとめ、7 件それぞれの対応を source_index.json に残す。状態記録は対話の状態 7 件・終了の要約 4 件・実行条件 4 件だけ（画像・要求の記録は写さない）。
写す前に、復号した中身を情報境界の目印で走査し、一致があれば評価側の保存先（supplement_v22_trace/evaluator_only/）に置く。
"""
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v23 as M  # noqa: E402

V = M.V
SRC = Path("/private/tmp/claude-501/s/738459931906/scratchpad/v22/trace")
DST = M.OUT23 / "supplement_v22_trace"
REVIEW = M.OUT22 / "results_v22_2026-12-22.md"
FILES_K = M.FILES + (__file__,)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def cmd_keep(a):
    idx = DST / "source_index.json"
    if idx.exists():
        d = V.load(idx)
        bad = [r["stored"] for r in d["tables"] if r["matches_review"] and sha((DST / r["stored"]).read_bytes()) != r["sha256"]] + [r["stored"] for r in d["states_archive"] if sha((DST / r["stored"]).read_bytes()) != r["sha256"]]
        print("kept already; changed files:", bad)
        return
    listed = re.findall(r"^(T\d\S*/tables/P\d+\.json\.xz)\s+([0-9a-f]{64})$", REVIEW.read_text(encoding="utf-8"), re.M)
    assert len(listed) == 7, len(listed)
    mk = M.markers()
    DST.mkdir(parents=True, exist_ok=True)
    tables, by_sha = [], {}
    for rel, want in listed:
        p = SRC / rel
        if not p.exists():
            tables.append({"source": rel, "sha256_in_review": want, "found": False})
            continue
        b = p.read_bytes()
        got = sha(b)
        row = {"source": str(p), "run": rel.split("/")[0], "sha256_in_review": want, "sha256": got, "found": True, "matches_review": got == want, "bytes": len(b)}
        if got == want:
            txt = lzma.decompress(b).decode("utf-8")
            hs = M.hit_indexes(txt, mk)
            if got not in by_sha:
                name = f"{rel.split('/')[0]}_{Path(rel).name}"
                rel_out = ("evaluator_only/" if hs else "tables/") + name
                (DST / rel_out).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, DST / rel_out)
                assert sha((DST / rel_out).read_bytes()) == got
                by_sha[got] = rel_out
            t = json.loads(txt)
            row.update(stored=by_sha[got], boundary_marker_hits=len(hs), decompressed_sha256=sha(txt.encode("utf-8")), decompressed_bytes=len(txt.encode("utf-8")), keys=sorted(t), n_rows=len(t["rows"]), chosen=t["chosen"])
        tables.append(row)
    arch = []
    members = sorted(list(SRC.glob("*/states/*_state.json")) + list(SRC.glob("*/campaign_result.json")) + list(SRC.glob("*/run_conditions.json")))
    norm, ev, rows = [], [], []
    for p in members:
        s = p.read_text(encoding="utf-8")
        hs = M.hit_indexes(s, mk)
        (ev if hs else norm).append(p)
        rows.append({"source": str(p), "member": str(p.relative_to(SRC)), "sha256": sha(p.read_bytes()), "bytes": p.stat().st_size, "boundary_marker_hits": len(hs)})
    for name, ps in (("states_and_conditions.tar.xz", norm), ("evaluator_only/states_and_conditions_private.tar.xz", ev)):
        if not ps:
            continue
        q = DST / name
        q.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tf:
            for p in ps:
                ti = tarfile.TarInfo(str(p.relative_to(SRC)))
                ti.size, ti.mtime = p.stat().st_size, 0
                tf.addfile(ti, io.BytesIO(p.read_bytes()))
        q.write_bytes(lzma.compress(buf.getvalue(), preset=9))
        arch.append({"stored": name, "sha256": sha(q.read_bytes()), "bytes": q.stat().st_size, "n_members": len(ps)})
    out = {"version": "supplement-v22-trace-v1", "saved_at": M.now(), "what": "v22 の trace の一時領域から写した候補別採点表と状態記録。再計算ではない。v22 の run の保存対象ではなかった（v22 の manifest には入っていない）", "source_dir": str(SRC), "hash_list": "v22 の結果書の再照合節（#v22-review）",
           "tables": tables, "states_members": rows, "states_archive": arch, "not_copied": "画像・要求の記録・試行の記録・模擬台帳（代表の画像は v22 の figures/v6、記録は v22 の trace の命令で作り直せる）",
           "table_row_format": "rows[候補] = [幾何の不成立, 未達数, 総合値（小さいほど良い）, 編集数, 順位, U_X, U_Y, s_X[], s_Y[]]。items[人物] が s の並び"}
    V.jdump(idx, out)
    hs = M.hit_indexes(idx.read_text(encoding="utf-8"), mk)
    print("tables", sum(1 for r in tables if r.get("matches_review")), "/ 7 match; unique", len(by_sha), "; members", len(members), "normal", len(norm), "evaluator", len(ev), "; index hits", len(hs))
    print(json.dumps(arch, ensure_ascii=False))
    print([(r["source"].split("trace/")[1], r["boundary_marker_hits"], r["stored"], r["n_rows"], r["chosen"]) for r in tables if r.get("stored")])


COMMANDS = {"keep": cmd_keep}
