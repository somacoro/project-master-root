"""pw-dev-v22 の無送信の通しの共通部品: 偽の HTTP（最終の要求本文を復号して模擬の応答を返す）、実行条件の組み立て、対話の実行。研究 API を使わない。

偽の HTTP は、送信処理が作った最終の要求本文だけから応答を作る（内部の入力の辞書は受け取らない）。応答は Chat Completions の形（choices・usage・finish_reason）で返し、失敗（タイムアウト・5xx・429・4xx・空・JSON でない・打ち切り・使用量なし）を指定できる。
"""
import base64
import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v22 as M  # noqa: E402
import spatial_step2_pw_v21_env as EN  # noqa: E402  読むだけ（公開環境・画像・数量・支援処理の組み立て）
import spatial_step2_pw_v21_persona as PS  # noqa: E402  読むだけ（本人役の資料の写し・目印）
import spatial_step2_pw_v21_send as S21  # noqa: E402  読むだけ（保存済みの仕様・図、代用の支援処理）

sys.argv = _ARGV
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import send17 as S17  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w21 import persona21 as P21  # noqa: E402
from plaza_backend.consensus_w22 import campaign22 as CP  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT  # noqa: E402
from plaza_backend.consensus_w22 import fh22 as FH22  # noqa: E402
from plaza_backend.consensus_w22 import runner22 as RN22  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.llm_client import APIError  # noqa: E402

V, R18, R19, PERSONS = M.V, EN.R18, EN.R19, EN.PERSONS
BUDGET = dict(R19.BUDGET0)
REAL_LEDGER = M.ROOT / "python-backend/data/api_ledger.jsonl"
# 実施候補のモデル設定（未採用）。v19〜v21 の案は推論の設定（reasoning_effort）を指定していなかった。過去の実送信（段階 A・B、R1・R2、v17）は全て low なので、候補も low にそろえる。ほかは v19 の案と同じ
MODEL_CFG = {r: dict(v, reasoning_effort="low") for r, v in RN19.MODEL_CFG19.items()}
SCENES = {"N1x3": (1, 3), "N1x5": (1, 5)}
FAKE = T22.FAKE_RUN_PREFIX22


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def rows(p):
    p = Path(p)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


