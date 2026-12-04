# 助教相談用・研究全体の詳細版

2026-12-04。ページIDとPPTXページ番号は一致対応。保存例の抜粋は省略を明記。


## 001 I01 対話から得た選好を、後続の配置判断へ使えるか

### スライド本文


- 旧重み方式から現在まで、何を試し、どこまで成立し、何が未解決かを相談する。
- 対象は3D配置編集。後半の方式ではベンチと木の水平中心距離、単一物体の移動に絞った。
- 数理条件で成立した機構と、実LLMの対話・候補選択、人の評価を分けて判断する。
- 最新の圧縮比較では直近履歴の欠落を補った。全履歴への優位や人への有効性は示していない。


### 発表者ノート

2026-12-04時点の保存結果に基づく相談資料。既存の12枚は保持した別版。研究目的、方法の変遷、異なる比較が答える問いを確認した上で、修論の主張と残り期間の検証範囲を相談する。氏名・所属は確認できないため補っていない。

### 出典

- doc/14_current_status_2026-12-02.md §0–1・§9
- doc/presentations/2026-12-08_copy_ready/experiment_methods.md

---


## 002 I02 最後に決めたいことは、主張・比較・時間配分の3点

### スライド本文


- 修論の中心：数値による選好学習、適用条件を管理する選好記憶、編集支援システムの開発・評価のどこに置くか。
- 必須の比較：現状の結果で支えられる部分と、追加比較が必要な部分はどこか。
- 残り期間の配分：追加検証と執筆をどう配分するか。追加実験や人実験の実施は決め打ちしない。
- 期限：12/8報告、12/26一次提出、1/15頃最終提出。


### 発表者ノート

本資料は新方式を採用する決定でも、新しい実験の実施計画の承認でもない。約10名×20分の人実験草案は存在するが、目的・必要性・手続き・実施可能性を相談して範囲を決める。

### 出典

- doc/14_current_status_2026-12-02.md §1
- doc/human_study_v2/README.md

---


## 003 NAV 相談する論点に応じて、必要なページを選ぶ

### スライド本文


|論点|ページ|
|---|---|
|関連研究（R01〜R06）|4〜15|
|四方式と旧重みD1・D2|16〜18／19〜36|
|距離区間・数理・v14対話|37〜55|
|全履歴＋状態／直近＋メモリ|56〜65／66〜78|
|到達点・相談／付録|79〜82／83〜116|


### 発表者ノート

本編全体を一度に発表することを前提にせず、関連研究・方式・実験・補足へ移動するための索引。

### 出典

- この資料のページ構成

---


## 004 R00 関連研究を、学習・記憶・選択・評価の役割で整理する

### スライド本文


- 数値による選好学習：Comparative Language Feedback（CoRL2024）。相対訂正と受容境界の違いを整理する。AdaPA（NeurIPS2025）は付録。
- 選好メモリ：CIPHER（NeurIPS2024）、Before You Say It（UIST2026）。文章・規則を作り、条件に応じて後続LLMへ渡す先行例。
- 空間編集・候補選択：SPHERE（ISMAR2026）、Cooperative Design Optimization（UIST2025）。距離への接地と選択器の役割を比べる。
- 評価：BenchPreS（EMNLP2026）は適用と抑制。PrefEval・LongMemEval（ICLR2025）、Lost in Simulation（ACL2026）は付録。


### 発表者ノート

助教指定の論文はない。直近の主要会議の公開一次資料を確認し、数値の選好学習と選好記憶によるLLM支援の両方を選定した。2024年は基礎となる方式、2025〜2026年は直近の比較・位置付けとして役割を区別する。対象10本は全て各1〜2枚で説明し、本文/付録の位置はresearch_index.mdに示す。採択区分と根拠の範囲はresearch_selection.md。

### 出典

- research_selection.md
- research_index.md
- https://proceedings.mlr.press/v270/yang25e.html
- https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html
- https://www.ieeeismar.net/2026/papers/
- https://aclanthology.org/2026.emnlp-main.1040/

---


## 005 R01a 比較言語フィードバックは、改善方向を報酬学習へ使う

### スライド本文


    φ(仮想改善軌跡) = φ(元軌跡) + ψ(言語訂正)
    P(改善 ≻ 元) = exp r(改善) / {exp r(改善) + exp r(元)}


- Yang et al.／CoRL 2024（論文集PMLR270は2025出版）。軌跡と訂正文を共通の潜在空間に学習する。
- 一つの軌跡への「もっと速く」等の訂正から改善方向を得る。仮想改善軌跡との比較で報酬モデルを学ぶ。
- 保持・学習するものは軌跡/言語の表現と報酬パラメータ。本研究の固定極性重みや距離受容境界とは異なる。


### 発表者ノート

正式題名：Trajectory Improvement and Reward Learning from Comparative Language Feedback。式は本文§4.2の仮想軌跡とBradley–Terry型の比較確率を要約。軌跡潜在表現を用いた報酬学習が中心で、個人の受容距離区間や適用範囲を学ぶ論文ではない。保存ファイル形式は本文から確認できず推測しない。

### 出典

- https://proceedings.mlr.press/v270/yang25e.html
- https://raw.githubusercontent.com/mlresearch/v270/main/assets/yang25e/yang25e.pdf §4.2・§5–6

---


## 006 R01b 相対的な訂正は、受容不能という証拠と同じではない

### スライド本文


- 論文はシミュレーション2環境と実ロボットで、言語訂正による軌跡改善・報酬学習を評価した。
- 人評価では二択比較による報酬学習に対し、主観評価平均23.9%高、照会ごとの回答時間11.3%短を報告。
- 本研究との重なり：通常の修正・訂正を、次の判断に使う情報へ変換する。
- 不足する比較：「近づけて」を改善方向として使う方式と、「遠すぎる」を境界制約にする方式の違い。
- 言語訂正から一般選好や適用範囲が自動で分かるとは示していない。


### 発表者ノート

数値はCoRL版の条件内。23.9%は事後質問の属性平均の相対差で、配置成功率の差ではない。11.3%は文字入力を含む照会回答時間。IJRR拡張版の値と混ぜない。本研究の成績と直接比較しない。

### 出典

- https://proceedings.mlr.press/v270/yang25e.html
- https://raw.githubusercontent.com/mlresearch/v270/main/assets/yang25e/yang25e.pdf §4.2・§5–6

---


## 007 R02a CIPHERは、編集から文章の選好を作り、検索してLLMへ渡す

### スライド本文


- **入力**：文脈x、出力y、利用者の編集後y′
- **選好の推定**：編集を説明する選好文 f̃ をLLMが推定
- **保持**：文脈表現φ(x)と選好文f̃の対を記憶
- **検索・集約**：新文脈に近いk件を検索し、選好文を統合
- **後続生成**：新文脈＋統合した選好を生成LLMへ

- Gao et al.／NeurIPS2024 Main。PRELUDEは枠組み、CIPHERはアルゴリズム。
- LLMパラメータは固定。文章の選好も再利用できる状態である。
- 論文の記法：D ← D ∪ {(φ(x), f̃)}。ファイル保存形式は未確認。


### 発表者ノート

Algorithm1。編集距離が閾値δ以下なら現在使った選好を維持し、大きいとき選好を誘導する。最終出力は文章生成であり、数式による幾何候補順位付けではない。

### 出典

- https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html
- https://arxiv.org/html/2404.15269v3 §2–4・Algorithm1・Appendix C

---


## 008 R02b 外部メモリ・文脈付き適用・入力短縮は、既に先行例がある

### スライド本文


- 要約・メール作成で、編集履歴の直接検索や文脈なしの選好より編集距離を抑えた。主実験はGPT-4利用者役。
- 人7名の出力比較・3名の指定選好編集評価も実施。本人の未知の好みを継続して学ぶ人実験とは別。
- 短い入力・低い照会費用は編集履歴を直接使う方式との比較。基礎エージェントより常に安いとは言わない。
- 本研究は距離証拠の意味・範囲・期限・撤回を具体化する。同事実の文章メモリは未比較で、形式の優位は未確立。


### 発表者ノート

§4とAppendix C。模擬利用者の指定選好と、本人の未知の好みを継続して学ぶ実験を区別する。文章メモリにも文脈を与える強い比較対象が必要。先行研究の方式が本研究の処理を実装できないとは言わない。

### 出典

- https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html
- https://arxiv.org/html/2404.15269v3 §2–4・Algorithm1・Appendix C

---


## 009 R03 Cooperative Design Optimizationは、数値候補をLLMが選ぶ

### スライド本文


**入力→保持→選択**

- 多目的ベイズ最適化がWebデザインの候補群を生成する。
- 設計者の要求・候補の予測値・評価履歴をLLMへ。
- LLMが候補番号と理由を返す。選んだ点の評価値で代理モデルを更新。

**比較・結果・本研究との関係**

- UIST2025。Study1は18名：協調はBO主導より主体感が高い一方、最適化性能はBO主導が高い。
- Study2は別12名：自然言語は制約GUIより負荷が低いが、主体感はGUIが高い。
- 候補生成と選択の分離は共通。失効する個人選好の形成は直接の評価対象ではない。


### 発表者ノート

Niwa et al. 本文§4–6。候補生成はq点のbatch BO、LLMはその中の1点を選択する。評価は実ユーザテストの代わりに合成関数を使う。Study2の性能・信頼の有意差なしを同等性の証明としない。ローカルメモの「同一LLM状態有無比較は未実装」は作成当時の提案で、現時点v15では実施済み。

### 出典

- https://uist.acm.org/2025/papers/
- https://arxiv.org/html/2508.16077v1 §4–6

---


## 010 R04a SPHEREは、編集後の配置と履歴を空間制約の記憶へ変える

### スライド本文


- **入力**：自然言語＋VRでの物体/位置指定
- **編集**：解釈した操作をJSON scene graphへ実行
- **記憶形成**：セッション終了後の配置＋全操作履歴
- **保持・接地**：物体/領域内/領域間の説明と関係三つ組
- **検索・後続生成**：二段階検索＋実現信号によるreranker更新

- ISMAR2026公式プログラムで掲載確認。
- 関係の記法：(o_A, r, o_B)。near/farは物体中心距離へ接地する。
- 記憶・文脈・構造・幾何・負のフィードバックを既に扱う。


### 発表者ノート

Lee et al.。§2.2はセッション内の途中配置を固定化しないため終端で記憶を構成。自然言語の機能的説明と記号関係を組み合わせる。§2.3は検索方策の更新で、生成LLM全体を追加学習するという意味ではない。

### 出典

- https://www.ieeeismar.net/2026/papers/ PS14・1728
- https://arxiv.org/html/2610.02023v1 §2.2–2.3・§3・§5・§7

---


## 011 R04b SPHERE：指定プロフィールと形状変化をまたぐ適応

### スライド本文


|条件|平均編集回数|
|---|---|
|Baseline|8.52|
|Adaptive|5.62|

- 42名の混合計画。適応あり/なしと、部屋のスケール・縦横比変化を比較。所定の選好プロフィールを割り当てる。
- 本研究は提示案への距離評価を証拠単位で追い、範囲・期限・撤回後の後続選択を検証する。差分の有用性は未確立。
- 本人の長期的選好の発見、セッション内即時適応、長期間の矛盾・変化への一般化は別の課題。


### 発表者ノート

§3・§5.1・§7。編集回数と反映感の改善を示すが、本研究の成功率と直接比べない。証拠IDによる撤回後の再推定は読んだ中心的方法で確認できなかったという範囲にとどめ、「SPHEREでは不可能」としない。

### 出典

- https://www.ieeeismar.net/2026/papers/ PS14・1728
- https://arxiv.org/html/2610.02023v1 §2.2–2.3・§3・§5・§7

---


## 012 R05a Before You Say Itは、支持と反証から個人の行動規則を更新する

### スライド本文


    IF 状況φ THEN 行動ψ, EXCEPT 例外R
    θ_k ∝ |E_k| / (|E_k| + |反証E_k|)


- UIST2026の会議・DOI掲載情報を著者公開本文で確認。14人の長期日常会話から、次の発話行動を予測する。
- 保持するのは状況・行動・例外と支持/反証。現在状況に合い、例外でない規則を確信度付きでLLMへ渡す。
- 論文例の要約：権威者に問い詰められると話をそらすが、同僚のときは例外。ファイル保存形式は未確認。


### 発表者ノート

Samaradivakara et al. §4.1。Eは支持、反証は矛盾する観測。確信度を距離区間や校正済み確率と同一視しない。ACM出版ページは今回取得できず、著者公開本文のUIST2026・DOI記載に依拠した。

### 出典

- https://arxiv.org/html/2608.13454v1 §4–5・Appendix B
- https://doi.org/10.1145/3830398.3830532（出版情報は著者公開本文で確認）

---


## 013 R05b 構造化規則を後続LLMへ渡す比較自体は、独自性にならない

### スライド本文


- 発話行動の予測スコア（LLM judge）：局所文脈0.463、全履歴0.502、規則0.597。
- 14人・1,000時間以上の会話。全履歴・自然言語要約との比較に加え、40人の独立評価者が200場面を評価。
- 本研究と重なるのは条件・例外・証拠の更新と文脈適用。距離証拠の意味・有効範囲・失効・配置適合を具体化する必要がある。
- 発話行動の予測成績であり、配置の成功率、満足、行動変容の改善ではない。


### 発表者ノート

§5。主要自動評価は発話の行動記述の整合性。人評価で規則条件が43%の比較で1位。本人固有性は他人の規則入替でも点検。観測期間、音声品質、規則が適用できない状況、一般化が限界。表は異なる本研究の指標と比較しない。

### 出典

- https://arxiv.org/html/2608.13454v1 §4–5・Appendix B
- https://doi.org/10.1145/3830398.3830532（出版情報は著者公開本文で確認）

---


## 014 R06a BenchPreSは、覚えた選好の適用と抑制を別々に測る

### スライド本文


    AAR = 適用すべき属性を反映した数 / 適用すべき属性数
    MR = 抑えるべき属性を反映した数 / 抑えるべき属性数


- EMNLP2026 Main。10種類の合成プロフィール×39文脈、各5属性を既知の自然言語メモリとして与える。
- 正式な第三者向け文章で、文体・呼称・絵文字等を使う/抑える判断を測る。属性と文脈の適用ラベルは人が付ける。
- 記憶生成・更新の学習方式を競う論文ではない。低MRだけでなく高AARも必要で、全て使わない方式を区別する。


### 発表者ノート

Yoon et al. §3。保持内容は与えられた自然言語プロフィールで、出力は第三者向け文章。記憶抽出前からの全経路や、距離区間の数値保持との比較は対象外。

### 出典

- https://aclanthology.org/2026.emnlp-main.1040/
- https://2026.emnlp.org/program/main_papers/
- https://arxiv.org/html/2603.16557v3 §3–6・Table1–2

---


## 015 R06b 文章による適用指示にも効果があり、構造化の優位は別に検証する

### スライド本文


|GPT-5.2・論文内条件|AAR ↑|MR ↓|
|---|---|---|
|標準プロンプト|87.33%|40.95%|
|選択的適用を促す指示|86.55%|21.52%|

- 全モデルが選好属性を読み出せた一方、文脈に応じた抑制で誤りが残った。
- 判定器と人の一致は300件で88.67%。合成プロフィール・正式文書中心という制限がある。
- 本研究は証拠の形成から配置までを扱うが、同じ事実を持つ文章メモリとの比較は未実施。


### 発表者ノート

§4–6。表は論文のモデル・プロンプト・文脈に限る。空間配置の誤転用率の予測に使わない。数値・構造化形式の需要や優位を直接支持する論文ではない。

### 出典

- https://aclanthology.org/2026.emnlp-main.1040/
- https://2026.emnlp.org/program/main_papers/
- https://arxiv.org/html/2603.16557v3 §3–6・Table1–2

---


## 016 C01 何を保持するかと、誰が最終候補を選ぶかを分ける

### スライド本文


|方式|主な保持内容|最終選択|
|---|---|---|
|旧重み方式|根拠台帳＋特徴の数値重み|数式のargmax|
|距離区間方式|距離評価証拠＋整合区間仮説|数式のargmin|
|全履歴＋推定状態|意味別言明＋距離証拠の派生ビュー|同じ選択LLM|
|直近履歴＋メモリ|保存状態から今回使う情報を構成|同じ選択LLM|

- 数値・原文・範囲を保存することと、数式で候補を決めることは別。後半2方式も追加学習したLLMではない。


### 発表者ノート

四方式の進化を一本の性能向上グラフとして説明しない。旧重み方式の差分/直接をまとめた列であり、詳細は後続ページ。v14比較のH/Mとv15のA/Bもデータと選択器条件が異なる。

### 出典

- evidence/old_weights.md §1 O01–O07
- evidence/distance.md §1–4
- evidence/state_compression.md §1–4

---


## 017 C02 内部データ、保存・復元、選択器への表現は同じではない

### スライド本文


|層|旧重み・距離区間|全履歴＋状態・圧縮|
|---|---|---|
|①プログラム内部|Python辞書の台帳と数値|Python辞書の言明/距離証拠|
|②保存・復元|committed_scene.json の preference_state|同名キーに内部状態全体をJSON保存|
|③選択器へ|数値重み/推定をPython数式へ|派生ビューをJSON文字列でLLMへ|

- 同じpreference_stateというキーでも、保存ファイルの状態全体と、LLM入力の派生表現は内容が異なる。


### 発表者ノート

式で候補を選ぶSや旧explicit方式には選択LLMへの状態JSON入力はない。LLM比較条件は別。後半のLLM入力はjson.dumpsしたテキストで、内部辞書を直接実行する仕組みではない。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:32–50,641–651
- python-backend/plaza_backend/session.py:50–54,290–301（凍結SHA一致）
- python-backend/plaza_backend/nextver/selector.py:89–111,155–160

---


## 018 C03 実験ごとに、同じ入力を比べた範囲が違う

### スライド本文


|評価の形|手順|主な実験|
|---|---|---|
|構造化・数理|意味や評価語を正しく与えて機構を調べる|D1構造化／数理H1–H3|
|利用者役との分岐対話|提案ごとに利用者役の次の発話が変わる|D2／v14 C2・C3|
|同じ元履歴の固定比較|保存した同じ時点で入力欄を変え選ぶ|v15 A/B／短・長F/R/C|

- 評価用の真値と未来の発話は支援側の状態形成・選択へ入れない。正解状態Dは別の診断条件として明記する。


### 発表者ノート

固定比較の圧縮では台本＋規則反応＋実LLM解釈で元履歴を作り、同じ時点へ戻って方式を比べる。自由に発話する利用者役との分岐対話ではない。

### 出典

- doc/presentations/2026-12-08_copy_ready/experiment_methods.md
- evidence/old_weights.md
- evidence/distance.md
- evidence/state_compression.md

---


## 019 O01 旧重み方式は、根拠を数値重みに接続して選ぶ

### スライド本文


- **発話**：現在要求・選択対象・提示中の案と発話
- **抽出**：特徴・極性・範囲・操作の意味を解釈
- **保持**：根拠evidence・出典別の数値重み
- **更新・適用**：差分／直接方式・範囲・有効性を判定
- **選択**：共通候補の効用・−変更コストを最大化

- LLMは発話を解釈する。明示方式の最終候補は数式が決める。
- 比較対象の履歴LLMは、履歴と候補説明から候補IDを選ぶ。


### 発表者ノート

旧v12の明示方式はLLM自体を追加学習しない。解釈→根拠の保持→候補生成→数式による順位付けを分離する。好みなしは重み0で最小変更量、明示・差分は採用差分から重みを加算、明示・直接は明言の極性を固定値へ写像する。履歴LLM条件は別の選択器であり、同一LLMに状態入力の有無だけを変える後のv15比較とは異なる。凍結実体archive/v12D2-590d1f42d533の核9ファイルをD1基底freezeとD2freezeの両sha256へ照合し、全件一致を確認した。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/selectors.py:1–7,26–32,95–104
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:89–126,554–615
- doc/research/eval_v2/freeze_v12.json:files
- doc/research/eval_v2/freeze_v12_D2.json:files

---


## 020 O02 二つの特徴と変更コストが、発話の意味を近似した

### スライド本文


    c* = argmax_c { Σ_k w_k f_k(c) − λ C_change(c) }
    f_shade(c) = 平均_b exp[−(d_b(c)−2.5)²／(2×1.0²)]


- shade_proximity：最寄り木の中心までの距離。2.5mで最大。実日射の計算ではない。
- central_openness：中央の最大空虚円の半径rを5mで割り、1で上限処理する。
- λ=0.1。変更コストは移動量を敷地対角長で正規化。候補は先に現在要求・幾何制約を満たす。


### 発表者ノート

