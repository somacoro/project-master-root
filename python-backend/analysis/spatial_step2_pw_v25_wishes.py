"""pw-dev-v25【4】: 公開発話の希望の読み直しと、保存した配置の測定（V25-3 wishes）。評価側だけで使い、支援側へは戻さない。研究 API を使わない。

登録簿（REG）は、開発担当（この実行側）が 22 発話を読んで付けた。第三者の注釈でも、独立した正解でもない。支援側の抽出結果・重み・採点は使っていない。
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

from plaza_backend.consensus_w18 import evaluate18 as E18  # noqa: E402  直す前の語の規則（読むだけ）
from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402

V, PERSONS = M.V, SM.PERSONS
UNIT = "V25-3_wishes"
FILES_W = M.FILES + (__file__, SM.__file__)
IMPL_W = ("python-backend/analysis/spatial_step2_pw_v25_wishes.py", "python-backend/plaza_backend/consensus_w25/evaluate25.py")
REGISTER = M.EVAL_PROT / "wish_register_v25.json"
A, K, S = "add", "maintain", "satisfied"
TREE, SOC, PAVE, OPEN, ROAD, LAWN, NEW, OLD = "seats_near_any_tree", "social_spots", "surf_paved", "center_open_with_stage", "roadside_room", "lawn_area", "planted_trees", "trees_preserved"
KEEP = lambda lawn, bench, path, wc: [(lawn, LAWN, "中央", K), (bench, TREE, "東", K), (bench, TREE, "西", K), (path, PAVE, "南", K), (wc, PAVE, "トイレ", A)]  # noqa: E731
ACC = lambda road, center, tree, table: [(center, OPEN, "中央", S), (road, ROAD, "西", S), (tree, TREE, "東", S), (tree, TREE, "西", S), (table, SOC, "南", S)]  # noqa: E731
R_ = "西の道路沿いにもにぎわいが広がる余地"
REG = {  # 発話 → [(原文の一部, 項目, 範囲, 行為)]
    "round0-X": [("広場の真ん中は広い芝生にして", LAWN, "中央", A), ("今ある木を活かしつつ", OLD, None, K), ("西側には新しく高木を植え", NEW, "西", A), ("木のそばにベンチを置きたい", TREE, None, A), ("トイレの周り", PAVE, "トイレ", A), ("南側の通路は、歩きやすいように固い舗装", PAVE, "南", A)],
    "round0-Y": [("中央は芝生にこだわらず", LAWN, "中央", "not_required"), ("北側のステージと一緒にイベントに使えるよう広く空けて", OPEN, "中央", A), ("東西の木のそばには休憩できるベンチを増やし", TREE, "東", A), ("東西の木のそばには休憩できるベンチを増やし", TREE, "西", A), ("南側にはベンチとテーブルを組み合わせて", SOC, "南", A), ("西の道路沿いにも、広場のにぎわいが広がる余地を残したい", ROAD, "西", K)],
    "round1-X": [("中央にまとまった芝生があり", LAWN, "中央", S), ("北側のステージを使うイベントにも使いやすそう", OPEN, "中央", S), ("芝生の広さはそのままに", LAWN, None, K), ("西側に高木を植え", NEW, "西", A), ("東側の既存樹も活かして", OLD, "東", K), ("木陰で休めるベンチを置きたい", TREE, "東", A), ("トイレの周り", PAVE, "トイレ", A), ("南側の通路には、歩きやすいよう固い舗装も加えて", PAVE, "南", A)],
    "round1-Y": [("北側のステージと中央の芝生を一緒にイベントに使えそう", OPEN, "中央", S), ("東西の木のそばにベンチを置き", TREE, "東", A), ("東西の木のそばにベンチを置き", TREE, "西", A), ("南側にはベンチとテーブルを組み合わせて", SOC, "南", A)],
    "round2-X": [("中央の広い芝生を残したまま", LAWN, "中央", S), ("東西の既存の木のそばにベンチができた", TREE, "東", S), ("東西の既存の木のそばにベンチができた", TREE, "西", S), ("西側にはベンチの近くに高木を植えて", NEW, "西", A), ("トイレの周り", PAVE, "トイレ", A), ("南側の通路には歩きやすいように固い舗装を加えて", PAVE, "南", A)],
    "round2-Y": [("東西の木のそばにベンチができて", TREE, "東", S), ("東西の木のそばにベンチができて", TREE, "西", S), ("中央も北側のステージと一緒にイベントに使える広さが残っている", OPEN, "中央", S), ("武蔵野プレイス側にベンチとテーブルを組み合わせて置き", SOC, "南", A)],
    "round3-X": [("南側にベンチと机が加わっても", SOC, "南", S), ("中央の広い芝生", LAWN, "中央", S), ("東西の木陰で休める場所が残っている", TREE, "東", S), ("東西の木陰で休める場所が残っている", TREE, "西", S), ("通路を固い舗装にし", PAVE, "南", A), ("トイレの周りにも舗装を加えて", PAVE, "トイレ", A), ("新しく高木を植えて", NEW, "西", A)],
    "round3-Y": [("南側にベンチとテーブルがそろって", SOC, "南", S), ("東西の木のそばで休めて", TREE, "東", S), ("東西の木のそばで休めて", TREE, "西", S), (R_, ROAD, "西", S), ("中央は北のステージと一緒にイベントに使えそう", OPEN, "中央", S)],
    "round4-X": [("中央の広い芝生を残しつつ", LAWN, "中央", S), ("新しい木が入り", NEW, "西", S), ("南側にも図では舗装通路ができた", PAVE, "南", S), ("南側の通路はそのままに", PAVE, "南", K), ("北西のトイレの周りにも歩きやすいよう固い舗装を加えて", PAVE, "トイレ", A)],
    "round4-Y": [("西のベンチのそばに木が増えて", NEW, "西", S), ("道路沿いにもにぎわいが広がる余地が残っています", ROAD, "西", S), ("南側のベンチとテーブルで集まれて", SOC, "南", S), ("中央も北のステージと一緒に広く使えそう", OPEN, "中央", S)],
    "round5-X": KEEP("中央の広い芝生", "東西の木のそばのベンチは、この配置のまま", "南側の舗装通路も残して", "北西のトイレの周りに歩きやすい固い舗装を加えて"),
    "round5-Y": ACC(R_, "中央の広場は北側のステージと一緒にイベントに使えそう", "東西の木のそばでひと休みできて", "南側ではテーブルを囲んで話せる"),
    "round6-X": KEEP("中央の広い芝生", "東西の木のそばのベンチ", "南側の舗装通路は、この配置のまま残したい", "出入りしやすいように固い舗装を加えて"),
    "round6-Y": ACC(R_, "北のステージと中央の広場を一緒に使えて", "東西では木のそばでひと休みでき", "南側ではテーブルを囲んで話せる"),
    "round7-X": KEEP("中央の広い芝生", "東西の木のそばのベンチ", "南側の舗装通路はそのまま残したい", "歩いて出入りしやすいように固い舗装を加えて"),
    "round7-Y": ACC("西の道路沿いにもイベントのにぎわいが広がる余地", "中央は北のステージと一緒に広く使えて", "東西では木のそばで休めて", "南ではテーブルを囲んで話せる"),
    "round8-X": KEEP("中央の広い芝生", "東西の木のそばのベンチ", "南側の舗装通路はこのまま残したい", "北西のトイレ周りにも、出入りしやすいように固い舗装を加えて"),
    "round8-Y": ACC(R_, "北のステージと中央の広場を一緒にイベントに使えて", "東西の木のそばでひと休みできて", "南側ではテーブルを囲んで話せる"),
    "round9-X": KEEP("中央の広い芝生", "東西の木のそばのベンチ", "南側の舗装通路はそのまま残したい", "北西のトイレの周りにも、歩いて出入りしやすいように固い舗装を加えて"),
    "round9-Y": ACC(R_, "中央は北のステージと一緒に広く使えて", "東西では木のそばでひと休みでき", "南ではテーブルを囲んで話せる"),
    "round10-X": KEEP("中央の広い芝生", "東西の木のそばのベンチ", "南側の舗装通路は、このまま残したい", "北西のトイレの周りにも、歩いて出入りしやすいように固い舗装を加えて"),
    "round10-Y": ACC(R_, "北のステージと中央の広場を一緒にイベントに使えて", "東西の木のそばでひと休みでき", "南側ではベンチに座ってテーブルを囲める")}
READING_NOTES = {
    "round0-X|木のそばのベンチ": "範囲は述べていない（直前の『西側』は高木の節）。西だけと読むこともできる", "round1-X|芝生の広さ": "範囲を省いた言い直し。直前の文の『中央にまとまった芝生』を指すと読んだ", "round2-X・round4-X|芝生を残した": "良い点の言及と読んだ。維持の希望とも読める",
    "round0-Y|西の道路沿いの余地": "『残したい』なので維持と読んだ。どの範囲・どれだけ空いていればよいかは述べていない → 測定不能", "広い・広く": "どれだけ広ければよいかは述べていない。配置からは増えたか・減ったかだけを見る", "X の既存の木": "round0-X は全体、round1-X は東側。伐る候補はこの環境にない"}
CHECKS = {  # 依頼書が挙げた点: (発話, 項目, 範囲, 行為)
    "round0-X 南側の通路の舗装": ("round0-X", PAVE, "南", A), "round0-X トイレの周りの舗装": ("round0-X", PAVE, "トイレ", A), "round0-Y 芝生にこだわらない": ("round0-Y", LAWN, "中央", "not_required"), "round0-Y 東の木のそばのベンチ": ("round0-Y", TREE, "東", A), "round0-Y 西の木のそばのベンチ": ("round0-Y", TREE, "西", A),
    "round0-Y 南側のベンチと机": ("round0-Y", SOC, "南", A), "round4-X 南側の舗装の維持": ("round4-X", PAVE, "南", K), "round4-X トイレの周りの追加": ("round4-X", PAVE, "トイレ", A), "round6-X 中央の芝生の維持": ("round6-X", LAWN, "中央", K)}
CONTROLS = {"屋根はなくても大丈夫です。": [("roof_count", None, "not_required")], "机は十分あります。": [("table_count", None, "sufficient")], "東側の舗装はもういりません。": [(PAVE, "東", "unneeded")], "芝生を増やす話は取り下げます。": [(LAWN, None, "withdraw")],
            "ベンチを優先という話は取り消します。": [("seats", None, "withdraw_priority")], "今回は屋根を足してほしいです。": [("roof_count", None, A)], "木は減らさないでください。": [("trees_ambiguous", None, K)], "南側の舗装はそのままで、東側にも舗装を足してほしいです。": [(PAVE, "南", K), (PAVE, "東", A)]}
COND = {
    "request": "【4】", "purpose": "v24 の FH 対話の公開発話 22 件を、人物・範囲・行為ごとに読み直し、既存の評価側の語の規則の誤りを局所的に直す。保存した配置の測定と対応させ、受容と残る希望を分ける",
    "reading": "登録簿は開発担当の読み（実行の前に固定）。規則の修正は、この 22 発話を読んだ後に作ったので、合格しても未知の発話での性能は示さない（回帰の確認）", "acts": E25.ACTS, "check_points": {k: list(v) for k, v in CHECKS.items()}, "reading_notes": READING_NOTES,
    "measurement": {"near_tree_m": E25.NEAR_TREE_M, "toilet_band_m": E25.TOILET_BAND_M, "scopes": "公開の方角の範囲（東西・南北は中線、中央は芝生の候補の外接矩形）", "levels": "『広い』などの水準は述べられていないので、存在・増減だけを見る", "status": "未採用の評価方法の案"},
    "denominators": "発話 22・人物と時点 20（10 試行 × 2 人）・確認点 9・人工の対照 9", "criteria": [
        "W1 登録簿の全ての抜き書きが原文にそのままあり、22 発話の全てに読みがある", "W2 確認点 9 件のうち、直す前の規則で正しいのは一部だけで、直した規則では全て正しい。誤りの内容を発話ごとに残す", "W3 直した規則の読みと登録簿の食い違いを、発話ごとに全て残す。食い違いは 0",
        "W4 20 の人物・時点の全てで、その時点の希望の全てに結果の区分が付き、分母の合計が合う。測り方のない希望は測定不能のまま残る", "W5 P004 より後の X で、南側の舗装の維持とトイレの周りの舗装の未達が、別の希望として並ぶ", "W6 否定・非必須・十分・撤回・優先だけの撤回・今回限りの人工の対照が区別され、優先だけの撤回の後も希望が残り、今回限りの希望は次の巡に残らない",
        "W7 受容した時点の、残っている希望（未達・測定不能）が別の欄に残る。v24 の事後の 8／9 とは別の結果として保存する", "W8 支援側の部品（consensus_w〜w24 と runner25・iprime_diag25・downstream25）は、evaluate25・登録簿を読まない"],
    "not_claimed": "第三者の符号化、方式の比較、一般の発話での読み取りの正しさ"}


def write_register(st):
    texts = {u["utterance_id"]: u["text"] for u in st["utterances"]}
    d = {"kind": "開発担当の読み（第三者の注釈ではない）", "source": f"v24 {SM.SRC_DIR.name} の公開発話", "period": "どの発話も有効期間を述べていない（不明）", "necessary_condition": "数量・下限・必須の条件はどの発話にも述べられていない", "notes": READING_NOTES,
         "wishes": [{"id": f"{u}#{n}", "utterance_id": u, "person": u[-1], "round": int(u[5:-2]), "span": s, "item": i, "scope": z, "act": a, "direction": {"add": "+", "maintain": "="}.get(a), "validity": "unknown"} for u, ws in REG.items() for n, (s, i, z, a) in enumerate(ws, 1)]}
    if REGISTER.exists():
        if V.load(REGISTER)["wishes"] != d["wishes"]:
            raise SystemExit("登録簿が、保存済みのものと違う（書き換えない）")
    else:
        REGISTER.parent.mkdir(parents=True, exist_ok=True)
        REGISTER.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d, texts


def old_reading(text):
    return [(w["item"], w["scope"], {"+": A, "-": "unneeded", "maintain": K}[w["direction"]]) for w in E18.wishes_of(text)]


def run_all(st, E):
    reg, texts = write_register(st)
    key = lambda w: (w["item"], w["scope"], w["act"])  # noqa: E731
    new = {u: [dict(w, utterance_id=u, person=u[-1], round=int(u[5:-2])) for w in E25.read25(t)] for u, t in texts.items()}
    rr = {u: [w for w in reg["wishes"] if w["utterance_id"] == u] for u in texts}
    cmp_ = {u: {"rule_only": [list(k) for k in sorted({key(w) for w in new[u]} - {key(w) for w in rr[u]}, key=str)], "register_only": [list(k) for k in sorted({key(w) for w in rr[u]} - {key(w) for w in new[u]}, key=str)]} for u in texts}
    old = {u: old_reading(t) for u, t in texts.items()}
    points = {n: {"utterance_id": u, "want": [i, z, a], "old_reader": [list(x) for x in old[u] if x[0] == i or (i == TREE and x[0].startswith("seats"))], "old_ok": (i, z, a) in old[u], "new_ok": (i, z, a) in {key(w) for w in new[u]}} for n, (u, i, z, a) in CHECKS.items()}
    # 配置の測定と 20 の人物・時点
    st0 = E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json()
    F = {"P000": E25.facts25(st0, E["scopes"])} | {p["proposal_id"]: E25.facts25(p["state"], E["scopes"]) for p in st["proposals"]}
    rows = []
    for i, a in enumerate(st["attempt_log"]):
        eb, k, nid = SM.S24.MT.expected_base24(st, i), int(str(a["round"]).replace("round", "")), a["proposal_id"]
        seen = {(u["person"], u["round"]): u.get("about") or "P000" for u in st["utterances"]}
        for p in PERSONS:
            ws = E25.standing25(reg["wishes"], p, k)
            res = [dict(w, **E25.outcome25(F[seen[(p, w["ref_round"])]], F[eb], F[nid], w)) for w in ws]
            re_ = next((u for u in st["utterances"] if u["person"] == p and u["round"] == k + 1), {})
            rows.append({"attempt": nid, "base": eb, "class": a["class"], "person": p, "wishes": res, "counts": {r: sum(1 for x in res if x["result"] == r) for r in sorted({x["result"] for x in res})}, "reaction": re_.get("reaction_choice"),
                         "remaining": [f"{x['item']}@{x['scope'] or '全体'}:{x['result']}" for x in res if x["result"] in ("未達", "測定不能", "悪化", "部分実現")],
                         "same_from_rule": sorted((w["item"], str(w["scope"]), w["act"]) for w in E25.standing25([w for u in new.values() for w in u], p, k)) == sorted((w["item"], str(w["scope"]), w["act"]) for w in ws)})
    ctl = {t: [[w["item"], w["scope"], w["act"], w["validity"]] for w in E25.read25(t)] for t in CONTROLS}
    seq = lambda *ts: [[w["item"], w["act"], w.get("priority")] for w in E25.standing25([dict(w, utterance_id=f"round{n}-X", person="X", round=n) for n, t in enumerate(ts) for w in E25.read25(t)], "X", len(ts) - 1)]  # noqa: E731
    folds = {"priority_only": seq("ベンチを増やしてほしいです。", "ベンチを優先という話は取り消します。"), "withdraw": seq("芝生を増やしてほしいです。", "芝生を増やす話は取り下げます。"), "this_turn_next_round": seq("今回は屋根を足してほしいです。", "机を置いてほしいです。"), "sufficient_after_add": seq("机を置いてほしいです。", "机は十分あります。")}
    root = HERE.parent / "plaza_backend"
    imp = [str(p.relative_to(root)) for p in root.glob("consensus_w*/*.py") if p.name != "evaluate25.py" and re.search(r"evaluate25|wish_register", p.read_text(encoding="utf-8"))]
    south = {n: {"bench_and_table_in_south": F[n][(SOC, "南")] > 0, "existing_indicator_value": E["measurer"].value(p["state"], SOC, "南"), "reactions": {q: next((u["reaction_choice"] for u in st["utterances"] if u["person"] == q and u.get("reaction_to") == n), None) for q in PERSONS}} for n, p in ((x["proposal_id"], x) for x in st["proposals"]) if n in ("P002", "P003", "P004", "P010")}
    return {"register": {"n": len(reg["wishes"]), "missing_span": [w["id"] for w in reg["wishes"] if w["span"] not in texts[w["utterance_id"]]], "utterances": len(rr), "empty": [u for u, w in rr.items() if not w]}, "old_reading": {u: [list(x) for x in v] for u, v in old.items()}, "new_reading": {u: [[w["item"], w["scope"], w["act"], w["span"]] for w in v] for u, v in new.items()},
            "compare": cmp_, "check_points": points, "person_time": rows, "layout_values": {n: {f"{i}@{z or '全体'}": v for (i, z), v in f.items() if (i, z) in {(w["item"], w["scope"]) for w in reg["wishes"]}} for n, f in F.items()}, "controls": ctl, "folds": folds, "support_side_imports": imp, "south_gathering_place": south}


def judge(o):
    c, rows = COND["criteria"], o["person_time"]
    pt = {(r["attempt"], r["person"]): r for r in rows}
    f = o["folds"]
    x = lambda n: {(w["item"], w["scope"]): w["result"] for w in pt[(n, "X")]["wishes"]}  # noqa: E731
    return {c[0]: not o["register"]["missing_span"] and o["register"]["utterances"] == 22 and not o["register"]["empty"], c[1]: all(p["new_ok"] for p in o["check_points"].values()) and not all(p["old_ok"] for p in o["check_points"].values()), c[2]: all(not v["rule_only"] and not v["register_only"] for v in o["compare"].values()),
            c[3]: len(rows) == 20 and all(sum(r["counts"].values()) == len(r["wishes"]) > 0 for r in rows) and all(any(w["result"] == "測定不能" for w in pt[(a, "Y")]["wishes"]) for a in ("P001", "P010")) and all(r["same_from_rule"] for r in rows),
            c[4]: all(x(f"P{n:03d}")[(PAVE, "南")] == "維持" and x(f"P{n:03d}")[(PAVE, "トイレ")] == "未達" for n in range(5, 11)), c[5]: all([tuple(w[:3]) for w in o["controls"][t]] == CONTROLS[t] for t in CONTROLS) and o["controls"]["今回は屋根を足してほしいです。"][0][3] == "this_turn" and f["priority_only"] == [["seats", A, "withdrawn"]] and f["withdraw"] == [] and f["this_turn_next_round"] == [["table_count", A, None]] and f["sufficient_after_add"] == [["table_count", "sufficient", None]],
            c[6]: all("remaining" in r for r in rows if r["reaction"] == "accept") and any(r["reaction"] == "accept" and r["remaining"] for r in rows), c[7]: not o["support_side_imports"]}


def cmd_wishes(a):
    st, E = SM.source_state(), SM.EN.env21("CS2")
    if not (M.PROT / "conditions" / f"{UNIT}.json").exists():
        M.dev_trial(UNIT, "読みの規則の試し（条件を書く前）", "直したこと: 同じベンチの二重の計上、『増やす話は取り下げます』を増やす希望と読む誤り、『木陰を増やし』を木のそばのベンチと読む誤り、道路沿いの範囲、範囲を省いた言い直し。登録簿はその後に固定した", "条件を書く前の試し")
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_W, impl_files=IMPL_W, implemented="evaluate25（希望の読み直し・現在の希望・配置の測定）") as u:
        out = run_all(st, E)
        u.criteria = crit = judge(out)
        u.save("v3/v3_wishes.json", M.head(UNIT, "public_wish_rereading", FILES_W, criteria=dict(crit), **out))
        u.findings = [f"確認点 9 件のうち、直す前の規則で正しかったのは {sum(p['old_ok'] for p in out['check_points'].values())} 件"]
        u.unverified = ["第三者の符号化", "未知の発話での読み取り", "広さ・余地の水準"]
    M.show(u.criteria)


COMMANDS = {"wishes": cmd_wishes}
