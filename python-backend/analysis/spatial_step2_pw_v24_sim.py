"""pw-dev-v24 の無送信の通しの共通部品。v23・v22 の部品（偽の HTTP・127.0.0.1 の受け手・台本の応答・図と資料の読み込み）を読み、v24 の送信・照合・対話・支援処理で動かす。研究 API を使わない。

送信口は 2 種類: port="fake"（関数だけの偽の HTTP）、port="loopback"（127.0.0.1 の受け手へ、実際と同じ HTTP の処理 realport24 で送る。認証情報は読まない）。
inject: 内部例外の対照。{"stage": "validator:P|I|FH" | "fh_apply" | "fh_apply_converted" | "support" | "quantities" | "render", "n": 何回目か}。決めた所で FixedFaultError24 を起こす。
"""
import copy
import json
import lzma
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v23_sim as S23  # noqa: E402  読むだけ
import spatial_step2_pw_v24 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w14 import runner14 as RN14  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import send17 as S17  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT22  # noqa: E402
from plaza_backend.consensus_w22 import fh22 as FH22  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w24 import campaign24 as CP  # noqa: E402
from plaza_backend.consensus_w24 import connect24 as CN  # noqa: E402
from plaza_backend.consensus_w24 import control24 as CT  # noqa: E402
from plaza_backend.consensus_w24 import faults24 as FT  # noqa: E402
from plaza_backend.consensus_w24 import match24 as MT  # noqa: E402
from plaza_backend.consensus_w24 import realport24 as RP  # noqa: E402
from plaza_backend.consensus_w24 import runner24 as RN24  # noqa: E402
from plaza_backend.consensus_w24 import savedscan24 as SS  # noqa: E402
from plaza_backend.consensus_w24 import send24 as SD24  # noqa: E402
from plaza_backend.consensus_w24 import support24 as SP24  # noqa: E402
from plaza_backend.consensus_w24 import transport24 as T24  # noqa: E402

S22, EN, PS, S21, V, PERSONS = S23.S22, S23.EN, S23.PS, S23.S21, S23.V, S23.PERSONS
SCENES, REAL_LEDGER, rows, sha, P21 = S23.SCENES, S23.REAL_LEDGER, S23.rows, S23.sha, S23.P21
FAKE = CT.FAKE_RUN_PREFIX24
MODEL_CFG = {r: dict(v, service_tier=SD24.SERVICE_TIER24) for r, v in S23.MODEL_CFG.items()}
BUDGET24 = dict(S22.BUDGET, price_in=SD24.PRICE24["in"], price_out=SD24.PRICE24["out"], image_tokens=SD24.IMAGE_TOKENS24)
REQUEST = "doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/request_pw_v24_2026-12-22.md"
DELEGATION = "doc/research/spatial_consensus/decisions_and_open_questions.md#pw-api-delegation"
SECTIONS = {"connect": "【5】・【6】（接続確認）", "pilot": "【5】・【6】・【7】（予備実験）"}
Loopback = S23.Loopback


class FakeHttp24(S23.FakeHttp23):
    """処理区分（要求した区分をそのまま返す）と、その異常を足す。"""

    TIER = ("tier_missing", "tier_priority")

    def __call__(self, url, headers, payload, timeout):
        role = self.role_of(payload)
        n, kind = self.n.get(role, 0) + 1, None
        for f in self.faults:
            if not f["used"] and f["kind"] in self.TIER and f["role"] == role and f.get("n") in (None, n):
                f["used"], kind = True, f["kind"]
                break
        hide, self.faults = [f for f in self.faults if f["kind"] in self.TIER], [f for f in self.faults if f["kind"] not in self.TIER]
        try:
            res = super().__call__(url, headers, payload, timeout)
        finally:
            self.faults = self.faults + hide
        if "id" in res:
            res["service_tier"] = {"tier_missing": None, "tier_priority": "priority"}.get(kind, payload.get("service_tier"))
            if kind == "tier_missing":
                res.pop("service_tier")
        return res


# ------------------------------------------------------------------------------------ 条件・設計・承認
def code_sha():
    pk = HERE.parent / "plaza_backend"
    return {**{f"consensus_w{n}": V._dir_sha(pk / f"consensus_w{n}") for n in (24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13)}, "consensus_pub": V._dir_sha(pk / "consensus_pub"), "llm_client": M.file_sha16(pk / "llm_client.py"), "env21": M.file_sha16(EN.__file__),
            "sim24": M.file_sha16(__file__), "sim23": M.file_sha16(S23.__file__), "sim22": M.file_sha16(S22.__file__)}


