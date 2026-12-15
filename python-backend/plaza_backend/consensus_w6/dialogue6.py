"""R2 の対話（pw-dialogue-r2-v1、開発版）。v4 の Dialogue4（骨組み）を置き換える別版。

流れ:
  0. 反復ごとに、各人の初回の公開発話（相手の初発は見せない）と、その確定した解釈を一度だけ作る（make_opening）。A・B の対話はこの同じ初発と解釈から始まる。
  1. 支援処理（pipeline6.run_support6）が、同じ公開履歴・人物別記録・基準配置・候補集合・集約規則・同点規則から A・B・E の案を計算する。
     提示するのは割当方式（method）の案だけ。他の方式の案は「未提示」として保存する（本人の受容は未観測）。
  2. 案を提示した時点で「提示済み」を保存する（反応の取得状態と終了結果は別の欄。第4案もここで提示済みになる）。
  3. 決めた順に各人の反応を取得する。後の人は、同じ巡の先の人の公開発話を見られる。発話があれば I′ で解釈して確定する（確定は一度だけ。規則で読み直さない）。
     本人役の無回答・技術失敗、I′ の技術失敗は、欠測としてそのまま進む（受容に数えない。対話をやり直さない）。
  4. 次の支援処理の中で、その案への反応の状態と終了判定が決まる（最新の同じ有効案への全員の無条件の明示受容）。終了しなければ次の案へ。
     最大案数の案にも反応を取得してから終了する。
保存と再開: 各手順の後に状態を保存する。再開では、保存済みの発話・確定イベント・提示済みの案を読み、終わっている手順を繰り返さない
  （発話ID・イベントIDは対話の中で決定的。同じイベントの二重適用は RecordStore4.apply_event が拒む）。
公開の識別子に方式名を入れない（発話IDは「人物-k番号」。対話IDは保存先と記録にだけ使い、本人役・I′ の入力に入れない）。
io（呼び出し側が渡す。偽通信と実送信で同じ）:
  io.persona(did, person, kind, k, persona_input) → {"status": "ok"|"no_response"|"technical_failure", "text", "stance", "call_key", ...}
  io.iprime(did, utterance, payload)             → {"status": "ok"|"technical_failure", "output", "failure_class", "call_key"}
"""
import copy
import json
from pathlib import Path

from ..consensus_w3 import boundary as B
from ..consensus_w4 import roles as R4
from ..consensus_w5 import ingest as ING
from ..consensus_w5 import iprime3 as I3
from ..consensus_w5.eventlog5 import EventLog5
from . import DIALOGUE6_VERSION
from . import convert6 as C6
from . import persona6 as PS
from . import pipeline6 as P6
from .records6 import RecordStore6

IPRIME_SOURCE = "iprime_llm"


class DialogueStop(RuntimeError):
    """予算停止・送信口の中止など、対話を途中で止める理由（状態は保存済み。再開できる）。"""


def _atomic_write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")
    tmp.replace(path)


def interpret_and_confirm(log, scene_public, settings_public, persons, proposals, utterance, utterances_before, io, did, context_override=None):
    """公開発話 1 件を I′ で解釈して確定する（確定済みなら何もしない）。戻り値: 記録用の要約。"""
    uid = utterance["utterance_id"]
    if log.has(uid):
        return {"utterance_id": uid, "how": "already_confirmed", "status": log.status_of(uid)}
    cx = ING.public_context(scene_public, settings_public, proposals)
    payload = ING.build_payload(cx, persons, utterance, utterances_before if context_override is None else context_override)
    r = io.iprime(did, utterance, payload)
    if r["status"] != "ok" or r.get("output") is None:
        ING.fail_utterance(log, utterance, r.get("failure_class") or "technical_failure", source=IPRIME_SOURCE)
        return {"utterance_id": uid, "how": "technical_failure", "failure_class": r.get("failure_class"), "call_key": r.get("call_key"), "status": log.status_of(uid)}
    res = C6.interpret6(r["output"], utterance, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}({IPRIME_SOURCE})")
    log.confirm5(utterance, res["events"], IPRIME_SOURCE, I3.IPRIME3_VERSION, RecordStore6.version, res["validation"])
    return {"utterance_id": uid, "how": "confirmed", "call_key": r.get("call_key"), "n_evidence": len(r["output"].get("evidence") or []), "n_rejected": len(res["validation"]["rejected"]),
            "n_events": len(res["events"]), "status": log.status_of(uid), "payload_context_n": len(payload["context"])}


