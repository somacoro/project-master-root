"""v2.3 の修正前（v2.2 のコードのまま）に、再照合で挙げた3つの書き込みの間隙で中断・再開したときの挙動を、実送信と同じ
ランナー（spatial_step2_pub22.run_stage_a_real）・共有台帳の処理で、偽 HTTP と一時台帳を使って記録する（実 API 0、実台帳は使わない）。

実行: cd python-backend && PLAZA_API_DISABLED=1 python <このファイル> <出力先>
（v2.2 の本文で実行すること。v2.3 以後のライブラリで実行した結果は修正前の記録にならない。本文は ../source_snapshot_v2_2/ にある）"""
import json, os, sys, shutil, hashlib
from pathlib import Path
BACK = Path(__file__).resolve().parents[0]
sys.path.insert(0, str(Path.cwd() / "analysis"))
import spatial_step2_pub22 as M
from plaza_backend.consensus_pub import llm_io as IO
from plaza_backend.consensus_pub.prompts import PROMPTS
from plaza_backend.config import load_config
from plaza_backend.llm_client import Ledger

OUT = Path(sys.argv[1]).resolve()
CASES = {c["case_id"]: c for c in M.CASES.cases()}
PLAN = [("d3_partial", "FH"), ("d4_hard_withdraw", "FH")]


def make_http(fail_g=("d3_partial", "d4_hard_withdraw"), crash_on_send=None):
    sp = {k: M.R.build_scene_public(CASES[k]) for k in CASES if k in ("d3_partial", "d4_hard_withdraw")}
    r_g = {k: M.R21.fake_fh_responder(v) for k, v in sp.items()}
    r_p = {(k, p): M.R21.fake_p_responder(CASES[k], p) for k in sp for p in CASES[k]["public"]["persons"]}
    st = {"n": 0, "g_fail": {k: 0 for k in sp}}

    def http(url, headers, payload, timeout):
        st["n"] += 1
        system, content = payload["messages"][0]["content"], payload["messages"][1]["content"]
        case = "d3_partial" if "bench#3" in content else "d4_hard_withdraw"
        if crash_on_send and st["n"] == crash_on_send:
            raise M.SimulatedCrash(f"in flight at send {st['n']} (before any ledger write)")
        if system == PROMPTS["G_full_history"] and case in fail_g and st["g_fail"][case] < 2:
            st["g_fail"][case] += 1
            raise TimeoutError("timed out (injected)")
        inp = json.loads(content)
        text = r_p[(case, inp["person_id"])](payload, st["n"]) if system == PROMPTS["P"] else r_g[case](payload, st["n"])
        return {"id": f"fakehttp-{st['n']}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": 40}}
    return http, st


def approval(d, run_prefix):
    a = {"approved_usd": 10.0, "approved_by": "prefix-demo (not an approval)", "approved_at": "2026-12-07", "quote": "fake run for the v2.2 demo",
         "run_id_prefix": run_prefix, "design_sha256": "d" * 64, "ledger_at_approval_usd": 0.0, "max_attempts": 294,
         "max_output_tokens_total": 294000, "model": M.MODEL_CFG["model"]}
    p = d / "approval_fake.json"
    p.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return p


def totals(base, ledger, rid):
    st = json.loads((base / "budget" / "budget_state.json").read_text(encoding="utf-8"))
    rows = [r for r in ledger.records() if r.get("run_id") == rid]
    return {"local": {"attempts": st["attempts"], "spent_usd": round(st["spent_usd"], 6), "held_usd": round(st["held_usd"], 6),
                      "output_tokens": st["output_tokens"], "open": len(st["open"]), "uncertain": len(st.get("uncertain", []))},
            "ledger": {"rows": len(rows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 6),
                       "reserved_usd": round(sum(r.get("cost_reserved_usd") or 0 for r in rows), 6),
                       "output_tokens": sum((r.get("completion_tokens") or 0) + (r.get("output_tokens_reserved") or 0) for r in rows),
                       "by_status": {s: sum(1 for r in rows if r.get("status") == s) for s in sorted({r.get("status") for r in rows})}},
            "reruns_in_journal": [e["unit"] for e in M.R21._jsonl(base / "stage_journal.jsonl") if e["event"] == "started" and e["unit"].endswith("_rerun1")],
            "rerun_decisions": [(e["unit"], e["decision"]) for e in M.R21._jsonl(base / "stage_journal.jsonl") if e["event"] == "rerun_decision"],
            "slot_records": sum(1 for e in M.R21._jsonl(base / "stage_journal.jsonl") if e["unit"] == "RERUN_SLOT")}


