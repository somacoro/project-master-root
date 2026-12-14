"""R1: 抽出イベントと正解イベントの照合（pw-r1-score-v1、評価側。支援側のモジュールはこれを読まない）。

採点の単位:
  イベントの核 … 種類＋対象（単一項目の種類は item、比較・譲歩は preferred と over、受容・未対応・確認は種類だけ）
  副次の欄     … 適用範囲 scope、領域ラベル region_label、変更の印 change_marker、条件の有無 condition、根拠の範囲 span（原文の部分かつ正解の手掛かりと重なる）
対応付け（一対一）:
  1) 核が同じ予測と必須の正解  2) 核が同じ予測と任意の正解（任意: 出ても出なくても減点しない）
  3) 種類だけ同じ予測と残りの必須の正解（partial。比較の向きの逆転はここで数える）
  残った予測は余計（extra。核が既に一致した予測と同じなら duplicate）、残った正解は欠落（missing）
発話単位: exact（欠落・余計・partial なし、副次の欄も一致）／core（欠落・余計・partial なし）。複数解釈は事前に列挙した
  alternatives のどれかに一致すればよい（最もよく一致するものを採る）。事後に正解を追加しない。
"""
from . import R1_SCORE_VERSION
from ..consensus_w import evidence as EV

RULES = {
    "version": R1_SCORE_VERSION,
    "core": "kind + item（単一項目）／ kind + preferred + over（比較・譲歩）／ kind（受容・未対応・確認）",
    "secondary": ["scope", "region_label", "change_marker", "condition", "span"],
    "region_rule": "正解に領域ラベルが無いなら予測も無いこと。あれば予測がそれを含むか、それに含まれること（東／東側）",
    "span_rule": "予測の span が発話の部分文字列で、正解の span_hint を含むか、span_hint に含まれる（重なりの判定。手掛かりが無ければ部分文字列であればよい）",
    "matching": "必須の核一致 → 任意の核一致 → 種類だけ一致（partial）→ 余計・欠落。一対一",
    "alternatives": "事前に列挙した解釈のどれかに一致すれば正解。採点後に追加しない",
    "abstain": "規則抽出器の X-not-extracted（no_rule_matched）は保留として数え、イベントを出さない",
    "precision_recall": "TP=必須の核一致。適合率の分母=予測イベント数−任意の核一致、再現率の分母=必須の正解イベント数",
    "spurious_weight_update": "正解（採用した解釈）に importance_comparison が無いのに予測に importance_comparison がある",
    "direction_reversal": "比較・譲歩で preferred と over が正解と逆",
    "undeterminable": "形式は有効だが採点者がどの解釈にも対応づけられない値は判定不能として別に数え、分母から除かない",
}
SINGLE = ("wish", "op_goal", "conditional_wish", "sufficiency", "withdrawal", "not_required", "observed_relation")
PAIR = ("importance_comparison", "conditional_concession")


def core(e):
    k = e["kind"]
    if k in SINGLE:
        return (k, e.get("item"))
    if k in PAIR:
        return (k, e.get("preferred"), e.get("over"))
    return (k,)


def from_llm(e):
    return {"kind": e["kind"], "item": e.get("item"), "preferred": e.get("preferred"), "over": e.get("over"), "scope": e.get("scope"),
            "region_label": e.get("region_label"), "change_marker": bool(e.get("change_marker")),
            "condition": bool(e.get("condition_text")) if e["kind"] == "conditional_wish" else None, "span": e.get("span")}


def from_rule(ev):
    """consensus_w の規則抽出（＋十分性の規則）の根拠 → 採点の形。informational は落とし、X-not-extracted は保留。"""
    if ev.get("informational"):
        return None
    if ev.get("no_rule_matched"):
        return "abstain"
    t = ev.get("target") or {}
    k = ev["kind"]
    item = t.get("item")
    if k == "conditional_wish":
        item = (t.get("items") or [None])[0]
    comp = ev.get("comparison") or {}
    labels = t.get("region_labels") or EV.find_region_labels(ev.get("span") or "")
    sc = {"relative_to_base_proposal": "relative_to_base"}.get(ev.get("scope"), ev.get("scope")) or "none"
    return {"kind": k, "item": item, "preferred": comp.get("preferred"), "over": comp.get("over"), "scope": sc,
            "region_label": labels[0] if labels else None, "change_marker": bool(ev.get("change_marker")),
            "condition": bool((ev.get("condition") or {}).get("text")) if k == "conditional_wish" else None, "span": ev.get("span")}