全特徴0〜1。木陰近接度は全ベンチについて計算した平均で、移動対象1個の距離だけではない。中央余白は中央領域の0.25m格子上で、敷地境界と物体footprintまでの距離を計算する。単一ベンチの寄与はd=2.5mで1、d=3.5mで約0.607となる（式の説明用計算で実観測ではない）。特徴は2つだけの部分実装。任意の自然言語選好を自由な特徴へ変換する機能ではない。順位はscore、変更コスト、生成順。量の訂正では変更コストを直前の案から測る場合がある。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/features.py:46–59,80–97
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/planner.py:55–62,272–305,357–364
- archive/v12D2-590d1f42d533/python-backend/config/frozen/config_v12_2026-11-26.json:features.definitions,planner.change_cost_weight

---


## 021 O03 差分方式：採用だけではなく、有効な根拠が必要

### スライド本文


    w_new = Π_{‖w‖₂≤1} [ w_old + η(m ⊙ Δf) ]
    実例：0 + 0.3 × 0.00538677 = 0.00161603


- Δfはepisode開始時から採用後までの特徴差、η=0.3。
mは有効・関連する根拠がある特徴だけ1。
- 極性sとΔfが逆向きなら除外する（sΔf<0）。一時的な操作episodeも更新から除外する。
- 実記録：『木陰が好き』＋木へ近づける編集の採用。中央余白も変わったが、その成分の重みは0のまま。


### 発表者ノート

D1のtrial=E1/shade/S_rel/structuredを実例に使用。根拠はshade_proximity,+1,general,active。採用編集のΔf_shade=0.0053867669551698975、Δf_central=0.04999999999999993。木への接近と木陰特徴だけが操作↔特徴対応表で関連するため、shade重みは0.0016160300865509692、centralは0。更新式はηsΔfではない。極性は方向guardへ使い、実際の増分はηmΔf。ノルム上限1を超えた場合にのみL2投影。採用だけを無条件に使うno_separationは別の補助比較である。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/learners.py:29–34,50–67,71–94,120–187
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:762–813
- doc/experiments/D/D1-structured-1/trace/trials.jsonl:trial=E1/shade/S_rel/structured,learning_inputs[0],learners.explicit_retained_delta

---


## 022 O04 直接方式：明言の極性を固定値に写し、強さは推定しない

### スライド本文


    w = Π_{‖w‖₂≤1}(αs)　　α=0.3
    同じ実記録：差分 0.00161603 ／ 直接 0.3


- 特徴ごとに最新・有効・非0の明言を使う。正なら+0.3、負なら−0.3を代入する。
- 根拠の記録時に更新し、採用差分は使わない。撤回後に有効な根拠がなければ0へ戻る。
- 一般選好・課題方針・成立した配置評価を別々の状態として管理する。


### 発表者ノート

explicit_direct_stateは最新の有効な一般選好の極性から、毎回状態を代入する方式。真の好みの強さや重要度の推定ではない。scope_v4では同じ式を一般、課題、成立評価の各根拠集合へ別々に適用する。採用時にも同じ有効根拠集合から作り直すが、Δfは重みの大きさには使わない。D1 E1/shade/S_rel/structuredのweightsはshade=0.3,central=0。関連する編集が採用されたときだけcurrent_edit評価を成立させる入口は、差分・直接で共通。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/learners.py:285–328,353–366,407–441
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:137–154,205–233
- doc/experiments/D/D1-structured-1/trace/trials.jsonl:trial=E1/shade/S_rel/structured,learners.explicit_direct_state

---


## 023 O05 使う重みは、一般・課題・評価の単純加算ではない

### スライド本文


    特徴ごとに：課題方針の非0 → 成立評価の非0 → 一般選好
    説明例：一般+0.3／課題−0.3／評価+0.3 → 最終−0.3


- この順に1値を選び、全特徴を組み合わせた後にノルム上限へ投影する。
- 配置評価は、同じepisodeの関連する編集を採用し、評価の向きに特徴が動いたときだけ成立する。
- 課題終了では課題方針と成立評価を失効させ、一般選好は残す。


### 発表者ノート

effective_weightsの実装は各特徴についてtaskが有効かつ非0ならそれを使い、そうでなければ同課題の成立評価が非0なら使い、残りは一般選好へフォールバックする。3値の加算ではない。表示した+0.3/−0.3/+0.3は説明用の計算例で、特定実験の観測値ではない。current_edit評価は同じepisode、関連関係、sΔf>1e-12、一時的操作でないことが必要。採用のみでは成立しない。差分は今回成立分、直接は同じ課題で成立済みの評価も扱う。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/learners.py:369–404,445–454
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:119–154,158–202,801–807

---


## 024 O06 根拠の記録と、選択へ使う数値は別に保存する

### スライド本文


実保存：D2 Q2/E3/直接のpreference_state抜粋。別の根拠・特徴・監査等を省略。

```json
"evidence": [{
  "source_span": "中央を広く使いたい",
  "scope": "task_policy", "status": "active"
}],
"learners": {"explicit_direct_state": {
  "weights": {"central_openness": 0.0},
  "task_weights": {"central_openness": 0.3},
  "evaluation_weights": {"central_openness": 0.0}
}}
```


### 発表者ノート

実際の保存はpreference_state.evidenceとpreference_state.learnersである。例の原文、scope、statusとcentral重みは保存値。shade_proximity=0.0、他の根拠やID、task_id、監査、dialogue、learning_inputsは画面で省略した。完全な抜粋はold_weights_data.jsonのD2_persist_excerpt。根拠の原文をJSONで保存していることと、それをLLMへJSON文字列で渡すことは別である。履歴LLM比較条件はdialogue_history,current_request,objects,site,candidatesをJSON文字列にして渡すが、推定重みは渡さない。

### 出典

- doc/experiments/D/D2-t0/sessions/Q2__E3__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence,preference_state.learners.explicit_direct_state
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:32–50,89–117,235–244,641–651
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/selectors.py:95–104

---


## 025 O06-説明 根拠の記録と、選択へ使う数値は別に保存する：説明

### スライド本文


- 内部はPython辞書。committed_scene.jsonへ保存し、preference_stateを読み直して復元する。
- 明示方式の選択器へは、優先選択した数値重みと候補特徴を渡す。最終判断はPythonの数式。


### 発表者ノート

実際の保存はpreference_state.evidenceとpreference_state.learnersである。例の原文、scope、statusとcentral重みは保存値。shade_proximity=0.0、他の根拠やID、task_id、監査、dialogue、learning_inputsは画面で省略した。完全な抜粋はold_weights_data.jsonのD2_persist_excerpt。根拠の原文をJSONで保存していることと、それをLLMへJSON文字列で渡すことは別である。履歴LLM比較条件はdialogue_history,current_request,objects,site,candidatesをJSON文字列にして渡すが、推定重みは渡さない。

### 出典

- doc/experiments/D/D2-t0/sessions/Q2__E3__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence,preference_state.learners.explicit_direct_state
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:32–50,89–117,235–244,641–651
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/selectors.py:95–104

---


## 026 O07 更新があっても、候補を変えるほど大きいとは限らない

### スライド本文


|重みの方式|c002のscore約|c030のscore約|実選択|
|---|---|---|---|
|差分|−0.00706|−0.04868|c002|
|直接|−0.00540|+0.10199|c030|

- 実入力の抜粋：c002はshade特徴0.00555・移動1.5811m、c030は0.50494・11.0680m。
- 同じ候補から、差分は最小移動の側、直接は木陰特徴の高い側を選んだ。履歴LLMは2回ともc030だった。


### 発表者ノート

D1 trial=E1/shade/S_rel/structured。差分w_shade=0.0016160300865509692、直接w_shade=0.3、central重みは両方0。候補c002:shade=0.005554498269121153、c030:0.5049420696399896。表示scoreは保存済みの丸めた移動量を使いCchange=moved_m/√(20²+10²)、λ=.1で再計算した説明値であり、新しい実験ではない。実選択IDは保存結果そのもの。数式選択の実呼び出しはselect_by_weights(planner,cands,self.weights(s),"explicit_state")。候補入力は内部ではfeatures.values_by_idを持ち、traceではfeaturesへ平坦化して保存されているため、traceのスキーマをそのまま内部関数の形と呼ばない。

### 出典

- doc/experiments/D/D1-structured-1/trace/trials.jsonl:trial=E1/shade/S_rel/structured,candidates,selected,learners
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/planner.py:55–62,300–301,357–364
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/session.py:641–651

---


## 027 O08 D1：共通の台本と候補で、保持と選択の効果を比べた

### スライド本文


**構造化入力**

- 未見6配置・120試行。特徴・極性・範囲は実験者が指定。
- 同じ台本・採用・候補集合を好みなし／履歴／差分／直接へ渡す。
- 履歴LLMだけ2反復、他は決定的。実履歴0〜8項目、上限30。

**自然言語入力**

- 対応する10セル×3配置＝30試行。台本の文を実LLMが解釈。
- 解釈は条件間で共通。履歴LLMの選択は各1回。
- 実履歴1〜8項目、上限30。自由な利用者役の分岐対話ではない。


### 発表者ノート

問いは、正しく意味を与えたときに根拠保持が後続の曖昧要求へ効くか。D1構造化はE1〜E6・120試行、候補の幾何23通り。履歴LLMの2反復は試行内平均で、独立標本へ数えない。自然言語は対応する30入力を使い、解釈96＋選択30呼び出し。どちらも人や自由発話ペルソナの採否評価ではない。評価指標gap=max_c U*(c)−U*(選択)は候補集合内の最良からの差で、U*は同じ特徴と移動コストを使う研究者の数理仮定。

### 出典

- doc/experiments/D/D1-structured-1/README.md:冒頭,§1,§5
- doc/experiments/D/D1-nl-1/README.md:冒頭,§2
- doc/experiments/D/D1-structured-1/meta.json
- doc/experiments/D/D1-nl-1/meta.json
- doc/presentations/2026-12-08_copy_ready/manuscript_appendix.md:A11,A12

---


## 028 O09 D1の直接方式は小さいgapを示したが、成功は条件付き

### スライド本文


|方式|構造化 n=120|自然言語 n=30|
|---|---|---|
|好みなし|0.1604|0.2133|
|履歴LLM|0.0288|0.0499|
|明示・差分|0.1525|0.1991|
|明示・直接|0.0067|0.0066|


### 発表者ノート

保存CSVのgroup=全体を転記。構造化の直接対なし56勝64分0敗、直接対履歴29勝87分4敗（|差|<.01で分）。ただし平均差.022の約6割はshade/S_corrの1台本。S_corrを除くと.009、P3も除くと.007で引き分け幅未満（事後分析）。差分は状態非0の34試行でも選択変更6、gap変更4。自然言語の抽出・範囲・更新値は対応30/30同じ。確認5試行が入り、候補は29/30一致、数式3方式の選択は30/30一致。自然言語化で主に変わったのは履歴LLM。構造化D1費用$2.0686、疎通込み$2.1024。自然言語$0.6913、疎通$0.0437別。すべて台帳推計で請求額ではない。

### 出典

- doc/experiments/D/D1-structured-1/report/main_table.csv:group=全体
- doc/experiments/D/D1-nl-1/report/main_table.csv:group=全体
- doc/experiments/D/D1-structured-1/report/pairs_main.csv
- doc/experiments/D/D1-structured-1/README.md:§2–5
- doc/experiments/D/D1-structured-1/posthoc/sensitivity.csv
- doc/experiments/D/D1-nl-1/README.md:§1–3

---


## 029 O09-解釈 D1の直接方式は小さいgapを示したが、成功は条件付き：解釈

### スライド本文


- gapは候補集合内の最良との差で、小さい方がよい。ただし評価効用と明示方式が同じ形を使う。
- 直接対履歴の平均差はS_corrとP3型の影響が大きい。人への有効性や履歴LLMへの一般的優位ではない。


### 発表者ノート

保存CSVのgroup=全体を転記。構造化の直接対なし56勝64分0敗、直接対履歴29勝87分4敗（|差|<.01で分）。ただし平均差.022の約6割はshade/S_corrの1台本。S_corrを除くと.009、P3も除くと.007で引き分け幅未満（事後分析）。差分は状態非0の34試行でも選択変更6、gap変更4。自然言語の抽出・範囲・更新値は対応30/30同じ。確認5試行が入り、候補は29/30一致、数式3方式の選択は30/30一致。自然言語化で主に変わったのは履歴LLM。構造化D1費用$2.0686、疎通込み$2.1024。自然言語$0.6913、疎通$0.0437別。すべて台帳推計で請求額ではない。

### 出典

- doc/experiments/D/D1-structured-1/report/main_table.csv:group=全体
- doc/experiments/D/D1-nl-1/report/main_table.csv:group=全体
- doc/experiments/D/D1-structured-1/report/pairs_main.csv
- doc/experiments/D/D1-structured-1/README.md:§2–5
- doc/experiments/D/D1-structured-1/posthoc/sensitivity.csv
- doc/experiments/D/D1-nl-1/README.md:§1–3

---


## 030 O10 『遠ざけたい』と、負のGaussian重みは一致しなかった

### スライド本文


|P3型30試行|木までの変化m|参考gap|
|---|---|---|
|好みなし|−0.2452|0.1527|
|履歴LLM|+4.0013|0.0162|
|明示・差分|+0.0804|0.1211|
|明示・直接|+1.5887|0.0001|


### 発表者ノート

D1構造化P3型のみ30試行の保存値。移動量も異なり、なし1.3657m、履歴4.6271m、差分1.3657m、直接1.7860m。距離で優劣を断定するにも、移動負担と本人の意図が必要である。直接の小さいGaussian gapを『遠ざけたい人へ適合』とそのまま読めない。S_evalでも直接が履歴へ負けた4試行は、関連編集の採用に伴い特徴が評価方向へ動かず、評価が成立しなかった配置に集中した。こうした意味の不足が距離証拠方式の問題設定につながるが、版間成績を同一尺度の改善と扱わない。

### 出典

- doc/experiments/D/D1-structured-1/report/main_table.csv:group=P3型だけ
- doc/experiments/D/D1-structured-1/report/p3_distance.csv
- doc/experiments/D/D1-structured-1/README.md:§2–5
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/features.py:46–59

---


## 031 O10-解釈 『遠ざけたい』と、負のGaussian重みは一致しなかった：解釈

### スライド本文


- 負のshade重みは『2.5mから外れる』を好む。『木から遠いほどよい』という意味ではない。
- 距離では履歴LLMがより遠ざけ、gapとは順位が逆。異なる尺度の結果を一本の改善曲線にしない。


### 発表者ノート

D1構造化P3型のみ30試行の保存値。移動量も異なり、なし1.3657m、履歴4.6271m、差分1.3657m、直接1.7860m。距離で優劣を断定するにも、移動負担と本人の意図が必要である。直接の小さいGaussian gapを『遠ざけたい人へ適合』とそのまま読めない。S_evalでも直接が履歴へ負けた4試行は、関連編集の採用に伴い特徴が評価方向へ動かず、評価が成立しなかった配置に集中した。こうした意味の不足が距離証拠方式の問題設定につながるが、版間成績を同一尺度の改善と扱わない。

### 出典

- doc/experiments/D/D1-structured-1/report/main_table.csv:group=P3型だけ
- doc/experiments/D/D1-structured-1/report/p3_distance.csv
- doc/experiments/D/D1-structured-1/README.md:§2–5
- archive/v12D2-590d1f42d533/python-backend/plaza_backend/features.py:46–59

---


## 032 O11 D2：利用者役との対話は、方式ごとの提案で分岐した

### スライド本文


- 5ペルソナ×3配置×4条件×1＝60対話。ペルソナ×配置の15対応ブロック。
- LLM利用者役が構造化した配置を見て、採否・訂正を決める。後続発話と候補は方式ごとに変わる。
- 任せる依頼へ59/60到達。各セル1対話。履歴LLMの実入力1〜10項目、上限30。
- 初回の任せ提案の効用改善と、訂正回数を評価。gapは各自の候補集合内なので直接順位づけしない。
- 人の利用者ではなく、画像なし・同系モデル。方式差と利用者役の応答の揺れを含む。


### 発表者ノート

D2は自由に話す利用者役との分岐対話を旧版で実施した。現在compress-v2で未実施なことと混同しない。差分Q2/E3が9回の訂正と3回の失敗を経て最大ターンとなり任せ依頼へ未到達。60対話は技術失敗0、finish54、最大ターン6。利用者役意思決定5〜10ターン。634 API、$3.2281は当時の台帳推計。U*は研究者が与えた評価仮定で、ペルソナ本人の満足の真値ではない。集計はreport_v2を使用する。

### 出典

- doc/experiments/D/D2-t0/README.md:冒頭,§1,§5
- doc/experiments/D/D2-t0/meta.json
- doc/experiments/D/D2-t0/report_v2/per_dialog.csv
- doc/experiments/D/D2-t0/transcripts.jsonl
- doc/experiments/D/D2-t0/record/api_calls.jsonl

---


## 033 O12 D2では、明示方式の履歴LLMに対する優位は示せない

### スライド本文


|方式|初回の効用改善|任せた後の訂正|任せ依頼へ到達|
|---|---|---|---|
|好みなし|0.0511|0.8667|15/15|
|履歴LLM|0.0950|0.5333|15/15|
|明示・差分|0.0822|0.8571|14/15|
|明示・直接|0.0900|0.8667|15/15|

- 直接対履歴：初回改善は1勝12分2敗、訂正回数は0勝13分2敗。
- 15ブロック中11〜14が引き分け。改善を示した対話は少数で、人の満足の証明ではない。


### 発表者ノート

全体の保存CSV値を転記。初回効用改善と任せた後の訂正の平均は任せ依頼へ到達した対話の値。差分は14対話で、直接・履歴は15対話。対比較の差分対履歴も14対応ブロックで、初回1勝11分2敗、訂正0勝11分3敗。直接対なしは初回2勝13分0敗だが、訂正は2勝12分1敗で平均差0。D2は各条件が別の対話へ分岐するため、方式単独の因果効果としない。report_v1のQ6除外対比較の重複6行はreport_v2で整理されたが、この全体の主要値は変わらない。

### 出典

- doc/experiments/D/D2-t0/report_v2/d2_table.csv:group=全体
- doc/experiments/D/D2-t0/report_v2/d2_pairs.csv:metric=first_amb_improvement,revise_after_amb
- doc/experiments/D/D2-t0/report_v2/CHANGES.json
- doc/research/D_results_supplement_2026-11-28.md:§3

---


## 034 O13 自然な依頼の中の希望を、持ち越す状態にしにくかった

### スライド本文


実保存：D2 Q1/E1/直接。ID等を抜粋。ほかの記録フィールドは省略。

```json
{
  "evidence_id": "ev001",
  "source_span": "幹のすぐそばじゃなくて、少し離して置いてください。",
  "feature_id": "shade_proximity",
  "polarity": -1,
  "scope": "current_edit",
  "status": "expired"
}
```


### 発表者ノート

表示は実保存committed_sceneのpreference_state.evidence[0]からの抜粋。Q1では『木のそばで』『もう少し木のそばがいい』と述べるが、明示更新器はgeneral/task_policy/成立評価として保持しない限り、訂正の繰り返しだけから一般選好を発見しない。履歴LLMは訂正を参照できるが、Q1の3対話では初回案の改善につながらなかった。旧報告の『どの方式も学ばない』を、全方式が訂正履歴を使えないと説明しない。木陰−1のQ1根拠5件の内訳は幹への近すぎ回避4、移動許容の誤読1。一般選好1/60の実記録はQ1/E3/直接の『幹のすぐそばじゃなくて、少し離れて座れるくらいが好きです』。

### 出典

- doc/experiments/D/D2-t0/sessions/Q1__E1__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence[0]
- doc/experiments/D/D2-t0/sessions/Q1__E3__explicit_state@explicit_direct_state__t0/events.jsonl:event_type=evidence_recorded
- doc/experiments/D/D2-t0/README.md:§3–4
- doc/research/D_results_supplement_2026-11-28.md:§1–2

---


## 035 O13-説明 自然な依頼の中の希望を、持ち越す状態にしにくかった：説明

### スライド本文


- 一般選好として記録されたのは60対話で1件だけ。その1件も評価仮定と逆の符号だった。
- Q1の言及は多くが今回の操作だけのcurrent_edit。採用されない、または方向が整合せず失効した。


### 発表者ノート

表示は実保存committed_sceneのpreference_state.evidence[0]からの抜粋。Q1では『木のそばで』『もう少し木のそばがいい』と述べるが、明示更新器はgeneral/task_policy/成立評価として保持しない限り、訂正の繰り返しだけから一般選好を発見しない。履歴LLMは訂正を参照できるが、Q1の3対話では初回案の改善につながらなかった。旧報告の『どの方式も学ばない』を、全方式が訂正履歴を使えないと説明しない。木陰−1のQ1根拠5件の内訳は幹への近すぎ回避4、移動許容の誤読1。一般選好1/60の実記録はQ1/E3/直接の『幹のすぐそばじゃなくて、少し離れて座れるくらいが好きです』。

