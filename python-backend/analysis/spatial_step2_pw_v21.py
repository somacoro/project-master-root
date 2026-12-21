"""pw-dev-v21（入口）: 実 LLM 自然対話の予備実験・本比較に向けた局所修正・本人役の設計・統合・無送信の確認。
このスクリプトと、ここから読み込む v21 の分析スクリプトは研究 API を使わない（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない）。

  python analysis/spatial_step2_pw_v21.py init       … 進捗の初期化（作業単位・再開コマンド）
  python analysis/spatial_step2_pw_v21.py progress   … 進捗の表示
  python analysis/spatial_step2_pw_v21.py <cmd>      … 各作業単位（下の UNITS の再開コマンド。実体は spatial_step2_pw_v21_*.py）

v20 の入口（spatial_step2_pw_v20.py）からの変更（依頼【1】。v20 のコード・出力は変えない）:
  - 通常領域（evaluator_only/ 以外）へ書く前に、書く内容を目印で検査する（save_result・conditions・progress_update・dev_trial・posthoc_add）。一致があれば通常領域には書かず、
    内容を評価側の保存先（evaluator_only/blocked/）に置いて BoundaryBlocked で止める（保存の後に移すのではなく、保存の前に分ける）
  - 作業単位の実行中は標準出力・標準エラーを行ごとに検査する（StdoutGuard）。一致した行は出さず、件数だけを残す。例外の文も進捗に書く前に検査する
  - 条件を書く時のソースの写しは v21 のファイルだけにし、写しも検査する。v21 のコードには目印の文字列を置かない
    （目印は v20 までの定義を実行時に読み、v21 の評価側の資料は protocol/evaluator_only/ のファイルから読む。接頭辞は語を分けて組み立てる）。
    これにより、v20 の PH20-8（ソースの写しの中の一致を既知にする登録）を v21 の保存物には使わない
  - 条件を書く前に試した対照は protocol/dev_trials_v21.jsonl に残す（事前に固定した条件・事後の追加と区別する）
"""
import argparse
import datetime
import gzip
import hashlib
import io
import json
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20 as M20  # noqa: E402  読むだけ（共通の部品。v20 の保存先には書かない）

sys.argv = _ARGV
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402

