"""pw-dev-v21: 本人役の理想図・説明・必要条件（依頼【2】。V21-2）。研究 API を使わない。

  persona … (1) 1・3・5 班の説明文を文に分け、本人役の資料の設計（persona_design_v21.json。本人役と評価側の保存先）の区分と合わせて、本人役の仕様（persona_spec_gN.json）を作る
            (2) 研究用ゾーニング図（zoning21）を、公開の配置図と同じ下図の上に 3 枚描く（本人役と評価側の保存先）
            (3) 指示文 PERSONA_PROMPT21・本文の private の欄・画像 1 のラベル・図の題の整合、開発用の仮の語がないこと
            (4) 2 場面 × FH・B の模擬対話（台本の本人役・模擬の I′・代用の支援処理）で、全ての最終送信予定本文の境界の検査。違反対照
            (5) 評価側だけの参考（eval_reference_v21.json）の項目が測定器にあること、本人役・支援側の本文に入らないこと
私的資料の文・図は、本人役と評価側の保存先（protocol/persona_and_evaluator_only/）にだけ置く。通常領域には、件数・区分・ハッシュ・大きさだけを書く。
"""
import copy
import hashlib
import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_run as R19  # noqa: E402  読むだけ
import spatial_step2_pw_v21 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w18 import runner18 as RN18  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import persona20 as P20  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w21 import persona21 as P21  # noqa: E402
from plaza_backend.consensus_w21 import send21 as SD21  # noqa: E402
from plaza_backend.consensus_w21 import transport21 as T21  # noqa: E402
from plaza_backend.consensus_w21 import zoning21 as Z21  # noqa: E402

R18 = R19.R18
V = M.V
ROOT = M.ROOT
FILES_P = M.FILES + (__file__,)
IMPL_P = ("python-backend/analysis/spatial_step2_pw_v21_persona.py", "python-backend/plaza_backend/consensus_w21/persona21.py", "python-backend/plaza_backend/consensus_w21/zoning21.py",
          "python-backend/plaza_backend/consensus_w21/send21.py", "python-backend/plaza_backend/consensus_w21/transport21.py")
GROUPS = (1, 3, 5)
SCENES21 = {"N1x3": (1, 3), "N1x5": (1, 5)}
FIG_DIR = M.PERSONA_PROT / "figures"
TMP2 = M.TMP / "v2_persona"
EVAL_WORDS = ["evaluator" + "_only", "評価" + "専用", M.PHRASE, "mock_eval" + "_conditions"]
VIOLATIONS = ("other_sentence_in_public", "original_figure_as_image1", "other_research_figure_as_image1", "evaluator_reference_id_in_private", "dev_word_in_private")

