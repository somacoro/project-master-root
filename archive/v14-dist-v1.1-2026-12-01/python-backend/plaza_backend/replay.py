"""同じ採用記録を各学習器へ再生して比較する（T24）。

使い方: python3 -m plaza_backend.replay data/sessions/<session_id> [--out result.json]
保存済みの learning_inputs（採用ごとの Δf とその時点の根拠）だけを使い、LLM・Unity は不要。
"""
import argparse
import json
from pathlib import Path

from .learners import replay


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session_dir")
    ap.add_argument("--out")
    a = ap.parse_args()
    saved = json.loads((Path(a.session_dir) / "committed_scene.json").read_text(encoding="utf-8"))
    pref = saved["preference_state"]
    fids = list(next(iter(pref["learners"].values()))["weights"])
    res = replay(pref["learning_inputs"], fids, pref["learner_settings"])
    print(f"feature_set_version={pref['feature_set_version']}  採用episode数={len(pref['learning_inputs'])}")
    print("episode  relation                 " + "  ".join(f"{lid:>24}" for lid in res))
    for i, inp in enumerate(pref["learning_inputs"]):
        cells = []
        for lid in res:
            au = res[lid]["trace"][i]
            cells.append(" ".join(f"{k[:5]}={au['weights_after'][k]:+.3f}" for k in fids))
        print(f"{inp['episode_id']:8} {inp['relation_id']:24} " + "  ".join(f"{c:>24}" for c in cells))
    for lid, r in res.items():
        live = pref["learners"].get(lid, {}).get("weights")
        same = live is not None and all(abs(live[k] - r["weights"][k]) < 1e-12 for k in fids)
        print(f"{lid}: final={ {k: round(v, 4) for k, v in r['weights'].items()} }  live一致={same}")
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
