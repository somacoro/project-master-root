# 対話確認C の実行マニフェスト（2026-11-26 作成）
機械可読: [dev-C-manifest.json](dev-C-manifest.json)（`analysis/run_manifest.py`。元のファイルは変更していない。各項目に recorded／ledger／log／inferred の出所つき）

| run | 対話 | 状態 | 通信処理の版 |
|---|---|---|---|
| dev-C-scope3-sol-1 | P2×4、P4×2（好み利用なし・履歴LLM） | 完了 6 | net-v1 |
| dev-C-scope3-sol-1 | P4・明示差分 | **途中終了（除外）**: 読み取りタイムアウト→切断→名前解決失敗。手番の記録は transcripts に無く、events.jsonl に残る | net-v1 |
| dev-C-scope3-sol-2 | P4・明示差分（上のやり直し、1回）、P4・明示直接 | 完了 2 | net-v2 |
| dev-C-scope3-sol-3 | P1×4、P5×4 | 完了 8 | net-v2 |
- 完了 16（4ペルソナ×4条件で過不足なし）、除外 1。除外は技術的理由だけで、途中の内容を見る前にやり直しを決めた。
- 設定: config v10・interp-prompt-v4・personas-v1・L3・最大10ターン。予算値と run_id を除き、17セッションの設定は同一（recorded）。
- **推測**: 解釈プロンプトの本文（対話 run はハッシュを保存していない。直前の dev-v4-1 の記録と現在のコードが一致）、sol-1 の personas の版と net-v1 のコード（当時の写しがない）。**不明**: sol-1 の未開始ブロックの記録。
- 費用（推定）: 完了16対話 $0.924、除外1対話 $0.146（うち課金不明の予備計上 $0.110）。
- net-v1→v2 は失敗時の扱いだけの変更。P2・P4 の一部が v1、ほかが v2 だが、v1 で完了した6対話では通信例外が起きていない（ledger）。
