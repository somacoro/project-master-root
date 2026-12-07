"""ステップ2 v2.1（2026-12-07）: 段階A（少数の実 LLM 接続）前の修正の無料確認と、実 LLM 用ランナーの偽通信での通し。

使い方（API 通信なし。PLAZA_API_DISABLED=1 で実行する。実 API の分岐は承認記録が無いと始まらない）:
  python analysis/spatial_step2_pub21.py plan         # 確認計画・段階Aの対象（A1 の 36 発話の I 入力と gold、A2 の4対話）を実行前に保存
  python analysis/spatial_step2_pub21.py checks       # 旧確認 A〜D の再実行（A はディスク往復・全比較物の保存に強化、D10 は v2.1 版）
  python analysis/spatial_step2_pub21.py stagea-fake  # 実 LLM 用ランナーを偽の送信口で通す（A1・A2・故障の注入・上限停止と再開・再実行・交換・識別値）
  python analysis/spatial_step2_pub21.py estimate     # 実際の送信形から段階Aを再見積り（承認案の材料。API は実行しない）
  python analysis/spatial_step2_pub21.py stagea-real --approval PATH   # 実 API の分岐。承認記録・実行許可が無いと NotApproved で止まる
出力先: doc/research/spatial_consensus/step2_v2/v2_1/。v2.0 の結果（step2_v2/ 直下の runs・checks 等）は変更しない。
v2.0 のランナー（spatial_step2_pub.py）は変更せず、補助関数を import して使う。
"""
import argparse
import copy
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import spatial_step2_pub as R  # noqa: E402  v2.0 ランナー（変更しない）
import spatial_step2_pub_cases as CASES  # noqa: E402
from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import (build_public_context, canon, digest, make_utterance_event,  # noqa: E402
                                                  publicize_p_output, sanitize_public_op, scan_for, system_event)
from plaza_backend.consensus_pub.evaluate_pub import DEFAULT_POLICY, evaluate_session  # noqa: E402
from plaza_backend.consensus_pub.roles import (INTERPRETER_ONLY_OPS, LLMGenerator, LLMInterpreter, LLMPersona,  # noqa: E402
                                               LLMRoleAdapter, NumericGenerator, ReplayPersona, RuleInterpreter, ScriptedPersona,
                                               _validate_interpreter_ops, check_role_input, validate_g_llm_output,
                                               validate_i_llm_output, validate_p_llm_output)
from plaza_backend.consensus_pub.session_pub import PublicSession, notice_for  # noqa: E402
from plaza_backend.config import load_config  # noqa: E402

OUT = R.OUT / "v2_1"
PLAN_PATH = OUT / "protocol" / "checks_plan_v2_1.json"
TARGETS_PATH = OUT / "protocol" / "stage_a_targets_v1.json"
A2_CASES = ("d3_partial", "d4_hard_withdraw")
CONDITIONS = ("FH", "RG")
ACT_CAP = 3
MODEL_CFG = {"model": "gpt-6.2-sol", "max_completion_tokens": 1000, "reasoning_effort": "low"}
jdump, sha = R.jdump, R.sha


# ------------------------------------------------------------------ 実行時の記録（ソース本文・依存・設定・入力・環境）
def untracked_source_files():
    """git で追跡していない（＝ git から復元できない）ため、実行ごとに本文を複製するファイル。"""
    fs = sorted((BACK / "plaza_backend" / "consensus_pub").glob("*.py")) + sorted((BACK / "plaza_backend" / "consensus").glob("*.py"))
    fs += [HERE / n for n in ("spatial_step2_pub21.py", "spatial_step2_pub.py", "spatial_step2_pub_cases.py", "spatial_step2.py",
                              "spatial_step2_cases.py")]
    fs += [BACK / "tests" / n for n in ("test_spatial_step2_pub21.py", "test_spatial_step2_pub.py")]
    return fs


def tracked_dependency_files():
    fs = sorted((BACK / "plaza_backend" / "spatial").glob("*.py"))
    fs += [BACK / "plaza_backend" / n for n in ("scene.py", "geometry.py", "llm_client.py", "config.py")]
    fs += [BACK / "config" / "catalog.json", BACK / "config" / "default_config.json"]
    return fs


