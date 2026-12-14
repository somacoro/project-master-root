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

<a id="v2-4-dev"></a>
## 14. v2.4-dev（2026-12-07夜、段階Bの無料の準備。開発版・未採用）

段階Aの凍結版（`consensus_pub/`、v2.3 のランナー、設計の写し v3 `41ef2653…aeaa3`）は変更しない。開発版は別パッケージ `plaza_backend/consensus_b/` に置く。設計の写し v3 は `consensus_pub/*.py` を数えるので、そこへ足すとハッシュが変わるためである。スクリプトは `analysis/spatial_step2_pub24.py`（plan・ifix・brules・estimate-b・all）、テストは `tests/test_spatial_step2_pub24.py` である。送信口は作らない。結果は [v2.4結果](v2_4/results_2026-12-07.md)。

### 14.1 I の指示文の開発版（`llm-role-prompts-i-dev-v2.4a`、`consensus_b/prompts_i.py`）

凍結版 `I_INTERPRETER_V1` の本文から、決まった箇所の置き換えと追記だけで作る。置き換え元がちょうど1回見つからなければ例外にする（凍結版が変わったら気づく）。

| 箇所 | 凍結版 | 開発版 | 対象の誤り |
|---|---|---|---|
| 否定の規則 | 否定の言い方を補集合の範囲へ読み替えない。明示の「絶対に〜は嫌」だけを add_hard_limit にする | (1)「絶対」の無い否定は、希望にも不可条件にも読み替えない。(2)「絶対に〜は嫌」「絶対に〜しないで」だけを add_hard_limit にする。その帯には守らなければならない範囲（嫌と言われた範囲の外側）を書く。境界の値は帯の端に書く。帯は端を含み、「未満」と「以下」の違いは表せない | 上下限の向き |
| 帯の意味（追記） | なし | 帯は、その記録が満たされる値の範囲である。希望＝望む範囲、許容＝受け入れられる範囲、不可＝守らなければならない範囲 | 上下限の向き |
| 軸の定義（追記） | `axis="line_x"\|"line_z"\|null` のみ | aligned の `line_x`＝x がほぼ一定＝南北に伸びる列（縦）、`line_z`＝z がほぼ一定＝東西に伸びる列（横）、null＝どちらでもよい一列。列の方向と物体の向き（yaw）は別で、向きは orientation・same_orientation で表す。mirror_group の `line_x`＝南北の線（x=value）について東西対称、`line_z`＝その逆 | 整列軸 |
| 例（追記） | 例1〜5 | 例6（「6mを超えるのは絶対に嫌」→ hi 6）、例7（「1.5mより近づけるのは絶対にやめて」→ lo 1.5）、例8（「南北にまっすぐ並べたい」→ line_x） | 両方 |

- 例6〜8は、段階A A1 の発話とも、確認用の対照表現（v2.4結果§4.4）とも別の言い回しにする（テストで照合する）。
- コードの意味は次のとおりで、指示文はこれに合わせた。
  - `relations2.measure(aligned, axis=line_x)` は x のばらつきを測る。
  - `compromise.Problem`・`evaluate` は、不可条件の帯を満たすべき範囲として扱う。
