"""pw-dev-v23 の無送信の通しの共通部品。v22 の部品（偽の HTTP・台本の応答・図と資料の読み込み）を読み、v23 の送信・照合・対話・支援処理で動かす。研究 API を使わない。

送信口は 2 種類: port="fake"（関数だけの偽の HTTP。v22 と同じ）、port="loopback"（127.0.0.1 の受け手へ、実際と同じ HTTP の処理 realport23 で送る。認証情報は読まない）。
"""
import copy
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v22_sim as S22  # noqa: E402  読むだけ

sys.argv = _ARGV
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import send17 as S17  # noqa: E402
from plaza_backend.consensus_w21 import persona21 as P21  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT22  # noqa: E402
from plaza_backend.consensus_w22 import fh22 as FH22  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w23 import campaign23 as CP  # noqa: E402
from plaza_backend.consensus_w23 import control23 as CT  # noqa: E402
from plaza_backend.consensus_w23 import realport23 as RP  # noqa: E402
from plaza_backend.consensus_w23 import runner23 as RN23  # noqa: E402
from plaza_backend.consensus_w23 import send23 as SD23  # noqa: E402
from plaza_backend.consensus_w23 import support23 as SP23  # noqa: E402
from plaza_backend.consensus_w23 import transport23 as T23  # noqa: E402
from plaza_backend.llm_client import APIError  # noqa: E402

EN, PS, S21, V, PERSONS = S22.EN, S22.PS, S22.S21, S22.V, S22.PERSONS
MODEL_CFG, SCENES, REAL_LEDGER, rows, sha = S22.MODEL_CFG, S22.SCENES, S22.REAL_LEDGER, S22.rows, S22.sha
FAKE = CT.FAKE_RUN_PREFIX23
BUDGET23 = dict(S22.BUDGET, price_in=SD23.PRICE23["in"], price_out=SD23.PRICE23["out"], image_tokens=SD23.IMAGE_TOKENS23)


# ------------------------------------------------------------------------------------ 127.0.0.1 の受け手
class Loopback:
    """実際の HTTP の処理の受け手。受け取った要求のバイト列を復号して、偽の HTTP の応答（または失敗）を HTTP として返す。"""

    def __init__(self, fake, delay=3.0):
        me = self
        self.fake, self.seen, self.delay = fake, [], delay

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, headers=()):
                b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                pay = json.loads(raw)
                auth = self.headers.get("Authorization")
                me.seen.append({"path": self.path, "bytes": len(raw), "content_type": self.headers.get("Content-Type"), "auth_is_loopback_constant": auth == RP.LOOPBACK_AUTH23, "sha": S22.RN19.sha19(pay)})
                try:
                    res = me.fake(self.path, {"Content-Type": self.headers.get("Content-Type")}, pay, None)
                except TimeoutError:
                    time.sleep(me.delay)
                    return
                except ConnectionError:
                    self.connection.close()
                    return
                except APIError as e:
                    return self._send(e.status, {"error": {"type": "synthetic", "code": f"c{e.status}", "message": "synthetic message that must not be stored"}})
                if isinstance(res, dict) and res.get("_raw") is not None:
                    return self._send(200, res["_raw"])
                if isinstance(res, dict) and res.get("_redirect"):
                    return self._send(307, b"", [("Location", res["_redirect"])])
                self._send(200, res)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1/chat/completions"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class FakeHttp23(S22.FakeHttp22):
    """v22 の偽の HTTP に、使用量の一部の欠落・出力の上界超過・復号できない応答・転送を足す。"""

    EXTRA = ("usage_no_completion", "usage_no_prompt", "usage_null_completion", "usage_total_mismatch", "bad_body", "redirect", "completion_over", "bound_exceeded_no_completion")

    def __call__(self, url, headers, payload, timeout):
        role = self.role_of(payload)
        n = self.n.get(role, 0) + 1
        kind = None
        for f in self.faults:
            if not f["used"] and f["kind"] in self.EXTRA and f["role"] == role and f.get("n") in (None, n):
                f["used"], kind = not f.get("sticky"), f["kind"]
                break
        hide = [f for f in self.faults if f["kind"] in self.EXTRA]
        self.faults, keep = [f for f in self.faults if f not in hide], self.faults
        try:
            res = super().__call__(url, headers, payload, timeout)
        finally:
            self.faults = keep
        u = res.get("usage")
        if kind == "usage_no_completion":
            u.pop("completion_tokens")
        elif kind == "usage_null_completion":
            u["completion_tokens"] = None
        elif kind == "usage_no_prompt":
            u.pop("prompt_tokens")
        elif kind == "usage_total_mismatch":
            u["total_tokens"] = 1
        elif kind == "completion_over":
            u["completion_tokens"] = 10 ** 5
        elif kind == "bound_exceeded_no_completion":
            u["prompt_tokens"] = 10 ** 6
            u.pop("completion_tokens")
        elif kind == "bad_body":
            return {"_raw": b"<html>not json</html>"}
        elif kind == "redirect":
            return {"_redirect": "http://127.0.0.1:9/elsewhere"}
        return res


