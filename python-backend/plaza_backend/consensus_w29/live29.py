"""実行時の接続（pw-live-v29）。候補ごとの生の物理量を測り、select29 で採点し、v28 の pipeline が読む形の結果と、次の巡の再要求の判定に使う改善機会を返す。

測定は候補ごとに独立なので、複製した処理に分けて測ってよい（値・順位は変わらない。分割が失敗した時は一つの処理で測り直す）。
"""
import json
import math
import os
import signal
import tempfile
import time
from pathlib import Path

import numpy as np

from ..consensus_w9 import meaning9 as M9
from . import criteria29 as CR
from . import records29 as RC
from . import rerequest29 as RR
from . import select29 as SL

SELECT29_VERSION = "pw-select-v29"


class LiveSrc:
    """候補の一覧と評価器から、項目・範囲ごとの値の列を作る。needs に挙げた列は、まとめて分割して測る。"""

    def __init__(self, ev, cands, base_cand, pms, meaning_settings=None, n_proc=1):
        self.ev, self.cands, self.base_cand, self.pms, self.ms, self.n_proc = ev, cands, base_cand, pms, meaning_settings, n_proc
        self.n, self._c, self._p, self._met, self.crits = len(cands), {}, {}, {}, {}
        self.init_trees = sum(1 for o in ev.scene13.spec["initial"]["objects"] if o["type"] == "tree") if hasattr(ev, "scene13") else None
        self.measure_mode = "serial"

    @staticmethod
    def key(item, scope):
        return f"{item}|{CR.skey(scope)}"

    def _val(self, cand, item, scope):
        try:
            v = self.ev.value(cand, item, scope)
        except KeyError:
            return math.nan
        return math.nan if v is None else float(v)

    def _rows(self, part, needs):
        return np.array([[self._val(c, it, sc) for it, sc in needs] for c in part], dtype=float).reshape(len(part), len(needs))

    def prepare(self, needs):
        need = [(it, sc) for k, (it, sc) in sorted({self.key(it, sc): (it, sc) for it, sc in needs}.items()) if k not in self._c]
        if not need or not self.n:
            return
        M = None
        if self.n_proc > 1 and self.n >= 200:
            M = self._fork(need)
        if M is None:
            M = self._rows(self.cands, need)
        for j, (it, sc) in enumerate(need):
            self._c[self.key(it, sc)] = M[:, j]

    def _fork(self, need):
        d = Path(tempfile.mkdtemp(prefix="pw29_"))
        pids = []
        try:
            for i in range(self.n_proc):
                pid = os.fork()
                if pid == 0:
                    code = 1
                    try:
                        np.save(d / f"{i}.npy", self._rows(self.cands[i::self.n_proc], need))
                        code = 0
                    finally:
                        os._exit(code)
                pids.append(pid)
            if not self._join(pids):
                return None
            M = np.full((self.n, len(need)), np.nan)
            for i in range(self.n_proc):
                M[i::self.n_proc] = np.load(d / f"{i}.npy")
            self.measure_mode = f"fork{self.n_proc}"
            return M
        finally:
            for x in d.glob("*.npy"):
                x.unlink()
            d.rmdir()

    @staticmethod
    def _join(pids, limit=1200.0):
        """自分が作った処理の終了を待つ。時間を超えたら、自分が作った処理だけを止め、一つの処理で測り直す。"""
        t0, left, ok = time.time(), set(pids), True
        while left:
            for p in list(left):
                q, st = os.waitpid(p, os.WNOHANG)
                if q:
                    left.discard(p)
                    ok = ok and os.waitstatus_to_exitcode(st) == 0
            if left and time.time() - t0 > limit:
                for p in left:
                    os.kill(p, signal.SIGKILL)
                    os.waitpid(p, 0)
                return False
            if left:
                time.sleep(0.05)
        return ok

    def col(self, item, scope):
        k = self.key(item, scope)
        if k not in self._c:
            self.prepare([(item, scope)])
        a = self._c.get(k)
        return None if a is None or np.isnan(a).all() else a

    def base(self, item, scope):
        v = self._val(self.base_cand, item, scope)
        return None if math.isnan(v) else v

    def H(self, item):
        try:
            u = float(self.ev.s_of(1e-3, item))
        except KeyError:
            return None
        return None if u <= 0 else round(1e-3 / u, 6)                 # 尺度の上限（逆数の丸め誤差を除く）

    def meaning(self, c):
        m = ((self.pms.get(c["person"]) or {}).get("meaning") or {}).get((c["item"], c["scope_key"]))
        return (m or {}).get("mode")

    def proxy(self, item, scope, mode):
        k = (self.key(item, scope), mode)
        if k not in self._p:
            v = self.col(item, scope)
            out = np.full(self.n, np.nan)
            for i, c in enumerate(self.cands):
                x = None if v is None or np.isnan(v[i]) else M9.proxy_satisfaction(self.ev, c, item, scope, mode, v[i], self.ms)
                if x is not None and "s" in x:
                    out[i] = x["s"]
            self._p[k] = None if np.isnan(out).any() else out
        return self._p[k]

    def met(self, ev_id):
        return self._met.get(ev_id)

    def increased(self, item, person):
        cs = [c for c in self.crits.get(person) or [] if c["parent"] == CR.parent_of(item)] or [{"item": item, "scope": None}]
        ok, any_ = np.zeros(self.n, dtype=bool), False
        for c in cs:
            v, b = self.col(c["item"], c["scope"]), self.base(c["item"], c["scope"])
            if v is not None and b is not None and not np.isnan(v).any():
                ok, any_ = ok | (v > b + CR.EPS), True
        return ok if any_ else None


