"""実行の組み立て（既定は無送信）（pw-dev-v31）。spatial_step2_pw_v29_sim.py から analysis/spatial_step2_pw_v31_gen.py で機械的に作った（直接は編集しない。v29 は変えていない）。

差: 本人役の指示文を persona31 に、承認・上限の照合を control31 に、保存先・開始時の台帳を v31 に替えた。支援・選択・I′・進行・送信は consensus_w29 のまま
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28_sim as S28  # noqa: E402  読むだけ

sys.argv = _ARGV
from plaza_backend.consensus_w25 import savedscan25 as SS  # noqa: E402
from plaza_backend.consensus_w31 import control31 as CT  # noqa: E402
from plaza_backend.consensus_w31 import persona31 as P31  # noqa: E402
from plaza_backend.consensus_w29 import iprime29 as IP29  # noqa: E402
from plaza_backend.consensus_w29 import live29 as LV29  # noqa: E402
from plaza_backend.consensus_w29 import match29 as MT29  # noqa: E402
from plaza_backend.consensus_w29 import persona29 as P29  # noqa: E402
from plaza_backend.consensus_w29 import pipeline29 as PL29  # noqa: E402
from plaza_backend.consensus_w29 import runner29 as RN29  # noqa: E402
from plaza_backend.consensus_w29 import support29 as SP29  # noqa: E402
from plaza_backend.consensus_w29 import transport29 as T29  # noqa: E402
from plaza_backend.consensus_w29 import weights29 as W29  # noqa: E402

M28, S24, S22, S17, EN, PS, V, PERSONS, REAL_LEDGER, rows, CT22, CT24, SD, RP, T22, CP, Q25 = (S28.M, S28.S24, S28.S22, S28.S17, S28.EN, S28.PS, S28.V, S28.PERSONS, S28.REAL_LEDGER, S28.rows, S28.CT22, S28.CT24, S28.SD, S28.RP, S28.T22, S28.CP, S28.Q25)
OUT31 = M28.OUT28.parent / "v31"
PROT = OUT31 / "protocol"
RUN31 = OUT31 / "runs" / "pw-v31-20261224a"
V29P = M28.OUT28.parent / "v29" / "protocol"                                # 本人役の順位・評価の仕様（v29 と同じ。読むだけ）
START, SPEC, PRIORITY = PROT / "start_state_pw_v31.json", V29P / "evaluator_only" / "eval_priority_v29.json", V29P / "persona_and_evaluator_only" / "persona_priority_v29.json"
MODEL_CFG = {r: dict(v, max_completion_tokens=CT.OUTPUT_CAPS31[r], reasoning_effort=CT.EFFORT31[r]) for r, v in S28.MODEL_CFG.items()}
RULES26, RULES28, SELECTION_RULE, MODES, CS = dict(S28.RULES26), dict(S28.RULES28), "2", ("B",), "CS2"
STAGE, LAM, MAX_PROPOSALS, N_PROC = "D3", W29.LAMBDA29, 6, 8
PROMPTS = {"P": P31.PERSONA_PROMPT31, "I": IP29.SYSTEM_PROMPT29}
SECTION = {"d5": "■2・8・9（1 班×5 班 v29 の改訂方式 B、教示だけ変更、新規 1 対話）", "d3": "■2・8・9（1 班×3 班 v29 の改訂方式 B、教示だけ変更、新規 1 対話）"}


def start_state():
    d = V.load(START)["ledger"]
    st, usd = S17.prefix_state(REAL_LEDGER, d["rows"]), d["usd_cost_plus_reserved"]
    if (st["rows"], st["sha256"]) == (d["rows"], d["sha256"]) and abs(st["usd"] - usd) <= 5.1e-8:
        usd = st["usd"]
    return {"rows": d["rows"], "usd": usd, "sha256": d["sha256"]}


def code_sha():
    pk = HERE.parent / "plaza_backend"
    c = dict(S28.code_sha(), consensus_w29=V._dir_sha(pk / "consensus_w29"), consensus_w31=V._dir_sha(pk / "consensus_w31"), sim31=M28.file_sha16(__file__))
    p = HERE / "spatial_step2_pw_v31_real.py"
    if p.exists():
        c["real_entry31"] = M28.file_sha16(p)
    return c


def common_conditions31(E, model_cfg, prompts, max_proposals, caps, support, origin):
    c = S24.common_conditions24(E, model_cfg, prompts, max_proposals, caps, support, origin)
    c["versions"].update(runner=RN29.RUNNER29_VERSION, transport=T29.TRANSPORT29_VERSION, support="stub" if support == "stub" else SP29.SUPPORT29_VERSION, pipeline=PL29.PIPELINE29_VERSION, persona=P31.PERSONA31_VERSION, iprime=IP29.IPRIME29_VERSION, select=LV29.SELECT29_VERSION, scoring_table=MT29.MATCH29_VERSION)
    c["method_settings29"] = {"candidate_set": CS, "modes": list(MODES), "output_origin": origin, "rules26": dict(RULES26), "rules28": dict(RULES28), "stage": STAGE, "lambda": LAM, "scoring": {k: str(v) for k, v in sorted(EN.KB.INT12.items())},
                              "vocab29_sha256": hashlib.sha256(json.dumps(IP29.vocab29(E["vocab15"]), sort_keys=True, ensure_ascii=False).encode()).hexdigest(), "persona_quantities": Q25.QUANTITIES25_VERSION, "persona_ranking29": "本人役の入力だけ（研究者の設定）"}
    c["code"] = code_sha()
    return c


def approval_record31(design, ledger, n_rows, mock=True, **over):
    r = S28.approval_record28(design, ledger, n_rows, mock)
    r["basis"]["section"] = SECTION.get(design["unit"], "mock")
    r["basis"]["approval_document"] = CT.approval_document31(design["run_id"], "fake" if mock else "real")
    return dict(r, **over)


class Sim31(S28.Sim28):
    def __init__(self, run_dir, unit, mode="fake", approval=None, opts=None, scripts=None, textmap=None, plan=None, run_id=None, prior_runs=(), http=None):
        if mode not in ("fake", "real"):
            raise ValueError(mode)
        if mode == "real" and (opts or scripts or http):
            raise SystemExit("実の実行では、設定の上書き・台本・偽の応答を使わない")
        o = self.o = dict({"cs": CS, "support": "real", "port": "loopback"}, **(opts or {}))
        self.dir, self.unit, self.mode, self.keep = Path(run_dir), unit, mode, []
        self.E = EN.env21(o["cs"])
        self.plan = [(d, list(ms)) for d, ms in (plan or o["plan"])]
        self.pair = {d: S28.SCENES[d.split("_")[0]] for d, _ in self.plan}
        self.scripts, self.textmap, self.http_in, self.make_support = scripts, textmap, http, None
        self.model_cfg, self.prompts, self.n_inject = copy.deepcopy(MODEL_CFG), dict(PROMPTS), 0
        for r, ch in (o.get("model_over") or {}).items():
            self.model_cfg[r].update(ch)
        pri = V.load(PRIORITY)["groups"]
        self.priority = {d: {p: pri[str(g)] for p, g in zip(PERSONS, self.pair[d])} for d, _ in self.plan}
        self.mat = {}
        for d, _ in self.plan:
            priv, owner = S22.persona_materials(self.pair[d])
            self.mat[d] = ({p: P29.private29(priv[p], self.priority[d][p]) for p in PERSONS}, owner)
        self.fh_mock = lambda: None                                          # FH は呼ばない
        if o.get("edit"):
            o["edit"](self)
        self.run_id = run_id or o.get("run_id") or CT.FAKE_RUN_PREFIX31 + unit
        if mode == "real":
            self.ledger, start = REAL_LEDGER, start_state()
        else:
            self.ledger = S22.seed_ledger(Path(o.get("ledger") or self.dir / "ledgers" / "isolated_mock_ledger.jsonl"))
            start = S17.prefix_state(self.ledger, 3)
        g = CT.global_caps31(start, list(prior_runs or o.get("prior_runs") or ()), self.ledger)
        g.update(o.get("global_over") or {})
        lim = CT.UNIT_LIMITS31[unit]
        self.caps = dict({"approved_usd": lim["approved_usd"], "max_attempts": lim["max_attempts"], "max_billing_unknown": max(0, CT.GLOBAL31["max_billing_unknown"] - sum(v["billing_unknown"] for v in g["prior"].values())), "max_transport_attempts_per_call": 2,
                          "logical_calls": copy.deepcopy(lim["logical_calls"]), "global": g}, **(o.get("caps_over") or {}))
        dialogues = {d: {"methods": ms, "persons": {p: CT22.persona_row22(gr, self.mat[d][0][p]) for p, gr in zip(PERSONS, self.pair[d])}} for d, ms in self.plan}
        inputs = CT22.sha22({"dialogues": dialogues, "plan": [[d, ms] for d, ms in self.plan]})
        code = common_conditions31(self.E, self.model_cfg, self.prompts, o.get("max_proposals", MAX_PROPOSALS), self.caps, o["support"], self.origin())
        self.cond = CT.run_conditions31(code, dialogues, CT.identity31(self.run_id, unit, code["code"], inputs, CT.file_sha31(SPEC)))
        self.design = T22.design22(unit, self.run_id, self.cond, self.caps, "A")
        if mode == "fake":
            n = int(o.get("approval_rows") or len(rows(self.ledger))) if not (self.dir / "identity.json").exists() else V.load(self.dir / "identity.json")["ledger_baseline"]["rows"]
            approval = None if o.get("no_approval") else approval_record31(self.design, self.ledger, n)
            for k, v in (o.get("approval_over") or {}).items():
                approval[k] = dict(approval[k], **v) if isinstance(v, dict) else v
        self.gate = CT.Gate31(self.design, approval, self.run_id, self.ledger, REAL_LEDGER, mode)
        self.control = CT.RunControl31(self.dir, self.cond, self.gate)

    @staticmethod
    def eval_marks():
        return S28.Sim28.eval_marks() + ["EV" + "29-", "EV" + "31-"]

    def ctx(self):
        """目印に、順位の文（人物ごと）を足す。"""
        c = super().ctx()
        return {d: dict(v, markers={p: list(ms) + (P29.markers29(self.priority[d][p]) if p in PERSONS else []) for p, ms in v["markers"].items()}) for d, v in c.items()}

    def transport(self):
        store, ctxs = S22.figure_store(), self.ctx()
        _, figs = S22.specs_figs()
        return T29.Transport29(CT24.Journal24(self.dir / "ledgers" / "journal.jsonl", self.run_id), {}, store.get, {}, PERSONS, self.port(), control=self.control, gate=self.gate, research_figure_shas=[figs[g]["sha256"] for g in PS.GROUPS],
                               original_figure_shas=PS.original_figure_shas(), eval_markers=self.eval_marks(), final_log=self.dir / "final_bodies" / "final_log.jsonl", prompts=self.prompts, budget_rule="A", run_id=self.run_id, max_attempts=2,
                               budget=dict(S24.BUDGET24, cap_usd=float(self.caps["approved_usd"])), max_billing_unknown=max(1, int(self.caps["max_billing_unknown"])), crash=self.o.get("crash"), model_cfg=self.model_cfg, dialogue_ctx=lambda d: ctxs[d],
                               body_sink=S28.body_sink(self.dir))

    def support(self, d, m):
        if self.o["support"] == "stub":
            return S24.S21.stub_support21(self.E)
        return SP29.make_support29(self.E, EN.KB.INT12, cs_name=self.E["cs"], spec_cs=None, modes=MODES, iprime_version=IP29.IPRIME29_VERSION, origin=self.origin(), rules26=RULES26, rules28=RULES28, selection_rule=SELECTION_RULE, stage29=STAGE, lam29=LAM, n_proc29=self.o.get("n_proc", N_PROC),
                                   sink29=MT29.make_sink29(self.dir, d, m), keep=self.keep, inject=self.o.get("support_inject"))

    def cfg(self, d, m, support=None):
        c = super().cfg(d, m, support)
        c["vocab15"] = IP29.vocab29(self.E["vocab15"])
        c["max_proposals"] = int(self.o.get("max_proposals", MAX_PROPOSALS))       # 条件に書いた回数と同じ値を、対話の実行処理に渡す
        c["iprime"] = dict(c["iprime"], version=IP29.IPRIME29_VERSION, origin=self.origin())
        c["meta_base"] = dict(c["meta_base"], impl=RN29.RUNNER29_VERSION + "+" + (SP29.SUPPORT29_VERSION if self.o["support"] == "real" else "stub"), condition=f"v31|{self.control.sha256[:16]}")
        return c

    def run_dialogue(self, d, m, T):
        st = RN29.Runner29(self.cfg(d, m, self.support(d, m)), T).run()
        sc = self.saved_scan()
        with open(self.dir / "saved_scan_history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"after": f"{d}|{m}", **sc}, ensure_ascii=False) + "\n")
        if not sc["ok"]:
            self.control.halt("boundary_stop", "saved_scan: " + ", ".join(k for k in ("n_unexplained", "eval_mark_hits", "auth_hits", "unreadable", "raw_text_in_normal", "public_part_problems", "private_figures_in_normal", "priority_key_hits") if sc.get(k)), dialogue=d, method=m)
        return st

    def saved_scan(self, extra_files=()):
        ctx = self.ctx()
        _, figs = S22.specs_figs()
        sc = SS.scan_run25(self.dir, [(d, ms) for d, ms in self.plan], lambda d: ctx[d]["markers"], PERSONS, self.eval_marks(), [v["sha256"] for v in figs.values()] + list(PS.original_figure_shas()), self.run_id, extra_files, sources={})
        hits = priority_key_hits(self.dir)
        return dict(sc, priority_key_hits=hits, ok=bool(sc["ok"]) and not hits)


def priority_key_hits(run_dir):
    """通常の領域（支援側・公開の保存物・条件の記録）に、本人役の順位の欄の名前がないこと。"""
    out = []
    for p in sorted(Path(run_dir).rglob("*")):
        if not p.is_file() or SS.RESTRICTED in p.parts or p.suffix in (".png", ".npz"):
            continue
        if P29.PRIORITY_KEY in SS._read(p):
            out.append(str(p.relative_to(run_dir)))
    return out


persona_bodies31, state_of, summarize = S28.persona_bodies28, S28.state_of, S28.summarize
