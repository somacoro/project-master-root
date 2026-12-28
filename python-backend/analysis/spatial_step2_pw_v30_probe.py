"""pw-dev-v30: 比較・譲歩の適用の経路に、落ちる・残り続ける・記録されない箇所があるかを、v29 の本体（変更なし）に人工の応答を通して確かめる。人工の発話で、実 LLM の抽出精度の確認ではない。送信しない。
器として v29 の 1 班×3 班の公開の案の列（P001〜P003 の配置）だけを借りる。発話と応答は全て人工。"""
import json, os, sys
from pathlib import Path
os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
_A = sys.argv[:]; sys.argv = sys.argv[:1]
import spatial_step2_pw_v29_sim as SM
import spatial_step2_pw_v29_script as SC
from spatial_step2_pw_v18_run import mk
from plaza_backend.consensus_w29 import downstream29 as DS, pipeline29 as PL, records29 as RC, criteria29 as CR, weights29 as W
sys.argv = _A
PW = HERE.parents[1] / "doc/research/spatial_consensus/step2_v2/pref_weights"
HOST = json.load(open(PW / "v29/runs/nd29-d3-20261224a/states/N1x3_v29_B_state.json", encoding="utf-8"))
ev, LB, N, C = SC.ev, SC.LB, SC.N, SC.C
CMP = lambda t, span, a, b, p, form="explicit", **k: mk(type=t, span=span, item=None, scope=N, persistence=p, comparison={"preferred": a, "over": b, "form": form}, **k)
CON = lambda span, a, b, p, cond: mk(type="conditional_concession", span=span, item=None, scope=N, persistence=p, comparison={"preferred": a, "over": b, "form": "indirect"}, concession={"decrease_of": b, "magnitude_word": None}, condition_text=cond)


def run(turns, upto, mods=(PL, RC, CR)):
    """turns: {(巡, 人): (本文, [根拠])}。戻り値: 第 upto+1 案を選ぶ時点の記録（store）と、解釈の行。mods: 使う版の (pipeline, records, criteria)。"""
    pl, rc, _ = mods
    us, outs = [], {}
    for (r, p), (text, evs) in sorted(turns.items()):
        u = f"round{r}-{p}"
        us.append({"utterance_id": u, "person": p, "round": r, "about": f"P{r:03d}", "text": text})
        outs[u] = {"evidence": evs}
    st = {"utterances": us, "proposals": HOST["proposals"]}
    box, cls = [], [k for k in vars(pl) if k.startswith("RecordStore") and k not in ("RecordStore19",)][0]
    s0 = getattr(pl, cls)

    class Store(s0):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            box.append(self)
    ds = sys.modules[pl.__name__.replace("pipeline", "downstream")]
    fn = [getattr(ds, k) for k in vars(ds) if k.startswith("run_downstream")][0]
    try:
        setattr(pl, cls, Store)
        E = SM.EN.env21("CS2")
        ex = {k: v for k, v in dict(stage29="D3", lam29=0.25).items()}
        rec = fn(E, SM.EN.KB.INT12, st, outs, upto=upto, select=False, rules26=SM.RULES26, rules28=SM.RULES28, selection_rule="2", **ex)
    finally:
        setattr(pl, cls, s0)
    return box[-1], rec


VAL = {"lawn_area": 727.5, "seats": 6.0, "rest_seats": 6.0, "table_count": 1.0, "event_area": 700.0, "surf_paved": 100.0, "planted_trees": 2.0, "social_spots": 0.0}


def view(store, p, base, mods=(PL, RC, CR), b_kw=None):
    _, rc, cr = mods
    val = lambda pid, item, scope: VAL.get(item)
    built = (getattr(rc, "build_all29", None) or RC.build_all29)(store, [p], base, val, {})[p] if b_kw is None else rc.build_all30(store, [p], base, val, {})[p]
    og = store.op_goals_active(base)
    add, ops = cr.op_criteria29(p, built, og, lambda i, s: VAL.get(i))
    crits = built["criteria"] + add
    fn = getattr(rc, "comparisons30", None) or rc.comparisons29
    comps, pm = fn(store, p, base, {c["parent"] for c in crits}) if hasattr(rc, "comparisons30") else fn(store, p, base)
    items = sorted({c["parent"] for c in crits})
    b = W.base_weights(items, comps, store.settings)
    return {"items": items, "criteria": [{k: c.get(k) for k in ("item", "scope_key", "type", "relief_if", "this_turn")} for c in crits], "comparisons_passed": comps, "b": b["b"], "K": b["K"], "n_hyp": b["n_hypotheses"], "applied": b["applied"], "set_aside": b["set_aside"],
            "situational_in_record": [(e["comparison"]["preferred"], e["comparison"]["over"], e["base_proposal_id"]) for e in store.p[p].lists["situational"]], "concessions": built["concessions"]}


