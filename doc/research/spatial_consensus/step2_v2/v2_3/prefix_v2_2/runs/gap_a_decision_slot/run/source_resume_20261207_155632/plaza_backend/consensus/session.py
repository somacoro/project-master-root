"""共有・調整の経路（consensus-session-v1）。

本人の発言／操作 → 希望の確認・追加・変更・撤回（prefs.PreferenceStore、所有者検証）
→ 共有案と各人の未充足希望（compromise.generate）→ 各人の受容・修正要求・保留（reaction）
→ 必要な希望更新または再提案、の繰り返し。

終了規則:
- agreed          … 最新の共有案（proposal_id が同じ）に全員が accept。旧案への accept は数えない（stale として記録）。
                    無回答は no_response としてシステムが記録し、受容と数えない。
- round_limit     … 共有案のラウンド数が上限に達した（最後の案の状態・未合意の理由を残す）。
- technical_failure … 生成器の例外など。例外の内容と、その時点の記録を残す。
受容しても希望の記録は変えない（受容の前後で本人の記録のハッシュが同じことを確認できるよう、反応に person_digest を残す）。
"""
import copy
import traceback

from . import SESSION_VERSION
from .compromise import generate
from .parse_ja import parse


class Session:
    def __init__(self, scene, store, max_rounds=4, gen_params=None):
        self.version = SESSION_VERSION
        self.scene, self.store = scene, store
        self.max_rounds = max_rounds
        self.gen_params = gen_params or {}
        self.round_no = 0
        self.current = None
        self.last_layout = scene.initial_layout()
        self.last_layout_pid = None
        self.proposals, self.rounds, self.events = [], [], []
        self.status = "open"
        self.end = None
        self._fail_next = None
        self._reaction_mark = 0

    # ---------------------------------------------------------- 入口
    def handle(self, ev):
        ev = copy.deepcopy(ev)
        ev.setdefault("event_id", f"e{len(self.events) + 1:03d}")
        entry = {"seq": len(self.events) + 1, "event": ev, "results": []}
        if self.status != "open" and ev["kind"] != "note":
            entry["results"].append({"status": "rejected", "code": "session_ended", "detail": self.end})
            self.events.append(entry)
            return entry
        k = ev["kind"]
        if k == "ops":
            for op in ev["ops"]:
                op = dict(op, event_id=ev["event_id"], utterance_id=op.get("utterance_id") or ev.get("utterance_id"))
                if op.get("actor") != ev.get("speaker") and op.get("actor") != "system":
                    entry["results"].append({"status": "rejected", "code": "speaker_mismatch",
                                             "detail": f"op actor {op.get('actor')} != speaker {ev.get('speaker')}"})
                    continue
                if op.get("op") == "reaction":
                    r = self._check_reaction(op)
                    if r:
                        entry["results"].append(r)
                        continue
                entry["results"].append(self.store.apply(op))
        elif k == "system_ops":
            for op in ev["ops"]:
                entry["results"].append(self.store.apply(dict(op, event_id=ev["event_id"])))
        elif k == "utterance":
            ctx = {"utterance_id": ev.get("utterance_id") or ev["event_id"], "event_id": ev["event_id"], "selected": ev.get("selected"),
                   # 案を出せなかった回（no_agreement の確認依頼）にも保留・修正要求は記録できる。受容は _check_reaction が拒否する。
                   "proposal_id": self.current["proposal_id"] if self.current and self.current.get("status") != "technical_failure" else None,
                   "proposal_layout": self.current.get("layout") if self.current else None}
            pr = parse(ev["text"], ev["speaker"], self.scene, self.store, ctx)
            entry["parse"] = pr
            for op in pr["ops"]:
                if op.get("op") == "reaction":
                    r = self._check_reaction(op)
                    if r:
                        entry["results"].append(r)
                        continue
                entry["results"].append(self.store.apply(op))
        elif k == "propose":
            entry["results"].append(self._propose())
        elif k == "close_round":
            entry["results"].append(self._close_round())
        elif k == "inject_failure":
            self._fail_next = ev.get("what", "test")
            entry["results"].append({"status": "armed", "detail": self._fail_next})
        elif k == "note":
            entry["results"].append({"status": "noted"})
        else:
            entry["results"].append({"status": "rejected", "code": "unknown_event", "detail": k})
        entry["store_version_after"] = self.store.version
        self.events.append(entry)
        return entry

    # ---------------------------------------------------------- 内部
    def _check_reaction(self, op):
        pid = (op.get("payload") or {}).get("proposal_id")
        prop = next((p for p in self.proposals if p["proposal_id"] == pid), None)
        if prop is None:
            return {"status": "rejected", "code": "unknown_proposal", "detail": pid}
        if (op.get("payload") or {}).get("response") == "accept" and not prop.get("layout"):
            return {"status": "rejected", "code": "nothing_to_accept", "detail": f"{pid} has no layout ({prop.get('status')})"}
        return None

    def _propose(self):
        self.round_no += 1
        pid = f"P{self.round_no:03d}"
        based_on = self.last_layout_pid
        try:
            fail, self._fail_next = self._fail_next, None
            prop = generate(self.scene, self.store, self.last_layout, pid, self.round_no, based_on=based_on,
                            params=self.gen_params, fail_inject=fail)
        except Exception as e:  # 技術失敗: 記録して終了
            prop = {"proposal_id": pid, "round": self.round_no, "based_on": based_on, "status": "technical_failure",
                    "error": f"{type(e).__name__}: {e}", "traceback_tail": traceback.format_exc().splitlines()[-3:],
                    "versions": self.store.versions(), "layout": None}
            self.proposals.append(prop)
            self.current = prop
            self._finish("technical_failure", {"proposal_id": pid, "error": prop["error"]})
            return {"status": "technical_failure", "proposal_id": pid, "error": prop["error"]}
        self.proposals.append(prop)
        self.current = prop
        self._reaction_mark = len(self.store.reactions)
        if prop["status"] == "proposed":
            self.store.consume_op_targets(pid)
            self.last_layout = copy.deepcopy(prop["layout"])
            self.last_layout_pid = pid
        return {"status": prop["status"], "proposal_id": pid, "reason": prop.get("reason")}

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
        for person in self.store.persons:
            if person not in latest:
                rec = {"person_id": person, "proposal_id": pid, "response": "no_response", "recorded_by": "system",
                       "store_version": self.store.version, "person_digest": self.store.person_digest(person),
                       "note": "no reaction before the round closed; not acceptance"}
                self.store.reactions.append(rec)
                latest[person] = rec
        all_accept = self.current.get("status") == "proposed" and all(latest[p]["response"] == "accept" for p in self.store.persons)
        summ = {"round": self.round_no, "proposal_id": pid, "proposal_status": self.current.get("status"),
                "reactions": {p: latest[p]["response"] for p in self.store.persons}, "stale_reactions": stale,
                "all_accept_same_proposal": all_accept}
        self.rounds.append(summ)
        if all_accept:
            self._finish("agreed", {"proposal_id": pid})
        elif self.round_no >= self.max_rounds:
            self._finish("round_limit", {"proposal_id": pid, "last_proposal_status": self.current.get("status"),
                                         "last_reason": self.current.get("reason"),
                                         "reactions": summ["reactions"]})
        self._reaction_mark = len(self.store.reactions)
        return dict(summ, session_status=self.status)

    def _finish(self, status, detail):
        self.status = "ended"
        self.end = dict(detail, end_status=status, rounds=self.round_no, max_rounds=self.max_rounds)

    def record(self):
        return {"session_version": self.version, "status": self.status, "end": self.end, "rounds": self.rounds,
                "proposals": self.proposals, "events": self.events, "store": self.store.dump(), "store_log": self.store.log,
                "scene": self.scene.describe()}
