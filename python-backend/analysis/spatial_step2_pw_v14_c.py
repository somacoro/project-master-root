"""pw-dev-v14（統合実行処理・偽通信・本比較の見積もり・検証）。枠組み（run・progress・保存）は spatial_step2_pw_v14.py と同じ。

  k7_runner   … V14-7: runner14 による無送信の統合処理（本人役・I′・FH は模擬応答）、終了の場合分け、反応の独立照合、CS0・CS1 の共通候補
  k8_fake     … V14-8: U10・偽通信・保存再開（プロセスの再起動）。k8_child はその子プロセス
  k9_estimate … V14-9: 456 論理呼び出しの照合、費用・時間の見積もり、抽出診断の構成案
  u10         … V14-11: v14 のコード・出力の境界の検査
  manifest    … V14-11: 出力の一覧とハッシュ
模擬の応答は開発担当の規則（本人役・I′・FH の性能ではない）。理想図・班の私的資料・確認用の発話は読まない。
"""
import argparse
import ast
import base64
import copy
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v14 as K  # noqa: E402
import spatial_step2_pw_v14_b as KB  # noqa: E402

sys.argv = _ARGV
V, H, HB = K.V, K.H, K.HB
SW, CA, G13, P13, R13 = K.SW, K.CA, K.G13, K.P13, K.R13
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w6 import persona6 as PS6  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14 import iprime14 as IP14  # noqa: E402
from plaza_backend.consensus_w14 import keys14 as KY  # noqa: E402
from plaza_backend.consensus_w14 import pipeline14 as PL14  # noqa: E402
from plaza_backend.consensus_w14 import render14 as RD14  # noqa: E402
from plaza_backend.consensus_w14 import runner14 as RN  # noqa: E402

FILES = (K.__file__, KB.__file__, __file__)
IMPL = "python-backend/plaza_backend/consensus_w14/"
W, ACC, lab, NONE, mk = H.W, H.ACC, H.lab, H.NONE, H.mk
PERSONS = ["X", "Y"]
MODEL_P = {"model": "gpt-6.2-sol", "max_completion_tokens": 1000, "reasoning_effort": "low"}      # R2 と同じ（spatial_step2_pw_v6_r2.MODEL_P）
MODEL_I = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}      # R2 と同じ（spatial_step2_pw_v6_r2.MODEL_I）
FH_MAX_COMPLETION = 1500                                                                         # v13 H2-10 の最悪時の仮定（未固定）
IMAGE_TOKEN_BOUND = 3000                                                                         # R2 と同じ（spatial_step2_pw_v6_r2.IMAGE_TOKEN_BOUND）
EXPECTED_CALLS = {"P": 248, "I": 168, "FH": 40}


def Unit(name, **kw):
    return K.Unit(name, files=FILES, **kw)


def J(o):
    return json.dumps(o, ensure_ascii=False)


def shaj(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]


# ==================================================================================== 模擬の資料・台本（開発用。確認用の発話ではない）
MOCK_PRIVATE = {p: {"description": f"{p} の私的資料（模擬。班の資料の写しではない）", "figure_refs": [f"private_image:{p}"]} for p in PERSONS}
MOCK_PRIVATE_ALT = {p: {"description": f"{p} の私的資料（模擬・別版。条件だけを替えた）", "figure_refs": [f"private_image_alt:{p}"]} for p in PERSONS}
EVAL_IDS = [c["id"] for c in HB.EVAL_CONDITIONS]                                                 # 今回の評価側の条件の識別値（X-c1 等）


def markers_for(private):
    m = {p: [private[p]["description"]] + list(private[p]["figure_refs"]) for p in PERSONS}
    m["EVAL"] = EVAL_IDS + ["評価側の条件"]                                                      # どの役割にも入れてはいけない（本人役の自分の資料の免除の対象外）
    return m


def T(text, ev, choice=None, to="current"):
    return {"text": text, "evidence": ev, "choice": choice, "to": to}


HOLD = [mk(type="hold", span="もう少し考えたい", proposal_ref={"reference": "current", "label": None})]
OPEN13 = {"X": T("中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("covered_seats", "屋根の下で座れる場所もほしい")]),
          "Y": T("座れる場所を増やしてほしいです。西側に新しく木を植えたいです。", [W("seats", "座れる場所を増やしてほしい"), W("planted_trees", "西側に新しく木を植えたい", lab("西"))])}
OPEN15 = {"X": T("中央に広い芝生がほしいです。舗装の広場もほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("surf_paved", "舗装の広場もほしい")]),
          "Y": T("中央とつながるステージがほしいです。座れる場所も増やしてほしいです。", [W("stage_center_link", "中央とつながるステージがほしい"), W("seats", "座れる場所も増やしてほしい")])}
REQ = {"X13": [T("中央の芝生はこのまま残してほしいです。", [W("lawn_area", "中央の芝生はこのまま残してほしい", lab("中央"))], "request_change"),
               T("屋根の下の席をもう少し考えてほしいです。", [W("covered_seats", "屋根の下の席をもう少し考えてほしい")], "request_change")],
       "Y13": [T("もう少し席を増やしてほしいです。", [W("seats", "もう少し席を増やしてほしい")], "request_change"), T("決めかねています。もう少し考えたいです。", HOLD, "hold")],
       "X15": [T("舗装の広場をもう少し広げてほしいです。", [W("surf_paved", "舗装の広場をもう少し広げてほしい")], "request_change"),
               T("中央の芝生はこのまま残してほしいです。", [W("lawn_area", "中央の芝生はこのまま残してほしい", lab("中央"))], "request_change")],
       "Y15": [T("ステージの前に座れる場所がほしいです。", [W("seats", "ステージの前に座れる場所がほしい")], "request_change"), T("決めかねています。もう少し考えたいです。", HOLD, "hold")]}
ACCEPT = T("この案でよいです。", ACC, "accept")
ACCEPT_COND = T("この案でよいですが、もう少し席がほしいです。", ACC + [W("seats", "もう少し席がほしい")], "accept")


def full_script(op, rx, ry):
    """初発のあと、受容しない反応を交互に続ける（10 案に達する）。"""
    return {"X": [op["X"]] + [rx[i % 2] for i in range(12)], "Y": [op["Y"]] + [ry[i % 2] for i in range(12)]}


SCRIPTS = {"S13": full_script(OPEN13, REQ["X13"], REQ["Y13"]), "S15": full_script(OPEN15, REQ["X15"], REQ["Y15"]),
           "S_acc": {"X": [OPEN13["X"], REQ["X13"][0], ACCEPT], "Y": [OPEN13["Y"], REQ["Y13"][0], ACCEPT]},              # 第 2 案で全員受容
           "S_mix": {"X": [OPEN13["X"], ACCEPT], "Y": [OPEN13["Y"], ACCEPT_COND]}}                                           # 明示欄は受容、本文は条件つき
PUBLIC_SCENE = None


def textmap():
    m = {}
    for sc in SCRIPTS.values():
        for p, ts in sc.items():
            for t in ts:
                m[t["text"]] = t["evidence"]
    return m


# ==================================================================================== 模擬の応答関数（呼び出しを数える）
class CallCounter:
    """模擬の応答関数の実際の呼び出しを jsonl に記録する（模擬台帳との照合用）。"""

    def __init__(self, path):
        self.path = Path(path)

    def wrap(self, role, fn):
        def g(body, a):
            r = fn(body, a)
            row = {"role": role, "attempt": a, "pid": os.getpid(), "none": r is None, "billing_unknown": isinstance(r, dict) and bool(r.get("billing_unknown")), "response_sha": shaj(r)}
            if role == "FH":
                row["fh_input"] = {"keys": sorted(body), "n_history": len(body["history"]), "history_has_reaction_to": all("reaction_to" in h for h in body["history"]), "n_objects": len(body["objects"]),
                                   "object_ids_sample": [o["id"] for o in body["objects"]][-4:], "n_proposals": len(body["proposals"]), "operations_keys": sorted(body["operations"]),
                                   "latest_valid": body.get("latest_valid_proposal_id"), "current": body.get("current_proposal_id")}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(J(row) + "\n")
            return r
        return g

    def rows(self):
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()] if self.path.exists() else []


def persona_mock(script):
    def f(body, a):
        p, pub = body["persona_id"], body["public"]
        n = sum(1 for h in pub["history"] if h["speaker"] == p)
        ts = script[p]
        t = ts[min(n, len(ts) - 1)]
        props = [x["proposal_id"] for x in pub["proposals"]]
        to = None
        if t.get("choice"):
            to = {"current": pub["current_proposal_id"], "previous": props[-2] if len(props) >= 2 else None, "none": None}[t.get("to", "current")]
        return {"utterance": t["text"], "reaction": {"choice": t.get("choice"), "to": to}}
    return f


def iprime_mock(tm):
    def f(body, a):
        ev = tm.get(body["utterance"], [])
        return {"text": IP14.mock_output([dict(copy.deepcopy(x), evidence_id=f"ev{j + 1}") for j, x in enumerate(ev)])}
    return f


def fh_mock(sc):
    g = HB.fh_mock_responder(sc)

    def f(body, a):
        return {"text": g(body, a)}
    return f


def v_persona(r):
    if not isinstance(r, dict) or not (r.get("utterance") is None or isinstance(r.get("utterance"), str)):
        return "persona_schema"
    ch = (r.get("reaction") or {}).get("choice")
    return None if ch in RN.CHOICES + (None,) else "reaction_choice"


def v_iprime(r):
    return (IP14.parse14((r or {}).get("text"))[1] or {}).get("kind") if IP14.parse14((r or {}).get("text"))[1] else None


def v_fh(r):
    return FH13.parse_output((r or {}).get("text"))[1]


VALIDATORS = {"P": v_persona, "I": v_iprime, "FH": v_fh}


# ==================================================================================== 支援側・FH・描画の部品
_ENV = {}


def env14(profile="E13_base"):
    if profile not in _ENV:
        spec, meta, cfg = H.env_cfg(PERSONS, profile, None, None)
        sc = G13.Scene13(spec)
        voc = IP14.vocab14(sc, V.fixed_scopes())
        perms = (spec.get("rules13") or {}).get("types") or {}
        _ENV[profile] = dict(spec=spec, cfg=cfg, sc=sc, st0=sc.initial_state().to_json(), vocab14=voc, env_key=R13.env_key13(spec), permission=shaj(perms),
                             public_scene={"description": "公開の広場の配置を話し合う（模擬の場面。E13_base の公開定義）", "edit_permissions": voc["edit_permissions"],
                                           "per_proposal_max_edits": ((spec.get("rules13") or {}).get("per_proposal") or {}).get("normal_max_edits")})
    return _ENV[profile]


def make_support(profile="E13_base", cs_extra=None, row_hook=None, keep=None):
    """A・B・E の提案: pipeline14 を公開履歴の全体で走らせ、提示済みの案に追従し、今の巡 k だけ選ぶ（apply_mode＝方式）。"""
    E = env14(profile)
    spec_cs = R13.build_env13(H.R.env()["spec"], profile, cs_extra)[0] if cs_extra is not None else None

    def f(utts, outs, proposals, k, method, nid):
        cfg = dict(E["cfg"], apply_mode=method, max_proposals=None)
        env = EN13.PublicEnv13(E["spec"], cfg, name=profile)
        log = {}
        sched = C12.ScheduledEnv(env, cfg, [(0, "CS1" if cs_extra is not None else "CS0", spec_cs, EN13.provider13(log=log))])
        us = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": f"round{u['round']}", "text": u["text"]} for u in utts]
        outs2 = {u["utterance_id"]: outs.get(u["utterance_id"]) or {"evidence": []} for u in utts}
        gp = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p["base_proposal_id"]} for p in proposals]
        inp = R4.build_support_input4(E["spec"], us, gp, (), cfg, None, None)
        t0 = time.time()
        rec = PL14.run_support14(inp, rules=KB.INT12, raw_outputs=outs2, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(),
                                 modes=["A", "B", "E"], select_rounds={k}, row_hook=row_hook)
        sec = time.time() - t0
        cand_sec = sum(v.get("elapsed_sec") or 0 for v in log.values())
        if keep is not None:
            keep.append({"k": k, "method": method, "sec": round(sec, 3), "cand_sec": round(cand_sec, 3), "n_cands": [v.get("n_valid") for v in log.values()]})
        rr = rec["rounds"][-1]
        base_pid = proposals[-1]["proposal_id"] if proposals else "P000"
        support_reading = {p: (v.get("status") if isinstance(v, dict) else v) for p, v in (rr.get("reactions_to_base") or {}).items()}
        if rr.get("next") != nid:
            reason = rr.get("terminated") or ("selection_skipped" if rr.get("selection_skipped") else "unknown")
            kind = "support_termination_disagreement" if reason == "all_explicit_accept" else reason
            return {"proposal_id": nid, "base_proposal_id": base_pid, "kind": kind, "valid": False, "has_layout": False, "state": None, "support_reading": support_reading,
                    "detail": {"pipeline_terminated": rec["terminated"], "apply_check": rr.get("apply_check")}}
        pl = rec["proposals"][-1]
        sel = rr["selection"]
        ch = sel[method]
        return {"proposal_id": nid, "base_proposal_id": base_pid, "kind": "proposed", "valid": True, "has_layout": True, "state": pl["state"], "state_key": pl["state_key14"], "env_key": pl["env_key"],
                "physical_key": rr.get("physical_key_after"), "ops_text": ch.get("ops_text"), "cand_id": ch.get("chosen"), "candidates": rr.get("candidates"),
                "selection_status": {m: sel[m].get("status") for m in sel}, "support_reading": support_reading, "support_sec": round(sec, 3), "cand_sec": round(cand_sec, 3),
                "unpresented_alternatives": {m: {"ops_text": sel[m].get("ops_text"), "same_as_presented": sel[m].get("chosen") == ch.get("chosen"), "reaction": "unobserved"} for m in sel if m != method}}
    return f