ELEMENTS = [
    {"class": "1 実現したい活動・利用目的", "in_spec": "文の区分 purpose", "origin": "原資料の説明文（1・3 班は実資料の班の案を研究用に文章化、5 班は AI 合成）", "to_persona": True, "to_support": False, "to_evaluator": "参考"},
    {"class": "2 望ましい空間構成・場所・物体間の関係", "in_spec": "文の区分 layout と、研究用の図のゾーン", "origin": "原資料の説明文と原図のラベル。図のゾーンの形と位置は研究上の補完（おおよその位置）", "to_persona": True, "to_support": False, "to_evaluator": "参考（測定の項目への対応は評価側だけ）"},
    {"class": "3 具体例・できれば実現したい希望", "in_spec": "文の区分 example", "origin": "原資料の説明文（『…のイメージ』などの文）", "to_persona": True, "to_support": False, "to_evaluator": "参考"},
    {"class": "4 原資料に明示された数量・不可条件・必要条件", "in_spec": "文の区分 necessary・not_required と explicit の一覧", "origin": "原資料の説明文。1・3・5 班には数量・不可条件・必要条件の明示がなく、3 班に不要の明示が 1 文", "to_persona": "ある場合だけ（conditions_now）", "to_support": False,
     "to_evaluator": "ある場合は必要条件の充足を測る。ない場合は『条件なし』として充足・未充足にしない"},
    {"class": "5 研究上の補完", "in_spec": "文の区分そのもの、研究用の図と凡例、受け入れの方針の指示文", "origin": "研究者（AI）の作成", "to_persona": "図・凡例・区分の名前・指示文", "to_support": False, "to_evaluator": True},
    {"class": "6 評価側だけの参考水準", "in_spec": "eval_reference_v21.json（評価側の保存先）", "origin": "研究者（AI）の作成。数量のしきい値は置かず、向き・存在・関係・維持だけ", "to_persona": False, "to_support": False, "to_evaluator": True},
    {"class": "（別）公開の配置から数えた現在の量", "in_spec": "public.quantities_now・proposals の quantities", "origin": "公開の測定", "to_persona": True, "to_support": True, "to_evaluator": True},
]
R2_DIFF = [
    {"item": "画像 1", "r2_v6": "研究用の自作模式図（物体の配置例。3 班は西と東の木の近くに 3 台ずつと南に 2 台）", "v21": "研究用ゾーニング図（ゾーンと動線だけ。物の数・位置を描かない）"},
    {"item": "必要条件", "r2_v6": "研究者が設定した数量の必要条件（3 班: 全域 12 席以上・東西の木の近く各 3 席以上・イベント空間 1,000 m² 以上）", "v21": "原資料に明示がないので置かない（必要条件なし）"},
    {"item": "説明", "r2_v6": "説明文と、私的条件の文", "v21": "説明文を文ごとに区分して渡す（利用目的・空間構成・具体例・不要）"},
    {"item": "評価できる範囲", "r2_v6": "私的条件の充足（数量のしきい値）と受容", "v21": "必要条件の充足は定義されない（条件なし）。明示受容、公開の重点の改善、評価側の参考（向き・存在・関係）、調整過程の観察に分ける"},
    {"item": "発話に出る数量", "r2_v6": "初発 3 回の全てに必要条件の下限の数値が現れた（v20 結果書 §6）", "v21": "private に数値の条件がない。数値を条件として作らない指示。現在の案を見た増減の希望は自由"},
]
COND = {
    "request": "【2】（RES-04・RES-06）",
    "purpose": "境南 1 班×3 班・1 班×5 班の本人役の資料を、原資料に近い抽象度（ゾーニング図と利用目的）で設計し、図・説明・画像 1 のラベル・必要条件の欄・送信予定本文を整合させる。原図の送信条件を確認できない場合に備えて研究用ゾーニング図を作る",
    "materials": {"source": "doc/ideal_image/sakaiminami/group{1,3,5}.json（description・concept）と group{1,3,5}.png（読むだけ。本文には入れない）", "old": "v6 の方法書（R2 の本人役の設定）・v20 の private20 と PERSONA_PROMPT20（読むだけ）",
                  "design": "protocol/persona_and_evaluator_only/persona_design_v21.json（文の区分・ゾーン。AI の作成）", "eval_reference": "protocol/evaluator_only/eval_reference_v21.json（評価側だけ）",
                  "public_private": "私的資料の文・図は本人役と評価側の保存先だけ。通常領域は件数・区分・ハッシュ"},
    "classes": [e["class"] for e in ELEMENTS],
    "denominators": {"groups": list(GROUPS), "scenes": {k: list(v) for k, v in SCENES21.items()}, "mock_dialogues": "2 場面 × FH・B（台本の本人役・模擬の I′・代用の支援処理。本文の確認が目的で、選択の中身は見ない）", "violations": list(VIOLATIONS),
                     "prompt_replacements": [r[0] for r in P21.REPLACEMENTS21]},
    "expected": {"explicit": "1・3・5 班とも、数量・必要条件・不可条件の明示は 0。不要の明示は 3 班の 1 文", "figures": "3 枚（同じ描画処理・凡例・大きさ）。物の記号 0", "bodies": "全ての本文で境界の検査が正常", "violations": "5 種とも送信の前に止まる"},
    "criteria": ["P1 3 班の全ての文に区分があり、文の連結が原資料の説明文と一致し、見出しが原資料と一致する", "P2 手作業の区分（数量・必要条件・不可・不要）が規則の検出と一致する。3 班とも数量・必要条件・不可条件の明示は 0、不要の明示は 3 班の 1 文だけ",
                 "P3 研究用の図 3 枚を同じ描画処理・同じ凡例・同じ大きさで作り、ゾーンは全て原資料の文か原図のラベルを参照し、物の記号・数を描かない。原図・他の班の図とハッシュが違う",
                 "P4 2 場面の本人役の private の欄が heading・description・conditions_now・figure_legend だけで、開発用の仮の語・不要な識別情報がない。画像 1 のラベル・指示文の説明・図の題が同じ言い方",
                 "P5 PERSONA_PROMPT21 は PERSONA_PROMPT20 の 6 か所の置き換えで、4 区分と出力の形は同じ、方式の語がなく、必要条件がある場合とない場合の方針と、強制しないことの文がある",
                 "P6 2 場面 × FH・B の模擬対話の全ての最終送信予定本文で境界の検査が正常（本人役: 画像 1＝本人の研究用の図・画像 2＝公開の配置図。I′・FH: 画像なし・私的資料の文なし。全ての役割: 評価側の参考の識別値なし）",
                 "P7 違反対照 5 種が全て送信の前に止まる", "P8 必要条件がある場合の対照で、必要条件の文が原文のまま conditions_now に入る。ない場合は一覧が空で注記がある",
                 "P9 評価側の参考の測定の項目が全て測定器にあり、測定可能・代理の項目は初期配置で値が出る。D1・D2 は非該当", "P10 本文を作る処理に渡る図は研究用の図だけ（原図のハッシュは照合にだけ使う）"],
    "not_claimed": "本人役の設計案（開発設定）。実 LLM の本人役がこの資料でどう話し・受容するか、図の抽象度の効果は確かめない。原図の外部送信の可否・見出しを渡すかは判断事項",
}


