# 凍結の追補（2026-12-03）: 運用上限と再開・集計の修正

旧凍結 `distP-037c9f06d749`（`freeze_dist_persona.json`）は**そのまま残す**。C0・C1・C2 の試行0 の前半 50 対話はこの凍結で実行した。2026-12-03 以降の C2 の残りと C3 は、新しい凍結 `distP-31bce4a55a33`（`freeze_dist_persona_2026-12-03.json`）で実行する。

## 1. 承認
- **追加費用。** 利用者が 2026-12-03 に承認した。原文:「現行N/S/H/MのC2残りとC3完遂に限り、追加上限15米ドルを承認します。旧承認20米ドルと合わせた累積承認は35米ドル、旧承認起点13.628630ドルからの台帳絶対上限は48.628630ドルです。」
- **通算上限。** 利用者の原文:「通算上限は、必要な範囲でこの値以上に引き上げることを許可します。max_calls_total：8000、max_output_tokens_total：1200000」。
- **記録先。** `budget_dist.json` の `approvals`・`operational_caps`・`estimate_2026_12_03`・`run_caps_usd_2026_12_03`。
- **起点。** 承認の起点（`ledger_at_approval_usd` = 13.62863）は動かさない。累積承認は `approved_additional_usd` = 35.0、台帳の絶対上限は 48.62863 USD。

## 2. 変えたもの・変えていないもの

| 区分 | 内容 |
|---|---|
| 変えた（運用） | 通算上限: 呼び出し 4000 → 8000、出力トークン 700,000 → 1,200,000。設定ファイル `config/default_config.json` は変えない。予算ファイルの `operational_caps` を、ランナーの gate が実行時に api へ当てる |
| 変えた（運用、派生） | `apply_api_profile` によって、`llm.max_calls`・`history_llm.max_calls`・`context_memory_llm.max_calls` も 8000 になる |
| 変えた（再開・集計の入力の検証） | ランナー v3.1 → v3.2、集計 v3 → v3.1、C0 検査 v2 → v2.1（§3） |
| 変えていない | モデル（3役割とも gpt-6.2-sol）、役割ごとの max_completion_tokens（解釈器 2000・利用者役 2500・H/M 2000）、プロンプト4種のハッシュ、PLAN（ターン上限・課題2の初期化・再試行1回・採用規則・停止条件）、候補生成、学習・選択式、ペルソナ、評価ラベル、主指標・暫定基準 |

### 個別上限が制約になるか
- 派生する `max_calls` は役割のインスタンスごとの上限で、インスタンスは対話ごとに作られる。C2 では 1 対話の呼び出しは最大 33（全役割）だったので、8000 が制約になることはない（以前の 4000 でも同じ）。
- 制約になるのは、台帳の通算判定（呼び出し・出力トークン・費用）だけである。
  - 再見積もりは、台帳 4000 に C2 残り約 520〜730 と C3 約 1,690〜2,380 を加えて、約 6,200〜7,100 呼び出し（< 8000）。
  - 出力トークンは、458,844 に約 31 万〜44 万を加えて、約 77 万〜90 万（< 1,200,000）。
  - 旧上限 700,000 のままだと、C3 の途中で止まる見込みだった。
- 確認: gate を実際の予算ファイルで呼んだところ、運用上限 `{"max_calls_total": {"config_file": 4000, "applied": 8000}, "max_output_tokens_total": {"config_file": 700000, "applied": 1200000}}`、派生 `{"llm": 8000, "history_llm": 8000, "context_memory_llm": 8000}` となり、モデル・出力上限は変わらなかった（API 呼び出しなし）。
- テスト `test_dist_resume_v32.OperationalCaps` は、上限を当てた設定と当てない設定が、上限の値以外は一致することを確かめる。

## 3. 再開・集計の最小修正（理由）

1. **C3 に誤った試行0 の予定と行が混入していた。**
   - 2026-12-02 の C3 の再開で `--trial-start 1 --trials 1` を渡さなかったため、C3 のフォルダに試行0 の予定 72 件と、試行0 の1行（`R1/sim-303-0/no_preference/t0`、送信前に停止、API 0）が入った。
   - 旧集計（v3）で C2 と C3 をまとめて読むと、この行が C2 の正常な `R1/sim-303-0/no_preference/t0` を**上書きして採用していた**（旧集計で実際に確認した: 採用 run = dist-C3-t1、技術的失敗 = 1）。
   - 修正:
     - 各 run に正規予定 `canonical_schedule.json` を置く。既存の run には `analysis/dist_canonical.py` で後から作った。原記録は消さない。
     - 集計 v3.1・C0 検査 v2.1 は、正規予定に無い行と、trial 列が dialog_id と食い違う行を除外して表に残す。
     - 同じ予定・対話が複数の run にある場合は、無言で採用せず中止する。
   - 修正後: C2 の行が採用され、C3 の誤った行は `excluded_rows` に入る。
