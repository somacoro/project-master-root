"""pw-dev-v28 の実行の組み立て（予備・本比較）。既定は無送信。送信口・台帳・承認記録・応答の由来の印だけを実の実行（spatial_step2_pw_v28_real.py）が替える。

固定（設計に入る値）: 候補集合 CS2、応答の由来（mock・real_llm）、方式 B、v26 の受け側の規則、v28 の受け側の規則、選択規則 2、舗装の表示案 A（本人役と配置図だけ）。どれも呼び出しの引数で明示し、既定値で補わない。
opts（模擬だけ）: plan・unit・faults・port・delay・timeout・crash・approval_over・max_proposals・fh_plan・stop_at・ledger・prior_runs・caps_over・inject・support（real か stub）・support_inject（試験用に候補を絞る試行。実の実行では使えない）
"""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v24_sim as S24  # noqa: E402  読むだけ
import spatial_step2_pw_v25_sim as S25  # noqa: E402  読むだけ
import spatial_step2_pw_v28 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w14 import runner14 as RN14  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import send17 as S17  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT22  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w24 import campaign24 as CP  # noqa: E402
from plaza_backend.consensus_w24 import control24 as CT24  # noqa: E402
from plaza_backend.consensus_w24 import realport24 as RP  # noqa: E402
from plaza_backend.consensus_w24 import send24 as SD  # noqa: E402
from plaza_backend.consensus_w25 import quantities25 as Q25  # noqa: E402
from plaza_backend.consensus_w25 import savedscan25 as SS  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402
from plaza_backend.consensus_w28 import control28 as CT  # noqa: E402
from plaza_backend.consensus_w28 import interpret28 as I28  # noqa: E402
from plaza_backend.consensus_w28 import match28 as MT28  # noqa: E402
from plaza_backend.consensus_w28 import pipeline28 as PL28  # noqa: E402
from plaza_backend.consensus_w28 import runner28 as RN28  # noqa: E402
from plaza_backend.consensus_w28 import support28 as SP28  # noqa: E402
from plaza_backend.consensus_w28 import transport28 as T28  # noqa: E402

S22, EN, PS, V, PERSONS, SCENES, REAL_LEDGER, rows, sha = S24.S22, S24.EN, S24.PS, S24.V, S24.PERSONS, S24.SCENES, S24.REAL_LEDGER, S24.rows, S24.sha
FAKE = CT.FAKE_RUN_PREFIX28
MODEL_CFG = {r: dict(v, max_completion_tokens=CT.OUTPUT_CAPS28[r]) for r, v in S24.MODEL_CFG.items()}
RULES26, RULES28, SELECTION_RULE, METHOD_MODES, CS = dict(I26.RULES26_ON), dict(I28.RULES28_ON), "2", ("B",), "CS2"
START = M.PROT / "start_state_pw_v28.json"
SPEC = M.PROT / "evaluation_spec_v28.json"                                   # 評価の仕様（送信の前に固定する）
SECTION = {"pilot": "【6】・【7】（B 単独の技術予備）", "main": "【6】・【8】（FH と B の本比較）"}
EVAL_TAG = "EV" + "28-"


def start_state():
    """開始時の実台帳。保存した額は小数 7 桁に丸めてあるので、行数とハッシュが同じ時だけ、同じ行から計算した丸めない額を使う（違えば保存値のまま返し、照合で止まる）。"""
    d = V.load(START)["ledger"]
    st, usd = S17.prefix_state(REAL_LEDGER, d["rows"]), d["usd_cost_plus_reserved"]
    if (st["rows"], st["sha256"]) == (d["rows"], d["sha256"]) and abs(st["usd"] - usd) <= 5.1e-8:
        usd = st["usd"]
    return {"rows": d["rows"], "usd": usd, "sha256": d["sha256"]}


def code_sha():
    pk = HERE.parent / "plaza_backend"
    c = dict(S24.code_sha(), **{f"consensus_w{n}": V._dir_sha(pk / f"consensus_w{n}") for n in (2, 3, 4, 5, 7, 9, 10, 12, 25, 26, 28)}, sim25=M.file_sha16(S25.__file__), sim28=M.file_sha16(__file__))
    p = HERE / "spatial_step2_pw_v28_real.py"
    if p.exists():
        c["real_entry"] = M.file_sha16(p)
    return c