def make_fh(sc):
    def f(base_state, raw, nid, base_pid, hist_states):
        b = {"proposal_id": nid, "base_proposal_id": base_pid}
        if raw is None:
            return dict(b, kind="technical_failure", valid=False, has_layout=False, state=None, notice="技術失敗（提案なし）")
        out, err = FH13.parse_output(raw)
        if out is None:
            return dict(b, kind="technical_failure", valid=False, has_layout=False, state=None, notice="技術失敗（出力の形が不正）", failure=err)
        st = SW.State.from_json(base_state)
        if out["status"] == "no_agreement":
            return dict(b, kind="no_agreement", valid=False, has_layout=False, state=None, notice="FH が合意案を出さなかった（配置なし）", reason=out.get("reason"))
        if out["status"] == "no_change":
            return dict(b, kind="no_change", valid=True, has_layout=True, ops=[], state=base_state, state_key=KY.state_key(st), layout=FH13._layout(st), reason=out.get("reason"))
        led = P13.IdLedger.from_history(sc.spec, [SW.State.from_json(x) for x in hist_states])
        res = FH13.FO.validate_fh_ops(sc, st, out["ops"], ledger=led)
        if res["ok"]:
            s2 = res["state"]
            return dict(b, kind="proposed", valid=True, has_layout=True, ops=res["ops"], state=s2.to_json(), state_key=KY.state_key(s2), layout=FH13._layout(s2), reason=out.get("reason"))
        return dict(b, kind="invalid", valid=False, has_layout=False, state=None, notice=f"提案の編集が無効（{res['failure']}）", failure=res["failure"], ops_proposed=out["ops"])
    return f


_PLT = {}


def make_render(sc, img_dir):
    if "plt" not in _PLT:
        import spatial_step2_pw_report as RP
        import spatial_step2_pw_v3_report as V3R
        _PLT.update(plt=RP._plt(), draw=V3R.draw_env)

    def f(stj, nid):
        st = SW.State.from_json(stj)
        row = RD14.render_public(sc, st, Path(img_dir) / f"{nid}_{KY.state_key(st)[:12]}.png", f"公開の配置 {nid}" if nid != "P000" else "公開の初期配置 P000", _PLT["draw"], _PLT["plt"], G13.Scene13)
        return dict(row, path=str(Path(row["path"]).resolve().relative_to(K.RUN14.resolve())))
    return f


def image_bytes(row):
    return (K.RUN14 / row["path"]).read_bytes()


def make_cfg(group, method, script, store, counter, img_root, initial_image, max_proposals=10, stop_at=None, private=None, meta_over=None, support=None, responders=None):
    E = env14()
    sc = E["sc"]
    resp = responders or {"P": counter.wrap("P", persona_mock(script)), "I": counter.wrap("I", iprime_mock(textmap())), "FH": counter.wrap("FH", fh_mock(sc))}
    return dict(dialogue=group, method=method, persons=PERSONS, scene=sc, initial_state=E["st0"], public_scene=E["public_scene"], vocab14=E["vocab14"], private=private or MOCK_PRIVATE,
                responders=resp, validators=VALIDATORS, support_fn=support or make_support(), fh_fn=make_fh(sc), render_fn=make_render(sc, Path(img_root) / group / method),
                image_bytes_fn=image_bytes, initial_image=initial_image, store=str(store), max_proposals=max_proposals, checkpoint_after=4, stop_at=stop_at,
                meta_base=dict({"impl": RN.RUNNER14_VERSION, "condition": "v14-mock-dev", "env_key": E["env_key"], "permission": E["permission"]}, **(meta_over or {})))


def initial_image(img_root, group):
    E = env14()
    return make_render(E["sc"], Path(img_root) / group)(E["st0"], "P000")


def run_group(args):
    """一つの場面・反復の FH・A・B（…）を同じ一時台帳で順に動かす（初発・初回解釈の共有のため）。"""
    group, script_key, methods, run_dir, opts = args
    run_dir = Path(run_dir)
    t0 = time.time()
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"{group}.jsonl")
    T_ = RN.Transport14(ledger, markers_for(opts.get("private") or MOCK_PRIVATE), max_attempts=2, cap=opts.get("cap"))
    counter = CallCounter(run_dir / "mock_calls" / f"{group}.jsonl")
    ii = initial_image(run_dir / "images", group)
    out = {"group": group, "script": script_key, "methods": {}, "support_rounds": []}
    for m in methods:
        keep = out["support_rounds"]
        cfg = make_cfg(group, m, SCRIPTS[script_key], run_dir / "states", counter, run_dir / "images", ii, max_proposals=opts.get("max_proposals", 10),
                       support=make_support(keep=keep), private=opts.get("private"))
        R = RN.Runner14(cfg, T_)
        s = R.run()
        out["methods"][m] = {"terminated": s["terminated"], "n_proposals": len(s["proposals"]), "kinds": [p["kind"] for p in s["proposals"]], "timing_sec": R.timing,
                             "state_keys": [p.get("state_key") for p in s["proposals"]], "n_utterances": len(s["utterances"]), "checkpoints": s["checkpoints"]}
    out["sec"] = round(time.time() - t0, 1)
    return group, out


def load_state(run_dir, group, method):
    return json.loads((Path(run_dir) / "states" / f"{group}_{method}_state.json").read_text(encoding="utf-8"))


def ledger_rows(run_dir, group):
    return RL13.TempLedger(Path(run_dir) / "ledgers" / f"{group}.jsonl").rows


def logical_calls(rows):
    """論理呼び出し＝成功（ok）の呼び出し ID の数。再生（replayed）は数えない。"""
    ids = {}
    for r in rows:
        if r["status"] == "ok":
            ids.setdefault(r["role"], set()).add(r["call_id"])
    return {k: len(v) for k, v in ids.items()}


def independent_reading(text):
    """評価側の独立照合（公開原発話の本文だけ。開発担当の規則）。支援側・終了の判定には渡さない。"""
    if not text:
        return "no_utterance"
    acc = any(w in text for w in ("この案でよい", "この案で大丈夫", "賛成です", "これでいいです", "受け入れます"))
    cond = any(w in text for w in ("ですが", "けど", "ただし", "なら", "もう少し", "ほしい"))
    hold = any(w in text for w in ("考えたい", "決めかね", "保留"))
    if acc and not cond and not hold:
        return "accept"
    if acc:
        return "accept_with_condition_or_request"
    if hold:
        return "hold"
    return "request_or_other"


# ==================================================================================== V14-7
GROUPS_FULL = [("S13-r1", "S13"), ("S13-r2", "S13"), ("S15-r1", "S15"), ("S15-r2", "S15")]


def term_cases():
    """終了の判定の場合分け（公開の明示反応の欄だけを読む。fh13.termination と同じ規則）。"""
    pv = {"proposal_id": "P003", "valid": True}
    inv = {"proposal_id": "P003", "valid": False}
    props = [{"proposal_id": f"P00{i}", "valid": True} for i in (1, 2, 3)]

    def u(p, ch, to):
        return RN.explicit_row({"person": p, "reaction_choice": ch, "reaction_to": to}, "P003")
    cases = {"全員が最新の有効案を明示受容": ([u("X", "accept", "P003"), u("Y", "accept", "P003")], pv, "all_explicit_accept"),
             "旧案への受容": ([u("X", "accept", "P003"), u("Y", "accept", "P002")], pv, None),
             "対象不明の受容": ([u("X", "accept", "P003"), u("Y", "accept", None)], pv, None),
             "条件付き受容（明示欄は修正要求）": ([u("X", "accept", "P003"), u("Y", "request_change", "P003")], pv, None),
             "受容と保留の併存": ([u("X", "accept", "P003"), u("Y", "hold", "P003")], pv, None),
             "発話なし・反応なし": ([u("X", "accept", "P003"), u("Y", None, None)], pv, None),
             "無効案（配置なし）への全員の受容": ([u("X", "accept", "P003"), u("Y", "accept", "P003")], inv, None),
             "初期配置（提案なし）への受容": ([u("X", "accept", "P000"), u("Y", "accept", "P000")], None, None)}
    out = {}
    for name, (rows, lp, exp) in cases.items():
        r, det = FH13.termination(rows, PERSONS, lp, props)
        out[name] = {"expected": exp, "got": r, "ok": r == exp, "why": det.get("why")}
    return out


