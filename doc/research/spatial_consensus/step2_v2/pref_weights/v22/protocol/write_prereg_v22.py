"""pw-dev-v22 の事前登録（prereg_v22.json）を一度だけ書く（内容が違えば止まる）。作業単位の目的・分母・基準の種類・主張の範囲。
単位ごとの細かい条件は、その単位の本実行の前に protocol/conditions/<単位>.json へ一度だけ書く。条件の前の試しは dev_trials_v22.jsonl、条件の後の追加・修正は posthoc_additions_v22.json に分け、元の判定は残す。"""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
V22 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v22"
P = V22 / "protocol/prereg_v22.json"
req, st = V22 / "protocol/evaluator_only/request_pw_v22_2026-12-22.md", V22 / "protocol/start_state_pw_v22.json"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
PREREG = {
    "version": "prereg-pw-v22", "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "dev_run_id": "pw-v22-20261222a",
    "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req), "normal_copy": "protocol/request_pw_v22_2026-12-22.md（識別値 1 か所だけを伏せた写し）"}, "start_state": {"path": str(st.relative_to(ROOT)), "sha256": sha(st)},
    "scope": {
        "in": "実 LLM 自然対話の実施に向けた局所修正（別版 consensus_w22）、必要条件なしの条件での追跡、実施用の処理の無送信の確認、実施条件案と見積り、研究記録",
        "out": ["研究 API の実行・実 LLM の接続確認・予備実験・自然対話", "実台帳への書き込み・実の承認記録の作成", "実認証情報の取得・使用", "追加の課金・コミット・プッシュ", "外部照会（単価は既存の確認記録の暫定値。最新の情報は未確認と記す）",
                "集約式・ベイズ更新・満足度の尺度・編集数の上限・候補集合 CS2 の生成条件の変更", "主要評価指標・公開／非公開の条件（U10）・終了の規則の変更", "doc/thesis_submission/・doc/kuisthesis/・output/seminar_2026-12-22/ の変更", "正式採用・実行可能の判定"],
        "send_rule": "全ての実行で PLAZA_API_DISABLED=1。PLAZA_STEP2_REAL_API は設定しない。実送信は無効のまま（偽の HTTP だけ）。今回の研究 API の承認額は 0 米ドル"},
    "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検（人手の確認ではない）", "note": "期待・台本・模擬の抽出・評価側の読みの規則は AI が作る。既存結果（v21 の終了後の再照合・査読後の分析）を参照した開発診断で、独立した確認用データでの検証ではない"},
    "fixed": {"kept_unchanged": ["v21 以前のコード・条件書・原結果・採点・判定・変更履歴・凍結・manifest", "v21 終了後の訂正・査読対応（開始時の版を docs_at_start に保存）", "API 台帳（開始時 8,879 行）", "v19 の統制比較の探索的な位置付け、v20 の訂正、v21 の不合格 4 項目と PH21-1〜8"],
              "new_versions": "v22 の規則・設定・指示文・評価の案は全て未採用の開発設定", "failures_not_converted": "不正・失敗・必要条件なし・既充足 0 件・測定不能・重点不明を、成功・失敗・維持・悪化・受容・空の根拠に変換しない",
              "no_tuning_on_results": "方式の選択結果を見て、候補集合・尺度・しきい値・比較条件・台本を調整しない。改善・方式の差の発生を合格の基準にしない"},
    "evidence_classes": {"mechanism_control": "部品・異常経路の対照（期待を先に書く）", "integration_mock": "実際の支援・候補生成・選択・検証・適用・画像の経路に、応答だけを模擬した対話", "fake_http": "実施用の処理を、送信の直前の HTTP の関数だけ偽にして通す。承認・台帳は隔離した模擬",
                         "stub": "選択の中身を見ない代用の支援処理（異常経路・通算・本文の大きさ）", "natural_dialogue": "自然対話（実行しない）"},
    "units": {
        "V22-1_ifail": {"request": "【3】①", "purpose": "I′ が 2 試行とも技術失敗した時、終了判定・提案へ進まず未完了で止める。v20 の経路（記録の後に進む）を再現し、別版で直す", "denominators": "失敗の形（応答なし・形式不正・混在・1 回目だけ）× 場面（初発・受容の巡）、正常な区分 5 種", "criteria_kinds": ["旧い経路の再現", "停止と記録", "再開後の上限", "正常な区分との区別"], "claims": "機構の確認"},
        "V22-2_resume": {"request": "【3】②", "purpose": "状態を残したまま実行条件を変えて再開した時、状態・応答・適用済みの提案の読み込みの前に止まる。同じ条件では送り直し・二重適用なしに再開する", "denominators": "変える条件の種類ごと", "criteria_kinds": ["v21 の経路での再現", "読み込みの前の停止（状態・台帳が変わらない・送信 0）", "同じ条件での再開"], "claims": "機構の確認"},
        "V22-3_fhform": {"request": "【3】③", "purpose": "FH の最終本文が、検証の要求する形（op・操作別の必須欄・ID・status と ops）を明示する。下位の欄の型不正・検証中の例外で応答・試行・精算を失わない", "denominators": "出力の形の対照ごと", "criteria_kinds": ["本文と検証の対応の照合", "形ごとの区分", "例外での記録の保持"], "claims": "機構の確認。実 LLM が形を守るかは未確認"},
        "V22-4_boundary": {"request": "【3】④", "purpose": "本人役の公開発話の再利用と、私的資料の直接の混入を、由来（発話 ID・人物・時点・公開経路）で分ける。確認できない一致は止める。違反・承認の不一致・台帳の不一致の後は後続を始めない", "denominators": "由来の対照ごと・停止の種類ごと", "criteria_kinds": ["正規の再利用が通る", "混入・由来不明が止まる", "後続 0・再開しても 0"], "claims": "機構の確認"},
        "V22-5_evalref": {"request": "【2】", "purpose": "参考項目の木の由来・移植・範囲・距離の対応を別版で直す。訂正・撤回・単なる逆向きの比較で、支援側の記録と評価側の読みを照合する", "denominators": "配置の対照・表明の対照ごと", "criteria_kinds": ["既存木のみ・新植のみの区別", "一致・不一致の保存"], "claims": "読みの規則の確認。解釈が分かれる点は判断事項"},
        "V22-6_trace": {"request": "【1】・【2】", "purpose": "必要条件なしの実施予定条件で、発話から評価までを同じ対話・試行・基準案で追跡する", "denominators": "全人物・時点 → 重点判明 → 測定可能 → 改善候補あり → 有効案提示 → 改善。他者の希望への影響と、公開で明示された既充足条件の維持は別の分母", "criteria_kinds": ["段のつながり", "区分の網羅", "共通の参照候補集合", "FH に B の内部情報がない"], "claims": "人工的に固定した抽出・台本の反応による統合確認。方式の差・頻度は主張しない"},
        "V22-7_exec": {"request": "【4】", "purpose": "実施用の処理を、送信の直前だけ偽にして通す。承認・台帳・費用停止・課金不明・中断と再開", "denominators": "事例ごと（正常・中断・停止・違反）", "criteria_kinds": ["予約・送信・応答・精算・台帳の 1 対 1", "上限を超えない", "照合の違反で送信 0", "再開後の状態の維持"], "claims": "無送信の確認。実認証・実サービスの応答・実費用は未確認"},
        "V22-8_plan": {"request": "【5】", "purpose": "変更後の最終入力から、接続確認・予備実験・本比較の費用・時間・停止条件を更新する", "denominators": "実施単位ごと", "criteria_kinds": ["見込額と停止上限を分ける", "未確認の情報を明記する"], "claims": "見積り。承認を兼ねない"}},
}
if P.exists():
    old = json.loads(P.read_text(encoding="utf-8"))
    a, b = dict(old), json.loads(json.dumps(PREREG, ensure_ascii=False))
    a.pop("recorded_at"), b.pop("recorded_at")
    print("same" if a == b else "DIFFERENT")
    raise SystemExit(0 if a == b else 1)
P.write_text(json.dumps(PREREG, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
(V22 / "protocol/prereg_v22.sha256").write_text(f"{sha(P)}  prereg_v22.json\n", encoding="utf-8")
print("prereg written", sha(P)[:16])
