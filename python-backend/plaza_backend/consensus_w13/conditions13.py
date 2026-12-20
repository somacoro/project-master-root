"""その巡の達成条件（pw-conditions-v13、開発版・未採用）。conditions12 の条件に、否定の上限条件（max_level13）を足す。

  上限条件 … 人物 p の項目 k（範囲 S）の値が上限以下か。鍵は ("le", 人物, 項目, 範囲の鍵, 上限)。値が数えられない時は判定不能（met=None。未達に数えない）
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w12 import conditions12 as CD12

CONDITIONS13_VERSION = "pw-conditions-v13"


def max_level_conditions(ev, store):
    lv = store.max_levels_active() if hasattr(store, "max_levels_active") else []

    def fn(row, c):
        out = []
        for e in lv:
            t = e["target"]
            try:
                v = ev.value(c, t["item"], t.get("scope"))
            except Exception:
                v = None
            met = None if v is None else bool(v <= e["level"]["value"] + 1e-9)
            out.append({"source": "max_level13", "record_kind": "max", "ev_id": e.get("ev_id"), "person": e["person"], "utterance_id": e.get("utterance_id"), "valid": "persistent", "item": t["item"],
                        "scope_key": W2.scope_key(t.get("scope")), "key": ("le", e["person"], t["item"], W2.scope_key(t.get("scope")), e["level"]["value"], None), "met": met, "value": v,
                        "skipped": v is None})
        return out
    return fn, {"n_max_levels": len(lv)}


def conditions13(scene, ev, base_cand, store, base_id, rules, cache=None, meaning_settings=None, cx=None):
    fn12, summary = CD12.conditions12(scene, ev, base_cand, store, base_id, rules, cache, meaning_settings, cx)
    fn13, s13 = max_level_conditions(ev, store)
    if not s13["n_max_levels"]:
        return fn12, dict(summary or {}, v13=s13)
    return (lambda row, c: list(fn12(row, c)) + list(fn13(row, c))), dict(summary or {}, v13=s13)
