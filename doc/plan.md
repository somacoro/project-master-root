# 実装方針とチェックリスト

> **2026-12-04以降の現行計画**: [共有配置形成の全体計画](research/spatial_consensus/research_plan.md)と[現在地](research/spatial_consensus/README.md)を優先する。12/7画像経路、12/16共有・調整と小規模比較の一周を目標とする。以下の「最新」「次」等は旧研究の日付付き記録であり、本文は保存する。

> **2026-12-02 の状態**: 現在の研究目的・期限・実装状況・確定／暫定／未決は [14](14_current_status_2026-12-02.md) を優先する。以下の日付付きの記述は当時の記録。 2026-12-02 後半の再開点は末尾。

## 最新の再開点（2026-11-28）

利用者は、訂正系列から得た距離の受容証拠を対象・課題範囲と結び付け、後続提案への適合と誤転用の抑制を検証する方針を承認した。入口は[13](13_distance_preference_handoff_2026-11-28.md)、詳細は[新仕様](research/distance_preference_spec_2026-11-28.md)と[新評価計画](research/distance_preference_eval_2026-11-28.md)。**今回は文書更新のみ。新方式は未実装・未検証。**

- 完了済みの出発点: 旧D1構造化120試行・自然言語30試行・D2の60対話、v12のUnity手動1〜19。新方式の結果ではない。
- 次: 旧コード・結果の再現経路を保持 → 提示案への距離証拠と要求系列 → 適用範囲・撤回と再構成 → 固定・数理比較 → 自然言語・Unity接続 → 独立評価の準備。
- 第一案を主軸、第三案を基盤とする。第二案の候補影響による質問、理由のない反復操作だけの学習、6特徴・全操作は同時に完成させない。
- 普通の採用は距離受容ではない。新方式は未採用案への明示的距離評価も証拠にできる。旧「採用時だけ更新」を新方式へ流用しない。
- 新しいAPI予算は未承認。閉じた残額を流用せず、`PLAZA_API_DISABLED=1`で実装・無料検証を進める。実通信前に具体的な規模・見積り・上限をまとめる。
- 人の比較実験への移行は、非人間実験の結果と事前の判定に基づいて判断する。人の実験資料の準備だけで完了とはしない。

以下は各日付時点の実装・実験の履歴。旧「今回」「次回」「未実装」「未実行」は、その日付の記録として読む。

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

---

# 2026-11-19 セッション4: 学習方式の評価と限界の整理

## 実装
- 解釈器 `mock-rule-v3`（config `mvp-2026-11-19-v4`）
  - 「〜から離して／遠ざけて」= `retreat:<対象>-><参照>`（中心距離を1.0〜6.0m増やす。少し=0.5〜1.5m）。`retreat:bench->tree` ↔ 木陰近接度。
  - 「木から離れて座る方が好き」等: 好みの語句に反転語（離れ／遠い方／遠く）があれば極性を反転（木陰近接度 −1）。**近似**: 特徴は2.5mで最大で、距離の遠近と一致しない。
  - 「一時的」「今日は」「今だけ」「しばらく」「とりあえず」は**未解釈**として応答・画面に明示（処理は通常どおり）。
  - 「中央を空けて／中央から外して／中央から離して」= `clear_center:<種類>` ↔ 中央余白度。**達成判定は対象footprintが中央評価領域（x[5,15]×z[2.5,7.5]）と重ならないこと**。移動方向や特徴値では判定しない。既に領域外なら `already_satisfied`。
- 学習入力に対象の最寄り樹木までの距離（採用前後）を記録。
- 比較ランナー `python3 -m plaza_backend.experiment` → `doc/experiments/learner_comparison/`（CSV・SVG・README）。

## 確認
- Python: **78/78 OK**（追加 `tests/test_retreat_center.py` 10件: 好み変更の極性、離す操作の距離条件、guard on で一時的離脱を除外、明言後の離す操作で減少、未解釈語の明示、中央を空けての領域判定・既に達成・関連学習・方向だけでは無関連、ランナー出力と主要な判定）
- Unity PlayMode（実サーバ v4、複製プロジェクト）: **6/6 Passed**、Editor スモーク PASS。新しい操作（離す・中央を空けて）の Unity 上の手動確認・PlayMode テストは**未実施**（Python 側のみ確認）。

