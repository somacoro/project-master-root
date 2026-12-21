"""無送信の統合実行処理（pw-runner-v20、開発版・未採用）。実 API は呼ばない（偽の応答関数と模擬台帳だけ）。runner19 は変えない。

runner19 からの差（依頼【2】・【7】）:
  1. 本人役の出力の検査（v_persona20。巡ごと）: JSON の形でない／utterance の欄の欠落／utterance の型不正／reaction の欄の欠落（反応の巡）／reaction の型不正／choice の欠落・4 種以外／to の型不正 を区別する。
     opening の巡の reaction の欄の欠落は不正にしない（使わない欄。欠落として記録する）。v18・v19 の検査は utterance の欄の欠落を無発話として通していた
  2. 本人役の技術失敗（2 回の試行で応答なし・不正出力）は、無発話・受容に読み替えず、対話を未完了として止める（v19 は本文なしの発話として続行し、I′ は no_utterance と記録していた）。
     失敗の内訳（通信の失敗＝応答なし／不正出力／混在）と検査の理由を台帳の行から記録する
  3. 本人役の出力の区分: utterance_with_reaction・utterance_only・reaction_only・no_utterance（null）・no_utterance_empty（空白だけの文字列）。opening の巡の反応欄は使わず、あったことを記録する。
     I′ は発話本文のある発話だけに呼ぶ（無発話・反応欄だけの発話は呼ばない。区分を分けて記録する）
  4. 支援処理（A・B・E）に、全ての発話（本文のない発話を含む）・全ての提案試行（配置のない試行を含む）・試行の記録・今回の巡と試行 ID・前の試行の未達の記録を渡す（support20 の形）
  5. 支援処理の記録（support_trace20: 巡の計画・人物別記録・重み・未達の記録）を、提案の試行ごとに state["support_trace"] に保存する（本人役・FH の入力には入れない）。
     適用の台帳の行の提案にも同じ記録があり、適用の後・状態の保存の前の中断から再開しても失わない
  6. 試行の区分 state_mismatch（巡の計画・基準案・発話の参照の案の不一致）を足す（実装上の異常として止める。無効提案として続行しない）
"""
import copy
import json
import os
import time

from ..consensus_w13 import fh13 as FH13
from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w18 import runner18 as RN18
from ..consensus_w19 import runner19 as RN19
from . import RUNNER20_VERSION

CHOICES20 = RN18.CHOICES18
NO_LAYOUT_CLASSES = RN19.NO_LAYOUT_CLASSES
STOP_CLASSES = RN19.STOP_CLASSES
POLICY20 = dict(RN19.POLICY19)
OUTPUT_CLASSES20 = ("utterance_with_reaction", "utterance_only", "reaction_only", "no_utterance", "no_utterance_empty", "technical_failure")
PERSONA_INVALID20 = {"persona_not_object": "JSON の形でない（オブジェクトでない）", "missing_field:utterance": "utterance の欄がない", "type:utterance": "utterance が文字列でも null でもない",
                     "missing_field:reaction": "反応の巡で reaction の欄がない", "type:reaction": "reaction が null でもオブジェクトでもない", "missing_field:reaction.choice": "reaction に choice の欄がない",
                     "reaction_choice": "choice が 4 種でも null でもない", "type:reaction.to": "to が文字列でも null でもない"}


def v_persona20(r, k):
    """本人役の出力の検査。戻り値は不正の種類（PERSONA_INVALID20 の鍵）か None。"""
    if not isinstance(r, dict):
        return "persona_not_object"
    if "utterance" not in r:
        return "missing_field:utterance"
    if not (r["utterance"] is None or isinstance(r["utterance"], str)):
        return "type:utterance"
    if "reaction" not in r:
        return None if k == 0 else "missing_field:reaction"
    rx = r["reaction"]
    if rx is None:
        return None
    if not isinstance(rx, dict):
        return "type:reaction"
    if "choice" not in rx:
        return "missing_field:reaction.choice"
    if rx["choice"] not in CHOICES20 + (None,):
        return "reaction_choice"
    if not (rx.get("to") is None or isinstance(rx.get("to"), str)):
        return "type:reaction.to"
    return None


