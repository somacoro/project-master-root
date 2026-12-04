# 12/8 報告・助教への事前相談の資料一式（2026-12-04、資料整理側の受け渡し）

**作業の範囲**
- 構成案 [../2026-12-08_restructure_brief.md](../2026-12-08_restructure_brief.md) に沿って、本編 12 枚・付録 30 枚の原稿、全実験の台帳、図表を、保存結果から作った。
- 新しい研究 API・実LLM の解釈・選択・ペルソナの生成・再実験は行っていない。
- 台帳・凍結・モデル・候補・状態形成の規則・評価区間・許容誤差は変えていない（開始時と終了時のハッシュが一致、111 ファイル）。
- コミット・プッシュ、人の募集・実験の開始、他者への連絡、ライブのスライドの編集・公開・共有はしていない。

## 1. 編集側へ渡すファイル
| ファイル | 内容 |
|---|---|
| [manuscript_main.md](manuscript_main.md) | 本編 M01〜M12 の確定原稿。主張・画面の本文・図・条件帯・出典・発表メモ。末尾に旧原稿から更新した 4 つの表現 |
| [manuscript_appendix.md](manuscript_appendix.md) | 付録 A01〜A30 の確定原稿 |
| [figures/](figures/) | fig01〜fig10 の SVG（編集用）・PNG（閲覧用）、`data/*.json`（図の値と出典）、`make_figures.py`、[figure_sources.md](figures/figure_sources.md) |
| [ledger/experiment_ledger.csv](ledger/experiment_ledger.csv)・`.json` | 全実験の台帳（E01〜E28、1 行＝1 実験群） |
| [ledger/technical_checks.csv](ledger/technical_checks.csv) | 技術確認の台帳（T01〜T11） |
| [ledger/experiment_index.md](ledger/experiment_index.md) | 発表者向けの短い索引。台帳の生成スクリプトは `ledger/build_ledger.py` |
| [mapping/v35_to_new.md](mapping/v35_to_new.md)・`.csv` | ライブの旧 21 ページ → 新しい M・A の意味上の対応と、編集の要点 |
| [verification/verification_report.md](verification/verification_report.md) | 数値の照合（69 項目すべて一致）。`verify_numbers.py` で再実行できる |
| [unconfirmed.md](unconfirmed.md) | 未保存・未確認の事項、構成案から直した値 |
| `../2026-12-08_materials.zip` | 上の一式の ZIP（別の環境へ添付する用）。構成案・編集側の指示文・資料整理側の指示文（`../2026-12-08_*.md`）も同じ相対位置で含む |

**図とページの対応**

| ページ | 図 |
|---|---|
| M04 | fig01 |
| M05・A29 | fig02 |
| M07 | fig03 |
| M08 | fig04 |
| M09 | fig05 |
| M10 | fig06 |
| A01 | fig07 |
| A28 | fig08 |
| A27 | fig09 |
| A26 | fig10 |

- M02 の模式図は概念図なので、編集側で作る。

## 2. 数値の照合の結果（要約）
- 図表・原稿の主な値を、図に使った report.json とは別に、元の記録から独立に計算し直して突き合わせた。
  - 元の記録: selections.jsonl・台帳 api_ledger.jsonl・保存した payload・meta/report。
  - 結果: 69 項目すべて一致。
- **長系列。**
  - 区間内 F 12・R 4・C 10（/12）。C 対 R の改善 6 は L1・E1、L1・E2、L2・E1 の 3 時点 × 2。C 対 F の悪化 2 は L3・E3 の 1 時点 × 2。
  - 入力の合計 C は F 比 −29.0%。30% 以上は 4/8 時点。その内訳は、メモリありで成功が 2（R も成功）、null 1、C 失敗 1。
  - メモリの実増分 428〜594 トークン（null 2）。restrictions_visible は全 8 時点 0。
  - 評価時点の選択費用 C は F 比 −27.9%。
- **短系列。** C v2 26/28、旧 F 28/28・旧 R 2/28、F の時期差 14/14 で同じ。
- **台帳。** 第 2 段階は 164 送信・$1.511558（解釈のタイムアウト 1、再試行で成功）。台帳全体は 7,951 送信・$59.746660・出力 1,011,227。
- **実験台帳。** 保存記録から計算できる値を照合した（送信数・費用・履歴の範囲・数理の n など）。
- **構成案からの訂正。** A09 の未見の発話を 42 → 43 にした。

## 3. 未保存・未確認（詳細は [unconfirmed.md](unconfirmed.md)）
- 初期 B・45 対話・scope-v3 対話 C の実送信の履歴長は未保存。設定の上限（30）と利用者役のターンだけを書いた。
- Unity の人による手動確認、human_checks、請求額・キャッシュの実際の割引率は未確認。
- ライブのスライドの描画・発表者ノート欄は未確認（HTML と deck.json だけを取得）。

## 4. 助教に確認してほしい 3 点（M12）
1. **中心の主張。** 選好の証拠の意味・適用条件を管理し、短い入力で後続の判断を回復したことと、その限界を、修論の柱にできるか。
2. **残す比較。**
   - F／R／C と数理のアブレーションを中心にするか。
   - 同じ事実の自然言語メモリ、同じトークン予算の直近履歴は、今回の主張に必須か。
3. **人の実験（約 10 名 × 20 分）。**
   - 本人の短期的な希望を伝えた後の委任・反映感・訂正／確認の負担を確かめる予備比較に絞るか。
   - 何を確かめ、何を主張しないか。

- 人の実験は、中止とも準備完了とも決めていない。
- 追加実験・方式の変更・API の利用は始めていない。

## 5. 再現の手順（リポジトリの根から、API なし）
- 台帳: `python3 doc/presentations/2026-12-08_materials/ledger/build_ledger.py`
- 図: `/opt/miniconda3/envs/master-moc/bin/python doc/presentations/2026-12-08_materials/figures/make_figures.py`
- 照合: `python3 doc/presentations/2026-12-08_materials/verification/verify_numbers.py`
  - 開始時のハッシュ `verification/integrity_before.json` と比べ、`integrity_after.json` を書く。
