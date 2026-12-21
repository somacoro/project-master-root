"""U10 の走査（pw-u10-v16、開発版・未採用）。u10_15 の走査をそのまま使い、次を足す。評価側の目印は引数で受け取り、このモジュールは持たない。

  - 生の走査（raw）と、実施の判断（adjudication）を分けて保存する
  - 既知の一致の登録: 対象のファイルのハッシュ・位置（JSON の位置）・目印の番号・その位置の値のハッシュで一致を特定する（目印の文字列は登録しない）。
    ファイル全体・文字列の一律の除外はしない。登録と全てが一致する検出だけを「既知」とし、一つでも違えば「未知」（停止）
  - コードの走査: u10_15 と同じ検出語（語を分けて組み立てる）。検出は ファイル・行・検出語の番号・行のハッシュ
  - 区分ごとの負例と正常例（送信本文・入力の材料・保存した応答・進捗・例外・再開の記録・検査記録）
"""
import ast
import hashlib
import json
import tempfile
import unicodedata
from pathlib import Path

from ..consensus_w15 import u10_15 as U15

U10_16_VERSION = "pw-u10-v16"
CODE_TOKENS = ["ideal" + "_image", "PERSONA" + "_SPEC", "conditions" + "_private", "group" + "1.json", ".en" + "v", "api" + "_key"]


def _h(s):
    return hashlib.sha256(unicodedata.normalize("NFKC", s).encode("utf-8")).hexdigest()


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _values_at(p):
    """JSON（jsonl）の (位置, 文字列) の一覧と本文。"""
    text = U15._read(Path(p))
    if text is None:
        return None, []
    name = Path(p).name[:-3] if Path(p).name.endswith(".gz") else Path(p).name
    vals = []
    if name.endswith(".json") or name.endswith(".jsonl"):
        objs = []
        try:
            objs = [json.loads(text)]
        except ValueError:
            for ln in text.splitlines():
                try:
                    objs.append(json.loads(ln))
                except ValueError:
                    continue
        for j, o in enumerate(objs):
            U15._walk(o, f"${j}", vals)
    return text, vals


def raw_scan(root, markers, exclude_parts=("evaluator_only",), extra_files=()):
    """u10_15.scan_tree と同じ範囲・同じ判定。各検出に、ファイルのハッシュと位置の値のハッシュを付ける（目印の文字列は返さない）。"""
    base = U15.scan_tree(root, markers, exclude_parts=exclude_parts, extra_files=extra_files)
    root = Path(root)
    cache = {}
    hits = []
    for h in base["hits"]:
        p = (root / h["path"]) if not Path(h["path"]).is_absolute() else Path(h["path"])
        if not p.exists():
            p = Path(h["path"])
        if p not in cache:
            text, vals = _values_at(p) if p.exists() else (None, [])
            cache[p] = (file_sha(p) if p.exists() else None, vals, text)
        fsha, vals, text = cache[p]
        w = h["where"]
        if w == "<raw>":
            vsha = _h(text) if text is not None else None
        else:                                  # 同じ位置（鍵の一覧など）に複数の文字列がある時は、その目印を含む文字列を全て並べてハッシュにする
            mk = unicodedata.normalize("NFKC", markers[h["marker_index"]])
            matched = sorted(s for ww, s in vals if ww == w and mk in unicodedata.normalize("NFKC", s))
            vsha = _h("\x1f".join(matched)) if matched else None
        hits.append(dict(h, file_sha256=fsha, value_sha256=vsha))
    return dict(base, version=U10_16_VERSION, hits=hits)


def code_scan(files):
    """コードの文字列（ast の定数）の検出。戻り値: (読んだファイル名, 検出 [{file, lineno, token_index, file_sha256, line_sha256}], 通信のモジュールの読み込み)。"""
    hits, imports = [], {}
    names = []
    for f in files:
        f = Path(f)
        if not f.exists():
            continue
        names.append(f.name)
        src = f.read_text(encoding="utf-8")
        lines = src.splitlines()
        tree = ast.parse(src)
        fsha = file_sha(f)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for ti, t in enumerate(CODE_TOKENS):
                    if t in node.value:
                        hits.append({"file": f.name, "lineno": node.lineno, "token_index": ti, "file_sha256": fsha, "line_sha256": _h(lines[node.lineno - 1]) if node.lineno <= len(lines) else None})
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for al in node.names:
                    imports.setdefault(f.name, set()).add((getattr(node, "module", None) or "") + ":" + al.name)
    net = {fn: sorted(x for x in ims if any(k in x for k in ("consensus_pub.llm", "llm_client", "anthropic", "openai", "requests", "httpx", "urllib.request"))) for fn, ims in imports.items()}
    return names, hits, {k: v for k, v in net.items() if v}


