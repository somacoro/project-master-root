# pw-dev-v5 の方法（2026-12-15、開発版・未採用）

実LLMの発話解釈（I′ 新版）が、人物別記録・選好更新・共有配置の選択・対話終了へどう伝わるかを確かめるための実装と評価方法を記録する。結果は[結果書](results_v5_2026-12-15.md)、依頼は[写し](protocol/request_pw_v5_2026-12-15.md)。

- ここに書く規則は開発担当の判断で、**採用していない**。教授の助言、利用者の希望、開発上の暫定判断、研究上の採用決定は[決定記録](../../../decisions_and_open_questions.md#pw-v5-20261215)で分けている。
- v4 以前のコード・保存結果・事前固定は変えていない。v5 は別の版（`consensus_w5`）・別の保存先（`v5/`）である。
- ベイズ更新の規則・尤度・重みの初期分布・人物間の集約・候補生成は v3・v4 のままで、変えていない。

<a id="v5-flow"></a>
## 1. 処理の流れ

![公開発話から共有配置・終了判定までの処理](report/figures/v5_1_pipeline.png)

| 段 | 処理 | 実装 | 入力 | 出力 |
|---|---|---|---|---|
| ① | 証拠の抽出（実LLM の I′、または規則・モック） | [iprime3.py](../../../../../../python-backend/plaza_backend/consensus_w5/iprime3.py) `SYSTEM_PROMPT`、[ingest.py](../../../../../../python-backend/plaza_backend/consensus_w5/ingest.py) `build_payload` | 発話と公開の文脈 | 証拠の列（JSON） |
| ② | 検証（対象・範囲・向き・持続性・参照案の形と根拠） | `iprime3.validate` | 証拠 | 通った証拠／止めた証拠と理由 |
| ③ | イベントへの変換と確定 | `iprime3.to_events`、[eventlog5.py](../../../../../../python-backend/plaza_backend/consensus_w5/eventlog5.py) | 通った証拠、公開の場面と案 | 確定イベント（発話ID・人物ID・案ID・イベントID・解釈元・版） |
| ④ | 人物別記録への適用 | [records5.py](../../../../../../python-backend/plaza_backend/consensus_w5/records5.py) | 確定イベント | 希望・比較・十分性・許容・操作目標・反応の記録、人物モデル |
| ⑤ | 候補の採点・人物間の集約・選択 | [select5.py](../../../../../../python-backend/plaza_backend/consensus_w5/select5.py)（効用と集約は v3） | 人物モデル、候補集合 | A・B・E の共有案 |
| ⑥ | 選んだ案の適用と、公開希望の物理量 | [pipeline5.py](../../../../../../python-backend/plaza_backend/consensus_w5/pipeline5.py) | 共有案 | 次の公開の案 |
| ⑦ | 反応の状態と終了判定 | [reactions5.py](../../../../../../python-backend/plaza_backend/consensus_w5/reactions5.py) | その巡の確定イベント | 各人の状態、終了の可否と根拠 |

役割分担は R1・v4 と同じである。LLM は発話の意味と根拠の範囲の抽出だけを担当する。記録への適用・重み・幾何・効用・選択・終了判定は数理処理が担当し、LLM に重み・効用・配置案・合意の判定を出させない。

<a id="v5-iprime"></a>
## 2. I′ 新版（pw-iprime-v3）の入出力

**入力（公開情報だけ）**: 発話、中立の話者ラベル（話者1・話者2）、最新の案のラベル、提示済みの案のラベルの列、公開の場所の語彙、追加できる物体、最新の案にある物体の呼び名、これまでの公開発話（各発話が向けられた案つき、直近8件）。正解・条件名・ケースID・私的な設定・評価側の値・方式名・重みは入れない（`ingest.build_payload`、送信時の監査は `audit_user`）。

**出力の種類（17種）と持続性**

| 種類 | 意味 | 持続性 |
|---|---|---|
| wish | 持続する希望。今の量を保ちたい希望は向き maintain | persistent／conditional |
| op_request | 次の案に向けた一回の操作の依頼 | this_turn |
| importance_comparison | 2項目のどちらを重視するか（preferred・over・form） | persistent／unknown |
| situational_priority | 「今回は」と限定した優先 | this_turn |
| emphasis | 1項目の重視。比較の相手を述べていない | persistent／this_turn／unknown |
| sufficiency | 今の案の量で足りている | until_changed |
| tolerance | 減ってよい・変わってよいという許容 | until_changed／this_turn |
| withdrawal・not_required | 取り下げ・必ずしも必要ではない | persistent |
| restore_request | 前の状態に戻す依頼（水準／形・場所、基準の案） | this_turn |
| conditional_concession | 一方が減るのを認めて他方を求める | this_turn／conditional |
| acceptance・conditional_acceptance・hold・revise_request | 案への反応（対象の案つき） | this_proposal |
| unsupported・unclear | 未対応・確認が必要 | — |

v4 の草案（pw-iprime-v2-spec-draft）から足した欄は、物体の番号（`object_id_text`）、全域の明示（`scope.type=site`）、比較の形（`comparison.form`）、反応の対象の案（`proposal_ref`）、条件の原文（`condition_text`）である。種類は emphasis と conditional_acceptance を足した。

**検証**（違反した証拠は適用しない。黙って直さない）

| 符号 | 内容 |
|---|---|
| E1 | 出力の形（`{"evidence":[…]}`） |
| E2 | span が発話の部分文字列 |
| E3 | 列挙値 |
| E4 | 種類ごとの必須欄（item、比較の2項目、復元の欄、条件の原文） |
| E5 | 種類と持続性の整合 |
| E6 | 数量の形、単位と項目の整合 |
| E7 | 複数範囲の場所と論理。語彙にない場所は未定義の場所として保留（W7） |
| E8 | 数量の数と単位の組が span にあること。案の番号・物体の番号は除く |
| E9 | 許可外の欄（重み・効用・順位・配置案・合意） |
| E10 | 反応の対象の案 |

形式の失敗（JSON でない・`evidence` の列がない・打ち切り）だけを技術的な再試行の対象とする（`iprime3.parse`）。E2〜E10 で止まった証拠は意味の誤りとして数え、再試行しない。

<a id="v5-fixes"></a>
## 3. v4 からの局所修正

修正前の反例（v4 の経路に同じ出力を通した結果）と修正後の確認は `analysis/spatial_step2_pw_v5.py local`（[保存先](runs/pw-v5-20261215a/support/local/counterexamples_v4_vs_v5.json)）。発話は開発例だけを使った。

| 区分 | v4 の挙動 | v5 の扱い |
|---|---|---|
| 数量つきの削減 | 向きを + に固定（「2台減らして」が2台追加になる） | 向きを保持し、削減の達成を判定する（`goal_status5`） |
| 現在値の維持 | 「今の5台のまま」を合計5台への増設として実行 | 述べた数が公開の現在値と一致する時だけ、その数ちょうどを保つ目標にする。違えば保留 |
| 数字の根拠 | 発話のどこかに同じ数字があれば通す（P002 の「2」、12 の「2」、ベンチ2 の「2」） | 数と単位の組が span にあること。案・物体の番号は数量にしない |
| 個別の物体の操作 | 欄がない | 番号を保持し、実行せず確認待ち（台数の増減に変換しない） |
| カタログ外の物体（数量なし） | 座席の希望に変換 | 未対応として保持 |
| 数量つきの希望 | 数を落とす | 数を保持して確認待ち |
| 向きの未表明 | + に補完 | 補完せず保留 |
| 複数範囲（数量のない依頼・十分性・許容・取り下げ・復元） | 敷地全体に落とす | each は場所ごと、either・equal は保持して確認待ち |
| 反応の対象 | 常に最新の案 | 対象の案を解決する（current／previous／named／unknown）。決まらなければ最新案への反応に数えない |
| 条件付き受容 | 種類がない（受容になる） | 受容と別の種類 |
| 受容と保留の併存 | 受容を優先 | 無条件の受容に数えない |
| 持続性が決まらない比較 | 欄がない | 継続的な比較に入れない（§4） |

回帰確認として、規則の経路での L字型・通常形の3発話条件の選択が v4 の保存結果と同じこと（340 候補、候補集合のハッシュ一致）を確かめる。

<a id="v5-records"></a>
## 4. 人物別記録と重み

重みの式は変えていない。項目 k の満たされ方 `s = clip((f − lo)/(hi − lo), 0, 1)`、人物の推定効用 `U_p = Σ_k w_{p,k} s_{p,k}`、集約 `F = mean_p(1 − U_p) + smoothmax_{τ=0.05}(1 − U_p)`、編集費用 `M = 10⁻⁴ × 編集数`。選択の鍵は（幾何違反、操作目標の未達数、`round(F+M, 9)`、編集数、変更量、配置のハッシュ）。重みは A＝等重み、B＝継続的な比較による事後の期待重み（格子 0.1。2項目・比較1件で 0.6333／0.3667）、E＝順位重み（2/3・1/3）。

v5 で足した記録の扱い:

| 証拠 | 記録 | その巡の選択 | 次の巡 |
|---|---|---|---|
| 継続的な比較（persistent） | comparisons | B・E の重みに使う | 使う |
| 今回限りの優先（this_turn） | situational | B・E の重みに使う | 使わない |
| 持続性が未確定の比較（unknown） | pending_persistence と situational。質問の案を残す | 既定 `this_turn_only` では使う。`hold` では使わない | 使わない |
| 比較の相手のない重視（emphasis） | emphasis。質問の案を残す | 使わない | 使わない |
| 十分性 | sufficiency（基準＝基準案の公開の値） | 基準を超える分の利益を 0 にする。基準未満は減点 | 本人の後の発話で変わるまで有効 |
| 下限の表明（wish・maintain） | floor | 使わない（採点に下限の項がない） | 使わない |
| 許容 | tolerance | 使わない（結果の記述だけ） | — |
| 条件付き譲歩 | concessions | 使わない | 使わない |
| 今回の操作目標・復元 | op_goals・restore | 未達数として選択の鍵に入る | 使わない |
| 受容・条件付き受容・保留・修正要求 | reactions | 重みに使わない。終了判定だけ | — |

単なる言及・不満・希望の再要求・同じ比較の反復で重みを上げない（v0〜v4 と同じ）。数量・復元の意味が未確定の操作目標は、既存の十分性・希望・比較を失効させない。履歴に残っているだけの情報と、その巡の選択に使う情報は `RecordStore5.effective` で分けて出す。

<a id="v5-termination"></a>
## 5. 反応と終了判定

その巡の一人の状態を、最新の有効案に対して次のどれかに決める（`reactions5.person_status`）。

accept（無条件の明示受容だけ）／conditional_accept／hold／revise／request／accept_with_request（受容と、保留・修正要求・条件・依頼・新しい希望が併存）／accept_other_proposal（旧案・別の案・対象未確定）／interpretation_unresolved（受容はあるが、同じ巡の発話に検証で止まった出力・確認待ち・未対応がある）／technical_failure／no_response／none。

合意による終了は、最新の案が初期配置でなく、全員の状態が accept の時だけである。判定の根拠（イベントID・発話ID・妨げた理由）を巡ごとに保存する。これは記録上の終了条件の判定で、人が実際に受容したという意味ではない。

受容と同じ発話にある「既にある希望の再言及」は受容を妨げない。新しい希望・希望の変更・今回の依頼は妨げる。この線引きは開発上の判断である（[相談事項 O-pw31](../../../decisions_and_open_questions.md#pw-v5-20261215)）。

<a id="v5-status"></a>
## 6. 解釈の状態と再生

確定イベントの記録（v4 の `EventLog`）に、発話ごとの解釈の状態を足した。ok／no_evidence／partial／unsupported／pending_confirmation／validation_rejected／contradiction／technical_failure。技術失敗はイベント 0 件だが「根拠なし」とは別に確定する。確定した解釈は別の抽出器で読み直して置き換えない。同じ内容の再確定・再失敗は何もしない。イベントはIDごとに一度だけ適用する。

<a id="v5-mech"></a>
## 7. 重要度・十分性・許容条件の機構確認

L字型・通常形、基準 P001、v3・v4 と同じ 340 候補（候補集合のハッシュを照合）。対象者 PA の2巡目の発話だけを変え、PB は台本の発話のまま。発話は依頼の6種と、参照用の明示の比較1種。モックの I′ 出力と規則抽出器の両方を通す。記録の変化、その巡で使う情報、保存されるだけの情報、次の巡の有効状態、A・B・E の選択、既存の3案（P002_00128・00108・00131）の順位と効用を保存する（`mech`）。探索的な機構分析で、有効性の証拠ではない。

<a id="v5-diag"></a>
## 8. I′ 新版の実LLM抽出診断の設計

**構成**: 既存30発話（v4 の評価草案）×1回＋新規の意味対照25組・50発話×2回＝130 論理呼び出し。新規は5群×5組。1回目を主な抽出診断、2回目を反復時の一貫性の確認に使う。既存30と新規50は別集計で、同じ発話の反復を独立した発話として数えない。

**開発例と新規例の分離**: `consensus_w5` の実装と指示文を固定（[ハッシュ](protocol/code_fixed_before_authoring.json)）した後に新規50発話を書いた。新規発話は指示文の例示・実装の調整に使っていない。開発例（R1 の59発話、v4 の30発話、v3・v4 の台本、今回の確認文、指示文）との一致・近い重複がないことを照合した。新規発話は開発担当が書いたもので、実利用者から収集した発話ではない。既存30発話は開発例で、指示文の規則の例と語が重なるものがある。

**文脈**: 既存30＝境南（近似）・基準 P001・話者 G4。新規＝L字型・通常形で、基準 P001（LS1）か、P002 まで提示した状態（LS2）。台本の発話は規則抽出器で確定したもの（v3・v4 の保存結果と同じ解釈）を更新前状態とする。

**正解の独立性**: 各発話について次を人手で書いた（[評価例](../../../../../../python-backend/analysis/spatial_step2_pw_v5_cases.py)）。

- `gold`: 発話から期待する証拠。`optional`: 出てもよい証拠。`forbid`: 出てはいけない種類。
- `alts`: 許容する別の解釈と、その解釈での期待状態。評価の後に足さない。
- `expect`: 適用後の期待状態（変わるべき記録の種類、その巡の重み、次の巡の重み、十分性、操作目標、反応、終了）。更新前の公開の状態と仕様から直接書いた値で、変換器の出力から作っていない。

送信の前に、正解の証拠を通常の経路に通し、手書きの期待状態と照合した（80件すべて一致。[記録](iprime3/evaluator_only/gold_path_check.json)）。正解側と実LLM側が共通の変換処理の不具合で一致する場合は、この照合と、実抽出の経路の結果を期待状態と直接比べることで検出する。固定前に見つかった書き誤りは1件（e30 の別解）で、理由を記録して外した。

**採点規則**（[設計](iprime3/protocol/design.json) の `scoring_rules`）

- 証拠の段: 正解の証拠ごとに同じ種類の出力を対応づけ、種類ごとの欄（項目・向き・範囲・数量・持続性・比較の組・復元の読みと基準・反応の対象）を照合する。欠落・余計な抽出・種類の誤り・逆向き（向きの反転、比較の入れ替わり）を分けて数える。exact＝全て0。acceptable＝正解か別解のどれかで exact。
- 状態の段: 同じ更新前状態の複製に、正解の証拠と実際の出力を別々に適用し、記録・重み・操作目標・次の巡・反応・終了の鍵で比べる。
- 選択: LS1 の新規36発話を事前に指定した。同じ 340 候補・同じ集約・同じ編集費用・同じ同点規則で A・B・E を計算する。LS2（候補集合が保存されていない）と境南（候補数が多く、v4 で優先発話が選択を変えなかった）は指定しない。
- 共通の評価基準: 選択が違った時は、正解の経路の記録から作った共通の公開希望・基準配置 P001・正規化で両方の配置を比べ、同じ方式の正解の経路の人物モデルで両方を再評価する。参照モデルの重みと十分水準は設定値で、本人の真の値ではない。評価側の模擬効用は別の列にし、発話と整合しない場合があることを明記する。
- 終了: 群5の10発話と既存の3発話で、もう一人の反応を受容に固定し、誤った合意終了と合意の見逃しを分ける。
- 対照組: 組の両方の発話について、変わるべき鍵（contrast）と保たれるべき鍵（invariant）が期待状態と一致。送信前の通し確認で、期待状態の全ての鍵で見る厳しい数え方（pass_strict）を足した。
- 比較の形: 明示・間接・根拠不足ごとに、比較が抽出されたか、向き、持続性を、別解で exact になったかとは別に数える。

**送信と費用管理**: R1 と同じ送信口・予約・精算・台帳（`consensus_pub/llm_io.py`）を使う。送信前に「バイト上界の入力×$2.50/1M＋出力上限×$10/1M」を予約し、上限（$6.00・260 試行・出力 312,000）を超える時は送らない。課金不明の試行は予約額で留保する。完了した呼び出しは再開で送り直さない。再試行は通信の一時的な失敗と形式の失敗だけ、1呼び出し最大2試行。偽通信での確認13項目に合格してから承認記録を作る（[確認](iprime3/checks/checks_summary.json)、[承認記録](iprime3/protocol/approval_i3_pw-i3-20261215a.json)）。

R1（pw-llm-extract-v1）とは入力・出力・種類・評価例が違うので、R1 の成績との単純な比較を性能向上の根拠にしない。

<a id="v5-rerun"></a>
## 9. 再実行

```
cd python-backend
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5.py local
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5.py mech
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5.py freeze      # 固定済みなら照合だけ
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5.py estimate
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5.py checks
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5.py score --run-id pw-i3-20261215a
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5_posthoc.py   # 事後の探索的な集計と、使用量・台帳の照合
PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v5_report.py
PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w5
```

`approve`・`real` は承認された実行でだけ使う。保存済みの応答からの採点（`score`）は送信しない。

<a id="v5-not-implemented"></a>
## 10. 実装していないもの

- 確認質問の送信（質問文の案を記録するだけ）、複数案の提示、発話ごとの即時編集、選好確認の UI。
- 下限の表明を選択に使う項、許容・譲歩を重みや制約に使う規則、比較の相手のない重視を重みに使う規則。
- 個別の物体を指した操作、複数範囲の either・equal の評価、物体の位置の復元、領域の分割・統合。
- 本人役の実LLM実行器、R2 の対話ループの v5 版、画像の送信経路。
- 石山公園の環境。
