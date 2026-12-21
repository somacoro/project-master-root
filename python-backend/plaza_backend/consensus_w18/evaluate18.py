"""独立評価（pw-evaluate-v18、開発版・未採用）。評価側だけで使う。支援側の解釈・人物別記録・推定重み・候補の採点は読まない。evaluate14 は変えない。

evaluate14 からの差:
  1. 公開原発話からの重点希望の判定（focus_public18）を、対象（項目）・向き（増やす・減らす・保つ）・範囲・有効期間・根拠（発話 ID と一致した文）に分ける。
     既存の木と新植、増加と減少、存在（数）と維持、数量と空間関係（木の近くの席・屋根の下の席・中央とつながるステージ）を別の項目・向きにする。
     「木」だけで既存か新植か決まらない時は、重点不明（ambiguous_target）にする。重点不明を私的条件や支援側の推定重みで補わない。
  2. 一時点の評価（evaluate_step18）は方式の名前・種類を引数に取らない。FH・A・B のどれにも同じ入力（基準案・次案の結果・共通の候補・公開発話・評価側の条件）で同じ処理を当てる。
     改善の機会は、方式の候補集合ではなく共通の候補（同じ公開環境・編集権限で基準案から列挙した候補）で数える。
  3. 結果の区分（outcome）を 1 つの欄にする。本人の重点の改善・維持・悪化、他者の直前に充足していた条件の維持・悪化、既充足 0 件・測定不能（どちらも維持成功に含めない）、
     候補不足・探索打切り・改善候補なし、無効案・合意案なし・技術失敗・未実行を分ける。双方の条件充足（both_conditions_met）は別の欄。
"""
import re
import unicodedata

from . import EVALUATE18_VERSION

