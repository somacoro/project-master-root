"""pw-dev-v24: pipeline24・support24・runner24・transport24・evaluate24 を、v23 のファイルから機械的に作る（旧版のファイルは変えない。手で編集しない）。`python analysis/spatial_step2_pw_v24_gen.py` で作り直し、内容が同じことを確かめる。

置き換えは全て『元の文字列がちょうど決めた回数現れる』ことを確かめてから当てる。元の版の sha256 の先頭を出力に残す。
"""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PK = HERE.parent / "plaza_backend"
OUT = PK / "consensus_w24"
SRC = "consensus_w23/"
sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()  # noqa: E731
GENBY = "analysis/spatial_step2_pw_v24_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）"

PIPE_DOC = f'''"""対話処理（pw-pipeline-v24、開発版・未採用）。引数は公開の入力実体だけ。pipeline23 から {GENBY}。

v23 からの差: 発話の解釈に interpret24、人物別記録に RecordStore24 を使う（優先だけの取り消しを、対象の比較だけに限る。対象・期間が決まらない時は何も消さず未確定として残す）。
"""'''
PIPE = [("from . import interpret23 as I23\nfrom .records23 import RecordStore23\n", "from . import interpret24 as I24\nfrom .records24 import RecordStore24\n", 1), ('PIPELINE23_VERSION = "pw-pipeline-v23"\n', 'PIPELINE24_VERSION = "pw-pipeline-v24"\n', 1), ("def run_support23(", "def run_support24(", 1),
        ("store = RecordStore23(persons,", "store = RecordStore24(persons,", 1), ("I23.interpret23(", "I24.interpret24(", 1), ('"version": PIPELINE23_VERSION', '"version": PIPELINE24_VERSION', 1)]
SUP_DOC = f'''"""支援処理（A・B・E）の呼び出し（pw-support-v24、開発版・未採用）。support23 から {GENBY}。v23 からの差: 対話処理に pipeline24 を使う。"""'''
SUP = [("from . import SUPPORT23_VERSION\nfrom . import pipeline23 as PL23\n", "from . import SUPPORT24_VERSION\nfrom . import pipeline24 as PL24\n", 1), ("PL23.PIPELINE23_VERSION", "PL24.PIPELINE24_VERSION", 1), ('"support": SUPPORT23_VERSION', '"support": SUPPORT24_VERSION', 1),
       ("def make_support23(", "def make_support24(", 1), ("rec = PL23.run_support23(", "rec = PL24.run_support24(", 1), ("PL23.PlanMismatch20", "PL24.PlanMismatch20", 1)]

RUN_DOC = f'''"""対話の実行処理（pw-runner-v24、開発版・未採用）。runner23 から {GENBY}。

runner23 からの差: 予期しない内部例外を、通常の無効な提案・応答の形式不正と区別する。FH の提案の検証と適用、B の支援処理、物理量と配置図の計算の中の例外と、旧版の処理が例外を技術失敗に変えて返した提案は、
  その試行を記録に数えず、送信処理（transport24.internal_fault24）で停止（internal_exception）を保存して止める。受信済みの応答・精算は先に保存されている。次の方式・後続の送信は始まらない。
"""'''
RUN = [("from . import RUNNER23_VERSION\n", "from . import RUNNER24_VERSION\nfrom . import faults24 as FT\n", 1), ("class Runner23(", "class Runner24(", 1), ('self.state["version"] = RUNNER23_VERSION', 'self.state["version"] = RUNNER24_VERSION', 1),
       ('''                except Exception as e:  # noqa: BLE001
                    prop = {"proposal_id": nid, "base_proposal_id": lv_id or "P000", "kind": "technical_failure", "valid": False, "has_layout": False, "state": None, "failure": f"validation_exception:{type(e).__name__}", "detail": {"exception": type(e).__name__, "message": str(e)[:200]}}
''', '''                except Exception as e:  # noqa: BLE001
                    raise self.fault24("fh_validate_apply", e, rn, nid, "FH", r.get("call_id")) from e
''', 1),
       ('''                except Exception as e:  # noqa: BLE001  支援処理の例外は技術失敗（実装上の異常と区別するため種類を残す）
                    prop = {"proposal_id": nid, "base_proposal_id": lv_id or "P000", "kind": "technical_failure", "valid": False, "has_layout": False, "state": None, "detail": {"exception": type(e).__name__, "message": str(e)[:200]}}
''', '''                except Exception as e:  # noqa: BLE001  支援処理の例外は、技術失敗に読み替えずに止める
                    raise self.fault24("support", e, rn, nid, "support") from e
''', 1),
       ('''            cls = classify_proposal20(prop, base_key)
            prop["raw_kind"]''', '''            conv = FT.converted24(prop)
            if conv is not None:                                 # 旧版の処理が内部例外を技術失敗に変えた場合
                raise self.fault24("fh_validate_apply" if c["method"] == "FH" else "support", conv, rn, nid, "FH" if c["method"] == "FH" else "support")
            cls = classify_proposal20(prop, base_key)
            prop["raw_kind"]''', 1),
       ('''                prop["public_quantities"] = c["quantities_fn"](prop["state"])
                prop["image"] = c["render_fn"](prop["state"], nid, prop["public_quantities"])
                prop["public_changes"] = prop.get("ops_text") or c["changes_fn"](prop.get("ops"))
''', '''                try:
                    prop["public_quantities"] = c["quantities_fn"](prop["state"])
                    prop["image"] = c["render_fn"](prop["state"], nid, prop["public_quantities"])
                    prop["public_changes"] = prop.get("ops_text") or c["changes_fn"](prop.get("ops"))
                except RN.StopRun:
                    raise
                except Exception as e:  # noqa: BLE001
                    raise self.fault24("quantities_render", e, rn, nid, "apply") from e
''', 1),
       ('''    def stop_iprime_failure22(self, u, rn, det, lv_id):''', '''    def fault24(self, stage, e, rn, nid, role, call_id=None):
        """内部例外の停止を保存し、送出する例外を返す。"""
        c = self.c
        return self.T.internal_fault24(stage, e, {"dialogue": c["dialogue"], "method": c["method"], "round": int(rn[5:]), "person": None}, role=role, call_id=call_id, proposal_id=nid)

    def stop_iprime_failure22(self, u, rn, det, lv_id):''', 1)]