def region_ok(p, g):
    """領域ラベル: 正解に無いなら予測も無い。正解にあれば、予測がそれを含むか、それに含まれる（「東」と「東側」を同じとみなす）。"""
    p = p or None
    if g is None:
        return p is None
    return p is not None and (g in p or p in g)


def _secondary(p, g, utterance):
    bad = []
    if g.get("scope") is not None and p.get("scope") != g["scope"]:
        bad.append("scope")
    if "region_label" in g and not region_ok(p.get("region_label"), g["region_label"]):
        bad.append("region_label")
    if g.get("change_marker") is not None and bool(p.get("change_marker")) != g["change_marker"]:
        bad.append("change_marker")
    if g.get("condition") is not None and bool(p.get("condition")) != g["condition"]:
        bad.append("condition")
    sp, hint = p.get("span") or "", g.get("span_hint")
    if not sp or sp not in utterance or (hint and not (hint in sp or sp in hint)):
        bad.append("span")
    return bad


def match_one(pred, gold_set, utterance):
    req = [g for g in gold_set if not g.get("optional")]
    opt = [g for g in gold_set if g.get("optional")]
    P = list(range(len(pred)))
    used_p, m_req, m_opt, partial = set(), {}, {}, []
    for gi, g in enumerate(req):
        for pi in P:
            if pi not in used_p and core(pred[pi]) == core(g):
                used_p.add(pi)
                m_req[gi] = pi
                break
    for gi, g in enumerate(opt):
        for pi in P:
            if pi not in used_p and core(pred[pi]) == core(g):
                used_p.add(pi)
                m_opt[gi] = pi
                break
    for gi, g in enumerate(req):
        if gi in m_req:
            continue
        for pi in P:
            if pi not in used_p and pred[pi]["kind"] == g["kind"]:
                used_p.add(pi)
                rev = g["kind"] in PAIR and pred[pi].get("preferred") == g.get("over") and pred[pi].get("over") == g.get("preferred")
                partial.append({"gold": g, "pred": pred[pi], "direction_reversed": rev})
                break
    matched_cores = [core(pred[pi]) for pi in list(m_req.values()) + list(m_opt.values())]
    extra, dup = [], []
    for pi in P:
        if pi in used_p:
            continue
        (dup if core(pred[pi]) in matched_cores else extra).append(pred[pi])
    partial_g = [id(x["gold"]) for x in partial]
    missing = [g for gi, g in enumerate(req) if gi not in m_req and id(g) not in partial_g]
    sec = {gi: _secondary(pred[pi], req[gi], utterance) for gi, pi in m_req.items()}
    sec_bad = sorted({b for v in sec.values() for b in v})
    core_ok = not missing and not extra and not dup and not partial
    has_cmp_gold = any(g["kind"] == "importance_comparison" for g in gold_set)
    spurious = (not has_cmp_gold) and any(p["kind"] == "importance_comparison" for p in pred)
    # 種類の取り違え（欠落した正解と余計な予測の組）
    confusion = [{"gold_kind": g["kind"], "pred_kind": x["kind"]} for g, x in zip(missing, extra)]
    return {"n_pred": len(pred), "n_req": len(req), "tp": len(m_req), "opt_matched": len(m_opt), "partial": partial, "missing": missing,
            "extra": extra, "duplicate": dup, "secondary_bad": sec_bad, "core_exact": core_ok, "exact": core_ok and not sec_bad,
            "direction_reversed": sum(1 for x in partial if x["direction_reversed"]), "spurious_weight_update": spurious,
            "confusion": confusion}


def score_item(pred, item):
    """item: {"utterance", "gold": [...], "alternatives": [[...], ...]}。最もよく一致する解釈を採る。"""
    sets = [item["gold"]] + list(item.get("alternatives") or [])
    best, bi = None, 0
    for i, gs in enumerate(sets):
        r = match_one(pred, gs, item["utterance"])
        key = (r["exact"], r["core_exact"], r["tp"] - len(r["missing"]) - len(r["extra"]) - len(r["partial"]))
        if best is None or key > best[0]:
            best, bi = (key, r), i
    r = best[1]
    r["interpretation_used"] = "gold" if bi == 0 else f"alternative_{bi}"
    return r
