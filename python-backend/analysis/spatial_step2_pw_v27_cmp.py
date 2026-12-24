"""pw-dev-v27 V27-1・V27-1b の管理側と確認側（無送信）。選択は spatial_step2_pw_v27_sel.py を 1 区画 1 プロセスで起動し、保存値との照合はこのスクリプト（選択と別のプロセス）で行う。

  noanno  … 残り 9 区画を起動して保存する。済んだ区画は、版の鍵が同じなら再利用する（鍵に評価側の注釈・以前の選択結果を含めない）
  compare … 保存した 36 表のハッシュの照合、今回の 27 表と保存値の照合、v20 の 9 表の記録との合成
"""
import hashlib
import json
import lzma
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v27 as M  # noqa: E402

V = M.V
SEL = HERE / "spatial_step2_pw_v27_sel.py"
FILES_C = M.FILES + (str(SEL), __file__)
CELLS = [("C1_nocmp", "CS0"), ("C2_within", "CS0"), ("C2_within", "CS1"), ("C3_between", "CS0"), ("C3_between", "CS1"), ("C4_reversal", "CS0"), ("C4_reversal", "CS1"), ("C6_noimprove", "CS0"), ("C6_noimprove", "CS1")]
CELLS20 = [("C1_nocmp", "CS1"), ("C5_temp_persist", "CS0"), ("C5_temp_persist", "CS1")]
ROUNDS, MODES = ("round0", "round1", "round2"), ("A", "B", "E")
CDIR = M.TMP / "cells"
CONFIRM = M.OUT19 / "protocol/confirm/confirm_conditions_v19.json"
CF_RUN_SHA16 = "50041e8a7aa5d746"          # v19 の実行時の spatial_step2_pw_v19_cf.py（v20 結果書 §2 で固定時との差を特定済み）
U1, U1B = "V27-1_noanno", "V27-1b_compare"
COND1 = {"request": "【1】", "prereg": "prereg_v27.json の units.V27-1_noanno", "cells": [list(c) for c in CELLS], "not_rerun": [list(c) for c in CELLS20], "worker": "analysis/spatial_step2_pw_v27_sel.py（1 区画 1 プロセス）",
         "reuse_key": "consensus_w19・依存・v19 の分析の補助・確認条件のファイル・選択側のスクリプトのハッシュだけ。評価側の注釈・以前の選択結果は含めない",
         "criteria": ["N1 9 区画・27 表の再計算が終わる", "N2 全区画で、評価側資料・以前の選択結果を開いた記録、禁止モジュールの読み込み、出力先の外への書き込み、通信が 0", "N3 監視の違反対照が全て止まる", "N4 選択で読み込んだ実装・分析ファイルのハッシュが、v19 の固定時・実行時の記録と同じで、実行の間に変わっていない"]}
COND1B = {"request": "【1】", "prereg": "prereg_v27.json の units.V27-1b_compare", "criteria": ["P1 保存した 36 表の圧縮後と展開後のハッシュが v4c_run.json の記録と同じ（保存の照合。再計算ではない）", "P2 今回の 27 表で、候補数・候補集合のハッシュ・展開後のハッシュ・A・B・E の第一候補（81 件）が保存値と同じ",
          "P3 v20 の 3 区画 9 表の一致の記録が開始時から変わらず、今回の 9 区画と重ならず、合わせて 12 区画 36 表になる", "P4 選択に渡した履歴・根拠・基準配置が、確認条件の固定ファイルと同じ"], "on_mismatch": "prereg_v27.json の on_mismatch の順に最初に差が出る段を記録し、該当する主張を保留する"}


def reuse_key():
    pk = HERE.parent / "plaza_backend"
    deps = V.load(CONFIRM)["versions"]["deps"]
    return M.sig16({"w19": V._dir_sha(pk / "consensus_w19"), "deps": {d: V._dir_sha(pk / d) for d in deps}, "analysis": [M.file_sha16(HERE / f"spatial_step2_pw_v19{x}.py") for x in ("", "_cf", "_cs")], "confirm": V.file_sha(CONFIRM), "sel": M.file_sha16(SEL)})


