"""方式 B の採点表の保存と読み直し（pw-match-v28、開発版）。match24 の表（照合に使う列はそのまま）に、選択規則①・②の両方の未達数・F・M・同点の順・達成条件ごとの成否・操作を足す。候補の選択には影響しない。

同じ表から、①と②の第一候補、重みを替えた時の効用（満足度の列と重みの積）を、後から無送信で計算できる。
extra の列: [① の未達数, ② の未達数, 除いた自動の下限の未達数, F, M, 同点の順（公開の変更の少ない順の番号）, 達成条件の成否（1 達成・0 未達・- 対象外）, 操作]
"""
import json
import lzma
from pathlib import Path

from ..consensus_w24 import match24 as MT24
from ..consensus_w25 import match25 as MT25
from . import MATCH28_VERSION

EXTRA_COLS = ["unmet_rule1", "unmet_rule2", "unmet_auto_floor", "F", "M", "tie_rank", "met", "ops"]
OPK = ("op", "type", "slot", "id", "variant", "region", "region_id")


def _cond(c):
    return {k: c.get(k) for k in ("source", "ev_id", "person", "item", "scope", "utterance_id", "origin28", "ranking28") if c.get(k) is not None} | {"key": [str(x) for x in (c.get("key") or [])]}


def table_row28(mode, r, cands, cx, persons):
    by = {c["cand_id"]: c for c in cands}
    fill = lambda q: q if q is not None else {"U": 0.0, "s": {}}  # noqa: E731  重みのつく希望がない人は採点の行に欄がない（集約の対象外）。表には 0 と空で残し、weights が空であることで見分ける
    t = MT24.table_row24(mode, dict(r, rows=[dict(x, per_person={p: fill(x["per_person"].get(p)) for p in persons}) for x in r["rows"]]), cands, cx, persons, by)
    tie = {x["cand_id"]: i for i, x in enumerate(sorted(r["rows"], key=lambda x: (x["n_edits"], tuple(x["tie_key"]), x["order"])))}
    ex = {}
    for x in r["rows"]:
        ex[x["cand_id"]] = [x["unmet_rule1"], x["unmet_rule2"], x["unmet_auto_floor"], round(x["F"], 9), round(x["M"], 9), tie[x["cand_id"]], "".join("-" if c.get("met") is None else str(int(bool(c["met"]))) for c in x["conditions"]),
                            ["|".join(str(o[k]) for k in OPK if o.get(k) is not None) for o in by[x["cand_id"]]["ops"]]]
    return dict(t, table28={"version": MATCH28_VERSION, "selection_rule": r["selection_rule"], "chosen_rule1": r["chosen_rule1"], "levels": r["levels28"], "conditions": [_cond(c) for c in r["rows"][0]["conditions"]], "cols": EXTRA_COLS, "extra": ex, "n_ties": r["n_ties"], "ties": list(r["ties"])[:40]})


def first_by_rule(t, rule):
    """保存した表だけから、規則①・②の第一候補。"""
    j = {"1": 0, "2": 1}[rule]
    rows, ex = t["rows"], t["table28"]["extra"]
    return min(rows, key=lambda c: (rows[c][0] > 0, ex[c][j], rows[c][2], ex[c][5]))


def save_hook28(run_dir, d, m, persons, modes=("B",)):
    """採点の直後に、対話・方式・試行ごとの保存先へ残す。同じ試行の再計算では同じ内容だけを許し、違えば止める。"""
    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode not in modes or not r["rows"]:
            return None
        t = dict(table_row28(mode, r, cands, cx, persons), dialogue=d, method=m)
        p, old = MT25.table_path25(Path(run_dir), d, m, cx["next_id"]), load28(run_dir, d, m, cx["next_id"])
        if old is not None:
            if json.loads(json.dumps(t)) != old:
                raise RuntimeError("採点表の保存先に、違う内容の表がある")
            return None
        p.parent.mkdir(parents=True, exist_ok=True)
        q = p.with_suffix(".tmp")
        with lzma.open(q, "wt", encoding="utf-8", preset=2) as f:
            json.dump(t, f, ensure_ascii=False)
        q.replace(p)
        return None
    return hook


def load28(run_dir, d, m, nid):
    p = MT25.table_path25(Path(run_dir), d, m, nid)
    if not p.exists():
        return None
    with lzma.open(p, "rt", encoding="utf-8") as f:
        t = json.load(f)
    bad = MT25.table_problems25(t, d, m, nid)
    if bad:
        raise RuntimeError(f"採点表の中の対話・方式・試行が保存先と違う: {bad}")
    return t