def tie_rank_of(cands):
    """v28 の同点規則 tie-public-change-v1 の鍵（変えた物の数・移動距離・領域の面積の変化・物理配置の鍵）の順位。"""
    ks = [(c.get("change") or {}) for c in cands]
    ks = [(ch.get("objects_changed", c["n_edits"]), ch.get("move_distance_m", 0.0), ch.get("region_area_change_m2", 0.0), c.get("physical_key") or c["cand_id"], c.get("identity_key") or "", c["order"]) for ch, c in zip(ks, cands)]
    r = np.empty(len(cands), dtype=int)
    r[sorted(range(len(cands)), key=ks.__getitem__)] = np.arange(len(cands))
    return r


def split_extra(cands, extra, og, base_id):
    """名指しの対象 ID の操作（移動・その条件つきの追加・移動の後の通り道）と、それ以外の追加の条件を分ける。戻り値: (名指しの未達数, 記録, 名指しでない今回の条件 {ev_id: (記録, 達否の列)})。
    上限（max_level13）は criteria29 が評価するので、ここでは数えない。"""
    n = len(cands)
    unmet, rec, other = np.zeros(n, dtype=int), {}, {}
    if extra is None:
        return unmet, rec, other
    for i, c in enumerate(cands):
        for x in extra({"cand_id": c["cand_id"]}, c) or []:
            if x.get("source") == "max_level13":
                continue
            named = bool(x.get("target_id") or x.get("object_id")) or x.get("source") in ("move9", "move10", "move7", "path11") or "move" in str(x.get("record_kind")) or "target_moved" in json.dumps(x.get("key"), ensure_ascii=False, default=str)
            k = f"{x.get('source')}|{x.get('record_kind')}|{x.get('ev_id')}"
            r = rec.setdefault(k, {"source": x.get("source"), "record_kind": x.get("record_kind"), "ev_id": x.get("ev_id"), "person": x.get("person"), "utterance_id": x.get("utterance_id"), "named": named, "valid": x.get("valid"), "n_met": 0, "n_unmet": 0, "n_na": 0})
            m = x.get("met")
            r["n_met" if m is True else "n_unmet" if m is False else "n_na"] += 1
            if named:
                unmet[i] += m is False
            elif x.get("valid") == "this_turn":
                other.setdefault(k, (x, np.full(n, np.nan)))[1][i] = np.nan if m is None else float(m)
    return unmet, rec, other