def _alive(p):
    try:
        os.kill(int(p.read_text()), 0)
        return True
    except (OSError, ValueError):
        return False


def one_cell(c):
    name, cs = c
    rel, key = f"v1/cells/{name}_{cs}.json", reuse_key()
    p = M.latest(rel)
    if p and V.load(p).get("reuse_key") == key:
        return c, V.load(p), "reused"
    CDIR.mkdir(parents=True, exist_ok=True)
    lock = CDIR / f"{name}_{cs}.pid"
    while lock.exists() and _alive(lock):
        time.sleep(3)
    env = {k: v for k, v in os.environ.items() if k != "PLAZA_STEP2_REAL_API"}
    q = subprocess.Popen([sys.executable, str(SEL), "--cell", name, cs, "--out", str(CDIR)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=HERE.parent, env=dict(env, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
    lock.write_text(str(q.pid))
    txt = q.communicate()[0]
    lock.unlink(missing_ok=True)
    if q.returncode:
        return c, {"history": name, "cs": cs, "failed": True, "returncode": q.returncode, "tail": txt[-1500:]}, "failed"
    d = dict(V.load(CDIR / f"{name}_{cs}.json"), reuse_key=key)
    M.save_result(rel, d)
    print(f"保存 {name} {cs}（{d['sec']} 秒）", flush=True)
    return c, V.load(M.latest(rel)), "new"


def violations_control():
    r = subprocess.run([sys.executable, str(SEL), "--violations"], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
    return json.loads(r.stdout.strip().splitlines()[-1])


def version_check(res):
    """読み込んだファイルのハッシュと、v19 の固定時の記録（consensus_w19 と補助）・実行時の版（_cf）。"""
    v = V.load(CONFIRM)["versions"]
    out = {}
    for c, d in res.items():
        code = d.get("code") or {}
        w19 = {k: code.get(f"python-backend/plaza_backend/consensus_w19/{k}", "")[:16] for k in v["consensus_w19"]}
        loaded = {k: h for k, h in w19.items() if h}
        an = {k: code.get(f"python-backend/analysis/{k}", "")[:16] for k in ("spatial_step2_pw_v19_cf.py", "spatial_step2_pw_v19_cs.py")}
        out["|".join(c)] = {"n_code": len(code), "w19_loaded": len(loaded), "w19_same_as_fixed": all(v["consensus_w19"][k] == h for k, h in loaded.items()), "cs_same_as_fixed": an["spatial_step2_pw_v19_cs.py"] == v["analysis"]["spatial_step2_pw_v19_cs.py"],
                            "cf_same_as_run": an["spatial_step2_pw_v19_cf.py"] == CF_RUN_SHA16, "changed_during_run": d.get("code_changed_during_run")}
    pk = HERE.parent / "plaza_backend"
    return {"cells": out, "deps_same_as_fixed": {d: V._dir_sha(pk / d) == h for d, h in v["deps"].items()}}


def cmd_noanno(a):
    M.conditions(U1, COND1, extra_sources=(SEL, HERE / "spatial_step2_pw_v27_cmp.py"))
    with M.Unit(U1, files=FILES_C, impl_files=("python-backend/analysis/spatial_step2_pw_v27_sel.py", "python-backend/analysis/spatial_step2_pw_v27_cmp.py"), implemented="評価側の注釈と以前の選択結果を読めないプロセスでの、v19 の 9 区画の再計算（区画ごとに保存・再利用）") as u:
        t0 = time.time()
        vc = violations_control()
        # 時間の長い区画（CS1）から始める
        order = sorted(CELLS, key=lambda c: (c[1] != "CS1", c[0]))
        with ThreadPoolExecutor(a.procs) as ex:
            got = list(ex.map(one_cell, order))
        res = {c: d for c, d, _ in got}
        how = {"|".join(c): h for c, _, h in got}
        ver = version_check(res)
        bad = {"|".join(c): d["audit"]["violations"] + d["audit"]["blocked_modules_loaded"] for c, d in res.items() if not d.get("failed") and (d["audit"]["violations"] or d["audit"]["blocked_modules_loaded"] or d["audit"]["env_real_api"])}
        n_tab = sum(len(d.get("rounds") or {}) for d in res.values())
        c = COND1["criteria"]
        u.criteria = {c[0]: len(res) == 9 and n_tab == 27 and not any(d.get("failed") for d in res.values()), c[1]: not bad and not any(d.get("failed") for d in res.values()),
                      c[2]: not vc["violations_after_import"] and all(x["stopped"] for x in vc["controls"].values()),
                      c[3]: all(x["w19_same_as_fixed"] and x["w19_loaded"] and x["cs_same_as_fixed"] and x["cf_same_as_run"] and not x["changed_during_run"] for x in ver["cells"].values()) and all(ver["deps_same_as_fixed"].values())}
        u.save("v1/v1_noanno.json", M.head(U1, "recompute_without_annotation", FILES_C, criteria=dict(u.criteria), violations_control=vc, how=how, versions=ver, failed={"|".join(c_): d for c_, d in res.items() if d.get("failed")}, audit_problems=bad,
                                           opened_non_code={"|".join(c_): (d.get("audit") or {}).get("opened_non_code") for c_, d in res.items()}, sec={"|".join(c_): d.get("sec") for c_, d in res.items()}, wall_sec=round(time.time() - t0, 1), procs=a.procs,
                                           note="保存値との比較はこの単位では行わない（V27-1b_compare）"))
        u.findings = [f"区画 {sum(1 for d in res.values() if not d.get('failed'))}/9・表 {n_tab}/27。監視の違反 {len(bad)}、違反対照 {sum(x['stopped'] for x in vc['controls'].values())}/{len(vc['controls'])}"]
    M.show(u.criteria)
    print(how, {"|".join(c_): d.get("sec") for c_, d in res.items()})


# ==================================================================================== 照合
def table_of(p):
    raw = lzma.open(p).read()
    return raw, json.loads(raw)


def first_difference(saved, new, code_ok, inputs_ok):
    """不一致の表について、最初に差が出る段。saved・new は {"history", "cs", "round", "confirm_sha256", "table"}。"""
    if saved == new:
        return {"stage": "保存形式", "detail": "読み直した内容は同じ（直列化の違いだけ）"}
    a, b = saved["table"], new["table"]
    det = {"code_ok": code_ok, "inputs_ok": inputs_ok, "head_same": {k: saved.get(k) == new.get(k) for k in ("history", "cs", "round", "confirm_sha256")}}
    if not code_ok:
        return dict(det, stage="版")
    if not inputs_ok:
        return dict(det, stage="入力")
    ka, kb = set(a["common"]), set(b["common"])
    if ka != kb:
        return dict(det, stage="候補", n_only_saved=len(ka - kb), n_only_new=len(kb - ka))
    dc = [k for k in ka if a["common"][k] != b["common"][k]]
    dr = {m: sum(1 for k in ka if a["modes"][m]["rows"][k] != b["modes"][m]["rows"][k]) for m in MODES}
    if dc or any(dr.values()):
        fields = sorted({f for k in dc[:200] for f in a["common"][k] if a["common"][k][f] != b["common"][k].get(f)})
        return dict(det, stage="採点", n_common_diff=len(dc), common_fields=fields, n_row_diff=dr)
    return dict(det, stage="選択", modes={m: {f: a["modes"][m].get(f) == b["modes"][m].get(f) for f in a["modes"][m] if f != "rows"} for m in MODES})


def compare_round(new, sv):
    """今回の 1 表と、v19 の保存値。new は選択側の出力の rounds の 1 つ、sv は v4c_run.json の rounds の 1 つ。"""
    return {"n": [new["n"], sv["table"]["n"]], "n_same": new["n"] == sv["table"]["n"] == sv["brief"]["candidates"]["n"], "set_hash_same": new["candidates"]["set_hash"] == sv["brief"]["candidates"]["set_hash"], "table_sha_same": new["uncompressed_sha256"] == sv["table"]["uncompressed_sha256"],
            "uncompressed_sha256": new["uncompressed_sha256"], "chosen_same": {m: new["by_mode"][m]["chosen"] == sv["by_mode"][m]["chosen"] and new["by_mode"][m]["chosen_cand_id"] == sv["brief"]["chosen"][m]["cand_id"] for m in MODES},
            "n_ties_same": all(new["by_mode"][m]["n_ties"] == sv["by_mode"][m]["n_ties"] for m in MODES), "weights_same": all(new["by_mode"][m]["weights"] == sv["by_mode"][m]["weights"] for m in MODES),
            "chosen_cand_id": {m: new["by_mode"][m]["chosen_cand_id"] for m in MODES}, "chosen_differ_between_modes": len({new["by_mode"][m]["chosen"] for m in MODES}) > 1}


def ok_round(x):
    return x["n_same"] and x["set_hash_same"] and x["table_sha_same"] and all(x["chosen_same"].values()) and x["n_ties_same"] and x["weights_same"]


def inputs_check():
    """選択に渡す履歴・根拠・基準配置を作る v19 の関数の今の出力と、確認条件の固定ファイル。"""
    r = subprocess.run([sys.executable, "-c", "import json,sys;sys.path[:0]=['analysis','.'];sys.argv=['x'];import spatial_step2_pw_v19_cf as C;print(json.dumps({'h':C.histories(),'u':{n:[x['utterance_id'] for x in C.utterances_of(s)] for n,s in C.histories().items()},'b':C.bases(),'ops':C.BASE_OPS},ensure_ascii=False))"],
                       capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
    d, cf = json.loads(r.stdout.strip().splitlines()[-1]), V.load(CONFIRM)
    return {"histories": {n: [[x["round"], x["person"], x["text"], x["evidence"]] for x in v["script"]] == d["h"].get(n) and v["utterance_ids"] == d["u"].get(n) for n, v in cf["histories"].items()},
            "bases": {g["proposal_id"]: g["state"] == cf["bases"]["state_json"][g["proposal_id"]] for g in d["b"]}, "base_ops": d["ops"] == cf["bases"]["ops"]}


def cmd_compare(a):
    M.conditions(U1B, COND1B)
    with M.Unit(U1B, files=FILES_C, impl_files=("python-backend/analysis/spatial_step2_pw_v27_cmp.py",), implemented="保存した 36 表のハッシュの照合、今回の 27 表と保存値の照合、v20 の 9 表の記録との合成") as u:
        r19 = V.load(M.RUN19 / "v4/v4c_run.json")["runs"]
        # P1 保存の照合（再計算ではない）
        stored = {}
        for run, o in r19.items():
            for rn, r in o["rounds"].items():
                p, t = M.ROOT / r["table"]["path"], r["table"]
                stored[f"{run}|{rn}"] = {"compressed_same": V.file_sha(p) == t["sha256"], "uncompressed_same": hashlib.sha256(lzma.open(p).read()).hexdigest() == t["uncompressed_sha256"], "n": t["n"]}
        inp = inputs_check()
        inputs_ok = all(inp["histories"].values()) and all(inp["bases"].values()) and inp["base_ops"]
        v1 = V.load(M.latest("v1/v1_noanno.json"))
        # P2 今回の 27 表
        cells, diffs = {}, {}
        for name, cs in CELLS:
            q = M.latest(f"v1/cells/{name}_{cs}.json")
            if q is None:
                continue
            d = V.load(q)
            for rn in ROUNDS:
                if rn not in d["rounds"]:
                    continue
                k = f"{name}|{cs}|{rn}"
                cells[k] = compare_round(d["rounds"][rn], r19[f"{name}|{cs}"]["rounds"][rn])
                if not ok_round(cells[k]):
                    vc = v1["versions"]["cells"][f"{name}|{cs}"]
                    diffs[k] = first_difference(json.loads(lzma.open(M.ROOT / r19[f"{name}|{cs}"]["rounds"][rn]["table"]["path"]).read()), json.loads(lzma.open(d["rounds"][rn]["temp_table"]).read()),
                                                vc["w19_same_as_fixed"] and vc["cs_same_as_fixed"] and vc["cf_same_as_run"] and all(v1["versions"]["deps_same_as_fixed"].values()), inputs_ok)
        # P3 v20 の 9 表
        p20 = M.RUN20 / "v1/v1_v19ver.json"
        d20 = V.load(p20)["recompute"]
        start = V.load(M.PROT / "start_state_pw_v27.json")["input_sha256"]
        v20_ok = {f"{c}|{rn}": x["same_uncompressed_sha"] and all(x["chosen_same"].values()) and x["n"] == r19[c]["rounds"][rn]["table"]["n"] for c, rs in d20["cells"].items() for rn, x in rs.items()}
        v20_file_same = V.file_sha(p20) == start[M.rel_root(p20)]
        cover = {}
        for k in stored:
            cover[k] = {"n": stored[k]["n"], "stored_hash_ok": stored[k]["compressed_same"] and stored[k]["uncompressed_same"], "recomputed_by": "v27" if k in cells else ("v20" if k in v20_ok else None), "recompute_ok": ok_round(cells[k]) if k in cells else v20_ok.get(k)}
        c = COND1B["criteria"]
        u.criteria = {c[0]: len(stored) == 36 and all(x["compressed_same"] and x["uncompressed_same"] for x in stored.values()), c[1]: len(cells) == 27 and all(ok_round(x) for x in cells.values()),
                      c[2]: v20_file_same and len(v20_ok) == 9 and all(v20_ok.values()) and not (set(cells) & set(v20_ok)) and set(cells) | set(v20_ok) == set(stored) and len(stored) == 36, c[3]: inputs_ok}
        tot = {"tables": 36, "candidates_rows": sum(x["n"] for x in stored.values()), "candidates_rows_v27": sum(x["n"][0] for x in cells.values()), "recomputed_v27": len(cells), "recomputed_v20": len(v20_ok), "recompute_ok": sum(1 for x in cover.values() if x["recompute_ok"]), "not_recomputed": sorted(k for k, x in cover.items() if x["recomputed_by"] is None),
               "choices_compared_v27": 3 * len(cells), "choices_same_v27": sum(sum(x["chosen_same"].values()) for x in cells.values()), "cells_with_mode_difference_v27": sorted(k for k, x in cells.items() if x["chosen_differ_between_modes"])}
        u.save("v1/v1b_compare.json", M.head(U1B, "compare_with_saved_tables", FILES_C, criteria=dict(u.criteria), totals=tot, coverage=cover, recomputed_v27=cells, differences=diffs, stored_tables=stored, inputs=inp,
                                             v20={"source": M.rel_root(p20), "sha256": V.file_sha(p20), "unchanged_since_start": v20_file_same, "tables_ok": v20_ok, "audit_scope": "v20 は親の部品を読み込んだ後に監視を入れた。禁止モジュールは読み込まれていないが、読み込みの段階で開いたファイルは記録していない"},
                                             note="保存の照合（36 表のハッシュ）と、評価側の注釈を読ませない再計算（v27 の 27 表＋v20 の 9 表）を別の欄にした。候補行は独立した場面の数ではない"))
        u.findings = [f"保存の照合 {sum(x['compressed_same'] and x['uncompressed_same'] for x in stored.values())}/36。注釈なしの再計算: 今回 {sum(ok_round(x) for x in cells.values())}/27、v20 {sum(v20_ok.values())}/9。不一致 {len(diffs)}"]
    M.show(u.criteria)
    print(json.dumps({"totals": tot, "diffs": diffs}, ensure_ascii=False)[:3000])


COMMANDS = {"noanno": cmd_noanno, "compare": cmd_compare}
