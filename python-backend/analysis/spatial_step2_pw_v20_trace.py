"""pw-dev-v20: 公開発話から独立評価までの接続（依頼【3】。V20-3）。研究 API を使わない（保存した模擬対話と保存した表だけ）。

  trace … (1) 同じ模擬対話（V20-2・V20-2b の保存した状態。v20 の経路）で、公開発話 → I′ の構造化と規則補完 → 人物別記録・有効期間・重み → 評価項目・達成条件 → 候補・採点・選択・適用 → 提示 →
              公開の反応・終了判定 → 独立評価、の各段の ID と状態の鍵がつながるか
          (2) 人物・時点ごとの評価記録（重点の判定可否・根拠・有効期間、改善候補の有無、他者の既充足を保つ改善候補の有無、選択による改善・維持・悪化、本人のその他の希望と他者の希望の変化、
              既充足の維持・喪失、未充足からの新規充足、双方の条件充足、明示反応と全員受容）。評価の関数には公開の欄（発話・反応・提示した配置・試行の記録・終了）だけを渡す。FH と B で同じ関数
          (3) 支援側と評価側が何を測るか（v19 の数量の対照 24 件と先行の希望つきの対照 7 件の公開文を evaluate19.focus_public19 で読み、v19 が保存した支援側の達成条件・意味から書いた独立の判定と並べる）
          (4) v19 の C5 第 1 巡・C1 第 2 巡の訂正済み結果の回帰（保存した表・機会・注釈から outcome19 を再計算し、保存値と比べる。重点改善・人工条件の新規充足・受容を別の欄にする）
          (5) 配置に反映されなかった希望・依頼の代表例の追跡（既存の記録から）
          (6) FH の入力に I′ の解釈・人物別記録・重み・採点がないこと（模擬の呼び出しの記録）
評価側の条件（模擬対話用の人工条件）は評価側の領域にだけ置く。候補別の値は評価側の領域に圧縮して置く。
"""
import copy
import hashlib
import json
import logging
import lzma
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_cf as CF  # noqa: E402  読むだけ
import spatial_step2_pw_v20 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w20 import evaluate20 as E20  # noqa: E402

V, H = CF.V, CF.H
PERSONS = ["X", "Y"]
FILES_TR = M.FILES + (__file__,)
IMPL_TR = ("python-backend/analysis/spatial_step2_pw_v20_trace.py",)
SIM2, SIM2B = M.RUN20 / "v2" / "sim" / "main", M.RUN20 / "v2b" / "sim" / "main"
DIALOGUES = [("v2", "C01_normal", m) for m in ("A", "B", "E", "FH")] + [("v2", "C02_nolayout_mid", "B"), ("v2", "C03_nochange", "B"), ("v2", "C05_both_silent", "B"), ("v2", "C12_persona_none", "FH"),
                                                                       ("v2b", "T02_ttq_nolayout", "B"), ("v2b", "T03_ttq_nochange", "B")]
# 模擬対話の評価側の人工条件（AI が作成。v19 の C5 の評価側の条件と同じ項目・しきい値を写した。模擬の本人役の私的条件ではない。接続の確認用）
MOCK_EVAL_CONDITIONS = [{"id": "X-c1", "person": "X", "item": "covered_seats", "scope": None, "op": ">=", "threshold": 3},
                        {"id": "X-c2", "person": "X", "item": "lawn_area", "scope": "中央", "op": ">=", "threshold": 300.0},
                        {"id": "Y-c1", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 6},
                        {"id": "Y-c2", "person": "Y", "item": "planted_trees", "scope": "西", "op": ">=", "threshold": 1}]
PUB_U = ("utterance_id", "person", "round", "text", "reaction_choice", "reaction_to", "about", "output_class")
PUB_P = ("proposal_id", "base_proposal_id", "valid", "has_layout", "state", "ops_text", "class19")
PUB_A = ("round", "proposal_id", "base", "valid", "class")
KIND_OF = {"proposed": "proposed", "no_change": "no_change", "invalid_content": "invalid", "no_candidates": "no_candidates", "method_not_applicable": "method_not_applicable", "no_agreement": "no_agreement",
           "technical_failure": "technical_failure", "state_mismatch": "state_mismatch"}
COND = {
    "request": "【3】", "purpose": "公開発話から独立評価までの接続を同じ模擬対話で確かめ、人物・時点ごとの評価記録を作る。支援側と評価側の測るものの対応、v19 の訂正済み結果の回帰、未反映の代表例の追跡、FH の入力の境界",
    "dialogues": [{"sim": s, "case": c, "method": m} for s, c, m in DIALOGUES],
    "dialogue_source": "V20-2（v2/sim/main）と V20-2b（v2b/sim/main）が保存した状態（模擬の本人役・模擬の I′。実 LLM ではない）。新しい対話は実行しない",
    "evaluator_inputs": {"public_only": {"utterances": list(PUB_U), "proposals": list(PUB_P), "attempt_log": list(PUB_A), "terminated": ["reason", "proposal_id"]},
                         "not_given": "I′ の出力・解釈・人物別記録・重み・採点・支援処理の記録（support_trace）・内部の終了判定・方式名", "conditions": "評価側の人工条件 4 件（評価側の領域。ハッシュだけをここに書く）",
                         "candidates": "各試行の基準案から公開環境 E13_base・候補集合 CS0 で列挙した候補（方式に依らない。FH も同じ）", "focus": "evaluate19.focus_public19（公開発話の語の規則）。重点不明は不明のまま"},
    "person_time_fields": ["重点の判定可否・区分・根拠の発話・有効期間", "改善候補の有無（CS0）", "他者の既充足を全て保つ改善候補の有無", "選択による改善・維持・悪化（outcome19）", "本人のその他の公開の希望と、他者の公開の希望の基準案→次案の値",
                           "既充足の維持・喪失、未充足からの新規充足（重点不明の人物・時点も数える）", "双方の条件充足", "次の巡の明示反応と全員受容"],
    "next_kind_map": KIND_OF,
    "measurement_correspondence": "v19 の V19-2 の保存結果（v2_sem.rerun1.json）の数量の対照 24 件・先行の希望つきの対照 7 件。公開文を focus_public19 で読み、支援側の達成条件（保存値）と、意味から書いた独立の判定（保存値）と並べる。新しい支援側の実行はしない",
    "regression": "v19 の C5_temp_persist 第 1 巡・C1_nocmp 第 2 巡（CS0・CS1 × A・B・E）を、保存した表の第一候補の配置・保存した機会・評価側の注釈から outcome19 で再計算し、v4d_agg_detail.json の保存値と比べる",
    "traces": "既存の記録の代表例: v19 C5 第 1 巡の X の屋根の下の席（改善候補はあるが選ばれない）、V20-2 の数量なしの今回だけの依頼（解釈で落ちる）、模擬対話で重点が改善しなかった人物・時点（自動の区分）、探索打切りの例の有無",
    "criteria": ["全ての対話・試行で、発話 → I′ → 記録 → 達成条件 → 選択・適用 → 提示 → 反応・終了 → 評価の ID と状態の鍵がつながる（FH は I′・記録・採点の段がないことを確かめる）",
                 "評価の関数に渡した入力の欄が公開の欄だけで、FH と B で同じ関数・同じ候補の作り方", "配置のない試行・技術失敗・無効案を改善・維持の成功に数えず、理由ごとに数える", "重点不明の人物・時点も含めて、測定可能な既充足条件の維持・喪失を数える",
                 "支援側と評価側の読みの対応を 31 件の全てで記録し、評価側の達成判定が意味と食い違う形を区分した", "v19 の C5 第 1 巡・C1 第 2 巡の outcome19 の再計算が保存値と一致し、重点改善・人工条件の新規充足・受容を別の欄にした",
                 "代表例で、原発話から次巡の扱いまでを追えた（原因不明・評価不能を区別し、未反映を他者への配慮や撤回と読まない）", "FH の入力の記録に I′ の解釈・人物別記録・重み・採点の語と理由の鍵がない"],
    "not_claimed": "模擬の応答・人工条件での接続の確認。方式の比較・受容の推定ではない。評価側の人工条件は本人役の私的条件ではない",
}


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