NEXT_KINDS = ("proposed", "no_change", "invalid", "no_agreement", "technical_failure", "missing", "not_run")
EXCLUDE_KINDS = {"invalid": "invalid_proposal", "no_agreement": "no_agreement", "technical_failure": "technical_failure", "missing": "missing", "not_run": "not_run"}
LABELS = ("東", "西", "南", "北", "中央", "真ん中")
# (正規表現, 項目, 既存／新植の別, 空間関係か)。上から順に当てる（長い・具体的なものが先）
ITEM_RULES = [
    (r"新し(?:い|く植えた)木の(?:近く|そば|下|陰)|新植の木の(?:近く|そば)", "seats_near_planted", "planted", True),
    (r"(?:今ある|既存の|元からある|もとからある|初めからある|前からある)木の(?:近く|そば|下|陰)", "seats_near_existing", "existing", True),
    (r"木の(?:近く|そば|下|陰)|木陰", "seats_near_any_tree", None, True),
    (r"屋根の下(?:で|に|の)?[^、。]{0,8}?(?:机|テーブル)", "covered_social_spots", None, True),
    (r"屋根の下|屋根つきの(?:席|ベンチ)", "covered_seats", None, True),
    (r"屋根", "roof_count", None, False),
    (r"(?:今ある|既存の|元からある|もとからある|初めからある|前からある)木", "trees_preserved", "existing", False),
    (r"新しい木|新しく木|木を(?:新しく)?植え|植樹|新植|木を増や", "planted_trees", "planted", False),
    (r"木を(?:残|守|切らな|伐らな)|木は(?:残|守|切らな)", "trees_preserved", "existing", False),
    (r"木", "trees_ambiguous", None, False),
    (r"(?:中央|広場)と(?:つなが|一体)[^、。]{0,6}?ステージ|ステージ[^、。]{0,8}?(?:中央|広場)と(?:つなが|一体)", "stage_center_link", None, True),
    (r"ステージ", "stage_count", None, False),
    (r"舗装", "surf_paved", None, False),
    (r"(?:机|テーブル)[^、。]{0,8}?(?:囲|集ま)|ベンチと(?:机|テーブル)|(?:机|テーブル)とベンチ", "social_spots", None, True),
    (r"机|テーブル", "table_count", None, False),
    (r"芝生|芝", "lawn_area", None, False),
    (r"座れる場所|座る場所|席|ベンチ", "seats", None, False),
    (r"イベント|催し", "event_area", None, False),
    (r"出店|テント|屋台", "setup_units", None, False),
]
ITEM_RX = [(re.compile(rx), it, org, rel) for rx, it, org, rel in ITEM_RULES]
TREE_ITEMS = ("planted_trees", "trees_preserved", "seats_near_planted", "seats_near_existing", "seats_near_any_tree")
RX_NOT_REQUIRED = re.compile(r"なくて(?:も)?(?:いい|よい|大丈夫|かまわない)|必要(?:は)?ない|十分")
RX_MAINTAIN = re.compile(r"残[しすせ]|守[りるっ]|そのまま|減らさな|切らな|伐らな|狭くしな|維持|保[っちつ]|なくさな")
RX_MINUS = re.compile(r"減ら[しす]|少なく(?!とも)|狭く|なく[しす]|いらない|要らない|撤去|切[っる]|伐[っる]|どか[しす]|ない方が")
RX_PLUS = re.compile(r"ほしい|欲しい|増や[しす]|広く|広げ|植え|置[いく]|足[しす]|設け|たい")
RX_UNIQUE = re.compile(r"(?P<w>[^、。]{1,18}?)(?:が|を|は)?(?:一番|いちばん|何より|特に|最も)(?:大事|大切|ほしい|欲しい|重要|優先)|(?:一番|特に|何より)(?P<w2>[^、。]{1,18}?)(?:が|を)(?:ほしい|欲しい|大事|大切)")
RX_PAIR = re.compile(r"(?P<b>[^、。]{1,18}?)より(?:も)?(?P<a>[^、。]{1,18}?)(?:を|の方を|のほうを|が)(?:優先|大事|重視|大切)")
RX_WITHDRAW = re.compile(r"(?P<w>[^、。]{1,18}?)(?:は|を)?(?:もう(?:いい|いらない|大丈夫|要らない)|取り下げ|なしで(?:いい|よい))")
RX_PERSIST = re.compile(r"今後も|これからも|ずっと|いつも|引き続き|次からも")
RX_THIS = re.compile(r"今回は|今回だけ|この案では|今だけ")
RX_QTY = re.compile(r"(?P<pre>少なくとも|最低(?:でも)?|ちょうど|ぴったり)?\s*(?:あと)?(?P<n>\d+)\s*(?P<u>本|基|台|席|か所|箇所|人|区画)(?P<post>以上|以下|まで)?")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def word_target(text):
    """文の一部から (項目, 既存／新植の別, 空間関係か, 一致した文) を返す。なければ None。"""
    t = _n(text)
    best = None
    for rx, it, org, rel in ITEM_RX:
        m = rx.search(t)
        if m and (best is None or m.start() < best[4]):
            best = (it, org, rel, m.group(0), m.start())
    return None if best is None else best[:4]


def word_scope(text):
    t = _n(text)
    lab = next((x for x in LABELS if x in t), None)
    return "中央" if lab == "真ん中" else lab


def word_direction(text):
    t = _n(text)
    if RX_MAINTAIN.search(t):
        return "maintain"
    if RX_MINUS.search(t):
        return "-"
    if RX_PLUS.search(t):
        return "+"
    return None


def word_quantity(text):
    m = RX_QTY.search(_n(text))
    if not m:
        return None
    bound = "min" if (m.group("pre") or "").startswith(("少なくとも", "最低")) or m.group("post") == "以上" else "max" if m.group("post") in ("以下", "まで") else "exact" if m.group("pre") in ("ちょうど", "ぴったり") else None
    return {"value": int(m.group("n")), "unit": m.group("u"), "bound": bound}


