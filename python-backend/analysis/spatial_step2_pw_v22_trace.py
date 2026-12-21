"""pw-dev-v22【1】・【2】: 必要条件なしの実施予定条件での、発話から独立評価までの試行ごとの追跡（V22-6 trace）。研究 API を使わない。

応答だけを模擬し、実際の支援（support21・pipeline21）・候補生成（CS2）・選択・検証・適用・画像の経路と、実施用の送信処理（transport22。偽の HTTP・模擬の承認・隔離した模擬台帳）を通す。
評価側は公開の欄（発話・試行の記録・提示した配置）と、公開情報だけで作る共通の参照候補集合だけを読む。支援の内部記録は、B の追跡と未反映の切り分けにだけ使い、評価の入力にしない。
"""
import json
import lzma
import os
import pickle
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_dlg as DLG  # noqa: E402  読むだけ（調整過程の候補の規則 K1〜K3）
import spatial_step2_pw_v21_focus as FC  # noqa: E402  読むだけ（段のつながりの検査・台本 F1）
import spatial_step2_pw_v22 as M  # noqa: E402
import spatial_step2_pw_v22_ref as RF  # noqa: E402
import spatial_step2_pw_v22_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import fhops13 as FO  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402

V, EN, R18, PERSONS = M.V, SM.EN, SM.R18, SM.PERSONS
CF = FC.CF
H, T, W, mk = R18.H, R18.T, R18.W, R18.mk
FILES_T = M.FILES + (__file__, SM.__file__, RF.__file__)
IMPL_T = ("python-backend/analysis/spatial_step2_pw_v22_trace.py", "python-backend/plaza_backend/consensus_w22/evaluate22.py")
TMPT = M.TMP / "trace"
OPEN, RX, RY, ACCEPT = R18.OPEN, R18.RX, R18.RY, R18.ACCEPT
Y0 = "席は少なくとも3席はほしいです。西側に新しく木を植えたいです。"
Y1 = "Xさんの屋根の下の席の希望もわかるので、座れる場所は屋根の下に置く形でもよいです。"
XA = "この案でよいです。できれば屋根の下の席も増えるとうれしいです。"
ADJ = {"X": [OPEN["X"], RF.SIT, RF.X2["V1_correction_marked"][1], T(XA, list(R18.ACC) + [W("covered_seats", "屋根の下の席も増えるとうれしい")], "accept")],
       "Y": [T(Y0, [W("seats", "席は少なくとも3席はほしい", q={"value": 3, "unit": "席", "mode": "total"}), W("planted_trees", "西側に新しく木を植えたい", R18.H.lab("西"))]), T(Y1, [], "request_change"), RY[0], ACCEPT]}
SCRIPTS_T = {"persist": FC.SCRIPTS_F["F1"], "adjust": ADJ, "nolayout": {"X": [OPEN["X"], RF.SIT, RX[1], ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT]}}
# 実行の置き場（場面・台本ごと）: (名前, 対話, 台本, 方式, FH の計画)
RUNS = [("T1_1x3_persist", "N1x3_T1", "persist", ["FH", "B"], None), ("T2_1x3_adjust", "N1x3_T2", "adjust", ["FH", "B"], None), ("T3_1x5_persist", "N1x5_T3", "persist", ["FH", "B"], None), ("T4_1x3_nolayout_FH", "N1x3_T4", "nolayout", ["FH"], {"2": "invalid"})]
STAGES = ("取得・解釈", "記録", "有効期間・打ち消し", "候補不足", "未達数", "満足度の幅と重み", "人物間の集約", "編集数の罰", "同点規則", "原因不明")

