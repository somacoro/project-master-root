"""consensus_w29 の pipeline29・support29・downstream29 を、v28 から機械的に作る（置き換えの箇所ごとに、元の文が決まった回数だけあることを確かめる）。旧版は読むだけ。

  python analysis/spatial_step2_pw_v29_gen.py [--check]
"""
import re
import sys
from pathlib import Path

PK = Path(__file__).resolve().parents[1] / "plaza_backend"
DOC = lambda name, what: f'"""{what}（pw-dev-v29）。consensus_w28/{name} から analysis/spatial_step2_pw_v29_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。\n\n差: 解釈に interpret29、人物別記録に RecordStore29、採点と選択に live29（stage29・lam29 は呼ぶ側が必ず渡す）。再要求の判定に使う改善機会は carry20["opps29"] で受け取り、選択の記録に残す。\n"""\n'  # noqa: E731
JOBS = {
    "pipeline29.py": ("consensus_w28/pipeline28.py", "対話処理", [
        ("from . import interpret28 as I28\nfrom . import select28 as SL28\nfrom .records28 import RecordStore28\n", "from ..consensus_w28 import interpret28 as I28\nfrom ..consensus_w28 import select28 as SL28\nfrom . import interpret29 as I29\nfrom . import live29 as LV29\nfrom .records29 import RecordStore29\n", 1),
        ("def run_support28(", "def run_support29(", 1),
        ("rules28=None, selection_rule=None):\n", "rules28=None, selection_rule=None, stage29=None, lam29=None, n_proc29=1, sink29=None):\n", 1),
        ("    I28.rules_of28(rules28)\n", "    I28.rules_of28(rules28)\n    if stage29 not in LV29.SL.STAGES or lam29 is None:\n        raise ValueError(\"stage29・lam29 を明示する\")\n", 1),
        ("store = RecordStore28(", "store = RecordStore29(", 1),
        ("res = I28.interpret28(out, uu,", "res = I29.interpret29(out, uu,", 1),
        ('rec = {"version": PIPELINE28_VERSION,', 'rec = {"version": PIPELINE29_VERSION, "pipeline28_version": PIPELINE28_VERSION, "stage29": stage29, "lambda29": lam29,', 1),
        ('"receiver28": res.get("receiver28")})', '"receiver28": res.get("receiver28"), "receiver29": res.get("receiver29")})', 1),
        ("r = SL28.score28(ev_use, cands, pms, og, base_cand, sel_settings, selection_rule=selection_rule, levels=levels, rules=v10_part(v11_part(rules)), base_id=base_id, meaning_settings=meaning_settings, extra_conditions=extra,\n                                    named_ids=named, suff_ctx=suff_ctx)",
         "r = LV29.choose29(ev_use, cands, pms, og, base_cand, sel_settings, store=store, persons=persons, base_id=base_id, next_id=next_id, props=props, texts={u_[\"utterance_id\"]: u_[\"text\"] for u_ in inp[\"utterances\"]}, extra=extra,\n"
         "                                    named_ids=named, opps=(carry20 or {}).get(\"opps29\") or {}, stage=stage29, lam=lam29, meaning_settings=meaning_settings, n_proc=n_proc29, sink=sink29)", 1),
        ('"selection_rule": r["selection_rule"], "chosen_rule1": r["chosen_rule1"], "levels28": r["levels28"], "unmet_rules28": {q_: r["by_id"][r["chosen"]][q_] for q_ in ("unmet_rule1", "unmet_rule2", "unmet_auto_floor")},', '"selection_rule": r["selection_rule"], "v29": r["v29"],', 1),
        ('                    if na14:\n', '                    if r["status29"] not in ("ok", "method_not_applicable"):\n                        sel[mode].update(status29=r["status29"])\n                    if na14 or r["status29"] == "method_not_applicable":\n', 1),
        ('sel[mode].update(status="not_applicable", not_applicable_persons=na14,', 'sel[mode].update(status="not_applicable", not_applicable_persons=sorted(set(na14) | set(r["v29"]["not_applicable_persons"])) if r["status29"] == "method_not_applicable" else [],', 1),
        ('        st_m, alog, apply_check = A19.apply_chosen19(cx["scene"], props[base_id]["state"], by[ch["chosen"]],',
         '        if ch.get("status29"):                                       # v29: 幾何を守る候補がない・明示必須を満たす候補がない・必須を測れない時は、配置を出さない（妥協案は記録の試算だけ）\n'
         '            rec["rounds"].append(dict(head, next=None, terminated=ch["status29"], selection=sel, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta}, **common))\n'
         '            rec["terminated"] = {"reason": ch["status29"], "proposal_id": base_id, "round": rname, "n_proposals": n_prop}\n            break\n'
         '        st_m, alog, apply_check = A19.apply_chosen19(cx["scene"], props[base_id]["state"], by[ch["chosen"]],', 1),
    ]),
    "support29.py": ("consensus_w28/support28.py", "支援処理（B）の呼び出し", [
        ("from . import pipeline28 as PL28\n\nSUPPORT28_VERSION = \"pw-support-v28\"\n", "from ..consensus_w28.support28 import SUPPORT28_VERSION\nfrom . import pipeline29 as PL29\n\nSUPPORT29_VERSION = \"pw-support-v29\"\n", 1),
        ("            return dict(com, kind=reason, valid=False,", "            return dict(com, kind=kind_of29(reason), valid=False,", 1),
        ("def make_support28(E, rules,", "NO_LAYOUT29 = (\"no_valid_candidate\", \"hard_not_satisfiable_in_set\", \"hard_unmeasurable\")\n\n\ndef kind_of29(reason):\n    \"\"\"配置を出さない理由のうち、この版で足したものは、共通の区分『候補なし』（配置のない試行として続ける）に渡す。元の理由は detail と selection29 に残る。\"\"\"\n    return \"no_valid_proposal\" if reason in NO_LAYOUT29 else reason\n\n\ndef make_support28(E, rules,", 1),
        ("def make_support28(E, rules, *, cs_name, spec_cs, modes, iprime_version, origin, rules26, rules28, selection_rule,", "def make_support29(E, rules, *, cs_name, spec_cs, modes, iprime_version, origin, rules26, rules28, selection_rule, stage29, lam29, n_proc29=1, sink29=None,", 1),
        ('"support": SUPPORT28_VERSION, "support_base": SUPPORT26_VERSION,', '"support": SUPPORT29_VERSION, "support_base28": SUPPORT28_VERSION, "stage29": stage29, "lambda29": lam29, "support_base": SUPPORT26_VERSION,', 1),
        ('"pipeline": PL28.PIPELINE28_VERSION,', '"pipeline": PL29.PIPELINE29_VERSION,', 1),
        ("rec = PL28.run_support28(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule,", "rec = PL29.run_support29(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule, stage29=stage29, lam29=lam29, n_proc29=n_proc29, sink29=sink29,", 1),
        ("except (PL28.PlanMismatch20, PL20.PlanMismatch20) as e:", "except (PL29.PlanMismatch20, PL20.PlanMismatch20) as e:", 1),
        ('"receiver28": x.get("receiver28")}', '"receiver28": x.get("receiver28"), "receiver29": x.get("receiver29")}', 1),
        ('"selection28": {m: {q: sel[m].get(q) for q in ("selection_rule", "chosen_rule1", "levels28", "unmet_rules28", "decided_by", "n_ties")} for m in sel}', '"selection29": {m: dict({q: sel[m].get(q) for q in ("selection_rule", "status29", "decided_by", "n_ties")}, **(sel[m].get("v29") or {})) for m in sel}', 1),
    ]),
    "downstream29.py": ("consensus_w28/downstream28.py", "保存した応答の再入力", [
        ("from . import pipeline28 as PL28\n", "from . import pipeline29 as PL29\n", 1),
        ("def run_downstream28(", "def run_downstream29(", 1),
        ("rules28=None, selection_rule=None):\n", "rules28=None, selection_rule=None, stage29=None, lam29=None, n_proc29=1, sink29=None, carry20=None):\n", 1),
        ("return PL28.run_support28(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule,", "return PL29.run_support29(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule, stage29=stage29, lam29=lam29, n_proc29=n_proc29, sink29=sink29, carry20=carry20,", 1)]),
}


def build(name):
    src, what, subs = JOBS[name]
    t = (PK / src).read_text(encoding="utf-8")
    t = DOC(src.split("/")[1], what) + t[t.index('"""', 3) + 4:]
    for a, b, n in subs:
        if t.count(a) != n:
            raise SystemExit(f"{name}: 置き換えの元の文が {t.count(a)} 回（{n} 回のはず）: {a[:90]!r}")
        t = t.replace(a, b)
    if name == "pipeline29.py":
        t, n = re.subn(r'(?m)^(PIPELINE28_VERSION = "[^"]+").*$', r'\1\nPIPELINE29_VERSION = "pw-pipeline-v29"', t)
        if n != 1:
            raise SystemExit("PIPELINE28_VERSION の行が一つでない")
    return t


if __name__ == "__main__":
    for name in JOBS:
        p, t = PK / "consensus_w29" / name, build(name)
        if "--check" in sys.argv:
            print(name, "same" if p.exists() and p.read_text(encoding="utf-8") == t else "DIFFERENT")
        else:
            p.write_text(t, encoding="utf-8")
            print(name, "written", len(t.splitlines()))
