"""pw-dev-v24 の事前登録（prereg_v24.json）を一度だけ書く（内容が違えば止まる）。作業単位の目的・分母・完了基準の種類・主張の範囲と、実送信の開始条件・停止条件。
単位ごとの細かい条件は、その単位の本実行の前に protocol/conditions/<単位>.json へ一度だけ書く。条件の前の試しは dev_trials_v24.jsonl、条件の後の追加・修正は posthoc_additions_v24.json に分け、元の判定は残す。"""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
V24 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v24"
P = V24 / "protocol/prereg_v24.json"
req, st = V24 / "protocol/request_pw_v24_2026-12-22.md", V24 / "protocol/start_state_pw_v24.json"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
PREREG = {
    "version": "prereg-pw-v24", "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "dev_run_id": "pw-v24-20261222a",
    "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}, "start_state": {"path": str(st.relative_to(ROOT)), "sha256": sha(st)},
    "scope": {
        "in": "v23 で残った点の局所修正（別版 consensus_w24）、実送信の開始・停止・再開の修正、変更の影響が及ぶ範囲の無送信の確認、全ての開始条件を満たした場合だけの接続確認 3 論理呼び出しと予備実験 2 対話、独立評価、研究記録",
        "out": ["本比較 8 対話・追加反復・大規模な機能拡張・3D 提示・集約式と重み更新方式の変更", "I′ の指示文・ベイズ更新・評価尺度・候補集合 CS2 の生成条件・編集数の上限の変更", "旧コード・条件書・原結果・採点表・実行 ID・承認記録・停止記録・台帳の既存の行の変更", "U10 と検査対象の変更",
                "doc/thesis_submission/・doc/kuisthesis/・提出用修論・発表スライドの変更", "コミット・プッシュ"],
        "send_rule": "無送信の全ての実行で PLAZA_API_DISABLED=1。実送信は、今回の依頼に基づく実の承認記録・PLAZA_STEP2_REAL_API が実行 ID と一致・PLAZA_API_DISABLED が未設定・全照合の合格がそろった real の命令だけ"},
    "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検（人手の確認ではない）", "note": "期待・台本・模擬の抽出・評価側の読みの規則は AI が作る。語の規則で出した候補は、人手で確認した判断と区別する"},
    "fixed": {"kept_unchanged": ["v23 以前のコード・条件書・原結果・採点・判定・変更履歴・凍結・承認記録・停止記録・manifest", "v23 終了時の文書 8 件の写し（docs_at_close_v23.json.gz）と、その後の訂正の区別", "API 台帳の開始時までの 8,879 行"],
              "new_versions": "v24 の規則・設定・評価の案は全て未採用の開発設定", "failures_not_converted": "不正・失敗・必要条件なし・既充足 0 件・測定不能・照合不能・探索打切り・重点不明・反応未取得を、成功・失敗・維持・悪化・受容・空の根拠に変換しない",
              "no_tuning_on_results": "方式の選択結果・対話の内容を見て、候補集合・尺度・しきい値・指示文・条件を調整しない。改善・合意・方式の差の発生を合格の基準にしない"},
    "evidence_classes": {"mechanism_control": "部品・異常経路の対照（期待を先に書く）", "integration_mock": "実施予定条件・実際の支援処理・模擬の応答・隔離した送信口と台帳での通し", "connection_check": "実サービスへの接続確認（3 論理呼び出し。研究結果に使わない）", "pilot": "本比較から独立した探索的な予備実験（FH・B 各 1 対話。頻度・優劣・一般化は主張しない）"},
    "units": {
        "V24-1_prefs": {"request": "【2】①", "purpose": "優先だけの撤回で、対象の比較を特定できる時はその比較だけを取り消し、特定できない時は未確定として記録し何も消さない（支援側・評価側の両方）", "denominators": "対照の事例ごと", "criteria_kinds": ["v23 での一括消去の再現", "対象だけの取り消し", "希望・数量条件・他の比較の保持", "希望自体の撤回との区別", "V2・V3・V5 の旧結果と同じ"], "claims": "機構の確認。実 LLM の抽出性能は未確認"},
        "V24-2_match": {"request": "【2】②", "purpose": "独立評価と実適用の対応を、基準案・名指し ID・物理配置・候補別採点・実際の適用結果から独立に照合する", "denominators": "提案試行ごと・候補ごと", "criteria_kinds": ["基準案 ID と試行番号が違う場合の v23 の誤判定の再現と v24 での解消", "わざと壊した記録の検出", "照合不能・探索打切り・候補なしの区別"], "claims": "機構の確認"},
        "V24-3_safety": {"request": "【3】", "purpose": "新しい実行と承認の対応、内部例外の停止、処理区分の確認、原応答の隔離、停止の維持", "denominators": "事例ごと", "criteria_kinds": ["v23 での再現（あるもの）と v24 での解消", "送信 0・書込み 0", "再開後の停止の維持"], "claims": "機構の確認"},
        "V24-4_exec": {"request": "【4】", "purpose": "実施予定の経路で、送信口と台帳だけを隔離した通し確認（開始・停止・再開・接続確認から予備実験への移行・独立評価まで）", "denominators": "試行・発話・人物時点", "criteria_kinds": ["予約・応答・精算・台帳の 1 対 1", "実際の支援処理での完了", "再開で同じ結果", "送信禁止の再投入なし"], "claims": "無送信の確認。実サービスの応答・実費用は未確認"},
        "V24-5_ready": {"request": "【4】・【5】", "purpose": "当日の公式資料・処理区分・画像の入力上界・予約額・条件書・設計・評価方法・見積りを固定し、開始条件を機械的に判定する", "denominators": "開始条件ごと", "criteria_kinds": ["未確認の情報の明記", "全開始条件の合否", "実保存先の未使用"], "claims": "見込額は保証ではない"},
        "V24-6_connect": {"request": "【5】・【6】", "purpose": "本人役の初発・I′・FH の本文の受理、出力の形、実使用量・処理区分・精算・台帳・画像の帰属・U10 を確かめる", "denominators": "3 論理呼び出し", "criteria_kinds": ["3 役とも有効な応答", "使用量・処理区分・費用・台帳の照合", "課金不明・上界超過・内部例外・境界違反・条件不一致が 0"], "claims": "接続の確認だけ。応答は予備実験・研究結果に使わない"},
        "V24-7_pilot": {"request": "【5】・【7】", "purpose": "実施条件の下で FH・B の対話が技術的に完了するか、記録が独立評価に足りるかを確かめる", "denominators": "2 対話・全人物時点", "criteria_kinds": ["終了理由・明示受容・技術的な完遂を別々に保存", "台帳・試行・応答の 1 対 1"], "claims": "2 対話の事例。改善・合意の有無は合否に使わない。本比較に合算しない"},
        "V24-8_eval": {"request": "【7】・【8】", "purpose": "公開発話だけから、重点・物理量の変化・他者への影響・条件の維持・反応を評価し、代表例を原記録へたどれる形にする", "denominators": "全人物時点 → 重点判明 → 測定可能 → 改善候補あり → 有効案提示 → 改善", "criteria_kinds": ["区分の網羅", "段のつながり"], "claims": "事例の記述"},
        "V24-9_docs": {"request": "【8】"}, "V24-10_verify": {"request": "【8】"}},
    "start_conditions_for_real_send": ["V24-1〜V24-4 の完了基準を全て満たす", "旧試験（変更の影響が及ぶ範囲）と v24 の試験の合格・旧ファイルの不変・台帳の起点の一致", "当日の公式資料で、モデル・料金・処理区分・画像の課金・キャッシュ・地域加算・入出力上限を確認し、画像の入力上界の根拠と予約額が送信前に確保できる",
                                       "見込額が 30 米ドル未満・停止上限が依頼の値（0.72・13.97 米ドル）と同じ", "モデル・推論設定・出力上限・場面・公開範囲が依頼の条件と同じ", "条件書・設計・入力・評価のハッシュを固定した後に、今回の依頼を根拠とする承認記録を作る", "開始の確認の後も、実保存先が未使用である"],
    "stop_conditions": ["入力上界の超過", "費用・試行の上限", "情報境界の違反・由来の確認できない一致", "承認・条件・台帳の不一致", "認証・設定の異常（処理区分の不一致を含む）", "予期しない内部例外", "通信結果・課金不明が通算 2 件（接続確認では 1 件でも次の単位へ進まない）", "接続確認の中で設定・処理の変更が要ると分かった時は、残りの実呼び出しと予備実験を始めない"],
}
if P.exists():
    old = json.loads(P.read_text(encoding="utf-8"))
    a, b = dict(old), json.loads(json.dumps(PREREG, ensure_ascii=False))
    a.pop("recorded_at"), b.pop("recorded_at")
    print("same" if a == b else "DIFFERENT")
    raise SystemExit(0 if a == b else 1)
P.write_text(json.dumps(PREREG, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
(V24 / "protocol/prereg_v24.sha256").write_text(f"{sha(P)}  prereg_v24.json\n", encoding="utf-8")
print("prereg written", sha(P)[:16])
