# pw-v28-20261223a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版・境界の検査で止めた件数）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17・v23・v24・v25 の承認は使用済みで再利用しない。v28 の実送信は spatial_step2_pw_v28_real.py だけが、この版の承認記録と実行 ID が合う時に行う。今回の承認額は 0 米ドル）。
別のモデル・別のセッションで再開する時は、この表の todo・failed・running の単位のコマンドを上から実行する。モデルの変更や追加の課金を自動で行わない。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V28-0_start | ■0・1 開始状態・依頼の写し・旧版と入力のハッシュ・台帳起点・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v28/protocol/write_prereg_v28.py; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py init` |
| V28-1_rule | ■2・3 選択規則②と受け側の局所修正の局所対照（実装は consensus_w28） | V28-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py rule` |
| V28-2_regress | ■2 保存応答での①と②の照合（初発・第 1 巡 X・第 7 巡 X）と、受け側の修正による差 | V28-1_rule | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py regress` |
| V28-3_integ | ■4 実送信経路の偽通信での統合確認（両場面 × FH・B、対照、情報境界、再開・承認・台帳・停止） | V28-2_regress | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py integ` |
| V28-4_ready | ■1・5・6 評価の仕様の固定・公式料金の確認・全体の再見積り・設計と本文の固定・開始条件の記録 | V28-3_integ | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py ready` |
| V28-5_pilot | ■7 B 単独の技術予備 1 対話と移行判定 | V28-4_ready | `（承認記録がある時だけ。analysis/spatial_step2_pw_v28_real.py の説明を読む。停止の記録があれば再開しない）; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py pilot` |
| V28-6_main | ■8 FH・B の本比較 4 組 8 対話 | V28-5_pilot | `（承認記録がある時だけ。analysis/spatial_step2_pw_v28_real.py の説明を読む。停止の記録があれば再開しない）; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py mainrec` |
| V28-7_eval | ■5・9 評価項目の固定・独立評価・過程の分析・図 | V28-6_main | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py evalfix; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py evaluate; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py figures` |
| V28-8_docs | ■9 方法・結果書、研究管理文書、修論の研究管理用原稿、3 人化の変更範囲 | V28-7_eval | `（文書の編集）` |
| V28-9_verify | ■10 終了時の照合・U10 の最終走査・最終の manifest | V28-8_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v28.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的資料・参考水準・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
通常領域へ書く前に内容を検査し、一致があれば書かずに止める（内容は evaluator_only/blocked/ と boundary_incidents.jsonl）。旧版の spatial_step2_pw_v20.py trace はそのまま再実行しない。v23・v24・v25 の exec・ready・実送信の命令は再実行しない。
作業単位の条件（目的・対象・分母・期待・判断基準・実行版）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点の v28 のソースの写しを <単位>.sources.json.gz に残す。
条件を書く前に試した対照は protocol/dev_trials_v28.jsonl、後から足した確認・修正は protocol/posthoc_additions_v28.json。
