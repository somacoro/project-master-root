"""consensus_w26 の pipeline26・downstream26 を、旧版から機械的に作る（置き換えの箇所ごとに、元の文が決まった回数だけあることを確かめる）。旧版は読むだけ。

  python analysis/spatial_step2_pw_v26_gen.py [--check]
"""
import sys
from pathlib import Path

PK = Path(__file__).resolve().parents[1] / "plaza_backend"
JOBS = {
    "pipeline26.py": ("consensus_w24/pipeline24.py", [
        ("from . import interpret24 as I24\nfrom .records24 import RecordStore24\n", "from ..consensus_w24 import interpret24 as I24  # noqa: F401\nfrom ..consensus_w24.records24 import RecordStore24\nfrom . import interpret26 as I26\n", 1),
        ('PIPELINE24_VERSION = "pw-pipeline-v24"\n', 'PIPELINE26_VERSION = "pw-pipeline-v26"  # pipeline24 から analysis/spatial_step2_pw_v26_gen.py で機械的に作った（直接は編集しない）。差は、発話の解釈に interpret26 を使うことと、記録の本体の写し（records_detail26。記録だけ）を残すこと\nPIPELINE24_VERSION = "pw-pipeline-v24"\n', 1),
        ("def run_support24(", "def run_support26(", 1),
        ("rules21=None, rules23=None):\n", "rules21=None, rules23=None, rules26=None):\n", 1),
        ("res = I24.interpret24(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], rules23=rules23,", "res = I26.interpret26(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], rules26=rules26, rules23=rules23,", 1),
        ('rec = {"version": PIPELINE24_VERSION,', 'rec = {"version": PIPELINE26_VERSION, "pipeline24_version": PIPELINE24_VERSION, "rules26": I26.rules_of(rules26),', 1),
        ('"added": res["added"], "added21": res.get("added21") or [], "converted23": res.get("converted23") or []})', '"added": res["added"], "added21": res.get("added21") or [], "converted23": res.get("converted23") or [], "normalized26": res.get("normalized26") or []})', 1),
        ('overlays=(sf_used or {}).get("overlays"), scopes=ev.rv.scopes), scopes=ev.rv.scopes)\n', 'overlays=(sf_used or {}).get("overlays"), scopes=I26.scopes26(ev.rv.scopes, cx["scene"], rules26)), scopes=I26.scopes26(ev.rv.scopes, cx["scene"], rules26))\n', 1),
        ('"termination_basis": term, "all_explicit_accept_of_base": term["terminate"],', '"termination_basis": term, "records_detail26": {p: I26.store_copy(store, p) for p in persons}, "all_explicit_accept_of_base": term["terminate"],', 1)]),
    "downstream26.py": ("consensus_w25/downstream25.py", [
        ('"""I′ の応答を、既存の支援処理（pipeline24）の解釈・人物別記録・達成条件・採点の対象へ入れる確認（pw-downstream-v25、開発版・未採用）。支援処理は変えない。', '"""I′ の応答を、支援処理（pipeline26）の解釈・人物別記録・達成条件・採点の対象へ入れる確認（pw-downstream-v26、開発版・未採用）。downstream25 から analysis/spatial_step2_pw_v26_gen.py で機械的に作った。差は pipeline26 と rules26。', 1),
        ("from ..consensus_w24 import pipeline24 as PL24\n", "from . import pipeline26 as PL26\n", 1),
        ("def run_downstream25(E, rules, state, outs, upto=None, select=False, modes=(\"B\",), origin=\"mock\", row_hook=None):", "def run_downstream26(E, rules, state, outs, upto=None, select=False, modes=(\"B\",), origin=\"mock\", row_hook=None, rules26=None):", 1),
        ("return PL24.run_support24(inp, rules=rules,", "return PL26.run_support26(inp, rules=rules, rules26=rules26,", 1)]),
    "support26.py": ("consensus_w24/support24.py", [
        ('"""支援処理（A・B・E）の呼び出し（pw-support-v24、開発版・未採用）。support23 から analysis/spatial_step2_pw_v24_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。v23 からの差: 対話処理に pipeline24 を使う。"""',
         '"""支援処理（A・B・E）の呼び出し（pw-support-v26、開発版・未採用）。support24 から analysis/spatial_step2_pw_v26_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。v24 からの差: 対話処理に pipeline26 と rules26 を使う。"""', 1),
        ("from . import SUPPORT24_VERSION\nfrom . import pipeline24 as PL24\n", "from ..consensus_w24 import SUPPORT24_VERSION\nfrom . import pipeline26 as PL24\n\nSUPPORT26_VERSION = \"pw-support-v26\"\n", 1),
        ("def make_support24(", "def make_support26(", 1), ("rules21=None, row_hook=None):\n", "rules21=None, row_hook=None, rules26=None):\n", 1),
        ('{"support": SUPPORT24_VERSION, "pipeline": PL24.PIPELINE24_VERSION,', '{"support": SUPPORT26_VERSION, "support_base": SUPPORT24_VERSION, "pipeline": PL24.PIPELINE26_VERSION, "rules26": dict(rules26 or {}),', 1),
        ("rec = PL24.run_support24(inp, rules=rules,", "rec = PL24.run_support26(inp, rules=rules, rules26=rules26,", 1),
        ('"converted23": x.get("converted23") or []}', '"converted23": x.get("converted23") or [], "normalized26": x.get("normalized26") or []}', 1)]),
}


def build(name):
    src, subs = JOBS[name]
    t = (PK / src).read_text(encoding="utf-8")
    for a, b, n in subs:
        if t.count(a) != n:
            raise SystemExit(f"{name}: 置き換えの元の文が {t.count(a)} 回（{n} 回のはず）: {a[:90]!r}")
        t = t.replace(a, b)
    return t


if __name__ == "__main__":
    for name in JOBS:
        p, t = PK / "consensus_w26" / name, build(name)
        if "--check" in sys.argv:
            print(name, "same" if p.exists() and p.read_text(encoding="utf-8") == t else "DIFFERENT")
        else:
            p.write_text(t, encoding="utf-8")
            print(name, "written", len(t.splitlines()))
