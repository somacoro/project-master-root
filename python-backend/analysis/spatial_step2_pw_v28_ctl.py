"""pw-dev-v28: 採点の照合（記録の場所で測り直す。PH28-6）が、壊した表を見逃さないことの対照。無送信。予備の保存結果を読むだけで、表は書き換えない（写しを壊す）。
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28.py scorectl [--procs 4]
"""
import copy
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_eval as EV  # noqa: E402

V, MT = M.V, EV.MT
ATT = ("P004", "P010")


def cases(tab, rec):
    """名前 → (表, 記録, 期待)。"""
    out = {"C0 元のまま": (tab, rec, "不一致なし")}
    ch, nP = tab["chosen"], len(EV.PERSONS)
    y, ev = EV.PERSONS.index("Y"), tab["items"]["Y"].index("event_area")
    t = copy.deepcopy(tab)
    t["rows"][ch][5 + nP + y][ev] = round(t["rows"][ch][5 + nP + y][ev] + 0.01, 6)
    out["C1 選ばれた候補の満足度を 0.01 だけ変える"] = (t, rec, MT.NG)
    r = copy.deepcopy(rec)
    for x in r["Y"]:
        if x.get("item") == "event_area" and x.get("scope_key") == "geo:中央":
            x["scope_key"] = "site"
    out["C2 記録の場所を中央から広場全体へ替える"] = (tab, r, MT.NG)
    t = copy.deepcopy(tab)
    a, b = tab["items"]["X"].index("planted_trees"), tab["items"]["X"].index("seats_near_existing")
    for q in t["rows"].values():
        s = q[5 + nP + EV.PERSONS.index("X")]
        s[a], s[b] = s[b], s[a]
    out["C3 二つの項目の満足度の列を入れ替える"] = (t, rec, MT.NG)
    t = copy.deepcopy(tab)
    ex = t["table28"]["extra"][ch][7]
    i = next(i for i, o in enumerate(ex) if o.startswith("add_object|bench"))
    o = ex[i].split("|")
    ex[i] = "|".join([o[0], o[1], "K_T9" if o[2] != "K_T9" else "K_T5", o[3]])
    out["C4 選ばれた候補の置き場を別の場所に替える"] = (t, rec, MT.NG)
    return out


def cmd_scorectl(a):
    import spatial_step2_pw_v28_real as RE
    from multiprocessing import Pool
    d = RE.real_dir("pilot")
    st, E = EV.SM.state_of(d, "N1x3_p1", "B"), EV.EN.env21("CS2")
    props, res = {p["proposal_id"]: p for p in st["proposals"]}, {}
    with Pool(a.procs) as pool:
        for nid in ATT:
            i = next(i for i, x in enumerate(st["attempt_log"]) if x["proposal_id"] == nid)
            eb = MT.expected_base24(st, i)
            tab, rec = EV.MT28.load28(d, "N1x3_p1", "B", nid), st["support_trace"][nid]["records_export"]
            for name, (t, r, want) in cases(tab, rec).items():
                z = EV.scoring28(E, props[eb]["state"], t, r, {}, True, True, pool, a.procs)
                res[f"{nid} {name}"] = {"expected": want, "status": z["status"], "items_ng": [k for k, x in z["items"].items() if x["status"] == MT.NG], "items_unverifiable": [k for k, x in z["items"].items() if x["status"] == MT.UV], "n_checked": z["n_checked"], "n_rows": z["n_rows"],
                                        "n_physical_mismatch": z["n_physical_mismatch"], "ok": (z["status"] == MT.NG) == (want == MT.NG)}
    ok = {k: v["ok"] for k, v in res.items()}
    p = M.RUN28 / "v5" / "v5_scoring_control.json"
    out = {"kind": "scoring_check_control", "at": M.now(), "evaluator_sha16": M.file_sha16(EV.__file__), "control_sha16": M.file_sha16(__file__), "cases": res, "all_ok": all(ok.values())}
    import json
    M.check_normal(json.dumps(out, ensure_ascii=False), "v5_scoring_control", p.name)
    V.jdump(EV.next_free(p), out)
    for k, v in res.items():
        print("OK " if v["ok"] else "NG ", k, v["status"], v["items_ng"], v["items_unverifiable"], v["n_checked"], "/", v["n_rows"], v["n_physical_mismatch"])


COMMANDS = {"scorectl": cmd_scorectl}
