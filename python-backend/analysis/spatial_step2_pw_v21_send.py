"""pw-dev-v21: 実行処理・偽通信・停止・再開（依頼【7】。V21-7）と、実 LLM 自然対話の条件案・見積り（依頼【8】。V21-8）。研究 API・実送信口・実台帳は使わない。

  send … 採用候補の公開環境（env21 の CS2）で、本人役の資料（persona21）・公開履歴・画像 2 枚の実物・数量・モデル・指示文を含む最終送信予定本文を作り、
         承認つきの実行処理（transport21 の Transport21・Gate21）を、偽の送信口（FakePort21）と隔離した模擬台帳だけで通す。
           G: FH・B の実際の処理（FH は模擬の応答を fh21 で検証・適用、B は support21＝pipeline21・CS2 の候補生成・選択・適用）。全体と、適用の後の中断と再開
           S: 代用の支援処理（選択の中身は見ない）での、8 対話の通算・中断と再開 5 種・課金不明・試行の上限・費用停止の規則 A と B
           A: 承認の照合の違反対照（承認なし・指示文／モデル／図の変更・別の実行 ID・古い承認・台帳の別の行・台帳の改変・実の承認・実台帳のパス）
           U: 応答の再利用（指示文・モデルを変えると再利用しない）
  plan … 接続確認・予備実験・本比較の条件と見積り（実行しない）
  child … 中断の確認用の子プロセス
私的資料（本人役の資料の文・研究用の図）は子プロセスの中で読み、本文の中にだけ置く。保存するのはハッシュ・大きさ・件数だけ。
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ
import spatial_step2_pw_v21 as M  # noqa: E402
import spatial_step2_pw_v21_env as EN  # noqa: E402
import spatial_step2_pw_v21_persona as PS  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import send17 as S17  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w21 import fh21 as FH21  # noqa: E402
from plaza_backend.consensus_w21 import persona21 as P21  # noqa: E402
from plaza_backend.consensus_w21 import send21 as SD21  # noqa: E402
from plaza_backend.consensus_w21 import transport21 as T21  # noqa: E402
from plaza_backend.consensus_w21 import zoning21 as Z21  # noqa: E402

R18, R19 = EN.R18, EN.R19
V = M.V
FILES_S = M.FILES + (__file__, EN.__file__, PS.__file__)
IMPL_S = ("python-backend/analysis/spatial_step2_pw_v21_send.py", "python-backend/analysis/spatial_step2_pw_v21_env.py", "python-backend/plaza_backend/consensus_w21/transport21.py", "python-backend/plaza_backend/consensus_w21/send21.py",
          "python-backend/plaza_backend/consensus_w21/fh21.py")
TMP7 = M.TMP / "v7_send"
SCENES = {"N1x3_r1": ("early", (1, 3)), "N1x3_r2": ("req4", (1, 3)), "N1x5_r1": ("early", (1, 5)), "N1x5_r2": ("exact4", (1, 5))}
BUDGET0 = R19.BUDGET0
REAL_LEDGER = M.ROOT / "python-backend" / "data" / "api_ledger.jsonl"
RUN_ID = T21.FAKE_RUN_PREFIX + "v21-pilot-check"


def _sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


def _rows(p):
    p = Path(p)
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []


def saved_specs():
    sp = {g: V.load(M.PERSONA_PROT / f"persona_spec_g{g}.json") for g in PS.GROUPS}
    sp["control"] = V.load(M.PERSONA_PROT / "persona_spec_control.json")
    return sp


def saved_figs():
    out = {}
    for key, name in [(g, f"zoning_g{g}.png") for g in PS.GROUPS] + [("control", "zoning_control.png")]:
        p = PS.FIG_DIR / name
        b = p.read_bytes()
        out[key] = {"sha256": _sha(b), "path": M.rel_root(p), "bytes": len(b)}
    return out


def conditions_of(E, model_cfg=None, prompt=None, max_proposals=10, methods=("FH", "B"), figs=None):
    """実行条件（設計のハッシュの材料）。モデル・指示文・研究用の図・環境・方式・上限。"""
    figs = figs or saved_figs()
    mc = model_cfg or RN19.MODEL_CFG19
    return {"model_cfg": {r: dict(mc[r]) for r in ("P", "I", "FH")}, "system_sha": {"P": _sha(prompt if prompt is not None else P21.PERSONA_PROMPT21)[:16], "I": _sha(IP16.SYSTEM_PROMPT16)[:16], "FH": _sha(FH13.CONTRACT)[:16]},
            "persona_version": P21.PERSONA21_VERSION, "iprime_version": IP16.IPRIME16_VERSION, "figure_shas": sorted(figs[g]["sha256"] for g in PS.GROUPS), "env_key": E["env_key"], "cs": E["cs"], "methods": list(methods),
            "max_proposals": max_proposals, "max_consecutive_no_layout": 2, "max_transport_attempts_per_call": 2, "prices": {"in": BUDGET0["price_in"], "out": BUDGET0["price_out"]}, "image_tokens_bound": RN19.IMAGE_TOKENS19}


def seed_ledger(path):
    """実台帳と同じ形式の、隔離した模擬台帳（承認の時点の行＝人工の 3 行）。実台帳は読まない・書かない。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with open(path, "w", encoding="utf-8") as f:
            for i in range(3):
                f.write(json.dumps({"run_id": f"synthetic-earlier-run-{i}", "attempt_id": f"synthetic:{i}", "status": "ok", "cost_usd": 0.01 * (i + 1), "cost_reserved_usd": 0.0, "ledger_kind": "isolated_mock_baseline"}, ensure_ascii=False) + "\n")
    return path


