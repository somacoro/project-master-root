"""I′ 単独の実抽出診断（pw-iprime-diag-v25、開発版・未採用）。v24 の公開発話 5 件を、当時の公開情報だけから I′ の入力に復元し、1 件ずつ送る。本人役・FH は呼ばない。

入力の復元（rebuild25）: runner24 が I′ を呼ぶ時と同じ関数・同じ順で作る。発話者が見ていた有効案・提案ラベル・公開物体・前の巡までの公開履歴だけを入れる。同じ巡の相手の発話・後の配置や反応・FH の未公開の理由・評価側の情報・本人役の私的資料は、引数に入らない。
実行の順（Diag25）: 最初に round0-X。応答・使用量・精算・台帳・形式・下流への入力可能性の照合に合格した後だけ、残る 4 件へ進む。
  打切り・空・形式不正は、送信処理が同じ論理呼び出しの中で 1 回だけ送り直す。正常な空・意味の誤り・取得漏れは結果として保存し、送り直さない
  通信の失敗・429・課金不明は留保して送り直さない。最初の発話なら後続へ進まない。2 件目からは次の発話へ進み、通算 2 件で止まる（送信処理の停止）
"""
import copy
import json
from pathlib import Path

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from . import DIAG25_VERSION
from . import failure25 as FL

METHOD25 = "IDIAG"
TARGETS25 = ("round0-X", "round0-Y", "round1-X", "round3-Y", "round7-X")


def rebuild25(state, uid, E):
    """旧い対話の状態から、その発話の I′ の入力を復元する。戻り値: {"body", "meta", "info"}。state は公開の欄だけを読む。"""
    us = state["utterances"]
    u = next(x for x in us if x["utterance_id"] == uid)
    k, person = u["round"], u["person"]
    seen = state["proposals"][:k]                                       # その巡の発話までに提示された案（1 巡に 1 案）
    valid = [p["proposal_id"] for p in seen if p["valid"]]
    base = valid[-1] if valid else "P000"
    if (u.get("about") or "P000") != base:
        raise ValueError(f"{uid}: 発話の記録の基準案 {u.get('about')} と、復元した有効案 {base} が違う")
    shown = next(p["state"] for p in seen if p["proposal_id"] == base) if valid else E["st0"]
    prior_u = [x for x in us if x["text"] and x["round"] < k]
    ctx, n_trunc = IP15.context15([{"person": x["person"], "text": x["text"], "base_proposal_id": x.get("about") or "P000"} for x in prior_u])
    objs = IP15.objects15(shown, E["scopes"], E["spec"])
    labels = ["P000"] + valid
    pay = IP15.build_user_payload15(u["text"], person, base, E["vocab15"], labels, ctx, objs)
    IP15.check_payload15(pay)
    ids = [x["utterance_id"] for x in prior_u][n_trunc:]
    return {"body": RL13.iprime_input(u["text"], person, base, pay, labels, objs), "round": k, "person": person, "base": base, "labels": labels, "context_ids": ids, "context_truncated": n_trunc, "n_objects": len(objs),
            "excluded_same_round": [x["utterance_id"] for x in us if x["round"] == k and x["utterance_id"] != uid], "excluded_later": [x["utterance_id"] for x in us if x["round"] > k], "history_sha": RL13.sha([(x["person"], x["text"]) for x in prior_u]), "base_state": shown}


