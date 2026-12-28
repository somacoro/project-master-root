# 第4稿　発話解釈の補足検証における期待値と採点の照合

2026年12月22日。対象は[第5章5.1節](../chapters/05_design.tex)と[第6章6.1節](../chapters/06_results.tex)の補足検証（v17）。[査読後の分析第4節](../../research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md#v17)を、固定ファイル、実応答、採点明細、採点コードと突き合わせた。原採点を保持し、保存済みの判定を期待値の作成経緯で事後に分けた。抽出、変換、モデルによる評価は再実行していない。

## 固定と実応答の順序

[期待ファイル](../../research/spatial_consensus/step2_v2/pref_weights/v17/protocol/evaluator_only/diag17_expected.json)の作成者と点検者はともにClaudeで、自己点検と明記されている。独立した人手注釈はない。期待ファイルのSHA-256は `bdd228be12c9ca8478cc821cef2b494a422a58830dc441971d9fdb557df0f711` で、[計画](../../research/spatial_consensus/step2_v2/pref_weights/v17/protocol/diag17_plan.json)の files 欄と[最終条件](../../research/spatial_consensus/step2_v2/pref_weights/v17/protocol/final_conditions_v17.json)の scoring.expected_file_sha256 に一致する。

| 日本時間（12月21日） | 記録 |
|---|---|
| 15時34分03秒 | 最終条件の created_at |
| 15時35分31秒 | [実抽出の記録](../../research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-i16-20261221a/run_manifest.json)の created_at |
| 15時35分35秒 | [保存応答](../../research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-i16-20261221a/responses.jsonl)の最も早い at |

実応答の取得前に期待を固定したことと、期待を定める際に変換器の出力を参照したことは両立する。前者は取得後の書き換えを示す証拠がないという判断の根拠である。後者により、一部の期待は評価対象の変換器から独立していない。

## 発話集合と採点

同じ60発話を異なる段階で調べた。各1回の抽出で、発話が採点単位。先行する別実験の新規50発話と開発30発話、そのうちの配置選択用36発話、旧R2の本人役の応答とは分ける。下表の「合格」はAIが設定した条件に対する一致を表す。

| 段階 | 区分 | 合格／発話数 | 集計の扱い |
|---|---|---:|---|
| 抽出した情報が許容解釈に一致（L1） | 検証用の表現 | 38/46 | 原採点 |
| 同上 | 既存の開発例 | 12/14 | 原採点。合わせて50/60 |
| 変換で必要な記録を生成（L2） | 生成必須の全件 | 40/42 | 原採点 |
| 同上 | うち模擬変換の参照が明記されたもの | 6/6 | 事後の内訳 |
| 同上 | うちその他 | 34/36 | 事後の内訳 |
| 変換で禁止した記録の有無を検査（L2） | 禁止のみ | 18/18 | 原採点。必要な記録の生成率に加えない |

[結果書第2.4節](../../research/spatial_consensus/step2_v2/pref_weights/v17/results_v17_2026-12-21.md#v17-spec)の4発話は旧版からの開示に対応する。固定時の disclosures の最初の2項に従い、以下の和集合を採った。D15-47 は一度だけ数えた。6件はいずれも生成必須かつ検証用の表現に含まれる。残る36件は検証用22件と既存の開発例14件。開示の有無による区分から、未開示の全件で模擬変換の参照がなかったことや、参照による成績の上昇は判断できない。

| 明記された時期 | 発話ID | 設定前に参照したもの |
|---|---|---|
| v16 | D15-43、45、47、49 | 正解とした構造化出力を変換した結果 |
| v17 | D15-46、47、48 | 正解例、別表現、誤りの変種を変換した結果 |

生成必須の不合格は D15-20 と D15-40。前者は屋根の1基という値と単位があっても総数・増分が未確定で、必要な下限1基の記録を欠いた。後者は中央のステージを今回の操作として抽出し、必要な継続希望を欠いた。禁止のみの18発話では L1 不合格が5件（D15-08、14、29、58、59）あり、禁止対象が生じなかったという判定だけでは意味の一致は分からない。

## 照合先と再現上の留意点

- [公開入力](../../research/spatial_consensus/step2_v2/pref_weights/v16/protocol/diag16_inputs.json)と計画のハッシュは最終条件および実抽出の記録と一致した。[送信設計](../../research/spatial_consensus/step2_v2/pref_weights/v17/protocol/send/design17.json)の model_cfg は gpt-6.2-sol、reasoning_effort は low、出力上限は1,200トークン、形式は json_object。システム指示は [iprime16.py](../../../python-backend/plaza_backend/consensus_w16/iprime16.py) の SYSTEM_PROMPT16 で、[前版の指示文](../../../python-backend/plaza_backend/consensus_w15/iprime15.py)に変更を加える。設計に記録された9ファイルのハッシュが照合時のコードと一致した。
- 保存応答と[出力記録](../../research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-i16-20261221a/outputs.jsonl)の発話ID順を最終条件と送信設計に照合した。各発話1試行で、全60件の要求ハッシュが設計と一致した。全60件で応答の evidence と[採点明細](../../research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json)の per 以下の同じ発話の evidence が一致した。[集計](../../research/spatial_consensus/step2_v2/pref_weights/v17/runs/pw-v17-20261221a/score/real/score_summary.json)の results.target は実抽出時の出力・設計・期待値の識別値に対応する。
- [採点処理](../../../python-backend/analysis/spatial_step2_pw_v17.py)の l2_detail が公開配置の履歴を用いて変換した結果を対象とする。発話ごとに L1.ok、L2d.requires_events、L2d.final_ok を読み、L2.ok と最終判定の一致も確認した。L2 は所定の情報を記録へ変換する段階であり、その後の記録全体や配置の一致は含まない。[採点規則](../../../python-backend/plaza_backend/consensus_w17/score17.py)の diagnose_l1 と score_l2、[生成の要否](../../../python-backend/plaza_backend/consensus_w16/score16.py)の l2_requires_events を参照。共通の条件または選択肢に生成要件がある場合を生成必須とし、定めた選択肢のいずれかで必要な記録がそろい、禁止対象がない場合に合格とする。
- 一次提出では入力の種類、抽出条件、採点対象、分母、期待の作成と点検、事前固定と事後の区分を本文に示す。最終稿で再現資料を補う場合は、上記の設計・指示文と、発話から抽出・変換までの照合例の公開範囲を確認する。今回の値から独立した人の判断との一致や自然対話への一般化は主張しない。
