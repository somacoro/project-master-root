# pw-v24-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。無送信（PLAZA_API_DISABLED=1）。実送信は、今回の依頼に基づく実の承認記録がある実行 ID の real の命令だけ（v23 の実行 ID・承認記録は再利用しない）。停止した実行は再開しても停止のまま。手順は結果書。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V24-0_start | 【1】開始状態・依頼の写し・v23 の終了時の版と終了後の訂正の区別・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/v24_protocol.py; 同 write_prereg_v24.py` |
| V24-1_prefs | 【2】① 優先だけの撤回を、対象の比較だけに限る（支援側・評価側） | V24-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py prefs` |
| V24-2_match | 【2】② 独立評価と実適用の対応（基準案・名指し ID・物理配置・候補別採点・適用結果の独立の照合） | V24-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py match` |
| V24-3_safety | 【3】実行と承認の対応・内部例外の停止・処理区分・原応答の隔離・停止の維持 | V24-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py safety` |
| V24-4_exec | 【4】無送信での統合確認（開始・停止・再開・移行・実際の支援処理から独立評価まで） | V24-1_prefs・V24-2_match・V24-3_safety | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py exec` |
| V24-5_ready | 【4】・【5】実施前の確認（当日の公式資料・画像の入力上界・予約額・条件書と設計のハッシュ・見積り・開始条件） | V24-4_exec | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py ready` |
| V24-6_connect | 【6】接続確認（3 論理呼び出し・最大 6 試行・停止上限 1.00 米ドル。依頼の 0.72 から利用者の追加の指示で変更） | V24-5_ready | `（承認記録がある時だけ）analysis/spatial_step2_pw_v24_real.py。手順は結果書` |
| V24-7_pilot | 【7】予備実験（境南 1 班×3 班の FH・B 各 1 対話・最大 148 試行・停止上限 13.97 米ドル） | V24-6_connect | `（承認記録がある時だけ）analysis/spatial_step2_pw_v24_real.py。手順は結果書` |
| V24-8_eval | 【7】・【8】予備実験の独立評価・代表例・図 | V24-7_pilot | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py evalpilot` |
| V24-9_docs | 【8】方法・結果書、正本、研究管理用原稿の更新 | V24-5_ready | `（文書の編集）` |
| V24-10_verify | 【8】終了時の照合・U10 の最終走査・最終の manifest | V24-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v24.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。実の承認記録ができた後は exec・ready を再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v24 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v24.jsonl、後から足した確認・修正は protocol/posthoc_additions_v24.json。
