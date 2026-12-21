"""実施用の送信処理（pw-transport-v22、開発版・未採用）。実送信は無効（送信の直前の HTTP の関数は偽のものだけを受け付ける）。transport21・send17・llm_io は変えない。

送信の経路は、既存の実送信口（consensus_pub.llm_io.ApprovalGatedChatTransport.send）と同じ関数で、HTTP の関数（http_fn）とヘッダーの関数だけを外から渡す。v22 が受け付ける http_fn は is_fake22=True の偽だけで、
実の HTTP の関数・認証情報・実の承認記録・実台帳は接続していない（REAL_SEND_ENABLED22=False）。

1 試行の順番（v17 の順番を、役割が 3 つの対話に当てる）:
  停止の確認 → 本文の作成 → 境界の検査（由来の照合） → 保存した応答の再利用の判定 → 承認・設計・台帳の帰属の照合 → 試行・課金不明・費用の上限 → 予約の記録 → 送信の開始の記録 → HTTP → 生の応答の保存 → 精算の記録 → 台帳の行
  → 応答の復号と検証 → 結果の記録
  生の応答と精算を検証より先に保存するので、検証中の例外で応答・試行・精算を失わない（v21 は検証の後にまとめて 1 行を書いていた）。

transport21 からの差:
  1. 費用停止の規則 A の使用額に、未精算の予約額を足す（精算額＋留保額＋未精算の予約額＋次の試行の最大費用 ≤ 上限）。規則 B は変えない（予約額の累計＋次の試行の最大費用 ≤ 上限）
  2. 中断からの復元（recover22）: 送信の開始の記録がない予約は未送信として解放する（試行に数えない）。開始の記録があり応答が保存済みなら、保存した応答から精算して続ける（送り直さない）。どちらでもなければ課金不明として留保し、送り直さない
  3. 通信の失敗のうち、送信の有無・課金が分からないもの（タイムアウト・接続断・5xx・408・429・応答の復号の失敗）は留保し、送り直さない。使用量のない応答も課金不明として留保する（応答は使う）
  4. 再試行の上限は、呼び出しごとの試行の記録から数える（再起動・鍵の違いで 0 に戻さない）
  5. 止めた理由が後続を止める種類なら、停止（halt）を保存する（control22）
"""
import hashlib
import json
import os
from pathlib import Path

from ..consensus_pub import llm_io as IO
from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w17 import send17 as S17
from ..consensus_w19 import runner19 as RN19
from ..consensus_w21 import send21 as SD21
from ..consensus_w21 import transport21 as T21
from . import TRANSPORT22_VERSION
from . import boundary22 as BD
from . import control22 as CT
from . import send22 as SD22

REAL_SEND_ENABLED22 = False                                  # 実送信は無効。有効にする変更は、新しい承認の後の別版で行う
FAKE_RUN_PREFIX22, REAL_RUN_PREFIX22 = "fake-nd-", "nd-"
NOT_SENT_KINDS = ("not_configured", "no_" + "api" + "_key", "env_unavailable")
AUTH_KINDS = IO.AUTH_CONFIG_KINDS
CLOSED = ("settled", "billing_unknown", "released_not_sent")
OUTCOMES = ("ok", "no_output", "invalid_output")
NotConnected22 = T21.NotConnected21


class ChatPort22(IO.ApprovalGatedChatTransport):
    """既存の実送信口の send（HTTP の呼び出し・失敗の分類・応答の取り出し）をそのまま使う。承認記録・環境変数・認証情報を読む初期化は行わない。"""

    name = "openai-chat-gated（http_fn は偽）"
    real = False

    def __init__(self, http_fn, endpoint="fake://chat/completions", timeout=60):
        if not REAL_SEND_ENABLED22 and getattr(http_fn, "is_fake22", False) is not True:
            raise NotConnected22("v22 の送信口は偽の HTTP の関数だけを受け付ける（実送信は無効）")
        self.http_fn, self.endpoint, self.timeout, self.headers_fn = http_fn, endpoint, timeout, (lambda: {"Content-Type": "application/json"})


def design22(unit, run_id, cond, caps, budget_rule):
    """実行単位の設計。cond: control22.run_conditions22 の全体（人物 → 班・本文・図の対応を含む）。"""
    return T21.design21(unit, run_id, cond, caps, budget_rule, list(cond["dialogues"]))


