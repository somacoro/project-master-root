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

ALLOWED_ACTIONS = ("move_delta", "approach", "retreat", "clear_center", "relocate")
PREVIEW_CORRECTIONS = ("too_close", "too_far", "more_approach", "more_retreat", "more_direction")
ALLOWED_SCOPES = ("general", "current_edit", "uncertain")


class ProviderError(RuntimeError):
    pass


def openai_chat_transport(url, headers, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


SYSTEM_PROMPT = """あなたは都市広場（20m×10m、x右・z奥）の配置編集システムの発話解釈器です。利用者の日本語の発話を、指定スキーマの JSON だけで返します。
意味の解釈だけを行い、座標・移動量・重みは出力しません（量や幾何はシステム側の規則で決めます）。

【edit】配置を変える操作。なければ null。
- action: move_delta（右/左/奥/手前への移動。direction 必須）、approach（参照物へ近づける）、retreat（参照物から離す）、
  clear_center（中央を空ける）、relocate（行き先・量が決まっていない移動。「いい感じに配置して」「動かして」等）。
- reference_type: approach/retreat の参照物（tree|bench|stall）。small: 「少し」等なら true。
- target_ids: 動かす物体の object_id。発話中のID、または「この〜/これ」なら selected_ids。決められなければ clarification に質問文を書き、edit は null。勝手に全物体を対象にしない。

【preview】preview が null でないとき（利用者は直前の提案をプレビュー中）:
- 直前提案への訂正: preview_correction に too_close（近すぎる）/ too_far（遠すぎる）/ more_approach（もう少し近づけて）/
  more_retreat（もう少し離して）/ more_direction（もう少し右へ 等。edit.direction も入れる）。
- 提案の撤回（やっぱりやめて・取り消して）: withdraw=true。
- 「この案は近すぎる」は直前提案への距離の訂正であり、一般的な好みの反転として evidence にしない。

【evidence】利用者が明示的に述べた好み・評価だけ。発話にない理由を推測しない。操作指示（「木へ近づけて」）だけから好みを作らない。
- feature_id: shade_proximity（ベンチが木の近く＝木陰にあること）、central_openness（広場の中央が空いていること）、activity（露店の多さ）。
- polarity: その性質を強めたいなら 1、弱めたいなら -1。
- scope: general（継続的な好み）、current_edit（「この配置は〜」など今の確定配置への評価）、uncertain（判断できない）。
- source_span: 根拠となる部分を発話から一字一句そのまま抜き出す。
例: 「木陰が好き」→ shade_proximity +1 general。「木から離れて座る方が好き」「木の近くは嫌」→ shade_proximity -1 general。
「この配置は木から遠すぎる」→ shade_proximity +1 current_edit。「この配置は中央が狭い」→ central_openness +1 current_edit。
「木の近くは好きだが、この案は近すぎる」（プレビュー中）→ evidence は shade_proximity +1 general のみ、preview_correction=too_close。

【その他】
- temporary_purpose: 「今日は」「一時的に」など今回だけの目的として述べられていれば true（好みとしては記録しない）。
- unhandled: 上のどれにも表せない内容（未対応の物体・操作・条件）を短い文字列で列挙する。理解したことにしない。"""


# ---- プロンプトの版（v2 は不変。v3 = v2 ＋ 抽出規則1文、v4 = v3 ＋ 保持範囲の定義）
EXTRACTION_RULE = """- 依頼の中で目的や望む状態として述べた評価（「〜したいので」「〜できるように」「〜がいい」「〜しておきたい」）も、上の特徴に対応し、発話の言葉だけで極性が決まるなら、一時的かどうか（temporary_purpose）や unhandled とは別に evidence に出す。継続的と明言されていなければ scope は uncertain。目的や望む状態を述べていない操作・量の訂正・案への不満だけからは出さない。
"""
_ANCHOR = "例: 「木陰が好き」→"
PROMPT_V3 = SYSTEM_PROMPT.replace(_ANCHOR, EXTRACTION_RULE + _ANCHOR)
_SCOPE_V2 = "- scope: general（継続的な好み）、current_edit（「この配置は〜」など今の確定配置への評価）、uncertain（判断できない）。"
_SCOPE_V4 = """- scope:
  general = 課題を越えて続く好みとして述べている（ふだん・いつも・〜が好き 等）。期間や用途を限った言い方は general にしない。
  task_policy = いま取り組んでいる配置の全体、広場の共有の場所、または複数の物体に当てはまる方針・用途として述べている（例: 「会議の日に真ん中を使うので、中央は空けておきたい」「残りのベンチも同じように木の近くに」）。
  current_edit = 今回動かす物体の行き先の条件、表示中の案、今の配置だけへの要求・評価。
  uncertain = 上のどれか発話から決められない（例: 「〜したいので、このベンチを〜」のように目的はあるが、ほかの物体にも当てはまるか述べていない）。
  期間の語（今日・週末 等）だけで決めない。"""
_TEMP_V2 = "- temporary_purpose: 「今日は」「一時的に」など今回だけの目的として述べられていれば true（好みとしては記録しない）。"
_TEMP_V4 = """- edit_exception: 今回の edit を、ふだんの好みや方針とは別の、この操作だけの例外として述べていれば true（例: 「点検があるので、このベンチだけ今日はどけて」）。用途・期間を述べただけ（お昼に使うので、催しがあるので 等）では true にしない。true でも、同じ発話で述べた好み・方針は evidence に出す。
- retractions: 以前に述べた好み・方針を取り消す発話（「もう〜しなくていい」「その方針はやめる」）なら [{feature_id, scope(general|task_policy|unknown), source_span}]。逆向きの好みを新しく述べた場合は evidence に出し、retractions にはしない。直前の案の取り消し（withdraw）とは別。"""
PROMPT_V4 = PROMPT_V3.replace(_SCOPE_V2, _SCOPE_V4).replace(_TEMP_V2, _TEMP_V4).replace(
    "、一時的かどうか（temporary_purpose）や unhandled とは別に", "、edit_exception や unhandled とは別に").replace(
    "継続的と明言されていなければ scope は uncertain。", "scope は下の定義で選ぶ。" if False else "scope は上の定義で選ぶ。")
DISTANCE_RULE_V5 = """
【距離の評価（distance_evidence_v1）】提示中の案（preview）の、ベンチと木の距離への明示的な評価だけを distance_feedback に出す。
- kind: 近すぎる→too_close、遠すぎる→too_far、「この距離ならよい」「このくらいがいい」→acceptable。source_span は発話の抜き出し。
- 距離の数値は出さない（システムが提示した配置から計算する）。提示中の案が無いときは null。
- 「もう少し右へ」「木から離して」のような移動の依頼だけでは評価にしない（評価の言葉がある時だけ）。採用・却下のボタン相当の言葉も評価にしない。
- 「木の近くは好きだが幹には近すぎない方がいい」のような否定・条件は too_close ではない。木全般への負の好みにもしない。
- distance_scope: 評価をどこまで使うかが発話で明言されたときだけ kind を this_object（このベンチだけ）／task（今回のほかのベンチにも）／
  general（普段・いつも）／exception（点検など今回だけの例外）にし、source_span を書く。明言が無ければ unknown。推測で広げない。
- scope_answer: システムの確認（distance_question）への返答なら this_object／task／general／cancel（答えない・分からない）。確認が無ければ null。
- continues_previous: 採用した後の「やっぱりもう少し」のように、同じ物体への直前の要求の続きなら true。
- distance_retract: 「さっきの評価は取り消して」なら true。"""
PROMPT_V5 = PROMPT_V4 + "\n" + DISTANCE_RULE_V5
PROMPTS = {"interp-prompt-v2": SYSTEM_PROMPT, "interp-prompt-v3": PROMPT_V3, "interp-prompt-v4": PROMPT_V4,
           "interp-prompt-v5": PROMPT_V5}      # v5 = v4 ＋ 距離の項目（v4 の本文は不変）
SCOPES_V4 = ("general", "task_policy", "current_edit", "uncertain")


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
        if llm["prompt_version"] not in PROMPTS:
            raise ValueError(f"unknown prompt_version {llm['prompt_version']}")
        self.system_prompt = PROMPTS[llm["prompt_version"]]
        self.v4 = llm["prompt_version"] in ("interp-prompt-v4", "interp-prompt-v5")
        self.v5 = llm["prompt_version"] == "interp-prompt-v5"
        self.scopes = SCOPES_V4 if self.v4 else ALLOWED_SCOPES
        self.mock = MockInterpreter(config)          # 編集意図の組み立て規則を共有（同じ量的対応表）
        self.features = [e["feature_id"] for e in config["interpreter"]["preference_lexicon"]]
        self.id = f"llm:{llm['provider']}:{llm['model']}:{llm['prompt_version']}"
        from .llm_client import LLMClient
        self.client = LLMClient(config, "interpreter", transport=transport, api_key=api_key, model=llm["model"])
        self.calls = 0
        self.last_meta = None

    def _key(self):
        key = self._api_key or os.environ.get(self.llm["api_key_env"])
        if not key:
            raise ProviderError(f"環境変数 {self.llm['api_key_env']} が未設定")
        return key

    def _request(self, scene, utterance, selected_ids, pending=None, dctx=None):
        objs = [{"object_id": o["object_id"], "type_id": o["type_id"],
                 "x": round(o["position_m"]["x"], 2), "z": round(o["position_m"]["z"], 2)} for o in scene["objects"]]
        preview = None
        if pending:
            pi = pending["intent"]
            preview = {"action": pi.get("action"), "target_ids": pi.get("resolved_target_ids"),
                       "reference_type": (pi.get("reference") or {}).get("type_id")}
        user = json.dumps({"utterance": utterance, "selected_ids": selected_ids, "objects": objs,
                           "allowed_feature_ids": self.features, "preview": preview,
                           "output_schema": {"edit": {"action": "|".join(ALLOWED_ACTIONS), "target_ids": ["id"],
                                                      "direction": "右|左|奥|手前|null", "small": "bool",
                                                      "reference_type": "tree|bench|stall|null"},
                                             "preview_correction": "|".join(PREVIEW_CORRECTIONS) + "|null",
                                             "withdraw": "bool",
                                             "evidence": [{"feature_id": "id", "polarity": 1,
                                                           "source_span": "発話の抜き出し",
                                                           "scope": "|".join(self.scopes)}],
                                             "clarification": "str|null",
                                             **({"edit_exception": "bool",
                                                 "retractions": [{"feature_id": "id", "scope": "general|task_policy|unknown",
                                                                  "source_span": "発話の抜き出し"}]} if self.v4 else
                                                {"temporary_purpose": "bool"}),
                                             "unhandled": ["str"],
                                             **({"distance_feedback": {"kind": "too_close|too_far|acceptable|null", "source_span": "発話の抜き出し",
                                                                       "reference_id": "木のID|null"},
                                                 "distance_scope": {"kind": "this_object|task|general|exception|unknown", "source_span": "str|null"},
                                                 "scope_answer": "this_object|task|general|cancel|null", "continues_previous": "bool",
                                                 "distance_retract": "bool"} if self.v5 else {})},
                           **({"distance_question": (dctx or {}).get("distance_question")} if self.v5 else {})},
                          ensure_ascii=False)
        return {"model": self.llm["model"], "temperature": self.llm.get("temperature", 0),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": self.system_prompt}, {"role": "user", "content": user}]}

    def _call(self, payload):
        if self.calls >= self.llm["max_calls"]:
            raise ProviderError(f"呼び出し上限 {self.llm['max_calls']} に到達")
        self.calls += 1
        from .llm_client import APIError, BudgetExceeded
        try:
            content, rec = self.client.chat(payload["messages"], meta={"purpose": "interpret", **(getattr(self, "call_meta", None) or {})})
        except BudgetExceeded as e:
            raise ProviderError(f"budget: {e}") from None        # 予算超過は再試行しない
        except APIError as e:
            if e.code in ("no_api_key", "env_unavailable", "not_configured"):
                raise ProviderError(str(e)) from None
            raise
        meta = {"latency_ms": rec["latency_ms"], "usage": {"total_tokens": rec["prompt_tokens"] + rec["completion_tokens"],
                "prompt_tokens": rec["prompt_tokens"], "completion_tokens": rec["completion_tokens"],
                "reasoning_tokens": rec.get("reasoning_tokens")}, "cost_usd": rec["cost_usd"],
                "model": rec.get("response_model") or self.client.model, "call_id": rec["call_id"],
                "finish_reason": rec.get("finish_reason")}
        return content, meta

    # --------------------------------------------------------------- validate
    def check_evidence(self, ev, utterance):
        """根拠1件の検証。戻り値 (正規化後, 破棄理由のリスト)。理由が空なら採用。"""
        if not isinstance(ev, dict):
            return None, ["not_object"]
        if isinstance(ev.get("polarity"), str) and ev["polarity"].strip() in ("1", "-1", "+1"):
            ev = {**ev, "polarity": int(ev["polarity"].strip())}     # "1" 等の文字列表記を数値へ（意味は同じ）
        span = str(ev.get("source_span") or "")
        why = []
        if ev.get("feature_id") not in self.features:
            why.append("unknown_feature")
        if isinstance(ev.get("polarity"), bool) or ev.get("polarity") not in (1, -1):
            why.append("invalid_polarity")
        if ev.get("scope") not in self.scopes:
            why.append("invalid_scope")
        if not span:
            why.append("empty_span")
        elif span not in (utterance or ""):
            why.append("span_not_in_utterance")
        return ev, why

    def check_retractions(self, data, utterance):
        """撤回（v4）。発話に無い span・未知の特徴は使わない。"""
        out = []
        rs = data.get("retractions") if self.v4 and isinstance(data, dict) else None
        for r in rs if isinstance(rs, list) else []:
            if isinstance(r, dict) and r.get("feature_id") in self.features and str(r.get("source_span") or "") \
                    and str(r["source_span"]) in (utterance or ""):
                out.append({"feature_id": r["feature_id"], "source_span": str(r["source_span"]),
                            "scope": r.get("scope") if r.get("scope") in ("general", "task_policy") else "unknown"})
        return out

    def trace_evidence(self, data, utterance):
        """生の根拠ごとの検証結果（診断・監査用。採否の判断は check_evidence と同じ）。"""
        out = []
        evs = data.get("evidence") if isinstance(data, dict) else None
        for i, ev in enumerate(evs if isinstance(evs, list) else []):
            norm, why = self.check_evidence(ev, utterance)
            out.append({"index": i, "raw": ev, "normalized": norm, "valid": not why, "reasons": why})
        return out

    def _validate(self, raw, scene, utterance, selected_ids, pending=None):
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("top-level must be object")
        if data.get("withdraw"):
            if pending is None:
                return {"status": "failed", "edit": None, "evidence": [], "interpreter_id": self.id,
                        "message": "撤回できる提案がありません", "error_code": "nothing_to_withdraw", "withdraw": None}
            return {"status": "ok", "edit": None, "evidence": [], "message": None, "interpreter_id": self.id,
                    "withdraw": pending["proposal_id"]}
        pc = data.get("preview_correction")
        if pc is not None:
            if pc not in PREVIEW_CORRECTIONS:
                raise ValueError(f"invalid preview_correction {pc}")
            if pending is None:
                return {"status": "clarification_required", "edit": None, "evidence": [], "interpreter_id": self.id,
                        "message": "訂正する提案がありません", "error_code": "nothing_to_correct", "withdraw": None}
        ids = {o["object_id"] for o in scene["objects"]}
        evidence, dropped = [], []
        for ev in data.get("evidence") or []:
            norm, why = self.check_evidence(ev, utterance)
            if why:
                dropped.append(norm if norm is not None else ev)       # 発話に無い理由・未知の特徴は根拠にしない
                continue
            ev, span = norm, str(norm["source_span"])
            evidence.append({"feature_id": ev["feature_id"], "polarity": ev["polarity"], "source_span": span,
                             "evidence_type": "placement_evaluation" if ev["scope"] == "current_edit"
                             else "general_preference", "scope": ev["scope"], "matched": {"by": self.id}})
        if data.get("clarification"):
            return {"status": "clarification_required", "edit": None, "evidence": evidence,
                    "message": str(data["clarification"]), "interpreter_id": self.id, "dropped_evidence": dropped}
        e = data.get("edit")
        retractions = self.check_retractions(data, utterance)
        if e is None and pc is None:
            if not evidence and not retractions:
                return {"status": "failed", "edit": None, "evidence": [], "interpreter_id": self.id,
                        "message": "解釈できる操作・好みがありません", "dropped_evidence": dropped}
            return {"status": "ok", "edit": None, "evidence": evidence, "message": None,
                    "interpreter_id": self.id, "dropped_evidence": dropped}
        if pc is not None:
            # 訂正の組み立ては規則解釈器と共通（直前提案から対象・参照を引き継ぎ、少しの量）
            text = {"too_close": "近すぎ", "too_far": "遠すぎ", "more_approach": "もう少し近づけ",
                    "more_retreat": "もう少し離して",
                    "more_direction": "もう少し" + str(((data.get("edit") or {}).get("direction") or ""))}[pc]
            if pc == "more_direction" and ((data.get("edit") or {}).get("direction") not in self.mock.cfg["directions"]):
                raise ValueError("more_direction requires edit.direction")
            clauses = [text] if pc in ("too_close", "too_far") else []
            ref_override = ((data.get("edit") or {}).get("reference_type")
                            if (data.get("edit") or {}).get("reference_type") in ("tree", "bench", "stall") else None)
            edit, clar, err = self.mock._extract_correction(scene, text, [], pending, clauses, ref_override=ref_override, said=utterance)
            if clar or err:
                return {"status": "clarification_required", "edit": None, "evidence": evidence,
                        "interpreter_id": self.id, "message": (clar or err)["message"],
                        "error_code": (clar or err)["code"], "withdraw": None}
            edit["source"] = {"interpreter_id": self.id, "utterance": utterance, "small": True}
            return {"status": "ok", "edit": edit, "evidence": evidence, "message": None, "interpreter_id": self.id,
                    "dropped_evidence": dropped, "withdraw": None}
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
        ref_word = {"tree": "木", "bench": "ベンチ", "stall": "露店"}.get(e.get("reference_type") or "tree")
        if e["action"] in ("approach", "retreat") and ref_word is None:
            raise ValueError("invalid reference_type")
        text = {"move_delta": (e.get("direction") or ""), "approach": f"{ref_word}へ近づけ",
                "retreat": f"{ref_word}から離して", "clear_center": "中央を空けて",
                "relocate": cfg["relocate"]["patterns"][0]}[e["action"]]
        if e["action"] == "move_delta" and e.get("direction") not in cfg["directions"]:
            raise ValueError("move_delta requires direction")
        text = ("少し" if e.get("small") else "") + text + " " + " ".join(targets)
        edit, clar, _ = self.mock._extract_edit(scene, text, [])
        edit["source"] = {"interpreter_id": self.id, "utterance": utterance, "small": bool(e.get("small"))}
        edit["target_resolution"] = "llm"
        ask = self.mock.apply_named_reference(scene, utterance or "", edit)     # 発話中の ID 指定（プロンプトは変えない）
        if ask:
            return {"status": "clarification_required", "edit": None, "evidence": evidence, "interpreter_id": self.id,
                    "message": ask, "error_code": "reference_ambiguous", "dropped_evidence": dropped}
        return {"status": "ok", "edit": edit, "evidence": evidence, "message": None,
                "interpreter_id": self.id, "dropped_evidence": dropped}

    def interpret(self, scene, utterance, selected_ids, intent=None, context=None):
        if intent is not None:
            return self.mock.interpret(scene, utterance, selected_ids, intent)
        pending = (context or {}).get("pending")
        payload = self._request(scene, utterance, selected_ids or [], pending, context) if self.v5 else \
            self._request(scene, utterance, selected_ids or [], pending)
        errors = []
        self.last_attempts = attempts = []        # 全試行の生応答（再試行で失われないように残す）
        self.last_payload = payload
        for attempt in range(self.llm["max_retries"] + 1):
            try:
                raw, meta = self._call(payload)
            except ProviderError:
                raise
            except Exception as ex:   # ネットワーク・HTTP エラー
                errors.append(repr(ex))
                attempts.append({"attempt": attempt + 1, "raw": None, "error": repr(ex)[:300]})
                continue
            attempts.append({"attempt": attempt + 1, "raw": raw, "error": None, "call_id": meta["call_id"],
                             "cost_usd": meta["cost_usd"], "usage": meta["usage"], "finish_reason": meta["finish_reason"],
                             "model": meta["model"], "latency_ms": meta["latency_ms"]})
            try:
                out = self._validate(raw, scene, utterance, selected_ids or [], pending)
                try:
                    data = json.loads(raw)
                except ValueError:
                    data = {}
                notes = list(out.get("normalized") or [])
                if data.get("temporary_purpose"):
                    notes.append({"note": "一時的な目的として解釈（除外規則は config の temporary_version）"})
                for u in (data.get("unhandled") or [])[:5]:
                    notes.append({"note": f"未対応として記録: {str(u)[:80]}"})
                out["normalized"] = notes
                out["temporary_purpose"] = bool(data.get("temporary_purpose"))
                # v4 だけが返す。v2・v3 では None（セッションは temporary_purpose を使う）
                out["edit_exception"] = bool(data.get("edit_exception")) if self.v4 else None
                out["retractions"] = self.check_retractions(data, utterance)
                out["unhandled"] = [str(u)[:80] for u in (data.get("unhandled") or [])][:5]
                out["interpreter_mode"] = "llm"
                if out["status"] == "failed" and not out.get("error_code"):
                    out["error_code"] = "unsupported_operation"
                    if out["unhandled"]:
                        out["message"] = "未対応の内容: " + "、".join(out["unhandled"])
                out["llm_meta"] = {**meta, "attempts": attempt + 1, "prompt_version": self.llm["prompt_version"],
                                   "raw_response": raw}
                out["evidence_trace"] = self.trace_evidence(data, utterance)
                if self.v5:            # 距離の項目（評価・範囲・確認への回答・続き・撤回）。距離の値は使わない
                    from . import distance_lang as DL
                    d = DL.validate_llm(data, utterance, scene, context, extractor=self.id)
                    out.update(d)
                    if out["status"] == "failed" and DL.has_content(d):
                        out.update(status="ok", error_code=None, message=None)
                self.last_meta = out["llm_meta"]
                return out
            except (ValueError, KeyError, TypeError, AttributeError) as ex:
                errors.append("schema_invalid: " + repr(ex))
                attempts[-1]["error"] = "schema_invalid: " + repr(ex)[:300]
        raise ProviderError(f"LLM解釈に失敗（{len(errors)}回）: {errors[-1] if errors else ''}")