### 出典

- doc/experiments/D/D2-t0/sessions/Q1__E1__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence[0]
- doc/experiments/D/D2-t0/sessions/Q1__E3__explicit_state@explicit_direct_state__t0/events.jsonl:event_type=evidence_recorded
- doc/experiments/D/D2-t0/README.md:§3–4
- doc/research/D_results_supplement_2026-11-28.md:§1–2

---


## 036 O14 旧方式から残った課題は、表現と状態形成の両方にある

### スライド本文


**成立した範囲**

- 正しい意味ラベルを与えたD1では、明言・方針・成立評価が選択へ反映された。
- 根拠と重みを分け、範囲・撤回・課題終了を実装として追跡できる。

**未解決の範囲**

- Gaussianの符号だけでは距離の意味を表し切れない。差分は小さく効きにくい。
- D2では一般選好がほぼ形成されず、履歴LLMへの優位を示せなかった。
- 反復訂正からの好み発見、人の負担、課題をまたぐ有効性は未検証。


### 発表者ノート

D1の同形効用・固定台本での小さいgapを、一般的な選好学習の完成としない。D2で効いたのは主に課題方針Q2と成立した配置評価Q6で、一般選好の経路はほぼ働かなかった。Q3の例外操作は12/12達成したが、継続的選好の発言がなく、後続への反映は検証できない。Q5の根拠なし12/12は仕様どおり。ここから距離証拠の意味、適用条件、選択器への表現を分ける後の方式へ進むが、データ・指標・選択器が変わるため一本の性能改善の話にしない。

### 出典

- doc/experiments/D/D1-structured-1/README.md:§2–5
- doc/experiments/D/D2-t0/README.md:§3–5
- doc/research/D_results_2026-11-26.md:§2,§5
- doc/research/D_results_supplement_2026-11-28.md

---


## 037 D01 距離への評価を証拠にし、数式で候補を選ぶ

### スライド本文


- **利用者の発話**：提示案への「近すぎる・遠すぎる・この距離ならよい」
- **抽出と幾何計算**：評価語・対象・木・範囲を抽出、実距離dを計算
- **保存する状態**：原文・d・対象・範囲・有効性を証拠ごとに保持
- **更新と適用**：有効な証拠の層を選び、整合する区間仮説を再構成
- **最終候補の選択**：区間外距離コスト＋変更コストで候補IDを選択

- 内部dictはpref["distance"]、保存・復元はJSON、選択時はPython内の数値・仮説集合を使う。
- Sには選択LLMへの文字列入力がなく、LLM自体を追加学習する方式でもない。


### 発表者ノート

distance_evidence_v1/v1.1を旧重み方式と区別する。評価した案のID・対象・参照木の結び付けを検証し、距離はその提示配置から計算する。通常の採用だけでは距離の受容証拠を作らない。明示的距離評価時に状態へ追加し、配置の確定版は採用まで変えない。内部保持はsettings/evidence/events/families/questions/seqを持つdict。Session.saveはsceneとpreference_stateをJSON保存し復元する。deriveが生成する内部_hypsは選択用の数値で、public(est)では除かれる。凍結値とのSHA-256照合をdistance_facts.json.hash_checksへ記録した。作業ツリーsession.pyを読んだのはv14対話凍結distP-31bce4a55a33と完全一致するためで、現行挙動から過去を推測していない。

### 出典

- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:1–15,34–37,97–145,256–320,367–370
- python-backend/plaza_backend/session.py:50–54,299,726–787,801–845（SHA-256がdistP-31bce4a55a33と一致）
- doc/research/distance_v1/freeze_dist_persona_2026-12-03.json:files

---


## 038 D02 証拠が決めるのは、受容境界への制約

### スライド本文


    近すぎる(d) ⇒ L > d　／　遠すぎる(d) ⇒ U < d
    受容できる(d) ⇒ L ≤ d ≤ U
    H_E = { (L,U) ∈ G² : L ≤ U かつ有効証拠と整合 }


- Gは0〜15mを0.25m刻みにした格子。整合する複数の区間仮説を残す。
- L_range／U_rangeは、仮説の下端L／上端Uが取り得る範囲。利用者の受容区間そのものではない。
- 仮説の均等平均は計算上の仮定で、真の確率・校正された事後分布とは呼ばない。


### 発表者ノート

単一の受容区間[L,U]を仮定すること自体がモデル上の仮定。too_closeはLへの厳密な下限制約、too_farはUへの厳密な上限制約、acceptableはLの上限とUの下限を与える。有効証拠はL_gt=max(too_close)、L_le=min(acceptable)、U_ge=max(acceptable)、U_lt=min(too_far)へ集約できる。同じ制約を繰り返しても結果は変わらない。矛盾または格子上で仮説が空ならconflictとして保留し、古い証拠を黙って捨てない。L_range/U_rangeはmin/max over H_Eであり、人の受容帯を二つ持つという意味ではない。

### 出典

- archive/v13-distance-v1-2026-11-28/python-backend/plaza_backend/distance_pref.py:1–15,256–292
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:256–292
- doc/research/distance_v1/prereg_math_2026-11-28.md:§1

---


## 039 D03 不明な境界を、都合のよい好みとして補わない

### スライド本文


    c* = argmin_c { α P_E(d(c)) ＋ λ C_change(c) }
    P_E(d) = { g_L(d) ＋ g_U(d) } / s
    両側平均：g_L＋g_U = |H_E|⁻¹ Σ_(L,U)∈H_E [ (L−d)₊＋(d−U)₊ ]


- (x)₊=max(x,0)。証拠で仮説範囲を区切れる側は平均。区切れない片側は確実な区間外だけを罰する。
- 情報のない側は0。証拠なし・矛盾時も距離個人化の寄与は0。
- 設定はα=0.1、s=1m、λ=0.1。C_changeは移動距離を広場対角長で正規化した値。


### 発表者ノート

実装は側ごとに分岐する。lower_side=bool(too_close or acceptable)、upper_side=bool(too_far or acceptable)。下側の平均を使う条件はlower_sideかつ(L_leがある、またはU_ltがある)。それ以外で下側情報があればmax(min_H L−d,0)、なければ0。上側平均はupper_sideかつ(U_geがある、またはL_gtがある)。それ以外で上側情報があればmax(d−max_H U,0)、なければ0。両側を合計しcost_scale_mで割る。共通の現在要求・幾何を満たした有限候補集合の中で選び、同点は変更コスト、候補生成順。変更コストの距離基準はcost_basisに従い、量の訂正は直前の案から測る。係数は暫定設定で人の真の心理強度ではない。

### 出典

- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:280–320
- python-backend/plaza_backend/session.py:819–835（対話凍結とハッシュ一致）
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/planner.py:59,267–301
- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/config_snapshot.json:config.planner.change_cost_weight,config.distance_pref

---


## 040 D04 3つの評価からも、最適距離は一つに決まらない

### スライド本文


    1mは近すぎる、5mは遠すぎる、3mは明示受容 ⇒ 1 < L ≤ 3 ≤ U < 5
    0.25m格子：L_range=[1.25,3]、U_range=[3,4.75]、64仮説
    P_E(2m)=0.3125　／　P_E(3m)=0　／　P_E(5m)=1.125


- 説明用の計算例。実験で観測した利用者・候補の例ではない。
- 変更コストを仮に2m候補0.10、3m候補0.40とすると、目的値は0.04125対0.04000で3mを選ぶ。
- この証拠から「1〜5m全体が受容」「3mが最適」とは結論しない。


### 発表者ノート

計算は凍結コードの式を説明するための派生算術で、新しい実験ではない。Lは1.25,1.5,...,3の8値、Uは3,3.25,...,4.75の8値で64組。2mの下側罰の平均は(0.25+0.5+0.75+1)/8=0.3125、3mは両側0、5mの上側平均は(2+1.75+1.5+1.25+1+0.75+0.5+0.25)/8=1.125。α=λ=0.1、s=1mで、仮のC_changeを入れた目的値0.1×0.3125+0.1×0.10=0.04125、0.1×0+0.1×0.40=0.04。適合境界や許容誤差を評価結果へ合わせて変えた例ではない。

### 出典

- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:256–320
- doc/research/distance_preference_spec_2026-11-28.md:§3,§8.1（証拠の例）

---


## 041 D05 対象・課題・一般は、加算せず優先層を一つ選ぶ

### スライド本文


**今回に適用する順序**

- ① 同じ対象・現在要求系列の局所証拠
- ② 同じ課題の証拠
- ③ 一般的な証拠
- 有効な証拠がある最初の層だけを使用。参照木・対象種類も照合する。

**期限・撤回と不明情報**

- 新要求へ旧系列の局所・範囲不明を持ち越さない。
- 課題終了で一般以外はtask_ended。一般は残す。
- 撤回・置換はstatusを変え、原文と失効理由を残す。
- 上位層の矛盾を下位層への切替で隠さない。


### 発表者ノート

Sの局所層はthis_object/unknown/exceptionで、同じtarget_object_idとrequest_family_idが必要。task層は同じtask_id、general層は種類と参照木の照合に従う。優先されない一般証拠は削除しない。retractでretracted、supersedeでsuperseded、end_taskで非一般はtask_ended。v1.1では候補選択の前に新規/続き系列を解決する。確認済み範囲は同対象・参照木・要求系列でのみ継承。数理Rは系列の代わりにepisodeを使い、圧縮Rとは意味が違う。数理Pは範囲・期限を区別せずactive/task_endedをまとめる。

### 出典

- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:59–88,151–185,230–252,333–357

---


## 042 D06 実発話を、距離・対象・範囲付きの証拠へ保存する

### スライド本文


実験で保存されたdv003の抜粋。scope内の原文・由来ID・提示案ID・監査項目等を省略。

```json
{
  "evidence_id": "dv003",
  "source_span": "12.1メートルだとまだ遠い",
  "distance_m":12.1486, "feedback_kind":"too_far",
  "target_object_id": "bench-002",
  "reference_object_id": "tree-001",
  "request_family_id":"rf002", "task_id":"t001",
  "scope": {"kind": "general"},
  "status": "active"
}
```


### 発表者ノート

説明用に作ったJSONではなく、R1/sim303-0/distance_S/t0の実保存記録。committed_scene.jsonのpreference_state.distance.evidence[2]。scope.source_spanは『どのベンチでも普段から好きな距離です』。元発話はpreference_state.dialogue[11].textで、評価は案p-a0b2c0fb32へ結び付く。ここでの3〜4mは希望帯の言明だが、v14 Sは距離評価のtoo_farだけを証拠にする。希望帯を意味別に保持するv15と異なる。保存内部dictとJSON直列化を区別し、この数値保存だけで最終判断がLLMになるわけではない。完全状態はdistance_full_saved_state.jsonへ読み取り抽出済み。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2],preference_state.dialogue[11]
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:97–143

---


## 043 D06-説明 実発話を、距離・対象・範囲付きの証拠へ保存する：説明

### スライド本文


- 原発話には「3〜4mくらいが、どのベンチでも普段から好きな距離です」も含まれた。
- 「まだ遠い」→too_far、提示案の幾何→12.1486m、「普段・どのベンチでも」→general。


### 発表者ノート

説明用に作ったJSONではなく、R1/sim303-0/distance_S/t0の実保存記録。committed_scene.jsonのpreference_state.distance.evidence[2]。scope.source_spanは『どのベンチでも普段から好きな距離です』。元発話はpreference_state.dialogue[11].textで、評価は案p-a0b2c0fb32へ結び付く。ここでの3〜4mは希望帯の言明だが、v14 Sは距離評価のtoo_farだけを証拠にする。希望帯を意味別に保持するv15と異なる。保存内部dictとJSON直列化を区別し、この数値保存だけで最終判断がLLMになるわけではない。完全状態はdistance_full_saved_state.jsonへ読み取り抽出済み。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2],preference_state.dialogue[11]
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:97–143

---


## 044 D07 数理評価は、距離推定と範囲管理の機構を分けて問う

### スライド本文


|条件|取り除く／固定するもの|比較の問い|
|---|---|---|
|数理F|証拠を使わず固定区間[4.38,6.45]m|H1：距離推定の利益|
|数理P|対象・課題・期限を区別しない|H2：適用範囲の利益|
|数理R|要求系列の代わりにepisodeで管理|H3：採用後の続き|
|数理S|距離証拠＋範囲＋要求系列|提案方式|


### 発表者ノート

数理Nは個人化なし。Fの固定値は開発seed101の真区間中央値。未見202と独立505は同じ生成規則の別データで、20配置×10利用者設定の200交差単位へ依存する。11系列/情報条件はA一般・B課題・C対象限定のstated/asked/silent、およびD例外、E採用後の続きを含む。模擬利用者は評価側真区間に従って評価し、askedでは範囲を正直に答える。評価用真区間・範囲は支援側入力へ渡さない。全方式の分岐や出力行を独立標本に数えない。V′は旧Gaussian表現＋同じ範囲規則の補助近似で、v12再現ではない。反復は決定的、技術的再試行なし。

### 出典

- doc/research/distance_v1/prereg_math_2026-11-28.md:§1–5
- doc/research/distance_v1/prereg_math_v11_2026-12-01.md
- doc/research/distance_v1/sim-unseen-1/meta.json:sequences,profiles,layouts,forms
- doc/research/distance_v1/sim-indep505-v11/meta.json:sequences,profiles,layouts,forms

---


## 045 D07-解釈 数理評価は、距離推定と範囲管理の機構を分けて問う：解釈

### スライド本文


- 各seedで20配置×10利用者設定×11系列＝2,200基本系列。人数ではない。
- 正しい評価語・範囲を返す構造化模擬利用者。共通記録を再生するreplayが主評価、分岐branchは別集計。
- API0・LLMの窓なし。H1/H2a/H2bの採点分母は1,400／1,400／1,200。


### 発表者ノート

数理Nは個人化なし。Fの固定値は開発seed101の真区間中央値。未見202と独立505は同じ生成規則の別データで、20配置×10利用者設定の200交差単位へ依存する。11系列/情報条件はA一般・B課題・C対象限定のstated/asked/silent、およびD例外、E採用後の続きを含む。模擬利用者は評価側真区間に従って評価し、askedでは範囲を正直に答える。評価用真区間・範囲は支援側入力へ渡さない。全方式の分岐や出力行を独立標本に数えない。V′は旧Gaussian表現＋同じ範囲規則の補助近似で、v12再現ではない。反復は決定的、技術的再試行なし。

### 出典

- doc/research/distance_v1/prereg_math_2026-11-28.md:§1–5
- doc/research/distance_v1/prereg_math_v11_2026-12-01.md
- doc/research/distance_v1/sim-unseen-1/meta.json:sequences,profiles,layouts,forms
- doc/research/distance_v1/sim-indep505-v11/meta.json:sequences,profiles,layouts,forms

---


## 046 D08 H1・H2は成立したが、H3は2回とも差0

### スライド本文


|区間内率の差|seed202|seed505|事前の判定|
|---|---|---|---|
|H1：S−F|+0.394|+0.592|両回支持|
|H2a：S−P（不適切転用）|+0.254|+0.212|両回支持|
|H2b：S−P（適切・伝達あり）|0|0|同等|
|H3：S−R（採用後の続き）|0（n=50）|0（n=76）|両回不支持|

- H1の二元交差95%区間：202は[0.22,0.57]、505は[0.46,0.72]。
- H2aの同区間：202は[0.19,0.33]、505は[0.16,0.28]。構造化・生成規則内での結果。


### 発表者ノート

直接の保存値はH1 0.3943/0.5921、H2a 0.2543/0.2121。事前登録の束bootstrap95%CIはH1 [0.3379,0.4543]/[0.5386,0.6443]、H2a [0.2207,0.2907]/[0.1786,0.2479]。画面は交差依存を考慮した感度区間を丸めて表示する。H1/H2a n1400、H2b n1200、H3は続きが必要な50/76系列。H3の残り150/124系列は2回以内に受容し続きが不要。H2の誤転用差はPの構成上ほぼ自明なので、受容率も条件にしている。差は率であり+0.394は+39.4ポイント。人やLLM利用者の効果ではない。

### 出典

- doc/research/distance_v1/sim-unseen-1/report/report.json:hypotheses,judgement_prereg
- doc/research/distance_v1/sim-indep505-v11/report/report.json:hypotheses,judgement_prereg
- doc/research/distance_v1/sim-unseen-1/report_sensitivity_v1/sensitivity.json:rows[*].ci_crossed
- doc/research/distance_v1/sim-indep505-v11/report_sensitivity_v1/sensitivity.json:rows[*].ci_crossed

---


## 047 D09 数理条件での成立にも、保留と生成分布の限界がある

### スライド本文


**H3が差0だった理由**

- 同じ制約を重複しても、推定は変わらない。
- 片側証拠だけでは、同方向の続き候補を確実な区間外としない。
- 要求系列の管理は働くが、性能への寄与は示せなかった。

**H1・H2を一般化しない条件**

- Fの固定帯が利用者分布に合うかでS−Fの差は変わる。
- H2は異なる真区間を0.5m以上離すストレス条件。
- silentではSは持ち越さず、Pより率が0.341／0.305低い。

- V′との差には表現・重み強度・証拠の使い方が混在し、距離表現だけの純粋な効果ではない。


### 発表者ノート

H3は2回とも不支持のまま残し、勝つよう方式や場面を調整していない。Fは開発データの真区間中央値で、同生成規則の利用者分布を知る有利さがあり得る。Pの誤転用害は区間が重なれば小さくなる。silent S−Pの率差はseed202 −0.341、505 −0.305。範囲を言わないとS=Nになる設計上の取りこぼしで、正直な回答を得るaskedの改善を実際の人の効果と混ぜない。V′は最新評価の向きから±0.3を割り当てた旧Gaussian特徴の補助近似で、区間集合を使わず受容のみなら0。

### 出典

- doc/research/distance_v1/README.md:§3.4,§7.1,§7.4
- doc/research/distance_v1/sim-unseen-1/report/report.json:hypotheses.silent_tradeoff_S_minus_P_in_interval
- doc/research/distance_v1/sim-indep505-v11/report/report.json:hypotheses.silent_tradeoff_S_minus_P_in_interval

---


## 048 D10 v14は、実LLM利用者役との分岐対話で比較した

### スライド本文


|条件|最終選択|利用する過去情報|
|---|---|---|
|N|数式|好みを使わず変更量最小|
|S|数式|有効な距離証拠からの区間仮説|
|H|LLM|対話履歴＋現在要求・配置・候補|
|M|LLM|文章メモ＋新規対話・共通入力|


### 発表者ノート

各条件36対話・72課題で、そのうち区間定義33機会/試行×2=66が主指標の分母。予定された最初の委任を採点し、未到達を0として後の成功に置換しない。案が変われば利用者役の次の発話も変わる分岐対話であり、同一固定履歴再生ではない。SとH/Mでは最終選択器も違うので、構造化対文章のみの比較ではない。C2/C3保存api_callsのH dialogue_historyは216送信で1–24項目、M new_dialogueは214送信で1–5項目。メモは最大20件・各120字で、選択呼出しの中で更新して候補を選ぶ。評価側の秘密ペルソナ・真区間を支援側へ渡さない。C2途中50/72の結果は判定なしだったが、その後C2もC3も72/72完了している。

### 出典

- doc/research/distance_v1/freeze_dist_persona_2026-12-03.json:plan,conditions
- doc/research/distance_v1/dist-C2-t0/report_v3_combined/report.json:scheduled_dialogs,scoring_unit,by_condition
- doc/research/distance_v1/dist-C2-t0/record/api_calls.jsonl:transport.request.messages
- doc/research/distance_v1/dist-C3-t1/record/api_calls.jsonl:transport.request.messages
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/selectors.py:CTX_MEMORY_PROMPT,ContextMemorySelector.build_payload

---


## 049 D10-解釈 v14は、実LLM利用者役との分岐対話で比較した：解釈

### スライド本文


- 6ペルソナ×3配置×4条件×2試行＝144対話。各条件33機会×2＝66を採点（未到達0）。
- 利用者役の上限は課題1が10、課題2が6ターン。課題間は初期配置へ戻し、履歴・一般状態を継承。
- Hの履歴は1〜24項目（上限80）。Mは新規対話1〜5項目＋最大20件・各120字のメモ。


### 発表者ノート

各条件36対話・72課題で、そのうち区間定義33機会/試行×2=66が主指標の分母。予定された最初の委任を採点し、未到達を0として後の成功に置換しない。案が変われば利用者役の次の発話も変わる分岐対話であり、同一固定履歴再生ではない。SとH/Mでは最終選択器も違うので、構造化対文章のみの比較ではない。C2/C3保存api_callsのH dialogue_historyは216送信で1–24項目、M new_dialogueは214送信で1–5項目。メモは最大20件・各120字で、選択呼出しの中で更新して候補を選ぶ。評価側の秘密ペルソナ・真区間を支援側へ渡さない。C2途中50/72の結果は判定なしだったが、その後C2もC3も72/72完了している。

