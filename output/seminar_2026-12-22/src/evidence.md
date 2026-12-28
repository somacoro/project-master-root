# ゼミ発表の出典と照合先

発表用の通し番号で、数値の単位と根拠をたどるための記録。発表用の画像と編集可能な図形の座標は、研究側の保存ファイルとは別に [assets](../assets/) に収めた。生データの保存場所や識別子はこの記録内で使う。発表者ノートと[発表原稿](../発表原稿.md)には発言、指す箇所、実験条件または公刊資料の書誌情報を収める。

## 第5稿の申し送りに基づく照合

[申し送り](../../../doc/thesis_submission/notes/slides05.md)と[第5稿](../../../doc/thesis_submission/releases/thesis-20261222-reading05.pdf)は、図や発話の取り違えを防ぐための内部の照合先。選択結果や台詞は以下の保存記録に戻って確かめた。

### 5・6枚目の全体図と15～17枚目の実行例

- [第5稿図4.1](../../../doc/thesis_submission/releases/source-draft05/figures/method_flow.tex)と[第4章](../../../doc/thesis_submission/releases/source-draft05/chapters/04_method.tex)を基に、本人役側のやり取りと支援側の処理に分けた。5枚目の図はL0とL9を使った説明例。本人役の生成や評価専用の条件は支援側の入力に含めない。
- 6枚目の左右は情報の依存関係を示し、同時実行を意味しない。左は発話から人物ごとに扱える希望と比較を記録する経路、右は候補を制約で絞り測定する経路。本人の重みを掛けるのは合流後の満足度。未達条件数、集約した不満と編集費用の順に比較する。
- 旧版の[対話制御](../../../python-backend/plaza_backend/consensus_w6/dialogue6.py)、[解釈と選択](../../../python-backend/plaza_backend/consensus_w6/pipeline6.py)、[反応の扱い](../../../python-backend/plaza_backend/consensus_w6/reactions6.py)と[第5稿の対話結果](../../../doc/thesis_submission/releases/source-draft05/chapters/results_dialogue.tex)を照合。提示後の反応を解釈・記録して終了を判定し、続けるときに次案を生成する。候補の範囲と評価項目は実験ごとに異なる。
- [発話順と案別の記録](rounds.md)に21～33枚目の出典、発話時点で見られた情報、移動の解釈・採点の根拠を示す。44・45枚目の再評価は同じ対話内の提示案に数えない。

### 7～12枚目の話者と比較単位

- 7枚目で二人の希望の組み合わせを実験用に替える。8枚目の効用計算には、2枚目中央と同じ配置を使う。9枚目では優先関係を直接与える。[二項目での比較記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v7/runs/pw-v7-20261216a/diag39/diag39_rows_as_preregistered_2items.json)のD1で、木の近くの席を重視する発話者はPB。PAの総席数と芝生の重みは両方式で各0.5。芝生294.5 m²のまま3席増えると、PAの効用は0.683291から0.745791に上がる。差は0.5 × 3 / 24 ＝ 0.0625。
- 10枚目は[発話解釈の再評価](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_rows.json)。AとBで案が変わった8発話のうち、総席数を重視するPAがP01b、P02b、P05a・b、P06a・bの6発話。東側の木の近くの席を重視するPBがP09b・P20aの2発話。発話者が替わるため、9枚目の「相手」は10枚目の6発話では本人に当たる。
- 11枚目の[履歴別照合](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/v4d_agg_detail.json)では、基本と拡張のどちらでもA・Bの第一候補が異なったのは、12枚目の履歴5第1巡。同じ履歴・巡を2事例として数えない。

### 16・17・20・44・46枚目の解釈と選択

