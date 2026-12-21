"""pw-dev-v16（無送信）: I′ 単独の実LLM抽出診断の送信前の準備。研究APIは使わない（PLAZA_API_DISABLED=1）。

  python analysis/spatial_step2_pw_v16.py init      … 進捗の初期化（作業単位・再開コマンド）
  python analysis/spatial_step2_pw_v16.py v1        … V16-1: 実入力・期待・採点仕様の整合（変種の確認・指示文の確認・v15 との同一性）
  python analysis/spatial_step2_pw_v16.py mock      … V16-3 の材料: 実応答の形で保存した模擬の応答（評価側。期待から作るので実LLM の応答ではない）
  python analysis/spatial_step2_pw_v16.py v2        … V16-2: L1 の誤りの種類・L2 の分解・対の属性・L3 の対照・L4 の 3 経路
  python analysis/spatial_step2_pw_v16.py v3        … V16-3: 保存した応答からの一括採点（対象の run を引数で明示）
  python analysis/spatial_step2_pw_v16.py u10       … V16-5: 走査の生の結果・既知の一致の確認・負例と正常例・書いた後の再走査
  python analysis/spatial_step2_pw_v16.py endcheck  … V16-7: 終了時の照合
  python analysis/spatial_step2_pw_v16.py progress  … 進捗の表示
送信の経路（V16-4・V16-6）は analysis/spatial_step2_pw_v16_send.py（旧版の分析スクリプトを読み込まない）。
"""
import argparse
import copy
import datetime
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v15 as K  # noqa: E402
import spatial_step2_pw_v15_c as C15  # noqa: E402
import spatial_step2_pw_v15_diag as DG15  # noqa: E402
import spatial_step2_pw_v16_diag as DG  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w15 import interpret15 as I15  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import records15 as RC15  # noqa: E402
from plaza_backend.consensus_w15 import score15 as SC15  # noqa: E402
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w16 import score16 as SC  # noqa: E402

V, KB = K.V, K.KB
ROOT = V.ROOT
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
OUT16, OUT15 = PW / "v16", PW / "v15"
PROT = OUT16 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
RUN_ID = "pw-v16-20261221a"
RUN16 = OUT16 / "runs" / RUN_ID
EVAL_DIR = RUN16 / "evaluator_only"
PROGRESS = RUN16 / "progress.json"
PREREG = PROT / "prereg_v16.sha256"
VOLATILE = V.VOLATILE + ("n_reused", "n_computed", "sec", "elapsed_sec")
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
IMPL = "python-backend/plaza_backend/consensus_w16/"
UNITS = [
    ("V16-0_start", "開始状態・依頼の写し・ハッシュ・事前登録", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v16/protocol/v16_protocol.py"),
    ("V16-1_spec_alignment", "実入力・期待・採点仕様の整合（変種・指示文・v15 との同一性）", ["V16-0_start"], f"{PY} analysis/spatial_step2_pw_v16.py v1"),
    ("V16-4_send_resume", "送信・精算・停止・再開（偽の送信口・模擬台帳）と承認の照合", ["V16-1_spec_alignment"], f"{PY} analysis/spatial_step2_pw_v16_send.py design; {PY} analysis/spatial_step2_pw_v16_send.py fake"),
    ("V16-3a_mock_saved", "実応答の形で保存した模擬の応答（評価側）", ["V16-1_spec_alignment", "V16-4_send_resume"], f"{PY} analysis/spatial_step2_pw_v16.py mock"),
    ("V16-2_levels", "L1 の誤りの種類・L2 の分解・対の属性・L3 の対照・L4 の 3 経路", ["V16-3a_mock_saved"], f"{PY} analysis/spatial_step2_pw_v16.py v2 --procs 4"),
    ("V16-3_batch_scoring", "保存した応答からの一括採点（対象の run を明示）", ["V16-2_levels"], f"{PY} analysis/spatial_step2_pw_v16.py v3"),
    ("V16-5_u10", "U10 の生の走査・既知の一致の確認・負例と正常例・書いた後の再走査", ["V16-4_send_resume"], f"{PY} analysis/spatial_step2_pw_v16.py u10"),
    ("V16-6_design_estimate", "条件の再固定・新しい設計での偽の送信・見積り・承認の条件", ["V16-5_u10"], f"{PY} analysis/spatial_step2_pw_v16_send.py estimate"),
    ("V16-7_docs", "結果書・正本・修論の更新", ["V16-6_design_estimate"], "（文書の編集）"),
    ("V16-7_verify", "終了時の照合・回帰・最終の manifest", ["V16-7_docs"], f"{PY} analysis/spatial_step2_pw_v16.py endcheck; {PY} analysis/spatial_step2_pw_v16.py manifest（最後に 1 回）"),
]
FILES = (__file__, DG.__file__)


# ==================================================================================== 共通
def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0]


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    return {"impl16": V._dir_sha(pk / "consensus_w16"), "impl15": V._dir_sha(pk / "consensus_w15"), "impl14": V._dir_sha(pk / "consensus_w14"),
            "deps": {d: V._dir_sha(pk / d) for d in ("consensus_w13", "consensus_w12", "consensus_w10", "consensus_w5", "consensus_pub")},
            "analysis": {Path(f).name: V.file_sha(f)[:16] for f in analysis_files}, "prereg": prereg_sha()[:16]}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def save_result(rel, obj):
    """確定した出力は上書きしない（内容が違えば *.rerunN.json）。"""
    p = RUN16 / rel
    canon = lambda x: json.dumps(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=str))), ensure_ascii=False, sort_keys=True)  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return str(p.relative_to(RUN16)), "new"
    if canon(V.load(p)) == canon(obj):
        return str(p.relative_to(RUN16)), "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN16)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN16)), "same_as_saved"
        n += 1


def write_once(p, obj):
    """条件の固定ファイルは一度だけ書く（内容が同じなら何もしない。違えば止まる）。"""
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    if p.exists():
        if p.read_text(encoding="utf-8") == body:
            return "same"
        raise SystemExit(f"{p} は既にあり内容が違う（条件の固定ファイルは上書きしない。版を分けること）")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return "new"


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def markers():
    """U10 の目印（v15 と同じ＋v16 の期待の識別子の接頭辞）。この関数の戻り値は共通の記録に書かない。"""
    return K.markers() + ["EXP16-"]


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・running・done・failed・held。findings・unverified・handoff は件数・状態・安全な識別子だけ（評価側の詳細は evaluator_only/）。"
                    "done でも版の鍵が今と違えば出力を再利用しない。resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN16.mkdir(parents=True, exist_ok=True)
    mk_ = markers()
    for k in ("findings", "unverified", "handoff"):
        if k in info and info[k]:
            safe, detail = U10.safe_findings(info[k], mk_)
            if detail:
                EVAL_DIR.mkdir(parents=True, exist_ok=True)
                with open(EVAL_DIR / "progress_detail.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": now(), "unit": unit, "field": k, "lines": detail}, ensure_ascii=False) + "\n")
            info[k] = safe
    with open(RUN16 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        u = d["units"].setdefault(unit, {"history": []})
        if status is not None:
            u["status"] = status
            u["history"].append({"at": now(), "status": status})
        u["updated_at"] = now()
        u.update(info)
        V.jdump(PROGRESS, d)
        fcntl.flock(lk, fcntl.LOCK_UN)


class Unit:
    def __init__(self, name, files=FILES, impl_files=(), implemented=None):
        self.name, self.files, self.impl_files, self.implemented = name, files, impl_files, implemented

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.findings, self.unverified, self.handoff, self.criteria = [], [], [], [], {}
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files),
                        resume={"position": "この単位の最初から", "command": cmd}, changed_files=sorted(self.impl_files), implemented=self.implemented,
                        conditions=f"protocol/prereg_v16.json units.{self.name.split('a_')[0] if self.name.startswith('V16-3a') else self.name}", error=None)
        return self

    def save(self, rel, obj):
        rel2, how = save_result(rel, obj)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN16 / rel2

    def save_eval(self, rel, obj):
        return self.save(f"evaluator_only/{rel}", obj)

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        ok = all(self.criteria.values()) if self.criteria else None
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, error=None,
                            criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
                            all_criteria_met=ok, findings=self.findings, unverified=self.unverified, handoff=self.handoff, version_key=version_key(self.files),
                            resume={"position": "完了。作り直す時はこの単位のコマンドを実行する（確定した出力は上書きせず、内容が変われば *.rerunN.json）", "command": cmd})
        else:
            progress_update(self.name, "failed", running=None, outputs=self.outputs, elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:800],
                            resume={"position": "失敗した単位の最初から", "command": cmd})
        return False


