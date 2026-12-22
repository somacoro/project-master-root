"""pw-dev-v25 の実行の組み立て（I′ 単独の診断と、修正の確認に使う模擬の対話）。既定は無送信。

DiagSim25: 旧い公開発話の由来の照合 → 入力の復元 → 条件・設計・承認・台帳・送信処理・逐次実行。mode="fake"（関数だけの偽の HTTP、または 127.0.0.1 の受け手。隔離した台帳・模擬承認。認証情報を読まない）と
  mode="real"（spatial_step2_pw_v25_real.py だけが使う）の違いは、送信口・台帳・承認記録・応答の由来の印だけ。
Sim25: v24 の通し（Sim24）の送信処理・対話処理だけを v25 に替えたもの。
"""
import copy
import json
import lzma
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v24_sim as S24  # noqa: E402  読むだけ
import spatial_step2_pw_v25 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT22  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w24 import campaign24 as CP  # noqa: E402
from plaza_backend.consensus_w24 import control24 as CT24  # noqa: E402
from plaza_backend.consensus_w24 import realport24 as RP  # noqa: E402
from plaza_backend.consensus_w24 import send24 as SD  # noqa: E402
from plaza_backend.consensus_w25 import control25 as CT  # noqa: E402
from plaza_backend.consensus_w25 import downstream25 as DS  # noqa: E402
from plaza_backend.consensus_w25 import failure25 as FL  # noqa: E402
from plaza_backend.consensus_w25 import inputcheck25 as IC  # noqa: E402
from plaza_backend.consensus_w25 import iprime_diag25 as DG  # noqa: E402
from plaza_backend.consensus_w25 import match25 as MT25  # noqa: E402
from plaza_backend.consensus_w25 import runner25 as RN25  # noqa: E402
from plaza_backend.consensus_w25 import savedscan25 as SS  # noqa: E402
from plaza_backend.consensus_w25 import source25 as SR  # noqa: E402
from plaza_backend.consensus_w25 import transport25 as T25  # noqa: E402

V, EN, PS, S22, PERSONS, REAL_LEDGER, rows = M.V, S24.EN, S24.PS, S24.S22, S24.PERSONS, S24.REAL_LEDGER, S24.rows
DIALOGUE, SRC_METHOD, SRC_RUN = "N1x3_r1", "FH", "nd24-pilot-20261222a"
SRC_DIR = M.OUT24 / "runs" / SRC_RUN
MODEL_I = {"model": CT.MODEL25, "reasoning_effort": CT.EFFORT25, "max_completion_tokens": CT.OUTPUT_CAP25, "service_tier": SD.SERVICE_TIER24}
CRITERIA = M.PROT / "diag_expectations_v25.json"                       # 事前の期待・評価基準（送信の前に固定する）
CAPS = {"approved_usd": CT.UNIT_LIMITS25[CT.UNIT25]["approved_usd"], "max_attempts": 10, "max_billing_unknown": 2, "max_transport_attempts_per_call": 2, "logical_calls": {"I": 5}}
SECTION = "【6】・【7】（I′ 単独の実抽出診断）"


