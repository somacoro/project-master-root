"""pw-dev-v17（評価側）の追加コマンド。spatial_step2_pw_v17.py の main から読み込む。研究APIを使わない（PLAZA_API_DISABLED=1）。

  mock      … V17-2a: 模擬の保存応答 M3（M2 と別の構成）と、応答を 5 件だけ変えた M3x（評価側。期待から作るので実LLM の応答ではない）
  v2        … V17-2: M3・M3x の一括採点（L1〜L4・対・集計）・入力の変化の伝わり方・拒否と除外・型の頑健さ・公開の案の履歴と変換の文脈の一致
  v3        … V17-3: v16 の L1 許容・L2 不合格の 5 変種の切り分け・D15-30 の CS0 の候補の芝生の広さ（事後の補足）
  u10       … V17-5: U10 の生の走査・判断・書いた後の再走査
  endcheck  … V17-8: 終了時の照合
  manifest  … V17-8: 最終の manifest（最後に 1 回）
"""
import copy
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v17 as M  # noqa: E402
import spatial_step2_pw_v17_send as SS  # noqa: E402

from plaza_backend import llm_client as LC  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import send17 as SD  # noqa: E402

DG, C15, V, SC, K = M.DG, M.C15, M.V, M.SC, M.K
RUN17, EVAL_DIR, ROOT = M.RUN17, M.EVAL_DIR, M.ROOT
FILES_B = M.FILES + (__file__,)
IMPL_B = "python-backend/analysis/spatial_step2_pw_v17_b.py"


# ==================================================================================== V17-2a: 模擬の保存応答 M3・M3x（評価側）
MOCK_ROOT = EVAL_DIR / "mock_saved"
MOCK_DIRS = {"M3": MOCK_ROOT / "M3", "M3x": MOCK_ROOT / "M3x"}
MOCK_LEDGER_ID = {"M3": "pw-v17-mock-20261221", "M3x": "pw-v17-mock3x-20261221"}
MOCK_SEED = 2026122117
# 重点 10 発話と L4 の代表 5 発話は種類を固定する（変種の名は diag17.variants17）
FORCED3 = {"D15-14": ("variant", "wish_wrong_place_east"), "D15-16": ("gold", None), "D15-28": ("variant", "item_null_named"), "D15-43": ("variant", "split_total"),
           "D15-45": ("variant", "rel_away"), "D15-46": ("gold", None), "D15-47": ("variant", "accept_previous_full"), "D15-48": ("variant", "previous_rel"),
           "D15-49": ("variant", "revise_seats_current"), "D15-58": ("variant", "setup_units_proxy"),
           "D15-01": ("gold", None), "D15-09": ("wrong", None), "D15-23": ("alt", None), "D15-30": ("gold", None), "D15-36": ("empty", None)}
# 送信の順番の位置 0〜55 のうち固定しない 41 か所に割り当てる構成（M2 と別。技術の失敗・型の不正を含む）
COMPOSITION3 = {"gold": 18, "alt": 5, "wrong": 5, "empty": 3, "held": 2, "partial": 1, "sub_scope_str": 1, "sub_item_list": 1, "sub_quantity_list": 1,
                "format_invalid_then_ok": 1, "format_invalid_twice": 1, "no_response_twice": 1, "http_5xx_then_ok": 1}
MOCK_RULE3 = ("位置 0〜55 のうち固定（重点 10・L4 の 5）以外の 41 か所に上の構成を種 2026122117 で並べ替えて割り当てる。位置 56 は usage の欠け（課金不明の 2 回目。"
              "1 回目は http_5xx_then_ok の 5xx）で、位置 57〜59 は未実行（課金不明の累積 2 回の停止）。1 回目の実行は D15-16 の精算の保存の後・試行の記録の前で中断し、"
              "2 回目の実行で再開する。送った後・封の前に、位置 30 以降で最初の固定しない gold の行の final を壊し（記録の破損）、壊れた 1 行を末尾に足す。"
              "M3x は M3 と同じ構成・同じ技術の事象で、応答を 5 件だけ変える（下の changes）")
TECH_CATS = ("format_invalid_then_ok", "format_invalid_twice", "no_response_twice", "http_5xx_then_ok", "usage_missing")


def hold_ev(x):
    return SS.hold_item(x["text"])


def vmap17(items):
    vm = {}
    for v in DG.variants17(items):
        vm.setdefault(v["id"], []).append(v)
    return vm


def mock_evidence(cat, x, vm, label=None):
    """種類 → (根拠の一覧, 作り方)。正解・変種は期待（評価側）から作る。"""
    g = copy.deepcopy(x["gold"])
    base = g[0] if g else hold_ev(x)
    if cat in ("gold", "format_invalid_then_ok", "http_5xx_then_ok", "usage_missing"):
        return g, "gold"
    if cat == "variant":
        v = next(v for v in vm.get(x["id"], []) if v["label"] == label)
        return copy.deepcopy(v["evidence"]), f"variant:{v['kind']}:{label}"
    if cat == "alt":
        alts = [v for v in vm.get(x["id"], []) if v["kind"] == "alternative"]
        if alts:
            return copy.deepcopy(alts[0]["evidence"]), f"variant:alternative:{alts[0]['label']}"
        for e in g:
            e["span"] = x["text"]
        return g, "gold_full_span"
    if cat == "wrong":
        ws = [v for v in vm.get(x["id"], []) if v["kind"] == "wrong"]
        if ws:
            return copy.deepcopy(ws[0]["evidence"]), f"variant:wrong:{ws[0]['label']}"
        for k in ("flip_direction", "change_item", "wrong_persistence", "swap_comparison"):
            m = C15.mutate(x["gold"], k)
            if m is not None and not SC.diagnose_l1(m, x["readings"])["ok"]:
                return m, f"mutation:{k}"
        return [], "empty_as_wrong"
    if cat == "empty":
        return [], "empty"
    if cat == "held":
        return [hold_ev(x)], "held"
    if cat == "partial":
        b = copy.deepcopy(base)
        b.pop("persistence", None)
        b.pop("scope", None)
        return [b] + g[1:], "partial"
    if cat == "sub_scope_str":
        return [dict(base, scope="中央")] + g[1:], "subfield:scope_as_string"
    if cat == "sub_item_list":
        return [dict(base, item=[base.get("item") or "seats", "seats"])] + g[1:], "subfield:item_as_list"
    if cat == "sub_quantity_list":
        return [dict(base, quantity=[1, 2])] + g[1:], "subfield:quantity_as_list"
    raise ValueError(cat)


def mock_plan3(items):
    order = M.DG16.order()
    free = [i for i in range(56) if order[i] not in FORCED3]
    cats = [c for c, n in COMPOSITION3.items() for _ in range(n)]
    assert len(free) == len(cats) == 41, (len(free), len(cats))
    random.Random(MOCK_SEED).shuffle(cats)
    plan = {order[i]: {"cat": c} for i, c in zip(free, cats)}
    for cid, (c, lab) in FORCED3.items():
        plan[cid] = {"cat": c, "label": lab}
    plan[order[56]] = {"cat": "usage_missing"}
    for i in (57, 58, 59):
        plan[order[i]] = {"cat": "not_executed_tail"}
    corrupt = next(order[i] for i in range(30, 56) if order[i] not in FORCED3 and plan[order[i]]["cat"] == "gold")
    return order, plan, corrupt


def m3x_changes(items, order, plan, corrupt, pairs):
    """M3x の変更 5 件（固定した 3 件＋規則で選ぶ 2 件）。"""
    by = {x["id"]: x for x in items}
    ch = {"D15-30": {"from": "gold", "to": "wrong"}, "D15-16": {"from": "gold", "to": "variant", "label": "emphasis_from_repetition"},
          "D15-47": {"from": "variant:accept_previous_full", "to": "gold"}}
    ok_partner = ("gold", "alt")            # 相手が M3 で合格する種類の対を選ぶ（M3x で相手だけでなく対の判定が変わるように）
    pm = None
    for p in pairs:
        for a_, b_ in ((p["a"], p["b"]), (p["b"], p["a"])):
            if a_ not in FORCED3 and a_ != corrupt and plan[a_]["cat"] == "gold" and plan[b_]["cat"] in ok_partner and b_ != corrupt:
                pm = (a_, p["pair_id"])
                break
        if pm:
            break
    ch[pm[0]] = {"from": "gold", "to": "wrong", "pair": pm[1]}
    ge = next(i for i in order if i not in FORCED3 and i not in ch and i != corrupt and plan[i]["cat"] == "gold" and by[i]["l2"] and SC.l2_requires_events(by[i]["l2"]))
    ch[ge] = {"from": "gold", "to": "empty"}
    return ch


def _mock_texts(items, plan, vm, changes=None):
    by = {x["id"]: x for x in items}
    ev, how = {}, {}
    for cid, p in plan.items():
        if p["cat"] in ("not_executed_tail", "format_invalid_twice", "no_response_twice"):
            continue
        c, lab = p["cat"], p.get("label")
        if changes and cid in changes:
            c, lab = changes[cid]["to"], changes[cid].get("label")
        ev[cid], how[cid] = mock_evidence(c, by[cid], vm, lab)
    return ev, how


def _responder(plan, ev, id_of_u):
    seen = {}

    def f(request, n):
        cid = id_of_u[SS._payload_of(request)["utterance"]]
        k = seen[cid] = seen.get(cid, 0) + 1
        cat = plan[cid]["cat"]
        if cat == "format_invalid_then_ok" and k == 1 or cat == "format_invalid_twice":
            return '{"evidence": [ {"type": "wish", '
        if cat == "no_response_twice":
            return ""
        if cat == "http_5xx_then_ok" and k == 1:
            raise IO.TransportError("http_5xx", "mock: HTTP 503", True, 503)
        if cat == "usage_missing":
            return {"text": IP16.mock_output(copy.deepcopy(ev[cid])), "usage_none": True}
        if cat == "not_executed_tail":
            raise AssertionError(f"not expected to be sent: {cid}")
        return IP16.mock_output(copy.deepcopy(ev[cid]))
    return f