### 出典

- doc/research/distance_v1/freeze_dist_persona_2026-12-03.json:plan,conditions
- doc/research/distance_v1/dist-C2-t0/report_v3_combined/report.json:scheduled_dialogs,scoring_unit,by_condition
- doc/research/distance_v1/dist-C2-t0/record/api_calls.jsonl:transport.request.messages
- doc/research/distance_v1/dist-C3-t1/record/api_calls.jsonl:transport.request.messages
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/selectors.py:CTX_MEMORY_PROMPT,ContextMemorySelector.build_payload

---


## 050 D11 SはNに対する暫定の改善基準へ届かなかった

### スライド本文


|条件|C2|C3|合算|訂正／課題|
|---|---|---|---|---|
|N|4/33|4/33|8/66|3.72|
|S|5/33|5/33|10/66|3.68|
|H|26/33|23/33|49/66|1.50|
|M|19/33|14/33|33/66|1.56|


### 発表者ノート

合算率はN0.1212、S0.1515、H0.7424、M0.5。S−Nは+0.0303でall_pass=false。到達率N84.72%、S87.5%、H/M100%。Sの意味上の誤転用0は監査63課題のみで、適用すべき証拠の見落とし9。H/M内部はnot_auditableで内部誤転用0と数えない。C2 Sの推定/選択で絞れない10件は片側8/両側幅2、C3は9件で片側6/両側3。到達時の候補不足はなく、保存候補で再採点したS選択は記録と一致した。C2費用13.298840 USD、C3 13.245500 USDは設定単価による台帳推計で請求額とは別。現在の主張は負の結果を含めて限定する。

### 出典

- doc/research/distance_v1/c2c3_results_2026-12-03.md:§2,§6.2–6.7
- doc/research/distance_v1/dist-C2-t0/report_v3_combined/report.json:by_condition,criteria_S_vs_N,audit

---


## 051 D11-解釈 SはNに対する暫定の改善基準へ届かなかった：解釈

### スライド本文


- S−N＝+2成功。必要な暫定基準は+7成功で、主指標は未達。到達・負担・違反は基準内。
- N/Sの成否は両試行33/33で一致。SがNに勝ったのは両回同じ1固有機会で、66独立標本ではない。
- この6ペルソナ・3配置での観測であり、人への有効性や統計的な一般的棄却ではない。


### 発表者ノート

合算率はN0.1212、S0.1515、H0.7424、M0.5。S−Nは+0.0303でall_pass=false。到達率N84.72%、S87.5%、H/M100%。Sの意味上の誤転用0は監査63課題のみで、適用すべき証拠の見落とし9。H/M内部はnot_auditableで内部誤転用0と数えない。C2 Sの推定/選択で絞れない10件は片側8/両側幅2、C3は9件で片側6/両側3。到達時の候補不足はなく、保存候補で再採点したS選択は記録と一致した。C2費用13.298840 USD、C3 13.245500 USDは設定単価による台帳推計で請求額とは別。現在の主張は負の結果を含めて限定する。

### 出典

- doc/research/distance_v1/c2c3_results_2026-12-03.md:§2,§6.2–6.7
- doc/research/distance_v1/dist-C2-t0/report_v3_combined/report.json:by_condition,criteria_S_vs_N,audit

---


## 052 D12 実際の失敗：片側の証拠では、希望帯へ絞れなかった

### スライド本文


C2実選択時の監査表現の抜粋。constraints内のnull、使用ID、仮説数、設定等を省略。

```json
{
  "layer": "general",
  "estimate": {
    "status": "partially_identified",
    "constraints": {"U_lt": 12.1486},
    "L_range":[0,12], "U_range":[0,12],
    "lower_cost": "unused",
    "upper_cost": "certain_violation_only"
  }
}
```


### 発表者ノート

原ファイルevents.jsonl:30のcomparison_selections._distance.modes.distance_S。constraintsの完全形はL_gt=null,L_le=null,U_ge=null,U_lt=12.1486、n_hypotheses=1225、used_evidence_ids=[dv002,dv003]。L_range/U_range=[0,12]は仮説境界の幅で、受容区間[0,12]という意味ではない。同イベントcomparison_selections.distance_Sはcandidate_id=c000,distance_m=11.6486,penalty=0,score=-0.0022360679774997873。発話の3〜4m希望帯は証拠に入らず、too_farだけ残った。課題2のevents.jsonl:46ではU_lt=11.6486、c036=11.4726m、penalty=0。範囲不明として保留した圧縮のL3E3とは異なる原因。v14は原文の数値帯を後続に使ったHの方が高かったが、Hの2.5m事前傾向の寄与は切り分けられない。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/events.jsonl:30.comparison_selections._distance.modes.distance_S,30.comparison_selections.distance_S,46.comparison_selections
- doc/research/distance_v1/c2c3_results_2026-12-03.md:§3
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:302–320

---


## 053 D12-説明 実際の失敗：片側の証拠では、希望帯へ絞れなかった：説明

### スライド本文


- R1/sim303-0のc000＝11.6486mは距離罰0。3〜4mへ近づける順位差を作れず、変更量最小を選択。
- このSは数式へ数値と仮説を渡す。監査JSONを選択LLMへ渡した例ではない。


### 発表者ノート

原ファイルevents.jsonl:30のcomparison_selections._distance.modes.distance_S。constraintsの完全形はL_gt=null,L_le=null,U_ge=null,U_lt=12.1486、n_hypotheses=1225、used_evidence_ids=[dv002,dv003]。L_range/U_range=[0,12]は仮説境界の幅で、受容区間[0,12]という意味ではない。同イベントcomparison_selections.distance_Sはcandidate_id=c000,distance_m=11.6486,penalty=0,score=-0.0022360679774997873。発話の3〜4m希望帯は証拠に入らず、too_farだけ残った。課題2のevents.jsonl:46ではU_lt=11.6486、c036=11.4726m、penalty=0。範囲不明として保留した圧縮のL3E3とは異なる原因。v14は原文の数値帯を後続に使ったHの方が高かったが、Hの2.5m事前傾向の寄与は切り分けられない。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/events.jsonl:30.comparison_selections._distance.modes.distance_S,30.comparison_selections.distance_S,46.comparison_selections
- doc/research/distance_v1/c2c3_results_2026-12-03.md:§3
- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:302–320

---


## 054 D13 保持の追加だけで直る失敗と、順位付けの失敗は異なる

### スライド本文


|保存履歴の再採点|C2（n=29）|C3（n=28）|
|---|---|---|
|V0：現行Sの式|5|5|
|V1：意味を分けて希望帯を保持|9|9|
|V1R：帯内の候補を先に選ぶ|14|14|


### 発表者ノート

開発診断dist-stated-range-dev-v1。V1は適用できる希望帯・受容言明・委任発話内の帯を両端acceptableとして追加、V1Rは帯内候補があればその中だけからSの式で選ぶ。C2 V0_matches_record_Sは32/32、C3は31/31（区間未定義を含むため採点分母29/28と別）。帯外4.63mは変更コスト0.400、帯内3.51mは0.460で、追加罰α×0.0037が小さいためV1でも帯外を選ぶ例がある。V2は全数値帯を意味・期限を問わず足し、C2成功9/C3成功10だが失効した課題帯を全4履歴へ転用した。C3発話で分類器を修正しているためC3も未見評価ではなく開発データ。保持・選択方式の一般的有効性や訂正負担の改善は示さない。

### 出典

- doc/research/distance_v1/dev_stated_range_v1/README.md:§1–5
- doc/research/distance_v1/dev_stated_range_v1/dist-C2-t0/summary.json:by_history.distance_S
- doc/research/distance_v1/dev_stated_range_v1/dist-C3-t1/summary.json:by_history.distance_S

---


## 055 D13-解釈 保持の追加だけで直る失敗と、順位付けの失敗は異なる：解釈

### スライド本文


- 保存したSの同じ履歴・候補を再採点。API0で、変更後の分岐対話を実行した結果ではない。
- C2の20/29は適用できる言明がなく、保持追加だけでは直らない。改善は述べた帯＝評価区間に集中。
- 意味・期限を無視した数値帯の転用では、課題限定5〜6mを失効後も使う誤転用の代理が生じた。


### 発表者ノート

開発診断dist-stated-range-dev-v1。V1は適用できる希望帯・受容言明・委任発話内の帯を両端acceptableとして追加、V1Rは帯内候補があればその中だけからSの式で選ぶ。C2 V0_matches_record_Sは32/32、C3は31/31（区間未定義を含むため採点分母29/28と別）。帯外4.63mは変更コスト0.400、帯内3.51mは0.460で、追加罰α×0.0037が小さいためV1でも帯外を選ぶ例がある。V2は全数値帯を意味・期限を問わず足し、C2成功9/C3成功10だが失効した課題帯を全4履歴へ転用した。C3発話で分類器を修正しているためC3も未見評価ではなく開発データ。保持・選択方式の一般的有効性や訂正負担の改善は示さない。

### 出典

- doc/research/distance_v1/dev_stated_range_v1/README.md:§1–5
- doc/research/distance_v1/dev_stated_range_v1/dist-C2-t0/summary.json:by_history.distance_S
- doc/research/distance_v1/dev_stated_range_v1/dist-C3-t1/summary.json:by_history.distance_S

---


## 056 S01 v15は、発話の意味を分けて選択LLMを支援する

### スライド本文


- **利用者の発話**：操作目標・希望・評価・撤回
- **LLM解釈＋検証**：数値・原文・対象・範囲を照合
- **意味別の台帳**：言明itemsと距離evidenceを保持
- **今回への適用判定**：対象・参照木・課題・要求系列
- **候補選択LLM**：共通入力＋全履歴＋状態→candidate_id

- Aは状態欄null、Bは実際に推定した状態。履歴・配置・候補は共通。
- 区間推定は状態形成に使う。最終候補は数式のargminではなくLLMが選ぶ。


### 発表者ノート

v15の中心比較は同じLLM・候補・共通プロンプトで状態欄だけを変えるA/B。LLM追加学習ではない。候補の幾何制約はプランナが検査するが、数値の操作目標は候補生成で保証されず、候補距離で選択LLMが確認する。提示案の実距離もA/B共通に渡す。該当ソースはfreeze_prelim_v1.jsonのSHAと一致を確認した。独立予備はsel-ab-v3＋B0、基底selector.pyのv2表記と取り違えない。

### 出典

- python-backend/plaza_backend/nextver/session.py:69-107,137-188
- python-backend/plaza_backend/nextver/stated.py:338-405
- python-backend/plaza_backend/nextver/selector.py:89-111,155-160
- python-backend/plaza_backend/nextver/presentation.py:142-155
- doc/research/nextver_v15/freeze_prelim_v1.json:files/prompts

---


## 057 S02 内部の台帳と、保存JSONを具体的に分けて見る

### スライド本文


実保存：独立予備P1／配置0の台帳。ds005の値・出所を抜粋。最終保存では後の言い直しでsuperseded（他キー省略）。

```json
{
  "statement_id": "ds005", "source_kind": "preferred_band",
  "value": {"type":"range", "a_m":3.0, "b_m":4.0},
  "source_span": "普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます",
  "target_object_id": "bench-002",
  "reference_object_id": "tree-001",
  "scope": {"objects":"all_benches", "duration":"lasting"},
  "task_id": "t001", "turn":11
}
```


### 発表者ノート

実ファイルcommitted_scene.jsonの1797行以降。元発話は『普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます。4.8mだとまだ少し遠いので、もう少し近づけてください。』。言明の原文・数値・対象・参照木・scope・task・turn等を保持する。保存された最終ファイルでは、後続の同範囲の言明ds008によってds005.statusはsupersededになっている（1826行）。この抜粋は値と出所の形式を示し、選択時点のactive状態と最終保存時点を同一視しない。status/superseded_by等の省略キーも原ファイルには残る。保存の外枠は{scene,preference_state:self.pref}。復元はこのJSONからSession.prefを戻す。

### 出典

- doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json:1797-1832
- python-backend/plaza_backend/session.py:50-54,290-301
- python-backend/plaza_backend/nextver/stated.py:124-160

---


## 058 S02-説明 内部の台帳と、保存JSONを具体的に分けて見る：説明

### スライド本文


- 内部ではPython辞書。保存時はcommitted_scene.jsonのpreference_stateに台帳全体をJSON化する。
- 保存全体をそのまま選択LLMへ渡すのではなく、今回に使う情報を別のビューへ構成する。


### 発表者ノート

実ファイルcommitted_scene.jsonの1797行以降。元発話は『普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます。4.8mだとまだ少し遠いので、もう少し近づけてください。』。言明の原文・数値・対象・参照木・scope・task・turn等を保持する。保存された最終ファイルでは、後続の同範囲の言明ds008によってds005.statusはsupersededになっている（1826行）。この抜粋は値と出所の形式を示し、選択時点のactive状態と最終保存時点を同一視しない。status/superseded_by等の省略キーも原ファイルには残る。保存の外枠は{scene,preference_state:self.pref}。復元はこのJSONからSession.prefを戻す。

### 出典

- doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json:1797-1832
- python-backend/plaza_backend/session.py:50-54,290-301
- python-backend/plaza_backend/nextver/stated.py:124-160

---


## 059 S03 選択LLMには、文脈ごとの状態をJSON文字列で渡す

### スライド本文


実送信：独立予備P1／配置0／課題2開始時／B・1回目。preference_stateは保存全体でなく選択用ビュー（他キー省略）。

```json
"preference_state": {
  "stated_by_user": [{"id":"ds005", "range_m":[3.0,4.0]}],
  "estimated_boundaries": {
    "status": "upper_side_only",
    "constraints": "U < 4.81",
    "boundary_hypotheses_m": {
      "L_range": null, "U_range": [0.0,4.75]
    }
  }
}
```


### 発表者ノート

api_calls.jsonl行7のtransport.request.messages[role=user].contentをJSONとして読んだ実例。入力にはds005の希望3〜4m、過去評価dv001（5.31mに『5.3mだとまだ少し遠いです。』）とdv002（4.81mに『4.8mだとまだ少し遠い』）がある。U<4.81を形成し、L_range:null/U_range:[0,4.75]は格子上の境界仮説の範囲。希望帯を受容帯へ同一視しない。選択入力のpreference_stateは永続JSON内の同名キー（内部状態全体）とは別の派生ビュー。ABSelectorV3.messagesはbuild_user(common,state)をjson.dumpsしてuser messageへ入れる。現行LLMの重みを追加学習しない。

### 出典

- doc/research/nextver_v15/nv15-prelim-ab-1/api_calls.jsonl:7:transport.request.messages
- python-backend/plaza_backend/nextver/selector.py:89-111
- python-backend/plaza_backend/nextver/presentation.py:142-155
- python-backend/plaza_backend/nextver/stated.py:374-405

---


## 060 S03-説明 選択LLMには、文脈ごとの状態をJSON文字列で渡す：説明

### スライド本文


- Aにも同じ履歴16項目、現在要求、配置、候補、過去の提示案の距離がある。差は状態欄。
- U_rangeは境界仮説の不確実性であり、本人の受容区間を示す数値帯ではない。


### 発表者ノート

api_calls.jsonl行7のtransport.request.messages[role=user].contentをJSONとして読んだ実例。入力にはds005の希望3〜4m、過去評価dv001（5.31mに『5.3mだとまだ少し遠いです。』）とdv002（4.81mに『4.8mだとまだ少し遠い』）がある。U<4.81を形成し、L_range:null/U_range:[0,4.75]は格子上の境界仮説の範囲。希望帯を受容帯へ同一視しない。選択入力のpreference_stateは永続JSON内の同名キー（内部状態全体）とは別の派生ビュー。ABSelectorV3.messagesはbuild_user(common,state)をjson.dumpsしてuser messageへ入れる。現行LLMの重みを追加学習しない。

### 出典

- doc/research/nextver_v15/nv15-prelim-ab-1/api_calls.jsonl:7:transport.request.messages
- python-backend/plaza_backend/nextver/selector.py:89-111
- python-backend/plaza_backend/nextver/presentation.py:142-155
- python-backend/plaza_backend/nextver/stated.py:374-405

---


## 061 S04 何を観測したかで、保持と更新の意味を変える

### スライド本文


|観測|保持・更新|後続への扱い|
|---|---|---|
|今回の操作目標|値・原文・要求系列を記録|同じ要求の共通入力へ|
|範囲付き希望|希望帯と対象・期間を記録|範囲が合えば適用|
|案への距離評価|実距離dと評価語を記録|有効な評価から境界を推定|
|言い直し・撤回・課題終了|superseded／retracted／task_ended|旧値を有効な希望へ戻さない|

- 物体または期間が不明なら保留。相対訂正・採用だけから持続的な好みや受容境界を作らない。


### 発表者ノート

preferred_bandは区間推定を更新しない。acceptance_statementは両端をacceptableの証拠にするが、帯の外が嫌いとは推定しない。同一発話由来の複数記録は同一observation_idとする。操作目標・相対的希望は同じ要求系列・同じ対象だけ。希望・受容等は同要求なら適用、それ以外は物体と期間の両軸が既知で合う必要。参照木相違は不適用、未決は保留。新しい同範囲希望は旧希望を置換。撤回は最新有効言明を撤回し、受容から作った証拠も連動撤回。課題終了ではlasting以外と例外を失効。

### 出典

- python-backend/plaza_backend/nextver/stated.py:124-215,239-321,338-405
- doc/research/nextver_v15/freeze_prelim_v1.json:files.stated.py

---


## 062 S05 開発診断では、状態追加の適合改善を確認できなかった

### スライド本文


|開発用の比較|履歴のみA|推定状態B|診断・他条件|
|---|---|---|---|
|v15開発診断|43/50|33/50|正解状態D：50/50|
|提示方法の比較|42/50|B0：42/50|B1：42/50|

- 旧v14の24対話から事前に選んだ28機会。区間あり25機会×2反復＝50採点／条件。
- 同じ元履歴と候補を使う固定比較。提示比較では成否の異なる対が0だった。


### 発表者ノート

E18：各条件全56選択、全168セル、履歴4〜25項目（上限80）。旧履歴を再利用しv15解釈で状態再構成。Aだけ成功11、Bだけ1で、11は6固有事例の反復。Dは評価側真値を入力した診断で、実抽出や学習の成績ではない。E19：同じ28機会・保存状態を再利用、共通sel-ab-v3でA/B0/B1。全条件42/50、各50対で成否差0。B1は派生した境界仮説幅を省略するため完全な同事実言い換えではない。v2の悪化が消えた原因は枠付け・説明配置・実行差を分離しておらず未確定。B1は採用しない。異時点・異提示比較を一本の改善グラフにしない。

### 出典

- doc/research/nextver_v15/dev-diag-1/report.json:by_condition,paired_B_vs_A
- doc/research/nextver_v15/present-cmp-1/report.json:by_condition,pairs
- doc/research/nextver_v15/dev_diag_results_2026-12-03.md:0,1,2
- doc/research/nextver_v15/presentation_compare_results_2026-12-03.md:0,1,3,4

---


## 063 S06 独立予備は、新しい利用者役と配置で同じ履歴を比べた

### スライド本文


- LLM利用者役8種類×未見の配置3（seed404）から24対話の元履歴を生成。
- 各元履歴の2課題で後続の初回委任を評価：48予定機会、47到達、1未到達。
- 到達した同じ履歴・配置・候補をA/Bへ入力し、それぞれ2回選択する。
- 区間あり39機会×2反復＝78採点／条件。未到達も失敗0として分母に残す。
- 選択入力の履歴は4〜25項目（上限80）。A/Bの本文は状態欄以外が一致。


### 発表者ノート

E20。実選択188セル＝47到達×2条件×2反復、技術失敗0。区間定義の到達は38機会で実対76。予定分母78と区別する。元履歴はN(no_preference)経路で生成し固定。A/Bが選択した後に会話を分岐し続ける閉ループ評価ではない。LLM利用者役が自由に発話した生成履歴を使う点は、圧縮実験の事前台本＋規則反応と異なる。人の意図ラベル確認は未実施。同利用者役・配置・反復を独立な人数として数えない。凍結nv15prelim-5aab943637c4、機会表は選択前に固定。

### 出典

- doc/research/nextver_v15/prelim_eval_plan_2026-12-03.md
- doc/research/nextver_v15/freeze_prelim_v1.json:plan,metrics
- doc/research/nextver_v15/nv15-prelim-ab-1/report.json:planned_opportunities,defined,reached,reached_defined
- doc/research/nextver_v15/nv15-prelim-hist-1/opportunities.jsonl:snapshot.common.dialogue_history

---


## 064 S07 独立予備でも、全履歴へ状態を足す利益は示されなかった

### スライド本文


