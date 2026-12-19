"""その巡の達成条件（pw-conditions-v3、開発版・未採用）。v10 の move10.conditions10 の判定を使い、次を足す。

  1. 条件付きの希望と移動先の有効期間（cond_valid）
       v10         … 条件付きの希望は同じ鍵の後の発話か撤回まで、移動する場合の移動先はその巡だけ（v10 のまま）
       this_turn   … どちらも、述べた巡（基準案が同じ）だけ
       until_moved … どちらも、対象が実際に動く（述べた時の基準案と今の基準案で位置が違う）か、同じ人物の後の発話で置き換え・撤回されるまで
  2. 対象の撤去による失効（expire_removed）: 対象の ID が今の基準案にない、または述べた後のどこかの提示案で一度なくなった（ID が再利用された）条件は適用しない
  3. 範囲への追加の依頼（add_place）: action＝その範囲に 1 台以上追加する／action_cond＝同じ、ただし同じ発話の条件の対象を移動する候補だけ／net＝その範囲の席数の純増
       どの読みでも、追加の台数・席数の差は記録する（数えるのは規則で選んだ一つ）
  4. 通り道・周回（path）: diag＝候補ごとの接続・周回を記録する（数えない）／count＝周回の達成を、通り道の条件を述べた移動の依頼の達成条件にする
記録は書き換えない。適用しなかった条件は、理由とともに要約（summary.not_applied）に残す。
"""
from ..consensus_w import scene_w as SW
from ..consensus_w2 import wishset2 as W2
from ..consensus_w7 import move7 as M7
from ..consensus_w10 import move10 as MV10
from . import paths11 as P11
from .rules11 import v10_part

CONDITIONS11_VERSION = "pw-conditions-v3"


def _pos(props, pid, oid):
    c = (props or {}).get(pid)
    if c is None:
        return "unknown"
    o = next((o for o in c["state"]["objects"] if o["id"] == oid), None)
    return None if o is None else (round(o["x"], 3), round(o["z"], 3))


def _chain(order, a, b):
    """提示案 a から b までの ID の列（a・b を含む）。順序が分からなければ [a, b]。"""
    seq = ["P000"] + list(order or [])
    if a in seq and b in seq and seq.index(a) <= seq.index(b):
        return seq[seq.index(a):seq.index(b) + 1]
    return [a, b]


def validity(rec_base, object_id, base_id, rules, cx):
    """条件 1 件を、今の基準案で適用するか。戻り値: (適用するか, 理由)。"""
    props, order = (cx or {}).get("props"), (cx or {}).get("order")
    if rules["expire_removed"] and object_id:
        for pid in _chain(order, rec_base, base_id):
            if _pos(props, pid, object_id) is None:
                return False, f"expired_target_removed（{pid} に対象の ID がない）"
    v = rules["cond_valid"]
    if v == "this_turn" and rec_base != base_id:
        return False, "expired_this_turn_only"
    if v == "until_moved" and object_id and rec_base != base_id:
        a, b = _pos(props, rec_base, object_id), _pos(props, base_id, object_id)
        if a not in (None, "unknown") and b not in (None, "unknown") and a != b:
            return False, "expired_target_already_moved"
    return True, None


class _View:
    """move10.conditions10 に渡す記録の見え方（有効期間と失効を反映した一覧を返す。記録そのものは変えない）。"""

    def __init__(self, store, base_id, rules, cx):
        self.store, self.base_id, self.rules, self.cx = store, base_id, rules, cx
        self.not_applied = []

    def op_priorities_active(self, base_id):
        return self.store.op_priorities_active(base_id)

    def moves_active(self, base_id):
        out = [m for m in self.store.moves_active(base_id)]
        if self.rules["cond_valid"] == "until_moved":
            have = {(m["person"], (m.get("target") or {}).get("object_id")) for m in out if (m.get("move") or {}).get("conditional")}
            latest = {}
            for m in self.store.cond_moves_all():
                if m.get("base_proposal_id") == base_id:
                    continue
                latest[(m["person"], (m.get("target") or {}).get("object_id"))] = m
            for key, m in latest.items():
                if key in have or key[1] is None:
                    continue
                ok, why = validity(m.get("base_proposal_id"), key[1], base_id, self.rules, self.cx)
                if ok:
                    out.append(dict(m, carried_from=m.get("base_proposal_id")))
                else:
                    self.not_applied.append({"record": "conditional_destination", "person": key[0], "object_id": key[1], "stated_at": m.get("base_proposal_id"), "reason": why})
        if self.rules["expire_removed"]:
            keep = []
            for m in out:
                oid = (m.get("target") or {}).get("object_id")
                ok, why = validity(m.get("base_proposal_id"), oid, base_id, dict(self.rules, cond_valid="v10"), self.cx) if oid else (True, None)
                if ok:
                    keep.append(m)
                else:
                    self.not_applied.append({"record": "move", "person": m.get("person"), "object_id": oid, "stated_at": m.get("base_proposal_id"), "reason": why})
            out = keep
        return out

    def cond_conditions_active(self):
        out = []
        for r in self.store.cond_conditions_active():
            oid = (r.get("applies_when") or {}).get("object_id")
            ok, why = validity(r.get("base_proposal_id"), oid, self.base_id, self.rules, self.cx)
            if ok:
                out.append(r)
            else:
                self.not_applied.append({"record": "conditional_condition", "person": r.get("person"), "item": r["item"], "scope_key": r["scope_key"], "object_id": oid, "stated_at": r.get("base_proposal_id"), "reason": why})
        return out


