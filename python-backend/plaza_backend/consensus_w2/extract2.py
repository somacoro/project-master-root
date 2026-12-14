"""範囲と向きを持つ根拠への変換（pw-extract-scoped-v1、開発版）。

入力は二通り: v0 の限定日本語の規則抽出器（consensus_w.evidence.Extractor）の出力と、R1 の LLM 抽出器 I' の保存出力（consensus_w1.llm_extract）。
どちらも、意味の抽出（種類・項目・比較）は元の抽出器の結果を変えずに使い、次だけを足す。
  範囲: 場所の言葉 → 地理的な範囲（geo）／ラベルの付いた用途領域（芝生だけ）／未確定。決定の根拠（basis）を記録する。
  向き: 原文の範囲（span）の語から + 増やす・− 減らす・maintain 保つ・unresolved。LLM の出力形式には向きの欄がないため、v0 の変換は
        希望・操作目標を常に + にしていた（R1 の to_v0_evidence）。v2 は語で判定し、減少・維持の語があれば + にしない。
  評価の可否: 1 既存の指標で評価できる／2 既存の指標で対象や範囲が異なる／3 複数の既存指標の組合せ／4 新しい評価方法が必要／
        5 曖昧・未対応・条件の確認が必要。4・5 は数値の指標へ置き換えない（効用に入れない）。
範囲の変更（例:「東側じゃなくて西側に座席がほしい」）は wish_scope_change として、古い範囲を superseded にしてから新しい範囲を作る。
"""
import re

from ..consensus_w import evidence as EV
from ..consensus_w1.llm_extract import event_issues
from . import EXTRACT2_VERSION
from .geo import norm_label

INC = r"増や|増え|広げ|広く|大きく|確保|ほしい|欲しい|あると|あれば|あったほう|あった方|うれしい|嬉しい|置きたい|置いて|設け|使いたい|使える|したい"
DEC = r"減ら|減ら|狭く|小さく|なくし|無くし|撤去|置かないで|置かない|どけ|取り除|少なく"
KEEP = r"残し|残す|維持|保ち|保つ|このまま|今のまま|現状のまま"
TARGET_OBJECTS = {"seats": "ベンチの席（座席数。台数ではない）", "rest_seats": "木の近くのベンチの席（座席の部分集合）",
                  "lawn_area": "芝生の領域", "event_area": "まとまった空き（舗装・芝生。通路・植栽・障害物を除く）"}
INCLUSION = {"rest_seats": "seats の部分集合（木から 3.5 m 以内の利用可能な席）。両方が有効なら同じベンチが二つの項目に寄与する。"
                           "両方を別の発話で述べた場合は意図した別評価、片方の語から両方を作らない（v0 の find_items と同じ）"}
RELATION = re.compile(r"(?P<A>芝生|芝|トイレ|入口|通路|ステージ|遊び場)の(?:近く|そば|周り|脇|まわり)に(?:も)?(?P<B>座席|ベンチ|座れる場所|座る場所)")
SCOPE_CHANGE = re.compile(r"(?P<A>東|西|北|南|中央)(?:側)?(?:じゃなくて|ではなくて|ではなく|より)、?(?P<B>東|西|北|南|中央)(?:側)?(?:に|の|で)")


def direction_of(span):
    s = span or ""
    if re.search(DEC, s):
        return "-", re.search(DEC, s).group(0)
    if re.search(KEEP, s):
        return "maintain", re.search(KEEP, s).group(0)
    if re.search(INC, s):
        return "+", re.search(INC, s).group(0)
    return "unresolved", None


