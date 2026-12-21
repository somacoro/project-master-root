"""発話の解釈の局所修正（pw-interpret-v21、開発版・未採用）。interpret19 は変えない（その結果に足すだけ）。

v19・v20 からの差（依頼【3】①。PH20-1）:
  今回限りの操作の依頼（op_request）で、interpret13 が何も出さずに次へ進んでいた形を、必ず記録に残す。
    (a) 数量がなく、向き（増やす・減らす・維持）と対象（項目・範囲）が決まり、基準案の値を測れる時 → 向き付きの今回限りの依頼（op_goal・goal_type=direction）。
        数量は補わない。達成は「基準案の値より大きい（小さい）／下回らない（維持）」で判定する（既存の向きの依頼の判定 select3.goal_status と同じ）。有効なのは発話の時点の基準案の間だけ
    (b) それ以外で何も出ていない形（基準案の値を測れない・向きが決まらない など）→ 保留の記録（held13・reason=meaning_unresolved）。適用しない
  数量つきの減少の依頼は、interpret15 の単位の規則で既に未対応の記録（unsupported13）になる（ここでは足さない）。
  継続の希望（wish）には変えない。同じ発話・同じ項目・同じ範囲に既に事象（依頼・未対応・保留・不採用）がある時は足さない（二重に数えない）。
"""
import copy

from ..consensus_w13 import interpret13 as I13
from ..consensus_w15 import interpret15 as I15
from ..consensus_w18 import interpret18 as I18
from ..consensus_w19 import interpret19 as I19
from . import INTERPRET21_VERSION

RULE_DIR = "interpret21.op_request_direction"
RULE_HELD = "interpret21.op_request_held"
DIRECTIONS = ("+", "-", "maintain")
HANDLED_KINDS = ("op_goal", "unsupported13", "held13", "interpret_rejected13", "max_level13", "unsupported", "held_record", "concession_request18", "op_priority")


def _scope_key(sc):
    return (sc or {}).get("label") or "site"


def silent_op_requests21(output, utterance, X, spec, base_values, events):
    """I′ の構造化出力の op_request のうち、事象になっていないものを拾う。戻り値: (足す事象, 記録)。"""
    out = I18.normalize18(output)
    base = utterance.get("base_proposal_id")
    add, log = [], []
    for it in out.get("evidence") or []:
        if not isinstance(it, dict) or it.get("type") != "op_request" or not it.get("item"):
            continue
        item = I13.ALIASES.get(it.get("item"), it.get("item"))
        if item not in I13.ITEMS13_INTERP:
            continue                                              # 旧 4 項目・地表の項目は旧経路が向きの依頼を作る（ここでは扱わない）
        labs = ((it.get("scope") or {}).get("labels") or [])
        for lab in (labs or [None]):
            sc = I13._scope(X, lab, item)
            same = [e for e in events + add if e.get("utterance_id") == utterance["utterance_id"] and e.get("kind") in HANDLED_KINDS
                    and (I15._item(e) in (item, None) or (e.get("target") or {}).get("item") == item)
                    and (e.get("span") == it.get("span") or I15._overlap(e.get("span"), it.get("span")))
                    and (e.get("kind") != "op_goal" or _scope_key((e.get("target") or {}).get("scope")) == _scope_key(sc))]
            if same:
                continue
            q = it.get("quantity") or {}
            dirn = it.get("direction") or "+"
            bv = base_values.value(X, base, item, sc) if base_values is not None else None
            com = dict(I13._common(it, utterance, I13.R1, RULE_DIR), valid={"scope": "this_turn", "from_proposal": base})
            if q.get("value") is None and dirn in DIRECTIONS and bv is not None and not (it.get("unresolved") or []):
                add.append(dict(com, kind="op_goal", goal_type="direction", target={"item": item, "scope": sc}, direction=dirn, usable=True, magnitude="unresolved", base_value=bv, extractor=INTERPRET21_VERSION,
                                note21="数量のない今回限りの依頼。数量を補わず、基準案からの向きの変化で判定する"))
                log.append({"utterance_id": utterance["utterance_id"], "item": item, "scope": _scope_key(sc), "direction": dirn, "action": "direction_goal", "base_value": bv})
            else:
                why = ("base_value_unavailable（基準案の値を測れない）" if bv is None else "quantity_with_non_plus_direction（数量つきの減少・維持の依頼。旧経路に規則がない）" if q.get("value") is not None
                       else "direction_unresolved（向きが決まらない）" if dirn not in DIRECTIONS else "target_unresolved（対象が決まらない）")
                add.append(dict(com, rule=RULE_HELD, kind="held13", reason="meaning_unresolved", detail=why, target={"item": item, "scope_labels": labs}, usable=False, extractor=INTERPRET21_VERSION))
                log.append({"utterance_id": utterance["utterance_id"], "item": item, "scope": _scope_key(sc), "direction": dirn, "action": "held", "why": why})
    return add, log


def interpret21(output, utterance, X, vocab, order=(), source_label=None, rules=None, scene_spec=None, rules13=None, base_values=None, rules14=None, rules15=None, rules18=None, rules19=None,
                iprime_version=None, output_origin="unknown", rules21=None):
    r = I19.interpret19(output, utterance, X, vocab, order, source_label=source_label, rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values, rules14=rules14, rules15=rules15, rules18=rules18,
                        rules19=rules19, iprime_version=iprime_version, output_origin=output_origin)
    if (rules21 or {}).get("silent_op_request", True) is False:
        return r
    add, log = silent_op_requests21(output, utterance, X, scene_spec, base_values, r["events"])
    if not add:
        return dict(r, added21=[])
    r = dict(r, events=[copy.deepcopy(e) for e in r["events"]] + add, added21=log)
    return r