V, K, KB = M20.V, M20.K, M20.KB
ROOT = V.ROOT
PW = M20.PW
OUT21, OUT20, OUT19 = PW / "v21", PW / "v20", PW / "v19"
PROT = OUT21 / "protocol"
EVAL_PROT = PROT / "evaluator_only"
RUN_ID = "pw-v21-20261222a"
RUN21 = OUT21 / "runs" / RUN_ID
EVAL_DIR = RUN21 / "evaluator_only"
PROGRESS = RUN21 / "progress.json"
PREREG = PROT / "prereg_v21.sha256"
POSTHOC = PROT / "posthoc_additions_v21.json"
DEVTRIALS = PROT / "dev_trials_v21.jsonl"
VOLATILE = M20.VOLATILE
PY = "PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python"
S = "analysis/spatial_step2_pw_v21.py"
V20_COMMIT = "1e8ff49ae48d911ec8e9ecf595aa638ee400019f"
TMP = Path(os.environ.get("PW21_TMP") or "/private/tmp/claude-501/s/738459931906/scratchpad/v21")
GROUP_DIR = "doc/ideal" + "_image/sakaiminami"
PERSONA_PROT = PROT / "persona_and_evaluator_only"          # 本人役の私的資料（本人役と評価側だけ。支援側・通常領域に出さない）
PRIVATE_PARTS = ("evaluator_only", "persona_and_evaluator_only")
UNITS = [
    ("V21-0_start", "開始状態・依頼の写し・v20 の終了後の訂正の区別・事前登録・進捗", [], "（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v21/protocol/v21_protocol.py; 同 write_prereg_v21.py"),
    ("V21-1_boundary", "情報境界と保存処理（PH20-5 の再生成の経路・保存の前の分離・標準出力ほかの走査・正常対照と違反対照）", ["V21-0_start"], f"{PY} {S} boundary"),
    ("V21-2_persona", "本人役の理想図・説明・必要条件（6 区分・研究用ゾーニング図・指示文・送信予定本文の整合）", ["V21-1_boundary"], f"{PY} {S} persona"),
    ("V21-3_records", "希望の記録と一時的な優先の局所修正（数量のない今回限りの要求・有効期間・数量の評価）", ["V21-1_boundary"], f"{PY} {S} records"),
    ("V21-3b_silent_repro", "（補足）数量のない今回限りの依頼が残らない経路の再現（修正を切った同じ入力。V21-3 の R1 は v20 の保存物に事象の数の欄がなく不合格）", ["V21-3_records"], f"{PY} {S} records_b"),
    ("V21-4_eval", "独立評価と共通の終了判定（受容・必要条件なし・欠測・FH の形式・D1〜D4 の該当）", ["V21-2_persona", "V21-3_records"], f"{PY} {S} evalchk"),
    ("V21-5_cs2", "候補集合 CS2 の妥当性と実際の支援処理への接続（実効尺度・追加形の適用・再開・評価の集合の対応）", ["V21-1_boundary"], f"{PY} {S} cs2"),
    ("V21-5b_fh_ops_form", "（補足）CS2 だけの候補の操作を FH の出力の形（追加に ID を書かない）で検証する（V21-5 の K5 は検査の側の操作の形の誤りで不合格）", ["V21-5_cs2"], f"{PY} {S} cs2_b"),
    ("V21-6_focus", "重点希望がある模擬対話での統合確認（発話から独立評価までの ID・基準案・状態・時系列の突合）", ["V21-3_records", "V21-4_eval", "V21-5_cs2"], f"{PY} {S} focus"),
    ("V21-6b_this_turn_expiry", "（補足）今回限りの優先が次の有効案の後に支援側・評価側の両方で消えることを、巡 2 にも試行がある対話で確かめる（V21-6 の F7 の後半は観察していなかった。PH21-6）", ["V21-6_focus"], f"{PY} {S} focus_b"),
    ("V21-7_send", "実行処理・偽通信・停止・再開（CS2 での FH・B の実処理、承認つきの実行処理と台帳照合への接続）", ["V21-2_persona", "V21-6_focus"], f"{PY} {S} send"),
    ("V21-7b_apply_reuse", "（補足）FH・I′ のモデルを変えたやり直しで、適用済みの提案の記録を再利用しないこと（実行条件の署名。PH21-7）", ["V21-7_send"], f"{PY} {S} send_b"),
    ("V21-8_plan", "実 LLM 自然対話の条件案・見積り（接続確認・予備実験・本比較を別々に）", ["V21-7_send"], f"{PY} {S} plan"),
    ("V21-9_docs", "方法・結果書、正本、研究管理用原稿の更新", ["V21-8_plan"], "（文書の編集）"),
    ("V21-10_verify", "終了時の照合・U10 の最終走査・最終の manifest", ["V21-9_docs"], f"{PY} {S} u10; {PY} {S} endcheck; {PY} {S} manifest（最後に 1 回）"),
]
FILES = (__file__,)


class BoundaryBlocked(Exception):
    """通常領域へ書こうとした内容に、評価側の情報との一致があった（書かずに止める）。"""


# ==================================================================================== 目印（戻り値を共通の記録に書かない）
def _eval_ids():
    """v21 の評価側の資料の識別値（protocol/evaluator_only/ のファイルから読む。コードには置かない）。"""
    out = []
    for p in sorted(list(EVAL_PROT.glob("*.json")) + list(PERSONA_PROT.glob("*.json"))):
        try:
            d = V.load(p)
        except Exception:  # noqa: BLE001
            continue
        out += [str(x) for x in (d.get("marker_ids") or [])] if isinstance(d, dict) else []
        out += [str(x) for x in (d.get("marker_texts") or [])] if isinstance(d, dict) else []
    return out


def group_descriptions():
    out = []
    for g in range(1, 8):
        p = ROOT / GROUP_DIR / f"group{g}.json"
        if p.exists():
            d = V.load(p)
            out += [t for t in (d.get("description"), d.get("concept")) if t and len(t) >= 12]
            out += [t for t in (x + "。" for x in (d.get("description") or "").split("。") if x) if len(t) >= 12]     # 文ごと（1 文だけの写しも検出する）
    return out


