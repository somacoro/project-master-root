"""pipeline14 の作り方（pipeline13.py の本体からの機械的な置き換えの表）と照合。

  python analysis/spatial_step2_pw_v14_gen.py check   … 今の pipeline14.py が、pipeline13.py にこの表を当てたものと一致するか
置き換えの表 GEN14 は (旧, 新, 目的)。旧の文字列はちょうど 1 回だけ現れることを確かめてから置き換える。
"""
import sys
from pathlib import Path

HEADER = '''"""対話処理（pw-pipeline-v14、開発版・未採用）。引数は公開の入力実体だけ。

pipeline13.run_support13 の本体から、analysis/spatial_step2_pw_v14_gen.py の表 GEN14 の置き換えをして機械的に作った（旧版のファイルは変えていない）。
  1. interpret13 → interpret14（ステージの接続と設置場所、保留と重なる別経路の読み、否定の区別、最低水準の由来。規則 rules14）
  2. RecordStore13 → RecordStore14（記録だけの種類、撤回の連動の追加、名指しの対象の消失）
  3. 選択の後の適用を、旧来の scene_w.apply_edits（順に適用し一部の不成立でも次案にする）から apply14.apply_chosen14（apply13 で組合せとして検証し、採点した候補の配置と内容の鍵が一致する時だけ次案にする）に替える
  4. B（Bplus）で格子の仮説が 0 の人物（K≥11）がいる時、その方式の選択に status=not_applicable を付け、その方式を適用する対話は method_not_applicable で止める（人物間の集約・選択順序は変えない）
"""
'''

GEN14 = [
    ("from . import conditions13 as CD13\nfrom . import interpret13 as I13\nfrom . import measures13 as M13\nfrom .records13 import RecordStore13\n",
     "from ..consensus_w13 import conditions13 as CD13\nfrom ..consensus_w13 import interpret13 as I13\nfrom ..consensus_w13 import measures13 as M13\nfrom . import apply14 as A14\nfrom . import interpret14 as I14\nfrom .records14 import RecordStore14\n",
     "v13 のモジュールを参照し、v14 の解釈・記録・適用を読み込む"),
    ('PIPELINE13_VERSION = "pw-pipeline-v13"', 'PIPELINE14_VERSION = "pw-pipeline-v14"\nPIPELINE13_VERSION = "pw-pipeline-v13"', "版の名前"),
    ("def run_support13(inp,", "def run_support14(inp,", "関数名"),
    ("surface=None, rules13=None):", "surface=None, rules13=None, rules14=None):", "rules14 の引数"),
    ("    store = RecordStore13(persons,", "    store = RecordStore14(persons,", "記録"),
    ('    rec = {"version": PIPELINE13_VERSION, ', '    rec = {"version": PIPELINE14_VERSION, "pipeline13_version": PIPELINE13_VERSION, "rules14": dict(I14.RULES14_DEFAULT, **(rules14 or {})), ', "版の記録"),
    ("                res = I13.interpret13(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], source_label=f\"{I3.IPRIME3_VERSION}(iprime_llm)\", rules=rules, scene_spec=cx[\"scene\"].spec, rules13=rules13,",
     "                res = I14.interpret14(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], source_label=f\"{I3.IPRIME3_VERSION}(iprime_llm)\", rules=rules, scene_spec=cx[\"scene\"].spec, rules13=rules13, rules14=rules14,",
     "解釈"),
    ("            named = store.named_targets(base_id) if rules[\"dedup\"] == \"named_id\" else []",
     "            named = store.named_targets(base_id, base_state) if rules[\"dedup\"] == \"named_id\" else []", "名指しの対象の消失"),
    ("                                                                 \"grid_hypotheses\": {p: (pms[p].get(\"budget\") or {}).get(\"grid_hypotheses\") for p in persons}})\n",
     "                                                                 \"grid_hypotheses\": {p: (pms[p].get(\"budget\") or {}).get(\"grid_hypotheses\") for p in persons}})\n"
     "                    na14 = [p for p in persons if mode in (\"B\", \"Bplus\") and pms[p].get(\"weights_status\") == \"no_hypothesis\"]\n",
     "適用不能の人物"),
    ("                                 \"suff_overrides_applied\": suff_applied or None}\n",
     "                                 \"suff_overrides_applied\": suff_applied or None}\n"
     "                    if na14:\n"
     "                        sel[mode].update(status=\"not_applicable\", not_applicable_persons=na14, not_applicable_note=\"格子の仮説が 0 の人物（K≥11）。その人物の効用は全候補で 0 になるので、通常の比較に数えない\")\n",
     "適用不能の明示"),
    ("        ch = sel[apply_mode]\n        st_m, alog = SW.apply_edits(cx[\"scene\"], SW.State.from_json(props[base_id][\"state\"]), ch[\"ops\"])\n        plist.append({\"proposal_id\": next_id, \"state\": st_m.to_json(), \"base_proposal_id\": base_id})\n",
     "        ch = sel[apply_mode]\n"
     "        if ch.get(\"status\") == \"not_applicable\":\n"
     "            rec[\"rounds\"].append(dict(head, next=None, terminated=\"method_not_applicable\", selection=sel, **common))\n"
     "            rec[\"terminated\"] = {\"reason\": \"method_not_applicable\", \"proposal_id\": base_id, \"round\": rname, \"n_proposals\": n_prop, \"persons\": ch.get(\"not_applicable_persons\")}\n"
     "            break\n"
     "        st_m, alog, apply_check = A14.apply_chosen14(cx[\"scene\"], props[base_id][\"state\"], by[ch[\"chosen\"]], [p_[\"state\"] for p_ in props.values()], named)\n"
     "        if st_m is None:\n"
     "            rec[\"rounds\"].append(dict(head, next=None, terminated=\"apply_failed\", apply_check=apply_check, selection=sel, **common))\n"
     "            rec[\"terminated\"] = {\"reason\": \"apply_failed\", \"proposal_id\": base_id, \"round\": rname, \"n_proposals\": n_prop, \"detail\": apply_check}\n"
     "            break\n"
     "        plist.append({\"proposal_id\": next_id, \"state\": st_m.to_json(), \"base_proposal_id\": base_id, \"env_key\": apply_check.get(\"env_key\"), \"state_key14\": apply_check.get(\"state_key\")})\n",
     "適用の一致（一部だけの適用をしない）"),
    ("modes_agree=len({sel[m][\"chosen\"] for m in modes}) == 1, applied_all=all(l[\"result\"] == \"applied\" for l in alog),",
     "modes_agree=len({sel[m][\"chosen\"] for m in modes}) == 1, applied_all=all(l[\"result\"] == \"applied\" for l in alog), apply_check=apply_check,", "適用の記録"),
]


def gen14(src):
    i = src.index("import copy")
    body = src[i:]
    for old, new, why in GEN14:
        n = body.count(old)
        if n != 1:
            raise ValueError(f"置き換え元が {n} 回現れる（1 回であるべき）: {why}: {old[:80]!r}")
        body = body.replace(old, new)
    return HEADER + body


def check():
    pk = Path(__file__).resolve().parent.parent / "plaza_backend"
    src = (pk / "consensus_w13/pipeline13.py").read_text(encoding="utf-8")
    cur = (pk / "consensus_w14/pipeline14.py").read_text(encoding="utf-8")
    ok = gen14(src) == cur
    print("pipeline14 == gen14(pipeline13):", ok, "| replacements:", len(GEN14))
    return ok


if __name__ == "__main__":
    sys.exit(0 if check() else 1)