def build_mock(name, items, plan, corrupt, ev, how, dsg, calls):
    d = MOCK_DIRS[name]
    lid = MOCK_LEDGER_ID[name]
    U_of = {c["call_key"]: SS._payload_of(c["request"])["utterance"] for c in calls}
    id_of_u = {v: k for k, v in U_of.items()}
    d.mkdir(parents=True, exist_ok=True)
    lp = d / "fake_ledger.jsonl"
    runs = {}
    for attempt_run in range(2):
        ledger = LC.Ledger(lp, {"pricing_per_1m": SS.PRICES})
        tr = SD.FakeChatTransport17(_responder(plan, ev, id_of_u))
        r = SD.Runner17(d, dict(dsg, run_id_for_ledger=lid), calls, tr, ledger, SS.env_fingerprint(lp, tr.name), "mock_constructed", lid, caps=dsg["caps"],
                        crash={("after_settle_before_journal", "D15-16", 1)} if attempt_run == 0 else None)
        try:
            s = r.run()
        except SD.SimKill as e:
            s = {"killed": str(e)[:120]}
        runs[f"run{attempt_run + 1}"] = {k: s.get(k) for k in ("killed", "stopped", "n_outputs", "resume")}
    lines = (d / "outputs.jsonl").read_text(encoding="utf-8").splitlines()
    new = []
    for ln in lines:
        row = json.loads(ln)
        if row["call_key"] == corrupt:
            row["final"] = "<<record corrupted on purpose (mock)>>"
        new.append(json.dumps(row, ensure_ascii=False))
    new.append('{"call_key": "D15-xx", "final": {"raw": "trunc')
    (d / "outputs.jsonl").write_text("\n".join(new) + "\n", encoding="utf-8")
    seal, seal_how = SD.seal_run(d, {"run_id": lid, "kind": "mock_constructed（評価側の模擬）"})
    (d / "design.json").write_text(json.dumps(dsg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return runs, seal, seal_how


def cmd_mock(a):
    with M.Unit("V17-2a_mock", files=FILES_B, impl_files=(IMPL_B,),
                implemented="評価側の模擬の応答（期待から作る。実LLM の応答ではない）を、実送信と同じ設計（design17.json）・Runner17・偽の送信口・模擬台帳で保存し、封をする") as u:
        t0 = time.time()
        crit, out = {}, {}
        exp = V.load(M.EXPECTED)
        items, pairs = exp["items"], exp["pairs"]
        vm = vmap17(items)
        inp, plan_in, hashes = SS.load_inputs()
        calls = SS.build_calls(inp, plan_in)
        dsg = json.loads(M.DESIGN17.read_text(encoding="utf-8"))
        if dsg["design_sha256"] != SS.make_design(calls, hashes)["design_sha256"]:
            raise SystemExit("固定した設計（design17.json）と今の送信本文・コードが違う")
        order, plan, corrupt = mock_plan3(items)
        changes = m3x_changes(items, order, plan, corrupt, pairs)
        man_p = MOCK_ROOT / "mock_manifest_v17.json"
        if man_p.exists():
            man = json.loads(man_p.read_text(encoding="utf-8"))
            out["created"] = "exists（作り直さない）"
        else:
            man = {"kind": "mock_saved_responses（評価側。期待から作った模擬で、実LLM の応答ではない）", "output_origin": "mock_constructed", "created_at": M.now(),
                   "design_sha256": dsg["design_sha256"], "design_path": M.rel_root(M.DESIGN17), "expected_sha256": V.file_sha(M.EXPECTED), "rule": MOCK_RULE3,
                   "composition_declared": COMPOSITION3, "forced": {k: list(v) for k, v in FORCED3.items()}, "plan_by_call": plan, "corrupted_record": corrupt, "m3x_changes": changes, "runs": {}}
            for name in ("M3", "M3x"):
                ev, how = _mock_texts(items, plan, vm, changes if name == "M3x" else None)
                runs, seal, seal_how = build_mock(name, items, plan, corrupt, ev, how, dsg, calls)
                man["runs"][name] = {"dir": M.rel_root(MOCK_DIRS[name]), "ledger_run_id": MOCK_LEDGER_ID[name], "runs": runs, "seal": seal["files_sha256"], "seal_how": seal_how,
                                     "how_built": how, "evidence_by_call": ev}
            man_p.write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            out["created"] = "new"
        cats = Counter(p["cat"] for p in man["plan_by_call"].values())
        decl = dict(COMPOSITION3)
        for c, _ in FORCED3.values():
            decl[c] = decl.get(c, 0) + 1
        decl["usage_missing"], decl["not_executed_tail"] = 1, 3
        crit["模擬の構成（位置ごとの種類・M3x の変更 5 件）を採点の前に保存し、種類の数が宣言どおり（固定 15・構成 41・usage の欠け 1・未実行 3）"] = dict(cats) == decl and len(man["m3x_changes"]) == 5
        for name, d in MOCK_DIRS.items():
            rows_ = [r_ for r_ in SD.rows(d / "outputs.jsonl") if isinstance(r_, dict) and r_.get("call_key", "").startswith("D15-") and r_.get("call_key") != "D15-xx"]
            st = json.loads((d / "stop_state.json").read_text(encoding="utf-8"))
            seal = json.loads((d / "run_seal.json").read_text(encoding="utf-8"))
            ran = man["runs"][name]["runs"]
            tail = [k for k, v in man["plan_by_call"].items() if v["cat"] == "not_executed_tail"]
            crit[f"{name}: 実送信と同じ経路の形（outputs・responses・journal・模擬台帳・予算・停止・run_manifest）で保存し、出所は mock_constructed（実LLM の成功に数えない）"] = \
                all((d / n).exists() for n in ("outputs.jsonl", "responses.jsonl", "journal.jsonl", "fake_ledger.jsonl", "budget.json", "stop_state.json", "run_manifest.json")) \
                and all(r_.get("output_origin") == "mock_constructed" and not r_.get("counted_as_llm_success") for r_ in rows_)
            crit[f"{name}: 1 回目は精算の保存の後・試行の記録の前で中断し、再開で予算の精算から復元（送り直さない）、課金不明 2 回で止まり末尾 3 件は未実行、封が保存と一致"] = \
                bool(ran["run1"]["killed"]) and (ran["run2"]["resume"] or {}).get("recovered_settle_from_budget") == 1 and st["reason"] == "billing_unknown_limit" \
                and not any(r_["call_key"] in tail for r_ in rows_) and all(V.file_sha(d / n) == h for n, h in seal["files_sha256"].items())
            out[name] = {"dir": M.rel_root(d), "stop": st["reason"], "n_rows": len(rows_), "runs": ran, "seal_files": sorted(seal["files_sha256"])}
        out["composition"] = dict(cats)
        out["m3x_changes"] = {k: {kk: vv for kk, vv in v.items()} for k, v in man["m3x_changes"].items()}
        out["how_built_counts"] = {n: dict(Counter(v.split(":")[0] for v in man["runs"][n]["how_built"].values())) for n in MOCK_DIRS}
        u.save("v2/v2a_mock.json", M.head("V17-2a", "mock_saved（評価側の模擬の応答の保存。送信 0 回）", files=FILES_B, results=out, criteria=crit, all_criteria_met=all(crit.values()),
                                          sec=round(time.time() - t0, 1), note="模擬の応答は期待（正解・変種）から作った。採点器・分類・分母の流れの確認に使い、抽出性能の値ではない。中身は evaluator_only/mock_saved/"))
        u.criteria = crit
        u.findings = [f"構成 {dict(cats)}", f"M3x の変更 {sorted(man['m3x_changes'])}"]
    M.show(crit)


# ==================================================================================== V17-2: 一括採点・変化の伝わり方・拒否と除外・型の頑健さ
def _copy_run(src, dst):
    shutil.copytree(src, dst)
    return Path(dst)


def _reseal(d):
    (Path(d) / "run_seal.json").unlink()
    SD.seal_run(d, {"run_id": "resealed-for-test"})


def _rewrite_rows(d, fn):
    p = Path(d) / "outputs.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    out = []
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            out.append(ln)
            continue
        res = fn(r)
        if res is None:
            continue
        for x in (res if isinstance(res, list) else [res]):
            out.append(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))
    p.write_text("\n".join(out) + "\n", encoding="utf-8")


def _item_sig(e):
    return {"class": e["class"], "L1_ok": (e.get("L1") or {}).get("ok"), "L1_err": sorted((e.get("L1") or {}).get("error_types") or []), "L1_reading": (e.get("L1") or {}).get("reading"),
            "L2_ok": (e.get("L2") or {}).get("ok"), "L3_ok": (e.get("L3") or {}).get("ok"), "evidence": json.dumps(e.get("evidence"), ensure_ascii=False, sort_keys=True)}


def proposal_history_check(items):
    """公開の入力の案の一覧（proposal_labels・base_proposal）と、変換で使う案の履歴（ctx17 の order と初期案）の一致。"""
    inp = V.load(M.INPUTS)
    C = M.ctx17()
    rows = []
    for it in inp["items"]:
        cx = C["cx"][it["base_proposal"]]
        conv = ["P000"] + list(cx["order"])
        rows.append({"id": it["id"], "base": it["base_proposal"], "public": it["proposal_labels"], "conversion": conv, "latest": cx.get("latest"),
                     "same": conv == it["proposal_labels"] and conv[-1] == it["base_proposal"]})
    return {"n": len(rows), "n_same": sum(r["same"] for r in rows), "mismatch": [r for r in rows if not r["same"]],
            "by_base": dict(Counter(f"{r['base']}: {'→'.join(r['conversion'])}" for r in rows))}


BAD_EVIDENCE = {"string_item": ["芝生"], "none_item": [None], "dict_not_list": {"type": "wish"}, "type_number": [{"type": 5, "span": "x"}],
                "comparison_string": [{"type": "importance_comparison", "span": "x", "comparison": "芝生>木"}], "proposal_ref_string": [{"type": "revise_request", "span": "x", "proposal_ref": "今の案"}],
                "restore_list": [{"type": "restore_request", "span": "x", "restore": ["P001"]}], "unresolved_string": [{"type": "wish", "span": "x", "item": "seats", "unresolved": "x"}]}


def type_robustness(items):
    by = {x["id"]: x for x in items}
    rows = []
    for cid in ("D15-01", "D15-14", "D15-30", "D15-47"):
        x = by[cid]
        for nm, ev in BAD_EVIDENCE.items():
            r = {"id": cid, "case": nm}
            for stage, fn in (("L1", lambda: SC.safe_call(SC.diagnose_l1, ev, x["readings"])), ("L2", lambda: SC.safe_call(M.l2_detail, ev, x)),
                              ("L3", lambda: SC.safe_call(M.l3_item, ev, x))):
                if stage == "L2" and not x["l2"] or stage == "L3" and not x["l3"]:
                    continue
                try:
                    res, er = fn()
                    r[stage] = {"raised": False, "error": (er or {}).get("type") if er else None, "ok": (res or {}).get("ok") if isinstance(res, dict) else None}
                except Exception as e:      # safe_call が例外を外へ出したら不合格
                    r[stage] = {"raised": True, "error": type(e).__name__}
            rows.append(r)
    return rows


def cmd_v2(a):
    with M.Unit("V17-2_batch", files=FILES_B, impl_files=(IMPL_B, "python-backend/analysis/spatial_step2_pw_v17.py"),
                implemented="batch_score（指定した run の L1〜L4・対・集計・分母・除外の理由・拒否）を M3・M3x に適用し、入力の変化の伝わり方・拒否と除外・型の頑健さを確かめる") as u:
        t0 = time.time()
        crit, out = {}, {}
        exp = V.load(M.EXPECTED)
        items, pairs = exp["items"], exp["pairs"]
        by = {x["id"]: x for x in items}
        man = json.loads((MOCK_ROOT / "mock_manifest_v17.json").read_text(encoding="utf-8"))
        plan, changes, corrupt = man["plan_by_call"], man["m3x_changes"], man["corrupted_record"]
        # --- 1 M3 の一括採点（遅い経路を含む）
        res3 = M.batch_score(MOCK_DIRS["M3"], "mock_constructed", M.DESIGN17, slow=True, procs=a.procs)
        if "refused" in res3:
            raise SystemExit(f"M3 が拒否された: {res3['refused']}")
        fixed = {"l4": {did: {k: v[k] for k in ("expected_interpretation", "empty_evidence")} for did, v in res3["l4"].items()}}
        res3x = M.batch_score(MOCK_DIRS["M3x"], "mock_constructed", M.DESIGN17, slow=True, procs=a.procs, fixed_paths=fixed)
        if "refused" in res3x:
            raise SystemExit(f"M3x が拒否された: {res3x['refused']}")
        for lab, res in (("M3", res3), ("M3x", res3x)):
            u.save(f"score/{lab}/score_summary.json", M.head("V17-2", f"batch_scoring（{lab}。評価側の模擬。送信 0 回）", files=FILES_B, results=res["summary"]))
            u.save_eval(f"score/{lab}/score_detail.json", M.strip_detail(res))
        s3, per3 = res3["summary"], res3["per"]
        # --- 2 分類・分母
        ev3 = man["runs"]["M3"]["evidence_by_call"]
        want_cls = {}
        for cid, p in plan.items():
            c = p["cat"]
            if cid == corrupt:
                want_cls[cid] = "record_corrupt"
            elif c == "not_executed_tail":
                want_cls[cid] = "not_executed"
            elif c == "format_invalid_twice":
                want_cls[cid] = "format_invalid"
            elif c == "no_response_twice":
                want_cls[cid] = "no_response"
            else:
                want_cls[cid] = SC.classify_raw17(IP16.mock_output(copy.deepcopy(ev3[cid])))[0]
        got_cls = {i: per3[i]["class"] for i in per3}
        out["classification"] = {"got": s3["classification"], "want": dict(Counter(want_cls.values())), "item_mismatch": {i: [want_cls[i], got_cls[i]] for i in want_cls if want_cls[i] != got_cls[i]}}
        crit["分類: 計画の 60 件の分類が模擬の構成から決まる分類と全て一致（正常・保留・正常な空・一部欠落・下位の欄の型不正・形式不正・応答なし・未実行・記録の破損を区別）"] = not out["classification"]["item_mismatch"] \
            and {"structured", "held", "normal_empty", "partial_missing", "subfield_type_invalid", "format_invalid", "no_response", "not_executed", "record_corrupt"} <= set(s3["classification"])
        den = s3["denominators"]
        crit["分母: 計画 60・実行 57・未実行 3・技術の失敗 3（形式不正・応答なし・記録の破損）・採点 54、除外の理由を残す、壊れた 1 行は発話に帰属させない"] = \
            den["planned"] == 60 and den["executed"] == 57 and den["not_executed"] == 3 and den["technical_failure"] == 3 and den["scored"] == 54 \
            and den["exclusion_reasons"] == {"not_executed": 3, "format_invalid": 1, "no_response": 1, "record_corrupt": 1} and s3["corrupt_lines_not_attributed"] == 1
        # --- 3 L1: 保存の経路を通した採点と、同じ根拠の直接の採点の一致
        mism = [i for i in per3 if per3[i]["scorable"] and SC.diagnose_l1(ev3[i], by[i]["readings"])["ok"] != per3[i]["L1"]["ok"]]
        crit["L1: 採点した 54 件全てで、保存・読み込みを通した判定が同じ根拠の直接の判定と一致し、二つの分母（採点 54・計画 60）で率を出す"] = not mism and s3["L1"]["denominator_scored"] == 54 \
            and s3["L1"]["denominator_planned"] == 60
        out["L1"] = {k: s3["L1"][k] for k in ("n_ok", "denominator_scored", "rate_scored", "denominator_planned", "rate_planned", "error_types")}
        out["L1_direct_mismatch"] = mism
        # --- 4 集計（出所・族・数値・優先の関係）
        tl = s3["L1"]
        crit["集計: 出所（新規 46・既存 14）・12 族・数値の有無・優先の関係ごとに計画数・採点数・L1 の合格を出し、計画数の合計が 60"] = \
            all(sum(v["n_planned"] for v in tl[k].values()) == 60 for k in ("by_source", "by_family12", "by_numeric", "by_priority_relation")) \
            and {k: v["n_planned"] for k, v in tl["by_source"].items()} == dict(Counter(x["source"] for x in items))
        out["tallies"] = {k: tl[k] for k in ("by_source", "by_family12", "by_numeric", "by_priority_relation")}
        # --- 5 L2: 定義どおりの 3 つの値と、イベントが必要／禁止だけの区別
        l2 = s3["L2"]
        n_req = sum(1 for i in per3 if per3[i].get("L2d") and per3[i]["L2d"]["requires_events"])
        crit["L2: R1 だけ・規則の補いを含む最終・規則を止めた再解釈（RULES_OFF）の 3 つを、イベントが必要な発話と禁止だけの発話に分けて数え、補いの結果（no_change・fixed・broke）を残す"] = \
            l2["requires_events"]["n"] == n_req and all(k in l2["requires_events"] for k in ("r1_only_ok", "final_ok", "rules_off_ok", "fill")) and "forbid_only" in l2
        out["L2"] = l2
        out["L2_definitions"] = {"R1_only": "構造化出力の由来（route R1）のイベントだけで L2 を判定", "final": "規則の補い（全文の規則など）を含む最終のイベントで判定",
                                 "RULES_OFF": M.RULES_OFF_NOTE, "fill": M.FILL_NOTE}
        # --- 6 対（14）・L3（30 と対照 4＋1）・L4（5）
        pr = s3["pairs"]
        crit["対: 14 対を全て載せ、片方が採点できない対は除外の理由つきで残す（P2 は D15-04・D15-05 が未実行）"] = pr["n"] + pr["n_excluded"] == 14 \
            and any(e.get("pair") == "P2" for e in pr["excluded"]) and all(e.get("why") for e in pr["excluded"])
        l3 = s3["L3"]
        crit["L3: 30 件を採点・除外・採点の例外に分け（合計 30）、対照 5 件（L3C16-1〜4・L3C17-5）は今の巡と新しい根拠のない次の巡を判定する"] = \
            l3["n"] + len(l3["excluded_ids"]) + len(l3["error_ids"]) == sum(1 for x in items if x["l3"]) == 30 and set(s3["L3_controls"]) == {c["id"] for c in exp["l3_controls"]} \
            and all(set(d.get("checks", {})) >= {"current", "next"} for d in s3["L3_controls"].values() if d.get("status") == "scored")
        l4 = s3["L4"]
        crit["L4: D15-01・09・23・30・36 で期待の解釈・対象の run・空の根拠を同じ人工の履歴で比べ、候補集合は同じ（D15-36 は対象の根拠が空なので空の経路と同じ選択）"] = \
            set(l4) == {"D15-01", "D15-09", "D15-23", "D15-30", "D15-36"} and all(v["compare"]["same_candidate_set"] for v in l4.values()) \
            and l4["D15-36"]["compare"].get("target_same_choice_as_empty") is True
        out["pairs"], out["L3"], out["L3_controls"], out["L4"] = pr, l3, s3["L3_controls"], l4
        # --- 7 失敗の分類・技術の失敗の後の規則の補い・型の不正で止まらない
        crit["失敗の分類（事前登録の区分）を発話ごとに残し、技術の失敗の後の規則の補いは抽出の成功に数えない、型の不正の行があっても残りを採点する"] = \
            len(s3["failure_by_item"]) == 60 and s3["rule_fill_after_failure"]["counted_as_extraction_success"] == 0 \
            and all(per3[i]["class"] == "subfield_type_invalid" and "L1" in per3[i] for i in per3 if plan[i]["cat"].startswith("sub_"))
        out["failure_categories"] = s3["failure_categories"]
        out["scoring_errors"] = {i: [e.get("stage") for e in v] for i, v in s3["scoring_errors"].items()}
        # --- 8 公開の案の履歴と、変換で使う案の一致
        ph = proposal_history_check(items)
        crit["公開の入力の案の一覧（P000〜基準の案）と、変換で使う案の履歴（初期案＋order）が 60 件全てで一致"] = ph["n"] == ph["n_same"] == 60
        out["proposal_history"] = ph
        # --- 9 M3 → M3x: 変えた 5 件だけが変わり、その影響が対・L3 の対照・L4 に伝わる
        per3x = res3x["per"]
        diff_items = sorted(i for i in per3 if _item_sig(per3[i]) != _item_sig(per3x[i]))
        pair_by = {r["pair_id"]: r for r in res3["pairs"]["rows"]}
        pair_byx = {r["pair_id"]: r for r in res3x["pairs"]["rows"]}
        diff_pairs = sorted(k for k in set(pair_by) | set(pair_byx) if (pair_by.get(k) or {}).get("ok") != (pair_byx.get(k) or {}).get("ok"))
        l4x = res3x["summary"]["L4"]
        diff_l4 = sorted(d for d in l4 if l4[d]["category"] != l4x[d]["category"] or l4[d]["compare"] != l4x[d]["compare"])
        l3cx = res3x["summary"]["L3_controls"]
        diff_l3c = sorted(c for c in s3["L3_controls"] if s3["L3_controls"][c].get("ok") != l3cx[c].get("ok") or s3["L3_controls"][c].get("checks") != l3cx[c].get("checks"))
        pm = next(k for k, v in changes.items() if v.get("pair"))
        pairs_of_changed = sorted({p["pair_id"] for p in pairs if p["a"] in changes or p["b"] in changes})
        l3c_of_changed = sorted(c["id"] for c in exp["l3_controls"] if c["item_id"] in changes)
        l3c_rows = {c: {"item": next(x["item_id"] for x in exp["l3_controls"] if x["id"] == c), "evidence_changed": per3[next(x["item_id"] for x in exp["l3_controls"] if x["id"] == c)].get("evidence") != per3x[next(x["item_id"] for x in exp["l3_controls"] if x["id"] == c)].get("evidence"),
                        "ok": [s3["L3_controls"][c].get("ok"), l3cx[c].get("ok")], "views_changed": res3["l3_controls"][c].get("views") != res3x["l3_controls"][c].get("views")} for c in l3c_of_changed}
        out["m3_vs_m3x"] = {"changed_declared": sorted(changes), "changed_items": diff_items, "changed_pairs": diff_pairs, "pairs_containing_changed_items": pairs_of_changed,
                            "changed_L4": diff_l4, "changed_L3_controls": diff_l3c, "L3_controls_of_changed_items": l3c_rows,
                            "item_changes": {i: {"M3": {k: v for k, v in _item_sig(per3[i]).items() if k != "evidence"}, "M3x": {k: v for k, v in _item_sig(per3x[i]).items() if k != "evidence"}} for i in diff_items},
                            "L1_n_ok": [s3["L1"]["n_ok"], res3x["summary"]["L1"]["n_ok"]], "fixed_paths_reused": "L4 の期待の解釈・空の根拠の経路は M3 の結果を再利用（run に依存しない）",
                            "note": "L3 の対照・対・L4 は、変えた発話の根拠で計算し直したうえで、判定が変わるかどうかは結果として報告する（変わらないこと自体が所見）"}
        crit["入力の変化の伝わり方: M3x で変えた 5 件だけが発話の結果で変わり、変わった対は変えた発話を含む対だけ（変えた対を含む）、L4 は D15-30 だけ、L3 の対照は変えた発話のものだけを新しい根拠で計算し直す"] = \
            diff_items == sorted(changes) and diff_l4 == ["D15-30"] and changes[pm]["pair"] in diff_pairs and set(diff_pairs) <= set(pairs_of_changed) \
            and set(diff_l3c) <= set(l3c_of_changed) and all(r["evidence_changed"] for r in l3c_rows.values())
        # --- 10 拒否（run 全体）と除外（その発話だけ）: 一時の写しで確かめる（元の M3 は変えない）
        sha_before = {n: V.file_sha(MOCK_DIRS["M3"] / n) for n in os.listdir(MOCK_DIRS["M3"]) if (MOCK_DIRS["M3"] / n).is_file()}
        ref = {}
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)

            def fresh(nm):
                return _copy_run(MOCK_DIRS["M3"], td / nm)

            def fast(d, source="mock_constructed", design=M.DESIGN17, expected=M.EXPECTED):
                r = M.batch_score(d, source, design, expected_path=expected, slow=False)
                return r
            ref["source_mismatch"] = fast(fresh("src"), source="real_llm")
            d = fresh("seal_missing")
            (d / "run_seal.json").unlink()
            ref["seal_missing"] = fast(d)
            d = fresh("changed_after_seal")
            with open(d / "responses.jsonl", "a", encoding="utf-8") as f:
                f.write("{}\n")
            ref["changed_after_seal"] = fast(d)
            d = fresh("manifest_missing")
            (d / "run_manifest.json").unlink()
            ref["manifest_missing"] = fast(d)
            d = fresh("mixed_rows")
            _rewrite_rows(d, lambda r: [r, dict(r, call_id="pw-v17-other-run:" + r["call_key"])] if r.get("call_key") == "D15-01" else r)
            _reseal(d)
            ref["mixed_rows_resealed"] = fast(d)
            ref["design_mismatch"] = fast(fresh("design"), design=M.PROT16 / "send" / "design16.json")
            ep = td / "expected_changed.json"
            ee = copy.deepcopy(exp)
            ee["items"][0]["note"] = (ee["items"][0].get("note") or "") + " changed"
            ep.write_text(json.dumps(ee, ensure_ascii=False), encoding="utf-8")
            ref["expected_mismatch"] = fast(fresh("expected"), expected=ep)
            m2 = M.OUT16 / "runs/pw-v16-20261221a/evaluator_only/mock_saved/M2"
            ref["v16_run_M2"] = fast(_copy_run(m2, td / "m2")) if m2.exists() else {"refused": ["(M2 なし)"]}
            refused = {k: v.get("refused") for k, v in ref.items()}
            # 除外（その発話だけ）
            exc = {}
            d = fresh("dup")
            _rewrite_rows(d, lambda r: [r, r] if r.get("call_key") == "D15-01" else r)
            _reseal(d)
            exc["duplicate_row"] = fast(d)
            d = fresh("hash_missing")
            _rewrite_rows(d, lambda r: {k: v for k, v in r.items() if k != "request_sha256"} if r.get("call_key") == "D15-02" else r)
            _reseal(d)
            exc["hash_missing"] = fast(d)
            d = fresh("hash_mismatch")
            _rewrite_rows(d, lambda r: dict(r, request_sha256="0" * 64) if r.get("call_key") == "D15-03" else r)
            _reseal(d)
            exc["hash_mismatch"] = fast(d)
            # 型の不正（応答の本文の中の型）: 3 件の final.raw を書き換えて封をし直す
            weird = {"D15-01": json.dumps({"evidence": ["芝生"]}, ensure_ascii=False), "D15-02": json.dumps({"evidence": [{"type": "wish", "span": "x", "scope": ["中央"], "quantity": "2台"}]}, ensure_ascii=False),
                     "D15-03": json.dumps({"evidence": {"type": "wish"}}, ensure_ascii=False)}
            d = fresh("weird_types")
            _rewrite_rows(d, lambda r: dict(r, final=dict(r["final"], raw=weird[r["call_key"]])) if r.get("call_key") in weird and isinstance(r.get("final"), dict) else r)
            _reseal(d)
            exc["weird_types"] = fast(d)
        exc_view = {}
        for k, r in exc.items():
            if "refused" in r:
                exc_view[k] = {"refused": r["refused"]}
                continue
            pe = r["per"]
            exc_view[k] = {"classes": {i: pe[i]["class"] for i in ("D15-01", "D15-02", "D15-03")}, "n_scored": r["summary"]["denominators"]["scored"], "n_entries": len(pe),
                           "errors": {i: [e.get("stage") for e in v] for i, v in r["summary"]["scoring_errors"].items()},
                           "others_same_as_M3": all(_item_sig(pe[i]) == _item_sig(per3[i]) for i in pe if i not in ("D15-01", "D15-02", "D15-03"))}
        sha_after = {n: V.file_sha(MOCK_DIRS["M3"] / n) for n in sha_before}
        out["refusals"] = refused
        out["exclusions"] = exc_view
        crit["拒否: 出所の違い・封なし・封の後の変更・run_manifest なし・別の run の行の混入（封をし直しても）・設計の違い・期待の違い・v16 の run（M2）を、採点の前に理由つきで拒否する"] = \
            all(refused[k] for k in refused)
        crit["除外: 重複行・ハッシュの欠け・不一致はその発話だけを除外の理由つきで外し、ほかの発話の結果は M3 と同じ。元の M3 のファイルは変わらない"] = \
            exc_view["duplicate_row"]["classes"]["D15-01"] == "duplicate_rows" and exc_view["hash_missing"]["classes"]["D15-02"] == "hash_missing" \
            and exc_view["hash_mismatch"]["classes"]["D15-03"] == "record_corrupt" and all(exc_view[k]["others_same_as_M3"] for k in ("duplicate_row", "hash_missing", "hash_mismatch")) \
            and sha_before == sha_after
        crit["型の頑健さ: 応答の本文の型が崩れた 3 件（根拠が文字列・範囲が配列で数量が文字列・根拠が辞書）でも 60 件全ての結果を返し、ほかの発話の結果は M3 と同じ"] = \
            exc_view["weird_types"]["n_entries"] == 60 and exc_view["weird_types"]["others_same_as_M3"]
        tr = type_robustness(items)
        out["type_robustness_direct"] = tr
        crit["型の頑健さ: 不正な形の根拠 8 種 × 4 発話を L1・L2・L3 の採点に直接渡しても例外を外へ出さない（結果か誤りの記録を返す）"] = \
            all(not v["raised"] for r in tr for s, v in r.items() if s in ("L1", "L2", "L3"))
        out["records_separated"] = {"mock_responses": M.rel_root(MOCK_ROOT), "artificial_history": "L3 の対照・L4 の人工の履歴は採点のコード（spatial_step2_pw_v17.py の L4_HIST_TEXT・diag17 の l3_controls）に定義し、run の記録に混ぜない",
                                    "real_responses": "v17/runs/pw-i16-…（実送信の run。開発版の run とは別のディレクトリ）"}
        u.save("v2/v2_batch.json", M.head("V17-2", "batch_scoring_checks（M3・M3x。評価側の模擬。送信 0 回）", files=FILES_B, results=out, criteria=crit, all_criteria_met=all(crit.values()),
                                          sec=round(time.time() - t0, 1), note="模擬の応答は期待から作ったので、値は採点器の流れの確認で抽出性能ではない"))
        u.criteria = crit
        u.findings = [f"M3: 分類 {s3['classification']}・L1 {s3['L1']['n_ok']}/{s3['L1']['denominator_scored']}", f"M3→M3x の変化: 発話 {diff_items}・対 {diff_pairs}・L4 {diff_l4}・L3 の対照 {diff_l3c}"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("classification", "m3_vs_m3x")}, ensure_ascii=False, default=str)[:3000])


