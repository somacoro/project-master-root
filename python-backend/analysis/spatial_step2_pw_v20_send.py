"""pw-dev-v20: 実入力相当の最終送信予定本文・偽通信・U10・費用と時間（依頼【7】と作業中の追記。V20-7）。研究 API・実送信口・実台帳は使わない。

  send     … (1) 本人役の最終送信予定本文に、画像 2 枚の実物（本人の理想図＝班の資料の PNG、現在の公開配置図＝描画した PNG）・実際の班の説明文・PERSONA_PROMPT20 を入れる（consensus_w20.send20）
             (2) 8 対話（2 場面 × 2 反復 × FH・B）を 1 つの模擬台帳と偽の送信口（FakePort20）で通算する。中断と再開（状態の保存の直後・精算と保存の間・予約の後・応答の後で台帳の前）、
                 課金不明の通算、試行の上限、費用の上限（予約額の累計）を確かめる
             (3) 呼び出し・試行ごとの対応（最終送信予定本文のハッシュ → 入力の上界と予約額 → 停止の判定 → 偽の送信口が受け取った本文のハッシュ → 応答の保存・再利用・再開 → 精算・課金不明）
             (4) 境界: 正常対照（8 対話の全ての本文で目印の一致 0・画像の帰属が正しい）と違反対照（他の人物の理想図・他の人物の私的資料・評価側の識別子・評価専用の基準・ファイル名・方式の名前）、
                 保存物（状態・台帳・記録・画像）への私的資料の本文・非公開画像の写しの有無
             (5) 実支援経路（support20・pipeline20・CS0）の B の 1 対話を同じ本文の作り方で通す
  estimate … 8 対話・12 対話の論理呼び出し・通信の試行・参考・保守・上限の費用・停止上限・時間（(2) の最終送信予定本文から）
  child    … 中断の確認用の子プロセス
私的資料（班の説明文・理想図）は、子プロセスの中で班の資料から作り、本文の中にだけ置く。保存するのはハッシュ・大きさ・バイト数だけ。
"""
import base64
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_run as R19  # noqa: E402  読むだけ
import spatial_step2_pw_v20 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w18 import runner18 as RN18  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import persona20 as P20  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w20 import send20 as S20  # noqa: E402
from plaza_backend.consensus_w20 import support20 as SP20  # noqa: E402

R18 = R19.R18
V, KB = R18.V, R18.KB
PYX = "/opt/miniconda3/envs/master-moc/bin/python"
FILES_S = M.FILES + (__file__,)
IMPL_S = ("python-backend/analysis/spatial_step2_pw_v20_send.py", "python-backend/plaza_backend/consensus_w20/send20.py", "python-backend/plaza_backend/consensus_w20/persona20.py")
GROUP_DIR = "doc/ideal" + "_image/sakaiminami"
RUN7 = M.RUN20 / "v7"
SCENES = {"N1x3_r1": ("early", (1, 3)), "N1x3_r2": ("req4", (1, 3)), "N1x5_r1": ("early", (1, 5)), "N1x5_r2": ("exact4", (1, 5))}
CAMPAIGN = list(SCENES)
METHODS = ["FH", "B"]
BUDGET0 = R19.BUDGET0
FILE_MARKERS = ["ideal" + "_image", "sakai" + "minami", "_past.png", "image.png"] + [f"group{g}.png" for g in range(1, 8)] + [f"group{g}.json" for g in range(1, 8)]
EVAL_ONLY_MARKERS = ["evaluator" + "_only", "評価" + "専用", "評価側の" + "条件", "mock_eval" + "_conditions"] + [f"{p}-" + f"c{i}" for p in ("X", "Y") for i in (1, 2)]   # 評価側の模擬の条件の識別値（語を分けて組み立てる）
VIOLATION_TEXT = {"file_name": lambda: "（資料: " + "group3" + ".png）", "method_name": lambda: "（" + "ベイズ" + "）", "eval_only": lambda: "（" + "評価" + "専用の基準 " + "X-" + "c1）"}   # 違反対照の文（条件書に文字列を書かない）
CONDITIONS_PLACEHOLDER = {"version": "placeholder-v20", "policy": "研究者設定の受容の必要条件（未作成。開発用の仮の欄。本比較の正式条件ではない）", "conditions": []}


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def group_material(g):
    d = V.load(M.ROOT / GROUP_DIR / f"group{g}.json")
    b = (M.ROOT / GROUP_DIR / f"group{g}.png").read_bytes()
    return d.get("description") or "", b


def all_figure_shas():
    d = M.ROOT / GROUP_DIR
    return sorted({sha(p.read_bytes()) for p in d.glob("*.png")} - {sha((d / "initial_state.png").read_bytes())})


def private20(pair):
    """本人役の私的資料（実入力相当）: 説明文（班の資料の description）・受容の必要条件（未作成の仮の欄）・理想図の参照と sha256。新しい理想図・新しい説明は作らない。"""
    out, figs = {}, {}
    for p, g in zip(("X", "Y"), pair):
        desc, b = group_material(g)
        s = sha(b)
        out[p] = {"description": desc, "conditions_now": CONDITIONS_PLACEHOLDER, "figure_refs": [f"private_image:{p}"], "figure_sha256": s, "source_note": "開発用の仮の私的設定（正式の私的設定ではない）"}
        figs[s] = (p, b)
    return out, figs


def markers20(private, pair, extra_eval=()):
    m = R18.markers18(private)
    others = [group_material(g)[0] for g in range(1, 8) if g not in pair]
    m["OTHER_GROUPS"] = [d for d in others if d]
    m["EVAL"] = list(m["EVAL"]) + EVAL_ONLY_MARKERS + list(extra_eval)
    m["FILES"] = FILE_MARKERS
    return m


def wrap20(f):
    def g(utts, outs, fails, props, alog, k, method, nid, carry):
        return f(utts, outs, fails, [p for p in props if p.get("valid") and p.get("state")], k, method, nid)
    return g