def conditions11(scene, ev, base_cand, store, base_id, rules, cache=None, meaning_settings=None, cx=None):
    """select10.score10 の extra_conditions に渡す関数と、その巡の要約を返す。"""
    cache = cache if cache is not None else {}
    view = _View(store, base_id, rules, cx)
    r10 = v10_part(rules)
    fn10, summary = MV10.conditions10(scene, ev, base_cand, view, base_id, r10, cache, meaning_settings)
    goals = store.place_goals_active(base_id) if rules["add_place"] != "off" else []
    wishes = summary["move_wishes"]
    path_wishes = [w for w in wishes if w.get("usable") and w.get("target_id") and any("通り道" in u for u in (w.get("unsupported") or []))] if rules["path"] != "off" else []
    pcache = {}
    base_state = SW.State.from_json(base_cand["state"])
    base_path = P11.evaluate(scene, base_state) if path_wishes else None
    seats_base = {}
    summary = dict(summary, place_goals=[{"person": g_["person"], "scope": g_["scope_label"], "action": g_["action"], "acquired_by": g_.get("acquired_by"), "cond": g_.get("cond"), "utterance_id": g_.get("utterance_id")} for g_ in goals],
                   not_applied=view.not_applied, counted11={"add_place": rules["add_place"], "cond_valid": rules["cond_valid"], "expire_removed": rules["expire_removed"], "path": rules["path"]},
                   path_base=None if base_path is None else {"connect": {k: base_path["connect"][k] for k in ("n_connected", "n_pairs", "all_connected")}, "loop_clear": base_path["loop_clear"]},
                   conditions11_version=CONDITIONS11_VERSION)

    def conds(row, cand):
        out = list(fn10(row, cand))
        for g_ in goals:
            lab, sc = g_["scope_label"], g_["target"]["scope"]
            n_add = MV10.adds_in_scope(scene, ev.rv.scopes, cand, lab)
            if lab not in seats_base:
                seats_base[lab] = ev.value(base_cand, "seats", sc)
            vb, vc = seats_base[lab], ev.value(cand, "seats", sc)
            detail = {"n_add_in_scope": n_add, "seats_in_scope_base": vb, "seats_in_scope": vc, "net_delta": None if vb is None or vc is None else vc - vb, "reading": rules["add_place"]}
            rec = {"source": "place11", "record_kind": f"add_in_scope:{rules['add_place']}", "ev_id": g_.get("ev_id"), "person": g_["person"], "utterance_id": g_.get("utterance_id"), "valid": "this_turn",
                   "item": "seats", "scope_key": W2.scope_key(sc), "skipped": None, "value": n_add, "detail": detail}
            if n_add is None or not g_.get("usable", True):
                out.append(dict(rec, key=None, met=None, skipped="範囲が未確定"))
                continue
            if rules["add_place"] == "net":
                out.append(dict(rec, key=("gt", g_["person"], "count", "seats", W2.scope_key(sc), "seat", float(vb), base_id, None), met=bool(vc > vb + 1e-9)))
                continue
            if rules["add_place"] == "action_cond":
                oid = (g_.get("cond") or {}).get("object_id")
                if not (g_.get("cond") or {}).get("in_conditional_sentence") or not oid:
                    out.append(dict(rec, key=("add_in_scope", g_["person"], lab, base_id, None), met=bool(n_add >= 1)))      # 条件の語のない依頼は無条件
                elif M7.moved_to(cand, oid) is None:
                    out.append(dict(rec, key=None, met=None, applies=False))
                else:
                    out.append(dict(rec, key=("add_in_scope", g_["person"], lab, base_id, ("target_moved", oid)), met=bool(n_add >= 1), applies=True))
                continue
            out.append(dict(rec, key=("add_in_scope", g_["person"], lab, base_id, None), met=bool(n_add >= 1)))
        for w in path_wishes:
            k = cand["physical_key"]
            if k not in pcache:
                pe = P11.evaluate(scene, cand["state"])
                pcache[k] = {"loop_clear": pe["loop_clear"], "n_connected": pe["connect"]["n_connected"], "all_connected": pe["connect"]["all_connected"], "status": P11.status_vs_base(base_path, pe)}
            pv = pcache[k]
            counted = rules["path"] == "count" and M7.moved_to(cand, w["target_id"]) is not None
            out.append({"source": "path11", "record_kind": "loop_after_move", "ev_id": w.get("ev_id"), "person": w.get("person"), "utterance_id": w.get("utterance_id"), "valid": "this_turn", "item": None, "scope_key": None,
                        "key": None, "met": (bool(pv["loop_clear"]) if pv["loop_clear"] is not None else None) if counted else None, "applies": True if counted else None,
                        "skipped": None if counted else ("記録だけ（数えない）" if rules["path"] == "diag" else "対象を動かさない候補（移動の依頼の未達で数える）"), "value": None, "target_id": w["target_id"], "detail": pv})
        return out
    return conds, summary
