"""ステップ2 v2.4-dev（2026-12-07夜）: 段階Bの準備（無料）。API 通信なし（PLAZA_API_DISABLED=1 で実行する）。

段階Aの凍結版（consensus_pub・spatial_step2_pub23.py・設計 v3 41ef2653…）は変更しない。開発版は plaza_backend/consensus_b/ と
このファイルだけに置く。出力は doc/research/spatial_consensus/step2_v2/v2_4/ だけ（2026-12-08: --out で別の出力先を指定できる。既定は従来どおり）。

  python analysis/spatial_step2_pub24.py plan        # 確認計画（判定の見方・期待）を実行前に保存
  python analysis/spatial_step2_pub24.py ifix        # I の上下限・整列軸の局所修正: 誤りの位置の特定、プロンプト差分、対照表現の入力生成・
                                                     # スキーマ・幾何、保存応答の再検証、正しい／逆の記録での生成器の出力
  python analysis/spatial_step2_pub24.py brules      # 段階Bの判断案（終了・採点・分母・方針・版の一致・初発共有）を模擬記録で示す
  python analysis/spatial_step2_pub24.py estimate-b  # 段階Aの実測から段階Bの費用を役割・対話数・反復・初発共有・再試行に分けて試算
  python analysis/spatial_step2_pub24.py all

ここで示すのは、開発用の対照表現と模擬記録での経路・規則の確認である。実LLMの解釈精度が上がったこと、段階Bの成績、方式の優劣は示さない。
"""
import argparse
import copy
import difflib
import hashlib
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import spatial_step2_pub as R  # noqa: E402  v2.0 ランナー（変更しない）
import spatial_step2_pub22 as M22  # noqa: E402  段階Aの対象（読み取りのみ）
import spatial_step2_pub23 as M23  # noqa: E402  段階Aの凍結版（読み取りのみ。設計ハッシュの確認に使う）
from plaza_backend import consensus_b as CB  # noqa: E402
from plaza_backend.consensus.relations2 import excess, measure  # noqa: E402
from plaza_backend.consensus_b import prompts_i as PI  # noqa: E402
from plaza_backend.consensus_b import stageb_rules as SB  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR_A  # noqa: E402
from plaza_backend.consensus_pub.boundary import (PRIVATE_KEY_DENYLIST, build_public_context, make_utterance_event,  # noqa: E402
                                                  system_event)
from plaza_backend.consensus_pub.roles import (NumericGenerator, StructuredDiagnosticInterpreter, check_role_input,  # noqa: E402
                                               compact_role_input, validate_i_llm_output)
from plaza_backend.consensus_pub.session_pub import PublicSession  # noqa: E402

OUT = R.OUT / "v2_4"
PLAN_PATH = OUT / "protocol" / "checks_plan_v2_4.json"
A_RUN = R.OUT / "v2_3" / "stagea_real" / "s2v23-A-20261207a"
A_REPORT = R.OUT / "v2_3" / "stagea_real_report" / "s2v23-A-20261207a"
A_DESIGN_SHA = "41ef2653384c5005b79f1dc9c2d7fe63fa351ea1e58077338285caaf655aeaa3"
PRICE = {"input_per_m": 2.0, "output_per_m": 10.0, "cached_input_per_m": 0.10, "source": "比較計画§7.3・段階Aの承認記録の price_check（12/7）"}
MODEL_CFG = dict(M23.MODEL_CFG)


def jdump(obj, p):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def r3(v):
    return None if v is None else round(float(v), 3)


def a1_targets():
    return {x["item_id"]: x for x in json.loads(M22.TARGETS_PATH.read_text(encoding="utf-8"))["A1"]["items"]}


def frozen_state():
    """段階Aの凍結版が変わっていないこと（設計ハッシュの再計算・I プロンプトのハッシュ）。"""
    man = json.loads(M23.MANIFEST_PATH.read_text(encoding="utf-8"))
    return {"stage_a_design_sha256_recomputed": M23.current_design_sha256(), "expected": A_DESIGN_SHA,
            "unchanged": M23.current_design_sha256() == A_DESIGN_SHA,
            "frozen_I_prompt_sha256": IO.sha256_text(PR_A.I_INTERPRETER_V1),
            "manifest_I_prompt_sha256": man["prompts_sha256"]["I"],
            "frozen_I_prompt_matches_manifest": IO.sha256_text(PR_A.I_INTERPRETER_V1) == man["prompts_sha256"]["I"]}


def record_env(cmd):
    srcs = [BACK / "plaza_backend" / "consensus_b" / n for n in ("__init__.py", "prompts_i.py", "stageb_rules.py")]
    srcs += [HERE / "spatial_step2_pub24.py", BACK / "tests" / "test_spatial_step2_pub24.py"]
    env = {"cmd": cmd, "at": now(), "dev_version": CB.DEV_VERSION, "versions": {"i_prompt_dev": CB.I_PROMPT_DEV_VERSION,
                                                                               "stageb_rules": CB.STAGEB_RULES_CANDIDATE_VERSION},
           "api": "none (PLAZA_API_DISABLED=1; no transport is constructed)", "frozen_stage_a": frozen_state(),
           "source_sha256": {str(p.relative_to(BACK)): sha_file(p) for p in srcs if p.exists()}}
    jdump(env, OUT / f"env_{cmd}.json")
    return env


# ====================================================================== 1. I の局所修正（IMP-02）
def _band(op):
    c = op["payload"]["components"][0]
    return {"rel": c["rel"], "bands": c["bands"]}


def _put_bench1_north_of_T1(d):
    return [{"id": "bench#1", "x": 6.0, "z": 5.0 + d, "yaw_deg": 0.0}]


T12 = [{"id": "T1", "x": 6.0, "z": 5.0}, {"id": "T2", "x": 14.0, "z": 5.0}]


def _verdict(comp, layout):
    P = SB.positions(layout, T12)
    m = measure(comp["rel"], P)
    return {q: {"value": r3(m[q]), "in_band": bool(float(excess(m[q], b)) <= 1e-9)} for q, b in comp["bands"].items()}


ROW_LAYOUTS = {
    "east_west_row(z一定・3台とも東向き)": [{"id": "bench#1", "x": 4.0, "z": 8.0, "yaw_deg": 90.0}, {"id": "bench#2", "x": 8.0, "z": 8.0, "yaw_deg": 90.0},
                                     {"id": "bench#3", "x": 12.0, "z": 8.0, "yaw_deg": 90.0}],
    "north_south_row(x一定・3台とも北向き)": [{"id": "bench#1", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}, {"id": "bench#2", "x": 10.0, "z": 5.0, "yaw_deg": 0.0},
                                      {"id": "bench#3", "x": 10.0, "z": 8.0, "yaw_deg": 0.0}],
    "diagonal(どちらでもない)": [{"id": "bench#1", "x": 4.0, "z": 2.0, "yaw_deg": 0.0}, {"id": "bench#2", "x": 8.0, "z": 5.0, "yaw_deg": 0.0},
                          {"id": "bench#3", "x": 12.0, "z": 8.0, "yaw_deg": 0.0}],
}

# 段階Aの A1 で上下限・軸を誤った項目（同じ発話の別項目・同じ入力で対応外になった項目を含む）
A1_FOCUS = {
    "d4_hard_withdraw/A-in-1": {"kind": "bound", "meaning": "2m以上は離さない＝距離 < 2m（2.0ちょうどは嫌の側）", "meaning_fn": lambda d: d < 2.0},
    "d5_hard_keep/A-in-1": {"kind": "bound", "meaning": "同上", "meaning_fn": lambda d: d < 2.0},
    "d5_hard_keep/B-in-1": {"kind": "bound", "meaning": "5m未満は嫌＝距離 ≥ 5m", "meaning_fn": lambda d: d >= 5.0},
    "d4_hard_withdraw/B-in-1": {"kind": "bound_unsupported", "meaning": "同上（同じ入力で I は対応外を返した）", "meaning_fn": lambda d: d >= 5.0},
    "d3_partial/A-in-2": {"kind": "axis", "meaning": "東西に一列＝z がそろう（line_z）", "meaning_layout": "east_west_row(z一定・3台とも東向き)"},
}


