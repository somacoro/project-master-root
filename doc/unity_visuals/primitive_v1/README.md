# Unity クライアントの表示改善 primitive-visuals-v1（2026-12-04）

**位置づけ**
- 外部アセットを使わず、Unity 標準プリミティブの組み合わせと新表示専用のマテリアル・影の設定だけで、ベンチ・木・露店を見分けやすくした表示専用の改修。
- 研究上の幾何（ルート・dimensionsM・計算用外形）・当たり判定（既存 Collider）・選択・プレビュー・保存 JSON・通信・研究 API は変えていない。
- ここの画像は「表示改修後の画面例」。次のものとは説明しない。
  - 最新の圧縮方式を Unity で対話評価した証拠。
  - 見た目の改善による研究上の有効性。
  - M01 等への画像の採用や資料の差し替えは別のタスク。
- 実API・新しい実験・人の募集・コミット・プッシュは行っていない。研究 API の台帳・予算・承認欄は変えていない。

## 1. 追加ファイルと導入方法
| ファイル | 内容 |
|---|---|
| `unity-client/Assets/Plaza/Scripts/Visuals/PlazaPrimitiveVisuals.cs`（＋.meta） | 管理コンポーネント。実行時の導入・生成・切替・マテリアルの所有と破棄 |
| `unity-client/Assets/Plaza/Scripts/Visuals/PlazaPrimitiveDecor.cs`（＋.meta） | 各ルート直下の装飾のまとまり（"PrimitiveVisual"）。Renderer.enabled の切替と、従来 Renderer の元の状態の復元 |
| `unity-client/Assets/Plaza/Scripts/Visuals.meta` | フォルダ |
| `unity-client/Assets/Plaza/Tests/PlayMode/PlazaPrimitiveVisualsTest.cs`（＋.meta） | 互換性の PlayMode テスト（既存の Plaza.Tests.PlayMode アセンブリ） |
| `doc/unity_visuals/primitive_v1/` | この文書・画像・確認結果・比較用の道具 |

- **置き場所と凍結。**
  - 既存 D の凍結対象（`Assets/Plaza/Scripts/*.cs`、直下だけ）を避けて、`Scripts/Visuals/` に置いた。
  - 既存の実行時アセンブリ Plaza.Runtime（Input System を参照済み）に入る。パッケージ・asmdef は追加していない。
- **変えていないもの。** 既存のスクリプト・シーン・シーン生成処理・マテリアル・ProjectSettings・Packages は変えていない（開始時と終了時のハッシュが一致、§5）。
- **導入（実行時。シーンを保存し直さない）。**
  - `RuntimeInitializeOnLoadMethod`（AfterSceneLoad）と `SceneManager.sceneLoaded` で、PlazaApp を含むシーンにだけ管理用の GameObject "PlazaPrimitiveVisuals" を 1 つ作る。既にあれば作らない。
  - 管理コンポーネントは Start で、確定物体（PlazaObject）のルート直下に装飾を一度だけ作る。既に装飾を持つルートには作らない。
  - シーンの再読込では、旧シーンの管理コンポーネント・装飾はシーンと一緒に破棄される。生成したマテリアルは OnDestroy で破棄する。新しいシーンで改めて作る。
- **装飾の構成。** `new GameObject(name, MeshFilter, MeshRenderer)` に、組み込みのプリミティブのメッシュ（`Resources.GetBuiltinResource<Mesh>("Cube.fbx")` 等）を割り当てる。
  - Collider は生成しない（`GameObject.CreatePrimitive` を使わない）。
  - 組み込みのメッシュが得られない場合の予備として、一時的なプリミティブからメッシュだけを取り、同じ呼び出しの中で Collider ごと即時に破棄する。今回の環境ではこの予備は使っていない。
  - 装飾に Collider・PlazaObject・Rigidbody は無い（テストで確認）。

## 2. 表示の切替と、従来表示へ戻す方法
- **切替。**
  - 実行中に **F8**（Unity Input System）で 従来表示 ⇔ 新表示 を切り替える。
  - キーは管理コンポーネント PlazaPrimitiveVisuals の `toggleKey` で変えられる（None で無効）。
  - コードからは `PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Primitive / Classic)`・`Toggle()`。
