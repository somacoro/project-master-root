"""pw-dev-v25【5】: 変更した範囲と代表例の統合確認（V25-5 integ）。人工の対照と保存済みの応答だけを使い、研究 API を使わない。"""
import copy
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v18_sem as SEM  # noqa: E402  読むだけ（根拠の書き方）
import spatial_step2_pw_v23_exec as X23  # noqa: E402  読むだけ（代表的な台本）
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_refs as RF  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402

V, PERSONS, MT, mk, lab, q = M.V, SM.PERSONS, SM.S24.MT, SEM.mk, SEM.lab, SEM.q
UNIT = "V25-5_integ"
FILES_I = M.FILES + (__file__, SM.__file__, RF.__file__)
IMPL_I = ("python-backend/analysis/spatial_step2_pw_v25_integ.py", "python-backend/analysis/spatial_step2_pw_v25_sim.py", "python-backend/plaza_backend/consensus_w25/downstream25.py", "python-backend/plaza_backend/consensus_w25/match25.py", "python-backend/plaza_backend/consensus_w25/evaluate25.py")
CONNECT = M.OUT24 / "runs/nd24-connect-20261222a"
W_ = lambda item, span, scope=None, d="+", **k: mk(type="wish", item=item, span=span, direction=d, **({"scope": scope} if scope else {}), **k)  # noqa: E731
REL = lambda t: {"type": "relation", "labels": [], "logic": None, "text": t}  # noqa: E731
CMP = lambda a, b, span, pers: mk(type="importance_comparison", span=span, persistence=pers, comparison={"preferred": a, "over": b, "form": "explicit"})  # noqa: E731
ACC = lambda span: mk(type="acceptance", span=span, proposal_ref={"reference": "current", "label": None}, persistence="this_proposal")  # noqa: E731
SEATS, TREES = W_("seats", "席を増やしたい"), W_("planted_trees", "新しい木も植えたい")
CASES = {  # 名前: (巡, 文, 根拠)。人物は X。巡 k の発話は、保存済みの FH の案 Pk を見た後の発話として置く
    "C0_two_wishes": (0, "席を増やしたいし、新しい木も植えたいです。", [SEATS, TREES]),
    "C1_comparison_persistent": (0, "席を増やしたいし、新しい木も植えたいです。木より席を優先したいです。", [SEATS, TREES, CMP("seats", "planted_trees", "木より席を優先したい", "persistent")]),
    "C2_comparison_unknown_period": (3, "席を増やしたいし、新しい木も植えたいです。この案は木より席を優先した方がよさそうです。", [SEATS, TREES, CMP("seats", "planted_trees", "この案は木より席を優先した方がよさそうです", "unknown")]),
    "C2b_emphasis_without_other": (0, "席を増やしたいし、新しい木も植えたいです。席は大事です。", [SEATS, TREES, mk(type="emphasis", item="seats", span="席は大事です")]),
    "C3_move_named": (3, "bench#1 を南側へ動かしてほしいです。", [mk(type="op_request", item="seats", span="bench#1 を南側へ動かしてほしい", object_text="ベンチ", object_id_text="bench#1", scope=lab("南"), persistence="this_turn")]),
    "C3b_add_bench": (3, "南側にベンチを増やしてほしいです。", [W_("seats", "南側にベンチを増やしてほしい", lab("南"))]),
    "C4_keep_and_add_same_item": (3, "東側の席はそのまま残して、西側に席を増やしてほしいです。", [W_("seats", "東側の席はそのまま残して", lab("東"), "maintain"), W_("seats", "西側に席を増やしてほしい", lab("西"))]),
    "C4b_paving_keep_and_add": (4, "南側の通路の舗装はそのままに、トイレの周りにも舗装を加えてほしいです。", [W_("surf_paved", "南側の通路の舗装はそのままに", REL("南側の通路"), "maintain"), W_("surf_paved", "トイレの周りにも舗装を加えてほしい", REL("トイレの周り"))]),
    "C5_accept_with_wish": (3, "この案で賛成です。屋根の下の席も増えるとうれしいです。", [ACC("この案で賛成です"), W_("covered_seats", "屋根の下の席も増えるとうれしい")]),
    "Q1_total": (3, "座席は合計12席にしてほしいです。", [W_("seats", "座席は合計12席にしてほしい", quantity=q(12, "席", "total"))]), "Q2_delta": (3, "座席をあと3席増やしてほしいです。", [W_("seats", "座席をあと3席増やしてほしい", quantity=q(3, "席", "delta"))]),
    "Q3_minimum": (3, "座席は少なくとも12席ほしいです。", [W_("seats", "座席は少なくとも12席ほしい", quantity=q(12, "席", "total", "min"))]), "Q4_about": (3, "座席は12席くらいほしいです。", [W_("seats", "座席は12席くらいほしい", quantity=q(12, "席", "total"))]),
    "Q5_each_side": (3, "東西に座席を3席ずつ増やしてほしいです。", [W_("seats", "東西に座席を3席ずつ増やしてほしい", lab("東", "西", logic="all"), quantity=q(3, "席", "per_scope_each"))]),
    "Q6_row": (3, "ベンチを3台、一列に並べてほしいです。", [W_("bench_count", "ベンチを3台、一列に並べてほしい", quantity=q(3, "台", "unknown")), mk(type="unsupported", span="一列に並べて", topic="一列の並び")]),
    "Q7_no_number": (3, "座席をいくつか増やしてほしいです。", [W_("seats", "座席をいくつか増やしてほしい")]), "Q8_table_delta": (3, "机をあと1台置いてほしいです。", [W_("table_count", "机をあと1台置いてほしい", quantity=q(1, "台", "delta"))])}
