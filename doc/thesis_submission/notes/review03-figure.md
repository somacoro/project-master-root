# 第3稿　人工の二人の希望と配置の比較図

[図の原稿](../figures/c5.tex)のラベルは `fig:c5`。人工履歴C5（今回限りの比較と継続する比較）の第1巡・基本集合だけを描いた。第2稿の[数値の照合記録](review02-v19-evidence.md)および[訂正版の結果書§6.10](../../research/spatial_consensus/step2_v2/pref_weights/v19/results_v19_2026-12-21.md#v19-review)に対応する。比較は条件書の留保に従い探索的に扱う。候補生成・採点は再実行していない。

## 配置を復元した手順

[固定条件](../../research/spatial_consensus/step2_v2/pref_weights/v19/protocol/confirm/confirm_conditions_v19.json)の `bases.ops.P001` には中央芝生の中形とベンチ2台が指定されている。[基本集合の第1巡採点表](../../research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round1.json.xz)で `table.common` の編集なしの行の `physical_key` が固定条件のP001と一致する（`fff63551ac156e2d`）。基準を含め全パネルで共通の既存樹木29本、ベンチ2台、施設、敷地境界は `table.modes.A.chosen_state` とBの同じ欄で確認した。ベンチは K_T1 (5.31, 35.53)、K_T10 (20.53, 36.92)。座標は東を x、北を z とし、単位は m である。

| パネル | 第1巡の採点表の候補 | 基準からの変更 | 屋根下席／全席 | 芝生の利用可能面積 |
|---|---|---|---|---|
| 基準 | P002_00000（編集なし） | なし | 0／6 | 441 m² |
| 等重み | P002_06434 | PT_004 (7, 13) と PT_016 (9, 35) に新植 | 0／6 | 441 m² |
| BとE | P002_00230 | PT_001 (17, 3) に新植、中央芝生を大形に変更 | 0／6 | 727.5 m² |
| 未選択 | P002_05556 | FB_K_T5 (6.81, 22.43) にベンチ、RF_G034 (7.5, 22.5) に屋根 | 3／9 | 441 m² |

選択案は各方式の `chosen_cand_id`、`chosen_ops`、`chosen_state` を参照した。大形の芝生は x=8～35、z=7～34 の27 m四方。図のラベルには外形面積729 m²ではなく `features.lawn_area` の727.5 m²を記した。中形は x=11～32、z=10～31 の21 m四方。第1巡の候補IDはP002から始まるが、固定された次巡の基準P002とは区別する。

未選択案は第1巡の `table.common` で `physical_key=fb4f3a33d0925fc7` の行に対応する。ベンチ・屋根の追加先は同じ行の編集の組から、両置き場の座標と向きだけは[同じ基本集合の第2巡の記録](../../research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/tables/C5_temp_persist_CS0_round2.json.xz)で同じ置き場の組を使った `chosen_ops` から取得した。第2巡の基準配置、配置全体、順位、得点は流用していない。第1巡での同案の順位はAで2,413位、Bで2,355位、Eで699位。三方式のどれにも選ばれなかった第1巡の案を事後に特定した例である。

屋根の被覆範囲は[物体仕様](../../research/spatial_consensus/step2_v2/pref_weights/v13/runs/pw-v13-20261220a/registry/b_registry_permissions.rerun1.json)の `public_op_spec_example.types.roof.dims_m` に基づき5 m四方とした。記号は印刷用に拡大し、既存樹木は丸、新植はひし形、ベンチは長方形、屋根は枠で区別する。芝生、敷地境界、屋根の範囲は同じ縮尺である。この平面図は説明用に作成した。各案への本人役の反応は記録されていない。

## 参照したファイルのSHA-256

- 条件書　`b152eaed1d79eca045ae74b00b9ecfdcfcf41c0a650dd97c895f4386fa6b6dd3`（両表の `confirm_sha256` と一致）
- 第1巡の圧縮表　`82c31f1263035456f1618aaeded40226ac36d246613e60a715fb7643632b526d`
- 第2巡の圧縮表　`ee3d3493ca497f0caf9d558afa3a33cf592679e320a4330e4864d4d367e1fce2`
- 物体仕様　`44b85e1f197c856f0c5640f2241e117a8969487af0c895935e4dba65920cecba`
