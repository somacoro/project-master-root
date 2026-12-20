"""pw-dev-v14 の事前条件（作業単位・診断条件・期待結果・採点方法・分母・比較対象）。実装と計算の前に一度だけ保存する。既にあれば上書きしない。
保存後に足した・変えた条件は protocol/posthoc_additions_v14.json に、理由と「その時点で見ていた結果」とともに分ける。"""
import json, hashlib, datetime
from pathlib import Path
V14 = Path("/Users/coro/project-master-root/doc/research/spatial_consensus/step2_v2/pref_weights/v14")
out = V14 / "protocol/prereg_v14.json"
if out.exists():
    print("prereg exists (kept)", hashlib.sha256(out.read_bytes()).hexdigest()[:12]); raise SystemExit
V13R = "doc/research/spatial_consensus/step2_v2/pref_weights/v13/runs/pw-v13-20261220a"
P = {
 "version": "prereg-pw-v14", "saved_before_implementation": True,
 "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
 "scope": "無送信の開発・検証（PLAZA_API_DISABLED=1）。新規研究 API・実LLM 抽出／対話・本比較・外部送信・課金・コミット・プッシュはしない。U10・採用済みの研究方針・公開／非公開条件・ベイズ更新の尤度・仮説空間・人物間集約・選択順序は変えない。v13 までのコード・原結果・条件書・採点値・凍結・台帳は保持し、v14 は consensus_w14／analysis/spatial_step2_pw_v14*.py／v14/runs/ に置く",
 "not_used_for_tuning": "本比較用のペルソナ・発話・評価結果、1 班 × 3 班・1 班 × 5 班の確認用の場面は、置き場・閾値・候補生成規則・解釈規則の調整に使わない。開発例（v12・v13 の人工例、H2-7 の X・Y、L 字型、2 × 3 の人工例）は確認用に数えない",
 "run_dir": "v14/runs/pw-v14-20261221a",
 "units": {
  "V14-0_start": {"what": "開始状態・依頼の写し・ハッシュ（protocol/start_state_pw_v14.json）・この条件書", "done_when": "保存済み"},
  "V14-1_eval_fix": {
    "tasks": "RES-06・11、IMP-05", "compare_to": f"{V13R}/h2/compare/h7_controlled_eval.rerun1.json と evaluator_only/h7_independent_eval.rerun1.json（変えない）",
    "fix": "evaluate14 は配置ごとに内容の鍵（配置 JSON の正規形＝物体 ID・種類・位置・向き・置き場・由来に関わる ID、領域の形と variant）＋環境の鍵＋項目＋範囲＋測定定義の版でだけ値を再利用する。参照測定（毎回新しい評価器・キャッシュなし）を別に持つ",
    "checks": ["C1 異なる配置の測定値が混ざらない（基準・次案・候補を同じ評価器で測り、参照測定と全件一致）",
               "C2 同一案が前巡の次案と次巡の基準案で一致", "C3 評価順序を逆にしても一致", "C4 キャッシュを使わない参照測定と一致",
               "C5 物理配置（physical_key）が同じでも由来が違う人工の 2 配置（既存木を撤去してその位置に新植 vs 初期配置）で、planted_trees・trees_preserved が区別され、内容の鍵が異なる",
               "C6 本比較に要る測定（新植・木の近くの席・屋根下の席・ステージ・中央との接続・地表／舗装・舗装面での中央通過・芝生・席）が、該当物体を足した人工の案で基準案から変化し、参照測定と一致",
               "C7 支援側（pipeline13 の _Eval13、identity_key／physical_key の鍵）でも、H2-7 の巡 0〜2 の CS0 候補の一部（各巡の先頭 300 件と選択案）で参照測定と一致するか（支援側の不一致があれば記録し、選択の再計算は別判断）"],
    "expected": {"Y-c2（西の新植、B）": "基準→次案が 0→1、1→3、3→3（保存配置の 0・1・3・3 本と一致）", "X-c2（屋根下の席、B）": "B は屋根を足していないので 0→0 が 3 時点",
                 "FH（模擬）巡 1": "無効案（roof_on_lawn）は基準案に置き換えず invalid_proposal として除外理由に数える", "旧集計": "改善機会 4・両立候補 4・選択 2、副指標 2/3 は、測定の修正・失敗分類の修正・重点の出所の修正の各段で別々に再集計し、一括の改善効果としない"},
    "fixed_inputs": "v13 の DEV_SCRIPT（公開発話）、_history_proposals.json（基準案・選択案）、evaluator_only/h7_evaluator_conditions.json（評価側の条件）。候補は enumerate13 で同じ設定から再生成し、v13 の cand_log の set_hash・件数と一致を確かめてから使う",
    "outputs": "evaluator_only/v13_reeval/（評価側）。公開項目だけの保存物と分ける"},
  "V14-2_focus_denominators": {
    "focus_rules_evaluator": {"explicit_unique": "『一番／特に／何より X が大事・ほしい』→ X が唯一の重点",
                              "pair": "『B より A を優先・大事・重視』→ 項目対 A≻B。その時点の本人の公開の希望項目（評価側の語の規則で数える）が A・B の 2 つだけなら A を唯一の重点（pair_complete）。3 つ以上なら項目対だけで重点不明",
                              "indirect": "『A を削ってまで B はいらない・なくていい』→ 間接比較（A を守る）として項目対に記録。唯一の重点は導かない（重点不明）",
                              "persistence": "『今後も／これからも』→ 継続。『今回は』→ その時点だけ。どちらもない → 述べた直後の時点だけ有効で、後の時点は unknown_persistence（重点不明の一種として別に数える）",
                              "reversal": "同じ人物の後の比較が向きを逆にしたら後のものに替える", "withdrawal": "『〜はもういい／取り下げ』→ その項目の重点を外す",
                              "scope": "範囲の語（東西南北・中央）が付いた項目はその範囲で測る。付かなければ全域",
                              "unknown": "重点不明の時は評価側の私的条件へ置き換えない（別の集計として (b) を併記する）"},
    "focus_controls": "明示比較・間接比較・範囲つき・反転・撤回・持続性不明・今回だけ・唯一の重点・複数の重点を含む少数の人工の対照（評価側の規則だけで期待を決める）",
    "categories": ["focus_improved", "level_target_sufficiency_met", "other_own_improved/maintained/worsened", "others_satisfied_maintained", "others_satisfied_lost", "others_satisfied_zero",
                   "joint_available", "joint_selected", "unsupported", "unevaluable", "no_room", "candidate_shortage", "search_truncated", "invalid_proposal", "technical_failure", "missing", "not_run",
                   "focus_unknown", "multiple_focus", "unknown_persistence"],
    "denominator_chain": "planned → (除外: focus_unknown・multiple_focus・unknown_persistence・unsupported・unevaluable・invalid_proposal・technical_failure・missing・not_run) → evaluable → (no_room・candidate_shortage・search_truncated) → with_opportunity → joint_available（他者の既充足 0 件の時は others_satisfied_zero として別に数える）→ joint_selected",
    "measure_unavailable": "測定不能を維持成功にしない（None は unevaluable）",
    "fh": "FH は直接提案する方式。候補集合内の選択を前提とした指標（改善機会・両立候補）は『共通編集権限での実現可能性』と呼び、FH の『実際の提案結果』（proposed・no_change・invalid・no_agreement・technical_failure）と分けて記録する",
    "cs0_cs1": "共通の評価器で測った結果と、各候補集合での改善機会・選択可能性を分ける",
    "secondary_kept": "v12 の副指標『誰かの未達が改善し、誰の既充足も失われない』を保持し、他者の既充足 0 件の時を別に数える。指標の正式採用は未決のまま"},
  "V14-3_meaning": {
    "tasks": "RES-05、IMP-02・03", "inputs": "v13 H2-2〜H2-4 の原発話・保存記録（入力の組み立ては spatial_step2_pw_v13_h2.py を再利用）",
    "stage": {"case_link": "『中央とつながるステージがほしい』→ stage_center_link だけ。stage_count@中央 を作らない。重み項目・比較の対象・最低水準・操作目標・未達数まで確認",
              "case_place": "『中央にステージを置きたい』→ stage_count@中央", "case_both": "『中央にステージを置いて、広場とつながるようにしたい』のように二つの意味が別々に明示されたら両方を保持（同じ目的群という理由だけで統合しない）"},
    "conditional_negation": {"『席を削ってまで新しい木を増やさなくていいです』": "条件付きで不要 → 保留だけ。全域の新植 0 本以下の上限・向き − の希望・操作優先を作らない",
                             "区別": "増設を要求しない（not_requested）、条件付きで不要（conditional_not_needed→保留）、現在の本数で十分（sufficiency）、追加禁止（prohibit_add→上限＝基準案の値）、存在を望まない（absence→上限 0）、撤去要求（remove_request→権限があれば今回の操作目標、なければ未対応）",
                             "same_utterance": "同じ発話中の独立した確定可能な希望（例: 『芝生は広くしたい。席を削ってまで木を増やさなくていい』の芝生）は保持"},
    "existence_level": {"diagnose": "v13 の exist=0 の 35 件中 13 件と CS0_noexist に最低水準が残った原因を、interpret12 の object_events（source=existence_default）を含めて特定",
                        "fix": "最低水準に由来（existence_default／quantity／maintain_base_value）を付け、existence_level=False は existence_default だけを両経路で無効にする。数量を明示した最低条件は残す"},
    "withdrawal_sufficiency": ["撤回された根拠から派生した比較・最低水準・上限・十分性・条件付き希望・操作目標が失効し、別の発話・別の範囲に独立した根拠がある希望は残る",
                               "物体の撤去・対象変更・範囲変更の後、古い条件が誤って適用されない（対象のない条件は target_missing として未適用）",
                               "十分性は同じ人物・項目・範囲・測定量で照合。受容だけから十分性を作らない。最低条件の充足で追加改善の便益を 0 にしない（効用は尺度の上限まで増える）",
                               "不満・再要求・単なる言及で継続的な重みを上げない（比較証拠だけが重みを動かす）"],
    "regression": "v13 の H2-3 の 18 例・H2-4 の検査を interpret14 で再実行し、期待差（上の修正）以外の差がないこと"},
  "V14-4_iprime14": {
    "what": "I′ 新版（pw-iprime-v14）: 入力仕様・プロンプト・構造化出力のスキーマ・検証・イベント変換・人物別記録への接続。環境で利用可能な項目と操作権限を入力に含め、班案専用の解釈にしない",
    "routes": ["structured（構造化抽出）", "structured_partial_missing（一部欠落）", "empty_evidence（根拠が空の正常応答）", "technical_failure（応答なし・形式不正）", "rule_fulltext_or_span（公開原発話・根拠部分からの追加規則）", "artificial_event（正しい意味を仮定した人工イベント）"],
    "precedence": "構造化結果を基本とする。追加規則は構造化結果に同じ意味の根拠（同じ項目、または同じ種類の物体で span が重なる）がない時だけ足す。矛盾（同じ項目で向きが逆など）は両方を保留にして記録",
    "controls": "新旧項目の 5 対（v13 H2-2 と同じ）× 明示継続・反転・今回だけ・持続性不明・間接比較・表明なし・訂正／撤回。新規項目どうしの最小の対照（屋根下の席 vs 新植、ステージ接続 vs 舗装の面）",
    "next_round": "継続・反転は、新しい選好証拠を加えない次巡の B の重みを記録（記録の残存だけでなく）",
    "renorm_vs_bayes": "比較証拠のない項目追加による 1/K の再正規化と、比較証拠による更新（差分）を分けて表にする",
    "expected_from_spec": "期待する意味・状態・適用範囲・期限・達成条件は原発話と事前仕様から固定し、変換処理の出力から正解を作らない。許容される複数解釈は列挙して下流の結果を分ける",
    "claim_limit": "模擬応答での確認まで。実LLM の抽出性能は主張しない"},
  "V14-5_scale_diag": {
    "inputs": "v13 H2-7 の人物 Y（巡 1、P001 → P002、B の重み 席 0.633・新植 0.367、新植 2 本を選択）、v12 W7 の L 字型の保存出力、必要最小の人工対照",
    "trace": "物理量・範囲・満足度・正規化上限、1 編集の変化量と頭打ち、人物別重みと各項目の寄与、未達数（最低・上限・維持・操作目標）、集約（F＝平均＋smoothmax）・編集ペナルティ M・同点、上位候補・代表的な不採用候補・最終選択",
    "sensitivity": "現行の固定尺度を基準に、(s1) 本人が明示した目標・十分性を上限にする尺度、(s2) 代表的な編集量（1 編集の増分をそろえる）尺度を、一つずつ切り替える。尺度・最低条件・重み・候補生成を同時に変えない。結果を見て尺度を調整しない",
    "k_limits": "K=10 の等重み 1 仮説、K≥11 の適用不能の発生条件と処理結果。適用不能な人物を含む B の選択は status=not_applicable として通常の比較に数えない（集約は変えない）。項目削減・仮説空間の変更・A への代替は判断案として示すだけ",
    "lshape": "v12 W7 の保存出力（実配置）と、v13 の人工の数値例を区別して表にする"},
  "V14-6_apply_consistency": {
    "what": "pipeline13 の選択後の SW.apply_edits と permissions13.apply13 の照合。候補生成・採点・選択・適用・提示・配置図・保存・再開で配置・物体 ID・由来・権限・環境の鍵が一致すること",
    "cases": ["上限到達時の追加と撤去の併用", "操作順の入れ替え", "名指し物体の移動と新規追加", "撤去した ID の再利用防止", "物体の利用不可・種類別・個体別の権限", "複数編集の一部が不成立", "古い候補・別環境の候補の拒否"],
    "rule": "一部だけ適用された状態を有効な次案にしない。失敗理由を記録し、整合した確定状態を保つ",
    "saved_examples": "v13 H2-7 の履歴（P001〜P003）と H2-2 の対話で、選択候補の state と適用後の state の一致を確認した範囲を報告",
    "image": "公開配置図は実際に適用した確定配置から生成。配置・公開環境・画像生成条件の版と画像のハッシュを記録し、選択・適用・保存・再開・提示の各時点で一致を確認。屋根の下のベンチ・机・支柱・ステージの向きが識別できること。論文用の解説・評価結果・方式名・達成判定を提示画像に入れない。3D 描画・Unity・3D 画像の対話は行わない"},
  "V14-7_runner": {
    "what": "本人役（偽）・I′（模擬）・候補生成・選択・FH（模擬）・配置更新・表示・反応・独立評価・終了判定・保存再開を一連の無送信の処理として動かす（runner14）",
    "common": "同一公開履歴の CS0・CS1 × A・B・E で、公開履歴・人物別希望・基準案・尺度・幾何条件・集約・編集費用・同点規則をそろえる。CS1 ⊇ CS0。比較する各時点で共通候補の識別値・配置・測定値・未達数・人物別効用・総合値が同一方式内で一致",
    "fh_vs_b": "FH には同じ公開履歴・過去の提示案・反応・反応対象・物体 ID・配置・編集規則と権限を渡す。提案方式の内部記録・推定重み・候補順位・候補一覧・評価側の情報は渡さない。無効編集・合意案なし・有効な現状維持・技術失敗を区別。同じ最新有効案への全員の明示受容だけで終了",
    "termination_cases": ["旧案への受容", "対象不明", "条件付き受容", "修正要求・保留との併存", "無効案", "最終案への反応"],
    "flow": "最初の公開発話を FH・A・B で共有、A・B は確定初回解釈も共有。全員一巡後に提案、初案込み最大 10 案、第 4 案への反応後に保存、全員受容で早期終了、最終案への反応取得。未提示案への反応は未観測",
    "separate": "公開原発話に基づく反応の独立照合、システムの終了判定、評価側の私的条件の充足を分ける"},
  "V14-8_u10_fake": {
    "checks": ["v13 の比較出力に独立評価側の識別値・集計が含まれる点の確認と、公開項目だけを取り出す経路の検証（混在ファイルは評価側の記録として保持）",
               "本人役・I′・FH・候補生成・支援側表示・履歴・キャッシュ・再開状態に評価側の情報が入らない",
               "実入力相当の画像（PNG 本体の base64）・更新配置・過去の発話・提示案・反応を含む本文をローカルで組み立て、偽通信で検査。正常例と禁止情報を混ぜた例。今回の私的条件の識別値（X-c1 等）を検査対象に含める",
               "境界違反は応答関数の前で停止", "公開情報を固定して私的条件だけを替えても、支援側の入力と配置選択が変わらない",
               "保存応答の再利用は入力と実装版が一致する時だけ。別の人物・対話・方式・環境・基準案での誤再利用を防ぐ",
               "プロセスの再起動を伴う再開。応答保存の前後・編集適用の前後での中断。同じ応答・編集・選好証拠の二重適用の防止",
               "欠測と再試行、上限到達、課金不明を模した停止。再起動後も累積試行数と上限が保たれる。模擬台帳と実際の模擬呼び出し・処理結果の一致"],
    "ledger": "既存の研究 API 台帳は変えない（模擬台帳は run の中の jsonl）"},
  "V14-9_design_estimate": {
    "candidates": "① 新規項目を含む実LLM 抽出・更新診断 ② 同一公開履歴の CS0・CS1 × A・B・E ③ 同一公開履歴の FH 対 B ④ 実LLM 本人役との自然対話。全て準備・無送信確認まで",
    "scenes": "1 班 × 3 班・1 班 × 5 班が第一候補（各 2 反復、FH・A・B の 12 対話）。1〜4 班は実資料由来、5〜7 班は AI 合成。2 班 × 3 班は屋根と交流の場の補助診断、3 班 × 4 班は既存問題への対応確認",
    "1x5": "v13 の芝生・舗装広場・舗装面での中央通過の保存結果で、各希望と両立可能性・評価範囲を確認（確認用の発話・ペルソナは使わない。公開環境と項目の定義の確認に限る）",
    "extraction_plan": "60 発話程度の構成案（新旧項目・新規同士・非数値・言い換え・間接比較・持続性・否定・撤回・十分性・条件付き・反応対象）。確認用の未使用例を開発に使わない。正式な固定と実行は次の判断",
    "calls_check": "本人役 248・I′ 168・FH 40＝456 論理呼び出し（初発共有・A・B の初回解釈共有・12 対話すべて 10 案）を runner14 の実装の数え方で照合し、差があれば根拠とともに訂正",
    "cost": "実入力相当の本文・画像枚数と形式・履歴・役割別の出力上限・再試行・停止条件・既存台帳の実績から再見積もり。仮の最大実績への割増しと、実際の入力・出力上限に基づく費用上限を分ける。価格は外部照会できなければ未確認",
    "time": "候補生成・幾何測定・選択・評価・画像生成・通信想定を分けて実測・推定"},
  "V14-10_docs": {"what": "v14 の結果書 1 つ（results_v14_2026-12-21.md）。研究計画・決定記録・実験索引・README・論文管理は関係箇所だけ。O-pw52〜62 等を採用済みにしない。修論第4〜7章は確認できた内容だけ。一次提出（12/25 草稿・12/26）は v10 までの既存結果のまま"},
  "V14-11_verify": {"what": "旧版の回帰（v10〜v13 の単体テスト）、変更箇所の期待差、独立評価と各役割の統合確認、U10、開始時との照合（コード・保存物・台帳・利用者変更）、manifest、リンク検査"}},
 "scoring_rule_general": "判定が通ったこと（検査の成立）と、研究上の意味が保たれたこと（原発話・定義との一致）を分けて報告する。期待と違った結果は直さずに記録し、原因と事後の変更を posthoc に分ける",
 "readiness_split": "I′ 単独の実抽出診断の準備状況と、全方式の本比較の準備状況を別々に判定する"}
out.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
h = hashlib.sha256(out.read_bytes()).hexdigest()
(V14 / "protocol/prereg_v14.sha256").write_text(h + "  prereg_v14.json\n")
print("saved", h[:12])
