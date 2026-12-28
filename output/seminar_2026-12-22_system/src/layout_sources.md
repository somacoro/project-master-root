# 配置図用データの根拠

[座標と測定値](../assets/layouts.json)は保存済みの実配置および操作記録から転記した。スライドの再生成にはこのJSONだけで足りる。候補生成、再採点、研究コード実行は行っていない。

## 座標の読み方

- 東向きが x、北向きが z。すべて m 単位。各案の boundary は敷地境界、facility は売店またはトイレの頂点列。trees は既存木、addedTrees は新植の中心。lawn と roof は矩形の [西端, 南端, 東端, 北端]。屋根なしは null。
- benches は番号順の [中心 x, 中心 z, 東西幅, 南北幅]。実寸 2 m × 0.8 m で、軸に平行な場合は向きを幅に反映した。斜辺の1台のみ横長の矩形を同じ添字の rotations の角度だけ画面上で時計回りに回転（298.99°、反時計回り61.01°と等価）。ベンチ、木の記号は可読性のため拡大してよい。図中の面積は印刷上の外形から逆算せず保存値を使う。
- 同一比較では地図原点、縮尺、方位を固定する。画面上の座標は [左端 + x × 縮尺, 下端 − z × 縮尺]。座席はこの実験では全案ともベンチ1台につき3席。lawnArea は利用可能な芝生、eventArea は敷地全体で使えるイベント面積（m²）。中央だけの測定値を敷地全体の値と混同しない。
- shown はその配置を当該本人役対話中に実際に提示したかを示す。座標からの再描画自体は説明用。研究時に本人役へ渡した公開図のコピーは、反復1のBの[第2案](../assets/r1-p2.png)・[第3案](../assets/r1-p3.png)・[第10案](../assets/r1-p10.png)と、反復2のBの[第10案](../assets/r2-p10.png)・[第2案](../assets/r2-p2.png)・[第3案](../assets/r2-p3.png)・[第5案](../assets/r2-p5.png)・[第6案](../assets/r2-p6.png)。

## 保存記録の対応

基点は [選好更新実験](../../../doc/research/spatial_consensus/step2_v2/pref_weights/)。原記録へのリンクは末尾、SHA-256は[evidence.sha256](evidence.sha256)に記録した。

### L字型の人工広場

L0は第1案、L9とL12はL0から選び直した別案。L9からL12への連続操作ではない。

| 案 | 次案の候補ID | 変更 | 全席 | 東の木の近く | 芝生 m² | イベント m² |
|---|---|---|---:|---:|---:|---:|
| L0 | P002_00000 | 変更なし | 6 | 3 | 295.25 | 511.25 |
| L9 | P002_00128 | 中央寄りに1台追加、北の1台を南東へ移動 | 9 | 9 | 294.5 | 530.5 |
| L12 | P002_00108 | 北の1台を残し、中央寄りと南東に各1台追加 | 12 | 9 | 294.5 | 491.5 |

北の1台は (14, 20)、中央寄りは (16.25, 17)、南東は (30, 0.9)。東西を分ける線は x=16。東側の木に近い席は東半分で木から3.5 m以内の利用可能なベンチに対応する。L9とL12の差は3席、イベント面積39 m²。比較対象の対話者にこの変化を許容するかは尋ねていない。

両案で (16.25, 17) に追加。L9の南東は北の既存ベンチの移動先、L12の南東は新たな追加先。2枚目の2人の希望は導入用に作った。実験では東の木の近くとイベント面積を同じ人物が評価し、もう一人が総席数と南の芝生を評価する。イベント面積は障害物等を除き、一辺6 mの正方形が収まる部分を残した最大連結領域。39 m²はその面積差。測定格子の間隔0.5 m、置き場を作る際の内部格子の間隔6 m、事前に選んだ置き場12点、1案の編集数上限2と、座席数の尺度上限24席は別の設定。詳細は[場面定義](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/env_lsite_TBG.json)と[測定方法](../../../python-backend/plaza_backend/consensus_w/scene_w.py)。

### 人工履歴5の第1巡

[第1巡の採点表](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round1.json.xz)に対応。C0は全方式共通の基準配置P001、CAは木2本追加、CBは木1本追加と芝生拡大、CRは未選択の屋根・ベンチ追加。基本集合での第1巡の候補IDは順に P002_00000、P002_06434、P002_00230、P002_05556。基準配置の既設木29本とベンチ2台は固定条件書と照合した。CAは (7, 13)、(9, 35) に新植。CBは (17, 3) に新植した。芝生の外形は21 m四方から27 m四方になり、利用可能面積は441から727.5 m²へ増える。

CRの追加先は第1巡の採点表の編集キーを用いた。置き場の座標だけは同じ基本集合の第2巡に同一の置き場を使った記録を参照。第1巡の2台に、ベンチ1台 (6.81, 22.43) と屋根 (7.5, 22.5) を加えた。屋根の範囲は5 m四方。候補の順位、測定値、方式別の scores は第1巡の保存値のみ。座席は0席から屋根下3席、総数6席から9席に増えるが、西の新植が未達。三案とも評価用の4条件中3条件を満たしており、全て本人役に未提示。

