"""pw-dev-v26 V26-2b: V26-2 の 1 回目の対照の入力の誤り（期間の値）と、規則の影響の比べ方の誤り（通し番号の付け替えを内容の変化と数えた）を直した再確認。1 回目の出力・判定は残し、合格に数え直さない。無送信。"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
import spatial_step2_pw_v26_recv as R  # noqa: E402
import spatial_step2_pw_v26_trace as T  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402

UNIT = "V26-2b_recheck"
FILES_2 = R.FILES_R + (__file__,)
IMPL_2 = ("python-backend/analysis/spatial_step2_pw_v26_recv2.py",)
SEQ = "iprime_evidence_id"                                                    # 旧い通し番号の欄（退けた・保留にした根拠を除いた後の番号）。原文の根拠番号は evidence_ref26
FORMS2 = [("sufficiency", "sufficiency", None, "until_changed"), ("tolerance", "tolerance", "-", "until_changed"), ("tolerance_this_turn", "tolerance", "-", "this_turn")]
ENOUGH = ("lawn_enough", "芝生はもう十分です。", R.W("lawn_area", "芝生はもう十分です", R.TX("none", None), "sufficiency", None, "until_changed"), {("sufficiency", "lawn_area", "site")})
COND = {"request": "【3】", "original": "protocol/conditions/V26-2_recv.json と v2/v2_recv.json（1 回目。C2・C5 は不合格のまま残す）",
        "why": ["C5: 対照 lawn_enough と、対応表の sufficiency・tolerance の行は、I′ の仕様が認めない期間（persistent）を入れていた。仕様の検査で退けられたのは正しい動作で、対照の入力の誤り", f"C2: 根拠の内容の比較に、旧い通し番号の欄 {SEQ} を含めていた。前の根拠を直接の事象に替えると、後の根拠の番号が 1 つずれる。内容の変化ではない",
                "C4: 重みの合計の判定の幅（1e-6）が、保存値の丸め（小数 6 桁の 1/3 × 3 = 0.999999）より狭かった", "C8: 未対応として原文のまま記録する根拠（道路沿い）を、範囲が落ちた根拠に数えていた",
                "維持だけの確認: ほかの根拠を外した試験では、発話の全文を読む既存の規則（rule_fulltext）が新しい木の希望を補う。維持の項目そのものの重みで判定する",
                "追跡の表: 採点の水準の行の範囲名（西）とイベントの鍵（geo:西）を結べず、下限として評価された根拠を『保留』と表示していた（trace26 の誤り。記録・採点・選択には影響しない）。V26-1 の表も作り直す"],
        "changed": {"forms": FORMS2, "control": ENOUGH[0], "persistence": "until_changed", "excluded_field": SEQ}, "unchanged": "規則・実装（consensus_w26 の interpret26・places26・pipeline26・downstream26）・対象の根拠の表・ほかの対照は変えていない",
        "criteria": ["B1 十分・減らす・維持・こだわらない・取り下げの 5 対照が期待どおりで、互いに区別される", "B2 規則ごとに、内容の変わった根拠が事前の対象と一致", f"B3 1 回目に対象の外と数えた差は、{SEQ} の欄だけの違い", "B4 十分・許容の行を正しい期間で通した対応表の全ての組に、例外なく結果が付く",
                     "B5 場所を分けても重み・比較・水準が増えず、重みの合計が丸めの幅（5e-6）で 1", "B6 修正後の 23 根拠の全てにイベントがあり、範囲が落ちた根拠は 0（未対応の根拠は、原文の場所の語がイベントに残ることを別に確かめる）",
                     "B7 維持だけの根拠の項目に、規則なしで正の重みが付き、規則ありで付かず、下回らない水準は残る（事前登録の条件）", "B8 水準のある根拠の全てで、追跡の表の下限の欄が埋まる"]}


def by_ev(rec, uid, skip_seq):
    out = {}
    for e in R.events(rec):
        if e.get("utterance_id") == uid:
            body = {k: v for k, v in e.items() if k not in ("ev_id", "evidence_ref26", "evidence_id", "event_id", "seq") and not (skip_seq and k == SEQ)}
            for n in e.get("evidence_ref26") or [0]:
                out.setdefault(n, []).append(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str))
    return {k: sorted(v) for k, v in out.items()}


def effects():
    out, raw = {}, {}
    for rule in R.RULES:
        out[rule], raw[rule] = [], []
        for uid in L.UTTS:
            a, b = L.interpret_only([uid], {"trace": True}), L.interpret_only([uid], {"trace": True, rule: True})
            for skip, dst in ((True, out), (False, raw)):
                x, y = by_ev(a, uid, skip), by_ev(b, uid, skip)
                dst[rule] += [[uid, n] for n in sorted(set(x) | set(y)) if x.get(n) != y.get(n) and n != 0]
    return out, raw


def cmd_recv2(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_2, impl_files=IMPL_2, implemented="V26-2 の対照の入力と比べ方を直した再確認") as u:
        items = [x["key"] for x in L.env()["vocab15"]["available_items"]]
        jobs = [(i, f, lab, on) for i in items for f in FORMS2 for lab in (None, "南") for on in (False, True)]
        with ProcessPoolExecutor(min(6, os.cpu_count() or 4)) as ex:
            vt = list(ex.map(R._vocab_job, jobs, chunksize=8))
        ctl = {}
        for n, t, e, exp in [c for c in R.CTRL if c[0] in R.SEMANTIC and c[0] != ENOUGH[0]] + [ENOUGH]:
            got = {R.sig(x) for x in R.events(R.run_text(t, [e], I26.RULES26_ON)) if x.get("kind")}
            ctl[n] = {"got": sorted([list(map(str, x)) for x in got]), "ok": got == exp}
        eff, raw = effects()
        tgt = {k: sorted(v) for k, v in R.TARGET.items()}
        extra = {k: [x for x in raw[k] if x not in tgt[k]] for k in raw}
        first = M.V.load(M.RUN26 / "v2/v2_recv.json")
        rows_ = T.table(L.ON, "on")
        off = {(x["utterance_id"], x["n"]): x for x in R.V_load_v1()["rows"]}
        for x in rows_:
            x["expected_ids"], x["state_before"] = off[(x["utterance_id"], x["n"])]["expected_ids"], off[(x["utterance_id"], x["n"])]["state"]
        st = {k: {s: sum(1 for x in rows_ if x[k] == s) for s in sorted({x[k] for x in rows_})} for k in ("state_before", "state")}
        lost = [[x["utterance_id"], x["n"], x["place_lost"]] for x in rows_ if x["place_lost"] and x["type"] != "unsupported"]
        uns = [x for x in rows_ if x["type"] == "unsupported"]
        txt = {uid: json.dumps(R.events(L.interpret_only([uid], L.ON)), ensure_ascii=False, default=str) for uid in {x["utterance_id"] for x in uns}}
        kept_text = all(p.lstrip("?") in txt[x["utterance_id"]] for x in uns for p in x["place_lost"])
        sp, mo = first["split_check"], first["maintain_only"]
        it = {"round7-X#3": "surf_paved", "round0-X#3": "trees_preserved"}
        mt = {k: {"off": mo[f"{k}|off"]["weights"].get(i, 0), "on": mo[f"{k}|on"]["weights"].get(i, 0), "level_kept": any(z.startswith(i + "|") for z in mo[f"{k}|on"]["levels"])} for k, i in it.items()}
        no_floor = [[x["utterance_id"], x["n"]] for x in rows_ if any(e["kind"] == "level_goal" for e in x["events"]) and not x["floor"]]
        wsum = all(abs(sum(v.values()) - 1) < 5e-6 for r in first["jobs"].values() for v in r["weights"].values() if v)
        c = COND["criteria"]
        u.criteria = {c[0]: all(v["ok"] for v in ctl.values()) and len({json.dumps(v["got"]) for v in ctl.values()}) == len(R.SEMANTIC), c[1]: {k: sorted(v) for k, v in eff.items()} == tgt,
                      c[2]: {k: sorted(v) for k, v in first["rule_effects"].items()} == {k: sorted(v) for k, v in raw.items()} and any(extra.values()) and all(x not in eff[k] for k, v in extra.items() for x in v), c[3]: len(vt) == len(jobs) and not any(r[4].startswith("例外") for r in vt),
                      c[4]: sp["one"] == sp["two"] and sp["n_comparisons"] == [0, 0] and sp["n_levels"][0] == sp["n_levels"][1] and wsum, c[5]: len(rows_) == 23 and all(x["events"] for x in rows_) and not lost and kept_text,
                      c[6]: all(v["off"] > 0 and v["on"] == 0 and v["level_kept"] for v in mt.values()), c[7]: not no_floor}
        rej = {s: [r[:3] for r in vt if r[3] == s and r[4] in ("棄却", "イベントなし")] for s in ("off", "on")}
        u.save("v2/v2b_recheck.json", M.head(UNIT, "recheck_with_corrected_inputs", FILES_2, criteria=dict(u.criteria), first_run={"output": "v2/v2_recv.json", "not_met": [k for k, v in first["criteria"].items() if not v]}, vocab_table=vt, rejected=rej, controls=ctl, rule_effects=eff, only_sequence_id_changed=extra, rows=rows_, state_counts=st, place_lost=lost, unsupported_text_kept=kept_text, maintain_only_item=mt, level_without_floor=no_floor,
                                             note="1 回目の判定は変えていない。実装は 1 回目と同じ"))
        u.findings = [f"内容の変わった根拠は 5 規則とも事前の対象だけ。通し番号だけがずれた根拠 {sum(len(v) for v in extra.values())} 件", f"根拠 23 件の状態 修正前 {st['state_before']} → 修正後 {st['state']}", f"十分・許容の {len(vt)} 組: 棄却 規則なし {len(rej['off'])}・規則あり {len(rej['on'])}"]
    M.show(u.criteria)
    print(json.dumps({"st": st, "lost": lost, "mt": mt, "no_floor": no_floor, "ctl": ctl, "eff": eff, "extra": extra, "rej": rej, "kinds": R_count(vt)}, ensure_ascii=False)[:4000])


def R_count(vt):
    out = {}
    for r in vt:
        k = f"{r[1]}|{r[3]}|{r[4]}"
        out[k] = out.get(k, 0) + 1
    return out


COMMANDS = {"recv2": cmd_recv2}