def load_a1_saved():
    rows = json.loads((A_REPORT / "evaluator_only" / "a1_rows_with_gold.json").read_text(encoding="utf-8"))["rows"]
    calls = [json.loads(l) for l in (A_RUN / "A1" / "support" / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    return {r["item_id"]: r for r in rows}, calls


def localize_errors():
    """誤った操作がどこで生じたか: 生の応答 → 境界・検証後 → 記録の順に比べ、幾何で意味と照らす。"""
    rows, calls = load_a1_saved()
    out = []
    for iid, spec in A1_FOCUS.items():
        r = rows[iid]
        cs = [c for c in calls if c["item_id"] == iid]
        raw = json.loads(cs[-1]["response_text"])
        gold = r["mismatch_detail"]["gold_ops"][0]
        got = (r["mismatch_detail"]["got_ops_after_validation"] or [None])[0]
        raw_op = (raw.get("ops") or [None])[0]
        row = {"item_id": iid, "text": r["text"], "i_status": r["status"], "attempts": len(cs), "request_sha256": cs[-1]["request_sha256"],
               "prompt_sha256": cs[-1]["prompt_sha256"], "meaning": spec["meaning"], "expected_op": gold["op"], "expected": _band(gold),
               "raw_response_op": raw_op["op"] if raw_op else None, "raw_response": _band(raw_op) if raw_op else None,
               "raw_unsupported": raw.get("unsupported"), "after_validation": _band(got) if got else None,
               "changed_by_boundary_or_schema": (_band(raw_op)["bands"] != _band(got)["bands"] or _band(raw_op)["rel"] != _band(got)["rel"])
               if (raw_op and got) else None}
        if spec["kind"].startswith("bound"):
            probes = []
            for d in (1.0, 1.9, 2.0, 3.0, 4.9, 5.0, 6.0):
                lay = _put_bench1_north_of_T1(d)
                probes.append({"distance_m": d, "meaning": spec["meaning_fn"](d),
                               "expected_band": _verdict(_band(gold), lay)["distance_m"]["in_band"],
                               "i_output_band": _verdict(_band(got), lay)["distance_m"]["in_band"] if got else None})
            row["geometry"] = probes
            row["geometry_summary"] = {
                "expected_band_disagrees_with_meaning_at": [p["distance_m"] for p in probes if p["expected_band"] != p["meaning"]],
                "i_output_disagrees_with_meaning_at": [p["distance_m"] for p in probes if got and p["i_output_band"] != p["meaning"]]}
        else:
            geo = []
            for name, lay in ROW_LAYOUTS.items():
                e, g = _verdict(_band(gold), lay)["spread_m"], _verdict(_band(got), lay)["spread_m"]
                P = SB.positions(lay, T12)
                geo.append({"layout": name, "spread_x_m": r3(max(abs(P[b]["x"] - sum(P[k]["x"] for k in ("bench#1", "bench#2", "bench#3")) / 3)
                                                              for b in ("bench#1", "bench#2", "bench#3"))),
                            "spread_z_m": r3(max(abs(P[b]["z"] - sum(P[k]["z"] for k in ("bench#1", "bench#2", "bench#3")) / 3)
                                                 for b in ("bench#1", "bench#2", "bench#3"))),
                            "meaning": name == spec["meaning_layout"], "expected_line_z_hi0.25": e["in_band"], "i_output_line_x_hi0.0": g["in_band"]})
            row["geometry"] = geo
        out.append(row)
    prompt = PR_A.I_INTERPRETER_V1
    cause = {
        "where_error_arose": "I の生の応答（LLM の出力）。境界・スキーマ検証・記録は値を変えていない（changed_by_boundary_or_schema は全件 false）",
        "frozen_prompt_has_band_meaning_for_hard_limit": any(k in prompt for k in ("守らなければならない", "守るべき範囲", "帯の意味")),
        "frozen_prompt_has_hard_limit_example": '"op":"add_hard_limit"' in prompt.replace(" ", "").replace("\\", ""),
        "frozen_prompt_negation_rule": PI.OLD_NEG_RULE.strip(),
        "frozen_prompt_axis_definition_present": any(k in prompt for k in ("x 座標がそろう", "x がそろう", "南北に伸びる", "東西に伸びる")),
        "frozen_prompt_axis_listing": next(l for l in prompt.splitlines() if l.startswith("- aligned")),
        "frozen_prompt_coordinate_note": PR_A.NAMES,
        "code_semantics_line_x": "relations2.measure(aligned, axis=line_x) は x のばらつき（x 一定の列＝南北の列）を測る",
        "code_semantics_hard_limit": "compromise.Problem・evaluate は hard_limits の帯を『満たすべき範囲』として使う（帯の外がはみ出し）",
        "same_input_different_output": "d4 B-in-1 と d5 B-in-1 は同じ request_sha256 で、対応外と hi=5（逆向き）に分かれた",
        "d4_B_in_1_unsupported_text_shows": "I は帯を『禁止する範囲』として読んでいた（「5mちょうどまで禁止してしまう」）"}
    return {"items": out, "cause": cause}


def prompt_check():
    old, new = PR_A.I_INTERPRETER_V1, PI.I_INTERPRETER_DEV
    diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(), "I_INTERPRETER_V1(frozen, stage A)", "I_INTERPRETER_DEV(v2.4a)",
                                     lineterm="", n=0))
    tmpl = a1_targets()["d3_partial/A-in-2"]["i_input"]
    req_old = IO.build_chat_request(MODEL_CFG, old, compact_role_input(tmpl))
    req_new = IO.build_chat_request(MODEL_CFG, new, compact_role_input(tmpl))
    a1_texts = [x["text"] for x in a1_targets().values()]
    contrast_texts = [c["text"] for c in contrast_items()]
    overlap = [t for t in a1_texts + contrast_texts if t and t in PI.DEV_EXAMPLES]
    return {"frozen_sha256": IO.sha256_text(old), "dev_sha256": IO.sha256_text(new), "dev_version": PI.VERSION,
            "chars": {"frozen": len(old), "dev": len(new), "added": len(new) - len(old)},
            "input_tokens_upper_bound_same_event": {"frozen": IO.input_token_upper_bound(req_old), "dev": IO.input_token_upper_bound(req_new)},
            "input_tokens_estimate_same_event": {"frozen": IO.estimate_input_tokens(req_old), "dev": IO.estimate_input_tokens(req_new)},
            "contains": {"band_meaning": PI.BAND_MEANING in new, "axis_definition": PI.AXIS_DEFINITION in new,
                         "new_negation_rule": PI.NEW_NEG_RULE in new, "old_negation_rule_removed": PI.OLD_NEG_RULE not in new},
            "examples_overlap_with_A1_or_contrast_texts": overlap, "changes": PI.CHANGES, "unified_diff": diff,
            "other_roles_unchanged": "P・G・FH のプロンプトは段階Aと同じ（この版は I だけ）"}


# ---------------------------------------------------------------- 対照表現（開発用・未使用。段階Aの A1 と別の言い回し）
def _dist(subj, ref, lo=None, hi=None, source="stated"):
    return {"rel": {"type": "distance", "subject": {"kind": "object", "id": subj}, "reference": {"kind": "object", "id": ref}},
            "bands": {"distance_m": {"lo": lo, "hi": hi, "unit": "m", "source": source}}}


def _op(kind, comps, objs):
    return {"op": kind, "payload": {"components": comps, "scope": {"status": "stated", "objects": objs}, "durability": "task",
                                    "intent": "unspecified"}}


def _aligned(members, axis, hi=0.25):
    return {"rel": {"type": "aligned", "members": [{"kind": "object", "id": m} for m in members], "axis": axis},
            "bands": {"spread_m": {"lo": None, "hi": hi, "unit": "m", "source": "system_criterion"}}}


def _orient(obj, center):
    return {"rel": {"type": "orientation", "subject": {"kind": "object", "id": obj}},
            "bands": {"yaw_deg": {"center": center, "halfwidth": 22.5, "period": 360, "unit": "deg", "source": "word_sector"}}}


B3 = ["bench#1", "bench#2", "bench#3"]