def sh(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout


def record_run(base, cmd, extra=None, tag=""):
    """ソース本文の複製（source{tag}/）・追跡済み依存のハッシュと HEAD との差の有無・パッケージ一覧・環境・版・設定を保存する。
    tag: 再開のときは別名（_resume_時刻）にして、最初の実行の記録を上書きしない。"""
    src = base / f"source{tag}"
    man = {}
    for p in untracked_source_files():
        rel = p.relative_to(BACK)
        dst = src / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        man[str(rel)] = sha(dst)
    tracked = {}
    for p in tracked_dependency_files():
        rel = str(p.relative_to(ROOT))
        tracked[rel] = {"sha256": sha(p), "differs_from_HEAD": bool(sh("git", "diff", "--name-only", "HEAD", "--", rel).strip())}
    import PIL
    env = {"python": sys.version.split()[0], "numpy": np.__version__, "pillow": PIL.__version__, "platform": platform.platform(),
           "executable": sys.executable, "pip_freeze": sh(sys.executable, "-m", "pip", "list", "--format=freeze").splitlines(),
           "versions": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")}, "generator_params_v1": R.V1GEN.PARAMS,
           "command": cmd, "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED"), "git_head": sh("git", "rev-parse", "HEAD").strip(),
           "source_copied": {"dir": f"source{tag}/ (python-backend からの相対パス)", "sha256": man},
           "tracked_dependencies": tracked, "prompts_sha256": {k: IO.sha256_text(v) for k, v in PR.PROMPTS.items()},
           "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "api_calls_real": 0}
    env.update(extra or {})
    jdump(env, base / f"env{tag}.json")
    return env


# ------------------------------------------------------------------ P の私的根拠（LLM へ渡す形）
def compact_relations(rs):
    out = []
    for r in rs["relations"]:
        q = {k: {"value": round(float(v["value"]), 2), "label": (v.get("coarse") or {}).get("label")} for k, v in r["quantities"].items()}
        item = {"type": r["type"], "subject": r.get("subject"), "quantities": q}
        for k in ("reference", "members", "ends"):
            if r.get(k) is not None:
                v = r[k]
                item[k] = v.get("id") if isinstance(v, dict) else [x.get("id") if isinstance(x, dict) else x for x in v]
        out.append(item)
    return out


def llm_private_view(case, p, img, grounds):
    """LLM の利用者役へ渡す私的ビュー。ideal_json（段階Aの接続診断）／image_extracted（主比較の推奨案、未採用）。
    画像そのものを渡す形は実装しない（採用されたら画像入力の費用を別に見積もる）。理想図のファイル名・件数は渡さない。"""
    desc = case["private"][p]["conditions"]["desc"]
    if grounds == "ideal_json":
        return {"grounds_kind": "ideal_json", "ideal_layout": copy.deepcopy(case["private"][p]["ideal"]), "conditions_desc": desc}
    if grounds == "image_extracted":
        return {"grounds_kind": "image_extracted", "ideal_layout_from_image": copy.deepcopy(img["image_layout"]),
                "ideal_relations_from_image": compact_relations(img["relations"]), "conditions_desc": desc}
    raise ValueError(grounds)


# ------------------------------------------------------------------ 偽の応答（送信形を受け取り、規則・台本で答える。通信しない）
def decode_input(request):
    return json.loads(request["messages"][1]["content"])


def rule_ops_to_llm(out):
    """規則の解釈結果 → I の LLM 出力契約（i-llm-out-v1）。偽の I 応答に使う（LLM の性能ではない）。"""
    ops = []
    for op in out.get("ops") or []:
        if op["op"] in INTERPRETER_ONLY_OPS:
            continue
        ops.append({k: v for k, v in op.items() if k not in ("actor", "event_id", "utterance_id", "text", "parse_rule")})
    st = out.get("status")
    if st == "clarification":
        q = (out.get("clarification") or {}).get("question") if isinstance(out.get("clarification"), dict) else None
        q = q or next((o["payload"].get("question") for o in out["ops"] if o["op"] == "record_clarification"), None) or "どれですか？"
        return {"status": "clarification", "ops": [], "clarification": q, "unsupported": None}
    if st == "unsupported":
        m = next((o["payload"].get("meaning") for o in out["ops"] if o["op"] == "record_unsupported"), None) or "未対応の意味"
        return {"status": "unsupported", "ops": [], "clarification": None, "unsupported": m}
    if not ops:
        return {"status": "no_op", "ops": [], "clarification": None, "unsupported": None}
    return {"status": "ok", "ops": ops, "clarification": None, "unsupported": None}


def fake_i_responder(scene_public):
    def r(request, n):
        inp = decode_input(request)
        inp["scene_public"] = copy.deepcopy(scene_public)      # 送信形は描画用の規約を省くため、公開の場面全体で規則を動かす
        return json.dumps(rule_ops_to_llm(RuleInterpreter().interpret(inp)), ensure_ascii=False)
    return r


def fake_p_responder(case, person):
    sp = ScriptedPersona(person, case["private"][person], select_fn=CASES.select_fn, with_ops=False, resp_words=CASES.RESP_WORDS)

    def r(request, n):
        inp = decode_input(request)
        out = sp.respond(inp)
        cur = inp["public"].get("current_proposal") or {}
        pid = cur.get("proposal_id")
        # P の出力契約（round のときは現在の案への反応を reaction に入れる）に合わせる: 台本の発話に反応が無ければ、
        # 最初の act に「これでいい」等の語から反応を、それ以外は request_change を付ける（配置の無い案には付けない）。
        if (inp["public"].get("phase") == "round" and cur.get("has_layout") and out["acts"]
                and not any(a.get("reaction") for a in out["acts"])):
            out["acts"][0]["reaction"] = CASES.RESP_WORDS.get(out["acts"][0].get("text"), "request_change")
        for a in out["acts"]:
            if a.get("reaction") and pid:
                a["proposal_id"] = pid
        return json.dumps(out, ensure_ascii=False)
    return r


def fake_fh_responder(scene_public):
    """全履歴 LLM の代わり: 公開履歴を順に（発話・明示の反応・過去の案の発行の位置も含めて）規則と数値生成器で再生し、
    次の案を作る（偽。FH の性能ではない。過去の案は同じ決定的な生成で作り直すため、技術失敗で終わった案があるとずれる）。"""
    def r(request, n):
        inp = decode_input(request)
        s = PublicSession(scene_public, RuleInterpreter(), NumericGenerator(), max_rounds=99)
        issued = 0
        for h in inp["public_history"]:
            if h.get("proposal_issued"):
                if issued:
                    s.handle(system_event("close_round", f"fh-close-{issued}"))
                s.handle(system_event("propose", f"fh-{h['event_id']}"))
                issued += 1
            elif h.get("speaker") and (h.get("text") or h.get("reaction_choice")):
                ev = make_utterance_event(h["speaker"], h["event_id"], s.ctx, text=h.get("text"), selected=h.get("selected"),
                                          reaction_choice=h.get("reaction_choice"), reaction_to=h.get("reaction_to"))
                if ev is not None:
                    s.handle(ev)
        if issued:
            s.handle(system_event("close_round", f"fh-close-{issued}"))
        s.handle(system_event("propose", "fh-p"))
        c = s.current
        if c["status"] == "proposed":
            return json.dumps({"status": "proposed", "layout": [{k: o[k] for k in ("id", "x", "z", "yaw_deg")} for o in c["layout"]],
                               "reason": None}, ensure_ascii=False)
        return json.dumps({"status": "no_agreement", "layout": None, "reason": notice_for(c)[0]}, ensure_ascii=False)
    return r


class PlanTransport(IO.FakeChatTransport):
    """故障の注入つきの偽の送信口。faults: {送信番号: 種類}。種類: timeout / http_5xx / json / schema / usage_none /
    over_cap（P の act を5つに増やす）/ mixed_ops・missing_ref・out_of_range_change・accept_no_layout（I の不正・状態適用失敗）。"""
    name = "fake-chat-plan"

    def __init__(self, responder, faults=None, role=None):
        super().__init__(responder)
        self.faults, self.role, self.injected = dict(faults or {}), role, []

    def send(self, request):
        n = len(self.sent) + 1
        f = self.faults.get(n)
        if f:
            self.injected.append({"send_no": n, "fault": f})
        if f == "timeout":
            self.sent.append(copy.deepcopy(request))
            raise IO.TransportError("timeout", "injected timeout", billing_unknown=True)
        if f == "http_5xx":
            self.sent.append(copy.deepcopy(request))
            raise IO.TransportError("http_5xx", "injected 503", billing_unknown=True, status=503)
        if f == "json":
            self.sent.append(copy.deepcopy(request))
            return {"text": "{not json", "usage": {"prompt_tokens": IO.estimate_input_tokens(request), "completion_tokens": 5, "fake": True},
                    "request_id": f"fake-{n}"}
        resp = super().send(request)
        if f == "usage_none":
            resp["usage"] = None
        elif f == "schema":
            resp["text"] = json.dumps({"unexpected": True})
        elif f == "over_cap":
            o = json.loads(resp["text"])
            o["acts"] = (o["acts"] or [{"text": "えっと"}]) + [{"text": f"追加の発言{k}"} for k in range(4)]
            resp["text"] = json.dumps(o, ensure_ascii=False)
        elif f in ("mixed_ops", "missing_ref", "out_of_range_change", "accept_no_layout"):
            o = json.loads(resp["text"])
            inp = decode_input(request)
            pid = (inp.get("current_proposal") or {}).get("proposal_id")
            bad = {"mixed_ops": {"op": "add_wish", "payload": {"components": []}},
                   "missing_ref": {"op": "add_wish", "payload": {"components": [{"rel": {"type": "distance", "subject": {"kind": "object", "id": "bench#1"}},
                                                                                  "bands": {"distance_m": {"hi": 2, "unit": "m", "source": "stated"}}}]}},
                   "out_of_range_change": {"op": "change_wish", "wish_id": f"{inp['event']['speaker']}:w001",
                                           "payload": {"changes": {"bands": {"7": {"distance_m": {"hi": 2, "unit": "m", "source": "stated"}}}}}},
                   "accept_no_layout": {"op": "reaction", "payload": {"response": "accept", "proposal_id": pid}}}[f]
            good = o.get("ops") or [{"op": "add_wish", "payload": {"components": [{"rel": {"type": "orientation",
                                                                                           "subject": {"kind": "object", "id": "bench#1"}},
                                                                                   "bands": {"yaw_deg": {"center": 0, "halfwidth": 22.5, "period": 360,
                                                                                                         "unit": "deg", "source": "word_sector"}}}]}}]
            resp["text"] = json.dumps({"status": "ok", "ops": [op for op in good if op.get("op") != "reaction"] + [bad],
                                       "clarification": None, "unsupported": None}, ensure_ascii=False)
        return resp


# ------------------------------------------------------------------ 1つの対話（実 LLM 用と同じ経路。送信口だけ差し替える）
def adapter(role, transport, call_log, budget, meta):
    v = {"P": validate_p_llm_output, "I": validate_i_llm_output, "G_full_history": validate_g_llm_output}[role]
    return LLMRoleAdapter(role, transport, PR.PROMPTS[role], MODEL_CFG, v, call_log=call_log, budget=budget, meta=meta)


def planned_calls(case, cond, rounds_done=0, p_turns_done=0):
    """1対話の予定の上限（P は入力1回＋ラウンドごと1回、I は P の act ごと（≤3）、FH の G はラウンドごと1回）。"""
    n_p = len(case["public"]["persons"])
    R_ = case["public"]["max_rounds"]
    p = n_p * (1 + R_)
    return {"P": p, "I": p * ACT_CAP if cond == "RG" else 0, "G_full_history": R_ if cond == "FH" else 0}


def run_dialogue21(case, cond, p_impl, p_views, interp, gen, meta, adapters=(), act_cap=ACT_CAP, gen_params=None):
    """戻り値 (session, full)。full は利用者役・評価者側の記録（P の入力・生出力・監査・手番の状態、上限での停止と未実行）。"""
    scene_public = R.build_scene_public(case)
    sess = PublicSession(scene_public, interp, gen, max_rounds=case["public"]["max_rounds"], gen_params=gen_params)
    full = {"p_turns": [], "store_digest_after_event": [], "stopped": None, "not_run": []}
    persons = list(case["public"]["persons"])

    def set_meta(turn, person=None):
        for ad in adapters:
            ad.meta = dict(meta, turn=turn, person=person)

    def handle(ev):
        sess.handle(ev)
        full["store_digest_after_event"].append({"event_id": ev.event_id, "store": digest(sess.store.snapshot())})

    def p_turn(p, tag):
        set_meta(tag, p)
        view = sess.public_view_for_persons()
        p_input = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": p, "private": p_views[p],
                   "public": dict(view, phase="input" if tag == "in" else "round")}
        check_role_input("P", p_input)
        raw = p_impl[p].respond(p_input)
        status = getattr(p_impl[p], "last_status", None) or ("acts" if (raw or {}).get("acts") else "no_utterance")
        n = len(raw["acts"]) if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else 0
        events, audit = publicize_p_output(raw, p, [f"{p}-{tag}-{k + 1}" for k in range(n)], sess.ctx, act_cap=act_cap)
        has_reaction = any("reaction_choice" in e.to_json() for e in events)
        cause = ("technical_failure" if status == "technical_failure" else "no_utterance" if n == 0 else
                 "dropped_over_cap" if audit["dropped_reactions"] and not has_reaction else
                 None if has_reaction else "utterance_without_explicit_reaction")
        full["p_turns"].append({"person": p, "tag": tag, "round": 0 if tag == "in" else int(tag[1:]), "p_input": p_input,
                                "p_input_sha256": IO.sha256_text(canon(p_input)), "raw": raw, "status": status, "cause": cause,
                                "audit": audit, "event_ids": [e.event_id for e in events], "call": getattr(p_impl[p], "last_call", None)})
        for ev in events:
            handle(ev)

    try:
        for p in persons:
            p_turn(p, "in")
        handle(system_event("note", "S-in-end", "input_phase_end"))
        while sess.status == "open":
            set_meta(f"r{sess.round_no + 1}-propose")
            handle(system_event("propose", f"S-r{sess.round_no + 1}-propose"))
            if sess.status != "open":
                break
            r = sess.round_no
            for p in persons:
                p_turn(p, f"r{r}")
            handle(system_event("close_round", f"S-r{r}-close"))
    except IO.BudgetStop as e:
        done_p = len(full["p_turns"])
        plan = planned_calls(case, cond)
        full["stopped"] = {"reason": e.reason, "detail": e.detail, "round": sess.round_no, "p_turns_done": done_p}
        full["not_run"].append({"kind": "dialogue_remainder", "case_id": case["case_id"], "condition": cond,
                                "p_calls_not_run_upper": plan["P"] - done_p, "rounds_not_completed": case["public"]["max_rounds"] - len(sess.rounds),
                                "note": "stopped by the budget guard before sending; the remainder is recorded as not_run, not as a result"})
    return sess, full


def support_files(sess, d):
    """支援側の保存（ディスク）と、ディスクから読み込んだ復元の一致。"""
    d.mkdir(parents=True, exist_ok=True)
    snap = sess.snapshot()
    jdump(snap, d / "support_record.json")
    for role in ("I", "G", "G_full_history"):
        rows = [io for io in sess.role_io if io["role"] == role]
        if rows:
            (d / f"role_io_{role}.jsonl").write_text("\n".join(canon(r) for r in rows) + "\n", encoding="utf-8")
    jdump(sess.receipt_audit(), d / "receipt_audit.json")
    loaded = json.loads((d / "support_record.json").read_text(encoding="utf-8"))
    restored = PublicSession.restore(loaded, sess.interp, sess.gen)
    return {"disk_round_trip_equal": canon(restored.snapshot()) == canon(snap), "snapshot_sha256": digest(snap)}


def support_artifacts21(sess, full, disk_dir):
    """支援側の比較対象（v2.1）。保存→ディスク→読込→復元を実際に行う。基準配置・設定と、内部探索候補（全初期値の要約ハッシュ）を分ける。"""
    rt = support_files(sess, disk_dir)
    g_io = [io for io in sess.role_io if io["role"] in ("G", "G_full_history")]
    return {"i_inputs": [io["input"] for io in sess.role_io if io["role"] == "I"],
            "g_inputs": [io["input"] for io in g_io],
            "role_outputs": [io["output"] for io in sess.role_io],
            "store_after_each_event": [x["store"] for x in full["store_digest_after_event"]],
            "public_history": sess.public_history(), "receipt_audit": sess.receipt_audit(),
            "p_visible_views": (full["p_visible_views"] if "p_visible_views" in full else [t["p_input"]["public"] for t in full["p_turns"]]),
            "proposals": [{k: p.get(k) for k in ("proposal_id", "status", "layout", "per_person", "ask", "reason_claimed")} for p in sess.proposals],
            "compared_base_and_settings": [{"base_layout": io["input"].get("base_layout"), "params": io["input"].get("params")} for io in g_io],
            "internal_search_candidates": [{k: (io["output"].get("search_state") or {}).get(k)
                                            for k in ("seed", "starts", "iters", "best_start", "n_candidates", "candidates_sha256",
                                                      "n_geometry_ok", "n_geometry_and_hard_ok", "terms")} for io in g_io],
            "snapshot_on_disk_sha256": rt["snapshot_sha256"], "disk_round_trip_equal": rt["disk_round_trip_equal"]}


def compare21(a, b):
    out = {}
    for k in a:
        if k == "disk_round_trip_equal":
            continue
        out[k] = {"equal": canon(a[k]) == canon(b[k]), "digest_a": digest(a[k])[:16], "digest_b": digest(b[k])[:16]}
    return out


# ------------------------------------------------------------------ 実行前の計画と段階Aの対象
def a1_targets():
    """A1 の対象: 開発例5の規則モードの閉ループで I が受け取った入力（36件）と、台本の gold 操作。"""
    items = []
    for case in CASES.cases():
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            sp, imgs, pv = R.prepare_case(case, Path(td))
            sess, full = R.run_dialogue(case, "rules", R.make_personas(case, "rules"), pv)
        gold = {}
        for call in full["p_calls"]:
            for k, act in enumerate(call["raw"].get("acts") or []):
                gold[f"{call['person']}-{call['tag']}-{k + 1}"] = act.get("ops")
        for io in sess.role_io:
            if io["role"] != "I":
                continue
            eid = io["event_id"]
            items.append({"item_id": f"{case['case_id']}/{eid}", "case_id": case["case_id"], "event_id": eid,
                          "speaker": io["input"]["event"]["speaker"], "text": io["input"]["event"].get("text"),
                          "i_input": io["input"], "gold_ops_raw": gold.get(eid)})
    return items