# ------------------------------------------------------------------------------------ 偽の HTTP
class FakeHttp22:
    """http_fn(url, headers, payload, timeout)。responders: {"P": fn(body, n), "I": 〃, "FH": 〃}（body は要求本文から復号した利用者側の JSON）。
    faults: [{"role", "match"（人物・巡など）, "n"（その役割の何回目の送信か）, "kind"}]。log: 受け取った要求のハッシュ・大きさだけを書く（本文・画像は残さない）。"""

    is_fake22 = True

    def __init__(self, responders, log=None, faults=()):
        self.resp, self.log, self.faults, self.n = responders, log, [dict(f, used=False) for f in faults], {}

    @staticmethod
    def role_of(payload):
        s = sha(payload["messages"][0]["content"])[:16]
        c = payload["messages"][1]["content"]
        if isinstance(c, list):
            return "P"
        d = json.loads(c)
        return "FH" if "operations" in d else ("I" if "available_items" in d else "?" + s)

    @staticmethod
    def decode(payload, role):
        c = payload["messages"][1]["content"]
        if role != "P":
            return json.loads(c)
        t = [p["text"] for p in c if p["type"] == "text"]
        d = json.loads(t[0])
        d["_images"] = [sha(base64.b64decode(p["image_url"]["url"].split("base64,", 1)[1])) for p in c if p["type"] == "image_url"]
        return d

    def __call__(self, url, headers, payload, timeout):
        assert not any("auth" in k.lower() for k in headers), "偽の HTTP に認証の欄を渡さない"
        role = self.role_of(payload)
        body = self.decode(payload, role)
        self.n[role] = self.n.get(role, 0) + 1
        if self.log:
            Path(self.log).parent.mkdir(parents=True, exist_ok=True)
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"role": role, "sha": RN19.sha19(payload), "bytes": len(json.dumps(payload, ensure_ascii=False).encode("utf-8")), "keys": sorted(payload), "images": body.get("_images"), "url": url}, ensure_ascii=False) + "\n")
        kind = None
        for f in self.faults:
            if not f["used"] and f["role"] == role and f.get("n") in (None, self.n[role]) and (f.get("text") is None or f["text"] in json.dumps(body, ensure_ascii=False)):
                f["used"], kind = not f.get("sticky"), f["kind"]
                break
        if kind == "timeout":
            raise TimeoutError("timed out（偽）")
        if kind == "connection":
            raise ConnectionError("connection reset（偽）")
        if kind in ("http_500", "http_429", "http_400"):
            raise APIError("http_error", f"HTTP {kind[5:]}（偽）", status=int(kind[5:]))
        out = self.resp[role](body, self.n[role])
        text = None if out is None else out["text"] if role != "P" and isinstance(out, dict) and "text" in out else out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        fin = "stop"
        if kind == "empty":
            text = ""
        elif kind == "not_json":
            text = "これは JSON ではない応答"
        elif kind == "length":
            text, fin = (text or "")[: max(1, len(text or "") // 2)], "length"
        elif isinstance(kind, dict) and "text" in kind:
            text = kind["text"]
        nb = len(json.dumps(payload["messages"], ensure_ascii=False).encode("utf-8")) if role != "P" else sum(len(p.get("text", "")) for p in payload["messages"][1]["content"]) * 3 + 1530
        usage = {"prompt_tokens": max(1, int(nb * 0.3)), "completion_tokens": max(1, len((text or "").encode("utf-8")) // 3), "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 0}, "fake": True}
        if kind == "bound_exceeded":
            usage["prompt_tokens"] = 10 ** 6
        res = {"id": f"fake-{role}-{self.n[role]}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": fin}], "usage": usage}
        if kind == "usage_missing":
            res.pop("usage")
        return res


def responders22(script, textmap, fh=None, sayings=None):
    """台本の本人役・模擬の I′・模擬の FH を、復号した要求本文から動かす。sayings: {(人物, 発話の番号): 文}（台本の文の差し替え。実行時に作る文）。"""
    pm, im, fm = R18.persona_mock18(script), R18.iprime_mock18(textmap), fh or R19.fh_mock19()

    def p(body, n):
        r = pm(body, 1)
        k = sum(1 for h in body["public"]["utterances"] if h["speaker"] == body["persona_id"])
        if sayings and (body["persona_id"], k) in sayings:
            r = dict(r, utterance=sayings[(body["persona_id"], k)])
        return r
    return {"P": p, "I": lambda body, n: im({"utterance": body["utterance"]}, 1), "FH": lambda body, n: fm(body, 1)}


# ------------------------------------------------------------------------------------ 実行条件・設計
def code_sha():
    pk = HERE.parent / "plaza_backend"
    return {**{f"consensus_w{n}": V._dir_sha(pk / f"consensus_w{n}") for n in (22, 21, 20, 19, 18)}, "env21": M.file_sha16(EN.__file__)}


def common_conditions(E, model_cfg=None, prompts=None, max_proposals=10, caps=None, budget_rule="A", support="real"):
    mc, pr = model_cfg or MODEL_CFG, prompts or {}
    s16 = lambda t: sha(t)[:16]  # noqa: E731
    return {"model_cfg": {r: dict(mc[r]) for r in ("P", "I", "FH")}, "system_sha": {"P": s16(pr.get("P") or P21.PERSONA_PROMPT21), "I": s16(pr.get("I") or IP16.SYSTEM_PROMPT16), "FH": s16(pr.get("FH") or FH22.CONTRACT22)},
            "versions": {"persona": P21.PERSONA21_VERSION, "iprime": IP16.IPRIME16_VERSION, "runner": RN22.RUNNER22_VERSION, "transport": T22.TRANSPORT22_VERSION, "fh": FH22.FH22_VERSION, "support": "stub" if support == "stub" else EN.SP21.SUPPORT21_VERSION},
            "environment": {"cs": E["cs"], "env_key": E["env_key"], "permission": E["permission"], "initial_state": sha(json.dumps(E["st0"], sort_keys=True, ensure_ascii=False)), "public_scene": sha(json.dumps(E["public_scene"], sort_keys=True, ensure_ascii=False))},
            "rules": {"max_proposals": max_proposals, "max_consecutive_no_layout": 2, "max_transport_attempts_per_call": 2, "termination": "最新の有効な同一案への全員の明示受容", "sequential": True},
            "budget": {"rule": budget_rule, "caps": caps, "price_in": BUDGET["price_in"], "price_out": BUDGET["price_out"], "image_tokens_bound": RN19.IMAGE_TOKENS19}, "code": code_sha()}


_SP = {}


def specs_figs():
    if not _SP:
        _SP.update(sp=S21.saved_specs(), figs=S21.saved_figs())
    return _SP["sp"], _SP["figs"]


def persona_materials(pair):
    sp, figs = specs_figs()
    private, owner = PS.privates(pair, sp, figs)
    return private, owner


def figure_store():
    _, figs = specs_figs()
    return {v["sha256"]: (M.ROOT / v["path"]).read_bytes() for v in figs.values()}


def seed_ledger(path):
    """隔離した模擬台帳（実台帳と同じ形式。承認の時点の行は人工の 3 行）。"""
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps({"run_id": f"synthetic-earlier-run-{i}", "attempt_id": f"synthetic:{i}", "status": "ok", "cost_usd": 0.01 * (i + 1), "cost_reserved_usd": 0.0, "ledger_kind": "isolated_mock_baseline"}, ensure_ascii=False) + "\n" for i in range(3)), encoding="utf-8")
    return path