- スキーマ、検証、幾何、記録、生成器は変えない。
- この版は送信していない。段階Bで使うかは未決である（[決定記録](../decisions_and_open_questions.md#v24-dev-20261207)）。

### 14.2 段階Bの規則の候補（`stage-b-rules-candidate-v0`、`consensus_b/stageb_rules.py`、未採用）

| 部分 | 定義 | 入力 |
|---|---|---|
| 終了 `termination_check` | ラウンドごとに、人物の状態を最後の明示反応で決める。状態は次の9つ: 最新案の受容、変更要求、保留、旧案への受容、旧案への反応、不明な案への反応、明示欄の無い発話、発話なし、最新案が無効。印は2つ: 受容後の変更要求、閉じた後の遅れた受容（数えない）。最新案が有効で全員が最新案を受容したら合意 | 公開イベントだけ。`EVALUATOR_ONLY_KEYS`（私的な鍵、E の判定、見本配置、条件の版など）を含むと `ValueError` |
| 版 `version_at`・`alignment_rows` | 人物ごとの条件の版を発効ラウンド（`from_round`）で引く。P に渡した版と E が使う版を、人物・ラウンドで照合する | 評価側の条件表 |
| 採点 `e_score` | 当該時点の版の全条件を、提示案の元の座標で判定する。結果は充足／違反／判定不能（判定規則が未固定）／配置なし。帯は閉区間で、はみ出しは max(lo−v, 0)＋max(v−hi, 0) | 元の幾何（画像抽出値は使わない） |
| 柔軟な希望 `soft_wish_report` | 希望ごとの充足と残差。残差は単位（m・°）ごとに最大を出す | 評価側の希望 |
| 両立可能性 `compatibility` | 上限までのいずれかのラウンドで、その時点の全員の版を満たす見本配置があれば両立可能。見本が無く非両立の証明があれば非両立、どちらも無ければ不明 | 評価側の見本配置・証明。支援側・P へ渡さない |
| 結果の区分 `dialogue_outcome` | 6区分: 明示受容・全員充足（分子）、明示受容・条件違反、明示受容・判定不能、未合意、技術失敗、未実行。各人の版・充足・柔軟な希望・残差・ラウンド数も持つ | 上の3つ |
| 主指標 `primary_indicator` | 分母は、方式ごとに、事前に両立可能な予定のケース×反復。分子は明示受容・全員充足。内訳に未実行・技術失敗を残す。非両立・不明は別掲。未実行・技術失敗を除いた率は出さない | 予定表と結果 |
| 受容方針の観測 `policy_observations` | 人物×案ごとに、E の判定と明示反応を組にする。組は次の7つ: 充足・受容、未充足・受容、充足・保留または変更、未充足・変更または保留、判定不能、配置なし、明示反応なし | 評価側 |
| 初発の共有 `opening_order`・`build_shared_opening`・`start_from_opening` | 人物順はケース×反復から決める（sha256 で並べ替え）。2人目は先行の公開発話を見る。初発は1回だけ生成し、イベント列のハッシュで両方式の開始点を照合する。2試行とも失敗したら、両方式とも技術失敗にし、選び直しはしない。費用は1回分として数える | 公開化した初発 |

- この候補は、[比較計画§7.4](../step2_v1/comparison_plan_and_api_estimate.md#stage-b-consultation)の論点の各列を、模擬記録で示すための実装である。規則・指標・方針として採用したものではない。
- 段階Aの記録や結果を、この規則で再採点していない。

### 14.3 費用の試算（`estimate-b`、承認対象ではない）

- 段階A run `s2v23-A-20261207a` の usage の実測から、段階Bの費用を部分ごとに計算する。部分は、初発の P（共有なら1回）、FH の P と生成、RG の P と act ごとの I、再実行である。
- 典型は Aの平均から計算する。計画値は、全ラウンド、2試行、Aの最大出力、act は Aの最大の2、再実行1対話を仮定する。停止枠の目安は、出力1,000、act 3とする。
- キャッシュ割引は数えない。値は [v2.4結果§6](v2_4/results_2026-12-07.md#cost)。

<a id="v2-5-dev"></a>
## 15. v2.5-dev（2026-12-08、段階Bの条件を決めるための無料の開発確認。開発版・未採用）

12/8の相談結果は、この時点でまだ共有されていない。以下の版・規則は、どれも段階Bに採用したものではない。

- 段階Aの凍結版（`consensus_pub/`、設計の写し v3 `41ef2653…aeaa3`）は変更しない。開発版は §14 と同じく `plaza_backend/consensus_b/` に足す。
- スクリプトは `analysis/spatial_step2_pub25.py`（plan・images・edits・evaltrace・idiag・all。`PLAZA_API_DISABLED=1` が必須）。出力は `v2_5/` に置く。
- 結果は [v2.5結果](v2_5/results_2026-12-08.md)、評価設計は [比較計画§7.4.2](../step2_v1/comparison_plan_and_api_estimate.md#evaluation-design-1208)。

### 15.1 物体の追加・削除（`edit-dev-v0`、`consensus_b/edits_b.py`）

| 部分 | 定義 |
|---|---|
| 権限 `edit-permission-dev-v0` | 公開情報 `scene_public["edit"]["permission"]` に置く（"policy"・"conditions" は私的キーの拒否リストにあるので使わない）<br>- 種類ごとに追加・削除の可否と台数の下限・上限を持つ。開発例ではベンチだけで1〜5台<br>- 1案あたり追加・削除の上限（各1）<br>- 固定物（木）と名前付きの物体は動かさない・削除しない |
| 状態 | `current_layout`・`current_from`・`issued_ids`・`retired_ids`・`max_issued`。有効な案ごとに `next_state` で更新する |
| ID の規則 | 新しいIDは「種類#番号」。番号はその種類で発行済みの最大より大きい。削除済みIDは再利用しない |
| 参照の基準 | 現在の公開配置（直前の有効な案。初回は初期配置）。`reference_scene_public` は `initial_layout` を現在の配置に置き換える。I の入力・検証と RG の生成は、この基準を使う |
| 共通の検証 `validate_g_output_edit` | FH と RG の出力に同じ検証を掛ける。対象は、IDの規則、種類、上限、台数の範囲、固定物を含まないこと、任意の `edits` 宣言と配置の差の一致、幾何。凍結版 `validate_g_output` は変えない |
| 開発用の操作 | `dev_count_wish`（種類・最小・最大）と `dev_clear_zone`（点・半径・種類）<br>- `DevSplitInterpreter` が I の出力から分け、`DevEditTable` に置く<br>- 凍結版の取引が ok／partial のときだけ適用する<br>- 現行の I の指示文にはこのスキーマが無い（開発確認では偽の I が出す） |
| I の検証 `validate_i_llm_output_edit` | 開発用の操作の検証。削除済みの物体への参照は `retired_object` として拒否する。その後、現在の配置を基準に凍結版の検証を掛ける |
| 対象削除 | 記録が参照する物体が現在の配置に無ければ、支援側の表で `target_removed` とする。記録の状態は変えない。撤回・充足に数えない |
| RG の生成器 `EditAwareNumericGenerator`（`numeric_edit_dev`） | 候補は、編集なし、許される種類ごとに追加1、削除してよい各物体の削除1<br>- 各候補の在庫で `generator_pub.numeric_generate`（compromise-v1、変更なし）を解く<br>- 選び方のキーは (幾何違反, 不可条件の違反, F′ を 1e-6 で丸めた値, 編集の数, 候補の順)<br>- 追加の初期位置は、0.5m 格子のうち既存物体から最も遠い点、向き0° |
| F′ | 人物ごとに D′_p = (Σω·D_p + Σ追加の d) / (Σω + 追加の件数)<br>- 追加の d: 台数の希望は (不足＋超過)²、対象削除は 1<br>- F′ = mean_p D′_p + smoothmax_p D′_p（τ=0.05、compromise-v1 と同じ）<br>- 中央を空ける希望は、各物体の中心距離 ≥ 半径の構成要素に展開する（外形でなく中心で近似） |
| 対話 `EditSession` | `PublicSession` を継承した。案ごとに参照の基準・在庫・ID を同期する。`_propose` は凍結版の写しで、検証・人物別の表・状態の更新・`edit_log` だけを差し替えた |
| E の採点 `ideal-diff-variable-count-dev-v0` | 各人の理想と案の間で一対一対応を取る（`match_hungarian`、種類ごと）<br>- 不足・余剰・対応台数・位置差の平均(m)・向き差の平均(°)を分けて出す<br>- 対応0台なら位置・向きは未評価<br>- 単一の得点・重みは定めない |
| E の見本配置 `check_witness` | 幾何、編集の規則、必要な案の数＝max(⌈追加数／上限⌉, ⌈削除数／上限⌉) ≤ ラウンド上限、全員の私的条件 |

### 15.2 本人役 P への画像提示（`p-image-input-dev-v0`、`consensus_b/images_b.py`）

| 部分 | 定義 |
|---|---|
| 視点 | 真上の図＝ステップ1の統制図（`render_diagram`）。理想の抽出もこの画像から行う<br>固定斜視図＝`oblique-camera-dev-v0`。位置 (10, 15, −10) m、注視点 (10, 0, 5.5) m、水平画角 60°、1280×720。物体単位の画家のアルゴリズムで、前面の帯を最後に描く |
| 見え方の基準 | 全物体が枠内にあり、見える画素数 ≥ max(150, 単独で描いたときの25%)。ID マスクで数える |
| 画像の台帳 `ImageRegistry` | 持ち主、種類（private_ideal／public_layout）、案ID、配置の版、視点、sha256、パス |
| 提示 `p_image_provider` | 毎回、本人の理想（真上・斜視）と、現在の公開配置（真上・斜視）を渡す<br>- 公開配置は、初回は初期配置、以後は現在の案。案が無い回は最後の有効な配置<br>- 他者の理想は渡さない |
| 本文 `build_chat_request_mm` | 凍結版の `build_chat_request` の本文を作ってから、user 部分を [JSON本文, (ラベル, 画像 data URL detail="high")×4] に置き換える<br>- `ImageRoleAdapter` が P の呼び出しの間だけ差し替え、try／finally で戻す<br>- 支援側（I・FH）の本文は変えない |
| 点検 | `inspect_body`（画像の持ち主・案ID・ハッシュ・漏洩）。保存は `redact_body`（data URL をハッシュに置き換える） |
| 画像のトークン（未確認のシナリオ、1枚あたり） | low 固定 85。512タイルの high 1,105。32px パッチ: 1680×880 で 1,484、1280×720 で 920。モデル固有の計算式は未確認 |

### 15.3 修正版 I の effort 診断の設計（`idiag-outcome-v0`、未送信）

- 両腕は `reasoning_effort` だけが違う。モデル・指示文（v2.4a）・入力・出力契約・`max_completion_tokens`（6000）・再試行（0）は同じ。
- 項目は23件（v2.4 の対照表現20件＋段階A A1 の誤り3本文）。各腕3反復。
- 分類は、正しい記録／重大な逆転／その他の誤記録／確認・保留／形式不正／打ち切り。曖昧な発話と閉区間で表せない端は別に示す。
- 選び方は結果の前に決めた（[v2.5結果§5](v2_5/results_2026-12-08.md#idiag)）。
- P の設定は両方式で共通とし、FH の生成設定は別に決める。この診断ではどちらも決めない。

### 15.4 コード対応

| ファイル | 役割 |
|---|---|
| `plaza_backend/consensus_b/edits_b.py` | §15.1 |
| `plaza_backend/consensus_b/images_b.py` | §15.2 |
| `plaza_backend/consensus_b/__init__.py` | 版名 `EDIT_DEV_VERSION`・`IMAGE_DEV_VERSION`・`DEV25_VERSION` |
| `analysis/spatial_step2_pub25.py` | 開発例、場面の台本、確認、d3 の追跡、effort 診断の設計・見積り |
| `tests/test_spatial_step2_pub25.py` | 19件（凍結、編集の検証、編集の対話、評価側、画像、診断） |
| `consensus_b/prompts_i.py`、`analysis/spatial_step2_pub24.py` | 説明の訂正だけ（送信用の指示文は不変）、`--out`、`stage_a_cost_basis` |

<a id="v2-6-dev"></a>
## 16. v2.6-dev（2026-12-08、教授相談用の RG 予備対話。開発版・未採用）

12/8の相談結果は、この時点で記録されていない。以下の版・規則は予備対話のためのもので、段階Bに採用したものではない。5場面と3人版は段階Bの新規確認例から除く。

- 段階Aの凍結版（`consensus_pub/`、設計の写し v3 `41ef2653…aeaa3`）と v2.5 までの開発版は変更しない。追加は `plaza_backend/consensus_b/pilot_b.py`（`rg-pilot-dev-v0`）と `analysis/spatial_step2_pub26.py`。
- 集計・図は `analysis/spatial_step2_pub26_report.py`（版固定の対象外。保存記録を読むだけ）。
- 予備対話の設計は `v2_6/protocol/pilot_design_manifest.json`（sha256 `6236e893…dcbfc`）で固定した。結果は [v2.6結果](v2_6/results_2026-12-08.md)。

### 16.1 生成器の局所修正（`compromise-v2.1+pilot-moveref-guard-snapback-dev-v1`）

重み・帯・初期値・探索は凍結版 compromise-v1 と同じ。変えたのは次の3点で、私的な理想・許容条件は使わない（判定は公開由来の記録だけ）。

| 記号 | 内容 | 理由（[v2.6結果§1](v2_6/results_2026-12-08.md#quality)） |
|---|---|---|
| (a) 初案の移動の項 | 初案にも既存の移動の項（0.02/m²、0.02/(90°)²）を公開初期配置に対して掛ける。再提案の基準は従来どおり直前の有効案 | 凍結版は初案に移動の項が無く、同点のときは探索の始点順が選択に影響する。v2.5のベンチ2は初期状態で木1から2.50 mという希望を満たしていたが、2.517 m移動し19.473°回転した。[保存座標の照合](v2_5/results_2026-12-08.md#review-1208) |
| (c) 移動の項の歯止め | 同じ入力で移動の項なしの探索（凍結版と同じ）も行う。移動の項ありの最良案が、移動の項なしの最良案で満たす公開記録を1つでも満たさないなら、移動の項なしの最良案を採る | (a) だけでは、無料の予行 s1 P001 でベンチ3と広場中心の距離が 4.0047 m（上限 4.0 m）になった。移動の項は「小さな変更への同点の扱い」で、記録の充足と引き換えにしない |
| (b) 戻し | 選んだ案の各物体を基準配置（初案は公開初期配置、再提案は直前の有効案）へ戻す。物体 ID の順に、位置と向き→向きだけ→位置だけ。全部戻せなければ、戻せるところまで戻す（二分探索）。条件: 幾何違反なし、元の帯で充足を失わない、はみ出しを増やさない。部分的な戻しでは、探索用に狭めた帯でのはみ出しも増やさない | 探索だけ帯を 0.05 m 狭めるため、初期配置で元の帯の端（閉区間）を満たしていた物体も 0.05 m 動いた |

- 戻しの判定は丸めない値で行い、E と同じく はみ出し≤1e-9 を充足とする。
- 選んだ候補・歯止めの判断・戻しの記録は、案ごとに `search_state.move_guard`・`search_state.snapback` に残す。

### 16.2 本人役 P の私的根拠（`p-ideal-text-from-image-dev-v1`）

| 部分 | 定義 |
|---|---|
| 入力 | 本人の理想図（真上、ステップ1の統制図）を描き、抽出器（`spatial.extract`）で配置と関係を読み取った本文（`grounds_kind=image_extracted`）。API には本文だけを送り、画像は送らない |
| 仮番号 | 理想図の物体に、画像内の座標順（x の小さい順、同じなら z）で `i1, i2, …` を付ける。抽出器の `bench#k` は出さない。関係欄（subject・reference・members）も同じ仮番号と固定物（T1・T2）で書く |
| 向き | `observed`（yaw_deg あり）、`axis_only`（長軸だけ判明、候補 2つ）、`unknown` を区別する。未検出を北 0° として渡さない。向きが観測できない物体を含む向きの関係は載せない（件数だけ示す） |
| 点検 | `ideal_view_problems`: 本文中の `bench#`・`ベンチ\d`、観測でない物体の yaw_deg、未知の参照を検出する |

旧来の `p_side_image`（pub.py）は、正面の印が無いとき yaw を 0.0 にしていた。無料確認では、正面の印を消した物体が `axis_only` になり、旧来の処理なら 0° を渡していたことを確かめた。

### 16.3 私的許容条件（`private-cond-spec-dev-v0`）

- 1つの構造化した記述から、P に示す文と E の採点成分を作る。人物・条件の版（X-v1、対話中は固定）・対象・閾値・単位・不等号・端を共有する。
- P に示す文の例: 「次の条件をすべて満たす案でなければ受け入れない: (1) ベンチ2の中心と木1の中心の距離が 3.0 m 以上（3.0 m ちょうどを含む）」。
- 種類は、距離（以下・以上）、向き（中心±半幅）、列（`aligned` の残差）。「どれか1台」（`any_of`）は、E では該当する全物体の最小のはみ出しで採点する。
- 対応の確認は、別の正規表現で P の文を読み戻して E の条件と突き合わせる（`alignment_check`）。上下限は ±0.01 の境界値でも確かめる（`boundary_layouts`）。

### 16.4 プロンプトの開発版

| 役割 | 版 | 元 | 変更（`v2_6/protocol/prompts/prompt_changes.json`） |
|---|---|---|---|
| P | `llm-role-prompts-p-dev-v2.6a` | 段階Aの凍結版 `P_PERSONA_V1` | 私的根拠の説明を image_extracted の本文（仮番号・向きの状態）に置き換えた。受容の方針を「私的許容条件を満たすことは受容の必要条件。満たしても受容・保留・変更要求は本人役が判断する」に置き換えた |
| I | `llm-role-prompts-i-dev-v2.6a` | v2.4 の開発版 `I_INTERPRETER_DEV` | 確認要求の規則の後に1文を足した: 発言の一部だけが決まらないときは、決まる部分を ops にして status=partial、決まらない部分を unsupported に書く。理由は段階A d3 RG（A-in-1・B-in-2 で、明言された「3台とも北向き」が確認要求として捨てられた） |

I の確認要求・失敗は P に表示しない（段階Aと同じ）。未通知の項目と、提示案を見た本人が公開発話で再要求したかを別々に記録する。

### 16.5 対話と終了（`pilot-termination-explicit-v0`）

- 各人は初回に1回、各提示案に1回応答する。1応答は最大3 act、最大4案。発言順は場面ごとに固定（A→B、3人版は A→B→C）。
- 各ラウンドを閉じた時点で、全員が同じ最新の有効案を本人の公開反応欄で明示受容していれば終了する。初案での合意も認める。
- 数えないもの: I だけが推定した受容、旧案への受容、同じ案への受容後の変更要求、無回答。判定は公開イベントだけから `stageb_rules.termination_check` で行う。
- 旧方式（consensus-session-v2.3。I の解釈した反応も数える）の終了値は、ラウンドごとに別列 `old_rule` に残す。
- 公開発話での希望の変更（change_wish）、特定の案への譲歩、明示受容は別に記録する。

### 16.6 送信・再試行・予算

- P・I とも gpt-6.2-sol、標準テキスト、reasoning_effort=low、1試行の最大出力 1,000 トークン。
- 1論理呼出しは初回込み最大2試行（`pilot-retry-v1`）。再送するのは通信失敗・不正な JSON・出力スキーマ違反だけ。意味上の結果（確認要求・未対応・partial・no_op・反応）では再送しない。対話全体の再実行はしない。
- 予約は実際の送信本文の上限見積り（`bytes-upper-bound-v1`）で行い、usage で精算する。中断・課金不明は段階Aと同じ留保・照合（`attempt_reconciliation`）で扱う。
- 基本枠（2人×5場面）と任意枠（3人版）は別の承認記録・run ID・停止枠で管理する。旧残額の流用・枠間移転はしない。台帳の絶対上限は承認時の台帳＋各枠（基本 $16.00、両枠合計 $20.80）。

### 16.7 E の採点（評価側だけ）

- 私的条件: 本人に伝えた条件と同じ意味の条件を、提示案の元の座標で採点する（`e_score_proposal`）。
- 理想との差: `edits_b.score_vs_ideal`（種類ごとの一対一対応。位置 m と向き ° を別に）。全員が評価できたときだけ合計と人数平均を出し、除数を明記する。
- E の結果・物体の対応・見本配置は、P にも支援側にも渡さない。

### 16.8 コード対応

| ファイル | 役割 |
|---|---|
| `plaza_backend/consensus_b/pilot_b.py` | §16.1〜16.5、E の採点 |
| `analysis/spatial_step2_pub26.py` | quality（配置品質の点検）・plan・checks・freeze・real |
| `analysis/spatial_step2_pub26_report.py` | 集計・図・教授用の表示（保存記録を読むだけ） |
| `tests/test_spatial_step2_pub26.py` | 12件（凍結、生成器、予行、理想図の本文、条件、終了、3人版） |

<a id="v2-7-dev"></a>
## 17. v2.7-dev（2026-12-08、固定台数5場面への FH 追加と RG との並置。開発版・未採用）

v2.6 の RG の保存結果（2人×5場面）に、FH を各1対話だけ足して並べる。実行は利用者の事前承認の範囲内で行った（[比較計画§7.4.4](../step2_v1/comparison_plan_and_api_estimate.md#fh-after-v26)）。以下の版・規則は教授相談用の開発版で、段階Bに採ったものではない。結果は [v2.7結果](v2_7/results_2026-12-08.md)。

- 段階Aの凍結版、v2.6 の `pilot_b.py`・`pub26.py`・場面定義は変更しない。追加したのは次のファイル。
  - `analysis/spatial_step2_pub27.py`（FH 追加の送信系）
  - `analysis/spatial_step2_pub27_wishes.py`（公開希望の書き出し。FH 実行前に固定）
  - `plaza_backend/consensus_b/public_wish_b.py`（共通採点）
- FH 設計の版固定は `v2_7/protocol/fh_design_manifest.json`（sha256 `be598dfa…12381bfb`）。

### 17.1 共有初発と FH の入力

- RG 原ログから、`S-in-end` より前の公開済み発話の許可欄（発話ID・話者・原文・選択対象・反応欄）だけを再構成し、イベントとして再生する。3・2・2・4・2 件で、再生成しない。
- FH は一般的な `G_full_history` プロンプトで、公開仕様・初期配置・公開履歴・過去の公開案だけを受け取る。I は呼ばない。
- FH の出力は ID・敷地・衝突の検証だけを通し、数値探索・据え置き処理・スナップを当てない（向きの mod 360 の正規化だけ）。
- P の私的入力が、RG のときの保存値と一致しなければ送信前に止める。

### 17.2 公開希望の共通採点（`public-wish-score-v0`、書き出し `public-wish-annot-v0`）

- 単位は、発話ID・話者・種類・対象（名指し／全部／どれか1台）・参照・持続性（今回の操作／持続／禁止）・言及（新規／再言及／変更）・強さ（希望／提案）を持つ。
- 基準の配置は、操作なら発話時点の配置（初期配置か直前の有効案）、持続なら採点する案そのもの。
- 操作は発話の直後の最初の案だけで採点する。持続は以後の全案で採点する。禁止は判定を反転する。最後の案の後の単位は「後続案なし」とする。
- 許容幅・量の分からないもの（「ほど」「くらい」「すぐ」「もう少し」）は判定不能とし、測った値と向きを残す。
- 研究者の基準（方位の幅・片側の余裕・据え置きの許容など）は `public_wish_b.RESEARCHER_CRITERIA` に固定した。
- 共有初発の単位と、方式の対話の単位を別に数える。E の私的条件・明示反応とは別の列にする。

### 17.3 並置の集計（`analysis/spatial_step2_pub27_report.py`。版固定の対象外、保存記録を読むだけ）

- 到達: 全員が同じ最新の有効案を明示受容し、かつ E がその案で全員の私的条件の充足を確認した場面。分母は両立可能な①〜④。到達しなかった場面は、受容なのに条件違反／判定不能／未合意／有効案なし／技術失敗／予算停止／未実行に分ける。
- 最初の分岐: 案の番号順に、公開IDごとの位置・向き（0.10 m・2° を超える）、共有初発の希望の判定、明示反応を比べる。
- 生ログとの照合: ①の据え置き、③の距離の記録の時点、3人版の向きの経過を、保存記録から自動で確かめる。
- 図: 理想図・共通の初期配置・各方式の全案を同じ視点・縮尺で描く。直前の有効案からの移動・回転と「直前案と同じ」を示し、名指し（赤の太枠）と E の対応付け（灰字）を分ける。

### 17.4 拡張の無料開発（`ext-dev-v0`、`consensus_b/extensions_b.py`・`analysis/spatial_step2_pub27_ext.py`）

- 台数・領域の種類: 一回の追加・削除（操作）、台数の好み（持続）、領域（半径を述べた場合だけ本人の条件。外形の重なりで採点。半径が無ければ判定不能＋研究者の尺度）。
- 検出表: 理想の台数、検出数、公開の台数を並べ、意図した差と検出漏れを分ける。
- 広場全体の研究者の尺度: 中央の円（半径 2 m）と外形の重なり、周縁 2 m 帯の8区画、最近傍距離、3 m 以内の組、まとまり。
- 木の移動: 公開IDの木1本だけを可動物にし、固定物の一覧から外す（二重登録の検査あり）。
  - 編集権限は、ID の集合を固定し、固定の木は出現したら拒否する。操作対象以外が動いたら記録する。
  - 操作の実行器 `move_toward`。関係は固定した広場座標で計算し直す。
  - RG の数値生成器は可動の木に未対応。

### 17.5 コード対応

| ファイル | 役割 |
|---|---|
| `analysis/spatial_step2_pub27.py` | checks（C1〜C7）・freeze・approve・real・score |
| `analysis/spatial_step2_pub27_wishes.py`・`_wishes_fh.py` | 公開希望の書き出し（共有初発・RG は実行前、FH の初案以降は実行後） |
| `plaza_backend/consensus_b/public_wish_b.py` | §17.2 |
| `analysis/spatial_step2_pub27_report.py` | §17.3（条件一覧・推移図・代表例・aggregate） |
| `plaza_backend/consensus_b/extensions_b.py`・`analysis/spatial_step2_pub27_ext.py` | §17.4 |
| `tests/test_spatial_step2_pub27.py` | 23件（版固定、共有初発、採点規則、終了、再開、役割別上限、並置、拡張） |

<a id="stage-b"></a>
## 18. 段階B（2026-12-08、比較計画§7.5。利用者の事前承認で実行）

新規4場面での自然対話を主比較とし、同じ訂正から次案を作る短い課題を補助診断とする。利用者が送った依頼本文（[写し](stage_b/protocol/request_stageb_2026-12-08.md)）の末尾の承認（[原文](stage_b/protocol/approval_quote_stageb_2026-12-08.txt)）の範囲で実行した。v2.6・v2.7 の開発予備とは、例・実行版・保存先を分けた（保存先 `stage_b/`）。結果は [段階B結果](stage_b/results_2026-12-08.md)。

- 段階Aの凍結版、v2.6・v2.7 の設計ハッシュの対象ファイルは変更しない。追加したのは次のファイル。
  - `analysis/spatial_step2_stageb_design.py`（場面・予定表・補助の固定履歴・上限）
  - `analysis/spatial_step2_stageb.py`（送信系。checks・freeze・approve・real）
  - `plaza_backend/consensus_b/stageb_score.py`（E の部品）
- 設計の版固定は [stageb_design_manifest.json](stage_b/protocol/stageb_design_manifest.json)（sha256 `a67d6b58…ae7478355`）。無料確認 C1〜C9 がすべて通った後に固定した。
- 書き出し・分類の規則（[annotation_rules_stageb.md](stage_b/protocol/annotation_rules_stageb.md)）は、版固定の後・主比較の結果を開く前に固定した（ハッシュと時刻は [annotation_rules_fixed.json](stage_b/protocol/annotation_rules_fixed.json)）。設計ハッシュには含まれない。

### 18.1 場面と予定表（`stage-b-v1`）

- 4場面とも2人、可動ベンチ3台、固定木2本、台数固定、最大4案。公開初期配置・各人の理想・私的条件は新しく作り、v2.6・v2.7 の初発・配置を転記していない。

| 場面 | 種類 | A の私的条件 | B の私的条件 |
|---|---|---|---|
| `b1_split_objects` | 異なる対象での希望の分担 | ベンチ1–木1 ≤2.5 m、ベンチ1の向き 90°±30° | ベンチ3–木2 ≤2.5 m、ベンチ3の向き 270°±30° |
| `b2_shared_distance` | 同じ対象への重なりのある距離希望 | ベンチ3–広場中心 ≤3.0 m | ベンチ3–広場中心 ≥2.5 m |
| `b3_row_and_yaws` | 複数ベンチの並びと個別の向き | 3台の列（中心の南北の幅 ≤0.5 m）、ベンチ2の向き 180°±25° | ベンチ1の向き 135°±30°、ベンチ3の向き 225°±30° |
| `b4_partial_initial` | 初期配置が一部の希望をすでに満たす | ベンチ2–木2 ≤2.5 m（初期で充足）、ベンチ1の向き 0°±25° | ベンチ2の向き 270°±30°（初期で充足）、ベンチ3–広場中心 ≤3.5 m |

- 4場面すべてに、物理的に有効で全員の私的条件を満たす見本を E 専用に置いた（支援側・本人役には渡さない）。初期配置は全員の条件を満たさない。理想の物体のうち、本人の条件が名指す公開ベンチに対応するものは役割の対応（`role_of`、E 専用）を持つ。
- 予定表: 反復1の4組、反復2の4組の順。各組（場面×反復）の中の方式の順は事前に均衡させた（FH 先 4組・RG 先 4組、各場面で両方の順を1回ずつ）。

### 18.2 共有初発と対話

- 各組で、各人の初発を一度だけ生成する（入力段階、A→B の順）。公開フィルタを通った同じ発話を、同じ順で両方式に渡す。
  - 保存先は `groups/<組>/shared/shared_initial.json`。
  - FH の初案の送信直前の履歴と、RG の I が最初に受けた発話を、共有初発と照合する。
- 初発の技術失敗で共有する発話が無ければ、両方式の予定枠に同じ欠測を記録し、場面を選び直さない。
- 初案以降は、P が各方式の実際の案（または案なしの通知）に応答する。人物順・公開視野・編集権限・幾何検証・終了規則（`pilot-termination-explicit-v0`、閉ラウンドで全員が同じ最新の有効案を明示受容）は両方式で同じである。
- P に渡すもの:
  - 自分の理想図から抽出した配置・関係の本文（`p-ideal-text-from-image-dev-v1`）
  - 自分の固定の私的条件（`private-cond-spec-dev-v0`）
  - 公開情報
- P への指示: 受容には自分の条件の充足が必要で、満たしても受容は任意である（v2.6 の P_PROMPT_DEV v2.6a）。
- FH は一般的な `G_full_history` のプロンプトで、公開配置・公開発話・過去の案・反応の全履歴だけを受け取る。
- RG は実 I（I_PROMPT_DEV26 v2.6a）が公開発話から作った人物別記録と、数値生成器（`compromise-v2.1+pilot-moveref-guard-snapback-dev-v1`）を使う。I の失敗・確認要求は P に表示しない。

### 18.3 送信・再試行・予算

- 全役割 gpt-6.2-sol、reasoning effort low、標準テキスト、1試行の最大出力 1,000。P は1手番最大3 act。
- 1つの論理呼び出しは初回込み最大2試行。
- 2回目を送るのは、前の試行の失敗が再送可能（一時的な通信失敗・不正 JSON・出力スキーマ違反）で、かつ組の再試行枠が残るときだけである（`GatedAdapter`・`StageBBudgetGuard`）。
- 主比較の組ごとの再試行枠: 共有初発 P 1・FH 側 P 1・RG 側 P 1・I 3・FH 生成 1。補助は履歴ごとに I 3・FH 1。
- 不同意・辞退・解釈の保留・成績を理由に再送しない。課金不明の送信は予約額を留保する。対話全体のやり直しはしない。
- 上限:
  - 主比較: 役割別 P 168・I 264・FH 40（472試行）、停止額 23 USD
  - 補助: I 24・FH 8（32試行）、停止額 2 USD
  - 合計: 504試行・出力 504,000・新規 25 USD
- 送信ごとに実本文から保守的に予約する。共有台帳の起点は [ledger_origin.json](stage_b/protocol/ledger_origin.json)（61.289042 USD・8,143 行）。
- 補助の絶対上限は起点＋25 USD として、主比較の実績を含めて合計枠を守る。

### 18.4 補助診断（固定履歴4件）

- 主比較・v2.6・v2.7 と独立した公開履歴4件（距離 `h1_distance`・向き `h2_orientation`・並び `h3_row`・位置 `h4_position`、訂正者 A・B 各2件）。各履歴は次から成る。
  - 公開初期配置
  - 両人の初発各1件
  - 共通の有効な直前案 P001
  - 片方の訂正1件
- 距離・位置の2件は、3発話とも具体値を含まない（`numeric_free` で確認）。
- 各履歴から FH・RG が P002 を1つずつ作る。P の送信は0。
  - 共通の P001 は試験入力として注入し、生成の呼び出しはしない（`InjectedThenReal`）。
  - FH は同じ公開履歴・P001・訂正を受け取る。
  - RG は同じ3発話を実 I で時系列に処理し、P001 を現案として数値生成器に渡す。
- 訂正の対象・参照・基準案・測る変化と改善の閾値、相手の維持対象すべてと充足規則は、出力を見る前に設計に固定した。
  - 改善の閾値: 距離・位置・列の幅は 0.10 m、向きは 2°。
  - 事前確認: 改善の余地があり、相手の既充足希望が P001 で1つ以上あり、見本で両方を満たせる。
- 採点（`stageb-aux-score-v1`）: ①改善、②相手の有効な既充足希望すべての維持、③同じ次案で両方。未生成・判定不能は別に数える。本人役の受容は測らない。

### 18.5 E の採点と集計

- 主指標: 方式別の予定8件のうち、全員が同じ最新の有効案を明示受容して終了し、E もその案で全員の当該時点の私的条件の充足を確認した件数。失敗・未実行も分母に残す。
- 理想との差（`stageb-ideal-diff-v1`）: 役割の対応が既知の物体はその対応、交換可能な同種個体は一対一対応。位置 m と向き ° を分け、各人・二人の和・平均を出す。
  - 未合意は最後の有効案で測る。配置なしは値なし。
- 公開希望の採点（`public-wish-score-b-v1`）: v2.7 の種類に、列（`row`。軸は発話と公開文脈から特定できたときだけ）、台数（`count`）、数値の無い近さ（`near`・`far`）、2台の距離（`dist_pair`）を足した。
- 具体値の指定（`stageb-numeric-spec-v1`）と自然対話の最初の訂正（`stageb-natural-correction-v1`）は、[書き出しの規則](stage_b/protocol/annotation_rules_stageb.md)のとおり。
- 書き出しは盲検の束（方式名・次案・E・終了状態の名称を除いたもの）から行い、固定してから対応表を開く。
- 集計・図は `analysis/spatial_step2_stageb_report.py`（保存記録を読むだけ）。

### 18.6 コード対応

| ファイル | 役割 |
|---|---|
| `analysis/spatial_step2_stageb_design.py` | §18.1・§18.4 の固定内容、上限・単価 |
| `analysis/spatial_step2_stageb.py` | plan・checks（C1〜C9）・freeze・approve・real |
| `plaza_backend/consensus_b/stageb_score.py` | §18.5 の E の部品、補助の採点、具体値の候補 |
| `analysis/spatial_step2_stageb_wishes.py` | 公開希望の書き出しと具体値の判定（盲検の鍵ごと） |
| `analysis/spatial_step2_stageb_report.py` | 束の作成・書き出しの固定・集計・図・表 |
| `analysis/spatial_step2_stageb_prof.py` | 教授用の予備例（既存5場面の探索的な読み取り） |
| `tests/test_spatial_step2_stageb.py` | 13件（版固定、場面、補助の事前確認、上限、再試行枠、採点規則、束の盲検、訂正・具体値の分類） |

<a id="pw-dev"></a>
## 19. pw-dev-v0（2026-12-14、人物別の選好推定と重み更新。別系統の開発版・未採用）

段階Bの凍結版とは別に `plaza_backend/consensus_w/` に作った。方法の正本は [pref_weights/method_pw.md](pref_weights/method_pw.md) で、ここには重複して書かない。

- 経路: 公開発話 → 証拠12種 → 人物別の記録 → 重み仮説の事後分布 → 本人の効用 → 人物間の集計（compromise-v1）→ 共通候補の選択 → Scene への適用と再計算
- 結果: [pref_weights/results_2026-12-14.md](pref_weights/results_2026-12-14.md)
- 段階Bとの違い: 重要度の表し方、重複の扱い、操作目標、譲歩（[方法書§8](pref_weights/method_pw.md#vs-rg)）

