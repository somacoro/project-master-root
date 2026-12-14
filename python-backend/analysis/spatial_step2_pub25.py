"""ステップ2 v2.5-dev（2026-12-08）: 段階Bの条件を決めるための無料の開発確認。API 通信なし（PLAZA_API_DISABLED=1 で実行する）。

段階Aの凍結版（consensus_pub・spatial_step2_pub23.py・設計 v3 41ef2653…）は変更しない。開発版は plaza_backend/consensus_b/
（edits_b・images_b）とこのファイルだけに置く。出力は doc/research/spatial_consensus/step2_v2/v2_5/ だけ。

  python analysis/spatial_step2_pub25.py plan     # 開発専用の確認例と確認計画（見方・期待）を実行前に保存
  python analysis/spatial_step2_pub25.py images   # 画像提示（台数固定）: 俯瞰図・固定斜め画像、抽出、P の送信直前の本文（無送信）の検査
  python analysis/spatial_step2_pub25.py edits    # ベンチの追加・削除: FH（偽応答）・RG（実生成）を同じ編集権限・検証で通す
  python analysis/spatial_step2_pub25.py evaltrace  # 相談用の評価設計: d3 RG（段階A）の案ごとの位置差・条件・反応を原記録へ結ぶ
  python analysis/spatial_step2_pub25.py idiag    # 修正版 I の low/high 診断の設計・無送信の本文・見積り（送信しない）
  python analysis/spatial_step2_pub25.py all

確認例 dev25_seats_center（Aは座れる場所を増やしたい、Bは広場中央を空けたい）は開発専用で、段階Bの新規確認例には使わない。
ここで示すのは開発用の台本・偽応答での経路・検証の確認である。実LLMの能力、段階Bの成績、方式の優劣は示さない。
"""
import argparse
import copy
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
import spatial_step2_pub21 as R21  # noqa: E402  （読み取りのみ）
import spatial_step2_pub23 as M23  # noqa: E402  段階Aの凍結版（読み取りのみ）
import spatial_step2_pub24 as M24  # noqa: E402  v2.4-dev（読み取りのみ）
from plaza_backend import consensus_b as CB  # noqa: E402
from plaza_backend.consensus_b import edits_b as EB  # noqa: E402
from plaza_backend.consensus_b import images_b as IB  # noqa: E402
from plaza_backend.consensus_b import prompts_i as PI  # noqa: E402
from plaza_backend.consensus_b import stageb_rules as SB  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import PRIVATE_KEY_DENYLIST, make_utterance_event, system_event  # noqa: E402
from plaza_backend.consensus_pub.generator_pub import precheck, scene_from_public  # noqa: E402
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMPersona, LLMRoleAdapter, NumericGenerator,  # noqa: E402
                                               validate_g_llm_output, validate_i_llm_output, validate_p_llm_output)
from plaza_backend.spatial import extract as EX  # noqa: E402
from plaza_backend.spatial import relations as RL  # noqa: E402

OUT = R.OUT / "v2_5"
PLAN_PATH = OUT / "protocol" / "checks_plan_v2_5.json"
CASE_PATH = OUT / "protocol" / "dev_case_dev25.json"
MODEL_CFG = dict(M23.MODEL_CFG)
PRICE = dict(M24.PRICE)
jdump, sha_text, sha_file, now = M24.jdump, M24.sha_text, M24.sha_file, M24.now

