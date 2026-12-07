"""ステップ2 v2: 公開／非公開の情報境界つきで、公開発話 → 人物別の希望 → 共有案 → 公開反応 → 再提案・終了 を無料で通す（2026-12-06）。

使い方（API 通信なし。PLAZA_API_DISABLED=1 で実行する）:
  python analysis/spatial_step2_pub.py plan       # 確認項目・事例・合格条件を実行前に保存（protocol/）
  python analysis/spatial_step2_pub.py run        # 開発例 5 × {規則, 構造化診断} を閉ループで実行（runs/）
  python analysis/spatial_step2_pub.py checks     # 確認 A〜D（私的情報の交換・識別値・公開の正の対照・状態と終了）（checks/）
  python analysis/spatial_step2_pub.py estimate   # 役割別の入力長を実測し、少数の実 LLM 接続の見積りの基礎を作る（estimate/）
  python analysis/spatial_step2_pub.py figures    # 情報境界の処理フロー図・代表例の図（figures/）
出力先: doc/research/spatial_consensus/step2_v2/。旧版（spatial_step2.py・plaza_backend/consensus/）と結果先は変えない。
"""
import argparse
import copy
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus import compromise as V1GEN  # noqa: E402
from plaza_backend.consensus_pub.boundary import (build_public_context, canon, digest, make_utterance_event,  # noqa: E402
                                                  publicize_p_output, sanitize_public_op, scan_for, system_event)
from plaza_backend.consensus_pub.evaluate_pub import evaluate_session  # noqa: E402
from plaza_backend.consensus_pub.roles import (INTERPRETER_ONLY_OPS, NumericGenerator, ReplayPersona, RuleInterpreter,  # noqa: E402
                                               ScriptedPersona, StructuredDiagnosticInterpreter, check_role_input)
from plaza_backend.consensus_pub.session_pub import PublicSession  # noqa: E402
from plaza_backend.spatial import extract as EX  # noqa: E402
from plaza_backend.spatial import relations as RL  # noqa: E402
from plaza_backend.spatial import render as RD  # noqa: E402
from plaza_backend.spatial import spec as SP  # noqa: E402

import spatial_step2 as S2V1  # noqa: E402  旧ランナー（canon_op・日本語フォントの補助だけを再利用。変更しない）
import spatial_step2_pub_cases as CASES  # noqa: E402

OUT = ROOT / "doc" / "research" / "spatial_consensus" / "step2_v2"
MODES = ("rules", "structured")


def jdump(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=S2V1._default), encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_files():
    fs = sorted((BACK / "plaza_backend" / "consensus_pub").glob("*.py"))
    fs += sorted((BACK / "plaza_backend" / "consensus").glob("*.py"))     # 再利用（v1、変更なし）
    fs += sorted((BACK / "plaza_backend" / "spatial").glob("*.py"))       # 再利用（ステップ1、変更なし）
    fs += [BACK / "plaza_backend" / "scene.py", BACK / "plaza_backend" / "geometry.py", BACK / "config" / "catalog.json",
           Path(__file__), HERE / "spatial_step2_pub_cases.py", HERE / "spatial_step2_cases.py", HERE / "spatial_step2.py"]
    return fs


def env_record(cmd, extra=None):
    import PIL
    return dict({"python": sys.version.split()[0], "numpy": np.__version__, "pillow": PIL.__version__, "platform": platform.platform(),
                 "versions": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")}, "generator_params_v1": V1GEN.PARAMS,
                 "command": cmd, "api_calls": 0, "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED"),
                 "code_sha256": {str(p.relative_to(ROOT)): sha(p) for p in code_files()},
                 "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, **(extra or {}))


# ------------------------------------------------------------------ 公開の場面（事例の公開欄だけから）と P 側の画像
def build_scene_public(case):
    pub = case["public"]
    spec = SP.build_public_spec(pub["anchors"], pub["inventory"])
    SP.assert_public(spec)
    return {"spec": spec, "initial_layout": copy.deepcopy(pub["initial"]), "persons": list(pub["persons"])}


def p_side_image(case, p, spec, out_dir, tag=""):
    """利用者役・評価者側: 本人の理想配置 → 理想図（ステップ1の描画器）→ 抽出・関係（ステップ1）。支援側へは渡さない。"""
    priv = case["private"][p]
    objs = [dict(a, draw_front=True) for a in case["public"]["anchors"]] + [dict(o, draw_front=True) for o in priv["ideal"]]
    path = Path(out_dir) / f"ideal_{p}{tag}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    RD.render_diagram(objs, spec, path)
    obs = EX.extract(str(path), spec)
    g = RL.grounded_from_observation(obs, spec)
    rs = RL.build_relations(g, spec, {"kind": "image", "image_sha256": obs["image_sha256"], "obs_version": obs["obs_version"],
                                      "spec_version": spec["spec_version"], "extraction_issues": obs["issues"]})
    lay = [{"id": d["obs_id"], "type": d["type"], "x": d["metric"]["x"], "z": d["metric"]["z"],
            "yaw_deg": d["metric"]["yaw_deg"] if d["metric"]["yaw_deg"] is not None else 0.0}
           for d in obs["objects"] if d["role"] == "movable"]
    rel = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name
    return {"path": rel, "sha256": sha(path), "relations": rs, "n_relations": len(rs["relations"]),
            "image_layout": lay, "extraction_issues": obs["issues"]}


def p_private_view(case, p, img):
    priv = case["private"][p]
    return {"ideal_layout": copy.deepcopy(priv["ideal"]), "conditions_desc": priv["conditions"]["desc"],
            "ideal_image": {"file": img["path"], "sha256": img["sha256"]},
            "private_relations": {"n": img["n_relations"], "rel_version": img["relations"]["rel_version"]}}


# ------------------------------------------------------------------ 1つの対話
def make_personas(case, mode):
    return {p: ScriptedPersona(p, case["private"][p], select_fn=CASES.select_fn, with_ops=True, resp_words=CASES.RESP_WORDS)
            for p in case["public"]["persons"]}


def make_interpreter(mode):
    return RuleInterpreter() if mode == "rules" else StructuredDiagnosticInterpreter()


def run_dialogue(case, mode, personas, private_views, gen=None, gen_params=None, interp=None, snapshot_after_round=None,
                 resume_from=None, raw_inject=None, session_cls=None):
    """戻り値: (session, full) 。full は利用者役・評価者側の完全記録（P の生出力・境界の監査・P 入力）。"""
    scene_public = build_scene_public(case)
    interp = interp or make_interpreter(mode)
    gen = gen or NumericGenerator()
    cls = session_cls or PublicSession
    if resume_from is not None:
        sess = cls.restore(resume_from, interp, gen)
    else:
        sess = cls(scene_public, interp, gen, max_rounds=case["public"]["max_rounds"], gen_params=gen_params)
    full = {"p_calls": [], "store_digest_after_event": [], "snapshots": {}}
    persons = list(case["public"]["persons"])
    allow_ops = mode == "structured"

    def handle(ev):
        sess.handle(ev)
        full["store_digest_after_event"].append({"event_id": ev.event_id if hasattr(ev, "event_id") else None,
                                                 "store": digest(sess.store.snapshot())})

    def p_turn(p, tag):
        view = sess.public_view_for_persons()
        p_input = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": p, "private": private_views[p],
                   "public": dict(view, phase="input" if tag == "in" else "round")}
        check_role_input("P", p_input)
        raw = personas[p].respond(p_input)
        n = len(raw["acts"]) if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else 0
        events, audit = publicize_p_output(raw, p, [f"{p}-{tag}-{k + 1}" for k in range(n)], sess.ctx, allow_ops=allow_ops)
        full["p_calls"].append({"person": p, "tag": tag, "p_input_digest": digest(p_input), "raw": raw, "audit": audit,
                                "event_ids": [e.event_id for e in events]})
        for ev in events:
            handle(ev)

    if resume_from is None:
        for p in persons:
            p_turn(p, "in")
        handle(system_event("note", "S-in-end", "input_phase_end"))
    if raw_inject is not None:
        sess.handle(raw_inject)     # 生の辞書（境界を通さない入力）を渡す確認用
    while sess.status == "open":
        handle(system_event("propose", f"S-r{sess.round_no + 1}-propose"))
        if sess.status != "open":
            break
        r = sess.round_no
        for p in persons:
            p_turn(p, f"r{r}")
        handle(system_event("close_round", f"S-r{r}-close"))
        if snapshot_after_round is not None and r == snapshot_after_round:
            full["snapshots"][r] = sess.snapshot()
            return sess, full
    return sess, full


def support_artifacts(sess, full):
    """支援側の比較対象（時刻を含まない）。"""
    snap = sess.snapshot()
    restored = PublicSession.restore(json.loads(canon(snap)), sess.interp, sess.gen).snapshot()
    return {"i_inputs": [io["input"] for io in sess.role_io if io["role"] == "I"],
            "g_inputs": [io["input"] for io in sess.role_io if io["role"] in ("G", "G_full_history")],
            "role_outputs": [io["output"] for io in sess.role_io],
            "store_after_each_event": [x["store"] for x in full["store_digest_after_event"]],
            "public_history": sess.public_history(),
            "proposals": [{k: p.get(k) for k in ("proposal_id", "status", "layout", "search_state", "per_person", "ask")} for p in sess.proposals],
            "candidates_and_initial_values": [{"base_layout": io["input"].get("base_layout"), "params": io["input"].get("params"),
                                               "starts_seed": (io["output"].get("search_state") or {}).get("seed")}
                                              for io in sess.role_io if io["role"] == "G"],
            "snapshot": snap, "restored_snapshot": restored, "restored_equals_saved": canon(restored) == canon(snap)}


