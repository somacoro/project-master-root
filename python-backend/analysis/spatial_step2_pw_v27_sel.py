"""pw-dev-v27 V27-1 の選択側: v19 の統制比較の 1 区画（履歴 × 候補集合、3 巡）を、評価側の注釈を読めない新しいプロセスで再計算する。無送信。

このスクリプトは標準ライブラリだけで始まり、ほかの読み込みより先に監視を入れる（v20 の _audit_task は、親の部品を読み込んだ後に監視を入れていた）。
  - 禁止したモジュール（評価側の注釈・評価側のスクリプト・v20 以降の入口）の読み込みは例外で止める
  - 評価側の保存先、注釈、理想図、v19 の実行の出力（以前の選択結果・機会・キャッシュ・候補別の表）を開くと、記録してから例外で止める
  - 出力先と __pycache__ の外への書き込み、通信、子プロセスは例外で止める
計算は v19 の関数（CS.run_history19・CF.histories・CF.bases・CF.table_hook）をそのまま呼ぶ。保存値との比較はしない（spatial_step2_pw_v27_cmp.py が別のプロセスで行う）。再利用の鍵は、版のハッシュだけから作る（v19 の run_key・opp_key は呼ばない）。

  python analysis/spatial_step2_pw_v27_sel.py --cell C1_nocmp CS0 --out <一時領域>   … 1 区画
  python analysis/spatial_step2_pw_v27_sel.py --import-only | --violations            … 監視の確認（計算しない）
"""
import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BLOCK_MODULES = ("spatial_step2_pw_v19_cfe", "spatial_step2_pw_v19_ev", "spatial_step2_pw_v18_ev", "spatial_step2_pw_v20", "spatial_step2_pw_v20_ideal", "spatial_step2_pw_v20_trace", "spatial_step2_pw_v20_ver", "spatial_step2_pw_v27", "spatial_step2_pw_v27_cmp")
V19_RUN = "v19/runs/"
FORBIDDEN = ("evaluator_only", "annotations_v19", "ideal" + "_image", "group_materials", "private", "iprime3/", V19_RUN, "v20/runs/", "cache_run_", "v4c_run", "v4b_opp", "v4d_agg")
CODE_EXT = (".py", ".pyc", ".so", ".pth", ".dylib")
STATE = {"opened": {}, "violations": [], "out": None, "armed": True, "imports": set()}


class GuardViolation(RuntimeError):
    """選択側から、読んではいけないもの・書いてはいけない場所・通信に触れた。"""


def _is_write(mode, flags):
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        return True
    return isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))


def _violate(kind, what):
    STATE["violations"].append({"kind": kind, "what": what})
    if STATE["armed"]:
        raise GuardViolation(f"{kind}: {what}")


