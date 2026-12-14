"""確定済みイベントの記録と再生（pw-eventlog-v1、開発版）。

問題: pipeline3 は、既に提示した案のある巡の発話を毎回、規則抽出器で読み直す。実LLM（I′）や構造化入力で確定した過去の解釈が、
      再提案・保存・再開の時に別の解釈へ置き換わりうる。
方針: 発話の解釈は一度だけ確定し、以後は同じイベントを再生する。確定の単位は発話。
  行の形 … event_id（発話ID#e連番）・utterance_id・person・base_proposal_id・seq・source（rules / iprime_mock / iprime_llm / structured_input / manual）・
           extractor_version・records_version・event（イベント本体）・event_sha（本体の sha256）
  発話の形 … text_sha（発話本文の sha256）・n_events（0 件も「何も抽出されなかった」という確定として残す）
  同じ発話IDに別の内容を確定しようとしたら例外（黙って置き換えない）。同じ内容の再確定は何もしない。
  読み込み時に event_sha と text_sha を照合する（保存物の書き換え・本文の差し替えを検出する）。
解釈の訂正は、記録を書き換えず、本人の後の発話（変更・取り下げ・確認への回答）を新しいイベントとして足して行う。
研究者が確定を取り消す操作（amend）は今回は実装していない。
"""
import copy
import hashlib

from ..consensus_w3 import boundary as B
from . import EVENTLOG_VERSION

SOURCES = ("rules", "iprime_mock", "iprime_llm", "structured_input", "manual")


class EventLogError(ValueError):
    pass


def _sha(obj):
    return hashlib.sha256(B.canonical(obj).encode("utf-8")).hexdigest()


def text_sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


class EventLog:
    version = EVENTLOG_VERSION

    def __init__(self):
        self.rows = []
        self.utterances = {}

    def has(self, utterance_id):
        return utterance_id in self.utterances

    def confirm(self, utterance, events, source, extractor_version, records_version):
        """発話1件の解釈を確定する。utterance: {utterance_id, person, text, base_proposal_id}。"""
        if source not in SOURCES:
            raise EventLogError(f"unknown source {source}")
        uid, person, base = utterance["utterance_id"], utterance["person"], utterance.get("base_proposal_id")
        new = []
        for i, e in enumerate(events):
            body = copy.deepcopy(e)
            new.append({"event_id": f"{uid}#e{i + 1}", "utterance_id": uid, "person": person, "base_proposal_id": base, "seq": i, "source": source,
                        "extractor_version": extractor_version, "records_version": records_version, "event": body, "event_sha": _sha(body)})
        head = {"person": person, "base_proposal_id": base, "text_sha": text_sha(utterance.get("text")), "n_events": len(new), "source": source,
                "extractor_version": extractor_version, "records_version": records_version}
        if uid in self.utterances:
            old = self.events_for(uid)
            if self.utterances[uid]["text_sha"] != head["text_sha"]:
                raise EventLogError(f"{uid}: 発話の本文が確定時と違う（同じ発話IDの再利用）")
            if [r["event_sha"] for r in old] == [r["event_sha"] for r in new] and self.utterances[uid]["source"] == source:
                return old, "already_confirmed_identical"
            raise EventLogError(f"{uid}: 確定済みの解釈と違う内容を確定しようとした（置き換えない）")
        self.utterances[uid] = head
        self.rows.extend(new)
        return copy.deepcopy(new), "confirmed"

    def events_for(self, utterance_id):
        return copy.deepcopy(sorted((r for r in self.rows if r["utterance_id"] == utterance_id), key=lambda r: r["seq"]))

    def check_utterance(self, utterance):
        """再生の前の照合（人物・基準案・本文が確定時と同じか）。"""
        h = self.utterances[utterance["utterance_id"]]
        bad = [k for k, v in (("person", utterance["person"]), ("base_proposal_id", utterance.get("base_proposal_id")), ("text_sha", text_sha(utterance.get("text"))))
               if h[k] != v]
        if bad:
            raise EventLogError(f"{utterance['utterance_id']}: 確定時と違う項目 {bad}")
        return True

    def to_json(self):
        return {"version": self.version, "utterances": copy.deepcopy(self.utterances), "events": copy.deepcopy(self.rows)}

    @classmethod
    def from_json(cls, d):
        log = cls()
        if not d:
            return log
        log.utterances = copy.deepcopy(d.get("utterances") or {})
        for r in d.get("events") or []:
            if _sha(r["event"]) != r["event_sha"]:
                raise EventLogError(f"{r['event_id']}: イベント本体が確定時と違う（保存物の書き換え）")
            if r["utterance_id"] not in log.utterances:
                raise EventLogError(f"{r['event_id']}: 発話の確定記録がない")
            log.rows.append(copy.deepcopy(r))
        for uid, h in log.utterances.items():
            if h["n_events"] != sum(1 for r in log.rows if r["utterance_id"] == uid):
                raise EventLogError(f"{uid}: イベントの件数が確定時と違う（消失・重複）")
        return log

    def fingerprint(self):
        return _sha(self.to_json())