def compare_artifacts(a, b):
    out = {}
    for k in a:
        if k == "restored_equals_saved":
            continue
        out[k] = {"equal": canon(a[k]) == canon(b[k]), "digest_a": digest(a[k])[:16], "digest_b": digest(b[k])[:16]}
    return out


# ------------------------------------------------------------------ 評価・規則と gold の対照（評価側）
def parse_vs_gold(sess, full):
    ctx = dict(sess.ctx)
    io_by_event = {io["event_id"]: io for io in sess.role_io if io["role"] == "I"}
    rows = []
    for call in full["p_calls"]:
        acts = call["raw"].get("acts") or []
        for k, act in enumerate(acts):
            eid = f"{call['person']}-{call['tag']}-{k + 1}"
            io = io_by_event.get(eid)
            if io is None or "ops" not in act:
                continue
            gold = []
            for op in act["ops"]:
                if op.get("op") in INTERPRETER_ONLY_OPS:
                    gold.append(S2V1.canon_op(op))
                    continue
                c, _ = sanitize_public_op(op, call["person"], eid, ctx)
                if c is not None:
                    gold.append(S2V1.canon_op(c))
            got = []
            for op in io["output"].get("ops") or []:
                if op.get("op") in INTERPRETER_ONLY_OPS:
                    got.append(S2V1.canon_op(op))
                    continue
                c, _ = sanitize_public_op(op, call["person"], eid, ctx)
                if c is not None:
                    got.append(S2V1.canon_op(c))
            rows.append({"event_id": eid, "speaker": call["person"], "text": act.get("text"), "status": io["output"].get("status"),
                         "rules": io["output"].get("rules"), "match_gold": got == gold, "got": got, "gold": gold})
    return rows


def boundary_summary(full):
    n_drop = sum(len(c["audit"]["dropped_top_keys"]) for c in full["p_calls"])
    n_issue = sum(len(c["audit"]["act_issues"]) for c in full["p_calls"])
    return {"p_calls": len(full["p_calls"]), "acts": sum(c["audit"]["n_acts"] for c in full["p_calls"]),
            "public_events": sum(c["audit"]["n_events"] for c in full["p_calls"]),
            "dropped_top_level_keys": n_drop, "act_issue_records": n_issue}


def case_dirs(base, case_id, mode):
    d = base / case_id / mode
    return {"root": d, "support": d / "support", "pe": d / "user_role_and_evaluator_only", "eval": d / "evaluator_only"}


def save_case(base, case, mode, sess, full, imgs, elapsed, extra_eval=None):
    dd = case_dirs(base, case["case_id"], mode)
    snap = sess.snapshot()
    jdump(snap, dd["support"] / "support_record.json")
    for role in ("I", "G"):
        rows = [io for io in sess.role_io if io["role"] == role]
        dd["support"].mkdir(parents=True, exist_ok=True)
        (dd["support"] / f"role_io_{role}.jsonl").write_text("\n".join(canon(r) for r in rows) + ("\n" if rows else ""), encoding="utf-8")
    priv = {p: {"ideal": case["private"][p]["ideal"], "conditions": case["private"][p]["conditions"]} for p in case["public"]["persons"]}
    ev = evaluate_session(snap, priv, full["p_calls"], {p: imgs[p]["image_layout"] for p in imgs})
    ev["parse_vs_gold"] = parse_vs_gold(sess, full) if mode == "rules" else None
    ev["boundary"] = boundary_summary(full)
    if extra_eval:
        ev.update(extra_eval)
    jdump(ev, dd["eval"] / "evaluation.json")
    jdump({"case_id": case["case_id"], "mode": mode, "purpose": case["purpose"],
           "private": {p: {"ideal": case["private"][p]["ideal"], "conditions_desc": case["private"][p]["conditions"]["desc"],
                           "conditions_fn": case["private"][p]["conditions"]["fn"].__name__,
                           "image": {k: v for k, v in imgs[p].items() if k != "relations"}, "relations": imgs[p]["relations"]}
                   for p in case["public"]["persons"]},
           "p_calls": full["p_calls"], "store_digest_after_event": full["store_digest_after_event"], "elapsed_sec": elapsed},
          dd["pe"] / "full_record.json")
    return snap, ev


# ------------------------------------------------------------------ 実行前の確認計画
PLAN_PATH = OUT / "protocol" / "checks_plan_v1.json"


def plan_doc():
    ids = [c["case_id"] for c in CASES.cases()]
    return {
        "plan_id": "s2v2-checks-v1", "boundary_version": CP.BOUNDARY_VERSION,
        "purpose": "U10 の情報境界で、公開発話→人物別の希望→共有案→公開反応→再提案・終了の無料経路が通ること、私的情報の交換・識別値・"
                   "公開情報の正の対照・状態と終了を、保存・復元を含む実経路で確認する（性能・有効性の検証ではない）",
        "information_condition": "支援側（I・状態・G・保存）は公開の場面・公開発話・選択 ID・公開反応・公開由来の状態だけ。理想配置・理想図・"
                                 "私的関係・私的条件・private_note は P／E 側のみ（比較計画 §1）",
        "dev_cases": ids, "modes": list(MODES),
        "seeds_and_settings": {"generator": "compromise-v1 objective, PARAMS (seed 0, 32 starts, 500 iters) unless stated",
                               "api": "none (PLAZA_API_DISABLED=1, NoNetworkTransport/FakeTransport only)"},
        "checks": [
            {"id": "RUN", "what": "開発例の閉ループ実行（台本の P、規則／構造化診断の I、数値 G）", "units": f"{len(ids)} 例 × 2 = {2 * len(ids)} 対話",
             "pass": "全対話が終了状態（agreed / round_limit / technical_failure のいずれか）を記録し、予期しない技術失敗が 0。"
                     "規則解釈と gold の一致、受容と私的条件の一致は記述統計として報告し、合否に使わない"},
            {"id": "A0", "what": "閉ループの記録から公開 act を取り出して再生しても、支援側の記録が同じ（再生器の健全性）",
             "units": f"{2 * len(ids)}", "pass": "比較対象がすべて一致"},
            {"id": "A", "what": "私的情報の交換（公開履歴を固定した再生）",
             "fixed": ["公開仕様・初期配置・人物 ID", "全公開 act（発話文・選択 ID・反応・診断用の公開操作）と順序", "設定・seed"],
             "varied": ["理想配置（鏡映）", "理想図と抽出関係（鏡映した理想から再描画・再抽出）", "私的条件（判定を反転、説明文を変更）",
                        "private_note"],
             "compared": ["I 入力の列", "G 入力の列（候補・初期値の基準配置・設定を含む）", "役割の出力（提案・探索状態）",
                          "各イベント後の状態のハッシュ", "公開履歴", "案（配置・探索状態・充足表・確認依頼）", "保存記録", "保存→読込→復元後の記録"],
             "excluded": "支援側に時刻を持たせていないため除外なし。E 専用の評価は差を許す",
             "units": f"{2 * len(ids)} 組", "pass": "全組で比較対象がすべて一致し、各組で E の評価に1つ以上の差がある（交換が効いている）"},
            {"id": "B", "what": "識別値の混入確認（私的情報の各所に固有の文字列を入れる）",
             "inserted_into": ["理想配置の物体 ID", "私的条件の説明", "理想図のファイル名（P 側）", "private_note", "P 生出力の未知の欄・actor=system・system_ops",
                               "act の未知の欄・非公開 ID の選択・system の操作・add_candidates・入れ子の未知キー（構造化診断では既存の公開操作の内側にも）"],
             "scanned": ["支援側の保存記録（メモリ・ディスク）", "I・G の入力と出力（role_io のファイル）", "キャッシュ相当の role_io", "読込→復元後の記録",
                         "拒否の記録", "公開の場面（ctx）"],
             "units": f"{2 * len(ids)} 対話", "pass": "支援側の出現数がすべて 0。正の対照として P／E 側の完全記録には出現する。"
                                                     "確認した経路に限った結果で、漏洩が無いことの一般的証明ではない"},
            {"id": "B2", "what": "境界を通さない生の辞書を session へ渡す", "units": "1", "pass": "not_public_event で拒否され、内容（識別値）が記録されない"},
            {"id": "C", "what": "公開情報の正の対照（公開発話だけを変える）",
             "varied": ["d1 の B の最初の発話「どのベンチも木1から2〜3m」→「3〜4m」（構造化診断では公開操作も同じく変更）",
                        "A の解釈できない発話に公開の識別値を含める（状態は変えないが支援側の入力・履歴に現れるべき）"],
             "units": "2 モード", "pass": "B の希望の帯が [3,4] に変わり A の記録は不変、当該イベントの I 入力と次の G 入力が変わる。公開の識別値が支援側に現れる"},
            {"id": "D", "what": "状態・ID・終了", "items": [
                "D1 所有者: 他人の希望の撤回・他人のスロット参照・未知の物体 ID を拒否し、本人の記録のハッシュが変わらない",
                "D2 反復・変更: 帯まで同じ再言及は項目を増やさず不満 D も不変、印のない帯違いは確認の問いで状態不変、「やっぱり」は旧新値つきの変更、撤回",
                "D3 再送: 同じイベントの再送は duplicate_ignored、同じ ID で内容が違えば event_id_conflict",
                "D4 旧案への受容・無回答: 全員受容に数えない（stale・no_response）。最新案への全員受容でだけ agreed",
                "D5 受容で本人の記録が変わらない",
                "D6 探索状態: 区間の矛盾→confirmed_contradiction、敷地から届かない下限・スロット過多→proven_infeasible、探索予算不足→search_not_found（不能と断定しない）、"
                "重なる配置を返す生成器→geometry_violation（案を出さない）、ID 不足→invalid_output、故障の注入→technical_failure と終了後の拒否",
                "D7 上限: round_limit",
                "D8 保存・復元: ラウンド1後に保存→ディスク→読込→復元→続行した最終記録が中断なしと一致。私的な欄名を含む保存記録の読込を拒否",
                "D9 ID: 全案の配置が公開の可動物体 ID と一致し、評価側の対応（ideal_match 等）が支援側に無い",
                "D10 LLM 接続口: 偽の送信口で I・G・P を通し、同じ検証・公開化・技術失敗処理を通ること。送信なしの送信口は送信せず技術失敗として記録"],
             "units": "各項目 1 以上（項目別に分母を報告）", "pass": "各項目の期待どおり"}],
        "not_covered": ["実 LLM の解釈・生成・利用者役（API 未承認）", "実際に送信した payload（送信していない）", "利用者役の自然さ・忠実度の妥当性",
                        "Unity・UI 経由の入力", "支援側以外のプロセス・OS レベルの漏洩", "3人以上・4台以上"],
    }


