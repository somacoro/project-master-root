"""空間的共有配置研究・ステップ2（最小の共有・調整経路）。2026-12-05 新設。

ステップ1（plaza_backend/spatial/、凍結 sc1-576281ad27e1）と旧研究（plaza_backend/*.py、凍結 distP 等）のファイルは変更しない。
旧凍結の列挙（plaza_backend/*.py・plaza_backend/spatial/*.py の非再帰 glob）に入らないよう、別サブパッケージに置く。

  model.py       … 共有の場面（公開ID・名前付き物体・交換可能な物体群）と、人物別の参照（スロット）の対応規則
  relations2.py  … 希望・条件の関係の測定（ステップ1の量の定義に合わせ、群・三者関係を追加）と、帯からのはみ出し
  prefs.py       … 人物別の記録（画像由来の候補／希望帯／不可条件／許容条件／重要度／今回の操作目標／未対応／反応）と所有者検証
  compromise.py  … 共有案の生成（妥協案）。観測の再構成器（spatial/reconstruct.py）とは別の処理
  session.py     … 発言・操作 → 希望の操作 → 共有案 → 反応 → 再提案・終了 の経路
  parse_ja.py    … 限定した日本語表現 → 構造化イベント（規則による解釈。自然対話の性能ではない）
  assign.py      … 一対一対応の割当問題（ハンガリー法）。旧評価器（全順列）と同じ費用定義
  evaluate2.py   … ステップ1の評価をハンガリー法の対応で行う次版（旧 evaluate.py は保持）
"""
PREF_VERSION = "person-pref-v1"          # 人物別の希望・条件・反応の記録
MODEL_VERSION = "shared-scene-v1"        # 共有の場面と対応規則（obj-corr）
CORR_VERSION = "obj-corr-v1"             # 人物ごとの理想図の ID と共有 ID の対応規則
REL2_VERSION = "pref-rel-v1"             # 希望の関係（ステップ1の量＋群・三者関係）
GEN_VERSION = "compromise-v1"            # 共有案の生成
SESSION_VERSION = "consensus-session-v1" # 経路・終了規則
PARSE_VERSION = "ja-rules-v1"            # 日本語の規則解釈
ASSIGN_VERSION = "assign-hungarian-v1"   # 割当
EVAL2_VERSION = "step1-eval-v2"          # ステップ1評価の次版（対応だけを割当問題に置換）
