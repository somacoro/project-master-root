"""人物別の記録（pw-records-v19、開発版・未採用）。RecordStore18 に、数量の水準の置換と撤回の局所修正を足す（重みの更新・尤度・選択は変えない）。

v19 の数量の対照（analysis/spatial_step2_pw_v19_sem.py の QD16・QD18）で分かったこと:
  ・上限の言い直し（「2 本まで」の後に「3 本まで」）で、古い上限が有効のまま残り、両方が達成条件に数えられる（古い厳しい上限が効き続け、同じ項目の条件が二重になる）。下限の水準は旧版でも後の表明に置き換わる
  ・希望の撤回（「やっぱり木はいりません。取り下げます」）で、希望と既定の最低水準は失効するが、数量を述べた下限の水準が有効のまま残り、撤回した希望の数量が達成条件に数えられ続ける
規則（rules19r。個別に切れる）:
  max_replace19            … 同じ人物・項目・範囲の上限（max_level13）は、後の表明が前の表明に置き換わる（前のものは status=superseded19。記録は残す）
  withdraw_stated_levels19 … 撤回で、同じ人物・項目の有効な下限の水準（数量を述べたもの・維持の水準を含む）を失効させる（status=withdrawn_with_wish19）。範囲を述べない撤回は全ての範囲、範囲つきの撤回は同じ範囲だけ
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w13 import interpret13 as I13
from ..consensus_w18.records18 import RecordStore18

RECORDS19_VERSION = "pw-records-v19"
RULES19R_DEFAULT = {"max_replace19": True, "withdraw_stated_levels19": True}


class RecordStore19(RecordStore18):
    version = RECORDS19_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False, rules13=None, rules15r=None, rules18r=None, rules19r=None):
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade, rules13=rules13, rules15r=rules15r, rules18r=rules18r)
        self.r19 = dict(RULES19R_DEFAULT, **(rules19r or {}))
        for ps in self.p.values():
            ps.lists.setdefault("level_changes19", [])

    def _apply3(self, ev):
        k, q = ev.get("kind"), ev.get("person")
        if k == "max_level13" and self.r19["max_replace19"] and q in self.p:
            t = ev.get("target") or {}
            sk = W2.scope_key(t.get("scope"))
            for e in self.p[q].lists.get("max_levels13", []):
                if e.get("status") == "active" and (e.get("target") or {}).get("item") == t.get("item") and W2.scope_key((e.get("target") or {}).get("scope")) == sk:
                    e["status"], e["superseded_by"] = "superseded19", ev.get("utterance_id")
                    self.p[q].lists["level_changes19"].append({"rule": "max_replace19", "item": t.get("item"), "scope_key": sk, "from": (e.get("level") or {}).get("value"), "to": (ev.get("level") or {}).get("value"),
                                                               "old_utterance_id": e.get("utterance_id"), "utterance_id": ev.get("utterance_id")})
        r = super()._apply3(ev)
        if k == "withdrawal" and self.r19["withdraw_stated_levels19"] and q in self.p and (ev.get("target") or {}).get("item"):
            t = ev["target"]
            item = I13.ALIASES.get(t["item"], t["item"])
            sk = W2.scope_key(t.get("scope"))
            for e in self.p[q].lists.get("levels", []):
                tt = e.get("target") or {}
                if e.get("status", "active") == "active" and tt.get("item") == item and (sk == "site" or W2.scope_key(tt.get("scope")) == sk):
                    e["status"], e["superseded_by"] = "withdrawn_with_wish19", ev.get("utterance_id")
                    self.p[q].lists["level_changes19"].append({"rule": "withdraw_stated_levels19", "item": item, "scope_key": W2.scope_key(tt.get("scope")), "from": (e.get("level") or {}).get("value"), "to": None,
                                                               "level_source": (e.get("level") or {}).get("source"), "old_utterance_id": e.get("utterance_id"), "utterance_id": ev.get("utterance_id")})
        return r
