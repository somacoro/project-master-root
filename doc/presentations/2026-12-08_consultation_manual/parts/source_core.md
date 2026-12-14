# 中核4論文：貼付原稿の主要記述と一次資料の対応

確認日：2026-12-04（日本時間）。本メモは既に取得した一次資料の確認位置を記録したもので、新たな実験・再取得・原稿の増補は行っていない。

| 原稿の記述 | 直接の根拠・確認位置 | 確認状態 |
|---|---|---|
| CIPHER：NeurIPS 2024 Main | [公式会議録](https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html)の題名・著者・Main Conference Track表示 | 公式ページで確認 |
| CIPHER：文章選好を文脈と対応付け、近い文脈から検索・統合 | [arXiv v3 §3](https://arxiv.org/html/2404.15269v3#S3)、公式会議録Abstract | 内容確認はarXiv v3。出版PDFは取得に一度失敗したため、出版PDFとの全差分を照合したとは扱わない |
| CIPHER：要約・メールのGPT-4利用者役による評価、編集距離・照会費用 | [arXiv v3 §4.1–4.3](https://arxiv.org/html/2404.15269v3#S4)。§4.3 Table 2は編集距離、選好の一致、入出力BPEトークン数を方式別に示す | 低費用の比較先は編集履歴を直接使う検索方式。基礎モデルより常に総費用が低いという意味にしない |
| CIPHER：人による補助評価もある | [arXiv v3 §4.4](https://arxiv.org/html/2404.15269v3#S4.SS4)。Win Rate Evaluationに7人の評価者を記載 | 原稿では人数を増やさず「人による補助評価もある」と限定 |
| SPHERE：ISMAR 2026 | [ISMAR 2026公式Papers一覧](https://www.ieeeismar.net/2026/papers/)の「1728 SPHERE」項目に題名・6著者・Abstractを記載 | 公式一覧で確認。会議発表とTVCG掲載を別成果として数えない |
| SPHERE：42名 | [arXiv v1 AbstractおよびHTML §3 User Study Methodology](https://arxiv.org/html/2610.02023v1#S3)、公式Papers一覧のAbstractにmixed-design user study (N=42) | 一次資料が直接支持。所定プロフィールへの適応で、本人の未知の長期選好を発見した評価とは区別 |
| SPHERE：平均編集回数Baseline 8.52、Adaptive 5.62 | [arXiv v1 HTML §5.1 Editing Effort](https://arxiv.org/html/2610.02023v1#S5.SS1)、Figure 4(2)の説明文 | 数値を直接確認。HTMLの§5.1はPDFの§6.1に対応するため節番号を混同しない |
| SPHERE：セッション後の階層記憶、距離への接地、検索方策更新 | [arXiv v1 HTML §2.2](https://arxiv.org/html/2610.02023v1#S2.SS2)と[§2.3](https://arxiv.org/html/2610.02023v1#S2.SS3)。§2.2.2に関係三つ組とnear/farの中心間距離、§2.3にretrievalと終端配置の報酬を記載 | 内容確認はarXiv v1。正式掲載版との全差分は未照合 |
| Before You Say It：UIST 2026 | [arXiv v1題名直下のConference情報](https://arxiv.org/html/2608.13454v1)にUIST ’26、November 02–05, 2026、[DOI](https://doi.org/10.1145/3830398.3830532)を記載 | 著者公開本文の会議情報・DOIを確認。今回UIST公式一覧を取得したとの記録にはしない |
| Before You Say It：14人、1,000時間以上 | [arXiv v1 Abstractおよび§3](https://arxiv.org/html/2608.13454v1#S3) | 一次資料の収集規模。採点場面の分母とは別 |
| Before You Say It：40人の評価者、200場面 | [arXiv v1 §5 Human Evaluation Results](https://arxiv.org/html/2608.13454v1#S5) | 無作為抽出した200予測場面を独立した40人が評価。14人の収集参加者とは別の人数 |
| Cooperative Design Optimization：UIST 2025 | [UIST 2025公式採択一覧](https://uist.acm.org/2025/papers/)の題名・4著者、[arXiv v1冒頭](https://arxiv.org/html/2508.16077v1)のUIST ’25・DOI 10.1145/3746059.3747789 | 公式一覧と著者公開本文が対応 |
| Cooperative Design Optimization：Study 1の18名 | [arXiv v1 §5.3 Participants](https://arxiv.org/html/2508.16077v1#S5.SS3)のWe recruited 18 participants | 一次資料が直接支持 |
| Cooperative Design Optimization：Study 2の別12名 | [arXiv v1 §6.2 Participants](https://arxiv.org/html/2508.16077v1#S6.SS2)のWe recruited 12 participants、およびStudy 1参加者を含まない記述 | 一次資料が直接支持。18＋12を同一実験の30名として集約しない |
| Cooperative Design Optimization：Study 1の性能と主体感 | [arXiv v1 §5.5–5.6](https://arxiv.org/html/2508.16077v1#S5.SS5)。§5.5.2 Agency、§5.6.2のBO-ledが性能で高い記述 | 自然言語協調の主体感改善と、最適化主導の性能優位を分ける |
| Cooperative Design Optimization：Study 2の負荷・信頼・主体感・性能 | [arXiv v1 §6.3](https://arxiv.org/html/2508.16077v1#S6.SS3)。§6.3.1性能 p=.204、§6.3.2 NASA-TLX p=.034、Trust各下位尺度は有意差なし、Agency p=.032でCooperative-EC優位 | 「有意差なし」を同等性の証明として扱わない |

本研究との「重複」「差分候補」「必要な比較」は、本研究の保存結果も踏まえた本資料作成者の分析であり、上記論文自身が本研究を評価した結果ではない。