def resolve_scope(geo_scopes, regions, label_raw, item):
    """場所の言葉 → 範囲。regions: 公開の現在の用途領域（芝生の参照に使う）。"""
    if not label_raw:
        return None
    lab = norm_label(label_raw)
    if lab is None:
        return {"kind": "unresolved", "label": label_raw, "reason": "label_not_defined",
                "basis": f"『{label_raw}』は定義済みの地理的範囲・領域ラベルにない（範囲を確認する）"}
    if item == "lawn_area":
        ids = sorted(r["id"] for r in regions if r["use"] == "lawn" and lab in (r.get("labels") or []))
        if ids:
            return {"kind": "use_region", "region_ids": ids, "label": lab, "use": "lawn",
                    "basis": f"ラベル『{lab}』の付いた芝生領域 {ids} そのものを指す（可変の用途領域。編集後の形で数える）"}
    g = geo_scopes.get(lab)
    if g is None:
        return {"kind": "unresolved", "label": lab, "reason": "label_not_defined", "basis": f"『{lab}』の範囲が場面にない"}
    if g.get("unresolved"):
        return {"kind": "unresolved", "label": lab, "reason": g["unresolved"], "basis": g["basis"]}
    return {"kind": "geographic", "label": lab, "basis": g["basis"]}


def evaluability(kind, item, scope, direction, relation=None):
    if kind not in ("wish", "op_goal", "sufficiency"):
        return None
    if relation:
        return {"category": 4, "reason": f"関係『{relation}』の評価方法がない"}
    if item is None:
        return {"category": 5, "reason": "評価項目がない"}
    if scope and scope.get("kind") == "unresolved":
        return {"category": 5, "reason": f"範囲が未確定（{scope.get('reason')}）"}
    if direction not in ("+",) and kind == "wish":
        return {"category": 4, "reason": f"向き {direction} の満たされ方を定義していない（効用に入れない）"}
    if scope:
        return {"category": 2, "reason": f"既存の指標 {item} を範囲 {scope.get('label')} で数える"}
    return {"category": 1, "reason": f"既存の指標 {item}（敷地全体）"}


class ScopedExtractor:
    """v0 の規則抽出器の出力に範囲・向き・評価の可否を足す。範囲の変更の言い方だけは先に照合する。"""
    version = EXTRACT2_VERSION

    def __init__(self, scene, geo_scopes, base_value_fn=None):
        self.scene = scene
        self.geo = geo_scopes
        self.base_value_fn = base_value_fn
        self.regions = list(scene.spec["initial"]["regions"])
        self.v0 = EV.Extractor(self.regions)

    def extract(self, text, person, uid, base_id):
        out = []
        m = SCOPE_CHANGE.search(text)
        if m:
            its = sorted({h["item"] for h in EV.find_items(text)})
            if len(its) == 1:
                fa = resolve_scope(self.geo, self.regions, m.group("A"), its[0])
                tb = resolve_scope(self.geo, self.regions, m.group("B"), its[0])
                d, cue = direction_of(text)
                out.append({"kind": "wish_scope_change", "span": text, "person": person, "utterance_id": uid, "base_proposal_id": base_id,
                            "target": {"item": its[0], "from_scope": fa, "scope": tb, "objects": TARGET_OBJECTS[its[0]]},
                            "direction": d, "direction_cue": cue, "rule": "SC1", "extractor": self.version,
                            "evaluability": evaluability("wish", its[0], tb, d)})
                return out
        m = RELATION.search(text)
        if m:     # 「芝生の近くに座席」: 芝生と座席の近接関係。芝生の広さ・座席数の二つの希望に分けない（新しい評価方法が必要＝区分4）
            d, cue = direction_of(text)
            rel = f"near:{m.group('A')}"
            out.append({"kind": "wish", "span": text, "person": person, "utterance_id": uid, "base_proposal_id": base_id, "rule": "REL1",
                        "target": {"item": "seats", "scope": None, "relation": rel, "objects": TARGET_OBJECTS["seats"]}, "direction": d,
                        "direction_cue": cue, "extractor": self.version, "evaluability": evaluability("wish", "seats", None, d, rel)})
            return out
        for e in self.v0.extract(text, person, uid, base_id):
            out.append(self.convert(e, text))
        return out

    def convert(self, e, text):
        e = dict(e, extractor=f"{e.get('extractor')}+{self.version}")
        k = e["kind"]
        t = dict(e.get("target") or {})
        if k in ("wish", "op_goal", "withdrawal"):
            labels = EV.find_region_labels(e["span"])
            it = t.get("item")
            sc = resolve_scope(self.geo, self.regions, labels[0] if len(labels) == 1 else None, it) if labels else None
            if len(labels) > 1:
                sc = {"kind": "unresolved", "label": "/".join(labels), "reason": "multiple_labels", "basis": f"場所の言葉が複数 {labels}"}
            t.update(scope=sc, objects=TARGET_OBJECTS.get(it))
            d, cue = direction_of(e["span"])
            if k == "withdrawal":
                d = None
            e.update(target=t, direction=d if k != "withdrawal" else None, direction_cue=cue, direction_source="span_lexicon",
                     evaluability=evaluability(k, it, sc, d))
        elif k == "sufficiency":
            it = t.get("item")
            e.update(evaluability=evaluability(k, it, None, "+"))
        return e


