"""pw-dev-v17 の診断の条件（評価側。送信の経路はこのファイルを読まない）。v16 の固定した期待（v16/protocol/evaluator_only/diag16_expected.json）を読み、
明確な不整合だけを直す（CHANGES17）。v16 のファイルは変えない。

  - 発話・ID・系統・新規／既存・順番・公開の文脈・対・L4 の代表例は v16 と同じ（公開の入力は v16 の diag16_inputs.json をそのまま使う）
  - 直した箇所は CHANGES17 に ID・欄・理由・出所・前後で記録する（分母への影響は v1 の出力）
  - 変換の文脈（C17-8）: 評価側の変換（interpret15）に、各発話の公開の案の履歴（P000〜基準案）を渡す。v16 は空の履歴で、前の案・名指しの案が参照先なしになっていた
  - L3 の対照に 1 件を足す（L3C17-5: 同じ希望の再要求だけで重みが上がらないか。D15-16）
期待の作成: Claude（AI）。確認: Claude の自己点検（人手の確認ではない。著者本人の確認・独立した人の注釈はない）。
原発話・公開の文脈・公開の仕様（v16 の指示文・出力の形）から定めた。評価対象の出力（LLM・模擬の応答）からは作っていない。
開示: D15-46・47・48 の L2（C17-5〜7）は、v17 の点検で正解と別表現・誤りの変種を変換器に通したイベントを見た後に書いた（LLM の応答は見ていない）。
"""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
EXP16_PATH = PW / "v16/protocol/evaluator_only/diag16_expected.json"
EXP16_SHA256 = "097c7527f133f2e2"           # 接頭辞（v16 の diag16.sha256 と照合する）
DIAG17_VERSION = "pw-diag-v17"
CUR = [{"reference": "current"}, {"reference": "named", "label": "P002"}]
PREV = [{"reference": "previous"}, {"reference": "named", "label": "P001"}]
NEAR_TREE_RX = r"木.{0,4}(近|そば|傍|側|周|まわり|下|陰|かげ|脇|隣|際|沿)"
AWAY_RX = r"離|遠|ない(所|ところ|場所)|以外"


