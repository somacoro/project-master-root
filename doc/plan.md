# 実装方針とチェックリスト（2026-11-17 セッション）

## 今回の目標
Unity と Python で「シーン取得 → モックの構造化移動指示 → プレビュー → 採用／却下 → 確定状態の保存」を一巡させる。対象はベンチ1個の移動。LLM接続・選好学習・6特徴は今回の範囲外。

## 開始時の現物確認（2026-11-17）
- git: コミット3件、未コミット差分なし。
- unity-client: Unity 6000.3.13f1 の URP テンプレートのみ（SampleScene、Readme）。広場関連コードなし。Input System のみ有効（activeInputHandler=1）。
- python-backend: `test.py`（OpenAI 接続テスト）のみ。既存コードは変更しない。
- Python: /opt/miniconda3 の 3.13.5。fastapi・pytest は未導入。
- Unity Editor: /Applications/Unity/Hub/Editor/6000.3.13f1 に導入済み。開始時点で未起動。
- 文書の矛盾: doc/README.md と 12 は「最新資料は doc-edit/」と書くが、doc-edit/ は存在せず、利用者は今回 doc/ が最新と指示。doc/ を正とする。

## 方針（暫定。採用理由つき）
| 項目 | 採用 | 理由 |
|---|---|---|
| Python HTTP | 標準ライブラリ `http.server`（ThreadingHTTPServer＋全体ロックで直列化） | 依存追加なしで即起動・検証できる。後で FastAPI 等へ差し替え可能なよう、ルーティングと SessionService を分離 |
| Python テスト | 標準 `unittest` | pytest 未導入。`python -m unittest` で実行可 |
| ポート | 127.0.0.1:8765（config） | 暫定 |
| 解釈 | `mock-rule-v0`: 構造化 intent をそのまま受理、または「右/左/奥/手前」＋「少し」の限定規則 | LLM 接続は後続。モックであることを応答・ログに明記 |
| 移動量 | 「少し」=1.0m、指定なし=2.0m（config `interpreter.step_m`） | 暫定値。12/05 の「少し」対応表が未確定のため設定化 |
| 方向 | 右=+x、左=−x、奥=+z、手前=−z（固定俯瞰。04 の規約） | 04 準拠 |
| 幾何 | footprint を yaw で回転し、敷地内判定（多角形）と他物体との重なり（凸多角形 SAT）| 05/03 に従い Python を正とする |
| 確定状態保存 | `python-backend/data/sessions/<id>/committed_scene.json` と `events.jsonl` | R01/R08 の最小形 |
| 学習 | `learner_id = none_mvp`（重み不変） | 今回範囲外。重みが変わらないことだけ確認 |
| Unity UI | 研究者用の暫定 IMGUI パネル（OnGUI） | 最小経路を早く通すため。被験者用 UI（uGUI 等）は後続で置換 |
| プレビュー | 確定 GameObject は動かさず、変更対象の半透明風ゴースト（水色）を表示。却下でゴースト破棄＝元の表示に戻る。採用は Python の確定応答を受けてから反映 | 「採用前は確定状態を変えない」を表示側でも保証 |

## チェックリスト
- [x] 既存資産・環境の確認
- [x] Python: config / catalog / geometry / mock interpreter / SessionService / HTTP server
- [x] Python: unittest（移動、却下不変、二重採用、stale、対象不明、範囲外、保存・再読込）
- [x] Python: HTTP 経由の一巡スモーク（unittest 内で実サーバを起動）
- [x] Unity: PlazaObject / DTO / API client / PlazaApp（表示・クリック選択・入力・プレビュー・採否）
- [x] Unity: シーン生成エディタスクリプト（Plaza/Build MVP Scene）
- [x] Unity: batchmode でコンパイル・シーン生成
- [x] Unity: batchmode で Python と通信するスモーク（UI を除く C# 経路）
- [ ] Unity 実機（Play モードの画面操作）確認 → **未実施**。手順は下記
- [x] plan.md・09 進捗の更新