- **既定。**
  - 新しく Play を開始したとき・アプリを起動したときは、必ず **従来表示（Classic）**。静的な状態を SubsystemRegistration で初期化する。
  - 同じ Play の中のシーン再読込（条件の切替など）では、モードを保つ。
- **従来表示へ戻す方法。** 次のいずれかでよい。
  - もう一度 F8 を押す。
  - `SetMode(Classic)` を呼ぶ。
  - Play を止めて開始し直す。
  - 機能そのものを外す場合は `Scripts/Visuals/` を削除する。シーン・既存のスクリプトには参照が無い。
- **表示モードを保存しない場所。** 研究用の設定 JSON・保存 JSON・サーバへの送信には入れていない。画面上のボタンは追加していない。既存パネル外のクリックが物体選択に使われるため。
- **切替が触るもの。** `Renderer.enabled` だけを操作する。
  - 新表示では、従来の Visual・FrontMarker の Renderer を隠し、装飾の Renderer を表示する。
  - 従来表示では、生成時点の従来 Renderer の enabled を復元し、装飾の Renderer を無効にする（影も出ない）。
  - GameObject の有効状態・Collider・色・マテリアルには触れない。選択対象・提示中の案・確定配置・通信状態は変わらない。

## 3. 形状・寸法・向き・マテリアルの方針
- **寸法の基準。**
  - 各物体の `dimensionsM` から決める（生成処理の固定値を埋め込まない）。
  - ルートの局所座標で、計算用外形 [−x/2, x/2]×[0, y]×[−z/2, z/2] の中に収める。
  - 部品の大きさは m で指定し、メッシュの実際の外形で割って合わせる。組み込みの Capsule の基準寸法が他と違うことを、テストで見つけて直した（§4）。
- **接地と向き。** 根元・脚はルートの接地（y=0）に合わせる。正面は既存と同じ local +z。

| 種類（代表寸法 x×y×z） | 部品 | 色 |
|---|---|---|
| ベンチ（2×1×0.8m） | 座面の板 3 枚（高さ 0.45y、前寄り）、背もたれの板 2 枚（後方 −0.36z、上端 0.9y）、前脚 2・後ろの支柱 2・横の桟 2 | 木部は茶の 2 色、脚部は暗い灰色。正面 +z は従来どおりで、背もたれが後方。従来の FrontMarker は新表示では Renderer だけ隠す |
| 木（1×5×1m） | 根元の広がり（円柱）・幹（円柱、直径 0.18 m、高さ 0.6y）・樹冠（カプセル、直径 0.9 m、0.42y〜0.97y）・明るい葉の球 3 | 幹は茶、葉は濃い緑と明るい緑。幅・奥行き 1 m に収まる細身の樹形（樹冠を外形より大きくしない） |
| 露店（2×2.5×2m） | 柱 4（円柱）・カウンター（正面 +z 側）と天板・背面の板・縞の屋根（帯 5 本、赤とクリーム）・正面の垂れ幕・カウンターの上の品物 3 | 柱は濃い茶、カウンターは木色。俯瞰では縞の屋根で、箱一つとの違いが分かる |

- **マテリアル。**
  - 新表示専用。従来 Renderer の共有マテリアルと同じシェーダ（URP Lit）から新しく作り、色と滑らかさだけを設定する。管理コンポーネントが所有し、破棄する。
  - 既存の共有マテリアル・ライト・カメラ・描画設定は変えていない。
  - 生成時に一度だけ割り当て、その後は色を再設定しない。MaterialPropertyBlock も使わない。
  - そのため、PlazaApp が `renderer.material.color` で行う選択色（黄）とプレビュー色（水色）を上書きしない。
- **影。** 装飾の Renderer は `ShadowCastingMode.On`・影を受ける。従来表示では Renderer ごと無効なので、影も出ない。
- **未知の種類。** typeId が bench・tree・stall 以外の物体は、装飾を作らず従来表示のまま。

## 4. 実行した確認と保存先
**方法**
- 作業中の Unity Editor（このプロジェクトを開いたまま）は終了・操作していない。`unity test` は開いているプロジェクトを使えない。
- そこで、`Assets`・`Packages`・`ProjectSettings` だけを一時フォルダへ複製し、バッチモードで PlayMode テストを実行した。
  - 改修前の複製と改修後の複製の 2 つ。Library は複製せず、取り込み直した。
