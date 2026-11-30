"""候補選択の3条件（同じ共通候補集合から選ぶ）。

- no_preference: 過去の好みを使わない。U=0 とみなし変更量最小（同点は生成順）。
- explicit_state: 保持・更新した選好状態（使用中 learner の重み）で U_w − λ·変更コスト 最大。
- history_llm: 観察可能な対話履歴・現在の要求・配置・候補の説明から LLM が候補IDを1つ選ぶ。
  推定重み・評価用の真の好み・模擬利用者の秘密情報は渡さない。
  失敗（不正ID・API失敗・タイムアウト・上限）は SelectorError。黙って別方式に切り替えない。
"""
import json
import math
import os
import time
import urllib.error
import urllib.request

CONDITIONS = ("no_preference", "history_llm", "explicit_state")    # distance_* は session.DIST_CONDS
SELECTOR_VERSION = "selectors-v1"


class SelectorError(RuntimeError):
    def __init__(self, code, message, meta=None):
        super().__init__(message)
        self.code, self.meta = code, meta or {}


def select_by_weights(planner, cands, weights, condition):
    ranked = planner.rank(cands, weights)
    best = ranked[0]
    return {"condition": condition, "candidate_id": best["candidate_id"], "ranked_ids": [c["candidate_id"] for c in ranked],
            "rationale": ("過去の好みを使わず、変更量が最小の候補" if condition == "no_preference"
                          else "選好状態の重みによる効用−変更コストが最大の候補"),
            "score": best["score"], "utility": best["utility"], "meta": {"selector_version": SELECTOR_VERSION}}


def _nearest_tree(scene, oid):
    o = next(o for o in scene["objects"] if o["object_id"] == oid)
    trees = [t for t in scene["objects"] if t["type_id"] == "tree" and t["object_id"] != oid]
    if not trees:
        return None
    return round(min(math.hypot(o["position_m"]["x"] - t["position_m"]["x"], o["position_m"]["z"] - t["position_m"]["z"])
                     for t in trees), 2)


def candidate_descriptions(cands, registry, targets):
    """LLM に渡す候補の説明（観察可能な幾何量と特徴値のみ）。"""
    out = []
    for c in cands:
        row = {"candidate_id": c["candidate_id"], "moved_m": round(c["moved_m"], 2),
               "features": {k: round(v, 3) for k, v in c["features"]["values_by_id"].items()},
               "targets": {}}
        for tid in targets:
            row["targets"][tid] = {"new_xz": c["target_positions"][tid],
                                   "distance_to_nearest_tree_m": _nearest_tree(c["scene"], tid)}
        out.append(row)
    return out


SYSTEM_PROMPT = """あなたは都市広場の配置編集を手伝うアシスタントです。利用者のこれまでの対話（発話と提案への採否）から利用者の好みを推測し、
現在の要求に対して候補の中から最も利用者に合うものを1つ選びます。
- 候補はすべて現在の指示と幾何制約を満たしています。候補IDは必ず candidates の中から選びます。
- 特徴の意味: shade_proximity=各ベンチから最寄りの木までの距離が2.5m付近ほど大きい（0〜1）。central_openness=広場中央の空き具合（0〜1）。
- 好みが読み取れない場合は、移動量が小さい候補を優先してください。
- 出力は JSON のみ: {"candidate_id": "...", "reason": "短い理由"}"""


