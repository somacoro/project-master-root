"""公開イベントだけを受け付ける共有・調整の経路（consensus-session-v2）。

公開発話 →（I）人物別の希望の形成・更新（store_pub、所有者検証）→（G）共有案と未充足の希望 → 各人の公開反応 → 更新・再提案
→ 受容（最新の同じ案に全員が accept）／未合意のまま上限／技術失敗、の繰り返し。終了規則は v1 と同じ:
  agreed（最新案への全員受容のみ。旧案への受容は stale、無回答は no_response としてシステムが記録し受容に数えない）、
  round_limit、technical_failure（生成器の例外・故障の注入）。終了後のイベントは session_ended として拒否する。
v2 で加えたこと:
- handle は boundary.PublicEvent / SystemEvent だけを受け付ける。それ以外（生の辞書・P の生応答）は内容を記録せずに拒否する。
- 同じ event_id の再送は、同じ内容なら duplicate_ignored（状態を変えない）、違う内容なら event_id_conflict として拒否する。
- 役割の入力は build_i_input / build_g_input が公開の状態だけから作り、check_role_input を通す。入力と出力を role_io に保存する
  （実送信の監査・再生・キャッシュに使う。支援側の記録）。
- 生成器の出力は validate_g_output（公開 ID・既存の幾何検証）を通す。各人の充足表は検証後の配置で同じ定義から作り直す。
- snapshot / restore（支援側の保存・復元。読込時に許可キー・公開フィルタを再検証する）。
"""
import copy
import traceback

from . import BOUNDARY_VERSION, GEN_VERSION, PREF_VERSION, ROLES_VERSION, SESSION_VERSION
from .boundary import (PublicEvent, SystemEvent, build_public_context, check_support_snapshot, digest, event_from_snapshot)
from .generator_pub import per_person_table, scene_from_public, validate_g_output
from .roles import _validate_interpreter_ops, check_role_input
from .store_pub import PublicPreferenceStore


def _compact_record(r, key):
    return {key: r[key], "owner": r["owner"], "components": copy.deepcopy(r["components"]),
            "origin_text": (r.get("origin") or {}).get("text")}