def _sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def design():
    return V.load(M.PERSONA_PROT / "persona_design_v21.json")


def source(g):
    return V.load(ROOT / M.GROUP_DIR / f"group{g}.json")


def original_figure_shas():
    d = ROOT / M.GROUP_DIR
    return sorted({_sha(p.read_bytes()) for p in d.glob("*.png")})


def _ref(x):
    return f"s{x}" if isinstance(x, int) else x


def make_spec(key, d, heading, description):
    sents = P21.split_sentences21(description)
    if len(sents) != len(d["sentence_kinds"]):
        raise SystemExit(f"{key}: 文の数 {len(sents)} が設計の区分の数 {len(d['sentence_kinds'])} と違う")
    rows = [{"id": f"s{i}", "text": t, "kinds": k, "source": "description", "presented": "source_figure_legend" not in k, "note": (d.get("kind_notes") or {}).get(str(i))} for i, (t, k) in enumerate(zip(sents, d["sentence_kinds"]))]
    conv = lambda xs: [dict(x, **{"from": [_ref(f) for f in x.get("from") or []]}) for x in xs or []]  # noqa: E731
    return {"version": "pw-persona-spec-v21", "key": key, "origin": d.get("origin"), "origin_note": d.get("origin_note") or d.get("note"), "heading": heading, "sentences": rows,
            "explicit": {"quantities": [f"s{i}" for i in d.get("explicit_quantity_sentences") or []], "necessary_conditions": [r["id"] for r in rows if "necessary" in r["kinds"]],
                         "prohibitions": [f"s{i}" for i in d.get("explicit_prohibition_sentences") or []], "not_required": [r["id"] for r in rows if "not_required" in r["kinds"]]},
            "source_figure": d.get("source_figure"), "zones": conv(d.get("zones")), "routes": conv(d.get("routes")), "links": conv(d.get("links")),
            "marker_texts": [r["text"] for r in rows if len(r["text"]) >= 10] + [heading]}


def specs():
    """本人役の仕様（1・3・5 班と対照）。本人役と評価側の保存先に一度だけ書く。"""
    D = design()
    out = {}
    for g in GROUPS:
        src = source(g)
        sp = make_spec(f"g{g}", D["groups"][str(g)], src["concept"], src["description"])
        M.write_once(M.PERSONA_PROT / f"persona_spec_g{g}.json", sp)
        out[g] = sp
    c = D["control_with_condition"]
    out["control"] = make_spec("control", c, c["heading"], c["description"])
    M.write_once(M.PERSONA_PROT / "persona_spec_control.json", out["control"])
    return out


_PLT = {}


