# 第2章 関連研究（共有配置形成研究、本文下書き・案）

> **原稿状態**　著者確認前。2026-12-19 に章を再構成した。発話からの選好推定に関する記述（旧§2.3.1〜§2.3.7）を §2.4 にまとめ、章末に[参考文献](#references)を置いた。書誌と確認した範囲の出典は、[文献メモ](../research/related_work/README.md)、[配置再構成の手法選定](../research/spatial_consensus/step1_v1/method_selection.md)、調査記録（[選好推定](../../output/research/spatial_preference_review_2026-12-14.md)・[配置編集](../../output/research/spatial_edit_generation_review_2026-12-14.md)・[間接的な選好](../../output/research/spatial_implicit_preference_review_2026-12-15.md)）である。再構成では文献を追加していない。同日に、書誌の欄（著者名・題名・ページ）だけを各文献の公式のページで補い、4 件の該当箇所を原文と照合した（章末）。その後の通読（同日）では外部の照会をせず、文献メモ・調査記録・原記録の範囲で、確認の程度に合わせて本文の書き方を整えた。

本章は、本研究が借りた仕組みと変えた部分を、領域ごとに述べる。文献が評価した対象と、本研究が検証する問いは分けて書く。個々の要素（構造化した記憶、LLM による仲介、発話からの選好推定、関係からの配置生成）は既存研究にあり、それ自体を新規とは主張しない。

書き分けは次のとおりである。先行研究の記述は、各文献について確認した版と範囲（章末の参考文献の各項目）に基づく。要旨・二次資料・調査記録の補足表までの確認にとどまる文献と、査読を経た掲載を確認していないプレプリントは、本文でもその旨を書く。本研究の側は、実装した規則、検証で得た結果、解釈、未採用の案を分ける。結果を引く箇所には、検証の種類（台本や模擬の入力による開発確認、対照例での抽出診断、人工の比較証拠による統制診断、LLM の本人役との対話、保存記録の事後の分析）と、該当する章節を示す。

呼び名は第1章§1.2 に従う。支援側は公開情報だけから共有案を作る処理、本人役は参加者を演じる LLM、評価側は私的条件と全記録を読んで判定する側である。初期方式は、全履歴LLM方式（FH）と人物別空間制約方式（RG）を指す（第3章§3.5）。後続の方式は、人物別選好・効用方式を指す（第4章）。

## 2.1 言語からの配置生成・編集

[Yang ら（2024）](https://openaccess.thecvf.com/content/CVPR2024/html/Yang_Holodeck_Language_Guided_Generation_of_3D_Embodied_AI_Environments_CVPR_2024_paper.html)の Holodeck は、LLM が物体間の関係制約（近い・遠い・向き・整列など）を出し、ソルバが敷地外・衝突を硬い制約として配置する。[Sun ら（2025）](https://arxiv.org/abs/2412.02193)の LayoutVLM は、視覚言語モデルが出した空間関係を微分可能な目的関数にし、重なりの損失とともに最適化する。この二つは、手法選定の記録で論文と公式コードから確認した範囲の記述で、Holodeck のソルバの記述は主に公式コードによる。[Zheng ら（2025）](https://arxiv.org/html/2410.12836v1)の EditRoom は自然言語指示による 3D 配置の編集を、[Zhen ら（2026）](https://arxiv.org/html/2603.22279v1)の 3D-Layout-R1 はグラフを用いた空間編集の推論と幾何条件の評価を扱う。

本研究はこれらから「関係を制約として扱い、幾何条件を硬く守る」考え方を借りる（第3章）。違いは、単一の指示から一度配置を作るのではなく、**複数人の発話を人物別に保持し続け、反応を受けて案を更新する**点にある。後続の人物別選好・効用方式では、言語から配置を直接生成せず、公開の環境から編集候補を列挙して採点する（§2.4.4、第4章§4.8）。

## 2.2 空間的な好みと個人の記憶

[Lee ら（2026）](https://doi.org/10.1109/TVCG.2026.3747459)の SPHERE は、利用者が修正を終えた配置と操作の履歴から空間的な好みを抽出し、階層化して後続の生成へ適用する（プレプリント版で確認）。[Noh ら（2026）](https://arxiv.org/abs/2611.32099)の PreferenceScene はフィードバックからの明示的な属性の計画と自由文を比較する（プレプリント。会議での採択は確認していない）。[Jin ら（2026）](https://doi.org/10.1145/3772318.3790341)は身体・行動の条件を距離範囲の制約にする。記憶の観点では、[Gao ら（2024）](https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html)の CIPHER は編集から文脈付きの好みを推定・検索し、[Zha ら（2024）](https://arxiv.org/abs/2311.10678)の DROC は訂正から記憶する知識を取り出す。[Samaradivakara ら（2026）](https://doi.org/10.1145/3830398.3830532)は対話から条件・例外付きの規則を作り、支持証拠・反証で更新して後続の LLM に使う。[Xu ら（2025）](https://proceedings.neurips.cc/paper_files/paper/2025/hash/19909c36f51abc4856b4560aff3d36d6-Abstract-Conference.html)の A-Mem と [Hwang と Diao（2026）](https://aclanthology.org/2026.nora-1.1/)の AMU は、属性付きの記憶と、更新・重複の区別を扱う。

これらは単一利用者の好みの推定・保持が中心である。本研究が借りるのは、記録に出所・版・履歴を持たせること、訂正を記録へ反映することである。違いは三つある。第一に、複数人の希望を人物別に持ち、他人の異なる希望を本人の希望の反証として扱わない。第二に、今回限りの操作目標（「もう少し右」）と持続する希望を分ける。訂正から次回にも適用できる内容を選んで保存する Zha ら（2024）の考え方は、この区別の参考になる。第三に、理想図そのものを支援側へ渡さず、本人が公開した発話だけから希望を作る。構造化した個人モデルを後続の LLM へ渡すこと自体は既存研究にあるため、差分にしない。

## 2.3 合意形成・仲介・共創

**文章の合意形成**　[Tessler ら（2024）](https://doi.org/10.1126/science.adq2852)の Habermas Machine は、意見から集団の声明の候補を作り、個人ごとに予測した順位を社会的選択で集約して選び、批評を受けて改訂する（本文の冒頭と図1 で確認した範囲）。[Bakker ら（2022）](https://proceedings.neurips.cc/paper_files/paper/2022/file/f978c8f3b5f399cae464e85f72e28503-Paper-Conference.pdf)は個人ごとの合意度を予測し、福祉関数で候補を選ぶ。[Niwa ら（2025）](https://doi.org/10.1145/3746059.3747789)は、多目的のベイズ最適化で作った候補を、自然言語の要求に基づいて LLM が選ぶ。

本研究でも、案に対する各人の反応を次案に生かし、配置ごとに各人の不満を求めて集約する。初期方式の RG は連続的な位置と向きを探索し、公開された希望の許容帯からのずれを測る（第3章§3.5）。後続の人物別選好・効用方式は、公開の編集規則で列挙した候補について各人の推定効用から不満を求める（第4章§4.7）。いずれも、最新の同じ案に対する全員の受容と、評価側が判定する私的条件の充足を分けて記録する。

**空間課題での仲介**　[Han ら（2026）](https://doi.org/10.1109/TVCG.2026.3679103)の XR オフィス設計では、異なる目標を持つ二人に仲介者が言葉で問いや具体案を返し、二人が家具を操作した（同論文 §3・§6）。[Teo ら（2026）](https://link.springer.com/article/10.1007/s10055-026-01332-3)の家具配置課題では、参加者はそれぞれ私的な要件を持ち、相手に言葉で伝えることができ、家具の追加・除去によって変わる自分の得点を確認した（同論文 §3.1）。前者は対立をめぐるやり取り、後者は人物別の条件を達成度に対応付ける方法の参考になる。本研究では、誰がどの配置関係を望んだか、公開発話の後の案でその関係がどう変わったか、同じ案を各人が受容したかを追跡する。本人役は自分の条件を参照でき、評価側の採点は評価側だけに保存する。

**代替案の提示**　[Viappiani ら（2006）](https://jair.org/index.php/jair/article/download/10477/25110)は、調査記録の補足表によれば、利用者が候補を選ぶ課題で、今ある希望に沿う候補とともに、追加の選好によっては最適になり得る代替案を示す方法を調べた（原論文は通読していない）。こうした提示は、まだ述べていない基準を利用者が述べるきっかけになり得る。共有配置で希望が対立した場面でも、対象を替えてよいかを質問した場合と、対象を入れ替えた具体案を見せた場合とでは、得られる情報が異なる可能性がある。これは本研究の見通しで、確かめていない。本研究は質問や代替案の提示条件を操作しておらず、その寄与を確かめるには別の比較を要する。

**他者の意見の取り込みと共創**　[Innes と Booher（1999）](https://doi.org/10.1080/01944369908976031)は、協働計画で参加者の持ち寄った考えや手段を組み合わせて案を作る過程を記述した。[Weinberger と Fischer（2006）](https://doi.org/10.1016/j.compedu.2005.04.003)は協調学習で、相手への同意と、相手の寄与を取り込んで議論を進める行為を区別した。本研究ではこれらを参考に、相手の理由への言及、代案の発案者、別の参加者による具体的な変更、空間への反映、提示後の受容を別々に読む（第3章§3.6.3、第5章§5.5.3。どちらも保存記録を後から読んだ記述である）。この観察方法を公園設計の対話の尺度として妥当化したわけではない。

[Slovic（1995）](https://bear.warrington.ufl.edu/brenner/mar7588/Papers/slovic-ampsy1995.pdf)が論じた選好と判断手続きの関係を踏まえ、二案の選択、論点間の優先、提示案の受容を区別する。新たな発言は、従来の希望を初めて伝えた場合や、その場だけの譲歩でも生じ得る。公開記録の変化から内心の変化や相互理解を推定しない。

## 2.4 自然言語からの選好推定と効用

後続の人物別選好・効用方式（第4章）は、発話から各人の重視点を推定し、その重みで配置候補を評価する。第一の参考は小西（2026）である。以下では、小西の手法（§2.4.1）、本研究が採った部分と変えた部分（§2.4.2）、重みの意味に関わる満足度と尺度（§2.4.3）、訂正・十分性・範囲・候補の扱い（§2.4.4）、抽出の検証（§2.4.5）、重みの感度（§2.4.6）の順に述べる。

### 2.4.1 小西（2026）の手法

小西（2026、修士論文）は、多論点の交渉で、[Hindriks と Tykhonov（2008）](https://www.ifaamas.org/Proceedings/aamas08/proceedings/pdf/paper/AAMAS08_0385.pdf)のベイズ学習による相手モデル（相手の提案から選好の仮説の確率を更新する方法）に、自然言語の発話から LLM が抽出したシグナルを尤度として加えた（同論文 §3.3）。

- シグナルは、対象が論点か選択肢か、単独の好みか二つの比較かで 4 種類に分ける（表4・表5）。
- 尤度は Luce の選択公理で定める（表5）。例えば論点 C と D の比較では、仮説の重みで w(C)/(w(C)+w(D)) とする。選択公理は [Luce（2008）](https://doi.org/10.4249/scholarpedia.8077)の本人による解説で確認し、1959 年の原著は確認していない。
- 発話の尤度を、相手の提案からの更新と掛け合わせて、仮説の確率を更新する（式(8)）。
- 仮説は、論点の順位と選択肢の評価関数に置く。n 個の論点のうち順位 r の重みは (n−r+1)/[n(n+1)/2] とする（同 §3.4、式(9)）。

推定したスコアは、相手の反応の予測と提案の選択に使われた（同 第5章）。同じ研究系列の [Konishi ら（2026）](https://aclanthology.org/2026.findings-acl.1398/)も、対象をこの 4 種類に分け（同論文 §3.2）、各対象への態度を取り出し、提案と発話の観測を合わせて仮説を更新する（同 §3.3）。二論点の比較の尤度の式は、小西（2026）の表5 を出典とする。

小西（2026）の第5章には、本研究の設計に関わる結果が三つある。

- 推定スコアの誤差が小さいことと、交渉の成果が良いことは一致しなかった（表7・表9）。
- 式(9) の順位重みでは、上位の論点にも重みが十分に付かない例があった（第5章。2026-12-14 の読み取りによる記述で、12/19 の再照合の対象には含めていない）。
- 発話から B2 を B1 より好むと抽出された一方、実験の設定では B1 のスコアが B2 より高かった例があった（同論文 §5.2）。取り出した比較と、実験で設定した選好との一致は、別に検証する必要がある。

小西の交渉実験そのものは、本研究では再現していない。

### 2.4.2 本研究が採った部分と変えた部分

本研究は、「発話から証拠を取り出し、複数の仮説を保ち、整合する仮説の確率を上げ、推定を次の案の評価に使う」仕組みを小西（2026）から採った。具体的には、論点間の比較の尤度（表5）をベイズ更新 B に、順位から重みへの換算（式(9)）を順位重み E に使う。変えた点は次のとおりである。式ごとの対応は第4章§4.13 の表に、当初の対応表は[方法書§7](../research/spatial_consensus/step2_v2/pref_weights/method_pw.md#konishi)にある。

1. **支援側の案を本人の選好の証拠にしない**　共有案は支援側が作る。提示した案を本人の提案として扱わず、式(8) のうち提案からの更新の項を使わない。案への反応は、受容・保留・修正要求として別に記録する。
2. **重みに使うのは論点間の比較だけ**　表5 の 4 種類の尤度のうち、使うのは論点（評価項目）間の比較である。具体案どうしの比較（「案 X より案 Y がよい」）は、別の尤度として定義だけを置き、使っていない。比較の相手のない重視は記録だけにする。
3. **比較の形式と持続性を分ける**　比較の表現形式（明示・間接・根拠不足）と、継続的な重み更新に使えるか（継続・今回限り・未確定）を別の軸にする。B の事後分布に掛けるのは、抽出器が継続的と判定した比較だけである。示された案への感想の中の比較は、向きが読めても今後も続くかが決まらないので、その巡の選択にだけ使い、確認の質問の案を残す（採用していない開発上の規則）。単なる言及、不満、同じ希望の反復、案への受容は重みの証拠にしない。再要求の回数だけから継続的な重要度を上げない。
4. **項目間の比較と、操作の選択を分ける**　「増席よりこのベンチを移したい」は、当面の操作の比較として読める。これだけで「座席数と芝生面積のどちらを今後も重視するか」は決まらない。条件付きの譲歩、操作の依頼、受容は、それぞれの意味と適用先を保つ。
5. **B と E を同じ人物モデルに接続する**　B は重みの格子の上に一様な事前分布を置き、事後分布の期待重みを使う。E は、比較と整合する順位の並びごとに式(9) の重みを当てて平均する。十分性・操作目標・範囲は両者で共通にする。2 項目・比較 1 件では、優先した項目の重みは B で約 0.633、E で約 0.667 になる（計算は第4章§4.5）。E を比較に残すのは、小西（2026）が式(9) の重みの付き方の限界を挙げていること（§2.4.1）に対応する。
6. **食い違いを確認に回す**　変更の印のない逆向きの比較は、重みを黙って書き換えず、本人への確認の対象にする（設計案）。§2.4.1 の三つ目の例のような、取り出した比較と本人の選好の食い違いを想定した、本研究の判断である。
7. **推定の使い先**　期待重みは、複数人の希望を集約して配置候補を選ぶ処理に渡す。小西（2026）の交渉の評価（提案の受諾や合意の成立）とは区別する。

証拠の種類の対応を表2.1 に示す。右の列は、LLM の本人役が演じる 2 ペルソナとの 6 対話（R2。第5章§5.5.1）で、証拠抽出器が取り出した証拠の件数である。保存記録を規則で分類した事後の集計で、人手の確認はない。

**表2.1　小西（2026）のシグナルの区分と、本研究の記録の対応**（件数は開発版 v7 の[分類の集計](../research/spatial_consensus/step2_v2/pref_weights/v7/runs/pw-v7-20261216a/taxonomy/taxonomy_summary.json)の、抽出器の型ごとの値。第5章§5.3.2 の表5.7 は、十分性 30・不要 3・受容 93 を一つの行にまとめている）

| 先行研究の区分 | 本研究での扱い | R2 の抽出段階の記録 |
|---|---|---|
| 論点間の比較（A を B より重視） | 直接・間接の表現と持続性を分け、継続する比較は重みの更新に使う。今回限り・持続性が未確定の比較は、その巡だけに使う | 取り出された証拠は 0 件 |
| 論点の単独の重視 | 比較の相手がないので記録だけ（重みは変えない） | 0 件 |
| 選択肢への態度（この水準がよい・足りている） | 希望（項目・範囲・向き）、十分性、最低水準、今回の操作目標に分ける | 希望 43、操作の依頼 56、十分性 30 |
| 具体案どうしの比較 | 項目間の比較とは別の尤度として定義だけ置いた（未使用） | 該当なし |
| 交渉相手の提案 | 支援側が作った配置案は本人の選好の証拠にしない。案への反応は受容・保留・修正要求として別に記録する | 受容 93、修正要求 14 |

抽出後の検証と適用で件数は変わる。十分性の証拠 30 件のうち 29 件が記録に入り、1 件は検証で不採用だった（同じ集計）。保存記録から数えた十分性の確定イベントも 29 件である（第5章§5.3.4）。受容は、証拠としては 93 件取り出されたが、実行時の終了判定が受容と数えたのは、照合と比べられる 117 反応のうち 38 件だった（第5章§5.5.2）。

空間の希望に固有の点が三つある。第一に、希望は対象と範囲を伴う（どの木の近くか、芝生のどの縁か）。範囲や関係が定義にない希望は、項目の重みをどう置いても評価に入らない。第二に、「席を増やすより、そのベンチを移してほしい」のような発話は、評価項目どうしの比較ではなく、今回の操作の選択である。第三に、「12 席以上」は最低水準で、それを超える分の利益があるかは述べていない。空間的な具体性（数値、物体間の関係、領域の配置、用途、印象）ごとの集計は第5章§5.3.2 に示す。

本研究が調べるのは、ある人が公開した空間属性間の優先関係を使うと、同じ編集候補から選ぶ次案が変わるかである。本人の選択の予測、共有案での優先項目の改善、同じ案での他者の希望の維持を別々に測る。各人の反応は、実際に案を提示した対話でだけ評価する。台本の優先発話だけを変えた 12 入力（開発確認。第5章§5.4.2）では、B と E の共有案は一致した。人工の比較証拠による統制診断（第5章§5.4.4）には、本人単独の採点では二つの案の順位が変わらないまま、共有案だけが替わった例がある。共有案の切替は、選ばれた 2 案の個人内の相対順位だけでは説明できない。全候補の順位を使う集約方式との優劣は調べていない。

### 2.4.3 満足度・重要度・尺度と効用の集約

**順序の情報と重みの値**　発話から得られるのは、多くの場合「A を B より重視する」という順序で、その強さは分からない。式(9) のような順位からの固定の重み、順序と整合する仮説の集合、仮説の事後分布は、同じ順序の情報の異なる扱い方である。模擬の選好を使った開発確認では、比較が 1 件の場合、事後分布の平均による予測は、対応する固定の重みでも再現できた（第5章§5.4.1、付録B の旧§5.19）。分布は、仮定したモデルの中での不確かさを表す。矛盾や反復の出所は別に履歴に残しており、固定の重みの方式でも記録できる。

**重みと尺度**　加法型の効用では、重みの意味が各項目の正規化の幅に依存する。重みの値だけを重要度の強さとして比べられない。[Greco ら（2008）](https://doi.org/10.1016/j.ejor.2007.08.013)は参照案の順位と整合する価値関数の集合を、[Sobrie ら（2018）](https://doi.org/10.1016/j.ejor.2017.03.021)は非線形の部分価値を扱う。評価する範囲と項目の分割も、重みの解釈に関わり得る。要旨によれば、[Fischer（1995）](https://doi.org/10.1006/obhd.1995.1048)は属性の値の幅に対する重みの感度を、[Weber ら（1988）](https://doi.org/10.1287/mnsc.34.4.431)は属性を細かく分けた時の重みの変化を、人による重み付けの実験で調べた（どちらも本文は読んでいない）。人による重み付けの性質と、実装の正規化や重複した加点の影響は、分けて論じる。

**人物内の重みと人物間の集約**　空間計画では、[Ghavami ら（2022）](https://doi.org/10.1016/j.landusepol.2022.106256)が、計画担当者役が交渉前に入力する用途適性の基準の重み（図3b・表2）と、案の選択履歴から推定する自己・他者の利得や公平性への重みを、別の層として分けた。[Jovine ら（2026）](https://ijcai.org/proceedings/2026/403)の LISTEN は、自然言語による多目的の選択を、効用関数の改訂と候補間の比較から扱う。本研究の統制比較では、人物間の集約の規則（各人の不満の平均と滑らかな最大。第4章§4.7）を固定し、人物内の項目の重みを求める方法（等重み A・ベイズ更新 B・順位重み E）だけを変えた。各人について不満を算出してから集約する点は、Bakker ら（2022）と共通する（§2.3）。

**推定の精度と支援の効果**　小西（2026）では、推定の誤差と交渉の成果が一致しなかった（§2.4.1）。本研究の模擬の検証でも、推定した重みの差が共有案を変えるかは、候補集合の構造に依存した（第5章§5.4.1、付録B の旧§5.20）。重みの推定精度だけでは、支援の効果を代理できない。

### 2.4.4 訂正・十分性・範囲・候補の生成

**言語が指す範囲**　[Lin ら（2022）](https://aclanthology.org/2022.acl-long.585/)は、言語が現在の行動と、別の状況にも及ぶ選好の両方を伝える点を扱った。本研究の範囲つきの希望（「東側にも座れる場所」）は、同じ項目でも敷地のどの部分の値を指すかを発話から決め、項目と範囲の組で記録する。範囲が決まらない希望（曖昧な「中央」、未定義の場所、「どちらか」「均等」）は、推定で埋めず、敷地全体の希望にも置き換えず、保留として記録する。保留した項目を重みの分母から外す扱いを、開発上の規則として試した。

**具体案の選択からの推定**　[Handa ら（2024）](https://arxiv.org/abs/2403.05534)は、具体案の二択を推定に使い、本人による未使用の案対の選択で評価した（プレプリント）。本研究の論点間の優先の発言と、模擬の案対による評価とは、入力も正解の出所も異なる。

**訂正を選好の証拠にする範囲**　[Dragone ら（2017）](https://doi.org/10.3389/frobt.2017.00071)は、案の比較、利用者による改善、特徴の不足に関するフィードバックを扱い、[Erculiani ら（2018）](https://paolodragone.com/files/pdf/erculiani2018automatic.pdf)は、利用者が直した配置との差から学習して次の配置を合成する方法を、模擬利用者で評価した。本研究は、複数人の場で支援側が作った案への反応を扱う。支援側自身による編集は、本人の比較判断に数えない。「元に戻してほしい」は今回の操作目標として、その案に限って満たす。継続的な重みの証拠にするのは、本人が項目間の優先を明示した発話だけに留めた。今回限りの譲歩を弱い比較として継続的な重みに掛ける対照（模擬の選好を使った開発確認）では、案対の予測が悪化する設定と改善する設定があった（付録B の旧§5.21）。譲歩の適用期間と、評価側が仮定した重要度は、区別して検討する。

**特徴の不足**　Dragone ら（2017）は、評価に使う表現自体が足りない場合も扱う（批評を受けて新しい特徴を足す）。本研究では、既存の指標で表せない希望（物体間の関係、減らす向き、新しい種類）を、評価に入れない区分として保持し、既存の指標へ置き換えない。

**十分性と部分価値**　Sobrie ら（2018）の非線形の部分価値に対し、本研究の十分性は、基準量を超える利益だけを 0 にする規則で、部分価値の形を発話で変える暫定の規則である。重要度の低下とは読まず、記録の形で分けた。十分性と今回の操作目標は、同じ採点で同時に扱う。十分と述べた人の項目でも、他の人の範囲つきの操作目標で増え得る（絶対の上限として扱わない）。Jovine ら（2026）が扱う効用関数の改訂に対し、本研究が発話で変えるのは部分価値のこの一部に限られる。

**候補の生成**　配置編集の研究は、言語から配置を直接生成するものが多い（§2.1）。本研究は、公開の環境データだけから置き場と編集候補を列挙し、人物別の記録で採点する。希望を満たす案が「候補にない」のか「あるが選ばれない」のかを、希望ごとに分けて記録できる。優先の発話が配置に届かない理由も、候補の不在、他の希望との両立、集約の三つに分けて記録できる。一方で、候補は置き場の規則と最大 2 編集、形の候補の切替に限られ、領域の分割・統合や通路の変更は表せない。

**計画案を人物に対応させる時の注意**　市民参加のワークショップの班別の計画案（境南ふれあい広場、石山公園）は、文献ではなく原資料である。R2 のペルソナは境南の 2 班の案を参考にした（第5章§5.5.1）。石山の案は実験に使っていない。班別の計画案は一人の個人の理想ではなく、重みや許容条件を含まない。班を模擬ペルソナに対応させる時は、原資料の希望と、実験用に置く重要度・許容条件を区別する。石山の A 班は一つの大きな芝生、C 班は主動線を挟む二つの芝生を描いた。仮に両者が同程度に芝生を重視するとしても、面積の増減と重みだけでは、望む構成の違いを表せない。

### 2.4.5 抽出の検証と複数の解釈

発話から好みを構造化する研究（§2.2）に対し、本研究は、LLM の出力（証拠）、形式の検証、人物別記録への適用を別の段に分けた。言語モデルは発話の意味と根拠の範囲だけを出力し、記録への適用・重み・選択・終了判定は数理処理が行う（第4章§4.3）。検証では、根拠の範囲が発話の部分文字列か、数量の数字が発話にあるか、持続する希望と今回限りの操作が混ざっていないか、重みや効用の欄を出力していないかを調べる。比較の向きの誤りや範囲の脱落のような、形式の上では正しい誤りは検証で止まらず、配置の選択を変え得る。

**振る舞いの試験**　[Ribeiro ら（2020）](https://aclanthology.org/2020.acl-main.442/)の CheckList は、正解率だけでなく、最小限の機能の試験、言い換えても結論が変わらないことの試験、入力の変更に対して出力が決まった向きに変わることの試験を分ける（同論文 §2.2）。本研究の意味対照 25 組（開発担当が作った対照例での抽出診断。第5章§5.3.1）は、この考え方を使っている。優先の向きの反転、追加と削減、最新案と旧案の受容は、変わるべき向きを期待する対である。明示の比較と間接的な比較の対は、言い方が違っても重みが同じになることを期待する対である。違いは、期待を出力のラベルではなく、適用後の人物別記録・重み・共有配置の選択・終了判定に置いたことにある。抽出の誤りは、抽出、検証での停止、変換、記録への適用、選択、終了の段に分けて数えた。専用のライブラリは使っていない。

**曖昧な発話**　曖昧な文に単一の正解を置かない評価の考え方（[Liu ら（2023）](https://aclanthology.org/2023.emnlp-main.51.pdf#page=4)の AMBIENT。調査記録の補足表による確認）に対し、本研究は、許容する別の解釈と、その解釈で記録・重みがどうなるかを、結果を見る前に書いて固定した。「芝生は多少狭くても気になりませんが、座る場所が足りないのは困ります」は、間接的な比較とも、譲歩や許容とも読める。前者では重みが変わり、後者では変わらない。

**選好の注釈**　交渉の対話で選好や戦略を注釈する研究（[Cadilhac ら（2012）](https://aclanthology.org/S12-1018/)、[Chawla ら（2021）](https://aclanthology.org/2021.naacl-main.254/)の CaSiNo）に対し、本研究は §2.4.2 の 3 の二つの軸（表現形式と持続性）を置いた。この区分は本研究で置いたもので、妥当化された尺度ではない。注釈は開発担当一人によるもので、独立した注釈者はいない。

### 2.4.6 重みと候補順位の感度

[Lahdelma と Salminen（2001）](https://doi.org/10.1287/opre.49.3.444.11220)は、どの重みで各候補が首位になるかを調べる SMAA を、全順位を扱う SMAA-2 へ拡張した。確認したのは[著者の要旨](https://sal.aalto.fi/publications/abstracts/plah01.html)までで、本文は読んでいない。

本研究の「選択の地図」は、この考え方のうち「重みの空間のどこでどの候補が首位になるか」だけを、有限個の格子点で調べる感度分析である。他者の重みを固定し、一人の重みを刻み 0.1 の格子点に順に置き、各点で選ばれる共有案と、その人だけで採点した第一候補を数える。人工の比較証拠による統制診断（第5章§5.4.4）では、L字型の敷地の 2 項目条件で、模擬の人物 PB の重みを置いた 9 格子点のうち、共有案が案 x になるのは 4 点、案 y が 4 点、別の案が 1 点だった。3 項目条件では 36 格子点のうち 35 点で x だった。

次の三つは別の量で、本研究が求めたのは一つ目だけである。

- **格子点の割合**　ある案が首位になる格子点の数を、格子点の総数で割った値。格子の取り方（刻み、各成分の下限）で変わる。
- **発話を観測した後の確率**　ベイズ更新 B の事後分布で各格子点に重みを付け、案ごとに合計した値。本研究は、事後分布の期待重みで 1 回選ぶ処理を使っており、格子点の数に事後確率を掛けた集計はしていない。
- **人が案を受け入れる確率**　提示された案を本人が受け入れるかどうか。重みの格子からは求められず、対話でしか観測できない。

したがって、「9 点中 4 点で x」は、発話の後に x が選ばれる確率でも、x が受け入れられる確率でもない。SMAA-2 の全順位の分析（各候補が各順位になる割合）も行っていない。発話に基づく更新で実際にどの配置が選ばれるかは、格子の集計とは別に、保存した比較証拠から計算した（第5章§5.4.4）。

## 2.5 模擬利用者による評価

[Wu ら（2026）](https://doi.org/10.48550/arXiv.2603.03303)の HumanLM は、自然な発話と、利用者の内部状態に忠実な応答を区別する。[Seshadri ら（2026）](https://aclanthology.org/2026.acl-long.2192/)は、模擬利用者と人の対話・成績のずれを示す。[Li ら（2026）](https://arxiv.org/abs/2608.04205v1)の MatrAIx はペルソナ評価のモデル依存を、[Kong ら（2026）](https://doi.org/10.1038/s42256-026-01345-2)は閉ループの対話での意味の収束を扱う。HumanLM と MatrAIx はプレプリントで、査読を経た掲載は確認していない。Kong ら（2026）は掲載版の要旨までを確認し、本文はプレプリントで読んだ。

本研究の対話は LLM の本人役を用いるため、これらの指摘に従い、本人役の受容と私的条件の充足を別に数え、忠実度の違反を除外せずに報告する（第3章§3.6、第5章§5.5）。模擬利用者での結果を、人一般への効果とは扱わない。

模擬利用者による評価では、評価用の真の選好が支援側へ漏れないことと、本人役が方式の内部状態を知らないことが前提になる。本研究は、支援処理の引数を公開の許可項目だけにし、合成した識別値の走査と、私的設定の入れ替えによる不変の確認を行った。本人役の入力は、自分の私的根拠と公開情報だけから組み立て、方式名・重み・候補の順位・採点を渡す経路を持たない（第4章§4.12）。2 ペルソナとの対話（R2）は、この入力で行った（第5章§5.5.1）。

## 2.6 旧研究からの経緯

本研究の前段として、単一利用者の距離の好みを明示的な証拠として保持する方式を検討した（旧研究の原稿の第1〜5章）。明示状態が全履歴LLMを上回る配置適合は確立せず、短い履歴の欠落をメモリが補う観測にとどまった。これらは複数人の合意形成の効果の証拠ではなく、本研究では問いの出発点と、評価で注意すべき点（比較条件の統制、模擬利用者の限界）として位置付ける。本編・付録のどちらに置くかは、著者と指導教員の判断を待つ（THS-01）。

## 2.7 本研究の位置付け

本研究は、既存研究の要素（関係制約による配置、個人の記憶、ラウンド型の仲介、発話からの選好推定、模擬利用者による評価）を組み合わせ、**私的な理想を持つ複数人が公開発話だけで希望を伝える条件**で、人物別の希望の保持と共有案の選択を調べる。先行研究から取り入れた仕組みと、本研究で変えた部分を表2.2 にまとめる。

**表2.2　先行研究から取り入れた仕組みと、本研究で変えた部分**（式ごとの対応は第4章§4.13、証拠の種類の対応は表2.1）

| 領域（節） | 取り入れた仕組み | 本研究で変えた部分 | 本研究が確かめていないこと |
|---|---|---|---|
| 空間配置の生成・編集（§2.1、§2.4.4） | 関係を制約として扱い、幾何条件を硬く守る | 一度の指示から配置を作るのではなく、公開の環境から編集候補を列挙し、人物別の記録で採点して選ぶ | 言語から直接配置を生成する方式との比較 |
| 空間的な好みと個人の記憶（§2.2） | 記録に出所・版・履歴を持たせ、訂正を記録へ反映する | 複数人の希望を人物別に持つ。今回限りの操作と持続する希望を分ける。理想図を支援側へ渡さない | 記憶の構造による配置適合の向上 |
| 合意形成・仲介・共創（§2.3） | 案 → 各人の反応 → 再提案の繰り返し。相手への同意と、相手の寄与の取り込みを区別して読む | 対象が空間配置である。記録上の合意、発話上の受容、私的条件の充足を分ける。他者への言及、提案の変更、配置への反映、受容を別々に追う | 仲介の質問や代替案の提示の効果。人の合意形成や共創の促進 |
| 自然言語からの選好推定（§2.4.1・§2.4.2・§2.4.5） | 発話から証拠を取り出し、複数の仮説を保ち、推定を次の案の評価に使う | 証拠を、希望・十分性・操作の依頼・反応・項目間の比較に分ける。比較は表現形式と持続性を分ける。支援側の案は証拠に含めない | 自然な発話に対する抽出の正しさ（人の注釈との一致） |
| ベイズ更新と順位重み（§2.4.1・§2.4.2） | 比較の尤度による仮説の更新（小西 2026 の表5・式(8)）と、順位から重みへの換算（式(9)） | B は格子上の一様な事前分布と期待重みを使う。E は整合する順位の重みの平均を使う。提案からの更新の項は使わない | 推定した重みの正しさ（人の真の選好との一致）。ベイズ更新が等重みや順位重みより良い案を選ぶこと |
| 満足度と重要度（§2.4.3・§2.4.4） | 加法型の価値関数、部分価値、評価範囲と重みの関係 | 配置の物理量を、場面で固定した尺度で 0〜1 に写す。十分性は基準量を超える利益だけを 0 にする。希望に範囲を持たせる | 尺度と満足度の形が、人の満足と対応するか |
| 効用の集約（§2.3、§2.4.3） | 各人について不満を算出してから集約する。人物内の重みと、人物間の配慮を別の層にする | 人物間の集約の規則を固定し、人物内の重みの求め方（A・B・E）だけを変えて比べる。編集の数に比例する費用を足す | 人が公平と感じ、納得する集約かどうか |
| 重みと候補順位の感度（§2.4.6） | 重みの空間のどこでどの候補が首位になるかを調べる考え方 | 有限個の格子点での首位の集計に限る | 事後確率による集計、全順位の分析、受容の確率 |
| 模擬利用者による評価（§2.5） | 模擬利用者の受容と、内部条件への忠実さを分けて報告する | 本人役の入力を私的根拠と公開情報だけから作り、方式名・重み・採点を渡さない | 人による評価 |

貢献の候補は、発話の解釈、人物内の重み、実行可能な編集、集約後の選択を対応付け、選択が変わる条件と他者への影響を検討できる点にある（第1章§1.5）。人物別の発話を、希望・重要度・十分性・今回の操作・譲歩・反応に分けて保持し、どの記録が候補の採点と選択に届いたかを、候補の存在と選択を分けて追跡する。方式の優位性は未確立で、効果の優位は主張しない。

<a id="references"></a>
## 参考文献

本文の「著者（年）」と一対一に対応する。書誌は文献メモ、手法選定の記録、調査記録にある範囲で書き、記録にない項目は「未確認」とした。2026-12-19 に、未確認だった著者名・題名・ページを、各文献の公式のページ（会議録、ACL Anthology、arXiv、出版社）で確かめて補った。出版社のページを取得できなかった 9 件（Tessler ら、Innes と Booher、Weinberger と Fischer、Slovic の著者名と巻号、Jin ら、Niwa ら、Samaradivakara ら、Zha ら、Lee らのページ）は、DOI の登録情報による。各項目の末尾に、本文で引用した節と、確認の程度を書く。確認の欄の「本文（§…）」は、文献メモまたは調査記録の主要文献の項に記録された、読んだ範囲である。「調査記録の補足表での確認」は、補足表の記述だけを根拠にしている。調査記録は原典を確かめるための入口として使い、記録の中の評価や提案は根拠にしていない。2026-12-19 に、小西（2026）、Konishi ら（2026）、Ghavami ら（2022）、Tessler ら（2024）の該当箇所を原文と照合した。その後の通読（同日）では外部の照会をしていない。体裁（配列、著者名の表記、和文・欧文の書式）は提出形式に合わせて後で整える。

- **Bakker ら（2022）**　Michiel A. Bakker, Martin J. Chadwick, Hannah R. Sheahan, Michael Henry Tessler, Lucy Campbell-Gillingham, Jan Balaguer, Nat McAleese, Amelia Glaese, John Aslanides, Matthew M. Botvinick, Christopher Summerfield. *Fine-tuning language models to find agreement among humans with diverse preferences*. Advances in Neural Information Processing Systems 35（NeurIPS 2022）, pp.38176–38189. [会議録の本文](https://proceedings.neurips.cc/paper_files/paper/2022/file/f978c8f3b5f399cae464e85f72e28503-Paper-Conference.pdf)。引用: §2.3、§2.4.3。確認: 本文（§3–4、付録D.5）。
- **Cadilhac ら（2012）**　Anaïs Cadilhac, Nicholas Asher, Farah Benamara. *Annotating Preferences in Negotiation Dialogues*. \*SEM 2012, pp.105–113. [ACL Anthology](https://aclanthology.org/S12-1018/)。引用: §2.4.5。確認: 本文（§2.2、§3–5、表1・2）。
- **Chawla ら（2021）**　Kushal Chawla, Jaysa Ramirez, Rene Clever, Gale Lucas, Jonathan May, Jonathan Gratch. *CaSiNo: A Corpus of Campsite Negotiation Dialogues for Automatic Negotiation Systems*. NAACL 2021, pp.3167–3185. [ACL Anthology](https://aclanthology.org/2021.naacl-main.254/)。引用: §2.4.5。確認: 本文（§2–3、表2）。
- **Dragone ら（2017）**　Paolo Dragone, Stefano Teso, Andrea Passerini. *Constructive Preference Elicitation*. Frontiers in Robotics and AI 4, 71（巻年 2017、公開は 2018 年 1 月）. [DOI 10.3389/frobt.2017.00071](https://doi.org/10.3389/frobt.2017.00071)。引用: §2.4.4。確認: 本文（§4–6）。
- **Erculiani ら（2018）**　Luca Erculiani, Paolo Dragone, Stefano Teso, Andrea Passerini. *Automating Layout Synthesis with Constructive Preference Elicitation*. ECML PKDD 2018, LNAI 11053, pp.254–270（刊行 2019）. [DOI 10.1007/978-3-030-10997-4_16](https://doi.org/10.1007/978-3-030-10997-4_16)、[著者版](https://paolodragone.com/files/pdf/erculiani2018automatic.pdf)。引用: §2.4.4。確認: 本文（§3、§4）。
- **Fischer（1995）**　Gregory W. Fischer. *Range Sensitivity of Attribute Weights in Multiattribute Value Models*. Organizational Behavior and Human Decision Processes 62(3), pp.252–266. [DOI 10.1006/obhd.1995.1048](https://doi.org/10.1006/obhd.1995.1048)、[要旨](https://scholars.duke.edu/publication/771230)。引用: §2.4.3。確認: 要旨まで。
- **Gao ら（2024）**　Ge Gao, Alexey Taymanov, Eduardo Salinas, Paul Mineiro, Dipendra Misra. *Aligning LLM Agents by Learning Latent Preference from User Edits*（CIPHER）. Advances in Neural Information Processing Systems 37（NeurIPS 2024, Main Conference Track）, pp.136873–136896. [会議録](https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html)。引用: §2.2。確認: 出版版の本文（§2–3、§4.4）。
- **Ghavami ら（2022）**　S. M. Ghavami, M. Taleai, T. A. Arentze. *An intelligent web-based spatial group decision support system to investigate the role of the opponents’ modeling in urban land use planning*. Land Use Policy 120, 106256. [DOI 10.1016/j.landusepol.2022.106256](https://doi.org/10.1016/j.landusepol.2022.106256)、[著者機関の本文](https://research.tue.nl/files/206952569/1_s2.0_S0264837722002836_main.pdf#page=4)。引用: §2.4.3。確認: 本文（§3.2 式(2)–(4)、§4.3、§5）。12/19 に図3b とその説明・表2 を照合した。
- **Greco ら（2008）**　Salvatore Greco, Vincent Mousseau, Roman Słowiński. *Ordinal regression revisited: Multiple criteria ranking using a set of additive value functions*. European Journal of Operational Research 191, pp.415–435. [DOI 10.1016/j.ejor.2007.08.013](https://doi.org/10.1016/j.ejor.2007.08.013)。引用: §2.4.3。確認: 本文（§4.1–4.2、§6 の例）。
- **Han ら（2026）**　Binyang Han, Ze Dong, Jingjing Zhang, Ruoyu Wen, Tatsunori Hirai, Adrian Clark, Thammathip Piumsomboon. *Exploring Mediation by an Embodied Virtual Agent in Immersive Triadic Collaborative Decision-Making*. IEEE Transactions on Visualization and Computer Graphics 32(5), pp.4451–4460（IEEE VR 2026）. [DOI 10.1109/TVCG.2026.3679103](https://doi.org/10.1109/TVCG.2026.3679103)。引用: §2.3。確認: 誌面版の本文（§3、§5–6）。
- **Handa ら（2024）**　Kunal Handa, Yarin Gal, Ellie Pavlick, Noah Goodman, Jacob Andreas, Alex Tamkin, Belinda Z. Li. *Bayesian Preference Elicitation with Language Models*. [arXiv:2403.05534](https://arxiv.org/abs/2403.05534)。引用: §2.4.4。確認: プレプリント版の本文（§2.2、§3.1–3.6、§4.3–6）。正式な掲載先は未確認。
- **Hindriks と Tykhonov（2008）**　Koen Hindriks, Dmytro Tykhonov. *Opponent Modelling in Automated Multi-Issue Negotiation Using Bayesian Learning*. AAMAS 2008, pp.331–338. [会議録の本文](https://www.ifaamas.org/Proceedings/aamas08/proceedings/pdf/paper/AAMAS08_0385.pdf)。引用: §2.4.1。確認: 本文（§3.1–3.2、§4）。
- **Hwang と Diao（2026）**　Tao Hwang, Yishi Diao. *AMU: Admission and Memory Update for Personalized Conversations — Structured Memory with SLM Guided Control*. NORA 2026 Workshop, pp.1–14. [ACL Anthology](https://aclanthology.org/2026.nora-1.1/)。引用: §2.2。確認: 本文（§3.1–3.4、§4、Limitations）。ワークショップ論文である。
- **Innes と Booher（1999）**　Judith E. Innes, David E. Booher. *Consensus Building as Role Playing and Bricolage: Toward a Theory of Collaborative Planning*. Journal of the American Planning Association 65(1), pp.9–26. [DOI 10.1080/01944369908976031](https://doi.org/10.1080/01944369908976031)。引用: §2.3。確認: 本文（pp.9–12、13–14、17–23）。
- **Jin ら（2026）**　Semin Jin, Donghyuk Kim, Jeongmin Ryu, Kyung Hoon Hyun. *Behavior-Aware Anthropometric Scene Generation for Human-Usable 3D Layouts*. CHI 2026（論文内のページ 1–20。論文番号は未確認）. [DOI 10.1145/3772318.3790341](https://doi.org/10.1145/3772318.3790341)。引用: §2.2。確認: arXiv v1 の本文（§3.2、§4〜7）。
- **Jovine ら（2026）**　Adam S. Jovine, Tinghan Ye, Francis Bahk, Jingjing Wang, Matthew Ford, David B. Shmoys, Peter I. Frazier. *LISTEN to Your Preferences: An LLM Framework for Multi-Objective Selection*. IJCAI 2026, pp.3621–3629. [DOI 10.24963/ijcai.2026/403](https://doi.org/10.24963/ijcai.2026/403)。引用: §2.4.3、§2.4.4。確認: 公式 HTML の本文（§3.2–3.3、§4.1–4.6）。
- **Kong ら（2026）**　Weiyi Kong, Shiyang Lai, Jinghua Piao, James Evans. *Multi-large language model systems exhibit robust semantic collapse*. Nature Machine Intelligence 8(12), pp.1901–1911（2026-12-01 公開）. [DOI 10.1038/s42256-026-01345-2](https://doi.org/10.1038/s42256-026-01345-2)。引用: §2.5。確認: 掲載版は書誌と要旨まで。本文はプレプリント（arXiv:2605.17193v3）で確認し、掲載版との逐語の照合はしていない。
- **Konishi ら（2026）**　Yuta Konishi, Kento Yamamoto, Eisuke Sonomoto, Rikuho Takeda, Ryo Furukawa, Yusuke Muraki, Takafumi Shimizu, Kazuma Fukumura, Yuya Kanemoto, Takayuki Ito, Shiyao Ding. *Preference Estimation via Opponent Modeling in Multi-Agent Negotiation*. Findings of ACL 2026, pp.28049–28058. [ACL Anthology](https://aclanthology.org/2026.findings-acl.1398/)。引用: §2.4.1。確認: 本文（§3.1–3.3、式(3)–(5)、§4）。12/19 に §3.2 の対象の 4 区分と §3.3 の更新を照合した。小西（2026）と同じ研究系列で、独立した追試とは数えない。
- **小西（2026）**　小西悠太『LLMマルチエージェント交渉における自然言語情報を活用した相手モデリングによる選好推定』京都大学大学院情報学研究科 修士論文（最終稿 2026-01-26）。未公刊。引用: §2.4.1、§2.4.2、§2.4.3、§2.7。確認: 手元の PDF の本文（§2.3、§3.3 表4・5、式(8)、§3.4 式(9)、第5章）。12/19 に §3.3、§3.4、§5.2（pp.34–35）を照合した。表10 と本文で B1 の点数に相違があるため、両者に共通する B1 と B2 の大小関係だけを引用している。式(9) の重みの付き方に関する第5章の記述は、2026-12-14 の読み取り（[開発版 v2 の方法書](../research/spatial_consensus/step2_v2/pref_weights/v2/method_pw_v2.md)）によるもので、12/19 の照合の対象には含めていない。**未公刊の修士論文の引用形式は判断待ち**（指導教員に確認する）。
- **Lahdelma と Salminen（2001）**　Risto Lahdelma, Pekka Salminen. *SMAA-2: Stochastic Multicriteria Acceptability Analysis for Group Decision Making*. Operations Research 49(3), pp.444–454. [DOI 10.1287/opre.49.3.444.11220](https://doi.org/10.1287/opre.49.3.444.11220)、[著者の要旨](https://sal.aalto.fi/publications/abstracts/plah01.html)。引用: §2.4.6。確認: 要旨まで。題名と著者名は 12/19 に著者の要旨のページで確かめた。文献メモに記録がなく、本章が唯一の記録である。
- **Lee ら（2026）**　Hyeonmin Lee, Zheng Wei, Kyungmin Kwon, Jumin Seo, Jiwon Park, Hayoung Oh. *SPHERE: Adaptive VR Indoor Scene Generation via LLM-Enhanced Spatial Preference Learning and Human-in-the-Loop RL*. ISMAR 2026、IEEE TVCG（論文内のページ 1–11。巻号は未確認）. [DOI 10.1109/TVCG.2026.3747459](https://doi.org/10.1109/TVCG.2026.3747459)。引用: §2.2。確認: プレプリント版（arXiv:2610.02023v1）の本文。正式な掲載版との差分は照合していない。
- **Li ら（2026）**　Xiaomin Li ほか 92 名（計 93 名。arXiv のページによる）. *MatrAIx: Simulating the World with 8.3 Billion Persona Agents*. [arXiv:2608.04205v1](https://arxiv.org/abs/2608.04205v1)。引用: §2.5。確認: プレプリント版の本文（§3–6、Appendix H–J・M）。会議での採択は未確認。
- **Lin ら（2022）**　Jessy Lin, Daniel Fried, Dan Klein, Anca Dragan. *Inferring Rewards from Language in Context*. ACL 2022, pp.8546–8560. [ACL Anthology](https://aclanthology.org/2022.acl-long.585/)。引用: §2.4.4。確認: 本文（§3.1、§4.1、§6）。
- **Liu ら（2023）**　Alisa Liu, Zhaofeng Wu, Julian Michael, Alane Suhr, Peter West, Alexander Koller, Swabha Swayamdipta, Noah A. Smith, Yejin Choi. *We’re Afraid Language Models Aren’t Modeling Ambiguity*（AMBIENT）. EMNLP 2023, pp.790–807. [ACL Anthology の本文](https://aclanthology.org/2023.emnlp-main.51.pdf#page=4)。引用: §2.4.5。確認: 調査記録の補足表での確認（§2–3、表1）。
- **Luce（2008）**　R. Duncan Luce. *Luce’s choice axiom*. Scholarpedia 3(12):8077. [DOI 10.4249/scholarpedia.8077](https://doi.org/10.4249/scholarpedia.8077)。引用: §2.4.1。確認: 著者本人による解説（式(4)）で、原著に対しては二次資料に当たる。1959 年の原著（*Individual Choice Behavior: A Theoretical Analysis*. New York: Wiley）は未確認で、書誌はこの解説の文献欄による。
- **Niwa ら（2025）**　Ryogo Niwa, Shigeo Yoshida, Yuki Koyama, Yoshitaka Ushiku. *Cooperative Design Optimization through Natural Language Interaction*. UIST 2025（論文内のページ 1–25。論文番号は未確認）. [DOI 10.1145/3746059.3747789](https://doi.org/10.1145/3746059.3747789)。引用: §2.3。確認: arXiv v1 の本文（§4、§5–6）。
- **Noh ら（2026）**　Seongrae Noh, RyunHa Lee, HyeongYeop Kang. *PreferenceScene: Personalized Indoor Scene Synthesis from Feedback*. [arXiv:2611.32099v1](https://arxiv.org/abs/2611.32099)。引用: §2.2。確認: プレプリント版の本文と補遺。会議での採択は未確認。
- **Ribeiro ら（2020）**　Marco Tulio Ribeiro, Tongshuang Wu, Carlos Guestrin, Sameer Singh. *Beyond Accuracy: Behavioral Testing of NLP Models with CheckList*. ACL 2020, pp.4902–4912. [ACL Anthology](https://aclanthology.org/2020.acl-main.442/)。引用: §2.4.5。確認: 本文（§2.2、図1、§3–4）。
- **Samaradivakara ら（2026）**　Yasith Samaradivakara, Valdemar Danry, Paul Pu Liang, Pattie Maes. *Before You Say It: Anticipating Verbal Behavior from Longitudinal Everyday Conversations with LLMs*. UIST 2026（論文内のページ 1–14。論文番号は未確認）. [DOI 10.1145/3830398.3830532](https://doi.org/10.1145/3830398.3830532)。引用: §2.2。確認: プレプリント版（arXiv:2608.13454v1）の本文（§4–5、§6、Appendix B）。
- **Seshadri ら（2026）**　Preethi Seshadri, Samuel Cahyawijaya, Ayomide Odumakinde, Sameer Singh, Seraphina Goldfarb-Tarrant. *Lost in Simulation: LLM-Simulated Users are Unreliable Proxies for Human Users in Agentic Evaluations*. ACL 2026, Long Papers, pp.47423–47439. [ACL Anthology](https://aclanthology.org/2026.acl-long.2192/)。引用: §2.5。確認: 本文（§3–4、Limitations）。
- **Slovic（1995）**　Paul Slovic. *The Construction of Preference*. American Psychologist 50(5), pp.364–371. [DOI 10.1037/0003-066X.50.5.364](https://doi.org/10.1037/0003-066X.50.5.364)。引用: §2.3。確認: 本文（pp.364–369）。
- **Sobrie ら（2018）**　Olivier Sobrie, Nicolas Gillis, Vincent Mousseau, Marc Pirlot. *UTA-poly and UTA-splines: Additive value functions with polynomial marginals*. European Journal of Operational Research 264(2), pp.405–418. [DOI 10.1016/j.ejor.2017.03.021](https://doi.org/10.1016/j.ejor.2017.03.021)。引用: §2.4.3、§2.4.4。確認: 著者版の本文（§2、§4.2.2、§6.2）。
- **Sun ら（2025）**　Fan-Yun Sun, Weiyu Liu, Siyi Gu, Dylan Lim, Goutam Bhat, Federico Tombari, Manling Li, Nick Haber, Jiajun Wu. *LayoutVLM: Differentiable Optimization of 3D Layout via Vision-Language Models*. CVPR 2025, pp.29469–29478. [arXiv:2412.02193](https://arxiv.org/abs/2412.02193)、[会議録](https://openaccess.thecvf.com/content/CVPR2025/html/Sun_LayoutVLM_Differentiable_Optimization_of_3D_Layout_via_Vision-Language_Models_CVPR_2025_paper.html)。引用: §2.1。確認: 論文と公式コード（手法選定の記録）。
- **Teo ら（2026）**　Theophilus Teo, Allison Jing, Chenkai Zhang, Michael Frederick, Heesook Shin, Yongho Lee, Youn-Hee Gil, Mark Billinghurst, Gun A. Lee. *The effect of facial cue placement in virtual collaboration*. Virtual Reality 30, 論文番号 68. [DOI 10.1007/s10055-026-01332-3](https://doi.org/10.1007/s10055-026-01332-3)。引用: §2.3。確認: 誌面版の本文（§1–3.3、§4.2–4.8）。
- **Tessler ら（2024）**　Michael Henry Tessler, Michiel A. Bakker, Daniel Jarrett, Hannah Sheahan, Martin J. Chadwick, Raphael Koster, Georgina Evans, Lucy Campbell-Gillingham, Tantum Collins, David C. Parkes, Matthew Botvinick, Christopher Summerfield. *AI can help humans find common ground in democratic deliberation*. Science 386, eadq2852. [DOI 10.1126/science.adq2852](https://doi.org/10.1126/science.adq2852)。引用: §2.3。確認: 12/19 に本文の冒頭と図1 を照合した（個人ごとの予測順位を社会的選択で集約する処理）。それ以前の確認は著者による紹介ページまでで、本文の他の節は確認していない。
- **Viappiani ら（2006）**　P. Viappiani, B. Faltings, P. Pu（公式のページは頭文字だけを示す）. *Preference-based Search using Example-Critiquing with Suggestions*. Journal of Artificial Intelligence Research 27, pp.465–503. [JAIR](https://jair.org/index.php/jair/article/download/10477/25110)、[arXiv:1110.0026](https://arxiv.org/pdf/1110.0026#page=29)。引用: §2.3。確認: 調査記録の補足表での確認（§2–3、§5、表7）。
- **Weber ら（1988）**　Martin Weber, Franz Eisenführ, Detlof von Winterfeldt. *The Effects of Splitting Attributes on Weights in Multiattribute Utility Measurement*. Management Science 34(4), pp.431–445. [DOI 10.1287/mnsc.34.4.431](https://doi.org/10.1287/mnsc.34.4.431)。引用: §2.4.3。確認: 要旨まで（p.431）。
- **Weinberger と Fischer（2006）**　Armin Weinberger, Frank Fischer. *A Framework to Analyze Argumentative Knowledge Construction in Computer-Supported Collaborative Learning*. Computers & Education 46(1), pp.71–95. [DOI 10.1016/j.compedu.2005.04.003](https://doi.org/10.1016/j.compedu.2005.04.003)。引用: §2.3。確認: 本文（§4.4、表5、§5）。
- **Wu ら（2026）**　Shirley Wu, Evelyn Choi, Arpandeep Khatua, Zhanghan Wang, Joy He-Yueya, Tharindu Cyril Weerasooriya, Wei Wei, Diyi Yang, Jure Leskovec, James Zou. *HumanLM: Simulating Users with State Alignment Beats Response Imitation*. [arXiv:2603.03303v1](https://doi.org/10.48550/arXiv.2603.03303)。引用: §2.5。確認: プレプリント版（要旨、問題設定と方法の概要、§5、§6）。会議での採択は未確認。
- **Xu ら（2025）**　Wujiang Xu, Zujie Liang, Kai Mei, Hang Gao, Juntao Tan, Yongfeng Zhang. *A-Mem: Agentic Memory for LLM Agents*. Advances in Neural Information Processing Systems 38（NeurIPS 2025, Main Conference Track）, pp.17577–17604. [会議録](https://proceedings.neurips.cc/paper_files/paper/2025/hash/19909c36f51abc4856b4560aff3d36d6-Abstract-Conference.html)。引用: §2.2。確認: 採録版の本文（§3.1–3.4、§4、§6）。
- **Yang ら（2024）**　Yue Yang, Fan-Yun Sun, Luca Weihs, Eli VanderBilt, Alvaro Herrasti, Winson Han, Jiajun Wu, Nick Haber, Ranjay Krishna, Lingjie Liu, Chris Callison-Burch, Mark Yatskar, Aniruddha Kembhavi, Christopher Clark. *Holodeck: Language Guided Generation of 3D Embodied AI Environments*. CVPR 2024, pp.16227–16237. [会議録](https://openaccess.thecvf.com/content/CVPR2024/html/Yang_Holodeck_Language_Guided_Generation_of_3D_Embodied_AI_Environments_CVPR_2024_paper.html)。引用: §2.1。確認: 論文と公式コード（手法選定の記録。関係制約とソルバの記述は主に公式コードによる）。
- **Zha ら（2024）**　Lihan Zha, Yuchen Cui, Li-Heng Lin, Minae Kwon, Montserrat Gonzalez Arenas, Andy Zeng, Fei Xia, Dorsa Sadigh. *Distilling and Retrieving Generalizable Knowledge for Robot Manipulation via Language Corrections*（DROC）. ICRA 2024, pp.15172–15179（DOI 10.1109/ICRA57147.2024.10610455）. [arXiv:2311.10678](https://arxiv.org/abs/2311.10678)。引用: §2.2。確認: arXiv v2 の本文（§III–IV）。
- **Zhen ら（2026）**　Haoyu Zhen, Xiaolong Li, Yilin Zhao, Han Zhang, Sifei Liu, Kaichun Mo, Chuang Gan, Subhashree Radhakrishnan. *3D-Layout-R1: Structured Reasoning for Language-Instructed Spatial Editing*. ECCV 2026, Lecture Notes in Computer Science 17072, pp.523–541（DOI 10.1007/978-3-032-37135-5_29）. [arXiv v1](https://arxiv.org/html/2603.22279v1)。引用: §2.1。確認: arXiv v1 の本文（§3.2–3.3、§4）。
- **Zheng ら（2025）**　Kaizhi Zheng, Xiaotong Chen, Xuehai He, Jing Gu, Linjie Li, Zhengyuan Yang, Kevin Lin, Jianfeng Wang, Lijuan Wang, Xin Wang. *EditRoom: LLM-parameterized Graph Diffusion for Composable 3D Room Layout Editing*. ICLR 2025, pp.86791–86808. [会議録](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d807e7678ba3afd3a904f4af52819e77-Abstract-Conference.html)、[arXiv v1](https://arxiv.org/html/2410.12836v1)。引用: §2.1。確認: arXiv v1 の本文（§3–5）。
