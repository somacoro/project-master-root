"""無送信の統合実行処理（pw-runner-v18、開発版・未採用）。実 API は呼ばない（偽の応答関数と模擬台帳だけ）。runner14 は変えない。

runner14 からの差:
  1. 本人役の入力を正式の入力相当にする（公開の発話・提示した案の変更点と配置から数えた数量・物体 ID の一覧・現在の配置図・巡の種類）。
     出力に公開の明示反応の欄（reaction: choice・to）を持つ。choice は accept・conditional_accept・request_change・hold。to は反応の対象の案の ID（公開可能な最小限の欄。開発設定）
  2. I′ の入力に、公開の履歴（context）・公開の物体（objects）・利用可能な項目と編集権限（v15 の語彙）・対象案（最新の有効案）を渡す。技術失敗は空の根拠と区別して支援処理へ渡す
  3. 共通の終了判定（開発設定）: その巡の公開の明示反応だけを読み、最新の有効案への全員の受容で終える（termination18）。旧案への受容・無効な試行への受容・対象のない受容・条件つき受容・保留・変更要求は終了にしない。
     I′ の解釈との不一致は記録だけ。①明示反応で全員受容・I′ では全員受容でない → 共通基準で終了（内部判定は未評価）。②明示反応で全員受容でない・I′ では全員受容 → 通常の次案生成へ進む（止めない・無効案にしない）
  4. FH の未公開の提案理由（reason）は、監査用の欄（audit_reason）に残し、次巡の公開履歴・FH の入力へ入れない
  5. 配置のない試行（無効・合意案なし・技術失敗）の本人役への通知を、方式の名前を含まない文にする。本人役の公開の部分に方式の名前があれば送信の前に止める
  6. 試行の数え方: 提案試行（無効を含む）と有効案を別に数える。第 4 試行の後・第 4 有効案の後の状態を、その巡で終了する場合も含めて保存する
  7. 送信: 試行ごとに予約 → 応答 → 精算を模擬台帳に書く。予約だけで応答の記録がない試行（応答の保存の前の中断）は再開で送り直さず、課金不明として留保して止める。
     課金不明は通算 max_billing_unknown 回で以後の対話を始めない。累積の試行・費用の上限を超える試行は送る前に止める。再開の時、保存した台帳の印（行数・ハッシュ）と今の台帳が合わなければ止める
"""
import base64
import json
import os
import time
from pathlib import Path

from ..consensus_w13 import fh13 as FH13
from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from . import RUNNER18_VERSION

SHARED = RN.SHARED
CHOICES18 = ("accept", "conditional_accept", "request_change", "hold")
METHOD_WORDS18 = ("FH", "ＦＨ", "全履歴", "ベイズ", "等重み", "順位重み", "提案方式", "方式A", "方式B", "方式E", "方式 A", "方式 B", "方式 E", "I′", "pipeline", "LLM")
NOTICE18 = {"no_agreement": "今回は新しい配置の提案がありません（配置は前のままです）", "invalid": "今回の提案は適用できませんでした（配置は前のままです）",
            "technical_failure": "今回は提案を作れませんでした（配置は前のままです）", "no_change": "今回は配置を変えない提案です"}
FH_PUBLIC_KEYS = ("proposal_id", "base_proposal_id", "kind", "valid", "has_layout", "ops", "layout", "notice")       # reason・audit_reason を含めない
REACTION_CLASSES = ("none", "target_missing", "accept_latest_valid", "accept_old_proposal", "accept_invalid_attempt", "accept_unknown_target", "conditional_accept", "hold", "request_change")


def public_notice18(p):
    return None if p.get("kind") == "proposed" else NOTICE18.get(p.get("kind"), "今回の提案は適用できませんでした（配置は前のままです）")


def explicit_row18(u):
    """終了の判定の入力（公開の明示反応の欄だけ）。choice は 4 種。対象のない反応は対象なしのまま（今の案に読み替えない）。"""
    ch = u.get("reaction_choice")
    return {"person": u["person"], "reaction": ch if ch in CHOICES18 else None, "reaction_to": u.get("reaction_to") or None}


