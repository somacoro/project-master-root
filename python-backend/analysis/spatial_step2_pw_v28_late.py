"""pw-dev-v28: 実送信の入口（spatial_step2_pw_v28_real.py）だけを読み込んだ状態から、後で読み込まれうるモジュールに、送信禁止の値を書くものがないことを、送信せずに調べる。調べ方の部品は v24 の版を使う（変えない）。"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "analysis"), str(ROOT)]
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v24_late as L  # noqa: E402

COMMAND_ONLY = L.COMMAND_ONLY | {("spatial_step2_pw_v25_real", "child_main"), ("spatial_step2_pw_v25", "main"), ("spatial_step2_pw_v24", "main"), ("spatial_step2_pw_v24_late", "scan"), ("spatial_step2_pw_v28_real", "child_main"), ("spatial_step2_pw_v28", "main")}      # 単独の命令と、この調査自身の部品


def scan():
    sys.argv = [sys.argv[0]]
    import spatial_step2_pw_v28_real  # noqa: F401
    loaded = {k: Path(m.__file__) for k, m in list(sys.modules.items()) if k != "__main__" and (getattr(m, "__file__", None) or "").startswith(str(ROOT)) and m.__file__.endswith(".py")}
    doors, out = {}, {}
    for k, p in loaded.items():
        for n, q, fn in L.imports(k, p, True):
            if n not in loaded:
                doors.setdefault((k, fn), {})[n] = q
    for d, first in doors.items():
        seen, todo = dict(first), list(first)
        while todo:
            k = todo.pop()
            for n, q, _ in L.imports(k, seen[k], False):
                if n not in loaded and n not in seen:
                    seen[n] = q
                    todo.append(n)
        out[d] = {"modules": len(seen), "writers": sorted(n for n, q in seen.items() if L.RX.search(q.read_text(encoding="utf-8")))}
    known = [n for n in ("spatial_step2_pw_report", "spatial_step2_pw_v3_report") if n in loaded]
    bad = {f"{k}.{fn}": v["writers"] for (k, fn), v in out.items() if v["writers"] and (k, fn) not in COMMAND_ONLY}
    return {"n_loaded": len(loaded), "n_doors": len(out), "drawing_modules_loaded_first": known, "writers_reachable_in_run": bad, "excluded_commands": sorted(f"{k}.{fn}" for (k, fn), v in out.items() if v["writers"] and (k, fn) in COMMAND_ONLY), "ok": not bad and len(known) == 2}


if __name__ == "__main__":
    print(json.dumps(scan(), ensure_ascii=False))
