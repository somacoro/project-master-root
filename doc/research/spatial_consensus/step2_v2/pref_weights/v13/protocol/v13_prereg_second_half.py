"""pw-dev-v13（後半）の条件書（実装と計算の前に保存する）。再実行しても既存の条件書は上書きしない。前半の条件書 prereg_v13_first_half.json はそのまま残す。"""
import json, hashlib, datetime
from pathlib import Path
P = Path("/Users/coro/project-master-root/doc/research/spatial_consensus/step2_v2/pref_weights/v13/protocol")
out = P / "prereg_v13_second_half.json"
d = {
 "version": "pw-v13-prereg-second-half-v1", "saved_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "run_id": "pw-v13-20261220a",
 "status": "実装と計算の前に保存（開発診断用の暫定仕様。正式採用ではない）",
 "scope": "後半: 前半の空間表現・権限・追加物体を人物別選好処理へ接続し、本比較前の修正・統合確認・比較実行処理・独立評価・全役割の偽通信・費用と時間の見積もり・研究記録と修論への反映。"
          "新規の研究 API 0 回・0 米ドル。実LLM の抽出診断・対話・確認用の本比較・外部送信・コミット・プッシュはしない。課金の承認はない。既存の API 委任・過去の承認枠は使わない。PLAZA_API_DISABLED=1。U10 を維持する",
 "request": "protocol/request_pw_v13_second_half_2026-12-20.md", "start_state": ["protocol/start_state_pw_v13.json（旧版の照合）", "protocol/start_state_second_half.json（前半の原結果の照合）"],
 "kinds": {"reproduction": "旧版・前半の値の再現（回帰）", "seen_example": "既存結果を見た開発例（r2B、L字型、v12・v13 の開発例。確認用に数えない）", "artificial": "新規の人工対照（人工の発話・模擬の抽出出力・正しい意味を与えた人工イベント・模擬応答）",
           "integration": "統合経路（発話 → 解釈 → 記録 → 重み → 候補生成 → 採点 → 選択 → 次巡）での確認", "design": "設計のみ（実施しない）", "posthoc": "条件書の保存後の追加・変更（posthoc_additions_v13.json に後半の番号で足す）"},
 "unchanged": ["ベイズ更新の尤度（Luce）・仮説空間（正の 0.1 刻みの格子）・順位重み E の定義・人物間の集約（F＝平均＋smoothmax、M＝1e-4×編集数）・選択の鍵（幾何違反、未達数、round(F+M,9)、編集数、同点規則 tie-public-change-v1）",
               "公開条件・情報境界 U10", "v12 以前のコード・run・条件書・採点値・台帳、v13 前半の原結果（上書きしない。作り直しは *.rerunN.json）"],
 "efficiency_rule": "仮説の列挙・順位重み E の計算は、仮説の集合と値を変えない効率化だけを入れる（格子は辞書式の順に直接生成、E は部分集合の動的計画で線形拡大を数える）。旧版で計算できる条件（格子 K≤8、E K≤8）で、旧版の関数と値が一致することを確かめてから使う",
 "units": {
  "H2-1_regression_v12": {"kind": "reproduction", "content": "v12 の保存値と訂正・留保（W4 の 57・23 件、周回の算入は B・S-act・まとまりの診断、P005 の 150・205・79、W5 の近傍席・撤回・舗装、W6 の C1b・C5・仮説の上限、W8 の無効 6 件の誤終了、W9 の計画差・権限差・重点希望の未評価、U10 の仮の値、W10 の抽出は保存順位の診断）を保存値から読み直して表にする。一律の再計算はしない",
                          "expected": "保存値と結果書の記述が一致する。一致しない時は訂正の記録と照らして記す"},
  "H2-2_items_weights": {"kind": "artificial と integration", "contrasts": [["lawn_area", "surf_paved", "芝生を広げることと舗装広場の確保"], ["seats", "planted_trees", "増席と新植"], ["lawn_area", "social_spots", "芝生と机を囲んだ交流場所"],
                                                                         ["covered_seats", "event_area", "屋根の下の席とイベント空間"], ["stage_center_link", "event_area", "ステージと中央の空き"]],
                         "variants": ["明示の比較・継続（persistent）", "比較の向きの反転", "優先の表明なし（両方の希望だけ）", "数字を含まない自然な発話（原発話全文の規則）", "間接的な比較（Ａを削ってまでＢはいらない。保留）", "今回だけの優先（situational_priority）", "継続か不明（unknown。継続の重みに入れない）"],
                         "trace": ["原発話", "根拠部分", "構造化出力（模擬）", "イベント", "人物別記録", "有効な比較証拠", "事前分布（仮説数）", "事後分布", "期待重み", "候補ごとの満足度と効用", "配置選択"],
                         "separate": "項目の追加による再正規化（比較なしの期待重みの変化）と、比較証拠によるベイズ更新（比較ありとなしの差）を別の欄に記録する",
                         "expected": {"明示の比較・継続": "B の期待重みで preferred が over より大きい。E も同じ向き。A は等重み", "反転": "向きが逆になる", "表明なし": "B・E は等重み（再正規化だけ）", "今回だけ": "その巡の基準案の採点にだけ効き、次の巡の重みは等重みに戻る",
                                      "不明": "継続の重みに入れない（v12 と同じ）", "間接": "保留。重み・達成条件を変えない", "環境の全項目": "本人が表明した希望の項目だけが重みの対象。環境に登録された他の項目は入らない"},
                         "hypotheses": "希望の追加の時と採点の時に、K・格子の仮説数 C(9,K−1)・旧版の列挙回数 9^(K−1)・E の並び K!・動的計画の状態数 K·2^K を計算の前に記録する。K=10 は等重み 1 仮説、K≥11 は 0 仮説。0 仮説の人物は黙って外さず、適用不能として記録する"},
  "H2-3_meaning": {"kind": "artificial と integration", "cases": ["木を植えたい／植えたくない／今の木の本数で十分", "既存木を保存したい／移動したい／新しく植えたい", "屋根がほしい／屋根の下で座りたい", "ステージがほしい／中央広場と一体利用したい", "出店物を配置したい／置ける空間を確保したい",
                                                                   "今だけの依頼・継続希望・条件付き希望・譲歩", "撤回と依存する最低水準・比較証拠の失効（独立に成立した希望は残す）", "十分性の基準量と採点が同じ人物・項目・範囲・測定量", "単位・数量・複数範囲・未確定の対象を失わない",
                                                                   "C1b（芝生を削ってまで席を増やさなくていい）× 芝生の維持／減少 × 座席の増加／維持の 4 候補"],
                   "expected_from_spec": {"植えたくない": "負の向きの希望として記録し、正の希望・重みにしない。int13 の開発規則では新植 0 本以下の上限条件（未達数）", "今の木の本数で十分": "十分性（新植の本数の基準量 0）。重みにしない",
                                          "屋根がほしい": "roof_count", "屋根の下で座りたい": "covered_seats", "ステージがほしい": "stage_count", "中央広場と一体利用": "stage_center_link", "出店物を配置したい": "未登録の物体（type_not_registered）。他の項目に読み替えない",
                                          "置ける空間を確保したい": "setup_units", "C1b": "保留（間接的な比較・操作の条件・十分性の候補）。原発話全文の操作の優先の読みと重複して未達数・重みに入らない（int13 で直す。v12 では入った）"},
                   "note": "期待値は原発話と事前の仕様から決める（変換器の出力から作らない）。複数の妥当な解釈は、許容される下流の結果とともに記録する。模擬の抽出出力の成功を実LLM の抽出性能としない"},
  "H2-4_unsupported": {"kind": "artificial と integration", "taxonomy": ["interpret_technical_failure", "meaning_unresolved", "measure_undefined", "type_not_registered", "type_unavailable_in_env", "op_not_permitted", "candidate_shortage", "search_truncated", "not_selected_tradeoff"],
                       "expected": "原発話・根拠・人物・対象・場所・目的・未対応の理由を保持する。測定できる 0 と測定不能（None）を区別する。実行できない希望を他の物体や全域のベンチ追加に読み替えない"},
  "H2-5_fh": {"kind": "artificial（模擬応答）", "cases": ["v12 の無効編集 6 件（回帰。v12 は 6 件とも誤終了、v13 は終了しない）", "有効な現状維持（no_change）への全員の受容で終了", "旧案への受容", "条件付き受容", "保留", "受容と変更要求の併存", "無効提案の直後の受容", "配置のない出力（no_agreement）", "技術失敗", "入力の境界違反（応答関数の前で停止）"],
              "rule": "同じ最新有効案（実際に提示した、配置のある案。現状維持を含む）への全員の明示受容だけで合意終了。反応を無効な案の ID に付け替えない", "common": "FH と提案方式は同じ公開環境・種類・権限・置き場・形・通常 2 編集・適用・幾何検査を使う。屋根の被覆と支柱、ステージの向き、芝生と舗装の重なり、個体別の制限を FH の入力に入れる"},
  "H2-6_u10_fakecomm": {"kind": "artificial（偽通信と一時台帳）", "roles": ["本人役 P", "I′", "FH", "候補生成（LLM ではない）"], "controls": ["公開情報だけの正常な対照", "他者の私的資料を混ぜた対照", "方式名・重み方式を本人役に混ぜた対照", "推定重み・効用・候補順位を FH に混ぜた対照", "私的条件の識別値を I′ に混ぜた対照"],
                        "expected": "違反の対照は応答関数の実行前に停止し、一時台帳に stopped_before_call を残す。正常な対照は通る。保存応答の再利用は、実装版・条件・環境・権限・役割・対話・方式・履歴・基準配置・入力ハッシュが全て一致する時だけ。中断・再開・重複適用・欠測・再試行を一時台帳で確かめる。既存の実 API 台帳は更新しない"},
  "H2-7_controlled_eval": {"kind": "integration（開発用の人工複数巡）", "comparisons": ["同一公開履歴で CS0・CS1 × A・B・E（CS1 は CS0 を含む。共通候補の測定値・評価値が同じ方式の中で一致）", "同一公開履歴で FH（模擬）対 B（方式全体の比較）"],
                           "independent_eval": {"primary": "本人・時点ごとの重点希望について、基準案からの改善と、他者の既充足の維持", "focus_sources": ["公開原発話からの独立した判定（規則。方式の推定重みを使わない）", "評価側の事前設定の条件（evaluator_only）"],
                                                "secondary": "誰かの私的な未達条件が改善し、誰の既充足も失われない（v12 の指標案）",
                                                "denominators": {"planned": "人物 × 時点（提示した案の基準）", "evaluable": "planned から 重点不明・評価不能・未対応・技術失敗 を除いた数（除いた数を理由ごとに残す）",
                                                                 "with_opportunity": "evaluable のうち、その基準案からの候補に重点希望を改善する案がある数（改善余地なし・候補未発見・探索打ち切りを理由ごとに残す）",
                                                                 "joint_available": "with_opportunity のうち、重点希望の改善と他者の既充足の維持を同時に満たす候補がある数", "joint_selected": "joint_available のうち、方式がそれを選んだ数"},
                                                "categories": ["focus_unknown", "multiple_focus", "no_satisfied_conditions_of_others", "no_room", "unevaluable", "unsupported", "no_candidate", "search_truncated", "technical_failure"]},
                           "dev_data": "人工の 2 人・数巡の開発用の対話（班の資料の文を写さない一般的な文）と、2 班 × 3 班を参考にした補助診断。確認用の場面（1 班 × 3 班、1 班 × 5 班）は使わない"},
  "H2-8_diagnostics": {"kind": "artificial・seen_example", "items": ["希望の区分（効用・未達数・両方・保留／対象外）", "未達数が先に比べられることで重み更新の影響が限られる候補の組", "比較証拠・頭打ち・個人内の交換・候補間効用差・人物間集約・編集費用・同点の追跡",
                                                                   "L 字型の 2 項目の経路（本人の第一候補と重点項目の物理量が同じでも、別項目の重みの低下で効用差が縮み、集約で共有案が替わる）", "2 班 × 3 班の屋根と席・交流の場（個別達成・別の場所での両立・同じ空間での両立・選択への寄与。評価条件を一つだけ切り替える）"],
                       "note": "診断項目で、方式差が出ない場面を確認用から除く基準にしない。両立した配置が選ばれたことを共創や選好更新の効果と扱わない"},
  "H2-9_design": {"kind": "design", "order": ["新規項目を含む実LLM の抽出・更新診断", "固定した公開履歴での CS0・CS1 × A・B・E", "固定した公開履歴での FH 対 B", "実LLM 本人役との自然対話"], "scenes": "第一候補は境南 1 班 × 3 班と 1 班 × 5 班。各 2 反復 × FH・A・B＝12 対話。E は保存履歴上の比較。2 班 × 3 班は無送信の補助診断、2 班 × 4 班は保留",
                  "not_confirmation": ["3 班 × 4 班", "r2B", "L 字型", "v12・v13 の開発例"]},
  "H2-10_estimate": {"kind": "design（見積もり）", "content": "統合版と実入力相当の本文で、候補生成・幾何評価・採点・FH 入力・I′ 入力・本人役の画像と履歴の量を測る。実LLM 抽出診断・固定履歴 FH・自然対話（本人役・I′・FH）に分けて、論理呼び出し数・最大試行数・通常時の推計・最悪時の費用・所要時間・停止枠案を出す",
                     "price_basis": "台帳の既存の実績（R2 の本人役・I′、段階B の FH）からの推定。価格表は外部に照会しない（未確認として示す）", "reference_only": "v12 の推奨案（約 10〜12 米ドル・約 9 時間・停止枠 40 米ドル）は参考値で、承認済みの予算ではない"},
  "H2-11_records": {"kind": "記録と修論", "content": "v13 の方法・結果書に後半を足して一つの研究記録にする。同じ視点・縮尺の配置図（屋根の被覆、ステージの接続、異なる目的の両立と競合）。修論は第4〜7章の必要な箇所だけに、独立して掲載・除外できる v13 の記述を足す。一次提出の範囲は v10 までのまま"},
  "H2-K_verification": {"kind": "reproduction", "content": "単体テスト（v13 後半の新規）・旧版と前半の回帰・U10・終了時の照合（旧コード・保存物・台帳・前半の原結果・開始時の利用者の変更）"}},
 "int13_profile": {"base": "config12 の int12_base", "added": {"items13": "v13 の項目を解釈・記録・評価に接続する", "negation_absence": "数の項目（新植・机・屋根・ステージ）の否定は、0 以下の上限条件（未達数）として記録する（開発規則・未採用）", "hold_blocks_fulltext": "同じ発話に保留の解釈があれば、原発話全文の操作の優先の読みを使わない（C1b の二重の効き方を直す）",
                                                             "same_purpose_alias": "同じ発話から同じ目的群の項目が二つ以上記録されたら、最初の一つだけを重みの対象にし、残りは別名として記録する"}, "status": "未採用の開発設定"},
}
if out.exists():
    print("prereg exists (kept)")
else:
    s = json.dumps(d, ensure_ascii=False, indent=1)
    out.write_text(s, encoding="utf-8")
    (P / "prereg_v13_second_half.sha256").write_text(hashlib.sha256(s.encode()).hexdigest() + "  prereg_v13_second_half.json\n", encoding="utf-8")
    print("prereg written", hashlib.sha256(s.encode()).hexdigest())
