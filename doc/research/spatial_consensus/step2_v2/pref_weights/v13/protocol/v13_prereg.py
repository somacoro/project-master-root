"""pw-dev-v13（前半）の条件書（計算の前に保存する）。再実行しても既存の条件書は上書きしない。後半の条件は、後半の開始時に別のファイル（prereg_v13_second_half.json）で足す。"""
import json, hashlib, datetime
from pathlib import Path
P = Path("/Users/coro/project-master-root/doc/research/spatial_consensus/step2_v2/pref_weights/v13/protocol")
out = P / "prereg_v13_first_half.json"
d = {
 "version": "pw-v13-prereg-first-half-v1", "saved_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "run_id": "pw-v13-20261220a",
 "status": "計算の前に保存（開発診断用の暫定仕様。正式採用ではない）。実装（consensus_w13）を書く前に保存した",
 "scope": "前半: 空間表現・編集権限・追加物体・候補生成の開発と無送信の局所診断。新規の研究 API 0 回・0 米ドル。実LLM 対話・本比較・外部送信・コミット・プッシュはしない。PLAZA_API_DISABLED=1。U10 を維持する。"
          "後半（新規項目の解釈・重み更新、FH の終了判定、比較実行処理、全役割の偽通信、費用試算、修論への本格的な反映）には進まない",
 "request": "protocol/request_pw_v13_first_half_2026-12-20.md", "start_state": "protocol/start_state_pw_v13.json",
 "kinds": {"reproduction": "旧版と同じ条件で保存値・旧版の関数の値を再現する回帰", "seen_example": "既存結果を見た開発例（v12 の保存例、r2B など。確認用に数えない）", "artificial": "新規の人工対照（機構の動作確認。人工の配置・人工の公開設定）",
           "enumeration": "公開環境の候補の全列挙（数の記録）", "posthoc": "条件書の保存後に足した・直した条件（protocol/posthoc_additions_v13.json に理由と、その時点で見ていた結果とともに分ける）"},
 "unchanged": ["ベイズ更新の尤度・仮説空間・順位重み E・人物間の集約・選択の鍵・同点規則（今回は選択を計算しない）", "公開条件・情報境界 U10", "v12 以前のコード・run・条件書・採点値・台帳", "採用済みの研究方針（v13 の規則・設定は未採用の開発設定）"],
 "not_used": ["班の図・説明 JSON の座標や配置（設計要件の確認にだけ読む。支援側の入力・置き場・初期希望・重み・評価のフィードバックに入れない）", "本比較用のペルソナ・発話・評価結果による置き場・閾値・生成規則の調整", "特定の班案・折衷案・過去の正解配置の事前登録"],
 "resume_rule": "作業単位ごとに runs/<run>/progress.json に、状態（todo・running・implemented・done・failed・held）・版の鍵（consensus_w13 と依存・分析コード・条件書のハッシュ）・変更ファイル・実行コマンド・出力・判定できたこと・未確認事項・再開位置・後半への引継ぎを記録する。"
                "出力を再利用するのは、版の鍵・環境の鍵（env_key13）・候補集合ハッシュ・評価定義のハッシュが全て一致する時だけ。確定済みの出力は上書きせず、計算し直した時は別の名前で保存する",
 "researcher_settings": {
   "from_v12_unchanged": {"planting": {"slot_grid_m": 2.0, "margin_m": 1.0, "min_dist_existing_tree_m": 4.0, "min_dist_entry_m": 3.0, "min_dist_bench_slot_m": 1.5, "dedupe_m": 2.0, "max_new_trees": 3, "near_planted_dist_m": 3.5, "canopy_radius_m_shade_proxy": 3.0},
                          "table": {"dims_m": [1.2, 0.8], "offset_m": 1.6, "facing_angle_deg": 35.0, "facing_dist_m": [1.2, 2.2], "spot_min_benches": 2, "spot_min_seats": 6, "max_tables": 3},
                          "paving": {"variants": ["none", "south_path", "toilet_surround", "center_plaza", "center_ns", "center_ew"], "strip_w_m": 3.0, "plaza_side_m": 14.0, "toilet_margin_m": 2.0, "overlap_with_lawn": "違反"},
                          "route": {"width_m": 1.5, "center_core_r_m": 3.0, "entry_reach_m": 2.0, "loop_band_m": 4.0}, "permission": {"normal_max_edits": 2}},
   "new_in_v13": {
     "slots_from_fixed_env": "木・机・向かい合うベンチ・屋根・ステージの置き場は、基準の公開環境（固定の範囲『中央』の矩形、除外する用途、既存の木、出入口、基準のベンチの置き場 35）だけから作る。"
                             "候補集合 CS1 で足した芝生の形・ベンチの置き場からは作らない（v12 の build_e12 は渡された spec の形の候補から作るので、CS1 の spec に当てると置き場が変わる）。"
                             "基準の環境では v12 の E12 と同じ置き場（木 25・机 11・向かい合うベンチ 11）になることを回帰で確かめる",
     "provenance": {"origin": "物体 ID が公開の初期配置にあれば initial、なければ added。位置が初期配置と同じなら in_place、違えば moved（移植）", "id_ledger": "ID は種類ごとの接頭辞＋通し番号。初期配置と、提示済みの全ての案に現れた ID を使用済みとし、撤去された ID を再び発行しない。保存・再開では提示済みの案から作り直し、保存した台帳と照合する",
                    "identity": "物理配置の鍵に、由来で区別する種類（木）の（位置・由来・初期 ID）と、名指しの対象の位置を足す。『既存木を撤去＋同じ置き場に新植』と『既存木をその置き場へ移植』は別の配置として残す"},
     "tree_policy": {"preserve_all": "境南の基本設定。既存の木は移動・撤去できない。新植だけ（上限 3 本）", "transplant_listed": "人工の別設定。列挙した既存木だけ、木の置き場への移植と撤去を許す。列挙は『敷地の中心に最も近い既存木 2 本』という規則で決める（実際の移植可能性・費用とは無関係の研究上の仮定）",
                     "quota": "新植の上限は added の木の本数に掛ける。移植は上限を使わない。既存木の撤去で上限は増えない", "classes": ["existing_in_place", "transplanted", "planted"],
                     "near_seats": "利用可能なベンチの席を、既存木（その場）・移植した木・新植の木・いずれかの木の近く（3.5 m 以内）で別々に数える。一つの項目の中で同じベンチを二度数えない。項目の間の重なり（例: rest_seats と seats_near_planted）は数として報告する"},
     "roof": {"model": "固定寸法の仮設屋根。上から見た被覆 5.0 × 5.0 m の正方形と、四隅の支柱（0.2 × 0.2 m。中心は被覆の角から 0.25 m 内側）。屋根と支柱は一つの物体・一つの編集", "max_roofs": 2,
              "ground": "地上の占有は支柱だけ。支柱は他の物体と重なれない（overlap）。支柱はベンチの正面の余地を塞ぐと、そのベンチは利用不可（front_blocked_by）。支柱は通路・イベント面積の障害物（余白は既存の obstacle_clearance_m）",
              "allowed_under": ["bench", "table"], "rules": {"roof_over_tree": "被覆が、木（既存・新植）の中心から 2.0 m の円と交われば違反", "roof_overlap_roof": "被覆どうしが交われば違反", "roof_over_disallowed": "被覆が、下に置けない種類（木・ステージ・屋根）の外形と交われば違反",
                                                            "roof_on_lawn": "被覆が今の芝生の領域と交われば違反", "outside_site／on_excluded": "被覆が敷地の外に出る、または除外する用途（敷地の外・施設）と交われば違反"},
              "cover_rule": "ベンチ・机が『被覆されている』＝外形の四隅と中心が、同じ一つの屋根の被覆の矩形の中（境界を含む。誤差 1e-6）。被覆率の閾値は使わない（全体が入る時だけ）。席の判定位置はベンチの外形（正面の余地は含めない）",
              "measures": ["roof_count（範囲は屋根の中心）", "roof_cover_m2（被覆の和集合の面積。格子）", "covered_seats（被覆された利用可能なベンチの席。ベンチごとに一度）", "covered_tables", "covered_social_spots（机と、その机に向かう利用可能なベンチ 2 台以上・6 席以上が被覆されている交流の場）", "covered_social_seats"],
              "slots": {"roof_table": "机の置き場の中心", "roof_bench": "基準のベンチの置き場の中心", "roof_grid": "5 m の格子（被覆が敷地内）", "static_filter": "被覆が敷地内、除外する用途と交わらない、既存木の 2.0 m の円と交わらない", "dedupe_m": 2.0, "priority": ["roof_table", "roof_bench", "roof_grid"]},
              "limits": "日射・実際の木陰・温熱環境・構造安全・設営の可否は見ない"},
     "stage": {"model": "固定寸法 6.0（幅）× 4.0（奥行き）m の矩形。向き yaw（正面はベンチと同じ局所 +z）。地上を占有する（障害物）", "max_stages": 1, "rules": {"stage_on_lawn": "外形が今の芝生の領域と交われば違反", "屋根の下": "置けない（roof_over_disallowed）", "overlap・outside_site・on_excluded": "外形で判定"},
               "central_use_space": "イベントに使える面（既存の定義。障害物と余白を除く）に幅 event_min_width_m（6 m）の正方形の開口を通した後の、敷地の中心のセルを含む 4 近傍の連結成分。中心のセルが使えなければ空（理由を返す）。関係のない別の空き領域は含めない",
               "link": "ステージの正面の帯（幅＝ステージの幅、奥行き 2.0 m）のセルのうち 0.8 以上が中央の利用空間に入っていれば『正面から中央につながる』", "front_depth_m": 2.0, "link_min_ratio": 0.8,
               "measures": ["stage_count（範囲はステージの中心）", "stage_center_link（正面から中央につながるステージの数）", "stage_front_ratio（診断）", "central_use_m2（中央の利用空間の面積）"],
               "slots": {"rule": "固定の範囲『中央』の矩形の各辺（北・東・南・西）の外側。ステージの正面の縁が矩形の辺から 0.5 m 外。辺に沿って 3.0 m 間隔", "yaw": ["in（中央向き）", "out（敷地の外向き。同じ外形）"], "static_filter": "外形が敷地内、除外する用途と交わらない、既存木と重ならない"},
               "limits": "催事の運営・観客収容・音響・視線は見ない"},
     "setup_space": {"definition": "範囲の中に、所定の寸法の矩形（軸に平行。縦横の入替えも可）が収まる位置があるか。面は、イベントに使える面から通路・植栽・除外する用途・障害物（余白 obstacle_clearance_m）を除いたもの", "unit_m": [3.0, 3.0], "ground": {"default": "not_lawn（芝生の上は数えない）", "alternative": "any"},
                     "measures": ["setup_units（重ならない矩形を、南西から順に詰めた時の数。最大数の下限）", "setup_fit（1 以上）", "setup_free_m2（同じ面の単純な空き面積。対照用）"],
                     "limits": "テント・屋台・車両そのものの配置、運転・旋回、搬入の経路は見ない。物体を実際に設置する希望とは別の項目"},
     "route": {"reach": "中央への到達＝幅 w の通れる面の一つの連結成分の中に、相異なる出入口 2 つ以上と、敷地の中心の半径 3 m の円のセルがある（v12 は別々の成分の出入口を合算していた。直す）",
               "through": "中央の通過＝中央の円を通れない面として除いた時に、(a) 相異なる出入口 a・b が別々の連結成分に分かれ、どちらも円に接する（円を通る以外に a と b をつなぐ道がない）、または (b) 同じ成分の中で、円に接するセル（入口）のうち中心から見た角度が 90° 以上離れた 2 点が、相異なる出入口につながる。"
                          "枝状の行き止まりが円に届くだけの時は、入口が狭い角度にまとまるので通過としない。円を越えた先が行き止まりの時は、先の成分に出入口がないので通過としない",
               "through_min_angle_deg": 90.0, "surfaces": ["normal（通れる面。芝生は通れない）", "paved（舗装の面だけ）"], "claim": "判定するのは到達と、上の定義の通過だけ。円より大きい袋状の広場（入口が一つ）は通過と判定され得る。経路の長さ・見通し・人の流れは見ない"},
     "lawn_paving": {"reference": "境南 1 班 × 5 班（中央の芝生、まとまった舗装面、幅のある動線）。440 m² は既存の人工条件で、1 班の資料の最低条件にしない",
                     "step1": "E13 の基準（芝生の形 5 × 舗装の形 6 の 30 通り。物体は初期配置）を全列挙し、芝生の面積・舗装のまとまった面積・舗装の面での到達と通過・通常の面での到達と通過・違反を表にする",
                     "step2": "v11 の生成規則の芝生の形（CS1。46 形）を足して同じ表を作る", "decision_rule": "step1・2 のどちらにも『芝生 > 0 かつ 舗装の面での中央の通過』または『芝生 > 0 かつ 中央の範囲の舗装のまとまった面積 > 0』がなければ候補不足とし、その時だけ小さな拡張（固定の範囲『中央』の矩形に、v11 の芝生と同じ規則＝辺 13・21・27 m、寄せ W・C・E で置いた舗装の矩形）を診断用に足す。任意形状の分割・統合はしない"},
     "items": {"hi_fixed": {"roof_count": 2, "covered_seats": 30, "covered_tables": 3, "covered_social_spots": 3, "covered_social_seats": 30, "stage_count": 1, "stage_center_link": 1, "setup_units": 6, "seats_near_existing": 30, "seats_near_any_tree": 30, "trees_preserved": "初期の本数",
                            "route_center_reach": 1, "route_center_through": 1, "route_center_reach_paved": 1, "route_center_through_paved": 1},
               "note": "尺度は研究者の固定設定（座席は既存と同じ 30＝ベンチ上限 10 台 × 3 席、屋根・机・ステージは上限数）。項目の重み・解釈は後半で扱う"}
   }},
 "units": {
   "H1-A_materials": {"kind": "reading", "content": "境南 1〜7 班の PNG と説明 JSON を読み、希望を『現行で扱える／代理評価が要る／未対応』に分ける。原図・説明 JSON・研究者の仮定・公開発話・重要度や必須条件を区別する", "output": "方法・結果書の表"},
   "H1-B_registry_permissions": {"kind": "artificial と reproduction", "checks": [
       "種類ごとに 登録・初期配置にあるか・追加・移動・撤去・個体別の制限・寸法と形・上限・置き場・希望として記録できるか・測定できるか・候補を作れるか を一つの表から引ける",
       "未登録（type_not_registered）・この環境で利用不可（type_unavailable_in_env）・権限外（op_not_permitted／instance_protected／instance_not_listed）・上限（count_limit）・候補不足（権限はあるが置き場・幾何で候補 0）を別の理由で返す",
       "初期配置にあっても追加できない種類、編集できなくても測定できる種類を扱える（人工の環境設定）", "候補生成の出力は全件が検証を通る。検証が拒否する編集は適用されない。FH 用の公開操作仕様は同じ規則の表から作られ、FH 形式の編集の検証は同じ関数を通る",
       "ID: 撤去した ID を再発行しない。保存・再開で台帳が一致する。既存木と新植木を由来で区別する", "環境・権限・寸法・評価規則を変えると env_key13 が変わり、古い候補・測定を評価器が拒否する",
       "回帰: 基準の環境で、v12 の E12 と同じ置き場になる。E12 互換の設定での列挙が v12 の enumerate12('E12') と同じ候補（編集・物理配置の鍵・特徴量）になる。P2 互換の設定が v12 の enumerate12('P2') と同じ候補になる"]},
   "H1-C_routes": {"kind": "artificial と seen_example", "checks": ["人工の格子: 分断（別々の成分に出入口があり、中央の円が両方に接する）で、v12 は到達あり・v13 は到達なし", "接続（同じ成分）で到達あり", "枝状の行き止まりが中央に届く: 到達あり・通過なし", "中央を横切る帯: 到達あり・通過あり（a）",
                                                                 "中央を含む開けた面: 到達あり・通過あり（b）", "舗装の面だけの判定でも同じ区別", "v12 の保存例（W5 の D-pave の各巡の選択案、E12 の舗装の形 6 通り）を新旧の定義で数え直し、違いを表にする"],
                   "expected": "v12 の保存例で判定が変わるかは計算の前には分からない。変わった例は旧値と新値を並べて残す（v12 の保存値は書き換えない）"},
   "H1-D_trees": {"kind": "artificial", "checks": ["既存木のそば・新植のそば・いずれかのそばの席を別々に数え、同じベンチを一項目で二度数えない", "rest_seats（既存の項目。全ての木）と seats_near_planted の重なりを数で示す", "preserve_all: 既存木の移動・撤去は拒否（instance_protected）。新植は 3 本まで、4 本目は count_limit",
                                                  "transplant_listed: 列挙した木だけ移植・撤去できる。列挙外は拒否。移植は新植の上限を使わない", "保存の希望（特定の木をその場に残す）の測定: その場にある・移植された・撤去された を区別", "移植の前後で、近くの席が元の位置では減り、移植先では増える（人工の配置）"]},
   "H1-E_lawn_paving": {"kind": "enumeration と seen_example", "content": "researcher_settings.new_in_v13.lawn_paving の step1・step2 と decision_rule", "v12_reference": "D-pave/base の第 2 案（舗装の東西の帯で舗装動線は可、芝生 0、舗装広場の満足度 0）"},
   "H1-F_roof": {"kind": "artificial", "checks": ["屋根の下に利用可能席がある／屋根と席が別の場所にある を被覆の測定で区別", "支柱がベンチの正面を塞ぐと利用不可（席は被覆に数えない）", "屋根を撤去した後は被覆 0", "屋根どうし・木・ステージ・芝生との規則の違反を返す", "複数の屋根で同じ席を二度数えない",
                                                 "通常の幾何処理（参照実装）・高速処理（記憶つき）・候補評価（評価器）・FH 形式の編集の検証で、違反・利用可能性・被覆の判定が全件一致する（基準環境の列挙の全候補）"]},
   "H1-G_stage": {"kind": "artificial", "checks": ["北側にあるだけ（外向き）と、正面から中央の利用空間につながる（中央向き）を区別", "正面と中央の間を障害物で分断すると、つながらない", "中央のセルが使えない（芝生が通れない面の設定ではなく、イベント面の定義で使えない）時の理由", "占有でイベント面積が減る・通路の接続が変わるかを数で記録"]},
   "H1-H_setup": {"kind": "artificial", "checks": ["同じ空き面積でも、所定の寸法が収まる配置と収まらない配置を区別", "範囲（東など）で切った判定", "芝生を数える／数えないの違い", "物体の設置の希望とは別の項目として記録"]},
   "H1-I_generation_compute": {"kind": "enumeration", "content": "E13 の基準環境で通常 2 編集を全列挙し、単独の操作数（類ごと）・組合せ数・適用不能・権限外・幾何違反（種類ごと）・重複除去・候補数・物理配置数・打ち切り・処理時間・メモリの最大を記録する。基準状態は 初期配置 と 人工の途中状態（ベンチ 4 台）",
                               "cs0_cs1": "共通候補（編集の内容が同じ）の物理配置の鍵・特徴量・測定値・範囲・尺度が CS0 と CS1 で一致する。v12 の build_e12 を CS1 の spec に当てた時の置き場の違いも記録する", "typed": "型を限った複数編集は、機構の診断（H1-J の到達性）にだけ使う。一般の 3 編集は列挙しない",
                               "sampling": "全列挙を基準にする。抽出はしない（v12 の W10 だけで抽出の妥当性が確かめられたとは扱わない）"},
   "H1-J_roof_social": {"kind": "artificial", "content": "2 班 × 3 班を参考にした人工例。屋根・机・向かい合うベンチ 2 台を新設する時、通常 2 編集の一巡で作れる配置と、複数巡（各巡 2 編集以下）で到達できる配置を分ける。初期配置からの最小の巡数を数える",
                        "distinguish": "屋根と交流の場が別の場所で個別に成立することと、同じ机・席が被覆されていることを、対象 ID と幾何から区別する", "no_bonus": "屋根の下の交流の場に特別な効用・加点は与えない（測定量を別に持つだけ）"},
   "H1-K_verification": {"kind": "reproduction", "content": "単体テスト（v13 の新規）と旧版の回帰（v12・v11・v10 のテスト）を分けて保存。U10 の検査（v13 のコードが理想図・私的条件・評価側の出力を読まない）。開始時の記録との照合（旧コード・保存物・台帳・利用者の変更の不変）"}},
 "handoff_to_second_half": ["項目 ID・測定量・単位・尺度・適用範囲（measures13.ITEMS13）", "編集操作と権限（permissions13.public_op_spec）", "保存形式（候補: ops・state・physical_key・identity_key・env_key、台帳: id_ledger）", "評価器の接続（Evaluator13.value・s_of）", "FH の公開操作仕様（fhops13）"],
}
if out.exists():
    print("prereg exists (kept)")
else:
    s = json.dumps(d, ensure_ascii=False, indent=1)
    out.write_text(s, encoding="utf-8")
    (P / "prereg_v13_first_half.sha256").write_text(hashlib.sha256(s.encode()).hexdigest() + "  prereg_v13_first_half.json\n", encoding="utf-8")
    print("prereg written", hashlib.sha256(s.encode()).hexdigest())
