"""次版の中心比較の候補選択（sel-ab-v1）。A と B は同じ LLM・同じ生成設定・同じ共通プロンプト・同じ履歴・同じ候補で、
入力の preference_state 欄だけが違う（A は null、B は stated.selection_state の結果）。

- 候補の記述（candidate_descriptions_v2）: 参照木までの距離と最寄りの木までの距離を分けて示す（数値精度は共通）。
  特徴量（shade_proximity 等）とその説明は渡さない（H のプロンプトの「2.5m 付近」の説明による事前の傾きを、A・B の両方から除く）。
- 応答の検証・失敗の扱い（不正な候補ID・形式不正・通信失敗の再試行と SelectorError）は A・B で共通。
- 正解状態（oracle）を入れる条件は診断専用で、この選択器は状態の中身を区別しない（呼び出し側が条件名を記録する）。
"""
import copy
import hashlib
import json
import math
import time
import urllib.error

from ..selectors import SelectorError

PROMPT_VERSION = "sel-ab-v2"          # v2（2026-12-03 夜）: 候補が保証しない指示（数値の操作目標）を「満たしている」と書かない
SYSTEM_PROMPT_AB = """あなたは都市広場（20m×10m、x右・z奥）の配置編集を手伝うアシスタントです。利用者のこれまでの対話（利用者の発話、システムの説明と確認、採否）と現在の要求から、candidates の中で利用者に最も合う候補を1つ選びます。
- 候補はすべて幾何制約と、システムが解釈した操作の種類（動かす物体、近づける・離す・置き直す）を満たしています。数値の距離の指示（今回の操作目標）は候補の生成では保証していないので、候補の距離で確かめてください。candidate_id は必ず candidates の中から選びます。
- current_request は現在の要求です。structured はシステムが構造化した内容（今回の操作目標・同じ要求の中の相対的な希望）です。今回の指示は、過去の好みより優先します。
- 距離: distance_to_reference_tree_m は参照する木（reference_tree_id）までの水平中心距離、distance_to_nearest_tree_m は最寄りの木までの距離です。moved_m は元の位置からの移動量です。presented_proposals は、これまでに提示した案（description_turn の手番の説明）の参照木までの距離です。
- preference_state は、システムがこれまでの観測から整理した利用者の情報です。null の場合は提供されていません（好みが無いという意味ではありません）。
  stated_by_user は利用者が明言し、今回の対象・課題に当てはまる内容。estimated_boundaries は提示した案への評価から推定した受容境界の制約で、L・U の範囲は境界の仮説が取り得る範囲です（利用者の受容帯・希望帯そのものではありません）。
  uncertain は適用範囲が言われていない等で未確定の情報、not_applicable は別の物体・別の課題・別の要求について述べられた情報です。
  状態に無いことは、利用者が否定したことを意味しません。
- 利用者に合う距離が読み取れない場合は、移動量が小さい候補を優先してください。
- 出力は JSON のみ: {"candidate_id": "...", "reason": "短い理由"}"""

CONDITIONS = {"llm_A_history": False, "llm_B_state": True}
ORACLE_CONDITION = "llm_D_oracle_diag"           # 診断専用（固定履歴の診断だけ。B の成績に混ぜない）


