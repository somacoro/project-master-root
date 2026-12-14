"""確定イベントの記録に、発話ごとの解釈の状態を足す（pw-eventlog-v2、開発版）。v4 の EventLog（行の形・ハッシュ・再生・改変の検出）はそのまま継承する。

足すもの: 発話の確定記録（utterances[uid]）に interpretation を持つ。
  status … ok（全て適用できた）／no_evidence（根拠なしと確定。あいさつ等）／partial（一部が未確定・保留）／unsupported（未対応の内容を含む）／
           pending_confirmation（確認待ちを含む）／validation_rejected（I′ の出力の一部または全部が検証で止まった）／contradiction（記録への適用で矛盾を検出）／
           technical_failure（通信・形式の失敗で解釈が得られなかった。イベント 0 件だが「根拠なし」とは別）
  flags  … 上の複数が同時に成り立つ時の全ての印（status は最も重いもの一つ）
technical_failure の発話は、後から別の抽出器で読み直して置き換えない（確定は一度だけ）。再送・再開で同じ発話IDを確定し直しても、同じ内容なら何もしない。
"""
import copy

from ..consensus_w4.eventlog import SOURCES, EventLog, EventLogError, text_sha
from . import EVENTLOG5_VERSION

STATUS_ORDER = ("technical_failure", "validation_rejected", "contradiction", "pending_confirmation", "unsupported", "partial", "no_evidence", "ok")


def interpretation_flags(events, validation=None, classes=None):
    """イベント（と I′ の検証結果・記録への適用の分類）から、解釈の状態の印を作る。"""
    flags = set()
    v = validation or {}
    if v.get("rejected") or v.get("output_errors"):
        flags.add("validation_rejected")
    for e in events:
        k = e["kind"]
        if k == "unsupported":
            flags.add("unsupported")
        if k == "clarification" and not e.get("validation_rejected"):
            flags.add("pending_confirmation")
        if e.get("usable") is False or e.get("needs_clarification") or e.get("understanding") in ("partial", "none") or e.get("persistence_unresolved"):
            flags.add("partial")
        sc = (e.get("target") or {}).get("scope")
        if sc and sc.get("kind") == "unresolved":
            flags.add("partial")
    for c in classes or []:
        if c in ("contradiction", "contradiction_direction", "contradiction_held", "not_required_conflicts_with_wish"):
            flags.add("contradiction")
    if not events and not flags:
        flags.add("no_evidence")
    if not flags:
        flags.add("ok")
    return sorted(flags, key=STATUS_ORDER.index)


class EventLog5(EventLog):
    version = EVENTLOG5_VERSION

    def confirm5(self, utterance, events, source, extractor_version, records_version, validation=None):
        rows, how = self.confirm(utterance, events, source, extractor_version, records_version)
        head = self.utterances[utterance["utterance_id"]]
        if how == "confirmed":
            flags = interpretation_flags(events, validation)
            head["interpretation"] = {"status": flags[0], "flags": flags, "n_rejected": len((validation or {}).get("rejected") or []),
                                      "n_warnings": len((validation or {}).get("warnings") or [])}
        return rows, how

    def fail(self, utterance, source, failure_class, detail=None):
        """技術失敗（通信・形式）で解釈が得られなかった発話を、イベント 0 件・technical_failure として確定する。"""
        if source not in SOURCES:
            raise EventLogError(f"unknown source {source}")
        uid = utterance["utterance_id"]
        head = {"person": utterance["person"], "base_proposal_id": utterance.get("base_proposal_id"), "text_sha": text_sha(utterance.get("text")), "n_events": 0, "source": source,
                "extractor_version": None, "records_version": None,
                "interpretation": {"status": "technical_failure", "flags": ["technical_failure"], "failure_class": failure_class, "detail": detail}}
        if uid in self.utterances:
            old = self.utterances[uid]
            if old["text_sha"] != head["text_sha"]:
                raise EventLogError(f"{uid}: 発話の本文が確定時と違う（同じ発話IDの再利用）")
            if (old.get("interpretation") or {}).get("status") == "technical_failure":
                return "already_failed_identical"
            raise EventLogError(f"{uid}: 確定済みの解釈を技術失敗で置き換えようとした（置き換えない）")
        self.utterances[uid] = head
        return "failed_recorded"

    def status_of(self, utterance_id):
        h = self.utterances.get(utterance_id)
        if h is None:
            return None
        return copy.deepcopy(h.get("interpretation") or {"status": "ok" if h["n_events"] else "no_evidence", "flags": ["legacy_v1"]})

    def note_classes(self, utterance_id, classes):
        """記録への適用で分かった矛盾を、解釈の状態に足す（イベント本体とそのハッシュは変えない）。"""
        h = self.utterances[utterance_id]
        it = h.setdefault("interpretation", {"status": "ok" if h["n_events"] else "no_evidence", "flags": ["ok" if h["n_events"] else "no_evidence"]})
        if any(c in ("contradiction", "contradiction_direction", "contradiction_held", "not_required_conflicts_with_wish") for c in classes) and "contradiction" not in it["flags"]:
            it["flags"] = sorted(set(it["flags"]) - {"ok"} | {"contradiction"}, key=lambda f: STATUS_ORDER.index(f) if f in STATUS_ORDER else 99)
            it["status"] = it["flags"][0]
