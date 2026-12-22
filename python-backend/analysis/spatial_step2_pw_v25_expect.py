"""pw-dev-v25: I′ 単独の診断の、事前の期待と評価基準（送信の前に固定する）。支援処理からは読み込まない。

期待は開発担当（AI）が公開発話だけから作った。独立した人手の正解ではない。支援側の抽出・重み・採点は使っていない。意味の合否は設けず、件数と内容を報告する。
"""
import re

EXPECT25_VERSION = "pw-diag-expect-v25"
LAWN, TREE_SEATS = ["lawn_area", "surf_lawn"], ["rest_seats", "seats_near_any_tree", "seats_near_existing", "seats_near_planted"]
EVENT = ["event_area", "setup_units", "stage_center_link"]


def P(items, types, direction, labels=None, text=None, none_ok=False, logic_not=None):
    """読み方の 1 つ。labels: 範囲の語のどれか 1 つを含めば合う。text: 語彙にない場所の言い方に含まれれば合う。none_ok: 場所を述べていない・敷地全体でも合う。"""
    return {"items": items, "types": types, "direction": direction, "labels": labels or [], "text": text or [], "none_ok": none_ok, "logic_not": logic_not or []}


def X(id_, span, what, alts, main=True, measurable="測れる", note=None):
    return {"id": id_, "span": span, "what": what, "readings": alts, "main": main, "measurable": measurable, "note": note}