class Diag25:
    """5 件の逐次実行と保存。downstream(uid, raw) は、応答を既存の処理（解釈・記録）へ入れられるかの確認（例外は内部例外として止める）。"""

    def __init__(self, run_dir, control, inputs, cond_row, transport, validate, downstream, meta_base, dialogue, targets=TARGETS25, precheck=None):
        self.dir, self.control, self.inputs, self.T, self.validate, self.downstream, self.meta_base, self.dialogue, self.targets = Path(run_dir), control, inputs, transport, validate, downstream, meta_base, dialogue, tuple(targets)
        self.precheck = precheck or (lambda uid: [])
        self.path = self.dir / "states" / f"{dialogue}_{METHOD25}_state.json"
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
            self.state["resumed"] += 1
        else:
            self.state = {"version": DIAG25_VERSION, "dialogue": dialogue, "method": METHOD25, "targets": list(self.targets), "results": {}, "first_check": None, "terminated": None, "resumed": 0, "run_condition22": copy.deepcopy(cond_row),
                          "note": "旧い対話の公開発話の診断用の入力。B が進めた対話ではない"}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        t = self.path.with_suffix(".tmp")
        t.write_text(json.dumps(self.state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        t.replace(self.path)

    def meta(self, uid):
        x = self.inputs[uid]
        return dict(self.meta_base, role="I", dialogue=self.dialogue, method=METHOD25, round=x["round"], person=x["person"], call_no=1, history_sha=x["history_sha"], base_layout_key=x["base"])

    def _call_id(self, uid):
        m = self.meta(uid)
        return RL13.sha({k: m.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})

    def _tag(self, uid):
        return {k: self.meta(uid)[k] for k in ("dialogue", "method", "round", "person")}

    def one(self, uid):
        """1 件。戻り値: 保存した行。通信の失敗・課金不明は held、それ以外の停止は送出する。"""
        x, cid = self.inputs[uid], self._call_id(uid)
        bad = self.precheck(uid)
        if bad:
            self.control.halt("source_mismatch", f"{uid}: " + ", ".join(bad)[:200], dialogue=self.dialogue, method=METHOD25)
            raise RN.StopRun("source_mismatch: " + uid)
        try:
            r = self.T.send("I", x["body"], None, self.meta(uid), validate=self.validate)
        except RN.StopRun as e:
            f = FL.call_failure25(self.T.ledger.rows, cid)
            row = {"utterance_id": uid, "call_id": cid, "status": "stopped", "stop": str(e).split(":")[0][:80], "failure": f, "evidence_class": None}
            self.state["results"][uid] = row
            self.save()
            if str(e).split(":")[0] in ("billing_unknown", "billing_unknown_pending") and not self.control.halted():
                row["status"] = "held"
                self.save()
                return row
            raise
        raw = (r["response"] or {}).get("text")
        parsed, perr = IP15.parse15(raw) if raw is not None else (None, {"kind": "no_response"})
        row = {"utterance_id": uid, "call_id": cid, "status": r["status"], "raw": raw if not perr else None, "error": perr, "evidence_class": FL.evidence_class25(r["status"], parsed, perr), "n_evidence": None if perr else len(parsed.get("evidence") or []), "base": x["base"],
               "final_sha": r.get("final_sha"), "input_sha": r.get("input_sha"), "failure": FL.call_failure25(self.T.ledger.rows, cid) if (perr or r["status"] == "technical_failure") else None, "attempts": FL.attempts25(self.T.ledger.rows, cid)}
        if not perr:
            try:
                row["downstream"] = self.downstream(uid, raw)
            except Exception as e:  # noqa: BLE001  内部例外: 応答は保存済み。止める
                self.state["results"][uid] = dict(row, downstream={"ok": False})
                self.save()
                raise self.T.internal_fault24("downstream", e, self._tag(uid), role="I", call_id=cid) from e
        self.state["results"][uid] = row
        self.save()
        return row

    def first_check(self, uid):
        """最初の発話の確認。応答の意味の良し悪しは見ない。"""
        row, cid = self.state["results"].get(uid) or {}, self._call_id(uid)
        ats = row.get("attempts") or []
        led = {r.get("attempt_id"): r for r in self.T.gate.rows() if r.get("run_id") == self.T.run_id}
        ids = [f"{cid}:{a['attempt']}" for a in ats if a["accounting"] != "released_not_sent"]
        ck = {"f1_structured_response": row.get("status") in ("ok", "replayed") and row.get("evidence_class") in ("evidence", "normal_empty"), "f2_usage_settled": bool(ats) and all(a["accounting"] == "settled" and a["prompt_tokens"] and a["completion_tokens"] is not None for a in ats),
              "f3_ledger_rows": bool(ids) and sorted(ids) == sorted(led) and all(abs((led[i].get("cost_usd") or 0) - (a["settled_usd"] or 0)) < 1e-9 for i, a in zip(ids, ats)), "f4_downstream": bool((row.get("downstream") or {}).get("ok")), "f5_not_halted": self.control.halted() is None}
        return {"utterance_id": uid, "checks": ck, "ok": all(ck.values())}

    def run(self):
        s = self.state
        if s["terminated"]:
            return s
        try:
            for i, uid in enumerate(self.targets):
                if uid not in s["results"] or s["results"][uid]["status"] == "stopped":
                    self.one(uid)
                if i == 0 and not (s["first_check"] or {}).get("ok"):
                    s["first_check"] = self.first_check(uid)
                    self.save()
                    if not s["first_check"]["ok"]:
                        bad = [k for k, v in s["first_check"]["checks"].items() if not v]
                        self.control.halt("first_check_failed", ", ".join(bad), dialogue=self.dialogue, method=METHOD25)
                        s["terminated"] = {"reason": "first_check_failed", "detail": bad, "failure_kind": ((s["results"][uid] or {}).get("failure") or {}).get("kind"), "utterance_id": uid}
                        self.save()
                        return s
            s["terminated"] = {"reason": "completed", "n_results": len(s["results"])}
        except (RN.StopRun, RL13.BoundaryStop) as e:
            h = self.control.halted() or {}
            why = h.get("reason") or str(e).split(":")[0]
            s["terminated"] = {"reason": why, "detail": str(e)[:200]}
        self.save()
        return s
