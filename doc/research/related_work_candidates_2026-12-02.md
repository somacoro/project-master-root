# 自然言語による空間編集と選好学習の関連研究候補

> 初回の候補選定記録。論文別の再確認、追加研究、添付対話の検証を反映した資料は[related_work/README.md](related_work/README.md)、発表準備は[2026-12-08/](../presentations/2026-12-08/README.md)を参照する。以下の当初の整理は履歴として残す。

調査日: 2026-12-02。12/8 の報告に向けた候補選定。**詳しく紹介する主候補は7本**とし、評価設計に役立つ3本、今後の発展に役立つ5本を追加する。2024〜2026年の主要会議の本会議論文を中心に選んだ。プレプリントは区別して記載する。

最初に読むなら、**CIPHER、Comparative Language Feedback、BenchPreS、SPHERE**の4本を推奨する。順に「訂正から何を記憶するか」「相対的な訂正をどう学習するか」「どこまで適用するか」「空間編集で既にどこまで実現されているか」を押さえられる。以下の「活用案」は本研究への提案であり、各論文の実証結果とは区別する。

## 本研究の現在地と選定の観点

研究の中心は、**利用者の通常の指示・訂正から選好を学び、後続の曖昧な配置依頼に対する判断を改善すること**。現在はベンチと特定の木の距離1種類・単一物体の移動に限定し、受容区間、対象・課題・一般・例外の適用範囲、要求系列、証拠の失効・撤回を扱っている。

研究理解の根拠は、[現在の状態](../14_current_status_2026-12-02.md)、[距離選好研究の引き継ぎ](../13_distance_preference_handoff_2026-11-28.md)、[C2の結果と失敗診断](distance_v1/c2_results_2026-12-02.md)、[次の変更の検討](next_change_2026-12-02.md)、[序論草稿](../thesis_draft/ch1_introduction.md)、[12/8報告草稿](../presentations/2026-12-08_progress.md)。古い「未評価」の記述より、12/2夜の結果を優先した。

直近の課題は次のとおり。

- 実LLM評価は C2 が50/72対話で途中停止し、C3は未実行。方式の優劣について事前登録の判定はない。
- 観測範囲では、利用者役が「3〜4mくらい」と述べても、現行Sはその数値範囲を選好の証拠にしないため、後続案を改善できなかった。まず**証拠から状態を作る部分**が課題。
- 「もう少し近づけて」は、現在の距離が受容不能という意味とは限らない。相対的な改善要求と、受容境界の証拠を区別する必要がある。
- 現行Sは数式で候補を選び、H・MはLLMが選ぶ。S対H・Mでは、構造化状態の効果と選択方法の効果が混ざる。
- ペルソナが評価用の距離区間をそのまま発話する場合が多い。数値を読める方式の成績と、普通の訂正から好みを学ぶ能力を分けて評価する必要がある。

このため、3D生成・編集の近さだけでなく、①訂正からの選好形成、②文脈と適用範囲、③後続提案への利用、④評価の切り分け、の観点で選んだ。

## 主候補7本

| 候補 | 会議・年 | 概要 | 選出理由と主な用途 |
|---|---|---|---|
| CIPHER / PRELUDE | NeurIPS 2024 Main | 利用者の編集から文脈付き選好を文章として推定・検索 | 通常の訂正を後続の判断へ残す方法、記憶方式の比較 |
| DROC | ICRA 2024 | 言語訂正から再利用可能な操作知識を抽出・検索 | 訂正への対応と、何を記憶するかの分離 |
| Comparative Language Feedback | CoRL 2024、論文集2025 | 相対的な言語訂正を軌跡改善と報酬学習に利用 | 「近づけて」を受容区間外と決めつけずに学ぶ方向 |
| BenchPreS | EMNLP 2026 Main | 記憶した選好の適用・抑制を別々に評価 | 適切転用と誤転用を同時に測る設計 |
| SPHERE | ISMAR 2026、TVCG掲載 | VR編集から階層的な空間選好を記憶して次の生成に利用 | 最も近い空間選好研究との位置付け |
| Cooperative Design Optimization | UIST 2025 | ベイズ最適化の候補を自然言語要求に基づいてLLMが選択 | 候補生成・候補選択の分離、状態付きLLM比較 |
| EditRoom | ICLR 2025 | 自然言語指示を分解しシーングラフと拡散モデルで配置編集 | 3D編集の研究動向、指示実行と選好学習の区別 |