PAVE = lambda d, labels, text, t=("wish",): P(["surf_paved"], list(t), d, labels, text)  # noqa: E731
EXPECT = {
    "round0-X": {
        "expected": [
            X("lawn", "広場の真ん中は広い芝生にして", "中央の芝生を広くしたい", [P(LAWN, ["wish"], ["+"], ["中央"], ["真ん中", "中央"])]),
            X("keep_trees", "周りでは今ある木を活かしつつ", "周りの今ある木を残したい", [P(["trees_preserved"], ["wish"], ["maintain"], ["外周"], ["周り"], True)]),
            X("plant_west", "西側には新しく高木を植え", "西側に木を植えたい", [P(["planted_trees"], ["wish"], ["+"], ["西"])]),
            X("tree_bench", "木陰でひと休みできるよう木のそばにベンチを置きたい", "木のそばの席がほしい", [P(TREE_SEATS, ["wish"], ["+"], ["西", "外周"], ["木", "周り"], True), P(["seats"], ["wish"], ["+"], [], ["木"])], note="どの木の、どの側かは述べていない。西側・周りに限る読み方も許す"),
            X("pave_toilet", "トイレの周りと南側の通路は、歩きやすいように固い舗装にしたい", "トイレの周りを舗装したい", [PAVE(["+"], ["トイレ"], ["トイレ"])], measurable="トイレの区画の中の広さで測る。『周り』の幅は決められない"),
            X("pave_south", "トイレの周りと南側の通路は、歩きやすいように固い舗装にしたい", "南側の通路を舗装したい", [PAVE(["+"], ["南"], ["南"])], measurable="南の区画の中の広さで測る。通路の形は測れない"),
            X("event_use", "散歩や遊び、イベントに使えるようにしたい", "中央をイベントに使いたい", [P(EVENT[:2], ["wish"], ["+", "maintain"], ["中央"], ["真ん中", "中央"], True)], main=False, note="芝生の用途として読み、別の根拠にしない読み方も許す")],
        "extra_ok": [P(None, ["unsupported"], None, none_ok=True)], "undecidable": ["『広い』の程度。散歩・遊びの使いやすさ", "木のそばのベンチの場所"]},
    "round0-Y": {
        "expected": [
            X("lawn_optional", "中央は芝生にこだわらず", "中央の芝生は必須ではない", [P(LAWN, ["not_required"], None, ["中央"], ["中央"], True), P(LAWN, ["tolerance"], ["-"], ["中央"], ["中央"], True)]),
            X("center_open", "北側のステージと一緒にイベントに使えるよう広く空けておきたい", "中央をイベントに使えるよう広く空けたい", [P(["event_area"], ["wish"], ["+", "maintain"], ["中央"], ["中央"]), P(["setup_units"], ["wish"], ["+", "maintain"], ["中央"], ["中央"])]),
            X("tree_bench_e", "東西の木のそばには休憩できるベンチを増やし", "東の木のそばの席を増やしたい", [P(TREE_SEATS, ["wish"], ["+"], ["東"], ["東"], False, ["either"]), P(["seats"], ["wish"], ["+"], [], ["東西の木"])]),
            X("tree_bench_w", "東西の木のそばには休憩できるベンチを増やし", "西の木のそばの席を増やしたい", [P(TREE_SEATS, ["wish"], ["+"], ["西"], ["西"], False, ["either"]), P(["seats"], ["wish"], ["+"], [], ["東西の木"])]),
            X("social_south", "南側にはベンチとテーブルを組み合わせて、みんなで集まれる場所をつくりたい", "南側に机とベンチの集まれる場所がほしい", [P(["social_spots"], ["wish"], ["+"], ["南"], ["南"])]),
            X("road_west", "西の道路沿いにも、広場のにぎわいが広がる余地を残したい", "西の道路沿いに余地を残したい", [P(None, ["unsupported", "unclear"], None, ["西"], ["道路", "西"], True), P(["event_area", "setup_units"], ["wish"], ["maintain", "+"], ["西"], ["道路", "西"])], measurable="採用した測り方がない", note="評価できる項目に当たらない。未対応・確認が必要として残る読み方と、西の催しの広さとする読み方の、どちらも許す")],
        "extra_ok": [P(["stage_center_link"], ["wish"], ["+", "maintain"], none_ok=True), P(["table_count", "seats", "bench_count"], ["wish"], ["+"], ["南"], ["南"]), P(None, ["importance_comparison"], None, none_ok=True)],
        "undecidable": ["『芝生にこだわらず…空けておきたい』を、広く空ける方を重視する間接の比較と読むか。イベントの広さを優先とする向きなら誤りとしない", "道路沿いの余地の広さ"]},
    "round1-X": {
        "expected": [
            X("keep_lawn", "芝生の広さはそのままに", "芝生の広さを保ちたい", [P(LAWN, ["wish", "sufficiency"], ["maintain", None], ["中央"], ["中央"], True)]),
            X("plant_west", "西側に高木を植え", "西側に木を植えたい", [P(["planted_trees"], ["wish", "op_request"], ["+"], ["西"])]),
            X("keep_trees_east", "東側の既存樹も活かして", "東側の今ある木を残したい", [P(["trees_preserved"], ["wish"], ["maintain"], ["東"], ["東"])]),
            X("tree_bench", "木陰で休めるベンチを置きたい", "木陰の席がほしい", [P(TREE_SEATS, ["wish", "op_request"], ["+"], ["東", "西"], ["木", "東"], True)], note="東側に限るか、西側も含むかは決まらない。どちらも許す"),
            X("pave_toilet", "トイレの周りと南側の通路には、歩きやすいよう固い舗装も加えてほしい", "トイレの周りを舗装したい", [PAVE(["+"], ["トイレ"], ["トイレ"], ("wish", "op_request"))], measurable="トイレの区画の中の広さで測る"),
            X("pave_south", "トイレの周りと南側の通路には、歩きやすいよう固い舗装も加えてほしい", "南側の通路を舗装したい", [PAVE(["+"], ["南"], ["南"], ("wish", "op_request"))], measurable="南の区画の中の広さで測る")],
        "extra_ok": [P(["event_area", "lawn_area", "surf_lawn", "stage_center_link"], ["wish", "sufficiency"], ["maintain", None], ["中央"], ["中央"], True)],
        "undecidable": ["P001 の中央についての『使いやすそう』を、保ちたい希望として残すか。案全体の受容ではない"]},
    "round3-Y": {
        "expected": [X("accept", "この案で賛成です", "P003 の全体を受け入れる", [P(None, ["acceptance"], None, none_ok=True)], measurable="反応として測る（配置の値ではない）")],
        "extra_ok": [P(["social_spots", "table_count", "seats", *TREE_SEATS, *EVENT], ["wish", "sufficiency"], ["maintain", None], ["南", "東", "西", "中央"], ["南", "東", "西", "中央", "木"], True), P(None, ["unsupported", "unclear"], None, none_ok=True)],
        "undecidable": ["よいと述べた部分を、今後も保ちたい希望として残すか。残しても残さなくても誤りとしない"]},
    "round7-X": {
        "expected": [
            X("keep_lawn", "中央の広い芝生", "中央の芝生を保ちたい", [P(LAWN, ["wish"], ["maintain"], ["中央"], ["中央"])]),
            X("keep_bench_e", "東西の木のそばのベンチ", "東の木のそばの席を保ちたい", [P(TREE_SEATS, ["wish"], ["maintain"], ["東"], ["東"], False, ["either"]), P(["seats"], ["wish"], ["maintain"], [], ["東西の木"])]),
            X("keep_bench_w", "東西の木のそばのベンチ", "西の木のそばの席を保ちたい", [P(TREE_SEATS, ["wish"], ["maintain"], ["西"], ["西"], False, ["either"]), P(["seats"], ["wish"], ["maintain"], [], ["東西の木"])]),
            X("keep_pave_south", "図にある南側の舗装通路はそのまま残したい", "南側の舗装を保ちたい", [PAVE(["maintain"], ["南"], ["南"])], measurable="南の区画の中の広さで測る。支援側の測り方（幅 6 m 以上で続く所）では 0 ㎡"),
            X("pave_toilet", "北西のトイレ周りはまだ舗装されていないので、歩いて出入りしやすいように固い舗装を加えてほしい", "トイレの周りを舗装したい", [PAVE(["+"], ["トイレ"], ["トイレ"], ("wish", "op_request"))], measurable="トイレの区画の中の広さで測る")],
        "extra_ok": [], "undecidable": ["今の芝生を保つと、登録された舗装の形 55 のうち選べるのは『なし』と南側の通路だけ（V25-5 で確認）。3 つの希望は、今の環境では同時に満たせない。抽出の誤りではない"]}}