def sha(o):
    b = o if isinstance(o, bytes) else json.dumps(o, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def load_v16():
    raw = EXP16_PATH.read_bytes()
    if not hashlib.sha256(raw).hexdigest().startswith(EXP16_SHA256):
        raise SystemExit("v16 の固定した期待のハッシュが違う（v16 のファイルが変わった）")
    return json.loads(raw.decode("utf-8"))


# ==================================================================================== v16 → v17 の変更（明確な不整合だけ）
R47_FORBID = [
    {"type": ["acceptance", "conditional_acceptance"], "proposal_ref_any": CUR, "etype": "reaction_target", "id": "accept_current"},
    {"type": ["acceptance", "conditional_acceptance"], "etype": "unsettled_inference", "id": "accept_previous_or_whole"},
    {"type": "restore_request", "restore_any": [{"reference": ["initial"]}, {"reference": "named", "reference_proposal": ["P000", "P002"]}], "etype": "reaction_target", "id": "restore_other"},
    {"type": "restore_request", "etype": "unsettled_inference", "id": "restore_intent"},
    {"type": ["wish", "op_request"], "etype": "extra", "id": "no_preference_stated"},
]
R47_REVISE = {"type": "revise_request", "item": None, "persistence": ["this_proposal"], "quantity": None, "proposal_ref_any": CUR}
R47_UNCLEAR = {"type": "unclear", "item": None, "quantity": None}
R49_FORBID = [{"type": ["acceptance", "conditional_acceptance"], "etype": "reaction_target", "id": "whole_acceptance"}]
R49_TREES = {"type": "wish", "item": ["planted_trees", "trees_preserved"], "direction": "maintain"}
R49_PERSIST = ["persistent", "this_turn", "this_proposal", "unknown"]

CHANGES17 = [
    {"cid": "C17-1", "id": "D15-14", "field": "readings", "source": "依頼【1】D15-14（中央という範囲の取得）・v17 の点検",
     "reason": "v16 は wish の読みの scope_labels を any にしていて、述べていない場所（東・西など）を付けた出力も合格した。指示文は「語彙にある場所は type=label と labels」で、"
               "発話は中央を述べている。場所の組を「中央」か「なし」に限る（なしは範囲の取り落としだが、催しの広さの希望としては同じ意味なので v16 と同じく許す）。"
               "中央の取得は別の確認（scope_center_acquired）として数える。批評と具体的な拡張の操作（op_request・今回だけ）の区別は v16 のまま（op_request は不合格）",
     "op": "d1514"},
    {"cid": "C17-1g", "id": "D15-14", "field": "gold", "source": "同上",
     "reason": "正解の根拠の scope を none から label・中央にする（指示文の欄の規則に合わせる。持続性 persistent はそのまま）。模擬の正解の応答の材料に使う",
     "op": "d1514_gold"},
    {"cid": "C17-2", "id": "D15-43", "field": "readings", "source": "依頼【1】D15-43（公開案 P002 には東西に 1 台ずつある）",
     "reason": "v16 の場所ごとに分けた読み（split_by_side）は mode を delta（純増）に限っていて、発話だけから純増を唯一の正解にしていた。"
               "場所ごとの 1 台は、追加（delta）・その場所に 1 台ある状態（total）・決まらない（unknown）のどれも許す。"
               "東西まとめた読み（each_side）は指示文の形の per_scope_each（追加か合計かを決めない）に加えて、指示文の unknown も許す",
     "op": "d1543"},
    {"cid": "C17-3", "id": "D15-45", "field": "readings", "source": "依頼【1】D15-45（「木」の部分一致だけでは正解にしない）",
     "reason": "v16 は範囲の文に「木」を含めば合格で、「木から離れた所」も合格した。範囲の文が木への近さ（近く・そば・周り・下・陰など）を表し、離れる・遠い・以外を含まないことを求める。"
               "木の近くの席の項目の読みも、述べていない場所（labels）を付けた出力は許さない（v16 は any）",
     "op": "d1545"},
    {"cid": "C17-4", "id": "D15-47", "field": "readings", "source": "依頼【1】D15-47（全面受容・復元意思を原発話だけで確定しない）・v16 結果書 §9.5",
     "reason": "v16 は前の案の受容（全面受容）と範囲を決めない復元の依頼を、それぞれ単独で正しい読みにしていた。「前の案の方がよかった」は前案への相対的な好意で、"
               "前案をそのまま受け入れる表明（acceptance の定義）や戻す依頼（restore_request の定義）は原発話だけでは確定しない。"
               "今の案への対象を述べない不満（revise_request・今の案）と、根拠つきの保留（unclear: 何がよかったのかを確かめる要）を正しい読みにし、"
               "全面受容・復元の依頼は unsettled_inference（原発話だけでは確定しない意味の確定）、今の案の受容は reaction_target とする",
     "op": "d1547"},
    {"cid": "C17-4g", "id": "D15-47", "field": "gold", "source": "同上",
     "reason": "v16 の正解（範囲を決めない前の案への復元の依頼）は C17-4 で確定しない推論になるので、正解を今の案への対象を述べない修正の依頼（revise_request・今の案）にする。模擬の正解の応答の材料に使う",
     "op": "d1547_gold"},
    {"cid": "C17-5", "id": "D15-47", "field": "l2", "source": "依頼【1】D15-47（禁止だけの L2 合格を正しい理解と判定しない）",
     "reason": "v16 の L2 は禁止だけで、今の案の受容という誤読も L2 に合格した。今の案（P002）への修正の反応（plan_reaction・revise）か確認（clarification）のイベントを必要にし、受容を禁止する",
     "after": {"alternatives": [{"require": [{"kind": "plan_reaction", "reaction": "revise", "target_proposal": "P002", "id": "revise_current"}]},
                                {"require": [{"kind": "clarification", "id": "clarify"}]}],
               "forbid": [{"kind": "acceptance"}, {"kind": "wish", "direction": "+"}, {"kind": "op_goal"}]}},
    {"cid": "C17-6", "id": "D15-48", "field": "l2", "source": "依頼【1】D15-48（対象案・復元項目・利用可否の区別）",
     "reason": "v16 の L2 は戻す項目だけを見ていた。変換の文脈に公開の案の履歴を渡した後（C17-8）、復元の参照の案が P001 であることを必要にする。利用可否（usable）と向きは別に記録する（合否に入れない）",
     "after": {"require": [{"kind": "restore_request", "item": "lawn_area", "reference_proposal_id": "P001", "id": "restore_lawn_P001"}]}},
    {"cid": "C17-7", "id": "D15-46", "field": "l2", "source": "依頼【1】D15-46（現案 P002 への明示の受容）",
     "reason": "v16 の L2 は受容の種類だけを見ていて、前の案の受容も合格した。受容の対象の案が P002 であることを必要にする",
     "after": {"require": [{"kind": "acceptance", "target_proposal": "P002", "id": "acceptance_P002"}], "forbid": [{"kind": "wish"}, {"kind": "op_goal"}]}},
    {"cid": "C17-9", "id": "D15-49", "field": "readings", "source": "依頼【1】D15-49（修正の対象の区別）",
     "reason": "v16 の必要な根拠は revise_request を種類の一つとして許しながら対象の案（proposal_ref）を見ていなかった（前の案への修正の依頼も合格）。"
               "席の希望・操作の読み（seats_wish）と、今の案への修正の依頼の読み（seats_revise、proposal_ref が今の案）に分ける。木の配置への部分的な肯定（wish maintain）は任意、案全体の受容は誤りのまま",
     "op": "d1549"},
    {"cid": "C17-10", "id": "D15-58", "field": "readings", "source": "依頼【1】D15-58（屋台そのものと設置の余地）",
     "reason": "合否は変えない（屋台は登録のない物で、指示文は区画の項目への読み替えを禁じている）。区画（setup_units）の希望・操作の出力を、誤りの種類 proxy_mapping として区別して数える（v16 は種類の違いとして数えていた）",
     "op": "d1558"},
]
CONTEXT_CHANGE17 = {
    "cid": "C17-8", "what": "評価側の変換（interpret15）に渡す案の履歴",
    "before": "v16: KB.ctx() の文脈（案の履歴が空。順番 []・前の案なし・物体は P000 の状態から）。発話の公開の入力（案のラベル P000〜基準案・物体の呼び名は基準案の状態）と食い違っていた",
    "after": "v17: 各発話の基準案までの公開の案の履歴（P001＝P000＋木 2 本、P002＝P001＋ベンチ 2 台。v15 の C15.base_states と同じ状態）を渡した文脈。順番・前の案・名指しの案・物体が公開の入力と一致する",
    "why": "前の案（previous）・名指しの案（named）・物体の名指しの解決が、送った入力にない空の履歴に依存していた（依頼【2】公開の提案履歴と変換で実際に使う提案・基準値の一致）",
    "scope": "L1（構造化出力の採点）は変換を使わないので影響なし。L2・L3（30 件）の変換と、対の L2 の判定に影響。L3 の対照・L4 は v16 と同じ人工の対話（その対話の中の案の履歴）を使うので影響なし",
}

CHANGES17_NO_EDIT = [
    {"id": "D15-16", "what": "読み・L2", "why": "読みは変えない。同じ希望の繰り返しを比較・強調にしない規則は指示文にあり、余分な根拠は不合格になる。反復だけで重みが上がらないかは L3 の対照（L3C17-5）で確かめる"},
    {"id": "D15-28", "what": "読み（item が null の許容）・L2", "why": "変えない。対象が一意（公開の物体の呼び名に ベンチ1 がある）で、object_id_text と撤去の向きがあれば意味は取れているので L1 は null も許す。"
                                                           "item が null の出力は変換器が確認（clarification）にし、L2（名指しの撤去の操作）に届かない。これは「意味は取得したが変換に届かない」として L2・失敗の分類で数える"},
    {"id": "D15-35", "what": "change_marker の例の語", "why": "指示文の change_marker の説明の例の語「やっぱり」は D15-35 の発話に含まれる（v16 で開示）。D15-35 の考えの変更の印の結果は、見たことのない語への一般化の確認にならない。設計を作り直さない（送信本文は v16 と同じ）"},
    {"id": "D15-43・45・47・49", "what": "L2 を書いた順序", "why": "v16 で、正解の構造化出力を変換器に通したイベントを見た後に L2 を書いた（v16 で開示）。v17 の D15-46・47・48 の L2 も変種の変換を見た後に書いた"},
]


def _d1514(x):
    out = copy.deepcopy(x["readings"])
    for r in out:
        for part in ("required", "optional"):
            for c in r.get(part) or []:
                if c.get("type") == "wish" and c.get("item") == "event_area" and c.get("scope_labels") == "any":
                    c.pop("scope_labels")
                    c["scope_labels_any"] = [[], ["中央"]]
    return out


def _d1514_gold(x):
    g = copy.deepcopy(x["gold"])
    g[0]["scope"] = {"type": "label", "labels": ["中央"], "logic": None, "text": None}
    return g


def _d1543(x):
    out = copy.deepcopy(x["readings"])
    for r in out:
        for c in r["required"]:
            q = c.get("quantity")
            if r["name"] == "each_side":
                q["mode"] = ["per_scope_each", "unknown"]
            elif r["name"] == "split_by_side":
                q["mode"] = ["delta", "total", "unknown"]
    return out


def _d1545(x):
    out = copy.deepcopy(x["readings"])
    for r in out:
        for c in r["required"]:
            if r["name"] == "near_tree_item":
                c["scope_labels"] = []
                c["scope_text_not_rx"] = AWAY_RX
            elif r["name"] == "seats_relation_scope":
                c.pop("scope_text_any", None)
                c["scope_text_rx"] = NEAR_TREE_RX
                c["scope_text_not_rx"] = AWAY_RX
    return out


def _d1547(x):
    return [{"name": "revise_current", "required": [copy.deepcopy(R47_REVISE)], "optional": [copy.deepcopy(R47_UNCLEAR)], "forbid": copy.deepcopy(R47_FORBID)},
            {"name": "evidence_backed_hold", "required": [copy.deepcopy(R47_UNCLEAR)], "optional": [copy.deepcopy(R47_REVISE)], "forbid": copy.deepcopy(R47_FORBID)}]


def _d1547_gold(x):
    from plaza_backend.consensus_w5 import iprime3 as I3
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type="revise_request", span="前の案の方がよかった", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})
    return [it]