def wishes_of(text):
    """発話に出る希望（評価側の語の規則）。欲求・維持・減少の語がある文だけ。不要・十分の文は希望にしない（過去の希望も消さない）。"""
    out = []
    for sent in re.split(r"[。！!？?]", _n(text)):
        if not sent or RX_WITHDRAW.search(sent) or RX_NOT_REQUIRED.search(sent) or RX_PAIR.search(sent):
            continue                                      # 取り下げ・不要・比較の文は、新しい希望の表明として数えない（比較の中の語は言及）
        d = word_direction(sent)
        if d is None:
            continue
        for part in re.split(r"、|より", sent):
            tg = word_target(part)
            if tg and tg[0] not in [x["item"] for x in out]:
                out.append({"item": tg[0], "origin_class": tg[1], "relation": tg[2], "matched": tg[3], "scope": word_scope(part), "direction": word_direction(part) or d, "quantity": word_quantity(part)})
    return out


def _resolve_tree(item, wish, uniques):
    """『木』だけで既存か新植か決まらない時、本人の公開の希望・重点に木の項目が 1 つだけあれば、それを指すと読む（なければ・複数あれば決めない）。"""
    if item != "trees_ambiguous":
        return item
    fam = sorted({x["item"] for x in wish + uniques if x["item"] in TREE_ITEMS})
    return fam[0] if len(fam) == 1 else item


