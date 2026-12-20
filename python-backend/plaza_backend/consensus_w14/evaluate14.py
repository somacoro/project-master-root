"""独立評価（pw-evaluate-v14、開発版・未採用）。評価側だけが使う。支援側のモジュールはこのモジュールを読み込まない。

v13 の evaluate13 からの修正:
  1. 測定の鍵: evaluate13.measure は基準案・次案・候補に同じ cand_id="EVAL" を与え、measures13.Evaluator13 が配置の鍵のない候補をこの ID・測定群・範囲で再利用していた。
     ここでは配置の内容の鍵（state_key: 物体 ID・種類・位置・向き・置き場・領域の形と variant の正規形）＋環境の鍵＋項目＋範囲＋測定定義の版でだけ値を再利用する。
     物体の由来（初期か追加か）は ID と公開の初期配置との照合で決まる（registry13.provenance）ので、ID を含む内容の鍵で区別が保たれる。physical_key（種類・位置・向きだけ）は使わない。
  2. 参照測定: Measurer.reference はキャッシュを使わず、毎回新しい評価器で測る。
  3. 舗装の面での中央通過（route_*_paved）は地表モデルを渡して測る（evaluate13 は渡しておらず None になっていた）。
  4. 次案の種類: proposed／no_change／invalid／no_agreement／technical_failure／missing／not_run を区別し、無効案を基準案に置き換えて採点しない。
  5. 重点の出所: (a) 公開原発話から評価側の規則で独立に判定（focus_public14）、(b) 評価側の事前設定の条件（focus=True）を別々に集計する。(a) が不明でも (b) へ黙って置き換えない。
  6. 分母: planned → 除外（理由ごと）→ evaluable → 改善余地なし等 → with_opportunity → joint_available（他者の既充足 0 件は別）→ joint_selected。
     FH は直接提案する方式なので、候補集合を前提とする量は「共通編集権限での実現可能性」と呼び、実際の提案結果と分ける。
"""
import hashlib
import json
import re
import unicodedata

from ..consensus_w import scene_w as SW
from ..consensus_w13 import measures13 as M13
from ..consensus_w13 import registry13 as R13
from .keys14 import state_key  # noqa: F401（評価側も同じ定義。旧い呼び出し EV14.state_key のため再公開）

EVALUATE14_VERSION = "pw-evaluate-v14"
OLD_SITE_ITEMS = ("seats", "rest_seats", "lawn_area", "event_area", "bench_count")
SURF = {"surf_paved": ("paved",), "surf_lawn": ("lawn",), "surf_soil": ("soil",)}
NEXT_KINDS = ("proposed", "no_change", "invalid", "no_agreement", "technical_failure", "missing", "not_run")
EXCLUDE_KINDS = {"invalid": "invalid_proposal", "no_agreement": "no_agreement", "technical_failure": "technical_failure", "missing": "missing", "not_run": "not_run"}


def _def_version():
    """測定定義の版: measures13・registry13 の版の名前と、このファイルの測定関数の版。"""
    return "|".join([M13.__name__, getattr(R13, "MEASURES13_VERSION", "pw-measures-v13"), EVALUATE14_VERSION])


DEF_VERSION = _def_version()