class PublicSession:
    def __init__(self, scene_public, interpreter, generator, max_rounds=4, gen_params=None):
        self.version = SESSION_VERSION
        self.scene_public = copy.deepcopy(scene_public)
        self.scene = scene_from_public(self.scene_public)
        self.ctx = build_public_context(self.scene_public)
        self.persons = list(self.scene_public["persons"])
        self.store = PublicPreferenceStore(self.scene, self.persons)
        self.interp, self.gen = interpreter, generator
        self.max_rounds = max_rounds
        self.gen_params = copy.deepcopy(gen_params or {})
        self.round_no = 0
        self.current = None
        self.last_layout = self.scene.initial_layout()
        self.last_layout_pid = None
        self.proposals, self.rounds, self.events, self.role_io = [], [], [], []
        self.status, self.end = "open", None
        self._fail_next = False
        self._reaction_mark = 0
        self.seen = {}

    # ------------------------------------------------------------ 役割の入力（公開の状態だけから）
    def current_public(self):
        if not self.current:
            return None
        c = self.current
        return {"proposal_id": c["proposal_id"], "status": c["status"], "layout": copy.deepcopy(c.get("layout"))}

    def build_i_input(self, ev_dict):
        sp = ev_dict["speaker"]
        act = self.store.active(sp)
        recs = {"wishes": [_compact_record(r, "wish_id") for r in act["wishes"]],
                "hard_limits": [_compact_record(r, "limit_id") for r in act["hard_limits"]],
                "accept_conds": [_compact_record(r, "cond_id") for r in act["accept_conds"]]}
        inp = {"role": "I", "contract": ROLES_VERSION, "event": copy.deepcopy(ev_dict), "scene_public": copy.deepcopy(self.scene_public),
               "current_proposal": self.current_public(), "speaker_records": recs,
               "issued_proposal_ids": list(self.ctx["proposal_ids"])}
        check_role_input("I", inp)
        return inp

    def public_history(self):
        hist = []
        for e in self.events:
            ev = e.get("event") or {}
            if ev.get("kind") == "utterance":
                hist.append({k: ev[k] for k in ("event_id", "speaker", "text", "selected", "reaction_choice", "reaction_to") if k in ev})
            elif ev.get("kind") == "propose":
                pid = (e.get("results") or [{}])[0].get("proposal_id")
                hist.append({"event_id": ev["event_id"], "proposal_issued": pid})
        return hist

    def public_proposals(self):
        out = []
        for p in self.proposals:
            out.append({"proposal_id": p["proposal_id"], "status": p["status"], "layout": copy.deepcopy(p.get("layout")),
                        "unmet_public_wishes": {k: [u["id"] for u in v.get("unmet_wishes", [])] for k, v in (p.get("per_person") or {}).items()}})
        return out

    def build_g_input(self, pid):
        kind = getattr(self.gen, "input_kind", "G")
        if kind == "G_full_history":
            inp = {"role": "G_full_history", "contract": ROLES_VERSION, "proposal_id": pid, "round": self.round_no,
                   "scene_public": copy.deepcopy(self.scene_public), "public_history": self.public_history(),
                   "proposals": self.public_proposals()}
        else:
            inp = {"role": "G", "contract": ROLES_VERSION, "proposal_id": pid, "round": self.round_no, "based_on": self.last_layout_pid,
                   "scene_public": copy.deepcopy(self.scene_public), "base_layout": copy.deepcopy(self.last_layout),
                   "state_view": self.store.active(), "params": copy.deepcopy(self.gen_params)}
        check_role_input(inp["role"], inp)
        return inp

    # ------------------------------------------------------------ 入口
    def handle(self, ev):
        seq = len(self.events) + 1
        if not isinstance(ev, (PublicEvent, SystemEvent)):
            entry = {"seq": seq, "event": {"kind": "rejected_input"},
                     "results": [{"status": "rejected", "code": "not_public_event",
                                  "detail": "only events built by the public boundary are accepted; content not recorded"}]}
            self.events.append(entry)
            return entry
        d = ev.to_json()
        dg = digest(d)
        entry = {"seq": seq, "event": d, "results": []}
        if ev.event_id in self.seen:
            first = self.seen[ev.event_id]
            if first["digest"] == dg:
                entry["results"].append({"status": "duplicate_ignored", "code": "same_event_resent", "first_seq": first["seq"]})
            else:
                entry["results"].append({"status": "rejected", "code": "event_id_conflict", "first_seq": first["seq"]})
            entry["store_version_after"] = self.store.version
            self.events.append(entry)
            return entry
        self.seen[ev.event_id] = {"digest": dg, "seq": seq}
        if self.status != "open" and d["kind"] != "note":
            entry["results"].append({"status": "rejected", "code": "session_ended", "detail": copy.deepcopy(self.end)})
            self.events.append(entry)
            return entry
        k = d["kind"]
        if k == "utterance":
            self._utterance(d, entry)
        elif k == "propose":
            entry["results"].append(self._propose(d))
        elif k == "close_round":
            entry["results"].append(self._close_round())
        elif k == "inject_failure":
            self._fail_next = True
            entry["results"].append({"status": "armed"})
        elif k == "note":
            entry["results"].append({"status": "noted"})
        entry["store_version_after"] = self.store.version
        self.events.append(entry)
        return entry

    # ------------------------------------------------------------ 内部
    def _check_reaction(self, op):
        pid = (op.get("payload") or {}).get("proposal_id")
        prop = next((p for p in self.proposals if p["proposal_id"] == pid), None)
        if prop is None:
            return {"status": "rejected", "code": "unknown_proposal", "detail": pid}
        if (op.get("payload") or {}).get("response") == "accept" and not prop.get("layout"):
            return {"status": "rejected", "code": "nothing_to_accept", "detail": f"{pid} has no layout ({prop.get('status')})"}
        return None

    def _apply_ops(self, ops, entry):
        for op in ops:
            if op.get("op") == "reaction":
                r = self._check_reaction(op)
                if r:
                    entry["results"].append(r)
                    continue
            entry["results"].append(self.store.apply(op))

    def _utterance(self, d, entry):
        if d.get("text") or d.get("public_ops"):
            i_input = self.build_i_input(d)
            try:
                out = self.interp.interpret(i_input)
            except Exception as e:      # 解釈器の技術失敗: 状態を更新しない
                out = {"status": "technical_failure", "ops": [], "notes": [f"{type(e).__name__}: {e}"], "rules": [],
                       "interpreter": getattr(self.interp, "version", "?")}
            ops, issues = _validate_interpreter_ops(out.get("ops") or [], d, self.ctx)
            self.role_io.append({"role": "I", "event_id": d["event_id"], "input_digest": digest(i_input), "input": i_input,
                                 "output": copy.deepcopy(out)})
            entry["interpretation"] = {"status": out.get("status"), "rules": out.get("rules"), "notes": out.get("notes"),
                                       "clarification": out.get("clarification"), "interpreter": out.get("interpreter"),
                                       "output_issues": issues, "n_ops": len(ops)}
            has_choice = "reaction_choice" in d
            final = []
            for op in ops:
                if op["op"] == "reaction" and has_choice:
                    entry["interpretation"].setdefault("notes", []).append("text-derived reaction dropped: explicit reaction choice given")
                    continue
                op.update(event_id=d["event_id"], utterance_id=d["utterance_id"], text=d.get("text"))
                final.append(op)
            self._apply_ops(final, entry)
        if "reaction_choice" in d:
            op = {"op": "reaction", "actor": d["speaker"], "payload": {"response": d["reaction_choice"], "proposal_id": d["reaction_to"]},
                  "event_id": d["event_id"], "utterance_id": d["utterance_id"], "text": d.get("text"), "parse_rule": "explicit_choice"}
            self._apply_ops([op], entry)

    def _propose(self, d):
        self.round_no += 1
        pid = f"P{self.round_no:03d}"
        based_on = self.last_layout_pid
        g_input = self.build_g_input(pid)
        io = {"role": g_input["role"], "event_id": d["event_id"], "input_digest": digest(g_input), "input": g_input}
        try:
            if self._fail_next:
                self._fail_next = False
                raise RuntimeError("injected technical failure: test")
            raw = self.gen.generate(g_input)
            out, probs = validate_g_output(raw, g_input, self.scene)
        except Exception as e:
            prop = {"proposal_id": pid, "round": self.round_no, "based_on": based_on, "status": "technical_failure",
                    "error": f"{type(e).__name__}: {e}", "traceback_tail": traceback.format_exc().splitlines()[-3:],
                    "versions": self.store.versions(), "layout": None, "generator": getattr(self.gen, "name", "?")}
            io["output"] = {"status": "technical_failure", "error": prop["error"]}
            self.role_io.append(io)
            self._register(prop)
            self._finish("technical_failure", {"proposal_id": pid, "error": prop["error"]})
            return {"status": "technical_failure", "proposal_id": pid, "error": prop["error"]}
        io["output"] = {k: copy.deepcopy(v) for k, v in raw.items() if k not in ("params", "reasons")}
        self.role_io.append(io)
        prop = {"proposal_id": pid, "round": self.round_no, "based_on": based_on, "status": out["status"],
                "layout": copy.deepcopy(out.get("layout")), "search_state": copy.deepcopy(out.get("search_state")),
                "ask": copy.deepcopy(out.get("ask")), "validation_problems": probs, "generator": getattr(self.gen, "name", "?"),
                "gen_version": out.get("gen_version"), "params_hash": out.get("params_hash"), "versions": self.store.versions(),
                "op_targets_used": sorted(t["target_id"] for t in g_input.get("state_view", {}).get("op_targets", []))}
        for key in ("geometry_violations", "rejected_layout", "reason_claimed", "moved_from_base"):
            if key in out:
                prop[key] = copy.deepcopy(out[key])
        if prop["status"] == "proposed":
            prop["per_person"] = per_person_table(g_input, prop["layout"]) if g_input["role"] == "G" else \
                per_person_table(self.build_g_input_state_only(pid), prop["layout"])
            self.store.consume_op_targets(pid)
            self.last_layout = copy.deepcopy(prop["layout"])
            self.last_layout_pid = pid
        self._register(prop)
        return {"status": prop["status"], "proposal_id": pid}

    def build_g_input_state_only(self, pid):
        return {"role": "G", "contract": ROLES_VERSION, "proposal_id": pid, "round": self.round_no, "based_on": self.last_layout_pid,
                "scene_public": copy.deepcopy(self.scene_public), "base_layout": copy.deepcopy(self.last_layout),
                "state_view": self.store.active(), "params": copy.deepcopy(self.gen_params)}

    def _register(self, prop):
        self.proposals.append(prop)
        self.current = prop
        self._reaction_mark = len(self.store.reactions)
        self.ctx["proposal_ids"].append(prop["proposal_id"])
        self.ctx["current_proposal_id"] = prop["proposal_id"]

    def _close_round(self):
        if self.current is None:
            return {"status": "rejected", "code": "no_proposal"}
        pid = self.current["proposal_id"]
        since = self.store.reactions[self._reaction_mark:]
        latest, stale = {}, []
        for r in since:
            if r["proposal_id"] == pid:
                latest[r["person_id"]] = r
            else:
                stale.append({"person_id": r["person_id"], "proposal_id": r["proposal_id"], "response": r["response"],
                              "note": "reaction to an older/other proposal; not counted for the current proposal"})
        for person in self.persons:
            if person not in latest:
                rec = {"person_id": person, "proposal_id": pid, "response": "no_response", "recorded_by": "system",
                       "store_version": self.store.version, "person_digest": self.store.person_digest(person),
                       "note": "no reaction before the round closed; not acceptance"}
                self.store.reactions.append(rec)
                latest[person] = rec
        all_accept = self.current.get("status") == "proposed" and all(latest[p]["response"] == "accept" for p in self.persons)
        summ = {"round": self.round_no, "proposal_id": pid, "proposal_status": self.current.get("status"),
                "reactions": {p: latest[p]["response"] for p in self.persons}, "stale_reactions": stale,
                "all_accept_same_proposal": all_accept}
        self.rounds.append(summ)
        if all_accept:
            self._finish("agreed", {"proposal_id": pid})
        elif self.round_no >= self.max_rounds:
            self._finish("round_limit", {"proposal_id": pid, "last_proposal_status": self.current.get("status"),
                                         "reactions": summ["reactions"]})
        self._reaction_mark = len(self.store.reactions)
        return dict(summ, session_status=self.status)

    def _finish(self, status, detail):
        self.status = "ended"
        self.end = dict(detail, end_status=status, rounds=self.round_no, max_rounds=self.max_rounds)

    # ------------------------------------------------------------ 保存・復元（支援側の記録）
    def snapshot(self):
        return {"schema": "pub-support-snapshot-v1", "boundary_version": BOUNDARY_VERSION, "session_version": SESSION_VERSION,
                "pref_version": PREF_VERSION, "gen_version": GEN_VERSION, "scene_public": copy.deepcopy(self.scene_public),
                "persons": list(self.persons), "max_rounds": self.max_rounds, "gen_params": copy.deepcopy(self.gen_params),
                "status": self.status, "end": copy.deepcopy(self.end), "round_no": self.round_no,
                "last_layout": copy.deepcopy(self.last_layout), "last_layout_pid": self.last_layout_pid,
                "proposals": copy.deepcopy(self.proposals), "rounds": copy.deepcopy(self.rounds), "events": copy.deepcopy(self.events),
                "store": self.store.snapshot(), "role_io": copy.deepcopy(self.role_io), "reaction_mark": self._reaction_mark,
                "seen_events": copy.deepcopy(self.seen), "fail_next": self._fail_next}

    @classmethod
    def restore(cls, snap, interpreter, generator):
        probs = check_support_snapshot(snap)
        if probs:
            raise ValueError(f"support snapshot rejected: {probs}")
        s = cls(snap["scene_public"], interpreter, generator, max_rounds=snap["max_rounds"], gen_params=snap["gen_params"])
        for e in snap["events"]:      # 保存した公開イベントが公開フィルタを通ることを再確認（ログ再読込）
            ev = e.get("event") or {}
            if ev.get("kind") in ("utterance", "propose", "close_round", "inject_failure", "note"):
                ctx = dict(s.ctx, proposal_ids=[p["proposal_id"] for p in snap["proposals"]])
                event_from_snapshot(ev, ctx)
        s.store = PublicPreferenceStore.restore(s.scene, snap["store"])
        s.status, s.end, s.round_no = snap["status"], copy.deepcopy(snap["end"]), snap["round_no"]
        s.last_layout, s.last_layout_pid = copy.deepcopy(snap["last_layout"]), snap["last_layout_pid"]
        s.proposals, s.rounds = copy.deepcopy(snap["proposals"]), copy.deepcopy(snap["rounds"])
        s.events, s.role_io = copy.deepcopy(snap["events"]), copy.deepcopy(snap["role_io"])
        s._reaction_mark, s.seen, s._fail_next = snap["reaction_mark"], copy.deepcopy(snap["seen_events"]), snap["fail_next"]
        s.current = s.proposals[-1] if s.proposals else None
        s.ctx["proposal_ids"] = [p["proposal_id"] for p in s.proposals]
        s.ctx["current_proposal_id"] = s.current["proposal_id"] if s.current else None
        return s

    def public_view_for_persons(self):
        """利用者役へ渡す公開の状況（全員に同じ。私的情報を含まない）。"""
        cur = self.current_public()
        if cur and self.current.get("per_person"):
            cur["unmet_public_wishes"] = {k: [{"id": u["id"]} for u in v.get("unmet_wishes", [])]
                                          for k, v in self.current["per_person"].items()}
        if cur and self.current.get("ask"):
            cur["ask"] = copy.deepcopy(self.current["ask"])
        return {"scene_public": copy.deepcopy(self.scene_public), "current_proposal": cur, "round": self.round_no,
                "public_history": self.public_history(), "anchors": copy.deepcopy(self.scene_public["spec"]["fixed_anchors"])}