class FakeHttp25(S24.FakeHttp24):
    """出力上限の打切り（本文が空・途中まで）と、通常でない終了理由を足す。使用量は、推論だけで上限に達した形にする。"""

    CUT = ("truncated_empty", "truncated_partial", "content_filter")

    def __call__(self, url, headers, payload, timeout):
        role = self.role_of(payload)
        n, kind = self.n.get(role, 0) + 1, None
        for f in self.faults:
            if not f["used"] and f["kind"] in self.CUT and f["role"] == role and f.get("n") in (None, n):
                f["used"], kind = not f.get("sticky"), f["kind"]
                break
        hide, self.faults = [f for f in self.faults if f["kind"] in self.CUT], [f for f in self.faults if f["kind"] not in self.CUT]
        try:
            res = super().__call__(url, headers, payload, timeout)
        finally:
            self.faults = self.faults + hide
        if kind:
            ch, cap = res["choices"][0], int(payload["max_completion_tokens"])
            t = json.dumps({"evidence": [{"type": "wish", "span": "模擬の応答（途中で切れた・通常でない終了の対照。実の発話ではない）", "item": "lawn_area"}]}, ensure_ascii=False)      # 保存物の検査が、短い断片を指示文の同じ字句と取り違えない長さにする
            ch["message"]["content"], ch["finish_reason"] = ("" if kind == "truncated_empty" else t[: max(1, len(t) // 2)]), ("content_filter" if kind == "content_filter" else "length")
            if kind != "content_filter":
                res["usage"].update(completion_tokens=cap, completion_tokens_details={"reasoning_tokens": cap if kind == "truncated_empty" else cap // 2})
        return res


def source_state():
    return V.load(SRC_DIR / "states" / f"{DIALOGUE}_{SRC_METHOD}_state.json")


_IN = {}


def source():
    if "src" not in _IN:
        _IN["src"] = SR.load_public25(SRC_DIR, DIALOGUE, SRC_METHOD, SRC_RUN, M.ROOT)
    return copy.deepcopy(_IN["src"])


def inputs25(E):
    st = source_state()
    return {uid: DG.rebuild25(st, uid, E) for uid in DG.TARGETS25}


def request_of(body, model=None):
    return SD.build_request24("I", body, model_cfg={"I": dict(model or MODEL_I)})


def sent_env_fields():
    """v24 の実行が実際に送った I′ の本文（round0-X）の、場面の欄。"""
    p = sorted((SRC_DIR / "final_bodies/bodies").glob("*_round0_I_X_*.json"))[0]
    u = IC.user_json(V.load(p)["request"])
    return {k: u[k] for k in IC.ENV_KEYS}


def input_problems(uid, x, E, src=None):
    """送る前の入力の検査（復元の関数とは別の手順）。"""
    st = source_state()
    base = next((p["state"] for p in st["proposals"] if p["proposal_id"] == x["body"].get("base_label")), E["st0"])
    objs = IP15.objects15(base, E["scopes"], E["spec"])
    return IC.check_input25(uid, x["body"], request_of(x["body"])["request"], (src or source())["rows"], st["proposals"], sent_env_fields(), IP16.SYSTEM_PROMPT16, objs)


def inputs_table(inputs):
    """5 件の送信予定本文のハッシュと由来（設計に固定する値）。"""
    src = {r["utterance_id"]: r for r in source()["rows"]}
    out = {}
    for uid, x in inputs.items():
        fr, s = request_of(x["body"]), src[uid]
        out[uid] = {"final_sha": fr["final_sha"], "system_sha": fr["system_sha"], "text_bytes": fr["text_bytes"], "input_tokens_bound": fr["input_tokens_bound"], "base": x["base"], "labels": x["labels"], "context_ids": x["context_ids"], "n_objects": x["n_objects"],
                    "source": {k: s[k] for k in ("source_run_id", "source_method", "round", "person", "utterance_id", "call_id", "attempt", "text_sha256")}}
    return out


def code_sha():
    pk = HERE.parent / "plaza_backend"
    c = dict(S24.code_sha(), consensus_w25=V._dir_sha(pk / "consensus_w25"), sim25=M.file_sha16(__file__))
    p = HERE / "spatial_step2_pw_v25_real.py"
    if p.exists():
        c["real_entry"] = M.file_sha16(p)
    return c


def common_conditions25(E, origin):
    s16 = lambda t: S24.sha(t)[:16]  # noqa: E731
    b = S24.BUDGET24
    return {"model_cfg": {"I": dict(MODEL_I)}, "system_sha": {"I": s16(IP16.SYSTEM_PROMPT16)}, "versions": {"iprime": IP16.IPRIME16_VERSION, "diag": DG.DIAG25_VERSION, "transport": T25.TRANSPORT25_VERSION, "boundary": T25.BD.BOUNDARY23_VERSION, "source": SR.SOURCE25_VERSION, "failure": FL.FAILURE25_VERSION, "output_origin": origin},
            "environment": {"cs": E["cs"], "env_key": E["env_key"], "permission": E["permission"], "initial_state": S24.sha(json.dumps(E["st0"], sort_keys=True, ensure_ascii=False))},
            "rules": {"targets": list(DG.TARGETS25), "first_then_rest": True, "max_transport_attempts_per_call": 2, "retry": "打切り・空の本文・形式不正だけ", "no_retry": "正常な空・意味の誤り・取得漏れ・通信の失敗・429・課金不明", "sequential": True, "images": 0},
            "budget": {"rule": "A", "caps": copy.deepcopy(CAPS), "price_in": b["price_in"], "price_out": b["price_out"], "service_tier": SD.SERVICE_TIER24, "tier_mismatch_multiplier": SD.TIER_WORST_MULTIPLIER24}, "code": code_sha()}


def approval_record25(design, ledger, n_rows, mock=True, **over):
    st, c, i = S24.S17.prefix_state(ledger, n_rows), design["caps"], design["conditions"]["identity"]
    return dict({"approved_usd": c["approved_usd"], "approved_by": "mock（無送信の確認用。実の承認ではない）", "approved_at": "mock", "quote": "mock", "run_id": design["run_id"], "unit": design["unit"], "design_sha256": design["design_sha256"], "ledger_at_approval_usd": st["usd"],
                 "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_billing_unknown": c["max_billing_unknown"], "budget_rule": design["budget_rule"], "mock": mock,
                 "basis": {"request_path": i["request_path"], "request_sha256": i["request_sha256"], "section": SECTION, "delegation": S24.DELEGATION}, "implementation_version": i["implementation_version"], "conditions_sha256": CT22.sha22(CT22.key_hashes22(design["conditions"]))}, **over)


def body_sink(run_dir):
    def f(role, tag, sha_, body):
        d = Path(run_dir) / ("persona_and_evaluator_only/bodies" if role == "P" else "final_bodies/bodies")      # 本人役の本文（自分だけの資料を含む）は限定領域
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{tag['method']}_round{tag['round']}_{role}_{tag['person']}_{sha_[:12]}.json"
        if not p.exists():
            p.write_text(json.dumps({"final_sha": sha_, "role": role, **tag, "request": body}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return f


def empty_out(_b=None, _n=None):
    return json.dumps({"evidence": []}, ensure_ascii=False)


class DiagSim25:
    """opts（模擬だけ）: faults・port・crash・approval_over・edit_inputs・responder・inject_downstream。"""

    def __init__(self, run_dir, mode="fake", approval=None, opts=None, run_id=None, http=None):
        if mode not in ("fake", "real"):
            raise ValueError(mode)
        if mode == "real" and (opts or http):
            raise SystemExit("実の実行では、設定の上書き・偽の応答を使わない")
        o = self.o = dict(opts or {})
        self.dir, self.mode, self.http_in = Path(run_dir), mode, http
        self.run_id = run_id or CT.FAKE_RUN_PREFIX25 + "diag"
        self.E = EN.env21("CS2")
        self.src = source()
        self.inputs = inputs25(self.E)
        if o.get("edit_inputs"):
            o["edit_inputs"](self.inputs)
        self.table = inputs_table(self.inputs)
        crit = M.V.file_sha(CRITERIA) if hasattr(M.V, "file_sha") and CRITERIA.exists() else (CT24.file_sha24(CRITERIA) if CRITERIA.exists() else "not_fixed_yet")
        ident = CT.identity25(self.run_id, code_sha(), CT22.sha22({"table": self.table, "source_files": self.src["files"]}), crit, SRC_RUN)
        dlg = {DIALOGUE: {"methods": [DG.METHOD25], "persons": {p: {"materials": "公開発話だけ（本人役の資料は渡さない）"} for p in PERSONS}, "targets": list(DG.TARGETS25), "inputs": self.table, "source_files": self.src["files"]}}
        self.cond = CT.run_conditions25(common_conditions25(self.E, "real_llm" if mode == "real" else "mock"), dlg, ident)
        self.design = T22.design22(CT.UNIT25, self.run_id, self.cond, copy.deepcopy(CAPS), "A")
        if mode == "real":
            self.gate = CT.Gate25(self.design, approval, self.run_id, REAL_LEDGER, REAL_LEDGER, "real")
        else:
            led = self.dir / "ledgers" / "isolated_mock_ledger.jsonl"
            a = None if o.get("no_approval") else approval_record25(self.design, S22.seed_ledger(led), 3)
            for k, v in (o.get("approval_over") or {}).items():
                a[k] = dict(a[k], **v) if isinstance(v, dict) else v
            self.gate = CT.Gate25(self.design, a, self.run_id, led, REAL_LEDGER, "fake")
        self.control = CT.RunControl25(self.dir, self.cond, self.gate)
        self.plan = [(DIALOGUE, [DG.METHOD25])]
        self.pair = S24.SCENES[DIALOGUE.split("_")[0]]
        self.sources = {(DIALOGUE, DG.METHOD25): SR.as_public_log25(self.src)}

    def markers(self):
        sp, _ = S22.specs_figs()
        return PS.markers_for(self.pair, sp)

    def known(self):
        return {f"{r['call_id']}:{r['attempt']}" for r in rows(self.dir / "ledgers/journal.jsonl") if r.get("status") == "reserved"}

    def port(self):
        if self.mode == "real":
            return RP.RealPort24("real", self.run_id, check=lambda: self.gate.problems(self.known())[0])
        f = self.o.get("responder") or empty_out
        self.http = self.http_in or FakeHttp25({"I": f}, log=self.dir / "final_bodies" / "http_log.jsonl", faults=self.o.get("faults") or ())
        if self.o.get("port") == "loopback":
            self.loop = S24.Loopback(self.http, delay=self.o.get("delay", 3.0))
            return RP.RealPort24("loopback", self.run_id, endpoint=self.loop.url, timeout=self.o.get("timeout", 30))
        return RP.FakePort24(self.http)

    def transport(self):
        bad = SR.verify_source25(self.src, M.ROOT)                       # 由来の照合は、送信処理を作る前・何も書かない時点で行う
        if bad:
            raise SR.SourceMismatch25("; ".join(bad)[:300])
        if not self.o.get("skip_input_check"):                          # 模擬の対照だけが外せる（実の実行は opts を受け取らない）
            bad = {u: b for u, b in ((u, input_problems(u, x, self.E, self.src)) for u, x in self.inputs.items()) if b}
            if bad:
                raise SR.SourceMismatch25("input: " + json.dumps(bad, ensure_ascii=False)[:280])
        _, figs = S22.specs_figs()
        mk = self.markers()
        return T25.Transport25(CT24.Journal24(self.dir / "ledgers" / "journal.jsonl", self.run_id), {}, lambda s: None, {}, PERSONS, self.port(), control=self.control, gate=self.gate, research_figure_shas=[figs[g]["sha256"] for g in PS.GROUPS],
                               original_figure_shas=PS.original_figure_shas(), eval_markers=S24.Sim24.eval_marks() + ["EV" + "25-"], final_log=self.dir / "final_bodies" / "final_log.jsonl", prompts=None, budget_rule="A", run_id=self.run_id, max_attempts=2,
                               budget=dict(S24.BUDGET24, cap_usd=float(CAPS["approved_usd"])), max_billing_unknown=2, crash=self.o.get("crash"), model_cfg={"I": dict(MODEL_I)}, dialogue_ctx=lambda d: {"markers": mk, "figure_owner": {}},
                               body_sink=body_sink(self.dir), sources=self.sources)

    def downstream(self, uid, raw):
        if self.o.get("inject_downstream") == uid:
            raise KeyError("synthetic")
        rec = DS.run_downstream25(self.E, EN.KB.INT12, source_state(), {uid: raw}, origin="real_llm" if self.mode == "real" else "mock")
        x = next(q for q in rec["interpretation"] if q["utterance_id"] == uid)
        return {"ok": True, "n_events": x.get("n_events"), "n_rejected": x.get("n_rejected"), "added": len(x.get("added21") or []), "converted": len(x.get("converted23") or [])}

    def saved_scan(self, extra_files=()):
        mk = self.markers()
        _, figs = S22.specs_figs()
        return SS.scan_run25(self.dir, self.plan, lambda d: mk, PERSONS, S24.Sim24.eval_marks() + ["EV" + "25-"], [v["sha256"] for v in figs.values()] + list(PS.original_figure_shas()), self.run_id, extra_files, sources=self.sources)

    def precheck(self, uid):
        """1 件ごとの送信の直前: 入力の検査をもう一度と、承認した本文のハッシュとの照合。"""
        if self.o.get("skip_input_check"):
            return []
        fr = request_of(self.inputs[uid]["body"])
        return input_problems(uid, self.inputs[uid], self.E, self.src) + ([] if fr["final_sha"] == self.table[uid]["final_sha"] else ["final_sha_differs_from_design"])

    def run_dialogue(self, d, m, T):
        if self.o.get("late_edit"):
            self.o["late_edit"](self.inputs)
        st = DG.Diag25(self.dir, self.control, self.inputs, CT22.dialogue_condition22(self.cond, d), T, self.o.get("validate") or S22.R18.VALIDATORS18["I"], self.downstream,
                       {"impl": DG.DIAG25_VERSION, "condition": f"v25|{self.control.sha256[:16]}", "env_key": self.E["env_key"], "permission": self.E["permission"]}, d, precheck=self.precheck).run()
        sc = self.saved_scan()
        with open(self.dir / "saved_scan_history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"after": f"{d}|{m}", **sc}, ensure_ascii=False) + "\n")
        if not sc["ok"]:
            self.control.halt("boundary_stop", "saved_scan", dialogue=d, method=m)
        return st

    def run(self):
        try:
            return CP.run_campaign24(self.dir, self.control, self.plan, self.transport, self.run_dialogue)
        finally:
            if getattr(self, "loop", None):
                self.loop.close()

    def state(self):
        p = self.dir / "states" / f"{DIALOGUE}_{DG.METHOD25}_state.json"
        return V.load(p) if p.exists() else None


def table_hook25(run_dir, d, m):
    """方式 B の採点表を、対話・方式ごとの保存先に残す（候補の選択には影響しない）。同じ試行の再計算では同じ内容だけを許し、違えば止める。"""
    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        t = dict(S24.MT.table_row24(mode, r, cands, cx, PERSONS), dialogue=d, method=m)
        p = MT25.table_path25(Path(run_dir), d, m, cx["next_id"])
        old = load_table25(run_dir, d, m, cx["next_id"])
        if old is not None and json.loads(json.dumps(t)) != old:
            raise RuntimeError("採点表の保存先に、違う内容の表がある")
        p.parent.mkdir(parents=True, exist_ok=True)
        with lzma.open(p, "wt", encoding="utf-8", preset=1) as f:
            json.dump(t, f, ensure_ascii=False)
        return None
    return hook


def load_table25(run_dir, d, m, nid):
    p = MT25.table_path25(Path(run_dir), d, m, nid)
    if not p.exists():
        return None
    with lzma.open(p, "rt", encoding="utf-8") as f:
        t = json.load(f)
    bad = MT25.table_problems25(t, d, m, nid)
    if bad:
        raise RuntimeError(f"採点表の中の対話・方式・試行が保存先と違う: {bad}")
    return t


def persona_bodies25(run_dir, method="FH", dialogue=None):
    """本人役の送信本文（限定領域）から、示された案の ID・一覧・配置図のハッシュだけを読む。戻り値: {発話 ID: {...}}。"""
    out = {}
    for p in sorted((Path(run_dir) / "persona_and_evaluator_only/bodies").glob("*_P_*.json")):
        b = json.loads(p.read_text(encoding="utf-8"))
        if b["role"] != "P" or b["method"] not in ("shared", method) or (dialogue and b["dialogue"] != dialogue):
            continue
        c = b["request"]["messages"][1]["content"]
        pub = json.loads(c[0]["text"])["public"]
        figs = [x["image_url"]["url"] for x in c if x.get("type") == "image_url"]
        out[f"round{b['round']}-{b['person']}"] = {"current": pub.get("current_proposal_id"), "ids": [x["proposal_id"] for x in pub.get("proposals") or []], "latest_attempt": (pub.get("latest_attempt") or {}).get("proposal_id"), "image_sha": figs[1].split("sha256:")[1].split(" ")[0] if len(figs) > 1 else None}
    return out


class Sim25(S24.Sim24):
    """v24 の通しの送信処理・対話処理だけを v25 に替える（条件・承認の形は v24 の模擬のまま。実の実行には使わない）。"""

    def port(self):
        if self.http_in is None:
            self.http_in = FakeHttp25(S22.responders22(self.scripts, self.textmap, fh=self.fh_mock(), sayings=getattr(self, "sayings", None)), log=self.dir / "final_bodies" / "http_log.jsonl", faults=self.o.get("faults") or ())
        return super().port()

    def _swap(self, fn):
        a, b = S24.T24.Transport24, S24.RN24.Runner24
        S24.T24.Transport24, S24.RN24.Runner24 = T25.Transport25, RN25.Runner25
        try:
            return fn()
        finally:
            S24.T24.Transport24, S24.RN24.Runner24 = a, b

    def transport(self):
        T = self._swap(super().transport)
        if self.o.get("save_bodies"):
            T.body_sink = body_sink(self.dir)
        return T

    def run_dialogue(self, d, m, T):
        up = super().run_dialogue
        return self._swap(lambda: up(d, m, T))


def child_main(argv, build):
    """中断の対照: 別のプロセスで同じ組み立てを動かす。"""
    s = build(argv[0], json.loads(argv[1]))
    print(json.dumps({"halted": (s.run().get("halted") or {}).get("reason")}, ensure_ascii=False))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    assert os.environ.get("PLAZA_API_DISABLED")
    child_main(sys.argv[2:], lambda d, o: DiagSim25(d, opts=o))
