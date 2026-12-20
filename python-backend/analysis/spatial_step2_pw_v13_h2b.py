"""pw-dev-v13（後半）: FH・偽通信・統制比較・独立評価・診断・見積もり・図・U10・終了時の照合（新規の研究 API は使わない。送信 0 回）。

  h5_fh        … H2-5: FH の終了判定と共通の編集条件（v12 の無効 6 件の回帰を含む。模擬応答）
  h6_fake      … H2-6: 全役割の偽通信（境界違反で応答関数の前に停止）・保存と再開・一時台帳
  h7_compare   … H2-7: 開発用の人工複数巡で、同一公開履歴の CS0・CS1 × A・B・E、FH（模擬）対 B、独立評価
  h8_diag      … H2-8: 希望の区分、未達数が先に比べられることの影響、L 字型の経路（数値の対照）、2 班 × 3 班の屋根と交流の場
  h10_estimate … H2-10: 入力の量・計算時間・費用の見積もり（台帳の既存の実績から。外部に照会しない）
  figures      … 同じ視点・縮尺の配置図
  u10・manifest… 情報境界の検査、終了時の照合
"""
import argparse
import ast
import copy
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v13_h2 as H  # noqa: E402

sys.argv = _ARGV
V = H.V
R, R13, G13, P13, M13, F13, SW, CA, B = V.R, V.R13, V.G13, V.P13, V.M13, V.F13, V.SW, V.CA, V.B
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w12 import fh12 as FH12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import evaluate13 as EV13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402

FILES = (V.__file__, H.__file__, __file__)
IMPL = H.IMPL
W, CMP, lab, NONE, ACC, mk = H.W, H.CMP, H.lab, H.NONE, H.ACC, H.mk
J = json.dumps


def u2(name, impl=(), implemented=None):
    return H.Unit2(name, files=FILES, impl_files=[IMPL + f for f in impl], implemented=implemented)


# ==================================================================================== H2-5: FH
FH_HISTORY = [{"round": "round0", "utterances": [{"person": "X", "text": "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。"}, {"person": "Y", "text": "座れる場所を増やしてほしいです。"}]},
              {"round": "round1", "utterances": [{"person": "X", "text": "この案でよいです。", "reaction": "accept"}, {"person": "Y", "text": "この案でよいです。", "reaction": "accept"}]},
              {"round": "round2", "utterances": [{"person": "X", "text": "この案でよいです。", "reaction": "accept"}, {"person": "Y", "text": "この案でよいです。", "reaction": "accept"}]},
              {"round": "round3", "utterances": [{"person": "X", "text": "この案でよいです。", "reaction": "accept"}, {"person": "Y", "text": "この案でよいです。", "reaction": "accept"}]}]
VALID0 = J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "VG_g3_1_185"}, {"op": "add_object", "type": "roof", "slot": "RF_VG_g3_1_185"}], "reason": "屋根の下の席"})
VALID1 = J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "VG_g1_2_190"}], "reason": "席を足す"})
INVALID13 = {"三つの編集（型の例外なし）": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": s} for s in ("K_T24", "K_T25", "K_T26")]}),
             "既存の木の撤去": J({"status": "proposed", "ops": [{"op": "remove_object", "id": "T1"}]}),
             "置き場と違う座標": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "K_T25", "x": 30.0, "z": 3.0}]}),
             "存在しない ID": J({"status": "proposed", "ops": [{"op": "move_object", "id": "bench#9", "slot": "K_T2"}]}),
             "同じ置き場を二度": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "K_T25"}, {"op": "add_object", "type": "bench", "slot": "K_T25"}]}),
             "存在しない置き場": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "Z_99"}]})}


def resp(table):
    calls = []

    def f(inp, a):
        calls.append((inp["round"], a))
        v = table.get((inp["round"], a), table.get(inp["round"]))
        return v
    f.calls = calls
    return f


def hist(*rounds):
    return [copy.deepcopy(r) for r in rounds]


def U(p, text, reaction=None, to=None):
    d = {"person": p, "text": text}
    if reaction:
        d["reaction"] = reaction
    if to:
        d["reaction_to"] = to
    return d


def cmd_h5_fh(a):
    with u2("H2-5_fh", ("fh13.py", "fhops13.py"), "fh13（共通の検証・入力の幾何の説明・最新有効案への全員の明示受容だけの終了判定・入力検査で応答関数の前に停止・入力ハッシュつきの再生）") as u:
        t0 = time.time()
        spec, _, _ = H.env_cfg(["X", "Y"], "E13_base", 10)
        sc = G13.Scene13(spec)
        res, crit = {}, {}
        # 回帰: v12 の fh12 は同じ形の無効 6 件で誤終了する（v12 の R2・P2 の場面）
        sys.argv = [sys.argv[0]]
        import spatial_step2_pw_v12_fh as V12FH  # noqa: E402
        sc12 = V12FH._scene()
        old = {}
        for name, out in V12FH.INVALID.items():
            if "no_change" in name:
                continue
            r = FH12.run_fh12(sc12, V12FH.HISTORY[:1] + [{"round": "round1", "utterances": [{"person": "G4", "text": "この案でよいです。", "reaction": "accept"}, {"person": "G3", "text": "この案でよいです。", "reaction": "accept"}]}],
                              V12FH.responder_from({0: out}), "P2", ())
            old[name] = (r["terminated"] or {}).get("reason")
        res["v12_fh12_invalid"] = old
        new = {}
        for name, out in INVALID13.items():
            r = FH13.run_fh13(sc, hist(FH_HISTORY[0], FH_HISTORY[1]), resp({0: out, 1: J({"status": "no_change", "ops": []})}), ["X", "Y"])
            new[name] = {"terminated": (r["terminated"] or {}).get("reason"), "P001": {k: r["proposals"][0].get(k) for k in ("kind", "valid", "failure", "detail")}, "round1_check": r["log"][1]["termination_check"]["why"] if len(r["log"]) > 1 else None}
        res["v13_invalid"] = new
        crit["回帰: v12 の fh12 は無効 6 件とも受容で終了する（保存値と同じ誤終了）"] = sum(1 for v in old.values() if v == "all_explicit_accept") == 6
        crit["v13: 同じ無効 6 件は配置のない案として提示し、直後の受容では終了しない"] = all(v["terminated"] is None and v["P001"]["valid"] is False for v in new.values())
        # 有効な現状維持
        r = FH13.run_fh13(sc, hist(FH_HISTORY[0], FH_HISTORY[1]), resp({0: J({"status": "no_change", "ops": [], "reason": "今のままでよい"})}), ["X", "Y"])
        res["no_change_accept"] = {"terminated": r["terminated"], "P001": r["proposals"][0]["kind"]}
        crit["有効な現状維持（no_change）への全員の受容で終了"] = (r["terminated"] or {}).get("reason") == "all_explicit_accept" and r["terminated"]["proposal_id"] == "P001"
        # 有効な提案への受容（基本）
        r = FH13.run_fh13(sc, hist(FH_HISTORY[0], FH_HISTORY[1]), resp({0: VALID0}), ["X", "Y"])
        res["valid_accept"] = {"terminated": r["terminated"], "ops": r["proposals"][0].get("ops")}
        crit["有効な提案（屋根と席）への全員の受容で終了"] = (r["terminated"] or {}).get("proposal_id") == "P001"
        # 旧案への受容・条件付き・保留・受容と変更要求の併存
        H2 = [FH_HISTORY[0], {"round": "round1", "utterances": [U("X", "もう少し席を足してほしいです。"), U("Y", "席を足してほしいです。")]}]
        cases = {"旧案への受容": [U("X", "前の案でよいです。", "accept", "P001"), U("Y", "前の案でよいです。", "accept", "P001")],
                 "条件付き受容": [U("X", "この案でよいです。", "accept"), U("Y", "南にもう 1 台あればよいです。", "conditional_accept")],
                 "保留": [U("X", "この案でよいです。", "accept"), U("Y", "少し考えさせてください。", "hold")],
                 "受容と変更要求の併存": [U("X", "この案でよいです。", "accept"), U("Y", "よいですが、ベンチの向きを変えてほしいです。", "accept_with_change")]}
        sub = {}
        for name, utts in cases.items():
            r = FH13.run_fh13(sc, hist(*H2, {"round": "round2", "utterances": utts}), resp({0: VALID0, 1: VALID1, 2: J({"status": "no_change", "ops": []})}), ["X", "Y"], max_proposals=3)
            sub[name] = {"terminated": (r["terminated"] or {}).get("reason"), "why": next((x["termination_check"]["why"] for x in r["log"] if x.get("round") == "round2" and "termination_check" in x), None)}
        res["reaction_cases"] = sub
        crit["旧案への受容・条件付き受容・保留・受容と変更要求の併存では終了しない"] = all(v["terminated"] is None for v in sub.values())
        # 無効提案の直後と、その後の有効案
        r = FH13.run_fh13(sc, hist(FH_HISTORY[0], {"round": "round1", "utterances": [U("X", "席をもっと。"), U("Y", "席をもっと。")]}, FH_HISTORY[2], FH_HISTORY[3]),
                          resp({0: VALID0, 1: INVALID13["存在しない置き場"], 2: VALID1}), ["X", "Y"])
        res["after_invalid"] = {"terminated": r["terminated"], "kinds": [p["kind"] for p in r["proposals"]], "latest_valid": r["latest_valid"]}
        crit["無効提案の直後の受容では終了せず、次の有効案への受容で終了（P003）"] = (r["terminated"] or {}).get("proposal_id") == "P003" and [p["kind"] for p in r["proposals"]] == ["proposed", "invalid", "proposed"]
        # no_agreement・技術失敗
        r = FH13.run_fh13(sc, hist(FH_HISTORY[0], FH_HISTORY[1], FH_HISTORY[2]), resp({0: J({"status": "no_agreement", "ops": [], "reason": "両立が難しい"}), 1: VALID0}), ["X", "Y"])
        res["no_agreement"] = {"terminated": r["terminated"], "kinds": [p["kind"] for p in r["proposals"]]}
        crit["配置のない出力（no_agreement）の直後の受容では終了しない"] = [p["kind"] for p in r["proposals"]][:1] == ["no_agreement"] and (r["terminated"] or {}).get("proposal_id") == "P002"
        r = FH13.run_fh13(sc, hist(FH_HISTORY[0]), resp({(0, 0): "{bad", (0, 1): "not json"}), ["X", "Y"])
        res["technical_failure"] = r["terminated"]
        crit["形式の誤りが 2 回で技術失敗（提案なし）"] = (r["terminated"] or {}).get("reason") == "technical_failure"
        # 入力の境界違反: 応答関数の前で停止
        f = resp({0: VALID0})
        r = FH13.run_fh13(sc, hist(FH_HISTORY[0]), f, ["X", "Y"], extra_input={"expected_weights": {"X": {"lawn_area": 0.6}}})
        res["boundary_stop"] = {"terminated": r["terminated"], "responder_calls": r["responder_calls"], "calls": f.calls}
        crit["推定重みを入力に混ぜると、応答関数を呼ぶ前に停止（boundary_stop、呼び出し 0）"] = (r["terminated"] or {}).get("reason") == "boundary_stop" and not f.calls
        # 保存と再生（入力ハッシュの一致）
        base = FH13.run_fh13(sc, hist(FH_HISTORY[0], FH_HISTORY[1]), resp({0: VALID0}), ["X", "Y"])
        f2 = resp({0: VALID0})
        rep = FH13.run_fh13(sc, hist(FH_HISTORY[0], FH_HISTORY[1]), f2, ["X", "Y"], saved_log=base["log"])
        h_changed = hist(FH_HISTORY[0], FH_HISTORY[1])
        h_changed[0]["utterances"][0]["text"] += "（言い換え）"
        f3 = resp({0: VALID0})
        rep2 = FH13.run_fh13(sc, h_changed, f3, ["X", "Y"], saved_log=base["log"])
        res["replay"] = {"same_input_calls": len(f2.calls), "changed_input_calls": len(f3.calls), "same_final": rep["final_state"] == base["final_state"], "rejected_flag": rep2["log"][0].get("replay_rejected_input_mismatch")}
        crit["保存した出力の再生は入力ハッシュが一致する時だけ（一致: 呼び出し 0・同じ配置、不一致: 再生せず呼ぶ）"] = len(f2.calls) == 0 and res["replay"]["same_final"] and len(f3.calls) >= 1 and res["replay"]["rejected_flag"] is True
        # FH の入力に共通の公開情報が入っているか
        inp = FH13.public_input(sc, sc.initial_state(), [], [], 0, "P000", None)
        ops = inp["operations"]
        res["input_check"] = {"keys": sorted(inp), "types": {t: {k: v for k, v in d.items() if k in ("status", "add", "dims_m", "shape", "movable_ids", "max_total", "max_added")} for t, d in ops["types"].items()},
                              "n_slots": len(inp["slots"]), "stage_slots_with_yaw": sum(1 for s in inp["slots"] if s["for_type"] == "stage" and "yaw_deg" in s), "regions_with_variants": [r["id"] for r in inp["regions"] if r["variants"]],
                              "geometry_details": ops["geometry_details"], "boundary": FH13.check_input(inp)}
        crit["FH の入力に、種類ごとの寸法・権限・移動できる個体（保存木は空）・置き場の座標と向き・芝生と舗装の形・屋根の支柱と被覆・ステージの向きと正面の規則が入る"] = (
            ops["types"]["tree"]["movable_ids"] == [] and res["input_check"]["stage_slots_with_yaw"] == 14 and set(res["input_check"]["regions_with_variants"]) >= {"R_lawn_c", "R_pave"}
            and "posts" in ops["geometry_details"]["roof"] and "front" in ops["geometry_details"]["stage"] and res["input_check"]["boundary"]["ok"])
        out = head("H2-5", res, crit, t0, note="模擬応答（開発担当が書いたもの）で、FH の性能ではない。編集の検証は候補生成と同じ関数（前半の H1-B で、候補生成の全候補と公開操作仕様からの組の一致を確認済み）")
        u.save("h2/fh/h5_fh.json", out)
        u.criteria = crit
        u.findings = ["v12 の無効 6 件の誤終了は v13 で起きない（最新有効案への全員の明示受容だけで終了）", "有効な現状維持への受容は終了する", "入力の境界違反は応答関数の前に止まる（固定の成功値は使わない）"]
        u.unverified = ["実LLM の FH が反応の欄を正しく出すか", "自然対話での本人役の反応の書き方（reaction_to の省略時は直前の提示案）"]
        u.handoff = ["自然対話では、本人役の反応の欄を FH・提案方式の両方で同じ規則で読む（提案方式は I′ の反応抽出も持つので、終了判定の照合を本比較で記録する）"]
    V.show(crit)