## 結果（2026-11-17）

### 追加ファイル
- Python: `python-backend/plaza_backend/{config,scene,geometry,interpreter,session,events,server}.py`, `run_server.py`, `config/default_config.json`, `config/catalog.json`, `tests/test_mvp_loop.py`, `README.md`
- Unity: `Assets/Plaza/Scripts/{PlazaObject,PlazaDtos,PlazaApiClient,PlazaSceneIO,PlazaApp}.cs`, `Assets/Plaza/Scripts/Editor/{PlazaSceneBuilder,PlazaSmokeTest}.cs`, 生成物 `Assets/Scenes/PlazaMVP.unity`, `Assets/Plaza/Materials/*.mat`
- 変更: `ProjectSettings/EditorBuildSettings.asset`（PlazaMVP を先頭に追加。SampleScene は残す）、`.gitignore`（`python-backend/data/`, `__pycache__/` を追記。既存行は不変）。`ProjectSettings/SceneTemplateSettings.json` は batchmode 起動時に Unity が自動生成。

### 確認結果（実行したもののみ）
| 区分 | 内容 | 結果 |
|---|---|---|
| Python 単体 | `python3 -m unittest discover -s tests -t .`（13件: yaw回転、接触≠重なり、プレビューで確定不変、少し=1m、却下で状態・重み不変・却下後の採用拒否、採用1回で r1・再送で二重更新なし・ディスク復元、stale_revision、古い提案の superseded、対象不明→確認、重なり／敷地外→infeasible、構造化intent、イベントログ、HTTP一巡） | 13/13 OK |
| Unity batchmode（コンパイル・シーン生成） | `-executeMethod Plaza.EditorTools.PlazaSceneBuilder.BuildFromCommandLine` | exit 0、コンパイルエラーなし、PlazaMVP.unity 生成 |
| Unity batchmode × Python 実サーバ | `PlazaSmokeTest.RunFromCommandLine`: GameObject から 4 物体取得→セッション作成→発話「少し右へ」提案→却下（r0、ベンチ x=9 のまま）→構造化 +x2m 提案→採用（r1）→再送で duplicate→state 再読込→GameObject 反映（x=11） | PASS（全10項目 ok） |
| Unity PlayMode テスト（2回目セッションで追加） | `-runTests -testPlatform PlayMode`。PlazaMVP を Play し、PlazaApp の UI と同じメソッドで: セッション開始→選択→発話「少し右へ」→ゴースト1個・確定ベンチ不動→却下でゴースト消去・r0→+x2m→採用で確定表示移動・r1→−2m採用 r2→−4m（木と重なる）で infeasible 表示・状態不変→再読込で Python と一致 | 1/1 Passed |
| PlayMode 中のカメラ画像 | [screenshots/](screenshots/)（プレビュー、却下後、採用後） | 目視で妥当（下記の表示課題あり） |
| 手動の画面操作（マウスクリック選択、IMGUI ボタン押下・描画、パネルと広場の重なり） | — | **未確認** |

PlayMode テストは PlazaApp の公開メソッドを直接呼ぶため、マウスのレイキャスト選択と IMGUI の描画・ボタン押下は検証していない（カメラ画像に IMGUI は写らない）。モック解釈のみで、自然言語編集が動いたとは扱わない。

### 起動方法
1. Python: `cd python-backend && python3 run_server.py`（127.0.0.1:8765）
2. Unity Hub で `unity-client` を開く（6000.3.13f1）。`Assets/Scenes/PlazaMVP.unity` を開く（無い場合はメニュー Plaza > Build MVP Scene）。
3. Play → 左パネル「セッション開始」→ ベンチをクリック（黄色）→「提案を作成」または「+x 2m」等 → 水色のゴーストがプレビュー → 「採用」で確定表示が移動／「却下」でゴースト消去。「確定状態を再読込」で Python 保存値を再反映。

