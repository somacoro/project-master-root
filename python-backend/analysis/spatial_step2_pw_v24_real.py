"""pw-dev-v24 の実送信の入口（接続確認・予備実験）。既定は送信無効。

  準備（送信なし）   PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v24_real.py design  <connect|pilot>
  承認記録の作成     PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v24_real.py approve <connect|pilot>      （開始条件の確認記録 V24-5 が全て満たされた時だけ。pilot は接続確認の再計算に合格した時だけ。一度だけ書く）
  実行               env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=<実行 ID> python analysis/spatial_step2_pw_v24_real.py run <connect|pilot>
  接続確認の再計算   PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v24_real.py recheck
  通しの練習         PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v24_real.py child <保存先> <設定の JSON>   （同じ組み立てで、127.0.0.1 の受け手・隔離した台帳・模擬承認。認証情報を読まない）

実行は、実行の許可（PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定）・この依頼と単位に結び付いた実の承認記録・実行版・条件書と設計のハッシュ・実台帳の起点が全て合わなければ、何も書かず送らずに終わる。
旧スクリプトの読み込みが送信禁止の既定値を入れ直すので、起動の時の環境を先に控え、run の時だけ読み込みの後に戻す（送信禁止の確認そのものは残す。送信口は送るたびに環境を確かめる）。
"""
import os
import sys