TR_DOC = f'''"""送信処理（pw-transport-v24、開発版・未採用）。transport23 から {GENBY}。順番と記録の形は保つ。

transport23 からの差:
  1. 応答の検証関数の中の例外を、LLM の形式不正として送り直さない。応答と精算（または留保）を残し、停止（internal_exception）を試行の記録と halt.json に保存する。検証・適用・支援処理の内部例外も同じ入口（internal_fault24）で止める
  2. 応答の処理区分（service_tier）を保存し、要求した区分と違う・入っていない時は、設定の異常として止める。その試行の費用は、最も高い区分の倍率までの最大額で課金不明として留保する
  3. 生の応答の本体は限定領域（persona_and_evaluator_only/ledgers/raw_responses.jsonl）に先に保存し、通常の領域（ledgers/responses.jsonl）には使用量などと参照（ハッシュ・文字数・場所）だけを置く。
     試行の記録に残す応答は、本人役は公開の欄（発話・明示反応）だけ、解釈器・FH は検証に合格した文だけ。形式不正の応答は種類と参照だけ
  4. 保存した応答の再利用の前と、台帳へ書く前にも、実行 ID・実施単位・実行版・条件・承認の根拠・台帳の起点・この実行の行の対応を照合する（control24.verify24）。合わなければ書かずに止める
  5. 画像の入力の上界の根拠が当てはまらない大きさの画像は送らない（安全な予約額を確保できない）
"""'''
TR = [("from . import TRANSPORT23_VERSION\nfrom . import boundary23 as BD\nfrom . import control23 as CT\nfrom . import send23 as SD\n", "from ..consensus_w23 import boundary23 as BD\nfrom . import TRANSPORT24_VERSION\nfrom . import control24 as CT\nfrom . import faults24 as FT\nfrom . import send24 as SD\n", 1),
      ("CRASH_CODES23 = dict(T22.CRASH_CODES22, after_account_row_before_halt=28, after_stop_row_before_halt=29)", "CRASH_CODES24 = dict(T22.CRASH_CODES22, after_account_row_before_halt=28, after_stop_row_before_halt=29, after_raw_before_reference=30, after_fault_row_before_halt=31)", 1),
      ("os._exit(CRASH_CODES23[point])", "os._exit(CRASH_CODES24[point])", 1), ('RESP_KEYS = ("text", "usage", "request_id", "model", "finish_reason", "latency_ms")', 'RESP_KEYS = ("text", "usage", "request_id", "model", "finish_reason", "latency_ms", "service_tier")', 1),
      ("def body_for_log23(", "def body_for_log24(", 1), ("body_for_log23(fr))", "body_for_log24(fr))", 1), ("class Transport23(", "class Transport24(", 1), ('__all__ = ["TRANSPORT23_VERSION", "Transport23", "CRASH_CODES23"]', '__all__ = ["TRANSPORT24_VERSION", "Transport24", "CRASH_CODES24"]', 1),
      ('''        r = CT.preflight23(self.control, self.ledger, self.rp)
        self._ready = "preflight"
        return r
''', '''        r = CT.preflight24(self.control, self.ledger, self.rp, self.raw_path)
        self._ready = "preflight"
        return r

    # ------------------------------------------------------------------ 生の応答・照合・内部例外
    @property
    def raw_path(self):
        return Path(self.control.dir) / CT.RAW_REL24

    def responses(self):
        """試行 ID → 生の応答（限定領域の本体）。"""
        return {r["attempt_id"]: r for r in CT.read_jsonl24(self.raw_path)[0]}

    @staticmethod
    def text_ref24(text):
        t = text or ""
        return {"text_sha256": hashlib.sha256(t.encode("utf-8", "surrogatepass")).hexdigest(), "text_chars": len(t), "text_ref": "raw_responses（限定領域。attempt_id で引く）"}

    def _append(self, path, row):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", errors="surrogatepass") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\\n")
            f.flush()
            os.fsync(f.fileno())

    def _reference_row(self, raw):
        r = raw["response"]
        return dict({k: v for k, v in raw.items() if k != "response"}, response=dict({k: r.get(k) for k in RESP_KEYS if k != "text"}, **self.text_ref24(r.get("text"))))

    def _save_raw24(self, aid, role, tag, final_sha, resp):
        raw = {"attempt_id": aid, "run_id": self.run_id, "role": role, **tag, "final_sha": final_sha, "response": {k: resp.get(k) for k in RESP_KEYS}}
        self._append(self.raw_path, raw)
        self._crash("after_raw_before_reference", role)
        self._append(self.rp, self._reference_row(raw))

    def _verify24(self, where, tag, call_id, role):
        """保存した応答の再利用・台帳への同期の直前の照合。合わなければ、停止を保存して止める（台帳・応答は変えない）。"""
        if self.control is None:
            return
        probs = CT.verify24(self.control, self.ledger, self.rp, self.raw_path)
        if probs:
            why = CT.worst_reason24(probs)
            self._stop22(tag, call_id, 0, role, "verification_failed", f"{where}: " + "; ".join(str(p) for _, p in probs)[:240], T21.ApprovalStop21(f"{why}:{where}"), halt=why, where=where)

    def internal_fault24(self, stage, e, tag, role=None, call_id=None, attempt=0, **extra):
        """内部例外の記録と停止の保存。戻り値: 送出する例外（InternalFault24）。"""
        info = e if isinstance(e, dict) else FT.describe24(e)
        self._w(tag, call_id, attempt, role, "internal_fault", stage=stage, halt=FT.REASON24, **info, **extra)
        self._crash("after_fault_row_before_halt", role)
        self._halt(FT.REASON24, f"{stage}:{info.get('error_type')} {info.get('where')}", tag, call_id)
        return FT.InternalFault24(stage, info)

    @staticmethod
    def public_part24(obj):
        """本人役の応答のうち、公開される欄だけ（発話と明示反応）。ほかの欄は件数も含めて限定領域の本体にだけ残る。"""
        out = {k: obj[k] for k in ("utterance",) if k in obj}
        if "reaction" in obj:
            rx = obj["reaction"]
            out["reaction"] = {k: rx.get(k) for k in ("choice", "to")} if isinstance(rx, dict) else rx
        return out

    def _outcome(self, tag, base, call_id, a, role, resp, validate):
        """保存済みの生の応答の復号と検証。形式不正は種類と参照だけを残して次の試行へ。検証関数の中の例外は、形式不正と区別して止める。"""
        text, fin, ref = resp.get("text"), resp.get("finish_reason"), self.text_ref24(resp.get("text"))
        if not text:
            self._w(tag, call_id, a, role, "no_output", error=f"empty_content:finish_reason={fin}", **base)
            return None
        if fin not in (None, "stop"):
            self._w(tag, call_id, a, role, "invalid_output", error=f"finish_reason:{fin}", response_ref=ref, **base)
            return None
        try:
            obj, err = T22.decode22(role, text)
            if err is None and validate is not None:
                err = validate(obj)
        except Exception as e:  # noqa: BLE001
            raise self.internal_fault24("response_validator", e, tag, role=role, call_id=call_id, attempt=a, response_ref=ref) from e
        if err:
            self._w(tag, call_id, a, role, "invalid_output", error=str(err)[:200], response_ref=ref, **base)
            return None
        obj = self.public_part24(obj) if role == "P" else obj
        self._w(tag, call_id, a, role, "ok", response=obj, response_ref=ref, **base)
        return obj
''', 1),
      ('''        info = {"prompt_tokens": pt, "completion_tokens": ct,''', '''        tier_bad = None if self._tier_expected(role) is None else SD.tier_problem24(self._tier_expected(role), resp.get("service_tier"))
        info = {"service_tier": resp.get("service_tier"), "prompt_tokens": pt, "completion_tokens": ct,''', 1),
      ("bad = SD.usage_problem23(u, resp.get(\"text\"))", "bad = SD.usage_problem24(u, resp.get(\"text\"))", 1),
      ('''        if bad:
            held = round(max(wc, max(pt or 0, bound) * pin + max(ct or 0, max_out or 0) * pout), 10)
            self._w(tag, call_id, a, role, "billing_unknown", held_usd=held, why=bad, bound_exceeded=over, usage_seen=sorted(u), **info, **extra)
''', '''        if bad or tier_bad:
            mul = SD.TIER_WORST_MULTIPLIER24 if tier_bad else 1.0             # 処理区分が分からない・違う時は、最も高い区分の料金までを見込む
            held = round(max(wc, (max(pt or 0, bound) * pin + max(ct or 0, max_out or 0) * pout) * mul), 10)
            self._w(tag, call_id, a, role, "billing_unknown", held_usd=held, why=";".join(x for x in (bad, tier_bad) if x), bound_exceeded=over, usage_seen=sorted(u), halt="transport_auth_config" if tier_bad else None, **info, **extra)
''', 1),
      ("cost_estimate_standard=SD.cost_estimate23(u)", "cost_estimate_standard=SD.cost_estimate24(u)", 1),
      ('''        elif bad and self.billing_unknown_total() >= self.max_billing_unknown:
            self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", tag, call_id)
        return st
''', '''        elif tier_bad:
            self._halt("transport_auth_config", tier_bad, tag, call_id)
        elif bad and self.billing_unknown_total() >= self.max_billing_unknown:
            self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", tag, call_id)
        return dict(st, tier_problem=tier_bad)

    def _tier_expected(self, role):
        return (self.model_cfg.get(role) or {}).get("service_tier")
''', 1),
      ('''        n, extra = 0, ({"written_on_resume": True} if on_resume else {})
        for (c, a), v in self._attempts().items():
            aid = f"{c}:{a}"
            r = v.get("settled") or v.get("billing_unknown")
            if aid in have or r is None:
                continue
''', '''        n, extra = 0, ({"written_on_resume": True} if on_resume else {})
        todo = [(c, a, v) for (c, a), v in self._attempts().items() if f"{c}:{a}" not in have and (v.get("settled") or v.get("billing_unknown")) is not None]
        if todo:
            v0 = todo[0][2]["reserved"]
            self._verify24("ledger_sync", {k: v0.get(k) for k in ("dialogue", "method", "round", "person")}, todo[0][0], v0.get("role"))
        for c, a, v in todo:
            aid = f"{c}:{a}"
            r = v.get("settled") or v.get("billing_unknown")
''', 1),
      ('"response_model", "latency_ms", "fake_usage")}, est_input_tokens', '"response_model", "latency_ms", "fake_usage", "service_tier")}, est_input_tokens', 1),
      ("    def recover23(self):", "    def recover24(self):", 1), ('''        resps = self.responses()
        for (c, a), v in sorted(self._attempts().items()):
            if any(s in v for s in CLOSED):
''', '''        resps = self.responses()
        have_ref = {r.get("attempt_id") for r in CT.read_jsonl24(self.rp)[0]}
        for aid, raw in resps.items():                               # 本体の保存の後・参照の行の前の中断: 参照の行を足す
            if aid not in have_ref:
                self._append(self.rp, self._reference_row(raw))
                note["reference_rows_added"] = note.get("reference_rows_added", 0) + 1
        for (c, a), v in sorted(self._attempts().items()):
            if any(s in v for s in CLOSED):
''', 1),
      ('''        if fr["input_tokens_bound"] > SD.LONG_CONTEXT:''', '''        if self.gate is not None and fr.get("service_tier") != ((self.gate.design["conditions"].get("model_cfg") or {}).get(role) or {}).get("service_tier"):
            self._stop22(tag, call_id, a, role, "approval_stop", ["request differs from the design: service_tier"], T21.ApprovalStop21("approval_stop:design_mismatch"), halt="approval_stop", **base)
        if not fr.get("image_bound_ok", True):
            self._stop22(tag, call_id, a, role, "budget_cap_reached", f"image is larger than the size the input bound was derived for: {fr.get('image_patches')} patches", RN.StopRun("budget_cap_reached"), halt="budget_cap_reached", **base)
        if fr["input_tokens_bound"] > SD.LONG_CONTEXT24:''', 1),
      ("fr = SD.build_request23(role, body,", "fr = SD.build_request24(role, body,", 1), ("sc = SD.scan_final23(fr, mk,", "sc = SD.scan_final24(fr, mk,", 1),
      ('''        if prev is not None:
            if prev.get("reuse_key") == rk:
''', '''        if prev is not None:
            self._verify24("reuse_saved_response", tag, call_id, role)
            if prev.get("reuse_key") == rk:
''', 1),
      ('''                    obj = self._outcome(tag, base, call_id, a, role, resps[f"{c}:{a}"]["response"], validate)
                    if obj is not None:''', '''                    self._verify24("reuse_saved_response", tag, call_id, role)
                    obj = self._outcome(tag, base, call_id, a, role, resps[f"{c}:{a}"]["response"], validate)
                    if obj is not None:''', 1),
      ('''            self.rp.parent.mkdir(parents=True, exist_ok=True)
            with open(self.rp, "a", encoding="utf-8") as f:
                f.write(json.dumps({"attempt_id": aid, "run_id": self.run_id, "role": role, **tag, "final_sha": fr["final_sha"], "response": {k: resp.get(k) for k in RESP_KEYS}}, ensure_ascii=False) + "\\n")
                f.flush()
                os.fsync(f.fileno())
''', '''            self._save_raw24(aid, role, tag, fr["final_sha"], resp)
''', 1),
      ('''            if st["bound_exceeded"]:
                raise RN.StopRun("bound_exceeded")
''', '''            if st["bound_exceeded"]:
                raise RN.StopRun("bound_exceeded")
            if st.get("tier_problem"):                                 # 処理区分の異常: 応答は保存してあるが、対話を続けない
                raise RN.StopRun(f"transport_auth_config:{st['tier_problem']}")
''', 1)]

