"""空間的共有配置研究・ステップ1: 理想配置の俯瞰図→関係抽出→関係JSON・短文→配置再構成→評価。

既存の plaza_backend/*.py（旧研究の凍結対象）を変更せず、このサブパッケージに新設する。
入力口の分離（漏洩防止）:
  render.py      … 画像生成器。元配置（正解）JSONを読む
  extract.py     … 画像抽出器。画像と公開条件だけを読む
  relations.py   … 観測（または補助経路の配置JSON）から関係レコードと短文を作る
  reconstruct.py … 再構成器。関係JSONと公開条件だけを読む
  evaluate.py    … 評価器。元配置と各出力を読む
  preference.py  … 次段階（人物別の希望）への接続用の最小スキーマ
"""
SPEC_VERSION = "diagram-spec-v1"        # 公開条件（画像・座標・凡例）
OBS_VERSION = "diagram-obs-v1"          # 画像由来の観測
REL_VERSION = "spatial-rel-v1"          # 関係JSON
REL_POLICY = "rel-policy-v1"            # どの関係を出すかの規則
TEXT_VERSION = "rel-text-v1"            # 短い関係文の生成規則
RECON_VERSION = "recon-opt-v1"          # 再構成器
EVAL_VERSION = "step1-eval-v1"          # 評価器
PREF_VERSION = "person-pref-v0"         # 人物別の希望（次段階用の暫定スキーマ）
