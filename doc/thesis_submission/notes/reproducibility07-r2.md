# 第7稿修正版2　本文と原記録の対応

2026年12月23日。印刷ページに8を足すと通読用・報告書付きのPDF上の順番になる。短いパスは [pref_weights](../../research/spatial_consensus/step2_v2/pref_weights/) を起点とする。採点値は保存済みのものを照合した。研究コード、モデル、配置探索、実験の再実行は行っていない。

[今回の照合値59件](inputs-draft07-r2.sha256) はリポジトリ直下からのパス。[07-r1の出典記録](reproducibility07-r1.md) の生成設定、プロンプト、資料の分離、再計算の監視範囲を引き継ぐ。[前稿からの変更](changes-draft07-r2.diff) と [査読対応](review07-r2.md) を併読できる。以下のリンクは提出用作業ディレクトリの notes/ から開く。

## どの入力を固定したか

| 本文 | 照合した資料と判定 |
|---|---|
| pp.2、7–10、48 | [復元の予備検討](../../research/spatial_consensus/step1_v1/results_2026-12-04.md) は既知の図から規則で作った関係の粗さと自由度を扱う。後の編集案の座標は配置データから得る。[初期対話集計](../../research/spatial_consensus/step2_v2/stage_b/report/tables.md) のFHは全8対話で初案、RGは初案4・第2案2。回答欄の受容と私的条件の充足が必要。後のA・B・Eと比較しない。 |
| pp.12–16、20–22 | [重みの仮説](../../../python-backend/plaza_backend/consensus_w/weights.py)、[増加目標の判定](../../../python-backend/plaza_backend/consensus_w3/select3.py#L64)、[目標の未達数と選択順](../../../python-backend/plaza_backend/consensus_w5/select5.py#L35)、[対話時の操作目標](../../../python-backend/plaza_backend/consensus_w6/pipeline6.py#L147)、[人工履歴](../../../python-backend/plaza_backend/consensus_w19/pipeline19.py)。増設後の総数を指定する操作目標では台数は一致、席数は以上。候補の優先順位、効用の頭打ち、受容の必要条件は別。 |
| pp.17–18、21–26 | [境南の尺度](../../research/spatial_consensus/step2_v2/pref_weights/v11/runs/pw-v11-20261219a/pubenv/env_definition.json) で総席数30、木の近く69。L字型はともに24。履歴5の効用に木の近くの席は含まれない。屋根下の席の下限は支援側が補った1席と評価用の3席。G3・G4の私的条件は別実験。 |
| pp.23–24、30–31、梗概i・iii | v5 の `iprime3/runs/pw-i3-20261215a/evaluator_only/score_by_call.json` の new50、rep、evidence_score.acceptable。別解を含め期待と一致したのは主評価50/50、確認47/50。同じ発話の反復であり、更新後の状態の一致数とも区別する。 |
| pp.23–24、31 | v17 の `protocol/evaluator_only/diag17_expected.json` と `runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json` を発話IDで対応付ける。解釈（L1）は検証38/46、開発12/14。変換後の記録（L2）は生成必須40/42、禁止のみ18/18。disclosures に模擬変換の参照がある6件は D15-43・45・46・47・48・49。重複を除いて6/6、他は34/36。未達は D15-20・40。実応答取得前の固定と独立した人手評価を区別する。 |

## 比較結果と解釈

**表6.2–6.4、図6.1、pp.32–34、46、49、梗概ii・iv**　[発話別記録](../../research/spatial_consensus/step2_v2/pref_weights/v6/supp_v5/evaluator_only/supp_rows.json) で主評価 rep=1 の36発話を対象とし、focus.status=stated の14発話について paths.llm の各方式の reference_wishes を確認した。delta は直前案との差。重点の増加、相手の全項目が非減少、さらに本人の残りも非減少という順に条件を加える。

| 話者と重点 | 発話数 | Aで選んだ案 | B・Eで選んだ案 | 判定の根拠 |
|---|---:|---|---|---|
| PAの総席数 | 6 | 9席 | 12席 | 直前6席。PBのイベント面積は直前比でAが＋19.25 m²、B・Eが−19.75 m²。Aとの差は−39 m²。PAの南側の芝生は全方式で−0.75 m²。 |
| PBの東の木の近くの席 | 2 | 9席 | 9席 | 直前3席。B・EではAに比べPBのイベント面積が39 m²減り、PAの総席数が3席増えた。PAの芝生は全方式で直前より減った。 |
| PAの南の芝生 | 6 | −0.75 m² | −0.75 m² | 重点自体が改善しない。 |

本人の重点改善は各8/14、相手全項目も維持はAだけ6/14でB・Eは各0/14、本人の残りまで維持は各0/14。選択の差8/36は同じ二案間の差。人数や異なる広場の数ではない。

**pp.34–35、38–39、46**　[3項目の直接指定](../../research/spatial_consensus/step2_v2/pref_weights/v7/runs/pw-v7-20261216a/diag39/diag39_rows_main_3items.json) の D1 と D2 の rows で各27条件。B_vs_E_alone_differs が各2、B_vs_E_shared_differs が各0。[感度分析](../../research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md) は元の近似でA–Bが8/36、B–Eが0/36、厳密最大で順に0/36、8/36。共通入力21発話と再計算15発話を分ける。後者のうち比較のない P16a は重みの丸め差。表6.8右端は人工履歴36表×三方式で各方式内の最上位群を比較した延べ数。

**表6.5–6.7、図6.2、pp.35–38、46–47、49、梗概ii・iv**　[人工履歴の保存先](../../research/spatial_consensus/step2_v2/pref_weights/v19/runs/pw-v19-20261221a/evaluator_only/confirm/) にある以下の明細を照合した。[発話と比較条件](../../../python-backend/analysis/spatial_step2_pw_v19_cf.py) も参照。

- `v4d_agg_detail.json` の cells を集合別に読み、comparisons_applied、weights、pairs の A_vs_B と B_vs_E を照合。各集合で同じ6履歴×3巡。第0巡の全6組と履歴1の第1・2巡で比較は空。重みが異なるA–Bの10組全てで strict_pair_reversals が正、layer 内では基本7・拡張8。最上位群と第一候補が変わるのは履歴5第1巡だけ。B–Eの第一候補は常に一致。
- `v4b_opportunity_detail.json` の by_cell と上記 cells の outcome を対応付けた。各集合・各方式で36人時点から重点特定15、改善可能13、相手の既充足維持も可能11、選択で両立8。新規達成3、既達成からの追加改善5。相手が下限を割らない範囲での低下は許す。事後の双方同時改善は二人で1時点。両方の重点を特定できた5時点で同時改善可能なのは履歴5第1巡のみ。基本1案・拡張2案、いずれも未選択。
- `tables/C5_temp_persist_CS{0,1}_round1.json.xz` と base_values、chosen_values。図の基本集合の屋根とベンチ（FB_K_T5+RF_G034）は中央芝生441 m²を保ち、屋根下0→3席、総数6→9席。西側新植は0本のまま。拡張集合だけの別案は中央439.5 m²なので、441 m²の記述は図の案に限定した。Aが選んだのは西側2本。B・Eは西側1本と中央芝生727.5 m²。p.46ではBの効用増分を共通の基準案から示した。二人の重みが同時に変わる。
- pp.25–26は07-r1の記述を維持。監視範囲が異なる3組9表と9組27表については [前稿の再現性資料](reproducibility07-r1.md) に記録済み。保存ハッシュ、注釈本文を与えない再計算、感度分析、改善・維持の評価は別の確認である。

## 対話における判断と提示の範囲

**pp.27–29、39–44、47–49**　[旧R2](../../research/spatial_consensus/step2_v2/pref_weights/v6/r2/runs/pw-r2-20261215b/) の evaluator_only 以下と各対話の state.json を照合した。

- `utterance_rows.json` で初発6＋応答120。事後AIの priority_evidence は間接4・明示2、comparisons_extracted は全件空。G3の初発3件と反復2BのG4の第5・6・9案への応答の計6発話。特定物体の操作保留12発話と同じ集合ではない。本文の第5案の抜粋は操作の優先を示す。
- `score_by_dialogue.json` と [結果書](../../research/spatial_consensus/step2_v2/pref_weights/v6/results_v6_2026-12-15.md) §5。抽出失敗3を除く117反応で事後AIの受容92、実行時38、見逃し54。最終案の双方受容は事後5/6、自動終了0/6。個人の反応、対話、同じ履歴での60巡は別の単位。反復1Aの support/rounds/round0・1・2 では12席が初発では操作目標に入らず、次の二回で目標となる。目標達成は効用の頭打ちを意味しない。
- 反復2Bの第2案への G4-k02、G3-k02 は移動要求と条件付き増設。第2・3案の bench#3 はともに (2.0, 0.9)。第3案で増えたのは #4・#5。第2案の最大のまとまりは3席。[既存候補](../../research/spatial_consensus/step2_v2/pref_weights/v11/runs/pw-v11-20261219a/p002/p002_summary.json) と [拡張候補](../../research/spatial_consensus/step2_v2/pref_weights/v11/runs/pw-v11-20261219a/expand/expand_summary.json) の check_counts で三条件の同時達成は0、2、27件。第5案から9席のまとまりを保つ例と、第2案から6席のまとまりを新たに作る例を区別した。ともに事後の未提示案。
