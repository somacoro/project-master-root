"""pw-dev-v30: 第 1 段階の判定と、第 2 段階の対象・確認の条件を、計算の前に固定する。送信しない。"""
import hashlib, json, datetime
from pathlib import Path
V30 = Path(__file__).resolve().parents[2] / "doc/research/spatial_consensus/step2_v2/pref_weights/v30"
ann = V30 / "runs/pw-v30-20261224a/s1/annotation_v30.json"
D = {
 "id": "prereg_stage2_v30", "fixed_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "annotation_sha256": hashlib.sha256(ann.read_bytes()).hexdigest(),
 "known_before_fixing": ["注釈の集計（A 0・B 0・C 28、別解 18 発話）", "I′ の応答との照合の目視", "既存コードの試し（spatial_step2_pw_v30_probe.py）の P1〜P5 の結果", "v29 の 24 人時点の評価項目・K・重み・選択案の値"],
 "stage1_decision": {"A_or_B": 0,
   "comparison_method": "複数巡の対応付けによる比較の抽出は実装しない。失われた A・B が 1 件も確定していないため。仕様案だけを書く（新しい抽出がなければ成立を判断できない）",
   "go_only_for": ["F1 条件付きの譲歩の後に、同じ人が同じ項目の維持・増加を言い直しても、譲歩が効き続ける（人工の応答で再現。v29 の 2 対話では譲歩 0 件なので結果への影響はない）",
                   "F2 比較が重みに適用されたか保留されたかが、選択の記録に残らない（比較の一覧だけが残る）"],
   "refuted": "当巡の優先が、今回だけの依頼の項目を含む時に落ちるという疑いは、再現しなかった"},
 "F1_rule": "譲歩より後の発話で、同じ人が、譲歩で減ってよいとした親項目について、維持（maintain）か増加（seek）を述べた時に、その譲歩を失効させる。同じ発話の中の維持は失効させない。肯定だけ・他の項目の発話・他の人の発話では失効させない。失効の理由と発話を記録する。譲歩を重みに変えない点は v29 のまま",
 "F1_cases": {"効き続ける": ["維持→譲歩", "維持と譲歩が同じ発話", "譲歩→その項目の肯定だけ", "譲歩→他の項目の維持", "譲歩→相手の維持"], "失効する": ["譲歩→維持", "譲歩→増加", "譲歩→維持→（再び譲歩で新しい譲歩だけが有効）"],
              "回帰": "v29 の 2 対話の 24 人時点で、評価の一覧が v29 と一致する"},
 "F2_rule": "base_weights が返す applied・set_aside と、格子の仮説数を、選択の記録の写しに足す。計算は変えない",
 "not_wired": "F1・F2 は関数と試験まで。実行経路（live29・pipeline29・support29）へは組み込まない。採用は保留のため",
 "word_to_parents": {"芝生": ["lawn_area"], "舗装": ["surf_paved"], "通路の位置・通しやすさ": ["route_center_through_paved", "route_center_through", "surf_paved"], "動線": ["route_center_through_paved", "route_center_through"], "催しの広さ": ["event_area"],
   "席・机": ["seats", "rest_seats", "table_count"], "木の近くの席": ["rest_seats", "seats_near_planted", "seats_near_existing", "seats_near_any_tree", "seats"], "交流の場": ["social_spots"], "新しい木": ["planted_trees"], "席": ["seats", "rest_seats", "seats_near_planted", "seats_near_existing"],
   "rule": "その人のその時点の評価項目に最初に一致したものを使う。なければ保留（重みに入らない）と数える。「芝生のつながり」は測る項目がないので lawn_area で代用する"},
 "C1_alt_bound": "prereg_stage1 の alt_bound_check のとおり。別解の比較を、その選択より前の発話から集め、継続は 1 組 1 回だけ数え、当巡は直前の発話の分だけ使う。逆向きの組は両方を残す",
 "C2_one_comparison_scan": {"what": "v29 の 12 選択 × 2 人 × その人の評価項目の全ての順序対（i＞j）について、その人に継続の比較を 1 件だけ足した時、第一候補が変わるか。候補集合・満足度・再要求 r は保存値のまま。補正の有無（λ=0.25・0）と、B（ベイズ更新）・E（順位重み）を分ける。比較なしは等重み（A に当たる）",
   "why": "比較が 1 件得られていたら選択に影響し得たかを、変わる例だけを選ばずに全ての対で見る。本人がその優先を持つという意味ではない",
   "structure": "方式の結果を使わず、基準案と候補の満足度だけで、優先側の項目 i ごとに分ける: (S0) 必須・幾何を守る候補に、i の満足度を基準案より上げるものがない／(S1) i を上げ、本人の他の項目も相手の項目も基準案より下げない候補がある／(S2) i を上げる候補はあるが、全て本人の他の項目か相手の項目を下げる",
   "report": "構造 × 変化の有無の件数、変わった時に i が上がった・同じ・下がった件数、本人と相手の推定効用（比較を入れた同じ重みで両案を測る）の向き、比較 1 件の時の b の値"},
 "C3_gain_breakdown": {"what": "12 選択で、基準案から選択案への推定効用の増分 Σ w_i Δs_i を、直前の本人の発話での扱いで分ける。扱いは I′ の応答の種類で機械的に決める: 要求中（その親項目に wish の + か op_request がある）／肯定だけ（affirmation か maintain だけ）／言及なし",
   "ceiling": "項目ごとに、基準案の満足度、候補集合での最大、上げられる候補の件数を数え、(a) 既に 1、(b) 上げられる候補がない、(c) 上げられる、に分ける。(a)(b) の項目では重みを上げても上がらない"},
 "C4_item_split": "同じ希望が複数の親項目に分かれることで、比較がなくても重みの合計が決まる量を、木の近くの席の項目群と動線の項目群で数える（事後の観察。基準の後に見つけた）",
 "stop": "C1 の前に、比較なしで保存した F+M と第一候補を 12 選択で再現する。再現しなければ止める"}
p = V30 / "protocol/prereg_stage2_v30.json"
assert not p.exists()
t = json.dumps(D, ensure_ascii=False, indent=1) + "\n"
p.write_text(t, encoding="utf-8")
(V30 / "protocol/prereg_stage2_v30.sha256").write_text(hashlib.sha256(t.encode()).hexdigest() + "  prereg_stage2_v30.json\n")
print(D["fixed_at"], hashlib.sha256(t.encode()).hexdigest()[:16])