|指標|A：履歴のみ|B：履歴＋状態|
|---|---|---|
|模擬区間内（予定分母）|50/78|45/78|
|U3の適切転用|10/18|10/18|
|誤転用の行動代理|6/16|6/16|

- 到達した区間定義の76対：同じ71、Bが悪い5、Bが良い0。
- 対話負担、人の満足、正式な非劣性は、この固定履歴比較では検証していない。


### 発表者ノート

区間外距離平均A0.65m/B1.05m。候補被覆76/76、明示された評価制約違反は両方0。H-p1 U3改善不支持、H-p2 U1/U2の非悪化条件（1/12以内）はA28/30・B25/30で満たさない。誤転用代理6件は同じセルで、理由では双方とも制限された距離を持ち込まず移動量最小を選んだ。その候補が偶然制限帯へ入ったため、内部の誤転用と代理を区別する。取りこぼし代理12/47のうち7はlasting/物体unknown、2は過去操作目標、3は対象限定操作の課題終了。これら代理は人の確認前。

### 出典

- doc/research/nextver_v15/nv15-prelim-ab-1/report.json:main_in_interval_over_planned,pairs_B_vs_A,by_group,behaviour_same_proxy
- doc/research/nextver_v15/prelim_eval_results_2026-12-03.md:2,3,5

---


## 065 S08 保守的な適用方針には、使えた情報を保留する側面がある

### スライド本文


|Bが悪化した固有機会|記録・方針|Aとの選択の違い|
|---|---|---|
|P1／配置1／課題1（2回）|3〜4mは前の操作目標|Bは持ち越さず、Aは持ち越す|
|P3／配置2／課題2（1回）|3m希望は物体unknown|Bは保留、Aは原文を使う|
|P7／配置2／課題1（2回）|採用2.72mは好みにしない|Bは最小移動、Aは採用距離を使う|

- 計5選択は3固有機会の反復。保留の表示自体の一般的な因果効果を確定した結果ではない。


### 発表者ノート

厳密なopp_idはP1/sim-404-1/task1、P3/sim-404-2/task2、P7/sim-404-2/task1。全てBは状態の区分を参照して最小移動を選択。候補内に模擬区間内候補はあった。H-scope-1（lastingからobjectsを推論）は採用していない。補助診断E21は全4条件22/22、E23の中立負荷+7798入力トークンでも22/22。E22の例示棚卸しは適用1機会でA既に成功、API開始条件なし。E24は絶対受容保証0/94・相対改善0/94。これらは付録で追跡し、圧縮比較への問いの変更を全履歴追加の成功として書かない。

### 出典

- doc/research/nextver_v15/prelim_eval_results_2026-12-03.md:3
- doc/research/nextver_v15/nv15-prelim-ab-1/analysis.json
- doc/research/nextver_v15/seqdiag_v1/seqdiag_results_2026-12-03.md:3-5
- doc/research/nextver_v15/seqdiag_v2/track2/track2_results_2026-12-04.md:3-4
- doc/research/nextver_v15/seqdiag_v2/common/guarantee_v2.json:prelim

---


## 066 S09 圧縮比較では、短くした履歴の欠落を状態で補えるかを問う

### スライド本文


- **観測済みの発話**：実LLMが解釈し、Pythonが検証
- **元の保存台帳**：原文・数値・範囲・有効性を保持
- **直近の窓**：現在要求の系列＋直前の完了系列1つ
- **選択用メモリ**：今回に使える情報だけを構成
- **同じ選択LLM**：F：全履歴／R：窓／C：窓＋メモリ

- R/Cは状態欄だけが異なる。現在要求・配置・候補・参照木は全条件共通。
- 窓の切り詰めは撤回ではない。評価用真値・未来の発話は状態形成・選択に入れない。


### 発表者ノート

compress-v1/v2は既存v15の意味別台帳とgate-vr-v2を利用し、新しい選好推定は足さない。window_startは要求family_idの開始を基準に、進行中系列を途中で切らず、その直前の完了系列1つを残す。実データでは直近4項目＋窓内提示案1件。現在要求のstructured欄は全条件に共通の別入力。Fは上限80まで全履歴でstate null、Rはwindowed_commonでnull、Cは同じwindowed_commonにメモリ。圧縮ではGHの履歴置換・注記は使わない。

### 出典

- python-backend/plaza_backend/nextver/compress.py:30-69,126-143
- python-backend/plaza_backend/nextver/compress_v2.py:128-140
- doc/research/nextver_v15/compress_long_v1/freeze_long_design_v1.json:window_rule,memory_rule
- doc/research/nextver_v15/compress_long_v1/stage2/input_checks.json:summary,points

---


## 067 S10 Cに送るのは、実際の台帳から構成した小さなメモリ

### スライド本文


実送信：長系列L1・E1／C。状態欄の抜粋。about・reading_guide等のキーと一部の下位キーを省略。

```json
{
 "memory_version":"compress-mem-v2",
 "preferences":[{"id":"ds001", "range_m":[2.0,3.0],
   "said":"普段はどのベンチも、木から2〜3mくらいが落ち着きます",
   "turn":4,
   "scope":{"objects":"all_benches","duration":"lasting"}}],
 "evaluation_constraints":null,
 "restrictions":[], "uncertain":[]
}
```


### 発表者ノート

L1|E1の実送信api_calls行5。現在要求は『こっちのベンチも、いい感じに配置してください。』、target bench-002。元の希望はbench-001への発話だがall_benches/lastingなので適用する。Cの入力にはturn17〜20の4項目だけあり、Fは20項目。Cは2.79mを選び、Rは3.53m、模擬区間[1.5,3.5]。評価の実例L1|E3ではevaluation_constraints.constraints='L <= 4.09、4.09 <= U'、evaluationsにdv001/実距離4.09/turn54/task t003/general/範囲回答dq001を示す。v1で落ちていた既知のscope/task/turnをv2で出す。新しい範囲の一般化ではない。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl:5:transport.request.messages
- doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl:1:snapshot.stated_items
- python-backend/plaza_backend/nextver/compress_v2.py:54-125

---


## 068 S10-説明 Cに送るのは、実際の台帳から構成した小さなメモリ：説明

### スライド本文


- 直近4項目に残っていないturn4の希望を、id・原文・数値・範囲とともに提示。
- 評価があれば境界制約と実距離・適用範囲を提示する。L_range／U_range自体は送らない。


### 発表者ノート

L1|E1の実送信api_calls行5。現在要求は『こっちのベンチも、いい感じに配置してください。』、target bench-002。元の希望はbench-001への発話だがall_benches/lastingなので適用する。Cの入力にはturn17〜20の4項目だけあり、Fは20項目。Cは2.79mを選び、Rは3.53m、模擬区間[1.5,3.5]。評価の実例L1|E3ではevaluation_constraints.constraints='L <= 4.09、4.09 <= U'、evaluationsにdv001/実距離4.09/turn54/task t003/general/範囲回答dq001を示す。v1で落ちていた既知のscope/task/turnをv2で出す。新しい範囲の一般化ではない。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl:5:transport.request.messages
- doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl:1:snapshot.stated_items
- python-backend/plaza_backend/nextver/compress_v2.py:54-125

---


## 069 S11 メモリへの非掲載と、選択器の全入力からの除外を区別する

### スライド本文


|実記録の例|監査用の台帳|Cのメモリ|
|---|---|---|
|過去の操作目標|要求・数値・原文を保持|後続の希望にはしない|
|展示中だけ5〜6m（L3・E1）|status：task_ended|null|
|いつも1〜1.5mを撤回（L3・E2）|status：retracted|null|
|木から3mが落ち着く（L3・E3）|対象・期間：unknown|uncertainに保持|

- 現在要求と直近履歴は別入力として残る。真値・未来の発話は状態形成にも選択にも入力しない。


### 発表者ノート

長系列opportunities行6〜8の実記録。L3E1はthis_taskの5〜6m希望が課題終了、L3E2はlastingの1〜1.5m希望を撤回、L3E3は3m希望をuncertainへ。操作目標は同じ要求内ならcurrent_request共通欄へ入り、直近履歴にも発話が残り得るため、メモリへ入れないことをC全入力からの除外と説明しない。restrictionsは利用者の制限の出所turnが窓内に見える場合だけ入る。本長系列8時点でrestrictions_visibleは全て0なので、非空実観測例を作らない。未確定の情報と確定した希望は別欄に示す。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl:6-8:snapshot.stated_items
- doc/research/nextver_v15/compress_long_v1/stage2/input_checks.json:points.memory_rec
- python-backend/plaza_backend/nextver/compress_v2.py:87-125
- python-backend/plaza_backend/nextver/stated.py:239-321

---


## 070 S12 短系列は、事前の対話例を同じ時点から3条件へ入力した

### スライド本文


- 人工8系列・16固有時点。台本の発話と規則の反応を、実LLMが解釈して状態を作る。
- 同じ元履歴の各時点から、同じ配置・候補・現在要求をF/R/Cへ入力する。
- 2反復で全32選択／条件。そのうち模擬区間あり14時点×2＝28を距離採点。
- Fは7〜25履歴項目、R/Cは4項目＋窓内の提示案1件。上限80でFの切詰めはない。
- v2は旧F/Rの選択を再利用。Cは入力が変わった28セルを新規取得し、不変4セルだけ再利用。


### 発表者ノート

E25はcompress-v1、seed707の8配置、全96選択。自由に話すLLM利用者役との分岐対話ではなく、あらかじめ用意した対話例の固定比較。採否や後続の配置は元履歴のまま固定。評価区間は設計者が台本の意図から決め、人の満足の真値ではない。2反復を独立の利用者・系列と数えない。E26は同じ保存状態を再解釈せずv2メモリへ構成し直す。F/Rの送信本文と生成設定の一致を確認して再利用。C新規28＋Q3O2/Q8O1の不変旧C4セル。F補助14回の再取得も事前固定。

### 出典

- doc/research/nextver_v15/compress_v1/plan_compress_2026-12-04.md
- doc/research/nextver_v15/compress_v1/nv15-compress-hist-1/opportunities.jsonl
- doc/research/nextver_v15/compress_long_v1/stage2/short_input_checks.json
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:2-3

---


## 071 S13 短系列では、Cが直近履歴の適合低下を回復した

### スライド本文


|条件|模擬区間内|取得の扱い|
|---|---|---|
|F：全履歴|28/28|旧結果を再利用|
|R：直近のみ|2/28|旧結果を再利用|
|C v1（参考）|25/28|旧版の結果を保持|
|C v2|26/28|新規28＋不変の旧4セル|

- v2のC対R：改善24・悪化0。Fとの差2セルは範囲不明の1時点×2反復。
- v1から成功へ変わったのはQ7・O1の1回目だけ。異時点取得の比較である。


### 発表者ノート

短C v2は26/28、旧C v1は25/28として残す。Q7O1 r0は2.57m区間外から4.97m区間内へ。v2で既知の評価scopeが出力されるようになったが、異時点の取得でscopeだけの一般的因果効果を確定しない。F補助14回は14/14で旧候補・成否と一致。同時に全条件を取り直した比較ではない。Q8O2の2反復はunknown範囲を未確定として使わない方針による差。C v2の区間外距離平均0.33m、F0、R3.13m。代理誤転用F0/R4/C0だがR4は偶然例外帯へ入った最小移動で内部誤利用と同じでない。

### 出典

- doc/research/nextver_v15/compress_v1/nv15-compress-sel-1/report.json:main,pairs,per_opportunity
- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-short-1/report_short_v2.json:main_C_v2_with_reused_F_R
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:3

---


## 072 S14 長系列では、要求切替・撤回・例外を含む3系列を固定した

### スライド本文


|条件|長系列の設定|
|---|---|
|元履歴|人工3系列、8固有時点（区間あり6）|
|全選択／距離採点|2反復で16選択／条件、6×2＝12採点|
|履歴と窓|F：20〜70項目、R/C：4項目＋提示案1件|
|取得|全48選択を同時期に新規取得|

- 同じ元履歴・候補を比較し、選択後の対話は分岐させない。必要発話は全時点でFに残る。
- 真値は台本から定義した模擬区間。人の有効性・自然な対話の訂正負担の評価ではない。


### 発表者ノート

E27。seed808の配置5/17/19、L1/L2/L3。実LLM解釈73発話、送信74（タイムアウト1回再試行）。F手番は20,44,70／29,67／31,45,66。上限80以内で必要な発話が残ることをinput_checksで確認。R/Cは状態欄以外一致、未来発話/真値漏れ0、撤回/失効値再出現0、構成欠落0。元履歴は台本＋規則反応＋実LLM解釈、no_preference数理選択で履歴化したため数値要求5件は満たされず訂正後却下。すべての条件がこの同じ履歴を見る。解釈しやすい人工台本で実状態が仮状態と一致した可能性も限界。

### 出典

- doc/research/nextver_v15/compress_long_v1/plan_long_2026-12-04.md
- doc/research/nextver_v15/compress_long_v1/stage2/input_checks.json:summary,points
- doc/research/nextver_v15/compress_long_v1/stage2/freeze_preselect_v1.json
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:2,8

---


## 073 S15 長系列もCはRを回復したが、全履歴Fを上回らない

### スライド本文


|条件|模擬区間内|区間外距離の平均|
|---|---|---|
|F：全履歴|12/12|0.00m|
|R：直近のみ|4/12|0.26m|
|C：直近＋メモリ|10/12|0.01m|

- C対Rの改善6セル＝3固有時点×2反復。悪化0。
- C対Fの悪化2セル＝範囲不明の1固有時点×2反復。統計的同等性は主張しない。


### 発表者ノート

全48選択新規。適切転用4時点のC/Fは8/8、区間定義のある制限・失効L2E1もC/F2/2。Rが成功したL1E3/L2E2は移動量最小が偶然区間に入った。代理誤転用は制限帯14セルで全条件0、無証拠4セルの0.5m超移動も0。反復間の候補不一致0。候補被覆12/12。長系列のC-F差16.7ポイントは探索上5ポイントの目安を超えるが、正式な検定・非劣性基準ではない。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json:main,pairs,per_opportunity
- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:3

---


## 074 S16 残った差は、範囲不明の希望を保留した1時点

### スライド本文


|L3・E3|選んだ距離|模擬区間[2.5,3.5]|
|---|---|---|
|F：全履歴|2.94m（2反復とも）|区間内|
|R・C|3.54m（2反復とも）|上端から0.04m外|

- 「木から3mくらいが落ち着く」は、希望として記録したが、対象・期間が不明。
- Cはuncertainに情報を残し、今回に使わず最小移動を選んだ。Fは原文から使った。
- 0.04m外が2/12＝16.7ポイント差になる。境界や許容差を後から変更していない。


### 発表者ノート

opportunities行8 snapshot.stated_items ds006はpreferred_band/point3m、scope.objects/duration unknown、status active、turn50、about bench001。C preference_state.uncertainには意味・原文・値・範囲が残る。よって記録欠落でもメモリ構成欠落でもない。操作目標としての3m記録ds007等とは別。Fは2.94mを選択、R/Cは3.54m。範囲不明を一般へ昇格させない設計の得失。短Q8O2にも同型差。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl:8:snapshot.stated_items
- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl:L3|E3
- doc/research/nextver_v15/compress_long_v1/stage2/input_checks.json:points[L3|E3]

---


## 075 S17 入力合計29.0%減と、状態による適合回復を分ける

### スライド本文


|長系列8時点×2反復|入力prompt_tokens合計|F比|
|---|---|---|
|F|93,698|基準|
|R|60,758|35.2%減|
|C|66,564|29.0%減|

- Cで30%以上減った4/8時点：Rも成功2、メモリnull1、C失敗1。
- CがRを回復した3時点でも8.2%・25.9%・13.7%は減った。両立不能という意味ではない。


### 発表者ノート

合計の比であり、時点別削減率の単純平均ではない。C−Rの実測メモリ増分はメモリあり6時点428〜594tokens、null2。30%以上時点はL1E3 35.8、L2E2 37.5、L3E2null34.7、L3E3失敗38.8。CがRを回復したのはL1E1 8.2、L1E2 25.9、L2E1 13.7。訂正した表現は『30%以上の入力削減と、CによるRの適合回復は、同じ時点では観測されなかった』。短v1の入力削減5.2%を短v2の測定値として書かない。raw selectionsからtokens合計を再計算し一致を確認。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json:inputs_by_point,eval_point_api
- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl:prompt_tokens
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:4

---


## 076 S18 評価時点の選択費用は、設定単価の台帳推計で27.9%減

### スライド本文


|長系列16セル／条件|選択費用|遅延の平均|
|---|---|---|
|F|$0.1959|2.52秒|
|R|$0.1295|2.29秒|
|C|$0.1413|2.53秒|

- 実測した入出力トークン×保存した設定単価。請求実績ではなく、キャッシュ割引も反映しない。
- 解釈・状態形成の費用は別。選択入力の削減だけで、運用全体の費用利益とは言わない。


### 発表者ノート

raw選択記録の合計はF0.195926/R0.129476/C0.141268USD、C-F比27.897%。入力93698/60758/66564、出力853/796/814。48回すべてgpt-6.2-sol応答、技術失敗・再試行0。cached_tokens合計F46825/R30355/C40730は記録のみで、2回目反復・共通前置きを含む。運用キャッシュ率や請求割引の検証ではない。実解釈は74送信で0.659146USD（成功73、タイムアウト1の最悪値予約0.0299含む）。短v1は入力5.2%・選択台帳費用4.9%減の別条件。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json:eval_point_api,interpretation_actual
- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl:cost_usd,latency_ms
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:5

---


## 077 S19 状態形成を含む利益は、費用配分とキャッシュ前提に依存する

### スライド本文


|全提案経路のモデル試算|3系列の累積純額／系列|
|---|---|
|解釈を共通処理とする（配分0）|+$0.050〜0.051|
|状態用の追加部分を配分|−$0.017〜−0.021|
|観測した解釈費用を全額負担|−$0.16〜−0.19|

- 評価時点以外は、各系列22提案の推定入力で累積するモデル。閉ループ総費用の実測ではない。
- 表はキャッシュ割引なし。未確認の90%割引シナリオでは、共通処理の場合も負になる。


### 発表者ノート

実解釈費用0.659146USDを発話番号へ対応付け、各提案時点までの選択削減から状態形成配分を引く。反復を利用回数に数えない。表の正確値L1: +0.0508/-0.0179/-0.1625、L2:+0.0499/-0.0173/-0.1567、L3:+0.0512/-0.0213/-0.1881。厳密な上下限ではなく配分感度のシナリオ。候補2件以上のみの保守基準では9〜11選択で共通+0.0162〜0.0245、追加配分負、全額負。50%割引仮定で共通+0.0144〜0.0180、90%で共通-0.008〜-0.014。実請求・運用キャッシュは未確認。旧損益分岐22〜71回は評価時点2回のみ利用と数えたため撤回し流用しない。今回の研究実行費1.511558USDを運用総費用へ混ぜない。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json:costs_prefix_model_estimate
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:5
- python-backend/analysis/nextver_compress_long.py:prefix_costs
- doc/research/nextver_v15/compress_v1/compress_results_2026-12-04.md:補足訂正②

---


## 078 S20 支持されたのは、切り詰めた文脈での判断回復とその限界

### スライド本文


**確認できた範囲**

- 明示情報の意味・範囲・有効性を台帳で管理する。
- 同じ元履歴を短くした条件で、状態が失われた情報を補う。
- 短C26/28、長C10/12。範囲不明の保留差も残る。

**支持されない／未検証**

- 全履歴へ状態を足す適合改善、全履歴を上回る品質。
- 構造化形式自体の優位、同入力予算の直近履歴との比較。
- 自由対話の訂正負担、人の満足、一般的な総費用利益。


### 発表者ノート

全履歴A/Bと圧縮C/Rは別の問いであり、圧縮の回復で独立予備の負の結果を相殺しない。人の実験は中止とも準備完了とも決めていない。修論の中心を、数値学習の優位、適用条件を管理する記憶、編集支援システムの開発評価のどこに置くか相談する。未見系列・同事実の自然言語メモリ・同入力予算R・範囲不明の確認方策・閉ループ・人の意図ラベル・費用実績は未検証。旧重みと距離数理の負の結果/H3不支持も研究全体として保持する。

### 出典

- doc/research/nextver_v15/prelim_eval_results_2026-12-03.md:5-6
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md:6,8
- doc/research/nextver_v15/compress_v1/compress_results_2026-12-04.md:6-7

---


## 079 Z01-1 既存研究・本研究の観測・不足する比較を対応させる（1/2）

### スライド本文


|既存研究で既にできること|本研究で検証したこと|独自性に不足すること|
|---|---|---|
|編集・訂正からの選好形成|固定極性重みと距離証拠の機構|自然な訂正の情報を使う比較|
|文脈付き記憶・例外・更新|対象/課題/期限を明示した適用|同事実の文章メモリとの比較|
|記憶検索と入力短縮|直近窓から失う判断の回復|同入力予算の履歴との比較|


