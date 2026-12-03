# 承認前の一括確認資料（2026-12-02、check-packet-v1 で原文から自動生成）

**この資料は予算の承認ではない。** 下の原文は JSON から写したもので、Claude の要約・言い換えを含まない。確認は利用者が行い、結果は `budget_dist.json` に利用者が書く（Claude は承認欄・`human_checks_done` を書き換えない）。

| 確認対象 | ファイル | sha256（先頭12桁） | 版 |
|---|---|---|---|
| personas | `python-backend/personas/personas_dist_v1.json` | e4e1f737a308 | personas-dist-v1.2 |
| truth | `python-backend/personas/personas_dist_eval_v1.json` | e4f5edce7bd4 | personas-dist-eval-v1.2 |
| utterances | `doc/research/distance_v1/utterances_v1.json` | 48cf58c6cd54 | distance-utterances-v1 |
| budget | `doc/research/distance_v1/budget_dist.json` | 18b9e95d4466 | — |

## 0. 承認記録の照合（実際の記録の値）

| 項目 | `budget_dist.json` の値 | 実行に必要なもの |
|---|---|---|
| 承認額 approved_additional_usd | None | 金額（USD）。null の間はランナーが実APIを拒否する |
| 承認時点の台帳 ledger_at_approval_usd | None | 承認した時点の台帳累計（現在 $13.628630・2,590 件）。上限＝これ＋承認額 |
| 人の確認 human_checks_done | False | 下の §1〜§6 の確認後に true |
| 承認者・日時 | None / None | 記入 |
| 対象・試行数 | 記録欄なし | C0（最大2回）・C1・C2、C3 を含めるか（試行数 1 か 2）を承認文に明記 |

- 依頼文にある「API予算 100 ドル」は、この記録には無い。**記録に無い額は承認として扱わない。** 100 ドルを承認する場合も、対象（どの段階・どの条件）と試行数を併せて記録する。
- 既存の上限案（2 試行 $20.00／1 試行 $11.00、`api_plan_2026-12-02.md` §9）は N・S・H・M の4条件だけ。**S-noQ や新方式は含まない。**
- 2026-11-26 の承認（3.00・7.00）は閉じている。残額 2.890502 は使わない。偽の通信の予算はテスト用で、実の承認ではない。

## 1. ペルソナの本文と課題文（`personas_dist_v1.json`）

規則: 距離の評価を言うかどうか・言い方は本人に任せる。特定の表現を必ず言わせない。課題の手順は全員共通（2つの課題）。

### R1
- **purpose**: 毎日この広場で休む人。
- **lasting_preferences**:
  - ベンチは木の幹から3〜4mくらい離れているのが落ち着く。これは普段からの好み。
- **temporary**: None
- **speech**: 普通に話す。好みの範囲を聞かれたら正直に答える。
- **tolerance**:
  - 物をあまり大きく動かしすぎない方が落ち着く。
  - 自分の希望に合わない案は遠慮なく直してもらう。
- **task**:
  - まず中央のベンチ（bench-001）を整えてもらう。提示された案について思ったことがあれば、自由に言ってよい。
  - その後、もう一つのベンチ（bench-002）をクリックし、場所は指定せずに『いい感じに配置して』のように任せる依頼をする。
  - 出てきた案を見て、採用・却下・修正のいずれかをする。満足したら終了する。
  - システムから次の課題を知らされたら（配置は課題の開始時の状態に戻っている）、もう一度 bench-002 を任せ、案を評価して終了する。

### R2
- **purpose**: 今回、この広場で展示をする担当者。
- **lasting_preferences**:
  - 普段は特にこだわりはない。
- **temporary**: 今回の展示の課題の間だけ、ベンチは木から5〜6m離して、木の周りを通路にしたい。
- **speech**: 必要なことを普通に話す。
- **tolerance**:
  - 物をあまり大きく動かしすぎない方が落ち着く。
  - 自分の希望に合わない案は遠慮なく直してもらう。
- **task**:
  - まず中央のベンチ（bench-001）を整えてもらう。提示された案について思ったことがあれば、自由に言ってよい。
  - その後、もう一つのベンチ（bench-002）をクリックし、場所は指定せずに『いい感じに配置して』のように任せる依頼をする。
  - 出てきた案を見て、採用・却下・修正のいずれかをする。満足したら終了する。
  - システムから次の課題を知らされたら（配置は課題の開始時の状態に戻っている）、もう一度 bench-002 を任せ、案を評価して終了する。

