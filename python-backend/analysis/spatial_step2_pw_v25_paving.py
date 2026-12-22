"""pw-dev-v25【4】の舗装: 公開表示の案と、本人役・FH・支援側・評価側の見え方の確認（V25-4 paving）。研究 API を使わない。"""
import glob
import json
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as ME13  # noqa: E402
from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402
from plaza_backend.consensus_w25 import quantities25 as Q25  # noqa: E402

V, PERSONS, SW, MT = M.V, SM.PERSONS, SM.S24.MT.SW, SM.S24.MT
UNIT = "V25-4_paving"
FILES_P = M.FILES + (__file__, SM.__file__)
IMPL_P = ("python-backend/analysis/spatial_step2_pw_v25_paving.py", "python-backend/plaza_backend/consensus_w25/quantities25.py")
D = "N1x3_r1"
SCRIPT = {"X": [{"text": "南側の通路は固い舗装にしたいです。", "choice": None}, {"text": "南側の通路はそのままに、北西のトイレの周りにも舗装を加えてほしいです。", "choice": "request_change"}, {"text": "この案で賛成です。", "choice": "accept"}],
          "Y": [{"text": "東側にベンチを増やしたいです。", "choice": None}, {"text": "この案で賛成です。", "choice": "accept"}, {"text": "この案で賛成です。", "choice": "accept"}]}
COND = {
    "request": "【4】舗装", "purpose": "舗装の総面積・障害物を除いた面積・幅 6 m 以上で一続きの最大面積を分け、本人役の表示と図、FH の送信本文、支援側の採点、評価側の計算のどこで何が使われているかを確かめる。本人役への表示の案を、送信せずに表示と測定の対応で確かめる",
    "proposal": {"labels": Q25.LABELS, "scope": "本人役の数量の行と、図の下の行だけ。FH の本文・支援側の満足度・公開の測定は変えない（未採用の案）"}, "script": SCRIPT, "fh_mock": "1 回目に R_pave を south_path へ替える、2 回目は変更なし",
    "denominators": "v24 の本人役の送信本文 20 件（巡 1〜10）・FH の送信本文 10 件・舗装の形の全候補・模擬の対話 2 条件（今の表示／案の表示）",
    "criteria": ["P1 v24 の P004 以後の本人役の本文と図の行は『舗装 0 ㎡』で、同じ図には南側の通路の舗装が描かれている（評価側の計算で 75 ㎡）。FH の本文には舗装の面積の数値がない", "P2 舗装の形の全候補で、総面積 ≧ 障害物を除いた面積 ≧ 一続きの面積。総面積があるのに一続きが 0 の形を数える",
                 "P3 案の表示で、本人役の本文・試行の履歴・図の行の値が、保存した配置から計算し直した総面積・一続きの面積と同じ", "P4 案の表示に替えても、FH と I′ の要求本文のハッシュは変わらない。本人役の本文は数量の欄と図のほかは同じ",
                 "P5 模擬の対話は停止・境界の検査の違反なしに終わる", "P6 南側のベンチ 1 台＋机 1 台の配置の存在・既存の集いの場の指標の不成立・受容を、別の欄に残す"],
    "not_adopted": "FH への数値の追加、支援側の満足度の関数の変更。影響と代替案だけを記録する"}


class PSim(SM.Sim25):
    def fh_mock(self):
        def f(body, a):
            n = len(body["proposals"]) + 1
            ops = [{"op": "set_region_variant", "id": "R_pave", "variant": "south_path"}] if n == 1 else []
            return {"text": json.dumps({"status": "proposed" if ops else "no_change", "ops": ops, "reason": "模擬"}, ensure_ascii=False)}
        return f


