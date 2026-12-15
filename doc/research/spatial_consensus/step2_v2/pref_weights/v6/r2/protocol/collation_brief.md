# R2 の公開原発話の照合手順（実送信の前に固定。2026-12-15）

この文書は、R2 の実行の後に、公開原発話を独立に分類する照合者へ渡す指示である。基準は[設計](design.json)の `collation_standard`（`standard.json` として束に同梱）と同じで、実行の前に固定した。

## 照合者と入力

- 照合者: Claude（開発担当のセッションとは別のセッション）。AI による照合であり、人手確認済みとして扱わない。
- 渡すもの: `public_scene.json`（公開の場面の説明）、`standard.json`（分類の基準）、`packets/<対話符号>.json`（時系列の公開発話と、提示した案の変更点・公開の数量）。
- 渡さないもの: I′ の出力、人物別記録、重み、候補、選択、方式名、システムの反応状態と終了判定、評価側の私的条件と充足、本人役の私的根拠と自己申告。照合者は、これらを探したり読んだりしない（渡された 3 種類のファイル以外を開かない）。

## 手順

1. `standard.json` と `public_scene.json` を読む。
2. 束（packet）ごとに、時系列を先頭から読む。各発話（`type` が `utterance` の行）を、**その発話より前の行と、その発話だけ**を根拠に分類する（後の発話や案を根拠にしない）。
3. 発話ごとに次を出力する。
   - `utterance_id`
   - `reaction`: `accept_unconditional`／`accept_with_restatement_only`／`accept_with_new_request`／`conditional_accept`／`hold`／`change_request`／`no_reaction`／`undeterminable`（初発は案がないので `no_reaction`）
   - `target_proposal`: `latest`／`previous`／`named:<案ID>`／`unclear`（反応がなければ null）
   - `old_proposal_reaction`: `{"present": true|false, "what": 説明か null}`
   - `priority_evidence`: `explicit`／`indirect`／`insufficient`／`none`／`undeterminable`
   - `priority_items`: `{"preferred": 項目か null, "over": 項目か null}`（項目は `lawn_area`・`seats`・`event_area`・`rest_seats`・`other`）
   - `priority_persistence`: `persistent`／`this_turn`／`unknown`／null
   - `cocreation`: `{"mentions_other": bool, "changes_own_or_concedes": bool, "combines_wishes": bool, "own_alternative": bool}`
   - `evidence_span`: 判断の根拠にした原文の部分（短く）
   - `ambiguous`: bool、`other_reading`: 別の読みがあればその内容
4. 判断に迷う時は、無理に決めず `undeterminable` か `ambiguous: true` にする。話者が述べていない優先順位・受容を補わない。
5. 「既にある希望の再言及」と「新しい要望」の区別: その話者が、その発話より前の公開発話で同じ内容（同じ対象・同じ向き）を既に述べていれば再言及、そうでなければ新しい要望とする。
6. 出力は束ごとに 1 つの JSON（`{"dialogue_code": …, "labels": [...]}`）で、`labels/<対話符号>.json` に保存する。全ての発話に 1 行ずつ付ける。

## 使い方

- 照合の結果は評価側だけで使う。実行時の終了判定・対話履歴・提示案・次の発話や選択は変えない。
- 集計では、人物×提示案の受容（`reaction` が `accept_unconditional` か `accept_with_restatement_only` で、`target_proposal` が `latest`）と、提示案ごとの全員受容を、システムの判定と別の欄に置く。
- 反復ごとに共有した初発は、束が違っても同じ発話である。集計では反復あたり 1 回として数える。