# ==================================================================================== V17-3: v16 の 5 変種の切り分け・D15-30 の候補の芝生の広さ（事後の補足）
PH16_5 = [("D15-28", "item が null"), ("D15-43", "持続の希望（wish）"), ("D15-45", "seats と範囲 relation（木の近く）"), ("D15-45", "op_request（今回の操作）"), ("D15-49", "今の案への修正の依頼（席）")]
V16_RUN = M.OUT16 / "runs/pw-v16-20261221a"


def _record_task(args):
    """根拠 1 件を人工の 1 巡で記録まで通し、記録（希望の鍵・範囲・関係）と重みを返す。"""
    vid, text, ev = args
    rec, log, spec, env = K.run_dialogue15([("round1", "Z", text, copy.deepcopy(ev))], ["Z"], max_proposals=2, modes=("B",), output_origin="artificial")
    rr = rec["rounds"][0]
    ra = rr["records_after"]["Z"]
    wishes = ra.get("wishes") or {}
    return vid, {"active_wish_keys": ra.get("active_wish_keys"), "op_goals": ra.get("op_goals"), "wish_relations": {k: (v or {}).get("relation") if isinstance(v, dict) else None for k, v in wishes.items()},
                 "weights_B": ((rr["selection"]["B"].get("weights") or {}).get("Z")), "record_changes": [{"kind": x.get("kind"), "class": x.get("class"), "item": (x.get("target") or {}).get("item")}
                                                                                                     for x in rr.get("record_changes") or []]}