2. **再開・技術的再試行での試行番号の明示。**
   - ランナー v3.2 は、`--resume`・`--retry-technical` では `--trial-start`・`--trials` の明示を必須にした。
   - 再開時の予定が正規予定（分母）と違えば、API を呼ぶ前に止まる。
3. **送信前の開始不能を再試行枠と区別する。**
   - 対象は、技術的停止で、この試行の台帳記録（全役割）が 0 のもの。外部送信 0・モデル応答 0 で、送信前の上限判定で止まった場合にあたる。これを `start_blocked_pre_send` とし、モデル対話の試行（1 対話 2 回まで）に数えない。
   - 運用上の開始は progress に履歴として残る。
   - 途中まで API を呼んだ失敗や、課金不明の通信失敗（台帳に記録が残る）は、この例外に含めない。例: C2 の R5/sim-303-0/history_llm/t0 は 18 呼び出しの後に止まったので、通常の技術的失敗（再試行枠を使う）。
   - 既存の該当は C3 の `R1/sim-303-0/no_preference/t1`（試行0）だけ。台帳 0・送受信記録 0・行の api_calls 0 で、利用者役の記録は「呼び出し回数上限 4000 に到達」で応答なし。
4. **段階の配分を更新した。**
   - C2 の残りは $6.00 まで。
   - C3 は、C2 完了後に `analysis/dist_budget_estimate.py` で再見積もりする。保守的な必要額・呼び出し・出力トークンが承認の残りと運用上限に収まる場合だけ、承認の残りを上限として始める。収まらなければ待機する。
   - この判断は費用の見積もりだけで行い、結果（S の勝ち負け）は見ない。

## 4. ハッシュ（sha256）

| ファイル | 旧（distP-037c9f06d749） | 新（distP-31bce4a55a33） |
|---|---|---|
| python-backend/analysis/dist_persona.py | 541c0c4e…d59b0 | f2e1c28e…2319a |
| python-backend/analysis/dist_persona_report.py | aa9b0183…90982 | d8b39b62…32b32 |
| python-backend/analysis/dist_c0_check.py | 270aa9a7…0b2f2 | bf59cb19…bb3c5 |
| ほかの凍結対象（plaza_backend/*.py・設定・カタログ・ペルソナ・評価ラベル・発話ラベル・計画・dist_persona_metrics・dist_interp_diag・dist_sim・d_recorder） | 同じ | 同じ |
| プロンプト4種（interp-prompt-v5・hist-select-v1・ctx-mem-v1・persona-prompt-v1） | 同じ | 同じ |

完全なハッシュは2つの凍結ファイルにある。

凍結の対象外で、今回追加・変更したファイルは次のとおり（sha256 の先頭 12 桁）。

| ファイル | sha256 | 備考 |
|---|---|---|
| `analysis/dist_canonical.py` | 4d01db1ecde5 | |
| `analysis/dist_budget_estimate.py` | 68c41240b842 | |
| `tests/test_dist_resume_v32.py` | d5ab0495a680 | |
| `tests/test_dist_persona_runner.py` | d39a4add6e6a | 再開の呼び出しに試行番号を足した |
| `dist-C2-t0/canonical_schedule.json` | fd9f92fb34ad | |
| `dist-C3-t1/canonical_schedule.json` | 44b86df40977 | |

再開前の meta は `meta_snapshot_before_resume_2026-12-03.json` に写した。C2 の途中集計は `report_v3_interim_2026-12-02/`・`c0_check_interim_2026-12-02.json` に写した。

## 5. 確認
`PLAZA_API_DISABLED=1` で、関係するテスト 39 件が成功した（`test_dist_resume_v32`・`test_dist_persona_runner`・`test_dist_eval_rules_v31`・`test_dist_persona_v3`・`test_dist_failure_diag`・`test_dist_c2_extra_diag`）。新しいテストで確かめた内容:
- 試行番号を省いた再開と、分母の違う再開は、何も始めずに止まる。
- 開始不能の後、通信断 → 再試行で 3 回目まで動き、それ以上はやり直さない。
- 途中まで呼んだ失敗は、開始不能にならない。
- 別 run の誤った試行の行は除外され、上書きしない。
- 正規予定の無い run をまたぐ重複は中止する。
- 運用上限は3役割へ転記され、ほかの設定は変わらない。
