"""実LLM抽出器 I′ の新版（pw-iprime-v3、開発版）: 入出力仕様・指示文・検証・イベントへの変換。v4 の草案（iprime2、pw-iprime-v2-spec-draft）は変えない。

役割分担（R1 の I′・v4 の草案と同じ）: LLM は発話の意味と根拠の範囲（span）の抽出だけを担当する。人物別の記録への適用・重み・幾何・効用・選択・終了判定は
数理処理が担当する（LLM に重み・効用・配置案・合意の判定を出させない）。

v4 の草案からの変更（v4 の検証・変換で確かめた反例に対する局所修正。反例と修正後の確認は analysis/spatial_step2_pw_v5.py local）:
  数量と向き   … 数量つきの依頼の向きを + に固定しない（「2台減らして」を追加にしない）。追加（delta,+）・削減（delta,−）・合計（total）・
                 現在値の維持（total,maintain。述べた数が公開の現在値と一致する時だけ、その数ちょうどを保つ目標にする）を分ける。向きが決まらなければ実行しない
  数字の根拠   … 数量の数字と単位の組が span の中にあること（発話のどこかに同じ数字がある、だけでは認めない）。案の番号（P002・2番目の案）と
                 物体の番号（ベンチ2）は数量にしない。物体の番号は object_id_text に保持し、個別の物体の操作は実行せず確認待ちにする
  対象と操作   … ベンチ・座席でない物体、追加・削除を許可していない種類の操作は、敷地全体のベンチの依頼に変換しない（未対応として保持）
  向き         … 希望の向きが述べられていなければ + に補完しない（保留）
  範囲         … 全域の明示（site）・単一の場所・複数の場所（each／either／equal）・未定義の場所・近接関係を分ける。数量のない依頼・十分性・許容・取り下げ・復元でも、
                 複数の場所を敷地全体へ落とさない（each は場所ごと、either・equal は保持して確認待ち）
  反応         … 受容・条件付き受容・保留・修正要求に、対象の案（proposal_ref: current／previous／named／unknown）を付ける。条件付き受容は受容と別の種類
  優先関係     … 比較の形（form: explicit／indirect）と持続性（persistent／this_turn／unknown）を別の欄にする。持続性が決まらない比較は継続的な重み更新に使わない。
                 比較の相手を述べない重視（emphasis）は比較にしない
送信する情報は公開情報だけ（発話・中立の話者ラベル・最新の案のラベル・提示済みの案のラベルの列・公開の場所の語彙・追加できる物体・最新の案にある物体の呼び名・直前までの公開発話）。
"""
import copy
import json
import re

from ..consensus_w2 import extract2 as X2
from ..consensus_w4 import extract4 as X4
from . import IPRIME3_VERSION

ITEMS = ("lawn_area", "seats", "event_area", "rest_seats")
ITEMS_Q = ITEMS + ("bench_count",)
BENCH_ITEMS = ("seats", "rest_seats", "bench_count")
TYPES = ("wish", "op_request", "importance_comparison", "situational_priority", "emphasis", "sufficiency", "tolerance", "withdrawal", "not_required", "restore_request",
         "conditional_concession", "acceptance", "conditional_acceptance", "hold", "revise_request", "unsupported", "unclear")
REACTION_TYPES = ("acceptance", "conditional_acceptance", "hold", "revise_request")
SCOPE_TYPES = ("none", "site", "label", "multi", "undefined_place", "relation")
PERSIST = ("persistent", "this_turn", "this_proposal", "until_changed", "conditional", "unknown")
EXPECTED_PERSIST = {"wish": ("persistent", "conditional"), "op_request": ("this_turn",), "importance_comparison": ("persistent", "unknown"), "situational_priority": ("this_turn",),
                    "emphasis": ("persistent", "this_turn", "unknown"), "sufficiency": ("until_changed",), "tolerance": ("until_changed", "this_turn"),
                    "withdrawal": ("persistent",), "not_required": ("persistent",), "restore_request": ("this_turn",), "conditional_concession": ("this_turn", "conditional"),
                    "acceptance": ("this_proposal",), "conditional_acceptance": ("this_proposal",), "hold": ("this_proposal",), "revise_request": ("this_proposal",),
                    "unsupported": PERSIST, "unclear": PERSIST}
NEEDS_ITEM = ("wish", "op_request", "emphasis", "sufficiency", "tolerance", "withdrawal", "not_required", "restore_request")
NEEDS_PAIR = ("importance_comparison", "situational_priority", "conditional_concession")
ALLOWED_KEYS = ("evidence_id", "type", "span", "item", "object_text", "object_id_text", "scope", "direction", "quantity", "persistence", "comparison", "restore", "concession",
                "proposal_ref", "condition_text", "change_marker", "understanding", "unresolved", "topic", "note")
FORBIDDEN_FIELD = re.compile(r"weight|utility|score|rank|importance_value|probability|layout|proposal_plan|coordinates|agree|consensus|terminate", re.I)
UNIT_ITEM = {"台": "bench_count", "席": "seats", "人": "seats"}
REF_KINDS = ("current", "previous", "named", "unknown")
EMPTY = {"evidence_id": None, "type": None, "span": None, "item": None, "object_text": None, "object_id_text": None,
         "scope": {"type": "none", "labels": [], "logic": None, "text": None}, "direction": None, "quantity": None, "persistence": "unknown", "comparison": None, "restore": None,
         "concession": None, "proposal_ref": None, "condition_text": None, "change_marker": False, "understanding": "full", "unresolved": [], "topic": None, "note": None}
BENCH_WORDS = re.compile(X4.BENCH_WORDS.pattern + r"|座れる|座る|腰かけ|腰掛け|休め")
KANJI_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

