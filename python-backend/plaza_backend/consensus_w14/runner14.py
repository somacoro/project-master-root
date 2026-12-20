"""無送信の統合実行処理（pw-runner-v14、開発版・未採用）。実 API は呼ばない（偽の応答関数だけ）。

一つの対話を、本人役 → （A・B・E だけ）I′ → 終了判定 → 提案（A・B・E は pipeline14、FH は fh13 の入力と検証）→ 適用 → 公開配置図 → 次の巡の反応 … の順に進める。
  ・全員が一巡話した後に最初の提案（P001）。提案は最大 max_proposals 案（P000 を数えない。初案込み）。最終案への反応を取ってから終える
  ・終了の判定（支援側・全方式で共通）: 本人役の出力の公開の明示反応の欄（choice・to。段階B の公開の反応ボタンと同じ考え方）だけを読み、
    fh13.termination と同じ規則（直前に提示した最新の有効案への全員の明示受容）で判定する。発話の本文・I′ の出力は終了の判定に使わない。
    このため FH の対話では I′ を呼ばない（I′ は A・B・E の支援処理の解釈だけ）。I′ による反応の読み（reaction14）は比較用に記録する
  ・最初の公開発話（本人役）は同じ場面・反復の FH・A・B・E で、その I′ の解釈は A・B・E で共有する（呼び出しの方式の欄を shared にして保存応答を再生）
  ・巡ごとに状態を書き出す（一時ファイルから置き換え）。再開では、完了した呼び出しを一時台帳から再生し、適用済みの提案は台帳の applied の行から復元する
  ・同じ提案の二重の適用を防ぐ（applied の行は提案 ID ごとに一つ。状態に同じ提案 ID が二度入ったら停止）
  ・試行の累積と上限は一時台帳の行から数える（再起動しても保たれる）。課金不明を模した応答は再試行せず停止
提示画像は render14 で確定配置から作り、本人役の本文に PNG（base64）で入れる前に、画像の記録と今の確定配置を照合する。
"""
import base64
import hashlib
import json
import os
import time
from pathlib import Path

from ..consensus_w13 import fh13 as FH13
from ..consensus_w13 import roles13 as RL13
from . import iprime14 as IP14

RUNNER14_VERSION = "pw-runner-v14"
SHARED = "shared"
CHOICES = ("accept", "request_change", "hold")
ATTEMPT_STATUSES = ("ok", "no_output", "invalid_output", "billing_unknown")
REQ_TYPES = ("op_request", "restore_request", "wish", "withdrawal", "conditional_concession", "importance_comparison", "situational_priority", "tolerance", "not_required")


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def atomic_write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def for_check(body):
    """境界の検査用の写し。画像の base64 はハッシュに置き換える（画像の中身は画像の記録のハッシュと照合する。base64 の文字列への語の部分一致の誤検出を避ける）。"""
    if isinstance(body, dict):
        return {k: (f"sha256:{sha_b(v.encode('ascii'))}" if k == "png_base64" and isinstance(v, str) else for_check(v)) for k, v in body.items()}
    if isinstance(body, list):
        return [for_check(x) for x in body]
    return body


class StopRun(Exception):
    pass


