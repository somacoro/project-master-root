"""D2 用の凍結記録（freeze_v12.json を残し、変更点を明記した freeze_v12_D2.json を作る）。
  作成: python analysis/freeze_D2.py --write   照合: python analysis/freeze_D2.py
対象ファイルは freeze_D.py と同じ（d_common.frozen_files）。旧凍結との違いは CHANGES に挙げたものだけであることを確かめてから書く。
"""
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D        # noqa: E402

NEW = D.EV / "freeze_v12_D2.json"
CHANGES = {"python-backend/personas/personas_v2.json":
           "Q6 の purpose から「（P3 型、距離の別指標で評価）」だけを削除（利用者の指示、2026-11-26）。研究用の注記は personas_eval_v2.json の note と評価側の文書に残す。他の本文・話し方・課題は不変"}

if "--write" in sys.argv:
    if NEW.exists():
        sys.exit(f"{NEW} は既にある")
    old = json.loads(D.FREEZE.read_text(encoding="utf-8"))
    files = {str(p.relative_to(D.ROOT)): D.sha(p) for p in D.frozen_files()}
    diff = sorted(k for k in set(files) | set(old["files"]) if files.get(k) != old["files"].get(k))
    if diff != sorted(CHANGES):
        sys.exit(f"旧凍結との違いが想定と異なる: {diff}")
    if D.prompt_hashes() != old["prompts"]:
        sys.exit("プロンプトが旧凍結と違う")
    fid = "v12D2-" + hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=D.ROOT, capture_output=True, text=True).stdout.strip()
    NEW.write_text(json.dumps({"freeze_id": fid, "base_freeze_id": old["freeze_id"], "scope": "D2（D1 は base の凍結で実行済み・再実行しない）",
                               "frozen_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                               "changes_from_base": [{"file": k, "old_sha256": old["files"][k], "new_sha256": files[k], "change": v} for k, v in CHANGES.items()],
                               "config_version": old["config_version"], "prompt_version": old["prompt_version"], "profile": old["profile"], "git_head": head,
                               "git_note": "未コミット。ファイルごとの sha256 で固定", "prompts": old["prompts"], "files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
    NEW.chmod(0o444)
    print("frozen", fid, "base", old["freeze_id"], "changed", diff)
else:
    D.FREEZE = NEW
    ok, diff, fid = D.check_freeze()
    print(fid, "一致" if ok else "不一致: " + ", ".join(diff))
    sys.exit(0 if ok else 1)