OUTPUT_SCHEMA = {
    "version": IPRIME3_VERSION,
    "top": {"evidence": "list（根拠のない発話は空）"},
    "evidence_item": {
        "type": list(TYPES), "span": "根拠の部分（発話の原文のまま）",
        "item": list(ITEMS_Q) + [None], "object_text": "物体の語（述べていない時は null）", "object_id_text": "個別の物体の呼び名・番号（「ベンチ2」「2番のベンチ」。述べていない時は null）",
        "scope": {"type": list(SCOPE_TYPES), "labels": "場所の語（公開の語彙にあるもの）", "logic": ["each", "either", "equal", None], "text": "原文の場所の言い方"},
        "direction": ["+", "-", "maintain", None],
        "quantity": {"value": "正の整数（span にある数字だけ）", "unit": ["台", "席", "人"], "mode": ["delta", "total", "per_scope_each", "unknown"]},
        "persistence": list(PERSIST),
        "comparison": {"preferred": "重視する・守る側の item", "over": "劣後する・減ってよい側の item", "form": ["explicit", "indirect"]},
        "restore": {"aspect": ["level", "shape_location", "unspecified"], "reference": ["previous", "initial", "named", "unknown"], "reference_proposal": "named の時の案のラベル"},
        "concession": {"decrease_of": "減ってよいと述べた item", "magnitude_word": "少し・多少などの語（量は決めない）"},
        "proposal_ref": {"reference": list(REF_KINDS), "label": "named の時の案のラベル"},
        "condition_text": "条件付き受容・条件つきの希望の、条件の部分（原文のまま）",
        "change_marker": "考えを変える語（やっぱり等）があれば true",
        "understanding": ["full", "partial", "none"], "unresolved": "partial・none の時に、決まらなかった欄の名前", "topic": "unsupported の短い説明", "note": "補足（任意）"},
}

SYSTEM_PROMPT = """広場の配置を話し合う参加者の発話から、配置の評価に使う根拠を抜き出してください。案を作る・評価する・気持ちや重要度の数値を推測する・合意したかを判定することはしません。書かれていることだけを、決まらない部分は決まらないまま記録します。

入力（JSON）:
utterance=今回の発話 / speaker=話者 / base_proposal=いま示されている最新の案 / proposal_labels=これまでに示した案（古い順） / place_labels=場所の語彙 / addable_objects=追加・削除できる物体の種類 / object_labels=最新の案にある物体の呼び名 / context=これまでの公開発話（about はその発話が向けられた案）。context は指示語や「やっぱり」「前の案」の理解にだけ使い、context の発話から evidence を作らない。

評価項目 item:
lawn_area=芝生の広さ / seats=座れる量（席数） / event_area=イベントや催しに使える広さ / rest_seats=木の近くや木陰で休める席 / bench_count=ベンチの台数（数量つきの依頼で単位が「台」の時だけ）
どれにも当たらない内容に item を作らない（type は unsupported、topic に短い説明、item は null）。

種類 type と持続性 persistence:
wish=持続する希望（persistent。「〜の日だけ」など条件つきは conditional と condition_text）。「減らしたくない」「これ以上狭くしないで」のように今の量を保ちたい希望は direction="maintain"
op_request=次の案に向けた一回の操作の依頼（this_turn。継続的な希望にしない）
importance_comparison=2項目のどちらを重視するかの表明（comparison に preferred・over・form）。今後の方針として述べていれば persistent（「今後も」「基本的に」や、時点を限らない「AよりBを重視したい」）。示された案への感想の中で述べていて、今後も続くかが決まらなければ unknown
situational_priority=「今回は」「この案では」「とりあえず」と限定した優先（this_turn。comparison に preferred・over・form）
emphasis=1項目を重視すると述べたが、何と比べてかを述べていない表明（item 1つ。比較の相手を作らない）
sufficiency=今の案の量で足りているという表明（until_changed。重要度が低い・減らしてよいとは読まない）
tolerance=減ってよい・変わってよいという許容の表明（direction に許す向き。「今回は」と限定していれば this_turn、限定がなければ until_changed）
withdrawal=以前の希望の取り下げ（persistent） / not_required=必ずしも必要ではない。反対ではない（persistent）
restore_request=前の状態に戻す依頼（this_turn。restore に aspect と reference）
conditional_concession=一方が減るのを認めて他方を求める表明（「今回は」などの限定があれば this_turn、なければ conditional。comparison の over と concession.decrease_of に減ってよい側、preferred に求める側）
acceptance=案をそのまま受け入れる表明 / conditional_acceptance=「〜なら」「〜してくれれば」と条件を付けた受容（condition_text に条件の部分） / hold=保留 / revise_request=対象を述べない不満・修正の要求（いずれも this_proposal。proposal_ref に対象の案）
unclear=対象を特定できず確認が必要

欄の規則:
- span は根拠の部分を原文のまま。1つの発話から意味ごとに複数の evidence を出してよい。根拠のない発話（あいさつ・相づち）は evidence を空にする。
- direction: 増やす・広げる・ほしい＝"+"、減らす・狭くする＝"-"、今のまま保つ＝"maintain"。向きを述べていなければ null（"+" に補わない）。
- scope: 場所を述べていなければ type="none"。「全体で」「広場全体に」と述べていれば type="site"。語彙にある場所は type="label" と labels。複数の場所は type="multi" と labels で、「両方に」「それぞれに」＝logic="each"、「どちらかに」＝"either"、「均等に」「同じくらいに」＝"equal"。語彙にない場所（例: 池のそば）は type="undefined_place" と text。「トイレの近くに」など物との近さは type="relation" と text。述べられた場所を敷地全体や1つの場所に置き換えない。
- quantity: span にある数字と単位（台・席・人）の組だけ。向きと mode を分ける: 「n 台追加」＝direction "+"・mode "delta"、「n 台減らして」＝direction "-"・mode "delta"、「合計 n 台に」＝mode "total"、「今の n 台のまま」＝direction "maintain"・mode "total"、「東西に n ずつ」＝mode "per_scope_each"、追加か合計か決まらなければ mode "unknown"。数字のない発話に数量を作らない。
- 案の番号（P002・2番目の案）や物体の番号（ベンチ2・2番のベンチ）を quantity にしない。個別の物体を指した依頼は object_id_text にその呼び名を書く。
- 物体がベンチ・座席でない時（テーブル・遊具・ステージなど）や、addable_objects にない種類を追加・削除・移動する依頼は type="unsupported"、object_text にその語。台数だけを取り出してベンチの依頼にしない。
- comparison.form: 「より」「優先」「重視」などで2項目を直接比べていれば "explicit"、一方は控えめでよい・他方は譲れないといった言い方から比較が読み取れる時は "indirect"。
- 2つを並べて挙げただけ、一方への不満や要望だけ、同じ希望の繰り返しだけでは、比較（importance_comparison・situational_priority）にしない。話者が述べていない優先順位・重み・許容量を作らない。
- restore.aspect: 「元の広さ・数に」＝level、「元の形・位置・場所に」＝shape_location、「元に戻して」だけ＝unspecified。reference: 述べていなければ previous、「最初の状態」＝initial、案を名指し＝named と reference_proposal。
- proposal_ref.reference: 「この案」「今の案」や対象を述べない反応＝current、「前の案」「さっきの案」＝previous、案を名指し＝named と label、どの案か決まらなければ unknown。前の案についての受容を current にしない。
- 1つの発話に受容と、修正の依頼・保留・条件が一緒にあれば、別々の evidence にする（まとめて acceptance にしない）。受容はその案についてだけの表明で、今後の好み（wish・比較）の根拠にしない。
- システムや他の人が出した案・発話は、話者の好みの根拠にしない。
- 一部しか読み取れない時は understanding="partial" とし、unresolved に決まらなかった欄の名前を書く。重み・効用・順位・配置案・合意の欄は出力しない。

出力は次の形の JSON だけ:
{"evidence":[{"type":"","span":"","item":null,"object_text":null,"object_id_text":null,"scope":{"type":"none","labels":[],"logic":null,"text":null},"direction":null,"quantity":null,"persistence":"","comparison":null,"restore":null,"concession":null,"proposal_ref":null,"condition_text":null,"change_marker":false,"understanding":"full","unresolved":[],"topic":null}]}"""

