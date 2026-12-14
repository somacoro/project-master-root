"""R1: 実LLMによる証拠抽出器 I' の入力・出力形式・検証・規則形式への変換（pw-llm-extract-v1、支援側）。

役割分担: LLM は発話の意味と根拠の範囲（span）の抽出だけを担当する。人物別の状態更新・重み・幾何・効用・選択は
consensus_w の数理処理が担当する（LLM に重みや配置案を出させない）。

送信する情報（公開情報だけ。U10）:
  system … SYSTEM_PROMPT（固定。評価項目の一覧・種類の定義・規則・出力形式）
  user   … {"utterance": 発話, "speaker": 中立の話者ラベル, "base_proposal": 中立の基準案ラベル,
            "regions": [{"label", "use"}]（場面の公開の領域ラベル）, "context": [{"speaker", "text"}]（直前の公開発話。無ければ空）}
送らない情報: 正解イベント・条件名・意味を示す発話ID・私的な重み・満足曲線・許容条件・未発話の理想・評価側の採点。
"""
import json
import re

from . import LLM_EXTRACT_VERSION
from ..consensus_w import evidence as EV

KINDS = ("wish", "importance_comparison", "op_goal", "conditional_concession", "conditional_wish", "sufficiency", "acceptance",
         "withdrawal", "not_required", "observed_relation", "unsupported", "clarification")
ITEMS = ("lawn_area", "seats", "event_area", "rest_seats")
SCOPES = ("persistent", "this_turn", "this_proposal", "conditional", "relative_to_base", "none")
USE_JA = {"lawn": "芝生", "paving": "舗装", "path": "通路", "planting": "植栽"}
PAIR_KINDS = ("importance_comparison", "conditional_concession")
ITEM_KINDS = ("wish", "op_goal", "conditional_wish", "sufficiency", "withdrawal", "not_required", "observed_relation")

SYSTEM_PROMPT = """広場の配置を話し合う参加者の発話から、配置の評価に使う根拠イベントを抜き出してください。案を作る・評価する・気持ちを推測することはしません。書かれていることだけを記録します。

評価項目 item:
lawn_area=芝生の広さ / seats=座れる量（座席・ベンチの席。台数ではない） / event_area=イベントや催し・にぎわいに使える広さ / rest_seats=木の近くや木陰で休める席
4つのどれにも当たらない内容に item を作らない。

種類 kind:
wish=持続する希望（item 1つ）
importance_comparison=2項目のどちらを重視・優先するか（preferred=重視する側、over=劣後する側）
op_goal=次の案に向けた一回の操作の依頼（item 1つ。量は決めない）
conditional_concession=一方が減る・狭くなるのを条件付きで認め、他方を守る表明（preferred=守る側、over=減ってよい側）
conditional_wish=特定の日・時期など条件つきの希望（item と condition_text）
sufficiency=今の案の量で足りている・十分という表明（item 1つ）
acceptance=いま示されている案を受け入れる表明
withdrawal=以前の希望を取り下げる・もう要らない（item 1つ）
not_required=必ずしも必要ではないという表明。反対ではない（item 1つ）
observed_relation=今の状態についての観察の陳述。希望を推測しない（item と observed）
unsupported=意味は分かるが4つの評価項目で表せない内容（topic に短い説明。item は null）
clarification=対象を特定できず確認が必要（reason に短い説明）

規則:
- 1つの発話から、意味ごとに複数のイベントが出ることがある。根拠のない発話（あいさつ・相づち）は events を空にする。
- 数値がなくても比較・譲歩・十分性を読み取る。量（何席・何m2）は推定しない。
- 話者が述べていない優先順位・重み・許容量を作らない。2つを並べて挙げただけなら wish を2つにし、比較にしない。
- システムや他の人が出した案は、話者の好みの根拠にしない。context は指示語や「やっぱり」の理解にだけ使う。
- 考えを変える言葉（やっぱり・考え直して等）があれば change_marker を true。
- 場所の言葉（中央・東・西・北・南など）があれば region_label にそのまま書く。
- span は根拠になった部分を原文のまま抜き出す。

scope: wish・importance_comparison・withdrawal・not_required は persistent、op_goal は this_turn、acceptance は this_proposal、conditional_concession・conditional_wish は conditional、sufficiency は relative_to_base、ほかは none。

出力は次の形の JSON だけ:
{"events":[{"kind":"","span":"","item":null,"preferred":null,"over":null,"scope":"","region_label":null,"change_marker":false,"condition_text":null,"observed":null,"topic":null,"reason":null}]}"""

USER_KEYS = ("utterance", "speaker", "base_proposal", "regions", "context")


def public_regions(scene_regions):
    """場面の領域から、送信してよい公開のラベルと用途だけを作る（ID は送らない）。"""
    out = []
    for r in scene_regions:
        for lab in (r.get("labels") or []):
            out.append({"label": lab, "use": USE_JA.get(r["use"], r["use"])})
    return sorted(out, key=lambda x: (x["use"], x["label"]))


def build_user(utterance, speaker_label, base_label, regions_public, context):
    return {"utterance": utterance, "speaker": speaker_label, "base_proposal": base_label, "regions": regions_public,
            "context": [{"speaker": c["speaker"], "text": c["text"]} for c in (context or [])]}