EV_DOC = f'''"""公開発話だけからの独立評価（pw-evaluate-v24、開発版・未採用。評価側だけで使う）。evaluate23 から {GENBY}。支援側の解釈・記録・重み・採点は読まない（nonimprovement23 だけは、評価の後の切り分け用に採点表を読む。区分・分母には使わない）。

evaluate23 からの差（ほかの関数の名前・規則・分母は v23 のまま）:
  1. 優先だけの撤回（priority_withdrawal_clauses24・prepare_texts24）: 対象の優先が公開発話から一つに決まる時だけ、その表明を無効にする。v23 は、項目だけを述べた撤回で、その項目を優先する全ての表明を消していた。
     対象・有効期間が決まらない撤回は、どれも消さず、未確定（unresolved24）として残す。期限の過ぎた今回限りの表明と、後の逆向きの表明で置き換わった表明は、対象の候補に入れない。
     同じ発話に継続と今回だけの表明が並ぶ時は、文ごとの有効期間で区別し、該当する文だけから外す。『…という話は全部取り消します』も優先だけの撤回として読む
  2. nonimprovement23 の候補は、候補 ID でなく、独立に照合した対応（match24）で評価側の値に結ぶ（呼び出し側の変更）
"""'''
EV = [("from . import EVALUATE23_VERSION\nfrom . import link23 as LK\n", "from ..consensus_w23 import link23 as LK\nfrom . import EVALUATE24_VERSION\n", 1), ("version=EVALUATE23_VERSION", "version=EVALUATE24_VERSION", 1),
      ("texts, wd, exc = prepare_texts23(raw, person, step_round, attempt_log)", "texts, wd, exc = prepare_texts24(raw, person, step_round, attempt_log)", 1),
      ("priority_withdrawals23=wd, exceptions23=exc,", "priority_withdrawals24=wd, priority_withdrawal_unresolved24=any(x[\"unresolved24\"] for x in wd), exceptions23=exc,", 1),
      ("priority_withdrawal_clauses23(EV22.drop_mentions22(u[\"text\"])[0])", "priority_withdrawal_clauses24(EV22.drop_mentions22(u[\"text\"])[0])", 2), ("rest, wd = priority_withdrawal_clauses23(t)", "rest, wd = priority_withdrawal_clauses24(t)", 1)]