class HistoryLLMSelector:
    """履歴LLM条件。provider: openai_chat（実API）/ mock_first（接続確認専用、評価対象外）。"""

    def __init__(self, config, transport=None, api_key=None):
        h = config["history_llm"]
        self.h = h
        if not (h.get("provider") and h.get("model")):
            raise SelectorError("not_configured", "history_llm.provider / model が未設定（履歴LLM条件は未接続）")
        if h["provider"] == "mock_first":
            if not h.get("allow_mock"):
                raise SelectorError("not_configured", "mock_first は allow_mock=true の時だけ使用可（評価対象外）")
        elif h["provider"] == "openai_chat":
            if h.get("max_calls") is None:
                raise SelectorError("not_configured", "history_llm.max_calls（呼び出し上限）が未設定のため実APIを使わない")
        else:
            raise SelectorError("not_configured", f"unsupported provider {h['provider']}")
        self.is_mock = h["provider"] == "mock_first"
        self.id = f"history_llm:{h['provider']}:{h['model']}:{h['prompt_version']}"
        self.client = None
        if not self.is_mock:
            from .llm_client import LLMClient
            self.client = LLMClient(config, "history_selector", transport=transport, api_key=api_key, model=h["model"])
        self.calls = 0

    def _http(self, url, headers, payload, timeout):
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))

    def build_payload(self, history, request_text, scene, cands_desc):
        objs = [{"object_id": o["object_id"], "type_id": o["type_id"], "x": round(o["position_m"]["x"], 2),
                 "z": round(o["position_m"]["z"], 2)} for o in scene["objects"]]
        user = {"dialogue_history": history[-self.h.get("history_max_turns", 30):],
                "current_request": request_text, "objects": objs, "site": "20m x 10m, x右・z奥",
                "candidates": cands_desc}
        return {"model": self.h["model"], "temperature": self.h.get("temperature", 0),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                             {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]}

    def select(self, history, request_text, scene, cands, registry, targets):
        desc = candidate_descriptions(cands, registry, targets)
        ids = {c["candidate_id"] for c in cands}
        payload = self.build_payload(history, request_text, scene, desc)
        t0 = time.perf_counter()
        if self.is_mock:
            cid = cands[0]["candidate_id"]
            return {"condition": "history_llm", "candidate_id": cid, "rationale": "MOCK: 先頭候補（評価対象外）",
                    "meta": {"selector_id": self.id, "mock": True, "latency_ms": 0.0, "usage": None,
                             "attempts": 0, "payload_chars": len(json.dumps(payload, ensure_ascii=False))}}
        errors = []
        for attempt in range(self.h.get("max_retries", 1) + 1):
            if self.calls >= self.h["max_calls"]:
                raise SelectorError("call_limit", f"呼び出し上限 {self.h['max_calls']} に到達",
                                    {"errors": errors, "selector_id": self.id})
            self.calls += 1
            from .llm_client import APIError, BudgetExceeded
            try:
                raw, rec = self.client.chat(payload["messages"], meta={"purpose": "select_candidate", **(getattr(self, "call_meta", None) or {})})
            except BudgetExceeded as ex:
                raise SelectorError("budget_exceeded", str(ex), {"errors": errors, "selector_id": self.id})
            except APIError as ex:
                if ex.code in ("no_api_key", "env_unavailable", "not_configured"):
                    raise SelectorError("provider_error", str(ex), {"selector_id": self.id})
                errors.append(f"provider_error: {ex}")
                continue
            except (TimeoutError, urllib.error.URLError, OSError) as ex:
                code = "timeout" if "timed out" in repr(ex).lower() or isinstance(ex, TimeoutError) else "provider_error"
                errors.append(f"{code}: {ex!r}")
                continue
            meta = {"selector_id": self.id, "mock": False, "attempts": attempt + 1,
                    "usage": {"prompt_tokens": rec["prompt_tokens"], "completion_tokens": rec["completion_tokens"],
                              "total_tokens": rec["prompt_tokens"] + rec["completion_tokens"],
                              "reasoning_tokens": rec.get("reasoning_tokens")},
                    "cost_usd": rec["cost_usd"], "call_id": rec["call_id"],
                    "latency_ms": (time.perf_counter() - t0) * 1000, "raw_response": raw}
            try:
                data = json.loads(raw)
                cid = data.get("candidate_id")
            except (ValueError, AttributeError):
                errors.append("schema_invalid")
                continue
            if cid not in ids:
                errors.append(f"invalid_candidate_id: {cid!r}")
                continue
            return {"condition": "history_llm", "candidate_id": cid, "rationale": str(data.get("reason", ""))[:300],
                    "meta": meta}
        code = "invalid_candidate_id" if errors and errors[-1].startswith("invalid") else \
            ("timeout" if errors and errors[-1].startswith("timeout") else
             ("schema_invalid" if errors and errors[-1] == "schema_invalid" else "provider_error"))
        raise SelectorError(code, f"履歴LLMの選択に失敗（{len(errors)}回）: {errors[-1] if errors else ''}",
                            {"errors": errors, "selector_id": self.id,
                             "latency_ms": (time.perf_counter() - t0) * 1000})


# ---------------------------------------------------------------- 文脈付きメモリLLM（条件 M、ctx-mem-v1）
CTX_MEMORY_PROMPT = """あなたは都市広場の配置編集を手伝うアシスタントです。利用者の好みを「文脈付きのメモ」として保持し、現在の要求に合う候補を1つ選びます。
入力: memory（これまでのメモ）、new_dialogue（前回からの新しいやり取り: 利用者の発話・システムの説明と確認・採否）、current_task、current_request、target、candidates。
1. memory を更新する。利用者が実際に述べた好み・評価だけを書く（推測した理由を書かない）。各メモに context を付ける:
   scope は this_object（その物体だけ）／task（その課題の中だけ）／general（普段の好み）／unknown（範囲が述べられていない）。
   object_id・task_id はそのメモが述べられた物体・課題。取り消された好みは削除する。メモは最大20件、各120字以内。
2. 現在の target・current_task に当てはまるメモだけを使い、candidates から1つ選ぶ。当てはまるメモが無い、または範囲が unknown のメモしか無ければ、
   移動量が小さい候補を優先する。候補はすべて現在の指示と幾何制約を満たしている。candidate_id は必ず candidates から選ぶ。
出力は JSON のみ: {"memory": [{"memory_id": "m1", "statement": "...", "context": {"scope": "...", "object_id": "...|null", "task_id": "...|null"}}],
 "used_memory_ids": ["m1"], "candidate_id": "...", "reason": "短い理由"}"""