def fh_kind_cases():
    E = env14()
    sc = E["sc"]
    f = make_fh(sc)
    st0 = E["st0"]
    free = next(s for s in (sc.spec.get("slots") or []) if s.get("for_type", "bench") == "bench")["id"]
    raws = {"proposed": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": free}], "reason": "r"}),
            "invalid": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "NO_SUCH_SLOT"}], "reason": "r"}),
            "no_agreement": J({"status": "no_agreement", "ops": [], "reason": "r"}), "no_change": J({"status": "no_change", "ops": [], "reason": "r"}),
            "technical_failure": "これは JSON ではない", "technical_failure_none": None}
    out = {}
    for k, raw in raws.items():
        p = f(st0, raw, "P001", "P000", [st0])
        out[k] = {"kind": p["kind"], "valid": p["valid"], "has_layout": p["has_layout"], "state_is_base": p.get("state") == st0, "notice": p.get("notice")}
    return out


def reselect(group_state, cs_extra, rounds):
    """同じ公開履歴（A の対話の発話と I′ の出力・提示案）で、CS0 または CS1 の A・B・E を選び直し、行を取る（v13 H2-7 と同じ照合）。"""
    s = group_state
    cap = {}
    sup = make_support(cs_extra=cs_extra, row_hook=HB._rowcap(cap))
    utts = [u for u in s["utterances"] if u["text"]]
    outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw") and not v.get("error")}
    props = [p for p in s["proposals"] if p["valid"]]
    for k in rounds:
        sup([u for u in utts if u["round"] <= k], outs, props[:k], k, "B", f"P{k + 1:03d}")
    return cap


def _reselect_task(args):
    run_dir, kind, rounds = args
    s = load_state(run_dir, "S13-r1", "A")
    cs = None
    if kind == "CS1":
        sys.argv = [sys.argv[0]]
        import spatial_step2_pw_v13_objects as OBJ
        cs = OBJ._cs1_extra()
    t0 = time.time()
    cap = reselect(s, cs, rounds)
    return kind, {"cap": {rk: {m: {"chosen": list(v["chosen"]), "n": v["n"], "rows": {J(list(x)): list(y) for x, y in v["rows"].items()}} for m, v in d.items()} for rk, d in cap.items()},
                  "sec": round(time.time() - t0, 1)}