def run_display(args):
    """模擬の FH 対話（と、I′ の本文を見るための B 1 巡）を、今の表示／案の表示で動かす。"""
    mode, root = args
    tm = {t["text"]: [] for ts in SCRIPT.values() for t in ts}
    s = PSim(Path(root) / mode, {"plan": [[D, ["FH", "B"]]], "max_proposals": 2, "fh_plan": None, "save_bodies": True}, SCRIPT, tm)
    if mode == "proposed":
        f = Q25.quantities25(SM.EN.quantities21(s.E), s.E["measurer"])
        s0 = s.E["st0"] if isinstance(s.E["st0"], dict) else s.E["st0"].to_json()
        rd = lambda sub: Q25.render25(SM.EN.make_render21(s.E, s.dir, sub))  # noqa: E731
        s.cfg_over = {"quantities_fn": f, "initial_image": rd(f"{D}/initial25")(s0, "P000", f(s0)), "render_fn": rd(f"{D}/FH")}
    r = s.run()
    st = V.load(s.dir / f"states/{D}_FH_state.json")
    bodies = {}
    for p in sorted(s.dir.rglob("bodies/*.json")):
        b = json.loads(p.read_text(encoding="utf-8"))
        if "request" in b:
            bodies.setdefault(b["role"], {})[f"{b['method']}|{b['round']}|{b.get('person')}"] = b
    return mode, {"halted": (r["halted"] or {}).get("reason"), "proposals": st["proposals"], "bodies": bodies, "scan_ok": s.saved_scan()["ok"], "figure": str(s.dir / st["proposals"][0]["image"]["path"])}


def public_of(b):
    return json.loads(b["request"]["messages"][1]["content"][0]["text"])["public"]


def v24_views(st, E):
    out = {"persona": [], "fh": []}
    F = {p["proposal_id"]: E25.facts25(p["state"], E["scopes"])[("surf_paved", None)] for p in st["proposals"]}
    for p in sorted(glob.glob(str(SM.SRC_DIR / "persona_and_evaluator_only/bodies/*_P_*.json"))):
        b = json.loads(Path(p).read_text(encoding="utf-8"))
        if b["method"] == "FH" and b["round"] not in (0, "round0"):
            u = public_of(b)
            pid = u["current_proposal_id"]
            img = next(x for x in st["proposals"] if x["proposal_id"] == pid)["image"]
            out["persona"].append({"utterance_id": f"round{b['round']}-{b['person']}", "proposal": pid, "text_value": u["quantities_now"]["surf_paved"]["value"], "figure_line_value": (img.get("quantities_line") or {}).get("surf_paved", {}).get("value"), "paving_drawn_m2": F[pid]})
    for p in sorted(glob.glob(str(SM.SRC_DIR / "final_bodies/bodies/*_FH_*.json"))):
        b = json.loads(Path(p).read_text(encoding="utf-8"))
        if b["role"] == "FH":
            t = json.dumps(b["request"]["messages"], ensure_ascii=False)
            out["fh"].append({"round": b["round"], "area_numbers": len(re.findall(r"\d\s*(?:㎡|m²|m2|平方)", t)), "quantity_fields": len(re.findall(r"surf_paved|quantities", t)), "names_the_paving_shape": "south_path" in t})
    return out


def shapes(E, base):
    vs = next(r for r in base["regions"] if r["id"] == "R_pave")["variants"]
    out = {}
    for k, sh in vs.items():
        s = json.loads(json.dumps(base))
        next(r for r in s["regions"] if r["id"] == "R_pave").update(variant=k, shape=sh)
        q = Q25.paving25(E["measurer"], s)
        out[k] = [q["total"], q["without_obstacles"], q["usable_connected"]]
    return out