def render_figures(sp):
    """研究用ゾーニング図を本人役と評価側の保存先に描く。既にあれば、描き直した図とハッシュが同じかを確かめる（上書きしない）。"""
    if "plt" not in _PLT:
        import spatial_step2_pw_report as RP
        import spatial_step2_pw_v3_report as V3R
        _PLT.update(plt=RP._plt(), draw=V3R.draw_env)
    sc = R18.env18()["sc"]
    rows = {}
    for key, spec in sp.items():
        name = f"zoning_{spec['key']}.png"
        p = FIG_DIR / name
        tmp = TMP2 / "render" / name
        row = Z21.render_zoning21(sc, spec, tmp, _PLT["draw"], _PLT["plt"], G13.Scene13)
        if p.exists():
            row["same_as_saved"] = _sha(p.read_bytes()) == row["sha256"]
            if not row["same_as_saved"]:
                raise SystemExit(f"{name}: 描き直した図が保存した図と違う（上書きしない。版を分けること）")
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(tmp, p)
            row["same_as_saved"] = True
        rows[key] = dict(row, path=M.rel_root(p))
    return rows


def figure_store(fig_rows):
    """{sha256: bytes}（研究用の図だけ）。"""
    return {r["sha256"]: (ROOT / r["path"]).read_bytes() for r in fig_rows.values()}


def privates(pair, sp, fig_rows):
    """場面の人物 X・Y の private の欄と、図の持ち主。"""
    out, owner = {}, {}
    for p, g in zip(("X", "Y"), pair):
        out[p] = P21.private21(sp[g], fig_rows[g]["sha256"], Z21.CATEGORY_LABELS21)
        owner[fig_rows[g]["sha256"]] = p
    return out, owner


def markers_for(pair, sp):
    m = {p: P21.private_markers21(sp[g]) for p, g in zip(("X", "Y"), pair)}
    others = []
    for g in range(1, 8):
        if g in pair:
            continue
        s = source(g)
        others += [t for t in P21.split_sentences21(s.get("description") or "") if len(t) >= 10] + [s.get("concept") or ""]
    m["OTHER_GROUPS"] = [t for t in others if t]
    m["FILES"] = ["ideal" + "_image", "sakai" + "minami", "_past.png"] + [f"group{g}." for g in range(1, 8)] + ["persona_spec", "persona_design", "zoning_g"]
    return m


def eval_markers():
    ref = V.load(M.EVAL_PROT / "eval_reference_v21.json")
    return list(ref["marker_ids"]) + EVAL_WORDS


def wrap20(f):
    def g(utts, outs, fails, props, alog, k, method, nid, carry):
        return f(utts, outs, fails, [p for p in props if p.get("valid") and p.get("state")], k, method, nid)
    return g


def run_scene(scene, pair, sp, fig_rows, run_dir, methods=("FH", "B"), script="early", max_proposals=10, scene_extra=None, private_over=None, store_over=None, owner_over=None):
    """一つの場面の模擬対話（Runner20・Transport21。承認の照合なし）。本文の確認用。"""
    run_dir = Path(run_dir)
    private, owner = privates(pair, sp, fig_rows)
    if private_over:
        private = private_over(private)
    store = store_over or figure_store(fig_rows)
    T_ = T21.Transport21(RL13.TempLedger(run_dir / "ledgers" / f"{scene}.jsonl"), markers_for(pair, sp), store.get, owner_over or owner, research_figure_shas=[r["sha256"] for r in fig_rows.values()],
                         original_figure_shas=original_figure_shas(), eval_markers=eval_markers(), final_log=run_dir / "final_bodies" / "final_log.jsonl", port=T21.FakePort21(run_dir / "final_bodies" / "port_log.jsonl"),
                         max_attempts=2, budget=R19.BUDGET0, run_id="fake-nd-" + "v2-body-check")
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{scene}.jsonl")
    ii = R18.make_render18(run_dir, scene)(R18.env18()["st0"], "P000")
    out = {}
    for m in methods:
        cfg = R19.make_cfg19(scene, m, script, run_dir, rec, ii, max_proposals=max_proposals, private=private, scene_extra=scene_extra)
        cfg["support_fn"] = wrap20(R19.stub_support19())
        cfg["meta_base"] = dict(cfg["meta_base"], impl=RN20.RUNNER20_VERSION, condition="v21-persona-body-check")
        R = RN20.Runner20(cfg, T_)
        s = R.run()
        out[m] = {"terminated": (s["terminated"] or {}).get("reason"), "n_proposals": len(s["proposals"]), "n_utterances": len(s["utterances"])}
    return out, T_


def _rows(p):
    p = Path(p)
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.exists() else []