def sha16(o):
    return hashlib.sha256(J(o).encode("utf-8")).hexdigest()[:16]


def load_state(sim, case, method):
    d = SIM2 if sim == "v2" else SIM2B
    return json.loads((d / "states" / f"{case}_{method}_state.json").read_text(encoding="utf-8"))


def public_view(s):
    """評価に渡す公開の欄だけ。"""
    return {"utterances": [{k: u.get(k) for k in PUB_U} for u in s["utterances"]], "proposals": [{k: p.get(k) for k in PUB_P} for p in s["proposals"]],
            "attempt_log": [{k: a.get(k) for k in PUB_A} for a in s["attempt_log"]], "terminated": {k: (s["terminated"] or {}).get(k) for k in ("reason", "proposal_id")}}


def init_state_json():
    spec = H.env_cfg(PERSONS, "E13_base", 4, None)[0]
    from plaza_backend.consensus_w13 import geometry13 as G13
    return G13.Scene13(spec).initial_state().to_json()


def eval_plan(pub):
    """公開の欄だけから、試行ごとの評価の仕事（基準案・次案・重点・その他の希望）を作る。候補の列挙・測定はしない。"""
    st0 = init_state_json()
    props = {p["proposal_id"]: p for p in pub["proposals"]}
    states = {"P000": st0}
    jobs = []
    rn = lambda u: int(str(u["round"]).replace("round", ""))  # noqa: E731
    for j, a in enumerate(pub["attempt_log"]):
        aid, base = a["proposal_id"], a["base"]
        p = props.get(aid) or {}
        kind = KIND_OF.get(a["class"], "technical_failure")
        if a["valid"]:
            states[aid] = p["state"]
            kind = "no_change" if a["class"] == "no_change" else "proposed"
        utts = [u for u in pub["utterances"] if u["text"] and rn(u) <= j]
        foc = {q: E20.focus_public20(utts, q, j) for q in PERSONS}
        foc19 = {q: E19.focus_public19(utts, q, j) for q in PERSONS}
        wishes = sorted({(w["item"], w.get("scope")) for q in PERSONS for w in foc[q].get("wishes") or []}, key=str)
        nxt = [u for u in pub["utterances"] if rn(u) == j + 1]
        jobs.append({"attempt": aid, "round": j, "base": base, "base_state": states[base], "plist": [dict(proposal_id=k, state=states[k], base_proposal_id=props[k]["base_proposal_id"]) for k in states if k != "P000" and int(k[1:]) <= int(base[1:])],
                     "next_kind": kind, "next_state": states.get(aid) if a["valid"] else None, "focus": foc, "wishes_public": {q: [(w["item"], w.get("scope"), w.get("direction"), w.get("utterance_id")) for w in foc[q].get("wishes") or []] for q in PERSONS},
                     "extra_items": wishes, "reactions": {u["person"]: {"choice": u.get("reaction_choice"), "to": u.get("reaction_to"), "output_class": u.get("output_class")} for u in nxt},
                     "all_accept": pub["terminated"].get("reason") == "all_explicit_accept" and pub["terminated"].get("proposal_id") == aid,
                     "focus_same_as_v19": {q: {k: foc[q].get(k) for k in ("item", "scope", "direction", "level19", "category")} == {k: foc19[q].get(k) for k in ("item", "scope", "direction", "level19", "category")} for q in PERSONS}})
    return jobs


class CachedM:
    def __init__(self, m):
        self.m, self.c, self.keep = m, {}, []

    def value(self, st, item, scope=None):
        k = (id(st), item, scope)
        if k not in self.c:
            self.keep.append(st)
            self.c[k] = self.m.value(st, item, scope)
        return self.c[k]