def common_conditions28(E, model_cfg, prompts, max_proposals, caps, support, origin):
    c = S24.common_conditions24(E, model_cfg, prompts, max_proposals, caps, support, origin)
    c["versions"].update(runner=RN28.RUNNER28_VERSION, transport=T28.TRANSPORT28_VERSION, support="stub" if support == "stub" else SP28.SUPPORT28_VERSION, pipeline=PL28.PIPELINE28_VERSION, scoring_table=MT28.MATCH28_VERSION)
    c["method_settings28"] = {"candidate_set": CS, "modes": list(METHOD_MODES), "output_origin": origin, "rules26": dict(RULES26), "rules28": dict(RULES28), "selection_rule": SELECTION_RULE, "scoring": {k: str(v) for k, v in sorted(EN.KB.INT12.items())},
                              "persona_quantities": Q25.QUANTITIES25_VERSION, "fh_quantities": "従来のまま（面積の数値なし）"}
    c["code"] = code_sha()
    return c


def approval_record28(design, ledger, n_rows, mock=True, **over):
    st, c, i = S17.prefix_state(ledger, n_rows), design["caps"], design["conditions"]["identity"]
    return dict({"approved_usd": c["approved_usd"], "approved_by": "mock（無送信の確認用。実の承認ではない）", "approved_at": "mock", "quote": "mock", "run_id": design["run_id"], "unit": design["unit"], "design_sha256": design["design_sha256"], "ledger_at_approval_usd": st["usd"],
                 "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_billing_unknown": c["max_billing_unknown"], "budget_rule": design["budget_rule"], "mock": mock, "global": copy.deepcopy(c["global"]),
                 "basis": {"request_path": i["request_path"], "request_sha256": i["request_sha256"], "prereg_sha256": i["prereg_sha256"], "section": SECTION.get(design["unit"], "mock"), "delegation": S24.DELEGATION}, "implementation_version": i["implementation_version"],
                 "conditions_sha256": CT22.sha22(CT22.key_hashes22(design["conditions"]))}, **over)


