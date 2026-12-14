"""限定日本語の規則の追加（pw-extract-reactions-v1、開発版）。v0 の規則抽出器と v2 の範囲・向きの変換は変えずに呼び、次の言い方を先に照合する。

  今回の操作の依頼       「次の案では座れる場所を増やしてください」        → op_goal（今回だけ。継続的な希望・重みは作らない）
  数量つきの操作の依頼   「ベンチを8台追加してほしい」「合計8台」「8人分」「東西に4台ずつ」 → op_goal＋quantity（単位と意味を分ける）
  復元の依頼             「芝生を元に戻してほしい」                        → restore_request（基準＝一つ前の案と仮定し、仮定を記録。目標水準＝その案での値）
  譲歩つきの依頼         「ベンチを少し減らしてでも芝生を元に戻してほしい」→ conditional_concession（今回だけ・量は未確定）＋ restore_request
  その場の優先           「今回は座席より芝生を優先してほしい」            → situational_priority（今回だけ。継続的な重みの証拠にしない）
  継続的な優先           「今後も座席数より芝生の広さを重視したい」        → v0 の importance_comparison（持続の印を記録）
  案への反応             「今回はこの案でよい」→ acceptance（v0）、「まだ決められない」→ plan_reaction: hold、「この案は困る」→ plan_reaction: revise
  十分性                 「座席は今の数で十分です」                        → sufficiency（consensus_w1 の規則。基準量は基準案の公開の値）
  複数範囲               「東西両方に座席がほしい」→ 東・西の二つの範囲つき希望（each）。「東西のどちらかに」（either）・「東西に均等に」（equal）は
                         評価方法がないので保持だけ（区分4）。敷地全体の希望に置き換えない
  未定義の場所           「池のそばに座席がほしい」                        → 範囲が未確定の希望（label_not_defined）。敷地全体の希望に置き換えない
数量の単位: 台＝ベンチの台数（bench_count）、席＝座席数（seats）、人＝座れる人数（seats と同じ単位で数えるが、追加か合計かが文から決まらなければ未確定）。
  追加（delta）・合計（total）・範囲ごと（per_scope_each）を分ける。決まらないものは usable=False にして、読み方の候補を記録する。
支援側が作った案は発話の文脈（基準案 ID・復元の基準）として参照するだけで、本人の好みの証拠にしない。
"""
import re

from ..consensus_w import evidence as EV
from ..consensus_w1 import sufficiency as SU
from ..consensus_w2 import extract2 as X2
from ..consensus_w2.geo import norm_label
from . import EXTRACT3_VERSION

