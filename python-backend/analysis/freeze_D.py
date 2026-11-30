"""凍結の記録。--write で作る（既にあれば中止）。引数なしで照合だけ。"""
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D        # noqa: E402

if "--write" in sys.argv:
    if D.FREEZE.exists():
        sys.exit(f"{D.FREEZE} は既にある（凍結を上書きしない。変えるなら新しい版名で）")
    files = {str(p.relative_to(D.ROOT)): D.sha(p) for p in D.frozen_files()}
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=D.ROOT, capture_output=True, text=True).stdout.strip()
    import hashlib
    fid = "v12-" + hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
    s = D.settings()
    D.FREEZE.write_text(json.dumps({"freeze_id": fid, "frozen_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                    "config_version": D.load_frozen_config()["config_version"], "prompt_version": s["prompt_version"], "profile": s["profile"],
                                    "git_head": head, "git_note": "未コミット。コードの版はファイルごとの sha256 で固定する", "prompts": D.prompt_hashes(), "files": files},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("frozen", fid, len(files), "files")
else:
    ok, diff, fid = D.check_freeze()
    print(fid, "一致" if ok else "不一致: " + ", ".join(diff))
    sys.exit(0 if ok else 1)
