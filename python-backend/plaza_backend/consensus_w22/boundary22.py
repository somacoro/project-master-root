"""公開発話の再利用と、私的資料の直接の混入の区別（pw-provenance-v22、開発版・未採用）。

v21 までの検査は、他の人物の私的資料の文（目印）が最終送信予定本文のどこかにあれば止める。本人役が自分の説明の文をそのまま公開で述べると、次の巡の他の本人役・解釈器・FH の本文に、その公開発話として同じ文が入り、
正規の公開発話でも止まる。v22 は検査の対象を狭めず（本文の全体・同じ目印）、一致の一つ一つについて由来を照合する。由来が確認できた一致だけを通し、一つでも確認できなければ止める。

由来の条件（全て満たす）:
  1. 一致の場所が、公開発話の欄である（本人役: public.utterances[].text、解釈器: utterance・context[]、FH: history[].text）。それ以外の場所（説明・場面・数量・提案・指示文など）の一致は確認できない
  2. その欄の文字列の全体が、試行の記録（送信処理が自分で書いた本人役の応答）にある公開発話と同じで、話者・対話・方式（初発は共有）が合い、その時点で既に公開されている巡のものである
  3. 話者が目印の持ち主である。または、持ち主がそれより前の巡に同じ文を公開で述べている（他者の言葉の引用）。持ち主が公開で述べていない文を他の人が述べた時は確認できない（止める）
  4. 目印が人物の私的資料のものである（評価側の識別値・他の班の資料・ファイル名の目印には、由来の確認を当てない）
同じ文字列を含むだけで許可する処理はない。一致の数が、確認できた場所の一致の数と等しい時だけ通す。
"""
import hashlib
import json

from . import BOUNDARY22_VERSION

UTTERANCE_FIELDS22 = {"P": "public.utterances[].text", "I": "utterance・context[].text", "FH": "history[].text"}


def _h(m):
    return hashlib.sha256(m.encode("utf-8")).hexdigest()[:10]


def public_log22(journal_rows, dialogue, method, shared="shared"):
    """試行の記録から、公開された発話の一覧（本人役の応答そのもの）。戻り値: [{utterance_id, person, round, text, call_id, attempt}]。"""
    out = {}
    for r in journal_rows:
        if r.get("role") != "P" or r.get("status") not in ("ok", "replayed") or r.get("dialogue") != dialogue or r.get("method") not in (shared, method):
            continue
        t = (r.get("response") or {}).get("utterance") if isinstance(r.get("response"), dict) else None
        if isinstance(t, str) and t.strip():
            out[(r.get("round"), r.get("person"))] = {"utterance_id": f"round{r.get('round')}-{r.get('person')}", "person": r.get("person"), "round": r.get("round"), "text": t, "call_id": r.get("call_id"), "attempt": r.get("attempt")}
    return [out[k] for k in sorted(out, key=lambda x: (x[0], str(x[1])))]


def _entries(role, user, cur):
    """公開発話の欄の一覧: (場所, 話者, 文, その発話が既に公開されている巡の上限)。"""
    if role == "P":
        return [(f"public.utterances[{i}].text", u.get("speaker"), u.get("text"), cur - 1) for i, u in enumerate((user.get("public") or {}).get("utterances") or [])]
    if role == "FH":
        return [(f"history[{i}].text", u.get("speaker"), u.get("text"), cur) for i, u in enumerate(user.get("history") or [])]
    if role == "I":
        out = [("utterance", user.get("speaker"), user.get("utterance"), cur)]
        for i, c in enumerate(user.get("context") or []):
            if isinstance(c, dict):
                out.append((f"context[{i}].text", c.get("speaker") or c.get("person"), c.get("text") or c.get("utterance"), cur))
        return out
    return []


def explain22(marker, owner, role, user_json, raw_text, log, cur_round):
    """目印 1 つの、本文の中の全ての一致の由来を照合する。戻り値: {ok, n_raw, n_explained, by: [...], why}。"""
    n_raw = raw_text.count(marker)
    by = []
    by_text = {}
    for r in log:
        by_text.setdefault((r["person"], r["text"]), []).append(r)
    first_owner = min((r["round"] for r in log if r["person"] == owner and marker in r["text"]), default=None)
    n_ok = 0
    why = []
    for path, sp, text, upto in _entries(role, user_json or {}, cur_round):
        if not isinstance(text, str) or marker not in text:
            continue
        recs = [r for r in by_text.get((sp, text), []) if r["round"] <= upto]
        if not recs:
            why.append(f"{path}: 公開発話の記録と合わない")
            continue
        r = recs[0]
        if sp != owner and not (first_owner is not None and first_owner < r["round"]):
            why.append(f"{path}: 持ち主が先に公開で述べていない")
            continue
        n_ok += text.count(marker)
        by.append({"field": path, "utterance_id": r["utterance_id"], "person": sp, "round": r["round"], "via": "own_public_utterance" if sp == owner else f"quoted_after_owner_round{first_owner}", "call_id": r["call_id"], "attempt": r["attempt"]})
    if n_ok < n_raw:
        why.append(f"公開発話の欄の外、または由来を確認できない一致 {n_raw - n_ok}")
    return {"ok": n_raw > 0 and n_ok == n_raw, "n_raw": n_raw, "n_explained": n_ok, "by": by, "why": why}


def split_hits22(markers_by_owner, persons, role, self_person, user_json, raw_text, log, cur_round):
    """本文の全ての目印の一致を、由来を確認できたもの（explained）と、できないもの（unexplained。止める）に分ける。"""
    exp, un = [], []
    for owner, ms in markers_by_owner.items():
        if role == "P" and owner == self_person:
            continue
        for m in dict.fromkeys(x for x in ms if x):
            if m not in raw_text:
                continue
            r = explain22(m, owner, role, user_json, raw_text, log, cur_round) if owner in persons else {"ok": False, "n_raw": raw_text.count(m), "n_explained": 0, "by": [], "why": ["由来の確認を当てない種類の目印"]}
            (exp if r["ok"] else un).append({"marker": _h(m), "owner": owner, **{k: r[k] for k in ("n_raw", "n_explained", "by", "why")}})
    return {"version": BOUNDARY22_VERSION, "explained": exp, "unexplained": un}


def _leaves(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _leaves(str(k), f"{path}.<key>")
            yield from _leaves(v, f"{path}.{k}")
    elif isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            yield from _leaves(v, f"{path}[{i}]")
    elif isinstance(o, str):
        s = o.strip()
        if s[:1] in "{[" and len(s) > 2:
            try:
                yield from _leaves(json.loads(s), f"{path}(json)")
                return
            except Exception:  # noqa: BLE001
                pass
        yield path, o


def scan_saved22(obj, markers_by_owner, persons, log):
    """保存物（状態・試行の記録・応答）の走査。目印を含む文字列が、由来を確認できる公開発話そのもの、またはその一部（解釈器の span など）である時だけ説明できる。戻り値: {explained, unexplained}（件数と場所だけ）。"""
    ok_texts = []
    for r in log:
        ok_texts.append(r)
    exp, un = 0, []
    for path, s in _leaves(obj):
        for owner, ms in markers_by_owner.items():
            for m in ms:
                if not m or m not in s:
                    continue
                first_owner = min((r["round"] for r in ok_texts if r["person"] == owner and m in r["text"]), default=None)
                hit = owner in persons and any(s in r["text"] and (r["person"] == owner or (first_owner is not None and first_owner < r["round"])) for r in ok_texts)
                if hit:
                    exp += 1
                else:
                    un.append({"path": path, "marker": _h(m), "owner": owner})
    return {"n_explained": exp, "unexplained": un}