## 比較結果と方式の限界
[experiments/learner_comparison/README.md](experiments/learner_comparison/README.md) を参照。要点:
- 明示のみは、好みなしの局所編集・付随変化で誤学習しない一方、関連編集が無いと保存した好みを学習できない（S3, S8）。
- 「一時的に離す」と「黙って好みが変わった」は同じ記録になり、どの方式も区別できない。区別できるのは利用者が好みの変更を明言した場合だけ。「一時的」という語は未解釈。
- 好み変更を明言しても、1回の反対操作は以前の加算を打ち消すだけで、重みは負にならない（Δfが対称なため）。
- 木陰近接度は2.5mで最大のため、近い配置（1.5m）では離すと増え、近づけると減る。guard off はこの場合に根拠と逆向きの誤学習をする。guard on は除外するが、その場合は学習しない。
- 理想ラベルは人手の仮定。後続提案（B）・人の評価は含まない。

## 再現手順
```
cd python-backend
python3 -m unittest discover -s tests -t .
python3 -m plaza_backend.experiment          # doc/experiments/learner_comparison を再生成
```
Unity での確認（サーバ再起動が必要。8765 の既存プロセスは旧コード）:
1. `python3 run_server.py` を起動し直し、`curl -s localhost:8765/health` で `mock-rule-v3` を確認。
2. 明示のみで開始 →「木陰が好き」→ 中央のベンチ「このベンチを木へ近づけて」採用 →「このベンチを木から離して」採用 → 研究者パネルで ev001 が `excluded_by_direction_guard`、使用中の重みは維持。
3. 続けて「やっぱり木から離れて座る方が好き」→ ev002（木陰 −）active、ev001 superseded → もう一度「このベンチを木から離して」採用 → ev002 used、重み減少。
4. 新しいセッションで「中央の余白が好き」→ 中央のベンチ「このベンチで中央を空けて」採用 → 中央余白度の重みが増加、ev001 used（要求関係 clear_center:bench）。
5. 「今日は一時的に木から離して」→ 状態欄に「未解釈の語」。

## 次に行う作業
- 上記 Unity 手順の手動確認と、離す・中央を空けての PlayMode テスト追加。
- 「一時的」等の扱い（記録のみ／学習除外）の仕様を利用者と決める。
- 好み変更の明言時に重みをどう扱うか（打ち消しのみで良いか、明言自体で置換するか）を決める。
- 木陰近接度の非単調性に対し、関係（距離）と特徴を分けた学習対象の検討。
- B評価（学習した重みでの後続提案）を同じシナリオで追加。


---

# 2026-11-21 研究設計の整理（方式は変更なし）
- 研究設計メモ: [research_design_memo_2026-11-21.md](research_design_memo_2026-11-21.md)（問題の再現、学習対象の整理、対策案の比較と推奨、関連研究、指導教員への確認事項）
- 再現データ: [research/repro_2026-11-21/](research/repro_2026-11-21/)（`cd python-backend && python3 analysis/repro_learning_issues.py` で再生成。分析専用スクリプトで方式は変更しない）
- 要点: direction_guard による往復での重み増幅（R1: 同じ配置へ戻る3往復で w が4倍）と、一時的要求との非区別（R2）、2.5m最大の特徴による「近づけても Δf=0」「近すぎからの戻しで重み増加」（R3）を再現。重要度と望ましい距離の混同は一部再現、利用者の意図は未観測。
- 推奨（承認前）: 案A（関連episodeの Δf を根拠ごとに符号付き累積し、guard を正味に適用）。望ましい距離の推定（案B）は限界・将来課題。学習対象を変える実装は承認後に行う。
- 既存の方式・設定・実験結果（experiments/learner_comparison）は変更していない。


---

