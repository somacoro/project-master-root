# ステップ1の手法選定（2026-12-04、暫定決定して実装へ進んだ記録）

今回の入力・出力: **固定俯瞰の統制された配置図（公開凡例・公開縮尺・前面帯）→ 物体・位置・自身の向き → 距離・相対方向・向き・整列・対称の関係JSONと短文 → 関係と公開条件だけからの配置再構成**。
論文の報告性能と、ここでの実測性能は別（実測は [結果](results_2026-12-04.md)）。

## 1. 確認した資料（一次資料・公式実装）

| 資料 | URL | 確認した内容 | 今回の扱い |
|---|---|---|---|
| Holodeck（CVPR 2024） | [論文](https://openaccess.thecvf.com/content/CVPR2024/html/Yang_Holodeck_Language_Guided_Generation_of_3D_Embodied_AI_Environments_CVPR_2024_paper.html)、[公式コード](https://github.com/allenai/Holodeck)（Apache-2.0）、`ai2holodeck/generation/floor_objects.py` | LLM が関係制約（edge/middle、near/far、in front of/side of、face to、aligned）を出し、DFS ソルバが格子上で配置。敷地外・衝突は硬い制約（違反なら置かない）。格子は部屋寸法の約1/20、回転は 0/90/180/270 の4通り。依存: AI2-THOR、shapely、rtree、OpenAI | **設計の参考**: 敷地外・衝突を硬い制約にする点、関係を制約として扱う点。公式コードは使わない（回転4通りでは 37° 等の連続 yaw を表せない。AI2-THOR・LLM 前提） |
| LayoutVLM（CVPR 2025） | [論文](https://openaccess.thecvf.com/content/CVPR2025/html/Sun_LayoutVLM_Differentiable_Optimization_of_3D_Layout_via_Vision-Language_Models_CVPR_2025_paper.html)、[arXiv](https://arxiv.org/abs/2412.02193)、[プロジェクト](https://ai.stanford.edu/~sunfanyun/layoutvlm/)、[公式コード](https://github.com/sunfanyunn/LayoutVLM)（`src/layoutvlm/constraints.py`・`grad_solver.py`） | VLM が初期姿勢と空間関係を出し、関係ごとの微分可能な目的関数（distance、point_towards、align_with、against_wall、on_top_of）と重なりの損失を同時に最適化（torch の Adam、既定 400 反復）。依存: torch、回転IoUのCUDA拡張（無い場合は shapely 近似）、Objaverse 資産、OpenAI。LICENSE ファイルは見当たらない（README にも記載なし） | **一部再実装（設計の参考）**: 関係ごとの目的関数＋物理的制約の同時最適化という構成を、numpy で連続 x,z,yaw に再実装。公式コードは使わない（資産パイプライン・VLM 初期化・torch が前提で、今回の入力と合わない。ライセンス未確認） |
| SpatialVLM（CVPR 2024） | [論文](https://openaccess.thecvf.com/content/CVPR2024/html/Chen_SpatialVLM_Endowing_Vision-Language_Models_with_Spatial_Reasoning_Capabilities_CVPR_2024_paper.html)、[プロジェクト](https://spatial-vlm.github.io) | 既製の視覚モデルで2D画像を計量的な3D点群へ持ち上げ、そこから定量的な空間QAを大量に作る | **設計の参考**: 「数値はモデルの自由記述に頼らず、知覚で測った幾何から関係を計算する」 |
| SpatialRGPT（NeurIPS 2024） | [論文](https://proceedings.neurips.cc/paper_files/paper/2024/hash/f38cb4cf9a5eaa92b3cfa481832719c6-Abstract.html)、[プロジェクト（コード・データ公開先）](https://www.anjiecheng.me/SpatialRGPT) | 3Dシーングラフに基づくデータ生成と、深度を VLM へ入れる仕組み。領域単位の空間推論 | **設計の参考**（領域ごとの観測→関係という分け方）。モデルは使わない |
| What's "up" with VLMs（EMNLP 2023） | [ACL Anthology](https://aclanthology.org/2023.emnlp-main.568) | 18 モデルで左右・上下などの基本関係が弱い（例: BLIP-VQAv2 56% 対 人 99%）。2026年の別論文（[arXiv 2601.22228](https://arxiv.org/abs/2601.22228)）が最新モデルはこのベンチでほぼ上限と述べている（検索結果の要約で確認、本文は未読） | 定性的な関係の読み取りは改善している可能性。**計量（m・度）の精度は別問題**として、VLM 経路は比較候補に残す |
| Thinking in Space / VSI-Bench（CVPR 2025） | [論文](https://openaccess.thecvf.com/content/CVPR2025/html/Yang_Thinking_in_Space_How_Multimodal_Large_Language_Models_See_Remember_CVPR_2025_paper.html) | MLLM の相対距離・相対方向は人に届かない。認知地図を明示的に作らせると距離が改善 | VLM に数値を直接読ませない理由の一つ（ただし動画・実環境の報告で、俯瞰図の結果ではない） |
| Grounded SAM 2 / Grounding DINO | [Grounded-SAM-2](https://github.com/IDEA-Research/Grounded-SAM-2)、[GroundingDINO](https://github.com/IDEA-Research/GroundingDINO) | 文字で指定した物体の検出・分割。torch とチェックポイントが必要 | 凡例付きの統制図には不要。写真・Unity描画・凡例の無い図へ広げるときの候補 |
| OpenAI 画像入力のトークン計算 | [Images and vision](https://developers.openai.com/api/docs/guides/images-vision) | 一部モデルは 32px パッチ数×係数で課金トークン | VLM 比較を行う場合の費用見積りに使用（[結果](results_2026-12-04.md) §7） |

## 2. 暫定決定（実装したもの）

| 工程 | 実際に使うもの | 区分 | 選定理由 | 既知の制限 |
|---|---|---|---|---|
| ① 画像→物体・向き | `plaza_backend/spatial/extract.py`（numpy・Pillow のみ）: 公開凡例の色への最近傍分類 → 黒い境界線から縮尺・原点を画素で測定（公開縮尺と照合）→ 連結成分 → モーメントで中心・主軸 → 前面帯の位置で前後を決めて yaw → 公開アンカーと照合して ID、在庫と照合 | 自前実装（SpatialVLM/RGPT の「知覚で測ってから関係を計算する」分け方を参考） | 入力が統制図なので画素から直接測れる（80 px/m＝1画素 1.25 cm）。決定的で監査でき、無料・学習不要。前面帯で yaw を 360° で決められ、帯が無ければ未確定として残せる | 公開凡例に従う図だけ。手描き・写真・透視・遮蔽・凡例外の色は扱えない。同色物体が重なると分割せず「merge の疑い」として報告するだけ。任意の自然画像を理解したとは言えない |
| ② 観測→関係 | `relations.py`（rel-policy-v1）: 最寄りの公開アンカーへの距離・方位、6 m 以内の物体対の距離・方位、自身の向き、参照の前面から見た方向、向いている対象、整列、同じ向き、公開軸・公開点についての鏡映・点対称 | 自前実装 | 量の定義（`measure_batch`）を抽出・再構成・評価で共有し、意味のずれを防ぐ。metric（測定値±測定・表現の幅）と coarse（短文と同じ粗さ）を同じレコードに持つ | 中心間距離のみ（表面間なし）。対称は2物体の対。閾値・同点付近で関係の選び方が変わる（境界効果を観測） |
| ③ 関係→配置 | `reconstruct.py`（recon-opt-v1）: 関係の目的関数（metric は重み付き最小二乗、coarse は区間のヒンジ）＋敷地外・重なり（回転矩形の SAT 侵入深さ）の罰則を、48 個の乱数初期値から数値勾配の Adam で最小化。最終判定は既存 `scene.normalize_scene`・`geometry.validate_scene` | 一部再実装（LayoutVLM の構成、Holodeck の硬い制約を参考） | 連続 yaw・多物体・多関係を一つの枠で扱える。初期値の多様性で「同じ関係を満たす別配置」と自由度を調べられる。CPU で 1 例 1〜3 秒 | 数値勾配・標本ベースの自由度（下限の推定）。可動物体 5 台までで確認。2D のみ |
| 補助 | `render.py`（独立した2D俯瞰描画）、`evaluate.py`（一対一対応・誤差）、`preference.py`（次段階スキーマ） | 自前 | Unity を起動せずに検証できる | Unity 表示での確認は未実施 |

VLM（例: 設定済みの OpenAI モデル）による抽出は今回の採用経路に入れていない。統制図では画素計測が必要な精度を満たし、無料・決定的であるため。VLM は「凡例の無い図・手描きへの拡張」と「同じ図での比較」の候補として残し、実行には課金承認が要る（未実行。見積りは結果 §7）。

## 3. 一つの論文で全工程を賄わない理由

既存手法の多くは「言語→関係→配置生成」（Holodeck・LayoutVLM）か「画像→空間QA」（SpatialVLM・SpatialRGPT）のどちらかで、**同じ図から関係を取り出して元配置へ戻し、往復誤差を測る**構成そのものではない。今回はそれぞれの考え方を工程ごとに借り、既存の配置JSON・幾何検証（`scene.py`・`geometry.py`）へ変換して接続した。既存プランナ（`planner.py`）の候補生成・特徴量は使っていない（単一物体の移動・有限候補が中心で、多物体・連続 yaw の再構成に合わないため）。
