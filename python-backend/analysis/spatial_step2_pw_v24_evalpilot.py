"""pw-dev-v24【2】②・【7】: 独立評価の本体（無送信の通しと予備実験に同じ関数を使う）と、予備実験の評価の単位（V24-8）。研究 API を使わない。v23 の版から写した。

v23 からの差: ①基準案は試行の記録から求め直し、候補は物理配置で対応づける（候補 ID は使わない。match24） ②c6・c7（調べた候補・適用）は、選ばれた案の写しでなく、独立の照合の結果で決める ③照合できない時は『照合不能』とし、候補不足と読まない
④優先だけの撤回の未確定の印を出す（evaluate24） ⑤保存物の走査は savedscan24（全ファイル） ⑥対応の索引に、本人役の生の応答・不採用の応答の文を入れない


評価は、保存した状態（公開発話・試行の記録・配置）と、公開発話だけから作る参照候補集合で行う。支援側の記録（B の採点表・人物別記録）は、B の未改善の理由と K4 の確認だけに使う。FH の内部の理由は推測しない。
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_dlg as DLG  # noqa: E402  読むだけ（K1〜K3 の候補の規則）
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ（参照候補集合・段の切り分け）
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402
from plaza_backend.consensus_w24 import evaluate24 as EV  # noqa: E402
from plaza_backend.consensus_w24 import match24 as MT  # noqa: E402
from plaza_backend.consensus_w23 import link23 as LK  # noqa: E402

V, PERSONS, EN, CF, FC = M.V, SM.PERSONS, SM.EN, TR.CF, TR.FC
MAX_EDITS = 2
REF22 = M.OUT22 / "protocol/evaluator_only/eval_reference_v22.json"


def k4_records(st, uid, k):
    """B の発話が人物別記録・今回限りの一覧に入った件数（内容は state の support_trace にある）。"""
    tr = next((st["support_trace"][a["proposal_id"]] for a in st["attempt_log"] if LK.rn(a["round"]) == k and a["proposal_id"] in st["support_trace"]), None)
    return None if tr is None else {"records": sum(1 for q in PERSONS for x in (tr.get("records_export") or {}).get(q) or [] if uid in ((x.get("utterance_ids") or []) + [x.get("utterance_id")])),
                                    "this_turn_items": sum(1 for x in (tr.get("this_turn_timeline21") or {}).get("stated") or [] if x.get("utterance_id") == uid), "attempt": next(a["proposal_id"] for a in st["attempt_log"] if LK.rn(a["round"]) == k)}


def reference_items(fps, k, method):
    """参照側で測る項目と範囲。重点の項目と、方式 B では採点の照合のために、公開の希望の全項目（どちらも公開発話からの読み）。"""
    q = {(fp["item"], fp.get("scope")) for fp in fps.values() if fp.get("item")}
    return q | ({(w["item"], w.get("scope")) for fp in fps.values() for w in EV.wishes23(fp, k)} if method == "B" else set())


def evaluate_run(run_dir, plan, procs, tmp, persons_groups):
    """plan: [(対話, [方式, …])]。戻り値: (結果, 参照項目の詳細（評価側だけに保存する）)。"""
    run_dir, t0 = Path(run_dir), time.time()
    E = EN.env21("CS2")
    Mz, cache = E["measurer"], {}

    def meas(state, item, scope):
        if state is None:
            return None
        k = (state_key(SW.State.from_json(state)), item, scope)
        if k not in cache:
            cache[k] = Mz.value(CF.strip_variants(state), item, scope)
        return cache[k]
    sts = {(d, m): SM.state_of(run_dir, d, m) for d, ms in plan for m in ms if (run_dir / "states" / f"{d}_{m}_state.json").exists()}
    todo, need = [], {}
    for (d, m), s in sts.items():
        props = {p["proposal_id"]: p for p in s["proposals"]}
        for at in s["attempt_log"]:
            k, i = LK.rn(at["round"]), s["attempt_log"].index(at)
            eb = MT.expected_base24(s, i)                                  # 基準案は、記録の欄でなく、前の試行の有効・配置から求め直す
            base = E["st0"] if eb == "P000" else props[eb]["state"]
            fps = {p: EV.focus23(s["utterances"], p, k, [x for x in s["attempt_log"] if LK.rn(x["round"]) < k]) for p in PERSONS}
            named = EV22.named_public22(s["utterances"], eb, base, k)
            key = f"{state_key(SW.State.from_json(base))}|{','.join(named)}"
            n = need.setdefault(key, [base, eb, named, set()])
            n[3] |= reference_items(fps, k, m)
            todo.append((d, m, k, at, fps, named, key, base, eb, i))
    refs = TR.reference_sets([(k, "CS2", v[0], v[1], v[2], sorted(v[3], key=str)) for k, v in need.items()], procs, tmp) if need else {}
    out = {"reference_sec": round(time.time() - t0, 1), "reference_sets": {k: {q: r[q] for q in ("n", "set_hash", "truncated")} | {"n_physical": len(set(r["physical"])), "base": need[k][1], "named": need[k][2]} for k, r in refs.items()}}
    links = {x: LK.link_utterances23(s) for x, s in sts.items()}
    items22 = V.load(REF22)["groups"]
    rows, atts, detail = [], [], {}
    for d, m, k, at, fps, named, key, base, eb, i in todo:
        s, nid = sts[(d, m)], at["proposal_id"]
        ref = dict(refs[key], base=need[key][1], named=need[key][2], base_physical=MT.physical24(need[key][0]))
        tab = SM.load_table(run_dir, nid) if m == "B" else None
        mt = MT.match_attempt24(s, i, ref, tab, E["sc"], E["st0"], PERSONS, m)
        same = MT.remap_reference24(ref, tab) if mt["candidates"]["status"] == MT.OK else None                 # 物理配置で対応づけた時だけ、採点表と結ぶ
        name = f"{d}|{m}"
        prop = next((p for p in s["proposals"] if p["proposal_id"] == nid), {})
        pack = {"values": lambda it, sc_, _r=ref: _r["values"][f"{it}|{sc_ or ''}"], "physical": ref["physical"], "truncated": bool(ref["truncated"])}
        proposal = {"class": at["class"], "valid": at["valid"], "state": prop.get("state")}
        ch = FC.chain_checks(s, i, {"attempt": nid, "base": eb, "class": at["class"], "n_candidates": None, "set_hash": None, "cand_ids_has_chosen": None, "chosen_cand_state_key": None}, run_dir, m)
        flag = lambda st_: True if st_ in (MT.OK, MT.NA) else False if st_ == MT.NG else None  # noqa: E731  None は『照合できない』（合格にも不合格にもしない）
        if m == "B":
            cs_ = ((s.get("support_trace") or {}).get(nid) or {}).get("candidate_set") or {}
            ok6 = flag(mt["candidates"]["status"])
            ch["c6"] = (ok6 and cs_.get("cs") == "CS2" and cs_.get("base_id") == eb and mt["named"]["status"] == MT.OK and mt["scoring"]["status"] != MT.NG if ok6 else ok6) if at["class"] in ("proposed", "no_change") else True
        ch["c7"] = flag(mt["applied"]["status"]) if at["class"] in ("proposed", "no_change") else mt["applied"]["status"] == MT.NA
        ch["c12_base"] = flag(mt["base"]["status"])
        for p in PERSONS:
            pt = EV.person_time23(meas, fps, p, base, proposal, pack, k)
            nr = LK.next_reaction23(s, links[(d, m)]["history"], nid, p)
            row = dict({"dialogue": name, "method": m, "attempt": nid, "round": k, "base": eb, "person": p, "group": persons_groups[d][PERSONS.index(p)], "attempt_class": at["class"], "focus_category": fps[p].get("category"), "priority_withdrawals24": [{q_: x.get(q_) for q_ in ("utterance_id", "status", "affects", "kept")} for x in fps[p]["priority_withdrawals24"]], "priority_withdrawal_unresolved24": fps[p]["priority_withdrawal_unresolved24"], "window": fps[p].get("window21"), "stated_round": fps[p].get("stated_round21"), "reversals": [x["kind"] for x in fps[p]["reversal22"]["rows"] if x["live"]],
                        "reference_set_hash": ref["set_hash"], "max_edits": MAX_EDITS, "next_reaction": nr}, **{q: v for q, v in pt.items() if q not in ("direction",)})
            if m == "B" and pt["cls"] in ("unchanged", "worsened") and same is None:
                row["first_stage_v22"] = {"stage": "照合不能", "why": f"参照候補集合と採点表を対応づけられない（{mt['candidates']['status']}）。候補不足とは判定しない"}
            elif m == "B" and pt["cls"] in ("unchanged", "worsened"):
                row["first_stage_v22"] = {q: v for q, v in TR.stage_of(run_dir.name, nid, p, pt, s, same, run_dir.parent).items() if q in ("stage", "why", "weights", "n_improving_rows")}
                if tab is not None:
                    fz, vals = pt["focus"], dict(zip(same["ids"], same["values"][f"{pt['focus']['item']}|{pt['focus']['scope'] or ''}"]))
                    pb = E19.progress19(pt["value_base"], fz)
                    row["nonimprovement"] = EV.nonimprovement23(tab, PERSONS.index(p), fz["item"], vals, pt["value_base"], lambda v, _f=fz, _p=pb: E19.progress19(v, _f) > _p + 1e-9)
            elif pt["cls"] in ("unchanged", "worsened"):
                row["first_stage_v22"] = {"stage": "原因不明", "why": "FH は内部の記録がない（提案の理由は見ない・推測しない）"}
            rows.append(row)
            if pt["presented"]:
                rr = A21.reference_eval21(type("Q", (), {"value": staticmethod(lambda st_, it, sc_: meas(st_, it, sc_))}), items22[str(row["group"])], base, proposal["state"])
                detail[f"{name}|{nid}|{p}"] = rr
                row["reference_items_by_d_class"] = {z: {r_: sum(1 for x in rr if str(x["d_class"]) == z and x["result"] == r_) for r_ in sorted({x["result"] for x in rr if str(x["d_class"]) == z})} for z in ("D3", "D4")}
        atts.append({"dialogue": name, "attempt": nid, "round": k, "base": eb, "class": at["class"], "valid": at["valid"], "ops_text": prop.get("ops_text") or prop.get("public_changes"), "public_quantities": {q: v["value"] for q, v in (prop.get("public_quantities") or {}).items()}, "reference": {"n": ref["n"], "set_hash": ref["set_hash"], "named_public": named},
                     "chain": ch, "weights_B": (((s.get("support_trace") or {}).get(nid) or {}).get("weights") or {}).get("B") if m == "B" else "該当なし（FH）", "explored_same_as_reference": MT.STATUS24[mt["candidates"]["status"]] if m == "B" else "該当なし（FH）", "match24": mt})
    out["person_time"], out["attempts"] = rows, atts
    ms = [m for _, xs in plan for m in xs]
    out["denominators"] = {"all": EV.denominators23(rows), **{m: EV.denominators23([r for r in rows if r["method"] == m]) for m in ms}}
    dl = {}
    for (d, m), s in sts.items():
        L = links[(d, m)]
        rq = EV.re_requests23(s, L)
        rec = None if m == "FH" else {u["utterance_id"]: k4_records(s, u["utterance_id"], LK.rn(u["round"])) for u in s["utterances"]}
        tc = A21.termination_check21(s, PERSONS)
        dl[f"{d}|{m}"] = {"utterances": [{q: u.get(q) for q in ("utterance_id", "person", "round", "about", "text", "reaction_choice", "reaction_to", "output_class")} for u in s["utterances"]], "history": L["history"], "seen_mismatch": L["seen_mismatch"], "links": L["rows"], "n_unique_reactions": L["n_unique_reactions"],
                          "process": EV.process23(s, L, EV.utterance_effects23(meas, s, E["st0"], L), rq, DLG.coord_candidates({"utterances": s["utterances"]}), rec), "completion": EV.completion23(s, PERSONS), "termination_consistent": tc["consistent"], "terminated": s["terminated"],
                          "opportunity": EV.opportunity_log23([r for r in rows if r["dialogue"] == f"{d}|{m}"])}
    out["dialogues"] = dl
    out["sec"] = round(time.time() - t0, 1)
    return out, detail


def layout_sheet(run_dir, d, m, out, n_cols=4):
    """提示した配置を、保存した公開配置図のまま（同じ視点・同じ縮尺。縮小率も共通）並べる。題に、試行・区分・採られた基準案・公開の変更点を書く。配置のない試行は枠だけにして区分を書く。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as FM
    names = {f.name for f in FM.fontManager.ttflist}
    plt.rcParams["font.family"] = next((n for n in ("Hiragino Sans", "Hiragino Maru Gothic Pro", "Noto Sans CJK JP", "IPAexGothic") if n in names), "sans-serif")
    st = SM.state_of(run_dir, d, m)
    imgs = [("P000", "開始時の配置", next((Path(run_dir) / "images" / d).glob("P000_*.png")))]
    props = {p["proposal_id"]: p for p in st["proposals"]}
    for a in st["attempt_log"]:
        p = props.get(a["proposal_id"]) or {}
        ch = p.get("ops_text") or p.get("public_changes") or ""
        ch = ch if isinstance(ch, str) else "／".join(map(str, ch))
        imgs.append((a["proposal_id"], f"{a['class']}（基準 {a['base']}）\n{ch[:60]}", Path(run_dir) / p["image"]["path"] if p.get("image") else None))
    n_rows = -(-len(imgs) // n_cols)
    fig, ax = plt.subplots(n_rows, n_cols, figsize=(4.0 * n_cols, 4.7 * n_rows), squeeze=False)
    for x in ax.flat:
        x.axis("off")
    for x, (pid, t, p) in zip(ax.flat, imgs):
        x.set_title(f"{pid}  {t}", fontsize=8.5, loc="left", wrap=True)
        if p is None:
            x.text(0.5, 0.5, "配置なし", ha="center", va="center", fontsize=12, color="#555555", transform=x.transAxes)
        else:
            x.imshow(plt.imread(p))
    fig.suptitle(f"{m}: 提示された配置（全て同じ視点・同じ縮尺の公開配置図）", fontsize=11, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110)
    plt.close(fig)
    return {"path": str(out), "n_panels": len(imgs), "source_images": [str(p.relative_to(run_dir)) if p else None for _, _, p in imgs]}


COND = {
    "request": "【7】・【8】（v23 の依頼【4】の評価条件を維持）", "purpose": "予備実験（境南 1 班×3 班の FH・B 各 1 対話）の保存した状態だけから、独立評価を行う。結果を見る前に、評価の規則と報告の項目を固定する",
    "evaluator": "無送信の通し（V24-4）と同じ関数 evaluate_run（evaluate24・link23・match24・参照候補集合 CS2）。評価の区分・分母・尺度は v23 と同じ。予備実験の後に規則を変えない。直す必要が出たら、元の結果を残し、事後の変更として別に出す",
    "primary": ["公開発話から独立に判定した重点希望ごとの、該当する物理量の変化（有効案の基準案から）", "他者の公開の希望への影響", "公開で明示された数量の条件のうち、基準案で満たしていたものの維持・喪失（自分・他者）", "有効案の提示の後の、本人・他者の反応"],
    "denominators": "全人物・時点 → 重点判明 → 測定可能 → 改善の余地を見る重点 → 改善候補あり → 有効案提示 → 改善。重点不明・測定不能・対象なし・探索打切り・改善候補なし・提案無効・未改善を残す。方式ごとに分けて出す",
    "also_saved": ["改善候補の有無によらない、有効案での物理量の変化（own_wishes・own_change）", "前の選択による次の機会の変化（基準案・参照候補集合・編集上限 2・改善候補の数）", "K1〜K7 の候補（語の規則）と、人手確認の欄（空）", "優先だけの撤回の対象・状態（未確定を含む）", "観測した受容と技術的な完遂の別", "B の未改善: 全改善候補での重なる理由と、最初に順位の差が出る段。FH は理由を推測しない", "D3・D4 の参考項目（補助。合算しない。班の資料から確定できない物体数・座標への一致は求めない）"],
    "no_rerun": "早期終了・優先の表明なし・合意なし・技術的な未完了をそのまま記録する。意味上の成功を目的にやり直さない・差し替えない",
    "hand_reading": "代表例は、原発話・配置の図・反応を読んで選び、選んだ理由を書く。語の規則の候補と、読んで確かめたことを分ける。開発担当（この実行側）の読みで、第三者の符号化ではない",
    "claims": "各方式 1 対話・1 場面・1 モデル。方式の優劣・改善の頻度・一般化は主張しない。初発を共有した以外は、別の対話の進み方をする", "criteria": ["Q1 全ての人物・時点に区分が 1 つ付き、分母の合計が合う", "Q2 終了の再計算が記録と一致し、発話が見ていた案の記録と提示の履歴が一致する", "Q3 段のつながりの検査（B は c1〜c12、FH は当てはまる項目。照合できない項目は合格にも不合格にも数えず別に出す）で満たさない項目を全て記録する", "Q4 評価の入力に、支援側の重み・候補の採点を使わない（未改善の理由の確認だけに使う）", "Q5 保存物の全ファイルの走査に合格する（目印の一致は公開発話としての由来を全て確認でき、生の応答・認証情報・本人だけの図が通常の領域にない）", "Q6 全試行の照合（基準案・名指し・候補の集合・採点・適用）に、不一致・照合不能がない。探索打切り・候補なしは別に数える"]}


CRIT = COND["criteria"]


def trace_index(run_dir):
    """論理呼び出しごとの対応: 最終の本文（ファイル・ハッシュ・画像）→ 応答（採用した応答。本人役は公開の欄だけ。生の文は限定領域への参照）→ 使用量・費用・時間・留保。本人役の本文は、本人役と評価側だけの置き場にある。"""
    d = Path(run_dir)
    j, rp, fin = SM.rows(d / "ledgers/journal.jsonl"), {r["attempt_id"]: r for r in SM.rows(d / "ledgers/responses.jsonl")}, {r["call_id"]: r for r in SM.rows(d / "final_bodies/final_log.jsonl")}
    out = []
    for cid, f in fin.items():
        at = {}
        for r in j:
            if r.get("call_id") == cid and (r.get("attempt") or 0) >= 1:
                at.setdefault(r["attempt"], []).append(r)
        body = [str(p.relative_to(d)) for p in sorted(d.rglob("bodies/*.json")) if p.stem.endswith(f["final_sha"][:12])]
        rs = []
        for n, xs in sorted(at.items()):
            q = rp.get(f"{cid}:{n}") or {}
            z = [x for x in xs if x["status"] not in ("send_begin", "reserved")]
            rs.append({"attempt": n, "statuses": [x["status"] for x in xs], "accepted_response": next((x.get("response") for x in xs if x["status"] == "ok"), None), "response_ref": {z_: (q.get("response") or {}).get(z_) for z_ in ("text_sha256", "text_chars", "text_ref")}, "service_tier": (q.get("response") or {}).get("service_tier"), "finish_reason": (q.get("response") or {}).get("finish_reason"), "usage": (q.get("response") or {}).get("usage"), "latency_ms": (q.get("response") or {}).get("latency_ms"),
                       "reserved_usd": next((x.get("reserved_usd") or x.get("worst_case_usd") for x in xs if x["status"] == "reserved"), f.get("worst_case_usd")), "settled_usd": next((x.get("cost_usd") if x.get("cost_usd") is not None else x.get("settled_usd") for x in z if x.get("cost_usd") is not None or x.get("settled_usd") is not None), None)})
        out.append({k: f.get(k) for k in ("dialogue", "method", "round", "role", "person", "call_id", "final_sha", "input_tokens_bound", "worst_case_usd")} | {"images": [{k: i.get(k) for k in ("n", "label", "sha256")} for i in f.get("images") or []], "body_file": body, "attempts": rs})
    return out


def dialogue_text(run_dir, d, m, ev):
    """読むための 1 対話の記録（原発話・反応・提示案・公開の物理量・重点の判定）。"""
    st, name = SM.state_of(run_dir, d, m), f"{d}|{m}"
    props = {p["proposal_id"]: p for p in st["proposals"]}
    rows = [r for r in ev["person_time"] if r["dialogue"] == name]
    out = [f"# {name}", "", f"終了: {json.dumps(st['terminated'], ensure_ascii=False)}", ""]
    ks = sorted({LK.rn(u["round"]) for u in st["utterances"]} | {LK.rn(a["round"]) for a in st["attempt_log"]})
    for k in ks:
        out += [f"## 巡 {k}", ""]
        for u in st["utterances"]:
            if LK.rn(u["round"]) == k:
                out.append(f"- **{u['person']}**（{u['utterance_id']}、見た案 {u.get('about')}、反応 {u.get('reaction_choice')}→{u.get('reaction_to')}）: {u.get('text') if u.get('text') else '（本文なし: ' + str(u.get('output_class')) + '）'}")
        for a in st["attempt_log"]:
            if LK.rn(a["round"]) == k:
                p = props.get(a["proposal_id"]) or {}
                q = {x: v["value"] for x, v in (p.get("public_quantities") or {}).items()}
                w = (((st.get("support_trace") or {}).get(a["proposal_id"]) or {}).get("weights") or {}).get("B")
                out += ["", f"- 案 **{a['proposal_id']}**（{a['class']}、基準 {a['base']}）: {p.get('ops_text') or p.get('public_changes') or '―'}", f"  - 公開の物理量: {json.dumps(q, ensure_ascii=False)}"] + ([f"  - 支援側の重み: {json.dumps(w, ensure_ascii=False)}"] if w else [])
                for r in rows:
                    if r["attempt"] == a["proposal_id"]:
                        f = r.get("focus") or {}
                        out.append(f"  - 評価（{r['person']}）: 重点 {f.get('item')}/{f.get('scope')}（{r.get('focus_category')}、読み {r.get('reading_status')}）→ {r['cls']}（{r.get('value_base')}→{r.get('value_next')}）、改善候補 {r.get('n_improving_layouts')}／{r.get('n_reference_layouts')}、次の反応 {json.dumps({z: (r['next_reaction'] or {}).get(z) for z in ('status', 'choice', 'to', 'utterance_id')}, ensure_ascii=False)}")
                        ws = [f"{z['item']}/{z.get('scope') or '全体'}（{z['utterance_id']}）{z.get('value_base')}→{z.get('value_next')} {z['result']}" for z in r.get("own_wishes") or []]
                        cs = [f"{z['person']}: {z['item']} {z['bound']} {z['value']}（{z.get('source_utterance_id')}）{z.get('result') or '対象外（基準案で未充足など）'}" for z in (r.get("own_conditions") or []) + (r.get("others_conditions") or [])]
                        out.append(f"    - 本人の公開の希望: {'、'.join(ws) or 'なし'}。公開の数量条件: {'、'.join(cs) or 'なし'}")
        out.append("")
    return "\n".join(out)


def provenance(run_dir, plan, persons_groups, run_id=None, extra_files=()):
    """保存物の全ファイルの走査（savedscan24）。目印の一致が、公開発話の由来で全て説明できるか・生の応答が通常の領域にないか・認証情報がないか。"""
    from plaza_backend.consensus_w24 import savedscan24 as SS
    sp, figs = SM.S22.specs_figs()
    return SS.scan_run24(run_dir, plan, lambda d: SM.PS.markers_for(tuple(persons_groups[d]), sp), SM.PERSONS, SM.Sim24.eval_marks(), [v["sha256"] for v in figs.values()] + list(SM.PS.original_figure_shas()), run_id, extra_files)


def focus_from_public_only(run_dir, ev):
    """重点の判定が公開の記録だけで決まることの確認: 支援側の欄（I′・記録・重み・採点）を落とした状態から判定し直し、保存した重点と比べる。"""
    n, diff = 0, []
    for name in ev["dialogues"]:
        s = SM.state_of(run_dir, *name.split("|"))
        us, al = json.loads(json.dumps(s["utterances"])), [{k: a.get(k) for k in ("proposal_id", "round", "base", "class", "valid")} for a in s["attempt_log"]]
        for r in ev["person_time"]:
            if r["dialogue"] == name:
                f, n = EV.focus23(us, r["person"], r["round"], [x for x in al if LK.rn(x["round"]) < r["round"]]), n + 1
                if [f.get(k) for k in ("item", "scope", "category")] != [(r.get("focus") or {}).get(k) for k in ("item", "scope")] + [r["focus_category"]]:
                    diff.append([name, r["attempt"], r["person"]])
    return {"n": n, "diff": diff}


def judge(ev, prov, pub):
    dn, rw = ev["denominators"]["all"], ev["person_time"]
    bad = [{"dialogue": a["dialogue"], "attempt": a["attempt"], "failed": [k for k, v in a["chain"].items() if v is False], "explored_same_as_reference": a["explored_same_as_reference"], "match24": {k: a["match24"][k]["status"] for k in ("base", "named", "candidates", "scoring", "applied")}} for a in ev["attempts"] if any(v is False for v in a["chain"].values()) or a["match24"]["overall"] in (MT.NG, MT.UV)]
    ck = {CRIT[0]: len(rw) == 2 * len(ev["attempts"]) and dn["all"] == len(rw) and sum(dn["by_class"].values()) == len(rw) and all(r["cls"] in EV22.CLASSES22 for r in rw),
          CRIT[1]: all(x["termination_consistent"] and not x["seen_mismatch"] for x in ev["dialogues"].values()), CRIT[2]: True,
          CRIT[3]: not pub["diff"] and pub["n"] == len(rw), CRIT[4]: prov["ok"], CRIT[5]: all(a["match24"]["overall"] in (MT.OK, MT.TR, MT.NC) for a in ev["attempts"])}
    return ck, bad


def cmd_evalpilot(a):
    import spatial_step2_pw_v24_real as RE
    run_dir, plan, pg = RE.real_dir("pilot"), [(d, ms) for d, ms in RE.PLANS["pilot"]], {d: SM.SCENES["N1x3"] for d, _ in RE.PLANS["pilot"]}
    M.conditions("V24-8_eval", COND)
    files = M.FILES + (__file__, RE.__file__, SM.__file__)
    with M.Unit("V24-8_eval", files=files, impl_files=("python-backend/analysis/spatial_step2_pw_v24_evalpilot.py",), implemented="予備実験の独立評価・対応の索引・図") as u:
        t0 = time.time()
        tmp = M.TMP / "pilot_ref"
        tmp.mkdir(parents=True, exist_ok=True)
        ev, det = evaluate_run(run_dir, plan, a.procs, tmp, pg)
        prov = provenance(run_dir, plan, pg, RE.RUN_IDS["pilot"])
        pub = focus_from_public_only(run_dir, ev)
        crit, bad = judge(ev, prov, pub)
        u.criteria = crit
        rel = u.save("v8/v8_pilot_eval.json", M.head("V24-8_eval", "pilot_independent_evaluation", files, criteria=crit, chain_failures=bad, provenance=prov, focus_from_public_only=pub, **ev))
        u.save("v8/v8_trace_index.json", M.head("V24-8_eval", "call_index", files, calls=trace_index(run_dir)))
        u.save_eval("v8_reference_items.json", det)
        figs = []
        for d, ms in plan:
            for m in ms:
                if (run_dir / "states" / f"{d}_{m}_state.json").exists():
                    p = M.RUN24 / "v8" / f"dialogue_{d}_{m}.md"
                    if not p.exists():
                        t = dialogue_text(run_dir, d, m, ev)
                        M.check_normal(t, "dialogue_text", p.name)
                        p.write_text(t + "\n", encoding="utf-8")
                    g = M.RUN24 / "figures" / f"pilot_{m}.png"
                    if not g.exists():
                        figs.append(layout_sheet(run_dir, d, m, g))
        dn = ev["denominators"]
        u.findings = [f"{k}: 全 {v['all']}・重点判明 {v['focus_known']}・改善候補あり {v['opportunity']}・有効案 {v['valid_proposal_presented']}・改善 {v['improved']}・区分 {v['by_class']}" for k, v in dn.items()]
        u.unverified = ["人手（第三者）の符号化", "方式の優劣・改善の頻度・一般化"]
    M.show(crit)
    print(json.dumps({"out": str(rel), "denominators": dn, "chain_failures": bad, "provenance": prov, "sec": round(time.time() - t0, 1)}, ensure_ascii=False)[:5000])


COMMANDS = {"evalpilot": cmd_evalpilot}