### Unity 実機確認の手順（次回最初に実施）
1. 上記 1〜3 を行い、以下を目視確認して記録する:
   - プレビュー中に元のベンチ（茶色）が動かないこと。
   - 却下でゴーストが消え、r が変わらないこと。
   - 採用でベンチが移動し r+1、`python-backend/data/sessions/<id>/committed_scene.json` が更新されること。
   - 選択なしで「ベンチを右へ」→確認要求、ベンチを木の方向へ -x 2m を2回→重なりで失敗し状態不変。
   - Play 停止→再 Play→セッション開始では新セッションになる（既存セッションの復元 UI は未実装。Python 側は GET state でディスクから復元可能）。
2. 画面右上の方位表示（右=+x、上=+z）とカメラ構図がパネルと重ならないか確認。

### 未完成・未確認
- 表示課題（スクリーンショットで確認）: ゴーストが不透明で確定物体の上に描かれるため、短い移動では確定ベンチが一部隠れる。選択の黄色がベンチ前面マーカーにも掛かる。プレビューの見せ方（半透明／輪郭）は要改善。
- 画面幅が狭いと左パネル(380px)が広場左端に重なる可能性（未確認）。
- Unity Play モードでの画面操作（上記）。
- Unity 側からの既存セッション復元 UI（Python 側の永続化・復元は単体テスト済み）。
- 回転・追加・削除、6特徴、選好学習（learner は `none_mvp` で重み不変）、LLM adapter、reset API、研究者パネルの特徴・重み表示。
- UI は研究者用の暫定 IMGUI。被験者用 UI は後続。
- Unity 側でシーンを手動編集した場合の再同期・古い提案の無効化は、Unity 側では未対応（新セッション開始で取り込むのみ）。
- `.gitignore` の既存行 `pycache/` 等は書式が崩れている可能性（`__pycache__/` を追記で対応）。他の崩れは未修正。

### 自動確認の再実行
Python サーバ起動後、Unity Editor を閉じた状態で:
```
/Applications/Unity/Hub/Editor/6000.3.13f1/Unity.app/Contents/MacOS/Unity -batchmode -projectPath unity-client -runTests -testPlatform PlayMode -testResults /tmp/plaza-playmode.xml
```
（`PLAZA_SCREENSHOT_DIR=<dir>` を付けるとカメラ画像を保存。サーバ未起動ならテストは Ignore。Editor を開いている場合は Test Runner ウィンドウの PlayMode から実行）
C# は asmdef 化した: `Plaza.Runtime`（Input System 参照）、`Plaza.Editor`、`Plaza.Tests.PlayMode`。

### 次のチャットで最初に行う作業
1. 上記「Unity 実機確認の手順」のうち、手動操作（クリック選択・ボタン・パネル配置）だけを実施し結果を追記。必要ならゴーストを半透明化。
2. 不具合があれば修正後、09 の段階3〜4へ: 6特徴のうち木陰近接度から FeatureRegistry を作り、限定指示（「木へ近づけて」T01）を幾何候補＋ranker で実装。


## 追加（2026-11-19）: 固定視点の切替（俯瞰 / 斜め3D）

目的: 利用者が空間の高さ・見通し・囲まれ方を確認できるようにする。自由カメラ操作は今回入れない。

### 実装
- `Assets/Plaza/Scripts/PlazaViewController.cs`（新規）: 2つの固定プリセットを切り替える。プリセット版 `views-v1`。
  | プリセット | 投影 | 位置 | 注視点 | 備考 |
  |---|---|---|---|---|
  | topdown | 平行投影 size 6.5 | (7.5, 30, 5) | 真下 | 従来の俯瞰と同じ。画面上=+z |
  | oblique | 透視 FOV 55° | (9.5, 11, −8) | (9.5, 0, 5.5) | 南上空から北向き、俯角約39°。画面右=+x を維持 |
  値は暫定（構図から計算し、画像で確認しただけ）。平行光源の影が無い場合は Soft 影を付ける（高さの読み取り用）。
