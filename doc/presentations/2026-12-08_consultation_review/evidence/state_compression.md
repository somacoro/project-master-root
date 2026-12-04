# 全履歴＋推定状態／直近履歴＋メモリ：出典監査

2026-12-04。読み取り専用の確認。研究API・実験・方式変更を行っていない。作成物は本相談版の `evidence/` 内のみ。

## 1. 凍結コードとの対応

凍結時のコード実体コピーを見つけた、とは説明しない。実験の凍結manifestに記録されたSHA-256と、読んだソースファイルのSHA-256の一致を確認した。一致したファイルはその凍結版の内容として読める。結果は `state_freeze_hash_checks.json`。

| 実験 | 凍結ID | 一致を確認した主要ソース |
|---|---|---|
| v15開発診断 | nv15dev-a7e01ee3c440 | stated.py、session.py、selector.py |
| v15独立予備 | nv15prelim-5aab943637c4 | 上記＋presentation.py |
| 圧縮v1 | nv15cmp-2102615f5e79 | 上記＋compress.py、gate_v2.py |
| 長系列v2 | nv15cl-design-21e73f10d20b | 上記＋compress_v2.py |

全て `python-backend/plaza_backend/nextver/` 配下。長系列の実行・集計スクリプトは旧設計凍結から1ファイルのみ変更され、追補 `freeze_long_design_v1_addendum1.json` に新旧hash・理由が保存される。これは運用・集計の訂正で、方式・系列・窓・プロンプト・採点は不変。選択直前の実payloadは `compress_long_v1/stage2/freeze_preselect_v1.json`（nv15cl-presel-8e8f91e59762）で固定。

## 2. 共通する処理と、3種類の表現の区別

発話→LLM解釈（数値・意味・対象・範囲等を抽出）→Python検証（原文抜粋・数値・単位の対応）→内部の言明・距離証拠台帳→対象・参照木・課題・要求系列への適用判定→選択用ビューの構成→候補選択LLM→candidate_id。

このv15と圧縮方式はLLMの追加学習ではない。区間推定の式は `estimated_boundaries` を作る状態形成の処理であり、最終候補をその数式のargminで決めていない。

| 種類 | 実際の形式／出典 |
|---|---|
| プログラム内部 | `Session.pref` というPython辞書。`pref['stated']` は言明 items/observations/drops、`pref['distance']` は評価証拠 evidence と推定等。`stated.py:68,124-160`、`session.py:69-107` |
| 保存・復元 | `committed_scene.json` に `{ "scene": ..., "preference_state": self.pref }` をJSON保存。復元はその2キーを読み `Session(...saved['preference_state']...)`。`python-backend/plaza_backend/session.py:50-54,290-301`。実ファイル例：`doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-hist-1/sessions/L1/committed_scene.json` |
| 選択器へ提示 | 同じ名前の `preference_state` でも、保存全体ではない。全履歴＋状態では `stated.selection_state(...)` の b-state-v1（独立予備はB0 reading_guide付き）、圧縮では `compress_v2.build_memory(...)` の文脈依存ビュー。`selector.py:89-111,155-160`、`presentation.py:142-155`、`compress_v2.py:54-140` |

LLMへの入力は、構造化辞書を `json.dumps(SEL.build_user(common,state), ensure_ascii=False)` でJSON文字列にしたuser message。状態の数値を保存していることと、数式で最終判断することは別である。

### v15の入力

共通入力は `dialogue_history`、`presented_proposals`、`current_request`（text/structured）、`objects`、`site`、`reference_tree_id`、`candidates`。Aは `preference_state:null`、Bは推定状態。過去の提示案の実距離もA/B共通（Bだけが距離の新事実を持たないようにする）。候補には `moved_m` と参照木・最寄り木までの距離を共通の2桁精度で示す。現在の明示指示を優先し、距離を読み取れないときは移動量小を優先するプロンプト。最終候補IDの実在を検証する。

`selector.py` の基底はsel-ab-v2。独立予備と圧縮で使われる実プロンプトは `presentation.py` の ABSelectorV3 が構成するsel-ab-v3（状態は「補助情報」、読み方は状態内reading_guide）。基底ソースのVERSIONだけを見て実験をv2と呼ばない。

## 3. 意味ごとの更新・適用

