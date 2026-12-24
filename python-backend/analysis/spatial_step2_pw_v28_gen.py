"""consensus_w28 の pipeline28・support28・downstream28 を、v26 から機械的に作る（置き換えの箇所ごとに、元の文が決まった回数だけあることを確かめる）。旧版は読むだけ。

  python analysis/spatial_step2_pw_v28_gen.py [--check]
"""
import re
import sys
from pathlib import Path

PK = Path(__file__).resolve().parents[1] / "plaza_backend"
DOC = lambda name, what: f'"""{what}（pw-dev-v28）。consensus_w26/{name} から analysis/spatial_step2_pw_v28_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。\n\n差: 解釈に interpret28、人物別記録に RecordStore28、選択に select28（selection_rule）を使う。rules26・rules28・selection_rule は呼ぶ側が必ず渡す（既定値で補わない）。\n"""\n'  # noqa: E731
JOBS = {
    "pipeline28.py": ("consensus_w26/pipeline26.py", "対話処理", [
        ("from . import interpret26 as I26\n", "from ..consensus_w26 import interpret26 as I26\nfrom . import interpret28 as I28\nfrom . import select28 as SL28\nfrom .records28 import RecordStore28\n", 1),
        ("from ..consensus_w24.records24 import RecordStore24\n", "", 1),
        ("def run_support26(", "def run_support28(", 1),
        ("rules23=None, rules26=None):\n", "rules23=None, rules26=None, rules28=None, selection_rule=None):\n", 1),
        ("    R4.validate_support_input4(inp)\n", "    R4.validate_support_input4(inp)\n    if rules26 is None or selection_rule not in SL28.RULES:\n        raise ValueError(\"rules26・selection_rule を明示する\")\n    I28.rules_of28(rules28)\n", 1),
        ("store = RecordStore24(", "store = RecordStore28(", 1),
        ('res = I26.interpret26(out, uu, cx["X"], cx["vocab"], cx["order"], rules26=rules26,', 'res = I28.interpret28(out, uu, cx["X"], cx["vocab"], cx["order"], rules28=rules28, rules26=rules26,', 1),
        ('rec = {"version": PIPELINE26_VERSION,', 'rec = {"version": PIPELINE28_VERSION, "pipeline26_version": PIPELINE26_VERSION, "rules28": I28.rules_of28(rules28), "selection_rule": selection_rule,', 1),
        ('"normalized26": res.get("normalized26") or []})', '"normalized26": res.get("normalized26") or [], "receiver28": res.get("receiver28")})', 1),
        ("r = S10.score10(ev_use, cands, pms, og, base_cand, sel_settings, levels=levels,", "r = SL28.score28(ev_use, cands, pms, og, base_cand, sel_settings, selection_rule=selection_rule, levels=levels,", 1),
        ('sel[mode] = {"chosen": r["chosen"],', 'sel[mode] = {"chosen": r["chosen"], "selection_rule": r["selection_rule"], "chosen_rule1": r["chosen_rule1"], "levels28": r["levels28"], "unmet_rules28": {q_: r["by_id"][r["chosen"]][q_] for q_ in ("unmet_rule1", "unmet_rule2", "unmet_auto_floor")},', 1)]),
    "support28.py": ("consensus_w26/support26.py", "支援処理（A・B・E）の呼び出し", [
        ("from . import pipeline26 as PL24\n\nSUPPORT26_VERSION = \"pw-support-v26\"\n", "from ..consensus_w26.support26 import SUPPORT26_VERSION\nfrom . import pipeline28 as PL28\n\nSUPPORT28_VERSION = \"pw-support-v28\"\n", 1),
        ('def make_support26(E, rules, cs_name="CS0", spec_cs=None, modes=("A", "B", "E"), iprime_version=None, origin="mock", keep=None, inject=None, provider=None, rules21=None, row_hook=None, rules26=None):\n',
         'def make_support28(E, rules, *, cs_name, spec_cs, modes, iprime_version, origin, rules26, rules28, selection_rule, keep=None, inject=None, provider=None, rules21=None, row_hook=None):\n', 1),
        ('"support": SUPPORT26_VERSION, "support_base": SUPPORT24_VERSION, "pipeline": PL24.PIPELINE26_VERSION, "rules26": dict(rules26 or {}),', '"support": SUPPORT28_VERSION, "support_base": SUPPORT26_VERSION, "support_base24": SUPPORT24_VERSION, "pipeline": PL28.PIPELINE28_VERSION, "rules26": dict(rules26), "rules28": dict(rules28), "selection_rule": selection_rule, "modes": list(modes), "spec_cs": "environment" if spec_cs is None else "given",', 1),
        ("rec = PL24.run_support26(inp, rules=rules, rules26=rules26,", "rec = PL28.run_support28(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule,", 1),
        ("except (PL24.PlanMismatch20, PL20.PlanMismatch20) as e:", "except (PL28.PlanMismatch20, PL20.PlanMismatch20) as e:", 1),
        ('"normalized26": x.get("normalized26") or []}', '"normalized26": x.get("normalized26") or [], "receiver28": x.get("receiver28")}', 1),
        ('"chosen": {m: sel[m].get("chosen") for m in sel},', '"chosen": {m: sel[m].get("chosen") for m in sel}, "selection28": {m: {q: sel[m].get(q) for q in ("selection_rule", "chosen_rule1", "levels28", "unmet_rules28", "decided_by", "n_ties")} for m in sel}, "records_detail": rr.get("records_detail26"),', 1)]),
    "downstream28.py": ("consensus_w26/downstream26.py", "保存した応答の再入力", [
        ("from . import pipeline26 as PL26\n", "from . import pipeline28 as PL28\n", 1),
        ("def run_downstream26(", "def run_downstream28(", 1),
        ("row_hook=None, rules26=None):\n", "row_hook=None, rules26=None, rules28=None, selection_rule=None):\n", 1),
        ("return PL26.run_support26(inp, rules=rules, rules26=rules26,", "return PL28.run_support28(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule,", 1)]),
}


def build(name):
    src, what, subs = JOBS[name]
    t = (PK / src).read_text(encoding="utf-8")
    t = DOC(src.split("/")[1], what) + t[t.index('"""', 3) + 4:]
    for a, b, n in subs:
        if t.count(a) != n:
            raise SystemExit(f"{name}: 置き換えの元の文が {t.count(a)} 回（{n} 回のはず）: {a[:90]!r}")
        t = t.replace(a, b)
    if name == "pipeline28.py":
        t, n = re.subn(r'(?m)^(PIPELINE26_VERSION = "[^"]+").*$', r'\1\nPIPELINE28_VERSION = "pw-pipeline-v28"', t)
        if n != 1:
            raise SystemExit("PIPELINE26_VERSION の行が一つでない")
    return t


if __name__ == "__main__":
    for name in JOBS:
        p, t = PK / "consensus_w28" / name, build(name)
        if "--check" in sys.argv:
            print(name, "same" if p.exists() and p.read_text(encoding="utf-8") == t else "DIFFERENT")
        else:
            p.write_text(t, encoding="utf-8")
            print(name, "written", len(t.splitlines()))