- `PlazaApp.cs`: パネルに「視点 [俯瞰][斜め3D]」トグルを追加（処理中・プレビュー中も切替可。表示のみで確定状態に影響しない）。右上に現在の視点名と方位を表示。クリック選択を `PickAt(screenPos)` に分離し、現在の視点のカメラでレイキャスト。カメラに Controller が無ければ実行時に付与するため、**既存の PlazaMVP.unity は変更していない**（Editor が開いていたため）。パネル高さを 500px に変更。
- `PlazaSceneBuilder.cs`: 今後シーンを再生成した場合は Controller と影付き光源を最初から配置する（今回は再生成していない）。
- 視点は利用者の切替操作でのみ変わる。提案・却下・採用・再読込のコードはカメラに触れない。

### 確認（Unity Editor が起動中でプロジェクトがロックされていたため、APFS 複製したプロジェクトで batchmode 実行）
| 確認 | 結果 |
|---|---|
| PlayMode `PlazaViewModeTest.BothViewsSelectPreviewAcceptReject`（Python 実サーバ）: 俯瞰で bench-001 を画面座標から選択→提案（確定物体不動・ゴースト1）→却下→採用、各段階でカメラ位置・回転・投影が不変 / 斜め3D に切替（透視、俯角、画面右=+x を検証）→ bench-002 を画面座標から選択→同じ一巡、視点不変 / プレビュー中に視点を切り替えてもプレビュー維持・選択・採用可 / 再読込で視点不変 | Passed |
| 既存 `PlazaPlayModeTest`（回帰） | Passed（2/2） |
| 画像 | [斜め3D 初期](screenshots/oblique_0_initial.png)、[斜め3D プレビュー](screenshots/oblique_1_preview.png)、[斜め3D 採用後](screenshots/oblique_2_accepted.png)、[俯瞰 プレビュー](screenshots/topdown_1_preview.png) |

### 未確認・課題
- 選択はテストで `PickAt` を直接呼んでおり、Input System のマウスクリックと IMGUI のボタン押下は手動未確認（従来どおり）。開いている Editor で Play して確認が必要。
- 斜め3Dでは手前の物体（例: 露店）が奥のプレビューを部分的に隠す。ゴーストの半透明化や最前面表示は未対応。
- 画面比 4:3 など横幅が狭い場合、斜め3Dで広場の左右端が切れる可能性。左の操作パネル(380px)が広場左側に重なる点も未対策（カメラ viewport をパネル分ずらす案あり）。
- Controller をシーンに保存した後は、プリセット値がシーン側のシリアライズ値で上書きされる（コード既定値の変更が反映されない）点に注意。

---

# 2026-11-19 セッション2: 明示的選好学習の経路

## 目標
Unity で「木陰が好き」→記録のみ → 関連するベンチ移動を採用 → 重み更新 → 後続の曖昧な編集要求の提案に反映。

## 実装（Python: `python-backend/plaza_backend/`）
| ファイル | 内容 |
|---|---|
| `features.py`（新規） | FeatureRegistry。`shade_proximity`（05の式）と `central_openness`（中央領域x[5,15]×z[2.5,7.5]、格子0.25m、最大空虚円r/5m）。物体ごとの格子距離をキャッシュ。**feature_set_version = `partial-shade-central-v1`（6特徴中2つ）** |
| `interpreter.py`（改訂、`mock-rule-v1`） | 節単位で「好み根拠」と「編集操作」を分離。一般的好み（general）、今回配置への評価（「この配置は…」→ current_edit）、操作 move_delta / approach（木へ近づけて）/ relocate（動かして）。操作文だけからは根拠を作らない。対象不明は確認 |
| `planner.py`（新規） | 候補生成（approach: 木中心のリング、relocate: 2m格子、上限64・seed42）→ 幾何filter → 必須指示filter → `U_w − λ·移動距離/敷地対角` で順位、同点は変更量→生成順 |
| `learners.py`（新規） | `no_update` / `no_separation` / `explicit_retained_delta`。二値マスク、direction_guard、L2射影。全監査項目（Δf、マスク、加算量、射影係数、使用根拠ID、矛盾）を出力。`replay()` |
| `session.py`（改訂） | episode（最初の発話で開き、採用・却下で閉じる。episode内の再提案は訂正）、根拠保持（general は同一特徴の新しい言及で置換、current_edit は episode 終了で expired）、採用時に**全3方式を同じ採用記録で更新（使用中1つ＋比較用の影）**、learning_inputs 保存、研究者パネル用 research_view |
| `replay.py`（新規） | `python3 -m plaza_backend.replay data/sessions/<id>` で保存済み採用記録を3方式に再生して比較表を出力 |
| `llm_interpreter.py`（新規） | OpenAI Chat Completions 互換 adapter（標準ライブラリ urllib）。出力検証、発話に無い根拠spanの破棄、存在しないIDは確認、有限再試行、呼び出し上限。**既定設定では無効＝未接続** |

