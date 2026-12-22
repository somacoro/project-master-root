"""pw-dev-v23【4】: 独立評価の本体（無送信の通しと予備実験に同じ関数を使う）と、予備実験の評価の単位（V23-8）。研究 API を使わない。

評価は、保存した状態（公開発話・試行の記録・配置）と、公開発話だけから作る参照候補集合で行う。支援側の記録（B の採点表・人物別記録）は、B の未改善の理由と K4 の確認だけに使う。FH の内部の理由は推測しない。
"""
import json
import lzma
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
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v23_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402
from plaza_backend.consensus_w23 import evaluate23 as EV  # noqa: E402
from plaza_backend.consensus_w23 import link23 as LK  # noqa: E402

V, PERSONS, EN, CF, FC = M.V, SM.PERSONS, SM.EN, TR.CF, TR.FC
MAX_EDITS = 2
REF22 = M.OUT22 / "protocol/evaluator_only/eval_reference_v22.json"


def k4_records(st, uid, k):
    """B の発話が人物別記録・今回限りの一覧に入った件数（内容は state の support_trace にある）。"""
    tr = next((st["support_trace"][a["proposal_id"]] for a in st["attempt_log"] if LK.rn(a["round"]) == k and a["proposal_id"] in st["support_trace"]), None)
    return None if tr is None else {"records": sum(1 for q in PERSONS for x in (tr.get("records_export") or {}).get(q) or [] if uid in ((x.get("utterance_ids") or []) + [x.get("utterance_id")])),
                                    "this_turn_items": sum(1 for x in (tr.get("this_turn_timeline21") or {}).get("stated") or [] if x.get("utterance_id") == uid), "attempt": next(a["proposal_id"] for a in st["attempt_log"] if LK.rn(a["round"]) == k)}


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
            k = LK.rn(at["round"])
            base = E["st0"] if at["base"] == "P000" else props[at["base"]]["state"]
            fps = {p: EV.focus23(s["utterances"], p, k, [x for x in s["attempt_log"] if LK.rn(x["round"]) < k]) for p in PERSONS}
            named = EV22.named_public22(s["utterances"], at["base"], base, k)
            key = f"{state_key(SW.State.from_json(base))}|{','.join(named)}"
            n = need.setdefault(key, [base, at["base"], named, set()])
            n[3] |= {(fp["item"], fp.get("scope")) for fp in fps.values() if fp.get("item")}
            todo.append((d, m, k, at, fps, named, key, base))
    refs = TR.reference_sets([(k, "CS2", v[0], v[1], v[2], sorted(v[3], key=str)) for k, v in need.items()], procs, tmp) if need else {}
    out = {"reference_sec": round(time.time() - t0, 1), "reference_sets": {k: {q: r[q] for q in ("n", "set_hash", "truncated")} | {"n_physical": len(set(r["physical"])), "base": need[k][1], "named": need[k][2]} for k, r in refs.items()}}
    links = {x: LK.link_utterances23(s) for x, s in sts.items()}
    items22 = V.load(REF22)["groups"]
    rows, atts, detail = [], [], {}
    for d, m, k, at, fps, named, key, base in todo:
        s, nid, ref = sts[(d, m)], at["proposal_id"], refs[key]
        name = f"{d}|{m}"
        prop = next((p for p in s["proposals"] if p["proposal_id"] == nid), {})
        pack = {"values": lambda it, sc_, _r=ref: _r["values"][f"{it}|{sc_ or ''}"], "physical": ref["physical"], "truncated": bool(ref["truncated"])}
        proposal = {"class": at["class"], "valid": at["valid"], "state": prop.get("state")}
        cid, ids = prop.get("cand_id"), set(ref["ids"])
        ch = FC.chain_checks(s, s["attempt_log"].index(at), {"attempt": nid, "base": at["base"], "class": at["class"], "n_candidates": ref["n"], "set_hash": ref["set_hash"], "cand_ids_has_chosen": (cid in ids) if cid else None, "chosen_cand_state_key": prop.get("state_key") if cid in ids else None}, run_dir, m)
        for p in PERSONS:
            pt = EV.person_time23(meas, fps, p, base, proposal, pack, k)
            nr = LK.next_reaction23(s, links[(d, m)]["history"], nid, p)
            row = dict({"dialogue": name, "method": m, "attempt": nid, "round": k, "base": at["base"], "person": p, "group": persons_groups[d][PERSONS.index(p)], "attempt_class": at["class"], "focus_category": fps[p].get("category"), "window": fps[p].get("window21"), "stated_round": fps[p].get("stated_round21"), "reversals": [x["kind"] for x in fps[p]["reversal22"]["rows"] if x["live"]],
                        "reference_set_hash": ref["set_hash"], "max_edits": MAX_EDITS, "next_reaction": nr}, **{q: v for q, v in pt.items() if q not in ("direction",)})
            if m == "B" and pt["cls"] in ("unchanged", "worsened"):
                tp = run_dir / "tables" / f"{nid}.json.xz"
                row["first_stage_v22"] = {q: v for q, v in TR.stage_of(run_dir.name, nid, p, pt, s, ref, run_dir.parent).items() if q in ("stage", "why", "weights", "n_improving_rows")}
                if tp.exists():
                    fz, vals = pt["focus"], dict(zip(ref["ids"], ref["values"][f"{pt['focus']['item']}|{pt['focus']['scope'] or ''}"]))
                    pb = E19.progress19(pt["value_base"], fz)
                    row["nonimprovement"] = EV.nonimprovement23(json.load(lzma.open(tp, "rt", encoding="utf-8")), PERSONS.index(p), fz["item"], vals, pt["value_base"], lambda v, _f=fz, _p=pb: E19.progress19(v, _f) > _p + 1e-9)
            elif pt["cls"] in ("unchanged", "worsened"):
                row["first_stage_v22"] = {"stage": "原因不明", "why": "FH は内部の記録がない（提案の理由は見ない・推測しない）"}
            rows.append(row)
            if pt["presented"]:
                rr = A21.reference_eval21(type("Q", (), {"value": staticmethod(lambda st_, it, sc_: meas(st_, it, sc_))}), items22[str(row["group"])], base, proposal["state"])
                detail[f"{name}|{nid}|{p}"] = rr
                row["reference_items_by_d_class"] = {z: {r_: sum(1 for x in rr if str(x["d_class"]) == z and x["result"] == r_) for r_ in sorted({x["result"] for x in rr if str(x["d_class"]) == z})} for z in ("D3", "D4")}
        atts.append({"dialogue": name, "attempt": nid, "round": k, "base": at["base"], "class": at["class"], "valid": at["valid"], "ops_text": prop.get("ops_text") or prop.get("public_changes"), "public_quantities": {q: v["value"] for q, v in (prop.get("public_quantities") or {}).items()}, "reference": {"n": ref["n"], "set_hash": ref["set_hash"], "named_public": named},
                     "chain": ch, "weights_B": (((s.get("support_trace") or {}).get(nid) or {}).get("weights") or {}).get("B") if m == "B" else "該当なし（FH）", "explored_same_as_reference": ((s["support_trace"].get(nid) or {}).get("candidates") or {}).get("set_hash") == ref["set_hash"] if m == "B" else "該当なし（FH）"})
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
    "request": "【4】・【7】・【8】", "purpose": "予備実験（境南 1 班×3 班の FH・B 各 1 対話）の保存した状態だけから、独立評価を行う。結果を見る前に、評価の規則と報告の項目を固定する",
    "evaluator": "無送信の通し（V23-4）と同じ関数 evaluate_run（evaluate23・link23・参照候補集合 CS2）。予備実験の後に規則を変えない。直す必要が出たら、元の結果を残し、事後の変更として別に出す",
    "primary": ["公開発話から独立に判定した重点希望ごとの、該当する物理量の変化（有効案の基準案から）", "他者の公開の希望への影響", "公開で明示された数量の条件のうち、基準案で満たしていたものの維持・喪失（自分・他者）", "有効案の提示の後の、本人・他者の反応"],
    "denominators": "全人物・時点 → 重点判明 → 測定可能 → 改善の余地を見る重点 → 改善候補あり → 有効案提示 → 改善。重点不明・測定不能・対象なし・探索打切り・改善候補なし・提案無効・未改善を残す。方式ごとに分けて出す",
    "also_saved": ["改善候補の有無によらない、有効案での物理量の変化（own_wishes・own_change）", "前の選択による次の機会の変化（基準案・参照候補集合・編集上限 2・改善候補の数）", "K1〜K7 の候補（語の規則）と、人手確認の欄（空）", "観測した受容と技術的な完遂の別", "B の未改善: 全改善候補での重なる理由と、最初に順位の差が出る段。FH は理由を推測しない", "D3・D4 の参考項目（補助。合算しない。班の資料から確定できない物体数・座標への一致は求めない）"],
    "no_rerun": "早期終了・優先の表明なし・合意なし・技術的な未完了をそのまま記録する。意味上の成功を目的にやり直さない・差し替えない",
    "hand_reading": "代表例は、原発話・配置の図・反応を読んで選び、選んだ理由を書く。語の規則の候補と、読んで確かめたことを分ける。開発担当（この実行側）の読みで、第三者の符号化ではない",
    "claims": "各方式 1 対話・1 場面・1 モデル。方式の優劣・改善の頻度・一般化は主張しない。初発を共有した以外は、別の対話の進み方をする", "criteria": ["Q1 全ての人物・時点に区分が 1 つ付き、分母の合計が合う", "Q2 終了の再計算が記録と一致し、発話が見ていた案の記録と提示の履歴が一致する", "Q3 段のつながりの検査（B は c1〜c11、FH は当てはまる項目）で満たさない項目を全て記録する", "Q4 評価の入力に、支援側の重み・候補の採点を使わない（未改善の理由の確認だけに使う）", "Q5 保存物の目印の一致が、公開発話としての由来を全て確認できる"]}


