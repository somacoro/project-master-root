"""pw-dev-v13（前半）: 空間表現・編集権限・追加物体・候補生成の無送信の開発診断（新規の研究 API は使わない。送信 0 回）。

作業単位（中断・再開できる。状態は runs/<run>/progress.json、出力は単位ごとのフォルダ）:
  init         … 進捗の記録を作る（作業単位・依存・確認コマンド）
  b_registry   … H1-B: 種類の共通定義・権限・ID と由来・公開操作仕様・古い候補の拒否・v12 の回帰
  c_routes     … H1-C: 中央への到達と通過（人工の格子の正例・反例、v12 の保存例の数え直し）
  d_trees      … H1-D: 木の由来別の近傍席、保存／一部移植可の設定
  e_lawn_paving… H1-E: 芝生と舗装の両立（基準 30 通り、CS1、不足の時だけ小さな拡張）
  progress     … 作業単位の状態を表示する
屋根・ステージ・設置可能空間・計算量・屋根と交流の場は spatial_step2_pw_v13_objects.py、U10 と終了時の照合は同ファイルの u10・manifest。
条件は protocol/prereg_v13_first_half.json（計算の前に保存）。出力は doc/research/spatial_consensus/step2_v2/pref_weights/v13/runs/<run_id>/。v12 以前の保存先には書かない。
確定した出力は上書きしない（内容が変わる時は別の名前 *.rerunN.json で保存する）。
"""
import argparse
import copy
import datetime
import hashlib
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v6_r2 as R  # noqa: E402  （R2 の公開環境の定義を読むだけ。旧版の出力先には書かない）

sys.argv = _ARGV

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w2 import geo as G  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w9 import surface9 as SF9  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402
from plaza_backend.consensus_w12 import permissions12 as PM12  # noqa: E402
from plaza_backend.consensus_w13 import fhops13 as F13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as M13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402

OUT13 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v13"
OUT12 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v12"
RUN_ID = "pw-v13-20261220a"
RUN13 = OUT13 / "runs" / RUN_ID
PROGRESS = RUN13 / "progress.json"
PREREG = OUT13 / "protocol" / "prereg_v13_first_half.sha256"
VOLATILE = ("sec", "elapsed_sec", "saved_at", "timing", "peak_rss_mb", "version_key")
UNITS = [
    ("H1-0_protocol", "依頼の写し・開始時の記録・条件書", [], "python doc/research/spatial_consensus/step2_v2/pref_weights/v13/protocol/v13_protocol.py first_half（リポジトリの直下で）"),
    ("H1-A_materials", "境南の資料と現行機能の対応（表）", ["H1-0_protocol"], "（読み取り。方法・結果書の表）"),
    ("H1-B_registry_permissions", "種類の共通定義・権限・ID と由来・公開操作仕様", ["H1-0_protocol"], "python analysis/spatial_step2_pw_v13.py b_registry"),
    ("H1-C_routes", "中央への到達と通過", ["H1-B_registry_permissions"], "python analysis/spatial_step2_pw_v13.py c_routes"),
    ("H1-D_trees", "木の由来別の近傍席と保存／移植の設定", ["H1-B_registry_permissions"], "python analysis/spatial_step2_pw_v13.py d_trees"),
    ("H1-E_lawn_paving", "芝生と舗装の両立", ["H1-C_routes"], "python analysis/spatial_step2_pw_v13.py e_lawn_paving"),
    ("H1-F_roof", "仮設屋根（被覆・支柱・規則・判定の一致）", ["H1-B_registry_permissions"], "python analysis/spatial_step2_pw_v13_objects.py f_roof"),
    ("H1-G_stage", "ステージと中央の利用空間", ["H1-B_registry_permissions"], "python analysis/spatial_step2_pw_v13_objects.py g_stage"),
    ("H1-H_setup", "イベント時の設置可能空間", ["H1-B_registry_permissions"], "python analysis/spatial_step2_pw_v13_objects.py h_setup"),
    ("H1-I_generation_compute", "候補生成と計算量、CS0・CS1 の共通候補", ["H1-F_roof", "H1-G_stage"], "python analysis/spatial_step2_pw_v13_objects.py i_compute"),
    ("H1-J_roof_social", "屋根と交流の場（一巡と複数巡）", ["H1-F_roof"], "python analysis/spatial_step2_pw_v13_objects.py j_roof_social"),
    ("H1-K_verification", "単体テスト・旧版の回帰・U10・終了時の照合", ["H1-B_registry_permissions", "H1-C_routes", "H1-D_trees", "H1-E_lawn_paving", "H1-F_roof", "H1-G_stage", "H1-H_setup", "H1-I_generation_compute", "H1-J_roof_social"],
     "python -m unittest tests.test_spatial_step2_pw_w13; python analysis/spatial_step2_pw_v13_objects.py u10; python analysis/spatial_step2_pw_v13_objects.py manifest"),
]


def jdump(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")
    tmp.replace(p)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _dir_sha(d, pattern="*.py"):
    h = hashlib.sha256()
    for f in sorted(Path(d).glob(pattern)):
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:16]


def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0]


def version_key(analysis_files=()):
    """出力の再利用の判定に使う版の鍵。実装（consensus_w13）、依存（w12・w11・w10・w9・w7・w3・w2・w）、分析コード、条件書。"""
    pk = HERE.parent / "plaza_backend"
    return {"impl13": _dir_sha(pk / "consensus_w13"), "deps": {d: _dir_sha(pk / d) for d in ("consensus_w12", "consensus_w11", "consensus_w10", "consensus_w9", "consensus_w7", "consensus_w3", "consensus_w2", "consensus_w")},
            "analysis": {Path(f).name: file_sha(f)[:16] for f in analysis_files}, "prereg": prereg_sha()[:16]}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj):
    """確定した出力は上書きしない。同じ名前の出力があり内容（時間・版の鍵を除く）が同じなら残し、違えば *.rerunN.json に保存する。戻り値は保存先（run からの相対パス）と、扱い。"""
    p = RUN13 / rel
    if not p.exists():
        jdump(p, obj)
        return rel, "new"
    if B.canonical(_strip(load(p))) == B.canonical(_strip(json.loads(json.dumps(obj, ensure_ascii=False, default=B._default)))):
        return rel, "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            jdump(q, obj)
            return str(q.relative_to(RUN13)), "saved_as_rerun"
        if B.canonical(_strip(load(q))) == B.canonical(_strip(json.loads(json.dumps(obj, ensure_ascii=False, default=B._default)))):
            return str(q.relative_to(RUN13)), "same_as_saved"
        n += 1


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def progress_load():
    if PROGRESS.exists():
        return load(PROGRESS)
    return {"run_id": RUN_ID, "half": "first", "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo（未着手）・implementing（実装途中）・running（実行中）・done（完了）・failed（失敗）・held（保留）。done でも、版の鍵が今と違えば出力を再利用しない。"
                    "findings＝判定できたこと、unverified＝未確認事項、handoff＝後半へ引き継ぐ設計判断、resume＝再開位置と再開コマンド"}


def progress_update(unit, status=None, **info):
    """進捗の記録の更新（読み込み→変更→保存を、ロックファイルで排他にする。作業単位を並べて実行しても記録が壊れない）。"""
    import fcntl
    RUN13.mkdir(parents=True, exist_ok=True)
    with open(RUN13 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        u = d["units"].setdefault(unit, {"history": []})
        if status is not None:
            u["status"] = status
            u["history"].append({"at": now(), "status": status})
        u["updated_at"] = now()
        u.update(info)
        jdump(PROGRESS, d)
        fcntl.flock(lk, fcntl.LOCK_UN)


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v13_first_half.json units.{name}")
        u.setdefault("updated_at", now())
    d["order"] = [u[0] for u in UNITS]
    jdump(PROGRESS, d)
    print("progress initialised:", PROGRESS)


class Unit:
    def __init__(self, name, files=(__file__,), impl_files=(), implemented=None):
        self.name, self.files, self.impl_files, self.implemented = name, files, impl_files, implemented

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.findings, self.unverified, self.handoff, self.criteria = [], [], [], [], {}
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files), resume={"position": "この単位の最初から", "command": cmd},
                        changed_files=sorted(self.impl_files), implemented=self.implemented)
        return self

    def save(self, rel, obj):
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN13 / rel2

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        ok = all(self.criteria.values()) if self.criteria else None
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
                            all_criteria_met=ok, findings=self.findings, unverified=self.unverified, handoff=self.handoff, version_key=version_key(self.files),
                            resume={"position": "完了。作り直す時はこの単位のコマンドを実行する（確定した出力は上書きせず、内容が変われば *.rerunN.json に保存される）", "command": next((u[3] for u in UNITS if u[0] == self.name), None)})
        else:
            progress_update(self.name, "failed", running=None, outputs=self.outputs, elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:800],
                            resume={"position": "失敗した単位の最初から", "command": next((u[3] for u in UNITS if u[0] == self.name), None)})
        return False


