# 段階A 固定シナリオと不変条件（構造化入力・モック、2026-11-28）

評価計画 §4 のケースと、確かめたテスト。**構造化入力と規則解釈（モック）での仕組みの確認であり、実LLM の言語理解の成功率ではない。** 実行: `cd python-backend && PLAZA_API_DISABLED=1 python3 -m unittest tests.test_distance_pref tests.test_distance_lang tests.test_context_memory`（33件すべて成功、ログ [fixed_scenarios_test_log.txt](fixed_scenarios_test_log.txt)）。

| ケース | 確かめたこと | テスト | 結果 |
|---|---|---|---|
| 1m近すぎ・5m遠すぎ・3m受容 | 制約は `1 < L、L <= 3、3 <= U、U < 5`。区間仮説は複数残る。3m は区間外 0、1.5m は区間外 >0（1〜5m 全部を受容としない） | Estimator.test_1 | 成功 |
| 片側だけの証拠 | 近すぎ 2m だけなら、2m 以下だけを罰し、遠い側の境界・「遠いほどよい」を作らない | test_one_sided | 成功 |
| 普通の採用・却下・移動だけ | 距離の証拠を作らない（plain_accept／plain_reject の記録だけ） | Session.test_2、Rule.test_stated_scope… | 成功 |
| 評価は採用前でも記録、確定は不変 | 距離はサーバが提示配置から計算、案は残る、確定版は進まない | test_evaluation_before_accept… | 成功 |
| 提示案ID・参照木の検証 | 案にない対象・木でない参照・未知の種類・案なしは推定へ入れない。古い案への評価は「現在の案ではない」と記録 | test_3 ×2 | 成功 |
| 参照木が変わる | 別の木への証拠は結合しない | test_reference_tree_change | 成功 |
| 同じ評価の1回／100回 | 推定は同じ。重複は duplicate_of、独立の数は1 | test_5_duplicates | 成功 |
| 同じ request_id の再送 | 証拠は1つ、応答は同じ | test_resent_request | 成功 |
| 採用後の「やっぱりもう少し」 | 別 episode でも同じ要求系列。別物体は別系列 | test_5_family | 成功 |
| 同じ最終距離・異なる理由 | 一般→別のベンチに使う、課題→同じ課題だけ（終了後は使わない）、このベンチだけ・例外・範囲未確定→使わない | test_6 | 成功 |
| 普段 2〜4m と今回の課題 5〜6m | 課題中は課題層（矛盾ではない）、範囲なし P はまとめて矛盾、課題終了で一般へ戻る、同じ層の矛盾は下位へ切り替えない | test_11_layers | 成功 |
| 木の近くは好きだが幹には近すぎない | 近すぎの評価にしない、木陰への負の好みにしない（旧特徴では +1 一般） | Rule.test_trunk_condition | 成功 |
| 確認・回答・無回答・課題終了・保存復元 | 無回答は同意ではない（使わない）、回答で課題層、回答で確定版は進まない、別のサービスで読み直しても同じ推定 | test_7、test_question_answer_and_limit | 成功 |
| 撤回・置換 | 撤回した証拠だけの寄与が消え、有効な証拠からの再構成と一致。置換は新しい証拠が使われる | test_8 ×2、test_supersede、Rule.test_retract… | 成功 |
| 相反する証拠 | conflict として個人化を保留（なしと同じ選択）、空集合から距離を作らない | test_8_conflict、test_10 | 成功 |
| 全条件で共通の候補集合 | N・S・P・R・F で候補集合ID が同じ、比較用の選択も条件によらず同じ | test_9 | 成功 |
| 旧設定では無効 | v12 の設定では distance 状態は無く、distance_* 条件は開始できない | test_old_conditions… | 成功 |
| 実LLM v5 の出力の検証（偽の通信） | 発話に無い引用は使わない、引用の無い範囲は未確定、確認が無い時の回答は使わない、v4 本文は不変 | V5.test_validation | 成功 |
| 条件 M（偽の通信） | メモを持ち越し、新しいやり取りだけを渡す。不正な候補IDは失敗として返し、別方式に切り替えない | test_context_memory ×3 | 成功 |
候補不足は数理比較で被覆（真の区間に入る候補が集合内にあるか）として別に数える（sim の covered）。通信断は旧と同じ経路（Unity の PlazaConnectionLossTest、v13 サーバで成功）。
