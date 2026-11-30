"""本比較D の記録用ラッパー（凍結対象外。凍結したコード・入力・応答・選択は変えない）。版: d-recorder-v2（v2: --freeze で照合する凍結記録を指定できる。D2 は freeze_v12_D2.json）

凍結した run_D1.main / run_D2.main をそのまま呼び、次だけを差し替える（いずれも結果をそのまま返す記録層）:
- plaza_backend.llm_client.http_transport: 送った本文（payload）と返った本文（JSON 全体）・例外を保存する。**認証ヘッダーは保存しない**。
- Ledger.append: 台帳の1行（call_id・役割・試行・利用量）を、直前の通信の記録と対応づけて api_calls.jsonl に書く。
- run_D1 の tempfile.TemporaryDirectory: 一時ディレクトリの代わりに <out>/sessions/NNN を作って残す（セッションの events.jsonl 等）。
- run_D1 の LLMInterpreter / HistoryLLMSelector / SessionService: 同じクラスの薄い派生で、入力・出力（例外を含む）を記録して同じ値を返す。
追加の通信はしない。使い方:
  python analysis/d_recorder.py D1 --track nl --run-id D1-nl-1 --approve-cost-usd 1.0
  python analysis/d_recorder.py D2 --freeze ../doc/research/eval_v2/freeze_v12_D2.json --trial 0 --run-id D2-t0 --approve-cost-usd 4.6
"""
import copy
import hashlib
import json
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                    # noqa: E402
from plaza_backend import llm_client                    # noqa: E402
from plaza_backend.selectors import candidate_descriptions  # noqa: E402

VERSION = "d-recorder-v2"


def self_hash():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


