"""pipeline15 の作り方（pipeline14.py の本体からの機械的な置き換えの表）と生成・照合。

  python analysis/spatial_step2_pw_v15_gen.py check   … 今の pipeline15.py が、pipeline14.py にこの表を当てたものと一致するか
  python analysis/spatial_step2_pw_v15_gen.py write   … pipeline15.py を書く（既にあって内容が違う時は止まる。--force で上書き）
置き換えの表 GEN15 は (旧, 新, 目的)。旧の文字列はちょうど 1 回だけ現れることを確かめてから置き換える。pipeline14.py は変えない。
"""
import sys
from pathlib import Path

HEADER = '''"""対話処理（pw-pipeline-v15、開発版・未採用）。引数は公開の入力実体だけ。

pipeline14.run_support14 の本体から、analysis/spatial_step2_pw_v15_gen.py の表 GEN15 の置き換えをして機械的に作った（旧版のファイルは変えていない）。
  1. interpret14 → interpret15（不要・十分性・条件付き・単位・構造化の否定の区別・守りたい対象と見送る操作・版と取得元。規則 rules15）
  2. RecordStore14 → RecordStore15（同じ目的群の順序に依らない代表、撤回で存在の既定の最低水準を失効、要求しないと希望の重なりの記録。規則 rules15r）
  3. 技術失敗（failures={発話ID: {kind, detail}}）を、空の根拠と区別して technical_failure として確定する（v14 の支援側は応答のない発話を空の根拠にしていた）。
     規則 fulltext_fill が入の時だけ原発話全文の規則で補い、その記録は rec["fulltext"] に別に残す（実LLM の成功に数えない）
  4. I′ の版（iprime_version）と出力の由来（output_origin: real_llm・saved_real_llm・mock・saved_mock・artificial）をイベントとログに記録する
  5. interpret12（I12）を読み込む（pipeline13・14 は読み込んでおらず、技術失敗の後の範囲への追加の補いで NameError になる経路だった。v14 では到達しなかった）
"""
'''

