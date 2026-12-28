# 個人別の空間的希望による共有配置形成研究

**2026-12-24　[v29](#resume-pw-v29) で、人物別の満足度・「残したい」の扱い・再要求の補正を直し、保存履歴の比較と、改善版 B の自然対話 2 本を終えた。どちらも合意に至らず、ベイズ更新は 0 回だった。規則は未採用。[v30](#resume-pw-v30) の無送信の事後診断で既存方式の開発を区切った。[著者方針](decisions_and_open_questions.md#pw-v30-author)により v29・v30 の正式採用は保留。**

**同日　[v31](#resume-pw-v31)（優先関係を伝えやすい教示での限定的な追加の観察）は、著者の承認を得て 2 対話を終えた。比較の表明は 28 発話中 2 件で、どちらも最後の反応だったため、重みの更新と配置への影響は 0 回。合意は 0 件。規則は未採用。**

**同日　[v28](#resume-pw-v28) で、B の技術予備 1 対話と FH・B の本比較 8 対話を実施し、独立評価まで終えた。双方が同じ案を受け入れた対話は 0 件、重みの更新も 0 件だった。規則は未採用。**　[次の再開点](#resume-next) ｜ [タスク表](research_plan.md#tasks) ｜ [比較計画](step2_v1/comparison_plan_and_api_estimate.md#pw-v28-design)

## 目的と採用済み条件

複数人の公開発話から空間的な希望を人物別に把握・更新し、本人と他者の希望を考慮した共有配置の生成・編集を支援する。

- **[研究課題と貢献の整理](../../thesis_draft/sc_ch1_background_rq.md#rq-after-pw-v5)**　RQ1 は発話から区別できる希望・優先関係・条件、中心の RQ2 は選好更新がどの候補条件で編集に届き誰の希望がどう変わるか、RQ3 は他者を踏まえた再提案・譲歩と受容の過程を問う。人物別の希望と優先関係を共有案の生成・評価・選択に結び付ける手法と、選択差が生じる条件・各人への影響の分析を中心とする。情報境界の監査と発話・配置・反応の対応記録はその検証を支える。[著者は現行 RQ と貢献の主軸を維持](decisions_and_open_questions.md#pw-v28-author)。指導教員による今回の実施条件の確認は未了。
- **[U10](decisions_and_open_questions.md#management-20261206) は採用済み**。本人役は自分の理想図を持つ。理想図・未発話の関係・真の許容条件は各本人役と評価側に限り、支援側は公開環境・配置・発話・反応を使う。[入力境界と実行前条件](step2_v1/comparison_plan_and_api_estimate.md#information-boundary)を参照。規則の採用、個々の実装、実送信時の確認を区別する。

- [著者の問題意識と検討案（12/22）](notes/author_questions_2026-12-22.txt)は対話を AI が整理した参考メモ。逐語録、教授の指示、採用決定、実装依頼としては扱わない。

## 現在地（証拠の強さを分離）

- **既存の比較**　[段階B](step2_v2/stage_b/results_2026-12-08.md) は全履歴 LLM 方式 FH と初期の人物別空間制約方式 RG の主比較。[旧版の R2 と統制診断](experiments.md)で扱った対話、固定履歴の選び直し、人工例は、それぞれ条件・分母が異なる。後続のベイズ更新 B と FH の本比較には数えない。

<a id="resume-pw-v31"></a>

- **v31（12/24、2 対話を完了。研究 API 56 回・1.4916 米ドル。未採用）**　[SC2PW-V31](experiments.md#sc2pw-v31)。
  - v29 の改訂方式 B のまま、本人役の優先表明に関する教示だけを変える。1 班×5 班・1 班×3 班を各 1 対話、最大 6 提案（[方法](step2_v2/pref_weights/v31/results_v31_2026-12-24.md#v31-method)）。
  - 比較の表明は 2 件で、抽出は 2 件とも正しかったが、次の選択がなく使われていない。12 選択で比較の有無による差は 0（[要点](step2_v2/pref_weights/v31/results_v31_2026-12-24.md#v31-summary)）。
  - 残った要求は、舗装の形・机の位置・測り方の制約によるもので、v29 と同じ（[結果§9.5](step2_v2/pref_weights/v31/results_v31_2026-12-24.md#v31-why)）。追加の対話・開発はしない。

<a id="resume-pw-v30"></a>

- **v30（12/24、研究 API 0 回。項目間の優先の取得と重みへの反映の診断）**　[SC2PW-V30](experiments.md#sc2pw-v30)。
  - v29 の比較抽出 0/28 に対し、開発担当 AI の事後点検で明確な取りこぼしを特定できなかった。別解あり 18 発話。抽出精度は未検証（[結果§2](step2_v2/pref_weights/v30/results_v30_2026-12-24.md#v30-stage1)）。
  - 保存した 12 選択で再要求補正ありの仮想比較を 1 対ずつ加えると、第一候補が変わったのは 7/616 通り。優先項目の満足度が上がったのはそのうち 3 通り（[結果§4・§5](step2_v2/pref_weights/v30/results_v30_2026-12-24.md#v30-control)）。
  - 譲歩の失効と、比較の適用・保留の記録を別版で直した。人工の応答での確認までで、実行経路にはつないでいない（[結果§3](step2_v2/pref_weights/v30/results_v30_2026-12-24.md#v30-stage2)）。

<a id="resume-pw-v29"></a>

- **v29（12/24、実送信 56 件・1.4919 米ドル。保存履歴の事後診断と、短い自然対話 2 本）**　[SC2PW-V29](experiments.md#sc2pw-v29)。
  - 維持などを効用に移して項目構成と順位規則を変えた D1 では、保存した 4 時点とも争点の希望は配置に入らなかった。満足度の式も替え、発話を部分維持と読んだ 1 時点だけで、芝生と舗装を並べる案が第 1 位になった（[結果§3](step2_v2/pref_weights/v29/results_v29_2026-12-24.md#v29-stage2)）。
  - 1 班 × 5 班、1 班 × 3 班の自然対話は、どちらも 6 案で合意に至らなかった。最後まで残った要求の多くは、作れる配置の種類か測る項目の外にあり、重みでは解けない（[結果§6](step2_v2/pref_weights/v29/results_v29_2026-12-24.md#v29-why)）。
  - ベイズ更新は 0 回（直接・間接の比較の抽出が 0 件）。これとは別の、再要求の補正が選ぶ案を変えたのは 12 回中 1 回。
  - [著者の判断（12/24）](decisions_and_open_questions.md#pw-v29-author): 正式な採用は保留。空間編集と測定・評価の制約は直さず研究の限界とする。第 2・第 3 段階の両方を一次提出の掲載候補とし、v29 はここで区切る。
  - 必須の修正と研究の限界の区分は [§7](step2_v2/pref_weights/v29/results_v29_2026-12-24.md#v29-limits)、著者の判断が要る点は [§8](step2_v2/pref_weights/v29/results_v29_2026-12-24.md#v29-open)。

<a id="resume-pw-v28"></a>

- **v28（12/23〜24、実送信 319 件・9.2011 米ドル、探索的な比較）**　[SC2PW-V28](experiments.md#sc2pw-v28)。
  - 自動の存在下限だけを順位から外す選択規則②と、受け側の局所修正を入れた版で、B の予備 1 対話と、FH・B 各 4 対話（1 班 × 3 班、1 班 × 5 班を各 2 反復）を完遂した（[結果§0](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-summary)）。
  - 双方の受容は 0/8。Y の受容は FH 3/4、B 1/4。優先関係の表明は 0 件で、B の重みは 40 回とも等しかった（[§8](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-focus)）。
  - 1 班 × 5 班の B は、条件 1 つの読み取りの違いで第 1 案が芝生と舗装に分かれ、維持の条件が相手の希望をふさいだ（[§8.2](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-first)・[§8.3](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-lock)）。
  - 必須の修正と研究の限界の区分は [§13](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-limits)、著者の判断が要る点は [§14](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-open)。

<a id="resume-pw-v27"></a>

- **v27（12/23、無送信・0 米ドル、事後分析）**　[SC2PW-V27](experiments.md#sc2pw-v27)。
  - v19 の残り 9 区画・27 表を、評価側の注釈と以前の選択結果を読めないプロセスで再計算し、候補別の採点表と三方式の第一候補が保存値と一致した（[結果§2](step2_v2/pref_weights/v27/results_v27_2026-12-23.md#v27-noanno)）。
  - v26 の 3 条件で、自動の存在下限だけを未達数から外した場合の第一候補を、保存結果から決めた。替わるのは初発だけ（[§3](step2_v2/pref_weights/v27/results_v27_2026-12-23.md#v27-floor)）。
  - 選択の規則は変えていない。B の実対話の前に残る事項は [§6](step2_v2/pref_weights/v27/results_v27_2026-12-23.md#v27-remaining)。

<a id="resume-pw-v26"></a>

- **v26（12/22、無送信・0 米ドル）**　[SC2PW-V26](experiments.md#sc2pw-v26)。
  - 「芝生にこだわらない」「東西の木のそば」「トイレの周り」「そのまま残す」などの脱落・取り違えを、受け側だけの別版で直した。I′ の指示文は同じ（[結果§3](step2_v2/pref_weights/v26/results_v26_2026-12-22.md#v26-recv)）。
  - 基準案・改善できる最上位の候補・選択案を比べ、反映されない理由を分けた（[§6](step2_v2/pref_weights/v26/results_v26_2026-12-22.md#v26-cases)）。
  - [終了後の補足](step2_v2/pref_weights/v26/results_v26_2026-12-22.md#v26-review)で、下限と効用の重なり、対象の場所で測定が捉えない例、検査範囲を訂正した。開発設定は未採用。

<a id="resume-pw-v25"></a>

- **v25（12/22、I′ だけの実送信 5 試行・0.1242 米ドル）**　[SC2PW-V25](experiments.md#sc2pw-v25)。
  - 打切りと通信失敗の区別、案の ID と配置を分けた照合、公開希望の読み直し、舗装の表示案、送信前の入力の検査を別版で作り、無送信で確かめた（[結果§2](step2_v2/pref_weights/v25/results_v25_2026-12-22.md#v25-failure)〜[§6](step2_v2/pref_weights/v25/results_v25_2026-12-22.md#v25-integ)）。
  - 初回試行で 5 件とも成立。[事後分類と再照合](step2_v2/pref_weights/v25/results_v25_2026-12-22.md#v25-review)では、引用に残るステージの位置指定と採点用の関係、南半域の舗装面積と元通路の維持を区別した。
  - B の自然対話へは、受け側を直すまで進まない提案である。評価の 3 層の案と、対話の見積りを置いた（[§9](step2_v2/pref_weights/v25/results_v25_2026-12-22.md#v25-design)）。v24 の Q6 の不合格と事後整理 8/9 は変えていない。開発設定は未採用。

<a id="resume-pw-v24"></a>

- **v24（12/22、実送信 37 試行・1.3576 米ドル）**　[SC2PW-V24](experiments.md#sc2pw-v24)。
  - 優先だけの撤回、評価と実適用の照合、承認・内部例外・境界を別版で直し、対照と通しで確かめた（[結果§2](step2_v2/pref_weights/v24/results_v24_2026-12-22.md#v24-prefs)〜[§5](step2_v2/pref_weights/v24/results_v24_2026-12-22.md#v24-exec)）。
  - 接続確認は 3 役とも有効で成立した（[§7](step2_v2/pref_weights/v24/results_v24_2026-12-22.md#v24-connect)）。
  - 予備実験は FH だけ対話になった。公開の希望が配置に届き、反応が返る経路を 1 対話で追えた。CS2 の選択肢では両立しない舗装の希望が残り、合意なしで終わった。B は案 0 件（[§8](step2_v2/pref_weights/v24/results_v24_2026-12-22.md#v24-pilot)）。
  - FH 20 人時点の全てで評価規則が重点を特定できず、重点改善の評価対象は 0。[終了後の再照合](step2_v2/pref_weights/v24/results_v24_2026-12-22.md#v24-review)で打切り・舗装の提示先・希望の対応・Q6 の説明を訂正した。開発設定は未採用。

<a id="resume-pw-v23"></a>

- **v23（12/22、送信 0）**　[SC2PW-V23](experiments.md#sc2pw-v23)。
  - v22 の再照合で残った点（反応と次の案の対応、数量条件の根拠、解釈の文脈、優先だけの取り消し、停止の維持、使用量の欠落、照合の順番、同じ文の由来）を別版で直し、対照で確かめた（[結果§2](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-link)〜[§4](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-safety)）。
  - HTTP・認証・承認記録・実台帳を接続し、既定で無効にした。実際の支援処理での模擬対話を、本文の作成から独立評価・再開まで通した（[§5](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-exec)）。
  - 接続確認は最初の送信の直前に停止し、不成立。予備実験は未実施。実 LLM の動作・自然対話について言えることはない（[§7](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-connect)）。
  - 停止の原因を直し、同じ停止が起きないことを無送信で確かめた（[§8](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-envfix)）。残る問題と判断事項は [§9](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-remaining)と[終了後の再照合](step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-review)。開発設定は未採用。

<a id="resume-pw-v22"></a>

- **v22（12/22、無送信）**　[SC2PW-V22](experiments.md#sc2pw-v22)。
  - 解釈器の技術失敗での停止、条件を変えた再開の停止、FH の操作形式の明示、公開発話の再利用の由来の照合と違反後の停止を別版で実装し、所定の対照で確認した。旧い動きは、再現するか v21 の保存結果で確かめた（[結果§2](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-ifail)〜[§5](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-boundary)）。
  - 必要条件なしの予定条件で、FH・B の模擬対話を公開希望から物理量の変化まで追跡した。人物・時点 34 のうち、重点が決まったのは 22、改善候補があったのは 20、そのうち有効案が出たのは 19、重点が改善したのは 6（[§7](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-trace)）。
  - V21-3 の言い直しの不一致は、模擬の抽出に変更の印がなかったためだった。訂正の語のない逆向きと、優先だけの撤回の扱いは判断事項（[§6](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-evalref)）。
  - 実施用の処理を、模擬の承認・台帳・HTTP で通した。実送信・認証・実台帳は未接続（[§8](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-exec)）。
  - 見積り（暫定の単価。停止上限・見込額の順、米ドル）: 接続確認 0.72・0.30、予備実験 13.97・5.81、本比較 8 対話 55.90・23.24（[§9](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-plan)）。
  - [終了後の再照合](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-review)で、未改善の理由を補足。次案への反応の対応、解釈の文脈、再開・精算・由来の照合に未解決の点がある。開発設定は全て未採用。残る問題と判断事項は [§10](step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-remaining)。

<a id="resume-pw-v21"></a>

- **v21（12/22、無送信）**　[SC2PW-V21](experiments.md#sc2pw-v21)。
  - 評価側の詳細を保存の前に分ける別版にし、書き込みの前の検査と走査の違反対照を通した（[結果§2](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-boundary)）。
  - 本人役の資料を、原資料に近い区分つきの説明・研究用ゾーニング図・必要条件の欄に作り直した。1・3・5 班とも原資料に受容のための必須数量を確認できず、必要条件は置いていない（[§3](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-persona)）。
  - 数量のない今回限りの依頼の脱落、一時的な優先の有効期間、提示時点つきの受容、FH の形式不正を別版で扱った（[§4](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-records)・[§5](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-eval)）。
  - 公開環境そのものを CS2 で作り、FH・B・評価で共通にした。評価側に人工条件を置いた台本で重点と改善機会がある有効案の 5 人物・時点を確認。必要条件なしの予定条件での試行別評価は[未確認](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-review)（[§6](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-cs2)・[§7](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-focus)）。
  - 承認の照合・台帳の帰属・費用停止を、偽の送信口と隔離した模擬台帳で確かめた。実送信口への接続は置いていない（[§8](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-send)）。
  - 見積り（暫定の単価）は、接続確認が停止上限 0.71、予備実験が 13.91（見込額 5.78）、本比較 8 対話が 55.65（見込額 23.11）米ドル（[§9](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-plan)）。
  - 規則・本人役の資料・評価の扱いは未採用。正式採用・実行可能の判定はしていない（[材料の整理](step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-judge)）。

<a id="resume-pw-v20"></a>

- **v20（12/22、無送信）**　[SC2PW-V20](experiments.md#sc2pw-v20)。
  - v19 の版差 2 か所を特定。保存表の照合 36/36、評価側注釈を読まない代表 3 区画の再計算 9/9 が一致。範囲は[結果§2](step2_v2/pref_weights/v20/results_v20_2026-12-22.md#v20-ver)。
  - 実支援経路の巡・提案試行・有効案・再開を別版で直し、中断点 24＋10 の再開が一致した。
  - 数量の誤適用を抑える局所確認を行った。模擬 56 人物・時点はすべて重点不明。重点と改善機会のある有効案での一連の確認は残る。
  - 自然対話の 2 場面（1 班×3 班・1 班×5 班）、最小限の候補拡張 CS2、条件案（8 対話）、理想配置との差の補助指標案を整理した。
  - 実物の画像 2 枚を含む最終送信予定本文で、8 対話の偽通信を通した。B の選択は代用し、実支援経路での偽通信は別の CS0・1 対話（[結果§8](step2_v2/pref_weights/v20/results_v20_2026-12-22.md#v20-send)）。
  - 見積りは、8 対話で上限 51.92・保守 21.15 米ドル。
  - 本比較の前に、評価用出力の分離、本人役条件の確定、実環境と同じ条件での無送信確認、承認つきの送信口への接続と実施判断が要る（[判定の整理](step2_v2/pref_weights/v20/results_v20_2026-12-22.md#v20-judge)）。
  - 規則・本人役の設定・受容条件・評価指標は未採用。

<a id="resume-pw-v19"></a>

- **v19（12/21、無送信）**　[SC2PW-V19](experiments.md#sc2pw-v19)。v18 の CS1 の適用失敗の原因の特定と別版での修正、数量の経路・独立評価の局所修正、方式の結果を見る前に固定した人工履歴 6 本での統制比較、自然対話の実行処理と通算の偽通信。統制比較では第一候補の相違が A 対 B で 1/18、B 対 E で 0/18、本人の重点の改善と他者の既充足の維持は 3 方式で同じだった（[結果§6](step2_v2/pref_weights/v19/results_v19_2026-12-21.md#v19-confirm)）。[終了後の照合](step2_v2/pref_weights/v19/results_v19_2026-12-21.md#v19-review)で固定範囲・集約の説明・既充足喪失の分母を訂正。規則・指示文案・本比較案は未採用。

<a id="resume-pw-v18"></a>

- **v18（12/21、無送信）**　[SC2PW-V18](experiments.md#sc2pw-v18)。v17 保存応答の事後追跡、意味処理・独立評価・対話実行の開発確認。人工履歴で重みにより候補間の順位が逆転しても最上位群と第一候補は共通だった。CS1 の編集適用などに未確認点がある（[事後照合](step2_v2/pref_weights/v18/results_v18_2026-12-21.md#v18-review)）。規則・本比較案は未採用。

<a id="resume-pw-v17"></a>

- **v17（12/21、実抽出 1 回）**　[SC2PW-V17](experiments.md#sc2pw-v17) で期待 8 発話と変換の文脈を直し、保存応答からの全段の採点と、承認照合を通る中断・再開を無送信で確認した。条件付き承認の範囲で I′ 単独の実抽出を 1 回行った（60 試行、台帳 0.85 米ドル、停止・再試行なし）。構造化出力の意味が期待に合ったのは 50/60、変換後に必要なイベントができたのは 40/42。主な失敗は種類の区別・下限の数量・欄の付加。期待は AI の作成と自己点検、1 回の実行の値。[結果書](step2_v2/pref_weights/v17/results_v17_2026-12-21.md#v17-summary)。新しい規則は未採用。

<a id="resume-pw-v16"></a>

- **v16（12/21、無送信）**　[SC2PW-V16](experiments.md#sc2pw-v16) で期待・採点・指示を修正。模擬データで段階別の採点、偽通信で中断点ごとの再開を確認した。[終了後の再照合](step2_v2/pref_weights/v16/results_v16_2026-12-21.md#v16-review)で、指定 run の全段の採点と、承認照合を通る再開の未確認箇所を特定。新しい規則は未採用。

<a id="resume-pw-v15"></a>

- **実装済み**　[SC2PW-V15](experiments.md#sc2pw-v15) で I′ の否定・条件・単位・順序・語彙と文脈を局所修正し、技術失敗と空の根拠を区別した。約 60 発話の診断条件（公開の入力と評価側の期待を分離）と送信の経路を用意した。全て未採用。
- **動作確認と開発例の比較**　模擬の構造化出力の 30 対照で v14 の不整合 20 件を解消し 10 件を維持、重みの回帰は v14 の最終の保存値と同じ。偽通信では試した中断点で再送なし。終了時の U10 走査は不合格を含む。[再照合](step2_v2/pref_weights/v15/results_v15_2026-12-21.md#v15-review)を参照。
- **未検証・判断待ち**　新しい発話での実LLM の抽出性能、本人役の反応、方式の優劣。期待は AI の作成と自己点検（人の注釈なし）。見積りは参考 0.64・保守 1.04 米ドル、停止上限の提案 2.50（未承認）。[判断事項](decisions_and_open_questions.md#pw-v15-20261221)は未決。

<a id="resume-next"></a>
## 次の再開点

1. **執筆と並行**　[一次提出用 09-r2 と最終稿への申し送り](../../thesis_draft/README.md#submission-20261221)。12/25 の一次提出は新しい対話の完了に依存しない。
2. **次の研究作業**　v31 は[終了](research_plan.md#pw-v31-done)し、続きの実験はない。最終稿への[反映候補](step2_v2/pref_weights/v31/results_v31_2026-12-24.md#v31-thesis)の採否が残る。[v30 の終了記録](research_plan.md#pw-v30-done)・[次の判断の材料](step2_v2/pref_weights/v30/results_v30_2026-12-24.md#v30-next)、[v29 の終了記録](research_plan.md#pw-v29-done)。追加対話案は[現行の扱い](research_plan.md#pw-v30-done)を参照。[著者の判断](decisions_and_open_questions.md#pw-v29-author)により v29 は区切り、改善方式の採用は保留（残る[判断が要る点](step2_v2/pref_weights/v29/results_v29_2026-12-24.md#v29-open)、[v28 の判断が要る点](step2_v2/pref_weights/v28/results_v28_2026-12-23.md#v28-open)の 1・2 は v29 で試し、採否は未決）。v28・v29 の送信承認は使い切りで、残額も流用しない。
   - [v25 後の進め方案](research_plan.md#after-v25)の 2 と、3 の測定の確認は v26 で[実施](research_plan.md#pw-v26-done)した。
   - [v24 後の進め方案](research_plan.md#after-v24)の 2 と、3 の診断は v25 で[実施](research_plan.md#pw-v25-done)した。
   - [v23 後の進め方案](research_plan.md#after-v23)の 2 と、3 の接続確認は v24 で[実施](research_plan.md#pw-v24-done)した。3 の予備 2 対話は FH だけ完了。
   - [v22 後の進め方案](research_plan.md#after-v22)の 2・3 は v23 で[実施](research_plan.md#pw-v23-done)した。4 は接続確認の停止で未完了。
3. **v21 後の進め方案の記録**　[進め方案](research_plan.md#after-v21)の 2（無送信確認）は v22 で[実施](research_plan.md#pw-v22-done)した。
4. **v20 後の次案の記録**　[v20 後の次案](research_plan.md#after-v20)の 1 は v21 で[実施](research_plan.md#pw-v21-done)した。

## 正本と読む順序

| 情報 | 正本 | 本書以外で重複管理しないもの |
|---|---|---|
| 現在地・次の着手点 | 本README | 上位入口には詳細状態を複製しない |
| 研究目的・工程、IMP／RES／THS、採否・進捗・必須度・依存・締切・完了根拠 | [研究計画・タスク表](research_plan.md#tasks) | 別のTODO／STATUS表を作らない |
| 相談に基づく事項、利用者の採用決定、暫定案、未決 | [決定記録](decisions_and_open_questions.md) | 研究上の変更や承認を進捗から推測しない |
| 主比較の情報条件・役割・手順・実行前ゲート | [比較計画](step2_v1/comparison_plan_and_api_estimate.md) | 詳細な入力契約・比較案・費用前提を別文書で再定義しない |
| 実装・方法・原結果・版・実行ログ | [実験索引](experiments.md)から各step／runへ | 索引は入口。数値・実行条件は原記録を参照 |
| 論文章構成・原稿状態 | [論文管理](../../thesis_draft/README.md) | タスク期限は研究計画、本文・出典は各章 |
| 関連研究 | [既存の文献索引](../related_work/README.md) | 採用判断は決定記録、実装した部分は方法書 |
| 共通開発・保存・検証・APIの規則 | [共通開発ルール](../../03_architecture.md#development-rules) | AGENTS／CLAUDEは同じ正本への短い入口 |
| 旧研究の保存先・再利用方針 | [旧資料索引](../../archive/README.md) | 原資料を移動せず元の索引・パスを利用 |

## 過去の再開記録

[旧入口の保存版](README_history_2026-12-21.md)の「次」は各時点の記録。以後はこの入口の要約と再開点を更新し、版ごとの履歴は実験索引、採否は決定記録、依存と期限はタスク表に残す。

<a id="resume-pw-v14"></a> [v14 当時の記録](README_history_2026-12-21.md#resume-pw-v14)・[終了記録](research_plan.md#pw-v14-done)（再照合で C1・C6 は部分確認、終了時の出力検査は PH-18 で不合格と明記）

<a id="resume-pw-v6"></a> [v6 当時の記録](README_history_2026-12-21.md#resume-pw-v6)

<a id="resume-pw-v13"></a> [v13 当時の記録](README_history_2026-12-21.md#resume-pw-v13)

<a id="resume-pw-v12"></a> [v12 当時の記録](README_history_2026-12-21.md#resume-pw-v12)

<a id="resume-pw-v11"></a> [v11 当時の記録](README_history_2026-12-21.md#resume-pw-v11)

<a id="resume-pw-v9"></a> [v9 当時の記録](README_history_2026-12-21.md#resume-pw-v9)

<a id="resume-pw-v8"></a> [v8 当時の記録](README_history_2026-12-21.md#resume-pw-v8)

<a id="resume-after-v7-integration"></a> [v7 後の原稿統合 当時の記録](README_history_2026-12-21.md#resume-after-v7-integration)

<a id="resume-pw-v7"></a> [v7 当時の記録](README_history_2026-12-21.md#resume-pw-v7)