X0 = ("中央は広い芝生にしてほしいです。", [ev("wish", "lawn_area", "中央は広い芝生にしてほしい", "+", C)])
CASES = {
 "P1 当巡の優先が、今回だけの依頼の項目を含む": ({(0, "X"): X0, (1, "X"): ("今回は芝生よりも机を優先して、机を置いてほしいです。", [ev("op_request", "table_count", "机を置いてほしい", "+", None, "this_turn"), CMP("situational_priority", "今回は芝生よりも机を優先して", "table_count", "lawn_area", "this_turn")])}, 1),
 "P1b 対照: 机の希望が継続の時": ({(0, "X"): X0, (1, "X"): ("今回は芝生よりも机を優先して、机を置いてほしいです。", [ev("wish", "table_count", "机を置いてほしい", "+"), CMP("situational_priority", "今回は芝生よりも机を優先して", "table_count", "lawn_area", "this_turn")])}, 1),
 "P1c 対照: 継続の比較で、机は今回だけの依頼": ({(0, "X"): X0, (1, "X"): ("芝生よりも机を重視したいです。机を置いてほしいです。", [ev("op_request", "table_count", "机を置いてほしい", "+", None, "this_turn"), CMP("importance_comparison", "芝生よりも机を重視したい", "table_count", "lawn_area", "persistent")])}, 1),
 "P2 譲歩の後に、維持を言い直す": ({(0, "X"): X0, (1, "X"): ("芝生はこのまま残したいです。", [ev("wish", "lawn_area", "芝生はこのまま残したい", "maintain", C)]),
     (2, "X"): ("席が増えるなら芝生は少し減ってもいいです。", [CON("席が増えるなら芝生は少し減ってもいい", "seats", "lawn_area", "conditional", "席が増えるなら")]), (3, "X"): ("やっぱり芝生はこのまま残したいです。", [ev("wish", "lawn_area", "やっぱり芝生はこのまま残したい", "maintain", C, change_marker=True)])}, 3),
 "P3 比較の相手が評価項目にない": ({(0, "X"): ("中央は催しに使えるよう広く空けたいです。芝生よりも催しの広さを重視したいです。", [ev("wish", "event_area", "催しに使えるよう広く空けたい", "+", C), CMP("importance_comparison", "芝生よりも催しの広さを重視したい", "event_area", "lawn_area", "persistent")])}, 0),
 "P4 同じ意味の比較を、別の項目名で 2 巡に言う": ({(0, "X"): ("中央は広い芝生にしてほしいです。木のそばに席がほしいです。芝生よりも木のそばの席を重視したいです。", [X0[1][0], ev("wish", "rest_seats", "木のそばに席がほしい", "+"), CMP("importance_comparison", "芝生よりも木のそばの席を重視したい", "rest_seats", "lawn_area", "persistent")]),
     (1, "X"): ("新しい木のそばに席がほしいです。芝生よりも木のそばの席を重視したいです。", [ev("wish", "seats_near_planted", "新しい木のそばに席がほしい", "+"), CMP("importance_comparison", "芝生よりも木のそばの席を重視したい", "seats_near_planted", "lawn_area", "persistent")])}, 1),
 "P5 同じ項目名の反復": ({(0, "X"): ("中央は広い芝生にしてほしいです。席がほしいです。芝生よりも席を重視したいです。", [X0[1][0], ev("wish", "seats", "席がほしい", "+"), CMP("importance_comparison", "芝生よりも席を重視したい", "seats", "lawn_area", "persistent")]),
     (1, "X"): ("やはり芝生よりも席を重視したいです。", [CMP("importance_comparison", "芝生よりも席を重視したい", "seats", "lawn_area", "persistent")])}, 1),
}
if __name__ == "__main__":
    for name, (t, k) in CASES.items():
        st, rec = run(t, k)
        v = view(st, "X", f"P{k:03d}")
        print("==", name)
        print("  項目", v["items"], "K", v["K"], "渡った比較", [(c["preferred"], c["over"], bool(c.get("situational"))) for c in v["comparisons_passed"]], "適用", v["applied"], "保留", v["set_aside"], "記録の当巡", v["situational_in_record"])
        print("  b", v["b"], "| 許容", [(c["item"], c["type"], c["relief_if"]) for c in v["criteria"] if c.get("relief_if")], [(c["valid"], c["active"]) for c in v["concessions"]])
        rej = [x for x in rec["interpretation"] if x.get("n_rejected")]
        if rej: print("  不採用", rej)
