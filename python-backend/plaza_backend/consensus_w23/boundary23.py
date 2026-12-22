"""公開発話の再利用の由来の照合（pw-provenance-v23、開発版・未採用）。boundary22 は変えない。検査の対象（本文の全体・目印）は狭めない。

boundary22 からの差:
  1. 同じ人が同じ文を複数の巡で述べた時、v22 は最初の記録だけに結び付けていた（発話 ID・巡・公開されていた時点が違いうる）。v23 は、公開履歴の並びそのものを記録と照合し、欄の一つ一つを正しい発話 ID・巡に結ぶ。
     本人役の public.utterances と解釈器の context は巡の欄を持たないので、並びの全体（文脈が打ち切られた時は末尾）が記録と一致する時だけ結ぶ。FH の history は巡の欄で結ぶ。並びが合わない・記録より多く現れる時は、由来を確認できないとして止める
  2. 記録は同じ実行 ID の行だけを使う（別の実行の公開発話を由来にしない）
  3. 保存物の走査で、文字列の置かれた欄（発話・根拠の部分・発話 ID）も確かめる。公開発話の一部でも、発話を入れる欄でない場所にあれば確認できないとする
"""
import json

from ..consensus_w22 import boundary22 as B22
from . import BOUNDARY23_VERSION

_h = B22._h
TEXT_KEYS23 = ("text", "utterance", "span", "spans", "matched", "clause", "clause23", "statement", "evidence_span")


def public_log23(journal_rows, dialogue, method, run_id=None, shared="shared"):
    rows = [r for r in journal_rows if run_id is None or r.get("run_id") == run_id]
    return B22.public_log22(rows, dialogue, method, shared)


def _tail(entries, recs):
    """欄の並びと記録の並びの照合（全体、または打ち切られた文脈の末尾）。一致しなければ None。"""
    n = len(entries)
    if not n or n > len(recs):
        return None
    t = recs[-n:]
    return t if all((e[1], e[2]) == (r["person"], r["text"]) for e, r in zip(entries, t)) else None


def bind_entries23(role, user, log, cur):
    """公開発話の欄 → 記録。戻り値: [(場所, 話者, 文, 記録 or None, 合わない理由)]。"""
    ok = lambda t: isinstance(t, str) and t.strip()  # noqa: E731
    out = []
    if role == "P":
        es = [(f"public.utterances[{i}].text", u.get("speaker"), u.get("text")) for i, u in enumerate((user.get("public") or {}).get("utterances") or []) if ok(u.get("text"))]
        recs = [r for r in log if r["round"] < cur]
        t = _tail(es, recs) if len(es) == len(recs) else None                          # 本人役の公開履歴は打ち切らない
        return [(p, s, x, t[i] if t else None, None if t else "公開履歴の並びが発話の記録と合わない") for i, (p, s, x) in enumerate(es)]
    if role == "FH":
        by = {(r["round"], r["person"]): r for r in log if r["round"] <= cur}
        used = set()
        for i, u in enumerate(user.get("history") or []):
            if not ok(u.get("text")):
                continue
            k = str(u.get("round")).replace("round", "")
            r = by.get((int(k), u.get("speaker"))) if k.isdigit() else None
            r = r if r is not None and r["text"] == u.get("text") and r["utterance_id"] not in used else None          # 一つの記録は一つの欄にだけ結ぶ
            if r is not None:
                used.add(r["utterance_id"])
            out.append((f"history[{i}].text", u.get("speaker"), u.get("text"), r, None if r else "その巡のその人の発話の記録と合わない"))
        return out
    if role == "I":
        sp, tx = user.get("speaker"), user.get("utterance")
        r = next((x for x in log if x["round"] == cur and x["person"] == sp and x["text"] == tx), None)
        out.append(("utterance", sp, tx, r, None if r else "解釈の対象の発話が、今の巡の記録と合わない"))
        es = [(f"context[{i}].text", c.get("speaker") or c.get("person"), c.get("text") or c.get("utterance")) for i, c in enumerate(user.get("context") or []) if isinstance(c, dict) and ok(c.get("text") or c.get("utterance"))]
        t = _tail(es, [x for x in log if x["round"] < cur])                             # 文脈は、その発話の人が見ていた履歴（前の巡まで）
        out += [(p, s, x, t[i] if t else None, None if t else "文脈の並びが、前の巡までの発話の記録と合わない") for i, (p, s, x) in enumerate(es)]
        return out
    return out


