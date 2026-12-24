"""pw-dev-v28 V28-7 の補助: 本比較の B の保存した候補表（40 件）を読み、結果書§8 の数を出す。送信しない。新しい候補・採点は作らず、保存した値だけを使う。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_tables.py          （候補表の読み取り）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_tables.py later    （後の発話の読みのうち、芝生の読み違いの件数）

  weights   … 重みが項目の間で等しいか（全ての表・人物）
  rules     … 規則①と②の最初の候補が同じか
  blocked   … ある人の項目の満足度を、選ばれた案より上げる候補の数と、その中で最も上位の候補の未達の条件・F＋M
  swap      … 1×5 の 2 反復の第 1 案で、Y の『通り抜けを保つ』条件 1 つを未達数に加える・外すと、最初の候補がどう変わるか（同じ初期配置からの同じ候補集合）
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_eval as EV  # noqa: E402

sys.argv = _ARGV
P = list(EV.PERSONS)
RD = M.OUT28 / "runs" / "nd28-main-20261223a"
B_DIALOGUES = ("N1x3_r1", "N1x5_r1", "N1x3_r2", "N1x5_r2")
LOOK = {"N1x5_r1": [("Y", "surf_paved")], "N1x5_r2": [("X", "lawn_area")], "N1x3_r1": [("X", "surf_paved"), ("Y", "social_spots")], "N1x3_r2": [("X", "surf_paved")]}


def sat(t, c, p, j):
    return t["rows"][c][5 + len(P) + P.index(p)][j]


def one(job):
    """1 つの表の読み取り。"""
    d, k = job
    nid = f"P{k:03d}"
    t = EV.MT28.load28(RD, d, "B", nid)
    t2, ch, rows = t["table28"], t["chosen"], t["rows"]
    out = {"dialogue": d, "attempt": nid, "n_candidates": len(rows), "weights": t["weights"], "uniform": all(max(w.values()) - min(w.values()) < 1e-9 for w in t["weights"].values() if w), "rule1": t2["chosen_rule1"], "rule2": ch, "same_choice": t2["chosen_rule1"] == ch, "blocked": []}
    for p, it in LOOK[d]:
        if it not in t["items"][p]:
            out["blocked"].append({"person": p, "item": it, "why": "この時点の項目にない"})
            continue
        j = t["items"][p].index(it)
        up = [c for c in rows if sat(t, c, p, j) > sat(t, ch, p, j) + 1e-9]
        r = {"person": p, "item": it, "chosen_satisfaction": sat(t, ch, p, j), "n_higher": len(up)}
        if up:
            b = min(up, key=lambda c: rows[c][4])
            r.update(best_rank=rows[b][4], best_unmet_rule2=t2["extra"][b][1], best_total=rows[b][2], chosen_total=rows[ch][2], best_total_is_smaller=rows[b][2] < rows[ch][2],
                     best_unmet=[f"{z['person']}:{z['item']}:{z.get('origin28') or z['source']}" for z, m in zip(t2["conditions"], t2["extra"][b][6]) if m == "0" and z.get("ranking28", True)], n_higher_all_met=sum(1 for c in up if t2["extra"][c][1] == 0))
        out["blocked"].append(r)
    return out


def swap():
    a, b = (EV.MT28.load28(RD, d, "B", "P001") for d in ("N1x5_r1", "N1x5_r2"))
    j = [i for i, z in enumerate(b["table28"]["conditions"]) if z["item"] == "route_center_through"]
    assert len(j) == 1 and not any(z["item"] == "route_center_through" for z in a["table28"]["conditions"])
    miss = {c: b["table28"]["extra"][c][6][j[0]] == "0" for c in b["rows"]}

    def first(t, delta):
        e, rows = t["table28"]["extra"], t["rows"]
        c = min(rows, key=lambda c: (rows[c][0], e[c][1] + delta * miss[c], rows[c][2], rows[c][3], rows[c][4]))
        return {"cand_id": c, "ops": e[c][7], "total": rows[c][2], "rank_in_table": rows[c][4]}
    z = b["table28"]["conditions"][j[0]]
    return {"same_candidate_set": a["phys"] == b["phys"] and set(a["rows"]) == set(b["rows"]), "n_candidates": len(a["rows"]), "condition": {q: z.get(q) for q in ("person", "item", "utterance_id", "origin28", "key")}, "n_not_meeting": sum(miss.values()),
            "N1x5_r1": {"saved_choice": a["chosen"], "as_saved": first(a, 0), "with_condition_added": first(a, 1)}, "N1x5_r2": {"saved_choice": b["chosen"], "as_saved": first(b, 0), "with_condition_removed": first(b, -1)},
            "note": "第 1 案の 1 手だけの計算。その後の対話がどうなるかは分からない"}


def later():
    """語の規則が芝生を『増やす』希望と読んだ件のうち、芝生を求める節がない件を数える。元の評価（main_eval.json）は変えない。"""
    import re
    from collections import Counter
    src = M.RUN28 / "v7" / "main_eval.json"
    ev = M.V.load(src)
    text = {(n, u["utterance_id"]): u["text"] or "" for n, x in ev["dialogues"].items() for u in x["utterances"]}
    avoid = re.compile(r"芝生(?:の上)?(?:を|に|へ)(?:通ら|入ら|踏ま|横切ら)|芝生の(?:脇|東隣|南)")
    ask = re.compile(r"(つくり|作り|つくって|作って|広げ|設け|変えて|にして)")
    keep = re.compile(r"残|保|今の|生か|活か|いいですね")
    rows, cnt = [], Counter()
    for w in ev["later_wishes"]:
        if w["item"] != "lawn_area" or w["act"] != "add":
            continue
        cl = [c for c in re.split(r"[。、]", text[(w["dialogue"], w["utterance_id"])]) if "芝生" in c and not avoid.search(c)]
        asked = [c for c in cl if ask.search(c) and not keep.search(c)]
        rows.append({q: w[q] for q in ("dialogue", "utterance_id", "person", "result")} | {"asks_for_lawn": bool(asked), "clause": (asked or [""])[0]})
        cnt[(w["dialogue"], w["person"], w["result"], bool(asked))] += 1
    tab = {}
    for (d, p, res, ok), n in sorted(cnt.items()):
        tab.setdefault(f"{d}|{p}", {}).setdefault(res, {"asks_for_lawn": 0, "misread": 0})["asks_for_lawn" if ok else "misread"] += n
    un = [r for r in rows if r["result"] == "未達"]
    out = {"run_id": M.RUN_ID, "kind": "later_reading_check（後の発話の読みの点検。芝生の追加だけ）", "saved_at": M.now(), "source_sha256": M.V.file_sha(src), "n_lawn_add": len(rows), "n_unmet": len(un), "n_unmet_misread": sum(not r["asks_for_lawn"] for r in un),
           "by_dialogue_person": tab, "rows": rows, "note": "他の項目の読みは 1 件ずつ点検していない。評価の仕様にある後の発話の読みの補正（later_readings）は未実施"}
    M.check_normal(json.dumps(out, ensure_ascii=False), "later_reading_check", "later_reading_check_v28.json")
    p = EV.next_free(M.RUN28 / "v7" / "later_reading_check_v28.json")
    M.V.jdump(p, out)
    print(M.rel_root(p), out["n_lawn_add"], out["n_unmet"], out["n_unmet_misread"], json.dumps(tab, ensure_ascii=False))


def main():
    if "later" in sys.argv[1:]:
        return later()
    jobs = [(d, k) for d in B_DIALOGUES for k in range(1, 11)]
    with ProcessPoolExecutor(int(os.environ.get("PW28_PROCS") or 4)) as ex:
        rows = list(ex.map(one, jobs))
    sw = swap()
    out = {"run_id": M.RUN_ID, "kind": "table_reading（B の保存した候補表の読み取り）", "saved_at": M.now(), "n_tables": len(rows), "n_uniform": sum(r["uniform"] for r in rows), "n_same_choice_rule1_rule2": sum(r["same_choice"] for r in rows),
           "different_by_dialogue": {d: sum(1 for r in rows if r["dialogue"] == d and not r["same_choice"]) for d in B_DIALOGUES}, "swap": sw, "tables": rows}
    M.check_normal(json.dumps(out, ensure_ascii=False), "table_reading", "table_reading_v28.json")
    p = EV.next_free(M.RUN28 / "v7" / "table_reading_v28.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    M.V.jdump(p, out)
    print(M.rel_root(p), {k: out[k] for k in ("n_tables", "n_uniform", "n_same_choice_rule1_rule2", "different_by_dialogue")})
    print(json.dumps(sw, ensure_ascii=False)[:1500])
    for r in rows:
        for b in r["blocked"]:
            print(r["dialogue"], r["attempt"], b["person"], b["item"], b.get("n_higher"), b.get("n_higher_all_met"), b.get("best_rank"), b.get("best_total"), b.get("chosen_total"), b.get("best_unmet"))


if __name__ == "__main__":
    main()