class Transport14(RL13.FakeTransport):
    """roles13.FakeTransport に、累積の試行の上限・課金不明の停止を足す。累積は一時台帳の行から数える（再起動で保たれる）。"""

    def __init__(self, ledger, markers, max_attempts=2, cap=None):
        super().__init__(ledger, markers, max_attempts)
        self.cap = cap

    def n_attempts(self):
        return sum(1 for r in self.ledger.rows if r["status"] in ATTEMPT_STATUSES and r.get("attempt", 0) >= 1)

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        """validate(応答) → 誤りの文字列 or None。形の誤った応答は invalid_output として残し、次の試行へ（試行数に数える）。"""
        b = RL13.check(role, for_check(body), self.markers, self_person)
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        if not b["ok"]:
            bd = {k: b[k] for k in ("extra_keys", "denied_keys", "private_marker_hits", "method_markers")}
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "stopped_before_call", "input_sha": b["input_sha"], "boundary": bd,
                             "meta": {k: meta.get(k) for k in ("dialogue", "method", "round", "person")}})
            raise RL13.BoundaryStop(f"{role}: 境界の検査に不合格（{bd}）")
        rk = RL13.reuse_key(meta, b["input_sha"])
        prev = self.ledger.ok_row(call_id)
        if prev is not None:
            if prev.get("reuse_key") == rk:
                self.ledger.add({"call_id": call_id, "attempt": prev["attempt"], "role": role, "status": "replayed", "input_sha": b["input_sha"], "reuse_key": rk, "response": prev.get("response")})
                return {"status": "replayed", "response": prev.get("response"), "attempts": 0, "call_id": call_id, "reuse_key": rk}
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "reuse_rejected", "input_sha": b["input_sha"], "reuse_key": rk, "saved_reuse_key": prev.get("reuse_key")})
        if any(r["call_id"] == call_id and r["status"] == "billing_unknown" for r in self.ledger.rows):
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "blocked_billing_unknown", "input_sha": b["input_sha"], "reuse_key": rk})
            raise StopRun("billing_unknown_pending")                      # 課金不明の呼び出しは、利用者の確認なしに自動で再試行しない
        done = sum(1 for r in self.ledger.rows if r["call_id"] == call_id and r["status"] in ("no_output", "invalid_output") and r.get("reuse_key") == rk)
        for a in range(done + 1, self.max_attempts + 1):
            if self.cap is not None and self.n_attempts() >= self.cap:
                self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "cap_reached", "input_sha": b["input_sha"], "reuse_key": rk, "n_attempts": self.n_attempts()})
                raise StopRun(f"cap_reached:{self.n_attempts()}")
            resp = responder(body, a)
            if isinstance(resp, dict) and resp.get("billing_unknown"):
                self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "billing_unknown", "input_sha": b["input_sha"], "reuse_key": rk})
                raise StopRun("billing_unknown")
            if resp is None:
                self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "no_output", "input_sha": b["input_sha"], "reuse_key": rk})
                continue
            err = validate(resp) if validate else None
            if err:
                self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "invalid_output", "input_sha": b["input_sha"], "reuse_key": rk, "error": str(err)[:200], "response": resp})
                continue
            self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "ok", "input_sha": b["input_sha"], "reuse_key": rk, "response": resp})
            return {"status": "ok", "response": resp, "attempts": a, "call_id": call_id, "reuse_key": rk}
        self.ledger.add({"call_id": call_id, "attempt": self.max_attempts, "role": role, "status": "technical_failure", "input_sha": b["input_sha"], "reuse_key": rk})
        return {"status": "technical_failure", "response": None, "attempts": self.max_attempts, "call_id": call_id, "reuse_key": rk}


def explicit_row(u, presented_id):
    """終了の判定の入力（公開の明示反応の欄だけ）。対象のない反応は対象不明として扱う（今の提示案に読み替えない）。"""
    ch = u.get("reaction_choice")
    to = u.get("reaction_to")
    return {"person": u["person"], "reaction": ch if ch in CHOICES else None, "reaction_to": to if to else ("(対象不明)" if ch else None)}


def reaction14(evidence, presented_id, previous_id, labels):
    """比較用: I′ の根拠（構造化出力）から、最新の提示案への反応を読む（支援側の読み。終了の判定には使わない）。"""
    def tgt(e):
        ref = e.get("proposal_ref") or {}
        r = ref.get("reference")
        if r == "current":
            return presented_id
        if r == "previous":
            return previous_id
        if r == "named":
            return ref.get("label") if ref.get("label") in labels else None
        return None
    acc = [tgt(e) for e in evidence if e.get("type") == "acceptance"]
    blocks = [(e.get("type"), tgt(e)) for e in evidence if e.get("type") in ("conditional_acceptance", "hold", "revise_request")]
    reqs = [e.get("type") for e in evidence if e.get("type") in REQ_TYPES]
    if presented_id in acc:
        if any(t == presented_id for _, t in blocks) or reqs:
            return "accept_with_request", presented_id
        if any(t is None for _, t in blocks):
            return "reaction_target_unresolved", None
        return "accept", presented_id
    if blocks:
        k, t = blocks[0]
        return {"conditional_acceptance": "conditional_accept", "hold": "hold", "revise_request": "revise"}[k], t
    if any(a is None for a in acc):
        return "accept_target_unresolved", None
    if acc:
        return "accept_other_proposal", acc[0]
    if reqs:
        return "request", None
    return "none", None