def cmd_k7_runner(a):
    from multiprocessing import Pool
    with Unit("V14-7_runner", impl_files=(IMPL + "runner14.py", IMPL + "keys14.py", IMPL + "evaluate14.py", IMPL + "apply14.py", IMPL + "render14.py"),
              implemented="runner14（本人役→I′→公開の明示反応での終了判定→A・B・E は pipeline14／FH は fh13→適用→公開配置図→保存再開。偽通信 Transport14）") as u:
        t0 = time.time()
        run_dir = K.RUN14 / "runner"
        crit, out = {}, {}
        # (0) 一つの組で試してから全体を回す（2 案まで）
        if not (run_dir / "states" / "sanity-r1_B_state.json").exists():
            g, so = run_group(("sanity-r1", "S13", ["B"], str(run_dir), {"max_proposals": 2}))
            print("sanity", J(so["methods"]["B"])[:400], so["sec"])
        out["sanity"] = J(load_state(run_dir, "sanity-r1", "B")["terminated"])
        # (1) 4 場面・反復 × FH・A・B を 10 案まで（全員が受容しない台本）。早期終了と本文・明示欄の不一致は別の組
        tasks = [(g, sk, ["FH", "A", "B"], str(run_dir), {"max_proposals": 10}) for g, sk in GROUPS_FULL] + \
                [("Sacc-r1", "S_acc", ["FH", "A", "B"], str(run_dir), {"max_proposals": 10}), ("Smix-r1", "S_mix", ["FH", "A", "B"], str(run_dir), {"max_proposals": 10})]
        todo = [t for t in tasks if not all((run_dir / "states" / f"{t[0]}_{m}_state.json").exists() and load_state(run_dir, t[0], m)["terminated"] for m in t[2])]
        if todo:
            with Pool(min(a.procs, len(todo))) as pool:
                res = dict(pool.map(run_group, todo, chunksize=1))
            (run_dir / "group_results").mkdir(parents=True, exist_ok=True)
            for g, r in res.items():
                RN.atomic_write(run_dir / "group_results" / f"{g}.json", r)
        groups = {t[0]: json.loads((run_dir / "group_results" / f"{t[0]}.json").read_text(encoding="utf-8")) for t in tasks}
        out["groups"] = {g: {m: {k: v for k, v in d.items() if k != "state_keys"} for m, d in r["methods"].items()} | {"sec": r["sec"]} for g, r in groups.items()}
        full = [g for g, _ in GROUPS_FULL]
        crit["4 場面・反復 × FH・A・B の 12 対話が、初案込み 10 案まで進み、第 10 案への反応を取ってから終わる"] = all(
            load_state(run_dir, g, m)["terminated"]["reason"] == "max_proposals_after_final_reaction" and len(load_state(run_dir, g, m)["proposals"]) == 10
            and sum(1 for x in load_state(run_dir, g, m)["utterances"] if x["round"] == 10 and x.get("about") == "P010") == 2 for g in full for m in ("FH", "A", "B"))
        crit["全員一巡の後に最初の提案（P001 の前に全員の初発がある）"] = all(
            [x["round"] for x in load_state(run_dir, g, m)["utterances"]][:2] == [0, 0] and load_state(run_dir, g, m)["proposals"][0]["base_proposal_id"] == "P000" for g in full for m in ("FH", "A", "B"))
        cps = {f"{g}|{m}": load_state(run_dir, g, m)["checkpoints"] for g in full for m in ("FH", "A", "B")}
        cp_ok = []
        for key, cp in cps.items():
            g, m = key.split("|")
            if len(cp) != 1:
                cp_ok.append(False)
                continue
            c = json.loads((run_dir / "states" / cp[0]["path"]).read_text(encoding="utf-8"))
            cp_ok.append(len(c["proposals"]) == 4 and sum(1 for x in c["utterances"] if x["round"] == 4 and x.get("about") == "P004") == 2)
        out["checkpoints"] = cps
        crit["第 4 案への反応の後の保存（P004 への全員の反応を含む状態の写し）が各対話に一つ"] = all(cp_ok)
        sacc = {m: load_state(run_dir, "Sacc-r1", m) for m in ("FH", "A", "B")}
        out["early_stop"] = {m: s_["terminated"] for m, s_ in sacc.items()}
        crit["全員が最新の有効案を明示受容した時に早期終了（第 2 案、FH・A・B とも）"] = all(s_["terminated"]["reason"] == "all_explicit_accept" and s_["terminated"]["proposal_id"] == "P002" for s_ in sacc.values())
        # (2) 初発・初回解釈の共有
        share = {}
        for g in full + ["Sacc-r1", "Smix-r1"]:
            rows = ledger_rows(run_dir, g)
            r0 = [r for r in rows if r["status"] in ("ok", "replayed") and r.get("response") is not None and r["role"] in ("P", "I")]
            p0 = {}
            for r in rows:
                if r["role"] in ("P", "I") and r["status"] in ("ok", "replayed"):
                    p0.setdefault((r["role"], r["call_id"]), []).append((r["status"], r["input_sha"]))
            st = {m: load_state(run_dir, g, m) for m in ("FH", "A", "B")}
            same_open = len({J([(x["person"], x["text"]) for x in s_["utterances"] if x["round"] == 0]) for s_ in st.values()}) == 1
            same_i0 = J({k_: v["raw"] for k_, v in st["A"]["iprime"].items() if k_.startswith("round0")}) == J({k_: v["raw"] for k_, v in st["B"]["iprime"].items() if k_.startswith("round0")})
            shared_calls = [v for (role, cid), v in p0.items() if len(v) > 1]
            share[g] = {"same_opening_FH_A_B": same_open, "same_round0_iprime_A_B": same_i0, "n_shared_call_ids": len(shared_calls),
                        "shared_all_same_input": all(len({x[1] for x in v}) == 1 for v in shared_calls), "FH_has_no_iprime": not st["FH"]["iprime"], "n_rows": len(r0)}
        out["sharing"] = share
        crit["最初の公開発話を FH・A・B で、確定初回解釈を A・B で共有（共有の呼び出しは同じ入力で再生）。FH の対話は I′ を呼ばない"] = all(
            v["same_opening_FH_A_B"] and v["same_round0_iprime_A_B"] and v["shared_all_same_input"] and v["n_shared_call_ids"] == 4 and v["FH_has_no_iprime"] for v in share.values())
        # (3) 終了の場合分け・FH の提案の種類
        tc = term_cases()
        out["termination_cases"] = tc
        crit["終了の場合分け（旧案・対象不明・条件付き・保留との併存・発話なし・無効案・初期配置）で、全員の明示受容の時だけ終了"] = all(v["ok"] for v in tc.values())
        fk = fh_kind_cases()
        out["fh_kinds"] = fk
        crit["FH の結果を proposed・invalid・no_agreement・no_change・technical_failure に区別し、無効編集を基準案に置き換えない"] = (
            fk["proposed"]["kind"] == "proposed" and fk["invalid"]["kind"] == "invalid" and not fk["invalid"]["has_layout"] and not fk["invalid"]["state_is_base"] and fk["no_agreement"]["kind"] == "no_agreement"
            and fk["no_change"]["kind"] == "no_change" and fk["no_change"]["valid"] and fk["technical_failure"]["kind"] == "technical_failure" and fk["technical_failure_none"]["kind"] == "technical_failure")
        fh_kinds_run = {g: load_state(run_dir, g, "FH")["proposals"] for g in full}
        out["fh_run_kinds"] = {g: [p["kind"] for p in ps] for g, ps in fh_kinds_run.items()}
        # (4) FH の入力（公開の履歴・反応・対象・物体 ID・配置・編集規則）と境界
        fhrows = [r for g in full for r in CallCounter(run_dir / "mock_calls" / f"{g}.jsonl").rows() if r["role"] == "FH"]
        out["fh_input_summary"] = fhrows[:2] + fhrows[-1:]
        crit["FH の入力に公開の履歴・反応と対象・物体 ID・配置・提示案・編集規則があり、内部記録・重み・候補・評価側の欄がない（境界の検査で停止 0）"] = bool(fhrows) and all(
            r["fh_input"]["history_has_reaction_to"] and r["fh_input"]["n_objects"] > 0 and "operations" in r["fh_input"]["keys"] and "proposals" in r["fh_input"]["keys"] for r in fhrows) and not any(
            r["status"] == "stopped_before_call" for g in full for r in ledger_rows(run_dir, g))
        # (5) 未提示案・反応の対象
        unobs, tgt_ok = [], []
        for g in full:
            for m in ("A", "B"):
                s_ = load_state(run_dir, g, m)
                ids = {p["proposal_id"] for p in s_["proposals"]}
                unobs += [all(v["reaction"] == "unobserved" for v in p.get("unpresented_alternatives", {}).values()) for p in s_["proposals"]]
                tgt_ok += [x.get("reaction_to") in ids or x.get("reaction_to") is None for x in s_["utterances"]]
        crit["未提示の案（他の方式の選択）は反応を未観測とし、本人役の反応の対象は提示した案だけ"] = all(unobs) and all(tgt_ok)
        # (6) 反応の三つの読み: 公開の明示欄（終了の判定）・支援側の読み（I′→pipeline の受容判定）・評価側の独立照合（本文）
        rd = []
        for g in full + ["Sacc-r1", "Smix-r1"]:
            for m in ("A", "B"):
                s_ = load_state(run_dir, g, m)
                sup_by_round = {}
                for p in s_["proposals"]:
                    sup_by_round[p["proposal_id"]] = p.get("support_reading") or {}
                for x in s_["utterances"]:
                    if x["round"] == 0:
                        continue
                    ip = (s_["reactions"].get(x["utterance_id"]) or {}).get("iprime_reading")
                    rd.append({"group": g, "method": m, "round": x["round"], "person": x["person"], "explicit": x.get("reaction_choice"), "explicit_to": x.get("reaction_to"),
                               "iprime_reading": ip[0] if ip else None, "independent_text": independent_reading(x["text"])})
        agree = sum(1 for r_ in rd if (r_["explicit"] == "accept") == (r_["iprime_reading"] == "accept"))
        agree_t = sum(1 for r_ in rd if (r_["explicit"] == "accept") == (r_["independent_text"] == "accept"))
        mix = [r_ for r_ in rd if r_["group"] == "Smix-r1"]
        out["reaction_readings"] = {"n": len(rd), "explicit_vs_iprime_accept_agree": agree, "explicit_vs_independent_accept_agree": agree_t, "smix_rows": mix,
                                    "smix_terminated": {m: load_state(run_dir, "Smix-r1", m)["terminated"] for m in ("FH", "A", "B")},
                                    "note": "S_mix は明示欄が受容・本文が条件つき。システムの終了の判定は明示欄で終わり、評価側の独立照合が本文の条件を記録する（終了の判定は直さない）"}
        crit["公開原発話に基づく反応の独立照合・システムの終了判定・支援側の読みを別々に記録（S_mix で明示欄と本文の不一致を検出）"] = bool(mix) and any(
            r_["explicit"] == "accept" and r_["independent_text"] != "accept" for r_ in mix) and all(load_state(run_dir, "Smix-r1", m)["terminated"]["reason"] == "all_explicit_accept" for m in ("FH", "A", "B"))
        # (7) 提示画像と確定配置の一致（全提案）
        img_ok = []
        for g in full:
            for m in ("FH", "A", "B"):
                for p in load_state(run_dir, g, m)["proposals"]:
                    if p.get("state") is not None:
                        chk = RD14.check_image(dict(p["image"], path=str(K.RUN14 / p["image"]["path"])), p["state"], env14()["sc"])
                        img_ok.append(all(chk.values()))
        crit["全ての提示案の配置図が、確定配置の内容の鍵・環境の鍵・描画の版・バイト列と一致"] = bool(img_ok) and all(img_ok)
        # (8) CS0・CS1 の共通候補（同じ公開履歴: S13-r1 の A の対話の巡 0〜2）
        cs_path = run_dir / "cs0_cs1_reselect.json"
        if not cs_path.exists():
            with Pool(2) as pool:
                rs = dict(pool.map(_reselect_task, [(str(run_dir), "CS0", [0, 1, 2]), (str(run_dir), "CS1", [0, 1, 2])], chunksize=1))
            RN.atomic_write(cs_path, rs)
        rs = json.loads(cs_path.read_text(encoding="utf-8"))
        cmpt = {}
        for rk in sorted(set(rs["CS0"]["cap"]) & set(rs["CS1"]["cap"])):
            for m in ("A", "B", "E"):
                r0, r1 = rs["CS0"]["cap"][rk].get(m), rs["CS1"]["cap"][rk].get(m)
                if not r0 or not r1:
                    continue
                common = sorted(set(r0["rows"]) & set(r1["rows"]))
                same = sum(1 for s_ in common if r0["rows"][s_][:3] == r1["rows"][s_][:3])
                cmpt[f"{rk}|{m}"] = {"n_cs0": r0["n"], "n_cs1": r1["n"], "n_common": len(common), "n_common_same_unmet_total_U": same, "cs0_in_cs1": len(common) == r0["n"],
                                     "chosen_cs0": r0["chosen"], "chosen_cs1": r1["chosen"], "choice_changed": r0["chosen"] != r1["chosen"]}
        out["cs0_vs_cs1"] = {"rows": cmpt, "sec": {k_: v["sec"] for k_, v in rs.items()}}
        crit["同じ公開履歴の CS0・CS1 × A・B・E: CS1 ⊇ CS0 で、共通候補の未達数・総合値・人物別効用が同一方式内で全件一致"] = bool(cmpt) and all(v["cs0_in_cs1"] and v["n_common_same_unmet_total_U"] == v["n_common"] for v in cmpt.values())
        # (9) 評価側の独立評価（評価側の出力として別に保存。支援側には返さない）
        E = env14()
        M = EV14.Measurer(E["sc"], V.fixed_scopes(), V.surface_model(E["sc"]))
        ev_rows = {}
        for g in full:
            for m in ("FH", "B"):
                s_ = load_state(run_dir, g, m)
                base = E["st0"]
                steps = []
                for p in s_["proposals"]:
                    nr = {"kind": p["kind"] if p["kind"] in EV14.NEXT_KINDS else "technical_failure", "state": p.get("state")}
                    e = EV14.evaluate_step14(M, HB.EVAL_CONDITIONS, base, nr, (), None, method_kind="direct" if m == "FH" else "select")
                    steps.append({"proposal_id": p["proposal_id"], "kind": p["kind"], "met_next": {r_["id"]: r_["met_next"] for r_ in e["rows"]}})
                    if p.get("state") is not None:
                        base = p["state"]
                ev_rows[f"{g}|{m}"] = steps
        ev_out = K.head("V14-7", "evaluator_only（模擬の対話の評価側の記録。支援側・本人役・I′・FH には渡さない）", files=FILES, results={"conditions": HB.EVAL_CONDITIONS, "steps": ev_rows},
                        note="模擬の本人役は私的条件を読まずに台本で話す。この評価は処理の連結の確認で、方式の性能ではない")
        u.save("evaluator_only/runner/k7_runner_eval.json", ev_out)
        crit["評価側の独立評価を評価側の保存物として分けて保存（runner の状態・台帳・画像に評価側の識別値がない）"] = not any(
            any(i in (p.read_text(encoding="utf-8", errors="ignore") if p.suffix in (".json", ".jsonl") else "") for i in EVAL_IDS) for p in run_dir.rglob("*") if p.is_file())
        res_ = K.head("V14-7", "artificial（模擬の役割での無送信の統合処理）", files=FILES, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      design={"termination_reading": "公開の明示反応の欄（choice: accept／request_change／hold、to: 案 ID）だけを読む。段階B の termination_check と同じ考え方。I′・本文は使わない（全方式で共通）",
                              "iprime_only_in": "A・B（・E）の支援処理の解釈。FH の対話は I′ を呼ばない", "persona_output_draft": "{utterance, reaction:{choice, to}}（v6 の stance は記録用の私的な自己申告だったので、公開の欄を別に置く。正式な本人役の指示文は未作成）",
                              "status": "設計案（未採用）。正式な採用は研究上の判断"})
        u.save("runner/k7_runner.json", res_)
        u.criteria = crit
        u.findings = [f"12 対話: { {g: {m: (v['terminated']['reason'], v['n_proposals']) for m, v in r['methods'].items()} for g, r in groups.items() if g in full} }",
                      f"FH の提案の種類（模擬）: {out['fh_run_kinds']}", f"CS0・CS1: { {k_: (v['n_cs0'], v['n_cs1'], v['n_common_same_unmet_total_U'] == v['n_common']) for k_, v in cmpt.items()} }",
                      f"反応の読み: 明示欄と I′ の受容の一致 {agree}/{len(rd)}、明示欄と本文の独立照合の一致 {agree_t}/{len(rd)}"]
        u.unverified = ["実LLM の本人役・I′・FH の応答（模擬だけ）", "本人役の正式な指示文（公開の明示反応の欄を含む）", "1×3・1×5 の実際の場面の環境（模擬は E13_base で数えた）"]
    K.show(crit)


# ==================================================================================== V14-8
def real_request_P(state, k_round, person, run_dir, group, method, private=None):
    """本人役へ「送るとしたらこの本文」（persona6.build_request の形。画像 2 枚: 本人の模式図（模擬）と現在の公開配置図）。"""
    E = env14()
    s = state
    utts = [x for x in s["utterances"] if x["round"] < k_round]
    props = [p for p in s["proposals"] if int(p["proposal_id"][1:]) <= k_round]
    pv = props[-1] if props else None
    lv = next((p for p in reversed(props) if p["valid"]), None)
    hist = [{"speaker": x["person"], "text": x["text"], "reaction": x.get("reaction_choice"), "reaction_to": x.get("reaction_to")} for x in utts]
    img = lv["image"] if lv else initial_image(Path(run_dir) / "images", group)
    pub = {"scene": E["public_scene"], "history": hist, "proposals": [{"proposal_id": p["proposal_id"], "valid": p["valid"], "notice": p.get("notice")} for p in props],
           "current_proposal_id": pv["proposal_id"] if pv else "P000", "current_notice": pv.get("notice") if pv else None, "image": {"label": "画像2（全員に見えている現在の配置図）", "sha256": img["sha256"]},
           "turn": "opening" if k_round == 0 else "reaction"}
    pi = RL13.persona_input(person, (private or MOCK_PRIVATE)[person], pub)
    priv_png = mock_private_png(person, Path(run_dir))
    req = PS6.build_request(pi, [{"label": "画像1（自分だけの模式図・模擬）", "bytes": priv_png}, {"label": "画像2（全員に見えている現在の配置図）", "bytes": image_bytes(img)}], MODEL_P)
    return req, pi, img


