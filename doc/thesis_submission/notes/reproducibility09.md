# 第9稿　原記録との対応

2026年12月24日。p.は本文の印刷ページ。V28、V29 は `doc/research/spatial_consensus/step2_v2/pref_weights/v28`、`…/v29` を指す。今回参照したファイルの照合値は [inputs-draft09.sha256](inputs-draft09.sha256)（リポジトリ直下が基準）。研究側のファイルは読み取りだけで、実験、採点のやり直し、研究APIの実行はない。

## 実験の呼び名

| 本文 | 記録での名前 | 使った規則 |
|---|---|---|
| 発話の解釈（6.1節） | 作例80件と補足60件 | 解釈と記録だけ |
| 重み付けの比較（6.2節） | L字型の広場、36発話 | 従来方式の A・B・E |
| 統制比較（6.3節） | 境南、人工履歴6本 | 従来方式の A・B・E |
| 対話実験1（6.4節） | G3・G4 の6対話 | 従来方式の A・B |
| 対話実験2（6.5節） | v28 本比較 `nd28-main-20261223a` の8対話 | 従来方式の B と FH |
| 選び直し（6.6節） | v29 第2段階（D0〜D3、元の解釈 RP と直した解釈 MC） | 従来の規則から改訂方式まで段階的に |
| 対話実験3（6.7節） | v29 第3段階 `nd29-d5-20261224a`、`nd29-d3-20261224a` | 改訂方式の B（D3） |

6.1〜6.4節の数値は 08-r1 から変えていない。根拠は [08-r1](reproducibility08-r1.md)、[08-pre](reproducibility08-pre.md)、[07-r4](reproducibility07-r4.md) と、それ以前の記録を引き継ぐ。付録A〜Dのうち、これらの節から移した内容も同じ。

## 今回加えた記述

| 箇所 | 内容 | 根拠 |
|---|---|---|
| 4.2〜4.4節、4.6節、表4.1、表4.3 | 改訂方式の満足度、重み、再要求の補正、選択の順 | V29 `protocol/prereg_v29.json`、`protocol/posthoc_additions_v29.json`（A1〜A11）、結果書§1、`python-backend/plaza_backend/consensus_w29/` の5ファイル |
| 5.4節、表5.3 | 三つの対話実験の条件の違い | V28 `protocol/prereg_v28.json`、V29 事前登録と結果書 |
| 5.5節 | 選び直しの4時点、直した31か所、計241,469候補の一致 | V29 結果書、`runs/pw-v29-20261224a/v3/` |
| 6.5節、表6.4、図6.4 | 8対話の受容、第1案を分けた条件、維持の条件、測り方のずれ | V28 [結果書](../../research/spatial_consensus/step2_v2/pref_weights/v28/results_v28_2026-12-23.md)、`runs/nd28-main-20261223a/{states,tables}` |
| 6.5節 | 南側の組の候補が毎回2〜9件あり、西側の面積の維持を満たさなかったこと | `tables/N1x3_r1/B/P003〜P010.json.xz`。保存した表を読んで数えたもので、結果書には載っていない |
| 6.6節、表6.5、表6.6、図6.5、付録E | 段階ごとの第一候補、各人の量と推定した効用、順位 | V29 [結果書](../../research/spatial_consensus/step2_v2/pref_weights/v29/results_v29_2026-12-24.md)、`runs/pw-v29-20261224a/v3/{replay,loss}_*.json`、`v3/tables_v29.md` |
| 6.7節、表6.7、図6.6 | 第1班と第5班の対話 | V29 [速報1](../../research/spatial_consensus/step2_v2/pref_weights/v29/flash_d5_v29_2026-12-24.md)、結果書、`runs/nd29-d5-20261224a/{states,tables29}` |
| 6.7節、表6.7、表6.8、図6.7 | 第1班と第3班の対話 | V29 [速報2](../../research/spatial_consensus/step2_v2/pref_weights/v29/flash_first_submission_v29_2026-12-24.md)、結果書、`runs/nd29-d3-20261224a/{states,tables29}`、`runs/pw-v29-20261224a/v6/gaps_N1x3_v29.json` |
| p.38 | 西側に2台置く案と第6案で、推定した効用が X は0.385と0.393、Y は0.717のまま | `tables29/N1x5_v29/B/P006.npz` の `U:X` は 0.38546 と 0.39287、`U:Y` は 0.71658 と 0.71654 |
| 4.7節、付録E | 評価に使われた希望の型 | 2対話の状態記録と4時点の入力。使われたのは増加、維持、一部の維持、今回だけの操作 |
| 7章 | 五つの段階への整理 | 6章の結果からの解釈。新しい計算はない |

対話の図は、保存した座標から描き直した。

