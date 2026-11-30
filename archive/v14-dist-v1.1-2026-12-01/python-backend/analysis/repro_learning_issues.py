"""研究上の懸念の再現（現方式は変更しない。分析専用）。

各記録を使用中 no_update のセッションで1回実行し（提案は学習方式に依存しない）、
採用記録を no_separation / explicit_retained_delta(guard on, 既定) / explicit(guard off, 別設定) へ再生する。
発話ごとの状態（距離・特徴値・Δf・重み・根拠状態・episode）を CSV に出す。

使い方: cd python-backend && python3 analysis/repro_learning_issues.py [--out ../doc/research/repro_2026-11-21]
"""
import argparse
import copy
import csv
import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import load_config            # noqa: E402
from plaza_backend.features import FeatureRegistry       # noqa: E402
from plaza_backend.learners import replay                # noqa: E402
from plaza_backend.planner import Planner                # noqa: E402
from plaza_backend.interpreter import MockInterpreter    # noqa: E402
from plaza_backend.session import SessionService         # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "doc" / "examples" / "scene.example.json"
B1 = ["bench-001"]
APPROACH, RETREAT = ("このベンチを木へ近づけて", B1), ("このベンチを木から離して", B1)

RECORDS = [
    {"id": "R1", "title": "同じ配置へ戻る往復（理由の明言なし）",
     "steps": [("木陰が好き", [])] + [APPROACH, RETREAT] * 3 + [APPROACH]},
    {"id": "R2", "title": "一時的な要求で離し、元へ戻す",
     "steps": [("木陰が好き", []), APPROACH, ("今日は一時的に木から離して", B1), APPROACH,
               ("今日は一時的に木から離して", B1), APPROACH]},
    {"id": "R3", "title": "近づけすぎた後の「少し離して」訂正",
     "steps": [("木陰が好き", []), APPROACH, APPROACH, APPROACH, ("少し木から離して", B1), ("少し木から離して", B1)]},
    {"id": "R4", "title": "明示的な好み変更の後に離す・戻す",
     "steps": [("木陰が好き", []), APPROACH, ("やっぱり木から離れて座る方が好き", []), RETREAT, RETREAT,
               APPROACH, RETREAT]},
]
VARIANTS = ["no_separation", "explicit_retained_delta", "explicit_guard_off"]


def nearest_tree(scene, oid):
    o = next(o for o in scene["objects"] if o["object_id"] == oid)
    trees = [t for t in scene["objects"] if t["type_id"] == "tree"]
    return min(math.hypot(o["position_m"]["x"] - t["position_m"]["x"], o["position_m"]["z"] - t["position_m"]["z"])
               for t in trees)