ITEM_OF_UNIT = {"台": "bench_count", "席": "seats", "人": "seats"}
RX_ACCEPT = re.compile(EV.__dict__.get("ACCEPT_RX", r"(?:この|今の)案で(?:よい|いい|大丈夫|かまわない|構わない)"))
RX_HOLD = re.compile(r"保留|まだ決められ|考えさせて|判断できな|もう少し考え")
RX_REVISE = re.compile(r"(?:この|今の)案(?:は|では|だと)(?:困|だめ|ダメ|よくな|受け入れられ|賛成できな)")
VERB_RESTORE = r"元に戻して|元の(?:広さ|数|位置|形)に戻して|前の(?:広さ|数)に戻して|元通りにして"
VERB_DIR = r"増やして|広げて|広くして|減らして|狭くして"
ASK = r"(?:ください|下さい|ほしい|欲しい|もらえ|くれ)"
RX_CONC = re.compile(rf"(?P<D>[^、。]+?)を(?P<mag>少し|ちょっと|多少|いくらか)?(?:減らして|狭くして|少なくして)(?:でも|も)、?(?P<C>[^、。]+?)(?:を|は)(?P<v>{VERB_RESTORE}|{VERB_DIR}){ASK}?")
RX_RESTORE = re.compile(rf"(?P<T>[^、。]+?)(?:を|は)(?P<v>{VERB_RESTORE}){ASK}?")
RX_OPG = re.compile(rf"(?:次の案|今回|次回|次)(?:で|では|は)?、?(?P<T>[^、。]+?)(?:を|は)?(?:もっと|もう少し)?(?P<v>{VERB_DIR}){ASK}")
RX_SITU = re.compile(r"(?:とりあえず)?(?:今回は|この案では|今だけは|今回だけは)、?(?P<D>[^、。]+?)(?:ことより|より)(?:も)?、?(?P<C>[^、。]+?)(?:ことを|を|が|の方を|のほうを)(?:重視|優先)")
RX_PERSIST = re.compile(r"今後も|これからも|いつも|ずっと|基本的に")
RX_Q_EACH = re.compile(r"(?P<S>東西|東と西|西と東)に(?:それぞれ)?(?P<n>\d+)(?P<u>台|席)ずつ")
RX_Q_TOTAL = re.compile(r"(?:合計|全部で|計)(?:で)?(?P<n>\d+)(?P<u>台|席)")
RX_Q_DELTA = re.compile(r"(?:(?:あと|さらに|もう)(?P<n1>\d+)(?P<u1>台|席))|(?:(?P<n2>\d+)(?P<u2>台|席)(?:を|ほど|くらい|ぐらい)?(?:追加|増や|足))")
RX_Q_PERSON = re.compile(r"(?P<n>\d+)人(?:分|が座れ|掛け|くらい座れ)")
RX_ADD_CUE = re.compile(r"追加|増や|足し|あと|さらに")
RX_MULTI_EACH = re.compile(r"(?P<S>東西(?:両方|とも|の両側|両側)|東と西(?:の両方|の両側)?|西と東(?:の両方|の両側)?|東にも西にも|西にも東にも)(?:に|で)?(?:も)?(?P<rest>.+)")
RX_MULTI_EITHER = re.compile(r"(?:東か西|西か東|東西)の?(?:どちらか|いずれか|どっちか)(?:に|で)?(?P<rest>.+)")
RX_MULTI_EQUAL = re.compile(r"(?:東西|東と西|西と東)(?:に|で|の)?(?:均等|同じ(?:数|くらい|ぐらい)|バランスよく|偏らない)(?P<rest>.*)")
RX_PLACE = re.compile(r"(?P<P>[一-龠ぁ-んァ-ヶーA-Za-z]{1,6}?)(?:のそば|の近く|の横|の前|の脇|付近|のあたり|の辺り)に")
KNOWN_PLACE = ("東", "西", "南", "北", "中央", "真ん中", "外周")


def _one(text):
    its = sorted({h["item"] for h in EV.find_items(text)})
    return (its[0] if len(its) == 1 else None), its