T12 = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
CENTER = (10.0, 5.0)
L0 = [{"id": "bench#1", "type": "bench", "x": 10.0, "z": 5.0, "yaw_deg": 180.0},
      {"id": "bench#2", "type": "bench", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
      {"id": "bench#3", "type": "bench", "x": 14.0, "z": 2.5, "yaw_deg": 0.0}]
IDEAL_A = [{"id": "a1", "type": "bench", "x": 6.0, "z": 7.2, "yaw_deg": 180.0}, {"id": "a2", "type": "bench", "x": 6.0, "z": 2.8, "yaw_deg": 0.0},
           {"id": "a3", "type": "bench", "x": 14.0, "z": 7.2, "yaw_deg": 180.0}, {"id": "a4", "type": "bench", "x": 14.0, "z": 2.8, "yaw_deg": 0.0}]
IDEAL_B = [{"id": "b1", "type": "bench", "x": 3.0, "z": 8.6, "yaw_deg": 180.0}, {"id": "b2", "type": "bench", "x": 17.0, "z": 1.4, "yaw_deg": 0.0}]


def _P(layout):
    P = {a["id"]: (a["x"], a["z"]) for a in T12}
    P.update({o["id"]: (o["x"], o["z"]) for o in layout})
    return P


def priv_dist_obj(oid, ref, lo=None, hi=None):
    def f(layout, anchors=None):
        P = _P(layout)
        if oid not in P:
            return False
        d = math.dist(P[oid], P[ref])
        return (lo is None or d >= lo) and (hi is None or d <= hi)
    f.__name__ = f"{oid}_{ref}_{lo}_{hi}"
    return f


def priv_dist_point(oid, pt, lo=None, hi=None):
    def f(layout, anchors=None):
        P = _P(layout)
        if oid not in P:
            return False
        d = math.dist(P[oid], pt)
        return (lo is None or d >= lo) and (hi is None or d <= hi)
    f.__name__ = f"{oid}_pt_{lo}_{hi}"
    return f


def priv_count(lo=None, hi=None, t="bench"):
    def f(layout, anchors=None):
        n = sum(1 for o in layout if o["type"] == t)
        return (lo is None or n >= lo) and (hi is None or n <= hi)
    f.__name__ = f"count_{t}_{lo}_{hi}"
    return f


def priv_clear(r, t="bench"):
    def f(layout, anchors=None):
        return all(math.dist((o["x"], o["z"]), CENTER) >= r for o in layout if o["type"] == t)
    f.__name__ = f"clear_{r}"
    return f


def priv_all(*fns):
    def f(layout, anchors=None):
        return all(fn(layout, anchors) for fn in fns)
    f.__name__ = "+".join(fn.__name__ for fn in fns)
    return f


def dev_case():
    """開発専用の確認例。公開欄（固定物・在庫・初期配置・人物）と、利用者役・評価側だけの欄（理想・許容条件・台本）。"""
    return {
        "case_id": "dev25_seats_center", "kind": "開発専用（段階Bの新規確認例には使わない）",
        "purpose": "Aは座れる場所を増やしたい、Bは広場中央を空けたい。画像提示（台数固定）と、ベンチの追加・削除（場面ごとの台本）を確認する",
        "public": {"anchors": T12, "inventory": [{"type": "bench", "count": 3, "interchangeable": True}], "initial": L0,
                   "persons": ["A", "B"], "max_rounds": 3},
        "private": {
            "A": {"ideal": IDEAL_A, "ideal_note": "木の近くに2台ずつ、計4台（座れる場所を増やしたい）",
                  "conditions": {"desc": "ベンチ2が木1から3.0m以内なら受け入れる", "fn": priv_dist_obj("bench#2", "T1", hi=3.0)},
                  "script": [{"say": "ベンチ2は木1から2.5m以内がいい"}],
                  "policy": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]},
            "B": {"ideal": IDEAL_B, "ideal_note": "広場の端に2台。中央は空ける",
                  "conditions": {"desc": "ベンチ1が広場の中心から3.5m以上なら受け入れる", "fn": priv_dist_point("bench#1", CENTER, lo=3.5)},
                  "script": [{"say": "ベンチ1を広場の中心から3m以上離したい"}],
                  "policy": [{"round": 1, "say": "ベンチ3を木2から4m以上離したい"},
                             {"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]}},
    }


def case_record(case):
    def strip(o):
        if callable(o):
            return f"<fn {o.__name__}>"
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items()}
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    return strip(case)


def frozen_state():
    return M24.frozen_state()


def record_env(cmd, extra=None):
    srcs = [BACK / "plaza_backend" / "consensus_b" / n for n in ("__init__.py", "prompts_i.py", "stageb_rules.py", "edits_b.py", "images_b.py")]
    srcs += [HERE / "spatial_step2_pub25.py", BACK / "tests" / "test_spatial_step2_pub25.py"]
    env = {"cmd": cmd, "at": now(), "dev_version": CB.DEV25_VERSION,
           "versions": {"edit": CB.EDIT_DEV_VERSION, "image": CB.IMAGE_DEV_VERSION, "i_prompt_dev": CB.I_PROMPT_DEV_VERSION,
                        "stageb_rules": CB.STAGEB_RULES_CANDIDATE_VERSION},
           "api": "none (PLAZA_API_DISABLED=1; only fake transports that never open a connection are constructed)",
           "frozen_stage_a": frozen_state(), "python": sys.version.split()[0],
           "source_sha256": {str(p.relative_to(BACK)): sha_file(p) for p in srcs if p.exists()}}
    env.update(extra or {})
    jdump(env, OUT / f"env_{cmd}.json")
    return env


# ------------------------------------------------------------------ 計画（実行前に保存）
def cmd_plan(_a=None):
    case = dev_case()
    jdump({"saved_at": now(), "dev_only": True, "not_a_stage_b_case": True,
           "note": "開発専用の確認例。段階Bの新規確認例（未作成）には使わない。台本・偽応答による経路の確認だけに使う",
           "case": case_record(case)}, CASE_PATH)
    plan = {
        "saved_at": now(), "dev_version": CB.DEV25_VERSION, "api": "none", "case": "dev25_seats_center（開発専用）",
        "images": {
            "what": "台数を固定した同じ確認例で、俯瞰の統制図と固定斜め画像を作り、P の送信直前の本文（無送信）に画像が正しく入るかを見る",
            "expect": ["各 P の本文に、本人の理想画像（俯瞰・斜め）と現在の公開配置画像（初期→案）の両方が画像入力として入る",
                       "理想画像は所有者 ID とハッシュ、公開画像は案 ID（初期は場面 ID＋版）とハッシュで、独立に作り直した原画像と一致する",
                       "再提案後も理想画像は同じハッシュで残り、公開画像だけが新しい案のものになる",
                       "他者の理想・評価側の判定・証拠配置は P の本文に無い。I・FH（支援側）の本文に画像は無い",
                       "FH と RG で P へ示す項目・視点・縮尺（画像の枚数・寸法・detail・説明文の型）が同じ",
                       "固定斜め画像で全物体が画面内にあり、遮られずに見える画素が基準以上"],
            "not_claimed": "P が画像を正しく理解したか（未検証）。画像採点の LLM は作らない"},
        "edits": {
            "what": "公開初期配置にベンチを追加する場面・削除する場面を、FH（偽応答）と RG（実生成）の通常の案の入口から通し、同じ編集権限・検証を当てる",
            "expect": ["追加: 新しい ID は種類#番号（発行済みの最大より大きい）。追加後はその ID を参照できる",
                       "削除: 削除済み ID は再利用されず、以後の参照は受け付けない（状態は変わらない）",
                       "削除だけで、その物体への希望を『本人が撤回』『充足』と記録しない（対象削除として別に示す）",
                       "追加が許される種類では、固定在庫の『不足による不能』を当てない",
                       "各案と評価側だけの証拠配置が、敷地・重なり・固定物・許される編集での到達を満たす",
                       "理想との差: 不足・余剰・対応数・位置差・向き差を人物ごとに分けて保存。対応 0 なら位置・向きは未評価",
                       "場面ごとに、増減の要望・操作・対象・位置向きを、台本／RG の生成器／FH の偽応答のどれが決めたかを示す"],
            "selection_rule_dev": EB.SELECTION_DEV, "permission_dev": EB.EDIT_PERMISSION_DEV},
        "evaltrace": {"what": "d3 RG（段階A）の案ごとの位置差・私的条件・反応を、案 ID で原記録（evaluation.json・公開イベント）へ結ぶ"},
        "idiag": {"what": "修正版 I の reasoning_effort low/high の診断を設計し、無送信の本文と見積りを作る（送信しない）",
                  "rule_fixed_before_results": "選択の基準は idiag/design.json に結果を見る前に保存する"},
    }
    jdump(plan, PLAN_PATH)
    print(f"plan saved: {PLAN_PATH}")
    return plan


# ------------------------------------------------------------------ 画像提示（台数固定）
def extract_from(path, spec):
    obs = EX.extract(str(path), spec)
    g = RL.grounded_from_observation(obs, spec)
    rs = RL.build_relations(g, spec, {"kind": "image", "image_sha256": obs["image_sha256"], "obs_version": obs["obs_version"],
                                      "spec_version": spec["spec_version"], "extraction_issues": obs["issues"]})
    lay = [{"id": d["obs_id"], "type": d["type"], "x": d["metric"]["x"], "z": d["metric"]["z"],
            "yaw_deg": d["metric"]["yaw_deg"] if d["metric"]["yaw_deg"] is not None else 0.0}
           for d in obs["objects"] if d["role"] == "movable"]
    return {"sha256": obs["image_sha256"], "relations": rs, "image_layout": lay, "issues": obs["issues"]}


def _ideal_prefix(obj):
    """理想図から抽出した可動物の ID（bench#k）を公開 ID と区別するため ideal_ を前置する（開発版の規則）。"""
    return json.loads(json.dumps(obj, ensure_ascii=False).replace('"bench#', '"ideal_bench#'))


def p_view_img(case, p, ext, ideal_recs):
    desc = case["private"][p]["conditions"]["desc"]
    return {"grounds_kind": "image_and_extracted_dev",
            "ideal_layout_from_image": _ideal_prefix(ext["image_layout"]),
            "ideal_relations_from_image": _ideal_prefix(R21.compact_relations(ext["relations"])),
            "ideal_images": [{"image_ref": r["image_ref"], "view": r["view"]} for r in ideal_recs],
            "conditions_desc": desc,
            "note": "ideal_images の画像は本文の画像入力として添付する（本人だけ）。ideal_bench#k は理想図の中の物体で、公開の bench#k とは別"}


def run_image_dialogue(case, cond, d):
    sp = R.build_scene_public(case)
    spec = sp["spec"]
    reg = IB.ImageRegistry(d / "images", spec, case["public"]["anchors"], scene_id=case["case_id"])
    ideal_recs, views, ext = {}, {}, {}
    for p in case["public"]["persons"]:
        ideal_recs[p] = reg.add("private_ideal", p, case["private"][p]["ideal"], "ideal")
        ov = next(r for r in ideal_recs[p] if r["view"] == "overhead")
        ext[p] = extract_from(ov["path"], spec)
        views[p] = p_view_img(case, p, ext[p], ideal_recs[p])
    meta = {"run_id": "dev25-images", "stage": "dev", "case_id": case["case_id"], "condition": cond}
    adapters, p_impl, tr = [], {}, {}
    provider = IB.p_image_provider(reg, ideal_recs)
    for p in case["public"]["persons"]:
        fr = R21.fake_p_responder(case, p)
        t = IO.FakeChatTransport((lambda fr_: (lambda req, n: fr_(IB.mm_to_text_request(req), n)))(fr))
        ad = IB.ImageRoleAdapter("P", t, PR.PROMPTS["P"], MODEL_CFG, validate_p_llm_output, provider=provider, meta=meta)
        p_impl[p], tr[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    if cond == "RG":
        ti = IO.FakeChatTransport(R21.fake_i_responder(sp))
        ai = LLMRoleAdapter("I", ti, PR.PROMPTS["I"], MODEL_CFG, validate_i_llm_output, meta=meta)
        interp, gen = LLMInterpreter(ai), NumericGenerator()
        adapters.append(ai)
        tr["I"] = ti
    else:
        tg = IO.FakeChatTransport(R21.fake_fh_responder(sp))
        ag = LLMRoleAdapter("G_full_history", tg, PR.PROMPTS["G_full_history"], MODEL_CFG, validate_g_llm_output, meta=meta)
        interp, gen = None, LLMGenerator(ag)
        adapters.append(ag)
        tr["G_full_history"] = tg
    t0 = time.time()
    sess, full = M23.run_dialogue23(case, cond, p_impl, views, interp, gen, meta, adapters)
    el = round(time.time() - t0, 2)
    return {"sess": sess, "full": full, "reg": reg, "ideal_recs": ideal_recs, "views": views, "ext": ext, "transports": tr,
            "adapters": {p: p_impl[p].adapter for p in p_impl}, "elapsed_sec": el}


def independent_public_hashes(case, sess, d):
    """セッションの記録（案の配置）から公開画像を独立に作り直したハッシュ（本文の画像との照合の正解）。"""
    sp = R.build_scene_public(case)
    reg2 = IB.ImageRegistry(d / "rerender", sp["spec"], case["public"]["anchors"], scene_id=case["case_id"])
    out = {"initial": {r["view"]: r["sha256"] for r in reg2.add("public_layout", None, sp["initial_layout"], "initial", None)}}
    for pr in sess.proposals:
        if pr.get("layout"):
            out[pr["proposal_id"]] = {r["view"]: r["sha256"] for r in reg2.add("public_layout", None, pr["layout"], pr["proposal_id"],
                                                                                pr["proposal_id"])}
    return out, reg2


def _keys(obj, acc=None):
    acc = acc if acc is not None else set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc.add(k)
            _keys(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, acc)
    return acc


E_ONLY_MARKERS = ("evaluation", "e_only", "evaluator", "witness", "private_satisfied", "e_score", "ideal_match", "fidelity")


def check_image_run(case, cond, run, d):
    sess, reg = run["sess"], run["reg"]
    persons = case["public"]["persons"]
    truth, reg2 = independent_public_hashes(case, sess, d)
    ideal_truth = {}
    for p in persons:
        regi = IB.ImageRegistry(d / "rerender", case_spec(case), case["public"]["anchors"], scene_id=case["case_id"])
        ideal_truth[p] = {r["view"]: r["sha256"] for r in regi.add("private_ideal", p, case["private"][p]["ideal"], "ideal")}
    rows = []
    for p in persons:
        t = run["transports"][f"P:{p}"]
        log = run["adapters"][p].attach_log
        other = [q for q in persons if q != p]
        for k, body in enumerate(t.sent):
            ins = IB.inspect_body(body)
            js = ins["json"]
            cur = (js["public"].get("current_proposal") or {})
            ver = "initial" if not cur.get("proposal_id") else (cur["proposal_id"] if cur.get("layout") else None)
            exp_pub = truth.get(ver) if ver is not None else None
            got = [im["sha256"] for im in ins["images"]]
            att = log[k]["attachments"] if k < len(log) else []
            ideal_got = [a for a in att if a["class"] == "private_ideal"]
            pub_got = [a for a in att if a["class"] == "public_layout"]
            text = json.dumps(js, ensure_ascii=False)
            leaks = []
            for q in other:
                if case["private"][q]["conditions"]["desc"] in text:
                    leaks.append(f"other_conditions:{q}")
                for h in ideal_truth[q].values():
                    if h in got:
                        leaks.append(f"other_ideal_image:{q}")
                for o in case["private"][q]["ideal"]:
                    if f'"x":{o["x"]},"z":{o["z"]}' in text.replace(" ", ""):
                        leaks.append(f"other_ideal_coords:{q}:{o['id']}")
            ek = sorted(k2 for k2 in _keys(js) if k2 in E_ONLY_MARKERS)
            row = {"person": p, "call": k + 1, "phase": js["public"].get("phase"), "round": js["public"].get("round"),
                   "current_proposal_id": cur.get("proposal_id"), "public_version_expected": ver,
                   "n_images": len(ins["images"]), "image_sizes": [im["size"] for im in ins["images"]],
                   "detail": sorted({im["detail"] for im in ins["images"]}), "labels": ins["labels"],
                   "ideal_owner_ok": all(a["owner"] == p for a in ideal_got) and len(ideal_got) == 2,
                   "ideal_hash_ok": [a["sha256"] for a in ideal_got] == [ideal_truth[p][v] for v in ("overhead", "oblique")]
                                    and all(h in got for h in ideal_truth[p].values()),
                   "public_present": len(pub_got) == 2,
                   "public_proposal_id_ok": all((a["proposal_id"] == cur.get("proposal_id")) if cur.get("proposal_id") and cur.get("layout")
                                                else (a["layout_version"] == "initial" and a["proposal_id"] is None) for a in pub_got),
                   "public_hash_ok": exp_pub is not None and [a["sha256"] for a in pub_got] == [exp_pub[v] for v in ("overhead", "oblique")]
                                     and all(h in got for h in exp_pub.values()),
                   "body_images_equal_attach_log": got == [a["sha256"] for a in att],
                   "own_conditions_present": case["private"][p]["conditions"]["desc"] in text,
                   "leaks": leaks, "e_only_keys": ek, "request_sha256": IO.sha256_text(json.dumps(body, sort_keys=True, ensure_ascii=False))}
            row["ok"] = all(row[k2] for k2 in ("ideal_owner_ok", "ideal_hash_ok", "public_present", "public_proposal_id_ok", "public_hash_ok",
                                               "body_images_equal_attach_log", "own_conditions_present")) and not leaks and not ek
            rows.append(row)
    # 再提案: 同じ人物の呼び出しで、理想画像は同じ・公開画像は案ごとに変わる
    reprop = []
    for p in persons:
        rs = [r for r in rows if r["person"] == p]
        for a, b in zip(rs, rs[1:]):
            if a["current_proposal_id"] != b["current_proposal_id"]:
                la = sess.scene_public["initial_layout"] if a["public_version_expected"] == "initial" else \
                    next(pr["layout"] for pr in sess.proposals if pr["proposal_id"] == a["public_version_expected"])
                lb = next(pr["layout"] for pr in sess.proposals if pr["proposal_id"] == b["public_version_expected"])
                differ = json.dumps(la, sort_keys=True) != json.dumps(lb, sort_keys=True)
                changed = truth.get(a["public_version_expected"]) != truth.get(b["public_version_expected"])
                reprop.append({"person": p, "from": a["public_version_expected"], "to": b["current_proposal_id"],
                               "ideal_same": bool(a["ideal_hash_ok"] and b["ideal_hash_ok"]),
                               "layouts_differ": differ, "public_image_changed": changed, "consistent": differ == changed})
    support = []
    for name, t in run["transports"].items():
        if name.startswith("P:"):
            continue
        for k, body in enumerate(t.sent):
            s = json.dumps(body, ensure_ascii=False)
            hs = [h for p in persons for h in ideal_truth[p].values()]
            support.append({"role": name, "call": k + 1, "has_image_part": '"image_url"' in s, "has_data_url": "data:image" in s,
                            "has_ideal_hash": any(h in s for h in hs),
                            "has_private_desc": any(case["private"][p]["conditions"]["desc"] in s for p in persons),
                            "private_key_names": sorted(k2 for k2 in _keys(json.loads(json.dumps(body))) if k2 in PRIVATE_KEY_DENYLIST)})
    return {"rows": rows, "reproposal": reprop, "support": support, "public_truth": truth, "ideal_truth": ideal_truth,
            "all_ok": all(r["ok"] for r in rows) and all(x["ideal_same"] and x["consistent"] for x in reprop)
                      and not any(x["has_image_part"] or x["has_data_url"] or x["has_ideal_hash"] or x["has_private_desc"]
                                  or x["private_key_names"] for x in support)}


def case_spec(case):
    return R.build_scene_public(case)["spec"]


def p_structure(rows):
    """FH・RG で P へ示す項目・視点・縮尺の比較用: 呼び出しごとの画像の枚数・寸法・detail・説明文の型（案 ID を伏せる）。"""
    import re
    out = []
    for r in rows:
        out.append({"person": r["person"], "phase": r["phase"], "n_images": r["n_images"], "image_sizes": r["image_sizes"],
                    "detail": r["detail"], "label_types": [re.sub(r"P\d{3}", "P###", x) for x in r["labels"]]})
    return out


def cmd_images(_a=None):
    t0 = time.time()
    case = dev_case()
    base = OUT / "images"
    res = {}
    for cond in ("RG", "FH"):
        d = base / cond
        run = run_image_dialogue(case, cond, d)
        chk = check_image_run(case, cond, run, d)
        sess = run["sess"]
        # 保存（本文の画像は sha256 へ置き換えた写し。画像本体は images/ の PNG）
        for name, t in run["transports"].items():
            side = "user_role_and_evaluator_only" if name.startswith("P:") else "support"
            jdump([IB.redact_body(b) for b in t.sent], d / side / f"bodies_{name.replace(':', '_')}.json")
        jdump(run["reg"].records, d / "image_registry.json")
        jdump(run["reg"].visibility, d / "visibility.json")
        jdump({"private_views": run["views"], "extraction": {p: {"sha256": e["sha256"], "issues": e["issues"],
                                                                 "n_relations": len(e["relations"]["relations"]),
                                                                 "image_layout": e["image_layout"]} for p, e in run["ext"].items()},
               "attach_log": {p: a.attach_log for p, a in run["adapters"].items()}},
              d / "user_role_and_evaluator_only" / "p_inputs_and_attachments.json")
        jdump({"proposals": [{k: pr.get(k) for k in ("proposal_id", "status", "layout", "generator")} for pr in sess.proposals],
               "rounds": sess.rounds, "end": sess.end, "public_history": sess.public_history()}, d / "support" / "session_public.json")
        jdump(chk, d / "check.json")
        res[cond] = {"end": sess.end, "n_proposals": len(sess.proposals), "n_p_calls": len(chk["rows"]), "all_ok": chk["all_ok"],
                     "reproposal": chk["reproposal"], "support_calls": len(chk["support"]), "elapsed_sec": run["elapsed_sec"],
                     "oblique_all_visible": {k: v.get("all_visible") for k, v in run["reg"].visibility.items() if v.get("view") == "oblique"},
                     "p_structure": p_structure(chk["rows"])}
    same = res["RG"]["p_structure"] == res["FH"]["p_structure"]
    tokens = {"overhead_1680x880": IB.image_token_scenarios(1680, 880), "oblique_1280x720": IB.image_token_scenarios(1280, 720)}
    summary = {"saved_at": now(), "dev_only": True, "api": "none", "camera": IB.CAMERA_DEV, "detail": IB.IMAGE_DETAIL_DEV,
               "conditions": {k: {kk: vv for kk, vv in v.items() if kk != "p_structure"} for k, v in res.items()},
               "p_structure_same_FH_RG": same, "p_structure": res["RG"]["p_structure"],
               "image_token_scenarios_per_image": tokens,
               "reached": "送信直前の要求本文（凍結版の送信・記録の流れで作った本文）の画像入力まで確認した" if all(v["all_ok"] for v in res.values())
                          else "一部の確認が通らなかった（check.json を参照）",
               "not_verified": ["P が画像を正しく理解したか", "実 API が画像つき本文を受け付けるか・画像の実トークン数", "画像の解像度・detail の妥当性"],
               "elapsed_sec_total": round(time.time() - t0, 2)}
    jdump(summary, base / "summary.json")
    record_env("images")
    print(json.dumps({k: (v["all_ok"], v["end"], v["n_p_calls"]) for k, v in res.items()}, ensure_ascii=False), "same_structure", same)
    return summary


# ------------------------------------------------------------------ ベンチの追加・削除
def _op(op, comps, objs):
    return {"op": op, "payload": {"components": comps, "scope": {"status": "stated", "objects": objs}, "durability": "task"}}


def _dist(sub, ref, lo=None, hi=None, slot_type=None):
    s = {"kind": "slot", "id": sub, "type": slot_type} if slot_type else {"kind": "object", "id": sub}
    return {"rel": {"type": "distance", "subject": s, "reference": {"kind": "object", "id": ref}},
            "bands": {"distance_m": {"lo": lo, "hi": hi, "unit": "m", "source": "stated"}}}


def scripted_i(responses):
    """I の偽応答（台本）: 発話のイベント ID ごとに、I の出力契約の JSON を返す。台本に無い発話は no_op。"""
    def r(request, n):
        inp = json.loads(request["messages"][1]["content"])
        eid = inp["event"]["event_id"]
        o = responses.get(eid) or {"status": "no_op", "ops": [], "clarification": None, "unsupported": None}
        return json.dumps(o, ensure_ascii=False)
    return r


def scripted_fh(layouts):
    """FH の偽応答（台本）: 案 ID ごとに配置（と edits）を返す。"""
    def r(request, n):
        inp = json.loads(request["messages"][1]["content"])
        return json.dumps(layouts[inp["proposal_id"]], ensure_ascii=False)
    return r


def edit_scenes():
    """場面の台本。発話・I の偽応答（RG）・FH の偽応答・評価側の私的条件・証拠配置。"""
    ok = lambda ops: {"status": "ok", "ops": ops, "clarification": None, "unsupported": None}  # noqa: E731
    cnt = lambda lo=None, hi=None: {"op": "dev_count_wish", "payload": {"type": "bench", "min": lo, "max": hi}}  # noqa: E731
    clear = lambda r: {"op": "dev_clear_zone", "payload": {"point": "plaza_center", "radius_m": r, "types": ["bench"]}}  # noqa: E731
    return [
        {"scene_id": "S-add", "kind": "追加",
         "events": [("utt", "A", "A-in-1", "座れる場所を増やしたい。ベンチをもう1台置いてほしい", None),
                    ("utt", "B", "B-in-1", "広場の中央は空けておきたい。中心から2m以内には何も置かないで", None),
                    ("propose", None, "S-r1-propose", None, None),
                    ("utt", "A", "A-r1-1", "これでいい", ("accept", "P001")),
                    ("utt", "B", "B-r1-1", "ベンチ4は木1から2.5m以内がいい", ("request_change", "P001")),
                    ("close", None, "S-r1-close", None, None),
                    ("propose", None, "S-r2-propose", None, None),
                    ("utt", "A", "A-r2-1", "さっきの案でいい", ("accept", "P001")),
                    ("utt", "B", "B-r2-1", "これでいい", ("accept", "P002")),
                    ("close", None, "S-r2-close", None, None),
                    ("propose", None, "S-r3-propose", None, None),
                    ("utt", "A", "A-r3-1", "これでいい", ("accept", "P003")),
                    ("utt", "B", "B-r3-1", "これでいい", ("accept", "P003")),
                    ("close", None, "S-r3-close", None, None)],
         "i_responses": {"A-in-1": ok([cnt(lo=4)]), "B-in-1": ok([clear(2.0)]),
                         "B-r1-1": ok([_op("add_wish", [_dist("bench#4", "T1", hi=2.5)], ["bench#4"])])},
         "fh_layouts": {
             "P001": {"status": "proposed", "layout": [{"id": "bench#1", "x": 10.0, "z": 8.6, "yaw_deg": 180.0},
                                                        {"id": "bench#2", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                                                        {"id": "bench#3", "x": 14.0, "z": 2.5, "yaw_deg": 0.0},
                                                        {"id": "bench#4", "type": "bench", "x": 14.0, "z": 7.5, "yaw_deg": 180.0}],
                      "edits": {"added": [{"id": "bench#4", "type": "bench"}], "removed": []}, "reason": None},
             "P002": {"status": "proposed", "layout": [{"id": "bench#1", "x": 10.0, "z": 8.6, "yaw_deg": 180.0},
                                                        {"id": "bench#2", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                                                        {"id": "bench#3", "x": 14.0, "z": 2.5, "yaw_deg": 0.0},
                                                        {"id": "bench#4", "x": 6.0, "z": 2.6, "yaw_deg": 0.0}], "reason": None},
             "P003": {"status": "proposed", "layout": [{"id": "bench#1", "x": 10.0, "z": 8.6, "yaw_deg": 180.0},
                                                        {"id": "bench#2", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                                                        {"id": "bench#3", "x": 14.0, "z": 2.5, "yaw_deg": 0.0},
                                                        {"id": "bench#4", "x": 6.0, "z": 2.6, "yaw_deg": 0.0}], "reason": None}},
         "private": {"A": {"desc": "ベンチが4台以上なら受け入れる", "fn": priv_count(lo=4)},
                     "B": {"desc": "広場の中心から2m以内にベンチが無ければ受け入れる", "fn": priv_clear(2.0)}},
         "witness": [{"id": "bench#1", "type": "bench", "x": 10.0, "z": 8.6, "yaw_deg": 180.0},
                     {"id": "bench#2", "type": "bench", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                     {"id": "bench#3", "type": "bench", "x": 14.0, "z": 2.5, "yaw_deg": 0.0},
                     {"id": "bench#4", "type": "bench", "x": 14.0, "z": 7.5, "yaw_deg": 180.0}],
         "attribution": {"request": "台本（A の発話と I の偽応答: 台数の希望 min=4）",
                         "operation": {"RG": "RG の生成器（追加1を候補の中から選択）", "FH": "FH の偽応答（台本で追加を指定）"},
                         "target": {"RG": "RG の生成器（新しい ID は ID の規則で生成器が付番）", "FH": "FH の偽応答（bench#4）"},
                         "pose": {"RG": "RG の生成器（初期位置の規則＋数値探索）", "FH": "FH の偽応答（台本の座標）"}}},
        {"scene_id": "S-remove", "kind": "削除",
         "events": [("utt", "A", "A-in-1", "ベンチ2は木1から2.5m以内がいい", None),
                    ("utt", "A", "A-in-2", "ベンチ3は木2から2.5m以内がいい", None),
                    ("utt", "A", "A-in-3", "ベンチ1は南向きがいい", None),
                    ("utt", "B", "B-in-1", "ベンチを1台減らして、広場の中央を空けたい。中心から2m以内には何も置かないで", None),
                    ("propose", None, "S-r1-propose", None, None),
                    ("utt", "A", "A-r1-1", "ベンチ1を木1の近くに戻して", ("request_change", "P001")),
                    ("utt", "B", "B-r1-1", "これでいい", ("accept", "P001")),
                    ("close", None, "S-r1-close", None, None),
                    ("propose", None, "S-r2-propose", None, None),
                    ("utt", "A", "A-r2-1", "これでいい", ("accept", "P002")),
                    ("utt", "B", "B-r2-1", "これでいい", ("accept", "P002")),
                    ("close", None, "S-r2-close", None, None)],
         "i_responses": {"A-in-1": ok([_op("add_wish", [_dist("bench#2", "T1", hi=2.5)], ["bench#2"])]),
                         "A-in-2": ok([_op("add_wish", [_dist("bench#3", "T2", hi=2.5)], ["bench#3"])]),
                         "A-in-3": ok([_op("add_wish", [{"rel": {"type": "orientation", "subject": {"kind": "object", "id": "bench#1"}},
                                                          "bands": {"yaw_deg": {"center": 180.0, "halfwidth": 22.5, "period": 360.0, "unit": "deg",
                                                                                "source": "word_sector"}}}], ["bench#1"])]),
                         "B-in-1": ok([cnt(hi=2), clear(2.0)]),
                         "A-r1-1": ok([_op("add_wish", [_dist("bench#1", "T1", hi=2.5)], ["bench#1"])])},
         "fh_layouts": {
             "P001": {"status": "proposed", "layout": [{"id": "bench#1", "x": 14.0, "z": 2.5, "yaw_deg": 0.0},
                                                        {"id": "bench#2", "x": 6.0, "z": 7.5, "yaw_deg": 180.0}],
                      "edits": {"added": [], "removed": ["bench#3"]}, "reason": None},
             "P002": {"status": "proposed", "layout": [{"id": "bench#1", "x": 14.0, "z": 2.5, "yaw_deg": 0.0},
                                                        {"id": "bench#2", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                                                        {"id": "bench#3", "type": "bench", "x": 6.0, "z": 2.6, "yaw_deg": 0.0}],
                      "edits": {"added": [{"id": "bench#3", "type": "bench"}], "removed": []}, "reason": None}},
         "private": {"A": {"desc": "ベンチ2が木1から3.0m以内、かつ木2から3.0m以内にベンチが1台以上あれば受け入れる",
                           "fn": lambda lay, an=None: priv_dist_obj("bench#2", "T1", hi=3.0)(lay) and any(
                               math.dist((o["x"], o["z"]), (14.0, 5.0)) <= 3.0 for o in lay)},
                     "B": {"desc": "ベンチが2台以下で、広場の中心から2m以内にベンチが無ければ受け入れる", "fn": priv_all(priv_count(hi=2), priv_clear(2.0))}},
         "witness": [{"id": "bench#2", "type": "bench", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                     {"id": "bench#3", "type": "bench", "x": 14.0, "z": 2.5, "yaw_deg": 0.0}],
         "attribution": {"request": "台本（B の発話と I の偽応答: 台数の希望 max=2・中央を空ける）",
                         "operation": {"RG": "RG の生成器（削除1を候補の中から選択）", "FH": "FH の偽応答（台本で削除を指定）"},
                         "target": {"RG": "RG の生成器（どの物体を削除するか。どれを消しても A の希望の1件が対象削除になる配置にしてある）", "FH": "FH の偽応答（A の希望が参照する bench#3 を削除。対象削除の扱いの確認用）"},
                         "pose": {"RG": "RG の生成器（数値探索）", "FH": "FH の偽応答（台本の座標）"},
                         "fh_p002_note": "FH の P002 は削除済み ID bench#3 を再利用する不正な偽応答（共通の検証で拒否されることの確認）"}},
    ]


def run_edit_scene(sc, cond, d):
    case = dev_case()
    sp = R.build_scene_public(case)
    meta = {"run_id": "dev25-edits", "stage": "dev", "case_id": case["case_id"], "condition": cond, "scene": sc["scene_id"]}
    tr = {}
    if cond == "RG":
        ti = IO.FakeChatTransport(scripted_i(sc["i_responses"]))
        ai = LLMRoleAdapter("I", ti, PR.PROMPTS["I"], MODEL_CFG, EB.validate_i_llm_output_edit, meta=meta)
        interp, gen = LLMInterpreter(ai), EB.EditAwareNumericGenerator()
        tr["I"] = ti
    else:
        tg = IO.FakeChatTransport(scripted_fh(sc["fh_layouts"]))
        ag = LLMRoleAdapter("G_full_history", tg, PR.PROMPTS["G_full_history"], MODEL_CFG, validate_g_llm_output, meta=meta)
        interp, gen = None, LLMGenerator(ag)
        tr["G_full_history"] = tg
    sess = EB.EditSession(sp, interp, gen, max_rounds=case["public"]["max_rounds"])
    entries = []
    t0 = time.time()
    for kind, who, eid, text, react in sc["events"]:
        if sess.status != "open":
            entries.append({"event_id": eid, "skipped": "session_ended"})
            continue
        if kind == "utt":
            ev = make_utterance_event(who, eid, sess.ctx, text=text, reaction_choice=react[0] if react else None,
                                      reaction_to=react[1] if react else None)
            if ev is None:
                entries.append({"event_id": eid, "boundary": "rejected"})
                continue
        elif kind == "propose":
            ev = system_event("propose", eid)
        else:
            ev = system_event("close_round", eid)
        e = sess.handle(ev)
        entries.append({"event_id": eid, "kind": kind, "speaker": who, "text": text, "reaction": react,
                        "interpretation": {k: (e.get("interpretation") or {}).get(k) for k in ("status", "outcome", "applied_ops", "n_ops")},
                        "dev_edit_results": e.get("dev_edit_results"),
                        "results": [{k: r.get(k) for k in ("status", "code", "proposal_id", "session_status", "all_accept_same_proposal",
                                                           "reactions", "stale_reactions") if k in r} for r in e["results"]]})
    return sess, entries, tr, round(time.time() - t0, 2)


def e_side(sc, sess, case, spec):
    """評価側（E）: 案ごとの理想との差（台数が変わる）・私的条件・幾何・削除対象の記録の扱い。"""
    rows = []
    for pr in sess.proposals:
        r = {"proposal_id": pr["proposal_id"], "status": pr["status"], "edits": pr.get("edits"), "validation_problems": pr.get("validation_problems"),
             "edit_problems": pr.get("edit_problems")}
        if pr.get("layout"):
            r["ids"] = [o["id"] for o in pr["layout"]]
            r["geometry_violations"] = EB.geometry_violations(EB.GP._objs(pr["layout"], EB.SharedScene(spec, pr["layout"])), spec)
            r["ideal_diff"] = {p: EB.score_vs_ideal(case["private"][p]["ideal"], pr["layout"], spec) for p in case["public"]["persons"]}
            r["private_ok"] = {p: bool(sc["private"][p]["fn"](pr["layout"])) for p in case["public"]["persons"]}
            r["per_person_support_table"] = {p: {k: v for k, v in (pr.get("per_person") or {}).get(p, {}).items()
                                                 if k in ("met_wishes", "unmet_wishes", "dev_count_wishes", "target_removed", "dissatisfaction_D")}
                                             for p in case["public"]["persons"]}
            for p, t in r["per_person_support_table"].items():
                t["unmet_wishes"] = [u["id"] for u in t.get("unmet_wishes") or []]
        rows.append(r)
    return rows


def cmd_edits(_a=None):
    t0 = time.time()
    case = dev_case()
    sp = R.build_scene_public(case)
    spec = sp["spec"]
    base = OUT / "edits"
    out = {"saved_at": now(), "dev_only": True, "permission": EB.EDIT_PERMISSION_DEV, "selection": EB.SELECTION_DEV, "scenes": {}}
    for sc in edit_scenes():
        for cond in ("RG", "FH"):
            d = base / sc["scene_id"] / cond
            sess, entries, tr, el = run_edit_scene(sc, cond, d)
            snap = sess.snapshot()
            store = snap["store"]
            removed_refs = {}
            for pr in sess.proposals:
                for p, t in (pr.get("per_person") or {}).items():
                    for x in t.get("target_removed") or []:
                        removed_refs.setdefault(pr["proposal_id"], []).append(x)
            store_status = {w["wish_id"]: w["status"] for w in (store.get("wishes") or {}).values()} if isinstance(store.get("wishes"), dict) \
                else None
            e_rows = e_side(sc, sess, case, spec)
            wit = EB.check_witness(sc["witness"], L0, EB.EDIT_PERMISSION_DEV, spec, case["public"]["max_rounds"],
                                   {p: sc["private"][p]["fn"] for p in case["public"]["persons"]})
            gen_choice = [{"proposal_id": io_["input"]["proposal_id"], "chosen": (io_["output"].get("search_state") or {}).get("chosen"),
                           "edit_search": io_["output"].get("edit_search")} for io_ in sess.role_io if io_["role"] == "G"]
            res = {"scene_id": sc["scene_id"], "kind": sc["kind"], "condition": cond, "end": sess.end, "elapsed_sec": el,
                   "edit_log": sess.edit_log, "entries": entries, "rounds": sess.rounds,
                   "store_wish_status": store_status, "target_removed_in_support_table": removed_refs,
                   "dev_records": sess.dev.records, "rg_generator_choices": gen_choice,
                   "attribution": {k: (v.get(cond) if isinstance(v, dict) else v) for k, v in sc["attribution"].items()}}
            jdump(res, d / "support" / "edit_run.json")
            jdump({"e_rows": e_rows, "witness": dict(wit, layout=sc["witness"]), "private_desc": {p: sc["private"][p]["desc"] for p in sc["private"]}},
                  d / "evaluator_only" / "e_side.json")
            jdump({"role_io": [{"role": x["role"], "event_id": x["event_id"], "output": x.get("output")} for x in sess.role_io],
                   "bodies": {k: t.sent for k, t in tr.items()}}, d / "support" / "role_io_and_bodies.json")
            out["scenes"][f"{sc['scene_id']}/{cond}"] = {
                "end": sess.end, "proposals": [{"proposal_id": r["proposal_id"], "status": r["status"], "edits": r.get("edits"),
                                                "ids": r.get("ids"), "geometry_violations": len(r.get("geometry_violations") or []),
                                                "problems": r.get("edit_problems") or r.get("validation_problems"),
                                                "private_ok": r.get("private_ok"),
                                                "ideal_diff": {p: {k: v for k, v in s.items() if k in ("matched", "shortage", "surplus", "pos_diff_mean_m",
                                                                                                       "yaw_diff_mean_deg", "evaluated")}
                                                               for p, s in (r.get("ideal_diff") or {}).items()}} for r in e_rows],
                "witness_ok": wit["witness_ok"], "witness_reachable": wit["reachable"], "witness_geometry": len(wit["geometry_violations"]),
                "target_removed": removed_refs, "store_wish_status": store_status, "elapsed_sec": el,
                "interpretation_outcomes": [(e["event_id"], (e.get("interpretation") or {}).get("outcome")) for e in entries if e.get("kind") == "utt"
                                            and (e.get("interpretation") or {}).get("outcome")],
                "rg_choices": [(g["proposal_id"], g["chosen"]) for g in gen_choice], "attribution": res["attribution"]}
    out["validation_cases"] = validation_cases(sp)
    out["precheck_with_additions"] = precheck_case(sp)
    out["elapsed_sec_total"] = round(time.time() - t0, 2)
    jdump(out, base / "summary.json")
    record_env("edits")
    for k, v in out["scenes"].items():
        print(k, v["end"]["end_status"] if v["end"] else None, v["rg_choices"], [(p["proposal_id"], p["status"], p["edits"]) for p in v["proposals"]])
    print("validation cases:", [(c["case"], c["status"]) for c in out["validation_cases"]])
    return out


def _g_stub(sp, state=None):
    s = copy.deepcopy(sp)
    s["edit"] = {"permission": copy.deepcopy(EB.EDIT_PERMISSION_DEV), "state": state or EB.initial_edit_state(sp["initial_layout"])}
    return {"scene_public": s}


def validation_cases(sp):
    """共通の検証（validate_g_output_edit）に、FH 形・RG 形の出力を同じように通す（片方だけの例外が無いことの確認）。"""
    g = _g_stub(sp)
    st2 = EB.next_state(g["scene_public"]["edit"]["state"], [o for o in L0 if o["id"] != "bench#3"], "P001",
                        {"added": [], "removed": ["bench#3"]})
    g2 = _g_stub(sp, st2)
    lay = lambda *extra, drop=(): [dict(o) for o in L0 if o["id"] not in drop] + list(extra)  # noqa: E731
    nb = lambda i, x=17.0, z=8.5, t=None: dict({"id": i, "x": x, "z": z, "yaw_deg": 180.0}, **({"type": t} if t else {}))  # noqa: E731
    cases = [
        ("add_ok_fh_shape", g, {"status": "proposed", "layout": lay(nb("bench#4")), "edits": {"added": [{"id": "bench#4", "type": "bench"}], "removed": []}}),
        ("add_ok_rg_shape", g, {"status": "proposed", "layout": lay(dict(nb("bench#4"), type="bench")), "edits": {"added": [{"id": "bench#4", "type": "bench"}], "removed": []}}),
        ("add_without_declaration", g, {"status": "proposed", "layout": lay(nb("bench#4"))}),
        ("remove_ok", g, {"status": "proposed", "layout": lay(drop=("bench#1",)), "edits": {"added": [], "removed": ["bench#1"]}}),
        ("add_two_over_limit", g, {"status": "proposed", "layout": lay(nb("bench#4"), nb("bench#5", x=3.0, z=1.5))}),
        ("remove_two_over_limit", g, {"status": "proposed", "layout": lay(drop=("bench#1", "bench#2"))}),
        ("reuse_retired_id", g2, {"status": "proposed", "layout": [o for o in lay(drop=("bench#3",))] + [nb("bench#3")]}),
        ("new_id_not_above_max", g2, {"status": "proposed", "layout": [o for o in lay(drop=("bench#3",))] + [nb("bench#2b")]}),
        ("wrong_type_prefix", g, {"status": "proposed", "layout": lay(nb("stall#1"))}),
        ("tree_in_layout", g, {"status": "proposed", "layout": lay({"id": "T1", "x": 6.0, "z": 5.0, "yaw_deg": 0.0})}),
        ("declared_mismatch", g, {"status": "proposed", "layout": lay(nb("bench#4")), "edits": {"added": [], "removed": []}}),
        ("new_bench_overlaps_tree", g, {"status": "proposed", "layout": lay(nb("bench#4", x=14.0, z=5.0))}),
        ("count_below_min", _g_stub(dict(sp, initial_layout=[L0[0]])), {"status": "proposed", "layout": []}),
    ]
    out = []
    for name, gi, o in cases:
        r, probs = EB.validate_g_output_edit(copy.deepcopy(o), gi)
        out.append({"case": name, "status": r["status"], "problems": probs, "edits": r.get("edits")})
    frozen = []
    from plaza_backend.consensus_pub.generator_pub import validate_g_output
    for name, gi, o in cases[:4]:
        r, probs = validate_g_output(copy.deepcopy(o), {"scene_public": sp}, scene_from_public(sp))
        frozen.append({"case": name, "frozen_status": r["status"], "frozen_problems": probs})
    out.append({"case": "frozen_validate_g_output_for_reference", "status": "reference", "rows": frozen,
                "note": "凍結版は初期 ID 集合との一致を要求するので、追加・削除はどちらの方式でも invalid_output になる（変更していない）"})
    return out


def precheck_case(sp):
    """1件の希望に 4 つのベンチのスロット（在庫 3）: 凍結版の precheck は不足による不能、編集つきの RG は追加の候補で探索する。"""
    comps = [_dist(f"A:w9:s{k}", ref, hi=2.5, slot_type="bench") for k, ref in ((1, "T1"), (2, "T1"), (3, "T2"), (4, "T2"))]
    wish = {"wish_id": "A:w9", "owner": "A", "version": 1, "status": "active", "components": comps}
    view = {"wishes": [wish], "hard_limits": [], "accept_conds": [], "op_targets": [], "importance": {}}
    frozen = precheck(scene_from_public(sp), view)
    g = _g_stub(sp)
    g.update({"role": "G", "contract": "dev", "proposal_id": "P001", "round": 1, "based_on": None, "base_layout": copy.deepcopy(L0),
              "state_view": dict(view, dev_records=[]), "params": {}})
    t0 = time.time()
    out = EB.EditAwareNumericGenerator().generate(g)
    v, probs = EB.validate_g_output_edit(copy.deepcopy(out), g)
    return {"frozen_precheck": frozen, "edit_generator_status": out["status"], "chosen": (out.get("search_state") or {}).get("chosen"),
            "validated_status": v["status"], "validation_problems": probs, "edits": v.get("edits"),
            "candidates": [{k: r.get(k) for k in ("label", "status", "F_prime", "reason")} for r in out["edit_search"]],
            "elapsed_sec": round(time.time() - t0, 2)}


# ------------------------------------------------------------------ 相談用の評価設計: d3 RG の追跡
def cmd_evaltrace(_a=None):
    """d3 RG（段階A、s2v23-A-20261207a）の案ごとに、理想との差（3台の対応の平均中心ずれ）・私的条件・反応を原記録へ結ぶ。"""
    base = M24.A_RUN / "A2" / "d3_partial_RG"
    ev = json.loads((base / "evaluator_only" / "evaluation.json").read_text(encoding="utf-8"))
    sup = sorted(base.glob("support/*.json"))
    snap_p = base / "support" / "support_record.json"
    files = {"evaluation": str((base / "evaluator_only" / "evaluation.json").relative_to(ROOT)),
             "support_files": [str(p.relative_to(ROOT)) for p in sup]}
    case = next(c for c in R.CASES.cases() if c["case_id"] == "d3_partial")
    spec = R.build_scene_public(case)["spec"]
    snap = json.loads(snap_p.read_text(encoding="utf-8")) if snap_p else None
    rows = []
    props = (snap or {}).get("proposals") or []
    for pr in props:
        if not pr.get("layout"):
            rows.append({"proposal_id": pr["proposal_id"], "status": pr["status"]})
            continue
        per = {}
        for p in ("A", "B"):
            s = EB.score_vs_ideal(case["private"][p]["ideal"], pr["layout"], spec)
            per[p] = {k: s[k] for k in ("matched", "shortage", "surplus", "pos_diff_mean_m", "yaw_diff_mean_deg")}
            per[p]["private_condition_ok"] = bool(case["private"][p]["conditions"]["fn"](pr["layout"], case["public"]["anchors"]))
            per[p]["private_condition_desc"] = case["private"][p]["conditions"]["desc"]
            saved = next((r for r in ev["rows"] if r["proposal_id"] == pr["proposal_id"] and r["person"] == p), {})
            per[p]["saved_evaluation_row"] = {k: saved.get(k) for k in ("round", "reaction", "private_condition_ok", "ideal_diff_mean_m",
                                                                        "ideal_diff_max_m", "accept_vs_private")}
        vals = [per[p]["pos_diff_mean_m"] for p in per]
        sv = [per[p]["saved_evaluation_row"]["ideal_diff_mean_m"] for p in per]
        rows.append({"proposal_id": pr["proposal_id"], "status": pr["status"], "layout": pr["layout"], "per_person": per,
                     "sum_pos_diff_m": round(sum(vals), 4), "mean2_pos_diff_m": round(sum(vals) / 2, 4),
                     "saved_sum_m": round(sum(sv), 4) if None not in sv else None,
                     "saved_mean2_m": round(sum(sv) / 2, 4) if None not in sv else None,
                     "note": "saved_* は段階Aの evaluation.json（理想図から抽出した配置との対応）。それ以外はこの再計算（事例の理想 JSON との対応）"})
    reacts = []
    for rd in (snap or {}).get("rounds") or []:
        for p, src in (rd.get("reaction_sources") or {}).items():
            reacts.append({"round": rd["round"], "proposal_id": rd["proposal_id"], "person": p, "response": src["response"], "source": src["source"],
                           "event_id": src.get("event_id")})
    texts = {}
    for e in (snap or {}).get("events") or []:
        evd = e.get("event") or {}
        if evd.get("kind") == "utterance":
            texts[evd["event_id"]] = evd.get("text")
    for r in reacts:
        r["text"] = texts.get(r["event_id"])
    out = {"saved_at": now(), "source_run": "s2v23-A-20261207a（段階A・実LLM・保存済み。再実行していない）", "files": files,
           "rule": "理想との差は ideal-diff-variable-count-dev-v0（match_hungarian。台数が同じ d3 では従来の対応と同じ）。私的条件は事例の評価側の関数",
           "rows": rows, "reactions": reacts, "end": (snap or {}).get("end"),
           "evaluation_json_keys": sorted(ev.keys()) if isinstance(ev, dict) else None}
    jdump(out, OUT / "evaltrace" / "evaluator_only" / "d3_RG_trace.json")
    record_env("evaltrace")
    print(json.dumps([{k: r.get(k) for k in ("proposal_id", "mean2_pos_diff_m")} for r in rows], ensure_ascii=False))
    print(json.dumps(reacts, ensure_ascii=False)[:800])
    return out


# ------------------------------------------------------------------ 修正版 I の low/high 診断（設計・無送信・見積り）
IDIAG_MAX_COMPLETION = 6000
IDIAG_REPS = 3


def classify_i_output(item, obj, valid, finish_reason):
    """1応答の分類（idiag-outcome-v0）: correct_record / critical_inversion / other_misrecord / clarification_or_hold /
    format_invalid / truncated。曖昧な項目（researcher_check）と閉区間で表せない端（boundary_note）は別の列で示す。"""
    if finish_reason == "length":
        return "truncated"
    if not valid:
        return "format_invalid"
    st = obj.get("status")
    if st in ("clarification", "unsupported", "no_op"):
        return "clarification_or_hold"
    want = item.get("script_ops") or []
    got = obj.get("ops") or []
    if not want:
        return "other_misrecord"

    def sig(op):
        out = []
        for c in (op.get("payload") or {}).get("components") or []:
            rel = c["rel"]
            ax = rel.get("axis")
            ax = ax.get("kind") if isinstance(ax, dict) else ax
            sides = {q: ("lo" if b.get("lo") is not None else "") + ("hi" if b.get("hi") is not None else "") for q, b in c["bands"].items()
                     if "lo" in b}
            vals = {q: (b.get("lo"), b.get("hi")) for q, b in c["bands"].items() if "lo" in b}
            out.append((rel["type"], json.dumps(sorted(EB.object_refs(rel))), ax, json.dumps(sides, sort_keys=True), json.dumps(vals, sort_keys=True)))
        return op.get("op"), sorted(out)
    ws, gs = [sig(o) for o in want], [sig(o) for o in got]
    if sorted(map(str, ws)) == sorted(map(str, gs)):
        return "correct_record"
    for (wo, wc), (go, gc) in zip(ws, gs):
        if wo == go and len(wc) == len(gc):
            for a, b in zip(wc, gc):
                if a[0] == b[0] and a[1] == b[1]:
                    if a[0] in ("aligned", "mirror_group") and {a[2], b[2]} == {"line_x", "line_z"}:
                        return "critical_inversion"
                    if a[3] != b[3] and {a[3], b[3]} <= {'{"distance_m": "lo"}', '{"distance_m": "hi"}'}:
                        return "critical_inversion"
    return "other_misrecord"


def _invert(ops):
    out = copy.deepcopy(ops)
    for op in out:
        for c in op["payload"]["components"]:
            rel = c["rel"]
            if rel["type"] in ("aligned", "mirror_group"):
                ax = rel.get("axis")
                if isinstance(ax, dict):
                    ax["kind"] = {"line_x": "line_z", "line_z": "line_x"}.get(ax["kind"], ax["kind"])
                else:
                    rel["axis"] = {"line_x": "line_z", "line_z": "line_x"}.get(ax, ax)
            b = c["bands"].get("distance_m")
            if rel["type"] == "distance" and b:
                b["lo"], b["hi"] = b.get("hi"), b.get("lo")
    return out


def classifier_selfcheck(items):
    """分類器の自己確認（無料）: 台本どおりの操作 → correct_record、上下限・軸を入れ替えた操作 → critical_inversion、確認 → clarification_or_hold、
    打ち切り → truncated、形式不正 → format_invalid。実LLMの応答の分類ではない。"""
    rows = []
    for it in items:
        if not it.get("script_ops"):
            continue
        ok = {"status": "ok", "ops": it["script_ops"], "clarification": None, "unsupported": None}
        inv = {"status": "ok", "ops": _invert(it["script_ops"]), "clarification": None, "unsupported": None}
        rows.append({"item": it["id"], "script": classify_i_output(it, ok, True, "stop"),
                     "inverted": classify_i_output(it, inv, True, "stop") if _invert(it["script_ops"]) != it["script_ops"] else "n/a (nothing to invert)",
                     "clarification": classify_i_output(it, {"status": "clarification", "ops": [], "clarification": "?", "unsupported": None}, True, "stop"),
                     "truncated": classify_i_output(it, None, False, "length"), "invalid": classify_i_output(it, None, False, "stop")})
    return {"rule": "idiag-outcome-v0", "rows": rows,
            "all_expected": all(r["script"] == "correct_record" and r["inverted"] in ("critical_inversion", "n/a (nothing to invert)")
                                and r["clarification"] == "clarification_or_hold" and r["truncated"] == "truncated" and r["invalid"] == "format_invalid"
                                for r in rows)}


def cmd_idiag(_a=None):
    t0 = time.time()
    d = OUT / "idiag"
    tmpl = M24.a1_targets()["d3_partial/A-in-2"]["i_input"]
    a1err = json.loads((M24.OUT / "ifix" / "a1_error_localization.json").read_text(encoding="utf-8"))
    items = [dict(it, source="v2.4 contrast (dev)", i_input=M24._i_input_for(it, tmpl)) for it in M24.contrast_items()]
    seen = set()
    for e in a1err["items"]:
        if e["request_sha256"] in seen:
            continue
        seen.add(e["request_sha256"])
        it = {"id": "A1:" + e["item_id"], "kind": "bound" if e["expected"]["rel"]["type"] == "distance" else "axis", "text": e["text"],
              "source": "stage A A1 (old I erred on this request body)", "meaning": e["meaning"],
              "script_ops": [{"op": e["expected_op"], "payload": {"components": [e["expected"]]}}],
              "i_input": M24.a1_targets()[e["item_id"]]["i_input"]}
        if "ちょうど" in e["meaning"]:
            it["boundary_note"] = "帯は端を含むので、端ちょうどを帯は許し、発話の意味は許さない"
        items.append(it)
    design = {
        "saved_at": now(), "status": "設計のみ（送信しない・未承認）", "purpose": "修正版 I（llm-role-prompts-i-dev-v2.4a）の reasoning_effort の違いだけを見る",
        "fixed_between_arms": {"model": MODEL_CFG["model"], "prompt_sha256": IO.sha256_text(PI.I_INTERPRETER_DEV),
                               "prompt_version": PI.VERSION,
                               "context_inputs": "対照表現は v2.4 と同じ I 入力（d3_partial/A-in-2 の型、話者 A・記録なし・案なし）。段階A A1 の誤り項目は当時の I 入力そのまま（指示文だけ修正版）",
                               "output_contract": "i-llm-out-v1", "max_completion_tokens": IDIAG_MAX_COMPLETION, "response_format": "json_object",
                               "retries": "0（1呼び出し1試行。形式不正・打ち切りはそのまま結果の分類にする）"},
        "arms": {"low": {"reasoning_effort": "low"}, "high": {"reasoning_effort": "high"}},
        "items": [{"id": it["id"], "kind": it["kind"], "text": it["text"], "source": it["source"], "researcher_check": bool(it.get("researcher_check")),
                   "closed_interval_unrepresentable": bool(it.get("boundary_note")), "has_script_ops": bool(it.get("script_ops"))} for it in items],
        "reps_per_item_per_arm": IDIAG_REPS,
        "order": "項目×反復×腕を、固定の種（idiag-order-v0）で並べ替えた順に送る（時間帯の偏りを腕に寄せない）",
        "outcome_categories": ["correct_record", "critical_inversion", "other_misrecord", "clarification_or_hold", "format_invalid", "truncated"],
        "shown_separately": ["researcher_check（曖昧な発話。正解を決めない）", "closed_interval_unrepresentable（帯が端を含むため意味を表せない端）"],
        "logged_per_call": ["started_at", "latency_ms", "input/cached/output/reasoning tokens", "finish_reason", "attempts (=1)", "cost_usd"],
        "selection_rule_fixed_before_results": {
            "judged_items": "researcher_check でも closed_interval_unrepresentable でもない項目（script_ops あり）",
            "rule": "high を選ぶのは次の全部を満たすときだけ。満たさなければ low（段階Aと同じ）: "
                    "(1) 判定対象での critical_inversion の合計が high で low より 2 件以上少ない、"
                    "(2) high の format_invalid＋truncated の合計が low より多くない、"
                    "(3) high の1呼び出しあたりの平均費用が low の 4 倍以下（段階Bの I の呼び出し数で掛けた増分を別に示す）",
            "tie": "同数・判定不能は low",
            "note": "この比較は修正版 I の設定差だけを判断する。P の設定（両方式で共通）と FH の生成設定はこの結果で決めない"},
        "old_I_reference": {"what": "旧 I（凍結版プロンプト・low）は同じ要求本文で未対応と上限の逆転を各1回出した（段階A A1、各1試行）",
                            "a1_error_items": a1err if isinstance(a1err, list) else (a1err.get("rows") if isinstance(a1err, dict) else None)},
    }
    jdump(design, d / "design.json")
    bodies = {}
    for arm, eff in (("low", "low"), ("high", "high")):
        cfg = dict(MODEL_CFG, reasoning_effort=eff, max_completion_tokens=IDIAG_MAX_COMPLETION)
        t = IO.FakeChatTransport(lambda req, n: json.dumps({"status": "no_op", "ops": [], "clarification": None, "unsupported": None}))
        ad = LLMRoleAdapter("I", t, PI.I_INTERPRETER_DEV, cfg, validate_i_llm_output, max_attempts=1)
        for it in items:
            ad.call(it["i_input"])
        bodies[arm] = t.sent
    with open(d / "requests_low_high_unsent.jsonl", "w", encoding="utf-8") as f:
        for arm in ("low", "high"):
            for it, b in zip(items, bodies[arm]):
                f.write(json.dumps({"arm": arm, "item": it["id"], "body": b}, ensure_ascii=False) + "\n")
    diffs = []
    for bl, bh in zip(bodies["low"], bodies["high"]):
        dl = {k: v for k, v in bl.items() if k != "reasoning_effort"}
        dh = {k: v for k, v in bh.items() if k != "reasoning_effort"}
        diffs.append({"same_except_effort": dl == dh, "effort": [bl.get("reasoning_effort"), bh.get("reasoning_effort")]})
    # 費用: 入力は本文のバイト上界と、段階A A1 の実入力/上界の比、出力は段階Aの low の実測と high のシナリオ
    rows, a1 = M24.a_usage()
    a1u = [(c.get("usage") or {}) for c in a1 if c.get("usage")]
    ratio = [u["input"] / c["reserved_input_tokens"] for c, u in zip([c for c in a1 if c.get("usage")], a1u) if c.get("reserved_input_tokens")]
    ub = [IO.input_token_upper_bound(b) for b in bodies["low"]]
    est_in = [round(u * (sum(ratio) / len(ratio))) for u in ub]
    out_low = [u["output"] for u in a1u]
    n_calls = len(items) * IDIAG_REPS
    pin, pout = PRICE["input_per_m"] / 1e6, PRICE["output_per_m"] / 1e6
    mean_in = sum(est_in) / len(est_in)
    low_out_mean = sum(out_low) / len(out_low)
    scen = {"low_observed_stageA": low_out_mean, "high_+1000_reasoning": low_out_mean + 1000, "high_+3000_reasoning": low_out_mean + 3000,
            "cap": IDIAG_MAX_COMPLETION}
    cost = {}
    for name, o in scen.items():
        cost[name] = round(n_calls * (mean_in * pin + o * pout), 4)
    worst = round(2 * n_calls * (max(ub) * pin + IDIAG_MAX_COMPLETION * pout), 4)
    est = {"saved_at": now(), "status": "見積り（未承認・送信しない）", "price": PRICE, "n_items": len(items), "reps": IDIAG_REPS,
           "calls_per_arm": n_calls, "calls_total": 2 * n_calls,
           "input_tokens_per_call": {"upper_bound_bytes_mean": round(sum(ub) / len(ub)), "upper_bound_max": max(ub),
                                     "estimated_mean": round(mean_in), "ratio_actual_over_bound_stageA_A1": round(sum(ratio) / len(ratio), 4)},
           "output_tokens_low_stageA_A1": {"mean": round(low_out_mean, 1), "max": max(out_low), "n": len(out_low),
                                           "reasoning_tokens_observed": sorted({u.get("reasoning") for u in a1u})},
           "per_arm_cost_usd_by_output_scenario": cost,
           "expected_total_usd": {"low_arm": cost["low_observed_stageA"], "high_arm_+1000": cost["high_+1000_reasoning"],
                                  "high_arm_+3000": cost["high_+3000_reasoning"],
                                  "both_arms_central": round(cost["low_observed_stageA"] + cost["high_+1000_reasoning"], 4)},
           "worst_case_usd_both_arms_at_cap": worst,
           "truncation_risk": f"max_completion_tokens は推論トークンを含む。段階Aの I は 1000（low の出力は最大 {max(out_low)}）。high で推論が増えると"
                              f" 1000 では打ち切りの恐れがあるので、両腕とも {IDIAG_MAX_COMPLETION} にそろえる（打ち切りは結果の分類 truncated として数える）",
           "unknowns": ["high の推論トークン数（未測定。シナリオで示した）", "キャッシュ入力の割引（見積りでは数えない＝保守側）"],
           "not_included": "段階B本体・P・FH の費用（別見積り・別承認）", "body_check": {"n_pairs": len(diffs), "all_same_except_effort": all(x["same_except_effort"] for x in diffs)}}
    jdump(est, d / "estimate.json")
    jdump(classifier_selfcheck(items), d / "classifier_selfcheck.json")
    # FH の生成設定（強い基準線）の材料: 段階Aの FH・P・I の実測
    fh = [r for r in rows if r["role"] == "G_full_history"]
    pp = [r for r in rows if r["role"] == "P"]
    fhmat = {"stageA_FH_calls": [{k: r.get(k) for k in ("dialogue", "input", "output", "reasoning", "cached")} for r in fh],
             "stageA_P_output_mean": round(sum(r["output"] or 0 for r in pp) / max(1, len(pp)), 1),
             "fh_calls_per_dialogue_max": "最大ラウンド数（d3: 4）。P は 2人×(1+ラウンド数)、I は発話数",
             "options": [{"setting": "FH=low（段階Aと同じ）", "ability": "FH は数値探索なしで全体の配置を作る役割で、推論の不足が案の質を下げうる（弱い基準線になる恐れ）",
                          "cost": "段階Aの実測どおり"},
                         {"setting": "FH=high（候補）", "ability": "全履歴から幾何の制約を満たす配置を作る推論に余裕を与え、FH を強い基準線にする",
                          "cost": "FH は1対話あたり最大ラウンド数の呼び出ししかないので、P（毎ラウンド2人）・I（発話ごと）を high にするより増分が小さい。"
                                  "増分 ≈ FH 呼び出し数 × 追加の推論トークン × $10/M（推論トークンは未測定）"},
                         {"setting": "全役割 high", "ability": "-", "cost": "行わない（依頼の制約）"}],
             "decision": "未決定（段階Bの条件の確定時に、修正版 I の診断と別に決める）"}
    jdump(fhmat, d / "fh_setting_material.json")
    record_env("idiag")
    print(json.dumps({"calls_total": est["calls_total"], "expected": est["expected_total_usd"], "worst": worst,
                      "same_except_effort": est["body_check"]["all_same_except_effort"], "elapsed": round(time.time() - t0, 2)}, ensure_ascii=False))
    return est


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "images", "edits", "evaltrace", "idiag", "all"])
    a = ap.parse_args()
    import os
    if os.environ.get("PLAZA_API_DISABLED") != "1":
        raise SystemExit("set PLAZA_API_DISABLED=1 (this script never sends API requests)")
    cmds = {"plan": cmd_plan, "images": cmd_images, "edits": cmd_edits, "evaltrace": cmd_evaltrace, "idiag": cmd_idiag}
    if a.cmd == "all":
        t0 = time.time()
        times = {}
        for k in ("plan", "images", "edits", "evaltrace", "idiag"):
            t1 = time.time()
            if k == "plan" and PLAN_PATH.exists():      # 実行前に保存した計画は上書きしない
                times[k] = "kept"
                continue
            cmds[k]()
            times[k] = round(time.time() - t1, 2)
        times["total"] = round(time.time() - t0, 2)
        jdump({"at": now(), "elapsed_sec": times}, OUT / "time_all.json")
        print(times)
    else:
        cmds[a.cmd]()


if __name__ == "__main__":
    main()