CRIT = COND["criteria"]


def trace_index(run_dir):
    """論理呼び出しごとの対応: 最終の本文（ファイル・ハッシュ・画像）→ 応答（生の文）→ 使用量・費用・時間・留保。本人役の本文は、本人役と評価側だけの置き場にある。"""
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
            rs.append({"attempt": n, "statuses": [x["status"] for x in xs], "response_text": (q.get("response") or {}).get("text"), "finish_reason": (q.get("response") or {}).get("finish_reason"), "usage": (q.get("response") or {}).get("usage"), "latency_ms": (q.get("response") or {}).get("latency_ms"),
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


def provenance(run_dir, plan, persons_groups):
    """保存した状態・試行の記録・応答・本文の目印の一致が、公開発話の由来で全て説明できるか（検査の対象は送信時と同じ）。"""
    from plaza_backend.consensus_w23 import boundary23 as BD
    d, sp, tot = Path(run_dir), SM.S22.specs_figs()[0], {"n_explained": 0, "unexplained": []}
    j = SM.rows(d / "ledgers/journal.jsonl")
    for dl, ms in plan:
        mk = SM.S22.PS.markers_for(tuple(persons_groups[dl]), sp)
        for m in ms:
            if not (d / "states" / f"{dl}_{m}_state.json").exists():
                continue
            log = BD.public_log23(j, dl, m)
            for obj in (SM.state_of(d, dl, m), [x for x in j if x.get("method") in (m, "shared")], [x for x in SM.rows(d / "ledgers/responses.jsonl") if x.get("method") in (m, "shared")]):
                q = BD.scan_saved23(obj, mk, SM.PERSONS, log)
                tot["n_explained"] += q["n_explained"]
                tot["unexplained"] += q["unexplained"]
        rest = [x for f in ("final_bodies/final_log.jsonl", "campaign_history.jsonl") for x in SM.rows(d / f)]
        tot["unexplained"] += BD.scan_saved23(rest, mk, SM.PERSONS, [])["unexplained"]
    return dict(tot, n_unexplained=len(tot["unexplained"]), unexplained=tot["unexplained"][:20])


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
    bad = [{"dialogue": a["dialogue"], "attempt": a["attempt"], "failed": [k for k, v in a["chain"].items() if v is False], "explored_same_as_reference": a["explored_same_as_reference"]} for a in ev["attempts"] if any(v is False for v in a["chain"].values()) or a["explored_same_as_reference"] is False]
    ck = {CRIT[0]: len(rw) == 2 * len(ev["attempts"]) and dn["all"] == len(rw) and sum(dn["by_class"].values()) == len(rw) and all(r["cls"] in EV22.CLASSES22 for r in rw),
          CRIT[1]: all(x["termination_consistent"] and not x["seen_mismatch"] for x in ev["dialogues"].values()), CRIT[2]: True,
          CRIT[3]: not pub["diff"] and pub["n"] == len(rw), CRIT[4]: prov["n_unexplained"] == 0}
    return ck, bad


def cmd_evalpilot(a):
    import spatial_step2_pw_v23_real as RE
    run_dir, plan, pg = RE.real_dir("pilot"), [(d, ms) for d, ms in RE.PLANS["pilot"]], {d: SM.SCENES["N1x3"] for d, _ in RE.PLANS["pilot"]}
    M.conditions("V23-8_eval", COND)
    files = M.FILES + (__file__, RE.__file__, SM.__file__)
    with M.Unit("V23-8_eval", files=files, impl_files=("python-backend/analysis/spatial_step2_pw_v23_evalpilot.py",), implemented="予備実験の独立評価・対応の索引・図") as u:
        t0 = time.time()
        tmp = M.TMP / "pilot_ref"
        tmp.mkdir(parents=True, exist_ok=True)
        ev, det = evaluate_run(run_dir, plan, a.procs, tmp, pg)
        prov = provenance(run_dir, plan, pg)
        pub = focus_from_public_only(run_dir, ev)
        crit, bad = judge(ev, prov, pub)
        u.criteria = crit
        rel = u.save("v8/v8_pilot_eval.json", M.head("V23-8_eval", "pilot_independent_evaluation", files, criteria=crit, chain_failures=bad, provenance=prov, focus_from_public_only=pub, **ev))
        u.save("v8/v8_trace_index.json", M.head("V23-8_eval", "call_index", files, calls=trace_index(run_dir)))
        u.save_eval("v8_reference_items.json", det)
        figs = []
        for d, ms in plan:
            for m in ms:
                if (run_dir / "states" / f"{d}_{m}_state.json").exists():
                    p = M.RUN23 / "v8" / f"dialogue_{d}_{m}.md"
                    if not p.exists():
                        t = dialogue_text(run_dir, d, m, ev)
                        M.check_normal(t, "dialogue_text", p.name)
                        p.write_text(t + "\n", encoding="utf-8")
                    g = M.RUN23 / "figures" / f"pilot_{m}.png"
                    if not g.exists():
                        figs.append(layout_sheet(run_dir, d, m, g))
        dn = ev["denominators"]
        u.findings = [f"{k}: 全 {v['all']}・重点判明 {v['focus_known']}・改善候補あり {v['opportunity']}・有効案 {v['valid_proposal_presented']}・改善 {v['improved']}・区分 {v['by_class']}" for k, v in dn.items()]
        u.unverified = ["人手（第三者）の符号化", "方式の優劣・改善の頻度・一般化"]
    M.show(crit)
    print(json.dumps({"out": str(rel), "denominators": dn, "chain_failures": bad, "provenance": prov, "sec": round(time.time() - t0, 1)}, ensure_ascii=False)[:5000])


COMMANDS = {"evalpilot": cmd_evalpilot}