## 組み直し方

`doc/kuisthesis` の配布クラスを参照する。報告書付きの版には `private/` の報告書PDFが要る（保存版ソースには入れていない）。

```bash
latexmk main.tex && latexmk reading.tex && latexmk body_only.tex && latexmk technical_only.tex
```

`technical_only.tex` は本文の番号を `build/body_only.aux` から読むので、`body_only.tex` を先に組む。

## 修正版1での追加（2026-12-24）

| 本文 | 内容 | 原記録 |
|---|---|---|
| 4.4節 | 再要求の補正を選択のたびに計算し直すこと、根拠の有効期間と失効条件 | `python-backend/plaza_backend/consensus_w29/rerequest29.py` の `judge`（`lapsed` の各理由）、`live29.py` |
| 6.7節 | 第1班と第5班の第6案で、東の木のそばの席の根拠（第1〜3案への反応の3件）が有効だったこと | V29 の対話の状態記録 `persons[X].rerequest`（`evidence`、`lapsed`） |
| 5.5節、6.6節、7.1節 | 条件の整理（D1）で項目の構成と重みの配分も変わること | V29 結果書 §1.1、§3「比較の単位と反例」。親項目数の例は反復1・第8案の元の解釈で X が6から10、Y が4から7 |

入力の照合値は `inputs-draft09-r1.sha256`（第9稿の119件に `live29.py` を加えた120件。119件の値は第9稿と同じ）。

## 修正版2での追加（2026-12-24）

V28 と V29 は前の表と同じフォルダ、PW は `doc/research/spatial_consensus/step2_v2/pref_weights/`。

| 本文 | 内容 | 原記録 |
|---|---|---|
| 5.4節、7.3節、表2.1、表D.1、付録D | 対話実験2のFHは、置き場の番号と形の名前で最大2編集を指定する。自由な座標と向きは使わない | V28 `runs/nd28-main-20261223a/final_bodies/bodies/*/FH_*`（35件すべての指示文）。検証は `consensus_w13/fhops13.py` が、Bの候補生成と同じ `permissions13.py` の関数で行う |
| 3.3節、2.5節 | 予備検討のFHは座標と向きを出力する | `step2_v2/stage_b/main_real/s2B-main-20261208a/groups/*/FH/support/calls.jsonl` の指示文 |
| 7.3節 | FHが芝生273㎡と舗装351㎡を並べ、Yが第4案から受け入れたこと。理由は記録から分からないこと | V28 結果書 §7.3、§8.3 |
| 6.3節、7.1節 | 厳密な最大値での選択差。L字型は8/36から0/36、人工履歴は両集合とも1/18のまま | PW `review_sensitivity_2026-12-22.md`、付録の表C.5 |
| 4.2節、表4.1 | 比べる相手のない重視は記録だけで、重みを変えない。肯定は希望も十分な量も作らず、再要求の根拠だけを失効させる | V29 の抽出の指示文（`emphasis`、`situational_priority`）、`consensus_w29/{records29,criteria29,rerequest29}.py` |
| 5.5節、表6.5 | 直した解釈は研究側の修正で、独立した正解付けではない。従来の規則の列は対話時の選択 | V29 結果書 §1〜§3 |
| 6.5節 | 南側の通路だけを舗装する候補が、二つの組のBで毎回あったこと | [08-r1の対応表](reproducibility08-r1.md)（4対話×10案） |
| 表6.8、6.7節 | 木のそばの席の満足度 0.217 から 0.304（15席、21席、上限69席） | V29 `runs/nd29-d3-20261224a/states`。希望の登録は、X が第1・2案への反応、Y が初発。第5案への発話は肯定だけ |
| 付録E | 「東」だけに登録されたのは第3・4案への反応 | V29 `runs/nd29-d5-20261224a/states` |

入力の照合値は `inputs-draft09-r2.sha256`。修正版1の120件に、上の表で新しく参照したファイルを加えた。

## 修正版3での追加（2026-12-24）

V28 と V29 は前の表と同じフォルダ、PW は `doc/research/spatial_consensus/step2_v2/pref_weights/`、CW は `python-backend/plaza_backend/`。

