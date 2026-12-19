"""pw-dev-v10 の事後補足（結果を見た後に足した集計。新規の研究 API 0 回）。

P002 の名指し ID の候補集合で、対象移動・西縁への接近・西縁の関係・南側のまとまり・全域 12 席の両立を数える（事後補足。既存の採点・結果は変えない）。"""
import sys, os, json, pickle, math, collections
sys.path.insert(0, "analysis"); sys.argv = ["x"]
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v10 as V10
sys.argv = sys.argv[:1]
from plaza_backend.consensus_w import candidates as CA, scene_w as SW
from plaza_backend.consensus_w9 import move9 as MV9
from plaza_backend.consensus_w10 import move10 as MV10
from plaza_backend.consensus_w7 import move7 as M7
V7, V9 = V10.V7, V10.V9
PKL = "/private/tmp/claude-501/s/285078672794/scratchpad/v8_work/cands10/8a801ce49a8d21130601cd7b77e242fd7ecfac200637f38c837b30ba9d0726b5.pkl"
did, k = "r2B", 2
cx = V7.context_at(did, k)
base_state = SW.State.from_json(cx["props"]["P002"]["state"])
src = "work cache"
if os.path.exists(PKL):
    cands, meta = pickle.load(open(PKL, "rb"))
else:
    src = "regenerated"
    cands, meta = V10.named_set(did, "P002", "P003", base_state, cx, ["bench#3"])
h = CA.candidate_set_hash(cands)
assert h == "a0994e5864b09735" and len(cands) == 5479, (h, len(cands))
scene, ev = cx["scene"], cx["ev"]
base = next(c for c in cands if c["n_edits"] == 0)
# 移動の依頼（G4-k02）を、統合条件と同じ記録から取る
rec = V10.run10(did, {"move": "relation", "dedup": "named_id"}, upto=2, event_source="reinterpret", select=False, with_cands=False)
from plaza_backend.consensus_w10.records10 import RecordStore10
from plaza_backend.consensus_w5.eventlog5 import EventLog5
st = RecordStore10(V10.PERSONS, V10.R.env()["settings"].get("store"))
for r in EventLog5.from_json(rec["event_log"]).rows: st.apply_event(r)
wish = next(w for w in MV10.wishes_from_store(st, "P002") if w.get("usable"))
south = V10.scope_of(cx, "南")
rows = []
for c in cands:
    ck = MV9.move_checks(scene, ev, base, c, wish)
    cl = MV10.cluster_id_safe(scene, ev, c, south, 3.5)
    rows.append({"cand_id": c["cand_id"], "physical_key": c["physical_key"], "ops": V10.ops_text(c), "n_edits": c["n_edits"], "n_add": sum(o["op"] == "add_object" for o in c["ops"]),
                 "moved": bool(ck["c2_moved"]), "to": ck.get("to_xz"), "to_slot": next((o.get("slot") for o in c["ops"] if o["op"] == "move_object" and o.get("id") == "bench#3"), None),
                 "closer": bool(ck.get("c3_closer")), "relation": bool(ck.get("c4_relation")), "edge_before": ck.get("edge_distance_ref_before_m"), "edge_after_ref": ck.get("edge_distance_ref_after_m"),
                 "cluster6": cl["max_seats"] >= 6, "cluster": cl["max_seats"], "cluster_ids": cl["groups"][0]["ids"] if cl["groups"] else [], "seats12": c["features"]["seats"] >= 12, "seats": c["features"]["seats"]})
def agg(pred):
    s = [r for r in rows if pred(r)]
    return {"n": len(s), "n_physical": len({r["physical_key"] for r in s}), "cand_ids": [r["cand_id"] for r in s]}
A = {
 "moved": agg(lambda r: r["moved"]),
 "moved_and_cluster6": agg(lambda r: r["moved"] and r["cluster6"]),
 "moved_and_cluster6_and_seats12": agg(lambda r: r["moved"] and r["cluster6"] and r["seats12"]),
 "moved_cluster6_seats12_closer": agg(lambda r: r["moved"] and r["cluster6"] and r["seats12"] and r["closer"]),
 "moved_cluster6_closer": agg(lambda r: r["moved"] and r["cluster6"] and r["closer"]),
 "closer": agg(lambda r: r["closer"]),
 "relation": agg(lambda r: r["relation"]),
 "relation_and_cluster6": agg(lambda r: r["relation"] and r["cluster6"]),
 "relation_and_seats12": agg(lambda r: r["relation"] and r["seats12"]),
 "cluster6": agg(lambda r: r["cluster6"]),
}
detail = [r for r in rows if r["moved"] and r["cluster6"]]
# 配置可能位置の制限: 西縁の関係を満たす置き場と、南側で既存ベンチから 3.5 m 以内の置き場
slots = scene.spec.get("slots") or []
b_objs = {o["id"]: o for o in base["state"]["objects"]}
south_b = [o for o in base["state"]["objects"] if o["type"] == "bench" and o["z"] < scene.H / 2]
rel_slots = [r["to_slot"] for r in rows if r["relation"]]
near = []
for s in slots:
    if s["z"] >= scene.H / 2: continue
    d = {o["id"]: round(math.hypot(s["x"] - o["x"], s["z"] - o["z"]), 3) for o in south_b}
    if any(v <= 3.5 for v in d.values()):
        near.append({"slot": s["id"], "x": s["x"], "z": s["z"], "dist_to_south_benches": d})