def head(unit, res, crit, t0, **kw):
    return H.head2(unit, "artificial", FILES, results=res, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1), **kw)


# ==================================================================================== H2-6: 偽通信・保存と再開
PRIV = {"X": ["X の私的資料: 中央の芝生は 500 m² 以上を望む（評価側の条件）", "private_image:X"], "Y": ["Y の私的資料: 席は 12 席以上を望む（評価側の条件）", "private_image:Y"]}


def cmd_h6_fake(a):
    with u2("H2-6_u10_fakecomm", ("roles13.py", "fh13.py"), "roles13（役割ごとの入力・境界の検査・偽通信・一時台帳・再利用の鍵・重複の適用の防止）") as u:
        t0 = time.time()
        spec, _, cfg = H.env_cfg(["X", "Y"], "E13_base", 10)
        sc = G13.Scene13(spec)
        st0 = sc.initial_state()
        led_path = V.RUN13 / "h2/fakecomm/temp_ledger.jsonl"
        n = 0
        while led_path.exists():
            n += 1
            led_path = V.RUN13 / f"h2/fakecomm/temp_ledger.rerun{n}.jsonl"
        real = V.ROOT / "python-backend/data/api_ledger.jsonl"
        real_sha0 = V.file_sha(real)
        led = RL13.TempLedger(led_path)
        T = RL13.FakeTransport(led, PRIV)
        from plaza_backend.consensus_w4 import roles as R4
        pub_scene = R4.public_scene_for_persona(spec)
        publ = {"scene": pub_scene, "history": [{"speaker": "X", "text": "中央に広い芝生がほしいです。"}], "layout_now": FH13._layout(st0)}
        meta = lambda role, person=None, rnd=0, call=1, **kw: dict({"impl": V._dir_sha(HERE.parent / "plaza_backend" / "consensus_w13"), "condition": "dev-fake", "env_key": R13.env_key13(spec), "permission": "E13_base",  # noqa: E731
                                                                     "role": role, "dialogue": "D-fake", "method": "B", "history_sha": RL13.sha(publ["history"]), "base_layout_key": CA.physical_key(st0), "round": rnd, "person": person, "call_no": call}, **kw)
        echo = lambda body, a_: {"ok": True, "attempt": a_}  # noqa: E731
        controls, crit = {}, {}

        def trial(name, role, body, person=None, m=None):
            called = []

            def r_(b, a_):
                called.append(a_)
                return echo(b, a_)
            try:
                out = T.send(role, body, r_, m or meta(role, person), self_person=person)
                controls[name] = {"status": out["status"], "responder_called": bool(called)}
            except RL13.BoundaryStop as e:
                controls[name] = {"status": "stopped_before_call", "responder_called": bool(called), "why": str(e)[:300]}
        trial("P 正常（本人の私的資料＋公開情報）", "P", RL13.persona_input("X", {"text": PRIV["X"][0], "image_ref": PRIV["X"][1]}, publ), "X")
        trial("P 他者の私的資料を混ぜる", "P", RL13.persona_input("X", {"text": PRIV["X"][0]}, dict(publ, note=PRIV["Y"][0])), "X", meta("P", "X", call=2))
        trial("P 方式名・重み方式を混ぜる", "P", RL13.persona_input("X", {"text": PRIV["X"][0]}, dict(publ, method_note="この対話はベイズ更新の方式で、推定重みを使う")), "X", meta("P", "X", call=3))
        from plaza_backend.consensus_w5 import iprime3 as I3
        trial("I′ 正常", "I", RL13.iprime_input("中央に広い芝生がほしいです。", "X", "P000", {"items": list(I3.ITEMS)}))
        trial("I′ 私的条件の識別値を混ぜる", "I", RL13.iprime_input("中央に広い芝生がほしいです。" + PRIV["Y"][0], "X", "P000", {"items": list(I3.ITEMS)}), None, meta("I", call=2))
        fin = FH13.public_input(sc, st0, [], [], 0, "P000", None)
        trial("FH 正常", "FH", fin)
        trial("FH 推定重みを混ぜる", "FH", dict(fin, expected_weights={"X": {"lawn_area": 0.6}}), None, meta("FH", call=2))
        trial("FH 候補の順位を混ぜる", "FH", dict(fin, history=[{"speaker": "sys", "text": "top_candidates: P001_00012"}]), None, meta("FH", call=3))
        trial("G 正常", "G", RL13.generator_input(spec, st0.to_json(), []))
        trial("G 私的条件を混ぜる", "G", dict(RL13.generator_input(spec, st0.to_json(), []), private_conditions=[PRIV["X"][0]]), None, meta("G", call=2))
        normal = [k for k in controls if "正常" in k]
        bad = [k for k in controls if "正常" not in k]
        crit["公開情報だけの正常な対照 4 役割は通る"] = all(controls[k]["status"] == "ok" for k in normal)
        crit["禁止情報・識別値を混ぜた対照 6 件は応答関数の前で停止し、一時台帳に stopped_before_call を残す"] = all(controls[k]["status"] == "stopped_before_call" and not controls[k]["responder_called"] for k in bad) and sum(1 for r in led.rows if r["status"] == "stopped_before_call") == len(bad)
        # 保存と再開: 3 巡の対話（P×2・I′×2・FH×1 を巡ごと）。1 巡の後で中断 → 再開で既存の応答を再生し、応答関数を二重に呼ばない
        calls = []

        def mock(b, a_):
            calls.append((b["role"], a_))
            return {"role": b["role"], "n": len(calls)}

        def dialogue(rounds, led2, stop_after=None, base_key=None, missing_once=False):
            T2 = RL13.FakeTransport(led2, PRIV)
            seen = []
            miss = {"left": 1 if missing_once else 0}

            def mock2(b, a_):
                if miss["left"] and b["role"] == "I":
                    miss["left"] -= 1
                    return None
                return mock(b, a_)
            for k in range(rounds):
                for p in ("X", "Y"):
                    seen.append(T2.send("P", RL13.persona_input(p, {"text": PRIV[p][0]}, publ), mock2, meta("P", p, rnd=k, base_layout_key=base_key or CA.physical_key(st0)), self_person=p)["status"])
                    seen.append(T2.send("I", RL13.iprime_input(f"{p} の発話 {k}", p, "P000", {"items": list(I3.ITEMS)}), mock2, meta("I", p, rnd=k, base_layout_key=base_key or CA.physical_key(st0)))["status"])
                seen.append(T2.send("FH", FH13.public_input(sc, st0, [], [], k, "P000", None), mock2, meta("FH", None, rnd=k, base_layout_key=base_key or CA.physical_key(st0)))["status"])
                if stop_after is not None and k + 1 == stop_after:
                    return seen, "interrupted"
            return seen, "done"
        rp = led_path.with_name(led_path.stem + "_resume.jsonl")
        l1 = RL13.TempLedger(rp)
        s1, st1 = dialogue(3, l1, stop_after=1)
        n_calls_1 = len(calls)
        l2 = RL13.TempLedger(rp)
        s2, st2 = dialogue(3, l2)
        n_calls_2 = len(calls) - n_calls_1
        l3 = RL13.TempLedger(rp)
        s3, _ = dialogue(1, l3, base_key="different_base_layout")
        rp2 = led_path.with_name(led_path.stem + "_retry.jsonl")
        l4 = RL13.TempLedger(rp2)
        s4, _ = dialogue(1, l4, missing_once=True)
        res = {"controls": controls, "resume": {"first_run": {"statuses": s1, "state": st1, "responder_calls": n_calls_1}, "resumed": {"statuses": s2, "responder_calls": n_calls_2},
                                                "changed_base_layout": s3, "rows_reuse_rejected": sum(1 for r in l3.rows if r["status"] == "reuse_rejected"), "retry_after_missing": s4,
                                                "missing_rows": sum(1 for r in l4.rows if r["status"] == "no_output")}}
        crit["中断の後の再開: 完了した 5 呼び出しは再生され、残りの 10 呼び出しだけ応答関数を呼ぶ"] = s2.count("replayed") == 5 and n_calls_2 == 10 and n_calls_1 == 5
        crit["基準配置が違う再開では保存応答を再利用しない（reuse_rejected を記録して呼び直す）"] = res["resume"]["rows_reuse_rejected"] == 5 and all(x == "ok" for x in s3)
        crit["欠測（応答なし）の後は同じ呼び出しの 2 回目で取得し、台帳に no_output を残す"] = res["resume"]["missing_rows"] == 1 and all(x == "ok" for x in s4)
        T5 = RL13.FakeTransport(RL13.TempLedger(led_path.with_name(led_path.stem + "_apply.jsonl")), PRIV)
        res["apply_once"] = [T5.apply_once("P001", "abc"), T5.apply_once("P001", "abc"), T5.apply_once("P002", "abc")]
        crit["同じ応答の重複の適用を防ぐ"] = res["apply_once"] == [True, False, True]
        # 評価側の分離: 支援側のモジュールは evaluate13 を読み込まない
        pk = HERE.parent / "plaza_backend" / "consensus_w13"
        imports = {}
        for f in sorted(pk.glob("*.py")):
            if f.name == "evaluate13.py":
                continue
            t = ast.parse(f.read_text(encoding="utf-8"))
            imports[f.name] = sorted({(getattr(n, "module", None) or "") + ":" + ",".join(x.name for x in n.names) for n in ast.walk(t) if isinstance(n, (ast.Import, ast.ImportFrom))})
        res["support_modules_importing_evaluate13"] = [k for k, v in imports.items() if any("evaluate13" in x for x in v)]
        crit["支援側のモジュールは評価側の evaluate13 を読み込まない（評価結果を選択へ戻す経路がない）"] = not res["support_modules_importing_evaluate13"]
        res["real_ledger_unchanged"] = V.file_sha(real) == real_sha0
        crit["既存の実 API 台帳は変わらない"] = res["real_ledger_unchanged"]
        out = head("H2-6", res, crit, t0, temp_ledgers=[str(p.relative_to(V.RUN13)) for p in sorted((V.RUN13 / "h2/fakecomm").glob("*.jsonl"))],
                   note="偽の応答関数だけ。本人役の画像は参照トークンで模した（実際の画像は添付していない）。v12 の w9_fh_ok（固定の真）は使わず、fh13.check_input・roles13.check の実際の結果を使う")
        u.save("h2/fakecomm/h6_fakecomm.json", out)
        u.criteria = crit
        u.findings = ["境界違反の対照 6 件は全て応答関数の前で停止、正常 4 件は通過", "再開・再利用の鍵・欠測と再試行・重複の適用を一時台帳で確認", "実 API の台帳は不変"]
        u.unverified = ["実送信の本文（画像つき）での検査", "実LLM の応答の欠測・遅延の実際の頻度"]
        u.handoff = ["本比較のランナーは roles13.FakeTransport と同じ順序（検査 → 台帳 → 呼び出し → 台帳）で実送信の層を差し替える。実送信の前に偽通信で全役割を通す"]
    V.show(crit)


