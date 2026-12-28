# 第7稿修正版4　原記録との対応と照合結果

2026年12月23日。p.は本文の印刷ページ、梗概はローマ数字。作業原稿の notes/ から参照する。[今回の照合値52件](inputs-draft07-r4.sha256) はリポジトリ直下を基準とする。変更のない条件は [07-r3](reproducibility07-r3.md)、[07-r2](reproducibility07-r2.md)、[07-r1](reproducibility07-r1.md) を引き継ぐ。研究側のコードは読取りのみ。保存した判定の対応と配置を調べた。解釈の再採点、距離・効用の再計算、候補探索、実験、研究API実行は行っていない。

## 図6.3・図6.4　本文pp.40、42

- [反復1A](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1A/state.json) と [反復2B](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/state.json) の presented[] で proposal_id、提示の有無と features の bench_count、seats を確認。proposals[] 内の state の物体と領域を figures/acceptance.tex、move.tex、plaza_base.tex に対応付けた。芝生は (8, 7) から (35, 34)。図は公開配置の説明用の描き直し。
- 図6.3の P002 は3台・9席、P003 は5台・15席、P010 は10台・30席。丸で示す第3案の追加分は (4.34, 17.57) と (18, 0.9)。第3案への賛成と第10案までの継続を区別する。
- 図6.4の P005 は9台・27席、P006 は10台・30席。指定のベンチ3は (2, 0.9) のまま、(18, 0.9) に1台追加。右図は第5案を出発点とする別の編集。[再評価記録](../../research/spatial_consensus/step2_v2/pref_weights/v10/runs/pw-v10-20261219a/r2b/rebuild/r2b_INT-C.json) の rounds.round5 で chosen は P006_00090、操作は bench#3→K_T2、9台・27席。[配置の記録](../../research/spatial_consensus/step2_v2/pref_weights/v10/runs/pw-v10-20261219a/move/figure_material.json) の points.T2 の base、presented、target_only_K_T2.state と照合。右図では指定された1台だけを (7.25, 31.41) に移した。本人役には未提示であり、受容の証拠はない。
- 両図の `\ifcase\k` の後ろの空白だけでは展開後の数値の終端が定まらず、先頭の台数を分岐番号に読み込んでいた。`\relax` を入れて区切った。台数・席数の文字列と分岐以外は同一。描画による検査は [精査記録](review07-r4.md) に記載。

## 補足検証　5.1節・6.1節、pp.23–24、31

[結果書の8.2–8.3節と終了後の照合](../../research/spatial_consensus/step2_v2/pref_weights/v17/results_v17_2026-12-21.md)、[発話別の保存判定](../../research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json)。per の60件で L2d.requires_events により区分し、同じ発話の L1.ok と L2.ok を照合した。後者は L2d.final_ok と一致。検証用46・開発例14は発話の由来、以下の42・18は変換後に確かめる内容による区分。

- 所定の記録が必要な42発話のうち、解釈一致37件は全て記録を生成。不一致でも D15-19、38、44 の3件は生成し、D15-20、40 は生成の条件を満たさなかった。D15-44 は屋根を置く操作を余分に抽出したが、屋根下の席への希望が残った例。必要な記録を得た40件のうち、模擬変換を参照したとの明記がある発話が6件、その他が34件という区分とも分ける。
- 禁止した記録が生じないかだけを調べた18発話は、解釈一致13件、不一致5件（D15-08、14、29、58、59）。いずれも禁止事項の検査には合格。この判定を所定の記録の生成と合算しない。期待の事前固定、作問と確認に用いたAI、独立した人手注釈がないことは維持した。

## 初期FH　3.3節、p.10

[初期比較の結果書§3](../../research/spatial_consensus/step2_v2/stage_b/results_2026-12-08.md) の b4_partial_initial、反復1のFH。[評価側](../../research/spatial_consensus/step2_v2/stage_b/main_real/s2B-main-20261208a/groups/b4_partial_initial__r1/FH/evaluator_only/e_scores.json) の rows（initial、P001）、per_person の ideal_diff.pairs、pos_diff_mean_m と ideal_pos_sum_m を使用。対応の実装は python-backend/plaza_backend/consensus_b/stageb_score.py の ideal_diff_roles。固定の木は平均に含まない。