class Extractor3:
    """入力は公開の発話・話者・基準案 ID・公開の場面と、公開の案の値を返す関数（復元の目標水準・十分性の基準量に使う）。"""
    version = EXTRACT3_VERSION

    def __init__(self, scene, geo_scopes, value_fn=None, prev_of=None):
        self.scene, self.geo = scene, geo_scopes
        self.value_fn = value_fn          # (proposal_id, item, scope) -> 公開の値
        self.prev_of = prev_of or (lambda pid: None)
        self.x2 = X2.ScopedExtractor(scene, geo_scopes)
        self.regions = list(scene.spec["initial"]["regions"])

    # ------------------------------------------------------------ 共通
    def _base(self, kind, span, person, uid, base_id, rule, valid, **kw):
        d = {"kind": kind, "span": span, "person": person, "utterance_id": uid, "base_proposal_id": base_id, "rule": rule,
             "extractor": self.version, "valid": {"scope": valid, "from_proposal": base_id}}
        d.update(kw)
        return d

    def _scope(self, text, item):
        labels = EV.find_region_labels(text)
        if len(labels) == 1:
            return X2.resolve_scope(self.geo, self.regions, labels[0], item)
        if len(labels) > 1:
            return {"kind": "unresolved", "label": "/".join(labels), "reason": "multiple_labels", "basis": f"場所の言葉が複数 {labels}"}
        return None

    def _val(self, pid, item, scope):
        if self.value_fn is None or pid is None or item is None:
            return None
        return self.value_fn(pid, item, scope)

    # ------------------------------------------------------------ 抽出
    def extract(self, text, person, uid, base_id):
        out = []
        for s in [x.strip("。 　") for x in re.split(r"(?<=。)", text) if x.strip("。 　")]:
            out.extend(self._sentence(s, person, uid, base_id))
        for e in out:
            e.setdefault("person", person)
            e.setdefault("utterance_id", uid)
            e.setdefault("base_proposal_id", base_id)
            e.setdefault("valid", {"scope": _default_valid(e["kind"]), "from_proposal": base_id})
        return out

    def _sentence(self, s, person, uid, base):
        # 1. 十分性（基準案の公開の値を基準量にする）
        m_s = SU.extract(s, person, uid, base, _LazyValues(lambda it: self._val(base, it, self._scope(s, it))))
        if m_s and m_s[0]["kind"] == "sufficiency":
            e = m_s[0]
            it = e["target"]["item"]
            sc = self._scope(s, it)
            return [self._base("sufficiency", s, person, uid, base, e["rule"], "until_changed", target={"item": it, "scope": sc},
                               base_value=self._val(base, it, sc), not_inferred=list(SU.NOT_INFERRED) + ["lower_importance", "removal_permitted"],
                               evaluability=X2.evaluability("sufficiency", it, sc, "+"),
                               note="基準案の現在量で足りているという表明。重要度の低下・撤去の許可・永久の不要・絶対上限は推定しない")]
        # 2. 譲歩つきの依頼（今回だけ）
        m = RX_CONC.search(s)
        if m:
            d_item, _ = _one(m.group("D"))
            c_item, _ = _one(m.group("C"))
            if d_item and c_item and d_item != c_item:
                conc = self._base("conditional_concession", s, person, uid, base, "K3", "this_turn", target={"items": [c_item, d_item]},
                                  comparison={"preferred": c_item, "over": d_item},
                                  condition={"base_proposal_id": base, "decrease_of": d_item, "magnitude_word": m.group("mag"), "magnitude": "unresolved"},
                                  explicit_tolerance={"item": d_item, "direction": "-", "magnitude": "unresolved", "valid": "this_turn"},
                                  note="今回の条件付きの譲歩。量は決めない。継続的な重みの証拠にしない（B+ の対照でだけ弱い比較として使う）")
                return [conc] + self._goal_from_verb(s, m.group("C"), m.group("v"), c_item, person, uid, base, "K3-goal")
        # 3. 復元の依頼
        m = RX_RESTORE.search(s)
        if m:
            t_item, t_all = _one(m.group("T"))
            if t_item is None:
                return [self._base("clarification", s, person, uid, base, "RS-unresolved", "this_turn", reason="復元の対象が一意でない", candidates=t_all)]
            return self._goal_from_verb(s, m.group("T"), m.group("v"), t_item, person, uid, base, "RS1")
        # 4. その場の優先（今回だけ。継続的な重みの証拠にしない）
        m = RX_SITU.search(s)
        if m:
            d_item, _ = _one(m.group("D"))
            c_item, _ = _one(m.group("C"))
            if d_item and c_item and d_item != c_item:
                return [self._base("situational_priority", s, person, uid, base, "SP1", "this_turn", target={"items": [c_item, d_item]},
                                   comparison={"preferred": c_item, "over": d_item},
                                   note="その場に限定された優先関係。今回の選択にだけ使い、継続的な重みの記録には入れない")]
        # 5. 数量つきの操作の依頼
        q = self._quantity(s)
        if q is not None:
            return [self._base("op_goal", s, person, uid, base, "Q1", "this_turn", target={"item": q["item"], "scope": q.get("scope")},
                               direction="+", goal_type="quantity", quantity=q, usable=q["usable"], magnitude="stated",
                               needs_clarification=q.get("needs_clarification"),
                               note="数量つきの今回の操作目標。継続的な希望・重みは作らない")]
        # 6. 今回の操作の依頼（向きだけ）
        m = RX_OPG.search(s)
        if m:
            t_item, t_all = _one(m.group("T"))
            if t_item is None:
                return [self._base("clarification", s, person, uid, base, "O2-unresolved", "this_turn", reason="操作の対象が一意でない", candidates=t_all)]
            return self._goal_from_verb(s, m.group("T"), m.group("v"), t_item, person, uid, base, "O2")
        # 7. 案への反応（保留・修正要求）。受容は v0 の規則（A1）
        if RX_HOLD.search(s) and not EV.find_items(s):
            return [self._base("plan_reaction", s, person, uid, base, "PR-hold", "this_proposal", reaction="hold", target={"proposal_id": base})]
        if RX_REVISE.search(s):
            return [self._base("plan_reaction", s, person, uid, base, "PR-revise", "this_proposal", reaction="revise", target={"proposal_id": base},
                               note="対象を述べない修正要求。重みの証拠にしない")]
        # 8. 複数範囲
        for rx, logic in ((RX_MULTI_EQUAL, "equal"), (RX_MULTI_EITHER, "either"), (RX_MULTI_EACH, "each")):
            m = rx.search(s)
            if not m:
                continue
            it, its = _one(m.group("rest") if m.group("rest").strip() else s)
            if it is None:
                it, its = _one(s)
            if it is None:
                return [self._base("clarification", s, person, uid, base, f"MS-{logic}-unresolved", "persistent", reason="複数範囲の希望の対象が一意でない", candidates=its)]
            d, cue = X2.direction_of(s)
            if logic == "each":
                gid = f"{uid}:each:東|西"
                return [self._base("wish", s, person, uid, base, "MS-each", "persistent",
                                   target={"item": it, "scope": X2.resolve_scope(self.geo, self.regions, lab, it), "objects": X2.TARGET_OBJECTS.get(it),
                                           "group": {"id": gid, "logic": "each", "labels": ["東", "西"]}},
                                   direction=d, direction_cue=cue, evaluability=X2.evaluability("wish", it, X2.resolve_scope(self.geo, self.regions, lab, it), d),
                                   note="東・西それぞれの範囲つき希望（敷地全体の希望にしない）") for lab in ("東", "西")]
            rel = f"{logic}:東|西"
            return [self._base("wish", s, person, uid, base, f"MS-{logic}", "persistent",
                               target={"item": it, "scope": None, "relation": rel, "objects": X2.TARGET_OBJECTS.get(it),
                                       "group": {"id": f"{uid}:{rel}", "logic": logic, "labels": ["東", "西"]}},
                               direction=d, direction_cue=cue, evaluability={"category": 4, "reason": f"複数範囲の論理『{logic}』の評価方法がない（保持だけ）"},
                               note="敷地全体・東・西・東西両方のどの希望にも置き換えない")]
        # 9. 未定義の場所（定義済みの範囲・領域ラベルにない場所の言葉）
        m = RX_PLACE.search(s)
        if m and norm_label(m.group("P")) is None and not X2.RELATION.search(s) and not re.search(r"(?:木|樹木)の(?:近く|そば)", s):
            it, its = _one(s)
            if it is not None and re.search(EV.WISH_VERB, s):
                d, cue = X2.direction_of(s)
                sc = {"kind": "unresolved", "label": m.group("P"), "reason": "label_not_defined",
                      "basis": f"『{m.group('P')}』は定義済みの地理的範囲・領域ラベルにない（範囲を確認する）"}
                return [self._base("wish", s, person, uid, base, "UP1", "persistent", target={"item": it, "scope": sc, "objects": X2.TARGET_OBJECTS.get(it)},
                                   direction=d, direction_cue=cue, evaluability=X2.evaluability("wish", it, sc, d))]
        # 10. それ以外は v0 の規則＋v2 の範囲・向きの変換
        out = []
        for e in self.x2.extract(s, person, uid, base):
            e = dict(e, extractor=f"{e.get('extractor')}+{self.version}")
            if e["kind"] == "importance_comparison":
                e["persistence_marker"] = bool(RX_PERSIST.search(s))
                e["valid"] = {"scope": "persistent", "from_proposal": base}
            elif e["kind"] == "acceptance":
                e["reaction"] = "accept"
                e["valid"] = {"scope": "this_proposal", "from_proposal": base}
            out.append(e)
        return out

    def _goal_from_verb(self, s, target_text, verb, item, person, uid, base, rule):
        sc = self._scope(target_text, item) or self._scope(s, item)
        usable = not (sc and sc.get("kind") == "unresolved")
        if re.fullmatch(VERB_RESTORE, verb):
            ref = self.prev_of(base)
            tv = self._val(ref, item, sc) if ref else None
            cur = self._val(base, item, sc)
            ok = usable and ref is not None and tv is not None
            return [self._base("restore_request", s, person, uid, base, rule, "this_turn", target={"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)},
                               goal_type="restore", reference_proposal_id=ref, reference_resolution="previous_proposal_assumed" if ref else "no_referent",
                               target_value=tv, current_value=cur, direction=None if tv is None or cur is None else ("+" if tv > cur else "-" if tv < cur else "maintain"),
                               usable=ok, needs_clarification=None if ok else "復元の基準（どの案の状態か）が決まらない",
                               note="現在案に対する直接の編集要求。『元』は一つ前の案と仮定した（仮定を記録）。目標水準はその案での公開の値")]
        d = "+" if re.search(r"増や|広げ|広く", verb) else "-"
        return [self._base("op_goal", s, person, uid, base, rule, "this_turn", target={"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)},
                           direction=d, goal_type="direction", usable=usable, magnitude="unresolved", importance="unresolved",
                           evaluability=X2.evaluability("op_goal", item, sc, d), note="今回の操作目標（向きだけ）。継続的な希望・重みは作らない")]

    def _quantity(self, s):
        if not re.search(r"ベンチ|座席|席|座れ|\d+台", s):      # 「台」はこの語彙ではベンチの台数（他の種類はカタログにない）
            return None
        m = RX_Q_EACH.search(s)
        if m:
            n, u = int(m.group("n")), m.group("u")
            mode = "delta" if RX_ADD_CUE.search(s) else None
            return {"item": ITEM_OF_UNIT[u], "unit": u, "value": n, "mode": "per_scope_each", "per_scope": {"東": n, "西": n}, "delta_or_total": mode or "unresolved",
                    "usable": mode is not None, "needs_clarification": None if mode else "各範囲に『追加で n』か『合計で n』かが文から決まらない",
                    "readings": ["各範囲に n を追加", "各範囲の合計を n にする"], "scope": None}
        m = RX_Q_TOTAL.search(s)
        if m:
            n, u = int(m.group("n")), m.group("u")
            return {"item": ITEM_OF_UNIT[u], "unit": u, "value": n, "mode": "total", "usable": True, "scope": self._scope(s, ITEM_OF_UNIT[u])}
        m = RX_Q_DELTA.search(s)
        if m:
            n, u = int(m.group("n1") or m.group("n2")), (m.group("u1") or m.group("u2"))
            return {"item": ITEM_OF_UNIT[u], "unit": u, "value": n, "mode": "delta", "usable": True, "scope": self._scope(s, ITEM_OF_UNIT[u])}
        m = RX_Q_PERSON.search(s)
        if m:
            n = int(m.group("n"))
            mode = "delta" if RX_ADD_CUE.search(s) else "total" if re.search(r"合計|全部で|全体で", s) else None
            return {"item": "seats", "unit": "人", "value": n, "mode": mode or "capacity_unresolved", "usable": mode is not None,
                    "needs_clarification": None if mode else "『n 人分』が追加か合計かが文から決まらない",
                    "readings": ["座席を n 席ぶん追加", "座席の合計を n 席以上にする"], "scope": self._scope(s, "seats"),
                    "unit_note": "人数は座席数と同じ単位で数える（台数ではない。1台の定員は環境データの設定）"}
        return None


class _LazyValues(dict):
    """consensus_w1.sufficiency.extract が base_features[item] を引くための写像（基準量は後で範囲つきで取り直す）。"""

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def __getitem__(self, k):
        return self._fn(k)


def _default_valid(kind):
    return {"wish": "persistent", "importance_comparison": "persistent", "withdrawal": "persistent", "not_required": "persistent",
            "op_goal": "this_turn", "restore_request": "this_turn", "conditional_concession": "this_turn", "situational_priority": "this_turn",
            "acceptance": "this_proposal", "plan_reaction": "this_proposal", "sufficiency": "until_changed", "tolerance": "until_changed",
            "conditional_wish": "conditional", "observed_relation": "this_proposal"}.get(kind, "none")