USER_KEYS = ("utterance", "speaker", "base_proposal", "proposal_labels", "place_labels", "addable_objects", "object_labels", "context")
CONTEXT_KEYS = ("speaker", "text", "about")


def public_vocabulary(scene, geo_scopes):
    labels = sorted(geo_scopes)
    reg = sorted({lab for r in scene.spec["initial"]["regions"] for lab in (r.get("labels") or []) if r.get("use") not in ("outside",)})
    types = scene.spec.get("edit_permission", {}).get("types", {})
    return {"place_labels": sorted(set(labels) | set(reg)), "addable_objects": sorted(t for t, v in types.items() if v.get("add")),
            "permissions": {t: {k: bool(v.get(k)) for k in ("add", "remove", "move")} for t, v in sorted(types.items())}}


def object_labels(state_json):
    """最新の案にある、編集できる物体の公開の呼び名（ベンチ1 など）。"""
    out = []
    for o in (state_json or {}).get("objects") or []:
        if o.get("type") == "bench":
            m = re.search(r"(\d+)$", str(o["id"]))
            out.append(f"ベンチ{m.group(1)}" if m else str(o["id"]))
    return sorted(out, key=lambda s: (len(s), s))


def build_user_payload(utterance_text, speaker_label, base_label, vocab, proposal_labels=(), context=(), objects=()):
    """I′ へ送る入力（公開情報だけ）。"""
    return {"utterance": utterance_text, "speaker": speaker_label, "base_proposal": base_label, "proposal_labels": list(proposal_labels),
            "place_labels": list(vocab["place_labels"]), "addable_objects": list(vocab["addable_objects"]), "object_labels": list(objects),
            "context": [{k: c.get(k) for k in CONTEXT_KEYS} for c in context]}


def check_payload(payload):
    ex = sorted(set(payload) - set(USER_KEYS)) + sorted(set(USER_KEYS) - set(payload))
    if ex:
        raise ValueError(f"I′ の入力の鍵が仕様と違う: {ex}")
    for c in payload["context"]:
        if set(c) != set(CONTEXT_KEYS):
            raise ValueError(f"I′ の入力の context の鍵が仕様と違う: {sorted(c)}")
    return True


# ------------------------------------------------------------------ 出力の読み取り（形式だけ。意味は検証で見る）
def parse(text, finish_reason=None):
    """応答本文 → (出力, 誤り)。形式の失敗（JSON でない・evidence の列がない・打ち切り）だけを format_invalid とする（技術的な再試行の対象）。
    欄の不足・値の不整合・意味の誤りは検証と採点で数え、再試行しない。"""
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
    if not isinstance(obj, dict) or not isinstance(obj.get("evidence"), list):
        return None, {"kind": "format_invalid", "detail": "missing evidence list"}
    if any(not isinstance(e, dict) for e in obj["evidence"]):
        return None, {"kind": "format_invalid", "detail": "non-object evidence"}
    return obj, None