class Measurer:
    """評価側の測定器。value はキャッシュつき（内容の鍵）、reference はキャッシュなし。"""

    def __init__(self, scene, scopes, surface_model=None, cache=True):
        self.scene, self.scopes, self.cache = scene, scopes, cache
        self.env_key = R13.env_key13(scene.spec)
        self.surface_model = surface_model
        self._c = {}
        self.n_computed = 0
        self.n_reused = 0
        self._ev = None
        self._rv = None

    def _sm(self, fresh=False):
        if self.surface_model is not None and not fresh:
            return self.surface_model
        from ..consensus_w9 import surface9 as SF9
        return SF9.SurfaceModel(self.scene, annotations=None, overlays=[], scopes=self.scopes)

    def _compute(self, st, item, scope_label, fresh):
        sc = None if scope_label is None else {"kind": "geographic", "label": scope_label}
        skey = state_key(st)
        if item in M13.ITEMS13 or item in M13.V12_ITEM_ALIASES:
            if fresh or self._ev is None:
                ev = M13.Evaluator13(None, self.scene, self._sm(fresh), scopes=self.scopes, strict_env=False)
                if not fresh:
                    self._ev = ev
            else:
                ev = self._ev
            return ev.value({"cand_id": f"EVAL14:{skey}", "identity_key": f"S:{skey}", "state": st.to_json()}, item, sc)
        if item in OLD_SITE_ITEMS:
            if sc is None:
                return float(self.scene.features(st)[item])
            from ..consensus_w2.geo import RegionalValues
            if fresh or self._rv is None:
                rv = RegionalValues(self.scene)
                if not fresh:
                    self._rv = rv
            else:
                rv = self._rv
            return rv.value({"cand_id": f"EVAL14:{skey}", "state": st.to_json(), "physical_key": f"S:{skey}"}, item, self.scopes.get(scope_label))
        if item in SURF:
            a = self._sm(fresh).area(st, SURF[item], scope_label)
            return None if a is None else a["usable"]
        return None

    def value(self, state, item, scope_label=None):
        st = state if isinstance(state, SW.State) else SW.State.from_json(state)
        k = (state_key(st), self.env_key, item, scope_label, DEF_VERSION)
        if self.cache and k in self._c:
            self.n_reused += 1
            return self._c[k]
        v = self._compute(st, item, scope_label, fresh=False)
        v = None if v is None else float(v)
        self.n_computed += 1
        if self.cache:
            self._c[k] = v
        return v

    def reference(self, state, item, scope_label=None):
        st = state if isinstance(state, SW.State) else SW.State.from_json(state)
        v = self._compute(st, item, scope_label, fresh=True)
        return None if v is None else float(v)


# ------------------------------------------------------------------------------------ 公開原発話からの重点の独立判定（評価側の規則。方式の推定・解釈を使わない）
EVAL_WORDS = [("屋根の下", "covered_seats"), ("屋根", "covered_seats"), ("ステージ", "stage_center_link"), ("舗装", "surf_paved"), ("机", "social_spots"), ("テーブル", "social_spots"),
              ("新しい木", "planted_trees"), ("木", "planted_trees"), ("芝生", "lawn_area"), ("芝", "lawn_area"), ("座れる場所", "seats"), ("座る場所", "seats"), ("席", "seats"), ("ベンチ", "seats"),
              ("イベント", "event_area"), ("出店", "setup_units"), ("テント", "setup_units")]
LABELS = ("東", "西", "南", "北", "中央", "真ん中")
RX_UNIQUE = re.compile(r"(?P<w>[^、。]{1,14}?)(?:が|を|は)?(?:一番|いちばん|何より|特に|最も)(?:大事|大切|ほしい|欲しい|重要|優先)|(?:一番|特に|何より)(?P<w2>[^、。]{1,14}?)(?:が|を)(?:ほしい|欲しい|大事|大切)")
RX_PAIR = re.compile(r"(?P<b>[^、。]{1,16}?)より(?:も)?(?P<a>[^、。]{1,16}?)(?:を|の方を|のほうを|が)(?:優先|大事|重視|大切)")
RX_INDIRECT = re.compile(r"(?P<a>[^、。]{1,10}?)(?:を|が)(?:削っ|減らし|狭くし|なくし)てまで(?P<b>[^、。]{0,12}?)(?:を)?(?:増やさ|足さ|広げ|置か|植え)なくて(?:も)?(?:いい|よい|大丈夫)")
RX_WITHDRAW = re.compile(r"(?P<w>[^、。]{1,14}?)(?:は|を)?(?:もう(?:いい|いらない|大丈夫|要らない)|取り下げ|なしで(?:いい|よい))")
RX_PERSIST = re.compile(r"今後も|これからも|ずっと|いつも|引き続き|次からも")
RX_THIS = re.compile(r"今回は|今回だけ|この案では|今だけ")
RX_DESIRE = re.compile(r"ほしい|欲しい|たい|してほしい|増やして|広く|優先|大事|大切|重視")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def word_item(text):
    t = _n(text)
    for w, it in EVAL_WORDS:
        if w in t:
            return it
    return None


