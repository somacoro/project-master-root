"""pw-dev-v30 の追加の確認（C1〜C4 の結果を見た後に足した。事後）。C5: 肯定だけの希望を、その時の量で足りているとみなした場合の第一候補。T: v28 の公開発話の語の走査。無送信。"""
import json, sys, datetime
from collections import Counter
from pathlib import Path
import spatial_step2_pw_v30_scan as S
import numpy as np
PW, RUN = S.PW, S.RUN
ADD = PW / "v30/protocol/posthoc_additions_v30.json"
COND = {"id": "B1", "at": None, "known": "C1〜C4 の結果（4 選択で、要求中の項目の利得が 0 だったこと）を見た後に足した",
  "what": "C5: 人物・親項目ごとに、その選択より前の発話での最後の扱いが肯定だけ（affirmation があり、同じ発話に + の希望・依頼がない）なら、満足度を min(s/基準案の s, 1) に置き換える（今の量で足りていて、減れば下がる）。基準案の s が 0 の項目・維持の項目はそのまま。重み・再要求 r・候補集合は保存値。12 選択を全て報告する",
  "why": "利得が要求中でない項目から生じたのが、優先関係の不足ではなく、満足が頭打ちにならない尺度によるのかを分ける",
  "not": "肯定を十分とみなす規則の提案ではない。肯定は十分の表明ではない。結果を見て式や対象を変えない"}


def add(c):
    d = json.load(open(ADD, encoding="utf-8")) if ADD.exists() else {"note": "事前条件を固定した後に足したこと・変えたこと", "entries": []}
    if not any(e["id"] == c["id"] for e in d["entries"]):
        d["entries"].append(dict(c, at=datetime.datetime.now().astimezone().isoformat(timespec="seconds")))
        ADD.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def c5():
    rows = []
    for d, (rid, name, title) in S.DLG.items():
        rd = PW / "v29/runs" / rid
        st = json.load(open(rd / f"states/{name}_B_state.json", encoding="utf-8"))
        ip = {u: json.loads(v["raw"]) if isinstance(v["raw"], str) else v["raw"] for u, v in st["iprime"].items()}
        for k in range(1, 7):
            nid = f"P{k:03d}"
            v = st["support_trace"][nid]["selection29"]["B"]
            a, m = S.MT.load29(rd, name, "B", nid)
            a = dict(a)
            ok, ids = a["geom"] == 0, m["cand_id"]
            ref, base = ids.index(v["chosen"]), int(np.where(a["n_edits"] == 0)[0][0])
            w = {q: v["persons"][q]["w"] for q in "XY"}
            last, now = {}, {}
            for r in range(k):
                for q in "XY":
                    by = {}
                    for e in ip[f"round{r}-{q}"]["evidence"]:
                        if e.get("item"):
                            t = "ask" if e["type"] in ("wish", "op_request") and e.get("direction") == "+" else "keep" if e.get("direction") == "maintain" or e["type"] == "retain_part" else "aff" if e["type"] == "affirmation" else None
                            if t:
                                by.setdefault("seats" if e["item"] == "bench_count" else e["item"], set()).add(t)
                    for p, ts in by.items():
                        last[q, p] = "ask" if "ask" in ts else "keep" if "keep" in ts else "aff"
                    if r == k - 1:
                        now[q] = {p for p, ts in by.items() if "ask" in ts}
            orig, cap = {}, []
            for q in "XY":
                for p in w[q]:
                    s = orig[q, p] = a[f"s:{q}|{p}"]
                    if last.get((q, p)) == "aff" and s[base] > 1e-9:
                        a[f"s:{q}|{p}"] = np.minimum(s / s[base], 1.0)
                        cap.append(f"{q}|{p}")
            i, _, _ = S.rank_first(a, ok, w)
            ops = lambda x: [o.get("variant") or f"{o['op']}:{o.get('type') or o.get('id')}@{o.get('slot') or ''}" for o in m["ops"][x]]  # noqa: E731
            ask = lambda x: {f"{q}|{p}": [round(float(orig[q, p][base]), 4), round(float(orig[q, p][x]), 4)] for q in "XY" for p in w[q] if p in now[q] and abs(orig[q, p][x] - orig[q, p][base]) > 1e-9}  # noqa: E731
            rows.append({"dialogue": d, "title": title, "proposal": nid, "capped": cap, "changed": i != ref, "ref": [ids[ref], ops(ref), ask(ref)], "new": [ids[i], ops(i), ask(i)],
                         "down": {f"{q}|{p}": [round(float(orig[q, p][base]), 4), round(float(orig[q, p][i]), 4)] for q in "XY" for p in w[q] if orig[q, p][i] < orig[q, p][base] - 1e-9}})
            print(d, nid, "上限をかけた", cap, "変化", i != ref, "\n   元", ops(ref), ask(ref), "\n   新", ops(i), ask(i), "下がる", rows[-1]["down"])
    return rows


def scan28():
    pre = json.load(open(PW / "v30/protocol/prereg_stage1_v30.json", encoding="utf-8"))["text_scan_v28"]["words"]
    out, n = [], 0
    for f in sorted((PW / "v28/runs").glob("nd28-*/states/*_state.json")):
        if "checkpoint" in f.name:
            continue
        st = json.load(open(f, encoding="utf-8"))
        for u in st["utterances"]:
            if not u.get("text"):
                continue
            n += 1
            hit = [x for x in pre if x in u["text"]]
            if hit:
                out.append({"run": f.parents[1].name, "dialogue": f.name.replace("_state.json", ""), "utterance": u["utterance_id"], "words": hit, "text": u["text"]})
    return {"n_utterances": n, "n_hit": len(out), "hits": out}


if __name__ == "__main__":
    add(COND)
    r5 = c5()
    t = scan28()
    for nm, o in (("c5_v30.json", r5), ("scan28_v30.json", t)):
        f = RUN / "s2" / nm
        assert not f.exists()
        f.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(t["n_utterances"], t["n_hit"], Counter(w for h in t["hits"] for w in h["words"]))