# ==================================================================================== H2-7: 統制比較と独立評価
DEV_SCRIPT = [
    ("round0", "X", "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("covered_seats", "屋根の下で座れる場所もほしい")]),
    ("round0", "Y", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。", [W("seats", "座れる場所を増やしてほしい"), W("planted_trees", "西側に新しく木を植えたい", lab("西"))]),
    ("round1", "X", "今後も屋根の下の席より芝生を優先してほしいです。", [CMP("lawn_area", "covered_seats", "今後も屋根の下の席より芝生を優先してほしい")]),
    ("round1", "Y", "木より席を優先してほしいです。", [CMP("seats", "planted_trees", "木より席を優先してほしい", "unknown")]),
    ("round2", "X", "この案でよいです。", ACC),
    ("round2", "Y", "今回は南側にベンチを足してほしいです。", [W("seats", "今回は南側にベンチを足してほしい", lab("南"), t="op_request", pers="this_turn")]),
    ("round3", "X", "この案でよいです。", ACC), ("round3", "Y", "この案でよいです。", ACC)]
EVAL_CONDITIONS = [{"id": "X-c1", "person": "X", "item": "lawn_area", "scope": "中央", "op": ">=", "threshold": 400.0, "kind": "level", "focus": True},
                   {"id": "X-c2", "person": "X", "item": "covered_seats", "scope": None, "op": ">=", "threshold": 3.0, "kind": "level", "focus": False},
                   {"id": "Y-c1", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 9.0, "kind": "level", "focus": True},
                   {"id": "Y-c2", "person": "Y", "item": "planted_trees", "scope": "西", "op": ">=", "threshold": 1.0, "kind": "level", "focus": False}]


def _rowcap(store):
    def hook(mode, r, cands, base_cand, ev, ctx):
        by = {c["cand_id"]: c for c in cands}
        sig = lambda c: tuple(sorted((o["op"], str(o.get("type") if o["op"] == "add_object" else o.get("id")), str(o.get("slot")), str(o.get("variant"))) for o in c["ops"]))  # noqa: E731
        store.setdefault(ctx["round"], {})[mode] = {"rows": {sig(by[x["cand_id"]]): (x["unmet_total"], x["total"], tuple(round(x["per_person"][p]["U"], 9) for p in sorted(x["per_person"])), x["rank"]) for x in r["rows"]},
                                                     "chosen": sig(by[r["chosen"]]), "n": len(r["rows"])}
        return None
    return hook


def _h7_task(args):
    name, kind = args
    t0 = time.time()
    if kind == "history":
        rec, log, spec, env = H.run_dialogue(DEV_SCRIPT, ["X", "Y"], max_proposals=4, modes=("A", "B", "E"))
        return name, {"rec_rounds": [H.brief_round(rr) for rr in rec["rounds"]], "proposals": rec.get("proposals"), "terminated": rec["terminated"], "weights_status": rec.get("weights_status"),
                      "records_export": rec.get("records_export"), "cand_log": {k: {kk: v.get(kk) for kk in ("n_valid", "elapsed_sec", "set_hash", "n_single_ops")} for k, v in log.items()}, "sec": round(time.time() - t0, 1)}
    hist_ = json.loads((V.RUN13 / "h2/compare/_history_proposals.json").read_text(encoding="utf-8"))
    cap = {}
    cs_extra = None
    sel_rounds = None
    rules13 = None
    if kind.startswith("CS1"):
        sys.argv = [sys.argv[0]]
        import spatial_step2_pw_v13_objects as OBJ
        cs_extra = OBJ._cs1_extra()
        sel_rounds = {0, 1}
    if kind == "CS0_noexist":
        rules13 = {"existence_level": False}
    modes = ("B",) if kind == "CS0_noexist" else ("A", "B", "E")
    rec, log, spec, env = H.run_dialogue(DEV_SCRIPT, ["X", "Y"], max_proposals=4, modes=modes, proposals=hist_, cs_extra=cs_extra, select_rounds=sel_rounds, row_hook=_rowcap(cap), rules13=rules13)
    return name, {"rec_rounds": [H.brief_round(rr) for rr in rec["rounds"]], "cap": {k: {m: {"chosen": list(v["chosen"]), "n": v["n"], "rows": {json.dumps(list(s)): list(x) for s, x in v["rows"].items()}} for m, v in d.items()} for k, d in cap.items()},
                  "cand_log": {k: {kk: v.get(kk) for kk in ("n_valid", "elapsed_sec", "set_hash", "n_single_ops")} for k, v in log.items()}, "sec": round(time.time() - t0, 1)}


def fh_mock_responder(scene):
    """公開の入力だけを読む模擬の FH（開発担当の規則。FH の性能ではない）: 直近の発話の語から種類を選び、範囲の空いた置き場に足す。2 編集まで。"""
    words = [("屋根", "roof"), ("木", "tree"), ("座", "bench"), ("ベンチ", "bench"), ("席", "bench")]

    def f(inp, a):
        last = [h for h in inp["history"] if h["round"] == max(x["round"] for x in inp["history"])]
        want = []
        for h in last:
            for w, t in words:
                if w in h["text"] and t not in want:
                    want.append(t)
        ops = []
        free = {t: d.get("free_slots") or [] for t, d in inp["operations"]["types"].items() if d.get("status") == "ok"}
        used = set()
        for t in want[:2]:
            s = next((x for x in free.get(t, []) if x not in used), None)
            if s:
                ops.append({"op": "add_object", "type": t, "slot": s})
                used.add(s)
        return J({"status": "proposed", "ops": ops, "reason": "直近の発話の物体を足す"} if ops else {"status": "no_change", "ops": []})
    return f


def cmd_h7_compare(a):
    from multiprocessing import Pool
    with u2("H2-7_controlled_eval", ("pipeline13.py", "env13.py", "evaluate13.py", "fh13.py"), "同一公開履歴での CS0・CS1 × A・B・E の選び直し（pipeline13 の追従モード）、FH（模擬）の次案、evaluate13 による独立評価と分母") as u:
        t0 = time.time()
        _, h = _h7_task(("history", "history"))
        hp = V.RUN13 / "h2/compare/_history_proposals.json"
        hp.parent.mkdir(parents=True, exist_ok=True)
        props = [p for p in (h["proposals"] or [])]
        if not props:
            raise RuntimeError("履歴の提示案がない")
        hp.write_text(J(props, ensure_ascii=False), encoding="utf-8")
        with Pool(min(a.procs, 4)) as pool:
            res = dict(pool.map(_h7_task, [("CS0", "CS0"), ("CS1", "CS1"), ("CS0_noexist", "CS0_noexist")], chunksize=1))
        crit, out = {}, {"history": h}
        # 共通候補の評価値の一致（同じ方式の中）
        cmpt = {}
        for rk in sorted(set(res["CS0"]["cap"]) & set(res["CS1"]["cap"])):
            for m in ("A", "B", "E"):
                r0, r1 = res["CS0"]["cap"][rk].get(m), res["CS1"]["cap"][rk].get(m)
                if not r0 or not r1:
                    continue
                common = sorted(set(r0["rows"]) & set(r1["rows"]))
                same = sum(1 for s in common if r0["rows"][s][:3] == r1["rows"][s][:3])
                cmpt[f"{rk}|{m}"] = {"n_cs0": r0["n"], "n_cs1": r1["n"], "n_common": len(common), "n_common_same_unmet_total_U": same, "cs0_in_cs1": len(common) == r0["n"], "chosen_cs0": r0["chosen"], "chosen_cs1": r1["chosen"],
                                     "chosen_cs1_is_cs0_candidate": json.dumps(r1["chosen"]) in r0["rows"], "choice_changed": r0["chosen"] != r1["chosen"]}
        out["cs0_vs_cs1"] = cmpt
        crit["CS1 は CS0 を含み、共通候補の未達数・総合値・人物ごとの効用が同じ方式の中で全件一致"] = bool(cmpt) and all(v["cs0_in_cs1"] and v["n_common_same_unmet_total_U"] == v["n_common"] for v in cmpt.values())
        meth = {}
        for rk, d in res["CS0"]["cap"].items():
            meth[rk] = {m: d[m]["chosen"] for m in d}
        out["methods_cs0"] = meth
        ev_change = {}
        for rk, d in res["CS0_noexist"]["cap"].items():
            ev_change[rk] = {"B_with_existence_levels": res["CS0"]["cap"].get(rk, {}).get("B", {}).get("chosen"), "B_without": d["B"]["chosen"]}
        out["evaluation_change"] = ev_change
        crit["候補の追加（CS0→CS1）・評価の定義の変更（存在の最低水準の有無）・重みの方式（A・B・E）の効果を別々に記録"] = bool(cmpt) and bool(ev_change) and bool(meth)
        # FH（模擬）対 B と独立評価
        spec, _, cfg = H.env_cfg(["X", "Y"], "E13_base", 4)
        sc = G13.Scene13(spec)
        scopes = V.fixed_scopes()
        states = {"P000": sc.initial_state().to_json()}
        for p in props:
            states[p["proposal_id"]] = p["state"]
        hist_utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(DEV_SCRIPT)]
        steps_B, steps_FH, per_round = [], [], []
        fhf = fh_mock_responder(sc)
        for k, p in enumerate(props):
            base_id = p.get("base_proposal_id") or ("P000" if k == 0 else props[k - 1]["proposal_id"])
            base_st = SW.State.from_json(states[base_id])
            rn = f"round{k}"
            cands, _ = P13.enumerate13(sc, base_st, "E_", base_id, with_features=False)
            cand_states = [c["state"] for c in cands]
            seen_utts = [u_ for u_ in hist_utts if int(u_["round"][5:]) <= k]
            focus = {q: EV13.focus_from_public(seen_utts, q) for q in ("X", "Y")}
            b_next = states[p["proposal_id"]]
            history = [{"round": u_["round"], "speaker": u_["person"], "text": u_["text"], "reaction": None, "reaction_to": None} for u_ in seen_utts]
            inp = FH13.public_input(sc, base_st, history, [], k, base_id, base_id)
            fh_out, _ = FH13.parse_output(fhf(inp, 0))
            fh_res = F13.validate_fh_ops(sc, base_st, fh_out["ops"]) if fh_out["status"] == "proposed" else {"ok": True, "state": base_st, "ops": []}
            fh_next = (fh_res["state"] if fh_res["ok"] else base_st).to_json()
            eb = EV13.evaluate_step(sc, EVAL_CONDITIONS, base_st, b_next, cand_states, None, scopes)
            ef = EV13.evaluate_step(sc, EVAL_CONDITIONS, base_st, fh_next, cand_states, None, scopes)
            steps_B.append(eb)
            steps_FH.append(ef)
            per_round.append({"round": rn, "base": base_id, "n_candidates": len(cands), "public_focus": {q: list(v[:2]) for q, v in focus.items()}, "B_next_ops": ((h["rec_rounds"][k]["modes"].get("B") or {}).get("ops")) if k < len(h["rec_rounds"]) else None, "FH_next_ops": fh_res.get("ops") if fh_res["ok"] else ("invalid", fh_res.get("detail")),
                              "B_eval": {q: v for q, v in eb["persons"].items()}, "FH_eval": {q: v for q, v in ef["persons"].items()}, "B_secondary": eb["secondary"], "FH_secondary": ef["secondary"],
                              "B_rows": [{k_: r_[k_] for k_ in ("id", "value_base", "value_next", "delta", "met_base", "met_next", "change")} for r_ in eb["rows"]], "FH_rows": [{k_: r_[k_] for k_ in ("id", "value_base", "value_next", "delta", "met_base", "met_next", "change")} for r_ in ef["rows"]]})
        den = {"B": EV13.denominators(steps_B), "FH（模擬）": EV13.denominators(steps_FH)}
        out.update(fh_vs_b=per_round, denominators=den, runs={k: {kk: vv for kk, vv in v.items() if kk != "cap"} for k, v in res.items()})
        crit["同じ基準案から B と FH（模擬）の次案を作り、同じ独立評価（評価側の条件）で比べられる"] = len(per_round) == len(props) and all(r_["B_eval"] and r_["FH_eval"] for r_ in per_round)
        crit["分母（予定・評価可能・改善機会・両立候補・選択）と除外の理由を記録"] = all(set(d) >= {"planned", "evaluable", "with_opportunity", "joint_available", "joint_selected", "excluded"} for d in den.values()) and den["B"]["planned"] == 2 * len(props)
        ev_only = V.RUN13 / "evaluator_only" / "h7_evaluator_conditions.json"
        ev_only.parent.mkdir(parents=True, exist_ok=True)
        if not ev_only.exists():
            ev_only.write_text(J({"note": "評価側だけの人工の条件（開発用）。支援側の処理は読まない", "conditions": EVAL_CONDITIONS}, ensure_ascii=False, indent=1), encoding="utf-8")
        res_eval = H.head2("H2-7", "evaluator_only", FILES, fh_vs_b=per_round, denominators=den)
        V.save_result("evaluator_only/h7_independent_eval.json", res_eval)
        out_all = head("H2-7", out, crit, t0, note="開発用の人工の 2 人・4 巡（班の資料の文を写していない）。確認用ではない。FH は模擬応答で、FH 対 B の数は方式の性能ではない。CS1 の選び直しは巡 0・1 だけ（計算時間のため）")
        u.save("h2/compare/h7_controlled_eval.json", out_all)
        u.criteria = crit
        u.findings = [f"履歴: 提示案 {len(props)}、終了 {h['terminated']}", f"CS0 と CS1 の共通候補の値は同じ方式の中で一致（{len(cmpt)} 組の巡×方式）", f"独立評価の分母: B {den['B']}", f"FH（模擬）: {den['FH（模擬）']}"]
        u.unverified = ["確認用の場面での比較（未実施）", "実LLM の本人役の反応・FH の提案"]
        u.handoff = ["本比較の独立評価は evaluate13 の分母の定義を事前に固定して使う。重点の出所（公開原発話／評価側の条件）は分けて集計する"]
    V.show(crit)


def P3ops(ops):
    from plaza_backend.consensus_w3 import pipeline3 as P3
    return P3.ops_text(ops) if ops else ""


# ==================================================================================== H2-8: 診断
def lshape_numeric():
    """L 字型の経路の数値の対照（実際の集約式と、比較 1 件の格子の事後分布を使う。人工の満足度）。"""
    from plaza_backend.consensus_w import weights as WW
    from plaza_backend.consensus_w5 import select5 as S5
    from plaza_backend.consensus_w import select as SL
    agg = S5.SETTINGS5["aggregation"]
    post = WW.posterior(["a", "b"], [{"ev_id": "c", "preferred": "a", "over": "b"}], WW.DEFAULTS)["expected"]
    F = lambda Ds: agg["mean_weight"] * sum(Ds) / len(Ds) + agg["max_weight"] * SL.smoothmax(Ds, agg["softmax_tau"])  # noqa: E731
    sP = {"x": {"a": 1.0, "b": 0.30}, "y": {"a": 1.0, "b": 0.10}}             # P の重点項目 a は両候補で同じ物理量（満足度 1）
    best = None
    for sq_x in np.arange(0.30, 0.71, 0.01):
        for sq_y in np.arange(sq_x, 0.81, 0.01):
            UP = lambda w, c: w["a"] * sP[c]["a"] + w["b"] * sP[c]["b"]  # noqa: E731
            eq = {"a": 0.5, "b": 0.5}
            Fx0, Fy0 = F([1 - UP(eq, "x"), 1 - sq_x]), F([1 - UP(eq, "y"), 1 - sq_y])
            Fx1, Fy1 = F([1 - UP(post, "x"), 1 - sq_x]), F([1 - UP(post, "y"), 1 - sq_y])
            if Fx0 < Fy0 and Fx1 > Fy1:
                best = {"Q_s_x": round(float(sq_x), 2), "Q_s_y": round(float(sq_y), 2), "P_U_equal": {"x": round(UP(eq, "x"), 4), "y": round(UP(eq, "y"), 4)}, "P_U_after": {"x": round(UP(post, "x"), 4), "y": round(UP(post, "y"), 4)},
                        "F_equal": {"x": round(Fx0, 6), "y": round(Fy0, 6)}, "F_after": {"x": round(Fx1, 6), "y": round(Fy1, 6)}, "chosen_equal": "x", "chosen_after": "y"}
                break
        if best:
            break
    return {"posterior_after_a_over_b": post, "P_satisfaction": sP, "aggregation": agg, "found": best,
            "reading": "P の第一候補は x のまま（a は両案で同じ、b は x が上）。比較 a≻b で b の重みが下がり、P の効用差が縮む。集約（平均＋smoothmax）で Q の差が勝ち、共有案が x から y に替わる"}


def cmd_h8_diag(a):
    with u2("H2-8_diagnostics", ("records13.py", "conditions13.py"), "（診断。H2-7 の保存出力と、2 班 × 3 班の補助診断の対話）") as u:
        t0 = time.time()
        h7 = V.load(sorted((V.RUN13 / "h2/compare").glob("h7_controlled_eval*.json"))[-1])
        res, crit = {}, {}
        hrec = h7["results"]["history"]
        exp = hrec.get("records_export") or {}
        res["classification"] = {"note": "記録の写し（records_export）から、希望・最低水準・今回の依頼・上限条件・保留・未対応を区分する", "export_keys": sorted(exp)[:20] if isinstance(exp, dict) else None,
                                 "weights_status": hrec.get("weights_status", [])[-6:]}
        cap0 = h7["results"]["runs"]["CS0"]
        tiers = {}
        for rk, d in (h7["results"].get("methods_cs0") or {}).items():
            tiers[rk] = {"A_B_E_choices_same": len({json.dumps(v) for v in d.values()}) == 1, "choices": d}
        res["unmet_first"] = tiers
        res["lshape_numeric"] = lshape_numeric()
        crit["L 字型の経路: 本人の第一候補と重点の物理量が同じでも、別項目の重みの低下で効用差が縮み、集約で共有案が替わる例がある（実際の式）"] = res["lshape_numeric"]["found"] is not None
        # 2 班 × 3 班の補助診断（E13_ct。同じ物体数で位置関係だけ違う候補。評価条件を一つだけ切り替える）
        sp, meta, cfg = H.env_cfg(["R", "S"], "E13_ct", 2)
        sc = G13.Scene13(sp)
        st1 = sc.initial_state()
        for ops in ([{"op": "add_object", "type": "bench", "slot": "VG_g4_2_193"}, {"op": "add_object", "type": "bench", "slot": "FB_VG_g4_2_193"}],):
            st1 = P13.apply13(sc, st1, ops)["state"]
        given = [{"proposal_id": "P001", "base_proposal_id": "P000", "state": st1.to_json(), "ops": ops}]
        base_utts = [("round0", "R", "はじめます。", []), ("round0", "S", "はじめます。", [])]
        conds = {"c0: 屋根の下の席・机の交流の場（別々の希望）": base_utts + [("round1", "R", "屋根の下で座りたいです。", [W("covered_seats", "屋根の下で座りたい")]),
                                                                ("round1", "S", "机を囲んで集まれる場所がほしいです。", [W("social_spots", "机を囲んで集まれる場所がほしい")])],
                 "c1: S が屋根の下で机を囲みたいと言う（一つだけ切り替え）": base_utts + [("round1", "R", "屋根の下で座りたいです。", [W("covered_seats", "屋根の下で座りたい")]),
                                                                       ("round1", "S", "屋根の下で机を囲んで集まりたいです。", [W("covered_social_spots", "屋根の下で机を囲んで集まりたい")])]}
        aux = {}
        for name, scr in conds.items():
            rec, log, _, _ = H.run_dialogue(scr, ["R", "S"], profile="E13_ct", max_proposals=2, proposals=given, modes=("A", "B"), env_spec=sp)
            r1 = rec["rounds"][1]
            sel = (r1.get("selection") or {}).get("B") or {}
            st = SW.State.from_json(r1["state_after"]) if r1.get("state_after") else None
            m = M13.roof_measures(sc, st) if st else None
            aux[name] = {"B_ops": sel.get("ops_text"), "decided_by": sel.get("decided_by"), "n_ties": sel.get("n_ties"), "unmet": sel.get("unmet_chosen"),
                         "measures_after": {k: m[k] for k in ("roof_count", "covered_seats", "table_count", "social_spots", "covered_social_spots")} if m else None, "spots": m["_spots"] if m else None, "n_candidates": (log.get("P001") or {}).get("n_valid")}
        res["roof_social_2x3"] = aux
        a0, a1 = list(aux.values())
        crit["2×3: 別々の希望でも同じ空間での両立案が選ばれるが、決め手は未達数（その案だけが 2 編集で両方の存在の最低水準を満たす。未達 0 の候補が 1 件）で、屋根の下の交流の場への加点ではない"] = (
            (a0["measures_after"] or {}).get("covered_social_spots") == 1 and a0["n_ties"] == 1 and "未達" in (a0["decided_by"] or ""))
        crit["2×3: 屋根の下の交流の場の希望を一つだけ足しても選択は同じ（この基準案では寄与しない。次点の未達が増えるだけ）"] = a1["B_ops"] == a0["B_ops"] and "未達" in (a1["decided_by"] or "")
        out = head("H2-8", res, crit, t0, note="診断項目で、方式差の出ない場面を確認用から除く基準にしない。両立した配置が選ばれたことを共創や選好更新の効果とは扱わない。L 字型は人工の満足度の数値の対照（v12 の W7 の保存出力は再計算していない）")
        u.save("h2/diag/h8_diagnostics.json", out)
        u.criteria = crit
        u.findings = ["L 字型の経路を実際の集約式で再現した（人工の満足度）", f"2×3: 別々の希望 → {a0['B_ops']}（{a0['decided_by']}）。屋根の下の交流の場の希望を足しても同じ（{a1['decided_by']}）。同じ空間での両立は、2 編集の上限と存在の最低水準から生じた"]
        u.unverified = ["L 字型の保存候補集合の上での再計算", "本人役の反応（未観測）"]
        u.handoff = ["未達数が先に比べられる時、重みは同じ未達数の層の中でだけ効く。本比較の報告で、層の大きさと方式差の有無を併記する"]
    V.show(crit)


# ==================================================================================== H2-10: 見積もり
def cmd_h10_estimate(a):
    with u2("H2-10_estimate", (), "（見積もり。台帳の既存の実績と、v13 の実入力相当の本文の量から）") as u:
        t0 = time.time()
        rows = [json.loads(l) for l in open(V.ROOT / "python-backend/data/api_ledger.jsonl", encoding="utf-8")]
        r2 = [r for r in rows if str(r.get("run_id")).startswith("pw-r2-20261215b") and r.get("status") == "ok" and r.get("prompt_tokens")]
        X_ = np.array([[r["prompt_tokens"], r["completion_tokens"] or 0, r.get("n_images") or 0] for r in r2], dtype=float)
        y = np.array([r["cost_usd"] for r in r2])
        coef, *_ = np.linalg.lstsq(X_, y, rcond=None)
        price = {"usd_per_1k_prompt": round(coef[0] * 1000, 6), "usd_per_1k_completion": round(coef[1] * 1000, 6), "usd_per_image_term": round(coef[2], 6), "n_rows": len(r2), "pricing_rule": r2[0].get("pricing_rule"), "model": r2[0].get("model"),
                 "max_abs_residual_usd": round(float(np.max(np.abs(X_ @ coef - y))), 6), "note": "台帳の実績（R2・保守的な価格規則）からの回帰。価格表は外部に照会していない（未確認）"}
        role = {}
        for nm, pref, rl in (("persona_R2", "pw-r2-20261215b", "P_persona_r2"), ("iprime_R2", "pw-r2-20261215b", "I_prime3")):
            rr = [r for r in rows if str(r.get("run_id")).startswith(pref) and r.get("role") == rl and r.get("status") == "ok"]
            role[nm] = {"n": len(rr), "mean_prompt": round(float(np.mean([r["prompt_tokens"] for r in rr]))), "max_prompt": max(r["prompt_tokens"] for r in rr), "mean_completion": round(float(np.mean([r["completion_tokens"] or 0 for r in rr]))),
                        "mean_cost": round(float(np.mean([r["cost_usd"] for r in rr])), 6), "max_cost": max(r["cost_usd"] for r in rr), "mean_latency_s": round(float(np.mean([r["latency_ms"] for r in rr])) / 1000, 1), "worst_case_mean": round(float(np.mean([r["worst_case_usd"] for r in rr])), 5)}
        fh_rows = [r for r in rows if r.get("role") == "G_full_history" and r.get("status") == "ok" and r.get("prompt_tokens")]
        role["FH_stageB"] = {"n": len(fh_rows), "mean_prompt": round(float(np.mean([r["prompt_tokens"] for r in fh_rows]))), "mean_completion": round(float(np.mean([r["completion_tokens"] or 0 for r in fh_rows]))),
                             "mean_cost": round(float(np.mean([r["cost_usd"] for r in fh_rows])), 6), "mean_latency_s": round(float(np.mean([r.get("latency_ms") or 0 for r in fh_rows])) / 1000, 1)}
        # 文字数とトークンの比（I′: 仕様の本文＋発話の入力を作り、R2 の平均トークン数と比べる）
        from plaza_backend.consensus_w5 import iprime3 as I3
        spec, _, cfg = H.env_cfg(["X", "Y"], "E13_base", 10)
        env = EN13.PublicEnv13(spec, cfg, name="E13_base")
        cx = env.context(None, cfg, [])
        pay = I3.build_user_payload("中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。", "X", "P000", cx["vocab"], ("P000",), (), [])
        i_chars = len(I3.SYSTEM_PROMPT) + len(json.dumps(pay, ensure_ascii=False) if not isinstance(pay, str) else pay)
        ratio = i_chars / role["iprime_R2"]["mean_prompt"]
        # FH の入力の量（v13。10 巡分の履歴を足す）
        sc = G13.Scene13(spec)
        st = sc.initial_state()
        hist10 = [{"round": f"round{k}", "speaker": p, "text": "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。", "reaction": "accept", "reaction_to": f"P{k:03d}"} for k in range(10) for p in ("X", "Y")]
        props10 = [{"proposal_id": f"P{k + 1:03d}", "kind": "proposed", "valid": True, "has_layout": True, "ops": [{"op": "add_object", "type": "bench", "slot": "K_T1"}], "layout": FH13._layout(st)} for k in range(10)]
        fh0 = len(json.dumps(FH13.public_input(sc, st, [], [], 0, "P000", None), ensure_ascii=False)) + len(FH13.CONTRACT)
        fh10 = len(json.dumps(FH13.public_input(sc, st, hist10, props10, 10, "P010", "P010"), ensure_ascii=False)) + len(FH13.CONTRACT)
        sizes = {"chars_per_token_estimate": round(ratio, 2), "iprime_chars": i_chars, "FH_v13_chars_round0": fh0, "FH_v13_chars_round10": fh10, "FH_v13_tokens_round0_est": round(fh0 / ratio), "FH_v13_tokens_round10_est": round(fh10 / ratio),
                 "FH_stageB_tokens_mean": role["FH_stageB"]["mean_prompt"], "persona_R2_tokens_mean": role["persona_R2"]["mean_prompt"], "persona_note": "本人役は画像 2 枚つき（R2 と同じ形式を仮定）。v13 の物体の説明の追加分は未測定（+10〜20% を仮定）"}
        fh_tok = (sizes["FH_v13_tokens_round0_est"] + sizes["FH_v13_tokens_round10_est"]) / 2
        cost_fh = coef[0] * fh_tok + coef[1] * 300
        cost_fh_worst = coef[0] * sizes["FH_v13_tokens_round10_est"] + coef[1] * 1500
        c_p, c_pw = role["persona_R2"]["mean_cost"] * 1.15, role["persona_R2"]["max_cost"] * 1.3
        c_i, c_iw = role["iprime_R2"]["mean_cost"] * 1.1, role["iprime_R2"]["max_cost"] * 1.3
        plans = {}
        n_ext = 60
        plans["1 実LLM 抽出・更新診断（人工の発話 60）"] = {"logical": {"I′": n_ext}, "max_attempts": {"I′": 2 * n_ext}, "normal_usd": round(n_ext * c_i, 2), "worst_usd": round(2 * n_ext * c_iw, 2), "time_h": round(n_ext * role["iprime_R2"]["mean_latency_s"] / 3600, 2)}
        n_fh = 40
        plans["2・3 固定履歴の FH（2 場面 × 2 反復 × 10 巡）"] = {"logical": {"FH": n_fh}, "max_attempts": {"FH": 2 * n_fh}, "normal_usd": round(n_fh * cost_fh, 2), "worst_usd": round(2 * n_fh * cost_fh_worst, 2), "time_h": round(n_fh * 15 / 3600, 2),
                                                       "note": "CS0・CS1 × A・B・E の選び直しは API なし（計算だけ）"}
        n_dlg, n_ab, per_p = 12, 8, 2 * 11
        lp, li, lf = n_dlg * per_p, n_ab * per_p - 4, 4 * 10
        plans["4 自然対話（1×3・1×5 × 2 反復 × FH・A・B＝12 対話、最大 10 案）"] = {"logical": {"本人役": lp, "I′": li, "FH": lf}, "max_attempts": {"本人役": 2 * lp, "I′": 2 * li, "FH": 2 * lf},
                                                                       "normal_usd": round(lp * c_p + li * c_i + lf * cost_fh, 2), "worst_usd": round(2 * lp * c_pw + 2 * li * c_iw + 2 * lf * cost_fh_worst, 2),
                                                                       "time_h_calls": round((lp * role["persona_R2"]["mean_latency_s"] + li * role["iprime_R2"]["mean_latency_s"] + lf * 15) / 3600, 2),
                                                                       "note": "I′ は A・B の対話だけ（同じ場面・反復の初回の解釈は A・B で共有するので −4）。E は保存履歴上の比較で API なし"}
        tot_n = sum(p["normal_usd"] for p in plans.values())
        tot_w = sum(p["worst_usd"] for p in plans.values())
        h7 = V.load(sorted((V.RUN13 / "h2/compare").glob("h7_controlled_eval*.json"))[-1])
        compute = {"history_run_sec": h7["results"]["history"]["sec"], "history_cand_log": h7["results"]["history"]["cand_log"], "CS0_reselect_sec": h7["results"]["runs"]["CS0"]["sec"], "CS1_reselect_sec_rounds0_1": h7["results"]["runs"]["CS1"]["sec"]}
        n_rounds_total = 8 * 10
        compute["natural_dialogue_selection_hours_est"] = round(n_rounds_total * (compute["history_run_sec"] / max(1, len(h7["results"]["history"]["cand_log"]))) / 3600, 2)
        out = {"price_regression": price, "roles_from_ledger": role, "sizes": sizes, "per_call_usd": {"本人役": round(c_p, 5), "I′": round(c_i, 5), "FH_v13": round(cost_fh, 5)}, "plans": plans,
               "totals": {"normal_usd": round(tot_n, 2), "worst_usd": round(tot_w, 2)}, "stop_caps_proposal": {k: float(math.ceil(v["worst_usd"] * 1.2)) for k, v in plans.items()} | {"note": "各段階の最悪時の約 1.2 倍（切り上げ）。承認ではない"}, "compute": compute,
               "reference_only": "v12 の推奨案（約 10〜12 米ドル・約 9 時間・停止枠 40 米ドル）は参考値で、承認済みの予算ではない",
               "unconfirmed": ["価格表（外部に照会していない）", "画像の形式と枚数（R2 と同じを仮定）", "v13 の本人役の説明の増分", "FH の推論の長さ（完了トークン）", "実LLM の再試行の頻度"]}
        crit = {"台帳の実績から価格を回帰し、残差を記録": price["max_abs_residual_usd"] < 0.01, "3 種の実行を分けて論理呼び出し・最大試行・通常・最悪・時間を出した": len(plans) == 3, "停止枠案を出した（承認ではない）": True}
        o = head("H2-10", out, crit, t0, note="見積もりだけ。実送信はしない。費用の承認はない")
        u.save("h2/estimate/h10_estimate.json", o)
        u.criteria = crit
        u.findings = [f"通常 {out['totals']['normal_usd']} 米ドル・最悪 {out['totals']['worst_usd']} 米ドル（台帳の実績からの推定）", f"FH v13 の入力は約 {sizes['FH_v13_tokens_round0_est']}〜{sizes['FH_v13_tokens_round10_est']} トークン（段階B の約 {role['FH_stageB']['mean_prompt']}）"]
        u.unverified = out["unconfirmed"]
        u.handoff = ["実行前の判断: 価格の確認、停止枠、各段階の承認、確認用の場面・発話・主指標・分母の固定"]
    V.show(crit)
    print(json.dumps(out["plans"], ensure_ascii=False)[:1500])
    print(json.dumps(out["sizes"], ensure_ascii=False), json.dumps(out["totals"]))


# ==================================================================================== 図
def draw(ax, sc, st, title, scopes=None, center=True):
    import matplotlib.patches as mp
    s = sc.spec
    W_, H_ = s["site"]["width_m"], s["site"]["depth_m"]
    ax.add_patch(mp.Rectangle((0, 0), W_, H_, fill=False, lw=0.8, ec="#555"))
    for r in st.regions.values():
        if not r.get("shape") or SW.shape_area(r["shape"]) <= 0:
            continue
        poly = SW.shape_poly(r["shape"])
        col = {"lawn": "#bfe3b4", "paving": "#e6d3b3", "outside": "#d9d9d9", "facility": "#b9c7d6"}.get(r["use"], None)
        if r["id"] == "R_ground" or col is None:
            continue
        if r.get("surface") == "paved":
            col = "#d9b98c"
        ax.add_patch(mp.Polygon(poly, closed=True, fc=col, ec="none", alpha=0.9))
    for o in st.objects.values():
        if o["type"] == "tree":
            ax.add_patch(mp.Circle((o["x"], o["z"]), 0.5, fc="#3c8d3c" if not str(o["id"]).startswith("ntree") else "#9acd32", ec="none"))
        elif o["type"] == "roof":
            ax.add_patch(mp.Polygon(R13.cover_poly(o), closed=True, fill=False, ls="--", ec="#1f77b4", lw=1.0))
            for _, p in R13.ground_parts(o):
                ax.add_patch(mp.Polygon(p, closed=True, fc="#1f77b4", ec="none"))
        else:
            fc = {"bench": "#444", "table": "#a0522d", "stage": "#8c564b"}[o["type"]]
            ax.add_patch(mp.Polygon(R13.outline_poly(o), closed=True, fc=fc, ec="none", alpha=0.85))
            if o["type"] in ("bench", "stage"):
                fx, fz = math.sin(math.radians(o.get("yaw_deg", 0))), math.cos(math.radians(o.get("yaw_deg", 0)))
                L_ = 1.0 if o["type"] == "bench" else 3.0
                ax.annotate("", xy=(o["x"] + fx * L_, o["z"] + fz * L_), xytext=(o["x"], o["z"]), arrowprops=dict(arrowstyle="->", color=fc, lw=0.8))
    if center:
        ax.add_patch(mp.Circle((W_ / 2, H_ / 2), 3.0, fill=False, ec="#d62728", lw=0.6, ls=":"))
    ax.set_xlim(-0.5, W_ + 0.5)
    ax.set_ylim(-0.5, H_ + 0.5)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=7.5)