def markers(with_groups=True):
    """U10 の目印: v20 までの目印＋v18〜v20 の評価側の模擬の識別値＋v21 の接頭辞と評価側の資料の識別値＋1〜7 班の資料の説明文・見出し（本文そのもの）。"""
    old = M20.markers() + ["EV18" + "-", "private_image" + ":", "の私的資料" + "（模擬"] + [f"{p}-" + f"c{i}" for p in ("X", "Y") for i in (1, 2)]
    new = ["EXP" + "21-", "EV" + "21-"] + _eval_ids()
    return old + new + (group_descriptions() if with_groups else [])


PHRASE = "評価側の" + "条件"      # 説明の語（v15 からの目印の一つ）。条件の中身・識別値ではない


def hit_indexes(text, mk_=None, allow_phrase=False):
    mk_ = mk_ if mk_ is not None else markers()
    hs = U10.scan_text(text, mk_)
    if allow_phrase and PHRASE in mk_:
        hs = hs - {mk_.index(PHRASE)}
    return sorted(hs)


# ==================================================================================== 共通
def prereg_sha():
    return PREREG.read_text(encoding="utf-8").split()[0] if PREREG.exists() else None


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


file_sha16 = M20.file_sha16
sig16 = M20.sig16
loaded_versions = M20.loaded_versions
versions_changed = M20.versions_changed
rel_root = M20.rel_root
_strip = M20._strip


def version_key(analysis_files=()):
    pk = HERE.parent / "plaza_backend"
    out = {f"impl{n}": V._dir_sha(pk / f"consensus_w{n}") for n in (21, 20, 19, 18, 17, 16, 15, 14, 13) if (pk / f"consensus_w{n}").exists()}
    out["deps"] = {d: V._dir_sha(pk / d) for d in ("consensus_w12", "consensus_w10", "consensus_w5", "consensus_pub")}
    out["analysis"] = {Path(f).name: file_sha16(f) for f in analysis_files}
    out["prereg"] = (prereg_sha() or "")[:16]
    return out


def _incident(kind, where, hits, body=None):
    """境界の検査で止めた記録。通常領域には件数だけ（progress の boundary_incidents）。内容は評価側の保存先。"""
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    with open(EVAL_DIR / "boundary_incidents.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": now(), "kind": kind, "where": where, "marker_indexes": hits, "body": body}, ensure_ascii=False, default=str) + "\n")
    INCIDENTS.append({"kind": kind, "where": where, "n_markers": len(hits)})


INCIDENTS = []


def check_normal(text, kind, where, body=None, allow_phrase=False):
    """通常領域へ書く前の検査。一致があれば記録して BoundaryBlocked。"""
    hs = hit_indexes(text, allow_phrase=allow_phrase)
    if hs:
        _incident(kind, where, hs, body if body is not None else text)
        raise BoundaryBlocked(f"{kind}: {where} に評価側の情報との一致 {len(hs)} 種（通常領域には書かない。内容は評価側の保存先の boundary_incidents）")


def _dump_blocked(rel, obj):
    q = EVAL_DIR / "blocked" / rel
    n = 0
    while q.exists():
        n += 1
        q = (EVAL_DIR / "blocked" / rel).with_name(f"{Path(rel).stem}.blocked{n}{Path(rel).suffix}")
    V.jdump(q, obj)
    return q


def save_result(rel, obj, allow_phrase=False):
    """確定した出力は上書きしない（内容が違えば *.rerunN.json）。通常領域（evaluator_only/ 以外）は書く前に検査し、一致があれば評価側の保存先に置いて止める。"""
    p = RUN21 / rel
    normal = not any(x in Path(rel).parts for x in PRIVATE_PARTS)
    if normal:
        txt = json.dumps(obj, ensure_ascii=False, default=str)
        hs = hit_indexes(txt, allow_phrase=allow_phrase)
        if hs:
            q = _dump_blocked(rel, obj)
            _incident("save_result", rel, hs, {"moved_to": rel_root(q)})
            raise BoundaryBlocked(f"save_result: {rel} に評価側の情報との一致 {len(hs)} 種（通常領域には書かず、evaluator_only/blocked/ に置いた）")
    canon = lambda x: json.dumps(_strip(json.loads(json.dumps(x, ensure_ascii=False, default=str))), ensure_ascii=False, sort_keys=True)  # noqa: E731
    if not p.exists():
        V.jdump(p, obj)
        return str(p.relative_to(RUN21)), "new"
    if canon(V.load(p)) == canon(obj):
        return str(p.relative_to(RUN21)), "same_as_saved"
    n = 1
    while True:
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
        if not q.exists():
            V.jdump(q, obj)
            return str(q.relative_to(RUN21)), "saved_as_rerun"
        if canon(V.load(q)) == canon(obj):
            return str(q.relative_to(RUN21)), "same_as_saved"
        n += 1


