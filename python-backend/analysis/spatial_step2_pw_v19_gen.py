"""pipeline19 の作り方（pipeline18.py の本体からの機械的な置き換えの表）と生成・照合。v18 の作り方（spatial_step2_pw_v18_gen.py）と同じ。

  python analysis/spatial_step2_pw_v19_gen.py check   … 今の pipeline19.py が、pipeline18.py にこの表を当てたものと一致するか
  python analysis/spatial_step2_pw_v19_gen.py write   … pipeline19.py を書く（既にあって内容が違う時は止まる。--force で上書き）
置き換えの表 GEN19 は (旧, 新, 目的)。旧の文字列はちょうど 1 回だけ現れることを確かめてから置き換える。pipeline18.py は変えない。
"""
import sys
from pathlib import Path

HEADER = '''"""対話処理（pw-pipeline-v19、開発版・未採用）。引数は公開の入力実体だけ。

pipeline18.run_support18 の本体から、analysis/spatial_step2_pw_v19_gen.py の表 GEN19 の置き換えをして機械的に作った（旧版のファイルは変えていない）。
  1. 選択した候補の適用を apply14 → apply19 にする。候補の提供者が返す「列挙に使った基準状態」（meta の enum_base_state19。config19.ScheduledEnv19）を適用にも使い、
     提示済みの基準案との配置の同一性と、形の候補が今の環境と同じことを確かめる。適用後の内容の鍵と採点した候補の一致の検査（state_mismatch）は v14 のまま
  2. 適用の失敗・方式の適用不能で止まる時も、候補数・集合ハッシュ・列挙の記録・選択結果を巡の記録に残す（v18 までは残らない）
  3. apply_probe19=True の時、選び直しだけの巡（提示済みの案に追従する巡を含む）でも、各方式の第一候補を同じ検査で適用できるかを確かめて記録する（配置は進めない）
  4. interpret18 → interpret19（数量の表明の局所修正。規則 rules19）
  5. RecordStore18 → RecordStore19（上限の言い直しの置換、撤回での数量を述べた下限の失効。規則 rules19r）
"""
'''