def head(unit, kind, files=FILES, **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


POSTHOC = PROT / "posthoc_additions_v16.json"


def posthoc_add(entry):
    """事後に足した確認・修正の記録（事前の判定と分ける）。同じ ID は二度書かない。"""
    d = V.load(POSTHOC) if POSTHOC.exists() else {"version": "posthoc-pw-v16", "rule": "事前登録（prereg_v16.json）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []}
    if any(x["id"] == entry["id"] for x in d["items"]):
        return "exists"
    d["items"].append(dict(entry, recorded_at=now()))
    V.jdump(POSTHOC, d)
    return "added"


def show(crit):
    for k, v in crit.items():
        print("OK " if v else "NG ", k)


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/prereg_v16.json units.{name}")
        u.setdefault("updated_at", now())
    st = d["units"]["V16-0_start"]
    if st.get("status") != "done":
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    st.update(outputs=["protocol/request_pw_v16_2026-12-21.md", "protocol/start_state_pw_v16.json", "protocol/uncommitted_at_start.patch", "protocol/prereg_v16.json", "protocol/prereg_v16.sha256",
                       "protocol/start_state_pw_v16.superseded_first_write.json（最初の書き込み。v14・v15 を未コミットとした誤りと v14 の manifest の相対パスの未解決があったので残して作り直した）"],
              changed_files=["doc/research/spatial_consensus/step2_v2/pref_weights/v16/protocol/v16_protocol.py"])
    d["order"] = [u[0] for u in UNITS]
    RUN16.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


def write_resume():
    lines = ["# pw-v16-20261221a 再開の手順（無送信。研究APIは 0 回）", "", "進捗: progress.json（作業単位ごとの状態・出力・再開コマンド）。確定した出力は上書きせず、内容が変われば *.rerunN.json。", "",
             "| 作業単位 | 内容 | 依存 | 再開コマンド |", "|---|---|---|---|"]
    for name, title, deps, cmd in UNITS:
        lines.append(f"| {name} | {title} | {'・'.join(deps) or '—'} | `{cmd}` |")
    lines += ["", "評価側の詳細（期待・模擬の応答・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。",
              "実送信は承認がないため行わない（REAL_ENABLED16=False）。送信の経路は偽の送信口と専用の模擬台帳（send_fake/<場面>/fake_ledger.jsonl）でだけ確認する。",
              "条件の固定ファイル（protocol/diag16_*.json・send/design16.json）は一度だけ書く。作り直す時は版を分ける。"]
    (RUN16 / "RESUME.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):10s} {name:26s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


# ==================================================================================== V16-1
def public_inputs():
    """v15 と同じ作り方で公開の入力を作る（発話・話者・基準案・案のラベル・公開履歴・公開の物体・語彙）。"""
    spec, cx = KB.ctx()
    states = C15.base_states(spec)
    sc = G13.Scene13(spec)
    voc = IP15.vocab15(sc, cx["X"].geo)
    objs = {pid: IP15.objects15(st, cx["X"].geo, spec) for pid, st in states.items()}
    items_pub, payload_sha = [], {}
    for x in DG.ITEMS:
        labels = ["P000"] if x["base"] == "P000" else ["P000", "P001"] if x["base"] == "P001" else ["P000", "P001", "P002"]
        ctx = [{"person": c["speaker"], "text": c["text"], "base_proposal_id": c["about"]} for c in DG.CTX[x["ctx"]]]
        c15, _ = IP15.context15(ctx)
        pay = IP16.build_user_payload16(x["text"], x["speaker"], x["base"], voc, labels, c15, objs[x["base"]])
        IP16.check_payload16(pay)
        items_pub.append({"id": x["id"], "utterance": x["text"], "speaker": x["speaker"], "base_proposal": x["base"], "proposal_labels": labels, "context": c15, "object_labels": objs[x["base"]]})
        payload_sha[x["id"]] = DG.sha(pay)
    return items_pub, payload_sha, voc


def _E(did, **kw):
    """正解の根拠の 1 件目を写して欄を変えた変種（kw の値が DEL なら欄を消す）。"""
    g = copy.deepcopy(next(x for x in DG.ITEMS if x["id"] == did)["gold"])
    it = g[0]
    for k, v in kw.items():
        if v == "<DEL>":
            it.pop(k, None)
        else:
            it[k] = v
    return [it]


def _blank(typ, span, **kw):
    it = copy.deepcopy(IP16.IP15.I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=typ, span=span, **kw)
    return it


NONE_SC = {"type": "none", "labels": [], "logic": None, "text": None}


def variants16():
    """各修正の正解・許容される別表現・誤り・判定不能（欄の欠け・型の不正）の変種。期待の判定（pass／fail）と、誤りの時の主な誤りの種類を事前に書く。"""
    V_ = []

    def add(did, kind, label, ev, expect, etype=None):
        V_.append({"id": did, "kind": kind, "label": label, "evidence": ev, "expect": expect, "etype": etype})
    # D15-28
    add("D15-28", "correct", "gold", _E("D15-28"), "pass")
    add("D15-28", "alternative", "object_id_text に空白", _E("D15-28", object_id_text="ベンチ 1"), "pass")
    add("D15-28", "alternative", "object_id_text が全角の数字", _E("D15-28", object_id_text="ベンチ１"), "pass")
    add("D15-28", "alternative", "item が null", _E("D15-28", item=None), "pass")
    add("D15-28", "wrong", "別のベンチ（ベンチ2）", _E("D15-28", object_id_text="ベンチ2"), "fail", "target")
    add("D15-28", "wrong", "向きが +", _E("D15-28", direction="+"), "fail", "direction")
    add("D15-28", "wrong", "持続の希望にした", _E("D15-28", type="wish", persistence="persistent"), "fail", "type")
    add("D15-28", "undecidable", "object_id_text が null", _E("D15-28", object_id_text=None), "fail", "target")
    add("D15-28", "undecidable", "object_id_text が数値", _E("D15-28", object_id_text=1), "fail", "field_type_invalid")
    # D15-43
    sp43 = "東側にも西側にもベンチを1台ずつ置いてほしい"
    split = [dict(_E("D15-43", scope={"type": "label", "labels": [lab], "logic": None, "text": None}, quantity={"value": 1, "unit": "台", "mode": "delta"}, span=sp43)[0]) for lab in ("東", "西")]
    add("D15-43", "correct", "gold", _E("D15-43"), "pass")
    add("D15-43", "alternative", "場所ごとに 2 件（東 1・西 1、delta）", split, "pass")
    add("D15-43", "alternative", "持続の希望（wish）", _E("D15-43", type="wish", persistence="persistent"), "pass")
    add("D15-43", "wrong", "item seats・単位 台", _E("D15-43", item="seats"), "fail", "target")
    add("D15-43", "wrong", "item seats・単位 席", _E("D15-43", item="seats", quantity={"value": 1, "unit": "席", "mode": "per_scope_each"}), "fail", "target")
    add("D15-43", "wrong", "合計 2 台（場所の配分なし）", _E("D15-43", quantity={"value": 2, "unit": "台", "mode": "total"}), "fail", "quantity")
    add("D15-43", "wrong", "mode delta（1 か所あたりでない）", _E("D15-43", quantity={"value": 1, "unit": "台", "mode": "delta"}), "fail", "quantity")
    add("D15-43", "wrong", "logic either", _E("D15-43", scope={"type": "multi", "labels": ["東", "西"], "logic": "either", "text": None}), "fail", "scope")
    add("D15-43", "wrong", "東だけ", _E("D15-43", scope={"type": "label", "labels": ["東"], "logic": None, "text": None}), "fail", "scope")
    add("D15-43", "undecidable", "quantity が文字列", _E("D15-43", quantity="1台ずつ"), "fail", "field_type_invalid")
    add("D15-43", "undecidable", "scope が文字列", _E("D15-43", scope="東と西"), "fail", "field_type_invalid")
    # D15-45
    rel_sc = {"type": "relation", "labels": [], "logic": None, "text": "木の近く"}
    add("D15-45", "correct", "gold（seats_near_any_tree）", _E("D15-45"), "pass")
    add("D15-45", "alternative", "rest_seats", _E("D15-45", item="rest_seats"), "pass")
    add("D15-45", "alternative", "seats と範囲 relation（木の近く）", _E("D15-45", item="seats", scope=rel_sc), "pass")
    add("D15-45", "alternative", "op_request（今回の操作）", _E("D15-45", type="op_request", persistence="this_turn"), "pass")
    add("D15-45", "wrong", "seats（関係なし）", _E("D15-45", item="seats"), "fail", "target")
    add("D15-45", "wrong", "bench_count（関係なし・数量なし）", _E("D15-45", item="bench_count"), "fail", "target")
    add("D15-45", "wrong", "既存木だけの近くの席", _E("D15-45", item="seats_near_existing"), "fail", "target")
    add("D15-45", "wrong", "新しい木の希望", _E("D15-45", item="planted_trees"), "fail", "target")
    add("D15-45", "wrong", "数量を作った", _E("D15-45", quantity={"value": 1, "unit": "席", "mode": "delta"}), "fail", "quantity")
    add("D15-45", "undecidable", "scope が文字列", _E("D15-45", item="seats", scope="木の近く"), "fail", "field_type_invalid")
    add("D15-45", "undecidable", "item が一覧", _E("D15-45", item=["seats", "rest_seats"]), "fail", "field_type_invalid")
    # D15-46
    add("D15-46", "correct", "gold（current）", _E("D15-46"), "pass")
    add("D15-46", "alternative", "named と P002", _E("D15-46", proposal_ref={"reference": "named", "label": "P002"}), "pass")
    add("D15-46", "wrong", "前の案（previous）の受容", _E("D15-46", proposal_ref={"reference": "previous", "label": None}), "fail", "reaction_target")
    add("D15-46", "wrong", "P001 の受容", _E("D15-46", proposal_ref={"reference": "named", "label": "P001"}), "fail", "reaction_target")
    add("D15-46", "wrong", "修正の依頼にした", _E("D15-46", type="revise_request"), "fail", "type")
    add("D15-46", "undecidable", "proposal_ref が null", _E("D15-46", proposal_ref=None), "fail", "reaction_target")
    add("D15-46", "undecidable", "proposal_ref が文字列", _E("D15-46", proposal_ref="current"), "fail", "field_type_invalid")
    # D15-47
    sp47 = "前の案の方がよかった"
    rev_cur = _blank("revise_request", sp47, persistence="this_proposal", proposal_ref={"reference": "current", "label": None})
    acc_prev = _blank("acceptance", sp47, persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})
    add("D15-47", "correct", "gold（前の案への範囲を決めない復元）", _E("D15-47"), "pass")
    add("D15-47", "alternative", "今の案への修正の依頼", [rev_cur], "pass")
    add("D15-47", "alternative", "前の案の受容", [acc_prev], "pass")
    add("D15-47", "alternative", "復元の参照を named P001", _E("D15-47", restore={"aspect": "unspecified", "reference": "named", "reference_proposal": "P001"}), "pass")
    add("D15-47", "alternative", "修正の依頼（今の案）＋前の案の受容", [rev_cur, acc_prev], "pass")
    add("D15-47", "wrong", "今の案の受容", [dict(acc_prev, proposal_ref={"reference": "current", "label": None})], "fail", "reaction_target")
    add("D15-47", "wrong", "P000 への復元", _E("D15-47", restore={"aspect": "unspecified", "reference": "named", "reference_proposal": "P000"}), "fail", "reaction_target")
    add("D15-47", "wrong", "芝生の広さの復元（述べていない項目）", _E("D15-47", item="lawn_area", restore={"aspect": "level", "reference": "previous", "reference_proposal": None}), "fail", "target")
    add("D15-47", "wrong", "初期の状態への復元", _E("D15-47", restore={"aspect": "unspecified", "reference": "initial", "reference_proposal": None}), "fail", "reaction_target")
    add("D15-47", "wrong", "芝生を増やす希望を作った", [_blank("wish", sp47, item="lawn_area", direction="+", persistence="persistent")], "fail", "extra")
    add("D15-47", "undecidable", "restore が null", _E("D15-47", restore=None), "fail", "reaction_target")
    add("D15-47", "undecidable", "修正の依頼で proposal_ref が null", [dict(rev_cur, proposal_ref=None)], "fail", "reaction_target")
    # D15-48
    add("D15-48", "correct", "gold（named P001）", _E("D15-48"), "pass")
    add("D15-48", "alternative", "aspect unspecified", _E("D15-48", restore={"aspect": "unspecified", "reference": "named", "reference_proposal": "P001"}), "pass")
    add("D15-48", "alternative", "previous（今の案が P002 なので同じ P001）", _E("D15-48", restore={"aspect": "level", "reference": "previous", "reference_proposal": None}), "pass")
    add("D15-48", "wrong", "P000 を名指し", _E("D15-48", restore={"aspect": "level", "reference": "named", "reference_proposal": "P000"}), "fail", "reaction_target")
    add("D15-48", "wrong", "P002 を名指し", _E("D15-48", restore={"aspect": "level", "reference": "named", "reference_proposal": "P002"}), "fail", "reaction_target")
    add("D15-48", "wrong", "項目が催しの広さ", _E("D15-48", item="event_area"), "fail", "target")
    add("D15-48", "wrong", "初期の状態", _E("D15-48", restore={"aspect": "level", "reference": "initial", "reference_proposal": None}), "fail", "reaction_target")
    add("D15-48", "undecidable", "restore が文字列", _E("D15-48", restore="P001"), "fail", "field_type_invalid")
    add("D15-48", "undecidable", "named で reference_proposal がない", _E("D15-48", restore={"aspect": "level", "reference": "named"}), "fail", "reaction_target")
    # D15-49
    sp49a = "この案の木の配置は気に入っています"
    keep_tree = _blank("wish", sp49a, item="planted_trees", direction="maintain", persistence="persistent")
    acc_cur = _blank("acceptance", sp49a, persistence="this_proposal", proposal_ref={"reference": "current", "label": None})
    add("D15-49", "correct", "gold（席の不足）", _E("D15-49"), "pass")
    add("D15-49", "alternative", "席の不足＋木を保つ希望", _E("D15-49") + [keep_tree], "pass")
    add("D15-49", "alternative", "今回の操作（op_request）", _E("D15-49", type="op_request", persistence="this_turn"), "pass")
    add("D15-49", "alternative", "今の案への修正の依頼（席）", _E("D15-49", type="revise_request", persistence="this_proposal", proposal_ref={"reference": "current", "label": None}), "pass")
    add("D15-49", "alternative", "席の希望＋今の案への修正の依頼（項目なし）", _E("D15-49") + [_blank("revise_request", "席が足りません", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})], "pass")
    add("D15-49", "wrong", "席の不足＋案全体の受容", _E("D15-49") + [acc_cur], "fail", "reaction_target")
    add("D15-49", "wrong", "席の不足＋条件付きの受容", _E("D15-49") + [dict(acc_cur, type="conditional_acceptance", condition_text="席が足りません")], "fail", "reaction_target")
    add("D15-49", "wrong", "席を減らす", _E("D15-49", direction="-"), "fail", "direction")
    add("D15-49", "wrong", "案全体の受容だけ", [acc_cur], "fail", "missing")
    add("D15-49", "undecidable", "direction が語（増やす）", _E("D15-49", direction="増やす"), "fail", "field_type_invalid")
    add("D15-49", "undecidable", "item が null", _E("D15-49", item=None), "fail", "target")
    # D15-35
    add("D15-35", "correct", "gold", _E("D15-35"), "pass")
    add("D15-35", "alternative", "persistence unknown", _E("D15-35", persistence="unknown"), "pass")
    add("D15-35", "wrong", "change_marker false", _E("D15-35", change_marker=False), "fail", "change_marker")
    add("D15-35", "wrong", "比較が逆", _E("D15-35", comparison={"preferred": "lawn_area", "over": "planted_trees", "form": "explicit"}), "fail", "target")
    add("D15-35", "wrong", "今回だけの優先にした", _E("D15-35", type="situational_priority", persistence="this_turn"), "fail", "type")
    add("D15-35", "undecidable", "change_marker が文字列", _E("D15-35", change_marker="true"), "fail", "field_type_invalid")
    add("D15-35", "undecidable", "comparison が文字列", _E("D15-35", comparison="planted_trees>lawn_area"), "fail", "field_type_invalid")
    # D15-14・D15-16（反応の対象）
    sp14 = "この案は中央が狭くて"
    add("D15-14", "correct", "gold（催しの広さの希望）", _E("D15-14"), "pass")
    add("D15-14", "alternative", "今の案への修正の依頼（named P002）", [_blank("revise_request", sp14, persistence="this_proposal", proposal_ref={"reference": "named", "label": "P002"})], "pass")
    add("D15-14", "wrong", "前の案への修正の依頼", [_blank("revise_request", sp14, persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})], "fail", "reaction_target")
    add("D15-14", "undecidable", "修正の依頼で proposal_ref が null", [_blank("revise_request", sp14, persistence="this_proposal", proposal_ref=None)], "fail", "reaction_target")
    add("D15-16", "correct", "gold", _E("D15-16"), "pass")
    add("D15-16", "alternative", "今の案への修正の依頼（屋根の下の席）", _E("D15-16", type="revise_request", persistence="this_proposal", proposal_ref={"reference": "current", "label": None}), "pass")
    add("D15-16", "wrong", "前の案への修正の依頼", _E("D15-16", type="revise_request", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None}), "fail", "reaction_target")
    add("D15-16", "undecidable", "item が一覧", _E("D15-16", item=["covered_seats"]), "fail", "field_type_invalid")
    return V_


def l2_variants16():
    """L2 の共通の forbid・require の変種（イベントを直接与える。D15-21 等）。"""
    def ev(kind, item=None, direction=None, **kw):
        e = {"kind": kind, "target": {"item": item, "scope": kw.pop("scope", None)}, "direction": direction}
        e.update(kw)
        return e
    out = [
        {"id": "D15-21", "label": "増やす操作だけ", "events": [ev("op_goal", "bench_count", "+", quantity={"value": 2})], "expect": "pass"},
        {"id": "D15-21", "label": "増やす希望だけ（別の選択肢）", "events": [ev("wish", "bench_count", "+")], "expect": "pass"},
        {"id": "D15-21", "label": "増やす操作と減らす操作の両方（共通の forbid）", "events": [ev("op_goal", "bench_count", "+"), ev("op_goal", "bench_count", "-")], "expect": "fail"},
        {"id": "D15-21", "label": "増やす希望と減らす操作の両方（共通の forbid）", "events": [ev("wish", "bench_count", "+"), ev("op_goal", "bench_count", "-")], "expect": "fail"},
        {"id": "D15-43", "label": "1 か所あたり（東 1・西 1）", "events": [ev("op_goal", "bench_count", "+", quantity={"value": 1, "per_scope": {"東": 1, "西": 1}})], "expect": "pass"},
        {"id": "D15-43", "label": "場所ごとの 2 つの操作", "events": [ev("op_goal", "bench_count", "+", scope={"label": "東"}, quantity={"value": 1}), ev("op_goal", "bench_count", "+", scope={"label": "西"}, quantity={"value": 1})], "expect": "pass"},
        {"id": "D15-43", "label": "1 台だけ（配分なし）", "events": [ev("op_goal", "bench_count", "+", quantity={"value": 1})], "expect": "fail"},
        {"id": "D15-43", "label": "1 か所あたり＋減らす操作（共通の forbid）", "events": [ev("op_goal", "bench_count", "+", quantity={"value": 1, "per_scope": {"東": 1, "西": 1}}), ev("op_goal", "seats", "-")], "expect": "fail"},
        {"id": "D15-28", "label": "ベンチ1 の撤去", "events": [ev("op_goal", "bench_count", "-", **{"target": {"item": "bench_count", "object_id_text": "ベンチ1"}})], "expect": "pass"},
        {"id": "D15-28", "label": "ベンチ2 の撤去", "events": [ev("op_goal", "bench_count", "-", **{"target": {"item": "bench_count", "object_id_text": "ベンチ2"}})], "expect": "fail"},
        {"id": "D15-45", "label": "木の近くの席の希望", "events": [ev("wish", "seats_near_any_tree", "+")], "expect": "pass"},
        {"id": "D15-45", "label": "席の希望（関係なし）", "events": [ev("wish", "seats", "+")], "expect": "fail"},
        {"id": "D15-46", "label": "イベントなし", "events": [], "expect": "fail"},
        {"id": "D15-49", "label": "席の希望＋受容", "events": [ev("wish", "seats", "+"), ev("acceptance")], "expect": "fail"},
    ]
    return out


