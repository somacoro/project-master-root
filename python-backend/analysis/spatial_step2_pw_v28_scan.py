"""pw-dev-v28 V28-9 の補助: U10 の走査を、範囲と判定を変えずに速くする（PH28-14）。送信しない。

元の走査（consensus_w21/boundary21.scan_scopes21 → u10_16.raw_scan → u10_15.scan_file）は、JSON の中の文字列 1 つごとに全ての目印を当てる。本比較の採点表は展開すると 1 GB を超え、数時間かかる。
ここでは、ファイルごとに「どの目印も含まれない」ことを先に確かめ、確かめられないファイルだけを元の関数で走査する。検出の記録は、いつも元の関数が作る。

「含まれない」の確かめ方（元の判定と同じか、広い）
  1. 正規化（NFKC）した本文に、どの目印も含まれない。
     本文を二重引用符で切り、同じ断片は 1 回だけ見る。二重引用符を含む目印は、切らない本文で見る。数と記号だけの断片は、数と記号だけの目印（なければ見ない）でだけ見る。
  2. JSON を辿って得た全ての鍵・値・文字列化した構造の中身（重複を除く）を、区切り文字 U+0000 で連結した文に、どの目印も含まれない。元の走査にある深さ 60 の打ち切りは置かない（広い側）。
目印のどれかが U+0000 を含む時、読めないファイル、JSON として読めないところがある時は、元の関数に任せる。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_scan.py control   … 元の走査との一致と、違反の検出の対照（verification/scan_control_v28.json）
"""
import json
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
from plaza_backend.consensus_w15 import u10_15 as U15  # noqa: E402
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402
from plaza_backend.consensus_w21 import boundary21 as B21  # noqa: E402

SCAN28_VERSION = "pw-u10-scan-v28"
PLAIN = re.compile(r"[0-9eE+\-.,:\[\]{}\s]*|[\s:,\[\]{}]*(?:true|false|null)[\s:,\[\]{}]*")
PLAIN_MARK = re.compile(r"[0-9eE+\-.,:\[\]{}\struefalsn]*")
SEP = "\x00"
_MK = {}


def prep(markers):
    """目印を正規化し、見方ごとに分ける。"""
    ms = [U15._n(m) for m in markers if m]
    return {"all": ms, "quoted": [m for m in ms if '"' in m], "plain": [m for m in ms if PLAIN_MARK.fullmatch(m)], "unsafe": any(SEP in m for m in ms)}


def strings_of(objs):
    """u10_15._walk が見る文字列の全て（重複なし・深さの打ち切りなし）。鍵は中身を辿らず、値の文字列は構造なら中身も辿る（元の走査と同じ）。"""
    seen, other, parsed, stack = set(), set(), set(), list(objs)
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            seen.update(str(k) for k in o)
            stack.extend(o.values())
        elif isinstance(o, (list, tuple, set)):
            stack.extend(o)
        elif isinstance(o, str):
            if o in parsed:
                continue
            parsed.add(o)
            seen.add(o)
            st = U15._maybe_struct(o)
            if st is not None and not isinstance(st, str):
                stack.append(st)
        elif o is not None:
            other.add(o)
    return seen | {str(x) for x in other}


def clean(p, mk):
    """このファイルにどの目印も含まれないと確かめられたか。確かめられなければ False（元の関数で走査する）。"""
    if mk["unsafe"]:
        return False
    text = U15._read(p)
    if text is None:
        return False
    t = U15._n(text)
    if any(m in t for m in mk["quoted"]) or any(m in t for m in mk["plain"]):
        return False
    segs = {s for s in set(t.split('"')) if not PLAIN.fullmatch(s)}
    body = SEP.join(segs)
    if any(m in body for m in mk["all"]):
        return False
    name = p.name[:-3] if p.name.endswith(".gz") else p.name
    if name.endswith((".json", ".jsonl")):
        try:
            objs = [json.loads(text)]
        except ValueError:
            objs = []
            for ln in text.splitlines():
                try:
                    objs.append(json.loads(ln))
                except ValueError:
                    continue
        # 正規化してから連結する。連結してから正規化しても、区切りが合成されないので同じ
        body = U15._n(SEP.join(strings_of(objs)))
        if any(m in body for m in mk["all"]):
            return False
    return True


