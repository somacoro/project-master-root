"""I′ の構造化出力の受け側の局所修正（pw-interpret-v26、開発版・未採用）。I′ の指示文・仕様・応答は変えない。

interpret24 の前で根拠の写しを整え（元の応答は変えない）、後でイベントの範囲と維持の扱いを直す。規則は RULES26_DEFAULT で 1 つずつ切り替え、全て無効なら interpret24 と同じ結果を返す。
  not_required_surface      … 地表の項目の not_required を、要求しない記録（not_requested14）にする。水準・重み・禁止・撤回にしない
  multi_logic_from_text     … 場所が複数で結び方が空の時、引用文の表記から両方・どちらかを読む。読めなければ従来どおり（保留・棄却）
  near_tree_relation        … 木の近くの席の項目に付いた『木のそば』だけの関係を、項目の定義と重ねて数えない
  paving_places             … 舗装の希望の場所を保つ（トイレ周辺・方角。決まらない言い方は敷地全体にせず、範囲未確定）
  maintain_without_increase … v13 の項目の維持を、水準（基準案の値以上）と保留の記録だけにする（増やす希望を作らない）
  trace                     … イベントに I′ の根拠の番号を付ける（記録だけ）
"""
import copy
import re

from ..consensus_w2 import extract2 as X2
from ..consensus_w13 import interpret13 as I13
from ..consensus_w24 import interpret24 as I24
from . import INTERPRET26_VERSION
from . import places26 as P26

RULES26_DEFAULT = {"not_required_surface": False, "multi_logic_from_text": False, "near_tree_relation": False, "paving_places": False, "maintain_without_increase": False, "trace": False}
RULES26_ON = {k: True for k in RULES26_DEFAULT}
NEAR_ITEMS = ("rest_seats", "seats_near_any_tree", "seats_near_existing", "seats_near_planted")
RX_NEAR = re.compile(r"^(?:(東西|南北|東|西|南|北)側?の)?(?:木|樹木)(?:の?(?:そば|近く|周り|まわり|下|もと|傍)|陰)$")
SURF = set(I13.SURF_ITEMS)
R1 = I13.R1


def rules_of(rules26):
    r = dict(RULES26_DEFAULT, **(rules26 or {}))
    bad = sorted(set(r) - set(RULES26_DEFAULT) - {"toilet_margin_m"})
    if bad:
        raise ValueError(f"interpret26 の規則にない名前: {bad}")
    return r


def scopes26(scopes, scene, rules26=None):
    return P26.scopes26(scopes, scene, rules26)


def _single(it, label):
    return dict(copy.deepcopy(it), scope={"type": "label", "labels": [label], "logic": None, "text": None})