def _opp_worker(args):
    """一つの基準案: CS0 の候補を列挙し、その基準案の全ての評価の仕事の機会と結果を出す（方式名・支援側の記録は受け取らない）。"""
    bkey, base_state, plist, base_id, jobs, conds = args
    t0 = time.time()
    spec, meta, cfg = H.env_cfg(PERSONS, "E13_base", 4, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    sched = C19.ScheduledEnv19(env, cfg, [(0, "CS0", None, EN13.provider13(log={}))])
    plist_ = [dict(p) for p in plist if p["proposal_id"] != base_id] + ([{"proposal_id": base_id, "state": base_state, "base_proposal_id": next((p["base_proposal_id"] for p in plist if p["proposal_id"] == base_id), "P000")}] if base_id != "P000" else [])
    cx = sched.context_provider()(plist_)
    cands, m = sched.cand_provider()(base_id, f"P{int(base_id[1:]) + 1:03d}", SW.State.from_json(cx["props"][base_id]["state"]), cx, [])
    m.pop("enum_base_state19", None)
    t_enum = time.time() - t0
    Mz = CachedM(EV14.Measurer(cx["scene"], V.fixed_scopes(), V.surface_model(cx["scene"])))
    states = [CF.strip_variants(c["state"]) for c in cands]
    bst = CF.strip_variants(base_state)
    info = {"CS0": {"truncated": bool(m.get("truncated")), "shortage": False}}
    out = []
    for jb in jobs:
        foc = jb["focus"]
        opp = E19.opportunity19(Mz, conds, bst, {"CS0": states, "common_eval": states}, foc, dict(info, common_eval=info["CS0"]))
        nst = CF.strip_variants(jb["next_state"]) if jb["next_state"] is not None else None
        oc = E19.outcome19(Mz, conds, bst, {"kind": jb["next_kind"], "state": nst}, opp, "CS0")
        extra = {f"{it}@{sc}": [Mz.value(bst, it, sc), Mz.value(nst, it, sc) if nst is not None else None] for it, sc in jb["extra_items"]}
        out.append({"job_id": jb["job_id"], "opportunity": opp, "outcome": oc, "extra": extra})
    return bkey, {"n_candidates": len(cands), "set_hash": CA.candidate_set_hash(cands), "truncated": m.get("truncated"), "sec_enum": round(t_enum, 1), "sec": round(time.time() - t0, 1)}, out


def person_time_rows(dlg, jobs, results):
    rows = []
    for jb in jobs:
        r = results[jb["job_id"]]
        opp, oc = r["opportunity"], r["outcome"]
        for q in PERSONS:
            op, o = opp["persons"].get(q) or {}, oc["persons"].get(q) or {}
            f = jb["focus"][q]
            own = [x for x in oc["rows"] if x["person"] == q]
            oth = [x for x in oc["rows"] if x["person"] != q]
            s = (op.get("sets") or {}).get("CS0") or {}
            rows.append({"dialogue": dlg, "attempt": jb["attempt"], "round": jb["round"], "base": jb["base"], "next_kind": jb["next_kind"], "person": q,
                         "focus": {"evaluable": op.get("evaluable"), "cls": op.get("cls"), "item": f.get("item"), "scope": f.get("scope"), "category": f.get("category"), "basis": f.get("basis"), "validity": f.get("validity")},
                         "opportunity_CS0": {"has_opportunity": s.get("has_opportunity"), "n_improving": s.get("n_improving"), "has_joint": s.get("has_joint"), "n_joint": s.get("n_joint"), "no_opportunity_reason": s.get("no_opportunity_reason")},
                         "outcome": o.get("outcome"), "counted": o.get("counted"), "own_change": o.get("own_change"), "physical_delta": o.get("physical_delta"),
                         "own_other_wishes": {f"{w[0]}@{w[1]}": r["extra"].get(f"{w[0]}@{w[1]}") for w in jb["wishes_public"][q] if (w[0], w[1]) != (f.get("item"), f.get("scope"))},
                         "others_wishes": {f"{w[0]}@{w[1]}": r["extra"].get(f"{w[0]}@{w[1]}") for p2 in PERSONS if p2 != q for w in jb["wishes_public"][p2]},
                         "own_conditions": {x["id"]: {"met_base": x["met_base"], "met_next": x["met_next"], "lost": x["lost_satisfied"], "gained": x["gained"]} for x in own},
                         "others_conditions_lost": [x["id"] for x in oth if x["lost_satisfied"]], "others_conditions_kept": [x["id"] for x in oth if x["met_base"] and x["met_next"]],
                         "both_conditions_met": oc["both_conditions_met"], "reaction_next_round": jb["reactions"].get(q), "all_accept_this_attempt": jb["all_accept"]})
    return rows


def support_side(s):
    """分析用の支援側の記録（評価の入力にはしない）。"""
    out = {}
    for a in s["attempt_log"]:
        aid = a["proposal_id"]
        tr = (s.get("support_trace") or {}).get(aid)
        p = next((x for x in s["proposals"] if x["proposal_id"] == aid), {})
        if tr is None:
            out[aid] = {"support_trace": None, "proposal": {k: p.get(k) for k in ("valid", "state_key", "cand_id", "ops_text", "class19")}}
            continue
        mth = s["method"]
        conds = (tr.get("conditions_at_choice") or {}).get(mth) or []
        out[aid] = {"plan": [x["kind"] for x in tr["plan"]], "interpretation": [{k: x.get(k) for k in ("utterance_id", "how", "n_events", "n_rejected")} for x in tr["interpretation"]],
                    "records_by_type": {q: dict(sorted({t: sum(1 for r in tr["records_export"].get(q) or [] if r.get("type") == t) for t in {r.get("type") for r in tr["records_export"].get(q) or []}}.items())) for q in PERSONS},
                    "weights": (tr.get("weights") or {}).get(mth), "n_conditions": len(conds), "n_met": sum(1 for c in conds if c.get("met")), "unmet": [f"{c.get('person')}:{c.get('item')}@{c.get('scope_key')}" for c in conds if c.get("met") is False],
                    "chosen": (tr.get("chosen") or {}).get(mth) if isinstance(tr.get("chosen"), dict) else tr.get("chosen"), "selection_status": tr.get("selection_status"), "n_candidates": (tr.get("candidates") or {}).get("n"),
                    "proposal": {k: p.get(k) for k in ("valid", "state_key", "cand_id", "ops_text", "class19")}}
    return out


def chain_check(s, pub, jobs):
    """段のつながり: 発話 → I′ → 記録 → 選択 → 適用 → 提示 → 反応・終了 → 評価。"""
    ok = {}
    fh = s["method"] == "FH"
    iprime = s.get("iprime") or {}
    texted = [u["utterance_id"] for u in s["utterances"] if u.get("text")]
    ok["本文のある発話の全てに I′ の区分がある（FH は I′ を呼ばない）"] = (not iprime) if fh else all(uid in iprime for uid in texted)
    tr = s.get("support_trace") or {}
    ok["各試行に支援処理の記録がある（FH はない）"] = (not tr) if fh else all(a["proposal_id"] in tr for a in s["attempt_log"])
    cid_ok = True
    for a in s["attempt_log"]:
        p = next((x for x in s["proposals"] if x["proposal_id"] == a["proposal_id"]), None)
        if fh or p is None or not a["valid"]:
            continue
        t = tr.get(a["proposal_id"]) or {}
        ch = t.get("chosen")
        ch = ch.get(s["method"]) if isinstance(ch, dict) else ch
        cid_ok &= (ch or {}).get("cand_id", ch) == p.get("cand_id") if isinstance(ch, dict) else (ch == p.get("cand_id") or ch is None)
    ok["選んだ候補と提示した案の候補 ID が同じ"] = cid_ok
    ok["提示した有効案の状態の鍵が、配置から計算し直した鍵と同じ"] = all(state_key(SW.State.from_json(p["state"])) == p.get("state_key") for p in s["proposals"] if p.get("valid") and p.get("state"))
    ok["反応の参照の案が、その巡の時点で提示されていた案"] = all(u.get("reaction_to") in (None, *[p["proposal_id"] for p in s["proposals"]]) for u in s["utterances"])
    ok["評価の次案の配置が提示した案と同じ（有効案）"] = all((jb["next_state"] is None) == (not next(a for a in pub["attempt_log"] if a["proposal_id"] == jb["attempt"])["valid"]) for jb in jobs)
    ok["終了の判定の記録がある"] = bool(s.get("termination_checks")) or (s["terminated"] or {}).get("reason") == "technical_failure"
    return ok


def measurement_correspondence():
    """v19 の数量の対照・先行の希望つきの対照の公開文を評価側の語の規則で読み、支援側の達成条件・独立の判定と並べる。"""
    sem = V.load(M.ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/v2/v2_sem.rerun1.json")
    rows = []
    kmap = {"ge": "min", "le": "max", "eq": "exact", "dge": "delta_min", "per": "per_scope"}
    for x in sem["quantity_controls"]["rows"]:
        r1 = x["utterances"]["round1"]
        utts = [{"utterance_id": f"Z-{i}", "person": "Z", "round": 1, "text": t} for i, t in enumerate(r1)]
        f = E19.focus_public19(utts, "Z", 1)
        w = (f.get("wishes") or [{}])
        ind = ((x.get("v19") or {}).get("round1") or {}).get("independent") or {}
        spec = ind.get("spec") or {}
        tc = ((x.get("v19") or {}).get("round1") or {}).get("target_conditions") or []
        num = lambda key: next((v for v in reversed(key) if isinstance(v, (int, float)) and not isinstance(v, bool)), None)  # noqa: E731  水準の値（下限と上限で鍵の位置が違う。PH19-2）
        sup = [{"op": c["key"][0], "item": c.get("item"), "scope": c.get("scope_key"), "value": num(c["key"]), "valid": c.get("valid"), "source": c.get("source"), "record_kind": c.get("record_kind"), "key": c["key"]}
               for c in tc if isinstance(c.get("key"), list)]
        f20 = E20.focus_public20(utts, "Z", 1)
        w20 = (f20.get("wishes") or [{}])[0]
        lv19, _ = E20.level_if_focus(w[0] if w else {}, guarded=False)
        lv20, why20 = E20.level_if_focus(w20, guarded=True)
        ev = {"item": w[0].get("item") if w else None, "scope": w[0].get("scope") if w else None, "category": f.get("category"), "direction_v19": w[0].get("direction") if w else None, "direction_v20": w20.get("direction"),
              "validity": w[0].get("validity") if w else None, "level_if_focus_v19": lv19, "level_if_focus_v20": lv20, "guard_v20": why20, "wishes": [{k: ww.get(k) for k in ("item", "scope", "direction", "quantity", "validity")} for ww in f.get("wishes") or []]}
        meaning = {"kind": kmap.get(spec.get("kind")), "item": spec.get("item"), "label": spec.get("label"), "n": spec.get("n"), "add": spec.get("add"), "per": spec.get("per")} if spec else None
        rows.append({"id": x["id"], "group": x["group"], "text": r1, "meaning": x["meaning"], "independent_spec": meaning, "support_conditions_round1": sup,
                     "support_matches_independent": None if not ind else ind.get("n_mismatch") == 0, "evaluator": ev, "class": classify_eval(meaning, ev, "v19"), "class_v20": classify_eval(meaning, ev, "v20"),
                     "note": "評価側の語の規則は、単独の希望では重点を決めない（重点不明）。表の水準は、その希望が重点になった時（一番・より等の表明があった時）に当てる水準"})
    for x in sem["regression_dialogue"]["rows"]:
        utts = [{"utterance_id": "Z-1", "person": "Z", "round": 1, "text": x["text"]}]
        f = E19.focus_public19(utts, "Z", 1)
        rows.append({"id": x["id"], "group": "先行の希望つきの対照（v18）", "text": [x["text"]], "meaning": "; ".join(k for k in (x.get("v19_checks") or {})), "independent_spec": None, "support_conditions_round1": None,
                     "class_v20": "dialogue_control", "support_matches_independent": all((x.get("v19_checks") or {}).values()), "evaluator": {"item": f.get("item"), "category": f.get("category"), "direction": f.get("direction"), "validity": f.get("validity"),
                                                                                                          "wishes": [{k: ww.get(k) for k in ("item", "scope", "direction", "quantity")} for ww in f.get("wishes") or []],
                                                                                                          "sufficiency_stated19": f.get("sufficiency_stated19"), "withdrawn": sorted(f.get("withdrawn") or []) if isinstance(f.get("withdrawn"), (set, list)) else f.get("withdrawn"),
                                                                                                          "conflicts": f.get("conflicts")}, "class": "dialogue_control"})
    return rows


def classify_eval(meaning, ev, ver):
    """評価側の読み（その希望が重点になった時の水準・向き）と、意味から書いた独立の判定の対応の区分。"""
    lv = ev["level_if_focus_v19"] if ver == "v19" else ev["level_if_focus_v20"]
    dr = ev["direction_v19"] if ver == "v19" else ev["direction_v20"]
    if ev.get("item") is None:
        return "evaluator_no_item（評価側の語の規則が項目を読めない＝重点不明）"
    if meaning is None:
        return ("evaluator_applies_level（支援側は適用しない形。評価側は水準を当てる）" if lv else "evaluator_direction_only（支援側は適用しない形。評価側は水準を当てず向きだけ）")
    k = meaning["kind"]
    if meaning["item"] == "bench_count" and ev["item"] == "seats":
        return "unit_mismatch_applied（台数を席数の水準として当てる＝誤った達成判定になり得る）" if lv else "unit_guarded（台数を席数の水準にしない。向きだけ）"
    if ev["item"] != meaning["item"]:
        return f"item_differs（評価側 {ev['item']}・意味 {meaning['item']}）"
    if k == "delta_min":
        return "delta_read_as_total（増分を合計の水準として当てる＝誤った達成判定になり得る）" if lv else "delta_guarded（増分を水準にしない。向きだけ）"
    if k == "per_scope":
        return "per_scope_single_level（範囲別の数量を一つの範囲の水準にする＝誤った達成判定になり得る）" if lv else "per_scope_guarded（範囲別の数量を水準にしない。向きだけ）"
    if meaning.get("label") != ev.get("scope"):
        return f"scope_differs（評価側 {ev.get('scope')}・意味 {meaning.get('label')}）"
    if lv is None:
        if k == "min" and dr == "maintain":
            return "maintain_read（維持として読む。基準案を下回らないこと）"
        return "maintain_read_as_increase（維持を増やす希望と読む＝改善の判定が意味と食い違い得る）" if dr == "+" and ev.get("direction_v20") == "maintain" else "direction_only（水準を読まず向きだけ）"
    if lv["bound"] == k and lv["value"] == meaning.get("n"):
        return "same"
    return f"level_differs（評価側 {lv['bound']} {lv['value']}・意味 {k} {meaning.get('n')}）"


def regression_v19():
    """v19 の C5 第 1 巡・C1 第 2 巡の outcome19 を保存した表・機会・注釈から再計算し、保存値と比べる（評価側）。"""
    R19 = M.ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a"
    det = V.load(R19 / "evaluator_only/confirm/v4d_agg_detail.json")["cells"]
    oppd = V.load(R19 / "evaluator_only/confirm/v4b_opportunity_detail.json")["by_cell"]
    ann = CF.annotations()
    spec = H.env_cfg(PERSONS, "E13_base", 4, None)[0]
    from plaza_backend.consensus_w13 import geometry13 as G13
    sc = G13.Scene13(spec)
    Mz = EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))
    given = CF.bases()
    base_states = [CF.strip_variants(sc.initial_state().to_json())] + [CF.strip_variants(g["state"]) for g in given]
    out, same_all = {}, True
    for name, k in (("C5_temp_persist", 1), ("C1_nocmp", 2)):
        for cs in ("CS0", "CS1"):
            t = CF.load_cell_table(R19 / "evaluator_only/confirm/tables" / f"{name}_{cs}_round{k}.json.xz")
            op = oppd[f"{name}|r{k}"]["opportunity"]
            saved = det[f"{name}|{cs}|round{k}"]
            for m in ("A", "B", "E"):
                md = t["modes"][m]
                kind = "no_change" if md["chosen"] == md["base"] else "proposed"
                oc = E19.outcome19(Mz, ann[name]["conditions"], base_states[k], {"kind": kind, "state": md["chosen_state"]}, op, cs)
                same = J(oc) == J(saved["outcome"][m])
                same_all &= same
                out[f"{name}|{cs}|round{k}|{m}"] = {
                    "same_as_saved": same, "chosen_ops_text": saved["chosen_ops_text"][m],
                    "focus_improvement": {q: {"cls": oc["persons"][q]["cls"], "outcome": oc["persons"][q]["outcome"], "own_change": oc["persons"][q].get("own_change")} for q in PERSONS},
                    "artificial_conditions": {"newly_met": [r["id"] for r in oc["rows"] if r["gained"]], "lost": [r["id"] for r in oc["rows"] if r["lost_satisfied"]], "unmet_next": oc["unmet_conditions_next"],
                                              "values": {r["id"]: [r["value_base"], r["value_next"]] for r in oc["rows"]}, "n_met_next": sum(1 for r in oc["rows"] if r["met_next"]), "n": len(oc["rows"])},
                    "acceptance": "未観測（人工の履歴。本人役の反応はない）"}
    return out, same_all