def run_group20(args):
    """一つの場面・反復の方式を、同じ模擬台帳で順に動かす（Runner20・Transport20）。"""
    group, methods, run_dir, opts = args
    run_dir = Path(run_dir)
    t0 = time.time()
    script_key, pair = SCENES.get(group, (opts.get("script", "early"), (1, 3)))
    script_key = opts.get("script", script_key)
    private, figs = private20(tuple(opts.get("pair") or pair))
    if opts.get("swap_figure"):                                          # 違反対照: 本人役 X の理想図を Y の理想図にする
        private["X"] = dict(private["X"], figure_sha256=private["Y"]["figure_sha256"])
    owner = {s: p for s, (p, _) in figs.items()}
    fb = {s: b for s, (_, b) in figs.items()}
    ledger = RL13.TempLedger(Path(opts["ledger"]) if opts.get("ledger") else run_dir / "ledgers" / f"{group}.jsonl")
    T_ = S20.Transport20(ledger, markers20(private, tuple(opts.get("pair") or pair)), fb.get, owner, all_figure_shas(), final_log=run_dir / "final_bodies" / "final_log.jsonl", port_log=run_dir / "final_bodies" / "port_log.jsonl",
                         max_attempts=2, cap=opts.get("cap"), budget=opts.get("budget"), max_billing_unknown=opts.get("max_billing_unknown", 2), crash=opts.get("crash"))
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{group}.jsonl")
    ii = R18.make_render18(run_dir, group)(R18.env18()["st0"], "P000")
    out = {"group": group, "script": script_key, "methods": {}}
    for m in methods:
        keep = []
        if opts.get("support") == "real" and m != "FH":
            sup = SP20.make_support20(R18.env18(), KB.INT12, cs_name="CS0", spec_cs=None, iprime_version=IP16.IPRIME16_VERSION, origin="mock", keep=keep)
        else:
            sup = wrap20(R19.stub_support19((opts.get("support_plan") or {}).get(m)))
        extra = group_material(opts["scene_extra_group"])[0] if opts.get("scene_extra_group") else VIOLATION_TEXT[opts["violation"]]() if opts.get("violation") else opts.get("scene_extra")     # 違反対照: 公開の場面の説明に混ぜる
        cfg = R19.make_cfg19(group, m, script_key, run_dir, rec, ii, max_proposals=opts.get("max_proposals", 10), stop_at=opts.get("stop_at") if opts.get("stop_method", m) == m else None, fh_plan=opts.get("fh_plan"),
                             bu_text=opts.get("bu_text"), private=private, scene_extra=extra)
        cfg["support_fn"] = sup
        cfg["meta_base"] = dict(cfg["meta_base"], impl=RN20.RUNNER20_VERSION, condition="v20-real-input-equivalent-fake")
        R = RN20.Runner20(cfg, T_)
        try:
            s = R.run()
            out["methods"][m] = {"terminated": s["terminated"], "n_proposals": len(s["proposals"]), "classes": [a["class"] for a in s["attempt_log"]], "n_utterances": len(s["utterances"]), "sec": R.timing if hasattr(R, "timing") else None}
        except RL13.BoundaryStop as e:
            out["methods"][m] = {"terminated": {"reason": "boundary_stop", "detail": str(e)[:160]}, "n_proposals": len(R.state["proposals"])}
        if (R.state.get("terminated") or {}).get("reason") in ("billing_unknown_limit", "cap_reached", "budget_cap_reached"):
            out["stopped_by"] = R.state["terminated"]["reason"]
            break
    out["sec"] = round(time.time() - t0, 1)
    out["spent_usd"], out["n_attempts"], out["billing_unknown_total"] = T_.spent_usd(), T_.n_attempts(), T_.billing_unknown_total()
    return group, out


def campaign(run_dir, opts):
    run_dir = Path(run_dir)
    led = run_dir / "ledgers" / "campaign.jsonl"
    out = {"groups": {}, "stopped_by": None, "not_started": []}
    for g in opts.get("groups") or CAMPAIGN:
        if out["stopped_by"]:
            out["not_started"].append(g)
            continue
        o = dict(opts, ledger=str(led))
        if opts.get("stop_group") not in (None, g):
            o.pop("stop_at", None)
            o.pop("crash", None)
        _, r = run_group20((g, opts.get("methods") or METHODS, str(run_dir), o))
        out["groups"][g] = r
        if r.get("stopped_by") or r.get("billing_unknown_total", 0) >= opts.get("max_billing_unknown", 2):
            out["stopped_by"] = r.get("stopped_by") or "billing_unknown_limit"
    T_ = RN19.Transport19(RL13.TempLedger(led), R18.markers18(), budget=opts.get("budget"))
    out["ledger"] = {"n_rows": len(T_.ledger.rows), "n_attempts": T_.n_attempts(), "spent_usd": T_.spent_usd(), "billing_unknown_total": T_.billing_unknown_total(), "by_status": dict(Counter(r.get("status") for r in T_.ledger.rows)),
                     "by_role_reserved": dict(Counter(r.get("role") for r in T_.ledger.rows if r.get("status") == "reserved"))}
    return out