def word_scope(text):
    t = _n(text)
    lab = next((x for x in LABELS if x in t), None)
    return "中央" if lab == "真ん中" else lab


def _wish_items(text):
    """発話に出る希望の項目（評価側の語の規則。欲求の語がある文だけ）。"""
    out = []
    for sent in re.split(r"[。！!？?]", _n(text)):
        if not sent or not RX_DESIRE.search(sent):
            continue
        if RX_WITHDRAW.search(sent):
            continue
        for part in re.split(r"、|より", sent):
            it = word_item(part)
            if it and it not in [x[0] for x in out]:
                out.append((it, word_scope(part)))
    return out


def focus_public14(utterances, person, step_round):
    """公開原発話からの独立した重点の判定（評価側の規則）。step_round までの発話を読み、その時点の基準案 → 次案の評価に使う重点を返す。
    戻り値 dict: item・scope・category（explicit_unique／pair_complete／focus_unknown／multiple_focus／unknown_persistence）・pairs（項目対の関係の一覧）・persistence・basis（発話 ID）。"""
    mine = [u for u in utterances if u["person"] == person and int(str(u["round"]).replace("round", "")) <= step_round]
    wish, pairs, uniques, withdrawn = [], [], [], set()
    for u in mine:
        t = _n(u["text"])
        rnd = int(str(u["round"]).replace("round", ""))
        pers = "this_turn" if RX_THIS.search(t) else ("persistent" if RX_PERSIST.search(t) else "unknown")
        for m in RX_WITHDRAW.finditer(t):
            it = word_item(m.group("w"))
            if it:
                withdrawn.add(it)
                wish = [w for w in wish if w[0] != it]
                pairs = [p for p in pairs if it not in (p["a"], p["b"])]
                uniques = [x for x in uniques if x["item"] != it]
        for it, sc in _wish_items(t):
            withdrawn.discard(it)
            if it not in [w[0] for w in wish]:
                wish.append((it, sc))
        for m in RX_UNIQUE.finditer(t):
            it = word_item(m.group("w") or m.group("w2") or "")
            if it:
                uniques.append({"item": it, "scope": word_scope(m.group(0)), "round": rnd, "persistence": pers, "utterance_id": u["utterance_id"]})
        for m in RX_PAIR.finditer(t):
            a, b = word_item(m.group("a")), word_item(m.group("b"))
            if a and b and a != b:
                pairs = [p for p in pairs if {p["a"], p["b"]} != {a, b}]            # 同じ対の後の発話が前のものに替わる（反転を含む）
                pairs.append({"a": a, "b": b, "a_scope": word_scope(m.group("a")), "form": "explicit", "round": rnd, "persistence": pers, "utterance_id": u["utterance_id"]})
        for m in RX_INDIRECT.finditer(t):
            a, b = word_item(m.group("a")), word_item(m.group("b"))
            if a and b and a != b:
                pairs = [p for p in pairs if {p["a"], p["b"]} != {a, b}]
                pairs.append({"a": a, "b": b, "a_scope": word_scope(m.group("a")), "form": "indirect", "round": rnd, "persistence": pers, "utterance_id": u["utterance_id"]})

    def live(x):
        if x["persistence"] == "persistent":
            return "live"
        if x["round"] == step_round:
            return "live"
        return "this_turn_past" if x["persistence"] == "this_turn" else "unknown_persistence"

    out = {"person": person, "step_round": step_round, "wish_items": [w[0] for w in wish], "pairs": pairs, "uniques": uniques, "withdrawn": sorted(withdrawn)}
    lu = [x for x in uniques if live(x) == "live" and x["item"] not in withdrawn]
    if len({x["item"] for x in lu}) == 1:
        x = lu[-1]
        return dict(out, item=x["item"], scope=x["scope"] or dict(wish).get(x["item"]), category="explicit_unique", persistence=x["persistence"], basis=[y["utterance_id"] for y in lu])
    if len({x["item"] for x in lu}) > 1:
        return dict(out, item=None, scope=None, category="multiple_focus", persistence=None, basis=[y["utterance_id"] for y in lu])
    exp = [p for p in pairs if p["form"] == "explicit"]
    lp = [p for p in exp if live(p) == "live"]
    if lp:
        tops = set()
        items = {w[0] for w in wish}
        for p in lp:
            if items <= {p["a"], p["b"]} and len(items | {p["a"], p["b"]}) == 2:
                tops.add(p["a"])
        if len(tops) == 1:
            p = lp[-1]
            a = next(iter(tops))
            return dict(out, item=a, scope=p.get("a_scope") or dict(wish).get(a), category="pair_complete", persistence=p["persistence"], basis=[p["utterance_id"]])
        return dict(out, item=None, scope=None, category="focus_unknown", reason="項目対はあるが、本人の公開の希望の中で唯一の重点が決まらない", persistence=None, basis=[p["utterance_id"] for p in lp])
    if any(live(p) == "unknown_persistence" for p in exp):
        return dict(out, item=None, scope=None, category="unknown_persistence", reason="前の時点の優先の表明に持続性の語がない（この時点で続くかは決まらない）", persistence="unknown",
                    basis=[p["utterance_id"] for p in exp if live(p) == "unknown_persistence"])
    return dict(out, item=None, scope=None, category="focus_unknown", reason="重点の表明がない" if not pairs else "間接比較・今回だけの比較だけ（唯一の重点を導かない）", persistence=None, basis=[])