## 採用した暫定値（`config/default_config.json`, config_version `mvp-2026-11-19-v2`）
| 項目 | 値 | 理由 |
|---|---|---|
| η / norm_cap / 初期w | 0.3 / 1.0 / 0 | 12・examplesの暫定案どおり |
| direction_guard | true | 12の暫定案。矛盾は監査に記録 |
| general根拠 | セッション内有効、同一特徴の新しい明示言及で置換 | 12の暫定案 |
| current_edit・uncertain根拠 | 同一episode内のみ（採用・却下で expired） | 12の暫定案 |
| 根拠の再利用 | episodeにつき1回（二値マスクのため自然に1回）。general は別の関連episodeでも再利用 | 12の暫定案 |
| 関連性 | current_edit は同episodeの採用に関連。general は `relation_feature_map` で要求関係と特徴が対応する場合のみ（approach_nearest_tree↔shade_proximity。relocate_free・move_direction↔なし） | 12「特徴と要求関係の対応」。relocate は行き先をシステムが重みで選ぶため、general根拠で学習すると自己強化になる |
| 「木へ近づけて」 | 最寄り樹木との中心距離を1.0m以上縮める、中心距離≥1.0m | 12「量的範囲を暫定表で」。少し＝0.5〜1.5m縮める |
| 「動かして」 | 1.0m以上移動、2m格子の候補 | 暫定 |
| λ・候補上限・seed | 0.1・64・42 | 05/examplesの暫定値 |
| 学習方式の切替 | セッション開始時に選択（途中で切り替えない）。比較は影の学習器と replay で同じ採用記録に対して行う | 途中切替は同じ記録の比較にならないため |

いずれも有効性が実証された値ではない。λ と η の組合せで「1回の学習が後続提案を変えるか」の余裕が決まる（下記の実測では十分な余裕があったが、他の配置では未確認）。

## 確認結果
### Python 単体・結合（`python3 -m unittest discover -s tests -t .`）: **53/53 OK**
- 特徴: 木陰の手計算一致、空集合（木0・ベンチ0・物体0→中央余白1.0, NaNなし）、版の記録
- 解釈: 好み単独、操作のみ（根拠なし）、好み＋操作の同一発話、配置評価3種、否定、対象不明→確認、未対応→失敗
- 候補: T01（距離が1m以上減少・非対象不変・最小変更）、**T13（同じ候補集合で重み3通り→3つの異なる選択）**、T14（木陰を強く嫌う重みでも「近づけて」を満たす案のみ）、T12、T15（3特徴のregistryでも動作）
- 学習: T18、T19（ev001を使用、w_shade=0.3·Δf、付随変化の中央余白は加算せず、no_separationは加算）、T07、T09（根拠なし／関係不一致では更新なし）、T05（却下・失敗で不変、一般根拠は残る）、T20（配置評価は同episodeでのみ使用、却下でも失効）、未実装特徴（露店）の根拠は保存のみ、T21（訂正があっても学習1回、correction_count記録）、T22（direction_guard で除外・矛盾記録）、T25（新しい一般根拠で置換）、射影で非対象成分が縮むこと、永続化と復元、**T24（replay が影の学習器と完全一致）**
- 後続提案への反映: 学習あり→bench-002「動かして」が木の隣(7,7)へ、学習なし→最小移動(13,7)。中央余白の評価を学習した場合→(17,7)（中央から離れる）
- LLM adapter（偽transport、ネットワーク・課金なし）: 既定設定はモック、上限未設定なら起動拒否、出力検証、発話に無い理由の破棄、存在しないID→確認、再試行、上限、APIキー未設定、T16（失敗時に配置・根拠・重み不変）

