# 補助関連研究：評価設計を相談するための付録3枚

確認日：2026-12-04。以下は一次資料の公式会議録・本文を確認した。新しいAPI・実験は行っていない。各1枚を関連研究索引から参照する。

## PrefEval — 希望を記憶し、後の回答へ反映できるか（付録1枚）

**採択確認**：Zhao et al., *Do LLMs Recognize Your Preferences? Evaluating Personalized Preference Following in LLMs*, ICLR 2025 Conference。公式会議録に掲載。記憶方式一つの提案ではなく、選好追従の評価が中心。

**表示本文案**

- 1,000固有の選好・質問ペアを3表現へ展開し、20話題・3,000例で評価する。
- 明示文／選択への反応／人物設定の対話から希望を与え、無関連な会話を挟んで最終質問へ回答させる。
- 生成回答の選好違反等をLLMで判定し、四択の正解率も測る。Zero-shot、Reminder、自己批評、CoT、RAG等を比較。
- 旅行・レストラン生成課題のGPT-4o：10ターンで0.07→0.98（Reminder）。全話題・全モデルの成績と混ぜない。

**図**：`選好の提示 → 無関連な会話 → 最終質問 → 生成／四択の採点`。短い結果表は行「GPT-4o」、列「Zero-shot 0.07／Reminder 0.98」、条件「10ターン・約3k tokens」。

**ノート**：保持形式は比較方式で異なる。RAGは類似する会話交換を検索しプロンプトへ追加する。全方式共通の根拠台帳スキーマは提案していない。微調整の検証もある。本研究との重なりは過去の希望の後続利用であり、距離境界・範囲/撤回管理や配置判断の効果は未比較。人の満足評価とも別。

**一次資料**：[公式採択・概要](https://proceedings.iclr.cc/paper_files/paper/2025/hash/28a46044775d97a4efcbcf14e7f13209-Abstract-Conference.html)。[本文](https://proceedings.iclr.cc/paper_files/paper/2025/file/28a46044775d97a4efcbcf14e7f13209-Paper-Conference.pdf#page=3)：§2.1–2.5（問題・入力・採点）、[§3.1–3.2／Table 2](https://proceedings.iclr.cc/paper_files/paper/2025/file/28a46044775d97a4efcbcf14e7f13209-Paper-Conference.pdf#page=5)（比較方式・数値）。画面出典は「Zhao et al., ICLR 2025, §2–3/Table 2」。

## LongMemEval — 保持・検索・読み取りを分けて診断する（付録1枚）

**採択確認**：Wu et al., *LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory*, ICLR 2025 Conference。公式会議録に掲載。ベンチマークに加え、記憶設計の改善を検証する。

**表示本文案**

- 日時付きの会話セッションを順に与え、500問で情報抽出・複数会話推論・知識更新・時間推論・回答保留を評価する。
- 設計を `索引化 → 検索 → LLMによる読み取り` に分ける。提案設計は会話往復をvalue、原文＋抽出事実をkeyに使う。
- 同じ往復単位でkeyを原文のみ→原文＋事実にすると、Recall@10は0.692→0.784、GPT-4oのTop-10回答正確度は0.670→0.720。
- 原文を要約・事実だけへ置換すると情報損失も起こる。短い表現なら常に有利とは限らない。

**図**：`日時付き会話 → [(key,value),…] → 質問＋必要なら時間範囲で検索 → 時系列に並べLLM回答`。上記2指標を2行表にする。

**ノート**：本文§4はkey-valueとしての一般定式化であり、特定のディスク保存スキーマを断定しない。改善設計には時間を考慮した検索とChain-of-Noteもある。本研究とは期限・更新・未確定の扱いが重なるが、QAと幾何配置は別課題。入力削減・保持欠落・最終判断を分ける評価枠組みとして参照し、同手法への優位は主張しない。

**一次資料**：[公式採択・概要](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d813d324dbf0598bbdc9c8e79740ed01-Abstract-Conference.html)。[本文§3](https://proceedings.iclr.cc/paper_files/paper/2025/file/d813d324dbf0598bbdc9c8e79740ed01-Paper-Conference.pdf#page=4)（入力4-tuple・5能力）、[§4/Figure 4](https://proceedings.iclr.cc/paper_files/paper/2025/file/d813d324dbf0598bbdc9c8e79740ed01-Paper-Conference.pdf#page=7)（保持・利用）、[§5.2–5.3/Table 3](https://proceedings.iclr.cc/paper_files/paper/2025/file/d813d324dbf0598bbdc9c8e79740ed01-Paper-Conference.pdf#page=8)（結果）。数値はLONGMEMEVAL_M・Value=Round・Top-10条件。

## Lost in Simulation — LLM利用者役の結果は、人の結果と別に確かめる（付録1枚）

**採択確認**：Seshadri et al., *Lost in Simulation: LLM-Simulated Users are Unreliable Proxies for Human Users in Agentic Evaluations*, ACL 2026本会議・Volume 1: Long Papers、pp.47423–47439。ACL Anthology公式PDFの巻頭で確認。記憶・選好学習法の提案ではなく、代理利用者による評価の監査。

**表示本文案**

- 固定したGPT-4o支援エージェントに、同じ目的を持つLLM利用者役または人が対話し、小売タスクを遂行する。
- 頑健性：全115 retail課題・3回で利用者モデルだけを変更。成功率はSonnet 3.7で67.0%、Sonnet 4.5で75.9%。
- 人との比較は難度別に選んだ18課題。4か国で参加者が各4課題を実行し、同じ自動成功判定を使用する。
- 易難によって過小/過大推定があり、発話の丁寧さ・質問頻度にも差。日本語の配置支援へ直接一般化しない。

**図**：`同じタスク・同じ支援者 → [複数LLM利用者役／人] → 最終状態・必要情報の一致で採点 → 難度別に比較`。

**ノート**：成功は全要求操作・必要情報の達成で、満足度ではない。頑健性115課題と人比較18課題の率を直接並べない。人への較正誤差は難度層ごとの率差の重み付き絶対平均。記憶保持形式は本論文の主題ではない。本研究のペルソナ分岐対話の限界を説明する根拠となるが、全模擬評価が無価値だとは結論しない。英語・小売・支援者1モデルという限界がある。

**一次資料**：[本文・採択巻頭](https://aclanthology.org/2026.acl-long.2192.pdf#page=1)、[§3/Figure 1・方法](https://aclanthology.org/2026.acl-long.2192.pdf#page=3)、[§4.1/Table 1・§4.2](https://aclanthology.org/2026.acl-long.2192.pdf#page=5)、[Limitations](https://aclanthology.org/2026.acl-long.2192.pdf#page=9)。公式書誌HTMLは取得できなかったが、公式PDFの会議・巻・頁は確認済み。

## 位置づけと未比較の対応

| 論文 | 付録で補う判断材料 | 本研究から未比較の事項 |
|---|---|---|
| PrefEval | 希望の推測・保持・後続適用を分けて測る | 同ベンチマーク、同じ情報量でのRAG/Reminder比較 |
| LongMemEval | 記録・検索・読み取り、更新・保留の失敗を分ける | 長期QAでの期限管理、同トークン予算の検索設計 |
| Lost in Simulation | 模擬利用者と人の妥当性を分ける | 日本語3D配置での人比較・複数利用者モデル間の較正 |

表の本研究への適用・未比較欄は、このプロジェクトへの推論・位置づけであり、各論文が本システムを評価した結果ではない。
