"""全役割の入力の組み立て・境界の検査・偽通信・一時台帳（pw-roles-v13、開発版・未採用）。実 API は呼ばない（偽の応答関数だけ）。

役割と、入力に入れてよいもの
  P（本人役）     … 本人だけの私的資料（参照トークン・本文）と公開情報（場面・提示した案の配置・公開の発話と反応）。他者の私的資料・方式名・重み方式・推定重みは入れない
  I′（共通解釈）  … 発話・話者のラベル・基準案のラベル・公開の語彙・提示した案のラベル・公開の物体。私的資料・評価側の結果は入れない
  FH（全履歴LLM） … fh13.public_input（公開の履歴・配置・操作仕様）。提案方式の内部記録・推定重み・効用・候補一覧・順位は入れない
  G（候補生成）   … 公開の場面定義・基準案の配置・公開の記録の名指しの対象。LLM ではないが、同じ検査を通す
偽通信 FakeTransport.send は、役割ごとの境界の検査に通った時だけ応答関数を呼ぶ。不合格なら応答関数の前で止め、一時台帳に stopped_before_call を残す。
一時台帳 TempLedger は run のフォルダの中の jsonl（既存の実 API 台帳 python-backend/data/api_ledger.jsonl には書かない）。
保存応答の再利用は、再利用の鍵（実装版・条件・環境・権限・役割・対話・方式・履歴・基準配置・入力ハッシュ）が全て一致する時だけ。重複の適用は apply_once で防ぐ。
"""
import copy
import hashlib
import json
from pathlib import Path

from ..consensus_pub import boundary as PB
from . import fh13 as FH13

ROLES13_VERSION = "pw-roles-v13"
METHOD_MARKERS = ("method", "mode", "weights", "posterior", "expected_weights", "bayes", "ベイズ", "等重み", "全履歴", "推定重み", "事後分布", "提案方式", "順位重み")
ROLE_KEYS = {"P": ("role", "persona_id", "private", "public"), "I": ("role", "utterance", "speaker_label", "base_label", "vocabulary", "proposal_labels", "objects"),
             "FH": FH13.INPUT_KEYS, "G": ("role", "scene_public", "base_state", "named_targets")}
DENY_EXTRA = {"P": ("weights", "posterior", "utility", "candidates", "rank", "method", "mode", "evaluator", "persona_spec_other"),
              "I": ("weights", "posterior", "utility", "candidates", "rank", "private", "ideal", "evaluator", "persona_spec", "conditions_private"),
              "FH": FH13.FORBIDDEN_EXTRA, "G": ("weights", "posterior", "private", "ideal", "evaluator", "persona_spec", "conditions_private", "scores")}


def sha(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]


def persona_input(pid, private, public):
    return {"role": "P", "persona_id": pid, "private": copy.deepcopy(private), "public": copy.deepcopy(public)}


def iprime_input(utterance, speaker_label, base_label, vocab, proposal_labels=(), objects=()):
    return {"role": "I", "utterance": utterance, "speaker_label": speaker_label, "base_label": base_label, "vocabulary": copy.deepcopy(vocab), "proposal_labels": list(proposal_labels), "objects": list(objects)}


def generator_input(spec, base_state, named=()):
    return {"role": "G", "scene_public": copy.deepcopy(spec), "base_state": copy.deepcopy(base_state), "named_targets": list(named)}


def check(role, body, private_markers_by_person, self_person=None):
    """役割ごとの境界の検査。private_markers_by_person: {人物: [私的な文字列]}。本人役は自分の私的資料だけを持ってよい。"""
    extra = sorted(set(body) - set(ROLE_KEYS[role]))
    keys = {k for _, k in PB._walk_keys(body)}
    deny = sorted({k for k in keys if (k in PB.PRIVATE_KEY_DENYLIST or k in DENY_EXTRA[role]) and not (role == "P" and k == "private")})
    text = json.dumps(body, ensure_ascii=False)
    hits = []
    for q, ms in private_markers_by_person.items():
        if role == "P" and q == self_person:
            continue
        hits += [f"{q}:{hashlib.sha256(m.encode()).hexdigest()[:10]}" for m in ms if m and m in text]
    meth = [m for m in METHOD_MARKERS if role == "P" and m in json.dumps(body.get("public"), ensure_ascii=False)]
    if role == "FH":
        meth += [m for m in ("expected_weights", "posterior", "utility", "top_candidates") if m in text]
    ok = not extra and not deny and not hits and not meth
    return {"ok": ok, "role": role, "extra_keys": extra, "denied_keys": deny, "private_marker_hits": hits, "method_markers": meth, "input_sha": sha(body)}


