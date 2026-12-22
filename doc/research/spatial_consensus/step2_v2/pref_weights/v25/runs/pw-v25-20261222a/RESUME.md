# pw-v25-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。無送信（PLAZA_API_DISABLED=1）。実送信は、今回の依頼に基づく実の承認記録がある実行 ID の real の命令だけ（v23・v24 の実行 ID・承認記録は再利用しない）。停止した実行は再開しても停止のまま。手順は結果書。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V25-0_start | 【1】開始状態・依頼の写し・v24 の終了時の版と終了後の訂正の区別・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v25/protocol/v25_protocol.py; 同 write_prereg_v25.py` |
| V25-1_fail | 【2】実送信の失敗の分類（出力上限の打切り・正常な空・形式不正・通信・認証・内部例外）と停止・再開 | V25-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py fail` |
| V25-2_match | 【3】案の ID・提示・反応先を区別した照合（変更なしの案が続く場合・違反の対照・複数の対話の保存先） | V25-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py match` |
| V25-3_wishes | 【4】公開希望の独立評価（公開発話 22 件の読み直し・規則の局所修正・変更前後の対応・配置の測定） | V25-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py wishes` |
| V25-4_paving | 【4】舗装の 3 つの面積・各役に実際に渡した情報・本人役の公開数量の表示案 | V25-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py paving` |
| V25-5_integ | 【5】無送信の統合確認（今回の変更に関係する経路だけの代表例） | V25-1_fail・V25-2_match・V25-3_wishes | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py integ` |
| V25-6_ready | 【6】・【7】I′ 単独の診断の準備（5 発話の入力の復元・期待・見積り・開始条件） | V25-1_fail・V25-5_integ | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py ready` |
| V25-7_diag | 【7】I′ 単独の実抽出診断（5 論理呼び出し・最大 10 試行・停止上限 1.20 米ドル） | V25-6_ready | `（承認記録がある時だけ）analysis/spatial_step2_pw_v25_real.py。手順は結果書` |
| V25-8_diageval | 【8】診断の結果の対応づけ（原応答 → 希望 → 記録 → 採点への適用可能性） | V25-7_diag | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py diageval` |
| V25-9_docs | 【8】・【9】本比較の評価の設計案・B 単独の対話の提案・方法結果書・正本・研究管理用原稿 | V25-8_diageval | `（文書の編集）` |
| V25-10_verify | 【9】終了時の照合・U10 の最終走査・最終の manifest | V25-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v25.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v24 の exec・ready と実送信の命令は再実行しない。v25 の実の承認記録ができた後は ready を再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v25 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v25.jsonl、後から足した確認・修正は protocol/posthoc_additions_v25.json。
