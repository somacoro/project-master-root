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
v2.1（consensus-session-v2.1、2026-12-07。IMP-02〜05 の段階A前の修正）:
- 1つの発話の操作列は作業用の状態（store の複製）に適用し、全部が通ったときだけ置き換える。途中で拒否・例外が出れば
  何も適用しない（rolled_back）。明示の反応の選択（ボタン）は別の取引として扱う。
- I の結果を outcome として区別する: ok / partial（明示した部分理解。適用した操作を applied_ops に記録）/ clarification /
  unsupported / no_match / no_text / ops_invalid（形式不正。何も適用しない）/ state_apply_failed（状態への適用失敗、巻き戻し）/
  technical_failure（通信・形式の再試行の使い切り、例外。failure_kind で区別）/ not_interpreted_in_condition（I を使わない条件）。
- 受付の監査と公開された会話を分ける: 再送（同じ event_id）・同じ ID の内容違い・終了後の入力・境界外の入力は published=False で、
  公開履歴（FH・P へ渡す）に入らない。実際に公開された発話は、I が解釈できなくても公開履歴に残る。
- 比較入力（CMP_INPUT_VERSION、採用前の草案）: FH の過去案と P の見る案は、提示した形（案 ID・案の有無・配置・通知）だけ。
  状態由来の未充足の一覧（unmet_public_wishes）は FH・P へ渡さない（監査用の per_person は支援側の記録に残すが入力へ戻さない）。
  通知の規則（NOTICE_RULE_VERSION）は両条件で同じ: 配置が無い案にだけ通知を1つ（200字以内、超えた分は切り、切ったことを記録）。
  配置のある案には自由文を付けない。回答の機会は次の通常の手番。
