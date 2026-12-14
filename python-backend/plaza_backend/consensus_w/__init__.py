"""人物別の選好推定・重要度更新と、その共有配置への反映の開発版（pw-dev-v0、2026-12-14）。開発専用・未採用・実LLM未使用。

段階Aの凍結版（consensus_pub）・共有案生成（consensus/compromise.py）・段階B準備版（consensus_b）は変更せず、別パッケージに置く。
経路: 公開発話 → 根拠の抽出（evidence）→ 人物別の希望集合と根拠の記録（wishset）→ 人物内の重み仮説と確率の更新（weights）
      → 候補配置の特徴量と各希望の満たされ方 s（scene_w, candidates）→ 人物別効用 U_p と人物間集計で次案を選ぶ（select）
      → 選んだ編集を Scene に適用して再計算 → 推定から独立した評価（evaluate_w。評価側の模擬設定は支援側へ渡さない）。

- evidence: 根拠の種類（観測された関係・本人の希望・重要度の比較・許容条件・今回の操作目標・条件付き譲歩・案の受容・未対応・確認）と、
  限定日本語の規則による抽出。手入力の正解イベント（gold）と抽出結果を別に持つ。
- wishset: 人物ごとの希望（追加・内容変更・取り下げ・不要の表明・条件付き・未対応）と根拠の出所。評価項目は1人1項目1件。
- weights: 人物内の重み仮説 H（単体格子、小西 式9の順位仮説）、事前分布、尤度（小西 表5の論点比較 w_C/(w_C+w_D)、配置選択の別定義）、
  事後分布・期待重み、順序だけの判断。希望集合の変化による再初期化と、優先度発話による更新を別の記録にする。
- scene_w: 領域（ID・形・用途）と物体、研究者の模擬設定（座席の定員・利用可能の換算・正規化）、格子による特徴量、編集の適用・保存・初期化。
- candidates: 公開情報だけから共通候補を一度生成し、ID・順序・配置・特徴量・ハッシュを保存する。
- select: 人物別の期待重みから U_p を計算し、compromise-v1 と同じ人物間集計（平均＋滑らかな最大、τ=0.05）で次案を選ぶ。
- evaluate_w: 評価側だけの模擬の真の選好での保持ペア予測、共有配置への効果、情報境界（U10）の監査。
"""
PW_VERSION = "pw-dev-v0"
EVIDENCE_VERSION = "pw-evidence-rules-ja-v0"
WEIGHTS_VERSION = "pw-weights-v0"
SCENE_VERSION = "pw-scene-regions-v0"
SELECT_VERSION = "pw-select-v0"
EVAL_VERSION = "pw-eval-v0"
