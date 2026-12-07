# 共有案・復元配置の Unity 表示確認（2026-12-05）

**何を確かめたか**: 共有案・10 台の復元配置の配置 JSON を、Unity の既存の物体（PlazaObject）の表示で出せるか。**作業中の Unity プロジェクトとは別の一時複製**で、表示専用のテストを1回だけ実行した。

## 方法

1. `analysis/spatial_step2.py unity-export` が、合意した共有案 2 と復元 2 を既存の配置 JSON（`SceneState` の objects。Unity の `SceneDto` と同じ項目: object_id・type_id・position_m・yaw_deg・dimensions_m）へ書き出し、既存の `scene.normalize_scene`・`geometry.validate_scene` に通す（`export.json`、違反 0）。
2. `unity-client` の Assets・Packages・ProjectSettings・Library を APFS の複製で一時フォルダへ写し、複製にだけ `tools/PlazaConsensusSceneCapture.cs.txt`（拡張子 .cs で PlayMode テストのフォルダへ）を置いた。
3. バッチモードで PlayMode テストを実行（Unity 6000.3.13f1、`-runTests -testPlatform PlayMode -testFilter Plaza.Tests.PlazaConsensusSceneCapture`）。テストは PlazaMVP を読み込み、種類ごとに既存の確定物体を雛形として複製して JSON の ID・位置・向きで置き、雛形を消す。`PlazaSceneIO.Collect()` で読み戻して JSON と照合し、カメラ画像（UI なし、1600×900）を保存する。
4. サーバ・通信・研究 API は使っていない（PlazaApp はセッションを開始しない）。

**専用の経路にした理由**: 既存の `PlazaSceneIO.Apply` は既知の 4 物体（tree-001・bench-001・bench-002・stall-001）を動かすだけで、物体の追加は「後続」（コードの注記）。7〜13 物体の配置は既存の経路では表示できない。既存の通信・研究 API・保存 JSON を変えないよう、表示はテスト専用の読込に限った。

## 結果（`capture/`）

| 場面 | 物体 | 生成 | 読み戻しの一致（位置・yaw・寸法の最大誤差） | 新表示の装飾 |
|---|---|---|---|---|
| s2_compatible_P003_agreed | 5（ベンチ3・木2） | 5 | 0・0・0 | 5 |
| s2_partial_P002_agreed | 5（露店1・ベンチ2・木2） | 5 | 0・0・0 | 5 |
| scale_sym10_recon_metric | 13（ベンチ9・露店1・木3） | 13 | 0・0・0 | 13 |
| scale_irr10_recon_metric | 13 | 13 | 0・0・0 | 13 |

- テスト 1/1 成功（`playmode_capture.xml`）、エラー・例外のログ 0（`report.txt`）。
- 画像: 各場面 × {従来表示・俯瞰、新表示・俯瞰、新表示・斜め}。エージェントが見て、物体の種類・位置・向きが JSON と矛盾しないことだけを確認した。
- 本体の `unity-client`（Assets・Packages・ProjectSettings の 130 ファイル）のハッシュは実行の前後で同じ。

## 区別すること・未確認

- 新表示への切替は **`PlazaPrimitiveVisuals.SetMode`（コード）**。**実際の F8 キー入力**、作業中の Editor（並行作業中のプロジェクト）での表示、ビルドしたプレイヤー、人による見え方の確認は**未実施**。
- 既存の俯瞰カメラは左の UI パネルの分だけ中心を x = 7.5 m にずらしているため、x ≳ 19.1 m が画面外になる（この 4 場面では物体は収まった）。比較で使うなら、条件の間で表示モードと視点を揃え、手順書に残す。
- 作業中の Editor で表示する入口（例: Editor メニュー「配置 JSON を表示だけ読み込む」）を本体に追加することはしていない。必要なら、並行作業と衝突しないファイル（`Scripts/Visuals/` か `Editor/`）に、通信・研究 API を変えない専用の入口として別途追加する（未着手、要相談）。
- F8 の画面（Unity の透視・俯瞰画像）を抽出器の入力にする経路は別の将来課題（ステップ1の抽出器は統制図の公開凡例を前提にしている）。

## 再実行

```
cd python-backend
PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2.py unity-export
# 一時複製（本体を開いたままでもよい。複製だけを使う）
TMP=<一時フォルダ>; mkdir -p $TMP/unity_s2
cp -cR ../unity-client/{Assets,Packages,ProjectSettings,Library} $TMP/unity_s2/
cp ../doc/research/spatial_consensus/step2_v1/unity_display/tools/PlazaConsensusSceneCapture.cs.txt \
   $TMP/unity_s2/Assets/Plaza/Tests/PlayMode/PlazaConsensusSceneCapture.cs
D=$(pwd)/../doc/research/spatial_consensus/step2_v1/unity_display
PLAZA_S2_SCENES=$D/scenes PLAZA_S2_OUT=$D/capture \
  /Applications/Unity/Hub/Editor/6000.3.13f1/Unity.app/Contents/MacOS/Unity -batchmode -projectPath $TMP/unity_s2 \
  -runTests -testPlatform PlayMode -testFilter Plaza.Tests.PlazaConsensusSceneCapture \
  -testResults $D/capture/playmode_capture.xml -logFile $TMP/unity_s2_editor.log
```

Editor のログ（ライセンスの接続情報を含む）は一時フォルダに置き、ここには保存していない。
