"""pw-dev-v21: 重点希望がある模擬対話での統合確認（依頼【6】。V21-6）。研究 API を使わない。

  focus … 有効な重点希望があり、改善できる候補があり、有効案が提示される模擬対話（事前に決めた 3 対話）を、実際の runner20・support21（pipeline21）・候補生成・選択・適用・提示用の画像・独立評価に通す。
          公開発話 → 解釈と根拠 → 人物別記録と有効期間 → 評価項目と重み → 満足度・達成条件・未達数 → 候補集合と改善機会 → 選択・適用 → 提示画像と公開数量 → 本人役の模擬反応 → 次巡・終了・独立評価、を
          同じ対話・同じ提案試行で、ID・基準案・状態の鍵・時系列まで突合する。改善候補があっても選ばれない場合を保持し、未反映の原因を採点表から区分する（改善・選択差の発生は合格条件にしない）。
          環境は採用候補の公開環境（env21 の CS2）。FH は公開の全履歴から直接編集を提案する方式で、独立評価の参照の候補集合（同じ公開環境で基準案から列挙した候補）は FH の探索の記録ではない。
評価側の人工の必要条件は protocol/evaluator_only/ にだけ置く（v20 の模擬の条件と同じ項目・しきい値。識別値は新しく付ける）。
"""
import copy
import hashlib
import json
import lzma
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ
import spatial_step2_pw_v21 as M  # noqa: E402
import spatial_step2_pw_v21_env as EN  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w21 import evaluate21 as E21  # noqa: E402

R18, R19, EV20 = EN.R18, EN.R19, EN.EV20
V, H, CF = M.V, R18.H, EV20.CF
T, W = R18.T, R18.W
OPEN, RX, RY, ACCEPT = R18.OPEN, R18.RX, R18.RY, R18.ACCEPT
PERSONS = EN.PERSONS
FILES_F = M.FILES + (__file__, EN.__file__)
IMPL_F = ("python-backend/analysis/spatial_step2_pw_v21_focus.py", "python-backend/analysis/spatial_step2_pw_v21_env.py", "python-backend/plaza_backend/consensus_w21/support21.py", "python-backend/plaza_backend/consensus_w21/evaluate21.py")
TMP6 = M.TMP / "v6_focus"
MOCK_COND = M.EVAL_PROT / "mock_eval_conditions_v21.json"
PX = "今後も中央の芝生より屋根の下の席を優先してほしいです。"
PY = "今後も新しい木より席を優先してほしいです。"
OPEN_FX = T(OPEN["X"]["text"] + PX, OPEN["X"]["evidence"] + [H.CMP("covered_seats", "lawn_area", PX.rstrip("。"), "persistent", "importance_comparison")])
OPEN_FY = T(OPEN["Y"]["text"] + PY, OPEN["Y"]["evidence"] + [H.CMP("seats", "planted_trees", PY.rstrip("。"), "persistent", "importance_comparison")])
SCRIPTS_F = {"F1": {"X": [OPEN_FX, RX[1], ACCEPT, ACCEPT, ACCEPT], "Y": [OPEN_FY, RY[0], ACCEPT, ACCEPT, ACCEPT]},
             "F2": {"X": [OPEN["X"], TU.SIT_X, ACCEPT, ACCEPT, ACCEPT], "Y": [OPEN["Y"], RY[0], ACCEPT, ACCEPT, ACCEPT]}}
DIALOGUES = [("F1_persistent_B", "F1", "B"), ("F1_persistent_FH", "F1", "FH"), ("F2_this_turn_B", "F2", "B")]
SCRIPTS_F["F3"] = {"X": [OPEN["X"], TU.SIT_X, RX[1], ACCEPT, ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT, ACCEPT]}       # 補足（PH21-6）: 巡 1 で今回限りの優先、巡 2 も変更要求（巡 2 の試行がある）、巡 3 で受容
KIND_OF = {"proposed": "proposed", "no_change": "no_change", "invalid_content": "invalid", "no_agreement": "no_agreement", "technical_failure": "technical_failure", "no_candidates": "no_candidates", "method_not_applicable": "method_not_applicable",
           "state_mismatch": "state_mismatch"}
CAUSES = ("取得失敗", "未対応", "候補不足", "打ち切り", "尺度の頭打ち", "未達数", "人物別効用", "人物間集約", "編集の罰", "同点規則", "失効", "撤回", "原因不明")