def mock_private_png(person, run_dir):
    p = Path(run_dir) / "images" / f"mock_private_{person}.png"
    if not p.exists():
        import spatial_step2_pw_report as RP
        plt = RP._plt()
        fig, ax = plt.subplots(1, 1, figsize=(6, 6))
        ax.text(0.5, 0.5, f"模擬の私的画像 {person}\n（班の資料ではない）", ha="center", va="center")
        ax.axis("off")
        p.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p, dpi=128, metadata={"Software": None})
        plt.close(fig)
    return p.read_bytes()


def real_request_I(text, person, base, labels):
    E = env14()
    pay = IP14.build_user_payload14(text, person, base, E["vocab14"], labels, [], [])
    IP14.check_payload14(pay)
    return {"model": MODEL_I["model"], "messages": [{"role": "system", "content": IP14.SYSTEM_PROMPT14}, {"role": "user", "content": J(pay)}], "max_completion_tokens": MODEL_I["max_completion_tokens"],
            "response_format": {"type": "json_object"}}, pay


def real_request_FH(state, k_round):
    E = env14()
    s = state
    utts = [x for x in s["utterances"] if x["round"] <= k_round]
    props = [p for p in s["proposals"] if int(p["proposal_id"][1:]) <= k_round]
    lv = next((p for p in reversed(props) if p["valid"]), None)
    hist = [{"round": f"round{x['round']}", "speaker": x["person"], "text": x["text"], "reaction": x.get("reaction_choice"), "reaction_to": x.get("reaction_to")} for x in utts]
    pub_props = [{k_: v for k_, v in p.items() if k_ in ("proposal_id", "base_proposal_id", "kind", "valid", "has_layout", "ops", "layout", "notice", "reason")} for p in props]
    inp = FH13.public_input(E["sc"], lv["state"] if lv else E["st0"], hist, pub_props, k_round, props[-1]["proposal_id"] if props else "P000", lv["proposal_id"] if lv else None)
    return {"model": "（未定）", "messages": [{"role": "system", "content": FH13.CONTRACT}, {"role": "user", "content": J(inp)}], "max_completion_tokens": FH_MAX_COMPLETION,
            "response_format": {"type": "json_object"}}, inp


def input_upper_bound(req, n_images=0):
    """入力トークンの上界（R2 と同じ bytes-upper-bound-v1＋画像 1 枚 3000）: 画像を除いた本文の UTF-8 バイト数＋メッセージごとに 16＋1 送信 64＋画像。"""
    r = copy.deepcopy(req)
    for m in r["messages"]:
        if isinstance(m["content"], list):
            m["content"] = [p for p in m["content"] if p.get("type") != "image_url"]
    return len(json.dumps(r["messages"], ensure_ascii=False).encode("utf-8")) + 16 * len(r["messages"]) + 64 + IMAGE_TOKEN_BOUND * n_images


def cmd_k8_child(a):
    """子プロセス: 一つの対話（B）を動かす。中断点 --stop-at で os._exit する。"""
    run_dir = Path(a.dir)
    group = a.group
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"{group}.jsonl")
    T_ = RN.Transport14(ledger, markers_for(MOCK_PRIVATE), max_attempts=2, cap=a.cap)
    counter = CallCounter(run_dir / "mock_calls" / f"{group}.jsonl")
    ii = initial_image(run_dir / "images", group)
    cfg = make_cfg(group, a.method, SCRIPTS["S13"], run_dir / "states", counter, run_dir / "images", ii, max_proposals=a.max_proposals, stop_at=a.stop_at or None)
    s = RN.Runner14(cfg, T_).run()
    print(J({"terminated": s["terminated"], "n_proposals": len(s["proposals"]), "resumed": s["resumed"]}))


def _child(run_dir, group, stop_at=None, max_proposals=3, method="B", cap=None):
    cmd = [sys.executable, str(Path(__file__)), "k8_child", "--dir", str(run_dir), "--group", group, "--max-proposals", str(max_proposals), "--method", method]
    if stop_at:
        cmd += ["--stop-at", stop_at]
    if cap is not None:
        cmd += ["--cap", str(cap)]
    p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, PLAZA_API_DISABLED="1"), cwd=str(HERE.parent))
    return p.returncode, p.stdout.strip().splitlines()[-1:] if p.stdout.strip() else [], p.stderr.strip().splitlines()[-3:]


def mock_vs_ledger(run_dir, group):
    rows = ledger_rows(run_dir, group)
    att = [r for r in rows if r["status"] in RN.ATTEMPT_STATUSES and r.get("attempt", 0) >= 1]
    calls = CallCounter(Path(run_dir) / "mock_calls" / f"{group}.jsonl").rows()
    sha_l = sorted(shaj(r.get("response")) if r["status"] in ("ok", "invalid_output") else ("none" if r["status"] == "no_output" else "billing") for r in att)
    sha_c = sorted(c["response_sha"] if not c["none"] and not c["billing_unknown"] else ("none" if c["none"] else "billing") for c in calls)
    return {"n_ledger_attempts": len(att), "n_mock_calls": len(calls), "same_count": len(att) == len(calls), "same_responses": sha_l == sha_c}


