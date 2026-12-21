# pw-v21-20261222a 引き継ぎメモ（設計判断と次の作業）

進捗の正本は `progress.json`、再開コマンドは `RESUME.md`。このメモは、別のモデル・別のセッションが続きを行うための補足で、単位が終わるたびに書き足す。
全ての実行は `PLAZA_API_DISABLED=1`、`python-backend` で `/opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v21.py <命令>`。研究 API・実送信・課金・コミットはしない（今回の承認額は 0 米ドル）。

## 共通の決まり（v21）

- 入口は `analysis/spatial_step2_pw_v21.py`。通常領域へ書く前に内容を検査し（`save_result`・`conditions`・`progress_update`・`dev_trial`・`posthoc_add`）、一致があれば書かずに `BoundaryBlocked` で止まる。
- v21 のコードに評価側の識別値・私的資料の文を書かない（条件のソースの写しも検査される）。語は分けて組み立てる。
- 私的な保存先は 2 つ。`protocol/evaluator_only/`・`runs/.../evaluator_only/`（評価側だけ）と、`protocol/persona_and_evaluator_only/`（本人役と評価側）。
- 条件は `M.conditions(単位, COND)` で結果の前に一度だけ書く。条件の前の試しは `M.dev_trial`、後の追加・修正は `M.posthoc_add`（PH21-n）。
- 一時領域は `PW21_TMP`（既定は scratchpad/v21）。描画した公開配置図・偽通信の状態はここに置く（作り直せる）。

## 単位ごとの状態と設計

- **V21-1 boundary（完了 12/12）**: `spatial_step2_pw_v21_bnd.py`・`consensus_w21/boundary21.py`。
- **V21-2 persona（完了 12/12。PH21-1）**: `spatial_step2_pw_v21_persona.py`・`persona21.py`・`zoning21.py`・`send21.py`・`transport21.py`。
  - 本人役の仕様は `protocol/persona_and_evaluator_only/persona_spec_g{1,3,5}.json`、研究用ゾーニング図は同 `figures/zoning_g{1,3,5}.png`、評価側の参考は `protocol/evaluator_only/eval_reference_v21.json`。
  - 1・3・5 班とも、原資料の説明文に数量・必要条件・不可条件の明示はない（3 班に不要の明示が 1 文）。必要条件は置かない。
- **V21-3 records（完了 12/13。PH21-2）・V21-3b（完了 4/5。PH21-3）**: `interpret21.py`（数量のない今回限りの依頼 → 向き付きの依頼か保留の記録）、`pipeline21.py`（`spatial_step2_pw_v21_gen.py` で pipeline20 から生成。直接は編集しない）、`support21.py`（候補集合の記録・発話の時点と適用期間）、`evaluate21.py`（今回限りの表明の有効期間）。命令 `records`・`records_b`。不合格 2 項目は基準と期待の作り方の誤りで、直していない。
- **V21-4 eval（完了 11/11）**: `accept21.py`（提示時点つきの受容・終了の照合・参考項目の判定）、`fh21.py`（FH の出力の形）。命令 `evalchk`。
- **V21-5 cs2（完了 11/12。PH21-4）・V21-5b（完了 4/4）**: 公開環境は `spatial_step2_pw_v21_env.py` の `env21("CS2")`（環境そのものを CS2 の定義から作る）。命令 `cs2`・`cs2_b`。K5 の不合格は検査の側の操作の形の誤り（FH の出力は追加する物体の ID を書かない）。
- **V21-6 focus（完了 10/10。PH21-6）・V21-6b（完了 6/6）**: 重点・改善機会・有効案がそろう 3 対話と、今回限りの優先の失効の補足 1 対話。命令 `focus`・`focus_b`。1 対話 150〜180 秒、試行ごとの独立評価が重い（並列）。F7 の後半は補足で確かめた。
- **V21-7 send（完了 16/16）・V21-7b（完了 7/7。PH21-7）**: `transport21.Transport21`＋`Gate21`＋`FakePort21`。偽の送信口と隔離した模擬台帳だけ。命令 `send`・`send_b`。実行条件の署名（`run_group21` の `cond_sig`）を対話の条件の名前に入れている。**実送信口・実の承認記録・実台帳への接続は置いていない**（`mode=real`・実台帳のパス・偽でない送信口は `NotConnected21` で止まる）。
- **V21-8 plan（完了 8/8）**: 接続確認・予備実験・本比較の見積り。命令 `plan`。どれも実行していない。
- **V21-9 docs・V21-10 verify**: 結果書 `v21/results_v21_2026-12-22.md`、正本（README・research_plan・decisions・experiments）と研究管理用原稿（`doc/thesis_draft/` の README・第4章・第5章・第6章）を更新済み。命令 `judge`（項目は `analysis/spatial_step2_pw_v21_judge_items.json`）・`u10`・`endcheck`・`manifest`（最後に 1 回）。文書を直した時は `endcheck` → `manifest` をやり直す。

## 次の作業（v21 の範囲の外。承認と判断が要る）

1. 判断事項（結果書 §11.1）: 本人役の資料と必要条件、FH の形式不正の扱い、共通環境 CS2、費用停止の規則、尺度の扱い。
2. 実送信口・実の承認記録・実台帳への接続の実装と、その無送信の確認（`transport21` の `FakePort21`・`Gate21` を置き換えずに、別の部品として足す。v17 の `send17` の送信口と台帳の帰属の照合が参考になる）。
3. 単価・モデル設定・画像の扱いの再確認と、実施単位（接続確認・予備実験・本比較）ごとの新しい承認。v17 の承認は使用済みで再利用しない。
4. 実行中の単位が読み込んでいるファイルは編集しない（版の照合が不合格になる）。旧版（v20 以前）のコードと保存結果は変えない。

## 参照のみの置き場

`doc/thesis_submission/`・`doc/kuisthesis/`・`output/seminar_2026-12-22/` は読むだけ（作成・変更・削除・移動をしない）。
