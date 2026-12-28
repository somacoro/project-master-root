# 第3稿　本人役ごとに必要条件が初めてそろった案とその反応

2026年12月22日、[第6章の対話結果](../chapters/results_dialogue.tex)を追補した。旧版の本人役対話6本の保存記録を読み、初回充足時点を事後に抽出した。初回充足に着目した集計と、実行前に定めた受容の照合基準は区別する。対話、抽出、規則の実行、AIによる再判定は行っていない。従来の対話全体と未提示案の再評価は[第2稿の照合記録](review02-dialogue.md)を参照。

## 結果と評価単位

| 本人役 | 全6対話での初回充足 | その案の発話をAIが受容と照合 | その案を実行中のシステムが受容と判定 |
|---|---|---:|---:|
| G3 | 第3案（15席） | 6/6 | 5/6 |
| G4 | 第2案（9席） | 5/6 | 0/6 |

同じ二役を3反復それぞれのA・Bに割り当て、各反復内で初発を共有した。保存された初発の識別値も各組内で等しい。6は各役の対話数であり、役や対話を独立な被験者とみなせない。表は各役の異なる案を見ている。本文の二人同時の受容の表は、二人が同じ最新案をともに受容した最初の時点を扱う。

- G3の第3案への6反応中、5件はAI照合で無条件の受容となり、システムの判定も受容。反復2のBだけは移設する場合の希望を添えた賛成で、既出の希望の再述と照合されたが、実行中は未対応の内容があり判定を保留した。
- G4の第2案への5反応は、反復2のBを除きすべて既出の希望の再述を伴う賛成と照合され、システムは未対応の内容により保留した。反復1のA・Bと反復3のA・Bでは、将来の増設への条件を新たな要求とみなす別解も記録された。数値は保存された主判定に従う。例えば反復1のAは第1案への発話で既に周回路の維持を求めていた。
- 反復2のBのG4は第2案への応答で広さと席数に満足を示しつつ、移動を求めた。第2～10案への9応答すべてで南西の階段そばのベンチを芝生の西の縁に移す希望を確認した。公開発話の照合は9件とも変更要求。システムの反応状態は第3、5案で `none` となっており、全回でその要求を取得したとはいえない。
- 反復3のAのG4は第2案で受容と照合されても、第3案では階段付近の新たな要求があり、第4案で再び受容と照合された。以前の案への受容は次案の受容まで保証しない。

## どの保存値を参照したか

基点は [v6/r2](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/)、Rは [runs/pw-r2-20261215b](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/)。括弧内はSHA-256の先頭16桁。読み取り時点のHEADは `7bb55862d0d9d8a8e2ba9b883c61058823db00e5`。

1. [実行条件](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/protocol/design.json)（24f4a50f652ea055）の persona_prompt、scoring_plan、collation_standard と `persona_and_evaluator_only/{G3,G4}/persona_spec.json`（f7fd8d3baf16e89f、27305da0e737c7b1）を参照。各役の設定ファイルは実行条件に記録されたハッシュと一致した。条件の定義は[評価関数](../../../python-backend/analysis/spatial_step2_pw_v6_r2.py)の eval_conditions、判定欄は[対話評価](../../../python-backend/analysis/spatial_step2_pw_v6_r2_eval.py)の ACCEPT_LABELS と score_dialogue で確認した。
2. R の [score_by_dialogue.json](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/evaluator_only/score_by_dialogue.json)（ee2730c13b8a5446）で各対話の person_rows を人物ごとに分け、private_conditions.all_met が真になる最小の k を求めた。全120反応で各条件の記録値と下限、proposals の private_met を照合した。初回に該当する各反応の抽出には欠測がない。
3. R の `dialogues/{対話}/state.json` の utterances、presented と R の `user_role_and_evaluator_only/outputs/{対話}_P_{人物}_k{番号2桁}.json` の output.utterance を参照した。全120発話で本文の一致を確認し、対象案と実行時の反応状態も state.json と照合した。本人役の非公開の自己申告は本文の受容判定に使っていない。120出力をRからの相対パスで昇順に並べ、ファイルごとの SHA-256 小文字16進数、半角空白2個、相対パス、LFの順に連結したUTF-8文字列のSHA-256は `2a10261f822d0545dc615a3254096062a85edfd440b9985454e45b744c30958c`。
4. R の `evaluator_only/collation_code_map.json` で照合用IDを対応付け、`evaluator_only/collation/labels/{ID}.json` の reaction、target_proposal、ambiguous、other_reading を反応ごとに確認した。対象が最新案で reaction が accept_unconditional または accept_with_restatement_only の場合が照合の受容。実行時は system_status が accept の場合のみを数えた。全反応から抽出失敗3件を除いた既報の117件についても、照合上の受容92件と実行時の受容との一致38件、見逃し54件を確認した。

| 対話 | state.json | 照合用ID | 判定ファイル |
|---|---|---|---|
| r1A | 2bbbc27b315c52c2 | D0bdae4 | b1fa2a01bc9502a3 |
| r1B | cf9028c27554942e | De982b5 | 43ed8769732067e7 |
| r2A | 63482878fb7623e0 | D4c803a | 997d992f6e334040 |
| r2B | a9a2b2420d5b9e84 | Dbf2697 | efb4e9ed722bb012 |
| r3A | 4804eec14ca70216 | D87a36a | 962f58c57187db20 |
| r3B | ade774e43adc81db | D561b1b | e1c2833555b8e658 |

## 解釈の限界

当時の指示は必要条件を満たさない案の受容を禁じ、満たした後の判断は本人役に委ねた。集計からは必要条件の充足が早期受容を引き起こしたとは判断できない。模式図の台数は利用目的を具体化した研究用の配置例であり、本人役が明示した理想数量と解釈しない。受容後の改善意欲、理想の実現度、人による判定との一致は評価していない。後続の実験で検討中の記録方式を、この対話で用いたことにはしない。
