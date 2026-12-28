"""pw-dev-v30: 固定した意味判断と、保存済みの I′ の応答を並べる（読むだけ）。送信しない。"""
import json
from pathlib import Path
PW = Path(__file__).resolve().parents[2] / "doc/research/spatial_consensus/step2_v2/pref_weights"
RUN = PW / "v30/runs/pw-v30-20261224a"
SRC = {"D1": "v29/runs/nd29-d5-20261224a/states/N1x5_v29_B_state.json", "D2": "v29/runs/nd29-d3-20261224a/states/N1x3_v29_B_state.json"}


def load():
    ann = json.load(open(RUN / "s1/annotation_v30.json", encoding="utf-8"))["items"]
    st = {k: json.load(open(PW / v, encoding="utf-8")) for k, v in SRC.items()}
    ev = {}
    for i, a in ann.items():
        r = st[a["dialogue"]]["iprime"][a["src"]]["raw"]
        r = json.loads(r) if isinstance(r, str) else r
        ev[i] = r["evidence"]
    return ann, st, ev


if __name__ == "__main__":
    ann, st, ev = load()
    for i in ann:
        print("##", i)
        for e in ev[i]:
            sc = e.get("scope") or {}
            print("  ", e["type"], e.get("item"), e.get("direction"), e.get("persistence"), sc.get("type"), ",".join(sc.get("labels") or []), sc.get("text") or "", "|", e["span"][:64], ("|CMP", e["comparison"]) if e.get("comparison") else "", e.get("topic") or "")