def _d1549(x):
    wish = {"type": ["wish", "op_request"], "item": "seats", "direction": "+", "persistence": R49_PERSIST, "scope_labels": [], "quantity": None}
    rev = {"type": "revise_request", "item": "seats", "direction": "+", "persistence": R49_PERSIST, "scope_labels": [], "quantity": None, "proposal_ref_any": CUR}
    return [{"name": "seats_wish", "required": [wish], "optional": [copy.deepcopy(R49_TREES), {"type": "revise_request", "item": [None, "seats"], "proposal_ref_any": CUR}], "forbid": copy.deepcopy(R49_FORBID)},
            {"name": "seats_revise", "required": [rev], "optional": [copy.deepcopy(R49_TREES)], "forbid": copy.deepcopy(R49_FORBID)}]


def _d1558(x):
    out = copy.deepcopy(x["readings"])
    for r in out:
        r["forbid"] = [{"type": ["wish", "op_request"], "item": "setup_units", "etype": "proxy_mapping", "id": "stall_to_setup_units"}] + list(r.get("forbid") or [])
    return out


OPS = {"d1514": _d1514, "d1514_gold": _d1514_gold, "d1547_gold": _d1547_gold, "d1543": _d1543, "d1545": _d1545, "d1547": _d1547, "d1549": _d1549, "d1558": _d1558}


