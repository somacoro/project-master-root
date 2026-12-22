"""保存物の走査（pw-savedscan-v25、開発版・未採用）。savedscan24 から analysis/spatial_step2_pw_v25_gen.py で機械的に作った。差は、説明に使う公開発話の記録に、照合済みの旧い実行の公開発話（sources）を足せることだけ。対象・目印・規則は変えない。
U10 と同じ目印（人物の私的資料の文・評価側の識別値）を、実行の保存先の全ファイルに当てる。検査の対象・目印は狭めない。

  通常の領域   … 全てのファイル（json・jsonl・xz・md・png など）を読む。目印の一致は、公開発話の欄にあり、その実行・その方式の発話の記録（発話 ID・人物・巡）で説明できる時だけ許す（boundary23.scan_saved23）
                  一つの方式だけに属する行は、その方式の記録だけで説明する。会計・索引・停止の記録には、一致そのものを許さない
  限定領域     … 認証情報だけを走査する（私的資料を含んでよい場所）。本人役の生の応答は、公開の欄が通常の記録（試行の記録・状態）と同じことを確かめる
  参照の行     … 応答の文が通常の領域に残っていないこと。不採用（形式不正・打切り）の応答の文は、どの通常のファイルにもない
  画像         … 通常の領域に、研究用の図（本人だけの図）・原図がない（ハッシュ）
戻り値には、場所・種類・ハッシュだけを入れ、目印・応答の文そのものは入れない。
"""
import hashlib
import json
import lzma
import re
from pathlib import Path

from ..consensus_w22 import transport22 as T22
from ..consensus_w23 import boundary23 as BD
from ..consensus_w24 import control24 as CT

VERSION24 = "pw-savedscan-v25"
RESTRICTED = "persona_and_evaluator_only"
RX_AUTH24 = re.compile(r"Bearer\s+[A-Za-z0-9_\-.]{8,}|\bsk-[A-Za-z0-9_\-]{16,}|\"[Aa]uthorization\"\s*:|OPENAI_API_KEY\s*[=:]")
_h = lambda s: hashlib.sha256(s.encode("utf-8", "surrogatepass")).hexdigest()[:10]  # noqa: E731


def _read(p):
    if p.suffix == ".xz":
        with lzma.open(p, "rt", encoding="utf-8") as f:
            return f.read()
    return p.read_text(encoding="utf-8", errors="surrogateescape")


def _objs(p, text):
    if p.name.endswith((".jsonl",)):
        return [json.loads(x) for x in text.splitlines() if x.strip()]
    if p.name.endswith((".json", ".json.xz")):
        return [json.loads(text)]
    return [text]


def _residual(text):
    """本人役の応答の、公開の欄（発話・反応の choice と to）のほかにある文字列（8 文字以上）。公開の発話そのものに含まれるものを除く。"""
    obj, err = T22.decode22("P", text)
    if err or not isinstance(obj, dict):
        return [text] if len(text) >= 8 else []
    out, pub = [], str(obj.get("utterance") or "")

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, path + (k,))
        elif isinstance(o, list):
            for v in o:
                walk(v, path + ("[]",))
        elif isinstance(o, str) and len(o) >= 8 and path not in (("utterance",), ("reaction", "choice"), ("reaction", "to")) and o not in pub:
            out.append(o)
    walk(obj, ())
    return out


def _tag(o, p, plan):
    """その行（ファイル）が属する対話・方式。決まらなければ None。"""
    d, m = (o.get("dialogue"), o.get("method")) if isinstance(o, dict) else (None, None)
    if isinstance(o, dict) and (m is None or d is None):
        for dl, ms in plan:
            for q in ms:
                if p.name.startswith(f"{dl}_{q}_") or p.name.startswith(f"{q}_round"):
                    return dl, q
    return (d, m) if d is not None and m is not None else None