def classify_ph5(vid, d17, rec, gold_rec):
    """失敗の切り分け: 意味の欠落（L1 で落ちる）・変換の形式（変換器がその形を受けない）・適用（変換はしたが記録・重みで使われない）・採点の条件（L2 の期待がその形を認めない）。"""
    ev = [e for e in d17["events"]]
    kinds = [e.get("kind") for e in ev]
    if not d17["L1_ok"]:
        return "meaning_loss", "v17 の L1 で意味が足りない"
    if not ev:
        return "conversion_format", "変換の結果のイベントが 0 件（その形の根拠を変換器が受けず、確認の依頼にもならずに落ちる）"
    if kinds and all(k in ("clarification", "unsupported") for k in kinds):
        return "conversion_format", f"変換の結果が {sorted(set(kinds))} だけ（その形を変換器が表現できない）"
    if kinds and all(k == "plan_reaction" for k in kinds):
        return "conversion_format", "変換の結果が案への反応だけで、根拠の項目（席）の情報が落ちる"
    rel = [((e.get("target") or {}).get("relation")) for e in ev if (e.get("target") or {}).get("relation")]
    if rel:
        # 事後の訂正（v3 の最初の出力の説明文は「記録で関係が捨てられる」と書いたが、記録の値と違った。説明は記録の値から作る）
        kept = sorted(k for k, v in (rec.get("wish_relations") or {}).items() if v)
        active = rec.get("active_wish_keys") or []
        w = rec.get("weights_B") or {}
        state = (f"記録には関係つきの希望 {kept} が残るが、有効な希望（active）は {active}、重みは {w}" if kept else "記録に関係つきの希望がない")
        return "applicability_and_scoring_condition", (f"イベントは関係 {rel} を持つ。{state}（選択に使われない）。"
                                                       "L2 の期待は木の近くの席の項目（seats_near_any_tree・rest_seats）だけを認め、この形を認めない")
    return "other", "既定の区分に当たらない"


def lawn_scan_d1530():
    """D15-30 の期待の解釈の L4（v16 と同じ人工の履歴）で、round1 の CS0 の候補を全て取り出し、芝生の広さ（敷地）を数える。"""
    captured = {}
    orig = EN13.provider13

    def wrapped(budget=None, log=None, typed_only=None):
        inner = orig(budget=budget, log=log, typed_only=typed_only)

        def fn(base_id, next_id, base_state, cx, named_ids=()):
            cands, stat = inner(base_id, next_id, base_state, cx, named_ids)
            captured.setdefault(next_id, []).append({"base": base_id, "cands": cands, "stat": stat})
            return cands, stat
        return fn
    EN13.provider13 = wrapped
    try:
        x = next(x for x in V.load(M.EXPECTED)["items"] if x["id"] == "D15-30")
        did, path, r = M._l4_task(("D15-30", "expected_interpretation", x["text"], x["gold"]))
    finally:
        EN13.provider13 = orig
    tgt = None
    for nid, lst in captured.items():
        for c in lst:
            if c["stat"].get("set_hash") == r["candidates"]["set_hash"]:
                tgt = c
    vals = [(c.get("cand_id") or c.get("id"), (c.get("features") or {}).get("lawn_area"), c.get("ops_text") or c.get("ops")) for c in tgt["cands"]]
    lawn = [v for _, v, _ in vals if isinstance(v, (int, float))]
    thr = 727.5
    mx = max(lawn) if lawn else None
    top = sorted([v for v in vals if isinstance(v[1], (int, float))], key=lambda t: -t[1])[:5]
    chosen = r.get("chosen")
    ch_l = next((v for cid, v, _ in vals if cid == chosen), None)
    return {"set_hash": tgt["stat"].get("set_hash"), "n_candidates": len(tgt["cands"]), "n_with_lawn_value": len(lawn), "threshold_m2": thr,
            "n_lawn_gt_threshold": sum(1 for v in lawn if v > thr + 1e-9), "n_lawn_eq_threshold": sum(1 for v in lawn if abs(v - thr) < 1e-9), "max_lawn_m2": mx,
            "top5": [{"cand": c, "lawn_m2": v, "ops": str(o)[:120]} for c, v, o in top], "chosen": chosen, "chosen_lawn_m2": ch_l, "chosen_ops": r.get("ops_text"),
            "conditions_at_choice": r.get("conditions_at_choice"), "weights_B": r.get("weights_B"),
            "lawn_definition": "候補の features の lawn_area（敷地全体の有効な芝生の面積 m²。D15-30 の操作の目標の条件 gt … site … 727.5 と同じ量）"}