GEN15 = [
    ("from . import apply14 as A14\nfrom . import interpret14 as I14\nfrom .records14 import RecordStore14\n",
     "from ..consensus_w12 import interpret12 as I12\nfrom ..consensus_w14 import apply14 as A14\nfrom ..consensus_w14 import interpret14 as I14\nfrom . import interpret15 as I15\nfrom .records15 import RecordStore15\n",
     "v14 のモジュールを参照し、v15 の解釈・記録を読み込む。interpret12（I12）は pipeline13・14 で読み込まれていなかった（技術失敗の後の範囲への追加の補いの経路で未定義名。v14 では到達しない経路だった）"),
    ('PIPELINE14_VERSION = "pw-pipeline-v14"\n', 'PIPELINE15_VERSION = "pw-pipeline-v15"\nPIPELINE14_VERSION = "pw-pipeline-v14"\n'
     'LOG_SOURCE15 = {"real_llm": "iprime_llm", "saved_real_llm": "iprime_llm", "mock": "iprime_mock", "saved_mock": "iprime_mock", "artificial": "structured_input"}\n', "版の名前と出力の由来"),
    ("def run_support14(inp,", "def run_support15(inp,", "関数名"),
    ("rules13=None, rules14=None):", "rules13=None, rules14=None, rules15=None, rules15r=None, failures=None, iprime_version=None, output_origin=\"saved_real_llm\"):", "v15 の引数"),
    ("    store = RecordStore14(persons, cfg.get(\"store\"), compat_v6=compat, cascade=rules[\"withdraw_cascade\"], rules13=rules13)",
     "    store = RecordStore15(persons, cfg.get(\"store\"), compat_v6=compat, cascade=rules[\"withdraw_cascade\"], rules13=rules13, rules15r=rules15r)\n"
     "    if output_origin not in LOG_SOURCE15:\n"
     "        raise ValueError(f\"output_origin {output_origin!r}\")\n"
     "    failures = failures or {}", "記録と技術失敗の受け渡し"),
    ('    rec = {"version": PIPELINE14_VERSION, "pipeline13_version": PIPELINE13_VERSION, ',
     '    rec = {"version": PIPELINE15_VERSION, "pipeline14_version": PIPELINE14_VERSION, "rules15": dict(I15.RULES15_DEFAULT, **(rules15 or {})), "rules15r": dict(store.r15), "iprime_version": iprime_version, "output_origin": output_origin, "failures_given": sorted(failures), '
     '"pipeline13_version": PIPELINE13_VERSION, ', "版の記録"),
    ("            if redo and out is not None:\n                res = I14.interpret14(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], source_label=f\"{I3.IPRIME3_VERSION}(iprime_llm)\", rules=rules, scene_spec=cx[\"scene\"].spec, rules13=rules13, rules14=rules14,\n",
     "            fail15 = failures.get(uid) if (redo and not resumed) else None\n"
     "            if fail15 is not None:\n"
     "                if out is not None:\n"
     "                    raise EventLogError(f\"{uid}: 技術失敗と応答の両方が渡された\")\n"
     "                log.fail(uu, \"iprime_llm\" if output_origin in (\"real_llm\", \"saved_real_llm\") else \"iprime_mock\", fail15.get(\"kind\") or \"technical_failure\", fail15.get(\"detail\"))\n"
     "                rows = []\n"
     "                how = \"technical_failure_v15\"\n"
     "                rec[\"interpretation\"].append({\"utterance_id\": uid, \"round\": rname, \"how\": how, \"failure\": {kk: fail15.get(kk) for kk in (\"kind\", \"detail\", \"status\")}, \"counted_as_llm_success\": False})\n"
     "            elif redo and out is not None:\n"
     "                res = I15.interpret15(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], source_label=f\"{iprime_version or I3.IPRIME3_VERSION}(iprime_llm)\", rules=rules, scene_spec=cx[\"scene\"].spec, rules13=rules13, rules14=rules14,\n"
     "                                      rules15=rules15, iprime_version=iprime_version, output_origin=output_origin,\n",
     "技術失敗の確定と解釈"),
    ("                rows, _ = log.confirm5(uu, res[\"events\"], \"iprime_llm\", I3.IPRIME3_VERSION, store.version, res[\"validation\"])",
     "                rows, _ = log.confirm5(uu, res[\"events\"], LOG_SOURCE15[output_origin], iprime_version or I3.IPRIME3_VERSION, store.version, res[\"validation\"])", "ログの取得元と版"),
    ("            if redo and out is None and rules[\"fulltext_fill\"] and old.has(uid) and old.status_of(uid)[\"status\"] == \"technical_failure\":",
     "            if redo and out is None and rules[\"fulltext_fill\"] and (fail15 is not None or (old.has(uid) and old.status_of(uid)[\"status\"] == \"technical_failure\")):", "技術失敗の後の規則の補い（別の記録）"),
    ("                frow = {\"utterance_id\": uid, \"round\": rname, \"person\": p, \"status_kept\": \"technical_failure\", ",
     "                frow = {\"utterance_id\": uid, \"round\": rname, \"person\": p, \"status_kept\": \"technical_failure\", \"counted_as_llm_success\": False, \"failure_v15\": fail15 is not None, ", "補いの記録"),
]


def gen15(src):
    i = src.index("import copy")
    body = src[i:]
    for old, new, why in GEN15:
        n = body.count(old)
        if n != 1:
            raise ValueError(f"置き換え元が {n} 回現れる（1 回であるべき）: {why}: {old[:80]!r}")
        body = body.replace(old, new)
    return HEADER + body


def paths():
    pk = Path(__file__).resolve().parent.parent / "plaza_backend"
    return pk / "consensus_w14/pipeline14.py", pk / "consensus_w15/pipeline15.py"


def check():
    src, dst = paths()
    ok = dst.exists() and gen15(src.read_text(encoding="utf-8")) == dst.read_text(encoding="utf-8")
    print("pipeline15 == gen15(pipeline14):", ok, "| replacements:", len(GEN15))
    return ok


def write(force=False):
    src, dst = paths()
    body = gen15(src.read_text(encoding="utf-8"))
    if dst.exists() and dst.read_text(encoding="utf-8") != body and not force:
        raise SystemExit(f"{dst} が既にあり内容が違う（--force で上書き）")
    dst.write_text(body, encoding="utf-8")
    print("wrote", dst)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "write":
        write("--force" in sys.argv)
        sys.exit(0)
    sys.exit(0 if check() else 1)