def make_gate(run_dir, opts, E, dialogues):
    """設計・承認記録（模擬）・隔離した模擬台帳から Gate21 を作る。opts の approval_* は違反対照。"""
    led = seed_ledger(Path(run_dir) / "ledgers" / "isolated_real_format.jsonl")
    caps = {"approved_usd": float(opts.get("approved_usd", 30.0)), "max_attempts": int(opts.get("design_max_attempts", 600)), "max_billing_unknown": int(opts.get("max_billing_unknown", 2)),
            "per_call_output_cap": {r: RN19.MODEL_CFG19[r]["max_completion_tokens"] for r in ("P", "I", "FH")}, "max_transport_attempts_per_call": 2}
    design = T21.design21(opts.get("unit", "pilot"), RUN_ID, conditions_of(E, max_proposals=opts.get("design_max_proposals", 10)), caps, opts.get("budget_rule", "A"), dialogues)
    ap_p = Path(run_dir) / "approval_mock.json"
    if ap_p.exists():
        approval = V.load(ap_p)
    else:
        st = S17.prefix_state(led, 3)
        approval = {"approved_usd": caps["approved_usd"], "approved_by": "mock（無送信の確認用の模擬の承認。実の承認ではない）", "approved_at": M.now(), "quote": "mock", "run_id": RUN_ID, "unit": design["unit"], "design_sha256": design["design_sha256"],
                    "ledger_at_approval_usd": st["usd"], "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": caps["max_attempts"], "max_billing_unknown": caps["max_billing_unknown"],
                    "budget_rule": design["budget_rule"], "mock": True}
        V.jdump(ap_p, approval)
    v = opts.get("violation")
    run_id = RUN_ID
    if v == "no_approval":
        approval = None
    elif v == "other_run_id":
        run_id = T21.FAKE_RUN_PREFIX + "another-run"
    elif v == "old_approval":                                       # 古い設計（提案の上限が違う）への承認を、今の設計に使う
        old = T21.design21(design["unit"], RUN_ID, conditions_of(E, max_proposals=8), caps, design["budget_rule"], dialogues)
        approval = dict(approval, design_sha256=old["design_sha256"])
    elif v == "real_approval":
        approval = dict(approval, mock=False)
    elif v == "ledger_foreign_row":
        with open(led, "a", encoding="utf-8") as f:
            f.write(json.dumps({"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.5}) + "\n")
    elif v == "ledger_baseline_changed":
        ls = led.read_text(encoding="utf-8").splitlines()
        r0 = json.loads(ls[0])
        r0["cost_usd"] = 9.99
        led.write_text("\n".join([json.dumps(r0, ensure_ascii=False)] + ls[1:]) + "\n", encoding="utf-8")
    return T21.Gate21(design, approval, run_id, led, real_ledger_path=REAL_LEDGER), design, run_id


def stub_support21(E):
    """速い代用の支援処理（選択の中身は見ない）: 模擬の FH と同じ『空いている置き場にベンチを 1 台足す』操作を、公開環境で検証・適用する。"""
    fh = FH21.make_fh21(E["sc"])
    good = R19.fh_mock19()

    def f(utts, outs, fails, props, alog, k, method, nid, carry=None):
        valid = [p for p in props if p.get("valid") and p.get("state")]
        base_state = valid[-1]["state"] if valid else E["st0"]
        base_pid = valid[-1]["proposal_id"] if valid else "P000"
        body = FH13.public_input(E["sc"], base_state, [], [{"proposal_id": p["proposal_id"]} for p in props], k, base_pid, base_pid if valid else None)
        r = fh(base_state, good(body, 1)["text"], nid, base_pid, [E["st0"]] + [p["state"] for p in valid])
        r.pop("reason", None)
        return dict(r, provenance={"support": "stub21（選択の中身は見ない）"})
    return f


def run_group21(args):
    """一つの場面・反復の方式を、同じ試行の記録（と模擬台帳）で順に動かす。"""
    group, methods, run_dir, opts = args
    run_dir = Path(run_dir)
    t0 = time.time()
    E = EN.env21("CS2")
    script_key, pair = SCENES.get(group, ("early", (1, 3)))
    script_key = opts.get("script", script_key)
    sp, figs = saved_specs(), saved_figs()
    private, owner = PS.privates(pair, sp, figs)
    store = {figs[k]["sha256"]: (M.ROOT / figs[k]["path"]).read_bytes() for k in figs}
    research = [figs[g]["sha256"] for g in PS.GROUPS]
    model_cfg, prompt = None, None
    v = opts.get("violation")
    if v == "prompt_changed" or opts.get("prompt_suffix"):
        prompt = P21.PERSONA_PROMPT21 + (opts.get("prompt_suffix") or "\n（指示文を変えた対照）")
    if v == "model_changed" or opts.get("model_p"):
        model_cfg = copy.deepcopy(RN19.MODEL_CFG19)
        model_cfg["P"]["model"] = opts.get("model_p") or "another-model"
    for role_, key_ in (("I", "model_i"), ("FH", "model_fh")):
        if opts.get(key_):
            model_cfg = model_cfg or copy.deepcopy(RN19.MODEL_CFG19)
            model_cfg[role_]["model"] = opts[key_]
    if v == "figure_changed":                                        # 設計にない図（対照用の図）を本人の図にする。図の一覧には入れておく（境界の検査ではなく設計の照合で止まることを見る）
        private["X"] = dict(private["X"], figure_sha256=figs["control"]["sha256"])
        owner = {figs["control"]["sha256"]: "X", figs[pair[1]]["sha256"]: "Y"}
        research = research + [figs["control"]["sha256"]]
    gate, design, run_id = (None, None, opts.get("run_id") or RUN_ID)
    if opts.get("gate", True):
        gate, design, run_id = make_gate(run_dir, opts, E, opts.get("design_dialogues") or list(SCENES))
    ledger = RL13.TempLedger(run_dir / "ledgers" / "journal.jsonl")
    budget = dict(BUDGET0, cap_usd=opts.get("cap_usd", float(opts.get("approved_usd", 30.0)) if opts.get("gate", True) else None))       # 承認つきの実行では、停止上限＝承認額（設計と違えば送らない）
    T_ = T21.Transport21(ledger, PS.markers_for(pair, sp), store.get, owner, research_figure_shas=research, original_figure_shas=PS.original_figure_shas(), eval_markers=PS.eval_markers() + ["EV" + "21-m-"],
                         final_log=run_dir / "final_bodies" / "final_log.jsonl", port=T21.FakePort21(run_dir / "final_bodies" / "port_log.jsonl"), prompt=prompt, gate=gate, budget_rule=opts.get("budget_rule", "A"), run_id=run_id,
                         max_attempts=2, cap=opts.get("cap"), budget=budget, max_billing_unknown=opts.get("max_billing_unknown", 2), crash=opts.get("crash"), model_cfg=model_cfg)
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{group}.jsonl")
    out = {"group": group, "script": script_key, "methods": {}, "reconcile": T_.reconcile_note}
    scripts = dict(R19.SCRIPTS19)
    for m in methods:
        keep = []
        sup = EN.support21(E, keep=keep) if (opts.get("support") == "real" and m != "FH") else stub_support21(E)
        resp = {"P": rec.wrap("P", R18.persona_mock18(scripts[script_key])), "I": rec.wrap("I", R18.iprime_mock18(R19.textmap19(), opts.get("bu_text"))), "FH": rec.wrap("FH", R19.fh_mock19(opts.get("fh_plan")))}
        extra = opts.get("scene_extra")
        if opts.get("violation") == "other_sentence":
            extra = sp[5]["sentences"][1]["text"]
        # PH21-7: 実行条件（全ての役割のモデル・出力上限・指示文・本人の図）の署名を、対話の条件の名前に入れる。適用済みの提案の再利用の鍵（runner20 の apply_key）と応答の再利用の鍵の両方が、条件を変えると変わる
        cond_sig = _sha(J({"c": conditions_of(E, model_cfg=model_cfg, prompt=prompt, max_proposals=opts.get("max_proposals", 10), figs=figs), "figures_sent": sorted(owner)}))[:12]
        cfg = EN.make_cfg21(E, group, m, run_dir, rec, resp, private, sup, max_proposals=opts.get("max_proposals", 10), stop_at=opts.get("stop_at") if opts.get("stop_method", m) == m else None,
                            condition="v21-real-input-equivalent-fake" + ("" if opts.get("no_cond_sig") else f"|cfg:{cond_sig}"), scene_extra=extra)
        R = RN20.Runner20(cfg, T_)
        try:
            s = R.run()
            out["methods"][m] = {"terminated": s["terminated"], "n_proposals": len(s["proposals"]), "classes": [a["class"] for a in s["attempt_log"]], "n_utterances": len(s["utterances"]), "support_sec": [k_["sec"] for k_ in keep],
                                 "state_keys": [p.get("state_key") for p in s["proposals"]]}
        except RL13.BoundaryStop as e:
            out["methods"][m] = {"terminated": {"reason": "boundary_stop", "detail": str(e)[:160]}, "n_proposals": len(R.state["proposals"])}
        if (R.state.get("terminated") or {}).get("reason") in ("billing_unknown_limit", "cap_reached", "budget_cap_reached", "approval_stop"):
            out["stopped_by"] = R.state["terminated"]["reason"]
            break
    out["sec"] = round(time.time() - t0, 1)
    out["spent_usd"], out["reserved_total_usd"], out["n_attempts"], out["billing_unknown_total"] = T_.spent_usd(), T_.reserved_total_usd(), T_.n_attempts(), T_.billing_unknown_total()
    return group, out


def campaign(run_dir, opts):
    run_dir = Path(run_dir)
    out = {"groups": {}, "stopped_by": None, "not_started": []}
    for g in opts.get("groups") or list(SCENES):
        if out["stopped_by"]:
            out["not_started"].append(g)
            continue
        o = dict(opts)
        if opts.get("stop_group") not in (None, g):
            o.pop("stop_at", None)
            o.pop("crash", None)
        _, r = run_group21((g, opts.get("methods") or ["FH", "B"], str(run_dir), o))
        out["groups"][g] = r
        if r.get("stopped_by") or r.get("billing_unknown_total", 0) >= opts.get("max_billing_unknown", 2):
            out["stopped_by"] = r.get("stopped_by") or "billing_unknown_limit"
    return out


def child_main(argv):
    run_dir, opts = argv[0], json.loads(argv[1])
    try:
        out = campaign(run_dir, opts)
    except T21.NotConnected21 as e:
        out = {"not_connected": str(e)[:200]}
    Path(run_dir).mkdir(parents=True, exist_ok=True)
    (Path(run_dir) / "campaign_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def child(run_dir, opts):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "child", str(run_dir), json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    return p.returncode, "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-500:] or None


# 事例: (名前, opts, 1 回目の戻り値の期待〔None＝正常終了〕)。G＝実際の FH・B の処理、S＝代用の支援処理、A＝承認の照合の違反対照、U＝再利用、V＝境界の違反対照
ONE = {"groups": ["N1x3_r1"]}
CASES = [
    ("G1_real_full", dict(ONE, support="real"), None),
    ("G2_real_resume_after_apply", dict(ONE, support="real", stop_at="round0:applied_before_state_append", stop_method="B"), 19),
    ("S1_stub_full_8", {}, None),
    ("S2_resume_after_save", dict(ONE, stop_at="round1:P:X", stop_method="B"), 17),
    ("S3_resume_settled_before_save", dict(ONE, stop_at="before:round1:P:X", stop_method="B"), 18),
    ("S4_after_reserve", dict(ONE, crash={"point": "after_reserve", "role": "P", "nth": 7}), 21),
    ("S5_after_response_before_journal", dict(ONE, crash={"point": "after_response_before_ledger", "role": "I", "nth": 5}), 22),
    ("S6_after_journal_before_gate_ledger", dict(ONE, crash={"point": "after_journal_before_ledger", "role": "P", "nth": 7}), 24),
    ("S7_billing_unknown", {"bu_text": "__OPEN_X__"}, None),
    ("S8_attempt_cap_by_design", {"design_max_attempts": 12}, None),
    ("S9_budget_rule_A", {"cap_usd": 1.2, "budget_rule": "A", "approved_usd": 1.2}, None),
    ("S10_budget_rule_B", {"cap_usd": 1.2, "budget_rule": "B", "approved_usd": 1.2}, None),
    ("A1_no_approval", dict(ONE, violation="no_approval"), None),
    ("A2_prompt_changed", dict(ONE, violation="prompt_changed"), None),
    ("A3_model_changed", dict(ONE, violation="model_changed"), None),
    ("A4_figure_changed", dict(ONE, violation="figure_changed"), None),
    ("A5_other_run_id", dict(ONE, violation="other_run_id"), None),
    ("A6_old_approval", dict(ONE, violation="old_approval"), None),
    ("A7_ledger_foreign_row", dict(ONE, violation="ledger_foreign_row"), None),
    ("A8_ledger_baseline_changed", dict(ONE, violation="ledger_baseline_changed"), None),
    ("A9_real_approval_in_fake_run", dict(ONE, violation="real_approval"), None),
    ("A10_dialogue_not_in_design", dict(ONE, design_dialogues=["N1x5_r1"]), None),
    ("V1_other_sentence_in_public", dict(ONE, violation="other_sentence"), None),
]
APPROVAL_CASES = [c[0] for c in CASES if c[0].startswith("A")]
COND = {
    "request": "【7】（IMP-05・RES-08）",
    "purpose": "採用候補の環境（CS2）で FH・B の実際の処理を使い、最終送信予定本文から適用・再開・評価までを無送信で通す。承認つきの実行処理と台帳の帰属の照合への接続を、偽の送信口と隔離した模擬台帳だけで確かめる。条件を変えた時の応答の再利用・旧承認の流用がないことを確かめる",
    "materials": {"bodies": "本人役: PERSONA_PROMPT21・private（見出し・区分つきの説明・必要条件の欄・図の凡例）・public（場面の説明・発話・提案・数量・物体）・画像 1（研究用ゾーニング図の実物）・画像 2（公開配置図の実物）。I′・FH は画像なし",
                  "transport": "transport21.Transport21（再利用の鍵に最終送信予定本文の署名）・Gate21（設計と承認記録・実行 ID・台帳の帰属・本文と設計の照合）・FakePort21（ハッシュだけを記録）。実送信口は接続していない（mode=real は止まる）",
                  "ledgers": "試行の記録（journal.jsonl）と、実台帳と同じ形式の隔離した模擬台帳（isolated_real_format.jsonl。承認の時点の行は人工の 3 行）。実台帳は読まず・書かず、パスが同じなら Gate21 が止める",
                  "approval": "模擬の承認記録（mock=True。無送信の確認用）。実の承認は作らない・使わない", "support": "G は実際の処理（B: support21・pipeline21・CS2。FH: 模擬の応答を fh21 で検証・適用）。S・A・V は代用の支援処理（選択の中身は見ない）"},
    "budget_rules": dict(T21.BUDGET_RULES21, first_candidate="A", f6_note="v20 の F6 の不合格（PH20-7）は保持する。A は精算が予約より小さい分だけ予約額の累計が上限を超えうる。B はより保守的で、早く止まる"),
    "cases": {c[0]: {"expected_returncode": c[2], "opts": {k: v for k, v in c[1].items() if k not in ("bu_text",)}} for c in CASES},
    "extra_controls": ["U1 指示文を変えた再実行で、本人役の呼び出しを再利用しない（v18〜v20 の鍵では同じ鍵になることを関数で示す）", "U2 モデルを変えた再実行で、本人役の呼び出しを再利用しない", "N1 Gate21 が実台帳のパスを書き込み先として受け取らない", "N2 mode=real の照合は接続していない（止まる）"],
    "criteria": ["T1 G1: FH・B の実際の処理の 2 対話が終了し、全ての最終送信予定本文の境界の検査が正常。予約・偽の送信口の受け取り・模擬台帳の行が試行ごとに 1 対 1 で、本文のハッシュが同じ",
                 "T2 G1: 初発の本人役の呼び出しは方式の間で再利用され（同じ署名）、I′ の解釈は FH に渡らない。FH の本文に I′ の解釈・人物別記録・重み・採点・評価の語がない",
                 "T3 G2: B の適用の後・状態の保存の前で中断 → 再開で、提案の配置の鍵・終了が G1 と同じ。同じ試行の送り直し・模擬台帳の重複の行がない",
                 "T4 G1 の対話の評価まで: 終了の再計算が記録と同じ。必要条件のない本人役は no_conditions。評価側の参考項目の判定を人物ごとに保存した",
                 "T5 S1: 8 対話の通算で、予約・受け取り・模擬台帳の行が 1 対 1。台帳の帰属の照合が全ての試行の前で通る", "T6 S2・S3: 状態の保存の後／精算と保存の間の中断から再開して、結果と受け取りの総数が中断なしと同じ",
                 "T7 S4・S5: 予約の後／応答の後・記録の前の中断は、再開で送り直さず課金不明として留保する（模擬台帳にも留保の行）", "T8 S6: 試行の記録の後・模擬台帳の前の中断は、再開の最初に欠けた行を補い、重複がなく、帰属の照合が通る",
                 "T9 S7・S8: 課金不明の通算 2 回・設計の試行の上限で止まり、以後の対話を始めない", "T10 S9・S10: 費用停止の規則 A・B がそれぞれの不変条件を全ての予約で満たし、B は A 以下の試行数で止まる",
                 "T11 承認の照合の違反対照 10 件が全て送信の前に止まる（その呼び出しの受け取り 0）", "T12 U1・U2: 指示文・モデルを変えると本人役の応答を再利用しない。旧い鍵では同じ鍵になることを確かめる",
                 "T13 V1 が境界の検査で送信の前に止まる。N1・N2: 実台帳のパス・実送信の照合は止まる", "T14 保存物（状態・記録・台帳）に私的資料の文・研究用の図の写し・評価側の識別値がない。実際の API 台帳は開始時と同じ"],
    "not_claimed": "偽の送信口と模擬台帳での確認。実送信口への接続・実の承認・実費用・実 LLM の応答は未確認（実送信口の部品は v21 に置いていない）",
}


def _case(name, opts, expect):
    rd = TMP7 / name
    if rd.exists():
        shutil.rmtree(rd)
    o = dict(opts)
    if o.get("bu_text") == "__OPEN_X__":
        o["bu_text"] = R18.OPEN["X"]["text"]
    rc1, err1 = child(rd, o)
    runs = [{"run": 1, "returncode": rc1, "stderr_tail": err1 if rc1 not in (0, expect) else None}]
    mid = {"port": len(_rows(rd / "final_bodies" / "port_log.jsonl")), "journal": len(_rows(rd / "ledgers" / "journal.jsonl")), "gate": len(_rows(rd / "ledgers" / "isolated_real_format.jsonl"))}
    if expect is not None and rc1 == expect:
        o2 = {k: v for k, v in o.items() if k not in ("stop_at", "crash", "stop_method", "stop_group")}
        rc2, err2 = child(rd, o2)
        runs.append({"run": 2, "returncode": rc2, "stderr_tail": err2 if rc2 else None})
    return name, {"runs": runs, "mid": mid, "dir": str(rd)}


def summarize(rd, run_id=RUN_ID):
    rd = Path(rd)
    j = _rows(rd / "ledgers" / "journal.jsonl")
    g = _rows(rd / "ledgers" / "isolated_real_format.jsonl")
    port = _rows(rd / "final_bodies" / "port_log.jsonl")
    fin = _rows(rd / "final_bodies" / "final_log.jsonl")
    res = V.load(rd / "campaign_result.json") if (rd / "campaign_result.json").exists() else {}
    reserved = [r for r in j if r.get("status") == "reserved"]
    pk = {(r["call_id"], r["attempt"]): r for r in port}
    gk = Counter(r.get("attempt_id") for r in g if r.get("run_id") == run_id)
    fin_by = {}
    for r in fin:
        fin_by.setdefault(r["call_id"], set()).add(r["final_sha"])
    settled = [r for r in j if r.get("status") in T21.SETTLED]
    bu = [r for r in j if r.get("status") == "billing_unknown"]
    return {"result": res, "by_status": dict(Counter(r.get("status") for r in j)), "n_reserved": len(reserved), "n_port": len(port), "n_gate_rows_run": sum(gk.values()), "gate_duplicates": sum(1 for v in gk.values() if v > 1),
            "reserved_all_received_same_sha": all((r["call_id"], r["attempt"]) in pk and pk[(r["call_id"], r["attempt"])]["sha"] == r.get("final_sha") for r in reserved if not any(b["call_id"] == r["call_id"] and b["attempt"] == r["attempt"] and b.get("why") for b in bu)),
            "port_without_reservation": sum(1 for k in pk if not any(r["call_id"] == k[0] and r["attempt"] == k[1] for r in reserved)), "final_sha_stable_per_call": all(len(v) == 1 for v in fin_by.values()),
            "gate_matches_settled_and_held": sorted(gk) == sorted({f"{r['call_id']}:{r['attempt']}" for r in settled + bu}), "n_final_records": len(fin), "all_scans_ok": all(r["scan"]["ok"] for r in fin),
            "by_role_reserved": dict(Counter(r.get("role") for r in reserved)), "n_replayed": sum(1 for r in j if r.get("status") == "replayed"), "n_reuse_rejected": sum(1 for r in j if r.get("status") == "reuse_rejected"),
            "approval_stop": [{"role": r.get("role"), "why": r.get("why")} for r in j if r.get("status") == "approval_stop"], "stopped_before_call": [r.get("boundary") for r in j if r.get("status") == "stopped_before_call"],
            "run_ids": sorted({str(r.get("run_id")) for r in j if r.get("run_id")}), "spent_usd": round(sum(float(r.get("settled_usd") or 0) + float(r.get("held_usd") or 0) for r in j), 6), "reserved_total_usd": round(sum(float(r.get("reserved_usd") or 0) for r in reserved), 6),
            "persona_images": sorted({(m_["size"][0], m_["size"][1], m_["bytes"]) for r in fin if r["role"] == "P" for m_ in r["images"]}), "persona_system_sha": sorted({r["system_sha"] for r in fin if r["role"] == "P"}),
            "bounds": {ro: [r["input_tokens_bound"] for r in fin if r["role"] == ro] for ro in ("P", "I", "FH")}, "request_bytes_max": max([r.get("request_bytes") or 0 for r in fin], default=0)}


def budget_invariants(rd, rule, cap):
    j = _rows(Path(rd) / "ledgers" / "journal.jsonl")
    spent = held = res_total = 0.0
    ok, n = True, 0
    for r in j:
        if r.get("status") == "reserved":
            n += 1
            used = (spent + held) if rule == "A" else res_total
            ok &= used + float(r["reserved_usd"]) <= cap + 1e-9
            res_total += float(r["reserved_usd"])
        spent += float(r.get("settled_usd") or 0)
        held += float(r.get("held_usd") or 0)
    stop = next((r for r in j if r.get("status") == "budget_cap_reached"), None)
    return {"rule": rule, "cap_usd": cap, "n_reserved": n, "invariant_ok": bool(ok), "spent_usd": round(spent + held, 6), "reserved_total_usd": round(res_total, 6), "stopped": bool(stop),
            "stop_row": {k: stop.get(k) for k in ("budget_rule", "spent_usd", "reserved_total_usd", "next_worst_case_usd", "cap_usd")} if stop else None}


def reuse_controls():
    """指示文・モデルを変えた再実行（承認の照合なし・代用の支援処理・FH だけ）。"""
    out = {}
    for name, change in (("U1_prompt_changed", {"prompt_suffix": "\n（指示文を変えた再実行）"}), ("U2_model_changed", {"model_p": "another-model"})):
        rd = TMP7 / name
        if rd.exists():
            shutil.rmtree(rd)
        base = {"groups": ["N1x3_r1"], "methods": ["FH"], "gate": False}
        child(rd, base)
        n1 = len(_rows(rd / "final_bodies" / "port_log.jsonl"))
        j1 = _rows(rd / "ledgers" / "journal.jsonl")
        for p in (rd / "states").glob("*_state.json"):
            p.unlink()                                             # 状態を消して、同じ試行の記録の上で最初からやり直す（再利用の判定だけを見る）
        child(rd, dict(base, **change))
        j = _rows(rd / "ledgers" / "journal.jsonl")[len(j1):]
        port = _rows(rd / "final_bodies" / "port_log.jsonl")[n1:]
        byr = lambda st, ro: sum(1 for r in j if r.get("status") == st and r.get("role") == ro)  # noqa: E731
        out[name] = {"first_run_port": n1, "second_run": {"P_replayed": byr("replayed", "P"), "P_reuse_rejected": byr("reuse_rejected", "P"), "P_reserved": byr("reserved", "P"), "FH_replayed": byr("replayed", "FH"), "FH_reserved": byr("reserved", "FH"),
                                                         "port_P": sum(1 for r in port if r["role"] == "P")}}
    # 旧い鍵（v18〜v20: 本文と対話の条件だけ）では、指示文・モデルを変えても同じ鍵になる
    meta = {"impl": "x", "condition": "c", "env_key": "e", "permission": "p", "role": "P", "dialogue": "d", "method": "m", "history_sha": "h", "base_layout_key": "b"}
    old_same = RL13.reuse_key(meta, "input") == RL13.reuse_key(meta, "input")
    new_diff = RL13.reuse_key(dict(meta, condition="c|req:aaaa"), "input") != RL13.reuse_key(dict(meta, condition="c|req:bbbb"), "input")
    out["key_rule"] = {"old_key_ignores_prompt_and_model": old_same, "new_key_changes_with_request_signature": new_diff}
    return out


def not_connected_controls():
    E = EN.env21("CS2")
    d = T21.design21("pilot", RUN_ID, conditions_of(E), {"approved_usd": 1, "max_attempts": 1, "max_billing_unknown": 1}, "A", ["N1x3_r1"])
    out = {}
    try:
        T21.Gate21(d, None, RUN_ID, REAL_LEDGER, real_ledger_path=REAL_LEDGER)
        out["real_ledger_path_refused"] = False
    except T21.NotConnected21:
        out["real_ledger_path_refused"] = True
    try:
        T21.approval_problems21({}, RUN_ID, d, None, mode="real")
        out["real_mode_refused"] = False
    except T21.NotConnected21:
        out["real_mode_refused"] = True
    try:
        T21.Gate21(d, None, RUN_ID, TMP7 / "x.jsonl", mode="real")
        out["gate_real_mode_refused"] = False
    except T21.NotConnected21:
        out["gate_real_mode_refused"] = True

    class _P:
        kind = "real"
    try:
        T21.Transport21(RL13.TempLedger(TMP7 / "nc" / "j.jsonl"), {}, lambda s: None, {}, port=_P())
        out["non_fake_port_refused"] = False
    except T21.NotConnected21:
        out["non_fake_port_refused"] = True
    return out


def leak_scan(dirs):
    """保存物（状態・記録・台帳・最終本文の記録）に、私的資料の文・評価側の識別値・研究用の図の写しがないか。"""
    sp = saved_specs()
    marks = [m for g in PS.GROUPS for m in P21.private_markers21(sp[g])] + list(V.load(M.EVAL_PROT / "eval_reference_v21.json")["marker_ids"]) + ["EV" + "21-m-"]
    figs = {v["sha256"] for v in saved_figs().values()}
    hits, n = [], 0
    for d in dirs:
        for p in sorted(Path(d).rglob("*")):
            if not p.is_file():
                continue
            if p.suffix == ".png":
                n += 1
                if _sha(p.read_bytes()) in figs:
                    hits.append({"file": p.name, "kind": "research_figure_copy"})
            elif p.suffix in (".json", ".jsonl"):
                n += 1
                t = p.read_text(encoding="utf-8", errors="ignore")
                k = sum(1 for m in marks if m and m in t)
                if k:
                    hits.append({"file": str(p.relative_to(d)), "kind": "marker", "n": k})
    return {"n_files": n, "hits": hits[:10], "n_hits": len(hits)}


def evaluate_g1(rd):
    """G1 の対話の評価まで（終了の照合・受容・必要条件なし・参考項目の判定）。参考項目の詳細は評価側。"""
    E = EN.env21("CS2")
    ref = V.load(M.EVAL_PROT / "eval_reference_v21.json")["groups"]
    pair = SCENES["N1x3_r1"][1]
    out, detail = {}, {}
    for m in ("FH", "B"):
        s = json.loads((Path(rd) / "states" / f"N1x3_r1_{m}_state.json").read_text(encoding="utf-8"))
        pub = {"utterances": s["utterances"], "attempt_log": s["attempt_log"], "proposals": s["proposals"], "terminated": s["terminated"]}
        tc = A21.termination_check21(pub, EN.PERSONS)
        sa = A21.sufficiency_acceptance21(E["measurer"], [], pub, EN.PERSONS)
        last = next((p for p in reversed(s["proposals"]) if p.get("valid") and p.get("state")), None)
        rv = {}
        for person, g in zip(EN.PERSONS, pair):
            rows = A21.reference_eval21(E["measurer"], ref[str(g)], EV_strip(E["st0"]), EV_strip(last["state"])) if last else []
            detail[f"{m}|{person}"] = rows
            rv[person] = dict(Counter(r["result"] for r in rows))
        out[m] = {"termination_consistent": tc["consistent"], "terminated": (s["terminated"] or {}).get("reason"), "classes": {p: sa[p]["class"] for p in EN.PERSONS}, "acceptance": {p: sa[p]["acceptance_class"] for p in EN.PERSONS},
                  "reference_results": rv, "n_proposals": len(s["proposals"]), "state_keys": [p.get("state_key") for p in s["proposals"]], "iprime_records": len(s["iprime"]), "support_trace": len(s.get("support_trace") or {}),
                  "fh_inputs_have_no_internal_words": None}
    return out, detail


def EV_strip(st):
    return EN.EV20.CF.strip_variants(st)


def cmd_send(a):
    M.conditions("V21-7_send", COND)
    with M.Unit("V21-7_send", files=FILES_S, impl_files=IMPL_S, implemented="Transport21・Gate21・FakePort21（承認つきの実行処理への接続。偽の送信口と隔離した模擬台帳）と、CS2 での FH・B の実処理の偽通信") as u:
        from concurrent.futures import ThreadPoolExecutor
        crit, out = {}, {}
        TMP7.mkdir(parents=True, exist_ok=True)
        led0 = (sum(1 for ln in open(REAL_LEDGER, encoding="utf-8") if ln.strip()), V.file_sha(REAL_LEDGER))
        with ThreadPoolExecutor(max_workers=max(2, min(a.procs, 6))) as ex:
            res = dict(ex.map(lambda c: _case(*c), CASES))
        S = {n: summarize(v["dir"], T21.FAKE_RUN_PREFIX + "another-run" if n == "A5_other_run_id" else RUN_ID) for n, v in res.items()}
        rc = {n: [r["returncode"] for r in v["runs"]] for n, v in res.items()}
        term = lambda n: {g: {m: ((x.get("terminated") or {}).get("reason")) for m, x in v["methods"].items()} for g, v in (S[n]["result"].get("groups") or {}).items()}  # noqa: E731
        out["returncodes"] = rc
        # G1
        g1 = S["G1_real_full"]
        ev1, det1 = evaluate_g1(res["G1_real_full"]["dir"])
        u.save_eval("v7/v7_reference_eval_G1.json", M.head("V21-7_send", "reference_items_at_final_layout", FILES_S, rows=det1))
        fh_words = fh_body_words(res["G1_real_full"]["dir"])
        out["G1"] = {"terminated": term("G1_real_full"), "summary": {k: g1[k] for k in ("by_status", "n_reserved", "n_port", "n_gate_rows_run", "gate_duplicates", "reserved_all_received_same_sha", "port_without_reservation", "final_sha_stable_per_call",
                                                                                 "gate_matches_settled_and_held", "n_final_records", "all_scans_ok", "by_role_reserved", "n_replayed", "persona_images", "persona_system_sha", "request_bytes_max", "spent_usd", "reserved_total_usd")},
                     "evaluation": ev1, "fh_body": fh_words, "support_sec": ((g1["result"].get("groups") or {}).get("N1x3_r1") or {}).get("methods", {}).get("B", {}).get("support_sec")}
        crit[COND["criteria"][0]] = (rc["G1_real_full"] == [0] and all(v == "all_explicit_accept" for v in term("G1_real_full")["N1x3_r1"].values()) and g1["all_scans_ok"] and g1["n_reserved"] == g1["n_port"] == g1["n_gate_rows_run"] > 0
                                     and g1["reserved_all_received_same_sha"] and g1["port_without_reservation"] == 0 and g1["gate_duplicates"] == 0 and g1["gate_matches_settled_and_held"] and g1["persona_system_sha"] == [_sha(P21.PERSONA_PROMPT21)[:16]])
        crit[COND["criteria"][1]] = g1["n_replayed"] >= 2 and ev1["FH"]["iprime_records"] == 0 and ev1["FH"]["support_trace"] == 0 and ev1["B"]["iprime_records"] > 0 and fh_words["n_fh_calls"] > 0 and fh_words["n_with_internal_keys"] == 0
        g2 = S["G2_real_resume_after_apply"]
        out["G2"] = {"returncodes": rc["G2_real_resume_after_apply"], "terminated": term("G2_real_resume_after_apply"), "same_state_keys_as_G1": ((g2["result"].get("groups") or {}).get("N1x3_r1") or {}).get("methods", {}).get("B", {}).get("state_keys") == ev1["B"]["state_keys"],
                     "n_port": g2["n_port"], "n_port_G1": g1["n_port"], "gate_duplicates": g2["gate_duplicates"], "n_gate_rows_run": g2["n_gate_rows_run"], "reserved_all_received_same_sha": g2["reserved_all_received_same_sha"], "final_sha_stable_per_call": g2["final_sha_stable_per_call"],
                     "mid": res["G2_real_resume_after_apply"]["mid"]}
        crit[COND["criteria"][2]] = (rc["G2_real_resume_after_apply"] == [19, 0] and out["G2"]["same_state_keys_as_G1"] and term("G2_real_resume_after_apply") == term("G1_real_full") and g2["n_port"] == g1["n_port"] and g2["gate_duplicates"] == 0
                                     and g2["n_gate_rows_run"] == g1["n_gate_rows_run"] and g2["final_sha_stable_per_call"])
        crit[COND["criteria"][3]] = all(ev1[m]["termination_consistent"] and all(c == "no_conditions" for c in ev1[m]["classes"].values()) and all(ev1[m]["reference_results"][p] for p in EN.PERSONS) for m in ("FH", "B"))
        s1 = S["S1_stub_full_8"]
        out["S1"] = {"terminated": term("S1_stub_full_8"), **{k: s1[k] for k in ("by_status", "n_reserved", "n_port", "n_gate_rows_run", "gate_duplicates", "reserved_all_received_same_sha", "gate_matches_settled_and_held", "all_scans_ok", "by_role_reserved", "n_replayed", "spent_usd", "reserved_total_usd")}}
        crit[COND["criteria"][4]] = (rc["S1_stub_full_8"] == [0] and len(term("S1_stub_full_8")) == 4 and all(v == "all_explicit_accept" for g in term("S1_stub_full_8").values() for v in g.values()) and s1["n_reserved"] == s1["n_port"] == s1["n_gate_rows_run"]
                                     and s1["reserved_all_received_same_sha"] and s1["gate_matches_settled_and_held"] and s1["all_scans_ok"] and not s1["approval_stop"])
        ref_one = None
        rs = {}
        for n in ("S2_resume_after_save", "S3_resume_settled_before_save"):
            rs[n] = {"returncodes": rc[n], "terminated": term(n), "n_port": S[n]["n_port"], "n_gate_rows_run": S[n]["n_gate_rows_run"], "gate_duplicates": S[n]["gate_duplicates"], "final_sha_stable_per_call": S[n]["final_sha_stable_per_call"], "mid": res[n]["mid"]}
        ref_one = {"terminated": {"N1x3_r1": term("S1_stub_full_8")["N1x3_r1"]}, "n_port_expected": rs["S2_resume_after_save"]["n_port"]}
        out["resume_after_save"] = rs
        crit[COND["criteria"][5]] = (rc["S2_resume_after_save"] == [17, 0] and rc["S3_resume_settled_before_save"] == [18, 0] and all(v["terminated"] == ref_one["terminated"] and v["gate_duplicates"] == 0 and v["final_sha_stable_per_call"] for v in rs.values())
                                     and rs["S2_resume_after_save"]["n_port"] == rs["S3_resume_settled_before_save"]["n_port"] == rs["S2_resume_after_save"]["n_gate_rows_run"])
        bu = {}
        for n in ("S4_after_reserve", "S5_after_response_before_journal"):
            j = _rows(Path(res[n]["dir"]) / "ledgers" / "journal.jsonl")
            g = _rows(Path(res[n]["dir"]) / "ledgers" / "isolated_real_format.jsonl")
            held = [r for r in j if r.get("status") == "billing_unknown"]
            bu[n] = {"returncodes": rc[n], "billing_unknown_rows": len(held), "why": [r.get("why") for r in held], "gate_billing_unknown_rows": sum(1 for r in g if r.get("status") == "billing_unknown"), "port_mid": res[n]["mid"]["port"], "port_after": S[n]["n_port"],
                     "held_call_port_receipts": sum(1 for r in _rows(Path(res[n]["dir"]) / "final_bodies" / "port_log.jsonl") if held and r["call_id"] == held[0]["call_id"]), "terminated": term(n)}
        out["billing_unknown_on_resume"] = bu
        crit[COND["criteria"][6]] = (rc["S4_after_reserve"] == [21, 0] and rc["S5_after_response_before_journal"] == [22, 0] and all(v["billing_unknown_rows"] == 1 and v["gate_billing_unknown_rows"] == 1 and v["why"] == ["unresolved_reservation_on_resume"] for v in bu.values())
                                     and bu["S4_after_reserve"]["held_call_port_receipts"] == 0 and bu["S5_after_response_before_journal"]["held_call_port_receipts"] == 1)
        s6 = S["S6_after_journal_before_gate_ledger"]
        g6 = _rows(Path(res["S6_after_journal_before_gate_ledger"]["dir"]) / "ledgers" / "isolated_real_format.jsonl")
        out["S6"] = {"returncodes": rc["S6_after_journal_before_gate_ledger"], "mid": res["S6_after_journal_before_gate_ledger"]["mid"], "rows_written_on_resume": sum(1 for r in g6 if r.get("written_on_resume")), "gate_duplicates": s6["gate_duplicates"],
                     "gate_matches_settled_and_held": s6["gate_matches_settled_and_held"], "approval_stop": s6["approval_stop"], "terminated": term("S6_after_journal_before_gate_ledger"), "n_port": s6["n_port"]}
        crit[COND["criteria"][7]] = (rc["S6_after_journal_before_gate_ledger"] == [24, 0] and out["S6"]["rows_written_on_resume"] == 1 and s6["gate_duplicates"] == 0 and s6["gate_matches_settled_and_held"] and not s6["approval_stop"]
                                     and out["S6"]["terminated"] == ref_one["terminated"] and s6["n_port"] == ref_one["n_port_expected"])
        out["S7"] = {"stopped_by": S["S7_billing_unknown"]["result"].get("stopped_by"), "not_started": S["S7_billing_unknown"]["result"].get("not_started"), "billing_unknown": S["S7_billing_unknown"]["by_status"].get("billing_unknown")}
        out["S8"] = {"stopped_by": S["S8_attempt_cap_by_design"]["result"].get("stopped_by"), "not_started": S["S8_attempt_cap_by_design"]["result"].get("not_started"), "n_reserved": S["S8_attempt_cap_by_design"]["n_reserved"]}
        crit[COND["criteria"][8]] = (out["S7"]["stopped_by"] == "billing_unknown_limit" and out["S7"]["billing_unknown"] == 2 and bool(out["S7"]["not_started"]) and out["S8"]["stopped_by"] == "cap_reached" and out["S8"]["n_reserved"] == 12 and bool(out["S8"]["not_started"]))
        ba, bb = budget_invariants(res["S9_budget_rule_A"]["dir"], "A", 1.2), budget_invariants(res["S10_budget_rule_B"]["dir"], "B", 1.2)
        out["budget_rules"] = {"A": ba, "B": bb, "difference": "A は精算済み＋留保＋次の予約で判定するので、予約額の累計は上限を超えうる。B は予約額の累計で判定するので、精算の合計は上限より小さく止まる", "f6_v20": "v20 の F6（予約額の累計 ≤ 上限の基準）は不合格のまま（PH20-7）"}
        crit[COND["criteria"][9]] = ba["invariant_ok"] and bb["invariant_ok"] and ba["stopped"] and bb["stopped"] and bb["n_reserved"] <= ba["n_reserved"] and bb["reserved_total_usd"] <= 1.2 + 1e-9 and ba["spent_usd"] <= 1.2 + 1e-9
        ap = {}
        for n in APPROVAL_CASES:
            st = S[n]["approval_stop"]
            ap[n] = {"terminated": term(n), "n_approval_stop": len(st), "why": (st[0]["why"] if st else None), "n_port": S[n]["n_port"], "n_gate_rows_run": S[n]["n_gate_rows_run"], "stopped_by": S[n]["result"].get("stopped_by")}
        out["approval_controls"] = ap
        crit[COND["criteria"][10]] = len(ap) == 10 and all(v["n_approval_stop"] >= 1 and v["n_port"] == 0 and v["n_gate_rows_run"] == 0 for v in ap.values())
        ru = reuse_controls()
        out["reuse"] = ru
        crit[COND["criteria"][11]] = (all(ru[n]["second_run"]["P_replayed"] == 0 and ru[n]["second_run"]["P_reuse_rejected"] > 0 and ru[n]["second_run"]["P_reserved"] == ru[n]["second_run"]["port_P"] > 0 for n in ("U1_prompt_changed", "U2_model_changed"))
                                      and ru["key_rule"]["old_key_ignores_prompt_and_model"] and ru["key_rule"]["new_key_changes_with_request_signature"])
        nc = not_connected_controls()
        v1 = S["V1_other_sentence_in_public"]
        out["V1"] = {"terminated": term("V1_other_sentence_in_public"), "stopped_before_call": v1["stopped_before_call"][:1], "n_port": v1["n_port"]}
        out["not_connected"] = nc
        crit[COND["criteria"][12]] = len(v1["stopped_before_call"]) >= 1 and v1["n_port"] == 0 and all(nc.values())
        ls = leak_scan([v["dir"] for v in res.values()] + [TMP7 / "U1_prompt_changed", TMP7 / "U2_model_changed"])
        led1 = (sum(1 for ln in open(REAL_LEDGER, encoding="utf-8") if ln.strip()), V.file_sha(REAL_LEDGER))
        out["leak_scan"] = ls
        out["real_ledger"] = {"rows": led1[0], "same_as_start": led0 == led1, "same_as_v21_start": led1[1] == V.load(M.PROT / "start_state_pw_v21.json")["ledger"]["sha256"]}
        crit[COND["criteria"][13]] = ls["n_hits"] == 0 and out["real_ledger"]["same_as_start"] and out["real_ledger"]["same_as_v21_start"]
        # 記録の保存（画像を除く。圧縮）
        arc = M.RUN21 / "v7" / "v7_fakecomm_records.tar.xz"
        arc.parent.mkdir(parents=True, exist_ok=True)
        if not arc.exists():
            with tarfile.open(arc, "w:xz") as tf:
                for n, v in res.items():
                    if n.startswith(("A", "V")):
                        continue                                       # 違反対照の記録は評価側の保存先へ（下）
                    for p in sorted(Path(v["dir"]).rglob("*")):
                        if p.is_file() and p.suffix in (".json", ".jsonl") and "states" not in p.parts:
                            tf.add(p, arcname=f"{n}/{p.relative_to(v['dir'])}")
        arc2 = M.EVAL_DIR / "v7" / "v7_violation_control_records.tar.xz"
        arc2.parent.mkdir(parents=True, exist_ok=True)
        if not arc2.exists():
            with tarfile.open(arc2, "w:xz") as tf:
                for n, v in res.items():
                    if n.startswith(("A", "V")):
                        for p in sorted(Path(v["dir"]).rglob("*")):
                            if p.is_file() and p.suffix in (".json", ".jsonl"):
                                tf.add(p, arcname=f"{n}/{p.relative_to(v['dir'])}")
        u.outputs += [{"path": f"runs/{M.RUN_ID}/v7/v7_fakecomm_records.tar.xz", "how": "archive"}, {"path": f"runs/{M.RUN_ID}/evaluator_only/v7/v7_violation_control_records.tar.xz", "how": "archive"}]
        out["bounds_from_G1"] = {ro: {"n": len(v), "min": min(v), "max": max(v), "mean": round(sum(v) / len(v), 1)} for ro, v in g1["bounds"].items() if v}
        u.criteria = crit
        u.save("v7/v7_send.json", M.head("V21-7_send", "fake_transport_with_approval_gate", FILES_S, criteria=crit, **out))
        u.findings = [f"G1 予約 {g1['n_reserved']}・受け取り {g1['n_port']}・模擬台帳 {g1['n_gate_rows_run']}", f"S1 8 対話 予約 {s1['n_reserved']}", f"承認の違反対照 {sum(1 for v in ap.values() if v['n_approval_stop'] and v['n_port'] == 0)}/{len(ap)}",
                      f"費用停止 A 予約 {ba['n_reserved']}・B 予約 {bb['n_reserved']}"]
        u.unverified = ["実送信口への接続（v21 には置いていない）", "実の承認記録・実台帳での帰属の照合", "実 LLM の応答（画像の受理・応答の形・トークン数）", "方式 A を加えた通算"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("returncodes", "G1", "G2", "S1", "resume_after_save", "billing_unknown_on_resume", "S6", "S7", "S8", "budget_rules", "approval_controls", "reuse", "V1", "not_connected", "leak_scan", "real_ledger")}, ensure_ascii=False, default=str)[:9000])


def fh_body_words(rd):
    """FH の呼び出しの記録（Recorder18: 本文の形だけ）に、I′ の解釈・人物別記録・重み・採点・未公開の理由の鍵や語がないか。"""
    rows = [r for r in _rows(Path(rd) / "mock_calls" / "N1x3_r1.jsonl") if r.get("role") == "FH"]
    n_bad = sum(1 for r in rows if (r.get("fh") or {}).get("has_internal_words") or (r.get("fh") or {}).get("has_reason_key") or (r.get("fh") or {}).get("has_audit_key") or (r.get("fh") or {}).get("notice_has_method_word"))
    return {"n_fh_calls": len(rows), "n_with_internal_keys": n_bad, "proposal_keys": sorted({k for r in rows for k in (r.get("fh") or {}).get("proposal_keys") or []})}


# ==================================================================================== V21-7b（補足・PH21-7）: 条件を変えた再実行での、適用済みの提案の再利用
COND_B = {
    "request": "【7】（条件を変えた場合の不適切な応答再利用）。PH21-7",
    "purpose": "V21-7 の U1・U2 は本人役の指示文・モデルだけを変えた。結果を見直すと、適用済みの提案の記録（runner20 の applied の行）の再利用の鍵は対話の条件の名前・環境・履歴・基準案だけで、FH・I′ のモデルや指示文を含まない。"
               "同じ試行の記録の上で FH のモデルを変えてやり直すと、FH を呼ばずに保存済みの提案を使う可能性がある（V21-7 の基準と判定は変えない）。再現し、実行条件の署名を対話の条件の名前に入れる修正（旧版のコードは変えない）で止まることを確かめる",
    "fix": "run_group21 が、全ての役割のモデル・出力上限・指示文・研究用の図・環境・上限（conditions_of）と実際に送る図のハッシュから署名を作り、対話の条件の名前に入れる。runner20 の apply_key と応答の再利用の鍵（meta.condition）の両方に入る。条件が一つでも変わると、保存済みの応答・提案はどれも再利用しない",
    "cases": {"R0": "V21-7 の設定（署名なし）。FH だけの対話 → 状態を消して、FH のモデルを変えてやり直す", "R1": "署名あり。R0 と同じ手順", "R2": "署名あり。方式 B（代用の支援処理）→ 状態を消して、I′ のモデルを変えてやり直す",
              "R3": "署名あり。FH・B → 状態を消して、条件を変えずにやり直す", "R4": "署名あり。B の適用の後・状態の保存の前で中断 → 再開"},
    "criteria": ["B1 R0（再現）: V21-7 の設定では、FH のモデルを変えたやり直しで FH の呼び出しが送られず（予約 0）、保存済みの提案が使われる", "B2 R1: 署名ありでは、FH の呼び出しが新しく送られ、適用済みの提案の再利用が拒否される（apply_reuse_rejected）",
                 "B3 R2: 署名ありでは、I′ のモデルを変えたやり直しで I′ の呼び出しが新しく送られ、B の適用済みの提案の再利用が拒否される", "B4 R3: 条件を変えないやり直しでは、新しい送信がなく（受け取りの数が増えない）、再利用の拒否もない",
                 "B5 R4: 署名ありでも、中断と再開の戻り値が [19, 0] で、提案ごとの適用の行が 1 つ、提案の配置の鍵が中断なし（R3 の 1 回目）と同じ"],
    "not_claimed": "模擬の応答はモデルによらず同じなので、再利用した時の内容の違いは見ていない（送信の有無と記録だけ）",
}


def _rerun(name, base, change, stop=None):
    rd = TMP7 / name
    if rd.exists():
        shutil.rmtree(rd)
    rc1, _ = child(rd, dict(base, **(stop or {})))
    j1 = _rows(rd / "ledgers" / "journal.jsonl")
    p1 = _rows(rd / "final_bodies" / "port_log.jsonl")
    r1 = V.load(rd / "campaign_result.json") if (rd / "campaign_result.json").exists() else {}
    if stop is None:
        for p in (rd / "states").glob("*_state.json"):
            p.unlink()
    rc2, err2 = child(rd, dict(base, **change))
    j = _rows(rd / "ledgers" / "journal.jsonl")
    j2 = j[len(j1):]
    p2 = _rows(rd / "final_bodies" / "port_log.jsonl")[len(p1):]
    r2 = V.load(rd / "campaign_result.json") if (rd / "campaign_result.json").exists() else {}
    c = lambda rows, st, ro=None: sum(1 for r in rows if r.get("status") == st and (ro is None or r.get("role") == ro))  # noqa: E731
    keys = lambda r: {m: x.get("state_keys") for m, x in (((r.get("groups") or {}).get("N1x3_r1") or {}).get("methods") or {}).items()}  # noqa: E731
    return {"returncodes": [rc1, rc2], "stderr": err2 if rc2 else None, "first": {"port": len(p1), "applied": c(j1, "applied")},
            "second": {"port": len(p2), "port_by_role": dict(Counter(r["role"] for r in p2)), "reserved_by_role": dict(Counter(r.get("role") for r in j2 if r.get("status") == "reserved")), "replayed_by_role": dict(Counter(r.get("role") for r in j2 if r.get("status") == "replayed")),
                       "reuse_rejected_by_role": dict(Counter(r.get("role") for r in j2 if r.get("status") == "reuse_rejected")), "apply_reuse_rejected": c(j2, "apply_reuse_rejected"), "applied_new": c(j2, "applied")},
            "applied_rows_per_proposal": dict(Counter(f"{r.get('method')}:{r.get('proposal_id')}" for r in j if r.get("status") == "applied")), "state_keys": [keys(r1), keys(r2)],
            "terminated": {m: (x.get("terminated") or {}).get("reason") for m, x in (((r2.get("groups") or {}).get("N1x3_r1") or {}).get("methods") or {}).items()}}


def cmd_send_b(a):
    M.conditions("V21-7b_apply_reuse", COND_B)
    with M.Unit("V21-7b_apply_reuse", files=FILES_S, impl_files=IMPL_S, implemented="実行条件の署名を対話の条件の名前に入れる（適用済みの提案・応答の再利用の鍵）") as u:
        one = {"groups": ["N1x3_r1"], "gate": False}
        out = {"R0": _rerun("R0_no_sig_fh_model", dict(one, methods=["FH"], no_cond_sig=True), {"model_fh": "another-model"}),
               "R1": _rerun("R1_sig_fh_model", dict(one, methods=["FH"]), {"model_fh": "another-model"}),
               "R2": _rerun("R2_sig_i_model", dict(one, methods=["B"]), {"model_i": "another-model"}),
               "R3": _rerun("R3_sig_no_change", dict(one, methods=["FH", "B"]), {}),
               "R4": _rerun("R4_sig_resume", dict(one, methods=["FH", "B"]), {}, stop={"stop_at": "round0:applied_before_state_append", "stop_method": "B"})}
        s = {k: v["second"] for k, v in out.items()}
        crit = {COND_B["criteria"][0]: s["R0"]["reserved_by_role"].get("FH", 0) == 0 and s["R0"]["apply_reuse_rejected"] == 0 and s["R0"]["applied_new"] == 0 and out["R0"]["first"]["applied"] > 0,
                COND_B["criteria"][1]: s["R1"]["reserved_by_role"].get("FH", 0) > 0 and s["R1"]["port_by_role"].get("FH", 0) == s["R1"]["reserved_by_role"].get("FH", 0) and s["R1"]["apply_reuse_rejected"] >= 1 and s["R1"]["applied_new"] >= 1,
                COND_B["criteria"][2]: s["R2"]["reserved_by_role"].get("I", 0) > 0 and s["R2"]["apply_reuse_rejected"] >= 1 and s["R2"]["applied_new"] >= 1,
                COND_B["criteria"][3]: s["R3"]["port"] == 0 and not s["R3"]["reserved_by_role"] and s["R3"]["apply_reuse_rejected"] == 0 and not s["R3"]["reuse_rejected_by_role"] and out["R3"]["state_keys"][0] == out["R3"]["state_keys"][1],
                COND_B["criteria"][4]: out["R4"]["returncodes"] == [19, 0] and all(v == 1 for v in out["R4"]["applied_rows_per_proposal"].values()) and out["R4"]["state_keys"][1] == out["R3"]["state_keys"][0] and s["R4"]["apply_reuse_rejected"] == 0}
        u.criteria = crit
        u.save("v7/v7b_apply_reuse.json", M.head("V21-7b_apply_reuse", "apply_record_reuse_under_condition_change", FILES_S, criteria=crit, **out))
        u.findings = [f"R0 FH の予約 {s['R0']['reserved_by_role'].get('FH', 0)}（再現）・R1 FH の予約 {s['R1']['reserved_by_role'].get('FH', 0)}・拒否 {s['R1']['apply_reuse_rejected']}"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:4000])