| 観測 | 内部保持と更新 | 後続への適用 |
|---|---|---|
| 操作目標 operation_target | 原文、値、対象、参照木、課題・要求系列を保存。durationをthis_requestに固定 | 同じ要求系列・同じ対象の `current_request.structured.operation_targets`（全条件共通）。後続用の好みにしない |
| 希望帯 preferred_band | 数値帯と原文、objects/duration/exceptionを保存。希望帯自体は区間推定へ投入しない | 物体・期間の両方が既知で合うときstated_by_user。どちらかunknownならheld/uncertain |
| 受容の言明 acceptance_statement | 端点をacceptableとして距離証拠に追加（L≤a、b≤U）。同一発話を1 observation_idとする | stated_by_userとestimated_boundaries。帯の外を嫌うとは推定しない |
| 相対訂正 relative_wish | 操作として実行、同じ要求系列に保持 | 現在要求のrelative_wishesへ共通提示。厳密な受容境界にはしない |
| 提示案に「遠すぎる」等 | 幾何計算の実距離d・評価語・対象・範囲を証拠へ | 適用可能な評価のみestimated_boundariesへ。最適点ではない |
| 新しい同範囲の希望帯 | 同参照木・同範囲の旧希望をsupersededへ。範囲unknownなら同要求系列・同対象内のみ | 新しい有効な内容を用いる |
| 撤回 | 最新の有効な言明をretracted。受容言明由来の距離証拠も撤回 | 監査記録には残るが有効な好みにしない |
| 課題終了 | lasting以外と例外をtask_endedへ | lastingは残る。失効値を有効な希望へ復活させない |

正確な実装：`stated.py:124-160,169-215,239-297,300-321,338-405`。参照木が違えば不適用、参照木未決は保留。今の評価配置は木1本で、複数木参照解決拡張は未実施。

## 4. 本編へ使える実データ抜粋

以下は説明用に作った例ではなく、保存された実験記録の抜粋。省略したキー・配列要素は「…省略」と明記する。完全な採取例は `state_snippets.json`（`state_actual_samples.json` も保持）。

### 4a. 発話→内部記録→Cへの提示

出典：`doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl` 行1（L1|E1）。`snapshot.common.dialogue_history` のturn4：

> 普段はどのベンチも、木から2〜3mくらいが落ち着きます。このベンチもそのくらいに置いてください。

`snapshot.stated_items` のds001（他のキーを省略）：

```json
{
  "statement_id": "ds001", "source_kind": "preferred_band",
  "source_span": "普段はどのベンチも、木から2〜3mくらいが落ち着きます",
  "value": {"type":"range", "a_m":2.0, "b_m":3.0},
  "target_object_id":"bench-001", "reference_object_id":"tree-001",
  "scope":{"objects":"all_benches","duration":"lasting","exception":false},
  "status":"active", "turn":4, "task_id":"t001"
}
```

同じ発話の操作目標は別のds002（同じ観測の記録）となり、duration:this_request。同じ発話に複数の意味を残し、独立した観測2件とは数えない。

実際に送ったCのJSON文字列内の抜粋：`compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl` 行5、`transport.request.messages[role=user].content` をJSONとして読んだもの：

```json
{
 "current_request":{"text":"こっちのベンチも、いい感じに配置してください。", "structured":{"target_ids":["bench-002"],"operation_targets":[]}},
 "preference_state":{
   "memory_version":"compress-mem-v2",
   "preferences":[{"id":"ds001","meaning":"希望帯","range_m":[2.0,3.0],
     "said":"普段はどのベンチも、木から2〜3mくらいが落ち着きます", "turn":4,
     "scope":{"objects":"all_benches","duration":"lasting","exception":false}}],
   "evaluation_constraints":null,"restrictions":[],"uncertain":[]
 }
}
```

共通の配置・候補・参照木・reading_guide等を省略。直近履歴にはturn17〜20の4項目だけがあり、turn4はない。Cはメモリから2〜3mの希望を使い、Fと同じ2.79mを選び、Rは3.53mを選んだ（模擬区間[1.5,3.5]）。出典：同selections.jsonl L1|E1／各条件r0,r1。

### 4b. 全履歴＋状態の実送信例

出典：`doc/research/nextver_v15/nv15-prelim-ab-1/api_calls.jsonl` 行7、P1/sim-404-0/task2、B・r0。

```json
{
 "preference_state":{
   "state_version":"b-state-v1",
   "stated_by_user":[{"id":"ds005","meaning":"preferred_band","range_m":[3.0,4.0],
     "said":"普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます",
     "scope":{"objects":"all_benches","duration":"lasting","exception":false}}],
   "estimated_boundaries":{"status":"upper_side_only","constraints":"U < 4.81",
     "boundary_hypotheses_m":{"L_range":null,"U_range":[0.0,4.75]}}
 }
}
```