| 本文 | 内容 | 原記録 |
|---|---|---|
| 4.7節、付録D | 対話実験2のBの未達数。除いたのは自動で補った下限だけで、今回限りの操作の目標は数える。40回中11回に延べ15件、6件は選択案でも未達 | `CW/consensus_w28/select28.py`、V28 `runs/nd28-main-20261223a/{states,tables}`、結果書 §2.2 |
| 4.7節 | 人工履歴で数えた条件は、36表とも補った下限だけ | PW `v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables` |
| 4.7節、付録E | 目標量の式は選び直しの1時点（反復1・第2案）だけ。名指しの操作は0件。今回限りの操作は対話実験3で4件と2件 | V29 `runs/pw-v29-20261224a/v3/replay_*.json`、`runs/nd29-{d5,d3}-20261224a/{states,tables29}` |
| 4.3節、付録B | 満足度の式の条件、Nが無い項目の保留、範囲を限った項目のN | `CW/consensus_w29/{satisfaction29,criteria29,select29,weights29}.py` |
| 4.3節、付録B、表6.8 | 木の近くの席の上限69と30、同じ席の重複（第3案の6/69と6/30、第6案のXの0.3から0.5） | `CW/consensus_w/{scene_w,scenes_pw}.py`、`CW/consensus_w12/objects12.py`、`CW/consensus_w13/measures13.py`、V29 `runs/nd29-d3-20261224a/states` |
| 6.7節、表7.1 | 中央の広い舗装と、舗装した面だけの通り抜けの両立が5回とも0件。中央の通り抜けは広い舗装の候補すべてで可能 | V29 `runs/nd29-d5-20261224a/tables29/N1x5_v29/B/`（第2〜6案）、Yの発話は同 `states` |
| 5.3節、付録C | 基準配置の合計9席、舗装の形6種類、逆転の判定と同点の扱い | `python-backend/analysis/spatial_step2_pw_v19_{cs,cf}.py`、PW `v19/results_v19*.md` |
| 4.6節 | 計算例。丸める前は平均0.393461、最大値の近似0.472482、合計0.866143 | 付録の表C.2の案y・方式B |
| 2.3節 | Sobrieら、Jovineら | [文献と根拠](literature.md)、`doc/thesis_draft/sc_ch2_related_work.md` 2.4.3〜2.4.4節 |

入力の照合値は `inputs-draft09-r3.sha256`。修正版2の一覧に、上の表で新しく参照したファイルを加えた。

## 修正版4での追加（2026-12-25）

V28、V29、PW、CW は前の表と同じ。

| 本文 | 内容 | 原記録 |
|---|---|---|
| 5.4節、表5.3、7.3節、付録D | 第1・3・4班は市の第3回ワークショップ資料の班別案、第5班はAIで作成した合成案。班別案に基づく役でも、利用目的の説明文は研究用に文章化したもの | `doc/ideal_image/sakaiminami/README.md`、PW `v21/protocol/persona_and_evaluator_only/persona_spec_{g1,g5}.json` の `origin` |
| 6.7節 | 通路の舗装を残して芝生の形を替える候補は、第4〜6案を選ぶときに775、1,755、2,707件。最大273㎡で、西寄りの形だけ | V29 `runs/pw-v29-20261224a/v6/gaps_N1x5_v29.json` |
| 4.1節、4.4節、図4.1 | 再要求は、読み取った希望を、以前の希望、示した案での量、そのときの候補と規則で照合する | `CW/consensus_w29/rerequest29.py`、`weights29.py` |
| 4.1節、4.6節、図4.1 | 選択の比較順。必須の条件を満たす候補がないときは試算だけで、案としては示さない | `CW/consensus_w29/select29.py`、`support29.py` |
| 4.2節、4.4節 | 計算例の発話（P09b） | PW `v6/supp_v5/evaluator_only/supp_representative.json` |
| 表6.4 | 芝生は利用可能な最大連結部分、舗装は形の合計 | V28 `runs/nd28-main-20261223a/states` の8対話 |
| 6.7節 | 第6案で加えた2台は、東半分にも南半分にも入る（座標は (21.26, 4.77) と (34.37, 4.05)） | V29 `runs/nd29-d5-20261224a/states` |
| 7.2節 | FHの反復2・第8案への反応。Xは舗装が南の入口まで届かないこと、Yは南北の通り抜けの分かりにくさを述べた | V28 `runs/nd28-main-20261223a/states/N1x5_r2_FH_state.json` の `round8-X`、`round8-Y` |
| 7.2節 | 「西側のテーブル」と、第10案への「南側にはまだテーブルがない」 | V28 `runs/nd28-main-20261223a/states/N1x3_r2_B_state.json` |

入力の照合値は `inputs-draft09-r4.sha256`。修正版3の一覧に、上の表で新しく参照したファイルを加えた。

## 修正版5での追加（2026-12-25）

論文での呼び方だけを変えた。研究コードと保存結果の識別子は元のままなので、次のように読み替える。

| 09-r5の表記 | 09-r4までの表記 | コードと保存結果 |
|---|---|---|
| EW（等重み方式） | A | `A` |
| Bayes（ベイズ更新方式） | B | `B` |
| RS（順位和重み方式） | E | `E` |
| 基本方式 | 従来方式 | V28以前の選択規則、V29 の `D0` |
| 提案方式 | 改訂方式 | V29 の `D3`、`consensus_w29` |
| 編集ペナルティ $M$ | 編集費用 | 集約値に加える `0.0001×編集数` |
| 第n巡の案 | 第n案 | `round`、`P00n`（FHの無効な試行も1つと数える） |

