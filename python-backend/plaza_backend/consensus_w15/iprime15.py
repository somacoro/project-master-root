"""I′ 新版（pw-iprime-v15、開発版・未採用。実LLM の抽出性能は未確認）。iprime14 を土台に、v14 で確認した不整合だけを直す（iprime14 は変えない）。

  SYSTEM_PROMPT15 … iprime14 の指示から次を直した（置き換えの表 PROMPT15_EDITS）
      1. 数量の単位を available_items の unit に合わせる（旧版は 台・席・人 だけ）
      2. 「ＡをＶてまでＢを増やさなくていい」の欄の意味を一つにする（preferred＝守りたい側Ａ、over＝増加を見送ってよい側Ｂ、decrease_of＝null、condition_text、persistence conditional）。
         一方が減るのを認める表明（旧版の条件付きの譲歩）だけ over と decrease_of に減ってよい側を入れる（検証 interpret15 と同じ意味）
      3. 要求しない・十分・追加しない・ない方がよい・撤去の依頼・取り下げの区別と、条件つきの希望を無条件の希望にしないこと
      4. 入力の説明に available_items・unavailable_items・edit_permissions を足す
  vocab15        … 公開の語彙。available_items の key の重複を除き（v14 は surf_paved が 2 回）、各行に単位・数量の可否・範囲の扱い・編集の可否を持たせる（edit_permissions と照合）
  context15・objects15 … 公開の履歴（それまでの公開発話と、その発話が向けられた案）と、最新の案にある公開の物体（ID・種類・場所の語）。v14 の runner は両方を空にしていた
  build_user_payload15・check_payload15 … 送信本文の入力（鍵・行の鍵・重複・型・禁止語の検査）
  parse15・route15・interpret_utterance15 … 形式の検査（応答なし・形式不正は技術失敗）、取得経路、検証とイベント変換（interpret15）
"""
import copy
import json
import re

from ..consensus_w2 import geo as G2
from ..consensus_w5 import iprime3 as I3
from ..consensus_w13 import interpret13 as I13
from ..consensus_w14 import iprime14 as IP14
from . import interpret15 as I15
from . import units15 as U15

IPRIME15_VERSION = "pw-iprime-v15"
USER_KEYS15 = IP14.USER_KEYS14
ROW_KEYS15 = ("key", "label", "unit", "quantity", "scope", "edit")
RELATION_ITEMS = ("stage_center_link", "route_center_reach", "route_center_through", "route_center_through_paved")
OBJECT_TYPE_LABEL = {"bench": "ベンチ", "tree": "木", "roof": "屋根", "stage": "ステージ", "table": "机"}
CONTEXT_MAX = 40          # 公開履歴の上限（新しい方から。上限を超えた分は省いたことを context_truncated に記録する）
FORBIDDEN_PAYLOAD = re.compile(r"evaluator|ideal|private|weight|utility|posterior|hypothes|candidate|cand_id|method|apply_mode|tolerance_true|理想|許容条件|評価側|重み|候補|方式", re.I)

PROMPT15_EDITS = [
    ("context=これまでの公開発話（about はその発話が向けられた案）。",
     "available_items=この環境で評価できる項目（key・名前 label・単位 unit・数量を付けられるか quantity・範囲の扱い scope・編集の可否 edit） / unavailable_items=この環境で利用できない内容 / edit_permissions=物体の種類ごとの追加・移動・撤去の権限 / "
     "context=これまでの公開発話（about はその発話が向けられた案）。",
     "入力の説明"),
    ("- quantity: span にある数字と単位（台・席・人）の組だけ。",
     "- quantity: span にある数字と単位の組だけ。unit はその item の available_items の unit（本・基・台・席・人・か所・区画など）。quantity が false の項目や、単位が項目と合わない数量は作らない。案の番号（P002 など）・物体の番号は数量にしない。",
     "数量の単位"),
    ("- 「Ａを削ってまでＢを増やさなくていい」のような条件つきの表明は conditional_concession（over に削られる側、preferred に守る側。条件の部分は condition_text）。Ｂを増やさない・Ｂがいらないという無条件の否定にしない。",
     "- 「ＡをＶ（削る・減らす等）てまでＢを増やさなくていい」は、Ａを守りたい・Ｂの増加は見送ってよいという条件つきの表明。conditional_concession で、comparison の preferred に守りたい側Ａ、over に増加を見送ってよい側Ｂ、concession.decrease_of は null（減ってよい側はない）、condition_text に「ＡをＶてまで」、persistence は conditional。"
     "Ｂを増やさない・Ｂがいらないという無条件の否定や、継続的な重要度の比較にしない。「今回は芝生が少し減ってもいいので、ベンチを増やして」のように一方が減るのを認める時だけ、over と concession.decrease_of に減ってよい側を入れる。",
     "条件つきの譲歩の欄の意味"),
    ("- 「増やさなくていい」（要求しない）、「十分」（sufficiency）、「植えないで」（追加しない）、「いらない」（ない方がよい）、「撤去して」（撤去の依頼。物体の種類と権限を object_text に）を区別する。",
     "- 次を区別する: 「増やさなくていい」「なくてもいい」＝not_required（direction は null。以前の希望の取り下げにしない）／「もう十分」＝sufficiency／「植えないで」「増やさないで」＝wish の direction \"-\"（追加しない）／"
     "「いらない」「ない方がいい」＝wish の direction \"-\"（ない方がよい）／「撤去して」＝撤去の依頼（edit_permissions で撤去が許されている種類なら op_request の direction \"-\" と object_text、許されていなければ unsupported と object_text）／"
     "以前の自分の希望を取り下げる表明＝withdrawal。\n"
     "- 「イベントの時だけ」「雨の日だけ」などの条件つきの希望は wish の persistence \"conditional\" と condition_text（条件の部分、原文のまま）。条件のない wish や数量にしない。",
     "否定・不要・撤去・取り下げ・条件つきの希望の区別"),
]


