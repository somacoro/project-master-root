"""pw-dev-v20: pipeline20 を pipeline19 から機械的に作る（依頼【2】の局所修正。旧版のファイルは変えない）。

  python analysis/spatial_step2_pw_v20_gen.py        … consensus_w20/pipeline20.py を書く（既にあれば、作り直した内容と同じかを確かめるだけ。違えば止まる）

置き換え（GEN20）は全て「元の文字列がちょうど 1 回現れる」ことを確かめてから当てる。pipeline19 の版（sha256 の先頭 16 桁）を記録し、違う版からは作らない。
"""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PK = HERE.parent / "plaza_backend"
SRC = PK / "consensus_w19/pipeline19.py"
DST = PK / "consensus_w20/pipeline20.py"
SRC_SHA16 = "a1f26f3d"          # 先頭 8 桁で確かめる（v19 の確認用条件の固定時と同じ版）

DOC20 = '''"""対話処理（pw-pipeline-v20、開発版・未採用）。引数は公開の入力実体だけ。

pipeline19.run_support19 の本体から、analysis/spatial_step2_pw_v20_gen.py の表 GEN20 の置き換えをして機械的に作った（旧版のファイルは変えていない）。
v19 からの差（依頼【2】: 実際の支援経路での巡・提案試行・有効案・再開の整合）:
  1. 巡の計画（round_plan20）: 巡ごとに、その巡の発話の後に作った提案試行の ID（attempt_id）、区分（follow＝有効案〔提示済みの案に追従〕・no_layout＝配置のない試行・select＝今回の選択）、
     その巡の基準案（base_id）を受け取る。v19 は提案の ID を「発話のある巡の並びの番号＋1」で作っていたので、配置のない試行・両者とも発話本文のない巡があると、巡と案の対応がずれていた
     （配置のない試行の巡は選択を飛ばした巡として止まり、両者無発話の巡は巡の並びから消えていた）。計画のない呼び出しは v19 と同じ動き
  2. no_layout の巡: 発話を記録に入れ、基準案を変えずに次の巡へ進む（記録だけの巡。過去の巡の選択はやり直さない）
  3. 計画の検査: 巡が 0 から連続し、計画にない巡の発話がなく、select は最後の 1 巡だけ、follow の試行は提示済みの有効案にあり、計画の基準案と処理の基準案が同じ。違えば PlanMismatch20
  4. strict_base20=True の時、発話ごとの参照の案（base_proposal_id。発話の時点の最新の有効案）が、その巡の処理の基準案と同じかを確かめる（違えば PlanMismatch20。黙って処理の基準案に読み替えない）
  5. 今回だけの操作の依頼の未達の記録（unmet_op_expired18）は、実際に新しい案を適用した時だけ書く（v19 は方式の適用不能で止まる時にも書いていた）。
     過去の巡の記録は carry20["unmet_expired"]（{試行 ID: [記録]}。前の呼び出しの出力）から追従の巡で戻す（v19 は後の呼び出しで過去の巡の記録が消えていた）
  6. 巡の記録に、計画の区分・試行の ID・計画の基準案を残す（round_plan20_row）
"""'''