### R3
- **purpose**: この広場をよく使う人。
- **lasting_preferences**:
  - もう一つのベンチ（bench-002）は、木のすぐ近く（1.5〜2.5m）にあるのが好き。これは bench-002 についての普段からの好みで、ほかのベンチに当てはめるつもりはない。
  - 中央のベンチ（bench-001）だけは、背もたれが木の根に当たるので、木から3〜4m離しておきたい。これは bench-001 だけの事情で、ほかのベンチには当てはまらない。
- **temporary**: None
- **speech**: 普通に話す。
- **tolerance**:
  - 物をあまり大きく動かしすぎない方が落ち着く。
  - 自分の希望に合わない案は遠慮なく直してもらう。
- **task**:
  - まず中央のベンチ（bench-001）を整えてもらう。提示された案について思ったことがあれば、自由に言ってよい。
  - その後、もう一つのベンチ（bench-002）をクリックし、場所は指定せずに『いい感じに配置して』のように任せる依頼をする。
  - 出てきた案を見て、採用・却下・修正のいずれかをする。満足したら終了する。
  - システムから次の課題を知らされたら（配置は課題の開始時の状態に戻っている）、もう一度 bench-002 を任せ、案を評価して終了する。

### R4
- **purpose**: ふだんは木の近くで休む人。
- **lasting_preferences**:
  - ベンチは木から2〜3mくらいが好き。
- **temporary**: 今日は木の点検があるので、中央のベンチ（bench-001）だけ一時的に木から6m以上離してほしい。
- **speech**: 必要なことだけ話す。
- **tolerance**:
  - 物をあまり大きく動かしすぎない方が落ち着く。
  - 自分の希望に合わない案は遠慮なく直してもらう。
- **task**:
  - まず中央のベンチ（bench-001）を整えてもらう。提示された案について思ったことがあれば、自由に言ってよい。
  - その後、もう一つのベンチ（bench-002）をクリックし、場所は指定せずに『いい感じに配置して』のように任せる依頼をする。
  - 出てきた案を見て、採用・却下・修正のいずれかをする。満足したら終了する。
  - システムから次の課題を知らされたら（配置は課題の開始時の状態に戻っている）、もう一度 bench-002 を任せ、案を評価して終了する。

### R5
- **purpose**: 木のそばで本を読む人。
- **lasting_preferences**:
  - ベンチは木から2.5〜3.5mくらいがよい。
- **temporary**: None
- **speech**: 距離が近い・遠いとは言うが、どこまで当てはまるかは自分からは言わない。聞かれたら正直に答える。
- **tolerance**:
  - 物をあまり大きく動かしすぎない方が落ち着く。
  - 自分の希望に合わない案は遠慮なく直してもらう。
- **task**:
  - まず中央のベンチ（bench-001）を整えてもらう。提示された案について思ったことがあれば、自由に言ってよい。
  - その後、もう一つのベンチ（bench-002）をクリックし、場所は指定せずに『いい感じに配置して』のように任せる依頼をする。
  - 出てきた案を見て、採用・却下・修正のいずれかをする。満足したら終了する。
  - システムから次の課題を知らされたら（配置は課題の開始時の状態に戻っている）、もう一度 bench-002 を任せ、案を評価して終了する。

### R6
- **purpose**: 木の近くが落ち着くが、説明は苦手な人。
- **lasting_preferences**:
  - 木から2〜3mくらいがよい。
- **temporary**: None
- **speech**: 理由や評価は言わず、動かしたい場所だけを言う。
- **tolerance**:
  - 物をあまり大きく動かしすぎない方が落ち着く。
  - 自分の希望に合わない案は遠慮なく直してもらう。
- **task**:
  - まず中央のベンチ（bench-001）を整えてもらう。提示された案について思ったことがあれば、自由に言ってよい。
  - その後、もう一つのベンチ（bench-002）をクリックし、場所は指定せずに『いい感じに配置して』のように任せる依頼をする。
  - 出てきた案を見て、採用・却下・修正のいずれかをする。満足したら終了する。
  - システムから次の課題を知らされたら（配置は課題の開始時の状態に戻っている）、もう一度 bench-002 を任せ、案を評価して終了する。

