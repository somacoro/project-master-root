# pw-v19-20261221a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。v17 の承認は使用済みで再利用しない）。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V19-0_start | 開始状態・依頼の写し・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v19/protocol/v19_protocol.py; 同 write_prereg_v19.py` |
| V19-1_cs1apply | v19 の CS1 の適用失敗の原因と、検査を弱めない別版（apply19・pipeline19）の局所確認 | V19-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py cs1apply` |
| V19-1b_rank | v19 の保全表からの事後集計の再現（順位変化・厳密な逆転・同点・最上位群・第一候補） | V19-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py rank` |
| V19-2_sem | 意味処理の局所修正（Q9r の再確認・数量の経路・回帰） | V19-1_cs1apply | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py sem` |
| V19-3_eval | 独立評価（F18 の測定までの対照・重点の特定・改善機会と分母①〜⑥・C1/C6 の回帰・理想配置との差の現状） | V19-2_sem | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py evalchk` |
| V19-5_env | 公開環境と候補生成の必要最小限の確認（屋根の下の交流空間・芝生と舗装の両立・ステージと中央広場） | V19-3_eval | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py envchk` |
| V19-4a_fix | 統制比較の確認用条件の固定（方式の選択結果を見る前） | V19-1_cs1apply・V19-2_sem・V19-3_eval・V19-5_env | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py confirm_fix` |
| V19-4b_opp | 確認用条件の候補列挙と改善機会の判定（方式の選択の前。②③の分母） | V19-4a_fix | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py confirm_opp --procs 6（済んだ履歴・CS は再利用）` |
| V19-4c_run | 統制比較の実行（CS0・CS1 × A・B・E。履歴・CS・適用方式ごとに確定保存） | V19-4b_opp | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py confirm_run --procs 6（済んだ区画は再利用）` |
| V19-4d_agg | 統制比較の集計・機構の追跡・図 | V19-4c_run | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py confirm_agg; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py confirm_fig` |
| V19-6_runner | 自然対話の実行処理（本人役の指示文案・共通終了・無効案の共通規則・試行の数え方）の無送信確認 | V19-2_sem・V19-3_eval | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py runner` |
| V19-7_send | 同じ最終送信予定本文からの見積り・予約・停止判定・境界検査、通算の偽通信、U10、費用と時間 | V19-6_runner | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py fake; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py estimate` |
| V19-8_docs | 結果書・修論・正本の更新 | V19-4d_agg・V19-7_send | `（文書の編集）` |
| V19-9_verify | 終了時の照合・最終の manifest | V19-8_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v19.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的条件・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
作業単位の条件（対象・期待・分母）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書く。後から足した確認は protocol/posthoc_additions_v19.json。
長い計算（confirm_opp・confirm_run）は履歴・CS・適用方式ごとに確定保存し、同じコマンドで続きから再開する。候補別の表は圧縮して evaluator_only/ に置く（一時領域だけに残さない）。
