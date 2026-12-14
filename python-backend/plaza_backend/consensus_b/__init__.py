"""段階B準備の開発版（v2.4-dev、2026-12-07）。段階Aの凍結版（plaza_backend/consensus_pub、設計 v3）とは別のパッケージに置く。

consensus_pub/*.py は段階Aの設計写し（stage-a-design-manifest-v3）の対象なので、ここに新しいファイルを足すと A の設計ハッシュの
再計算が一致しなくなる。そのため開発版は consensus_b/ に分け、consensus_pub のファイルは変更しない（読み込んで使うだけ）。

- prompts_i: 解釈器 I のプロンプトの局所修正（上下限の向き・整列の軸）。未送信・未採用。
- stageb_rules: 段階Bの判断案（終了・採点・分母・初発共有・私的条件の版の一致）の候補実装。模擬記録で列を示すためのもので、未採用。
- edits_b（v2.5-dev、2026-12-08）: ベンチの追加・削除の開発版（公開の編集権限・状態、FH・RG 共通の検証、編集つきの RG 生成器、
  削除された物体を参照する記録の扱い、台数が変わる配置と理想の差、証拠配置の確認）。開発専用・未採用。
- images_b（v2.5-dev、2026-12-08）: 画像提示の開発版（固定斜め画像と写り込みの確認、P の要求本文への画像の添付、無送信の本文検査）。
  開発専用・未採用・未送信。
"""
DEV_VERSION = "v2.4-dev"
I_PROMPT_DEV_VERSION = "llm-role-prompts-i-dev-v2.4a"
STAGEB_RULES_CANDIDATE_VERSION = "stage-b-rules-candidate-v0"
EDIT_DEV_VERSION = "edit-dev-v0"                 # v2.5-dev（12/8）: 追加・削除の開発版
IMAGE_DEV_VERSION = "p-image-input-dev-v0"       # v2.5-dev（12/8）: P への画像提示の開発版（未送信）
DEV25_VERSION = "v2.5-dev"
