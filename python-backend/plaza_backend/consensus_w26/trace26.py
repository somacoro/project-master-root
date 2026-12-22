"""根拠の番号ごとの追跡（pw-trace-v26、分析側だけ。支援の計算には使わない）。

1 つの根拠（発話 ID・番号）について、イベント → 人物別記録 → 達成条件 → 採点の項目 → 測定量 → 選択案での値を、記録のキーで結ぶ。項目名だけ・引用文の部分一致では結ばない。
記録・効用・下限・場所の保持・選択案での実現は、別々の欄にする。
"""
from ..consensus_w2.wishset2 import scope_key
from . import places26 as P26

STATE_JA = {"utility": "重み付き効用に入る", "floor": "下回らない水準として評価される", "floor_zero": "下限になるが、基準の値が 0", "record_only": "記録だけ（要求しない・反応・未対応）", "held": "保留", "rejected": "検証で棄却", "not_evaluated": "記録はあるが採点に入らない"}


def wanted_places(e):
    """根拠が述べた場所（公開の語）。述べていなければ空。"""
    sc = e.get("scope") or {}
    if sc.get("labels"):
        return [P26.TOILET if x == "トイレ" else x for x in sc["labels"]]
    if sc.get("type") in ("relation", "undefined_place") and sc.get("text"):
        if "木" in sc["text"] and "トイレ" not in sc["text"]:
            return []                                                        # 木の近さは項目の定義に含まれる（場所の名前ではない）
        p = P26.places_of(sc["text"])
        return [P26.TOILET if x["label"] == "トイレ" else x["label"] for x in p] if p else [f"?{sc['text']}"]
    return []


def events_of(events, uid, n):
    return [e for e in events if e.get("utterance_id") == uid and n in (e.get("evidence_ref26") or [])]


def row_of(uid, person, n, e, events, rejected_idx, detail, base, chosen):
    """detail: 記録の写し（records_detail26 の人物の分）。base・chosen: 採点の行（compact 形式。なければ None）。"""
    ev = events_of(events, uid, n)
    out = {"utterance_id": uid, "person": person, "n": n, "type": e.get("type"), "item": e.get("item"), "direction": e.get("direction"), "span": e.get("span"), "place_stated": wanted_places(e), "place_raw": (e.get("scope") or {}).get("labels") or (e.get("scope") or {}).get("text"),
           "events": [{"kind": x.get("kind"), "item": (x.get("target") or {}).get("item"), "scope": scope_key((x.get("target") or {}).get("scope")), "label": ((x.get("target") or {}).get("scope") or {}).get("label"), "direction": x.get("direction"), "level": (x.get("level") or {}).get("value"), "ambiguous": len(x.get("evidence_ref26") or []) > 1} for x in ev]}
    out["acceptance"] = "棄却" if (n - 1) in rejected_idx else "保留" if any(x["kind"] == "held13" for x in out["events"]) else "受理" if ev else "イベントなし"
    wk = [(x["item"], x["scope"]) for x in out["events"] if x["kind"] == "wish"]
    recs = [w for w in (detail or {}).get("wishes") or [] if uid in (w["utterance_ids"] or []) and (w["item"], w["key"].split("~")[0]) in wk and e.get("span") in (w["spans"] or [])]
    out["record_keys"] = [f"{w['item']}|{w['key']}" for w in recs]
    out["record_status"] = sorted({w["status"] for w in recs})
    lv = [x for x in out["events"] if x["kind"] == "level_goal"]
    util, floor = [], []
    for r_, tgt in ((base, "base"), (chosen, "chosen")):
        if not r_:
            continue
        for w in recs:
            for wid, v, s in (r_["pp"].get(person, {}).get("detail", {}).get(w["item"]) or []):
                if wid == w["wish_id"]:
                    if tgt == "base":
                        util.append({"wish_id": wid, "weight": r_["pp"][person]["w"].get(w["item"]), "base": v, "s_base": round(s, 4)})
                    else:
                        for u in util:
                            if u["wish_id"] == wid:
                                u.update(chosen=v, s_chosen=round(s, 4))
        for x in lv:
            for q in r_["levels"]:
                if q[0] == person and q[1] == x["item"] and (q[2] or "site") in (x["scope"], x["label"]):      # 採点の水準の行は表示名（西）、イベントの鍵は geo:西
                    if tgt == "base":
                        floor.append({"item": q[1], "scope": q[2], "level": q[4], "base": q[5], "met_base": q[6]})
                    else:
                        for f in floor:
                            if (f["item"], f["scope"]) == (q[1], q[2]):
                                f.update(chosen=q[5], met_chosen=q[6])
    out["utility"], out["floor"] = util, floor
    sc = {x["scope"] for x in out["events"] if x["kind"] not in ("held13",)}
    want = set(out["place_stated"])
    got = {s.split(":", 1)[1] for s in sc if s.startswith("geo:")} | ({"中央"} if any(s.startswith("use:") for s in sc) else set())
    out["place_kept"] = None if not want else sorted(want & got)
    out["place_lost"] = sorted(want - got) if want else []
    kinds = {x["kind"] for x in out["events"]}
    out["state"] = ("rejected" if out["acceptance"] == "棄却" else "held" if out["acceptance"] == "保留" or ("held_needs_new_evaluation" in out["record_status"] and not floor) else "record_only" if kinds and kinds <= {"not_requested14", "unsupported", "acceptance", "plan_reaction"} else
                    "utility" if util else "floor_zero" if floor and all((f["level"] or 0) <= 0 for f in floor) else "floor" if floor else "not_evaluated" if ev else "rejected")
    # 選択案での実現（この記録の測り方で。評価側の測り方は paving26・cases26 で別に見る）
    if chosen is not None:
        inc = [u["chosen"] > u["base"] + 1e-9 for u in util if u.get("chosen") is not None and u.get("base") is not None]
        kp = [f["chosen"] >= f["base"] - 1e-9 for f in floor if f.get("chosen") is not None and f.get("base") is not None]
        out["realized_by_record_measure"] = {"increased": inc or None, "kept": kp or None} if (inc or kp) else None
    return out