def trace_c5():
    """v19 C5 第 1 巡（CS0）: X の屋根の下の席を改善する候補と、各方式の第一候補の差（保存した表から。評価側）。"""
    R19 = M.ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a"
    res = {}
    for cs in ("CS0", "CS1"):
        t = CF.load_cell_table(R19 / "evaluator_only/confirm/tables" / f"C5_temp_persist_{cs}_round1.json.xz")
        com = t["common"]
        base_key = t["modes"]["B"]["base"]
        base_s = com[base_key]["s"]["X"]["covered_seats"] if base_key in com else None
        imp = [k for k, c in com.items() if c["s"]["X"]["covered_seats"] > (base_s or 0) + 1e-9]
        rf = t["modes"]["B"]["row_fields"]
        r = {"base_s_covered": base_s, "n_improving_covered_seats_support_scale": len(imp), "row_fields": rf, "modes": {}}
        for m in ("A", "B"):
            md = t["modes"][m]
            rows = md["rows"]
            ix = {f: i for i, f in enumerate(md["row_fields"])}
            rk = lambda k: rows[k][ix["rank"]] if "rank" in ix else None  # noqa: E731
            best = min(imp, key=lambda k: rk(k)) if imp else None
            ch = md["chosen"]
            pick = lambda k: None if k is None else {"cand_id": com[k]["cand_id"], "ops": k, "unmet": com[k]["unmet"], "unmet_keys": com[k]["unmet_keys"], "M_edit_penalty": com[k]["M"], "s": com[k]["s"],  # noqa: E731
                                                     "row": dict(zip(md["row_fields"], rows[k]))}
            r["modes"][m] = {"weights": md["weights"], "chosen": pick(ch), "best_improving_covered": pick(best), "n_ties": md.get("n_ties"),
                             "difference": None if best is None else {"unmet_same": com[best]["unmet"] == com[ch]["unmet"], "edit_penalty_same": com[best]["M"] == com[ch]["M"],
                                                                      "rank_of_best_improving": rk(best)}}
        res[cs] = r
    return res