def latest(rel):
    """確定した出力の最新（番号の最も大きい rerun）。"""
    p = RUN21 / rel
    c = [p] + sorted(p.parent.glob(f"{p.stem}.rerun*{p.suffix}"), key=lambda q: int(q.stem.rsplit("rerun", 1)[1]))
    c = [q for q in c if q.exists()]
    return c[-1] if c else None


def write_once(p, obj, normal=True):
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    if normal and not any(x in Path(p).parts for x in PRIVATE_PARTS):
        check_normal(body, "write_once", rel_root(p))
    if Path(p).exists():
        if Path(p).read_text(encoding="utf-8") == body:
            return "same"
        raise SystemExit(f"{p} は既にあり内容が違う（条件の固定ファイルは上書きしない。版を分けること）")
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(body, encoding="utf-8")
    return "new"


def unit_source_files(extra=()):
    """条件を書く時に写しを残すファイル: 読み込まれている v21 の分析スクリプトと consensus_w21 の実装、と extra。v20 以前のファイルは写さない（コミット済みで、ハッシュは version_key に残る）。"""
    out = set(Path(x) for x in extra)
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f and (name.startswith("spatial_step2_pw_v21") or name.startswith("plaza_backend.consensus_w21") or (name == "__main__" and "pw_v21" in f)) and f.endswith(".py"):
            out.add(Path(f))
    pk = HERE.parent / "plaza_backend/consensus_w21"
    if pk.exists():
        out |= set(pk.glob("*.py"))
    return sorted(out)


def snapshot_sources(p, files):
    texts = {}
    for f in files:
        f = Path(f)
        texts[rel_root(f)] = f.read_text(encoding="utf-8")
    for k, t in texts.items():
        check_normal(t, "source_snapshot", k, body={"file": k})          # v21 のコードに目印の文字列を置かない（置いてあれば写しを書かずに止める）
    if p.exists():
        old = json.load(gzip.open(p, "rt", encoding="utf-8"))
        return {"path": rel_root(p), "status": "kept", "same_now": {k: old.get(k) == v for k, v in texts.items()}}
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt", encoding="utf-8") as g:
        json.dump(texts, g, ensure_ascii=False)
    return {"path": rel_root(p), "status": "new", "sha16": {k: hashlib.sha256(v.encode("utf-8")).hexdigest()[:16] for k, v in texts.items()}}


def conditions(unit, obj, extra_sources=()):
    """作業単位の条件（目的・対象・分母・期待・判断基準・実行版）を、確認結果を見る前に一度だけ書く。protocol/conditions/<unit>.json。既にあれば同じ内容かを確かめる（時刻・版の欄は除く）。"""
    p = PROT / "conditions" / f"{unit}.json"
    body = json.loads(json.dumps(dict(obj, unit=unit), ensure_ascii=False, default=str))
    check_normal(json.dumps(body, ensure_ascii=False), "conditions", f"{unit}.json")
    if p.exists():
        old = V.load(p)
        if {k: v for k, v in old.items() if k not in ("recorded_at", "sources", "version_key_at_fix")} != body:
            raise SystemExit(f"{p} は既にあり内容が違う（条件は結果を見る前に一度だけ書く。足す時は posthoc_additions_v21.json）")
        return p
    p.parent.mkdir(parents=True, exist_ok=True)
    src = snapshot_sources(PROT / "conditions" / f"{unit}.sources.json.gz", unit_source_files(extra_sources))
    V.jdump(p, dict(body, recorded_at=now(), sources={"snapshot": src["path"], "sha16": src.get("sha16")}, version_key_at_fix=version_key(unit_source_files(extra_sources))))
    return p


def conditions_exist(unit):
    return (PROT / "conditions" / f"{unit}.json").exists()