- 15・21～25枚目は反復1のB。論文本文42～43頁の方式Aと同じ配置でも発言は異なる。16・17・26～33枚目は反復2のB。初発と応答順も反復間で異なる。[対話別の照合記録](r2_sources.md)に案番号別の対応を記した。
- [第4班役の第5案への発話の抽出](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/support/outputs/r2B_I_G4-k05.json)では移動要求の評価項目が空で、[選択時の記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/support/rounds/round5.json)に照らすと適用を保留した。第3班役の条件付き移動は記録されても採点には使えなかった。[評価項目と検査](../../../python-backend/plaza_backend/consensus_w5/iprime3.py)、[変換](../../../python-backend/plaza_backend/consensus_w6/convert6.py)、[選択前の処理](../../../python-backend/plaza_backend/consensus_w6/pipeline6.py)を参照。席数や面積の項目間の優先順と、特定のベンチをどうするかという操作の優先順を区別する。
- [事後に候補を点検した記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v7/runs/pw-v7-20261216a/move/move_summary.json)のT2と実行時の候補集合の識別値はともに15b906631b715a24。15,736候補中2,875件で対象のベンチが動く。希望の場所や通路条件まで満たした数ではない。44枚目右は評価規則等も変更した未提示案で、実際の第6案は17・32枚目に掲載した。
- [発話と重み更新](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/chain_summary.json)と[各案での判定](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/score_by_dialogue.json)を分けて扱った。優先の明示2発話、間接的な根拠4発話に対し、重み更新に使える比較は全60巡で記録なし。最終の第10案で二人の必要条件を満たしたのは6対話、事後AI照合による双方受容は5対話、合意終了は0対話。

### 19枚目と想定問答18の比較条件

[開発診断の条件](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v22/results_v22_2026-12-22.md)§7.1・9.2と[無送信での動作確認](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v23/results_v23_2026-12-22.md)§5.2に対応。[FHへの入力](../../../python-backend/plaza_backend/consensus_w22/fh22.py)と[直接編集の指定](../../../python-backend/plaza_backend/consensus_w13/fh13.py)、[方式の分岐](../../../python-backend/plaza_backend/consensus_w23/runner23.py)、[Bの列挙・採点](../../../python-backend/plaza_backend/consensus_w23/pipeline23.py)、[評価側の参照候補](../../../python-backend/analysis/spatial_step2_pw_v23_evalpilot.py)を照合した。公開環境と許す操作をそろえても、FHに候補一覧を渡すことにはならない。各班に対応する図を各役に渡す。予備2対話は別枠とし、8対話案は教授相談後に決定する。