def body_sink(run_dir):
    """最終の要求本文の保存（画像はハッシュ）。本人役の本文は私的な材料を含むので限定領域。対話ごとに分ける。"""
    def f(role, tag, sha_, body):
        d = Path(run_dir) / ("persona_and_evaluator_only/bodies" if role == "P" else "final_bodies/bodies") / str(tag["dialogue"])
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{tag['method']}_round{tag['round']}_{role}{'_' + tag['person'] if tag.get('person') else ''}_{sha_[:12]}.json"
        if not p.exists():
            p.write_text(json.dumps({"final_sha": sha_, "role": role, **tag, "request": body}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return f


class Sim28(S24.Sim24):
    def __init__(self, run_dir, unit, mode="fake", approval=None, opts=None, scripts=None, textmap=None, plan=None, run_id=None, prior_runs=(), http=None):
        if mode not in ("fake", "real"):
            raise ValueError(mode)
        if mode == "real" and (opts or scripts or http):
            raise SystemExit("実の実行では、設定の上書き・台本・偽の応答を使わない")
        o = self.o = dict({"cs": CS, "support": "real", "port": "loopback"}, **(opts or {}))
        self.dir, self.unit, self.mode, self.keep = Path(run_dir), unit, mode, []
        self.E = EN.env21(o["cs"])
        self.plan = [(d, list(ms)) for d, ms in (plan or o["plan"])]
        self.pair = {d: SCENES[d.split("_")[0]] for d, _ in self.plan}
        self.scripts, self.textmap, self.http_in, self.make_support = scripts, textmap, http, None
        self.model_cfg, self.prompts, self.n_inject = copy.deepcopy(MODEL_CFG), None, 0
        for r, ch in (o.get("model_over") or {}).items():
            self.model_cfg[r].update(ch)
        self.mat = {d: S22.persona_materials(self.pair[d]) for d, _ in self.plan}
        if o.get("edit"):
            o["edit"](self)
        self.run_id = run_id or o.get("run_id") or FAKE + unit
        if mode == "real":
            self.ledger = REAL_LEDGER
            start = start_state()
        else:
            self.ledger = S22.seed_ledger(Path(o.get("ledger") or self.dir / "ledgers" / "isolated_mock_ledger.jsonl"))
            start = S17.prefix_state(self.ledger, 3)
        prior = list(prior_runs or o.get("prior_runs") or ())
        lim = CT.UNIT_LIMITS28[unit]
        g = CT.global_caps28(start, prior, self.ledger)
        g.update(o.get("global_over") or {})
        self.caps = dict({"approved_usd": lim["approved_usd"], "max_attempts": lim["max_attempts"], "max_billing_unknown": max(0, CT.GLOBAL28["max_billing_unknown"] - sum(v["billing_unknown"] for v in g["prior"].values())), "max_transport_attempts_per_call": 2,
                          "logical_calls": copy.deepcopy(lim["logical_calls"]), "global": g}, **(o.get("caps_over") or {}))
        dialogues = {d: {"methods": ms, "persons": {p: CT22.persona_row22(gr, self.mat[d][0][p]) for p, gr in zip(PERSONS, self.pair[d])}} for d, ms in self.plan}
        inputs = CT22.sha22({"dialogues": dialogues, "plan": [[d, ms] for d, ms in self.plan]})
        crit = CT.file_sha28(SPEC) if SPEC.exists() else "not_fixed_yet"
        code = common_conditions28(self.E, self.model_cfg, self.prompts, o.get("max_proposals", 10), self.caps, o["support"], self.origin())
        self.cond = CT.run_conditions28(code, dialogues, CT.identity28(self.run_id, unit, code["code"], inputs, crit))
        self.design = T22.design22(unit, self.run_id, self.cond, self.caps, "A")
        if mode == "fake":
            approval = None if o.get("no_approval") else approval_record28(self.design, self.ledger, int(o.get("approval_rows") or len(rows(self.ledger)) if not (self.dir / "identity.json").exists() else V.load(self.dir / "identity.json")["ledger_baseline"]["rows"]))
            for k, v in (o.get("approval_over") or {}).items():
                approval[k] = dict(approval[k], **v) if isinstance(v, dict) else v
        self.gate = CT.Gate28(self.design, approval, self.run_id, self.ledger, REAL_LEDGER, mode)
        self.control = CT.RunControl28(self.dir, self.cond, self.gate)

    def origin(self):
        return "real_llm" if self.mode == "real" else "mock"

    def known(self):
        return {f"{r['call_id']}:{r['attempt']}" for r in rows(self.dir / "ledgers/journal.jsonl") if r.get("status") == "reserved"}

    @staticmethod
    def eval_marks():
        return S24.Sim24.eval_marks() + ["EV" + "25-", EVAL_TAG]

    def port(self):
        if self.mode == "real":
            return RP.RealPort24("real", self.run_id, check=lambda: self.gate.problems(self.known())[0])
        o = self.o
        self.http = self.http_in or S25.FakeHttp25(S22.responders22(self.scripts, self.textmap, fh=self.fh_mock(), sayings=getattr(self, "sayings", None)), log=self.dir / "final_bodies" / "http_log.jsonl", faults=o.get("faults") or ())
        if o.get("port") == "loopback":
            self.loop = S24.Loopback(self.http, delay=o.get("delay", 3.0))
            return RP.RealPort24("loopback", self.run_id, endpoint=self.loop.url, timeout=o.get("timeout", 30))
        return RP.FakePort24(self.http)

    def transport(self):
        store, ctxs = S22.figure_store(), self.ctx()
        _, figs = S22.specs_figs()
        return T28.Transport28(CT24.Journal24(self.dir / "ledgers" / "journal.jsonl", self.run_id), {}, store.get, {}, PERSONS, self.port(), control=self.control, gate=self.gate, research_figure_shas=[figs[g]["sha256"] for g in PS.GROUPS],
                               original_figure_shas=PS.original_figure_shas(), eval_markers=self.eval_marks(), final_log=self.dir / "final_bodies" / "final_log.jsonl", prompts=self.prompts, budget_rule="A", run_id=self.run_id, max_attempts=2,
                               budget=dict(S24.BUDGET24, cap_usd=float(self.caps["approved_usd"])), max_billing_unknown=max(1, int(self.caps["max_billing_unknown"])), crash=self.o.get("crash"), model_cfg=self.model_cfg, dialogue_ctx=lambda d: ctxs[d],
                               body_sink=body_sink(self.dir))

    def support(self, d, m):
        if self.o["support"] == "stub":
            return S24.S21.stub_support21(self.E)
        return SP28.make_support28(self.E, EN.KB.INT12, cs_name=self.E["cs"], spec_cs=None, modes=METHOD_MODES, iprime_version=IP16.IPRIME16_VERSION, origin=self.origin(), rules26=RULES26, rules28=RULES28, selection_rule=SELECTION_RULE, keep=self.keep, inject=self.o.get("support_inject"),
                                   row_hook=MT28.save_hook28(self.dir, d, m, PERSONS, METHOD_MODES))

    def cfg(self, d, m, support=None):
        q = Q25.quantities25(EN.quantities21(self.E), self.E["measurer"])
        rd = lambda sub: Q25.render25(EN.make_render21(self.E, self.dir, sub))  # noqa: E731
        self.cfg_over = {"quantities_fn": q, "render_fn": rd(f"{d}/{m}"), "initial_image": rd(f"{d}/shown_initial")(self.E["st0"], "P000", q(self.E["st0"]))}
        c = super().cfg(d, m, support)
        c["iprime"] = dict(c["iprime"], origin=self.origin())
        c["meta_base"] = dict(c["meta_base"], impl=RN28.RUNNER28_VERSION + "+" + (SP28.SUPPORT28_VERSION if self.o["support"] == "real" else "stub"), condition=f"v28|{self.control.sha256[:16]}")
        return c

    def run_dialogue(self, d, m, T):
        st = RN28.Runner28(self.cfg(d, m, self.support(d, m)), T).run()
        sc = self.saved_scan()                                         # 対話が終わるたびに保存物を走査し、説明できない一致・生の応答の混入があれば、次の方式・対話を始めない
        with open(self.dir / "saved_scan_history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"after": f"{d}|{m}", **sc}, ensure_ascii=False) + "\n")
        if not sc["ok"]:
            self.control.halt("boundary_stop", "saved_scan: " + ", ".join(k for k in ("n_unexplained", "eval_mark_hits", "auth_hits", "unreadable", "raw_text_in_normal", "public_part_problems", "private_figures_in_normal") if sc[k]), dialogue=d, method=m)
        return st

    def run(self):
        f0 = S24.RN24.v_persona20
        S24.RN24.v_persona20 = self._boom("validator:P", f0)
        try:
            return CP.run_campaign24(self.dir, self.control, self.plan, self.transport, self.run_dialogue)
        finally:
            S24.RN24.v_persona20 = f0
            if getattr(self, "loop", None):
                self.loop.close()

    def saved_scan(self, extra_files=()):
        ctx = self.ctx()
        _, figs = S22.specs_figs()
        return SS.scan_run25(self.dir, [(d, ms) for d, ms in self.plan], lambda d: ctx[d]["markers"], PERSONS, self.eval_marks(), [v["sha256"] for v in figs.values()] + list(PS.original_figure_shas()), self.run_id, extra_files, sources={})


state_of, summarize, StopRun = S24.state_of, S24.summarize, RN14.StopRun


def persona_bodies28(run_dir, d, method):
    """本人役の送信本文（限定領域）から、示された案の ID・一覧・配置図のハッシュ・公開の発話だけを読む。"""
    out = {}
    for p in sorted((Path(run_dir) / "persona_and_evaluator_only/bodies" / d).glob("*_P_*.json")):
        b = json.loads(p.read_text(encoding="utf-8"))
        if b["role"] != "P" or b["method"] not in ("shared", method):
            continue
        c = b["request"]["messages"][1]["content"]
        body = json.loads(c[0]["text"])
        figs = [x["image_url"]["url"] for x in c if x.get("type") == "image_url"]
        out[f"round{b['round']}-{b['person']}"] = {"current": body["public"].get("current_proposal_id"), "ids": [x["proposal_id"] for x in body["public"].get("proposals") or []], "latest_attempt": (body["public"].get("latest_attempt") or {}).get("proposal_id"),
                                                   "image_sha": figs[1].split("sha256:")[1].split(" ")[0].strip(">") if len(figs) > 1 and "sha256:" in figs[1] else (figs[1].split("sha256=")[1].strip(">") if len(figs) > 1 and "sha256=" in figs[1] else None),
                                                   "own_figure_sha": figs[0].split("sha256=")[-1].split("sha256:")[-1].split(" ")[0].strip(">") if figs else None, "n_images": len(figs), "public": body["public"], "persona_id": body.get("persona_id")}
    return out

