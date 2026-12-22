"""旧い実行の公開発話を、新しい実行の入力に使う時の由来の照合（pw-source-v25、開発版・未採用）。

boundary23 の検査（本文の全体・目印・並び・一つの記録は一つの欄）は変えない。変えるのは、どの記録と照合するかだけ: 新しい実行の記録に加えて、ここで照合に合格した「旧い実行の公開発話の記録」を使う。
  照合: 旧い試行の記録（ok の行・実行 ID・呼び出し ID）・旧い対話の状態・限定領域の生の応答の 3 か所で、同じ人・同じ巡・同じ文であること。ファイルのハッシュが、設計に固定した値と同じであること
  旧い実行の応答・承認・残額は使わない（公開発話の文だけ）。合わなければ SourceMismatch25（何も書かず、送らない）
"""
import hashlib
import json
from pathlib import Path

from ..consensus_w24.control24 import RAW_REL24

SOURCE25_VERSION = "pw-source-v25"
_sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


class SourceMismatch25(RuntimeError):
    pass


def _rows(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def files25(run_dir, dialogue, method):
    d = Path(run_dir)
    return {"journal": d / "ledgers/journal.jsonl", "state": d / "states" / f"{dialogue}_{method}_state.json", "raw": d / RAW_REL24}


def load_public25(run_dir, dialogue, method, run_id, root):
    """旧い実行の公開発話（状態と 2 つの記録が一致するものだけ）。戻り値: {"run_dir", "files": {種類: sha256}, "rows": [...]}。限定領域のファイルは、種類の名前（raw）とハッシュだけを残す。"""
    fs = files25(run_dir, dialogue, method)
    st = json.loads(fs["state"].read_text(encoding="utf-8"))
    j = {(r["round"], r["person"]): r for r in _rows(fs["journal"]) if r.get("role") == "P" and r.get("status") == "ok" and r.get("dialogue") == dialogue and r.get("method") in ("shared", method)}
    raw = {r["attempt_id"]: r for r in _rows(fs["raw"])}
    out = []
    for u in st["utterances"]:
        if not u.get("text"):
            continue
        r = j.get((u["round"], u["person"]))
        q = raw.get(f"{r['call_id']}:{r['attempt']}") if r else None
        t = json.loads(q["response"]["text"]).get("utterance") if q else None
        if r is None or r.get("run_id") != run_id or q.get("run_id") != run_id or not (u["text"] == (r.get("response") or {}).get("utterance") == t):
            raise SourceMismatch25(f"{u['utterance_id']}: 状態・試行の記録・生の応答の発話が一致しない")
        out.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "text": u["text"], "about": u.get("about"), "call_id": r["call_id"], "attempt": r["attempt"], "source_run_id": run_id, "source_method": r["method"], "text_sha256": _sha(u["text"].encode("utf-8"))})
    return {"version": SOURCE25_VERSION, "source_run_id": run_id, "dialogue": dialogue, "source_method": method, "run_dir": str(Path(run_dir).resolve().relative_to(Path(root).resolve())), "files": {k: _sha(p.read_bytes()) for k, p in fs.items()}, "rows": out}


def verify_source25(src, root):
    """設計に固定した由来の表を、今のファイルと照合する。戻り値: 問題の一覧。"""
    d = Path(root) / src["run_dir"]
    fs = files25(d, src["dialogue"], src["source_method"])
    out = [f"source file changed or missing: {k}" for k, h in src["files"].items() if k not in fs or not fs[k].exists() or _sha(fs[k].read_bytes()) != h]
    if out or set(src["files"]) != set(fs):
        return out or ["source file list differs"]
    now = load_public25(d, src["dialogue"], src["source_method"], src["source_run_id"], root)
    return [] if now["rows"] == src["rows"] else ["public utterances of the source run differ from the fixed list"]


def as_public_log25(src):
    """boundary23 の記録の形（発話 ID・人物・巡・文・呼び出し ID・試行）。元の実行 ID を付けて返す。"""
    return [{k: r[k] for k in ("utterance_id", "person", "round", "text", "call_id", "attempt", "source_run_id")} for r in sorted(src["rows"], key=lambda x: (x["round"], x["person"]))]
