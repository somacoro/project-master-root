"""pw-dev-v20: v19 の統制比較の版差と保存状態の確認（依頼【1】。V20-1）。研究 API を使わない。v19 の出力・表は読むだけ（書かない）。

  v19ver … (1) 固定時（V19-4a）と実行時（V19-4b〜d）のソースの復元: v19 の作業記録に残る編集の置換（old → new）を今のファイルに逆に当て、固定ファイル・各単位の出力に記録されたハッシュと一致するかで確かめる
           (2) 違いの箇所を関数ごとに分け、確認用履歴・構造化根拠・基準配置・候補生成条件・重み・採点・集約・機会判定の計算に関わるかを区別する
           (3) 実装モジュール（consensus_w19 ほか）と依存のハッシュが、固定時と実行時で同じか
           (4) 固定ファイル（confirm_conditions_v19.json）の履歴・根拠・基準配置と、実行に使う入力（histories()・bases()）の対応。鍵（opp_key・run_key）の再計算
           (5) 評価側の注釈の参照経路の限定確認: 注釈のモジュールの読込みを禁止し、ファイルの読込みを監査した別のプロセスで、代表の区画の選択を再計算し、保存した候補別の表（展開後のハッシュ）と比べる
作業記録（Claude Code のセッションの記録）は v20 の protocol/v19_versions/ に、編集の置換の文字列（コードだけ）を写して残す。記録そのものは複製しない。
"""
import ast
import difflib
import gzip
import hashlib
import json
import lzma
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20 as M  # noqa: E402

sys.argv = _ARGV
V = M.V
ROOT = M.ROOT
V19 = M.OUT19
RUN19 = V19 / "runs/pw-v19-20261221a"
VDIR = M.PROT / "v19_versions"
FILES_V = M.FILES + (__file__,)
CF = HERE / "spatial_step2_pw_v19_cf.py"
MAIN19 = HERE / "spatial_step2_pw_v19.py"
WORKLOG = Path.home() / ".claude/projects/-Users-coro-project-master-root/d9dc74d2-c4f5-4e29-8816-b3b00a6cfc00.jsonl"
# 作業記録で特定した、固定（V19-4a、2026-12-21T21:46:12+09:00）より後の、対象の 2 ファイルへの編集（Bash の python の置換）。tool_use の ID と時刻（UTC）
EDITS = [{"file": "python-backend/analysis/spatial_step2_pw_v19_cf.py", "tool_use_id": "toolu_01HThDn36G1wMfFuxQ4NZdwC", "at_utc": "2026-12-21T12:46:42.551Z", "from": "ace5cf0d9541e37f", "to": "50041e8a7aa5d746"},
         {"file": "python-backend/analysis/spatial_step2_pw_v19.py", "tool_use_id": "toolu_01S8TMvfZshDSoq8Ft3vdB5Q", "at_utc": "2026-12-21T12:49:40.248Z", "from": "3526bd6da9d9a354", "to": "008f4577ae7e6a0a"}]
# v19 の確認用の処理のうち、比較の計算（入力・候補・選択・機会）を作る関数。これ以外（cmd_* の基準・表示）は確認・記録の処理
COMPUTE_FUNCS = {"bases": "基準配置", "_cm": "構造化根拠（比較の根拠の部品）", "histories": "確認用履歴・構造化根拠", "utterances_of": "確認用履歴", "strip_variants": "候補の配置の表現", "enumerate_cell": "候補生成条件",
                 "_opp_task": "機会判定", "annotations": "機会判定（評価側の注釈）", "opp_key": "機会判定の鍵", "compute_opp": "機会判定", "structure_check": "構造の判定", "focus_crosscheck": "注釈の照合",
                 "table_hook": "候補別の表（重み・採点・集約の記録）", "_run_task": "選択の実行（重み・採点・集約）", "run_key": "選択の鍵", "code_versions": "版の記録", "BASE_OPS": "基準配置"}