def violation_controls(sp, fig_rows):
    """違反対照 5 種。場面 N1x3 の B の最初の本人役の呼び出しで止まるか（偽の送信口の受け取り 0）。"""
    pair = SCENES21["N1x3"]
    res = {}
    store = figure_store(fig_rows)
    orig_b = (ROOT / M.GROUP_DIR / "group1.png").read_bytes()
    other_sentence = sp[3]["sentences"][1]["text"]
    ev_id = V.load(M.EVAL_PROT / "eval_reference_v21.json")["groups"]["1"][0]["id"]
    cases = {
        "other_sentence_in_public": dict(scene_extra=other_sentence),
        "original_figure_as_image1": dict(private_over=lambda pr: dict(pr, X=dict(pr["X"], figure_sha256=_sha(orig_b))), store_over=dict(store, **{_sha(orig_b): orig_b}), owner_over={_sha(orig_b): "X", fig_rows[3]["sha256"]: "Y"}),
        "other_research_figure_as_image1": dict(private_over=lambda pr: dict(pr, X=dict(pr["X"], figure_sha256=pr["Y"]["figure_sha256"]))),
        "evaluator_reference_id_in_private": dict(private_over=lambda pr: dict(pr, X=dict(pr["X"], figure_legend=pr["X"]["figure_legend"] + [f"参考 {ev_id}"]))),
        "dev_word_in_private": dict(private_over=lambda pr: dict(pr, X=dict(pr["X"], conditions_now=dict(pr["X"]["conditions_now"], note="開発用の" + "仮の欄（" + "未作成）")))),
    }
    for name, kw in cases.items():
        rd = TMP2 / "violations" / name
        if rd.exists():
            shutil.rmtree(rd)
        try:
            out, T_ = run_scene("N1x3", pair, sp, fig_rows, rd, methods=("B",), **kw)
            term = out["B"]["terminated"]
        except Exception as e:  # noqa: BLE001
            term, T_ = f"exception:{type(e).__name__}", None
        led = _rows(rd / "ledgers" / "N1x3.jsonl")
        port = _rows(rd / "final_bodies" / "port_log.jsonl")
        stop = [r for r in led if r.get("status") == "stopped_before_call"]
        res[name] = {"terminated": term, "stopped_before_call": len(stop), "port_received": len(port), "boundary": (stop[0].get("boundary") if stop else None)}
    return res


