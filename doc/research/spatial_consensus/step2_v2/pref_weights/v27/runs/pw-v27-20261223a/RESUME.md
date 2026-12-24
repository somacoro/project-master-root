# pw-v27-20261223a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17・v23・v24・v25 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V27-0_start | 【0】開始状態・依頼の写し・v26 の終了時の版と終了後の訂正の区別・一時領域の採点表の所在とハッシュ・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v27/protocol/v27_protocol.py; 同 write_prereg_v27.py` |
| V27-1_noanno | 【1】v19 の統制比較の、評価側の注釈を読ませない再計算（残り 9 区画・27 表。区画ごとに保存・再開） | V27-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py noanno` |
| V27-1b_compare | 【1】保存表との照合（選択側と別のプロセス）と、12 区画 36 表の照合状況の表 | V27-1_noanno | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py compare` |
| V27-2a_tables | 【2】v26 の一時領域の採点表と、保存済みの要約・代表候補の対応。採点に要る欄だけの圧縮保存 | V27-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py tables` |
| V27-2_floor | 【2】未達数に入る条件の由来、自動の存在下限だけを優先から除く場合の第一候補の論証、初発の内訳 | V27-2a_tables | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py floor` |
| V27-3_docs | 【4】方法・結果書、研究管理文書、修論の研究管理用原稿 | V27-1b_compare・V27-2_floor | `（文書の編集）` |
| V27-4_verify | 【5】終了時の照合・U10 の最終走査・最終の manifest | V27-3_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v27.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v23・v24・v25 の exec・ready・実送信の命令は再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v27 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v27.jsonl、後から足した確認・修正は protocol/posthoc_additions_v27.json。
