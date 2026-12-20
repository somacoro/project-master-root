"""出力・進捗・検査記録の走査（pw-u10-v15、開発版・未採用）。評価側の情報は引数で受け取り、このモジュールは持たない。

v14 の検査は二重引用符で囲まれた識別値しか見ておらず（PH-18）、検出した値を検査記録そのものに書いていた。v15 は次のようにする。
  - 文字列の部分一致で探す（引用符の種類に依らない。NFKC で正規化。短い識別値が長い語に含まれる場合も検出側に倒す）
  - JSON は構造を辿り、値と鍵の両方を見る。値の文字列が JSON や Python の辞書・一覧の表記なら中身も辿る（文字列化した辞書・例外の文）
  - .gz は展開して読む。JSON でないファイル（md・txt・patch・log）は本文をそのまま見る
  - 検出の記録は、ファイルの相対パス・JSON の位置・目印の番号（何番目の目印か）と件数だけ。目印の文字列は返さない（評価側の保存先に書く時だけ detail=True）
  - 除外は evaluator_only/ だけ（呼び出し側が exclude_parts で渡す）。除外の一覧は結果に残す
  - 負例（目印を入れた検査用のファイル）を全形式で作り、一つでも見逃せば検査は不合格（negative_selftest）
"""
import ast
import gzip
import json
import tempfile
import unicodedata
from pathlib import Path

U10_15_VERSION = "pw-u10-v15"
TEXT_SUFFIXES = (".json", ".jsonl", ".md", ".txt", ".patch", ".log", ".csv", ".py", ".html", ".yaml", ".yml", ".sha256")


def _n(s):
    return unicodedata.normalize("NFKC", s)


def _read(p):
    b = p.read_bytes()
    if p.suffix == ".gz":
        try:
            b = gzip.decompress(b)
        except OSError:
            return None
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("utf-8", errors="ignore")


def _maybe_struct(s):
    t = s.strip()
    if len(t) < 2 or t[0] not in "[{(" or t[-1] not in "]})":
        return None
    try:
        return json.loads(t)
    except (ValueError, TypeError):
        pass
    try:
        return ast.literal_eval(t)
    except (ValueError, SyntaxError, MemoryError, RecursionError, TypeError):
        return None


def _walk(o, path, out, depth=0):
    """(位置, 文字列) を列挙する。鍵も値も。文字列化した構造は中も辿る。"""
    if depth > 60:
        return
    if isinstance(o, dict):
        for k, v in o.items():
            out.append((f"{path}.<key>", str(k)))
            _walk(v, f"{path}.{k}", out, depth + 1)
    elif isinstance(o, (list, tuple, set)):
        for i, v in enumerate(o):
            _walk(v, f"{path}[{i}]", out, depth + 1)
    elif isinstance(o, str):
        out.append((path, o))
        st = _maybe_struct(o)
        if st is not None and not isinstance(st, str):
            _walk(st, f"{path}<parsed>", out, depth + 1)
    elif o is not None:
        out.append((path, str(o)))


def scan_text(text, markers):
    """戻り値: 目印の番号の集合。"""
    t = _n(text)
    return {i for i, m in enumerate(markers) if m and _n(m) in t}


def scan_file(p, markers, root=None):
    """1 ファイルの走査。戻り値: [{path, where, marker_index}]（目印の文字列は含めない）。"""
    text = _read(p)
    if text is None:
        return [{"path": str(p.relative_to(root)) if root else p.name, "where": "<unreadable>", "marker_index": None}]
    rel = str(p.relative_to(root)) if root else p.name
    hits = {}
    for i in scan_text(text, markers):
        hits[(i, "<raw>")] = 1
    name = p.name[:-3] if p.name.endswith(".gz") else p.name
    if name.endswith(".json") or name.endswith(".jsonl"):
        objs = []
        try:
            objs = [json.loads(text)]
        except ValueError:
            objs = []
            for ln in text.splitlines():
                try:
                    objs.append(json.loads(ln))
                except ValueError:
                    continue
        for j, o in enumerate(objs):
            vals = []
            _walk(o, f"${j}", vals)
            for where, s in vals:
                for i in scan_text(s, markers):
                    hits.setdefault((i, where), 1)
    return [{"path": rel, "where": w, "marker_index": i} for (i, w) in sorted(hits, key=lambda x: (x[0], x[1]))]