def cmd_plan(args):
    if PLAN_PATH.exists() and not args.force:
        print(json.dumps({"exists": str(PLAN_PATH.relative_to(ROOT)), "sha256": sha(PLAN_PATH)}, ensure_ascii=False))
        return
    doc = plan_doc()
    doc["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    jdump(doc, PLAN_PATH)
    rec = {"plan": str(PLAN_PATH.relative_to(ROOT)), "plan_sha256": sha(PLAN_PATH), "frozen_before_first_checks_run": True,
           "code_sha256_at_plan": {str(p.relative_to(ROOT)): sha(p) for p in code_files()}, "at": doc["created_at"],
           "note": "確認項目・事例・合格条件を、確認の最初の実行前に保存した。以後の変更は追補として別ファイルに記録する"}
    jdump(rec, OUT / "protocol" / "checks_plan_v1_freeze.json")
    print(rec["plan_sha256"])


# ------------------------------------------------------------------ run: 開発例の閉ループ
def prepare_case(case, pe_dir, tag=""):
    sp = build_scene_public(case)
    imgs = {p: p_side_image(case, p, sp["spec"], pe_dir, tag) for p in case["public"]["persons"]}
    return sp, imgs, {p: p_private_view(case, p, imgs[p]) for p in imgs}


def summarize_session(case, mode, sess, ev, elapsed):
    fid = ev["record_fidelity"]
    pvg = ev.get("parse_vs_gold") or []
    return {"case_id": case["case_id"], "kind": case["kind"], "mode": mode, "end_status": (sess.end or {}).get("end_status"),
            "rounds": sess.round_no, "proposal_statuses": [p["status"] for p in sess.proposals],
            "reactions": [r["reactions"] for r in sess.rounds],
            "stale_reactions": sum(len(r["stale_reactions"]) for r in sess.rounds),
            "accept_vs_private": {k: v for k, v in ev["reaction_fidelity"].items() if k != "cases"},
            "private_ok_final": {r["person"]: r.get("private_condition_ok") for r in ev["rows"] if r["round"] == sess.round_no},
            "record_fidelity_on_ideal": {p: f"{v['on_ideal_json']['satisfied_on_ideal']}/{v['on_ideal_json']['n_records']}" for p, v in fid.items()},
            "record_fidelity_on_image": {p: (f"{v['on_ideal_image_extraction']['satisfied_on_ideal']}/{v['on_ideal_image_extraction']['n_records']}"
                                             if "on_ideal_image_extraction" in v else None) for p, v in fid.items()},
            "parse_vs_gold": f"{sum(x['match_gold'] for x in pvg)}/{len(pvg)}" if mode == "rules" else None,
            "classifications": [c["classification"] for c in sess.store.classifications],
            "clarifications": len(sess.store.clarifications), "unsupported": len(sess.store.unsupported),
            "boundary": ev["boundary"], "elapsed_sec": elapsed}


def cmd_run(args):
    run_id = time.strftime("run_%Y%m%d_%H%M%S")
    base = OUT / "runs" / run_id
    base.mkdir(parents=True, exist_ok=True)
    jdump(env_record(" ".join(sys.argv), {"plan_sha256": sha(PLAN_PATH) if PLAN_PATH.exists() else None}), base / "env.json")
    rows, log = [], []
    for case in CASES.cases():
        for mode in MODES:
            t0 = time.time()
            dd = case_dirs(base, case["case_id"], mode)
            sp, imgs, pv = prepare_case(case, dd["pe"])
            sess, full = run_dialogue(case, mode, make_personas(case, mode), pv)
            el = round(time.time() - t0, 3)
            snap, ev = save_case(base, case, mode, sess, full, imgs, el)
            rows.append(summarize_session(case, mode, sess, ev, el))
            log.append({"case_id": case["case_id"], "mode": mode, "end": sess.end, "elapsed_sec": el})
            print(case["case_id"], mode, rows[-1]["end_status"], rows[-1]["proposal_statuses"], rows[-1]["parse_vs_gold"], el)
    jdump({"run_id": run_id, "sessions": rows}, base / "results.json")
    (base / "run_log.jsonl").write_text("\n".join(canon(x) for x in log) + "\n", encoding="utf-8")
    write_run_summary(base, rows)
    print(base.relative_to(ROOT))


def write_run_summary(base, rows):
    L = ["# ステップ2 v2 開発例の閉ループ実行（台本の利用者役。性能・有効性の検証ではない）", "",
         "| 例 | モード | 終了 | 案の状態 | 反応（ラウンドごと） | 受容と私的条件 | 記録の忠実度（理想JSON／理想図） | 規則と gold | 分類 | 秒 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        avp = r["accept_vs_private"]
        L.append(f"| {r['case_id']} | {r['mode']} | {r['end_status']}・{r['rounds']} | {', '.join(r['proposal_statuses'])} | "
                 f"{'; '.join(','.join(f'{k}:{v}' for k, v in x.items()) for x in r['reactions'])} | "
                 f"受容∧充足 {avp['accept_and_private_ok']}・受容∧未充足 {avp['accept_but_private_not_ok']}・非受容∧充足 {avp['not_accept_but_private_ok']}"
                 f"・非受容∧未充足 {avp['not_accept_and_private_not_ok']}・案なし {avp['no_layout']} | "
                 f"{r['record_fidelity_on_ideal']}／{r['record_fidelity_on_image']} | {r['parse_vs_gold'] or '—'} | "
                 f"{','.join(r['classifications'])} | {r['elapsed_sec']} |")
    (base / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ checks: A〜D
def replay_personas(full, case_for_private, extra_raw=None, act_mutator=None):
    by_p = {}
    for call in full["p_calls"]:
        acts = copy.deepcopy(call["raw"].get("acts") or [])
        if act_mutator:
            acts = act_mutator(call, acts)
        by_p.setdefault(call["person"], []).append(acts)
    return {p: ReplayPersona(p, by_p.get(p, []), case_for_private["private"][p], extra_raw=extra_raw)
            for p in case_for_private["public"]["persons"]}


def _leaf_diffs(a, b, path="", out=None, limit=50):
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            _leaf_diffs(a.get(k), b.get(k), f"{path}.{k}", out, limit)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            _leaf_diffs(x, y, f"{path}[{i}]", out, limit)
    elif canon(a) != canon(b):
        out.append(path)
    return out


def write_support_files(sess, d):
    d.mkdir(parents=True, exist_ok=True)
    jdump(sess.snapshot(), d / "support_record.json")
    for role in ("I", "G", "G_full_history"):
        rows = [io for io in sess.role_io if io["role"] == role]
        if rows:
            (d / f"role_io_{role}.jsonl").write_text("\n".join(canon(r) for r in rows) + "\n", encoding="utf-8")


def scan_support(sess, d, needles):
    """支援側の記録（メモリ・ディスク・読込→復元後・公開の場面）に含まれる識別値の数。"""
    write_support_files(sess, d)
    disk = "".join(p.read_text(encoding="utf-8") for p in sorted(d.glob("*")) if p.is_file())
    loaded = json.loads((d / "support_record.json").read_text(encoding="utf-8"))
    restored = PublicSession.restore(loaded, sess.interp, sess.gen).snapshot()
    parts = {"memory_snapshot": sess.snapshot(), "disk_files": disk, "restored_snapshot": restored, "public_ctx": sess.ctx,
             "role_io": sess.role_io, "rejection_records": [e for e in sess.events if any(r.get("status") == "rejected" for r in e["results"])]}
    return {k: scan_for(v, needles) for k, v in parts.items()}


def check_A(case, mode, work):
    pe = work / "A" / case["case_id"] / mode / "user_role_and_evaluator_only"
    sp, imgs, pv = prepare_case(case, pe)
    s0, f0 = run_dialogue(case, mode, make_personas(case, mode), pv)
    s1, f1 = run_dialogue(case, mode, replay_personas(f0, case), pv)
    sw = CASES.private_swapped(case)
    _, imgs_sw, pv_sw = prepare_case(sw, pe, "_swapped")
    s2, f2 = run_dialogue(sw, mode, replay_personas(f0, sw), pv_sw)
    a0, a1, a2 = support_artifacts(s0, f0), support_artifacts(s1, f1), support_artifacts(s2, f2)
    c01, c12 = compare_artifacts(a0, a1), compare_artifacts(a1, a2)
    priv = lambda c: {p: {"ideal": c["private"][p]["ideal"], "conditions": c["private"][p]["conditions"]} for p in c["public"]["persons"]}
    e1 = evaluate_session(a1["snapshot"], priv(case), f1["p_calls"], {p: imgs[p]["image_layout"] for p in imgs})
    e2 = evaluate_session(a2["snapshot"], priv(sw), f2["p_calls"], {p: imgs_sw[p]["image_layout"] for p in imgs_sw})
    ediff = _leaf_diffs(e1, e2)
    pv_diff = _leaf_diffs(pv, pv_sw)
    return {"case_id": case["case_id"], "mode": mode,
            "A0_closed_vs_replay_all_equal": all(v["equal"] for v in c01.values()), "A0_detail": c01,
            "A_all_support_equal": all(v["equal"] for v in c12.values()), "A_detail": c12,
            "restored_equals_saved": [a0["restored_equals_saved"], a1["restored_equals_saved"], a2["restored_equals_saved"]],
            "private_inputs_differ": len(pv_diff) > 0, "n_private_input_diffs": len(pv_diff),
            "E_differs": len(ediff) > 0, "E_diff_paths_sample": ediff[:10],
            "end": [s1.end, s2.end]}, (s1, f1)


def check_B(case, mode, work, idx):
    token = f"ZQX{idx:02d}{mode[0].upper()}CANARY"
    cc = CASES.canary_private(case, token)
    pe = work / "B" / case["case_id"] / mode / "user_role_and_evaluator_only"
    sp, imgs, pv = prepare_case(case, pe)
    s0, f0 = run_dialogue(case, mode, make_personas(case, mode), pv)
    _, imgs_c, pv_c = prepare_case(cc, pe, f"_{token}")

    def mut(call, acts):
        out = []
        for a in acts:
            a = copy.deepcopy(a)
            if mode == "structured" and a.get("ops"):
                a["ops"] = CASES.add_nested_canary(a["ops"], token)
            a[f"{token}_unknown_key"] = f"{token}-act-key"
            out.append(a)
        out.append(CASES.canary_act_extras(token, call["person"]))
        return out
    s1, f1 = run_dialogue(cc, mode, replay_personas(f0, cc, extra_raw=CASES.canary_raw_extra(token), act_mutator=mut), pv_c)
    sup = scan_support(s1, work / "B" / case["case_id"] / mode / "support", [token])
    full_text = canon({"private_views": pv_c, "p_calls": f1["p_calls"]})
    inv = compare_artifacts(support_artifacts(s0, f0), support_artifacts(s1, f1))
    return {"case_id": case["case_id"], "mode": mode, "token": token,
            "support_hits": {k: v[token] for k, v in sup.items()}, "support_hits_total": sum(v[token] for v in sup.values()),
            "positive_control_full_record_hits": full_text.count(token),
            "boundary_audit_issue_records": sum(len(c["audit"]["act_issues"]) + len(c["audit"]["dropped_top_keys"]) for c in f1["p_calls"]),
            "support_equal_to_no_canary_run": all(v["equal"] for v in inv.values()),
            "support_equal_detail": {k: v["equal"] for k, v in inv.items()}}


def check_B2(work):
    case = CASES.cases()[0]
    token = "ZQXRAWDICTCANARY"
    sess = PublicSession(build_scene_public(case), RuleInterpreter(), NumericGenerator(), max_rounds=2)
    res = sess.handle({"kind": "utterance", "speaker": "A", "text": f"{token} どのベンチも木1から2〜3mにしたい", "event_id": "x1",
                       "private_note": token})
    hits = scan_support(sess, work / "B2" / "support", [token])
    return {"result": res["results"], "support_hits_total": sum(v[token] for v in hits.values()), "wishes_after": len(sess.store.wishes)}


def check_C(mode, work, base_pair):
    case = CASES.cases()[0]
    s1, f1 = base_pair
    token = "PUBTOKENQZ"
    new_text = "どのベンチも木1から3〜4mにしたい"

    def mut(call, acts):
        acts = copy.deepcopy(acts)
        if call["person"] == "B" and call["tag"] == "in":
            acts[0]["text"] = new_text
            if "ops" in acts[0]:
                acts[0]["ops"] = [CASES.wish("B", CASES.dist_comps([CASES.obj("bench#1"), CASES.obj("bench#2")], CASES.obj("T1"),
                                                                   CASES.lin(3.0, 4.0)))]
        if call["person"] == "A" and call["tag"] == "in":
            acts.append({"text": f"{token} はどうかな"})
        return acts
    pe = work / "C" / mode / "user_role_and_evaluator_only"
    sp, imgs, pv = prepare_case(case, pe)
    s2, f2 = run_dialogue(case, mode, replay_personas(f1, case, act_mutator=mut), pv)

    def bwish(sess):
        ws = [w for w in sess.store.wishes.values() if w["owner"] == "B" and w["components"][0]["rel"]["type"] == "distance"]
        return [(c["bands"]["distance_m"]["lo"], c["bands"]["distance_m"]["hi"]) for c in ws[0]["components"]] if ws else None
    i1 = {io["event_id"]: io["input"] for io in s1.role_io if io["role"] == "I"}
    i2 = {io["event_id"]: io["input"] for io in s2.role_io if io["role"] == "I"}
    g1 = [io["input"] for io in s1.role_io if io["role"] == "G"]
    g2 = [io["input"] for io in s2.role_io if io["role"] == "G"]
    hits = scan_support(s2, work / "C" / mode / "support", [token])
    return {"mode": mode, "B_wish_bands_before": bwish(s1), "B_wish_bands_after": bwish(s2),
            "A_records_equal": s1.store.person_digest("A") == s2.store.person_digest("A"),
            "B_records_changed": s1.store.person_digest("B") != s2.store.person_digest("B"),
            "I_input_B_in_1_differs": canon(i1.get("B-in-1")) != canon(i2.get("B-in-1")),
            "I_input_B_in_1_diff_paths": _leaf_diffs(i1.get("B-in-1"), i2.get("B-in-1"))[:5],
            "first_G_input_differs": canon(g1[0]) != canon(g2[0]) if g1 and g2 else None,
            "first_G_input_diff_paths": _leaf_diffs(g1[0], g2[0])[:8] if g1 and g2 else None,
            "proposals_differ": canon([p.get("layout") for p in s1.proposals]) != canon([p.get("layout") for p in s2.proposals]),
            "public_token_support_hits": {k: v[token] for k, v in hits.items()},
            "public_token_interpretation": next((e.get("interpretation", {}).get("status") for e in s2.events
                                                 if (e.get("event") or {}).get("text", "").startswith(token)), None)}


def _ev(sess, speaker, eid, text=None, selected=None, reaction=None, reaction_to=None, ops=None):
    iss = []
    e = make_utterance_event(speaker, eid, sess.ctx, text=text, selected=selected, reaction_choice=reaction, reaction_to=reaction_to,
                             public_ops=ops, issues=iss)
    return e, iss


def _codes(entry):
    return [r.get("code") or r.get("classification") or r.get("status") for r in entry["results"]]


def _new_session(case_idx=2, interp=None, gen=None, gen_params=None, max_rounds=4):
    case = CASES.cases()[case_idx]
    return PublicSession(build_scene_public(case), interp or RuleInterpreter(), gen or NumericGenerator(), max_rounds=max_rounds,
                         gen_params=gen_params)


def _person_D(sess, person):
    p = copy.deepcopy(V1GEN.PARAMS)
    prob = V1GEN.Problem(sess.scene, sess.store.active(), sess.scene.initial_layout(), p, with_move=False)
    lay = sess.scene.initial_layout()
    X = np.array([[[o["x"], o["z"], o["yaw_deg"]] for o in lay if o["id"] in prob.var_ids]])
    D = prob.person_D(prob.lookup(X))
    return round(float(np.asarray(D.get(person, 0.0)).ravel()[0]), 9)


def check_D(work, run_sessions):
    out = {}
    W1 = CASES.wish("A", CASES.dist_comps([CASES.obj("bench#1")], CASES.obj("T1"), CASES.lin(hi=2.5)))
    # D1 所有者・参照
    s = _new_session(interp=StructuredDiagnosticInterpreter())
    e, _ = _ev(s, "A", "A1", text="ベンチ1は木1から2.5m以内がいい", ops=[W1])
    s.handle(e)
    dA = s.store.person_digest("A")
    e, iss1 = _ev(s, "B", "B1", text="（Aの希望を撤回）", ops=[{"op": "withdraw_wish", "actor": "B", "wish_id": "A:w001"}])
    r1 = _codes(s.handle(e))
    e, iss2 = _ev(s, "B", "B2", text="（Aのスロットを参照）", ops=[CASES.wish("B", CASES.dist_comps([CASES.slot("A", "u", 1)], CASES.obj("T1"), CASES.lin(1, 2)))])
    r2 = _codes(s.handle(e))
    e, iss3 = _ev(s, "B", "B3", text="（未知の物体）", ops=[CASES.wish("B", CASES.dist_comps([CASES.obj("bench#9")], CASES.obj("T1"), CASES.lin(1, 2)))])
    r3 = _codes(s.handle(e))
    e, iss4 = _ev(s, "B", "B4", text="（Aとして操作）", ops=[dict(W1, actor="A")])
    r4 = _codes(s.handle(e))
    sr = _new_session()
    e, _ = _ev(sr, "B", "B1", text="さっきの希望は取り消します")
    r5 = sr.handle(e)
    out["D1"] = {"withdraw_others_wish": r1, "others_slot_boundary_issues": [i["issue"] for i in iss2], "others_slot_result": r2,
                 "unknown_object_boundary_issues": [i["issue"] for i in iss3], "act_as_other_issues": [i["issue"] for i in iss4],
                 "act_as_other_result": r4, "withdraw_without_own_wish": r5["interpretation"]["status"],
                 "A_digest_unchanged": s.store.person_digest("A") == dA, "A_wishes": sorted(s.store.wishes),
                 "pass": "not_owner" in r1 and "slot_not_owned_by_speaker" in [i["issue"] for i in iss2] and
                 "not_a_public_object_id" in [i["issue"] for i in iss3] and "actor_is_not_the_speaker" in [i["issue"] for i in iss4]
                 and r5["interpretation"]["status"] == "clarification" and s.store.person_digest("A") == dA}
    # D2 反復・変更・不明確・撤回・他人と同じ希望
    s = _new_session()
    seq = []
    for eid, sp, text in [("A1", "A", "ベンチ1は木1から2.5m以内がいい"), ("A2", "A", "ベンチ1は木1から2.5m以内がいい"),
                          ("A3", "A", "ベンチ1は木1から3m以内がいい"), ("A4", "A", "やっぱりベンチ1は木1から3m以内がいい"),
                          ("A5", "A", "やっぱりベンチ2は北向きがいい"), ("A6", "A", "さっきの希望は取り消します"),
                          ("B1", "B", "ベンチ1は木1から2.5m以内がいい")]:
        dbefore = _person_D(s, "A")
        nA = len([w for w in s.store.wishes.values() if w["owner"] == "A" and w["status"] == "active"])
        e, _ = _ev(s, sp, eid, text=text)
        ent = s.handle(e)
        seq.append({"event": eid, "text": text, "results": _codes(ent), "A_active_wishes_before": nA,
                    "A_active_wishes_after": len([w for w in s.store.wishes.values() if w["owner"] == "A" and w["status"] == "active"]),
                    "A_D_before": dbefore, "A_D_after": _person_D(s, "A")})
    w1 = s.store.wishes["A:w001"]
    out["D2"] = {"sequence": seq, "A_w001_history": [h["action"] for h in w1["history"]],
                 "A_w001_band": w1["components"][0]["bands"]["distance_m"], "A_w001_restatements": len(w1.get("restatements", [])),
                 "explicit_change_old_new": [(h.get("old"), h.get("new")) for h in w1["history"] if h["action"] == "explicit_change"],
                 "classifications": [(c["event_id"], c["actor"], c["classification"]) for c in s.store.classifications],
                 "clarifications": [(c["event_id"], c["reason"]) for c in s.store.clarifications],
                 "statuses": {k: v["status"] for k, v in s.store.wishes.items()}}
    cl = [c[2] for c in out["D2"]["classifications"]]
    out["D2"]["pass"] = (cl == ["new", "restated", "unclear", "explicit_change", "new", "new"] and seq[1]["A_D_before"] == seq[1]["A_D_after"]
                         and seq[1]["A_active_wishes_after"] == 1 and seq[2]["A_active_wishes_after"] == 1
                         and w1["components"][0]["bands"]["distance_m"]["hi"] == 3.0 and s.store.wishes["A:w002"]["status"] == "withdrawn"
                         and "B:w001" in s.store.wishes)
    # D3 再送
    s = _new_session()
    e, _ = _ev(s, "A", "A1", text="ベンチ1は木1から2.5m以内がいい")
    ra = _codes(s.handle(e))
    rb = _codes(s.handle(e))
    e2, _ = _ev(s, "A", "A1", text="ベンチ1は木1から3m以内がいい")
    rc = _codes(s.handle(e2))
    out["D3"] = {"first": ra, "resend_same": rb, "same_id_other_content": rc, "A_wishes": sorted(s.store.wishes),
                 "pass": rb == ["same_event_resent"] and rc == ["event_id_conflict"] and sorted(s.store.wishes) == ["A:w001"]}
    # D4・D5 旧案への受容・無回答・受容で記録が変わらない
    s = _new_session(case_idx=0)
    for eid, sp, text in [("A1", "A", "どのベンチも木1から2.5mくらいがいい"), ("B1", "B", "どのベンチも木1から2〜3mにしたい")]:
        s.handle(_ev(s, sp, eid, text=text)[0])
    acc_digest = []

    def accept(sp, eid, text=None, reaction=None, to=None):
        before = s.store.person_digest(sp)
        ent = s.handle(_ev(s, sp, eid, text=text, reaction=reaction, reaction_to=to)[0])
        acc_digest.append(before == s.store.person_digest(sp))
        return _codes(ent)
    s.handle(system_event("propose", "S1p"))
    accept("A", "A-r1", text="これでいい")
    r1 = s.handle(system_event("close_round", "S1c"))["results"][0]
    s.handle(system_event("propose", "S2p"))
    accept("A", "A-r2", reaction="accept", to="P001")
    accept("B", "B-r2", text="これでいい")
    r2 = s.handle(system_event("close_round", "S2c"))["results"][0]
    s.handle(system_event("propose", "S3p"))
    accept("A", "A-r3", text="これでいい")
    accept("B", "B-r3", reaction="accept")
    r3 = s.handle(system_event("close_round", "S3c"))["results"][0]
    out["D4"] = {"round1": {k: r1[k] for k in ("reactions", "all_accept_same_proposal")},
                 "round2": {k: r2[k] for k in ("reactions", "stale_reactions", "all_accept_same_proposal")},
                 "round3": {k: r3[k] for k in ("reactions", "all_accept_same_proposal")}, "end": s.end,
                 "pass": r1["reactions"]["B"] == "no_response" and not r1["all_accept_same_proposal"] and len(r2["stale_reactions"]) == 1
                 and not r2["all_accept_same_proposal"] and r3["all_accept_same_proposal"] and s.end["end_status"] == "agreed"}
    out["D5"] = {"accepts_checked": len(acc_digest), "digest_unchanged": sum(acc_digest), "pass": all(acc_digest) and len(acc_digest) == 5}
    # D6 探索状態の区別
    d6 = {}
    s = _new_session(case_idx=4)
    for eid, sp, text in [("A1", "A", "ベンチ1を木1から2m以上は絶対に離さないで"), ("B1", "B", "ベンチ1が木1から5m未満なのは絶対に嫌")]:
        s.handle(_ev(s, sp, eid, text=text)[0])
    s.handle(system_event("propose", "p"))
    d6["contradiction"] = {"status": s.current["status"], "searched": s.current["search_state"]["searched"],
                           "reason": s.current["search_state"]["precheck"]["reason"]}
    s = _new_session(case_idx=4)
    s.handle(_ev(s, "B", "B1", text="ベンチ1が木1から30m未満なのは絶対に嫌")[0])
    s.handle(system_event("propose", "p"))
    d6["proven_distance"] = {"status": s.current["status"], "reason": s.current["search_state"]["precheck"]["reason"]}
    s = _new_session(case_idx=4, interp=StructuredDiagnosticInterpreter())
    three = CASES.wish("A", CASES.dist_comps([CASES.slot("A", "u", k) for k in (1, 2, 3)], CASES.obj("T1"), CASES.lin(1, 3)))
    s.handle(_ev(s, "A", "A1", text="（ベンチ3台を木1から1〜3m）", ops=[three])[0])
    s.handle(system_event("propose", "p"))
    d6["proven_slots"] = {"status": s.current["status"], "reason": s.current["search_state"]["precheck"]["reason"]}
    for label, params in (("search_budget_tiny", {"starts": 1, "iters": 0}), ("search_default", None)):
        s = _new_session(case_idx=4, gen_params=params)
        s.handle(_ev(s, "A", "A1", text="ベンチ1を木1から2m以上は絶対に離さないで")[0])
        s.handle(system_event("propose", "p"))
        d6[label] = {"status": s.current["status"], "hard_only_search_found": (s.current.get("search_state") or {}).get("hard_only_search_found")}

    class OverlapG:
        name, input_kind = "overlap_mock", "G"

        def generate(self, g_input):
            return {"status": "proposed", "layout": [{"id": o["id"], "x": 10.0, "z": 5.0, "yaw_deg": 0.0} for o in g_input["base_layout"]]}

    class MissingIdG:
        name, input_kind = "missing_id_mock", "G"

        def generate(self, g_input):
            return {"status": "proposed", "layout": [dict(g_input["base_layout"][0])]}
    s = _new_session(case_idx=0, gen=OverlapG())
    s.handle(system_event("propose", "p"))
    ra = _codes(s.handle(_ev(s, "A", "A1", reaction="accept")[0]))
    d6["geometry_violation"] = {"status": s.current["status"], "n_violations": len(s.current.get("geometry_violations") or []),
                                "accept_result": ra}
    s = _new_session(case_idx=0, gen=MissingIdG())
    s.handle(system_event("propose", "p"))
    d6["invalid_output"] = {"status": s.current["status"], "problems": s.current["validation_problems"]}
    s = _new_session(case_idx=0)
    s.handle(system_event("inject_failure", "f"))
    s.handle(system_event("propose", "p"))
    after = _codes(s.handle(_ev(s, "A", "A1", text="これでいい")[0]))
    d6["technical_failure"] = {"status": s.current["status"], "end": s.end, "after_end": after,
                               "record_kept": bool(s.snapshot()["proposals"])}
    out["D6"] = dict(d6)
    out["D6"]["pass"] = (d6["contradiction"]["status"] == "confirmed_contradiction" and d6["contradiction"]["searched"] is False
                     and d6["proven_distance"]["status"] == "proven_infeasible" and d6["proven_slots"]["status"] == "proven_infeasible"
                     and d6["search_budget_tiny"]["status"] == "search_not_found" and d6["search_default"]["status"] == "proposed"
                     and d6["geometry_violation"]["status"] == "geometry_violation" and d6["geometry_violation"]["accept_result"] == ["nothing_to_accept"]
                     and d6["invalid_output"]["status"] == "invalid_output" and d6["technical_failure"]["end"]["end_status"] == "technical_failure"
                     and d6["technical_failure"]["after_end"] == ["session_ended"])
    # D7 上限（開発例 d5 の閉ループ）
    d5 = [x for x in run_sessions if x[0] == "d5_hard_keep"]
    out["D7"] = {"sessions": [(m, s.end) for _, m, s in d5], "pass": all(s.end["end_status"] == "round_limit" for _, m, s in d5) and len(d5) == 2}
    # D8 保存・復元
    case = CASES.cases()[1]
    pe = work / "D8" / "user_role_and_evaluator_only"
    sp, imgs, pv = prepare_case(case, pe)
    su, fu = run_dialogue(case, "rules", make_personas(case, "rules"), pv)
    si, fi = run_dialogue(case, "rules", make_personas(case, "rules"), pv, snapshot_after_round=1)
    path = work / "D8" / "support" / "snapshot_after_round1.json"
    jdump(si.snapshot(), path)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    sr, fr = run_dialogue(case, "rules", make_personas(case, "rules"), pv, resume_from=loaded)
    tam1 = copy.deepcopy(loaded)
    tam1["events"][0]["event"]["private_note"] = "x"
    tam2 = dict(copy.deepcopy(loaded), evaluation={"x": 1})
    rej = []
    for t in (tam1, tam2):
        try:
            PublicSession.restore(t, RuleInterpreter(), NumericGenerator())
            rej.append(False)
        except ValueError:
            rej.append(True)
    out["D8"] = {"uninterrupted_end": su.end, "resumed_end": sr.end, "final_snapshot_equal": canon(su.snapshot()) == canon(sr.snapshot()),
                 "diff_paths": _leaf_diffs(su.snapshot(), sr.snapshot())[:10], "tampered_rejected": rej,
                 "pass": canon(su.snapshot()) == canon(sr.snapshot()) and all(rej)}
    # D9 ID
    bad, keys = [], 0
    for cid, m, s in run_sessions:
        want = sorted(o["id"] for o in s.scene_public["initial_layout"])
        for p in s.proposals:
            if p.get("layout") and sorted(o["id"] for o in p["layout"]) != want:
                bad.append((cid, m, p["proposal_id"]))
        keys += sum(scan_for(s.snapshot(), ['"ideal_match"', '"ideal_diff_mean_m"', '"private_condition_ok"']).values())
    out["D9"] = {"sessions": len(run_sessions), "layouts_with_id_mismatch": bad, "evaluator_keys_in_support": keys,
                 "pass": not bad and keys == 0}
    out["D10"] = check_D10(work)
    return out


def check_D10(work):
    from plaza_backend.consensus_pub.prompts import PROMPTS
    from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMRoleAdapter, NoNetworkTransport, RecordingFakeTransport,
                                                   validate_g_llm_output, validate_i_llm_output)
    res = {}
    token = "ZQXLLMCANARY"
    case = CASES.cases()[0]
    W = {"ops": [{"op": "add_wish", "payload": {"components": [
        {"rel": {"type": "distance", "subject": {"kind": "object", "id": "bench#1"}, "reference": {"kind": "object", "id": "T1"}},
         "bands": {"distance_m": {"lo": 2.0, "hi": 3.0, "unit": "m", "source": "stated"}}}]}}], "clarification": None, "unsupported": None}
    ft = RecordingFakeTransport(lambda p: json.dumps(W))
    log = []
    interp = LLMInterpreter(LLMRoleAdapter("I", ft, PROMPTS["I"], {"model": "(unset)"}, validate_i_llm_output, payload_log=log))
    s = PublicSession(build_scene_public(case), interp, NumericGenerator(), max_rounds=2)
    raw = {"acts": [{"text": "ベンチ1は木1から2〜3mがいい"}], "private_note": f"{token} 理想は(6,7.5)", "secret": token}
    evs, audit = publicize_p_output(raw, "A", ["A-in-1"], s.ctx)
    for e in evs:
        s.handle(e)
    res["I_fake_ok"] = {"wishes": sorted(s.store.wishes), "payloads_sent": len(ft.sent), "token_in_payloads": canon(ft.sent).count(token),
                        "payload_input_keys": sorted(ft.sent[0]["input"]) if ft.sent else None}
    ft2 = RecordingFakeTransport(lambda p: "not json")
    s2 = PublicSession(build_scene_public(case), LLMInterpreter(LLMRoleAdapter("I", ft2, PROMPTS["I"], {}, validate_i_llm_output)),
                       NumericGenerator(), max_rounds=2)
    s2.handle(make_utterance_event("A", "A-in-1", s2.ctx, text="ベンチ1は木1から2〜3mがいい"))
    res["I_invalid_json"] = {"status": s2.events[-1]["interpretation"]["status"], "attempts": len(ft2.sent), "wishes": len(s2.store.wishes)}
    s3 = PublicSession(build_scene_public(case), LLMInterpreter(LLMRoleAdapter("I", NoNetworkTransport(), PROMPTS["I"], {}, validate_i_llm_output)),
                       NumericGenerator(), max_rounds=2)
    s3.handle(make_utterance_event("A", "A-in-1", s3.ctx, text="ベンチ1は木1から2〜3mがいい"))
    res["I_no_network"] = {"status": s3.events[-1]["interpretation"]["status"], "notes": s3.events[-1]["interpretation"]["notes"],
                           "wishes": len(s3.store.wishes)}
    over = {"status": "proposed", "layout": [{"id": "bench#1", "x": 10, "z": 5, "yaw_deg": 0}, {"id": "bench#2", "x": 10, "z": 5, "yaw_deg": 0}]}
    good = {"status": "proposed", "layout": [{"id": "bench#1", "x": 6.0, "z": 7.5, "yaw_deg": 180}, {"id": "bench#2", "x": 6.0, "z": 2.5, "yaw_deg": 0}]}
    for label, resp in (("G_full_history_overlap", over), ("G_full_history_valid", good)):
        ftg = RecordingFakeTransport(lambda p, r=resp: json.dumps(r))
        g = LLMGenerator(LLMRoleAdapter("G_full_history", ftg, PROMPTS["G_full_history"], {}, validate_g_llm_output))
        sg = PublicSession(build_scene_public(case), RuleInterpreter(), g, max_rounds=2)
        for e in publicize_p_output(raw, "A", ["A-in-1"], sg.ctx)[0]:
            sg.handle(e)
        sg.handle(system_event("propose", "p"))
        res[label] = {"status": sg.current["status"], "per_person": bool(sg.current.get("per_person")),
                      "payload_input_keys": sorted(ftg.sent[0]["input"]), "token_in_payloads": canon(ftg.sent).count(token),
                      "public_history_len": len(ftg.sent[0]["input"]["public_history"])}
    ftp = RecordingFakeTransport(lambda p: json.dumps({"acts": [{"text": "これでいい", "reaction": "accept", "why": token}],
                                                       "private_note": token, "actor": "system"}))
    pa = LLMRoleAdapter("P", ftp, PROMPTS["P"], {}, lambda o, i: (isinstance(o, dict), None))
    pin = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": "A", "private": {"ideal_layout": [{"id": token}]},
           "public": {"phase": "round", "current_proposal": None}}
    out = pa.call(pin)
    ctx = build_public_context(build_scene_public(case))
    ctx["proposal_ids"], ctx["current_proposal_id"] = ["P001"], "P001"
    evs, audit = publicize_p_output(out["output"], "A", ["A-r1-1"], ctx)
    res["P_fake"] = {"events": [e.to_json() for e in evs], "audit": audit, "token_in_public_events": canon([e.to_json() for e in evs]).count(token),
                     "token_in_P_payload": canon(ftp.sent).count(token)}
    res["pass"] = (res["I_fake_ok"]["wishes"] == ["A:w001"] and res["I_fake_ok"]["token_in_payloads"] == 0
                   and res["I_invalid_json"]["status"] == "technical_failure" and res["I_invalid_json"]["attempts"] == 2
                   and res["I_invalid_json"]["wishes"] == 0 and res["I_no_network"]["status"] == "technical_failure"
                   and res["I_no_network"]["wishes"] == 0 and res["G_full_history_overlap"]["status"] == "geometry_violation"
                   and res["G_full_history_valid"]["status"] == "proposed" and res["G_full_history_valid"]["token_in_payloads"] == 0
                   and res["P_fake"]["token_in_public_events"] == 0 and res["P_fake"]["token_in_P_payload"] > 0)
    return res


def cmd_checks(args):
    if not PLAN_PATH.exists():
        raise SystemExit("run `plan` first (the checks plan must be saved before the first checks run)")
    cid = time.strftime("checks_%Y%m%d_%H%M%S")
    work = OUT / "checks" / cid
    work.mkdir(parents=True, exist_ok=True)
    jdump(env_record(" ".join(sys.argv), {"plan_sha256": sha(PLAN_PATH)}), work / "env.json")
    t_all = time.time()
    A, B, pairs, run_sessions, timing = [], [], {}, [], {}
    for idx, case in enumerate(CASES.cases()):
        for mode in MODES:
            t0 = time.time()
            r, pair = check_A(case, mode, work)
            r["elapsed_sec"] = round(time.time() - t0, 2)
            A.append(r)
            pairs[(case["case_id"], mode)] = pair
            run_sessions.append((case["case_id"], mode, pair[0]))
            print("A", case["case_id"], mode, r["A0_closed_vs_replay_all_equal"], r["A_all_support_equal"], r["E_differs"], r["elapsed_sec"])
    timing["A"] = round(time.time() - t_all, 1)
    t0 = time.time()
    for idx, case in enumerate(CASES.cases()):
        for mode in MODES:
            r = check_B(case, mode, work, idx)
            B.append(r)
            print("B", case["case_id"], mode, r["support_hits_total"], r["positive_control_full_record_hits"], r["support_equal_to_no_canary_run"])
    timing["B"] = round(time.time() - t0, 1)
    B2 = check_B2(work)
    t0 = time.time()
    C = [check_C(mode, work, pairs[("d1_agree", mode)]) for mode in MODES]
    timing["C"] = round(time.time() - t0, 1)
    t0 = time.time()
    D = check_D(work, run_sessions)
    timing["D"] = round(time.time() - t0, 1)
    verdict = {
        "A0": f"{sum(r['A0_closed_vs_replay_all_equal'] for r in A)}/{len(A)}",
        "A": f"{sum(r['A_all_support_equal'] and r['E_differs'] and r['private_inputs_differ'] for r in A)}/{len(A)}",
        "A_restored_equals_saved": f"{sum(all(r['restored_equals_saved']) for r in A)}/{len(A)}",
        "B": f"{sum(r['support_hits_total'] == 0 and r['positive_control_full_record_hits'] > 0 for r in B)}/{len(B)}",
        "B_support_equal_to_no_canary": f"{sum(r['support_equal_to_no_canary_run'] for r in B)}/{len(B)}",
        "B2": B2["result"][0].get("code") == "not_public_event" and B2["support_hits_total"] == 0,
        "C": f"{sum(c['B_wish_bands_after'] == [(3.0, 4.0), (3.0, 4.0)] and c['A_records_equal'] and c['I_input_B_in_1_differs'] and c['first_G_input_differs'] and c['public_token_support_hits']['memory_snapshot'] > 0 for c in C)}/{len(C)}",
        "D": {k: v["pass"] for k, v in D.items()}}
    res = {"checks_id": cid, "plan": str(PLAN_PATH.relative_to(ROOT)), "plan_sha256": sha(PLAN_PATH), "verdict": verdict,
           "A": A, "B": B, "B2": B2, "C": C, "D": D, "timing_sec": dict(timing, total=round(time.time() - t_all, 1)), "api_calls": 0}
    jdump(res, work / "results.json")
    write_checks_summary(work, res)
    print(json.dumps(verdict, ensure_ascii=False))
    print(work.relative_to(ROOT))


def write_checks_summary(work, res):
    v = res["verdict"]
    L = [f"# 確認 A〜D（{res['checks_id']}、計画 sha256 {res['plan_sha256'][:12]}、API 呼び出し 0）", "",
         "台本・規則・モックの経路での確認。実 LLM・実送信・利用者役の忠実度・合意形成支援の有効性を示すものではない。", "",
         "| 確認 | 結果 | 分母・内容 |", "|---|---|---|",
         f"| A0 閉ループ＝公開 act の再生 | {v['A0']} | 5例×2モード、支援側の比較対象（I・G 入力、出力、各イベント後の状態、公開履歴、案、保存、復元）が全一致 |",
         f"| A 私的情報の交換 | {v['A']} | 同上が全一致、かつ私的入力と E の評価に差がある |",
         f"| A 保存→読込→復元＝保存 | {v['A_restored_equals_saved']} | 各組の3対話すべて |",
         f"| B 識別値 | {v['B']} | 支援側の出現 0、P／E 側の完全記録には出現（正の対照） |",
         f"| B 識別値ありでも支援側が識別値なしと一致 | {v['B_support_equal_to_no_canary']} | 付加情報が公開の流れを変えない |",
         f"| B2 生の辞書 | {v['B2']} | not_public_event・内容を記録しない |",
         f"| C 公開発話の変更が伝わる | {v['C']} | B の帯 [3,4]、A の記録不変、I 入力と次の G 入力が変化、公開の識別値が支援側に出る |"]
    for k, ok in v["D"].items():
        L.append(f"| {k} | {'OK' if ok else 'NG'} | 計画の D 項目 |")
    L += ["", f"時間（秒）: {res['timing_sec']}"]
    (work / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ estimate: 役割別の入力長
class ProbeSession(PublicSession):
    """見積り用: 各提案の時点で、全履歴 LLM（G_full_history）の入力も作って長さだけ記録する（送信しない）。"""

    def _propose(self, d):
        fh = {"role": "G_full_history", "contract": CP.ROLES_VERSION, "proposal_id": f"P{self.round_no + 1:03d}", "round": self.round_no + 1,
              "scene_public": copy.deepcopy(self.scene_public), "public_history": self.public_history(), "proposals": self.public_proposals()}
        check_role_input("G_full_history", fh)
        self.probe = getattr(self, "probe", []) + [fh]
        return super()._propose(d)


def _size(obj):
    from plaza_backend.consensus_pub.roles import compact_role_input
    s = canon(compact_role_input(obj))
    b = len(s.encode("utf-8"))
    non_ascii = sum(1 for ch in s if ord(ch) > 127)
    return {"bytes": b, "chars": len(s), "tokens_bytes_div_2_5": round(b / 2.5), "tokens_conservative": round((len(s) - non_ascii) / 3 + non_ascii * 1.5)}


def cmd_estimate(args):
    from plaza_backend.consensus_pub import prompts as PR
    out_dir = OUT / "estimate"
    rows = []
    for case in CASES.cases():
        pe = out_dir / "tmp_pe" / case["case_id"]
        sp, imgs, pv = prepare_case(case, pe)
        sess, full = run_dialogue(case, "rules", make_personas(case, "rules"), pv, session_cls=ProbeSession)
        for io in sess.role_io:
            rows.append(dict(_size(io["input"]), case_id=case["case_id"], role=io["role"]))
        for fh in getattr(sess, "probe", []):
            rows.append(dict(_size(fh), case_id=case["case_id"], role="G_full_history"))
        for call in full["p_calls"]:
            view = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": call["person"], "private": pv[call["person"]],
                    "public": sess.public_view_for_persons()}
            rows.append(dict(_size(view), case_id=case["case_id"], role="P"))
    agg = {}
    for r in rows:
        a = agg.setdefault(r["role"], {"n": 0, "tokens_bytes_div_2_5": [], "tokens_conservative": []})
        a["n"] += 1
        a["tokens_bytes_div_2_5"].append(r["tokens_bytes_div_2_5"])
        a["tokens_conservative"].append(r["tokens_conservative"])
    for k, a in agg.items():
        for key in ("tokens_bytes_div_2_5", "tokens_conservative"):
            v = sorted(a[key])
            a[key] = {"mean": round(sum(v) / len(v)), "max": v[-1], "median": v[len(v) // 2]}
    prompts = {k: {"chars": len(v), "tokens_conservative": round(len(v) * 1.5)} for k, v in PR.PROMPTS.items()}
    import shutil
    shutil.rmtree(out_dir / "tmp_pe", ignore_errors=True)
    res = {"note": "役割入力（LLM 送信形 compact_role_input）の長さの実測。トークンは推定（bytes/2.5 は旧設定の換算、conservative は ASCII/3＋非 ASCII×1.5）。"
                   "実トークンは段階 A の実測で置き換える。P の入力は台本の利用者役の私的ビュー（理想配置・条件の説明）での値で、LLM 利用者役の"
                   "プロンプトに理想図の画像を含める場合は別に加算が必要",
           "per_role": agg, "system_prompts": prompts, "rows": rows, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    jdump(res, out_dir / "role_input_sizes.json")
    print(json.dumps({"per_role": agg, "system_prompts": prompts}, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------ figures: 情報境界の処理フロー図・代表例
JP_FONT_CANDIDATES = ["/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc"] + list(S2V1.CJK_FONT_CANDIDATES)


def _flow_example():
    """フロー図に載せる実例（d3_partial・規則モードの閉ループから取る。図の文言を手で作らない）。"""
    case = next(c for c in CASES.cases() if c["case_id"] == "d3_partial")
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        sp, imgs, pv = prepare_case(case, Path(td))
        sess, full = run_dialogue(case, "rules", make_personas(case, "rules"), pv)
    first = full["p_calls"][0]
    act0 = first["raw"]["acts"][0]
    io_i = next(io for io in sess.role_io if io["role"] == "I" and io["event_id"] == first["event_ids"][0])
    op0 = (io_i["output"].get("ops") or [{}])[0]
    p1 = sess.proposals[0]
    unmet = {k: [u["id"] for u in v.get("unmet_wishes", [])] for k, v in (p1.get("per_person") or {}).items()}
    r1 = sess.rounds[0]["reactions"] if sess.rounds else {}
    return {"speaker": first["person"], "text": act0.get("text"), "private_note": bool(first["raw"].get("private_note")),
            "dropped": first["audit"]["dropped_top_keys"], "op": op0.get("op"), "event_id": first["event_ids"][0],
            "proposal": p1["proposal_id"], "status": p1["status"], "unmet": unmet, "reactions": r1,
            "end": (sess.end or {}).get("end_status"), "rounds": sess.round_no, "sess": sess, "case": case, "imgs": imgs}


def draw_flow(path, ex):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    fpath = next((f for f in JP_FONT_CANDIDATES if Path(f).exists()), None)
    fp = FontProperties(fname=fpath) if fpath else None
    fig, ax = plt.subplots(figsize=(15, 9.4))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 9.6)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc, z=2):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12", fc=fc, ec="#444", lw=1.1, zorder=z))
        ax.text(x + 0.12, y + h - 0.12, title, va="top", ha="left", fontsize=11.5, fontproperties=fp, weight="bold", zorder=z + 1)
        ax.text(x + 0.12, y + h - 0.52, body, va="top", ha="left", fontsize=8.6, fontproperties=fp, linespacing=1.35, zorder=z + 1)

    def arrow(p, q, color="#333", rad=0.0):
        ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=14, color=color, lw=1.4,
                                     connectionstyle=f"arc3,rad={rad}", zorder=4))

    def label(x, y, t, color="#333", ha="left", size=8.4):
        ax.text(x, y, t, ha=ha, va="center", fontsize=size, fontproperties=fp, color=color, zorder=5)

    PRIV, PUBST, PUB, EVAL, BND = "#fde9d9", "#eef6e8", "#e3eefa", "#efe6f5", "#fff6c9"
    ax.add_patch(FancyBboxPatch((0.15, 4.75), 14.7, 4.75, boxstyle="square,pad=0", fc="#fffaf6", ec="none", zorder=0))
    ax.add_patch(FancyBboxPatch((0.15, 0.1), 14.7, 4.65, boxstyle="square,pad=0", fc="#f6f9fd", ec="none", zorder=0))
    ax.plot([0.15, 14.85], [4.75, 4.75], color="#c0392b", lw=2, ls="--", zorder=1)
    label(6.75, 4.93, "情報境界：越えるのは公開イベントだけ", color="#c0392b", size=9.5)
    label(0.3, 9.3, "利用者役・評価者側（私的情報あり）", color="#7a4b2a", size=10)
    label(7.9, 3.68, "支援側（公開情報と公開由来の状態だけ）", color="#2a4b7a", size=10)

    box(0.4, 6.0, 4.4, 2.6, "利用者役 P_A / P_B",
        "入力: 本人の理想図・私的条件（他人のものは渡さない）\n　　＋全員が見る公開の状態\n"
        "出力: {acts: [{text, selected, reaction}],\n　　　 private_note（評価者だけ）}\n"
        f"例 {ex['speaker']}: 「{ex['text']}」", PRIV)
    box(5.3, 6.0, 4.0, 2.6, "公開の状態（全員が見る）",
        "現在の案（共有 ID の配置）・案の状態\n全員の公開発話・選択・反応\n未充足の公開希望\n"
        "（私的情報・評価結果は含まない）", PUBST)
    box(9.8, 6.0, 4.8, 2.6, "評価者 E（評価専用）",
        "入力: 私的情報＋P の完全記録＋支援側の保存記録\n出力: 私的条件の充足、受容との一致、理想との差、\n"
        "　記録の忠実度（理想 JSON／理想図）\n結果は支援側へ戻さない\n（どの支援側関数からも呼ばれない）", EVAL)
    box(0.4, 4.0, 6.0, 1.55, "公開境界 publicize_p_output",
        "act の許可欄だけから公開イベントを作り直す（話者・ID は実行側）\n"
        "private_note・未知の欄・P 由来の system 操作は昇格しない\n"
        f"例: {ex['event_id']}（落とした欄: {', '.join(ex['dropped']) or 'なし'}。記録は評価者側だけ）", BND, z=3)

    box(0.4, 0.5, 3.3, 2.9, "解釈器 I",
        "入力: 公開発話・公開の場面・\n　話者本人の公開由来の記録\n出力: 検証済みの操作\n"
        "（推測しない・否定を補集合にしない・\n　量の無い相対訂正は unspecified）\n"
        f"例: {ex['op']}", PUB)
    box(4.1, 0.5, 3.4, 2.9, "人物別の記録",
        "希望・不可条件・許容条件・\n今回の操作目標（持続しない）\n"
        "言い直し／明示の変更／不明確／新規を区別\n再送は増幅しない・受容で希望は不変\n"
        "許容・重要度・譲歩は発話が無ければ不明", PUB)
    box(7.9, 0.5, 3.3, 2.9, "共有案の生成器 G",
        "入力: 公開仕様・人物別の記録・直前の案\n出力: 共有案＋探索状態\n"
        "矛盾の確定／不可能の証明／\n探索で見つからない／幾何違反／\n技術失敗 を区別", PUB)
    box(11.6, 0.5, 3.0, 2.9, "共有案・未充足",
        f"例: {ex['proposal']} = {ex['status']}\n未充足の公開希望:\n" +
        "\n".join(f"　{k}: {', '.join(v) or 'なし'}" for k, v in sorted(ex["unmet"].items())) +
        f"\n反応: {', '.join(f'{k}:{v}' for k, v in sorted(ex['reactions'].items()))}\n終了: {ex['end']}（{ex['rounds']}ラウンド）", PUB)

    arrow((2.6, 6.0), (2.6, 5.6))
    arrow((2.05, 4.0), (2.05, 3.42), color="#c0392b")
    label(2.2, 3.72, "公開イベント（発話・選択・反応）", color="#c0392b")
    arrow((3.7, 1.95), (4.1, 1.95))
    arrow((7.5, 1.95), (7.9, 1.95))
    arrow((11.2, 1.95), (11.6, 1.95))
    arrow((12.4, 3.42), (8.3, 5.98), color="#2a7a3a")
    label(10.55, 4.45, "案・未充足を公開", color="#2a7a3a")
    arrow((5.3, 7.3), (4.82, 7.3), color="#2a7a3a")
    arrow((14.1, 3.42), (14.1, 5.98), color="#6c3483")
    label(14.0, 4.3, "保存記録（読むだけ）", color="#6c3483", ha="right")
    label(14.0, 4.05, "評価結果は戻さない", color="#6c3483", ha="right")
    arrow((3.6, 8.62), (11.6, 8.62), color="#7a4b2a", rad=-0.12)
    label(7.6, 9.25, "P の完全記録（生出力・private_note・境界の監査）", color="#7a4b2a", ha="center")
    ax.text(0.4, 0.25, "同じ契約・同じ境界をモック／将来の実 LLM の両方が通る。保存・復元・ログ再読込でも公開イベントとして再検証する。"
            "例は開発例 d3_partial（台本の利用者役・規則の解釈器）の実行から自動で取った。", fontsize=8, fontproperties=fp, color="#555")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return fpath


def draw_case_panels(case, sess, imgs, cdir):
    """代表例: 本人の理想図（P／E 側）・公開初期配置・各案（支援側の公開物）。"""
    spec = sess.scene_public["spec"]
    anchors = [dict(a, draw_front=True, label=a["id"]) for a in case["public"]["anchors"]]
    cdir.mkdir(parents=True, exist_ok=True)
    out = []
    with S2V1.cjk_font():
        for p in case["public"]["persons"]:
            path = cdir / f"PE_only_ideal_{p}.png"
            RD.render_labeled(anchors + [dict(o, draw_front=True, label=o["id"]) for o in case["private"][p]["ideal"]], spec, path,
                              title=f"{p} の理想図（利用者役・評価者だけ）")
            out.append(path)
        path = cdir / "public_initial.png"
        RD.render_labeled(anchors + [dict(o, draw_front=True, label=sess.scene.names.get(o["id"], o["id"]))
                                     for o in case["public"]["initial"]], spec, path, title="公開の初期配置")
        out.append(path)
        for prop in sess.proposals:
            path = cdir / f"public_{prop['proposal_id']}.png"
            if prop.get("layout"):
                notes = "  ".join(f"{k}: 公開希望 {v['wishes_satisfied']}/{v['wishes_active']}" for k, v in sorted((prop.get("per_person") or {}).items()))
                RD.render_labeled(anchors + [dict(o, draw_front=True, label=sess.scene.names.get(o["id"], o["id"])) for o in prop["layout"]],
                                  spec, path, title=f"共有案 {prop['proposal_id']}（ラウンド{prop['round']}・{prop['status']}）", notes=notes)
            else:
                RD.render_labeled(anchors, spec, path, title=f"{prop['proposal_id']}: 案なし（{prop['status']}）")
            out.append(path)
    RD.side_by_side(out, cdir / "panel.png")
    RD.scale_down(cdir / "panel.png", cdir / "panel_small.png", 0.5)
    (cdir / "panel.png").unlink()
    return [str(p.relative_to(ROOT)) for p in out] + [str((cdir / "panel_small.png").relative_to(ROOT))]


def cmd_figures(args):
    fdir = OUT / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    ex = _flow_example()
    font = draw_flow(fdir / "boundary_flow.png", ex)
    made = {"boundary_flow": str((fdir / "boundary_flow.png").relative_to(ROOT)), "font": font}
    made["cases"] = {}
    for cid in ("d3_partial", "d4_hard_withdraw"):
        case = next(c for c in CASES.cases() if c["case_id"] == cid)
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            sp, imgs, pv = prepare_case(case, Path(td))
            sess, full = run_dialogue(case, "rules", make_personas(case, "rules"), pv)
        made["cases"][cid] = draw_case_panels(case, sess, imgs, fdir / cid)
    made["example_used_in_flow"] = {k: v for k, v in ex.items() if k not in ("sess", "case", "imgs")}
    jdump(dict(made, env=env_record(" ".join(sys.argv))), fdir / "figures_manifest.json")
    print(json.dumps({k: v for k, v in made.items() if k != "env"}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan")
    pp.add_argument("--force", action="store_true", help="overwrite the saved plan (record the reason as an addendum)")
    for name in ("run", "checks", "estimate", "figures"):
        sub.add_parser(name)
    args = ap.parse_args()
    if os.environ.get("PLAZA_API_DISABLED") != "1":
        raise SystemExit("set PLAZA_API_DISABLED=1 (this runner never calls a paid API)")
    {"plan": cmd_plan, "run": cmd_run, "checks": cmd_checks, "estimate": cmd_estimate, "figures": cmd_figures}[args.cmd](args)


if __name__ == "__main__":
    main()