def run_record(cfg, rec):
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(cfg, tmp)
        sid = svc.create_session(json.loads(EXAMPLE.read_text(encoding="utf-8")), learner_id="no_update")["session_id"]
        rows = []
        for i, (text, sel) in enumerate(rec["steps"]):
            st = svc.state(sid)
            d0 = nearest_tree(st["scene"], "bench-001")
            r = svc.propose(sid, {"base_scene_revision": st["scene"]["scene_revision"], "utterance": text,
                                  "selected_ids": sel})
            accepted = False
            if r["status"] == "proposed":
                svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})
                accepted = True
            st2 = svc.state(sid)
            pref = st2["preference_state"]
            rows.append({
                "record": rec["id"], "step": i, "utterance": text, "status": r["status"],
                "error_code": (r.get("error") or {}).get("code", ""),
                "relation": (r.get("proposal") or {}).get("intent", {}).get("relation_id", ""),
                "notes": " / ".join(r.get("interpretation_notes", [])),
                "accepted": accepted, "accepted_index": len(pref["learning_inputs"]) if accepted else "",
                "episode": (pref["learning_inputs"][-1]["episode_id"] if accepted else
                            (pref["current_episode"] or {}).get("episode_id", "")),
                "d_bench001_before_m": round(d0, 3), "d_bench001_after_m": round(nearest_tree(st2["scene"], "bench-001"), 3),
                "shade_after": round(st2["features"]["values_by_id"]["shade_proximity"], 4),
                "evidence": " ".join(f"{e['evidence_id']}:{e['feature_id'][:5]}{e['polarity']:+d}:{e['status']}"
                                     for e in pref["evidence"]),
            })
        inputs = pref["learning_inputs"]
        settings = pref["learner_settings"]
    fids = list(inputs[0]["delta_f"]) if inputs else ["shade_proximity", "central_openness"]
    off = copy.deepcopy(settings)
    off["direction_guard"] = False
    res = replay(inputs, fids, settings, ["no_separation", "explicit_retained_delta"])
    res["explicit_guard_off"] = replay(inputs, fids, off, ["explicit_retained_delta"])["explicit_retained_delta"]
    w = {v: 0.0 for v in VARIANTS}
    for row in rows:
        k = row["accepted_index"]
        if k != "":
            inp = inputs[k - 1]
            row["df_shade"] = round(inp["delta_f"]["shade_proximity"], 4)
            au = res["explicit_retained_delta"]["trace"][k - 1]
            row["explicit_decisions"] = " | ".join(f"{d['evidence_id']}:{d['decision']}" for d in au["evidence_decisions"])
            for v in VARIANTS:
                w[v] = res[v]["trace"][k - 1]["weights_after"]["shade_proximity"]
        for v in VARIANTS:
            row[f"w_shade_{v}"] = round(w[v], 4)
    return rows, res, inputs


def followup_choice(cfg, weights):
    """B側の影響: 学習後の重みで bench-002「動かして」がどの距離を選ぶか（初期配置、planner 単体）。"""
    reg = FeatureRegistry(cfg)
    scene = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    from plaza_backend.scene import normalize_scene
    from plaza_backend.config import load_catalog
    scene = normalize_scene(scene, load_catalog(cfg))
    edit = MockInterpreter(cfg).interpret(scene, "このベンチを動かして", ["bench-002"])["edit"]
    ranked, _, _ = Planner(cfg, reg).plan(scene, edit, weights)
    best = ranked[0]
    return {"d_bench002_m": round(nearest_tree(best["scene"], "bench-002"), 3), "moved_m": round(best["moved_m"], 3),
            "label": best["label"], "score": round(best["score"], 5)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "doc" / "research" / "repro_2026-11-21"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    all_rows, finals = [], []
    for rec in RECORDS:
        rows, res, inputs = run_record(cfg, rec)
        all_rows += rows
        for v in VARIANTS:
            ws = res[v]["weights"]
            finals.append({"record": rec["id"], "title": rec["title"], "variant": v,
                           "accepted": len(inputs), "w_shade_final": round(ws["shade_proximity"], 4),
                           "w_central_final": round(ws["central_openness"], 4),
                           **{f"followup_{k}": val for k, val in followup_choice(cfg, ws).items()}})
    # 特徴の形: 距離 d と木陰近接度（1ベンチ分）
    shape = [{"d_m": d / 4, "shade_score": round(math.exp(-((d / 4 - 2.5) ** 2) / 2), 4)} for d in range(0, 41)]
    for name, rows in (("steps.csv", all_rows), ("finals.csv", finals), ("shade_shape.csv", shape)):
        keys = []
        for r in rows:
            keys += [k for k in r if k not in keys]
        with open(out / name, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    (out / "meta.json").write_text(json.dumps({
        "config_version": cfg["config_version"], "feature_set_version": cfg["features"]["feature_set_version"],
        "interpreter_id": cfg["interpreter"]["id"], "records": [{k: r[k] for k in ("id", "title")} for r in RECORDS],
        "note": "記録は no_update セッションで作成（提案は最小変更）。重みは同じ採用記録の再生。followup は初期配置で planner 単体。"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