def make_opening(rep, scene_public, settings_public, persons, order, own_private, io, state_path, norm):
    """反復 rep の初回の公開発話と確定した解釈（A・B で共有）。各人は相手の初発を見ずに話す。I′ の文脈にも相手の初発を入れない。"""
    state_path = Path(state_path)
    st = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {
        "version": DIALOGUE6_VERSION, "rep": rep, "order": list(order), "utterances": [], "event_log": None, "calls": {}, "private": {}, "done": False}
    log = EventLog5.from_json(st["event_log"])
    did = f"r{rep}-open"
    for p in order:
        uid = f"{p}-open"
        if p not in st["calls"]:
            pi = PS.build_input(p, own_private[p], scene_public, [], [], norm, "opening")
            r = io.persona(did, p, "opening", 0, pi)
            st["calls"][p] = {"persona_status": r["status"], "persona_call_key": r.get("call_key"), "utterance_id": uid if r["status"] == "ok" and r.get("text") else None}
            st["private"][p] = {"stance": r.get("stance")}
            if r["status"] == "ok" and r.get("text"):
                st["utterances"].append({"person": p, "utterance_id": uid, "text": r["text"], "base_proposal_id": "P000", "round": "round0"})
            _atomic_write(state_path, st)
        u = next((x for x in st["utterances"] if x["utterance_id"] == uid), None)
        if u is not None and not log.has(uid):
            info = interpret_and_confirm(log, scene_public, settings_public, persons, [], {k: u[k] for k in ("utterance_id", "person", "text", "base_proposal_id")}, [], io, did, context_override=[])
            st["calls"][p]["iprime"] = info
            st["event_log"] = log.to_json()
            _atomic_write(state_path, st)
    st["done"] = True
    st["event_log"] = log.to_json()
    _atomic_write(state_path, st)
    return st


