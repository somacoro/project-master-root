"""実入力相当の最終送信予定本文（pw-send-v21、開発版・未採用）。send20 は変えない。実通信の処理は持たない（偽の送信口は transport21）。

v20 からの差（依頼【2】・【7】）:
  1. 本人役の本文: システム指示は PERSONA_PROMPT21、画像 1 は研究用ゾーニング図（原図は入れない）、画像のラベルは persona21 の文言。private から figure_sha256 を取り除いて送る（v20 と同じ）
  2. 境界の検査（scan_final21）: v20 の検査に加えて、開発用の仮の語・不要な識別情報（DEV_WORDS21）、画像 1 が原図でないこと、画像 1 が研究用の図の一覧にあること、評価側の参考の識別値がないことを確かめる
  3. 実行条件の署名（request_signature21）: 最終送信予定本文のハッシュ（モデル・出力上限・指示文・画像の実物・本文を含む）。応答の再利用の鍵と承認の照合に使う（transport21）
"""
import base64
import copy
import hashlib
import json

from ..consensus_w18 import runner18 as RN18
from ..consensus_w19 import runner19 as RN19
from ..consensus_w20 import send20 as S20
from . import SEND21_VERSION
from . import persona21 as P21

IMAGE_LABELS21 = (P21.IMAGE1_LABEL21, P21.IMAGE2_LABEL21)
DEV_WORDS21 = ("開発用", "仮の欄", "未作成", "placeholder", "source_note", "figure_refs", "private_image", "正式の私的設定", "TODO", "dev_only")
PERSONA_DEV_WORDS21 = ("模擬の場面", "E13_base", "E13_", "mock")      # 本人役の本文だけ: 内部の環境の名前・模擬の語（FH の操作の仕様は環境の名前の欄を持つので、本人役に限る）


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def build_request21(role, body, figure_bytes=None, model_cfg=None, prompt=None, labels=None):
    """送る直前の本文（実物の画像を含む）と、記録用の写し。figure_bytes: fn(sha256) → 本人の図の bytes（本人役の私的資料の側だけが持つ）。"""
    if role != "P":
        fr = RN19.build_request19(role, body, model_cfg=model_cfg)
        return dict(fr, log_sha=fr["final_sha"], images=[], real_images=False, request_bytes=len(json.dumps(fr["request"], ensure_ascii=False).encode("utf-8")))
    cfg = dict((model_cfg or RN19.MODEL_CFG19)["P"])
    labels = labels or IMAGE_LABELS21
    pub = copy.deepcopy(body["public"])
    img_pub = pub.pop("image", None) or {}
    priv = copy.deepcopy(body["private"])
    fig_sha = priv.pop("figure_sha256", None)
    user_json = {"persona_id": body["persona_id"], "private": priv, "public": pub}
    fig_b = figure_bytes(fig_sha) if (figure_bytes and fig_sha) else None
    if fig_b is None or _sha(fig_b) != fig_sha:
        raise ValueError("本人の図の実物が得られない、またはハッシュが合わない")
    pub_b = base64.b64decode(img_pub["png_base64"])
    if _sha(pub_b) != img_pub.get("sha256"):
        raise ValueError("公開の配置図のハッシュが合わない")
    imgs = [(labels[0], fig_b), (labels[1], pub_b)]
    parts, meta = [{"type": "text", "text": json.dumps(user_json, ensure_ascii=False, sort_keys=True)}], []
    for n, (label, b) in enumerate(imgs, 1):
        parts.append({"type": "text", "text": f"[画像{n}] {label}"})
        parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode("ascii"), "detail": cfg.get("image_detail", "high")}})
        w, h = S20._png_size(b)
        meta.append({"n": n, "label": label, "sha256": _sha(b), "bytes": len(b), "size": [w, h], "tokens_tile_ref": S20.image_tokens_tile(w, h, cfg.get("image_detail", "high"))})
    sysmsg = prompt if prompt is not None else P21.PERSONA_PROMPT21
    msgs = [{"role": "system", "content": sysmsg}, {"role": "user", "content": parts}]
    req = {"model": cfg["model"], "messages": msgs, "max_completion_tokens": int(cfg["max_completion_tokens"]), "response_format": {"type": "json_object"}}
    if cfg.get("reasoning_effort"):
        req["reasoning_effort"] = cfg["reasoning_effort"]
    log_req = copy.deepcopy(req)
    for p_, m_ in zip([p for p in log_req["messages"][1]["content"] if p["type"] == "image_url"], meta):
        p_["image_url"]["url"] = f"data:image/png;base64,<image sha256={m_['sha256']}>"
    text_bytes = len(json.dumps(log_req["messages"], ensure_ascii=False).encode("utf-8"))
    bound = text_bytes + 16 * len(msgs) + 64 + RN19.IMAGE_TOKENS19 * len(imgs)
    return {"request": req, "n_images": len(imgs), "text_bytes": text_bytes, "input_tokens_bound": bound, "max_out": int(cfg["max_completion_tokens"]), "final_sha": RN19.sha19(req), "log_sha": RN19.sha19(log_req),
            "system_sha": _sha(sysmsg.encode("utf-8"))[:16], "images": meta, "real_images": True, "request_bytes": len(json.dumps(req, ensure_ascii=False).encode("utf-8"))}


