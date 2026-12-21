# pw-v22-20261222a 引き継ぎメモ

進捗の正本は `progress.json`、再開コマンドは `RESUME.md`、方法と結果は `v22/results_v22_2026-12-22.md`。別のモデル・別のセッションが続きを行うための補足だけを書く。
全ての実行は `PLAZA_API_DISABLED=1`、`python-backend` で `/opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v22.py <命令>`。研究 API・実送信・課金・コミットはしない（承認額は 0 米ドル）。

## 部品の対応

- `control22`: 実行条件（`run_conditions.json`）と停止（`halt.json`）。条件の不一致は何も書き換えずに止まる。停止は自動で解除しない。
- `runner22`: `analysis/spatial_step2_pw_v22_gen.py` が `runner20` の `round` から作る。直接は編集しない（作り直すと `same` と出る）。
- `transport22`: 送信処理。`ChatPort22` は既存の実送信口（`llm_io.ApprovalGatedChatTransport`）の `send` をそのまま使い、HTTP の関数だけを受け取る。`is_fake22=True` でない関数は拒む。`REAL_SEND_ENABLED22=False`。
- `campaign22`: 対話を 1 つずつ動かす。`control22.HALT_REASONS22` の理由で止まったら後続を始めない。同じ置き場の二重起動はロックで止める。
- `boundary22`・`send22`: 公開発話の再利用の由来の照合。`fh22`: FH の指示文と形式の検査。`evaluate22`: 必要条件なしの評価（評価側だけ）。
- `analysis/spatial_step2_pw_v22_sim.py`: 偽の HTTP と、条件・設計・模擬の承認・隔離した模擬台帳の組み立て。実施用の入口を作る時は、`Sim22` の組み立てを手本にする（偽の HTTP・模擬の承認・模擬台帳の 3 か所を置き換える）。

## 実行時間の目安（10 コア）

`ifail`・`fhform`・`boundary` 15〜30 秒、`resume` 75 秒、`evalref` 100 秒、`exec` 4〜6 分、`trace` 12 分前後（実際の支援処理と、参照候補の列挙・測定が重い）。最初の 5 つは互いに独立で並列に動かせる。`plan` は `trace` の一時領域の状態を使って支援処理の時間を測る（4 分前後。`trace` の後に動かす）。

## 結果の読み方

- 未改善の段の判定（`v6_trace.json` の `stage`）は、最上位の改善候補だけを見ている。ほかの改善候補が選ばれなかった理由は `v6/v6_stage_supplement.rerun1.json`（PH22-1・PH22-2。`analysis/spatial_step2_pw_v22_supp.py`）にある。採点表の総合値は小さいほど良い。最初の `v6_stage_supplement.json` は向きを逆に読んでいて、分類の名前が誤っている。
- 改善機会の分母は、その時の基準案で決まる。方式自身の前の案が機会を失わせた例がある（結果書§7.2）。

## 直す時の注意

- 実行中の単位が読み込んでいるファイルは編集しない（版の照合が不合格になる）。
- 条件（`protocol/conditions/`）は一度だけ書く。足す確認は `posthoc_additions_v22.json` に残す（`M.posthoc_add`）。
- 評価側の識別値・本人役の資料の文を、コード・通常の保存物・文書に書かない。依頼の原文と開始時の文書の写しは `protocol/evaluator_only/` にある（`protocol/relocated_at_start.json`）。
- 並列の子プロセスを使う台本は `if __name__ == "__main__"` で囲む（macOS では起動し直しを繰り返す）。

## 次の作業（v22 の範囲の外。承認と判断が要る）

1. 結果書 §10 の判断事項。
2. 実送信の接続: 実の HTTP の関数・認証情報の読み込み・実の承認記録・実台帳への書き込み（ロックつき）を、新しい別版で足す。`REAL_SEND_ENABLED22` を書き換えて済ませない。
3. 単価・モデル設定・画像の扱いの再確認と、実施単位ごとの新しい承認。v17 の承認は使用済みで再利用しない。