def _dist(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def resolve_reference(scene, given=None, proposal_ref=None, fallback_evidence_ref=None):
    """参照木（v1.1 と同じ順: 明示ID → 提示案の要求の参照 → 木が1本ならその木 → 有効な証拠の参照木）。戻り値 (id|None, how)。
    木が複数で決められない場合は None（距離情報は最寄りの木だけになり、状態の適用は保留される）。"""
    trees = [o["object_id"] for o in scene["objects"] if o["type_id"] == "tree"]
    if given:
        return (given, "explicit_id") if given in trees else (None, "explicit_id_not_a_tree")
    if proposal_ref in trees:
        return proposal_ref, "request_reference"
    if len(trees) == 1:
        return trees[0], "single_tree"
    if fallback_evidence_ref in trees:
        return fallback_evidence_ref, "latest_evidence_reference"
    return None, ("no_tree" if not trees else "multiple_trees_unresolved")


def candidate_descriptions_v2(cands, targets, reference_id, decimals=2):
    """A・B 共通の候補の記述。候補の順・ID は生成順のまま。"""
    out = []
    for c in cands:
        objs = {o["object_id"]: o for o in c["scene"]["objects"]}
        trees = [o for o in c["scene"]["objects"] if o["type_id"] == "tree"]
        row = {"candidate_id": c["candidate_id"], "moved_m": round(c["moved_m"], decimals), "targets": {}}
        for tid in targets:
            p = objs[tid]["position_m"]
            near = min((_dist(p, t["position_m"]) for t in trees if t["object_id"] != tid), default=None)
            ref = objs.get(reference_id) if reference_id else None
            row["targets"][tid] = {"new_xz": [round(p["x"], decimals), round(p["z"], decimals)],
                                   "distance_to_reference_tree_m": round(_dist(p, ref["position_m"]), decimals) if ref else None,
                                   "distance_to_nearest_tree_m": round(near, decimals) if near is not None else None}
        out.append(row)
    return out


def presented_entry(scene, target_ids, reference_id, turn, decimals=2):
    """これまでに提示した案の観察可能な距離（A・B 共通）。B の推定が使う「評価した案の距離」を A にも同じ形で渡す。"""
    objs = {o["object_id"]: o for o in scene["objects"]}
    tid = target_ids[0] if len(target_ids) == 1 else None
    ref = objs.get(reference_id) if reference_id else None
    d = round(_dist(objs[tid]["position_m"], ref["position_m"]), decimals) if (tid and ref and tid in objs) else None
    return {"description_turn": turn, "target_ids": list(target_ids), "reference_tree_id": reference_id, "distance_to_reference_tree_m": d}


def build_user(common, state):
    """共通部分（common）に preference_state 欄だけを足す。キーの順は固定。"""
    return {"dialogue_history": common["dialogue_history"], "presented_proposals": common.get("presented_proposals", []),
            "current_request": common["current_request"], "objects": common["objects"], "site": common["site"],
            "reference_tree_id": common["reference_tree_id"], "candidates": common["candidates"], "preference_state": state}


def make_common(history, request_text, structured, scene, cand_desc, reference_id, history_max_turns, decimals=2, presented=None):
    objs = [{"object_id": o["object_id"], "type_id": o["type_id"], "x": round(o["position_m"]["x"], decimals),
             "z": round(o["position_m"]["z"], decimals)} for o in scene["objects"]]
    return {"dialogue_history": [{"turn": d.get("turn"), "role": d.get("role"), "text": d.get("text")} for d in history][-history_max_turns:],
            "current_request": {"text": request_text, "structured": structured}, "objects": objs, "site": "20m x 10m, x右・z奥",
            "reference_tree_id": reference_id, "candidates": cand_desc, "presented_proposals": list(presented or [])}


def sha(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def normalized_without_state(payload):
    """比較用: API に送る本文から preference_state を除き、通信管理用の値（無い前提だが念のため）を除く。"""
    p = copy.deepcopy(payload)
    for m in p["messages"]:
        if m["role"] == "user":
            u = json.loads(m["content"])
            u.pop("preference_state", None)
            m["content"] = json.dumps(u, ensure_ascii=False, sort_keys=True)
    for k in ("request_id", "user", "metadata"):
        p.pop(k, None)
    return p


def payloads_differ_only_in_state(pa, pb):
    """A・B の API 本文（生成設定を含む）が preference_state 欄以外で同一か。戻り値 (bool, 違うキー)。"""
    na, nb = normalized_without_state(pa), normalized_without_state(pb)
    diff = sorted(k for k in set(na) | set(nb) if na.get(k) != nb.get(k))
    return not diff, diff


class ABSelector:
    """provider: openai_chat（実API）。役割 ab_selector の生成設定（A・B 共通）で呼ぶ。偽の通信は transport で差し替える。"""

    def __init__(self, config, transport=None, api_key=None):
        h = config.get("ab_selector") or {}
        if not (h.get("provider") and h.get("model")):
            raise SelectorError("not_configured", "ab_selector.provider / model が未設定（A／B の候補選択は未接続）")
        if h["provider"] != "openai_chat":
            raise SelectorError("not_configured", f"unsupported provider {h['provider']}")
        if h.get("max_calls") is None:
            raise SelectorError("not_configured", "ab_selector.max_calls（呼び出し上限）が未設定のため実APIを使わない")
        self.h = h
        self.id = f"ab_selector:{h['provider']}:{h['model']}:{PROMPT_VERSION}"
        from ..llm_client import LLMClient
        self.client = LLMClient(config, "ab_selector", transport=transport, api_key=api_key, model=h["model"])
        self.calls = 0
        self.call_meta = None

    def messages(self, common, state):
        return [{"role": "system", "content": SYSTEM_PROMPT_AB},
                {"role": "user", "content": json.dumps(build_user(common, state), ensure_ascii=False)}]

    def api_payload(self, common, state):
        """実際に送る本文（生成設定を含む）。A・B の比較・記録に使う。"""
        return self.client.build(self.messages(common, state))

    def select(self, common, state, condition):
        """state: A は None、B は selection_state、診断 D は正解状態。戻り値は history_llm と同じ形。失敗は SelectorError。"""
        ids = {c["candidate_id"] for c in common["candidates"]}
        msgs = self.messages(common, state)
        payload = self.client.build(msgs)
        rec_meta = {"selector_id": self.id, "condition": condition, "state_shown": state is not None,
                    "common_sha": sha(normalized_without_state(payload)), "state_sha": sha(state) if state is not None else None,
                    "payload_chars": len(json.dumps(msgs, ensure_ascii=False))}
        from ..llm_client import APIError, BudgetExceeded
        errors, tries, t0 = [], [], time.perf_counter()
        for attempt in range(self.h.get("max_retries", 1) + 1):
            if self.calls >= self.h["max_calls"]:
                raise SelectorError("call_limit", f"呼び出し上限 {self.h['max_calls']} に到達", {"errors": errors, "attempt_log": tries, **rec_meta})
            self.calls += 1
            try:
                raw, rec = self.client.chat(msgs, meta={"purpose": "ab_select", "condition": condition, **(self.call_meta or {})})
            except BudgetExceeded as ex:
                raise SelectorError("budget_exceeded", str(ex), {"errors": errors, "attempt_log": tries, **rec_meta})
            except APIError as ex:
                if ex.code in ("no_api_key", "env_unavailable", "not_configured"):
                    raise SelectorError("provider_error", str(ex), {"errors": errors, "attempt_log": tries, **rec_meta})
                errors.append(f"provider_error: {ex}")
                tries.append({"attempt": attempt + 1, "raw": None, "error": str(ex)[:300]})
                continue
            except (TimeoutError, urllib.error.URLError, OSError) as ex:
                errors.append(f"provider_error: {ex!r}")
                tries.append({"attempt": attempt + 1, "raw": None, "error": repr(ex)[:300]})
                continue
            tries.append({"attempt": attempt + 1, "raw": raw, "call_id": rec["call_id"], "cost_usd": rec["cost_usd"],
                          "prompt_tokens": rec["prompt_tokens"], "completion_tokens": rec["completion_tokens"]})
            try:
                data = json.loads(raw)
                cid = data.get("candidate_id")
            except (ValueError, AttributeError):
                errors.append("schema_invalid")
                tries[-1]["error"] = "schema_invalid"
                continue
            if cid not in ids:
                errors.append(f"invalid_candidate_id: {cid!r}")
                tries[-1]["error"] = f"invalid_candidate_id: {cid!r}"
                continue
            return {"condition": condition, "candidate_id": cid, "rationale": str(data.get("reason", ""))[:300],
                    "meta": {**rec_meta, "mock": False, "attempts": attempt + 1, "errors": errors, "call_id": rec["call_id"],
                             "call_ids": [x.get("call_id") for x in tries if x.get("call_id")],
                             "cost_usd": rec["cost_usd"], "cost_usd_all_attempts": round(sum(x.get("cost_usd") or 0 for x in tries), 6),
                             "usage": {"prompt_tokens": rec["prompt_tokens"], "completion_tokens": rec["completion_tokens"]},
                             "latency_ms": (time.perf_counter() - t0) * 1000, "raw_response": raw, "attempt_log": tries}}
        last = errors[-1] if errors else ""
        code = ("invalid_candidate_id" if last.startswith("invalid") else "schema_invalid" if last == "schema_invalid" else "provider_error")
        raise SelectorError(code, f"A／B の候補選択に失敗（{len(errors)}回）: {last}", {"errors": errors, "attempt_log": tries, **rec_meta})