class Runner14:
    """一つの対話。cfg の鍵:
    dialogue（場面・反復の ID。FH・A・B・E で同じ）, method（A・B・E・FH）, persons, scene, initial_state, public_scene, vocab14, private（{人物: 私的資料}）,
    responders（{"P", "I", "FH"}: fn(body, attempt)）, support_fn（fn(utts, outs, proposals, k, method, nid) → 提案）, fh_fn（fn(base_state, 応答本文, nid, 基準案 ID, 提示済みの配置) → 提案）,
    render_fn（fn(state_json, nid) → 画像の記録）, image_bytes_fn（fn(画像の記録) → bytes）, initial_image, store, max_proposals, meta_base, stop_at（試験用の中断点）。"""

    def __init__(self, cfg, transport):
        self.c, self.T = cfg, transport
        self.use_iprime = cfg["method"] != "FH"
        self.path = Path(cfg["store"]) / f"{cfg['dialogue']}_{cfg['method']}_state.json"
        self.timing = {}
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
            self.state["resumed"] += 1
        else:
            self.state = {"version": RUNNER14_VERSION, "dialogue": cfg["dialogue"], "method": cfg["method"], "round": 0, "utterances": [], "iprime": {}, "reactions": {}, "proposals": [],
                          "presented": None, "latest_valid": None, "terminated": None, "checkpoints": [], "phase": "start", "resumed": 0, "termination_checks": []}

    def tick(self, stage, t0):
        self.timing[stage] = round(self.timing.get(stage, 0.0) + time.time() - t0, 4)

    def save(self, phase):
        if self.c.get("stop_at") == "before:" + phase:
            os._exit(18)                                                     # 試験用: 応答・適用は台帳にあるが、状態を書く前の中断
        self.state["phase"] = phase
        self.state["timing_sec"] = self.timing
        atomic_write(self.path, self.state)
        if self.c.get("stop_at") == phase:
            os._exit(17)                                                     # 試験用: 状態を書いた直後の中断

    def meta(self, role, person, k, shared=False):
        m = dict(self.c["meta_base"], role=role, dialogue=self.c["dialogue"], method=SHARED if shared else self.c["method"], round=k, person=person, call_no=1)
        m["history_sha"] = RL13.sha([(u["person"], u["text"], u.get("reaction_choice"), u.get("reaction_to")) for u in self.state["utterances"] if u["round"] < k])
        pv = self.presented()
        m["base_layout_key"] = pv["state_key"] if pv and pv.get("state_key") else (pv["proposal_id"] if pv else "P000")
        return m

    def presented(self):
        pid = self.state["presented"]
        return next((p for p in self.state["proposals"] if p["proposal_id"] == pid), None)

    def public_view(self, k):
        """本人役の公開情報（場面・公開の履歴・提示した案の一覧・今の配置図）。方式名・内部記録・他の方式の案は入れない。"""
        pv = self.presented()
        hist = [{"speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in self.state["utterances"] if u["round"] < k]
        props = [{"proposal_id": p["proposal_id"], "valid": p["valid"], "notice": p.get("notice")} for p in self.state["proposals"]]
        lv = next((p for p in self.state["proposals"] if p["proposal_id"] == self.state["latest_valid"]), None)
        shown = lv if lv is not None else None
        if shown is not None and shown.get("image"):
            b = self.c["image_bytes_fn"](shown["image"])
            if sha_b(b) != shown["image"]["sha256"] or shown["image"]["state_key"] != shown["state_key"]:
                raise StopRun(f"image_mismatch:{shown['proposal_id']}")
            img = {"label": f"全員に見えている現在の配置図（{shown['proposal_id']}）", "png_base64": base64.b64encode(b).decode("ascii"), "sha256": shown["image"]["sha256"]}
        else:
            ii = self.c["initial_image"]
            b = self.c["image_bytes_fn"](ii)
            if sha_b(b) != ii["sha256"]:
                raise StopRun("image_mismatch:P000")
            img = {"label": "全員に見えている現在の配置図（初期の配置 P000）", "png_base64": base64.b64encode(b).decode("ascii"), "sha256": ii["sha256"]}
        return {"scene": self.c["public_scene"], "history": hist, "proposals": props, "current_proposal_id": pv["proposal_id"] if pv else "P000",
                "current_notice": pv.get("notice") if pv else None, "image": img, "turn": "opening" if k == 0 else "reaction"}

    def run(self, max_rounds=40):
        s = self.state
        try:
            while s["terminated"] is None and s["round"] < max_rounds:
                self.round(s["round"])
        except StopRun as e:
            s["terminated"] = {"reason": str(e).split(":")[0], "detail": str(e), "round": s["round"]}
            self.save("stopped")
        except RL13.BoundaryStop as e:
            s["terminated"] = {"reason": "boundary_stop", "detail": str(e)[:300], "round": s["round"]}
            self.save("stopped")
        return s

    def round(self, k):
        s, c = self.state, self.c
        rn = f"round{k}"
        shared = k == 0
        pv = self.presented()
        # ① 本人役（発話と公開の明示反応の欄）
        t0 = time.time()
        for p in c["persons"]:
            uid = f"{rn}-{p}"
            if any(u["utterance_id"] == uid for u in s["utterances"]):
                continue
            body = RL13.persona_input(p, c["private"][p], self.public_view(k))
            r = self.T.send("P", body, c["responders"]["P"], self.meta("P", p, k, shared), self_person=p, validate=(c.get("validators") or {}).get("P"))
            resp = r["response"] or {}
            rx = resp.get("reaction") or {}
            s["utterances"].append({"utterance_id": uid, "person": p, "round": k, "text": resp.get("utterance"), "reaction_choice": rx.get("choice") if k > 0 else None,
                                    "reaction_to": rx.get("to") if k > 0 else None, "about": pv["proposal_id"] if pv else None, "status": r["status"]})
            self.save(f"{rn}:P:{p}")
        self.tick("persona", t0)
        # ② I′（A・B・E だけ）
        t0 = time.time()
        labels = [p["proposal_id"] for p in s["proposals"]]
        if self.use_iprime:
            for u in [u for u in s["utterances"] if u["round"] == k]:
                if u["utterance_id"] in s["iprime"] or not u["text"]:
                    continue
                base = pv["proposal_id"] if pv else "P000"
                pay = IP14.build_user_payload14(u["text"], u["person"], base, c["vocab14"], ["P000"] + labels, [], [])
                IP14.check_payload14(pay)
                body = RL13.iprime_input(u["text"], u["person"], base, pay, ["P000"] + labels, [])
                r = self.T.send("I", body, c["responders"]["I"], self.meta("I", u["person"], k, shared), validate=(c.get("validators") or {}).get("I"))
                raw = (r["response"] or {}).get("text")
                parsed, perr = IP14.parse14(raw)
                s["iprime"][u["utterance_id"]] = {"raw": raw, "status": "technical_failure" if perr else r["status"], "error": perr}
                self.save(f"{rn}:I:{u['person']}")
        self.tick("iprime", t0)
        # ③ 終了の判定（公開の明示反応の欄だけ。全方式で同じ）
        prev_id = s["proposals"][-2]["proposal_id"] if len(s["proposals"]) >= 2 else None
        rows = []
        for u in [u for u in s["utterances"] if u["round"] == k]:
            rows.append(explicit_row(u, pv["proposal_id"] if pv else None))
            ip = s["iprime"].get(u["utterance_id"])
            if ip is not None and pv is not None:
                ev = json.loads(ip["raw"]).get("evidence") if ip.get("raw") and not ip.get("error") else None
                s["reactions"][u["utterance_id"]] = {"iprime_reading": list(reaction14(ev, pv["proposal_id"], prev_id, labels)) if ev is not None else ["technical_failure", None]}
        reason, det = FH13.termination(rows, c["persons"], pv, s["proposals"])
        s["termination_checks"].append({"round": rn, "presented": pv["proposal_id"] if pv else None, "rows": rows, "terminate": reason, "why": det.get("why")})
        if reason:
            s["terminated"] = {"reason": reason, "proposal_id": pv["proposal_id"], "round": rn, "n_proposals": len(s["proposals"])}
            self.save(f"{rn}:terminated")
            return
        n_prop = len(s["proposals"])
        if n_prop == c.get("checkpoint_after", 4) and not any(cp["after"] == pv["proposal_id"] for cp in s["checkpoints"]):
            cp = self.path.with_name(self.path.stem + f"_checkpoint_{pv['proposal_id']}.json")
            s["checkpoints"].append({"after": pv["proposal_id"], "path": cp.name, "round": rn})
            atomic_write(cp, s)
        if n_prop >= c["max_proposals"]:
            s["terminated"] = {"reason": "max_proposals_after_final_reaction", "proposal_id": pv["proposal_id"] if pv else None, "round": rn, "n_proposals": n_prop}
            self.save(f"{rn}:terminated")
            return
        # ④ 提案（適用済みなら台帳の記録から復元して二重に適用しない）
        nid = f"P{n_prop + 1:03d}"
        apply_key = RL13.sha({"meta": self.c["meta_base"], "history": self.meta("apply", None, k + 1)["history_sha"], "base": s["latest_valid"], "base_state_key": (pv or {}).get("state_key"), "nid": nid})
        applied = [r for r in self.T.ledger.rows if r.get("status") == "applied" and r.get("dialogue") == c["dialogue"] and r.get("method") == c["method"] and r.get("proposal_id") == nid]
        t0 = time.time()
        if applied and applied[-1].get("apply_key") != apply_key:
            self.T.ledger.add({"status": "apply_reuse_rejected", "role": "apply", "call_id": f"apply:{c['dialogue']}:{c['method']}:{nid}", "attempt": 0, "dialogue": c["dialogue"], "method": c["method"],
                               "proposal_id": nid, "apply_key": apply_key, "saved_apply_key": applied[-1].get("apply_key")})
            applied = []
        if applied:
            prop = dict(applied[-1]["proposal"], from_="ledger_applied_row")
        else:
            if c["method"] == "FH":
                hist = [{"round": f"round{u['round']}", "speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in s["utterances"]]
                lv = next((p for p in s["proposals"] if p["proposal_id"] == s["latest_valid"]), None)
                base_state = lv["state"] if lv else c["initial_state"]
                pub_props = [{k_: v for k_, v in p.items() if k_ in ("proposal_id", "base_proposal_id", "kind", "valid", "has_layout", "ops", "layout", "notice", "reason")} for p in s["proposals"]]
                inp = FH13.public_input(c["scene"], base_state, hist, pub_props, k, pv["proposal_id"] if pv else "P000", s["latest_valid"])
                r = self.T.send("FH", inp, c["responders"]["FH"], self.meta("FH", None, k), validate=(c.get("validators") or {}).get("FH"))
                self.tick("transport_fh", t0)
                t1 = time.time()
                prop = c["fh_fn"](base_state, (r["response"] or {}).get("text"), nid, s["latest_valid"] or "P000", [c["initial_state"]] + [p["state"] for p in s["proposals"] if p.get("state")])
                self.tick("fh_validate_apply", t1)
            else:
                outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw") and not v.get("error")}
                prop = c["support_fn"]([u for u in s["utterances"] if u["text"]], outs, [p for p in s["proposals"] if p["valid"]], k, c["method"], nid)
                self.tick("support_selection", t0)
            t1 = time.time()
            if prop.get("state") is not None:
                prop["image"] = c["render_fn"](prop["state"], nid)
            self.tick("render", t1)
            self.T.ledger.add({"status": "applied", "role": "apply", "call_id": f"apply:{c['dialogue']}:{c['method']}:{nid}", "attempt": 0, "dialogue": c["dialogue"], "method": c["method"],
                               "proposal_id": nid, "proposal": prop, "state_key": prop.get("state_key"), "apply_key": apply_key})
            if c.get("stop_at") == f"{rn}:applied_before_state_append":
                os._exit(19)                                                 # 試験用: 適用（台帳の applied の行）の後、状態に入れる前の中断
        if any(p["proposal_id"] == nid for p in s["proposals"]):
            raise StopRun(f"double_application:{nid}")
        if prop["kind"] == "technical_failure" or (c["method"] != "FH" and not prop["valid"]):
            s["terminated"] = {"reason": prop["kind"], "proposal_id": nid, "round": rn, "detail": prop.get("detail"), "n_proposals": n_prop}
            self.save(f"{rn}:terminated")
            return
        s["proposals"].append(prop)
        s["presented"] = nid
        if prop["valid"]:
            s["latest_valid"] = nid
        s["round"] = k + 1
        self.save(f"{rn}:proposed")
