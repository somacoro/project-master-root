"""水準の未達数と、個別の物体の移動の操作目標を数える採点（pw-select-level-move-v1、開発版）。

効用・十分性・集約 F・編集費用 M（1e-4×編集数）・評価尺度・同点規則は v5（select5.score5）のまま。足すのは選択の鍵の 2 段目だけ:
  選択の鍵: (幾何違反あり, 操作目標の未達数 ＋ 水準の未達数 ＋ 移動の未達数, round(F+M, 9), 編集数, 同点規則)
  水準 1 件の達成: 範囲つきの値 v（評価器が配置から数える）について  min … v ≥ n、floor_current … v ≥ 発話時の値
      値が数えられない（範囲が未確定）水準は数えず、記録する。全ての候補で未達の水準は、順位を変えない（定数の加算）
  移動 1 件の達成: 対象のベンチを動かす編集が候補にあり、述べた向きがある時はその向きへ動いている（座標の差）。対象が一意に決まっていない依頼は数えない
      移動先の範囲（芝生の縁）・通り道の条件は鍵に入れない（move7.diagnostics で別に診断する）
use_levels・use_moves を False にすると v5 と同じ鍵になる（score5 と同じ結果。照合は tests と analysis）。
編集数に応じた費用は変えていない。旧 RG の移動距離・回転量の費用は入れていない。
"""
from ..consensus_w5 import select5 as S5
from . import SELECT7_VERSION
from . import move7 as M7

EPS = 1e-9


def level_status(ev, lv, cand):
    t = lv["target"]
    rec = {"ev_id": lv.get("ev_id"), "person": lv.get("person"), "item": t["item"], "scope": (t.get("scope") or {}).get("label") or "site", "bound": lv["level"]["bound"], "level": lv["level"]["value"],
           "unit": lv["level"].get("unit"), "utterance_id": lv.get("utterance_id")}
    v = ev.value(cand, t["item"], t.get("scope"))
    if v is None:
        return dict(rec, skipped="scope unresolved")
    return dict(rec, value=v, met=v >= lv["level"]["value"] - EPS)


def move_status(mv, cand):
    t = mv.get("target") or {}
    dest = (mv.get("move") or {}).get("destination") or {}
    rec = {"ev_id": mv.get("ev_id"), "person": mv.get("person"), "object_id": t.get("object_id"), "toward": dest.get("toward"), "utterance_id": mv.get("utterance_id")}
    if not mv.get("usable") or not t.get("object_id"):
        return dict(rec, skipped="object not uniquely resolved")
    to = M7.moved_to(cand, t["object_id"])
    if to is None:
        return dict(rec, moved=False, met=False)
    toward = dest.get("toward")
    if toward is None:
        return dict(rec, moved=True, to=to, met=True)
    ax, sg = M7.DIR_AXIS[toward]
    b = (mv["move"]["resolution"].get("position") or {})
    delta = (to[ax] - b[ax]) if ax in b else None
    return dict(rec, moved=True, to=to, toward_delta=delta, met=bool(delta is not None and delta * sg > EPS))


def score7(ev, cands, pms, op_goals=None, base=None, settings=None, levels=(), moves=(), use_levels=True, use_moves=True, gamma=0.0):
    st = dict(S5.SETTINGS5, **(settings or {}))
    r = S5.score5(ev, cands, pms, op_goals, base, settings, gamma)
    rows = r["rows"]
    if not rows:
        return dict(r, select7_version=SELECT7_VERSION)
    by_c = {c["cand_id"]: c for c in cands}
    lv_all = list(levels) if use_levels else []
    mv_all = list(moves) if use_moves else []
    for row in rows:
        c = by_c[row["cand_id"]]
        ls = [level_status(ev, lv, c) for lv in lv_all]
        ms = [move_status(mv, c) for mv in mv_all]
        row["levels"] = ls
        row["level_unmet"] = sum(1 for x in ls if "met" in x and not x["met"])
        row["moves"] = ms
        row["move_unmet"] = sum(1 for x in ms if "met" in x and not x["met"])
        row["unmet_total"] = row["op_unmet"] + row["level_unmet"] + row["move_unmet"]
    head = lambda x: (x["geom"] > 0, x["unmet_total"], x["total"])  # noqa: E731
    legacy = sorted(rows, key=lambda x: head(x) + (x["n_edits"], x["order"]))
    ruled = sorted(rows, key=lambda x: head(x) + (x["n_edits"],) + x["tie_key"])
    use = ruled if st.get("tie_rule") == "tie-public-change-v1" else legacy
    for i, x in enumerate(use):
        x["rank"] = i + 1
    b = use[0]
    ties = [x["cand_id"] for x in use if head(x) == head(b)]
    n_c = len(rows)
    unmet_by_all = [lv.get("ev_id") for j, lv in enumerate(lv_all) if all(("met" in row["levels"][j] and not row["levels"][j]["met"]) for row in rows)]
    return {"rows": use, "chosen": b["cand_id"], "chosen_legacy": legacy[0]["cand_id"], "chosen_tie_rule": ruled[0]["cand_id"], "ties": ties, "n_ties": len(ties),
            "tie_rule_changed_choice": legacy[0]["cand_id"] != ruled[0]["cand_id"], "by_id": {x["cand_id"]: x for x in use}, "rank": {x["cand_id"]: x["rank"] for x in use},
            "persons": r["persons"], "settings": st, "effective_settings": dict(r["effective_settings"], select7_version=SELECT7_VERSION, use_levels=bool(use_levels), use_moves=bool(use_moves),
                                                                              n_levels=len(lv_all), n_moves=len(mv_all)),
            "levels_unmet_by_all_candidates": unmet_by_all, "n_candidates": n_c, "select7_version": SELECT7_VERSION}