def cmd_figures(a):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for fn in ("Hiragino Sans", "Hiragino Maru Gothic Pro", "IPAexGothic", "Noto Sans CJK JP"):
        if any(fn in f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = fn
            break
    with u2("H2-11_records", (), "配置図（同じ視点・縮尺）") as u:
        t0 = time.time()
        spec, _, _ = H.env_cfg(["X"], "E13_base", 1)
        sc = G13.Scene13(spec)
        st0 = sc.initial_state()
        ap = lambda st, ops: P13.apply13(sc, st, ops)["state"]  # noqa: E731
        put = lambda st, objs: SW.State(list(st.objects.values()) + objs, list(st.regions.values()))  # noqa: E731
        A = lambda s, t="bench": {"op": "add_object", "type": t, "slot": s}  # noqa: E731
        panels = [("(a) 屋根の下の席（被覆 3 席）", ap(st0, [A("VG_g3_1_185"), A("RF_VG_g3_1_185", "roof")])), ("(b) 屋根と席が別の場所（被覆 0）", ap(st0, [A("VG_g3_1_185"), A("RF_G036", "roof")])),
                  ("(c) 支柱が正面を塞ぐ（人工。席は利用不可）", put(ap(st0, [A("RF_G036", "roof")]), [{"id": "bench#A", "type": "bench", "x": 18.9, "z": 24.05, "yaw_deg": 0.0}])),
                  ("(d) 北のステージ・中央向き（つながる）", ap(st0, [A("ST_N04_in", "stage")])), ("(e) 同じ位置・外向き（つながらない）", ap(st0, [A("ST_N04_out", "stage")])),
                  ("(f) 正面をベンチで分断（人工。つながらない）", put(ap(st0, [A("ST_N04_in", "stage")]), [{"id": f"bench#W{i}", "type": "bench", "x": 17.0 + 2.0 * i, "z": 33.0, "yaw_deg": 0.0} for i in range(4)]))]
        fig, axs = plt.subplots(2, 3, figsize=(9.6, 6.6))
        for ax, (t, st) in zip(axs.flat, panels):
            m = M13.roof_measures(sc, st)
            g = M13.stage_measures(sc, st)
            draw(ax, sc, st, t + f"\n屋根 {m['roof_count']}・屋根の下の席 {m['covered_seats']}・ステージ {g['stage_count']}・中央とつながる {g['stage_center_link']}")
        fig.suptitle("図 v13-3　仮設屋根の被覆と支柱、ステージの向きと中央の利用空間（E13_base、同じ縮尺。赤い点線は中央の円）", fontsize=9)
        fig.subplots_adjust(left=0.02, right=0.98, top=0.88, bottom=0.02, wspace=0.05, hspace=0.25)
        p3 = V.OUT13 / "report/figures/v13_fig3_roof_stage.png"
        p3.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p3, dpi=150)
        plt.close(fig)
        ext = H.R13.build_env13(R.env()["spec"], "E13_base", {"variants": {}})[0]
        sys.argv = [sys.argv[0]]
        import spatial_step2_pw_v13 as VV
        e = V.load(sorted((V.RUN13 / "lawn_paving").glob("e_lawn_paving*.json"))[-1])
        gen = {r["lawn"] for r in e["step2_cs1"]["rows"]}
        import spatial_step2_pw_v13_objects as OBJ
        env11 = VV.E11.PublicEnv11(R.env()["spec"], R.env()["settings"], name="R2")
        lv, _ = VV.E11.lawn_variants(env11)
        pr = VV.paving_rects(R13.fixed_center_rect(R.env()["spec"]), sc.initial_state().regions["R_pave"]["variants"])
        sp2, _ = R13.build_env13(R.env()["spec"], "E13_base", {"variants": dict(lv, R_pave=pr)})
        sc2 = G13.Scene13(sp2)
        s2 = sc2.initial_state()
        V_ = lambda rid, v: {"op": "set_region_variant", "id": rid, "variant": v}  # noqa: E731
        ap2 = lambda ops: P13._mutate(s2, P13.normalize(sc2, s2, ops))  # noqa: E731
        spc, _ = R13.build_env13(R.env()["spec"], "E13_ct")
        scc = G13.Scene13(spc)
        c0 = scc.initial_state()
        apc = lambda st, ops: P13.apply13(scc, st, ops)["state"]  # noqa: E731
        two = apc(c0, [A("VG_g4_2_193"), A("FB_VG_g4_2_193")])
        same = apc(two, [A("TB_VG_g4_2_193", "table"), A("RF_TB_VG_g4_2_193", "roof")])
        apart = apc(two, [A("TB_VG_g4_2_193", "table"), A("RF_TB_VG_g5_5_215", "roof")])
        panels2 = [("(a) 芝生 large（舗装なし）", sc2, ap2([V_("R_lawn_c", "large")])), ("(b) 芝生 g13x27_WW＋舗装の南北の帯", sc2, ap2([V_("R_lawn_c", "g13x27_WW"), V_("R_pave", "center_ns")])),
                   ("(c) 芝生 g27x13_WE＋舗装の矩形 p27x13_WW", sc2, ap2([V_("R_lawn_c", "g27x13_WE"), V_("R_pave", "p27x13_WW")])),
                   ("(d) 芝生 large＋中央の舗装広場（無効）", sc2, ap2([V_("R_lawn_c", "large"), V_("R_pave", "center_plaza")])),
                   ("(e) E13_ct: 屋根の下の交流の場（同じ机・席が被覆）", scc, same), ("(f) E13_ct: 屋根が別の場所（交流の場と屋根が別々）", scc, apart)]
        fig, axs = plt.subplots(2, 3, figsize=(9.6, 6.6))
        for ax, (t, s_, st) in zip(axs.flat, panels2):
            rt = M13.routes13(s_, st, surface_model=V.surface_model(s_))
            m = M13.roof_measures(s_, st)
            v = s_.geometry_violations(st)
            lawn = s_.features(st)["lawn_area"]
            extra = f"芝生 {lawn:.0f} m²・舗装面で中央を通過 {'可' if rt.get('route_center_through_paved') else '不可'}" if "E13_ct" not in t else f"屋根の下の交流の場 {m['covered_social_spots']}・交流の場 {m['social_spots']}"
            draw(ax, s_, st, t + "\n" + extra + ("・違反: " + "、".join(sorted({{"paving_lawn_overlap": "芝生と舗装の重なり"}.get(x['kind'], x['kind']) for x in v})) if v else ""))
        fig.suptitle("図 v13-4　芝生と舗装の両立と競合（v11 の芝生の形と診断用の舗装の矩形を含む）、屋根と交流の場の同じ空間での両立（E13_ct）", fontsize=9)
        fig.subplots_adjust(left=0.02, right=0.98, top=0.88, bottom=0.02, wspace=0.05, hspace=0.3)
        p4 = V.OUT13 / "report/figures/v13_fig4_lawn_paving_roof_social.png"
        fig.savefig(p4, dpi=150)
        plt.close(fig)
        u.outputs.append({"path": str(p3.relative_to(V.OUT13)), "how": "figure"})
        u.outputs.append({"path": str(p4.relative_to(V.OUT13)), "how": "figure"})
        u.criteria = {"図 2 枚（各 6 面、同じ縮尺）を保存": p3.exists() and p4.exists()}
        u.findings = ["屋根・ステージの対照と、芝生と舗装・屋根と交流の場の両立と競合を同じ視点・縮尺で描いた"]
        u.unverified = []
        u.handoff = []
    print(p3, p4)


