# 第5稿から15分発表への申し送り

**発表では反復1・Bと反復2・Bを並べる。** どちらも方式Bで提示した別対話で、異なる提案への反応を例示できる。比較による重み更新は全6対話で0件。二つの反復では初発や回答順も異なるため、方式の効果や一つの要因の効果を表す対照には使えない。

## 配置と発話を同じ対話から取る

公開図と原発話の起点は [旧R2のdialogues](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/)。各対話の state.json の utterances は冒頭2件が初発、5–6番目が第2案、7–8番目が第3案への反応。以下は抜粋。

| 使い分け | 第2案への応答 | 第3案以降 |
|---|---|---|
| 論文の[r1A](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1A/state.json) | G3「中央の空きを狭めないよう西側の並木沿いにベンチを足して、12席以上にしてほしいです」 | 第3案に二人とも「この案を受け入れます」。G4は動かすときにも通り道を空けたいと付言。本文42–43ページの図6.3・表6.9。 |
| スライドの[r1B](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1B/state.json) | G3「南側に集まって座れるようベンチを足して、全体で12席以上にしてほしいです」。G4は既に賛成。 | 第3案に二人とも「この案に賛成です」。G4「ベンチは使い方に合わせて動かせるようにして、芝生の周りをぐるっと歩ける通り道は空けておきたいです。」 |
| スライドの[r2B](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/state.json) | 先にG4「広さと席数はこの案で満足です」。続けて「南西の階段そばのベンチを、芝生を一周する通り道をふさがないように西側の芝生の縁へ移してほしいです」 | 増席後にも移動要求が残り、第10案まで毎回継続。第5案へのG3の提案と、実際には提示していない選び直しは本文44–46ページ、図6.4・6.5。 |

- r1Bの[第2案](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1B/public_figures/P002.png) → [第3案](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1B/public_figures/P003.png) → [最終案](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r1B/public_figures/P010.png)。第2・3案の公開図はr1Aと同一（SHA-256先頭10桁は順に698362c941、a50fe5704d）。発話の引用は必ずr1Bから。芝生727.5 m²を保ち、西と南に各1台追加、3台9席から5台15席。公開図の728は丸め表示。初めて双方の賛成が読めるのは第3案、最終は第10案30席。
- r2Bの[第2案](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/public_figures/P002.png) → [第3案](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/public_figures/P003.png) → [最終案](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/dialogues/r2B/public_figures/P010.png)。同じ席数の推移でも、南西の移動対象が残る。G4は数量を肯定しており、案全体への受容とは区別する。

## 数字の主語

- 人工履歴は「本人の重点改善と相手の既充足維持が可能な11人時点中、同じ8人時点で両立」。両集合・A/B/E共通。本文39–40ページで、履歴5第1巡の双方の重点を改善できた未選択候補と、第2巡でYの増席とXの芝生を両立した選択案を対比できる。別の基準案からの選択で、本人役には未提示。
- 旧R2は「最終案で二人の私的必要条件を満たした6/6、同じ最終案の双方受容は公開発話の事後AI照合で5/6、双方受容による自動終了は0/6」。同じ二役の反復。事後AI照合は用途の採点を含まない。人間の合意、理想の完全な実現、ベイズ更新による受容改善は未検証。
- 本稿の参考文献にZhouら[24]を追加。従来の[引用と出典の注意](slides04-r1.md)は引き継ぐ。未公刊修論の引用・公開範囲は要確認。今後の本比較や用途の補助評価は未確定。
