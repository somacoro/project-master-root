"""ペルソナLLM利用者（編集側とは別の履歴・役割）。

- 観察情報は build_observation()（構造化シーンの前後・変更内容・中立の提案説明・観察可能な対話）。画像はまだ渡さない（image=false）。
  将来画像を追加する場合はこの関数を差し替える。
- 応答: {"decision": "say"|"revise"|"accept"|"reject"|"finish", "utterance": str, "selected_object_id": str|null,
         "evaluated_proposal_id": str|null, "private_reason": str}
  say=新しい依頼・好みの発話（プレビューなし時）、revise=提示中の案への訂正発話、accept/reject=提示中の案の採否、finish=終了。
- 編集側へ渡すのは utterance・selected_object_id（クリック相当）・採否だけ。private_reason は評価ログ専用。
- 利用者役には比較条件名・推定重み・内部の学習判定・未提示の候補を見せない。
"""
import json
import math

from .llm_client import APIError, BudgetExceeded, LLMClient

DECISIONS = ("say", "revise", "accept", "reject", "finish")
CENTER = {"x": (5.0, 15.0), "z": (2.5, 7.5)}

SYSTEM = """あなたは3Dの広場配置編集システムを使う利用者を演じます。下のペルソナになりきって、システムに日本語で依頼し、提示された案を評価します。
システムの内部（どの方式か、好みの推定値など）はあなたには分かりません。見えるのは観察情報だけです。
広場は20m×10m（xが右、zが奥）。物体: tree（木）、bench（ベンチ）、stall（露店）。物体の選択（クリック）は selected_object_id で行えます。

各ターン、観察情報を受け取り、次のJSONだけを返します:
{"decision": "say|revise|accept|reject|finish", "utterance": "システムへの発話（say/revise のとき）",
 "selected_object_id": "クリックする物体ID または null", "evaluated_proposal_id": "評価した提示中の案のID または null",
 "private_reason": "判断の理由（システムには見えない）"}
規則:
- 提示中の案（pending_proposal）があるときだけ accept / reject / revise を使い、evaluated_proposal_id にその案のIDを書く。案がないときは say か finish。
- 提示されていない配置を評価しない。観察情報に書かれた位置・距離だけで判断する。
- 発話は普通の利用者の自然な日本語で、短く。システムの内部用語（特徴量・重み等）は使わない。
- 課題を終えて満足したら finish。"""


def persona_text(p):
    lines = [f"利用目的: {p['purpose']}", "継続的な好み: " + " ".join(p["lasting_preferences"])]
    if p.get("temporary"):
        lines.append("今回だけの事情: " + p["temporary"])
    lines += ["許容条件: " + " ".join(p["tolerance"]), "課題: " + " ".join(p["task"]), "話し方: " + p["speech"]]
    return "\n".join(lines)


def _nearest_tree(objs, o):
    trees = [t for t in objs if t["type_id"] == "tree" and t["object_id"] != o["object_id"]]
    if not trees:
        return None
    return round(min(math.hypot(o["position_m"]["x"] - t["position_m"]["x"], o["position_m"]["z"] - t["position_m"]["z"])
                     for t in trees), 1)


def _in_center(o):
    return CENTER["x"][0] <= o["position_m"]["x"] <= CENTER["x"][1] and CENTER["z"][0] <= o["position_m"]["z"] <= CENTER["z"][1]


def describe_objects(scene):
    out = []
    for o in scene["objects"]:
        row = {"id": o["object_id"], "type": o["type_id"], "x": round(o["position_m"]["x"], 1), "z": round(o["position_m"]["z"], 1),
               "in_center_area": _in_center(o)}
        if o["type_id"] == "bench":
            row["distance_to_nearest_tree_m"] = _nearest_tree(scene["objects"], o)
        out.append(row)
    return out


