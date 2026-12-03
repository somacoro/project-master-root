# EditRoom：自然言語による3D配置編集

確認日: 2026-12-02。優先度: 主候補・空間編集の背景。

## 書誌・確認した一次資料

Kaizhi Zheng, Xiaotong Chen, Xuehai He, Jing Gu, Linjie Li, Zhengyuan Yang, Kevin Lin, Jianfeng Wang, Lijuan Wang, Xin Wang. **EditRoom: LLM-parameterized Graph Diffusion for Composable 3D Room Layout Editing. ICLR 2025, Conference.** 著者名は会議録表記。

- [公式会議録・採択区分](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d807e7678ba3afd3a904f4af52819e77-Abstract-Conference.html)
- [本文arXiv v1](https://arxiv.org/html/2410.12836v1)：初期公開2024年、§3–5。

## 課題・方法・実証の範囲

自然言語で室内の配置を編集する。LLMが複雑な要求を単一物体への基本操作に分解し、シーングラフを条件付き拡散モデルで編集する。移動・回転・拡縮・置換・追加・削除の6操作を統一的に扱う。

3D-FRONTから約83k組の編集前後配置を自動生成したEditRoom-DBで学習・評価する。単一操作はIoU、S-IoU、LPIPS、CLIP等で定量評価し、複合操作は定性的に評価する。主に合成された指示と配置対に対する編集性能であり、利用者本人の選好を長期に学ぶ評価ではない。

## 本研究との関係・具体的活用案（提案）

自然言語による3D配置変更という応用が共通する。与えられた指示の実行と、過去の指示・訂正から後続提案のために選好を形成することを分けて位置付けられる。

本研究では操作の解釈、対象・参照物体の同定、変更後の関係・幾何制約の充足を分ける評価へ応用する。複数の配置が受容されるため、正解配置とのIoUを主指標としてそのまま採用しない。拡散モデルの再実装は現状の形成失敗を解くための前提ではない。

## 1枚で伝える3点

1. LLMによる操作分解とグラフ拡散で6種類の配置編集。
2. 主評価は合成データでの指示実行・配置一致。
3. 本研究は訂正由来の選好が後続配置へ働く過程を検証する。

## 誤引用への注意

「自然言語で3D配置を編集するだけで新規」とは言えない。一方、EditRoomが個人選好の記憶や範囲判定を解決済みとも言えない。3Dという応用だけを、構造化状態の優位性や課題の3D固有性の根拠にしない。
