# pw-v18-20261221a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。v17 の承認は使用済みで再利用しない）。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V18-0_start | 開始状態・依頼の写し・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v18/protocol/v18_protocol.py; 同 write_prereg_v18.py` |
| V18-1_trace | v17 の実応答・期待・空の根拠の 3 経路の事後追跡（代表 5 例・次巡・対照 3 例） | V18-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py trace --procs 5` |
| V18-3a_c1 | 独立評価 C1: キャッシュありの測定と参照測定の全件照合 | V18-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py c1 --procs 6（中断後は同じコマンド。済んだ区画は再利用）` |
| V18-3b_c6 | 独立評価 C6: 変化例のなかった 4 項目の人工対照 | V18-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py c6` |
| V18-2_sem | 意味処理の局所修正（数量・発話の種類と有効期間・不要と撤回・期待の制約）の別版と対照 | V18-1_trace | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py sem --procs 6` |
| V18-3c_focus | 独立評価: 公開原発話からの重点希望の判定と、本人・他者の改善・維持・悪化の区分 | V18-3b_c6 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py focus` |
| V18-4_runner | 比較実行処理への接続（入力の整合・FH の未公開の理由の除外・共通終了・試行の数え方・保存と再開） | V18-2_sem・V18-3c_focus | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py runner` |
| V18-5_cs | RQ2 の統制比較の基盤（CS0・CS1 × A・B・E、共通候補の直接の照合、機構の追跡） | V18-4_runner | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py cs --procs 6` |
| V18-6_env | 本比較用の環境と提示条件の案（班の組・2D 俯瞰図・画像と配置データの対応） | V18-4_runner | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py env` |
| V18-7_fake | 正式入力相当の偽通信（本人役・I′・FH）・情報境界・費用と時間 | V18-4_runner・V18-6_env | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py fake; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py estimate` |
| V18-8_design | 本比較の設計案（統制比較と自然対話の分離・分母・除外・判断事項） | V18-5_cs・V18-7_fake | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py design` |
| V18-9_docs | 結果書・修論・正本の更新 | V18-8_design | `（文書の編集）` |
| V18-9_verify | 終了時の照合・最終の manifest | V18-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v18.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的条件・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
作業単位の条件（対象・期待・分母）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書く。後から足した確認は protocol/posthoc_additions_v18.json。
長い計算（c1・cs）は区画・条件ごとに確定保存し、同じコマンドで続きから再開する。