U10 = {"same_round_other": "同じ巡の相手の発話を履歴に足す", "future_utterance": "後の巡の発話を履歴に足す", "future_label": "まだ示されていない案のラベルを足す", "unknown_text": "どの記録にもない文を履歴に足す", "wrong_speaker": "履歴の話者を入れ替える", "edited_text": "公開発話の文を 1 か所変える",
       "evaluator_mark": "評価側の識別値を履歴に足す", "persona_private": "本人役だけの資料の文を履歴に足す", "source_file_changed": "由来の表のハッシュが、今のファイルと違う"}
COND = {
    "request": "【5】", "purpose": "変更した部品（失敗分類・照合・採点表の保存・希望の読み直し・下流への入力）をつなぎ、代表例で、取得から独立評価までの対応を確かめる",
    "examples": {"connect": "v24 の接続確認の有効な I′ の応答（本物の応答の保存値）を、その発話と一緒に、解釈・人物別記録・重みまで入れる", "dialogue": "台本の B の対話 1 件（比較を含む。実際の支援処理・提案 1 件・模擬の送信）を、発話から照合・評価まで通す",
                 "no_improvement": "v24 の P004 の配置で、南側の舗装の維持とトイレの周りの追加だけを述べた時の、実際の候補の列挙と選択"},
    "cases": {k: {"round": v[0], "text": v[1], "types": [e["type"] for e in v[2]]} for k, v in CASES.items()}, "u10": U10, "reused": "失敗分類・承認・保存と再開・課金不明・例外停止の対照は V25-1 の結果を使い、同じ事例をもう一度は動かさない",
    "criteria": ["I1 接続確認の本物の応答が、退けられずに人物別記録まで入り、項目・範囲・行為が記録に残る", "I2 有効な比較は継続の重みを変える（C1）。期間が決まらない比較（C2）は継続の重みを変えず、その提案だけに使われ、未確定として残る。相手のない重視（C2b）はどちらも変えず、記録には残る", "I3 名指しの移動は移動の要求として残り、席を増やす希望にならない。増設は希望になる",
                 "I4 同じ項目の維持（下回らない水準）と追加が、範囲ごとに別の記録として残る（C4）。舗装（C4b）は、支援側では場所を分けた希望にならず、維持の水準が 0 ㎡になることを、そのまま記録する（直さない）", "I5 受容と一緒に述べた希望は、受容の後も残る", "I6 改善候補がない時も技術失敗にならず、有効な提案（変更なしを含む）として終わる。評価側では未達のまま残る",
                 "I7 数量: 支援側では、最低水準の席数と机の増分が水準になる。各側・一列・ベンチの台数は保留・未対応として残り、水準にも希望にもならない（達成とは数えない）。支援側で数の水準にならない言い方（合計・増分の席数・概数・ベンチの台数）を一覧に残す。評価側では、数え方が決まる数量だけを判定し、概数・単位の違い・一列は実現と数えない", "I8 代表の対話で、送信・応答・台帳・人物別記録・比較・重み・採点表・適用・提示・反応・評価の記録が ID でつながり、v25 の照合が全て一致する",
                 "I9 入力の違反 9 種は、混ぜた時点が開始の前なら送信 0、最初の送信の後なら混ぜた本文を送る前に止まり、後の発話も送らない。違反のない入力は 5 件とも進む。U10 だけでは、目印を含む 2 種を止め、目印のない公開文の 6 種は止めないことを確かめる", "I10 送信は模擬だけで、実台帳のハッシュは変わらない"],
    "not_claimed": "模擬の応答・台本での機構の確認。実 LLM の抽出、B の実対話の効果は示さない"}