原文と距離：dv001「5.3mだとまだ少し遠いです。」実距離5.31m、dv002「4.8mだとまだ少し遠い」実距離4.81m。`U_range[0,4.75]` は仮説の取り得る範囲で、本人の受容区間[0,4.75]を意味しない。共通履歴16項目、現在要求・候補等、uncertain/not_applicable/reading_guideを省略。Aにも同じ原発話・提示案の距離がある。圧縮v2はこのL_range/U_rangeそのものを送らず、constraintsと距離評価の根拠を送る。

### 4c. 既知の適用範囲を送る実例

L1|E3の実C：`compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl`（行番号はstate_snippets.jsonのactual_C_payload.source）。

```json
"evaluation_constraints":{
 "constraints":"L <= 4.09、4.09 <= U",
 "evaluations":[{"id":"dv001","evaluation":"この距離でよい",
   "distance_of_presented_proposal_m":4.09,"turn":54,"task":"t003",
   "scope":{"kind":"general","confirmed_by":"範囲の確認への回答（dq001）"}}]
}
```

全体のメモリには別途、有効な4〜5mの希望帯。v1で出力漏れだったscope/task/turnをv2で提示した。新しい一般化をしたわけではない。

### 4d. 失効・撤回・範囲不明（長系列の実記録）

| 時点 | 内部台帳 | Cのメモリ／出典 |
|---|---|---|
| L3|E1 | ds001「今回の展示の間だけ、どのベンチも木から5〜6m…」、scope.duration:this_task、status:task_ended | null。旧5〜6mをメモリへ再掲しない。opportunities.jsonl行6 |
| L3|E2 | ds005「ベンチはいつもどれも木から1〜1.5m…」、status:retracted | null。旧1〜1.5mを再掲しない。同・行7 |
| L3|E3 | ds006「木から3mくらいが落ち着きます」、source_kind:preferred_band、scope.objects/duration:unknown、status:active | uncertainにvalue_m:3.0、said、turn50、scope unknownを保持。preferencesは空。同・行8 |

本実験の長系列8時点ではrestrictions_visibleはすべて0（制限が窓外）。restrictionsの非空例が観測されたとは見せない。欄の意味は実装として「窓内に出所手番が見える利用者の撤回・言い直し・例外・対象限定等」と説明し、実測0と分ける。窓外でも原記録は監査用に残る。

**メモリへの非掲載≠選択器の全入力から除外。** 現在要求と直近履歴は別入力として残る。評価用真値と未来発話は、状態形成にも選択にも入力しない（長系列の `input_checks.json` に leaked_later_utterances/forbidden_keys の検査結果）。

## 5. 全履歴＋状態：開発と独立予備を分離

データの手順：開発診断は旧v14で生成された対話の事前選定28機会を固定し、その時点までの発話からv15状態を再構成。同じ元履歴・配置・候補をA/Bへ入力し、状態欄だけを変えて選択する。A/Bで後続対話を分岐させた閉ループ評価ではない。

| 実験 | 条件・分母 | 主要結果 | 解釈 |
|---|---|---|---|
| E18 開発診断 | 旧C2/C3の24対話由来28機会、区間あり25×2=50／条件。A/B/D各56選択、全168。履歴4〜25項目、上限80。既存履歴を再利用、新たに解釈と選択 | A43/50・B33/50・診断D50/50。Aだけ成功11、Bだけ1。正しい帯が適用された6機会ではA/B12/12 | この集合ではBが下回る。Dは評価真値を入れる診断で、実際の抽出・学習の成績ではない。保留の印が原因と断定しない |
| E19 提示比較 | E18と同じ28機会・保存状態を再利用。共通sel-ab-v3でA/B0/B1、全168セル、各50採点 | 全条件42/50、成否の違う対0。代理誤転用A4/18、B0/B1=0 | 悪化が消えた原因をv2/v3枠付けへ確定しない（別実行）。代理4は同配置・課題の2履歴×2反復。B1は境界仮説幅を省き、完全な同事実言い換えではない。B1は不採用 |
| E20 独立予備 | 新しいLLM利用者役8×未見3配置(seed404)=24生成履歴、2課題48予定機会。到達47、区間定義39×2=78採点／条件（未到達0）。実選択188=47×2条件×2。履歴4〜25項目、上限80 | A50/78、B45/78。到達した区間定義の76対では同71・B悪5・B良0。U3適切転用10/18対10/18、代理誤転用6/16同点 | 適合改善・誤転用抑制とも支持しない。未到達1を分母から除かない。人の効果・対話負担・正式非劣性は未評価 |

