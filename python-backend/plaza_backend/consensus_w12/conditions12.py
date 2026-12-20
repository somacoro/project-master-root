"""その巡の達成条件（pw-conditions-v4、開発版・未採用）。v11 の conditions11 と同じ流れで、次を足す（記録は書き換えない）。

  1. add_place=cond_or_hold … 「移すなら」と同じ文の追加の依頼: 対象を特定できれば対象を移す候補だけに適用、特定できなければ保留（数えない。要約 held に残す）
  2. cond_valid=this_turn_explicit … 条件付きの希望と移動先は述べた巡だけ。根拠部分に明示の継続の語があれば、撤回・置き換え、対象の移動・撤去まで
     cond_valid=until_moved_chain … 述べた時から今の基準案までの全ての案で対象の位置を見る。一度でも動いた・なくなった条件は戻っても再び有効にしない
  3. expire_removed … v11 と同じ（途中の案で対象の ID がなくなった条件は、ID が再利用されても適用しない）
新しい項目の最低水準（level_goal）は、評価器 evaluator12 が値を数え、既存の水準と同じ経路（select7.level_status）で達成を判定する。
"""
import re
import unicodedata

from ..consensus_w import scene_w as SW
from ..consensus_w2 import wishset2 as W2
from ..consensus_w7 import move7 as M7
from ..consensus_w10 import move10 as MV10
from ..consensus_w11 import conditions11 as CD11
from ..consensus_w11 import paths11 as P11
from ..consensus_w11.rules11 import v10_part
from .rules12 import v11_part

CONDITIONS12_VERSION = "pw-conditions-v4"
RX_PERSIST = re.compile(r"今後も|これからも|ずっと|いつも|引き続き|次からも|毎回")


def _explicit(rec):
    spans = list(rec.get("spans") or []) + [rec.get("span") or ""]
    return any(RX_PERSIST.search(unicodedata.normalize("NFKC", s or "")) for s in spans)


def validity12(rec_base, object_id, base_id, rules, cx, explicit=False):
    """条件 1 件を、今の基準案で適用するか。戻り値: (適用するか, 理由)。"""
    v = rules["cond_valid"]
    if v not in ("this_turn_explicit", "until_moved_chain"):
        return CD11.validity(rec_base, object_id, base_id, v11_part(rules), cx)
    props, order = (cx or {}).get("props"), (cx or {}).get("order")
    chain = CD11._chain(order, rec_base, base_id)
    if rules["expire_removed"] and object_id:
        for pid in chain:
            if CD11._pos(props, pid, object_id) is None:
                return False, f"expired_target_removed（{pid} に対象の ID がない）"
    if rec_base == base_id:
        return True, None
    if v == "this_turn_explicit" and not explicit:
        return False, "expired_this_turn_only"
    if object_id:
        p0 = CD11._pos(props, rec_base, object_id)
        for pid in chain[1:]:
            pp = CD11._pos(props, pid, object_id)
            if pp is None:
                return False, f"expired_target_missing（{pid}）"
            if p0 not in (None, "unknown") and pp != "unknown" and pp != p0:
                return False, f"expired_target_moved_once（{pid}）"
    return True, "continued_explicit" if v == "this_turn_explicit" else "continued_until_moved"


class _View12(CD11._View):
    def moves_active(self, base_id):
        r = self.rules
        if r["cond_valid"] not in ("this_turn_explicit", "until_moved_chain"):
            return super().moves_active(base_id)
        out = list(self.store.moves_active(base_id))
        have = {(m["person"], (m.get("target") or {}).get("object_id")) for m in out if (m.get("move") or {}).get("conditional")}
        latest = {}
        for m in self.store.cond_moves_all():
            if m.get("base_proposal_id") == base_id:
                continue
            latest[(m["person"], (m.get("target") or {}).get("object_id"))] = m
        for key, m in latest.items():
            if key in have or key[1] is None:
                continue
            ok, why = validity12(m.get("base_proposal_id"), key[1], base_id, r, self.cx, _explicit(m))
            if ok:
                out.append(dict(m, carried_from=m.get("base_proposal_id"), carried_reason=why))
            else:
                self.not_applied.append({"record": "conditional_destination", "person": key[0], "object_id": key[1], "stated_at": m.get("base_proposal_id"), "reason": why})
        if r["expire_removed"]:
            keep = []
            for m in out:
                oid = (m.get("target") or {}).get("object_id")
                ok, why = CD11.validity(m.get("base_proposal_id"), oid, base_id, dict(v11_part(r), cond_valid="v10"), self.cx) if oid else (True, None)
                if ok:
                    keep.append(m)
                else:
                    self.not_applied.append({"record": "move", "person": m.get("person"), "object_id": oid, "stated_at": m.get("base_proposal_id"), "reason": why})
            out = keep
        return out

    def cond_conditions_active(self):
        r = self.rules
        if r["cond_valid"] not in ("this_turn_explicit", "until_moved_chain"):
            return super().cond_conditions_active()
        out = []
        for rec in self.store.cond_conditions_active():
            oid = (rec.get("applies_when") or {}).get("object_id")
            ok, why = validity12(rec.get("base_proposal_id"), oid, self.base_id, r, self.cx, _explicit(rec))
            if ok:
                out.append(rec)
            else:
                self.not_applied.append({"record": "conditional_condition", "person": rec.get("person"), "item": rec["item"], "scope_key": rec["scope_key"], "object_id": oid,
                                         "stated_at": rec.get("base_proposal_id"), "reason": why})
        return out