|通し番号|照合先|比較の単位と読み方|
|---|---|---|
|1～5・34|[目的と情報境界](../../../doc/research/spatial_consensus/README.md)・[教授相談の記録](../../../doc/research/spatial_consensus/decisions_and_open_questions.md)のP1～P6・[俯瞰図の復元](../../../doc/research/spatial_consensus/step1_v1/results_2026-12-04.md)|2、5枚目の台詞は説明用の作例。12月4日の議事録と、12月8日に補足された増減の助言は別の記録。画像10件は同じ5場面の2画質。|
|2・5・7・10・38～40|[配置別の座標と測定値](layout_sources.md)・[環境設定](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/env_lsite_TBG.json)・[36発話の事後比較](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_rows.json)|L字型広場の同一の基準案と340候補。1台3席と仮定。東側の木の近くの席と総席数を区別。中央から右への連続変更ではない。|
|7・36|[入力作例](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/protocol/items_public.json)・[対象発話の抽出結果](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/runs/pw-i3-20261215a/support/outputs/c090.json)・[作例ごとの採点](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/runs/pw-i3-20261215a/evaluator_only/score_by_call.json)・[別条件の抽出診断](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json)|7枚目はP09b。50発話の反復と、別の60発話の単回診断は別集計。後者は[期待値の作成順と事後の内訳](../../../doc/research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md#v17)を参照。|
|8・9・37～39・49|[重み](../../../python-backend/plaza_backend/consensus_w/weights.py)・[順位重み](../../../python-backend/plaza_backend/consensus_w3/records3.py)・[選択規則](../../../python-backend/plaza_backend/consensus_w/select.py)・[2項目の計算例](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v7/runs/pw-v7-20261216a/diag39/diag39_rows_as_preregistered_2items.json)|9枚目はD1で優先関係を直接与えた計算例。発話からの抽出精度とは別。3項目を置いた派生条件も区別する。|
|10・11・20・39・48|[集約設定の事後分析](../../../doc/research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md#sensitivity)・[旧設定の測定](../../../python-backend/plaza_backend/consensus_w/scene_w.py)・[候補列挙](../../../python-backend/plaza_backend/consensus_w/candidates.py)|選択が異なる発話数と、同一方式で最上位群が保たれる表数は別の集計。|
|11～14・35・40～43|[固定条件](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/protocol/confirm/confirm_conditions_v19.json)・[選択前の改善機会](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/v4b_opportunity_detail.json)・[順位と選択の明細](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/v4d_agg_detail.json)・[結果と事後照合](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/results_v19_2026-12-21.md)・[人工履歴5の位置と識別子](layout_sources.md)|6履歴×3巡を各候補集合で比較。各巡はその巡の基準案を使用し、前巡の選択結果を引き継がない。補足の[開発時の別の14組](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v18/supplement/evaluator_only/rank_review_2026-12-21.json)と合算しない。|
|15～18・21～33・35・44～46|[実際に使った図、原発話、初回充足の内訳](r2_sources.md)・[第5案の再評価](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v10/runs/pw-v10-20261219a/r2b/rebuild/r2b_INT-C.json)・[第2案の候補拡張](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v11/results_v11_2026-12-20.md)|同じ二役の6対話。移動の要求、移動する場合の条件、提示案への反応を区別。再選択した未提示案への賛否は不明。|
|18・19・47・50|[本人役の資料](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v21/results_v21_2026-12-22.md#v21-persona)・[対象場面の検討](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v8/results_v8_2026-12-19.md)・[自然対話の計画](../../../doc/research/spatial_consensus/research_plan.md#after-v23)|新しい図を使った自然対話の成績は掲載していない。開発診断、実接続、予備、本比較を分ける。|
|20|[旧対話最終案と終了の判定](r2_sources.md)・[L字型広場](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_rows.json)・[人工履歴](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/v4/v4d_agg.json)・[配置候補の拡張](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v11/runs/pw-v11-20261219a/expand/expand_summary.json)|候補の存在、順位、第一候補、重点の改善を区別する。結果を人の主観的満足や合意の実証に広げない。|

## 旧対話の事後選定と観察単位

- 15・21～25枚目は [反復1のB](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1B/state.json) の初発、第1～3案、第10案。16・17・26～33枚目は [反復2のB](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/state.json) の初発、第1～6案、第10案。公開発話の帰属は [各対話表](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/results_v6_2026-12-15.md) §5.2と各対話の公開記録で照合した。引用、図、判定、未提示案との関係は[対話別の出典](r2_sources.md)を参照。
- 20・46枚目の5/6は各対話の第10案に対する二人の受容。第3班役と第4班役それぞれの必要条件が初めてそろう時点、初めて双方の賛成がそろう時点、実行時の合意終了は別に集計した。方式Bの二例は経過を対比するための事後選定。同じ判断者を複数回観察したもので、独立した住民標本ではない。
- 再生成には[公開発話・配置・判定の抜粋](dialogues.json)を使用。画像内に印字された測定値は丸め値。人物別に本人役の応答を照合した。評価モデルを呼び出して再判定していない。

## 掲載した公刊文献と図

### 3枚目と想定問答2　学習対象と意思決定への使い方

[Ghavami, Taleai & Arentze (2022), Land Use Policy, 120, 106256](https://doi.org/10.1016/j.landusepol.2022.106256) の[出版社版全文](https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf)を参照。以下の頁は論文内の頁。大学の表紙があるため、PDFでは1枚後になる。

| 確認した点 | 原論文 | 発表での扱い |
|---|---|---|
| 交渉前の入力 | [§4.3 p.5](https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf#page=6)、図3b、表2 | 土地利用の適地評価の基準に対する選好は各参加者が事前入力。アクセスなどの基準の重みを案の選択から学習したと説明しない。 |
| 第1回の会合 | [§3.2 p.3、式(2)～(4)](https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf#page=4)、§4.2 pp.4–5、§5 p.6 | 各案を選んだかどうかを観測し、本人の適地評価、他者の平均評価、最大値と最小値の差で表す公平性に関する係数の分布をベイズ更新。表では自分の利益、他者の利益、公平性とした。 |
| 第2回の会合 | [§5 p.7](https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf#page=8) | 修正時に他の参加者がその案を受け入れる確率を提示。全員合意の確率や実際の賛成率とは区別する。 |
| 交渉の進め方 | [§4.2 pp.4–5](https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf#page=5)、§4.3 p.5 | システムが初期案を生成し、参加者の指定に応じて案を修正する。全員が一致しなければ最多支持案を次の検討の基にする。案の生成・選択自体を本研究に固有の機能とはしない。 |

- 本研究は[第5稿第2章](../../../doc/thesis_submission/releases/source-draft05/chapters/02_related.tex)の個人内の重みと人物間集約の区別、[第4章](../../../doc/thesis_submission/releases/source-draft05/chapters/04_method.tex)の手法、[第8章](../../../doc/thesis_submission/releases/source-draft05/chapters/08_conclusion.tex)の結論を照合。以下は実装を読んだ対応で、比較結果の根拠は10～17枚目の各記録に分ける。
- [発話の扱い](../../../python-backend/plaza_backend/consensus_w5/records5.py)と[人物別の記録](../../../python-backend/plaza_backend/consensus_w3/records3.py)の person_model、[重み計算](../../../python-backend/plaza_backend/consensus_w/weights.py)の posterior を確認。Bは有効な二項目間の比較に基づき、個人内の重みを更新する。座席数や面積を評価する。単に案に賛成したことを比較の代わりにはしない。
- [配置候補の生成と評価](../../../python-backend/plaza_backend/consensus_w5/pipeline5.py)の run_support5、[選択規則](../../../python-backend/plaza_backend/consensus_w5/select5.py)と[人物別の効用・集約](../../../python-backend/plaza_backend/consensus_w3/select3.py)、[人工履歴での候補取得と選択](../../../python-backend/plaza_backend/consensus_w19/pipeline19.py)を参照。候補の生成と個人別の重みによる評価を分けた。空間項目の重みそのものから候補を生成するとは述べない。旧版の自然対話では比較による更新は記録されていない。
- 想定問答では [Zhouらのプレプリント](https://arxiv.org/abs/2402.17161) の住民役による議論と計画案の修正にも言及。発話から共有案への接続と、その影響が候補順位、選択、各人が求める物理量に届く条件の分析を貢献として述べる。

- 3枚目　[Yang et al. (2024), Holodeck, CVPR, 16227–16237](https://openaccess.thecvf.com/content/CVPR2024/papers/Yang_Holodeck_Language_Guided_Generation_of_3D_Embodied_AI_Environments_CVPR_2024_paper.pdf) の図2は自然言語による空間の生成と家具配置。[Konishi et al. (2026), Preference Estimation via Opponent Modeling in Multi-Agent Negotiation, Findings of ACL 2026, 28049–28058](https://aclanthology.org/2026.findings-acl.1398/) の[第3節](https://aclanthology.org/2026.findings-acl.1398.pdf#page=3)は数値提案と発話による交渉相手の選好推定。論点の重みと各論点での選択肢の好みを推定する。式（4）の例は一つの論点への選好を扱う。[Han et al. (2026), IEEE TVCG 32(5), 4451–4460](https://doi.org/10.1109/TVCG.2026.3679103) の4453～4457頁は仮想オフィスで異なる目標を持つ参加者への仲介役の助言と、参加者自身による家具配置。
- 8・37・49枚目　[Luce (2008), Luce’s choice axiom, Scholarpedia 3(12), 8077](https://scholarpedia.org/article/Luce%27s_choice_axiom) 式（4）の二者の場合を使い、比較発話の尤度を優先項目の重み÷二項目の重みの和とするのはこの実験の仮定。[Llamazares (2024), European Journal of Operational Research 317(3), 967–976](https://albergueweb1.uva.es/boni/Papers/2024EJOR.pdf#page=15) 第5節は順位和重みを紹介する。比較と矛盾しない全順位の配分を平均する処理は本研究の [rank_weights](../../../python-backend/plaza_backend/consensus_w3/records3.py) による。個別の数値、格子上の仮説、広場の評価規則や順位方式の実験結果は上記の交渉研究に帰属させない。
- 15・18枚目　[武蔵野市環境部緑のまち推進課『境南ふれあい広場公園 ふれあいWORKSHOP通信 No.3』2024年11月14日、1頁](https://www.city.musashino.lg.jp/_res/projects/default_project/_page_/001/046/026/WORKSHOP3.pdf)。第3・4班の希望と18枚目左の[保存原図](../../../doc/ideal_image/sakaiminami/group3.png)に対応。15～17枚目の再描画と18枚目中央・右の図は研究用。提示画像と開発図は[r2_sources.md](r2_sources.md)で個別に区別する。

## 8・9・38・39・49枚目の計算

- 二項目の重みの和は1。Bは0.1刻みの正の9通りを等確率で始める。比較1件の後、優先項目の重みの期待値は Σw²/Σw ＝ 2.85/4.5 ＝ 19/30。もう一項目は11/30。Eの2対1は順位から決める。49枚目の連続一様分布は理論上の対照。
- 9席案での発話者は、東側の木の近く9席とイベント面積530.5 m²を評価する。Bでの効用は (19/30)×(9/24)＋(11/30)×(530.5/665.5) ≈ 0.530。24はこの実験の尺度の上限。3席×設置上限8台から置いた値で、東側に実際に配置できる上限とは限らない。相手には総席数と南側芝生の評価を各0.5で与え、優先関係は置かなかった。
- 9席案と12席案をこの順に並べると、発話者の効用はAで0.586073・0.556771、Bで0.529787・0.508299。相手は両方式で0.683291・0.745791。総合値はAで0.786132・0.793275、Bで0.866143・0.865287。総合値は方式内で小さい方が優先。発話者単独では9席案の優位が縮まり、相手の効用差は変わらない。両案とも編集数は2、編集費用は0.0002。

## 10・48枚目と想定問答19

L字型の分子は各設定で方式の選択が分かれた発話数。36発話中21件は方式間で入力が等しい。残る15件だけが研究側の再計算対象で、21件について設定をまたぐ案の不変性は主張しない。東側の木の近くを優先した2件で差がないのは9席案と12席案の間である。比較の起点となる6席案の東の席は3席。相手の許容は不明。境南では各代替設定につき36表を各3方式で見た延べ108件を、その方式の現行設定と比べた。下位順位や方式間の一致を示す数ではない。

## 11・35・42枚目と想定問答10・14

- [各巡の集計](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/v4/v4d_agg.json)で比べた単位は各集合6履歴 × 3巡の18組。逆転は同点を除いて優劣が入れ替わる候補対が少なくとも1対ある組。基本・拡張の順にA対Bは全候補10・10組、幾何違反がなく未達数が最小の候補では7・8組。B対Eは同順に9・10組と4・5組。A対Bの第一候補の差は両集合で同じ履歴5の第1巡、B対Eは0組。
- [条件固定時と実行時の版差](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/protocol/v19_versions/diffs.txt)は改善機会の件数を照合する処理と実行命令の対応表の2か所。比較を計算する関数には差がなかった。[実行時の記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/v4/v4c_run.json)と照合した圧縮ファイルは36件。
- [再照合の保存記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/runs/pw-v20-20261222a/v1/v1_v19ver.json)にある再計算は研究側が実施した。今回は記録の確認のみ。履歴1の拡張集合、履歴5の基本・拡張集合で、3巡ずつ9表の展開後のハッシュと3方式の選択が一致した。実行管理用識別子と注釈の関係は[分析処理](../../../python-backend/analysis/spatial_step2_pw_v19_cf.py)と[結果書 §2](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/results_v20_2026-12-22.md#v20-ver)を参照。確認範囲は全12組中3組。探索的な位置付けを維持する。

## 12～14・41～43枚目の配置と改善

- [履歴5第1巡の採点表](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round1.json.xz)のP002_06434はA、P002_00230はB・Eの選択案。P002_05556は屋根・ベンチを加える未選択案。全て評価側の4条件中3条件を充足。最後の案は二人の重点を同時に改善する一方、西側に新植しない。二つの重点の増分と他項目の損失は[保存値の事後分析](../../../doc/research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md)も参照。木・芝生の案から屋根・ベンチの案への変更を1操作で行った実験ではない。
- 各候補集合・各方式の36人時点で重点評価可能15、改善可能13、相手の既充足維持と両立可能11、選択案で両立8。3件は当該巡の基準で未達の新植条件を選択案が満たし、残る5件は既に下限を満たした席数か芝生面積が増えた。各巡の選択結果は次巡に引き継がない。8件は全方式で共通。
- 重点不明も含め、18時点×評価用4条件で延べ72条件を事後照合。各巡の基準案で既に満たしていた延べ30条件のうち、選択案でも維持したのは29条件。履歴1第2巡でYのイベント面積が1,100 m²以上という条件を失った（基準1,134.75 m²、基本集合1,052 m²、拡張集合1,053.25 m²）。上の36人時点と単位が異なる。

## 15～18・21～33・44～47枚目と想定問答16・17

[旧版の画像と公開発話](r2_sources.md)、[対話ごとの要約](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/score_summary.json)、[各対話の評価](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/score_by_dialogue.json)を参照。総数12席以上という受容の必要条件と24席の模式図は研究者が別々に設定した。原資料に台数の指定はない。早期受容の原因や理想実現の程度をこの観察から推定しない。[初期の本人役の検討案と補助指標](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/results_v20_2026-12-22.md#v20-dialog)を当時の設定と区別する。班の希望を文章化した説明は研究者による記述であり、市民の原発話として引用しない。

## 19・47・50枚目と想定問答18

- [研究計画のv23後の判断案](../../../doc/research/spatial_consensus/research_plan.md#after-v23)と[実施単位の案 §9.2～9.4](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v22/results_v22_2026-12-22.md#v22-plan)を参照。最初の公開発話を共有し、公開環境、編集権限、提示・終了の規則をそろえる。10は1対話での提案試行数の上限。異なる案の提示後には発話履歴も分かれるため、支援方式全体の比較とする。予備は境南1班×3班の2対話。本比較は1班×3班と1班×5班で各方式2反復、計8対話。いずれも実対話の結果は本資料に含めない。予備を別に数えても同じ場面を再使用する点は開示する。
- [v23の無送信確認 §5.2](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-exec)は実装した支援経路を通したが、本人役・解釈・FHの応答は台本による。[動作確認の記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v23/runs/pw-v23-20261222a/v4/v4_exec.rerun1.json)は方式の優劣の根拠にしない。[実接続確認 §7](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-connect)は初回送信前に停止し、[修正後の確認 §8](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-envfix)も無送信だった。
- [終了後の再照合](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v23/results_v23_2026-12-22.md#v23-review)では旧模擬履歴の反応先と数量条件を点検した。発話時点と次の有効案への反応を区別する。重複を除いた18反応は受容件数を示さない。優先の撤回対象と実際に反映した編集の照合などは未解決。
- 50枚目は個別相談に限って使う。比較表現を求めず禁止もしない案、一人の比較根拠だけを替える同一履歴・同一候補での診断、比較文の追加による抽出への影響、本人役の発話傾向を変える案を区別した。後三者は本比較に組み込んでいない。

- [候補集合の仕様](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/results_v20_2026-12-22.md#v20-env)、[環境の保存記録](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/runs/pw-v20-20261222a/v4/v4_env.json)、[候補表6件](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v20/runs/pw-v20-20261222a/evaluator_only/v4/)を参照。中央の芝生とまとまった舗装面の両方が正の行、両方がそれぞれの基準を上回る行を分けた。各192件の内訳は想定問答18。初期案と芝生441 m²の人工基準案は、対話中の本人役への提示案ではない。
- 比較の基本集合と拡張集合はCS0とCS1。舗装形を49種類増やしたCS2は未採用で、11～14枚目・41～43枚目の統制比較には含まない。配置図の詳細は[保存座標と原記録](layout_sources.md)を参照。

## 照合値

[evidence.sha256](evidence.sha256) の起点はプロジェクトのルート。保存時点の原記録・実装と配置素材を対象とする。プロジェクトのルートで次のコマンドを実行すると照合できる。後から追記される研究計画・進捗文書の不一致は更新履歴を確認する。外部文献は上の原著リンクから参照する。

~~~sh
shasum -a 256 -c output/seminar_2026-12-22/src/evidence.sha256
~~~