def canon_ops(ops, speaker, eid, ctx):
    out = []
    for op in ops or []:
        if op.get("op") in INTERPRETER_ONLY_OPS:
            out.append(R.S2V1.canon_op({"op": op["op"]}))
            continue
        c, _ = sanitize_public_op(op, speaker, eid, ctx)
        if c is not None:
            out.append(R.S2V1.canon_op(c))
    return sorted(out, key=canon)


def plan_doc():
    return {
        "plan_id": "s2v21-checks-v1", "created_for": "2026-12-07 段階A前の修正（IMP-02〜05・RES-04/06/07/08 の小修正）",
        "versions": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")},
        "checks": [
            {"id": "REG", "what": "回帰: tests.test_spatial_step2_pub・test_spatial_step2_pub21・test_spatial_step2・test_spatial_step1（python-backend/test.py は使わない）",
             "pass": "全テスト OK（v2.0 の LLM 接続口2件は新契約に合わせて更新済み、更新理由を記録）"},
            {"id": "RUN", "what": "v2.0 と同じ開発例5×{規則, 構造化診断}の閉ループを v2.1 で再実行し、終了状態・案の状態・分類の列を v2.0 の保存結果と照合",
             "pass": "記述（意図した変更以外の差が無いこと。差があれば理由を記録）"},
            {"id": "A21", "what": "私的情報の交換（10組）。v2.0 の A に加え、保存→ディスク→読込→復元を実際に行い、全比較物（I・G 入力、出力、各イベント後の状態、公開履歴、受付監査、P に見えた公開の状況、案、基準配置・設定、内部探索候補の要約ハッシュ、ディスクの保存記録）を組ごとに保存",
             "pass": "全組で比較物が一致、E の評価に差、私的入力に差、ディスク往復が一致"},
            {"id": "B", "what": "識別値（v2.0 の B を v2.1 で再実行）", "pass": "支援側 0・P／E 側に出現"},
            {"id": "B2", "what": "生の辞書", "pass": "not_public_event、識別値 0"},
            {"id": "C", "what": "公開の正の対照（v2.0 の C を再実行）", "pass": "v2.0 と同じ条件"},
            {"id": "D", "what": "D1〜D9 は v2.0 の項目を再実行。D10 は v2.1 版（新しい出力契約・送信形・試行予算）に置き換え",
             "pass": "各項目の期待どおり"},
            {"id": "SA-FAKE", "what": "実 LLM 用ランナー（stagea-fake）を偽の送信口で通す: A1 の36件、A2 の4対話、故障の注入（通信・JSON・スキーマ・"
                                     "不正／混在の I 操作・必須参照の欠落・範囲外の変更番号・状態適用の失敗・P の act 上限超過・usage 無し）、"
                                     "上限での停止・未実行の記録・再開（上限を増やせない）、通信失敗で終わった対話の1回の再実行、"
                                     "LLM 経路での私的情報の交換・識別値・公開の正の対照、P の私的根拠2形式の入力長",
             "pass": "各場面の期待どおり（results.json に場面ごとの判定と分母）。偽の応答は規則・台本で、LLM の性能・利用者役の忠実度ではない"}],
        "stage_a_targets": str(TARGETS_PATH.relative_to(ROOT)),
        "not_covered": ["実 LLM の応答・実トークン・実送信（API 未承認）", "利用者役の自然さ・忠実度の妥当性", "Unity・UI 経由", "3人以上・可動4台以上"],
    }