### Unity（PlayMode, Python 実サーバ, APFS複製プロジェクトで batchmode。Editor起動中のため）: **3/3 Passed（skipped/inconclusive 0）**
- `PlazaLearningFlowTest`: explicit_retained_delta と no_update の各セッションで、「木陰が好き」→knowledge_recorded・r0・全方式の重み0 → bench-001 を画面座標から選択→「このベンチを木へ近づけて」→プレビュー中は重み不変→採用で r1、explicit の w_shade=0.0837・中央余白0、no_update 0、no_separation の中央余白>0、監査に ev001 → bench-002「このベンチを動かして」→ゴースト位置 explicit (7,7) 木まで2.83m / no_update (13,7) 8.25m → 却下で重み不変
- 既存 `PlazaPlayModeTest`・`PlazaViewModeTest` も Passed。**サーバ未起動時は Ignore ではなく失敗にするよう変更**
- Editor スモーク `PlazaSmokeTest`: PASS
- 画像: [学習あり・後続提案(俯瞰)](screenshots/explicit_2_followup_preview_topdown.png)、[学習あり(斜め3D)](screenshots/explicit_3_followup_preview_oblique.png)、[学習なし(俯瞰)](screenshots/noupdate_2_followup_preview_topdown.png)、[学習なし(斜め3D)](screenshots/noupdate_3_followup_preview_oblique.png)

### 未確認
- **IMGUI の研究者パネル・学習方式ボタン・例文ボタンの描画と手動操作**（カメラ画像に IMGUI は写らない）。マウスクリック選択も手動未確認。
- 実 LLM での解釈（未接続。モデル・予算未設定、openai/dotenv も未導入、.env なし）。
- 6特徴のうち4特徴、回転・追加・削除、反復学習、複数物体の協調再配置（将来目標）。
- 他の初期配置・他の λ/η での「1回の学習で後続提案が変わる」頑健性。

## 起動・デモ手順
1. **既に 8765 で古いサーバ（11/17 起動、PID 39199、親は利用者のターミナル）が動いている**。止めて新しいコードで起動し直す:
   ```
   cd python-backend && python3 run_server.py
   ```
2. Unity Editor で PlazaMVP を Play（スクリプトは Editor が自動再コンパイル）。
3. 左パネル「学習方式」で「明示のみ」→「セッション開始」。
4. 例文ボタン「木陰が好き」→「送信」→ 研究者パネル: 根拠 ev001 active、重みすべて0、版 r0。
5. bench-001（中央のベンチ）をクリック → 例文「このベンチを木へ近づけて」→「送信」→ プレビュー → 「採用」→ パネル: 明示のみ w木陰 +0.0837、中央余白 0／分離なし は中央余白も増加。
6. bench-002（右上のベンチ）をクリック → 例文「このベンチを動かして」→「送信」→ ゴーストが木の隣へ。「却下」。
7. 比較: Play を止めて再 Play、「学習なし」でセッション開始して同じ手順 → 6のゴーストは2m左に動くだけ。
8. 記録の比較: `python3 -m plaza_backend.replay data/sessions/<session_id>`

## LLM adapter を接続する場合（未実施）
`config/default_config.json` の `llm` に `provider: "openai_chat"`, `model`, `max_calls`（呼び出し上限）を設定し、環境変数 `OPENAI_API_KEY` を与えて起動する。3つのいずれかが未設定ならモックのまま。費用上限を決めてから、少数の固定発話で解釈結果を保存して評価する（モック結果と分けて記録）。