def mock_approval(design, ledger, **over):
    st = S17.prefix_state(ledger, 3)
    c = design["caps"]
    return dict({"approved_usd": c["approved_usd"], "approved_by": "mock（無送信の確認用。実の承認ではない）", "approved_at": "mock", "quote": "mock", "run_id": design["run_id"], "unit": design["unit"], "design_sha256": design["design_sha256"], "ledger_at_approval_usd": st["usd"],
                 "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_billing_unknown": c["max_billing_unknown"], "budget_rule": design["budget_rule"], "mock": True}, **over)


class Sim22:
    """一つの実行の置き場（条件・設計・承認・台帳・送信処理・対話）。opts は試験用の変更（JSON にできるもの）。"""

    def __init__(self, run_dir, opts, scripts, textmap, make_support=None, edit=None):
        o = self.o = opts
        self.dir = Path(run_dir)
        self.E = EN.env21(o.get("cs", "CS2"))
        self.plan = [(d, ms) for d, ms in o["plan"]]                      # [[対話, [方式]]]。対話の名前は「場面_反復」
        self.pair = {d: SCENES[d.split("_")[0]] for d, _ in self.plan}
        self.scripts, self.textmap, self.make_support = scripts, textmap, make_support
        self.model_cfg = copy.deepcopy(MODEL_CFG)
        for r, ch in (o.get("model_over") or {}).items():
            self.model_cfg[r].update(ch)
        self.prompts = {k: v + o["prompt_suffix"][k] for k, v in (("P", P21.PERSONA_PROMPT21), ("I", IP16.SYSTEM_PROMPT16), ("FH", FH22.CONTRACT22)) if k in (o.get("prompt_suffix") or {})} or None
        self.mat = {}
        for d, _ in self.plan:
            priv, owner = persona_materials(self.pair[d])
            self.mat[d] = (priv, owner)
        if edit:
            edit(self)                                                    # 本人役の本文・人物と図の対応の変更（私的資料を含むので、コードの中で行う）
        self.caps = {"approved_usd": float(o.get("cap_usd", 30.0)), "max_attempts": int(o.get("max_attempts", 600)), "max_billing_unknown": 2, "max_transport_attempts_per_call": 2}
        dialogues = {d: {"methods": ms, "persons": {p: CT.persona_row22(g, self.mat[d][0][p]) for p, g in zip(PERSONS, self.pair[d])}} for d, ms in self.plan}
        self.cond = CT.run_conditions22(common_conditions(self.E, self.model_cfg, self.prompts, o.get("max_proposals", 10), self.caps, o.get("budget_rule", "A"), o.get("support", "stub")), dialogues)
        self.control = CT.RunControl22(self.dir, self.cond)
        self.run_id = o.get("run_id", FAKE + "v22")
        self.gate = None
        if o.get("gate", True):
            led = seed_ledger(self.dir / "ledgers" / "isolated_mock_ledger.jsonl") if not (o.get("halt_probe")) else self.dir / "ledgers" / "isolated_mock_ledger.jsonl"
            cond_d = copy.deepcopy(self.cond)
            if o.get("design_over"):                                      # 設計（承認された条件）と実際の本文の違いの対照
                for k, v in o["design_over"].items():
                    a, b = k.split(".")
                    cond_d[a][b] = v
            self.design = T22.design22(o.get("unit", "pilot"), o.get("design_run_id", self.run_id), cond_d, self.caps, o.get("budget_rule", "A"))
            ap = mock_approval(self.design, led, **(o.get("approval_over") or {})) if not o.get("no_approval") else None
            self.gate = T22.Gate22(self.design, ap, self.run_id, led, REAL_LEDGER)

    def transport(self):
        o = self.o
        store = figure_store()
        sp, figs = specs_figs()
        ctxs = {}
        for d, _ in self.plan:                                            # 目印と図の持ち主は対話ごと（1 班×3 班では 5 班の資料が『他の班』、1 班×5 班では本人の資料）
            ctxs[d] = {"markers": PS.markers_for(self.pair[d], sp), "figure_owner": self.mat[d][1]}
        self.http = FakeHttp22(responders22(self.scripts, self.textmap, fh=self.fh_mock(), sayings=getattr(self, "sayings", None)), log=self.dir / "final_bodies" / "http_log.jsonl", faults=o.get("faults") or ())
        return T22.Transport22(RL13.TempLedger(self.dir / "ledgers" / "journal.jsonl"), {}, store.get, {}, PERSONS, T22.ChatPort22(self.http), control=self.control, gate=self.gate, research_figure_shas=[figs[g]["sha256"] for g in PS.GROUPS],
                               original_figure_shas=PS.original_figure_shas(), eval_markers=self.eval_marks(), final_log=self.dir / "final_bodies" / "final_log.jsonl", prompts=self.prompts, budget_rule=o.get("budget_rule", "A"), run_id=self.run_id,
                               max_attempts=2, budget=dict(BUDGET, cap_usd=float(o.get("budget_cap_usd", self.caps["approved_usd"]))), max_billing_unknown=2, crash=o.get("crash"), model_cfg=self.model_cfg, dialogue_ctx=lambda d: ctxs[d])

    @staticmethod
    def eval_marks():
        return PS.eval_markers() + ["EV" + "21-m-", "EV" + "22-"] + [i for p in M.EVAL_PROT.glob("eval_reference_v22.json") for i in V.load(p)["marker_ids"]]

    def fh_mock(self):
        pl = self.o.get("fh_plan")
        return R19.fh_mock19({int(k): v for k, v in pl.items()} if pl else None)

    def run_dialogue(self, d, m, T):
        o = self.o
        sup = self.make_support(self, d, m) if self.make_support else S21.stub_support21(self.E)
        cfg = EN.make_cfg21(self.E, d, m, self.dir, None, {"P": None, "I": None, "FH": None}, self.mat[d][0], sup, max_proposals=o.get("max_proposals", 10), stop_at=o.get("stop_at") if o.get("stop_method", m) == m and o.get("stop_dialogue", d) == d else None,
                            condition=f"v22|{self.control.sha256[:16]}", scene_extra=getattr(self, "scene_extra", {}).get((d, m)), fh_fn=FH22.make_fh22(self.E["sc"]), validators=dict(R18.VALIDATORS18, FH=FH22.validator22))
        cfg["run_condition22"] = CT.dialogue_condition22(self.cond, d)
        cfg["meta_base"] = dict(cfg["meta_base"], impl=RN22.RUNNER22_VERSION + "+" + cfg["meta_base"]["impl"])
        return RN22.Runner22(cfg, T).run()

    def run(self):
        return CP.run_campaign22(self.dir, self.control, self.plan, self.transport, self.run_dialogue)


