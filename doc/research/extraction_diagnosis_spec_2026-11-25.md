# 抽出診断A の仕様（2026-11-25、実行前に記述）

許可額: 今回の追加 **$0.50**（診断Aのみ）。総額上限 $8 と両方を、再試行を含めて守る。課金の有無が不明な失敗（タイムアウト・5xx・usage なし）は呼び出し前の最悪値で計上する。B・C・D は実行しない。
モデル gpt-6.2-sol、プロンプト interp-prompt-v2（**変更しない**）、reasoning_effort=low、1発話1回。目的は現在の抽出経路の観察で、過去の失われた応答の復元ではない（非決定的なため、同じ結果とは限らない）。

## 1. 採点（期待根拠ごとに 生出力 → 検証後 → 経路 を追う）
期待根拠と生の根拠を1対1で対応させる（同じ特徴・極性。複数あれば span の重なりが大きいもの）。期待根拠ごとに1つの結果:
kept（検証を通り解釈結果に残った）／dropped_by_validation（**その期待に対応する**生根拠が検証で破棄。理由つき）／lost_by_path（検証は通るが、撤回・訂正対象なし等の経路で捨てられた）／feature_or_polarity_error（span が重なる生根拠はあるが特徴か極性が違う）／not_emitted（対応する生根拠がない）／response_error（応答全体が使えない）。
期待に対応しない生根拠は extra（kept / dropped を分ける）。無関係な根拠の破棄は期待根拠の結果に影響しない。保持範囲は kept のものだけを別に数える。
抽出が「任意」のラベルは、出ても余分に数えず、出なくても取りこぼしに数えない。
ラベルは人手確認前なので、**正解率・適合率・再現率とは呼ばない**（下書きラベルとの一致として件数だけ示す）。

## 2. ラベル v2（抽出と保持を分ける）
- extract: required（根拠として抽出を期待）／optional（どちらも可）／none。
- retention: general（継続的好みの明言）／task_policy（同じ課題・同じ機会の中での方針）／this_op（今回の操作・提示案だけ）／undecidable（発話と文脈からは決められない）。EMB を general へ一律に変えない。
- プロンプト v2 の scope には task_policy に当たる値がない。uncertain を許容し、general なら over_general、current_edit は other と数える。this_op は current_edit・uncertain を許容。undecidable は採点せず分布だけ示す。
- 感度分析: undecidable を task_policy／general／this_op とみなした場合の over/under を並べる（良いものを採用しない）。
- 根拠はペルソナID・非公開理由ではなく、発話と直前の文脈だけ。ただし下書きの作成者（Claude）は以前の分析で結果を見ており、盲検ではない。

## 3. 一時的な評価の範囲（temporary_scope_version: clause_v2）
span の中の標識ではなく、発話全体での位置で判定する: 同じ節・同じ文の前の節の標識は及ぶ（temporary）、継続の語（ふだん等）のある節・対比の前の節・別の文には及ばない（keep）、決められなければ unclear（general へ昇格せず、捨てず、その episode だけの uncertain）。解釈器の temporary_purpose が false でも、標識が及ぶ span には適用する。
「今日は木陰がいい」（span「木陰がいい」）→ temporary。「普段は木陰が好きだが、今日は撮影のため離して」→ 好みは general のまま、編集の episode は一時的。