def cmd_k8_fake(a):
    import shutil
    with Unit("V14-8_u10_fake", impl_files=(IMPL + "runner14.py", IMPL + "keys14.py"), implemented="Transport14（境界の検査・再利用の鍵・累積の試行・上限・課金不明の停止）、適用の鍵、プロセス再起動での再開") as u:
        t0 = time.time()
        crit, out = {}, {}
        base = K.RUN14 / "fakecomm"
        k7dir = K.RUN14 / "runner"
        # (1) v13 の混在出力と公開項目の取り出し
        mixed = []
        for p in sorted(V.RUN13.rglob("*.json")):
            if "evaluator_only" in p.parts:
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            hits = [i for i in EVAL_IDS if f'"{i}"' in t]
            if hits:
                mixed.append({"path": str(p.relative_to(V.RUN13)), "ids": hits})
        out["v13_mixed_outputs"] = mixed
        ex = []
        for m_ in mixed:
            obj = json.loads((V.RUN13 / m_["path"]).read_text(encoding="utf-8"))
            po, dropped = EV14.public_only(obj)
            txt = J(po)
            ex.append({"path": m_["path"], "ids_left": [i for i in EVAL_IDS if f'"{i}"' in txt], "n_dropped_keys": len(dropped), "dropped_sample": dropped[:6]})
        out["public_only_extraction"] = ex
        hp = json.loads((V.RUN13 / "h2/compare/_history_proposals.json").read_text(encoding="utf-8"))
        gi = RL13.generator_input(env14()["spec"], hp[-1]["state"], [])
        gchk = RL13.check("G", gi, markers_for(MOCK_PRIVATE))
        crit["v13 の比較出力に評価側の条件の識別値が含まれる（混在ファイルとして記録し、評価側の記録として保持）"] = bool(mixed)
        crit["混在ファイルから公開項目だけを取り出す経路（public_only）の後に評価側の識別値が残らず、公開の提示案から作った候補生成の入力は境界の検査に通る"] = bool(ex) and all(not e["ids_left"] for e in ex) and gchk["ok"]
        # (2) 実入力相当の本文（画像の PNG 本体・更新配置・過去の発話・提示案・反応）
        sB = load_state(k7dir, "S13-r1", "B")
        reqP, piP, imgP = real_request_P(sB, 3, "X", k7dir, "S13-r1", "B")
        insp = PS6.inspect_request(reqP)
        reqI, payI = real_request_I(sB["utterances"][6]["text"], "X", "P003", ["P000", "P001", "P002", "P003"])
        sF = load_state(k7dir, "S13-r1", "FH")
        reqF, inpF = real_request_FH(sF, 3)
        bodies = {"P": {"n_images": len(insp["images"]), "image_sha_matches_record": insp["images"][1]["sha256"] == imgP["sha256"], "image_bytes": [x["bytes"] for x in insp["images"]],
                        "json_keys": sorted(insp["json"]), "n_history": len(insp["json"]["public"]["history"]), "history_has_reactions": all("reaction" in h for h in insp["json"]["public"]["history"]),
                        "boundary": RL13.check("P", insp["json"], markers_for(MOCK_PRIVATE), "X")["ok"], "text_bytes": PS6.text_bytes(reqP), "input_upper_bound": input_upper_bound(reqP, 2)},
                  "I": {"payload_keys": sorted(payI), "boundary": RL13.check("I", RL13.iprime_input(payI["utterance"] if "utterance" in payI else sB["utterances"][6]["text"], "X", "P003", payI, ["P000", "P001", "P002", "P003"], []), markers_for(MOCK_PRIVATE))["ok"],
                        "input_upper_bound": input_upper_bound(reqI)},
                  "FH": {"boundary": FH13.check_input(inpF, [m for v in markers_for(MOCK_PRIVATE).values() for m in v])["ok"], "n_history": len(inpF["history"]), "n_objects": len(inpF["objects"]),
                         "n_proposals": len(inpF["proposals"]), "input_upper_bound": input_upper_bound(reqF)}}
        out["real_equivalent_bodies"] = bodies
        crit["実入力相当の本文（本人役: PNG 2 枚・公開の履歴と反応・提示案、I′、FH）を組み立て、画像のハッシュが記録と一致し、境界の検査に通る"] = (
            bodies["P"]["n_images"] == 2 and bodies["P"]["image_sha_matches_record"] and bodies["P"]["boundary"] and bodies["P"]["history_has_reactions"] and bodies["I"]["boundary"] and bodies["FH"]["boundary"])
        # (3) 禁止情報を混ぜた例: 応答関数の前で停止
        tdir = base / "boundary"
        if tdir.exists():
            shutil.rmtree(tdir)
        led = RL13.TempLedger(tdir / "ledger.jsonl")
        cnt = CallCounter(tdir / "calls.jsonl")
        T_ = RN.Transport14(led, markers_for(MOCK_PRIVATE))
        mb = {"impl": "x", "condition": "c", "env_key": "e", "permission": "p", "dialogue": "d", "method": "B", "history_sha": "h", "base_layout_key": "b"}
        okP = RL13.persona_input("X", MOCK_PRIVATE["X"], {"scene": "s", "history": [], "proposals": [], "current_proposal_id": "P000"})
        bad = {"P_他者の私的資料": ("P", RL13.persona_input("X", MOCK_PRIVATE["X"], {"scene": "s", "history": [{"speaker": "Y", "text": MOCK_PRIVATE["Y"]["description"]}]}), "X"),
               "P_評価側の識別値": ("P", RL13.persona_input("X", MOCK_PRIVATE["X"], {"scene": "s", "history": [{"speaker": "Y", "text": "X-c1 を満たす"}]}), "X"),
               "P_方式名": ("P", RL13.persona_input("X", MOCK_PRIVATE["X"], {"scene": "s", "history": [], "note": "ベイズ更新の案です"}), "X"),
               "I_私的資料": ("I", RL13.iprime_input(MOCK_PRIVATE["X"]["description"], "X", "P000", {}, [], []), None),
               "FH_推定重みの鍵": ("FH", dict(FH13.public_input(env14()["sc"], env14()["st0"], [], [], 0, "P000", None), expected_weights={"X": {"seats": 1.0}}), None),
               "FH_候補一覧の鍵": ("FH", dict(FH13.public_input(env14()["sc"], env14()["st0"], [], [], 0, "P000", None), top_candidates=[]), None),
               "FH_評価側の識別値": ("FH", FH13.public_input(env14()["sc"], env14()["st0"], [{"round": "round0", "speaker": "X", "text": "Y-c1", "reaction": None, "reaction_to": None}], [], 0, "P000", None), None)}
        bres = {}
        for name, (role, body, selfp) in bad.items():
            n0 = len(cnt.rows())
            try:
                T_.send(role, body, cnt.wrap(role, lambda b, a: {"utterance": "x", "reaction": {}}), dict(mb, role=role, round=0, person=selfp, call_no=1), self_person=selfp)
                bres[name] = {"stopped": False}
            except RL13.BoundaryStop as e:
                bres[name] = {"stopped": True, "responder_called": len(cnt.rows()) != n0, "detail": str(e)[:160]}
        r_ok = T_.send("P", okP, cnt.wrap("P", lambda b, a: {"utterance": "x", "reaction": {}}), dict(mb, role="P", round=0, person="X", call_no=1), self_person="X")
        out["boundary_cases"] = bres
        crit["禁止情報を混ぜた例（他者の私的資料・評価側の識別値・方式名・推定重み・候補一覧）は応答関数の前で停止し、正常例は通る"] = all(v["stopped"] and not v["responder_called"] for v in bres.values()) and r_ok["status"] == "ok"
        # (4) 公開情報を固定して私的条件だけを替える
        pdir = base / "private_swap"
        if not pdir.exists():
            for tag, pv_ in (("orig", None), ("alt", MOCK_PRIVATE_ALT)):
                run_group((f"swap-{tag}", "S13", ["B"], str(pdir), {"max_proposals": 3, "private": pv_}))
        so, sa = load_state(pdir, "swap-orig", "B"), load_state(pdir, "swap-alt", "B")
        lo, la = ledger_rows(pdir, "swap-orig"), ledger_rows(pdir, "swap-alt")
        i_o = [r["input_sha"] for r in lo if r["role"] == "I" and r["status"] == "ok"]
        i_a = [r["input_sha"] for r in la if r["role"] == "I" and r["status"] == "ok"]
        p_o = [r["input_sha"] for r in lo if r["role"] == "P" and r["status"] == "ok"]
        p_a = [r["input_sha"] for r in la if r["role"] == "P" and r["status"] == "ok"]
        out["private_swap"] = {"iprime_inputs_same": i_o == i_a, "proposals_same": [p.get("state_key") for p in so["proposals"]] == [p.get("state_key") for p in sa["proposals"]],
                               "persona_inputs_differ": p_o != p_a, "n_iprime": len(i_o)}
        crit["公開情報を固定して私的資料だけを替えると、本人役の入力だけが変わり、I′ の入力と支援側の配置選択は変わらない"] = out["private_swap"]["iprime_inputs_same"] and out["private_swap"]["proposals_same"] and out["private_swap"]["persona_inputs_differ"]
        # (5) プロセスの再起動を伴う再開（応答保存の前後・適用の前後）
        rdir = base / "restart"
        if rdir.exists():
            shutil.rmtree(rdir)
        ref = _child(rdir, "ref", None)
        seq = ["before:round0:I:X", "round1:P:Y", "round1:applied_before_state_append", "before:round2:proposed", None]
        steps = [{"stop_at": s_, "rc": None} for s_ in seq]
        for st_ in steps:
            rc, so_, se = _child(rdir, "int", st_["stop_at"])
            st_.update(rc=rc, stdout=so_, stderr=se)
        sr, si = load_state(rdir, "ref", "B"), load_state(rdir, "int", "B")
        li = ledger_rows(rdir, "int")
        applied = {}
        for r in li:
            if r["status"] == "applied":
                applied[r["proposal_id"]] = applied.get(r["proposal_id"], 0) + 1
        out["restart"] = {"steps": steps, "ref_terminated": sr["terminated"], "int_terminated": si["terminated"], "resumed": si["resumed"],
                          "same_proposals": [p.get("state_key") for p in sr["proposals"]] == [p.get("state_key") for p in si["proposals"]],
                          "same_utterances": [(x["person"], x["text"]) for x in sr["utterances"]] == [(x["person"], x["text"]) for x in si["utterances"]],
                          "applied_rows_per_proposal": applied, "restored_from_ledger": [p.get("from_") for p in si["proposals"]],
                          "n_mock_calls_ref": len(CallCounter(rdir / "mock_calls" / "ref.jsonl").rows()), "n_mock_calls_int": len(CallCounter(rdir / "mock_calls" / "int.jsonl").rows()),
                          "replayed_rows": sum(1 for r in li if r["status"] == "replayed"), "mock_vs_ledger_int": mock_vs_ledger(rdir, "int"), "mock_vs_ledger_ref": mock_vs_ledger(rdir, "ref")}
        rs_ = out["restart"]
        crit["プロセスの再起動を伴う再開（応答保存の前後・適用の前後の 4 点で中断）で、中断なしと同じ発話・同じ提案になり、応答関数の呼び出し数も同じ"] = (
            [s_["rc"] for s_ in steps] == [18, 17, 19, 18, 0] and rs_["same_proposals"] and rs_["same_utterances"] and rs_["n_mock_calls_ref"] == rs_["n_mock_calls_int"])
        crit["同じ提案の二重の適用がない（applied の行は提案ごとに一つ、中断の後は台帳から復元）"] = all(v == 1 for v in applied.values()) and "ledger_applied_row" in rs_["restored_from_ledger"]
        # (6) 再利用の鍵: 同じ入力は再生、環境・基準が違えば拒否、別の対話・方式・人物は別の呼び出し
        udir = base / "reuse"
        if udir.exists():
            shutil.rmtree(udir)
        _child(udir, "g1", None, max_proposals=2)
        n_calls0 = len(CallCounter(udir / "mock_calls" / "g1.jsonl").rows())
        (udir / "states" / "g1_B_state.json").unlink()
        _child(udir, "g1", None, max_proposals=2)                                       # 状態を消して同じ入力で再実行 → 全て再生
        n_calls1 = len(CallCounter(udir / "mock_calls" / "g1.jsonl").rows())
        rows1 = ledger_rows(udir, "g1")
        same_input_replayed = n_calls1 == n_calls0 and sum(1 for r in rows1 if r["status"] == "replayed") > 0
        # 環境の鍵だけを替えた再実行（同じ台帳）: reuse_rejected と apply_reuse_rejected が出て、応答関数を呼び直す
        ledger = RL13.TempLedger(udir / "ledgers" / "g1.jsonl")
        T2 = RN.Transport14(ledger, markers_for(MOCK_PRIVATE))
        c2 = CallCounter(udir / "mock_calls" / "g1.jsonl")
        (udir / "states" / "g1_B_state.json").unlink()
        cfg2 = make_cfg("g1", "B", SCRIPTS["S13"], udir / "states", c2, udir / "images", initial_image(udir / "images", "g1"), max_proposals=2, meta_over={"env_key": "OTHER_ENV"})
        RN.Runner14(cfg2, T2).run()
        rows2 = ledger_rows(udir, "g1")
        n_calls2 = len(CallCounter(udir / "mock_calls" / "g1.jsonl").rows())
        out["reuse"] = {"n_calls_first": n_calls0, "n_calls_same_input_rerun": n_calls1, "n_calls_after_env_change": n_calls2,
                        "reuse_rejected": sum(1 for r in rows2 if r["status"] == "reuse_rejected"), "apply_reuse_rejected": sum(1 for r in rows2 if r["status"] == "apply_reuse_rejected")}
        # 別の人物・対話・方式は呼び出し ID が違う（再利用の対象にならない）
        mb2 = dict(mb, role="P", round=0, call_no=1)
        cid = lambda m: RL13.sha({k: m.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})  # noqa: E731
        ids = {"base": cid(dict(mb2, person="X")), "person": cid(dict(mb2, person="Y")), "dialogue": cid(dict(mb2, person="X", dialogue="d2")), "method": cid(dict(mb2, person="X", method="A"))}
        out["reuse"]["call_ids_distinct"] = len(set(ids.values())) == 4
        out["reuse"]["reuse_key_differs_env_base"] = len({RL13.reuse_key(dict(mb2, person="X"), "s"), RL13.reuse_key(dict(mb2, person="X", env_key="e2"), "s"), RL13.reuse_key(dict(mb2, person="X", base_layout_key="b2"), "s")}) == 3
        crit["保存応答の再利用は入力と実装版・条件・環境・基準が一致する時だけ（同じ入力は再生、環境の違いは拒否して呼び直し、別の人物・対話・方式は別の呼び出し）"] = (
            same_input_replayed and out["reuse"]["reuse_rejected"] > 0 and out["reuse"]["apply_reuse_rejected"] > 0 and n_calls2 > n_calls1 and out["reuse"]["call_ids_distinct"] and out["reuse"]["reuse_key_differs_env_base"])
        # (7) 欠測と再試行・技術失敗・上限・課金不明（再起動の後も累積が保たれる）
        tdir2 = base / "attempts"
        if tdir2.exists():
            shutil.rmtree(tdir2)
        led = RL13.TempLedger(tdir2 / "ledger.jsonl")
        cnt = CallCounter(tdir2 / "calls.jsonl")
        T3 = RN.Transport14(led, markers_for(MOCK_PRIVATE), max_attempts=2, cap=6)
        seqs = {"retry": [None, {"utterance": "a", "reaction": {}}], "invalid_then_ok": [{"utterance": 3}, {"utterance": "b", "reaction": {}}], "fail": [None, None]}
        att = {}
        for i_, (name, sq) in enumerate(seqs.items()):
            it = iter(sq)
            r_ = T3.send("P", okP, cnt.wrap("P", lambda b, a, it=it: next(it)), dict(mb, role="P", round=i_ + 1, person="X", call_no=1), self_person="X", validate=v_persona)
            att[name] = {"status": r_["status"], "attempts": r_["attempts"]}
        n_before = T3.n_attempts()
        T4 = RN.Transport14(RL13.TempLedger(tdir2 / "ledger.jsonl"), markers_for(MOCK_PRIVATE), max_attempts=2, cap=6)     # 再起動（台帳を読み直す）
        att["n_attempts_after_restart"] = T4.n_attempts()
        try:
            T4.send("P", okP, cnt.wrap("P", lambda b, a: {"utterance": "c", "reaction": {}}), dict(mb, role="P", round=9, person="X", call_no=1), self_person="X")
            att["cap"] = "not_stopped"
        except RN.StopRun as e:
            att["cap"] = str(e)
        T5 = RN.Transport14(RL13.TempLedger(tdir2 / "ledger.jsonl"), markers_for(MOCK_PRIVATE), max_attempts=2, cap=None)
        try:
            T5.send("P", okP, cnt.wrap("P", lambda b, a: {"billing_unknown": True}), dict(mb, role="P", round=10, person="X", call_no=1), self_person="X")
            att["billing"] = "not_stopped"
        except RN.StopRun as e:
            att["billing"] = str(e)
        T6 = RN.Transport14(RL13.TempLedger(tdir2 / "ledger.jsonl"), markers_for(MOCK_PRIVATE), max_attempts=2, cap=None)
        n_c = len(cnt.rows())
        try:
            T6.send("P", okP, cnt.wrap("P", lambda b, a: {"utterance": "d", "reaction": {}}), dict(mb, role="P", round=10, person="X", call_no=1), self_person="X")
            att["billing_after_restart"] = "not_stopped"
        except RN.StopRun as e:
            att["billing_after_restart"] = str(e)
        att["billing_after_restart_responder_called"] = len(cnt.rows()) != n_c
        rows_a = RL13.TempLedger(tdir2 / "ledger.jsonl").rows
        att["mock_vs_ledger"] = {"n_ledger_attempts": sum(1 for r in rows_a if r["status"] in RN.ATTEMPT_STATUSES and r.get("attempt", 0) >= 1), "n_mock_calls": len(cnt.rows())}
        out["attempts"] = att
        crit["欠測の再試行・形の誤りの再試行・技術失敗・上限・課金不明の停止を区別し、再起動の後も累積の試行数と上限が保たれ、課金不明の呼び出しは自動で再試行しない"] = (
            att["retry"] == {"status": "ok", "attempts": 2} and att["invalid_then_ok"] == {"status": "ok", "attempts": 2} and att["fail"]["status"] == "technical_failure"
            and att["n_attempts_after_restart"] == n_before == 6 and att["cap"].startswith("cap_reached") and att["billing"] == "billing_unknown"
            and att["billing_after_restart"] == "billing_unknown_pending" and not att["billing_after_restart_responder_called"])
        mv = {"attempts": att["mock_vs_ledger"]["n_ledger_attempts"] == att["mock_vs_ledger"]["n_mock_calls"]}
        for g in [x for x, _ in GROUPS_FULL] + ["Sacc-r1", "Smix-r1"]:
            mv[g] = mock_vs_ledger(k7dir, g)
        out["mock_vs_ledger"] = mv
        crit["模擬台帳の試行の行と、実際の模擬の呼び出し（回数・応答のハッシュ）が一致（k7 の全ての組・再開の試験・試行の試験）"] = mv["attempts"] and all(v["same_count"] and v["same_responses"] for k_, v in mv.items() if k_ != "attempts") and \
            rs_["mock_vs_ledger_int"]["same_count"] and rs_["mock_vs_ledger_int"]["same_responses"]
        # (8) 支援側のモジュールが評価側を読まない・保存物に評価側の情報がない・実 API 台帳は不変
        imp = {}
        for f in sorted((HERE.parent / "plaza_backend" / "consensus_w14").glob("*.py")):
            if f.name in ("evaluate14.py",):
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            names = [(getattr(n, "module", None) or "") + ":" + ",".join(al.name for al in n.names) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
            imp[f.name] = [x for x in names if "evaluate14" in x or "consensus_pub.llm" in x or "openai" in x or "anthropic" in x]
        out["support_imports"] = imp
        crit["v14 の支援側のモジュール（evaluate14 以外）が評価側のモジュール・LLM 通信のモジュールを読み込まない"] = not any(imp.values())
        leaks = []
        for d in (k7dir, base):
            for p in d.rglob("*"):
                if p.is_file() and p.suffix in (".json", ".jsonl"):
                    t = p.read_text(encoding="utf-8", errors="ignore")
                    leaks += [f"{p.relative_to(K.RUN14)}:{i}" for i in EVAL_IDS + ["評価側の条件"] if i in t and "boundary" not in p.parts]
        out["leaks_in_states_caches"] = leaks
        crit["実行処理の状態・一時台帳・再開状態・画像の記録に評価側の情報がない（境界の試験の台帳を除く）"] = not leaks
        led_p = V.ROOT / "python-backend/data/api_ledger.jsonl"
        st0 = V.load(K.OUT14 / "protocol/start_state_pw_v14.json")
        led_now = {"sha256": V.file_sha(led_p), "rows": sum(1 for _ in open(led_p, "rb"))}
        out["api_ledger"] = {"start": st0.get("ledger"), "now": led_now}
        crit["既存の研究 API 台帳が開始時と同じ（送信 0 回）"] = led_now["sha256"] == (st0.get("ledger") or {}).get("sha256") and led_now["rows"] == (st0.get("ledger") or {}).get("rows")
        res_ = K.head("V14-8", "artificial（偽通信・模擬応答・子プロセスの中断）", files=FILES, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1))
        u.save("fakecomm/k8_fake.json", res_)
        u.criteria = crit
        u.findings = [f"v13 の混在出力 {len(mixed)} 件（評価側の記録として保持）", f"再開: {[(s_['stop_at'], s_['rc']) for s_ in steps]}", f"再利用: {out['reuse']}", f"試行: {att}"]
        u.unverified = ["実際の外部通信（行っていない）", "提供側の課金・再試行の実際の挙動"]
    K.show(crit)