def usage_is_valid(u):
    return SD23.usage_problem23(u, "x") is None


# ------------------------------------------------------------------------------------ 条件・設計・承認
def code_sha():
    pk = HERE.parent / "plaza_backend"
    return {**{f"consensus_w{n}": V._dir_sha(pk / f"consensus_w{n}") for n in (23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13)}, "consensus_pub": V._dir_sha(pk / "consensus_pub"), "llm_client": M.file_sha16(pk / "llm_client.py"), "env21": M.file_sha16(EN.__file__), "sim23": M.file_sha16(__file__), "sim22": M.file_sha16(S22.__file__)}


def common_conditions23(E, model_cfg=None, prompts=None, max_proposals=10, caps=None, support="real", origin="mock"):
    c = S22.common_conditions(E, model_cfg, prompts, max_proposals, caps, "A", support)
    c["versions"].update(runner=RN23.RUNNER23_VERSION, transport=T23.TRANSPORT23_VERSION, boundary=SD23.BD.BOUNDARY23_VERSION, support="stub" if support == "stub" else SP23.SUPPORT23_VERSION, output_origin=origin)
    c["budget"].update(price_in=BUDGET23["price_in"], price_out=BUDGET23["price_out"], image_tokens_bound=SD23.IMAGE_TOKENS23)
    c["code"] = code_sha()
    return c


def caps23(unit, **over):
    lim = CT.UNIT_LIMITS23.get(unit) or {"approved_usd": 30.0, "max_attempts": 600, "logical_calls": None}
    return dict({"approved_usd": float(lim["approved_usd"]), "max_attempts": int(lim["max_attempts"]), "max_billing_unknown": 2, "max_transport_attempts_per_call": 2, "logical_calls": copy.deepcopy(lim["logical_calls"])}, **over)


def support23(E, keep=None, rules23=None, modes=("B",), row_hook=None, origin="mock"):
    return SP23.make_support23(E, EN.KB.INT12, cs_name=E["cs"], spec_cs=None, modes=modes, iprime_version=IP16.IPRIME16_VERSION, origin=origin, keep=keep, rules21=rules23, row_hook=row_hook)


def approval_record23(design, ledger, n_rows, mock=True, **over):
    st = S17.prefix_state(ledger, n_rows)
    c = design["caps"]
    return dict({"approved_usd": c["approved_usd"], "approved_by": "mock（無送信の確認用。実の承認ではない）", "approved_at": "mock", "quote": "mock", "run_id": design["run_id"], "unit": design["unit"], "design_sha256": design["design_sha256"], "ledger_at_approval_usd": st["usd"],
                 "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_billing_unknown": c["max_billing_unknown"], "budget_rule": design["budget_rule"], "mock": mock}, **over)