def classify_reaction18(row, latest_valid_id, proposals):
    """公開の明示反応 1 件の区分。row: {person, reaction, reaction_to}。"""
    ch, to = row.get("reaction"), row.get("reaction_to")
    if ch not in CHOICES18:
        return "none"
    if ch != "accept":
        return ch
    if not to:
        return "target_missing"
    p = next((x for x in proposals if x["proposal_id"] == to), None)
    if p is None:
        return "accept_unknown_target"
    if not p.get("valid"):
        return "accept_invalid_attempt"
    return "accept_latest_valid" if to == latest_valid_id else "accept_old_proposal"


def termination18(rows, persons, latest_valid_id, proposals):
    """共通の終了判定（開発設定・未採用）。戻り値: (終了の理由 or None, 内訳)。"""
    cls = {r["person"]: classify_reaction18(r, latest_valid_id, proposals) for r in rows}
    det = {"latest_valid": latest_valid_id, "classes": {p: cls.get(p, "none") for p in persons}}
    if latest_valid_id in (None, "P000"):
        return None, dict(det, why="有効な提案がまだない（初期配置への受容では終わらない）")
    if all(cls.get(p) == "accept_latest_valid" for p in persons):
        return "all_explicit_accept", dict(det, why=f"最新の有効案 {latest_valid_id} への全員の明示受容")
    return None, dict(det, why="全員の明示受容ではない（" + ", ".join(f"{p}:{cls.get(p, 'none')}" for p in persons) + "）")


