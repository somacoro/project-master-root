"""承認前の一括確認資料を、確認対象のファイルの原文から機械的に作る。版: check-packet-v1（2026-12-02）。実API なし。
  python analysis/make_check_packet.py --out ../doc/research/distance_v1/human_check_packet_2026-12-02.md
原文は JSON から写すだけで、要約・言い換えをしない（人が確認するのは原文）。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import BACKEND_ROOT            # noqa: E402
import dist_interp_diag as DI                             # noqa: E402
import dist_persona as P                                  # noqa: E402
import dist_persona_metrics as PM                         # noqa: E402
import dist_persona_report as REP                         # noqa: E402

ROOT = BACKEND_ROOT.parent
FILES = {"personas": BACKEND_ROOT / "personas" / "personas_dist_v1.json", "truth": BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json",
         "utterances": P.DV / "utterances_v1.json", "budget": P.DV / "budget_dist.json"}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    per = json.loads(FILES["personas"].read_text(encoding="utf-8"))
    tru = json.loads(FILES["truth"].read_text(encoding="utf-8"))
    utt = json.loads(FILES["utterances"].read_text(encoding="utf-8"))
    bud = json.loads(FILES["budget"].read_text(encoding="utf-8"))
    L = []
    w = L.append
    w("# 承認前の一括確認資料（2026-12-02、check-packet-v1 で原文から自動生成）")
    w("")
    w("**この資料は予算の承認ではない。** 下の原文は JSON から写したもので、Claude の要約・言い換えを含まない。確認は利用者が行い、"
      "結果は `budget_dist.json` に利用者が書く（Claude は承認欄・`human_checks_done` を書き換えない）。")
    w("")
    w("| 確認対象 | ファイル | sha256（先頭12桁） | 版 |")
    w("|---|---|---|---|")
    for k, p in FILES.items():
        v = json.loads(p.read_text(encoding="utf-8")).get("version", "—")
        w(f"| {k} | `{p.relative_to(ROOT)}` | {sha(p)} | {v} |")
    w("")
    w("## 0. 承認記録の照合（実際の記録の値）")
    w("")
    w("| 項目 | `budget_dist.json` の値 | 実行に必要なもの |")
    w("|---|---|---|")
    w(f"| 承認額 approved_additional_usd | {bud.get('approved_additional_usd')} | 金額（USD）。null の間はランナーが実APIを拒否する |")
    w(f"| 承認時点の台帳 ledger_at_approval_usd | {bud.get('ledger_at_approval_usd')} | 承認した時点の台帳累計（現在 $13.628630・2,590 件）。上限＝これ＋承認額 |")
    w(f"| 人の確認 human_checks_done | {bud.get('human_checks_done')} | 下の §1〜§6 の確認後に true |")
    w(f"| 承認者・日時 | {bud.get('approved_by')} / {bud.get('approved_at')} | 記入 |")
    w("| 対象・試行数 | 記録欄なし | C0（最大2回）・C1・C2、C3 を含めるか（試行数 1 か 2）を承認文に明記 |")
    w("")
    w("- 依頼文にある「API予算 100 ドル」は、この記録には無い。**記録に無い額は承認として扱わない。** 100 ドルを承認する場合も、"
      "対象（どの段階・どの条件）と試行数を併せて記録する。")
    w("- 既存の上限案（2 試行 $20.00／1 試行 $11.00、`api_plan_2026-12-02.md` §9）は N・S・H・M の4条件だけ。**S-noQ や新方式は含まない。**")
    w("- 2026-11-26 の承認（3.00・7.00）は閉じている。残額 2.890502 は使わない。偽の通信の予算はテスト用で、実の承認ではない。")
    w("")
    w("## 1. ペルソナの本文と課題文（`personas_dist_v1.json`）")
    w("")
    w(f"規則: {per.get('rule')}")
    w("")
    for pid, x in per["personas"].items():
        w(f"### {pid}")
        for k in ("purpose", "lasting_preferences", "temporary", "speech", "tolerance", "task"):
            v = x.get(k)
            if isinstance(v, list):
                w(f"- **{k}**:")
                for i in v:
                    w(f"  - {i}")
            else:
                w(f"- **{k}**: {v}")
        w("")
    w("### 課題2の開始で全条件に渡す文（`dist_persona.py`）")
    w(f"- システムの履歴（H・M に見える）: 「{P.RESTORE_NOTICE}」")
    w(f"- 利用者役への知らせ: 「{P.NEXT_TASK}」")
    w("")
    w("## 2. 評価上の区間・範囲・期限・群（`personas_dist_eval_v1.json`、評価だけで使い、利用者役・編集側へ渡さない）")
    w("")
    w(f"注記: {tru.get('note')}")
    w("")
    w("| ペルソナ | b1 区間 | b2 課題1 | b2 課題2 | b1 範囲 | b2 範囲 | 群（課題1／課題2） | applicability（bench-002） |")
    w("|---|---|---|---|---|---|---|---|")
    for pid, t in tru["truth"].items():
        g = t.get("groups") or {}
        ap_ = json.dumps((t.get("applicability") or {}).get("bench-002"), ensure_ascii=False)
        w(f"| {pid} | {t.get('b1')} | {t.get('b2_task1')} | {t.get('b2_task2')} | {t.get('b1_scope')} | {t.get('b2_scope')} | "
          f"{g.get('task1')}／{g.get('task2')} | {ap_} |")
    w("")
    w(f"- 適用の規則: {tru.get('applicability_rule')}")
    w(f"- 群の注記: {tru.get('groups_note')}")
    w("")
    w("## 3. 発話の下書きラベル（`utterances_v1.json`、Claude 作成・人の確認前）")
    w("")
    w(f"文脈の注記: {utt.get('context_note')}")
    w("")
    w("| id | split | 発話 | 提示案 | 評価 | 範囲 | 範囲の回答 | 続き | 撤回 | 注記 |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for x in utt["items"]:
        e = x["expected"]
        w(f"| {x['id']} | {x['split']} | {x['utterance']} | {int(x['pending'])} | {e['distance_kind']} | {e['scope']} | {e['scope_answer']} | "
          f"{int(e['continues_previous'])} | {int(e['distance_retract'])} | {x.get('note', '')} |")
    w("")
    w("## 4. C1 の判定（`dist_interp_diag.py` dist-interp-diag-v3）")
    w("")
    w(f"- 合格: eval 16 件のうち下書きラベルとの一致 {DI.C1_MIN_MATCH} 件以上、かつ重大誤り 0 件。判定は pass／fail／incomplete の3値。")
    w(f"- 欠測と失敗の区別: {json.dumps(DI.FAILURE_CLASSES, ensure_ascii=False)}")
    w("- 再取得: 技術的欠測の項目だけ1回（`--retry-technical`、最後の試行を採用）。欠測が残る間は pass にしない。取得済みに重大誤りがある、"
      "または一致＋欠測が 14 未満なら、欠測があっても fail。")
    w("- 重大誤りの型:")
    for k, v in DI.CRITICAL.items():
        w(f"  - `{k}`: {v}")
    w("- C1 が照合するのは5項目（評価の種類・範囲・範囲の回答・系列の続き・撤回）だけ。対象・参照木・提示案IDは C0 の監査で補う。")
    w("")
    w("## 5. 最初の委任要求の同定（deleg-id-v1、`dist_persona_metrics.py`）")
    w("")
    w(f"- 任せる語（DELEGATE）: `{PM.DELEGATE.pattern}`")
    w(f"- 具体的な語（CONCRETE）: `{PM.CONCRETE.pattern}`")
    w(f"- bench-002 を指す語（B2_TEXT）: `{PM.B2_TEXT.pattern}`")
    w("- 任せる語だけ → delegation、両方 → delegation_with_constraint、具体的な語だけ → concrete、どちらも無い → unclassified（機会にせず、条件を伏せた裁定表へ）。")
    w(f"- 結果の区分（排他的）: {', '.join(PM.OUTCOMES)}、未実行 not_run")
    w("")
    w("## 6. 暫定基準・試行数・採点と停止の規則")
    w("")
    w(f"- 暫定基準（S 対 N）: {json.dumps(REP.CRIT, ensure_ascii=False)}。分母は区間が定義された 33／試行・条件（R2 課題2を除く）。")
    w("  成功数の差の必要数は 1 試行 4 件・2 試行 7 件。指示・幾何の違反と S 自身の規則違反は 0。")
    w(f"- 採点の単位と採用（dist-persona-report-v3）: {REP.TASK_RULE}")
    w("- S 自身の規則違反（`s_rule_violations`、門）と評価上の意味に反する誤転用（`s_semantic_misuse`、報告だけ）は別の列。規則違反 0 から誤転用 0 を言わない。")
    w(f"- 停止（dist-persona-v3.1）: 予算の上限、または技術的失敗が {P.PLAN['stop_after_consecutive_technical_dialogs']} 対話続いたとき。"
      "停止理由・きっかけの対話・以後の not_run を meta.json と progress.jsonl に保存。成績では止めない。")
    w("- 試行数: **未決**（1 か 2。承認時に固定し、C2 の成績を見て C3 の実施を選ばない）。")
    w("")
    w("## 7. 未決の採点・判定規約（API 前にまとめて決める。括弧内は Claude の推奨で、決定ではない）")
    w("")
    for i, (q, rec) in enumerate([
        ("C0 で検査対象が記録されなかった項目（not_observed）の扱い",
         "C0 の verdict が incomplete_observation なら、同じ設定で C0 の2回目を1回だけ。それでも未観測なら C1 へ進めるが、"
         "C2・C3 の全対話に同じ検査を当て、観測件数とともに報告する。未観測を経路確認済みと書かない"),
        ("技術的に打ち切られた課題の負担（訂正・確認）", "打ち切りの印を付けて平均に含め、打ち切り課題の数を別に示す（基準の判定は含めた値で行う）"),
        ("C1 の model_output_invalid", "不一致として数え、再取得しない（モデルの失敗）"),
        ("曖昧な発話の裁定", "研究者（利用者）が、条件を伏せた adjudication_blind.csv だけを見て、集計結果を見る前に裁定。感度分析だけに使う"),
        ("評価上の誤転用（s_semantic_misuse）", "門にしない。件数・該当の証拠・解釈の誤りかどうかを報告する"),
        ("試行数", "2 試行（C2・C3）。各セル 1 対話では揺れが大きいため"),
        ("C0 の検査を C2・C3 にも当てる", "当てる（`dist_c0_check.py <run> --layout-seed 303`）"),
    ], 1):
        w(f"{i}. {q}（推奨: {rec}）")
    w("")
    w("## 8. ほかに人が確認するもの")
    w("- Unity の手動確認 10 項目（未実施）: `doc/unity_manual_check_distance_2026-11-28.md`")
    w("- 計画全体: `doc/research/distance_v1/api_plan_2026-12-02.md`（§12 の v3.1 追記を含む）")
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    return a.out


if __name__ == "__main__":
    main()
