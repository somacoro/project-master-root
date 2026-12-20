"""pw-dev-v12 W8: 全履歴LLM方式 FH の無送信接続（模擬応答だけ。実 API は呼ばない）。

  w8_fh … 入力の作成と境界、出力の検証と適用、次巡への引継ぎ、無効出力・失敗、保存と再開、U10 を模擬応答で確かめる
状態は spatial_step2_pw_v12.py と同じ progress.json。出力は runs/<run>/fh/。
"""
import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v12 as V12  # noqa: E402

sys.argv = _ARGV
R, V7 = V12.R, V12.V7
FILES = (V12.__file__, __file__)
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w12 import fh12 as FH  # noqa: E402
from plaza_backend.consensus_w12 import permissions12 as PM  # noqa: E402

HISTORY = [
    {"round": "round0", "utterances": [{"person": "G4", "text": "中央に440 m²以上のまとまった芝生を設けて、芝生の縁にはベンチを置いてほしいです。"},
                                       {"person": "G3", "text": "広場全体に12席以上を確保してほしいです。"}]},
    {"round": "round1", "utterances": [{"person": "G4", "text": "ベンチ1を、西側の芝生の縁へ移してほしいです。"}, {"person": "G3", "text": "南側にもベンチを足してほしいです。"}]},
    {"round": "round2", "utterances": [{"person": "G4", "text": "この案でよいです。", "reaction": "accept"}, {"person": "G3", "text": "この案でよいです。", "reaction": "accept"}]},
]
J = json.dumps
VALID = {0: J({"status": "proposed", "ops": [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}, {"op": "add_object", "type": "bench", "slot": "K_T25"}], "reason": "芝生と南側の席"}),
         1: J({"status": "proposed", "ops": [{"op": "move_object", "id": "bench#1", "slot": "K_T2"}, {"op": "add_object", "type": "bench", "slot": "K_T24"}], "reason": "ベンチ1を西の縁へ、南に 1 台"})}
INVALID = {
    "三つの編集（型の例外なし）": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": s} for s in ("K_T24", "K_T25", "K_T26")]}),
    "既存の木の撤去": J({"status": "proposed", "ops": [{"op": "remove_object", "id": "T1"}]}),
    "置き場と違う座標": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "K_T25", "x": 30.0, "z": 3.0}]}),
    "存在しない ID": J({"status": "proposed", "ops": [{"op": "move_object", "id": "bench#9", "slot": "K_T2"}]}),
    "同じ置き場を二度": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "K_T25"}, {"op": "add_object", "type": "bench", "slot": "K_T25"}]}),
    "存在しない置き場": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "Z_99"}]}),
    "編集なしの提案（no_change）": J({"status": "no_change", "ops": [], "reason": "今のままでよい"}),
}


def _scene():
    return F7.FastEnvScene(R.env()["spec"])


def markers():
    spec = R.PERSONA_SPEC
    return [m for p in V7.PERSONS for m in [spec[p]["description"]] + [c["text"] for c in spec[p]["conditions"]]]


def responder_from(table, calls=None):
    def f(inp, a):
        if calls is not None:
            calls.append((inp["round"], a))
        v = table.get((inp["round"], a), table.get(inp["round"]))
        return v(inp, a) if callable(v) else v
    return f