class Recorder:
    def __init__(self):
        self.out, self.buf, self.seq, self.pending = None, [], 0, None
        self.trial_ctx = {}

    def write(self, name, rec):
        if self.out is None:                 # 出力先ができる前の記録は保持して後で書く
            self.buf.append((name, rec))
            return
        with open(self.out / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def set_out(self, out):
        self.out = Path(out)
        for n, r in self.buf:
            self.write(n, r)
        self.buf = []


REC = Recorder()


def install_transport(base=None):
    inner = base or llm_client.http_transport

    def recording_transport(url, headers, payload, timeout):
        REC.seq += 1
        cap = {"seq": REC.seq, "url": url, "timeout": timeout, "request": copy.deepcopy(payload), "t_start": time.time()}
        try:
            res = inner(url, headers, payload, timeout)
        except Exception as e:
            cap.update(outcome="exception", exception=repr(e)[:2000], status=getattr(e, "status", None))
            REC.pending = cap
            raise
        cap.update(outcome="response", response=copy.deepcopy(res))
        REC.pending = cap
        return res
    llm_client.http_transport = recording_transport
    orig_append = llm_client.Ledger.append

    def append(self, rec):
        orig_append(self, rec)
        cap, REC.pending = REC.pending, None
        REC.write("api_calls.jsonl", {"call_id": rec.get("call_id"), "ledger": rec, **({"transport": cap} if cap else {"transport": None}),
                                      "context": dict(REC.trial_ctx)})
    llm_client.Ledger.append = append


def install_d1(R, out_holder):
    class RecInterp(R.LLMInterpreter):
        def interpret(self, scene, utterance, selected_ids, intent=None, context=None):
            t0 = time.perf_counter()
            base = {"utterance": utterance, "selected_ids": selected_ids, "intent_given": intent, "scene_revision": scene.get("scene_revision"),
                    "scene_sha256": hashlib.sha256(json.dumps(scene, sort_keys=True, ensure_ascii=False).encode()).hexdigest(), "context": context, **REC.trial_ctx}
            try:
                r = super().interpret(scene, utterance, selected_ids, intent, context)
            except Exception as e:
                REC.write("interpretations.jsonl", {**base, "outcome": "exception", "exception": repr(e)[:1000],
                                                    "attempts": getattr(self, "last_attempts", None), "ms": round((time.perf_counter() - t0) * 1000, 1)})
                raise
            REC.write("interpretations.jsonl", {**base, "outcome": "ok", "result": r, "attempts": getattr(self, "last_attempts", None),
                                                "ms": round((time.perf_counter() - t0) * 1000, 1)})
            return r

    class RecSel(R.HistoryLLMSelector):
        def select(self, history, request_text, scene, cands, registry, targets):
            t0 = time.perf_counter()
            base = {**REC.trial_ctx, "repeat": (getattr(self, "call_meta", None) or {}).get("repeat"), "request": request_text,
                    "payload": self.build_payload(history, request_text, scene, candidate_descriptions(cands, registry, targets))}
            try:
                x = super().select(history, request_text, scene, cands, registry, targets)
            except Exception as e:
                REC.write("history_selections.jsonl", {**base, "outcome": "exception", "exception": repr(e)[:1000], "code": getattr(e, "code", None),
                                                       "meta": getattr(e, "meta", None), "ms": round((time.perf_counter() - t0) * 1000, 1)})
                raise
            REC.write("history_selections.jsonl", {**base, "outcome": "ok", "result": x, "ms": round((time.perf_counter() - t0) * 1000, 1)})
            return x

    made = []

    class Keep(R.SessionService):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            made.append(self)

    seq = [0]

    class _Dir:
        def __enter__(self):
            seq[0] += 1
            p = out_holder["out"] / "sessions" / f"{seq[0]:03d}"
            p.mkdir(parents=True)
            self.path = p
            return str(p)

        def __exit__(self, *a):
            return False

    orig_trial = R.trial

    def trial(base_cfg, lay, profile, scen, steps, track, repeats, steplog, interp, selector):
        tid = f"{lay['layout_id']}/{profile}/{scen}/{track}"
        REC.trial_ctx = {"trial": tid}
        t0 = time.perf_counter()
        rows = orig_trial(base_cfg, lay, profile, scen, steps, track, repeats, steplog, interp, selector)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        svc = made.pop() if made else None
        pref = next(iter(svc.sessions.values())).pref if svc and svc.sessions else None
        REC.write("trials.jsonl", {"trial": tid, "session_dir": f"sessions/{seq[0]:03d}", "elapsed_ms": ms, "input": steps,
                                   "dialogue": pref and pref["dialogue"], "evidence": pref and pref["evidence"], "learning_inputs": pref and pref["learning_inputs"],
                                   "learners": pref and {k: pref["learners"][k] for k in R.LEARNERS.values() if k in pref["learners"]}, "task": pref and pref["task"],
                                   "rows": rows})
        REC.trial_ctx = {}
        return rows

    R.LLMInterpreter, R.HistoryLLMSelector, R.SessionService, R.trial = RecInterp, RecSel, Keep, trial
    R.tempfile = types.SimpleNamespace(TemporaryDirectory=_Dir)


def run(part, argv, base_transport=None):
    """part=D1|D2。argv は凍結ランナーへそのまま渡す。"""
    import importlib
    if "--freeze" in argv:                # 正規の照合（d_common.check_freeze）を指定の凍結記録で行う
        i = argv.index("--freeze")
        D.FREEZE = Path(argv[i + 1]).resolve()
        argv = argv[:i] + argv[i + 2:]
    install_transport(base_transport)
    mod = importlib.import_module("run_D1" if part == "D1" else "run_D2")
    rid = argv[argv.index("--run-id") + 1]
    out = D.ROOT / "doc" / "experiments" / "D" / rid
    holder = {"out": out}
    if part == "D1":
        install_d1(mod, holder)
    orig_mkdir = Path.mkdir

    def mkdir(self, *a, **k):            # ランナーが出力先を作った時点で記録を書き始める
        r = orig_mkdir(self, *a, **k)
        if self == out:
            REC.set_out(out / "record")
            orig_mkdir(out / "record")
            (out / "record" / "recorder.json").write_text(json.dumps({"version": VERSION, "sha256": self_hash(), "part": part, "argv": argv,
                                                                       "freeze_file": str(D.FREEZE.name), "freeze_id": json.loads(D.FREEZE.read_text(encoding="utf-8"))["freeze_id"],
                                                                       "note": "凍結ランナーを呼ぶ記録層。認証ヘッダーは保存しない"}, ensure_ascii=False, indent=1), encoding="utf-8")
        return r
    Path.mkdir = mkdir
    sys.argv = [f"analysis/run_{part}.py"] + argv
    try:
        mod.main()
    finally:
        Path.mkdir = orig_mkdir


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