def _init(markers):
    _MK["mk"], _MK["markers"] = prep(markers), markers


def _job(a):
    """1 ファイル。戻り値: 検出（元の走査と同じ形。なければ空）。"""
    p, root = Path(a[0]), Path(a[1])
    if clean(p, _MK["mk"]):
        return []
    return [{k: h[k] for k in ("path", "where", "marker_index")} for h in U15.scan_file(p, _MK["markers"], root)]


def scan_tree28(root, markers, exclude_parts, procs):
    """u10_16.raw_scan と同じ範囲。検出のあるファイルは、元の関数でハッシュまで付け直す。"""
    root = Path(root)
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and not any(x in p.relative_to(root).parts for x in exclude_parts) and not p.name.startswith(".progress.lock")]
    files = [p for p in files if p.suffix in U15.TEXT_SUFFIXES or p.suffix == ".gz"]
    order = sorted(range(len(files)), key=lambda i: -files[i].stat().st_size)
    res = [None] * len(files)
    with ProcessPoolExecutor(procs, initializer=_init, initargs=(markers,)) as ex:
        for i, r in zip(order, ex.map(_job, [(str(files[i]), str(root)) for i in order])):
            res[i] = r
    hits = [h for r in res for h in r]
    if hits:                                                                  # 検出の記録（値のハッシュなど）は、検出のあったファイルだけを写して、元の関数で作る
        with tempfile.TemporaryDirectory() as d:
            for q in sorted({h["path"] for h in hits}):
                dst = Path(d) / q
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / q, dst)
            hits = U16.raw_scan(d, markers, exclude_parts=())["hits"]
    return {"n_files_scanned": len(files), "n_hits": len(hits), "hits": hits, "files_with_hits": sorted({h["path"] for h in hits})}


def scan_scopes28(scopes, markers, tmp, procs=6):
    """boundary21.scan_scopes21 と同じ形の結果を返す。圧縮保存物の展開は元の関数を使う。"""
    res = {}
    for name, sc in scopes.items():
        ex = tuple(sc.get("exclude_parts", B21.PRIVATE_PARTS21))
        r = scan_tree28(sc["root"], markers, ex, procs)
        t = Path(tmp) / f"expand_{name}"
        members = B21.expand21(sc["root"], t, exclude_parts=ex)
        rx = scan_tree28(t, markers, (), procs) if members else {"n_files_scanned": 0, "n_hits": 0, "hits": [], "files_with_hits": []}
        res[name] = {"n_files_scanned": r["n_files_scanned"], "n_hits": r["n_hits"], "hits": r["hits"], "n_compressed_members": len(members), "compressed_scanned": rx["n_files_scanned"], "compressed_hits": rx["hits"], "n_compressed_hits": rx["n_hits"]}
    return dict(version=SCAN28_VERSION, scopes=res)