class Dialogue6:
    version = DIALOGUE6_VERSION

    def __init__(self, did, method, scene_public, settings_public, persons, order, own_private, io, state_dir, norm, opening=None, max_proposals=10, checkpoint=4,
                 figure_fn=None, cand_cache=None):
        self.did, self.method = did, method
        self.scene_public = copy.deepcopy(scene_public)
        self.settings = dict(copy.deepcopy(settings_public), apply_mode=method, max_proposals=max_proposals, on_missing_events="error")
        self.persons, self.order = list(persons), list(order)
        self.own_private, self.io, self.norm = own_private, io, norm
        self.dir = Path(state_dir)
        self.max_proposals, self.checkpoint = max_proposals, checkpoint
        self.figure_fn, self.cand_cache = figure_fn, cand_cache
        sp = self.dir / "state.json"
        self.private = {"version": self.version, "did": did, "note": "本人役の自己申告（stance）と入力の写し。評価側だけ。支援側・I′・公開の記録に入れない", "stances": {}, "persona_inputs": []}
        if sp.exists():
            self.st = json.loads(sp.read_text(encoding="utf-8"))
            if self.st["did"] != did or self.st["method"] != method or self.st["order"] != self.order:
                raise ValueError("保存された対話の状態が、指定の対話ID・方式・順序と一致しない")
            self.st["resumed"] = self.st.get("resumed", 0) + 1
        else:
            if opening is None or not opening.get("done"):
                raise ValueError("共有する初発（make_opening の結果）が要る")
            self.st = {"version": self.version, "did": did, "method": method, "order": self.order, "rep": opening["rep"],
                       "opening_fingerprint": B.fingerprint({"utterances": opening["utterances"], "event_log": opening["event_log"]}),
                       "utterances": copy.deepcopy(opening["utterances"]), "proposals": [], "event_log": copy.deepcopy(opening["event_log"]), "empty_rounds": [],
                       "presented": [], "terminated": None, "checkpoint": None, "selection_trace": [], "resumed": 0, "n_support_calls": 0}
            self._save()
        pp = self.dir / "user_role_and_evaluator_only" / "private_state.json"
        if pp.exists():
            self.private = json.loads(pp.read_text(encoding="utf-8"))
        self.log = EventLog5.from_json(self.st["event_log"])
        self.last_record = None

    # ------------------------------------------------------------ 保存
    def _save(self):
        if hasattr(self, "log"):
            self.st["event_log"] = self.log.to_json()
        _atomic_write(self.dir / "state.json", self.st)
        _atomic_write(self.dir / "user_role_and_evaluator_only" / "private_state.json", self.private)

    def support_input(self):
        cfg = dict(self.settings)
        if self.st["empty_rounds"]:
            cfg["empty_rounds"] = list(self.st["empty_rounds"])
        return R4.build_support_input4(self.scene_public, self.st["utterances"], self.st["proposals"], (), cfg, None, self.log.to_json())

    # ------------------------------------------------------------ 1 手順
    def _support(self):
        rec = P6.run_support6(self.support_input(), cand_cache=self.cand_cache)
        self.log = EventLog5.from_json(rec["event_log"])
        self.last_record = rec
        self.st["n_support_calls"] += 1
        last = rec["rounds"][-1]
        _atomic_write(self.dir / "support" / "rounds" / f"{last['round']}.json", {"did": self.did, "method": self.method, "round": last})
        # 直前に提示した案への、反応の状態と終了判定（支援側の記録上の判定）
        if self.st["presented"]:
            pr = self.st["presented"][-1]
            if last["base"] == pr["proposal_id"] and pr.get("system") is None:
                pr["system"] = {"reaction_status": last["reactions_to_base"], "all_explicit_accept": last["all_explicit_accept_of_base"],
                                "not_accepting": last["termination_basis"]["not_accepting"],
                                "blocked_by": {p: b.get("blocked_by") for p, b in last["termination_basis"]["basis"].items()},
                                "interpretation": {u["utterance_id"]: u["interpretation"]["status"] for u in last["utterances"]}}
                if pr["k"] == self.checkpoint:
                    self.st["checkpoint"] = {"k": pr["k"], "proposal_id": pr["proposal_id"], "presented": True, "reaction_obtained": {p: pr["reactions"].get(p, {}).get("status") for p in self.persons},
                                             "system": copy.deepcopy(pr["system"]), "features": pr["features"], "physical_key": pr["physical_key"],
                                             "weights_after_reactions": {p: last["records_after"][p]["weights"] for p in self.persons},
                                             "note": "第4案の提示・反応の取得状態・その時点の終了判定（同じ対話の中の途中時点。別の実行ではない）"}
        if last.get("selection"):
            sel = last["selection"]
            self.st["selection_trace"].append({
                "round": last["round"], "base": last["base"], "next": last["next"], "candidate_set_hash": last["candidates"]["set_hash"], "n_candidates": last["candidates"]["n"],
                "truncated": (last["candidates"]["meta"] or {}).get("truncated"), "presented_mode": self.method,
                "chosen": {m: v["chosen"] for m, v in sel.items()}, "physical_key": {m: last["applied_by_mode"][m]["physical_key_after"] for m in sel},
                "ops_text": {m: last["applied_by_mode"][m]["ops_text"] for m in sel}, "features": {m: last["applied_by_mode"][m]["features_after"] for m in sel},
                "weights": {m: v["weights"] for m, v in sel.items()}, "U_chosen": {m: v["U_chosen"] for m, v in sel.items()}, "F_chosen": {m: v["F_chosen"] for m, v in sel.items()},
                "M_chosen": {m: v["M_chosen"] for m, v in sel.items()}, "op_unmet_chosen": {m: v["op_unmet_chosen"] for m, v in sel.items()}, "n_ties": {m: v["n_ties"] for m, v in sel.items()},
                "comparisons_applied": {m: v["comparisons_applied"] for m, v in sel.items()}, "situational_applied": {m: v["situational_applied"] for m, v in sel.items()},
                "modes_agree_physical": last["modes_agree_physical"], "persons_without_evaluable_wishes": last["persons_without_evaluable_wishes"]})
        return rec

    def _present(self, last):
        pid = last["next"]
        k = len(self.st["proposals"]) + 1
        self.st["proposals"].append({"proposal_id": pid, "state": last["state_after"], "ops": last["chosen"]["ops"], "base_proposal_id": last["base"]})
        img = self.figure_fn(self, pid, last["state_after"], last["physical_key_after"]) if self.figure_fn else None
        self.st["presented"].append({"k": k, "proposal_id": pid, "presented": True, "base_proposal_id": last["base"], "physical_key": last["physical_key_after"], "features": last["features_after"],
                                     "ops_text": last["chosen"]["ops_text"], "image": img, "reactions": {}, "system": None,
                                     "unpresented": {m: {"cand_id": a["cand_id"], "physical_key": a["physical_key_after"], "features": a["features_after"], "ops_text": a["ops_text"],
                                                         "same_layout_as_presented": a["physical_key_after"] == last["physical_key_after"], "acceptance": "未観測（提示していない）"}
                                                     for m, a in last["applied_by_mode"].items() if m != self.method}})
        self._save()
        return self.st["presented"][-1]

    def _react(self, pr, person):
        k, pid = pr["k"], pr["proposal_id"]
        uid = f"{person}-k{k:02d}"
        rx = pr["reactions"].get(person)
        if rx is None:
            pi = PS.build_input(person, self.own_private[person], self.scene_public, self.st["utterances"], self.st["proposals"], self.norm, "reaction", k)
            r = self.io.persona(self.did, person, "reaction", k, pi)
            self.private["persona_inputs"].append({"k": k, "person": person, "input_fingerprint": B.fingerprint(pi), "n_utterances": len(pi["public"]["utterances"]), "n_proposals": len(pi["public"]["proposals"]),
                                                   "call_key": r.get("call_key")})
            self.private["stances"][f"{pid}:{person}"] = r.get("stance")
            if r["status"] == "ok" and r.get("text"):
                self.st["utterances"].append({"person": person, "utterance_id": uid, "text": r["text"], "base_proposal_id": pid, "round": f"round{k}"})
                rx = {"status": "utterance", "utterance_id": uid, "persona_call_key": r.get("call_key")}
            else:
                rx = {"status": "no_response" if r["status"] == "ok" else r["status"], "utterance_id": None, "persona_call_key": r.get("call_key"), "failure_class": r.get("failure_class")}
            pr["reactions"][person] = rx
            self._save()
        if rx["status"] == "utterance" and not self.log.has(uid):
            u = next(x for x in self.st["utterances"] if x["utterance_id"] == uid)
            before = [x for x in self.st["utterances"] if x["utterance_id"] != uid]
            info = interpret_and_confirm(self.log, self.scene_public, self.settings, self.persons, self.st["proposals"],
                                         {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}, before, self.io, self.did)
            rx["iprime"] = info
            if info["how"] == "technical_failure":
                rx["interpretation_failed"] = True
            self._save()

    # ------------------------------------------------------------ 実行
    def run(self, stop_after_k=None):
        while self.st["terminated"] is None:
            # 途中で止まった巡の反応を先に取り終える（再開）
            if self.st["presented"]:
                pr = self.st["presented"][-1]
                for p in self.order:
                    self._react(pr, p)
                rname = f"round{pr['k']}"
                if not any(u["round"] == rname for u in self.st["utterances"]) and rname not in self.st["empty_rounds"]:
                    self.st["empty_rounds"].append(rname)       # 全員の発話がない巡（無回答・技術失敗）。巡としては進める
                    self._save()
                if stop_after_k is not None and pr["k"] >= stop_after_k and pr.get("system") is None:
                    return {"terminated": None, "interrupted_after_k": pr["k"]}        # 無料確認用の中断点（反応の取得後・次の支援処理の前）。再開は stop_after_k なしで呼ぶ
            rec = self._support()
            last = rec["rounds"][-1]
            if rec["terminated"]:
                t = rec["terminated"]
                self.st["terminated"] = {"reason": t["reason"], "last_proposal_id": t["proposal_id"] if t["proposal_id"] != "P000" else None, "n_proposals": t["n_proposals"],
                                         "final_reaction_status": last["reactions_to_base"], "detail": t.get("detail"),
                                         "fourth_proposal": "presented" if len(self.st["presented"]) >= self.checkpoint else "not_reached"}
                self._save()
                break
            self._present(last)
        self._save()
        return {"terminated": self.st["terminated"], "n_proposals": len(self.st["proposals"]), "checkpoint": self.st["checkpoint"]}