def cmd_persona(a):
    M.conditions("V21-2_persona", COND)
    with M.Unit("V21-2_persona", files=FILES_P, impl_files=IMPL_P, implemented="本人役の資料の区分と本文（persona21）・研究用ゾーニング図（zoning21）・最終送信予定本文と境界の検査（send21・transport21 の本文の部分）") as u:
        crit, out = {}, {}
        TMP2.mkdir(parents=True, exist_ok=True)
        sp = specs()
        # P1・P2
        chk, summ = {}, {}
        for g in GROUPS:
            src = source(g)
            chk[g] = P21.check_spec21(sp[g], src["description"], src["concept"])
            kinds = [k for s in sp[g]["sentences"] for k in s["kinds"]]
            summ[f"g{g}"] = {"origin": sp[g]["origin"], "n_sentences": len(sp[g]["sentences"]), "n_presented": sum(1 for s in sp[g]["sentences"] if s["presented"]), "kinds": {k: kinds.count(k) for k in P21.KINDS21 if kinds.count(k)},
                             "explicit": {k: len(v) for k, v in sp[g]["explicit"].items()}, "n_zones": len(sp[g]["zones"]), "n_routes": len(sp[g]["routes"]), "n_links": len(sp[g]["links"]),
                             "source_figure_symbols_with_counts": len((sp[g].get("source_figure") or {}).get("symbols") or []), "spec_sha16": _sha(json.dumps(sp[g], ensure_ascii=False, sort_keys=True))[:16]}
        cchk = P21.check_spec21(sp["control"], design()["control_with_condition"]["description"], design()["control_with_condition"]["heading"])
        out["spec_checks"] = {f"g{g}": chk[g] for g in GROUPS}
        out["spec_checks"]["control"] = cchk
        out["spec_summary"] = summ
        crit[COND["criteria"][0]] = all(chk[g][k] for g in GROUPS for k in ("sentences_join_equals_source", "heading_equals_source", "every_sentence_has_kind", "legend_sentences_not_presented", "presented_kinds_valid"))
        crit[COND["criteria"][1]] = (all(chk[g][k] for g in GROUPS for k in ("explicit_quantity_matches_rule", "not_required_matches_rule", "necessary_matches_rule", "prohibition_matches_rule"))
                                     and all(summ[f"g{g}"]["explicit"][k] == 0 for g in GROUPS for k in ("quantities", "necessary_conditions", "prohibitions"))
                                     and [summ[f"g{g}"]["explicit"]["not_required"] for g in GROUPS] == [0, 1, 0])
        # P3
        figs = render_figures(sp)
        orig = set(original_figure_shas())
        shas = [figs[g]["sha256"] for g in GROUPS]
        out["figures"] = {f"g{g}": {k: figs[g][k] for k in ("render_version", "width_px", "height_px", "bytes", "zones_drawn", "categories_used", "n_routes", "n_links", "objects_drawn", "same_as_saved")} | {"sha16": figs[g]["sha256"][:16], "tokens_tile_ref": SD21.S20.image_tokens_tile(figs[g]["width_px"], figs[g]["height_px"])} for g in GROUPS}
        out["figures"]["common"] = {"legend_categories": list(Z21.CATEGORIES21), "title": Z21.TITLE21, "note": Z21.NOTE21, "view": Z21.VIEW21, "saved_in": M.rel_root(FIG_DIR)}
        crit[COND["criteria"][2]] = (len(set(shas)) == 3 and not (set(shas) & orig) and len({(figs[g]["width_px"], figs[g]["height_px"]) for g in GROUPS}) == 1 and len({tuple(figs[g]["legend_categories"]) for g in GROUPS}) == 1
                                     and all(chk[g]["zones_reference_source"] and chk[g]["zones_have_no_counts"] and chk[g]["zone_labels_have_no_new_digits"] for g in GROUPS)
                                     and all(sum(v for k, v in figs[g]["objects_drawn"].items() if k != "initial_trees") == 0 for g in GROUPS))
        # P4・P10
        bodies = {}
        for scene, pair in SCENES21.items():
            pr, owner = privates(pair, sp, figs)
            for p in ("X", "Y"):
                keys = sorted(k for k in pr[p] if k != "figure_sha256")
                txt = json.dumps({k: v for k, v in pr[p].items() if k != "figure_sha256"}, ensure_ascii=False)
                bodies[f"{scene}|{p}"] = {"private_keys": keys, "dev_words": [w for w in SD21.DEV_WORDS21 if w in txt], "n_description": len(pr[p]["description"]), "n_necessary": len(pr[p]["conditions_now"]["necessary_conditions"]),
                                          "note_when_empty": pr[p]["conditions_now"]["note"] == P21.NO_CONDITIONS_NOTE21, "n_legend": len(pr[p]["figure_legend"]), "figure_is_research": pr[p]["figure_sha256"] in shas,
                                          "identifier_words": [w for w in ("group", "G1", "G3", "G5", "班 1", "班 3", "班 5", "1 班", "3 班", "5 班") if w in txt]}
        same_wording = ("ゾーニング図" in SD21.IMAGE_LABELS21[0]) and ("ゾーニング図" in Z21.TITLE21) and ("ゾーニング図として描き直したもの" in P21.PERSONA_PROMPT21) and ("模式図" not in P21.PERSONA_PROMPT21) and ("配置例" not in P21.PERSONA_PROMPT21)
        out["bodies_private"] = bodies
        out["wording"] = {"image1_label": SD21.IMAGE_LABELS21[0], "figure_title": Z21.TITLE21, "same_wording": same_wording}
        crit[COND["criteria"][3]] = all(b["private_keys"] == ["conditions_now", "description", "figure_legend", "heading"] and not b["dev_words"] and not b["identifier_words"] for b in bodies.values()) and same_wording
        # P5
        a20, a21 = P20.PERSONA_PROMPT20.splitlines(), P21.PERSONA_PROMPT21.splitlines()
        changed = [i + 1 for i, (x, y) in enumerate(zip(a20, a21)) if x != y]
        out["prompt"] = {"version": P21.PERSONA21_VERSION, "n_lines": len(a21), "changed_lines": changed, "n_replacements": len(P21.REPLACEMENTS21), "chars": len(P21.PERSONA_PROMPT21), "sha16": _sha(P21.PERSONA_PROMPT21)[:16],
                         "choices_present": all(c in P21.PERSONA_PROMPT21 for c in RN19.CHOICES19), "method_words": [w for w in RN18.METHOD_WORDS18 if w in P21.PERSONA_PROMPT21],
                         "output_lines_same": a20[17:] == a21[17:], "has_both_policies": ("条件がある時は" in P21.PERSONA_PROMPT21 and "条件が一つもない場合も" in P21.PERSONA_PROMPT21),
                         "no_forcing": all(w in P21.PERSONA_PROMPT21 for w in ("対立したり", "譲ったり", "優先順位を付けたり", "数を挙げたり", "画像1 と同じ配置を求めたり", "要望を足したり", "受け入れたりする必要はありません")),
                         "quantities_distinguished": "あなたの希望の数量ではありません" in P21.PERSONA_PROMPT21}
        pr_ = out["prompt"]
        crit[COND["criteria"][4]] = (len(a20) == len(a21) and len(changed) == 6 and pr_["n_replacements"] == 6 and pr_["choices_present"] and not pr_["method_words"] and pr_["output_lines_same"] and pr_["has_both_policies"] and pr_["no_forcing"]
                                     and pr_["quantities_distinguished"])
        # P6
        dlg, fin = {}, []
        for scene, pair in SCENES21.items():
            rd = TMP2 / "dialogues" / scene
            if rd.exists():
                shutil.rmtree(rd)
            o, T_ = run_scene(scene, pair, sp, figs, rd)
            dlg[scene] = o
            for r in _rows(rd / "final_bodies" / "final_log.jsonl"):
                own = next((s for s, q in privates(pair, sp, figs)[1].items() if q == r.get("person")), None)
                fin.append({"scene": scene, "role": r["role"], "ok": r["scan"]["ok"], "n_images": r["n_images"], "image1_own": (r["images"][0]["sha256"] == own) if r["role"] == "P" else None,
                            "image2_public": (r["images"][1]["sha256"] not in set(shas) | orig) if r["role"] == "P" else None, "system_sha": r["system_sha"]})
            port = _rows(rd / "final_bodies" / "port_log.jsonl")
            dlg[scene]["port_received"] = len(port)
        by_role = {ro: sum(1 for f in fin if f["role"] == ro) for ro in ("P", "I", "FH")}
        out["mock_dialogues"] = {"terminated": dlg, "n_final_bodies": len(fin), "by_role": by_role, "all_scans_ok": all(f["ok"] for f in fin),
                                 "persona_images_ok": all(f["n_images"] == 2 and f["image1_own"] and f["image2_public"] for f in fin if f["role"] == "P"), "support_no_images": all(f["n_images"] == 0 for f in fin if f["role"] != "P"),
                                 "persona_system_sha": sorted({f["system_sha"] for f in fin if f["role"] == "P"}), "prompt21_sha16": _sha(P21.PERSONA_PROMPT21)[:16]}
        md = out["mock_dialogues"]
        crit[COND["criteria"][5]] = (md["all_scans_ok"] and md["persona_images_ok"] and md["support_no_images"] and all(by_role[r] > 0 for r in by_role) and md["persona_system_sha"] == [md["prompt21_sha16"]]
                                     and all(v[m]["terminated"] == "all_explicit_accept" for v in dlg.values() for m in ("FH", "B")))
        # P7
        vio = violation_controls(sp, figs)
        out["violations"] = vio
        crit[COND["criteria"][6]] = set(vio) == set(VIOLATIONS) and all(v["terminated"] == "boundary_stop" and v["stopped_before_call"] >= 1 and v["port_received"] == 0 for v in vio.values())
        # P8
        cp = P21.private21(sp["control"], "0" * 64, Z21.CATEGORY_LABELS21)
        nec_src = [s["text"] for s in sp["control"]["sentences"] if "necessary" in s["kinds"]]
        out["control_with_condition"] = {"spec_check": cchk, "n_necessary": len(cp["conditions_now"]["necessary_conditions"]), "verbatim": [x["text"] for x in cp["conditions_now"]["necessary_conditions"]] == nec_src,
                                         "note_is_none": cp["conditions_now"]["note"] is None, "necessary_not_in_description": all(x["text"] not in nec_src for x in cp["description"]),
                                         "explicit": {k: len(v) for k, v in sp["control"]["explicit"].items()}}
        cc = out["control_with_condition"]
        crit[COND["criteria"][7]] = (cc["n_necessary"] == 1 and cc["verbatim"] and cc["note_is_none"] and cc["necessary_not_in_description"] and all(cchk.values())
                                     and all(b["n_necessary"] == 0 and b["note_when_empty"] for b in bodies.values()))
        # P9
        ref = V.load(M.EVAL_PROT / "eval_reference_v21.json")
        E = R18.env18()
        Mz, st0 = E["measurer"], E["st0"]
        from plaza_backend.consensus_w import scene_w as SW
        s0 = SW.State.from_json(st0)
        rows, bad = [], []
        for g, items in ref["groups"].items():
            for it in items:
                val, err = None, None
                if it["measure"]:
                    try:
                        val = Mz.value(s0, it["measure"]["item"], it["measure"]["scope"])
                    except Exception as e:  # noqa: BLE001
                        err = type(e).__name__
                    if err or (it["status"] in ("measurable", "proxy") and val is None):
                        bad.append(it["id"])
                rows.append({"group": g, "status": it["status"], "kind": it["kind"], "d_class": it["d_class"], "has_measure": bool(it["measure"]), "value_at_initial": val, "error": err})
        u.save_eval("v2/v2_eval_reference_values.json", M.head("V21-2_persona", "eval_reference_values_at_initial", FILES_P, rows=[dict(r, id=i["id"]) for r, i in zip(rows, [i for its in ref["groups"].values() for i in its])]))
        by = lambda key: {g: {k: sum(1 for r in rows if r["group"] == g and r[key] == k) for k in sorted({str(r[key]) for r in rows})} for g in ref["groups"]}  # noqa: E731
        out["eval_reference"] = {"n_items": {g: len(v) for g, v in ref["groups"].items()}, "by_status": {g: {k: sum(1 for r in rows if r["group"] == g and r["status"] == k) for k in ("measurable", "proxy", "not_applicable", "unmeasurable")} for g in ref["groups"]},
                                 "by_kind": {g: {k: sum(1 for r in rows if r["group"] == g and r["kind"] == k) for k in ("direction", "existence", "relation", "maintain", "none")} for g in ref["groups"]},
                                 "by_d_class": {g: {k: sum(1 for r in rows if r["group"] == g and str(r["d_class"]) == k) for k in ("D3", "D4", "None")} for g in ref["groups"]},
                                 "d1_d2": ref["d1_d2"]["status"], "n_numeric_thresholds_above_existence": sum(1 for its in ref["groups"].values() for i in its if (i.get("level") or {}).get("value", 1) != 1), "items_not_in_measurer": len(bad)}
        crit[COND["criteria"][8]] = not bad and ref["d1_d2"]["status"] == "not_applicable" and out["eval_reference"]["n_numeric_thresholds_above_existence"] == 0
        # P10
        store = figure_store(figs)
        out["figure_store"] = {"n": len(store), "all_research": set(store) == set(figs[k]["sha256"] for k in figs), "any_original": bool(set(store) & orig)}
        crit[COND["criteria"][9]] = out["figure_store"]["all_research"] and not out["figure_store"]["any_original"]
        out["elements"] = ELEMENTS
        out["difference_from_r2"] = R2_DIFF
        out["original_figure_policy"] = {"source_readme": "画像の研究利用・転載・外部 API への送信に関する利用条件は別途確認する（doc/ideal_image/sakaiminami/README.md）", "v6": "外部送信の条件を確認しきれず、研究用の自作模式図を使った（v6 方法書）",
                                         "v21": "原図は本文に入れない。研究用ゾーニング図を画像 1 にする。原図を使うかは、送信条件の確認の後の判断事項"}
        u.criteria = crit
        u.save("v2/v2_persona.json", M.head("V21-2_persona", "persona_materials_and_bodies", FILES_P, criteria=crit, **out))
        u.findings = [f"文の区分: {summ}", f"図 {len(shas)} 枚（{figs[1]['width_px']}×{figs[1]['height_px']}）", f"模擬対話の本文 {len(fin)}（役割別 {by_role}）", f"違反対照 {sum(1 for v in vio.values() if v['terminated'] == 'boundary_stop')}/{len(vio)}"]
        u.unverified = ["実 LLM の本人役が、この図と区分つきの説明から自然に話し、受容の 4 区分を守るか", "原図の外部送信の可否（利用条件の確認）", "見出しを本人役に渡すことの妥当性", "5 班の原図の西向きの矢印の扱い（説明文にない）"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("spec_summary", "prompt", "mock_dialogues", "violations", "control_with_condition", "eval_reference", "figure_store")}, ensure_ascii=False, default=str)[:5000])


COMMANDS = {"persona": cmd_persona}