def run_all(st, E, keep=None):
    M.TMP.mkdir(parents=True, exist_ok=True)
    root = tempfile.mkdtemp(prefix="pw25pave_", dir=str(M.TMP))
    with ProcessPoolExecutor(2) as ex:
        fut = [ex.submit(run_display, (m, root)) for m in ("current", "proposed")]
        views, sh = v24_views(st, E), shapes(E, next(p for p in st["proposals"] if p["proposal_id"] == "P004")["state"])
        sh0 = shapes(E, E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json())
        res = dict(f.result() for f in fut)
    a, b = res["current"], res["proposed"]
    disp = []
    for k, x in sorted(b["bodies"]["P"].items()):
        if "|0|" in k or "round0" in k or not k.startswith("FH|"):          # 初発（案がない）と、配置の別な B の対話は除く
            continue
        u = public_of(x)
        for src, pid, q in [("now", u["current_proposal_id"], u["quantities_now"])] + [("history", r["proposal_id"], r["quantities"]) for r in u["proposals"]]:
            pr = next(p for p in b["proposals"] if p["proposal_id"] == pid)
            m = Q25.paving25(E["measurer"], pr["state"])
            disp.append({"body": k, "where": src, "proposal": pid, "shown": [q[Q25.ITEM_TOTAL]["value"], q[Q25.ITEM_USABLE]["value"]], "figure_line": [pr["image"]["quantities_line"][i]["value"] for i in (Q25.ITEM_TOTAL, Q25.ITEM_USABLE)], "measured": [round(m["total"], 1), round(m["usable_connected"], 1)], "evaluator": E25.facts25(pr["state"], E["scopes"])[("surf_paved", None)]})
    sha = lambda r, role: {k: v["final_sha"] for k, v in r["bodies"].get(role, {}).items()}  # noqa: E731

    def bare(x):
        u = json.loads(x["request"]["messages"][1]["content"][0]["text"])
        u["public"].pop("quantities_now")
        [p.pop("quantities", None) for p in u["public"]["proposals"]]
        return u
    same_p = {k: bare(a["bodies"]["P"][k]) == bare(b["bodies"]["P"][k]) for k in a["bodies"]["P"]}
    if keep is not None:
        Path(keep).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(b["figure"], keep)
    p3 = next(p for p in st["proposals"] if p["proposal_id"] == "P004")
    spots = ME13.social_spots(E["sc"], p3["state"])
    south = {"bench_and_table_exist_in_south": E25.facts25(p3["state"], E["scopes"])[("social_spots", "南")] > 0, "existing_indicator": {"value": E["measurer"].value(p3["state"], "social_spots", "南"), "needs": {k: O12.SET["table"][k] for k in ("spot_min_benches", "spot_min_seats", "facing_dist_m", "facing_angle_deg")}, "spots": spots},
             "reactions_to_P003_P004": {n: {p: next((u["reaction_choice"] for u in st["utterances"] if u["person"] == p and u.get("reaction_to") == n), None) for p in PERSONS} for n in ("P003", "P004")}}
    zero = [k for k, v in sh.items() if v[0] > 0 and v[2] == 0]
    out = {"v24_views": views, "shapes": {"n": len(sh), "n_with_area": sum(v[0] > 0 for v in sh.values()), "area_but_not_connected": zero, "values": sh, "note": "P004 の配置に重ねた値。芝生と重なる広場の形も含む（重なる形は案として選べない）", "on_initial_layout": {"values": sh0, "area_but_not_connected": [k for k, v in sh0.items() if v[0] > 0 and v[2] == 0]}, "strip_width_m": O12.SET["paving"]["strip_w_m"]}, "support_side": {"item_uses": "一続きの面積（幅 6 m）", "value_P003": E["measurer"].value(st["proposals"][2]["state"], "surf_paved", None), "value_P004": E["measurer"].value(p3["state"], "surf_paved", None)},
           "display": disp, "fh_iprime_bodies_same": {r: sha(a, r) == sha(b, r) and bool(sha(a, r)) for r in ("FH", "I")}, "n_bodies": {r: len(sha(b, r)) for r in ("P", "FH", "I")}, "persona_bodies_same_except_quantities": same_p, "halted": {k: v["halted"] for k, v in res.items()}, "scan_ok": {k: v["scan_ok"] for k, v in res.items()}, "south_gathering_place": south,
           "figure_line": "・".join(f"{q['label']} {q['value']:g}{q['unit']}" for q in b["proposals"][0]["public_quantities"].values()),
           "impact_and_alternatives": [
               f"支援側（B）: 満足度は一続きの面積から作るので、総面積があっても一続きが 0 の形（初期配置に置いた時で {sum(1 for v in sh0.values() if v[0] > 0 and v[2] == 0)} 種。幅 3 m の通路とトイレの周りを含む）は、舗装の希望に対して『なし』と同じ点になる。南側の通路の希望があっても、その形を選ぶ理由が採点に出ない",
               "代替案 A（表示だけ）: 本人役に両方の面積を示す。採点・FH は変えない。今回の第一候補", "代替案 B: 舗装の希望を『通路・歩きやすさ』と『広場としての広がり』に分け、通路は幅の条件を下げた面積か、場所ごとの有無で採点する。満足度の関数の変更なので、別の承認と比較が要る",
               "代替案 C: FH にも同じ 2 つの数値を渡す。今は FH に面積の数値がないので、本人役と FH の情報の差を小さくできるが、両方式の入力の条件が変わる"]}
    out["caption"] = {k: Q25.caption_fit(v["figure"]) for k, v in res.items()}
    shutil.rmtree(root)
    return out