def scan_run25(run_dir, plan, markers_of, persons, eval_marks=(), private_figure_shas=(), run_id=None, extra_files=(), sources=None):
    """plan: [(対話, [方式, …])]。markers_of: 対話 → {持ち主: [目印]}。extra_files: この実行から作った評価の索引など（通常の領域）。"""
    d = Path(run_dir)
    j, bad = CT.read_jsonl24(d / "ledgers/journal.jsonl")
    raw, bad2 = CT.read_jsonl24(d / CT.RAW_REL24)
    out = {"version": VERSION24, "n_files": 0, "n_restricted_files": 0, "n_explained": 0, "unexplained": [], "eval_mark_hits": [], "auth_hits": [], "unreadable": [str(x) for x in bad + bad2], "raw_text_in_normal": [], "public_part_problems": [], "private_figures_in_normal": []}
    logs = {(dl, m): BD.public_log23(j, dl, m, run_id) + list((sources or {}).get((dl, m)) or []) for dl, ms in plan for m in ms}
    files = [p for p in sorted(d.rglob("*")) if p.is_file()]
    raws = [(r["attempt_id"], r["role"], (r.get("response") or {}).get("text") or "") for r in raw]
    ok_ids = {f"{r['call_id']}:{r['attempt']}" for r in j if r.get("status") == "ok"}
    ok_texts = {t for a, _, t in raws if a in ok_ids}                 # 不採用の応答が、採用された応答の本文に丸ごと含まれる時（途中で切れた応答と、同じ文で始まる再試行）は、採用された応答の文として扱う（公開でない欄は _residual で見る）
    for p in files + [Path(x) for x in extra_files]:
        rel = str(p.relative_to(d)) if p.is_relative_to(d) else p.name
        priv = RESTRICTED in p.parts
        out["n_restricted_files" if priv else "n_files"] += 1
        if p.suffix == ".png":
            if not priv and hashlib.sha256(p.read_bytes()).hexdigest() in set(private_figure_shas):
                out["private_figures_in_normal"].append(rel)
            continue
        try:
            text = _read(p)
        except Exception as e:  # noqa: BLE001  読めないファイルは、確かめていないものとして残す
            out["unreadable"].append(f"{rel}:{type(e).__name__}")
            continue
        if RX_AUTH24.search(text):
            out["auth_hits"].append(rel)
        try:                                                         # 構文の壊れた記録も、確かめていないものとして残す（目印の有無によらない）
            objs = _objs(p, text)
        except ValueError as e:
            out["unreadable"].append(f"{rel}:{type(e).__name__}")
            objs = [text]                                            # 行ごとの走査は続ける
        if priv:
            continue
        out["eval_mark_hits"] += [{"file": rel, "marker": _h(m)} for m in eval_marks if m and m in text]
        for aid, role, t in raws:
            t2 = json.dumps(t, ensure_ascii=False)[1:-1]
            if role == "P" and aid in ok_ids:                       # 公開の欄のほかの欄（あれば）の文が、通常の領域にないこと。応答が公開の欄だけなら、公開の記録と同じ文になる
                hit = any(x in text or json.dumps(x, ensure_ascii=False)[1:-1] in text for x in _residual(t))
            else:
                hit = len(t) >= 8 and (t in text or t2 in text) and aid not in ok_ids and not any(t in q for q in ok_texts)
            if hit:
                out["raw_text_in_normal"].append({"file": rel, "attempt_id": aid[:16], "role": role})
        ms_all = {}
        for dl, _ in plan:
            for o, ms in markers_of(dl).items():
                ms_all.setdefault(o, []).extend(x for x in ms if x not in ms_all.get(o, []))
        esc = lambda m: json.dumps(m, ensure_ascii=False)[1:-1]  # noqa: E731
        if not any(m and (m in text or esc(m) in text) for ms in ms_all.values() for m in ms):
            continue
        for o in objs:
            tg = _tag(o, p, plan)
            if isinstance(o, str):                                   # 文書: 目印を含む行が、どれかの公開発話を含むこと
                for ln in o.splitlines():
                    for ow, ms in ms_all.items():
                        for m in ms:
                            if m and m in ln:
                                hit = any(m in r["text"] and r["text"] in ln for lg in logs.values() for r in lg)
                                out["n_explained" if hit else "_"] = out.get("n_explained" if hit else "_", 0) + 1
                                if not hit:
                                    out["unexplained"].append({"file": rel, "marker": _h(m), "owner": ow, "why": "文書の行に公開発話の全文がない"})
                continue
            lg = []
            if tg is not None:
                lg = logs.get(tg) or ([r for (dl, m), v in logs.items() if dl == tg[0] for r in v] if tg[1] == "shared" else [])
            elif Path(p) in [Path(x) for x in extra_files]:
                seen = set()
                for v in logs.values():
                    for r in v:
                        k = (r["utterance_id"], r["text"])
                        if k not in seen:
                            seen.add(k)
                            lg.append(r)
            q = BD.scan_saved23(o, ms_all, persons, lg)
            out["n_explained"] += q["n_explained"]
            out["unexplained"] += [dict(x, file=rel) for x in q["unexplained"]]
    # 本人役の生の応答の公開の欄 ⇔ 通常の記録
    jr = {f"{r['call_id']}:{r['attempt']}": r for r in j if r.get("status") == "ok"}
    for r in raw:
        if r["role"] != "P" or r["attempt_id"] not in jr:
            continue
        obj, err = T22.decode22("P", (r.get("response") or {}).get("text"))
        q = jr[r["attempt_id"]].get("response") or {}
        rx, qx = (obj or {}).get("reaction") or {}, q.get("reaction") or {}
        if err or (obj or {}).get("utterance") != q.get("utterance") or any(rx.get(k) != qx.get(k) for k in ("choice", "to")) or set(q) - {"utterance", "reaction"} or set(qx) - {"choice", "to"}:
            out["public_part_problems"].append(r["attempt_id"][:16])
    out.pop("_", None)
    out["n_unexplained"], out["unexplained"] = len(out["unexplained"]), out["unexplained"][:30]
    out["ok"] = not (out["n_unexplained"] or out["eval_mark_hits"] or out["auth_hits"] or out["unreadable"] or out["raw_text_in_normal"] or out["public_part_problems"] or out["private_figures_in_normal"])
    return out