V28、V29、PW、CW は前の表と同じ。

| 本文 | 内容 | 原記録 |
|---|---|---|
| 4.7節 | 対話実験1の未達数は、直前の案への反応から得た操作の目標だけ。60回の選択で26件、うち未達3件 | `CW/consensus_w3/select3.py`、`consensus_w5/select5.py`、`consensus_w6/pipeline6.py`、PW `v6/r2/runs/pw-r2-20261215b/dialogues/r{1,2,3}{A,B}/support/rounds` |
| 5.4節、表5.3 | 四つの案の利用目的と望む配置、役との対応 | `doc/ideal_image/sakaiminami/{README.md,group1.json,group3.json,group4.json,group5.json}` |
| 5.4節、表6.4 | FHの無効な試行。第1班と第3班の反復1で2回、反復2で3回、第1班と第5班の反復1で2回、反復2は0回 | V28 `runs/nd28-main-20261223a/states` の FH の4対話 |
| 6.6節、表6.6 | Yの第7巡の案への発話は増席の肯定。北側6席と西側15席は記録した基準量 | V28 `runs/nd28-main-20261223a/states/N1x5_r1_B_state.json` の `round7-Y` |
| 6.6節 | Xの木の近くの席（$H=69$）0.696から0.652、既存の木に限る席（$H=30$）0.85から0.75 | V29 `runs/pw-v29-20261224a/v3/replay_r1_P008.json` |
| 表紙、扉 | 提出年月日の記載 | `doc/kuisthesis/guide.tex` |

入力の照合値は `inputs-draft09-r5.sha256`。修正版4の一覧に、上の表で新しく参照したファイルを加えた。

## 修正版6での追加（2026-12-25）

研究の数値は加えていない。説明を直した箇所の根拠だけを示す。V28、V29、PW、CW は前の表と同じ。

| 本文 | 内容 | 原記録 |
|---|---|---|
| 4.7節、表4.3 | L字型広場で未達数に数えたのは操作の目標だけ。36発話中7発話で、優先関係を含む14発話にはない | PW `v6/supp_v5/evaluator_only/supp_rows.json`、`CW/consensus_w5/select5.py` |
| 4.7節 | 人工履歴で数えたのは、支援側が補った下限だけ | PW `v19` の統制比較の採点表（36表） |
| 4.7節 | 対話実験2で数えた条件。補った下限を除く | `CW/consensus_w28/{select28,origin28}.py` |
| 6.5節、7.3節 | 第1班と第5班の組の反復1。舗装を増やす242候補は第2〜10巡のすべてでXの芝生の維持を満たさない。集約値が選択案より小さい候補があるのは第7〜10巡 | V28 `runs/nd28-main-20261223a/tables/N1x5_r1/B/P001〜P010.json.xz` |
| 6.5節 | 反復2。芝生を設ける334候補はYの舗装の維持を満たさない。集約値が小さいのは第5〜10巡 | V28 同 `tables/N1x5_r2/B/` |
| 5.4節、表5.4 | 提案試行の上限は10、10、6 | V28、V29 の `protocol/` の依頼書 |
| 6.2節、第8章 | 3席と39㎡は等重みの案との差 | PW `v6/supp_v5/evaluator_only/supp_rows.json` |

[検討書](plan-final-appendix.md)で確かめた保存場所は、同書の4節にある。V31は記録の形式と件数だけを見て、結果は原稿に使っていない。

入力の照合値は `inputs-draft09-r6.sha256`。修正版5の一覧に、上の表と検討書で新しく参照したファイルを加えた。

## 修正版7での追加（2026-12-25）

研究の数値は加えていない。V28、CW は前の表と同じ。

| 本文 | 内容 | 原記録 |
|---|---|---|
| 4.7節 | 対話実験2の操作の目標は、直後の選択だけに使った。基本方式の4対話40回の選択で延べ15件（付録Dの件数と同じ）あり、どれも直前の反応に由来する。条件付きの希望の記録7件は、達否の判定がなく、未達数に入らない | V28 `runs/nd28-main-20261223a/tables/{N1x3,N1x5}_{r1,r2}/B/P001〜P010.json.xz` の `table28.conditions` |
| 4.7節 | 未達の操作の目標を次の巡へ引き継がない | V28 同 `states/N1x5_r1_B_state.json` の `support_trace.P008.unmet_expired` |

入力の照合値は `inputs-draft09-r7.sha256`。