def hook(ev, a):
    if ev == "open" and a and isinstance(a[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(a[0]))
        w = _is_write(a[1] if len(a) > 1 else None, a[2] if len(a) > 2 else None)
        proj = p.startswith(ROOT + os.sep)
        rel = p[len(ROOT) + 1:] if proj else p
        if proj and not p.endswith(CODE_EXT) and any(x in rel for x in FORBIDDEN):
            _violate("forbidden_open", rel)
        if w and "__pycache__" not in p and p != os.devnull and not (STATE["out"] and p.startswith(STATE["out"] + os.sep)):
            _violate("write_outside", rel)
        if "__pycache__" not in p and not p.endswith(CODE_EXT):
            STATE["opened"][rel] = "write" if w else STATE["opened"].get(rel, "read")
    elif ev in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork"):
        _violate("forbidden_event", ev)


class Blocker:
    @staticmethod
    def find_spec(fullname, path=None, target=None):
        STATE["imports"].add(fullname)
        if fullname in BLOCK_MODULES:
            STATE["violations"].append({"kind": "forbidden_import", "what": fullname})
            raise ImportError(f"blocked_in_v27_sel:{fullname}")
        return None


def arm(out):
    STATE["out"] = os.path.abspath(out) if out else None
    os.environ["PLAZA_API_DISABLED"] = "1"
    os.environ.pop("PLAZA_STEP2_REAL_API", None)
    sys.meta_path.insert(0, Blocker)
    sys.addaudithook(hook)


def load_cf():
    a, sys.argv = sys.argv[:], [sys.argv[0]]
    sys.path.insert(0, os.path.dirname(HERE))
    sys.path.insert(0, HERE)
    import spatial_step2_pw_v19_cf as CF
    sys.argv = a
    return CF


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def code_loaded():
    """読み込んだプロジェクトの全ての実装・分析ファイルのハッシュ。"""
    out = {}
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if f and os.path.abspath(f).startswith(ROOT + os.sep) and f.endswith(".py"):
            out[os.path.abspath(f)[len(ROOT) + 1:]] = sha(f)
    return dict(sorted(out.items()))


def audit():
    return {"opened_non_code": dict(sorted(STATE["opened"].items())), "violations": STATE["violations"], "blocked_modules_loaded": sorted(m for m in sys.modules if m in BLOCK_MODULES),
            "env_real_api": os.environ.get("PLAZA_STEP2_REAL_API"), "env_disabled": os.environ.get("PLAZA_API_DISABLED")}


def run_cell(name, cs, out):
    import lzma
    t0 = time.time()
    CF = load_cf()
    before = code_loaded()
    cf_sha = CF.CF_SHA.read_text(encoding="utf-8").split()[0]          # 確認条件のファイルのハッシュの記録（注釈ではない。v19 の表の本文に入っている値）
    store = {}
    rec, _, _ = CF.CS.run_history19(CF.histories()[name], CF.PERSONS, cs=cs, given=CF.bases(), select_rounds=set(CF.ROUNDS), hook=CF.table_hook(store), max_proposals=4)
    brief = {r["round"]: CF.CS.round_brief(r) for r in rec["rounds"]}
    rounds = {}
    for rn, t in store.items():
        raw = json.dumps({"history": name, "cs": cs, "round": rn, "confirm_sha256": cf_sha, "table": t}, ensure_ascii=False, sort_keys=True).encode("utf-8")
        tp = os.path.join(out, f"{name}_{cs}_{rn}.json.xz")
        with open(tp, "wb") as f:
            f.write(lzma.compress(raw, preset=1))
        rounds[rn] = {"n": len(t["common"]), "uncompressed_sha256": hashlib.sha256(raw).hexdigest(), "uncompressed_bytes": len(raw), "mode_free_mismatch": t["mode_free_mismatch"],
                      "candidates": {k: brief[rn]["candidates"].get(k) for k in ("n", "set_hash", "env_key")},
                      "by_mode": {m: {"chosen": x["chosen"], "chosen_cand_id": x["chosen_cand_id"], "n_ties": x["n_ties"], "weights": x["weights"], "apply_probe_ok": (brief[rn]["chosen"][m].get("apply_probe19") or {}).get("ok")} for m, x in t["modes"].items()},
                      "temp_table": tp}
    after = code_loaded()
    res = {"history": name, "cs": cs, "confirm_sha256": cf_sha, "rounds": rounds, "pid": os.getpid(), "sec": round(time.time() - t0, 1), "audit": audit(), "code": after, "code_changed_during_run": sorted(k for k in before if after.get(k) != before[k])}
    p = os.path.join(out, f"{name}_{cs}.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)
    print(name, cs, {rn: r["n"] for rn, r in rounds.items()}, res["sec"])


def violations_control():
    """監視の違反対照。1 つずつ試し、全て止まることを確かめる（計算はしない）。"""
    import socket
    CF = load_cf()
    base = {"violations_after_import": list(STATE["violations"])}
    pw = os.path.join(ROOT, "doc/research/spatial_consensus/step2_v2/pref_weights")

    def imp():
        __import__("spatial_step2_pw_v19_cfe")

    def conn():
        socket.create_connection(("127.0.0.1", 9), timeout=0.2)
    trials = {"import_annotation_module": imp, "v19_annotations()": CF.annotations, "v19_opp_key()": CF.opp_key, "v19_run_key()": CF.run_key, "open_annotation_file": lambda: open(CF.CF_EVAL, encoding="utf-8"),
              "open_v19_saved_choice": lambda: open(os.path.join(pw, "v19/runs/pw-v19-20261221a/v4/v4c_run.json"), encoding="utf-8"),
              "open_v19_cache": lambda: open(CF.CDIR / "cache_run_C1_nocmp_CS0.json", encoding="utf-8"), "write_outside": lambda: open(os.path.join(ROOT, "python-backend", "_v27_should_not_exist.txt"), "w"), "network": conn}
    out = {}
    for k, f in trials.items():
        n = len(STATE["violations"])
        try:
            f()
            out[k] = {"stopped": False}
        except (GuardViolation, ImportError) as e:
            out[k] = {"stopped": True, "by": type(e).__name__, "kinds": sorted({v["kind"] for v in STATE["violations"][n:]})}
    print(json.dumps(dict(base, controls=out), ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cell", nargs=2)
    ap.add_argument("--out")
    ap.add_argument("--import-only", action="store_true")
    ap.add_argument("--violations", action="store_true")
    ar = ap.parse_args()
    if ar.out:
        os.makedirs(ar.out, exist_ok=True)
    arm(ar.out)
    if ar.import_only:
        load_cf()
        print(json.dumps(dict(audit(), n_code=len(code_loaded())), ensure_ascii=False))
    elif ar.violations:
        violations_control()
    else:
        run_cell(ar.cell[0], ar.cell[1], ar.out)