def sha16_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def worklog_edit(tool_use_id):
    """作業記録から、指定した tool_use の Bash のコマンドの本文を取り出す（読むだけ）。"""
    with open(WORKLOG, encoding="utf-8") as f:
        for line in f:
            if tool_use_id not in line:
                continue
            o = json.loads(line)
            for c in (o.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use" and c.get("id") == tool_use_id:
                    return c["input"]["command"], o.get("timestamp")
    return None, None


def parse_replacements(cmd, file_rel):
    """コマンドの中の、対象のファイルへの置換（old・new）を取り出す。v19 の 2 件は old='''…''' new='''…''' と、1 行の old='…' の置き換えの形。"""
    name = Path(file_rel).name
    blocks = cmd.split("python3 - <<'E'")
    out = []
    for b in blocks[1:]:
        body = b.split("\nE\n")[0]
        if name not in body:
            continue
        if "old='''" in body:
            old = body.split("old='''")[1].split("'''")[0]
            new = body.split("new='''")[1].split("'''")[0]
            out.append({"old": old, "new": new})
        else:
            old = body.split("old='")[1].split("'\n")[0]
            new = body.split("s=s.replace(old,'")[1].split("')\n")[0]
            out.append({"old": old, "new": new})
    return out


def changed_defs(a_src, b_src):
    """2 つの版の、トップレベルの関数・代入ごとの違い（名前の一覧）。"""
    def defs(src):
        t = ast.parse(src)
        d = {}
        for n in t.body:
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                d[n.name] = ast.dump(n)
            elif isinstance(n, ast.Assign):
                for tg in n.targets:
                    if isinstance(tg, ast.Name):
                        d[tg.id] = ast.dump(n)
        return d
    da, db = defs(a_src), defs(b_src)
    return sorted(k for k in set(da) | set(db) if da.get(k) != db.get(k))


# ------------------------------------------------------------------------------------ 限定的な再計算（評価側の注釈の読込みを禁止した別のプロセス）
BLOCK = ("spatial_step2_pw_v19_cfe", "spatial_step2_pw_v19_ev", "spatial_step2_pw_v20_ideal", "spatial_step2_pw_v20_trace")


def _audit_task(args):
    name, cs = args
    opened = []

    def hook(ev, a):
        if ev == "open" and a and isinstance(a[0], (str, bytes, os.PathLike)):
            p = os.fsdecode(a[0])
            if not p.endswith((".py", ".pyc", ".so", ".pth")) and "/__pycache__/" not in p and "site-packages" not in p and "/lib/python" not in p:
                opened.append(p)

    class _Block:
        def find_spec(self, fullname, path=None, target=None):
            if fullname in BLOCK:
                raise ImportError(f"blocked_in_audit:{fullname}")
            return None
    sys.meta_path.insert(0, _Block())
    sys.addaudithook(hook)
    t0 = time.time()
    _a = sys.argv[:]
    sys.argv = [sys.argv[0]]
    import spatial_step2_pw_v19_cf as CF19
    sys.argv = _a
    cf_sha = CF19.CF_SHA.read_text(encoding="utf-8").split()[0]
    store = {}
    rec, log, sched = CF19.CS.run_history19(CF19.histories()[name], CF19.PERSONS, cs=cs, given=CF19.bases(), select_rounds=set(CF19.ROUNDS), hook=CF19.table_hook(store), max_proposals=4)
    out = {}
    for rn, t in store.items():
        raw = json.dumps({"history": name, "cs": cs, "round": rn, "confirm_sha256": cf_sha, "table": t}, ensure_ascii=False, sort_keys=True).encode("utf-8")
        out[rn] = {"uncompressed_sha256": hashlib.sha256(raw).hexdigest(), "n": len(t["common"]), "mode_free_mismatch": t["mode_free_mismatch"], "chosen": {m: t["modes"][m]["chosen"] for m in t["modes"]}}
    blocked_loaded = sorted(m for m in sys.modules if m in BLOCK)
    uniq = sorted(set(opened))
    flag = [p for p in uniq if any(w in p for w in ("evaluator_only", "annotations_v19", "_cfe", "EXP19", "private", "ideal_image", "group_materials", "iprime3"))]
    return name, cs, {"rounds": out, "sec": round(time.time() - t0, 1), "opened_non_code": uniq, "opened_flagged": flag, "blocked_modules_loaded": blocked_loaded}


COND = {
    "request": "【1】", "purpose": "v19 の統制比較の版差の復元と影響の区別、固定ファイルと実行入力の対応、評価側の注釈の参照経路の限定確認（v19 の原結果は保持し、数え直さない）",
    "sources": {"fixed_file": "v19/protocol/confirm/confirm_conditions_v19.json（versions.analysis に固定時のハッシュ）", "unit_outputs": "v19/runs/…/v4/v4b_opp.json・v4c_run.json・v4d_agg.json（version_key.analysis に保存時のハッシュ）",
                "progress": "v19/runs/…/progress.json（各単位の開始・終了の時刻）", "worklog": "v19 の作業の Claude Code のセッションの記録（編集のコマンドの本文。v20/protocol/v19_versions/ に置換の文字列だけを写す）"},
    "edits": EDITS,
    "limited_recompute": {"cells": [["C5_temp_persist", "CS0"], ["C5_temp_persist", "CS1"], ["C1_nocmp", "CS1"]],
                          "why": "C5 第 1 巡は方式間で第一候補が変わった唯一の組、C1 第 2 巡は CS0 と CS1 で第一候補が変わった組（v19 結果書 §6.5・§6.7）。代表の区画であり、全 12 区画の再実行ではない",
                          "how": "別のプロセスで、評価側のモジュール（spatial_step2_pw_v19_cfe ほか）の読込みを禁止し、ファイルの読込みを監査して、v19 と同じ関数（CS.run_history19・table_hook）で選択を再計算する。保存した候補別の表の展開後のハッシュ（v4c_run.json）と比べる"},
    "criteria": ["固定時の 2 ファイルのソースを、作業記録の置換の逆適用で復元でき、ハッシュが記録と一致する（一致しなければ復元不能として推測で確定しない）",
                 "違いの箇所（関数・代入）が、比較の計算を作る関数（履歴・根拠・基準配置・候補・選択・機会）に含まれない",
                 "consensus_w19 の各ファイルと分析の補助（_cs・_cfe・_gen）のハッシュが、固定時と今で同じ。依存の版が固定時と今で同じ",
                 "固定ファイルの履歴（巡・人物・文・根拠）と基準配置（状態・鍵）が、実行の入力を作る関数の今の出力と同じ。opp_key・run_key が保存値と同じ",
                 "保存した 36 表の圧縮後のハッシュが v4c_run.json の記録と同じ",
                 "評価側の注釈の読込みを禁止した再計算で、代表 3 区画の全ての巡の表（展開後のハッシュ）が保存値と同じ。読み込んだファイルに評価側の資料がない"],
    "not_claimed": "全 12 区画の再実行・全候補の独立の再採点ではない。v19 の比較の結論の再判定ではない",
}


def cmd_v19ver(a):
    from multiprocessing import Pool
    M.conditions("V20-1_v19ver", COND, extra_sources=(CF, MAIN19))
    with M.Unit("V20-1_v19ver", files=FILES_V, impl_files=("python-backend/analysis/spatial_step2_pw_v20_ver.py",), implemented="v19 の版差の復元・影響の区別・入力の対応・注釈の参照経路の限定確認") as u:
        crit, out = {}, {}
        cfj = V.load(V19 / "protocol/confirm/confirm_conditions_v19.json")
        outs19 = {n: V.load(RUN19 / f"v4/{n}.json") for n in ("v4b_opp", "v4c_run", "v4d_agg")}
        prog19 = V.load(RUN19 / "progress.json")
        # (1) 復元
        rec_src, edits_saved = {}, []
        for e in EDITS:
            cmd, ts = worklog_edit(e["tool_use_id"])
            reps = parse_replacements(cmd, e["file"]) if cmd else []
            cur = (ROOT / e["file"]).read_text(encoding="utf-8")
            back = cur
            for r in reversed(reps):
                back = back.replace(r["new"], r["old"], 1) if back.count(r["new"]) == 1 else None
                if back is None:
                    break
            ok = back is not None and sha16_text(cur) == e["to"] and sha16_text(back) == e["from"]
            rec_src[e["file"]] = {"fixed_or_earlier": back, "now": cur}
            edits_saved.append(dict(e, worklog_timestamp=ts, n_replacements=len(reps), replacements=reps, current_sha16=sha16_text(cur), reconstructed_sha16=sha16_text(back) if back else None, reconstructed_matches_record=ok))
        crit["固定時の 2 ファイルのソースを、作業記録の置換の逆適用で復元でき、ハッシュが記録と一致する"] = all(x["reconstructed_matches_record"] for x in edits_saved)
        VDIR.mkdir(parents=True, exist_ok=True)
        M.write_once(VDIR / "edits_from_worklog.json", {"source": "v19 の作業の Claude Code のセッションの記録（tool_use の Bash のコマンド）。置換の文字列はコードだけ", "edits": edits_saved})
        p_src = VDIR / "sources_reconstructed.json.gz"
        if not p_src.exists():
            with gzip.open(p_src, "wt", encoding="utf-8") as g:
                json.dump({f"{k}@{e['from']}": v["fixed_or_earlier"] for k, v in rec_src.items() for e in EDITS if e["file"] == k}, g, ensure_ascii=False)
        diffs = {}
        for e in EDITS:
            a_, b_ = rec_src[e["file"]]["fixed_or_earlier"] or "", rec_src[e["file"]]["now"]
            diffs[e["file"]] = {"unified": "".join(difflib.unified_diff(a_.splitlines(True), b_.splitlines(True), f"{Path(e['file']).name}@{e['from']}", f"{Path(e['file']).name}@{e['to']}", n=1)),
                                "changed_defs": changed_defs(a_, b_)}
        (VDIR / "diffs.txt").write_text("".join(d["unified"] for d in diffs.values()), encoding="utf-8") if not (VDIR / "diffs.txt").exists() else None
        out["diffs"] = {k: {"changed_defs": v["changed_defs"], "n_lines_added": sum(1 for ln in v["unified"].splitlines() if ln.startswith("+") and not ln.startswith("+++")),
                            "n_lines_removed": sum(1 for ln in v["unified"].splitlines() if ln.startswith("-") and not ln.startswith("---"))} for k, v in diffs.items()}
        touched = sorted({d for v in diffs.values() for d in v["changed_defs"]})
        out["impact"] = {d: COMPUTE_FUNCS.get(d, "確認・記録の処理（比較の計算を作らない）") for d in touched}
        crit["違いの箇所（関数・代入）が、比較の計算を作る関数（履歴・根拠・基準配置・候補・選択・機会）に含まれない"] = bool(touched) and not any(d in COMPUTE_FUNCS for d in touched)
        out["timeline"] = {"fix": prog19["units"]["V19-4a_fix"]["history"], "opp_4b": prog19["units"]["V19-4b_opp"]["history"], "run_4c": prog19["units"]["V19-4c_run"]["history"], "agg_4d": prog19["units"]["V19-4d_agg"]["history"],
                           "edits_utc": [{"file": e["file"], "at_utc": e["at_utc"]} for e in EDITS],
                           "recorded": {"fix": cfj["versions"]["analysis"], **{n: o["version_key"]["analysis"] for n, o in outs19.items()}},
                           "note": "v19 の version_key は単位の終了時（保存時）にファイルを読んで計算する。V19-4c は 21:46:43 に始まり、主スクリプトの編集（21:49:40、runner2 の登録）の後の 22:01:17 に保存した。"
                                   "V19-4b は _cf.py の編集（21:46:42、同じコマンドの中で直後に confirm_opp を実行）の後に動いた"}
        # (3) 実装と依存のハッシュ
        pk = HERE.parent / "plaza_backend"
        now19 = {f.name: V.file_sha(f)[:16] for f in sorted((pk / "consensus_w19").glob("*.py"))}
        an_now = {f: V.file_sha(HERE / f)[:16] for f in ("spatial_step2_pw_v19_cfe.py", "spatial_step2_pw_v19_cs.py", "spatial_step2_pw_v19_gen.py")}
        deps_now = {d: V._dir_sha(pk / d) for d in cfj["versions"]["deps"]}
        out["impl"] = {"consensus_w19_fix": cfj["versions"]["consensus_w19"], "consensus_w19_now": now19, "analysis_fix": {k: v for k, v in cfj["versions"]["analysis"].items() if k != "spatial_step2_pw_v19_cf.py"}, "analysis_now": an_now,
                       "deps_fix": cfj["versions"]["deps"], "deps_now": deps_now,
                       "impl19_dir_at_units": {n: o["version_key"].get("impl19") for n, o in outs19.items()}, "impl19_dir_now": V._dir_sha(pk / "consensus_w19")}
        crit["consensus_w19 の各ファイルと分析の補助（_cs・_cfe・_gen）のハッシュが、固定時と今で同じ。依存の版が固定時と今で同じ"] = (cfj["versions"]["consensus_w19"] == now19 and all(cfj["versions"]["analysis"][k] == v for k, v in an_now.items())
                                                                                                and cfj["versions"]["deps"] == deps_now and all(x == V._dir_sha(pk / "consensus_w19") for x in out["impl"]["impl19_dir_at_units"].values()))
        # (4) 固定ファイルと実行入力の対応・鍵
        _a = sys.argv[:]
        sys.argv = [sys.argv[0]]
        import spatial_step2_pw_v19_cf as CF19
        sys.argv = _a
        hs, gv = CF19.histories(), CF19.bases()
        fx_h = {n: [[r["round"], r["person"], r["text"], r["evidence"]] for r in v["script"]] for n, v in cfj["histories"].items()}
        now_h = {n: [[r, p, t, ev] for r, p, t, ev in sc] for n, sc in hs.items()}
        same_h = json.loads(json.dumps(now_h, ensure_ascii=False)) == fx_h and all(cfj["histories"][n]["utterance_ids"] == [x["utterance_id"] for x in CF19.utterances_of(sc)] for n, sc in hs.items())
        same_b = {g["proposal_id"]: (g["state"] == cfj["bases"]["state_json"][g["proposal_id"]]) for g in gv}
        same_ops = json.loads(json.dumps(CF19.BASE_OPS)) == cfj["bases"]["ops"]
        ok_key, rk = CF19.opp_key(), CF19.run_key()
        out["inputs"] = {"histories_same": same_h, "n_histories": len(hs), "n_utterances": sum(len(v) for v in hs.values()), "bases_same": same_b, "base_ops_same": same_ops,
                         "opp_key": {"now": ok_key, "fixed": cfj["keys"]["opp_key"], "v4b": outs19["v4b_opp"].get("key")}, "run_key": {"now": rk, "v4c": outs19["v4c_run"].get("key")}}
        crit["固定ファイルの履歴（巡・人物・文・根拠）と基準配置（状態・鍵）が、実行の入力を作る関数の今の出力と同じ。opp_key・run_key が保存値と同じ"] = (
            same_h and all(same_b.values()) and same_ops and ok_key == cfj["keys"]["opp_key"] == outs19["v4b_opp"].get("key") and rk == outs19["v4c_run"].get("key"))
        # 表の圧縮後のハッシュ
        tabs = {f"{rr}|{n}": r["table"] for rr, o in outs19["v4c_run"]["runs"].items() for n, r in o["rounds"].items()}
        tab_ok = {k: V.file_sha(ROOT / t["path"]) == t["sha256"] for k, t in tabs.items()}
        out["tables"] = {"n": len(tabs), "n_same": sum(tab_ok.values())}
        crit["保存した 36 表の圧縮後のハッシュが v4c_run.json の記録と同じ"] = len(tabs) == 36 and all(tab_ok.values())
        # 参照経路の静的な確認: 選択の実行の関数の本文に、評価側の注釈を読む名前が出ない
        src_now = CF.read_text(encoding="utf-8")
        t = ast.parse(src_now)
        fn = {n.name: ast.get_source_segment(src_now, n) for n in t.body if isinstance(n, ast.FunctionDef)}
        out["static"] = {f: {w: (w in fn[f]) for w in ("annotations(", "CF_EVAL", "spatial_step2_pw_v19_cfe", "opp_key(")} for f in ("_run_task", "table_hook", "run_key", "cmd_confirm_run")}
        out["static_note"] = "run_key は opp_key（注釈を含む鍵）を通して評価側の注釈の内容に依存する（キャッシュの鍵だけ）。_run_task・table_hook の本文は注釈を読まない"
        # (5) 限定的な再計算
        cells = [tuple(x) for x in COND["limited_recompute"]["cells"]]
        res = {}
        with Pool(min(a.procs, len(cells))) as pool:
            for name, cs, o in pool.imap_unordered(_audit_task, cells, chunksize=1):
                res[(name, cs)] = o
        cmp_ = {}
        for (name, cs), o in sorted(res.items()):
            saved = outs19["v4c_run"]["runs"][f"{name}|{cs}"]["rounds"]
            cmp_[f"{name}|{cs}"] = {rn: {"same_uncompressed_sha": o["rounds"][rn]["uncompressed_sha256"] == saved[rn]["table"]["uncompressed_sha256"], "n": o["rounds"][rn]["n"],
                                         "chosen_same": {m: o["rounds"][rn]["chosen"][m] == saved[rn]["by_mode"][m]["chosen"] for m in o["rounds"][rn]["chosen"]}} for rn in sorted(o["rounds"])}
        out["recompute"] = {"cells": cmp_, "sec": {f"{n}|{c}": o["sec"] for (n, c), o in res.items()}, "opened_flagged": {f"{n}|{c}": o["opened_flagged"] for (n, c), o in res.items()},
                            "blocked_modules_loaded": {f"{n}|{c}": o["blocked_modules_loaded"] for (n, c), o in res.items()},
                            "n_opened_non_code": {f"{n}|{c}": len(o["opened_non_code"]) for (n, c), o in res.items()}}
        crit["評価側の注釈の読込みを禁止した再計算で、代表 3 区画の全ての巡の表（展開後のハッシュ）が保存値と同じ。読み込んだファイルに評価側の資料がない"] = (
            len(res) == 3 and all(r["same_uncompressed_sha"] for c in cmp_.values() for r in c.values()) and not any(o["opened_flagged"] for o in res.values()) and not any(o["blocked_modules_loaded"] for o in res.values()))
        u.criteria = crit
        u.save_eval("v1/v1_audit_opened_files.json", M.head("V20-1_v19ver", "audit_opened_files", FILES_V, opened={f"{n}|{c}": o["opened_non_code"] for (n, c), o in res.items()}))
        u.save("v1/v1_v19ver.json", M.head("V20-1_v19ver", "v19_version_check", FILES_V, criteria=crit, **out))
        u.findings = [f"復元 {sum(x['reconstructed_matches_record'] for x in edits_saved)}/{len(edits_saved)}、違いの箇所 {touched}", f"再計算 3 区画の表の一致 {sum(r['same_uncompressed_sha'] for c in cmp_.values() for r in c.values())}/{sum(len(c) for c in cmp_.values())}"]
        M.show(crit)
        print(json.dumps({"diffs": out["diffs"], "impact": out["impact"], "inputs": {k: v for k, v in out["inputs"].items()}, "recompute": out["recompute"]["cells"], "sec": out["recompute"]["sec"]}, ensure_ascii=False, default=str)[:4000])


COMMANDS = {"v19ver": cmd_v19ver}
