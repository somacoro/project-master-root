"""意味の判断を 1 発話ずつ行うための表示と下書き（送信しない。pw-dev-v31）。前の発話の判断を書くまで、次の発話を表示しない。最後に compare の judge で固定する。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_judge_step.py <束の md> <下書きの JSON>            … 次の 1 発話（その時点までに本人が見ていた公開情報）を表示
  （同じ）… <束の md> <下書きの JSON> '<判断の行の JSON の配列>'                                             … 直前に表示した発話の判断を足し、次を表示
"""
import datetime
import json
import sys
from pathlib import Path


def main(md, draft, rows=None):
    secs = Path(md).read_text(encoding="utf-8").split("\n## ")[1:]
    ids, f = [s.split("（")[0] for s in secs], Path(draft)
    d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"rows": [], "done": [], "shown": []}
    if rows is not None:
        cur, xs = d["shown"][-1], json.loads(rows)
        if cur in d["done"] or not xs or any(x["utterance_id"] != cur for x in xs):
            raise SystemExit(f"直前に表示した {cur} の判断だけを、一度だけ書ける")
        d["rows"] += xs
        d["done"].append(cur)
        d.setdefault("at", {})[cur] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    if d["shown"] and d["shown"][-1] not in d["done"]:
        n = ids.index(d["shown"][-1])                                         # まだ判断していない発話を、もう一度表示する
    else:
        n = len(d["done"])
        if n < len(ids):
            d["shown"].append(ids[n])
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print("終わり" if n >= len(ids) else f"[{n + 1}/{len(ids)}] ## " + (secs[n] if len(sys.argv) > 4 or n < 2 else brief(secs[n])))


def brief(s):
    """直前までに読んだ発話は繰り返さず、最新の案と、この発話だけを表示する。"""
    head, rest = s.split("見えていた案:", 1)
    plans, me = rest.split("**判断する発話**", 1)
    ps = [x for x in plans.strip().splitlines() if x.startswith("- ")]
    return head.splitlines()[0] + "\n（見えていた発話は、前の巡までに判断した発話と同じ）\n最新の案: " + (ps[-1] if ps else "なし") + "\n**判断する発話**" + me


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