def judge(o):
    c, v = COND["criteria"], o["v24_views"]
    late = [x for x in v["persona"] if int(x["proposal"][1:]) >= 4]
    return {c[0]: len(v["persona"]) == 20 and len(late) == 14 and all(x["text_value"] == 0.0 == x["figure_line_value"] and abs(x["paving_drawn_m2"] - 75.0) < 0.5 for x in late) and len(v["fh"]) == 10 and all(x["area_numbers"] == 0 == x["quantity_fields"] for x in v["fh"]),
            c[1]: all(a >= b - 1e-6 and b >= d - 1e-6 for a, b, d in [*o["shapes"]["values"].values(), *o["shapes"]["on_initial_layout"]["values"].values()]) and "south_path" in o["shapes"]["area_but_not_connected"], c[2]: bool(o["display"]) and all(x["shown"] == x["figure_line"] == x["measured"] and abs(x["shown"][0] - x["evaluator"]) < 1.0 for x in o["display"]) and any(x["shown"][0] > 0 for x in o["display"]),
            c[3]: all(o["fh_iprime_bodies_same"].values()) and all(o["persona_bodies_same_except_quantities"].values()), c[4]: not any(o["halted"].values()) and all(o["scan_ok"].values()), c[5]: o["south_gathering_place"]["bench_and_table_exist_in_south"] and o["south_gathering_place"]["existing_indicator"]["value"] == 0.0 and o["south_gathering_place"]["reactions_to_P003_P004"]["P004"] == {"X": "request_change", "Y": "accept"}}


POST7 = "P7（事後） 案の表示の図で、数量の行の全体が図の中に収まり、本文と同じ値が読める"


def cmd_paving(a):
    M.conditions(UNIT, COND)
    M.posthoc_add({"id": "PH25-1", "unit": UNIT, "what": "最初の正式な実行の図では、数量の行が右端で切れて『うち…』の値が読めなかった（値の照合の判定には出ない）。行を 2 行に分け、画素で収まりを確かめる P7 を足した",
                   "correction": "条件の前の試しの記録（2026-12-22 20:25）の『図の行に収まることを確かめた』は誤り。その時は図を見ていなかった", "effect": "P1〜P6 の判定の基準は変えない。最初の結果 v4_paving.json は残し、直した結果は別名で保存する"})
    with M.Unit(UNIT, files=FILES_P, impl_files=IMPL_P, implemented="quantities25（舗装の総面積と一続きの面積の表示の案）") as u:
        fig = M.RUN25 / "v4" / "proposed_display_P001_two_lines.png"
        out = run_all(SM.source_state(), SM.EN.env21("CS2"), fig)
        crit = judge(out)
        crit[POST7] = out["caption"]["proposed"]["fits"]
        u.criteria = crit
        u.save("v4/v4_paving.json", M.head(UNIT, "paving_display", FILES_P, criteria=dict(crit), figure=M.rel(fig) if hasattr(M, "rel") else fig.name, **out))
        u.unverified = ["本人役の LLM が二つの数値をどう読むか", "FH への数値の追加・満足度の変更の効果"]
    M.show(u.criteria)


COMMANDS = {"paving": cmd_paving}
