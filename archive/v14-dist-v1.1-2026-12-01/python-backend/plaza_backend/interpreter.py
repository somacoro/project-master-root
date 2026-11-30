"""解釈器。LLMProvider と同じ出力形式（Interpretation）を返す。

Interpretation = {
  "status": "ok" | "clarification_required" | "failed",
  "edit": EditIntent | None,          # 配置を変える操作
  "evidence": [EvidenceDraft],        # 好み・配置評価（利用者の発話に根拠spanがあるものだけ）
  "message": str | None,
  "interpreter_id": str,
}
EditIntent.action は move_delta / approach / retreat / clear_center / relocate。
context={"pending": {"proposal_id", "intent"}} が渡されると、プレビューへの訂正・撤回を解釈する。
"""
import re

ID_PATTERN = re.compile(r"[a-z]+-\d{3}")
CLAUSE_SPLIT = re.compile(r"[、。,.!！?？\n]|ので|けど")


def _clauses(text):
    return [c for c in CLAUSE_SPLIT.split(text) if c.strip()]


class MockInterpreter:
    """mock-rule-v4: 限定規則のモック。自由な自然言語理解をしているとは扱わない。"""

    def __init__(self, config):
        self.cfg = config["interpreter"]
        self.id = self.cfg["id"]
        self.distance = bool(config.get("distance_pref"))      # v13: 距離の項目も返す（dist-rule-v1）

    # ------------------------------------------------------------------ public
    def interpret(self, scene, utterance, selected_ids, intent=None, context=None):
        r = self._interpret_core(scene, utterance, selected_ids, intent, context)
        if not self.distance or intent is not None:
            return r
        from . import distance_lang as DL
        d = DL.rule_extract(self.normalize(utterance or "")[0], context, r.get("edit"))
        if d["distance_retract"] and r.get("withdraw"):      # 「評価を取り消して」は案の撤回ではなく、距離の評価の取消
            r.update(withdraw=None, edit=None, status="ok", error_code=None, message=None)
        r.update(d)
        if r["status"] == "failed" and DL.has_content(d) and r.get("error_code") in (None, "unsupported_operation", "interpretation_failed"):
            r.update(status="ok", error_code=None, message=None)
        return r

    def _interpret_core(self, scene, utterance, selected_ids, intent=None, context=None):
        self._temporary = False
        if intent is not None:
            return self._structured(scene, intent)
        pending = (context or {}).get("pending")
        text, notes = self.normalize(utterance or "")
        marks = [m for m in self.cfg.get("temporary_markers", []) if m in text]
        self._temporary = bool(marks)
        if marks:
            notes.append({"note": "一時的な目的として解釈: " + "、".join(f"「{m}」" for m in marks)})
        for q in self.cfg.get("uninterpreted_qualifiers", []):
            if q in text and q not in marks:
                notes.append({"uninterpreted": q})
        # 撤回（プレビュー中のみ）
        if any(p in text for p in self.cfg["withdraw"]["patterns"]):
            if pending is None:
                return self._result("failed", None, [], "撤回できる提案がありません（プレビュー中のみ）",
                                    "nothing_to_withdraw", notes)
            r = self._result("ok", None, [], None, None, notes)
            r["withdraw"] = pending["proposal_id"]
            return r
        if pending is None and any(m in c for c in self._correction_clauses(text)
                                   for m in ("この案", "今の案", "その案")):
            return self._result("clarification_required", None, [], "訂正する提案がありません（プレビュー中に使えます）",
                                "nothing_to_correct", notes)
        retr = self._retractions(text)
        correction_clauses = self._correction_clauses(text) if pending else []
        evidence = self._extract_evidence(text, skip=correction_clauses)
        edit, clar, err = self._extract_correction(scene, text, selected_ids or [], pending, correction_clauses) \
            if pending else (None, None, None)
        if edit is None and clar is None and err is None:
            edit, clar, err = self._extract_edit(scene, text, selected_ids or [])
        if clar:
            return self._result("clarification_required", None, evidence, clar["message"], clar["code"], notes)
        if err:
            return self._result("failed", None, evidence, err["message"], err["code"], notes)
        if retr:
            r = self._result("ok", edit, [e for e in evidence if e["feature_id"] not in {x["feature_id"] for x in retr}],
                             None, None, notes)
            r["retractions"] = retr
            return r
        if edit is None and not evidence:
            return self._result("failed", None, [], f"{self.id} が扱えない指示です（対応: 右/左/奥/手前へ、"
                                "<木/ベンチ/露店>へ近づけて／から離して、中央を空けて、動かして、好み・配置評価）",
                                "unsupported_operation", notes)
        return self._result("ok", edit, evidence, None, None, notes)

    def _result(self, status, edit, evidence, message, code=None, notes=None):
        return {"status": status, "edit": edit, "evidence": evidence, "message": message, "error_code": code,
                "normalized": notes or [], "interpreter_id": self.id, "withdraw": None,
                "temporary_purpose": getattr(self, "_temporary", False) if status != "failed" else False}

    # ---------------------------------------------------------- preview edits
    def _correction_clauses(self, text):
        pc = self.cfg["preview_correction"]
        return [c for c in _clauses(text) if any(w in c for w in pc["too_close"] + pc["too_far"])]

    def _extract_correction(self, scene, text, selected_ids, pending, correction_clauses, ref_override=None, said=None):
        """プレビューへの訂正。該当しなければ (None, None, None) を返し、通常の解釈へ。

        said: 実際の発話（LLM 解釈では text が組み立て文になるため、ID の照合だけ実際の発話で行う）。
        """
        said = text if said is None else said
        pc = self.cfg["preview_correction"]
        pint = pending["intent"]
        ptargets = pint["resolved_target_ids"]
        # 別の物体を指定・選択している場合は新しい要求として扱う（参照として述べた ID は対象に数えない）
        named, ask = self._named_reference(scene, said, exclude=ptargets)
        targets, how = self._targets(scene, text, selected_ids, skip=named)
        if targets is not None and targets != ptargets:
            return None, None, None
        more = any(w in text for w in pc["more_words"])
        kind = None
        if correction_clauses:
            joined = "".join(correction_clauses)
            kind = "retreat" if any(w in joined for w in pc["too_close"]) else "approach"
            purpose = "distance_correction"
        elif more:
            if any(v in text for v in self.cfg["retreat"]["verbs"]):
                kind = "retreat"
            elif any(v in text for v in self.cfg["approach"]["verbs"]):
                kind = "approach"
            elif any(d in text for d in self.cfg["directions"]):
                kind = "move_delta"
            purpose = "amount_correction"
        if kind is None:
            return None, None, None
        base = {"resolved_target_ids": list(ptargets), "target_resolution": "inherited_from_preview",
                "requested_scope": pint.get("requested_scope", "single"),
                "relative_to_preview": pending["proposal_id"], "correction_purpose": purpose,
                "source": {"interpreter_id": self.id, "utterance": text, "small": True}}
        ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == ptargets[0])
        if kind == "move_delta":
            direction = next(d for d in self.cfg["directions"] if d in text)
            dx, dz = self.cfg["directions"][direction]
            step = self.cfg["step_m"]["small"]
            return {**base, "action": "move_delta", "relation_id": "move_direction",
                    "delta_m": {"x": dx * step, "z": dz * step}, "direction_word": direction}, None, None
        if ask:
            return None, {"code": "reference_ambiguous", "message": ask}, None
        ref = ref_override or (pint.get("reference") or {}).get("type_id")
        if ref_override is None:
            for alias, tid in self._alias_pattern():      # 「木から遠すぎる」等、発話中の参照物を優先
                if alias in text:
                    ref = tid
                    break
        verb_pos = min((text.index(v) for v in self.cfg[kind if kind == "retreat" else "approach"]["verbs"]
                        if v in text), default=None)
        if verb_pos is not None:
            parsed, _ = self._find_reference(text, verb_pos, "へ|に" if kind == "approach" else "から")
            ref = parsed or ref
        kept = (pint.get("reference") or {}).get("object_id")
        if named:
            ref = next(o["type_id"] for o in scene["objects"] if o["object_id"] == named)
        elif kept and (ref != pint["reference"]["type_id"] or any(a in said for a, t in self._alias_pattern() if t == ref)):
            kept = None            # 種類で言い直したときは種類指定（いちばん近い物体）に戻る
        oid = named or kept
        if ref is None:
            return None, {"code": "reference_unresolved",
                          "message": "何から近すぎる／遠すぎるのかが分かりません（例: 木から少し離して）"}, None
        amount = dict(self.cfg["retreat"]["small"] if kind == "retreat" else self.cfg["approach"]["small"])
        edit = {**base, "action": kind, "relation_id": f"{kind}:{ttype}->{ref}",
                "reference": {"type_id": ref, "rule": "specified_object", "object_id": oid} if oid else
                {"type_id": ref, "rule": "nearest_to_target"}, "amount": amount, "amount_word": "少し"}
        if kind == "approach":
            edit["min_center_distance_m"] = self.cfg["approach"]["min_center_distance_m"]
        return edit, None, None

    # ---------------------------------------------------------------- evidence
    def _retractions(self, text):
        """方針・好みの明示的な撤回（限定規則。範囲は unknown とし、セッションが有効なものから決める）。"""
        out = []
        for clause in _clauses(text):
            if any(p in clause for p in self.cfg.get("retract_patterns", [])):
                for e in self.cfg["preference_lexicon"]:
                    if any(k in clause for k in e["keywords"]):
                        out.append({"feature_id": e["feature_id"], "scope": "unknown", "source_span": clause.strip()})
        return out

    def _extract_evidence(self, text, skip=()):
        pw = self.cfg["polarity_words"]
        out = []
        carry = False   # 「この配置は、木から遠すぎる」のように主題だけの節の標識を次の節へ引き継ぐ
        for clause in _clauses(text):
            marked = any(m in clause for m in self.cfg["current_edit_markers"])
            has_kw = any(k in clause for e in self.cfg["preference_lexicon"] for k in e["keywords"])
            current = marked or carry
            carry = marked and not has_kw
            if clause in skip:
                continue      # プレビューへの距離訂正の節は好みの根拠にしない
            for entry in self.cfg["preference_lexicon"]:
                kw = next((k for k in entry["keywords"] if k in clause), None)
                if kw is None:
                    continue
                neg = next((w for w in pw["negative"] if w in clause), None)
                pos = None if neg else next((w for w in pw["positive"] if w in clause), None)
                if not (neg or pos):
                    continue  # 好みの語がない言及（操作文中の「木の近く」等）は根拠にしない
                polarity = -1 if neg else 1
                inv = next((w for w in entry.get("inverting_phrases", []) if w in clause), None)
                if inv:
                    polarity = -polarity   # 「木から離れて座る方が好き」→ 木陰近接度 -1（近似）
                out.append({
                    "feature_id": entry["feature_id"],
                    "polarity": polarity,
                    "source_span": clause.strip(),
                    "matched": {"keyword": kw, "polarity_word": neg or pos, "inverting_phrase": inv},
                    "evidence_type": "placement_evaluation" if current else "general_preference",
                    "scope": "current_edit" if current else
                    ("task_policy" if any(m in text for m in self.cfg.get("task_policy_markers", [])) else "general"),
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

    def _targets(self, scene, text, selected_ids, skip=None):
        ids = {o["object_id"] for o in scene["objects"]}
        mentioned = [m for m in ID_PATTERN.findall(text) if m in ids and m != skip]
        if mentioned:
            return mentioned, "mentioned_id"
        if len(selected_ids) == 1 and selected_ids[0] in ids:
            return list(selected_ids), "selected"
        return None, None

    def _named_reference(self, scene, text, ref_type=None, exclude=()):
        """発話中の ID で指定された参照物（v12 の reference_rule だけ）。戻り値 (object_id or None, 確認文 or None)。

        格助詞（へ・に・から 等）を伴う ID だけを参照とみなす。ref_type があるときはその種類に限る。
        """
        if self.cfg.get("reference_rule") != "nearest_type_or_named_id_v1":
            return None, None
        types = {o["object_id"]: o["type_id"] for o in scene["objects"]}
        mods = "|".join(re.escape(m) for m in self.cfg["approach"]["near_markers"] + ["の方", "のほう"])
        hit = []
        for m in re.finditer(r"([a-z]+-\d{3})(?:" + mods + r")?(?:へ|に|から)", text):
            i = m.group(1)
            if i in types and i not in exclude and i not in hit and (ref_type is None or types[i] == ref_type):
                hit.append(i)
        if len(hit) > 1:
            return None, "どれを基準にするか、IDを1つだけ指定してください（" + "、".join(hit) + "）"
        return (hit[0] if hit else None), None

    def apply_named_reference(self, scene, text, edit):
        """組み立て済みの edit の参照を、発話中の ID で特定の物体に絞る（LLM 解釈と共通）。確認文があれば返す。"""
        if not edit or edit.get("action") not in ("approach", "retreat"):
            return None
        oid, ask = self._named_reference(scene, text, edit["reference"]["type_id"], edit["resolved_target_ids"])
        if oid:
            edit["reference"] = {"type_id": edit["reference"]["type_id"], "rule": "specified_object", "object_id": oid}
        return ask

    def _alias_pattern(self):
        pairs = sorted(((a, t) for t, al in self.cfg["type_aliases"].items() for a in al), key=lambda p: -len(p[0]))
        return pairs

    def _find_reference(self, text, verb_pos, particles="へ|に"):
        """動詞の直前にある『<名詞>(の近く|のそば|の方)?(へ|に)』（離す場合は『<名詞>から』）を参照物として探す。"""
        a = self.cfg["approach"]
        mods = "|".join(re.escape(m) for m in a["near_markers"] + ["の方", "のほう"])
        head = text[:verb_pos]
        m = None
        for m in re.finditer(r"([^\sをへにはが、。]+?)(?:" + mods + r")?(?:" + particles + r")", head):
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
        retreat_pos = min((text.index(v) for v in cfg["retreat"]["verbs"] if v in text), default=None)
        if any(p in text for p in cfg["clear_center"]["patterns"]):
            kind = "clear_center"
        elif retreat_pos is not None:
            kind, verb_pos = "retreat", retreat_pos
        elif verb_pos is not None:
            kind = "approach"
        elif any(d in text for d in cfg["directions"]):
            kind = "move_delta"
        elif any(p in text for p in cfg["relocate"]["patterns"]):
            kind = "relocate"
        if kind is None:
            return None, None, None
        ref_type = None
        oid = None
        if kind in ("approach", "retreat"):
            oid, ask = self._named_reference(scene, text)
            if ask:
                return None, {"code": "reference_ambiguous", "message": ask}, None
            ref_type, word = self._find_reference(text, verb_pos, "へ|に" if kind == "approach" else "から")
            if oid:
                ref_type = next(o["type_id"] for o in scene["objects"] if o["object_id"] == oid)
            if ref_type is None:
                names = "・".join(f"{v[0]}" for v in cfg["type_aliases"].values())
                if word:
                    return None, None, {"code": "unsupported_reference",
                                        "message": f"「{word}」は未対応の物体種類です（近づける先に使えるのは {names}）"}
                return None, None, {"code": "reference_missing",
                                    "message": f"何に近づけるかが読み取れません（例: 木へ近づけて。対応: {names}）"}
        targets, how = self._targets(scene, text, selected_ids, skip=oid)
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
        reference = {"type_id": ref_type, "rule": "specified_object", "object_id": oid} if oid else \
            {"type_id": ref_type, "rule": "nearest_to_target"}
        if kind == "approach":
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            return {**base, "action": "approach", "relation_id": f"approach:{ttype}->{ref_type}",
                    "reference": reference,
                    "amount": dict(a["small" if small else "default"]),
                    "min_center_distance_m": a["min_center_distance_m"],
                    "amount_word": "少し" if small else None}, None, None
        if kind == "retreat":
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            rt = cfg["retreat"]
            return {**base, "action": "retreat", "relation_id": f"retreat:{ttype}->{ref_type}",
                    "reference": reference,
                    "amount": dict(rt["small" if small else "default"]),
                    "amount_word": "少し" if small else None}, None, None
        if kind == "clear_center":
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            return {**base, "action": "clear_center", "relation_id": f"clear_center:{ttype}",
                    "achievement": cfg["clear_center"]["achievement"]}, None, None
        r = cfg["relocate"]
        return {**base, "action": "relocate", "relation_id": r["relation_id"],
                "min_move_m": r["min_move_m"]}, None, None

    # -------------------------------------------------------------- structured
    def _structured(self, scene, intent):
        ids = {o["object_id"] for o in scene["objects"]}
        action = intent.get("action")
        if action == "move":
            action = "move_delta"
        if action not in ("move_delta", "approach", "retreat", "clear_center", "relocate"):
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
        elif action in ("approach", "retreat"):
            ref = intent.get("reference_type_id", "tree")
            oid = intent.get("reference_object_id")
            if oid:
                if oid not in ids:
                    return self._result("failed", None, [], f"存在しない参照ID: {oid}", "reference_not_found")
                ref = next(o["type_id"] for o in scene["objects"] if o["object_id"] == oid)
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            amt = self.cfg[action]["small" if intent.get("small") else "default"]
            edit.update(relation_id=f"{action}:{ttype}->{ref}",
                        reference={"type_id": ref, "rule": "specified_object", "object_id": oid} if oid else
                        {"type_id": ref, "rule": "nearest_to_target"}, amount=dict(amt))
            if action == "approach":
                edit["min_center_distance_m"] = self.cfg["approach"]["min_center_distance_m"]
        elif action == "clear_center":
            ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == targets[0])
            edit.update(relation_id=f"clear_center:{ttype}", achievement=self.cfg["clear_center"]["achievement"])
        else:
            edit.update(relation_id=self.cfg["relocate"]["relation_id"],
                        min_move_m=self.cfg["relocate"]["min_move_m"])
        if intent.get("relative_to_preview"):
            edit.update(relative_to_preview=True, correction_purpose=intent.get("correction_purpose", "structured"),
                        target_resolution="inherited_from_preview")
        return self._result("ok", edit, [], None)
