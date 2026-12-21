"""pw-dev-v21: pipeline21 を pipeline20 から機械的に作る（依頼【3】①の局所修正。旧版のファイルは変えない）。

  python analysis/spatial_step2_pw_v21_gen.py        … consensus_w21/pipeline21.py を書く（既にあれば、作り直した内容と同じかを確かめるだけ。違えば止まる）

置き換え（GEN21）は全て「元の文字列がちょうど 1 回現れる」ことを確かめてから当てる。pipeline20 の版（sha256 の先頭）を確かめ、違う版からは作らない。
"""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PK = HERE.parent / "plaza_backend"
SRC = PK / "consensus_w20/pipeline20.py"
DST = PK / "consensus_w21/pipeline21.py"
SRC_SHA16 = "434b10cd9f0a1f36"

DOC21 = '''"""対話処理（pw-pipeline-v21、開発版・未採用）。引数は公開の入力実体だけ。

pipeline20.run_support20 の本体から、analysis/spatial_step2_pw_v21_gen.py の表 GEN21 の置き換えをして機械的に作った（旧版のファイルは変えていない）。
v20 からの差（依頼【3】①）: 発話の解釈に interpret21 を使う（数量のない今回限りの操作の依頼を、向き付きの今回限りの依頼か保留の記録として残す）。
記録に、解釈で足した事象の一覧（added21）と、対話処理の版（pw-pipeline-v21）を残す。ほかの処理は pipeline20 と同じ。
"""'''

GEN21 = [
    ("import", "from ..consensus_w19 import interpret19 as I19\n", "from ..consensus_w19 import interpret19 as I19\nfrom . import interpret21 as I21\n"),
    ("version", 'PIPELINE20_VERSION = "pw-pipeline-v20"', 'PIPELINE21_VERSION = "pw-pipeline-v21"\nPIPELINE20_VERSION = "pw-pipeline-v20"'),
    ("name", "def run_support20(", "def run_support21("),
    ("signature", "round_plan20=None, strict_base20=False, carry20=None):", "round_plan20=None, strict_base20=False, carry20=None, rules21=None):"),
    ("rec_version", 'rec = {"version": PIPELINE20_VERSION, "pipeline19_version": PIPELINE19_VERSION,', 'rec = {"version": PIPELINE21_VERSION, "pipeline20_version": PIPELINE20_VERSION, "rules21": dict(rules21 or {}), "pipeline19_version": PIPELINE19_VERSION,'),
    ("interpret", "res = I19.interpret19(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"],", "res = I21.interpret21(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], rules21=rules21,"),
    ("added", '"added": res["added"]})', '"added": res["added"], "added21": res.get("added21") or []})'),
]


def build():
    src = SRC.read_text(encoding="utf-8")
    sha = hashlib.sha256(src.encode("utf-8")).hexdigest()
    if not sha.startswith(SRC_SHA16):
        raise SystemExit(f"pipeline20 の版が違う（{sha[:16]}）")
    head, rest = src.split('"""', 2)[0], src.split('"""', 2)[2]
    s = head + DOC21 + rest
    log = []
    for name, old, new in GEN21:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"置き換え {name}: 元の文字列が {n} 回（1 回でない）")
        s = s.replace(old, new, 1)
        log.append({"name": name, "old_sha16": hashlib.sha256(old.encode()).hexdigest()[:16], "new_sha16": hashlib.sha256(new.encode()).hexdigest()[:16]})
    return s, sha, log


def main():
    s, sha, log = build()
    DST.parent.mkdir(parents=True, exist_ok=True)
    if DST.exists():
        if DST.read_text(encoding="utf-8") != s:
            raise SystemExit("pipeline21.py は既にあり、作り直した内容と違う（手で変えない。GEN21 を直して版を分ける）")
        print("pipeline21.py: same")
    else:
        DST.write_text(s, encoding="utf-8")
        print("pipeline21.py: written", hashlib.sha256(s.encode()).hexdigest()[:16])
    print("from pipeline20", sha[:16], "replacements", len(log))
    return log


if __name__ == "__main__":
    main()
    sys.exit(0)