出典：`dev-diag-1/report.json`（by_condition/paired_B_vs_A）、`present-cmp-1/report.json`（by_condition/pairs）、`nv15-prelim-ab-1/report.json`（main_in_interval_over_planned/pairs_B_vs_A/by_group）。`state_metrics_verified.json` にraw reportとledger E18〜E28を収録。

独立予備の失敗5選択は3固有機会の反復：

- P1/sim-404-1/task1（2回）：過去の3〜4mは別要求の操作目標。Bは持ち越さず移動量最小、Aは持ち越して成功。
- P3/sim-404-2/task2（1回）：期間lastingだが物体unknownの「3mくらい」をBが保留。
- P7/sim-404-2/task1（2回）：過去に採用した2.72mをAは手掛かりにし、Bは別ベンチの採用として持ち越さない。

出典：`prelim_eval_results_2026-12-03.md §3`、`nv15-prelim-ab-1/analysis.json`、selections.jsonl。代理誤転用6件は全てA/B同じセルで、両方が制限距離を使わず選んだ最小移動候補が偶然制限帯に入った。位置の代理と内部の証拠誤利用を混同しない。

## 6. 方向転換を支える補助診断（本編1枚／詳細付録）

| 実験 | 条件 | 結果・限界 |
|---|---|---|
| E21 ゲート＋限定履歴制御 | 3基本系列（値違いの対を含む5履歴）、11機会、A/B15/G/GH×2=88、履歴9〜29 | 全条件22/22で天井。利益は見えない。S1の「このベンチを」を対象限定として制御する偽陽性が見つかった |
| E22 例示情報棚卸し | 独立予備24履歴から参照表現39発話・22要求系列。後続へ使える例示5 | 例示×後続機会7組=適用1・課題限定2・保留4。適用1ではA既に2/2成功、判定不能のためAPIを始めない |
| E23 中立負荷 | 保存した解釈を再生しgate-vr-v2で入力作成。11機会×A/GH×短/負荷×2=88。短9〜29→負荷59〜79手番 | 全4条件22/22。実入力+7,798トークン。Aが崩れないためGHの利益を測れなかった。長さと証拠からの距離が同時に変わるので純粋な長さの因果効果ではない |
| E24 保証付き介入解析 | 独立予備の保存A=47機会×2=94。連続領域の整合区間で解析、API0 | 絶対受容保証0/94、Aに対する相対改善0/94。証拠なし64・片側だけ26・Aと受容点の間に候補なし4。系列診断は絶対4（精度判定不能）・相対0。一般的に保証介入が不可能とは言わない |

V=今回に適用できる情報、R=利用者が実際に述べた制限（圧縮の直近条件Rと別記号）。gate-vr-v2の修正は単に「だけ・のみ必須」ではなく、「今回の操作対象指定」と「他対象との扱いの違いを述べた転用制限」を区別すること。出典：`seqdiag_v1/seqdiag_results_2026-12-03.md`、`seqdiag_v2/track1/summary.json`、`track2/nv15-track2-sel-1/report.json`、`seqdiag_v2/common/guarantee_v2.json`。

## 7. 圧縮の比較手順と条件

あらかじめ用意した人工の対話台本を、規則の反応と実LLM解釈で履歴化する。同じ元履歴の同じ時点をF/R/Cへ与え、共通の候補から選ぶ。自由に話すLLM利用者役と方式ごとに分岐する対話ではない。履歴の採否・配置・後続発話は元台本のまま固定し、各方式の選択後の対話負担を測らない。

- F：全履歴（上限80）＋共通入力、状態null。
- R：現在要求の系列を途中で切らず全部＋直前に完了した1系列。実データでは4履歴項目＋窓内提示案1件。状態null。
- C：Rと同じ共通入力＋保存状態から構成したメモリ。R/Cは状態欄以外一致。
- preferences、evaluation_constraints、窓内に見えるrestrictions、uncertainを提示。L_range/U_rangeは提示しない。何もなければnull。