free_south = [s for s in slots if s["z"] < scene.H / 2 and not any(math.hypot(s["x"] - o["x"], s["z"] - o["z"]) < 0.01 for o in base["state"]["objects"] if o["type"] == "bench")]
near_free = [x for x in near if not any(v < 0.01 for v in x["dist_to_south_benches"].values())]
pairs = sorted({tuple(sorted((a["id"], b["id"]))) for a in free_south for b in free_south if a["id"] != b["id"] and math.hypot(a["x"] - b["x"], a["z"] - b["z"]) <= 3.5})
best_rel = max((r for r in rows if r["relation"]), key=lambda r: r["cluster"], default=None)
out = {"version": "pw-v10-p002-compat-v1", "kind": "posthoc（事後補足。事前条件・既存の採点・原結果は変えない）",
 "candidate_set": {"dialogue": did, "base": "P002", "named_ids": ["bench#3"], "set_hash": h, "n": len(cands), "n_physical_layouts": len({c["physical_key"] for c in cands}), "source": src, "cache_file": os.path.basename(PKL)},
 "definitions": {"moved": "候補の編集に bench#3 の移動がある（move9 の c2）", "closer": "参照案 P002 の芝生の西辺までの距離が 0.10 m 以上縮む（c3）",
                 "relation": "移動後の対象が利用可能・候補案の芝生の外・西辺まで 1.5 m 以内・最も近い辺が西（c4）", "cluster6": "南側（z < 20.75）の利用可能なベンチを中心間 3.5 m 以内で連結した群の席数の最大が 6 以上（move10.cluster_id_safe。候補自身の状態から）",
                 "seats12": "全域の座席 12 以上", "move_wish": {"utterance_id": wish["utterance_id"], "destination": wish["destination"]}},
 "counts": {k_: {kk: v[kk] for kk in ("n", "n_physical")} for k_, v in A.items()},
 "cand_ids": {k_: v["cand_ids"] for k_, v in A.items() if v["n"] <= 300},
 "moved_and_cluster6_detail": [{kk: r[kk] for kk in ("cand_id", "ops", "to_slot", "to", "edge_before", "edge_after_ref", "closer", "relation", "cluster", "cluster_ids", "seats", "seats12")} for r in detail],
 "slots": {"relation_slots": sorted(set(rel_slots)), "south_slots_within_3_5m_of_existing_south_benches": near, "south_benches_in_P002": [{"id": o["id"], "x": o["x"], "z": o["z"]} for o in south_b],
           "best_cluster_among_relation_candidates": None if best_rel is None else {kk: best_rel[kk] for kk in ("cand_id", "ops", "cluster", "cluster_ids", "seats")}},
 "slot_constraint": {"n_free_south_slots": len(free_south), "free_south_slots_within_3_5m_of_remaining_south_benches": near_free, "free_south_slot_pairs_within_3_5m": [list(x) for x in pairs]},
 "edit_limit": {"max_edits": V10.R.env()["settings"]["gen"].get("max_edits"), "note": "1 案の編集数の上限。移動 1＋増設 1 は上限内"},
 "reading": "西縁の関係を満たす置き場は K_T2 だけで（z が南北の中線より北）、移動すると対象は南側から外れる。南側に 6 席のまとまりを作るには、既存の南側のベンチから 3.5 m 以内の置き場に 1 台足す必要がある。下の slots で、その置き場と既存ベンチの距離を示す。候補集合にないことを、物理的な両立不能や編集数の上限だけの結果とは結論しない",
 "how_to_reproduce": "cd python-backend; PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v10_supplement.py（作業用の候補集合のキャッシュがなければ、旧版と同じ列挙で名指し ID の集合を作り直し、集合ハッシュを照合する）"}
OUT = V10.RUN10 / "supplement"; OUT.mkdir(exist_ok=True)
V10.jdump(OUT / "p002_compatibility.json", out)
print(json.dumps(out["counts"], ensure_ascii=False))
print(json.dumps(out["slots"]["relation_slots"]), json.dumps(out["slots"]["best_cluster_among_relation_candidates"], ensure_ascii=False))
print(json.dumps(out["slot_constraint"], ensure_ascii=False)[:900])
for r in detail: print(r["cand_id"], r["ops"], r["to_slot"], r["to"], r["edge_before"], r["edge_after_ref"], r["cluster"], r["cluster_ids"], r["seats"])