### 発表者ノート

差分候補を確立した新規性や優位性として説明しない。論文の異なる課題の成績と本研究の配置成績は直接比較しない。研究全体の学術的な主張は、手法の記述と観測の範囲を整合させて決める。

### 出典

- https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html
- https://arxiv.org/html/2404.15269v3 §2–4・Algorithm1・Appendix C
- https://www.ieeeismar.net/2026/papers/ PS14・1728
- https://arxiv.org/html/2610.02023v1 §2.2–2.3・§3・§5・§7
- https://arxiv.org/html/2608.13454v1 §4–5・Appendix B
- https://doi.org/10.1145/3830398.3830532（出版情報は著者公開本文で確認）
- https://aclanthology.org/2026.emnlp-main.1040/
- https://2026.emnlp.org/program/main_papers/
- https://arxiv.org/html/2603.16557v3 §3–6・Table1–2
- evidence/old_weights.md
- evidence/distance.md
- evidence/state_compression.md

---


## 080 Z01-2 既存研究・本研究の観測・不足する比較を対応させる（2/2）

### スライド本文


|既存研究で既にできること|本研究で検証したこと|独自性に不足すること|
|---|---|---|
|人の編集負担や主体感の評価|人工入力・LLM利用者役の診断|本人の反映感・訂正負担の検証|


### 発表者ノート

差分候補を確立した新規性や優位性として説明しない。論文の異なる課題の成績と本研究の配置成績は直接比較しない。研究全体の学術的な主張は、手法の記述と観測の範囲を整合させて決める。

### 出典

- https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html
- https://arxiv.org/html/2404.15269v3 §2–4・Algorithm1・Appendix C
- https://www.ieeeismar.net/2026/papers/ PS14・1728
- https://arxiv.org/html/2610.02023v1 §2.2–2.3・§3・§5・§7
- https://arxiv.org/html/2608.13454v1 §4–5・Appendix B
- https://doi.org/10.1145/3830398.3830532（出版情報は著者公開本文で確認）
- https://aclanthology.org/2026.emnlp-main.1040/
- https://2026.emnlp.org/program/main_papers/
- https://arxiv.org/html/2603.16557v3 §3–6・Table1–2
- evidence/old_weights.md
- evidence/distance.md
- evidence/state_compression.md

---


## 081 Z02 支持された観測と、支持されなかった結果を両方残す

### スライド本文


**支持された範囲**

- D1：直接方式が同形の数理効用で小さいgap。台本・評価仮定に依存。
- 数理：距離推定と範囲分離は2seedで成立。
- 圧縮：事前に作った同じ元履歴で、状態が直近窓の情報欠落を補った。

**不支持・未評価**

- D2：履歴LLMへの一般的優位なし。
- H3は2回不支持、v14 Sは暫定改善基準未達。v15独立予備はAよりBが低い。
- 全履歴より高品質、表現形式自体の優位、一般的総費用利益、人への有効性は示していない。


### 発表者ノート

数理条件の成功を実LLMや人の成功へ置換しない。全履歴へ状態を追加する問いと、短い履歴の欠落を補う問いも別である。失敗と設計上の保留の得失を修論に残す。

### 出典

- evidence/old_weights.md §1 O09–O12
- evidence/distance.md §6–9
- evidence/state_compression.md §5–9

---


## 082 Z03 修論の中心と必須比較を、現在の証拠から相談したい

### スライド本文


- 中心の主張をどこに置くか：数値による選好学習、適用条件を管理する選好記憶、編集支援システムの開発・評価。
- その主張に何が必須か：F/R/C・数理アブレーションで足りる部分と、文章メモリ・同入力予算履歴等が必要な部分。
- 残り期間をどう使うか：追加検証の目的・必要性・実施可能性を定め、執筆との配分を決める。
- 人実験は実施も中止も前提にしない。何を確認できれば研究の主張が強くなるかから判断する。


### 発表者ノート

新しい実験を決め打ちしない。残り日程を方法追加の数で埋めず、主張を支える必要最小限の検証と執筆の配分を相談する。

### 出典

- doc/14_current_status_2026-12-02.md §1
- doc/human_study_v2/README.md
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md §8

---


## 083 A01 旧重みの投影と優先選択を、実装の順序で読む

### スライド本文


    Π_cap(v) = v  （‖v‖₂ ≤ cap）
    Π_cap(v) = cap × v / ‖v‖₂  （それ以外）


- cap=1。差分の成分選別mは、有効な根拠・操作との関連・同じepisode・極性との方向整合を調べる。
- 最終重みは特徴ごとに課題方針の非0→成立評価の非0→一般を選び、その後でベクトルを投影する。
- 直接方式のα=0.3は固定係数。利用者が本当に持つ好みの強さを推定した値ではない。


### 発表者ノート

差分の更新方向にsを掛け直さない。sは方向guardとして用いる。課題終了でtask/evaluationを失効させる。

### 出典

- archive/v12D2-590d1f42d533/python-backend/plaza_backend/learners.py:29–34,120–187,285–328,445–454

---


## 084 A02 距離コストは、下側と上側を別々に場合分けする

### スライド本文


|証拠の状態|下側コスト|上側コスト|
|---|---|---|
|両側の仮説範囲を使える|平均_H (L−d)₊|平均_H (d−U)₊|
|片側のみ・範囲が未限定|(min_H L−d)₊|(d−max_H U)₊|
|その側に情報がない|0|0|

- P_Eは左右のコストの和をスケールs=1mで割る。
- no_evidence／conflict／unsupportedでは個人化コスト0。矛盾を下位層への切替で隠さない。


### 発表者ノート

下側平均はL側の情報があり、L_leまたはU_ltが仮説範囲を区切る場合。上側平均はU側に情報があり、U_geまたはL_gtが区切る場合。両側を常に一様平均する実装ではない。格子は0〜15m、0.25m刻み。

### 出典

- archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:256–320
- evidence/distance.md §2

---


## 085 A03 ゲート・例示・入力負荷では、利益を判定できなかった

### スライド本文


|実験|観測|解釈|
|---|---|---|
|E21 ゲート/履歴制御|4条件すべて22/22|天井。対象指定を制限とする偽陽性|
|E22 例示情報の棚卸し|使える1機会でAが2/2成功|利益を判定できずAPIを開始せず|
|E23 中立な入力負荷|全4条件22/22、入力+7,798|今回の負荷でAが崩れなかった|


### 発表者ノート

E21は11固有機会×4条件×2。E22は7組=適用1・課題限定2・保留4。E23は短9〜29/負荷59〜79手番で、長さと証拠からの距離が同時に変わり純粋な長さの因果効果ではない。gate-vr-v2は限定語必須ではなく、操作対象指定と利用者が述べた転用制限を区別する修正。

### 出典

- doc/research/nextver_v15/seqdiag_v1/seqdiag_results_2026-12-03.md
- doc/research/nextver_v15/seqdiag_v2/track1/summary.json
- doc/research/nextver_v15/seqdiag_v2/track2/nv15-track2-sel-1/report.json

---


## 086 A04 保証付き介入は、今ある証拠から改善できる候補がなかった

### スライド本文


- 独立予備の保存A選択94セルで、絶対受容保証0/94、Aに対する相対改善0/94。新しい選択APIは使わない解析診断。
- 内訳：証拠なし64、片側の評価のみ26、Aと受容点の間に候補なし4。
- 系列診断は絶対保証4（候補精度で判定不能）、相対改善0。
- 今回0であった理由は観測された証拠と候補の組合せ。保証付き介入が一般に不可能とは言わない。


### 発表者ノート

「Aが評価制約を満たすなら相対改善は構造上不可能」は一般には誤りとして撤回。整合する連続区間全体で、絶対保証と元LLM案との差を別に定義した。

### 出典

- doc/research/nextver_v15/seqdiag_v2/common/guarantee_v2.json
- doc/presentations/2026-12-08_copy_ready/manuscript_appendix.md A25

---


## 087 A05 PrefEval：提示形式と後続利用を評価する

### スライド本文


- ICLR2025本会議。1,000固有の選好・質問を3表現に展開し、20話題・3,000例を評価する。
- 明示文・選択への反応・人物設定の対話→無関係な会話→最終質問。生成と四択を採点する。
- Zero-shot／Reminder／RAG等を比較。GPT-4oの旅行/レストラン・10ターンでは0.07→0.98（Reminder）。
- 保持形式は条件で異なり、共通台帳の保存法は提案しない。距離境界・撤回・配置判断、人の満足は本研究から未比較。


### 発表者ノート

数値は10ターン・約3k tokensの旅行/レストラン生成課題に限定し、全モデル/話題の値にしない。RAGは類似会話交換を検索して追加。微調整比較もある。

### 出典

- https://proceedings.iclr.cc/paper_files/paper/2025/hash/28a46044775d97a4efcbcf14e7f13209-Abstract-Conference.html
- https://proceedings.iclr.cc/paper_files/paper/2025/file/28a46044775d97a4efcbcf14e7f13209-Paper-Conference.pdf §2–3・Table2

---


## 088 A06 LongMemEvalは、索引・検索・読み取りを別々に診断する

### スライド本文


- Wu et al.／ICLR2025本会議。日時付き会話から500問で抽出・複数会話推論・更新・時間推論・保留を評価。
- 会話→(key,value)索引→質問と時間範囲で検索→時系列に並べてLLMが回答する。
- Value=Round・Top10で、keyを原文のみ→原文＋事実にするとRecall@10が0.692→0.784、GPT-4o回答正確度が0.670→0.720。
- 要約や事実だけへの置換には情報損失もあり、短ければ常に有利ではない。特定のディスク保存形式は断定しない。
- 本研究は保存・適用・最終選択を分けて診断する点が重なるが、QAでの優位や長期運用は未比較。


### 発表者ノート

LONGMEMEVAL_M、Table3の条件限定値。キー拡張・時間検索・Chain-of-Note等の設計を比較。商用サービス性能は論文時点の設定であり現在の性能の主張ではない。

### 出典

- https://proceedings.iclr.cc/paper_files/paper/2025/hash/d813d324dbf0598bbdc9c8e79740ed01-Abstract-Conference.html
- https://proceedings.iclr.cc/paper_files/paper/2025/file/d813d324dbf0598bbdc9c8e79740ed01-Paper-Conference.pdf §3–5・Table3

---


## 089 A07 Lost in Simulationは、LLM利用者役と人の結果のずれを調べた

### スライド本文


- Seshadri et al.／ACL2026本会議Long。固定GPT-4o支援者に、LLM利用者役または人が小売タスクを依頼する。
- 全115課題×3回で利用者モデルを変えると、成功率は67.0%〜75.9%。
- 人との比較は別の難度別18課題、4か国の参加者が各4課題。115課題の率と直接並べない。
- 難度による過大/過小推定、質問頻度・丁寧さ等に差がある。記憶保存法の提案ではなく代理評価の監査。
- 本研究の人への一般化を留保する根拠。英語小売・支援者1モデルの結果を日本語3D配置の補正係数には使わない。


### 発表者ノート

成功は要求操作と必要情報の達成であり満足ではない。全模擬実験が無価値という結論ではない。公式PDFの会議・巻・頁を確認し、書誌HTMLは今回取得できなかった。

### 出典

- https://aclanthology.org/2026.acl-long.2192.pdf §3–4・Limitations

---


## 090 A08 AdaPA-Agentは、対話との整合度を選好の相対強度にする

### スライド本文


    C_i = [元の好み → 文脈に合う言い換え → 具体例]
    s_i = 平均_D f(C_i,D)　／　ω_i = s_i / Σ_j s_j


- Nie et al.／NeurIPS2025 Main。文章の好みと、現在対話の言い換え集合の整合度を採点・正規化する。
- LLMパラメータを追加訓練する方式ではない。保持するのは好みの文章・鎖・相対重みで、保存ファイル形式は未確認。
- 旧直接方式w=Π(αs)の固定極性値とは違う。ただしωも本人の真の強さの直接測定ではなく、整合度に基づく代理。


### 発表者ノート

§4.1 Eq1/3/4。採点尺度は本文1〜10、付録0〜10と記述に差があるため端点を強調しない。著者コードは未確認。

### 出典

- https://proceedings.neurips.cc/paper_files/paper/2025/hash/964b1c8dd5667fd647c09c8772829fd1-Abstract-Conference.html
- https://proceedings.neurips.cc/paper_files/paper/2025/file/964b1c8dd5667fd647c09c8772829fd1-Paper-Conference.pdf §4.1

---


## 091 A09 AdaPAの重みは、幾何候補ではなく次トークン分布に作用する

### スライド本文


    P_mix(w_k) = Σ_i ω_i Q_i(w_k | 出力接頭辞, 現在対話, C_i)


- §4.2 Eq5・Algorithm1は、好みごとの次トークン分布の線形混合として説明する。
- 映画推薦・上限5手番のRSR：ReAct49.60%、AdaPA67.24%。Web複数ターンの機能選択精度：0.718→0.917。
- 課題・指標が異なり本研究と直接比較しない。シミュレーション、追加呼出し費用、領域一般化が限界。
- 注意：Eq7〜8の正規化幾何平均をEq5の算術混合と同値とは再主張しない。著者実装がどちらかは未確認。


### 発表者ノート

主要実験は上位2好み、ローカルLlama3.1-8B-Instructの次トークン分布。Eq7/8の逆向きKL最小化は一般に幾何平均となり、算術混合と同値ではない。この数式上の照合は本調査の指摘であり、著者実装を断定するものではない。

### 出典

- https://proceedings.neurips.cc/paper_files/paper/2025/file/964b1c8dd5667fd647c09c8772829fd1-Paper-Conference.pdf §4.2・Table1/3・Appendix B/F
- evidence/research_adapa.md

---


## 092 A10 実装が動くことと、人の役に立つことを分ける

### スライド本文


- v12手順1〜19は2026-11-26の利用者申告で確認済み。実装者の直接観察とは別。現行distance版の手動表示は未確認。
- 通信・二重採用・保存復元・共通候補・予算制御の技術確認は、有効性の比較実験とは別に記録する。
- v14はC0/C1を通過しC2/C3を完了。v15の意図ラベル・新しいペルソナのhuman_checksは未確認のまま。
- 人の実験は約10名×20分の草案。所属先手続き・承認・研究者の通し確認を含め、実施は相談して決める。


### 発表者ノート

技術台帳T01–T11。初期表欄が空という理由だけでv12の手動未実施と結論しない。自動試験や文書の準備完了を人の比較評価の実施と呼ばない。

### 出典

- doc/unity_manual_check_2026-11-26.md
- doc/presentations/2026-12-08_copy_ready/manuscript_appendix.md A30
- doc/human_study_v2/README.md
- doc/research/nextver_v15/README.md

---


## 093 A11 元資料の日時・版・分母を、最新の保存結果へ合わせる

### スライド本文


- 初期Bの実行日は未記録。設定版名から11/21〜22の実行と断定しない。
- v14途中50/72の図から、完了したC2/C3の8/66・10/66・49/66・33/66へ更新。
- 再採点E17の分母はC2=29、C3=28。両方29としない。H履歴1〜24、M新規1〜5＋文章メモも区別。
- D2は重複行を修正したreport_v2を使用する。旧原稿の優位や未実装の記述は、その作成時点と比較条件を限定する。


### 発表者ノート

詳しい訂正表はcorrections_and_unconfirmed.md。既存の原本は変更していない。

### 出典

- evidence/old_weights.md §2
- evidence/distance.md §10
- evidence/state_compression.md §10
- doc/presentations/2026-12-08_manual_powerpoint_guide.md §1

---


## 094 A12 未確認を埋めず、主張と今後の判断に残す

### スライド本文


- 同事実の文章メモリ、同入力予算の直近履歴、未知系列での一般化、現方式の人との自由対話は未比較。
- 請求額・運用キャッシュ率は未確認。損益分岐22〜71回は撤回し、接頭履歴の配分モデルへ置換する。
- 関連研究のファイル保存形式を本文から読めない場合は未確認。AdaPAの式の不整合も未解消として記録。
- PowerPointアプリ上での実表示・実機投影は未確認。指定W3フォントは環境で実在を確認して使用した。


### 発表者ノート

新しい研究API、実験、方式変更、コミット、公開を行っていない。元スライドと研究原本は保持。

### 出典

- evidence/state_compression.md §10
- evidence/research_adapa.md
- research_selection.md

---


## 095 EX01 全実験索引 E01〜E03

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E01 重み更新の共通記録|構造化・30判定/方式|理想ラベル一致3/14/16/12（各30）|
|E02 net_delta比較|構造化・40判定×5|N4 FAIL、既定より悪化5件|
|E03 初期B・模擬|構造化・主比較12|gap 明示.120／なし.197|


### 発表者ノート

id: E01
appendix: A03
name: 学習方式の共通記録比較（重み更新）
version: config mvp-2026-11-19-v4
runs: learner_comparison
date: 2026-11-19
data_type: structured
series_users_layouts: 3 配置 × 9 シナリオ＝27 採用記録（S4 は理想ラベル 2 通り）
unique_opportunities: 27 記録（30 判定）
repeats: 決定的（1）
score_denominator: 30 判定／方式 × 4 方式
turn_unit_and_range: 該当なし（LLM の選択入力なし）
window_rule_and_cap: 該当なし
reuse: 同じ採用記録を 4 方式へ再生（記録は no_update のセッションで 1 回作成）
cost_definition: API 0
finding: 理想ラベルとの一致 no_update 3・分離なし 14・guard あり 16・guard なし 12（各 /30）
limitation: 重みの照合だけで後続提案の評価を含まない。理想は設計者ラベル。統計的主張なし
sources: doc/experiments/learner_comparison/README.md・summary.csv
verified: 一致数 3/14/16/12・30 判定
data_type_label: 構造化（採用記録・固定シナリオ・模擬）

id: E02
appendix: A03
name: net_delta（案A）と既存方式の比較
version: config mvp-2026-11-21
runs: net_delta_comparison
date: 2026-11-21
data_type: structured
series_users_layouts: 採用記録（S・R・RT 群）
unique_opportunities: 37 固有記録（理想の仮定を含め 40 判定）
repeats: 決定的（1）
score_denominator: 40 判定 × 5 方式＝200 行
turn_unit_and_range: 該当なし
window_rule_and_cap: 該当なし
reuse: 共通の採用記録を 5 方式へ再生
cost_definition: API 0
finding: 事前登録の N4（後続候補が既定より悪い記録 0 件）は FAIL（5 件）
limitation: 200 行を独立実験と数えない。真意の仮定（一時的／好み変化）は記録から決まらない
sources: doc/experiments/net_delta_comparison/README.md・judgements.csv・followup.csv
verified: 200 行・37 固有記録・5 方式・N4 5 件
data_type_label: 構造化（採用記録・固定シナリオ・模擬）

id: E03
appendix: A04
name: 初期 B 比較（後続の曖昧要求、模擬）
version: config mvp-2026-11-21-v6、interpreter mock-rule-v4
runs: b_comparison（tuning／evaluation）
date: 2026-11-21
data_type: structured
series_users_layouts: 評価用配置 L2〜L5 × 好み 3（shade・avoid・center）
unique_opportunities: 12 主機会（S_rel）
repeats: 決定的（1）
score_denominator: 12（主比較 S_rel）
turn_unit_and_range: 該当なし（規則解釈、LLM なし）
window_rule_and_cap: 該当なし
reuse: 固定入力の再生と分岐の数理を別表
cost_definition: API 0
finding: 主比較 gap：明示 0.120・なし 0.197、悪化 0/12（事前登録 C1〜C4 を満たす）
limitation: 改善は一部の配置に集中。評価効用と真値が同じ 2 特徴の模擬で、特徴モデルの妥当性は未検証
sources: doc/experiments/b_comparison/README.md
verified: 0.120・0.197・0/12
data_type_label: 構造化（採用記録・固定シナリオ・模擬）

### 出典

- doc/experiments/learner_comparison/README.md
- summary.csv
- doc/experiments/net_delta_comparison/README.md
- judgements.csv
- followup.csv
- doc/experiments/b_comparison/README.md

---


## 096 EX02 全実験索引 E04〜E06

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E04 初期B・実LLM構造化|固定入力・主比較12|gap 履歴.0042／明示.1202|
|E05 初期B・自然言語|固定入力20試行|解釈を通す比較、E04と別|
|E06 初期45分岐対話|LLM利用者役・15組|履歴7/7/1、明示1/12/2|


### 発表者ノート

