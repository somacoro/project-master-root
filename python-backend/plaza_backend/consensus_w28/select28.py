"""選択規則②の順位（pw-select-v28）。採点（満足度・効用・集約 F・編集の費用 M・丸め・同点規則・名指しの扱い）と、達成条件の一覧は select10.score10 のまま。

順位の 2 段目の未達数だけを変える:
  ① unmet_rule1 … 全ての達成条件の未達数（score10 の unmet_total）
  ② unmet_rule2 … 由来が auto_existence の下限を除いた未達数。重複の数え方（each・dedup）は同じ関数。除くのは重複をまとめる前なので、同じ値の明示の条件は残る
達成条件の一覧（conditions）には、除いた下限も ranking28=False の印つきで残す。①で選ばれる候補も毎回残す（比較用。選択には使わない）。
"""
from ..consensus_w10 import conditions10 as CD10
from ..consensus_w10 import select10 as S10
from . import SELECT28_VERSION
from . import origin28 as OR

RULES = ("1", "2")


def score28(ev, cands, pms, op_goals=None, base=None, settings=None, levels=(), rules=None, selection_rule=None, **kw):
    if selection_rule not in RULES:
        raise ValueError("selection_rule は '1'（現行）か '2'（自動の存在下限を順位用の未達数から除く）を明示する")
    r = S10.score10(ev, cands, pms, op_goals, base, settings, levels=levels, rules=rules, **kw)
    rows = r["rows"]
    if not rows:
        return dict(r, select28_version=SELECT28_VERSION, selection_rule=selection_rule)
    lv = list(levels) if (r["rules"]["level"] or r["rules"]["maintain"]) else []
    n_og, mode = len(op_goals or []), r["rules"]["unmet_count"]
    cls = [(x.get("origin28") or {}).get("cls") or OR.UNDETERMINED for x in lv]
    for row in rows:
        cs = row["conditions"]
        for i, x in enumerate(lv):
            c = cs[n_og + i]
            if c.get("source") != "level" or (c.get("ev_id"), c.get("person")) != (x.get("ev_id"), x.get("person")):
                raise RuntimeError("達成条件の一覧と、最低水準の記録の対応が崩れている")
            c["origin28"], c["ranking28"] = cls[i], cls[i] != OR.AUTO
        cnt = CD10.count_unmet([c for c in cs if c.get("ranking28", True)])
        row["unmet_rule1"], row["unmet_rule2"] = row["unmet_total"], cnt[mode]
        row["unmet_auto_floor"] = sum(1 for c in cs if c.get("ranking28") is False and c.get("met") is False)
        row["rank_rule1"] = row["rank"]
    levels28 = [{"ev_id": x.get("ev_id"), "person": x.get("person"), "item": x["target"]["item"], "scope": (x["target"].get("scope") or {}).get("label") or "site", "value": x["level"]["value"], "bound": x["level"]["bound"], "utterance_id": x.get("utterance_id"), "origin": cls[i], "why": (x.get("origin28") or {}).get("why"),
                 "in_ranking": cls[i] != OR.AUTO} for i, x in enumerate(lv)]
    com = dict(select28_version=SELECT28_VERSION, selection_rule=selection_rule, chosen_rule1=r["chosen"], levels28=levels28)
    if selection_rule == "1":
        return dict(r, **com)
    for row in rows:
        row["unmet_total"] = row["unmet_rule2"]
    st, by_c = r["settings"], {c["cand_id"]: c for c in cands}
    head = lambda x: (x["geom"] > 0, x["unmet_total"], x["total"])  # noqa: E731
    named = kw.get("named_ids") or ()
    idk = (lambda x: (by_c[x["cand_id"]].get("identity_key") or by_c[x["cand_id"]]["physical_key"], x["order"])) if named else (lambda x: ())
    legacy = sorted(rows, key=lambda x: head(x) + (x["n_edits"], x["order"]))
    ruled = sorted(rows, key=lambda x: head(x) + (x["n_edits"],) + tuple(x["tie_key"]) + idk(x))
    use = ruled if st.get("tie_rule") == "tie-public-change-v1" else legacy
    for i, x in enumerate(use):
        x["rank"] = i + 1
    b = use[0]
    ties = [x["cand_id"] for x in use if head(x) == head(b)]
    return dict(r, rows=use, chosen=b["cand_id"], chosen_legacy=legacy[0]["cand_id"], chosen_tie_rule=ruled[0]["cand_id"], ties=ties, n_ties=len(ties), tie_rule_changed_choice=legacy[0]["cand_id"] != ruled[0]["cand_id"],
                by_id={x["cand_id"]: x for x in use}, rank={x["cand_id"]: x["rank"] for x in use}, **com)