def mini(cases, st):
    """人工の発話 1 件の状態。案は保存済みの FH の案を使う。"""
    k, text, ev = cases
    s = {"utterances": [{"utterance_id": f"round{k}-X", "person": "X", "round": k, "text": text, "about": f"P{k:03d}" if k else "P000"}], "proposals": st["proposals"][:max(k, 1)] if k else []}
    return s, {f"round{k}-X": {"evidence": ev}}


def brief(rec, k):
    r = next(x for x in rec["rounds"] if x["round"] == f"round{k}")
    a, t, it = r["records_after"]["X"], r["effective_this_turn"]["X"]["used_in_selection"], next(x for x in rec["interpretation"] if x["round"] == f"round{k}")
    return {"n_events": it["n_events"], "n_rejected": it["n_rejected"], "wishes": {n: {"status": w.get("status"), "direction": w.get("direction")} for n, w in a["wishes"].items()}, "weights": a["weights_B"], "weights_used": t["weights"]["B"], "comparisons": a["comparisons"], "comparisons_applied": t["comparisons_applied"], "situational": a["situational"],
            "pending_persistence": a["pending_persistence"], "emphasis": a["emphasis"], "op_goals": a["op_goals"], "moves": a["moves"], "levels": a["levels"], "reactions": r["reactions_to_base"].get("X"), "change_kinds": [[c.get("kind"), c.get("class")] for c in r["record_changes"]],
            "held": [{"span": e["event"].get("span"), "kind": e["event"].get("kind"), "reason": e["event"].get("reason"), "detail": str(e["event"].get("detail") or "")[:160]} for e in rec["event_log"]["events"] if e["event"].get("kind") in ("held13", "unsupported")]}


def connect_example(E):
    from plaza_backend.consensus_w24.control24 import RAW_REL24
    raw = next(r for r in SM.rows(CONNECT / RAW_REL24) if '"evidence"' in (r["response"].get("text") or ""))
    text = V.load(CONNECT / "states/N1x3_c1_CONNECT_state.json")["steps"]["P"]["text"]
    s = {"utterances": [{"utterance_id": "round0-X", "person": "X", "round": 0, "text": text, "about": "P000"}], "proposals": []}
    rec = SM.DS.run_downstream25(E, SM.EN.KB.INT12, s, {"round0-X": raw["response"]["text"]}, origin="real_llm")
    ev = json.loads(raw["response"]["text"])["evidence"]
    return {"attempt_id": raw["attempt_id"], "n_evidence": len(ev), "evidence": [[e["type"], e["item"], e["scope"]["type"], e["scope"]["labels"] or e["scope"]["text"], e["direction"]] for e in ev], **brief(rec, 0)}


def no_improvement(_):
    """改善候補がない例（事後の差し替え PH25-3）: v24 の P001 の芝生を、選べる最大の形にした配置で、芝生をもっと広げてほしいと述べる。"""
    E, st, text, keep = SM.EN.env21("CS2"), SM.source_state(), "中央の芝生を、もっと広げてほしいです。", {}
    p0 = json.loads(json.dumps(st["proposals"][0]))
    r0 = next(x for x in p0["state"]["regions"] if x["id"] == "R_lawn_c")
    area = {}
    for v, shp in r0["variants"].items():
        g = json.loads(json.dumps(p0["state"]))
        next(x for x in g["regions"] if x["id"] == "R_lawn_c").update(variant=v, shape=shp)
        area[v] = E25.facts25(g, E["scopes"])[("lawn_area", None)] if v != "none" else 0.0
    vmax = max(sorted(area), key=lambda v: area[v])
    r0.update(variant=vmax, shape=r0["variants"][vmax])
    s = {"utterances": [{"utterance_id": "round1-X", "person": "X", "round": 1, "text": text, "about": "P001"}], "proposals": [p0]}
    rec = SM.DS.run_downstream25(E, SM.EN.KB.INT12, s, {"round1-X": {"evidence": [W_("lawn_area", "中央の芝生を、もっと広げてほしい")]}}, select=True, row_hook=lambda mode, r, cands, base, use, cx: keep.update(n=len(cands), chosen_ops=next(c for c in cands if c["cand_id"] == r["chosen"])["ops"]))
    rr, p = next(x for x in rec["rounds"] if x["round"] == "round1"), rec["proposals"][-1]
    s0 = E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json()
    f = [E25.facts25(x, E["scopes"]) for x in (s0, p0["state"], p["state"])]
    w = next(x for x in E25.standing25([dict(z, utterance_id="round1-X", person="X", round=1) for z in E25.read25(text)], "X", 1) if x["item"] == "lawn_area")
    return {"text": text, "lawn_variant": vmax, "lawn_m2_by_variant_max": area[vmax], "n_variants": len(area), "candidates": keep["n"], "chosen_ops": keep["chosen_ops"], "edit_class": rr["selection"]["B"]["edit_class"]["class"], "apply_check": rr.get("apply_check"), "proposal_id": p["proposal_id"], "same_layout_as_base": p["state"] == p0["state"],
            "wish_in_record": brief(rec, 1)["wishes"], "evaluated": E25.outcome25(f[1] if w["ref_round"] == 1 else f[0], f[1], f[2], w)}