def build_observation(committed, pending=None, system_message=None, selected=None, turn=0, last_event=None):
    """利用者役への観察情報（構造化、画像なし）。pending は {"proposal_id","scene","description_neutral"}。"""
    obs = {"turn": turn, "image": False, "current_layout": describe_objects(committed), "selected_object_id": selected,
           "system_message": system_message, "last_event": last_event, "pending_proposal": None}
    if pending:
        before = {o["object_id"]: o for o in committed["objects"]}
        changes = []
        for o in pending["scene"]["objects"]:
            b = before.get(o["object_id"])
            if b and (abs(b["position_m"]["x"] - o["position_m"]["x"]) > 1e-6 or abs(b["position_m"]["z"] - o["position_m"]["z"]) > 1e-6):
                ch = {"id": o["object_id"], "from": [round(b["position_m"]["x"], 1), round(b["position_m"]["z"], 1)],
                      "to": [round(o["position_m"]["x"], 1), round(o["position_m"]["z"], 1)],
                      "moved_m": round(math.hypot(o["position_m"]["x"] - b["position_m"]["x"], o["position_m"]["z"] - b["position_m"]["z"]), 1),
                      "in_center_area_after": _in_center(o)}
                if o["type_id"] == "bench":
                    ch["distance_to_nearest_tree_m"] = {"before": _nearest_tree(committed["objects"], b),
                                                        "after": _nearest_tree(pending["scene"]["objects"], o)}
                changes.append(ch)
        obs["pending_proposal"] = {"proposal_id": pending["proposal_id"], "description": pending["description_neutral"],
                                   "changes": changes}
    return obs


class PersonaAgent:
    def __init__(self, config, persona_id, persona, transport=None, api_key=None):
        self.persona_id = persona_id
        self.client = LLMClient(config, "persona_user", transport=transport, api_key=api_key)
        self.messages = [{"role": "system", "content": SYSTEM + "\n\n【あなたのペルソナ】\n" + persona_text(persona)}]
        self.call_meta = {}
        self.max_retries = config["roles"]["persona_user"].get("max_retries", 1)

    def act(self, obs):
        """観察 → 応答（検証済み）。戻り値 (response, diagnostics)。失敗時は APIError/BudgetExceeded/ValueError。"""
        self.messages.append({"role": "user", "content": json.dumps(obs, ensure_ascii=False)})
        pending_id = (obs.get("pending_proposal") or {}).get("proposal_id")
        valid_ids = {o["id"] for o in obs["current_layout"]}
        errors = []
        for attempt in range(self.max_retries + 1):
            content, rec = self.client.chat(self.messages, meta={"purpose": "persona_act", **self.call_meta})
            try:
                r = json.loads(content)
                d = r.get("decision")
                if d not in DECISIONS:
                    raise ValueError(f"invalid decision {d}")
                if d in ("accept", "reject", "revise"):
                    if pending_id is None:
                        raise ValueError(f"{d} without pending proposal")
                    if r.get("evaluated_proposal_id") != pending_id:
                        raise ValueError(f"evaluated_proposal_id {r.get('evaluated_proposal_id')} != shown {pending_id}")
                if d in ("say", "revise") and not str(r.get("utterance") or "").strip():
                    raise ValueError("empty utterance")
                sel = r.get("selected_object_id")
                if sel is not None and sel not in valid_ids:
                    raise ValueError(f"unknown object {sel}")
                self.messages.append({"role": "assistant", "content": content})
                return r, {"attempts": attempt + 1, "errors": errors, "usage": {k: rec.get(k) for k in
                           ("prompt_tokens", "completion_tokens", "reasoning_tokens", "cost_usd")}, "call_id": rec["call_id"]}
            except ValueError as e:
                errors.append(str(e)[:120])
                self.messages.append({"role": "assistant", "content": content})
                self.messages.append({"role": "user", "content": json.dumps(
                    {"format_error": str(e)[:120], "instruction": "規則に従い、JSONだけを返し直してください。"}, ensure_ascii=False)})
        raise ValueError("persona response invalid after retries: " + " | ".join(errors))
