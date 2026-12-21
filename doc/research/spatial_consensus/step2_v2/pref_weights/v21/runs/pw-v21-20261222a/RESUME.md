# pw-v21-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V21-0_start | 開始状態・依頼の写し・v20 の終了後の訂正の区別・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v21/protocol/v21_protocol.py; 同 write_prereg_v21.py` |
| V21-1_boundary | 情報境界と保存処理（PH20-5 の再生成の経路・保存の前の分離・標準出力ほかの走査・正常対照と違反対照） | V21-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py boundary` |
| V21-2_persona | 本人役の理想図・説明・必要条件（6 区分・研究用ゾーニング図・指示文・送信予定本文の整合） | V21-1_boundary | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py persona` |
| V21-3_records | 希望の記録と一時的な優先の局所修正（数量のない今回限りの要求・有効期間・数量の評価） | V21-1_boundary | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py records` |
| V21-3b_silent_repro | （補足）数量のない今回限りの依頼が残らない経路の再現（修正を切った同じ入力。V21-3 の R1 は v20 の保存物に事象の数の欄がなく不合格） | V21-3_records | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py records_b` |
| V21-4_eval | 独立評価と共通の終了判定（受容・必要条件なし・欠測・FH の形式・D1〜D4 の該当） | V21-2_persona・V21-3_records | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py evalchk` |
| V21-5_cs2 | 候補集合 CS2 の妥当性と実際の支援処理への接続（実効尺度・追加形の適用・再開・評価の集合の対応） | V21-1_boundary | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py cs2` |
| V21-5b_fh_ops_form | （補足）CS2 だけの候補の操作を FH の出力の形（追加に ID を書かない）で検証する（V21-5 の K5 は検査の側の操作の形の誤りで不合格） | V21-5_cs2 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py cs2_b` |
| V21-6_focus | 重点希望がある模擬対話での統合確認（発話から独立評価までの ID・基準案・状態・時系列の突合） | V21-3_records・V21-4_eval・V21-5_cs2 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py focus` |
| V21-6b_this_turn_expiry | （補足）今回限りの優先が次の有効案の後に支援側・評価側の両方で消えることを、巡 2 にも試行がある対話で確かめる（V21-6 の F7 の後半は観察していなかった。PH21-6） | V21-6_focus | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py focus_b` |
| V21-7_send | 実行処理・偽通信・停止・再開（CS2 での FH・B の実処理、承認つきの実行処理と台帳照合への接続） | V21-2_persona・V21-6_focus | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py send` |
| V21-7b_apply_reuse | （補足）FH・I′ のモデルを変えたやり直しで、適用済みの提案の記録を再利用しないこと（実行条件の署名。PH21-7） | V21-7_send | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py send_b` |
| V21-8_plan | 実 LLM 自然対話の条件案・見積り（接続確認・予備実験・本比較を別々に） | V21-7_send | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py plan` |
| V21-9_docs | 方法・結果書、正本、研究管理用原稿の更新 | V21-8_plan | `（文書の編集）` |
| V21-10_verify | 終了時の照合・U10 の最終走査・最終の manifest | V21-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v21 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v21.jsonl、後から足した確認・修正は protocol/posthoc_additions_v21.json。