id: E04
appendix: A05
name: 初期 B の実LLM 比較（構造化トラック）
version: config mvp-2026-11-21-v7＋evaluation_sol、hist-select-v1
runs: eval-structured-evaluation
date: 実行日未記録（設定版名から推測しない）
data_type: fixed_nl
series_users_layouts: 評価用配置 × 好み × シナリオ（総 64 試行）
unique_opportunities: 64 試行（主比較 S_rel は 12）
repeats: 履歴LLM 2 回（他条件は決定的）
score_denominator: 主比較 12（総 64 試行と混ぜない）
turn_unit_and_range: 実送信の履歴長は未保存（生の API 本文を保存していない）
window_rule_and_cap: 履歴の上限 30（凍結設定 config_v7_2026-11-21.json）
reuse: 前段の模擬の固定入力を再利用
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：128 API・$1.094852
finding: 主比較 S_rel の gap：履歴LLM 0.0042・明示 0.1202・なし 0.1972。履歴LLM 対 なし 8 勝 1 分 3 敗（負け率の既定基準は未達）
limitation: 評価効用は模擬。現在の方式とは別の版
sources: doc/experiments/b_llm_comparison/eval-structured-evaluation/{meta.json,report.json}
verified: 64 試行・128 API・$1.094852・gap 3 値・8/1/3
data_type_label: 固定の自然言語入力（実LLM の解釈・選択）
review_correction: 元索引の日付は実行日の確認にならない。ガイド第1節に基づき訂正。

id: E05
appendix: A05
name: 初期 B の実LLM 比較（自然言語トラック）
version: config mvp-2026-11-21-v7＋evaluation_sol、interp-prompt-v2
runs: eval-nl-evaluation
date: 実行日未記録（設定版名から推測しない）
data_type: fixed_nl
series_users_layouts: 好み 3 × シナリオ 3 ほか（総 20 試行）
unique_opportunities: 20 試行
repeats: 1
score_denominator: 20
turn_unit_and_range: 実送信の履歴長は未保存
window_rule_and_cap: 履歴の上限 30（凍結設定 config_v7）
reuse: 構造化トラックの入力に対応する自然言語版
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：96 API・$0.425672
finding: 自然言語の解釈を通しても比較を実行（主結果は E04 と別欄）
limitation: 試行数が少ない。解釈器の言い換えへの頑健性は限定的
sources: doc/experiments/b_llm_comparison/eval-nl-evaluation/{meta.json,report.json}
verified: 20 試行・96 API・$0.425672
data_type_label: 固定の自然言語入力（実LLM の解釈・選択）
review_correction: 元索引の日付は実行日の確認にならない。ガイド第1節に基づき訂正。

id: E06
appendix: A06
name: 初期ペルソナ 45 対話（3 条件の分岐対話）
version: config v7、gpt-6.2-sol、personas v0
runs: eval-persona-sol-1
date: 2026-11-21
data_type: branching_dialogue
series_users_layouts: 5 ペルソナ × 3 配置 × 3 条件 × 1 試行＝45 対話
unique_opportunities: 15 組（ペルソナ × 配置）
repeats: 1
score_denominator: 15 組（対話単位の ΔU*）
turn_unit_and_range: 利用者役の意思決定ターン 最大 10／対話（平均 6.9〜8.1）。選択器への実送信の履歴長は未保存
window_rule_and_cap: 履歴の上限 30（凍結設定 config_v7。run 内に設定の写しは無い）
reuse: なし（後に E07 で同じログを再分析）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：推定 $3.27
finding: 履歴LLM は 7/7/1 で基準を満たした。明示は 1/12/2。復元後、明示の最初の任せ案は 13/13 で好み利用なしと同じ候補（E07）
limitation: 「uncertain の失効が主因」という初版の説明は採用しない（E07 の訂正）。同系モデルの利用者役、1 試行
sources: doc/experiments/persona_dialogue/README.md、doc/research/state_formation/README.md
verified: 45 対話・5×3×3×1・$3.27・最大 10 ターン
data_type_label: 分岐対話（LLM の利用者役が自由に話す）

### 出典

- doc/experiments/b_llm_comparison/eval-structured-evaluation/{meta.json,report.json}
- doc/experiments/b_llm_comparison/eval-nl-evaluation/{meta.json,report.json}
- doc/experiments/persona_dialogue/README.md、doc/research/state_formation/README.md

---


## 097 EX03 全実験索引 E07〜E09

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E07 再分析・F1〜F16|固定シナリオ／再分析|逆向き案39/118→0/117|
|E08 抽出診断A|期待根拠15|残存7、LLM未出力8|
|E09 抽出/範囲v3・v4|固定自然言語|開発15/15、未見23/23|


### 発表者ノート

id: E07
appendix: A07
name: 状態形成・訂正整合の再分析と固定シナリオ F1〜F16
version: 凍結設定 config_v7 で復元、v8（必須条件）
runs: state_formation（復元・fixed-scenarios-v1/v2/v3）
date: 2026-11-25
data_type: reanalysis
series_users_layouts: 既存 45 対話（86 発話に下書きラベル）＋固定シナリオ F1〜F16 × L1〜L5
unique_opportunities: 提案 201・最終効用 45（復元）、固定シナリオ 80
repeats: 決定的
score_denominator: 必要な学習 112／不要な学習の機会 196（固定シナリオ、方式表の定義）
turn_unit_and_range: 元 run のまま（追加の選択なし）
window_rule_and_cap: 元 run（config_v7、上限 30）
reuse: 45 対話のログ・候補ハッシュを再利用
cost_definition: API 0
finding: 提案 201/201・最終効用 45/45 を復元。説明と逆向きの案 v7 39/118 → v8 0/117（1 件は案を出せず失敗）。直接方式 112/112 は正しいラベルを与えた構成上の性質
limitation: ラベルは Claude の下書きで人手確認前。112/112 は有効性の独立証拠ではない
sources: doc/research/state_formation/README.md
verified: 201/201・45/45・39/118→0/117・1 件失敗・86 発話・112/196
data_type_label: 保存記録の再分析（追加 API 0 または再取得のみ）

id: E08
appendix: A08
name: 抽出診断 A
version: interp-prompt-v2、gpt-6.2-sol
runs: diagA-sol-1
date: 2026-11-25
data_type: reanalysis
series_users_layouts: 保存 86 発話（45 対話由来）
unique_opportunities: 86 発話（期待根拠 required 15）
repeats: 1（87 送信＝切断の再送 1 を含む）
score_denominator: 期待根拠 15
turn_unit_and_range: 発話・文脈単位（長期の会話窓の比較ではない）
window_rule_and_cap: 該当なし
reuse: 保存発話を 1 回ずつ再取得
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：$0.328（課金不明の切断 1 回の予約 $0.0238 を含む）
finding: 期待根拠 15 のうち残存 7・LLM が未出力 8・検証で破棄 0
limitation: 下書きラベルとの照合で、人の意図の正解率ではない。過去の生応答の原因は証明しない
sources: doc/research/state_formation/diagA-sol-1/README.md
verified: 15・7・8・0・87 送信・$0.328
data_type_label: 保存記録の再分析（追加 API 0 または再取得のみ）

id: E09
appendix: A09
name: 抽出・範囲の改善 v3／v4（開発・合成・未見の発話）
version: interp-prompt-v3／v4、config v10
runs: dev-v3-1・dev-v4-1・syn-v4-1・unseen-v2-1・unseen-v4-1
date: 2026-11-25
data_type: fixed_nl
series_users_layouts: 固定シナリオ 12 種 × 5 配置、開発の代表 31 発話、未見 43 発話、合成 10
unique_opportunities: 開発 31・未見 43 発話（必要な抽出 15・23、例外 3・5 は別分母）
repeats: 1
score_denominator: 必要な抽出 15／23、例外の見落とし 3／5
turn_unit_and_range: 発話・文脈単位
window_rule_and_cap: 該当なし
reuse: 診断 A の発話（開発）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：抽出確認の合計 $0.5233（未見 v2 基準 $0.1478 は別）。run_log の作業枠の内訳と二重計上しない
finding: 必要な抽出 開発 7/15 → 15/15、未見 16/23 → 23/23。v4 は期間限定の操作の例外を 2/5 見落とした
limitation: 発話・ラベル・プロンプトの作成者が同じ（Claude）。未見の一致は高めに出る
sources: doc/research/scope_v3/README.md・run_log.md・unseen-v4-1/summary.json
verified: 7/15→15/15・16/23→23/23・2/5・31 発話・未見 43 発話（構成案の 42 は 43 に訂正）
data_type_label: 固定の自然言語入力（実LLM の解釈・選択）

### 出典

- doc/research/state_formation/README.md
- doc/research/state_formation/diagA-sol-1/README.md
- doc/research/scope_v3/README.md
- run_log.md
- unseen-v4-1/summary.json

---


## 098 EX04 全実験索引 E10〜E12

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E10 scope-v3開発対話C|LLM分岐16対話|例外は全条件で学習除外|
|E11 v12 D1構造化|120試行|gap .160/.029/.153/.007|
|E12 v12 D1自然言語|30試行|gap .213/.050/.199/.007|


### 発表者ノート

id: E10
appendix: A09
name: 開発対話 C（scope-v3、4 条件）
version: config v10、interp-prompt-v4、personas-v1
runs: dev-C-scope3-sol-1〜3
date: 2026-11-25
data_type: branching_dialogue
series_users_layouts: 4 型 × 1 配置（L3）× 4 条件 × 1＝16 対話（通信断で途中終了した 1 対話は除外）
unique_opportunities: 16 対話
repeats: 1
score_denominator: 16 対話（開発用、優劣の結論に使わない）
turn_unit_and_range: 利用者役の意思決定ターン 最大 10。選択器への実送信の履歴長は未保存
window_rule_and_cap: 履歴の上限 30（run の設定の写し config_snapshot）
reuse: なし
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：C の 3 run の合計 $1.0695（sol-1 課金 $0.318＋予約 $0.110、sol-2 $0.0986、sol-3 $0.5429。run_log の作業枠 $1.7403 は抽出確認を含む）
finding: 範囲が正しい根拠が提案に使われた対話がある。例外操作は 4 条件とも学習から除外。制約違反 0
limitation: 開発用 1 試行。作者が同じ。例外の見落とし
sources: doc/research/scope_v3/README.md・run_log.md
verified: 16 対話・除外 1・上限 30（設定の写し）
data_type_label: 分岐対話（LLM の利用者役が自由に話す）

id: E11
appendix: A11
name: v12 D1 構造化入力トラック
version: 凍結 v12-bab1e4a13708
runs: D1-structured-1
date: 2026-11-26
data_type: structured
series_users_layouts: 配置 × 好み × シナリオ（120 試行）、候補の幾何 23 通り
unique_opportunities: 120 試行
repeats: 履歴LLM 2 回（240 API）、他は決定的
score_denominator: 120（P3 型を除く 90、P3 型 30 を別表）
turn_unit_and_range: 履歴LLM の実入力 0〜8 項目（trials.jsonl の history_payload から集計）
window_rule_and_cap: 履歴の上限 30（凍結 v12）
reuse: 共通の候補集合（全条件が同じ集合から選択）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：D1 $2.0686、疎通込み $2.1024
finding: gap：なし 0.160・履歴 0.029・差分 0.153・直接 0.007
limitation: 同型効用・特定の台本に依存。120 を独立の幾何問題と数えない
sources: doc/experiments/D/D1-structured-1/README.md・trace/trials.jsonl
verified: 120・240・$2.0686/$2.1024・gap 4 値・実入力 0〜8
data_type_label: 構造化（採用記録・固定シナリオ・模擬）

id: E12
appendix: A12
name: v12 D1 自然言語トラック
version: 凍結 v12-bab1e4a13708
runs: D1-nl-1（疎通 D-interp-connectivity-1 は別）
date: 2026-11-26
data_type: fixed_nl
series_users_layouts: 10 セル × 3 配置＝30 試行
unique_opportunities: 30 試行
repeats: 1
score_denominator: 30
turn_unit_and_range: 履歴LLM の実入力 1〜8 項目（record/api_calls.jsonl から集計）
window_rule_and_cap: 履歴の上限 30（設定の写し）
reuse: 構造化トラックに対応する 30 入力
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：$0.6913（解釈 96＋履歴 30＝126 API）、疎通 $0.0437 は別
finding: gap：なし 0.213・履歴 0.050・差分 0.199・直接 0.007。変わったのは主に履歴LLM（確認で止まった履歴の影響）
limitation: gold 抽出 33 件は下書きとの一致で、別作者の発話は未実施
sources: doc/experiments/D/D1-nl-1/README.md
verified: 30・126 API・$0.6913・$0.0437・gap 4 値・実入力 1〜8
data_type_label: 固定の自然言語入力（実LLM の解釈・選択）

### 出典

- doc/research/scope_v3/README.md
- run_log.md
- doc/experiments/D/D1-structured-1/README.md
- trace/trials.jsonl
- doc/experiments/D/D1-nl-1/README.md

---


## 099 EX05 全実験索引 E13〜E15

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E13 v12 D2分岐対話|60対話・15ブロック|直接対履歴 初回1/12/2|
|E14 距離数理seed202|構造化2,200基本系列|H1+.394、H2a+.254、H3=0|
|E15 距離数理seed505|構造化2,200基本系列|H1+.592、H2a+.212、H3=0|


### 発表者ノート

id: E13
appendix: A13
name: v12 D2 ペルソナ分岐対話
version: 凍結 v12D2-590d1f42d533
runs: D2-t0（集計は report_v2）
date: 2026-11-26
data_type: branching_dialogue
series_users_layouts: 5 ペルソナ × 3 配置 × 4 条件 × 1＝60 対話
unique_opportunities: 15 ブロック（ペルソナ × 配置）
repeats: 1
score_denominator: 15 ブロック（任せる依頼への到達 59/60）
turn_unit_and_range: 利用者役の意思決定ターン 5〜10。履歴LLM の実入力 1〜10 項目（record から集計）
window_rule_and_cap: 履歴の上限 30（設定の写し）
reuse: なし
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：634 API・$3.2281
finding: 15 ブロック中 11〜14 が引き分け。履歴LLM への優位は示せない。一般的な好みの記録は 60 対話で 1 件（評価の仮定と逆の符号）
limitation: 構造化テキストの観察だけ（画像なし）。同系モデル
sources: doc/experiments/D/D2-t0/README.md、doc/research/D_results_2026-11-26.md・D_results_supplement_2026-11-28.md
verified: 60・59/60・634・$3.2281・1/60・実入力 1〜10
data_type_label: 分岐対話（LLM の利用者役が自由に話す）

id: E14
appendix: A14
name: 距離証拠 v1 の数理評価（未見 seed 202）
version: distance_evidence_v1、凍結 dist-math-7983eff07e65
runs: sim-unseen-1
date: 2026-11-28
data_type: math
series_users_layouts: 20 配置 × 10 利用者設定 × 11 系列／情報条件＝2,200 基本系列（200 の利用者×配置の束）
unique_opportunities: H1 1,400・H2a 1,400・H2b 1,200・H3 50（続きが要る系列）
repeats: 決定的
score_denominator: 各仮説の n（上記）
turn_unit_and_range: 該当なし（LLM なし）
window_rule_and_cap: 該当なし
reuse: replay と branch を別集計
cost_definition: API 0
finding: H1 S−F +0.394、H2a S−P +0.254、H2b 0、H3 S−R 0（不支持）
limitation: 構造化の模擬利用者（言語・LLM・人を含まない）。2,200 を人数と読まない。200 の交差単位に依存
sources: doc/research/distance_v1/README.md・sim-unseen-1/report/report.json
verified: 2,200・n 1,400/1,400/1,200/50・差 4 値
data_type_label: 数理（構造化の模擬利用者）

id: E15
appendix: A15
name: 独立 seed 505 と感度分析
version: v1.1、凍結 dist-math-v11-3693801318c7
runs: sim-indep505-v11（seed202 の交差感度 report_sensitivity_v1 は別欄）
date: 2026-12-01
data_type: math
series_users_layouts: 20 配置 × 10 利用者設定 × 11＝2,200 基本系列
unique_opportunities: H3 の続きが要る系列 76
repeats: 決定的
score_denominator: 各仮説の n
turn_unit_and_range: 該当なし
window_rule_and_cap: 該当なし
reuse: seed 202 と生成規則を共有（旧結果の再分析と新 seed の本評価を区別）
cost_definition: API 0
finding: H1 +0.592（交差区間 0.46〜0.72）、H2a +0.212（0.16〜0.28）、H2b 0、H3 0
limitation: 固定区間 F の合い方に依存。V′ との差は距離表現だけの純粋な効果ではない
sources: doc/research/distance_v1/README.md §7・sim-indep505-v11
verified: +0.592・0.46〜0.72・+0.212・0.16〜0.28・H3 76
data_type_label: 数理（構造化の模擬利用者）

### 出典

- doc/experiments/D/D2-t0/README.md、doc/research/D_results_2026-11-26.md
- D_results_supplement_2026-11-28.md
- doc/research/distance_v1/README.md
- sim-unseen-1/report/report.json
- doc/research/distance_v1/README.md §7
- sim-indep505-v11

---


## 100 EX06 全実験索引 E16〜E18

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E16 v14 C2/C3|144分岐対話|N8/S10/H49/M33（各66）|
|E17 v14意味別再採点|保存C2=29/C3=28|5→9→14、開発用再採点|
|E18 v15開発診断|固定28機会×3×2|A43/B33/診断D50（各50）|


### 発表者ノート

id: E16
appendix: A17
name: v14 C2／C3 ペルソナ分岐対話（N・S・H・M）
version: v14、凍結 distP-31bce4a55a33
runs: dist-C2-t0・dist-C3-t1
date: 2026-12-02〜03
data_type: branching_dialogue
series_users_layouts: 6 ペルソナ × 3 配置 × 4 条件 × 2 試行＝144 対話（各条件 36 対話・72 課題）
unique_opportunities: 区間ありの機会 33／試行
repeats: 2 試行
score_denominator: 66（33 × 2）／条件
turn_unit_and_range: 利用者役の上限 課題1 10・課題2 6 ターン。H・M の選択入力の履歴 1〜24 項目（record から集計）
window_rule_and_cap: 履歴の上限 80（v14）
reuse: 課題間で配置を復元し、履歴と一般の状態は継承
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：C2 約 $13.30・C3 約 $13.25
finding: 区間内 N 8・S 10・H 49・M 33（/66）。訂正／課題 3.72・3.68・1.50・1.56。S−N ＝ +2 で暫定基準 +7 に未達
limitation: S は数式、H・M は LLM が選択（状態が同じ LLM を改善するかの比較ではない）。66 機会は独立標本ではない
sources: doc/research/distance_v1/c2c3_results_2026-12-03.md・api_plan_2026-12-02.md
verified: 144・66・8/10/49/33・訂正 4 値・履歴 1〜24・上限 80
data_type_label: 分岐対話（LLM の利用者役が自由に話す）

id: E17
appendix: A18
name: v14 の失敗診断と、意味を分けた保持の再採点
version: dist-stated-range-dev-v1
runs: dev_stated_range_v1（C2/C3 の保存記録）
date: 2026-12-02〜03
data_type: reanalysis
series_users_layouts: C2／C3 の S の履歴
unique_opportunities: 区間定義・到達 29 機会（C2）／28（C3）
repeats: 元 run
score_denominator: C2到達29機会、C3到達28機会
turn_unit_and_range: A17 と同じ（元 run）
window_rule_and_cap: 元 run（上限 80）
reuse: 元の履歴・候補を固定（対話全体の再実行ではない）
cost_definition: API 0
finding: 現行 5 → 意味を分けて保持 9 → 帯の中を先に選ぶ 14（両試行で同じ）
limitation: 改善は「述べた帯＝評価区間」の機会に集中。適用できる言明が無い 20/29 は直らない
sources: doc/research/distance_v1/dev_stated_range_v1/README.md
verified: 29・5→9→14・20/29
data_type_label: 保存記録の再分析（追加 API 0 または再取得のみ）

id: E18
appendix: A19
name: v15 開発診断（同じ選択 LLM で状態の有無、A／B／D）
version: v15-dev、sel-ab-v2、凍結 nv15dev-a7e01ee3c440
runs: nv15-dev-diag-1
date: 2026-12-03
data_type: fixed_history_llm
series_users_layouts: 旧 C2/C3 の 24 対話由来 28 事例
unique_opportunities: 28 事例（区間あり 25）
repeats: 2
score_denominator: 区間あり 25 × 2＝50（全 168 セル）
turn_unit_and_range: 選択入力の履歴 4〜25 項目（snapshots から集計）
window_rule_and_cap: 履歴の上限 80
reuse: 同じ履歴と候補。状態は新しい解釈器で作り直し
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：323 送信（解釈 153・選択 170、HTTP 503 の再試行 2）・$3.311166
finding: 区間内 A 43/50・B 33/50・D（正解状態、診断）50/50
limitation: B の悪化の原因は候補の仮説で、理由の文だけから因果を断定しない
sources: doc/research/nextver_v15/dev_diag_results_2026-12-03.md・budget_nextver.json
verified: 323・153・170・再試行 2・$3.311166・履歴 4〜25
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

### 出典

