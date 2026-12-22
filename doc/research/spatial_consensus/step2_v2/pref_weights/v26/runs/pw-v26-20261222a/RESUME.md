# pw-v26-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17・v23・v24・v25 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V26-0_start | 【1】開始状態・依頼の写し・v25 の終了時の版と終了後の訂正の区別・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v26/protocol/v26_protocol.py; 同 write_prereg_v26.py` |
| V26-1_repro | 【2】v25 の保存値の再現と、根拠の番号ごとの追跡 | V26-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py repro` |
| V26-2_recv | 【3】公開語彙と受け側の対応・受け側の局所修正・対照 | V26-1_repro | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py recv` |
| V26-2b_recheck | 【3】V26-2 の対照の入力・比べ方・追跡の表を直した再確認（1 回目の判定は残す） | V26-2_recv | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py recv2` |
| V26-3_paving | 【4】舗装の測定の区別と、CS2 の候補の制約 | V26-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py paving` |
| V26-3b_lawn | 【4】舗装 × 芝生の組ごとの測り直し（V26-3 の件数の訂正） | V26-3_paving | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py paving2` |
| V26-4_eval | 【5】時点・不要・数量・交流の測り方と、希望ごとの処理の表 | V26-2b_recheck | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py eval` |
| V26-5_cases | 【6】代表例の 3 案の比較・原因の区別・重みが影響する余地 | V26-2b_recheck・V26-3_paving | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py cases` |
| V26-6_integ | 【7】単体・回帰・保存再開・ID の照合・情報境界 | V26-2_recv | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py integ` |
| V26-7f_figs | 【8】代表例の配置図 | V26-5_cases | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py figs` |
| V26-7_docs | 【8】方法・結果書、正本、研究管理用原稿、配置図 | V26-5_cases・V26-6_integ | `（文書の編集）` |
| V26-8_verify | 【8】終了時の照合・U10 の最終走査・最終の manifest | V26-7_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v26.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v23・v24・v25 の exec・ready・実送信の命令は再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v26 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v26.jsonl、後から足した確認・修正は protocol/posthoc_additions_v26.json。
