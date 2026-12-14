"""対話ループの骨組み（pw-dialogue-loop-v1、開発版）。R2 の設計案（未採用）の流れを、送信なしで通すためのもの。

流れ: 初回の公開発話（反復ごとに共有）→ 両人の発話を一巡受け取ってから次案を提示 → 初案から最終案まで各人の反応を取得 →
      同じ最新の有効案への全員の明示受容で終了（または最大案数）。途中時点（既定 4 案）の状態を同じ対話の中で保存する。
注入する関数（今回は台本とモックだけ。実LLMは後続）:
  persona_fn(person, persona_input) → 発話の本文（None は無回答）。persona_input は roles.build_persona_input の出力（方式・重み・順位・採点を含まない）
  iprime_fn(utterance, payload)     → I′ の出力（iprime2 の形）。None なら規則抽出器（extract4）
本人役に優先表明・訂正・譲歩・未合意を強制しない（persona_fn の出力をそのまま公開発話にする）。
私的条件の充足は、ここでは判定しない（評価側が、保存された公開の記録と当該時点の私的条件から別に判定する）。
保存と再開: state_json()（公開発話・提示した案・確定イベント・案の数）を保存し、resume で続きから実行できる。
"""
import copy

from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene
from . import DIALOGUE4_VERSION
from . import iprime2 as I2
from . import pipeline4 as P4
from . import roles as R
from .eventlog import EventLog
from .extract4 import Extractor4
from .records4 import RecordStore4


