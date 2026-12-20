"""人物別の記録（pw-records-v13、開発版・未採用）。v12 の RecordStore12 に、v13 の項目の希望・未対応の希望・上限条件・同じ目的の別名・計算量の記録を足す。

  v13 の項目の希望  … 旧版と同じ記録の形（希望 ID・人物・項目・範囲・根拠・取得経路・履歴）。重みの対象は本人が表明した希望の項目だけ（環境に登録された全項目を自動では入れない）
  同じ目的の別名    … 同じ発話から同じ目的群（interpret13.GROUP_OF）の項目が二つ以上記録されたら、最初の一つだけを有効にし、残りは status=alias（重みにしない）
  max_levels13      … 否定（向き −）の数の項目の上限条件（0 以下）。撤回で同じ項目・範囲のものを失効させる（連動の設定によらない。上限条件は否定の希望そのものに依存するため）
  unsupported13     … 利用できない・未登録・測定の定義がない・権限がない希望と、保留（meaning_unresolved）。原発話・根拠・人物・対象・場所・目的・理由を保持。重みも達成条件も変えない
  計算量            … 希望の項目が変わるたびに、人物ごとの K と仮説の数（weights13.budget）を h13_log に記録する。採点の時は person_model の戻り値に weights_status を足す
重みの計算は旧版と同じ式で、列挙だけ weights13 の速い版に替える（値は同じ。H2-2 と単体テストで照合）。
"""
import contextlib

from ..consensus_w2 import wishset2 as W2
from ..consensus_w3 import records3 as R3
from ..consensus_w12.records12 import RecordStore12
from . import interpret13 as I13
from . import weights13 as W13

RECORDS13_VERSION = "pw-records-v13"
LISTS13 = ("max_levels13", "unsupported13", "held_alias13")


@contextlib.contextmanager
def fast_weights():
    """records3・wishset2 の posterior と rank_weights を、同じ値を返す速い版に一時的に替える。"""
    saved = (R3.posterior, R3.rank_weights, W2.posterior)
    R3.posterior, R3.rank_weights, W2.posterior = W13.posterior13, W13.rank_weights_fast, W13.posterior13
    try:
        yield
    finally:
        R3.posterior, R3.rank_weights, W2.posterior = saved


