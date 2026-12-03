"""C0（開発用の疎通）の技術経路の検査。版: dist-c0-check-v2（2026-12-02、凍結の対象）。効果の大小は見ない。
v2: 各検査に「実際に観測した件数」を付け、pass／fail／not_observed の3値にした。検査対象が無かった（例: 距離の証拠が1件も
    記録されなかった）検査を合格と数えない。全体も pass（全項目を観測して合格）／fail／incomplete_observation（失敗は無いが未観測あり）。
    C2・C3 の run にも同じ検査を当て、観測件数で経路の確認を報告できる（--layout-seed 303）。
v2.1（2026-12-03、入力の検証だけ。検査の内容は v2 と同じ）: 行は dist_persona_report.run_view で読み、正規予定に無い行・試行番号の
    違う行・送信前の開始不能（外部送信 0・応答 0）の行は検査しない（除外は報告の excluded_rows・start_blocked_pre_send に残る）。
計画: doc/research/distance_v1/api_plan_2026-12-02.md §5。実通信なしで偽の通信の run にも使える。
  python analysis/dist_c0_check.py <run_dir> [--layout-seed 101]
検査（対話ごと）:
  two_tasks       課題1・課題2を技術的失敗なしで実行した
  records         各呼び出しに送信本文と応答（または例外）があり、認証情報の文字列が無い。全呼び出しが対話に対応づく
  restore         課題2の前に layout_restored があり、after が配置の初期状態と一致し、before も記録。その前後で距離の証拠・学習が変わらない
  persona_carry   課題2の利用者役の送信に課題1の会話が含まれる（同じ利用者役が続ける）
  history_carry   H: 課題2の履歴LLMの送信の dialogue_history に課題1の利用者発話がある
  memory_carry    M: 課題2の最初のメモリ呼び出しの memory が、課題1の最後のメモリ応答の memory と同じ
  scope_expiry    S の状態: 課題1の一般以外の距離証拠は課題2では有効でない（task_ended・撤回・置換）。一般は撤回されていなければ有効
  id_mapping      距離の証拠の評価対象の案が提示済みで、その案の変更対象に対象物があり、参照が木。最初の委任要求のIDが発話の記録と一致
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dist_sim                                                      # noqa: E402

VERSION = "dist-c0-check-v2.1"
SECRET_MARKERS = ("Authorization", "Bearer ", "\"api_key\"")


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")] if Path(p).exists() else []


def _st(ok, observed):
    return {"status": ("pass" if ok else "fail") if observed else "not_observed", "observed": int(observed)}


def check(run, layout_seed):
    run = Path(run)
    import dist_persona_report as REP
    view = REP.run_view(run)
    rows = view["rows"]
    calls = _jsonl(run / "record" / "api_calls.jsonl")
    lays = {s["scene_id"]: s for s in dist_sim.layouts(layout_seed, 20)}
    out = []
    for r in rows:
        did, sid, cond = r["dialog_id"], r["session_id"], r["condition"]
        ev = _jsonl(run / "sessions" / sid / "events.jsonl")
        state = json.loads((run / "sessions" / sid / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]
        mine = [c for c in calls if str((c.get("ledger") or {}).get("dialog", "")).startswith(did + "/")]
        res = {"dialog_id": did, "condition": cond, "attempt": r.get("attempt", "")}
        res["two_tasks"] = _st(r.get("technical_failure") == "0" and r.get("task2_stop") not in ("not_started", "", None), True)
        text = json.dumps(mine, ensure_ascii=False)
        ok = all(c.get("transport") and c["transport"].get("request", {}).get("messages")
                 and (c["transport"].get("outcome") == "response" and c["transport"].get("response")
                      or c["transport"].get("outcome") == "exception") for c in mine) and not any(m in text for m in SECRET_MARKERS)
        res["records"] = {**_st(ok, len(mine) > 0), "observed": len(mine)}
        i_end = next((i for i, e in enumerate(ev) if e["event_type"] == "task_ended"), None)
        i_res = next((i for i, e in enumerate(ev) if e["event_type"] == "layout_restored"), None)
        ok = i_end is not None and i_res is not None and i_res > i_end
        if ok:
            e = ev[i_res]
            init = {o["object_id"]: o["position_m"] for o in lays[r["layout"]]["objects"]}
            ok = all(e["after"][k]["position_m"] == v for k, v in init.items()) and bool(e.get("before")) and e.get("learning") == "none"
            between = ev[i_end + 1:i_res + 1]
            ok = ok and not any(x["event_type"] in ("distance_evidence_added", "learning_updated", "evidence_recorded", "distance_retracted")
                                for x in between)
        res["restore"] = _st(ok, i_end is not None)
        per = [c for c in mine if c["ledger"]["role"] == "persona_user"]
        p1 = [c for c in per if c["ledger"]["dialog"].endswith("/task1")]
        p2 = [c for c in per if c["ledger"]["dialog"].endswith("/task2")]
        res["persona_carry"] = _st(bool(p1 and p2) and len(p2[0]["transport"]["request"]["messages"]) > len(p1[-1]["transport"]["request"]["messages"]),
                                   bool(p1 and p2))
        if cond == "history_llm":
            h2 = [c for c in mine if c["ledger"]["role"] == "history_selector" and c["ledger"]["dialog"].endswith("/task2")]
            t1_utt = {d["text"] for d in state["dialogue"][: next((k for k, d in enumerate(state["dialogue"]) if "配置課題を終了" in d["text"]), 0)]
                      if d["role"] == "user"}
            hist = json.loads(h2[0]["transport"]["request"]["messages"][-1]["content"])["dialogue_history"] if h2 else []
            res["history_carry"] = _st(bool(t1_utt & {d["text"] for d in hist if d.get("role") == "user"}), bool(h2 and t1_utt))
        if cond == "context_memory_llm":
            m1 = [c for c in mine if c["ledger"]["role"] == "history_selector" and c["ledger"]["dialog"].endswith("/task1")]
            m2 = [c for c in mine if c["ledger"]["role"] == "history_selector" and c["ledger"]["dialog"].endswith("/task2")]
            ok = False
            if m1 and m2:
                last = json.loads(m1[-1]["transport"]["response"]["choices"][0]["message"]["content"]).get("memory")
                first = json.loads(m2[0]["transport"]["request"]["messages"][-1]["content"]).get("memory")
                ok = last == first
            res["memory_carry"] = _st(ok, bool(m1 and m2))
        dist = state["distance"]
        t1ev = [e for e in dist["evidence"] if e["task_id"] == "t001"]
        res["scope_expiry"] = {**_st(all((e["status"] in ("task_ended", "retracted", "superseded") if e["scope"]["kind"] != "general"
                                         else e["status"] in ("active", "retracted", "superseded")) for e in t1ev), len(t1ev) > 0),
                               "observed": len(t1ev), "observed_non_general": sum(e["scope"]["kind"] != "general" for e in t1ev)}
        presented = {e["proposal_id"]: e for e in ev if e["event_type"] == "proposal_presented"}
        trees = {o["object_id"] for o in lays[r["layout"]]["objects"] if o["type_id"] == "tree"}
        idm = all(e["evaluated_proposal_id"] in presented and e["target_object_id"] in presented[e["evaluated_proposal_id"]]["changed_object_ids"]
                  and e["reference_object_id"] in trees for e in dist["evidence"])
        utt = {e["request_id"]: e.get("utterance") for e in ev if e["event_type"] == "utterance_received"}
        n_opp = 0
        for tag in ("task1", "task2"):
            rid = r.get(f"{tag}_opportunity_request_id")
            if rid:
                n_opp += 1
                idm = idm and utt.get(rid) == r.get(f"{tag}_opportunity_utterance")
        res["id_mapping"] = {**_st(idm, len(dist["evidence"]) + n_opp > 0), "observed": len(dist["evidence"]) + n_opp,
                             "observed_evidence": len(dist["evidence"]), "observed_opportunities": n_opp}
        res["evidence_not_current"] = sum(1 for e in dist["evidence"] if not e.get("evaluated_is_current"))   # 人が読む（古い案への評価）
        keys = [k for k in res if isinstance(res[k], dict)]
        sts = [res[k]["status"] for k in keys]
        res["verdict"] = "fail" if "fail" in sts else ("incomplete_observation" if "not_observed" in sts else "pass")
        res["not_observed"] = [k for k in keys if res[k]["status"] == "not_observed"]
        res["pass"] = res["verdict"] == "pass"
        out.append(res)
    conds = {x["condition"] for x in out}
    checks = sorted({k for x in out for k in x if isinstance(x[k], dict)})
    per_check = {k: {"dialogs_applicable": sum(1 for x in out if k in x),
                     "pass": sum(1 for x in out if k in x and x[k]["status"] == "pass"),
                     "fail": sum(1 for x in out if k in x and x[k]["status"] == "fail"),
                     "not_observed": sum(1 for x in out if k in x and x[k]["status"] == "not_observed"),
                     "observed_items": sum(x[k]["observed"] for x in out if k in x)} for k in checks}
    four = conds >= {"no_preference", "distance_S", "history_llm", "context_memory_llm"}
    verdicts = [x["verdict"] for x in out]
    overall = "fail" if (not out or "fail" in verdicts or not four) else ("incomplete_observation" if "incomplete_observation" in verdicts else "pass")
    summary = {"version": VERSION, "run": str(run), "dialogs": len(out), "excluded_rows": view["excluded_rows"],
               "start_blocked_pre_send": view["start_blocked"], "conditions": sorted(conds), "all_four_conditions": four,
               "verdict": overall, "pass": overall == "pass", "per_check": per_check, "dialog_checks": out,
               "note": "技術経路だけの検査。効果の大小・初回案の適合では進行を決めない。not_observed は『検査対象が記録されなかった』で、経路確認済みではない"}
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--layout-seed", type=int, default=101)
    a = ap.parse_args(argv)
    s = check(a.run, a.layout_seed)
    (Path(a.run) / "c0_check.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in s.items() if k != "dialog_checks"}, ensure_ascii=False))
    return s


if __name__ == "__main__":
    main()