- **サーバ。**
  - 既存の研究用サーバ・データは使わず、一時データの規則／モック構成で起動した: `config/test_history_mock_v14.json`、ポート 8799、`PLAZA_API_DISABLED=1`、一時台帳。
  - 応答喪失の試験用の中継（`analysis/fault_proxy.py`、8797→8799）も使った。
  - 実LLM の接続テスト（PLAZA_EXPECT_LLM）は有効にしていない。
  - 終了後、自分で起動したサーバ・中継だけを止めた。

**結果**（`checks/`）

| 確認 | 改修前の複製 | 改修後の複製 |
|---|---|---|
| PlayMode 全体 | 23 件中 成功 22・スキップ 1（実LLM 接続、未実施）・失敗 0（`playmode_before_full.xml`） | 28 件中 成功 27・スキップ 1（同じ）・失敗 0（`playmode_after_full.xml`）。既存の 22 件はすべて成功 |
| 従来表示の基準との一致（`compare_classic_before_after.json`） | 基準 | 下記 |

- **従来表示の基準との一致の内容。**
  - 状態（カメラ・ライト・描画設定・有効な Renderer とマテリアル・Collider・ルート・Collect の JSON）は、予期した追加だけを除いて同じだった。予期した追加は、管理用の GameObject 1 と各ルートの PrimitiveVisual 4。
  - 従来表示の画像 4 枚（俯瞰・斜め × 選択なし・bench-001 選択）は、画素まで一致した（差 0 画素）。
- **最初の試行（`playmode_after_first_attempt_failed.xml`）。**
  - 1 件だけ失敗した。木の樹冠（組み込み Capsule の基準寸法が想定の 2 倍）が外形からはみ出した。
  - 部品の大きさをメッシュの実際の外形で合わせるように直し、再実行で成功した。画像もこの修正後のもの。

**依頼の 10 項目と確認の対応**

| 項目 | 確認（テスト名は PlazaPrimitiveVisualsTest） | 結果 |
|---|---|---|
| 1 初期状態が従来表示 | DefaultClassic_…（シーン読込直後の Mode と各 Renderer の有効状態） | 成功 |
| 2 Collect の JSON が切替の前後で同一 | 同上（新表示へ・従来表示へ戻した後の両方） | 成功 |
| 3 ルート・dimensionsM・計算用外形・既存 Collider が不変 | 同上（ルートの位置・回転・スケール、dimensionsM、従来の子の Transform・有効状態、Collider の種類・有効・トリガー・外形）。従来表示との比較は §結果 | 成功 |
| 4 装飾に Collider・PlazaObject が無い | 同上（Rigidbody も無い。装飾の全頂点の外形がルートの計算用外形の中） | 成功 |
| 5 クリック選択が従来どおり | PickAndSelectionColors_…（従来・新表示 × 俯瞰・斜め で 4 物体を PickAt。空き地は選択解除） | 成功（内部メソッド。§6） |
| 6 選択色と解除後の配色 | 同上（選択中は全 Renderer が黄、他の物体と解除後は元の色） | 成功 |
| 7 プレビュー・却下・採用 | PreviewRejectAccept_…（ゴースト 1・装飾の複製 1 で二重生成なし・PlazaObject と Collider なし・プレビュー色・確定物体は不動、却下で残留なし、採用で装飾ごと移動）＋既存の PlazaPlayModeTest・PlazaViewModeTest | 成功 |
| 8 選択中・プレビュー中の切替 | 同上と PickAndSelection（切替は確定物体とゴーストの両方へ反映、色・選択・提示中の状態は不変） | 成功 |
| 9 繰り返しの切替・セッション再開始・シーン再読込 | RepeatedToggle_…（切替 11 回、StartSession 2 回、ResetAndStart による再読込。管理 1・装飾 4 のまま、旧マテリアルは破棄） | 成功 |
| 10 従来モードのカメラ・照明・マテリアル・表示が基準から不変 | 改修前後の複製で同じ比較用テストを実行 | 状態一致・画像の画素一致 |