# 2026-11-21 案A（explicit_net_delta）の実装と比較（暫定研究計画として進行）
- 仕様と事前登録（実装・比較の前に記述）: [research/net_delta_spec_and_prereg_2026-11-21.md](research/net_delta_spec_and_prereg_2026-11-21.md)
- 比較結果: [experiments/net_delta_comparison/README.md](experiments/net_delta_comparison/README.md)
- 研究設計メモ（事実／仮説／確認事項を区別、関連研究3本の本文確認）: [research_design_memo_2026-11-21.md](research_design_memo_2026-11-21.md)

## 実装
- `python-backend/plaza_backend/learners.py`: `ExplicitNetDelta`（`explicit_net_delta`）。学習器共通の入口 `step(weights, inp, state)` を追加（状態を持たない既存方式は state を素通し。既存の更新式は不変）。
- `session.py`: 学習器の状態を preference_state に保存。`replay` は状態つきで再生。
- config `mvp-2026-11-21-v5`: `available` に explicit_net_delta を追加（既定 id は explicit_retained_delta のまま）。比較用の影の学習器としても常に計算される。
- Unity: 学習方式の選択に「明示・正味(案A)」を追加、例文に「このベンチを木から離して」。
- 分析: `python-backend/analysis/compare_net_delta.py`（事前登録の判定を自動計算）。

## 確認
- Python 89/89、Unity PlayMode 7/7（案Aの往復デモ: 使用中 0.0837、比較専用の既定 0.1674）、Editor スモーク PASS。
- 事前登録: P1・P2・N1・N2・N3 PASS、N4 FAIL（一時的離脱を含む1往復で案Aが学習なしと同じ後続提案になる5件）。基準は変更していない。

## 解決した問題 / 残った問題
- 解決（この記録・設定で確認）: 同じ配置へ戻る往復による重みの増幅。
- 残った問題: 一時的離脱と好み変化の区別、近すぎる位置からの訂正（望ましい距離）、好み変更時に旧根拠の寄与が残ること、木陰近接度の非単調性。往復の過大計上は今回の条件では後続提案を変えなかった。
- 未決（教授相談事項）: 案Bの扱い、利用者実験、新規性の範囲、主方式をどれにするか。

## Unity での確認手順（手動、未実施）
1. `cd python-backend && python3 run_server.py`（8765 の旧プロセスは停止してから。`curl -s localhost:8765/health` で `mvp-2026-11-21-v5`）。
2. Play →「次に開始するセッションの学習方式」で「明示・正味(案A)」→ セッション開始。
3. 中央のベンチを選択 →「木陰が好き」→「このベンチを木へ近づけて」採用 →「このベンチを木から離して」採用 →「このベンチを木へ近づけて」採用。
4. 研究者パネル: 使用中の重み（木陰近接度）は1回目の採用後と同じ +0.0837、灰色の比較専用「明示のみ」は +0.1674。直近の学習に `accumulated: S=…` が表示される。


---

# 2026-11-21 研究目的の検証に向けた一巡（段階1〜6）
実験計画・各段階の記録: [experiment_plan_2026-11-21.md](experiment_plan_2026-11-21.md)（このファイルが段階ごとの再開点）

| 段階 | 状態 | 記録 |
|---|---|---|
| 1 現在地と範囲 | 完了 | 実験範囲＝2特徴・移動のみ。初期仕様（6特徴・回転/追加/削除）との差を明記 |
| 2 自然言語編集と訂正 | 完了 | プレビュー基準の訂正、撤回、混合発話の区別、曖昧配置要求（mock-rule-v4, config v6） |
| 3 3条件の共通候補比較 | 完了（履歴LLMは偽transport・モックのみ） | selectors.py、candidate_set_id、失敗系 |
| 4 自動比較 | 完了（履歴LLM not_run） | [experiments/b_comparison](experiments/b_comparison/README.md)、事前登録 [research/b_comparison_prereg_2026-11-21.md](research/b_comparison_prereg_2026-11-21.md) |
| 5 Unity 一巡 | 完了（自動）・手動未 | 条件選択、リセット、利用者モード、PlayMode 9/9 |
| 6 予備実験の準備 | 準備完了・未実施 | [pilot/README.md](pilot/README.md) |