def cmd_w8_fh(a):
    with V12.Unit("W8_fh", "python analysis/spatial_step2_pw_v12_fh.py w8_fh", {"scene": "R2（sakaiminami）", "permission": "P2", "responder": "模擬（実 API なし）"}, analysis_files=FILES, stage="実装済み・動作確認済み（模擬応答）") as u:
        t0 = time.time()
        sc = _scene()
        mk_ = markers()
        res = {}
        run = FH.run_fh12(sc, HISTORY, responder_from({0: VALID[0], 1: VALID[1]}), "P2", mk_)
        res["S1 有効な提案の 2 巡と受容"] = run
        inv = {}
        for name, out in INVALID.items():
            r = FH.run_fh12(sc, HISTORY[:1] + [{"round": "round1", "utterances": [{"person": "G4", "text": "この案でよいです。", "reaction": "accept"}, {"person": "G3", "text": "この案でよいです。", "reaction": "accept"}]}],
                            responder_from({0: out}), "P2", mk_)
            inv[name] = {"applied": r["log"][0].get("applied"), "failure": r["log"][0].get("failure"), "detail": r["log"][0].get("detail"), "proposal": r["proposals"][0] if r["proposals"] else None, "terminated": r["terminated"]}
        retry = FH.run_fh12(sc, HISTORY[:1], responder_from({(0, 0): "{not json", (0, 1): VALID[0]}), "P2", mk_)
        fail2 = FH.run_fh12(sc, HISTORY[:2], responder_from({(0, 0): "{not json", (0, 1): "[]"}), "P2", mk_)
        none2 = FH.run_fh12(sc, HISTORY[:2], responder_from({(0, 0): None, (0, 1): None}), "P2", mk_)
        res["S2 無効な出力"] = inv
        res["S2 形式の誤り → 再試行で成功"] = {"attempts": [x["error"] for x in retry["log"][0]["attempts"]], "applied": retry["log"][0].get("applied")}
        res["S2 形式の誤りが 2 回 → 技術失敗"] = {"terminated": fail2["terminated"], "attempts": [x["error"] for x in fail2["log"][0]["attempts"]]}
        res["S2 出力なし 2 回 → 技術失敗"] = {"terminated": none2["terminated"]}
        # 保存と再開: 1 巡目までの保存した出力を再生し、応答関数を呼ばない
        calls = []

        def must_not_call(inp, a_):
            calls.append((inp["round"], a_))
            return VALID.get(inp["round"])
        resumed = FH.run_fh12(sc, HISTORY, must_not_call, "P2", mk_, saved_log=run["log"][:1])
        res["S3 保存と再開"] = {"calls_after_resume": calls, "same_proposals": [p["physical_key"] for p in resumed["proposals"]] == [p["physical_key"] for p in run["proposals"]],
                              "same_final_state": SW.State.from_json(resumed["final_state"]).key() == SW.State.from_json(run["final_state"]).key(), "terminated": resumed["terminated"]}
        # 同じ編集権限: 初期配置で FH が出せる編集の集合と、提案方式の候補生成（旧版の CG.generate・permissions12）の集合
        st0 = sc.initial_state()
        cg = CG.generate(sc, st0, "P001_", 2, None, "P000")[0]
        e12g = PM.enumerate12(sc, st0, "P2", "P001_", "P000")[0]
        perm_same = {c["identity_key"] if "identity_key" in c else c["physical_key"] for c in e12g} == {c["physical_key"] for c in cg}
        # 入力の例（1 巡目）と境界
        inp_ex = FH.public_input(sc.spec, st0, [], [], "P2", 0, "P000")
        bound = [x["boundary"] for x in run["log"] if "boundary" in x]
        crit = {"S1: 有効な提案が適用され、次の巡の基準になり、全員の受容で終わる": run["terminated"] and run["terminated"]["reason"] == "all_explicit_accept" and all(x.get("applied") for x in run["log"] if "applied" in x) and len(run["proposals"]) == 2,
                "S2: 権限外・置き場外の座標・存在しない ID・同じ置き場の二重・存在しない置き場は無効（配置なしの提示）": all(not inv[k]["applied"] and inv[k]["proposal"] and not inv[k]["proposal"]["has_layout"] for k in INVALID if k != "編集なしの提案（no_change）"),
                "S2: no_change は編集なしで適用される": inv["編集なしの提案（no_change）"]["applied"] is True,
                "S2: 形式の誤りは同じ巡の中で再試行し、2 回とも誤りなら技術失敗で終える": res["S2 形式の誤り → 再試行で成功"]["applied"] is True and (fail2["terminated"] or {}).get("reason") == "technical_failure" and (none2["terminated"] or {}).get("reason") == "technical_failure",
                "S3: 保存した出力を再生する巡では応答関数を呼ばず、案列・最終配置が一致する": res["S3 保存と再開"]["same_proposals"] and res["S3 保存と再開"]["same_final_state"] and all(c[0] >= 1 for c in calls),
                "U10: FH の入力に決められた鍵以外・禁止の鍵・私的条件の文字列がない": all(b["ok"] for b in bound) and FH.check_input(inp_ex, mk_)["ok"],
                "同じ編集権限: 初期配置で、permissions12 の 2 編集の集合が旧版の候補生成の集合と一致する": perm_same}
        out = V12.head("W8", "artificial", files=FILES, version=FH.FH12_VERSION, contract=FH.CONTRACT, input_keys=FH.INPUT_KEYS, input_example_keys={k: (list(v.keys()) if isinstance(v, dict) else type(v).__name__) for k, v in inp_ex.items()},
                       stage_b_fh={"output": "全配置（固定した 3 台）を自由座標で返す（consensus_pub.roles.validate_g_llm_output）", "add_remove": "できない（ID の集合が初期と同じ）", "retry": "1 巡 2 回（形式の誤り）、配置の無効は再試行しない"},
                       v12_fh={"output": "共通の編集操作（置き場 ID・形の名前・物体 ID）", "add_remove": "permission の範囲でできる", "retry": "同じ"}, results=res,
                       permission_same_as_generator={"P000": perm_same, "n_generator": len(cg), "n_permissions12": len(e12g)}, criteria=crit, all_criteria_met=all(crit.values()),
                       comparability_limits=["FH は置き場の一覧と編集の上限を入力で受け取るが、候補を全て列挙して比べることはしない（提案方式の探索した集合と、FH が考える集合は同じではない）",
                                             "型を限った 3 編集は提案方式の記録（名指しの対象）に依るので、FH には許していない（比べる時は両方とも P2 に揃えるか、型を公開の規則として両方に渡す）",
                                             "FH は発話の解釈を記録しないので、本人役の明示の反応の欄（reaction）だけを受容に使う（段階B と同じ）",
                                             "模擬応答の提案は開発担当が書いたもので、FH の性能ではない"],
                       sec=round(time.time() - t0, 1), responder="模擬（実 API・実LLM なし）")
        p = V12.out_path("fh", "w8_fh.json")
        V12.jdump(p, out)
        u.outputs = [f"runs/{V12.RUN_ID}/fh/w8_fh.json"]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    print(json.dumps({k: (v["applied"], v["failure"], v["detail"]) for k, v in inv.items()}, ensure_ascii=False)[:1200])
    print(len(cg), len(e12g), perm_same)


COMMANDS = {"w8_fh": cmd_w8_fh}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