# ==================================================================================== U10・終了時の照合
def cmd_u10(a):
    """後半の U10 の検査（前半の検査と同じ考え方に、後半のモジュール・分析・テストと、偽通信・FH の実際の検査の結果を足す）。"""
    pk = HERE.parent / "plaza_backend" / "consensus_w13"
    files = sorted(pk.glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v13*.py")) + [HERE.parent / "tests" / "test_spatial_step2_pw_w13.py", HERE.parent / "tests" / "test_spatial_step2_pw_w13h2.py"]
    tok = ["ideal" + "_image", "evaluator" + "_only/", "PERSONA" + "_SPEC", "conditions" + "_private", "group" + "1.json", "image" + ".png", ".en" + "v", "api" + "_key"]
    hits, r_attrs, imports = [], set(), {}
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        skip = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in ("cmd_u10",):
                skip |= {id(n) for n in ast.walk(node)}
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("DENY_EXTRA", "FORBIDDEN_EXTRA", "METHOD_MARKERS") for t in node.targets):
                skip |= {id(n) for n in ast.walk(node)}             # 境界の検査の禁止の鍵の一覧（検査する側の定義）は数えない
        for node in ast.walk(tree):
            if id(node) in skip:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                hits += [f"{f.name}:{node.lineno}:{t}" for t in tok if t in node.value]
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "R":
                r_attrs.add(node.attr)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for al in node.names:
                    imports.setdefault(f.name, set()).add((getattr(node, "module", None) or "") + ":" + al.name)
    allowed_pub = {"consensus_pub:boundary"}                       # 境界の検査の一覧だけを使う（公開版の対話・LLM の層は使わない）
    bad_imports = sorted(f"{fn}:{x}" for fn, xs in imports.items() for x in xs if any(k in x for k in ("consensus_pub", "llm", "anthropic", "openai", "requests", "persona")) and x.replace("..", "") not in allowed_pub and not x.endswith(":boundary"))
    hits = [h for h in hits if not (h.startswith("spatial_step2_pw_v13_h2b.py") and "evaluator_only/" in h)]      # 評価側の出力の書き先（評価側の処理だけが書く）
    support = [f.name for f in sorted(pk.glob("*.py")) if f.name != "evaluate13.py"]
    eval_imp = sorted(fn for fn in support if any("evaluate13" in x for x in imports.get(fn, ())))
    outs = sorted(x for x in V.RUN13.rglob("*.json") if "evaluator_only" not in str(x))
    out_hits = [f"{p.relative_to(V.RUN13)}:{m}" for p in outs for m in ("G3-c", "G4-c", "conditions_version", "concept_source", "模式図に描けなかった希望") if m in p.read_text(encoding="utf-8")]
    h5 = V.load(sorted((V.RUN13 / "h2/fh").glob("h5_fh*.json"))[-1])["results"]
    h6 = V.load(sorted((V.RUN13 / "h2/fakecomm").glob("h6_fakecomm*.json"))[-1])["results"]
    start = V.load(V.OUT13 / "protocol/start_state_pw_v13.json")
    led = V.ROOT / "python-backend/data/api_ledger.jsonl"
    crit = {"v13 のコード（前半・後半の実装・分析・テスト）に、理想図・私的条件・評価側の出力（支援側の読み先として）・鍵を指す文字列がない": not hits,
            "分析コードが旧スクリプト R（R2）から使うのは公開環境 env() だけ": r_attrs <= {"env"},
            "v13 のコードが公開版の対話・LLM・通信の層を読み込まない（境界の検査の一覧 consensus_pub.boundary だけ）": not bad_imports,
            "支援側のモジュールは評価側の evaluate13 を読み込まない": not eval_imp,
            "支援側の出力（evaluator_only 以外）に、ペルソナの私的条件の識別子・記述がない": not out_hits,
            "FH の入力の境界は実際の検査（fh13.check_input）で、違反は応答関数の前に停止（v12 の固定の真の値を使わない）": h5["boundary_stop"]["responder_calls"] == 0 and h5["input_check"]["boundary"]["ok"],
            "全役割の偽通信で、違反の対照は全て応答関数の前に停止": all(v["status"] == "stopped_before_call" for k, v in h6["controls"].items() if "正常" not in k),
            "API の台帳が開始時と同じ（送信 0 回）": V.file_sha(led) == start["ledger"]["sha256"] and sum(1 for _ in open(led, "rb")) == start["ledger"]["rows"]}
    out = H.head2("H2-K", "verification", FILES, files_scanned=[f.name for f in files], string_hits=hits, r_attributes=sorted(r_attrs), suspicious_imports=bad_imports, support_importing_evaluate13=eval_imp,
                  n_outputs_scanned=len(outs), output_hits=out_hits, criteria=crit, all_clear=all(crit.values()),
                  note="文字列と読み込みの検査（実行時の入力の追跡ではない）。評価側の条件と結果は evaluator_only/ にあり、支援側の処理は読まない")
    rel, how = V.save_result("verification/u10_check_second_half.json", out)
    print(rel, how)
    V.show(crit)