def normalize26(output, r):
    """根拠の写しを整える。戻り値: (整えた出力, [整えた根拠ごとの {raw, place, held}], 記録, 直接作る記録の材料)。"""
    ev = output.get("evidence") if isinstance(output, dict) else None
    if not isinstance(ev, list):
        return output, [], [], []
    items, tags, log, direct = [], [], [], []

    def put(it, i, **tag):
        items.append(it)
        tags.append(dict(tag, raw=i))
    for i, raw in enumerate(ev):
        it = raw
        if not isinstance(it, dict):
            put(it, i)
            continue
        item, t, sc = it.get("item"), it.get("type"), dict(it.get("scope") or {})
        if r["not_required_surface"] and t == "not_required" and item in SURF:
            direct.append({"raw": i, "kind": "not_requested14", "it": it})
            log.append({"rule": "not_required_surface", "raw": i, "item": item})
            continue
        if r["near_tree_relation"] and item in NEAR_ITEMS and sc.get("type") == "relation":
            m = RX_NEAR.match(P26.n(sc.get("text")))
            if m:
                d = list(m.group(1) or "")
                sc = {"type": "none", "labels": [], "logic": None, "text": None} if not d else {"type": "label" if len(d) == 1 else "multi", "labels": d, "logic": None if len(d) == 1 else "each", "text": None}
                it = dict(copy.deepcopy(it), scope=sc)
                log.append({"rule": "near_tree_relation", "raw": i, "item": item, "relation": raw["scope"].get("text"), "scope": d or "site", "note": "項目の定義（木から 3.5 m 以内の席）と同じ近さ。木陰・温熱の達成ではない"})
        if r["multi_logic_from_text"] and sc.get("type") == "multi" and sc.get("logic") in (None, ""):
            lg, basis = P26.logic_of(it.get("span"), sc.get("labels") or [])
            if lg:
                sc = dict(sc, logic=lg)
                it = dict(copy.deepcopy(it), scope=sc)
                log.append({"rule": "multi_logic_from_text", "raw": i, "item": item, "labels": sc["labels"], "logic": lg, "basis": basis})
        if r["paving_places"] and item == "surf_paved" and t not in ("importance_comparison", "situational_priority", "conditional_concession"):
            st, labs = sc.get("type"), sc.get("labels") or []
            if st in ("relation", "undefined_place"):
                pl = P26.places_of(sc.get("text"))
                if pl is None:
                    direct.append({"raw": i, "kind": "held13", "it": it, "detail": f"舗装の場所『{sc.get('text')}』を公開の範囲に対応づけられない（敷地全体にしない）"})
                    log.append({"rule": "paving_places", "raw": i, "item": item, "text": sc.get("text"), "places": None})
                    continue
                for p in pl:
                    put(_single(it, p["label"]), i, place=p["label"], coarse=p["coarse"])
                log.append({"rule": "paving_places", "raw": i, "item": item, "text": sc.get("text"), "places": [p["label"] for p in pl], "coarse": [p["label"] for p in pl if p["coarse"]]})
                continue
            if st == "multi":
                if sc.get("logic") != "each":
                    direct.append({"raw": i, "kind": "held13", "it": it, "detail": "scope_logic（舗装の複数の範囲の結び方が決まらない、またはどちらか）"})
                    log.append({"rule": "paving_places", "raw": i, "item": item, "labels": labs, "places": None})
                    continue
                for lb in labs:
                    put(_single(it, lb), i, place=lb)
                log.append({"rule": "paving_places", "raw": i, "item": item, "labels": labs, "places": list(labs)})
                continue
        put(it, i)
    return dict(output, evidence=items), tags, log, direct


def _scope_label(sc):
    return None if not sc else sc.get("label")


def _match(e, items, tags):
    """イベント → 整えた根拠の番号。発話の中で、引用文の全体・項目・範囲が一致するものだけ。"""
    if e.get("acquired_by") not in (None, R1) or not e.get("span"):
        return []
    tg = e.get("target") or {}
    it_, pair = tg.get("item"), tg.get("items")
    hit = [j for j, x in enumerate(items) if isinstance(x, dict) and P26.n(x.get("span")) == P26.n(e["span"])]
    if len(hit) > 1:
        h2 = [j for j in hit if (it_ is not None and I13.ALIASES.get(items[j].get("item"), items[j].get("item")) == it_) or (pair and set((items[j].get("comparison") or {}).get(k) for k in ("preferred", "over")) == set(pair)) or (it_ is None and not pair and items[j].get("type") == e.get("iprime_type"))]
        hit = h2 or hit
    if len(hit) > 1:
        lb = _scope_label(tg.get("scope"))
        h3 = [j for j in hit if lb is not None and lb in ((items[j].get("scope") or {}).get("labels") or [])]
        hit = h3 or hit
    return hit


