"""開始時の記録（start_state_pw_v20.json、00:45:10）の 7 秒後に、利用者が v19 をコミットした（b07d192、00:45:17）。
記録の時点で v19 のファイルは索引に追加済み（A 604・M 9）で、未追跡の一覧には出ていなかった。
このスクリプトは、コミットの中身が開始時の記録（ハッシュ・文書の本文）と同じかを照合し、以後の基準を b07d192 にする。
開始時の記録は書き換えない。結果は start_state_addendum_v20.json（一度だけ書く）。"""
import datetime
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
V20 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v20"
OUT = V20 / "protocol/start_state_addendum_v20.json"
st = json.load(open(V20 / "protocol/start_state_pw_v20.json", encoding="utf-8"))
OLD, NEW = st["git_head"], "b07d192b1615083f08b2da569ad8c971c78eab42"


def git(*a, text=True):
    return subprocess.run(("git",) + a, cwd=ROOT, capture_output=True, text=text).stdout


def blob_sha(rev, path):
    b = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=ROOT, capture_output=True).stdout
    return hashlib.sha256(b).hexdigest()


if OUT.exists():
    print("addendum exists (kept)")
    raise SystemExit
changed = [ln.split("\t") for ln in git("diff", "--name-status", "--no-renames", OLD, NEW).splitlines() if ln]
known = {**st["input_sha256"], **st["code_sha256"], **{p: d["sha256"] for p, d in st["docs_at_start"].items()}}
docs0 = json.load(gzip.open(V20 / "protocol/docs_at_start.json.gz", "rt", encoding="utf-8"))
same, differ, not_recorded, deleted = 0, [], [], []
for status, path in changed:
    if status == "D":
        deleted.append(path)
        continue
    b = blob_sha(NEW, path)
    if path in known:
        if known[path] == b:
            same += 1
        else:
            differ.append({"path": path, "start": known[path][:16], "commit": b[:16]})
    elif path in docs0:
        same += int(hashlib.sha256(docs0[path].encode("utf-8")).hexdigest() == b)
    else:
        not_recorded.append({"path": path, "commit_sha16": b[:16]})
staged = [ln[3:] for ln in st["git_status_porcelain_untracked_all"] if ln[:2] in ("A ", "M ")]
in_commit = {p for _, p in changed}
patch_now = git("diff", OLD, NEW, "--", *sorted({p for s, p in changed if s == "M"}))
patch_start = (V20 / "protocol/uncommitted_at_start.patch").read_text(encoding="utf-8")
res = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
       "start_state_head": OLD, "v19_commit": NEW, "v19_commit_time": git("log", "-1", "--format=%cI", NEW).strip(),
       "start_state_recorded_at": st["recorded_at"],
       "n_changed_in_commit": len(changed), "n_same_as_start_record": same, "differ_from_start_record": differ,
       "in_commit_not_hashed_at_start": not_recorded, "deleted_in_commit": deleted,
       "staged_at_start_not_in_commit": sorted(set(staged) - in_commit), "in_commit_not_staged_at_start": sorted(in_commit - set(staged)),
       "tracked_patch_equal": patch_now == patch_start,
       "v20_files_in_commit": sorted(p for p in in_commit if "/v20/" in p or "pw_v20" in p or "w20" in p),
       "note": "以後の v19 と v20 の差分の基準は v19 のコミット b07d192。v20 の変更は git diff b07d192 と未追跡の v20 のファイルで取り出す"}
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: (v if not isinstance(v, list) or len(v) < 8 else f"{len(v)} items") for k, v in res.items()}, ensure_ascii=False, indent=1))