COND = {
    "request": "【1】・【2】（RES-04・06・07、IMP-05）",
    "purpose": "必要条件を置かない実施予定条件（v21 の本人役の資料・PERSONA_PROMPT21・研究用ゾーニング図・CS2・終了の規則）で、FH・B の代表的な模擬対話を、発話 → 希望・優先・適用期間 → I′・人物別記録・重み・達成条件（B）→ 評価側の重点 → 改善候補・選択・適用・提示 → 本人と他者の物理量・関係の変化 → 提示後の反応 → 終了と独立評価まで、同じ対話・試行・基準案で追跡する",
    "difference_from_v21_6": "V21-6 の評価側の人工 4 条件は使わない（条件の一覧は空）。本人役は v21 の資料（1 班・3 班・5 班の区分つきの説明と研究用ゾーニング図）。改善機会の参照候補集合の名指しは、支援の記録ではなく公開発話から作る",
    "runs": [{"name": n, "dialogue": d, "script": s, "methods": m, "fh_plan": f} for n, d, s, m, f in RUNS],
    "scripts": {"persist": "V21-6 の F1（両者が初発で継続の優先を述べる。巡 1 は変更要求、巡 2 で受容）", "adjust": "初発で Y が数量つきの条件（少なくとも3席）を述べる。巡 1 で X が今回限りの優先、Y が X の希望への言及と代替。巡 2 で X が訂正、Y が再要求。巡 3 で X が任意の改善を添えて受容、Y が受容",
                "nolayout": "X が今回限りの優先を述べた試行が FH の無効な編集になる（配置のない試行をまたぐ有効期間と、無効提案の区分の対照）"},
    "fh_mock": "公開の入力だけを読む模擬の FH: 公開の操作の仕様にある空いた置き場から、検証を通る最初のベンチの追加を選ぶ（試行ごとに置き場をずらす）。提案の良し悪しの確認には使わない",
    "reference_set": "参照候補集合＝同じ公開環境（CS2）・同じ編集権限で、その試行の基準案から列挙した候補。名指しは、今の基準案に向けた公開発話の中の物体の呼び名（evaluate22.named_public22）。両方式に同じ規則を当てる。B が実際に調べた集合（支援の記録）とは別の欄にし、対応を照合する。改善の候補は物理配置で数える",
    "classes": EV22.CLASSES22, "denominators": "全人物・時点 → 重点判明 → 測定可能 → 改善の余地を見る重点 → 改善候補あり → 有効案提示 → 改善。他者の公開の希望への影響と、公開で明示された既充足条件の維持は別の分母。必要条件は『対象なし』",
    "stages": list(STAGES), "stage_rule": "B の未改善（改善候補があり有効案が出たのに本人の重点が改善しない）を、I′ の抽出 → 人物別記録 → 重みへの適用 → 改善候補の有無 → 未達数 → 本人の効用（満足度の幅と重み） → 人物間の集約・編集数の罰 → 同点 の順に見て、最初に当てはまる段に置く。満足度の幅と重みでは、重点の重みがいくつなら本人の効用が並ぶか（w*）を出す。集約式・ベイズ更新・尺度・編集数の上限は変えない。FH は内部がないので原因不明",
    "named_control": "既存のベンチがある基準案で、名指しあり・なしの列挙を比べ、候補の行数・物理配置の数・改善の候補の数・改善機会の有無の違いを見る",
    "unit_controls": "人工の配置と値で、区分 13 種・既充足の条件の維持・喪失・測定不能・対象なし・他者への言及の除外を確かめる",
    "criteria": ["G1 全ての対話が、実施用の処理（承認・台帳の照合つき）で技術失敗・状態不一致・停止なしに終了し、終了の再計算が記録と同じ", "G2 B の全ての試行で段のつながり 11 項目（V21-6 の c1〜c11）を満たし、FH の全ての試行で当てはまる項目を満たす。FH の状態・入力に I′ の解釈・人物別記録・重み・候補・採点がない",
                 "G3 全ての人物・時点に区分が 1 つ付き、分母の連鎖の件数が区分と合う。必要条件は全て対象なしで、既充足の明示条件が 0 件の時は維持・悪化に数えない", "G4 参照候補集合が、同じ基準案なら FH と B で同じ（集合のハッシュ）。名指しの有無で候補の行数は変わっても、物理配置の数・改善の候補の数・改善機会の有無は変わらない",
                 "G5 B の未改善の全てに段が付く。FH は原因不明とする（改善・方式の差の発生は基準にしない）", "G6 今回限りの優先と訂正: T2 の巡 1・2 で、支援側の重みと評価側の重点が同じ項目になり、巡 2 は訂正した側になる。次の有効案の後は両方とも消える（続く表明がない時）", "G7 T4 で、無効な提案の試行は no_valid_proposal になり、今回限りの優先が次の試行まで続く",
                 "G8 調整過程の候補（K1〜K7）が巡 1 以降の全ての発話に付き、T2 の言及・代替・訂正・再要求・任意の改善つきの受容が候補に出る。語の規則の結果で、人手の符号化ではない", "G9 人工の対照が全て期待どおり"],
    "not_claimed": "人工的に固定した抽出と台本の反応、模擬の FH による統合確認。方式の優劣・改善の頻度・実 LLM の挙動は主張しない"}


# ------------------------------------------------------------------------------------ 対話
def fh_mock(sc, plan):
    pl = {int(k): v for k, v in (plan or {}).items()}

    def f(body, a):
        n = len(body["proposals"]) + 1
        if pl.get(n) == "invalid":
            return {"text": json.dumps({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "NO_SUCH_SLOT"}], "reason": "模擬"}, ensure_ascii=False)}
        free = body["operations"]["types"]["bench"]["free_slots"]
        st = _layout_state(sc, body)
        for i in range(len(free)):
            op = {"op": "add_object", "type": "bench", "slot": free[(7 * n + 5 * i) % len(free)]}
            if FO.validate_fh_ops(sc, st, [op])["ok"]:
                return {"text": json.dumps({"status": "proposed", "ops": [op], "reason": "模擬"}, ensure_ascii=False)}
        return {"text": json.dumps({"status": "no_change", "ops": [], "reason": "模擬"}, ensure_ascii=False)}
    return f


def _layout_state(sc, body):
    """要求本文の公開の配置（物体・領域の形）から配置を作る（模擬の FH が公開の入力だけを使うため）。"""
    j = sc.initial_state().to_json()
    j["objects"] = [dict({k: o.get(k) for k in ("id", "type", "x", "z", "yaw_deg", "slot")}) for o in body["objects"]]
    cur = {r["id"]: r["current_variant"] for r in body["regions"]}
    st = SW.State.from_json(j)
    for rid, v in cur.items():
        if v is not None and st.regions[rid].get("variant") != v:
            r = FO.P13.apply13(sc, st, [{"op": "set_region_variant", "id": rid, "variant": v}], check_geometry=False)
            st = r["state"] if r["ok"] else st
    return st


def run_one(args):
    name, d, script, methods, plan, root = args
    rd = Path(root) / name
    keep = []
    tdir = rd / "tables"

    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        by = {c["cand_id"]: c for c in cands}
        items = {p: sorted(cx["pms"][p].get("weights") or {}) for p in PERSONS}
        rows = {x["cand_id"]: [int(x["geom"] > 0), x["unmet_total"], round(x["total"], 9), x["n_edits"], x["rank"]] + [round(x["per_person"][p]["U"], 9) for p in PERSONS] + [[round(x["per_person"][p]["s"].get(i, 0.0), 6) for i in items[p]] for p in PERSONS] for x in r["rows"]}
        tdir.mkdir(parents=True, exist_ok=True)
        with lzma.open(tdir / f"{cx['next_id']}.json.xz", "wt", encoding="utf-8", preset=1) as f:
            json.dump({"items": items, "weights": {p: cx["pms"][p].get("weights") for p in PERSONS}, "rows": rows, "chosen": r["chosen"], "phys": {c: by[c]["physical_key"] for c in rows}}, f, ensure_ascii=False)
        return None
    tm = FC.textmap()
    for sc_ in SCRIPTS_T.values():
        for ts in sc_.values():
            for t in ts:
                if t.get("text"):
                    tm[t["text"]] = t["evidence"]
    S = SM.Sim22(rd, {"plan": [[d, methods]], "support": "real", "run_id": SM.FAKE + "trace-" + name}, SCRIPTS_T[script], tm, make_support=lambda s, dd, m: EN.support21(s.E, keep=keep, row_hook=hook, modes=("B",)))          # 実施候補と同じく、B の対話では B の採点だけを行う（A・E の比較は v19 の統制比較）
    S.fh_mock = lambda: fh_mock(S.E["sc"], plan)
    t0 = time.time()
    r = S.run()
    return name, {"campaign": {k: r[k] for k in ("dialogues", "halted", "not_started", "totals")}, "sec": round(time.time() - t0, 1), "support_sec": [k["sec"] for k in keep]}