GEN19 = [
    ("from . import interpret18 as I18\nfrom .records18 import RecordStore18\n",
     "from ..consensus_w18 import interpret18 as I18\nfrom . import apply19 as A19\nfrom . import interpret19 as I19\nfrom .records19 import RecordStore19\n", "v18 のモジュールを参照し、v19 の適用・解釈・記録を読み込む"),
    ('PIPELINE18_VERSION = "pw-pipeline-v18"\n', 'PIPELINE19_VERSION = "pw-pipeline-v19"\nPIPELINE18_VERSION = "pw-pipeline-v18"\n', "版の名前"),
    ("def run_support18(inp,", "def run_support19(inp,", "関数名"),
    ("rules18=None, rules18r=None, origin_by_utterance=None, ignore_internal_termination=False):",
     "rules18=None, rules18r=None, origin_by_utterance=None, ignore_internal_termination=False, rules19=None, apply_probe19=False, rules19r=None):", "v19 の引数"),
    ('    store = RecordStore18(persons, cfg.get("store"), compat_v6=compat, cascade=rules["withdraw_cascade"], rules13=rules13, rules15r=rules15r, rules18r=rules18r)',
     '    store = RecordStore19(persons, cfg.get("store"), compat_v6=compat, cascade=rules["withdraw_cascade"], rules13=rules13, rules15r=rules15r, rules18r=rules18r, rules19r=rules19r)', "記録（上限の置換・撤回での数量の水準の失効）"),
    ('    rec = {"version": PIPELINE18_VERSION, ',
     '    rec = {"version": PIPELINE19_VERSION, "pipeline18_version": PIPELINE18_VERSION, "rules19": dict(I19.RULES19_DEFAULT, **(rules19 or {})), "rules19r": dict(store.r19), "apply_version": A19.APPLY19_VERSION, ', "版の記録"),
    ("                res = I18.interpret18(out, uu, ", "                res = I19.interpret19(out, uu, ", "解釈"),
    ("rules15=rules15, rules18=rules18, iprime_version=iprime_version, output_origin=origin_by_utterance.get(uid, output_origin),",
     "rules15=rules15, rules18=rules18, rules19=rules19, iprime_version=iprime_version, output_origin=origin_by_utterance.get(uid, output_origin),", "解釈の規則"),
    ("        sel, cands, meta, results, move_summary, named = None, None, None, {}, None, []\n",
     "        sel, cands, meta, results, move_summary, named = None, None, None, {}, None, []\n        enum_base19 = None\n", "列挙に使った基準状態"),
    ("                cands, meta = _call_provider(cand_provider, base_id, next_id, base_state, cx, named)\n",
     "                cands, meta = _call_provider(cand_provider, base_id, next_id, base_state, cx, named)\n"
     "                enum_base19 = meta.pop(\"enum_base_state19\", None) if isinstance(meta, dict) else None\n", "候補の提供者が返す、列挙に使った基準状態（記録には鍵だけを残す）"),
    ('        common = {"after_first_termination": after_term, ',
     '        if apply_probe19 and sel:\n'
     '            for mode in modes:\n'
     '                _st19, _al19, _chk19 = A19.apply_chosen19(cx["scene"], props[base_id]["state"], by[sel[mode]["chosen"]], [p_["state"] for p_ in props.values()], named, enum_base=enum_base19)\n'
     '                sel[mode]["apply_probe19"] = dict(_chk19, n_ops=len(by[sel[mode]["chosen"]]["ops"]), applied_all=bool(_st19 is not None and all(l["result"] == "applied" for l in _al19)))\n'
     '        common = {"after_first_termination": after_term, ', "各方式の第一候補を適用できるかの確認（配置は進めない）"),
    ('            rec["rounds"].append(dict(head, next=None, terminated="method_not_applicable", selection=sel, **common))\n',
     '            rec["rounds"].append(dict(head, next=None, terminated="method_not_applicable", selection=sel, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta}, **common))\n', "方式の適用不能でも候補の記録を残す"),
    ('        st_m, alog, apply_check = A14.apply_chosen14(cx["scene"], props[base_id]["state"], by[ch["chosen"]], [p_["state"] for p_ in props.values()], named)\n',
     '        st_m, alog, apply_check = A19.apply_chosen19(cx["scene"], props[base_id]["state"], by[ch["chosen"]], [p_["state"] for p_ in props.values()], named, enum_base=enum_base19)\n', "適用（基準状態の同一性の検査つき）"),
    ('            rec["rounds"].append(dict(head, next=None, terminated="apply_failed", apply_check=apply_check, selection=sel, **common))\n',
     '            rec["rounds"].append(dict(head, next=None, terminated="apply_failed", apply_check=apply_check, selection=sel, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta},\n'
     '                                      chosen={"cand_id": ch["chosen"], "ops": ch["ops"], "ops_text": ch["ops_text"]}, apply_log=alog, **common))\n', "適用の失敗でも候補数・集合ハッシュ・選択結果を残す"),
]


def gen19(src):
    i = src.index("import copy")
    body = src[i:]
    for old, new, why in GEN19:
        n = body.count(old)
        if n != 1:
            raise ValueError(f"置き換え元が {n} 回現れる（1 回であるべき）: {why}: {old[:80]!r}")
        body = body.replace(old, new)
    return HEADER + body


def paths():
    pk = Path(__file__).resolve().parent.parent / "plaza_backend"
    return pk / "consensus_w18/pipeline18.py", pk / "consensus_w19/pipeline19.py"


def check():
    src, dst = paths()
    ok = dst.exists() and gen19(src.read_text(encoding="utf-8")) == dst.read_text(encoding="utf-8")
    print("pipeline19 == gen19(pipeline18):", ok, "| replacements:", len(GEN19))
    return ok


def write(force=False):
    src, dst = paths()
    body = gen19(src.read_text(encoding="utf-8"))
    if dst.exists() and dst.read_text(encoding="utf-8") != body and not force:
        raise SystemExit("pipeline19.py は既にあり内容が違う（--force で上書き）")
    dst.write_text(body, encoding="utf-8")
    print("written", dst, len(body))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "write":
        write("--force" in sys.argv)
    else:
        sys.exit(0 if check() else 1)