def _apply_edits(text, edits):
    for old, new, why in edits:
        n = text.count(old)
        if n != 1:
            raise ValueError(f"I′ v15 の指示の置き換え元が {n} 回現れる: {why}")
        text = text.replace(old, new)
    return text


SYSTEM_PROMPT15 = _apply_edits(IP14.SYSTEM_PROMPT14, PROMPT15_EDITS)

OUTPUT_SCHEMA15 = copy.deepcopy(IP14.OUTPUT_SCHEMA14)
OUTPUT_SCHEMA15["version"] = IPRIME15_VERSION
OUTPUT_SCHEMA15["evidence_item"]["quantity"]["unit"] = list(U15.UNITS_ALL)
OUTPUT_SCHEMA15["evidence_item"]["concession"]["decrease_of"] = "減ってよいと述べた item（over と同じ）。『ＡをＶてまでＢを増やさなくていい』のように減ってよい側がない時は null"
OUTPUT_SCHEMA15["evidence_item"]["comparison"]["preferred"] = "重視する・守る側の item"
OUTPUT_SCHEMA15["evidence_item"]["comparison"]["over"] = "劣後する側・減ってよい側・増加を見送ってよい側の item"
OUTPUT_SCHEMA15["evidence_item"]["condition_text"] = "条件付き受容・条件つきの希望・条件つきの譲歩の、条件の部分（原文のまま）"


def vocab15(scene, geo_scopes):
    """公開の語彙（環境の公開定義だけから作る）。available_items の key は重複させない。"""
    v = IP14.vocab14(scene, geo_scopes)
    perms = v["edit_permissions"]
    rows, seen, dups = [], set(), []
    for r in v["available_items"]:
        k = r["key"]
        if k in seen:
            dups.append(k)
            continue
        seen.add(k)
        d = I13.ITEMS13_INTERP.get(k)
        us = U15.units_of(k)
        typ = (d or {}).get("type")
        if d is None:
            edit = "既存の物の量（席はベンチの追加・移動・撤去の権限に従う）" if k in ("seats", "bench_count", "rest_seats") else "測定だけ（地表や広さ）"
        elif typ and typ in perms and (d.get("needs") == "add"):
            edit = "追加できる" if perms[typ].get("add") else "測定だけ（追加の権限なし）"
        else:
            edit = "測定だけ"
        rows.append({"key": k, "label": r["label"], "unit": "・".join(us) if us else (r.get("unit") if r.get("unit") in ("m2",) else "なし"),
                     "quantity": bool(us), "scope": "none（関係の項目。場所の語は付けない）" if k in RELATION_ITEMS else "place_labels（任意）", "edit": edit})
    return dict(v, available_items=rows, available_items_duplicates_removed=dups, vocab15_version=IPRIME15_VERSION)


def context15(prior_utterances, max_items=CONTEXT_MAX):
    """公開の履歴: それまでの公開発話（全員）と、その発話が向けられた案。私的な情報は渡さない（引数は公開の発話だけ）。"""
    ctx = [{"speaker": u["person"], "text": u["text"], "about": u.get("base_proposal_id") or "P000"} for u in prior_utterances if u.get("text")]
    truncated = max(0, len(ctx) - max_items)
    return ctx[truncated:], truncated


