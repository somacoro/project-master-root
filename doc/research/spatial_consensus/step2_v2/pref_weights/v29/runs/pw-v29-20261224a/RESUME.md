# pw-dev-v29 の再開

更新 2026-12-24T13:24:19+09:00。作業ディレクトリは `python-backend/`。無送信の作業は `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python` で動かす。実送信は `analysis/spatial_step2_pw_v29_real.py` だけ（承認記録・実行 ID・環境変数の全てが要る）。
停止の記録（`halt.json`）がある実行は、原因を確認するまで再開しない。v28 以前の保存物・承認・実行 ID は使わない。依頼は `protocol/request_pw_v29_2026-12-24.md`、条件は `protocol/prereg_v29.json`、その後の変更は `protocol/posthoc_additions_v29.json`。

## 1_cause 第 1 段階: 4 時点の選択の原因 — done

- 記録: 16 時点の測定と 4 時点の原因の分類が完了。D0 は 241,469 候補で全て一致
- ファイル: v2/measure/, v3/
- 再開: `python analysis/spatial_step2_pw_v29_measure.py all（保存済みの時点は飛ばす）`

## 2_impl 第 2 段階: 実装と固定作例 — done

- 記録: 固定作例 47＋13 件、実対話の経路と再生の一致、偽通信の通し確認まで合格
- ファイル: python-backend/plaza_backend/consensus_w29/
- 再開: `python -m unittest tests.test_spatial_step2_pw_w29 tests.test_spatial_step2_pw_w29_recv`

## 3_replay 無送信の比較 D0〜D3・T1〜T4・一次提出用の速報 — done

- 記録: D0〜D3 の比較を 4 時点・9 通りで完了。T1〜T4 成立、説明できない不一致 0。別に書いた計算とも一致。速報 1 を保存
- ファイル: v3/summary_v29.json, v3/tables_v29.md, ../../flash_first_submission_v29_2026-12-24.md, figures/picks_r1_P008_MC.rerun1.png
- 再開: `python analysis/spatial_step2_pw_v29_summary.py`

## 4_ready 第 3 段階の準備: 偽通信の統合確認・再見積り・開始条件 — done

- 記録: 送信前確認 S1〜S14 が全て合格（v4_ready.json）。見込み 1 対話 1.39 米ドル
- ファイル: v4/v4_ready.json
- 再開: `python analysis/spatial_step2_pw_v29_real.py design d5`

## 5_d5 実対話 1 班×5 班と速報 — done

- 記録: 1 班×5 班の実対話・会計・読み合わせ・評価・速報 2 が完了。双方受容なし、0.7506 米ドル。移行判定は 1 回目不合格（評価ファイルの置き場所）、直して合格（v5_d5.rerun1.json）
- ファイル: ../../flash_d5_v29_2026-12-24.md, v5/v5_d5.rerun1.json
- 再開: `python analysis/spatial_step2_pw_v29_real.py design d3`

## 6_d3 実対話 1 班×3 班（条件が成立した時だけ） — done

- 記録: 1 班×3 班の対話を完遂（28 件・0.74134225 米ドル、6 案、受容 0）。会計照合・読み合わせ・候補の集計・双方の希望の両立の計算を保存
- ファイル: runs/nd29-d3-20261224a/, v5/account_d3.json, v6/gaps_N1x3_v29.json, figures/sequence_N1x3_v29.png, evaluator_only/eval29/nd29-d3-20261224a/
- 再開: `PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_after.py account d3`

## 7_docs 結果書・図・終了時の照合・正本の更新 — done

- 記録: 著者の判断（12/24）を反映。v29 はここで区切り、採用は保留、空間編集と測定・評価の制約は研究の限界とする。比較の抽出 0 件と再要求の補正、第 1 希望の測定上の達成と十分さ・目的・受容の区別を文書に明記した。計算・送信・再検証はしていない
- ファイル: results_v29_2026-12-24.md, flash_d5_v29_2026-12-24.md, flash_first_submission_v29_2026-12-24.md
- 再開: `次の作業は著者の指示の後`