# ==================================================================================== V21-8: 実 LLM 自然対話の条件案・見積り（実行しない）
EST_CASES = [("E1_max10_1x3", {"groups": ["N1x3_r1"], "script": "max", "gate": False}, None), ("E2_max10_1x5", {"groups": ["N1x5_r1"], "script": "max", "gate": False}, None)]
R_MAX = 10
UNITS = {
    "connectivity": {"title": "① 接続確認", "scene": "境南 1 班×3 班の初発と、その発話の解釈、FH の 1 回目の提案", "dialogues": 0, "calls": {"P": 1, "I": 1, "FH": 1},
                     "purpose": ["実物の画像 2 枚（研究用ゾーニング図・公開配置図）を含む本文が受理されるか", "画像の実際のトークン数（上界 1 枚 3,000・参考 765 との差）", "本人役の応答の形（utterance・reaction の欄。受容の 4 区分）",
                                 "I′ v16 が今の語彙と公開環境（CS2）で応答の形を守るか", "FH が出力の形（status・ops・reason。ops は一覧）を守るか", "実際の入力・出力のトークン数と費用の記録（見積りの比の確認）"],
                     "use_of_result": "比較・予備実験の集計に使わない。応答の内容は方式の調整に使わない"},
    "pilot": {"title": "② 教授相談前の独立した予備実験", "scene": "境南 1 班×3 班。同じ公開の初発を共有した FH・B 各 1 対話（計 2 対話）", "dialogues": 2, "calls": {"P": 2 + 2 * 2 * R_MAX, "I": 2 + 1 * 2 * R_MAX, "FH": R_MAX},
              "purpose": ["本人役の設定（ゾーニング図・区分つきの説明・必要条件なし）での発話と反応の挙動", "自然な発話での希望の取得・反映・未反映", "他者への配慮・再要求・譲歩・受容の現れ方（K1〜K7 の候補）", "実行処理上の問題（形式不正・再試行・停止・再開）"],
              "rules": ["成功例を得るためのやり直しをしない（1 回だけ。技術失敗・課金不明で止まった対話は未完了として残す）", "本比較の集計に含めない", "同じ場面（1 班×3 班）を本比較でも使う場合、予備実験を見た後の指示文・候補集合・評価の変更は開発上の影響として記録する（予備実験の後に変えた点を条件書に残す）"]},
    "main": {"title": "③ 教授相談後の本比較", "scene": "FH・B × 境南 1 班×3 班・1 班×5 班 × 2 反復 ＝ 8 対話", "dialogues": 8, "calls": {"P": 4 * (2 + 2 * 2 * R_MAX), "I": 4 * (2 + 1 * 2 * R_MAX), "FH": 4 * R_MAX},
             "purpose": ["自然対話での支援方式全体（FH と B）と調整過程の評価", "重み更新の寄与は v19 の統制比較（探索的）で見る。自然対話の差を重み更新だけの差としない"], "rules": ["A の追加は必須にしない", "最大 10 提案試行（最後の反応まで取る）。配置のない試行が 2 回続いたら停止"]},
}
PLAN_COND = {
    "request": "【8】", "purpose": "接続確認・予備実験・本比較を別々の実施判断の資料として、最終候補の送信本文（persona21・env21 の CS2・画像 2 枚の実物）から、呼び出し数・費用の見込額・予約の上界・停止上限の案・処理時間・失敗時の扱いを整理する（どれも実行しない）",
    "inputs": "受容しない台本（max）で 10 提案試行の FH・B を、1×3 と 1×5 の場面で 1 回ずつ（偽通信・代用の支援処理。本文の大きさの上界を取るため）。支援処理の時間は V21-5・V21-6・V21-7 の実測（CS2）",
    "bound_rule": RN19.BOUND_RULE19, "prices": RN19.PRICE19, "price_note": "v17 の 2026-12-21 の確認記録の暫定値（今回は外部照会をしていない）。実施判断の前に再確認する", "model_cfg": RN19.MODEL_CFG19,
    "units": {k: {q: v[q] for q in ("title", "scene", "dialogues", "calls")} for k, v in UNITS.items()},
    "levels": {"stop_cap": "停止上限の案＝全ての論理呼び出しが 2 試行・入力は役割の最大の上界・出力は上限いっぱい・保守的な単価", "expected": "見込額＝1 試行・入力は上界の平均・出力は上限いっぱい・保守的な単価（委任条件の 30 米ドルはこの額に当てる）",
               "reference": "参考＝1 試行・入力は（画像を除く本文の上界）× 0.254（v17 の I′ の実測の比。本人役・FH は仮）＋画像の参考のトークン（タイルの式）・出力は I′ 166／本人役 200／FH 400（仮定）・公式の単価"},
    "rules": {"pre_confirmation_usd": 30, "approved_usd": 0, "note": "委任条件は一度の実施の見込額が 30 米ドル以上の時に事前確認するもの。停止上限と見込額を分ける。今回の試算は承認を兼ねない。①〜③ のいずれも今回は実行しない"},
    "criteria": ["L1 10 提案試行の FH・B が両方の場面で終わり、全ての本文の境界の検査が正常", "L2 役割別の入力の上界（最小・平均・最大）と、画像の実物の大きさ・参考のトークンを出す", "L3 3 つの実施単位ごとに、論理呼び出し・通信の試行の上限・停止上限の案・見込額・参考の額を出す",
                 "L4 一度の実施の見込額と停止上限を区別し、30 米ドルの事前確認の要否を実施単位ごとに示す。承認額 0 米ドルを明記する", "L5 処理時間（支援処理は CS2 の実測、通信の待ちは仮定）を実施単位ごとに出す", "L6 失敗時の扱い・実施判断の前の再確認事項・無送信では確認できない事項を残す"],
}


