"""C0（開発用の疎通）の技術経路の検査。版: dist-c0-check-v1（2026-12-02、凍結の対象）。効果の大小は見ない。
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

VERSION = "dist-c0-check-v1"
SECRET_MARKERS = ("Authorization", "Bearer ", "\"api_key\"")


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")] if Path(p).exists() else []


def check(run, layout_seed):
    run = Path(run)
    rows = list(csv.DictReader(open(run / "dialogs.csv", encoding="utf-8-sig")))
    calls = _jsonl(run / "record" / "api_calls.jsonl")
    lays = {s["scene_id"]: s for s in dist_sim.layouts(layout_seed, 20)}
    out = []
    for r in rows:
        did, sid, cond = r["dialog_id"], r["session_id"], r["condition"]
        ev = _jsonl(run / "sessions" / sid / "events.jsonl")
        state = json.loads((run / "sessions" / sid / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]
        mine = [c for c in calls if str((c.get("ledger") or {}).get("dialog", "")).startswith(did + "/")]
        res = {"dialog_id": did, "condition": cond}
        res["two_tasks"] = r.get("technical_failure") == "0" and r.get("task2_stop") not in ("not_started", "", None)
        text = json.dumps(mine, ensure_ascii=False)
        res["records"] = bool(mine) and all(c.get("transport") and c["transport"].get("request", {}).get("messages")
                                            and (c["transport"].get("outcome") == "response" and c["transport"].get("response")
                                                 or c["transport"].get("outcome") == "exception") for c in mine) \
            and not any(m in text for m in SECRET_MARKERS)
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
        res["restore"] = ok
        per = [c for c in mine if c["ledger"]["role"] == "persona_user"]
        p1 = [c for c in per if c["ledger"]["dialog"].endswith("/task1")]
        p2 = [c for c in per if c["ledger"]["dialog"].endswith("/task2")]
        res["persona_carry"] = bool(p1 and p2) and len(p2[0]["transport"]["request"]["messages"]) > len(p1[-1]["transport"]["request"]["messages"])
        if cond == "history_llm":
            h2 = [c for c in mine if c["ledger"]["role"] == "history_selector" and c["ledger"]["dialog"].endswith("/task2")]
            t1_utt = {d["text"] for d in state["dialogue"][: next((k for k, d in enumerate(state["dialogue"]) if "配置課題を終了" in d["text"]), 0)]
                      if d["role"] == "user"}
            hist = json.loads(h2[0]["transport"]["request"]["messages"][-1]["content"])["dialogue_history"] if h2 else []
            res["history_carry"] = bool(h2) and bool(t1_utt & {d["text"] for d in hist if d.get("role") == "user"})
        if cond == "context_memory_llm":
            m1 = [c for c in mine if c["ledger"]["role"] == "history_selector" and c["ledger"]["dialog"].endswith("/task1")]
            m2 = [c for c in mine if c["ledger"]["role"] == "history_selector" and c["ledger"]["dialog"].endswith("/task2")]
            if m1 and m2:
                last = json.loads(m1[-1]["transport"]["response"]["choices"][0]["message"]["content"]).get("memory")
                first = json.loads(m2[0]["transport"]["request"]["messages"][-1]["content"]).get("memory")
                res["memory_carry"] = last == first
            else:
                res["memory_carry"] = False
        dist = state["distance"]
        res["scope_expiry"] = all(
            (e["status"] in ("task_ended", "retracted", "superseded") if e["scope"]["kind"] != "general" else e["status"] in ("active", "retracted", "superseded"))
            for e in dist["evidence"] if e["task_id"] == "t001")
        presented = {e["proposal_id"]: e for e in ev if e["event_type"] == "proposal_presented"}
        trees = {o["object_id"] for o in lays[r["layout"]]["objects"] if o["type_id"] == "tree"}
        idm = all(e["evaluated_proposal_id"] in presented and e["target_object_id"] in presented[e["evaluated_proposal_id"]]["changed_object_ids"]
                  and e["reference_object_id"] in trees for e in dist["evidence"])
        utt = {e["request_id"]: e.get("utterance") for e in ev if e["event_type"] == "utterance_received"}
        for tag in ("task1", "task2"):
            rid = r.get(f"{tag}_opportunity_request_id")
            if rid:
                idm = idm and utt.get(rid) == r.get(f"{tag}_opportunity_utterance")
        res["id_mapping"] = idm
        res["evidence_not_current"] = sum(1 for e in dist["evidence"] if not e.get("evaluated_is_current"))   # 人が読む（古い案への評価）
        keys = [k for k in res if k not in ("dialog_id", "condition", "evidence_not_current")]
        res["pass"] = all(res[k] for k in keys)
        out.append(res)
    conds = {x["condition"] for x in out}
    summary = {"version": VERSION, "run": str(run), "dialogs": len(out), "conditions": sorted(conds),
               "all_four_conditions": conds >= {"no_preference", "distance_S", "history_llm", "context_memory_llm"},
               "pass": bool(out) and all(x["pass"] for x in out) and conds >= {"no_preference", "distance_S", "history_llm", "context_memory_llm"},
               "dialog_checks": out,
               "note": "技術経路だけの検査。効果の大小・初回案の適合では進行を決めない"}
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