COND = {
    "request": "【6】",
    "purpose": "重点希望が決まり・その希望を改善できる候補があり・有効案が提示される模擬対話で、公開発話から独立評価までを同じ対話・同じ提案試行で突合する（v20 の V20-3 は 56 人物・時点が全て重点不明、V20-3b の 1 件は候補なしの試行だった）",
    "materials": {"env": "env21 の CS2（公開環境そのものを CS2 の定義から作る。FH と B で同じ場面・権限・幾何）", "path": "台本の本人役・模擬の I′・模擬の FH（空いている置き場にベンチを足す提案）・runner20・support21（pipeline21・CS2・方式 B）・提示用の画像（render18）",
                  "evaluator": "evaluate21.focus_public21（公開の発話と試行の記録だけ）・evaluate19 の改善機会と結果・accept21 の受容と終了の照合。人工の必要条件は protocol/evaluator_only/mock_eval_conditions_v21.json（v20 の模擬の条件と同じ項目・しきい値）",
                  "reference_set": "独立評価の参照の候補集合＝同じ公開環境（CS2）で、その試行の基準案から、支援の記録の名指しの ID で列挙した候補。B では支援が使った集合と同じ（数とハッシュを照合）。FH では FH の探索の記録ではなく、共通の参照"},
    "dialogues": [{"name": n, "script": s, "method": m} for n, s, m in DIALOGUES],
    "scripts": {"F1": "初発で両者が継続の優先を述べる（X: 中央の芝生より屋根の下の席、Y: 新しい木より席）。巡 1 は変更要求、巡 2 で受容", "F2": "巡 1 で X が今回限りの優先（中央の芝生より屋根の下の席）を述べる。巡 2 で受容"},
    "pre_check": "方式の選択の前に、F1 の巡 0（基準案 P000）で、候補の列挙と評価側の測定だけから、X・Y の重点が決まり、改善できる候補が CS2 にあることを確かめる（選択の結果は使わない）",
    "chain_checks": ["c1 巡 k の発話の ID・巡・その時点の基準案（about）が、試行 k の基準案と同じ", "c2 I′ の記録が本文のある発話の全てにあり、基準案が同じ（B。FH は I′ の記録なし）", "c3 支援の記録の巡の計画の基準案が同じで、解釈した発話が巡 k までの本文のある発話と同じ集合（B）",
                     "c4 人物別記録の根拠の発話が、巡 k までの発話だけ（後の巡の発話を含まない）（B）", "c5 重み・選択の時点の達成条件の記録がある（B）", "c6 支援の記録の候補集合（名前・基準案）と、評価側の参照の候補集合の数・ハッシュが同じ（B）",
                     "c7 選んだ候補が参照の候補集合にあり、適用後の配置の鍵が候補の配置の鍵・提示した案の鍵と同じ（B）。FH は提案の操作が検証を通り、配置の鍵が提示した案の鍵と同じ", "c8 提示用の画像の記録の配置の鍵・環境の鍵が提示した案と同じで、公開の数量が同じ配置から測った値と同じ",
                     "c9 次の巡の本人役に届いた最新の有効案（delivery）が、その時点の最新の有効案と同じ。反応の対象が提示済みの案", "c10 終了の再計算（公開の明示反応だけ）が記録と同じ", "c11 評価（重点・機会・結果）が同じ基準案・同じ次案の ID に付いている"],
    "cause_classes": list(CAUSES),
    "cause_rule": "重点が決まり・参照の候補集合に改善の候補があり・有効案が出たのに本人の重点が改善しなかった人物・時点について、B は採点表（方式 B の候補ごとの幾何・未達数・総合値・編集数・人物別効用）で、最上位の改善候補と選ばれた候補を比べて区分する。"
                  "幾何違反だけ → 候補不足、未達数が多い → 未達数、本人の効用が選ばれた候補以下 → 人物別効用（重点の項目の満足度が上限なら尺度の頭打ち）、本人の効用は高いが総合値が悪い → 人物間集約（編集数が多く差が編集の罰の範囲なら編集の罰）、総合値が同じ → 同点規則。"
                  "FH は採点表がないので原因不明（FH の提案の理由は見ない）。選ばれなかった理由を他者への配慮とは読まない",
    "criteria": ["F1 事前の確認: F1 の巡 0 で X・Y の重点が決まり、CS2 の候補に改善の候補がある（選択の前）", "F2 3 対話が技術失敗・状態不一致なしに終了し、重点が決まり・改善機会があり・有効案が提示された人物・時点が 1 以上ある",
                 "F3 B の 2 対話の全ての試行で、段のつながりの検査 c1〜c11 を全て満たす", "F4 FH の対話の全ての試行で、FH に当てはまる検査（c1・c7・c8・c9・c10・c11）を満たし、I′ の記録・支援の記録・重みがない",
                 "F5 人物・時点ごとの記録（重点・有効期間・機会・選択の結果・他者の既充足・受容）が全ての試行・人物にあり、重点不明・配置のない試行も残す", "F6 改善機会があって改善しなかった人物・時点の全てに原因の区分がある（改善・選択差の発生は基準にしない）",
                 "F7 F2 の今回限りの優先が、述べた巡の試行で支援側の重みと評価側の重点の両方に現れ、次の有効案の後は両方とも消える", "F8 同じ縮尺の配置図（基準案と各提案）が各対話にあり、公開の数量と対応する"],
    "not_claimed": "人工的に固定した抽出と台本の反応による統合確認。改善の有無・方式の差は主張しない。実 LLM の発話・抽出・FH の提案での挙動は未確認",
}