def cmd_v3(a):
    from multiprocessing import Pool
    with M.Unit("V17-3_followup", files=FILES_B, impl_files=(IMPL_B,),
                implemented="v16 の L1 許容・L2 不合格の 5 変種を、意味の欠落・変換の形式・適用・採点の条件に切り分け、D15-30 の CS0 の候補の芝生の広さを数える（事後の補足。開始条件ではない）") as u:
        t0 = time.time()
        crit, out = {}, {}
        det16 = V.load(V16_RUN / "evaluator_only/v1/v1_spec_changes_detail.json")
        lv16 = V.load(V16_RUN / "v2/v2_levels.rerun1.json")["results"]["posthoc_PH16_5_alternatives_L2"]
        vs = [v for v in det16["variants"] if (v["id"], v["label"]) in set(PH16_5)]
        exp = V.load(M.EXPECTED)
        by = {x["id"]: x for x in exp["items"]}
        e16 = {x["id"]: x for x in V.load(M.EVAL_PROT16 / "diag16_expected.json")["items"]}
        tasks = [(f"{v['id']}|{v['label']}", by[v["id"]]["text"], v["evidence"]) for v in vs] + [(f"{i}|gold", by[i]["text"], by[i]["gold"]) for i in sorted({v["id"] for v in vs})]
        with Pool(min(a.procs, len(tasks))) as pool:
            recs = dict(pool.map(_record_task, tasks, chunksize=1))
        rows = []
        for v in vs:
            x = by[v["id"]]
            d1 = SC.diagnose_l1(v["evidence"], x["readings"])
            ctxs = {}
            for ctx in ("public_history", "empty_v16"):
                l2 = M.l2_detail(v["evidence"], x, context=ctx)
                ctxs[ctx] = {"final_ok": l2["final_ok"], "r1_only_ok": l2["r1_only_ok"], "rules_off_ok": l2["rules_off_ok"], "routes": l2["routes"], "n_events": l2["n_events"],
                             "events": [{k: e.get(k) for k in ("kind", "target", "direction")} for e in l2["events"]], "detail": l2["final_detail"]}
            d17 = {"L1_ok": d1["ok"], "events": ctxs["public_history"]["events"]}
            rec, grec = recs[f"{v['id']}|{v['label']}"], recs[f"{v['id']}|gold"]
            cat, why = classify_ph5(v["id"], d17, rec, grec)
            rows.append({"id": v["id"], "label16": v["label"], "kind": v["kind"], "L1_v17": {"ok": d1["ok"], "reading": d1["reading"]}, "L2_expectation_same_as_v16": x["l2"] == e16[v["id"]]["l2"],
                         "L2": ctxs, "record_variant": rec, "record_gold": grec, "category": cat, "why": why})
        out["variants"] = rows
        out["by_category"] = dict(Counter(r["category"] for r in rows))
        out["v16_record"] = lv16
        crit["v16 の記録（PH16-5）の 5 変種を全て取り出し、v17 でも L1 は許容（意味は保たれる）"] = len(rows) == 5 and all(r["L1_v17"]["ok"] for r in rows)
        crit["5 変種の L2 は v17 の変換の文脈（公開の案の履歴）でも v16 の文脈でも不合格で、文脈の修正（C17-8）では変わらない"] = \
            all(not r["L2"]["public_history"]["final_ok"] and not r["L2"]["empty_v16"]["final_ok"] for r in rows)
        crit["各変種を、意味の欠落・変換の形式・適用・採点の条件のどれか（または組）に分け、根拠（イベント・記録・L2 の詳細）を残す"] = all(r["category"] != "other" for r in rows)
        # D15-30
        scan = lawn_scan_d1530()
        out["D15_30_lawn_scan"] = scan
        crit["D15-30: v16 と同じ CS0（4,649 件・9feb12256caf3833）を取り出し、芝生の広さが 727.5 m² を超える候補の数・最大・選ばれた候補を報告する"] = \
            scan["n_candidates"] == 4649 and str(scan["set_hash"]).startswith("9feb12256caf3833") and scan["max_lawn_m2"] is not None
        out["note"] = "事後の補足（開始条件ではない）。候補の生成の拡張・選び直し・ベイズ・集約・選択の規則の変更はしていない"
        u.save("v3/v3_followup.json", M.head("V17-3", "followup（v16 の 5 変種の切り分け・D15-30 の候補の芝生の広さ。送信 0 回）", files=FILES_B, results={k: v for k, v in out.items() if k != "variants"} | {
            "variants": [{k: r[k] for k in ("id", "label16", "kind", "L1_v17", "L2_expectation_same_as_v16", "category", "why")} | {"L2_ok": {c: r["L2"][c]["final_ok"] for c in r["L2"]}} for r in rows]},
            criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.save_eval("v3/v3_followup_detail.json", {"variants": rows})
        u.criteria = crit
        u.findings = [f"5 変種の区分 {out['by_category']}", f"D15-30: 候補 {scan['n_candidates']}・727.5 超 {scan['n_lawn_gt_threshold']}・最大 {scan['max_lawn_m2']}・選択 {scan['chosen']}（{scan['chosen_lawn_m2']}）"]
    M.show(crit)
    print(json.dumps(out["by_category"], ensure_ascii=False), json.dumps({k: scan[k] for k in ("n_candidates", "n_lawn_gt_threshold", "n_lawn_eq_threshold", "max_lawn_m2", "chosen", "chosen_lawn_m2")}, ensure_ascii=False))


COMMANDS = {"mock": cmd_mock, "v2": cmd_v2, "v3": cmd_v3}


# ==================================================================================== V17-5: U10（生の走査・判断・区分ごとの負例と正常例・書いた後の再走査）
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402

OUT17, PROT, PROT16 = M.OUT17, M.PROT, M.PROT16
REAL_RUN_ID = "pw-i16-20261221a"
REAL_RUN_DIR = OUT17 / "runs" / REAL_RUN_ID
DOCS17 = ("doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md",
          "doc/research/spatial_consensus/experiments.md", "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md", "doc/thesis_draft/sc_ch5_evaluation_method.md",
          "doc/thesis_draft/sc_ch6_discussion.md")
RESULTS_DOC = "doc/research/spatial_consensus/step2_v2/pref_weights/v17/results_v17_2026-12-21.md"
EV_WORDS = ["read" + "ings", "\"gold\"", "expect" + "_id", "EXP" + "15-", "EXP" + "16-", "EXP" + "17-", "must" + "_change", "should" + "_keep", "diag17" + "_expected", "diag16" + "_expected", "evaluator" + "_only"]


def v17_code_files():
    return sorted((HERE.parent / "plaza_backend" / "consensus_w17").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v17*.py"))


def u10_scope(include_real=False, docs=False):
    """走査の範囲（生の走査）。評価側の保存先（evaluator_only）は除く。"""
    mk_ = M.markers()
    scans = {"v17_dev_run": U16.raw_scan(RUN17, mk_, exclude_parts=("evaluator_only",)),
             "v17_protocol_and_results": U16.raw_scan(OUT17, mk_, exclude_parts=("evaluator_only", "runs"),
                                                      extra_files=[ROOT / p_ for p_ in (DOCS17 + (RESULTS_DOC,)) if docs and (ROOT / p_).exists()])}
    if include_real and REAL_RUN_DIR.exists():
        scans["v17_real_run"] = U16.raw_scan(REAL_RUN_DIR, mk_, exclude_parts=("evaluator_only",))
    return mk_, scans


def body_scan(mk_):
    inp, plan, hashes = SS.load_inputs()
    calls = SS.build_calls(inp, plan)
    hits = {c["call_key"]: sorted(U10.scan_text(json.dumps(c["request"], ensure_ascii=False), mk_)) for c in calls}
    ev = {c["call_key"]: [i for i, w in enumerate(EV_WORDS) if w in json.dumps(c["request"], ensure_ascii=False)] for c in calls}
    return calls, hits, ev


def code_checks():
    names, chits, net = U16.code_scan(v17_code_files())
    env_pat = re.compile("|".join([r"os\." + r"environ\[[\"'](?!PLAZA_)", r"getenv\([\"'](?!PLAZA_)", "load_" + "dotenv", r"[\"']\." + r"env[\"']"]))
    reads_env = [f_.name for f_ in v17_code_files() if env_pat.search(f_.read_text(encoding="utf-8"))]
    real_tr = re.compile("|".join(["ApprovalGated" + "ChatTransport\\(", r"\bOpen" + r"AI\(", r"llm_client\.(?:chat|complete|create_client)\("]))
    real_tr_files = [f_.name for f_ in v17_code_files() if f_.name != "spatial_step2_pw_v17_send.py" and real_tr.search(f_.read_text(encoding="utf-8"))]
    old_imports = {f_.name: sorted(set(re.findall(r"import (spatial_step2_pw_v1[0-6][a-z_]*)", f_.read_text(encoding="utf-8")))) for f_ in v17_code_files()}
    return {"files": names, "hits": chits, "network_imports": net, "reads_env_or_dotenv": reads_env, "real_transport_outside_send_script": real_tr_files,
            "send_script_imports_old_analysis": old_imports.get("spatial_step2_pw_v17_send.py", [])}


def cmd_u10(a):
    with M.Unit("V17-5_fix", files=FILES_B, impl_files=(IMPL_B,), implemented="U10 の最終走査（v17 の run・条件書・送信本文 60 件・コード・区分ごとの負例と正常例）と、書いた後の再走査") as u:
        t0 = time.time()
        crit = {}
        mk_, scans = u10_scope()
        neg = U10.negative_selftest(mk_)
        calls, body_hits, body_ev = body_scan(mk_)
        cc = code_checks()
        raw = {"run_id": M.RUN_ID, "kind": "u10_raw_scan（生の走査。目印の文字列は含めない。判断は u10_adjudication）", "saved_at": M.now(), "n_markers": len(mk_),
               "scans": {k: {kk: v[kk] for kk in ("n_files_scanned", "n_hits", "excluded_parts")} | {"files_with_hits": [M.rel_root(x) for x in v["files_with_hits"]],
                                                                                                    "hits": [dict(h, path=M.rel_root(h["path"])) for h in v["hits"]]} for k, v in scans.items()},
               "final_send_bodies": {"n": len(calls), "n_with_marker": sum(1 for v in body_hits.values() if v), "n_with_evaluator_words": sum(1 for v in body_ev.values() if v),
                                     "request_sha256_list_sha": SD.sha_obj([c["request_sha256"] for c in calls])},
               "code": {"files": cc["files"], "hits": cc["hits"], "network_imports": cc["network_imports"]}}
        p_raw = u.save("verification/u10_raw_scan.json", raw)
        adj = {k: U16.adjudicate(v["hits"], []) for k, v in scans.items()}
        adjc = U16.adjudicate_code(cc["hits"], [])
        s1 = RUN17 / "send_fake" / "S1_mixed"
        samples = {"send_body": ("request.json", json.dumps(calls[0]["request"], ensure_ascii=False)),
                   "input_source": ("diag16_inputs.json", M.INPUTS.read_text(encoding="utf-8")),
                   "saved_response": ("responses.jsonl", (s1 / "responses.jsonl").read_text(encoding="utf-8").splitlines()[0] + "\n"),
                   "progress": ("progress.json", M.PROGRESS.read_text(encoding="utf-8")),
                   "exception": ("error.json", json.dumps({"unit": "V17-x", "error": "LedgerAttributionStop: unexplained ledger row after the baseline"}, ensure_ascii=False)),
                   "resume_record": ("RESUME.md", (RUN17 / "RESUME.md").read_text(encoding="utf-8")),
                   "check_record": ("v4_send_fake.json", (RUN17 / "v4" / "v4_send_fake.json").read_text(encoding="utf-8"))}
        cat = U16.category_selftest(mk_, samples)
        allowed_net = {"spatial_step2_pw_v17_send.py", "spatial_step2_pw_v17.py", "spatial_step2_pw_v17_b.py", "send17.py"}
        led = SS.real_ledger_path()
        st0 = V.load(PROT / "start_state_pw_v17.json")
        crit["負例で走査が止まる（u10_15 の形式を全て検出・目印のない対照は検出しない）"] = neg["ok"]
        crit["区分ごとの負例は検出し、正常例は検出しない（送信本文・入力の材料・保存した応答・進捗・例外・再開の記録・検査記録）"] = cat["ok"]
        crit["v17 の開発版の run（出力・進捗・再開の記述・検査記録・偽の送信の記録。評価側の保存先を除く）に目印がない（未知の一致 0）"] = not adj["v17_dev_run"]["unknown"]
        crit["v17 の条件書（設計・送信本文・公開の入力の参照）・結果の保存先（評価側を除く）に目印がない"] = not adj["v17_protocol_and_results"]["unknown"]
        crit["最終の送信本文（60 件）に目印・評価側の語がない"] = raw["final_send_bodies"]["n_with_marker"] == 0 and raw["final_send_bodies"]["n_with_evaluator_words"] == 0
        crit["v17 のコードに秘密情報・本人の資料の語の文字列がない（既知の一致の登録なし）"] = not adjc["unknown"]
        crit["v17 のコードは dotenv のファイル・鍵の環境変数を読まない"] = not cc["reads_env_or_dotenv"]
        crit["LLM・通信のモジュールを読み込むのは v17 の送信の経路と、模擬台帳・偽の送信口だけを使う v17 の評価側のスクリプト"] = set(cc["network_imports"]) <= allowed_net
        crit["実際の送信口（承認つきの送信口・OpenAI の客体・llm_client の送信の関数）を作るのは v17 の送信のスクリプトだけ"] = not cc["real_transport_outside_send_script"]
        crit["v17 の送信のスクリプトは旧版の分析スクリプトを読み込まない"] = not cc["send_script_imports_old_analysis"]
        crit["API の台帳が開始時と同じ（研究 API 0 回）"] = V.file_sha(led) == st0["ledger"]["sha256"]
        adjr = {"run_id": M.RUN_ID, "kind": "u10_adjudication（生の走査に対する判断。件数・位置・安全な識別子だけ）", "saved_at": M.now(), "raw_scan": M.rel_root(p_raw),
                "negative_selftest": {"ok": neg["ok"], "n_forms": neg["n_forms"]}, "category_selftest": cat,
                "scans": {k: {"known": len(v["known"]), "unknown": v["unknown"]} for k, v in adj.items()}, "code": {"known": adjc["known"], "unknown": adjc["unknown"]} | {k: cc[k] for k in (
                    "network_imports", "reads_env_or_dotenv", "real_transport_outside_send_script", "send_script_imports_old_analysis")},
                "criteria": crit, "go_no_go": "go（U10 の条件は満たす。実送信は承認記録・最終条件とあわせて判断）" if all(crit.values()) else "no-go（未知の一致・条件の不成立あり。送信の前に止める）"}
        p_adj = u.save("verification/u10_adjudication.json", adjr)
        u.save_eval("u10/u10_v17_detail.json", {"markers": mk_, "hits": {k: v["hits"] for k, v in scans.items()}, "body_hits": {k: v for k, v in body_hits.items() if v},
                                                "body_ev": {k: v for k, v in body_ev.items() if v}, "code_hits": cc["hits"]})
        mk2, scans2 = u10_scope()
        adj2 = {k: U16.adjudicate(v["hits"], []) for k, v in scans2.items()}
        resc = {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（検査記録を書いた後の再走査）", "saved_at": M.now(), "after": [M.rel_root(p_raw), M.rel_root(p_adj)],
                "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj2[k]["unknown"]} for k, v in scans2.items()},
                "ok": all(not v["unknown"] for v in adj2.values())}
        u.save("verification/u10_rescan_after_write.json", resc)
        crit["検査記録を書いた後の再走査でも目印がない（結果を保存）"] = resc["ok"]
        u.criteria = crit
        u.findings = [f"走査: " + "・".join(f"{k} {v['n_files_scanned']} ファイル・検出 {v['n_hits']}" for k, v in scans.items()), f"判断: {adjr['go_no_go']}"]
    M.show(crit)
    print(json.dumps({k: v["n_hits"] for k, v in scans.items()}, ensure_ascii=False), json.dumps(cc["network_imports"], ensure_ascii=False, default=str)[:600])


# ==================================================================================== V17-5: 最終条件（実応答を見る前に固定）
def cmd_final(a):
    """実送信の最終条件を一度だけ書く（protocol/final_conditions_v17.json）。U10・見積り・無送信の確認の後、承認記録の前に作る。"""
    dsg = json.loads(M.DESIGN17.read_text(encoding="utf-8"))
    inp, plan, hashes = SS.load_inputs()
    calls = SS.build_calls(inp, plan)
    if dsg["design_sha256"] != SS.make_design(calls, hashes)["design_sha256"]:
        raise SystemExit("固定した設計と今の送信本文・コードが違う")
    est = V.load(RUN17 / "v5" / "v5_estimate.json")
    prog = M.progress_load()
    need = ["V17-1_spec", "V17-4_send", "V17-2a_mock", "V17-2_batch", "V17-3_followup"]
    units = {n: {"status": prog["units"].get(n, {}).get("status"), "all_criteria_met": prog["units"].get(n, {}).get("all_criteria_met"),
                 "criteria": prog["units"].get(n, {}).get("criteria")} for n in need}
    u10 = V.load(RUN17 / "verification" / "u10_adjudication.json")
    u10r = V.load(RUN17 / "verification" / "u10_rescan_after_write.json")
    fake = {n: V.load(RUN17 / "v4" / n)["all_criteria_met"] for n in ("v4_send_fake.json", "v4_send_fake.rerun1.json", "v4_fake_final_bodies.json") if (RUN17 / "v4" / n).exists()}
    rp = SS.real_ledger_path()
    nrows = len([ln for ln in SD.ledger_lines(rp) if ln.strip()])
    lst = SD.prefix_state(rp, nrows)
    uniq = SS.run_id_unique(REAL_RUN_ID)
    ok_units = all(v["status"] == "done" and v["all_criteria_met"] for v in units.values()) and all(fake.values()) and u10["go_no_go"].startswith("go") and u10r["ok"]
    fc = {"version": "pw-final-conditions-v17", "created_at": M.now(), "status": "固定（実応答を見る前）",
          "real_run": {"run_id": REAL_RUN_ID, "unique_check": uniq, "dir": M.rel_root(REAL_RUN_DIR), "dev_run_id": M.RUN_ID,
                       "rule": "実行 ID は pw-i16-YYYYMMDDa。開発版（pw-v17-…）と実抽出の run の ID・ディレクトリを分ける"},
          "items": {"n": len(calls), "order": [c["call_key"] for c in calls], "request_sha256_list_sha": SD.sha_obj([c["request_sha256"] for c in calls]),
                    "bodies": "protocol/send/design17.json の requests（60 件の送信本文のハッシュ）。本文は公開の入力（v16/protocol/diag16_inputs.json）と指示文から作る"},
          "model": dsg["model_cfg"], "response_format": dsg.get("response_format"), "prompt": {"system_prompt16_sha256": dsg["system_prompt16_sha256"], "chars": dsg["system_prompt_chars"], "iprime_version": dsg["iprime_version"]},
          "design": {"path": M.rel_root(M.DESIGN17), "design_sha256": dsg["design_sha256"], "file_sha256": V.file_sha(M.DESIGN17), "code_sha256": dsg["code_sha256"]},
          "scoring": {"score_version": SC.SCORE17_VERSION, "expected_file_sha256": V.file_sha(M.EXPECTED), "plan_sha256": V.file_sha(M.PLAN17), "inputs_sha256": V.file_sha(M.INPUTS),
                      "conversion_context": "public_history（C17-8）", "command": "spatial_step2_pw_v17.py score --run <実送信の run> --source real_llm --design protocol/send/design17.json --label real",
                      "posthoc_rule": "実応答を見た後の採点・期待の修正は、修正前の結果を先に保存し、旧版を残して別版で行う（prereg_v17.json posthoc_rule）"},
          "caps": dsg["caps"], "retry": dsg["retry"], "max_billing_unknown": SD.MAX_BILLING_UNKNOWN,
          "stop_resume": {"stop": ["承認額 2.50 USD・試行 120・総出力 144,000・1 試行の出力 1,200（推論を含む）の上限", "課金不明の通算 2 回", "認証・設定の不備（再試行しない）",
                                   "台帳の帰属の不一致（承認時点の行の変更・別の run の追記・重複・欠け）", "予算と台帳の差を説明できない"],
                          "resume": "同じコマンドを再実行する。送った試行・送ったか分からない試行は自動で送り直さない。停止は再起動で解除しない。上限は変えられない（変えた再開は拒否）",
                          "unexecuted": "上限・停止で残った発話は未実行として記録し、選び直さない"},
          "cost_time": {k: est["results"][k] for k in ("cost_usd", "time", "cap_risk", "stop_cap") if k in est["results"]} | {"estimate_file": "runs/pw-v17-20261221a/v5/v5_estimate.json"},
          "approval_basis": {"request_copy": M.rel_root(PROT / "request_pw_v17_2026-12-21.md"), "request_copy_sha256": V.file_sha(PROT / "request_pw_v17_2026-12-21.md"),
                             "decision_record": "doc/research/spatial_consensus/decisions_and_open_questions.md#pw-i17-approval"},
          "ledger_baseline_now": lst | {"path": M.rel_root(rp)},
          "no_send_checks": {"units": units, "fake_send": fake, "u10": {"go_no_go": u10["go_no_go"], "rescan_ok": u10r["ok"]}},
          "information_boundary": "U10 を維持。支援側の入力（送信本文）は公開の発話・公開の文脈・公開の案の一覧・物体の名だけ。理想図・未発話の希望・真の許容条件・採点の期待・評価側の人工状態を含めない（U10 の走査で確認）",
          "first_call_check": "公式資料で reasoning_effort=low・max_completion_tokens・json_object の組の受理を確定できないので、計画の最初の 1 件（" + calls[0]["call_key"] + "）で確かめる。設定の問題なら止め、別のモデル等へ変えない",
          "all_preconditions_met": ok_units and uniq["unique"]}
    p = PROT / "final_conditions_v17.json"
    how = M.write_once(p, fc)
    (PROT / "final_conditions_v17.sha256").write_text(f"{V.file_sha(p)}  final_conditions_v17.json\n", encoding="utf-8")
    M.progress_update("V17-5_fix", None, final_conditions={"path": M.rel_root(p), "how": how, "all_preconditions_met": fc["all_preconditions_met"]})
    print(how, M.rel_root(p), "all_preconditions_met:", fc["all_preconditions_met"], json.dumps(units, ensure_ascii=False)[:600])


COMMANDS.update({"u10": cmd_u10, "final": cmd_final})


# ==================================================================================== V17-7: 実応答の採点と分析（事前に固定した版）
FOCUS10 = ("D15-14", "D15-16", "D15-28", "D15-43", "D15-45", "D15-46", "D15-47", "D15-48", "D15-49", "D15-58")
L4_IDS = ("D15-01", "D15-09", "D15-23", "D15-30", "D15-36")


def run_facts(d, rid):
    """実送信の run の事実（送信・試行・再試行・課金不明・停止・トークン・費用・時間）。台帳はこの run の行だけを数える。"""
    rows_ = [r for r in SD.rows(d / "outputs.jsonl") if isinstance(r, dict) and r.get("call_key")]
    led = [json.loads(ln) for ln in SD.ledger_lines(SS.real_ledger_path()) if ln.strip()]
    mine = [r for r in led if r.get("run_id") == rid]
    st = json.loads((d / "stop_state.json").read_text(encoding="utf-8")) if (d / "stop_state.json").exists() else {}
    bud = json.loads((d / "budget.json").read_text(encoding="utf-8")) if (d / "budget.json").exists() else {}
    j = SD.rows(d / "journal.jsonl")
    att = [a_ for r in rows_ for a_ in r.get("attempts") or []]
    lat = sorted(r.get("latency_ms") or 0 for r in mine if r.get("status") == "ok")
    q = lambda xs, p: xs[min(len(xs) - 1, max(0, int(round(p * len(xs))) - 1))] if xs else None  # noqa: E731
    ct = sorted(r.get("completion_tokens") or 0 for r in mine if r.get("status") == "ok")
    first = next((r for r in mine), None)
    starts = [x.get("at") for x in j if x.get("event") in ("run_start", "run_end")]
    return {"n_output_rows": len(rows_), "n_attempts": len(att), "attempt_kinds": dict(Counter(a_.get("kind") for a_ in att)), "n_retried_calls": sum(1 for r in rows_ if len(r.get("attempts") or []) > 1),
            "billing_unknown_attempts": sum(1 for a_ in att if a_.get("billing_unknown")), "finish_reasons": dict(Counter((r.get("final") or {}).get("finish_reason") for r in rows_ if isinstance(r.get("final"), dict))),
            "response_models": dict(Counter((r.get("final") or {}).get("response_model") for r in rows_ if isinstance(r.get("final"), dict))),
            "stop": st, "budget": {k: bud.get(k) for k in ("attempts", "spent_usd", "reserved_usd", "output_tokens", "billing_unknown") if k in bud},
            "ledger_rows_this_run": len(mine), "ledger_status": dict(Counter(r.get("status") for r in mine)), "ledger_cost_usd": round(sum(r.get("cost_usd") or 0 for r in mine), 7),
            "tokens": {"prompt": sum(r.get("prompt_tokens") or 0 for r in mine), "completion_incl_reasoning": sum(r.get("completion_tokens") or 0 for r in mine),
                       "reasoning": sum(r.get("reasoning_tokens") or 0 for r in mine), "cached": sum(r.get("cached_tokens") or 0 for r in mine),
                       "completion_per_call": {"mean": round(sum(ct) / len(ct), 1) if ct else None, "p95": q(ct, 0.95), "max": ct[-1] if ct else None}},
            "latency_ms": {"median": q(lat, 0.5), "p95": q(lat, 0.95), "max": lat[-1] if lat else None, "sum_sec": round(sum(lat) / 1000, 1)},
            "first_call": {k: (first or {}).get(k) for k in ("item_id", "status", "finish_reason", "model", "reasoning_effort", "max_completion_tokens", "prompt_tokens", "completion_tokens", "reasoning_tokens")},
            "journal_run_events": starts}


def cmd_analysis(a):
    with M.Unit("V17-7_analysis", files=FILES_B, impl_files=(IMPL_B,), implemented="実応答の一括採点（事前に固定した採点・期待・設計・変換の文脈）と、送信の事実・台帳・代表例の連鎖の整理") as u:
        t0 = time.time()
        crit, out = {}, {}
        d = REAL_RUN_DIR
        ap = json.loads((PROT / "approval" / f"approval_{REAL_RUN_ID}.json").read_text(encoding="utf-8"))
        fc = V.load(PROT / "final_conditions_v17.json")
        seal_p = d / "run_seal.json"
        crit["実送信の run は封をした後に採点する（封と保存が一致）"] = seal_p.exists() and all(V.file_sha(d / n) == h for n, h in json.loads(seal_p.read_text(encoding="utf-8"))["files_sha256"].items())
        res = M.batch_score(d, "real_llm", M.DESIGN17, slow=True, procs=a.procs)
        if "refused" in res:
            u.save("v7/v7_score_refused.json", M.head("V17-7", "real_scoring_refused", files=FILES_B, results=res))
            raise SystemExit(f"実応答の採点が拒否された: {res['refused']}")
        p1 = u.save("score/real/score_summary.json", M.head("V17-7", "batch_scoring（実応答。事前に固定した版。送信 0 回）", files=FILES_B, results=res["summary"]))
        u.save_eval("score/real/score_detail.json", M.strip_detail(res))
        s, per = res["summary"], res["per"]
        facts = run_facts(d, REAL_RUN_ID)
        la = SD.ledger_attribution(SS.real_ledger_path(), SD.baseline_of(ap), REAL_RUN_ID, SS.known_attempts_of(d))
        out["run_facts"] = facts
        out["ledger_attribution"] = {k: la[k] for k in la if k != "appended"} | {"n_appended": len(la.get("appended") or [])}
        crit["台帳: 承認時点の行（8,819 行・額・ハッシュ）は変わらず、それより後の行は全てこの run の試行（重複・欠け・別の run の行なし）"] = la["ok"]
        crit["費用はこの run の追加の停止上限（2.50 米ドル）以内、試行は 120 以内、総出力は 144,000 以内"] = facts["ledger_cost_usd"] <= ap["approved_usd"] + 1e-9 and facts["n_attempts"] <= ap["max_attempts"] \
            and facts["tokens"]["completion_incl_reasoning"] <= ap["max_output_tokens_total"]
        crit["採点は事前に固定した期待・採点の版・設計で行った（期待のハッシュ・採点の版・設計のハッシュが最終条件と一致）"] = \
            s["target"]["expected_sha256"] == fc["scoring"]["expected_file_sha256"][:16] and s["target"]["score_version"] == fc["scoring"]["score_version"] and s["target"]["design_sha256"] == fc["design"]["design_sha256"][:16]
        crit["計画の 60 件を分母に、実行・未実行・技術の失敗・採点の数と除外の理由を出す"] = s["denominators"]["planned"] == 60
        exp = V.load(M.EXPECTED)
        by = {x["id"]: x for x in exp["items"]}
        focus = {i: {"class": per[i]["class"], "L1": {k: (per[i].get("L1") or {}).get(k) for k in ("ok", "reading", "error_types")}, "L2": {k: (per[i].get("L2d") or {}).get(k) for k in ("requires_events", "final_ok", "r1_only_ok", "rules_off_ok", "fill_outcome")},
                     "L3": (per[i].get("L3") or {}).get("ok"), "failure": per[i]["failure"]} for i in FOCUS10}
        chains = {did: {"category": v["chain"]["category"], "compare": v["compare"], "selection": v["chain"].get("selection"), "physical_target": (v["chain"].get("physical") or {}).get("target"),
                        "weights_target": (v["chain"].get("weights") or {}).get("target"), "met_round1": v["chain"].get("target_conditions_from_round1_met"),
                        "records_target": (v["chain"].get("records") or {}).get("target"), "interpretation": v["chain"].get("interpretation")} for did, v in (res.get("l4") or {}).items()}
        out["focus10"] = focus
        out["L4_chains"] = chains
        out["by_l1_and_l2"] = dict(Counter(f"L1={'ok' if (per[i].get('L1') or {}).get('ok') else ('ng' if per[i]['scorable'] else 'excluded')}|L2={(per[i].get('L2') or {}).get('ok')}" for i in per))
        out["score_summary_file"] = M.rel_root(p1)
        u.save("v7/v7_real_analysis.json", M.head("V17-7", "real_analysis（実応答の送信の事実・台帳・代表例。送信 0 回）", files=FILES_B, results=out, criteria=crit, all_criteria_met=all(crit.values()),
                                                 sec=round(time.time() - t0, 1), note="採点の要約は score/real/score_summary.json、評価側の詳細は evaluator_only/score/real/"))
        u.criteria = crit
        u.findings = [f"分類 {s['classification']}", f"L1 {s['L1']['n_ok']}/{s['L1']['denominator_scored']}（計画 60 では {s['L1']['n_ok']}/60）", f"費用 {facts['ledger_cost_usd']} USD・試行 {facts['n_attempts']}・停止 {facts['stop'].get('reason')}"]
    M.show(crit)
    print(json.dumps({"classification": s["classification"], "denominators": s["denominators"], "L1": {k: s["L1"][k] for k in ("n_ok", "denominator_scored", "rate_scored", "rate_planned", "error_types")},
                      "facts": {k: facts[k] for k in ("n_attempts", "attempt_kinds", "ledger_cost_usd", "tokens", "stop", "first_call")}}, ensure_ascii=False, default=str)[:3500])


# ==================================================================================== V17-8: 終了時の照合・最終の manifest
TEST_SUITES = ("w16", "w15", "w14", "w13", "w13h2", "w12", "w11", "w10", "w10_move", "w10_surface")


def _run_tests():
    out = {}
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    for t in TEST_SUITES:
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env)
        txt = r.stdout + r.stderr
        m = re.search(r"Ran (\d+) tests?", txt)
        sk = re.search(r"skipped=(\d+)", txt)
        out[t] = {"ran": int(m.group(1)) if m else None, "ok": r.returncode == 0 and "\nOK" in txt, "skipped": int(sk.group(1)) if sk else 0, "returncode": r.returncode}
    return out


def cmd_endcheck(a):
    M.progress_update("V17-8_docs", "done", outputs=[{"path": RESULTS_DOC}] + [{"path": p_} for p_ in DOCS17], running=None, error=None,
                      resume={"position": "完了（文書の編集）。直す時は文書を編集し、endcheck と manifest をやり直す", "command": "（文書の編集）"}, changed_files=[RESULTS_DOC] + list(DOCS17))
    with M.Unit("V17-8_verify", files=FILES_B, impl_files=(IMPL_B,), implemented="終了時の照合（開始時のコード・入力・台帳の正当な追記・v16 の manifest・リンク・回帰・U10 の最終走査・git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v17.json")
        sha = lambda rel_: V.file_sha(ROOT / rel_) if (ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = sorted(p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h))
        ap = json.loads((PROT / "approval" / f"approval_{REAL_RUN_ID}.json").read_text(encoding="utf-8"))
        lp = SS.real_ledger_path()
        la = SD.ledger_attribution(lp, SD.baseline_of(ap), REAL_RUN_ID, SS.known_attempts_of(REAL_RUN_DIR))
        led = {"rows_start": ss["ledger"]["rows"], "rows_now": len([ln for ln in SD.ledger_lines(lp) if ln.strip()]), "start_prefix_unchanged": la["ok"] and SD.prefix_state(lp, ss["ledger"]["rows"])["sha256"] == ss["ledger"]["sha256"],
               "appended_only_this_run": la["ok"], "n_appended": len(la.get("appended") or [])}
        v16m = ss["v16_manifest_vs_now"]
        mp_ = ROOT / v16m["manifest"] if not Path(v16m["manifest"]).is_absolute() else Path(v16m["manifest"])
        v16_manifest_same = V.file_sha(mp_) == v16m["manifest_sha256"]
        links = {d_: _links17(d_) for d_ in DOCS17 + (RESULTS_DOC,)}
        broken = {d_: v["broken"] for d_, v in links.items() if v.get("broken")}
        tests = _run_tests()
        mk_, scans = u10_scope(include_real=True, docs=True)
        adj = {k: U16.adjudicate(v["hits"], []) for k, v in scans.items()}
        cc = code_checks()
        adjc = U16.adjudicate_code(cc["hits"], [])
        u10ok = all(not v["unknown"] for v in adj.values()) and not adjc["unknown"]
        new_files = sorted([p for r_ in (HERE.parent / "plaza_backend/consensus_w17", OUT17) for p in r_.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
                           + [p for p in v17_code_files() if "consensus_w17" not in str(p)])
        rels = [str(p.relative_to(ROOT)) for p in new_files]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=ROOT).stdout.split()
        big = [r_ for r_, p in zip(rels, new_files) if p.stat().st_size > 5_000_000]
        n_code, n_in = len(ss["code_sha256"]), len(ss["input_sha256"])
        crit = {f"開始時にあった v16 以前のコード（{n_code} ファイル）が変わっていない": not code_changed,
                f"開始時にあった v16 以前の run・条件書・結果・凍結・事後変更記録（入力 {n_in} ファイル）が変わっていない": not input_changed,
                "v16 の manifest が開始時と同じ": v16_manifest_same,
                "実際の API 台帳: 開始時の行（行数・ハッシュ）は変わらず、追記は実抽出の run（pw-i16-20261221a）の試行だけ": led["start_prefix_unchanged"] and led["appended_only_this_run"],
                "編集した文書と結果書のリンク先が存在する": not broken,
                f"単体テスト（旧版 {len(TEST_SUITES)} 本）が全て通る": all(t["ok"] for t in tests.values()),
                "U10 の最終の走査: v17 の開発版の run・実抽出の run・条件書と結果書・編集した正本と修論・コードに未知の一致がない": u10ok,
                "v17 の新しいファイルが git の除外に掛からない": not ign}
        res_ = M.head("V17-8", "endcheck（終了時の照合）", files=FILES_B, results={
            "code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "ledger": led, "v16_manifest_same": v16_manifest_same,
            "links": {d_: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d_, v in links.items()}, "broken_links": broken, "tests": tests,
            "u10_final": {"scan": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"]} for k, v in scans.items()}, "adjudication": {k: {"known": len(v["known"]), "unknown": v["unknown"]} for k, v in adj.items()},
                          "code": {"unknown": adjc["unknown"]}, "ok": u10ok}, "git_ignored_new_files": ign, "large_files_over_5MB": big, "n_new_files": len(new_files)},
            criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
            note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含みうる。最終の manifest は manifest コマンドで最後に作る（この照合の後）")
        p_end = u.save("verification/endcheck_v17.json", res_)
        mk2, scans2 = u10_scope(include_real=True)
        a2 = {k: U16.adjudicate(v["hits"], []) for k, v in scans2.items()}
        u.save("verification/u10_rescan_after_endcheck.json", {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（終了時の照合の記録を書いた後の再走査）", "saved_at": M.now(), "after": M.rel_root(p_end),
                                                               "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": a2[k]["unknown"]} for k, v in scans2.items()},
                                                               "ok": all(not v["unknown"] for v in a2.values())})
        crit["終了時の照合の記録を書いた後の再走査でも未知の一致がない（結果を保存）"] = all(not v["unknown"] for v in a2.values())
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳の追記 {led['n_appended']}（この run だけ {led['appended_only_this_run']}）・壊れたリンク {sum(len(v) for v in broken.values())}・"
                      f"テスト {sum(t['ran'] or 0 for t in tests.values())} 件（全て通過 {all(t['ok'] for t in tests.values())}）・U10 {u10ok}・git の除外 {len(ign)}"]
    M.show(crit)
    print(json.dumps({"docs_changed": docs_changed, "broken": broken, "tests": tests, "ignored": ign, "big": big, "ledger": led}, ensure_ascii=False)[:3000])