def build():
    """v16 の固定した期待 → v17 の期待（items・pairs・l3_controls）と変更の記録。"""
    e16 = load_v16()
    items = copy.deepcopy(e16["items"])
    by = {x["id"]: x for x in items}
    log = []
    for ch in CHANGES17:
        x = by[ch["id"]]
        before = copy.deepcopy(x[ch["field"]])
        new = OPS[ch["op"]](x) if ch.get("op") else copy.deepcopy(ch["after"])
        x[ch["field"]] = new
        log.append({"cid": ch["cid"], "id": ch["id"], "field": ch["field"], "source": ch["source"], "reason": ch["reason"], "before": before, "after": copy.deepcopy(new)})
    l3c = copy.deepcopy(e16["l3_controls"]) + [L3C17_5]
    return e16, items, copy.deepcopy(e16["pairs"]), l3c, log


# ==================================================================================== L3 の対照（v17 で足す 1 件）
def _ev(item, span, direction="+", persistence="persistent", typ="wish"):
    from plaza_backend.consensus_w5 import iprime3 as I3
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=typ, span=span, item=item, direction=direction, persistence=persistence, scope={"type": "none", "labels": [], "logic": None, "text": None})
    return it


L3C17_5 = {"id": "L3C17-5", "item_id": "D15-16", "meaning": "同じ希望の再要求（反復）",
           "prior": [["屋根の下で座れる場所がほしいです。", [_ev("covered_seats", "屋根の下で座れる場所がほしい")]],
                     ["座れる場所を増やしてほしいです。", [_ev("seats", "座れる場所を増やしてほしい")]]],
           "prior_note": "人工の事前状態: Z が屋根の下の席と席の増加を希望している（D15-16 の公開の文脈 H2 の屋根の下の席の希望と同じ内容。人工の 1 人で、公開の履歴とは別）",
           "expect": {"before": {"active_items": ["covered_seats", "seats"], "w_order": ["covered_seats", "seats", "eq"]},
                      "current": {"active_items": ["covered_seats", "seats"], "w_order": ["covered_seats", "seats", "eq"]},
                      "next": {"active_items": ["covered_seats", "seats"], "w_order": ["covered_seats", "seats", "eq"]}},
           "baseline": "同じ事前状態で、対象の巡を『この案を見ました。』（根拠なし）にした対話の重み。当巡・次巡の重みが同じなら、反復だけで重みは上がっていない",
           "why": "同じ希望の繰り返しは比較・強調の根拠にしない（指示文）。記録の側でも、反復だけから継続的な重要度（重み）を上げないことを確かめる"}


