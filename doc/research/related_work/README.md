# 関連研究一覧と本研究の位置付け

**現行の共有配置形成研究（2026-12-08）**　3D空間での人・AI仲介、候補の集約、人物別の受容と対話過程の評価に関する一次研究16本を、v2.6の予備対話と対応づけた。[複数人で一つの配置を決めるための仲介手法と評価方法](spatial_consensus_evaluation.md)

人間二人とAIによるオフィス共同設計の先例は、実験の3条件、仲介発話、修論で引用できる範囲まで誌面に沿って確認できる。[Hanらの論文別メモ](han_xr_office_mediation.md)

個人の目標が重なる場合・独立な場合・競合する場合の家具配置課題と、各人の得点・本人の評定・相手による推定の区別は、[Teoらの論文別メモ](teo_facial_cue_placement.md)に整理した。

> **2026-12-06の現行研究への案内**: 以下の28本とv14中心の比較表は既存調査の正本として保持する。現行研究は[共有配置形成](../spatial_consensus/README.md)。新研究の合意形成・仲介、個人メモリ、空間関係、利用者役の忠実度という比較視点の整理はRES-03／THS-02で行う。ステップ別に採用した部分は[step1手法選定](../spatial_consensus/step1_v1/method_selection.md)と[step2方法の文献節](../spatial_consensus/step2_v1/method.md)へ進む。既存メモを新研究の新規性確認済みと読み替えず、今回新たな文献調査は行っていない。

更新日: 2026-12-03（既存17本は2026-12-02確認、添付から11本を追加）。修士論文の関連研究章と[12/8発表準備](../../presentations/2026-12-08/README.md)のための資料。主要会議の本会議論文を中心に、近接するプレプリント、ワークショップ論文、立場論文も区別して扱う。各メモに読んだ版・一次資料・確認範囲を記載する。

**方針は条件付きで継続する価値がある。ただし、構造化・数値化・誤転用抑制の存在だけで新規性や優位を主張しない。** 添付対話の正誤、修正表現、今後の比較は[対話の検証と方針判断](conversation_review.md)にまとめた。[従来の候補選定メモ](../related_work_candidates_2026-12-02.md)は初回調査の履歴として残す。

## 最初に読む資料

1. [添付対話の検証と研究方針](conversation_review.md): 「数値化必須」「誤転用ゼロ保証」「3D固有」等の断定を修正する。
2. [SPHERE](sphere.md)と[BenchPreS](benchpres.md): 最も近い空間選好研究と適用判断の評価を押さえる。
3. [CIPHER](cipher.md)と[Comparative Language Feedback](comparative_language_feedback.md): 編集からの選好形成と相対的訂正を整理する。
4. [PreferenceScene](preferencescene.md)、[A-Mem](a_mem.md)、[AMU](amu.md): 構造化・記憶更新そのものを差分にしないための追加確認。
5. [Before You Say It](before_you_say_it.md): 条件・例外と証拠を持つ個人規則の学習・適用との重なりを確認する。今回の追加では新規性の検討を最優先する資料。
6. [HumanLM](humanlm.md)、[MatrAIx](matraix.md)のAppendix M、[semantic collapse](semantic_collapse.md): 利用者役の忠実性、モデル依存、見かけの多様性と実際の行動の違いを点検する。

## 論文一覧

P01〜P17は[発表の出典表](../../presentations/2026-12-08/sources.md)と共通。P18〜P28は2026-12-03に利用者の添付テキストから抽出し、今回追加したIDで、発表の出典表には未反映。「優先」は発表・執筆での関連性を表し、論文の品質順位ではない。