| 条件 | 短系列v1/v2 | 長系列v2 |
|---|---|---|
| データ | 人工8系列(seed707の8配置) | 人工3系列(seed808の配置5/17/19) |
| 固有時点 | 16（区間あり14） | 8（区間あり6） |
| 反復・全選択 | 2反復、32／条件、v1は全96 | 2反復、16／条件、全48 |
| 距離採点分母 | 14×2=28／条件 | 6×2=12／条件 |
| F履歴 | 7〜25項目 | 20,44,70／29,67／31,45,66項目 |
| 再利用 | v2のF/Rはv1の選択を再利用（payload/設定一致）、Cは新規28＋入力不変の旧C4 | 全48選択を同時期に新規取得 |
| 評価 | 設計者の模擬区間に候補実距離が入る割合。人の満足ではない | 同じ。範囲不明を後から一般へ変えない |

2反復は独立な利用者・系列ではない。メモリ構成の完全保持と品質を別に検査。v1の「必要情報18/18保持」は主にID残存で、意味・対象・課題・手番・範囲まで全次元の保持は0/18だった。v2で既知情報の出力漏れを直して18/18。これは保持検査であって品質の因果確認ではない。

## 8. 品質（短・長を同じ改善グラフにしない）

| 比較 | F | R | C | 内訳 |
|---|---:|---:|---:|---|
| 短v1 | 28/28 | 2/28 | 25/28 | C対R改善23、悪化0。C対F悪化3。旧結果保持 |
| 短v2 | 28/28再利用 | 2/28再利用 | 26/28 | 新たに成功へ変わったのはQ7|O1の1回目だけ（2.57m→4.97m）。異時点取得でscopeだけの一般因果効果を確定しない。F補助14回は旧候補と14/14一致 |
| 長v2 | 12/12 | 4/12 | 10/12 | C対R改善6=3固有時点×2、悪化0。C対F悪化2=範囲不明1時点×2 |

長系列L3|E3：希望「木から3mくらいが落ち着く」は対象・期間unknownとしてuncertainに残る。C/Rは移動量最小3.54m、Fは原文から2.94m。模擬区間[2.5,3.5]からCは0.04m外。二値指標では2/12=16.7ポイント差だが距離差も見せる。単なる記録欠落ではない。区間や許容差を結果に合わせて変更していない。

長系列の適切転用・区間定義のある制限/失効10セルではC=Fの候補。メモリが撤回/失効値を復活させた例0、代理誤転用0。ただし短Rの代理4は、例外を知らない最小移動が偶然制限帯へ入ったもので、例外の内部利用と同じではない。

出典：`compress_v1/nv15-compress-sel-1/report.json`、`compress_long_v1/stage2/nv15-cmplong-short-1/report_short_v2.json`、`compress_long_v1/stage2/nv15-cmplong-sel-1/report.json`（main/pairs/per_opportunity）。選択jsonlから成功・トークン・費用を再計算して `state_numeric_recount.json` に保存した。

## 9. 入力と費用を分離

### 実測入力

長8時点×2反復のprompt_tokens合計：F93,698／R60,758／C66,564。C/F=0.71041、**29.0%減**（単純平均ではない）。メモリ増分C−Rはメモリあり6時点で428〜594トークン、null2時点。

30%以上減は4/8時点。ただし成功2時点はRも成功、メモリnull1、C失敗1。CがRを回復した3時点でも8.2%・25.9%・13.7%は減った。

訂正図タイトル：**「30%以上の入力削減と、CによるRの適合回復は、同じ時点では観測されなかった」**。一般的な両立不可能を意味しない。

### 実測使用量×設定単価の台帳推計

長系列評価時点16セル／条件：F$0.195926／R$0.129476／C$0.141268、CはF比**27.9%減**。請求実績ではない。キャッシュ割引なしの設定単価を使用。状態形成は別。

実際の解釈送信74（成功73＋タイムアウト1）、$0.659146（不明1回の最悪値予約$0.0299を含む）。処理の非API時間約8秒は状態更新だけを分離して測っていない。Pythonメモリ構成0.013ms/回は当該評価時点の測定。実行全体$1.511558は研究データ取得費用で、運用総費用ではない。

短v1はF入力140,780/C133,470で5.2%減、台帳選択費用F$0.299390/C$0.284640で4.9%減。これを短v2の入力削減としてラベル付けしない。

### 全系列の費用は別のモデル試算

評価時点以外の選択は各方式で実行していない。各系列22提案時点の推定payloadと、実際の解釈費用を発話番号で対応付ける配分モデル。反復は利用回数に数えない。