class Dialogue4:
    version = DIALOGUE4_VERSION

    def __init__(self, scene_public, settings_public, personas_private, persona_fn, iprime_fn=None, max_proposals=10, checkpoint=4, iprime_source="iprime_mock",
                 figure_refs_fn=None, allow_rules_fallback=False):
        self.scene_public = copy.deepcopy(scene_public)
        self.settings = dict(copy.deepcopy(settings_public), max_proposals=max_proposals)
        if iprime_fn is not None and not allow_rules_fallback:
            self.settings["on_missing_events"] = "error"        # I′ を使う実行では、規則の解釈を黙って混ぜない（混ぜる時は allow_rules_fallback を明示する）
        self.persona_fn, self.iprime_fn, self.iprime_source = persona_fn, iprime_fn, iprime_source
        self.max_proposals, self.checkpoint = max_proposals, checkpoint
        self.session = R.Session4(scene_public, self.settings)
        for p, own in personas_private.items():
            self.session.set_persona_private(p, own)
        self.persons = list(self.settings.get("persons") or sorted(personas_private))
        self.log = EventLog()
        self.trace, self.persona_inputs, self.iprime_calls, self.selection_trace = [], [], [], []
        self.checkpoint_state, self.terminated, self.last_record = None, None, None
        self.figure_refs_fn = figure_refs_fn

    # ------------------------------------------------------------ 保存と再開
    def state_json(self):
        return {"version": self.version, "utterances": copy.deepcopy(self.session._utterances), "proposals": copy.deepcopy(self.session._proposals),
                "event_log": self.log.to_json(), "terminated": copy.deepcopy(self.terminated), "checkpoint_state": copy.deepcopy(self.checkpoint_state),
                "selection_trace": copy.deepcopy(self.selection_trace)}

    def load_state(self, st):
        self.session._utterances = copy.deepcopy(st["utterances"])
        self.session._proposals = copy.deepcopy(st["proposals"])
        self.log = EventLog.from_json(st["event_log"])
        self.terminated = copy.deepcopy(st.get("terminated"))
        self.checkpoint_state = copy.deepcopy(st.get("checkpoint_state"))
        self.selection_trace = copy.deepcopy(st.get("selection_trace") or [])

    # ------------------------------------------------------------ 発話の受付（I′ があれば抽出→検証→確定）
    def _ctx(self):
        """公開の案の値・配置を引く文脈（I′ の出力をイベントへ変換するのに使う）。"""
        scene = EnvScene(self.scene_public)
        ev = S3.Evaluator3(scene, self.settings.get("norm") or scene.normalization())
        from ..consensus_w import candidates as CA
        from ..consensus_w import scene_w as SW
        st0 = scene.initial_state()
        f0 = scene.features(st0)
        f0.pop("_masks", None)
        props, prev = {"P000": {"cand_id": "P000", "state": st0.to_json(), "features": f0, "physical_key": CA.physical_key(st0)}}, {"P000": None}
        for g in self.session._proposals:
            gst = SW.State.from_json(g["state"])
            gf = scene.features(gst)
            gf.pop("_masks", None)
            props[g["proposal_id"]] = {"cand_id": g["proposal_id"], "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
            prev[g["proposal_id"]] = g.get("base_proposal_id")
        X = Extractor4(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None,
                       prev_of=lambda pid: prev.get(pid), state_fn=lambda pid: props[pid]["state"] if pid in props else None)
        return scene, X, I2.public_vocabulary(scene, ev.rv.scopes)

    def add_utterance(self, person, utterance_id, text, base_proposal_id, round_name):
        self.session.add_utterance(person, utterance_id, text, base_proposal_id, round_name)
        if self.iprime_fn is None:
            return None
        scene, X, vocab = self._ctx()
        u = {"utterance_id": utterance_id, "person": person, "text": text, "base_proposal_id": base_proposal_id}
        payload = I2.build_user_payload(text, f"話者{self.persons.index(person) + 1}", base_proposal_id, vocab, [p["proposal_id"] for p in self.session._proposals],
                                        [{"speaker": f"話者{self.persons.index(x['person']) + 1}", "text": x["text"]} for x in self.session._utterances[-5:-1]])
        out = self.iprime_fn(u, payload)
        if out is None:                 # この発話は I′ を通さない（規則抽出器に任せる。allow_rules_fallback の時だけ）
            return None
        r = I2.interpret(out, u, X, vocab, source_label=f"{I2.IPRIME2_VERSION}({self.iprime_source})")
        self.log.confirm(u, r["events"], self.iprime_source, I2.IPRIME2_VERSION, RecordStore4.version)
        self.iprime_calls.append({"utterance_id": utterance_id, "payload_keys": sorted(payload), "n_evidence": len((out or {}).get("evidence") or []),
                                  "n_rejected": len(r["validation"]["rejected"]), "n_events": len(r["events"])})
        return r

    # ------------------------------------------------------------ 実行
    def step_support(self):
        self.session.set_confirmed_events(self.log.to_json())
        rec = P4.run_support4(self.session.support_view())
        self.log = EventLog.from_json(rec["event_log"])
        self.last_record = rec
        last = rec["rounds"][-1]
        if last.get("selection"):
            self.selection_trace.append({"next": last["next"], "base": last["base"], "candidate_set_hash": last["candidates"]["set_hash"], "n_candidates": last["candidates"]["n"],
                                         "chosen": {m: v["chosen"] for m, v in last["selection"].items()}, "weights": {m: v["weights"] for m, v in last["selection"].items()},
                                         "physical_key_after": last["physical_key_after"]})
        return rec

    def run(self, opening, stop_after_k=None):
        """opening: [{"person","utterance_id","text"}]（初回の公開発話。反復ごとに共有する）。"""
        if not self.session._utterances:
            for u in opening:
                self.add_utterance(u["person"], u["utterance_id"], u["text"], "P000", "round0")
        while self.terminated is None:
            rec = self.step_support()
            last = rec["rounds"][-1]
            k = len(self.session._proposals)
            if rec["terminated"]:
                self.terminated = dict(rec["terminated"], final_reactions=last.get("reactions_to_base"))
                self.trace.append({"k": k, "event": "terminated", **self.terminated})
                break
            pid = last["next"]
            self.session.add_proposal(pid, last["state_after"], last["chosen"]["ops"], last["base"])
            k += 1
            self.trace.append({"k": k, "event": "proposed", "proposal_id": pid, "ops_text": last["chosen"]["ops_text"], "features_after": last["features_after"],
                               "modes_agree": last["modes_agree"]})
            reacts = {}
            for p in self.persons:
                refs = self.figure_refs_fn(self.session, p) if self.figure_refs_fn else None
                pi = self.session.persona_view(p, turn={"proposal_index": k}, figure_refs=refs)
                self.persona_inputs.append({"k": k, "person": p, "input": pi})
                text = self.persona_fn(p, pi)
                reacts[p] = text
                if text is not None:
                    self.add_utterance(p, f"{p}-r{k}", text, pid, f"round{k}")
            self.trace.append({"k": k, "event": "reactions", "proposal_id": pid, "texts": reacts})
            if all(t is None for t in reacts.values()):
                self.terminated = {"reason": "no_response_from_all", "proposal_id": pid, "n_proposals": k}
                break
            if k == self.checkpoint:
                self.checkpoint_state = {"k": k, "proposal_id": pid, "features": last["features_after"], "reaction_texts": reacts,
                                         "note": "途中時点の状態（同じ対話の中で保存。別の実行ではない）"}
            if stop_after_k is not None and k >= stop_after_k:
                return {"terminated": None, "interrupted_after_k": k, "n_proposals": len(self.session._proposals), "checkpoint_state": self.checkpoint_state, "trace": self.trace}
        return {"terminated": self.terminated, "n_proposals": len(self.session._proposals), "checkpoint_state": self.checkpoint_state, "trace": self.trace}