def child_run(script, run_dir, opts):
    """中断の対照などを別のプロセスで動かす（script は __main__ に child の入口を持つ分析スクリプト）。"""
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable, str(script), "child", str(run_dir), json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-600:] or None
    return p.returncode, err


def summarize(run_dir):
    """実行の置き場の記録の要約（件数・対応だけ）。"""
    d = Path(run_dir)
    j, g, h, fin, rp = rows(d / "ledgers/journal.jsonl"), rows(d / "ledgers/isolated_mock_ledger.jsonl"), rows(d / "final_bodies/http_log.jsonl"), rows(d / "final_bodies/final_log.jsonl"), rows(d / "ledgers/responses.jsonl")
    att = {}
    for r in j:
        if (r.get("attempt") or 0) >= 1 and r.get("status") in ("reserved", "send_begin", "settled", "billing_unknown", "released_not_sent", "ok", "no_output", "invalid_output"):
            att.setdefault(f"{r['call_id']}:{r['attempt']}", {})[r["status"]] = r
    att = {k: v for k, v in att.items() if "reserved" in v}
    sent = {k: v for k, v in att.items() if "send_begin" in v}
    run_rows = [r for r in g if not str(r.get("run_id", "")).startswith("synthetic")]
    st = {}
    for r in j:
        st[r.get("status")] = st.get(r.get("status"), 0) + 1
    res = V.load(d / "campaign_result.json") if (d / "campaign_result.json").exists() else {}
    return {"by_status": st, "n_attempts": len(att), "n_sent": len(sent), "n_http": len(h), "n_responses_saved": len(rp), "n_ledger_rows": len(run_rows), "ledger_duplicates": len(run_rows) - len({r["attempt_id"] for r in run_rows}),
            "ledger_matches_closed": sorted(r["attempt_id"] for r in run_rows) == sorted(k for k, v in att.items() if "settled" in v or "billing_unknown" in v),
            "http_matches_reserved": sorted(r["sha"] for r in h) == sorted(v["reserved"]["final_sha"] for v in sent.values()), "all_scans_ok": all(r["scan"]["ok"] for r in fin), "n_final": len(fin),
            "spent_usd": round(sum(float(r.get("settled_usd") or 0) + float(r.get("held_usd") or 0) for r in j), 8), "ledger_usd": round(sum(r["cost_usd"] + r["cost_reserved_usd"] for r in run_rows), 8),
            "by_role_sent": {ro: sum(1 for v in sent.values() if v["reserved"]["role"] == ro) for ro in ("P", "I", "FH")}, "halted": (res.get("halted") or {}).get("reason"), "not_started": res.get("not_started"), "dialogues": res.get("dialogues"), "recover": res.get("recover")}


def state_of(run_dir, d, m):
    p = Path(run_dir) / "states" / f"{d}_{m}_state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