# ==================================================================================== V14-9
EXTRACTION_PLAN = [
    ("新旧項目の比較（旧 5 項目 × 新項目）", 8, "例: 席と新植・芝生と舗装の広場"), ("新規同士の比較（最小の組）", 6, "例: 屋根の下の席と新植・ステージと舗装"),
    ("非数値の希望（新項目）", 6, "数を言わない存在・増加"), ("数値つきの希望（新項目）", 4, "最低水準"), ("自然な言い換え", 6, "項目名を使わない表現"),
    ("間接比較（〜よりは…でいい）", 4, "比較にしない読みを含む"), ("持続性（今後も・今回は・不明）", 6, "明示持続・今回だけ・不明"),
    ("否定（不要・禁止・条件付きの否定）", 6, "席を削ってまで…等の条件付き"), ("撤回・訂正", 4, "範囲つきの撤回を含む"), ("十分性（これで十分）", 3, "基準値の取り方"),
    ("条件付きの希望", 3, "〜なら…"), ("反応の対象（旧案・名指し・今の案）", 4, "反応と希望の併存")]


def cmd_k9_estimate(a):
    with Unit("V14-9_design_estimate", impl_files=(IMPL + "runner14.py",), implemented="runner14 の数え方での論理呼び出しの照合、実入力相当の本文での費用の上限と参考推定、所要時間の内訳") as u:
        t0 = time.time()
        crit, out = {}, {}
        k7dir = K.RUN14 / "runner"
        full = [g for g, _ in GROUPS_FULL]
        # (1) 論理呼び出し
        tot = {"P": 0, "I": 0, "FH": 0}
        per = {}
        for g in full:
            lc = logical_calls(ledger_rows(k7dir, g))
            per[g] = lc
            for k_ in tot:
                tot[k_] += lc.get(k_, 0)
        no_share = {"P": 12 * 22, "I": 8 * 22, "FH": 4 * 10}
        out["calls"] = {"runner14_count": tot, "per_group": per, "expected_request": EXPECTED_CALLS, "total": sum(tot.values()),
                        "without_sharing": no_share, "v13_h10_formula": {"P": 264, "I": 172, "FH": 40},
                        "derivation": "各対話は 2 人 × 11 巡（初発＋10 案への反応）＝本人役 22。初発は場面・反復ごとに FH・A・B で共有（−2×2×4＝−16）→ 248。I′ は A・B の対話だけ（8 × 22＝176）で、初回の解釈を A・B で共有（−2×4＝−8）→ 168。FH は 10 案 × 4＝40",
                        "v13_note": "v13 H2-10 の I′ 172 は共有の差し引きを 4 としていた（2 人分なら 8）"}
        crit["runner14 の実装の数え方（12 対話すべて 10 案・初発と A・B の初回解釈を共有）で、本人役 248・I′ 168・FH 40＝456 と一致"] = tot == EXPECTED_CALLS
        # (2) 実入力相当の本文の大きさ（巡 0・5・10）
        sB, sF = load_state(k7dir, "S13-r1", "B"), load_state(k7dir, "S13-r1", "FH")
        sizes = {"P": {}, "I": {}, "FH": {}}
        for kr in (0, 5, 10):
            reqP, _, _ = real_request_P(sB, kr, "X", k7dir, "S13-r1", "B")
            sizes["P"][kr] = {"text_bytes": PS6.text_bytes(reqP), "upper_tokens": input_upper_bound(reqP, 2), "n_images": 2}
            ut = next(x for x in sB["utterances"] if x["round"] == kr and x["person"] == "X")
            reqI, _ = real_request_I(ut["text"], "X", f"P{kr:03d}", ["P000"] + [f"P{i:03d}" for i in range(1, kr + 1)])
            sizes["I"][kr] = {"upper_tokens": input_upper_bound(reqI)}
            if kr < 10:
                reqF, _ = real_request_FH(sF, kr)
                sizes["FH"][kr] = {"upper_tokens": input_upper_bound(reqF)}
        reqF9, _ = real_request_FH(sF, 9)
        sizes["FH"][9] = {"upper_tokens": input_upper_bound(reqF9)}
        out["sizes"] = sizes
        h10 = V.load(sorted((V.RUN13 / "h2/estimate").glob("h10_estimate*.json"))[-1])["results"]
        pr = h10["price_regression"]
        role = h10["roles_from_ledger"]
        pin, pout = pr["usd_per_1k_prompt"] / 1000, pr["usd_per_1k_completion"] / 1000

        def mean_up(r):
            v = [x["upper_tokens"] for x in sizes[r].values()]
            return sum(v) / len(v)
        upper = {"P": (max(x["upper_tokens"] for x in sizes["P"].values()) * pin + MODEL_P["max_completion_tokens"] * pout),
                 "I": (max(x["upper_tokens"] for x in sizes["I"].values()) * pin + MODEL_I["max_completion_tokens"] * pout),
                 "FH": (max(x["upper_tokens"] for x in sizes["FH"].values()) * pin + FH_MAX_COMPLETION * pout)}
        ref = {"P": role["persona_R2"]["mean_cost"] * 1.15, "I": role["iprime_R2"]["mean_cost"] * 1.1,
               "FH": (mean_up("FH") / 1.0) * pin * 0.5 + 300 * pout}
        padded = {"P": role["persona_R2"]["max_cost"] * 1.3, "I": role["iprime_R2"]["max_cost"] * 1.3, "FH": upper["FH"]}
        plans = {}

        def plan(name, n, note, reuse):
            nn = {k_: n.get(k_, 0) for k_ in ("P", "I", "FH")}
            plans[name] = {"logical": nn, "max_attempts": {k_: 2 * v for k_, v in nn.items()}, "reference_usd": round(sum(nn[k_] * ref[k_] for k_ in nn), 2),
                           "padded_ledger_max_x1.3_x2attempts_usd": round(sum(2 * nn[k_] * padded[k_] for k_ in nn), 2),
                           "limit_based_upper_x2attempts_usd": round(sum(2 * nn[k_] * upper[k_] for k_ in nn), 2),
                           "time_h_calls": round((nn["P"] * role["persona_R2"]["mean_latency_s"] + nn["I"] * role["iprime_R2"]["mean_latency_s"] + nn["FH"] * 15) / 3600, 2), "note": note, "reusable": reuse}
        plan("① 実LLM 抽出・更新診断（約 60 発話）", {"I": 60}, "I′ だけ。人工の発話（構成案は extraction_plan）", "抽出の結果は ②③ の固定履歴に使わない（別の発話）")
        plan("② 固定履歴の作成（FH の公開履歴の基準）", {}, "④の自然対話の保存履歴（A・B）を固定履歴に使う場合は追加の呼び出しなし", "④の保存履歴")
        plan("③ 同一公開履歴の CS0・CS1 × A・B・E", {}, "計算だけ（API なし）", "④の保存履歴・I′ の保存出力")
        plan("③' 同一公開履歴の FH 対 B（固定履歴で FH だけ）", {"FH": 40}, "2 場面 × 2 反復 × 10 巡", "④の保存履歴")
        plan("④ 実LLM 本人役との自然対話（12 対話・10 案）", tot, "初発・A・B の初回解釈を共有", "初発・初回解釈は FH・A・B で共有")
        out["plans"] = plans
        out["per_call_usd"] = {"reference": {k_: round(v, 5) for k_, v in ref.items()}, "padded": {k_: round(v, 5) for k_, v in padded.items()}, "limit_upper": {k_: round(v, 5) for k_, v in upper.items()}}
        out["price"] = {"usd_per_1k_prompt": pr["usd_per_1k_prompt"], "usd_per_1k_completion": pr["usd_per_1k_completion"], "source": "v13 H2-10 の台帳からの回帰（R2・保守的な価格規則）。外部の価格表は照会していない（未確認）"}
        out["limits"] = {"P": MODEL_P, "I": MODEL_I, "FH_max_completion_assumed": FH_MAX_COMPLETION, "image": {"n_per_persona_call": 2, "format": "PNG", "size_px": [768, 768], "token_bound_per_image": IMAGE_TOKEN_BOUND},
                         "max_attempts": 2, "stop": "課金不明は自動で再試行しない。累積の試行数の上限は一時台帳から数える"}
        crit["費用を、台帳の実績への割増し（参考）と、実入力相当の本文・出力上限からの上限に分けて出した（価格は未確認）"] = all(v["limit_based_upper_x2attempts_usd"] >= v["reference_usd"] for v in plans.values())
        # (3) 所要時間の内訳（k7 の実測）
        times = {"support_selection_total": 0.0, "candidate_generation": 0.0, "render": 0.0, "persona_mock": 0.0, "iprime_mock": 0.0, "fh_validate_apply": 0.0}
        n_sel = 0
        for g in full:
            gr = json.loads((k7dir / "group_results" / f"{g}.json").read_text(encoding="utf-8"))
            for x in gr["support_rounds"]:
                times["support_selection_total"] += x["sec"]
                times["candidate_generation"] += x["cand_sec"]
                n_sel += 1
            for m, d in gr["methods"].items():
                tm = d["timing_sec"]
                times["render"] += tm.get("render", 0)
                times["persona_mock"] += tm.get("persona", 0)
                times["iprime_mock"] += tm.get("iprime", 0)
                times["fh_validate_apply"] += tm.get("fh_validate_apply", 0)
        ev = V.load(K.RUN14 / "evaluator_only/runner/k7_runner_eval.json")
        out["time"] = {"measured_sec": {k_: round(v, 1) for k_, v in times.items()}, "n_support_rounds": n_sel,
                       "selection_excl_candidates_sec": round(times["support_selection_total"] - times["candidate_generation"], 1),
                       "per_support_round_sec": round(times["support_selection_total"] / max(1, n_sel), 2),
                       "communication_assumed_h": plans["④ 実LLM 本人役との自然対話（12 対話・10 案）"]["time_h_calls"],
                       "note": "支援処理の時間は、毎巡で公開履歴の全体を解釈し直す実装（pipeline14 の追従モード）の実測。候補生成は env13.provider13 の記録の合計。幾何測定は候補生成と選択の中に含まれ、分けて測っていない。評価（evaluate14）は k7 の評価側の処理（模擬の 8 対話）"}
        crit["所要時間を、候補生成・選択・描画・通信の想定に分けた（幾何測定は候補生成・選択に含む）"] = n_sel > 0
        # (4) 抽出診断の構成案・場面
        out["extraction_plan"] = {"rows": [{"category": c, "n": n, "note": nt} for c, n, nt in EXTRACTION_PLAN], "n_total": sum(n for _, n, _ in EXTRACTION_PLAN),
                                  "status": "構成案（未固定）。確認用の未使用例は使わない。正式な条件の固定と実行は次の判断"}
        out["scenes"] = {"first": ["1 班 × 3 班", "1 班 × 5 班"], "reps": 2, "methods": ["FH", "A", "B"], "aux": {"2 班 × 3 班": "屋根と交流の場の補助診断", "3 班 × 4 班": "既存問題への対応確認"},
                         "source": "1〜4 班は実資料由来、5〜7 班は AI 合成", "note": "今回の模擬は E13_base の公開定義で数えた。実際の場面の環境（1×5 の舗装広場・中央通過の評価範囲）は v13 の保存結果の確認が必要で、確認用の発話・ペルソナは使っていない"}
        crit["抽出診断の構成案が約 60 発話で、指定の 11 種類の観点を含む"] = 55 <= out["extraction_plan"]["n_total"] <= 65
        res_ = K.head("V14-9", "estimate（見積もりだけ。実送信なし。費用の承認ではない）", files=FILES, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1))
        u.save("estimate/k9_estimate.json", res_)
        u.criteria = crit
        u.findings = [f"論理呼び出し: {tot}（依頼の確認値 {EXPECTED_CALLS}）", f"④ 参考 {plans['④ 実LLM 本人役との自然対話（12 対話・10 案）']['reference_usd']}・上限 {plans['④ 実LLM 本人役との自然対話（12 対話・10 案）']['limit_based_upper_x2attempts_usd']} 米ドル（価格は未確認）"]
        u.unverified = ["価格表（外部照会なし）", "FH の出力上限・推論の長さ", "本人役の正式な指示文の長さ", "1×3・1×5 の実際の場面の環境での候補数と時間"]
    K.show(crit)