## Unity 起動・デモ手順（手動確認は未実施）
1. 8765 の既存サーバ（11/21 08:14 起動、config v4 の旧コード）を停止し、`cd python-backend && python3 run_server.py`。`curl -s localhost:8765/health` で `mvp-2026-11-21-v6`。
   - 履歴LLMの画面経路だけ確認する場合: `python3 run_server.py --config config/test_history_mock.json`（先頭候補を返すモック。評価に使わない）。
2. Editor で PlazaMVP を Play。研究者モードで条件（好み利用なし／履歴LLM／明示的選好状態）を選び「初期配置に戻して新規セッション開始」。
3. 「木陰が好き」→ 中央のベンチを選択「このベンチを木へ近づけて」→ 採用 → 右上のベンチを選択「このベンチをいい感じに配置して」→ プレビュー →「もう少し木から離して」→「やっぱりやめて」または採用。
4. 条件を変えて 2〜3 を繰り返し、提案の違いを確認。研究者パネル: 使用中（明示的選好状態のみ）と比較専用の重み、根拠の判定と理由、候補集合ID。
5. 利用者モード: チェックを入れて開始すると研究者情報・条件名が隠れる。課題IDに T1〜T3 を入れると課題の配置とカードが表示される。


---

# 2026-11-21 人を必要としない比較実験（数理的模擬利用者・ペルソナLLM）
段階記録・再開点: [experiment_plan_llm_sim_2026-11-21.md](experiment_plan_llm_sim_2026-11-21.md)

| 段階 | 状態 | 主な結果 |
|---|---|---|
| 1 実API設定・費用管理 | 完了 | 3役割共通の台帳、呼び出し前の最悪値判定、.env は load_dotenv、temperature=0 は不可 |
| 2 実LLM解釈 | 完了 | gold test 20/22（Sol）。Unity からの接続確認（Luna）成功。共通処理の不具合3件を修正 |
| 3 履歴LLMの接続 | 完了 | 共通候補集合から3条件が選ぶ。失敗系テスト |
| 4 数理的模擬利用者 | 完了 | [experiments/b_llm_comparison](experiments/b_llm_comparison/)。明示 vs 好みなし のみ基準を満たす。履歴LLMは平均最良だが負け25% |
| 5 ペルソナ利用者 | 完了 | 分離・漏洩防止・停止条件のテスト7件 |
| 6 ペルソナ対話比較 | 完了（1セル1試行） | [experiments/persona_dialogue](experiments/persona_dialogue/README.md)。履歴LLMが両条件を基準で改善、明示は好みなしと同程度 |
| 7 整理 | 完了 | 再現手順 [unity_reproduction_2026-11-21.md](unity_reproduction_2026-11-21.md)、pilot 更新 |
推定費用 $5.35 / 上限 8ドル。Python 128/128、Unity PlayMode 9成功・1スキップ（実LLMテストは別実行で成功）。

---

# 2026-11-25 選好状態が形成されない原因の切り分けと改善（APIなし）
- 入口: [research/state_formation/README.md](research/state_formation/README.md)、仕様 [research/state_formation_spec_2026-11-25.md](research/state_formation_spec_2026-11-25.md)、次の計画 [research/eval_v2/plan_2026-11-25.md](research/eval_v2/plan_2026-11-25.md)
- 再開点: (1) ラベル案の人手確認 → (2) 承認後に `analysis/interp_dev_replay.py --run`（抽出の診断、約 $0.3）→ (3) 少数対話 → (4) 未見データで再比較。
- 実APIを止めて作業する: `export PLAZA_API_DISABLED=1`。テストは `python3 -m unittest discover -s tests`（`python-backend/test.py` は実APIに1回問い合わせるスクリプトでテストではない）。

## 2026-11-25 抽出診断A（実行済み）
Python 191/191（`python3 -m unittest discover -s tests -p "test_*.py"`）。診断A 86/86、$0.328。再開点: 境界例 [research/state_formation/boundary_examples_v1.md](research/state_formation/boundary_examples_v1.md) の確認 → B の承認（[research/eval_v2/plan_B_2026-11-25.md](research/eval_v2/plan_B_2026-11-25.md)）。

