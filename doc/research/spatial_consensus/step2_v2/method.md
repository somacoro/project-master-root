# ステップ2 v2 の方法（公開／非公開の情報境界、2026-12-06）

入口は[README](README.md)。U10（[決定記録](../decisions_and_open_questions.md#management-20261206)）と[比較計画§1](../step2_v1/comparison_plan_and_api_estimate.md#information-boundary)の情報境界を実装した版。ここに書く型・規則・値は**この版の暫定案（システムの設定）**で、比較で選ばれた方式でも、教授との確定事項でもない。旧v1（理想図→全候補→支援側store）のコード・結果は変更せず残し、旧版の再現に使える。

> **2026-12-07 v2.1**: 下の補足で挙げた未修正事項（I の検証、複数成分、公開履歴、FH への記録由来情報）は v2.1 で修正し、無料確認した（[§11](#v2-1)、[結果](v2_1/results_2026-12-07.md)）。§1〜10 は v2.0 の記述として保持し、v2.1 で変わった点は §11 に書く。
>
> **2026-12-07 v2.2**: 同日の再照合で挙げた段階A前の局所修正を行い、無料で確認した。修正したのは次の点である。
>
> - 失敗原因を構造として保持する。
> - 通信の一時的な失敗に限り、全体で 1 回だけ再実行する。
> - 中断から再開できるようにする。
> - 予約の上界を設ける。
>
> あわせて、反応の出所と時点別の判定を評価側に加えた（[§12](#v2-2)、[結果](v2_2/results_2026-12-07.md)）。§11 は v2.1 の記述として残す。
>
> **2026-12-07の適用範囲の補足（v2.0 のコードについて）**: 本文の「検証済みの操作」は保存した開発例の範囲であり、実LLMが返す全操作の形式・必須参照・適用の安全性を確認した意味ではない。複数成分の反復／変更、公開履歴、FHへの記録由来情報の流入に未修正事項がある。[結果§9](results_2026-12-06.md)と[段階A前の修正対象](../step2_v1/comparison_plan_and_api_estimate.md#llm-connection-v2)を参照。理想で成り立つ記録の割合は理想との整合の代理指標で、発話解釈の正解率や利用者役忠実度そのものではない。

## 1. 処理の流れ（図: [figures/boundary_flow.png](figures/boundary_flow.png)）

```
利用者役 P_i（本人の理想図・私的条件＋公開の状態）
   │ 生出力 {"acts":[{text, selected, reaction, proposal_id, ops(診断のみ)}], "private_note"}
   ▼
公開境界 publicize_p_output（許可欄だけから公開イベントを作り直す。話者・イベントIDは実行側）
   │ PublicEvent（発話・選択ID・明示の反応。private_note・未知欄・actor/system_opsは昇格しない）
   ▼
解釈器 I（公開発話＋公開の場面＋話者本人の公開由来の記録 → 検証済みの操作）
   ▼
人物別の記録 person-pref-v2（希望・不可条件・許容条件・今回の操作目標・反応。言い直し／明示の変更／不明確／新規を区別）
   ▼
生成器 G（公開仕様＋全員の有効な記録＋直前の案 → 共有案・探索状態）── 出力検証（公開ID・既存の幾何検証）
   ▼
公開の状態（共有案・未充足の公開希望・発言）→ 各 P_i へ。各人の公開反応 → 更新・再提案
   → agreed（最新の同じ案に全員が accept）／round_limit／technical_failure
評価者 E: 私的情報＋P の完全記録＋支援側の保存記録を読み、評価だけを出す（支援側へ戻さない）
```

**例（開発例 d3_partial、台本の利用者役・規則の解釈器。[図](figures/d3_partial/panel_small.png)）:** A の発話「ベンチ1は木1から2.5m以内がいい」→ 公開イベント `A-in-1`（private_note は落とし、落とした事実は評価者側の監査だけに記録）→ I が `add_wish`（A:w001、bench#1–T1 の距離、hi=2.5、source=stated）→ G が P001 を提案（A:w001・B:w001 が未充足）→ A は request_change、B は accept → 再提案 P002 → 両者 accept で agreed（2ラウンド）。A は公開希望（≤2.5 m）が未充足のまま、私的条件（≤3.6 m、評価者だけが知る）を満たす P002 を受け入れた。受容しても A の希望は書き換えない。

## 2. 役割の入出力契約（roles-contract-v1、`consensus_pub/roles.py`）

| 役割 | 入力（`check_role_input` の許可キー） | 出力・検証 |
|---|---|---|
| P_i | `person_id`、`private`（本人の理想配置・私的条件の説明・理想図のファイル名とハッシュ・私的関係の件数）、`public`（公開の場面・現在の案・未充足の公開希望・公開履歴・固定物） | pub-p-out-v1。`publicize_p_output` が公開化。他者の私的情報は入れない |
| I | `event`（公開イベント）、`scene_public`、`current_proposal`、`speaker_records`（話者本人の有効な記録の要約）、`issued_proposal_ids` | `{status, ops, clarification, unsupported, notes, rules}`。ops は `sanitize_public_op` と同じ検証、actor は話者に固定 |
| G（記録→生成器） | `scene_public`、`base_layout`（直前の案、初回は公開初期配置）、`state_view`（全員の有効な記録）、`params` | `{status, layout, search_state, …}` → `validate_g_output` |
| G_full_history（全履歴LLMの入力形式） | `scene_public`、`public_history`（全公開発話・選択・反応・案の発行）、`proposals`（過去の公開の案と未充足ID） | 同上の検証。各人の充足表は検証後の配置から同じ定義で作り直す |
| E | 私的情報、P の完全記録、支援側の保存記録 | 評価専用（`evaluate_pub.py`）。どの支援側関数からも呼ばれない |

I・G の入力に私的な欄名（理想・私的条件・private_note 等の拒否リスト）が入ると `check_role_input` が例外にする（多重の防御）。LLM へ送る形は `compact_role_input`（公開仕様から描画用の凡例・画素の規約を除き、敷地・固定物・在庫・寸法・座標系の定義だけを残す決定的な変換）で、新しい情報を足さない。

## 3. 公開境界（pub-boundary-v1、`consensus_pub/boundary.py`）

- **公開イベントは封印した不変クラス**（`PublicEvent`・`SystemEvent`）で、境界関数だけが作れる。session は他の入力（生の辞書・P の生応答）を `not_public_event` として、内容を記録せずに拒否する。
- **作り直す**: P の生応答を支援側へ渡してから削るのではなく、許可欄（text・selected・reaction・proposal_id、診断モードのみ ops）から新しい辞書を組み立てる。話者は実行側が決め、イベントIDも実行側が付ける（`A-in-1`、`A-r1-1`）。落とした欄・問題は評価者側の監査（`audit`）だけに記録する。
- **選択ID・反応**: 公開の可動物体・固定物の ID だけ。反応は accept／request_change／hold の列挙と発行済みの案 ID だけ。
- **操作の深い許可リスト**（`sanitize_public_op`）: 人物の操作の種類だけ。actor は話者に固定し、別の actor（system を含む）を書いた操作は拒否。入れ子の未知キーは落とす。スロット名は `{話者}:{発話ID}:s{k}` へ付け替え、他人のスロットは拒否。点の座標は公開仕様から取り直す。帯の出所は stated 等の許可値だけ。相対訂正の既定量（system_rule）・視点（frame）はシステムの既定値と一致するときだけ残す。
- **保存・復元・ログ再読込**: 支援側の保存記録（`pub-support-snapshot-v1`）は許可キーの一覧と私的な欄名の拒否リストで読込時に検証し、保存した各イベントを同じ公開フィルタで作り直してから復元する。
- **公開入力の独立性**: 敷地・在庫・共有ID・人物・公開初期配置は事例の公開欄だけから作る（`build_scene_public`）。私的理想の件数・座標・IDから補完しない。E の結果を支援側へ戻さない。実際に公開された発話は正規の公開情報として使う。
- **画像基盤の位置**: ステップ1の描画・抽出・関係計算は P／E 側で使う（理想図の作成、P への私的ビュー、E の「画像経由の記録の忠実度」）。支援側の主経路で「理想図→全候補→store」は使わない（`add_candidates` 等は `not_in_public_path` で拒否）。

## 4. 人物別の記録（person-pref-v2、`consensus_pub/store_pub.py`）

v1（`consensus/prefs.py`、変更なし）の表・検証（所有者・システム欄・参照・単位・出所）を継承し、候補表を持たない。

| 表 | 意味 | 公開発話との対応 |
|---|---|---|
| wishes | 本人の希望（帯）。持続 | 「2〜4mにしたい」→ 帯 [2,4]。範囲外の禁止・範囲内の全受容にはしない |
| hard_limits | 本人が明言した不可条件 | 「絶対に〜は嫌」だけ。否定の言い方を補集合へ読み替えない |
| accept_conds | 本人が明言した許容条件 | 「…までなら受け入れられる」 |
| op_targets | 今回の操作目標（基準の案IDが必須）。次の案だけに使い、使った後は used | 「もう少し右」→ magnitude.status=unspecified、既定量はシステム設定 |
| reactions | 案への反応。記録だけで希望を変えない | 明示の反応欄が文からの反応より優先 |

各記録は人物・対象（共有ID またはスロット）・基準・量・帯・出所（stated 等）・版・履歴・起源（公開の発話ID・発話文・解釈規則）を持つ。許容・重要度・譲歩は発話がなければ `unknown` のまま。

**同じ関係の再言及（IMP-03 の最小修正、暫定規則）:** 関係キー（種類・対象・基準・量。スロット名は正規化）が同じ有効な記録について、

| 分類 | 条件 | 状態の変化 | 理由 |
|---|---|---|---|
| restated | 帯まで同じ | 項目を増やさず再言及の記録だけ。本人内の重み・平均の分母は不変 | 再送・言い直しで影響が増える問題（O16）を避ける最小の規則 |
| explicit_change | 文頭の「やっぱり／やはり」（解釈器が intent=change を付ける）で、同じ関係の有効な希望が1つ | 帯を変更し、旧値・新値・出所を履歴へ | 変更の意図が発話に明示されたときだけ上書きする |
| unclear | 印がないのに帯が違う（または変更対象が複数） | 状態を変えず確認の問いを記録 | 変更か別の希望か分からない値を推測で上書き・追加しない |
| new | 同じ関係の有効な記録がない | 新しい記録 | — |

一般的な同義判定（言い換え・関係の分解の同値）、群の分解の重み、集約・重要度の意味は RES-05 の設計事項で、この版は扱わない（判断待ち）。

## 5. 共有案の生成（compromise-v2、`consensus_pub/generator_pub.py`）

目的関数・解法・重みは compromise-v1（`consensus/compromise.py`、変更なし、[v1方法§5〜6](../step2_v1/method.md)）を再利用する。各人の不満 D_i（公開由来の希望帯からのはみ出し）の平均＋滑らかな最大、不可条件・許容条件・操作目標の罰則、直前の案からの移動、敷地外・重なりの幾何罰則を、多初期値（seed 0、32 初期値、500 反復）の数値勾配 Adam で最小化する。v2 は入力を公開由来の G 入力（辞書）だけにし、結果の状態を分けた（IMP-04 の最小修正）。

| 状態 | 定義（コード） | 案 |
|---|---|---|
| proposed | 幾何違反 0・不可条件の違反 0 の案を探索で見つけた | 出す |
| confirmed_contradiction | 探索前に、同じ物体・同じ基準の距離の不可条件の区間が重ならない（`precheck` (3)） | 出さない。条件と持ち主を返し確認を依頼 |
| proven_infeasible | 公開の場面だけから不能を示せた: スロット数＞同種物体の数（(1)）、敷地の四隅への最大距離を超える距離の下限（(2)）。物体中心が敷地内という幾何モデルの下での単純な上界 | 出さない |
| search_not_found | 数値探索で条件を満たす案が見つからない。**不能の証明ではない**。最良候補と不可条件だけの再探索の結果（`hard_only_search_found`）を診断として残す | 出さない |
| geometry_violation | 生成器の出力（将来の LLM 生成器を含む）が既存の幾何検証（`spatial.reconstruct.geometry_violations`）に通らない | 出さない。accept は `nothing_to_accept` |
| invalid_output | 出力の ID が公開の可動物体と一致しない等 | 出さない |
| declined_by_generator | LLM 生成器が「両立しない」と主張（検証されていない主張として区別） | 出さない |
| technical_failure | 生成器の例外・故障の注入（session が記録し終了） | 出さない |

v1 の `hard_limits_incompatible`（不可条件だけの再探索で見つからないことを不能とする出力）は使わない。幾何検証は無効化していない。

## 6. 対話の状態と終了（consensus-session-v2、`consensus_pub/session_pub.py`）

- 終了規則は v1 と同じ: agreed は**最新の同じ案に全員が accept** のときだけ。旧案への受容は stale、ラウンド終了までの無回答はシステムが no_response として記録し、受容に数えない。round_limit、technical_failure。終了後のイベントは session_ended。
- 再送: 同じ event_id・同じ内容は duplicate_ignored（`same_event_resent`、状態不変）、同じ ID・違う内容は event_id_conflict。
- I・G の内部の役割入力と出力を `role_io` に保存する。支援側の保存記録に含め、復元後も同じ。これは実APIのpayload・応答・usageや実キャッシュの保存確認ではなく、その接続・永続保存は段階A前の残作業である。
- 各人の充足表は検証後の配置から、公開由来の記録に対して同じ定義で作り直す（生成器が LLM でも同じ）。
- 評価時の同種物体の対応（ハンガリー法）は E だけが使い、対話中の共有IDを付け替えない。

## 7. 評価者 E（`consensus_pub/evaluate_pub.py`）

ラウンド×人物ごとに、案の状態、公開反応、私的条件の充足（E のみ）、受容と私的条件の一致（受容∧充足／受容∧未充足／非受容∧充足／非受容∧未充足／案なし）、理想との差（平均・最大、代理指標）、公開希望の充足数を別列に出す。現コードで `record_fidelity` と呼ぶ列は、支援側の記録が理想配置JSON／理想図から抽出した配置で成り立つかという**理想との整合の代理指標**（交換可能物体は最多充足の対応で評価、評価専用）。公開発話を正しく記録したかとは別に検証する。受容と条件充足の不一致も、本人の受容方針を定める前に一律で忠実度違反にしない。方針・誤り・違反の分類は[比較計画§5](../step2_v1/comparison_plan_and_api_estimate.md#llm-connection-v2)で固定し、不都合な例を除外しない。

## 8. 式・設定・コード・出所の対応

| 部分 | 設定・式 | コード | 区分・出所 |
|---|---|---|---|
| 公開境界・役割の契約 | 許可欄・拒否リスト・封印クラス | `boundary.py`、`roles.py` | 自前。U10・比較計画§1 |
| 記録の再言及の区別 | §4 の表、変更の印 `^(やっぱり|やはり)` | `store_pub.py`、`roles.RuleInterpreter` | 自前・暫定（RES-05 で見直し） |
| 日本語規則 | ja-rules-v1（v1 のまま）＋変更の印 | `consensus/parse_ja.py`（変更なし）を `RuleInterpreter` が包む | 自前。未知の自然発話の性能ではない |
| 生成の目的関数・重み | compromise-v1 の PARAMS（W_op=50、移動 0.02 等） | `consensus/compromise.py`（変更なし） | v1 方法§5〜6（Bakker et al. の福祉関数を参考に自前） |
| 探索前の確認 | §5 の (1)〜(3)、許容差 1e-9 | `generator_pub.precheck` | 自前 |
| 幾何検証 | 敷地外・重なり（回転矩形） | `spatial/reconstruct.py`、`spatial/geom.py`（ステップ1、変更なし） | ステップ1（凍結 sc1 の対象） |
| 寸法・在庫 | 公開仕様 | `spatial/spec.py`、`config/catalog.json`、`scene.py`、`geometry.py` | 既存（変更なし）。各実行の env.json に sha256 |
| 評価の対応 | ハンガリー法 | `consensus/assign.py`（変更なし） | 再実装（標準アルゴリズム） |
| LLM 接続口 | 送信口の差し替え、JSON 検証＋1回の再試行、技術失敗 | `roles.LLMRoleAdapter` ほか | 自前。プロンプトは `prompts.py`（llm-role-prompts-draft-v0、未送信・未固定） |

**再利用した幾何・catalog の依存**: `spatial/`（spec・geom・reconstruct・render・extract・relations）、`scene.py`、`geometry.py`、`config/catalog.json`、`consensus/`（compromise・prefs・parse_ja・assign・model）。いずれも変更しておらず、実行ごとの `env.json` の `code_sha256` に記録した。開始時のハッシュとの一致は[結果§6](results_2026-12-06.md)。

## 9. 文献から借りたもの・検証するもの

| 借りたもの（既存の考え方） | 出所 | この版で検証すること・違い |
|---|---|---|
| 言語→関係制約→幾何的な配置、敷地外・衝突を硬い制約にする | Holodeck（CVPR 2024）、LayoutVLM（[step1 手法選定](../step1_v1/method_selection.md)） | 単一の指示からの生成ではなく、複数人の公開発話を人物別に保持し続ける経路 |
| 案→各人の反応→再提案のラウンド、各人の予測を別に持つ | Habermas Machine の公式コード、Bakker et al. 2022（[v1方法§11](../step2_v1/method.md)） | 文章ではなく連続の配置。各人の不満を関係のはみ出しから直接計算 |
| 記録に出所・版・履歴、他人の発言を反証にしない | SPHERE、Before You Say It（[文献索引](../../related_work/README.md)） | 複数人の共有配置。今回の操作目標と持続的な希望の区別 |
| 模擬利用者の発話と内部状態の忠実度を分ける | HumanLM、Lost in Simulation（文献索引 P19・P10） | 受容と私的条件の一致を E が別列で数える（この版は台本のみ） |

**検証する差（仮説、未検証）**: 同じ公開情報だけから、人物・対象・基準・出所・版つきの記録を保ち、操作目標・受容と分けて共有案生成器へ渡す方式は、全履歴を毎回読む LLM と比べて、希望の取り違え・消失、同じ訂正の繰り返し、私的条件と食い違う受容を減らし、最新の同じ案への全員受容へ至るのを支援するか。構造化・記憶・仲介そのものは新規と主張しない。比較の設計と、保持単独の効果を主張する場合に必要な条件は[比較計画](../step2_v1/comparison_plan_and_api_estimate.md#main-comparison-v2)。

## 10. この版の範囲外・未確認

実 LLM の解釈・生成・利用者役（API 未承認、送信口は NoNetworkTransport／偽の送信口だけ）、実送信の payload、利用者役の自然さ・忠実度の妥当性、Unity・UI 経由の入力、支援側以外のプロセス・OS レベルの漏洩、3人以上・可動4台以上の開発例、一般的な同義判定・群の重み（RES-05）。

<a id="v2-1"></a>
## 11. v2.1 の変更（2026-12-07、段階A前の修正）

結果・分母は[v2_1/results_2026-12-07.md](v2_1/results_2026-12-07.md)。以下の型・規則・値も**暫定のシステム設定**で、比較で選ばれた方式・教授との確定事項ではない。版: pub-boundary-v1.1、person-pref-v2.1、compromise-v2.1（目的関数は v1 のまま）、consensus-session-v2.1、roles-contract-v1.1、llm-role-prompts-draft-v1、pub-op-schema-v1、cmp-input-v1-draft、notice-rule-v1-draft、llm-io-v1、p-accept-policy-v1-draft（`consensus_pub/__init__.py`）。

### 11.1 I の操作スキーマと出力契約（IMP-02、`schema.py`・`roles.py`）

| 関係の型 | 必須の参照（種類） | その他 |
|---|---|---|
| distance・direction・faces | subject（可動物）・reference（任意の公開物・点） | |
| direction_local | subject・reference（向きを持つ物体・スロット。点は不可） | |
| orientation | subject（可動物） | |
| facing_pair・same_orientation | members ちょうど2（可動物） | |
| aligned | members 2以上 | axis は line_x／line_z／なし |
| mirror_group | members 2以上 | axis {kind: line_x／line_z} |
| between | subject・ends ちょうど2 | |
| coord | subject | axis は x／z |

- 点対称（point_symmetric）は中心が公開欄に無く計測できないため、公開経路では `not_in_public_path`。型が使わない参照、同じ対象の重複は拒否。
- 帯: 角度の量は center・halfwidth（0〜180）・period=360、線形の量は lo／hi（少なくとも一方、lo≤hi）、距離・広がり等は非負、全値が有限で \|値\|≤1000、1操作の成分は8まで。
- 記録 ID は種類の文字（w／h／a）と所有者の接頭辞が話者と一致すること。さらに I 入力の `speaker_records`（話者本人の有効な記録）に照らして、対象の存在、変更の成分番号の範囲、量がその成分の型に属することを確かめる。
- I の LLM 出力は `{status, ops, clarification, unsupported}`（i-llm-out-v1）。status と欄の整合（ok は ops あり、clarification は問いあり、unsupported は未対応の意味あり、partial は両方、no_op は空）。未知の最上位キーは落として記録、`record_*` は ops に入れられない。プロンプトは操作の実際の構造（`schema_text()`）と5つの例を示す（JSON で示した4例が検証器を通ることをテストで確認。5例目の明示の変更は文章で説明）。
- **結果の区別**: ok／partial（理解できた部分だけ適用し、残りの意味を記録）／clarification／unsupported／no_match／ops_invalid（1つでも形式不正なら何も適用しない）／state_apply_failed（適用の途中で失敗したら全部巻き戻す）／technical_failure（transport／format_invalid／exception）。通信・不正 JSON・スキーマ違反は1呼び出し最大2試行を共有する。意味の結果は正しい出力なので再試行しない。

### 11.2 記録・対話（IMP-03・04、`store_pub.py`・`session_pub.py`）

- **関係と帯の結び付き**: 各成分を（スロット名を伏せた関係キー＋帯）の組として並べ替えてから比べる。成分の並べ替えだけなら restated、帯の入れ替え（例: T1 に [2,3]・T2 に [4,5] → T1 に [4,5]・T2 に [2,3]）は別の内容。明示の変更は成分を関係で対応付け、同じ関係が複数あれば確認（`change_component_ambiguous`）。
- **取引**: 1発話の操作は作業用のコピー（`restore(scene, snapshot)`）へ適用し、全部成功したときだけ差し替える。明示の反応欄は別の取引。想定外の例外も `internal_error` の拒否として閉じ込める。
- **公開された会話と受付の監査**: `public_history` は公開された発話と案の発行だけ（再送・同じ ID の内容違い・終了後・境界外は入れない。解釈できない発話は残す。人の言い直しは新しい発話）。`receipt_audit` は全受付と理由コード（支援側の記録。FH・P の入力に使わない）。

### 11.3 比較入力の草案（RES-07、cmp-input-v1-draft・notice-rule-v1-draft、未採用）

- FH の入力: 公開の場面・`public_history`・過去の案の**提示した形**（`{proposal_id, has_layout, layout, notice?}`）。状態由来の未充足 ID・充足表は渡さない。
- P の公開の状況（両条件で同じ項目）: 入力の規約、通知の規則、公開の場面、現在の案（提示した形）、ラウンド、公開履歴、固定物。未充足一覧・`ask` は見せない。
- 通知: 配置の無い案にだけ1件・200字まで（切り詰めは記録）。RG は状態ごとの固定文または生成器の問い（「（A・Bさんへ）…」）、FH は生成器が述べた理由。配置つきの案には自由文を付けない（FH が配置と一緒に返した理由は支援側の記録にだけ残す）。
- 監査用の充足表は支援側の記録・E だけに残し、選択・P 入力へ戻さない。

### 11.4 利用者役と評価（RES-04・06）

- LLM 利用者役 `LLMPersona`: 結果は acts／no_utterance（意図した無発話）／technical_failure（通信・形式の失敗）を区別。act 上限3（超過分は公開せず `over_cap`・落ちた反応を監査へ）。
- 受容方針の草案（p-accept-policy-v1-draft）: 私的条件は受容の**必要条件**（未充足の案を受容しない）、充足しても受容は**任意**。E は受容と私的条件の4分類を別列で残し、方針が禁じる組合せ（受容∧未充足）だけを違反に数える。必要十分・充足時の受容必須の4組合せの違反数も併記する。
- P の私的根拠: `ideal_json`（理想配置 JSON＋私的条件の説明。段階Aの接続診断に限定）、`image_extracted`（P／E 側で理想図から抽出した配置と関係の要約＋説明。主比較の推奨案・未採用）、画像そのもの（未実装。採用されたら画像入力の費用を別に見積もる）。

### 11.5 実 LLM 接続（IMP-05・RES-08、`llm_io.py`・`analysis/spatial_step2_pub21.py`）

- 送信形: Chat Completions の本文（system＝役割のプロンプト、user＝役割入力の決定的な変換、`max_completion_tokens`、`response_format` json_object、`reasoning_effort`）。入力トークンの推定は UTF-8 バイト/2.5＋16/メッセージ。
- 送信口: `NoNetworkTransport`（常に失敗）、偽の送信口（故障の注入つき）、`ApprovalGatedChatTransport`（承認記録の全項目・`PLAZA_STEP2_REAL_API`＝run_id・設計ハッシュの一致がそろわないと作れない。既定の http 送信は `PLAZA_API_DISABLED=1` で拒否。キーは送信のたびに環境から読み、記録しない。5xx・接続断は課金不明）。
- 記録: 試行ごとに1行。P・E は利用者役側、I・G は支援側のファイル。認証ヘッダー・キー形の値を含む記録は書き込みを拒否。実 API の分岐では共有の費用台帳にも試行ごとに1行（LLMClient と同じ列。課金不明・usage 無しは最悪値を留保）。
- 上限（`BudgetGuard`）: 送信前に最悪値（推定入力×入力単価＋出力上限×出力単価）を予約。金額・試行・出力トークン・台帳の絶対上限（承認時の台帳＋承認額）のどれかを超える予約は送らず停止し、残りを not_run として記録する。usage で精算、課金不明・usage 無しは予約額を留保。状態はファイルに保存し、上限・台帳起点が違う再開は拒否。
- 偽通信と実送信用の入口は同じ `stage_a_core` を呼ぶ。v2.1はA1→A2の順で処理し、上限停止、完了セルを飛ばす再開、保存した送信本文の監査を行う。現在の対話再実行は各セルの終了値 `technical_failure` を条件にする。通信原因に限る計画との差と、再開時に欠ける記録は[結果§13](v2_1/results_2026-12-07.md#review-v21)を参照。監査では支援入力の私的欄名・状態由来キー・P私的メモの文字列と、Pの公開入力中の他者の条件説明を照合する。実送信の入口では承認に紐づく計画・対象・プロンプト・モデル・コード等の設計ハッシュを照合する。

<a id="v2-2"></a>
## 12. v2.2 の変更（2026-12-07、段階A前の局所修正）

[v2.1結果§13](v2_1/results_2026-12-07.md#review-v21)で見つかった不一致を直した。計画と実装の対象は、対話を再実行する原因、全体の回数、再開時の回収、予約額である。あわせて、反応の出所と時点別の判定可能性を評価側に加えた。

- 結果: [v2_2/results_2026-12-07.md](v2_2/results_2026-12-07.md)
- 計画（実行前に保存）: [checks_plan_v2_2.json](v2_2/protocol/checks_plan_v2_2.json)、[追補1](v2_2/protocol/checks_plan_v2_2_addendum_1.json)

§11 は v2.1 の記述として残す。ここに書く規則と値は段階A（接続診断）のための暫定設定で、主比較で採用したものではない。終了の挙動（③）は研究上の決定として変えていない。

### 12.1 版

| 項目 | 版 |
|---|---|
| セッション | `consensus-session-v2.2` |
| 送信口・上限 | `llm-io-v1.1` |
| 失敗の分類 | `failure-class-v1` |
| 予約 | `bytes-upper-bound-v1` |
| 再実行 | `dialogue-rerun-v2` |
| 再開 | `stage-resume-v1` |
| 反応の出所 | `reaction-provenance-v1` |
| 時点 | `cond-timeline-v1` |
| 段階Aの仮設定 | `stage-a-provisional-v1` |
| 設計の写し | `stage-a-design-manifest-v2` |

次の版は変えていない:

- I のスキーマ: `pub-op-schema-v1`
- 境界: `pub-boundary-v1.1`
- 記録: `person-pref-v2.1`
- 生成器: `compromise-v2.1`
- プロンプト: `llm-role-prompts-draft-v1`

### 12.2 処理の流れ（段階A）

1. 開始時に設計の写しを、現在のファイルから作り直す。承認記録のハッシュと一致しなければ、送信口を作らない。
2. A1（I 単独、36件）を項目ごとに処理する。どの項目も、journal の開始→送信（予約→精算）→行の保存→完了の順に進む。
3. A2 の 4 対話を予定順（d3 FH→d3 RG→d4 FH→d4 RG）で処理する。各対話では、次の順にファイルを書く。対話要約を最後に書くことが、完了の印になる。
   1. 支援側の記録
   2. 評価
   3. 生の記録
   4. 反応の出所
   5. 対話要約
4. 対話が終わるたびに、終了原因（§12.3）から再実行の判断を記録する。対象なら枠を使い、その場で再実行する（`<対話>_rerun1`）。
5. 全体の結果を書く前に、送信本文の監査、識別値の監査、整合を行う。整合では、試行数・USD・留保・開いた予約・重複を照合する。
6. 予算で停止したら、未送信の残りを not_run に記録する。

### 12.3 失敗の分類と対話の再実行

- **1 呼び出し内**: 最大 2 試行。通信・不正 JSON・schema 違反で、この 2 試行を共有する。意味の結果（未対応・確認）は再試行しない（§11.1 と同じ）。
- **試行ごとの種類**:

  | 種類 | 内容 | 課金 |
  |---|---|---|
  | 一時的な通信 | timeout・connection・http_5xx・http_429・http_408 | 5xx・408・timeout・connection は課金不明 |
  | 認証・設定 | 408・429 以外の 4xx、キー無し、設定無し、環境無し | — |
  | 形式不正 | JSON、schema | — |
  | 予期しない例外 | — | 課金不明として留保し、記録してから再送出 |

- **最終分類**: 優先順は 認証・設定 ＞ その他の通信 ＞ 通信と形式の混在（`mixed_transport_format`）＞ 一時的な通信／形式不正。
  - 失敗した役割は `failure`（役割・最終分類・規則・試行・呼び出し番号）を返す。
  - 生成器では、これが `RoleCallFailed` → `_propose` の終了詳細（工程 propose・案 ID・生成器）→ 対話要約の `end_cause` へと保たれる。
- **再実行の対象**: 生成器の最終分類が `transport_transient` で、対話が `technical_failure` に終わったときだけ。
- **再実行の回数**: 段階A全体で最大 1 対話。予定順で最初の対象が枠を使い、後の対象は `eligible_but_slot_used` とする。
- **再実行の対象外**:
  - 混在、形式不正、認証・設定、その他の通信、例外、注入した失敗
  - 予算停止（対話の終了ではない）
  - round_limit・agreed（通常の終了）
  - P・I の失敗。このとき対話は続き、`role_failures` に役割別に残る。
- **費用**: 再実行の試行と費用は同じ上限で数える。元の対話の記録は残す。

### 12.4 再開

- **journal**: 追記専用で、書くたびに fsync する `stage_journal.jsonl`。単位は `A1:<項目>`、`A2:<対話>`、`A2:<対話>_rerun1`、`RERUN_SLOT`、`RUN`、`BUDGET`。
- **完了した単位**: 保存したファイル（A1 の行、対話要約、再実行の要約）から回収し、送り直さない。要約があるのに journal が「開始」だけなら、`completed_recovered_from_files`。
- **開始したが完了していない単位**: 中断として扱う。部分記録はその場に残し、自動では再開しない。残りは not_run（`dialogue_remainder_after_interruption`・`a1_item_interrupted`）。
- **送信中だった予約**: 送信の有無が分からないので、予約額で留保する（`hold_open_on_resume`、`uncertain_send_held`）。実分岐では共有台帳にも `uncertain_interrupted` の行を足す。自動では送り直さない。
- **中断の時点**:

  | 時点 | 再開時の扱い |
  |---|---|
  | 元の対話の後・判断の前 | 保存した要約から判断する |
  | 判断の後・再実行の前（枠は消費済み） | 再実行を 1 回始める |
  | 再実行の後 | 回収だけで、何も送らない |

- **再開時の条件**: 上限と台帳の起点を同じにする。違えば `CapsChanged`。結果は `stage_results_resume{n}.json` として別に保存する。

### 12.5 予約と停止（bytes-upper-bound-v1）

- **予約額**: 入力 × 入力単価 ＋ 出力上限 × 出力単価。
  - 入力の予約 ＝ 送信するメッセージ JSON の UTF-8 バイト数 ＋ 16/メッセージ ＋ 64/要求
  - 出力の予約 ＝ `max_completion_tokens`（1,000）
- **送信前の停止**: 次のどれかを超えるなら送らずに停止し、残りを not_run とする。
  - 確定額 ＋ 留保 ＋ この送信の予約 ＞ 承認額
  - 試行 ＞ 試行上限
  - 出力の実績 ＋ 予約 ＞ 出力上限
  - 台帳 ＋ 予約 ＞ 承認時の台帳 ＋ 承認額
- **精算時の停止**: 実 usage が予約を上回れば `bound_exceeded` で停止する（`stop_on_bound_exceeded`）。
- **予約額のまま留保するもの**: usage 無し、課金不明、中断した送信。
- **上限として成り立つ前提**: [比較計画§7.2](../step2_v1/comparison_plan_and_api_estimate.md#api-estimate-v22)。主な前提は次の 2 つ。
  - バイト単位の BPE で、1 トークンが 1 バイト以上を覆う。
  - 隠れトークンが許容量に収まる。

### 12.6 反応の出所と評価（評価側だけ。支援側・P へは戻さない）

- **3 つの反応を、人物・手番・発話 ID・案 ID で結び付ける**:
  - ① 境界を通った P の明示反応（`choice`・`reaction_to`・古いかどうか）
  - ② I の解釈した反応（FH では「該当なし」）
  - ③ 終了判定に使った反応。出所は `system_no_response`・`explicit`・`i_interpreted` のいずれか
- **① が無い理由**:

  | 理由 | 意味 |
  |---|---|
  | `no_turn` | 手番が無い |
  | `p_technical_failure` | P の技術失敗 |
  | `no_utterance` | 発話が無い |
  | `dropped_invalid` | 不正な値として落ちた |
  | `dropped_over_cap` | act 上限で落ちた |
  | `stale_only` | 古い案への反応だけ |
  | `no_reaction_field` | 反応欄が無い |

- **集計**:
  - 私的条件の状態（充足・未充足・配置無し・判定不能）× ①（accept・request_change・hold・無し）。分母は人物×案。
  - 充足率 ＝ 充足 ÷ 判定可能かつ配置あり
  - 受容方針の違反 ＝ 受容∧未充足 ÷ 判定可能かつ配置あり
  - 判定不能は、充足率と違反の両方の分母から除く。分母 0 は「未評価」。配置無しは別に示す。
  - 全員受容は、同じ案 ID への明示の受容として ①・③ の両方で出す。
  - 「違反 0」と「本人の希望・譲歩を忠実に代弁したか」は、別の評価項目として扱う。
- **時点（cond-timeline-v1、d4 の B）**:
  - 「撤回後」になるのは、案の発行より前に、初期の不可条件（発話、または `add_hard_limit`）と撤回（発話、または `withdraw_hard_limit`）の両方が公開された場合だけ。
  - それ以外は「撤回前」で、判定不能とする。
  - 判定関数が常に真であることを、撤回前の充足とは数えない。
  - 各観測は、生の判定値・明示反応（空欄を含む）・終了判定・対話の終了と一緒に残す。
- **O22**: I が確認・失敗・状態適用の失敗を返した発話ごとに、次の欄を持つ。
  - P に見えたか（段階Aでは見えない）
  - 次の手番、機会
  - 後の発話
  - 自主的な再要求、記録の回復。この 2 つは、記録を作る・取り消す正解がある操作だけで判定する。
  - 撤回の発話の有無と記録の有無

  次の区別も残す。

  | 状態 | 意味 |
  |---|---|
  | `no_next_turn` | 次の手番が無い |
  | not_applicable | FH には I が無い |
  | 撤回は未発生 | 撤回の発話が起きていない |
  | 未評価 | 機会が 0 件 |

### 12.7 段階Aの仮設定（`stage-a-provisional-v1`、接続診断用・未採用・A 中に変えない）

- P の私的根拠: `ideal_json`
- 受容: 私的条件は受容の必要条件。充足していても受容は任意。
- 通知: 配置の無い案だけに出す（200 字以内）。配置つきの案には、両条件とも理由文を付けない。
- I の確認・失敗: 両条件とも P に見せない。
- A2 の初回発話: 条件ごとに生成する。4 対話で FH と RG の優劣は判断しない。
- 識別値: d3_partial の A の私的入力に `private_marker` を入れる（希望・条件ではない）。

### 12.8 コード対応

| 規則 | コード |
|---|---|
| 分類・予約の上界・送信口の対応・上界超過・再開時の留保 | `consensus_pub/llm_io.py`（`classify_failure`・`input_token_upper_bound`・`ApprovalGatedChatTransport.send`・`BudgetGuard.settle`／`hold_open_on_resume`） |
| 役割の失敗の構造・例外の留保・生成器の例外 | `consensus_pub/roles.py`（`LLMRoleAdapter`・`RoleCallFailed`・`LLMPersona.respond`） |
| 終了原因の保持 | `consensus_pub/session_pub.py`（`_propose`・I の技術失敗の記録） |
| 段階Aの本体・再実行・再開・出所・時点・O22・識別値・監査・見積り・manifest・実分岐 | `analysis/spatial_step2_pub22.py`（`stage_a_core22`・`rerun_eligible`・`Journal`・`reaction_provenance`・`timeline_for`・`o22_timeline`・`canary_audit`・`consistency`・`cmd_estimate`・`design_manifest`・`run_stage_a_real`） |
| テスト | `tests/test_spatial_step2_pub22.py`（18 件） |

v2.1 のランナーは変更していない（`analysis/spatial_step2_pub21.py`）。v2.1 の設計 manifest v1 と一致しなくなったため、その実分岐は送信前に拒否する。

<a id="v2-3"></a>
## 13. v2.3 の変更（2026-12-07、段階A前の局所修正2件）

v2.2の再照合（[v2.2結果§14](v2_2/results_2026-12-07.md#review-v22)）で残った2点を直した。あわせて、段階Aの観察方法を評価側に加えた。

- 結果: [v2_3/results_2026-12-07.md](v2_3/results_2026-12-07.md)
- 計画（実行前に保存）: [checks_plan_v2_3.json](v2_3/protocol/checks_plan_v2_3.json)

§12 は v2.2 の記述として残す。終了の規則（③の作り方）は変えていない。ここに書く規則は、段階A（接続診断）のためのもので、主比較で採用したものではない。

### 13.1 版

| 項目 | 版 |
|---|---|
| セッション | `consensus-session-v2.3`（ラウンドの記録に `reaction_sources`・`reaction_window` を追加） |
| 送信口・上限 | `llm-io-v1.2`（精算の記録 `settled`、再開時の照合 `reconcile_open_on_resume`、留保の台帳反映の印） |
| 再実行 | `dialogue-rerun-v3` |
| 再開 | `stage-resume-v2` |
| 試行ID | `attempt-id-v1` |
| 台帳の行 | `ledger-row-v2` |
| 反応の出所 | `reaction-provenance-v2`（act の対応 `act-map-v1`） |
| 評価側の読み取り | `eval-reading-v1` |
| 時点 | `cond-timeline-v2` |
| O22 | `o22-v2` |
| 設計の写し | `stage-a-design-manifest-v3` |

次の版は変えていない: I のスキーマ、境界、記録、生成器、プロンプト、予約（`bytes-upper-bound-v1`）、段階Aの仮設定（`stage-a-provisional-v1`）、失敗の分類（`failure-class-v1`）。送信本文は、v2.2 と同じである（支援側4対話の本文ハッシュが一致）。

### 13.2 終了判定の出所と act の対応（評価側だけ）

- **③終了判定**: 各ラウンドが閉じた時点の記録 `rounds[k].reaction_sources[人物]` から読む。記録の中身は次のとおり。
  - 終了値と案ID
  - 出所: `system`（無反応）・`explicit`（反応欄）・`i_interpreted`（Iの解釈）
  - 根拠イベントID・発話ID・`store.reactions` の添字
- **旧記録の復元**: `reaction_sources` の無い旧記録は、第k案の propose と第k回の close_round の間のイベントに属する反応から復元する（`reconstructed_event_window`）。システムの記録は案IDで当てる。復元値が保存した値と違う場合や、イベントの位置が分からない場合は「判定不能」とする。
- **遅れた反応**: 案のラウンドが閉じた後に、その案へ記録された反応は `late_reactions` に残す。どのラウンドの終了判定にも数えない。
- **3つの表**: ①明示反応（act ごと）、②Iの解釈、③終了判定を別の表にする。どの行からも原ログの位置（イベントID・seq・添字）へたどれる。
- **act の対応**（`act-map-v1`、実行時に記録）:
  - 第k actには、走行器が ID `<人物>-<手番>-<k+1>` を割り当てる。
  - 境界の状態: `public_event`・`over_cap`・`act_not_object`・`no_public_content`
  - 落ちた反応、セッションの seq・公開の有無・結果コード（明示反応の取引の commit／rollback を含む）も記録する。
  - 旧記録は同じ ID 規則で復元する。規則に合わない手番は「判定不能」とする。

### 13.3 再実行の枠・再開・費用の照合

- **枠**: 再実行の判断の記録（decision＝`rerun`）そのものを枠の消費とする。`RERUN_SLOT` は判断の直後に書く派生記録で、再開時に欠けていれば書き直す（`repaired`）。判断には使わない。
- **試行ID**: 予約ID と同じ値を、次の3か所に書く。同じ本文の別の正規試行（1呼び出し内の再試行・対話の再実行）は、別の ID になる。
  - `budget_state.json` の `settled[試行ID]`
  - 送信記録 `calls.jsonl` の `attempt_id`
  - 共有台帳の行（`LedgerTransport23.set_attempt`）
- **台帳の行**: 送信した試行ごとに1行を書く。手元の精算より前に書く。実績が無い試行は、その試行の予約額と出力上限で記録し、手元の留保と一致させる。対象は次の3つ。
  - usage 無し
  - 送信した通信失敗（4xx を含む）
  - 送信口の一般例外
- **再開時の照合**: 開いた予約ごとに、台帳を試行IDで引く。

  | 台帳の記録 | 扱い |
  |---|---|
  | 実績あり | その実績で精算する（`recovered_actual`）。送り直さず、留保もしない |
  | 実績の無い行 | 予約額で留保する（`recovered_held`） |
  | 行なし | 送信・課金の有無が不明なので、予約額で一度だけ留保する（`uncertain_held`、`ledger_reflected=false`） |

- **台帳への反映**: 冪等にする。同じ run_id と試行IDの行が無ければ追加し、そのあと印を付ける。印の前に中断した場合は、次の再開で行を見つけ、印だけを付ける。
- **中断の検査点**: `between_decision_and_slot:<対話>`、`after_ledger_row`（送信の内側）、`after_local_hold`、`after_ledger_reflection_before_mark`。v2.2 の `after_main`・`before_rerun`・`after_rerun` も残す。
- **試行単位の照合**（`attempt_reconciliation`）: 試行ごとに、精算の種類・送信記録の有無・台帳行の数・USD・出力トークンを照合する。あわせて、合計・残りの上限・not_run を出す。送信記録が無くてよいのは、台帳から回収した試行と送信途中の試行だけである。

### 13.4 評価側の読み取り（`eval-reading-v1`）と時点・O22

- **読み取り**: 支援側の記録に保存された公開発話を、評価側の影のセッションで同じ順に読み直す。読み取り器は規則の読み取り器 `RuleInterpreter` で、生成器は使わない。保存した案は propose の位置で登録する。支援側の I の出力は使わない。FH と RG で同じ規則になる。
- **時点**（`cond-timeline-v2`、d4 の B）:
  - 「撤回後」になるのは、案の propose より前に、読み取りで B の `add_hard_limit`（距離・bench#1・T1）とその条件の `withdraw_hard_limit` の両方がある場合だけ。
  - それ以外は判定不能。理由は「述べていない」「撤回が案の後」「根拠不足（案の前に読めない発話がある）」に分ける。
  - 文言一致（v1）と RG の I の操作は照合値として残す。human_check は「未照合」。
- **再要求**: 同じ話者が、同じ操作・同じ対象を後で再び述べたこと。両方式で出す。
- **O22**（`o22-v2`、RG だけ）: I が確認・失敗・状態適用の失敗を返した発話を、評価側で読み取る。
  - 分類:

    | 読み取りの結果 | 分類 |
    |---|---|
    | 記録すべき操作（`add_wish`・`add_hard_limit`・`add_accept_cond`・`withdraw_hard_limit`）と対象がある | 評価可能 |
    | 読めたが記録すべき内容が無い | 該当なし |
    | 確認・未対応・照合なし | 根拠不足 |

  - 機会: 同じ人物の後の手番がある。次の手番が無いものは別に数える。
  - 回復: 同じ希望の記録が回復したか。RG の最終の記録に、同じ持ち主・同じ対象の有効な記録があるか（撤回は、有効な不可条件が無いか）で判定する。
  - 回復率 ＝ 回復 ÷ 評価可能な機会。0件なら「未評価」。機会0・次の手番なし・根拠不足は分けて示す。FH は該当しない。
- **集計**（§12.6 と同じ）: 判定不能は、充足率と方針の違反の両方の分母から除く。配置無しは別に示す。分母0は「未評価」。生の評価値・①・③・対話の終了を各観測に残す。

### 13.5 コード対応

| 規則 | コード |
|---|---|
| 終了時の出所の記録 | `consensus_pub/session_pub.py`（`_close_round`） |
| 試行ID・送信口への通知 | `consensus_pub/roles.py`（`LLMRoleAdapter.call`） |
| 精算の記録・再開時の照合・反映の印 | `consensus_pub/llm_io.py`（`BudgetGuard.settle`・`reconcile_open_on_resume`・`unreflected_uncertain`・`mark_uncertain_reflected`） |
| 段階Aの本体・act の対応・出所・読み取り・時点・O22・台帳の行・照合・見積り・manifest・実分岐 | `analysis/spatial_step2_pub23.py`（`stage_a_core23`・`run_dialogue23`・`act_map_for_turn`・`end_judgements`・`reaction_provenance23`・`evaluator_reading`・`timeline_v2`・`o22_v2`・`LedgerTransport23`・`reflect_uncertain`・`attempt_reconciliation`・`cmd_estimate`・`design_manifest`・`run_stage_a_real23`） |
| テスト | `tests/test_spatial_step2_pub23.py`（12件） |

v2.2・v2.1 のランナーは変更していない。どちらの設計の写しとも現在のファイルが一致しないので、その実分岐は送信前に拒否する。

<a id="v2-3-stage-a-report"></a>
### 13.6 段階A（実API）の後の読み取り集計（2026-12-07、`stagea-real-report-v1`）

段階Aの実行（[v2.3結果§14](v2_3/results_2026-12-07.md#stage-a-real)）の後で、保存記録を読み取りだけで集計した。送信しない。台帳・保存済みの run・承認記録は変更しない。コードは `analysis/spatial_step2_pub23_stagea_report.py` で、設計の写し v3 のソース一覧に含まれないので、設計ハッシュは変わらない。

| 集計 | 規則 | 出力 |
|---|---|---|
| A1 の区分 | 予定の分母36。I の結果（ok／確認／対応外／技術失敗）と、検証後の操作が台本の期待値と一致するかを掛け合わせる。不一致の項目は、保存した応答から操作を復元して期待値と並べる | `evaluator_only/a1_rows_with_gold.json` |
| 対話の連鎖 | 支援側の記録のイベント順に、公開発話・明示反応・（RG）I の結果と人物別記録の変更前後・（FH）その発話を含む FH の入力・案（配置・状態・生成）・評価側の判定・終了判定の出所を並べる | `evaluator_only/chains/<対話>.json` |
| 値つきの読み取り | `eval-reading-v1` と同じ影のセッションで読み直し、操作の対象に加えて値（帯。出所の名前を除く）を残す | 同上の `reading_with_values` |
| 撤回・再要求 | 同じ話者・同じ対象（関係の種類・主体・参照・群）で、同じ操作・同じ値なら「同じ希望の再要求」、値が違えば「条件の変更」、操作が違えば「種類の変更」。後の発言を、同じ話者・同じ対象の直前の発言と比べる | 同上の `withdrawals_and_rerequests` |
| RG の記録の変更前後 | 人物別記録の `log` を順に再生し、作成・撤回・変更ごとに変更前と変更後の成分・値・状態を出す | 同上の `record_changes_rg` |
| O22 の追跡 | `o22-v2` の各項目に、元の発話の値つきの読み取り、同じ話者の後の発話、同じ対象の後の発言、記録の変化を添える | 同上の `o22_enriched` |
| 識別値と本文の欠測 | 既存の役割別監査に、試行単位の照合から本文の無い試行（台帳からの回収・送信途中）を役割ごとに足す | `aggregate/report.json` の `canary` |
| 費用 | 既存の `attempt_reconciliation` を、保存した予算状態・送信記録・実台帳の当該runの行に読み取りで適用する | `aggregate/attempt_reconciliation.json` |
| usage・段階Bの費用案 | 台帳の当該runの行から役割別の入力・出力・推論・キャッシュ・上界との比を出す。Bの費用案は、Aの実測の平均（典型）と、最大入力×余裕・全呼び出し2試行・出力上限（計画値）に分ける | `aggregate/report.json` |

- **自動値と原ログの照合を分ける**: 規則の読み取り器は、開発例の言い回しに合わせた規則で、実LLMの長い発話の多くを読めない。そのため、作業者（Claude）が原ログを読んだ照合を `evaluator_only/worker_collation.md` に別に置く。自動値は書き換えない。人による確認ではないので、human_check は「未照合」のままとする。
- **私的情報**: 私的な理想・条件との照合は `evaluator_only/` に置く。`aggregate/` には件数・分母・出典だけを置く。