def interpret26(output, utterance, X, vocab, order=(), rules26=None, **kw):
    r = rules_of(rules26)
    if not any(r[k] for k in RULES26_DEFAULT):
        return I24.interpret24(output, utterance, X, vocab, order, **kw)
    out2, tags, log, direct = normalize26(output, r)
    res = I24.interpret24(out2, utterance, X, vocab, order, **kw)
    evs = [copy.deepcopy(e) for e in res["events"]]
    items = out2.get("evidence") if isinstance(out2, dict) and isinstance(out2.get("evidence"), list) else []
    geo = P26.scopes26(X.geo, X.scene, r) if r["paving_places"] else None
    for d in direct:
        it = d["it"]
        com = dict(I13._common(it, utterance, R1, f"interpret26.{d['kind']}"), extractor=INTERPRET26_VERSION)
        labs = ((it.get("scope") or {}).get("labels") or [])
        if d["kind"] == "not_requested14":
            scs = [X2.resolve_scope(X.geo, X.regions, lb, it["item"]) for lb in labs] or [None]
            for sc in scs:
                evs.append(dict(com, kind="not_requested14", target={"item": it["item"], "scope": sc}, direction="-", negation_class15="not_requested", valid={"scope": "persistent", "from_proposal": utterance.get("base_proposal_id")}, evidence_ref26=[d["raw"] + 1],
                                note15="地表の種類を求めていない（構造化の not_required）。希望・最低水準・禁止・撤回・比較にしない（記録だけ）"))
        else:
            evs.append(dict(com, kind="held13", reason="meaning_unresolved", detail=d["detail"], target={"item": it["item"], "scope_labels": labs, "scope_text": (it.get("scope") or {}).get("text")}, usable=False, evidence_ref26=[d["raw"] + 1]))
    for e in evs:
        hit = _match(e, items, tags) if "evidence_ref26" not in e else None
        tg = e.get("target") or {}
        if r["paving_places"] and tg.get("item") == "surf_paved" and (tg.get("scope") or {}).get("kind") == "unresolved" and _scope_label(tg.get("scope")) == "トイレ" and geo and P26.TOILET in geo:
            g = geo[P26.TOILET]
            e["target"] = dict(tg, scope={"kind": "geographic", "label": P26.TOILET, "basis": g["basis"]})
        if r["paving_places"] and hit and any(tags[j].get("coarse") for j in hit) and tg.get("item") == "surf_paved":
            e["place_coarse26"] = "方角の範囲として扱い、通路の位置は特定していない"
        if r["maintain_without_increase"] and e.get("kind") == "wish" and e.get("maintain") is True and e.get("direction") == "+":
            e.update(direction="maintain", evaluability={"category": 2 if tg.get("scope") else 1, "reason": "維持（発話時の基準案の値を下限とする水準で扱い、増やす希望にしない）"}, rule26="maintain_without_increase")
            log.append({"rule": "maintain_without_increase", "raw": sorted({tags[j]["raw"] for j in hit or []}), "item": tg.get("item"), "scope": _scope_label(tg.get("scope"))})
        if hit is not None:
            e["evidence_ref26"] = sorted({tags[j]["raw"] + 1 for j in hit})
    if not r["trace"]:
        for e in evs:
            e.pop("evidence_ref26", None)
    return dict(res, events=evs, normalized26=log)


def store_copy(store, p):
    """人物別記録の本体の写し（追跡の記録だけに使う）。"""
    ps = store.p[p]
    wishes = [{"item": k[0], "key": k[1], **{q: copy.deepcopy(w.get(q)) for q in ("wish_id", "status", "direction", "scope_key", "utterance_ids", "spans", "note")}} for k, w in ps.wishes.items()]
    lists = {k: [{q: copy.deepcopy(e.get(q)) for q in ("ev_id", "kind", "span", "utterance_id", "target", "detail", "reason", "status", "evidence_ref26")} for e in v] for k, v in ps.lists.items() if v and isinstance(v, list) and all(isinstance(e, dict) for e in v)}
    lv = [copy.deepcopy({q: x.get(q) for q in ("person", "target", "level", "span", "utterance_id", "evidence_ref26", "ev_id")}) for x in store.levels_active() if x.get("person") == p]
    return {"wishes": wishes, "lists": lists, "levels": lv, "n_comparisons": len(ps.comparisons)}