| ID | 論文別メモ | 会議・公開状態 | 主に参考にすること | 優先 |
|---|---|---|---|---|
| P01 | [CIPHER / PRELUDE](cipher.md) | NeurIPS 2024 Main | 編集から文脈付き選好を推定・検索し、後続出力へ利用 | 中核 |
| P02 | [DROC](droc.md) | ICRA 2024 | 訂正への対応、記憶する知識の抽出、後続検索の分離 | 中核 |
| P03 | [Comparative Language Feedback](comparative_language_feedback.md) | CoRL 2024、論文集2025 | 方向だけの相対的訂正を、改善・報酬学習へ使う | 中核 |
| P04 | [BenchPreS](benchpres.md) | EMNLP 2026 Main | 適切適用と誤適用を別に測る | 中核 |
| P05 | [SPHERE](sphere.md) | ISMAR 2026、TVCG掲載情報あり | 空間選好の抽出、階層化、後続生成への適用 | 中核 |
| P06 | [Cooperative Design Optimization](cooperative_design_optimization.md) | UIST 2025 | 数値最適化の候補を自然言語要求に基づいてLLMで選択 | 中核 |
| P07 | [EditRoom](editroom.md) | ICLR 2025 | 自然言語指示による3D配置編集 | 背景 |
| P08 | [PrefEval](prefeval.md) | ICLR 2025 | 選好の推定・保持・利用と発話形式の評価 | 評価 |
| P09 | [LongMemEval](longmemeval.md) | ICLR 2025 | 情報抽出、時間・更新・未知への保留の診断 | 評価 |
| P10 | [Lost in Simulation](lost_in_simulation.md) | ACL 2026 Long Papers | 模擬利用者と人の対話・成績のずれ | 評価 |
| P11 | [FLEX](flex.md) | CoRL 2026、著者公式ページで確認 | 特徴の追加・一般化・不適用の分離 | 発展 |
| P12 | [PAHF](pahf.md) | arXiv 2026、会議採択未確認 | 確認、実行、訂正による記憶更新の循環 | 近接 |
| P13 | [PreferenceScene](preferencescene.md) | arXiv 2026-11、会議採択未確認 | フィードバックからの明示的属性planと自由文との比較 | 近接 |
| P14 | [Behavior-Aware Scene Generation](behavior_aware_scene_generation.md) | CHI 2026 | 身体・行動の条件から距離範囲を制約化 | 発展 |
| P15 | [3D-Layout-R1](three_d_layout_r1.md) | ECCV 2026 Poster | グラフを用いた空間編集推論と幾何条件の評価 | 発展 |
| P16 | [A-Mem](a_mem.md) | NeurIPS 2025 Main | 属性付きノート、リンク、記憶の更新 | 追加確認 |
| P17 | [AMU](amu.md) | NORA 2026 Workshop | 記憶への選別、重複・更新・別件の区別 | 追加確認 |
| P18 | [Before You Say It](before_you_say_it.md) | UIST 2026、本文に会議・DOI記載 | 対話からの条件・例外付き規則、証拠更新、後続LLMへの利用との重なり | 中核・新規性 |
| P19 | [HumanLM](humanlm.md) | arXiv 2026、会議採択未確認 | 自然な発話と、利用者の内部状態に忠実な応答の区別 | 評価 |
| P20 | [MatrAIx](matraix.md) | arXiv 2026、会議採択未確認 | ペルソナ評価のモデル依存と人への一般化の限界 | 評価 |
| P21 | [Data-Driven Persona A/B](data_driven_persona_ab.md) | arXiv v2にEMNLP 2026 Industry採択記載、会議録未照合 | 実行動に基づく人物設定と、質問形式による評価の変化 | 評価 |
| P22 | [Semantic collapse](semantic_collapse.md) | Nature Machine Intelligence、2026-12-01 | 閉ループ対話での意味の収束と多様性の点検 | 評価 |
| P23 | [NSVIF](nsvif.md) | arXiv 2026、会議採択未確認 | 指示の制約化と遵守の検証、制約と好みの区別 | 方法・検証 |
| P24 | [Harness Engineering](harness_engineering.md) | Preprints.org v2、未査読 | 記憶・ツール・再試行等の比較条件の開示と統制 | 比較設計 |
| P25 | [Real-Time Group Dynamics](real_time_group_dynamics.md) | arXiv 2026、読んだ版をメモに記載 | 主観的な改善感と実際の成果・方向づけの区別 | 人評価 |
| P26 | [Where Does the Human End?](creative_agency.md) | arXiv 2026、会議採択未確認 | AIに委任する範囲と利用者の主導権 | 背景・人評価 |
| P27 | [AI Agents Push Humans Out of the Loop](ai_agents_human_loop.md) | arXiv v4にNeurIPS 2026 Position採択記載、会議録未照合 | 訂正負担の減少と有効な監督・意図適合の区別 | 補助 |
| P28 | [LLM-Paired Comparisons](llm_paired_comparisons.md) | Public Opinion Quarterly 90(3)、2026 | 自由記述の対比較による尺度化と不確実性 | 補助・測定 |
| P29 | [小西（2026）発話を尤度にした相手モデル](konishi_nl_opponent_modeling.md) | 修士論文（2026-01、未公刊・手元PDF） | 発話からの選好シグナル抽出、Luce の尤度による仮説の更新、推定の提案への利用。pw-dev-v0 の第一の参考 | 中核 |

旧候補の主7本＋評価3本＋発展5本に、構造化の位置付けを点検するP16・P17を加えた17本へ、添付から優先9本（P18〜P26）と補助2本（P27・P28）を追加した計28本。P12・P13を本会議採択論文の本数へ含めない。P17はACL Anthology掲載だがACL本会議ではなく、P21はIndustry Track、P27はPosition Paper Track。公開先・採択区分と内容上の近さを分けて扱う。

## 近接研究との比較

「確認できない」は、読んだ論文の中心的方法・評価として確認できないことを意味する。研究分野全体に存在しないという主張には使わない。

