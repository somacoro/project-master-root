# pw-v22-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V22-0_start | 開始状態・依頼の写し・v21 の終了時の版と終了後の訂正の区別・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v22/protocol/v22_protocol.py; 同 write_prereg_v22.py` |
| V22-1_ifail | 【3】① I′ の技術失敗での停止（2 試行・未完了・再開後の試行の上限・正常な空などとの区別） | V22-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py ifail` |
| V22-2_resume | 【3】② 条件を変えた再開で旧い状態を引き継がないこと（状態の読み込みの前の照合）と、同じ条件での再開 | V22-1_ifail | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py resume` |
| V22-3_fhform | 【3】③ FH の操作形式の明示と、形式・下位の欄の型の不正、検証中の例外での記録の保持 | V22-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py fhform` |
| V22-4_boundary | 【3】④ 公開発話の再利用と私的資料の直接の混入の区別（由来の照合）、違反・不一致の後に後続を始めないこと | V22-1_ifail | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py boundary` |
| V22-5_evalref | 【2】既存木・新植を分けた参考項目の対応と、訂正・撤回と単なる逆向きの比較の照合 | V22-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py evalref` |
| V22-6_trace | 【1】・【2】必要条件なしの実施予定条件での、発話から独立評価までの試行ごとの追跡（FH・B、共通の参照候補集合、未反映の切り分け、調整過程の候補） | V22-2_resume・V22-3_fhform・V22-4_boundary・V22-5_evalref | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py trace` |
| V22-7_exec | 【4】実施用の処理の無送信の通し（送信の直前の偽の HTTP・模擬の承認・隔離した模擬台帳・費用停止・課金不明・中断と再開） | V22-6_trace | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py exec` |
| V22-8_plan | 【5】接続確認・予備実験・本比較の条件案と見積り（未採用。実行しない） | V22-7_exec | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py plan` |
| V22-9_docs | 【6】方法・結果書、正本、研究管理用原稿の更新 | V22-8_plan | `（文書の編集）` |
| V22-10_verify | 【6】終了時の照合・U10 の最終走査・最終の manifest | V22-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v21 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v21.jsonl、後から足した確認・修正は protocol/posthoc_additions_v21.json。