def approval_problems22(approval, run_id, design, ledger_path, known_attempts=None, mode="fake"):
    """承認記録・実行 ID・設計・台帳の起点・上限の照合（外部と通信しない）。mode="real" は照合の結果に加えて、実送信が無効であることを必ず問題に入れる。"""
    if mode == "fake":
        return T21.approval_problems21(approval, run_id, design, ledger_path, known_attempts, "fake")
    if mode != "real":
        raise ValueError(mode)
    probs = []
    la = None
    if approval is None:
        probs.append("approval record missing")
    else:
        miss = [f"missing {k}" for k in T21.APPROVAL_KEYS21 if approval.get(k) in (None, "")]
        probs += miss
        if approval.get("mock") is not False:
            probs.append("approval record is a mock record (a mock approval cannot be used for a real run)")
        if not str(run_id).startswith(REAL_RUN_PREFIX22) or str(run_id).startswith(FAKE_RUN_PREFIX22):
            probs.append(f"run_id does not start with {REAL_RUN_PREFIX22}")
        if not miss:
            if design is None or not T21.design_ok21(design):
                probs.append("design hash is inconsistent (design_sha256 does not match its content)")
            else:
                if approval["run_id"] != run_id or design["run_id"] != run_id:
                    probs.append("run_id differs from the approved run_id or the design run_id")
                if approval["design_sha256"] != design["design_sha256"]:
                    probs.append("design hash differs from the approved one")
                if approval["unit"] != design["unit"] or approval["budget_rule"] != design["budget_rule"]:
                    probs.append("execution unit or budget rule differs from the approved one")
                for k in ("approved_usd", "max_attempts", "max_billing_unknown"):
                    if float(approval[k]) != float(design["caps"][k]):
                        probs.append(f"{k} differs from the design cap")
            if ledger_path is None or not Path(ledger_path).exists():
                probs.append("ledger unavailable")
            else:
                la = S17.ledger_attribution(ledger_path, S17.baseline_of(approval), run_id, known_attempts)
                probs += la["problems"]
    if os.environ.get("PLAZA_API_DISABLED"):
        probs.append("PLAZA_API_DISABLED is set")
    if not REAL_SEND_ENABLED22:
        probs.append("real send is disabled in v22 (REAL_SEND_ENABLED22=False)")
    return probs, la


def request_matches_design22(fr, role, person, dialogue, design, private=None):
    """最終送信予定本文が設計の条件と合うか（モデル・出力上限・推論の設定・指示文・画像の細かさと数・人物ごとの図と本文）。"""
    c = design["conditions"]
    prow = ((c["dialogues"].get(dialogue) or {}).get("persons") or {}).get(person) or {}
    out = T21.request_matches_design21(fr, role, dict(design, conditions=dict(c, figure_shas=[prow.get("figure_sha256")])), fr["images"][0]["sha256"] if role == "P" and fr["images"] else None)
    if role == "P" and private is not None and CT.persona_row22(None, private)["private_sha256"] != prow.get("private_sha256"):
        out.append("private_material")
    return out


class Gate22(T21.Gate21):
    """隔離した模擬台帳への記録（実台帳と同じ行の形式 ledger-row-v2 の欄）と、承認の照合。実台帳のパスは受け付けない。"""

    def __init__(self, design, approval, run_id, ledger_path, real_ledger_path, mode="fake"):
        super().__init__(design, approval, run_id, ledger_path, real_ledger_path, mode)
        if Path(ledger_path).name == "api_ledger.jsonl":
            raise NotConnected22("実台帳と同じ名前のファイルを書き込み先にしない")

    def problems(self, known_attempts):
        return approval_problems22(self.approval, self.run_id, self.design, self.ledger_path, known_attempts, self.mode)

    def row(self, attempt_id, status, role, dialogue, method, cost_usd=0.0, cost_reserved_usd=0.0, **kw):
        mc = self.design["conditions"]["model_cfg"].get(role) or {}
        cid, n = attempt_id.rsplit(":", 1)
        return self.record(attempt_id, status, role, dialogue, method, cost_usd=cost_usd, cost_reserved_usd=cost_reserved_usd, ts=IO.now_iso(), call_id=f"{self.run_id}:{cid}", ledger_row_rule="ledger-row-v2", phase="step2_pw_v22_exec", model=mc.get("model"),
                           max_completion_tokens=mc.get("max_completion_tokens"), attempt=int(n), item_id=cid, stage=self.design["unit"], **kw)


