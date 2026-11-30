"""今回配置への明示的評価（current_edit）の扱いを、同じ固定入力で比べる（APIを呼ばない、更新式は変えない）。

O0 要件どおり（v9・12の記述）: 同じ episode の関連する採用編集で、一般の重みを更新（以後のセッションで使う）
O1 課題内に限定: 同じ条件・同じ式で更新するが、課題用の状態へ入れる（課題終了で失効）
O2 利用しない（v10）: 記録・監査だけ。後続には使わない
真意は発話だけでは決まらないので、後続の任せる依頼を「続く好み」「この配置だけ（後続では好みなし＝最小変更がよい）」の両方で評価する。
O1 は code の規則ではなく、記録した採用入力への範囲の付け替えで再生する（根拠の episode・状態は変えない）。
"""
import copy
import csv
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import layouts                                             # noqa: E402
from dialogue_metrics import ambiguous_quality                              # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config                   # noqa: E402
from plaza_backend.learners import make_learner                              # noqa: E402
from plaza_backend.planner import PlanError, site_diagonal                   # noqa: E402
from plaza_backend.session import SessionService                             # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
V9 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json")
B1, B2 = ["bench-001"], ["bench-002"]
AP, RT, CC = ({"action": "approach", "reference_type_id": "tree"}, {"action": "retreat", "reference_type_id": "tree"}, {"action": "clear_center"})
MV = {"action": "move_delta", "delta_m": {"x": 1.0, "z": 0.0}}
S, C = "shade_proximity", "central_openness"
# 名前: (発話の例, 手順 [(発話だけ/操作, …)], 評価の特徴)
CASES = {
    "C1 評価→関連編集を採用": ("この配置は木から遠すぎる → このベンチを木へ近づけて → 採用", [("ev", S, 1), ("ed", AP, "accept")], S),
    "C2 評価→無関係な移動を採用": ("この配置は木から遠すぎる → 少し右へ → 採用", [("ev", S, 1), ("ed", MV, "accept")], S),
    "C3 評価→関連編集を却下": ("この配置は木から遠すぎる → 木へ近づけて → 却下", [("ev", S, 1), ("ed", AP, "reject")], S),
    "C4 評価と逆向きの編集を採用": ("この配置は木から遠すぎる → 木から離して → 採用", [("ev", S, 1), ("ed", RT, "accept")], S),
    "C5 中央の評価→中央を空けて採用": ("この配置は中央が狭い → 中央を空けて → 採用", [("ev", C, 1), ("ed", CC, "accept")], C),
    "C6 評価→採用の後、別 episode で関連編集": ("（C1 の後）さらに木へ近づけて → 採用", [("ev", S, 1), ("ed", AP, "accept"), ("ed_small", AP, "accept")], S),
}


def record(scene, steps, tmp):
    """提案が学習状態に左右されないよう、好み利用なしで記録を1回作る。"""
    svc = SessionService(copy.deepcopy(V9), tmp)
    sid = svc.create_session(copy.deepcopy(scene), learner_id="explicit_retained_delta", selection_condition="no_preference")["session_id"]
    for st in steps:
        rev = svc.state(sid)["scene"]["scene_revision"]
        if st[0] == "ev":
            svc.propose(sid, {"base_scene_revision": rev, "utterance": "x", "selected_ids": [],
                              "structured_evidence": [{"feature_id": st[1], "polarity": st[2], "scope": "current_edit"}]})
        else:
            r = svc.propose(sid, {"base_scene_revision": rev, "utterance": "x", "selected_ids": B1,
                                  "intent": {**st[1], "resolved_target_ids": B1, "small": st[0] == "ed_small"}})
            if r["status"] != "proposed":
                raise PlanError((r.get("error") or {}).get("code") or r["status"], "")
            svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": st[2]})
    return svc, sid


def weights(inputs, option, lc):
    ln = make_learner("explicit_retained_delta", lc)
    w, log = {S: 0.0, C: 0.0}, []
    for inp in inputs:
        w, au, _ = ln.step(w, inp, None)
        log.append([d["decision"] for d in au["evidence_decisions"]])
    zero = {S: 0.0, C: 0.0}
    return {"O0 要件どおり": (w, w), "O1 課題内": (w, zero), "O2 利用しない(v10)": (zero, zero)}[option], log


def main():
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        n = 0
        for lay in layouts():
            for name, (utt, steps, f) in CASES.items():
                n += 1
                try:
                    svc, sid = record(lay["scene"], steps, f"{tmp}/{n}")
                    st = svc.state(sid)
                    it = svc.interpreter.interpret(st["scene"], None, [], {"action": "relocate", "resolved_target_ids": B2})
                    cands, _, _ = svc.planner.generate(st["scene"], it["edit"])
                except PlanError as e:
                    rows.append({"layout": lay["layout_id"], "case": name, "status": f"not_run:{e.code}"})
                    continue
                inputs = st["preference_state"]["learning_inputs"]
                cr = [{"candidate_id": c["candidate_id"], "features": c["features"]["values_by_id"], "moved_m": c["moved_m"]} for c in cands]
                diag = site_diagonal(st["scene"])
                pick = lambda w: svc.planner.rank(cands, w)[0]["candidate_id"]
                mv = {c["candidate_id"]: c["moved_m"] for c in cands}
                zero = {S: 0.0, C: 0.0}
                for opt in ("O0 要件どおり", "O1 課題内", "O2 利用しない(v10)"):
                    (wi, wa), log = weights(inputs, opt, V9["learner"])
                    for when, w in (("同じ課題", wi), ("課題終了後", wa)):
                        cid = pick(w)
                        rows.append({"layout": lay["layout_id"], "case": name, "status": "ok", "option": opt, "when": when,
                                     "w": round(w[f], 5), "decisions": str(log), "changed": int(cid != pick(zero)),
                                     "gap_if_lasting": ambiguous_quality({S: float(f == S), C: float(f == C)}, cr, cid, diag)["gap"],
                                     "gap_if_lasting_none": ambiguous_quality({S: float(f == S), C: float(f == C)}, cr, pick(zero), diag)["gap"],
                                     "extra_move_if_only_here_m": round(mv[cid] - mv[pick(zero)], 3)})
    out = ROOT / "doc" / "research" / "pre_D" / "current_edit_compare.csv"
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    agg = defaultdict(list)
    for r in rows:
        if r["status"] == "ok":
            agg[(r["case"], r["when"], r["option"])].append(r)
    m = lambda rs, k: round(sum(r[k] for r in rs) / len(rs), 3)
    for k, rs in agg.items():
        print(k, f"n{len(rs)} w≠0 {sum(abs(r['w']) >= 1e-3 for r in rs)} 変化 {sum(r['changed'] for r in rs)} 続く好みなら gap {m(rs, 'gap_if_lasting')}（なし {m(rs, 'gap_if_lasting_none')}） この配置だけなら余分な移動 {m(rs, 'extra_move_if_only_here_m')}m", rs[0]["decisions"])
    print([r for r in rows if r["status"] != "ok"])


main()