class RecordStore13(RecordStore12):
    version = RECORDS13_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False, rules13=None):
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade)
        self.rules13 = dict(I13.RULES13_DEFAULT, **(rules13 or {}))
        for ps in self.p.values():
            for k in LISTS13:
                ps.lists[k] = []
        self.h13_log = []

    # ------------------------------------------------------------ 希望
    def _new_wish(self, ps, ev, item, sc, action, status="active", key_sk=None):
        if item in I13.ITEMS13_INTERP and item not in __import__("plaza_backend.consensus_w12.evaluator12", fromlist=["OBJECT_ITEMS"]).OBJECT_ITEMS:
            sk = key_sk or W2.scope_key(sc)
            rec = {"wish_id": f"{ps.person}:{item}@{sk}", "person": ps.person, "item": item, "label": I13.ITEMS13_INTERP[item]["label"], "scope": sc, "scope_key": sk,
                   "scope_basis": (sc or {}).get("basis", "範囲の言葉なし（敷地全体）"), "target_objects": None, "use": (sc or {}).get("use"), "relation": None, "direction": ev.get("direction", "+"),
                   "condition": ev.get("condition"), "base_proposal_id": ev.get("base_proposal_id"), "utterance_ids": [ev.get("utterance_id")], "spans": [ev.get("span")], "status": status,
                   "evaluability": ev.get("evaluability"), "acquired_by": ev.get("acquired_by"), "history": [{"action": action, "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")}]}
            prior = ps.wishes.get((item, sk))
            if prior:
                rec["history"] = prior["history"] + rec["history"]
                rec["utterance_ids"] = prior["utterance_ids"] + rec["utterance_ids"]
                rec["previous_status"] = prior["status"]
            ps.wishes[(item, sk)] = rec
        else:
            rec = super()._new_wish(ps, ev, item, sc, action, status, key_sk)
        if self.rules13["same_purpose_alias"] and rec.get("status") == "active" and rec.get("direction") == "+":
            g = I13.GROUP_OF.get(item)
            same = [w for w in ps.wishes.values() if w is not rec and w["status"] == "active" and w.get("direction") == "+" and I13.GROUP_OF.get(w["item"]) == g and g is not None
                    and w["item"] != item and ev.get("utterance_id") in (w.get("utterance_ids") or [])]
            if same:
                rec["status"] = "alias"
                rec["alias_of"] = same[0]["wish_id"]
                rec["alias_note"] = "同じ発話から同じ目的群の項目が記録された。最初の一つだけを重みの対象にする（same_purpose_alias）"
                ps.lists["held_alias13"].append({"wish_id": rec["wish_id"], "alias_of": same[0]["wish_id"], "utterance_id": ev.get("utterance_id"), "group": g})
        return rec

    def _budget_log(self, q, ev):
        ps = self.p[q]
        K = len(ps.active_items())
        last = next((x for x in reversed(self.h13_log) if x["person"] == q), None)
        if last is None or last["K"] != K:
            self.h13_log.append({"person": q, "utterance_id": ev.get("utterance_id"), "ev_kind": ev.get("kind"), "K": K, "items": ps.active_items(), "budget": W13.budget(K)})

    # ------------------------------------------------------------ 適用
    def apply_event(self, row):
        with fast_weights():
            return super().apply_event(row)

    def _apply3(self, ev):
        k = ev.get("kind")
        q = ev.get("person")
        if k in ("unsupported13", "held13", "interpret_rejected13", "held_alias13", "max_level13"):
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            if k == "max_level13":
                ps.lists["max_levels13"].append(dict(ev, status="active"))
                return {"class": "max_level13", "log": self._nolog(q, ev, "max_level13_condition_only")}
            if k == "held_alias13":
                ps.lists["held_alias13"].append(ev)
                return {"class": "held_alias13", "log": self._nolog(q, ev, "held_alias13_not_applied")}
            ps.lists["unsupported13"].append(ev)
            return {"class": k, "log": self._nolog(q, ev, f"{k}_no_weight_change")}
        if k == "withdrawal" and (ev.get("target") or {}).get("item"):
            t = ev["target"]
            sk = W2.scope_key(t.get("scope"))
            for e in self.p[q].lists["max_levels13"]:
                if e["status"] == "active" and e["target"]["item"] == t["item"] and W2.scope_key(e["target"].get("scope")) == sk:
                    e["status"] = "withdrawn_with_wish"
                    e["withdrawn_by"] = ev.get("utterance_id")
        with fast_weights():                                 # 直接 _apply3 を呼ぶ時も速い版で（旧版の格子の列挙は K=11 で 9^10 回まわる）
            r = super()._apply3(ev)
        if q in self.p:
            self._budget_log(q, ev)
        return r

    def max_levels_active(self):
        return [dict(e, person=q) for q, ps in self.p.items() for e in ps.lists["max_levels13"] if e["status"] == "active"]

    def unsupported_all(self):
        return [dict(e, person=q) for q, ps in self.p.items() for e in ps.lists["unsupported13"]]

    # ------------------------------------------------------------ 重み
    def person_model(self, q, mode="B", base_id=None, policy=None):
        with fast_weights():
            m = super().person_model(q, mode, base_id, policy)
        K = len(m.get("items_evaluable") or [])
        b = W13.budget(K)
        if K == 0:
            st = "no_items"
        elif mode in ("B", "Bplus") and not b["grid_applicable"]:
            st = "no_hypothesis"                     # 格子の仮説が 0（K≥11）。重みは空で、その人物の効用は全候補で 0 になる（黙って外さず、ここに記録する）
        elif mode in ("B", "Bplus") and b["grid_hypotheses"] == 1:
            st = "single_hypothesis"
        else:
            st = "ok"
        m["weights_status"] = st
        m["budget"] = b
        return m