def explain23(marker, owner, bound, raw_text, log):
    n_raw, by, why, n_ok = raw_text.count(marker), [], [], 0
    first_owner = min((r["round"] for r in log if r["person"] == owner and marker in r["text"]), default=None)
    for path, sp, text, r, bad in bound:
        if not isinstance(text, str) or marker not in text:
            continue
        if r is None:
            why.append(f"{path}: {bad}")
            continue
        if sp != owner and not (first_owner is not None and first_owner < r["round"]):
            why.append(f"{path}: 持ち主が先に公開で述べていない")
            continue
        n_ok += text.count(marker)
        by.append({"field": path, "utterance_id": r["utterance_id"], "person": sp, "round": r["round"], "public_from_round": r["round"] + 1, "via": "own_public_utterance" if sp == owner else f"quoted_after_owner_round{first_owner}", "call_id": r["call_id"], "attempt": r["attempt"]})
    if n_ok < n_raw:
        why.append(f"公開発話の欄の外、または由来を確認できない一致 {n_raw - n_ok}")
    return {"ok": n_raw > 0 and n_ok == n_raw, "n_raw": n_raw, "n_explained": n_ok, "by": by, "why": why}


def split_hits23(markers_by_owner, persons, role, self_person, user_json, raw_text, log, cur):
    exp, un, bound = [], [], None
    for owner, ms in markers_by_owner.items():
        if role == "P" and owner == self_person:
            continue
        for m in dict.fromkeys(x for x in ms if x):
            if m not in raw_text:
                continue
            bound = bound if bound is not None else bind_entries23(role, user_json or {}, log, cur)
            r = explain23(m, owner, bound, raw_text, log) if owner in persons else {"ok": False, "n_raw": raw_text.count(m), "n_explained": 0, "by": [], "why": ["由来の確認を当てない種類の目印"]}
            (exp if r["ok"] else un).append({"marker": _h(m), "owner": owner, **{k: r[k] for k in ("n_raw", "n_explained", "by", "why")}})
    return {"version": BOUNDARY23_VERSION, "explained": exp, "unexplained": un}


# ------------------------------------------------------------------------------------ 保存物
def _ids(d):
    """その欄を持つ記録が指す発話の ID（あれば）。"""
    out = set()
    if isinstance(d.get("utterance_id"), str):
        out.add(d["utterance_id"])
    if isinstance(d.get("utterance_ids"), list):
        out |= {x for x in d["utterance_ids"] if isinstance(x, str)}
    if d.get("role") == "P" and isinstance(d.get("round"), int) and isinstance(d.get("person"), str):
        out.add(f"round{d['round']}-{d['person']}")
    return out


def _leaves(o, path, key, ids):
    if isinstance(o, dict):
        i2 = _ids(o) or ids
        for k, v in o.items():
            yield f"{path}.<key>", "<key>", str(k), i2
            yield from _leaves(v, f"{path}.{k}", str(k), {k} if isinstance(k, str) and k.startswith("round") and "-" in k else i2)
    elif isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            yield from _leaves(v, f"{path}[{i}]", key, ids)
    elif isinstance(o, str):
        s = o.strip()
        if s[:1] in "{[" and len(s) > 2:
            try:
                yield from _leaves(json.loads(s), f"{path}(json)", key, ids)
                return
            except Exception:  # noqa: BLE001
                pass
        yield path, key, o, ids


def scan_saved23(obj, markers_by_owner, persons, log):
    """保存物の走査。目印を含む文字列は、発話を入れる欄にあり、公開発話（その記録が発話 ID を持つ時はその発話）の全体か一部で、持ち主の条件を満たす時だけ説明できる。戻り値: {n_explained, unexplained}（場所とハッシュだけ）。"""
    exp, un = 0, []
    for path, key, s, ids in _leaves(obj, "", None, set()):
        for owner, ms in markers_by_owner.items():
            for m in ms:
                if not m or m not in s:
                    continue
                first_owner = min((r["round"] for r in log if r["person"] == owner and m in r["text"]), default=None)
                cand = [r for r in log if (not ids or r["utterance_id"] in ids) and s in r["text"] and (r["person"] == owner or (first_owner is not None and first_owner < r["round"]))]
                if owner in persons and key in TEXT_KEYS23 and cand:
                    exp += 1
                else:
                    un.append({"path": path[-160:], "marker": _h(m), "owner": owner, "why": "発話を入れる欄でない" if key not in TEXT_KEYS23 else "その発話の記録にない"})
    return {"version": BOUNDARY23_VERSION, "n_explained": exp, "unexplained": un}