## 2026-11-25 抽出と保持範囲の改善（scope_v3）
Python 227/227、Unity PlayMode 9成功・1スキップ（実LLM）。実API $1.74（許可 $2.00）。結果 [research/scope_v3/README.md](research/scope_v3/README.md)、D の準備状況 [research/eval_v2/plan_D_2026-11-25.md](research/eval_v2/plan_D_2026-11-25.md)。再開点: 境界例の人手確認 → 例外 episode の候補選択の決定 → D の予算。

## 2026-11-26 本比較D の前の確認（APIなし）
Python 228/228、Unity PlayMode 12成功・1スキップ（実LLM）、手順の発話 28/28。入口 [research/pre_D/README.md](research/pre_D/README.md)、決定待ち [research/pre_D/decisions_needed.md](research/pre_D/decisions_needed.md)、手動確認 [unity_manual_check_2026-11-26.md](unity_manual_check_2026-11-26.md)、D計画 [research/eval_v2/plan_D_final_2026-11-26.md](research/eval_v2/plan_D_final_2026-11-26.md)、実行マニフェスト [experiments/persona_dialogue/dev-C-manifest.md](experiments/persona_dialogue/dev-C-manifest.md)。

## 2026-11-26 v12（決定1=B, 2=A, 3=B, 4=A）
実装・無料検証・凍結まで。API 未使用。結果: research/scope_v4/README.md。次: 利用者の予算承認 → D1 → D2。

## 2026-11-26 v12 Unity手動確認の再試験結果

利用者から、Error Pauseを解除して再試験し、[Unity手動確認](unity_manual_check_2026-11-26.md) の1〜19すべてOKと報告された。通常操作14項目と通信断5項目を、利用者申告による確認済みとして記録。補足の `Curl error 52`、`state unknown`、`trial aborted: recover_failed` は故障注入時のログの種類と整合し、ログが残っていること自体を不合格とはしない。初回の記録・再試験の申告・補足ログは手順書に保持した。

コード・設定の変更、API利用、追加テストは行っていない。v12での実LLM確認、本比較Dの追加予算承認、D2のペルソナ本文確認は未完了のまま。次は予算承認後、凍結を照合してD1へ進む。

## 2026-11-26 本比較D1 構造化（実API、凍結 v12-bab1e4a13708）
120試行・履歴LLM 240回を完了（失敗0、$2.1024、許可 $3.00）。結果 [experiments/D/D1-structured-1/README.md](experiments/D/D1-structured-1/README.md)。直接・履歴LLM は「なし」より gap が小さく、差分はほとんど効かなかった。直接と履歴の差は S_corr と P3型の影響が大きい。D1 の結果から方式の優位は主張しない。予算の承認は閉じた（budget_D.json）。次: D1自然言語・D2 の予算承認、ペルソナ本文の確認。

## 2026-11-26 D1自然言語・抽出評価・D2 試行0（実API）
D1自然言語 30/30（$0.69）、抽出 gold 33 のうち下書きラベルと28一致（$0.15）、D2 60/60対話（$3.23、技術的失敗0）。Q6 の目的文だけを直し D2 用の凍結 v12D2-590d1f42d533 で実行（旧凍結は保持）。全体の整理と人の実験への提案: [research/D_results_2026-11-26.md](research/D_results_2026-11-26.md)。D2 では一般的な好みの記録が60対話で1件で、効いたのは課題方針と配置評価の経路だった。予算 7.00 のうち 4.11 を使用、残りは使わない。D2 の2回目・調整は未承認。

## 2026-11-28 距離選好研究への引き継ぎを更新

CLAUDE.mdとdocの入口・目的・要件・構成・契約・学習・対話・評価・進捗・決定記録を新方針へ接続した。新たな詳細は13、距離選好仕様、評価計画。旧資料は履歴・比較仕様として残し、採用時更新の旧規則と新しい明示評価による証拠更新を区別した。