class Transport18(RN.Transport14):
    """Transport14 に、予約と精算・未解決の予約の留保・課金不明の通算・費用の上限・本人役の公開の部分の方式名の検査を足す。行に対話と方式を書く。"""

    def __init__(self, ledger, markers, max_attempts=2, cap=None, budget=None, max_billing_unknown=2, crash=None):
        super().__init__(ledger, markers, max_attempts, cap)
        self.budget = budget or {"cap_usd": None, "price_in": 2.5e-6, "price_out": 10e-6, "max_out": {"P": 1000, "I": 1200, "FH": 1500}, "image_tokens": 3000}
        self.max_billing_unknown = max_billing_unknown
        self.crash = crash or {}
        self.n_sent = 0

    def billing_unknown_total(self):
        return len({r["call_id"] for r in self.ledger.rows if r.get("status") == "billing_unknown"})

    def spent_usd(self):
        return round(sum(float(r.get("settled_usd") or 0) + float(r.get("held_usd") or 0) for r in self.ledger.rows), 8)

    def worst_case(self, role, body):
        chk = RN.for_check(body)
        n_img = json.dumps(chk, ensure_ascii=False).count("sha256:")
        tokens_in = len(json.dumps(chk, ensure_ascii=False).encode("utf-8")) + 64 + self.budget["image_tokens"] * n_img
        return round(tokens_in * self.budget["price_in"] + self.budget["max_out"].get(role, 1500) * self.budget["price_out"], 8), tokens_in

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        tag = {"dialogue": meta.get("dialogue"), "method": meta.get("method"), "round": meta.get("round"), "person": meta.get("person")}
        if role == "P":
            hit = [w for w in METHOD_WORDS18 if w in json.dumps(RN.for_check(body.get("public")), ensure_ascii=False)]
            if hit:
                self.ledger.add(dict(tag, call_id=RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")}), attempt=0, role=role, status="stopped_before_call",
                                     boundary={"method_words18": len(hit)}))
                raise RL13.BoundaryStop(f"{role}: 本人役の公開の部分に方式の名前がある（{len(hit)} 語）")
        chk_body = RN.for_check(body)
        if role == "P":
            # 本人役の自分の私的資料（private）の中の鍵は、鍵名の禁止の対象にしない（正式の入力は private に受け入れ条件の欄を持つ）。公開の部分は検査する。
            # private の中に、他の人物・評価側の目印がないことは別に確かめる
            ptxt = json.dumps(chk_body.get("private"), ensure_ascii=False)
            other = [f"{q}:{len(m)}" for q, ms in self.markers.items() if q != self_person for m in ms if m and m in ptxt]
            b = RL13.check(role, dict(chk_body, private={"own_private_sha": RL13.sha(chk_body.get("private"))}), self.markers, self_person)
            b = dict(b, input_sha=RL13.sha(chk_body), private_marker_hits=b["private_marker_hits"] + other, ok=b["ok"] and not other)
        else:
            b = RL13.check(role, chk_body, self.markers, self_person)
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        if not b["ok"]:
            bd = {k: b[k] for k in ("extra_keys", "denied_keys", "private_marker_hits", "method_markers")}
            self.ledger.add(dict(tag, call_id=call_id, attempt=0, role=role, status="stopped_before_call", input_sha=b["input_sha"], boundary=bd))
            raise RL13.BoundaryStop(f"{role}: 境界の検査に不合格（{ {k: len(v) for k, v in bd.items()} }）")
        rk = RL13.reuse_key(meta, b["input_sha"])
        prev = self.ledger.ok_row(call_id)
        if prev is not None:
            if prev.get("reuse_key") == rk:
                self.ledger.add(dict(tag, call_id=call_id, attempt=prev["attempt"], role=role, status="replayed", input_sha=b["input_sha"], reuse_key=rk, response=prev.get("response")))
                return {"status": "replayed", "response": prev.get("response"), "attempts": 0, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"]}
            self.ledger.add(dict(tag, call_id=call_id, attempt=0, role=role, status="reuse_rejected", input_sha=b["input_sha"], reuse_key=rk, saved_reuse_key=prev.get("reuse_key")))
        mine = [r for r in self.ledger.rows if r.get("call_id") == call_id]
        if any(r["status"] == "billing_unknown" for r in mine):
            self.ledger.add(dict(tag, call_id=call_id, attempt=0, role=role, status="blocked_billing_unknown", input_sha=b["input_sha"], reuse_key=rk))
            raise RN.StopRun("billing_unknown_pending")
        res = [r for r in mine if r["status"] == "reserved"]
        closed = {r.get("attempt") for r in mine if r["status"] in ("ok", "no_output", "invalid_output", "billing_unknown")}
        open_res = [r for r in res if r.get("attempt") not in closed]
        if open_res:                                              # 予約だけで応答の記録がない（応答の保存の前の中断）。送ったかどうかが分からないので送り直さない
            r0 = open_res[-1]
            self.ledger.add(dict(tag, call_id=call_id, attempt=r0["attempt"], role=role, status="billing_unknown", input_sha=b["input_sha"], reuse_key=rk, held_usd=r0.get("reserved_usd"), why="unresolved_reservation_on_resume"))
            raise RN.StopRun("billing_unknown_unresolved_reservation")
        done = sum(1 for r in mine if r["status"] in ("no_output", "invalid_output") and r.get("reuse_key") == rk)
        wc, tokens_in = self.worst_case(role, body)
        for a in range(done + 1, self.max_attempts + 1):
            if self.cap is not None and self.n_attempts() >= self.cap:
                self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="cap_reached", input_sha=b["input_sha"], reuse_key=rk, n_attempts=self.n_attempts()))
                raise RN.StopRun(f"cap_reached:{self.n_attempts()}")
            if self.budget.get("cap_usd") is not None and self.spent_usd() + wc > self.budget["cap_usd"] + 1e-12:
                self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="budget_cap_reached", input_sha=b["input_sha"], reuse_key=rk, spent_usd=self.spent_usd(), next_worst_case_usd=wc))
                raise RN.StopRun("budget_cap_reached")
            self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="reserved", input_sha=b["input_sha"], reuse_key=rk, reserved_usd=wc, input_tokens_bound=tokens_in))
            self.n_sent += 1
            if self.crash.get("point") == "after_reserve" and self.crash.get("role") == role and self.n_sent >= self.crash.get("nth", 1):
                os._exit(21)                                       # 試験用: 予約の後・送信の前後が分からない中断
            resp = responder(body, a)
            if self.crash.get("point") == "after_response_before_ledger" and self.crash.get("role") == role and self.n_sent >= self.crash.get("nth", 1):
                os._exit(22)                                       # 試験用: 応答を受けた後・台帳に書く前の中断
            if isinstance(resp, dict) and resp.get("billing_unknown"):
                self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="billing_unknown", input_sha=b["input_sha"], reuse_key=rk, held_usd=wc))
                raise RN.StopRun("billing_unknown")
            settle = round(tokens_in * self.budget["price_in"] + (len(json.dumps(resp, ensure_ascii=False).encode("utf-8")) if resp is not None else 0) * self.budget["price_out"], 8)
            if resp is None:
                self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="no_output", input_sha=b["input_sha"], reuse_key=rk, settled_usd=settle))
                continue
            err = validate(resp) if validate else None
            if err:
                self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="invalid_output", input_sha=b["input_sha"], reuse_key=rk, error=str(err)[:200], response=resp, settled_usd=settle))
                continue
            self.ledger.add(dict(tag, call_id=call_id, attempt=a, role=role, status="ok", input_sha=b["input_sha"], reuse_key=rk, response=resp, settled_usd=settle, usage_source="mock_estimate"))
            return {"status": "ok", "response": resp, "attempts": a, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"]}
        self.ledger.add(dict(tag, call_id=call_id, attempt=self.max_attempts, role=role, status="technical_failure", input_sha=b["input_sha"], reuse_key=rk))
        return {"status": "technical_failure", "response": None, "attempts": self.max_attempts, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"]}


def ledger_mark(rows):
    return {"n_rows": len(rows), "sha": RL13.sha(rows)}


class Runner18(RN.Runner14):
    """一つの対話（v18）。cfg は Runner14 の鍵に加えて:
    vocab15（I′ v15 以降の語彙）, scopes（公開の範囲の定義）, quantities_fn（fn(state_json) → 公開の数量）, objects_fn（fn(state_json) → 公開の物体の一覧）, iprime（{version, origin}）,
    support_fn（fn(utts, outs, failures, proposals, k, method, nid) → 提案）, checkpoint_after（既定 4）。"""

    def __init__(self, cfg, transport):
        super().__init__(cfg, transport)
        s = self.state
        if s.get("version") == RN.RUNNER14_VERSION and s.get("resumed", 0) == 0 and not s["utterances"]:
            s["version"] = RUNNER18_VERSION
        for k, v in (("termination_disagreements", []), ("ledger_mark", None), ("counts", {}), ("call_inputs", {})):
            s.setdefault(k, v)
        self.stop_before_start = None
        if s.get("resumed", 0) > 0 and s.get("ledger_mark"):
            m = s["ledger_mark"]
            rows = self.T.ledger.rows
            if len(rows) < m["n_rows"] or RL13.sha(rows[:m["n_rows"]]) != m["sha"]:
                self.stop_before_start = "ledger_mismatch:保存した台帳の印より前の行が変わった・欠けた"
            elif any(r.get("dialogue") not in (None, cfg["dialogue"]) for r in rows[m["n_rows"]:]):
                self.stop_before_start = "ledger_mismatch:印より後に別の対話の行がある"
        if self.T.billing_unknown_total() >= self.T.max_billing_unknown and not s["utterances"]:
            self.stop_before_start = "billing_unknown_limit"

    def save(self, phase):
        self.state["ledger_mark"] = ledger_mark(self.T.ledger.rows)
        super().save(phase)

    def run(self, max_rounds=40):
        if self.stop_before_start and self.state["terminated"] is None:
            self.state["terminated"] = {"reason": self.stop_before_start.split(":")[0], "detail": self.stop_before_start, "round": self.state["round"], "sent_after_stop": 0}
            RN.atomic_write(self.path, dict(self.state, phase="stopped_before_start"))
            return self.state
        return super().run(max_rounds)

    # ------------------------------------------------------------ 公開の情報
    def latest_valid(self):
        return next((p for p in self.state["proposals"] if p["proposal_id"] == self.state["latest_valid"]), None)

    def shown_state(self):
        lv = self.latest_valid()
        return lv["state"] if lv else self.c["initial_state"]

    def public_proposals(self):
        out, nv = [], 0
        for i, p in enumerate(self.state["proposals"], 1):
            nv += int(bool(p["valid"]))
            out.append({"proposal_id": p["proposal_id"], "attempt_index": i, "valid": p["valid"], "notice": public_notice18(p), "changes": p.get("public_changes"), "quantities": p.get("public_quantities")})
        return out

    def public_view(self, k):
        lv = self.latest_valid()
        hist = [{"speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in self.state["utterances"] if u["round"] < k]
        if lv is not None and lv.get("image"):
            row = lv["image"]
            b = self.c["image_bytes_fn"](row)
            if RN.sha_b(b) != row["sha256"] or row["state_key"] != lv["state_key"]:
                raise RN.StopRun(f"image_mismatch:{lv['proposal_id']}")
            img = {"label": f"全員に見えている現在の配置図（{lv['proposal_id']}）", "png_base64": base64.b64encode(b).decode("ascii"), "sha256": row["sha256"], "image_id": row.get("image_id")}
        else:
            ii = self.c["initial_image"]
            b = self.c["image_bytes_fn"](ii)
            if RN.sha_b(b) != ii["sha256"]:
                raise RN.StopRun("image_mismatch:P000")
            img = {"label": "全員に見えている現在の配置図（初期の配置 P000）", "png_base64": base64.b64encode(b).decode("ascii"), "sha256": ii["sha256"], "image_id": ii.get("image_id")}
        pv = self.presented()
        la = None if pv is None else {"proposal_id": pv["proposal_id"], "valid": pv["valid"], "notice": public_notice18(pv)}
        return {"scene": self.c["public_scene"], "utterances": hist, "proposals": self.public_proposals(), "current_proposal_id": lv["proposal_id"] if lv else "P000", "latest_attempt": la,
                "objects": self.c["objects_fn"](self.shown_state()), "quantities_now": self.c["quantities_fn"](self.shown_state()), "image": img,
                "turn": {"kind": "opening" if k == 0 else "reaction", "proposal_index": len(self.state["proposals"])}}

    def fh_public_proposals(self):
        return [{k_: (public_notice18(p) if k_ == "notice" else v) for k_, v in p.items() if k_ in FH_PUBLIC_KEYS} for p in self.state["proposals"]]

    # ------------------------------------------------------------ 一巡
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
            body = RL13.persona_input(p, c["private"][p], self.public_view(k))
            r = self.T.send("P", body, c["responders"]["P"], self.meta("P", p, k, shared), self_person=p, validate=(c.get("validators") or {}).get("P"))
            resp = r["response"] or {}
            rx = resp.get("reaction") or {}
            s["utterances"].append({"utterance_id": uid, "person": p, "round": k, "text": resp.get("utterance"), "reaction_choice": rx.get("choice") if k > 0 else None, "reaction_to": rx.get("to") if k > 0 else None,
                                    "about": lv_id or "P000", "latest_attempt": pv["proposal_id"] if pv else None, "status": r["status"]})
            s["call_inputs"][f"P:{uid}"] = r.get("input_sha")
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
                    s["iprime"][u["utterance_id"]] = {"raw": None, "status": "no_utterance", "error": None, "base": base}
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
                s["iprime"][u["utterance_id"]] = {"raw": raw if not perr else None, "status": "technical_failure" if perr else r["status"], "error": perr, "base": base, "n_context": len(ctx), "context_truncated": n_trunc, "n_objects": len(objs),
                                                  "iprime_version": (c.get("iprime") or {}).get("version"), "output_origin": (c.get("iprime") or {}).get("origin"), "transport_status": r["status"]}
                s["call_inputs"][f"I:{u['utterance_id']}"] = r.get("input_sha")
                self.save(f"{rn}:I:{u['person']}")
        self.tick("iprime", t0)
        # ③ 共通の終了判定（公開の明示反応だけ）と、I′ の読みとの比較（記録だけ）
        prev_valid = labels[-2] if len(labels) >= 2 else None
        rows = [explicit_row18(u) for u in s["utterances"] if u["round"] == k]
        ip_read = {}
        for u in [u for u in s["utterances"] if u["round"] == k]:
            ip = s["iprime"].get(u["utterance_id"])
            if ip is not None and lv_id:
                ev = json.loads(ip["raw"]).get("evidence") if ip.get("raw") else None
                rd = list(RN.reaction14(ev, lv_id, prev_valid, labels)) if ev is not None else [ip["status"], None]
                s["reactions"][u["utterance_id"]] = {"iprime_reading": rd}
                ip_read[u["person"]] = rd
        reason, det = termination18(rows, c["persons"], lv_id, s["proposals"])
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
        if applied:
            prop = dict(applied[-1]["proposal"], from_="ledger_applied_row")
        else:
            base_state = lv["state"] if lv else c["initial_state"]
            if c["method"] == "FH":
                hist = [{"round": f"round{u['round']}", "speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in s["utterances"]]
                inp = FH13.public_input(c["scene"], base_state, hist, self.fh_public_proposals(), k, lv_id or "P000", lv_id)
                r = self.T.send("FH", inp, c["responders"]["FH"], self.meta("FH", None, k), validate=(c.get("validators") or {}).get("FH"))
                s["call_inputs"][f"FH:{rn}"] = r.get("input_sha")
                self.tick("transport_fh", t0)
                t1 = time.time()
                prop = c["fh_fn"](base_state, (r["response"] or {}).get("text"), nid, lv_id or "P000", [c["initial_state"]] + [p["state"] for p in s["proposals"] if p.get("state")])
                if "reason" in prop:
                    prop["audit_reason"] = prop.pop("reason")           # 未公開の提案理由は監査用の欄へ（公開履歴・FH の入力へ入れない）
                self.tick("fh_validate_apply", t1)
            else:
                outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw")}
                fails = {uid: {"kind": "technical_failure", "detail": (v.get("error") or {}).get("kind") if isinstance(v.get("error"), dict) else str(v.get("error"))} for uid, v in s["iprime"].items() if v.get("status") == "technical_failure"}
                prop = c["support_fn"]([u for u in s["utterances"] if u["text"]], outs, fails, [p for p in s["proposals"] if p["valid"]], k, c["method"], nid)
                self.tick("support_selection", t0)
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
        it = prop.get("internal_termination")
        if c["method"] != "FH" and isinstance(it, dict) and it.get("would_terminate"):
            s["termination_disagreements"].append({"round": rn, "direction": "iprime_accept_explicit_not", "target": lv_id, "explicit_classes": det["classes"], "iprime_reading": ip_read,
                                                   "action": "continued_normal_proposal" if prop.get("valid") else f"proposal_{prop.get('kind')}", "next_proposal_generated": bool(prop.get("valid")), "next_proposal_id": nid,
                                                   "internal_termination": {"would_terminate": True, "ignored": bool(it.get("ignored"))}})
        if prop["kind"] == "technical_failure" or (c["method"] != "FH" and not prop["valid"]):
            s["terminated"] = {"reason": prop["kind"], "proposal_id": nid, "round": rn, "detail": prop.get("detail"), "n_proposals": n_att, "n_valid": n_valid}
            self._counts(final_reaction=False)
            self.save(f"{rn}:terminated")
            return
        s["proposals"].append(prop)
        s["presented"] = nid
        if prop["valid"]:
            s["latest_valid"] = nid
        s["round"] = k + 1
        self.save(f"{rn}:proposed")

    def _counts(self, final_reaction):
        s = self.state
        s["counts"] = {"n_attempts": len(s["proposals"]), "n_valid": sum(1 for p in s["proposals"] if p["valid"]), "n_invalid_attempts": sum(1 for p in s["proposals"] if not p["valid"]),
                       "kinds": [p["kind"] for p in s["proposals"]], "final_reaction_collected": final_reaction, "max_proposals": self.c["max_proposals"],
                       "early_termination": bool(s["terminated"] and s["terminated"]["reason"] == "all_explicit_accept" and len(s["proposals"]) < self.c["max_proposals"]),
                       "fourth_attempt": s["proposals"][3]["proposal_id"] if len(s["proposals"]) >= 4 else None,
                       "fourth_valid": ([p["proposal_id"] for p in s["proposals"] if p["valid"]] + [None] * 4)[3]}
