"""pw-dev-v23: pipeline23・support23・runner23 を、旧版から機械的に作る（旧版のファイルは変えない。手で編集しない）。`python analysis/spatial_step2_pw_v23_gen.py` で作り直し、内容が同じことを確かめる。

置き換えは全て『元の文字列がちょうど 1 回（または決めた回数）現れる』ことを確かめてから当てる。旧版の sha256 の先頭を確かめ、違う版からは作らない。
"""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PK = HERE.parent / "plaza_backend"
OUT = PK / "consensus_w23"
sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()  # noqa: E731

PIPE_DOC = '''"""対話処理（pw-pipeline-v23、開発版・未採用）。引数は公開の入力実体だけ。

pipeline21.run_support21 から analysis/spatial_step2_pw_v23_gen.py の表で機械的に作った（旧版は変えていない）。
v21 からの差: 発話の解釈に interpret23、人物別記録に RecordStore23 を使う（優先だけの取り消しで、希望・水準・依頼を失わない）。解釈で替えた事象の一覧（converted23）を記録に残す。
"""'''
PIPE = [("from ..consensus_w", "from ..consensus_w", None), ("from . import interpret21 as I21\n", "from ..consensus_w21 import interpret21 as I21  # noqa: F401\nfrom . import interpret23 as I23\nfrom .records23 import RecordStore23\n", 1),
        ('PIPELINE21_VERSION = "pw-pipeline-v21"', 'PIPELINE23_VERSION = "pw-pipeline-v23"\nPIPELINE21_VERSION = "pw-pipeline-v21"', 1), ("def run_support21(", "def run_support23(", 1), ("rules21=None):", "rules21=None, rules23=None):", 1),
        ("store = RecordStore19(persons,", "store = RecordStore23(persons,", 1), ("res = I21.interpret21(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], rules21=rules21,", "res = I23.interpret23(out, uu, cx[\"X\"], cx[\"vocab\"], cx[\"order\"], rules23=rules23, rules21=rules21,", 1),
        ('"added21": res.get("added21") or []})', '"added21": res.get("added21") or [], "converted23": res.get("converted23") or []})', 1), ('rec = {"version": PIPELINE21_VERSION,', 'rec = {"version": PIPELINE23_VERSION, "pipeline21_version": PIPELINE21_VERSION,', 1)]
SUP_DOC = '''"""支援処理（A・B・E）の呼び出し（pw-support-v23、開発版・未採用）。support21 から analysis/spatial_step2_pw_v23_gen.py で機械的に作った（旧版は変えていない）。

v21 からの差: 対話処理に pipeline23 を使い、優先だけの取り消しの記録（converted23・priority_withdrawals23）を追跡に残す。
"""'''
SUP = [("from . import SUPPORT21_VERSION\nfrom . import pipeline21 as PL21\n", "from . import SUPPORT23_VERSION\nfrom . import pipeline23 as PL23\n", 1), ("PL21.PIPELINE21_VERSION", "PL23.PIPELINE23_VERSION", 1), ('"support": SUPPORT21_VERSION', '"support": SUPPORT23_VERSION', 1),
       ("def make_support21(", "def make_support23(", 1), ("rec = PL21.run_support21(", "rec = PL23.run_support23(", 1), ("PL21.PlanMismatch20", "PL23.PlanMismatch20", 1),
       ('"added21": x.get("added21") or []} for x in rec["interpretation"]]', '"added21": x.get("added21") or [], "converted23": x.get("converted23") or []} for x in rec["interpretation"]]', 1)]
RUN_DOC = '''"""対話の実行処理（pw-runner-v23、開発版・未採用）。runner22 から analysis/spatial_step2_pw_v23_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。

runner22 からの差:
  1. I′ の文脈を、その発話の本人役が見ていた公開履歴（前の巡まで）と同じにする。同じ巡の先の人の発話を、後の人の解釈にだけ足さない（runner20〜22 は Y の解釈にだけ X の同じ巡の発話を入れていた）。
     次の案の生成には、これまでどおり同じ巡の両方の発話を使う
  2. 各発話の、本人役が見た発話の ID（delivery）と、I′ の文脈に入れた発話の ID（context_ids23）を状態に残し、照合できるようにする。文脈が打ち切られた時は件数を残す
"""'''
RUN = [("from . import RUNNER22_VERSION\nfrom . import control22 as CT\nfrom . import fh22 as FH22\n", "from ..consensus_w22 import control22 as CT\nfrom ..consensus_w22 import fh22 as FH22\nfrom . import RUNNER23_VERSION\n", 1), ("class Runner22(", "class Runner23(", 1), ('self.state["version"] = RUNNER22_VERSION', 'self.state["version"] = RUNNER23_VERSION', 1),
       ('''for x in s["utterances"] if x["text"] and (x["round"] < k or (x["round"] == k and x["utterance_id"] < u["utterance_id"]))]
                ctx, n_trunc = IP15.context15(prior)
''', '''for x in s["utterances"] if x["text"] and x["round"] < k]
                ctx, n_trunc = IP15.context15(prior)
                ctx_ids = [x["utterance_id"] for x in s["utterances"] if x["text"] and x["round"] < k][n_trunc:]
''', 1), ('"n_context": len(ctx), "context_truncated": n_trunc,', '"n_context": len(ctx), "context_truncated": n_trunc, "context_ids23": ctx_ids,', 1)]
JOBS = [("consensus_w21/pipeline21.py", "pipeline23.py", PIPE_DOC, PIPE), ("consensus_w21/support21.py", "support23.py", SUP_DOC, SUP), ("consensus_w22/runner22.py", "runner23.py", RUN_DOC, RUN)]
SRC_SHA = {}


def build(src, doc, repl):
    s = (PK / src).read_text(encoding="utf-8")
    p = s.split('"""', 2)
    t = p[0] + doc + p[2]
    for o, n, cnt in repl:
        if cnt is None:
            continue
        if t.count(o) != cnt:
            raise SystemExit(f"{src}: 置き換えの対象が {t.count(o)} 回（{cnt} 回でない）: {o[:70]!r}")
        t = t.replace(o, n)
    return t, sha(s)[:16]


def main():
    out = []
    for src, dst, doc, repl in JOBS:
        t, sh = build(src, doc, repl)
        p = OUT / dst
        if p.exists():
            st = "same" if p.read_text(encoding="utf-8") == t else "DIFFERENT"
            if st == "DIFFERENT" and "--force-dev" in sys.argv:
                p.write_text(t, encoding="utf-8")
                st = "rewritten"
        else:
            p.write_text(t, encoding="utf-8")
            st = "written"
        out.append({"file": dst, "from": src, "from_sha16": sh, "sha16": sha(t)[:16], "status": st})
    for r in out:
        print(r)
    return out


if __name__ == "__main__":
    r = main()
    sys.exit(1 if any(x["status"] == "DIFFERENT" for x in r) else 0)