# ------------------------------------------------------------------------------------ 参照候補集合（公開情報だけの規則）
CHUNK = 4000


def enum_worker(args):
    """基準案ごとの列挙（1 つのプロセスで）。候補の配置は、測定を分割して並列にするために一時領域へ置く。"""
    key, cs, base_json, base_id, named, path = args
    E = EN.env21(cs)
    cands, _, meta = EN.enumerate21(E, None if base_id == "P000" else base_json, base_id, named)
    parts = []
    for i in range(0, len(cands), CHUNK):
        q = f"{path}.{i // CHUNK}.pkl"
        with open(q, "wb") as f:
            pickle.dump([CF.strip_variants(c["state"]) for c in cands[i:i + CHUNK]], f, protocol=4)
        parts.append(q)
    return key, {"n": meta["n"], "set_hash": meta["set_hash"], "truncated": meta["truncated"], "sec": meta["sec"], "ids": [c["cand_id"] for c in cands], "physical": [c["physical_key"] for c in cands], "parts": parts}


def measure_worker(args):
    key, cs, i, q, items = args
    Mz = EN.env21(cs)["measurer"]
    with open(q, "rb") as f:
        sts = pickle.load(f)
    Mz.cache = False                                                       # 候補ごとに 1 回だけ測る（全候補の値を覚えない）
    return key, i, {f"{it}|{sc_ or ''}": [Mz.value(s, it, sc_) for s in sts] for it, sc_ in items}


def reference_sets(jobs, procs, tmp):
    """jobs: [(鍵, 候補集合の名前, 基準案の配置, 基準案の ID, 名指し, [(項目, 範囲)])]。列挙は基準案ごと、測定は候補の分割ごとに並列に行う。"""
    from multiprocessing import Pool
    Path(tmp).mkdir(parents=True, exist_ok=True)
    items = {j[0]: j[5] for j in jobs}
    csn = {j[0]: j[1] for j in jobs}
    out = {}
    with Pool(procs) as pool:
        it = pool.imap_unordered(enum_worker, [(k, cs, b_, bid, nm, str(Path(tmp) / f"ref{n}")) for n, (k, cs, b_, bid, nm, _) in enumerate(jobs)], chunksize=1)
        pend = []
        for k, r in it:
            out[k] = dict(r, values={f"{i_}|{s_ or ''}": [None] * len(r["parts"]) for i_, s_ in items[k]})
            pend += [pool.apply_async(measure_worker, ((k, csn[k], n, q, items[k]),)) for n, q in enumerate(r["parts"])]
        for x in pend:
            k, n, vals = x.get()
            for z, v in vals.items():
                out[k]["values"][z][n] = v
    for r in out.values():
        r["values"] = {z: [w for part in v for w in part] for z, v in r["values"].items()}
        for q in r.pop("parts"):
            os.unlink(q)
    return out


