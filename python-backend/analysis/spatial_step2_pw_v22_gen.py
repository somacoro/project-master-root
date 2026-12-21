"""runner22.py を runner20.py の round から作る（runner20 は変えない）。置き換えは下の REPL だけ。`python analysis/spatial_step2_pw_v22_gen.py` で作り直し、内容が同じことを確かめる。"""
import hashlib
import inspect
import os
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ["PLAZA_API_DISABLED"] = "1"
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402

OUT = HERE.parent / "plaza_backend/consensus_w22/runner22.py"
HEAD = '''"""対話の実行処理（pw-runner-v22、開発版・未採用）。このファイルは analysis/spatial_step2_pw_v22_gen.py が runner20 の round から作る（直接は編集しない。runner20 は変えない）。

runner20 からの差:
  1. 保存した状態を読み込む前に、状態に入れた実行条件の署名（control22.dialogue_condition22）を今の条件と照合する。違う・署名がない時は ConditionMismatch22（状態のファイルは書き換えない）
  2. 解釈器（I′）が 2 試行とも技術失敗（応答なし・形式不正）の時は、記録の後に終了判定・提案へ進まず、対話を未完了として止める（残りの人の解釈も送らない）。無発話・空の抽出・受容・空の根拠に読み替えない
  3. FH の入力は fh_input_fn（既定 fh22.public_input22）。FH の検証・適用の例外は技術失敗にして種類を残す（応答・精算は送信処理が先に保存している）
"""
import copy
import json
import os
import time
from pathlib import Path

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w18 import runner18 as RN18
from ..consensus_w20 import runner20 as RN20
from ..consensus_w20.runner20 import NO_LAYOUT_CLASSES, POLICY20, STOP_CLASSES, classify_proposal20, persona_output_class20, v_persona20
from . import RUNNER22_VERSION
from . import control22 as CT
from . import fh22 as FH22


class Runner22(RN20.Runner20):
    """一つの対話（v22）。cfg は Runner20 の鍵に加えて: run_condition22（dialogue_condition22 の戻り値。必須）、fh_input_fn（任意）。"""

    def __init__(self, cfg, transport):
        want = cfg["run_condition22"]
        path = Path(cfg["store"]) / f"{cfg['dialogue']}_{cfg['method']}_state.json"
        if path.exists():                                          # 読み込み（resumed の加算を含む）・応答や適用済みの提案の再利用より前に照合する
            have = json.loads(path.read_text(encoding="utf-8")).get("run_condition22") or {}
            if have.get("sha256") != want["sha256"]:
                raise CT.ConditionMismatch22(f"state:{path.name}", CT.diff_keys22(have.get("keys") or {}, want["keys"]) if have else ["保存した状態に実行条件の署名がない"])
        super().__init__(cfg, transport)
        if self.state.get("resumed", 0) == 0 and not self.state["utterances"]:
            self.state["version"] = RUNNER22_VERSION
        self.state.setdefault("run_condition22", copy.deepcopy(want))

    def stop_iprime_failure22(self, u, rn, det, lv_id):
        s = self.state
        s["terminated"] = {"reason": "technical_failure", "class": "technical_failure", "role": "I", "person": u["person"], "utterance_id": u["utterance_id"], "round": rn, "failure_kind": (det or {}).get("kind"), "proposal_id": lv_id,
                           "n_proposals": len(s["proposals"]), "n_valid": sum(1 for x in s["proposals"] if x["valid"]), "counted_as_attempt": False,
                           "note": "解釈器の技術失敗（2 試行）。終了判定・提案へ進まず、未完了として止める（受容・無発話・空の根拠に読み替えない。差し替えない）"}
        self._counts(final_reaction=False)
        self.save(f"{rn}:terminated")

'''
REPL = [
    ('''            self._note_final(f"I:{u['utterance_id']}", r)
            self.save(f"{rn}:I:{u['person']}")
''', '''            self._note_final(f"I:{u['utterance_id']}", r)
            if perr or r["status"] == "technical_failure":
                self.stop_iprime_failure22(u, rn, det, lv_id)
                return
            self.save(f"{rn}:I:{u['person']}")
'''),
    ('''inp = FH13.public_input(c["scene"], base_state, hist, self.fh_public_proposals(), k, lv_id or "P000", lv_id)''', '''inp = (c.get("fh_input_fn") or FH22.public_input22)(c["scene"], base_state, hist, self.fh_public_proposals(), k, lv_id or "P000", lv_id)'''),
    ('''            prop = c["fh_fn"](base_state, (r["response"] or {}).get("text"), nid, lv_id or "P000", [c["initial_state"]] + [p["state"] for p in s["proposals"] if p.get("state")])
''', '''            try:
                prop = c["fh_fn"](base_state, (r["response"] or {}).get("text"), nid, lv_id or "P000", [c["initial_state"]] + [p["state"] for p in s["proposals"] if p.get("state")])
            except Exception as e:  # noqa: BLE001
                prop = {"proposal_id": nid, "base_proposal_id": lv_id or "P000", "kind": "technical_failure", "valid": False, "has_layout": False, "state": None, "failure": f"validation_exception:{type(e).__name__}", "detail": {"exception": type(e).__name__, "message": str(e)[:200]}}
'''),
]


def build():
    src = textwrap.dedent(inspect.getsource(RN20.Runner20.round))
    lines = src.splitlines(keepends=True)
    body = "".join(lines)
    for o, n in REPL:
        o2, n2 = (o, n)
        if body.count(o2) != 1:                                   # 字下げの違いを、元の行の字下げに合わせて置き換える
            key = o.strip().splitlines()[0].strip()
            hit = [ln for ln in body.splitlines() if ln.strip().startswith(key[:60])]
            ind = len(hit[0]) - len(hit[0].lstrip()) if hit else 0
            base = len(o.splitlines()[0]) - len(o.splitlines()[0].lstrip())
            sh = lambda t: "".join(((" " * (ind - base)) + x if ind >= base and x.strip() else x) for x in t.splitlines(keepends=True))  # noqa: E731
            o2, n2 = sh(o), sh(n)
        if body.count(o2) != 1:
            raise SystemExit(f"置き換えの対象が 1 か所ではない: {o[:80]!r} ({body.count(o2)})")
        body = body.replace(o2, n2)
    return HEAD + textwrap.indent(body, "    ")


if __name__ == "__main__":
    t = build()
    if OUT.exists() and OUT.read_text(encoding="utf-8") == t:
        print("same")
    else:
        OUT.write_text(t, encoding="utf-8")
        print("written")
    print("runner20", hashlib.sha256(Path(RN20.__file__).read_bytes()).hexdigest()[:16], "runner22", hashlib.sha256(t.encode("utf-8")).hexdigest()[:16])