def scan_tree(root, markers, exclude_parts=("evaluator_only",), extra_files=()):
    """root 以下の全ファイル（除外の部分を含むパスを除く）と extra_files を走査する。"""
    root = Path(root)
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and not any(x in p.relative_to(root).parts for x in exclude_parts) and not p.name.startswith(".progress.lock")]
    files += [Path(f) for f in extra_files]
    hits, n = [], 0
    for p in files:
        if p.suffix not in TEXT_SUFFIXES and p.suffix != ".gz":
            continue
        n += 1
        hits += scan_file(p, markers, root if str(p).startswith(str(root)) else None)
    return {"version": U10_15_VERSION, "n_files_scanned": n, "n_hits": len(hits), "files_with_hits": sorted({h["path"] for h in hits}), "hits": [{k: h[k] for k in ("path", "where", "marker_index")} for h in hits],
            "excluded_parts": list(exclude_parts), "n_markers": len(markers)}


NEGATIVE_FORMS = ("json_double_quoted_value", "json_key", "stringified_dict_single_quote", "exception_text", "nested_json_string", "markdown", "gz_json", "jsonl_line", "progress_findings", "resume_text")


def negative_selftest(markers):
    """目印を全形式で書いた検査用ファイルを一時ディレクトリに作り、全て検出されるか。戻り値: {ok, per_form}（目印の文字列は返さない）。"""
    if not markers:
        return {"ok": False, "reason": "目印がない"}
    m = markers[0]
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        forms = {
            "json_double_quoted_value": ("a.json", json.dumps({"x": m}, ensure_ascii=False)),
            "json_key": ("b.json", json.dumps({m: 1}, ensure_ascii=False)),
            "stringified_dict_single_quote": ("c.json", json.dumps({"s": str({"id": m, "v": 1})}, ensure_ascii=False)),
            "exception_text": ("d.json", json.dumps({"error": f"KeyError: '{m}'"}, ensure_ascii=False)),
            "nested_json_string": ("e.json", json.dumps({"raw": json.dumps({"inner": [m]}, ensure_ascii=True)}, ensure_ascii=False)),
            "markdown": ("f.md", f"# 記録\n- 条件 {m} を満たした\n"),
            "gz_json": ("g.json.gz", None),
            "jsonl_line": ("h.jsonl", json.dumps({"a": 1}) + "\n" + json.dumps({"b": f"x {m} y"}, ensure_ascii=False) + "\n"),
            "progress_findings": ("progress.json", json.dumps({"units": {"U": {"findings": [f"確認: {m}"]}}}, ensure_ascii=False)),
            "resume_text": ("RESUME.md", f"再開: {m} の続き\n"),
        }
        for name, (fn, body) in forms.items():
            if name == "gz_json":
                (d / fn).write_bytes(gzip.compress(json.dumps({"z": m}, ensure_ascii=False).encode("utf-8")))
            else:
                (d / fn).write_text(body, encoding="utf-8")
        per = {}
        for name, (fn, _) in forms.items():
            per[name] = bool(scan_file(d / fn, [m], d))
        # 目印のない対照（誤検出しない）
        (d / "clean.json").write_text(json.dumps({"x": "公開の文だけ"}, ensure_ascii=False), encoding="utf-8")
        clean = not scan_file(d / "clean.json", [m], d)
    return {"ok": all(per.values()) and clean, "per_form": per, "clean_control_not_detected": clean, "n_forms": len(per)}


def safe_findings(lines, markers):
    """共通の記録（進捗の findings 等）に書く前の置き換え。目印を含む行は件数だけの文に替え、元の行は戻り値の detail に分ける（評価側の保存先に書く）。"""
    safe, detail = [], []
    for ln in lines:
        s = ln if isinstance(ln, str) else json.dumps(ln, ensure_ascii=False, default=str)
        if scan_text(s, markers):
            detail.append(s)
            safe.append("（評価側の情報を含むため、評価側の保存先 evaluator_only/ に移した）")
        else:
            safe.append(ln)
    return safe, detail