### CIPHERとPRELUDE

**Ge Gao, Alexey Taymanov, Eduardo Salinas, Paul Mineiro, Dipendra Misra. Aligning LLM Agents by Learning Latent Preference from User Edits. NeurIPS 2024, Main Conference Track.**

**概要**: PRELUDEは、利用者が出力を書き直した履歴から選好の記述を推定し、後続の生成を個人に合わせる枠組み。CIPHERは、その選好を文脈とともに保存し、似た文脈から検索・統合してLLMへ渡す。LLMの追加訓練なしで利用できる。要約とメール作成をGPT-4の模擬利用者で評価し、比較方式より編集コストを抑えた。

**選出理由**: 「普通に使う過程で生じた編集から学び、後続の出力を改善する」という中心目的が近い。訂正から記憶を作ることや、文脈付き選好をLLMへ渡すことは、既存研究として押さえる必要がある。

**活用案**: 現行Mを説明する際の関連研究とし、将来は「履歴」「文脈付き文章メモリ」「範囲付き構造化状態」を比較する。同じ選択LLM・候補集合・履歴を使い、追加する状態表現の違いを調べる。現行Mはこの論文を完全再現したものとは呼ばない。

**本研究との差**: 対象は文章編集で、受容距離の区間、物体・課題ごとの失効、要求系列の重複抑制を本研究と同じ形で検証したものではない。模擬利用者での成績を人への有効性に読み替えない。