"""
import copy
import traceback

from . import BOUNDARY_VERSION, CMP_INPUT_VERSION, GEN_VERSION, NOTICE_RULE_VERSION, PREF_VERSION, ROLES_VERSION, SESSION_VERSION
from .boundary import (PublicEvent, SystemEvent, build_public_context, check_support_snapshot, digest, event_from_snapshot)
from .generator_pub import per_person_table, scene_from_public, validate_g_output
from .llm_io import BudgetStop
from .roles import _validate_interpreter_ops, check_role_input
from .store_pub import PublicPreferenceStore


NOTICE_MAX = 200
NOT_PUBLISHED_CODES = ("same_event_resent", "event_id_conflict", "session_ended", "not_public_event")
_PROVEN = {"more_slots_than_objects": "指定された台数が在庫より多い", "distance_lower_bound_beyond_plaza": "距離の下限が敷地に収まらない"}


def notice_for(prop):
    """通知の規則（notice-rule-v1-draft）。配置のある案は通知なし。配置の無い案は1つ・200字以内。
    戻り値: (通知文 or None, 切り詰めの記録 or None)。RG は状態ごとの定型文（生成器の ask を含む）、FH は生成器の理由（無ければ定型文）。"""
    st = prop.get("status")
    if prop.get("layout"):
        return None, None
    ask = prop.get("ask") or {}
    if st == "declined_by_generator":
        text = (prop.get("reason_claimed") or "").strip() or "支援側は案を出しませんでした。"
    elif st in ("confirmed_contradiction", "search_not_found") and ask.get("what"):
        to = "・".join(ask.get("to") or [])
        text = (f"（{to}さんへ）" if to else "") + ask["what"]
    elif st == "proven_infeasible":
        text = f"公開の条件から、案を作れないことが分かりました（{_PROVEN.get(prop.get('reason'), '条件が両立しない')}）。条件の確認か変更をお願いします。"
    elif st == "geometry_violation":
        text = "案を作りましたが、敷地・重なりの検査を通りませんでした。今回は案がありません。"
    elif st == "invalid_output":
        text = "案の形式が不正だったため、今回は案がありません。"
    else:
        text = "今回は案がありません。"
    if len(text) > NOTICE_MAX:
        return text[:NOTICE_MAX], {"original_chars": len(text), "shown_chars": NOTICE_MAX}
    return text, None


def presented_proposal(prop):
    """P と FH に見せる案の形（両条件で同じ項目）。"""
    if prop is None:
        return None
    text, trunc = notice_for(prop)
    out = {"proposal_id": prop["proposal_id"], "has_layout": bool(prop.get("layout")), "layout": copy.deepcopy(prop.get("layout"))}
    if text is not None:
        out["notice"] = text
    if trunc:
        out["notice_truncated"] = True
    return out


def is_published(entry):
    if "published" in entry:
        return bool(entry["published"])
    codes = {r.get("code") for r in entry.get("results", [])} | {r.get("status") for r in entry.get("results", [])}
    return (entry.get("event") or {}).get("kind") not in (None, "rejected_input") and not (codes & set(NOT_PUBLISHED_CODES + ("duplicate_ignored",)))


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
        """実際に公開された会話だけ（v2.1）。再送・同じ ID の内容違い・終了後の入力・境界外の入力は含めない。"""
        hist = []
        for e in self.events:
            if not is_published(e):
                continue
            ev = e.get("event") or {}
            if ev.get("kind") == "utterance":
                hist.append({k: ev[k] for k in ("event_id", "speaker", "text", "selected", "reaction_choice", "reaction_to") if k in ev})
            elif ev.get("kind") == "propose":
                pid = (e.get("results") or [{}])[0].get("proposal_id")
                hist.append({"event_id": ev["event_id"], "proposal_issued": pid})
        return hist

    def receipt_audit(self):
        """受付の監査（支援側の記録。FH・P の入力には使わない）: すべての受付と、公開されたか・理由コード。"""
        return [{"seq": e["seq"], "event_id": (e.get("event") or {}).get("event_id"), "kind": (e.get("event") or {}).get("kind"),
                 "published": is_published(e), "codes": [r.get("code") or r.get("status") for r in e.get("results", [])]}
                for e in self.events]

    def public_proposals(self):
        """FH へ渡す過去の案（v2.1）: 提示した形だけ。状態由来の未充足の一覧は渡さない。"""
        return [presented_proposal(p) for p in self.proposals]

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
            entry = {"seq": seq, "event": {"kind": "rejected_input"}, "published": False,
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
            entry["published"] = False
            entry["store_version_after"] = self.store.version
            self.events.append(entry)
            return entry
        self.seen[ev.event_id] = {"digest": dg, "seq": seq}
        if self.status != "open" and d["kind"] != "note":
            entry["results"].append({"status": "rejected", "code": "session_ended", "detail": copy.deepcopy(self.end)})
            entry["published"] = False
            self.events.append(entry)
            return entry
        entry["published"] = True
        k = d["kind"]
        try:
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
        except BudgetStop as e:      # v2.1: 上限で送らなかった。技術失敗にせず、対話を止めて実行器へ伝える（以後の項目は未実行として記録）
            entry["results"].append({"status": "not_run", "code": "budget_stop", "reason": e.reason})
            entry["store_version_after"] = self.store.version
            self.events.append(entry)
            self._finish("stopped_budget", {"event_id": d["event_id"], "reason": e.reason})
            raise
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

    def _apply_ops(self, ops, entry, label="interpretation"):
        """操作列を1つの取引として適用する（v2.1）。作業用の状態（複製）に順に適用し、全部が通れば置き換える。
        途中の拒否・例外では何も適用しない（前半だけ変わった状態を残さない）。戻り値: 全部適用できたか。"""
        if not ops:
            entry.setdefault("transactions", []).append({"label": label, "status": "empty", "n_ops": 0})
            return True
        work = PublicPreferenceStore.restore(self.scene, self.store.snapshot())
        results, failed = [], None
        for k, op in enumerate(ops):
            if op.get("op") == "reaction":
                r = self._check_reaction(op)
                if r:
                    results.append(r)
                    failed = k
                    break
            r = work.apply(op)
            results.append(r)
            if r.get("status") != "applied":
                failed = k
                break
        if failed is None:
            self.store = work
            tx = {"label": label, "status": "committed", "n_ops": len(ops)}
        else:
            tx = {"label": label, "status": "rolled_back", "n_ops": len(ops), "failed_op": failed,
                  "failed_code": results[-1].get("code"), "note": "no op of this transaction was applied"}
            results = [dict(r, rolled_back=True) for r in results]
        entry["results"].extend(dict(r, tx=label) for r in results)
        entry.setdefault("transactions", []).append(tx)
        return failed is None

    def _utterance(self, d, entry):
        if (d.get("text") or d.get("public_ops")) and self.interp is None:
            entry["interpretation"] = {"outcome": "not_interpreted_in_condition", "n_ops": 0,
                                       "note": "this condition does not use I (the utterance stays in the public history)"}
        elif d.get("text") or d.get("public_ops"):
            i_input = self.build_i_input(d)
            try:
                out = self.interp.interpret(i_input)
            except BudgetStop:
                raise
            except Exception as e:      # 解釈器の技術失敗: 状態を更新しない
                out = {"status": "technical_failure", "failure_kind": "exception", "ops": [], "notes": [f"{type(e).__name__}: {e}"],
                       "rules": [], "interpreter": getattr(self.interp, "version", "?")}
            ops, issues, fatal = _validate_interpreter_ops(out.get("ops") or [], d, self.ctx, records=i_input["speaker_records"],
                                                           with_fatal=True)
            self.role_io.append({"role": "I", "event_id": d["event_id"], "input_digest": digest(i_input), "input": i_input,
                                 "output": copy.deepcopy(out)})
            st = out.get("status")
            entry["interpretation"] = {"status": st, "rules": out.get("rules"), "notes": out.get("notes"),
                                       "clarification": out.get("clarification"), "interpreter": out.get("interpreter"),
                                       "output_issues": issues, "n_ops": len(ops)}
            if st == "technical_failure":
                outcome = "technical_failure"
                entry["interpretation"]["failure_kind"] = out.get("failure_kind", "unknown")
                entry["interpretation"]["attempts"] = out.get("attempts")
                entry["interpretation"]["failure"] = out.get("failure") or {"role": "I", "final_class": "exception", "rule": "failure-class-v1",
                                                                            "attempts": []}
            elif fatal:
                outcome = "ops_invalid"      # 形式不正の操作が1つでもあれば、どの操作も適用しない（黙った部分適用をしない）
            else:
                has_choice = "reaction_choice" in d
                final = []
                for op in ops:
                    if op["op"] == "reaction" and has_choice:
                        entry["interpretation"]["notes"] = (entry["interpretation"].get("notes") or []) + \
                            ["text-derived reaction dropped: explicit reaction choice given"]
                        continue
                    op.update(event_id=d["event_id"], utterance_id=d["utterance_id"], text=d.get("text"))
                    final.append(op)
                ok = self._apply_ops(final, entry)
                if not ok:
                    outcome = "state_apply_failed"
                else:
                    outcome = {"ok": "ok", "partial": "partial", "clarification": "clarification", "unsupported": "unsupported",
                               "no_match": "no_match", "no_text": "no_text", "no_ops": "no_match", "no_op": "no_match"}.get(st, st)
                    entry["interpretation"]["applied_ops"] = [op["op"] for op in final]
                    if outcome == "partial":
                        entry["interpretation"]["not_applied_meaning"] = out.get("unsupported")
            entry["interpretation"]["outcome"] = outcome
        if "reaction_choice" in d:
            op = {"op": "reaction", "actor": d["speaker"], "payload": {"response": d["reaction_choice"], "proposal_id": d["reaction_to"]},
                  "event_id": d["event_id"], "utterance_id": d["utterance_id"], "text": d.get("text"), "parse_rule": "explicit_choice"}
            self._apply_ops([op], entry, label="explicit_choice")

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
        except BudgetStop:
            raise
        except Exception as e:
            # v2.2: 失敗の分類を構造のまま終了の記録へ保つ（LLM 役割の試行の使い切りは RoleCallFailed.failure、それ以外は例外・注入）
            failure = getattr(e, "failure", None) or {
                "role": g_input["role"], "final_class": "injected" if "injected technical failure" in str(e) else "exception",
                "rule": "failure-class-v1", "attempts": [], "exception_type": type(e).__name__}
            failure = dict(failure, stage="propose", proposal_id=pid, generator=getattr(self.gen, "name", "?"))
            prop = {"proposal_id": pid, "round": self.round_no, "based_on": based_on, "status": "technical_failure",
                    "error": f"{type(e).__name__}: {e}", "traceback_tail": traceback.format_exc().splitlines()[-3:],
                    "versions": self.store.versions(), "layout": None, "generator": getattr(self.gen, "name", "?"), "failure": failure}
            io["output"] = {"status": "technical_failure", "error": prop["error"], "failure": failure}
            self.role_io.append(io)
            self._register(prop)
            self._finish("technical_failure", {"proposal_id": pid, "error": prop["error"], "failure": failure})
            return {"status": "technical_failure", "proposal_id": pid, "error": prop["error"], "failure": failure}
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
        mark = self._reaction_mark
        since = self.store.reactions[mark:]
        latest, stale, idx = {}, [], {}
        for j, r in enumerate(since):
            if r["proposal_id"] == pid:
                latest[r["person_id"]] = r
                idx[r["person_id"]] = mark + j
            else:
                stale.append({"person_id": r["person_id"], "proposal_id": r["proposal_id"], "response": r["response"],
                              "event_id": r.get("event_id"), "parse_rule": r.get("parse_rule"), "reaction_index": mark + j,
                              "note": "reaction to an older/other proposal; not counted for the current proposal"})
        for person in self.persons:
            if person not in latest:
                rec = {"person_id": person, "proposal_id": pid, "response": "no_response", "recorded_by": "system",
                       "store_version": self.store.version, "person_digest": self.store.person_digest(person),
                       "note": "no reaction before the round closed; not acceptance"}
                self.store.reactions.append(rec)
                latest[person] = rec
                idx[person] = len(self.store.reactions) - 1
        all_accept = self.current.get("status") == "proposed" and all(latest[p]["response"] == "accept" for p in self.persons)

        def _src(r):        # v2.3: 終了値の出所（明示の反応欄・I の解釈・システム）と根拠イベント。終了の規則は変えない
            return ("system" if r.get("recorded_by") == "system" else "explicit" if r.get("parse_rule") == "explicit_choice"
                    else "i_interpreted")
        summ = {"round": self.round_no, "proposal_id": pid, "proposal_status": self.current.get("status"),
                "reactions": {p: latest[p]["response"] for p in self.persons}, "stale_reactions": stale,
                "all_accept_same_proposal": all_accept,
                "reaction_sources": {p: {"response": latest[p]["response"], "proposal_id": pid, "source": _src(latest[p]),
                                         "event_id": latest[p].get("event_id"), "utterance_id": latest[p].get("utterance_id"),
                                         "parse_rule": latest[p].get("parse_rule"), "reaction_index": idx[p]} for p in self.persons},
                "reaction_window": {"from_index": mark, "to_index": len(self.store.reactions)}}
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
        """利用者役へ渡す公開の状況（全員に同じ。私的情報を含まない）。v2.1: 両条件で同じ項目（提示した案の形・公開履歴）。
        状態由来の未充足の一覧は渡さない。生成器の ask・理由は通知の規則（notice_for）を通したものだけ。"""
        return {"input_config": CMP_INPUT_VERSION, "notice_rule": NOTICE_RULE_VERSION,
                "scene_public": copy.deepcopy(self.scene_public), "current_proposal": presented_proposal(self.current),
                "round": self.round_no, "public_history": self.public_history(),
                "anchors": copy.deepcopy(self.scene_public["spec"]["fixed_anchors"])}