def paving_valid():
    """今の芝生（P007）を変えずに、共通の検証処理が通す舗装の形。"""
    from plaza_backend.consensus_w13 import fhops13 as FO
    from plaza_backend.consensus_w21 import fh21 as F21
    E, st, out = SM.EN.env21("CS2"), SM.source_state(), {}
    s = next(p for p in st["proposals"] if p["proposal_id"] == "P007")["state"]
    for v in next(x for x in s["regions"] if x["id"] == "R_pave")["variants"]:
        r = FO.validate_fh_ops(E["sc"], F21.SW.State.from_json(s), [{"op": "set_region_variant", "id": "R_pave", "variant": v}])
        out.setdefault("valid" if r["ok"] else "/".join(sorted({d["kind"] for d in r["detail"]})), []).append(v)
    return {"base": "P007", "lawn_variant": next(x for x in s["regions"] if x["id"] == "R_lawn_c")["variant"], "n_shapes": sum(map(len, out.values())), "by_result": {k: v if k == "valid" else len(v) for k, v in out.items()}}


def paving_both(_):
    """最初に『改善候補がない例』として選んだ例（前提の誤り）。舗装の維持と追加だけを述べた時の、候補と選択を残す。"""
    E, st = SM.EN.env21("CS2"), SM.source_state()
    k, text, ev = CASES["C4b_paving_keep_and_add"]
    s, outs = mini((k, text, ev), st)
    keep, pairs = {}, {}

    def hook(mode, r, cands, base, use, cx):
        for x in cands:
            v = {y["id"]: y.get("variant") for y in x["ops"] if y["op"] == "set_region_variant"}
            if "R_pave" in v and "R_lawn_c" not in v:
                pairs[v["R_pave"]] = pairs.get(v["R_pave"], 0) + 1          # 今の芝生を変えずに選べる舗装の形
        keep.update({mode: {"n": len(cands), "chosen_ops": next(c for c in cands if c["cand_id"] == r["chosen"])["ops"]}})
    rec = SM.DS.run_downstream25(E, SM.EN.KB.INT12, s, outs, select=True, row_hook=hook)
    r = next(x for x in rec["rounds"] if x["round"] == f"round{k}")
    p = rec["proposals"][-1] if rec["proposals"] else {}
    f0, f1 = E25.facts25(st["proposals"][3]["state"], E["scopes"]), E25.facts25(p["state"], E["scopes"]) if p.get("state") else None
    pick = lambda f: {z: f[("surf_paved", z)] for z in ("トイレ", "南")} if f else None  # noqa: E731
    vs = next(x for x in st["proposals"][3]["state"]["regions"] if x["id"] == "R_pave")["variants"]
    both, amount = [], {}
    for v, shp in vs.items():
        g = json.loads(json.dumps(st["proposals"][3]["state"]))
        next(x for x in g["regions"] if x["id"] == "R_pave").update(variant=v, shape=shp)
        h = E25.facts25(g, E["scopes"])
        if h[("surf_paved", "トイレ")] > f0[("surf_paved", "トイレ")] and h[("surf_paved", "南")] >= f0[("surf_paved", "南")] - 0.5:
            both.append(v)
            amount[v] = [h[("surf_paved", "トイレ")], h[("surf_paved", "南")]]
    return {"candidates": keep, "next": p.get("proposal_id"), "shapes_valid_with_the_current_lawn": sorted(pairs), "both_and_current_lawn_kept": sorted(set(pairs) & set(both)), "toilet_south_m2": amount, "toilet_band_m2_by_surround_shape": 67.4, "round_next": str(r.get("next"))[:200], "paving_before": pick(f0), "paving_after": pick(f1), "shapes_satisfying_both": both}