| 系列 | 共通処理（状態形成配分0） | 追加部分の配分 | 解釈全額負担 |
|---|---:|---:|---:|
| L1全提案 | +$0.0508 | −$0.0179 | −$0.1625 |
| L2全提案 | +$0.0499 | −$0.0173 | −$0.1567 |
| L3全提案 | +$0.0512 | −$0.0213 | −$0.1881 |

これはキャッシュ割引なし。厳密な上下限ではなく、費用配分の感度シナリオ。候補2件以上だけ数える保守的基準では9〜11選択／系列となり、共通処理+$0.0162〜0.0245／追加配分−$0.0476〜0.0525／全額−$0.1869〜0.2149。

キャッシュ50%割引シナリオ：共通処理+$0.0144〜0.0180、配分−$0.028〜0.032。90%割引：共通処理でも−$0.008〜0.014。Fの追記履歴は長い前置きが一致するため。cached_tokensの記録があることは、実運用割引率・請求額の確認ではない。

出典：長report.jsonのeval_point_api/interpretation_actual/costs_prefix_model_estimate、`compress_long_results_2026-12-04.md §4-5`、`analysis/nextver_compress_long.py` のprefix_costs（モデル式実装）。

## 10. 訂正点・未確認事項

- READMEの実装初期「実APIは1回も呼んでいない」は、その作成時点の記録。本相談で研究全体の最新状態として使わない。
- v15の「保留の印が悪化を起こした」は因果未確認。開発の観測と原因候補を分離する。提示比較でも原因を確定していない。
- 独立予備のA50/78・B45/78を開発43/50・33/50と混ぜない。前者の未到達は分母に残す。
- 「圧縮状態が全履歴を上回る」は不支持。人の満足・訂正負担・自然発話閉ループは未検証。
- 「18/18保持」はID中心の検査だった。全次元の保持とは言わない。
- 「scope修正で回復」は、異時点取得で1セルの成功変化。scopeのみの一般因果効果を確定しない。
- 「入力削減と回復は別」は、30%以上を付けて訂正。回復時点にも小さい削減はある。
- 「22〜71回の損益分岐」は撤回。評価時点2回のみを利用とした旧試算を流用しない。
- 抽出費用0・追加配分・全額は厳密な上下限ではない。総費用モデルと実測使用量×台帳単価を分離する。
- 「共通処理なら正」はキャッシュなしモデルに限定。90%感度では負。
- ゲートRの判定を「だけ・のみが必須」と言い切らない。対象指定と他対象への転用制限を区別する修正。
- 実際の請求額・運用キャッシュ、未見系列での圧縮、同事実の文章メモリ比較、同入力予算の直近履歴比較、人の意図ラベル確認は未確認／未実施。

## 11. 本編16枚の候補（必要なら分割）

1. v15の意味別保持：操作目標・希望帯・受容・評価を分ける処理図。
2. 内部辞書／保存JSON／LLMへ提示する派生ビューを実例で分ける（prefの同名衝突に注意）。
3. 全履歴A/Bの入力比較と実送信B例（U<4.81、仮説幅は受容帯ではない）。
4. 開発診断の条件・結果（43/50対33/50、診断D50/50）＋提示比較42/50。
5. 独立予備の手順：8利用者役×3配置、固定履歴、48予定/47到達/78採点。
6. 独立予備の結果と失敗3機会：A50/78・B45/78、5悪化/0改善、代理の限界。
7. ゲート・例示・負荷・保証診断から、履歴切詰めを検証する問いへ（詳細付録）。
8. 圧縮F/R/C：同じ元履歴を同時点で比較、現在系列＋直前1系列の窓。
9. 実際のpreferences/evaluation_constraints例。L/U仮説幅を出さない。
10. 失効・撤回・範囲不明と、メモリ非掲載≠全入力除外。
11. 短系列：条件・v1/v2品質、旧F/R再利用、1セル変化と保留差。
12. 長系列：条件・品質12/12/4/12/10/12、固有時点と2反復を区別。
13. 残る失敗：L3|E3の2.94m対3.54m、区間外0.04m。
14. 入力合計29.0%減、30%以上の内訳と回復時点の削減。
15. 評価時点の台帳選択費用27.9%減と、別の状態形成費用。
16. 全系列費用は配分モデル。共通/追加/全額、キャッシュ未確認。支持範囲を限定。

付録候補：完全JSON保存例、意味別USAGE全行、E18原因区分、E19B0/B1差、E20型別結果、ゲートV/R4分岐と偽陽性、例示5件、負荷設計、保証の2定義、長8時点表、全費用モデルとキャッシュ、凍結hash対応。
