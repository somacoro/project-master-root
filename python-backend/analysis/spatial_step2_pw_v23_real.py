"""pw-dev-v23 の実送信の入口（接続確認・予備実験）。既定は送信無効。

  準備（送信なし）   PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v23_real.py design  <connect|pilot>
  承認記録の作成     PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v23_real.py approve <connect|pilot>      （開始条件の確認記録 V23-5 と、pilot は接続確認の合格がある時だけ。一度だけ書く）
  実行               env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=<実行 ID> python analysis/spatial_step2_pw_v23_real.py run <connect|pilot>
  通しの練習         PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v23_real.py child <保存先> <設定の JSON>   （同じ組み立てで、127.0.0.1 の受け手・隔離した台帳・模擬承認。認証情報を読まない）

実行は、実行の許可（PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定）・実の承認記録・条件書と設計のハッシュ・実台帳の起点が全て合わなければ、何も書かず送らずに終わる。
旧スクリプトの読み込みが送信禁止の既定値を入れ直すので、起動の時の環境を先に控え、run の時だけ読み込みの後に戻す。
"""
import os
import sys

_ENV = {k: os.environ.get(k) for k in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API")}            # 他の読み込みより前に控える
_ARGV = sys.argv[:]
import copy  # noqa: E402
import json  # noqa: E402
import lzma  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v23_sim as SM  # noqa: E402
import spatial_step2_pw_report  # noqa: E402,F401  配置図の描画の時に遅れて読み込まれ、送信禁止の既定値を入れ直す旧スクリプト。許可の判定（restore_env）より前に読み込んでおく（PH23-6）
import spatial_step2_pw_v3_report  # noqa: E402,F401  〃

sys.argv = _ARGV
from plaza_backend.consensus_w17 import send17 as S17  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT22  # noqa: E402
from plaza_backend.consensus_w23 import connect23 as CN  # noqa: E402
from plaza_backend.consensus_w23 import control23 as CT  # noqa: E402
from plaza_backend.consensus_w23 import realport23 as RP  # noqa: E402

V, PERSONS, PS = M.V, SM.PERSONS, SM.PS
MODEL = CT.MODEL23
RUN_IDS = {"connect": "nd23-connect-20261222a", "pilot": "nd23-pilot-20261222a"}
PLANS = {"connect": [["N1x3_c1", ["CONNECT"]]], "pilot": [["N1x3_r1", ["FH", "B"]]]}
AP_DIR = M.PROT / "approvals"
READY = M.RUN23 / "v5" / "v5_ready.json"
real_dir = lambda unit: M.OUT23 / "runs" / RUN_IDS[unit]  # noqa: E731


COND_CONNECT = {
    "request": "【6】・【7】", "purpose": "予備実験と同じ本文の作り方・送信処理で、本人役・I′・FH を各 1 論理呼び出し送り、受理・出力の形・使用量・予約と精算・台帳・画像の対応・境界を確かめる",
    "calls": "本人役 X の初発（画像 2 枚）→ その発話の I′ → X の発話だけを履歴に入れた FH の 1 回目の提案", "limits": CT.UNIT_LIMITS23["connect"], "max_attempts_per_call": 2,
    "criteria": ["k1 3 役割の全てで、形式の正しい応答が得られた（2 試行目を含む。本人役が無発話なら I′ を呼べないので不合格）", "k2 使用量が全てあり、精算額と実台帳の行が 1 対 1 で一致する", "k3 課金不明がない", "k4 入力・出力の上界の超過がなく、精算額が予約額以下", "k5 境界の検査が全て通り、送信前の停止がない", "k6 本人役の画像が自分の班の研究用の図と現在の公開配置図の 2 枚で、ほかの役割に画像がない", "k7 応答のモデルが gpt-6.2-sol", "k8 停止の記録がない"],
    "recorded_not_judged": "発話の内容、I′ の根拠の中身・件数（正常な空を含む）、FH の提案の配置としての有効・無効。意味内容は合否にしない・送り直さない", "if_failed": "残りの呼び出し・予備実験を自動で行わず、報告する", "reuse": "この応答は予備実験で使わない"}
COND_PILOT = {
    "request": "【4】・【6】・【7】", "purpose": "本比較から独立した予備実験。実 LLM の自然対話で、発話から配置・反応までの経路が動くか、どのような調整過程が観測されるかを記録する",
    "dialogues": "境南 1 班×3 班、FH・B 各 1 対話。初発の公開発話を共有（FH の対話で作り、B で再利用）", "limits": CT.UNIT_LIMITS23["pilot"], "max_attempts_per_call": 2,
    "fixed": {"persona": "PERSONA_PROMPT21・区分つきの説明・研究用のゾーニング図。必要条件なし", "images": "自分の班の研究用の図と、現在の公開配置図", "environment": "CS2・1 案 2 操作まで・共通の終了判定", "max_proposals": 10, "stop": "配置のない試行が 2 回連続、最新の有効な同じ案への全員の明示の受容、10 提案試行の後の最後の反応", "iprime": "I′（v16 の指示文・形）の解釈は B だけが使う。FH には解釈・人物別記録・重み・採点・未公開の理由を渡さない"},
    "start": "接続確認の 8 項目が全て合格し、設計が開始条件の確認の時と同じ時だけ、別の承認記録で始める", "no_replacement": "早期終了・優先の表明なし・合意なし・技術的な未完了をそのまま記録する。意味上の成功を目的にやり直さない。条件変更後の差し替え・本比較への混入をしない",
    "criteria": ["承認記録・条件書・実台帳の照合が全て合った状態で始まった", "送信した試行・保存応答・実台帳の行が 1 対 1", "予算の規則 A を破った送信がない", "終わり方（合意・上限・配置なし・技術的な未完了・停止）を記録した"], "not_claimed": "各方式 1 対話。方式の優劣・頻度・一般化は主張しない"}


def real_requested(run_id):
    """起動の時の環境だけで決める（読み込みで入れ直された値は見ない）。"""
    return not _ENV["PLAZA_API_DISABLED"] and _ENV["PLAZA_STEP2_REAL_API"] == run_id


def restore_env(run_id):
    if not real_requested(run_id):
        raise SystemExit("実送信は無効（PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定の時だけ動く）。何も書かず、送っていない")
    os.environ.pop("PLAZA_API_DISABLED", None)
    os.environ["PLAZA_STEP2_REAL_API"] = run_id


def table_hook(tdir):
    """方式 B の採点表（全候補の未達数・人物別の効用・集約値・編集数・順位）を試行ごとに残す。候補の選択には影響しない。"""
    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        items = {p: sorted(cx["pms"][p].get("weights") or {}) for p in PERSONS}
        rows = {x["cand_id"]: [int(x["geom"] > 0), x["unmet_total"], round(x["total"], 9), x["n_edits"], x["rank"]] + [round(x["per_person"][p]["U"], 9) for p in PERSONS] + [[round(x["per_person"][p]["s"].get(i, 0.0), 6) for i in items[p]] for p in PERSONS] for x in r["rows"]}
        tdir.mkdir(parents=True, exist_ok=True)
        with lzma.open(tdir / f"{cx['next_id']}.json.xz", "wt", encoding="utf-8", preset=1) as f:
            json.dump({"items": items, "weights": {p: cx["pms"][p].get("weights") for p in PERSONS}, "rows": rows, "chosen": r["chosen"]}, f, ensure_ascii=False)
        return None
    return hook


def body_sink(run_dir):
    """最終の要求本文の保存（画像はハッシュ）。本人役の本文は私的な材料を含むので、限定領域に分ける。"""
    def f(role, tag, sha, body):
        d = Path(run_dir) / ("persona_and_evaluator_only/bodies" if role == "P" else "final_bodies/bodies")
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{tag['method']}_round{tag['round']}_{role}{'_' + tag['person'] if tag.get('person') else ''}_{sha[:12]}.json"
        if not p.exists():
            p.write_text(json.dumps({"final_sha": sha, "role": role, **tag, "request": body}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return f


class Run23(SM.Sim23):
    """実の実行と、その通しの練習（rehearsal）の共通の組み立て。違いは、送信口・台帳・承認記録・応答の由来の印だけ。"""

    def __init__(self, run_dir, unit, mode="fake", approval=None, opts=None, scripts=None, textmap=None):
        if mode not in ("fake", "real"):
            raise ValueError(mode)
        o = dict({"plan": PLANS[unit], "cs": "CS2", "support": "real", "unit": unit, "run_id": RUN_IDS[unit] if mode == "real" else SM.FAKE + unit, "port": "loopback"}, **(opts or {}))
        if mode == "real" and (opts or scripts):
            raise SystemExit("実の実行では、設定の上書き・台本を使わない")
        self.mode, self.ap = mode, approval
        self.keep = []
        super().__init__(run_dir, o, scripts, textmap, make_support=lambda s, d, m: SM.support23(s.E, keep=s.keep, modes=("B",), row_hook=table_hook(s.dir / "tables"), origin=s.origin()))
        if mode == "real":
            self.gate = CT.Gate23(self.design, approval, self.run_id, SM.REAL_LEDGER, SM.REAL_LEDGER, "real")
            self.control = CT.RunControl23(self.dir, self.cond, self.gate)

    def origin(self):
        return "real_llm" if self.mode == "real" else "mock"

    def approval(self, led):
        return None if self.mode == "real" else super().approval(led)

    def known(self):
        rows = SM.rows(self.dir / "ledgers/journal.jsonl")
        return {f"{r['call_id']}:{r['attempt']}" for r in rows if r.get("status") == "reserved"}

    def port(self):
        if self.mode != "real":
            return super().port()
        return RP.RealPort23("real", self.run_id, check=lambda: self.gate.problems(self.known())[0])

    def transport(self):
        T = super().transport()
        T.body_sink = body_sink(self.dir)
        return T

    def cfg(self, d, m, support=None):
        c = super().cfg(d, m, support)
        c["iprime"] = dict(c["iprime"], origin=self.origin())
        return c

    def run_dialogue(self, d, m, T):
        if m == "CONNECT":
            return CN.run_connect23(lambda q: self.cfg(d, q), T, d)
        return super().run_dialogue(d, m, T)


_cc = SM.common_conditions23


def common_conditions(self_mode):
    """条件に、この入口の版と応答の由来を入れる。"""
    def f(*a, **kw):
        c = _cc(*a, **dict(kw, origin="real_llm" if self_mode == "real" else "mock"))
        c["code"]["real_entry"] = M.file_sha16(__file__)
        return c
    return f


def build(run_dir, unit, mode="fake", approval=None, opts=None, scripts=None, textmap=None):
    SM.common_conditions23 = common_conditions(mode)
    try:
        return Run23(run_dir, unit, mode, approval, opts, scripts, textmap)
    finally:
        SM.common_conditions23 = _cc


# ------------------------------------------------------------------------------------ 命令
def cmd_design(unit):
    s = build(real_dir(unit), unit, "real")
    p = AP_DIR / f"design_{unit}.json"
    d = {"kind": "execution_design_v23", "unit": unit, "run_id": s.run_id, "design_sha256": s.design["design_sha256"], "conditions_sha256": s.control.sha256, "caps": s.design["caps"], "budget_rule": s.design["budget_rule"], "plan": PLANS[unit], "conditions": s.cond}
    if p.exists() and V.load(p)["design_sha256"] != d["design_sha256"]:
        p = p.with_name(f"design_{unit}.{s.design['design_sha256'][:8]}.json")
    if not p.exists():
        M.check_normal(json.dumps(d, ensure_ascii=False, default=str), "design", p.name)
        V.jdump(p, d)
    print(json.dumps({"unit": unit, "run_id": s.run_id, "design_sha256": s.design["design_sha256"], "path": str(p.relative_to(M.ROOT)), "run_dir_exists": real_dir(unit).exists()}, ensure_ascii=False))
    return s


def cmd_approve(unit):
    """実行用の承認記録。根拠は 2026-12-22 の依頼【6】の条件付きの承認と、決定記録の委任条件。開始条件が全て満たされた記録がなければ作らない。"""
    ready = V.load(M.latest(READY))
    if not ready["start_conditions_all_ok"] or ready["design_sha256"][unit] != build(real_dir(unit), unit, "real").design["design_sha256"]:
        raise SystemExit("開始条件の確認記録がないか、設計が確認の時と違う。承認記録を作らない")
    extra = {}
    if unit == "pilot":
        c = V.load(real_dir("connect") / "connect_check.json")
        if not c["passed"]:
            raise SystemExit("接続確認が合格していない。予備実験の承認記録を作らない")
        extra = {"connect_check_sha256": M.file_sha16(real_dir("connect") / "connect_check.json")}
    s = build(real_dir(unit), unit, "real")
    if real_dir(unit).exists():
        raise SystemExit("実行の保存先がすでにある。重複しない実行 ID にする")
    st, c = S17.prefix_state(SM.REAL_LEDGER, 10 ** 9), s.design["caps"]
    if any(r.get("run_id") == s.run_id for r in SM.rows(SM.REAL_LEDGER)):
        raise SystemExit("実台帳に同じ実行 ID の行がある")
    rec = {"approved_usd": c["approved_usd"], "approved_by": "利用者（2026-12-22 の pw-dev-v23 の依頼【6】の条件付きの実施の承認。実行側が開始条件を確認して記録した）", "approved_at": M.now(),
           "quote": "この指示文が利用者から実行指示として送られた場合、既存のAPI判断の委任に基づき、以下の2単位に限り、全開始条件を満たした後の条件付き実施を認めます。", "run_id": s.run_id, "unit": unit, "design_sha256": s.design["design_sha256"], "ledger_at_approval_usd": st["usd"],
           "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_billing_unknown": c["max_billing_unknown"], "budget_rule": "A", "mock": False,
           "basis": {"request": "doc/research/spatial_consensus/step2_v2/pref_weights/v23/protocol/request_pw_v23_2026-12-22.md 【6】", "request_sha16": M.file_sha16(M.PROT / "request_pw_v23_2026-12-22.md"), "delegation": "doc/research/spatial_consensus/decisions_and_open_questions.md#pw-api-delegation"},
           "conditions_sha256": s.control.sha256, "ready_sha16": M.file_sha16(M.latest(READY)), "git_head": subprocess.run(["git", "-C", str(M.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "logical_calls": c["logical_calls"], **extra}
    p = AP_DIR / f"approval_{unit}_{s.run_id}.json"
    if p.exists():
        raise SystemExit("承認記録がすでにある（書き換えない）")
    M.check_normal(json.dumps(rec, ensure_ascii=False, default=str), "approval", p.name)
    V.jdump(p, rec)
    print(json.dumps({"approval": str(p.relative_to(M.ROOT)), "ledger": st, "caps": c}, ensure_ascii=False))


def progress_line(run_dir, unit, t0):
    s = SM.summarize(run_dir)
    return {"unit": unit, "sec": round(time.time() - t0, 1), "n_sent": s.get("n_sent"), "halt": s.get("halt_file")}


def cmd_run(unit):
    run_id = RUN_IDS[unit]
    restore_env(run_id)
    p = AP_DIR / f"approval_{unit}_{run_id}.json"
    if not p.exists():
        raise SystemExit("実の承認記録がない。何も書かず、送っていない")
    s = build(real_dir(unit), unit, "real", V.load(p))
    bad, _ = s.gate.problems(s.known())
    if bad:
        raise SystemExit("承認・設計・台帳の照合に合わない。何も書かず、送っていない: " + "; ".join(bad[:4]))
    t0 = time.time()
    r = s.run()
    (real_dir(unit) / f"run_time_{int(t0)}.json").write_text(json.dumps({"started": t0, "sec": round(time.time() - t0, 1), "support_sec": [k["sec"] for k in s.keep]}) + "\n", encoding="utf-8")
    if unit == "connect" and (real_dir(unit) / "states/N1x3_c1_CONNECT_state.json").exists():
        print(json.dumps(check_connect(real_dir(unit), s), ensure_ascii=False))
    print(json.dumps({"halted": r["halted"], "stage": r.get("stage"), "dialogues": r["dialogues"], "not_started": r["not_started"], "totals": r.get("totals"), "sec": round(time.time() - t0, 1)}, ensure_ascii=False, default=str))


def check_connect(run_dir, s):
    """接続確認の合否。応答の中身の良し悪しは見ない（経路・使用量・費用・境界だけ）。"""
    d = Path(run_dir)
    st = V.load(d / "states/N1x3_c1_CONNECT_state.json")
    own = next(sha for sha, p in s.mat["N1x3_c1"][1].items() if p == "X")
    fin = SM.rows(d / "final_bodies/final_log.jsonl")
    ck, det = CN.connect_checks23(st, SM.rows(d / "ledgers/journal.jsonl"), SM.rows(d / "ledgers/responses.jsonl"), fin, SM.rows(s.gate.ledger_path), s.run_id, MODEL, own, s.control.halted())
    out = {"kind": "connect_check_v23", "run_id": s.run_id, "mode": s.mode, "passed": all(ck.values()), "checks": ck, "detail": det, "proposal": (st["steps"].get("FH") or {}).get("proposal"), "output_class_P": (st["steps"].get("P") or {}).get("output_class"), "n_evidence_I": (st["steps"].get("I") or {}).get("n_evidence"), "terminated": st["terminated"], "conditions_sha256": s.control.sha256}
    p = d / "connect_check.json"
    if not p.exists():
        V.jdump(p, out)
    return out


def child_main(run_dir, o):
    """通しの練習（別プロセスで動かす。中断・再開の対照にも使う）。"""
    import spatial_step2_pw_v23_exec as XE
    unit, sc = o.pop("unit"), o.pop("script")
    t0 = time.time()
    s = build(run_dir, unit, "fake", None, o, XE.SCRIPTS[sc], XE.textmap())
    s.fh_mock = lambda: XE.fh_mock(s.E["sc"])
    r = s.run()
    if unit == "connect" and (Path(run_dir) / "states/N1x3_c1_CONNECT_state.json").exists():
        r["check"] = check_connect(run_dir, s)
    r["sec"], r["support_sec"] = round(time.time() - t0, 1), [k["sec"] for k in s.keep]
    print(json.dumps({k: r.get(k) for k in ("halted", "stage", "dialogues", "not_started", "totals", "sec", "support_sec", "recover", "check")}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    a = _ARGV[1:]
    if len(a) >= 3 and a[0] == "child":
        child_main(a[1], json.loads(a[2]))
    elif len(a) == 2 and a[0] in ("design", "approve", "run") and a[1] in RUN_IDS:
        {"design": cmd_design, "approve": cmd_approve, "run": cmd_run}[a[0]](a[1])
    else:
        raise SystemExit(__doc__)