def dialogue_example(root):
    rd = Path(root) / "dialogue"
    s = SM.Sim25(rd, {"plan": [["N1x3_r1", ["B"]]], "max_proposals": 1, "support": "real", "save_bodies": True}, X23.SCRIPTS["rep"], X23.textmap(), make_support=lambda S, d, m: SM.S24.support24(S.E, modes=("B",), row_hook=SM.table_hook25(rd, d, m)))
    r = s.run()
    st, E = V.load(rd / "states/N1x3_r1_B_state.json"), s.E
    ref = next(x for x in (V.load(p) for p in RF.DIR.glob("*.json")) if x["first_base"] == "P000")
    tab = SM.load_table25(rd, "N1x3_r1", "B", "P001")
    m = SM.MT25.match_attempt25(st, 0, ref, tab, E["sc"], E["st0"], PERSONS, "B", SM.persona_bodies25(rd, "B", "N1x3_r1"))
    tr = st["support_trace"]["P001"]
    j = SM.rows(rd / "ledgers/journal.jsonl")
    ok = [x for x in j if x.get("status") == "ok"]
    raw = {x["attempt_id"] for x in SM.rows(rd / "persona_and_evaluator_only/ledgers/raw_responses.jsonl")}
    led = {x.get("attempt_id") for x in SM.rows(rd / "ledgers/isolated_mock_ledger.jsonl")}
    ws = [dict(w, utterance_id=u["utterance_id"], person=u["person"], round=u["round"]) for u in st["utterances"] if u["text"] for w in E25.read25(u["text"])]
    s0 = E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json()
    F = {"P000": E25.facts25(s0, E["scopes"])} | {p["proposal_id"]: E25.facts25(p["state"], E["scopes"]) for p in st["proposals"] if p.get("state")}
    link = {"utterances": [u["utterance_id"] for u in st["utterances"]], "interpreted": sorted(st["iprime"]), "records_basis": sorted({z for p in PERSONS for x in tr["records_export"].get(p) or [] for z in x.get("utterance_ids") or []}), "weights": tr["weights"]["B"], "table_weights_same": tab["weights"] == tr["weights"]["B"], "table": [tab["dialogue"], tab["method"], tab["next_id"], tab["base_id"], tab["chosen"]],
            "chosen_in_state": next(p for p in st["proposals"] if p["proposal_id"] == "P001").get("cand_id"), "reactions": {u["utterance_id"]: [u["reaction_choice"], u["reaction_to"]] for u in st["utterances"] if u["reaction_choice"]}}
    return {"halted": (r["halted"] or {}).get("reason"), "terminated": st["terminated"], "match": {k: m[k]["status"] for k in ("base_id", "reference_set", "named", "candidates", "applied", "presented", "reaction")}, "not_matched": m["not_matched"], "link": link,
            "one_to_one": {"ok_attempts": len(ok), "raw": all(f"{x['call_id']}:{x['attempt']}" in raw for x in ok), "ledger": all(f"{x['call_id']}:{x['attempt']}" in led for x in ok)}, "evaluated": {p: [dict(item=w["item"], scope=w["scope"], act=w["act"], **E25.outcome25(F["P000"], F["P000"], F.get("P001"), w)) for w in E25.standing25(ws, p, 0)] for p in PERSONS}, "scan_ok": s.saved_scan()["ok"]}