# ------------------------------------------------------------------------------------ 一時点の評価
def cond_status(v, c):
    if v is None:
        return None
    th = c["threshold"]
    return {">=": v >= th - 1e-9, "<=": v <= th + 1e-9, ">": v > th + 1e-9}[c["op"]]


def _change(vb, vn, positive=True):
    if vb is None or vn is None:
        return None
    d = vn - vb
    s = 1 if positive else -1
    return "improved" if s * d > 1e-9 else ("worsened" if s * d < -1e-9 else "unchanged")


def evaluate_step14(measurer, conditions, base_state, next_result, cand_states=(), focus_public=None, method_kind="select", candidate_info=None):
    """一つの時点（基準案 → 次案）の評価。
    conditions: 評価側の条件 [{id, person, item, scope, op, threshold, kind, focus}]。
    next_result: {"kind": NEXT_KINDS のいずれか, "state": 次案の配置（proposed／no_change の時）, "detail": …}。
    cand_states: 共通の候補（方式 select では方式の候補集合、direct（FH）では共通編集権限で列挙した候補）。
    focus_public: {person: focus_public14 の戻り値}。candidate_info: {"truncated": bool, "shortage": bool}。"""
    kind = next_result.get("kind")
    assert kind in NEXT_KINDS, kind
    has_next = kind in ("proposed", "no_change")
    ns = next_result.get("state") if has_next else None
    rows = []
    for c in conditions:
        vb = measurer.value(base_state, c["item"], c.get("scope"))
        vn = measurer.value(ns, c["item"], c.get("scope")) if has_next else None
        mb, mn = cond_status(vb, c), (cond_status(vn, c) if has_next else None)
        d = None if vb is None or vn is None else round(vn - vb, 4)
        rows.append(dict(c, value_base=vb, value_next=vn, delta=d, met_base=mb, met_next=mn, change=_change(vb, vn, c["op"] in (">=", ">")),
                         lost_satisfied=bool(mb and mn is False), measurable_base=vb is not None, measurable_next=(vn is not None) if has_next else None))
    cs_vals = [{c["id"]: measurer.value(st, c["item"], c.get("scope")) for c in conditions} for st in cand_states]
    persons = sorted({c["person"] for c in conditions} | set(focus_public or {}))
    out = {"version": EVALUATE14_VERSION, "next_kind": kind, "next_detail": next_result.get("detail"), "rows": rows, "private": {}, "public": {}, "method_kind": method_kind,
           "n_candidates": len(cand_states), "candidate_info": candidate_info or {}}
    opp_word = "n_opportunity" if method_kind == "select" else "n_feasible_common"

    def others_part(p):
        others_sat = [r for r in rows if r["person"] != p and r["met_base"]]
        return others_sat

    def person_entry(p, focus_item, focus_scope, focus_basis, focus_cond=None):
        """focus_item の物理量の基準案からの改善（(a) は増加、(b) は条件の向き）。"""
        if kind in EXCLUDE_KINDS:
            return {"category": EXCLUDE_KINDS[kind], "focus": focus_basis}
        if focus_cond is not None:
            vb, vn = focus_cond["value_base"], focus_cond["value_next"]
            positive = focus_cond["op"] in (">=", ">")
            vals = [v[focus_cond["id"]] for v in cs_vals]
        else:
            vb, vn = measurer.value(base_state, focus_item, focus_scope), measurer.value(ns, focus_item, focus_scope)
            positive = True
            vals = [measurer.value(st, focus_item, focus_scope) for st in cand_states]
        if vb is None or vn is None:
            return {"category": "unevaluable", "focus": focus_basis, "value_base": vb, "value_next": vn}
        s = 1 if positive else -1
        opp = [i for i, v in enumerate(vals) if v is not None and s * (v - vb) > 1e-9]
        others_sat = others_part(p)
        joint = [i for i in opp if all(cond_status(cs_vals[i][o["id"]], o) for o in others_sat)]
        ch = _change(vb, vn, positive)
        lost = [o["id"] for o in others_sat if o["lost_satisfied"]]
        unmeas_others = [o["id"] for o in others_sat if o["met_next"] is None]
        own = [r for r in rows if r["person"] == p and (focus_cond is None or r["id"] != focus_cond["id"])]
        cat = "evaluable"
        ci = candidate_info or {}
        if not cand_states:
            cat = "candidate_shortage"
        elif not opp:
            cat = "search_truncated" if ci.get("truncated") else ("candidate_shortage" if ci.get("shortage") else "no_room")
        return {"category": cat, "focus": focus_basis, "focus_item": focus_item, "focus_scope": focus_scope, "value_base": vb, "value_next": vn, "focus_change": ch, "focus_delta": round(vn - vb, 4),
                opp_word: len(opp), "n_joint": len(joint), "n_others_satisfied": len(others_sat), "others_satisfied_zero": not others_sat, "others_lost": lost, "others_unmeasurable_next": unmeas_others,
                "selected_joint": ch == "improved" and not lost and not unmeas_others and bool(others_sat), "selected_improved_others_zero": ch == "improved" and not others_sat,
                "own_other": {r["id"]: r["change"] for r in own}, "own_other_met_next": {r["id"]: r["met_next"] for r in own}}

    for p in persons:
        # (b) 評価側の事前設定の条件
        fc = [r for r in rows if r["person"] == p and r.get("focus")]
        if not fc:
            out["private"][p] = {"category": "focus_unknown"}
        elif len(fc) > 1:
            out["private"][p] = {"category": "multiple_focus", "focus": [f["id"] for f in fc]}
        else:
            out["private"][p] = person_entry(p, fc[0]["item"], fc[0].get("scope"), fc[0]["id"], focus_cond=fc[0])
        # (a) 公開原発話からの独立した重点
        fp = (focus_public or {}).get(p)
        if fp is None:
            out["public"][p] = {"category": "not_run"}
        elif fp.get("item") is None:
            out["public"][p] = {"category": fp["category"], "reason": fp.get("reason"), "pairs": fp.get("pairs"), "basis": fp.get("basis")}
        else:
            e = person_entry(p, fp["item"], fp.get("scope"), {"item": fp["item"], "scope": fp.get("scope"), "category": fp["category"], "basis": fp.get("basis")})
            out["public"][p] = dict(e, focus_category=fp["category"], persistence=fp.get("persistence"))
    if has_next:
        sec_impr = [r["id"] for r in rows if r["met_base"] is False and r["change"] == "improved"]
        sec_lost = [r["id"] for r in rows if r["lost_satisfied"]]
        n_sat = sum(1 for r in rows if r["met_base"])
        out["secondary"] = {"someone_unmet_improved": bool(sec_impr), "nobody_lost_satisfied": not sec_lost, "improved": sec_impr, "lost": sec_lost, "pass": bool(sec_impr) and not sec_lost,
                            "n_satisfied_at_base": n_sat, "pass_with_no_satisfied_at_base": bool(sec_impr) and not sec_lost and n_sat == 0}
    else:
        out["secondary"] = {"category": EXCLUDE_KINDS[kind], "pass": None}
    return out