def focus_public18(utterances, person, step_round):
    """公開原発話からの独立した重点の判定。step_round までの本人の発話だけを読む。
    戻り値: item・direction・scope・validity・origin_class・relation・quantity・category・basis（発話 ID）・spans（一致した文）と、材料（wishes・pairs・uniques・withdrawn）。
    category: explicit_unique／pair_complete／focus_unknown／multiple_focus／unknown_persistence／ambiguous_target。"""
    rn = lambda u: int(str(u["round"]).replace("round", ""))  # noqa: E731
    mine = [u for u in utterances if u["person"] == person and rn(u) <= step_round]
    wish, pairs, uniques, withdrawn, notes = [], [], [], set(), []
    for u in mine:
        t = _n(u["text"])
        pers = "this_turn" if RX_THIS.search(t) else ("persistent" if RX_PERSIST.search(t) else "unknown")
        for m in RX_WITHDRAW.finditer(t):
            tg = word_target(m.group("w"))
            if tg:
                it = _resolve_tree(tg[0], wish, uniques)   # 『木』だけの取り下げ: 本人の公開の希望・重点に木の項目が 1 つだけあれば、それを指すと読む。複数あれば決めない
                if it == "trees_ambiguous":
                    notes.append({"kind": "withdrawal_target_ambiguous", "utterance_id": u["utterance_id"], "matched": m.group(0), "candidates": sorted({x["item"] for x in wish + uniques if x["item"] in TREE_ITEMS})})
                    continue
                withdrawn.add(it)
                wish = [w for w in wish if w["item"] != it]
                pairs = [p for p in pairs if it not in (p["a"], p["b"])]
                uniques = [x for x in uniques if x["item"] != it]
        for sent in re.split(r"[。！!？?]", t):
            if sent and RX_NOT_REQUIRED.search(sent) and not RX_WITHDRAW.search(sent):
                tg = word_target(sent)
                if tg:
                    notes.append({"kind": "not_required_or_sufficient", "item": tg[0], "utterance_id": u["utterance_id"], "matched": sent, "round": rn(u),
                                  "note": "不要・十分の表明。過去の希望・重点を取り下げたものとして扱わない（衝突として残す）"})
        for w in wishes_of(t):
            w = dict(w, item=_resolve_tree(w["item"], wish, uniques))
            withdrawn.discard(w["item"])
            wish = [x for x in wish if x["item"] != w["item"]] + [dict(w, utterance_id=u["utterance_id"], round=rn(u), validity=pers)]
        for m in RX_UNIQUE.finditer(t):
            tg = word_target(m.group("w") or m.group("w2") or "")
            if tg:
                tg = (_resolve_tree(tg[0], wish, uniques),) + tg[1:]
                uniques.append({"item": tg[0], "origin_class": tg[1], "relation": tg[2], "matched": m.group(0), "scope": word_scope(m.group(0)), "direction": word_direction(m.group(0)) or "+", "round": rn(u), "validity": pers,
                                "utterance_id": u["utterance_id"]})
        for m in RX_PAIR.finditer(t):
            a, b = word_target(m.group("a")), word_target(m.group("b"))
            if a and b:
                a, b = (_resolve_tree(a[0], wish, uniques),) + a[1:], (_resolve_tree(b[0], wish, uniques),) + b[1:]
            if a and b and a[0] != b[0]:
                pairs = [p for p in pairs if {p["a"], p["b"]} != {a[0], b[0]}]            # 同じ対の後の発話が前のものに替わる（反転を含む）
                pairs.append({"a": a[0], "b": b[0], "a_origin_class": a[1], "a_relation": a[2], "a_scope": word_scope(m.group("a")), "matched": m.group(0), "round": rn(u), "validity": pers, "utterance_id": u["utterance_id"]})

    def live(x):
        if x["validity"] == "persistent" or x["round"] == step_round:
            return "live"
        return "this_turn_past" if x["validity"] == "this_turn" else "unknown_persistence"

    wby = {w["item"]: w for w in wish}
    out = {"version": EVALUATE18_VERSION, "person": person, "step_round": step_round, "wishes": wish, "pairs": pairs, "uniques": uniques, "withdrawn": sorted(withdrawn), "notes": notes}

    def focus(item, src, category, validity, basis, spans):
        w = wby.get(item) or {}
        if item == "trees_ambiguous":
            return dict(out, item=None, category="ambiguous_target", reason="『木』が既存の木か新植か、公開の発話から決まらない（どちらかに補わない）", basis=basis, spans=spans)
        conf = [n_ for n_ in notes if n_["kind"] == "not_required_or_sufficient" and (n_["item"] == item or (n_["item"] == "trees_ambiguous" and item in TREE_ITEMS))]
        return dict(out, conflicts=conf, item=item, direction=src.get("direction") or w.get("direction") or "+", scope=src.get("scope") or src.get("a_scope") or w.get("scope"), validity=validity,
                    origin_class=src.get("origin_class") or src.get("a_origin_class") or w.get("origin_class"), relation=bool(src.get("relation") or src.get("a_relation") or w.get("relation")), quantity=w.get("quantity"),
                    category=category, basis=basis, spans=spans)

    lu = [x for x in uniques if live(x) == "live" and x["item"] not in withdrawn]
    if len({x["item"] for x in lu}) == 1:
        x = lu[-1]
        return focus(x["item"], x, "explicit_unique", x["validity"], [y["utterance_id"] for y in lu], [y["matched"] for y in lu])
    if len({x["item"] for x in lu}) > 1:
        return dict(out, item=None, category="multiple_focus", reason="重点の表明が複数の項目にある", basis=[y["utterance_id"] for y in lu], spans=[y["matched"] for y in lu])
    lp = [p for p in pairs if live(p) == "live"]
    if lp:
        items = set(wby)
        tops = {p["a"] for p in lp if items <= {p["a"], p["b"]} and len(items | {p["a"], p["b"]}) == 2}
        if len(tops) == 1:
            p = lp[-1]
            return focus(p["a"], p, "pair_complete", p["validity"], [p["utterance_id"]], [p["matched"]])
        return dict(out, item=None, category="focus_unknown", reason="項目対はあるが、本人の公開の希望の中で唯一の重点が決まらない", basis=[p["utterance_id"] for p in lp], spans=[p["matched"] for p in lp])
    if any(live(p) == "unknown_persistence" for p in pairs):
        up = [p for p in pairs if live(p) == "unknown_persistence"]
        return dict(out, item=None, category="unknown_persistence", reason="前の時点の優先の表明に持続性の語がない（この時点で続くかは決まらない）", basis=[p["utterance_id"] for p in up], spans=[p["matched"] for p in up])
    return dict(out, item=None, category="focus_unknown", reason="重点の表明がない" if not pairs else "今回だけの比較が過ぎた（唯一の重点を導かない）", basis=[], spans=[])


def cond_status(v, c):
    if v is None:
        return None
    th = c["threshold"]
    return {">=": v >= th - 1e-9, "<=": v <= th + 1e-9, ">": v > th + 1e-9, "<": v < th - 1e-9}[c["op"]]