- 理想図と各配置の間でAはベンチ1・2、Bは2・3を先に対応させ、残る各1台を対応させた。各人の3台の中心間距離の平均は、Aが0から3.3534 m、Bが3.3534から0 m。二人の和は両時点とも3.3534 m。非零の位置差はベンチ3。向きの差は別欄で、位置差に含めない。初期からの移動量でもない。
- 初期配置ではAの位置差が0でもベンチ1の向きが私的条件を満たさなかった。P001では all_private_conditions_satisfied が真。[支援側の記録](../../research/spatial_consensus/step2_v2/stage_b/main_real/s2B-main-20261208a/groups/b4_partial_initial__r1/FH/support/support_record.json) の store.reactions で A-r1-1 と B-r1-1 はともに P001 に accept。本人役A・Bを後章の重み付け方式A・Bと混同しない。

## 置き場と尺度　pp.17、19、26–29、39

次の短縮パスは [pref_weights](../../research/spatial_consensus/step2_v2/pref_weights/) を起点とする。

- v3/runs/pw-v3-20261214a/support/candgen/ の env_lsite_TBG.json、env_sakai_base.json、env_sakai_v3.json の summary.n_slots は順に12、23、35。fixed_norm_used の上限は芝生・イベント面積・座席数・木の近くの席の順に、L字型で297、665.5、24、24、境南で729、1,621.75、30、69。本人役対話は sakai_v3 の置き場と sakai_base の尺度を使用（python-backend/analysis/spatial_step2_pw_v6_r2.py、v6/r2/protocol/design.json の settings_public.norm）。69席は尺度設定時の木に近い23か所に由来する。設置上限は10台・30席。旧6対話の全60巡の効用項目については07-r3が根拠。
- [種類別の定義](../../research/spatial_consensus/step2_v2/pref_weights/v13/results_v13_2026-12-20.md) と [確認条件書](../../research/spatial_consensus/step2_v2/pref_weights/v19/protocol/confirm/confirm_conditions_v19.json) の public_env.n_slots、candidate_sets.CS0・CS1.n_slots を照合。基本集合のベンチ用は35か所と対面用11か所。他に木25、テーブル11、屋根27、ステージ14で計123。v13の保存ファイル b_registry_permissions.rerun1.json でベンチ用46、i_generation_compute.rerun3.json の cs0_cs1.cs1_added.slots.n_added で拡張31。拡張集合は全種類で154。対面用の生成は consensus_w12/objects12.py の table_slots と consensus_w13/registry13.py に対応。
- [第2案の制約](../../research/spatial_consensus/step2_v2/pref_weights/v10/results_v10_2026-12-19.md) と [拡張の検討](../../research/spatial_consensus/step2_v2/pref_weights/v11/results_v11_2026-12-20.md)、v11 の expand_B_S-net_gather.json の candidate_set.slots.n_added を確認。本人役対話の第2案からの再評価では芝生の縁14、隣4の計18か所を追加。人工履歴の31か所や第5案からの図6.4とは別。

## 感度の事後分析と和英梗概　p.38、ii・iv

[発話別の保存値](../../research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_rows.json) の P16a、rep=1、c030 の focus.status は unknown。paths.llm の各方式で PA の3項目に等重みを与え、Aは0.3333333333333333、B・Eは0.3333333333を保存。[事後分析](../../research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md) の候補別の再計算対象15件は、優先関係あり14件にこの1件を加えたもの。新たに優先を認めたわけではない。

梗概の二案の比較は表6.2と07-r3の照合記録に基づく。P09b・P20aでPBが重視した東の木の近くの席は、直前案3席から両案とも9席。等重みの案との差は0席、PAの総座席数は3席増、PBのイベント面積は39 m²減。席を増やせた本人が異なるという解釈は等重みとの比較に限る。
