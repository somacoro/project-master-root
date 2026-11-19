"""LLM による発話解釈 adapter（LLMProvider: structured request → validated response）。

- 出力は MockInterpreter と同じ Interpretation 形式。LLM には重み・最終座標を出させない（05）。
- LLM の出力はデータとして検証する。根拠の source_span が発話中に無いもの（LLMの推測した理由）は捨てる。
- 有効化条件: config.llm.provider / model / max_calls がすべて設定されていること（予算未設定で実APIを呼ばない）。
- APIキーは環境変数（config.llm.api_key_env）からのみ読む。ログ・応答に保存しない。
- 標準ライブラリのみ（urllib）。transport を差し替えてネットワークなしでテストできる。
"""
import json
import os
import time
import urllib.request

from .interpreter import MockInterpreter

ALLOWED_ACTIONS = ("move_delta", "approach", "relocate")
ALLOWED_SCOPES = ("general", "current_edit", "uncertain")


class ProviderError(RuntimeError):
    pass


def openai_chat_transport(url, headers, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


SYSTEM_PROMPT = """あなたは都市広場編集システムの発話解釈器です。利用者の日本語の発話を、指定のJSONだけで返します。
- edit: 配置を変える操作。なければ null。action は move_delta（方向: 右/左/奥/手前）, approach（最寄りの木へ近づける）, relocate（行き先指定のない移動）のいずれか。
- target_ids: 対象の object_id。発話中のID、または「この/これ」なら選択中ID。対象が決められなければ clarification に質問文を入れ、edit は null。勝手に全物体を対象にしない。
- evidence: 利用者が明示的に述べた好み・配置への評価だけ。feature_id は許可リストから。polarity は性質を強めたいなら 1、弱めたいなら -1。
  scope は一般的な好みなら general、「この配置は…」のような今回配置への評価なら current_edit、判断できなければ uncertain。
  source_span は発話からの完全な抜き出し（言い換え禁止）。操作指示（例「木へ近づけて」）だけから好みを推測しない。
- 重みや座標は出力しない。"""


class LLMInterpreter:
    is_llm = True

    def __init__(self, config, transport=None, api_key=None):
        llm = config["llm"]
        if not (llm.get("provider") and llm.get("model")):
            raise ValueError("llm.provider と llm.model が未設定")
        if llm.get("max_calls") is None:
            raise ValueError("llm.max_calls（呼び出し上限）が未設定のため実APIを使わない")
        if llm["provider"] != "openai_chat":
            raise ValueError(f"unsupported provider {llm['provider']}")
        self.llm = llm
        self.mock = MockInterpreter(config)          # 編集意図の組み立て規則を共有（同じ量的対応表）
        self.features = [e["feature_id"] for e in config["interpreter"]["preference_lexicon"]]
        self.id = f"llm:{llm['provider']}:{llm['model']}:{llm['prompt_version']}"
        self.transport = transport or openai_chat_transport
        self._api_key = api_key
        self.calls = 0
        self.last_meta = None

    def _key(self):
        key = self._api_key or os.environ.get(self.llm["api_key_env"])
        if not key:
            raise ProviderError(f"環境変数 {self.llm['api_key_env']} が未設定")
        return key

    def _request(self, scene, utterance, selected_ids):
        objs = [{"object_id": o["object_id"], "type_id": o["type_id"],
                 "x": round(o["position_m"]["x"], 2), "z": round(o["position_m"]["z"], 2)} for o in scene["objects"]]
        user = json.dumps({"utterance": utterance, "selected_ids": selected_ids, "objects": objs,
                           "allowed_feature_ids": self.features,
                           "output_schema": {"edit": {"action": "|".join(ALLOWED_ACTIONS), "target_ids": ["id"],
                                                      "direction": "右|左|奥|手前|null", "small": "bool"},
                                             "evidence": [{"feature_id": "id", "polarity": "1|-1",
                                                           "source_span": "発話の抜き出し",
                                                           "scope": "|".join(ALLOWED_SCOPES)}],
                                             "clarification": "str|null"}},
                          ensure_ascii=False)
        return {"model": self.llm["model"], "temperature": self.llm.get("temperature", 0),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]}

    def _call(self, payload):
        if self.calls >= self.llm["max_calls"]:
            raise ProviderError(f"呼び出し上限 {self.llm['max_calls']} に到達")
        self.calls += 1
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + self._key()}
        url = self.llm.get("endpoint", "https://api.openai.com/v1/chat/completions")
        t0 = time.perf_counter()
        res = self.transport(url, headers, payload, self.llm["timeout_seconds"])
        meta = {"latency_ms": (time.perf_counter() - t0) * 1000, "usage": res.get("usage"),
                "model": res.get("model", self.llm["model"])}
        return res["choices"][0]["message"]["content"], meta

    # --------------------------------------------------------------- validate
    def _validate(self, raw, scene, utterance, selected_ids):
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("top-level must be object")
        ids = {o["object_id"] for o in scene["objects"]}
        evidence, dropped = [], []
        for ev in data.get("evidence") or []:
            span = str(ev.get("source_span", ""))
            ok = (ev.get("feature_id") in self.features and ev.get("polarity") in (1, -1)
                  and ev.get("scope") in ALLOWED_SCOPES and span and span in (utterance or ""))
            if not ok:
                dropped.append(ev)       # 発話に無い理由・未知の特徴は根拠にしない
                continue
            evidence.append({"feature_id": ev["feature_id"], "polarity": ev["polarity"], "source_span": span,
                             "evidence_type": "placement_evaluation" if ev["scope"] == "current_edit"
                             else "general_preference", "scope": ev["scope"], "matched": {"by": self.id}})
        if data.get("clarification"):
            return {"status": "clarification_required", "edit": None, "evidence": evidence,
                    "message": str(data["clarification"]), "interpreter_id": self.id, "dropped_evidence": dropped}
        e = data.get("edit")
        if e is None:
            if not evidence:
                return {"status": "failed", "edit": None, "evidence": [], "interpreter_id": self.id,
                        "message": "解釈できる操作・好みがありません", "dropped_evidence": dropped}
            return {"status": "ok", "edit": None, "evidence": evidence, "message": None,
                    "interpreter_id": self.id, "dropped_evidence": dropped}
        if e.get("action") not in ALLOWED_ACTIONS:
            raise ValueError(f"invalid action {e.get('action')}")
        targets = [t for t in (e.get("target_ids") or []) if t in ids]
        if not targets or len(targets) != len(e.get("target_ids") or []):
            # 存在しないIDや対象なしを補完しない
            return {"status": "clarification_required", "edit": None, "evidence": evidence, "interpreter_id": self.id,
                    "message": "対象を特定できません。クリックで選択するかIDで指定してください",
                    "dropped_evidence": dropped}
        # 量的対応表（少し=1m等）はモックと共通の規則で組み立てる
        cfg = self.mock.cfg
        text = {"move_delta": (e.get("direction") or ""), "approach": "木へ近づけ",
                "relocate": cfg["relocate"]["patterns"][0]}[e["action"]]
        if e["action"] == "move_delta" and e.get("direction") not in cfg["directions"]:
            raise ValueError("move_delta requires direction")
        text = ("少し" if e.get("small") else "") + text + " " + " ".join(targets)
        edit, clar, _ = self.mock._extract_edit(scene, text, [])
        edit["source"] = {"interpreter_id": self.id, "utterance": utterance, "small": bool(e.get("small"))}
        edit["target_resolution"] = "llm"
        return {"status": "ok", "edit": edit, "evidence": evidence, "message": None,
                "interpreter_id": self.id, "dropped_evidence": dropped}

    def interpret(self, scene, utterance, selected_ids, intent=None):
        if intent is not None:
            return self.mock.interpret(scene, utterance, selected_ids, intent)
        payload = self._request(scene, utterance, selected_ids or [])
        errors = []
        for attempt in range(self.llm["max_retries"] + 1):
            try:
                raw, meta = self._call(payload)
            except ProviderError:
                raise
            except Exception as ex:   # ネットワーク・HTTP エラー
                errors.append(repr(ex))
                continue
            try:
                out = self._validate(raw, scene, utterance, selected_ids or [])
                out["llm_meta"] = {**meta, "attempts": attempt + 1, "prompt_version": self.llm["prompt_version"],
                                   "raw_response": raw}
                self.last_meta = out["llm_meta"]
                return out
            except (ValueError, KeyError, TypeError) as ex:
                errors.append("schema_invalid: " + repr(ex))
        raise ProviderError(f"LLM解釈に失敗（{len(errors)}回）: {errors[-1] if errors else ''}")
