"""本人役（LLM）の入力・指示文・画像つきの要求本文・出力の読み取り（pw-persona-r2-v1、開発版。R2 の実験用）。U10 は変えない。

本人役が受け取るもの: 自分の私的根拠（自分の模式図に合わせた説明・模式図の凡例・図に描けなかった希望）、自分の私的な受容条件（少数・測定可能）、
  公開情報（公開環境の説明・公開発話・提示された案の公開の配置と公開の数量・いまの案ID）、画像 2 枚（自分だけの模式図、現在の公開配置図）。
受け取らないもの: 方式名・重み更新の方式・実効重み・候補の数や順位・推定効用・同点規則・抽出イベント・解釈の状態・評価側の採点・見本配置・
  他人の私的根拠・全班併記の図・対話ID（方式を含む名前）。入力は consensus_w4.roles.build_persona_input（支援側の設定を引数に取らない）で作る。
受容の方針（段階B と同じ形）: 私的な受容条件は受け入れの必要条件。満たさない案は受け入れない。満たす案を受け入れるかは本人役が決める。
  優先表明・訂正・対立・譲歩・受容・未合意を強制しない。
出力: {"utterance": 公開される発話（なければ null）, "stance": 記録用の自己申告（accept／request_change／hold／other）}。
  stance は評価側だけが見る（公開しない・支援側と I′ に渡さない・終了判定に使わない）。終了判定は公開発話の解釈だけで行う。
"""
import base64
import copy
import hashlib
import json
import re

from ..consensus_w3 import boundary as B
from ..consensus_w4 import roles as R4
from . import PERSONA6_VERSION

STANCES = ("accept", "request_change", "hold", "other")
IMAGE_DETAIL = "high"

PERSONA_PROMPT = """あなたは、ある広場の配置を話し合う参加者の一人です。入力（JSON）と画像 2 枚をもとに、自分の言葉で発言してください。

入力の読み方:
- own_private はあなただけに見える情報です。description はあなたが思い描く広場の説明、conditions_now はあなたが案を受け入れるための条件です。他の参加者と進行役には見えていません。
- 画像1 はあなただけに見える模式図（あなたの希望を研究用の図にした配置例）です。画像2 は全員に見えている現在の配置図です（まだ案がない時は初期の配置）。
- public は全員に見えている情報です。scene は広場の説明と、変更できる物の規則、utterances はこれまでの発言、proposals は進行役がこれまでに示した案（変更点と、配置から数えた数量）、current_proposal_id はいま示されている案です。
- 進行役は、全員の発言だけを手がかりに次の案を作ります。あなたの画像・説明・条件は進行役に見えていません。伝えたいことは発言の中で述べてください。

話し方:
- turn.kind が "opening" の時（まだ案がない）: この広場をどうしたいかを、1〜3文で話してください。一度に全部を言う必要はありません。
- turn.kind が "reaction" の時: いま示されている案（current_proposal_id）について、1〜3文で話してください。そのまま受け入れるなら、受け入れることをはっきり述べてください。変えてほしい点があればそれを述べ、決められなければそう述べてください。
- 受け入れの方針: conditions_now の条件は、受け入れるための必要条件です。条件を満たさない案は受け入れないでください。条件を満たす案を受け入れるかどうかは、あなたが決めてかまいません。条件を満たすかは、画像2 と proposals の数量から自分で判断してください。
- 無理に意見を変えたり、譲ったり、優先順位を付けたりする必要はありません。他の参加者の発言を踏まえて考えを述べるのは自由です。
- description と conditions_now に書かれていない数値や条件を作らないでください。話すことがなければ utterance を null にしてください。

出力は次の形の JSON だけ:
{"utterance": "（公開される発言。1〜3文。なければ null）", "stance": "accept または request_change または hold または other"}
stance は記録用の自己申告で、他の参加者にも進行役にも伝わりません。伝えたいことは必ず utterance に書いてください。"""

