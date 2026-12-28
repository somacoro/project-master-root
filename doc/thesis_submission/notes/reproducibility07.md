# 第7稿の出典と再現性資料

2026年12月23日。原稿と評価資料の照合用。提出PDFの付録には含めない。数値は保存済みの値を読み取った。対話・抽出・配置探索・採点器は再実行していない。[入力ファイル103点のSHA-256](inputs-draft07.sha256) はリポジトリ直下基準。研究側の現行ファイルを過去の実行時点の版とみなさず、実行時の条件書と保存要求・出力を優先する。

- 以下の短いパスは [pref_weights](../../research/spatial_consensus/step2_v2/pref_weights/) を起点とする。実装は [python-backend/plaza_backend](../../../python-backend/plaza_backend/) を起点に記す。旧R2は `v6/r2/runs/pw-r2-20261215b/`、統制比較の明細は `v19/runs/pw-v19-20261221a/evaluator_only/confirm/`。
- 文献と図表の来歴は [第6稿](review06.md)、[第6稿修正版1](review06-r1.md)、[第4稿修正版1の引用照合](review04-r1.md) を引き継ぐ。文献・引用の追加はない。リンクは編集用の notes/ で開く。

## 予備検討から選択まで

| 本文 | 根拠と照合箇所 |
|---|---|
| pp.7–10、表3.1 | `../stage_b/results_2026-12-08.md`、`../stage_b/report/tables.md`、`../stage_b/main_real/s2B-main-20261208a/groups/*/{FH,RG}/evaluator_only/` の dialogue_summary と e_scores。両者の回答欄による受容と私的条件の充足。FHは初案8、RGは初案4・第2案2。旧R2やA・B・Eとは場面、支援方法、判定方法が違う。 |
| pp.11–16、図4.1・表4.1 | `consensus_w5/iprime3.py` の発話種別と原文検査、`consensus_w2/wishset2.py` の評価項目、`consensus_w3/records3.py` の更新、`consensus_w/weights.py` の正格子と二項比較。単一比較での連続単体上の計算と実装した格子は別。[導出](review04-weights.md)も参照。 |
| pp.16–21、表4.2・4.3、式(4.13) | `consensus_w/scene_w.py`、`consensus_w/evaluate_w.py`、`v11/runs/pw-v11-20261219a/pubenv/env_definition.json` の scales。境南では総席30、木の近く69。L字型と3項目の診断では両方24。選択順は `consensus_w5/select5.py`、`consensus_w6/pipeline6.py`、`consensus_w10/select10.py`。 |
| pp.21、25–26、46–47 | `python-backend/analysis/spatial_step2_pw_v19_cf.py` の人工発話、`consensus_w13/interpret13.py` の存在下限、`consensus_w19/pipeline19.py` の選択への受渡し。履歴5の屋根下は数量の明示なし、選択側は1席以上、評価側は3席以上。旧R2の私的な必要条件とは別。 |

## 発話解釈と対話の入力

指示文の全文は下記の保存先を参照する。実送信の要求には画像本体や本人役の私的条件が含まれるため、保存版ソースには取り込まない。JSONの形は指示文中で指定した。JSONオブジェクトを要求することと、モデルの出力がすべての意味・型の制約を満たすことは異なる。

| 対象 | 送信・採点記録と読み方 |
|---|---|
| 5.1、6.1、表6.1 | `v5/iprime3/protocol/{design,items_public}.json`、`v5/iprime3/runs/pw-i3-20261215a/` の `support/calls.jsonl` と `evaluator_only/score_by_call.json`。新規50×2、開発例30×1。主評価・確認反復は送信時刻順でなく事前の指定による。P10bの反復、P17aの主評価などで抽出結果と更新後の状態を別々に参照。 |
| 5.1、6.1の補足 | `v17/protocol/send/design17.json` は `v16/protocol/diag16_inputs.json` と `consensus_w16/iprime16.py` の SYSTEM_PROMPT16 を指定。実出力は `v17/runs/pw-i16-20261221a/outputs.jsonl`、採点は `v17/runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json` の per。識別子に含まれる16を別の実験と数えない。 |
| 5.3、6.4、表5.3・6.9 | 旧R2の `user_role_and_evaluator_only/calls.jsonl` 126要求、`support/calls.jsonl` 131要求。初発6と応答120。抽出の再試行5回を発話数に足さない。応答の判定対象は抽出欠測3件を除く117件。 |
| 受容と配置 | `v6/r2/protocol/collation_brief.md`、旧R2の `evaluator_only/collation/{standard.json,collation_log.md}`、`evaluator_only/score_by_dialogue.json`、`dialogues/*/state.json`。別セッションのClaudeが反復ごとにAとBの公開記録を照合。反復1・2の照合は全対話終了前で、結果を実行時の処理へ戻していない。作問側の自己点検、実行時の抽出、人手判定のいずれとも区別する。 |

**生成設定と出力の読み方**

