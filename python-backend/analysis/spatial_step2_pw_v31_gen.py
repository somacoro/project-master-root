"""v31 の承認・実行の組み立て・入口・偽通信・終了後の照合を、v29 から機械的に作る（置き換えの元の文が決まった回数だけあることを確かめる）。v29 は読むだけ。

  python analysis/spatial_step2_pw_v31_gen.py [--check]
変えるのは、保存先・実行 ID・承認の根拠・本人役の指示文・第 2 対話へ移る条件だけ。解釈・記録・満足度・重み・選択・進行・送信は consensus_w29 をそのまま読み込む。
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PK = HERE.parent / "plaza_backend"
REQ29, REQ31 = "pref_weights/v29/protocol/request_pw_v29_2026-12-24.md", "pref_weights/v31/protocol/request_pw_v31_2026-12-24.md"
PRE29, PRE31 = "pref_weights/v29/protocol/prereg_v29.json", "pref_weights/v31/protocol/prereg_v31.json"

DOC_CHECK = '''

# ------------------------------------------------------------------------------------ 著者の承認の本文（v31）
APPROVAL_DOC31 = "doc/research/spatial_consensus/step2_v2/pref_weights/v31/protocol/approvals/author_approval_pw_v31.md"


def approval_document31(run_id, mode="real"):
    """実送信の承認の本文（著者の返答の写し）の場所とハッシュ。準備の依頼は 0 米ドルなので、承認の根拠にしない。"""
    p = ROOT31 / APPROVAL_DOC31
    return {"path": "mock", "sha256": "mock"} if mode == "fake" else {"path": APPROVAL_DOC31, "sha256": file_sha31(p) if p.exists() else None}


def document_problems31(basis, run_id, mode):
    d = basis.get("approval_document")
    if mode == "fake":
        return [] if d == approval_document31(run_id, "fake") else ["approval document is not the mock one"]
    p = ROOT31 / APPROVAL_DOC31
    if not isinstance(d, dict) or d.get("path") != APPROVAL_DOC31 or not p.exists() or d.get("sha256") != file_sha31(p):
        return ["author approval document is missing or was changed"]
    return [] if run_id in p.read_text(encoding="utf-8") else ["author approval document does not name this run_id"]
'''

# (元, 先, 説明, 名前の置き換えをしない語, [(元の文, 新しい文, 回数)])
JOBS = {
    "control31.py": (PK / "consensus_w29/control29.py", PK / "consensus_w31/control31.py", "実行の固定・承認・上限・停止の照合",
                     "上限・モデルの設定・照合の項目は v29 と同じ（1 対話 28 論理呼び出し・56 試行・4.00 米ドル、通算 8.00 米ドル・112 試行・56 論理呼び出し）。依頼・事前条件・実行 ID の接頭辞を v31 にし、実送信の承認には、著者の承認の本文（準備の依頼とは別の文書）を必須にした", [
        (REQ29, REQ31, 1), (PRE29, PRE31, 1),
        ('FAKE_RUN_PREFIX29, REAL_RUN_PREFIX29 = "fake-nd29-", "nd29-"', 'FAKE_RUN_PREFIX29, REAL_RUN_PREFIX29 = "fake-nd31-", "nd31-"', 1),
        ('BASIS_KEYS29 = ("request_path",', 'BASIS_KEYS29 = ("approval_document", "request_path",', 1),
        ('    want, prefix = (True,', '    probs += document_problems31(approval["basis"], run_id, mode)\n    want, prefix = (True,', 1),
        ('phase=f"step2_pw_v29_{', 'phase=f"step2_pw_v31_{', 1), ('pricing_rule="nd29-conservative', 'pricing_rule="nd31-conservative', 1),
        ('file_sha29 = CT24.file_sha24\n', 'file_sha29 = CT24.file_sha24\n' + DOC_CHECK, 1),
    ]),
    "lib": (HERE / "spatial_step2_pw_v29_lib.py", HERE / "spatial_step2_pw_v31_lib.py", "共通の部品（保存先・時刻・通常領域に書く前の検査・上書きしない保存・進捗）",
            "保存先を v31 にした。本人役の順位・評価の仕様は v29 の保存物を読むだけ", [
        ('OUT29 = M28.OUT28.parent / "v29"', 'OUT29 = M28.OUT28.parent / "v31"', 1), ('"runs" / "pw-v29-20261224a"', '"runs" / "pw-v31-20261224a"', 1),
        ('"posthoc_additions_v29.json"', '"posthoc_additions_v31.json"', 1),
        ('PRIORITY, SPEC = PROT / "persona_and', 'V29P = M28.OUT28.parent / "v29" / "protocol"                                # 本人役の順位・評価の仕様（v29 と同じ。読むだけ）\nPRIORITY, SPEC = V29P / "persona_and', 1), ('"persona_priority_v29.json", PROT / "evaluator_only"', '"persona_priority_v29.json", V29P / "evaluator_only"', 1),
        ('os.environ.get("PW29_TMP") or "/private/tmp/claude-501/s/124300343032/scratchpad/v29"', 'os.environ.get("PW31_TMP") or "/private/tmp/claude-501/s/124300343032/scratchpad/v31"', 1),
        ('"evaluator_only" / "eval29"', '"evaluator_only" / "eval31"', 1),
        ('    return out + ["EV" + "29-", "EXP" + "29-"]', '    return out + ["EV" + "29-", "EXP" + "29-", "EV" + "31-"]', 1),
        ('(PROT / "prereg_v29.json")', '(PROT / "prereg_v31.json")', 1), ('(PROT / "prereg_v29.sha256")', '(PROT / "prereg_v31.sha256")', 1),
        (re.compile(r"UNITS = \[.*?\n\]\n", re.S), 'UNITS = [("1_start", "開始時の状態と依頼の写し"), ("2_prereg", "教示・比較の範囲・判定・停止の固定"), ("3_impl", "実験用の処理と固定作例"), ("4_ready", "無送信の確認・再見積り・開始条件"),\n         ("5_d5", "実対話 1 班×5 班（承認の後だけ）"), ("6_d3", "実対話 1 班×3 班（承認の後、移行の条件が成立した時だけ）"), ("7_after", "意味の判断・4 条件・追跡・方法と結果書")]\n', 1),
        ('# pw-dev-v29 の再開', '# pw-dev-v31 の再開', 1), ('`analysis/spatial_step2_pw_v29_real.py` だけ（承認記録', '`analysis/spatial_step2_pw_v31_real.py` だけ（著者の承認の本文・承認記録', 1),
        ('v28 以前の保存物・承認・実行 ID は使わない。依頼は `protocol/request_pw_v29_2026-12-24.md`、条件は `protocol/prereg_v29.json`、その後の変更は `protocol/posthoc_additions_v29.json`。', 'v30 以前の保存物・承認・実行 ID は使わない。依頼は `protocol/request_pw_v31_2026-12-24.md`（準備と無送信確認まで。送信の承認額は 0 米ドル）、条件は `protocol/prereg_v31.json`、その後の変更は `protocol/posthoc_additions_v31.json`。', 1),
    ]),
    "sim": (HERE / "spatial_step2_pw_v29_sim.py", HERE / "spatial_step2_pw_v31_sim.py", "実行の組み立て（既定は無送信）",
            "本人役の指示文を persona31 に、承認・上限の照合を control31 に、保存先・開始時の台帳を v31 に替えた。支援・選択・I′・進行・送信は consensus_w29 のまま", [
        ('from plaza_backend.consensus_w29 import control29 as CT  # noqa: E402\n', 'from plaza_backend.consensus_w31 import control31 as CT  # noqa: E402\nfrom plaza_backend.consensus_w31 import persona31 as P31  # noqa: E402\n', 1),
        ('OUT29 = M28.OUT28.parent / "v29"', 'OUT29 = M28.OUT28.parent / "v31"', 1), ('"runs" / "pw-v29-20261224a"', '"runs" / "pw-v31-20261224a"', 1),
        ('START, SPEC, PRIORITY = PROT / "start_state_pw_v29.json", PROT / "evaluator_only" / "eval_priority_v29.json", PROT / "persona_and', 'V29P = M28.OUT28.parent / "v29" / "protocol"                                # 本人役の順位・評価の仕様（v29 と同じ。読むだけ）\nSTART, SPEC, PRIORITY = PROT / "start_state_pw_v31.json", V29P / "evaluator_only" / "eval_priority_v29.json", V29P / "persona_and', 1),
        ('PROMPTS = {"P": P29.PERSONA_PROMPT29,', 'PROMPTS = {"P": P31.PERSONA_PROMPT31,', 1),
        ('"■8・9（1 班×5 班 改善版 B 新規 1 対話）"', '"■2・8・9（1 班×5 班 v29 の改訂方式 B、教示だけ変更、新規 1 対話）"', 1), ('"■8・9（1 班×3 班 改善版 B 新規 1 対話）"', '"■2・8・9（1 班×3 班 v29 の改訂方式 B、教示だけ変更、新規 1 対話）"', 1),
        ('consensus_w29=V._dir_sha(pk / "consensus_w29"), sim29=', 'consensus_w29=V._dir_sha(pk / "consensus_w29"), consensus_w31=V._dir_sha(pk / "consensus_w31"), sim31=', 1),
        ('HERE / "spatial_step2_pw_v29_real.py"', 'HERE / "spatial_step2_pw_v31_real.py"', 1), ('c["real_entry29"]', 'c["real_entry31"]', 1),
        ('persona=P29.PERSONA29_VERSION', 'persona=P31.PERSONA31_VERSION', 1),
        ('    r["basis"]["section"] = SECTION.get(design["unit"], "mock")\n', '    r["basis"]["section"] = SECTION.get(design["unit"], "mock")\n    r["basis"]["approval_document"] = CT.approval_document31(design["run_id"], "fake" if mock else "real")\n', 1),
        ('S28.Sim28.eval_marks() + ["EV" + "29-"]', 'S28.Sim28.eval_marks() + ["EV" + "29-", "EV" + "31-"]', 1), ('condition=f"v29|', 'condition=f"v31|', 1),
    ]),
    "real": (HERE / "spatial_step2_pw_v29_real.py", HERE / "spatial_step2_pw_v31_real.py", "実送信の入口（既定は送信無効。著者の新しい承認の本文が保存されるまで、承認記録を作れない）",
             "実行 ID・保存先・対話の名前を v31 にした。承認記録には、著者の承認の本文と、当日の公式資料の確認が要る", [
        ('import spatial_step2_pw_v29_lib as M', 'import spatial_step2_pw_v31_lib as M', 1), ('import spatial_step2_pw_v29_sim as SM', 'import spatial_step2_pw_v31_sim as SM', 1),
        ('{"d5": "nd29-d5-20261224a", "d3": "nd29-d3-20261224a"}', '{"d5": "nd31-d5-20261224a", "d3": "nd31-d3-20261224a"}', 1), ('"N1x5_v29"', '"N1x5_v31"', 1), ('"N1x3_v29"', '"N1x3_v31"', 1),
        (re.compile(r"QUOTE = \{.*?\n"), 'QUOTE = "著者の承認の本文は protocol/approvals/author_approval_pw_v31.md（逐語の写し）"\n', 1), ("quote=QUOTE[unit]", "quote=QUOTE", 1),
        ('"利用者（2026-12-24 の pw-dev-v29 の依頼■8 の条件付き承認。実行側が開始条件を確認して記録した）"', '"著者（承認の本文は basis.approval_document。実行側が開始条件を確認して記録した）"', 1),
        ('    if real_dir(unit).exists() or approval_path(unit).exists():\n', '    if CT.document_problems31({"approval_document": CT.approval_document31(s.run_id)}, s.run_id, "real"):\n        bad.append("著者の承認の本文がないか、この実行 ID を挙げていない")\n    if r and (r.get("official_checked_on") or "") != time.strftime("%Y-%m-%d"):\n        bad.append("公式の料金・モデルの確認が当日のものではない（ready をやり直す）")\n    if real_dir(unit).exists() or approval_path(unit).exists():\n', 1),
        ('"execution_design_v29"', '"execution_design_v31"', 1), ('import spatial_step2_pw_v29_integ as IG', 'import spatial_step2_pw_v31_integ as IG', 1),
        (re.compile(r"analysis/spatial_step2_pw_v29_real\.py"), "analysis/spatial_step2_pw_v31_real.py", 5),
    ]),
    "integ": (HERE / "spatial_step2_pw_v29_integ.py", HERE / "spatial_step2_pw_v31_integ.py", "偽通信での統合確認（送信しない・実台帳に書かない。人工の台本だけ）",
              "対象を v31 の入口・承認・保存先にし、実の支援処理は、比較・当巡の優先・条件つきの譲歩・名指しの操作・明示の必須を含む新しい台本 C と、その中断・再開 R で通す。支援の処理が v29 と同じなので、v29 で確かめた台本（S・Z・H・A）は動かさない", [
        ('import spatial_step2_pw_v29_lib as M', 'import spatial_step2_pw_v31_lib as M', 1), ('import spatial_step2_pw_v29_script as SC', 'import spatial_step2_pw_v31_script as SC', 1), ('import spatial_step2_pw_v29_sim as SM', 'import spatial_step2_pw_v31_sim as SM', 1),
        ('HERE / "spatial_step2_pw_v29_real.py"', 'HERE / "spatial_step2_pw_v31_real.py"', 1), ('import spatial_step2_pw_v29_real as RE', 'import spatial_step2_pw_v31_real as RE', 3), ('"N1x5_v29"', '"N1x5_v31"', 1), ('"N1x3_v29"', '"N1x3_v31"', 1),
        (re.compile(r'JOBS = \{"A".*?\n'), 'JOBS = {"C": {"unit": "d3", "script": "compare", "plan": P3, "n_proc": 2}}\n', 1),
        (re.compile(r'RB = \{.*?\n'), 'RB = {"unit": "d3", "script": "compare", "plan": P3, "n_proc": 2}\n', 1),
        ('for n in ("A", "R", "H", "Z", "S", "T", "F", "D")', 'for n in ("C", "R", "T", "F", "D")', 1), ('os.environ.get("PW29_JOBS")', 'os.environ.get("PW31_JOBS")', 1),
        ('    os.environ["PLAZA_API_DISABLED"] = SENTINEL\n    root, t0, log = Path(root), time.time(), {}\n', '    os.environ["PLAZA_API_DISABLED"] = SENTINEL\n    root, t0, log = Path(root), time.time(), {}\n    doc = root / "author_approval_mock.md"                                # 承認の本文の置き場だけを替える（一時の保存先の模擬の文書）\n    CT.APPROVAL_DOC31 = str(doc)\n', 1),
        ('    refuse("d5_without_ready", "d5", lambda: None)\n', '    refuse("d5_without_ready", "d5", lambda: None)\n    refuse("d5_without_author_document", "d5", lambda: ready("d5"))\n    refuse("d5_document_names_other_run", "d5", lambda: doc.write_text("mock: nd31-d3-20261224a\\n", encoding="utf-8"))\n    doc.write_text("mock: " + " ".join(RE.RUN_IDS.values()) + "\\n", encoding="utf-8")\n    refuse("d5_docs_checked_on_another_day", "d5", lambda: ready("d5", official_checked_on="2026-12-01"))\n', 1),
        ('"ledger": st, "estimate"', '"ledger": st, "official_checked_on": time.strftime("%Y-%m-%d"), "estimate"', 1),
        ('for d in ("v17", "v23", "v24", "v25", "v28")', 'for d in ("v17", "v23", "v24", "v25", "v28", "v29")', 1), ('"old_run_id": chk(dict(ok, run_id="nd28-main-20261223a"))', '"old_run_id": chk(dict(ok, run_id="nd29-d5-20261224a"))', 1),
        ('"PLAZA_STEP2_REAL_API": "nd28-main-20261223a"', '"PLAZA_STEP2_REAL_API": "nd29-d5-20261224a"', 1),
        (re.compile(r"analysis/spatial_step2_pw_v29_integ\.py"), "analysis/spatial_step2_pw_v31_integ.py", 2),
    ]),
    "after": (HERE / "spatial_step2_pw_v29_after.py", HERE / "spatial_step2_pw_v31_after.py", "実対話の後の照合（送信しない）。台帳・上限・本文の対応・走査と、第 2 対話へ移る条件の判定",
              "第 2 対話へ移る条件から、日時と速報の条件を除き、保存物の揃い方と、保存した採点・第一候補の再現を足した。受容・比較・重みの更新・配置の変化は条件に入れない", [
        ('import spatial_step2_pw_v29_integ as IG', 'import spatial_step2_pw_v31_compare as CM  # noqa: E402\nimport spatial_step2_pw_v31_integ as IG', 1), ('import spatial_step2_pw_v29_lib as M', 'import spatial_step2_pw_v31_lib as M', 1), ('import spatial_step2_pw_v29_real as RE', 'import spatial_step2_pw_v31_real as RE', 1), ('import spatial_step2_pw_v29_sim as SM', 'import spatial_step2_pw_v31_sim as SM', 1),
        ('DEADLINE = datetime.datetime.fromisoformat("2026-12-24T21:00:00+09:00")\nFLASH = M.OUT29 / "flash_d5_v29_2026-12-24.md"\n', '', 1), ('import datetime\n', 'import hashlib\n', 1),
        ('    now, s = datetime.datetime.now().astimezone(), RE.build("d3")\n', '    s, rp = RE.build("d3"), CM.reproduce(d, name)\n', 1),
        (re.compile(r'          "第 1 対話の速報が.*?\n          "追加の 3 時間程度.*?\n'), '          "全ての試行に、状態・採点表・配置図が揃う": rp["complete"],\n          "保存した採点と第一候補を、保存物から再現できる": rp["ok"],\n', 1),
        ('"note": "移行の判定に、受容の有無・配置の良し悪しは使っていない。意味の取り違えの有無は速報の読み合わせに書く"', '"reproduction": {k: rp[k] for k in ("complete", "ok", "n")}, "note": "受容・比較の有無・重みの更新・配置の変化は、移行の判定に使っていない"', 1),
        ('and ready["design_sha256"]["d3"] is not None}', 'and ready["design_core_sha256"]["d3"] == core_sha(s.design)}', 1),
        ('\n\ndef accounting(unit):', '\n\ndef core_sha(design):\n    """設計のうち、第 1 対話の使用量に応じて変わる欄（通算の prior・残りの課金不明の件数）を除いた部分のハッシュ。第 2 対話の設計の本体のハッシュは、第 1 対話の後に必ず変わる。"""\n    d = json.loads(json.dumps({k: v for k, v in design.items() if k not in ("conditions_sha256", "design_sha256")}, default=str))\n\n    def strip(x):\n        if isinstance(x, dict):\n            return {k: strip(v) for k, v in x.items() if k not in ("prior", "max_billing_unknown")}\n        return [strip(v) for v in x] if isinstance(x, list) else x\n    return hashlib.sha256(json.dumps(strip(d), ensure_ascii=False, sort_keys=True).encode()).hexdigest()\n\n\ndef accounting(unit):', 1),
        ('"design_sha256": {"d3": s.design["design_sha256"]}, ', '"design_sha256": {"d3": s.design["design_sha256"]}, "official_checked_on": ready.get("official_checked_on"), ', 1),
        (re.compile(r"analysis/spatial_step2_pw_v29_after\.py"), "analysis/spatial_step2_pw_v31_after.py", 2),
    ]),
}
OWN = ("UNIT_LIMITS", "GLOBAL", "MODEL", "EFFORT", "OUTPUT_CAPS", "REQUEST", "PREREG", "IDENTITY_KEYS", "BASIS_KEYS", "HALT_REASONS", "FAKE_RUN_PREFIX", "REAL_RUN_PREFIX", "ROOT", "file_sha", "identity", "run_conditions", "ledger_use", "global_caps", "global_problems", "global_room", "approval_problems", "limit_problems", "Gate", "RunControl", "CONTROL",
       "OUT", "RUN", "Sim", "common_conditions", "approval_record", "markers", "persona_bodies")       # この版で定義し直す名前。ほかの …29 は consensus_w29 の部品なので変えない


def rename(t):
    for a in OWN:
        t = re.sub(r"(?<![A-Za-z_0-9])" + a + r"29(?![0-9])", a + "31", t)
    return t.replace("CONTROL29_VERSION", "CONTROL31_VERSION").replace("P29.markers31(", "P29.markers29(")


def build(name):
    src, dst, what, diff, subs = JOBS[name]
    t = src.read_text(encoding="utf-8")
    end = t.index('"""', 3) + 3
    doc, body = t[3:end - 3], t[end:]
    use = "\n".join(x for x in doc.splitlines() if x.strip().startswith(("PLAZA", "設計", "承認", "実行・", "状態", "通しの")) or "python analysis" in x)
    for a, b, n in subs:
        rx = a if hasattr(a, "sub") else re.compile(re.escape(a))
        k = len(rx.findall(body)) + len(rx.findall(use))
        if k != n:
            raise SystemExit(f"{name}: 置き換えの元の文が {k} 回（{n} 回のはず）: {str(a)[:90]!r}")
        body, use = rx.sub(lambda m, _b=b: _b, body), rx.sub(lambda m, _b=b: _b, use)
    head = f'"""{what}（pw-dev-v31）。{src.name} から analysis/spatial_step2_pw_v31_gen.py で機械的に作った（直接は編集しない。v29 は変えていない）。\n\n差: {diff}\n' + (use + "\n" if use else "") + '"""'
    return dst, rename(head + body)


if __name__ == "__main__":
    for name in JOBS:
        p, t = build(name)
        if "--check" in sys.argv:
            print(name, "same" if p.exists() and p.read_text(encoding="utf-8") == t else "DIFFERENT")
        else:
            p.write_text(t, encoding="utf-8")
            print(name, "written", len(t.splitlines()))