EXCL = ("focus_unknown", "multiple_focus", "unknown_persistence", "unsupported", "unevaluable", "invalid_proposal", "no_agreement", "technical_failure", "missing", "not_run")
NOROOM = ("no_room", "candidate_shortage", "search_truncated")


def denominators14(steps, source="public"):
    """steps: evaluate_step14 の出力の一覧。source: public（(a) 公開原発話）／private（(b) 評価側の条件）。分母の連鎖と理由ごとの除外。"""
    d = {"source": source, "planned": 0, "excluded": {}, "evaluable": 0, "no_room_like": {}, "with_opportunity": 0, "focus_improved": 0, "joint_available": 0, "joint_available_others_zero": 0,
         "joint_selected": 0, "improved_with_others_zero": 0, "others_lost_any": 0, "others_unmeasurable_any": 0, "rows": []}
    for k, s in enumerate(steps):
        for p, r in s[source].items():
            d["planned"] += 1
            c = r["category"]
            d["rows"].append({"step": k, "person": p, "category": c, "change": r.get("focus_change"), "focus": r.get("focus")})
            if c in EXCL:
                d["excluded"][c] = d["excluded"].get(c, 0) + 1
                continue
            d["evaluable"] += 1
            if c in NOROOM:
                d["no_room_like"][c] = d["no_room_like"].get(c, 0) + 1
                continue
            d["with_opportunity"] += 1
            d["focus_improved"] += int(r["focus_change"] == "improved")
            d["others_lost_any"] += int(bool(r["others_lost"]))
            d["others_unmeasurable_any"] += int(bool(r["others_unmeasurable_next"]))
            if r["others_satisfied_zero"]:
                d["joint_available_others_zero"] += int(r["n_joint"] > 0)
                d["improved_with_others_zero"] += int(r["focus_change"] == "improved")
            elif r["n_joint"] > 0:
                d["joint_available"] += 1
                d["joint_selected"] += int(r["selected_joint"])
    return d


def public_only(obj, deny_keys=("conditions", "private", "rows", "denominators", "evaluator", "threshold", "focus", "met_base", "met_next", "lost_satisfied", "B_eval", "FH_eval", "B_rows", "FH_rows",
                                 "B_secondary", "FH_secondary", "fh_vs_b", "public_focus", "secondary")):
    """混在した旧出力から、支援入力に使ってよい公開項目だけを取り出す（評価側の欄を落とす）。落とした鍵の一覧も返す。"""
    dropped = []

    def walk(o, path=""):
        if isinstance(o, dict):
            r = {}
            for k, v in o.items():
                if k in deny_keys:
                    dropped.append(path + "/" + k)
                    continue
                r[k] = walk(v, path + "/" + k)
            return r
        if isinstance(o, list):
            return [walk(v, path + "[]") for v in o]
        return o
    return walk(obj), sorted(set(dropped))