一次資料: [公式会議録](https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html)、[論文本文](https://proceedings.nips.cc/paper_files/paper/2024/file/f75744612447126da06767daecce1a84-Paper-Conference.pdf)。特に§2〜3。

### DROC

**Lihan Zha, Yuchen Cui, Li-Heng Lin, Minae Kwon, Montserrat Gonzalez Arenas, Andy Zeng, Fei Xia, Dorsa Sadigh. Distilling and Retrieving Generalizable Knowledge for Robot Manipulation via Language Corrections. ICRA 2024.**

**概要**: ロボットが連続した自然言語訂正に応答し、その系列から再利用可能な知識を抽出する。後続の新しい物体や課題では、文章・視覚の類似性から関連する知識を検索して利用する。訂正へのその場の対応、知識の抽出、後続課題での検索を分けた構成。

**選出理由**: 「訂正を実行して終わり」にせず、後の判断に利用するという点で直接近い。指示への応答と、記憶すべき内容の判断を分離する先行例になる。

**活用案**: 本研究の経路を「実行する内容／記憶する根拠／今回適用する根拠」に分けて説明する。文章メモリを使う比較を作る際には、どの訂正を抽出し、何を検索キーにするかを明記する。

**本研究との差**: 主に操作の成功に向けた知識の再利用であり、個人的な受容区間と、一時的な指示・例外を区別することを中心とした評価ではない。訂正の記憶や転用そのものを新規性としない。

一次資料: [著者プロジェクト](https://sites.google.com/stanford.edu/droc)、[論文本文](https://arxiv.org/html/2311.10678v2)、[著者による会議掲載記録](https://yuchencui.cc/publications)。特に§III。

### Comparative Language Feedback

**Zhaojing Yang, Miru Jun, Jeremy Tien, Stuart Russell, Anca Dragan, Erdem Bıyık. Trajectory Improvement and Reward Learning from Comparative Language Feedback. CoRL 2024.** 論文集はPMLR 270、2025年出版。

**概要**: 軌跡の違いと言語による相対的な訂正を共通の潜在空間へ対応付ける。言語が示す変化の方向で軌跡を改善し、その改善軌跡と元の軌跡の比較から選好を表す報酬を学ぶ。

**選出理由**: 現在の未解決点である「もう少し近づけて」の扱いに最も役立つ。相対的に良くなる方向は、現在の状態が受容不能であるという断定とは別の情報として扱える。

**活用案**: 明示的な距離評価による境界証拠と、方向だけの改善要求を別種として保持する方法を検討する。方向だけの訂正から直ちに `U < 現距離` を作る代わりに、文脈付きの相対効用の情報として使う条件を比較する。潜在モデル全体の再実装を短期の前提にはしない。

**本研究との差**: ロボット軌跡の表現を事前に学習する方式。距離の受容区間や、対象・課題・例外の適用範囲と同じ定式化ではない。論文の方法を挙げるだけで、本研究の通常の訂正が安定した選好を示すと仮定してはいけない。

一次資料: [公式会議録](https://proceedings.mlr.press/v270/yang25e.html)、[著者公開本文](https://liralab.usc.edu/comparative-language-feedback/static/pdfs/paper.pdf)。特に§4.2。会議年と論文集出版年を混同しない。

### BenchPreS

**Sangyeon Yoon et al. BenchPreS: A Benchmark for Context-Aware Personalized Preference Selectivity of Persistent-Memory LLMs. EMNLP 2026, Main Conference.**

**概要**: 記憶した選好を、第三者への文章作成で適用すべきか、抑制すべきかを評価するベンチマーク。適切適用率AARと誤適用率MRを別に測る。選好を強く守るモデルでも、場面に合わない選好まで使ってしまう問題を示す。

**選出理由**: 本研究の「好みを覚える」だけでなく「どの物体・課題へ使ってよいか」という問いに近い。2026年の本会議論文として、現在の適用範囲研究の位置付けに有用。

**活用案**: 同じ距離選好を使い、別ベンチ、別課題、点検時の例外、失効後だけを変えた対になる課題を作る。適切な場面への転用率と、意味上の誤転用率を両方出す。何も学ばない方式が「誤転用ゼロ」だけで高評価にならないよう、取りこぼしも併記する。

**本研究との差**: 社会的・制度的な文脈に応じた文章表現の抑制が対象。距離区間の推定や、訂正系列からの状態形成を実証したものではない。

一次資料: [公式会議録](https://aclanthology.org/2026.emnlp-main.1040/)、[論文本文](https://arxiv.org/html/2603.16557v2)。特に§3〜4。

### SPHERE

**Hyeonmin Lee, Zheng Wei, Kyungmin Kwon, Jumin Seo, Jiwon Park, Hayoung Oh. SPHERE: Adaptive VR Indoor Scene Generation via LLM-Enhanced Spatial Preference Learning and Human-in-the-Loop RL. ISMAR 2026.** arXivの書誌にはTVCG 2026掲載と関連DOIの記載がある。

**概要**: VRでの音声・コントローラ編集から、物体・領域内・領域間の階層的な空間選好を記憶する。最終配置と編集履歴を使い、後続のシーン生成へ反映する。人を対象とした評価とアブレーションを報告している。記憶の更新はセッション終了後に行う設計。

**選出理由**: 空間編集、利用者固有の選好、後続シーンへの適用を組み合わせており、最も直接的な比較先の一つ。既存docではarXivを参照していたが、今回はISMAR 2026の公式プログラム掲載も確認できた。

**活用案**: 生の物体座標の記憶と、距離関係などの抽象的な制約の記憶の違いを整理する。課題後の完成配置から抽出する方式に対し、本研究では個々の評価発話の根拠、範囲、撤回をどのように追えるかを比較する。

**本研究との差**: セッション終了後の抽出・階層化・検索方策の更新が中心。本研究は提示案への評価を逐次保持する。ただし更新時点の違いだけで新規性や優位性は確定しない。SPHEREもセッション内適応を今後の課題として扱う。

一次資料: [ISMAR 2026公式プログラム](https://www.ieeeismar.net/2026/papers/)、[論文本文](https://arxiv.org/html/2610.02023v1)、[TVCGの書誌情報](https://arxiv.org/abs/2610.02023)。特に§2.2、§7.2。関連DOIは10.1109/TVCG.2026.3747459。

### Cooperative Design Optimization

**Ryogo Niwa, Shigeo Yoshida, Yuki Koyama, Yoshitaka Ushiku. Cooperative Design Optimization through Natural Language Interaction. UIST 2025.** DOI: 10.1145/3746059.3747789。

**概要**: 多目的ベイズ最適化で候補を作り、LLMが自然言語要求、候補の予測値、評価履歴を読んで候補を選び、理由を説明する。Webアプリの設計最適化を対象とし、自然言語と数値最適化を組み合わせる。

**選出理由**: 候補生成と、利用者の意図を反映したLLMによる選択を分ける構成が、本研究の候補配置選択に近い。自然言語を介した最適化の既存研究として紹介しやすい。

**活用案**: 同じ候補集合・同じLLMに「履歴のみ」「履歴＋選好状態」を与える比較を検討する際の参考にする。候補に良い配置が含まれない場合と、含まれるが選べない場合を分けて診断する。

**本研究との差**: 通常の訂正から、物体・課題に応じて失効する個人選好を形成する研究として紹介しない。Study 2では明示的制約GUIとの最適化性能に有意差がなく、自然言語条件の負荷と主体感も同じ方向の結果ではない。自然言語が常に優れるとまとめない。

一次資料: [UIST 2025公式採択一覧](https://uist.acm.org/2025/papers/)、[論文本文](https://arxiv.org/html/2508.16077v1)。特に§4.2〜4.3、§6.3、§8.1。

### EditRoom

**Kaizhi Zheng et al. EditRoom: LLM-parameterized Graph Diffusion for Composable 3D Room Layout Editing. ICLR 2025.**

**概要**: LLMが自然言語の要求を編集操作へ分解し、シーングラフに対する拡散モデルで3D室内配置を編集する。移動・回転・拡縮・置換・追加・削除の6操作を扱う。

**選出理由**: 自然言語による3D配置編集という応用が直接近い。距離1種類に限定した本研究の検証範囲を、一般的な空間編集の研究動向の中に位置付けられる。

**活用案**: 操作の解釈、対象・参照の同定、編集後の制約充足を分ける評価項目を参考にする。短期には背景・比較対象の説明に使い、生成モデルの再実装は優先しない。

**本研究との差**: 主題は与えられた編集要求の実行。過去の訂正から個人の受容区間と適用範囲を継続して学ぶこととは異なる。正解配置へのIoU等を、複数の配置が受容される本研究の主指標へそのまま流用しない。

一次資料: [ICLR 2025公式会議録](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d807e7678ba3afd3a904f4af52819e77-Abstract-Conference.html)、[論文本文](https://arxiv.org/html/2410.12836v1)。特に§3、§5。初期公開は2024年、会議は2025年。

## 直近の評価設計に役立つ追加候補3本

### PrefEval

**Siyan Zhao, Mingyi Hong, Yang Liu, Devamanyu Hazarika, Kaixiang Lin. Do LLMs Recognize Your Preferences? Evaluating Personalized Preference Following in LLMs. ICLR 2025.**

明示的な選好と、選択や会話から分かる暗黙の選好について、推定・記憶・後続応答への反映を評価する。現状のように選好が編集指示の中に現れる問題を整理するのに向く。

**活用案**: 「普段は3〜4mがよい」「今回は3〜4mに」「もう少し寄せて」「近すぎる」を別群にし、状態形成と後続選択を別に採点する。暗黙の選好が扱われていることだけを根拠に、本研究の通常の採否から距離選好を推定してよいとはしない。

一次資料: [公式会議録](https://proceedings.iclr.cc/paper_files/paper/2025/hash/28a46044775d97a4efcbcf14e7f13209-Abstract-Conference.html)、[論文本文](https://proceedings.iclr.cc/paper_files/paper/2025/file/28a46044775d97a4efcbcf14e7f13209-Paper-Conference.pdf)。

### LongMemEval

**Di Wu, Hongwei Wang, Wenhao Yu, Yuwei Zhang, Kai-Wei Chang, Dong Yu. LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory. ICLR 2025.**

会話記憶を、情報抽出、複数セッション推論、時間推論、知識更新、未知への保留に分けて評価する。記憶を保存できたことと、現在有効な記憶を取り出せたことを区別できる。

**活用案**: 正解の状態を与える診断条件を設け、改善できない原因が状態形成にあるのか、適用・選択にあるのかを調べる。また、失効した証拠を使わないことと、証拠がないときに保留することを独立して検査する。主に質問応答の評価であり、配置適合や修正負担の改善は別に測る。

一次資料: [公式会議録](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d813d324dbf0598bbdc9c8e79740ed01-Abstract-Conference.html)、[論文本文](https://proceedings.iclr.cc/paper_files/paper/2025/file/d813d324dbf0598bbdc9c8e79740ed01-Paper-Conference.pdf)。

### Lost in Simulation

**Preethi Seshadri, Samuel Cahyawijaya, Ayomide Odumakinde, Sameer Singh, Seraphina Goldfarb-Tarrant. Lost in Simulation: LLM-Simulated Users are Unreliable Proxies for Human Users in Agentic Evaluations. ACL 2026, Long Papers.**

小売のツール利用課題で人とLLM模擬利用者を比較し、成績の推定や会話・失敗パターンの違いを示す。現在のペルソナが評価用の数値区間を明言する問題を考える際に有用。

**活用案**: 数値区間を明言する型、概数だけの型、方向だけ訂正する型、評価語を使う型を事前に分ける。人の自然な訂正との照合も行い、模擬利用者の結果と人の結果を分けて示す。この論文は、空間編集で同じ偏りが起きることの直接の実証ではない。

一次資料: [公式会議録PDF](https://aclanthology.org/2026.acl-long.2192.pdf)、[論文本文HTML](https://arxiv.org/html/2601.17087v1)。関連する[SimulatorArena（EMNLP 2025 Main）](https://aclanthology.org/2025.emnlp-main.1786/)も、模擬利用者を人の対話と照合する評価の参考になる。

## 今後の発展に役立つ追加候補5本

### FLEX

**Audrey Lee, Nathaniel Dennler, Ilia Sucholutsky, Andreea Bobu. Flexible Language-Guided Representation Editing for Adaptive Robot Behavior. CoRL 2026.** 会議掲載は著者公式ページで確認。

言語訂正から特徴表現をAdd／Generalize／Maskで更新する。**多特徴化や適用対象の抽象度を見直す段階**に役立つ。一方、本文は個人的・反直感的な好みへの弱さや、特徴と重みを同時に述べる訂正への限界を示す。現在の距離1種類の研究を、直ちに特徴生成の研究へ広げる理由にはしない。

一次資料: [著者プロジェクト](https://mit-clear-lab.github.io/FLEX/)、[論文本文](https://arxiv.org/html/2610.28893v1)。特に§6。

### PAHF

**Kaiqu Liang et al. Learning Personalized Agents from Human Feedback. arXiv 2026.** この調査では正式な会議採択を確認できていないため、プレプリント枠。

実行前の確認、記憶を使った実行、実行後の訂正による更新を組み合わせる。身体操作と買い物の模擬利用者評価で、初期学習と好みの変化への適応を扱う。**確認への回答から得た証拠と、自発的な訂正から得た証拠の寄与を分ける**際の参考になる。質問を中心とする研究へ移行する推奨ではない。

一次資料: [論文本文](https://arxiv.org/html/2602.16173v1)、[書誌情報](https://arxiv.org/abs/2602.16173)。特に§3.2、§4.2。

### PreferenceScene

**Seongrae Noh, RyunHa Lee, HyeongYeop Kang. PreferenceScene: Personalized Indoor Scene Synthesis from Feedback. arXiv 2026、2026-11-24公開。** 会議採択を確認できていないため、プレプリント枠。

レンダリングした室内への自由文フィードバックと満足スコアから、属性ごとの選好推定を明示的な設計案として更新する。**空間を見て初めて表れる好みの逐次推定**という点で非常に近い。発話で触れられていない属性も推定して更新するため、根拠のある距離だけを扱う本研究とは一般化の姿勢が異なる。今後、推測による補完の利益と誤学習を比較する際の候補。

一次資料: [論文本文](https://arxiv.org/html/2611.32099v1)、[書誌情報](https://arxiv.org/abs/2611.32099)。特に§3〜4、§5。

### Behavior-Aware Anthropometric Scene Generation

**Semin Jin, Donghyuk Kim, Jeongmin Ryu, Kyung Hoon Hyun. Behavior-Aware Anthropometric Scene Generation for Human-Usable 3D Layouts. CHI 2026.**

人の行動と身体寸法を、操作・通行に必要な空間の制約へ変換する。**距離以外の配置基準、着座空間や歩行経路へ広げる段階**で役立つ。本人の主観的な好みと、人が利用するために必要な空間条件を区別できる。身体寸法への適合を、訂正からの選好学習と同じものとして紹介しない。

一次資料: [ACM掲載ページ](https://doi.org/10.1145/3772318.3790341)、[著者プロジェクト](https://kindohyoku.github.io/BehaviorAware/)、[論文](https://arxiv.org/abs/2603.02662)。

### 3D-Layout-R1

**Haoyu Zhen et al. 3D-Layout-R1: Structured Reasoning for Language-Instructed Spatial Editing. ECCV 2026、Poster.**

自然言語指示に対し、シーングラフへの段階的な編集推論を学ぶ。教師あり学習と強化学習を組み合わせ、衝突や配置一致などを評価する。**LLMへ構造化した幾何状態を渡す将来の設計**に役立つ。個人選好の形成・記憶は主題ではなく、幾何的正解への一致と受容される配置の集合を区別して読む。

一次資料: [ECCV 2026公式採択一覧](https://eccv.ecva.net/Conferences/2026/AcceptedPapers)、[論文本文](https://arxiv.org/html/2603.22279v1)。特に§3.2〜3.3。

## 研究を進めるために取り入れたい点

次の順で取り入れると、現在の診断から離れずに関連研究を実装・評価へ結び付けられる。方式や比較条件の採用を決定するものではない。

| 優先 | 検討すること | 参考研究 | 本研究で確かめること |
|---|---|---|---|
| 1 | 発話を、数値範囲・明示評価・相対訂正・一時指示に分ける | CIPHER、PrefEval、Comparative Language Feedback | どの発話から何の証拠が作られ、どこで取りこぼすか |
| 2 | 適用すべき課題と、使ってはいけない課題を対にする | BenchPreS | 適切転用を保ちつつ、対象・課題・例外の誤転用を抑えられるか |
| 3 | 同じLLM選択器に対する状態入力の効果を調べる | CIPHER、Cooperative Design Optimization、LongMemEval | 履歴だけに比べて状態を渡すこと自体に利益があるか |
| 4 | 模擬利用者の話し方への依存を調べる | Lost in Simulation、SimulatorArena | 数値を言う利用者だけで成立する改善ではないか |
| 5 | 距離以外の関係や、抽象度の異なる空間記憶へ広げる | SPHERE、FLEX、CHI 2026の配置研究 | 制約と選好を区別したまま、複数特徴でも誤学習を抑えられるか |

**直近で特に注意する点**: 数値範囲の取り込みを改善しても、その数値が「今回の目標」なのか「普段の好み」なのかという問題は残る。また、相対的な改善要求は区間内でも生じ得る。これらを同じ種類の境界証拠として扱うと、現在の問題を別の誤学習へ置き換えてしまう可能性がある。

状態入力の寄与を調べるなら、同一の候補選択LLM・同一の履歴・同一候補・同じ生成設定に対して、状態を与えるかだけを変える。さらに、正解の状態を与える診断は「形成できれば使えるか」を調べるためのもので、実際に状態を形成する方式の成績と混ぜない。

## 12月8日の報告での紹介順

関連研究の紹介に8枚程度を使える場合の構成案。短い進捗報告なら、2と3、4と5をそれぞれ統合し、詳細は補足へ回す。

| 順番 | 主題 | 紹介する研究 | 伝える点 |
|---|---|---|---|
| 1 | 関連研究の全体像 | 主候補の対応表 | 指示の実行、選好の形成、記憶と適用、評価を分ける |
| 2 | 自然言語で空間や設計候補を編集する | EditRoom、Cooperative Design Optimization | 指示の実行・候補選択は既に研究されている |
| 3 | 編集・訂正から後続の判断を改善する | CIPHER、DROC | 訂正を記憶して再利用すること自体も既存 |
| 4 | 相対的な訂正の学習 | Comparative Language Feedback | 改善方向と受容境界は異なる |
| 5 | 記憶した好みを使う場面の判断 | BenchPreS | 適切転用と誤転用を両方測る |
| 6 | 空間選好を記憶する最も近い研究 | SPHERE。補足にPreferenceScene | 空間選好の記憶も既存。更新単位・根拠・範囲の違いを示す |
| 7 | 評価の設計 | PrefEval、LongMemEval、Lost in Simulation | 状態形成・利用・模擬利用者の偏りを切り分ける |
| 8 | 本研究で検証すること | 先行研究との比較 | 距離の証拠、適用範囲、要求系列が後続案と誤転用に与える寄与を検証する |

各論文の紹介は、**解く問題 → 方法 → 論文の評価で分かったこと → 本研究との共通点・違い → 取り入れる検証**の順にそろえる。論文の図を使う場合は図番号と出典を添える。自分で描く比較図では、本研究への活用案と論文の方法を区別する。

## 優先度を下げた研究

- **LaMP（ACL 2024）**: 関連プロフィールを検索して個人化する基礎として有用。ただし、今回の訂正・範囲・誤転用にはCIPHER、PrefEval、BenchPreSの方が近い。[公式会議録](https://aclanthology.org/2024.acl-long.399/)
- **PersonaMem（COLM 2025）**: 選好変化や最新のプロフィールに基づく応答を扱う将来の候補。現在の形成失敗の診断にはLongMemEvalを優先する。[公式会議録](https://proceedings.colm.cc/paper_files/paper/2025/hash/b111aa30ab71255946b19b6bd4e68939-Abstract-Conference.html)
- **PrefDisco（ICLR 2026）**: 新しい利用者に質問して選好を知る評価として有用。現状では質問設計を主題にしないため、主候補には置かない。[公式会議録](https://proceedings.iclr.cc/paper_files/paper/2026/hash/82d50077a0e140b524a18f380c95d55a-Abstract-Conference.html)
- **LightMem（ICLR 2026）**: メモリの効率とコストを検討する段階で参考になる。直近は記憶量の増加よりも、状態を作れない原因を優先する。[公式会議録](https://proceedings.iclr.cc/paper_files/paper/2026/hash/a05b72653ec5b473732129829ae04195-Abstract-Conference.html)

## 位置付けの説明案

「自然言語による3D配置編集、編集からの選好推定、文脈付きメモリの検索は既に研究されている。本研究では、配置案への距離評価を根拠付きの状態として保持し、対象・課題・例外と要求系列を扱うことが、後続案への適合と誤転用の抑制にどう寄与するかを検証する。」

これは検証対象の説明であり、新規性の確定ではない。特に、状態を保持すること、区間を学ぶこと、質問すること、セッション内で更新することのいずれか一つだけを新規性の根拠にしない。要求系列についても、現在の数理実験ではH3が支持されていないため、効果を既に示したとは説明しない。