_ENV = {k: os.environ.get(k) for k in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API")}            # 他の読み込みより前に控える
_ARGV = sys.argv[:]
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402
import spatial_step2_pw_report  # noqa: E402,F401  配置図の描画の時に遅れて読み込まれ、送信禁止の既定値を入れ直す旧スクリプト。許可の判定（restore_env）より前に読み込んでおく（v23 の PH23-6）
import spatial_step2_pw_v3_report  # noqa: E402,F401  〃

sys.argv = _ARGV
CT, CN, RP = SM.CT, SM.CN, SM.RP
V, PERSONS, PS = M.V, SM.PERSONS, SM.PS
MODEL = CT.MODEL24
RUN_IDS = {"connect": "nd24-connect-20261222a", "pilot": "nd24-pilot-20261222a"}
PLANS = {"connect": [["N1x3_c1", ["CONNECT"]]], "pilot": [["N1x3_r1", ["FH", "B"]]]}
AP_DIR = M.PROT / "approvals"
READY = M.RUN24 / "v5" / "v5_ready.json"
real_dir = lambda unit: M.OUT24 / "runs" / RUN_IDS[unit]  # noqa: E731
approval_path = lambda unit: AP_DIR / f"approval_{unit}_{RUN_IDS[unit]}.json"  # noqa: E731
QUOTE = "この指示文が利用者から実行指示として送られた場合、決定記録の既存のAPI判断の委任条件に基づき、以下の2単位に限り、全開始条件を満たした後の条件付き実施を認めます。"
QUOTE_UNIT = {"connect": "■ 接続確認 本人役・I′・FH各1論理呼び出し。計3論理呼び出し、最大6試行。追加費用の停止上限0.72米ドル。（同日の利用者の追加の指示: 「上限0.72ドルを上限1ドルに変更します。」）", "pilot": "■ 本比較から独立した予備実験 境南1班×3班、FH・B各1対話。本人役42、I′22、FH10の最大74論理呼び出し。最大148試行。追加費用の停止上限13.97米ドル。"}

COND_CONNECT = {
    "request": "【5】・【6】", "purpose": "予備実験と同じ本文の作り方・送信処理で、本人役・I′・FH を各 1 論理呼び出し送り、受理・出力の形・使用量・処理区分・予約と精算・実台帳・画像の対応・境界を確かめる",
    "calls": "本人役 X の初発（画像 2 枚）→ その発話の I′ → X の発話だけを履歴に入れた FH の 1 回目の提案（検証・適用まで）", "limits": CT.UNIT_LIMITS24["connect"], "max_attempts_per_call": 2, "service_tier": SM.SD24.SERVICE_TIER24,
    "criteria": [f"{k.split('_')[0]} {v}" for k, v in CN.CHECKS24.items()],
    "before_pilot": {"r1": "実行 ID が、試行の記録・応答（参照と本体）・承認記録・識別のファイルの全てで一致", "r2": "実送信の区分（承認記録が実の種類・台帳の行が実 LLM の応答）", "r3": "条件・設計・承認・実行版・依頼・実台帳の照合に問題がない", "r4": "全試行が精算済み", "r5": "生の応答と参照が全試行にある", "r6": "停止の記録がない", "r7": "実台帳の行が全試行と 1 対 1", "r8": "保存後の情報境界の走査に合格", "r9": "接続確認の全項目を、保存したファイルから計算し直しても合格"},
    "recorded_not_judged": "発話の内容、I′ の根拠の中身・件数（正常な空を含む）、FH の提案の配置としての有効・無効。意味内容は合否にしない・送り直さない", "if_failed": "残りの呼び出し・予備実験を自動で行わず、報告する。本人役の正常な無発話は、再生成せず接続確認未完了とする", "reuse": "この応答は予備実験で使わない"}
COND_PILOT = {
    "request": "【5】・【6】・【7】", "purpose": "本比較から独立した予備実験。実 LLM の自然対話で、発話から配置・反応までの経路が動くか、どのような調整過程が観測されるかを記録する",
    "dialogues": "境南 1 班×3 班、FH・B 各 1 対話。初発の公開発話を共有（FH の対話で作り、B で再利用）", "limits": CT.UNIT_LIMITS24["pilot"], "max_attempts_per_call": 2, "service_tier": SM.SD24.SERVICE_TIER24,
    "fixed": {"persona": "PERSONA_PROMPT21・区分つきの説明・研究用のゾーニング図。受容の必要条件は置かない", "images": "自分の班の研究用の図と、現在の公開配置図", "environment": "CS2・1 案 2 操作まで・共通の終了判定", "max_proposals": 10, "stop": "配置のない試行が 2 回連続、最新の有効な同じ案への全員の明示の受容、10 提案試行の後の最後の反応",
              "iprime": "I′（v16 の指示文・形）の解釈は B だけが使う。解釈の文脈は、発話者が参照できた履歴。次の案には両者の公開発話を使う。FH には解釈・人物別記録・重み・採点・未公開の理由を渡さない"},
    "start": "接続確認の全項目と r1〜r9 が合格し、設計が開始条件の確認の時と同じ時だけ、更新後の台帳起点で別の承認記録を作って始める", "no_replacement": "早期終了・優先の表明なし・合意なし・技術的な未完了をそのまま記録する。意味上の成功を目的にやり直さない。条件変更後の差し替え・本比較への混入をしない",
    "after_each_dialogue": "対話が終わるたびに保存物を走査し、説明できない一致・生の応答の混入があれば次の方式を始めない",
    "criteria": ["承認記録・条件書・実行版・実台帳の照合が全て合った状態で始まった", "送信した試行・生の応答・参照・実台帳の行が 1 対 1", "予算の規則 A を破った送信がない", "終わり方（合意・上限・配置なし・技術的な未完了・停止）を記録した"], "not_claimed": "各方式 1 対話。方式の優劣・頻度・一般化は主張しない"}


def real_requested(run_id):
    """起動の時の環境だけで決める（読み込みで入れ直された値は見ない）。"""
    return not _ENV["PLAZA_API_DISABLED"] and _ENV["PLAZA_STEP2_REAL_API"] == run_id


def restore_env(run_id):
    if not real_requested(run_id):
        raise SystemExit("実送信は無効（PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定の時だけ動く）。何も書かず、送っていない")
    os.environ.pop("PLAZA_API_DISABLED", None)
    os.environ["PLAZA_STEP2_REAL_API"] = run_id


def assert_enabled():
    """読み込み・組み立ての間に、旧スクリプトが送信禁止を入れ直していないこと。入れ直されていれば、送信口も送らない（この確認は、何も書かずに終わるため）。"""
    if os.environ.get("PLAZA_API_DISABLED"):
        raise SystemExit("組み立ての間に送信禁止が入れ直された。何も書かず、送っていない")


def body_sink(run_dir):
    """最終の要求本文の保存（画像はハッシュ）。本人役の本文は私的な材料を含むので、限定領域に分ける。"""
    def f(role, tag, sha, body):
        d = Path(run_dir) / ("persona_and_evaluator_only/bodies" if role == "P" else "final_bodies/bodies")
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{tag['method']}_round{tag['round']}_{role}{'_' + tag['person'] if tag.get('person') else ''}_{sha[:12]}.json"
        if not p.exists():
            p.write_text(json.dumps({"final_sha": sha, "role": role, **tag, "request": body}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return f


class Run24(SM.Sim24):
    """実の実行と、その通しの練習（rehearsal）の共通の組み立て。違いは、送信口・台帳・承認記録・応答の由来の印だけ。"""

    def __init__(self, run_dir, unit, mode="fake", approval=None, opts=None, scripts=None, textmap=None):
        if mode not in ("fake", "real"):
            raise ValueError(mode)
        if mode == "real" and (opts or scripts):
            raise SystemExit("実の実行では、設定の上書き・台本を使わない")
        o = dict({"plan": PLANS[unit], "cs": "CS2", "support": "real", "unit": unit, "run_id": RUN_IDS[unit] if mode == "real" else SM.FAKE + unit, "port": "loopback"}, **(opts or {}))
        self.mode, self.keep = mode, []
        super().__init__(run_dir, o, scripts, textmap, make_support=lambda s, d, m: SM.support24(s.E, keep=s.keep, modes=("B",), row_hook=SM.table_hook(s.dir / "tables"), origin=s.origin()))
        if mode == "real":
            self.gate = CT.Gate24(self.design, approval, self.run_id, SM.REAL_LEDGER, SM.REAL_LEDGER, "real")
            self.control = CT.RunControl24(self.dir, self.cond, self.gate)

    def origin(self):
        return "real_llm" if self.mode == "real" else "mock"

    def approval(self, led):
        return None if self.mode == "real" else super().approval(led)

    def known(self):
        return {f"{r['call_id']}:{r['attempt']}" for r in SM.rows(self.dir / "ledgers/journal.jsonl") if r.get("status") == "reserved"}

    def port(self):
        if self.mode != "real":
            return super().port()
        return RP.RealPort24("real", self.run_id, check=lambda: self.gate.problems(self.known())[0])

    def transport(self):
        T = super().transport()
        T.body_sink = body_sink(self.dir)
        return T

    def cfg(self, d, m, support=None):
        c = super().cfg(d, m, support)
        c["iprime"] = dict(c["iprime"], origin=self.origin())
        return c


_cc = SM.common_conditions24


def common_conditions(self_mode):
    """条件に、この入口の版と応答の由来を入れる。"""
    def f(*a, **kw):
        c = _cc(*a, **dict(kw, origin="real_llm" if self_mode == "real" else "mock"))
        c["code"]["real_entry"] = M.file_sha16(__file__)
        return c
    return f


def build(run_dir, unit, mode="fake", approval=None, opts=None, scripts=None, textmap=None):
    SM.common_conditions24 = common_conditions(mode)
    try:
        return Run24(run_dir, unit, mode, approval, opts, scripts, textmap)
    finally:
        SM.common_conditions24 = _cc


# ------------------------------------------------------------------------------------ 命令
def cmd_design(unit):
    s = build(real_dir(unit), unit, "real")
    p = AP_DIR / f"design_{unit}.json"
    d = {"kind": "execution_design_v24", "unit": unit, "run_id": s.run_id, "design_sha256": s.design["design_sha256"], "conditions_sha256": s.control.sha256, "caps": s.design["caps"], "budget_rule": s.design["budget_rule"], "plan": PLANS[unit], "conditions": s.cond}
    if p.exists() and V.load(p)["design_sha256"] != d["design_sha256"]:
        p = p.with_name(f"design_{unit}.{s.design['design_sha256'][:8]}.json")
    if not p.exists():
        M.check_normal(json.dumps(d, ensure_ascii=False, default=str), "design", p.name)
        V.jdump(p, d)
    print(json.dumps({"unit": unit, "run_id": s.run_id, "design_sha256": s.design["design_sha256"], "path": str(p.relative_to(M.ROOT)), "run_dir_exists": real_dir(unit).exists()}, ensure_ascii=False))
    return s


def recheck():
    """接続確認の再計算（保存したファイル・実台帳・承認記録・設計から。書かない）。"""
    a = V.load(approval_path("connect")) if approval_path("connect").exists() else None
    return SM.recheck_connect(build(real_dir("connect"), "connect", "real", a), a, "real")


def cmd_approve(unit):
    """実行用の承認記録。根拠は 2026-12-22 の v24 の依頼【5】・【6】の条件付きの承認と、決定記録の委任条件。開始条件が全て満たされた記録がなければ作らない。"""
    rp = M.latest(READY)
    ready = V.load(rp) if rp else None                                    # 記録がない時の latest は None
    s = build(real_dir(unit), unit, "real")
    if not ready or not ready["start_conditions_all_ok"] or ready["design_sha256"][unit] != s.design["design_sha256"] or ready["implementation_version"] != s.cond["identity"]["implementation_version"]:
        raise SystemExit("開始条件の確認記録がないか、設計・実行版が確認の時と違う。承認記録を作らない")
    if real_dir(unit).exists() or approval_path(unit).exists():
        raise SystemExit("実行の保存先か、この実行 ID の承認記録がすでにある。上書き・再利用しない")
    if any(r.get("run_id") == s.run_id for r in SM.rows(SM.REAL_LEDGER)):
        raise SystemExit("実台帳に同じ実行 ID の行がある")
    extra = {}
    st = SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    base = ready["ledger"]
    if unit == "pilot":
        q = recheck()
        if not q["passed"]:
            raise SystemExit("接続確認の再計算に合格していない。予備実験の承認記録を作らない: " + ", ".join(k for k, v in q["checks"].items() if not v))
        extra = {"connect_run_id": RUN_IDS["connect"], "connect_recheck": q["checks"], "connect_spent_usd": q["detail"]["spent_usd"], "connect_attempts": q["detail"]["n_attempts"], "connect_approval_sha16": M.file_sha16(approval_path("connect"))}
        if st["rows"] != base["rows"] + q["detail"]["n_attempts"] or abs(st["usd"] - base["usd"] - q["detail"]["spent_usd"]) > 1e-6:
            raise SystemExit("実台帳の増分が接続確認の行と合わない。予備実験の承認記録を作らない")
    elif (st["rows"], st["sha256"]) != (base["rows"], base["sha256"]):
        raise SystemExit("実台帳が開始条件の確認の時と違う。承認記録を作らない")
    c = s.design["caps"]
    rec = SM.approval_record24(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False, approved_by="利用者（2026-12-22 の pw-dev-v24 の依頼【5】の条件付きの実施の承認。実行側が開始条件を確認して記録した）", approved_at=M.now(), quote=QUOTE + " " + QUOTE_UNIT[unit])
    rec.update(target=PLANS[unit], logical_calls=c["logical_calls"], ready_sha16=M.file_sha16(rp), git_head=subprocess.run(["git", "-C", str(M.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), **extra)
    s2 = build(real_dir(unit), unit, "real", rec)                        # 承認記録を書く前に、実行の時と同じ照合に通す
    bad, _ = s2.gate.problems(set())
    if bad:
        raise SystemExit("作った承認記録が照合に合わない。書かない: " + "; ".join(bad[:4]))
    M.check_normal(json.dumps(rec, ensure_ascii=False, default=str), "approval", approval_path(unit).name)
    AP_DIR.mkdir(parents=True, exist_ok=True)
    with open(approval_path(unit), "x", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, indent=1, default=str) + "\n")
    print(json.dumps({"approval": approval_path(unit).name, "ledger": st, "caps": c}, ensure_ascii=False))


def write_once_json(p, obj):
    """結果のファイル（通常の領域）。すでにあれば番号を付けて残す。"""
    M.check_normal(json.dumps(obj, ensure_ascii=False, default=str), "run_result", p.name)
    q, n = p, 1
    while q.exists():
        n += 1
        q = p.with_name(f"{p.stem}.{n}{p.suffix}")
    V.jdump(q, obj)
    return q


def cmd_run(unit):
    run_id = RUN_IDS[unit]
    restore_env(run_id)
    if not approval_path(unit).exists():
        raise SystemExit("実の承認記録がない。何も書かず、送っていない")
    s = build(real_dir(unit), unit, "real", V.load(approval_path(unit)))
    bad, _ = s.gate.problems(s.known())
    if bad:
        raise SystemExit("承認・設計・台帳の照合に合わない。何も書かず、送っていない: " + "; ".join(bad[:4]))
    assert_enabled()
    t0 = time.time()
    r = s.run()
    out = {"unit": unit, "started_at": t0, "sec": round(time.time() - t0, 1), "support_sec": [k["sec"] for k in s.keep], "halted": r["halted"], "stage": r.get("stage"), "dialogues": r["dialogues"], "not_started": r["not_started"], "totals": r.get("totals")}
    if real_dir(unit).exists() and r.get("stage") == "run":
        write_once_json(real_dir(unit) / "run_time.json", out)
        if unit == "connect":
            c = SM.check_connect(s, "real")
            if c:
                write_once_json(real_dir(unit) / "connect_check.json", c)
                print(json.dumps(c, ensure_ascii=False, default=str))
    print(json.dumps(out, ensure_ascii=False, default=str))


def cmd_recheck(_=None):
    q = recheck()
    print(json.dumps(q, ensure_ascii=False, default=str))


def child_main(run_dir, o):
    """通しの練習（別プロセスで動かす。中断・再開・移行の対照にも使う）。"""
    import spatial_step2_pw_v24_exec as XE
    unit, sc = o.pop("unit"), o.pop("script")
    t0 = time.time()
    s = build(run_dir, unit, "fake", None, o, XE.SCRIPTS[sc], XE.textmap())
    s.fh_mock = lambda: XE.fh_mock(s.E["sc"])
    r = s.run()
    if unit == "connect":
        r["check"], r["recheck"] = SM.check_connect(s), SM.recheck_connect(s, s.gate.approval)
    r["sec"], r["support_sec"] = round(time.time() - t0, 1), [k["sec"] for k in s.keep]
    r["scan"] = s.saved_scan()
    r["disabled_kept"] = os.environ.get("PLAZA_API_DISABLED")
    print(json.dumps({k: r.get(k) for k in ("halted", "stage", "dialogues", "not_started", "totals", "sec", "support_sec", "recover", "check", "recheck", "scan", "disabled_kept", "problems")}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    a = _ARGV[1:]
    if len(a) >= 3 and a[0] == "child":
        child_main(a[1], json.loads(a[2]))
    elif a == ["recheck"]:
        cmd_recheck()
    elif len(a) == 2 and a[0] in ("design", "approve", "run") and a[1] in RUN_IDS:
        {"design": cmd_design, "approve": cmd_approve, "run": cmd_run}[a[0]](a[1])
    else:
        raise SystemExit(__doc__)
