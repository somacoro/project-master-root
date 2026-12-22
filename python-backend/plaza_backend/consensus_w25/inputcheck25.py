"""I′ へ送る入力を、公開記録と独立に突き合わせる検査（pw-inputcheck-v25、開発版・未採用）。

U10（boundary23）は、私的資料・評価側の目印を含む文の由来を調べる。目印のない公開の文（同じ巡の相手の発話・後の巡の発話・話者の入れ替え・文の書き換え）は対象外で、通常の対話では実行処理の順序が保証している。
旧い発話から入力を復元する時はその保証がないので、送る前に、復元の関数を使わずに、発話・話者・見た案・提案ラベル・前の巡までの履歴・場面の語彙を、照合済みの公開発話の一覧と、旧い実行が実際に送った本文から確かめる。U10 はそのまま別に動く。
"""
import json

BODY_KEYS = {"role", "utterance", "speaker_label", "base_label", "vocabulary", "proposal_labels", "objects"}
VOCAB_KEYS = {"utterance", "speaker", "base_proposal", "proposal_labels", "place_labels", "addable_objects", "object_labels", "context", "available_items", "unavailable_items", "edit_permissions"}
ENV_KEYS = ("place_labels", "addable_objects", "available_items", "unavailable_items", "edit_permissions")


def user_json(request):
    """送る要求の、利用者の欄（JSON）。"""
    c = request["messages"][1]["content"]
    return json.loads(c if isinstance(c, str) else c[0]["text"])


def check_input25(uid, body, request, src_rows, proposals, env_fields, system_prompt, object_labels):
    """問題の一覧（なければ空）。src_rows: 照合済みの公開発話。proposals: 旧い対話の案（番号・有効）。env_fields: 旧い実行が送った I′ の本文の場面の欄。object_labels: 基準案の配置から作った物体の呼び名。"""
    u = next((r for r in src_rows if r["utterance_id"] == uid), None)
    if u is None:
        return ["unknown_utterance"]
    k, v, bad = u["round"], body.get("vocabulary") or {}, []
    if set(body) != BODY_KEYS or set(v) != VOCAB_KEYS:
        bad.append("unexpected_keys")
    if not (body.get("utterance") == v.get("utterance") == u["text"]) or not (body.get("speaker_label") == v.get("speaker") == u["person"]):
        bad.append("utterance_or_speaker")
    labels = ["P000"] + [p["proposal_id"] for p in proposals[:k] if p["valid"]]
    if not (body.get("proposal_labels") == v.get("proposal_labels") == labels):
        bad.append("proposal_labels")
    if not (body.get("base_label") == v.get("base_proposal") == labels[-1] == (u.get("about") or "P000")):
        bad.append("base_proposal")
    past = [{"speaker": r["person"], "text": r["text"], "about": r.get("about") or "P000"} for r in sorted(src_rows, key=lambda r: (r["round"], r["person"])) if r["round"] < k]
    if v.get("context") != past:                                             # 履歴の切り詰めは、今回の 5 件では起きない。起きたら人が見る
        bad.append("context")
    if list(v.get("object_labels") or []) != list(object_labels):
        bad.append("object_labels")
    bad += [f"environment:{x}" for x in ENV_KEYS if v.get(x) != env_fields.get(x)]
    if request["messages"][0]["content"] != system_prompt or user_json(request) != v or len(request["messages"]) != 2:
        bad.append("final_request")
    return bad
