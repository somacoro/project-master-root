"""pipeline18 の作り方（pipeline15.py の本体からの機械的な置き換えの表）と生成・照合。v15 の作り方（spatial_step2_pw_v15_gen.py）と同じ。

  python analysis/spatial_step2_pw_v18_gen.py check   … 今の pipeline18.py が、pipeline15.py にこの表を当てたものと一致するか
  python analysis/spatial_step2_pw_v18_gen.py write   … pipeline18.py を書く（既にあって内容が違う時は止まる。--force で上書き）
置き換えの表 GEN18 は (旧, 新, 目的)。旧の文字列はちょうど 1 回だけ現れることを確かめてから置き換える。pipeline15.py は変えない。
"""
import sys
from pathlib import Path

HEADER = '''"""対話処理（pw-pipeline-v18、開発版・未採用）。引数は公開の入力実体だけ。

pipeline15.run_support15 の本体から、analysis/spatial_step2_pw_v18_gen.py の表 GEN18 の置き換えをして機械的に作った（旧版のファイルは変えていない）。
  1. interpret15 → interpret18（数量の条件・対象を持つ不満の対象の記録・今回だけの譲歩の求める側の依頼・規則の経路を落とす切り分け。規則 rules18）
  2. RecordStore15 → RecordStore18（記録だけの種類: critique_target18・unmet_op_expired18。規則 rules18r）
  3. 出力の由来を発話ごとに渡せる（origin_by_utterance={発話ID: 由来}。ない発話は output_origin）。人工の先行履歴と実応答の対象の発話を同じ対話で区別する
  4. 選んだ案で未達のまま外れる今回だけの操作の依頼を記録する（RecordStore18.note_unmet_ops18）
  5. ignore_internal_termination=True の時、I′ の解釈に基づく内部の終了判定（全員受容）で止めず、判定を記録だけにする（共通の終了基準を公開の明示反応に置く実行で使う）
"""
'''