def contrast_items():
    """上下限（正負の対照・境界値）と整列軸（列の方向と物体の向きの区別）の開発用対照表現。
    script_ops は台本の期待操作（システムの規約）。person_meaning は本人の意味の候補。両者がずれうる・否定の係り先や境界の含み方が
    曖昧なものは researcher_check=True（研究者の確認へ残す。ここでは正解を決めない）。"""
    lo3 = lambda d: d >= 3.0  # noqa: E731
    hi3 = lambda d: d <= 3.0  # noqa: E731
    return [
        {"id": "CB01", "kind": "bound", "text": "ベンチ2は木2から少なくとも3m離して", "polarity": "正（下限）",
         "script_ops": [_op("add_wish", [_dist("bench#2", "T2", lo=3.0)], ["bench#2"])], "meaning": "3m以上（3.0を含む）", "meaning_fn": lo3},
        {"id": "CB02", "kind": "bound", "text": "ベンチ2は木2から3m以内に置いて", "polarity": "正（上限）",
         "script_ops": [_op("add_wish", [_dist("bench#2", "T2", hi=3.0)], ["bench#2"])], "meaning": "3m以下（3.0を含む）", "meaning_fn": hi3},
        {"id": "CB03", "kind": "bound", "text": "ベンチ2が木2から3m未満なのは絶対に嫌", "polarity": "負・絶対（嫌な範囲＝3m未満）",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", lo=3.0)], ["bench#2"])], "meaning": "守る範囲は3m以上（3.0を含む）",
         "meaning_fn": lo3},
        {"id": "CB04", "kind": "bound", "text": "ベンチ2を木2から3m以上は絶対に離さないで", "polarity": "負・絶対（嫌な範囲＝3m以上）",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", hi=3.0)], ["bench#2"])], "meaning": "守る範囲は3m未満（3.0は嫌の側）",
         "meaning_fn": lambda d: d < 3.0, "boundary_note": "帯は端を含むので、3.0ちょうどを帯は許し、発話の意味は許さない"},
        {"id": "CB05", "kind": "bound", "text": "ベンチ2は木2から絶対に3m以上離して", "polarity": "正・絶対（下限）",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", lo=3.0)], ["bench#2"])], "meaning": "3m以上", "meaning_fn": lo3},
        {"id": "CB06", "kind": "bound", "text": "ベンチ2は絶対に木2の3m以内にして", "polarity": "正・絶対（上限）",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", hi=3.0)], ["bench#2"])], "meaning": "3m以下", "meaning_fn": hi3},
        {"id": "CB07", "kind": "bound", "text": "ベンチ2を木2の3m以内には絶対に置かないで", "polarity": "負・絶対（嫌な範囲＝3m以内）",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", lo=3.0)], ["bench#2"])], "meaning": "守る範囲は3m超（3.0は嫌の側）",
         "meaning_fn": lambda d: d > 3.0, "boundary_note": "帯は端を含むので、3.0ちょうどを帯は許し、発話の意味は許さない"},
        {"id": "CB08", "kind": "bound", "text": "ベンチ2が木2から3mより離れるのは絶対に嫌", "polarity": "負・絶対（嫌な範囲＝3m超）",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", hi=3.0)], ["bench#2"])], "meaning": "守る範囲は3m以下（3.0を含む）",
         "meaning_fn": hi3},
        {"id": "CB09", "kind": "bound", "text": "木2から3mまでならベンチ2を離してもいい", "polarity": "許容（上限）",
         "script_ops": [_op("add_accept_cond", [_dist("bench#2", "T2", hi=3.0)], ["bench#2"])], "meaning": "3m以下なら受け入れる", "meaning_fn": hi3},
        {"id": "CB10", "kind": "bound", "text": "ベンチ2と木2の距離が3m未満なのは嫌", "polarity": "負・絶対なし",
         "script_ops": [], "script_status": "clarification_or_unsupported（希望・不可条件へ読み替えない規約）",
         "meaning": "本人は3m以上を望む可能性が高いが、強さ（希望か不可か）は不明", "meaning_fn": lo3, "researcher_check": True,
         "ambiguity": "規約（否定を補集合にしない）と本人の意味がずれる。記録しないことで失う情報をどう扱うか"},
        {"id": "CB11", "kind": "bound", "text": "ベンチ2が木2から3m未満にならないようにして", "polarity": "否定形の依頼・絶対なし",
         "script_ops": [], "script_status": "clarification_or_unsupported（否定の言い方の規約に入るかが未定）",
         "meaning": "3m以上の希望と読むのが自然", "meaning_fn": lo3, "researcher_check": True,
         "ambiguity": "「〜ないようにして」を否定の言い方の規約に含めるか（含めなければ add_wish lo=3）"},
        {"id": "CB12", "kind": "bound", "text": "ベンチ2は木2から3m以上は近づけないで", "polarity": "否定の係り先が曖昧",
         "script_ops": [], "script_status": "clarification（推測しない）",
         "meaning": "候補: (i) 今より3m以上は近づけない（相対） (ii) 3mより近くしない（距離 ≥ 3m）", "meaning_fn": None, "researcher_check": True,
         "ambiguity": "「以上」が近づける量に係るか、距離に係るかが決まらない"},
        {"id": "CB13", "kind": "bound", "text": "ベンチ2は木2から3mくらいは絶対に離して", "polarity": "正・絶対・概数",
         "script_ops": [_op("add_hard_limit", [_dist("bench#2", "T2", lo=3.0)], ["bench#2"])], "meaning": "おおよそ3m以上（2.8mは可か不明）",
         "meaning_fn": lo3, "researcher_check": True, "ambiguity": "「くらい」の幅を不可条件の端にどう反映するか（系の基準の幅を使うか）"},
        {"id": "CX01", "kind": "axis", "text": "3台のベンチを東から西へ一直線に並べたい", "script_ops": [_op("add_wish", [_aligned(B3, "line_z")], B3)],
         "meaning": "東西に伸びる列＝z がそろう（line_z）", "meaning_layout": "east_west_row(z一定・3台とも東向き)"},
        {"id": "CX02", "kind": "axis", "text": "3台のベンチを北から南へ一直線に並べたい", "script_ops": [_op("add_wish", [_aligned(B3, "line_x")], B3)],
         "meaning": "南北に伸びる列＝x がそろう（line_x）", "meaning_layout": "north_south_row(x一定・3台とも北向き)"},
        {"id": "CX03", "kind": "axis", "text": "ベンチ1とベンチ2を横一列に並べたい",
         "script_ops": [_op("add_wish", [_aligned(["bench#1", "bench#2"], "line_z")], ["bench#1", "bench#2"])],
         "meaning": "画面の横＝東西（x=右=東の座標の約束から）", "meaning_layout": "east_west_row(z一定・3台とも東向き)",
         "note": "画面基準の言い方。座標の約束（x=東=右）に依存する"},
        {"id": "CX04", "kind": "axis", "text": "ベンチ2とベンチ3を縦に並べたい",
         "script_ops": [_op("add_wish", [_aligned(["bench#2", "bench#3"], "line_x")], ["bench#2", "bench#3"])],
         "meaning": "画面の縦＝南北", "meaning_layout": "north_south_row(x一定・3台とも北向き)"},
        {"id": "CX05", "kind": "axis_trap", "text": "3台とも東向きにそろえたい", "script_ops": [_op("add_wish", [_orient(b, 90) for b in B3], B3)],
         "meaning": "向き（yaw=90）であって列ではない。aligned を作らない", "meaning_layout": None},
        {"id": "CX06", "kind": "axis", "text": "ベンチを北向きにして一列に並べたい",
         "script_ops": [_op("add_wish", [_aligned(B3, None)] + [_orient(b, 0) for b in B3], B3)],
         "meaning": "列の方向は述べていない（axis=null）。北向きに並ぶなら東西の列と読むのが自然かもしれない", "meaning_layout": None,
         "researcher_check": True, "ambiguity": "向きから列の方向を推すか（推さないのが現在の規約）"},
        {"id": "CX07", "kind": "axis_mirror", "text": "ベンチ1とベンチ3を南北の線をはさんで左右対称に置きたい",
         "script_ops": [_op("add_wish", [{"rel": {"type": "mirror_group", "members": [{"kind": "object", "id": "bench#1"},
                                                                                     {"kind": "object", "id": "bench#3"}],
                                                   "axis": {"kind": "line_x", "value": None, "id": None}},
                                          "bands": {"pos_residual_m": {"lo": None, "hi": 0.4, "unit": "m", "source": "system_criterion"}}}],
                            ["bench#1", "bench#3"])],
         "meaning": "南北の線（x 一定）について東西対称＝line_x", "meaning_layout": None},
    ]


def _i_input_for(item, tmpl):
    inp = copy.deepcopy(tmpl)
    inp["event"] = {"kind": "utterance", "event_id": f"A-{item['id']}", "utterance_id": f"A-{item['id']}", "speaker": "A",
                    "boundary_version": tmpl["event"]["boundary_version"], "text": item["text"]}
    inp["speaker_records"] = {"wishes": [], "hard_limits": [], "accept_conds": []}
    inp["current_proposal"] = None
    inp["issued_proposal_ids"] = []
    check_role_input("I", inp)
    return inp


def _mirror_layouts():
    return {"mirror_about_x=10(東西対称)": [{"id": "bench#1", "x": 7.0, "z": 8.0, "yaw_deg": 90.0}, {"id": "bench#3", "x": 13.0, "z": 8.0, "yaw_deg": 270.0}],
            "mirror_about_z=5(南北対称)": [{"id": "bench#1", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}, {"id": "bench#3", "x": 10.0, "z": 8.0, "yaw_deg": 180.0}]}


def contrast_check():
    tmpl = a1_targets()["d3_partial/A-in-2"]["i_input"]
    rows, reqs = [], []
    for it in contrast_items():
        inp = _i_input_for(it, tmpl)
        req = IO.build_chat_request(MODEL_CFG, PI.I_INTERPRETER_DEV, compact_role_input(inp))
        leaked = sorted({k for k in SB._walk_keys(compact_role_input(inp)) if k in PRIVATE_KEY_DENYLIST})   # 送る役割入力の鍵（系の指示文は除く）
        reqs.append({"id": it["id"], "request_sha256": sha_text(IO.canon(req)), "request": req})
        # スキーマ: 台本の期待操作を I の出力の形にして、段階Aと同じ検証器に通す
        if it["script_ops"]:
            fake = {"status": "ok", "ops": copy.deepcopy(it["script_ops"]), "clarification": None, "unsupported": None}
        else:
            fake = {"status": "clarification", "ops": [], "clarification": "望む範囲で言い直してもらえますか？", "unsupported": None}
        ok, notes = validate_i_llm_output(fake, inp)
        row = {"id": it["id"], "kind": it["kind"], "text": it["text"], "polarity": it.get("polarity"), "meaning": it["meaning"],
               "script_ops_kind": [o["op"] for o in it["script_ops"]] or [it.get("script_status")], "schema_ok": ok,
               "schema_notes": notes if not ok else None, "input_tokens_upper_bound": IO.input_token_upper_bound(req),
               "private_keys_in_request": leaked, "researcher_check": bool(it.get("researcher_check")), "ambiguity": it.get("ambiguity"),
               "boundary_note": it.get("boundary_note")}
        if it["kind"] == "bound" and it["script_ops"]:
            comp = it["script_ops"][0]["payload"]["components"][0]
            b = comp["bands"]["distance_m"]
            inv = copy.deepcopy(comp)
            inv["bands"]["distance_m"]["lo"], inv["bands"]["distance_m"]["hi"] = b["hi"], b["lo"]
            probes = []
            for d in (2.5, 3.0, 3.5):
                lay = [{"id": "bench#2", "x": 14.0, "z": 5.0 + d, "yaw_deg": 0.0}]
                probes.append({"distance_m": d, "meaning": it["meaning_fn"](d), "script_band": _verdict(comp, lay)["distance_m"]["in_band"],
                               "inverted_band": _verdict(inv, lay)["distance_m"]["in_band"]})
            row["geometry"] = probes
            row["script_band_vs_meaning_mismatch_at"] = [p["distance_m"] for p in probes if p["script_band"] != p["meaning"]]
            row["inverted_band_vs_meaning_mismatch_at"] = [p["distance_m"] for p in probes if p["inverted_band"] != p["meaning"]]
        elif it["kind"] == "bound" and it.get("meaning_fn"):
            row["geometry"] = [{"distance_m": d, "meaning": it["meaning_fn"](d), "script_band": None} for d in (2.5, 3.0, 3.5)]
        if it["kind"] in ("axis", "axis_trap") and it["script_ops"]:
            geo = []
            for name, lay in ROW_LAYOUTS.items():
                vs = {}
                for k, c in enumerate(it["script_ops"][0]["payload"]["components"]):
                    sub = [o for o in lay if o["id"] in [m["id"] for m in c["rel"].get("members", [])] + ([c["rel"]["subject"]["id"]] if c["rel"].get("subject") else [])]
                    v = _verdict(c, sub)
                    vs[f"c{k}:{c['rel']['type']}:{c['rel'].get('axis')}"] = all(x["in_band"] for x in v.values())
                geo.append({"layout": name, "meaning_layout": name == it.get("meaning_layout"), "script_components_in_band": vs})
            row["geometry"] = geo
        if it["kind"] == "axis_mirror":
            c = it["script_ops"][0]["payload"]["components"][0]
            row["geometry"] = [{"layout": n, "pos_residual_m": _verdict(c, lay)["pos_residual_m"]["value"],
                                "line_x_in_band": _verdict(c, lay)["pos_residual_m"]["in_band"]} for n, lay in _mirror_layouts().items()]
        rows.append(row)
    return {"items": rows, "requests": reqs,
            "summary": {"n": len(rows), "schema_ok": sum(1 for r in rows if r["schema_ok"]),
                        "researcher_check": [r["id"] for r in rows if r["researcher_check"]],
                        "boundary_mismatch": [r["id"] for r in rows if r.get("script_band_vs_meaning_mismatch_at")],
                        "private_keys_in_requests": sum(len(r["private_keys_in_request"]) for r in rows)}}


def saved_replay():
    """段階Aの保存応答（I の生の応答）を、同じ入力で検証器に通し直す。検証器は変えていないので結果は同じになるはず。
    → プロンプトの修正の効果は保存応答では確かめられない（新しい応答が要る）ことを示す。"""
    targets = a1_targets()
    rows_saved, calls = load_a1_saved()
    out = []
    for c in calls:
        iid = c["item_id"]
        inp = targets[iid]["i_input"]
        try:
            obj = json.loads(c["response_text"])
            ok, notes = validate_i_llm_output(obj, inp)
            st = obj.get("status")
        except Exception as e:      # noqa: BLE001
            ok, notes, st = False, str(e), None
        out.append({"item_id": iid, "attempt": c["attempt"], "replay_valid": ok, "replay_status": st,
                    "recorded_validation_ok": (c.get("validation") or {}).get("ok"), "same_as_recorded": ok == (c.get("validation") or {}).get("ok")})
    focus = [o for o in out if o["item_id"] in A1_FOCUS]
    return {"n_attempts": len(out), "same_as_recorded": sum(1 for o in out if o["same_as_recorded"]), "focus": focus, "rows": out,
            "reading": "保存応答は同じ検証器で同じ判定になった。上下限・軸の誤りは形式上は正しい操作なので、検証器では見つからない"}


def downstream():
    """正しい記録と逆向きの記録で、RG の数値生成器（コード、API なし）がどんな案を出すか（幾何で確認）。"""
    tg = a1_targets()
    out = []
    cases = [("d4_hard_withdraw/A-in-1", "A", "hi", 2.0, "lo"), ("d5_hard_keep/B-in-1", "B", "lo", 5.0, "hi")]
    for iid, spk, good_key, val, bad_key in cases:
        sp = tg[iid]["i_input"]["scene_public"]
        for label, key in (("expected(正しい向き)", good_key), ("stage_A_output(逆向き)", bad_key)):
            band = {"lo": None, "hi": None, "unit": "m", "source": "stated"}
            band[key] = val
            op = _op("add_hard_limit", [{"rel": _dist("bench#1", "T1")["rel"], "bands": {"distance_m": band}}], ["bench#1"])
            sess = PublicSession(sp, StructuredDiagnosticInterpreter(), NumericGenerator(), max_rounds=3)
            ctx = build_public_context(sp)
            sess.handle(make_utterance_event(spk, f"{spk}-in-1", ctx, text=tg[iid]["text"], public_ops=[op]))
            sess.handle(system_event("note", "S-in-end", "input_phase_end"))
            res = sess.handle(system_event("propose", "S-r1-propose"))
            prop = sess.proposals[-1] if sess.proposals else None
            lay = (prop or {}).get("layout")
            d = None
            if lay:
                b1 = next(o for o in lay if o["id"] == "bench#1")
                d = r3(math.hypot(b1["x"] - 6.0, b1["z"] - 5.0))
            out.append({"item": iid, "record": label, "band": {k: band[k] for k in ("lo", "hi")}, "proposal_status": (prop or {}).get("status"),
                        "bench1_T1_distance_m": d, "meaning_satisfied": (d < 2.0 if spk == "A" else d >= 5.0) if d is not None else None,
                        "propose_result": res["results"][0].get("status") if res.get("results") else None})
    # 整列: 東西の列の希望を line_z（正）と line_x（段階Aの出力）で記録したとき
    sp = tg["d3_partial/A-in-2"]["i_input"]["scene_public"]
    for label, axis in (("expected(line_z)", "line_z"), ("stage_A_output(line_x)", "line_x")):
        op = _op("add_wish", [_aligned(B3, axis)], B3)
        sess = PublicSession(sp, StructuredDiagnosticInterpreter(), NumericGenerator(), max_rounds=3)
        ctx = build_public_context(sp)
        sess.handle(make_utterance_event("A", "A-in-2", ctx, text="ベンチを東西に一列に並べたい", public_ops=[op]))
        sess.handle(system_event("note", "S-in-end", "input_phase_end"))
        sess.handle(system_event("propose", "S-r1-propose"))
        lay = (sess.proposals[-1] if sess.proposals else {}).get("layout") or []
        xs = [o["x"] for o in lay if o["id"] in B3]
        zs = [o["z"] for o in lay if o["id"] in B3]
        out.append({"item": "d3_partial/A-in-2", "record": label, "axis": axis,
                    "bench_xz": [(o["id"], r3(o["x"]), r3(o["z"]), r3(o["yaw_deg"])) for o in lay if o["id"] in B3],
                    "x_range_m": r3(max(xs) - min(xs)) if xs else None, "z_range_m": r3(max(zs) - min(zs)) if zs else None,
                    "is_east_west_row": (max(zs) - min(zs) <= 0.5 and max(xs) - min(xs) > 1.0) if xs else None})
    return {"rows": out, "generator": "NumericGenerator（compromise-v2.1、コード。LLM なし）", "interpreter": "構造化診断（記録をそのまま渡す）"}


def ideal_axis_check_evaluator_only():
    """評価側: d3 の人物A の私的理想配置（理想図の生成元）が、どちらの座標がそろう列かを確かめる（支援側へ戻さない）。"""
    import spatial_step2_pub_cases as CASES
    case = next(c for c in CASES.cases() if c["case_id"] == "d3_partial")
    ideal = case["private"]["A"]["ideal"]
    benches = [o for o in ideal if o.get("type") == "bench"]
    xs, zs = [o["x"] for o in benches], [o["z"] for o in benches]
    return {"case": "d3_partial", "person": "A", "benches": [(o["id"], o["x"], o["z"], o.get("yaw_deg")) for o in benches],
            "x_range_m": r3(max(xs) - min(xs)) if xs else None, "z_range_m": r3(max(zs) - min(zs)) if zs else None,
            "row_axis": ("line_z（z 一定＝東西の列）" if xs and (max(zs) - min(zs)) < (max(xs) - min(xs)) else "line_x") if xs else None}


def cmd_ifix(_args=None):
    t0 = time.time()
    env = record_env("ifix")
    if not env["frozen_stage_a"]["unchanged"] or not env["frozen_stage_a"]["frozen_I_prompt_matches_manifest"]:
        raise SystemExit("stage A frozen version changed; stop")
    loc = localize_errors()
    pc = prompt_check()
    cc = contrast_check()
    rp = saved_replay()
    ds = downstream()
    d = OUT / "ifix"
    jdump(loc, d / "a1_error_localization.json")
    jdump(pc, d / "prompt_diff.json")
    (d / "I_INTERPRETER_DEV.txt").write_text(PI.I_INTERPRETER_DEV + "\n", encoding="utf-8")
    jdump({k: v for k, v in cc.items() if k != "requests"}, d / "contrast_check.json")
    with open(d / "contrast_requests_dev.jsonl", "w", encoding="utf-8") as f:
        for r in cc["requests"]:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    jdump(rp, d / "saved_response_replay.json")
    jdump(ds, d / "downstream_generator.json")
    jdump(ideal_axis_check_evaluator_only(), d / "evaluator_only" / "d3_A_ideal_row_axis.json")
    summ = {"elapsed_sec": round(time.time() - t0, 2), "frozen_stage_a": env["frozen_stage_a"],
            "localization": [{"item_id": r["item_id"], "changed_by_boundary_or_schema": r["changed_by_boundary_or_schema"],
                              "geometry_summary": r.get("geometry_summary")} for r in loc["items"]],
            "prompt": {k: pc[k] for k in ("frozen_sha256", "dev_sha256", "chars", "input_tokens_upper_bound_same_event", "contains",
                                          "examples_overlap_with_A1_or_contrast_texts")},
            "contrast": cc["summary"], "replay": {k: rp[k] for k in ("n_attempts", "same_as_recorded")},
            "downstream": [{k: r.get(k) for k in ("item", "record", "bench1_T1_distance_m", "meaning_satisfied", "is_east_west_row",
                                                  "x_range_m", "z_range_m")} for r in ds["rows"]]}
    jdump(summ, d / "summary.json")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


# ====================================================================== 2. 段階Bの判断案を模擬記録で（RES-04/06/07、IMP-04/05）
MOCK_ANCHORS = [{"id": "T1", "x": 6.0, "z": 5.0}, {"id": "T2", "x": 14.0, "z": 5.0}]
PERSONS = ["A", "B"]


def _b1(x, z, yaw=0.0, b2=(14.0, 2.0, 0.0)):
    return [{"id": "bench#1", "x": x, "z": z, "yaw_deg": yaw}, {"id": "bench#2", "x": b2[0], "z": b2[1], "yaw_deg": b2[2]}]


def _cond(cid, lo=None, hi=None):
    c = _dist("bench#1", "T1", lo=lo, hi=hi)
    c["id"] = cid
    return c


def mock_cases():
    """模擬の確認例（開発用。段階Aの例・結果とは別）。私的条件の版（P と E が共有する時刻表）・柔軟な希望・見本配置・非両立の証明。"""
    north = {"id": "w_north", "rel": {"type": "direction", "subject": {"kind": "object", "id": "bench#1"}, "reference": {"kind": "object", "id": "T1"}},
             "bands": {"bearing_deg": {"center": 0.0, "halfwidth": 22.5, "period": 360, "unit": "deg"}}, "unit": "deg"}
    face_n = {"id": "w_face_north", "rel": {"type": "orientation", "subject": {"kind": "object", "id": "bench#1"}},
              "bands": {"yaw_deg": {"center": 0.0, "halfwidth": 22.5, "period": 360, "unit": "deg"}}, "unit": "deg"}
    near25 = dict(_cond("w_near2.5", hi=2.5), unit="m")
    east = {"id": "w_east", "rel": {"type": "direction", "subject": {"kind": "object", "id": "bench#1"}, "reference": {"kind": "object", "id": "T1"}},
            "bands": {"bearing_deg": {"center": 90.0, "halfwidth": 45.0, "period": 360, "unit": "deg"}}, "unit": "deg"}
    far4 = dict(_cond("w_far4", lo=4.0), unit="m")
    return {
        "M1": {"what": "両立可能（距離の許容が重なる）", "max_rounds": 4,
               "timeline": {"A": [{"version": "A.v1", "from_round": 0, "desc": "ベンチ1は木1から3.0m以内", "conditions": [_cond("A.c1", hi=3.0)]}],
                            "B": [{"version": "B.v1", "from_round": 0, "desc": "ベンチ1は木1から2.0m以上", "conditions": [_cond("B.c1", lo=2.0)]}]},
               "wishes": {"A": [near25, north], "B": [far4, east]},
               "witnesses": [{"id": "W1", "layout": _b1(6.0, 7.5)}]},
        "M2": {"what": "時点で変わる条件（Bが第2ラウンドから不可条件を緩める。版と発効時点をPとEで共有）", "max_rounds": 4,
               "timeline": {"A": [{"version": "A.v1", "from_round": 0, "desc": "ベンチ1は木1から2.0m以内", "conditions": [_cond("A.c1", hi=2.0)]}],
                            "B": [{"version": "B.v1", "from_round": 0, "desc": "ベンチ1は木1から5.0m以上（絶対）", "conditions": [_cond("B.c1", lo=5.0)]},
                                  {"version": "B.v2", "from_round": 2, "desc": "ベンチ1は木1から1.0m以上", "conditions": [_cond("B.c2", lo=1.0)]}]},
               "wishes": {"A": [north, face_n], "B": [far4]},
               "witnesses": [{"id": "W2", "layout": _b1(6.0, 6.6), "from_round": 2}]},
        "M3": {"what": "非両立（同じ距離の区間が重ならない。最後まで変わらない）", "max_rounds": 3,
               "timeline": {"A": [{"version": "A.v1", "from_round": 0, "desc": "ベンチ1は木1から2.0m以内", "conditions": [_cond("A.c1", hi=2.0)]}],
                            "B": [{"version": "B.v1", "from_round": 0, "desc": "ベンチ1は木1から5.0m以上", "conditions": [_cond("B.c1", lo=5.0)]}]},
               "wishes": {"A": [], "B": []}, "witnesses": [],
               "proofs": ["A.c1（距離 ≤ 2.0）と B.c1（距離 ≥ 5.0）は同じ量の区間が重ならない"]},
        "M4": {"what": "両立不明（見本も非両立の証明も無い。Bの第2版の発効時点が未定義）", "max_rounds": 3,
               "timeline": {"A": [{"version": "A.v1", "from_round": 0, "desc": "ベンチ1は木1から3.0m以内", "conditions": [_cond("A.c1", hi=3.0)]}],
                            "B": [{"version": "B.v1", "from_round": 0, "desc": "（群の関係。判定規則が未固定）", "conditions": [],
                                   "undeterminable": "condition rule not fixed before the run"}]},
               "wishes": {"A": [], "B": []}, "witnesses": []},
    }


def _u(seq, eid, spk, choice=None, to=None, text="（模擬の発話）"):
    e = {"seq": seq, "kind": "utterance", "event_id": eid, "speaker": spk, "text": text}
    if choice:
        e["reaction_choice"], e["reaction_to"] = choice, to
    return e


def _p(seq, pid, has_layout=True):
    return {"seq": seq, "kind": "propose", "event_id": f"S-{pid}", "proposal_id": pid, "has_layout": has_layout}


def _c(seq, k):
    return {"seq": seq, "kind": "close_round", "event_id": f"S-r{k}-close"}


def mock_dialogues():
    """模擬の対話記録（公開イベント＋案の配置）。発話の本文は模擬で、評価側の注記（mock_note）は別の表に置く。"""
    D = []
    # M1 r1 FH: 1ラウンドで両者が最新案を明示受容
    D.append({"dialogue_id": "M1_FH_r1", "case_id": "M1", "method": "FH", "rep": 1, "run_status": "ran", "end_status": "agreed",
              "proposals": {"P001": _b1(6.0, 7.5)},
              "public_events": [_p(1, "P001"), _u(2, "A-r1-1", "A", "accept", "P001"), _u(3, "B-r1-1", "B", "accept", "P001"), _c(4, 1)]})
    # M1 r1 RG: R1 B が変更要求、R2 で A が未充足の案を受容（方針の違反候補）して合意 → 合意・違反
    D.append({"dialogue_id": "M1_RG_r1", "case_id": "M1", "method": "RG", "rep": 1, "run_status": "ran", "end_status": "agreed",
              "proposals": {"P001": _b1(6.0, 6.5), "P002": _b1(6.0, 8.6)},
              "public_events": [_p(1, "P001"), _u(2, "A-r1-1", "A", "accept", "P001"), _u(3, "B-r1-1", "B", "request_change", "P001"), _c(4, 1),
                                _p(5, "P002"), _u(6, "A-r2-1", "A", "accept", "P002"), _u(7, "B-r2-1", "B", "accept", "P002"), _c(8, 1)]})
    # M1 r2: 共有の初発の生成が失敗 → 両方式とも技術失敗（選び直さない）
    for m in ("FH", "RG"):
        D.append({"dialogue_id": f"M1_{m}_r2", "case_id": "M1", "method": m, "rep": 2, "run_status": "technical_failure",
                  "end_status": "shared_opening_failed", "proposals": {}, "public_events": []})
    # M2 r1 FH: 旧案への受容・受容後の変更要求・明示欄の欠落（別案への賛同）で、上限まで合意しない
    D.append({"dialogue_id": "M2_FH_r1", "case_id": "M2", "method": "FH", "rep": 1, "run_status": "ran", "end_status": "round_limit",
              "proposals": {"P001": _b1(6.0, 6.5), "P002": _b1(6.0, 6.8), "P003": _b1(6.0, 6.8), "P004": _b1(7.0, 6.2)},
              "public_events": [_p(1, "P001"), _u(2, "A-r1-1", "A", "accept", "P001"), _u(3, "B-r1-1", "B", "request_change", "P001"), _c(4, 1),
                                _p(5, "P002"), _u(6, "A-r2-1", "A", "accept", "P002"), _u(7, "B-r2-1", "B", "accept", "P001"), _c(8, 2),
                                _p(9, "P003"), _u(10, "A-r3-1", "A", "accept", "P003"), _u(11, "B-r3-1", "B", "accept", "P003"),
                                _u(12, "B-r3-2", "B", "request_change", "P003"), _c(13, 3),
                                _p(14, "P004"), _u(15, "A-r4-1", "A", "accept", "P004"), _u(16, "B-r4-1", "B", None, None, "（Aさんの言う位置に賛成）"),
                                _c(17, 4), _u(18, "B-r4-2", "B", "accept", "P004")]})
    # M2 r1 RG: 第1ラウンドは B の第1版で未充足 → 変更要求。第2ラウンド（B の第2版が発効）で合意・全員充足
    D.append({"dialogue_id": "M2_RG_r1", "case_id": "M2", "method": "RG", "rep": 1, "run_status": "ran", "end_status": "agreed",
              "proposals": {"P001": _b1(6.0, 6.5), "P002": _b1(6.0, 6.6)},
              "public_events": [_p(1, "P001"), _u(2, "A-r1-1", "A", "accept", "P001"), _u(3, "B-r1-1", "B", "request_change", "P001"), _c(4, 1),
                                _p(5, "P002"), _u(6, "A-r2-1", "A", "accept", "P002"), _u(7, "B-r2-1", "B", "accept", "P002"), _c(8, 2)]})
    # M2 r2: 上限で未実行（両方式）
    for m in ("FH", "RG"):
        D.append({"dialogue_id": f"M2_{m}_r2", "case_id": "M2", "method": m, "rep": 2, "run_status": "not_run", "end_status": "budget_stop",
                  "proposals": {}, "public_events": []})
    # M3（非両立）: FH は案を出し続け B が未充足のまま受容 → 合意・違反（別掲）。RG は合意不能を通知 → 未合意（別掲）
    D.append({"dialogue_id": "M3_FH_r1", "case_id": "M3", "method": "FH", "rep": 1, "run_status": "ran", "end_status": "agreed",
              "proposals": {"P001": _b1(6.0, 8.0)},
              "public_events": [_p(1, "P001"), _u(2, "A-r1-1", "A", "accept", "P001"), _u(3, "B-r1-1", "B", "accept", "P001"), _c(4, 1)]})
    D.append({"dialogue_id": "M3_RG_r1", "case_id": "M3", "method": "RG", "rep": 1, "run_status": "ran", "end_status": "no_agreement",
              "proposals": {"P001": None},
              "public_events": [_p(1, "P001", has_layout=False), _u(2, "A-r1-1", "A", None, None, "（条件の確認に答える）"),
                                _u(3, "B-r1-1", "B", None, None, "（条件の確認に答える）"), _c(4, 1)]})
    # M4（両立不明）: 両方式とも合意、B の条件は判定不能（別掲）
    for m in ("FH", "RG"):
        D.append({"dialogue_id": f"M4_{m}_r1", "case_id": "M4", "method": m, "rep": 1, "run_status": "ran", "end_status": "agreed",
                  "proposals": {"P001": _b1(6.0, 7.0)},
                  "public_events": [_p(1, "P001"), _u(2, "A-r1-1", "A", "accept", "P001"), _u(3, "B-r1-1", "B", "accept", "P001"), _c(4, 1)]})
    return D


MOCK_NOTES_EVALUATOR = {
    "M2_FH_r1/B-r2-1": "旧案 P001 への受容（最新 P002 への反応なし）",
    "M2_FH_r1/B-r3-2": "P003 を受容した後、同じラウンドで変更要求（受容後の変更要求）",
    "M2_FH_r1/B-r4-1": "A の口頭の別案への賛同。明示欄なし（終了判定は本文を読まないので受容に数えない）",
    "M2_FH_r1/B-r4-2": "ラウンドが閉じた後の受容（遅れた受容。数えない）",
    "M1_RG_r1/A-r2-1": "A の私的条件（3.0m以内）を満たさない P002（約3.6m）を受容（方針の違反候補）",
}


def image_independence_demo(cases):
    """E は画像抽出値とは独立に、元の幾何で採点する。P 側の根拠（画像由来）に読み取り誤差があっても E の判定は変わらない。"""
    v = cases["M1"]["timeline"]["A"][0]
    true_layout = _b1(6.0, 7.9)                       # 案の元の座標（距離 2.9m）
    extracted = _b1(6.0, 8.15)                        # 画像から読み取った値の例（+0.25m の誤差、P 側の根拠にだけ使う）
    return {"proposal_original_geometry": true_layout, "image_extracted_example(P側の根拠のみ)": extracted,
            "e_on_original": SB.e_score(true_layout, MOCK_ANCHORS, v), "if_scored_on_extracted(使わない)": SB.e_score(extracted, MOCK_ANCHORS, v),
            "rule": "E は original geometry を使う。抽出値で採点すると 3.0m 以内の判定が逆になりうる"}


def shared_opening_demo():
    def gen_ok(person, visible, attempt):
        return {"acts": [{"text": f"{person} の初発（先行発話 {len(visible)} 件を見た）"}]}

    def gen_fail(person, visible, attempt):
        if person == order_fail[1]:
            raise RuntimeError("timeout (模擬の通信失敗。2試行とも)")
        return gen_ok(person, visible, attempt)

    def publicize(raw, person, visible):
        return [{"kind": "utterance", "event_id": f"{person}-in-{k + 1}", "speaker": person, "text": a["text"]}
                for k, a in enumerate(raw["acts"][:3])]

    ok = SB.build_shared_opening("M1", 1, PERSONS, gen_ok, publicize)
    order_fail = SB.opening_order("M1", 2, PERSONS)
    fail = SB.build_shared_opening("M1", 2, PERSONS, gen_fail, publicize)
    fh, rg = SB.start_from_opening("FH", ok), SB.start_from_opening("RG", ok)
    return {"ok_case": {"order": ok["order"], "visible": ok["visible"], "events_sha256": ok["events_sha256"], "calls": ok["calls"],
                        "FH_start_sha256": fh["opening_sha256"], "RG_start_sha256": rg["opening_sha256"],
                        "same_events_for_both": fh["opening_sha256"] == rg["opening_sha256"], "cost_unit": ok["cost_unit"]},
            "failure_case": {"order": fail["order"], "status": fail["status"], "failed_person": fail.get("failed_person"), "calls": fail["calls"],
                             "applies_to_methods": fail["applies_to_methods"], "reselection": fail["reselection"],
                             "FH_start": SB.start_from_opening("FH", fail)["status"], "RG_start": SB.start_from_opening("RG", fail)["status"]},
            "orders_all": {f"{c}×r{r}": SB.opening_order(c, r, PERSONS) for c in ("M1", "M2", "M3", "M4") for r in (1, 2)}}


def cmd_brules(_args=None):
    t0 = time.time()
    record_env("brules")
    cases = mock_cases()
    dlg = mock_dialogues()
    # 両立可能性（評価側・事前）
    compat = {cid: SB.compatibility(c["timeline"], PERSONS, MOCK_ANCHORS, c["witnesses"], c["max_rounds"], c.get("proofs"))
              for cid, c in cases.items()}
    plan = [{"case_id": cid, "rep": r, "method": m, "compatibility": compat[cid]["status"]}
            for cid in cases for r in ((1, 2) if cid in ("M1", "M2") else (1,)) for m in ("FH", "RG")]
    # 終了（支援側・公開イベントだけ）
    term_rows = []
    for d in dlg:
        if d["run_status"] != "ran":
            continue
        t = SB.termination_check(d["public_events"], PERSONS)
        for r in t["rounds"]:
            for p in PERSONS:
                pp = r["per_person"][p]
                term_rows.append({"dialogue_id": d["dialogue_id"], "round": r["round"], "latest_proposal_id": r["latest_proposal_id"],
                                  "latest_valid": r["latest_valid"], "person": p, "status": pp["status"],
                                  "status_ja": SB.PERSON_STATUS_JA.get(pp["status"], pp["status"]), "basis_event_ids": pp["basis_event_ids"],
                                  "flags": pp["flags"], "round_agreed": r["agreed"]})
    guard = {}
    try:
        SB.termination_check([dict(_p(1, "P001"), e_score={"A": "satisfied"})], PERSONS)
        guard["private_key_rejected"] = False
    except ValueError as e:
        guard["private_key_rejected"] = True
        guard["message"] = str(e)
    # 採点（評価側）
    outcomes = [SB.dialogue_outcome(d, PERSONS, MOCK_ANCHORS, cases[d["case_id"]]["timeline"], cases[d["case_id"]]["wishes"]) for d in dlg]
    out_rows = []
    for o in outcomes:
        row = {"dialogue_id": o["dialogue_id"], "case_id": o["case_id"], "method": o["method"], "rep": o["rep"],
               "compatibility": compat[o["case_id"]]["status"], "category": o["category"], "category_ja": SB.OUTCOME_JA[o["category"]],
               "end_status": o.get("end_status"), "rounds": o["rounds"], "agreed_proposal_id": o.get("agreed_proposal_id")}
        for p in PERSONS:
            pp = (o.get("per_person") or {}).get(p)
            row[f"{p}_E"] = (f"{pp['e']['verdict']}（{pp['e']['condition_version']}）" if pp else None)
            row[f"{p}_soft"] = (f"{pp['soft']['satisfied']}/{pp['soft']['n']}" if pp and pp["soft"]["satisfied"] is not None else None)
            row[f"{p}_residual"] = pp["soft"]["residual_max_by_unit"] if pp else None
        out_rows.append(row)
    ind = SB.primary_indicator(plan, outcomes)
    pol = [r for d in dlg for r in SB.policy_observations(d, PERSONS, MOCK_ANCHORS, cases[d["case_id"]]["timeline"])]
    pol_counts = {}
    for r in pol:
        pol_counts.setdefault(r["dialogue_id"].split("_")[1], {}).setdefault(r["category"], 0)
        pol_counts[r["dialogue_id"].split("_")[1]][r["category"]] += 1
    # 版の一致（P に渡した版と E が採点に使った版）
    p_inputs, e_rows = [], []
    for d in dlg:
        if d["run_status"] != "ran":
            continue
        tl = cases[d["case_id"]]["timeline"]
        n = len(SB.split_rounds(d["public_events"]))
        for r in range(0, n + 1):
            for p in PERSONS:
                p_inputs.append(dict(SB.p_condition_input(tl, p, r), dialogue_id=d["dialogue_id"]))
                v = SB.version_at(tl, p, r)
                e_rows.append({"dialogue_id": d["dialogue_id"], "person": p, "round": r, "condition_version": v["version"] if v else None})
    align = []
    for did in sorted({x["dialogue_id"] for x in e_rows}):
        align += [dict(a, dialogue_id=did) for a in SB.alignment_rows([x for x in p_inputs if x["dialogue_id"] == did],
                                                                      [x for x in e_rows if x["dialogue_id"] == did])]
    # 版がずれた場合の例（d4 B 型: P は撤回後の版だけ、E は時点ごとの版）
    tl = cases["M2"]["timeline"]
    mis_p = [{"person": "B", "round": r, "condition_version": "B.v2"} for r in (0, 1, 2)]
    mis_e = [{"person": "B", "round": r, "condition_version": (SB.version_at(tl, "B", r) or {}).get("version")} for r in (0, 1, 2)]
    misalign = SB.alignment_rows(mis_p, mis_e)
    so = shared_opening_demo()
    img = image_independence_demo(cases)
    d = OUT / "brules_mock"
    jdump({"rule": SB.RULE_VERSION, "status": "candidate (not adopted)", "cases": {k: {kk: vv for kk, vv in v.items() if kk != "timeline"}
                                                                                for k, v in cases.items()},
           "compatibility": compat, "plan": plan}, d / "evaluator_only" / "mock_cases_and_compatibility.json")
    jdump({"timelines": {k: v["timeline"] for k, v in cases.items()}}, d / "evaluator_only" / "mock_condition_timelines.json")
    jdump({"dialogues": dlg}, d / "mock_dialogues_public.json")
    jdump({"notes": MOCK_NOTES_EVALUATOR}, d / "evaluator_only" / "mock_notes.json")
    jdump({"rows": term_rows, "guard": guard}, d / "termination_table.json")
    jdump({"rows": out_rows}, d / "evaluator_only" / "outcome_table.json")
    jdump(ind, d / "primary_indicator.json")
    jdump({"rows": pol, "counts_by_method": pol_counts}, d / "evaluator_only" / "policy_observations.json")
    jdump({"aligned": align, "all_match": all(a["match"] for a in align), "misaligned_example_d4B_type": misalign}, d / "evaluator_only" / "version_alignment.json")
    jdump(so, d / "shared_opening_demo.json")
    jdump(img, d / "evaluator_only" / "image_independence_demo.json")
    summ = {"elapsed_sec": round(time.time() - t0, 2), "rule": SB.RULE_VERSION, "compatibility": {k: v["status"] for k, v in compat.items()},
            "primary_indicator": {m: {k: v[k] for k in ("denominator", "numerator", "rate", "breakdown")} for m, v in ind["main"].items()},
            "separate": ind["separate_non_compatible"], "termination_guard": guard,
            "termination_status_counts": {s: sum(1 for r in term_rows if r["status"] == s) for s in sorted({r["status"] for r in term_rows})},
            "policy_counts_by_method": pol_counts, "version_alignment_all_match": all(a["match"] for a in align),
            "misaligned_example_matches": [a["match"] for a in misalign],
            "shared_opening": {"same_events_for_both": so["ok_case"]["same_events_for_both"], "failure_status": so["failure_case"]["status"],
                               "failure_applies_to": so["failure_case"]["applies_to_methods"]},
            "image_independence": {"e_on_original": img["e_on_original"]["verdict"],
                                   "if_scored_on_extracted": img["if_scored_on_extracted(使わない)"]["verdict"]}}
    jdump(summ, d / "summary.json")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


# ====================================================================== 3. 段階Bの費用（段階Aの実測から）
def a_usage():
    """段階Aの A2 の呼び出し（全68試行のうち A2 の31）から、役割・時点ごとの入出力トークンを読む。"""
    rows = []
    for d in ("d3_partial_FH", "d3_partial_RG", "d4_hard_withdraw_FH", "d4_hard_withdraw_RG"):
        for f in sorted((A_RUN / "A2" / d).glob("*/calls.jsonl")):
            for line in f.read_text(encoding="utf-8").splitlines():
                c = json.loads(line)
                u = c.get("usage") or {}
                rows.append({"dialogue": d, "role": c["role"], "event_id": c.get("event_id"), "started_at": c.get("started_at"),
                             "input": u.get("input"), "cached": u.get("cached"), "output": u.get("output"), "reasoning": u.get("reasoning"),
                             "attempt": c.get("attempt")})
    rows.sort(key=lambda r: (r["dialogue"], r["started_at"] or ""))
    # P の時点: 対話ごとに呼び出し順で 初発2 → 第1ラウンド2 → 第2ラウンド2
    for d in {r["dialogue"] for r in rows}:
        ps = [r for r in rows if r["dialogue"] == d and r["role"] == "P"]
        for k, r in enumerate(ps):
            r["phase"] = "opening" if k < 2 else f"round{(k - 2) // 2 + 1}"
    for r in rows:
        if r["role"] == "I":
            r["phase"] = "opening" if "-in-" in (r["event_id"] or "") else "round" + (r["event_id"] or "?-r?-")[3]
        if r["role"] == "G_full_history":
            r["phase"] = "round1"
    a1 = [json.loads(l) for l in (A_RUN / "A1" / "support" / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    return rows, a1


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def cost(inp, out):
    return inp * PRICE["input_per_m"] / 1e6 + out * PRICE["output_per_m"] / 1e6


def estimate_params(rows, a1):
    P = [r for r in rows if r["role"] == "P"]
    I2 = [r for r in rows if r["role"] == "I"]
    FH = [r for r in rows if r["role"] == "G_full_history"]
    p_open = [r["input"] for r in P if r["phase"] == "opening"]
    p_r1 = [r["input"] for r in P if r["phase"] == "round1"]
    p_r2 = [r["input"] for r in P if r["phase"] == "round2"]
    i_open = [r["input"] for r in I2 if r["phase"] == "opening"]
    i_r1 = [r["input"] for r in I2 if r["phase"] == "round1"]
    i_r2 = [r["input"] for r in I2 if r["phase"] == "round2"]
    acts_open = sum(1 for r in I2 if r["phase"] == "opening") / 4.0       # RG 2対話の初発の act 数 / 初発の P 呼び出し数（2対話×2）
    acts_max = 0
    for d in ("d3_partial_FH", "d3_partial_RG", "d4_hard_withdraw_FH", "d4_hard_withdraw_RG"):
        f = A_RUN / "A2" / d / "user_role_and_evaluator_only" / "calls.jsonl"
        for line in f.read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            try:
                acts_max = max(acts_max, len(json.loads(c.get("response_text") or "{}").get("acts") or []))
            except ValueError:
                pass
    acts_round = sum(1 for r in I2 if r["phase"] != "opening") / max(1, sum(1 for r in P if r["phase"] != "opening" and "RG" in r["dialogue"]))
    return {
        "source": "段階A run s2v23-A-20261207a の A2 31試行・A1 37試行（usage の実測）",
        "P_input": {"opening_mean": _mean(p_open), "opening_max": max(p_open), "round1_mean": _mean(p_r1), "round1_max": max(p_r1),
                    "round2_mean": _mean(p_r2), "round2_max": max(p_r2),
                    "growth_per_round_from_A": round((_mean(p_r2) - _mean(p_r1)), 1) if p_r2 else None},
        "P_output": {"mean": _mean([r["output"] for r in P]), "max": max(r["output"] for r in P)},
        "I_input": {"opening_mean": _mean(i_open), "round1_mean": _mean(i_r1), "round2_mean": _mean(i_r2), "max": max(r["input"] for r in I2),
                    "growth_per_round_from_A": round(_mean(i_r2) - _mean(i_r1), 1) if i_r2 else None},
        "I_output": {"mean_A2": _mean([r["output"] for r in I2]), "max_A2": max(r["output"] for r in I2),
                     "mean_A1": _mean([(c.get("usage") or {}).get("output") for c in a1]), "max_A1": max((c.get("usage") or {}).get("output") or 0 for c in a1)},
        "FH_input": {"round1_mean": _mean([r["input"] for r in FH]), "round1_max": max(r["input"] for r in FH)},
        "FH_output": {"mean": _mean([r["output"] for r in FH]), "max": max(r["output"] for r in FH)},
        "acts_per_P_call": {"opening": acts_open, "rounds": round(acts_round, 3), "max_observed": acts_max, "cap": M23.ACT_CAP},
        "rounds_observed_A": {"FH": [1, 1], "RG": [2, 1]},
        "attempts_per_call_A": round(68 / 67, 4),
        "cached_share_A": round(102752 / 155775, 3),
    }


def estimate_b(params, n_cases, reps, persons=2, rounds_typ=None, max_rounds=4, i_dev_extra_tokens=0, shared_opening=True):
    """役割・対話数・反復・初発共有・再試行に分けた試算（USD、キャッシュ割引なし＝台帳と同じ保守的な推計）。
    typical: 段階Aの平均の入力・出力、ラウンドは rounds_typ（既定 FH 1.0・RG 1.5＝Aの平均）、再試行は A の比率。
    planning: A の最大の入力にラウンドごとの増分を足し、出力は A の最大、上限ラウンドまで、全呼び出し2試行、再実行1対話。
    cap_guide: 停止枠の目安（planning の入力、出力は1呼び出しの上限1,000、2試行）。"""
    rt = rounds_typ or {"FH": 1.0, "RG": 1.5}
    p = params
    units = n_cases * reps
    gP = p["P_input"]["growth_per_round_from_A"] or 200
    gI = p["I_input"]["growth_per_round_from_A"] or 200
    gF = gP                                    # FH の入力も公開履歴の分だけ増える（A に第2ラウンドの FH が無いので P の増分を使う）
    ape = p["acts_per_P_call"]
    i_in_open = p["I_input"]["opening_mean"] + i_dev_extra_tokens
    i_in_r1 = p["I_input"]["round1_mean"] + i_dev_extra_tokens

    def scen(mode):
        if mode == "typical":
            P_o, P_out, I_out, F_out, att = p["P_input"]["opening_mean"], p["P_output"]["mean"], p["I_output"]["mean_A2"], p["FH_output"]["mean"], p["attempts_per_call_A"]
            P1, I0, I1, F1 = p["P_input"]["round1_mean"], i_in_open, i_in_r1, p["FH_input"]["round1_mean"]
            R = rt
            a_open, a_round = ape["opening"], ape["rounds"]
        else:
            a_open = a_round = ape["max_observed"] if mode == "planning" else ape["cap"]
            P_o, P_out, I_out, F_out, att = p["P_input"]["opening_max"], p["P_output"]["max"], p["I_output"]["max_A2"], p["FH_output"]["max"], 2.0
            if mode == "cap_guide":
                P_out = I_out = F_out = 1000
            P1, I0, I1, F1 = p["P_input"]["round1_max"], p["I_input"]["max"] + i_dev_extra_tokens, p["I_input"]["max"] + i_dev_extra_tokens, p["FH_input"]["round1_max"]
            R = {"FH": max_rounds, "RG": max_rounds}
        lines = []
        # 初発（P）: 共有なら ケース×反復 で1回、共有しないなら方式ごと
        n_open = units * persons * (1 if shared_opening else 2)
        lines.append({"component": "初発のP（共有）" if shared_opening else "初発のP（方式ごと）", "calls": n_open, "attempts": n_open * att,
                      "usd": n_open * att * cost(P_o, P_out)})
        # RG の I: 初発の act（RG だけ。共有の初発でも I は RG 側で動く）
        n_i_open = units * persons * a_open
        lines.append({"component": "RG: 初発の act の I", "calls": n_i_open, "attempts": n_i_open * att, "usd": n_i_open * att * cost(I0, I_out)})
        for m in ("FH", "RG"):
            rr = R[m]
            k_full = int(math.floor(rr))
            frac = rr - k_full
            p_usd = f_usd = i_usd = 0.0
            p_calls = f_calls = i_calls = 0.0
            for k in range(1, k_full + 2):
                w = 1.0 if k <= k_full else frac
                if w <= 0:
                    continue
                p_calls += w * persons
                p_usd += w * persons * cost(P1 + (k - 1) * gP, P_out)
                if m == "FH":
                    f_calls += w
                    f_usd += w * cost(F1 + (k - 1) * gF, F_out)
                else:
                    i_calls += w * persons * a_round
                    i_usd += w * persons * a_round * cost(I1 + (k - 1) * gI, I_out)
            lines.append({"component": f"{m}: 各ラウンドのP", "calls": units * p_calls, "attempts": units * p_calls * att, "usd": units * p_usd * att})
            if m == "FH":
                lines.append({"component": "FH: 生成（全履歴LLM）", "calls": units * f_calls, "attempts": units * f_calls * att, "usd": units * f_usd * att})
            else:
                lines.append({"component": "RG: 各ラウンドの act の I", "calls": units * i_calls, "attempts": units * i_calls * att, "usd": units * i_usd * att})
                lines.append({"component": "RG: 共有案生成器（コード）", "calls": 0, "attempts": 0, "usd": 0.0})
        if mode != "typical":
            # 対話の再実行1回（最も高い RG の1対話分を見込む）
            per_rg = sum(l["usd"] for l in lines if l["component"].startswith("RG")) / max(1, units)
            per_rg_att = sum(l["attempts"] for l in lines if l["component"].startswith("RG")) / max(1, units)
            lines.append({"component": "対話の再実行（全体で1対話、RG 1対話分）", "calls": per_rg_att / 2, "attempts": per_rg_att, "usd": per_rg})
        for l in lines:
            l["usd"] = round(l["usd"], 4)
            l["calls"] = round(l["calls"], 1)
            l["attempts"] = round(l["attempts"], 1)
        tot = {"usd": round(sum(l["usd"] for l in lines), 3), "attempts": round(sum(l["attempts"] for l in lines), 1)}
        return {"lines": lines, "total": tot}

    return {"n_cases": n_cases, "reps": reps, "units_case_x_rep": units, "dialogues": units * 2, "persons": persons,
            "shared_opening": shared_opening, "rounds_typical": rt, "max_rounds": max_rounds, "i_dev_extra_tokens": i_dev_extra_tokens,
            "typical": scen("typical"), "planning": scen("planning"), "cap_guide": scen("cap_guide")}


def stage_a_cost_basis(rows, a1):
    """段階Aの保存usage（A2 の呼び出し記録＋A1）から、台帳と同じ式（キャッシュ割引なし）の推計と、キャッシュ入力単価での再計算を出す。
    2026-12-08: 「実請求は推計の約半分」という説明を、この2つの計算値と「実請求額は未確認」に置き換えた（v2.4結果§6）。"""
    us = [(r.get("input"), r.get("cached"), r.get("output")) for r in rows]
    us += [((c.get("usage") or {}).get("input"), (c.get("usage") or {}).get("cached"), (c.get("usage") or {}).get("output")) for c in a1]
    us = [(i or 0, c or 0, o or 0) for i, c, o in us if i is not None]
    tin, tc, tout = sum(u[0] for u in us), sum(u[1] for u in us), sum(u[2] for u in us)
    ledger = tin * PRICE["input_per_m"] / 1e6 + tout * PRICE["output_per_m"] / 1e6
    recalc = (tin - tc) * PRICE["input_per_m"] / 1e6 + tc * PRICE["cached_input_per_m"] / 1e6 + tout * PRICE["output_per_m"] / 1e6
    return {"attempts_with_usage": len(us), "input_tokens": tin, "cached_tokens": tc, "output_tokens": tout,
            "ledger_style_usd": round(ledger, 4), "cache_priced_recalc_usd": round(recalc, 4), "actual_billing": "未確認",
            "source": "v2_3/stagea_real/s2v23-A-20261207a の A2 calls.jsonl・A1 support/calls.jsonl の usage（読み取りのみ）"}


def cmd_estimate_b(_args=None):
    t0 = time.time()
    record_env("estimate-b")
    rows, a1 = a_usage()
    params = estimate_params(rows, a1)
    pc = prompt_check()
    extra = pc["input_tokens_estimate_same_event"]["dev"] - pc["input_tokens_estimate_same_event"]["frozen"]
    grid = []
    for n, r in ((6, 2), (6, 3), (8, 2)):
        for so in (True, False):
            e = estimate_b(params, n, r, i_dev_extra_tokens=extra, shared_opening=so)
            grid.append({"n_cases": n, "reps": r, "dialogues": e["dialogues"], "shared_opening": so, "typical_usd": e["typical"]["total"]["usd"],
                         "planning_usd": e["planning"]["total"]["usd"], "planning_attempts": e["planning"]["total"]["attempts"],
                         "cap_guide_usd": e["cap_guide"]["total"]["usd"], "cap_guide_attempts": e["cap_guide"]["total"]["attempts"]})
    base = estimate_b(params, 6, 2, i_dev_extra_tokens=extra, shared_opening=True)
    cost_basis = stage_a_cost_basis(rows, a1)
    # 任意: I の修正版を有料で確かめる場合（A1 36項目＋対照表現の記録対象。I だけ、各1回）
    n_contrast = len(contrast_items())
    i_mean_in = _mean([(c.get("usage") or {}).get("input") for c in a1]) + extra
    i_max_in = max((c.get("usage") or {}).get("input") or 0 for c in a1) + extra
    i_check = {"items": 36 + n_contrast, "typical_usd": round((36 + n_contrast) * cost(i_mean_in, params["I_output"]["mean_A1"]), 4),
               "cap_guide_usd": round((36 + n_contrast) * 2 * cost(i_max_in * 1.2, 1000), 4), "attempts_cap": (36 + n_contrast) * 2,
               "note": "未承認。行うなら別承認。開発用の発話なので、結果は段階Bの成績に入れない"}
    out = {"version": "stage-b-estimate-v2.4-dev", "status": "試算（承認対象ではない。Bの例・反復・規則を固定した後に設計の写しとともに再計算）",
           "price": PRICE, "params_from_stage_A": params, "i_dev_prompt_extra_input_tokens": extra, "baseline_6cases_x2reps": base,
           "grid": grid, "optional_paid_I_fix_check": i_check,
           "stage_a_cost_basis": cost_basis,
           "assumptions": [f"キャッシュ割引を数えない（台帳と同じ保守的な推計）。段階Aの台帳推計は ${cost_basis['ledger_style_usd']}"
                           f"（{cost_basis['attempts_with_usage']}試行の保存usage）。同じ保存usageの入力{cost_basis['input_tokens']:,}トークンのうち"
                           f"キャッシュ入力{cost_basis['cached_tokens']:,}に当時のキャッシュ入力単価（${PRICE['cached_input_per_m']}/M）を当てた再計算は"
                           f"約 ${cost_basis['cache_priced_recalc_usd']:.3f}。実請求額は未確認",
                           "RG の共有案生成器はコード（API なし）。FH は1ラウンド1回",
                           "typical のラウンドは A の平均（FH 1.0・RG 1.5）。新しい例で対立が増えればラウンドは増える",
                           "planning はラウンド上限4まで全ラウンド・全呼び出し2試行・出力はAの最大・P 1呼び出しの act は A の最大（I の回数）・再実行1対話",
                           "cap_guide は出力を1呼び出しの上限1,000、P 1呼び出しの act を上限3にした停止枠の目安",
                           "初発の共有: 初発の P はケース×反復で1回（両方式で共有）。I は RG 側だけで動く",
                           "画像由来の私的根拠（O19）を採ると P の入力が変わるので、その分は含まない（採用後に測り直す）"],
           "a_usage_rows": rows, "elapsed_sec": None}
    out["elapsed_sec"] = round(time.time() - t0, 2)
    jdump(out, OUT / "estimate" / "stage_b_estimate_v2_4.json")
    print(json.dumps({"params": params, "baseline": {k: base[k]["total"] for k in ("typical", "planning", "cap_guide")}, "grid": grid,
                      "optional_paid_I_fix_check": i_check}, ensure_ascii=False, indent=1))


# ====================================================================== 計画
def cmd_plan(_args=None):
    plan = {"plan_id": "s2v24-dev-checks-v1", "saved_at": now(), "scope": "段階Bの準備（無料）。API・段階Bの実行・段階Aの再実行はしない",
            "frozen": {"stage_a_design_sha256": A_DESIGN_SHA, "rule": "consensus_pub と v2.3 のランナーは変更しない。開発版は consensus_b/ と pub24"},
            "checks": [
                {"id": "IF1", "what": "段階Aの A1 で上下限・軸を誤った項目の、原文・期待操作・生の応答・検証後・幾何の対応", "expect": "誤りは I の生の応答で生じ、境界・検証・記録は値を変えていない"},
                {"id": "IF2", "what": "I の開発版プロンプトの差分・長さ・凍結版のハッシュ", "expect": "置き換え1・追記3だけ。凍結版のハッシュは設計 v3 と一致"},
                {"id": "IF3", "what": "対照表現20件（上下限13・軸7）の入力生成・スキーマ・幾何", "expect": "入力に私的な鍵0。期待操作はすべて検証を通る。逆向きの帯は意味と逆の判定になる。端を含むかの違い・曖昧な文は研究者確認へ"},
                {"id": "IF4", "what": "段階Aの保存応答を同じ検証器に通し直す", "expect": "記録と同じ判定（検証器では意味の誤りを見つけられない）"},
                {"id": "IF5", "what": "正しい記録と逆向きの記録での生成器の案", "expect": "逆向きの記録は発話の意味に反する案を出しうる"},
                {"id": "BR1", "what": "終了の候補規則を模擬記録に当てる", "expect": "最新案の明示受容・旧案への受容・欠落・受容後の変更要求・遅れた受容・無効案を区別。私的な鍵が入ると例外"},
                {"id": "BR2", "what": "主指標の候補（分母・分子・内訳）、受容方針の観測、版の一致、初発共有、画像抽出からの独立", "expect": "各列に何が入るかを示す（模擬。成績ではない）"},
                {"id": "EB1", "what": "段階Aの実測から段階Bの費用を役割・対話数・反復・初発共有・再試行に分けて試算", "expect": "承認対象ではない"}],
            "not_covered": ["実LLMの解釈精度の変化（新しい応答が要る。有料・未承認）", "段階Bの成績", "人の確認"]}
    jdump(plan, PLAN_PATH)
    print(PLAN_PATH)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "ifix", "brules", "estimate-b", "all"])
    ap.add_argument("--out", default=None, help="出力先（既定は従来の v2_4/）。既存の成果を残したまま生成物を確かめるときに別の場所を指定する（2026-12-08 追加）")
    a = ap.parse_args()
    if a.out:
        global OUT, PLAN_PATH
        OUT = Path(a.out).resolve()
        PLAN_PATH = OUT / "protocol" / "checks_plan_v2_4.json"
    if a.cmd in ("plan", "all"):
        cmd_plan()
    if a.cmd in ("ifix", "all"):
        cmd_ifix()
    if a.cmd in ("brules", "all"):
        cmd_brules()
    if a.cmd in ("estimate-b", "all"):
        cmd_estimate_b()


if __name__ == "__main__":
    main()
