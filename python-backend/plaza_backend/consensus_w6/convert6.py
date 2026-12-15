"""I′ の出力からイベントへの変換の局所修正（pw-convert-conditional-multi-v1、開発版）。I′ の指示文・出力仕様・検証（iprime3.SYSTEM_PROMPT・validate）は v5 のまま使う。

v5 の変換（iprime3.to_events）の反例（analysis/spatial_step2_pw_v6.py local の ②）:
  条件つきの希望（type=wish・persistence=conditional）に複数の場所（scope.type=multi）が付くと、複数範囲の分岐が先に働き、
  条件を落として、場所ごとの無条件の継続希望（kind=wish・valid=persistent）を作っていた（「催しの日だけ、東と西の両方に座れる場所がほしい」が、日常の配置の希望になる）。
v6 の扱い:
  each（それぞれに）   … 場所ごとの条件つきの希望（kind=conditional_wish。日常の配置の評価に入れない。v5 の単一範囲の条件つきの希望と同じ扱い）
  either・equal        … 条件つきの希望として1件保持し、範囲の論理は確認待ちにする（敷地全体・1つの場所に置き換えない）
  条件の本文がない      … 条件が未確定であることを unresolved_parts に残す（無条件の希望にしない）
他の種類の変換は iprime3.to_events をそのまま呼ぶ（証拠ごとに独立な変換なので、1件ずつ呼んでも結果は同じ）。
"""
from ..consensus_w2 import extract2 as X2
from ..consensus_w5 import iprime3 as I3
from . import CONVERT6_VERSION


def _is_conditional_multi(it):
    return it["type"] == "wish" and it["persistence"] == "conditional" and (it.get("scope") or {}).get("type") == "multi" and it.get("item") in I3.ITEMS


def to_events6(items, X, person, uid, base, vocab, order=(), source_label=I3.IPRIME3_VERSION):
    out = []
    for it in items:
        if not _is_conditional_multi(it) or I3._object_problem(it, vocab):
            out.extend(I3.to_events([it], X, person, uid, base, vocab, order, source_label))
            continue
        item, d = it["item"], it["direction"]
        labs, logic = list(it["scope"]["labels"]), it["scope"]["logic"]
        dd = d if d in ("+", "-", "maintain") else "unresolved"
        unresolved = list(it["unresolved"])
        if not it.get("condition_text"):
            unresolved.append("condition_text")
        common = {"span": it["span"], "person": person, "utterance_id": uid, "base_proposal_id": base, "rule": "I3+convert6", "extractor": source_label,
                  "valid": {"scope": "conditional", "from_proposal": base}, "iprime_evidence_id": it["evidence_id"], "iprime_type": it["type"], "understanding": it["understanding"],
                  "condition": {"text": it.get("condition_text"), "applies_to_daily_layout": False}, "direction": dd, "change_marker": bool(it["change_marker"]),
                  "converter": CONVERT6_VERSION}
        if it.get("quantity"):
            common["quantity_stated"] = dict(it["quantity"])
            unresolved.append("quantity_level")
        if logic == "each":
            gid = f"{uid}:each:{'|'.join(labs)}"
            for lab in labs:
                s2 = X2.resolve_scope(X.geo, X.regions, lab, item)
                out.append(dict(common, kind="conditional_wish", target={"item": item, "scope": s2, "objects": X2.TARGET_OBJECTS.get(item), "group": {"id": gid, "logic": "each", "labels": labs}},
                                unresolved_parts=sorted(set(unresolved)), evaluability=X2.evaluability("wish", item, s2, dd)))
        else:
            r2 = f"{logic}:{'|'.join(labs)}"
            out.append(dict(common, kind="conditional_wish", target={"item": item, "scope": None, "relation": r2, "objects": X2.TARGET_OBJECTS.get(item), "group": {"id": f"{uid}:{r2}", "logic": logic, "labels": labs}},
                            unresolved_parts=sorted(set(unresolved + ["scope_logic"])),
                            needs_clarification=f"条件つきの希望の、複数の場所の論理『{logic}』は今の記録で表せない（敷地全体・1つの場所に置き換えない）",
                            evaluability={"category": 4, "reason": f"条件つき・複数範囲の論理『{logic}』（保持だけ）"}))
    return out


def interpret6(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION):
    """抽出の出力 → 検証（v5 と同じ）→ イベント（v6 の変換）。違反した証拠は適用せず確認待ちを立てる（v5 の interpret と同じ）。"""
    v = I3.validate(output, utterance["text"], vocab)
    evs = to_events6(v["items"], X, utterance["person"], utterance["utterance_id"], utterance.get("base_proposal_id"), vocab, order, source_label)
    if v["rejected"] or v["output_errors"]:
        evs.append({"kind": "clarification", "span": utterance["text"], "person": utterance["person"], "utterance_id": utterance["utterance_id"],
                    "base_proposal_id": utterance.get("base_proposal_id"), "rule": "I3-rejected", "extractor": source_label,
                    "valid": {"scope": "this_turn", "from_proposal": utterance.get("base_proposal_id")},
                    "reason": "抽出の出力が検証に通らなかった（その部分は記録に適用していない）", "candidates": [], "validation_rejected": True,
                    "rejected": [{"index": r["index"], "errors": r["errors"]} for r in v["rejected"]], "output_errors": v["output_errors"]})
    return {"validation": v, "events": evs}