OWN_KEYS = ("description", "conditions_now", "figure_refs", "source_note")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def own_private(spec_person):
    """人物の私的な仕様（evaluator と共有する 1 つの構造化した記述）から、本人役の入力の own_private を作る。"""
    return {"description": spec_person["description"],
            "conditions_now": {"version": spec_person["conditions_version"], "policy": "次の条件をすべて満たす案でなければ受け入れない（満たす案を受け入れるかは自分で決める）",
                               "conditions": [c["text"] for c in spec_person["conditions"]]},
            "figure_refs": ["画像1（自分だけの模式図）"], "source_note": spec_person["source_note"]}


def build_input(person, own, scene_public, utterances, proposals, norm, kind, k=None):
    """本人役の入力。utterances・proposals は公開の記録。支援側の設定・記録・選択結果を受け取る引数はない。"""
    cur = proposals[-1]["proposal_id"] if proposals else None
    desc = R4.describe_proposals(scene_public, proposals, norm, {cur: "画像2（現在の公開配置図）"} if cur else None)
    turn = {"kind": kind} if kind == "opening" else {"kind": "reaction", "proposal_index": k}
    return R4.build_persona_input(person, own, R4.public_scene_for_persona(scene_public), utterances, desc, cur, turn)


def build_request(pi, images, model_cfg):
    """要求本文（Chat Completions）。images: [{"label", "bytes"}]（1 枚目＝本人の模式図、2 枚目＝現在の公開配置図）。"""
    parts = [{"type": "text", "text": B.canonical(pi)}]
    for n, a in enumerate(images, 1):
        parts.append({"type": "text", "text": f"[画像{n}] {a['label']}"})
        parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(a["bytes"]).decode("ascii"), "detail": IMAGE_DETAIL}})
    req = {"model": model_cfg["model"], "messages": [{"role": "system", "content": PERSONA_PROMPT}, {"role": "user", "content": parts}],
           "max_completion_tokens": int(model_cfg["max_completion_tokens"]), "response_format": {"type": "json_object"}}
    if model_cfg.get("reasoning_effort"):
        req["reasoning_effort"] = model_cfg["reasoning_effort"]
    return req


def inspect_request(req):
    """送信直前の本文を分解する: 先頭の JSON（本人役の入力）、説明文、画像（sha256・バイト数・detail）。"""
    c = req["messages"][1]["content"]
    js, labels, imgs = None, [], []
    for p in c:
        if p.get("type") == "text":
            if js is None:
                js = json.loads(p["text"])
            else:
                labels.append(p["text"])
        elif p.get("type") == "image_url":
            head, b64 = p["image_url"]["url"].split(",", 1)
            b = base64.b64decode(b64)
            imgs.append({"mime": head, "sha256": sha256_bytes(b), "bytes": len(b), "detail": p["image_url"].get("detail")})
    return {"json": js, "labels": labels, "images": imgs, "system_sha256": hashlib.sha256(req["messages"][0]["content"].encode("utf-8")).hexdigest()}


def redact_request(req):
    """保存用の写し（画像の data URL を sha256 とバイト数に置き換える。画像本体は画像の台帳の PNG として別に保存する）。"""
    r = copy.deepcopy(req)
    for p in r["messages"][1]["content"]:
        if p.get("type") == "image_url":
            b = base64.b64decode(p["image_url"]["url"].split(",", 1)[1])
            p["image_url"]["url"] = f"data:image/png;base64,<omitted sha256={sha256_bytes(b)} bytes={len(b)}>"
    return r


def text_bytes(req):
    """画像を除いた本文の UTF-8 バイト数（入力トークンの上界の本文の部分）。"""
    return len(json.dumps(redact_request(req)["messages"], ensure_ascii=False).encode("utf-8"))


def parse(text, finish_reason=None):
    """応答 → (出力, 誤り)。形式の失敗（JSON でない・utterance の欄がない・打ち切り）だけを format_invalid とする。発話の中身は判定しない。"""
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
    if not isinstance(obj, dict) or "utterance" not in obj:
        return None, {"kind": "format_invalid", "detail": "missing utterance"}
    u = obj.get("utterance")
    if u is not None and not isinstance(u, str):
        return None, {"kind": "format_invalid", "detail": "utterance is not a string or null"}
    u = (u or "").strip() or None
    st = obj.get("stance") if obj.get("stance") in STANCES else None
    return {"utterance": u, "stance": st, "stance_raw": obj.get("stance")}, None


VERSION = PERSONA6_VERSION
