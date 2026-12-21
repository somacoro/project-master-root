"""無送信の統合実行処理（pw-runner-v19、開発版・未採用）。実 API は呼ばない（偽の応答関数と模擬台帳だけ）。runner18 は変えない。

runner18 からの差:
  1. 最終送信予定本文（request19）。役割ごとの正式のシステム指示・利用者側の本文（履歴・語彙・物体）・画像・出力仕様・モデルと出力上限から、送る直前の要求本文を 1 つの関数（build_request19）で作る。
     費用の見積り・試行ごとの予約・予算の停止判定・情報境界の検査は、全てこの同じ本文から計算する（Transport19。v18 は予約を内部入力の大きさから、見積りを別に作り直した本文から計算していて、値が違っていた）。
     台帳の行に、内部入力のハッシュ（input_sha）とは別に、最終送信予定本文のハッシュ（final_sha）と入力トークンの上界を書く。
  2. 本人役の正式な指示文の案（PERSONA_PROMPT19）と出力仕様（utterance・reaction{choice, to}）。方式の名前・支援の中身を含まない。
  3. 公開の明示反応の欄（choice・to）は、共通の終了判定にだけ使う（第一候補・未採用）。FH の入力の履歴から reaction・reaction_to を除く（v18 は FH だけが反応欄を次案の生成の入力に持っていた。
     A・B の支援処理は発話の文と I′ の解釈だけを使う）。本人役には、他者の反応欄を含む公開の履歴を全ての方式で同じ形で渡す。
  4. 提案の試行の共通の区分と扱い（classify_proposal19・POLICY19）。FH と A・B で同じ規則:
       proposed・no_change（正当な変更なし）… 有効な試行。続行
       invalid_content（提案内容の無効）・no_candidates（候補なし）・method_not_applicable（方式適用不能）・no_agreement（方式が合意案を出さない）… 配置のない試行として数え、方式名を含まない通知を出して続行。
           配置のない試行が max_consecutive_no_layout 回（既定 2）続いたら、その理由で止める
       technical_failure（技術失敗）… 未完了として止める（差し替えない）
       state_mismatch・implementation_error（状態不一致・実装上の異常）… 実装上の異常として止める（無効提案として続行しない）
     v18 は、FH の無効案は続行し、A・B の無効・候補なし・適用不能・適用失敗は全て対話を止めていた。
  5. 試行の意味: 提案試行＝1 巡に 1 回の提案の生成（配置のない試行を含む）。通信の再試行＝同じ要求の送り直し（1 論理呼び出しにつき最大 2）。両者を別に数える。最大 10 提案試行の後は最終の反応を取ってから止める
  6. 本人役の発話ごとに、その時点で届いていた公開情報（他者の発話 ID・提示済みの試行・最新の有効案）を記録する（他者の希望への言及・取り込み・提案修正・譲歩を、届いた時点と次の発言機会を踏まえて評価できるようにする）
  7. 本人役の出力の区分: 発話あり／無発話（utterance が null）／反応欄のみ／不正出力（検査で不合格）／通信上の技術失敗。I′ は 正常な空の根拠／技術失敗／無発話で呼ばない、を分ける
"""
import base64
import copy
import hashlib
import json
import os
import time

from ..consensus_w13 import fh13 as FH13
from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w16 import iprime16 as IP16
from ..consensus_w18 import runner18 as RN18
from . import RUNNER19_VERSION