class BoundaryStop(Exception):
    pass


class TempLedger:
    """偽通信の一時台帳（jsonl）。実 API の台帳とは別のファイル。"""

    def __init__(self, path):
        self.path = Path(path)
        self.rows = []
        if self.path.exists():
            self.rows = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def add(self, row):
        self.rows.append(row)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def ok_row(self, call_id):
        return next((r for r in reversed(self.rows) if r["call_id"] == call_id and r["status"] in ("ok", "replayed")), None)


def reuse_key(meta, input_sha):
    need = ("impl", "condition", "env_key", "permission", "role", "dialogue", "method", "history_sha", "base_layout_key")
    missing = [k for k in need if meta.get(k) is None]
    if missing:
        raise ValueError(f"再利用の鍵に必要な欄がない: {missing}")
    return sha({k: meta[k] for k in need} | {"input_sha": input_sha})


class FakeTransport:
    def __init__(self, ledger, private_markers_by_person, max_attempts=2):
        self.ledger, self.markers, self.max_attempts = ledger, private_markers_by_person, max_attempts
        self.applied = set()

    def send(self, role, body, responder, meta, self_person=None):
        """戻り値: {status, response, attempts, call_id, reuse_key}。境界違反は BoundaryStop（応答関数は呼ばない）。"""
        b = check(role, body, self.markers, self_person)
        call_id = sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        if not b["ok"]:
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "stopped_before_call", "input_sha": b["input_sha"], "boundary": {k: b[k] for k in ("extra_keys", "denied_keys", "private_marker_hits", "method_markers")},
                             "meta": {k: meta.get(k) for k in ("dialogue", "method", "round", "person")}})
            raise BoundaryStop(f"{role}: 境界の検査に不合格（{b}）")
        rk = reuse_key(meta, b["input_sha"])
        prev = self.ledger.ok_row(call_id)
        if prev is not None:
            if prev.get("reuse_key") == rk:
                self.ledger.add({"call_id": call_id, "attempt": prev["attempt"], "role": role, "status": "replayed", "input_sha": b["input_sha"], "reuse_key": rk, "response": prev.get("response")})
                return {"status": "replayed", "response": prev.get("response"), "attempts": 0, "call_id": call_id, "reuse_key": rk}
            self.ledger.add({"call_id": call_id, "attempt": 0, "role": role, "status": "reuse_rejected", "input_sha": b["input_sha"], "reuse_key": rk, "saved_reuse_key": prev.get("reuse_key")})
        for a in range(1, self.max_attempts + 1):
            resp = responder(body, a)
            if resp is None:
                self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "no_output", "input_sha": b["input_sha"], "reuse_key": rk})
                continue
            self.ledger.add({"call_id": call_id, "attempt": a, "role": role, "status": "ok", "input_sha": b["input_sha"], "reuse_key": rk, "response": resp})
            return {"status": "ok", "response": resp, "attempts": a, "call_id": call_id, "reuse_key": rk}
        self.ledger.add({"call_id": call_id, "attempt": self.max_attempts, "role": role, "status": "technical_failure", "input_sha": b["input_sha"], "reuse_key": rk})
        return {"status": "technical_failure", "response": None, "attempts": self.max_attempts, "call_id": call_id, "reuse_key": rk}

    def apply_once(self, proposal_id, response_sha):
        k = (proposal_id, response_sha)
        if k in self.applied:
            return False
        self.applied.add(k)
        return True