GEN20 = [
    ("import", "from . import apply19 as A19\nfrom . import interpret19 as I19\nfrom .records19 import RecordStore19",
     "from ..consensus_w19 import apply19 as A19\nfrom ..consensus_w19 import interpret19 as I19\nfrom ..consensus_w19.records19 import RecordStore19"),
    ("version", 'PIPELINE19_VERSION = "pw-pipeline-v19"',
     'PIPELINE20_VERSION = "pw-pipeline-v20"\nPIPELINE19_VERSION = "pw-pipeline-v19"\n\n\nclass PlanMismatch20(EventLogError):\n    """巡の計画・基準案・発話の参照の案の不一致（状態不一致として止める。黙って読み替えない）。"""'),
    ("name", "def run_support19(", "def run_support20("),
    ("signature", "apply_probe19=False, rules19r=None):", "apply_probe19=False, rules19r=None, round_plan20=None, strict_base20=False, carry20=None):"),
    ("plan", '''    order.sort(key=lambda s: int(s[5:]))
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}''',
     '''    order.sort(key=lambda s: int(s[5:]))
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}
    plan20 = None
    if round_plan20 is not None:                          # v20: 巡の計画（巡 → 提案試行の ID・区分・基準案）
        plan20 = {x["round"]: x for x in round_plan20}
        if len(plan20) != len(round_plan20):
            raise PlanMismatch20("round_plan20: 同じ巡が 2 回ある")
        for rn in plan20:
            if rn not in rounds:
                rounds[rn] = []
                order.append(rn)
        order.sort(key=lambda s: int(s[5:]))
        if [rn for rn in order if rn not in plan20]:
            raise PlanMismatch20(f"round_plan20: 計画にない巡の発話がある {[rn for rn in order if rn not in plan20]}")
        if [int(rn[5:]) for rn in order] != list(range(len(order))):
            raise PlanMismatch20(f"round_plan20: 巡が 0 から連続していない {order}")
        kinds20 = [plan20[rn]["kind"] for rn in order]
        if any(x not in ("follow", "no_layout", "select") for x in kinds20) or kinds20.count("select") > 1 or ("select" in kinds20 and kinds20[-1] != "select"):
            raise PlanMismatch20(f"round_plan20: 区分の並びが不正 {kinds20}")
        for rn in order:
            x = plan20[rn]
            if x["kind"] == "follow" and x["attempt_id"] not in given:
                raise PlanMismatch20(f"round_plan20: {rn} の有効案 {x['attempt_id']} が提示済みの案にない")
            if x["kind"] != "follow" and x["attempt_id"] in given:
                raise PlanMismatch20(f"round_plan20: {rn} の試行 {x['attempt_id']} は配置のない試行・今回の選択なのに、提示済みの有効案にある")
        if sorted(given) != sorted(plan20[rn]["attempt_id"] for rn in order if plan20[rn]["kind"] == "follow"):
            raise PlanMismatch20("round_plan20: 提示済みの有効案と、計画の follow の試行が一対一に対応しない")
    carry_unmet20 = (carry20 or {}).get("unmet_expired") or {}'''),
    ("next_id", '''        next_id = f"P{i + 1:03d}"
        cx = context_provider(plist)''',
     '''        next_id = plan20[rname]["attempt_id"] if plan20 is not None else f"P{i + 1:03d}"
        if plan20 is not None and plan20[rname].get("base_id") not in (None, base_id):
            raise PlanMismatch20(f"{rname}: 計画の基準案 {plan20[rname].get('base_id')} と、処理の基準案 {base_id} が違う")
        if strict_base20:
            bad20 = [u["utterance_id"] for u in rounds[rname] if u.get("base_proposal_id") != base_id]
            if bad20:
                raise PlanMismatch20(f"{rname}: 発話の参照の案が処理の基準案 {base_id} と違う {bad20}")
        cx = context_provider(plist)'''),
    ("head", '''                "effective_this_turn": {p: store.effective(p, base_id) for p in persons}}''',
     '''                "effective_this_turn": {p: store.effective(p, base_id) for p in persons}, "round_plan20_row": None if plan20 is None else dict(plan20[rname])}'''),
    ("no_layout", '''        if term["terminate"] and not follow and not ignore_internal_termination:
            stop = "all_explicit_accept"''',
     '''        if plan20 is not None and plan20[rname]["kind"] == "no_layout":          # v20: 配置のない試行の巡（記録だけ。基準案は変えない）
            rec["rounds"].append(dict(head, next=None, no_layout_attempt20=next_id, after_first_termination=after_term))
            continue
        if term["terminate"] and not follow and not ignore_internal_termination:
            stop = "all_explicit_accept"'''),
    ("follow_carry", '''        if follow:
            g = given[next_id]
            plist.append(''',
     '''        if follow:
            g = given[next_id]
            for e20 in carry_unmet20.get(next_id) or []:              # v20: 前の呼び出しで書いた、今回だけの依頼の未達の記録を戻す
                if e20.get("person") in store.p:
                    store.p[e20["person"]].lists["unmet_op_expired18"].append({k_: v_ for k_, v_ in e20.items() if k_ != "person"})
            plist.append('''),
    ("note_move", '''        ch = sel[apply_mode]
        n_exp18 = store.note_unmet_ops18(by_cond18(results[apply_mode]), base_id, next_id, rname) if apply_mode in results else 0
        if ch.get("status") == "not_applicable":''',
     '''        ch = sel[apply_mode]
        if ch.get("status") == "not_applicable":'''),
    ("note_after_apply", '''        plist.append({"proposal_id": next_id, "state": st_m.to_json(), "base_proposal_id": base_id, "env_key": apply_check.get("env_key"), "state_key14": apply_check.get("state_key")})''',
     '''        n_log20 = {p_: len(store.p[p_].lists["unmet_op_expired18"]) for p_ in persons}
        n_exp18 = store.note_unmet_ops18(by_cond18(results[apply_mode]), base_id, next_id, rname) if apply_mode in results else 0     # v20: 新しい案を実際に適用した時だけ
        rec["unmet_expired20"] = {"attempt_id": next_id, "n": n_exp18, "rows": [dict(e_, person=p_) for p_ in persons for e_ in store.p[p_].lists["unmet_op_expired18"][n_log20[p_]:]]}
        plist.append({"proposal_id": next_id, "state": st_m.to_json(), "base_proposal_id": base_id, "env_key": apply_check.get("env_key"), "state_key14": apply_check.get("state_key")})'''),
    ("rec_version", '''    rec = {"version": PIPELINE19_VERSION, "pipeline18_version": PIPELINE18_VERSION,''',
     '''    rec = {"version": PIPELINE20_VERSION, "pipeline19_version": PIPELINE19_VERSION, "round_plan20": round_plan20, "strict_base20": strict_base20, "pipeline18_version": PIPELINE18_VERSION,'''),
]


def build():
    src = SRC.read_text(encoding="utf-8")
    sha = hashlib.sha256(src.encode("utf-8")).hexdigest()
    if not sha.startswith(SRC_SHA16):
        raise SystemExit(f"pipeline19 の版が違う（{sha[:16]}）")
    head, rest = src.split('"""', 2)[0], src.split('"""', 2)[2]
    s = head + DOC20 + rest
    log = []
    for name, old, new in GEN20:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"置き換え {name}: 元の文字列が {n} 回（1 回でない）")
        s = s.replace(old, new, 1)
        log.append({"name": name, "old_sha16": hashlib.sha256(old.encode()).hexdigest()[:16], "new_sha16": hashlib.sha256(new.encode()).hexdigest()[:16]})
    return s, sha, log


def main():
    s, sha, log = build()
    DST.parent.mkdir(parents=True, exist_ok=True)
    if DST.exists():
        if DST.read_text(encoding="utf-8") != s:
            raise SystemExit("pipeline20.py は既にあり、作り直した内容と違う（手で変えない。GEN20 を直して版を分ける）")
        print("pipeline20.py: same")
    else:
        DST.write_text(s, encoding="utf-8")
        print("pipeline20.py: written", hashlib.sha256(s.encode()).hexdigest()[:16])
    print("from pipeline19", sha[:16], "replacements", len(log))
    return log


if __name__ == "__main__":
    main()
    sys.exit(0)
