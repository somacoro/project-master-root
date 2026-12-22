"""保存済みの v24 の FH 対話の基準案ごとに、参照候補集合（物理配置の一覧）を公開環境から列挙し直して一時領域に置く。評価側だけで使う。測定はしない。研究 API を使わない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v25_refs.py        （一時領域に済んだ集合があれば飛ばす）
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ（列挙の関数）
import spatial_step2_pw_v25_sim as SM  # noqa: E402

from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402
from plaza_backend.consensus_w24 import match24 as MT  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402

DIR = SM.M.TMP / "refs"


def wanted(st, st0):
    """試行ごとの（配置＋名指し）の鍵。同じ鍵の集合は一度だけ列挙する。"""
    props, need, by = {p["proposal_id"]: p for p in st["proposals"]}, {}, {}
    for i, a in enumerate(st["attempt_log"]):
        eb = MT.expected_base24(st, i)
        base = st0 if eb == "P000" else props[eb]["state"]
        named = EV22.named_public22(st["utterances"], eb, base, MT.rn(a["round"]))
        key = f"{state_key(SW.State.from_json(base))}|{','.join(named)}"
        need.setdefault(key, {"state": base, "first_base": eb, "named": named})
        by[a["proposal_id"]] = key
    return need, by


def load(key):
    p = DIR / f"{key.split('|')[0]}.json"
    return p


def main(procs=5):
    DIR.mkdir(parents=True, exist_ok=True)
    st, E = SM.source_state(), SM.EN.env21("CS2")
    need, _ = wanted(st, E["st0"])
    todo = {k: v for k, v in need.items() if not load(k).exists()}
    if todo:
        r = TR.reference_sets([(k, "CS2", v["state"], v["first_base"], v["named"], []) for k, v in todo.items()], procs, DIR / "parts")
        for k, x in r.items():
            q = {"key": k, "first_base": need[k]["first_base"], "named": need[k]["named"], "base_physical": MT.physical24(need[k]["state"]), "n": x["n"], "set_hash": x["set_hash"], "truncated": x["truncated"], "ids": x["ids"], "physical": x["physical"], "values": {}}
            p = load(k)
            p.with_suffix(".tmp").write_text(json.dumps(q), encoding="utf-8")
            p.with_suffix(".tmp").replace(p)
    print("reference sets ready:", len(need), "computed now:", len(todo))


if __name__ == "__main__":
    main()
