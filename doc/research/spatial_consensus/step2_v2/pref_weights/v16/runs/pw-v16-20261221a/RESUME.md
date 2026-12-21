# pw-v16-20261221a 再開の手順（無送信。研究APIは 0 回）

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド）。確定した出力は上書きせず、内容が変われば *.rerunN.json。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V16-0_start | 開始状態・依頼の写し・ハッシュ・事前登録 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v16/protocol/v16_protocol.py` |
| V16-1_spec_alignment | 実入力・期待・採点仕様の整合（変種・指示文・v15 との同一性） | V16-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py v1` |
| V16-4_send_resume | 送信・精算・停止・再開（偽の送信口・模擬台帳）と承認の照合 | V16-1_spec_alignment | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16_send.py design; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16_send.py fake` |
| V16-3a_mock_saved | 実応答の形で保存した模擬の応答（評価側） | V16-1_spec_alignment・V16-4_send_resume | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py mock` |
| V16-2_levels | L1 の誤りの種類・L2 の分解・対の属性・L3 の対照・L4 の 3 経路 | V16-3a_mock_saved | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py v2 --procs 4` |
| V16-3_batch_scoring | 保存した応答からの一括採点（対象の run を明示） | V16-2_levels | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py v3` |
| V16-5_u10 | U10 の生の走査・既知の一致の確認・負例と正常例・書いた後の再走査 | V16-4_send_resume | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py u10` |
| V16-6_design_estimate | 条件の再固定・新しい設計での偽の送信・見積り・承認の条件 | V16-5_u10 | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16_send.py estimate` |
| V16-7_docs | 結果書・正本・修論の更新 | V16-6_design_estimate | `（文書の編集）` |
| V16-7_verify | 終了時の照合・回帰・最終の manifest | V16-7_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v16.py manifest（最後に 1 回）` |

評価側の詳細（期待・模擬の応答・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
実送信は承認がないため行わない（REAL_ENABLED16=False）。送信の経路は偽の送信口と専用の模擬台帳（send_fake/<場面>/fake_ledger.jsonl）でだけ確認する。
条件の固定ファイル（protocol/diag16_*.json・send/design16.json）は一度だけ書く。作り直す時は版を分ける。