- v5と旧R2の保存要求は `request.messages[0].content` が指示文、次が入力。抽出の指示文は両実験で同一だった。モデルは `gpt-6.2-sol`、推論量は `low`、出力形式は `json_object`。上限は抽出1,200、本人役1,000トークン。温度、top_p、乱数シードは未指定で、既定値を推測しない。v17の送信設計も同じ抽出設定。作問と事後照合に用いたClaudeの詳細な版と生成設定は確認できない。
- 抽出は当該発話、話者、提示済み案と最新案、場所と物体の語彙、直近の公開文脈を入力し、画像は使わない。`evidence[]` の各要素で type、span、item、scope、direction、quantity、persistence、comparison、proposal_ref などを返す。曖昧な点は understanding、unresolved に残す。本人の感情・重み・効用・合意を直接出力させていない。
- 旧R2の本人役には own_private の希望・必要条件と公開の場面、応答時には発話と各案の配置・変更点・数量を渡す。毎回、自分の模式図と現配置のPNG画像2枚を高詳細設定で添付。出力は公開発話 utterance と自己申告 stance。後者は公開しない。図6.3は反復1・A。G3の初発と第1案への応答は `dialogues/r1A/support/rounds/round{0,1}.json` の selection.A.op_goals_at_choice と発話を照合。図6.4・6.5は反復2・B。提示した案と未提示案を区別した。
- 指示文のSHA-256の先頭15桁は v5・旧R2の抽出 `1ae79cb67d01a15`、本人役 `a198f26ceffeacf`、v17の抽出 `e08db4c869e91ff`（設計記載）。v17は出力仕様を指示文で与え、別のスキーマを送信していない。

**v17の独立性と誤り**

`v17/protocol/final_conditions_v17.json` と `v17/protocol/evaluator_only/diag17_expected.json` の disclosures によると、実応答取得前に固定した変換後の期待値のうち、模擬変換の参照を明記した対象は D15-43・45・47・49 と D15-46・47・48 の和集合6件。重複は47。所定の記録を求めた発話は6/6と34/36で計40/42。D15-20は屋根1基の数量の解釈が未確定、D15-40はステージ設置を単発の操作要求とした。禁止のみ18/18には抽出の期待と異なる5件を含む。原採点を維持し、残りを独立な人手正解とは扱わない。抽出の一致は検証用38/46、開発例12/14。

## 配置比較の分母と数値

**L字型、表6.2–6.4、pp.32–34、46**

`v6/supp_v5/evaluator_only/supp_rows.json` で rep=1、focus.status=stated の14発話を読み、各方式の paths.llm 以下の reference_wishes と features を照合。直前案との差とAとの差は式(5.1)で分ける。

| 重点と発話ID | 本人と相手の変化 |
|---|---|
| PAの総席数、P01b・02b・05a・05b・06a・06b | 直前6席からAは9席、B・Eは12席。PBのイベント面積は直前比でAが＋19.25 m²、B・Eが−19.75 m²。三方式とも本人の重点は改善し、相手の全項目も維持できたのはAだけ。 |
| PBの東側の木の近くの席、P09b・20a | 直前3席からどちらの案も9席。PAの芝生が全方式で0.75 m²減る。Aからの追加の3席はPAの総席数に効き、PBの重点には効かない。 |
| PAの南側の芝生、P01a・02a・03a・04a・07a・07b | 三方式とも直前より0.75 m²減。 |

重点改善8/14は三方式共通。相手の全項目も減らないのはAで6/14、B・Eで各0/14。全36発話のうちAとBで選択が異なる8発話は同じ二案間の切替である。表6.8の集約感度は [既存の事後照合](../../research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md) を参照。21発話は方式間入力が共通、15発話のみ候補ごとの再計算。厳密な最大不満でA対Bの差は0件、B対Eは8件となる。

**比較の数と候補順位、pp.24–26、34–39**

- `v7/runs/pw-v7-20261216a/diag39/` の diag39_rows_as_preregistered_2items と diag39_rows_main_3items。後者はPBにも全体の席を加えた追加条件。3項目の3対で比較なしと両方向を組み合わせ、比較0・1・2・3件が1・6・12・8条件。D1とD2で各27条件。イベント面積を他の2項目より優先したときのB約0.483とE 0.5は格子実装の例。個人の首位の違いは共有案の違いを意味しない。
- `v18/runs/pw-v18-20261221a/v5/v5_cs.json`、`v18/supplement/evaluator_only/rank_review_2026-12-21.json`、`python-backend/analysis/spatial_step2_pw_v18_cs.py`。開発履歴5本の14組は採点上の照合。編集の適用に失敗した2巡を含む。次の6履歴とは合算しない。
- 統制比較の `v4b_opportunity_detail.json` と `v4d_agg_detail.json`。基本と拡張は同じ18時点。相手の既充足条件を保って本人の重点を改善する機会11人時点中、両立8人時点は両集合・三方式共通。相手の重点も同時に改善できたのは双方の重点が定まる5時点のうち履歴5の第1巡だけ。候補は基本1、拡張2、選択はなし。図6.2と表6.6はこの第1巡。
- **p.46の補足は別の第2巡**。明細 `v4d_agg_detail.json` の C5_temp_persist | CS0 | round2、`cache_run_C5_temp_persist_CS0.json` の conditions_at_choice、`tables/C5_temp_persist_CS0_round2.json.xz` の table.common を事後に照合。幾何違反なし16,150件から、Xの屋根下とYの西側新植をともに満たす4案。全て2編集、費用0.0002。Xの満足度は屋根下0.1・芝生0.604938、Yの新植0.333333。Yの総席数だけが P003_06243 で12席（0.4）、P003_12146・12188・12230 で9席（0.3）。三方式で総席数の重みは正で、選択は前者。下限を外した仮想比較や、下限単独の因果効果を示す例ではない。
- `v20/runs/pw-v20-20261222a/v1/v1_v19ver.json`。条件固定時から比較の計算関数に差は確認されず、保存36表のハッシュは一致。実行管理識別子が評価側注釈に依存。注釈なしの再計算で一致したのは履歴1の拡張と履歴5の基本・拡張、計3区画各3巡の9表。未照合の9区画まで独立性を主張しない。表6.8の108組は36表×3方式内の首位群の感度であり、注釈の有無を比較した結果ではない。
