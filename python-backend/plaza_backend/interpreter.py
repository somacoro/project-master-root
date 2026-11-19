"""解釈器。LLMProvider と同じ出力形式（Interpretation）を返す。

Interpretation = {
  "status": "ok" | "clarification_required" | "failed",
  "edit": EditIntent | None,          # 配置を変える操作
  "evidence": [EvidenceDraft],        # 好み・配置評価（利用者の発話に根拠spanがあるものだけ）
  "message": str | None,
  "interpreter_id": str,
}
EditIntent.action は move_delta / approach / relocate。
"""
import re

ID_PATTERN = re.compile(r"[a-z]+-\d{3}")
CLAUSE_SPLIT = re.compile(r"[、。,.!！?？\n]|ので|けど")


def _clauses(text):
    return [c for c in CLAUSE_SPLIT.split(text) if c.strip()]


class MockInterpreter:
    """mock-rule-v2: 限定規則のモック。自由な自然言語理解をしているとは扱わない。"""

    def __init__(self, config):
        self.cfg = config["interpreter"]
        self.id = self.cfg["id"]

    # ------------------------------------------------------------------ public
    def interpret(self, scene, utterance, selected_ids, intent=None):
        if intent is not None:
            return self._structured(scene, intent)
        text, notes = self.normalize(utterance or "")
        evidence = self._extract_evidence(text)
        edit, clar, err = self._extract_edit(scene, text, selected_ids or [])
        if clar:
            return self._result("clarification_required", None, evidence, clar["message"], clar["code"], notes)
        if err:
            return self._result("failed", None, evidence, err["message"], err["code"], notes)
        if edit is None and not evidence:
            return self._result("failed", None, [], f"{self.id} が扱えない指示です（対応: 右/左/奥/手前へ、"
                                "<木/ベンチ/露店>へ近づけて、動かして、好み・配置評価）", "unsupported_operation", notes)
        return self._result("ok", edit, evidence, None, None, notes)

    def _result(self, status, edit, evidence, message, code=None, notes=None):
        return {"status": status, "edit": edit, "evidence": evidence, "message": message, "error_code": code,
                "normalized": notes or [], "interpreter_id": self.id}

    # ---------------------------------------------------------------- evidence
    def _extract_evidence(self, text):
        pw = self.cfg["polarity_words"]
        current = any(m in text for m in self.cfg["current_edit_markers"])
        out = []
        for clause in _clauses(text):
            for entry in self.cfg["preference_lexicon"]:
                kw = next((k for k in entry["keywords"] if k in clause), None)
                if kw is None:
                    continue
                neg = next((w for w in pw["negative"] if w in clause), None)
                pos = None if neg else next((w for w in pw["positive"] if w in clause), None)
                if not (neg or pos):
                    continue  # 好みの語がない言及（操作文中の「木の近く」等）は根拠にしない
                out.append({
                    "feature_id": entry["feature_id"],
                    "polarity": -1 if neg else 1,
                    "source_span": clause.strip(),
                    "matched": {"keyword": kw, "polarity_word": neg or pos},
                    "evidence_type": "placement_evaluation" if current else "general_preference",
                    "scope": "current_edit" if current else "general",
                })
        return out

    # -------------------------------------------------------------------- edit
    def normalize(self, text):
        """表記揺れを正規化し、補正内容を返す（黙って補正しない）。"""
        notes = []
        for src, dst in self.cfg.get("notation_variants", {}).items():
            if src in text:
                text = text.replace(src, dst)
                notes.append({"from": src, "to": dst})
        return text, notes

    def _targets(self, scene, text, selected_ids):
        ids = {o["object_id"] for o in scene["objects"]}
        mentioned = [m for m in ID_PATTERN.findall(text) if m in ids]
        if mentioned:
            return mentioned, "mentioned_id"
        if len(selected_ids) == 1 and selected_ids[0] in ids:
            return list(selected_ids), "selected"
        return None, None

    def _alias_pattern(self):
        pairs = sorted(((a, t) for t, al in self.cfg["type_aliases"].items() for a in al), key=lambda p: -len(p[0]))
        return pairs

    def _find_reference(self, text, verb_pos):
        """動詞の直前にある『<名詞>(の近く|のそば|の方)?(へ|に)』を参照物として探す。"""
        a = self.cfg["approach"]
        mods = "|".join(re.escape(m) for m in a["near_markers"] + ["の方", "のほう"])
        head = text[:verb_pos]
        m = None
        for m in re.finditer(r"([^\sをへにはが、。]+?)(?:" + mods + r")?(?:へ|に)", head):
            pass
        if m is None:
            return None, None
        word = m.group(1)
        for alias, tid in self._alias_pattern():
            if word.endswith(alias):
                return tid, word
        return None, word

    def _extract_edit(self, scene, text, selected_ids):
        """戻り値 (edit, clarification, error)。error / clarification は {"code","message"}。"""
        cfg = self.cfg
        a = cfg["approach"]
        small = any(w in text for w in cfg["small_words"])
        verb_pos = min((text.index(v) for v in a["verbs"] if v in text), default=None)
        if verb_pos is None and any(m in text for m in a["near_markers"]) and \
                any(p in text for p in cfg["relocate"]["patterns"]):
            verb_pos = min(text.index(p) for p in cfg["relocate"]["patterns"] if p in text)
        kind = None
        if verb_pos is not None:
            kind = "approach"
        elif any(d in text for d in cfg["directions"]):
            kind = "move_delta"
        elif any(p in text for p in cfg["relocate"]["patterns"]):
            kind = "relocate"
        if kind is None:
            return None, None, None
        ref_type = None
        if kind == "approach":
            ref_type, word = self._find_reference(text, verb_pos)
            if ref_type is None:
                names = "・".join(f"{v[0]}" for v in cfg["type_aliases"].values())
                if word:
                    return None, None, {"code": "unsupported_reference",
                                        "message": f"「{word}」は未対応の物体種類です（近づける先に使えるのは {names}）"}
                return None, None, {"code": "reference_missing",
                                    "message": f"何に近づけるかが読み取れません（例: 木へ近づけて。対応: {names}）"}
        targets, how = self._targets(scene, text, selected_ids)
        if targets is None:
            # 対象不明を全体操作にしない
            return None, {"code": "target_unresolved",
                          "message": "どの物体を動かすか、クリックで選択するかIDで指定してください"}, None
        base = {"resolved_target_ids": targets, "target_resolution": how,
                "requested_scope": "single" if len(targets) == 1 else "group",
                "source": {"interpreter_id": self.id, "utterance": text, "small": small}}
        if kind == "move_delta":
            direction = next(d for d in cfg["directions"] if d in text)
            step = cfg["step_m"]["small" if small else "default"]
            dx, dz = cfg["directions"][direction]
            return {**base, "action": "move_delta", "relation_id": "move_direction",
                    "delta_m": {"x": dx * step, "z": dz * step}, "direction_word": direction}, None, None
        if kind == "approach":
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            return {**base, "action": "approach", "relation_id": f"approach:{ttype}->{ref_type}",
                    "reference": {"type_id": ref_type, "rule": "nearest_to_target"},
                    "amount": dict(a["small" if small else "default"]),
                    "min_center_distance_m": a["min_center_distance_m"],
                    "amount_word": "少し" if small else None}, None, None
        r = cfg["relocate"]
        return {**base, "action": "relocate", "relation_id": r["relation_id"],
                "min_move_m": r["min_move_m"]}, None, None

    # -------------------------------------------------------------- structured
    def _structured(self, scene, intent):
        ids = {o["object_id"] for o in scene["objects"]}
        action = intent.get("action")
        if action == "move":
            action = "move_delta"
        if action not in ("move_delta", "approach", "relocate"):
            return self._result("failed", None, [], f"unsupported action: {action}", "unsupported_operation")
        targets = intent.get("resolved_target_ids") or intent.get("target_ids") or []
        if not targets:
            return self._result("clarification_required", None, [], "対象IDが指定されていません", "target_unresolved")
        missing = [t for t in targets if t not in ids]
        if missing:
            return self._result("failed", None, [], f"存在しない対象ID: {missing}", "target_not_found")
        edit = {"action": action, "resolved_target_ids": list(targets), "target_resolution": "structured",
                "requested_scope": "single" if len(targets) == 1 else "group",
                "source": {"interpreter_id": "structured-intent"}}
        if action == "move_delta":
            d = intent.get("delta_m") or {}
            edit.update(relation_id="move_direction",
                        delta_m={"x": float(d.get("x", 0.0)), "z": float(d.get("z", 0.0))})
        elif action == "approach":
            ref = intent.get("reference_type_id", "tree")
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            edit.update(relation_id=f"approach:{ttype}->{ref}",
                        reference={"type_id": ref, "rule": "nearest_to_target"},
                        amount=dict(self.cfg["approach"]["default"]),
                        min_center_distance_m=self.cfg["approach"]["min_center_distance_m"])
        else:
            edit.update(relation_id=self.cfg["relocate"]["relation_id"],
                        min_move_m=self.cfg["relocate"]["min_move_m"])
        return self._result("ok", edit, [], None)