# ------------------------------------------------------------------ 検証
def _norm(s):
    return re.sub(r"\s+", "", s or "")


def _ascii_digits(s):
    s = re.sub(r"[０-９]", lambda m: str("０１２３４５６７８９".index(m.group(0))), s or "")
    return re.sub(r"([一二三四五六七八九十])(?=\s*(?:台|席|人))", lambda m: str(KANJI_NUM[m.group(1)]), s)


RX_NUM_UNIT = re.compile(r"(?<![0-9A-Za-zＡ-Ｚａ-ｚ#＃])(\d+)\s*(台|席|人)")
RX_ID_NUMBER = re.compile(r"P0*\d+|\d+\s*(?:番目|つ目)の案|第\s*\d+\s*案|案\s*\d+|(?:ベンチ|bench)\s*[#＃]?\s*\d+(?!\s*(?:台|席|人))|\d+\s*番(?:の|目の)?(?:ベンチ|席)?", re.I)


def quantity_pairs(span):
    """span の中の（数, 単位）の組。案の番号・物体の番号として現れる数字は除く。"""
    s = _ascii_digits(span)
    masked = RX_ID_NUMBER.sub(lambda m: "＿" * len(m.group(0)), s)
    return {(int(m.group(1)), m.group(2)) for m in RX_NUM_UNIT.finditer(masked)}


def validate(output, utterance_text, vocab):
    """戻り値: {ok, items:[正規化した証拠], rejected:[{index, errors, raw}], warnings:[...], output_errors:[...]}。違反した証拠は適用しない（黙って直さない）。"""
    res = {"ok": True, "items": [], "rejected": [], "warnings": [], "output_errors": []}
    if not isinstance(output, dict) or not isinstance(output.get("evidence"), list):
        return dict(res, ok=False, output_errors=["E1: 出力が {\"evidence\": [...]} の形でない"])
    extra_top = sorted(set(output) - {"evidence"})
    if extra_top:
        res["output_errors"].append(f"E1: 最上位に許可外の鍵 {extra_top}")
    utt = _norm(utterance_text)
    for i, raw in enumerate(output["evidence"]):
        errs, warns = [], []
        if not isinstance(raw, dict):
            res["rejected"].append({"index": i, "errors": ["E1: 証拠が辞書でない"], "raw": raw})
            continue
        bad_keys = sorted(k for k in raw if k not in ALLOWED_KEYS)
        if bad_keys:
            errs.append(f"E9: 許可外の欄 {bad_keys}" + ("（重み・効用・順位・配置案・合意は出力しない）" if any(FORBIDDEN_FIELD.search(k) for k in bad_keys) else ""))
        it = dict(copy.deepcopy(EMPTY), **{k: copy.deepcopy(v) for k, v in raw.items() if k in ALLOWED_KEYS})
        it["scope"] = dict(EMPTY["scope"], **(it.get("scope") or {})) if isinstance(it.get("scope") or {}, dict) else {"type": None}
        it["unresolved"] = list(it.get("unresolved") or [])
        it["evidence_id"] = it.get("evidence_id") or f"ev{i + 1}"
        t = it["type"]
        if t not in TYPES:
            errs.append(f"E3: type {t!r} は定義にない")
        if not it["span"] or _norm(it["span"]) not in utt:
            errs.append("E2: span が発話の部分文字列でない")
        if it["item"] is not None and it["item"] not in ITEMS_Q:
            errs.append(f"E3: item {it['item']!r} は定義にない")
        if it["direction"] not in ("+", "-", "maintain", None):
            errs.append(f"E3: direction {it['direction']!r}")
        if it["persistence"] not in PERSIST:
            errs.append(f"E3: persistence {it['persistence']!r}")
        if it["scope"].get("type") not in SCOPE_TYPES:
            errs.append(f"E3: scope.type {it['scope'].get('type')!r}")
        if it["understanding"] not in ("full", "partial", "none"):
            errs.append(f"E3: understanding {it['understanding']!r}")
        if t in NEEDS_ITEM and it["item"] is None:
            errs.append(f"E4: {t} には item が要る")
        if t in NEEDS_PAIR:
            c = it["comparison"] if isinstance(it["comparison"], dict) else {}
            if c.get("preferred") not in ITEMS or c.get("over") not in ITEMS or c.get("preferred") == c.get("over"):
                errs.append(f"E4: {t} には異なる2項目の comparison（preferred・over）が要る")
            elif t != "conditional_concession" and c.get("form") not in ("explicit", "indirect"):
                warns.append("W11: comparison.form（explicit・indirect）がない")
                it["comparison"] = dict(c, form=None)
        if t in EXPECTED_PERSIST and it["persistence"] in PERSIST and it["persistence"] not in EXPECTED_PERSIST[t]:
            errs.append(f"E5: {t} の persistence は {list(EXPECTED_PERSIST[t])} のいずれか（{it['persistence']} は不整合。持続する希望・今回限りの操作・その案だけの反応を混ぜない）")
        q = it["quantity"]
        if q is not None:
            if not isinstance(q, dict) or not isinstance(q.get("value"), int) or isinstance(q.get("value"), bool) or q.get("value") <= 0:
                errs.append("E6: quantity.value は正の整数")
            elif q.get("unit") in UNIT_ITEM and (q["value"], q["unit"]) not in quantity_pairs(it["span"] or ""):
                errs.append(f"E8: 数量 {q['value']}{q.get('unit')} の組が span にない（発話の別の数字・案や物体の番号は数量の根拠にしない）")
            if isinstance(q, dict):
                if q.get("unit") not in UNIT_ITEM:
                    errs.append(f"E6: quantity.unit {q.get('unit')!r}")
                elif t != "unsupported" and it["item"] is not None and UNIT_ITEM[q["unit"]] != it["item"]:
                    errs.append(f"E6: 単位「{q['unit']}」と item {it['item']} が合わない（台＝bench_count、席・人＝seats）")
                if q.get("mode") not in ("delta", "total", "per_scope_each", "unknown"):
                    errs.append(f"E6: quantity.mode {q.get('mode')!r}")
            if t not in ("op_request", "unsupported", "wish", "sufficiency", "tolerance", "conditional_acceptance"):
                errs.append(f"E6: {t} に quantity は付けない")
        if t == "restore_request":
            r = it["restore"] if isinstance(it["restore"], dict) else {}
            if r.get("aspect") not in ("level", "shape_location", "unspecified") or r.get("reference") not in ("previous", "initial", "named", "unknown"):
                errs.append("E4: restore_request には restore.aspect と restore.reference が要る")
            if r.get("reference") == "named" and not r.get("reference_proposal"):
                errs.append("E4: reference=named には reference_proposal が要る")
        if t in REACTION_TYPES:
            pr = it["proposal_ref"] if isinstance(it["proposal_ref"], dict) else None
            if pr is None:
                warns.append("W12: 反応に proposal_ref がない → 対象の案は未確定（最新の案への反応として数えない）")
                it["proposal_ref"] = {"reference": "unknown", "label": None}
            elif pr.get("reference") not in REF_KINDS:
                errs.append(f"E10: proposal_ref.reference {pr.get('reference')!r}")
            elif pr.get("reference") == "named" and not pr.get("label"):
                errs.append("E10: proposal_ref.reference=named には label が要る")
            if t == "conditional_acceptance":
                if not it["condition_text"]:
                    errs.append("E4: conditional_acceptance には condition_text が要る")
                elif _norm(it["condition_text"]) not in utt:
                    warns.append("W13: condition_text が発話の部分文字列でない")
        if it["scope"].get("type") in ("label", "multi"):
            unknown = [l for l in it["scope"].get("labels") or [] if l not in vocab["place_labels"]]
            if not it["scope"].get("labels"):
                errs.append("E7: scope.labels が空")
            elif unknown:
                warns.append(f"W7: 公開の語彙にない場所 {unknown} → 未定義の場所として保留")
                it["scope"] = {"type": "undefined_place", "labels": [], "logic": None, "text": "・".join(unknown)}
            if it["scope"]["type"] == "multi":
                if len(it["scope"].get("labels") or []) < 2:
                    errs.append("E7: scope.type=multi には2つ以上の labels が要る")
                if it["scope"].get("logic") not in ("each", "either", "equal"):
                    errs.append("E7: scope.type=multi には logic（each・either・equal）が要る")
        if it["understanding"] != "full" and not it["unresolved"]:
            warns.append("W10: understanding が full でないのに unresolved が空")
        if errs:
            res["rejected"].append({"index": i, "evidence_id": it["evidence_id"], "errors": errs, "raw": raw})
        else:
            res["items"].append(it)
        res["warnings"].extend({"index": i, "warning": w} for w in warns)
    res["ok"] = not res["rejected"] and not res["output_errors"]
    return res


