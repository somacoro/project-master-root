# 第2稿の照合記録　個人別の選好を用いた配置案の生成と選択

第4章および図4.1用の編集記録。初稿の [method.md](method.md) と [sources.md](sources.md) は保存した。資料は [pref_weights](../../research/spatial_consensus/step2_v2/pref_weights/) 以下、実装は [plaza_backend](../../../python-backend/plaza_backend/) 以下の相対パスで示す。保存記録の読解、ソースの静的確認、式への代入による照合に限定した。研究コードを実行せず、追加の発話抽出や候補の生成・採点も行っていない。v19の結果や修正案は第4章に含めていない。

## 実験ごとの規則

- L字型の人工広場での固定発話はv5、境南の近似環境での本人役との対話はv6 R2。共通の発話抽出器と後段の記録・判定の版差を分離した。図4.1の循環は続行時だけである。全案を本人役に提示したという意味は持たない。
- `consensus_w5/iprime3.py` の `build_user_payload`、`validate`、`to_events`。根拠範囲、値と単位、出力形式を検査する。増減の意味が正しいことまで機械的に保証するとの説明を削除した。数量を伴う希望、十分性、今回の操作目標の区別は `consensus_w3/records3.py` と `consensus_w5/select5.py` も参照。本文の「12席以上」は数量つきの継続希望と解釈された場合の説明で、操作目標に分類されたときの規則は別である。
- `consensus_w6/convert6.py`、`records6.py`、`reactions6.py`、`pipeline6.py`。v5の条件つき複数範囲、同巡の一時的比較の重複、旧案への保留と最新案への受容の混同をR2では変更。R2にも残る逆向きの比較の併存は「比較がない」と同義ではない。これらは規則上の差であり、抽出実験の成績が修正されたという意味ではない。
- `consensus_w/weights.py` の `posterior`、`consensus_w3/records3.py` の `person_model` と `rank_weights`。評価可能な両項目間の有効な比較のみで一様分布から更新する。Bは二項目が比較された際の向きに確率を置く。比較の発生頻度や本人の受容確率を推定するモデルではない。Eは整合する全順序の線形重みの平均で、整合する全順序がない場合は等重みに戻る。
- 参考文献は先輩過去分の「修論_最終稿_小西悠太_20260126.pdf」表5の論点間比較と式(9)の線形配分を再読。[小西らのACL論文](https://aclanthology.org/2026.findings-acl.1398.pdf#page=2) は数値提案と発話の尤度の併用に関する背景であり、本研究では本人が発話した項目間の比較のみを使う。[Luceの解説](https://scholarpedia.org/article/Luce%27s_choice_axiom) は今回の直接再取得ができず、検索索引の式(4)と初稿の [文献記録](literature.md) を照合した。二者択一における比の形が根拠である。小西修論の利用・書誌表記は著者と指導教員の確認事項。

## 物理量と計算例

1. `v5/iprime3/runs/pw-i3-20261215a/support/calls.jsonl` の c090、同実行の `evaluator_only/score_by_call.json` の P09b#1 と `v6/supp_v5/evaluator_only/supp_representative.json` の同キーを参照。人工発話を実際に抽出した記録である。P001の2台6席、東の木の近く3席から、Aは案y（P002_00128）、BとEは案x（P002_00108）を選択。二案とも東の木の近く9席。全席は順に9席、12席。イベント面積は順に530.5、491.5平方メートル。これらは境南の班別資料や本人役への提示案に由来しない。
2. `v3/runs/pw-v3-20261214a/support/candgen/` の `env_lsite_TBG.json`、`env_sakai_base.json`、`env_sakai_v3.json` の `spec` と `fixed_norm_used`、`v6/r2/protocol/design.json` の `norm`、`python-backend/analysis/spatial_step2_pw_v6_r2.py` 104–105行を照合。新表「満足度の計算に用いた尺度の上限」は実現可能な最大値でも本人別の目標値でもない。境南は初期の置き場23か所から木の近くの席の上限をとり、実際の生成には35か所を用いる。L字型の置き場は12か所で、二つの座席尺度とも上限は8台×3席。測定の出典は `consensus_w/scene_w.py`、`consensus_w2/geo.py`、`consensus_w3/env.py`、置き場と編集の出典は `consensus_w3/slots3.py`、`consensus_w/candidates.py`、`consensus_w3/candgen3.py`。同じ物理配置の最初の編集列が残るため、生成からのすべてが列挙順に依存しないとは主張しない。
3. `v7/runs/pw-v7-20261216a/diag39/diag39_rows_as_preregistered_2items.json` の D1.rows[2]（先頭を0とする）と照合。PBの比較を直接与えた別分析であり、抽出を独立に再現した例に数えない。Bの重みは東の木の近くの席19/30、イベント面積11/30。案yはAの第一候補で、Bでは次点。Bでの案yの効用はPBが0.529786501、PAが0.683291246。変更費用込みの総合値は案yが0.866143211、案xが0.865286820。PAの二項目の等重みは比較の欠如による。PAが等しさを明言したという説明を避けた。4.3節の9席で十分とする例、4.5節冒頭の効用対は説明用の仮定である。
4. `consensus_w3/select3.py` の `score3` と `consensus_w5/select5.py` の `score5`。Bの期待値・Eの順位平均を小数第10位、不満を第9位まで丸めて集約し、編集費用加算後の総合値を第9位まで丸めて比較する。表示用の小数第6位の部分満足度を再入力しない。最上位同点群は幾何違反の有無、操作目標の未達数、総合値の3成分で決まり、編集数などによる一案の選択とは区別する。
5. `python-backend/analysis/spatial_step2_pw_v7.py` 1263–1277行では、操作目標を空にして人物を一人に限定し、同じ選択関数で第一候補を決める。集約値は不満の2倍で、編集費用と同点時の規則も残る。第一候補の同一性から効用最大候補群の同一性や全候補の順序の不変を導けない。この判定を別版の分析に流用しない。

## 版の照合範囲

v3のmanifestに収録のconsensus_w系10ファイル、v5のmanifestおよび抽出設計に収録の各8ファイル、R2の設計に収録の34ファイルは、それぞれのcode_sha256と参照時のファイルが一致した。重なるファイルがあり、独立な検証数ではない。収録範囲外の共通処理は現在のソースと保存された数値を照合した範囲で扱う。研究管理文書の版更新だけでは提出原稿を変更しない。

参照ファイルのSHA-256（先頭16桁）

~~~
afca8627638e4019 doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/manifest.json
0bcf614c374254d3 doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/env_lsite_TBG.json
313bc83384559828 doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/env_sakai_base.json
c56aa3b883cf9944 doc/research/spatial_consensus/step2_v2/pref_weights/v3/runs/pw-v3-20261214a/support/candgen/env_sakai_v3.json
2fb356e88f2972ab doc/research/spatial_consensus/step2_v2/pref_weights/v5/runs/pw-v5-20261215a/manifest.json
3d69b6207e157ce4 doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/protocol/design.json
fe013a6f9e954feb doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/runs/pw-i3-20261215a/support/calls.jsonl
70a5d1c21c988ed4 doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/runs/pw-i3-20261215a/evaluator_only/score_by_call.json
af89d9bd462a603b doc/research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_representative.json
24f4a50f652ea055 doc/research/spatial_consensus/step2_v2/pref_weights/v6/r2/protocol/design.json
6b50c33578ee939b doc/research/spatial_consensus/step2_v2/pref_weights/v7/runs/pw-v7-20261216a/diag39/diag39_rows_as_preregistered_2items.json
02184b8c5d3bbdfc python-backend/plaza_backend/consensus_w/scene_w.py
fd2b7afad2853f16 python-backend/plaza_backend/consensus_w/weights.py
b7c44e83dab8439a python-backend/plaza_backend/consensus_w/select.py
8f9ce795aa7a6197 python-backend/plaza_backend/consensus_w/candidates.py
1b5ebd787bdd392b python-backend/plaza_backend/consensus_w2/geo.py
8f0991847eef83b9 python-backend/analysis/spatial_step2_pw_v6_r2.py
e69611b1b231bd20 python-backend/analysis/spatial_step2_pw_v7.py
~~~
