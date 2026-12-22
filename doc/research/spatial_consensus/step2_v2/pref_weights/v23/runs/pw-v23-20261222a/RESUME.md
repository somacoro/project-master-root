# pw-v23-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。無送信（PLAZA_API_DISABLED=1）。実送信は V23-6 の停止で打ち切った。停止した実行 ID と承認記録は再利用しない。続けるには、利用者の確認・新しい実行 ID・開始条件の再確認・新しい承認記録が要る（結果書 §9.1）。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V23-0_start | 【0】開始状態・依頼の写し・v22 の終了時の版と終了後の訂正の区別・候補別採点表 7 件の保全・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v23/protocol/v23_protocol.py; 同 write_prereg_v23.py; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py keep` |
| V23-1_link | 【1】発話・配置・反応の対応の修正と、v22 の保存記録の再照合（旧結果との差）。公開の数量条件の根拠・再言及・有効期間、配置のない試行での既充足の条件 | V23-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py link` |
| V23-2_context | 【2】I′ の文脈を本人役が見た公開履歴にそろえる。優先関係の撤回・訂正・逆向き・有効期間と、希望の保持の局所対照 | V23-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py context` |
| V23-3_safety | 【3】停止の維持・使用量の欠落・照合の順番・同文の繰り返しの由来・中断と再開の組合せ | V23-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py safety` |
| V23-4_exec | 【4】・【5】実 HTTP・認証・承認・実台帳への接続（既定は無効）と、実施予定条件での無送信の通し（実際の支援処理・独立評価・再開） | V23-1_link・V23-2_context・V23-3_safety | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py exec` |
| V23-5_ready | 【6】実施前の確認（公式資料・予約額・条件書と設計のハッシュ・見込額・開始条件） | V23-4_exec | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py ready` |
| V23-6_connect | 【6】・【7】接続確認（3 論理呼び出し・最大 6 試行・停止上限 0.72 米ドル） | V23-5_ready | `（承認記録がある時だけ）analysis/spatial_step2_pw_v23_real.py。手順は結果書` |
| V23-6b_envfix | 【6】の停止の後: 実送信の入口の、実行中の環境の修正と無送信の再確認（送信しない） | V23-6_connect | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py envcheck` |
| V23-7_pilot | 【6】・【7】予備実験（境南 1 班×3 班の FH・B 各 1 対話・最大 148 試行・停止上限 13.97 米ドル） | V23-6_connect | `（承認記録がある時だけ）analysis/spatial_step2_pw_v23_real.py。手順は結果書` |
| V23-8_eval | 【4】・【8】予備実験の独立評価・代表例・図 | V23-7_pilot | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py evalpilot` |
| V23-9_docs | 【8】方法・結果書、正本、研究管理用原稿の更新 | V23-5_ready | `（文書の編集）` |
| V23-10_verify | 【8】終了時の照合・U10 の最終走査・最終の manifest | V23-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v23.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。実の承認記録ができた後は exec・ready を再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v23 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v23.jsonl、後から足した確認・修正は protocol/posthoc_additions_v23.json。