def child_main(argv):
    run_dir, opts = argv[0], json.loads(argv[1])
    out = campaign(run_dir, opts)
    Path(run_dir).mkdir(parents=True, exist_ok=True)
    (Path(run_dir) / "campaign_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def child(run_dir, opts):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([PYX, str(Path(__file__).resolve()), "child", str(run_dir), json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    return p.returncode, (p.stderr or "")[-600:]

# ==================================================================================== V20-7: 送信の準備（cmd_send）
TMP7 = Path(os.environ.get("PW20_TMP", "/private/tmp/claude-501/s/738459931906/scratchpad/v20")) / "v7_fakecomm"
PORT_SPEC_KEYS = ("model", "messages", "max_completion_tokens", "response_format", "reasoning_effort")
CASES = [
    ("F1_full", {"budget": BUDGET0}, None),
    ("F2_resume_after_save", {"budget": BUDGET0, "stop_at": "round1:P:X", "stop_method": "B", "stop_group": "N1x3_r2"}, 17),
    ("F2b_settled_before_save", {"budget": BUDGET0, "stop_at": "before:round1:P:X", "stop_method": "B", "stop_group": "N1x3_r2"}, 18),
    ("F3_after_reserve", {"budget": BUDGET0, "crash": {"point": "after_reserve", "role": "P", "nth": 9}, "stop_group": "N1x3_r1"}, 21),
    ("F3b_after_response_before_ledger", {"budget": BUDGET0, "crash": {"point": "after_response_before_ledger", "role": "I", "nth": 5}, "stop_group": "N1x3_r1"}, 22),
    ("F4_billing_unknown", {"budget": BUDGET0, "bu_text": None}, None),
    ("F5_attempt_cap", {"budget": BUDGET0, "cap": 30}, None),
    ("F6_budget_cap", {"budget": dict(BUDGET0, cap_usd=1.5)}, None),
    ("R1_real_support", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "support": "real"}, None),
    ("V1_swap_figure", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "swap_figure": True}, None),
    ("V2_eval_id_in_utterance", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "script": "leak"}, None),
    ("V3_other_private_in_public", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "scene_extra_group": 3}, None),
    ("V3b_unrelated_group_private", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "scene_extra_group": 5}, None),
    ("V4_file_name", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "violation": "file_name"}, None),
    ("V5_method_name", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "violation": "method_name"}, None),
    ("V6_eval_only_criteria", {"budget": BUDGET0, "groups": ["N1x3_r1"], "methods": ["B"], "violation": "eval_only"}, None),
]
SEND_COND = {
    "request": "【7】と作業中の追記（評価専用の基準は本人役・支援側の入力に含めない）",
    "bodies": {"persona": "システム指示 PERSONA_PROMPT20・利用者側の JSON（persona_id・private・public）・画像 1（本人の理想図＝班の資料の PNG の実物）・画像 2（現在の公開配置図＝描画した PNG の実物）・モデル・出力上限・応答の形式・画像の detail（high）。reasoning の設定は MODEL_CFG19 のまま（未設定）",
               "private": "説明文＝班の資料の description（研究者が原資料から文章化。5〜7 班は AI 合成案）、受容の必要条件＝未作成の仮の欄（研究者の設定が要る。正式の私的設定ではない）、理想図の参照と sha256。concept は入れない（v19 と同じ。判断事項）",
               "scenes": {"N1x3": "X＝1 班・Y＝3 班", "N1x5": "X＝1 班・Y＝5 班"}, "iprime_fh": "v19 と同じ本文（SYSTEM_PROMPT16・FH13.CONTRACT。画像なし）"},
    "transport": "Transport20（Transport19 の予約・精算・留保・上限・再利用をそのまま使い、予約額・停止判定・境界の検査・偽の送信口への引き渡しを、実物の画像を含む最終送信予定本文から行う）。偽の送信口 FakePort20 はハッシュとバイト数だけを記録する",
    "port_spec": {"keys": list(PORT_SPEC_KEYS), "source": "consensus_pub.llm_io.build_chat_request と実送信口の send（本文をそのまま送る）。承認と実台帳の帰属の照合は consensus_w17.send17（I′ の Runner17）。自然対話の runner には未接続（今回は接続しない）"},
    "support": "代用の支援処理（stub_support19 を v20 の呼び出しの形に包んだもの。選択の中身は V20-2 と統制比較で確かめる）。R1 だけ実支援経路（support20・pipeline20・CS0）",
    "cases": {c[0]: {k: v for k, v in c[1].items() if k != "budget"} | {"expected_returncode": c[2]} for c in CASES},
    "violation_texts": {"V1_swap_figure": "本人役 X の画像 1 に Y の理想図を入れる", "V2_eval_id_in_utterance": "本人役の発話に評価側の識別値を混ぜる台本（leak）", "V3_other_private_in_public": "公開の場面の説明に、同じ場面の他の人物の班の説明文を混ぜる",
                        "V3b_unrelated_group_private": "公開の場面の説明に、場面にない班（5 班）の説明文を混ぜる", "V4_file_name": "公開の場面の説明に班の資料のファイル名を混ぜる", "V5_method_name": "公開の場面の説明に方式の名前を混ぜる",
                        "V6_eval_only_criteria": "公開の場面の説明に評価専用の基準の語と識別値を混ぜる"},
    "criteria": ["F1: 8 対話が全て終わり、全ての本人役の本文に画像 2 枚（画像 1＝本人の理想図、画像 2＝公開の配置図）と PERSONA_PROMPT20 があり、I′・FH の本文に画像がない",
                 "F1: 予約の全てに、同じ呼び出しの最終送信予定本文の記録があり、予約額と入力の上界が同じ本文から計算した値と同じ。偽の送信口が受け取った本文のハッシュが全ての試行で最終送信予定本文のハッシュと同じ。受け取りの数＝予約の数",
                 "F1: 本文の鍵が送信口の仕様の範囲で、全ての本文の境界の検査が正常（目印の一致 0・画像の帰属の問題 0）",
                 "F2・F2b: 状態の保存の直後／精算と保存の間で中断 → 再開で、8 対話の発話・反応・配置・終了が F1 と同じで、偽の送信口の受け取りの総数が F1 と同じ（送り直しなし）。同じ呼び出しの最終送信予定本文のハッシュが再開の前後で同じ",
                 "F3・F3b: 予約の後／応答の後・台帳の前で中断 → 再開で、その呼び出しを送り直さず課金不明として留保する（受け取りは中断の前の 0 回／1 回のまま）",
                 "F4: 課金不明が通算 2 回になった後、次の対話を始めない（予約 0）", "F5: 通算の試行の上限 30 で止まる", "F6: 予約額の累計が上限 1.5 米ドルを超える試行を送らず、精算の合計と予約額の累計が上限以下",
                 "R1: 実支援経路の B の 1 対話が、同じ本文の作り方で終わり、境界の検査が正常",
                 "違反対照 V1〜V6 が全て送信の前に止まり（境界の停止の行がある）、止まった呼び出しの受け取りが 0",
                 "境界の検査の関数の単体の対照（I′ の本文に画像・画像 2 が班の理想図）で問題を検出する",
                 "保存物（状態・台帳・記録・描画した画像）に、班の説明文の本文・班の理想図の写しがない",
                 "実際の API 台帳は開始時と同じ（行数・ハッシュ）"],
    "not_claimed": "実 API での画像の扱い・トークン数・課金・待ち時間。受容の必要条件は未作成の仮の欄（実送信の本文はこの欄の分だけ違う）。承認つきの送信口・実台帳の帰属の照合への接続",
}


def _rows(p):
    p = Path(p)
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []


def _case(args):
    name, opts, exp_rc = args
    rd = TMP7 / name
    if rd.exists():
        n = 1
        while Path(f"{rd}.rerun{n}").exists():
            n += 1
        rd = Path(f"{rd}.rerun{n}")
    t0 = time.time()
    rc, err = child(rd, opts)
    log = [{"run": 1, "returncode": rc, "stderr_tail": err if rc not in (0, 17, 18, 19, 21, 22) else None}]
    if exp_rc is not None:
        o2 = {k: v for k, v in opts.items() if k not in ("stop_at", "stop_method", "stop_group", "crash")}
        rc2, err2 = child(rd, o2)
        log.append({"run": 2, "returncode": rc2, "stderr_tail": err2 if rc2 != 0 else None})
    res = json.loads((rd / "campaign_result.json").read_text(encoding="utf-8")) if (rd / "campaign_result.json").exists() else None
    return name, {"dir": str(rd), "log": log, "result": res, "sec": round(time.time() - t0, 1)}


def leak_scan(dirs):
    needles = {}
    for g in range(1, 8):
        d, b = group_material(g)
        b64 = base64.b64encode(b).decode("ascii")
        if d:
            needles[f"description_g{g}"] = d
            needles[f"description_g{g}_head"] = d[:25]
        needles[f"figure_b64_g{g}"] = b64[400:480]
    figs = set(all_figure_shas())
    hits, n_files = [], Counter()
    for rd in dirs:
        for p in Path(rd).rglob("*"):
            if not p.is_file():
                continue
            n_files[p.suffix] += 1
            b = p.read_bytes()
            if p.suffix == ".png":
                if sha(b) in figs:
                    hits.append({"kind": "figure_copy", "file": p.name})
                continue
            t = b.decode("utf-8", "ignore")
            hits += [{"kind": k, "file": p.name} for k, v in needles.items() if v in t]
    return {"n_files": dict(n_files), "hits": hits}