def parse(text, finish_reason=None):
    """応答の検証。形式の失敗（JSON でない・events が無い・種類が不明・打ち切り）だけを format_invalid とする（技術的な再試行の対象）。
    欄の不足や値の不整合は意味上の誤りとして残し、再試行しない（採点で数える）。"""
    if finish_reason == "length":
        return None, {"kind": "format_invalid", "detail": "truncated (finish_reason=length)"}
    try:
        obj = json.loads(text)
    except Exception as e:  # noqa: BLE001
        m = re.search(r"\{.*\}", text or "", flags=re.S)
        if not m:
            return None, {"kind": "format_invalid", "detail": f"not json: {type(e).__name__}"}
        try:
            obj = json.loads(m.group(0))
        except Exception as e2:  # noqa: BLE001
            return None, {"kind": "format_invalid", "detail": f"not json: {type(e2).__name__}"}
    if not isinstance(obj, dict) or not isinstance(obj.get("events"), list):
        return None, {"kind": "format_invalid", "detail": "missing events list"}
    evs = []
    for e in obj["events"]:
        if not isinstance(e, dict) or e.get("kind") not in KINDS:
            return None, {"kind": "format_invalid", "detail": f"unknown kind or non-object event: {str(e)[:80]}"}
        evs.append({k: e.get(k) for k in ("kind", "span", "item", "preferred", "over", "scope", "region_label", "change_marker",
                                          "condition_text", "observed", "topic", "reason")})
    return evs, None


def event_issues(e, utterance):
    """意味上の不備（再試行しない・採点で数える）。"""
    iss = []
    if e["kind"] in ITEM_KINDS and e.get("item") not in ITEMS:
        iss.append("item_missing_or_unknown")
    if e["kind"] in PAIR_KINDS and (e.get("preferred") not in ITEMS or e.get("over") not in ITEMS or e.get("preferred") == e.get("over")):
        iss.append("pair_missing_or_invalid")
    if e.get("span") and e["span"] not in utterance:
        iss.append("span_not_in_utterance")
    if e.get("scope") not in SCOPES:
        iss.append("scope_unknown")
    return iss


def to_v0_evidence(e, utterance, person, uid, base_id, regions, base_features=None):
    """LLM のイベント → consensus_w の根拠の形（状態更新は consensus_w.wishset で行う）。不備のあるイベントは clarification に落とす。"""
    X = EV.Extractor(regions)
    span = e.get("span") or utterance
    rng = [utterance.find(span), utterance.find(span) + len(span)] if span in utterance else None
    base = {"span": span, "span_range": rng, "rule": "LLM", "person": person, "utterance_id": uid, "base_proposal_id": base_id,
            "extractor": LLM_EXTRACT_VERSION}
    iss = event_issues(e, utterance)
    k = e["kind"]
    if ("item_missing_or_unknown" in iss) or ("pair_missing_or_invalid" in iss):
        return dict(base, kind="clarification", reason="llm_event_incomplete", llm_kind=k, issues=iss)
    labels = [e["region_label"]] if e.get("region_label") else []
    if k in ("wish", "op_goal"):
        regs, rstat = X._regions_for(labels, e["item"])
        d = dict(base, kind=k, target={"item": e["item"], "region_ids": regs, "region_resolution": rstat, "region_labels": labels},
                 direction="+", scope="persistent" if k == "wish" else "this_turn")
        if k == "op_goal":
            d.update(magnitude="unresolved", importance="unresolved")
        return d
    if k == "importance_comparison":
        return dict(base, kind=k, target={"items": [e["preferred"], e["over"]]}, comparison={"preferred": e["preferred"], "over": e["over"]},
                    scope="persistent", change_marker=bool(e.get("change_marker")), direction=None)
    if k == "conditional_concession":
        return dict(base, kind=k, target={"items": [e["preferred"], e["over"]]}, comparison={"preferred": e["preferred"], "over": e["over"]},
                    scope="conditional", condition={"base_proposal_id": base_id, "decrease_of": e["over"], "magnitude": "unresolved"})
    if k == "conditional_wish":
        return dict(base, kind=k, target={"items": [e["item"]]}, direction="+", scope="conditional",
                    condition={"text": e.get("condition_text"), "applies_to_daily_layout": False})
    if k == "sufficiency":
        return dict(base, kind=k, target={"item": e["item"]}, scope="relative_to_base",
                    base_value=(base_features or {}).get(e["item"]),
                    not_inferred=["acceptable_below_base", "permanently_unneeded", "absolute_upper_limit", "exact_satisfaction_curve"])
    if k == "acceptance":
        return dict(base, kind=k, target={"proposal_id": base_id}, scope="this_proposal")
    if k in ("withdrawal", "not_required"):
        return dict(base, kind=k, target={"item": e["item"]}, scope="persistent")
    if k == "observed_relation":
        return dict(base, kind=k, target={"item": e["item"]}, observed=e.get("observed"))
    if k == "unsupported":
        return dict(base, kind=k, target={"topic": e.get("topic")})
    return dict(base, kind="clarification", reason=e.get("reason") or "llm_clarification")