EV_CLAUSE_NEW = '''RX_VAL_THIS24 = re.compile(r"(?:今回|今|この案)(?:だけ|限り)の[^、。]{0,24}?(?:優先|重視)|(?:今回|今|この案)(?:だけ|限り|は|では)[^、。]*?(?:優先|重視)[^、。]{0,8}?と(?:いう|いった|言った)")
RX_NOW24 = re.compile(r"(?:今回|今|この案)(?:だけ|限り|は|では)")
RX_VAL_PERSIST24 = re.compile(r"(?:今後も|これからも|今後ずっと|ずっと|いつも(?:の)?|引き続き|継続(?:の|して)|次からも)[^、。]*?(?:優先|重視)")
RX_ALL24 = re.compile(r"全部|すべて|全て|どれも|どちらも|いずれも|両方")
RX_PAIR_BA24 = re.compile(r"(?P<b>[^、。]{1,18}?)より(?:も)?、?(?P<a>[^、。]{1,18}?)(?:を|の方を|のほうを|が)?(?:優先|重視)")
RX_PAIR_AB24 = re.compile(r"(?P<a>[^、。]{1,18}?)(?:を|の方を|のほうを|が)(?P<b>[^、。]{1,18}?)より(?:も)?(?:優先|重視)")


RX_PRI_WD24 = re.compile(RX_PRI_WD23.pattern + r"|(?:優先|重視)(?:順位|度)?(?:する|して(?:ほしい|もらう|ください)?|したい|の|で)?(?:と(?:いう|いった|言った|の))?(?:話|件|お願い|希望|依頼|こと|発言|表明)?(?:は|を|も)?、?(?:全部|すべて|全て|どれも|いずれも|どちらも|両方(?:とも)?)、?" + _END)


def _priorities24(u):
    """撤回の対象を探すための優先の表明: 文ごとに分け、有効期間もその文の語で読む（その文に語がなければ発話全体の語）。同じ発話に継続と今回だけの表明が並ぶ時に、区別して残すため。"""
    whole, out = E18._n(u["text"]), []
    for k, sent in enumerate(re.split(r"(?<=[。！!？?])", whole)):
        for p in _priorities(dict(u, text=sent)):
            if p["validity"] == "unknown":
                p = dict(p, validity="this_turn" if E18.RX_THIS.search(whole) else "persistent" if E18.RX_PERSIST.search(whole) else "unknown")
            out.append(dict(p, sent=k))
    return out


def _drop_in_sentence24(text, p):
    ss = re.split(r"(?<=[。！!？?])", E18._n(text))
    ss[p["sent"]] = _drop_pair(ss[p["sent"]], p["a"], p["b"]) if p["kind"] == "pair" else _drop_unique(ss[p["sent"]], p["a"])
    return "".join(ss)


def priority_withdrawal_clauses24(text):
    """優先だけの撤回の節と、それを除いた文。戻り値: (残りの文, [{clause, items, pair, pair_stated, validity, all}])。
    節の前が『…より、』で終わる時は、そこまで含めて対を読む。pair_stated は対の形で述べたか（項目に直せなくても真）。validity は、取り消す優先の期間を述べた語（this_turn・persistent）、取り消し自体が今回だけと読める語（withdraw_this_time）、なし（None）。"""
    out, found = [], []
    for sent in re.split(r"(?<=[。！!？?])", E18._n(text or "")):
        m = RX_PRI_WD24.search(sent)
        while m:
            a, b = _clause_span(sent, m)
            while a > 0 and re.search(r"より(?:も)?$", sent[:a - 1]):
                a = sent.rfind("、", 0, a - 1) + 1
            cl = sent[a:b]
            pr = RX_PAIR_BA24.search(cl) or RX_PAIR_AB24.search(cl)
            if pr:
                its = [x[0] for x in (E18.word_target(pr.group("a")), E18.word_target(pr.group("b"))) if x]
            else:
                tg = E18.word_target(cl)
                its = [tg[0]] if tg else []
            v = "this_turn" if RX_VAL_THIS24.search(cl) else "persistent" if RX_VAL_PERSIST24.search(cl) else "withdraw_this_time" if RX_NOW24.search(sent[:b]) else None
            found.append({"clause": cl.strip("、"), "items": its, "pair": bool(pr) and len(its) == 2 and its[0] != its[1], "pair_stated": bool(pr), "validity": v, "all": bool(RX_ALL24.search(cl))})
            sent = sent[:a] + sent[b:]
            m = RX_PRI_WD24.search(sent)
        out.append(sent)
    return "".join(out), found


def _live24(pri, attempt_log, r):
    """巡 r の撤回の時点で有効な優先の表明: 期限の過ぎた今回限りの表明と、後の逆向きの表明（同じ種類の期間）で置き換わった表明を除く。"""
    w = E21.window21(attempt_log, r)
    live = [p for p in pri if p["validity"] != "this_turn" or p["round"] >= w]
    cls = lambda p: p["validity"] == "this_turn"  # noqa: E731
    out = []
    for i, p in enumerate(live):
        if p["kind"] == "pair" and any(q["kind"] == "pair" and (q["a"], q["b"]) == (p["b"], p["a"]) and cls(q) == cls(p) for q in live[i + 1:]):
            continue
        out.append(p)
    return out


def _targets24(f, live):
    """撤回の節の対象。戻り値: (状態, 対象の表明)。"""
    key = lambda p: (p["kind"], p["a"], p["b"])  # noqa: E731
    if not live:
        return "no_active_priority", []
    if f["pair_stated"]:
        if not f["pair"]:
            return "target_unresolved", []
        pool = [p for p in live if p["kind"] == "pair" and (p["a"], p["b"]) == tuple(f["items"])]
        if not pool:
            return ("pair_not_active" if any(p["a"] == f["items"][0] for p in live) else "no_active_priority_for_item"), []
    elif f["items"]:
        pool = [p for p in live if p["a"] == f["items"][0]]
        if not pool:
            return "no_active_priority_for_item", []
    else:
        pool = live
    if len({key(p) for p in pool}) > 1 and not f["all"]:
        return "target_unresolved", []
    this = {p["validity"] == "this_turn" for p in pool}
    if f["validity"] in ("this_turn", "persistent"):
        pool = [p for p in pool if (p["validity"] == "this_turn") == (f["validity"] == "this_turn")]
        return ("applied", pool) if pool else ("period_not_active", [])
    if f["validity"] == "withdraw_this_time" and False in this:
        return "period_unresolved", []
    if len(this) > 1 and not f["all"]:
        return "period_unresolved", []
    return "applied", pool


'''
EV_WD_OLD = '''        rest, found = priority_withdrawal_clauses23(u["text"])
        u["text"] = rest
        for f in found:
            pri = [dict(p, idx=j) for j, x in enumerate(mine[:i + 1]) for p in _priorities(x)]
            if f["pair"]:
                hit = [p for p in pri if p["kind"] == "pair" and (p["a"], p["b"]) == (f["items"][0], f["items"][1])]
            elif f["items"]:
                hit = [p for p in pri if p["a"] == f["items"][0]]
            else:
                hit = pri if len({(p["kind"], p["a"], p["b"]) for p in pri}) == 1 else []
            st = "applied" if hit else ("no_active_priority" if not pri or f["items"] else "target_unresolved（対象の優先が一つに決まらない。どれも消さない）")
'''
EV_WD_NEW = '''        rest, found = priority_withdrawal_clauses24(u["text"])
        u["text"] = rest
        for f in found:
            pri = [dict(p, idx=j) for j, x in enumerate(mine[:i + 1]) for p in _priorities24(x)]
            live = _live24(pri, attempt_log, rn(u["round"]))
            st, hit = _targets24(f, live)
'''
EV_ROW_OLD = '''wd.append({"utterance_id": u["utterance_id"], "clause": f["clause"], "items": f["items"], "status": st, "affects": [{k: p[k] for k in ("kind", "a", "b", "utterance_id", "validity")} for p in hit], "wish_kept": True})'''
EV_ROW_NEW = '''br = lambda xs: [{k: p[k] for k in ("kind", "a", "b", "utterance_id", "validity")} for p in xs]  # noqa: E731
            wd.append({"utterance_id": u["utterance_id"], "clause": f["clause"], "items": f["items"], "period_stated": f["validity"], "status": st, "unresolved24": st in ("target_unresolved", "period_unresolved"), "active_before": br(live), "affects": br(hit), "kept": br([p for p in live if p not in hit]), "wish_kept": True})'''