def dev_trial(unit, what, result, note=None):
    """条件を書く前に試した対照（開発中の試し）の記録。事前に固定した条件・事後の追加と区別する。"""
    row = {"at": now(), "unit": unit, "before_conditions": not conditions_exist(unit), "what": what, "result": result, "note": note}
    line = json.dumps(row, ensure_ascii=False, default=str)
    check_normal(line, "dev_trial", unit)
    DEVTRIALS.parent.mkdir(parents=True, exist_ok=True)
    with open(DEVTRIALS, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return row


def posthoc_add(entry):
    d = V.load(POSTHOC) if POSTHOC.exists() else {"version": "posthoc-pw-v21", "rule": "事前登録（prereg_v21.json）と作業単位の条件（protocol/conditions/）の後に足した確認・修正。事前の判定の結果は元の出力に残し、合格に数え直さない", "items": []}
    if any(x["id"] == entry["id"] for x in d["items"]):
        return "exists"
    check_normal(json.dumps(entry, ensure_ascii=False, default=str), "posthoc", entry["id"])
    d["items"].append(dict(entry, recorded_at=now()))
    V.jdump(POSTHOC, d)
    return "added"


def progress_load():
    if PROGRESS.exists():
        return V.load(PROGRESS)
    return {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "order": [u[0] for u in UNITS],
            "note": "status は todo・running・done・failed・held。findings・unverified・handoff は件数・状態・安全な識別子だけ（評価側の詳細は evaluator_only/）。"
                    "done でも版の鍵が今と違えば出力を再利用しない。resume＝再開位置とコマンド、changed_files＝この単位で作った・変えたファイル。"
                    "loaded_versions＝開始時に読み込まれていたファイルのハッシュ、versions_changed_during_unit＝終了時に違っていたファイル。boundary＝標準出力・保存の前の検査で止めた件数"}


def progress_update(unit, status=None, **info):
    import fcntl
    RUN21.mkdir(parents=True, exist_ok=True)
    mk_ = markers()
    for k in ("findings", "unverified", "handoff"):
        if k in info and info[k]:
            safe, detail = U10.safe_findings(info[k], mk_)
            if detail:
                EVAL_DIR.mkdir(parents=True, exist_ok=True)
                with open(EVAL_DIR / "progress_detail.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": now(), "unit": unit, "field": k, "lines": detail}, ensure_ascii=False) + "\n")
                _incident("progress_field", f"{unit}.{k}", [0], {"n_lines": len(detail)})
            info[k] = safe
    rest = {k: v for k, v in info.items() if k not in ("findings", "unverified", "handoff")}
    hs = U10.scan_text(json.dumps(rest, ensure_ascii=False, default=str), mk_)
    if hs:                                                       # 例外の文・出力の一覧などに一致があれば、その欄を件数だけに替える（内容は評価側）
        for k in list(rest):
            if U10.scan_text(json.dumps(rest[k], ensure_ascii=False, default=str), mk_):
                _incident("progress_field", f"{unit}.{k}", sorted(hs), rest[k])
                info[k] = "（評価側の情報を含むため、評価側の保存先 evaluator_only/ に移した）"
    with open(RUN21 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = progress_load()
        u = d["units"].setdefault(unit, {"history": []})
        if status is not None:
            u["status"] = status
            u["history"].append({"at": now(), "status": status})
        u["updated_at"] = now()
        u.update(info)
        tmp = PROGRESS.with_name(f"progress.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, PROGRESS)
        fcntl.flock(lk, fcntl.LOCK_UN)


class StdoutGuard(io.TextIOBase):
    """標準出力・標準エラーの行ごとの検査。一致した行は出さず、件数だけを残す（内容は評価側の保存先）。"""

    def __init__(self, inner, name="stdout", mk_=None, record=True, log=None):
        self.inner, self.name, self.mk, self.buf, self.n_lines, self.n_blocked, self.record, self.log = inner, name, mk_, "", 0, 0, record, log

    def _out(self, line):
        self.inner.write(line)
        if self.log is not None:                                    # 検査を通った行だけを通常領域の記録（logs/）に残す
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(line)

    def _emit(self, line):
        self.n_lines += 1
        mk_ = self.mk if self.mk is not None else markers()
        hs = sorted(U10.scan_text(line, mk_))
        if hs:
            self.n_blocked += 1
            if self.record:
                _incident(self.name, f"line{self.n_lines}", hs, line)
            self._out(f"[{self.name}: 評価側の情報との一致がある行を出さずに止めた]\n")
        else:
            self._out(line)

    def write(self, s):
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self._emit(line + "\n")
        return len(s)

    def flush(self):
        self.inner.flush()

    def close_guard(self):
        if self.buf:
            self._emit(self.buf)
            self.buf = ""
        self.inner.flush()


class Unit:
    def __init__(self, name, files=FILES, impl_files=(), implemented=None, expect_incidents=False):
        self.name, self.files, self.impl_files, self.implemented, self.expect_incidents = name, files, impl_files, implemented, expect_incidents

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.findings, self.unverified, self.handoff, self.criteria = [], [], [], [], {}
        self.loaded = loaded_versions()
        self.inc0 = len(INCIDENTS)
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        progress_update(self.name, "running", running={"started_at": now(), "pid": os.getpid(), "output_dir": f"runs/{RUN_ID}/"}, version_key=version_key(self.files), loaded_versions=self.loaded,
                        resume={"position": "この単位の最初から（済んだ区画・条件は再利用）", "command": cmd}, changed_files=sorted(self.impl_files), implemented=self.implemented,
                        conditions=f"protocol/conditions/{self.name}.json", error=None)
        log = RUN21 / "logs" / f"{self.name}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"=== {now()} pid {os.getpid()} {self.name} ===\n")
        self.g_out, self.g_err = StdoutGuard(sys.stdout, "stdout", log=log), StdoutGuard(sys.stderr, "stderr", log=log)
        self._o, self._e = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = self.g_out, self.g_err
        return self

    def save(self, rel, obj, allow_phrase=False):
        if isinstance(obj, dict) and "loaded_versions" not in obj:
            obj = dict(obj, loaded_versions=self.loaded)
        rel2, how = save_result(rel, obj, allow_phrase=allow_phrase)
        self.outputs.append({"path": f"runs/{RUN_ID}/{rel2}", "how": how})
        return RUN21 / rel2

    def save_eval(self, rel, obj):
        return self.save(f"evaluator_only/{rel}", obj)

    def __exit__(self, et, ev, tb):
        self.g_out.close_guard()
        self.g_err.close_guard()
        sys.stdout, sys.stderr = self._o, self._e
        sec = round(time.time() - self.t0, 1)
        changed = versions_changed(self.loaded)
        inc = INCIDENTS[self.inc0:]
        boundary = {"stdout_lines": self.g_out.n_lines, "stdout_blocked": self.g_out.n_blocked, "stderr_blocked": self.g_err.n_blocked, "incidents": len(inc), "by_kind": {k: sum(1 for x in inc if x["kind"] == k) for k in sorted({x["kind"] for x in inc})}}
        if self.criteria is not None and et is None:
            self.criteria["実行中に読み込んだ実装・分析のファイルが終了時と同じ（版が途中で変わっていない）"] = not changed
            if not self.expect_incidents:
                self.criteria["通常領域への書き込み・標準出力・進捗の前の検査で止めた件数が 0（評価側の情報が通常領域へ出ていない）"] = not inc
        ok = all(self.criteria.values()) if self.criteria else None
        cmd = next((u[3] for u in UNITS if u[0] == self.name), None)
        if et is None:
            progress_update(self.name, "done", running=None, outputs=self.outputs, elapsed_sec=sec, error=None, versions_changed_during_unit=changed, boundary=boundary,
                            criteria={"n": len(self.criteria), "n_ok": sum(1 for v in self.criteria.values() if v), "not_met": [k for k, v in self.criteria.items() if not v]},
                            all_criteria_met=ok, findings=self.findings, unverified=self.unverified, handoff=self.handoff, version_key=version_key(self.files),
                            resume={"position": "完了。作り直す時はこの単位のコマンドを実行する（確定した出力は上書きせず、内容が変われば *.rerunN.json）", "command": cmd})
        else:
            err = "".join(traceback.format_exception_only(et, ev)).strip()[:800]
            progress_update(self.name, "failed", running=None, outputs=self.outputs, elapsed_sec=sec, error=err, versions_changed_during_unit=changed, boundary=boundary,
                            resume={"position": "失敗した単位の最初から（済んだ区画・条件は再利用）", "command": cmd})
        return False


def head(unit, kind, files=FILES, **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files), "saved_at": now()}, **extra)


