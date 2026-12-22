"""pw-dev-v23 の事前登録（prereg_v23.json）を一度だけ書く（内容が違えば止まる）。作業単位の目的・分母・完了基準の種類・主張の範囲と、実送信の開始条件・停止条件。
単位ごとの細かい条件は、その単位の本実行の前に protocol/conditions/<単位>.json へ一度だけ書く。条件の前の試しは dev_trials_v23.jsonl、条件の後の追加・修正は posthoc_additions_v23.json に分け、元の判定は残す。"""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
V23 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v23"
P = V23 / "protocol/prereg_v23.json"
req, st = V23 / "protocol/request_pw_v23_2026-12-22.md", V23 / "protocol/start_state_pw_v23.json"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
PREREG = {
    "version": "prereg-pw-v23", "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "dev_run_id": "pw-v23-20261222a",
    "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}, "start_state": {"path": str(st.relative_to(ROOT)), "sha256": sha(st)},
    "scope": {
        "in": "v22 の終了後の再照合で残った点の局所修正（別版 consensus_w23）、実送信経路の接続（既定は無効）、無送信確認、条件を満たした場合だけの接続確認 3 論理呼び出しと予備実験 2 対話、研究記録",
        "out": ["本比較 8 対話・別場面・追加反復・追加の抽出診断・上限の増額・別モデル", "旧コード・原結果・事前条件・採点・変更履歴・凍結・既存の台帳の行の変更", "集約式・ベイズ更新の尤度・満足度の尺度・編集数の上限・候補集合 CS2 の生成条件の変更", "U10 と検査対象の変更", "doc/thesis_submission/・doc/kuisthesis/・output/seminar_2026-12-22/ の変更",
                "大規模な空間編集の拡張・3D 提示・動的な物体追加・人を対象とする実験", "コミット・プッシュ"],
        "send_rule": "無送信の全ての実行で PLAZA_API_DISABLED=1。実送信は、実の承認記録・PLAZA_STEP2_REAL_API が実行 ID と一致・PLAZA_API_DISABLED が未設定・全照合の合格がそろった real の命令だけ"},
    "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検（人手の確認ではない）", "note": "期待・台本・模擬の抽出・評価側の読みの規則は AI が作る。語の規則で出した候補は、人手で確認した判断と区別する"},
    "fixed": {"kept_unchanged": ["v22 以前のコード・条件書・原結果・採点・判定・変更履歴・凍結・manifest", "v22 終了後の再照合の節（開始時の版を docs_at_start に保存）", "API 台帳の開始時までの 8,879 行", "v17 の実抽出診断・v19 の統制比較・v22 の無送信診断の位置付け"],
              "new_versions": "v23 の規則・設定・評価の案は全て未採用の開発設定", "failures_not_converted": "不正・失敗・必要条件なし・既充足 0 件・測定不能・重点不明・反応未取得を、成功・失敗・維持・悪化・受容・空の根拠に変換しない",
              "no_tuning_on_results": "方式の選択結果・対話の内容を見て、候補集合・尺度・しきい値・指示文・条件を調整しない。改善・合意・方式の差の発生を合格の基準にしない"},
    "evidence_classes": {"recheck": "v22 の保存記録の読み直し（再計算は対応付けだけ）", "mechanism_control": "部品・異常経路の対照（期待を先に書く）", "integration_mock": "実施予定条件・実際の支援処理・模擬の応答・隔離した送信口と台帳での通し", "connection_check": "実サービスへの接続確認（3 論理呼び出し。研究結果に使わない）",
                         "pilot": "本比較から独立した予備実験（FH・B 各 1 対話。頻度・優劣・一般化は主張しない）"},
    "units": {
        "V23-1_link": {"request": "【1】", "purpose": "発話時の案への反応と、次の有効案への反応を分け、対話・方式・発話 ID・時点・対象の案・実際の提示の履歴で結ぶ。公開の数量条件の根拠・再言及・有効期間を分け、配置のない試行でも基準案での既充足を残す", "denominators": "巡 1 以降の発話 34 行・人物時点 34 行（v22 と同じ対象）・固有の反応", "criteria_kinds": ["T4 round1-Y の 4 段の区別", "旧結果との差の全件の説明", "人工の対照（変更なしの有効案・再要求・複数発話と同じ反応・次案なし・反応未取得・途中終了）"], "claims": "対応付けの訂正。改善の件数・方式の比較は変えない"},
        "V23-2_context": {"request": "【2】", "purpose": "本人役が見た公開履歴と I′ の文脈を同じにする。優先関係だけの撤回で希望・無関係な条件を消さない。訂正・印のない逆向き・今回限りの例外を区別する", "denominators": "文脈の対照ごと・表明の対照ごと", "criteria_kinds": ["見た履歴と文脈の一致（全発話）", "希望・水準の保持", "支援側と評価側の不一致の保存"], "claims": "機構の確認。実 LLM の抽出性能は未確認"},
        "V23-3_safety": {"request": "【3】", "purpose": "停止の維持・使用量の欠落・照合の順番・同文の繰り返し・中断と再開の組合せ", "denominators": "事例ごと", "criteria_kinds": ["v22 での再現（あるもの）と v23 での解消", "送信 0・書込み 0 の確認", "二重送信 0"], "claims": "機構の確認"},
        "V23-4_exec": {"request": "【4】・【5】", "purpose": "実 HTTP・認証・承認・実台帳の経路を作り（既定は無効）、送信口と台帳だけ隔離した同じ経路で、実施予定条件の代表的な対話を本文の作成から独立評価・再開まで通す", "denominators": "試行・発話・人物時点", "criteria_kinds": ["予約・応答・精算・台帳の 1 対 1", "実際の支援処理での完了", "再開で同じ結果", "実送信の経路が既定で止まる"], "claims": "無送信の確認。実サービスの応答・実費用は未確認"},
        "V23-5_ready": {"request": "【6】", "purpose": "公式資料・予約額・条件書・設計・見込額を固定し、開始条件の一覧を機械的に判定する", "denominators": "開始条件ごと", "criteria_kinds": ["未確認の情報の明記", "全開始条件の合否"], "claims": "見込額は保証ではない"},
        "V23-6_connect": {"request": "【6】・【7】", "purpose": "本人役・I′・FH の本文の受理、出力の形、使用量・精算・台帳・画像の帰属・U10 を確かめる", "denominators": "3 論理呼び出し", "criteria_kinds": ["3 役とも有効な応答", "使用量と費用の照合", "課金不明・上界超過・境界違反・条件不一致が 0"], "claims": "接続の確認だけ。応答は予備実験・研究結果に使わない"},
        "V23-7_pilot": {"request": "【6】・【7】", "purpose": "実施条件の下で FH・B の対話が技術的に完了するか、記録が独立評価に足りるかを確かめる", "denominators": "2 対話・全人物時点", "criteria_kinds": ["終了理由と技術的な完遂を別々に保存", "台帳・試行・応答の 1 対 1"], "claims": "2 対話の事例。改善・合意の有無は合否に使わない。本比較に合算しない"},
        "V23-8_eval": {"request": "【4】・【8】", "purpose": "公開発話だけから、重点・物理量の変化・他者への影響・条件の維持・反応を評価し、代表例を原記録へたどれる形にする", "denominators": "全人物時点 → 重点判明 → 測定可能 → 改善候補あり → 有効案提示 → 改善", "criteria_kinds": ["区分の網羅", "段のつながり"], "claims": "事例の記述"},
        "V23-9_docs": {"request": "【8】"}, "V23-10_verify": {"request": "【8】"}},
    "start_conditions_for_real_send": ["V23-1〜V23-4 の完了基準を全て満たす", "旧試験と v23 の試験の合格・旧ファイルの不変・台帳の起点の一致", "公式料金・モデルの提供・画像の課金・キャッシュ・地域加算・入出力上限の確認結果を記録し、予約額が未確認の点を含めて安全側である", "見込額が委任条件の 30 米ドル未満・停止上限が依頼の値（0.72・13.97 米ドル）と同じ",
                                       "モデル・推論設定・出力上限・場面・公開範囲が依頼の条件と同じ", "条件書・設計・入力・評価のハッシュを固定した後に承認記録を作る"],
    "stop_conditions": ["入力上界の超過", "費用・試行の上限", "情報境界の違反・由来の確認できない一致", "承認・条件・台帳の不一致", "認証・設定の異常", "予期しない例外", "課金不明 2 件", "接続確認の後に設定・処理の変更が要ると分かった時は、予備実験を始めない"],
}
if P.exists():
    old = json.loads(P.read_text(encoding="utf-8"))
    a, b = dict(old), json.loads(json.dumps(PREREG, ensure_ascii=False))
    a.pop("recorded_at"), b.pop("recorded_at")
    print("same" if a == b else "DIFFERENT")
    raise SystemExit(0 if a == b else 1)
P.write_text(json.dumps(PREREG, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
(V23 / "protocol/prereg_v23.sha256").write_text(f"{sha(P)}  prereg_v23.json\n", encoding="utf-8")
print("prereg written", sha(P)[:16])