EV_DROP_OLD = '''                x["text"] = _drop_pair(x["text"], p["a"], p["b"]) if p["kind"] == "pair" else _drop_unique(x["text"], p["a"])
            '''
EV_DROP_NEW = '''                x["text"] = _drop_in_sentence24(x["text"], p)                  # 該当する文の中だけ（ほかの文の同じ対は残す）
            '''


def ev_edit(t):
    a, b = t.index("def priority_withdrawal_clauses23(text):"), t.index("def _drop_pair(text, a, b):")
    t = t[:a] + EV_CLAUSE_NEW + t[b:]
    for o, n in ((EV_WD_OLD, EV_WD_NEW), (EV_ROW_OLD, EV_ROW_NEW), (EV_DROP_OLD, EV_DROP_NEW), ("def prepare_texts23(", "def prepare_texts24("), ("texts は prepare_texts23 の文", "texts は prepare_texts24 の文")):
        if t.count(o) != 1:
            raise SystemExit(f"evaluate: 置き換えの対象が {t.count(o)} 回: {o[:60]!r}")
        t = t.replace(o, n)
    return t


CP_DOC = f'''"""対話の逐次実行（pw-campaign-v24、開発版・未採用）。campaign23 から {GENBY}。順番は campaign23 と同じ。

差: ①停止の理由に、予期しない内部例外（internal_exception）を含める（次の方式を始めない） ②復元の中の照合が合わない時（台帳へ書く前の停止）を、想定した停止として戻す ③段階を特定していない所で起きた例外も、内部例外として試行の記録と停止に残す
"""'''
CPR = [("from . import CAMPAIGN23_VERSION\nfrom . import control23 as CT\n", "from ..consensus_w14 import runner14 as RN\nfrom . import CAMPAIGN24_VERSION\nfrom . import control24 as CT\n", 1), ("RunLocked23 = ", "RunLocked24 = ", 1), ("def run_campaign23(", "def run_campaign24(", 1), ("make_transport(): Transport23", "make_transport(): Transport24", 1),
       ('"version": CAMPAIGN23_VERSION', '"version": CAMPAIGN24_VERSION', 1), ("except CT.PreflightStop23 as e:", "except CT.PreflightStop24 as e:", 1), ("in CT22.HALT_REASONS22", "in CT.HALT_REASONS24", 1),
       ('''        out["recover"], out["stage"] = T.recover23(), "run"
''', '''        try:
            out["recover"], out["stage"] = T.recover24(), "run"
        except RN.StopRun as e:                                   # 台帳へ書く前の照合に合わない（停止は保存済み。送信は始めない）
            return dict(out, stage="recover", halted=control.halted() or {"reason": str(e).split(":")[0], "persisted": False})
''', 1),
       ('''                control.halt("unhandled_exception", type(e).__name__, dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": "unhandled_exception", ''', '''                try:
                    why = str(T.internal_fault24("dialogue", e, {"dialogue": d, "method": m})).split(":")[0]
                except Exception:  # noqa: BLE001  記録そのものができない時も、停止だけは残す
                    why = "unhandled_exception"
                    control.halt(why, type(e).__name__, dialogue=d, method=m)
                out["dialogues"][f"{d}|{m}"] = {"reason": why, ''', 1)]
