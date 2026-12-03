"""次版 v15-dev の無料確認用の偽の通信（実通信なし・評価対象外）。版: nextver-fake-v1

実際の LLMInterpreterV6・ABSelector・LLMClient（台帳は一時ファイル）を通し、生応答の解析・検証・状態更新・保存・復元・
A／B の入力の生成と応答の検証までの接続を確かめる。返す内容は規則による台本で、言語理解の性能を表さない。
- 解釈器（system に「【述べられた距離」）: 編集・距離の評価は dist_fake_llm と同じ規則。stated_distances は
  開発用の正規表現分類器（dist_stated_range_dev.classify_sentence）で作る（自然言語理解の完成版ではない。偽応答の台本として使うだけ）。
- 候補選択（system に「preference_state は、システムが」）: policy で選ぶ（first／state_band／invalid_once／invalid_always／schema_invalid_once）。
- faults: {呼び出し番号: "network"|"bad_span"|"bad_number"|"bad_json"}。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dist_stated_range_dev as SR        # noqa: E402
from plaza_backend import distance_lang as DL   # noqa: E402

VERSION = "nextver-fake-v1"
SCOPE_MAP = {"general": ("all_benches", "lasting"), "task": ("all_benches", "this_task"), "this_object": ("this_object", "unknown"),
             "unknown": ("unknown", "unknown"), "this_request": ("unknown", "this_request")}


def stated_items(text, selected):
    items = []
    for s in SR.sentences(text):
        for st in SR.classify_sentence(s):
            m, span = st["meaning"], s.strip()
            if m in ("distance_evaluation_numeric", "current_distance_description"):
                continue
            objs, dur = SCOPE_MAP.get(st["scope"], ("unknown", "unknown"))
            scope = {"objects": objs, "duration": dur, "exception": False, "source_span": (st["scope_cue"] or "").split("+")[0] or None}
            if m in ("operation_target", "preferred_band", "acceptance_statement"):
                val = {"type": "range", "a": st["a"], "b": st["b"], "unit": "m", "direction": None}
            elif m == "operation_target_point":
                m, val = "operation_target", {"type": "point", "a": st["point"], "b": None, "unit": "m", "direction": None}
            elif m == "operation_target_one_sided":
                t = "at_most" if re.search(re.escape(f"{st['point']:g}") + r"\s*(?:m|メートル)?\s*以下", s) else "at_least"
                m, val = "operation_target", {"type": t, "a": st["point"] if t == "at_least" else None,
                                              "b": st["point"] if t == "at_most" else None, "unit": "m", "direction": None}
            elif m == "relative_wish":
                d = "farther" if re.search(r"離し|離れ|遠ざけ", s) else "closer"
                val = {"type": "delta", "a": st["point"] if st["point"] != "" else None, "b": None, "unit": "m", "direction": d}
            else:
                continue
            if m == "operation_target":
                scope["duration"] = "this_request"
            items.append({"kind": m, "value": val, "source_span": span, "target_ids": list(selected or []), "reference_id": None,
                          "scope": scope})
    return items


class FakeV15:
    def __init__(self, policy="first", faults=None):
        self.n, self.policy, self.faults = 0, policy, dict(faults or {})
        self.calls, self.payloads = [], []
        self._invalid_done = set()

    def __call__(self, url, headers, payload, timeout):
        self.n += 1
        sysm, user = payload["messages"][0]["content"], payload["messages"][-1]["content"]
        role = "interpreter" if "【述べられた距離" in sysm else "ab_selector" if "preference_state は、システムが" in sysm else "other"
        self.calls.append(role)
        self.payloads.append({"n": self.n, "role": role, "payload": payload})
        f = self.faults.get(self.n)
        if f == "network":
            raise OSError("fake network down")
        if role == "interpreter":
            out = self.interpreter(user, f)
        elif role == "ab_selector":
            out = self.select(user)
        else:
            raise RuntimeError("unknown role in fake")
        content = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        if f == "bad_json":
            content = "{not json"
        return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1500, "completion_tokens": 60}, "model": "fake"}

    def interpreter(self, user, fault=None):
        u = json.loads(user)
        t, sel = u["utterance"], u["selected_ids"]
        act = ("approach" if re.search(r"近づけ|寄せ", t) else "retreat" if "離し" in t else "relocate" if re.search(r"いい感じ|置いて|配置", t) else None)
        edit = {"action": act, "target_ids": sel, "direction": None, "small": "少し" in t,
                "reference_type": "tree" if act in ("approach", "retreat") else None} if act and sel else None
        ctx = {"pending": u.get("preview"), "has_presented": True, "distance_question": u.get("distance_question")}
        d = DL.rule_extract(t, ctx, edit)
        fb = d["distance_feedback"]
        items = stated_items(t, sel)
        if fault == "bad_span" and items:
            items[0]["source_span"] = "発話に無い文"
        if fault == "bad_number" and items:
            v = items[0]["value"]
            if v.get("a") is not None:
                v["a"] = float(v["a"]) + 7
        return {"edit": edit, "preview_correction": None, "withdraw": False, "evidence": [], "clarification": None,
                "edit_exception": False, "retractions": [], "unhandled": [],
                "distance_feedback": {"kind": fb["kind"], "source_span": fb["source_span"], "reference_id": None} if fb else None,
                "distance_scope": fb["scope"] if fb and fb["scope"].get("kind") != "unknown" else {"kind": "unknown", "source_span": None},
                "scope_answer": (d["scope_answer"] or {}).get("answer"), "continues_previous": d["continues_previous"],
                "distance_retract": bool(d["distance_retract"]), "stated_distances": items,
                "stated_retract": {"kind": "any", "source_span": re.search(r"好みは取り消", t).group(0)} if re.search(r"好みは取り消", t) else None}

    def select(self, user):
        u = json.loads(user)
        cands = u["candidates"]
        key = json.dumps(u["current_request"], ensure_ascii=False) + str(u["preference_state"] is not None)
        if self.policy == "invalid_always" or (self.policy == "invalid_once" and key not in self._invalid_done):
            self._invalid_done.add(key)
            return {"candidate_id": "c999", "reason": "fake invalid"}
        if self.policy == "schema_invalid_once" and key not in self._invalid_done:
            self._invalid_done.add(key)
            return "not json at all"
        cid = cands[0]["candidate_id"]
        st = u.get("preference_state") or {}
        bands = [x["range_m"] for x in (st.get("stated_by_user") or []) if x.get("range_m")]
        if self.policy == "state_band" and bands:
            lo, hi = bands[-1]
            tgt = list(cands[0]["targets"])[0]
            inside = [c for c in cands if c["targets"][tgt]["distance_to_reference_tree_m"] is not None
                      and lo <= c["targets"][tgt]["distance_to_reference_tree_m"] <= hi]
            if inside:
                cid = min(inside, key=lambda c: c["moved_m"])["candidate_id"]
        return {"candidate_id": cid, "reason": f"fake:{self.policy}"}
