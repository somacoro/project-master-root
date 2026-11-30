"""ペルソナ評価ランナーの検証用の偽の通信（実通信なし・評価対象外）。版: dist-fake-v1
実際の LLMInterpreter（v5）・PersonaAgent・HistoryLLMSelector・ContextMemorySelector を通し、送受信の記録・失敗・再開を確かめる。
- 役割は system プロンプトで見分ける。解釈器には v5 の形の JSON を返す（距離の項目は dist-rule-v1.1 と同じ規則）。
- 利用者役は台本（課題1: ベンチ1を近づける→遠すぎる→採用→ベンチ2を任せる→採用→終了、課題2: 任せる→採用→終了）。
- fail_on: その番号の呼び出し（1始まり）で OSError（通信断）を起こす。
"""
import json
import re

from plaza_backend import distance_lang as DL

VERSION = "dist-fake-v1"


class Fake:
    def __init__(self, fail_on=(), fail_persona_call=None):
        self.n, self.fail_on, self.calls = 0, set(fail_on), []
        self.fail_persona_call, self.persona_n = fail_persona_call, 0

    def __call__(self, url, headers, payload, timeout):
        self.n += 1
        sysm, user = payload["messages"][0]["content"], payload["messages"][-1]["content"]
        role = ("interpreter" if "【距離の評価" in sysm else "memory" if "文脈付きのメモ" in sysm else
                "history" if "候補の中から最も利用者に合う" in sysm else "persona")
        self.calls.append(role)
        if role == "persona":
            self.persona_n += 1
        if self.n in self.fail_on or (role == "persona" and self.persona_n == self.fail_persona_call):
            raise OSError("fake network down")
        out = getattr(self, role)(payload, user)
        return {"choices": [{"message": {"content": json.dumps(out, ensure_ascii=False)}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1200, "completion_tokens": 40}, "model": "fake"}

    def interpreter(self, payload, user):
        u = json.loads(user)
        t, sel = u["utterance"], u["selected_ids"]
        act = ("approach" if "近づけ" in t else "retreat" if "離し" in t else "relocate" if "いい感じ" in t else None)
        if u.get("preview") and ("遠すぎ" in t or "近すぎ" in t) and act is None:
            act = None
        edit = {"action": act, "target_ids": sel, "direction": None, "small": "少し" in t,
                "reference_type": "tree" if act in ("approach", "retreat") else None} if act and sel else None
        ctx = {"pending": u.get("preview"), "has_presented": True, "distance_question": u.get("distance_question")}
        d = DL.rule_extract(t, ctx, edit)
        fb = d["distance_feedback"]
        return {"edit": edit, "preview_correction": None, "withdraw": False, "evidence": [], "clarification": None,
                "edit_exception": False, "retractions": [], "unhandled": [],
                "distance_feedback": {"kind": fb["kind"], "source_span": fb["source_span"], "reference_id": None} if fb else None,
                "distance_scope": {"kind": "unknown", "source_span": None},
                "scope_answer": (d["scope_answer"] or {}).get("answer"), "continues_previous": d["continues_previous"],
                "distance_retract": bool(d["distance_retract"])}

    def history(self, payload, user):
        u = json.loads(user)
        return {"candidate_id": u["candidates"][0]["candidate_id"], "reason": "fake"}

    def memory(self, payload, user):
        u = json.loads(user)
        return {"memory": u["memory"], "used_memory_ids": [], "candidate_id": u["candidates"][0]["candidate_id"], "reason": "fake"}

    def persona(self, payload, user):
        """台本: 課題1 はベンチ1を近づける（実行できなければ離す）→「木から遠すぎる」→ 採用 → ベンチ2を任せる → 採用 → 終了。
        課題2（次の配置課題の知らせの後）はベンチ2を任せる → 採用 → 終了。観察に応じて進む。"""
        msgs = payload["messages"]
        obs = json.loads(user) if user.startswith("{") else {}
        if "format_error" in obs:
            obs = json.loads(msgs[-3]["content"])
        pid = (obs.get("pending_proposal") or {}).get("proposal_id")
        starts = [i for i, m in enumerate(msgs) if m["role"] == "user" and "次の配置課題" in m["content"]]
        seg = msgs[starts[0]:] if starts else msgs
        mine = [json.loads(m["content"]) for m in seg if m["role"] == "assistant"]
        say_to = lambda oid: [d for d in mine if d["decision"] == "say" and d.get("selected_object_id") == oid]
        if starts:
            if not say_to("bench-002"):
                return self._p("say", "こっちのベンチをいい感じに配置して", "bench-002")
            return self._p("accept", None, None, pid) if pid else self._p("finish")
        b1_done = any(d["decision"] == "accept" for d in mine) or len(say_to("bench-001")) >= 2 and not pid
        if not b1_done:
            if pid:
                return self._p("revise", "木から遠すぎる", None, pid) if not any(d["decision"] == "revise" for d in mine) else self._p("accept", None, None, pid)
            return self._p("say", "このベンチを木へ近づけて" if not say_to("bench-001") else "このベンチを木から離して", "bench-001")
        if not say_to("bench-002"):
            return self._p("say", "こっちのベンチもいい感じに配置して", "bench-002")
        return self._p("accept", None, None, pid) if pid else self._p("finish")

    @staticmethod
    def _p(d, text=None, sel=None, pid=None):
        return {"decision": d, "utterance": text, "selected_object_id": sel, "evaluated_proposal_id": pid, "private_reason": "fake"}