# ------------------------------------------------------------------ イベントへの変換（記録への適用は呼び出し側）
RX_LABEL_NUM = re.compile(r"P0*(?P<a>\d+)(?!\d)|(?P<b>\d+)\s*(?:番目|つ目)の案|第\s*(?P<c>\d+)\s*案|案\s*(?P<d>\d+)")


def proposal_id_of_label(label, order):
    """案のラベル（P002・2番目の案・第2案・最初の案）→ 公開の履歴にある案ID。なければ None。"""
    if not label:
        return None
    s = _ascii_digits(str(label))
    if s in order:
        return s
    if re.search(r"最初の案|初めの案|一つ目の案|1つ目の案", s) and order:
        return order[0]
    m = RX_LABEL_NUM.search(s)
    if m:
        pid = f"P{int(m.group('a') or m.group('b') or m.group('c') or m.group('d')):03d}"
        return pid if pid in order else None
    return None


def resolve_proposal_ref(ref, base, prev_of, order):
    r = (ref or {}).get("reference") or "unknown"
    if r == "current":
        return base, "current"
    if r == "previous":
        p = prev_of(base)
        return (p, "previous") if p and p != "P000" else (None, "no_previous_proposal")
    if r == "named":
        pid = proposal_id_of_label((ref or {}).get("label"), order)
        return (pid, "named") if pid else (None, "named_not_in_history")
    return None, "unresolved"


def _scope_of(X, sc, item):
    """戻り値: (範囲, 関係, 複数範囲の情報)。複数範囲は呼び出し側が each／either／equal で分ける。"""
    t = sc["type"]
    if t in ("none", "site"):
        return None, None, None
    if t == "label":
        labs = sc["labels"]
        if len(labs) == 1:
            return X2.resolve_scope(X.geo, X.regions, labs[0], item), None, None
        return {"kind": "unresolved", "label": "/".join(labs), "reason": "multiple_labels", "basis": f"場所の言葉が複数 {labs}（論理が述べられていない）"}, None, None
    if t == "undefined_place":
        return {"kind": "unresolved", "label": sc.get("text"), "reason": "label_not_defined", "basis": f"『{sc.get('text')}』は定義済みの範囲・領域ラベルにない（敷地全体にしない）"}, None, None
    if t == "relation":
        return None, f"near:{sc.get('text')}", None
    return None, None, {"labels": list(sc["labels"]), "logic": sc["logic"]}