CTX_MEMORY_VERSION = "ctx-mem-v1"


class ContextMemorySelector:
    """条件 M: 観察可能な対話から文脈付きのメモを作り、関連するメモで候補を選ぶ（本環境向けの比較方式。先行研究の再現ではない）。
    メモは session の pref["context_memory"] に保存し、選択のたびに1回の呼び出しで更新と選択を行う。provider: openai_chat／mock_first（評価対象外）。"""

    def __init__(self, config, transport=None, api_key=None):
        h = config.get("context_memory_llm") or {}
        if not (h.get("provider") and h.get("model")):
            raise SelectorError("not_configured", "context_memory_llm.provider / model が未設定")
        self.h, self.is_mock = h, h["provider"] == "mock_first"
        if self.is_mock and not h.get("allow_mock"):
            raise SelectorError("not_configured", "mock_first は allow_mock=true の時だけ")
        self.id = f"context_memory_llm:{h['provider']}:{h['model']}:{CTX_MEMORY_VERSION}"
        self.client = None
        if not self.is_mock:
            from .llm_client import LLMClient
            if h.get("max_calls") is None:
                raise SelectorError("not_configured", "context_memory_llm.max_calls が未設定")
            self.client = LLMClient(config, "history_selector", transport=transport, api_key=api_key, model=h["model"])
        self.calls = 0

    def build_payload(self, memory, new_dialogue, task_id, request_text, scene, cands_desc, targets):
        objs = [{"object_id": o["object_id"], "type_id": o["type_id"], "x": round(o["position_m"]["x"], 2), "z": round(o["position_m"]["z"], 2)}
                for o in scene["objects"]]
        user = {"memory": memory, "new_dialogue": new_dialogue, "current_task": task_id, "current_request": request_text,
                "target": targets, "objects": objs, "candidates": cands_desc}
        return [{"role": "system", "content": CTX_MEMORY_PROMPT}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]

    def select(self, state, dialogue, task_id, request_text, scene, cands, registry, targets):
        """state = pref["context_memory"]（{"entries": [...], "last_turn": n}）。戻り値は history_llm と同じ形。state を更新する。"""
        new = [d for d in dialogue if d["turn"] > state.get("last_turn", 0)]
        desc = candidate_descriptions(cands, registry, targets)
        ids = {c["candidate_id"] for c in cands}
        msgs = self.build_payload(state.get("entries", []), new, task_id, request_text, scene, desc, targets)
        if self.is_mock:
            state["last_turn"] = dialogue[-1]["turn"] if dialogue else 0
            return {"condition": "context_memory_llm", "candidate_id": cands[0]["candidate_id"], "rationale": "MOCK: 先頭候補（評価対象外）",
                    "meta": {"selector_id": self.id, "mock": True, "payload_chars": len(json.dumps(msgs, ensure_ascii=False)), "used_memory_ids": []}}
        from .llm_client import APIError, BudgetExceeded
        errors = []
        for attempt in range(self.h.get("max_retries", 1) + 1):
            if self.calls >= self.h["max_calls"]:
                raise SelectorError("call_limit", f"呼び出し上限 {self.h['max_calls']}", {"errors": errors})
            self.calls += 1
            try:
                raw, rec = self.client.chat(msgs, meta={"purpose": "context_memory_select", **(getattr(self, "call_meta", None) or {})})
            except BudgetExceeded as ex:
                raise SelectorError("budget_exceeded", str(ex), {"errors": errors})
            except (APIError, OSError) as ex:
                errors.append(f"provider_error: {ex}")
                continue
            try:
                data = json.loads(raw)
                cid = data.get("candidate_id")
                mem = data.get("memory")
                if not isinstance(mem, list):
                    raise ValueError("memory must be a list")
            except (ValueError, AttributeError) as ex:
                errors.append(f"schema_invalid: {ex}")
                continue
            if cid not in ids:
                errors.append(f"invalid_candidate_id: {cid!r}")
                continue
            state["entries"] = [m for m in mem if isinstance(m, dict)][:20]
            state["last_turn"] = dialogue[-1]["turn"] if dialogue else 0
            return {"condition": "context_memory_llm", "candidate_id": cid, "rationale": str(data.get("reason", ""))[:300],
                    "meta": {"selector_id": self.id, "mock": False, "attempts": attempt + 1, "call_id": rec["call_id"], "cost_usd": rec["cost_usd"],
                             "used_memory_ids": data.get("used_memory_ids") or [], "raw_response": raw}}
        raise SelectorError("provider_error" if not errors or errors[-1].startswith("provider") else errors[-1].split(":")[0],
                            f"文脈付きメモリLLMの選択に失敗: {errors[-1] if errors else ''}", {"errors": errors})