- **開始時と終了時の照合**（`checks/state_start.json`・`state_end.json`・`compare_start_end.json`）。
  - 既存の Unity ファイル（Scripts・Editor・Tests・Materials・Scenes・ProjectSettings・Packages）のハッシュは変わっていない。追加は新規ファイルだけ。
  - 凍結の照合は、開始時と終了時で同じ:
    - D（freeze_v12）・D2（freeze_v12_D2）は、開始前から不一致（Python の旧版のファイルと PlazaApp.cs・PlazaDtos.cs）。不一致の一覧は開始時と同じで、今回の新しい不一致は無い。
    - v14 distP-31bce4a55a33 と compress_long の設計の固定（＋追補）は、開始時・終了時とも一致した。
  - 開始前からの利用者・並行作業の変更（`PlazaDistanceTest.cs.meta` の未追跡、資料フォルダ等）には触れていない。
- **比較用の道具（`tools/`）。**
  - `PlazaVisualBaselineCapture.cs.txt`: 一時の複製にだけ置く撮影・状態記録のテスト。Plaza.Visuals を参照しないので、改修前後で同じコード。
  - `compare_classic.py`: 状態と画素の比較。

## 5. 画像（`images/`、すべてカメラ画像で UI〔IMGUI のパネル〕を含まない。1600×900、バッチモードの Camera.Render）
| ファイル | 表示モード | 視点 | 撮影の条件 |
|---|---|---|---|
| `before_classic_topdown.png`・`before_classic_oblique.png` | 従来（改修前） | 俯瞰・斜め | 改修前の複製、PlazaMVP の初期配置、セッションなし |
| `before_classic_*_selected.png` | 従来（改修前） | 俯瞰・斜め | 同上で bench-001 を選択（黄） |
| `after_classic_*.png`（4 枚） | 従来（改修後） | 俯瞰・斜め | 改修後の複製で同じ条件。改修前と画素まで一致 |
| `cmp_primitive_topdown.png`・`cmp_primitive_oblique.png` | 新表示 | 俯瞰・斜め | 改修後、初期配置、セッションなし |
| `cmp_primitive_*_selected.png` | 新表示 | 俯瞰・斜め | モックのサーバでセッション開始後、bench-001 を選択（初期配置） |
| `cmp_primitive_*_preview.png` | 新表示 | 俯瞰・斜め | 「少し右へ動かして」の案の提示中（選択中の bench-001 は黄、+x 1 m のゴーストは水色） |
| `cmp_classic_oblique_preview.png` | 従来 | 斜め | 提示中に従来表示へ切り替えた直後（ゴーストも従来表示に戻る） |
| `compare_topdown_classic_vs_primitive.png`・`compare_oblique_classic_vs_primitive.png` | 従来（改修前）／新表示 | 俯瞰・斜め | 上の画像を左右に並べたもの |

- 画像は、エージェントが表示して形・色・選択・プレビューの見え方を確かめた。人による見やすさの評価はしていない。

## 6. 未確認の実操作・既知の制約
- **未確認（実操作）。**
  - 実際の **マウスのクリック** と **F8 キー** は確かめていない。クリックは PlazaApp.PickAt（マウス押下時に Update が呼ぶ内部メソッド）、切替は SetMode/Toggle で確認した。バッチモードでは OS の入力を届けられず、テストのアセンブリは Input System を参照していない（asmdef は変えない方針）。
  - 作業中の Editor でのこれらの新規ファイルの取り込み・コンパイルは確かめていない（同じ内容を一時の複製で取り込み・コンパイル・テストした）。
  - UI を含む画面全体（IMGUI のパネル込み）の見え方、ビルドしたプレイヤーでの動作、描画負荷は確かめていない。
- **既知の制約。**
  - 木は計算用外形（幅・奥行き 1 m）に収めるため細身。従来の円柱（直径 1 m）より俯瞰の円が少し小さい（樹冠の直径 0.9 m）。
  - 新表示の装飾は、確定物体に対してシーンの開始時（と切替時）に一度だけ作る。実行中に新しく現れた物体には、次の切替のときに作る（現行の MVP では実行中の物体の追加は無い）。
  - 同じ Play の中のシーン再読込では、モードを保つ（Play の開始・アプリの起動では従来表示）。
  - PlazaApp の選択・プレビューは従来どおり `renderer.material` でマテリアルの複製を作る。この振る舞いは変えていない。
- **将来の人の実験での注意。**
  - 比較条件の間で表示モードを揃える（同じ参加者の条件間・参加者の間とも）。
  - 使ったモードを実験の手順書・記録に残す。表示モードは研究用 JSON に保存されないので、手順として固定する。
  - 既定は従来表示。新表示を使う場合は、開始時に毎回切り替える手順を決める。