def head(unit, kind, files=(__file__,), **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


def show(crit):
    for k, v in crit.items():
        print("OK " if v else "NG ", k)


# ==================================================================================== 環境の組み立て（共通）
_CACHE = {}


def base_spec():
    return R.env()["spec"]


def env13(profile="E13_base", cs_extra=None, base=None, key=None):
    k = key or (profile if isinstance(profile, str) and cs_extra is None and base is None else None)
    if k is not None and k in _CACHE:
        return _CACHE[k]
    spec, meta = R13.build_env13(base if base is not None else base_spec(), profile, cs_extra)
    out = (spec, meta, G13.Scene13(spec))
    if k is not None:
        _CACHE[k] = out
    return out


def fixed_scopes():
    if "scopes" not in _CACHE:
        _CACHE["scopes"] = G.geo_scopes(F7.FastEnvScene(base_spec()))
    return _CACHE["scopes"]


def surface_model(scene):
    return SF9.SurfaceModel(scene, annotations=None, overlays=[], scopes=fixed_scopes())


def add(slot, t="bench"):
    return {"op": "add_object", "type": t, "slot": slot}


def move(oid, slot):
    return {"op": "move_object", "id": oid, "slot": slot}


def remove(oid):
    return {"op": "remove_object", "id": oid}


def variant(rid, name):
    return {"op": "set_region_variant", "id": rid, "variant": name}


def step(scene, st, ops, **kw):
    r = P13.apply13(scene, st, ops, **kw)
    if not r["ok"]:
        raise AssertionError(f"編集が無効: {r['failure']} {r['detail']}")
    return r["state"]


def slot_of(spec, sid):
    return next(s for s in spec["slots"] if s["id"] == sid)


def clean(d):
    """出力用に、下線で始まる欄（マスクなど）を除く。"""
    if isinstance(d, dict):
        return {k: clean(v) for k, v in d.items() if not (isinstance(k, str) and k.startswith("_mask"))}
    if isinstance(d, list):
        return [clean(v) for v in d]
    return d


# ==================================================================================== H1-B: 種類の共通定義・権限・ID・公開操作仕様
def _spec_ops_from_public(spec_pub):
    """公開操作仕様（JSON）だけから、単独の編集の一覧を作る（FH と同じ立場。候補生成のコードを通さない）。"""
    ops = []
    for rid, r in sorted(spec_pub["regions"].items()):
        if r["edit_variant"]:
            ops += [{"op": "set_region_variant", "id": rid, "variant": v} for v in r["variants"] if v != r["current_variant"]]
    for t, d in spec_pub["types"].items():
        if d.get("status") != "ok":
            continue
        if d["add"]:
            ops += [{"op": "add_object", "type": t, "slot": s} for s in d["free_slots"]]
        ops += [{"op": "remove_object", "id": i} for i in d["removable_ids"]]
        ops += [{"op": "move_object", "id": i, "slot": s} for i in d["movable_ids"] for s in d["free_slots"]]
    return ops


def b_fh_consistency(scene, st, named=()):
    """(1) 候補生成の全候補が、FH 形式（置き場 ID だけ）に直しても同じ関数の検証を通り、同じ配置になる。(2) 公開操作仕様だけから作った 2 編集以下の組合せのうち有効なものの配置の集合が、候補集合と一致する。"""
    import itertools
    cands, stat = P13.enumerate13(scene, st, "C_", "BASE", named, with_features=False)
    bad = 0
    for c in cands:
        fh_ops = [{k: o[k] for k in ("op", "type", "id", "slot", "variant") if k in o and not (o["op"] == "add_object" and k == "id")} for o in c["ops"]]
        r = F13.validate_fh_ops(scene, st, fh_ops, named)
        if not r["ok"] or CA.physical_key(r["state"]) != c["physical_key"] or r["ops"] != c["ops"]:
            bad += 1
    pub = F13.op_spec_for_fh(scene, st)
    singles = _spec_ops_from_public(pub)
    keys, n_valid, why = set(), 0, {}
    for n in range(0, pub["normal_max_edits"] + 1):
        for combo in itertools.combinations(singles, n):
            r = F13.validate_fh_ops(scene, st, list(combo), named)
            if r["ok"]:
                n_valid += 1
                keys.add(P13.identity13(scene, r["state"], named))
            else:
                w = r["stage"]
                why[w] = why.get(w, 0) + 1
    gen_keys = {c["identity_key"] for c in cands}
    return {"n_candidates": len(cands), "n_generator_candidates_failing_fh_validation": bad, "n_single_ops_from_public_spec": len(singles), "n_single_ops_generator": stat["n_single_ops"],
            "n_valid_op_sets_from_public_spec": n_valid, "n_distinct_layouts_from_public_spec": len(keys), "layouts_equal_to_generator": keys == gen_keys, "rejected_by_stage": why}


def b_invalid_cases():
    """無効な編集の人工例。候補生成と同じ関数（apply13）と FH 形式の検証が、同じ理由で拒否する。"""
    spec, _, sc = env13("E13_base")
    spec_nr, _, sc_nr = env13("E13_no_roof")
    st0 = sc.initial_state()
    lawn_large = step(sc, st0, [variant("R_lawn_c", "large")])
    one_stage = step(sc, st0, [add("ST_N04_in", "stage")])
    three_trees = step(sc, step(sc, st0, [add("PT_001", "tree"), add("PT_004", "tree")]), [add("PT_006", "tree")])
    cases = [
        ("3 編集（型にない）", sc, st0, [add("K_T1"), add("K_T2"), add("K_T3")], "permission", "too_many_edits_or_not_a_permitted_type"),
        ("公開の置き場にない ID", sc, st0, [add("NO_SUCH")], "permission", "no_public_slot"),
        ("置き場の種類が違う（木の置き場にベンチ）", sc, st0, [add("PT_001", "bench")], "permission", "slot_type_mismatch"),
        ("置き場と違う座標", sc, st0, [dict(add("K_T1"), x=1.0, z=1.0)], "permission", "coordinates_differ_from_slot"),
        ("置き場と違う向き（ステージ）", sc, st0, [dict(add("ST_N04_in", "stage"), yaw_deg=90.0)], "permission", "yaw_differs_from_slot"),
        ("保存する既存木の移動", sc, st0, [move("T17", "PT_001")], "permission", "instance_protected"),
        ("保存する既存木の撤去", sc, st0, [remove("T17")], "permission", "instance_protected"),
        ("未登録の種類（ミスト）", sc, st0, [add("K_T1", "mist")], "permission", "type_not_registered"),
        ("この環境で利用不可の種類（屋根）", sc_nr, sc_nr.initial_state(), [add("RF_G028", "roof")], "permission", "type_unavailable_in_env"),
        ("ない物体の撤去", sc, st0, [remove("bench#9")], "permission", "no_such_object"),
        ("同じ領域の形を二度切り替える", sc, st0, [variant("R_lawn_c", "small"), variant("R_lawn_c", "mid")], "permission", "same_region_twice"),
        ("ステージの上限（2 基目）", sc, one_stage, [add("ST_S03_in", "stage")], "permission", "count_limit"),
        ("新植の上限（4 本目）", sc, three_trees, [add("PT_009", "tree")], "permission", "count_limit"),
        ("芝生の上の屋根（幾何）", sc, lawn_large, [add("RF_G028", "roof")], "geometry", "roof_on_lawn"),
        ("追加に ID を付けた FH の編集（形式）", sc, st0, [dict(add("K_T1"), id="bench#77")], "schema", "schema_id_on_add"),
    ]
    rows, ok = [], True
    for name, scene, st, ops, stage, reason in cases:
        r_fh = F13.validate_fh_ops(scene, st, ops)
        r_ap = P13.apply13(scene, st, ops) if stage != "schema" else None
        det = r_fh["detail"] if r_fh["stage"] != "geometry" else sorted({v["kind"] for v in r_fh["detail"]})
        good = (not r_fh["ok"]) and r_fh["stage"] == stage and any(str(x).startswith(reason) for x in det) and (r_ap is None or (not r_ap["ok"] and r_ap["stage"] == r_fh["stage"] and B.canonical(r_ap["detail"]) == B.canonical(r_fh["detail"])))
        ok = ok and good
        rows.append({"case": name, "ops": ops, "expected_stage": stage, "expected_reason": reason, "fh_stage": r_fh["stage"], "fh_detail": det, "same_as_apply13": r_ap is None or B.canonical(r_ap["detail"]) == B.canonical(r_fh["detail"]), "ok": good})
    return rows, ok


def b_ids_and_provenance():
    spec, _, sc = env13("E13_base")
    st0 = sc.initial_state()
    led0 = P13.IdLedger.from_history(spec, [])
    s1 = step(sc, st0, [add("K_T1")], ledger=led0)
    led1 = led0.with_state(s1)
    s2 = step(sc, s1, [remove("bench#1")], ledger=led1)
    led2 = led1.with_state(s2)
    r3 = P13.apply13(sc, s2, [add("K_T2")], ledger=led2)
    v12_id = PM12.assign_ids(s2, [dict(add("K_T2"), x=0, z=0)])[0]["id"]                         # v12: 今の配置にある ID だけを見る
    led_resumed = P13.IdLedger.from_history(spec, [st0.to_json(), s1.to_json(), s2.to_json()])
    led_json = P13.IdLedger.from_json(json.loads(json.dumps(led2.to_json())))
    reuse = P13.apply13(sc, s2, [dict(add("K_T2"), id="bench#1")], ledger=led2)
    t1 = step(sc, st0, [add("PT_001", "tree")], ledger=led0)
    lt1 = led0.with_state(t1)
    t2 = step(sc, t1, [remove("ntree#1")], ledger=lt1)
    t3 = P13.apply13(sc, t2, [add("PT_001", "tree")], ledger=lt1.with_state(t2))
    # 由来: 同じ物理配置でも、『既存木を撤去＋同じ置き場に新植』と『既存木をその置き場へ移植』を区別する
    spec_t, _, sc_t = env13("E13_transplant")
    tid = spec_t["rules13"]["types"]["tree"]["listed_move_ids"][0]
    a = step(sc_t, sc_t.initial_state(), [move(tid, "PT_001")])
    b = step(sc_t, sc_t.initial_state(), [remove(tid), add("PT_001", "tree")])
    ma, mb = M13.tree_measures(sc_t, a), M13.tree_measures(sc_t, b)
    out = {"after_remove_then_add": {"v13_id": r3["ops"][0]["id"], "v12_id": v12_id}, "ledger_resume_equal": led_resumed.used == led2.used, "ledger_json_roundtrip_equal": led_json.used == led2.used,
           "explicit_reuse_of_retired_id": {"ok": reuse["ok"], "detail": reuse["detail"]}, "tree_replant_id": t3["ops"][0]["id"],
           "provenance": {"tree": tid, "same_physical_key": CA.physical_key(a) == CA.physical_key(b), "identity_differs": P13.identity13(sc_t, a) != P13.identity13(sc_t, b),
                          "transplant": {k: ma[k] for k in ("planted_trees", "trees_transplanted", "trees_removed", "trees_preserved")}, "remove_and_plant": {k: mb[k] for k in ("planted_trees", "trees_transplanted", "trees_removed", "trees_preserved")},
                          "status_transplant": M13.tree_status(sc_t, a, tid), "status_remove": M13.tree_status(sc_t, b, tid),
                          "prefix_consistent": all(R13.provenance(spec_t, o)["origin"] == ("added" if str(o["id"]).startswith("ntree#") else "initial") for st in (a, b) for o in st.objects.values() if o["type"] == "tree")}}
    crit = {"撤去した ID を再発行しない（v13 は bench#2、v12 は bench#1 を再び使う）": out["after_remove_then_add"] == {"v13_id": "bench#2", "v12_id": "bench#1"},
            "保存・再開で台帳が一致する（提示済みの案から作り直す・JSON の往復）": out["ledger_resume_equal"] and out["ledger_json_roundtrip_equal"],
            "使用済みの ID を明示して追加すると拒否する（id_retired）": (not reuse["ok"]) and any(x.startswith("id_retired") for x in reuse["detail"]),
            "新植の取り消しの後の新植は別の ID（ntree#2）": out["tree_replant_id"] == "ntree#2",
            "同じ物理配置でも、移植と『撤去＋新植』を別の配置として残す": out["provenance"]["same_physical_key"] and out["provenance"]["identity_differs"],
            "移植は transplanted、撤去＋新植は removed と planted に数える": out["provenance"]["transplant"] == {"planted_trees": 0, "trees_transplanted": 1, "trees_removed": 0, "trees_preserved": 28}
            and out["provenance"]["remove_and_plant"] == {"planted_trees": 1, "trees_transplanted": 0, "trees_removed": 1, "trees_preserved": 28},
            "由来（初期配置との照合）と ID の接頭辞が食い違わない": out["provenance"]["prefix_consistent"]}
    return out, crit


def b_fixed_initial_object():
    """人工の環境: 初期配置に屋根が 1 基あるが、屋根の追加・移動・撤去はできない（初期配置にあっても追加できない／編集できなくても測定できる）。"""
    base = copy.deepcopy(base_spec())
    base["scene_id"] += "+A_fixed_roof"
    base["initial"]["objects"].append({"id": "ROOF_A", "type": "roof", "x": 27.5, "z": 17.5, "yaw_deg": 0.0})
    prof = R13.env_profile("E13_base")
    prof["name"] = "A_fixed_roof"
    prof["note"] = "人工の対照。初期配置に屋根 1 基。屋根の追加・移動・撤去はできない"
    prof["types"]["roof"] = {"available": True, "add": False, "move": R13._mv(), "remove": R13._mv(), "max_total": 1}
    prof["slots"] = tuple(x for x in prof["slots"] if x != "roof")
    spec, meta, sc = env13(prof, base=base, key="A_fixed_roof")
    st0 = sc.initial_state()
    tt = R13.type_table(spec)["roof"]
    ex = P13.explain_type(sc, st0, "roof")
    r_add = P13.apply13(sc, st0, [add("RF_G028", "roof")])
    r_rm = P13.apply13(sc, st0, [remove("ROOF_A")])
    s1 = step(sc, st0, [add("VG_g4_2_193")])                                      # (27, 15) のベンチの置き場。屋根 (27.5, 17.5) の被覆 25〜30 × 15〜20 の縁にかかる
    m0, m1 = M13.roof_measures(sc, st0), M13.roof_measures(sc, s1)
    cands, stat = P13.enumerate13(sc, st0, "C_", "P000", with_features=False)
    out = {"type_table_roof": tt, "explain": ex, "add": {"ok": r_add["ok"], "detail": r_add["detail"]}, "remove": {"ok": r_rm["ok"], "detail": r_rm["detail"]},
           "measures_initial": {k: m0[k] for k in ("roof_count", "roof_cover_m2", "covered_seats")}, "measures_with_bench": {k: m1[k] for k in ("roof_count", "roof_cover_m2", "covered_seats")},
           "n_candidates": len(cands), "n_candidates_touching_roof": sum(1 for c in cands if any(o.get("type") == "roof" or o.get("id") == "ROOF_A" for o in c["ops"]))}
    crit = {"初期配置にある屋根を数え、被覆を測定できる（編集はできない）": m0["roof_count"] == 1 and m0["roof_cover_m2"] > 0 and tt["initial_count"] == 1 and tt["measurable"],
            "屋根の追加は権限外（op_not_permitted）、撤去も権限外": (not r_add["ok"]) and any(x.startswith("op_not_permitted:add_object:roof") for x in r_add["detail"]) and (not r_rm["ok"]) and any(x.startswith("op_not_permitted:remove_object:roof") for x in r_rm["detail"]),
            "候補生成は屋根に触る候補を作らない": out["n_candidates_touching_roof"] == 0 and len(cands) > 0, "種類の状態は『権限外』（未登録・利用不可とは別）": ex["status"] == "op_not_permitted"}
    return out, crit


def b_taxonomy():
    spec, _, sc = env13("E13_base")
    _, _, sc_nr = env13("E13_no_roof")
    st0 = sc.initial_state()
    lawn_large = step(sc, st0, [variant("R_lawn_c", "large")])
    rows = {"ミスト（未登録）": P13.explain_type(sc, st0, "mist"), "屋根（E13_no_roof。利用不可）": P13.explain_type(sc_nr, sc_nr.initial_state(), "roof"), "屋根（E13_base。候補あり）": P13.explain_type(sc, st0, "roof"),
            "屋根（E13_base・芝生が最大の形。候補不足）": P13.explain_type(sc, lawn_large, "roof"), "ステージ（E13_base）": P13.explain_type(sc, st0, "stage"), "木（E13_base）": P13.explain_type(sc, st0, "tree")}
    crit = {"未登録・利用不可・候補あり・候補不足を別の状態で返す": [rows[k]["status"] for k in ("ミスト（未登録）", "屋根（E13_no_roof。利用不可）", "屋根（E13_base。候補あり）", "屋根（E13_base・芝生が最大の形。候補不足）")]
            == ["type_not_registered", "type_unavailable_in_env", "ok", "candidate_shortage"],
            "未登録の種類は希望として記録できない。利用不可の種類は記録・測定はできる": rows["ミスト（未登録）"]["wishable"] is False and rows["屋根（E13_no_roof。利用不可）"]["wishable"] is True}
    return rows, crit


def b_stale():
    spec, _, sc = env13("E13_base")
    cands, _ = P13.enumerate13(sc, sc.initial_state(), "C_", "P000", op_filter=lambda o: o.get("type") == "roof", with_features=False)
    ev = M13.Evaluator13(None, sc, surface_model(sc), scopes=fixed_scopes())
    ok_val = ev.value(cands[1], "roof_count")
    out = {"env_key_base": R13.env_key13(spec), "value_same_env": ok_val, "changes": {}}
    variants = {}
    s2 = copy.deepcopy(spec)
    s2["rules13"]["settings"]["roof"]["tree_clear_m"] = 1.0
    variants["評価規則（屋根と木の離れ 2.0 → 1.0 m）"] = s2
    s3 = copy.deepcopy(spec)
    s3["rules13"]["types"]["roof"]["max_total"] = 1
    variants["権限（屋根の上限 2 → 1）"] = s3
    s4 = copy.deepcopy(spec)
    s4["slots"] = s4["slots"][:-1]
    variants["置き場（1 つ減らす）"] = s4
    s5 = copy.deepcopy(spec)
    s5["initial"]["regions"][-1]["variants"]["extra"] = {"type": "rect", "x0": 1.0, "z0": 1.0, "x1": 2.0, "z1": 2.0}
    variants["形の候補（1 つ足す）"] = s5
    variants["環境の設定（E13_no_roof）"] = env13("E13_no_roof")[0]
    for name, sp in variants.items():
        k = R13.env_key13(sp)
        ev2 = M13.Evaluator13(None, G13.Scene13(sp), None, scopes=fixed_scopes())
        try:
            ev2.value(cands[1], "roof_count")
            rej = False
        except M13.StaleCandidate:
            rej = True
        out["changes"][name] = {"env_key": k, "key_changed": k != out["env_key_base"], "old_candidate_rejected": rej}
    crit = {"環境・権限・置き場・形・評価規則を変えると env_key が変わる": all(v["key_changed"] for v in out["changes"].values()),
            "鍵の違う古い候補を評価器が拒否する": all(v["old_candidate_rejected"] for v in out["changes"].values()), "同じ環境の候補は評価できる": ok_val == 1.0}
    return out, crit


def b_regression():
    spec = base_spec()
    e12, _ = O12.build_e12(spec)
    sc12 = F7.FastEnvScene(e12)
    c12, s12 = PM12.enumerate12(sc12, sc12.initial_state(), "E12", "P001_", "P000", violations=O12.violations12)
    s13, m13, sc13 = env13("E12_compat")
    c13, st13 = P13.enumerate13(sc13, sc13.initial_state(), "P001_", "P000")
    keys = ("cand_id", "ops", "state", "physical_key", "identity_key", "n_edits")
    same_e12 = len(c12) == len(c13) and all(all(a[k] == b[k] for k in keys) and B.canonical(a["features"]) == B.canonical(b["features"]) and a["class"] == b["class"] for a, b in zip(c12, c13))
    sl = lambda sp: [{k: x.get(k) for k in ("id", "x", "z", "yaw_deg", "for_type", "family")} for x in sp["slots"]]  # noqa: E731
    sc0 = F7.FastEnvScene(spec)
    c0, s0 = PM12.enumerate12(sc0, sc0.initial_state(), "P2", "P001_", "P000")
    sp, _, scp = env13("P2_compat")
    cp, stp = P13.enumerate13(scp, scp.initial_state(), "P001_", "P000")
    same_p2 = len(c0) == len(cp) and all(all(a[k] == b[k] for k in keys) and B.canonical(a["features"]) == B.canonical(b["features"]) for a, b in zip(c0, cp))
    # 人工の途中状態（ベンチ 4 台・芝生 mid）からの P2 も照合する
    mid_ops = [variant("R_lawn_c", "mid")] + [add(spec["slots"][i]["id"]) for i in (0, 8, 13, 17)]
    stm = scp.initial_state()
    for i in range(0, len(mid_ops), 2):
        stm = step(scp, stm, mid_ops[i:i + 2])
    c0m, _ = PM12.enumerate12(sc0, stm, "P2", "P004_", "P003")
    cpm, _ = P13.enumerate13(scp, stm, "P004_", "P003")
    same_p2m = len(c0m) == len(cpm) and all(all(a[k] == b[k] for k in keys) and B.canonical(a["features"]) == B.canonical(b["features"]) for a, b in zip(c0m, cpm))
    # 期待される差: 上限の時の「追加＋撤去」（v12 は並び順に数えて拒否、v13 は編集後の配置で数えて許す）
    st10 = scp.initial_state()
    ten = []
    for s_ in spec["slots"]:                                                     # 置き場の並びの順に、単独で有効なものを 10 台まで置く
        r_ = P13.apply13(scp, st10, [add(s_["id"])])
        if r_["ok"]:
            st10 = r_["state"]
            ten.append(s_["id"])
        if len(ten) == 10:
            break
    free = next(s_["id"] for s_ in spec["slots"] if s_["id"] not in ten and not scp.geometry_violations(P13._mutate(st10, P13.normalize(scp, st10, [remove("bench#1"), add(s_["id"])]))))    # 幾何で有効な空きの置き場
    ops = PM12.assign_ids(st10, [dict(add(free), x=slot_of(spec, free)["x"], z=slot_of(spec, free)["z"], yaw_deg=slot_of(spec, free).get("yaw_deg", 0.0)), remove("bench#1")])
    _, log12 = SW.apply_edits(sc0, st10, ops)
    r13 = P13.apply13(scp, st10, [add(free), remove("bench#1")])
    out = {"E12": {"v12": {"n": len(c12), "excluded": s12["excluded"], "set_hash": CA.candidate_set_hash(c12)}, "v13": {"n": len(c13), "excluded": st13["excluded"], "not_permitted_by_reason": st13["not_permitted_by_reason"], "set_hash": CA.candidate_set_hash(c13)},
                   "identical": same_e12, "slots_identical": sl(e12) == sl(s13), "n_slots": m13["n_slots"]},
           "P2_initial": {"v12_n": len(c0), "v13_n": len(cp), "identical": same_p2, "set_hash_v12": CA.candidate_set_hash(c0), "set_hash_v13": CA.candidate_set_hash(cp)},
           "P2_mid_state": {"state": "芝生 mid＋ベンチ 4 台（基準の置き場の 1・9・14・18 番目）", "v12_n": len(c0m), "v13_n": len(cpm), "identical": same_p2m},
           "expected_difference_at_max_count": {"state": "ベンチ 10 台（上限）", "ops": "空いた置き場への追加＋bench#1 の撤去", "v12": [x["result"] + ":" + str(x.get("reason")) for x in log12], "v13_ok": r13["ok"], "v13_detail": r13["detail"]}}
    crit = {"基準の環境で、置き場が v12 の E12 と同じ（木 25・机 11・向かい合うベンチ 11）": out["E12"]["slots_identical"] and m13["n_slots"] == {"bench_base": 35, "tree": 25, "table": 11, "bench_facing": 11},
            "E12 互換の列挙が v12 の enumerate12('E12') と同じ候補（ID・編集・配置・鍵・特徴量）": same_e12 and out["E12"]["v12"]["set_hash"] == out["E12"]["v13"]["set_hash"],
            "P2 互換の列挙が v12 の enumerate12('P2') と同じ候補（初期配置・人工の途中状態）": same_p2 and same_p2m,
            "期待される差: 上限の時の追加＋撤去を、v12 は拒否し v13 は許す": any(x.startswith("rejected") for x in out["expected_difference_at_max_count"]["v12"]) and r13["ok"]}
    return out, crit


def cmd_b_registry(a):
    impl = ["python-backend/plaza_backend/consensus_w13/registry13.py", "python-backend/plaza_backend/consensus_w13/permissions13.py", "python-backend/plaza_backend/consensus_w13/fhops13.py", "python-backend/plaza_backend/consensus_w13/geometry13.py"]
    with Unit("H1-B_registry_permissions", impl_files=impl, implemented="種類の共通定義（TYPES13）、環境ごとの利用可否と個体別の権限（rules13）、置き場の生成（固定の公開環境から）、検証・適用・列挙（check13・apply13・enumerate13）、ID の台帳と由来、公開操作仕様、FH 形式の検証") as u:
        crit, parts = {}, {}
        tables = {}
        for prof in ("P2_compat", "E12_compat", "E13_base", "E13_no_roof", "E13_transplant"):
            spec, meta, sc = env13(prof)
            tables[prof] = {"env_key": meta["env_key"], "n_slots": meta["n_slots"], "types": R13.type_table(spec), "note": spec["rules13"]["note"]}
        parts["type_tables"] = tables
        need = ("registered", "initial_count", "add", "move", "remove", "n_protected", "listed_move_ids", "dims_m", "shape", "max_total", "max_added", "slot_type", "n_slots", "wishable", "measurable", "generates_candidates")
        crit["種類ごとの区別（登録・初期配置・追加・移動・撤去・個体別・寸法と形・上限・置き場・希望・測定・候補生成）を一つの表から引ける"] = all(all(k in tables["E13_base"]["types"][t] for k in need) for t in R13.TYPE_ORDER)
        crit["屋根の利用可否・既存木の保存／一部移植可を、環境の設定で切り替えられる"] = (tables["E13_no_roof"]["types"]["roof"]["status"] == "type_unavailable_in_env" and tables["E13_base"]["types"]["roof"]["status"] == "ok"
                                                                 and tables["E13_base"]["types"]["tree"]["n_protected"] == 29 and tables["E13_transplant"]["types"]["tree"]["listed_move_ids"] == ["T17", "T25"])
        parts["taxonomy"], c = b_taxonomy()
        crit.update(c)
        parts["fixed_initial_object"], c = b_fixed_initial_object()
        crit.update(c)
        rows, ok = b_invalid_cases()
        parts["invalid_cases"] = rows
        crit["無効な編集 15 例を、候補生成と同じ関数と FH 形式の検証が同じ理由で拒否する"] = ok
        spec, _, sc = env13("E13_base")
        st0 = sc.initial_state()
        mid = step(sc, step(sc, st0, [variant("R_lawn_c", "small"), add("VG_g3_1_185")]), [add("RF_VG_g3_1_185", "roof"), add("ST_N04_in", "stage")])
        fh = {"E13_base・初期配置": b_fh_consistency(sc, st0), "E13_base・途中状態（芝生 small・ベンチ・屋根・ステージ）": b_fh_consistency(sc, mid),
              "E13_transplant・初期配置": b_fh_consistency(env13("E13_transplant")[2], env13("E13_transplant")[2].initial_state())}
        parts["fh_consistency"] = fh
        crit["候補生成の全候補が、FH 形式の編集に直しても同じ検証を通り同じ配置になる"] = all(v["n_generator_candidates_failing_fh_validation"] == 0 for v in fh.values())
        crit["公開操作仕様だけから作った 2 編集以下の有効な配置の集合が、候補集合と一致する"] = all(v["layouts_equal_to_generator"] and v["n_single_ops_from_public_spec"] == v["n_single_ops_generator"] for v in fh.values())
        parts["ids_provenance"], c = b_ids_and_provenance()
        crit.update(c)
        parts["stale"], c = b_stale()
        crit.update(c)
        parts["regression"], c = b_regression()
        crit.update(c)
        parts["public_op_spec_example"] = F13.op_spec_for_fh(sc, st0)
        out = head("H1-B", "artificial と reproduction", criteria=crit, all_criteria_met=all(crit.values()), **parts)
        u.save("registry/b_registry_permissions.json", out)
        u.criteria = crit
        u.findings = ["E12 互換・P2 互換の列挙は v12 と同じ候補（E12: 4,051 件、P2: 736 件）", "公開操作仕様だけから作った有効な配置の集合は候補集合と一致した（E13_base の初期配置・途中状態、E13_transplant）",
                      "v12 は撤去した ID を再び使う（bench#1）。v13 は台帳で再発行しない", "数の上限は編集後の配置で数える（v12 との期待差）"]
        u.unverified = ["対話処理（pipeline）への接続（候補の提供・提示済みの案からの台帳の作り直し）は後半", "名指しの対象を使う型を限った複数編集は、この単位では通していない"]
        u.handoff = ["編集の検証と適用は permissions13.apply13 だけを通す（SW.apply_edits は個体別の制限を見ない）", "IdLedger は提示済みの案の state から作り直せる。保存する時は to_json を案の列と一緒に残す",
                     "FH の入力には fhops13.op_spec_for_fh(scene, state) を入れる。追加の ID は FH に決めさせない", "候補には env_key を持たせ、評価器は鍵の違う候補を拒否する"]
    show(crit)


# ==================================================================================== H1-C: 中央への到達と通過
def c_grid_cases():
    n, cell = 80, 0.5
    xs = (np.arange(n) + 0.5) * cell
    X, Z = np.meshgrid(xs, xs, indexing="xy")
    cen, core_r, reach, th = (20.0, 20.0), 3.0, 2.0, 90.0
    ent = {"W": {"name": "W", "x": 0.0, "z": 20.0}, "E": {"name": "E", "x": 40.0, "z": 20.0}, "S": {"name": "S", "x": 20.0, "z": 0.0}, "SW": {"name": "SW", "x": 5.0, "z": 0.0}, "SE": {"name": "SE", "x": 35.0, "z": 0.0}}
    band = lambda x0, x1, z0, z1: (X >= x0) & (X <= x1) & (Z >= z0) & (Z <= z1)  # noqa: E731
    disk = lambda r: (X - 20) ** 2 + (Z - 20) ** 2 <= r * r  # noqa: E731
    cases = {
        "分断（西の帯と東の帯が中央の円の中で切れている）": (band(0, 19.4, 18.5, 21.5) | band(20.6, 40, 18.5, 21.5), ["W", "E"], {"v12": True, "reach": False, "through": False}),
        "接続（中央を横切る帯）": (band(0, 40, 18.5, 21.5), ["W", "E"], {"v12": True, "reach": True, "through": True}),
        "枝状の行き止まり（南の帯から中央へ伸びて中央で止まる）": (band(0, 40, 0, 3) | band(18.5, 21.5, 0, 20.5), ["SW", "SE"], {"v12": True, "reach": True, "through": False}),
        "円を越えた先が行き止まり（枝が中央を越えて 5 m 先で止まる）": (band(0, 40, 0, 3) | band(18.5, 21.5, 0, 28.0), ["SW", "SE"], {"v12": True, "reach": True, "through": False}),
        "中央を含む開けた面": (band(0, 40, 0, 40), ["W", "E", "S"], {"v12": True, "reach": True, "through": True}),
        "環状の道と、中央を横切る道": ((disk(16) & ~disk(13)) | band(0, 40, 18.5, 21.5), ["W", "E"], {"v12": True, "reach": True, "through": True}),
        "出入口が一つだけ中央に届く": (band(0, 20.5, 18.5, 21.5) | band(30, 40, 18.5, 21.5), ["W", "E"], {"v12": False, "reach": False, "through": False}),
        "袋状の広場（南の帯から細い枝で、中央の半径 8 m の広場へ）＝定義の限界": (band(0, 40, 0, 3) | band(18.5, 21.5, 0, 14) | disk(8), ["SW", "SE"], {"v12": True, "reach": True, "through": True}),
    }
    rows, ok = {}, True
    for name, (walk, es, exp) in cases.items():
        r = M13.center_route_grid(walk, X, Z, [ent[e] for e in es], cen, core_r, reach, th)
        got = {"v12": r["v12_route_center"], "reach": r["reach"], "through": r["through"]}
        rows[name] = {"expected": exp, "got": got, "through_kind": r["through_kind"], "n_components": r["n_components"], "gate_span_deg": r.get("gate_span_deg"), "ok": got == exp}
        ok = ok and got == exp
    # 連結成分の分け方が、旧版（PA11.components）と同じ
    from plaza_backend.consensus_w11 import paths11 as PA11
    same_lab = True
    for name, (walk, _, _) in cases.items():
        l1, n1 = PA11.components(walk)
        l2, n2 = M13.label_components(walk)
        same_lab = same_lab and n1 == n2 and len({(int(a), int(b)) for a, b in zip(l1[walk].tolist(), l2[walk].tolist())}) == n1
    return rows, ok, same_lab


def c_scene_cases():
    """E12 の舗装の形 × 芝生の形（物体は初期配置）と、v12 の W5 D-pave の各巡の選択案を、v12 の関数と v13 の関数で数える。"""
    spec = base_spec()
    e12, _ = O12.build_e12(spec)
    sc12 = F7.FastEnvScene(e12)
    sm12 = SF9.SurfaceModel(sc12, annotations=None, overlays=[], scopes=fixed_scopes())
    s13, _, sc13 = env13("E12_compat")
    sm13 = surface_model(sc13)
    rows = []
    st0 = sc12.initial_state()
    lawns = sorted(st0.regions["R_lawn_c"]["variants"], key=lambda k: SW.shape_area(st0.regions["R_lawn_c"]["variants"][k]))
    paves = sorted(st0.regions["R_pave"]["variants"])
    for lv in lawns:
        for pv in paves:
            st, _ = SW.apply_edits(sc12, st0, [o for o in ([variant("R_lawn_c", lv)] if lv != "none" else []) + ([variant("R_pave", pv)] if pv != "none" else [])])
            viol = O12.violations12(sc12, st)
            old = O12.routes(sc12, st, surface_model=sm12)
            new = M13.routes13(sc13, st, surface_model=sm13)
            rows.append({"lawn": lv, "paving": pv, "violation": [v["kind"] for v in viol], "v12": {"route_center": old["route_center"], "route_center_paved": old["route_center_paved"]},
                         "v13": {"reach": new["route_center_reach"], "through": new["route_center_through"], "kind": new["normal"]["through_kind"], "reach_paved": new["route_center_reach_paved"], "through_paved": new["route_center_through_paved"], "kind_paved": new["paved"]["through_kind"]},
                         "v12_recomputed_inside_v13": {"route_center": new["normal"]["v12_route_center"], "route_center_paved": new["paved"]["v12_route_center"]},
                         "changed": old["route_center"] != new["route_center_reach"] or old["route_center_paved"] != new["route_center_reach_paved"]})
    saved = load(OUT12 / "runs/pw-v12-20261220a/objects/w5_objects.json")["runs"]["D-pave/base"]["rounds"]
    st = st0
    saved_rows = []
    for rd in saved:
        ch = rd.get("chosen")
        if not ch:
            continue
        st, log = SW.apply_edits(sc12, st, ch["ops"])
        old = O12.routes(sc12, st, surface_model=sm12)
        new = M13.routes13(sc13, st, surface_model=sm13)
        saved_rows.append({"round": rd["round"], "ops_text": ch["ops_text"], "saved_v12": {k: ch["route"][k] for k in ("route_center", "route_center_paved")}, "recomputed_v12": {k: old[k] for k in ("route_center", "route_center_paved")},
                           "v13": {"reach": new["route_center_reach"], "through": new["route_center_through"], "kind": new["normal"]["through_kind"], "reach_paved": new["route_center_reach_paved"], "through_paved": new["route_center_through_paved"], "kind_paved": new["paved"]["through_kind"],
                                   "paved_entries": new["paved"]["reach_entries"]},
                           "saved_equals_recomputed": all(ch["route"][k] == old[k] for k in ("route_center", "route_center_paved")),
                           "changed": old["route_center"] != new["route_center_reach"] or old["route_center_paved"] != new["route_center_reach_paved"]})
    return rows, saved_rows


def cmd_c_routes(a):
    with Unit("H1-C_routes", impl_files=["python-backend/plaza_backend/consensus_w13/measures13.py"], implemented="routes13・center_route_grid（到達と通過。通常の面と舗装の面）、label_components") as u:
        rows, ok, same_lab = c_grid_cases()
        srows, saved = c_scene_cases()
        n_changed = sum(1 for r in srows if r["changed"])
        crit = {"人工の格子 8 例が期待どおり（分断・接続・行き止まり・円の先の行き止まり・開けた面・環状＋横断・出入口一つ・袋状）": ok,
                "連結成分の分け方が旧版（paths11.components）と同じ": same_lab,
                "v13 の中で数え直した v12 の判定が、v12 の関数の値と一致する（E12 の 30 通り）": all(r["v12"] == r["v12_recomputed_inside_v13"] for r in srows),
                "v12 の保存値（D-pave の 2 案）を、v12 の関数で再現できる": all(r["saved_equals_recomputed"] for r in saved) and len(saved) == 2,
                "通過は到達を含む（通過が真なら到達も真）": all((not r["v13"]["through"] or r["v13"]["reach"]) and (not r["v13"]["through_paved"] or r["v13"]["reach_paved"]) for r in srows)}
        out = head("H1-C", "artificial と seen_example", settings=R13.SET13["route"], grid_cases=rows, e12_shapes=srows, v12_saved_dpave=saved, n_e12_shapes=len(srows), n_e12_shapes_changed_v12_to_v13_reach=n_changed,
                   criteria=crit, all_criteria_met=all(crit.values()),
                   definition={"reach": "一つの連結成分に、相異なる出入口 2 つ以上と中央の円のセルがある", "through": "円を除くと出入口が別の成分に分かれる（cut）／同じ成分で円への入口が 90° 以上離れている（across）",
                               "limits": ["円より大きい袋状の広場は通過と判定される（人工の格子の 8 例目）", "幅 3 m 以上の行き止まりでも、入口の角度が 90° 未満なら通過としない", "経路の長さ・見通し・人の流れは見ない"]})
        u.save("routes/c_routes.json", out)
        u.criteria = crit
        u.findings = [f"E12 の芝生 5 × 舗装 6 の 30 通りで、v12 の route_center・route_center_paved と v13 の到達が違うのは {n_changed} 通り", "人工の分断の例で、v12 は中央動線あり、v13 は到達なし",
                      "D-pave の第 2 案（舗装の東西の帯）: 舗装の面での到達 " + str(saved[1]["v13"]["reach_paved"]) + "・通過 " + str(saved[1]["v13"]["through_paved"]) + f"（{saved[1]['v13']['kind_paved']}）"]
        u.unverified = ["円の半径 3 m・角度 90° の感度", "実際の対話の候補集合での到達と通過の分布（後半）"]
        u.handoff = ["v12 の項目名 route_center・route_center_paved は、評価器で到達（route_center_reach・route_center_reach_paved）に対応させる", "『通り抜け』の希望を通過（route_center_through）に対応させるかは後半の解釈で決める（未採用）"]
    show(crit)
    for r in srows:
        if r["changed"] or r["v13"]["reach"] != r["v13"]["through"] or r["v13"]["reach_paved"] != r["v13"]["through_paved"]:
            print("  ", r["lawn"], r["paving"], r["violation"], r["v12"], r["v13"])
    for r in saved:
        print("  saved", r["round"], r["ops_text"], r["saved_v12"], r["v13"])


# ==================================================================================== H1-D: 木
def d_pairs(spec):
    """置き場の並びから規則で選ぶ人工の配置: (a) 既存木の近くのベンチの置き場、(b) 木の置き場から 3.5 m 以内で既存木の近くでないベンチの置き場、(c) 既存木の近くで、木の置き場からも 3.5 m 以内のベンチの置き場。"""
    bs = [s for s in spec["slots"] if s.get("for_type", "bench") == "bench"]
    ps = [s for s in spec["slots"] if s.get("for_type") == "tree"]
    d = lambda p, q: math.hypot(p["x"] - q["x"], p["z"] - q["z"])  # noqa: E731
    a = next(s for s in bs if s.get("near_tree") and all(d(s, p) > 3.5 for p in ps))
    b = next((s, p) for s in bs for p in ps if not s.get("near_tree") and d(s, p) <= 3.5)
    c = next(((s, p) for s in bs for p in ps if s.get("near_tree") and d(s, p) <= 3.5 and p["id"] != b[1]["id"]), None)
    return a, b, c


def cmd_d_trees(a):
    with Unit("H1-D_trees", impl_files=["python-backend/plaza_backend/consensus_w13/measures13.py", "python-backend/plaza_backend/consensus_w13/registry13.py"], implemented="tree_measures（由来別の本数と近傍席、項目間の重なり）、tree_status、環境の設定 E13_base（保存）・E13_transplant（列挙した木だけ移植・撤去可）") as u:
        spec, _, sc = env13("E13_base")
        st0 = sc.initial_state()
        sa, (sb, pb), c = d_pairs(spec)
        keys = ("planted_trees", "trees_preserved", "trees_transplanted", "trees_removed", "seats_near_existing", "seats_near_planted", "seats_near_any_tree", "rest_seats_in_scope")
        s1 = step(sc, st0, [add(sa["id"]), add(sb["id"])])
        m1 = M13.tree_measures(sc, s1)
        s2 = step(sc, s1, [add(pb["id"], "tree")])
        m2 = M13.tree_measures(sc, s2)
        f1, f2 = sc.features(s1), sc.features(s2)
        both = None
        if c is not None:
            s3 = step(sc, st0, [add(c[0]["id"]), add(c[1]["id"], "tree")])
            m3 = M13.tree_measures(sc, s3)
            both = {"bench_slot": c[0]["id"], "planting_slot": c[1]["id"], "measures": {k: m3[k] for k in keys}, "overlap": m3["_overlap"], "rest_seats_feature": sc.features(s3)["rest_seats"]}
        o12 = O12.object_measures(sc, s2)
        parts = {"slots": {"near_existing_only": sa["id"], "near_planting_only": [sb["id"], pb["id"]]}, "two_benches": {k: m1[k] for k in keys}, "after_planting": {k: m2[k] for k in keys}, "after_planting_overlap": m2["_overlap"],
                 "rest_seats_feature": {"before": f1["rest_seats"], "after": f2["rest_seats"]}, "bench_near_both": both, "v12_object_measures_same_state": {k: o12[k] for k in ("planted_trees", "seats_near_planted", "shade_proxy_seats")}}
        crit = {"既存木のそば 3 席・新植のそば 0 席（新植の前）": m1["seats_near_existing"] == 3 and m1["seats_near_planted"] == 0 and m1["seats_near_any_tree"] == 3,
                "新植の後: 既存木のそば 3・新植のそば 3・いずれかのそば 6（同じベンチを二度数えない）": (m2["seats_near_existing"], m2["seats_near_planted"], m2["seats_near_any_tree"]) == (3, 3, 6),
                "既存の項目 rest_seats は全ての木で数えるので、新植の後に 3 → 6 になる（seats_near_planted と同じベンチが両方に入る＝項目の間の重なり 3 席）": f1["rest_seats"] == 3 and f2["rest_seats"] == 6 and m2["_overlap"]["seats_in_rest_seats_and_near_planted"] == 3,
                "新植の本数と近傍席は v12 の測定（object_measures）と同じ値": o12["planted_trees"] == m2["planted_trees"] and o12["seats_near_planted"] == m2["seats_near_planted"] and o12["shade_proxy_seats"] == m2["shade_proxy_seats"]}
        if both is not None:
            crit["既存木と新植の両方に近いベンチは、いずれかのそばでは一度（3 席）、重なりは 3 席と報告"] = both["measures"]["seats_near_any_tree"] == 3 and both["overlap"]["seats_in_both_existing_and_planted"] == 3
        # 保存（E13_base）
        r_mv, r_rm = P13.apply13(sc, st0, [move("T17", "PT_001")]), P13.apply13(sc, st0, [remove("T17")])
        t3 = step(sc, step(sc, st0, [add("PT_001", "tree"), add("PT_004", "tree")]), [add("PT_006", "tree")])
        r4 = P13.apply13(sc, t3, [add("PT_009", "tree")])
        r_undo = P13.apply13(sc, t3, [remove("ntree#1"), add("PT_009", "tree")])
        parts["preserve_all"] = {"move_T17": r_mv["detail"], "remove_T17": r_rm["detail"], "fourth_planting": r4["detail"], "undo_one_and_plant_another_ok": r_undo["ok"]}
        crit["保存: 既存木の移動・撤去は個体の保護で拒否"] = (not r_mv["ok"]) and r_mv["detail"] == ["instance_protected:T17"] and (not r_rm["ok"]) and r_rm["detail"] == ["instance_protected:T17"]
        crit["保存: 新植は 3 本まで。4 本目は上限で拒否。新植の取り消し＋別の新植は可"] = (not r4["ok"]) and r4["detail"] == ["count_limit:tree:max_added"] and r_undo["ok"]
        # 一部移植可（E13_transplant）
        spec_t, _, sc_t = env13("E13_transplant")
        listed = spec_t["rules13"]["types"]["tree"]["listed_move_ids"]
        tid = listed[0]
        tslot = next(s for s in spec_t["slots"] if s["id"] == f"K_{tid}")
        far = max((s for s in spec_t["slots"] if s.get("for_type") == "tree"), key=lambda s: math.hypot(s["x"] - tslot["x"], s["z"] - tslot["z"]))
        dest_bench = next(s for s in spec_t["slots"] if s.get("for_type", "bench") == "bench" and not s.get("near_tree") and math.hypot(s["x"] - far["x"], s["z"] - far["z"]) <= 3.5) \
            if any(s.get("for_type", "bench") == "bench" and not s.get("near_tree") and math.hypot(s["x"] - far["x"], s["z"] - far["z"]) <= 3.5 for s in spec_t["slots"]) else None
        t0 = sc_t.initial_state()
        b0 = step(sc_t, t0, [add(tslot["id"])] + ([add(dest_bench["id"])] if dest_bench else []))
        mb0 = M13.tree_measures(sc_t, b0)
        b1 = step(sc_t, b0, [move(tid, far["id"])])
        mb1 = M13.tree_measures(sc_t, b1)
        r_unl = P13.apply13(sc_t, t0, [move("T1", "PT_001")])
        both_moved = step(sc_t, t0, [move(listed[0], "PT_001"), move(listed[1], "PT_004")])
        q3 = step(sc_t, step(sc_t, both_moved, [add("PT_006", "tree"), add("PT_009", "tree")]), [add("PT_014", "tree")])
        q4 = P13.apply13(sc_t, q3, [add("PT_016", "tree")])
        rm = step(sc_t, t0, [remove(tid)])
        rm3 = step(sc_t, step(sc_t, rm, [add("PT_006", "tree"), add("PT_009", "tree")]), [add("PT_014", "tree")])
        rm4 = P13.apply13(sc_t, rm3, [add("PT_016", "tree")])
        parts["transplant_listed"] = {"listed": listed, "rule": spec_t["rules13"]["types"]["tree"]["listed_rule"], "tree": tid, "bench_at_origin": tslot["id"], "destination": far["id"], "bench_at_destination": dest_bench["id"] if dest_bench else None,
                                      "before": {k: mb0[k] for k in keys} | {"near_transplanted": mb0["seats_near_transplanted"]}, "after": {k: mb1[k] for k in keys} | {"near_transplanted": mb1["seats_near_transplanted"]},
                                      "benches_before": mb0["_benches"], "benches_after": mb1["_benches"], "unlisted_move": r_unl["detail"], "after_two_transplants_three_plantings_ok": True, "fourth_planting": q4["detail"],
                                      "after_removal_fourth_planting": rm4["detail"], "status": {"in_place": M13.tree_status(sc_t, t0, tid), "transplanted": M13.tree_status(sc_t, b1, tid), "removed": M13.tree_status(sc_t, rm, tid)},
                                      "assumption": "列挙は『敷地の中心に最も近い既存木 2 本』という規則による人工の設定。実際の移植可能性・費用・活着は扱わない"}
        crit["一部移植可: 列挙した木は移植・撤去できる。列挙外は instance_not_listed で拒否"] = r_unl["detail"] == ["instance_not_listed:T1"]
        crit["一部移植可: 移植は新植の上限を使わない（移植 2 本の後も新植 3 本まで、4 本目は拒否）。撤去しても上限は増えない"] = q4["detail"] == ["count_limit:tree:max_added"] and rm4["detail"] == ["count_limit:tree:max_added"]
        crit["保存の希望の判定: その場にある・移植された・撤去された を区別"] = parts["transplant_listed"]["status"] == {"in_place": "in_place", "transplanted": "transplanted", "removed": "removed"}
        crit["移植の前後: 元の位置のベンチは木のそばでなくなる（3 → 0 席）"] = tslot["id"] and mb0["seats_near_existing"] >= 3 and not any(b for b in mb1["_benches"]["near_any"] if b == "bench#1")
        if dest_bench:
            crit["移植の前後: 移植先のベンチは、移植した木のそばの席として数える（0 → 3 席）"] = mb0["seats_near_transplanted"] == 0 and mb1["seats_near_transplanted"] == 3
        # 範囲つき
        sw = fixed_scopes()["西"]
        mw = M13.tree_measures(sc, s2, fixed_scopes(), {"kind": "geographic", "label": "西"})
        me = M13.tree_measures(sc, s2, fixed_scopes(), {"kind": "geographic", "label": "東"})
        parts["scoped"] = {"西": {k: mw[k] for k in keys}, "東": {k: me[k] for k in keys}}
        crit["範囲つき: 東西の和が全域の値と一致（本数・近傍席）"] = all(mw[k] + me[k] == m2[k] for k in ("planted_trees", "seats_near_existing", "seats_near_planted", "seats_near_any_tree", "trees_preserved"))
        out = head("H1-D", "artificial", settings={"tree": R13.SET13["tree"], "planting": O12.SET["planting"]}, criteria=crit, all_criteria_met=all(crit.values()), **parts,
                   note="新植の本数は数えるが、高木の種類・樹冠・木陰の実現は測らない（shade_proxy_seats は近さの代理）")
        u.save("trees/d_trees.json", out)
        u.criteria = crit
        u.findings = ["既存の項目 rest_seats は新植の木も数える。新植のそばのベンチは rest_seats と seats_near_planted の両方に入る（項目の間の重なり）", "保存の設定では既存木への移動・撤去は instance_protected で拒否される",
                      "一部移植可の設定では、移植は新植の上限を使わず、撤去しても上限は増えない"]
        u.unverified = ["『既存木を活かす』『木陰』などの発話を、どの項目（rest_seats・seats_near_existing・seats_near_planted・seats_near_any_tree）に対応させるか（後半）", "実際の移植可能性・費用（研究の対象外）"]
        u.handoff = ["木の由来は registry13.provenance（初期配置との照合）で決める。ID の接頭辞では決めない", "個体を指す保存の希望は measures13.tree_status(scene, state, ID) で判定できる（in_place／transplanted／removed）",
                     "rest_seats と由来別の近傍席を同じ人物の別々の項目にすると同じベンチが両方に効く。どちらを使うかは解釈の規則で一つに決める"]
    show(crit)
    print(json.dumps(parts["two_benches"], ensure_ascii=False), json.dumps(parts["after_planting"], ensure_ascii=False))
    print(json.dumps(parts["transplant_listed"]["before"], ensure_ascii=False), json.dumps(parts["transplant_listed"]["after"], ensure_ascii=False))


# ==================================================================================== H1-E: 芝生と舗装
def e_table(sc, sm, lawn_names=None, pave_names=None, st0=None):
    st0 = st0 or sc.initial_state()
    lv_all = st0.regions["R_lawn_c"]["variants"]
    pv_all = st0.regions["R_pave"]["variants"]
    lawns = sorted(lawn_names or lv_all, key=lambda k: (SW.shape_area(lv_all[k]), k))
    paves = sorted(pave_names or pv_all, key=lambda k: (SW.shape_area(pv_all[k]), k))
    rows = []
    for lv in lawns:
        for pv in paves:
            ops = ([variant("R_lawn_c", lv)] if lv != st0.regions["R_lawn_c"].get("variant") else []) + ([variant("R_pave", pv)] if pv != st0.regions["R_pave"].get("variant") else [])
            st = P13._mutate(st0, ops)
            viol = sc.geometry_violations(st)
            f = sc.features(st)
            rt = M13.routes13(sc, st, surface_model=sm)
            pa = sm.area(st, ("paved",), None)
            pc = sm.area(st, ("paved",), "中央")
            rows.append({"lawn": lv, "paving": pv, "n_edits": len(ops), "valid": not viol, "violation": sorted({v["kind"] for v in viol}), "lawn_area": f["lawn_area"], "lawn_shape_m2": round(SW.shape_area(lv_all[lv]), 2), "paving_shape_m2": round(SW.shape_area(pv_all[pv]), 2),
                         "paved_usable_m2": pa["usable"] if pa else None, "paved_usable_center_m2": pc["usable"] if pc else None, "event_area": f["event_area"],
                         "reach": rt["route_center_reach"], "through": rt["route_center_through"], "reach_paved": rt["route_center_reach_paved"], "through_paved": rt["route_center_through_paved"], "connect_all": rt["connect"]["all_connected"], "loop_clear": rt["loop_clear"]})
    return rows


def e_summary(rows):
    v = [r for r in rows if r["valid"]]
    a = [r for r in v if r["lawn_area"] > 0 and r["through_paved"]]
    b = [r for r in v if r["lawn_area"] > 0 and (r["paved_usable_center_m2"] or 0) > 0]
    c = [r for r in v if r["lawn_area"] > 0 and r["reach_paved"]]
    d = [r for r in v if r["lawn_area"] > 0 and r["through"]]
    best = lambda xs, key="lawn_area": max(xs, key=lambda r: (r[key], r["lawn"], r["paving"])) if xs else None  # noqa: E731
    pick = lambda r: None if r is None else {k: r[k] for k in ("lawn", "paving", "lawn_area", "paved_usable_m2", "paved_usable_center_m2", "through_paved", "reach_paved", "through")}  # noqa: E731
    return {"n_combinations": len(rows), "n_valid": len(v), "n_invalid_overlap": sum(1 for r in rows if "paving_lawn_overlap" in r["violation"]),
            "lawn_and_paved_through": {"n": len(a), "max_lawn": pick(best(a))}, "lawn_and_paved_plaza_in_center": {"n": len(b), "max_lawn": pick(best(b)), "max_paved_plaza": pick(best(b, "paved_usable_center_m2"))},
            "lawn_and_paved_reach": {"n": len(c), "max_lawn": pick(best(c))}, "lawn_and_normal_through": {"n": len(d), "max_lawn": pick(best(d))},
            "all_three（芝生・舗装の面での通過・中央の舗装のまとまり）": {"n": sum(1 for r in a if (r["paved_usable_center_m2"] or 0) > 0), "max_lawn": pick(best([r for r in a if (r["paved_usable_center_m2"] or 0) > 0]))}}


def paving_rects(center_rect, have):
    """小さな拡張: 固定の範囲『中央』の矩形に、v11 の芝生と同じ規則（辺 13・21・27 m、寄せ W・C・E）で置いた舗装の矩形。"""
    import itertools
    x0, z0, x1, z1 = center_rect
    out = {}
    seen = {B.canonical(v) for v in have.values()}
    for w, d in itertools.product(E11.GEN["lawn_sizes_m"], repeat=2):
        for ax, az in itertools.product(E11.GEN["lawn_anchors"], repeat=2):
            xa = {"W": x0, "C": (x0 + x1 - w) / 2, "E": x1 - w}[ax]
            za = {"W": z0, "C": (z0 + z1 - d) / 2, "E": z1 - d}[az]
            shp = {"type": "rect", "x0": round(xa, 3), "z0": round(za, 3), "x1": round(xa + w, 3), "z1": round(za + d, 3)}
            if B.canonical(shp) in seen:
                continue
            seen.add(B.canonical(shp))
            out[f"p{int(w)}x{int(d)}_{ax}{az}"] = shp
    return out


def cmd_e_lawn_paving(a):
    with Unit("H1-E_lawn_paving", implemented="（測定は H1-C・既存の地表の計算。この単位は全列挙の診断）") as u:
        spec, _, sc = env13("E13_base")
        sm = surface_model(sc)
        t0 = time.time()
        rows0 = e_table(sc, sm)
        s0 = e_summary(rows0)
        env11 = E11.PublicEnv11(base_spec(), R.env()["settings"], name="R2")
        gen, gmeta = E11.lawn_variants(env11)
        spec1, meta1, sc1 = env13("E13_base", cs_extra={"variants": gen}, key="E13_base+CS1lawn")
        sm1 = surface_model(sc1)
        rows1 = e_table(sc1, sm1)
        s1 = e_summary(rows1)
        shortage = {"lawn_and_paved_through": s0["lawn_and_paved_through"]["n"] == 0 and s1["lawn_and_paved_through"]["n"] == 0, "lawn_and_paved_plaza": s0["lawn_and_paved_plaza_in_center"]["n"] == 0 and s1["lawn_and_paved_plaza_in_center"]["n"] == 0}
        parts = {"step1_cs0": {"lawn_variants": sorted(sc.initial_state().regions["R_lawn_c"]["variants"]), "paving_variants": sorted(sc.initial_state().regions["R_pave"]["variants"]), "summary": s0, "rows": rows0},
                 "step2_cs1": {"n_lawn_generated": gmeta["n_generated"], "lawn_rule": {k: gmeta[k] for k in ("sizes_m", "anchors", "within")}, "summary": s1, "rows": rows1}, "shortage_by_decision_rule": shortage}
        crit = {"基準 30 通りを全列挙した（芝生 5 × 舗装 6）": s0["n_combinations"] == 30, "CS1 の芝生の形（v11 の規則）を足しても、基準の形どうしの行は同じ値": all(B.canonical(r) == B.canonical(next(q for q in rows1 if q["lawn"] == r["lawn"] and q["paving"] == r["paving"])) for r in rows0)}
        ext = None
        if any(shortage.values()):
            pr = paving_rects(R13.fixed_center_rect(base_spec()), sc.initial_state().regions["R_pave"]["variants"])
            spec2, meta2, sc2 = env13("E13_base", cs_extra={"variants": dict(gen, R_pave=pr)}, key="E13_base+CS1lawn+pave")
            sm2 = surface_model(sc2)
            rows2 = e_table(sc2, sm2)
            s2 = e_summary(rows2)
            ext = {"reason": "判断の規則により候補不足（" + "・".join(k for k, v in shortage.items() if v) + "）", "n_paving_generated": len(pr), "paving_rule": "固定の範囲『中央』の矩形に、辺 13・21・27 m の矩形を W・C・E に寄せて置く（v11 の芝生と同じ規則）", "summary": s2,
                   "rows_valid_with_lawn_and_paving": [r for r in rows2 if r["valid"] and r["lawn_area"] > 0 and r["paving_shape_m2"] > 0], "n_rows": len(rows2), "env_key": meta2["env_key"],
                   "status": "診断用の拡張（未採用）。E13_base の共通の形には入れていない"}
            crit["拡張後も、基準の形どうしの行は同じ値（共通の形・範囲・尺度は変わらない）"] = all(B.canonical(r) == B.canonical(next(q for q in rows2 if q["lawn"] == r["lawn"] and q["paving"] == r["paving"])) for r in rows0)
            parts["step3_extension"] = ext
        out = head("H1-E", "enumeration", reference="境南 1 班 × 5 班（中央の芝生・まとまった舗装面・幅のある動線）。440 m² は人工の条件で、1 班の資料の最低条件にしない", criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1), **parts,
                   v12_reference="D-pave/base の第 2 案: 舗装の東西の帯（center_ew）＋芝生なし。舗装動線は可、芝生 0、中央の舗装のまとまり 0")
        u.save("lawn_paving/e_lawn_paving.json", out)
        u.criteria = crit
        u.findings = [f"基準 30 通り: 有効 {s0['n_valid']}、芝生と舗装の重なりで無効 {s0['n_invalid_overlap']}。芝生 > 0 かつ舗装の面での通過 {s0['lawn_and_paved_through']['n']} 通り、芝生 > 0 かつ中央の舗装のまとまり {s0['lawn_and_paved_plaza_in_center']['n']} 通り",
                      f"CS1 の芝生の形を足すと: 芝生 > 0 かつ舗装の面での通過 {s1['lawn_and_paved_through']['n']} 通り（最大の芝生 {(s1['lawn_and_paved_through']['max_lawn'] or {}).get('lawn_area')} m²）、芝生 > 0 かつ中央の舗装のまとまり {s1['lawn_and_paved_plaza_in_center']['n']} 通り"]
        if ext:
            s2 = ext["summary"]
            u.findings.append(f"舗装の矩形 {ext['n_paving_generated']} 形の拡張後: 芝生 > 0 かつ中央の舗装のまとまり {s2['lawn_and_paved_plaza_in_center']['n']} 通り、三つとも {s2['all_three（芝生・舗装の面での通過・中央の舗装のまとまり）']['n']} 通り")
        u.unverified = ["物体（ベンチ・木）を置いた配置での両立（この単位は領域の形だけ）", "任意形状の分割・統合（対象外）", "拡張した形を比較に使うか（未採用。使うなら確認用の結果を見る前に固定する）"]
        u.handoff = ["芝生の形と舗装の形を同時に替えるには 2 編集（通常の上限内の一巡）。これにベンチ等の編集を足すと複数巡になる", "舗装の面での通過と、中央の舗装のまとまり（surf_paved@中央）は別の項目。片方の成立でもう片方を満たしたとしない"]
    show(crit)
    print(json.dumps(s0, ensure_ascii=False))
    print(json.dumps(s1, ensure_ascii=False))
    if ext:
        print(json.dumps(ext["summary"], ensure_ascii=False))


import numpy as np  # noqa: E402

COMMANDS = {"init": cmd_init, "b_registry": cmd_b_registry, "c_routes": cmd_c_routes, "d_trees": cmd_d_trees, "e_lawn_paving": cmd_e_lawn_paving}


def cmd_progress(a):
    d = progress_load()
    for k in d.get("order") or sorted(d["units"]):
        u = d["units"].get(k) or {}
        c = u.get("criteria") or {}
        same = u.get("version_key", {}).get("impl13") == _dir_sha(HERE.parent / "plaza_backend" / "consensus_w13") if u.get("version_key") else None
        print(f"{k:28s} {u.get('status', 'todo'):12s} 基準 {c.get('n_ok', '-')}/{c.get('n', '-')} 実装の版 {'同' if same else ('違' if same is False else '-')} {u.get('elapsed_sec', '')}s  {u.get('title', '')}")
        for x in (c.get("not_met") or []):
            print("      NG:", x)


COMMANDS["progress"] = cmd_progress


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.command](a)


if __name__ == "__main__":
    main()