def persona_output_class20(resp, k):
    """検査に合格した本人役の出力の区分と、記録の補足。"""
    u = resp.get("utterance")
    rx = resp.get("reaction") or {}
    info = {"missing_fields": [f for f in ("reaction",) if f not in resp], "reaction_ignored_at_opening": bool(k == 0 and rx.get("choice")), "empty_string": isinstance(u, str) and not u.strip()}
    has_rx = bool(rx.get("choice")) and k > 0
    if isinstance(u, str) and u.strip():
        return ("utterance_with_reaction" if has_rx else "utterance_only"), info
    if has_rx:
        return "reaction_only", info
    return ("no_utterance_empty" if info["empty_string"] else "no_utterance"), info


def classify_proposal20(prop, base_state_key=None):
    if prop.get("kind") == "state_mismatch":
        return "state_mismatch"
    return RN19.classify_proposal19(prop, base_state_key)


class Runner20(RN19.Runner19):
    """一つの対話（v20）。cfg は Runner19 の鍵に加えて: support_fn は support20 の形（fn(utterances, outs, failures, attempts, attempt_log, k, method, nid, carry) → 提案）。"""

    def __init__(self, cfg, transport):
        super().__init__(cfg, transport)
        s = self.state
        if s.get("version") in (RN18.RUNNER18_VERSION, RN19.RUNNER19_VERSION) and s.get("resumed", 0) == 0 and not s["utterances"]:
            s["version"] = RUNNER20_VERSION
        s.setdefault("support_trace", {})

    def failure_detail(self, call_id):
        rows = [r for r in self.T.ledger.rows if r.get("call_id") == call_id and r.get("status") in ("no_output", "invalid_output")]
        sts = [r["status"] for r in rows]
        kind = "communication_failure" if sts and all(x == "no_output" for x in sts) else ("invalid_output" if sts and all(x == "invalid_output" for x in sts) else ("mixed" if sts else "unknown"))
        return {"kind": kind, "attempts": [{"attempt": r.get("attempt"), "status": r["status"], "error": r.get("error")} for r in rows]}

    def support_carry(self):
        return {"unmet_expired": {aid: (tr.get("unmet_expired") or {}).get("rows") or [] for aid, tr in self.state["support_trace"].items() if (tr.get("unmet_expired") or {}).get("attempt_id") == aid}}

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
            r = self.T.send("P", body, c["responders"]["P"], self.meta("P", p, k, shared), self_person=p, validate=lambda resp, _k=k: v_persona20(resp, _k))
            row = {"utterance_id": uid, "person": p, "round": k, "about": lv_id or "P000", "latest_attempt": pv["proposal_id"] if pv else None, "status": r["status"]}
            s["delivery"][uid] = seen
            s["call_inputs"][f"P:{uid}"] = r.get("input_sha")
            self._note_final(f"P:{uid}", r)
            if r["status"] == "technical_failure" or r["response"] is None:
                det = self.failure_detail(r.get("call_id"))
                s["utterances"].append(dict(row, text=None, reaction_choice=None, reaction_to=None, output_class="technical_failure", failure=det))
                s["terminated"] = {"reason": "technical_failure", "class": "technical_failure", "role": "P", "person": p, "round": rn, "failure_kind": det["kind"], "proposal_id": lv_id,
                                   "n_proposals": len(s["proposals"]), "n_valid": sum(1 for x in s["proposals"] if x["valid"]), "counted_as_attempt": False,
                                   "note": "本人役の技術失敗。無発話・受容・空の根拠に読み替えず、未完了として止める（差し替えない）"}
                self._counts(final_reaction=False)
                self.save(f"{rn}:terminated")
                return
            resp = r["response"]
            oc, info = persona_output_class20(resp, k)
            rx = resp.get("reaction") or {}
            text = resp.get("utterance") if oc in ("utterance_with_reaction", "utterance_only") else None
            s["utterances"].append(dict(row, text=text, reaction_choice=rx.get("choice") if k > 0 else None, reaction_to=rx.get("to") if k > 0 else None, output_class=oc, output_info=info))
            self.save(f"{rn}:P:{p}")
        self.tick("persona", t0)
        # ② I′（I′ を使う方式だけ。FH では呼ばない）。本文のある発話だけ
        t0 = time.time()
        labels = [p["proposal_id"] for p in s["proposals"] if p["valid"]]
        if self.use_iprime:
            base = lv_id or "P000"
            for u in [u for u in s["utterances"] if u["round"] == k]:
                if u["utterance_id"] in s["iprime"]:
                    continue
                if not u["text"]:
                    s["iprime"][u["utterance_id"]] = {"raw": None, "status": "no_utterance", "error": None, "base": base, "evidence_class": f"not_called_{u['output_class']}"}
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
                det = self.failure_detail(r.get("call_id")) if (perr or r["status"] == "technical_failure") else None
                s["iprime"][u["utterance_id"]] = {"raw": raw if not perr else None, "status": "technical_failure" if perr else r["status"], "error": perr, "base": base, "n_context": len(ctx), "context_truncated": n_trunc, "n_objects": len(objs),
                                                  "iprime_version": (c.get("iprime") or {}).get("version"), "output_origin": (c.get("iprime") or {}).get("origin"), "transport_status": r["status"], "failure": det,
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
               "iprime_used": self.use_iprime, "iprime_reading": ip_read or None, "iprime_all_accept": ip_all if self.use_iprime and lv_id else None,
               "output_classes": {u["person"]: u.get("output_class") for u in s["utterances"] if u["round"] == k}}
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
            prop = dict(copy.deepcopy(applied[-1]["proposal"]), from_="ledger_applied_row")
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
                if r["status"] == "technical_failure":
                    prop["transport_failure"] = self.failure_detail(r.get("call_id"))
                if "reason" in prop:
                    prop["audit_reason"] = prop.pop("reason")           # 未公開の提案理由は監査用の欄へ（公開履歴・FH の入力へ入れない）
                self.tick("fh_validate_apply", t1)
            else:
                outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw")}
                fails = {uid: {"kind": "technical_failure", "detail": (v.get("error") or {}).get("kind") if isinstance(v.get("error"), dict) else str(v.get("error"))} for uid, v in s["iprime"].items() if v.get("status") == "technical_failure"}
                try:
                    prop = c["support_fn"](copy.deepcopy(s["utterances"]), outs, fails, copy.deepcopy(s["proposals"]), copy.deepcopy(s["attempt_log"]), k, c["method"], nid, self.support_carry())
                except RN.StopRun:
                    raise
                except Exception as e:  # noqa: BLE001  支援処理の例外は技術失敗（実装上の異常と区別するため種類を残す）
                    prop = {"proposal_id": nid, "base_proposal_id": lv_id or "P000", "kind": "technical_failure", "valid": False, "has_layout": False, "state": None, "detail": {"exception": type(e).__name__, "message": str(e)[:200]}}
                self.tick("support_selection", t0)
            cls = classify_proposal20(prop, base_key)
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
            prop = copy.deepcopy(prop)
            if c.get("stop_at") == f"{rn}:applied_before_state_append":
                os._exit(19)
        if any(p["proposal_id"] == nid for p in s["proposals"]):
            raise RN.StopRun(f"double_application:{nid}")
        tr = prop.pop("support_trace20", None)
        if tr is not None:
            s["support_trace"][nid] = tr
        cls = prop.get("class19") or classify_proposal20(prop, base_key)
        it = prop.get("internal_termination")
        if c["method"] != "FH" and isinstance(it, dict) and it.get("would_terminate"):
            s["termination_disagreements"].append({"round": rn, "direction": "iprime_accept_explicit_not", "target": lv_id, "explicit_classes": det["classes"], "iprime_reading": ip_read,
                                                   "action": "continued_normal_proposal" if prop.get("valid") else f"proposal_{cls}", "next_proposal_generated": bool(prop.get("valid")), "next_proposal_id": nid,
                                                   "internal_termination": {"would_terminate": True, "ignored": bool(it.get("ignored"))}})
        act = POLICY20[cls]
        s["attempt_log"].append({"attempt_index": n_att + 1, "proposal_id": nid, "round": rn, "raw_kind": prop.get("raw_kind"), "class": cls, "action": act, "valid": bool(prop.get("valid")), "base": lv_id or "P000"})
        if act.startswith("stop"):
            s["terminated"] = {"reason": STOP_CLASSES[cls], "class": cls, "proposal_id": nid, "round": rn, "detail": prop.get("detail"), "n_proposals": n_att, "n_valid": n_valid, "counted_as_attempt": False,
                               "note": "技術失敗は未完了として数え差し替えない。実装上の異常・状態不一致は無効提案として続行しない"}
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
        oc = [u.get("output_class") for u in s["utterances"]]
        s["counts"].update(persona_output_classes={x: oc.count(x) for x in OUTPUT_CLASSES20 if oc.count(x)},
                           iprime_classes={x: sum(1 for v in s["iprime"].values() if v.get("evidence_class") == x) for x in sorted({v.get("evidence_class") for v in s["iprime"].values()})})
