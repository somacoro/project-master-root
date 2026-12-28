"""consensus_w29 の control29・transport29・runner29 を、v28 から機械的に作る（置き換えの元の文が決まった回数だけあることを確かめる）。旧版は読むだけ。

  python analysis/spatial_step2_pw_v29_gen2.py [--check]
"""
import sys
from pathlib import Path

PK = Path(__file__).resolve().parents[1] / "plaza_backend"
HEAD = lambda name, what, diff: f'"""{what}（pw-dev-v29）。consensus_w28/{name} から analysis/spatial_step2_pw_v29_gen2.py で機械的に作った（直接は編集しない。旧版は変えていない）。\n\n差: {diff}\n"""\n'  # noqa: E731
P28, P29 = "pref_weights/v28/protocol/request_pw_v28_2026-12-23.md", "pref_weights/v29/protocol/request_pw_v29_2026-12-24.md"
JOBS = {
    "control29.py": ("control28.py", "実行の固定・承認・上限・停止の照合", "単位は d5（1 班×5 班）と d3（1 班×3 班）。それぞれ 1 対話・最大 6 提案・28 論理呼び出し・56 試行・4.00 米ドル。通算 8.00 米ドル・112 試行・56 論理呼び出し。推論の設定と最大出力を役割ごとに照合する（本人役 low・1,000、I′ medium・8,000）。FH は呼ばない（論理呼び出し 0）", [
        ('UNIT_LIMITS28 = {"pilot": {"approved_usd": 3.00, "max_attempts": 88, "logical_calls": {"P": 22, "I": 22}, "n_dialogues": 1},\n                 "main": {"approved_usd": 24.00, "max_attempts": 592, "logical_calls": {"P": 168, "I": 88, "FH": 40}, "n_dialogues": 8}}',
         'UNIT_LIMITS29 = {u: {"approved_usd": 4.00, "max_attempts": 56, "logical_calls": {"P": 14, "I": 14, "FH": 0}, "n_dialogues": 1, "max_proposals": 6} for u in ("d5", "d3")}', 1),
        ('GLOBAL28 = {"cap_usd": 27.00, "max_attempts": 680, "max_logical_calls": 340, "max_billing_unknown": 2}', 'GLOBAL29 = {"cap_usd": 8.00, "max_attempts": 112, "max_logical_calls": 56, "max_billing_unknown": 2}', 1),
        ('MODEL28, EFFORT28, OUTPUT_CAPS28 = "gpt-6.2-sol", "low", {"P": 1000, "I": 4000, "FH": 1500}', 'MODEL29, EFFORT29, OUTPUT_CAPS29 = "gpt-6.2-sol", {"P": "low", "I": "medium", "FH": "low"}, {"P": 1000, "I": 8000, "FH": 1500}', 1),
        (P28, P29, 1), ("pref_weights/v28/protocol/prereg_v28.json", "pref_weights/v29/protocol/prereg_v29.json", 1),
        ('FAKE_RUN_PREFIX28, REAL_RUN_PREFIX28 = "fake-nd28-", "nd28-"', 'FAKE_RUN_PREFIX29, REAL_RUN_PREFIX29 = "fake-nd29-", "nd29-"', 1),
        ('m.get("reasoning_effort") != EFFORT28 or', 'm.get("reasoning_effort") != EFFORT29[r] or', 1),
        ('    if n > lim["n_dialogues"]:\n        out.append("more dialogues than the approved unit")\n', '    if n > lim["n_dialogues"]:\n        out.append("more dialogues than the approved unit")\n    if int((design["conditions"].get("rules") or {}).get("max_proposals") or 99) > lim["max_proposals"]:\n        out.append("more proposals than the approved unit")\n', 1),
        ('phase=f"step2_pw_v28_{self.design[\'unit\']}", pricing_rule="nd28-conservative', 'phase=f"step2_pw_v29_{self.design[\'unit\']}", pricing_rule="nd29-conservative', 1),
    ]),
    "transport29.py": ("transport28.py", "送信処理", "通算上限の照合は control29。I′ の本文に、本人役の順位の欄の名前がないことを、送信の前に確かめる", [
        ("        super()._pre_send(tag, base, call_id, a, role, fr, wc, person, body)\n",
         "        if role != \"P\" and PRIORITY_KEY in json.dumps([m for m in fr[\"request\"][\"messages\"]], ensure_ascii=False):\n"
         "            self._stop22(tag, call_id, a, role, \"stopped_before_call\", \"private priority key in a support-side body\", RL13.BoundaryStop(f\"{role}: 本人役の順位の欄がある\"), halt=\"boundary_stop\", **base)\n"
         "        super()._pre_send(tag, base, call_id, a, role, fr, wc, person, body)\n", 1),
        ("from ..consensus_w14 import runner14 as RN\n", "import json\n\nfrom ..consensus_w13 import roles13 as RL13\nfrom ..consensus_w14 import runner14 as RN\n", 1),
        ("from . import control28 as CT\n", "from . import control28 as CT\nfrom .persona29 import PRIORITY_KEY\n", 1),
    ]),
    "runner29.py": ("runner28.py", "対話の実行処理", "有効な提案の改善機会の記録（opps29）を、次の巡の支援処理に渡す。対話の順番・終了判定・提案・保存は runner24 のまま", [
        ("            self.state[\"version\"] = RUNNER28_VERSION\n",
         "            self.state[\"version\"] = RUNNER28_VERSION\n\n    def support_carry(self):\n"
         "        s = self.state\n        ok = {p[\"proposal_id\"] for p in s[\"proposals\"] if p.get(\"valid\")}\n"
         "        opps = {a: ((tr.get(\"selection29\") or {}).get(s[\"method\"]) or {}).get(\"opportunities\") or {} for a, tr in s[\"support_trace\"].items() if a in ok}\n"
         "        return dict(super().support_carry(), opps29=opps)\n", 1),
    ]),
}


def build(name):
    src, what, diff, subs = JOBS[name]
    t = (PK / "consensus_w28" / src).read_text(encoding="utf-8")
    t = HEAD(src, what, diff) + t[t.index('"""', 3) + 4:]
    for a, b, n in subs:
        if t.count(a) != n:
            raise SystemExit(f"{name}: 置き換えの元の文が {t.count(a)} 回（{n} 回のはず）: {a[:90]!r}")
        t = t.replace(a, b)
    head, body = t[:t.index('"""', 3) + 3], t[t.index('"""', 3) + 3:]
    for a in ("control28", "transport28", "Transport28", "Runner28", "Gate28", "RunControl28", "RUNNER28_", "TRANSPORT28_", "CONTROL28_"):
        body = body.replace(a, a.replace("28", "29"))
    import re
    body = re.sub(r"\b([A-Za-z_]+[A-Za-z])28\b", r"\g<1>29", body)              # この版で作った名前（…28）を 29 に。別の版の名前（…24 など）は変えない
    left = [ln for ln in body.splitlines() if re.search(r"28", ln)]
    if left:
        raise SystemExit(f"{name}: 28 の残る行: {left[:4]}")
    return head + body


if __name__ == "__main__":
    for name in JOBS:
        p, t = PK / "consensus_w29" / name, build(name)
        if "--check" in sys.argv:
            print(name, "same" if p.exists() and p.read_text(encoding="utf-8") == t else "DIFFERENT")
        else:
            p.write_text(t, encoding="utf-8")
            print(name, "written", len(t.splitlines()))