def choose29(ev, cands, pms, og, base_cand, settings, *, store, persons, base_id, next_id, props, texts, extra, named_ids, opps, stage, lam, meaning_settings=None, n_proc=1, sink=None):
    """1 回の選択。戻り値は pipeline28 が読む鍵（rows・by_id・chosen・ties・selection_rule …）と、v29 の記録（v29）。"""
    def val_at(pid, item, scope):
        if pid == base_id:
            return src.base(item, scope)
        if pid not in props:
            return None
        v = src._val(props[pid], item, scope)
        return None if math.isnan(v) else v
    src = LiveSrc(ev, cands, base_cand, pms, meaning_settings, n_proc)
    built = RC.build_all29(store, persons, base_id, val_at, texts)
    named_unmet, ex_rec, other = split_extra(cands, extra, og, base_id)
    crits, ops, comps = {}, {}, {}
    for p in persons:
        add, ops[p] = CR.op_criteria29(p, built[p], og, src.base)
        crits[p] = built[p]["criteria"] + add
        comps[p] = RC.comparisons29(store, p, base_id)[0]
        have = {(c["parent"], c["scope_key"]) for c in crits[p]}
        for k, (x, a) in sorted(other.items()):                                                  # 場所への追加など、値で書けない今回の依頼。親の評価がなければ達否 0/1 の当巡だけの項目
            if x.get("person") != p or x.get("item") is None:
                continue
            s = (CR.parent_of(x["item"]), f"{x.get('scope_key')}#op")
            if (s[0], x.get("scope_key")) in have or s in have or np.isnan(a).any():
                ops[p].append({"ev_id": x.get("ev_id"), "utterance_id": x.get("utterance_id"), "item": x["item"], "scope_key": x.get("scope_key"), "use": "recorded_only", "source": x.get("source")})
                continue
            have.add(s)
            src._met[k] = a
            crits[p].append({"person": p, "parent": s[0], "item": x["item"], "scope": None, "scope_key": s[1], "type": "op_binary", "q": None, "a": None, "ev_id": x.get("ev_id"), "op_ev_id": k, "utterance_id": x.get("utterance_id"), "span": None, "this_turn": True, "utterance_ids": [x.get("utterance_id")]})
            ops[p].append({"ev_id": x.get("ev_id"), "utterance_id": x.get("utterance_id"), "item": x["item"], "scope_key": x.get("scope_key"), "use": "this_turn_item_binary", "source": x.get("source")})
        for g in og:                                                                             # 復元など値の目標を作れない操作
            c = next((c for c in crits[p] if c["type"] == "op_binary" and c.get("op_ev_id") == g.get("ev_id")), None)
            if c is not None:
                from ..consensus_w5 import select5 as S5
                st = dict(S5.SETTINGS5, **(settings or {}))
                m = [S5.goal_status5(ev, g, cc, base_cand, st["op_goal_eps"], st["restore_reading"]).get("met") for cc in cands]
                src._met[g["ev_id"]] = np.array([np.nan if x is None else float(x) for x in m])
    hards = [h for p in persons for h in built[p]["hards"]]
    src.crits = crits
    src.prepare([(c["item"], c["scope"]) for p in persons for c in crits[p] if c["type"] not in ("waived", "op_binary")] + [(h["item"], h["scope"]) for h in hards])
    rr = {p: RR.judge(p, built[p], opps, base_id, src.base, texts) for p in persons}
    geom = np.array([len(c["features"].get("geometry_violations") or []) for c in cands])
    ne, tr = np.array([c["n_edits"] for c in cands]), tie_rank_of(cands)
    kw = dict(persons=persons, criteria=crits, hards=hards, comparisons=comps, src=src, geom=geom, n_edits=ne, tie_rank=tr, named_unmet=named_unmet, wset=store.settings)
    res = SL.score29(r={p: rr[p]["r"] for p in persons}, stage=stage, lam=lam, **kw)
    res0 = SL.score29(r={p: {} for p in persons}, stage=stage, lam=0.0, **kw)                      # 補正なしの第一候補（記録だけ）
    i = res["chosen"] if res["chosen"] is not None else res["first_by_key"]
    opp = opportunities(persons, built, src, res, geom, i) if res["status"] == "ok" else {}
    out = legacy_view(cands, base_cand, persons, res, src, ne, geom, tr)
    v29 = {"version": SELECT29_VERSION, "stage": stage, "lambda": lam, "status": res["status"], "base_id": base_id, "next_id": next_id, "chosen": None if res["chosen"] is None else cands[res["chosen"]]["cand_id"],
           "first_without_adjustment": None if res0["first_by_key"] is None else cands[res0["first_by_key"]]["cand_id"], "rank_without_adjustment_of_chosen": None if i is None else int(res0["rank"][i]),
           "persons": {p: person_view(p, built[p], ops[p], rr[p], res, i, src, comps[p]) for p in persons}, "held_in_scoring": res["held"], "hards": hards, "hard_met_chosen": [None if np.isnan(x) else bool(x) for x in res["hard_met"][:, i]] if len(hards) and i is not None else [],
           "hard_short_chosen": [None if np.isnan(x) else float(x) for x in res["hard_short"][:, i]] if len(hards) and i is not None else [], "compromise_estimate": res.get("compromise_estimate"), "named_conditions": list(ex_rec.values()), "named_unmet_chosen": None if i is None else int(named_unmet[i]),
           "not_applicable_persons": res["not_applicable_persons"], "opportunities": opp, "measure_mode": src.measure_mode, "n_candidates": len(cands), "n_columns": len(src._c)}
    if sink is not None:
        sink({"next_id": next_id, "base_id": base_id, "cand_id": [c["cand_id"] for c in cands], "columns": dict(src._c), "total": res["total"], "F": res["F"], "rank": res["rank"], "geom": geom, "n_edits": ne, "tie_rank": tr, "U": {p: res["per"][p]["U"] for p in persons},
              "s": {f"{p}|{k}": v for p in persons for k, v in res["per"][p]["s"].items()}, "ops": [c["ops"] for c in cands]})
    return dict(out, v29=v29)


