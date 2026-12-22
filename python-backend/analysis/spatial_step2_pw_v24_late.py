"""pw-dev-v24【3】・【4】: 実送信の入口（spatial_step2_pw_v24_real.py）だけを読み込んだ状態から、後で（関数の中で）読み込まれうるモジュールを洗い出し、送信禁止の値を書くものへ届く関数を列挙する。送信しない・何も書かない。

v23 の停止の原因（配置図の描画の時に遅れて読み込まれた旧スクリプトが、送信禁止の既定値を入れ直した）と同じ経路が残っていないことを、通しの確認とは別に確かめる。通しの確認の側のスクリプトが先に読み込んでしまうモジュールも、ここでは見える。
"""
import ast
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "analysis"), str(ROOT)]
os.environ["PLAZA_API_DISABLED"] = "1"
RX = re.compile(r"environ(\.setdefault\(\s*|\.update\(.*|\[)[\"']PLAZA_API_DISABLED[\"'](\]\s*=[^=]|\s*,|\s*:)")
COMMAND_ONLY = {("spatial_step2_pw_v13_h2b", "cmd_h5_fh"), ("spatial_step2_pw_v17", "batch_score"), ("spatial_step2_pw_v17", "main"), ("spatial_step2_pw_v18_cs", "cmd_env"), ("spatial_step2_pw_v24_real", "child_main")}      # 単独の命令・通しの練習だけが呼ぶ関数（実行 run の経路では呼ばれない）


def modfile(name):
    p = ROOT / "analysis" / (name.split(".")[0] + ".py")
    if p.exists() and "." not in name:
        return p
    q = ROOT / Path(*name.split("."))
    return next((c for c in (q.with_suffix(".py"), q / "__init__.py") if c.exists()), None)


def imports(name, path, only_lazy):
    out, pk = [], name if path.name == "__init__.py" else name.rpartition(".")[0]

    def add(n, fn):
        if isinstance(n, ast.Import):
            ns = [a.name for a in n.names]
        else:
            base = n.module or ""
            if n.level:
                b = pk.split(".")
                b = b[:len(b) - (n.level - 1)] if n.level > 1 else b
                base = ".".join(b + ([n.module] if n.module else []))
            ns = [base] + [f"{base}.{a.name}" for a in n.names]
        out.extend((x, modfile(x), fn) for x in ns if x and modfile(x))

    def walk(node, fn):
        for c in ast.iter_child_nodes(node):
            f = fn or (c.name if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)) else "lambda" if isinstance(c, ast.Lambda) else None)
            if isinstance(c, (ast.Import, ast.ImportFrom)) and (f or not only_lazy):
                add(c, f)
            walk(c, f)
    walk(ast.parse(path.read_text(encoding="utf-8")), None)
    return out


def scan():
    sys.argv = [sys.argv[0]]
    import spatial_step2_pw_v24_real  # noqa: F401
    loaded = {k: Path(m.__file__) for k, m in list(sys.modules.items()) if k != "__main__" and (getattr(m, "__file__", None) or "").startswith(str(ROOT)) and m.__file__.endswith(".py")}
    doors = {}                                                           # （読み込み済みのモジュール, 関数）→ そこから新しく読み込まれうるモジュール
    for k, p in loaded.items():
        for n, q, fn in imports(k, p, True):
            if n not in loaded:
                doors.setdefault((k, fn), {})[n] = q
    out = {}
    for d, first in doors.items():
        seen, todo = dict(first), list(first)
        while todo:
            k = todo.pop()
            for n, q, _ in imports(k, seen[k], False):
                if n not in loaded and n not in seen:
                    seen[n] = q
                    todo.append(n)
        out[d] = {"modules": len(seen), "writers": sorted(n for n, q in seen.items() if RX.search(q.read_text(encoding="utf-8")))}
    known = [n for n in ("spatial_step2_pw_report", "spatial_step2_pw_v3_report") if n in loaded and RX.search(loaded[n].read_text(encoding="utf-8"))]
    bad = {f"{k}.{fn}": v["writers"] for (k, fn), v in out.items() if v["writers"] and (k, fn) not in COMMAND_ONLY}
    return {"n_loaded": len(loaded), "doors": {f"{k}.{fn}": v for (k, fn), v in sorted(out.items())}, "drawing_modules_loaded_first": known, "writers_reachable_in_run": bad, "ok": not bad and len(known) == 2}


if __name__ == "__main__":
    print(json.dumps(scan(), ensure_ascii=False))
