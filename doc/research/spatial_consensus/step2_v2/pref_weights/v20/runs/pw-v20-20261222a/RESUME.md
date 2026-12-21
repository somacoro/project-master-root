# pw-v20-20261222a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド・未完了・開始時に読み込んだファイルの版）。確定した出力は上書きせず、内容が変われば *.rerunN.json。
コマンドは python-backend で実行する。全て無送信（PLAZA_API_DISABLED=1。実送信の経路は呼び出さない。実台帳に書かない。v17 の承認は使用済みで再利用しない）。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V20-0_start | 開始状態・依頼の写し・v19 のコミットの照合・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v20/protocol/v20_protocol.py; 同 v20_start_addendum.py; 同 write_prereg_v20.py` |
| V20-1_v19ver | v19 の統制比較の版差（固定時と実行時のソースの復元と差分）、固定ファイルと実行入力の対応、評価側の注釈の参照経路の限定確認 | V20-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py v19ver` |
| V20-2_turns | 実支援経路での巡・提案試行・有効案・再開の整合（runner20・support20・pipeline20）と、本人役・I′ の出力の区分 | V20-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py turns` |
| V20-2b_turns_tt | （補足）数量つきの今回だけの依頼で、配置のない試行・変更なしの有効案・中断と再開をまたぐ依頼の有効範囲と未達の記録（V20-2 の C09・C10 は依頼が事象にならず、この経路を通っていなかった） | V20-2_turns | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py turns_tt` |
| V20-3_trace | 公開発話から独立評価までの同一の模擬対話での接続、人物・時点ごとの評価記録、未反映の追跡の代表例、当巡限定の未達記録の照合 | V20-2_turns | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py trace` |
| V20-3b_trace_focus | （補足）重点が決まる模擬対話（V20-2 の C11。状況的な優先の表明）で、人物・時点の評価の機会・結果の連鎖と未反映の追跡を通す（V20-3 の模擬対話は全て重点不明だった） | V20-3_trace | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py trace_focus` |
| V20-4_env | 自然対話の場面（1 班×3 班・1 班×5 班）の希望の整理と、公開環境による舗装の形の最小限の拡張（開発条件。候補生成条件は結果の前に保存） | V20-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py envchk` |
| V20-5_dialog | 自然対話の比較条件案・本人役の指示文の受容方針の明確化・私的設定の区分・調整過程の評価基準（実行前に整理） | V20-2_turns・V20-4_env | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py dialog` |
| V20-6_ideal | 理想配置との差の既存定義の確認と補助指標案（評価側の無送信対照） | V20-4_env | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py ideal` |
| V20-7_send | 実入力相当の最終送信予定本文（画像 2 枚を含む）・偽通信・U10・費用と時間の再計算 | V20-2_turns・V20-5_dialog | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py send; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py estimate; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py u10` |
| V20-8_judge | 本比較に進めるかの判定の整理（実装・局所確認・統合確認・無送信比較・実 LLM でしか分からないこと・判断待ち） | V20-1_v19ver・V20-3_trace・V20-6_ideal・V20-7_send | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py judge` |
| V20-9_docs | 結果書・正本・研究管理用原稿の更新 | V20-8_judge | `（文書の編集）` |
| V20-10_verify | 終了時の照合・最終の manifest・U10 の最終再走査 | V20-9_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v20.py manifest（最後に 1 回）` |

評価側の詳細（期待・独立判定・私的条件・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
作業単位の条件（対象・期待・分母）は protocol/conditions/<単位>.json に結果を見る前に一度だけ書き、その時点のソースの写しを <単位>.sources.json.gz に残す。後から足した確認は protocol/posthoc_additions_v20.json。
支援側のキャッシュ（公開入力と支援側の実装で鍵を作る）と評価側のキャッシュ（評価側の資料と支援側の出力のハッシュで鍵を作る）は別の場所・別の鍵。