def stage_of(name, nid, person, pt, st, ref, root):
    """B の未改善の段。採点表（方式 B）と支援の記録から切り分ける（評価の入力にはしない）。"""
    tr = st["support_trace"].get(nid) or {}
    i = PERSONS.index(person)
    item = pt["focus"]["item"]
    basis = pt["focus"]["basis"] or []
    ip = {}
    for uid in basis:
        raw = (st["iprime"].get(uid) or {}).get("raw")
        ip[uid] = [((e.get("comparison") or {}).get("preferred") or e.get("item")) for e in (json.loads(raw)["evidence"] if raw else [])]
    if not any(item in v for v in ip.values()):
        return {"stage": "取得・解釈", "why": "重点の根拠の発話から、その項目の優先・希望が抽出されていない", "extracted": ip}
    w = ((tr.get("weights") or {}).get("B") or {}).get(person) or {}
    ex = [r for r in (tr.get("records_export") or {}).get(person) or [] if set(basis) & set((r.get("utterance_ids") or []) + [r.get("utterance_id")])]
    if item not in w:
        return {"stage": "記録", "why": "人物別記録・重みに重点の項目がない", "n_records_from_basis": len(ex)}
    if len(w) > 1 and max(w.values()) > min(w.values()) + 1e-9 and max(w, key=w.get) != item or (len(w) > 1 and max(w.values()) <= min(w.values()) + 1e-9):
        eff = ((tr.get("effective_this_turn") or {}).get(person) or {}).get("used_in_selection") or {}
        return {"stage": "有効期間・打ち消し", "why": "重みで重点の項目が最も大きくない", "weights": w, "conflicts": [c.get("kind") for c in eff.get("situational_conflicts") or []]}
    tab = json.load(lzma.open(Path(root) / name / "tables" / f"{nid}.json.xz", "rt", encoding="utf-8"))
    rows, ch = tab["rows"], tab["chosen"]
    fz = pt["focus"]
    vals = dict(zip(ref["ids"], ref["values"][f"{fz['item']}|{fz['scope'] or ''}"]))
    pb = E19.progress19(pt["value_base"], fz)
    imp = [c for c in rows if vals.get(c) is not None and E19.progress19(vals[c], fz) > pb + 1e-9 and rows[c][0] == 0]
    base = {"weights": w, "n_improving_rows": len(imp), "chosen_rank": rows[ch][4]}
    if not imp:
        return dict(base, stage="候補不足", why="B が調べた候補に、幾何を満たす改善候補がない")
    best = min(imp, key=lambda c: rows[c][4])
    rb, rc = rows[best], rows[ch]
    its = tab["items"][person]
    sb, sc_ = dict(zip(its, rb[7 + i])), dict(zip(its, rc[7 + i]))
    no_loss = [c for c in imp if rows[c][5 + i] >= rc[5 + i] - 1e-12]
    keep_other = [c for c in imp if all(dict(zip(its, rows[c][7 + i]))[q] >= sc_[q] - 1e-9 for q in its if q != item)]
    base.update(best_improving={"rank": rb[4], "unmet": rb[1], "total": rb[2], "n_edits": rb[3], "U": rb[5 + i], "s": sb}, chosen={"unmet": rc[1], "total": rc[2], "n_edits": rc[3], "U": rc[5 + i], "s": sc_}, n_improving_with_own_utility_not_lower=len(no_loss), n_improving_keeping_own_other_items=len(keep_other))
    if rb[1] > rc[1]:
        return dict(base, stage="未達数", why="最上位の改善候補は、選ばれた案より未達の達成条件が多い")
    if rb[5 + i] < rc[5 + i] - 1e-12:
        g = sb.get(item, 0) - sc_.get(item, 0)
        rest = sum(v for q, v in w.items() if q != item)
        loss = sum(w[q] / rest * (sc_[q] - sb[q]) for q in its if q != item) if rest > 0 else 0.0
        return dict(base, stage="満足度の幅と重み", why="最上位の改善候補では、重点の満足度の増分より、本人の他の項目の損失（重みつき）が大きい", focus_gain_s=round(g, 6), other_loss_s=round(loss, 6), weight_now=round(w[item], 6), weight_needed=round(loss / (g + loss), 6) if g + loss > 0 else None,
                    edit_limit_note="1 案 2 操作の範囲で、本人の他の項目を下げずに重点を改善する候補が " + (f"{len(keep_other)} 件ある" if keep_other else "ない"))
    if abs(rb[2] - rc[2]) < 1e-12:
        return dict(base, stage="同点規則", why="総合値が同じ")
    if rb[3] > rc[3] and rb[2] - rc[2] <= 1e-4 * (rb[3] - rc[3]) + 1e-9:
        return dict(base, stage="編集数の罰", why="差が編集数の罰の範囲")
    return dict(base, stage="人物間の集約", why="本人の効用は選ばれた案以上だが、集約後の総合値が劣る")


def process_rows(st, method, wish_rows):
    """調整過程の候補（K1〜K7。語の規則と記録だけ。人手の符号化の前段）。"""
    texts = {u["utterance_id"]: u for u in st["utterances"]}
    out = []
    for r in DLG.coord_candidates({"utterances": st["utterances"]}):
        u = texts[r["utterance_id"]]
        t, k = u["text"], r["round"]
        own_before = {w["item"] for x in st["utterances"] if x["person"] == u["person"] and x.get("text") and x["round"] < k for w in FC.E21.E20.E18.wishes_of(EV22.drop_mentions22(x["text"])[0])}
        now = {w["item"] for w in FC.E21.E20.E18.wishes_of(EV22.drop_mentions22(t)[0])}
        nxt = next((a for a in st["attempt_log"] if EV22.rn(a["round"]) >= k and a["valid"]), None)
        rec = None
        if method == "B":
            tr = next((st["support_trace"][a["proposal_id"]] for a in st["attempt_log"] if EV22.rn(a["round"]) == k and a["proposal_id"] in st["support_trace"]), None)
            rec = None if tr is None else {"records": sum(1 for q in PERSONS for x in (tr.get("records_export") or {}).get(q) or [] if u["utterance_id"] in ((x.get("utterance_ids") or []) + [x.get("utterance_id")])),
                                           "this_turn_items": sum(1 for x in (tr.get("this_turn_timeline21") or {}).get("stated") or [] if x.get("utterance_id") == u["utterance_id"])}
        out.append({"utterance_id": r["utterance_id"], "person": r["person"], "round": k, "K1_mention": r["K1_candidate"], "mention_clause": bool(EV22.drop_mentions22(t)[1]), "K2_incorporate": r["K2_candidate"], "K3_concession_or_alternative": r["K3_candidate"],
                    "correction": bool(EV22.RX_CORRECT22.search(t)), "re_request": bool(now & own_before) and u.get("reaction_choice") in ("request_change", "conditional_accept", "hold"), "optional_wish_with_accept": bool(A21.optional_wishes21(t)) and u.get("reaction_choice") == "accept",
                    "K4_records": "該当なし（FH）" if method == "FH" else rec, "K5_change_at_next_valid": [x for x in wish_rows if x["utterance_id"] == r["utterance_id"]] if nxt else [], "next_valid": nxt["proposal_id"] if nxt else None,
                    "K6_reaction": {"choice": u.get("reaction_choice"), "to": u.get("reaction_to")}})
    return out


