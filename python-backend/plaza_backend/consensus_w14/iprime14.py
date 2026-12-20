"""I′ 新版（pw-iprime-v14、開発版・未採用。実LLM の抽出性能は未確認）。

構成（旧版 iprime3 を土台に、v13・v14 の項目と取得経路の記録を足す）:
  vocab14             … 公開の語彙。場所の語、種類ごとの追加・移動・撤去の権限（初期／追加の物体）、この環境で評価できる項目（key・名前・単位）、利用できない項目の名前
  SYSTEM_PROMPT14     … 環境に依らない固定の指示（環境ごとの項目は入力の available_items で渡す）。旧版の指示に、新しい項目・関係と設置場所・条件付き・撤去の依頼・未対応の扱いを足した
  build_user_payload14・check_payload14 … I′ へ送る入力（公開情報だけ。鍵の一覧を固定）
  OUTPUT_SCHEMA14     … 構造化出力の形（旧版の欄と同じ。item の値に v13 の項目を足す）
  parse14             … 形式の検査（旧版と同じ。形式の失敗だけが技術失敗）
  interpret_utterance14 … 検証・イベント変換（interpret14）と取得経路の記録 route14
取得経路（route14.route）: structured／structured_partial_missing（構造化結果にない意味を規則が補った、または一部の根拠が検証で落ちた）／empty_evidence（根拠が空の正常応答）／technical_failure（応答なし・形式不正）。
規則による追加（公開原発話・根拠部分）と、正しい意味を仮定した人工イベント（artificial）は別に記録する。
"""
import copy
import json

from ..consensus_w5 import iprime3 as I3
from ..consensus_w13 import interpret13 as I13
from ..consensus_w13 import registry13 as R13
from . import interpret14 as I14

IPRIME14_VERSION = "pw-iprime-v14"
USER_KEYS14 = I3.USER_KEYS + ("available_items", "unavailable_items", "edit_permissions")
ITEM_LABELS_OLD = {"lawn_area": ("芝生の広さ", "m2"), "seats": ("座れる量（席数）", "席"), "event_area": ("イベントや催しに使える広さ", "m2"), "rest_seats": ("木の近くや木陰で休める席", "席"),
                   "bench_count": ("ベンチの台数（数量つきの依頼で単位が「台」の時だけ）", "台")}

SYSTEM_PROMPT14 = I3.SYSTEM_PROMPT.replace(
    """評価項目 item:
lawn_area=芝生の広さ / seats=座れる量（席数） / event_area=イベントや催しに使える広さ / rest_seats=木の近くや木陰で休める席 / bench_count=ベンチの台数（数量つきの依頼で単位が「台」の時だけ）
どれにも当たらない内容に item を作らない（type は unsupported、topic に短い説明、item は null）。""",
    """評価項目 item: 入力の available_items の key から選ぶ（名前と単位は available_items にある）。unavailable_items にある内容や、どれにも当たらない内容に item を作らない（type は unsupported、topic に短い説明、item は null）。
別の項目に読み替えない（例: テントを置きたい → 置ける区画の項目にしない、屋台・ミストなど登録のない物 → unsupported。木を移してほしい → 新しく植える項目にしない）。
関係と設置場所を分ける: 「中央とつながるステージ」「広場と一体で使えるステージ」は中央との接続（stage_center_link。scope は none）、「中央にステージを置く」は設置場所（stage_count と scope の labels）。1つの発話で両方を別々に述べた時だけ、2つの evidence にする。
新しく植える木（planted_trees）と今ある木を残す（trees_preserved）を分ける。屋根の下の席（covered_seats）と屋根の数（roof_count）を分ける。机とベンチで囲める場所（social_spots）と机の数（table_count）を分ける。""").replace(
    """- 物体がベンチ・座席でない時（テーブル・遊具・ステージなど）や、addable_objects にない種類を追加・削除・移動する依頼は type="unsupported"、object_text にその語。台数だけを取り出してベンチの依頼にしない。""",
    """- addable_objects にない種類や edit_permissions で許されていない操作（追加・移動・撤去）の依頼は type="unsupported"、object_text にその語。台数だけを取り出してベンチの依頼にしない。
- 「Ａを削ってまでＢを増やさなくていい」のような条件つきの表明は conditional_concession（over に削られる側、preferred に守る側。条件の部分は condition_text）。Ｂを増やさない・Ｂがいらないという無条件の否定にしない。
- 「増やさなくていい」（要求しない）、「十分」（sufficiency）、「植えないで」（追加しない）、「いらない」（ない方がよい）、「撤去して」（撤去の依頼。物体の種類と権限を object_text に）を区別する。""")

OUTPUT_SCHEMA14 = copy.deepcopy(I3.OUTPUT_SCHEMA)
OUTPUT_SCHEMA14["version"] = IPRIME14_VERSION
OUTPUT_SCHEMA14["evidence_item"]["item"] = "available_items の key のいずれか、または null"