この作業ではバックエンド・Unity・設定・旧実験・凍結・予算を変更していない。新方式の実装、関連テスト、無料比較、実API評価はまだ行っていない。Claude Codeへの現在の指示は[11](11_claude_code_start.md)を使用する。

## 2026-11-28 distance_evidence_v1（実装と無料の検証。実APIは未承認・未実行）
段階0〜5を実施。結果の入口 [research/distance_v1/README.md](research/distance_v1/README.md)。未見の数理比較（2,200系列、事前登録・凍結 dist-math-7983eff07e65）で H1（S−F 受容率 +0.39）と H2（不適切な場面で S−P +0.25、適切な場面で同等）を支持、H3（系列の区別、S−R 0.00）は不支持。範囲が伝わらない場面では S は持ち越さず、当てはまる証拠がない場面では固定区間 F の方が合うことがある。構造化・模擬利用者の結果であり、実LLM・ペルソナ・人での検証は未完了。次: ペルソナ本文と発話ラベルの人手確認 → [実API計画](research/distance_v1/api_plan_2026-11-28.md)（1試行 $9.50／2試行 $18.00 の上限案）の承認。

## 2026-12-01 v1.1 と実API本評価の準備（API なし）
統合修正（v1.1）、ペルソナ評価ランナーの完成（偽の通信で確認、未承認では拒否）、数理結果の補足と交差依存の感度分析、新しい独立の数理評価（seed 505）、固定用の実API計画（[research/distance_v1/api_plan_2026-12-01.md](research/distance_v1/api_plan_2026-12-01.md)、上限案 1試行 $10.50／2試行 $19.50、未承認）。次: ペルソナ本文・課題文・発話ラベルの人手確認と予算の承認 → 凍結記録 → C0。

## 2026-12-02 実API前の評価手順の固定（API なし）
今回（段階1）: 課題2の開始配置を確認（seed 101、旧手順は開始が区間内 35〜36/40 で転用の効果と交絡）し、全条件共通の初期配置から始める手順へ改訂。最初の委任要求の固定、試行の採用規則・未実行の扱い、S 対 N の暫定基準・H／M との比較、R3 の整合、C0 検査と C1 の重大誤りを実装・文書化（[research/distance_v1/api_plan_2026-12-02.md](research/distance_v1/api_plan_2026-12-02.md)、上限案 2試行 $20.00／1試行 $11.00、未承認）。偽の通信の 72 対話で全経路を確認（評価対象外）。
未完了: 段階2（承認後の実LLM・ペルソナ評価と改善・再評価）、段階3＝研究全体の到達目標（人による比較実験）。次: 人の確認（ペルソナ v1.2・評価ラベル v1.2・発話ラベル・同定規則・基準値と試行数）→ 予算の承認 → 凍結 → C0。

## 再開点（2026-12-02 後半）
- 正本は [14](14_current_status_2026-12-02.md)。予算は未承認、人の確認は未完了。承認と確認がそろったら [api_plan_2026-12-02.md](research/distance_v1/api_plan_2026-12-02.md) §10 のコマンドで C0→C1→C2（→C3）を行う。確認対象は [human_check_packet_2026-12-02.md](research/distance_v1/human_check_packet_2026-12-02.md)。
- 今回の実装:
  - dist-persona-v3.1（5 対話連続の技術的失敗で停止）
  - dist-interp-diag-v3（欠測と出力失敗の区別、3値の判定）
  - dist-persona-report-v3（課題単位の採点、誤転用の2種）
  - dist-c0-check-v2（観測件数）
  - failure_diag.py（旧ログの診断）
  - make_check_packet.py
  - human_study_summary.py（人実験のログ集計、偽の記録で動作確認）
- 回帰確認: Python 全 358 件成功（[eval-rules-v31-check](research/distance_v1/eval-rules-v31-check/regression_log.txt)）。
- 次:
  - 承認後の C0〜C3。
  - C2 の記録で next_change §2 の門を判定する。
  - 12/8 報告（[presentations](presentations/2026-12-08_progress.md)）。
  - 執筆（[thesis_draft](thesis_draft/README.md)）。
  - 人実験 v2 の手続き（[human_study_v2](human_study_v2/README.md)）。