## 次のチャットで最初に行う作業
1. 古いサーバを再起動し、Editor で上記デモ手順 3〜7 を手動実施。研究者パネルの表示・ボタン・クリック選択を確認して記録。
2. LLM のモデル・予算を決め、adapter を少数発話で接続確認（実API結果をモックと分けて記録）。
3. 残り4特徴（path_efficiency, view_openness, greenery, activity）と、general根拠を中央余白に結びつける要求関係（例「中央を空けて」）。

---

# 2026-11-19 セッション3: 手動確認の指摘への対応

## 原因（利用者の手動セッション `python-backend/data/sessions/s-20261119-1339*〜1349*` の events.jsonl で確認）
| 指摘 | ログで分かった事実 | 原因 |
|---|---|---|
| 1. 「露店へ近づけて」が動かない | 実際の入力は「露天へ近づけて」（誤記）と、露店選択中の「ベンチへ近づけて」。いずれも汎用の `interpretation_failed` | 解釈器が「木へ近づけて」の固定パターンしか持たず、未対応操作・未対応の参照物・表記揺れを区別していなかった |
| 2. 明示のみで重みが動く | 使用中（explicit）の学習器は、根拠なしの近づける・「少し右/左へ」すべてで `updated=False`。動いていたのは比較専用の no_separation | **表示**: 3方式の重みが並列表示で、使用中は太字のみ |
| 2'. （ログから見つかった実際の欠陥） | 露店を選んで「木へ近づけて」でも `mask shade=1`（Δf=0 だったので結果的に更新なし） | 関係IDが対象種類を含まず `approach_nearest_tree` だったため、露店→木 も木陰近接度に対応させていた |
| 2''. （コードから見つかった欠陥） | — | 「この配置は…」(current_edit) の根拠を、同じepisodeなら**どの操作とも関連**としていた。「少し右へ」で偶然木陰が増えると学習し得た |
| 3. 学習なしでも重みが動く | 使用中の no_update は常に0。動いたのは比較専用の no_separation | 表示（2と同じ）。加えて学習方式トグルが「次のセッション用の選択」を表示しており、使用中の方式と区別できなかった |

候補選択に比較用の重みが混入している事実はなかった（`proposal.weights_used` は常に使用中の方式の重み）。

## 修正
- **関連性の判定**（`learners.py`）: scope を問わず、要求関係（`approach:<対象種類>-><参照種類>`）が対応表で特徴に対応する場合だけ関連。Δfは関連判定に使わない（direction_guard は関連判定の後の別処理）。根拠ごとに `evidence_decisions`（used / unrelated / other_episode / inactive / unsupported_feature / excluded_by_direction_guard / related_not_used と理由）を監査ログ・研究者パネルに出力。
  - 対応表（暫定）: `approach:bench->tree` ↔ shade_proximity のみ。move_direction・relocate_free・その他の approach は対応特徴なし。
  - **仕様上の変化**: 「この配置は中央が狭い」＋「このベンチを動かして」は以前は中央余白を学習したが、今は学習しない（行き先指定のない移動は中央余白を要求していないため）。中央余白を学習対象にする要求関係（例「中央を空けて」）は未実装。
- **解釈器** `mock-rule-v2`: 近づける先を物体種類の別名表（木/樹木/ツリー、ベンチ、露店/屋台/売店）で解決し、任意種類間の approach に対応。表記揺れ表（露天→露店、近付け→近づけ）で正規化し、応答 `interpretation_notes` と画面に「表記揺れを補正」を表示。エラーコードを区別: `unsupported_operation`（未対応の操作）、`unsupported_reference`（未対応の参照物）、`reference_missing`、`target_unresolved`（動かす対象未指定→確認）、`target_not_found`、`reference_not_found`（参照物がシーンに無い）、`infeasible`。
- **Unity 表示**: 「このセッションの学習方式（候補選択に使用中・途中変更不可）」と「次に開始するセッション」の選択を分離。研究者パネルを「使用中の重み（候補選択に使用）」（太字）と「比較専用（候補選択には使わない）」（灰色）に分割。失敗・確認は分類ラベル付きで表示。提案時に「要求関係→学習対象になり得る特徴」を表示。
- config_version `mvp-2026-11-19-v3`。