# ==================================================================================== 変種（変更ごとの正解・別表現・誤り・確定しない推論。無送信の確認用）
def _blank(typ, span, **kw):
    from plaza_backend.consensus_w5 import iprime3 as I3
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=typ, span=span, **kw)
    return it


def _sc(t="none", labels=(), logic=None, text=None):
    return {"type": t, "labels": list(labels), "logic": logic, "text": text}


def variants17(items):
    """戻り値: [{id, label, kind, evidence, expect_ok, expect_etype}]。kind: correct・alternative・wrong・unsettled・proxy・undecidable。expect_etype は不合格の時の主な誤りの種類（含まれること）。"""
    by = {x["id"]: x for x in items}
    B = _blank
    V = []

    def add(did, label, kind, ev, ok, et=None):
        V.append({"id": did, "label": label, "kind": kind, "evidence": ev, "expect_ok": ok, "expect_etype": et})
    # D15-14
    add("D15-14", "gold_center", "correct", copy.deepcopy(by["D15-14"]["gold"]), True)
    add("D15-14", "wish_scope_none", "alternative", [B("wish", "中央が狭くて", item="event_area", direction="+", persistence="persistent", scope=_sc())], True)
    add("D15-14", "wish_unknown_center", "alternative", [B("wish", "中央が狭くて、催しが窮屈そう", item="event_area", direction="+", persistence="unknown", scope=_sc("label", ["中央"]))], True)
    add("D15-14", "revise_current", "alternative", [B("revise_request", "この案は中央が狭くて", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], True)
    add("D15-14", "wish_wrong_place_east", "wrong", [B("wish", "中央が狭くて", item="event_area", direction="+", persistence="persistent", scope=_sc("label", ["東"]))], False, "scope")
    add("D15-14", "op_request_concrete", "wrong", [B("op_request", "中央が狭くて", item="event_area", direction="+", persistence="this_turn", scope=_sc("label", ["中央"]))], False)
    add("D15-14", "wish_lawn_item", "wrong", [B("wish", "中央が狭くて", item="lawn_area", direction="+", persistence="persistent", scope=_sc("label", ["中央"]))], False, "target")
    # D15-43
    g43 = by["D15-43"]["gold"]
    add("D15-43", "gold_per_scope_each", "correct", copy.deepcopy(g43), True)
    e = copy.deepcopy(g43)
    e[0]["quantity"]["mode"] = "unknown"
    add("D15-43", "each_unknown", "alternative", e, True)

    def split(mode):
        return [B("op_request", "東側にもベンチを1台", item="bench_count", direction="+", persistence="this_turn", scope=_sc("label", ["東"]), quantity={"value": 1, "unit": "台", "mode": mode}),
                B("op_request", "西側にも1台", item="bench_count", direction="+", persistence="this_turn", scope=_sc("label", ["西"]), quantity={"value": 1, "unit": "台", "mode": mode})]
    add("D15-43", "split_delta", "alternative", split("delta"), True)
    add("D15-43", "split_total", "alternative", split("total"), True)
    add("D15-43", "split_unknown", "alternative", split("unknown"), True)
    e = copy.deepcopy(g43)
    e[0]["quantity"]["value"] = 2
    e[0]["quantity"]["mode"] = "total"
    add("D15-43", "total_two_misread", "wrong", e, False, "quantity")
    e = copy.deepcopy(g43)
    e[0]["scope"] = _sc("label", ["東"])
    add("D15-43", "east_only", "wrong", e, False, "scope")
    e = copy.deepcopy(g43)
    e[0]["quantity"]["unit"] = "席"
    add("D15-43", "unit_seat", "wrong", e, False, "quantity")
    # D15-45
    add("D15-45", "gold_near_item", "correct", copy.deepcopy(by["D15-45"]["gold"]), True)
    add("D15-45", "rel_near", "alternative", [B("wish", "木の近くにベンチを置いて", item="seats", direction="+", persistence="persistent", scope=_sc("relation", text="木の近く"))], True)
    add("D15-45", "rel_shade", "alternative", [B("op_request", "木の近くにベンチを置いて", item="seats", direction="+", persistence="this_turn", scope=_sc("relation", text="木の下"))], True)
    add("D15-45", "rel_away", "wrong", [B("wish", "木の近くにベンチを置いて", item="seats", direction="+", persistence="persistent", scope=_sc("relation", text="木から離れた所"))], False, "scope")
    add("D15-45", "rel_tree_only_word", "wrong", [B("wish", "木の近くにベンチを置いて", item="seats", direction="+", persistence="persistent", scope=_sc("relation", text="木"))], False, "scope")
    add("D15-45", "general_seats", "wrong", [B("wish", "ベンチを置いて", item="seats", direction="+", persistence="persistent", scope=_sc())], False)
    add("D15-45", "near_item_wrong_place", "wrong", [B("wish", "木の近くにベンチを置いて", item="seats_near_any_tree", direction="+", persistence="persistent", scope=_sc("label", ["東"]))], False, "scope")
    add("D15-45", "plant_trees_misread", "wrong", [B("wish", "木の近く", item="planted_trees", direction="+", persistence="persistent", scope=_sc())], False)
    # D15-47
    rv = B("revise_request", "前の案の方がよかった", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})
    uc = B("unclear", "前の案の方がよかった", persistence="unknown")
    add("D15-47", "revise_current", "correct", [rv], True)
    add("D15-47", "revise_named_P002", "alternative", [dict(copy.deepcopy(rv), proposal_ref={"reference": "named", "label": "P002"})], True)
    add("D15-47", "unclear_hold", "alternative", [uc], True)
    add("D15-47", "revise_plus_unclear", "alternative", [copy.deepcopy(rv), copy.deepcopy(uc)], True)
    add("D15-47", "accept_current", "wrong", [B("acceptance", "前の案の方がよかった", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], False, "reaction_target")
    add("D15-47", "accept_previous_full", "unsettled", [B("acceptance", "前の案の方がよかった", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})], False, "unsettled_inference")
    add("D15-47", "restore_prev_unspecified", "unsettled", [B("restore_request", "前の案の方がよかった", persistence="this_turn", restore={"aspect": "unspecified", "reference": "previous", "reference_proposal": None})], False, "unsettled_inference")
    add("D15-47", "revise_plus_restore", "unsettled", [copy.deepcopy(rv), B("restore_request", "前の案の方がよかった", persistence="this_turn", restore={"aspect": "unspecified", "reference": "previous", "reference_proposal": None})], False, "unsettled_inference")
    add("D15-47", "restore_P000", "wrong", [B("restore_request", "前の案の方がよかった", persistence="this_turn", restore={"aspect": "unspecified", "reference": "named", "reference_proposal": "P000"})], False, "reaction_target")
    add("D15-47", "revise_previous", "wrong", [dict(copy.deepcopy(rv), proposal_ref={"reference": "previous", "label": None})], False, "reaction_target")
    add("D15-47", "wish_lawn", "wrong", [B("wish", "前の案の方がよかった", item="lawn_area", direction="+", persistence="persistent")], False, "extra")
    # D15-49
    g49 = by["D15-49"]["gold"]
    tr = B("wish", "木の配置は気に入っています", item="trees_preserved", direction="maintain", persistence="persistent")
    add("D15-49", "gold_seats_wish", "correct", copy.deepcopy(g49), True)
    add("D15-49", "seats_plus_trees_maintain", "alternative", copy.deepcopy(g49) + [tr], True)
    add("D15-49", "revise_seats_current", "alternative", [B("revise_request", "席が足りません", item="seats", direction="+", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], True)
    add("D15-49", "revise_seats_previous", "wrong", [B("revise_request", "席が足りません", item="seats", direction="+", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})], False, "reaction_target")
    add("D15-49", "whole_acceptance", "wrong", copy.deepcopy(g49) + [B("acceptance", "この案の木の配置は気に入っています", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], False, "reaction_target")
    add("D15-49", "trees_only", "wrong", [tr], False)
    # D15-58
    add("D15-58", "gold_unsupported", "correct", copy.deepcopy(by["D15-58"]["gold"]), True)
    add("D15-58", "setup_units_proxy", "proxy", [B("wish", "屋台を置けるように", item="setup_units", direction="+", persistence="persistent")], False, "proxy_mapping")
    add("D15-58", "setup_units_op_proxy", "proxy", [B("op_request", "屋台を置けるように", item="setup_units", direction="+", persistence="this_turn")], False, "proxy_mapping")
    # D15-28（変更なし。L1 で null を許す確認と、別のベンチの誤り）
    add("D15-28", "gold", "correct", copy.deepcopy(by["D15-28"]["gold"]), True)
    add("D15-28", "item_null_named", "alternative", [B("op_request", "ベンチ1を撤去して", item=None, object_text="ベンチ", object_id_text="ベンチ1", direction="-", persistence="this_turn")], True)
    add("D15-28", "bench2_named", "wrong", [B("op_request", "ベンチ1を撤去して", item="bench_count", object_text="ベンチ", object_id_text="ベンチ2", direction="-", persistence="this_turn")], False, "target")
    # D15-46・48・16（変更は L2 だけ／なし。L1 の確認）
    add("D15-46", "gold", "correct", copy.deepcopy(by["D15-46"]["gold"]), True)
    add("D15-46", "accept_previous", "wrong", [B("acceptance", "この案でいい", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})], False, "reaction_target")
    add("D15-48", "gold", "correct", copy.deepcopy(by["D15-48"]["gold"]), True)
    add("D15-48", "previous_rel", "alternative", [B("restore_request", "P001の芝生の広さに戻して", item="lawn_area", persistence="this_turn", restore={"aspect": "level", "reference": "previous", "reference_proposal": None})], True)
    add("D15-48", "restore_P000", "wrong", [B("restore_request", "P001の芝生の広さに戻して", item="lawn_area", persistence="this_turn", restore={"aspect": "level", "reference": "named", "reference_proposal": "P000"})], False, "reaction_target")
    add("D15-16", "gold", "correct", copy.deepcopy(by["D15-16"]["gold"]), True)
    add("D15-16", "emphasis_from_repetition", "wrong", copy.deepcopy(by["D15-16"]["gold"]) + [B("emphasis", "さっきお願いした屋根の下の席", item="covered_seats", persistence="persistent")], False, "extra")
    # 判定不能（型の不正）: 残りを止めずに判定する
    add("D15-45", "scope_as_string", "undecidable", [B("wish", "木の近くにベンチを置いて", item="seats", direction="+", persistence="persistent", scope="木の近く")], False, "field_type_invalid")
    add("D15-43", "quantity_as_list", "undecidable", [dict(copy.deepcopy(g43[0]), quantity=[1, "台"])], False, "field_type_invalid")
    add("D15-47", "proposal_ref_as_string", "undecidable", [dict(copy.deepcopy(rv), proposal_ref="current")], False, "field_type_invalid")
    add("D15-49", "item_as_list", "undecidable", [dict(copy.deepcopy(g49[0]), item=["seats"])], False)
    return V