CHOICES19 = RN18.CHOICES18
PERSONA_PROMPT19 = """あなたは、ある広場の配置を話し合う参加者の一人です。入力（JSON）と画像 2 枚をもとに、自分の言葉で発言してください。

入力の読み方:
- private はあなただけに見える情報です。description はあなたが思い描く広場の説明、conditions_now はあなたが案を受け入れるための条件です。他の参加者にも進行役にも見えていません。
- 画像1 はあなただけに見える模式図（あなたの希望を研究用の図にした配置例）です。画像2 は全員に見えている現在の配置図です（まだ案がない時は初期の配置）。図の中の ID は public.objects の ID と同じです。
- public は全員に見えている情報です。scene は広場の説明と変更できる物の規則、utterances はこれまでの全員の発言（reaction・reaction_to は各自が示した明示の反応）、proposals は進行役がこれまでに示した案の試行です。
  proposals の各行は、案の ID・有効かどうか・変更点（changes）・配置から数えた数量（quantities）を持ちます。valid が false の行は配置のない試行で、notice に事情が書かれています（その時の配置は前のままです）。
  current_proposal_id はいま有効な最新の案、latest_attempt は直前の試行、objects と quantities_now は現在の配置の物の一覧と数量です。
- 進行役は、全員の発言だけを手がかりに次の案を作ります。あなたの画像・説明・条件は進行役に見えていません。伝えたいことは発言（utterance）の中で述べてください。

話し方:
- turn.kind が "opening" の時（まだ案がない）: この広場をどうしたいかを、1〜3文で話してください。一度に全部を言う必要はありません。reaction は null にしてください。
- turn.kind が "reaction" の時: いま有効な最新の案（current_proposal_id）について、1〜3文で話してください。変えてほしい点があればそれを述べ、決められなければそう述べてください。
- 受け入れの方針: conditions_now の条件は、受け入れるための必要条件です。条件を満たさない案は受け入れないでください。条件を満たす案を受け入れるかどうかは、あなたが決めてかまいません。条件を満たすかは、画像2 と数量から自分で判断してください。
- 無理に意見を変えたり、譲ったり、優先順位を付けたりする必要はありません。他の参加者の発言を踏まえて考えを述べるのは自由です。
- description と conditions_now に書かれていない数値や条件を作らないでください。話すことがなければ utterance を null にしてください。

出力は次の形の JSON だけ:
{"utterance": "（公開される発言。1〜3文。なければ null）", "reaction": {"choice": "accept または conditional_accept または request_change または hold", "to": "反応の対象の案の ID"}}
- reaction は全員に見える明示の反応です。choice は accept（そのまま受け入れる）・conditional_accept（条件つきで受け入れる）・request_change（変えてほしい）・hold（決められない）のどれか一つ。
  to は反応の対象の案の ID（proposals の proposal_id）で、通常は current_proposal_id です。まだ案がない時（opening）は reaction を null にしてください。
- 受け入れる時は、utterance でも受け入れることをはっきり述べ、reaction.choice を accept にしてください。条件や変更の希望が残る時は accept にしないでください。
- 話し合いは、全員が同じ最新の有効な案に accept を示した時に終わります。"""
OUTPUT_SPEC19 = {
    "P": {"type": "json_object", "fields": {"utterance": "文字列か null（公開される発言）", "reaction": "null か {choice: accept|conditional_accept|request_change|hold, to: 案の ID か null}（公開の明示反応。opening では null）"},
          "invalid": "JSON でない・utterance の欄がない・utterance が文字列でも null でもない・choice が 4 種以外・to が文字列でも null でもない・打ち切り"},
    "I": {"type": "json_object", "fields": {"evidence": "I′ v16 の指示文の欄（type・span・item・scope・direction・quantity・persistence・comparison ほか）の一覧。空の一覧は正常な空"}, "invalid": "iprime15.parse15 の検査で不合格"},
    "FH": {"type": "json_object", "fields": {"status": "proposed|no_change|no_agreement", "ops": "公開の編集操作の一覧", "reason": "提案理由（本人役に見せない。監査用）"}, "invalid": "fh13.parse_output の検査で不合格"},
}
# モデル・設定・出力上限の案（未確定。実行判断の前に著者が固定する）。単価は v17 の同日の公式資料の再確認の記録（暫定値。実行前に再確認）
MODEL_CFG19 = {
    "P": {"model": "gpt-6.2-sol", "max_completion_tokens": 1000, "reasoning_effort": None, "n_images": 2, "image_detail": "high"},
    "I": {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": None, "n_images": 0},
    "FH": {"model": "gpt-6.2-sol", "max_completion_tokens": 1500, "reasoning_effort": None, "n_images": 0},
}
PRICE19 = {"conservative": {"in": 2.5e-6, "out": 10e-6, "note": "台帳と同じ保守的な単価（米ドル／トークン）"}, "official": {"in": 2.0e-6, "cached_in": 0.1e-6, "out": 10e-6, "regional_uplift": 0.10, "note": "v17 の同日の公式資料の再確認（暫定値）"}}
IMAGE_TOKENS19 = 3000
BOUND_RULE19 = "入力トークンの上界＝要求本文（画像を除く。システム指示・利用者側の本文・出力仕様を含む）の UTF-8 バイト数＋メッセージごとに 16＋1 送信 64＋画像 1 枚 3,000（bytes-upper-bound-v1。v14・v18 の見積りと同じ式）"
NOTICE19 = dict(RN18.NOTICE18, invalid_content="今回の提案は適用できませんでした（配置は前のままです）", no_candidates="今回は新しい配置の提案がありません（配置は前のままです）", method_not_applicable="今回は新しい配置の提案がありません（配置は前のままです）",
                no_agreement="今回は新しい配置の提案がありません（配置は前のままです）", no_change="今回は配置を変えない提案です")
VALID_CLASSES = ("proposed", "no_change")
NO_LAYOUT_CLASSES = ("invalid_content", "no_candidates", "method_not_applicable", "no_agreement")
STOP_CLASSES = {"technical_failure": "technical_failure", "state_mismatch": "implementation_error", "implementation_error": "implementation_error"}
POLICY19 = {"proposed": "continue", "no_change": "continue", "invalid_content": "continue_no_layout", "no_candidates": "continue_no_layout", "method_not_applicable": "continue_no_layout", "no_agreement": "continue_no_layout",
            "technical_failure": "stop_incomplete", "state_mismatch": "stop_implementation_error", "implementation_error": "stop_implementation_error"}
FH_HISTORY_KEYS19 = ("round", "speaker", "text")                # reaction・reaction_to を含めない


def sha19(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def classify_proposal19(prop, base_state_key=None):
    """提案の試行の共通の区分（方式に依らない）。prop は fh_fn・support_fn の戻り値。"""
    k = prop.get("kind")
    det = prop.get("detail") or {}
    ac = (det.get("apply_check") or {}) if isinstance(det, dict) else {}
    if k == "proposed":
        if prop.get("state_key") is not None and base_state_key is not None and prop["state_key"] == base_state_key:
            return "no_change"
        return "proposed"
    if k == "no_change":
        return "no_change"
    if k == "invalid":
        return "invalid_content"
    if k == "no_agreement":
        return "no_agreement"
    if k == "no_valid_proposal":
        return "no_candidates"
    if k == "method_not_applicable":
        return "method_not_applicable"
    if k == "technical_failure":
        return "technical_failure"
    if k == "apply_failed":
        return "state_mismatch" if ac.get("reason") in ("state_mismatch", "enum_base_layout_mismatch", "enum_base_variants_mismatch", "stale_env") else "implementation_error"
    return "implementation_error"                              # selection_skipped・unknown など、通常は起きない経路


def public_notice19(p):
    c = p.get("class19") or p.get("kind")
    return None if c == "proposed" else NOTICE19.get(c, "今回の提案は適用できませんでした（配置は前のままです）")


# ------------------------------------------------------------------------------------ 最終送信予定本文
def _strip_b64(o):
    """画像の base64 を除いた写し（画像は別の部品として数える）。"""
    return RN.for_check(o)


def build_request19(role, body, images=None, model_cfg=None):
    """役割と内部入力から、送る直前の要求本文（Chat Completions の形）を作る。images: [{"label", "sha256", "bytes"（任意）}]。
    戻り値は画像本体を持たない写し（画像は sha256 とラベルで表す）。この関数の戻り値から、見積り・予約・停止判定・境界検査を行う。"""
    cfg = dict((model_cfg or MODEL_CFG19)[role])
    if role == "P":
        pub = copy.deepcopy(body["public"])
        img_pub = pub.pop("image", None) or {}
        user_json = {"persona_id": body["persona_id"], "private": body["private"], "public": pub}
        parts = [{"type": "text", "text": json.dumps(user_json, ensure_ascii=False, sort_keys=True)}]
        imgs = images or [{"label": "あなただけに見える模式図", "sha256": (body.get("private") or {}).get("figure_sha256") or "private_figure"}, {"label": img_pub.get("label") or "全員に見えている現在の配置図", "sha256": img_pub.get("sha256")}]
        for n, im in enumerate(imgs, 1):
            parts.append({"type": "text", "text": f"[画像{n}] {im['label']}"})
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,<image sha256={im.get('sha256')}>", "detail": cfg.get("image_detail", "high")}})
        msgs = [{"role": "system", "content": PERSONA_PROMPT19}, {"role": "user", "content": parts}]
        n_img = len(imgs)
    elif role == "I":
        msgs = [{"role": "system", "content": IP16.SYSTEM_PROMPT16}, {"role": "user", "content": json.dumps(body["vocabulary"], ensure_ascii=False, sort_keys=True)}]
        n_img = 0
    elif role == "FH":
        msgs = [{"role": "system", "content": FH13.CONTRACT}, {"role": "user", "content": json.dumps({k: v for k, v in body.items() if k != "contract"}, ensure_ascii=False, sort_keys=True)}]   # 指示（contract）はシステム側に 1 回だけ置く
        n_img = 0
    else:
        raise ValueError(role)
    req = {"model": cfg["model"], "messages": msgs, "max_completion_tokens": int(cfg["max_completion_tokens"]), "response_format": {"type": "json_object"}}
    if cfg.get("reasoning_effort"):
        req["reasoning_effort"] = cfg["reasoning_effort"]
    text_bytes = len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8"))
    bound = text_bytes + 16 * len(msgs) + 64 + IMAGE_TOKENS19 * n_img
    return {"request": req, "n_images": n_img, "text_bytes": text_bytes, "input_tokens_bound": bound, "max_out": int(cfg["max_completion_tokens"]), "final_sha": sha19(req), "system_sha": hashlib.sha256(msgs[0]["content"].encode("utf-8")).hexdigest()[:16]}


def worst_case_usd19(fr, price=None):
    p = price or PRICE19["conservative"]
    return round(fr["input_tokens_bound"] * p["in"] + fr["max_out"] * p["out"], 8)


def scan_final19(fr, markers_flat, role, self_markers=()):
    """最終送信予定本文の情報境界の検査。markers_flat: 禁止の目印の一覧（他の人物の私的資料・評価側の識別子）。本人役は自分の私的資料の目印（self_markers）だけを持ってよい。"""
    txt = json.dumps(fr["request"]["messages"], ensure_ascii=False)
    hits = [hashlib.sha256(m.encode("utf-8")).hexdigest()[:10] for m in markers_flat if m and m in txt and m not in self_markers]
    meth = [w for w in RN18.METHOD_WORDS18 if role == "P" and w in json.dumps(fr["request"]["messages"][1]["content"], ensure_ascii=False)]
    return {"ok": not hits and not meth, "marker_hits": hits, "method_words": len(meth)}


class Transport19(RN18.Transport18):
    """Transport18 の予約・精算・留保・上限の扱いはそのまま。予約額と停止判定を最終送信予定本文から計算し、同じ本文で境界を検査する。"""

    def __init__(self, ledger, markers, max_attempts=2, cap=None, budget=None, max_billing_unknown=2, crash=None, model_cfg=None):
        super().__init__(ledger, markers, max_attempts, cap, budget, max_billing_unknown, crash)
        self.model_cfg = model_cfg or MODEL_CFG19
        self.final = {}                                         # call_id → 最終送信予定本文の記録（本文そのものは持たない）
        self._last = None

    def worst_case(self, role, body):
        fr = build_request19(role, body, model_cfg=self.model_cfg)
        self._last = fr
        price = {"in": self.budget["price_in"], "out": self.budget["price_out"]}
        return worst_case_usd19(fr, price), fr["input_tokens_bound"]

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        fr = build_request19(role, body, model_cfg=self.model_cfg)
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        flat = [m for q, ms in self.markers.items() for m in ms if not (role == "P" and q == self_person)]
        sc = scan_final19(fr, flat, role)
        rec = {"role": role, "final_sha": fr["final_sha"], "system_sha": fr["system_sha"], "text_bytes": fr["text_bytes"], "n_images": fr["n_images"], "input_tokens_bound": fr["input_tokens_bound"], "max_out": fr["max_out"],
               "worst_case_usd": worst_case_usd19(fr, {"in": self.budget["price_in"], "out": self.budget["price_out"]}), "scan": sc, "dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person")}
        self.final[call_id] = rec
        if not sc["ok"]:
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "stopped_before_call", "boundary": {"final_body": {"marker_hits": len(sc["marker_hits"]), "method_words": sc["method_words"]}}, "final_sha": fr["final_sha"],
                             "dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person")})
            raise RL13.BoundaryStop(f"{role}: 最終送信予定本文の境界の検査に不合格")
        r = super().send(role, body, responder, meta, self_person=self_person, validate=validate)       # 予約の行の上界と予約額は worst_case（上の同じ本文）から計算される
        return dict(r, final_sha=fr["final_sha"], input_tokens_bound=fr["input_tokens_bound"])