def cmd_plan(a):
    from concurrent.futures import ThreadPoolExecutor
    M.conditions("V21-8_plan", PLAN_COND)
    with M.Unit("V21-8_plan", files=FILES_S, impl_files=IMPL_S, implemented="実施単位（接続確認・予備実験・本比較）ごとの見積り") as u:
        crit, out = {}, {}
        with ThreadPoolExecutor(2) as ex:
            res = dict(ex.map(lambda c: _case(*c), EST_CASES))
        fl = {n: _rows(Path(res[n]["dir"]) / "final_bodies" / "final_log.jsonl") for n in res}
        cr = {n: V.load(Path(res[n]["dir"]) / "campaign_result.json") for n in res}
        term = {n: {m: (x.get("terminated") or {}).get("reason") for g in cr[n]["groups"].values() for m, x in g["methods"].items()} for n in res}
        nprop = {n: {m: x.get("n_proposals") for g in cr[n]["groups"].values() for m, x in g["methods"].items()} for n in res}
        allr = [r for x in fl.values() for r in x]
        crit[PLAN_COND["criteria"][0]] = all(v == "max_proposals_after_final_reaction" for t in term.values() for v in t.values()) and all(r["scan"]["ok"] for r in allr) and all(v == R_MAX for t in nprop.values() for v in t.values())
        st = lambda xs: {"n": len(xs), "min": min(xs), "mean": round(sum(xs) / len(xs), 1), "max": max(xs)}  # noqa: E731
        bd = {ro: st([r["input_tokens_bound"] for r in allr if r["role"] == ro]) for ro in ("P", "I", "FH")}
        img_ref = [sum(i["tokens_tile_ref"] for i in r["images"]) for r in allr if r["role"] == "P"]
        txt_P = [r["input_tokens_bound"] - RN19.IMAGE_TOKENS19 * r["n_images"] for r in allr if r["role"] == "P"]
        mo = {r: c["max_completion_tokens"] for r, c in RN19.MODEL_CFG19.items()}
        out["bounds"] = {"by_role": bd, "max_out": mo, "persona_text_part": st(txt_P), "persona_image_ref_tokens_per_call": st(img_ref), "image_bound_per_image": RN19.IMAGE_TOKENS19,
                         "images": {"image1": sorted({(i["bytes"], tuple(i["size"]), i["tokens_tile_ref"]) for r in allr if r["role"] == "P" for i in r["images"][:1]}), "image2_size": sorted({tuple(i["size"]) for r in allr if r["role"] == "P" for i in r["images"][1:]}),
                                    "request_bytes_max": max(r.get("request_bytes") or 0 for r in allr)},
                         "v20": {"P": {"min": 14976, "mean": 20783.4, "max": 27145}, "I": {"min": 19826, "mean": 21272.0, "max": 22692}, "FH": {"min": 28982, "mean": 44043.7, "max": 62329}}, "terminated": term}
        crit[PLAN_COND["criteria"][1]] = all(bd[r]["n"] > 0 for r in bd) and bool(img_ref)
        pc, po = RN19.PRICE19["conservative"], RN19.PRICE19["official"]
        ref_out = {"P": 200, "I": 166, "FH": 400}
        txt_mean = {"P": sum(txt_P) / len(txt_P), "I": bd["I"]["mean"], "FH": bd["FH"]["mean"]}
        img_mean = {"P": sum(img_ref) / len(img_ref), "I": 0, "FH": 0}
        sup_secs = []
        for rel in ("v5/v5_cs2.json", "v6/v6_focus.json", "v7/v7_send.json"):
            q = M.latest(rel)
            if q is None:
                continue
            d = V.load(q)
            if rel.startswith("v5"):
                sup_secs += d["PV_B"]["support_sec"]
            elif rel.startswith("v6"):
                sup_secs += [x for v in d["dialogues"].values() if v["method"] == "B" for x in v["support_sec"]]
            else:
                sup_secs += d["G1"].get("support_sec") or []
        per_attempt = round(sum(sup_secs) / len(sup_secs), 1) if sup_secs else None
        wait = {"P": 20, "I": 15, "FH": 40}
        plans = {}
        for name, un in UNITS.items():
            c = un["calls"]
            cap = sum(c[r] * 2 * (bd[r]["max"] * pc["in"] + mo[r] * pc["out"]) for r in c)
            exp = sum(c[r] * (bd[r]["mean"] * pc["in"] + mo[r] * pc["out"]) for r in c)
            ref = sum(c[r] * ((txt_mean[r] * 0.254 + img_mean[r]) * po["in"] + ref_out[r] * po["out"]) for r in c)
            n_sup = {"connectivity": 0, "pilot": R_MAX, "main": 4 * R_MAX}[name]
            llm = sum(c[r] * wait[r] for r in c)
            plans[name] = {"title": un["title"], "scene": un["scene"], "dialogues": un["dialogues"], "logical_calls": c, "max_transport_attempts": {r: 2 * c[r] for r in c}, "attempt_cap": 2 * sum(c.values()),
                           "stop_cap_usd": round(cap, 2), "expected_usd": round(exp, 2), "reference_usd": round(ref, 2), "reference_with_regional_uplift_usd": round(ref * (1 + po["regional_uplift"]), 2),
                           "reservation_bound_per_call_usd": {r: round(bd[r]["max"] * pc["in"] + mo[r] * pc["out"], 4) for r in c}, "needs_pre_confirmation_30usd": exp >= 30, "stop_cap_over_30usd": cap >= 30,
                           "time": {"llm_wait_sec_assumed": llm, "support_attempts_max": n_sup, "support_sec_per_attempt_CS2": per_attempt, "hours_sequential_max": round((llm + n_sup * (per_attempt or 0)) / 3600, 2),
                                    "hours_groups_parallel_max": round((llm + n_sup * (per_attempt or 0)) / 3600 / max(1, un["dialogues"] // 2), 2) if un["dialogues"] else None},
                           "purpose": un["purpose"], "rules": un.get("rules"), "use_of_result": un.get("use_of_result")}
        out["plans"] = plans
        crit[PLAN_COND["criteria"][2]] = all(p["stop_cap_usd"] > p["expected_usd"] > p["reference_usd"] > 0 for p in plans.values())
        out["rules"] = dict(PLAN_COND["rules"], pre_confirmation={k: v["needs_pre_confirmation_30usd"] for k, v in plans.items()}, stop_cap_over_30={k: v["stop_cap_over_30usd"] for k, v in plans.items()},
                            budget_rule="第一候補は A（精算済み＋課金不明の留保＋次の予約の上界 ≤ 停止上限）。B（予約額の累計 ≤ 停止上限）はより保守的で早く止まる。どちらにするかは判断事項（V21-7）")
        crit[PLAN_COND["criteria"][3]] = set(out["rules"]["pre_confirmation"]) == set(UNITS) and out["rules"]["approved_usd"] == 0
        out["time_note"] = {"support_sec_measured": sup_secs, "per_attempt_mean": per_attempt, "note": "支援処理は CS2 の公開環境での 1 提案試行の実測（模擬対話。候補数 2〜4 万）。通信の待ちは仮定（本人役 20 秒・I′ 15 秒・FH 40 秒）。最大提案数での概算で、再試行・中断を含む上限ではない"}
        crit[PLAN_COND["criteria"][4]] = per_attempt is not None and all(p["time"]["llm_wait_sec_assumed"] > 0 for p in plans.values())
        out["failure_handling"] = ["通信の失敗・不正出力: 呼び出しごとに最大 2 試行。2 回とも失敗なら技術失敗として、その対話を未完了で止める（無発話・受容・空の根拠に読み替えない。差し替えない）",
                                   "課金不明（応答の有無が分からない）: 留保して送り直さない。通算 2 回で以後の対話を始めない", "停止上限・試行の上限・承認の照合の不一致: 送信の前に止め、以後の対話を始めない",
                                   "境界の検査の不合格: 送信の前に止める（原因を直すまで再開しない）", "配置のない試行が 2 回続いた対話: その対話を止める（最後の反応は取らない）", "中断: 試行の記録と模擬台帳の照合の後に再開する。送ったかどうか分からない試行は送り直さない"]
        out["recheck_before_run"] = ["単価（入力・キャッシュ読み出し・出力）と地域の加算", "モデル名・出力上限・reasoning の設定（本人役・I′・FH とも gpt-6.2-sol が第一候補。FH の出力上限 1,500 は未固定）", "画像 1 枚あたりの実際のトークン数と detail・画像の形式と大きさの上限",
                                     "原図を使うか研究用ゾーニング図を使うか（原図は外部送信の条件の確認が要る）", "本人役の資料（見出しを渡すか・必要条件なしの扱い）の確定", "候補集合（CS2）と費用停止の規則（A・B）の確定",
                                     "実送信口・実の承認記録・実台帳への接続の実装と無送信の確認（v21 は偽の送信口と隔離した模擬台帳まで）", "新しい承認（v17 の承認は使用済み）"]
        out["cannot_verify_without_sending"] = UNITS["connectivity"]["purpose"]
        crit[PLAN_COND["criteria"][5]] = len(out["failure_handling"]) >= 5 and len(out["recheck_before_run"]) >= 6
        u.criteria = crit
        u.save("v8/v8_plan.json", M.head("V21-8_plan", "execution_units_and_estimates", FILES_S, criteria=crit, **out))
        u.findings = [f"{k}: 停止上限 {v['stop_cap_usd']}・見込額 {v['expected_usd']}・参考 {v['reference_usd']} 米ドル" for k, v in plans.items()]
        u.unverified = ["実際の単価・トークン数・応答の長さ", "実 LLM の応答の待ち時間"]
    M.show(crit)
    print(json.dumps({"bounds": out["bounds"]["by_role"], "plans": {k: {q: v[q] for q in ("logical_calls", "attempt_cap", "stop_cap_usd", "expected_usd", "reference_usd", "needs_pre_confirmation_30usd", "stop_cap_over_30usd", "time")} for k, v in plans.items()}, "per_attempt": per_attempt}, ensure_ascii=False, default=str))


COMMANDS = {"send": cmd_send, "send_b": cmd_send_b, "plan": cmd_plan}

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