def trace_silent_drop():
    s = json.loads((SIM2 / "states" / "C09_thisturn_nolayout_B_state.json").read_text(encoding="utf-8"))
    u = next(x for x in s["utterances"] if x["utterance_id"] == "round1-X")
    ip = s["iprime"]["round1-X"]
    raw = json.loads(ip["raw"]) if ip.get("raw") else None
    out = {"utterance": u["text"], "iprime_evidence_class": ip.get("evidence_class"), "structured": [{k: e.get(k) for k in ("type", "item", "persistence", "direction", "quantity")} for e in (raw or {}).get("evidence") or []], "calls": {}}
    for aid, tr in s["support_trace"].items():
        it = next((x for x in tr["interpretation"] if x["utterance_id"] == "round1-X"), None)
        out["calls"][aid] = {"interpretation": {k: (it or {}).get(k) for k in ("how", "n_events", "n_rejected")}, "records_for_utterance": sum(1 for q in PERSONS for r in tr["records_export"].get(q) or [] if "round1-X" in (r.get("utterance_ids") or [])),
                             "base": tr["plan"][-1]["base_id"]}
    out["class"] = "interpretation_gap_silent（解釈の規則で水準が決まらず、事象・記録・拒否のどれにもならない。未対応の記録も残らない）"
    out["rule"] = "interpret13 の op_request: 数量がなく、項目が数える項目（count）でない時は水準が決まらず、何も出さずに次へ進む（covered_seats は count=False）"
    return out