def conditions12(scene, ev, base_cand, store, base_id, rules, cache=None, meaning_settings=None, cx=None):
    """select10.score10 の extra_conditions に渡す関数と、その巡の要約を返す。"""
    cache = cache if cache is not None else {}
    view = _View12(store, base_id, rules, cx)
    r10 = v10_part(v11_part(rules))
    fn10, summary = MV10.conditions10(scene, ev, base_cand, view, base_id, r10, cache, meaning_settings)
    goals = store.place_goals_active(base_id) if rules["add_place"] != "off" else []
    wishes = summary["move_wishes"]
    path_wishes = [w for w in wishes if w.get("usable") and w.get("target_id") and any("通り道" in u for u in (w.get("unsupported") or []))] if rules["path"] != "off" else []
    pcache, seats_base, held = {}, {}, []
    base_path = P11.evaluate(scene, SW.State.from_json(base_cand["state"])) if path_wishes else None
    for g_ in goals:
        c = g_.get("cond") or {}
        if rules["add_place"] == "cond_or_hold" and c.get("in_conditional_sentence") and not c.get("object_id"):
            held.append({"person": g_["person"], "scope": g_["scope_label"], "utterance_id": g_.get("utterance_id"), "reason": "「移すなら」の対象が特定できない（保留。無条件の追加の依頼として数えない）"})
    summary = dict(summary, place_goals=[{"person": g_["person"], "scope": g_["scope_label"], "action": g_["action"], "acquired_by": g_.get("acquired_by"), "cond": g_.get("cond"), "utterance_id": g_.get("utterance_id")} for g_ in goals],
                   place_goals_held=held, not_applied=view.not_applied, counted12={"add_place": rules["add_place"], "cond_valid": rules["cond_valid"], "expire_removed": rules["expire_removed"], "path": rules["path"]},
                   path_base=None if base_path is None else {"connect": {k: base_path["connect"][k] for k in ("n_connected", "n_pairs", "all_connected")}, "loop_clear": base_path["loop_clear"]},
                   conditions12_version=CONDITIONS12_VERSION)

    def conds(row, cand):
        out = list(fn10(row, cand))
        for g_ in goals:
            lab, sc = g_["scope_label"], g_["target"]["scope"]
            n_add = MV10.adds_in_scope(scene, ev.rv.scopes, cand, lab)
            if lab not in seats_base:
                seats_base[lab] = ev.value(base_cand, "seats", sc)
            vb, vc = seats_base[lab], ev.value(cand, "seats", sc)
            mode = rules["add_place"]
            rec = {"source": "place12", "record_kind": f"add_in_scope:{mode}", "ev_id": g_.get("ev_id"), "person": g_["person"], "utterance_id": g_.get("utterance_id"), "valid": "this_turn",
                   "item": "seats", "scope_key": W2.scope_key(sc), "skipped": None, "value": n_add,
                   "detail": {"n_add_in_scope": n_add, "seats_in_scope_base": vb, "seats_in_scope": vc, "net_delta": None if vb is None or vc is None else vc - vb, "reading": mode}}
            if n_add is None or not g_.get("usable", True):
                out.append(dict(rec, key=None, met=None, skipped="範囲が未確定"))
                continue
            if mode == "net":
                out.append(dict(rec, key=("gt", g_["person"], "count", "seats", W2.scope_key(sc), "seat", float(vb), base_id, None), met=bool(vc > vb + 1e-9)))
                continue
            if mode in ("action_cond", "cond_or_hold"):
                c = g_.get("cond") or {}
                oid = c.get("object_id")
                if not c.get("in_conditional_sentence"):
                    out.append(dict(rec, key=("add_in_scope", g_["person"], lab, base_id, None), met=bool(n_add >= 1)))
                elif not oid:
                    if mode == "action_cond":                 # v11 と同じ（対象が未確定でも無条件として数える）
                        out.append(dict(rec, key=("add_in_scope", g_["person"], lab, base_id, None), met=bool(n_add >= 1)))
                    else:
                        out.append(dict(rec, key=None, met=None, applies=None, skipped="「移すなら」の対象が特定できない（保留）"))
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