def _sha(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def mock_conditions():
    """評価側の人工の必要条件（v20 の模擬の条件と同じ項目・しきい値。識別値は付け直す）。評価側の保存先に一度だけ書く。"""
    if not MOCK_COND.exists():
        src = V.load(M.OUT20 / "runs" / "pw-v20-20261222a" / "evaluator_only" / "v3" / "mock_eval_conditions.json")
        conds = [dict({k: c[k] for k in ("person", "item", "scope", "op", "threshold")}, id="EV" + "21-m-" + f"{c['person']}{i + 1}") for i, c in enumerate(src["conditions"])]
        M.write_once(MOCK_COND, {"version": "pw-mock-eval-conditions-v21", "author": "Claude（AI）", "source": "v20 の模擬の評価側の必要条件（v19 の C5 と同じ項目・しきい値）の写し。識別値は付け直した", "marker_ids": ["EV" + "21-m-"], "conditions": conds})
    return V.load(MOCK_COND)["conditions"]


def textmap():
    m = TU.textmap20()
    for sc in SCRIPTS_F.values():
        for ts in sc.values():
            for t in ts:
                if t.get("text"):
                    m[t["text"]] = t["evidence"]
    return m


def run_dialogue(args):
    name, script, method, run_dir = args
    run_dir = Path(run_dir)
    E = EN.env21("CS2")
    T_ = RN19.Transport19(RL13.TempLedger(run_dir / "ledgers" / f"{name}.jsonl"), R18.markers18(), max_attempts=2, budget=R19.BUDGET0)
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{name}.jsonl")
    keep = []
    tdir = run_dir / "tables"

    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        by = {c["cand_id"]: c for c in cands}
        rows = {x["cand_id"]: [int(x["geom"] > 0), x["unmet_total"], round(x["total"], 9), x["n_edits"], x["rank"]] + [round(x["per_person"][p]["U"], 9) for p in PERSONS] + [by[x["cand_id"]]["physical_key"]] for x in r["rows"]}
        sat = {x["cand_id"]: {p: {q: round(v, 6) for q, v in x["per_person"][p]["s"].items()} for p in PERSONS} for x in r["rows"] if x["cand_id"] == r["chosen"] or x["rank"] <= 3}
        tdir.mkdir(parents=True, exist_ok=True)
        with lzma.open(tdir / f"{name}_{cx['next_id']}.json.xz", "wt", encoding="utf-8") as f:
            json.dump({"next_id": cx["next_id"], "base_id": cx["base_id"], "fields": ["geom_violation", "unmet_total", "total", "n_edits", "rank", "U_X", "U_Y", "physical_key"], "rows": rows, "chosen": r["chosen"], "s_top": sat,
                       "weights": {p: cx["pms"][p].get("weights") for p in PERSONS}}, f, ensure_ascii=False)
        return None
    resp = {"P": rec.wrap("P", TU.persona_mock20(SCRIPTS_F[script])), "I": rec.wrap("I", R18.iprime_mock18(textmap())), "FH": rec.wrap("FH", R19.fh_mock19())}
    sup = EN.support21(E, keep=keep, row_hook=hook)
    cfg = EN.make_cfg21(E, name, method, run_dir, rec, resp, R18.MOCK_PRIVATE18, sup, max_proposals=6, condition="v21-focus-check")
    t0 = time.time()
    s = RN20.Runner20(cfg, T_).run()
    return name, {"terminated": s["terminated"], "sec": round(time.time() - t0, 1), "support_sec": [k_["sec"] for k_ in keep]}


def load_state(run_dir, name, method):
    return json.loads((Path(run_dir) / "states" / f"{name}_{method}_state.json").read_text(encoding="utf-8"))


def eval_attempt(args):
    """一つの試行の独立評価（重い: 参照の候補集合の列挙と測定）。"""
    name, method, k, run_dir, conds = args
    E = EN.env21("CS2")
    s = load_state(run_dir, name, method)
    a = s["attempt_log"][k]
    nid, base_id = a["proposal_id"], a["base"]
    props = {p["proposal_id"]: p for p in s["proposals"]}
    base_state = E["st0"] if base_id == "P000" else props[base_id]["state"]
    tr = (s.get("support_trace") or {}).get(nid) or {}
    named = (tr.get("candidate_set") or {}).get("named_ids") or []
    cands, _, meta = EN.enumerate21(E, None if base_id == "P000" else base_state, base_id, named)
    states = [CF.strip_variants(c["state"]) for c in cands]
    texts = [u for u in s["utterances"] if u.get("text")]
    focus = {p: E21.focus_public21(texts, p, k, s["attempt_log"][:k]) for p in PERSONS}
    Mz = E["measurer"]
    bs = CF.strip_variants(base_state)
    opp = E19.opportunity19(Mz, conds, bs, {"CS2_ref": states}, focus, {"CS2_ref": {"truncated": bool(meta["truncated"])}})
    prop = props.get(nid) or {}
    kind = KIND_OF.get(a["class"], "invalid")
    oc = E19.outcome19(Mz, conds, bs, {"kind": kind, "state": CF.strip_variants(prop["state"]) if prop.get("state") else None}, opp, "CS2_ref")
    improving = {}
    for p in PERSONS:
        o = opp["persons"][p]
        if o.get("evaluable") and o.get("cls") == "improve":
            fz = o["focus"]
            pb = E19.progress19(o["value_base"], fz)
            improving[p] = [c["cand_id"] for c, st in zip(cands, states) if (lambda v: v is not None and E19.progress19(v, fz) > pb + 1e-9)(Mz.value(st, fz["item"], fz.get("scope")))]
    return (name, k), {"attempt": nid, "base": base_id, "class": a["class"], "valid": a["valid"], "n_candidates": meta["n"], "set_hash": meta["set_hash"], "truncated": meta["truncated"], "enumerate_sec": meta["sec"], "cand_ids_has_chosen": prop.get("cand_id") in {c["cand_id"] for c in cands} if prop.get("cand_id") else None,
                       "chosen_cand_state_key": next((state_key(SW.State.from_json(c["state"])) for c in cands if c["cand_id"] == prop.get("cand_id")), None),
                       "focus": {p: {q: focus[p].get(q) for q in ("item", "scope", "direction", "validity", "category", "stated_round21", "carried21")} | {"window": focus[p]["window21"]["from_round"]} for p in PERSONS},
                       "opportunity": {p: {q: opp["persons"][p].get(q) for q in ("evaluable", "cls", "value_base", "others_satisfied_zero")} | {"n_improving": ((opp["persons"][p].get("sets") or {}).get("CS2_ref") or {}).get("n_improving"),
                                           "n_joint": ((opp["persons"][p].get("sets") or {}).get("CS2_ref") or {}).get("n_joint"), "n_others_satisfied": len(opp["persons"][p].get("others_satisfied") or [])} for p in PERSONS},
                       "outcome": {p: {q: oc["persons"][p].get(q) for q in ("outcome", "counted", "own_change", "value_base", "value_next", "others_kept_all", "disadvantaged")} | {"n_others_lost": len(oc["persons"][p].get("others_lost") or []),
                                       "n_own_conditions_lost": len(oc["persons"][p].get("own_conditions_lost") or [])} for p in PERSONS},
                       "conditions": {"n": len(oc["rows"]), "n_met_base": sum(1 for r in oc["rows"] if r["met_base"]), "n_met_next": sum(1 for r in oc["rows"] if r["met_next"]), "n_lost": sum(1 for r in oc["rows"] if r["lost_satisfied"]), "n_gained": sum(1 for r in oc["rows"] if r["gained"])},
                       "improving_cand_ids": improving, "eval_detail": {"opportunity_signature": opp["signature"], "condition_rows": oc["rows"]}}


def chain_checks(s, k, ev, run_dir, method):
    E = EN.env21("CS2")
    a = s["attempt_log"][k]
    nid, base_id = a["proposal_id"], a["base"]
    props = {p["proposal_id"]: p for p in s["proposals"]}
    prop = props.get(nid) or {}
    utts_k = [u for u in s["utterances"] if u["round"] == k]
    texts_upto = {u["utterance_id"] for u in s["utterances"] if u.get("text") and u["round"] <= k}
    tr = (s.get("support_trace") or {}).get(nid) or {}
    c = {}
    c["c1"] = bool(utts_k) and all(u["utterance_id"] == f"round{k}-{u['person']}" and (u.get("about") or "P000") == base_id for u in utts_k)
    ip = {uid: v for uid, v in s["iprime"].items() if uid.startswith(f"round{k}-")}
    if method == "B":
        c["c2"] = {u["utterance_id"] for u in utts_k if u.get("text")} == set(ip) and all(v.get("base") == base_id for v in ip.values())
        c["c3"] = (tr.get("plan") or [{}])[-1].get("base_id") == base_id and {x["utterance_id"] for x in tr.get("interpretation") or []} == texts_upto
        recs = [r for p in PERSONS for r in (tr.get("records_export") or {}).get(p) or [] if isinstance(r, dict)]
        used = {uid for r in recs for uid in (r.get("utterance_ids") or ([r["utterance_id"]] if r.get("utterance_id") else []))}
        c["c4"] = bool(recs) and used <= texts_upto
        c["c5"] = bool((tr.get("weights") or {}).get("B")) and (tr.get("conditions_at_choice") or {}).get("B") is not None if a["valid"] else True
        cs_ = tr.get("candidate_set") or {}
        c["c6"] = cs_.get("cs") == "CS2" and cs_.get("base_id") == base_id and (tr.get("candidates") or {}).get("n") == ev["n_candidates"] and (tr.get("candidates") or {}).get("set_hash") == ev["set_hash"] if a["class"] in ("proposed", "no_change") else True
        c["c7"] = (ev["cand_ids_has_chosen"] is True and ev["chosen_cand_state_key"] == prop.get("state_key") == state_key(SW.State.from_json(prop["state"])) and (prop.get("apply_check") or {}).get("ok") is not False) if a["class"] == "proposed" else True
    else:
        c["no_iprime_support_weights"] = not s["iprime"] and not s.get("support_trace")
        c["c7"] = (prop.get("state_key") == state_key(SW.State.from_json(prop["state"])) and bool(prop.get("ops"))) if a["class"] == "proposed" else True
    if prop.get("state"):
        img = prop.get("image") or {}
        ip_ = Path(run_dir) / img.get("path", "x")
        q = EN.quantities21(E)(prop["state"])
        c["c8"] = (img.get("layout_ref") or {}).get("state_key") == prop.get("state_key") and (img.get("layout_ref") or {}).get("env_key") == E["env_key"] and ip_.exists() and hashlib.sha256(ip_.read_bytes()).hexdigest() == img.get("sha256") and q == prop.get("public_quantities")
    else:
        c["c8"] = True
    nxt = [u for u in s["utterances"] if u["round"] == k + 1]
    lv_after = nid if a["valid"] else (base_id if base_id != "P000" else None)
    c["c9"] = all((s["delivery"].get(u["utterance_id"]) or {}).get("latest_valid") == (lv_after or "P000") for u in nxt) and all(A21.reaction_class21(u, s["attempt_log"]) not in ("accept_not_yet_presented", "accept_unknown_target") for u in nxt)
    c["c10"] = A21.termination_check21({"utterances": s["utterances"], "attempt_log": s["attempt_log"], "proposals": s["proposals"], "terminated": s["terminated"]}, PERSONS)["consistent"]
    c["c11"] = ev["attempt"] == nid and ev["base"] == base_id and ev["class"] == a["class"]
    return c


def causes(name, method, k, ev, run_dir, s):
    """改善機会があって改善しなかった人物・時点の原因の区分。"""
    out = {}
    nid = ev["attempt"]
    tab = None
    tp = Path(run_dir) / "tables" / f"{name}_{nid}.json.xz"
    if tp.exists():
        tab = json.load(lzma.open(tp, "rt", encoding="utf-8"))
    tr = (s.get("support_trace") or {}).get(nid) or {}
    for p in PERSONS:
        o, c = ev["opportunity"][p], ev["outcome"][p]
        if not (o["evaluable"] and o["cls"] == "improve" and (o["n_improving"] or 0) > 0 and ev["valid"]) or c.get("own_change") == "improved":
            continue
        if method != "B" or tab is None:
            out[p] = {"cause": "原因不明", "why": "FH は採点表がない（提案の理由は見ない）" if method != "B" else "採点表がない"}
            continue
        rows, ch = tab["rows"], tab["chosen"]
        imp = [cid for cid in ev["improving_cand_ids"].get(p, []) if cid in rows]
        iu = 5 + PERSONS.index(p)
        if not imp:
            out[p] = {"cause": "候補不足", "why": "採点表に改善の候補がない"}
            continue
        ok = [cid for cid in imp if rows[cid][0] == 0]
        if not ok:
            out[p] = {"cause": "候補不足", "why": "改善の候補が全て幾何違反", "n_improving": len(imp)}
            continue
        best = min(ok, key=lambda cid: rows[cid][4])
        rb, rc = rows[best], rows[ch]
        info = {"n_improving": len(imp), "n_improving_feasible": len(ok), "best_improving": {"rank": rb[4], "unmet": rb[1], "total": rb[2], "n_edits": rb[3], "U_own": rb[iu]}, "chosen": {"rank": rc[4], "unmet": rc[1], "total": rc[2], "n_edits": rc[3], "U_own": rc[iu]}}
        fz_item = ev["focus"][p]["item"]
        s_ch = ((tab.get("s_top") or {}).get(ch) or {}).get(p) or {}
        if rb[1] > rc[1]:
            cause, why = "未達数", "最上位の改善候補は、選ばれた候補より未達の達成条件が多い"
        elif rb[iu] <= rc[iu] + 1e-12:
            capped = any(k_.startswith(fz_item) and v >= 1.0 - 1e-9 for k_, v in s_ch.items())
            cause, why = ("尺度の頭打ち", "重点の項目の満足度が選ばれた候補で上限") if capped else ("人物別効用", "最上位の改善候補での本人の効用が、選ばれた候補以下（重み・他の項目の満足度）")
        elif abs(rb[2] - rc[2]) < 1e-12:
            cause, why = "同点規則", "総合値が同じ"
        elif rb[3] > rc[3]:
            cause, why = "人物間集約", "本人の効用は高いが総合値が悪い（編集数も多い。編集の罰と人物間の集約を分けていない）"
        else:
            cause, why = "人物間集約", "本人の効用は高いが、人物間の集約の後の総合値が悪い"
        out[p] = dict(info, cause=cause, why=why)
    return out


def cmd_focus(a):
    M.conditions("V21-6_focus", COND)
    with M.Unit("V21-6_focus", files=FILES_F, impl_files=IMPL_F, implemented="重点希望つきの模擬対話の統合確認（env21 の CS2・support21 の採点表の記録・evaluate21・accept21）") as u:
        from multiprocessing import Pool
        crit, out = {}, {}
        conds = mock_conditions()
        if TMP6.exists():
            shutil.rmtree(TMP6)
        base = TMP6 / "main"
        # 事前の確認（選択の前）: F1 の巡 0・基準案 P000
        E = EN.env21("CS2")
        t0 = time.time()
        cands0, _, m0 = EN.enumerate21(E)
        st0s = [CF.strip_variants(c["state"]) for c in cands0]
        texts0 = [{"utterance_id": f"round0-{p}", "person": p, "round": 0, "text": SCRIPTS_F["F1"][p][0]["text"]} for p in PERSONS]
        f0 = {p: E21.focus_public21(texts0, p, 0, []) for p in PERSONS}
        o0 = E19.opportunity19(E["measurer"], conds, CF.strip_variants(E["st0"]), {"CS2_ref": st0s}, f0, {"CS2_ref": {"truncated": bool(m0["truncated"])}})
        out["pre_check"] = {"n_candidates": m0["n"], "focus": {p: {q: f0[p].get(q) for q in ("item", "category", "validity")} for p in PERSONS},
                            "opportunity": {p: {"cls": o0["persons"][p].get("cls"), "n_improving": ((o0["persons"][p].get("sets") or {}).get("CS2_ref") or {}).get("n_improving")} for p in PERSONS}, "sec": round(time.time() - t0, 1)}
        crit[COND["criteria"][0]] = all(out["pre_check"]["focus"][p]["item"] and (out["pre_check"]["opportunity"][p]["n_improving"] or 0) > 0 for p in PERSONS)
        u.save("v6/v6_pre_check.json", M.head("V21-6_focus", "pre_check_before_selection", FILES_F, **out["pre_check"]))
        # 対話
        with Pool(min(a.procs, 3)) as pool:
            res = dict(pool.imap_unordered(run_dialogue, [(n, sc, m, str(base)) for n, sc, m in DIALOGUES], chunksize=1))
        states = {n: load_state(base, n, m) for n, _, m in DIALOGUES}
        tasks = [(n, m, k, str(base), conds) for n, _, m in DIALOGUES for k in range(len(states[n]["attempt_log"]))]
        with Pool(min(a.procs, len(tasks))) as pool:
            evs = dict(pool.imap_unordered(eval_attempt, tasks, chunksize=1))
        dl, pt_rows, detail = {}, [], {}
        for n, sc, m in DIALOGUES:
            s = states[n]
            rows = []
            for k in range(len(s["attempt_log"])):
                ev = evs[(n, k)]
                ch = chain_checks(s, k, ev, base, m)
                cz = causes(n, m, k, ev, base, s)
                tr = (s.get("support_trace") or {}).get(ev["attempt"]) or {}
                acc = {r["person"]: r["class"] for r in A21.acceptance_rows21({"utterances": s["utterances"], "attempt_log": s["attempt_log"]}) if r["round"] == k + 1}
                rows.append({"attempt": ev["attempt"], "round": k, "base": ev["base"], "class": ev["class"], "valid": ev["valid"], "n_candidates": ev["n_candidates"], "truncated": ev["truncated"], "chain": ch, "chain_all": all(ch.values()),
                             "weights_B": (tr.get("weights") or {}).get("B"), "situational_applied": {p: bool((((tr.get("effective_this_turn") or {}).get(p) or {}).get("used_in_selection") or {}).get("situational_applied")) for p in PERSONS} if tr else None,
                             "ops_text": (next((p for p in s["proposals"] if p["proposal_id"] == ev["attempt"]), {}) or {}).get("ops_text") or (next((p for p in s["proposals"] if p["proposal_id"] == ev["attempt"]), {}) or {}).get("public_changes"),
                             "public_quantities": {q: v["value"] for q, v in ((next((p for p in s["proposals"] if p["proposal_id"] == ev["attempt"]), {}) or {}).get("public_quantities") or {}).items()},
                             "focus": ev["focus"], "opportunity": ev["opportunity"], "outcome": ev["outcome"], "conditions": ev["conditions"], "next_reactions": acc, "causes": cz})
                for p in PERSONS:
                    pt_rows.append({"dialogue": n, "method": m, "attempt": ev["attempt"], "person": p, "focus_item": ev["focus"][p]["item"], "focus_category": ev["focus"][p]["category"], "validity": ev["focus"][p]["validity"], "window_from": ev["focus"][p]["window"],
                                    "evaluable": ev["opportunity"][p]["evaluable"], "cls": ev["opportunity"][p]["cls"], "n_improving": ev["opportunity"][p]["n_improving"], "n_joint": ev["opportunity"][p]["n_joint"], "valid_proposal": ev["valid"],
                                    "outcome": ev["outcome"][p]["outcome"], "own_change": ev["outcome"][p].get("own_change"), "others_kept_all": ev["outcome"][p].get("others_kept_all"), "next_reaction": acc.get(p), "cause": (cz.get(p) or {}).get("cause")})
                detail[f"{n}|{ev['attempt']}"] = ev["eval_detail"]
            dl[n] = {"method": m, "script": sc, "terminated": (s["terminated"] or {}).get("reason"), "n_attempts": len(rows), "attempts": rows, "sec": res[n]["sec"], "support_sec": res[n]["support_sec"],
                     "termination_check": A21.termination_check21({"utterances": s["utterances"], "attempt_log": s["attempt_log"], "proposals": s["proposals"], "terminated": s["terminated"]}, PERSONS),
                     "utterances": [{"utterance_id": x["utterance_id"], "text": x.get("text"), "reaction": x.get("reaction_choice"), "to": x.get("reaction_to")} for x in s["utterances"]]}
        out["dialogues"] = dl
        out["person_time"] = pt_rows
        u.save_eval("v6/v6_eval_detail.json", M.head("V21-6_focus", "evaluator_detail", FILES_F, detail=detail))
        hit = [r for r in pt_rows if r["focus_item"] and (r["n_improving"] or 0) > 0 and r["valid_proposal"]]
        crit[COND["criteria"][1]] = all(v["terminated"] == "all_explicit_accept" for v in dl.values()) and len(hit) >= 1
        crit[COND["criteria"][2]] = all(r["chain_all"] and set(r["chain"]) >= {"c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "c11"} for n, v in dl.items() if v["method"] == "B" for r in v["attempts"])
        crit[COND["criteria"][3]] = all(r["chain_all"] and r["chain"].get("no_iprime_support_weights") for n, v in dl.items() if v["method"] == "FH" for r in v["attempts"])
        n_exp = sum(v["n_attempts"] for v in dl.values()) * len(PERSONS)
        crit[COND["criteria"][4]] = len(pt_rows) == n_exp and all(r["focus_category"] and r["outcome"] for r in pt_rows)
        need = [r for r in pt_rows if r["focus_item"] and r["cls"] == "improve" and (r["n_improving"] or 0) > 0 and r["valid_proposal"] and r["own_change"] != "improved"]
        crit[COND["criteria"][5]] = all(r["cause"] in CAUSES for r in need)
        f2 = dl["F2_this_turn_B"]["attempts"]
        r1, r2 = next((r for r in f2 if r["round"] == 1), None), next((r for r in f2 if r["round"] == 2), None)
        out["F2_this_turn"] = {"round1": {"support_situational_X": (r1 or {}).get("situational_applied", {}).get("X") if r1 else None, "eval_focus_X": (r1 or {}).get("focus", {}).get("X") if r1 else None, "weights_B_X": ((r1 or {}).get("weights_B") or {}).get("X") if r1 else None},
                               "round2": {"support_situational_X": (r2 or {}).get("situational_applied", {}).get("X") if r2 else None, "eval_focus_X": (r2 or {}).get("focus", {}).get("X") if r2 else None} if r2 else "対話が巡 2 の試行の前に終了（全員受容）"}
        ok7 = bool(r1) and out["F2_this_turn"]["round1"]["support_situational_X"] is True and (out["F2_this_turn"]["round1"]["eval_focus_X"] or {}).get("item") == "covered_seats" and (out["F2_this_turn"]["round1"]["eval_focus_X"] or {}).get("validity") == "this_turn"
        if r2:
            ok7 = ok7 and out["F2_this_turn"]["round2"]["support_situational_X"] is False and (out["F2_this_turn"]["round2"]["eval_focus_X"] or {}).get("item") is None
        crit[COND["criteria"][6]] = ok7
        # 同じ縮尺の配置図（基準案と各提案）を run に写す
        figs = {}
        for n, sc, m in DIALOGUES:
            s = states[n]
            fl = []
            src0 = base / s.get("initial_image_path", "") if s.get("initial_image_path") else None
            for p in s["proposals"]:
                img = p.get("image") or {}
                if img.get("path") and (base / img["path"]).exists():
                    dst = M.RUN21 / "figures" / "v6" / f"{n}_{p['proposal_id']}.png"
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if not dst.exists():
                        shutil.copyfile(base / img["path"], dst)
                    fl.append({"proposal_id": p["proposal_id"], "path": f"figures/v6/{dst.name}", "sha16": img["sha256"][:16], "size": [img.get("width_px"), img.get("height_px")], "view": (img.get("view") or {}).get("view_id"), "quantities_line": bool(img.get("quantities_line"))})
            p0 = sorted((base / "images" / n).glob("P000_*.png"))
            if p0:
                dst = M.RUN21 / "figures" / "v6" / f"{n}_P000.png"
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    shutil.copyfile(p0[0], dst)
                fl.insert(0, {"proposal_id": "P000", "path": f"figures/v6/{dst.name}"})
            figs[n] = fl
        out["figures"] = figs
        crit[COND["criteria"][7]] = all(len(v) >= 2 and v[0]["proposal_id"] == "P000" and len({tuple(x["size"]) for x in v[1:]}) == 1 for v in figs.values())
        out["summary"] = {"n_person_time": len(pt_rows), "n_focus_determined": sum(1 for r in pt_rows if r["focus_item"]), "n_focus_opportunity_valid": len(hit), "n_improved": sum(1 for r in hit if r["own_change"] == "improved"),
                          "n_not_improved_with_opportunity": len(need), "causes": {c: sum(1 for r in need if r["cause"] == c) for c in CAUSES if any(r["cause"] == c for r in need)},
                          "others_kept_all_when_counted": sum(1 for r in pt_rows if r["others_kept_all"]), "note": "改善・選択差の発生は基準にしていない。件数は 3 対話の台本と模擬の応答に依存する"}
        u.criteria = crit
        u.save("v6/v6_focus.json", M.head("V21-6_focus", "focus_chain_and_evaluation", FILES_F, criteria=crit, **out))
        u.findings = [f"人物・時点 {len(pt_rows)}（重点が決まった {out['summary']['n_focus_determined']}、重点・機会・有効案 {len(hit)}、改善 {out['summary']['n_improved']}）", f"未反映の原因 {out['summary']['causes']}"]
        u.unverified = ["実 LLM の発話での重点の判定（語の規則）", "FH の未反映の原因（採点表がない）", "方式 A・E", "1 班×5 班の本人役の発話"]
    M.show(crit)
    print(json.dumps({"pre_check": out["pre_check"], "summary": out["summary"], "F2": out["F2_this_turn"], "person_time": pt_rows, "chains": {n: [(r["attempt"], r["chain_all"], [k_ for k_, v_ in r["chain"].items() if not v_]) for r in v["attempts"]] for n, v in dl.items()},
                      "causes": {n: [(r["attempt"], r["causes"]) for r in v["attempts"] if r["causes"]] for n, v in dl.items()}}, ensure_ascii=False, default=str)[:7000])


COND_B = {
    "request": "【6】・【3】（一時的な優先の有効期間）。PH21-6",
    "purpose": "V21-6 の基準 F7 の後半（次の有効案の後は、今回限りの優先が支援側と評価側の両方で消える）は、F2 の対話が巡 2 の試行の前に全員受容で終わり、実際には観察していなかった（F7 は前半だけで合格になっている。判定は変えない）。"
               "巡 2 にも試行がある台本で、同じ対話・同じ提案試行で後半を確かめる",
    "dialogue": {"name": "F3_this_turn_continue_B", "script": "F3: 巡 1 で X が今回限りの優先（中央の芝生より屋根の下の席）、巡 2 は両者とも変更要求、巡 3 で受容", "method": "B", "env": "env21 の CS2・support21・pipeline21（V21-6 と同じ）"},
    "criteria": ["G1 対話が技術失敗・状態不一致なしに終了し、巡 1 と巡 2 の試行がある", "G2 巡 1 の試行（述べた巡）で、支援側の今回限りの重みが X に適用され、評価側の X の重点が今回限りの屋根の下の席になる",
                 "G3 巡 1 の試行が有効案で、巡 2 の試行では、支援側の今回限りの重みが X に適用されず、評価側の X の重点が巡 1 の今回限りの発話に基づかない", "G4 全ての試行で段のつながりの検査 c1〜c11 を満たす"],
    "not_claimed": "台本と模擬の抽出による確認。巡 1 の試行が有効案にならない場合は、有効期間が続くのが期待で、G3 は当てはまらない（その場合は不合格として残す）",
}


def cmd_focus_b(a):
    M.conditions("V21-6b_this_turn_expiry", COND_B)
    with M.Unit("V21-6b_this_turn_expiry", files=FILES_F, impl_files=IMPL_F, implemented="今回限りの優先の失効の統合確認（補足）") as u:
        from multiprocessing import Pool
        conds = mock_conditions()
        base = TMP6 / "supp"
        if base.exists():
            shutil.rmtree(base)
        name, method = "F3_this_turn_continue_B", "B"
        _, res = run_dialogue((name, "F3", method, str(base)))
        s = load_state(base, name, method)
        tasks = [(name, method, k, str(base), conds) for k in range(len(s["attempt_log"]))]
        with Pool(min(a.procs, len(tasks))) as pool:
            evs = dict(pool.imap_unordered(eval_attempt, tasks, chunksize=1))
        rows, detail = [], {}
        for k in range(len(s["attempt_log"])):
            ev = evs[(name, k)]
            ch = chain_checks(s, k, ev, base, method)
            tr = (s.get("support_trace") or {}).get(ev["attempt"]) or {}
            rows.append({"attempt": ev["attempt"], "round": k, "base": ev["base"], "class": ev["class"], "valid": ev["valid"], "n_candidates": ev["n_candidates"], "chain": ch, "chain_all": all(ch.values()), "weights_B": (tr.get("weights") or {}).get("B"),
                         "situational_applied": {p: bool((((tr.get("effective_this_turn") or {}).get(p) or {}).get("used_in_selection") or {}).get("situational_applied")) for p in PERSONS} if tr else None,
                         "focus": ev["focus"], "opportunity": ev["opportunity"], "outcome": ev["outcome"]})
            detail[f"{name}|{ev['attempt']}"] = ev["eval_detail"]
        r1, r2 = next((r for r in rows if r["round"] == 1), None), next((r for r in rows if r["round"] == 2), None)
        fx1, fx2 = ((r1 or {}).get("focus") or {}).get("X") or {}, ((r2 or {}).get("focus") or {}).get("X") or {}
        crit = {COND_B["criteria"][0]: (s["terminated"] or {}).get("reason") == "all_explicit_accept" and bool(r1) and bool(r2),
                COND_B["criteria"][1]: bool(r1) and (r1["situational_applied"] or {}).get("X") is True and fx1.get("item") == "covered_seats" and fx1.get("validity") == "this_turn",
                COND_B["criteria"][2]: bool(r1) and bool(r2) and r1["valid"] is True and (r2["situational_applied"] or {}).get("X") is False and not (fx2.get("validity") == "this_turn" and 1 in (fx2.get("stated_round21") or [])),
                COND_B["criteria"][3]: all(r["chain_all"] for r in rows)}
        u.criteria = crit
        u.save_eval("v6/v6b_eval_detail.json", M.head("V21-6b_this_turn_expiry", "evaluator_detail", FILES_F, detail=detail))
        u.save("v6/v6b_this_turn_expiry.json", M.head("V21-6b_this_turn_expiry", "this_turn_priority_expiry_in_one_dialogue", FILES_F, criteria=crit, terminated=(s["terminated"] or {}).get("reason"), attempts=rows, sec=res["sec"], support_sec=res["support_sec"],
                                                    utterances=[{"utterance_id": x["utterance_id"], "text": x.get("text"), "reaction": x.get("reaction_choice"), "to": x.get("reaction_to")} for x in s["utterances"]]))
        u.findings = [f"巡 1: 支援 {((r1 or {}).get('situational_applied') or {}).get('X')}・評価 {fx1.get('item')}／巡 2: 支援 {((r2 or {}).get('situational_applied') or {}).get('X')}・評価 {fx2.get('item')}"]
    M.show(crit)
    print(json.dumps([{q: r[q] for q in ("attempt", "round", "class", "valid", "situational_applied", "weights_B", "focus", "chain_all")} for r in rows], ensure_ascii=False, default=str)[:3500])


COMMANDS = {"focus": cmd_focus, "focus_b": cmd_focus_b}