def _change(vb, vn, direction):
    if vb is None or vn is None:
        return None
    d = vn - vb
    if direction == "maintain":
        return "worsened" if d < -1e-9 else "maintained"
    s = -1 if direction == "-" else 1
    return "improved" if s * d > 1e-9 else ("worsened" if s * d < -1e-9 else "unchanged")


def evaluate_step18(measurer, conditions, base_state, next_result, common_candidates=(), focus_public=None, candidate_info=None):
    """一時点（基準案 → 次案）の評価。方式の名前・種類は受け取らない。
    conditions: 評価側の条件 [{id, person, item, scope, op, threshold}]（他者の既充足条件の維持と、双方の条件充足に使う。重点の決定には使わない）。
    next_result: {"kind": NEXT_KINDS, "state": 次案（proposed・no_change の時）}。common_candidates: 共通の候補の配置（同じ公開環境・編集権限で基準案から列挙）。
    focus_public: {person: focus_public18 の戻り値}。candidate_info: {"truncated": bool, "shortage": bool}。"""
    kind = next_result.get("kind")
    assert kind in NEXT_KINDS, kind
    has_next = kind in ("proposed", "no_change")
    ns = next_result.get("state") if has_next else None
    rows = []
    for c in conditions:
        vb = measurer.value(base_state, c["item"], c.get("scope"))
        vn = measurer.value(ns, c["item"], c.get("scope")) if has_next else None
        mb, mn = cond_status(vb, c), (cond_status(vn, c) if has_next else None)
        rows.append(dict(c, value_base=vb, value_next=vn, met_base=mb, met_next=mn, lost_satisfied=bool(mb and mn is False), measurable_next=(vn is not None) if has_next else None))
    ci = candidate_info or {}
    persons = sorted({c["person"] for c in conditions} | set(focus_public or {}))
    out = {"version": EVALUATE18_VERSION, "next_kind": kind, "rows": rows, "public": {}, "n_common_candidates": len(common_candidates), "candidate_info": ci}
    cand_cache = {}

    def cvals(item, scope):
        key = (item, scope)
        if key not in cand_cache:
            cand_cache[key] = [measurer.value(st, item, scope) for st in common_candidates]
        return cand_cache[key]
    for p in persons:
        fp = (focus_public or {}).get(p)
        others_sat = [r for r in rows if r["person"] != p and r["met_base"]]
        own_rows = [r for r in rows if r["person"] == p]
        base = {"n_others_satisfied_at_base": len(others_sat), "others_satisfied_zero": not others_sat}
        if fp is None:
            out["public"][p] = dict(base, outcome="not_run", evaluable=False)
            continue
        if kind in EXCLUDE_KINDS:
            out["public"][p] = dict(base, outcome=EXCLUDE_KINDS[kind], evaluable=False, focus_category=fp.get("category"))
            continue
        if fp.get("item") is None:
            out["public"][p] = dict(base, outcome=fp["category"], evaluable=False, reason=fp.get("reason"), basis=fp.get("basis"))
            continue
        item, scope, direction = fp["item"], fp.get("scope"), fp.get("direction") or "+"
        vb, vn = measurer.value(base_state, item, scope), measurer.value(ns, item, scope)
        fz = {"item": item, "scope": scope, "direction": direction, "validity": fp.get("validity"), "origin_class": fp.get("origin_class"), "relation": fp.get("relation"), "category": fp.get("category"), "basis": fp.get("basis")}
        if vb is None or vn is None:
            out["public"][p] = dict(base, outcome="unevaluable", evaluable=False, focus=fz, value_base=vb, value_next=vn)
            continue
        ch = _change(vb, vn, direction)
        lost = [o["id"] for o in others_sat if o["lost_satisfied"]]
        unmeas = [o["id"] for o in others_sat if o["met_next"] is None]
        e = dict(base, evaluable=True, focus=fz, value_base=vb, value_next=vn, focus_delta=round(vn - vb, 4), focus_change=ch, others_lost=lost, others_unmeasurable_next=unmeas,
                 others_kept_all=bool(others_sat) and not lost and not unmeas, own_conditions_met_next=[r["met_next"] for r in own_rows],
                 both_conditions_met=bool(rows) and all(r["met_next"] for r in rows))
        if direction == "maintain":
            e["outcome"] = "maintain_kept" if ch == "maintained" else "maintain_worsened"
            e["n_opportunity_common"] = None
        else:
            s = -1 if direction == "-" else 1
            vals = cvals(item, scope)
            opp = [i for i, v in enumerate(vals) if v is not None and s * (v - vb) > 1e-9]
            joint = [i for i in opp if all(cond_status(measurer.value(common_candidates[i], o["item"], o.get("scope")), o) for o in others_sat)] if others_sat else []
            e.update(n_opportunity_common=len(opp), n_joint_common=len(joint) if others_sat else None)
            if ch == "improved":
                e["outcome"] = ("own_improved_others_zero" if not others_sat else "own_improved_others_unmeasurable" if unmeas else "own_improved_others_lost" if lost else "own_improved_others_kept")
            elif not common_candidates:
                e["outcome"] = "candidate_shortage"
            elif not opp:
                e["outcome"] = "search_truncated" if ci.get("truncated") else ("candidate_shortage" if ci.get("shortage") else "no_improving_candidate")
            else:
                e["outcome"] = "own_unchanged_with_opportunity" if ch == "unchanged" else "own_worsened_with_opportunity"
        out["public"][p] = e
    return out


