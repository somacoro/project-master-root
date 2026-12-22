"""consensus_w25 の transport25・savedscan25 を、v24 の版から機械的に作る（置き換えの箇所ごとに、元の文が決まった回数だけあることを確かめる）。旧版は読むだけ。

  python analysis/spatial_step2_pw_v25_gen.py [--check]
"""
import sys
from pathlib import Path

PK = Path(__file__).resolve().parents[1] / "plaza_backend"
JOBS = {
    "transport25.py": ("consensus_w24/transport24.py", [
        ('"""送信処理（pw-transport-v24、開発版・未採用）。transport23 から analysis/spatial_step2_pw_v24_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。順番と記録の形は保つ。\n',
         '"""送信処理（pw-transport-v25、開発版・未採用）。transport24 から analysis/spatial_step2_pw_v25_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。順番・予約・精算・停止・再試行の規則は transport24 と同じ。\n\n'
         'transport24 からの差（2 点だけ）:\n  1. 失敗・停止の行に、区分（failure_class。failure25）を足す。行の status は変えない\n  2. 公開発話の由来の照合に、この実行の記録に加えて、照合済みの旧い実行の公開発話の記録（sources。source25）を使える。検査の対象・目印・規則は変えない。sources がなければ transport24 と同じ\n\n以下は transport24 の説明。\n', 1),
        ("from . import TRANSPORT24_VERSION\nfrom . import control24 as CT\nfrom . import faults24 as FT\nfrom . import send24 as SD\n", "from ..consensus_w24 import control24 as CT\nfrom ..consensus_w24 import faults24 as FT\nfrom ..consensus_w24 import send24 as SD\nfrom . import TRANSPORT25_VERSION\nfrom . import failure25 as FL\n", 1),
        ("class Transport24(T22.Transport22):", "class Transport25(T22.Transport22):", 1),
        ('self._ready, self.body_sink = False, kw.pop("body_sink", None)', 'self._ready, self.body_sink, self.sources = False, kw.pop("body_sink", None), kw.pop("sources", None) or {}', 1),
        ('            kw.pop("halt", None)\n        return super()._w(', '            kw.pop("halt", None)\n        c = FL.outcome_class25(status, error=kw.get("error"), why=kw.get("why"), http_status=kw.get("http_status"), halt=kw.get("halt"))\n        if c is not None:\n            kw["failure_class"] = c\n        return super()._w(', 1),
        ('log = BD.public_log23(self.ledger.rows, tag["dialogue"], tag["method"], self.run_id)\n', 'log = BD.public_log23(self.ledger.rows, tag["dialogue"], tag["method"], self.run_id) + list(self.sources.get((tag["dialogue"], tag["method"])) or [])          # 旧い実行の公開発話は、照合済みの記録だけ\n', 1),
        ('__all__ = ["TRANSPORT24_VERSION", "Transport24", "CRASH_CODES24"]', '__all__ = ["TRANSPORT25_VERSION", "Transport25", "CRASH_CODES24"]', 1)]),
    "savedscan25.py": ("consensus_w24/savedscan24.py", [
        ('"""保存物の走査（pw-savedscan-v24、開発版・未採用）。', '"""保存物の走査（pw-savedscan-v25、開発版・未採用）。savedscan24 から analysis/spatial_step2_pw_v25_gen.py で機械的に作った。差は、説明に使う公開発話の記録に、照合済みの旧い実行の公開発話（sources）を足せることだけ。対象・目印・規則は変えない。\n', 1),
        ("from . import control24 as CT\n", "from ..consensus_w24 import control24 as CT\n", 1),
        ('VERSION24 = "pw-savedscan-v24"', 'VERSION24 = "pw-savedscan-v25"', 1),
        ("def scan_run24(run_dir, plan, markers_of, persons, eval_marks=(), private_figure_shas=(), run_id=None, extra_files=()):", "def scan_run25(run_dir, plan, markers_of, persons, eval_marks=(), private_figure_shas=(), run_id=None, extra_files=(), sources=None):", 1),
        ("logs = {(dl, m): BD.public_log23(j, dl, m, run_id) for dl, ms in plan for m in ms}", "logs = {(dl, m): BD.public_log23(j, dl, m, run_id) + list((sources or {}).get((dl, m)) or []) for dl, ms in plan for m in ms}", 1)]),
}


def build(name):
    src, subs = JOBS[name]
    t = (PK / src).read_text(encoding="utf-8")
    for a, b, n in subs:
        if t.count(a) != n:
            raise SystemExit(f"{name}: 置き換えの元の文が {t.count(a)} 回（{n} 回のはず）: {a[:80]!r}")
        t = t.replace(a, b)
    return t


if __name__ == "__main__":
    for name in JOBS:
        p, t = PK / "consensus_w25" / name, build(name)
        if "--check" in sys.argv:
            print(name, "same" if p.exists() and p.read_text(encoding="utf-8") == t else "DIFFERENT")
        else:
            p.write_text(t, encoding="utf-8")
            print(name, "written", len(t.splitlines()))