| 観点 | SPHERE | BenchPreS | PreferenceScene | 本研究（v14の距離証拠方式） |
|---|---|---|---|---|
| 主な課題 | 編集から空間規則を抽出し、別シーンへ利用 | 既知の選好を文脈に応じて適用・抑制 | 画像への反応から室内の属性planを更新 | 距離評価を証拠として保持し、後続案と誤転用を検証 |
| 取得する情報 | 終端配置、編集履歴、局所・大域文脈 | あらかじめ与えるプロフィール | 提示画像、自由文、満足度、履歴 | 明示的な距離評価、対象・参照、明言・確認による範囲 |
| 表現・更新 | 空間制約の記憶と検索方策、主にセッション後更新 | 文章プロフィールを条件とする生成の評価 | 属性ごとの推定値を各ターン更新 | 距離区間の仮説、根拠ID、失効・撤回・範囲 |
| 重なる点 | 空間選好、構造化、距離への接地、文脈、転用 | 適用と抑制を両方評価 | 明示的選好状態、逐次更新、自由文との比較 | これらの概念そのものは既存 |
| 本研究で検証したい違い | 個々の評価の根拠・期限を追う設計 | 記憶前の証拠形成から配置判断までの経路 | 距離証拠の範囲・失効・撤回と保守的な利用 | 方式上の差分候補。優位性は未確立 |

上表の本研究列はv14の距離証拠方式を示す。[次版v15-dev](../nextver_v15/README.md)では、操作目標・希望帯・受容の言明・相対的な希望等を意味別に保持し、同じ履歴・候補・選択LLMで状態入力の有無を比べる経路を追加した。希望帯は区間推定へ入れていない。現時点で適合改善の利益は確認されておらず、採用済みの有効方式とは扱わない。詳細と確認状態は[次版の設計](../next_version_design_2026-12-03.md)とv15-devの結果を優先する。

SPHEREにもnear/farを実距離へ対応させる処理がある。AMUにも一時的要求と再利用可能な情報の区別がある。これらを踏まえ、「3D×誤転用」や「数値×構造化」の組合せだけで独自性を説明しない。

2026-12-03追加の[Before You Say It](before_you_say_it.md)には、対話から条件・例外付き規則を作り、支持証拠・反証を更新して現在の文脈で適用する方法がある。全履歴・自由文要約との比較もあるため、「構造化した個人モデルを後続LLMに渡す」だけを本研究の差分にしない。操作目標と持続的な好みの意味、距離受容証拠の範囲・期限・撤回、後続配置の適合と誤転用を検証対象として具体化する。これらは差分候補であり、新規性や優位性が確定したという意味ではない。

追加の評価資料は役割を分ける。[HumanLM](humanlm.md)は利用者役の忠実性、[MatrAIx](matraix.md)はモデル依存、[Data-Driven Persona A/B](data_driven_persona_ab.md)は実行動に基づく設定、[semantic collapse](semantic_collapse.md)は閉ループでの多様性を点検する資料である。[Real-Time Group Dynamics](real_time_group_dynamics.md)は主観と成果の分離、[creative agency](creative_agency.md)と[human loop](ai_agents_human_loop.md)は委任と主導権を考える参考になる。いずれも、本研究の短い日本語3D配置対話への有効性・無効性を直接示したものではない。

## 論文から採用できることと検証が必要なこと

| 論点 | 文献から言えること | 本研究で残る確認 |
|---|---|---|
| 通常の編集から学ぶ | CIPHER・DROC等に先行例がある | どの発話から何の証拠を作れ、何を取りこぼすか |
| 相対的な訂正 | 比較として改善方向を使う方法がある | 「近づけて」を受容区間外の証拠へ変換せず使えるか |
| 選好の使い分け | BenchPreSで適用と抑制の両面の必要性が示される | 個体・課題・例外・未知範囲を正しく解釈できるか |
| 数値・構造化 | 数値制約や構造化メモリは近年も研究されている | 同じ情報を持つ文章方式に対する利益・費用はあるか |
| 更新・撤回 | メモリの更新は複数の既存方式にある | 証拠単位で失効・撤回したとき、推定と配置が整合するか |
| 模擬利用者 | 大規模な評価に使えるが、人とのずれがある | 数値真値の明言に依存せず、自然な訂正でも成立するか |

## 修論とスライドでの使い方

修論では、単に論文を順に要約するより、「選好の獲得」「空間編集と候補選択」「記憶の更新と適用範囲」「評価の妥当性」の4群で整理する。各群で既存の到達点を認めた後、本研究の問いと必要な比較へつなげる。

12/8の10分程度の報告では、28本を1本ずつ紹介しない。既存の構成案は、主たる関連研究に2枚を割き、SPHEREとBenchPreSを本文、CIPHER・Comparative Language Feedbackを設計の根拠とするもの。今回追加したBefore You Say Itとの重なりは、関連研究と新規性の説明を見直す際の優先確認事項とする。PreferenceSceneとAMUも近接する設計があることを補足する。各論文メモには、スライド用の要点と、引用時に区別すべき評価条件・限界を記載した。今回の追加だけで発表資料や研究仕様を変更したことにはしない。

現状での主張の上限と研究概要は[research_summary.md](../../presentations/2026-12-08/research_summary.md)、各スライドの本文・図・話す内容は[outline.md](../../presentations/2026-12-08/outline.md)を参照する。