## 確認結果
- Python: **68/68 OK**（追加 `tests/test_reported_issues.py` 15件）
  - 指摘2: (a) 根拠なし＋木へ近づける→更新なし（木陰Δ>0でも）、(b) 木陰が好き＋木へ近づける→採用時のみ更新・ev001 used・理由に `approach:bench->tree`、(c) 木陰が好き＋「少し右へ」「少し左へ」→更新なし、判定は direction_guard ではなく `unrelated`（左は木陰Δ>0、右はΔ<0 の両方で確認）、配置評価＋無関連の移動→更新なし、露店→木 は無関連、判定がイベントログと研究者パネルに出ること
  - 指摘3: 学習なしで比較用の重みが更新された状態でも、全提案の使用重みが0、かつ影の学習器を無効化した場合と**選ばれる候補が完全一致**。明示のみでも同様に一致
  - 指摘1: ベンチ→露店、露店→ベンチ、「木の近くへ動かして」、表記揺れ補正の表示、各エラーコードの区別、参照物がシーンに無い場合
- Unity PlayMode（Python 実サーバ, 複製プロジェクト）: **6/6 Passed**（追加 `PlazaReportedIssuesTest` 3件。既存1件はエラー表示を分類ラベルに変えたため、コード文字列ではなく `LastErrorCode` を検証するよう修正）。Editor スモーク PASS
- **未確認**: IMGUI 研究者パネル・ラベル表示の見た目と手動操作（カメラ画像に写らない）

## 再確認の操作手順
1. 8765 のサーバ（11/19 13:38 起動、PID 3048）は修正前のコード。**停止して起動し直す**: `cd python-backend && python3 run_server.py`。ヘルス表示で `mock-rule-v2` / `mvp-2026-11-19-v3` を確認（`curl -s localhost:8765/health`）。
2. Unity Editor で Play（スクリプトは再コンパイルされる）。
3. 指摘2(a): 「次に開始するセッション」で「明示のみ」→「セッション開始」→ 中央のベンチをクリック →「このベンチを木へ近づけて」→送信→採用。パネル「使用中の重み」がすべて +0.0000、「直近の学習」に「使用根拠: なし」「関連する有効根拠なし」。
4. 指摘2(b): Play し直し、明示のみで開始 →「木陰が好き」送信（版 r0、使用中の重み0）→ 中央のベンチ選択 →「このベンチを木へ近づけて」→ プレビュー中は使用中の重み0 → 採用で 木陰近接度 +0.0837、「ev001 shade_proximity → used: 要求関係 approach:bench->tree ↔ shade_proximity」。
5. 指摘2(c): Play し直し、明示のみで開始 →「木陰が好き」→ 中央のベンチ選択 →「少し左へ動かして」→採用。特徴値で木陰近接度が増えていても、使用中の重みは0、「ev001 shade_proximity → unrelated: 要求関係 move_direction の対応特徴は [なし]…」。灰色の比較専用「分離なし」だけが動く。「少し右へ」でも同じ。
6. 指摘3: Play し直し、「学習なし」で開始 →「木陰が好き」→ 中央のベンチ「このベンチを木へ近づけて」→採用。上段「このセッションの学習方式: 学習なし」、使用中の重みは0、比較専用（灰色）の2方式だけ更新。右上のベンチを選び「このベンチを動かして」→ ゴーストは左へ2m（13,7）。「使用重み=no_update」表示。
7. 指摘1: 中央のベンチを選び「露天へ近づけて」→ 露店へ近づく案と「表記揺れを補正: 露天→露店」。「噴水へ近づけて」→［未対応の参照物］。「持ち上げて」→［未対応の操作］。選択を外して（空所をクリック）「露店へ近づけて」→［対象を特定できない］。露店を選んで「ベンチへ近づけて」→ 露店がベンチへ近づく案。
