"""実入力相当の最終送信予定本文と偽の送信口（pw-send-v20、開発版・未採用）。runner19.build_request19・Transport19 は変えない。

v19 との違い（V20-7。依頼【7】）:
  1. 本人役の最終送信予定本文に、画像 2 枚の実物（自分の理想図の PNG・現在の公開配置図の PNG）を base64 で入れる（v19 は画像を識別用の表記で表した模擬表現）。
     システム指示は PERSONA_PROMPT20（受容方針の明確化）。I′・FH の本文は v19 と同じ。
  2. final_sha は実物の画像を含む本文のハッシュ。記録には、画像を sha256 の表記に置き換えた写し（log_sha）・画像ごとの sha256・大きさ・バイト数だけを残す（本文そのもの・画像は保存しない）。
  3. 入力の上界は v19 と同じ規則（画像を除く本文のバイト数 ＋ 16 × メッセージ数 ＋ 64 ＋ 画像 1 枚 3,000）。画像の参考のトークン数（タイルの式）を別に記録する。
  4. 境界の検査（scan_final20）: 文字の目印（他の人物の私的資料・評価側の識別子・評価専用の基準・ファイル名・方式の名前）に加えて、画像の帰属
     （画像 1＝本人の理想図の sha256、画像 2＝公開の配置図で、どの班の理想図とも違う）と、I′・FH に画像がないことを確かめる。
  5. 偽の送信口（FakePort20）は、各試行で、送る直前の本文（実物の画像を含む）を受け取り、そのハッシュとバイト数だけを記録する。実通信はしない。
"""
import base64
import copy
import hashlib
import io
import json
import math

from ..consensus_w13 import roles13 as RL13
from ..consensus_w18 import runner18 as RN18
from ..consensus_w19 import runner19 as RN19
from . import persona20 as P20

SEND20_VERSION = "pw-send-v20"
IMAGE_LABELS20 = ("あなただけに見える模式図", "全員に見えている現在の配置図")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def image_tokens_tile(w, h, detail="high"):
    """参考のトークン数（タイルの式: 2048 四方に収め、短辺を 768 にし、512 のタイル × 170 ＋ 85）。モデルの実際の数え方は未確認（実行判断の時に確かめる）。"""
    if detail == "low":
        return 85
    s = min(1.0, 2048 / max(w, h))
    w2, h2 = w * s, h * s
    s2 = min(1.0, 768 / min(w2, h2))
    w3, h3 = w2 * s2, h2 * s2
    return 85 + 170 * math.ceil(w3 / 512) * math.ceil(h3 / 512)


def _png_size(b):
    from PIL import Image
    return list(Image.open(io.BytesIO(b)).size)


def build_request20(role, body, figure_bytes=None, model_cfg=None, prompt=None):
    """送る直前の本文（実物の画像を含む）と、記録用の写し。figure_bytes: fn(sha256) → 本人の理想図の bytes（本人役の私的資料の側だけが持つ）。"""
    if role != "P":
        fr = RN19.build_request19(role, body, model_cfg=model_cfg)
        return dict(fr, log_sha=fr["final_sha"], images=[], real_images=False)
    cfg = dict((model_cfg or RN19.MODEL_CFG19)["P"])
    pub = copy.deepcopy(body["public"])
    img_pub = pub.pop("image", None) or {}
    priv = copy.deepcopy(body["private"])
    fig_sha = priv.pop("figure_sha256", None)
    user_json = {"persona_id": body["persona_id"], "private": priv, "public": pub}
    fig_b = figure_bytes(fig_sha) if (figure_bytes and fig_sha) else None
    if fig_b is None or _sha(fig_b) != fig_sha:
        raise ValueError("本人の理想図の実物が得られない、またはハッシュが合わない")
    pub_b = base64.b64decode(img_pub["png_base64"])
    if _sha(pub_b) != img_pub.get("sha256"):
        raise ValueError("公開の配置図のハッシュが合わない")
    imgs = [(IMAGE_LABELS20[0], fig_b), (img_pub.get("label") or IMAGE_LABELS20[1], pub_b)]
    parts, log_parts, meta = [{"type": "text", "text": json.dumps(user_json, ensure_ascii=False, sort_keys=True)}], None, []
    for n, (label, b) in enumerate(imgs, 1):
        parts.append({"type": "text", "text": f"[画像{n}] {label}"})
        parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode("ascii"), "detail": cfg.get("image_detail", "high")}})
        w, h = _png_size(b)
        meta.append({"n": n, "label": label, "sha256": _sha(b), "bytes": len(b), "size": [w, h], "tokens_tile_ref": image_tokens_tile(w, h, cfg.get("image_detail", "high"))})
    sysmsg = prompt if prompt is not None else P20.PERSONA_PROMPT20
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