def cmd_plan(args):
    if PLAN_PATH.exists() and not args.force:
        print(json.dumps({"exists": str(PLAN_PATH.relative_to(ROOT)), "sha256": sha(PLAN_PATH)}, ensure_ascii=False))
        return
    doc = plan_doc()
    doc["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    jdump(doc, PLAN_PATH)
    items = a1_targets()
    targets = {"version": "stage-a-targets-v1", "created_at": doc["created_at"],
               "A1": {"what": "I 単独の接続診断（開発発話）。各発話の I 入力を固定し、gold は台本の構造化操作（開発用、人手確認ではない）",
                      "n_items": len(items), "items": items},
               "A2": {"what": "閉ループの接続診断（開発例）", "cases": list(A2_CASES), "conditions": list(CONDITIONS), "repeats": 1,
                      "p_grounds": "ideal_json（接続診断に限定）", "act_cap": ACT_CAP, "max_attempts_per_call": 2,
                      "dialogue_rerun": "通信系の技術失敗で対話が終わったときだけ1回（元の記録も保存し両方報告。試行・費用は同じ上限で数える）"},
               "not_for": "未見の主比較（段階B）ではない。A で直した例は開発へ残す"}
    jdump(targets, TARGETS_PATH)
    files = {str(p.relative_to(ROOT)): sha(p) for p in untracked_source_files() + tracked_dependency_files()}
    rec = {"plan": str(PLAN_PATH.relative_to(ROOT)), "plan_sha256": sha(PLAN_PATH), "targets": str(TARGETS_PATH.relative_to(ROOT)),
           "targets_sha256": sha(TARGETS_PATH), "frozen_before_first_run": True, "code_sha256_at_plan": files, "at": doc["created_at"],
           "note": "確認項目・段階Aの対象を、v2.1 の確認・偽通信の最初の実行前に保存した。以後の変更は追補として別に記録する"}
    jdump(rec, OUT / "protocol" / "checks_plan_v2_1_freeze.json")
    print(json.dumps({"plan_sha256": rec["plan_sha256"], "targets_sha256": rec["targets_sha256"], "A1_items": len(items)}, ensure_ascii=False))


# ------------------------------------------------------------------ checks（旧確認の再実行・A の強化・D10 の v2.1 版）
def check_A21(case, mode, work):
    d = work / "A" / case["case_id"] / mode
    sp, imgs, pv = R.prepare_case(case, d / "user_role_and_evaluator_only")
    s0, f0 = R.run_dialogue(case, mode, R.make_personas(case, mode), pv)
    sw = CASES.private_swapped(case)
    _, imgs_sw, pv_sw = R.prepare_case(sw, d / "user_role_and_evaluator_only", "_swapped")
    s1, f1 = run_dialogue_replay(case, mode, f0, pv)
    s2, f2 = run_dialogue_replay(sw, mode, f0, pv_sw)
    a1 = support_artifacts21(s1, f1, d / "support_original")
    a2 = support_artifacts21(s2, f2, d / "support_swapped")
    c12 = compare21(a1, a2)
    priv = lambda c: {p: {"ideal": c["private"][p]["ideal"], "conditions": c["private"][p]["conditions"]} for p in c["public"]["persons"]}
    e1 = evaluate_session(s1.snapshot(), priv(case), None, {p: imgs[p]["image_layout"] for p in imgs})
    e2 = evaluate_session(s2.snapshot(), priv(sw), None, {p: imgs_sw[p]["image_layout"] for p in imgs_sw})
    jdump({"original": a1, "swapped": a2, "comparison": c12}, d / "comparison_full.json")       # 全比較物（組ごと）
    jdump({"original": e1, "swapped": e2}, d / "evaluator_only" / "evaluations.json")
    jdump({"original": pv, "swapped": pv_sw}, d / "user_role_and_evaluator_only" / "private_views.json")
    ediff = R._leaf_diffs(e1, e2)
    return {"case_id": case["case_id"], "mode": mode, "all_support_equal": all(v["equal"] for v in c12.values()),
            "detail": {k: v["equal"] for k, v in c12.items()}, "disk_round_trip_equal": [a1["disk_round_trip_equal"], a2["disk_round_trip_equal"]],
            "E_differs": len(ediff) > 0, "private_inputs_differ": len(R._leaf_diffs(pv, pv_sw)) > 0,
            "n_compared_keys": len(c12), "saved": str((d / "comparison_full.json").relative_to(ROOT))}


class _ViewRecorder:
    """v2.0 ランナーの対話で、P に渡った公開の状況（public 部分）を記録する包み。応答は元の利用者役のまま。"""
    def __init__(self, inner, sink):
        self.inner, self.sink = inner, sink

    def respond(self, p_input):
        self.sink.append(copy.deepcopy(p_input["public"]))
        return self.inner.respond(p_input)


def run_dialogue_replay(case, mode, f0, pv):
    views = []
    personas = {p: _ViewRecorder(x, views) for p, x in R.replay_personas(f0, case).items()}
    sess, full = R.run_dialogue(case, mode, personas, pv)
    full["p_visible_views"] = views
    return sess, full


def check_D10_v21(work):
    """D10 の v2.1 版: 偽の送信口で I・FH・P を新しい契約（i-llm-out-v1、送信形、試行予算）で通す。"""
    case = CASES.cases()[0]
    sp = R.build_scene_public(case)
    token = "ZQXLLMCANARY21"
    res = {}
    log = IO.CallLog(work / "D10" / "support" / "calls.jsonl", work / "D10" / "user_role_and_evaluator_only" / "calls.jsonl")
    ok_out = {"status": "ok", "ops": [{"op": "add_wish", "payload": {"components": [
        {"rel": {"type": "distance", "subject": {"kind": "object", "id": "bench#1"}, "reference": {"kind": "object", "id": "T1"}},
         "bands": {"distance_m": {"lo": 2.0, "hi": 3.0, "unit": "m", "source": "stated"}}}]}}], "clarification": None, "unsupported": None}
    t = PlanTransport(lambda req, n: json.dumps(ok_out))
    s = PublicSession(sp, LLMInterpreter(adapter("I", t, log, None, {"check": "D10"})), NumericGenerator(), max_rounds=2)
    evs, _ = publicize_p_output({"acts": [{"text": "ベンチ1は木1から2〜3mがいい"}], "private_note": token}, "A", ["A-in-1"], s.ctx)
    s.handle(evs[0])
    res["I_fake_ok"] = {"wishes": sorted(s.store.wishes), "sent": len(t.sent), "token_in_requests": canon(t.sent).count(token),
                        "input_keys": sorted(decode_input(t.sent[0]))}
    t2 = PlanTransport(lambda req, n: "not json")
    s2 = PublicSession(sp, LLMInterpreter(adapter("I", t2, log, None, {"check": "D10"})), NumericGenerator(), max_rounds=2)
    s2.handle(make_utterance_event("A", "A-in-1", s2.ctx, text="ベンチ1は木1から2〜3mがいい"))
    res["I_invalid_json"] = {"outcome": s2.events[-1]["interpretation"]["outcome"], "failure_kind": s2.events[-1]["interpretation"].get("failure_kind"),
                             "sent": len(t2.sent), "wishes": len(s2.store.wishes)}
    s3 = PublicSession(sp, LLMInterpreter(adapter("I", IO.NoNetworkTransport(), log, None, {"check": "D10"})), NumericGenerator(), max_rounds=2)
    s3.handle(make_utterance_event("A", "A-in-1", s3.ctx, text="ベンチ1は木1から2〜3mがいい"))
    res["I_no_network"] = {"outcome": s3.events[-1]["interpretation"]["outcome"], "wishes": len(s3.store.wishes)}
    over = {"status": "proposed", "layout": [{"id": "bench#1", "x": 10, "z": 5, "yaw_deg": 0}, {"id": "bench#2", "x": 10, "z": 5, "yaw_deg": 0}]}
    tg = PlanTransport(lambda req, n: json.dumps(over))
    sg = PublicSession(sp, None, LLMGenerator(adapter("G_full_history", tg, log, None, {"check": "D10"})), max_rounds=2)
    sg.handle(make_utterance_event("A", "A-in-1", sg.ctx, text="ベンチ1は木1から2〜3mがいい"))
    sg.handle(system_event("propose", "p"))
    res["FH_overlap"] = {"status": sg.current["status"], "notice": notice_for(sg.current)[0],
                         "input_keys": sorted(decode_input(tg.sent[0])), "unmet_in_request": canon(tg.sent).count("unmet")}
    res["pass"] = (res["I_fake_ok"]["wishes"] == ["A:w001"] and res["I_fake_ok"]["token_in_requests"] == 0
                   and res["I_invalid_json"]["outcome"] == "technical_failure" and res["I_invalid_json"]["sent"] == 2
                   and res["I_invalid_json"]["wishes"] == 0 and res["I_no_network"]["outcome"] == "technical_failure"
                   and res["FH_overlap"]["status"] == "geometry_violation" and res["FH_overlap"]["unmet_in_request"] == 0)
    return res


def check_D1_v21():
    """D1 の v2.1 版。v2.1 では他人の記録 ID（所有者の接頭辞が話者と違う）を境界で落とす（record_not_owned_by_speaker）ため、
    v2.0 の判定（店の not_owner）は届かない。境界での拒否と、境界を通さず店へ直接渡したときの not_owner（二重の防御）を両方確かめる。"""
    W1 = CASES.wish("A", CASES.dist_comps([CASES.obj("bench#1")], CASES.obj("T1"), CASES.lin(hi=2.5)))
    s = R._new_session(interp=R.StructuredDiagnosticInterpreter())
    e, _ = R._ev(s, "A", "A1", text="ベンチ1は木1から2.5m以内がいい", ops=[W1])
    s.handle(e)
    dA = s.store.person_digest("A")
    e, iss1 = R._ev(s, "B", "B1", text="（Aの希望を撤回）", ops=[{"op": "withdraw_wish", "actor": "B", "wish_id": "A:w001"}])
    r1 = R._codes(s.handle(e))
    direct = s.store.apply({"op": "withdraw_wish", "actor": "B", "wish_id": "A:w001", "event_id": "B1-direct", "utterance_id": "B1-direct"})
    e, iss2 = R._ev(s, "B", "B2", text="（Aのスロットを参照）", ops=[CASES.wish("B", CASES.dist_comps([CASES.slot("A", "u", 1)], CASES.obj("T1"), CASES.lin(1, 2)))])
    r2 = R._codes(s.handle(e))
    e, iss3 = R._ev(s, "B", "B3", text="（未知の物体）", ops=[CASES.wish("B", CASES.dist_comps([CASES.obj("bench#9")], CASES.obj("T1"), CASES.lin(1, 2)))])
    s.handle(e)
    e, iss4 = R._ev(s, "B", "B4", text="（Aとして操作）", ops=[dict(W1, actor="A")])
    r4 = R._codes(s.handle(e))
    sr = R._new_session()
    e, _ = R._ev(sr, "B", "B1", text="さっきの希望は取り消します")
    r5 = sr.handle(e)
    i1 = [i["issue"] for i in iss1]
    out = {"withdraw_others_wish_boundary_issues": i1, "withdraw_others_wish_result": r1,
           "store_direct_withdraw_others_wish": direct.get("code") or direct.get("status"),
           "others_slot_boundary_issues": [i["issue"] for i in iss2], "others_slot_result": r2,
           "unknown_object_boundary_issues": [i["issue"] for i in iss3], "act_as_other_issues": [i["issue"] for i in iss4],
           "act_as_other_result": r4, "withdraw_without_own_wish": r5["interpretation"]["status"],
           "A_digest_unchanged": s.store.person_digest("A") == dA, "A_wishes": sorted(s.store.wishes)}
    out["pass"] = ("record_not_owned_by_speaker" in i1 and r1 == [] and out["store_direct_withdraw_others_wish"] == "not_owner"
                   and "slot_not_owned_by_speaker" in out["others_slot_boundary_issues"]
                   and "not_a_public_object_id" in out["unknown_object_boundary_issues"]
                   and "actor_is_not_the_speaker" in out["act_as_other_issues"]
                   and out["withdraw_without_own_wish"] == "clarification" and out["A_digest_unchanged"])
    return out


def run_regression_vs_v20():
    """v2.0 の閉ループ結果（runs/run_20261206_184423/results.json）と、同じ事例・モードの v2.1 の結果を照合する（記述）。"""
    old = json.loads((R.OUT / "runs" / "run_20261206_184423" / "results.json").read_text(encoding="utf-8"))["sessions"]
    rows = []
    import tempfile
    for case in CASES.cases():
        for mode in R.MODES:
            with tempfile.TemporaryDirectory() as td:
                sp, imgs, pv = R.prepare_case(case, Path(td))
                sess, full = R.run_dialogue(case, mode, R.make_personas(case, mode), pv)
            o = next(x for x in old if x["case_id"] == case["case_id"] and x["mode"] == mode)
            new = {"end_status": sess.end["end_status"], "rounds": sess.round_no, "proposal_statuses": [p["status"] for p in sess.proposals],
                   "reactions": [r["reactions"] for r in sess.rounds], "classifications": [c["classification"] for c in sess.store.classifications]}
            same = {k: canon(o[k]) == canon(v) for k, v in new.items()}
            rows.append({"case_id": case["case_id"], "mode": mode, "same_as_v2_0": same, "v2_1": new,
                         "outcomes": [e["interpretation"]["outcome"] for e in sess.events if "interpretation" in e]})
    return rows


def cmd_checks(args):
    if not PLAN_PATH.exists():
        raise SystemExit("run `plan` first")
    cid = time.strftime("checks_%Y%m%d_%H%M%S")
    work = OUT / "checks" / cid
    work.mkdir(parents=True, exist_ok=True)
    record_run(work, " ".join(sys.argv), {"plan_sha256": sha(PLAN_PATH)})
    t_all, timing = time.time(), {}
    reg = run_regression_vs_v20()
    timing["RUN"] = round(time.time() - t_all, 1)
    t0 = time.time()
    A = []
    for case in CASES.cases():
        for mode in R.MODES:
            r = check_A21(case, mode, work)
            A.append(r)
            print("A21", case["case_id"], mode, r["all_support_equal"], r["disk_round_trip_equal"], r["E_differs"])
    timing["A21"] = round(time.time() - t0, 1)
    t0 = time.time()
    B = [R.check_B(case, mode, work, idx) for idx, case in enumerate(CASES.cases()) for mode in R.MODES]
    timing["B"] = round(time.time() - t0, 1)
    B2 = R.check_B2(work)
    C = []
    for mode in R.MODES:
        case = CASES.cases()[0]
        sp, imgs, pv = R.prepare_case(case, work / "C" / f"base_{mode}")
        C.append(R.check_C(mode, work, R.run_dialogue(case, mode, R.make_personas(case, mode), pv)))
    t0 = time.time()
    R.check_D10 = check_D10_v21          # D10 を v2.1 版へ差し替え（旧版は v1.0 の出力契約・送信形を前提とするため）
    run_sessions = [(c["case_id"], m, None) for c in CASES.cases() for m in R.MODES]
    import tempfile
    rs = []
    for case in CASES.cases():
        for mode in R.MODES:
            with tempfile.TemporaryDirectory() as td:
                sp, imgs, pv = R.prepare_case(case, Path(td))
                rs.append((case["case_id"], mode, R.run_dialogue(case, mode, R.make_personas(case, mode), pv)[0]))
    D = R.check_D(work, rs)
    D["D1_v2_0_criterion"] = D.pop("D1")      # v2.0 の判定（店の not_owner）。v2.1 は境界で先に落とすため不成立になる（意図した変更）
    D["D1"] = check_D1_v21()
    D = {k: D[k] for k in ["D1"] + [k for k in D if k != "D1"]}
    timing["D"] = round(time.time() - t0, 1)
    verdict = {
        "RUN_same_as_v2_0": f"{sum(all(r['same_as_v2_0'].values()) for r in reg)}/{len(reg)}",
        "A21": f"{sum(r['all_support_equal'] and all(r['disk_round_trip_equal']) and r['E_differs'] and r['private_inputs_differ'] for r in A)}/{len(A)}",
        "B": f"{sum(r['support_hits_total'] == 0 and r['positive_control_full_record_hits'] > 0 for r in B)}/{len(B)}",
        "B_support_equal_to_no_canary": f"{sum(r['support_equal_to_no_canary_run'] for r in B)}/{len(B)}",
        "B2": B2["result"][0].get("code") == "not_public_event" and B2["support_hits_total"] == 0,
        "C": f"{sum(c['B_wish_bands_after'] == [(3.0, 4.0), (3.0, 4.0)] and c['A_records_equal'] and c['I_input_B_in_1_differs'] and c['first_G_input_differs'] and c['public_token_support_hits']['memory_snapshot'] > 0 for c in C)}/{len(C)}",
        "D": {k: v["pass"] for k, v in D.items() if k != "D1_v2_0_criterion"},
        "D1_v2_0_criterion_reported": D["D1_v2_0_criterion"]["pass"]}
    res = {"checks_id": cid, "plan_sha256": sha(PLAN_PATH), "verdict": verdict, "RUN": reg, "A21": A, "B": B, "B2": B2, "C": C, "D": D,
           "timing_sec": dict(timing, total=round(time.time() - t_all, 1)), "api_calls": 0,
           "notes": ["A21 は保存→ディスク→読込→復元を実際に行い、組ごとの全比較物を A/<case>/<mode>/comparison_full.json に保存",
                     "B・B2・C・D2〜D9 は v2.0 ランナーの関数を v2.1 のライブラリで再実行（関数本体は変更なし）。D10 は v2.1 版",
                     "D1 は v2.1 版（他人の記録 ID は境界で record_not_owned_by_speaker として落ち、店へ届かない。境界を通さない直接の適用で店の not_owner も確認）。"
                     "v2.0 の判定は D1_v2_0_criterion として結果に残す（不成立は意図した変更による）",
                     "B の識別値の走査は v2.0 と同じ範囲（メモリ・ディスク・読込→復元後・role_io・拒否の記録・公開の場面）"]}
    jdump(res, work / "results.json")
    L = [f"# v2.1 確認（{cid}、計画 sha256 {sha(PLAN_PATH)[:12]}、API 呼び出し 0）", "",
         "台本・規則・偽の送信口での確認。実 LLM・実送信・利用者役の忠実度・合意形成支援の有効性を示すものではない。", "",
         "| 確認 | 結果 | 分母・内容 |", "|---|---|---|",
         f"| RUN v2.0 と同じ閉ループ | {verdict['RUN_same_as_v2_0']} | 終了状態・ラウンド数・案の状態・反応・分類の列が v2.0 の保存結果と同じ組 |",
         f"| A21 私的情報の交換（ディスク往復） | {verdict['A21']} | {len(A[0]['detail'])} 種の比較物が全一致・ディスク往復一致・E と私的入力に差 |",
         f"| B 識別値 | {verdict['B']} | 支援側 0・P／E 側に出現 |",
         f"| B 識別値なしと一致 | {verdict['B_support_equal_to_no_canary']} | |",
         f"| B2 生の辞書 | {verdict['B2']} | |", f"| C 公開の正の対照 | {verdict['C']} | |"]
    L += [f"| {k} | {'OK' if ok else 'NG'} | |" for k, ok in verdict["D"].items()]
    L += ["", f"時間（秒）: {res['timing_sec']}"]
    (work / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps(verdict, ensure_ascii=False))
    print(work.relative_to(ROOT))


# ------------------------------------------------------------------ stagea-fake（実 LLM 用ランナーを偽の送信口で）
def fake_caps(approved_usd=100.0, max_attempts=10000, max_output_tokens=10_000_000):
    prices = load_config()["api"]["pricing_per_1m"]
    return {"approved_usd": approved_usd, "max_attempts": max_attempts, "max_output_tokens": max_output_tokens,
            "per_call_output_cap": MODEL_CFG["max_completion_tokens"], "prices": {MODEL_CFG["model"]: prices[MODEL_CFG["model"]]},
            "mode": "fake (no network; usage is estimated from the request size, not real tokens)"}


def fake_tf(role, responder, faults):
    """偽の送信口の工場（既定）。実 API の分岐は real_tf（承認済みの送信口を台帳記録・計数で包む）を渡す。"""
    return PlanTransport(responder, faults, role=role)


def run_a2_dialogue(base, case, cond, budget, faults=None, grounds="ideal_json", tag="", private_case=None, p_replay=None, tf=None):
    """A2 の1対話。faults: {役割: {送信番号: 種類}}。private_case: 私的情報を差し替えた事例（交換・識別値）。
    p_replay: {人物: [生出力の JSON 文字列…]}（公開 act を固定した再生）。tf: 送信口の工場（既定は偽。実 API は real_tf）。"""
    tf = tf or fake_tf
    pc = private_case or case
    d = base / "A2" / f"{case['case_id']}_{cond}{tag}"
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    sp = R.build_scene_public(case)
    meta = {"run_id": base.name, "case_id": case["case_id"], "condition": cond, "repeat": 1, "variant": tag or "main"}
    faults = faults or {}
    imgs = {p: R.p_side_image(pc, p, sp["spec"], d / "user_role_and_evaluator_only") for p in case["public"]["persons"]}
    views = {p: llm_private_view(pc, p, imgs[p], grounds) for p in case["public"]["persons"]}
    adapters, p_impl, transports = [], {}, {}
    for p in case["public"]["persons"]:
        resp = (lambda seq: (lambda req, n: seq[n - 1]))(p_replay[p]) if p_replay else fake_p_responder(pc, p)
        t = tf("P", resp, faults.get(f"P:{p}"))
        ad = adapter("P", t, log, budget, meta)
        p_impl[p], transports[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    if cond == "RG":
        ti = tf("I", fake_i_responder(sp), faults.get("I"))
        ai = adapter("I", ti, log, budget, meta)
        interp, gen = LLMInterpreter(ai), NumericGenerator()
        adapters.append(ai)
        transports["I"] = ti
    else:
        tg = tf("G_full_history", fake_fh_responder(sp), faults.get("G_full_history"))
        ag = adapter("G_full_history", tg, log, budget, meta)
        interp, gen = None, LLMGenerator(ag)
        adapters.append(ag)
        transports["G_full_history"] = tg
    t0 = time.time()
    sess, full = run_dialogue21(case, cond, p_impl, views, interp, gen, meta, adapters)
    el = round(time.time() - t0, 2)
    rt = support_files(sess, d / "support")
    priv = {p: {"ideal": pc["private"][p]["ideal"], "conditions": pc["private"][p]["conditions"]} for p in case["public"]["persons"]}
    p_turns = {(t["round"], t["person"]): t for t in full["p_turns"]}
    ev = evaluate_session(sess.snapshot(), priv, None, {p: imgs[p]["image_layout"] for p in imgs}, policy=DEFAULT_POLICY, p_turns=p_turns)
    jdump(ev, d / "evaluator_only" / "evaluation.json")
    jdump({"case_id": case["case_id"], "condition": cond, "variant": tag or "main", "grounds": grounds, "private_views": views,
           "p_turns": full["p_turns"], "stopped": full["stopped"], "not_run": full["not_run"],
           "store_digest_after_event": full["store_digest_after_event"], "elapsed_sec": el,
           "injected_faults": {k: t.injected for k, t in transports.items()}}, d / "user_role_and_evaluator_only" / "full_record.json")
    outcomes = [e["interpretation"]["outcome"] for e in sess.events if "interpretation" in e]
    summ = {"dialogue": d.name, "case_id": case["case_id"], "condition": cond, "variant": tag or "main",
            "end": (sess.end or {}).get("end_status"), "rounds": sess.round_no, "proposal_statuses": [p["status"] for p in sess.proposals],
            "reactions": [r["reactions"] for r in sess.rounds], "i_outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "p_turn_status": {s: sum(1 for t in full["p_turns"] if t["status"] == s) for s in ("acts", "no_utterance", "technical_failure")},
            "over_cap_acts": sum(len(t["audit"]["over_cap"]) for t in full["p_turns"]),
            "dropped_reactions": sum(len(t["audit"]["dropped_reactions"]) for t in full["p_turns"]),
            "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in transports.items()},
            "injected": {k: t.injected for k, t in transports.items() if t.injected},
            "acceptance_policy_violations": ev["acceptance_policy"]["violations"], "no_response_causes": ev["no_response_causes"],
            "record_fidelity_on_ideal": {p: f"{v['on_ideal_json']['satisfied_on_ideal']}/{v['on_ideal_json']['n_records']}"
                                         for p, v in ev["record_fidelity"].items()},
            "disk_round_trip_equal": rt["disk_round_trip_equal"], "stopped": full["stopped"], "not_run": full["not_run"], "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "dialogue_summary.json")
    return sess, full, summ, d


def a1_run(base, budget, targets, faults=None, tf=None, done_rows=None):
    """A1: I 単独。tf: 送信口の工場（既定は偽）。done_rows: 再開時に既に終えた行（item_id で飛ばす。上限・台帳の起点は変えない）。"""
    tf = tf or fake_tf
    d = base / "A1"
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    rows, not_run = list(done_rows or []), []
    done_ids = {r["item_id"] for r in rows}
    rows_path = d / "evaluator_only" / "a1_rows.jsonl"
    rows_path.parent.mkdir(parents=True, exist_ok=True)
    for k, it in enumerate(targets):
        if it["item_id"] in done_ids:
            continue
        sp = it["i_input"]["scene_public"]
        t = tf("I", fake_i_responder(sp), (faults or {}).get(it["item_id"]))
        ad = adapter("I", t, log, budget, {"run_id": base.name, "stage": "A1", "item_id": it["item_id"], "repeat": 1})
        try:
            out = LLMInterpreter(ad).interpret(it["i_input"])
        except IO.BudgetStop as e:
            not_run += [{"item_id": x["item_id"], "reason": e.reason} for x in targets[k:] if x["item_id"] not in done_ids]
            break
        ctx = build_public_context(sp)
        ctx["proposal_ids"] = list(it["i_input"]["issued_proposal_ids"])
        ops, issues, fatal = _validate_interpreter_ops(out["ops"], it["i_input"]["event"], ctx, records=it["i_input"]["speaker_records"],
                                                       with_fatal=True)
        got = canon_ops(ops, it["speaker"], it["event_id"], ctx) if not fatal else None
        gold = canon_ops(it["gold_ops_raw"], it["speaker"], it["event_id"], ctx) if it["gold_ops_raw"] is not None else None
        row = {"item_id": it["item_id"], "text": it["text"], "status": out["status"], "failure_kind": out.get("failure_kind"),
               "attempts": out.get("attempts"), "sent": len(t.sent), "injected": t.injected, "match_gold": (got == gold) if gold is not None else None}
        rows.append(row)
        with open(rows_path, "a", encoding="utf-8") as f:
            f.write(canon(row) + "\n")
    jdump({"rows": rows, "not_run": not_run}, d / "evaluator_only" / "a1_results.json")
    return {"n_targets": len(targets), "n_run": len(rows), "not_run": len(not_run),
            "statuses": {s: sum(1 for r in rows if r["status"] == s) for s in sorted({r["status"] for r in rows})},
            "match_gold": f"{sum(1 for r in rows if r['match_gold'])}/{sum(1 for r in rows if r['match_gold'] is not None)}",
            "calls_logged": dict(log.n), "injected": [r for r in rows if r["injected"]]}


def p_call_requests(d):
    p = d / "user_role_and_evaluator_only" / "calls.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def scan_dir(dirpath, needles):
    txt = "".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(Path(dirpath).rglob("*")) if p.is_file() and p.suffix in (".json", ".jsonl"))
    return scan_for(txt, needles)


def cmd_stagea_fake(args):
    if not TARGETS_PATH.exists():
        raise SystemExit("run `plan` first")
    rid = time.strftime("stagea_fake_%Y%m%d_%H%M%S")
    base = OUT / "stagea_fake" / rid
    base.mkdir(parents=True, exist_ok=True)
    record_run(base, " ".join(sys.argv), {"targets_sha256": sha(TARGETS_PATH), "plan_sha256": sha(PLAN_PATH), "model_cfg": MODEL_CFG,
                                         "act_cap": ACT_CAP, "transport": "PlanTransport (fake, no network)"})
    targets = json.loads(TARGETS_PATH.read_text(encoding="utf-8"))["A1"]["items"]
    cases = {c["case_id"]: c for c in CASES.cases()}
    res, t_all = {"run_id": rid, "api_calls_real": 0, "scenarios": {}}, time.time()
    budget = IO.BudgetGuard(base / "budget" / "main_budget_state.json", fake_caps())
    # 1)〜2) A1（36件）→ A2（4対話）: 実 API の分岐と同じ stage_a_core を偽の送信口で通す
    sessions = {}
    core = stage_a_core(base, budget, fake_tf, targets, cases, keep=sessions)
    res["A1"], res["A2"], res["core_not_run"], res["core_reruns"] = core["A1"], core["A2"], core["not_run"], core["reruns"]
    res["payload_audit"] = core["payload_audit"]
    for summ in res["A2"]:
        print("A2", summ["dialogue"], summ["end"], summ["proposal_statuses"], summ["i_outcomes"], summ["sent"])
    # A1 の故障の注入（同じ件の先頭6件）
    fA1 = {targets[0]["item_id"]: {1: "timeout"}, targets[1]["item_id"]: {1: "json"}, targets[2]["item_id"]: {1: "schema", 2: "schema"},
           targets[3]["item_id"]: {1: "mixed_ops", 2: "mixed_ops"}, targets[4]["item_id"]: {1: "missing_ref", 2: "missing_ref"},
           targets[5]["item_id"]: {1: "usage_none"}}
    res["A1_faults"] = a1_run(base / "faults", budget, targets[:6], faults=fA1)
    # 3) 故障の注入（d3 RG・d3 FH・d4 RG）
    fd3rg = {"P:A": {1: "json", 3: "over_cap"}, "I": {1: "timeout", 3: "mixed_ops", 4: "mixed_ops", 6: "missing_ref", 7: "missing_ref",
                                                     9: "usage_none"}}
    _, _, s1, _ = run_a2_dialogue(base, cases["d3_partial"], "RG", budget, faults=fd3rg, tag="_faults")
    fd3fh = {"G_full_history": {1: "http_5xx"}, "P:B": {2: "schema"}}
    _, _, s2, _ = run_a2_dialogue(base, cases["d3_partial"], "FH", budget, faults=fd3fh, tag="_faults")
    fd4rg = {"I": {}}
    # d4 の第1ラウンドの案は配置なし（不可条件の矛盾）。その案への受容を含む I 出力で状態適用の失敗（巻き戻し）を起こす
    sd4, fd4, _ = sessions[("d4_hard_withdraw", "RG")]
    i_calls_before_r1 = sum(1 for e in sd4.events if "interpretation" in e and (e["event"].get("event_id") or "").split("-")[1] == "in")
    fd4rg["I"] = {i_calls_before_r1 + 1: "accept_no_layout", i_calls_before_r1 + 2: "out_of_range_change", i_calls_before_r1 + 3: "out_of_range_change"}
    _, _, s3, _ = run_a2_dialogue(base, cases["d4_hard_withdraw"], "RG", budget, faults=fd4rg, tag="_faults")
    res["scenarios"]["faults"] = [s1, s2, s3]
    # 4) 通信失敗で終わった対話の1回の再実行（stage_a_core の規則を通す。d4 FH の最初の対話だけ G の2試行をともに通信失敗にする）
    made = {"G": 0}

    def tf_fail_first_g(role, responder, faults):
        if role == "G_full_history":
            made["G"] += 1
            if made["G"] == 1:
                return PlanTransport(responder, {1: "timeout", 2: "http_5xx"}, role=role)
        return PlanTransport(responder, faults, role=role)
    core_rr = stage_a_core(base / "rerun", budget, tf_fail_first_g, [], cases, a2_plan=[("d4_hard_withdraw", "FH")])
    res["scenarios"]["dialogue_rerun"] = {"failed": core_rr["A2"][0], "rerun": (core_rr["reruns"] or [None])[0],
                                          "rule": "only when a dialogue ended by transport technical failure; once; both kept; attempts/cost counted"}
    # 5) 上限での停止・未実行・再開（小さい上限の別の状態。stage_a_core を A1 の4件＋A2 で通す）
    small = fake_caps(approved_usd=0.5, max_attempts=16)
    bdir = base / "budget"
    b1 = IO.BudgetGuard(bdir / "small_budget_state.json", small)
    core_s = stage_a_core(base / "budget_stop", b1, fake_tf, targets[:4], cases)
    att_before = b1.st["attempts"]
    b_resume = IO.BudgetGuard(bdir / "small_budget_state.json", small)         # 再開（同じ上限・同じ状態ファイル）
    core_r = stage_a_core(base / "budget_stop", b_resume, fake_tf, targets[:4], cases, resume=True)
    try:
        IO.BudgetGuard(bdir / "small_budget_state.json", dict(small, approved_usd=5.0))
        raise_refused = False
    except IO.CapsChanged:
        raise_refused = True
    brief = lambda xs: [{k: x.get(k) for k in ("dialogue", "end", "stopped", "not_run", "sent", "resumed_from_saved")} for x in xs]
    res["scenarios"]["budget_stop"] = {
        "caps": small, "first": {"A1": {k: core_s["A1"][k] for k in ("n_targets", "n_run", "not_run")}, "A2": brief(core_s["A2"]),
                                 "not_run": core_s["not_run"], "budget": core_s["budget"]},
        "resume": {"attempts_added": b_resume.st["attempts"] - att_before, "still_stopped": bool(b_resume.st["stopped"]),
                   "A1_rows_reused": core_r["A1"]["n_run"], "A2": brief(core_r["A2"]), "not_run": core_r["not_run"],
                   "resumed_count": b_resume.st["resumed"]},
        "resume_with_raised_cap_refused": raise_refused}
    # 6) LLM 経路の私的情報の交換・識別値・公開の正の対照（d3 RG）
    token = "ZQXSTAGEACANARY"
    case = cases["d3_partial"]
    _, _, base_d = sessions[("d3_partial", "RG")]
    p_raw = {}
    for r in p_call_requests(base_d):
        if r.get("validation", {}).get("ok"):
            p_raw.setdefault(r["person"], []).append(r["response_text"])
    sw = CASES.canary_private(CASES.private_swapped(case), token)
    sw_sess, sw_full, sw_summ, sw_d = run_a2_dialogue(base, case, "RG", budget, tag="_swap_canary", private_case=sw, p_replay=p_raw)
    rp_sess, rp_full, rp_summ, rp_d = run_a2_dialogue(base, case, "RG", budget, tag="_replay", p_replay=p_raw)
    a_rep = support_artifacts21(rp_sess, rp_full, base / "swap_compare" / "replay_support")
    a_sw = support_artifacts21(sw_sess, sw_full, base / "swap_compare" / "swap_support")
    cmp_ = compare21(a_rep, a_sw)
    req_sup = lambda d: [json.loads(l)["request"] for l in (d / "support" / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    pub_raw = copy.deepcopy(p_raw)
    o = json.loads(pub_raw["B"][0])
    o["acts"][0]["text"] = "どのベンチも木1から3〜4mにしたい"
    pub_raw["B"][0] = json.dumps(o, ensure_ascii=False)
    pc_sess, pc_full, pc_summ, pc_d = run_a2_dialogue(base, case, "RG", budget, tag="_public_change", p_replay=pub_raw)
    res["scenarios"]["swap_canary_public_control"] = {
        "support_equal_replay_vs_swapped_private": all(v["equal"] for v in cmp_.values()), "detail": {k: v["equal"] for k, v in cmp_.items()},
        "support_i_requests_equal": canon(req_sup(rp_d)) == canon(req_sup(sw_d)),
        "token_hits_support_dir": scan_dir(sw_d / "support", [token])[token],
        "token_hits_pe_dir": scan_dir(sw_d / "user_role_and_evaluator_only", [token])[token],
        "public_change_I_requests_differ": canon(req_sup(rp_d)) != canon(req_sup(pc_d)),
        "public_change_B_records_differ": rp_sess.store.person_digest("B") != pc_sess.store.person_digest("B"),
        "public_change_A_records_equal": rp_sess.store.person_digest("A") == pc_sess.store.person_digest("A"),
        "saved": str((base / "swap_compare").relative_to(ROOT))}
    jdump({"replay": a_rep, "swapped": a_sw, "comparison": cmp_}, base / "swap_compare" / "comparison_full.json")
    # 7) 比較入力の監査（全 A2 対話の FH・I の送信本文と P の公開の状況に、状態由来の未充足情報が無い）
    audit = []
    for (cid, cond), (sess, full, d) in sessions.items():
        sup_txt = (d / "support" / "calls.jsonl").read_text(encoding="utf-8")
        p_pub = canon([t["p_input"]["public"] for t in full["p_turns"]])
        audit.append({"dialogue": d.name, "unmet_in_support_requests": sup_txt.count("unmet"), "per_person_in_support_requests": sup_txt.count("per_person"),
                      "unmet_in_p_public": p_pub.count("unmet"), "ask_in_p_public": p_pub.count('"ask"'),
                      "notices_shown": sum(1 for t in full["p_turns"] if (t["p_input"]["public"].get("current_proposal") or {}).get("notice")),
                      "notices_with_layout": sum(1 for t in full["p_turns"] if (t["p_input"]["public"].get("current_proposal") or {}).get("notice")
                                                 and (t["p_input"]["public"].get("current_proposal") or {}).get("has_layout"))})
    res["scenarios"]["comparison_input_audit"] = audit
    # 8) P の私的根拠の2形式の入力長（同じ d3・d4 の P 入力で比べる。画像そのものは実装しない）
    sizes = {}
    for cid in A2_CASES:
        c = cases[cid]
        sp = R.build_scene_public(c)
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            for p in c["public"]["persons"]:
                img = R.p_side_image(c, p, sp["spec"], Path(td))
                for g in ("ideal_json", "image_extracted"):
                    v = llm_private_view(c, p, img, g)
                    sizes.setdefault(g, []).append(IO.estimate_input_tokens({"messages": [{"role": "user", "content": canon(v)}]}))
    res["p_grounds_private_view_tokens_est"] = {g: {"max": max(v), "mean": round(sum(v) / len(v))} for g, v in sizes.items()}
    res["budget_main"] = budget.summary()
    res["elapsed_sec"] = round(time.time() - t_all, 1)
    jdump(res, base / "results.json")
    write_stagea_summary(base, res)
    print(json.dumps({"A1": res["A1"], "budget": res["budget_main"]["attempts"]}, ensure_ascii=False))
    print(base.relative_to(ROOT))


def write_stagea_summary(base, res):
    L = [f"# 実 LLM 用ランナーの偽通信での通し（{res['run_id']}、実 API 呼び出し 0）", "",
         "偽の応答は規則（I）・台本（P）・規則＋数値生成（FH の代わり）で作った。経路・検証・記録・上限の確認であり、LLM の性能・利用者役の忠実度・"
         "合意形成支援の有効性ではない。usage は送信本文の大きさからの推定（実トークンではない）。", "",
         f"## A1（{res['A1']['n_targets']} 件）", "", f"- 実行 {res['A1']['n_run']}・未実行 {res['A1']['not_run']}・状態 {res['A1']['statuses']}・"
         f"gold 一致 {res['A1']['match_gold']}（偽の I は規則なので規則の一致率と同じ。性能ではない）",
         f"- 故障の注入（6件）: {[(r['item_id'], r['status'], r['failure_kind'], r['sent']) for r in res['A1_faults']['injected']]}", "",
         "## A2（4対話）", "", "| 対話 | 終了 | 案の状態 | I の結果 | P の手番 | 送信 | 受容方針の違反 | 記録の理想整合 | ディスク往復 |", "|---|---|---|---|---|---|---|---|---|"]
    for s in res["A2"] + res["scenarios"]["faults"]:
        L.append(f"| {s['dialogue']} | {s['end']}・{s['rounds']} | {', '.join(s['proposal_statuses'])} | {s['i_outcomes']} | {s['p_turn_status']} | "
                 f"{s['sent']} | {s['acceptance_policy_violations']} | {s['record_fidelity_on_ideal']} | {s['disk_round_trip_equal']} |")
    sc = res["scenarios"]
    L += ["", "## 場面", "",
          f"- 対話の再実行: 失敗 {sc['dialogue_rerun']['failed']['end']}（{sc['dialogue_rerun']['failed']['dialogue']}）→ 再実行 "
          f"{(sc['dialogue_rerun']['rerun'] or {}).get('end')}（両方保存、同じ上限で計上）",
          f"- 上限での停止（試行16・$0.5）: A1 {sc['budget_stop']['first']['A1']}、A2 "
          f"{[(d['dialogue'], d['end'], (d['stopped'] or {}).get('reason')) for d in sc['budget_stop']['first']['A2']]}、"
          f"not_run {len(sc['budget_stop']['first']['not_run'])} 件（{[(x.get('stage'), x.get('case_id'), x.get('condition'), x.get('kind') or x.get('status')) for x in sc['budget_stop']['first']['not_run']]}）。"
          f"同じ上限での再開: 追加の試行 {sc['budget_stop']['resume']['attempts_added']}・停止のまま {sc['budget_stop']['resume']['still_stopped']}・"
          f"A1 の行の再利用 {sc['budget_stop']['resume']['A1_rows_reused']}。上限を上げた再開は拒否（{sc['budget_stop']['resume_with_raised_cap_refused']}）",
          f"- 私的情報の交換（LLM 経路、公開 act を固定）: 支援側一致 {sc['swap_canary_public_control']['support_equal_replay_vs_swapped_private']}、"
          f"I の送信本文一致 {sc['swap_canary_public_control']['support_i_requests_equal']}、識別値 支援側 {sc['swap_canary_public_control']['token_hits_support_dir']}／"
          f"P・E 側 {sc['swap_canary_public_control']['token_hits_pe_dir']}、公開発話の変更で I の送信本文が変化 "
          f"{sc['swap_canary_public_control']['public_change_I_requests_differ']}",
          f"- 比較入力の監査: {sc['comparison_input_audit']}",
          f"- 送信本文の自動監査（A1・A2、実 API と同じ関数）: {res['payload_audit']['totals']}",
          f"- P の私的根拠の推定トークン（私的ビューだけ）: {res['p_grounds_private_view_tokens_est']}", "",
          f"上限の状態（主）: {res['budget_main']}", "", f"時間: {res['elapsed_sec']} 秒"]
    (base / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ estimate（実際の送信形から段階Aを再見積り）
def cmd_estimate(args):
    runs = sorted((OUT / "stagea_fake").glob("stagea_fake_*"))
    if not runs:
        raise SystemExit("run `stagea-fake` first")
    base = runs[-1]
    price = load_config()["api"]["pricing_per_1m"][MODEL_CFG["model"]]
    rows = []
    for p in sorted(base.rglob("calls.jsonl")):
        rel = p.relative_to(base)
        if rel.parts[0] not in ("A1", "A2") or (rel.parts[0] == "A2" and not any(rel.parts[1] == f"{c}_{k}" for c in A2_CASES for k in CONDITIONS)):
            continue
        for l in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            rows.append({"stage": rel.parts[0], "dialogue": rel.parts[1] if rel.parts[0] == "A2" else None, "role": r["role"],
                         "est_input_tokens": r["est_input_tokens"], "out_fake": (r.get("usage") or {}).get("output")})
    by_role = {}
    for r in rows:
        by_role.setdefault(r["role"], []).append(r["est_input_tokens"])
    stat = {k: {"n": len(v), "max": max(v), "mean": round(sum(v) / len(v)), "median": sorted(v)[len(v) // 2]} for k, v in by_role.items()}
    margin = {"P": 1.5, "I": 1.3, "G_full_history": 2.0}
    plan_in = {k: int(math.ceil(stat[k]["max"] * margin[k] / 100.0) * 100) for k in stat}
    out_cap = MODEL_CFG["max_completion_tokens"]
    worst_attempt = {k: round(plan_in[k] * price["input"] / 1e6 + out_cap * price["output"] / 1e6, 5) for k in plan_in}
    cases = {c["case_id"]: c for c in CASES.cases()}
    dlg = {}
    for cid in A2_CASES:
        for cond in CONDITIONS:
            pc = planned_calls(cases[cid], cond)
            att = {k: 2 * v for k, v in pc.items() if v}
            usd = sum(att[k] * worst_attempt[k] for k in att)
            dlg[f"{cid}_{cond}"] = {"calls_max": pc, "attempts_max": sum(att.values()), "usd_worst": round(usd, 3)}
    a1_att = 2 * 36
    a1_usd = round(a1_att * worst_attempt["I"], 3)
    a2_att = sum(v["attempts_max"] for v in dlg.values())
    a2_usd = round(sum(v["usd_worst"] for v in dlg.values()), 3)
    largest = max(dlg.values(), key=lambda v: v["usd_worst"])
    exp_out = {"P": 250, "I": 350, "G_full_history": 400}
    observed_calls = {}
    for r in rows:
        key = (r["stage"], r["dialogue"], r["role"])
        observed_calls[key] = observed_calls.get(key, 0) + 1
    exp_usd = 0.0
    for (stage, dlgname, role), n in observed_calls.items():
        exp_usd += n * (stat[role]["mean"] * price["input"] / 1e6 + exp_out[role] * price["output"] / 1e6)
    total_att = a1_att + a2_att
    total_usd = round(a1_usd + a2_usd, 3)
    ledger = load_config()
    from plaza_backend.config import ledger_path
    from plaza_backend.llm_client import Ledger
    t = Ledger(ledger_path(ledger), ledger["api"]).totals()
    est = {
        "status": "proposal for approval (not approved, not executed). Based on the actual send format (build_chat_request with prompts v1) "
                  "measured in the fake run; tokens are the conservative byte estimate (UTF-8 bytes/2.5 + 16 per message), not real usage",
        "source_run": str(base.relative_to(ROOT)), "model": MODEL_CFG, "price_per_1M": price,
        "price_source": "config/default_config.json api.pricing_per_1m（2026-11-21 確認、12/6 に公式ページで同値を確認）",
        "measured_input_tokens_est": stat, "planning_input_tokens": plan_in, "margin": margin,
        "planning_rule": "max measured over A1+A2 fake calls x margin (P 1.5 / I 1.3 / FH 2.0: LLM utterances and history may be longer than the "
                         "scripted ones), rounded up to 100",
        "output_cap_per_call": out_cap, "worst_usd_per_attempt": worst_attempt,
        "per_dialogue": dlg,
        "A1": {"targets": 36, "calls": 36, "attempts_max": a1_att, "usd_worst": a1_usd},
        "A2": {"dialogues": 4, "attempts_max": a2_att, "usd_worst": a2_usd},
        "total_without_rerun": {"attempts_max": total_att, "usd_worst": total_usd},
        "rerun_allowance": {"rule": "one rerun of a dialogue ended by transport failure; counted in the same caps",
                            "largest_dialogue_attempts": largest["attempts_max"], "largest_dialogue_usd_worst": largest["usd_worst"]},
        "expected_usd_typical": round(exp_usd, 3),
        "expected_rule": "fake-run call counts (no retries) x mean measured input + assumed outputs (P 250, I 350, FH 400 tokens incl. reasoning)",
        "proposed_caps": {"usd": float(math.ceil((total_usd + largest["usd_worst"]) * 2) / 2),
                          "attempts": total_att + largest["attempts_max"],
                          "output_tokens": (total_att + largest["attempts_max"]) * out_cap,
                          "per_call_output_tokens": out_cap,
                          "note": "stop caps enforced before sending (reservation = est input x input price + output cap x output price); "
                                  "not a completion guarantee; a stop records the remainder as not_run"},
        "ledger_now": {"usd": round(t["cost_usd"], 6), "calls": t["calls"], "output_tokens": t["output_tokens"]},
        "existing_cumulative_caps": {"config_budget_usd_total": ledger["api"]["budget_usd_total"], "config_max_calls_total": ledger["api"]["max_calls_total"],
                                     "config_max_output_tokens_total": ledger["api"]["max_output_tokens_total"],
                                     "finding": "the ledger already exceeds the default config caps (usd and calls), so the existing LLMClient would refuse every call "
                                                "with the default config. Past runs set a per-run absolute cap = ledger at approval + approved amount in memory "
                                                "(e.g. nextver_v15/budget_nextver.json). This plan does the same and does not edit config."},
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    man = design_manifest()
    jdump(man, MANIFEST_PATH)
    est["design_manifest"] = {"path": str(MANIFEST_PATH.relative_to(ROOT)), "design_sha256_for_approval": sha(MANIFEST_PATH),
                              "rule": "stagea-real recomputes the manifest from the current files and refuses to start when it differs"}
    p = OUT / "estimate" / "stage_a_estimate_2026-12-07.json"
    jdump(est, p)
    print(json.dumps({k: est[k] for k in ("measured_input_tokens_est", "planning_input_tokens", "A1", "A2", "total_without_rerun",
                                          "rerun_allowance", "expected_usd_typical", "proposed_caps", "ledger_now", "design_manifest")},
                     ensure_ascii=False, indent=1))


class CountingTransport:
    """実送信口の包み: 送信回数を数える（本文は呼び出しの記録に残るので、ここではハッシュだけ持つ）。故障の注入は無い。"""
    def __init__(self, inner):
        self.inner, self.sent, self.injected = inner, [], []
        self.name, self.real = getattr(inner, "name", "?"), getattr(inner, "real", False)

    def send(self, request):
        self.sent.append(IO.sha256_text(canon(request)))
        return self.inner.send(request)


class LedgerTransport:
    """共有の費用台帳（llm_client.Ledger、JSONL＋ロック）へ試行ごとに記録する包み。記録の形は LLMClient と同じ列
    （課金不明の失敗と usage 無しの応答は最悪値を cost_reserved_usd として計上）。本文・ヘッダー・私的メモは書かない。"""
    def __init__(self, inner, ledger, phase, role, run_id, model_cfg):
        self.inner, self.ledger, self.phase, self.role, self.run_id, self.cfg = inner, ledger, phase, role, run_id, model_cfg
        self.name, self.real = getattr(inner, "name", "?"), getattr(inner, "real", False)
        self.sent, self.injected = inner.sent, inner.injected

    def send(self, request):
        import uuid
        model, out_cap = self.cfg["model"], self.cfg["max_completion_tokens"]
        est = IO.estimate_input_tokens(request)
        worst = self.ledger.estimate_cost(model, est, out_cap)
        rec = {"ts": IO.now_iso(), "call_id": uuid.uuid4().hex[:12], "run_id": self.run_id, "phase": self.phase, "role": self.role,
               "model": model, "est_input_tokens": est, "max_completion_tokens": out_cap, "worst_case_usd": round(worst, 6),
               "reasoning_effort": self.cfg.get("reasoning_effort"), "request_sha256": IO.sha256_text(canon(request))}
        t0 = time.perf_counter()
        try:
            resp = self.inner.send(request)
        except IO.TransportError as e:
            rec.update(status="error", error=f"{e.kind}: {e}"[:300], latency_ms=IO.elapsed_ms(t0), prompt_tokens=0, completion_tokens=0,
                       cost_usd=0.0)
            if e.billing_unknown:
                rec.update(cost_reserved_usd=round(worst, 6), output_tokens_reserved=out_cap)
            with self.ledger.locked():
                self.ledger.append(rec)
            raise
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rec.update(status="ok", latency_ms=IO.elapsed_ms(t0), prompt_tokens=pt, completion_tokens=ct,
                   reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                   cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                   cost_usd=round(self.ledger.estimate_cost(model, pt, ct), 6), finish_reason=resp.get("finish_reason"),
                   response_model=resp.get("model"), content_chars=len(resp.get("text") or ""))
        if not pt:
            rec.update(cost_reserved_usd=round(worst, 6), output_tokens_reserved=out_cap)
        with self.ledger.locked():
            self.ledger.append(rec)
        return resp


MANIFEST_PATH = OUT / "protocol" / "stage_a_design_manifest_v1.json"


def design_manifest():
    """承認の対象となる設計（段階A）。承認記録の design_sha256 はこのファイルのハッシュ。実行時に現在のファイルから作り直し、
    保存したものと違えば（計画・対象・プロンプト・モデル設定・上限の規則・ソースのどれかが変わった）実 API を始めない。"""
    srcs = [p for p in untracked_source_files() if p.name != "test_spatial_step2_pub21.py" and p.name != "test_spatial_step2_pub.py"]
    return {"manifest_version": "stage-a-design-manifest-v1", "plan_sha256": sha(PLAN_PATH), "targets_sha256": sha(TARGETS_PATH),
            "prompts_sha256": {k: IO.sha256_text(v) for k, v in PR.PROMPTS.items()}, "prompt_version": CP.PROMPT_DRAFT_VERSION,
            "versions": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")}, "model_cfg": copy.deepcopy(MODEL_CFG), "act_cap": ACT_CAP, "max_attempts_per_call": 2,
            "a2": {"cases": list(A2_CASES), "conditions": list(CONDITIONS), "repeats": 1, "p_grounds": "ideal_json",
                   "dialogue_rerun": "once, only after a transport technical failure ends the dialogue"},
            "a1": {"n_items": 36, "repeats": 1}, "ledger_phase": "step2_v21_stage_a",
            "source_sha256": {str(p.relative_to(BACK)): sha(p) for p in srcs},
            "tracked_dependency_sha256": {str(p.relative_to(ROOT)): sha(p) for p in tracked_dependency_files()}}


def current_design_sha256():
    """保存した設計の写しと、現在のファイルから作った設計が一致するときだけ、そのハッシュを返す（一致しなければ None）。"""
    if not MANIFEST_PATH.exists():
        return None
    saved = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return sha(MANIFEST_PATH) if canon(saved) == canon(design_manifest()) else None


REAL_PHASE = "step2_v21_stage_a"


def real_caps(approval, prices):
    """承認記録からの上限。台帳の起点（ledger_at_approval_usd）は承認時の値を使い、再開で動かさない。"""
    return {"approved_usd": float(approval["approved_usd"]), "max_attempts": int(approval["max_attempts"]),
            "max_output_tokens": int(approval["max_output_tokens_total"]), "per_call_output_cap": MODEL_CFG["max_completion_tokens"],
            "prices": {MODEL_CFG["model"]: prices[MODEL_CFG["model"]]}, "ledger_at_approval_usd": float(approval["ledger_at_approval_usd"]),
            "absolute_cap_usd": round(float(approval["ledger_at_approval_usd"]) + float(approval["approved_usd"]), 6),
            "mode": "real (approval-gated)"}


STATE_DERIVED_KEYS = ("unmet", "unmet_public_wishes", "per_person", "wishes_satisfied", "ask")


def _jsonl(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []


def payload_audit(base):
    """送信した本文の自動監査（実・偽で同じ。A1・A2 の保存した呼び出しの記録から）。
    支援側（I・G）の送信本文: 役割入力のキーに私的な欄名（PRIVATE_KEY_DENYLIST）0、状態由来の未充足・充足表・ask のキー 0、
    同じ対話の P が private_note に書いた文字列（8字以上）の出現 0。P の送信本文: 他の人物の私的条件の説明の出現（公開発話で本人が
    言った場合も数えるので、0 でなければ記録を読んで区別する）。"""
    from plaza_backend.consensus_pub.boundary import PRIVATE_KEY_DENYLIST, _walk_keys
    rows = []
    sups = sorted(list((base / "A1").rglob("support/calls.jsonl")) + list((base / "A2").rglob("support/calls.jsonl")))
    for sup in sups:
        d = sup.parent.parent
        sup_recs, pe_recs = _jsonl(sup), _jsonl(d / "user_role_and_evaluator_only" / "calls.jsonl")
        notes, priv_desc = set(), {}
        for r in pe_recs:
            try:
                o = json.loads(r.get("response_text") or "")
            except ValueError:
                o = None
            n = o.get("private_note") if isinstance(o, dict) else None
            if isinstance(n, str) and len(n.strip()) >= 8:
                notes.add(n.strip())
            if r.get("role") == "P":
                inp = json.loads(r["request"]["messages"][1]["content"])
                priv_desc.setdefault(inp["person_id"], (inp.get("private") or {}).get("conditions_desc"))
        pk = sk = nh = 0
        for r in sup_recs:
            req = r.get("request") or {}
            for m in (req.get("messages") or [])[1:]:
                try:
                    inp = json.loads(m["content"])
                except (ValueError, KeyError, TypeError):
                    continue
                keys = [k for _, k in _walk_keys(inp)]
                pk += sum(1 for k in keys if k in PRIVATE_KEY_DENYLIST)
                sk += sum(1 for k in keys if k in STATE_DERIVED_KEYS)
            txt = canon(req)
            nh += sum(txt.count(n) for n in notes)
        cross = 0
        for r in pe_recs:
            if r.get("role") != "P":
                continue
            inp = json.loads(r["request"]["messages"][1]["content"])
            pub = canon(inp.get("public"))
            cross += sum(1 for other, desc in priv_desc.items() if other != inp["person_id"] and desc and desc in pub)
        rows.append({"dir": str(d.relative_to(base)), "support_requests": len(sup_recs), "p_requests": sum(1 for r in pe_recs if r.get("role") == "P"),
                     "private_keys_in_support": pk, "state_derived_keys_in_support": sk, "p_private_note_in_support": nh,
                     "other_person_condition_desc_in_p_public": cross})
    tot = {k: sum(r[k] for r in rows) for k in ("support_requests", "p_requests", "private_keys_in_support", "state_derived_keys_in_support",
                                                  "p_private_note_in_support", "other_person_condition_desc_in_p_public")}
    tot["pass"] = all(tot[k] == 0 for k in ("private_keys_in_support", "state_derived_keys_in_support", "p_private_note_in_support",
                                            "other_person_condition_desc_in_p_public"))
    return {"rows": rows, "totals": tot}


def stage_a_core(base, budget, tf, targets, cases, a2_plan=None, resume=False, keep=None):
    """段階Aの本体（A1 → A2）。偽・実の両方で同じ。上限で止まったら残りを not_run として記録する（結果として数えない）。
    A2 は技術失敗（通信）で終わった対話だけ1回再実行（元の記録も保存。試行・費用は同じ上限で数える）。"""
    res = {"A1": None, "A2": [], "reruns": [], "not_run": []}
    rows_path = base / "A1" / "evaluator_only" / "a1_rows.jsonl"
    done_rows = [json.loads(l) for l in rows_path.read_text(encoding="utf-8").splitlines()] if (resume and rows_path.exists()) else []
    res["A1"] = a1_run(base, budget, targets, tf=tf, done_rows=done_rows)
    res["not_run"] += [dict(x, stage="A1") for x in json.loads((base / "A1" / "evaluator_only" / "a1_results.json").read_text(encoding="utf-8"))["not_run"]]
    for cid, cond in (a2_plan or [(c, k) for c in A2_CASES for k in CONDITIONS]):
        d = base / "A2" / f"{cid}_{cond}"
        sp = d / "evaluator_only" / "dialogue_summary.json"
        if resume and sp.exists():
            res["A2"].append(dict(json.loads(sp.read_text(encoding="utf-8")), resumed_from_saved=True))
            continue
        if budget.st["stopped"]:
            res["not_run"].append({"stage": "A2", "case_id": cid, "condition": cond, "status": "not_run", "reason": budget.st["stopped"]["reason"]})
            continue
        if resume and d.exists():          # 途中で中断した対話: 部分の記録を別名で残し、最初からやり直す（同じ上限で数える）
            d.rename(d.with_name(d.name + time.strftime("_interrupted_%H%M%S")))
        sess, full, summ, dd = run_a2_dialogue(base, cases[cid], cond, budget, tf=tf)
        if keep is not None:
            keep[(cid, cond)] = (sess, full, dd)
        res["A2"].append(summ)
        res["not_run"] += [dict(x, stage="A2") for x in summ["not_run"]]
        if summ["end"] == "technical_failure" and not budget.st["stopped"]:
            _, _, rr, _ = run_a2_dialogue(base, cases[cid], cond, budget, tf=tf, tag="_rerun1")
            rr["rerun_of"] = summ["dialogue"]
            res["reruns"].append(rr)
            res["not_run"] += [dict(x, stage="A2_rerun") for x in rr["not_run"]]
    res["payload_audit"] = payload_audit(base)
    res["budget"] = budget.summary()
    return res


def run_stage_a_real(base, approval_path, run_id, design_sha256, ledger, http_fn=None, headers_fn=None, targets=None, a2_plan=None,
                     resume=False):
    """実 API の段階A。承認記録・実行許可（PLAZA_STEP2_REAL_API=run_id）・設計ハッシュがそろわないと送信口を作れず NotApproved。
    上限は承認記録から作り、ファイルの状態と一致しない再開は CapsChanged。台帳へ試行ごとに記録する。"""
    real = IO.ApprovalGatedChatTransport(approval_path, run_id, design_sha256, http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    if ap["model"] != MODEL_CFG["model"]:
        raise IO.NotApproved(f"approved model {ap['model']} differs from the runner model {MODEL_CFG['model']}")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume to continue the same run (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    caps = real_caps(ap, ledger.cfg["pricing_per_1m"])
    budget = IO.BudgetGuard(base / "budget" / "budget_state.json", caps, ledger_totals_fn=ledger.totals)
    record_run(base, " ".join(sys.argv), {"approval_sha256": sha(Path(approval_path)), "approval_file": str(approval_path), "run_id": run_id,
                                         "design_sha256": design_sha256, "targets_sha256": sha(TARGETS_PATH), "model_cfg": MODEL_CFG,
                                         "act_cap": ACT_CAP, "transport": real.name, "ledger_phase": REAL_PHASE, "resume": resume,
                                         "api_calls_real": None, "ledger_at_start": ledger.totals()["cost_usd"]},
               tag=time.strftime("_resume_%Y%m%d_%H%M%S") if resume else "")

    def tf(role, responder, faults):
        assert not faults, "no fault injection on the real branch"
        return LedgerTransport(CountingTransport(real), ledger, REAL_PHASE, role, run_id, MODEL_CFG)

    t_all = time.time()
    targets = targets if targets is not None else json.loads(TARGETS_PATH.read_text(encoding="utf-8"))["A1"]["items"]
    cases = {c["case_id"]: c for c in CASES.cases()}
    res = stage_a_core(base, budget, tf, targets, cases, a2_plan=a2_plan, resume=resume)
    n_led = sum(1 for r in ledger.records() if r.get("run_id") == run_id)
    res.update(run_id=run_id, transport=real.name, ledger_records_for_run=n_led, elapsed_sec=round(time.time() - t_all, 1),
               note="stage A is a connection diagnostic (dev utterances/cases). Not the main comparison, not user-role fidelity, not effectiveness.")
    jdump(res, base / f"results_{time.strftime('%H%M%S')}.json")
    return res


def cmd_stagea_real(args):
    """実 API の分岐。承認記録と実行許可が無ければ送信口を作れず止まる（今回は承認記録が無い）。"""
    from plaza_backend.config import ledger_path
    from plaza_backend.llm_client import Ledger
    design = current_design_sha256()
    if design is None:
        raise SystemExit("not approved: the stage A design manifest is missing or differs from the current files "
                         "(plan / targets / prompts / model settings / source changed); re-run `estimate` and get a new approval")
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    try:
        res = run_stage_a_real(OUT / "stagea_real" / args.run_id, args.approval, args.run_id, design, ledger, resume=args.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    print(json.dumps({k: res[k] for k in ("run_id", "ledger_records_for_run", "budget")}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan")
    pp.add_argument("--force", action="store_true")
    for name in ("checks", "stagea-fake", "estimate"):
        sub.add_parser(name)
    pr = sub.add_parser("stagea-real")
    pr.add_argument("--approval", required=True)
    pr.add_argument("--run-id", default="s2v21-A-unapproved")
    pr.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    if args.cmd != "stagea-real" and os.environ.get("PLAZA_API_DISABLED") != "1":
        raise SystemExit("set PLAZA_API_DISABLED=1 (these commands never call a paid API)")
    {"plan": cmd_plan, "checks": cmd_checks, "stagea-fake": cmd_stagea_fake, "estimate": cmd_estimate, "stagea-real": cmd_stagea_real}[args.cmd](args)


if __name__ == "__main__":
    main()