def request_signature21(fr):
    """実行条件の署名: 最終送信予定本文のハッシュ（モデル・出力上限・指示文・画像・本文の全て）。"""
    return fr["final_sha"]


def _text_parts(fr, which="all"):
    msgs = fr["request"]["messages"]
    out = []
    for i, m in enumerate(msgs):
        if which == "user" and i == 0:
            continue
        if isinstance(m["content"], str):
            out.append(m["content"])
        else:
            out += [p["text"] for p in m["content"] if p.get("type") == "text"]
    return "\n".join(out)


def scan_final21(fr, markers_flat, role, own_figure_sha=None, research_figure_shas=(), original_figure_shas=(), eval_markers=()):
    """最終送信予定本文の境界の検査（画像は sha256 で照合し、本文の文字は画像を除いた部分で照合する）。
    markers_flat: この本文に入ってはいけない文字列（他の人物の私的資料の文。支援側の本文では全員の私的資料）。eval_markers: 評価側だけの識別値・語（全ての役割の本文に入ってはいけない）。"""
    all_txt = _text_parts(fr, "all")
    user_txt = _text_parts(fr, "user")
    hits = [_sha(m.encode("utf-8"))[:10] for m in markers_flat if m and m in all_txt]
    ev_hits = [_sha(m.encode("utf-8"))[:10] for m in eval_markers if m and m in all_txt]
    meth = [w for w in RN18.METHOD_WORDS18 if role == "P" and w in user_txt]
    dev = [w for w in DEV_WORDS21 if w in user_txt] + [w for w in PERSONA_DEV_WORDS21 if role == "P" and w in user_txt]
    img = {"n": fr["n_images"], "problems": []}
    if role == "P":
        shas = [m["sha256"] for m in fr["images"]]
        orig, res = set(original_figure_shas), set(research_figure_shas)
        if len(shas) != 2:
            img["problems"].append("n_images")
        if not shas or shas[0] != own_figure_sha:
            img["problems"].append("image1_not_own_figure")
        if shas and shas[0] in orig:
            img["problems"].append("image1_is_original_figure")
        if shas and res and shas[0] not in res:
            img["problems"].append("image1_not_research_figure")
        if len(shas) > 1 and (shas[1] in orig or shas[1] in res):
            img["problems"].append("image2_is_a_private_figure")
        if any(s in (orig | res) and s != own_figure_sha for s in shas):
            img["problems"].append("other_figure_included")
    elif fr["n_images"]:
        img["problems"].append("support_role_has_image")
    return {"ok": not hits and not ev_hits and not meth and not dev and not img["problems"], "marker_hits": hits, "eval_marker_hits": ev_hits, "method_words": len(meth), "dev_words": len(dev), "images": img}


__all__ = ["SEND21_VERSION", "build_request21", "scan_final21", "request_signature21", "IMAGE_LABELS21", "DEV_WORDS21"]