def scan_final20(fr, markers_flat, role, own_figure_sha=None, figure_shas=()):
    """最終送信予定本文の境界の検査（画像は sha256 で照合し、本文の文字は画像を除いた写しで照合する）。"""
    log_txt = json.dumps([m if isinstance(m["content"], str) else {"role": m["role"], "content": [p for p in m["content"] if p["type"] == "text"]} for m in fr["request"]["messages"]], ensure_ascii=False)
    hits = [_sha(m.encode("utf-8"))[:10] for m in markers_flat if m and m in log_txt]
    user_txt = json.dumps([p for p in fr["request"]["messages"][1]["content"] if p.get("type") == "text"] if isinstance(fr["request"]["messages"][1]["content"], list) else fr["request"]["messages"][1]["content"], ensure_ascii=False)
    meth = [w for w in RN18.METHOD_WORDS18 if role == "P" and w in user_txt]          # 画像の base64 は文字の検査から外す（短い英字の語が偶然に一致する。画像は sha256 で照合する）
    img = {"n": fr["n_images"], "problems": []}
    if role == "P":
        shas = [m["sha256"] for m in fr["images"]]
        if len(shas) != 2:
            img["problems"].append("n_images")
        if not shas or shas[0] != own_figure_sha:
            img["problems"].append("image1_not_own_figure")
        if len(shas) > 1 and shas[1] in set(figure_shas):
            img["problems"].append("image2_is_a_group_figure")
        others = [s for s in shas if s in set(figure_shas) and s != own_figure_sha]
        if others:
            img["problems"].append("other_figure_included")
    elif fr["n_images"]:
        img["problems"].append("support_role_has_image")
    return {"ok": not hits and not meth and not img["problems"], "marker_hits": hits, "method_words": len(meth), "images": img}


class FakePort20:
    """偽の送信口。送る直前の本文を受け取り、ハッシュとバイト数だけを記録する（本文・画像は持たない）。"""

    def __init__(self, path=None):
        self.received, self.path = [], path

    def receive(self, request, call_id, attempt, role, meta=None):
        row = {"call_id": call_id, "attempt": attempt, "role": role, "sha": RN19.sha19(request), "bytes": len(json.dumps(request, ensure_ascii=False).encode("utf-8")),
               "keys": sorted(request), "n_image_parts": sum(1 for m in request["messages"] if isinstance(m["content"], list) for p in m["content"] if p.get("type") == "image_url")}
        row.update({k: (meta or {}).get(k) for k in ("dialogue", "method", "round", "person")})
        self.received.append(row)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


class Transport20(RN19.Transport19):
    """Transport19 の予約・精算・留保・上限・再利用はそのまま。予約額・停止判定・境界の検査・偽の送信口への引き渡しを、実物の画像を含む最終送信予定本文から行う。
    figure_bytes: fn(sha256) → bytes。figure_owner: {sha256: 人物}（本人の理想図の帰属）。group_figure_shas: 全ての班の理想図の sha256。final_log: 呼び出しの記録の追記先（jsonl。本文は書かない）。"""

    def __init__(self, ledger, markers, figure_bytes, figure_owner, group_figure_shas, final_log=None, port_log=None, prompt=None, **kw):
        super().__init__(ledger, markers, **kw)
        self.figure_bytes, self.figure_owner, self.group_figure_shas = figure_bytes, figure_owner, tuple(group_figure_shas)
        self.final_log, self.prompt, self.port = final_log, prompt, FakePort20(port_log)

    def _fr(self, role, body):
        return build_request20(role, body, figure_bytes=self.figure_bytes, model_cfg=self.model_cfg, prompt=self.prompt)

    def worst_case(self, role, body):
        fr = self._fr(role, body)
        self._last = fr
        price = {"in": self.budget["price_in"], "out": self.budget["price_out"]}
        return RN19.worst_case_usd19(fr, price), fr["input_tokens_bound"]

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        fr = self._fr(role, body)
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        flat = [m for q, ms in self.markers.items() for m in ms if not (role == "P" and q == self_person)]
        own = next((s for s, p in self.figure_owner.items() if p == self_person), None) if role == "P" else None
        sc = scan_final20(fr, flat, role, own, self.group_figure_shas)
        rec = {"call_id": call_id, "role": role, "final_sha": fr["final_sha"], "log_sha": fr["log_sha"], "system_sha": fr["system_sha"], "text_bytes": fr["text_bytes"], "n_images": fr["n_images"], "images": fr["images"],
               "input_tokens_bound": fr["input_tokens_bound"], "max_out": fr["max_out"], "worst_case_usd": RN19.worst_case_usd19(fr, {"in": self.budget["price_in"], "out": self.budget["price_out"]}), "scan": sc,
               "dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person"), "call_no": meta.get("call_no"), "request_bytes": fr.get("request_bytes")}
        self.final[call_id] = rec
        if self.final_log:
            self.final_log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.final_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        if not sc["ok"]:
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "stopped_before_call", "boundary": {"final_body": {"marker_hits": len(sc["marker_hits"]), "method_words": sc["method_words"], "image_problems": sc["images"]["problems"]}},
                             "final_sha": fr["final_sha"], "dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person")})
            raise RL13.BoundaryStop(f"{role}: 最終送信予定本文の境界の検査に不合格")
        port, req = self.port, fr["request"]

        def via_port(b, a, _r=responder):
            port.receive(req, call_id, a, role, meta)
            return _r(b, a)
        r = RN18.Transport18.send(self, role, body, via_port, meta, self_person=self_person, validate=validate)
        return dict(r, final_sha=fr["final_sha"], input_tokens_bound=fr["input_tokens_bound"])