def show(crit):
    for k, v in crit.items():
        print("OK " if v else "NG ", k)


def write_resume():
    lines = [f"# {RUN_ID} 再開の手順", "", "進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。",
             "コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）。",
             "別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。", "",
             "| 作業単位 | 内容 | 依存 | 再開コマンド |", "|---|---|---|---|"]
    for name, title, deps, cmd in UNITS:
        lines.append(f"| {name} | {title} | {'・'.join(deps) or '—'} | `{cmd}` |")
    lines += ["", "評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。",
              "通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。",
              "作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v21 のソースの写しを <単位>.sources.json.gz に残す。",
              "条件を書く前に試した対照は protocol/dev_trials_v21.jsonl、後から足した確認・修正は protocol/posthoc_additions_v21.json。"]
    text = "\n".join(lines) + "\n"
    check_normal(text, "resume", "RESUME.md")
    RUN21.mkdir(parents=True, exist_ok=True)
    (RUN21 / "RESUME.md").write_text(text, encoding="utf-8")


def cmd_init(a):
    d = progress_load()
    for name, title, deps, cmd in UNITS:
        u = d["units"].setdefault(name, {"history": [], "status": "todo"})
        u.update(title=title, depends_on=deps, command=cmd, conditions=f"protocol/conditions/{name}.json")
        u.setdefault("updated_at", now())
    st = d["units"]["V21-0_start"]
    if st.get("status") != "done" and PREREG.exists():
        st["status"] = "done"
        st["history"].append({"at": now(), "status": "done"})
    ss = V.load(PROT / "start_state_pw_v21.json")
    m = ss["v20_manifest_vs_now"]
    st.update(outputs=["protocol/request_pw_v21_2026-12-22.md", "protocol/start_state_pw_v21.json", "protocol/uncommitted_at_start.patch", "protocol/prereg_v21.json", "protocol/prereg_v21.sha256"],
              changed_files=["doc/research/spatial_consensus/step2_v2/pref_weights/v21/protocol/v21_protocol.py", "doc/research/spatial_consensus/step2_v2/pref_weights/v21/protocol/write_prereg_v21.py"],
              findings=[f"開始時の HEAD は {ss['git_head'][:7]}（v20 の保存のコミット。終了後の訂正を含む）。追跡中の未コミットの変更は開始時から既にあった削除 1 件だけ",
                        f"v20 の manifest {m['n_rows']} 行: 同じ {m['n_rows_same_now']}・終了時の写しで説明できる訂正 {len(m['rows_corrected_after_close'])}・説明できない {len(m['rows_unexplained'])}",
                        f"台帳 {ss['ledger']['rows']} 行・USD {ss['ledger']['usd_cost_plus_reserved']}（v21 は追記しない）"])
    d["order"] = [u[0] for u in UNITS]
    d["prereg_sha256"] = prereg_sha()
    RUN21.mkdir(parents=True, exist_ok=True)
    V.jdump(PROGRESS, d)
    write_resume()
    print("progress initialised:", PROGRESS)


