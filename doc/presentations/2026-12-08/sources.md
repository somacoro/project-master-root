# 文献と実験結果の参照先

確認日: 2026-12-02。[outline.md](outline.md)のP番号は論文、E番号は自分の研究の記録。文献の実証結果と本研究への活用案を分ける。各論文の詳しい方法・条件・限界は論文別メモを参照する。

## 文献

| ID | 書誌と一次資料 | 要約・主な参照箇所 |
|---|---|---|
| P01 | Gao et al. **Aligning LLM Agents by Learning Latent Preference from User Edits. NeurIPS 2024 Main.** [公式](https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html) | [CIPHER](../../research/related_work/cipher.md)。方法§2〜3、人評価§4.4 |
| P02 | Zha et al. **Distilling and Retrieving Generalizable Knowledge for Robot Manipulation via Language Corrections. ICRA 2024.** [著者プロジェクト](https://sites.google.com/stanford.edu/droc)、[本文v2](https://arxiv.org/html/2311.10678v2) | [DROC](../../research/related_work/droc.md)。方法§III |
| P03 | Yang et al. **Trajectory Improvement and Reward Learning from Comparative Language Feedback. CoRL 2024 / PMLR 270, 2025.** [公式](https://proceedings.mlr.press/v270/yang25e.html) | [比較言語フィードバック](../../research/related_work/comparative_language_feedback.md)。方法§4.2。会議年と出版年を区別 |
| P04 | Yoon et al. **BenchPreS: A Benchmark for Context-Aware Personalized Preference Selectivity of Persistent-Memory LLMs. EMNLP 2026 Main.** [公式](https://aclanthology.org/2026.emnlp-main.1040/)、[本文v3](https://arxiv.org/html/2603.16557v3) | [BenchPreS](../../research/related_work/benchpres.md)。課題・指標§3、結果と限界§4〜6 |
| P05 | Lee et al. **SPHERE: Adaptive VR Indoor Scene Generation via LLM-Enhanced Spatial Preference Learning and Human-in-the-Loop RL. ISMAR 2026 / TVCG.** [公式プログラム](https://www.ieeeismar.net/2026/papers/)、[本文v1](https://arxiv.org/html/2610.02023v1) | [SPHERE](../../research/related_work/sphere.md)。PDF§3.2〜3.3＝HTML§2.2〜2.3。限界PDF§8＝HTML§7 |
| P06 | Niwa et al. **Cooperative Design Optimization through Natural Language Interaction. UIST 2025.** [公式採択一覧](https://uist.acm.org/2025/papers/)、[本文v1](https://arxiv.org/html/2508.16077v1) | [最適化](../../research/related_work/cooperative_design_optimization.md)。方法§4.2〜4.3、比較§6.3 |
| P07 | Zheng et al. **EditRoom: LLM-parameterized Graph Diffusion for Composable 3D Room Layout Editing. ICLR 2025.** [公式](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d807e7678ba3afd3a904f4af52819e77-Abstract-Conference.html) | [EditRoom](../../research/related_work/editroom.md)。方法§3、評価§5 |
| P08 | Zhao et al. **Do LLMs Recognize Your Preferences? Evaluating Personalized Preference Following in LLMs. ICLR 2025.** [公式](https://proceedings.iclr.cc/paper_files/paper/2025/hash/28a46044775d97a4efcbcf14e7f13209-Abstract-Conference.html) | [PrefEval](../../research/related_work/prefeval.md)。明示・暗黙の発話、保持・利用の評価 |
| P09 | Wu et al. **LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory. ICLR 2025.** [公式](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d813d324dbf0598bbdc9c8e79740ed01-Abstract-Conference.html) | [LongMemEval](../../research/related_work/longmemeval.md)。更新・時間・保留、索引化・検索・読取 |
| P10 | Seshadri et al. **Lost in Simulation: LLM-Simulated Users are Unreliable Proxies for Human Users in Agentic Evaluations. ACL 2026 Long Papers.** [公式PDF](https://aclanthology.org/2026.acl-long.2192.pdf) | [模擬利用者](../../research/related_work/lost_in_simulation.md)。小売課題における人との比較 |
| P11 | Lee et al. **Flexible Language-Guided Representation Editing for Adaptive Robot Behavior. CoRL 2026.** [著者による会議掲載](https://mit-clear-lab.github.io/FLEX/)、[本文v1](https://arxiv.org/html/2610.28893v1) | [FLEX](../../research/related_work/flex.md)。Add/Generalize/Mask、限界§6 |
| P12 | Liang et al. **Learning Personalized Agents from Human Feedback. arXiv:2602.16173, 2026.** [本文v1](https://arxiv.org/html/2602.16173v1) | [PAHF](../../research/related_work/pahf.md)。確認と訂正からのメモリ更新。会議採択未確認 |
| P13 | Noh et al. **PreferenceScene: Personalized Indoor Scene Synthesis from Feedback. arXiv:2611.32099v1, 2026-11-24.** [本文と補遺](https://arxiv.org/html/2611.32099v1) | [PreferenceScene](../../research/related_work/preferencescene.md)。方法§4、自由文比較E.15、人評価F。会議採択未確認 |
| P14 | Jin et al. **Behavior-Aware Anthropometric Scene Generation for Human-Usable 3D Layouts. CHI 2026.** [DOI](https://doi.org/10.1145/3772318.3790341)、[本文v1](https://arxiv.org/html/2603.02662v1) | [身体・行動に基づく配置](../../research/related_work/behavior_aware_scene_generation.md)。距離制約§3.2、人評価§4〜7 |
| P15 | Zhen et al. **3D-Layout-R1: Structured Reasoning for Language-Instructed Spatial Editing. ECCV 2026 Poster.** [公式採択一覧](https://eccv.ecva.net/Conferences/2026/AcceptedPapers)、[本文v1](https://arxiv.org/html/2603.22279v1) | [3D-Layout-R1](../../research/related_work/three_d_layout_r1.md)。距離指定の課題§3.2、学習§3.3 |
| P16 | Xu et al. **A-Mem: Agentic Memory for LLM Agents. NeurIPS 2025 Main.** [公式](https://proceedings.neurips.cc/paper_files/paper/2025/hash/19909c36f51abc4856b4560aff3d36d6-Abstract-Conference.html) | [A-Mem](../../research/related_work/a_mem.md)。ノート属性と更新§3.1〜3.4 |
| P17 | Hwang and Diao. **AMU: Admission and Memory Update for Personalized Conversations —Structured Memory with SLM Guided Control. NORA 2026 Workshop.** [公式](https://aclanthology.org/2026.nora-1.1/)、[本文](https://aclanthology.org/2026.nora-1.1.pdf) | [AMU](../../research/related_work/amu.md)。方法§3、制御評価§4。ACL本会議ではない |

## 自分の研究の記録

| ID | 記録 | 参照する内容 |
|---|---|---|
| E01 | [距離選好仕様](../../research/distance_preference_spec_2026-11-28.md) | 評価語と実距離、区間仮定、範囲、要求系列、撤回 |
| E02 | [現在の状態](../../14_current_status_2026-12-02.md) | §4〜5の実装限界、§9の最新結果。古い節の未実行記述は§9で更新 |
| E03 | [C2結果と診断](../../research/distance_v1/c2_results_2026-12-02.md) | 停止理由§1、対応ブロック§3.2、形成失敗§4、次版提案§6 |
| E04 | [集計JSON](../../research/distance_v1/dist-C2-t0/report_v3/report.json) | `complete=false`、完了50・技術的失敗1・未実行21、条件ごとの予定全体の集計 |
| E05 | [診断CSV](../../research/distance_v1/dist-C2-t0/failure_diag_v1/opportunity_stages.csv) | 図の対応ブロック21機会を再計数する元データ |
| E06 | [追加診断JSON](../../research/distance_v1/dist-C2-t0/failure_diag_v1/extra/summary.json) | S再採点11件の再現、片側7・両側だが広い2・成功2、数値範囲発話の粗い自動判定 |
| E07 | [距離方式の結果README](../../research/distance_v1/README.md) | §3・§7.1の数理の制約、§7.4の独立v1.1数理評価。§10に実LLM追記 |
| E08 | [v1.1数理評価の事前登録](../../research/distance_v1/prereg_math_v11_2026-12-01.md) | seed505、構造化模擬利用者、比較・判定の定義 |
| E09 | [人実験v2の準備](../../human_study_v2/README.md)、[手順](../../human_study_v2/protocol.md) | 約10名・20分・2条件の草案、自然な発話、手続きと未決事項 |
| E10 | [旧版の場面画像](../../screenshots/oblique_1_preview.png) | 場面を示す参考。現行版・撮影日時・実機確認の証拠としない |
| E11 | [distance_pref.py](../../../python-backend/plaza_backend/distance_pref.py) | `derive`・`cost`。証拠不足時は平均にせずcertain_violation_only/unusedとなる処理 |
| E12 | [旧方式Dの結果](../../research/D_results_2026-11-26.md)、[旧ログ診断](../../research/failure_diagnosis_2026-12-02/README.md) | 必要な場合にだけ旧方式と設計要件の説明へ使用。新方式と合算しない |

## 数字と分母の確認表

| 発表に使う数字 | 対象・分母 | 根拠と制限 |
|---|---|---|
| C1 15/16、重大誤り0 | 発話の照合16件 | E03§1。全ての解釈能力を保証する値ではない |
| C2 50/72 | 予定対話72、完了50、技術的失敗1、未実行21 | E03§1・E04。C3は呼び出し0で未実行 |
| N2、S2、H16、M11 / 各21 | R1〜R4×3配置、区間あり機会21／条件 | E03§3.2・E05。対応ブロックによる記述で、発話・履歴は条件ごとに異なる |
| H17/33 | 予定全体の区間あり33機会 | E03§3.1・E04。21機会の図へ混ぜない。未実行が残るため判定なし |
| 推定・選択9機会中、片側7 | 診断全体のS、再採点対象の失敗9 | E03§4.3・E06。対応21機会に限定した9件ではない |
| 数値範囲言明後 H14/14、S0/12 | 各条件で別の発話を経た機会 | E03§4.4。厳密な対応比較や一般的優位を示さない |
| 数理 H1 +0.592、H2a +0.212、H3 0.000 | v1.1 seed505、構造化模擬利用者2,200系列 | E07§7.4。受容率差。本人の人実験ではない |
| Sの規則違反0・意味上誤転用0、取りこぼし3 | C2で観測した内部監査・評価ラベルの範囲 | E03§3.1・§4.7。H/Mは内部監査不可。ゼロ保証や有効性を意味しない |

## 素材と作成履歴

図とキャプションは[assets/README.md](assets/README.md)、集計図の元データ・ハッシュは[c2_paired_success_data.json](assets/c2_paired_success_data.json)。方式図と範囲例は本資料の説明用に作成した概念図であり、論文図の転載でも実験結果でもない。

添付のやり取りは検証対象として扱い、事実の一次資料にはしない。[検証結果](../../research/related_work/conversation_review.md)に主張ごとの判定を残した。添付文で引用されたPDFは提供されていないため参照していない。

この資料作成ではLLM評価、募集、人実験、予算・上限変更を実行していない。各論文の主張を本研究への仮説へ移す場合は、「本研究への提案」と記す。