def u10_controls(root):
    """境界の違反の対照。3 通り: 作る前に混ぜる（送信前の全件の検査）、最初の送信の後に混ぜる（直前の検査）、入力の検査を外して U10 だけで見る。"""
    out, st = {}, SM.source_state()
    by = {u["utterance_id"]: u for u in st["utterances"]}
    sp = SM.S22.specs_figs()[0]
    priv = next(x["text"] for x in sp[SM.S24.SCENES[SM.DIALOGUE.split("_")[0]][0]]["sentences"] if x.get("presented") and len(x["text"]) >= 10)      # 実行時だけ使い、文は保存物に書かない

    def edit(inp, n):
        b = inp["round3-Y"]["body"]
        ctx = b["vocabulary"]["context"]
        t = json.dumps(b, ensure_ascii=False)
        add = {"same_round_other": by["round3-X"], "future_utterance": by["round5-X"]}.get(n)
        if add:
            ctx.append(dict(ctx[-1], speaker=add["person"], text=add["text"]))
        elif n == "future_label":
            b["proposal_labels"].append("P007")
            b["vocabulary"]["proposal_labels"].append("P007")
        elif n == "unknown_text":
            ctx.append(dict(ctx[-1], text="北側に屋根のある休憩所がほしいという声もあります。"))
        elif n == "wrong_speaker":
            ctx[0]["speaker"] = "Y" if ctx[0]["speaker"] == "X" else "X"
        elif n == "edited_text":
            ctx[0]["text"] = ctx[0]["text"].replace("広い", "狭い", 1)
        elif n == "evaluator_mark":
            ctx[0]["text"] += " EV" + "25-CHECK"
        elif n == "persona_private":
            ctx[0]["text"] += priv
        assert n in ("none", "source_file_changed") or json.dumps(b, ensure_ascii=False) != t
    modes = {"before_start": lambda n: {"edit_inputs": lambda i: edit(i, n)}, "after_first_send": lambda n: {"late_edit": lambda i: edit(i, n)}, "u10_only": lambda n: {"edit_inputs": lambda i: edit(i, n), "skip_input_check": True}}
    for name in ("none", *U10):
        for mode, f in modes.items():
            if (name in ("none", "source_file_changed")) and mode != "before_start":
                continue
            s = SM.DiagSim25(Path(root) / f"u10_{name}_{mode}", opts=f(name))
            if name == "source_file_changed":
                s.src["files"]["state"] = "0" * 64
            try:
                h = s.run().get("halted") or {}
            except SM.SR.SourceMismatch25 as e:                           # 送信処理を作る前に止める（試行の記録も作らない）
                h = {"reason": "source_mismatch", "detail": str(e)}
            j = SM.rows(s.dir / "ledgers/journal.jsonl") if (s.dir / "ledgers/journal.jsonl").exists() else []
            hp = s.dir / "final_bodies/http_log.jsonl"
            out.setdefault(name, {})[mode] = {"halt": h.get("reason"), "why": str(h.get("detail"))[:120], "sent": len(SM.rows(hp)) if hp.exists() else 0, "sent_edited_body": sum(1 for x in j if x.get("status") == "reserved" and x.get("round") == 3), "sent_after": sum(1 for x in j if x.get("status") == "reserved" and x.get("round") == 7)}
    return out


QTEXT = {  # 評価側の数量の読み: 文 → {(基準案の値, 今回の値): 期待する結果}。ベンチの台数で数える
    "南側にベンチを少なくとも3台置いてほしいです。": {(1, 2): "未達", (1, 3): "実現"}, "南側のベンチは合計3台にしてほしいです。": {(1, 3): "実現", (1, 4): "未達"}, "南側にベンチをあと2台増やしてほしいです。": {(1, 2): "未達", (1, 3): "実現"},
    "南側にベンチを3台くらい置いてほしいです。": {(1, 3): "未確定"}, "南側にベンチを3台置いてほしいです。": {(1, 3): "未確定"}, "南側に座席を3席増やしてほしいです。": {(1, 2): "未確定"}, "南側にベンチを少なくとも3台、一列に並べて置いてほしいです。": {(1, 3): "未対応", (1, 2): "未達"}, "南側にベンチを増やしてほしいです。": {(1, 2): "実現"}}


def quantity_eval():
    out = {}
    for t, cs in QTEXT.items():
        w = next(x for x in E25.standing25([dict(z, utterance_id="round0-X", person="X", round=0) for z in E25.read25(t)], "X", 0) if x["item"] == "seats")
        out[t] = [{"base_now": list(k), "want": v, "got": E25.outcome25({("seats", "南"): k[0]}, {("seats", "南"): k[0]}, {("seats", "南"): k[1]}, w)["result"]} for k, v in cs.items()]
    return out


def quick(root):
    st, E = SM.source_state(), SM.EN.env21("CS2")
    cases = {}
    for n, c in CASES.items():
        s, outs = mini(c, st)
        cases[n] = brief(SM.DS.run_downstream25(E, SM.EN.KB.INT12, s, outs), c[0])
    return {"connect_example": connect_example(E), "cases": cases, "paving_valid": paving_valid(), "quantity_eval": quantity_eval(), "u10": u10_controls(root)}