def cmd_trace(a):
    from multiprocessing import Pool
    ev_cond_path = M.EVAL_DIR / "v3" / "mock_eval_conditions.json"
    ev_cond_path.parent.mkdir(parents=True, exist_ok=True)
    M.write_once(ev_cond_path, {"version": "pw-v20-mock-eval-conditions", "author": "Claude（AI）", "source": "v19 の C5_temp_persist の評価側の人工条件と同じ項目・しきい値", "conditions": MOCK_EVAL_CONDITIONS,
                                "note": "模擬対話の接続の確認用。模擬の本人役の私的条件ではない"})
    M.conditions("V20-3_trace", dict(COND, mock_eval_conditions_sha16=sha16(MOCK_EVAL_CONDITIONS)))
    with M.Unit("V20-3_trace", files=FILES_TR, impl_files=IMPL_TR, implemented="接続の確認・人物別時点の評価記録・測定の対応・回帰・追跡") as u:
        crit, out = {}, {}
        t0 = time.time()
        # (1)(2) 模擬対話の評価の仕事
        plans, chains, sup, pubs = {}, {}, {}, {}
        for sim, case, mth in DIALOGUES:
            s = load_state(sim, case, mth)
            pub = public_view(s)
            assert set(pub) == {"utterances", "proposals", "attempt_log", "terminated"}
            pubs[(sim, case, mth)] = pub
            jobs = eval_plan(pub)
            for i, jb in enumerate(jobs):
                jb["job_id"] = f"{case}|{mth}|{jb['attempt']}"
            plans[(sim, case, mth)] = jobs
            chains[f"{case}|{mth}"] = chain_check(s, pub, jobs)
            sup[f"{case}|{mth}"] = support_side(s)
        groups = {}
        for jobs in plans.values():
            for jb in jobs:
                bk = state_key(SW.State.from_json(jb["base_state"]))
                g = groups.setdefault(bk, {"base_state": jb["base_state"], "plist": jb["plist"], "base_id": jb["base"], "jobs": []})
                g["jobs"].append({k: jb[k] for k in ("job_id", "focus", "next_kind", "next_state", "extra_items")})
        tasks = [(bk, g["base_state"], g["plist"], g["base_id"], g["jobs"], MOCK_EVAL_CONDITIONS) for bk, g in groups.items()]
        results, enum_meta = {}, {}
        with Pool(min(a.procs, len(tasks))) as pool:
            for bk, meta, res in pool.imap_unordered(_opp_worker, tasks, chunksize=1):
                enum_meta[bk] = meta
                for r in res:
                    results[r["job_id"]] = r
                print(f"  base {bk[:10]} n={meta['n_candidates']} jobs={len(res)} {meta['sec']}s", flush=True)
        out["sec_eval"] = round(time.time() - t0, 1)
        out["bases"] = {bk: dict(m, n_jobs=len(groups[bk]["jobs"])) for bk, m in enum_meta.items()}
        pt = []
        for (sim, case, mth), jobs in plans.items():
            pt += person_time_rows(f"{case}|{mth}", jobs, results)
        u.save_eval("v3/v3_person_time.json", M.head("V20-3_trace", "person_time_evaluator", FILES_TR, rows=pt, conditions_file=M.rel_root(ev_cond_path)))
        u.save_eval("v3/v3_chain_support_side.json", M.head("V20-3_trace", "chain_support_side_for_analysis", FILES_TR, support=sup,
                                                             note="分析用の支援側の記録（評価の入力にはしていない）。人物・時点の評価記録（v3_person_time.json）と並べて読む"))
        out["chain"] = chains
        crit["全ての対話・試行で、発話 → I′ → 記録 → 選択・適用 → 提示 → 反応・終了 → 評価の ID と状態の鍵がつながる（FH は I′・記録・採点の段がない）"] = all(all(v.values()) for v in chains.values())
        crit["評価の関数に渡した入力の欄が公開の欄だけで、FH と B で同じ関数・同じ候補の作り方"] = all(set(p) == {"utterances", "proposals", "attempt_log", "terminated"} and all(set(x) <= set(PUB_U) for x in p["utterances"]) and all(set(x) <= set(PUB_P) for x in p["proposals"]) for p in pubs.values())
        excl = [r for r in pt if r["next_kind"] not in ("proposed", "no_change")]
        crit["配置のない試行・技術失敗・無効案を改善・維持の成功に数えず、理由ごとに数える"] = all(not r["counted"] and r["outcome"] in E19.EXCLUDE_KINDS.values() for r in excl) and len(excl) > 0
        n_unk = [r for r in pt if not r["focus"]["evaluable"] and r["next_kind"] in ("proposed", "no_change")]
        out["person_time_summary"] = {"n_rows": len(pt), "n_excluded_kinds": {k: sum(1 for r in excl if r["outcome"] == k) for k in sorted({r["outcome"] for r in excl})}, "n_focus_unknown_with_layout": len(n_unk),
                                      "focus_unknown_own_conditions_lost": sum(1 for r in n_unk for c in r["own_conditions"].values() if c["lost"]), "focus_unknown_own_conditions_gained": sum(1 for r in n_unk for c in r["own_conditions"].values() if c["gained"]),
                                      "by_outcome": {k: sum(1 for r in pt if r["outcome"] == k) for k in sorted({str(r["outcome"]) for r in pt})}, "both_conditions_met_attempts": len({(r["dialogue"], r["attempt"]) for r in pt if r["both_conditions_met"]}),
                                      "all_accept_attempts": len({(r["dialogue"], r["attempt"]) for r in pt if r["all_accept_this_attempt"]})}
        crit["重点不明の人物・時点も含めて、測定可能な既充足条件の維持・喪失を数える"] = all("own_conditions" in r and len(r["own_conditions"]) == 2 for r in pt if r["next_kind"] in ("proposed", "no_change"))
        # (3) 測定の対応
        mc = measurement_correspondence()
        u.save("v3/v3_measurement_correspondence.json", M.head("V20-3_trace", "support_vs_evaluator_reading", FILES_TR, rows=mc))
        out["measurement_correspondence_classes"] = {ver: {k: sum(1 for r in mc if r[ck].split("（")[0] == k) for k in sorted({r[ck].split("（")[0] for r in mc})} for ver, ck in (("v19", "class"), ("v20", "class_v20"))}
        bad = ("delta_read_as_total", "unit_mismatch_applied", "per_scope_single_level", "maintain_read_as_increase")
        out["wrong_judgment_forms"] = {ver: [r["id"] for r in mc if r[ck].split("（")[0] in bad] for ver, ck in (("v19", "class"), ("v20", "class_v20"))}
        crit["支援側と評価側の読みの対応を 31 件の全てで記録し、評価側の達成判定が意味と食い違う形を区分した"] = len(mc) == 31 and all(r["class"] for r in mc)
        crit["evaluate20 の保護で、意味と食い違う達成判定になり得る形（増分・単位・範囲別・維持）が残らない（v19 の読みの区分は記録に残す）"] = not out["wrong_judgment_forms"]["v20"]
        crit["模擬対話の全ての人物・時点で、evaluate20 の重点が evaluate19 と同じ（模擬の発話には保護の対象の形がない＝回帰）"] = all(all(jb["focus_same_as_v19"].values()) for jobs in plans.values() for jb in jobs)
        # (4) 回帰
        reg, same_all = regression_v19()
        u.save_eval("v3/v3_regression_v19.json", M.head("V20-3_trace", "regression_v19_c5_c1", FILES_TR, rows=reg))
        out["regression_v19"] = {k: {"same_as_saved": v["same_as_saved"], "n_met_next": v["artificial_conditions"]["n_met_next"], "lost": v["artificial_conditions"]["lost"], "newly_met": v["artificial_conditions"]["newly_met"],
                                     "focus_outcome": {q: v["focus_improvement"][q]["outcome"] for q in PERSONS}} for k, v in reg.items()}
        crit["v19 の C5 第 1 巡・C1 第 2 巡の outcome19 の再計算が保存値と一致し、重点改善・人工条件の新規充足・受容を別の欄にした"] = same_all and all({"focus_improvement", "artificial_conditions", "acceptance"} <= set(v) for v in reg.values())
        # (5) 追跡
        tr_c5 = trace_c5()
        tr_drop = trace_silent_drop()
        auto = []
        for r in pt:
            if r["focus"]["evaluable"] and r["focus"]["cls"] == "improve" and r["counted"] and r["own_change"] != "improved":
                d = r["dialogue"]
                ss = (sup.get(d) or {}).get(r["attempt"]) or {}
                cause = ("候補不足・置き場不足（改善の候補がない）" if r["opportunity_CS0"]["has_opportunity"] is False and r["opportunity_CS0"]["no_opportunity_reason"] in ("candidate_shortage", "no_improving_candidate")
                         else "探索打切り" if r["opportunity_CS0"]["no_opportunity_reason"] == "search_truncated"
                         else "選択（改善の候補はあるが選ばれない。支援側の候補別の値は対話の記録にないので、差の箇所は再計算が要る）" if r["opportunity_CS0"]["has_opportunity"] else "原因不明")
                auto.append({"dialogue": d, "attempt": r["attempt"], "person": r["person"], "focus": r["focus"], "opportunity_CS0": r["opportunity_CS0"], "own_change": r["own_change"], "cause_class": cause,
                             "support_side": {k: ss.get(k) for k in ("weights", "unmet", "chosen", "records_by_type", "interpretation")}, "reaction_next_round": r["reaction_next_round"]})
        traces = {"v19_C5_round1_X_covered_seats": tr_c5, "v20_C09_thisturn_no_quantity": tr_drop, "mock_focus_not_improved": auto,
                  "search_truncation": "既存の記録（v19 の統制比較・V20-2・V20-3 の列挙）で探索打切りの例はない（全ての列挙で truncated なし）。区分は opportunity19 の no_opportunity_reason に残る"}
        u.save_eval("v3/v3_traces.json", M.head("V20-3_trace", "non_reflected_traces", FILES_TR, traces=traces))
        out["traces_summary"] = {"v19_C5": {cs: {m: {"rank_of_best_improving": (v["modes"][m]["difference"] or {}).get("rank_of_best_improving"), "unmet_same": (v["modes"][m]["difference"] or {}).get("unmet_same")} for m in ("A", "B")} for cs, v in tr_c5.items()},
                                 "silent_drop": {"class": tr_drop["class"], "records": {k: v["records_for_utterance"] for k, v in tr_drop["calls"].items()}}, "mock_not_improved": len(auto),
                                 "mock_causes": {c: sum(1 for x in auto if x["cause_class"] == c) for c in sorted({x["cause_class"] for x in auto})}}
        crit["代表例で、原発話から次巡の扱いまでを追えた（原因不明・評価不能を区別し、未反映を他者への配慮や撤回と読まない）"] = bool(tr_c5["CS0"]["modes"]["B"]["best_improving_covered"]) and tr_drop["class"].startswith("interpretation_gap")
        # (6) FH の入力
        fh_rows = []
        for case in ("C01_normal", "C12_persona_none"):
            for r in (SIM2 / "mock_calls" / f"{case}_FH.jsonl").read_text(encoding="utf-8").splitlines():
                x = json.loads(r)
                if x["role"] == "FH":
                    fh_rows.append(x["fh"])
        out["fh_inputs"] = {"n": len(fh_rows), "internal_words": sorted({w for f in fh_rows for w in f["has_internal_words"]}), "reason_key": any(f["has_reason_key"] for f in fh_rows), "audit_key": any(f["has_audit_key"] for f in fh_rows),
                            "method_word_in_notice": any(f["notice_has_method_word"] for f in fh_rows), "proposal_keys": sorted({k for f in fh_rows for k in f["proposal_keys"]})}
        crit["FH の入力の記録に I′ の解釈・人物別記録・重み・採点の語と理由の鍵がない"] = out["fh_inputs"]["n"] > 0 and not out["fh_inputs"]["internal_words"] and not out["fh_inputs"]["reason_key"] and not out["fh_inputs"]["audit_key"]
        out["this_turn_unmet"] = "V20-2b_turns_tt（v2b/v2b_turns_tt.json）の基準と再開の照合を参照"
        u.criteria = crit
        u.save("v3/v3_trace.json", M.head("V20-3_trace", "chain_and_evaluation", FILES_TR, criteria=crit, **out))
        u.findings = [f"人物・時点 {len(pt)}", f"測定の対応 31 件の区分 {out['measurement_correspondence_classes']}", f"回帰 {sum(v['same_as_saved'] for v in reg.values())}/{len(reg)}"]
        M.show(crit)
        print(json.dumps({k: out[k] for k in ("person_time_summary", "measurement_correspondence_classes", "regression_v19", "traces_summary", "fh_inputs", "chain")}, ensure_ascii=False, default=str)[:8000])