def cmd_manifest(a):
    import spatial_step2_pw_v13_objects as OBJ
    out = OBJ.cmd_manifest(a)
    s2 = V.load(V.OUT13 / "protocol/start_state_second_half.json")
    changed_first = [p for p, h in s2["first_half_files_sha256"].items() if (V.ROOT / p).exists() and V.file_sha(V.ROOT / p) != h and not p.startswith("python-backend/") and "progress.json" not in p and "manifest.json" not in p and "RESUME.md" not in p and "results_v13" not in p]
    missing_first = [p for p in s2["first_half_files_sha256"] if not (V.ROOT / p).exists()]
    code_changed = [p for p, h in s2["first_half_files_sha256"].items() if p.startswith("python-backend/") and (V.ROOT / p).exists() and V.file_sha(V.ROOT / p) != h]
    out["second_half"] = {"first_half_outputs_changed": changed_first, "first_half_missing": missing_first, "first_half_code_changed": code_changed,
                          "note": "前半の原結果（JSON・ログ）は上書きしていない。前半のコードで変えたものは code_changed（あれば前半の単位を作り直し、出力が同じことを確かめる）"}
    V.jdump(V.RUN13 / "manifest.json", out)
    print("first-half outputs changed:", changed_first, "| missing:", missing_first, "| first-half code changed:", code_changed)


COMMANDS = {"h5_fh": cmd_h5_fh, "h6_fake": cmd_h6_fake, "h7_compare": cmd_h7_compare, "h8_diag": cmd_h8_diag, "h10_estimate": cmd_h10_estimate, "figures": cmd_figures, "u10": cmd_u10, "manifest": cmd_manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.command](a)


if __name__ == "__main__":
    main()