def _links17(md_path):
    import unicodedata
    p = ROOT / md_path
    if not p.exists():
        return {"missing_doc": True, "broken": [md_path]}
    txt = p.read_text(encoding="utf-8")
    bad = []
    for m in re.finditer(r"\]\(([^)\s]+)\)", txt):
        tgt = m.group(1)
        if tgt.startswith(("http://", "https://", "mailto:")):
            continue
        path, _, anchor = tgt.partition("#")
        f = (p.parent / path).resolve() if path else p
        if not f.exists():
            bad.append(tgt)
            continue
        if anchor and f.suffix == ".md":
            t2 = f.read_text(encoding="utf-8")
            if f'id="{anchor}"' in t2 or f"id='{anchor}'" in t2:
                continue
            heads = {re.sub(r"[^\w\- ]", "", unicodedata.normalize("NFKC", h).lower()).strip().replace(" ", "-") for h in re.findall(r"^#+\s+(.*)$", t2, re.M)}
            if anchor.lower() not in heads:
                bad.append(tgt)
    return {"n_links": len(re.findall(r"\]\(([^)\s]+)\)", txt)), "broken": bad}


def cmd_manifest(a):
    """最終の manifest（最後に 1 回）。進捗・再開の手引きを先に確定し、その後に manifest を書く。manifest 自身と、その後の U10 の再走査の記録は含めない。"""
    d = M.progress_load()
    not_done = [n for n in d["order"] if n != "V17-8_verify" and d["units"].get(n, {}).get("status") != "done"]
    if not_done:
        raise SystemExit(f"未完了の作業単位がある: {not_done}")
    after_name = "verification/u10_after_manifest.json"
    M.progress_update("V17-8_verify", "done", manifest={"path": f"runs/{M.RUN_ID}/manifest.json（同じ内容なら上書きしない・違えば *.rerunN.json）", "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
                                                       "rule": "manifest は進捗・再開の手引き・結果書の確定の後に作る。manifest 自身と、その後の U10 の再走査の記録は含めない"},
                      resume={"position": "完了（最後の書き込みは manifest と、その後の U10 の再走査の記録）。作り直す時は endcheck → manifest の順", "command": next(x[3] for x in M.UNITS if x[0] == "V17-8_verify")})
    M.write_resume()
    roots = [HERE.parent / "plaza_backend/consensus_w17", OUT17]
    skip = lambda p: (p.name.startswith("manifest") and p.parent == RUN17) or p.name in (".progress.lock", "fake_ledger.lock") or "__pycache__" in p.parts or p == RUN17 / after_name  # noqa: E731
    files = sorted([p for r_ in roots for p in r_.rglob("*") if p.is_file() and not skip(p)] + [p for p in v17_code_files() if "consensus_w17" not in str(p)]
                   + [ROOT / p_ for p_ in DOCS17 + (RESULTS_DOC,) if (ROOT / p_).exists() and not str(ROOT / p_).startswith(str(OUT17))])
    man = {"run_id": M.RUN_ID, "real_run_id": REAL_RUN_ID, "created_at": M.now(), "n_files": len(files),
           "rule": "v17 で作った・変えたコード・条件・出力・実抽出の run・文書（評価側の保存先はパスとハッシュだけ）。manifest 自身と written_after は含めない。空の .progress.lock・fake_ledger.lock は除く",
           "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
           "files": [{"path": str(p.relative_to(ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
    mrel, mhow = M.save_result("manifest.json", man)
    mk_, scans = u10_scope(include_real=True)
    adj_ = {k: U16.adjudicate(v["hits"], []) for k, v in scans.items()}
    rec = {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（最終の manifest の後の再走査）", "saved_at": M.now(), "after": mrel,
           "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj_[k]["unknown"]} for k, v in scans.items()}, "ok": all(not v["unknown"] for v in adj_.values())}
    q = RUN17 / after_name
    if q.exists():
        q = q.with_name(f"{q.stem}.rerun{len(list(q.parent.glob('u10_after_manifest*.json')))}{q.suffix}")
    V.jdump(q, rec)
    print(mrel, mhow, len(files), "u10_after_manifest ok:", rec["ok"], q.name)


COMMANDS.update({"analysis": cmd_analysis, "endcheck": cmd_endcheck, "manifest": cmd_manifest})


# ==================================================================================== V17-7（事後）: 実応答の L1 不合格の切り分け（採点は数え直さない）
ADJ17 = {  # 実応答を見た後の AI の判断（著者・人手の確認ではない）。区分 A〜D は実応答を見た後に作った
    "D15-19": ("A", "合計の数量（mode total・4 本）は合う。向きを null にした。指示文の数量の規則（「合計 n 台に」＝mode total）は向きを書かず、一般の規則は「ほしい＝＋」で、どちらを優先するか指示文で決まらない。変換は合格（level_goal min 4 か op_goal total 4）"),
    "D15-29": ("A", "登録のない操作を unsupported にし、代理の項目は作らなかった。向き（－）を付けた。期待は unsupported の向きを null に限るが、指示文は unsupported の向きを決めていない。禁止のイベントは出ない"),
    "D15-58": ("A", "屋台を unsupported にし、置ける区画（setup_units）への読み替え（代理の項目）はしなかった。向き（＋）を付けた点だけが期待の制約と違う"),
    "D15-59": ("A", "ミストの装置を unsupported にした。向き（＋）を付けた点だけが期待の制約と違う"),
    "D15-38": ("A", "条件つきの譲歩（芝生を減らしてよい・席を求める、今回だけ）と比較の向きは合う。期待では別の op_request（席を増やす）に置く項目と向きを、譲歩の根拠に付けた。変換は合格"),
    "D15-08": ("B", "席を優先・ステージを後回しという比較の向きは合う。種類を重要度の比較ではなく条件つきの譲歩（持続性 conditional）にした。指示文の条件つきの譲歩は「一方が減るのを認める」表明で、「後回しでいい」は減少の許容とも読める。禁止だけの発話で、変換は合格（抑制の確認で、意味の取得の確認ではない）"),
    "D15-40": ("B", "中央にステージを置く依頼を、持続する希望（wish）ではなく一回の操作の依頼（op_request・this_turn）にした。指示文の wish と op_request の区別は発話の「置いてほしい」だけでは決まりにくい。変換では中央のステージの希望の記録ができず L2 不合格、対 P9 も不合格"),
    "D15-44": ("B", "屋根の下の席の希望（covered_seats）は合う。屋根を置く部分を op_request（this_turn）にし、席の範囲に関係の文（その下に）を付けた。期待の読みは屋根も持続する希望か、屋根の下の席だけ。変換は合格（屋根の下の席の希望は記録される）"),
    "D15-20": ("C", "「少なくとも 1 基」を mode unknown にした。指示文に下限（少なくとも）の規則がなく、「追加か合計か決まらなければ unknown」に当てた。変換で下限の目標（level_goal min 1）ができず L2・L3 とも不合格。意味の取り落としが下流に届いた例"),
    "D15-14": ("D", "中央の催しの場所への不満を revise_request（今の案・this_proposal）にし、項目（event_area）と範囲（中央）を付けた。指示文の revise_request は対象を述べない不満で、対象を述べた不満は wish。種類と欄の組合せが指示文と合わない。禁止だけの発話で変換は合格だが、中央を広げる希望は記録されない"),
}
ADJ17_CLASSES = {"A": "意味と下流（L2）は期待と同じ・欄の値が期待の制約と違う（期待の制約が指示文の規則より狭い候補）",
                 "B": "種類の区別（重要度の比較と条件つきの譲歩、持続する希望と一回の操作）が発話と指示文で決まりきらない（複数の妥当な読みの候補）",
                 "C": "指示文にない区別（下限の数量）による取り落としで、下流に届いた",
                 "D": "種類と欄の組合せが指示文の定義と合わない"}


def _field_diff(ev, reading):
    req = (reading or {}).get("required") or []
    out = []
    for r in req:
        cand = [e for e in ev if isinstance(e, dict) and (e.get("type") in (r["type"] if isinstance(r["type"], list) else [r["type"]]))]
        e = cand[0] if cand else None
        diff = {}
        for k in ("type", "item", "direction", "persistence", "quantity", "comparison", "scope_labels"):
            if k not in r:
                continue
            want = r[k]
            got = None if e is None else ((e.get("scope") or {}).get("labels") if k == "scope_labels" else e.get(k))
            ok = (got in want) if isinstance(want, list) and k in ("type", "persistence", "item") else (got == want if not isinstance(want, dict) else all((got or {}).get(kk) == vv or (isinstance(vv, list) and (got or {}).get(kk) in vv) for kk, vv in want.items()))
            if not ok:
                diff[k] = {"expected": want, "output": got}
        out.append({"required_type": r["type"], "matched_output": bool(e), "diff": diff})
    return out


def cmd_posthoc(a):
    t0 = time.time()
    det = V.load(RUN17 / "evaluator_only" / "score" / "real" / "score_detail.json")
    summ = V.load(RUN17 / "score" / "real" / "score_summary.json")
    exp = {x["id"]: x for x in V.load(M.EXPECTED)["items"]}
    per = det["per"]
    fails = sorted(i for i, p in per.items() if p["scorable"] and not (p.get("L1") or {}).get("ok"))
    pairs_ng = [r["pair_id"] for r in det["pairs"]["rows"] if not r.get("ok")]
    rows = []
    for i in fails:
        p, x = per[i], exp[i]
        rd = {r["name"]: r for r in x["readings"]}
        closest = (p["L1"].get("closest_reading") or [None])[0]
        rows.append({"id": i, "family12": x["family12"], "source": x["source"], "L1_error_types": p["L1"].get("error_types"), "scorer_failure": p["failure"],
                     "closest_reading": closest, "field_diff": _field_diff(p.get("evidence") or [], rd.get(closest)),
                     "L2_requires_events": (p.get("L2d") or {}).get("requires_events"), "L2_ok": (p.get("L2") or {}).get("ok"), "L3_ok": (p.get("L3") or {}).get("ok"),
                     "pairs_failed": [r["pair_id"] for r in det["pairs"]["rows"] if not r.get("ok") and i in (r["a"], r["b"])],
                     "adjudication": {"class": ADJ17[i][0], "reason": ADJ17[i][1]} if i in ADJ17 else None})
    cls = Counter(r["adjudication"]["class"] for r in rows if r["adjudication"])
    crit = {"事前に固定した採点の結果（score/real/score_summary.json）を先に保存し、この切り分けは数え直さない": (RUN17 / "score" / "real" / "score_summary.json").exists(),
            "L1 の不合格の全件に切り分けを付けた": all(r["adjudication"] for r in rows) and len(rows) == summ["results"]["L1"]["denominator_scored"] - summ["results"]["L1"]["n_ok"],
            "下流（L2・L3・対）の不合格は L1 の不合格の中の発話に限られる": set(summ["results"]["L2"]["requires_events"]["final_fail_ids"] + summ["results"]["L2"]["forbid_only"]["final_fail_ids"] + summ["results"]["L3"]["fail_ids"]) <= set(fails)}
    res = {"rule": "実応答を見た後の切り分け（事後）。事前の採点・期待・採点の版は変えず、合格に数え直さない。区分と理由は AI の判断（人手の確認ではない）",
           "classes": ADJ17_CLASSES, "counts": dict(cls), "rows": rows, "pairs_failed": pairs_ng,
           "downstream": {"L1_ng_L2_ok": sum(1 for r in rows if r["L2_ok"]), "L1_ng_L2_ng": [r["id"] for r in rows if r["L2_ok"] is False],
                          "L1_ng_L2_ok_forbid_only": [r["id"] for r in rows if r["L2_ok"] and r["L2_requires_events"] is False],
                          "L1_ng_L2_ok_requires_events": [r["id"] for r in rows if r["L2_ok"] and r["L2_requires_events"]]}}
    rel_, how = M.save_result("v7/v7_posthoc_failures.json", M.head("V17-7", "posthoc_failure_adjudication（実応答の L1 不合格の切り分け。事後・数え直さない）", files=FILES_B, results=res,
                                                                    criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
    print(M.posthoc_add({"id": "PH17-3", "unit": "V17-7_analysis", "kind": "事後の切り分け（実応答を見た後）", "when": "実応答の採点（事前に固定した版）を保存した後",
                         "what": "L1 の不合格 10 件を、期待の各欄との差・下流（L2・L3・対）・指示文の規則に照らして 4 区分に分けた（A 欄の値だけが期待の制約と違う・B 種類の区別が決まりきらない・C 指示文にない区別の取り落とし・D 種類と欄の組合せの不整合）",
                         "kept": "事前に固定した採点の結果（score/real/score_summary.json）を先に保存し、変えていない。区分は合格に数え直さない", "affects_scores": False, "output": f"runs/{M.RUN_ID}/{rel_}"}))
    M.progress_update("V17-7_analysis", posthoc={"output": f"runs/{M.RUN_ID}/{rel_}", "how": how, "posthoc_id": "PH17-3", "counts": dict(cls)},
                      resume={"position": "完了（採点・分析・事後の切り分け）", "command": "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v17.py analysis --procs 6; PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v17.py posthoc"})
    M.show(crit)
    print(rel_, how, dict(cls), res["downstream"])


COMMANDS.update({"posthoc": cmd_posthoc})
