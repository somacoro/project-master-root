"""履歴つきの I′ の入力生成と、出力の検証・変換・確定（pw-ingest-history-v1、開発版）。実LLM診断・モック・将来の対話が同じ経路を通る。

  1. build_payload    … 公開の場面・提示済みの案・これまでの公開発話から、I′ へ送る入力を作る（公開情報だけ。話者は中立のラベル）
  2. interpret_output … I′ の出力 → 検証（iprime3.validate）→ イベントへの変換（iprime3.to_events）
  3. confirm          … 確定イベントとして記録（eventlog5。発話ごとの解釈の状態つき）。技術失敗は fail_utterance で「解釈なし」として確定する
入力に入れないもの: 正解・期待出力・条件名・ケースID・私的な設定・評価側の値・方式名・重み・候補の順位。
"""
from . import INGEST_VERSION
from . import iprime3 as I3
from .pipeline5 import build_context
from .records5 import RecordStore5

CONTEXT_MAX = 8


def speaker_label(persons, person):
    return f"話者{list(persons).index(person) + 1}"


def public_context(scene_public, settings_public, proposals=()):
    cx = build_context(scene_public, settings_public, proposals)
    order = [g["proposal_id"] for g in proposals or []]
    latest = order[-1] if order else "P000"
    cx.update(vocab=I3.public_vocabulary(cx["scene"], cx["ev"].rv.scopes), order=order, latest=latest, objects=I3.object_labels(cx["props"][latest]["state"]))
    return cx


def history(utterances_before, persons, max_items=CONTEXT_MAX):
    """これまでの公開発話（古い順の末尾 max_items 件）。about はその発話が向けられた案（初回の発話は null）。"""
    return [{"speaker": speaker_label(persons, u["person"]), "text": u["text"], "about": u.get("base_proposal_id") if u.get("base_proposal_id") not in (None, "P000") else None}
            for u in list(utterances_before)[-max_items:]]


def build_payload(cx, persons, utterance, utterances_before):
    p = I3.build_user_payload(utterance["text"], speaker_label(persons, utterance["person"]), utterance.get("base_proposal_id") or cx["latest"], cx["vocab"],
                              cx["order"], history(utterances_before, persons), cx["objects"])
    I3.check_payload(p)
    return p


def interpret_output(cx, utterance, output, source="iprime_llm"):
    return I3.interpret(output, utterance, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}({source})")


def confirm(log, utterance, result, source="iprime_llm"):
    return log.confirm5(utterance, result["events"], source, I3.IPRIME3_VERSION, RecordStore5.version, result["validation"])


def fail_utterance(log, utterance, failure_class, detail=None, source="iprime_llm"):
    return log.fail(utterance, source, failure_class, detail)


VERSION = INGEST_VERSION