def objects15(state_json, geo_scopes, scene_spec=None):
    """最新の案にある公開の物体の呼び名（ID・種類・場所の語）。初期からある木は本数だけにまとめる（入力の量を抑える）。"""
    out, init_trees = [], 0
    init_ids = {o["id"] for o in ((scene_spec or {}).get("initial") or {}).get("objects") or []} if scene_spec else set()
    for o in (state_json or {}).get("objects") or []:
        t = o.get("type")
        if t == "tree" and (o["id"] in init_ids or re.fullmatch(r"T\d+", str(o["id"]))):
            init_trees += 1
            continue
        places = [lab for lab, sc in sorted(geo_scopes.items()) if lab != "外周" and G2.point_in_scope(sc, o.get("x", 0), o.get("z", 0))]
        name = I3.object_labels({"objects": [o]})[0] if t == "bench" and I3.object_labels({"objects": [o]}) else f"{OBJECT_TYPE_LABEL.get(t, t)} {o['id']}"
        out.append(f"{name}（{'・'.join(places) if places else '場所の語なし'}）")
    out = sorted(out)
    if init_trees:
        out.insert(0, f"初めからある木（{init_trees}本）")
    return out


def build_user_payload15(utterance_text, speaker_label, base_label, vocab, proposal_labels=(), context=(), objects=()):
    p = I3.build_user_payload(utterance_text, speaker_label, base_label, vocab, proposal_labels, context, objects)
    p.update(available_items=[{k: x[k] for k in ROW_KEYS15} for x in vocab["available_items"]], unavailable_items=[x["label"] for x in vocab["unavailable_items"]],
             edit_permissions=copy.deepcopy(vocab["edit_permissions"]))
    return p


def check_payload15(payload):
    """送信本文の入力の検査。鍵・行の鍵・重複・型と、評価側・方式の情報が入っていないこと。"""
    ex = sorted(set(payload) - set(USER_KEYS15)) + sorted(set(USER_KEYS15) - set(payload))
    if ex:
        raise ValueError(f"I′ v15 の入力の鍵が仕様と違う: {ex}")
    for c in payload["context"]:
        if set(c) != set(I3.CONTEXT_KEYS):
            raise ValueError(f"I′ v15 の入力の context の鍵が仕様と違う: {sorted(c)}")
    keys = [r.get("key") for r in payload["available_items"]]
    if len(keys) != len(set(keys)):
        raise ValueError("I′ v15 の available_items の key が重複している")
    for r in payload["available_items"]:
        if tuple(r) != ROW_KEYS15:
            raise ValueError(f"I′ v15 の available_items の行の鍵が仕様と違う: {sorted(r)}")
    if not all(isinstance(x, str) for x in payload["object_labels"]):
        raise ValueError("I′ v15 の object_labels は文字列の一覧")
    pub = {k: v for k, v in payload.items() if k not in ("utterance", "context")}            # 発話・公開履歴の本文は人が書いた公開の文なので語の検査の対象にしない
    s = json.dumps(pub, ensure_ascii=False)
    m = FORBIDDEN_PAYLOAD.search(s)
    if m:
        raise ValueError(f"I′ v15 の入力に評価側・方式の語がある: {m.group(0)!r}")
    return True


def parse15(text, finish_reason=None):
    return IP14.parse14(text, finish_reason)


def route15(raw_text, parsed, perr, interp, output_origin, artificial=False):
    r = IP14.route14(raw_text, parsed, perr, interp, artificial=artificial)
    r["output_origin"] = "artificial" if artificial else output_origin
    r["iprime_version"] = IPRIME15_VERSION
    r["counted_as_llm_success"] = (not artificial) and perr is None and output_origin in ("real_llm", "saved_real_llm")
    if interp:
        r["v15_log"] = {k: v for k, v in ((interp.get("added") or {}).get("v15") or {}).items() if v}
    return r


def interpret_utterance15(raw_text, utterance, X, vocab, order, scene_spec, base_values, output_origin, rules=None, rules13=None, rules14=None, rules15=None, finish_reason=None):
    """応答本文 → (イベント, 経路の記録, 解釈の結果)。技術失敗の時はイベントなし（規則の補いは pipeline15 の fulltext_fill に任せ、別に記録する）。"""
    parsed, perr = parse15(raw_text, finish_reason)
    if perr is not None:
        return [], route15(raw_text, None, perr, None, output_origin), None
    r = I15.interpret15(parsed, dict(utterance), X, vocab, order, source_label=f"{IPRIME15_VERSION}(iprime_llm)", rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values,
                        rules14=rules14, rules15=rules15, iprime_version=IPRIME15_VERSION, output_origin=output_origin)
    return r["events"], route15(raw_text, parsed, None, r, output_origin), r


def mock_output(evidence):
    """模擬の応答本文（試験用。実LLM の出力ではない）。"""
    return json.dumps({"evidence": evidence}, ensure_ascii=False)