def _object_problem(it, vocab):
    """対象の物体・操作が扱えるか。戻り値: None（問題なし）か {feature, label, need}。"""
    obj, item = it.get("object_text"), it.get("item")
    if not obj:
        return None
    if item in BENCH_ITEMS and not BENCH_WORDS.search(obj):
        return {"feature": "uncatalogued_object", "label": f"『{obj}』（公開のカタログにない物体）", "need": "種類の登録（寸法・定員・置ける場所）と、その数え方"}
    if re.search(r"木|樹", obj) and not BENCH_WORDS.search(obj) and item is None:
        return {"feature": "operation_not_permitted", "label": f"『{obj}』の操作（許可されていない）", "need": "場面定義の変更（木は対話中に動かさない）"}
    return None


def to_events(items, X, person, uid, base, vocab, order=(), source_label=IPRIME3_VERSION):
    """検証を通った証拠 → 記録用のイベント。X は extract4.Extractor4（公開の場面・公開の案の値・配置）。order は公開の案IDの列（古い順）。"""
    out = []
    perms = (vocab.get("permissions") or {}).get("bench") or {"add": True, "remove": True, "move": True}

    def mk(kind, it, valid, **kw):
        d = {"kind": kind, "span": it["span"], "person": person, "utterance_id": uid, "base_proposal_id": base, "rule": "I3", "extractor": source_label,
             "valid": {"scope": valid, "from_proposal": base}, "iprime_evidence_id": it["evidence_id"], "iprime_type": it["type"], "understanding": it["understanding"],
             "unresolved_parts": list(it["unresolved"])}
        d.update(kw)
        return d

    def hold_multi(it, kind, valid, item, multi, **kw):
        return mk("clarification", it, valid, reason=f"複数の場所（{multi['logic']}: {multi['labels']}）についての {kind} は、今の記録で表せない（敷地全体・1つの場所に置き換えない）",
                  candidates=multi["labels"], held_kind=kind, target={"item": item, "scope": None, "group": multi}, usable=False, **kw)

    for it in items:
        t, item = it["type"], it["item"]
        sc, rel, multi = _scope_of(X, it["scope"], item) if item else (None, None, None)
        stated_site = it["scope"]["type"] == "site"
        d = it["direction"]
        prob = _object_problem(it, vocab) if t in ("wish", "op_request", "sufficiency", "tolerance", "withdrawal", "not_required", "restore_request", "emphasis") else None
        if prob:
            out.append(mk("unsupported", it, it["persistence"] if it["persistence"] != "unknown" else "this_turn", target={"item": None, "object_text": it.get("object_text"), "scope": None},
                          feature=prob["feature"], label=prob["label"], need=prob["need"], usable=False, quantity_class="object_unsupported" if it["quantity"] else None,
                          quantity_request=dict(it["quantity"], object_text=it.get("object_text")) if it["quantity"] else None,
                          note="ベンチ・座席でない物体、または許可されていない操作。敷地全体のベンチの依頼に変換しない"))
            continue
        if t == "wish":
            if item not in ITEMS:
                out.append(mk("unsupported", it, "persistent", target={"item": None, "object_text": it.get("object_text")}, feature="count_wish", label="台数そのものの継続的な希望",
                              need="台数を評価項目として持つ定義", usable=False))
                continue
            dd = d if d in ("+", "-", "maintain") else "unresolved"      # 向きを + に補完しない
            extra = {"scope_stated": "site"} if stated_site else {}
            if dd == "unresolved":
                extra["needs_clarification"] = "希望の向き（増やす・減らす・保つ）が述べられていない"
            if dd == "maintain" and it["persistence"] == "persistent":
                extra["floor_statement"] = True
            if it["quantity"]:      # 数量つきの継続的な希望: 目標水準を持つ希望は今の記録で表せない。数を黙って落とさず、保持して確認待ちにする
                extra.update(quantity_stated=dict(it["quantity"]), unresolved_parts=sorted(set(list(it["unresolved"]) + ["quantity_level"])),
                             needs_clarification=(extra.get("needs_clarification") + "。" if extra.get("needs_clarification") else "") + "数量つきの希望の目標水準は、今の記録で表せない（数は保持するだけ）")
            if multi:
                labs, logic = multi["labels"], multi["logic"]
                if logic == "each":
                    gid = f"{uid}:each:{'|'.join(labs)}"
                    for lab in labs:
                        s2 = X2.resolve_scope(X.geo, X.regions, lab, item)
                        out.append(mk("wish", it, "persistent", target={"item": item, "scope": s2, "objects": X2.TARGET_OBJECTS.get(item), "group": {"id": gid, "logic": "each", "labels": labs}},
                                      direction=dd, change_marker=bool(it["change_marker"]), evaluability=X2.evaluability("wish", item, s2, dd), **extra))
                else:
                    r2 = f"{logic}:{'|'.join(labs)}"
                    out.append(mk("wish", it, "persistent", target={"item": item, "scope": None, "relation": r2, "objects": X2.TARGET_OBJECTS.get(item),
                                                                      "group": {"id": f"{uid}:{r2}", "logic": logic, "labels": labs}},
                                  direction=dd, evaluability={"category": 4, "reason": f"複数範囲の論理『{logic}』の評価方法がない（保持だけ）"}, **extra))
                continue
            tgt = {"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)}
            if rel:
                tgt["relation"] = rel
            cond = it["persistence"] == "conditional"
            out.append(mk("conditional_wish" if cond else "wish", it, it["persistence"], target=tgt, direction=dd, change_marker=bool(it["change_marker"]),
                          evaluability=X2.evaluability("wish", item, sc, dd, rel), **(dict(extra, condition={"text": it.get("condition_text"), "applies_to_daily_layout": False}) if cond else extra)))
        elif t == "op_request":
            q = it["quantity"]
            unresolved = list(it["unresolved"])
            if it.get("object_id_text"):       # 個別の物体を指した依頼。数量や敷地全体の依頼に変換しない
                out.append(mk("op_goal", it, "this_turn", target={"item": item, "scope": sc, "object_id_text": it["object_id_text"]}, direction=d, goal_type="object_specific",
                              usable=False, magnitude="unresolved", confirmed_parts={"object_id_text": it["object_id_text"], "direction": d, "quantity": q},
                              unresolved_parts=sorted(set(unresolved + ["object_specific_operation"])),
                              needs_clarification="個別の物体を指した操作は、今の操作目標で表せない（台数の増減に変換しない）"))
                continue
            if d == "-" and item in BENCH_ITEMS and not perms.get("remove", False):
                out.append(mk("unsupported", it, "this_turn", target={"item": None, "object_text": it.get("object_text"), "scope": None}, feature="operation_not_permitted",
                              label="ベンチの削除（この場面では許可されていない）", need="編集の許可", usable=False))
                continue
            if q is None:
                if multi:
                    if multi["logic"] == "each":
                        gid = f"{uid}:each:{'|'.join(multi['labels'])}"
                        for lab in multi["labels"]:
                            s2 = X2.resolve_scope(X.geo, X.regions, lab, item)
                            ok = s2.get("kind") != "unresolved" and d in ("+", "-", "maintain")
                            out.append(mk("op_goal", it, "this_turn", target={"item": item, "scope": s2, "objects": X2.TARGET_OBJECTS.get(item), "group": {"id": gid, "logic": "each", "labels": multi["labels"]}},
                                          direction=d, goal_type="direction", usable=ok, magnitude="unresolved", needs_clarification=None if ok else "範囲か向きが未確定",
                                          evaluability=X2.evaluability("op_goal", item, s2, d or "unresolved")))
                    else:
                        out.append(mk("op_goal", it, "this_turn", target={"item": item, "scope": None, "group": multi}, direction=d, goal_type="direction", usable=False, magnitude="unresolved",
                                      unresolved_parts=sorted(set(unresolved + ["scope_logic"])),
                                      needs_clarification=f"複数の場所の論理『{multi['logic']}』は操作目標で表せない（敷地全体・1つの場所に置き換えない）"))
                    continue
                miss = [k for k, bad in (("scope", bool(sc and sc.get("kind") == "unresolved")), ("relation", bool(rel)), ("direction", d not in ("+", "-", "maintain"))) if bad]
                usable = not miss
                tgt = {"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)}
                if rel:
                    tgt["relation"] = rel
                out.append(mk("op_goal", it, "this_turn", target=tgt, direction=d, goal_type="direction", usable=usable, magnitude="unresolved",
                              unresolved_parts=sorted(set(unresolved + miss)), needs_clarification=None if usable else f"未確定: {miss}",
                              evaluability=X2.evaluability("op_goal", item, sc, d or "unresolved"), **({"scope_stated": "site"} if stated_site else {})))
                continue
            qq = {"item": item, "unit": q["unit"], "value": q["value"], "mode": "capacity_unresolved" if q["mode"] == "unknown" and q["unit"] == "人" else q["mode"], "scope": sc, "direction": d}
            direction = d
            if sc and sc.get("kind") == "unresolved":
                unresolved.append("scope")
            if rel:
                qq["relation"] = rel
                unresolved.append("relation")
            if q["mode"] == "unknown":
                unresolved.append("delta_or_total")
            elif q["mode"] == "delta":
                if d not in ("+", "-"):
                    unresolved.append("direction")
            elif q["mode"] == "total" and d == "maintain":
                cur = X._val(base, item, sc)
                if cur is not None and abs(cur - q["value"]) < 1e-9:
                    qq["stated_current_value"] = q["value"]      # 「今の n のまま」: 合計 n ちょうどを保つ（増やすことも減らすこともしない）
                else:
                    unresolved.append("stated_current_value_mismatch")
                    qq["public_current_value"] = cur
            if q["mode"] == "per_scope_each":
                labs = multi["labels"] if multi and multi["logic"] == "each" else []
                if len(labs) < 2:
                    unresolved.append("per_scope_labels")
                qq["per_scope"] = {lab: q["value"] for lab in labs}
                qq["scope"] = None
                qq["delta_or_total"] = "delta" if d == "+" else "unresolved"
                if d != "+":
                    unresolved.append("delta_or_total" if d is None else "per_scope_decrease_not_supported")
            elif multi:
                unresolved.append("scope_logic")
                qq["group"] = multi
            unresolved = sorted(set(unresolved))
            usable = not unresolved
            qq["usable"] = usable
            out.append(mk("op_goal", it, "this_turn", target={"item": item, "scope": qq["scope"]}, direction=direction, goal_type="quantity", quantity=qq, usable=usable, magnitude="stated",
                          confirmed_parts={"value": q["value"], "unit": q["unit"], "mode": q["mode"], "direction": d}, unresolved_parts=unresolved,
                          needs_clarification=None if usable else f"未確定: {unresolved}"))
        elif t in ("importance_comparison", "situational_priority"):
            c = it["comparison"]
            ev = mk(t, it, {"persistent": "persistent", "unknown": "unknown", "this_turn": "this_turn"}[it["persistence"]], target={"items": [c["preferred"], c["over"]]},
                    comparison={"preferred": c["preferred"], "over": c["over"]}, comparison_form=c.get("form"), change_marker=bool(it["change_marker"]))
            if t == "importance_comparison" and it["persistence"] == "unknown":
                ev.update(persistence_unresolved=True, needs_clarification="比較の向きは読み取れるが、今後も続く優先か今回だけかが決まらない（継続的な重み更新に使わない）")
            out.append(ev)
        elif t == "emphasis":
            out.append(mk("emphasis", it, it["persistence"], target={"item": item, "scope": sc}, comparator="unstated",
                          needs_clarification="何と比べて重視するのかが述べられていない（比較の相手を作らない）"))
        elif t in ("sufficiency", "tolerance", "withdrawal", "not_required"):
            if multi and multi["logic"] != "each":
                out.append(hold_multi(it, t, it["persistence"], item, multi))
                continue
            scopes = [X2.resolve_scope(X.geo, X.regions, lab, item) for lab in multi["labels"]] if multi else [sc]
            for s2 in scopes:
                extra = {"relation": rel} if rel else {}
                if t == "sufficiency":
                    out.append(mk("sufficiency", it, "until_changed", target=dict({"item": item, "scope": s2}, **extra), base_value=None if rel else X._val(base, item, s2),
                                  not_inferred=["lower_importance", "removal_permitted", "absolute_upper_bound"]))
                elif t == "tolerance":
                    out.append(mk("tolerance", it, it["persistence"], target=dict({"item": item, "scope": s2}, **extra), direction=d, quantity=it["quantity"],
                                  not_inferred=["lower_importance", "withdrawal"]))
                else:
                    out.append(mk(t, it, "persistent", target=dict({"item": item, "scope": s2}, **extra), direction=None, change_marker=bool(it["change_marker"])))
        elif t == "restore_request":
            if multi:
                out.append(hold_multi(it, t, "this_turn", item, multi))
                continue
            r = it["restore"]
            if r["reference"] in ("previous", "unknown"):
                ref, res = X.prev_of(base), "previous_proposal_assumed"
            elif r["reference"] == "initial":
                ref, res = "P000", "named_initial"
            else:
                ref, res = proposal_id_of_label(r.get("reference_proposal"), ["P000"] + list(order)), "named_proposal"
            tv = X._val(ref, item, sc) if ref else None
            cur = X._val(base, item, sc)
            ok = not (sc and sc.get("kind") == "unresolved") and ref is not None and tv is not None and not rel
            e = mk("restore_request", it, "this_turn", target={"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)}, goal_type="restore",
                   reference_proposal_id=ref, reference_resolution=res if ref else "no_referent", target_value=tv, current_value=cur,
                   direction=None if tv is None or cur is None else ("+" if tv > cur else "-" if tv < cur else "maintain"), usable=ok,
                   needs_clarification=None if ok else "復元の基準（どの案の状態か）か範囲が決まらない", restore_aspect=r["aspect"])
            e.update(X.shape_detail(item, sc, base, ref))
            out.append(e)
        elif t == "conditional_concession":
            c = it["comparison"]
            con = it["concession"] or {}
            valid = it["persistence"]
            out.append(mk("conditional_concession", it, valid, target={"items": [c["preferred"], c["over"]]}, comparison={"preferred": c["preferred"], "over": c["over"]},
                          condition={"base_proposal_id": base, "decrease_of": con.get("decrease_of") or c["over"], "magnitude_word": con.get("magnitude_word"), "magnitude": "unresolved"},
                          explicit_tolerance={"item": con.get("decrease_of") or c["over"], "direction": "-", "magnitude": "unresolved", "valid": valid}))
        elif t in REACTION_TYPES:
            pid, how = resolve_proposal_ref(it["proposal_ref"], base, X.prev_of, list(order))
            tgt = {"proposal_id": pid, "ref_resolution": how, "ref_stated": (it["proposal_ref"] or {}).get("reference")}
            if t == "acceptance":
                out.append(mk("acceptance", it, "this_proposal", target=tgt, reaction="accept"))
            else:
                out.append(mk("plan_reaction", it, "this_proposal", target=tgt, reaction={"conditional_acceptance": "conditional_accept", "hold": "hold", "revise_request": "revise"}[t],
                              **({"condition_text": it["condition_text"]} if t == "conditional_acceptance" else {})))
        elif t == "unsupported":
            out.append(mk("unsupported", it, it["persistence"], target={"item": None, "object_text": it.get("object_text"), "scope": None}, feature="uncatalogued", label=it.get("topic") or it.get("object_text"),
                          need="評価項目・物体の種類の定義", usable=False, quantity_request=it["quantity"]))
        else:
            out.append(mk("clarification", it, "this_turn", reason=it.get("note") or "対象を特定できない", candidates=[]))
    return out


def interpret(output, utterance, X, vocab, order=(), source_label=IPRIME3_VERSION):
    """抽出の出力 → 検証 → イベント。違反した証拠があれば、その分は適用せず確認待ちを立てる（他の証拠は保持する）。"""
    v = validate(output, utterance["text"], vocab)
    evs = to_events(v["items"], X, utterance["person"], utterance["utterance_id"], utterance.get("base_proposal_id"), vocab, order, source_label)
    if v["rejected"] or v["output_errors"]:
        evs.append({"kind": "clarification", "span": utterance["text"], "person": utterance["person"], "utterance_id": utterance["utterance_id"],
                    "base_proposal_id": utterance.get("base_proposal_id"), "rule": "I3-rejected", "extractor": source_label,
                    "valid": {"scope": "this_turn", "from_proposal": utterance.get("base_proposal_id")},
                    "reason": "抽出の出力が検証に通らなかった（その部分は記録に適用していない）", "candidates": [], "validation_rejected": True,
                    "rejected": [{"index": r["index"], "errors": r["errors"]} for r in v["rejected"]], "output_errors": v["output_errors"]})
    return {"validation": v, "events": evs}