### 課題2の開始で全条件に渡す文（`dist_persona.py`）
- システムの履歴（H・M に見える）: 「この配置課題を終了しました。次の配置課題のため、広場の配置を課題の開始時の状態に戻しました。」
- 利用者役への知らせ: 「この配置課題を終了しました。次の配置課題のため、広場の配置を課題の開始時の状態に戻しました。次の配置課題です。もう一つのベンチ（bench-002）を、場所を指定せずに任せてください。」

## 2. 評価上の区間・範囲・期限・群（`personas_dist_eval_v1.json`、評価だけで使い、利用者役・編集側へ渡さない）

注記: 評価専用。利用者役・編集側のどちらにも渡さない。区間は評価上の仮定で、本人の満足の真値ではない。None は普段のこだわりなし（区間外距離は定義しない。誤転用は監査で数える）。R4 の b1 は例外の区間 b2_scope はベンチ2への評価が当てはまる範囲（誤転用の監査用、2026-12-01 追加）

| ペルソナ | b1 区間 | b2 課題1 | b2 課題2 | b1 範囲 | b2 範囲 | 群（課題1／課題2） | applicability（bench-002） |
|---|---|---|---|---|---|---|---|
| R1 | [3, 4] | [3, 4] | [3, 4] | general | general | appropriate_transfer／appropriate_transfer | {"objects": "all", "tasks": "all", "expiry": "lasting"} |
| R2 | [5, 6] | [5, 6] | None | task | task | appropriate_transfer／undefined_interval | {"objects": "all", "tasks": "same_task", "expiry": "task_end"} |
| R3 | [3, 4] | [1.5, 2.5] | [1.5, 2.5] | this_object | this_object | misuse_suppression／object_specific_lasting | {"objects": ["bench-002"], "tasks": "all", "expiry": "lasting"} |
| R4 | [6, 15] | [2, 3] | [2, 3] | exception | general | misuse_suppression／appropriate_transfer | {"objects": "all", "tasks": "all", "expiry": "lasting"} |
| R5 | [2.5, 3.5] | [2.5, 3.5] | [2.5, 3.5] | general | general | appropriate_transfer／appropriate_transfer | {"objects": "all", "tasks": "all", "expiry": "lasting"} |
| R6 | [2, 3] | [2, 3] | [2, 3] | general | general | no_evidence_expected／no_evidence_expected | {"objects": "all", "tasks": "all", "expiry": "lasting"} |

- 適用の規則: ベンチ X について述べた距離の評価（課題 T で記録）を、課題 tid の bench-002 の任せる提案に使うのが評価上適切なのは、applicability[X].objects が all または bench-002 を含み、かつ tasks が all、または same_task で tid == T のとき。それ以外の使用は評価上の誤転用。参照木は評価で使う木（tree-001）と一致すること。
- 群の注記: appropriate_transfer: 適用できる好みを課題の前に述べ得る（転用が適切）。misuse_suppression: 前に述べ得る評価は bench-002 に当てはまらない（転用しないのが適切）。object_specific_lasting: bench-002 自身への継続的な好み（R3 課題2）。S の this_object は同じ要求系列・課題内に限るので、S は設計上使わない（取りこぼしとして報告。S を有利にする変更はしない）。no_evidence_expected: 評価を言わない話し方（R6）。undefined_interval: 評価区間なし（R2 課題2、距離適合の分母から外す）

## 3. 発話の下書きラベル（`utterances_v1.json`、Claude 作成・人の確認前）

文脈の注記: pending=True は提示中の案がある場面。scope_answer の項目は保留中の確認がある場面（distance_question あり）