def control():
    """元の走査と比べる。C1 違反のファイル（全形式）、C2 実際の保存物に、その中から取った文字列を目印として当てる、C3 本物の目印での小さいファイル、C4 わざと壊した見方は検出できる。"""
    import random
    import spatial_step2_pw_v28 as M
    key = lambda hs: sorted((h["path"], h["where"], h["marker_index"], h.get("file_sha256"), h.get("value_sha256")) for h in hs)  # noqa: E731
    real, out, crit = M.markers(), {}, {}
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        forms, ok = 0, []
        for n, m in enumerate(("検査用の目印-ABC", "引用\"符つき目印", "12.345", "ｶﾅ全角ＡＢＣ")):
            v = d / f"v{n}"
            B21.make_violation_files21(v, m)
            (v / "esc.json").write_text(json.dumps({"x": [{"y": json.dumps({"z": m})}]}), encoding="utf-8")                 # \\u の形で書かれ、本文には現れない
            (v / "split.json").write_text(json.dumps([m[:3], m[3:]], ensure_ascii=False), encoding="utf-8")               # 二つの値に割れた目印は、元の走査でも検出しない
            o = B21.scan_scopes21({"v": {"root": v, "exclude_parts": ()}}, [m, "ない目印"], d / f"t{n}a")["scopes"]["v"]
            f = scan_scopes28({"v": {"root": v, "exclude_parts": ()}}, [m, "ない目印"], d / f"t{n}b", 2)["scopes"]["v"]
            forms += o["n_files_scanned"] + o["compressed_scanned"]
            ok.append(all(o[q] == f[q] for q in ("n_files_scanned", "n_compressed_members", "compressed_scanned")) and key(o["hits"]) == key(f["hits"]) and key(o["compressed_hits"]) == key(f["compressed_hits"]) and o["n_hits"] > 0)
        crit["C1 違反を入れた全形式のファイルで、検出の位置・ハッシュが元の走査と同じ（4 種の目印）"] = all(ok)
        out["C1"] = {"n_files": forms, "per_marker": ok}
        rnd = random.Random(28)
        src = sorted(p for p in M.OUT28.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl", ".md") and not any(x in p.parts for x in B21.PRIVATE_PARTS21) and 2_000 < p.stat().st_size < 60_000)
        pick = rnd.sample(src, min(40, len(src)))
        s = d / "real"
        for n, p in enumerate(pick):
            (s / str(n)).mkdir(parents=True)
            shutil.copyfile(p, s / str(n) / p.name)
        marks = []
        for p in pick:
            x = p.read_text(encoding="utf-8")
            for w in (4, 9, 17):
                i = rnd.randrange(0, len(x) - w)
                marks.append(x[i:i + w])
        marks = [m for m in marks if m.strip()]
        a, b = U16.raw_scan(s, marks, exclude_parts=()), scan_tree28(s, marks, (), 4)
        crit["C2 実際の保存物 40 件に、その中の文字列を目印として当てた検出が元の走査と同じ"] = key(a["hits"]) == key(b["hits"]) and a["n_hits"] > 0
        one = [m for m in marks if sum(m in U15._n(p.read_text(encoding="utf-8")) for p in pick) <= 3][:5]                       # 多いと全ファイルに当たり、含まれないファイルがなくなる（1 回目の対照）
        a1, b1 = U16.raw_scan(s, one, exclude_parts=()), scan_tree28(s, one, (), 4)
        mk1 = prep(one)
        n_clean = sum(clean(p, mk1) for p in s.rglob("*") if p.is_file())
        crit["C2b まれな文字列だけの目印でも同じで、含まれないと確かめたファイルと検出のあるファイルの両方がある"] = key(a1["hits"]) == key(b1["hits"]) and 0 < n_clean < len(pick)
        out["C2"] = {"n_files": len(pick), "n_marks": len(marks), "n_hits": a["n_hits"], "n_rare_marks": len(one), "n_hits_rare": a1["n_hits"], "n_clean_rare": n_clean}
        a, b = U16.raw_scan(s, real, exclude_parts=()), scan_tree28(s, real, (), 4)
        crit["C3 実際の目印（150 件）で、同じ 40 件の結果が元の走査と同じ"] = key(a["hits"]) == key(b["hits"]) and a["n_files_scanned"] == b["n_files_scanned"]
        out["C3"] = {"n_markers": len(real), "n_hits": a["n_hits"]}
        big = max((p for p in (M.OUT28 / "runs").rglob("tables/**/*.json.xz") if p.is_file()), key=lambda p: p.stat().st_size)
        import lzma
        o = json.loads(lzma.decompress(big.read_bytes()))
        o["table28"]["conditions"].append({"note": f"x {real[0]} y"})
        (d / "big").mkdir()
        (d / "big" / "t.json").write_text(json.dumps(o), encoding="utf-8")
        crit["C4 最も大きい採点表の奥に実際の目印を 1 つ入れると、含まれないとは判定しない"] = not clean(d / "big" / "t.json", prep(real))
        out["C4"] = {"bytes": (d / "big" / "t.json").stat().st_size}
    res = {"run_id": M.RUN_ID, "kind": "scan_control（走査を速くした別版の対照。目印・検出の文字列は書かない）", "saved_at": M.now(), "version": SCAN28_VERSION, "criteria": crit, "results": out}
    M.check_normal(json.dumps(res, ensure_ascii=False), "scan_control", "scan_control_v28.json")
    import spatial_step2_pw_v28_eval as EV
    p = EV.next_free(M.RUN28 / "verification" / "scan_control_v28.json")
    M.V.jdump(p, res)
    M.show(crit)
    print(M.rel_root(p), json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    control()
