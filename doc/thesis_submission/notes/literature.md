# 第2章の文献と根拠

2026-12-21 の初稿用。対象は [第2章](../chapters/02_related.tex) で引用する22件。[書誌](../references.bib) のキーで照合する。ほかの章で独自に追加する資料はこの表の対象外。論文管理側の [文献一覧](../../thesis_draft/sc_ch2_related_work.md) と [関連研究索引](../../research/related_work/README.md) はリポジトリの e0faa65a78bfbd7937fe8bea7665b3e0ccc53f13 時点を参照した。

各行の確認範囲は本文で用いた論点に限る。要旨に基づく記述では，実験の数値，効果の一般化，未記載の実装には踏み込んでいない。広場の例文と設計上の含意は本稿の説明であり，引用先の実験で観測された発話ではない。手元のPDFの所在は「Documents/lab/master_degree/終盤戦/論文/」からの相対位置で示す。原文のコピーを提出用ディレクトリに含めていない。

## 2.1 空間配置の生成と編集

| キー | 確認した版・箇所 | 引用する内容と注意 |
|---|---|---|
| holodeck | [CVPR 2024 本文，図2と配置手順](https://openaccess.thecvf.com/content/CVPR2024/papers/Yang_Holodeck_Language_Guided_Generation_of_3D_Embodied_AI_Environments_CVPR_2024_paper.pdf#page=2) | 場面を言葉で記述し，物体間の関係を制約として配置を探索する分担。 |
| layoutvlm | [CVPR 2025 本文，空間関係の選別と目的関数](https://openaccess.thecvf.com/content/CVPR2025/papers/Sun_LayoutVLM_Differentiable_Optimization_of_3D_Layout_via_Vision-Language_Models_CVPR_2025_paper.pdf#page=5) | 初期姿勢との整合性に基づく関係の選択と物理的な制約を伴う最適化。人物別の希望を除外し得るという指摘は本研究に当てはめた考察。 |
| editroom | [ICLR 2025 会議録の要旨](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d807e7678ba3afd3a904f4af52819e77-Abstract-Conference.html) | 編集指示の操作への分解とグラフ拡散による生成。操作ごとの成績は引用していない。 |
| erculiani | [著者版本文，§3–4](https://paolodragone.com/files/pdf/erculiani2018automatic.pdf)，[刊行版](https://doi.org/10.1007/978-3-030-10997-4_16) | 提示案への利用者の部分的な修正を，家具配置や間取りの選好学習に使用。模擬利用者による評価を人間での有効性と解釈しない。会議名の2018と刊行年の2019を区別。 |

## 2.2 対話と操作履歴に基づく選好の把握

| キー | 確認した版・箇所 | 引用する内容と注意 |
|---|---|---|
| lin | [ACL 2022 要旨・航空便の例](https://aclanthology.org/2022.acl-long.585/) | その場の行動と，異なる選択肢の下でも使う報酬に関する情報を発話から得る。 |
| cipher | [NeurIPS 2024 本文，手法の概要](https://proceedings.neurips.cc/paper_files/paper/2024/file/f75744612447126da06767daecce1a84-Paper-Conference.pdf) | 編集から選好を言語化し，類似する文脈から検索して次の生成に利用する。 |
| sphere | [プレプリント要旨](https://arxiv.org/abs/2610.02023v1) | 発話とコントローラ操作に由来する空間選好を後のVR室内生成に引き継ぐ。参照した版を明記し，[掲載版](https://doi.org/10.1109/TVCG.2026.3747459) との差分は未確認。 |
| cadilhac | [*SEM 2012 本文，選好の注釈](https://aclanthology.org/S12-1018.pdf) | 選択肢の組合せや条件付き選好の記述。日本語の空間表現を直接検証した資料ではない。 |
| casino | [NAACL 2021 要旨，コーパスと注釈の説明](https://aclanthology.org/2021.naacl-main.254/) | 人ごとの資源の優先順位と説得方略の注釈。 |
| checklist | [ACL 2020 本文，図1と§2.2](https://aclanthology.org/2020.acl-main.442.pdf) | 入力の変更に対応した不変性や方向性の検査という考え方。本研究の全診断が原論文の評価手順に準拠するとは主張しない。 |

## 2.3 優先関係の推定と複数人の効用の集約

| キー | 確認した版・箇所 | 引用する内容と注意 |
|---|---|---|
| hindriks | [AAMAS 2008 本文，§3](https://ifaamas.org/Proceedings/aamas08/proceedings/pdf/paper/AAMAS08_0385.pdf) | 論点の重みと選択肢の評価を考慮した効用，提案系列からの相手モデルのベイズ更新。 |
| konishiACL | [Findings of ACL 2026 本文，§3.1–3.3，式(2)–(5)](https://aclanthology.org/2026.findings-acl.1398.pdf#page=3) | 発話の対象の4区分と態度，数値提案・発話の尤度の併用。本研究では支援側が選んだ案を発話者の提案尤度に使わない。 |
| konishiThesis | 手元の「先輩過去分/修論_最終稿_小西悠太_20260126.pdf」。本文p.16 表5，p.20 式(9)，p.35の考察 | 論点間の二者比較，順位から重みへの線形配分，特定論点の配点が大きい場合の制約。表10と説明に相違があるMayorのB1の具体値は用いない。上記の発表と同じ研究系列で，独立した追試とは数えない。未公刊修論の引用形式と利用可否は著者・指導教員に確認。 |
| luce | [Luce本人の解説，式(4)](https://scholarpedia.org/article/Luce%27s_choice_axiom) | 選択確率を正の尺度値の比で表す形。1959年の原著は未照合。発話の生起確率として用いることは本研究での仮定。 |
| greco | [出版元の要旨と巻号情報](https://www.sciencedirect.com/science/article/pii/S0377221707008752) | 代替案の比較と整合する加法的価値関数の集合。項目の重みの比較とは対象が異なる。掲載頁は管理用文献一覧の415–435から刊行版191巻2号416–436へ修正。 |
| fischer | [Duke大学の書誌・要旨](https://scholars.duke.edu/publication/771230) | 属性の範囲と重みの関係を検討したという範囲に限定。本研究の満足度尺度が妥当という根拠にはしない。 |
| ghavami | [研究機関の掲載本文，§3.2 式(4)](https://research.tue.nl/files/206952569/1_s2.0_S0264837722002836_main.pdf#page=4) | 土地利用に対する個人の評価に自身の利得，他者の利得，公平性を含める。本研究で支援側が全員の効用を集約する式は別の設計。 |
| bakker | [NeurIPS 2022 本文，方法の概要](https://proceedings.neurips.cc/paper_files/paper/2022/file/f978c8f3b5f399cae464e85f72e28503-Paper-Conference.pdf) | 個人ごとに文章への同意を予測し，厚生関数で候補を比較する。本研究の配置への同意を予測する根拠にはしない。 |

## 2.4 共同設計における仲介と対話の評価

| キー | 確認した版・箇所 | 引用する内容と注意 |
|---|---|---|
| tessler | [著者機関の要旨](https://deepmind.google/research/publications/65220/)，[Science掲載版](https://doi.org/10.1126/science.adq2852) | 参加者の意見から文を作り，批評を受けて修正する手続き。今回の記述は要旨で読める範囲。 |
| han | 手元の「Han_XRオフィス共同設計.pdf」，[IEEE TVCG掲載版](https://doi.org/10.1109/TVCG.2026.3679103)，pp.4453–4457 | 役割と目標が異なる参加者，仮想エージェントによる仲介，参加者による家具操作の分担。 |
| teo | 手元の「Teo_2026_家具配置共有空間設計.pdf」，[Virtual Reality掲載版](https://link.springer.com/article/10.1007/s10055-026-01332-3)，§3.1，表1 | 顔の情報の提示位置を対象にした研究。個別の要件を持つ二人による家具配置課題を引用。 |
| seshadri | [ACL 2026 本文，冒頭と要旨](https://aclanthology.org/2026.acl-long.2192.pdf) | 小売サービス課題で人間とLLMの利用者役の違いにより成功率に差が出たこと。広場での差の有無や大きさは不明。 |

## 更新時の確認点

- 小西修論を引用できない場合は，第2・4章の表5・式(9)に拠る記述を再検討する。ACL論文が同一の数式を掲載していると仮定して引用先だけを付け替えない。
- SPHEREを刊行版に替える場合は著者，巻号，頁と利用箇所を照合する。記事番号が単独で表示される文献は，配布書式による組版結果も確認する。
- 管理原稿で新しい文献や結果が追記されても，この章に採用する記述と原典の対応を確認してから個別に反映する。

## 2026-12-24 の更新（第8稿準備版）

本文で引用する文献は27件。上の表の teo は2.4節から外したため、現在の本文では引用していない。

| キー | 確認した版・箇所 | 引用する内容と注意 |
|---|---|---|
| reilly | ACM EC 2007 の本文PDF。複合的な批評を扱う手法の説明，pp.114–123 | 選んだ修正要求に応じて属性値と重みを調整する推薦。商品推薦の研究で，複数人の空間配置は扱わない。 |
| litman | Computational Linguistics 32(3) の本文PDF，訂正発話の分類（pp.417–438） | 音声対話の誤りに対する訂正の種類。再要求を重要度の根拠にしない理由は本稿の考察。 |

2.5節の表2.1では ghavami，konishiACL，han，tessler を，上の表で確認した範囲で比べた。tessler は要旨に基づく。追加文献の候補と未確認の範囲は [準備書](preparation08.md) の8節にある。

## 2026-12-24 の追加（第9稿修正版3）

本文で引用する文献は29件。次の2件を2.3節に加えた。

| キー | 確認した版・箇所 | 引用する内容と注意 |
|---|---|---|
| sobrie | [arXiv版の本文](https://arxiv.org/abs/1603.02626)。巻号とページはCrossrefで照合。出版社版の本文は未確認 | 加法型の価値関数で、部分価値関数と重みを分ける考え方。代替案の優劣などの例から、部分価値関数を多項式やスプラインで推定する。本研究の関数の形の根拠にはしない。 |
| jovine | IJCAI 2026 会議録の本文PDF。書誌はCrossrefで照合 | 自然言語の優先事項から、言語モデルが線形の効用関数の重みを定め、選ばれた候補を批評して重みを改める。人の追加の反応は使わず、意思決定者は一人。本研究の補正係数の根拠にはしない。 |
