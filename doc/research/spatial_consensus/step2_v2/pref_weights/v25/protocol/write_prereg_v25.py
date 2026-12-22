"""pw-dev-v25 の事前登録（prereg_v25.json）を一度だけ書く（内容が違えば止まる）。作業単位の目的・分母・完了基準の種類・主張の範囲と、実送信の開始条件・停止条件。
単位ごとの細かい条件は、その単位の本実行の前に protocol/conditions/<単位>.json へ一度だけ書く。条件の前の試しは dev_trials_v25.jsonl、条件の後の追加・修正は posthoc_additions_v25.json に分け、元の判定は残す。"""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
V25 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v25"
P = V25 / "protocol/prereg_v25.json"
req, st = V25 / "protocol/request_pw_v25_2026-12-22.md", V25 / "protocol/start_state_pw_v25.json"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
PREREG = {
    "version": "prereg-pw-v25", "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "dev_run_id": "pw-v25-20261222a",
    "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}, "start_state": {"path": str(st.relative_to(ROOT)), "sha256": sha(st)},
    "scope": {
        "in": "v24 の終了後の再照合で分かった点の局所修正（別版 consensus_w25）、公開希望の評価方法の案、舗装の面積の区別と本人役の公開数量の表示案、変更に関係する経路だけの無送信の確認、全ての開始条件を満たした場合だけの I′ 単独の実抽出診断（既知の 5 発話）、設計案、研究記録",
        "out": ["B・FH・本人役による新規の自然対話、本比較 8 対話、5 発話を超える実抽出診断、追加の研究 API 利用", "集約式・ベイズ更新・評価尺度の全面変更、大規模な候補生成・空間編集機能、3D 提示・理由提示・自動再提案",
                "I′ の指示文・構造化仕様・モデル・推論設定の変更、FH への数量情報の追加、支援側の満足度関数の変更（影響と代替案の報告だけ）", "旧コード・条件書・原結果・判定・承認記録・停止記録・台帳の既存の行の変更、U10 と検査対象の縮小",
                "doc/thesis_submission/・doc/kuisthesis/・発表スライドの変更、コミット・プッシュ"],
        "send_rule": "無送信の全ての実行で PLAZA_API_DISABLED=1。実送信は、今回の依頼に基づく実の承認記録・PLAZA_STEP2_REAL_API が実行 ID と一致・PLAZA_API_DISABLED が未設定・全照合の合格がそろった run の命令だけ"},
    "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検（人手の確認ではない）", "note": "公開発話の希望の整理と 5 発話の期待は開発担当（AI）が作る。独立した人手の正解ではなく、精度の推定に使わない。支援側の抽出結果・重み・採点を正解の代わりに使わない"},
    "fixed": {"kept_unchanged": ["v24 以前のコード・条件書・原結果・採点・判定・変更履歴・承認記録・停止記録・manifest（v24 の Q6 の不合格・P6 の原判定・事後整理 8/9 を含む）", "v24 の終了時の文書 7 件の写しと、その後の訂正の区別", "API 台帳の開始時までの 8,916 行"],
              "new_versions": "v25 の規則・表示・評価の案は全て未採用の開発設定", "failures_not_converted": "打切り・空・形式不正・通信失敗・未対応・未確定・測定不能を、希望なし・達成・受容・維持の根拠に変換しない",
              "no_tuning_on_results": "診断の応答を見て、指示文・期待・評価基準・上限を変えない。既知の発話を使った規則の修正は開発確認であり、性能の検証ではない"},
    "evidence_classes": {"mechanism_control": "部品・異常経路の対照（期待を先に書く）", "saved_data_check": "v24 の保存済みの発話・配置・応答の読み直し（新しい送信なし）", "integration_mock": "模擬の応答・隔離した送信口と台帳での通し", "extraction_diagnosis": "I′ 単独の既知の 5 発話の実送信（開発診断。精度・方式の優劣・4,000 の十分性の一般化に使わない）"},
    "units": {
        "V25-1_fail": {"request": "【2】", "purpose": "応答を受信した打切り・正常な空・形式不正・通信失敗・課金不明・認証や内部の異常を区別し、停止と試行上限が再開で解除されないことを確かめる", "denominators": "事例ごと", "criteria_kinds": ["v24 の記録での誤分類の再現", "v25 での区分", "再試行の可否", "再開後の維持"], "claims": "機構の確認"},
        "V25-2_match": {"request": "【3】", "purpose": "参照候補集合の再利用と、試行ごとの基準案 ID・提示案 ID・反応先を分けて照合する", "denominators": "提案試行ごと・違反の対照ごと", "criteria_kinds": ["v24 の P006〜P010 の不一致の再現と解消", "誤った ID・古い案への反応・名指しの相違・適用の不一致の検出", "対話間の保存先の衝突なし"], "claims": "機構の確認。v24 の元の Q6 の不合格は変えない"},
        "V25-3_wishes": {"request": "【4】", "purpose": "公開発話 22 件から、人物・根拠・対象・範囲・方向・種類・期間を分けた希望の整理を作り、規則の読みの変更前後と配置の測定を対応づける", "denominators": "発話 22・人物時点 20・希望ごと", "criteria_kinds": ["根拠の部分文字列の機械照合", "同じ項目の複数の希望が残ること", "確定できないものを未確定・未対応・測定不能に残すこと"], "claims": "開発担当による読み直しの事例記述。独立した注釈ではない"},
        "V25-4_paving": {"request": "【4】", "purpose": "舗装の総面積・障害物等を除いた面積・幅 6 m の最大連結面積を分け、本人役の表示案と測定の一致を無送信で確かめる", "denominators": "v24 の有効案ごと", "criteria_kinds": ["3 つの面積の再計算の一致", "実送信本文に含まれていた情報の確認", "表示案と測定の一致"], "claims": "表示案は未採用。人の理解への効果は未検証"},
        "V25-5_integ": {"request": "【5】", "purpose": "今回の変更に関係する経路を代表例で通す", "denominators": "代表例ごと", "criteria_kinds": ["発話から独立評価までの対応", "未対応を達成にしないこと", "U10・送信禁止・承認照合の維持"], "claims": "無送信の確認"},
        "V25-6_ready": {"request": "【6】・【7】", "purpose": "5 発話の入力の復元・由来の照合・期待・送信本文・見積り・開始条件を、送信の前に固定する", "denominators": "5 発話・開始条件ごと", "criteria_kinds": ["round0-X の本文が出力上限以外で元の実送信本文と一致", "含めてはいけない情報の不在", "全開始条件の合否"], "claims": "見込額は保証ではない"},
        "V25-7_diag": {"request": "【7】", "purpose": "条件が全て成立した場合だけ、round0-X を先に、続いて残る 4 件を送る", "denominators": "5 論理呼び出し・最大 10 試行", "criteria_kinds": ["応答・使用量・精算・台帳の 1 対 1", "停止条件の遵守"], "claims": "既知の 5 発話での動作確認"},
        "V25-8_diageval": {"request": "【8】", "purpose": "原応答・希望・記録・採点への適用可能性を発話ごとに対応づける", "denominators": "事前に書いた希望ごと", "criteria_kinds": ["取得・未取得・誤解釈・規則補完の区別", "比較証拠のない発話で優先・重みの変化を作らないこと"], "claims": "事例の記述"},
        "V25-9_docs": {"request": "【8】・【9】"}, "V25-10_verify": {"request": "【9】"}},
    "start_conditions_for_real_send": ["V25-1・V25-2・V25-5・V25-6 の完了基準を満たす", "旧ファイルの不変・台帳の起点の一致・v25 の試験の合格", "当日の公式資料で、モデル・料金・処理区分・キャッシュ・地域加算・入出力上限を確認し、5 件の実本文で予約額を見積り直す",
                                       "計 5 論理呼び出し・最大 10 試行・停止上限 1.20 米ドルの中で、少なくとも各 1 試行の最大費用が確保できる", "モデル・推論設定・出力上限 4,000・処理区分・画像なしが依頼の条件と同じ", "条件書・本文・期待・評価基準のハッシュを固定した後に、今回の依頼を根拠とする承認記録を作る", "実保存先が未使用で、旧承認・旧残額を参照しない"],
    "stop_conditions": ["round0-X が 2 試行とも技術失敗、または初回の確認が不成立（残る 4 件を送らない）", "通信・課金不明・429 が通算 2 件（留保し再送しない）", "入力上界の超過、費用・試行の上限、情報境界の違反、承認・版・台帳の不一致、認証・設定の異常、予期しない内部例外", "条件・公開情報の重要な変更、モデル変更、上限の増額が必要になった時は送信せず報告する"],
    "retry_rule": "再試行は打切り・空の本文・形式不正だけ（各論理呼び出し最大 2 試行）。正常な空の抽出・意味上の誤り・取得漏れは結果として保存し、再試行しない",
}
if P.exists():
    old = json.loads(P.read_text(encoding="utf-8"))
    a, b = dict(old), json.loads(json.dumps(PREREG, ensure_ascii=False))
    a.pop("recorded_at"), b.pop("recorded_at")
    print("same" if a == b else "DIFFERENT")
    raise SystemExit(0 if a == b else 1)
P.write_text(json.dumps(PREREG, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
(V25 / "protocol/prereg_v25.sha256").write_text(f"{sha(P)}  prereg_v25.json\n", encoding="utf-8")
print("prereg written", sha(P)[:16])
