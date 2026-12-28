"""評価の一覧（v29）の後処理と、重みの記録（pw-criteria-v30、開発版・未採用）。

F1 build30 … 条件付きの譲歩（「席が増えるなら芝生は減ってもいい」）の後の発話で、同じ人が、減ってよいとした親項目の維持か増加を述べたら、その譲歩を失効させる。
     失効しない: 同じ発話の中の維持・肯定だけ・他の項目・他の人の発話。譲歩を重みに変えない点と、当巡限定の譲歩の扱いは v29 のまま。
F2 weight_record30 … 比較ごとに、重みに適用したか、評価項目にないため保留したかと、格子の仮説数を残す。計算は weights29 のまま。
実行経路に入れる時は、live29.choose29 が呼ぶ records29.build_all29 の中の build29 を build30 に替え、person_view に weight_record30 を足す（今回は未接続）。
"""
from ..consensus_w29.criteria29 import build29
from ..consensus_w29.weights29 import base_weights

REVOKE = ("maintain", "seek")


def build30(person, evidence, *a, **kw):
    out = build29(person, evidence, *a, **kw)
    order = {}
    for e in evidence:
        order.setdefault(e.get("utterance_id"), len(order))
    gone = set()
    for x in out["concessions"]:
        later = [m for m in out["mentions"] if m.get("slot") and m["slot"][0] == x["decrease_of"] and m["kind"] in REVOKE and order[m["utterance_id"]] > order[x["utterance_id"]]]
        if later:
            x.update(active=False, lapsed={"kind": later[0]["kind"], "utterance_id": later[0]["utterance_id"], "span": later[0]["span"]})
            gone.add(x["ev_id"])
            out["log"].append({"utterance_id": later[0]["utterance_id"], "ev_id": x["ev_id"], "item": x["decrease_of"], "scope_key": None, "what": "concession_lapsed30", "by": later[0]["kind"]})
    for c in out["criteria"]:
        if c.get("relief_if"):
            c["relief_if"] = [r for r in c["relief_if"] if r["ev_id"] not in gone]
            if not c["relief_if"]:
                del c["relief_if"]
    return out


def weight_record30(items, comparisons, settings):
    b = base_weights(sorted(items), comparisons, settings)
    have = set(items)
    return {"K": b["K"], "grid_hypotheses": b["n_hypotheses"], "status": b["status"], "b": b["b"],
            "comparisons": [dict(c, use="applied" if c["ev_id"] in b["applied"] else "held", why=None if c["ev_id"] in b["applied"] else ("no_hypothesis" if b["status"] == "no_hypothesis" else "not_in_items"), missing=[c[k] for k in ("preferred", "over") if c[k] not in have]) for c in comparisons],
            "effective": bool(b["applied"]) and b["status"] == "ok"}