GEN18 = [
    ("from . import interpret15 as I15\nfrom .records15 import RecordStore15\n",
     "from ..consensus_w15 import interpret15 as I15\nfrom . import interpret18 as I18\nfrom .records18 import RecordStore18\n", "v15 のモジュールを参照し、v18 の解釈・記録を読み込む"),
    ('PIPELINE15_VERSION = "pw-pipeline-v15"\n', 'PIPELINE18_VERSION = "pw-pipeline-v18"\nPIPELINE15_VERSION = "pw-pipeline-v15"\n', "版の名前"),
    ("def run_support15(inp,", "def run_support18(inp,", "関数名"),
    ('failures=None, iprime_version=None, output_origin="saved_real_llm"):',
     'failures=None, iprime_version=None, output_origin="saved_real_llm", rules18=None, rules18r=None, origin_by_utterance=None, ignore_internal_termination=False):', "v18 の引数"),
    ('        if term["terminate"] and not follow:\n            stop = "all_explicit_accept"\n',
     '        if term["terminate"] and not follow and ignore_internal_termination:\n'
     '            head["internal_termination18"] = {"would_terminate": True, "reason": "all_explicit_accept", "ignored": True, "statuses": term["statuses"],\n'
     '                                              "note": "I′ の解釈に基づく内部の終了判定。共通の終了基準（公開の明示反応）を使う実行では、この判定だけで止めない（記録だけ）"}\n'
     '        elif not follow:\n'
     '            head["internal_termination18"] = {"would_terminate": bool(term["terminate"]), "ignored": False, "statuses": term["statuses"]}\n'
     '        if term["terminate"] and not follow and not ignore_internal_termination:\n            stop = "all_explicit_accept"\n', "内部の終了判定を記録だけにする切替（共通の終了基準を使う実行）"),
    ('    store = RecordStore15(persons, cfg.get("store"), compat_v6=compat, cascade=rules["withdraw_cascade"], rules13=rules13, rules15r=rules15r)',
     '    store = RecordStore18(persons, cfg.get("store"), compat_v6=compat, cascade=rules["withdraw_cascade"], rules13=rules13, rules15r=rules15r, rules18r=rules18r)\n'
     '    origin_by_utterance = origin_by_utterance or {}\n'
     '    for o18 in origin_by_utterance.values():\n'
     '        if o18 not in LOG_SOURCE15:\n'
     '            raise ValueError(f"origin_by_utterance {o18!r}")', "記録と発話ごとの由来"),
    ('    rec = {"version": PIPELINE15_VERSION, "pipeline14_version": PIPELINE14_VERSION, ',
     '    rec = {"version": PIPELINE18_VERSION, "pipeline15_version": PIPELINE15_VERSION, "rules18": dict(I18.RULES18_DEFAULT, **{k: (sorted(v) if isinstance(v, (set, frozenset)) else v) for k, v in (rules18 or {}).items()}), "rules18r": dict(store.r18), '
     '"origin_by_utterance": dict(origin_by_utterance), "pipeline14_version": PIPELINE14_VERSION, ', "版の記録"),
    ('                res = I15.interpret15(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{iprime_version or I3.IPRIME3_VERSION}(iprime_llm)", rules=rules, scene_spec=cx["scene"].spec, rules13=rules13, rules14=rules14,\n'
     '                                      rules15=rules15, iprime_version=iprime_version, output_origin=output_origin,\n',
     '                res = I18.interpret18(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{iprime_version or I3.IPRIME3_VERSION}(iprime_llm)", rules=rules, scene_spec=cx["scene"].spec, rules13=rules13, rules14=rules14,\n'
     '                                      rules15=rules15, rules18=rules18, iprime_version=iprime_version, output_origin=origin_by_utterance.get(uid, output_origin),\n', "解釈"),
    ('                rows, _ = log.confirm5(uu, res["events"], LOG_SOURCE15[output_origin], iprime_version or I3.IPRIME3_VERSION, store.version, res["validation"])',
     '                rows, _ = log.confirm5(uu, res["events"], LOG_SOURCE15[origin_by_utterance.get(uid, output_origin)], iprime_version or I3.IPRIME3_VERSION, store.version, res["validation"])', "ログの取得元（発話ごと）"),
    ('        ch = sel[apply_mode]\n',
     '        ch = sel[apply_mode]\n'
     '        n_exp18 = store.note_unmet_ops18(by_cond18(results[apply_mode]), base_id, next_id, rname) if apply_mode in results else 0\n', "未達のまま外れる今回だけの依頼の記録"),
    ('class _Eval13(M13.Evaluator13):',
     'def by_cond18(r):\n'
     '    """選んだ候補の達成条件（person・valid・met つき）。"""\n'
     '    return r["by_id"][r["chosen"]].get("conditions") or []\n\n\n'
     'class _Eval13(M13.Evaluator13):', "選んだ候補の達成条件の取り出し"),
]


def gen18(src):
    i = src.index("import copy")
    body = src[i:]
    for old, new, why in GEN18:
        n = body.count(old)
        if n != 1:
            raise ValueError(f"置き換え元が {n} 回現れる（1 回であるべき）: {why}: {old[:80]!r}")
        body = body.replace(old, new)
    return HEADER + body


def paths():
    pk = Path(__file__).resolve().parent.parent / "plaza_backend"
    return pk / "consensus_w15/pipeline15.py", pk / "consensus_w18/pipeline18.py"


def check():
    src, dst = paths()
    ok = dst.exists() and gen18(src.read_text(encoding="utf-8")) == dst.read_text(encoding="utf-8")
    print("pipeline18 == gen18(pipeline15):", ok, "| replacements:", len(GEN18))
    return ok


def write(force=False):
    src, dst = paths()
    body = gen18(src.read_text(encoding="utf-8"))
    if dst.exists() and dst.read_text(encoding="utf-8") != body and not force:
        raise SystemExit("pipeline18.py は既にあり内容が違う（--force で上書き）")
    dst.write_text(body, encoding="utf-8")
    print("written", dst, len(body))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "write":
        write("--force" in sys.argv)
    else:
        sys.exit(0 if check() else 1)