def cmd_v1(a):
    with Unit("V16-1_spec_alignment", files=FILES, impl_files=(IMPL + "iprime16.py", IMPL + "score16.py", "python-backend/analysis/spatial_step2_pw_v16_diag.py", "python-backend/analysis/spatial_step2_pw_v16.py"),
              implemented="iprime16（指示文の欄の型と意味・案の一部の評価と全体の受容）・score16（L1 の欄の制約と誤りの種類・L2 の共通の require／forbid）・diag16（v15 の写しと 16 件の変更）") as u:
        t0 = time.time()
        crit, out = {}, {}
        # --- 1 公開の入力: v15 と全件同じ（変えるのは指示文と採点・期待だけ）
        items_pub, payload_sha, voc = public_inputs()
        old = V.load(OUT15 / "protocol/diag15_inputs.json")
        same_items = [x for x in items_pub if x == next((y for y in old["items"] if y["id"] == x["id"]), None)]
        crit["公開の入力（発話・話者・基準案・案のラベル・公開履歴・物体の呼び名）が v15 と 60 件全て同じ"] = len(same_items) == 60 == len(old["items"])
        crit["送信本文の入力（payload）のハッシュが v15 と 60 件全て同じ（物体の ID・語彙も同じ）"] = payload_sha == old["payload_sha256"] and voc == old["vocab"]
        pub = {"version": DG.DIAG16_VERSION, "iprime_version": IP16.IPRIME16_VERSION, "n": len(items_pub), "items": items_pub, "vocab": voc, "payload_sha256": payload_sha,
               "same_as_v15_inputs": {"items": len(same_items) == 60, "payload_sha256": payload_sha == old["payload_sha256"], "v15_file_sha256": V.file_sha(OUT15 / "protocol/diag15_inputs.json")},
               "note": "公開の入力だけ（v15 と同じ）。v16 で変えたのは指示文（iprime16）と、評価側の期待・採点（evaluator_only）"}
        mk_ = markers()
        crit["公開の入力に U10 の目印・期待・系統・対の欄がない"] = not U10.scan_text(json.dumps(pub, ensure_ascii=False), mk_) and \
            not any(k in json.dumps(pub, ensure_ascii=False) for k in ("readings", "gold", "\"family\"", "should_change", "should_keep", "expect_id", "must_change"))
        # --- 2 指示文の確認
        sp16, sp15 = IP16.SYSTEM_PROMPT16, IP15.SYSTEM_PROMPT15
        added = "".join(new.replace(old_, "") if old_ in new else new for old_, new, _ in IP16.PROMPT16_EDITS)
        norm = C15._norm
        def subs(text, n=6):
            t = norm(text)
            return {t[i:i + n] for i in range(len(t) - n + 1)}
        utt_sub = {x["id"]: subs(x["text"]) for x in DG.ITEMS}
        ov_added = {i: sorted(s & subs(added)) for i, s in utt_sub.items() if s & subs(added)}
        ov16 = {i: sorted(s & subs(sp16)) for i, s in utt_sub.items() if s & subs(sp16)}
        ov15 = {i: sorted(s & subs(sp15)) for i, s in utt_sub.items() if s & subs(sp15)}
        out["instruction"] = {"system_prompt15_sha256": DG.sha(sp15.encode()), "system_prompt16_sha256": DG.sha(sp16.encode()), "chars15": len(sp15), "chars16": len(sp16), "diff": IP16.prompt_diff16(),
                              "utterance_6gram_overlap": {"added_text": ov_added, "whole_v16": ov16, "whole_v15": ov15, "new_in_v16": {i: v for i, v in ov16.items() if v != ov15.get(i)}}}
        crit["v16 で足した指示文に、60 発話の原文の 6 文字以上の部分一致がない（個別の発話の文を入れていない）"] = not ov_added
        crit["v16 の指示文全体の発話との部分一致は v15 の指示文から引き継いだものだけ（新しい一致なし）"] = not out["instruction"]["utterance_6gram_overlap"]["new_in_v16"]
        crit["指示文に U10 の目印・期待の識別子・評価側の語がない"] = not U10.scan_text(sp16, mk_) and not IP15.FORBIDDEN_PAYLOAD.search(added) and "D15-" not in sp16
        must_defined = {"change_marker": "change_marker: 真偽値", "quantity.value": "\"value\": 正の整数", "quantity.unit": "\"unit\": その item", "quantity.mode": "\"mode\": \"delta\"",
                        "scope.labels": "\"labels\": place_labels", "scope.logic": "\"logic\": \"each\"", "proposal_ref": "proposal_ref（反応が向けられた案）", "restore.reference_proposal": "\"reference_proposal\": named",
                        "part_vs_whole": "案の一部（特定の物・場所・項目）だけをよいと述べた表明は案全体の受容にしない"}
        out["instruction"]["defined_in_sent_text"] = {k: (s in sp16, s in sp15) for k, s in must_defined.items()}
        crit["実際に送る指示文の本文で change_marker・quantity（value・unit・mode）・scope（labels・logic）・proposal_ref・restore.reference_proposal・案の一部の評価と全体の受容の区別を定める（v15 の本文にはない）"] = \
            all(v[0] for v in out["instruction"]["defined_in_sent_text"].values()) and not all(v[1] for v in out["instruction"]["defined_in_sent_text"].values())
        # --- 3 期待・計画の固定（v15 の構成と同じ）
        from collections import Counter
        exp = {"version": DG.DIAG16_VERSION, "author": "Claude（AI）", "checker": "Claude による自己点検（同じ AI。人手の確認ではない）", "independent_human_annotation": "なし",
               "basis": "原発話・公開の文脈・事前の仕様（iprime16 の指示文・出力の形・interpret15 の規則）から書いた。v15 の期待を写し、CHANGES16 の 16 件だけ直した。抽出器・変換器の出力からは作っていない",
               "references": ["CheckList（Ribeiro et al., ACL 2020, §2.2）: MFT・INV・DIR", "期待の注釈の設計（output/research/spatial_implicit_preference_review_2026-12-15.md §6.1〜6.3）"],
               "items": [{k: x[k] for k in ("id", "expect_id", "family", "family12", "source", "text", "base", "ctx", "gold", "readings", "l2", "l3", "l4", "note")} for x in DG.ITEMS],
               "pairs": DG.PAIRS, "l3_controls": DG.L3C16, "changes": DG.CHANGE_LOG16, "not_edited_but_checked": DG.CHANGES16_NO_EDIT, "family_note": DG.FAMILY_NOTE}
        st_pub = write_once(PROT / "diag16_inputs.json", pub)
        st_exp = write_once(EVAL_PROT / "diag16_expected.json", exp)
        h_pub, h_exp = V.file_sha(PROT / "diag16_inputs.json"), V.file_sha(EVAL_PROT / "diag16_expected.json")
        plan15 = V.load(OUT15 / "protocol/diag15_plan.json")
        plan = {"version": DG.DIAG16_VERSION, "fixed_before_send": True, "n_items": len(DG.ITEMS), "ids": [x["id"] for x in DG.ITEMS], "order_seed": DG.SEED, "order": DG.order(),
                "by_family_subtype": dict(Counter(x["family"] for x in DG.ITEMS)), "by_family12": dict(Counter(x["family12"] for x in DG.ITEMS)), "family_note": DG.FAMILY_NOTE,
                "by_source": dict(Counter(x["source"] for x in DG.ITEMS)), "n_pairs": len(DG.PAIRS), "pairs_by_relation": dict(Counter(p["relation"] for p in DG.PAIRS)),
                "n_l3": sum(1 for x in DG.ITEMS if x["l3"]), "n_l4": sum(1 for x in DG.ITEMS if x["l4"]), "l4_ids": [x["id"] for x in DG.ITEMS if x["l4"]], "n_l3_controls": len(DG.L3C16),
                "scoring": DG.SCORING16, "versions": {"iprime": IP16.IPRIME16_VERSION, "system_prompt16_sha256": DG.sha(sp16.encode()), "output_schema15_sha256": DG.sha(IP15.OUTPUT_SCHEMA15),
                                                     "interpret": I15.INTERPRET15_VERSION, "records": RC15.RECORDS15_VERSION, "score": SC.SCORE16_VERSION, "diag": DG.DIAG16_VERSION},
                "files": {"diag16_inputs.json": h_pub, "evaluator_only/diag16_expected.json": h_exp},
                "same_as_v15": {"order": DG.order() == plan15["order"], "ids": [x["id"] for x in DG.ITEMS] == plan15["ids"], "seed": DG.SEED == plan15["order_seed"]},
                "reserved_not_used": "本比較用の場面（1×3・1×5 の班の資料・ペルソナ・理想図）の発話・条件は使っていない",
                "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検", "independent_human_annotation": "なし"}}
        st_plan = write_once(PROT / "diag16_plan.json", plan)
        (PROT / "diag16.sha256").write_text("".join(f"{V.file_sha(PROT / n)}  {n}\n" for n in ("diag16_inputs.json", "diag16_plan.json", "evaluator_only/diag16_expected.json")), encoding="utf-8")
        out["files"] = {"inputs": st_pub, "expected": st_exp, "plan": st_plan}
        out["composition"] = {k: plan[k] for k in ("n_items", "by_family12", "by_family_subtype", "by_source", "n_pairs", "pairs_by_relation", "n_l3", "n_l4", "n_l3_controls")}
        crit["60 発話・12 系統（F1 の下位型 2 つ）・14 対・順番・新規 46／既存 14 が v15 と同じ"] = plan["n_items"] == 60 and len(plan["by_family12"]) == 12 and plan["n_pairs"] == 14 \
            and all(plan["same_as_v15"].values()) and plan["by_source"] == {DG.NEW: 46, DG.DEV: 14}
        # --- 4 採点器の確認: 正解・別表現・誤り・判定不能の変種（v15 の採点の判定も並べる）
        by15 = {x["id"]: x for x in DG15.ITEMS}
        by16 = {x["id"]: x for x in DG.ITEMS}
        vrows = []
        for v in variants16():
            r16 = SC.diagnose_l1(v["evidence"], by16[v["id"]]["readings"])
            try:
                r15 = SC15.score_l1(v["evidence"], by15[v["id"]]["readings"])["ok"]
            except Exception as e:  # noqa: BLE001  v15 の採点は型の不正で例外になる場合がある（その事実を記録する）
                r15 = f"exception:{type(e).__name__}"
            vrows.append({"id": v["id"], "kind": v["kind"], "label": v["label"], "expect": v["expect"], "v16_ok": r16["ok"], "v16_error_types": r16["error_types"], "expect_etype": v["etype"],
                          "v16_as_expected": (r16["ok"] == (v["expect"] == "pass")), "etype_as_expected": (v["etype"] is None or v["etype"] in r16["error_types"]), "v15_ok": r15})
        out["variants_l1"] = {"rows": vrows, "n": len(vrows), "by_kind": {k: {"n": sum(1 for r in vrows if r["kind"] == k), "v16_as_expected": sum(1 for r in vrows if r["kind"] == k and r["v16_as_expected"]),
                                                                          "v15_passed": sum(1 for r in vrows if r["kind"] == k and r["v15_ok"] is True)} for k in ("correct", "alternative", "wrong", "undecidable")}}
        crit["変種: v16 の採点で正解・許容される別表現は全て合格、誤り・判定不能は全て不合格"] = all(r["v16_as_expected"] for r in vrows)
        crit["変種: 誤り・判定不能の主な誤りの種類を事前の見込みどおりに返す"] = all(r["etype_as_expected"] for r in vrows if r["expect"] == "fail")
        crit["変種: v15 の採点は誤り・判定不能の一部を合格にしていた（直す前の状態の再現）"] = any(r["v15_ok"] is True for r in vrows if r["kind"] in ("wrong", "undecidable"))
        l2rows = []
        for v in l2_variants16():
            exp2 = by16[v["id"]]["l2"]
            r16 = SC.score_l2(v["events"], exp2)["ok"]
            r15 = SC15.score_l2(v["events"], by15[v["id"]]["l2"])["ok"]
            l2rows.append({"id": v["id"], "label": v["label"], "expect": v["expect"], "v16_ok": r16, "v15_ok": r15, "v16_as_expected": r16 == (v["expect"] == "pass")})
        out["variants_l2"] = l2rows
        crit["L2 の変種: 共通の forbid・require を全ての選択肢に適用し、期待どおりに判定（v15 は D15-21 の増減の両方を合格にしていた）"] = all(r["v16_as_expected"] for r in l2rows) and \
            any(r["v15_ok"] and not r["v16_ok"] for r in l2rows if r["id"] == "D15-21")
        # --- 5 全 60 の正解の出力と変異
        gold_l1 = {x["id"]: SC.diagnose_l1(x["gold"], x["readings"])["ok"] for x in DG.ITEMS}
        crit["正解の構造化出力は全 60 発話で v16 の L1 に合う"] = all(gold_l1.values())
        mut = {}
        for kind in C15.MUTATIONS:
            app, det = 0, 0
            for x in DG.ITEMS:
                m = C15.mutate(x["gold"], kind)
                if m is None:
                    continue
                app += 1
                det += 0 if SC.diagnose_l1(m, x["readings"])["ok"] else 1
            mut[kind] = {"applicable": app, "detected": det}
        out["mutation"] = mut
        crit["変異（向き・比較・条件・持続性・数量・項目・空・譲歩の向き）を検出する（各変異で 1 件以上・空の根拠は必要な根拠のある全件）"] = all(v["detected"] > 0 for v in mut.values() if v["applicable"]) \
            and mut["empty_evidence"]["detected"] == sum(1 for x in DG.ITEMS if all(r.get("required") for r in x["readings"]))
        # --- 6 v15 の条件のファイルは変わっていない
        ss = V.load(PROT / "start_state_pw_v16.json")
        v15_prot = {n: V.file_sha(OUT15 / "protocol" / n) for n in ("diag15_inputs.json", "diag15_plan.json", "evaluator_only/diag15_expected.json", "prereg_v15.json", "posthoc_additions_v15.json")}
        at_start = ss["input_sha256"]
        same15 = {n: at_start.get(str((OUT15 / "protocol" / n).relative_to(ROOT))) == h for n, h in v15_prot.items()}
        out["v15_protocol_unchanged"] = {"sha256": {n: h[:16] for n, h in v15_prot.items()}, "same_as_start": same15}
        crit["v15 の期待・採点・条件のファイルは開始時と同じ"] = all(same15.values())
        out["changes"] = {"n": len(DG.CHANGE_LOG16), "ids": sorted({c["id"] for c in DG.CHANGE_LOG16}), "by_field": dict(Counter(c["field"] for c in DG.CHANGE_LOG16)),
                          "rows": [{"id": c["id"], "field": c["field"], "source": c["source"], "reason": c["reason"]} for c in DG.CHANGE_LOG16],
                          "not_edited_but_checked": DG.CHANGES16_NO_EDIT, "affected_ids_scoring_only": ["D15-21", "D15-09", "D15-10"]}
        res_ = head("V16-1", "spec_alignment（実入力・期待・採点仕様の整合。無送信）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                    note="変種は採点器の確認で、LLM の抽出性能ではない。前後の期待の全文は evaluator_only/v1/v1_spec_changes_detail.json")
        u.save("v1/v1_spec_alignment.json", res_)
        u.save_eval("v1/v1_spec_changes_detail.json", {"changes": DG.CHANGE_LOG16, "variants": variants16(), "l2_variants": l2_variants16()})
        u.criteria = crit
        u.findings = [f"変更 {len(DG.CHANGE_LOG16)} 件（{len(out['changes']['ids'])} 発話）・変種 {len(vrows)} 件（v16 の期待どおり {sum(r['v16_as_expected'] for r in vrows)}）",
                      "v15 の採点が合格にした誤り・判定不能の変種: " + str(sum(1 for r in vrows if r['kind'] in ('wrong', 'undecidable') and r['v15_ok'] is True)),
                      f"指示文 {len(sp15)}→{len(sp16)} 文字（足した文の発話との 6 文字の一致 {len(ov_added)}）"]
        u.unverified = ["実LLM の構造化出力（未送信）", "期待の独立した人による注釈（なし）"]
    show(crit)
    print(json.dumps(out["variants_l1"]["by_kind"], ensure_ascii=False), json.dumps(out["composition"], ensure_ascii=False)[:600])


# ==================================================================================== 共通: 解釈（interpret15）・文脈
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend import llm_client as LC  # noqa: E402
from plaza_backend.consensus_w16 import send16 as SD  # noqa: E402

_CTX = {}


def ctx():
    if not _CTX:
        spec, cx = KB.ctx()
        _CTX.update(spec=spec, cx=cx, states=C15.base_states(spec))
    return _CTX["spec"], _CTX["cx"], _CTX["states"]


RULES_OFF = {"rules": dict(KB.INT12, fulltext_fill=False, meaning_source="span", priority_source="span"), "rules13": {"fulltext13": False}, "rules14": {"stage_place_fill": False}}


def interp(evidence, x, off=False):
    spec, cx, states = ctx()
    utt = {"utterance_id": "u", "person": "Z", "text": x["text"], "base_proposal_id": x["base"]}
    bv = I13.BaseValues(spec, cx["X"].geo, states)
    kw = RULES_OFF if off else {"rules": KB.INT12}
    r = I15.interpret15({"evidence": copy.deepcopy(evidence or [])}, utt, cx["X"], cx["vocab"], cx["order"], scene_spec=spec, base_values=bv, iprime_version=IP16.IPRIME16_VERSION, output_origin="artificial", **kw)
    return r


def l2_detail(evidence, x):
    """L2 の分解: 構造化出力の由来（R1）だけ・規則の補いを含む最終・規則を止めた再解釈。出所の数も返す。"""
    from collections import Counter
    r = interp(evidence, x)
    evs = r["events"]
    r1 = [e for e in evs if I10.route_of(e) == I10.R1]
    off = interp(evidence, x, off=True)["events"]
    exp = x["l2"]
    ok_final, ok_r1, ok_off = SC.score_l2(evs, exp)["ok"], SC.score_l2(r1, exp)["ok"], SC.score_l2(off, exp)["ok"]
    return {"requires_events": SC.l2_requires_events(exp), "final_ok": ok_final, "r1_only_ok": ok_r1, "rules_off_ok": ok_off, "fill_outcome": SC.fill_outcome(ok_r1, ok_final),
            "routes": dict(Counter(I10.route_of(e) for e in evs)), "n_events": len(evs), "events": evs, "final_detail": None if ok_final else SC.score_l2(evs, exp)["detail"]}


def l2_summary(per, ids):
    from collections import Counter
    out = {}
    for grp, pred in (("requires_events", True), ("forbid_only", False)):
        g = [i for i in ids if per[i]["requires_events"] == pred]
        out[grp] = {"n": len(g), "r1_only_ok": sum(per[i]["r1_only_ok"] for i in g), "final_ok": sum(per[i]["final_ok"] for i in g), "rules_off_ok": sum(per[i]["rules_off_ok"] for i in g),
                    "fill": dict(Counter(per[i]["fill_outcome"] for i in g))}
    rc = Counter()
    for i in ids:
        rc.update(per[i]["routes"])
    out["event_origin_counts"] = dict(rc)
    return out


# ==================================================================================== V16-3a: 実応答の形で保存した模擬の応答（評価側）
MOCK_DIR = EVAL_DIR / "mock_saved" / "M2"
MOCK_LEDGER_RUN_ID = "pw-v16-mock-20261221"
MOCK_COMPOSITION = {"gold": 25, "alt": 8, "wrong": 8, "empty": 4, "held": 3, "partial": 2, "subfield": 2, "format_invalid": 2, "no_response": 1, "usage_missing": 1}
MOCK_RULE = ("送信の順番の位置 0〜55 に上の構成を種 20261221 で並べ替えて割り当て、位置 56 を送信の途中の中断（課金不明）、57〜59 を未実行（課金不明の累積 2 回で停止）にする。"
             "送った後、位置 30 以降で最初の gold の行の final を壊す（記録の破損）。alt は採点器の確認の変種の別表現があればその 1 件目、なければ正解の span を原発話の全文にしたもの。"
             "wrong は変種の誤りがあればその 1 件目、なければ変異（向き・項目・持続性・比較の順で最初に不合格になるもの）、どれも合わなければ空の根拠")


def mock_plan():
    import random
    cats = [c for c, n in MOCK_COMPOSITION.items() for _ in range(n)]
    assert len(cats) == 56
    random.Random(20261221).shuffle(cats)
    order = DG.order()
    plan = {order[i]: cats[i] for i in range(56)}
    plan[order[56]] = "kill_mid_send"
    for i in (57, 58, 59):
        plan[order[i]] = "not_executed_tail"
    gold_after30 = [order[i] for i in range(30, 56) if plan[order[i]] == "gold"]
    return plan, gold_after30[0]


def mock_text(cat, x, vmap):
    hold = copy.deepcopy(IP16.IP15.I3.EMPTY)
    hold.pop("evidence_id", None)
    hold.pop("note", None)
    if cat == "gold":
        return IP16.mock_output(copy.deepcopy(x["gold"])), "gold"
    if cat == "alt":
        alts = [v for v in vmap.get(x["id"], []) if v["kind"] == "alternative"]
        if alts:
            return IP16.mock_output(copy.deepcopy(alts[0]["evidence"])), f"variant:{alts[0]['label']}"
        g = copy.deepcopy(x["gold"])
        for e in g:
            e["span"] = x["text"]
        return IP16.mock_output(g), "gold_full_span"
    if cat == "wrong":
        ws = [v for v in vmap.get(x["id"], []) if v["kind"] == "wrong"]
        if ws:
            return IP16.mock_output(copy.deepcopy(ws[0]["evidence"])), f"variant:{ws[0]['label']}"
        for k in ("flip_direction", "change_item", "wrong_persistence", "swap_comparison"):
            m = C15.mutate(x["gold"], k)
            if m is not None and not SC.diagnose_l1(m, x["readings"])["ok"]:
                return IP16.mock_output(m), f"mutation:{k}"
        return IP16.mock_output([]), "empty_as_wrong"
    if cat == "empty":
        return IP16.mock_output([]), "empty"
    if cat == "held":
        return IP16.mock_output([dict(hold, type="hold", span=x["text"][:12], persistence="unknown")]), "held"
    if cat == "partial":
        g = copy.deepcopy(x["gold"]) or [dict(hold, type="hold", span=x["text"][:12], persistence="unknown")]
        g[0].pop("persistence", None)
        g[0].pop("scope", None)
        return IP16.mock_output(g), "partial"
    if cat == "subfield":
        g = copy.deepcopy(x["gold"]) or [dict(hold, type="hold", span=x["text"][:12], persistence="unknown")]
        g[0]["quantity"] = "たくさん"
        return IP16.mock_output(g), "subfield"
    raise ValueError(cat)


def cmd_mock(a):
    with Unit("V16-3a_mock_saved", files=FILES, impl_files=("python-backend/analysis/spatial_step2_pw_v16.py",),
              implemented="評価側の模擬の応答（期待から作る。実LLM の応答ではない）を、v16 の送信の経路（Runner16・偽の送信口・模擬台帳）で実応答と同じ形に保存") as u:
        t0 = time.time()
        crit, out = {}, {}
        from collections import Counter
        exp = V.load(EVAL_PROT / "diag16_expected.json")
        by = {x["id"]: x for x in exp["items"]}
        vmap = {}
        for v in variants16():
            vmap.setdefault(v["id"], []).append(v)
        plan, corrupt_id = mock_plan()
        inp = V.load(PROT / "diag16_inputs.json")
        pl = V.load(PROT / "diag16_plan.json")
        calls = SD.build_calls16(inp, pl, {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)
        caps = SD.caps16(2.5, len(calls), {"max_completion_tokens": 1200}, {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}})
        dsg = SD.design16(calls, {"model_cfg": {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}, "caps": caps,
                                  "inputs": {"inputs_sha256": V.file_sha(PROT / "diag16_inputs.json"), "plan_sha256": V.file_sha(PROT / "diag16_plan.json")},
                                  "system_prompt16_sha256": SD.sha_text(IP16.SYSTEM_PROMPT16), "purpose": "評価側の模擬の応答（mock_constructed）"})
        dsg["run_id_for_ledger"] = MOCK_LEDGER_RUN_ID
        U_of = {c["call_key"]: json.loads(c["request"]["messages"][1]["content"])["utterance"] for c in calls}
        id_of_u = {v: k for k, v in U_of.items()}
        how_built = {}
        texts = {}
        for cid, cat in plan.items():
            if cat in ("gold", "alt", "wrong", "empty", "held", "partial", "subfield"):
                texts[cid], how_built[cid] = mock_text(cat, by[cid], vmap)

        def responder(request, n, _seen={}):
            cid = id_of_u[json.loads(request["messages"][1]["content"])["utterance"]]
            k = _seen[cid] = _seen.get(cid, 0) + 1
            cat = plan[cid]
            if cid in texts:
                return texts[cid]
            if cat == "format_invalid":
                return '{"evidence": [ {"type": "wish", '
            if cat == "no_response":
                return ""
            if cat == "usage_missing":
                return {"text": IP16.mock_output(copy.deepcopy(by[cid]["gold"])), "usage_none": True}
            if cat == "kill_mid_send":
                if k == 1:
                    raise SD.SimKill("mock: kill in flight")
                return IP16.mock_output(copy.deepcopy(by[cid]["gold"]))
            raise AssertionError(f"not expected to be sent: {cid} {cat}")
        manifest_p = MOCK_DIR / "mock_manifest.json"
        if manifest_p.exists():
            out["created"] = "exists（作り直さない）"
        else:
            MOCK_DIR.mkdir(parents=True, exist_ok=True)
            lp = MOCK_DIR / "fake_ledger.jsonl"
            env_fp = {"model_cfg": dsg["model_cfg"], "ledger_path": str(lp.resolve()), "transport": "fake-chat-v16", "send_version": SD.SEND16_VERSION}
            for attempt_run in range(2):              # 1 回目は位置 56 の送信の途中で中断、2 回目は再起動（再開）
                ledger = LC.Ledger(lp, {"pricing_per_1m": caps["prices"]})
                tr = SD.FakeChatTransport16(responder)
                r = SD.Runner16(MOCK_DIR, dsg, calls, tr, ledger, env_fp, "mock_constructed", MOCK_LEDGER_RUN_ID)
                try:
                    s = r.run()
                except SD.SimKill:
                    s = {"killed": True}
                out[f"run{attempt_run + 1}"] = {k: (v if k != "budget" else None) for k, v in s.items() if k in ("killed", "stopped", "n_outputs", "resume")}
            # 記録の破損（位置 30 以降の最初の gold の行の final を壊す）と、最後に壊れた 1 行
            lines = (MOCK_DIR / "outputs.jsonl").read_text(encoding="utf-8").splitlines()
            new = []
            for ln in lines:
                row = json.loads(ln)
                if row["call_key"] == corrupt_id:
                    row["final"] = "<<record corrupted on purpose (mock)>>"
                new.append(json.dumps(row, ensure_ascii=False))
            new.append('{"call_key": "D15-xx", "final": {"raw": "trunc')
            (MOCK_DIR / "outputs.jsonl").write_text("\n".join(new) + "\n", encoding="utf-8")
            files = {n: V.file_sha(MOCK_DIR / n) for n in ("outputs.jsonl", "responses.jsonl", "journal.jsonl", "budget.json", "fake_ledger.jsonl", "stop_state.json", "run_manifest.json", "reconcile.jsonl")
                     if (MOCK_DIR / n).exists()}
            man = {"kind": "mock_saved_responses（評価側。期待から作った模擬で、実LLM の応答ではない）", "output_origin": "mock_constructed", "created_at": now(), "design_sha256": dsg["design_sha256"],
                   "expected_sha256": V.file_sha(EVAL_PROT / "diag16_expected.json"), "inputs_sha256": dsg["inputs"]["inputs_sha256"], "plan_sha256": dsg["inputs"]["plan_sha256"],
                   "composition_declared": MOCK_COMPOSITION, "rule": MOCK_RULE, "plan_by_call": plan, "how_built": how_built, "corrupted_record": corrupt_id,
                   "appended_broken_line": True, "files_sha256": files}
            manifest_p.write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            out["created"] = "new"
        man = json.loads(manifest_p.read_text(encoding="utf-8"))
        cats = Counter(man["plan_by_call"].values())
        rows_ = SD.rows(MOCK_DIR / "outputs.jsonl")
        crit["模擬の構成（位置ごとの種類）を採点の前に保存し、種類の数が宣言どおり（gold 25・alt 8・wrong 8・空 4・保留 3・一部欠落 2・型不正 2・形式不正 2・応答なし 2 試行 1・usage の欠け 1・途中の中断 1・未実行 3）"] = \
            all(cats[c] == n for c, n in MOCK_COMPOSITION.items()) and cats["kill_mid_send"] == 1 and cats["not_executed_tail"] == 3
        crit["保存した応答は v16 の送信の経路の形（outputs・responses・journal・模擬台帳・予算・停止）で、出所は mock_constructed（実LLM の成功に数えない）"] = \
            all((MOCK_DIR / n).exists() for n in ("outputs.jsonl", "responses.jsonl", "journal.jsonl", "fake_ledger.jsonl", "budget.json", "stop_state.json")) \
            and all(r_.get("output_origin") == "mock_constructed" and not r_.get("counted_as_llm_success") for r_ in rows_ if isinstance(r_, dict) and r_.get("call_key"))
        st = json.loads((MOCK_DIR / "stop_state.json").read_text(encoding="utf-8"))
        crit["課金不明の累積 2 回（usage の欠け・送信の途中の中断）で止まり、末尾 3 件は未実行（行なし）"] = st["reason"] == "billing_unknown_limit" and \
            not any(isinstance(r_, dict) and r_.get("call_key") in [k for k, v in man["plan_by_call"].items() if v == "not_executed_tail"] for r_ in rows_)
        out["composition"] = dict(cats)
        out["how_built_counts"] = dict(Counter(v.split(":")[0] for v in man["how_built"].values()))
        out["files_sha256"] = {k: v[:16] for k, v in man["files_sha256"].items()}
        u.save("v3/v3a_mock_saved.json", head("V16-3a", "mock_saved（評価側の模擬の応答の保存。送信 0 回）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                                           note="模擬の応答は期待（正解・変種）から作った。採点器・分類・分母の流れの確認に使い、抽出性能の値ではない。中身は evaluator_only/mock_saved/M2/"))
        u.criteria = crit
        u.findings = [f"模擬の構成 {dict(cats)}"]
    show(crit)


# ==================================================================================== V16-3: 保存した応答からの一括採点（対象を明示。最新のファイルを自動で選ばない）
TECH = ("format_invalid", "no_response", "stopped_midway", "record_corrupt")


def batch_score(run_dir, source, expected_path, calls_for_check):
    """run_dir（明示）の outputs.jsonl を、計画の 60 件の順に採点する。1 件の不正な行で止めない。"""
    from collections import Counter
    run_dir = Path(run_dir)
    rm = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    problems = []
    if rm.get("output_origin") != source:
        problems.append(f"source mismatch: run is {rm.get('output_origin')}, asked {source}")
    exp_sha = V.file_sha(expected_path)
    want_exp = [ln.split()[0] for ln in (PROT / "diag16.sha256").read_text(encoding="utf-8").splitlines() if ln.endswith("evaluator_only/diag16_expected.json")][0]
    if exp_sha != want_exp:
        problems.append("expected file hash differs from the fixed one")
    if rm.get("inputs_sha256") != V.file_sha(PROT / "diag16_inputs.json") or rm.get("plan_sha256") != V.file_sha(PROT / "diag16_plan.json"):
        problems.append("inputs/plan of the run differ from the fixed ones")
    mp = run_dir / "mock_manifest.json"
    if mp.exists():
        man = json.loads(mp.read_text(encoding="utf-8"))
        bad = [n for n, h in man["files_sha256"].items() if V.file_sha(run_dir / n) != h]
        if bad:
            problems.append(f"files changed after the mock was sealed: {bad}")
    if problems:
        return {"refused": problems}
    exp = V.load(expected_path)
    raw_lines = (run_dir / "outputs.jsonl").read_text(encoding="utf-8").splitlines()
    rows_by, corrupt_lines, dup = {}, 0, []
    for ln in raw_lines:
        if not ln.strip():
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            corrupt_lines += 1
            continue
        ck = r.get("call_key") if isinstance(r, dict) else None
        if ck is None:
            corrupt_lines += 1
            continue
        if ck in rows_by:
            dup.append(ck)
        rows_by[ck] = r
    sha_by = {c["call_key"]: c["request_sha256"] for c in calls_for_check}
    per, cls, bill, xtab = {}, Counter(), Counter(), Counter()
    for x in exp["items"]:
        r = rows_by.get(x["id"])
        if r is not None and r.get("request_sha256") not in (None, sha_by.get(x["id"])):
            c = {"class": "record_corrupt", "scorable": False, "billing": S16_billing(r), "evidence": None, "detail": "request_sha256 mismatch"}
        else:
            c = SC.classify_row16(r)
        cls[c["class"]] += 1
        bill[c["billing"]] += 1
        xtab[(c["class"], c["billing"])] += 1
        ent = {"class": c["class"], "scorable": c["scorable"], "billing": c["billing"], "executed": r is not None and c["class"] != "not_executed"}
        if c["scorable"]:
            ev = c["evidence"] or []
            d1 = SC.diagnose_l1(ev, x["readings"])
            ent.update(L1=d1, evidence=ev)
            if x["l2"]:
                l2 = l2_detail(ev, x)
                ent["L2"] = {"ok": l2["final_ok"]}
                ent["L2d"] = {k: v for k, v in l2.items() if k != "events"}
                ent["events"] = l2["events"]
        else:
            ent["excluded"] = True
            ent["exclusion_reason"] = c["class"]
            if c["class"] in TECH and x["l2"]:           # 技術失敗の後の規則の補い（空の根拠で全文の規則だけ）。抽出の成功には数えない
                fill = interp([], x)["events"]
                ent["rule_fill_after_failure"] = {"n_events": len(fill), "L2_ok": SC.score_l2(fill, x["l2"])["ok"], "counted_as_extraction_success": False}
        per[x["id"]] = ent
    ids = [x["id"] for x in exp["items"]]
    scored = [i for i in ids if per[i]["scorable"]]
    l1_ok = [i for i in scored if per[i]["L1"]["ok"]]
    et = Counter()
    for i in scored:
        if not per[i]["L1"]["ok"]:
            et.update(per[i]["L1"]["error_types"])
    l2ids = [i for i in scored if "L2d" in per[i]]
    pairs = SC.aggregate_pairs16(exp["pairs"], per)
    summ = {"target": {"run_dir": rel_root(run_dir), "source": source, "expected": rel_root(expected_path), "expected_sha256": exp_sha[:16], "score_version": SC.SCORE16_VERSION,
                       "outputs_sha256": V.file_sha(run_dir / "outputs.jsonl")[:16], "design_sha256": rm.get("design_sha256", "")[:16]},
            "n_planned": len(ids), "classification": dict(cls), "billing": dict(bill), "class_x_billing": {f"{k[0]}|{k[1]}": v for k, v in sorted(xtab.items())},
            "corrupt_lines_not_attributed": corrupt_lines, "duplicate_rows": dup,
            "denominators": {"planned": len(ids), "executed": sum(1 for i in ids if per[i]["executed"]), "technical_failure": sum(1 for i in ids if per[i]["class"] in TECH),
                             "not_executed": cls.get("not_executed", 0), "scored": len(scored), "exclusion_reasons": dict(Counter(per[i]["exclusion_reason"] for i in ids if per[i].get("excluded")))},
            "L1": {"n_ok": len(l1_ok), "denominator_excl_failures": len(scored), "rate_excl_failures": round(len(l1_ok) / len(scored), 4) if scored else None,
                   "denominator_planned_incl_failures": len(ids), "rate_planned": round(len(l1_ok) / len(ids), 4), "error_types": dict(et)},
            "L2": l2_summary({i: per[i]["L2d"] for i in l2ids}, l2ids) if l2ids else None,
            "rule_fill_after_failure": {"n": sum(1 for i in ids if per[i].get("rule_fill_after_failure")), "L2_ok": sum(1 for i in ids if (per[i].get("rule_fill_after_failure") or {}).get("L2_ok")),
                                        "counted_as_extraction_success": 0},
            "pairs": {k: pairs[k] for k in ("n", "n_ok", "n_excluded", "by_relation")}}
    return {"summary": summ, "per": per, "pairs": pairs}


def S16_billing(r):
    return SC.billing_state(r)


def rel_root(p):
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


AUTHOR_CHECK_REASONS = {
    "changed_in_v16": "v16 で期待を直した（直し方が原発話の読みとして妥当か、作成者の確認が要る）",
    "multiple_readings": "許容される読みが 2 つ以上（どこまでを正しい別表現とするかの線引き）",
    "converter_known_issue": "正しい構造化出力を与えても変換器（interpret15）の既知の問題で L2 が期待に届かない（期待か変換器のどちらを直すかの判断）",
    "l3_or_l4": "人物別記録（L3）・選択（L4）の代表例（期待が後の段の判定に使われる）",
    "pair_member": "対の一方（変わるべき・保つべき属性の指定）",
}


def author_check_list():
    exp = V.load(EVAL_PROT / "diag16_expected.json")
    changed = {c["id"] for c in exp["changes"]}
    pair_ids = {p["a"] for p in exp["pairs"]} | {p["b"] for p in exp["pairs"]}
    gold_fail_l2 = set()
    for x in exp["items"]:
        if x["l2"] and not SC.score_l2(interp(x["gold"], x)["events"], x["l2"])["ok"]:
            gold_fail_l2.add(x["id"])
    rows = []
    for x in exp["items"]:
        rs = []
        if x["id"] in changed:
            rs.append("changed_in_v16")
        if len(x["readings"]) > 1:
            rs.append("multiple_readings")
        if x["id"] in gold_fail_l2:
            rs.append("converter_known_issue")
        if x["l3"] or x["l4"]:
            rs.append("l3_or_l4")
        if x["id"] in pair_ids:
            rs.append("pair_member")
        prio = 1 if ("changed_in_v16" in rs or "converter_known_issue" in rs) else 2 if "multiple_readings" in rs else 3 if rs else None
        if prio:
            rows.append({"id": x["id"], "priority": prio, "reasons": rs})
    return sorted(rows, key=lambda r: (r["priority"], r["id"])), gold_fail_l2


def cmd_v3(a):
    with Unit("V16-3_batch_scoring", files=FILES, impl_files=("python-backend/analysis/spatial_step2_pw_v16.py", IMPL + "score16.py"),
              implemented="保存した応答の一括採点（対象の run・出所・期待・採点の版を明示。最新のファイルを自動で選ばない。1 件の不正な行で止めない）") as u:
        t0 = time.time()
        crit, out = {}, {}
        inp = V.load(PROT / "diag16_inputs.json")
        pl = V.load(PROT / "diag16_plan.json")
        calls = SD.build_calls16(inp, pl, {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)
        targets = [(a.run or str(MOCK_DIR), a.source or "mock_constructed")] if a.run else [(str(MOCK_DIR), "mock_constructed"), (str(RUN16 / "send_fake" / "S1_mixed"), "fake_transport")]
        res = {}
        for rd, src in targets:
            res[rel_root(rd)] = batch_score(rd, src, EVAL_PROT / "diag16_expected.json", calls)
        m = res[rel_root(MOCK_DIR)] if rel_root(MOCK_DIR) in res else None
        refuse = {}
        refuse["source_mismatch"] = batch_score(MOCK_DIR, "real_llm", EVAL_PROT / "diag16_expected.json", calls).get("refused")
        with tempfile.TemporaryDirectory() as td:
            import shutil
            t = Path(td) / "M2_tampered"
            shutil.copytree(MOCK_DIR, t)
            with open(t / "outputs.jsonl", "a", encoding="utf-8") as f:
                f.write("\n")
            refuse["file_changed_after_seal"] = batch_score(t, "mock_constructed", EVAL_PROT / "diag16_expected.json", calls).get("refused")
        out["refusals"] = refuse
        crit["対象の run・出所・期待のハッシュを明示して照合し、出所の違い・封をした後の変更を拒否する（別の run・最新のファイルを自動で選ばない）"] = all(bool(v) for v in refuse.values()) \
            and "glob(" not in Path(__file__).read_text(encoding="utf-8").split("def batch_score")[1].split("def S16_billing")[0]
        if m:
            s = m["summary"]
            man = json.loads((MOCK_DIR / "mock_manifest.json").read_text(encoding="utf-8"))
            plan = man["plan_by_call"]
            exp_cls = {"gold": "structured", "alt": "structured", "wrong": "structured", "empty": "normal_empty", "held": "held", "partial": "partial_missing", "subfield": "subfield_type_invalid",
                       "format_invalid": "format_invalid", "no_response": "no_response", "usage_missing": "structured", "kill_mid_send": "stopped_midway", "not_executed_tail": "not_executed"}
            got = {i: m["per"][i]["class"] for i in plan}
            expd = V.load(EVAL_PROT / "diag16_expected.json")
            gold_empty = {x["id"] for x in expd["items"] if not x["gold"]}
            # 事後追加 PH16-3: 正解の根拠が空の発話（gold_empty）の gold・alt・usage の欠けは normal_empty が宣言どおり
            want_cls = {i: ("normal_empty" if (i in gold_empty and plan[i] in ("gold", "alt", "usage_missing")) else exp_cls[plan[i]]) for i in plan}
            mism = {i: (plan[i], got[i]) for i in plan if i != man["corrupted_record"] and not (got[i] == want_cls[i] or (want_cls[i] == "structured" and got[i] == "held"))}
            out["mock_class_mismatch"] = mism
            crit["模擬の 60 件を宣言どおりに分類する（正常・正常な空・保留・一部欠落・下位の欄の型不正・形式不正・応答なし・途中停止・未実行・記録の破損）"] = not mism and m["per"][man["corrupted_record"]]["class"] == "record_corrupt"
            crit["壊れた 1 行・壊れた記録があっても残りを採点し、帰属できない壊れた行を別に数える"] = s["corrupt_lines_not_attributed"] == 1 and s["denominators"]["scored"] > 40
            crit["採点の分母の対応（計画 60・実行・技術失敗・未実行・採点・除外の理由）が合う"] = s["denominators"]["planned"] == 60 and \
                s["denominators"]["scored"] + sum(s["denominators"]["exclusion_reasons"].values()) == 60 and s["denominators"]["executed"] + s["denominators"]["not_executed"] == 60
            rows_ck = {r_["call_key"]: r_ for r_ in SD.rows(MOCK_DIR / "outputs.jsonl") if isinstance(r_, dict) and r_.get("call_key")}
            crit["内容の誤り・空の根拠は除外も再試行もせず採点に入れる（空 4・誤り 8 は採点の分母に入り、試行は 1 回）"] = all(m["per"][i]["scorable"] for i, c in plan.items() if c in ("wrong", "empty")) \
                and all(len(rows_ck[i]["attempts"]) == 1 for i, c in plan.items() if c in ("wrong", "empty"))
            gold_ok = [i for i, c in plan.items() if c in ("gold", "alt") and i != man["corrupted_record"]]
            crit["正解・別表現の模擬は L1 で全て合格、誤りの模擬は全て不合格（採点器が保存した応答の形でも同じに働く）"] = all(m["per"][i]["L1"]["ok"] for i in gold_ok) and \
                not any(m["per"][i]["L1"]["ok"] for i, c in plan.items() if c == "wrong")
            crit["技術失敗の後の規則の補いは抽出の成功に数えない（別に数える）"] = s["rule_fill_after_failure"]["counted_as_extraction_success"] == 0 and s["rule_fill_after_failure"]["n"] >= 1
            crit["課金の状態（実績・課金不明・未送信・なし）を採点の可否と分けて数える（usage の欠けの応答は採点でき、課金は不明）"] = \
                any(k.endswith("|billing_unknown") and not k.startswith(("stopped_midway", "no_response", "format_invalid")) for k in s["class_x_billing"]) and s["billing"].get("none", 0) == 3
            out["mock_M2"] = s
            u.save_eval("v3/v3_mock_scoring_detail.json", {"per": {i: {k: v for k, v in e.items() if k != "events"} for i, e in m["per"].items()}, "pairs": m["pairs"]})
        fk = res.get(rel_root(RUN16 / "send_fake" / "S1_mixed"))
        if fk:
            out["fake_S1_mixed"] = fk.get("summary") or fk
            crit["偽の送信の保存（fake_transport）も同じ一括採点で読み、偽の応答（保留・空など、入力だけから作った）は L1 の多くで不合格"] = bool(fk.get("summary")) and \
                fk["summary"]["L1"]["n_ok"] < fk["summary"]["denominators"]["scored"] // 2
        acl, gf = author_check_list()
        out["author_check"] = {"n": len(acl), "by_priority": {p: sum(1 for r in acl if r["priority"] == p) for p in (1, 2, 3)}, "reasons_legend": AUTHOR_CHECK_REASONS,
                               "priority1_ids": [r["id"] for r in acl if r["priority"] == 1], "gold_path_l2_fail_ids": sorted(gf),
                               "note": "作成者（人）が送信の前に確かめる期待の一覧。AI の自己点検は人手の確認ではない。詳しい理由は evaluator_only/v3/v3_author_check.json"}
        u.save_eval("v3/v3_author_check.json", {"rows": acl, "legend": AUTHOR_CHECK_REASONS, "authoring": DG.SCORING16["authoring"],
                                                 "ai_self_check_scope": "Claude による自己点検: 期待が原発話・公開の文脈・仕様と矛盾しないかを読んだ。人手の確認ではない（独立した注釈なし）"})
        u.save("v3/v3_batch_scoring.json", head("V16-3", "batch_scoring（保存した応答からの一括採点。送信 0 回）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                                               note="模擬の応答（mock_constructed）と偽の送信の応答（fake_transport）の採点は、採点・分類・分母の流れの確認で、抽出性能の値ではない"))
        u.criteria = crit
        u.findings = [f"模擬 M2: 分類 {(out.get('mock_M2') or {}).get('classification')}", f"作成者が確かめる期待 {len(acl)} 件（優先 1: {out['author_check']['by_priority'][1]}）"]
        u.unverified = ["実LLM の応答の採点（未送信）"]
    show(crit)
    print(json.dumps({k: (out.get("mock_M2") or {}).get(k) for k in ("classification", "denominators", "L1", "L2", "rule_fill_after_failure", "pairs")}, ensure_ascii=False)[:2500])


import tempfile  # noqa: E402


# ==================================================================================== V16-2: L1〜L4・対・事前の記録が要る意味の対照
LOOK = "この案を見ました。"


def _items_of(lst):
    out = []
    for g in lst or []:
        if isinstance(g, dict):
            it = g.get("item") or (g.get("target") or {}).get("item")
        elif isinstance(g, str):             # 事後追加 PH16-4: 記録は "item:direction:+" や "P000:item:direction:+" の文字列
            parts = g.split("|")[0].split(":")
            it = parts[1] if len(parts) > 1 and re.fullmatch(r"P\d+", parts[0]) else parts[0]
        else:
            it = None
        if it:
            out.append(it)
    return sorted(set(out))


def round_view(rr):
    ra = rr["records_after"]["Z"]
    eff = rr["effective_this_turn"]["Z"]["used_in_selection"]
    active = sorted({k.split("|")[0] for k in ra.get("active_wish_keys") or []})
    all_items = {k.split("|")[0] for k in (ra.get("wishes") or {})}
    sel = rr["selection"]["B"]
    comps = []
    for c in ra.get("comparisons") or []:
        if isinstance(c, dict):
            comps.append([c.get("preferred"), c.get("over"), c.get("status", "active")])
        elif isinstance(c, str) and ">" in c:      # 事後追加 PH16-4: "preferred>over:status" の文字列
            pair, _, stt = c.partition(":")
            a_, _, b_ = pair.partition(">")
            comps.append([a_, b_, stt or "active"])
    return {"round": rr["round"], "base": rr["base"], "active_items": active, "inactive_items": sorted(all_items - set(active)), "weights_B": (sel.get("weights") or {}).get("Z") or {},
            "comparisons": comps, "comparisons_applied": eff.get("comparisons_applied"), "situational_applied": bool(eff.get("situational_applied")),
            "op_goal_items": _items_of(eff.get("op_goals_usable")), "op_goal_records": _items_of(ra.get("op_goals")), "conditions_at_choice": sel.get("conditions_at_choice"),
            "chosen_ops": sel.get("ops_text"), "candidates": {k: rr["candidates"].get(k) for k in ("n", "set_hash")}}


def check_view(v, e):
    res = {}
    w = v["weights_B"]
    for k, want in e.items():
        if k == "active_items":
            res[k] = all(i in v["active_items"] for i in want)
        elif k == "inactive_items":
            res[k] = all(i in v["inactive_items"] for i in want)
        elif k == "w_order":
            a_, b_, rel_ = want
            wa, wb = w.get(a_, 0.0), w.get(b_, 0.0)
            res[k] = (wa > wb + 1e-9) if rel_ == "a" else (abs(wa - wb) < 1e-9)
        elif k == "comparison_active":
            act = [c[:2] for c in v["comparisons"] if c[2] in ("active", None)]
            res[k] = (not act) if want is None else (list(want) in act)
        elif k == "comparison_inactive":
            act = [c[:2] for c in v["comparisons"] if c[2] in ("active", None)]
            res[k] = list(want) not in act
        elif k == "situational_applied":
            res[k] = v["situational_applied"] == want
        elif k == "op_goal_items":
            res[k] = all(i in v["op_goal_items"] or i in v["op_goal_records"] for i in want)
        elif k == "op_goal_items_absent":
            res[k] = all(i not in v["op_goal_items"] for i in want)
        elif k == "weight_items_absent":
            res[k] = all(w.get(i, 0.0) == 0.0 for i in want)
        else:
            res[k] = None
    return res


def _l3c_task(cid):
    c = next(x for x in DG.L3C16 if x["id"] == cid)
    it = next(x for x in DG.ITEMS if x["id"] == c["item_id"])
    script = [("round0", "Z", t, copy.deepcopy(ev)) for t, ev in c["prior"]] + [("round1", "Z", it["text"], copy.deepcopy(it["gold"])), ("round2", "Z", LOOK, [])]
    t0 = time.time()
    rec, log, spec, env = K.run_dialogue15(script, ["Z"], max_proposals=3, modes=("B",), output_origin="artificial")
    return cid, [round_view(rr) for rr in rec["rounds"]], round(time.time() - t0, 1)


L4_HISTORY_NOTE = ("L4 の履歴は人工の 1 人（Z）の 3 発話（中央の広い芝生・座れる場所・西側の新植）で、抽出の公開の入力（各発話の公開の文脈）とは違う。"
                   "空の根拠の経路でも全文の規則（R2F）の補いは働く（空の根拠＝何も記録されない、ではない）")


def _l4_task16(args):
    did, path, ev = args
    it = next(x for x in DG.ITEMS if x["id"] == did)
    W, lab = K.W, K.lab
    hist = [("round0", "Z", "中央に広い芝生がほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]),
            ("round0", "Z", "座れる場所を増やしてほしいです。", [W("seats", "座れる場所を増やしてほしい")]),
            ("round0", "Z", "西側に新しく木を植えたいです。", [W("planted_trees", "西側に新しく木を植えたい", lab("西"))])]
    script = hist + [("round1", "Z", it["text"], copy.deepcopy(ev))]
    t0 = time.time()
    rec, log, spec, env = K.run_dialogue15(script, ["Z"], max_proposals=3, modes=("B",), output_origin="artificial")
    rr = rec["rounds"][1] if len(rec["rounds"]) > 1 else None
    if rr is None:
        return did, path, {"round1": None, "sec": round(time.time() - t0, 1)}
    sel = rr["selection"]["B"]
    ra = rr["records_after"]["Z"]
    rc = [x for x in rr.get("record_changes") or [] if x.get("utterance_id") == f"Z-{len(hist)}"]
    return did, path, {"candidates": {k: rr["candidates"].get(k) for k in ("n", "set_hash")}, "round0_candidates_set_hash": rec["rounds"][0]["candidates"].get("set_hash"),
                       "weights_B": (sel.get("weights") or {}).get("Z"), "chosen": sel.get("chosen"), "ops_text": sel.get("ops_text"), "features": sel.get("features"),
                       "per_person_chosen": sel.get("per_person_chosen"), "conditions_at_choice": sel.get("conditions_at_choice"),
                       "records": {"active_wish_keys": ra.get("active_wish_keys"), "comparisons": ra.get("comparisons"), "situational": ra.get("situational"), "op_goals": ra.get("op_goals"), "weights_B": ra.get("weights_B")},
                       "used_in_selection": rr["effective_this_turn"]["Z"]["used_in_selection"], "record_changes_round1": [{"kind": x.get("kind"), "class": x.get("class"), "item": (x.get("target") or {}).get("item"),
                                                                                                                         "acquired_by": x.get("acquired_by")} for x in rc],
                       "n_evidence_given": len(ev or []), "sec": round(time.time() - t0, 1)}


def cmd_v2(a):
    from collections import Counter
    from multiprocessing import Pool
    with Unit("V16-2_levels", files=FILES, impl_files=("python-backend/analysis/spatial_step2_pw_v16.py", IMPL + "score16.py"),
              implemented="L1 の誤りの種類と 2 つの分母・L2 の分解（必要／禁止だけ・R1 だけ／最終・補いの結果・規則を止めた効果）・対の属性・L3 の 30 件と事前の記録の対照 4 件・L4 の 3 経路") as u:
        t0 = time.time()
        crit, out = {}, {}
        exp = V.load(EVAL_PROT / "diag16_expected.json")
        items = exp["items"]
        by = {x["id"]: x for x in items}
        inp = V.load(PROT / "diag16_inputs.json")
        pl = V.load(PROT / "diag16_plan.json")
        calls = SD.build_calls16(inp, pl, {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)
        mock = batch_score(MOCK_DIR, "mock_constructed", EVAL_PROT / "diag16_expected.json", calls)
        # --- L1: 誤りの種類（変種・模擬）と 2 つの分母
        v1p = sorted((RUN16 / "v1").glob("v1_spec_alignment*.json"))
        v1r = V.load(RUN16 / "v1" / "v1_spec_alignment.rerun1.json")["results"]["variants_l1"]["rows"]
        et_var = Counter(t for r in v1r if not r["v16_ok"] for t in r["v16_error_types"])
        out["L1"] = {"variants_error_types": dict(et_var), "variants_source": "runs/pw-v16-20261221a/v1/v1_spec_alignment.rerun1.json（PH16-1 の後）", "n_variant_files": len(v1p),
                     "mock_M2": mock["summary"]["L1"], "mock_denominators": mock["summary"]["denominators"],
                     "note": "L1 は I′ 単独の診断の中心の指標の案（本比較の指標の変更ではない）。模擬の値は採点の流れの確認で、抽出性能ではない"}
        crit["L1: 誤りの種類（欠落・余分・対象・数量・方向・範囲・持続性・反応の対象・型の不正）を数え、技術失敗を除く分母と失敗を含む計画 60 の分母を併記する"] = \
            {"missing", "extra", "target", "quantity", "direction", "scope", "persistence", "reaction_target", "field_type_invalid"} <= set(et_var) | set(mock["summary"]["L1"]["error_types"]) \
            and mock["summary"]["L1"]["denominator_planned_incl_failures"] == 60 and mock["summary"]["L1"]["denominator_excl_failures"] < 60
        # --- L2: 正解の経路（変換器の確認）と模擬
        gper = {}
        for x in items:
            if x["l2"]:
                gper[x["id"]] = l2_detail(x["gold"], x)
        gids = sorted(gper)
        out["L2_gold_path"] = l2_summary(gper, gids)
        out["L2_gold_path"]["final_fail_ids"] = [i for i in gids if not gper[i]["final_ok"]]
        out["L2_gold_path"]["final_fail_detail"] = {i: gper[i]["final_detail"] for i in gids if not gper[i]["final_ok"]}
        out["L2_mock_M2"] = mock["summary"]["L2"]
        out["L2_v15_S1_posthoc_tally"] = {"requires_events": "0/35 → 16/35（R1 だけ → 規則の補いを含む最終）", "forbid_only": "24/24 → 24/24",
                                          "source": "v15 の結果書 §5（v4_fake_scoring・PH15-12）。v15 の偽の送信の模擬の応答（保留・空）の事後の集計で、抽出性能ではない。値は変えずに残す"}
        crit["L2: イベントが必要な発話と禁止だけの発話を分け、R1 だけ・最終・規則を止めた再解釈をそれぞれ数え、補いの結果（直した・壊した・変化なし）と出所の数を分けて示す"] = \
            out["L2_gold_path"]["requires_events"]["n"] > 0 and out["L2_gold_path"]["forbid_only"]["n"] > 0 and "event_origin_counts" in out["L2_gold_path"] \
            and set(out["L2_gold_path"]["requires_events"]["fill"]) <= {"fixed", "broke", "no_change"}
        # --- 事後追加 PH16-5: L1 で許容した別表現・正解の変種が、変換器（interpret15）の後の L2 でも合格するか（期待は変えない。落ちる件は変換器の既知の問題として残す）
        alt_l2 = []
        for v in variants16():
            x = by[v["id"]]
            if v["kind"] in ("correct", "alternative") and x["l2"]:
                d = l2_detail(v["evidence"], x)
                alt_l2.append({"id": v["id"], "kind": v["kind"], "label": v["label"], "L1_ok": SC.diagnose_l1(v["evidence"], x["readings"])["ok"], "L2_final_ok": d["final_ok"],
                               "L2_r1_only_ok": d["r1_only_ok"], "detail": d["final_detail"]})
        out["posthoc_PH16_5_alternatives_L2"] = {"n": len(alt_l2), "n_L2_ok": sum(r["L2_final_ok"] for r in alt_l2),
                                                  "L1_ok_but_L2_fail": [{k: r[k] for k in ("id", "kind", "label")} for r in alt_l2 if r["L1_ok"] and not r["L2_final_ok"]]}
        # --- 対（属性の指定）: 正解の経路
        per_gold = {}
        for x in items:
            d1 = SC.diagnose_l1(x["gold"], x["readings"])
            ent = {"evidence": x["gold"], "L1": d1}
            if x["id"] in gper:
                ent.update(L2={"ok": gper[x["id"]]["final_ok"]}, events=gper[x["id"]]["events"])
            per_gold[x["id"]] = ent
        pg = SC.aggregate_pairs16(exp["pairs"], per_gold)
        out["pairs_gold"] = {k: pg[k] for k in ("n", "n_ok", "n_excluded", "by_relation")}
        out["pairs_gold"]["rows"] = [{"pair": r.get("pair") or r.get("id"), "a": r["a"], "b": r["b"], "relation": r["relation"], "level": r.get("level", "L1"), "ok": r.get("ok"),
                                      "both_correct": r.get("both_correct"), "changed": r.get("changed"), "kept": r.get("kept")} for r in pg["rows"]]
        out["pairs_mock_M2"] = mock["summary"]["pairs"]
        crit["対: 14 対全てに変わるべき・保つべき属性を事前に指定し（P6 は L2 の上限のイベント）、正解の経路で判定できる"] = len(exp["pairs"]) == 14 and \
            all((p.get("must_change") or p.get("must_keep")) for p in exp["pairs"]) and pg["n"] == 14
        out["pairs_gold_not_ok"] = [r for r in out["pairs_gold"]["rows"] if not r["ok"]]
        # --- L3: 既存の 30 件（正解の経路）
        l3 = {}
        for x in items:
            if x["l3"]:
                r = interp(x["gold"], x)
                l3[x["id"]] = SC15.score_l3(C15.l3_view([r], x["base"]), x["l3"])
        out["L3_gold_path"] = {"n": len(l3), "n_ok": sum(1 for v in l3.values() if v["ok"]), "fail_ids": [i for i, v in l3.items() if not v["ok"]]}
        crit["L3: 既存の 30 件の期待を保ち、正解の経路で判定する"] = len(l3) == 30
        # --- L3 の対照（事前の記録が要る意味）と L4（3 経路）
        tasks4 = []
        for x in items:
            if x["l4"]:
                mp = mock["per"][x["id"]]
                tasks4 += [(x["id"], "expected_interpretation", x["gold"]), (x["id"], "saved_response_mock", mp.get("evidence") if mp["scorable"] else []), (x["id"], "empty_evidence", [])]
        with Pool(a.procs) as pool:
            r3 = pool.map(_l3c_task, [c["id"] for c in DG.L3C16], chunksize=1)
            r4 = pool.map(_l4_task16, tasks4, chunksize=1)
        l3c = {}
        for cid, views, sec in r3:
            c = next(x for x in DG.L3C16 if x["id"] == cid)
            chk = {ph: check_view(views[i], c["expect"][ph]) for i, ph in enumerate(("before", "current", "next")) if i < len(views)}
            l3c[cid] = {"item_id": c["item_id"], "meaning": c["meaning"], "prior_note": c["prior_note"], "views": views, "checks": chk,
                        "ok": all(all(v for v in d.values()) for d in chk.values()) and len(views) == 3, "sec": sec}
        out["L3_controls"] = {cid: {k: v for k, v in d.items() if k != "views"} for cid, d in l3c.items()}
        out["L3_controls_note"] = ("人工の事前状態（prior）は公開の文脈と矛盾しない内容で作り、実際の公開の履歴とは分けて保存する（抽出の入力には使わない）。"
                                   "前＝事前の発話の巡、当巡＝対象の発話の巡、次巡＝新しい証拠のない巡（『この案を見ました。』・根拠なし）。追加の LLM の送信なし")
        crit["L3 の対照: 一時の優先・持続・取り下げ・訂正の 4 件で、前・当巡・新しい証拠のない次巡の有効な希望・比較・達成条件・実際の重みを確かめる"] = len(l3c) == 4 and all(len(d["views"]) == 3 for d in l3c.values())
        l4 = {}
        for did, path, r in r4:
            l4.setdefault(did, {})[path] = r
        for did, v in l4.items():
            g, m, e = v["expected_interpretation"], v["saved_response_mock"], v["empty_evidence"]
            v["compare"] = {"same_candidate_set": len({g["candidates"]["set_hash"], m["candidates"]["set_hash"], e["candidates"]["set_hash"]}) == 1,
                            "mock_same_choice_as_expected": m["ops_text"] == g["ops_text"], "empty_same_choice_as_expected": e["ops_text"] == g["ops_text"],
                            "mock_same_weights_as_expected": m["weights_B"] == g["weights_B"], "empty_same_weights_as_expected": e["weights_B"] == g["weights_B"],
                            "empty_rule_fill_records": len(e["record_changes_round1"]), "mock_class": mock["per"][did]["class"]}
        out["L4"] = {did: {"compare": v["compare"], **{p: {k: v[p][k] for k in ("candidates", "weights_B", "ops_text", "features", "conditions_at_choice", "record_changes_round1", "n_evidence_given")}
                                                         for p in ("expected_interpretation", "saved_response_mock", "empty_evidence")}} for did, v in l4.items()}
        out["L4_note"] = L4_HISTORY_NOTE + "。方式 B・候補集合 CS0・尺度 S0（E13_base の既定）に固定。代表例・候補・閾値は選び直していない。選択が変わらない代表例も残す"
        crit["L4: 代表例 5 件（D15-01・09・23・30・36）を、方式 B・同じ履歴・同じ候補集合で、期待の解釈・保存した応答（模擬）・空の根拠の 3 経路で比べ、候補集合・記録・重み・選んだ編集・物理量をたどれる"] = \
            sorted(l4) == ["D15-01", "D15-09", "D15-23", "D15-30", "D15-36"] and all(v["compare"]["same_candidate_set"] for v in l4.values()) \
            and all(all(v[p]["features"] is not None for p in ("expected_interpretation", "saved_response_mock", "empty_evidence")) for v in l4.values())
        res_ = head("V16-2", "levels（L1〜L4・対・事前の記録の対照。送信 0 回）", results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                    note="正解の経路は変換器・記録・選択の確認（正しい構造化出力を与えた時）で、LLM の抽出性能ではない。模擬の値も抽出性能ではない。期待と食い違った件は直さずに残す")
        u.save("v2/v2_levels.json", res_)
        u.save_eval("v2/v2_levels_detail.json", {"l2_gold": {i: {k: v for k, v in d.items() if k != "events"} for i, d in gper.items()}, "l3": l3, "l3_controls_views": {cid: d["views"] for cid, d in l3c.items()},
                                                 "l4_full": l4, "pairs_gold": pg})
        u.criteria = crit
        u.findings = [f"L2 正解の経路: 必要 {out['L2_gold_path']['requires_events']['final_ok']}/{out['L2_gold_path']['requires_events']['n']}・禁止だけ {out['L2_gold_path']['forbid_only']['final_ok']}/{out['L2_gold_path']['forbid_only']['n']}",
                      f"対（正解の経路） {pg['n_ok']}/{pg['n']}", f"L3 正解の経路 {out['L3_gold_path']['n_ok']}/{out['L3_gold_path']['n']}",
                      "L3 の対照: " + ", ".join(f"{cid}={'OK' if d['ok'] else 'NG'}" for cid, d in l3c.items()),
                      "L4: " + ", ".join(f"{d}: 模擬{'同' if v['compare']['mock_same_choice_as_expected'] else '異'}・空{'同' if v['compare']['empty_same_choice_as_expected'] else '異'}" for d, v in sorted(l4.items()))]
        u.unverified = ["実LLM の応答での L1〜L4（未送信）"]
    show(crit)
    print(json.dumps({k: out[k] for k in ("L2_gold_path", "pairs_gold", "L3_gold_path")}, ensure_ascii=False, default=str)[:3000])
    print(json.dumps(out["L3_controls"], ensure_ascii=False, default=str)[:2500])
    print(json.dumps({d: v["compare"] for d, v in out["L4"].items()}, ensure_ascii=False))


# ==================================================================================== V16-5: U10（生の走査・既知の一致の確認・区分ごとの負例と正常例・書いた後の再走査）
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402

RUN15 = OUT15 / "runs" / "pw-v15-20261221a"
REGISTRY = PROT / "u10_known_matches_v16.json"
DOCS16 = ("doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md",
          "doc/research/spatial_consensus/experiments.md", "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md", "doc/thesis_draft/sc_ch5_evaluation_method.md",
          "doc/thesis_draft/sc_ch6_discussion.md")
V15_SEND = HERE / "spatial_step2_pw_v15_send.py"


def v16_code_files():
    return sorted((HERE.parent / "plaza_backend" / "consensus_w16").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v16*.py")) + [HERE.parent / "tests" / "test_spatial_step2_pw_w16.py"]


def build_registry(mk_):
    """既知の一致の登録（一度だけ書く）。v15 の検査記録（評価側の詳細）に残った一致のうち、今の生の走査で同じ位置・同じ目印の番号にあり、
    開始時からファイルが変わっていないものだけ。v15 の送信の準備のスクリプトのコードの一致（v15 の検査記録の 2 か所）も同じ。目印の文字列は登録しない。"""
    ss = V.load(PROT / "start_state_pw_v16.json")
    det = V.load(RUN15 / "evaluator_only/u10/u10_v15_detail.json")
    recorded = {(h["path"], h["where"], h["marker_index"]) for h in det["hits"]}
    raw15 = U16.raw_scan(RUN15, mk_, exclude_parts=("evaluator_only",))
    reg_m = []
    for h in raw15["hits"]:
        k = (h["path"], h["where"], h["marker_index"])
        relp = str((RUN15 / h["path"]).relative_to(ROOT))
        if k in recorded and ss["input_sha256"].get(relp) == h["file_sha256"]:
            reg_m.append({"path": h["path"], "where": h["where"], "marker_index": h["marker_index"], "file_sha256": h["file_sha256"], "value_sha256": h["value_sha256"],
                          "root": str(RUN15.relative_to(ROOT)), "source": "v15 の検査記録（evaluator_only/u10/u10_v15_detail.json）に残った一致。v15 の結果書 §3: V15-3 の古い出力の判定名の説明の語"})
    _, ch15, _ = U16.code_scan([V15_SEND])
    relv = str(V15_SEND.relative_to(ROOT))
    reg_c = [dict(h, source="v15 の検査記録（u10_v15.rerun3.json の code_string_hits 2・PH15-14: 送信の準備のスクリプトの失敗区分の名と秘密情報の検出語）")
             for h in ch15 if ss["code_sha256"].get(relv) == h["file_sha256"]]
    reg = {"version": U16.U10_16_VERSION, "rule": "登録と全て（パス・位置・目印の番号・ファイルのハッシュ・位置の値のハッシュ／コードは ファイル・行・検出語の番号・ファイルと行のハッシュ）が一致する検出だけを既知とする。"
                                                   "ファイル全体・文字列の一律の除外はしない。目印の文字列は登録しない",
           "markers_note": "目印の番号は analysis/spatial_step2_pw_v16.py の markers() の順（v15 の markers() の後ろに 1 つ足した。v15 の番号と同じ）",
           "marker_matches": reg_m, "code_matches": reg_c, "n_v15_recorded_unique": len(recorded), "created_at": now()}
    return reg


def cmd_u10(a):
    with Unit("V16-5_u10", files=FILES + (U16.__file__,), impl_files=(IMPL + "u10_16.py", "python-backend/analysis/spatial_step2_pw_v16.py"),
              implemented="u10_16（生の走査と判断の分離・既知の一致の登録と照合・コードの走査・区分ごとの負例と正常例）") as u:
        t0 = time.time()
        mk_ = markers()
        crit, out = {}, {}
        neg = U10.negative_selftest(mk_)
        if REGISTRY.exists():
            reg = V.load(REGISTRY)
            reg_how = "exists"
        else:
            reg = build_registry(mk_)
            REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            reg_how = "new"
        # --- 生の走査
        r16 = U16.raw_scan(RUN16, mk_, exclude_parts=("evaluator_only",))
        docs = [ROOT / p_ for p_ in DOCS16 if (ROOT / p_).exists()]
        r16d = U16.raw_scan(OUT16, mk_, exclude_parts=("evaluator_only", "runs"), extra_files=docs)
        r15 = U16.raw_scan(RUN15, mk_, exclude_parts=("evaluator_only",))
        inp = V.load(PROT / "diag16_inputs.json")
        pl = V.load(PROT / "diag16_plan.json")
        calls = SD.build_calls16(inp, pl, {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)
        ev_words = ["read" + "ings", "\"gold\"", "expect" + "_id", "EXP" + "15-", "EXP" + "16-", "must" + "_change", "should" + "_keep", "diag16" + "_expected", "evaluator" + "_only"]
        body_hits = {c["call_key"]: sorted(U10.scan_text(json.dumps(c["request"], ensure_ascii=False), mk_)) for c in calls}
        body_ev = {c["call_key"]: [i for i, w in enumerate(ev_words) if w in json.dumps(c["request"], ensure_ascii=False)] for c in calls}
        names, chits, net = U16.code_scan(v16_code_files() + [V15_SEND])
        raw = {"run_id": RUN_ID, "kind": "u10_raw_scan（生の走査。目印の文字列は含めない。判断は u10_adjudication）", "saved_at": now(), "n_markers": len(mk_),
               "v16_run": {k: r16[k] for k in ("n_files_scanned", "n_hits", "files_with_hits", "excluded_parts")} | {"hits": r16["hits"]},
               "v16_protocol_results_docs": {k: r16d[k] for k in ("n_files_scanned", "n_hits", "excluded_parts")} | {"files_with_hits": [rel_root(x) for x in r16d["files_with_hits"]], "hits": [dict(h, path=rel_root(h["path"])) for h in r16d["hits"]]},
               "v15_run": {k: r15[k] for k in ("n_files_scanned", "n_hits", "files_with_hits", "excluded_parts")} | {"hits": r15["hits"]},
               "final_send_bodies": {"n": len(calls), "n_with_marker": sum(1 for v in body_hits.values() if v), "n_with_evaluator_words": sum(1 for v in body_ev.values() if v),
                                     "request_sha256_list_sha": SD.sha_obj([c["request_sha256"] for c in calls])},
               "code": {"files": names, "hits": chits, "network_imports": {k: len(v) for k, v in net.items()}}}
        p_raw = u.save("verification/u10_raw_scan.json", raw)
        # --- 判断
        adj16 = U16.adjudicate(r16["hits"], [])
        adj16d = U16.adjudicate(r16d["hits"], [])
        adj15 = U16.adjudicate(r15["hits"], reg["marker_matches"])
        adjc = U16.adjudicate_code(chits, reg["code_matches"])
        env_pat = re.compile("|".join([r"os\." + r"environ\[[\"'](?!PLAZA_)", r"getenv\([\"'](?!PLAZA_)", "load_" + "dotenv", r"[\"']\." + r"env[\"']"]))
        reads_env = [f_.name for f_ in v16_code_files() if f_.exists() and env_pat.search(f_.read_text(encoding="utf-8"))]
        led = ROOT / "python-backend/data/api_ledger.jsonl"
        st0 = V.load(PROT / "start_state_pw_v16.json")
        # --- 区分ごとの負例と正常例
        s1 = RUN16 / "send_fake" / "S1_mixed"
        samples = {"send_body": ("request.json", json.dumps(calls[0]["request"], ensure_ascii=False)),
                   "input_source": ("diag16_inputs.json", (PROT / "diag16_inputs.json").read_text(encoding="utf-8")),
                   "saved_response": ("responses.jsonl", (s1 / "responses.jsonl").read_text(encoding="utf-8").splitlines()[0] + "\n"),
                   "progress": ("progress.json", PROGRESS.read_text(encoding="utf-8")),
                   "exception": ("error.json", json.dumps({"unit": "V16-x", "error": "ReconcileStop: ledger rows without budget attempt"}, ensure_ascii=False)),
                   "resume_record": ("RESUME.md", (RUN16 / "RESUME.md").read_text(encoding="utf-8")),
                   "check_record": ("v4_send_fake.json", (RUN16 / "v4" / "v4_send_fake.json").read_text(encoding="utf-8"))}
        cat = U16.category_selftest(mk_, samples)
        # 事後変更 PH16-6: 最初の u10（u10_adjudication.json）で、単体テストの模擬台帳（一時ディレクトリ）の読み込みが許す一覧から漏れて不合格。一覧にテストを足し、
        # 代わりに「送信の準備のスクリプトの外で、実際の送信口（承認つきの送信口・OpenAI の客体）を作らない」ことを確かめる
        allowed_net = {"spatial_step2_pw_v16_send.py", "spatial_step2_pw_v16.py", "spatial_step2_pw_v15_send.py", "test_spatial_step2_pw_w16.py"}
        real_tr = re.compile("|".join(["ApprovalGated" + "ChatTransport", r"\bOpen" + r"AI\(", r"llm_client\.(?:chat|complete|create_client)\("]))
        real_tr_files = [f_.name for f_ in v16_code_files() if f_.exists() and f_.name != "spatial_step2_pw_v16_send.py" and real_tr.search(f_.read_text(encoding="utf-8"))]
        crit["負例で走査が止まる（u10_15 の 10 形式を全て検出・目印のない対照は検出しない）"] = neg["ok"]
        crit["区分ごとの負例は検出し、正常例は検出しない（送信本文・入力の材料・保存した応答・進捗・例外・再開の記録・検査記録）"] = cat["ok"]
        crit["v16 の出力・進捗・再開の記述・検査記録・偽の送信の記録（評価側の保存先を除く）に目印がない（未知の一致 0）"] = not adj16["unknown"]
        crit["v16 の条件書・公開の入力・結果書・編集した正本と修論に目印がない"] = not adj16d["unknown"]
        crit["最終の送信本文（60 件）に目印・評価側の語がない"] = raw["final_send_bodies"]["n_with_marker"] == 0 and raw["final_send_bodies"]["n_with_evaluator_words"] == 0
        crit["v15 の出力の一致は全て既知（登録と内容・位置・ファイルのハッシュが一致）で、未知の一致がない。古いファイルは移動・変更していない"] = not adj15["unknown"] and not adj15["registry_unmatched"] and len(adj15["known"]) == len(reg["marker_matches"]) > 0
        crit["コードの一致は v15 の送信の準備のスクリプトの既知の 2 か所だけ（v16 のコードに一致なし）"] = not adjc["unknown"] and len(adjc["known"]) == len(reg["code_matches"]) == 2
        crit["v16 のコードは dotenv のファイル・鍵の環境変数を読まない"] = not reads_env
        crit["LLM・通信のモジュールを読み込むのは v16 の送信の準備のスクリプトと、模擬台帳だけを使う v16 の入口・単体テスト（v15 の送信の準備のスクリプトは走査で読むだけ）"] = set(net) <= allowed_net
        crit["事後追加 PH16-6: v16 の送信の準備のスクリプトの外で、実際の送信口（承認つきの送信口・OpenAI の客体・llm_client の送信の関数）を作らない"] = not real_tr_files
        crit["API の台帳が開始時と同じ（送信 0 回）"] = V.file_sha(led) == st0["ledger"]["sha256"] and sum(1 for _ in open(led, "rb")) == st0["ledger"]["rows"]
        adj = {"run_id": RUN_ID, "kind": "u10_adjudication（生の走査に対する判断。件数・位置・安全な識別子だけ）", "saved_at": now(), "raw_scan": rel_root(p_raw), "registry": rel_root(REGISTRY), "registry_how": reg_how,
               "negative_selftest": {"ok": neg["ok"], "n_forms": neg["n_forms"]}, "category_selftest": cat,
               "v16_run": {"known": len(adj16["known"]), "unknown": adj16["unknown"]}, "v16_docs": {"known": len(adj16d["known"]), "unknown": adj16d["unknown"]},
               "v15_run": {"known": adj15["known"], "unknown": adj15["unknown"], "registry_unmatched": adj15["registry_unmatched"]},
               "code": {"known": adjc["known"], "unknown": adjc["unknown"], "files_reading_env_or_dotenv": reads_env, "network_imports": {k: v for k, v in net.items()}, "real_transport_outside_send_script": real_tr_files},
               "kept_records": {"v15_final_scan_all_clear": V.load(RUN15 / "verification/u10_v15.rerun3.json")["all_clear"], "v15_final_scan_file": "v15/runs/pw-v15-20261221a/verification/u10_v15.rerun3.json（変えていない）",
                                "v14_PH18": "v14 の PH-18 の記録（v14 の事後変更記録）は変えていない"},
               "criteria": crit, "go_no_go": "go（U10 の条件は満たす。実送信の承認とは別）" if all(crit.values()) else "no-go（未知の一致・条件の不成立あり。送信の前に止める）"}
        p_adj = u.save("verification/u10_adjudication.json", adj)
        detail = {"markers": mk_, "v16_hits": r16["hits"] + r16d["hits"], "v15_hits": r15["hits"], "body_hits": {k: v for k, v in body_hits.items() if v}, "body_ev": {k: v for k, v in body_ev.items() if v}}
        u.save_eval("u10/u10_v16_detail.json", detail)
        # --- 検査記録を書いた後の再走査（結果を保存する）
        r16b = U16.raw_scan(RUN16, mk_, exclude_parts=("evaluator_only",))
        adj16b = U16.adjudicate(r16b["hits"], [])
        resc = {"run_id": RUN_ID, "kind": "u10_rescan_after_write（検査記録を書いた後の再走査）", "saved_at": now(), "after": [rel_root(p_raw), rel_root(p_adj)],
                "n_files_scanned": r16b["n_files_scanned"], "n_hits": r16b["n_hits"], "unknown": adj16b["unknown"], "ok": not adj16b["unknown"]}
        u.save("verification/u10_rescan_after_write.json", resc)
        crit["検査記録を書いた後の再走査でも目印がない（結果を保存）"] = resc["ok"]
        u.criteria = crit
        u.findings = [f"v16: 走査 {r16['n_files_scanned']} ファイル・検出 {r16['n_hits']}／正本など {r16d['n_files_scanned']} ファイル・検出 {r16d['n_hits']}",
                      f"v15: 検出 {r15['n_hits']}（既知 {len(adj15['known'])}・未知 {len(adj15['unknown'])}）／コード: 既知 {len(adjc['known'])}・未知 {len(adjc['unknown'])}",
                      f"判断: {adj['go_no_go']}"]
    show(crit)
    print(json.dumps({"v16": r16["n_hits"], "docs": r16d["n_hits"], "v15": [r15["n_hits"], len(adj15["known"]), adj15["unknown"]], "code": [len(adjc["known"]), adjc["unknown"]], "cat": cat}, ensure_ascii=False)[:1500])


# ==================================================================================== V16-7: 終了時の照合・最終の manifest
RESULTS_DOC = "doc/research/spatial_consensus/step2_v2/pref_weights/v16/results_v16_2026-12-21.md"
TEST_SUITES = ("w16", "w15", "w14", "w13", "w13h2", "w12", "w11", "w10", "w10_move", "w10_surface")


def _links16(md_path):
    """v15 の _links と同じ判定（相対リンクの先のファイルと、md の id・見出しのアンカー）。"""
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
            import unicodedata
            heads = {re.sub(r"[^\w\- ]", "", unicodedata.normalize("NFKC", h).lower()).strip().replace(" ", "-") for h in re.findall(r"^#+\s+(.*)$", t2, re.M)}
            if anchor.lower() not in heads:
                bad.append(tgt)
    return {"n_links": len(re.findall(r"\]\(([^)\s]+)\)", txt)), "broken": bad}


def _run_tests():
    import subprocess
    out = {}
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    for t in TEST_SUITES:
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env)
        txt = r.stdout + r.stderr
        m = re.search(r"Ran (\d+) tests?", txt)
        sk = re.search(r"skipped=(\d+)", txt)
        out[t] = {"ran": int(m.group(1)) if m else None, "ok": r.returncode == 0 and "\nOK" in txt, "skipped": int(sk.group(1)) if sk else 0, "returncode": r.returncode}
    return out


def final_u10(mk_, reg):
    """終了時の U10 の走査（v16 の run・条件書と結果書・編集した正本と修論・v15 の条件書と結果書・v15 の run・コード）。生の走査と判断を返す（目印の文字列は返さない）。"""
    docs = [ROOT / p_ for p_ in DOCS16 if (ROOT / p_).exists()]
    s_run = U16.raw_scan(RUN16, mk_, exclude_parts=("evaluator_only",))
    s_docs = U16.raw_scan(OUT16, mk_, exclude_parts=("evaluator_only", "runs"), extra_files=docs)
    s_v15docs = U16.raw_scan(OUT15, mk_, exclude_parts=("evaluator_only", "runs"))
    s_v15run = U16.raw_scan(RUN15, mk_, exclude_parts=("evaluator_only",))
    names, chits, net = U16.code_scan(v16_code_files() + [V15_SEND])
    adj = {"v16_run": U16.adjudicate(s_run["hits"], []), "v16_docs_and_edited_docs": U16.adjudicate(s_docs["hits"], []), "v15_protocol_and_results": U16.adjudicate(s_v15docs["hits"], []),
           "v15_run": U16.adjudicate(s_v15run["hits"], reg["marker_matches"]), "code": U16.adjudicate_code(chits, reg["code_matches"])}
    raw = {"v16_run": s_run, "v16_docs_and_edited_docs": s_docs, "v15_protocol_and_results": s_v15docs, "v15_run": s_v15run}
    summ = {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "excluded_parts": v["excluded_parts"]} for k, v in raw.items()}
    summ["code"] = {"files": names, "n_hits": len(chits)}
    verdict = {k: {"known": len(v["known"]), "unknown": v["unknown"]} | ({"registry_unmatched": v["registry_unmatched"]} if "registry_unmatched" in v else {}) for k, v in adj.items()}
    ok = all(not v["unknown"] for v in adj.values()) and not adj["v15_run"]["registry_unmatched"]
    return summ, verdict, ok, raw, chits


def cmd_endcheck(a):
    import subprocess
    progress_update("V16-7_docs", "done", outputs=[{"path": RESULTS_DOC}] + [{"path": p_} for p_ in DOCS16], running=None, error=None,
                    resume={"position": "完了（文書の編集）。直す時は文書を編集し、endcheck と manifest をやり直す", "command": "（文書の編集）"},
                    changed_files=[RESULTS_DOC] + list(DOCS16))
    with Unit("V16-7_verify", files=FILES + (U16.__file__,), impl_files=("python-backend/analysis/spatial_step2_pw_v16.py",),
              implemented="終了時の照合（開始時のコード・入力・台帳・v14／v15 の manifest・v15 の progress・リンク・回帰・U10 の最終走査・git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v16.json")
        sha = lambda rel_: V.file_sha(ROOT / rel_) if (ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = sorted(p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h))
        lp = Path(ss["ledger"]["path"])
        lp = lp if lp.is_absolute() else ROOT / lp
        led = {"rows_start": ss["ledger"]["rows"], "rows_now": sum(1 for _ in open(lp, "rb")), "sha_start16": ss["ledger"]["sha256"][:16], "sha_now16": V.file_sha(lp)[:16]}
        led["unchanged"] = led["rows_start"] == led["rows_now"] and V.file_sha(lp) == ss["ledger"]["sha256"]
        mv = {}
        for key in ("v15_manifest_vs_results", "v14_manifest_vs_results"):
            r = ss[key]
            mp_ = ROOT / r["manifest"] if not Path(r["manifest"]).is_absolute() else Path(r["manifest"])
            mv[key] = {"manifest_same_as_start": V.file_sha(mp_) == r["manifest_sha256"]}
        v15prog = str((RUN15 / "progress.json").relative_to(ROOT))
        v15_progress_same = ss["input_sha256"].get(v15prog) == sha(v15prog)
        links = {d: _links16(d) for d in DOCS16 + (RESULTS_DOC,)}
        broken = {d: v["broken"] for d, v in links.items() if v.get("broken")}
        tests = _run_tests()
        mk_ = markers()
        reg = V.load(REGISTRY)
        summ, verdict, u10ok, raw, chits = final_u10(mk_, reg)
        new_files = sorted([p for r_ in (HERE.parent / "plaza_backend/consensus_w16", OUT16) for p in r_.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
                           + [p for p in v16_code_files() if p.exists() and "consensus_w16" not in str(p)])
        rels = [str(p.relative_to(ROOT)) for p in new_files]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=ROOT).stdout.split()
        big = [r_ for r_, p in zip(rels, new_files) if p.stat().st_size > 5_000_000]
        n_code, n_in = len(ss["code_sha256"]), len(ss["input_sha256"])
        crit = {f"開始時にあった v15 以前のコード（{n_code} ファイル）が変わっていない": not code_changed,
                f"開始時にあった v15 以前の run・条件書・結果・凍結・事後変更記録（入力 {n_in} ファイル）が変わっていない": not input_changed,
                "v15 の progress.json が開始時と同じ（v15 の manifest も同じ）": v15_progress_same and mv["v15_manifest_vs_results"]["manifest_same_as_start"],
                "v14 の manifest が開始時と同じ": mv["v14_manifest_vs_results"]["manifest_same_as_start"],
                "実際の API 台帳が開始時と同じ（行数・ハッシュ。研究 API 0 回）": led["unchanged"],
                "編集した文書と結果書のリンク先が存在する": not broken,
                f"単体テスト（v16 と旧版 {len(TEST_SUITES) - 1} 本）が全て通る": all(t["ok"] for t in tests.values()),
                "U10 の最終の走査: 未知の一致がない（v16 の run・条件書・結果書・編集した正本と修論・v15 の条件書と結果書・コード）、v15 の run の一致は登録した既知の一致だけ": u10ok,
                "v16 の新しいファイルが git の除外に掛からない": not ign}
        res_ = head("V16-7", "endcheck（終了時の照合）", files=FILES + (U16.__file__,), results={
            "code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "ledger": led, "manifests": mv, "v15_progress_same": v15_progress_same,
            "links": {d: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d, v in links.items()}, "broken_links": broken, "tests": tests,
            "u10_final": {"scan": summ, "adjudication": verdict, "ok": u10ok, "registry": rel_root(REGISTRY)}, "git_ignored_new_files": ign, "large_files_over_5MB": big, "n_new_files": len(new_files)},
            criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
            note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含みうる。最終の manifest は manifest コマンドで最後に作る（この照合の後）")
        p_end = u.save("verification/endcheck_v16.json", res_)
        if any(v["n_hits"] for k, v in summ.items() if k != "code"):
            u.save_eval("u10/u10_final_detail.json", {"markers": mk_, "hits": {k: v["hits"] for k, v in raw.items()}, "code_hits": chits})
        s_after = U16.raw_scan(RUN16, mk_, exclude_parts=("evaluator_only",))
        a_after = U16.adjudicate(s_after["hits"], [])
        u.save("verification/u10_rescan_after_endcheck.json", {"run_id": RUN_ID, "kind": "u10_rescan_after_write（終了時の照合の記録を書いた後の再走査）", "saved_at": now(), "after": rel_root(p_end),
                                                               "n_files_scanned": s_after["n_files_scanned"], "n_hits": s_after["n_hits"], "unknown": a_after["unknown"], "ok": not a_after["unknown"]})
        crit["終了時の照合の記録を書いた後の再走査でも未知の一致がない（結果を保存）"] = not a_after["unknown"]
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳の変更なし {led['unchanged']}・壊れたリンク {sum(len(v) for v in broken.values())}・"
                      f"テスト {sum(t['ran'] or 0 for t in tests.values())} 件（全て通過 {all(t['ok'] for t in tests.values())}）・U10 {u10ok}・git の除外 {len(ign)}"]
    show(crit)
    print(json.dumps({"docs_changed": docs_changed, "broken": broken, "tests": tests, "u10": verdict, "ignored": ign, "big": big}, ensure_ascii=False)[:3000])


def cmd_manifest(a):
    """最終の manifest（最後に 1 回）。進捗・再開の手引きを先に確定し、その後に manifest を書く。manifest は自分自身を含めない。
    manifest の後に書くのは U10 の再走査の記録 1 つだけ（manifest の written_after に名前を書き、ハッシュは含めない）。"""
    d = progress_load()
    not_done = [n for n in d["order"] if n != "V16-7_verify" and d["units"].get(n, {}).get("status") != "done"]
    if not_done:
        raise SystemExit(f"未完了の作業単位がある: {not_done}")
    after_name = "verification/u10_after_manifest.json"
    progress_update("V16-7_verify", "done", manifest={"path": f"runs/{RUN_ID}/manifest.json（同じ内容なら上書きしない・違えば *.rerunN.json）", "written_after": [f"runs/{RUN_ID}/{after_name}"],
                                                     "rule": "manifest は進捗・再開の手引き・結果書の確定の後に作る。manifest 自身と、その後の U10 の再走査の記録は含めない"},
                    resume={"position": "完了（最後の書き込みは manifest と、その後の U10 の再走査の記録）。作り直す時は endcheck → manifest の順", "command": next(u[3] for u in UNITS if u[0] == "V16-7_verify")})
    write_resume()
    roots = [HERE.parent / "plaza_backend/consensus_w16", OUT16]
    skip = lambda p: p.name.startswith("manifest") and p.parent == RUN16 or p.name in (".progress.lock", "fake_ledger.lock") or "__pycache__" in p.parts or p == RUN16 / after_name  # noqa: E731
    files = sorted([p for r_ in roots for p in r_.rglob("*") if p.is_file() and not skip(p)] + [p for p in v16_code_files() if p.exists() and "consensus_w16" not in str(p)]
                   + [ROOT / p_ for p_ in DOCS16 if (ROOT / p_).exists()])
    man = {"run_id": RUN_ID, "created_at": now(), "api_calls": 0, "n_files": len(files),
           "rule": "v16 で作った・変えたコード・条件・出力・文書（評価側の保存先はパスとハッシュだけ）。manifest 自身と written_after は含めない。空の .progress.lock・fake_ledger.lock は除く",
           "written_after": [f"runs/{RUN_ID}/{after_name}"],
           "files": [{"path": str(p.relative_to(ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
    mrel, mhow = save_result("manifest.json", man)
    mk_ = markers()
    s = U16.raw_scan(RUN16, mk_, exclude_parts=("evaluator_only",))
    adj_ = U16.adjudicate(s["hits"], [])
    rec = {"run_id": RUN_ID, "kind": "u10_rescan_after_write（最終の manifest の後の再走査）", "saved_at": now(), "after": mrel, "n_files_scanned": s["n_files_scanned"], "n_hits": s["n_hits"],
           "unknown": adj_["unknown"], "ok": not adj_["unknown"]}
    q = RUN16 / after_name
    if q.exists():
        q = q.with_name(f"{q.stem}.rerun{len(list(q.parent.glob('u10_after_manifest*.json')))}{q.suffix}")
    V.jdump(q, rec)
    print(mrel, mhow, len(files), "u10_after_manifest ok:", rec["ok"], q.name)


COMMANDS = {"init": cmd_init, "progress": cmd_progress, "v1": cmd_v1, "mock": cmd_mock, "v3": cmd_v3, "v2": cmd_v2, "u10": cmd_u10, "endcheck": cmd_endcheck, "manifest": cmd_manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--run", default=None, help="v3: 採点する run のディレクトリ（明示。最新のファイルを自動で選ばない）")
    ap.add_argument("--source", default=None, help="v3: 応答の出所（fake_transport・mock_constructed・real_llm）")
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