def common_conditions24(E, model_cfg=None, prompts=None, max_proposals=10, caps=None, support="real", origin="mock"):
    c = S22.common_conditions(E, model_cfg or MODEL_CFG, prompts, max_proposals, caps, "A", support)
    c["versions"].update(runner=RN24.RUNNER24_VERSION, transport=T24.TRANSPORT24_VERSION, boundary=T24.BD.BOUNDARY23_VERSION, support="stub" if support == "stub" else SP24.SUPPORT24_VERSION, output_origin=origin)
    c["budget"].update(price_in=BUDGET24["price_in"], price_out=BUDGET24["price_out"], image_tokens_bound=SD24.IMAGE_TOKENS24, image_patches_max=SD24.IMAGE_PATCHES24, service_tier=SD24.SERVICE_TIER24, tier_mismatch_multiplier=SD24.TIER_WORST_MULTIPLIER24)
    c["code"] = code_sha()
    return c


def caps24(unit, **over):
    lim = CT.UNIT_LIMITS24.get(unit) or {"approved_usd": 30.0, "max_attempts": 600, "logical_calls": None}
    return dict({"approved_usd": float(lim["approved_usd"]), "max_attempts": int(lim["max_attempts"]), "max_billing_unknown": 2, "max_transport_attempts_per_call": 2, "logical_calls": copy.deepcopy(lim["logical_calls"])}, **over)


def table_hook(tdir):
    """方式 B の採点表（全候補の採点・物理配置・基準案・名指し・選ばれた操作）を試行ごとに残す。候補の選択には影響しない。"""
    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        t = MT.table_row24(mode, r, cands, cx, PERSONS)
        tdir.mkdir(parents=True, exist_ok=True)
        with lzma.open(tdir / f"{cx['next_id']}.json.xz", "wt", encoding="utf-8", preset=1) as f:
            json.dump(t, f, ensure_ascii=False)
        return None
    return hook


def load_table(run_dir, nid):
    p = Path(run_dir) / "tables" / f"{nid}.json.xz"
    if not p.exists():
        return None
    with lzma.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def support24(E, keep=None, rules23=None, modes=("B",), row_hook=None, origin="mock"):
    return SP24.make_support24(E, EN.KB.INT12, cs_name=E["cs"], spec_cs=None, modes=modes, iprime_version=IP16.IPRIME16_VERSION, origin=origin, keep=keep, rules21=rules23, row_hook=row_hook)


def approval_record24(design, ledger, n_rows, mock=True, **over):
    st, c, i = S17.prefix_state(ledger, n_rows), design["caps"], design["conditions"]["identity"]
    return dict({"approved_usd": c["approved_usd"], "approved_by": "mock（無送信の確認用。実の承認ではない）", "approved_at": "mock", "quote": "mock", "run_id": design["run_id"], "unit": design["unit"], "design_sha256": design["design_sha256"], "ledger_at_approval_usd": st["usd"],
                 "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_billing_unknown": c["max_billing_unknown"], "budget_rule": design["budget_rule"], "mock": mock,
                 "basis": {"request_path": i["request_path"], "request_sha256": i["request_sha256"], "amendment_path": i["amendment_path"], "amendment_sha256": i["amendment_sha256"], "section": SECTIONS.get(design["unit"], "mock"), "delegation": DELEGATION}, "implementation_version": i["implementation_version"],
                 "conditions_sha256": CT22.sha22(CT22.key_hashes22(design["conditions"]))}, **over)