def run(name, procs):
    d = OUT / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    ledger = Ledger(d / "ledger_temp.jsonl", load_config()["api"])
    rid = f"s2v23-prefix-{name}"
    ap = approval(d, "s2v23-prefix-")
    os.environ["PLAZA_STEP2_REAL_API"] = rid
    base = d / "run"
    log = []
    for k, (label, setup) in enumerate(procs):
        http, hst, teardown = setup()
        try:
            M.run_stage_a_real(base, ap, rid, "d" * 64, ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                               targets=[], a2_plan=PLAN, resume=k > 0)
            out = "completed"
        except M.SimulatedCrash as e:
            out = f"crashed: {e}"
        finally:
            teardown()
        log.append({"process": k + 1, "label": label, "outcome": out, "http_sends": hst["n"], "after": totals(base, ledger, rid)})
    res = {"scenario": name, "plan": PLAN, "processes": log}
    (d / "prefix_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def plain():
    h, s = make_http()
    return h, s, lambda: None


def crash_between_decision_and_slot():
    orig = M.Journal.append
    fired = {"x": False}

    def patched(self, unit, event, **kw):
        rec = orig(self, unit, event, **kw)
        if event == "rerun_decision" and kw.get("decision") == "rerun" and not fired["x"]:
            fired["x"] = True
            raise M.SimulatedCrash("after the rerun decision was saved, before the slot was consumed")
        return rec
    M.Journal.append = patched
    h, s = make_http()
    return h, s, lambda: setattr(M.Journal, "append", orig)


def crash_between_ledger_and_settle(at_send=5):
    orig = M.LedgerTransport22.send
    cnt = {"n": 0}

    def patched(self, request):
        resp = orig(self, request)
        cnt["n"] += 1
        if cnt["n"] == at_send:
            raise M.SimulatedCrash(f"after the shared ledger row of send {at_send}, before the local settle")
        return resp
    M.LedgerTransport22.send = patched
    h, s = make_http(fail_g=())
    return h, s, lambda: setattr(M.LedgerTransport22, "send", orig)


def crash_in_flight(at_send=5):
    h, s = make_http(fail_g=(), crash_on_send=at_send)
    return h, s, lambda: None


def crash_between_hold_and_ledger():
    orig = M.ledger_uncertain_rows

    def patched(ledger, run_id, moved):
        raise M.SimulatedCrash("after the local hold was saved, before the shared ledger row")
    M.ledger_uncertain_rows = patched
    h, s = make_http(fail_g=())
    return h, s, lambda: setattr(M, "ledger_uncertain_rows", orig)


def plain_no_fail():
    h, s = make_http(fail_g=())
    return h, s, lambda: None


if __name__ == "__main__":
    src = {p: hashlib.sha256((Path.cwd() / p).read_bytes()).hexdigest() for p in
           ("analysis/spatial_step2_pub22.py", "analysis/spatial_step2_pub21.py", "plaza_backend/consensus_pub/llm_io.py",
            "plaza_backend/consensus_pub/roles.py", "plaza_backend/consensus_pub/session_pub.py")}
    out = {"note": "v2.2 code (before the v2.3 fixes); fake HTTP + temporary ledger; no real API; the real ledger is not used",
           "source_sha256": src, "scenarios": [
               run("gap_a_decision_slot", [("crash after rerun decision (d3 FH)", crash_between_decision_and_slot), ("resume", plain)]),
               run("gap_b_ledger_settle", [("crash after ledger row, before settle (send 5)", crash_between_ledger_and_settle), ("resume", plain_no_fail)]),
               run("gap_c_hold_ledger", [("crash in flight (send 5)", crash_in_flight), ("resume: crash after local hold, before ledger row", crash_between_hold_and_ledger),
                                         ("resume again", plain_no_fail)])]}
    (OUT / "prefix_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in out["scenarios"]:
        print(s["scenario"])
        for p in s["processes"]:
            print("  ", p["process"], p["label"], "|", p["outcome"][:60], "| sends", p["http_sends"], "|", json.dumps(p["after"], ensure_ascii=False))