### 反復1のBの第2・3案と最終案

S2・S3は[反復1のBの保存状態](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1B/state.json)にある第2・3案。15枚目でベンチ1～3の位置と向きを維持したまま4番 (4.34, 17.57) と5番 (18, 0.9) を追加した。芝生は727.5 m²のまま。20枚目だけに示した最終案は同じ対話の第10案。イベント面積は順に1,162.25、1,140.75、1,129 m²。反復2のR2・R3と席数が同じでも配置が違う。

### 境南を参考にした本人役対話、反復2のB

R2・R3・R5・R6は実際の第2・3・5・6案。各案の状態、提示時の測定値、評価側の配置識別値と画像照合値を確認。第2案から第3案には (25.87, 6.23)、(36.866, 9.75) に増設し、9席から15席になる。第5案の27席から第6案では (18, 0.9) に1台追加して30席になる。16枚目では第5案と第6案を示し、21枚目で第10案の保存図も示した。第6案と第10案は配置が一致するが、提示画像はそれぞれ当時のもの。第2・3案は資料照合用で、第2案は33枚目の起点でもある。いずれでも南西の3番ベンチ (2, 0.9) は動かなかった。敷地全体のイベント面積は順に1,181、1,163.25、1,146、1,132 m²。

次の3案は事後に別の規則で選んだ未提示の案。いずれも指定したベンチを移す。時系列の続きではない。

| 案 | 基準 | 操作 | 結果 |
|---|---|---|---|
| R5alt | 第5案 | K_T2 (7.25, 31.41) へ移動 | 27席。全域イベント面積1,135.75 m²。南側の最大群9席を維持 |
| R2alt | 第2案 | K_T2へ移動し、(21.26, 4.77) と (24.17, 3.56) に増設 | 15席、南の最大群6席 |
| R2plus | 第2案 | 置き場を拡張し (7.25, 11.5) へ移動、(7.34, 4.47) に増設 | 12席、南の最大群6席 |

R5altの採用操作はP006_00090。R2altはP003_T00751、R2plusはP003_06824で、いずれも南側の集まりやすさを扱った条件。R2plusの増設先は第2案の2番ベンチ (4.34, 4.47) の東3 m。両案の保存条件で確認した中央区画のイベント面積は726.25 m²。敷地全体の欄は空とした。芝生を一周する条件は未達で、受容の有無は判断できない。

## 原記録へのリンク

- [L字型基準案の状態](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/run_LS_TBG.json)　v3/runs/pw-v3-20261214a/support/candgen/run_LS_TBG.json
- [L字型340候補の操作と測定値](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v4/runs/pw-v4-20261214a/support/priority/candidates_LS_normal.json)　v4/runs/pw-v4-20261214a/support/priority/candidates_LS_normal.json
- [実際の抽出に基づく選択例 P09b](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_representative.json)　v6/supp_v5/evaluator_only/supp_representative.json
- [固定条件と基準配置](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/protocol/confirm/confirm_conditions_v19.json)　v19/protocol/confirm/confirm_conditions_v19.json
- [履歴5・基本集合・第1巡の採点表](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round1.json.xz)　v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round1.json.xz
- [未選択案の置き場座標の照合](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round2.json.xz)　v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round2.json.xz
- [屋根の寸法](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v13/runs/pw-v13-20261220a/registry/b_registry_permissions.rerun1.json)　v13/runs/pw-v13-20261220a/registry/b_registry_permissions.rerun1.json
- [提示時の配置状態と操作](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/state.json)　v6/r2/runs/pw-r2-20261215b/dialogues/r2B/state.json
- [提示時の採点と画像ハッシュ](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/score_by_dialogue.json)　v6/r2/runs/pw-r2-20261215b/evaluator_only/score_by_dialogue.json
- [既定の置き場](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/env_sakai_v3.json)　v3/runs/pw-v3-20261214a/support/candgen/env_sakai_v3.json
- [第5案からの事後の移動](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v10/runs/pw-v10-20261219a/r2b/rebuild/r2b_INT-C.json)　v10/runs/pw-v10-20261219a/r2b/rebuild/r2b_INT-C.json
- [第2案からの移動と2台追加](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v11/runs/pw-v11-20261219a/expand/expand_A_X0_gather.json)　v11/runs/pw-v11-20261219a/expand/expand_A_X0_gather.json
- [第2案からの置き場拡張](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v11/runs/pw-v11-20261219a/expand/expand_B_X0_gather.json)　v11/runs/pw-v11-20261219a/expand/expand_B_X0_gather.json
- [第2案の拡張と座標に関する結果書](../../../doc/research/spatial_consensus/step2_v2/pref_weights/v11/results_v11_2026-12-20.md)　v11/results_v11_2026-12-20.md

寸法・向きは [物体の仕様](../../../python-backend/plaza_backend/consensus_w/scene_w.py) と [矩形の座標変換](../../../python-backend/plaza_backend/spatial/geom.py)、置き場の定義は [拡張の実装](../../../python-backend/plaza_backend/consensus_w11/env11.py) を読んで照合した。