JOBS = [("campaign23.py", "campaign24.py", CP_DOC, CPR, None), ("pipeline23.py", "pipeline24.py", PIPE_DOC, PIPE, None), ("support23.py", "support24.py", SUP_DOC, SUP, None), ("runner23.py", "runner24.py", RUN_DOC, RUN, None), ("transport23.py", "transport24.py", TR_DOC, TR, None), ("evaluate23.py", "evaluate24.py", EV_DOC, EV, ev_edit)]


def build(src, doc, repl, pre):
    s = (PK / SRC / src).read_text(encoding="utf-8")
    p = s.split('"""', 2)
    t = p[0] + doc + p[2]
    if pre:
        t = pre(t)
    for o, n, cnt in repl:
        if t.count(o) != cnt:
            raise SystemExit(f"{src}: 置き換えの対象が {t.count(o)} 回（{cnt} 回でない）: {o[:90]!r}")
        t = t.replace(o, n)
    return t, sha(s)[:16]


def main():
    out = []
    for src, dst, doc, repl, pre in JOBS:
        t, sh = build(src, doc, repl, pre)
        p = OUT / dst
        if p.exists():
            st = "same" if p.read_text(encoding="utf-8") == t else "DIFFERENT"
            if st == "DIFFERENT" and "--force-dev" in sys.argv:
                p.write_text(t, encoding="utf-8")
                st = "rewritten"
        else:
            p.write_text(t, encoding="utf-8")
            st = "written"
        out.append({"file": dst, "from": SRC + src, "from_sha16": sh, "sha16": sha(t)[:16], "status": st})
    for r in out:
        print(r)
    return out


if __name__ == "__main__":
    r = main()
    sys.exit(1 if any(x["status"] == "DIFFERENT" for x in r) else 0)