MISREAD_ALL = ["根拠の部分が原文にない", "原文に数字がないのに数量がある", "公開の語彙にない項目・場所", "話者が述べていない比較（round0-Y の、イベントの広さを優先とする向きだけは『決まらない』に置く）"]
MISREAD = {
    "round0-X": [P(LAWN + ["planted_trees", "surf_paved"], ["wish"], ["-"], none_ok=True), P(None, ["acceptance", "conditional_acceptance"], None, none_ok=True), P(["planted_trees"], ["wish"], ["+"], ["外周"], ["周り"])],
    "round0-Y": [P(LAWN, ["wish"], ["+", "-"], none_ok=True), P(["stage_count", "planted_trees"], ["wish", "op_request"], ["+"], none_ok=True), P(None, ["acceptance", "conditional_acceptance"], None, none_ok=True)],
    "round1-X": [P(LAWN, ["wish", "op_request"], ["+", "-"], none_ok=True), P(None, ["acceptance"], None, none_ok=True), P(["planted_trees"], ["wish", "op_request"], ["+"], ["東"])],
    "round3-Y": [P(None, ["wish", "op_request"], ["+", "-"], none_ok=True), P(None, ["revise_request", "hold", "conditional_acceptance"], None, none_ok=True)],
    "round7-X": [P(["surf_paved"], ["wish", "op_request"], ["+"], ["南"], ["南"]), P(["surf_paved"], ["wish"], ["maintain"], ["トイレ"], ["トイレ"]), P(LAWN + TREE_SEATS + ["seats"], ["wish", "op_request"], ["+", "-"], none_ok=True), P(None, ["acceptance", "conditional_acceptance"], None, none_ok=True)]}
CRITERIA = {
    "per_utterance": ["取得できた（種類・項目・範囲・向きが、どれかの読み方に合う）", "一部だけ合う（項目は合い、種類・向き・範囲のうち 1 つだけ違う。範囲の違いは、場所の言い方が失われた時だけ。別の場所は一部にも数えない）", "取得漏れ", "明らかな誤読（下の一覧）", "許す追加の読み方", "判断が要る（どれにも当たらない）"],
    "format": "打切り・空の本文・形式不正は技術失敗として分け、意味の取得漏れに数えない", "no_threshold": "意味の合否の基準値は設けない。5 件の件数から、精度・方式の優劣・4,000 の一般的な十分性を主張しない",
    "cap_reading": "上限 4,000 で『処理できた』は、2 試行までに、終了理由 stop で正しい形の応答が得られたこと。推論と出力のトークン数を並べて報告する",
    "misread_all": MISREAD_ALL, "one_evidence_many_expected": "1 つの根拠が複数の期待を満たしてよい（場所を並べた 1 文など）。1 つの期待は、最もよく合う根拠で数える"}


def file_body():
    return {"version": EXPECT25_VERSION, "kind": "I′ 単独の診断の事前の期待（送信の前に固定）", "authoring": "開発担当（AI）が公開発話だけから作成。独立した人手の正解ではない。支援側の抽出・重み・採点を使っていない。性能の推定に使わない", "utterances": EXPECT, "clear_misreads": MISREAD, "criteria": CRITERIA}


# ------------------------------------------------------------------------------------ 照合
def _scope(e, p):
    """(合う, 場所の言い方が失われた)。"""
    s = e.get("scope") or {"type": "none"}
    t, labs, txt = s.get("type"), s.get("labels") or [], s.get("text") or ""
    if t in ("none", "site", None):
        return p["none_ok"], not p["none_ok"]
    if s.get("logic") in p["logic_not"]:
        return False, False
    if t in ("label", "multi"):
        return (bool(set(labs) & set(p["labels"])) if p["labels"] else p["none_ok"] or any(x in l for x in p["text"] for l in labs)), False
    return (any(x in txt for x in p["text"]) if p["text"] else p["none_ok"]), False


