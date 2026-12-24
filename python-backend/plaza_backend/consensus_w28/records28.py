"""人物別の記録（pw-records-v28）。RecordStore24 の、最低水準（下限）の置き換えだけを直す。重みの更新・尤度・希望・上限・比較・撤回の扱いは変えない。

同じ人物・項目・範囲・種類の、有効な下限どうしの扱い（新しい表明 → 有効な下限）:
  自動の存在下限 → 自動                … 置き換える（従来どおり）
  自動の存在下限 → 明示・維持・必須・未確定 … 置き換えない。先の下限が値で上回るなら、自動の側は記録（covered_levels28）だけ。上回らなければ両方を残す
  明示の数量     → 全て                … 置き換える（従来どおり。言い直し・訂正）
  維持・必須・未確定 → 自動            … 置き換える
  維持・必須・未確定 → 明示・維持・必須・未確定 … 新しい値が先の値以上なら置き換える。低ければ先の下限も残す（明示した条件を、弱い言い直しで下げない）
変化は全て level_changes28 に残す。撤回は従来どおり（ベンチの希望の撤回は、台数の水準にも及ぶ）。
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w7.records7 import level_key
from ..consensus_w24.records24 import RecordStore24
from . import RECORDS28_VERSION
from . import origin28 as OR


def cls_of(e):
    return (e.get("origin28") or {}).get("cls") or OR.UNDETERMINED


class RecordStore28(RecordStore24):
    version = RECORDS28_VERSION

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for ps in self.p.values():
            ps.lists.setdefault("covered_levels28", [])
            ps.lists.setdefault("level_changes28", [])

    def _apply3(self, ev):
        k, q = ev.get("kind"), ev.get("person")
        if k == "level_goal" and q in self.p:
            return self._level28(ev, q)
        r = super()._apply3(ev)
        if k == "withdrawal" and q in self.p and (ev.get("target") or {}).get("item") == "seats" and "ベンチ" in str(ev.get("span")):
            sk = W2.scope_key((ev["target"] or {}).get("scope"))
            for lst in ("levels", "max_levels13"):
                for e in self.p[q].lists.get(lst, []):
                    t = e.get("target") or {}
                    if e.get("status", "active") == "active" and t.get("item") == "bench_count" and (sk == "site" or W2.scope_key(t.get("scope")) == sk):
                        e["status"], e["superseded_by"] = "withdrawn_with_wish28", ev.get("utterance_id")
                        self.p[q].lists["level_changes28"].append({"rule": "bench_withdrawal", "list": lst, "item": "bench_count", "scope_key": W2.scope_key(t.get("scope")), "from": e["level"]["value"], "to": None, "old_utterance_id": e.get("utterance_id"), "utterance_id": ev.get("utterance_id")})
        return r

    def _level28(self, ev, q):
        ps, key, c, v = self.p[q], level_key(ev), cls_of(ev), float(ev["level"]["value"])
        same = [e for e in ps.lists["levels"] if e.get("status") == "active" and level_key(e) == key]
        ps.counter += 1
        ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}", status="active")
        ps.evidence.append(ev)

        def note(e, action):
            ps.lists["level_changes28"].append({"rule": action, "item": key[0], "scope_key": key[1], "bound": key[2], "old": {"cls": cls_of(e), "value": e["level"]["value"], "utterance_id": e.get("utterance_id"), "ev_id": e.get("ev_id")},
                                                "new": {"cls": c, "value": ev["level"]["value"], "utterance_id": ev.get("utterance_id"), "ev_id": ev["ev_id"]}})
        if c == OR.AUTO:
            strong = [e for e in same if cls_of(e) != OR.AUTO and float(e["level"]["value"]) >= v - 1e-9]
            if strong:
                for e in strong:
                    note(e, "auto_covered_by_stated")
                ps.lists["covered_levels28"].append(dict(ev, status="covered_by_stated28", covered_by=[e["ev_id"] for e in strong]))
                return {"class": "level_covered_by_stated28", "item": key[0], "scope_key": key[1], "log": self._nolog(q, ev, "level_covered_no_change")}
        cls = "level_new"
        for e in same:
            o, old = float(e["level"]["value"]), cls_of(e)
            replace = c == OR.QUANTITY or old == OR.AUTO or (c != OR.AUTO and v >= o - 1e-9)
            if replace:
                cls = "level_restated" if abs(o - v) < 1e-9 else "level_updated"
                e["status"], e["superseded_by"] = "superseded", ev.get("utterance_id")
            elif cls == "level_new":
                cls = "level_added_beside28"
            note(e, "superseded" if replace else "both_kept")
        ps.lists["levels"].append(ev)
        return {"class": cls, "item": key[0], "scope_key": key[1], "log": self._nolog(q, ev, "level_recorded_no_weight_change")}

    def export_records(self, q):
        """records24 の一覧に、下限の由来・覆われた自動の下限・置き換えの記録を足す。"""
        out = super().export_records(q)
        ps = self.p[q]
        lv = iter(ps.lists.get("levels", []))
        for r in out:
            if r["type"] == "level":
                e = next(lv, None)
                if e is not None:
                    r["origin28"] = {x: (e.get("origin28") or {}).get(x) for x in ("cls", "ranking", "why")}
        for e in ps.lists["covered_levels28"]:
            t = e.get("target") or {}
            out.append({"type": "covered_levels28", "person": q, "item": t.get("item"), "status": e["status"], "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id"),
                        "detail": {"scope_key": W2.scope_key(t.get("scope")), "value": e["level"]["value"], "covered_by": e["covered_by"]}})
        for x in ps.lists["level_changes28"]:
            out.append({"type": "level_changes28", "person": q, "item": x["item"], "status": x["rule"], "utterance_ids": [x.get("utterance_id") or (x.get("new") or {}).get("utterance_id")], "spans": [], "base_proposal_id": None, "detail": x})
        return out
