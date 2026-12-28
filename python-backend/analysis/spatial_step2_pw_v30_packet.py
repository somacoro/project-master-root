"""pw-dev-v30: 意味判断の束を作る。公開発話・提示案の変更・公開の数値の差・物の位置だけを出す。方式名・抽出・採点・選択の理由・私的情報・発話の選択（受容など）は入れない。送信しない。"""
import json
from pathlib import Path
PW = Path(__file__).resolve().parents[2] / "doc/research/spatial_consensus/step2_v2/pref_weights"
SRC = {"D1": "v29/runs/nd29-d5-20261224a/states/N1x5_v29_B_state.json", "D2": "v29/runs/nd29-d3-20261224a/states/N1x3_v29_B_state.json"}
NAME = {"X": "α", "Y": "β"}


def diff(a, b):
    out = []
    for k, v in b.items():
        x, y = (a.get(k) or {}).get("value", 0.0) if a else 0.0, v["value"]
        if x != y:
            out.append(f"{v['label']} {x:g}→{y:g}{v['unit']}")
    return "、".join(out) or "数値の変化なし"


ls = ["# 意味判断の束（公開情報だけ）", "", "同じ巡の相手の発話は、本人には見えていない。各発話の根拠に使えるのは、それより上の巡と、直前に示した案まで。", ""]
rows = []
for d, rel in SRC.items():
    s = json.load(open(PW / rel, encoding="utf-8"))
    pr = {p["proposal_id"]: p for p in s["proposals"]}
    ls += [f"## 対話 {d}", ""]
    prev = None
    for r in range(0, 8):
        us = [u for u in s["utterances"] if u["round"] == r]
        if not us:
            continue
        about = us[0]["about"]
        if about in pr:
            p = pr[about]
            ls += [f"**{about}**　変更: {p['public_changes']}", f"　数値: {diff(prev, p['public_quantities'])}", ""]
            prev = p["public_quantities"]
        for u in sorted(us, key=lambda x: x["person"]):
            uid = f"{d}-{r}{NAME[u['person']]}"
            rows.append({"id": uid, "dialogue": d, "round": r, "person": NAME[u["person"]], "about": about, "text": u["text"], "src": u["utterance_id"]})
            ls += [f"- **{uid}**（{about} へ）　{u['text']}", ""]
out = PW / "v30/runs/pw-v30-20261224a/s1"
out.mkdir(parents=True, exist_ok=True)
(out / "packet.md").write_text("\n".join(ls), encoding="utf-8")
(out / "packet_index.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(rows))
print("\n".join(ls))