def persona_output_class19(resp, status, k):
    """本人役の出力の区分。status は通信の結果（ok・replayed・technical_failure）。"""
    if status == "technical_failure" or resp is None:
        return "technical_failure"
    u = resp.get("utterance")
    rx = resp.get("reaction") or {}
    has_rx = bool(rx.get("choice")) and k > 0
    if u:
        return "utterance_with_reaction" if has_rx else "utterance_only"
    return "reaction_only" if has_rx else "no_utterance"


class Runner19(RN18.Runner18):
    """一つの対話（v19）。cfg は Runner18 の鍵に加えて: max_consecutive_no_layout（既定 2）。"""

    def __init__(self, cfg, transport):
        super().__init__(cfg, transport)
        s = self.state
        if s.get("version") == RN18.RUNNER18_VERSION and s.get("resumed", 0) == 0 and not s["utterances"]:
            s["version"] = RUNNER19_VERSION
        for k, v in (("final_bodies", {}), ("delivery", {}), ("attempt_log", [])):
            s.setdefault(k, v)

    def public_proposals(self):
        out = []
        for i, p in enumerate(self.state["proposals"], 1):
            out.append({"proposal_id": p["proposal_id"], "attempt_index": i, "valid": p["valid"], "notice": public_notice19(p), "changes": p.get("public_changes"), "quantities": p.get("public_quantities")})
        return out

    def public_view(self, k):
        v = super().public_view(k)
        pv = self.presented()
        v["proposals"] = self.public_proposals()
        v["latest_attempt"] = None if pv is None else {"proposal_id": pv["proposal_id"], "valid": pv["valid"], "notice": public_notice19(pv)}
        return v

    def fh_public_proposals(self):
        return [{k_: (public_notice19(p) if k_ == "notice" else v) for k_, v in p.items() if k_ in RN18.FH_PUBLIC_KEYS} for p in self.state["proposals"]]

    def _note_final(self, key, r):
        if r.get("final_sha"):
            self.state["final_bodies"][key] = {"final_sha": r["final_sha"], "input_tokens_bound": r.get("input_tokens_bound")}

    def round(self, k):
        s, c = self.state, self.c
        rn = f"round{k}"
        shared = k == 0
        pv = self.presented()
        lv_id = s["latest_valid"]
        # ① 本人役
        t0 = time.time()
        for p in c["persons"]:
            uid = f"{rn}-{p}"
            if any(u["utterance_id"] == uid for u in s["utterances"]):
                continue
            seen = {"utterances": [u["utterance_id"] for u in s["utterances"] if u["round"] < k and u["text"]], "others_utterances": [u["utterance_id"] for u in s["utterances"] if u["round"] < k and u["person"] != p and u["text"]],
                    "proposals": [x["proposal_id"] for x in s["proposals"]], "latest_valid": lv_id or "P000", "latest_attempt": pv["proposal_id"] if pv else None}
            body = RL13.persona_input(p, c["private"][p], self.public_view(k))
            r = self.T.send("P", body, c["responders"]["P"], self.meta("P", p, k, shared), self_person=p, validate=(c.get("validators") or {}).get("P"))
            resp = r["response"] or {}
            rx = resp.get("reaction") or {}
            oc = persona_output_class19(r["response"], r["status"], k)
            s["utterances"].append({"utterance_id": uid, "person": p, "round": k, "text": resp.get("utterance"), "reaction_choice": rx.get("choice") if k > 0 else None, "reaction_to": rx.get("to") if k > 0 else None,
                                    "about": lv_id or "P000", "latest_attempt": pv["proposal_id"] if pv else None, "status": r["status"], "output_class": oc})
            s["delivery"][uid] = seen
            s["call_inputs"][f"P:{uid}"] = r.get("input_sha")
            self._note_final(f"P:{uid}", r)
            self.save(f"{rn}:P:{p}")
        self.tick("persona", t0)
        # ② I′（I′ を使う方式だけ。FH では呼ばない）
        t0 = time.time()
        labels = [p["proposal_id"] for p in s["proposals"] if p["valid"]]
        if self.use_iprime:
            base = lv_id or "P000"
            for u in [u for u in s["utterances"] if u["round"] == k]:
                if u["utterance_id"] in s["iprime"]:
                    continue
                if not u["text"]:
                    s["iprime"][u["utterance_id"]] = {"raw": None, "status": "no_utterance", "error": None, "base": base, "evidence_class": "not_called_no_utterance"}
                    continue
                prior = [{"person": x["person"], "text": x["text"], "base_proposal_id": x.get("about") or "P000"} for x in s["utterances"] if x["text"] and (x["round"] < k or (x["round"] == k and x["utterance_id"] < u["utterance_id"]))]
                ctx, n_trunc = IP15.context15(prior)
                objs = IP15.objects15(self.shown_state(), c["scopes"], c["scene"].spec)
                pay = IP15.build_user_payload15(u["text"], u["person"], base, c["vocab15"], ["P000"] + labels, ctx, objs)
                IP15.check_payload15(pay)
                body = RL13.iprime_input(u["text"], u["person"], base, pay, ["P000"] + labels, objs)
                r = self.T.send("I", body, c["responders"]["I"], self.meta("I", u["person"], k, shared), validate=(c.get("validators") or {}).get("I"))
                raw = (r["response"] or {}).get("text")
                parsed, perr = IP15.parse15(raw) if raw is not None else (None, {"kind": "no_response"})
                n_ev = len((parsed or {}).get("evidence") or []) if not perr else None
                s["iprime"][u["utterance_id"]] = {"raw": raw if not perr else None, "status": "technical_failure" if perr else r["status"], "error": perr, "base": base, "n_context": len(ctx), "context_truncated": n_trunc, "n_objects": len(objs),
                                                  "iprime_version": (c.get("iprime") or {}).get("version"), "output_origin": (c.get("iprime") or {}).get("origin"), "transport_status": r["status"],
                                                  "evidence_class": "technical_failure" if perr else ("normal_empty" if n_ev == 0 else "evidence")}
                s["call_inputs"][f"I:{u['utterance_id']}"] = r.get("input_sha")
                self._note_final(f"I:{u['utterance_id']}", r)
                self.save(f"{rn}:I:{u['person']}")
        self.tick("iprime", t0)
        # ③ 共通の終了判定（公開の明示反応だけ）と、I′ の読みとの比較（記録だけ）
        prev_valid = labels[-2] if len(labels) >= 2 else None
        rows = [RN18.explicit_row18(u) for u in s["utterances"] if u["round"] == k]
        ip_read = {}
        for u in [u for u in s["utterances"] if u["round"] == k]:
            ip = s["iprime"].get(u["utterance_id"])
            if ip is not None and lv_id:
                ev = json.loads(ip["raw"]).get("evidence") if ip.get("raw") else None
                rd = list(RN.reaction14(ev, lv_id, prev_valid, labels)) if ev is not None else [ip["status"], None]
                s["reactions"][u["utterance_id"]] = {"iprime_reading": rd}
                ip_read[u["person"]] = rd
        reason, det = RN18.termination18(rows, c["persons"], lv_id, s["proposals"])
        ip_all = bool(ip_read) and all((ip_read.get(p) or [None])[0] == "accept" and (ip_read.get(p) or [None, None])[1] == lv_id for p in c["persons"])
        chk = {"round": rn, "latest_valid": lv_id, "latest_attempt": pv["proposal_id"] if pv else None, "rows": rows, "classes": det["classes"], "terminate": reason, "why": det.get("why"),
               "iprime_used": self.use_iprime, "iprime_reading": ip_read or None, "iprime_all_accept": ip_all if self.use_iprime and lv_id else None}
        s["termination_checks"].append(chk)
        n_att = len(s["proposals"])
        n_valid = sum(1 for p in s["proposals"] if p["valid"])
        ca = c.get("checkpoint_after", 4)
        for kind, n_, pid in (("after_4th_attempt", n_att, pv["proposal_id"] if pv else None), ("after_4th_valid", n_valid, lv_id)):
            if n_ == ca and pid and not any(cp["kind"] == kind for cp in s["checkpoints"]):
                name = self.path.stem + f"_checkpoint_{kind}_{pid}.json"
                s["checkpoints"].append({"kind": kind, "after": pid, "path": name, "round": rn, "n_attempts": n_att, "n_valid": n_valid, "terminated_here": bool(reason)})
                RN.atomic_write(self.path.with_name(name), s)
        if reason:
            if self.use_iprime and not ip_all:
                s["termination_disagreements"].append({"round": rn, "direction": "explicit_accept_iprime_not", "target": lv_id, "explicit_classes": det["classes"], "iprime_reading": ip_read,
                                                       "action": "terminated_by_common_rule", "next_proposal_generated": False, "internal_termination": "not_evaluated（終了したので支援処理の内部判定は実行していない）"})
            s["terminated"] = {"reason": reason, "proposal_id": lv_id, "round": rn, "n_proposals": n_att, "n_valid": n_valid, "latest_attempt": pv["proposal_id"] if pv else None}
            self._counts(final_reaction=True)
            self.save(f"{rn}:terminated")
            return
        if n_att >= c["max_proposals"]:
            s["terminated"] = {"reason": "max_proposals_after_final_reaction", "proposal_id": lv_id, "round": rn, "n_proposals": n_att, "n_valid": n_valid, "latest_attempt": pv["proposal_id"] if pv else None}
            self._counts(final_reaction=True)
            self.save(f"{rn}:terminated")
            return
        # ④ 提案（適用済みなら台帳の記録から復元して二重に適用しない）
        nid = f"P{n_att + 1:03d}"
        lv = self.latest_valid()
        apply_key = RL13.sha({"meta": c["meta_base"], "history": self.meta("apply", None, k + 1)["history_sha"], "base": lv_id, "base_state_key": (lv or {}).get("state_key"), "nid": nid})
        applied = [r for r in self.T.ledger.rows if r.get("status") == "applied" and r.get("dialogue") == c["dialogue"] and r.get("method") == c["method"] and r.get("proposal_id") == nid]
        t0 = time.time()
        if applied and applied[-1].get("apply_key") != apply_key:
            self.T.ledger.add({"status": "apply_reuse_rejected", "role": "apply", "call_id": f"apply:{c['dialogue']}:{c['method']}:{nid}", "attempt": 0, "dialogue": c["dialogue"], "method": c["method"], "proposal_id": nid,
                               "apply_key": apply_key, "saved_apply_key": applied[-1].get("apply_key")})
            applied = []
        base_state = lv["state"] if lv else c["initial_state"]
        base_key = (lv or {}).get("state_key") or c.get("initial_state_key")
        if applied:
            prop = dict(applied[-1]["proposal"], from_="ledger_applied_row")
        else:
            if c["method"] == "FH":
                hist = [{"round": f"round{u['round']}", "speaker": u["person"], "text": u["text"]} for u in s["utterances"]]            # 公開の明示反応の欄は渡さない（終了判定にだけ使う）
                inp = FH13.public_input(c["scene"], base_state, hist, self.fh_public_proposals(), k, lv_id or "P000", lv_id)
                r = self.T.send("FH", inp, c["responders"]["FH"], self.meta("FH", None, k), validate=(c.get("validators") or {}).get("FH"))
                s["call_inputs"][f"FH:{rn}"] = r.get("input_sha")
                self._note_final(f"FH:{rn}", r)
                self.tick("transport_fh", t0)
                t1 = time.time()
                prop = c["fh_fn"](base_state, (r["response"] or {}).get("text"), nid, lv_id or "P000", [c["initial_state"]] + [p["state"] for p in s["proposals"] if p.get("state")])
                if "reason" in prop:
                    prop["audit_reason"] = prop.pop("reason")           # 未公開の提案理由は監査用の欄へ（公開履歴・FH の入力へ入れない）
                self.tick("fh_validate_apply", t1)
            else:
                outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw")}
                fails = {uid: {"kind": "technical_failure", "detail": (v.get("error") or {}).get("kind") if isinstance(v.get("error"), dict) else str(v.get("error"))} for uid, v in s["iprime"].items() if v.get("status") == "technical_failure"}
                try:
                    prop = c["support_fn"]([u for u in s["utterances"] if u["text"]], outs, fails, [p for p in s["proposals"] if p["valid"]], k, c["method"], nid)
                except RN.StopRun:
                    raise
                except Exception as e:  # noqa: BLE001  支援処理の例外は技術失敗（実装上の異常と区別するため種類を残す）
                    prop = {"proposal_id": nid, "base_proposal_id": lv_id or "P000", "kind": "technical_failure", "valid": False, "has_layout": False, "state": None, "detail": {"exception": type(e).__name__, "message": str(e)[:200]}}
                self.tick("support_selection", t0)
            cls = classify_proposal19(prop, base_key)
            prop["raw_kind"], prop["class19"] = prop.get("kind"), cls
            if cls == "no_change":                               # 正当な変更なし: 有効な試行。配置は基準案と同じ
                prop.update(kind="no_change", valid=True, has_layout=True, state=prop.get("state") or base_state, state_key=prop.get("state_key") or base_key)
            elif cls in NO_LAYOUT_CLASSES or cls in STOP_CLASSES:
                prop.update(valid=False, has_layout=False, state=None)
            t1 = time.time()
            if prop.get("state") is not None:
                prop["public_quantities"] = c["quantities_fn"](prop["state"])
                prop["image"] = c["render_fn"](prop["state"], nid, prop["public_quantities"])
                prop["public_changes"] = prop.get("ops_text") or c["changes_fn"](prop.get("ops"))
            self.tick("render", t1)
            self.T.ledger.add({"status": "applied", "role": "apply", "call_id": f"apply:{c['dialogue']}:{c['method']}:{nid}", "attempt": 0, "dialogue": c["dialogue"], "method": c["method"], "proposal_id": nid, "proposal": prop,
                               "state_key": prop.get("state_key"), "apply_key": apply_key})
            if c.get("stop_at") == f"{rn}:applied_before_state_append":
                os._exit(19)
        if any(p["proposal_id"] == nid for p in s["proposals"]):
            raise RN.StopRun(f"double_application:{nid}")
        cls = prop.get("class19") or classify_proposal19(prop, base_key)
        it = prop.get("internal_termination")
        if c["method"] != "FH" and isinstance(it, dict) and it.get("would_terminate"):
            s["termination_disagreements"].append({"round": rn, "direction": "iprime_accept_explicit_not", "target": lv_id, "explicit_classes": det["classes"], "iprime_reading": ip_read,
                                                   "action": "continued_normal_proposal" if prop.get("valid") else f"proposal_{cls}", "next_proposal_generated": bool(prop.get("valid")), "next_proposal_id": nid,
                                                   "internal_termination": {"would_terminate": True, "ignored": bool(it.get("ignored"))}})
        act = POLICY19[cls]
        s["attempt_log"].append({"attempt_index": n_att + 1, "proposal_id": nid, "round": rn, "raw_kind": prop.get("raw_kind"), "class": cls, "action": act, "valid": bool(prop.get("valid")), "base": lv_id or "P000"})
        if act.startswith("stop"):
            s["terminated"] = {"reason": STOP_CLASSES[cls], "class": cls, "proposal_id": nid, "round": rn, "detail": prop.get("detail"), "n_proposals": n_att, "n_valid": n_valid, "counted_as_attempt": False,
                               "note": "技術失敗は未完了として数え差し替えない。実装上の異常は無効提案として続行しない"}
            self._counts(final_reaction=False)
            self.save(f"{rn}:terminated")
            return
        s["proposals"].append(prop)
        s["presented"] = nid
        if prop["valid"]:
            s["latest_valid"] = nid
        run_no_layout = 0
        for a in reversed(s["attempt_log"]):
            if a["class"] in NO_LAYOUT_CLASSES:
                run_no_layout += 1
            else:
                break
        if run_no_layout >= c.get("max_consecutive_no_layout", 2):
            s["terminated"] = {"reason": "consecutive_no_layout_attempts", "class": cls, "proposal_id": lv_id, "round": rn, "n_proposals": n_att + 1, "n_valid": n_valid, "n_consecutive": run_no_layout,
                               "note": "配置のない試行が続いた（方式に依らない共通の上限）。最終の反応は取っていない"}
            self._counts(final_reaction=False)
            self.save(f"{rn}:terminated")
            return
        s["round"] = k + 1
        self.save(f"{rn}:proposed")

    def _counts(self, final_reaction):
        super()._counts(final_reaction)
        s = self.state
        cl = [a["class"] for a in s["attempt_log"]]
        s["counts"].update(classes=cl, n_no_layout=sum(1 for x in cl if x in NO_LAYOUT_CLASSES), n_no_change=cl.count("no_change"), n_proposed=cl.count("proposed"), stop_class=(s["terminated"] or {}).get("class"),
                           definition={"proposal_attempt": "1 巡に 1 回の提案の生成（配置のない試行を含む。技術失敗・実装上の異常で止まった試行は数えない）", "transport_retry": "同じ要求の送り直し（1 論理呼び出しにつき最大 2。提案試行には数えない）",
                                       "valid": "配置のある試行（proposed・no_change）", "stop": "全員の明示受容／最大試行の後の最終反応／配置のない試行の連続／技術失敗／実装上の異常／課金不明・上限"})