# ------------------------------------------------------------------------------------ 人工の対照
def unit_controls():
    """区分・既充足の条件・言及の除外の対照（人工の値。測定器は使わない）。"""
    U = lambda t, r=0, p="X": {"utterance_id": f"round{r}-{p}", "person": p, "round": r, "text": t}  # noqa: E731
    P_ = "今後も中央の芝生より屋根の下の席を優先してほしいです。"
    base_u = [U("中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。" + P_)]
    meas = lambda tab: (lambda s, it, sc_: tab.get((s, it), 0.0))  # noqa: E731
    ref = lambda vs, tr=False: {"values": lambda it, sc_: vs, "physical": [str(i) for i in range(len(vs))], "truncated": tr}  # noqa: E731
    pr = lambda v, c="proposed": {"class": c, "valid": v, "state": "N" if v else None}  # noqa: E731
    fk = EV22.focus22(base_u, "X", 0, [])
    pt = lambda fp, tab, prop, r: EV22.person_time22(meas(tab), fp, "B", prop, r)["cls"]  # noqa: E731
    got = {
        "focus_unknown": pt(EV22.focus22([U("中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。")], "X", 0, []), {}, pr(True), ref([0, 3])), "no_public_wish": pt(EV22.focus22([U("そうですね。")], "X", 0, []), {}, pr(True), ref([0, 3])),
        "unmeasurable": pt(fk, {("B", "covered_seats"): None}, pr(True), ref([0, 3])), "maintain_type": pt(EV22.focus22([U("屋根の下の席は今のままにしてほしいです。中央の芝生もほしいです。今後も中央の芝生より屋根の下の席を優先してほしいです。")], "X", 0, []), {}, pr(True), ref([0, 3])),
        "no_improving_candidate": pt(fk, {}, pr(True), ref([0, 0])), "search_truncated": pt(fk, {}, pr(True), ref([0, 0], True)), "no_valid_proposal": pt(fk, {}, pr(False, "invalid_content"), ref([0, 3])), "technical_failure": pt(fk, {}, pr(False, "technical_failure"), ref([0, 3])),
        "improved": pt(fk, {("N", "covered_seats"): 3.0}, pr(True), ref([0, 3])), "unchanged": pt(fk, {}, pr(True), ref([0, 3])), "worsened": pt(fk, {("B", "covered_seats"): 3.0}, pr(True), ref([0, 6])), "unmeasurable_next": pt(fk, {("N", "covered_seats"): None}, pr(True), ref([0, 3])),
        "improved_outside_reference": pt(fk, {("N", "covered_seats"): 3.0}, pr(True), ref([0, 0]))}
    y = [U("席は少なくとも3席はほしいです。", 0, "Y")]
    fps = {"X": fk, "Y": EV22.focus22(y, "Y", 0, [])}
    oc = lambda b, n: EV22.others22(meas({("B", "seats"): b, ("N", "seats"): n}), fps, "X", "B", "N", 0)  # noqa: E731
    cond = {"kept": oc(3.0, 6.0), "lost": oc(3.0, 0.0), "unmeasurable": oc(3.0, None), "none_when_not_met_at_base": oc(0.0, 3.0)}
    exp_c = {"kept": ["kept"], "lost": ["lost"], "unmeasurable": ["unmeasurable"], "none_when_not_met_at_base": []}
    m = EV22.focus22([U("座れる場所を増やしてほしいです。", 0, "Y"), U("Xさんの屋根の下の席の希望もわかるので、座れる場所は東側に寄せてもよいです。", 1, "Y")], "Y", 1, [])
    return {"classes": {k: {"got": v, "ok": v == k} for k, v in got.items()}, "conditions": {k: {"got": [x["result"] for x in v["satisfied_explicit_conditions"]], "status": v["conditions_status"], "ok": [x["result"] for x in v["satisfied_explicit_conditions"]] == exp_c[k]} for k, v in cond.items()},
            "wish_toward_is_not_achievement": cond["none_when_not_met_at_base"]["wishes"][0]["result"] == "toward", "mention_not_own_wish": {"items": sorted({w["item"] for w in m["wishes"]}), "ok": "covered_seats" not in {w["item"] for w in m["wishes"]}}}


