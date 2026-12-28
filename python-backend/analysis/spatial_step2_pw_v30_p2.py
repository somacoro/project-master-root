"""pw-dev-v30: 探り P2（譲歩の後に維持を言い直す）を、v29 の解釈・記録の経路に通し、評価の一覧だけを build29 と build30 で比べる。人工の応答。v29 のファイルは変えず、この処理の中だけで差し替える。無送信。"""
import json
import spatial_step2_pw_v30_probe as P
from plaza_backend.consensus_w30.criteria30 import build30
t, k = P.CASES["P2 譲歩の後に、維持を言い直す"]
out = {}
for n, f in (("v29", P.CR.build29), ("v30", build30)):
    old, P.CR.build29 = P.CR.build29, f
    try:
        for kk in (2, 3):
            s, _ = P.run(t, kk)
            v = P.view(s, "X", f"P{kk:03d}")
            out[f"{n} round{kk} の後"] = {"relief_if": [(c["item"], c["type"], [r["ev_id"] for r in c["relief_if"]]) for c in v["criteria"] if c.get("relief_if")], "active": [c["active"] for c in v["concessions"]], "lapsed": [c.get("lapsed") for c in v["concessions"]], "b": v["b"]}
    finally:
        P.CR.build29 = old
f = P.PW / "v30/runs/pw-v30-20261224a/s2/p2_v30.json"
assert not f.exists()
f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
