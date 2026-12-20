"""pw-dev-v12 の条件書（計算の前に保存する）。再実行しても既存の条件書は上書きしない。"""
import json, hashlib, datetime
from pathlib import Path
P = Path("/Users/coro/project-master-root/doc/research/spatial_consensus/step2_v2/pref_weights/v12/protocol")
out = P / "prereg_v12.json"
INT_C = {"unit": True, "level": True, "maintain": True, "meaning_rule": True, "meaning_eval": True, "unmet_count": "dedup", "suff_map": "matched", "dedup": "named_id", "move": "relation", "op_priority": "edits", "cond_wish": "on"}
FT = dict(INT_C, fulltext_fill=True, priority_source="full_text", meaning_source="full_text")
d = {
 "version": "pw-v12-prereg-v1", "saved_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "run_id": "pw-v12-20261220a",
 "status": "計算の前に保存（開発診断用の暫定仕様。正式採用ではない）",
 "scope": "新規の研究 API 0 回・0 米ドル。実LLM 対話・本比較・外部送信・コミット・プッシュはしない。PLAZA_API_DISABLED=1。U10 を維持する",
 "request": "protocol/request_pw_v12_2026-12-20.md", "start_state": "protocol/start_state_pw_v12.json",
 "kinds": {"reproduction": "旧版と同じ条件で保存値を再現する確認", "recheck": "v11 の保存値の限定再照合（原記録とは別の事後確認）", "posthoc": "結果を知っている保存記録（r2B）の上の開発診断。確認用の入力にしない",
           "artificial": "人工対照（機構の動作確認）。模擬の抽出出力・人工の発話・人工のイベント", "future": "設計だけ（今回は実施しない）"},
 "unchanged": ["ベイズ更新の尤度（Luce）と仮説空間（正の 0.1 刻みの格子）・順位重み E の定義", "人物間の集約（F＝平均＋smoothmax、M＝1e-4×編集数）", "選択の鍵（幾何違反、未達数、round(F+M,9)、編集数、同点規則 tie-public-change-v1）",
               "公開条件・情報境界 U10", "v11 以前のコード・run・条件書・採点値・台帳"],
 "resume_rule": "作業単位ごとに runs/<run>/progress.json に状態（running・done・failed・held）・版の鍵（実装・依存・分析コード・設定）・入力と候補集合の識別情報・評価定義のハッシュ・出力・再開コマンド・時間を記録する。"
                "出力を再利用するのは、版の鍵・候補集合ハッシュ・評価定義のハッシュが全て一致する時だけ。確定済みの出力は保持し、再計算は別の名前で保存する。条件書の保存後に足した条件は protocol/posthoc_additions_v12.json に理由と、その時点で見ていた結果とともに分ける",
 "researcher_settings": {
   "from_v11": {"path_width_m": 1.5, "loop_band_m": 4.0, "entry_reach_m": 2.0, "cluster_dist_m": 3.5, "cluster_min_seats": 6, "edge_theta_m": 1.5, "lawn_generated_sizes_m": [13, 21, 27], "lawn_anchors": ["W", "C", "E"]},
   "new_in_v12": {
     "planting": {"tree_footprint_diameter_m": 1.0, "canopy_radius_m_for_shade_proxy": 3.0, "slot_grid_m": 2.0, "margin_from_site_edge_m": 1.0, "min_dist_existing_tree_m": 4.0, "min_dist_entry_m": 3.0,
                  "min_dist_bench_slot_m": 1.5, "dedupe_m": 2.0, "exclude": "固定の範囲『中央』の矩形の内側、除外する用途（敷地の外・施設）", "max_new_trees_total": 3, "near_planted_dist_m": 3.5,
                  "basis": "木の外形は既存の木と同じ。木どうしの離れは樹冠の半径 2 m の 2 倍。近さの距離は既存の『木の近く』3.5 m と同じ。中央を除くのは、芝生とイベントの面を保つ公開環境の区分による。班の図の位置は使わない"},
     "table": {"dims_m": [1.2, 0.8], "offset_from_bench_m": 1.6, "facing_angle_deg": 35, "facing_dist_m": [1.2, 2.2], "spot_min_benches": 2, "spot_min_seats": 6, "max_tables": 3,
               "basis": "ベンチの正面の余地（中心から 1.0 m）の外に机の縁（1.6−0.4＝1.2 m）がくる距離。向かい合う 2 台（6 席）を交流の場の最小とする"},
     "paving": {"variants": ["none", "south_path", "toilet_surround", "center_plaza", "center_ns", "center_ew"], "strip_width_m": 3.0, "plaza_side_m": 14.0, "toilet_margin_m": 2.0,
                "overlap_with_lawn": "違反（paving_lawn_overlap）。舗装を置くには芝生の形の変更が要る", "surface": "paved（領域の surface 欄）",
                "basis": "出入口・トイレの領域・固定の範囲『中央』・敷地の中心から作る。班の図の形は使わない"},
     "route": {"center_core_radius_m": 3.0, "definition_connect": "出入口の組が幅 w の通れる面で同じ連結成分", "definition_through_center": "相異なる 2 つの出入口と、敷地の中心の半径 3 m の円が同じ連結成分にある",
               "definition_paved_through_center": "同じ判定を舗装の面（と出入口の近く 2 m）だけで行う", "definition_loop": "芝生の外側 4 m の帯を幅 w で一周できる（v11 と同じ）"},
     "permission": {"normal_max_edits": 2, "typed_exceptions": {"T3_move_add_add": ["move_object(named)", "add_object(bench)", "add_object(bench)"], "T3_variant_move_add": ["set_region_variant", "move_object(named)", "add_object(bench)"]},
                    "rule": "生成器と検証の両方で同じ permission を使う。named は公開の記録の移動の依頼の対象 ID（開発例の bench#3 を固定しない）"},
     "fh": {"output_schema": "fh-edit-v12: {status: proposed|no_change|no_agreement, ops: [共通の編集操作（置き場 ID・形の名前・物体 ID で指定）], reason}", "free_coordinates": "使えない（置き場の ID で指定）",
            "attempts_per_round": 2, "edit_invalid": "再試行しない。その巡は配置なしの提示＋公開の注記（段階B と同じ）", "technical_failure": "試行が尽きたら、その対話を technical_failure で終える"},
     "weights_hypothesis_check": {"grid_K": "1〜10 は件数と計算時間を測る（11 以上は件数 0 を確認するだけで列挙しない）", "rank_K": "1〜9"}
   }},
 "W1_v11_recheck": {"kind": "recheck", "tasks": ["RES-06", "RES-11", "IMP-05"],
   "a_flags_cs0": {"target": "v11 p002/flags_cs0.json（impl_sha e7c3d8e8fef72b7f）", "recompute_with": "v11 の最終コア（616969952ec97f00）と最終の分析関数 cand_flags", "set": "r2B・P002・名指し bench#3・5,479 件（a0994e5864b09735）＋基準案",
                   "columns": ["loop_clear", "n_connected", "connect_status", "loop_status"], "also": "保存表の共通 9 列と ID・順序、基準案の通路の値（n_connected 10、loop_clear false、幅 1.5）",
                   "derived": {"moved_and_loop": 62, "closer_and_loop": 22, "relation_and_loop": 0}, "output": "v12 の run の recheck/（v11 の run と manifest は上書きしない）"},
   "b_tradeoff": {"definition_opposite": "候補の対 (i,j) で s_a(i)>s_a(j)+1e-9 かつ s_b(i)<s_b(j)−1e-9 となるものが 1 組以上ある", "definition_joint_max": "両項目の満足度の最大を同時に取る候補が 1 件以上ある",
                  "targets": ["r2B P005 INT-C（v11 U6 と同じ条件）の未達最小 150 件の明細", "r2B P002 INT-C の未達最小 21 件", "L 字型 D1・D2 の各証拠の組（未達最小の全件）"],
                  "check_ids": ["P006_04359", "P006_06818", "P006_00090"], "columns": ["cand_id", "ops", "lawn_area", "seats", "seats_south", "cluster_south", "event_area", "s（十分性適用後）", "unmet_each・dedup", "U（人物別）", "F", "M", "total", "rank"]},
   "c_snet": "保存出力から、S-net の G3 の推定効用（まとまり: 既存 1.0・拡張 1.0、線形: 既存 0.5・拡張 0.4）、両立候補の有無、選択案を表にする。不一致がある時だけ原因を調べる"},
 "W2_records": {"kind": "artificial と reproduction", "tasks": ["IMP-02", "IMP-03", "IMP-04", "RES-05", "RES-06"],
   "profiles": {"v10_INT-C": INT_C, "v11_X1": FT, "v11_S-act": dict(FT, add_place="action"), "v11_S-cond": dict(FT, add_place="action_cond"), "v11_S-net": dict(FT, add_place="net"),
                "int12_base": dict(FT, add_place="cond_or_hold", cond_valid="this_turn_explicit", cond_record=True, surface_bind=True, expire_removed=True, path="diag", object_items=True)},
   "checks": ["プロファイル v10・v11 が保存値（P002 の 5 条件×まとまり、v10 INT-C の 4 時点）を再現する", "「移すなら」の対象を特定できない追加の依頼は、cond_or_hold で保留になり、無条件の追加要求として数えない（v11 action_cond では無条件になる）",
              "条件付きの希望と移動先は、既定で述べた巡だけ。『今後も』『ずっと』など明示の継続の語があれば、撤回・置き換え・対象の移動・撤去まで", "until_moved: 対象が動いて元の位置に戻っても、削除・再追加しても、再び有効にならない（v11 は戻った時に再び有効になる）",
              "保存と再開: 提示済みの案ごとに、その時点の候補集合の設定（CS0・CS1）を対応付け、後で足した置き場・形を過去の巡の再計算に使わない（v11 の CS1@2 は round0・1 を CS1 で再計算した）",
              "新しい対象・範囲・項目（木の新植の希望、北の席）の追加と撤回を人工の 4 巡で通す", "撤回に依存する記録だけが失効し、独立に成立した希望は残る（v11 の連動の確認を再利用）"]},
 "W3_permissions": {"kind": "artificial と reproduction", "tasks": ["IMP-03", "IMP-04", "IMP-05", "RES-06", "RES-07"],
   "profiles": {"P2": "通常の 2 編集（ベンチの追加・移動・撤去、芝生の形の切替）", "P2+T3mva": "P2 ＋ 対象の移動＋増設 2", "P2+T3vma": "P2 ＋ 芝生の形＋対象の移動＋増設", "E12": "P2 ＋ 木の新植・机の追加・舗装の形の切替（W5）"},
   "checks": ["v11 の候補集合（CS0 5,479、A 18,964、B 13,057、L 11,495、形の変更＋移動＋増設 42,780）が、対応する permission の検証を全件通る", "permission 外の組合せ（型にない 3 編集、木の撤去・移動、上限超過）を検証が拒否する",
              "生成器の出力は全件が検証を通る", "名指しの対象は公開の記録から決まる（P002 で bench#3、記録がなければ型を限った編集は作らない）", "置き場・形・新しい種類を足しても、固定の範囲『中央』と尺度が変わらない"]},
 "W4_composite": {"kind": "posthoc", "tasks": ["IMP-04", "IMP-05", "RES-06", "RES-11"],
   "generation": {"type": "芝生の形 1＋対象の移動 1＋増設 1", "shapes": "v11 と同じ新規 46 形（wide_probe を除く）", "slots": "既存 35", "base": "P002（形の候補を持たせた写し）", "expected": {"n_enumerated": 45632, "n_valid": 42780, "n_physical": 21390}},
   "conditions_each_and_joint": ["G4: 中央の芝生 440 m² 以上（記録された最低水準。lawn_area@R_lawn_c）", "対象の移動", "参照案の芝生の西縁への接近", "候補の芝生の西縁の関係", "形の変更だけによる接近（記録のみ）",
                                 "G3: 南側に 1 台以上追加", "南側の席数の純増", "南側の 6 席以上のまとまり（研究者設定の代理評価）", "全域 12 席以上", "周回（幅 1.5）", "出入口 10 組の接続（幅 1.5）", "接続の基準案との比較"],
   "selection": {"pools": {"composite_only": "形の変更＋移動＋増設（＋基準案）", "all": "CS0 ∪ L（2 編集）∪ 形の変更＋移動＋増設"}, "conditions": ["X0", "S-act", "S-net", "int12_base"], "seat_eval": ["gather", "linear"],
                 "path_variant": "S-act＋path=count（周回を対象の移動の依頼の達成に数える診断）", "record": ["候補数・物理配置数", "各条件・同時達成の数", "最上位・選択・順位", "未達数と内訳", "人物別の満足度・推定効用", "編集費用・同点"]},
   "distinguish": ["原発話", "保持された希望", "研究者設定の代理評価", "採点に使う条件"], "note": "保存履歴を使う開発診断。新しい対話や独立した有効性評価ではない"},
 "W5_objects": {"kind": "artificial", "tasks": ["IMP-04", "IMP-06", "RES-06"],
   "objects": {"tree_planting": "木の新植（既存木の保全、置き場、干渉、近くの座席）。既存木の近さで新植の達成としない。日陰は近接の代理で限界を明記", "table_spot": "机と向かい合うベンチ 2 台以上（6 席以上）の交流の場。机の数・席数と区別",
               "paving_route": "舗装の形の切替（芝生との重なりは違反）。舗装の利用可能面積、出入口の接続・中央を通る動線・周回を区別。芝生を小さくして下地を露出することと区別"},
   "chain": ["公開発話（模擬の抽出出力 v12 の項目）", "人物別記録", "候補生成（permission E12）", "幾何判定", "評価", "選択", "次巡への引継ぎ", "保存と再開"], "environment": "R2 の公開環境に、新しい種類と置き場・舗装の形を足した E12（固定の範囲・尺度は R2 のまま）",
   "group_reading": "doc/ideal_image/sakaiminami の PNG と説明 JSON は、物体の種類と評価の設計のために開発担当が読む。支援側に渡さない。人工の発話は短い一般的な文で、資料の文を写さない"},
 "W6_utterances_weights": {"kind": "artificial", "tasks": ["RES-05", "RES-06", "IMP-02", "IMP-03"],
   "contrasts": ["芝生を削ってまで席を増やさなくていい（間接的な比較／操作の条件／十分性の複数解釈。保留）", "もう座る場所は十分だと思う（十分性）", "さっきも言ったけど、ここのベンチを移してほしい（再要求。対象が未確定なら確認。反復で重みを上げない）",
                 "この配置なら、その部分は譲ってもいい（条件付き譲歩。範囲が未確定なら保留）", "席より芝生の広さを優先してほしい（明示の比較・継続）", "今回は席より芝生を優先してほしい（今回だけの比較。継続の重みに入れない）",
                 "木・机・舗装の新しい項目の希望（v12 の項目）"],
   "routes": ["①構造化結果", "②根拠部分", "③原発話全文", "④人工"], "weights": ["項目の追加・撤回・再追加での重みの再計算と比較証拠の再適用", "同じ希望の重複", "未言及の希望の維持"],
   "hypotheses": "grid（正の 0.1 刻み）の仮説数 C(9,K−1) と列挙回数 9^(K−1)、K≥11 で仮説 0。順位 E は K! の並び。仮説・尤度は変えない"},
 "W7_unmet_utility": {"kind": "posthoc と reproduction", "tasks": ["RES-07", "RES-11", "IMP-05"], "open_items": ["O-pw57"],
   "examples": ["L 字型 2 項目（v7 の統制診断）", "r2B P002・P005（INT-C と int12_base）"], "items": ["希望ごとの区分（未達数・効用・両方・保留／対象外／判定不能／未対応）", "交換関係（逆方向の対・同時最大）", "頭打ち", "絞り込み", "証拠と重み",
   "本人単独の順位と共有順位", "編集費用と同点"], "note": "診断項目を必要条件や確認用場面の除外条件にしない。人工の重みと到達した重みを分ける"},
 "W8_fh": {"kind": "artificial", "tasks": ["RES-07", "IMP-01", "IMP-02", "IMP-05"],
   "input": "公開の発話・提案・反応・現在の配置・公開環境（敷地・出入口・目印・物体・領域と形の候補・置き場・編集できる操作と上限）。人物別の効用・重み・事後分布・内部記録・候補の順位は渡さない",
   "output": "fh-edit-v12（共通の編集操作を直接組み合わせる。置き場 ID で指定。自由座標なし）", "validation": "permission の検証 → apply_edits → 幾何違反", "mock_cases": ["有効な提案", "上限超過", "型にない操作（木の撤去）", "置き場外の座標", "存在しない ID", "重なり", "JSON 不正→再試行", "出力なし→技術失敗", "no_change"],
   "checks": ["入力の作成と境界（禁止キー・私的条件の文字列 0）", "出力の検証と適用", "次巡への引継ぎ", "保存と再開（保存した出力から再生し、応答関数を呼ばない）", "U10"], "not_done": "実 API・性能評価"},
 "W9_integration_design": {"kind": "artificial と future", "tasks": ["RES-06", "RES-07", "RES-11", "IMP-05"],
   "run": "人工の複数巡の固定履歴（v11 U7 と同じ発話）で、CS0・CS1 × A・B・E の 6 条件と FH（模擬）を同じ履歴・同じ基準配置・同じ独立評価で通す（経路の確認。方式の比較ではない）",
   "independent_evaluation": "評価側の希望の一覧（開発担当が人工の人物について先に書く）で、本人の重点希望の改善と他者の既充足の維持を判定する",
   "design": "統制比較・FH 対 B・自然対話の最小案と推奨案、反復と費用の見積り（台帳の過去の実績から）"},
 "W10_compute": {"kind": "measurement", "items": ["候補数・物理配置数", "生成・幾何・採点・集約の時間", "重み仮説の数と時間", "保存容量・キャッシュ・復元時間", "上限と打ち切り"],
   "sampling_check": "形の変更＋移動＋増設の候補で、無作為 10%・25% の抽出（種 0〜4）と全列挙で、同時達成の候補と選択が失われる割合を比べる"},
 "U10": "支援側の入力実体、人物別記録、生成・評価・選択、保存・復元、キャッシュ、FH の公開入力と模擬出力に、私的条件・理想図が入らないことを確かめる。Git の追跡対象・除外規則と manifest を照合する",
 "cost": {"api_calls": 0, "usd": 0.0}
}
if out.exists():
    print("prereg exists (kept)", out.read_text(encoding="utf-8")[:80])
else:
    s = json.dumps(d, ensure_ascii=False, indent=1)
    out.write_text(s, encoding="utf-8")
    h = hashlib.sha256(out.read_bytes()).hexdigest()
    (P / "prereg_v12.sha256").write_text(h + "  prereg_v12.json\n", encoding="utf-8")
    print("saved", h)