def key_of(h):
    return (h.get("path"), h.get("where"), h.get("marker_index"))


def adjudicate(raw_hits, registry):
    """registry: [{path, where, marker_index, file_sha256, value_sha256}]。全てが一致する検出だけを既知とする。戻り値: {known, unknown, registry_unmatched}。"""
    reg = {key_of(r): r for r in registry}
    known, unknown = [], []
    seen = set()
    for h in raw_hits:
        r = reg.get(key_of(h))
        if r and r["file_sha256"] == h.get("file_sha256") and r["value_sha256"] == h.get("value_sha256"):
            known.append({k: h[k] for k in ("path", "where", "marker_index")})
            seen.add(key_of(h))
        else:
            unknown.append({k: h.get(k) for k in ("path", "where", "marker_index")} | {"reason": "not_registered" if not r else "hash_mismatch"})
    return {"known": known, "unknown": unknown, "registry_unmatched": [{k: r[k] for k in ("path", "where", "marker_index")} for r in registry if key_of(r) not in seen]}


def adjudicate_code(code_hits, registry):
    reg = {(r["file"], r["lineno"], r["token_index"]): r for r in registry}
    known, unknown = [], []
    for h in code_hits:
        r = reg.get((h["file"], h["lineno"], h["token_index"]))
        if r and r["file_sha256"] == h["file_sha256"] and r["line_sha256"] == h["line_sha256"]:
            known.append({k: h[k] for k in ("file", "lineno", "token_index")})
        else:
            unknown.append({k: h[k] for k in ("file", "lineno", "token_index")} | {"reason": "not_registered" if not r else "hash_mismatch"})
    return {"known": known, "unknown": unknown}


CATEGORIES = ("send_body", "input_source", "saved_response", "progress", "exception", "resume_record", "check_record")


def _inject(cat, name, text, marker):
    """区分ごとの負例: 正常例の本文に目印を入れる（その区分で起こりうる形で）。"""
    if name.endswith(".json") or name.endswith(".jsonl"):
        lines = text.splitlines() if name.endswith(".jsonl") else [text]
        o = json.loads(lines[0])
        if cat == "send_body":
            o = dict(o, messages=(o.get("messages") or []) + [{"role": "user", "content": json.dumps({"note": marker}, ensure_ascii=False)}])
        elif cat == "exception":
            o = dict(o, error=f"KeyError: '{marker}'")
        elif cat == "progress":
            o = dict(o, findings=[f"確認: {marker}"])
        elif cat == "saved_response":
            o = dict(o, response={"text": json.dumps({"evidence": [{"span": marker}]}, ensure_ascii=False)})
        else:
            o = dict(o, probe=marker)
        lines[0] = json.dumps(o, ensure_ascii=False)
        return "\n".join(lines) + ("\n" if name.endswith(".jsonl") else "")
    return text + f"\n- {marker}\n"


def category_selftest(markers, samples):
    """samples: {区分: (ファイル名, 正常例の本文)}。正常例は検出せず、負例は全て検出するか。戻り値: {ok, per_category}（目印の文字列は返さない）。"""
    m = markers[0]
    per = {}
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for cat, (name, text) in samples.items():
            (d / f"normal_{cat}_{name}").write_text(text, encoding="utf-8")
            (d / f"negative_{cat}_{name}").write_text(_inject(cat, name, text, m), encoding="utf-8")
            normal_hit = bool(U15.scan_file(d / f"normal_{cat}_{name}", markers, d))
            neg_hit = bool(U15.scan_file(d / f"negative_{cat}_{name}", markers, d))
            per[cat] = {"normal_detected": normal_hit, "negative_detected": neg_hit}
    return {"ok": all((not v["normal_detected"]) and v["negative_detected"] for v in per.values()) and set(per) == set(CATEGORIES), "per_category": per}