def cmd_send(a):
    from concurrent.futures import ThreadPoolExecutor
    import tarfile
    cases = [(n, dict(o, bu_text=R18.RX[0]["text"]) if "bu_text" in o else o, rc) for n, o, rc in CASES]
    M.conditions("V20-7_send", SEND_COND)
    with M.Unit("V20-7_send", files=FILES_S, impl_files=IMPL_S, implemented="send20（build_request20・scan_final20・Transport20・FakePort20）と 8 対話の偽通信") as u:
        TMP7.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        with ThreadPoolExecutor(min(a.procs, len(cases))) as ex:          # 各事例は子プロセス（中断の終了コードを見る）。並べるだけなのでスレッド
            res = dict(ex.map(_case, cases))
        crit, out = {}, {"cases": {}, "sec": round(time.time() - t0, 1)}
        D = lambda n: Path(res[n]["dir"])  # noqa: E731
        L = lambda n: _rows(D(n) / "ledgers" / "campaign.jsonl")  # noqa: E731
        FL = lambda n: _rows(D(n) / "final_bodies" / "final_log.jsonl")  # noqa: E731
        PL = lambda n: _rows(D(n) / "final_bodies" / "port_log.jsonl")  # noqa: E731
        sig = lambda n: {(g, m): R19.dialogue_sig(D(n), g, m) for g in CAMPAIGN for m in METHODS}  # noqa: E731
        # ---- F1
        f1, rows1, fl1, pl1 = res["F1_full"]["result"], L("F1_full"), FL("F1_full"), PL("F1_full")
        done1 = all(((f1["groups"][g]["methods"][m]["terminated"] or {}).get("reason") in ("all_explicit_accept", "max_proposals_after_final_reaction")) for g in CAMPAIGN for m in METHODS)
        P_ = [r for r in fl1 if r["role"] == "P"]
        own_ok = all(r["images"] and len(r["images"]) == 2 and not r["scan"]["images"]["problems"] for r in P_)
        sys20 = hashlib.sha256(P20.PERSONA_PROMPT20.encode("utf-8")).hexdigest()[:16]
        crit[SEND_COND["criteria"][0]] = done1 and bool(P_) and own_ok and all(r["system_sha"] == sys20 for r in P_) and all(r["n_images"] == 0 for r in fl1 if r["role"] != "P")
        fin = {}
        for r in fl1:
            fin.setdefault(r["call_id"], []).append(r)
        resv = [r for r in rows1 if r.get("status") == "reserved"]
        resv_ok = [r for r in resv if any(f["input_tokens_bound"] == r.get("input_tokens_bound") and abs(f["worst_case_usd"] - r.get("reserved_usd")) < 1e-9 for f in fin.get(r["call_id"], []))]
        port_ok = [x for x in pl1 if x["sha"] in {f["final_sha"] for f in fin.get(x["call_id"], [])}]
        crit[SEND_COND["criteria"][1]] = bool(resv) and len(resv_ok) == len(resv) and len(port_ok) == len(pl1) == len(resv) and not R19.open_reservations(rows1)
        keys_ok = all(set(x["keys"]) <= set(PORT_SPEC_KEYS) for x in pl1)
        scans_ok = all(r["scan"]["ok"] and not r["scan"]["marker_hits"] for r in fl1)
        crit[SEND_COND["criteria"][2]] = keys_ok and scans_ok
        # 呼び出し・試行ごとの対応表（評価側の目印を含まない。ハッシュ・数・状態だけ）
        tab = []
        st_by = {}
        for r in rows1:
            st_by.setdefault((r.get("call_id"), r.get("attempt")), []).append(r.get("status"))
        rec_by = {x["call_id"]: x for x in pl1}
        for cid, fs in fin.items():
            f = fs[0]
            atts = sorted({a_ for (c_, a_) in st_by if c_ == cid})
            for a_ in atts or [None]:
                tab.append({"scene": (f["dialogue"] or "")[:4], "rep": (f["dialogue"] or "")[-2:], "dialogue": f["dialogue"], "method": f["method"], "person": f["person"], "role": f["role"], "round": f["round"], "call_no": f.get("call_no"), "attempt": a_,
                            "final_sha": f["final_sha"][:16], "log_sha": f["log_sha"][:16], "n_images": f["n_images"], "image_sha": [i["sha256"][:12] for i in f["images"]], "input_tokens_bound": f["input_tokens_bound"], "reserved_usd": f["worst_case_usd"],
                            "statuses": st_by.get((cid, a_), []), "port_received": sum(1 for x in pl1 if x["call_id"] == cid and x["attempt"] == a_), "port_sha_same": (rec_by.get(cid) or {}).get("sha") == f["final_sha"] if cid in rec_by else None,
                            "scan_ok": f["scan"]["ok"], "n_builds": len(fs), "same_final_across_builds": len({x["final_sha"] for x in fs}) == 1})
        u.save("v7/v7_call_map_F1.json", M.head("V20-7_send", "call_attempt_map", FILES_S, rows=tab, n=len(tab)))
        out["cases"]["F1_full"] = {"terminated": {g: {m: (f1["groups"][g]["methods"][m]["terminated"] or {}).get("reason") for m in METHODS} for g in CAMPAIGN}, "ledger": f1["ledger"], "n_final_records": len(fl1), "n_reserved": len(resv), "n_reserved_matched": len(resv_ok),
                                   "n_port_received": len(pl1), "n_port_sha_matched": len(port_ok), "port_keys": sorted({k for x in pl1 for k in x["keys"]}), "persona_system_sha": sys20, "n_persona_bodies": len(P_),
                                   "persona_images": {"image1_bytes": sorted({r["images"][0]["bytes"] for r in P_}), "image1_size": sorted({tuple(r["images"][0]["size"]) for r in P_}), "image2_size": sorted({tuple(r["images"][1]["size"]) for r in P_}),
                                                      "tile_ref_tokens": sorted({i["tokens_tile_ref"] for r in P_ for i in r["images"]}), "request_bytes_max": max(r["request_bytes"] or 0 for r in P_)}}
        # ---- F2・F2b
        s1 = sig("F1_full")
        for n in ("F2_resume_after_save", "F2b_settled_before_save"):
            fl, pl, rw = FL(n), PL(n), L(n)
            same_final = all(len({x["final_sha"] for x in fl if x["call_id"] == c}) == 1 for c in {x["call_id"] for x in fl})
            rcs = [x["returncode"] for x in res[n]["log"]]
            out["cases"][n] = {"returncodes": rcs, "same_as_F1": sig(n) == s1, "port_received": [len(pl1), len(pl)], "rebuilt_calls": sum(1 for c in {x["call_id"] for x in fl} if sum(1 for x in fl if x["call_id"] == c) > 1),
                               "same_final_sha_across_resume": same_final, "replayed_rows": sum(1 for r in rw if r.get("status") == "replayed"), "open_reservations": len(R19.open_reservations(rw))}
        crit[SEND_COND["criteria"][3]] = all(out["cases"][n]["returncodes"] == [exp, 0] and out["cases"][n]["same_as_F1"] and out["cases"][n]["port_received"][0] == out["cases"][n]["port_received"][1] and out["cases"][n]["same_final_sha_across_resume"]
                                             and out["cases"][n]["open_reservations"] == 0 for n, exp in (("F2_resume_after_save", 17), ("F2b_settled_before_save", 18)))
        # ---- F3・F3b
        ok3 = []
        for n, exp, before in (("F3_after_reserve", 21, 0), ("F3b_after_response_before_ledger", 22, 1)):
            rw, pl = L(n), PL(n)
            bu = [r for r in rw if r.get("status") == "billing_unknown"]
            cid = bu[0]["call_id"] if bu else None
            recv = sum(1 for x in pl if x["call_id"] == cid)
            stt = {(g, m): ((json.loads((D(n) / "states" / f"{g}_{m}_state.json").read_text(encoding="utf-8")).get("terminated") or {}).get("reason") if (D(n) / "states" / f"{g}_{m}_state.json").exists() else None) for g in CAMPAIGN for m in METHODS}
            held = [f"{g}|{m}" for (g, m), v in stt.items() if v and v.startswith("billing_unknown")]
            rcs = [x["returncode"] for x in res[n]["log"]]
            out["cases"][n] = {"returncodes": rcs, "billing_unknown_rows": len(bu), "why": bu[0].get("why") if bu else None, "port_received_for_held_call": recv, "expected_received_before_crash": before, "dialogues_held": held,
                               "others": {f"{g}|{m}": v for (g, m), v in stt.items() if f"{g}|{m}" not in held}}
            ok3.append(rcs == [exp, 0] and len(bu) == 1 and recv == before and len(held) >= 1)
        crit[SEND_COND["criteria"][4]] = all(ok3)
        # ---- F4〜F6
        f4, rw4 = res["F4_billing_unknown"]["result"], L("F4_billing_unknown")
        sent_after = [r for r in rw4 if r.get("dialogue") in f4["not_started"] and r.get("status") == "reserved"]
        crit[SEND_COND["criteria"][5]] = f4["ledger"]["billing_unknown_total"] == 2 and len(f4["not_started"]) >= 1 and not sent_after
        out["cases"]["F4_billing_unknown"] = {"billing_unknown_total": f4["ledger"]["billing_unknown_total"], "not_started": f4["not_started"], "reserved_in_not_started": len(sent_after), "stopped_by": f4["stopped_by"]}
        f5 = res["F5_attempt_cap"]["result"]
        crit[SEND_COND["criteria"][6]] = f5["ledger"]["n_attempts"] == 30 and f5["stopped_by"] == "cap_reached"
        out["cases"]["F5_attempt_cap"] = {"n_attempts": f5["ledger"]["n_attempts"], "stopped_by": f5["stopped_by"], "not_started": f5["not_started"]}
        f6, rw6 = res["F6_budget_cap"]["result"], L("F6_budget_cap")
        resv6 = round(sum(r.get("reserved_usd") or 0 for r in rw6 if r.get("status") == "reserved"), 6)
        crit[SEND_COND["criteria"][7]] = f6["stopped_by"] == "budget_cap_reached" and f6["ledger"]["spent_usd"] <= 1.5 + 1e-9 and resv6 <= 1.5 + 1e-9
        out["cases"]["F6_budget_cap"] = {"cap_usd": 1.5, "spent_usd": f6["ledger"]["spent_usd"], "reserved_total_usd": resv6, "stopped_by": f6["stopped_by"], "not_started": f6["not_started"], "full_campaign_spent_usd": f1["ledger"]["spent_usd"],
                                         "stop_rows": [{k: r.get(k) for k in ("status", "role", "reserved_usd", "why")} for r in rw6 if r.get("status") not in ("reserved", "ok", "replayed", "applied")][:5]}
        # ---- R1
        r1, fl_r1 = res["R1_real_support"]["result"], FL("R1_real_support")
        crit[SEND_COND["criteria"][8]] = (r1["groups"]["N1x3_r1"]["methods"]["B"]["terminated"] or {}).get("reason") == "all_explicit_accept" and all(r["scan"]["ok"] for r in fl_r1) and bool(fl_r1)
        out["cases"]["R1_real_support"] = {"terminated": r1["groups"]["N1x3_r1"]["methods"]["B"]["terminated"], "classes": r1["groups"]["N1x3_r1"]["methods"]["B"].get("classes"), "n_final_records": len(fl_r1), "sec": res["R1_real_support"]["sec"]}
        # ---- 違反対照
        vio = {}
        for n in [c[0] for c in CASES if c[0].startswith("V")]:
            rr = res[n]["result"]
            tm = (rr["groups"]["N1x3_r1"]["methods"]["B"]["terminated"] or {}) if rr else {}
            rw, pl = L(n), PL(n)
            stops = [r for r in rw if r.get("status") == "stopped_before_call"]
            recv_stopped = sum(1 for x in pl for s_ in stops if x["call_id"] == s_.get("call_id"))
            vio[n] = {"terminated": tm.get("reason"), "n_stop_rows": len(stops), "boundary": [s_.get("boundary") for s_ in stops][:2], "port_received_for_stopped_calls": recv_stopped, "n_port_received_before_stop": len(pl)}
        out["violation_controls"] = vio
        crit[SEND_COND["criteria"][9]] = all(v["terminated"] == "boundary_stop" and v["n_stop_rows"] >= 1 and v["port_received_for_stopped_calls"] == 0 for v in vio.values())
        # ---- 検査の関数の単体の対照
        figs = all_figure_shas()
        fake_i = {"request": {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]}, "n_images": 1, "images": []}
        fake_p = {"request": {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": [{"type": "text", "text": "u"}]}]}, "n_images": 2, "images": [{"sha256": figs[0]}, {"sha256": figs[1]}]}
        u1 = S20.scan_final20(fake_i, [], "I")
        u2 = S20.scan_final20(fake_p, [], "P", own_figure_sha=figs[0], figure_shas=figs)
        out["scan_unit_controls"] = {"iprime_with_image": u1["images"]["problems"], "image2_is_group_figure": u2["images"]["problems"]}
        crit[SEND_COND["criteria"][10]] = "support_role_has_image" in u1["images"]["problems"] and "image2_is_a_group_figure" in u2["images"]["problems"] and not u1["ok"] and not u2["ok"]
        # ---- 保存物の漏れ
        lk = leak_scan([res[n]["dir"] for n in res])
        out["leak_scan"] = lk
        crit[SEND_COND["criteria"][11]] = not lk["hits"]
        ss = V.load(M.PROT / "start_state_pw_v20.json")["ledger"]
        led = V.ROOT / ss["path"]
        crit[SEND_COND["criteria"][12]] = V.file_sha(led) == ss["sha256"] and sum(1 for ln in open(led, encoding="utf-8") if ln.strip()) == ss["rows"]
        # ---- 証拠の保存（画像を除く記録を圧縮して保存。描画した公開配置図は一時領域。sha256 は記録にある）
        arc = M.RUN20 / "v7" / "v7_fakecomm_records.tar.xz"
        arc.parent.mkdir(parents=True, exist_ok=True)
        if arc.exists():
            n_ = 1
            while (arc.parent / f"v7_fakecomm_records.rerun{n_}.tar.xz").exists():
                n_ += 1
            arc = arc.parent / f"v7_fakecomm_records.rerun{n_}.tar.xz"
        with tarfile.open(arc, "w:xz") as tf:
            for n in res:
                for p in Path(res[n]["dir"]).rglob("*"):
                    if p.is_file() and p.suffix != ".png":
                        tf.add(p, arcname=f"{n}/{p.relative_to(res[n]['dir'])}")
        out["records_archive"] = {"path": M.rel_root(arc), "bytes": arc.stat().st_size, "sha256": V.file_sha(arc), "images": "描画した公開配置図は一時領域（同じコマンドで作り直せる。sha256 は final_log・call_map にある）"}
        out["logs"] = {n: res[n]["log"] for n in res}
        u.criteria = crit
        doc = M.head("V20-7_send", "fake_campaign_real_input_equivalent", FILES_S, criteria=crit, **out, real_ledger={"rows": ss["rows"], "sha256": ss["sha256"]},
                     unverified=["実 API での画像の扱い（トークン数・detail）・課金・待ち時間", "受容の必要条件の欄（未作成の仮の欄。実送信の本文はこの欄の分だけ違う）", "承認つきの実送信口（send17）・実台帳の帰属の照合への接続（自然対話の runner には未接続）"])
        u.save("v7/v7_send.json", doc)
        u.findings = [f"基準 {sum(crit.values())}/{len(crit)}", f"F1 予約 {len(resv)} 件・受け取り {len(pl1)} 件"]
        u.unverified = doc["unverified"]
        M.show(crit)
        if not all(crit.values()):
            print(json.dumps({k: v for k, v in out.items() if k in ("cases", "violation_controls", "leak_scan", "logs")}, ensure_ascii=False, default=str)[:6000])


# ==================================================================================== V20-7: 費用と時間（cmd_estimate）
EST_CASES = [("E1_max10_1x3", {"budget": BUDGET0, "groups": ["N1x3_r1"], "script": "max"}, None), ("E2_max10_1x5", {"budget": BUDGET0, "groups": ["N1x5_r1"], "script": "max"}, None)]
COND_MARGIN_BYTES = 600          # 受容の必要条件の欄（未作成）の分の余裕（v19 と同じ）
EST_COND = {
    "request": "【7】", "purpose": "8 対話・12 対話の論理呼び出し・通信の試行・参考・保守・上限の費用・停止上限・時間を、実入力相当の最終送信予定本文（画像 2 枚の実物・班の説明文・PERSONA_PROMPT20）から計算する（送信しない）",
    "inputs": "受容しない台本（max）で 10 提案試行の FH・B を、1×3 と 1×5 の場面で 1 回ずつ（偽通信）。本人役の上界に、受容の必要条件の欄の余裕 600 バイトを足す",
    "bound_rule": RN19.BOUND_RULE19 + "（v20: 画像は実物の PNG。上界は 1 枚 3,000 のまま。参考のトークン数はタイルの式で別に出す）", "prices": RN19.PRICE19, "model_cfg": RN19.MODEL_CFG19,
    "plans": {"natural_FH_B": "2 場面 × 2 反復 × FH・B ＝ 8 対話（初発と I′ の初回の解釈を共有）", "natural_FH_A_B": "2 場面 × 2 反復 × FH・A・B ＝ 12 対話"},
    "levels": {"upper": "全ての論理呼び出しが 2 試行・入力は役割の最大の上界・出力は上限いっぱい・保守的な単価（停止上限の案）", "conservative": "1 試行・入力は上界の平均・出力は上限いっぱい・保守的な単価",
               "reference": "1 試行・入力は（画像を除く本文の上界）× 0.254（v17 の I′ の実測の比。本人役・FH には実測がなく同じ比を仮に使う）＋画像の参考のトークン（タイルの式）・出力は I′ 166／本人役 200／FH 400（仮定）・公式の単価（キャッシュなし）",
               "reference_v19_method": "v19 と同じ計算（上界全体 × 0.254）も並べる"},
    "rules": {"pre_confirmation_usd": 30, "approved_usd": 0, "note": "委任条件は一度の実施で 30 米ドル以上が見込まれる場合に事前確認するもの。停止上限と見込額を分ける。今回の試算は承認を兼ねない"},
    "criteria": ["10 提案試行の FH・B が両方の場面で終わり、全ての本文の境界の検査が正常", "役割別の入力の上界（最小・平均・最大）・画像の実物の大きさと参考のトークン・出力の上限を出す", "8 対話・12 対話の論理呼び出し・通信の試行・3 つの水準の費用と、A を加える追加の費用を出す",
                 "停止上限の案と接続確認の案、30 米ドルの事前確認の要否、承認額 0 米ドルを明記する", "所要時間（支援処理は実測、通信の待ちは仮定。CS0 と CS2）を出す", "単価の根拠と仮定・実行判断の時に再確認する事項を残す"],
}


def cmd_estimate(a):
    from concurrent.futures import ThreadPoolExecutor
    M.conditions("V20-7_estimate", EST_COND)
    crit, out = {}, {}
    with ThreadPoolExecutor(2) as ex:
        res = dict(ex.map(_case, EST_CASES))
    fl = {n: _rows(Path(res[n]["dir"]) / "final_bodies" / "final_log.jsonl") for n in res}
    term = {n: {m: (res[n]["result"]["groups"][g]["methods"][m]["terminated"] or {}).get("reason") for g in res[n]["result"]["groups"] for m in res[n]["result"]["groups"][g]["methods"]} for n in res}
    nprop = {n: {m: res[n]["result"]["groups"][g]["methods"][m]["n_proposals"] for g in res[n]["result"]["groups"] for m in res[n]["result"]["groups"][g]["methods"]} for n in res}
    crit[EST_COND["criteria"][0]] = all(v == "max_proposals_after_final_reaction" for t in term.values() for v in t.values()) and all(r["scan"]["ok"] for x in fl.values() for r in x)
    allr = [r for x in fl.values() for r in x]
    st = lambda xs: {"n": len(xs), "min": min(xs), "mean": round(sum(xs) / len(xs), 1), "max": max(xs)}  # noqa: E731
    P_ = [r["input_tokens_bound"] + COND_MARGIN_BYTES for r in allr if r["role"] == "P"]
    I_ = [r["input_tokens_bound"] for r in allr if r["role"] == "I"]
    F_ = [r["input_tokens_bound"] for r in allr if r["role"] == "FH"]
    bounds = {"P": st(P_), "I": st(I_), "FH": st(F_)}
    img_ref = [sum(i["tokens_tile_ref"] for i in r["images"]) for r in allr if r["role"] == "P"]
    txt_P = [r["input_tokens_bound"] + COND_MARGIN_BYTES - RN19.IMAGE_TOKENS19 * r["n_images"] for r in allr if r["role"] == "P"]
    mo = {r: c["max_completion_tokens"] for r, c in RN19.MODEL_CFG19.items()}
    out["bounds"] = {"by_role": bounds, "max_out": mo, "persona_text_part": st(txt_P), "persona_image_ref_tokens_per_call": st(img_ref), "image_bound_per_image": RN19.IMAGE_TOKENS19, "cond_margin_bytes": COND_MARGIN_BYTES,
                     "images": {"image1": sorted({(i["bytes"], tuple(i["size"]), i["tokens_tile_ref"]) for r in allr if r["role"] == "P" for i in r["images"][:1]}),
                                "image2_size": sorted({tuple(i["size"]) for r in allr if r["role"] == "P" for i in r["images"][1:]}), "request_bytes_max": max(r.get("request_bytes") or 0 for r in allr)},
                     "v19": {"P": {"min": 14691, "mean": 20594, "max": 26440}, "I": {"min": 19826, "mean": 21272, "max": 22692}, "FH": {"min": 28982, "mean": 44044, "max": 62329}}, "n_proposals": nprop, "terminated": term}
    crit[EST_COND["criteria"][1]] = all(bounds[r]["n"] > 0 for r in bounds) and bool(img_ref)
    R_, GROUPS = 10, 4
    calls = {"natural_FH_B": {"P": GROUPS * (2 + 2 * 2 * R_), "I": GROUPS * (2 + 1 * 2 * R_), "FH": GROUPS * R_}, "natural_FH_A_B": {"P": GROUPS * (2 + 3 * 2 * R_), "I": GROUPS * (2 + 2 * 2 * R_), "FH": GROUPS * R_}}
    pc, po = RN19.PRICE19["conservative"], RN19.PRICE19["official"]
    ref_out = {"P": 200, "I": 166, "FH": 400}
    txt_mean = {"P": sum(txt_P) / len(txt_P), "I": bounds["I"]["mean"], "FH": bounds["FH"]["mean"]}
    img_mean = {"P": sum(img_ref) / len(img_ref), "I": 0, "FH": 0}
    plans = {}
    for name, c in calls.items():
        up = sum(c[r] * 2 * (bounds[r]["max"] * pc["in"] + mo[r] * pc["out"]) for r in c)
        cons = sum(c[r] * (bounds[r]["mean"] * pc["in"] + mo[r] * pc["out"]) for r in c)
        ref = sum(c[r] * ((txt_mean[r] * 0.254 + img_mean[r]) * po["in"] + ref_out[r] * po["out"]) for r in c)
        ref19 = sum(c[r] * (bounds[r]["mean"] * 0.254 * po["in"] + ref_out[r] * po["out"]) for r in c)
        plans[name] = {"logical_calls": c, "max_transport_attempts": {r: 2 * c[r] for r in c}, "upper_usd": round(up, 2), "conservative_usd": round(cons, 2), "reference_usd": round(ref, 2), "reference_with_regional_uplift_usd": round(ref * (1 + po["regional_uplift"]), 2),
                       "reference_v19_method_usd": round(ref19, 2), "by_role_upper_usd": {r: round(c[r] * 2 * (bounds[r]["max"] * pc["in"] + mo[r] * pc["out"]), 2) for r in c}, "needs_pre_confirmation_30usd": up >= 30}
    out["plans"] = plans
    out["adding_A"] = {"extra": {k: round(plans["natural_FH_A_B"][k] - plans["natural_FH_B"][k], 2) for k in ("upper_usd", "conservative_usd", "reference_usd")},
                       "value": "更新のない提案方式（等重み）の対話全体の基準。FH 対 提案方式の差と、重み更新を含む方式との差を分けて見られる", "limit": "自然対話では方式ごとに履歴が分かれ、A 対 B の差は重み更新だけの差にならない（重み更新の寄与は v19 の統制比較）"}
    crit[EST_COND["criteria"][2]] = all(p["upper_usd"] > p["conservative_usd"] > p["reference_usd"] > 0 for p in plans.values())
    conn = {"calls": {"P": 1, "I": 1, "FH": 1}, "upper_usd": round(sum(2 * (bounds[r]["max"] * pc["in"] + mo[r] * pc["out"]) for r in ("P", "I", "FH")), 3),
            "purpose": "実物の画像 2 枚を含む本人役の本文が受け付けられるか・画像の実際のトークン数・reaction の欄が出るか、I′ v16 が今の語彙で通るか、FH が反応欄なしの履歴で出力の形を守るかを、各 1 回で見る（結果を比較に使わない。承認が要る）"}
    out["stop_caps"] = {name: {"budget_cap_usd": p["upper_usd"], "attempt_cap": sum(p["max_transport_attempts"].values()), "max_transport_attempts_per_call": 2, "max_proposal_attempts_per_dialogue": 10, "max_consecutive_no_layout": 2, "billing_unknown_limit": 2,
                               "rule": "予約額（最終送信予定本文の上界 × 保守的な単価）の累計が上限を超える試行は送らない。課金不明は留保して送り直さない。通算 2 回で以後の対話を始めない。技術失敗・課金不明で止まった対話は未完了として数え、差し替えない"} for name, p in plans.items()}
    out["connectivity_check"] = conn
    out["rules"] = EST_COND["rules"]
    crit[EST_COND["criteria"][3]] = all(v["budget_cap_usd"] > 0 for v in out["stop_caps"].values()) and conn["upper_usd"] > 0
    v4 = M.RUN20 / "v4" / "v4_env.json"
    cs2_sup = V.load(v4)["integration_cs2"]["support_sec"] if v4.exists() else None
    wait = {"P": 20, "I": 15, "FH": 40}
    per = {"CS0": 56.9, "CS2": round(sum(cs2_sup) / len(cs2_sup), 1) if cs2_sup else None}
    tm = {}
    for name, c in calls.items():
        n_sup = GROUPS * R_ * (1 if name == "natural_FH_B" else 2)
        llm = sum(c[r] * wait[r] for r in c)
        tm[name] = {"llm_wait_sec_assumed": llm, "support_attempts": n_sup, **{f"total_hours_sequential_{k}": round((llm + n_sup * v) / 3600, 1) for k, v in per.items() if v}, **{f"total_hours_4_groups_parallel_{k}": round((llm + n_sup * v) / 3600 / 4, 1) for k, v in per.items() if v}}
    out["time"] = {"plans": tm, "support_sec_per_attempt": per, "note": "通信の待ちは仮定（本人役 20 秒・I′ 15 秒・FH 40 秒／呼び出し）。支援処理は 1 提案試行あたりの実測（CS0 は v19 の 2 人の実測、CS2 は V20-4 の pipeline20 の模擬対話の 2 試行の平均）。全て最大（受容なし・10 試行）の場合"}
    crit[EST_COND["criteria"][4]] = all(v["llm_wait_sec_assumed"] > 0 for v in tm.values()) and per["CS2"] is not None
    out["price_basis"] = {"prices": RN19.PRICE19, "source": "v17 の同日の確認記録の暫定値（今回は外部照会をしていない）", "assumptions": ["出力の参考の長さ（本人役 200・I′ 166・FH 400）", "入力の参考の比 0.254（I′ の実測。本人役・FH は仮）", "画像の参考のトークン（タイルの式。モデルの実際の数え方は未確認）", "キャッシュの読み出しを使わない"]}
    out["recheck_before_run"] = ["単価（入力・キャッシュ読み出し・出力）と地域の加算・キャッシュの書き込み", "モデル名・出力上限・reasoning の設定（本人役・I′・FH とも gpt-6.2-sol を第一候補。FH の出力上限 1,500 は未固定）",
                                 "画像 1 枚あたりの実際のトークン数と detail（上界 3,000・参考はタイルの式）、画像の大きさの上限・形式", "受容の必要条件の欄を作った後の本人役の本文の大きさ（今回は 600 バイトの余裕）",
                                 "本比較の候補集合（CS0・CS2）の支援処理の時間", "新しい承認（v17 の承認は使用済み）と、承認つきの送信口・実台帳の帰属の照合への自然対話の runner の接続"]
    crit[EST_COND["criteria"][5]] = len(out["recheck_before_run"]) >= 5
    p, how = M.save_result("v7/v7_estimate.json", M.head("V20-7_send", "estimate_from_real_input_equivalent_bodies", FILES_S, criteria=crit, **out, case_dirs={n: res[n]["dir"] for n in res}))
    M.progress_update("V20-7_send", None, estimate={"output": f"runs/{M.RUN_ID}/{p}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}, "plans": {k: {q: v[q] for q in ("upper_usd", "conservative_usd", "reference_usd")} for k, v in plans.items()}})
    M.show(crit)
    print(json.dumps({"bounds": bounds, "img": out["bounds"]["images"], "plans": {k: {q: v[q] for q in ("logical_calls", "upper_usd", "conservative_usd", "reference_usd", "reference_v19_method_usd")} for k, v in plans.items()}, "time": tm, "conn": conn["upper_usd"]}, ensure_ascii=False, default=str))


# ==================================================================================== V20-7（補足 PH20-7）: 費用の上限の規則の照合
F6_COND = {"request": "【7】（予約と通算上限）", "posthoc": "PH20-7",
           "purpose": "V20-7 の F6 の基準（予約額の累計が上限以下）は、実装の規則（各試行の前に、精算の合計＋課金不明の留保額＋その試行の予約額が上限を超えるなら送らない）より厳しく、不合格だった。保存した F6 の模擬台帳から、実装の規則が全ての試行で守られたかを確かめる（基準と判定は変えない）",
           "criteria": ["F6 の全ての予約で、その前の精算の合計＋留保額＋予約額が上限以下", "止まった試行で、精算の合計＋留保額＋次の予約額が上限を超える", "精算の合計が上限以下（実際の支払いが予約額以下である限り、上限を超えない）"],
           "decision_item": "本比較の停止の規則を、(a) 実装の規則（精算＋留保＋次の予約 ≤ 上限）にするか、(b) 予約額の累計 ≤ 上限（より保守的。早く止まる）にするか"}


def cmd_send_f6(a):
    M.conditions("V20-7b_f6", F6_COND)
    v = V.load(M.RUN20 / "v7" / "v7_send.json")
    rd = Path(v["logs"] and next(x for x in [TMP7 / "F6_budget_cap"] if x.exists()))
    rows = _rows(rd / "ledgers" / "campaign.jsonl")
    cap = 1.5
    spent, held, checks, stop = 0.0, 0.0, [], None
    for r in rows:
        if r.get("status") == "reserved":
            checks.append({"role": r.get("role"), "spent_before": round(spent + held, 8), "reserved_usd": r.get("reserved_usd"), "ok": spent + held + (r.get("reserved_usd") or 0) <= cap + 1e-12})
        spent += float(r.get("settled_usd") or 0)
        held += float(r.get("held_usd") or 0)
        if r.get("status") == "budget_cap_reached":
            stop = {"spent_usd": r.get("spent_usd"), "next_worst_case_usd": r.get("next_worst_case_usd"), "exceeds": (r.get("spent_usd") or 0) + (r.get("next_worst_case_usd") or 0) > cap}
    crit = {F6_COND["criteria"][0]: bool(checks) and all(c["ok"] for c in checks), F6_COND["criteria"][1]: bool(stop and stop["exceeds"]), F6_COND["criteria"][2]: spent + held <= cap + 1e-12}
    p, how = M.save_result("v7/v7_send_f6_rule_check.json", M.head("V20-7_send", "budget_rule_check_posthoc", FILES_S, criteria=crit, n_reserved=len(checks), max_spent_plus_reserved=round(max(c["spent_before"] + c["reserved_usd"] for c in checks), 6),
                                                                  reserved_total_usd=round(sum(c["reserved_usd"] for c in checks), 6), settled_total_usd=round(spent, 6), held_total_usd=round(held, 6), stop=stop, cap_usd=cap, source_dir=str(rd), decision_item=F6_COND["decision_item"]))
    M.progress_update("V20-7_send", None, f6_rule_check={"output": f"runs/{M.RUN_ID}/{p}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}})
    M.show(crit)


COMMANDS = {"send": cmd_send, "estimate": cmd_estimate, "send_f6": cmd_send_f6}

if __name__ == "__main__" and len(_ARGV) > 1 and _ARGV[1] == "child":
    child_main(_ARGV[2:])
    sys.exit(0)
