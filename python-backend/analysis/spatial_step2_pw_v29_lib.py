"""pw-dev-v29 の共通の部品（保存先・時刻・通常領域に書く前の検査・上書きしない保存・進捗）。送信しない。v28 以前の保存先には書かない。"""
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M28  # noqa: E402  読むだけ（目印の一覧と走査の関数だけを使う。保存の関数は使わない）

sys.argv = _ARGV
V, ROOT = M28.V, M28.ROOT
OUT29 = M28.OUT28.parent / "v29"
PROT, RUN29 = OUT29 / "protocol", OUT29 / "runs" / "pw-v29-20261224a"
EVAL_DIR, POSTHOC, PROGRESS = RUN29 / "evaluator_only", PROT / "posthoc_additions_v29.json", RUN29 / "progress.json"
PRIORITY, SPEC = PROT / "persona_and_evaluator_only" / "persona_priority_v29.json", PROT / "evaluator_only" / "eval_priority_v29.json"
TMP = Path(os.environ.get("PW29_TMP") or "/private/tmp/claude-501/s/124300343032/scratchpad/v29")
PRIVATE_PARTS = ("evaluator_only", "persona_and_evaluator_only")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
now = lambda: datetime.datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731
file_sha16, rel_root = M28.file_sha16, M28.rel_root


class BoundaryBlocked(Exception):
    pass


def markers29():
    """v28 までの目印＋順位の文＋v29 の評価側の識別値。"""
    from plaza_backend.consensus_w29 import persona29 as P29
    out = list(M28.markers())
    for ls in V.load(PRIORITY)["groups"].values():
        out += P29.markers29(ls)
    return out + ["EV" + "29-", "EXP" + "29-"]


def eval_dir(run_dir):
    """実対話の評価の置き場所。対話の保存先の中には書かない（保存物の走査は、評価側の識別値がその中のどこにあっても不合格にする）。"""
    p = RUN29 / "evaluator_only" / "eval29" / Path(run_dir).name
    p.mkdir(parents=True, exist_ok=True)
    return p


def check_normal(text, kind, where):
    hs = M28.hit_indexes(text, markers29())
    if hs:
        raise BoundaryBlocked(f"{kind}: {where} に本人役・評価側の情報との一致 {len(hs)} 種。通常領域には書かない")


def save(rel, obj, base=None):
    """上書きしない保存。内容が違えば *.rerunN.json。通常領域は書く前に検査する。"""
    p = (base or RUN29) / rel
    txt = json.dumps(obj, ensure_ascii=False, indent=1, default=str) + "\n"
    if not any(x in p.parts for x in PRIVATE_PARTS):
        check_normal(txt, "save", str(rel))
    p.parent.mkdir(parents=True, exist_ok=True)
    n, q = 0, p
    while q.exists():
        if q.read_text(encoding="utf-8") == txt:
            return q
        n += 1
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
    q.write_text(txt, encoding="utf-8")
    return q


def latest(p):
    p = Path(p)
    xs = [p] if p.exists() else []
    xs += sorted(p.parent.glob(p.stem + ".rerun*" + p.suffix), key=lambda q: int(q.stem.rsplit("rerun", 1)[1])) if p.parent.exists() else []
    return xs[-1] if xs else None


def prereg_ok():
    return hashlib.sha256((PROT / "prereg_v29.json").read_bytes()).hexdigest() == (PROT / "prereg_v29.sha256").read_text(encoding="utf-8").split()[0]


UNITS = [
    ("1_cause", "第 1 段階: 4 時点の選択の原因"), ("2_impl", "第 2 段階: 実装と固定作例"), ("3_replay", "無送信の比較 D0〜D3・T1〜T4・一次提出用の速報"),
    ("4_ready", "第 3 段階の準備: 偽通信の統合確認・再見積り・開始条件"), ("5_d5", "実対話 1 班×5 班と速報"), ("6_d3", "実対話 1 班×3 班（条件が成立した時だけ）"), ("7_docs", "結果書・図・終了時の照合・正本の更新"),
]


def progress(unit=None, status=None, note=None, files=(), resume=None):
    """作業単位ごとの状態。変更ファイル・未完了・再開の方法を残す。"""
    d = V.load(PROGRESS) if PROGRESS.exists() else {"run_id": RUN29.name, "units": {k: {"title": t, "status": "todo", "history": []} for k, t in UNITS}}
    if unit:
        u = d["units"][unit]
        u["status"] = status or u["status"]
        u["history"].append({"at": now(), "status": u["status"], "note": note, "files": list(files)})
        if resume:
            u["resume"] = resume
    txt = json.dumps(d, ensure_ascii=False, indent=1)
    check_normal(txt, "progress", "progress.json")
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS.write_text(txt + "\n", encoding="utf-8")
    ls = ["# pw-dev-v29 の再開", "", f"更新 {now()}。作業ディレクトリは `python-backend/`。無送信の作業は `{PY}` で動かす。実送信は `analysis/spatial_step2_pw_v29_real.py` だけ（承認記録・実行 ID・環境変数の全てが要る）。",
          "停止の記録（`halt.json`）がある実行は、原因を確認するまで再開しない。v28 以前の保存物・承認・実行 ID は使わない。依頼は `protocol/request_pw_v29_2026-12-24.md`、条件は `protocol/prereg_v29.json`、その後の変更は `protocol/posthoc_additions_v29.json`。", ""]
    for k, u in d["units"].items():
        h = u["history"][-1] if u["history"] else {}
        ls += [f"## {k} {u['title']} — {u['status']}", "", f"- 記録: {h.get('note') or 'まだない'}"] + ([f"- ファイル: {', '.join(h['files'])}"] if h.get("files") else []) + ([f"- 再開: `{u['resume']}`"] if u.get("resume") else []) + [""]
    (RUN29 / "RESUME.md").write_text("\n".join(ls), encoding="utf-8")
    return d


def posthoc_add(entry):
    d = V.load(POSTHOC)
    d["entries"].append(dict({"at": now()}, **entry))
    txt = json.dumps(d, ensure_ascii=False, indent=1)
    check_normal(txt, "posthoc", POSTHOC.name)
    POSTHOC.write_text(txt + "\n", encoding="utf-8")