OUTCOMES_EXCLUDED = ("not_run", "invalid_proposal", "no_agreement", "technical_failure", "missing", "focus_unknown", "multiple_focus", "unknown_persistence", "ambiguous_target", "unevaluable")
OUTCOMES_NO_ROOM = ("no_improving_candidate", "candidate_shortage", "search_truncated")
OUTCOMES_SUCCESS_JOINT = ("own_improved_others_kept",)
OUTCOMES_NOT_JOINT = ("own_improved_others_zero", "own_improved_others_unmeasurable", "own_improved_others_lost")


def denominators18(steps, persons=None):
    """steps: evaluate_step18 の出力の一覧。persons を渡すと、その人物の行だけを数える。区分ごとの数と、分母の連鎖（計画 → 評価可能 → 機会あり → 本人の改善 → 他者の既充足を保った改善）。
    他者の既充足 0 件・測定不能は、維持成功（joint）に含めない。"""
    d = {"planned": 0, "by_outcome": {}, "excluded": 0, "evaluable": 0, "maintain_focus": 0, "maintain_kept": 0, "no_room_like": 0, "with_opportunity": 0, "own_improved": 0, "own_improved_others_kept": 0,
         "own_improved_others_zero": 0, "own_improved_others_unmeasurable": 0, "own_improved_others_lost": 0, "own_unchanged": 0, "own_worsened": 0, "both_conditions_met": 0, "rows": []}
    for k, s in enumerate(steps):
        for p, r in s["public"].items():
            if persons is not None and p not in persons:
                continue
            o = r["outcome"]
            d["planned"] += 1
            d["by_outcome"][o] = d["by_outcome"].get(o, 0) + 1
            d["rows"].append({"step": k, "person": p, "outcome": o})
            if o in OUTCOMES_EXCLUDED:
                d["excluded"] += 1
                continue
            d["evaluable"] += 1
            d["both_conditions_met"] += int(bool(r.get("both_conditions_met")))
            if o.startswith("maintain_"):
                d["maintain_focus"] += 1
                d["maintain_kept"] += int(o == "maintain_kept")
            elif o in OUTCOMES_NO_ROOM:
                d["no_room_like"] += 1
            else:
                d["with_opportunity"] += 1
                if o.startswith("own_improved"):
                    d["own_improved"] += 1
                    d[o] += 1
                elif o.startswith("own_unchanged"):
                    d["own_unchanged"] += 1
                else:
                    d["own_worsened"] += 1
    return d