class Sim24:
    """一つの実行（条件・設計・承認・台帳・送信処理・対話）。opts は JSON にできる設定。mode="fake" だけ（実の実行は spatial_step2_pw_v24_real.py が別に組み立てる）。"""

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
        self.caps = caps24(self.unit, **{k: o[k] for k in ("approved_usd", "max_attempts", "logical_calls") if k in o})
        self.run_id = o.get("run_id", FAKE + "v24")
        dialogues = {d: {"methods": ms, "persons": {p: CT22.persona_row22(g, self.mat[d][0][p]) for p, g in zip(PERSONS, self.pair[d])}} for d, ms in self.plan}
        self.cond = CT.run_conditions24(self.run_id, self.unit, common_conditions24(self.E, self.model_cfg, self.prompts, o.get("max_proposals", 10), self.caps, o.get("support", "stub")), dialogues, o.get("request_path", REQUEST))
        self.design = T22.design22(self.unit, self.run_id, self.cond, self.caps, "A")
        led = self.dir / "ledgers" / "isolated_mock_ledger.jsonl"
        self.gate = CT.Gate24(self.design, self.approval(led), self.run_id, led, REAL_LEDGER, "fake")
        self.control = CT.RunControl24(self.dir, self.cond, self.gate)
        self.n_inject = 0

    def approval(self, led):
        if self.o.get("no_approval"):
            return None
        a = approval_record24(self.design, S22.seed_ledger(led), 3)
        for k, v in (self.o.get("approval_over") or {}).items():
            if isinstance(v, dict):
                a[k] = dict(a[k], **v)
            else:
                a[k] = v
        return a

    def ctx(self):
        sp, _ = S22.specs_figs()
        return {d: {"markers": PS.markers_for(self.pair[d], sp), "figure_owner": self.mat[d][1]} for d, _ in self.plan}

    def port(self):
        o = self.o
        self.http = self.http_in or FakeHttp24(S22.responders22(self.scripts, self.textmap, fh=self.fh_mock(), sayings=getattr(self, "sayings", None)), log=self.dir / "final_bodies" / "http_log.jsonl", faults=o.get("faults") or ())
        if o.get("port") == "loopback":
            self.loop = Loopback(self.http, delay=o.get("delay", 3.0))
            return RP.RealPort24("loopback", self.run_id, endpoint=self.loop.url, timeout=o.get("timeout", 30))
        return RP.FakePort24(self.http)

    def transport(self):
        store, ctxs = S22.figure_store(), self.ctx()
        _, figs = S22.specs_figs()
        return T24.Transport24(CT.Journal24(self.dir / "ledgers" / "journal.jsonl", self.run_id), {}, store.get, {}, PERSONS, self.port(), control=self.control, gate=self.gate, research_figure_shas=[figs[g]["sha256"] for g in PS.GROUPS],
                               original_figure_shas=PS.original_figure_shas(), eval_markers=self.eval_marks(), final_log=self.dir / "final_bodies" / "final_log.jsonl", prompts=self.prompts, budget_rule="A", run_id=self.run_id, max_attempts=2,
                               budget=dict(BUDGET24, cap_usd=float(self.caps["approved_usd"])), max_billing_unknown=2, crash=self.o.get("crash"), model_cfg=self.model_cfg, dialogue_ctx=lambda d: ctxs[d])

    @staticmethod
    def eval_marks():
        return S23.Sim23.eval_marks() + ["EV" + "24-"]

    fh_mock = S22.Sim22.fh_mock

    # ---------------------------------------------------------------- 内部例外の対照
    def _boom(self, stage, fn, converted=None):
        inj = self.o.get("inject") or {}
        if inj.get("stage") != stage:
            return fn

        def g(*a, **kw):
            self.n_inject += 1
            if self.n_inject == int(inj.get("n", 1)):
                if converted is not None:
                    return converted(*a, **kw)
                raise FT.FixedFaultError24("synthetic internal fault with 秘密の文 that must not be stored")
            return fn(*a, **kw)
        return g

    def cfg(self, d, m, support=None):
        o = self.o
        fh = FH22.make_fh22(self.E["sc"])
        val = dict(S22.R18.VALIDATORS18, FH=FH22.validator22)
        val = {r: self._boom(f"validator:{r}", f) for r, f in val.items()}
        fh = self._boom("fh_apply", fh)
        fh = self._boom("fh_apply_converted", fh, lambda base, raw, nid, pid, hist: {"proposal_id": nid, "base_proposal_id": pid, "kind": "technical_failure", "valid": False, "has_layout": False, "state": None, "failure": "validation_exception:KeyError", "detail": {"exception": "KeyError", "message": "秘密の文"}})
        cfg = EN.make_cfg21(self.E, d, m, self.dir, None, {"P": None, "I": None, "FH": None}, self.mat[d][0], self._boom("support", support) if support is not None else None, max_proposals=o.get("max_proposals", 10),
                            stop_at=o.get("stop_at") if o.get("stop_method", m) == m and o.get("stop_dialogue", d) == d else None, condition=f"v24|{self.control.sha256[:16]}", scene_extra=getattr(self, "scene_extra", {}).get((d, m)), fh_fn=fh, validators=val)
        cfg.update(getattr(self, "cfg_over", {}))
        cfg["quantities_fn"], cfg["render_fn"] = self._boom("quantities", cfg["quantities_fn"]), self._boom("render", cfg["render_fn"])
        cfg["run_condition22"] = CT22.dialogue_condition22(self.cond, d)
        cfg["meta_base"] = dict(cfg["meta_base"], impl=RN24.RUNNER24_VERSION + "+" + (SP24.SUPPORT24_VERSION if o.get("support") == "real" else "stub"))
        return cfg

    def run_dialogue(self, d, m, T):
        if m == CN.METHOD:
            st = CN.run_connect24(lambda q: self.cfg(d, q), T, d)
        else:
            sup = self.make_support(self, d, m) if self.make_support else S21.stub_support21(self.E)
            st = RN24.Runner24(self.cfg(d, m, sup), T).run()
        sc = self.saved_scan()                                     # 対話が終わるたびに保存物を走査し、説明できない一致・生の応答の混入があれば、次の方式・対話を始めない
        with open(self.dir / "saved_scan_history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"after": f"{d}|{m}", **sc}, ensure_ascii=False) + "\n")
        if not sc["ok"]:
            self.control.halt("boundary_stop", "saved_scan: " + ", ".join(k for k in ("n_unexplained", "eval_mark_hits", "auth_hits", "unreadable", "raw_text_in_normal", "public_part_problems", "private_figures_in_normal") if sc[k]), dialogue=d, method=m)
        return st

    def run(self):
        f0 = RN24.v_persona20                                      # 本人役の検証関数は対話・接続確認のモジュールから直接呼ばれるので、内部例外の対照はそこを差し替える（終われば戻す）
        RN24.v_persona20 = CN.v_persona20 = self._boom("validator:P", f0)
        try:
            return CP.run_campaign24(self.dir, self.control, self.plan, self.transport, self.run_dialogue)
        finally:
            RN24.v_persona20 = CN.v_persona20 = f0
            if getattr(self, "loop", None):
                self.loop.close()

    def saved_scan(self, extra_files=()):
        """保存物の走査（通常の領域・限定領域の全ファイル）。"""
        ctx = self.ctx()
        _, figs = S22.specs_figs()
        return SS.scan_run24(self.dir, [(d, ms) for d, ms in self.plan], lambda d: ctx[d]["markers"], PERSONS, self.eval_marks(), [v["sha256"] for v in figs.values()] + list(PS.original_figure_shas()), self.run_id, extra_files)


def check_connect(s, mode="fake"):
    """接続確認の合否（connect24.connect_checks24）を、保存物から計算する。応答の中身の良し悪しは見ない。"""
    d, dl = s.dir, s.plan[0][0]
    p = d / "states" / f"{dl}_{CN.METHOD}_state.json"
    if not p.exists():
        return None
    st = V.load(p)
    own = next(x for x, q in s.mat[dl][1].items() if q == "X")
    ck, det = CN.connect_checks24(st, rows(d / "ledgers/journal.jsonl"), rows(d / "ledgers/responses.jsonl"), rows(d / CT.RAW_REL24), rows(d / "final_bodies/final_log.jsonl"), rows(s.gate.ledger_path), s.run_id, CT.MODEL24, own, s.control.halted())
    return {"kind": "connect_check_v24", "run_id": s.run_id, "mode": mode, "passed": all(ck.values()), "checks": ck, "detail": det, "proposal": (st["steps"].get("FH") or {}).get("proposal"), "output_class_P": (st["steps"].get("P") or {}).get("output_class"), "n_evidence_I": (st["steps"].get("I") or {}).get("n_evidence"),
            "terminated": st["terminated"]}


def recheck_connect(s, approval, mode="fake"):
    """予備実験へ進む前の照合（connect24.recheck24）。合格の旗・以前の走査の結果は使わず、全て計算し直す。"""
    c = check_connect(s, mode)
    scan = s.saved_scan()
    ck, det = CN.recheck24(s.dir, s.run_id, s.control, approval or {}, s.gate.ledger_path, (c or {}).get("checks"), scan, mode)
    return {"kind": "connect_recheck_v24", "run_id": s.run_id, "mode": mode, "passed": all(ck.values()), "checks": ck, "detail": det, "scan": {k: scan[k] for k in scan if k != "unexplained"}}


def child_run(script, run_dir, opts, timeout=900):
    """中断の対照などを別のプロセスで動かす。戻り値: (終了コード, 標準エラーの末尾, 標準出力の最後の行)。"""
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable, str(script), "child", str(run_dir), json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-900:] or None
    return p.returncode, err, (p.stdout or "").strip().splitlines()[-1:] or None


def summarize(run_dir):
    s = S23.summarize(run_dir)
    raw = rows(Path(run_dir) / CT.RAW_REL24)
    j = rows(Path(run_dir) / "ledgers/journal.jsonl")
    return dict(s, n_raw=len(raw), n_internal_fault=sum(1 for r in j if r.get("status") == "internal_fault"), n_verification_failed=sum(1 for r in j if r.get("status") == "verification_failed"), service_tiers=sorted({str((r["response"] or {}).get("service_tier")) for r in raw}))


state_of, StopRun = S23.state_of, RN14.StopRun