def decode22(role, text):
    """応答の文を、検証と runner の形にする。戻り値: (応答, 誤り)。本人役は JSON、解釈器・FH は文のまま。"""
    if role != "P":
        return {"text": text}, None
    try:
        return json.loads(text), None
    except Exception:  # noqa: BLE001
        return None, "invalid_json"


class Transport22(RN19.Transport19):
    """markers・figure_owner は対話ごとに違う（場面が違えば、同じ班が本人にも『他の班』にもなる）ので、dialogue_ctx: fn(対話) → {"markers", "figure_owner"} で受け取る（なければ markers・figure_owner を全ての対話に使う）。
    port: ChatPort22。control: RunControl22（停止の保存。None なら保存しない）。gate: Gate22（None なら承認・台帳の照合なし＝部品の確認だけ）。persons: 本人役の人物。"""

    def __init__(self, ledger, markers, figure_bytes, figure_owner, persons, port, control=None, gate=None, responses_path=None, research_figure_shas=(), original_figure_shas=(), eval_markers=(), final_log=None, prompts=None,
                 budget_rule="A", run_id=None, dialogue_ctx=None, **kw):
        super().__init__(ledger, markers, **kw)
        self.dialogue_ctx = dialogue_ctx
        if not isinstance(port, ChatPort22):
            raise NotConnected22("v22 の送信口は ChatPort22 だけ")
        if budget_rule not in T21.BUDGET_RULES21:
            raise ValueError(budget_rule)
        self.figure_bytes, self.figure_owner, self.persons, self.port, self.control, self.gate = figure_bytes, figure_owner, tuple(persons), port, control, gate
        self.research_figure_shas, self.original_figure_shas, self.eval_markers = tuple(research_figure_shas), tuple(original_figure_shas), tuple(eval_markers)
        self.final_log, self.prompts, self.budget_rule, self.run_id = final_log, prompts, budget_rule, run_id
        self.rp = Path(responses_path) if responses_path else Path(ledger.path).with_name("responses.jsonl")
        self.recover_note = self.recover22()

    # ------------------------------------------------------------------ 記録
    def _w(self, tag, call_id, attempt, role, status, **kw):
        row = dict(tag)
        row.update(kw)
        row.update(call_id=call_id, attempt=attempt, role=role, status=status, run_id=self.run_id)
        self.ledger.add(row)
        return row

    def responses(self):
        if not self.rp.exists():
            return {}
        return {r["attempt_id"]: r for r in (json.loads(x) for x in self.rp.read_text(encoding="utf-8").splitlines() if x.strip())}

    def _attempts(self, call_id=None):
        """試行ごとの状態の表 {(call_id, attempt): {status: 行}}。"""
        out = {}
        for r in self.ledger.rows:
            if (r.get("attempt") or 0) >= 1 and r.get("status") in ("reserved", "send_begin") + CLOSED + OUTCOMES and (call_id is None or r["call_id"] == call_id):
                out.setdefault((r["call_id"], r["attempt"]), {})[r["status"]] = r
        return {k: v for k, v in out.items() if "reserved" in v}

    def n_attempts(self):
        return sum(1 for v in self._attempts().values() if "released_not_sent" not in v)

    def open_reserved_usd(self):
        return round(sum(float(v["reserved"].get("reserved_usd") or 0) for v in self._attempts().values() if not any(s in v for s in CLOSED)), 8)

    def reserved_total_usd(self):
        return round(sum(float(v["reserved"].get("reserved_usd") or 0) for v in self._attempts().values() if "released_not_sent" not in v), 8)

    def known_attempt_ids(self):
        return {f"{c}:{a}" for (c, a), v in self._attempts().items()}

    def _halt(self, reason, detail, tag, call_id):
        if self.control is not None:
            self.control.halt(reason, detail, dialogue=tag.get("dialogue"), method=tag.get("method"), round=tag.get("round"), call_id=call_id)

    def _stop22(self, tag, call_id, a, role, status, why, exc, halt=None, **extra):
        self._w(tag, call_id, a, role, status, why=why, **extra)
        if halt:
            self._halt(halt, why, tag, call_id)
        raise exc

    def _settle(self, tag, call_id, a, role, resp, bound, wc, on_resume=False):
        """使用量から精算する。使用量がなければ予約額を課金不明として留保する。"""
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        aid = f"{call_id}:{a}"
        extra = {"written_on_resume": True} if on_resume else {}
        info = {"prompt_tokens": pt, "completion_tokens": ct, "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                "finish_reason": resp.get("finish_reason"), "response_model": resp.get("model"), "fake_usage": bool(u.get("fake"))}
        if not pt:
            self._w(tag, call_id, a, role, "billing_unknown", held_usd=wc, why="usage_missing", **extra)
            return {"unknown": True}
        cost = round(pt * self.budget["price_in"] + ct * self.budget["price_out"], 10)
        self._w(tag, call_id, a, role, "settled", settled_usd=cost, bound_exceeded=pt > bound, **info, **extra)
        return {"unknown": False, "cost": cost, "bound_exceeded": pt > bound, "info": info, "aid": aid}

    def _gate_sync(self, on_resume=False):
        """試行の記録にあって模擬台帳に行のない精算・留保を書く（二重に書かない）。"""
        if self.gate is None:
            return 0
        have = {r.get("attempt_id") for r in self.gate.rows() if r.get("run_id") == self.run_id}
        n = 0
        extra = {"written_on_resume": True} if on_resume else {}
        for (c, a), v in self._attempts().items():
            aid = f"{c}:{a}"
            if aid in have:
                continue
            if "settled" in v:
                r = v["settled"]
                o = next((s for s in OUTCOMES if s in v), None)
                n += self.gate.row(aid, "ok", r.get("role"), r.get("dialogue"), r.get("method"), cost_usd=r["settled_usd"], prompt_tokens=r.get("prompt_tokens"), completion_tokens=r.get("completion_tokens"), sent=True, billing_unknown=False, outcome=o,
                                   worst_case_usd=v["reserved"].get("reserved_usd"), request_sha256=v["reserved"].get("final_sha"), **extra)
            elif "billing_unknown" in v:
                r = v["billing_unknown"]
                n += self.gate.row(aid, "uncertain_hold", r.get("role"), r.get("dialogue"), r.get("method"), cost_reserved_usd=r.get("held_usd") or 0.0, sent="unknown", billing_unknown=True, why=r.get("why"), worst_case_usd=v["reserved"].get("reserved_usd"),
                                   request_sha256=v["reserved"].get("final_sha"), **extra)
        return n

    def recover22(self):
        """中断からの復元（起動の最初に、どの呼び出しより前に行う）。"""
        note = {"released_not_sent": 0, "settled_from_saved_response": 0, "held_unknown": 0}
        resps = self.responses()
        for (c, a), v in sorted(self._attempts().items()):
            if any(s in v for s in CLOSED):
                continue
            r0 = v["reserved"]
            tag = {k: r0.get(k) for k in ("dialogue", "method", "round", "person")}
            if "send_begin" not in v:
                self._w(tag, c, a, r0["role"], "released_not_sent", why="reserved_but_send_not_begun", written_on_resume=True)
                note["released_not_sent"] += 1
            elif f"{c}:{a}" in resps:
                self._settle(tag, c, a, r0["role"], resps[f"{c}:{a}"]["response"], r0["input_tokens_bound"], r0["reserved_usd"], on_resume=True)
                note["settled_from_saved_response"] += 1
            else:
                self._w(tag, c, a, r0["role"], "billing_unknown", held_usd=r0["reserved_usd"], why="send_begun_without_saved_response", written_on_resume=True)
                note["held_unknown"] += 1
        note["gate_rows_added"] = self._gate_sync(on_resume=True)
        if self.billing_unknown_total() >= self.max_billing_unknown:
            self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", {}, None)
        return note

    # ------------------------------------------------------------------ 送信
    def _crash(self, point, role):
        if self.crash.get("point") == point and self.crash.get("role") in (None, role) and self.n_sent >= self.crash.get("nth", 1):
            os._exit(CRASH_CODES22[point])

    def _outcome(self, tag, base, call_id, a, role, resp, validate):
        """保存済みの生の応答の復号と検証。検証の中の例外は不正な出力にして種類を残す（応答・精算は保存済み）。"""
        text, fin = resp.get("text"), resp.get("finish_reason")
        if not text:
            self._w(tag, call_id, a, role, "no_output", error=f"empty_content:finish_reason={fin}", **base)
            return None
        if fin not in (None, "stop"):
            self._w(tag, call_id, a, role, "invalid_output", error=f"finish_reason:{fin}", response={"text": text}, **base)
            return None
        obj, err = decode22(role, text)
        if err is None and validate is not None:
            try:
                err = validate(obj)
            except Exception as e:  # noqa: BLE001
                err = f"validation_exception:{type(e).__name__}"
        if err:
            self._w(tag, call_id, a, role, "invalid_output", error=str(err)[:200], response=obj if obj is not None else {"text": text}, **base)
            return None
        self._w(tag, call_id, a, role, "ok", response=obj, **base)
        return obj

    def send(self, role, body, responder, meta, self_person=None, validate=None):
        """responder は使わない（応答は送信口から受け取る）。"""
        h = self.control.halted() if self.control is not None else None
        if h:
            raise RN.StopRun(f"run_halted:{h['reason']}")
        tag = {k: meta.get(k) for k in ("dialogue", "method", "round", "person")}
        call_id = RL13.sha({k: meta.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
        ctx = self.dialogue_ctx(tag["dialogue"]) if self.dialogue_ctx is not None else {"markers": self.markers, "figure_owner": self.figure_owner}
        mk, owner_of = ctx["markers"], ctx["figure_owner"]
        fr = SD22.build_request22(role, body, figure_bytes=self.figure_bytes, model_cfg=self.model_cfg, prompts=self.prompts)
        own = next((s for s, p in owner_of.items() if p == self_person), None) if role == "P" else None
        cur = tag["round"] if isinstance(tag["round"], int) else 0
        log = BD.public_log22(self.ledger.rows, tag["dialogue"], tag["method"])
        sc = SD22.scan_final22(fr, mk, self.persons, role, self_person, log, cur, own, self.research_figure_shas, self.original_figure_shas, self.eval_markers)
        price = {"in": self.budget["price_in"], "out": self.budget["price_out"]}
        wc, bound = RN19.worst_case_usd19(fr, price), fr["input_tokens_bound"]
        rec = {"call_id": call_id, "role": role, "final_sha": fr["final_sha"], "log_sha": fr["log_sha"], "system_sha": fr["system_sha"], "text_bytes": fr["text_bytes"], "n_images": fr["n_images"], "images": fr["images"], "input_tokens_bound": bound,
               "max_out": fr["max_out"], "worst_case_usd": wc, "scan": sc, "request_bytes": fr.get("request_bytes"), "run_id": self.run_id, **tag, "call_no": meta.get("call_no")}
        self.final[call_id] = rec
        if self.final_log:
            Path(self.final_log).parent.mkdir(parents=True, exist_ok=True)
            with open(self.final_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        if not sc["ok"]:
            self._stop22(tag, call_id, 0, role, "stopped_before_call", "final_body_boundary", RL13.BoundaryStop(f"{role}: 最終送信予定本文の境界の検査に不合格"), halt="boundary_stop", final_sha=fr["final_sha"],
                         boundary={"marker_hits": len(sc["marker_hits"]), "eval_marker_hits": len(sc["eval_marker_hits"]), "method_words": sc["method_words"], "dev_words": sc["dev_words"], "image_problems": sc["images"]["problems"],
                                   "unexplained": sc["provenance"]["unexplained"]})
        # 鍵名・方式名の検査（v18 と同じ。私的資料の目印は、由来を確認できたものだけを除いて同じ検査に渡す）
        ok_marks = {x["marker"] for x in sc["provenance"]["explained"]}
        marks = {q: [m for m in ms if not (m and hashlib.sha256(m.encode("utf-8")).hexdigest()[:10] in ok_marks and q in self.persons)] for q, ms in mk.items()}
        chk = RN.for_check(body)
        if role == "P":
            ptxt = json.dumps(chk.get("private"), ensure_ascii=False)
            other = [f"{q}:{len(m)}" for q, ms in mk.items() if q != self_person for m in ms if m and m in ptxt]
            b = RL13.check(role, dict(chk, private={"own_private_sha": RL13.sha(chk.get("private"))}), marks, self_person)
            b = dict(b, input_sha=RL13.sha(chk), private_marker_hits=b["private_marker_hits"] + other, ok=b["ok"] and not other)
        else:
            b = RL13.check(role, chk, marks, self_person)
        if not b["ok"]:
            self._stop22(tag, call_id, 0, role, "stopped_before_call", "input_boundary", RL13.BoundaryStop(f"{role}: 境界の検査に不合格"), halt="boundary_stop", input_sha=b["input_sha"],
                         boundary={k: b[k] for k in ("extra_keys", "denied_keys", "private_marker_hits", "method_markers")})
        base = {"input_sha": b["input_sha"], "final_sha": fr["final_sha"], "request_signature": SD21.request_signature21(fr)}
        rk = RL13.reuse_key(dict(meta, condition=f"{meta.get('condition')}|req:{base['request_signature'][:24]}"), b["input_sha"])
        base["reuse_key"] = rk
        ret = lambda st, resp, n: {"status": st, "response": resp, "attempts": n, "call_id": call_id, "reuse_key": rk, "input_sha": b["input_sha"], "final_sha": fr["final_sha"], "input_tokens_bound": bound}  # noqa: E731
        prev = self.ledger.ok_row(call_id)
        if prev is not None:
            if prev.get("reuse_key") == rk:
                self._w(tag, call_id, prev["attempt"], role, "replayed", response=prev.get("response"), **base)
                return ret("replayed", prev.get("response"), 0)
            self._stop22(tag, call_id, 0, role, "reuse_rejected", "saved response was made for another request (same call, different body or conditions)", T21.ApprovalStop21("condition_mismatch:saved_response"), halt="condition_mismatch", **base,
                         saved_reuse_key=prev.get("reuse_key"))
        # 精算済みで結果の記録がない試行（応答の保存の後の中断）を、保存した応答から続ける
        resps = None
        for (c, a), v in sorted(self._attempts(call_id).items()):
            if ("settled" in v or "billing_unknown" in v) and not any(s in v for s in OUTCOMES):
                resps = resps if resps is not None else self.responses()
                if f"{c}:{a}" in resps:
                    obj = self._outcome(tag, base, call_id, a, role, resps[f"{c}:{a}"]["response"], validate)
                    if obj is not None:
                        return ret("ok", obj, a)
        while True:
            atts = self._attempts(call_id)
            if any("billing_unknown" in v and "ok" not in v for v in atts.values()):
                self._stop22(tag, call_id, 0, role, "blocked_billing_unknown", "an attempt of this call is held as billing_unknown (not resent)", RN.StopRun("billing_unknown_pending"), **base)
            used = sum(1 for v in atts.values() if "released_not_sent" not in v)
            if used >= self.max_attempts:
                self._w(tag, call_id, used, role, "technical_failure", **base)
                return ret("technical_failure", None, used)
            a = len(atts) + 1
            self._pre_send(tag, base, call_id, a, role, fr, wc, self_person, body)
            aid = f"{call_id}:{a}"
            self._w(tag, call_id, a, role, "reserved", reserved_usd=wc, input_tokens_bound=bound, **base)
            self.n_sent += 1
            self._crash("after_reserve", role)
            self._w(tag, call_id, a, role, "send_begin", final_sha=fr["final_sha"])
            self._crash("after_send_begin", role)
            try:
                resp = self.port.send(fr["request"])
            except IO.TransportError as e:
                self._transport_error(tag, base, call_id, a, role, wc, e)
            self._crash("after_http_before_save", role)
            self.rp.parent.mkdir(parents=True, exist_ok=True)
            with open(self.rp, "a", encoding="utf-8") as f:
                f.write(json.dumps({"attempt_id": aid, "role": role, **tag, "final_sha": fr["final_sha"], "response": {k: resp.get(k) for k in ("text", "usage", "request_id", "model", "finish_reason")}}, ensure_ascii=False) + "\n")
            self._crash("after_response_saved", role)
            st = self._settle(tag, call_id, a, role, resp, bound, wc)
            self._crash("after_settle_before_ledger", role)
            self._gate_sync()
            self._crash("after_ledger_before_outcome", role)
            obj = self._outcome(tag, base, call_id, a, role, resp, validate)
            self._crash("after_outcome", role)
            if st.get("bound_exceeded"):
                self._halt("bound_exceeded", f"prompt_tokens > {bound}", tag, call_id)
                raise RN.StopRun("bound_exceeded")
            if st["unknown"] and self.billing_unknown_total() >= self.max_billing_unknown:
                self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", tag, call_id)
                if obj is None:
                    raise RN.StopRun("billing_unknown_limit")
            if st["unknown"] and obj is None:                        # 課金不明の試行の応答が使えない時も、送り直さない
                raise RN.StopRun("billing_unknown")
            if obj is not None:
                return ret("ok", obj, a)

    def _transport_error(self, tag, base, call_id, a, role, wc, e):
        if e.kind in NOT_SENT_KINDS:
            self._w(tag, call_id, a, role, "released_not_sent", why=e.kind, **base)
            self._halt("transport_auth_config", e.kind, tag, call_id)
            raise RN.StopRun(f"transport_auth_config:{e.kind}")
        self._w(tag, call_id, a, role, "billing_unknown", held_usd=wc, why=f"transport:{e.kind}", http_status=e.status, **base)
        self._gate_sync()
        if e.kind in AUTH_KINDS:
            self._halt("transport_auth_config", e.kind, tag, call_id)
            raise RN.StopRun(f"transport_auth_config:{e.kind}")
        if self.billing_unknown_total() >= self.max_billing_unknown:
            self._halt("billing_unknown_limit", f"{self.billing_unknown_total()} calls", tag, call_id)
            raise RN.StopRun("billing_unknown_limit")
        raise RN.StopRun("billing_unknown")

    def _pre_send(self, tag, base, call_id, a, role, fr, wc, person, body):
        st = lambda status, why, exc, halt, **kw: self._stop22(tag, call_id, a, role, status, why, exc, halt=halt, **base, **kw)  # noqa: E731
        if self.gate is not None:
            d = self.gate.design
            if tag["dialogue"] not in d["dialogues"]:
                st("approval_stop", ["dialogue is not in the approved execution unit"], T21.ApprovalStop21("approval_stop:dialogue"), "approval_stop")
            mism = request_matches_design22(fr, role, person, tag["dialogue"], d, body.get("private") if role == "P" else None)
            if mism:
                st("approval_stop", [f"request differs from the design: {x}" for x in mism], T21.ApprovalStop21("approval_stop:design_mismatch"), "approval_stop")
            if self.budget.get("cap_usd") is None or abs(float(self.budget["cap_usd"]) - float(d["caps"]["approved_usd"])) > 1e-9 or self.budget_rule != d["budget_rule"]:
                st("approval_stop", ["stop cap or budget rule differs from the approved design"], T21.ApprovalStop21("approval_stop:cap_or_rule"), "approval_stop")
            probs, _ = self.gate.problems(self.known_attempt_ids())
            if probs:
                led = any(("ledger" in p) for p in probs)
                st("approval_stop", probs[:6], T21.ApprovalStop21("ledger_mismatch:ledger_attribution" if led else "approval_stop:approval"), "ledger_mismatch" if led else "approval_stop", n_problems=len(probs))
            if self.n_attempts() >= int(d["caps"]["max_attempts"]):
                st("cap_reached", f"n_attempts={self.n_attempts()}", RN.StopRun("cap_reached"), "cap_reached", by="design")
        if self.cap is not None and self.n_attempts() >= self.cap:
            st("cap_reached", f"n_attempts={self.n_attempts()}", RN.StopRun("cap_reached"), "cap_reached")
        if self.billing_unknown_total() >= self.max_billing_unknown:
            st("blocked_billing_unknown", f"{self.billing_unknown_total()} calls", RN.StopRun("billing_unknown_limit"), "billing_unknown_limit")
        cap = self.budget.get("cap_usd")
        if cap is not None:
            used = self.spent_usd() + self.open_reserved_usd() if self.budget_rule == "A" else self.reserved_total_usd()
            if used + wc > cap + 1e-12:
                st("budget_cap_reached", f"rule {self.budget_rule}", RN.StopRun("budget_cap_reached"), "budget_cap_reached", budget_rule=self.budget_rule, spent_usd=self.spent_usd(), open_reserved_usd=self.open_reserved_usd(),
                   reserved_total_usd=self.reserved_total_usd(), next_worst_case_usd=wc, cap_usd=cap)


CRASH_CODES22 = {"after_reserve": 21, "after_send_begin": 22, "after_http_before_save": 23, "after_response_saved": 24, "after_settle_before_ledger": 25, "after_ledger_before_outcome": 26, "after_outcome": 27}
__all__ = ["TRANSPORT22_VERSION", "Transport22", "ChatPort22", "Gate22", "design22", "approval_problems22", "request_matches_design22", "decode22", "CRASH_CODES22", "REAL_SEND_ENABLED22", "NotConnected22"]