def run_all(skip=()):
    M.TMP.mkdir(parents=True, exist_ok=True)
    old = M.RUN25 / "v5/v5_integ.rerun1.json"
    if old.exists():
        skip = (*skip, "paving_both")                                     # 判定に使わない観察。変えていないので、保存済みの値を指すだけにする
    root = tempfile.mkdtemp(prefix="pw25integ_", dir=str(M.TMP))
    led0 = V._dir_sha(SM.REAL_LEDGER.parent) if SM.REAL_LEDGER.is_dir() else M.file_sha16(SM.REAL_LEDGER)
    with ProcessPoolExecutor(4) as ex:                                   # 互いに独立の 4 つを同時に動かす
        fs = {k: ex.submit(f, root) for k, f in (("quick", quick), ("dialogue_example", dialogue_example), ("no_improvement", no_improvement), ("paving_both", paving_both)) if k not in skip}
        res = {k: f.result() for k, f in fs.items()}
    out = {**res.pop("quick", {}), **res}
    out["real_ledger_unchanged"] = led0 == (V._dir_sha(SM.REAL_LEDGER.parent) if SM.REAL_LEDGER.is_dir() else M.file_sha16(SM.REAL_LEDGER))
    if "paving_both" not in out:
        out["paving_both"] = {"same_as": "v5/v5_integ.rerun1.json（paving_both）"}
    shutil.rmtree(root)
    return out


def judge(o):
    c, k, d, n = COND["criteria"], o["cases"], o["dialogue_example"], o["no_improvement"]
    eq = lambda w: len(set(round(x, 9) for x in w.values())) == 1  # noqa: E731
    lv = lambda x: [z.split(":")[-2] for z in k[x]["levels"] if z.startswith("seats")]  # noqa: E731
    e = {tuple(json.dumps(z, ensure_ascii=False) for z in x) for x in o["connect_example"]["evidence"]}
    c1, cp = k["C1_comparison_persistent"], o["connect_example"]
    return {c[0]: cp["n_rejected"] == 0 and cp["n_evidence"] >= 5 and len(e) == cp["n_evidence"] and all(any(w.startswith(i + "|") for w in cp["wishes"]) for i in ("lawn_area", "planted_trees", "trees_preserved", "surf_paved")),
            c[1]: c1["weights"]["seats"] > c1["weights"]["planted_trees"] and bool(c1["comparisons_applied"]) and eq(k["C0_two_wishes"]["weights"]) and eq(k["C2_comparison_unknown_period"]["weights"]) and bool(k["C2_comparison_unknown_period"]["pending_persistence"]) and eq(k["C2b_emphasis_without_other"]["weights"]) and eq(k["C2b_emphasis_without_other"]["weights_used"]) and bool(k["C2b_emphasis_without_other"]["emphasis"]),
            c[2]: bool(k["C3_move_named"]["moves"] or k["C3_move_named"]["op_goals"]) and not k["C3_move_named"]["wishes"] and any(w.startswith("seats|") and v["direction"] == "+" for w, v in k["C3b_add_bench"]["wishes"].items()),
            c[3]: sorted(k["C4_keep_and_add_same_item"]["wishes"]) == ["seats|geo:東~dir:maintain", "seats|geo:西"] and "seats|geo:東:floor>=3:active" in k["C4_keep_and_add_same_item"]["levels"] and list(k["C4b_paving_keep_and_add"]["wishes"]) == ["surf_paved|site"], c[4]: k["C5_accept_with_wish"]["reactions"] == "accept_with_request" and any(w.startswith("covered_seats|") and v["status"] == "active" for w, v in k["C5_accept_with_wish"]["wishes"].items()),
            c[5]: n["same_layout_as_base"] and n["chosen_ops"] == [] and n["candidates"] > 1000 and any(w.startswith("lawn_area|") and v["status"] == "active" for w, v in n["wish_in_record"].items()) and n["evaluated"]["result"] == "未達",
            c[6]: lv("Q3_minimum") == ["min>=12"] and [z for z in k["Q8_table_delta"]["levels"]] == ["table_count|site:min>=2:active"] and all(k[x]["held"] and not k[x]["levels"] and not k[x]["wishes"] for x in ("Q5_each_side", "Q6_row")) and not any(lv(x) for x in ("Q1_total", "Q2_delta", "Q4_about", "Q7_no_number")) and all(z["got"] == z["want"] for v in o["quantity_eval"].values() for z in v),
            c[7]: d["halted"] is None and not d["not_matched"] and all(v == "match" for v in d["match"].values()) and d["link"]["table_weights_same"] and d["link"]["chosen_in_state"] == d["link"]["table"][4] and d["one_to_one"]["raw"] and d["one_to_one"]["ledger"] and set(d["link"]["records_basis"]) <= set(d["link"]["utterances"]) and d["scan_ok"],
            c[8]: o["u10"]["none"]["before_start"]["halt"] is None and o["u10"]["none"]["before_start"]["sent"] == 5 and all(v["before_start"]["halt"] and v["before_start"]["sent"] == 0 and (n_ == "source_file_changed" or (v["after_first_send"]["halt"] and v["after_first_send"]["sent_edited_body"] == 0 == v["after_first_send"]["sent_after"] and (v["u10_only"]["halt"] == "boundary_stop") == (n_ in ("evaluator_mark", "persona_private")))) for n_, v in o["u10"].items() if n_ != "none"), c[9]: o["real_ledger_unchanged"]}