DIALOGUES_FOCUS = [("v2", "C11_situational_nolayout", "B")]
COND_F = {"request": "【3】", "unit": "V20-3b_trace_focus（V20-3 の補足。V20-3 の基準と出力は変えない）",
          "why": "V20-3 の模擬対話 10 件の人物・時点 56 は全て重点不明（模擬の発話に一番・より等の表明がない）で、改善機会・結果の連鎖は v19 の C5 の回帰でしか通っていなかった",
          "dialogues": [{"sim": s_, "case": c, "method": m} for s_, c, m in DIALOGUES_FOCUS], "same_functions": "V20-3 と同じ（public_view・eval_plan・_opp_worker・person_time_rows・support_side・chain_check。評価側の人工条件も同じ）",
          "criteria": ["重点が決まる人物・時点が 1 以上あり、その全てで改善機会（CS0）と選択の結果が記録される", "全ての試行で段のつながりの検査を満たす", "重点が改善しなかった人物・時点の全てに原因の区分（候補不足・探索打切り・選択・原因不明）がある"],
          "not_claimed": "模擬の応答・人工条件での接続の確認"}


def cmd_trace_focus(a):
    from multiprocessing import Pool
    M.conditions("V20-3b_trace_focus", dict(COND_F, mock_eval_conditions_sha16=sha16(MOCK_EVAL_CONDITIONS)))
    with M.Unit("V20-3b_trace_focus", files=FILES_TR, impl_files=IMPL_TR, implemented="V20-3 の補足（重点が決まる模擬対話）") as u:
        crit, out = {}, {}
        plans, chains, sup = {}, {}, {}
        for sim, case, mth in DIALOGUES_FOCUS:
            s = load_state(sim, case, mth)
            pub = public_view(s)
            jobs = eval_plan(pub)
            for jb in jobs:
                jb["job_id"] = f"{case}|{mth}|{jb['attempt']}"
            plans[(sim, case, mth)] = jobs
            chains[f"{case}|{mth}"] = chain_check(s, pub, jobs)
            sup[f"{case}|{mth}"] = support_side(s)
        groups = {}
        for jobs in plans.values():
            for jb in jobs:
                bk = state_key(SW.State.from_json(jb["base_state"]))
                g = groups.setdefault(bk, {"base_state": jb["base_state"], "plist": jb["plist"], "base_id": jb["base"], "jobs": []})
                g["jobs"].append({k: jb[k] for k in ("job_id", "focus", "next_kind", "next_state", "extra_items")})
        results = {}
        with Pool(min(a.procs, len(groups))) as pool:
            for bk, meta, res in pool.imap_unordered(_opp_worker, [(bk, g["base_state"], g["plist"], g["base_id"], g["jobs"], MOCK_EVAL_CONDITIONS) for bk, g in groups.items()], chunksize=1):
                for r in res:
                    results[r["job_id"]] = r
        pt = []
        for (sim, case, mth), jobs in plans.items():
            pt += person_time_rows(f"{case}|{mth}", jobs, results)
        ev = [r for r in pt if r["focus"]["evaluable"]]
        auto = []
        for r in ev:
            if r["focus"]["cls"] == "improve" and r["counted"] and r["own_change"] != "improved":
                o = r["opportunity_CS0"]
                cause = ("候補不足・置き場不足（改善の候補がない）" if o["has_opportunity"] is False and o["no_opportunity_reason"] in ("candidate_shortage", "no_improving_candidate") else "探索打切り" if o["no_opportunity_reason"] == "search_truncated"
                         else "選択（改善の候補はあるが選ばれない。支援側の候補別の値は対話の記録にないので、差の箇所は再計算が要る）" if o["has_opportunity"] else "原因不明")
                ss = (sup.get(r["dialogue"]) or {}).get(r["attempt"]) or {}
                auto.append({"dialogue": r["dialogue"], "attempt": r["attempt"], "person": r["person"], "focus": r["focus"], "opportunity_CS0": o, "own_change": r["own_change"], "outcome": r["outcome"], "cause_class": cause,
                             "support_side": {k: ss.get(k) for k in ("weights", "unmet", "chosen", "records_by_type", "interpretation")}, "reaction_next_round": r["reaction_next_round"]})
        u.save_eval("v3b/v3b_person_time.json", M.head("V20-3b_trace_focus", "person_time_evaluator", FILES_TR, rows=pt, traces=auto, support=sup))
        out["chain"] = chains
        out["rows"] = [{k: r[k] for k in ("attempt", "person", "next_kind", "outcome", "own_change")} | {"focus": {k: r["focus"][k] for k in ("evaluable", "cls", "item", "validity", "category")}, "opp": r["opportunity_CS0"]} for r in pt]
        out["traces"] = [{k: x[k] for k in ("attempt", "person", "own_change", "cause_class")} for x in auto]
        crit["重点が決まる人物・時点が 1 以上あり、その全てで改善機会（CS0）と選択の結果が記録される"] = bool(ev) and all(r["opportunity_CS0"]["has_opportunity"] is not None or r["focus"]["cls"] != "improve" for r in ev) and all(r["outcome"] for r in ev)
        crit["全ての試行で段のつながりの検査を満たす"] = all(all(v.values()) for v in chains.values())
        crit["重点が改善しなかった人物・時点の全てに原因の区分がある"] = all(x["cause_class"] for x in auto)
        u.criteria = crit
        u.save("v3b/v3b_trace_focus.json", M.head("V20-3b_trace_focus", "chain_with_focus", FILES_TR, criteria=crit, **out))
        u.findings = [f"重点が決まる人物・時点 {len(ev)}/{len(pt)}", f"改善しなかった {len(auto)}"]
        M.show(crit)
        print(json.dumps(out, ensure_ascii=False, default=str)[:5000])


COMMANDS = {"trace": cmd_trace, "trace_focus": cmd_trace_focus}