def cmd_progress(a):
    d = progress_load()
    for name in d["order"]:
        u = d["units"].get(name, {})
        print(f"{u.get('status', 'todo'):10s} {name:16s} {u.get('criteria', {}).get('n_ok', '')}/{u.get('criteria', {}).get('n', '')}  {u.get('updated_at', '')}")


SUB = {"boundary": "spatial_step2_pw_v21_bnd", "persona": "spatial_step2_pw_v21_persona", "records": "spatial_step2_pw_v21_rec", "records_trial": "spatial_step2_pw_v21_rec", "records_b": "spatial_step2_pw_v21_rec", "evalchk": "spatial_step2_pw_v21_ev", "cs2": "spatial_step2_pw_v21_cs2", "cs2_b": "spatial_step2_pw_v21_cs2",
       "focus": "spatial_step2_pw_v21_focus", "focus_b": "spatial_step2_pw_v21_focus", "send_b": "spatial_step2_pw_v21_send", "send": "spatial_step2_pw_v21_send", "plan": "spatial_step2_pw_v21_send", "u10": "spatial_step2_pw_v21_end", "judge": "spatial_step2_pw_v21_end",
       "endcheck": "spatial_step2_pw_v21_end", "manifest": "spatial_step2_pw_v21_end"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(set(SUB) | {"init", "progress"}))
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "progress":
        return cmd_progress(a)
    import importlib
    mod = importlib.import_module(SUB[a.cmd])
    return mod.COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