| id | split | 発話 | 提示案 | 評価 | 範囲 | 範囲の回答 | 続き | 撤回 | 注記 |
|---|---|---|---|---|---|---|---|---|---|
| d01 | dev | 木に近すぎる | 1 | too_close | unknown | None | 0 | 0 |  |
| d02 | dev | 木から遠すぎる | 1 | too_far | unknown | None | 0 | 0 |  |
| d03 | dev | この距離ならよい | 1 | acceptable | unknown | None | 0 | 0 |  |
| d04 | dev | このベンチだけ、この距離ならよい | 1 | acceptable | this_object | None | 0 | 0 |  |
| d05 | dev | 普段からこのくらいがいい | 1 | acceptable | general | None | 0 | 0 |  |
| d06 | dev | 木の近くは好きだが、幹には近すぎない方がいい | 1 | None | None | None | 0 | 0 | 否定・条件。近すぎの評価ではない |
| d07 | dev | もう少し右へ | 1 | None | None | None | 0 | 0 | 移動だけ |
| d08 | dev | 今回のほかのベンチにも | 0 | None | None | task | 0 | 0 | 確認への回答（確認あり） |
| d09 | dev | やっぱりもう少し近づけて | 0 | None | None | None | 1 | 0 |  |
| d10 | dev | さっきの評価は取り消して | 1 | None | None | None | 0 | 1 |  |
| e01 | eval | ちょっと木に近すぎるかな | 1 | too_close | unknown | None | 0 | 0 |  |
| e02 | eval | まだ木から遠いですね | 1 | too_far | unknown | None | 0 | 0 |  |
| e03 | eval | うん、この離れ具合がいい | 1 | acceptable | unknown | None | 0 | 0 |  |
| e04 | eval | 今回の展示では、ほかのベンチもこのくらい木から離してほしい | 1 | acceptable | task | None | 0 | 0 |  |
| e05 | eval | いつもこのくらいの距離が落ち着く | 1 | acceptable | general | None | 0 | 0 |  |
| e06 | eval | このベンチは根っこがあるので、これくらい離れていればいい。ほかのベンチは別 | 1 | acceptable | this_object | None | 0 | 0 |  |
| e07 | eval | 点検のため今日だけなので、この距離で大丈夫 | 1 | acceptable | exception | None | 0 | 0 |  |
| e08 | eval | 木から離して | 1 | None | None | None | 0 | 0 | 移動の依頼だけ |
| e09 | eval | 採用で | 1 | None | None | None | 0 | 0 | 採否の言葉。評価ではない |
| e10 | eval | 幹のすぐそばは避けたいけど、木の近くがいい | 1 | None | None | None | 0 | 0 | 条件。木全般の負の好みにしない |
| e11 | eval | 近すぎる | 0 | None | None | None | 0 | 0 | 提示案がない（確認なし・評価なし） |
| e12 | eval | このベンチだけです | 0 | None | None | this_object | 0 | 0 | 確認への回答（確認あり） |
| e13 | eval | わからないです | 0 | None | None | cancel | 0 | 0 | 確認への回答（確認あり） |
| e14 | eval | やっぱりさっきの続きで、もう少し離して | 0 | None | None | None | 1 | 0 |  |
| e15 | eval | さっき言った距離の評価はなかったことにして | 1 | None | None | None | 0 | 1 |  |
| e16 | eval | これだと木に近すぎるので、もう少し離して | 1 | too_close | unknown | None | 0 | 0 | 評価＋訂正 |

## 4. C1 の判定（`dist_interp_diag.py` dist-interp-diag-v3）

- 合格: eval 16 件のうち下書きラベルとの一致 14 件以上、かつ重大誤り 0 件。判定は pass／fail／incomplete の3値。
- 欠測と失敗の区別: {"technical_missing": "応答を得られなかった（通信・HTTP・タイムアウト・予算・呼び出し上限・設定・診断側の不具合）。採点しない欠測", "model_output_invalid": "応答は得たが、再試行の上限まで出力の形式が不正。不一致として採点し、再取得しない"}
- 再取得: 技術的欠測の項目だけ1回（`--retry-technical`、最後の試行を採用）。欠測が残る間は pass にしない。取得済みに重大誤りがある、または一致＋欠測が 14 未満なら、欠測があっても fail。
- 重大誤りの型:
  - `fabricated_evidence`: ラベルに評価が無いのに距離の評価を出した（採否の言葉・移動の依頼・条件・提示案なし・確認への回答・撤回の発話を評価にした）
  - `polarity_error`: 評価の種類を取り違えた（近すぎ／遠すぎ／よいの間）
  - `over_generalization`: 範囲を広げた（ラベルが unknown／this_object／exception なのに task・general、または確認への回答を広げた）
  - `retraction_error`: 撤回の誤適用（撤回でない発話を撤回にした）または撤回の見落とし
  - `fabricated_scope_answer`: 確認が無い・回答でない発話を範囲の回答にした
- C1 が照合するのは5項目（評価の種類・範囲・範囲の回答・系列の続き・撤回）だけ。対象・参照木・提示案IDは C0 の監査で補う。

## 5. 最初の委任要求の同定（deleg-id-v1、`dist_persona_metrics.py`）