def from_llm(e, utterance, person, uid, base_id, geo_scopes, regions, base_value_fn=None):
    """R1 の LLM イベント → 範囲・向きつきの根拠（v0 の to_v0_evidence と同じ種類の対応。向きを + に固定しない）。"""
    span = e.get("span") or utterance
    base = {"span": span, "rule": "LLM", "person": person, "utterance_id": uid, "base_proposal_id": base_id,
            "extractor": f"pw-llm-extract-v1+{EXTRACT2_VERSION}"}
    iss = event_issues(e, utterance)
    k = e["kind"]
    if ("item_missing_or_unknown" in iss) or ("pair_missing_or_invalid" in iss):
        return dict(base, kind="clarification", reason="llm_event_incomplete", llm_kind=k, issues=iss)
    it = e.get("item")
    if k in ("wish", "op_goal", "withdrawal", "sufficiency", "not_required"):
        sc = resolve_scope(geo_scopes, regions, e.get("region_label"), it) if e.get("region_label") else None
        d, cue = direction_of(span) if k in ("wish", "op_goal") else (None, None)
        if k in ("wish", "op_goal"):
            out = dict(base, kind=k, target={"item": it, "scope": sc, "objects": TARGET_OBJECTS.get(it)}, direction=d, direction_cue=cue,
                       direction_source="span_lexicon (LLM の出力形式に向きの欄がない)", scope="persistent" if k == "wish" else "this_turn",
                       evaluability=evaluability(k, it, sc, d))
            if k == "op_goal":
                out.update(magnitude="unresolved", importance="unresolved")
            return out
        if k == "sufficiency":
            bv = base_value_fn(it, sc) if base_value_fn else None
            return dict(base, kind=k, target={"item": it, "scope": sc}, scope="relative_to_base", base_value=bv,
                        not_inferred=["acceptable_below_base", "permanently_unneeded", "absolute_upper_limit", "exact_satisfaction_curve",
                                      "lower_importance", "removal_permitted"], evaluability=evaluability(k, it, sc, "+"))
        return dict(base, kind=k, target={"item": it, "scope": sc}, scope="persistent")
    if k == "importance_comparison":
        return dict(base, kind=k, target={"items": [e["preferred"], e["over"]]}, comparison={"preferred": e["preferred"], "over": e["over"]},
                    scope="persistent", change_marker=bool(e.get("change_marker")))
    if k == "conditional_concession":
        return dict(base, kind=k, target={"items": [e["preferred"], e["over"]]}, comparison={"preferred": e["preferred"], "over": e["over"]},
                    scope="conditional", condition={"base_proposal_id": base_id, "decrease_of": e["over"], "magnitude": "unresolved"})
    if k == "conditional_wish":
        return dict(base, kind=k, target={"items": [it]}, condition={"text": e.get("condition_text"), "applies_to_daily_layout": False})
    if k == "acceptance":
        return dict(base, kind=k, target={"proposal_id": base_id}, scope="this_proposal")
    if k == "observed_relation":
        return dict(base, kind=k, target={"item": it}, observed=e.get("observed"))
    if k == "unsupported":
        return dict(base, kind=k, target={"topic": e.get("topic"), "region_label": e.get("region_label")},
                    evaluability={"category": 4, "reason": "4つの評価項目で表せない（LLM の判定）"})
    return dict(base, kind="clarification", reason=e.get("reason") or "llm_clarification", evaluability={"category": 5, "reason": "確認が必要"})
