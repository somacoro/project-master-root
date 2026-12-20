# pw-v15-20261221a 再開の手順（無送信。研究APIは 0 回）

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド）。確定した出力は上書きせず、内容が変われば *.rerunN.json。

| 作業単位 | 内容 | 再開コマンド |
|---|---|---|
| V15-0_start | 開始状態・依頼の写し・ハッシュ・条件書 | `python doc/research/spatial_consensus/step2_v2/pref_weights/v15/protocol/v15_protocol.py（リポジトリの直下で）` |
| V15-1_local_fixes | 既存問題の再現と局所修正（before／after）、語彙・文脈・版 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py v1` |
| V15-1b_regression | v14 の重み更新 7 対 × 8 変化の回帰と単体テスト | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py v1reg; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python -m unittest tests.test_spatial_step2_pw_w15` |
| V15-1b_ablation_PH15_10 | 回帰の 2 セルの差に対する withdraw_derived15 の切り分け（PH15-10。事後・仮説は外れた） | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py v1abl` |
| V15-2_failure_boundary | 技術失敗と空の根拠の区別・U10 の v15 走査 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py v2` |
| V15-3_diag_conditions | 約 60 発話の診断条件・期待・採点の固定（無送信） | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py v3` |
| V15-4_send_fake | 送信経路・偽通信・再開・二重送信の防止 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15_send.py fake` |
| V15-4b_estimate | 費用・試行回数・時間の見積もりと停止上限の提案 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15_send.py estimate` |
| V15-4c_fake_scoring | 偽の送信の出力を評価側で採点する流れ（分類・L1・L2・対の集計） | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py v4score` |
| V15-5_docs | 結果書・正本・修論への反映 | `（文書の編集）; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py docsdone` |
| V15-5_verify | 旧版の回帰・U10・開始時との照合・manifest | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15_send.py manifest; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v15.py endcheck` |

評価側の詳細（期待・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
実送信（V15-4 の後）は承認がないため行わない。送信の経路は偽通信と専用の模擬台帳でだけ確認した。