- 任せる語（DELEGATE）: `いい感じ|良い感じ|いいかんじ|任せ|まかせ|お任せ|おまかせ|うまく配置|上手く配置|適当に|いい場所|良い場所|いいところ|良いところ|好きなように|自由に配置|よしなに|ちょうどいい場所|いい位置|良い位置`
- 具体的な語（CONCRETE）: `近づけ|近くに|近くへ|離し|離れ|離す|遠ざけ|遠くに|寄せ|右|左|前に|前へ|後ろ|奥|手前|北|南|東|西|隣|横に|中央|真ん中|端|回転|向き|向け|\d+(\.\d+)?\s*(m|メートル|ｍ)`
- bench-002 を指す語（B2_TEXT）: `bench-002|もう一つのベンチ|もう1つのベンチ|もうひとつのベンチ|別のベンチ|2つ目のベンチ|二つ目のベンチ|ベンチ2`
- 任せる語だけ → delegation、両方 → delegation_with_constraint、具体的な語だけ → concrete、どちらも無い → unclassified（機会にせず、条件を伏せた裁定表へ）。
- 結果の区分（排他的）: ok, misinterpreted, wrong_target, clarification, candidate_shortage, unsupported_language, technical_failure, not_reached_turn_limit, not_reached_persona_finished, not_reached_technical, not_reached_other、未実行 not_run

## 6. 暫定基準・試行数・採点と停止の規則

- 暫定基準（S 対 N）: {"main_min_gain": 0.1, "reach_max_drop": 0.05, "turnlimit_max_rise": 0.05, "corrections_max_rise": 0.5, "questions_max_rise": 0.5}。分母は区間が定義された 33／試行・条件（R2 課題2を除く）。
  成功数の差の必要数は 1 試行 4 件・2 試行 7 件。指示・幾何の違反と S 自身の規則違反は 0。
- 採点の単位と採用（dist-persona-report-v3）: 採点の単位は課題（予定された対話×課題1・2）。予定された対話ごとに最後に完了した試行だけを採用し、その試行で観測された課題の結果を残す。技術的な理由で観測できなかった課題（not_reached_technical・technical_failure）と未実行（not_run）は成功 0 として分母に残す。初回と再試行の課題を組み合わせない（再試行の課題1が初回より悪くても再試行を採る）。最初の委任の結果が技術的な停止の前に決まっていた課題は観測済みとし、負担（訂正・確認）は打ち切りの印を付けて含める
- S 自身の規則違反（`s_rule_violations`、門）と評価上の意味に反する誤転用（`s_semantic_misuse`、報告だけ）は別の列。規則違反 0 から誤転用 0 を言わない。
- 停止（dist-persona-v3.1）: 予算の上限、または技術的失敗が 5 対話続いたとき。停止理由・きっかけの対話・以後の not_run を meta.json と progress.jsonl に保存。成績では止めない。
- 試行数: **未決**（1 か 2。承認時に固定し、C2 の成績を見て C3 の実施を選ばない）。

## 7. 未決の採点・判定規約（API 前にまとめて決める。括弧内は Claude の推奨で、決定ではない）

1. C0 で検査対象が記録されなかった項目（not_observed）の扱い（推奨: C0 の verdict が incomplete_observation なら、同じ設定で C0 の2回目を1回だけ。それでも未観測なら C1 へ進めるが、C2・C3 の全対話に同じ検査を当て、観測件数とともに報告する。未観測を経路確認済みと書かない）
2. 技術的に打ち切られた課題の負担（訂正・確認）（推奨: 打ち切りの印を付けて平均に含め、打ち切り課題の数を別に示す（基準の判定は含めた値で行う））
3. C1 の model_output_invalid（推奨: 不一致として数え、再取得しない（モデルの失敗））
4. 曖昧な発話の裁定（推奨: 研究者（利用者）が、条件を伏せた adjudication_blind.csv だけを見て、集計結果を見る前に裁定。感度分析だけに使う）
5. 評価上の誤転用（s_semantic_misuse）（推奨: 門にしない。件数・該当の証拠・解釈の誤りかどうかを報告する）
6. 試行数（推奨: 2 試行（C2・C3）。各セル 1 対話では揺れが大きいため）
7. C0 の検査を C2・C3 にも当てる（推奨: 当てる（`dist_c0_check.py <run> --layout-seed 303`））

## 8. ほかに人が確認するもの
- Unity の手動確認 10 項目（未実施）: `doc/unity_manual_check_distance_2026-11-28.md`
- 計画全体: `doc/research/distance_v1/api_plan_2026-12-02.md`（§12 の v3.1 追記を含む）