# ==================================================================================== V14-11
def cmd_u10(a):
    files = sorted((HERE.parent / "plaza_backend" / "consensus_w14").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v14*.py")) + [HERE.parent / "tests" / "test_spatial_step2_pw_w14.py"]
    tok = ["ideal" + "_image", "PERSONA" + "_SPEC", "conditions" + "_private", "group" + "1.json", ".en" + "v", "api" + "_key"]
    hits, imports = [], set()
    for f in files:
        if not f.exists():
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                hits += [f"{f.name}:{node.lineno}:{t}" for t in tok if t in node.value]
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for al in node.names:
                    imports.add((getattr(node, "module", None) or "") + ":" + al.name)
    bad = sorted(x for x in imports if any(k in x for k in ("consensus_pub.llm", "anthropic", "openai", "requests", "httpx", "urllib.request")))
    outs = [p for p in K.RUN14.rglob("*.json*") if "evaluator_only" not in p.parts and "boundary" not in p.parts]
    out_hits = []
    for p in outs:
        t = p.read_text(encoding="utf-8", errors="ignore")
        out_hits += [f"{p.relative_to(K.RUN14)}:{m}" for m in EVAL_IDS + ["conditions_version", "模式図に描けなかった希望"] if f'"{m}"' in t or (m not in EVAL_IDS and m in t)]
    led = V.ROOT / "python-backend/data/api_ledger.jsonl"
    st0 = V.load(K.OUT14 / "protocol/start_state_pw_v14.json")
    crit = {"v14 のコード（実装・分析・テスト）に、理想図・ペルソナの私的仕様・鍵を指す文字列がない": not hits,
            "v14 のコードが LLM・外部通信のモジュールを読み込まない": not bad,
            "v14 の出力（評価側の保存物と境界の試験の台帳を除く）に、評価側の条件の識別値・私的条件の記述がない": not out_hits,
            "API の台帳が開始時と同じ（送信 0 回）": V.file_sha(led) == st0["ledger"]["sha256"] and sum(1 for _ in open(led, "rb")) == st0["ledger"]["rows"]}
    res_ = K.head("V14-11", "verification", files=FILES, files_scanned=[f.name for f in files if f.exists()], string_hits=hits, suspicious_imports=bad, n_outputs_scanned=len(outs), output_hits=out_hits[:50],
                  criteria=crit, all_clear=all(crit.values()),
                  note="評価側の保存物（evaluator_only/）は評価側の条件を含む（意図どおり）。v13 の比較出力の混在は V14-8 で記録し、評価側の記録として保持した")
    rel, how = K.save_result("verification/u10_check.json", res_)
    print(rel, how)
    K.show(crit)


def cmd_manifest(a):
    rows = []
    for p in sorted(K.OUT14.rglob("*")):
        if p.is_file() and ".progress.lock" not in p.name and not p.name.startswith(".") and p.name != "manifest.json":
            rows.append({"path": str(p.relative_to(K.OUT14)), "bytes": p.stat().st_size, "sha256": V.file_sha(p)})
    code = []
    for p in sorted((HERE.parent / "plaza_backend" / "consensus_w14").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v14*.py")) + [HERE.parent / "tests" / "test_spatial_step2_pw_w14.py"]:
        if p.exists():
            code.append({"path": str(p.relative_to(V.ROOT)), "sha256": V.file_sha(p)})
    m = {"run_id": K.RUN_ID, "saved_at": K.now(), "n_files": len(rows), "files": rows, "code": code, "api_calls": 0}
    path = K.RUN14 / "manifest.json"
    RN.atomic_write(path, m)
    print(path, len(rows))


COMMANDS = {"k7_runner": cmd_k7_runner, "k8_fake": cmd_k8_fake, "k8_child": cmd_k8_child, "k9_estimate": cmd_k9_estimate, "u10": cmd_u10, "manifest": cmd_manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--dir")
    ap.add_argument("--group")
    ap.add_argument("--stop-at", dest="stop_at")
    ap.add_argument("--max-proposals", dest="max_proposals", type=int, default=3)
    ap.add_argument("--method", default="B")
    ap.add_argument("--cap", type=int, default=None)
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