class Sim23:
    """一つの実行（条件・設計・承認・台帳・送信処理・対話）。opts は JSON にできる設定。mode="fake" だけ（実の実行は spatial_step2_pw_v23_real.py が別に組み立てる）。"""

    def __init__(self, run_dir, opts, scripts=None, textmap=None, make_support=None, edit=None, http=None):
        o = self.o = opts
        self.dir, self.unit = Path(run_dir), o.get("unit", "pilot")
        self.E = EN.env21(o.get("cs", "CS2"))
        self.plan = [(d, ms) for d, ms in o["plan"]]
        self.pair = {d: SCENES[d.split("_")[0]] for d, _ in self.plan}
        self.scripts, self.textmap, self.make_support, self.http_in = scripts, textmap, make_support, http
        self.model_cfg = copy.deepcopy(MODEL_CFG)
        for r, ch in (o.get("model_over") or {}).items():
            self.model_cfg[r].update(ch)
        self.prompts = None
        self.mat = {d: S22.persona_materials(self.pair[d]) for d, _ in self.plan}
        if edit:
            edit(self)
        self.caps = caps23(self.unit, **{k: o[k] for k in ("approved_usd", "max_attempts", "logical_calls") if k in o})
        self.run_id = o.get("run_id", FAKE + "v23")
        dialogues = {d: {"methods": ms, "persons": {p: CT22.persona_row22(g, self.mat[d][0][p]) for p, g in zip(PERSONS, self.pair[d])}} for d, ms in self.plan}
        self.cond = CT.run_conditions23(self.run_id, self.unit, common_conditions23(self.E, self.model_cfg, self.prompts, o.get("max_proposals", 10), self.caps, o.get("support", "stub")), dialogues)
        self.design = T22.design22(self.unit, self.run_id, self.cond, self.caps, "A")
        led = self.dir / "ledgers" / "isolated_mock_ledger.jsonl"
        self.gate = CT.Gate23(self.design, self.approval(led), self.run_id, led, REAL_LEDGER, "fake")
        self.control = CT.RunControl23(self.dir, self.cond, self.gate)

    def approval(self, led):
        if self.o.get("no_approval"):
            return None
        return approval_record23(self.design, S22.seed_ledger(led), 3, **(self.o.get("approval_over") or {}))

    def ctx(self):
        sp, _ = S22.specs_figs()
        return {d: {"markers": PS.markers_for(self.pair[d], sp), "figure_owner": self.mat[d][1]} for d, _ in self.plan}

    def port(self):
        o = self.o
        self.http = self.http_in or FakeHttp23(S22.responders22(self.scripts, self.textmap, fh=self.fh_mock(), sayings=getattr(self, "sayings", None)), log=self.dir / "final_bodies" / "http_log.jsonl", faults=o.get("faults") or ())
        if o.get("port") == "loopback":
            self.loop = Loopback(self.http, delay=o.get("delay", 3.0))
            return RP.RealPort23("loopback", self.run_id, endpoint=self.loop.url, timeout=o.get("timeout", 30))
        return T22.ChatPort22(self.http)

    def transport(self):
        store, ctxs = S22.figure_store(), self.ctx()
        _, figs = S22.specs_figs()
        return T23.Transport23(CT.Journal23(self.dir / "ledgers" / "journal.jsonl", self.run_id), {}, store.get, {}, PERSONS, self.port(), control=self.control, gate=self.gate, research_figure_shas=[figs[g]["sha256"] for g in PS.GROUPS],
                               original_figure_shas=PS.original_figure_shas(), eval_markers=self.eval_marks(), final_log=self.dir / "final_bodies" / "final_log.jsonl", prompts=self.prompts, budget_rule="A", run_id=self.run_id, max_attempts=2,
                               budget=dict(BUDGET23, cap_usd=float(self.caps["approved_usd"])), max_billing_unknown=2, crash=self.o.get("crash"), model_cfg=self.model_cfg, dialogue_ctx=lambda d: ctxs[d])

    @staticmethod
    def eval_marks():
        return S22.Sim22.eval_marks() + ["EV" + "23-"]

    fh_mock = S22.Sim22.fh_mock

    def cfg(self, d, m, support=None):
        o = self.o
        cfg = EN.make_cfg21(self.E, d, m, self.dir, None, {"P": None, "I": None, "FH": None}, self.mat[d][0], support, max_proposals=o.get("max_proposals", 10), stop_at=o.get("stop_at") if o.get("stop_method", m) == m and o.get("stop_dialogue", d) == d else None,
                            condition=f"v23|{self.control.sha256[:16]}", scene_extra=getattr(self, "scene_extra", {}).get((d, m)), fh_fn=FH22.make_fh22(self.E["sc"]), validators=dict(S22.R18.VALIDATORS18, FH=FH22.validator22))
        cfg.update(getattr(self, "cfg_over", {}))
        cfg["run_condition22"] = CT22.dialogue_condition22(self.cond, d)
        cfg["meta_base"] = dict(cfg["meta_base"], impl=RN23.RUNNER23_VERSION + "+" + (SP23.SUPPORT23_VERSION if o.get("support") == "real" else "stub"))
        return cfg

    def run_dialogue(self, d, m, T):
        sup = self.make_support(self, d, m) if self.make_support else S21.stub_support21(self.E)
        return RN23.Runner23(self.cfg(d, m, sup), T).run()

    def run(self):
        try:
            return CP.run_campaign23(self.dir, self.control, self.plan, self.transport, self.run_dialogue)
        finally:
            if getattr(self, "loop", None):
                self.loop.close()


def child_run(script, run_dir, opts):
    """中断の対照などを別のプロセスで動かす。戻り値: (終了コード, 標準エラーの末尾, 標準出力の最後の JSON)。"""
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable, str(script), "child", str(run_dir), json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-900:] or None
    return p.returncode, err, (p.stdout or "").strip().splitlines()[-1:] or None


def summarize(run_dir):
    d = Path(run_dir)
    s = S22.summarize(d)
    j = rows(d / "ledgers/journal.jsonl")
    att = {}
    for r in j:
        if (r.get("attempt") or 0) >= 1:
            att.setdefault(f"{r['call_id']}:{r['attempt']}", []).append(r["status"])
    h = V.load(d / "halt.json") if (d / "halt.json").exists() else None
    s.update(run_ids=sorted({str(r.get("run_id")) for r in j}), halt_file=(h or {}).get("reason"), sent_twice=sum(1 for v in att.values() if v.count("send_begin") > 1), n_replayed=s["by_status"].get("replayed", 0))
    return s


state_of = S22.state_of