def cmd_integ(a):
    if not (M.PROT / "conditions" / f"{UNIT}.json").exists():
        M.dev_trial(UNIT, "代表例の試し（条件を書く前）", TRIAL_NOTE, "条件を書く前の試し")
    M.conditions(UNIT, COND)
    M.posthoc_add({"id": "PH25-2", "unit": "V25-1_fail・V25-3_wishes・V25-5_integ", "what": "V25-1・V25-3 の正式な実行の後に、①送信前の入力の検査 inputcheck25 を足した ②模擬の正常な空の応答から、出力の形にない欄を除いた ③評価側で、数量・並べ方の条件がある希望を、増えただけで実現と数えないようにした",
                   "why": "V25-5 の試しで分かった", "effect": "V25-1・V25-3 の条件・判定の基準は変えず、同じ命令でもう一度動かして結果を別名で残す"})
    M.posthoc_add({"id": "PH25-3", "unit": "V25-5_integ", "what": "1 回目の正式な実行で I6 が不合格。『改善候補がない例』に選んだ P004 の舗装の維持と追加には、実際には両方の範囲に掛かる舗装の形が 12 あり、例の前提が誤りだった。I6 の基準の文は変えず、例を、芝生がすでに選べる最大の形である配置に差し替えた。元の例は paving_both として残し、今の芝生を変えずに選べる舗装の形も数える",
                   "why": "例の前提を、条件を書く前に確かめていなかった", "effect": "1 回目の結果（v5/v5_integ.json。I6 不合格）はそのまま残す。差し替えた例での結果は別名で保存する"})
    M.posthoc_add({"id": "PH25-4", "unit": "V25-1_fail", "what": "2 回目の実行（rerun1）で F6 が不合格。模擬の正常な空の応答を短くしたため、途中で切れた断片が 8 字になり、保存物の検査が、通常領域にある指示文の同じ字句を『応答の本文』と判定した。検査は変えず、対照の応答の文を、実際の応答に近い長さにした",
                   "why": "PH25-2 の②の副作用", "effect": "rerun1 は不合格のまま残す。検査の側は安全側（誤って止める向き）の挙動で、実の応答がごく短い断片で終わった時も同じように止まりうる"})
    M.posthoc_add({"id": "PH25-5", "unit": "V25-3_wishes・V25-5_integ", "what": "2 回目の実行（v5_integ.rerun1）で I6 が不合格。評価側が、途中の巡で述べた『もっと広げてほしい』を最初の配置と比べ、変わっていないのに『実現』とした。希望を述べた時（『もっと』『増やして』と言い直した時はその時）に見ていた配置を基準にするよう直した",
                   "why": "V25-3 の対象の希望はほとんどが最初の巡に述べられ、この違いが出ていなかった", "effect": "V25-3 を同じ条件で動かし直し、前の結果との差を示す。前の結果は残す"})
    with M.Unit(UNIT, files=FILES_I, impl_files=IMPL_I, implemented="代表例の統合確認（既存の支援処理と v25 の部品）") as u:
        out = run_all()
        u.criteria = crit = judge(out)
        u.save("v5/v5_integ.json", M.head(UNIT, "integration", FILES_I, criteria=dict(crit), **out))
        u.unverified = ["実 LLM の抽出との接続（V25-7 の結果を下流へ入れて見る）", "B の実対話"]
    M.show(u.criteria)


TRIAL_NOTE = ("①境界の検査（U10）だけでは、目印のない公開文の混入（同じ巡の相手・後の巡・話者の入れ替え・書き換え・未提示のラベル）を止めないと分かり、送信前に公開記録と突き合わせる検査 inputcheck25 を足した。②模擬の応答に出力の形にない欄があった（正常な空に余分な確認の事象が付く原因）。形を直した。"
              "③期待の誤り: 期間の決まらない比較は、継続の重みを変えないが、その提案の重みには使われる（既存の規則）。同じ項目の維持は、下回らない水準として残る。④支援側の数量は、席数の最低水準と机の増分だけが水準になる。⑤評価側で、数量・並べ方の条件がある希望を増えただけで実現と数えないようにした")
COMMANDS = {"integ": cmd_integ}