def vocab14(scene, geo_scopes):
    """公開の語彙（環境の公開定義だけから作る）。"""
    v = I3.public_vocabulary(scene, geo_scopes)
    rules = scene.spec.get("rules13") or {}
    types = rules.get("types") or {}
    perms = {t: {"available": bool(d.get("available")), "add": bool(d.get("add")), "move": d.get("move"), "remove": d.get("remove")} for t, d in sorted(types.items())}
    avail, unavail = [], []
    for k, (label, unit) in ITEM_LABELS_OLD.items():
        avail.append({"key": k, "label": label, "unit": unit})
    for k, d in I13.ITEMS13_INTERP.items():
        a, why = I13.availability(scene.spec, k)
        if a in ("ok", "op_not_permitted"):
            avail.append({"key": k, "label": d["label"], "unit": d["unit"], "edit": "ok" if a == "ok" else "測定だけ（編集の権限なし）"})
        else:
            unavail.append({"label": d["label"], "reason": why})
    for k in I13.SURF_ITEMS:
        avail.append({"key": k, "label": {"surf_paved": "舗装の面の広さ", "surf_lawn": "芝生の面の広さ", "surf_soil": "土の面の広さ"}[k], "unit": "m2"})
    return dict(v, addable_objects=sorted(t for t, d in types.items() if d.get("available") and d.get("add")) or v["addable_objects"], available_items=avail, unavailable_items=unavail, edit_permissions=perms,
                env_key=R13.env_key13(scene.spec))


def build_user_payload14(utterance_text, speaker_label, base_label, vocab, proposal_labels=(), context=(), objects=()):
    p = I3.build_user_payload(utterance_text, speaker_label, base_label, vocab, proposal_labels, context, objects)
    p.update(available_items=[dict(x) for x in vocab["available_items"]], unavailable_items=[x["label"] for x in vocab["unavailable_items"]], edit_permissions=copy.deepcopy(vocab["edit_permissions"]))
    return p


def check_payload14(payload):
    ex = sorted(set(payload) - set(USER_KEYS14)) + sorted(set(USER_KEYS14) - set(payload))
    if ex:
        raise ValueError(f"I′ v14 の入力の鍵が仕様と違う: {ex}")
    for c in payload["context"]:
        if set(c) != set(I3.CONTEXT_KEYS):
            raise ValueError(f"I′ v14 の入力の context の鍵が仕様と違う: {sorted(c)}")
    return True


def parse14(text, finish_reason=None):
    if text is None:
        return None, {"kind": "no_response", "detail": "応答なし"}
    return I3.parse(text, finish_reason)


def route14(raw_text, parsed, perr, interp, artificial=False):
    """取得経路の記録。interp は interpret14 の戻り値（技術失敗の時は None）。"""
    if artificial:
        return {"route": "artificial_event", "note": "正しい意味を仮定して与えた人工イベント（抽出の結果ではない）"}
    if perr is not None:
        return {"route": "technical_failure", "kind": perr.get("kind"), "detail": perr.get("detail")}
    evs = interp["events"] if interp else []
    struct = [e for e in evs if e.get("acquired_by") == I14.R1 and e.get("kind") not in ("held_interpretation",)]
    rule_add = [e for e in evs if e.get("acquired_by") in (I14.R2, I14.R2F) and e.get("kind") not in ("held_alias13", "held_alias14")]
    rejected = (interp or {}).get("validation", {}).get("rejected") or []
    n_ev = len(parsed.get("evidence") or [])
    if n_ev == 0:
        r = "empty_evidence"
    elif rejected or rule_add:
        r = "structured_partial_missing"
    else:
        r = "structured"
    return {"route": r, "n_evidence": n_ev, "n_structured_events": len(struct), "n_rejected": len(rejected),
            "rule_additions": [{"kind": e.get("kind"), "item": (e.get("target") or {}).get("item") if isinstance(e.get("target"), dict) else None, "rule": e.get("rule"), "span": e.get("span")} for e in rule_add],
            "v14_log": {k: v for k, v in ((interp or {}).get("added", {}).get("v14") or {}).items() if v}}


def interpret_utterance14(raw_text, utterance, X, vocab, order, scene_spec, base_values, rules=None, rules13=None, rules14=None, finish_reason=None):
    """応答本文 → (イベント, 経路の記録, 解釈の結果)。技術失敗の時はイベントなし（原発話全文の補いは pipeline の規則 fulltext_fill に任せる）。"""
    parsed, perr = parse14(raw_text, finish_reason)
    if perr is not None:
        return [], route14(raw_text, None, perr, None), None
    utt = dict(utterance)
    r = I14.interpret14(parsed, utt, X, vocab, order, source_label=f"{IPRIME14_VERSION}(iprime_llm)", rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values, rules14=rules14)
    return r["events"], route14(raw_text, parsed, None, r), r


def mock_output(evidence):
    """模擬の応答本文（試験用。実LLM の出力ではない）。"""
    return json.dumps({"evidence": evidence}, ensure_ascii=False)