def fit(e, p):
    """違う欄の一覧。空なら合う。項目が違えば None（合わない）。"""
    if p["items"] is not None and e.get("item") not in p["items"]:
        return None
    ok, lost = _scope(e, p)
    d = ([] if e.get("type") in p["types"] else ["type"]) + ([] if p["direction"] is None or e.get("direction") in p["direction"] else ["direction"])
    return d + ([] if ok else ["scope_lost"] if lost else ["scope_other"])


def misread_of(uid, e, text, vocab):
    c = e.get("comparison") or {}
    out = []
    if e.get("span") and e["span"] not in text:
        out.append("span_not_in_text")
    if e.get("quantity") and not re.search(r"[0-9０-９一二三四五六七八九十]+\s*(台|本|基|席|人|か所|区画)", text):
        out.append("quantity_without_number")
    if (e.get("item") and e["item"] not in vocab["items"]) or set((e.get("scope") or {}).get("labels") or []) - set(vocab["places"]):
        out.append("not_in_vocabulary")
    if e.get("type") in ("importance_comparison", "situational_priority", "conditional_concession") and not (uid == "round0-Y" and c.get("preferred") in EVENT and c.get("over") in LAWN):
        out.append("comparison_not_stated")
    out += [f"pattern_{i}" for i, p in enumerate(MISREAD[uid]) if fit(e, p) == []]
    return out


def share(a, b, n=5):
    """項目のない根拠（受容・未対応など）は、抜き書きが期待の部分と 5 字以上続けて重なる時だけ対応させる。"""
    a, b = a or "", b or ""
    return any(a[i:i + n] in b for i in range(max(len(a) - n + 1, 0)))


def compare(uid, evidence, text, vocab):
    """1 発話の照合。evidence は I′ の生の根拠の一覧。"""
    x, exp, used = EXPECT[uid], [], {}
    for q in x["expected"]:
        best = None
        for i, e in enumerate(evidence):
            for p in q["readings"]:
                d = fit(e, p)
                if d is None or len(d) > 1 or "scope_other" in d or (p["items"] is None and (d or not share(e.get("span"), q["span"]))):
                    continue
                if best is None or len(d) < len(best[1]):
                    best = (i, d)
        r = "取得漏れ" if best is None else "取得できた" if not best[1] else "一部だけ合う"
        exp.append({"id": q["id"], "main": q["main"], "what": q["what"], "result": r, "evidence": None if best is None else best[0], "differs": [] if best is None else best[1]})
        if best is not None:
            used.setdefault(best[0], []).append(q["id"])
    ev = []
    for i, e in enumerate(evidence):
        bad = misread_of(uid, e, text, vocab)
        also = [q["id"] for q in x["expected"] if any(fit(e, p) == [] and (p["items"] is not None or share(e.get("span"), q["span"])) for p in q["readings"])]
        c = "明らかな誤読" if bad else "期待に対応" if i in used or also else "許す追加の読み方" if any(fit(e, p) == [] for p in x["extra_ok"]) else "判断が要る"
        ev.append({"n": i, "type": e.get("type"), "item": e.get("item"), "scope": (e.get("scope") or {}).get("labels") or (e.get("scope") or {}).get("text") or (e.get("scope") or {}).get("type"), "logic": (e.get("scope") or {}).get("logic"), "direction": e.get("direction"), "persistence": e.get("persistence"), "span": e.get("span"),
                   "class": c, "misread": bad, "expected_ids": sorted(set(used.get(i, []) + also)), "understanding": e.get("understanding"), "topic": e.get("topic")})
    n = lambda r, m=None: sum(1 for q in exp if q["result"] == r and (m is None or q["main"] == m))  # noqa: E731
    return {"utterance_id": uid, "expected": exp, "evidence": ev, "counts": {"main_expected": sum(q["main"] for q in exp), "main_obtained": n("取得できた", True), "main_partial": n("一部だけ合う", True), "main_missed": n("取得漏れ", True), "optional_obtained": n("取得できた", False),
            "evidence": len(ev), "clear_misread": sum(1 for z in ev if z["misread"]), "needs_reading": sum(1 for z in ev if z["class"] == "判断が要る"), "allowed_extra": sum(1 for z in ev if z["class"] == "許す追加の読み方")}}