def cmd_trace(a):
    from multiprocessing import Pool
    M.conditions("V22-6_trace", COND)
    with M.Unit("V22-6_trace", files=FILES_T, impl_files=IMPL_T, implemented="evaluate22（必要条件なしの区分・公開情報だけの参照候補集合・他者への影響）と、実施用の処理での追跡") as u:
        c, crit, out = COND["criteria"], {}, {}
        if TMPT.exists():
            shutil.rmtree(TMPT)
        RF.build_reference()
        t0 = time.time()
        with Pool(min(4, a.procs)) as pool:
            res = dict(pool.imap_unordered(run_one, [r + (str(TMPT),) for r in RUNS], chunksize=1))
        out["run_sec"] = round(time.time() - t0, 1)
        E = EN.env21("CS2")
        Mz = E["measurer"]
        cache = {}

        def meas(state, item, scope):
            return None if state is None else Mz.value(CF.strip_variants(state), item, scope)
        # 試行の一覧と、必要な参照候補集合
        plan, need = [], {}
        for name, d, script, methods, _ in RUNS:
            for m in methods:
                s = SM.state_of(TMPT / name, d, m)
                for k, at in enumerate(s["attempt_log"]):
                    k = EV22.rn(at["round"])
                    props = {p["proposal_id"]: p for p in s["proposals"]}
                    base_state = E["st0"] if at["base"] == "P000" else props[at["base"]]["state"]
                    alog = [x for x in s["attempt_log"] if EV22.rn(x["round"]) < k]
                    fps = {p: EV22.focus22(s["utterances"], p, k, alog) for p in PERSONS}
                    named = EV22.named_public22(s["utterances"], at["base"], base_state, k)
                    key = f"{state_key(SW.State.from_json(base_state))}|{','.join(named)}"
                    items = {(fp["item"], fp.get("scope")) for fp in fps.values() if fp.get("item")}
                    n = need.setdefault(key, [base_state, at["base"], named, set()])
                    n[3] |= items
                    plan.append((name, d, m, k, at, fps, named, key))
        # 名指しの対照（既存のベンチがある基準案。候補が少ない CS0 の公開環境で、名指しあり・なしを比べる）
        E0 = EN.env21("CS0")
        spb = FO.op_spec_for_fh(E0["sc"], E0["st0"])["types"]["bench"]["free_slots"]
        cbase = next(r_["state"] for sl in spb for r_ in [FO.validate_fh_ops(E0["sc"], SW.State.from_json(E0["st0"]), [{"op": "add_object", "type": "bench", "slot": sl}])] if r_["ok"]).to_json()
        bid = next(o["id"] for o in cbase["objects"] if o["type"] == "bench")
        ctrl_items = sorted({("seats", None), ("covered_seats", None), ("lawn_area", None)}, key=str)
        jobs = [(k, "CS2", v[0], v[1], v[2], sorted(v[3], key=str)) for k, v in need.items()] + [("CTRL|none", "CS0", cbase, "P001", [], ctrl_items), ("CTRL|named", "CS0", cbase, "P001", [bid], ctrl_items)]
        t0 = time.time()
        refs = reference_sets(jobs, min(8, a.procs + 2), TMPT / "ref")
        out["reference_sec"] = round(time.time() - t0, 1)
        out["reference_sets"] = {k: {q: r[q] for q in ("n", "set_hash", "truncated", "sec")} | {"n_physical": len(set(r["physical"])), "base": need[k][1], "named": need[k][2]} for k, r in refs.items() if not k.startswith("CTRL")}
        nc = {}
        for q in ("none", "named"):
            r = refs[f"CTRL|{q}"]
            nc[q] = {"n_rows": r["n"], "n_physical": len(set(r["physical"])), "improving": {}}
            for it, _s in ctrl_items:
                vb = E0["measurer"].value(CF.strip_variants(cbase), it, None)
                vals = EV22._dedupe(r["values"][f"{it}|"], r["physical"])
                nc[q]["improving"][it] = {"rows": sum(1 for v in r["values"][f"{it}|"] if v > vb + 1e-9), "layouts": sum(1 for v in vals if v > vb + 1e-9)}
        out["named_control"] = nc
        # 試行ごとの評価
        rows, attempts, chains, ref_detail, wish_rows = [], [], {}, {}, {}
        ref22 = V.load(RF.REF22)["groups"]
        for name, d, m, k, at, fps, named, key in plan:
            s = SM.state_of(TMPT / name, d, m)
            nid = at["proposal_id"]
            props = {p["proposal_id"]: p for p in s["proposals"]}
            base_state = E["st0"] if at["base"] == "P000" else props[at["base"]]["state"]
            prop = props.get(nid) or {}
            ref = refs[key]
            pack = {"values": lambda it, sc_, _r=ref: _r["values"][f"{it}|{sc_ or ''}"], "physical": ref["physical"], "truncated": bool(ref["truncated"])}
            proposal = {"class": at["class"], "valid": at["valid"], "state": prop.get("state")}
            tr = (s.get("support_trace") or {}).get(nid) or {}
            cid = prop.get("cand_id")
            evx = {"attempt": nid, "base": at["base"], "class": at["class"], "n_candidates": ref["n"], "set_hash": ref["set_hash"], "cand_ids_has_chosen": (cid in set(ref["ids"])) if cid else None, "chosen_cand_state_key": prop.get("state_key") if cid in set(ref["ids"]) else None}
            ch = FC.chain_checks(s, s["attempt_log"].index(at), evx, TMPT / name, m)
            chains[f"{name}|{m}|{nid}"] = ch
            nxt_rx = {r["person"]: r for r in A21.acceptance_rows21({"utterances": s["utterances"], "attempt_log": s["attempt_log"]}) if r["round"] == k + 1}
            pts = {}
            for p in PERSONS:
                pt = EV22.person_time22(meas, fps[p], base_state, proposal, pack)
                oth = EV22.others22(meas, fps, p, base_state, proposal["state"] if pt["presented"] else None, k)
                own = [dict({q: w[q] for q in ("utterance_id", "item", "scope", "direction", "validity")}, **{q: r_[q] for q in ("result", "value_base", "value_next")}) for w in EV22.public_wishes22(fps[p], k) for r_ in [EV22.wish_effect22(meas, base_state, proposal["state"] if pt["presented"] else None, w)]]
                wish_rows.setdefault(f"{name}|{m}", []).extend(dict(x, attempt=nid) for x in own)
                stg = None
                if pt["cls"] in ("unchanged", "worsened"):
                    stg = stage_of(name, nid, p, pt, s, ref, TMPT) if m == "B" else {"stage": "原因不明", "why": "FH は内部の記録がない（提案の理由は見ない）"}
                row = {"run": name, "dialogue": d, "method": m, "attempt": nid, "round": k, "base": at["base"], "person": p, "group": SM.SCENES[d.split("_")[0]][PERSONS.index(p)], **{q: pt.get(q) for q in ("cls", "reason", "focus_known", "measurable", "improve_type", "opportunity", "presented", "improved", "value_base", "value_next", "n_reference_layouts", "n_improving_layouts", "reading_unsettled", "required_conditions")},
                       "focus": {q: (pt.get("focus") or {}).get(q) for q in ("item", "scope", "direction", "validity", "category", "basis")}, "window": fps[p]["window21"], "stated_round": fps[p].get("stated_round21"), "reversals": [x["kind"] for x in fps[p]["reversal22"]["rows"] if x["live"]], "own_wishes": own,
                       "others_wishes": oth["wishes"], "others_satisfied_conditions": oth["satisfied_explicit_conditions"], "others_conditions_status": oth["conditions_status"], "next_reaction": (nxt_rx.get(p) or {}).get("class"), "next_optional_wish": bool((nxt_rx.get(p) or {}).get("optional_wishes_with_accept")), "stage": stg}
                rows.append(row)
                pts[p] = row["cls"]
                gi = str(row["group"])
                rr = A21.reference_eval21(type("Q", (), {"value": staticmethod(lambda st_, it, sc_: meas(st_, it, sc_))}), ref22[gi], base_state, proposal["state"]) if pt["presented"] else []
                ref_detail[f"{name}|{m}|{nid}|{p}"] = rr
                row["reference_results"] = {z: sum(1 for x in rr if x["result"] == z) for z in sorted({x["result"] for x in rr})}
            attempts.append({"run": name, "dialogue": d, "method": m, "attempt": nid, "round": k, "base": at["base"], "class": at["class"], "valid": at["valid"], "ops_text": prop.get("ops_text") or prop.get("public_changes"), "public_quantities": {q: v["value"] for q, v in (prop.get("public_quantities") or {}).items()},
                             "utterances": [{"utterance_id": x["utterance_id"], "person": x["person"], "text": x.get("text"), "reaction": x.get("reaction_choice"), "to": x.get("reaction_to")} for x in s["utterances"] if x["round"] == k],
                             "iprime": {x["utterance_id"]: [{q: e.get(q) for q in ("type", "item", "persistence", "change_marker")} | {"comparison": e.get("comparison")} for e in json.loads(s["iprime"][x["utterance_id"]]["raw"])["evidence"]] for x in s["utterances"] if x["round"] == k and (s["iprime"].get(x["utterance_id"]) or {}).get("raw")} if m == "B" else "該当なし（FH）",
                             "support": {"weights_B": (tr.get("weights") or {}).get("B"), "conditions_at_choice": (tr.get("conditions_at_choice") or {}).get("B"), "situational_applied": {p: bool((((tr.get("effective_this_turn") or {}).get(p) or {}).get("used_in_selection") or {}).get("situational_applied")) for p in PERSONS},
                                         "explored": {"n": (tr.get("candidates") or {}).get("n"), "set_hash": (tr.get("candidates") or {}).get("set_hash"), "named_ids": (tr.get("candidate_set") or {}).get("named_ids")}, "chosen": (tr.get("chosen") or {}).get("B")} if m == "B" else "該当なし（FH）",
                             "reference": {"key": key, "n": ref["n"], "set_hash": ref["set_hash"], "named_public": named}, "person_classes": pts, "chain_ok": all(ch.values())})
        out["attempts"], out["person_time"] = attempts, rows
        out["denominators"] = {"all": EV22.denominators22(rows), **{m: EV22.denominators22([r for r in rows if r["method"] == m]) for m in ("FH", "B")}}
        cd = [x for r in rows for x in r["others_satisfied_conditions"]]
        ow = [x for r in rows for x in r["others_wishes"]]
        out["others"] = {"wishes_by_result": {z: sum(1 for x in ow if x["result"] == z) for z in sorted({x["result"] for x in ow})}, "n_wishes": len(ow), "satisfied_conditions_by_result": {z: sum(1 for x in cd if x["result"] == z) for z in sorted({x["result"] for x in cd})}, "n_satisfied_conditions": len(cd),
                         "person_times_without_conditions": sum(1 for r in rows if not r["others_satisfied_conditions"])}
        term = {}
        for name, d, script, methods, _ in RUNS:
            for m in methods:
                s = SM.state_of(TMPT / name, d, m)
                tc = A21.termination_check21(s, PERSONS)
                sa = A21.sufficiency_acceptance21(None, [], s, PERSONS)
                term[f"{name}|{m}"] = {"terminated": s["terminated"]["reason"], "consistent": tc["consistent"], "acceptance": {p: sa[p]["acceptance_class"] for p in PERSONS}, "condition_class": {p: sa[p]["class"] for p in PERSONS}, "n_attempts": len(s["attempt_log"])}
        out["termination"] = term
        out["runs"] = {n: dict(r, records={k: v for k, v in SM.summarize(TMPT / n).items() if k in ("n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_matches_closed", "http_matches_reserved", "all_scans_ok", "halted", "by_role_sent")}) for n, r in res.items()}
        out["process"] = {f"{name}|{m}": process_rows(SM.state_of(TMPT / name, d, m), m, [x for x in wish_rows.get(f"{name}|{m}", [])]) for name, d, _, methods, _ in RUNS for m in methods}
        out["unit_controls"] = unit_controls()
        # 基準
        crit[c[0]] = all(r["campaign"]["halted"] is None and not r["campaign"]["not_started"] for r in res.values()) and all(t["terminated"] == "all_explicit_accept" and t["consistent"] for t in term.values()) and all(x["records"]["n_sent"] == x["records"]["n_http"] == x["records"]["n_responses_saved"] == x["records"]["n_ledger_rows"] and x["records"]["all_scans_ok"] for x in out["runs"].values())
        need11 = {f"c{i}" for i in range(1, 12)}
        fh_ok = True
        for name, d, _, methods, _ in RUNS:
            s = SM.state_of(TMPT / name, d, "FH")
            fin = [r for r in SM.rows(TMPT / name / "final_bodies/final_log.jsonl") if r["role"] == "FH"]
            fh_ok &= not s["iprime"] and not s["support_trace"] and bool(fin) and all(not r["scan"]["eval_marker_hits"] and not r["scan"]["marker_hits"] for r in fin)
        out["fh_has_no_support_records"] = fh_ok
        crit[c[1]] = all(all(v.values()) and (need11 <= set(v) if "|B|" in k else v.get("no_iprime_support_weights")) for k, v in chains.items()) and fh_ok
        out["chain_not_ok"] = {k: [q for q, v in x.items() if not v] for k, x in chains.items() if not all(x.values())}
        dn = out["denominators"]["all"]
        crit[c[2]] = len(rows) == 2 * len(plan) and all(r["cls"] in EV22.CLASSES22 for r in rows) and sum(dn["by_class"].values()) == dn["all"] and dn["improved"] == dn["by_class"].get("improved", 0) and dn["valid_proposal_presented"] == sum(dn["by_class"].get(z, 0) for z in ("improved", "unchanged", "worsened", "unmeasurable_next")) and all(
            r["required_conditions"].startswith("対象なし") for r in rows) and all((not r["others_satisfied_conditions"]) == r["others_conditions_status"].startswith("対象なし") for r in rows) and all(v == "no_conditions" for t in term.values() for v in t["condition_class"].values())
        by_base = {}
        for x in attempts:
            by_base.setdefault((x["reference"]["key"]), set()).add((x["reference"]["set_hash"], x["reference"]["n"]))
        fhb = {}
        for x in attempts:
            if x["base"] == "P000":
                fhb.setdefault(x["method"], set()).add(x["reference"]["set_hash"])
        out["reference_same_for_same_base"] = {"FH_P000": sorted(fhb.get("FH", [])), "B_P000": sorted(fhb.get("B", [])), "B_explored_matches_reference": sum(1 for x in attempts if x["method"] == "B" and x["support"]["explored"]["set_hash"] == x["reference"]["set_hash"]), "n_B_attempts": sum(1 for x in attempts if x["method"] == "B")}
        crit[c[3]] = all(len(v) == 1 for v in by_base.values()) and fhb["FH"] == fhb["B"] and nc["none"]["n_physical"] == nc["named"]["n_physical"] and all(nc["none"]["improving"][it]["layouts"] == nc["named"]["improving"][it]["layouts"] for it in nc["none"]["improving"])
        un = [r for r in rows if r["cls"] in ("unchanged", "worsened")]
        out["stages"] = {m: {z: sum(1 for r in un if r["method"] == m and r["stage"]["stage"] == z) for z in STAGES if any(r["method"] == m and r["stage"]["stage"] == z for r in un)} for m in ("B", "FH")}
        crit[c[4]] = all(r["stage"] and r["stage"]["stage"] in STAGES for r in un) and all(r["stage"]["stage"] == "原因不明" for r in un if r["method"] == "FH")
        g = lambda m, k, p: next(r for r in rows if r["run"] == "T2_1x3_adjust" and r["method"] == m and r["round"] == k and r["person"] == p)  # noqa: E731
        w = {x["round"]: x["support"]["weights_B"]["X"] for x in attempts if x["run"] == "T2_1x3_adjust" and x["method"] == "B"}
        out["T2_priority"] = {"support_weights_X": w, "evaluator_focus_X": {k: g("B", k, "X")["focus"]["item"] for k in w}, "reversals_X": {k: g("B", k, "X")["reversals"] for k in w}}
        crit[c[5]] = max(w[1], key=w[1].get) == g("B", 1, "X")["focus"]["item"] == "covered_seats" and max(w[2], key=w[2].get) == g("B", 2, "X")["focus"]["item"] == "lawn_area" and g("B", 0, "X")["focus"]["item"] is None
        t4 = [r for r in rows if r["run"] == "T4_1x3_nolayout_FH" and r["person"] == "X"]
        out["T4"] = [{q: r[q] for q in ("round", "cls", "window")} | {"focus": r["focus"]["item"]} for r in t4]
        crit[c[6]] = next(r for r in t4 if r["round"] == 1)["cls"] == "no_valid_proposal" and next(r for r in t4 if r["round"] == 2)["focus"]["item"] == "covered_seats"
        pr2 = {x["utterance_id"]: x for x in out["process"]["T2_1x3_adjust|B"]}
        crit[c[7]] = all(len(v) == sum(1 for x in SM.state_of(TMPT / k.split("|")[0], next(r[1] for r in RUNS if r[0] == k.split("|")[0]), k.split("|")[1])["utterances"] if x["round"] > 0 and x.get("text")) for k, v in out["process"].items()) and pr2["round1-Y"]["K1_mention"] and pr2["round1-Y"]["K3_concession_or_alternative"] and pr2["round2-X"]["correction"] and pr2["round2-Y"]["re_request"] and pr2["round3-X"]["optional_wish_with_accept"]
        uc = out["unit_controls"]
        crit[c[8]] = all(v["ok"] for v in uc["classes"].values()) and all(v["ok"] for v in uc["conditions"].values()) and uc["mention_not_own_wish"]["ok"] and uc["wish_toward_is_not_achievement"]
        # 図（代表例。同じ縮尺）と記録
        figs = []
        for name, d, m in (("T1_1x3_persist", "N1x3_T1", "B"), ("T1_1x3_persist", "N1x3_T1", "FH"), ("T2_1x3_adjust", "N1x3_T2", "B"), ("T2_1x3_adjust", "N1x3_T2", "FH")):
            s = SM.state_of(TMPT / name, d, m)
            for p in s["proposals"]:
                img = p.get("image") or {}
                if img.get("path"):
                    dst = M.RUN22 / "figures" / "v6" / f"{name}_{m}_{p['proposal_id']}.png"
                    if u.__class__.__name__ == "Unit" and u.__class__ is M.B.Unit:
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        if not dst.exists():
                            shutil.copyfile(TMPT / name / img["path"], dst)
                    figs.append({"path": f"figures/v6/{dst.name}", "sha16": img["sha256"][:16], "size": [img.get("width_px"), img.get("height_px")]})
        out["figures"] = figs
        u.criteria = crit
        u.save_eval("v6/v6_reference_items.json", M.head("V22-6_trace", "evaluator_reference_items_per_attempt", FILES_T, rows=ref_detail))
        u.save("v6/v6_trace.json", M.head("V22-6_trace", "trace_without_required_conditions", FILES_T, criteria=crit, **out))
        u.findings = [f"人物・時点 {dn['all']} → 重点判明 {dn['focus_known']} → 改善候補あり {dn['opportunity']} → 有効案 {dn['valid_proposal_presented']} → 改善 {dn['improved']}", f"B の未改善の段 {out['stages']['B']}"]
        u.unverified = ["実 LLM の発話・抽出・FH の提案での挙動", "人手の符号化"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("run_sec", "reference_sec", "denominators", "others", "stages", "termination", "named_control", "reference_same_for_same_base", "T2_priority", "T4", "chain_not_ok")}, ensure_ascii=False, default=str)[:7000])


COMMANDS = {"trace": cmd_trace}
