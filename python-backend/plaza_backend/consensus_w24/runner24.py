"""対話の実行処理（pw-runner-v24、開発版・未採用）。runner23 から analysis/spatial_step2_pw_v24_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。

runner23 からの差: 予期しない内部例外を、通常の無効な提案・応答の形式不正と区別する。FH の提案の検証と適用、B の支援処理、物理量と配置図の計算の中の例外と、旧版の処理が例外を技術失敗に変えて返した提案は、
  その試行を記録に数えず、送信処理（transport24.internal_fault24）で停止（internal_exception）を保存して止める。受信済みの応答・精算は先に保存されている。次の方式・後続の送信は始まらない。
"""
import copy
import json
import os
import time
from pathlib import Path

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w18 import runner18 as RN18
from ..consensus_w20 import runner20 as RN20
from ..consensus_w20.runner20 import NO_LAYOUT_CLASSES, POLICY20, STOP_CLASSES, classify_proposal20, persona_output_class20, v_persona20
from ..consensus_w22 import control22 as CT
from ..consensus_w22 import fh22 as FH22
from . import RUNNER24_VERSION
from . import faults24 as FT


class Runner24(RN20.Runner20):
    """一つの対話（v22）。cfg は Runner20 の鍵に加えて: run_condition22（dialogue_condition22 の戻り値。必須）、fh_input_fn（任意）。"""

    def __init__(self, cfg, transport):
        want = cfg["run_condition22"]
        path = Path(cfg["store"]) / f"{cfg['dialogue']}_{cfg['method']}_state.json"
        if path.exists():                                          # 読み込み（resumed の加算を含む）・応答や適用済みの提案の再利用より前に照合する
            have = json.loads(path.read_text(encoding="utf-8")).get("run_condition22") or {}
            if have.get("sha256") != want["sha256"]:
                raise CT.ConditionMismatch22(f"state:{path.name}", CT.diff_keys22(have.get("keys") or {}, want["keys"]) if have else ["保存した状態に実行条件の署名がない"])
        super().__init__(cfg, transport)
        if self.state.get("resumed", 0) == 0 and not self.state["utterances"]:
            self.state["version"] = RUNNER24_VERSION
        self.state.setdefault("run_condition22", copy.deepcopy(want))

    def fault24(self, stage, e, rn, nid, role, call_id=None):
        """内部例外の停止を保存し、送出する例外を返す。"""
        c = self.c
        return self.T.internal_fault24(stage, e, {"dialogue": c["dialogue"], "method": c["method"], "round": int(rn[5:]), "person": None}, role=role, call_id=call_id, proposal_id=nid)

    def stop_iprime_failure22(self, u, rn, det, lv_id):
        s = self.state
        s["terminated"] = {"reason": "technical_failure", "class": "technical_failure", "role": "I", "person": u["person"], "utterance_id": u["utterance_id"], "round": rn, "failure_kind": (det or {}).get("kind"), "proposal_id": lv_id,
                           "n_proposals": len(s["proposals"]), "n_valid": sum(1 for x in s["proposals"] if x["valid"]), "counted_as_attempt": False,
                           "note": "解釈器の技術失敗（2 試行）。終了判定・提案へ進まず、未完了として止める（受容・無発話・空の根拠に読み替えない。差し替えない）"}
        self._counts(final_reaction=False)
        self.save(f"{rn}:terminated")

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
                prior = [{"person": x["person"], "text": x["text"], "base_proposal_id": x.get("about") or "P000"} for x in s["utterances"] if x["text"] and x["round"] < k]
                ctx, n_trunc = IP15.context15(prior)
                ctx_ids = [x["utterance_id"] for x in s["utterances"] if x["text"] and x["round"] < k][n_trunc:]
                objs = IP15.objects15(self.shown_state(), c["scopes"], c["scene"].spec)
                pay = IP15.build_user_payload15(u["text"], u["person"], base, c["vocab15"], ["P000"] + labels, ctx, objs)
                IP15.check_payload15(pay)
                body = RL13.iprime_input(u["text"], u["person"], base, pay, ["P000"] + labels, objs)
                r = self.T.send("I", body, c["responders"]["I"], self.meta("I", u["person"], k, shared), validate=(c.get("validators") or {}).get("I"))
                raw = (r["response"] or {}).get("text")
                parsed, perr = IP15.parse15(raw) if raw is not None else (None, {"kind": "no_response"})
                n_ev = len((parsed or {}).get("evidence") or []) if not perr else None
                det = self.failure_detail(r.get("call_id")) if (perr or r["status"] == "technical_failure") else None
                s["iprime"][u["utterance_id"]] = {"raw": raw if not perr else None, "status": "technical_failure" if perr else r["status"], "error": perr, "base": base, "n_context": len(ctx), "context_truncated": n_trunc, "context_ids23": ctx_ids, "n_objects": len(objs),
                                                  "iprime_version": (c.get("iprime") or {}).get("version"), "output_origin": (c.get("iprime") or {}).get("origin"), "transport_status": r["status"], "failure": det,
                                                  "evidence_class": "technical_failure" if perr else ("normal_empty" if n_ev == 0 else "evidence")}
                s["call_inputs"][f"I:{u['utterance_id']}"] = r.get("input_sha")
                self._note_final(f"I:{u['utterance_id']}", r)
                if perr or r["status"] == "technical_failure":
                    self.stop_iprime_failure22(u, rn, det, lv_id)
                    return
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
                inp = (c.get("fh_input_fn") or FH22.public_input22)(c["scene"], base_state, hist, self.fh_public_proposals(), k, lv_id or "P000", lv_id)
                r = self.T.send("FH", inp, c["responders"]["FH"], self.meta("FH", None, k), validate=(c.get("validators") or {}).get("FH"))
                s["call_inputs"][f"FH:{rn}"] = r.get("input_sha")
                self._note_final(f"FH:{rn}", r)
                self.tick("transport_fh", t0)
                t1 = time.time()
                try:
                    prop = c["fh_fn"](base_state, (r["response"] or {}).get("text"), nid, lv_id or "P000", [c["initial_state"]] + [p["state"] for p in s["proposals"] if p.get("state")])
                except Exception as e:  # noqa: BLE001
                    raise self.fault24("fh_validate_apply", e, rn, nid, "FH", r.get("call_id")) from e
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
                except Exception as e:  # noqa: BLE001  支援処理の例外は、技術失敗に読み替えずに止める
                    raise self.fault24("support", e, rn, nid, "support") from e
                self.tick("support_selection", t0)
            conv = FT.converted24(prop)
            if conv is not None:                                 # 旧版の処理が内部例外を技術失敗に変えた場合
                raise self.fault24("fh_validate_apply" if c["method"] == "FH" else "support", conv, rn, nid, "FH" if c["method"] == "FH" else "support")
            cls = classify_proposal20(prop, base_key)
            prop["raw_kind"], prop["class19"] = prop.get("kind"), cls
            if cls == "no_change":                               # 正当な変更なし: 有効な試行。配置は基準案と同じ
                prop.update(kind="no_change", valid=True, has_layout=True, state=prop.get("state") or base_state, state_key=prop.get("state_key") or base_key)
            elif cls in NO_LAYOUT_CLASSES or cls in STOP_CLASSES:
                prop.update(valid=False, has_layout=False, state=None)
            t1 = time.time()
            if prop.get("state") is not None:
                try:
                    prop["public_quantities"] = c["quantities_fn"](prop["state"])
                    prop["image"] = c["render_fn"](prop["state"], nid, prop["public_quantities"])
                    prop["public_changes"] = prop.get("ops_text") or c["changes_fn"](prop.get("ops"))
                except RN.StopRun:
                    raise
                except Exception as e:  # noqa: BLE001
                    raise self.fault24("quantities_render", e, rn, nid, "apply") from e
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
