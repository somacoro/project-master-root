"""LLMInterpreterV6（interp-prompt-v6）。v5 の処理（編集・距離の評価・確認への回答・続き・撤回）はそのまま使い、
述べられた距離（stated_distances）を lang.validate_stated で検証して足す。v14 の llm_interpreter.py は変更しない。"""
import copy
import json

from ..llm_interpreter import PROMPT_V5, LLMInterpreter
from . import lang as NL

PROMPT_V6 = PROMPT_V5 + "\n" + NL.STATED_RULE_V6


class LLMInterpreterV6(LLMInterpreter):
    def __init__(self, config, transport=None, api_key=None):
        if config["llm"].get("prompt_version") != NL.PROMPT_VERSION:
            raise ValueError(f"LLMInterpreterV6 には llm.prompt_version={NL.PROMPT_VERSION} が必要")
        c = copy.deepcopy(config)
        c["llm"]["prompt_version"] = "interp-prompt-v5"         # 親の検査・v5 の処理を通すため（本文は下で v6 に差し替える）
        super().__init__(c, transport=transport, api_key=api_key)
        self.llm = dict(self.llm, prompt_version=NL.PROMPT_VERSION)
        self.system_prompt = PROMPT_V6
        self.v6 = True
        self.id = f"llm:{self.llm['provider']}:{self.llm['model']}:{NL.PROMPT_VERSION}"
        self.domain = tuple(((config.get("stated_distance") or {}).get("value_domain_m")) or (0.0, 30.0))

    def _request(self, scene, utterance, selected_ids, pending=None, dctx=None):
        payload = super()._request(scene, utterance, selected_ids, pending, dctx)
        user = json.loads(payload["messages"][1]["content"])
        user["output_schema"].update(NL.STATED_SCHEMA)
        payload["messages"][1]["content"] = json.dumps(user, ensure_ascii=False)
        return payload

    def interpret(self, scene, utterance, selected_ids, intent=None, context=None):
        out = super().interpret(scene, utterance, selected_ids, intent=intent, context=context)
        if intent is not None:
            return out
        raw = (out.get("llm_meta") or {}).get("raw_response") or "{}"
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        d = NL.validate_stated(data, utterance, scene, selected_ids, domain=self.domain)
        out.update(d)
        out["stated_validator"] = NL.VALIDATOR_VERSION
        # 言明（または検証で捨てた言明）だけの発話も、状態に記録する（捨てたものは「抽出・検証の失敗」として B の uncertain に出る）
        if out["status"] == "failed" and (NL.has_stated(d) or d["stated_drops"]) and \
                out.get("error_code") in (None, "unsupported_operation", "interpretation_failed"):
            out.update(status="ok", error_code=None, message=None)
        return out