def opportunities(persons, built, src, res, geom, i):
    """第 next 案を選んだ時の、登録済みの増加の希望ごとの改善機会（幾何・明示必須を守る候補の中）。次の巡の再要求の判定に渡す。"""
    ok, out = (geom == 0) & (res["hard_unmet"] == 0), {}
    for p in persons:
        for c in built[p]["criteria"]:
            if c["type"] in CR.SEEK:
                v, b = src.col(c["item"], c["scope"]), src.base(c["item"], c["scope"])
                ch = None if v is None or np.isnan(v[i]) else float(v[i])
                out[RR.okey(p, (c["parent"], c["scope_key"]))] = RR.opportunity(p, c, b, ch, [] if v is None else v[ok & ~np.isnan(v)])
    return out


def person_view(p, built, ops, rr, res, i, src, comps):
    per = res["per"][p]
    rows = []
    for k, xs in per["subs"].items():
        for x in xs:
            c = x["c"]
            v = None if c["type"] in ("waived", "op_binary") else src.col(c["item"], c["scope"])
            b = None if v is None else src.base(c["item"], c["scope"])
            n = None if v is None or i is None else float(v[i])
            rows.append({"parent": k, "item": c["item"], "scope_key": c["scope_key"], "type": c["type"], "q": c.get("q"), "a": c.get("a"), "formula": x["formula"], "flag": x["flag"], "base_value": b, "value": n, "s": None if i is None else round(float(x["s"][i]), 6),
                         "ratio_to_a": None if n is None or not c.get("a") else n / c["a"], "utterance_ids": c["utterance_ids"], "span": c.get("span"), "this_turn": bool(c.get("this_turn"))})
    w = per["weights"]
    return {"K": w["K"], "weights_status": w["status"], "b": w["b"], "r": rr["r"], "r_used": w["r_used"], "w": w["w"], "dropped": w["dropped"], "original_conflict": w["original_conflict"], "comparisons": comps, "items": rows, "U_chosen": None if i is None else float(per["U"][i]),
            "held": built["held"], "recorded": built["recorded"], "log": built["log"], "concessions": built["concessions"], "ops": ops, "rerequest": {q: rr[q] for q in ("evidence", "rejected", "lapsed")}}


def legacy_view(cands, base_cand, persons, res, src, ne, geom, tr):
    """pipeline28 が読む形。全候補の簡単な行と、上位・選択・基準案の内訳だけを作る。"""
    full = {int(x) for x in res["order"][:5]} | {j for j, c in enumerate(cands) if c["n_edits"] == 0}
    rows = []
    for j in res["order"]:
        j = int(j)
        per = {}
        for p in persons:
            q = res["per"][p]
            per[p] = {"U": float(q["U"][j]), "D": float(q["D"][j]), "s": {}, "w": {}, "detail": {}}
            if j in full:
                per[p].update(s={k: round(float(v[j]), 6) for k, v in q["s"].items()}, w={k: round(v, 6) for k, v in q["weights"]["w"].items()},
                              detail={k: [{"scope_key": x["c"]["scope_key"], "type29": x["c"]["type"], "value": None if x["c"]["type"] in ("waived", "op_binary") else float(src.col(x["c"]["item"], x["c"]["scope"])[j]), "s": round(float(x["s"][j]), 6), "formula": x["formula"]} for x in v] for k, v in q["subs"].items()})
        un = int(res["hard_unmet"][j] + res["named_unmet"][j])
        rows.append({"cand_id": cands[j]["cand_id"], "order": cands[j]["order"], "n_edits": int(ne[j]), "geom": int(geom[j]), "F": float(res["F"][j]), "M": round(1e-4 * int(ne[j]), 9), "total": float(res["total"][j]), "rank": int(res["rank"][j]), "per_person": per, "op_goals": [], "op_unmet": int(res["named_unmet"][j]),
                     "level_unmet": int(res["hard_unmet"][j]), "unmet_total": un, "unmet_each": un, "unmet_dedup": un, "unmet_dedup_v9_key": un, "n_not_applicable": 0, "conditions": [], "tie_key": (int(tr[j]),)})
    b = rows[0]
    h = lambda x: (x["geom"] > 0, x["level_unmet"] > 0, x["op_unmet"], x["total"])  # noqa: E731
    ties = [x["cand_id"] for x in rows if h(x) == h(b)]
    return {"rows": rows, "chosen": b["cand_id"], "ties": ties, "n_ties": len(ties), "by_id": {x["cand_id"]: x for x in rows}, "rank": {x["cand_id"]: x["rank"] for x in rows}, "persons": list(persons), "selection_rule": "v29", "rules": {"unmet_count": "hard+named"},
            "status29": res["status"], "effective_settings": {"select29_version": SELECT29_VERSION}}