- doc/research/distance_v1/c2c3_results_2026-12-03.md
- api_plan_2026-12-02.md
- doc/research/distance_v1/dev_stated_range_v1/README.md
- doc/research/nextver_v15/dev_diag_results_2026-12-03.md
- budget_nextver.json

---


## 101 EX07 全実験索引 E19〜E21

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E19 v15提示比較|同じ28機会×3×2|A=B0=B1=42/50|
|E20 v15独立予備|24元履歴・78採点/条件|A50/78、B45/78|
|E21 ゲート＋履歴制御|固定11機会×4×2|全条件22/22、天井|


### 発表者ノート

id: E19
appendix: A20
name: 状態の提示だけを変える比較（A／B0／B1）
version: sel-ab-v3、凍結 nv15pres-2fbbf0d17e45
runs: nv15-present-1
date: 2026-12-03
data_type: fixed_history_llm
series_users_layouts: E18 と同じ 28 事例・保存した状態
unique_opportunities: 28 事例（区間あり 25）
repeats: 2
score_denominator: 50（全 168 セル）
turn_unit_and_range: 履歴 4〜25 項目
window_rule_and_cap: 上限 80
reuse: E18 の状態を再利用（旧 v2 の run とは別の時点）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：179 送信・$2.242848（予約 $0.36556 を含む）
finding: 区間内 A・B0・B1 とも 42/50。成否の違う対 0。誤転用の代理 A 4/18・B 0
limitation: B1 は派生情報も省くので同じ事実の単純な言い換えではない。枠付けが原因とは未確認
sources: doc/research/nextver_v15/presentation_compare_results_2026-12-03.md・budget_nextver.json
verified: 179・$2.242848・42/50
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

id: E20
appendix: A21
name: 独立予備評価（新しい利用者役・未見の配置、A／B）
version: sel-ab-v3＋B0、凍結 nv15prelim-5aab943637c4
runs: nv15-prelim-hist-1・nv15-prelim-ab-1
date: 2026-12-03
data_type: fixed_history_llm
series_users_layouts: 8 利用者役 × 3 配置（seed 404）＝24 生成履歴、2 課題
unique_opportunities: 予定 48（区間あり 39、到達 47）
repeats: 2
score_denominator: 78（区間あり 39 × 2、未到達は 0 とする）。到達分の実対 76
turn_unit_and_range: 選択入力の履歴 4〜25 項目（opportunities から集計）
window_rule_and_cap: 上限 80
reuse: 生成履歴を固定して A・B を比較（方式で対話は分岐しない）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：695 API（履歴生成 507・選択 188）・$6.582874
finding: 区間内 A 50/78・B 45/78。対で B が悪い 5・良い 0。U3 10/18 対 10/18。誤転用の代理 6/16 同点
limitation: 以後は開発データ。真値はエージェントのレビュー。人への有効性は主張しない
sources: doc/research/nextver_v15/prelim_eval_results_2026-12-03.md・prelim_eval_plan_2026-12-03.md・budget_nextver.json
verified: 695・$6.582874・50/78・45/78・履歴 4〜25
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

id: E21
appendix: A22
name: ゲート＋限定履歴制御の 4 条件系列診断
version: gate-vr-v1・hist-ctrl-v1、凍結 nv15seq-c6f07d269c14
runs: nv15-seqdiag-hist-1・nv15-seqdiag-sel-1
date: 2026-12-03
data_type: fixed_history_llm
series_users_layouts: 3 基本系列（値違いの対を含む 5 履歴）
unique_opportunities: 11 機会
repeats: 2
score_denominator: 22／条件（4 条件 × 2 ＝ 88 選択）
turn_unit_and_range: 選択入力の履歴 9〜29 項目
window_rule_and_cap: 上限 80
reuse: 台本＋実解釈で固定した履歴
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：解釈 65・選択 88＝153 API・$1.590122
finding: 4 条件とも 22/22（天井）。誤転用の代理 0。R の偽陽性（「このベンチを」を対象限定）を発見し、後に gate-vr-v2 で修正
limitation: 必要な情報が短い履歴にはっきりあり、A で十分だった。GH は分離と注記で、完全な削除・忘却ではない
sources: doc/research/nextver_v15/seqdiag_v1/seqdiag_results_2026-12-03.md・budget_nextver.json
verified: 153・$1.590122・22/22・履歴 9〜29
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

### 出典

- doc/research/nextver_v15/presentation_compare_results_2026-12-03.md
- budget_nextver.json
- doc/research/nextver_v15/prelim_eval_results_2026-12-03.md
- prelim_eval_plan_2026-12-03.md
- budget_nextver.json
- doc/research/nextver_v15/seqdiag_v1/seqdiag_results_2026-12-03.md
- budget_nextver.json

---


## 102 EX08 全実験索引 E22〜E24

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E22 例示情報棚卸し|保存・後続機会7組|適用1ではAが既に成功|
|E23 短/中立負荷|固定11機会×4×2|全条件22/22、+7,798token|
|E24 保証介入の解析|独立予備A94セル|絶対保証0、相対改善0|


### 発表者ノート

id: E22
appendix: A23
name: トラック1：観測された例示情報の整理
version: nextver-track1-v1
runs: seqdiag_v2/track1（保存記録の整理）
date: 2026-12-04
data_type: reanalysis
series_users_layouts: 独立予備評価の 24 履歴
unique_opportunities: 例示の候補 39 発話（22 系列）→ 後続へ使える例示 5 → 適用できる 1
repeats: —
score_denominator: 例示 × 後続の機会 7 組（適用 1・課題限定 2・範囲不明 4）
turn_unit_and_range: 元履歴 4〜25 項目
window_rule_and_cap: 上限 80
reuse: 独立予備評価の保存記録
cost_definition: API 0（枠 $3 は未使用）
finding: 適用できる 1 機会では保存した A が 2/2 区間内で、判定できる機会が無かった（API を開始しない）
limitation: ±0.5m は便宜的な近傍で許容幅の推定ではない。例示一般が無効とは結論しない
sources: doc/research/nextver_v15/seqdiag_v2/track1/track1_report_2026-12-04.md
verified: 39・22・5・1・API 0
data_type_label: 保存記録の再分析（追加 API 0 または再取得のみ）

id: E23
appendix: A24
name: トラック2：短版／中立な負荷版（A・GH）
version: gate-vr-v2、凍結 nv15t2-48e2c05188e1
runs: nv15-track2-sel-1
date: 2026-12-04
data_type: fixed_history_llm
series_users_layouts: E21 の 11 機会（R 修正後に再生）
unique_opportunities: 11 機会
repeats: 2
score_denominator: 22／条件（A・GH × 短・負荷 ＝ 88 選択）
turn_unit_and_range: 短版 9〜29、負荷版 59〜79 項目（中立の 50 手番を追加）
window_rule_and_cap: 上限 80
reuse: 同じ状態と証拠（選択入力の負荷だけ）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：88 API・$1.654104、解釈の追加 0
finding: 4 条件とも 22/22。入力トークン（実測平均）A 短 4,447・GH 短 6,018・A 負荷 12,245・GH 負荷 13,816。実測の増加 +7,798
limitation: 履歴量と証拠からの隔たりが同時に変わる。純粋な長さの効果・長期学習の評価ではない
sources: doc/research/nextver_v15/seqdiag_v2/track2/track2_results_2026-12-04.md
verified: 88・$1.654104・22/22・入力 4 値・履歴 9〜29／59〜79
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

id: E24
appendix: A25
name: 保証付き介入の解析診断（絶対保証と A に対する相対改善）
version: nextver-guarantee-v2
runs: seqdiag_v2/common/guarantee_v2.json
date: 2026-12-04
data_type: reanalysis
series_users_layouts: 独立予備評価の到達 47 機会・系列診断 11 機会
unique_opportunities: 47（独立予備）・11（系列診断）
repeats: 保存した A の 2 回（独立標本ではない）
score_denominator: 94 実 A（独立予備）・22（系列診断）
turn_unit_and_range: 元履歴（A21・A22）
window_rule_and_cap: 元 run（上限 80）
reuse: 保存した候補と A の選択
cost_definition: API 0
finding: 独立予備評価で絶対保証・相対改善とも 0/94（証拠なし 64・片側の評価だけ 26・A と受容点の間に候補なし 4）。系列診断では絶対 4（精度で判定不能）・相対 0
limitation: 「A が評価制約を満たせば相対改善は構造上不可能」という説明は誤りとして撤回（反例 acceptable@3m・A 2.5m・候補 2.9m）
sources: doc/research/nextver_v15/seqdiag_v2/README.md §1-2・common/guarantee_v2.json
verified: 0/94・64/26/4
data_type_label: 保存記録の再分析（追加 API 0 または再取得のみ）

### 出典

- doc/research/nextver_v15/seqdiag_v2/track1/track1_report_2026-12-04.md
- doc/research/nextver_v15/seqdiag_v2/track2/track2_results_2026-12-04.md
- doc/research/nextver_v15/seqdiag_v2/README.md §1-2
- common/guarantee_v2.json

---


## 103 EX09 全実験索引 E25〜E27

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E25 短圧縮v1|16時点×3×2|F28/R2/C25（各28）|
|E26 短圧縮v2再確認|旧F/R再利用|C26/28、変化1セル|
|E27 長系列圧縮v2|8時点×3×2|F12/R4/C10（各12）|


### 発表者ノート

id: E25
appendix: A26
name: 履歴圧縮型の最小検証（短系列、compress-v1）
version: compress-v1・compress-mem-v1、凍結 nv15cmp-2102615f5e79
runs: nv15-compress-hist-1・nv15-compress-sel-1
date: 2026-12-04
data_type: fixed_history_llm
series_users_layouts: 人工 8 系列（seed 707 の 8 配置）
unique_opportunities: 16 時点（区間あり 14）
repeats: 2
score_denominator: 28／条件（区間あり 14 × 2）、全 96 選択
turn_unit_and_range: F 7〜25 項目、R・C 4 項目＋窓内の提示案 1
window_rule_and_cap: F は上限 80。R・C は現在要求の系列＋直前の完了系列 1 つ
reuse: なし（新規取得）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：解釈 64・選択 96＝160 API・$1.399954
finding: 区間内 F 28・R 2・C 25（/28）。C 対 R 改善 23・悪化 0。C の入力は F 比 −5.2%（実測）
limitation: メモリに評価の範囲の欄が無かった（1 セル）。範囲不明を持ち越さない規則（2 セル）。旧損益分岐 22〜71 回は評価時点 2 回だけを数えた値で流用しない
sources: doc/research/nextver_v15/compress_v1/compress_results_2026-12-04.md・nv15-compress-sel-1/report.json
verified: 160・$1.399954・28/2/25・F 7〜25・R/C 4＋提示案 1
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

id: E26
appendix: A26
name: 短系列の compress-v2 再確認と F の時期差の確認
version: compress-v2・compress-mem-v2（設計の固定 nv15cl-design-21e73f10d20b＋追補 -a1-9ab92cb3）
runs: nv15-cmplong-short-1
date: 2026-12-04
data_type: fixed_history_llm
series_users_layouts: E25 と同じ 8 系列・保存した状態（再解釈しない）
unique_opportunities: 16 時点（区間あり 14）。C の入力が変わったのは 14
repeats: C v2 2 回・F の時期差 1 回
score_denominator: 28／条件（F・R は E25 の選択を再利用、C は新規 28＋入力不変の旧 C 4 セル）
turn_unit_and_range: E25 と同じ
window_rule_and_cap: E25 と同じ
reuse: 旧 F・R の 64 セル（送信本文と生成設定の完全一致を確認）、入力不変の Q3・O2 と Q8・O1 の旧 C（payload 一致）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：42 API・$0.385742（第 2 段階 $1.511558 の内訳）
finding: 区間内 C v2 26/28（F 28・R 2 は再利用）。成否が変わったのは Q7・O1 の 1 回目だけ。F の時期差 14/14 同じ候補
limitation: 旧 F・R との異時点の比較で、同時期の全条件の再取得ではない。v2 の入力トークンは新版の C だけ実測（−5.2% は v1 の値）
sources: doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-short-1/report_short_v2.json・short_input_checks.json
verified: 26/28・42 API・$0.385742・14/14
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

id: E27
appendix: A27
name: 長い複数要求系列での履歴圧縮（第 2 段階、F／R／C）
version: compress-v2、設計の固定 nv15cl-design-21e73f10d20b＋追補、選択前の固定 nv15cl-presel-8e8f91e59762
runs: nv15-cmplong-hist-1・nv15-cmplong-sel-1
date: 2026-12-04
data_type: fixed_history_llm
series_users_layouts: 人工 3 系列（seed 808 の配置 5・17・19）
unique_opportunities: 8 時点（区間あり 6）
repeats: 2
score_denominator: 12／条件（区間あり 6 × 2）、全 48 選択
turn_unit_and_range: F 20・44・70／29・67／31・45・66 項目。R・C 4 項目＋窓内の提示案 1
window_rule_and_cap: F は上限 80（全時点で範囲内）。R・C は現在要求の系列＋直前の完了系列 1 つ
reuse: なし（同時期に新規取得）
cost_definition: 設定単価による台帳推計（キャッシュ割引なし、課金不明の失敗の予約を含むことがある）。請求額ではない：解釈 74 送信 $0.659146（タイムアウトの予約 $0.029872 を含む）、長系列の選択 48 送信 $0.466670
finding: 区間内 F 12・R 4・C 10（/12）。C 対 R 改善 6（3 固有時点 × 2）・悪化 0。C 対 F 悪化 2（範囲不明の 1 時点 × 2）。入力合計 C は F 比 −29.0%
limitation: 人工台本と規則の反応。実状態の要約は 8 時点で仮状態と一致したが、73 発話全項目の人手正解率ではない。restrictions_visible は全時点 0
sources: doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md・stage2/nv15-cmplong-sel-1/report.json・stage2/input_checks.json
verified: F12/R4/C10・6/0・10/2・−29.0%・F 手番 8 値・R/C 4＋1・restrictions_visible 0
data_type_label: LLM 生成・台本の履歴の固定比較（実LLM の選択）

### 出典

- doc/research/nextver_v15/compress_v1/compress_results_2026-12-04.md
- nv15-compress-sel-1/report.json
- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-short-1/report_short_v2.json
- short_input_checks.json
- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md
- stage2/nv15-cmplong-sel-1/report.json
- stage2/input_checks.json

---


## 104 EX10 全実験索引 E28〜E28

### スライド本文


|ID・実験|データと分母|主な結果|
|---|---|---|
|E28 入力分解・費用モデル|保存入力/利用量の試算|配分・キャッシュ前提に依存|


### 発表者ノート

id: E28
appendix: A28
name: 入力の分解と全提案経路の累積収支（モデル試算）
version: nextver-compress-long-v1（prefix_costs）
runs: compress_long_v1/free（第 1 段階）・stage2 report.json（第 2 段階）
date: 2026-12-04
data_type: reanalysis
series_users_layouts: 長系列 3 本の全提案時点（各 22）
unique_opportunities: 全 66 提案時点（保守的な基準では 9〜11／系列）
repeats: —（実験の反復を利用回数に数えない）
score_denominator: 系列ごとの累積
turn_unit_and_range: F 1〜70 項目（提案時点ごと）
window_rule_and_cap: E27 と同じ
reuse: 実際の推定状態と推定 payload（補正比 K 1.066・履歴 0.914・メモリ 0.855）
cost_definition: 評価時点以外は推定 payload によるモデル試算。解釈費用は実測を発話番号で対応付け。抽出費用は 3 つの配分の感度分析。キャッシュは未確認の仮定
finding: 全提案基準の最後の時点：共通処理 +$0.050〜0.051、追加部分の配分 −$0.017〜−0.021、全額 −$0.16〜−0.19（3 系列）
limitation: 閉ループで全系列を各方式で実行した実測の総費用ではない。単一候補の呼び出しの省略は反実仮想で実装の変更ではない
sources: doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md §5・README.md §4
verified: 3 シナリオの範囲
data_type_label: 保存記録の再分析（追加 API 0 または再取得のみ）

### 出典

- doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md §5
- README.md §4

---


## 105 J1-1 旧重み：evidence[0] 全キー（1/2）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
{
  "feature_id": "central_openness",
  "polarity": 1,
  "source_span": "中央を広く使いたい",
  "evidence_type": "general_preference",
  "scope": "task_policy",
  "matched": {
    "by": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v4"
  },
  "evidence_id": "ev001",
  "seq": 1,
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/experiments/D/D2-t0/sessions/Q2__E3__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence[0]

---


## 106 J1-2 旧重み：evidence[0] 全キー（2/2）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
  "utterance_id": "ad62c429088f4250abc8dffd047ec7b3",
  "episode_id": "e001",
  "created_revision": 0,
  "related_proposal_id": null,
  "status": "active",
  "supported_feature": true,
  "label_source": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v4",
  "task_id": "t001"
}
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/experiments/D/D2-t0/sessions/Q2__E3__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence[0]

---


## 107 J2-1 距離区間：dv003 全キー（1/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
{
  "evidence_id": "dv003",
  "request_id": "8a74631ef1ea4f979f2e4202838ca09e",
  "utterance_id": "8a74631ef1ea4f979f2e4202838ca09e",
  "source_span": "12.1メートルだとまだ遠い",
  "source_kind": "distance_evaluation",
  "extractor_version": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v5",
  "evaluated_proposal_id": "p-a0b2c0fb32",
  "evaluated_is_current": true,
  "scene_revision": 1,
  "target_object_id": "bench-002",
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2]

---


## 108 J2-2 距離区間：dv003 全キー（2/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
  "target_type": "bench",
  "reference_object_id": "tree-001",
  "reference_policy": "fixed_id",
  "distance_m": 12.1486,
  "feedback_kind": "too_far",
  "explicit_distance_evaluation": true,
  "episode_id": "e002",
  "request_family_id": "rf002",
  "task_id": "t001",
  "scope": {
    "kind": "general",
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2]

---


## 109 J2-3 距離区間：dv003 全キー（3/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
    "object_id": null,
    "object_type": "bench",
    "task_id": "t001",
    "confirmed_by": null,
    "source_span": "どのベンチでも普段から好きな距離です"
  },
  "status": "active",
  "duplicate_of": null,
  "supersedes": null,
  "superseded_by": null,
  "retracted_by": null,
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2]

---


## 110 J2-4 距離区間：dv003 全キー（4/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
  "ended_reason": null,
  "scope_inherited": null
}
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2]

---


## 111 J3-1 v15：ds005 全キー（1/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
{
  "statement_id": "ds005",
  "observation_id": "ob004",
  "request_id": "aeaa295e3aee43aa8fbfccd5b2ca5299",
  "turn": 11,
  "source_text": "普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます
。4.8mだとまだ少し遠いので、もう少し近づけてください。",
  "source_span": "普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます
",
  "source_kind": "preferred_band",
  "value": {
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json

---


## 112 J3-2 v15：ds005 全キー（2/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
    "type": "range",
    "a": 3,
    "b": 4,
    "unit": "m",
    "direction": null,
    "a_m": 3,
    "b_m": 4
  },
  "value_text": "3〜4m",
  "target_object_id": "bench-002",
  "target_type": "bench",
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json

---


## 113 J3-3 v15：ds005 全キー（3/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
  "target_cue": "unknown",
  "reference_object_id": "tree-001",
  "task_id": "t001",
  "request_family_id": "rf002",
  "scope": {
    "objects": "all_benches",
    "duration": "lasting",
    "exception": false,
    "source_span": "普段から、どのベンチでも"
  },
  "status": "superseded",
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json

---


## 114 J3-4 v15：ds005 全キー（4/4）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
  "supersedes": [],
  "superseded_by": "ds008",
  "retracted_by": null,
  "ended_reason": null,
  "dp_evidence_ids": [],
  "extractor": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v6"
}
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json

---


## 115 J4-1 圧縮C：preferences[0] 全キー（1/2）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
{
  "id": "ds001",
  "meaning": "希望帯",
  "value": "2〜3m",
  "said": "普段はどのベンチも、木から2〜3mくらいが落ち着きます",
  "turn": 4,
  "about_object": "bench-001",
  "task": "t001",
  "scope": {
    "objects": "all_benches",
    "duration": "lasting",
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl:L5:preference_state.preferences[0]

---


## 116 J4-2 圧縮C：preferences[0] 全キー（2/2）

### スライド本文


実記録。連続ページを通して全キーを表示。改行のみ表示幅に合わせて調整。

```json
    "exception": false
  },
  "range_m": [
    2,
    3
  ]
}
```


### 発表者ノート

表示単位のキーは省略していない。JSONの単独断片ではなく連続ページで一つのオブジェクト。完全な機械可読JSONと選択ビュー全体はsaved_examples.json、全文はappendix_saved_examples.md。v15の最終保存時点ds005はsupersededであり、課題2の送信時点のactiveなビューと時点が異なる。

### 出典

- doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl:L5:preference_state.preferences[0]

---
