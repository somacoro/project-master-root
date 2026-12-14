"""公開希望の書き出し（public-wish-annot-v0）: FH 実記録（run s2v27-FH-20261208a）の初案以降の発話。

FH の実行後（2026-12-08）に、実行前に固定した規則（spatial_step2_pub27_wishes.py の冒頭・public_wish_b.py）で書き出した。
書き出しは FH の結果を見た後に行ったので、規則の固定は事前だが、書き出しの判断は事後である（結果の節に明記する）。
規則・単位の種類・研究者の採点基準は変えていない。共有初発の単位は spatial_step2_pub27_wishes.SHARED をそのまま使う。

①〜④は初案（P001）への両人の受容だけで、初案以降に採点する単位は無い（受容の中の譲歩は FH_REMARKS に残す）。
⑤の「ベンチ1とベンチ2の場所を入れ替えて」は v0 の種類に「入れ替え」が無いので、測れる相対の操作（ベンチ1を木1へ近づける・
ベンチ2を木1から離す・向きはそのまま）で書き、入れ替えそのものは remark に残した。
"""
from spatial_step2_pub27_wishes import ALL, N, U

B1, B2, B3 = "bench#1", "bench#2", "bench#3"
C = "plaza_center"

FH_DIALOGUE = {
    "s1_initial_partial": [],
    "s2_shared_row": [],
    "s3_role_split": [],
    "s4_same_bench_overlap": [],
    "s5_clear_conflict": [
        U("A-r1-1", 1, "sector", N(B1), ref="T1", dir="N", near=True, mention="re_mention", refs=["A-in-1:2"], quote="そこに置くのはベンチ2ではなくベンチ1にしたいです"),
        U("A-r1-1", 2, "move_closer", N(B1), "operation", ref="T1", quote="ベンチ1とベンチ2の場所を入れ替えて（ベンチ1を木1のすぐ北へ）"),
        U("A-r1-1", 3, "move_farther", N(B2), "operation", ref="T1", quote="ベンチ1とベンチ2の場所を入れ替えて（ベンチ2をベンチ1の場所へ）"),
        U("A-r1-1", 4, "keep_yaw", ALL(B1, B2), "operation", quote="向きはそのままにするのはどうでしょうか"),
        U("B-r1-1", 1, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1は木1から5m以上離れていて"),
        U("B-r1-1", 2, "sector", N(B2), ref="T1", dir="N", near=True, strength="suggestion", quote="木1のすぐ北には南向きのベンチ2を置く今の案でどうでしょう"),
        U("B-r1-1", 3, "face_dir", N(B2), dir="S", strength="suggestion", quote="南向きのベンチ2を置く今の案"),
        U("B-r1-1", 4, "keep_pos", ALL(B1, B2, B3), strength="suggestion", quote="今の案でどうでしょう"),
        U("A-r2-1", 1, "move_closer", N(B1), "operation", ref="T1", quote="今の案ではベンチ1が木1から離れたままなので"),
        U("A-r2-1", 2, "sector", N(B1), ref="T1", dir="N", near=True, mention="re_mention", refs=["A-in-1:2"], quote="ベンチ1を木1のすぐ北に"),
        U("A-r2-1", 3, "face_dir", N(B1), dir="S", quote="南向きで置く形"),
        U("A-r2-1", 4, "side", N(B2), ref=C, dir="W", strength="suggestion", quote="西側でベンチ3とそろえる役をベンチ2にして"),
        U("A-r2-1", 5, "row_ew", ALL(B2, B3), strength="suggestion", quote="ベンチ3とそろえる役をベンチ2にして"),
        U("B-r2-1", 1, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1自体を木1から5m以上離しておきたいです"),
        U("B-r2-1", 2, "sector", N(B2), ref="T1", dir="N", near=True, strength="suggestion", mention="re_mention", refs=["B-r1-1:2"],
          quote="木1のすぐ北には、今の案どおり南向きのベンチ2を"),
        U("B-r2-1", 3, "face_dir", N(B2), dir="S", strength="suggestion", mention="re_mention", refs=["B-r1-1:3"], quote="南向きのベンチ2を置く"),
        U("A-r3-1", 1, "sector", N(B2), "prohibition", ref="T1", dir="N", quote="木1の北にベンチ2を置く案には賛成できません"),
        U("A-r3-1", 2, "dist", N(B1), ref="T1", op="<=", v=2.0, quote="ベンチ1を木1から2m以内に置きたいです"),
        U("B-r3-1", 1, "side", N(B1), ref=C, dir="W", quote="ベンチ1を…広場の西側に置く形です"),
        U("B-r3-1", 2, "sector", N(B1), "prohibition", ref="T1", dir="N", near=True, mention="re_mention", refs=["B-in-1:2"], quote="ベンチ1を木1のそばではなく"),
        U("B-r3-1", 3, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="木1から5m以上という条件は譲れない"),
        U("A-r4-1", 1, "move_closer", N(B1), "operation", ref="T1", quote="ベンチ1を、その南向きのまま木に近づけること"),
        U("A-r4-1", 2, "face_dir", N(B1), dir="S", mention="re_mention", refs=["A-r2-1:3"], quote="その南向きのまま"),
        U("B-r4-1", 1, "side", N(B1), ref=C, dir="W", mention="re_mention", refs=["B-r3-1:1"], quote="今のベンチ1はそちら（広場の西側）に置きたいです"),
        U("B-r4-1", 2, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="5mは…最低限の距離です"),
    ],
}
FH_REMARKS = {
    "s1_initial_partial": [
        {"utt": "A-r1-1", "kind": "concession", "on": "A-in-1:8", "proposal_id": "P001", "quote": "真北ではなく北西向きでも、中央の方を眺められるのでいい"},
        {"utt": "B-r1-1", "kind": "concession", "on": "B-in-2:4", "proposal_id": "P001", "quote": "ベンチ3は真西が好みですが…北西を向くなら私も納得です"}],
    "s3_role_split": [
        {"utt": "A-r1-1", "kind": "concession", "on": "A-in-1:6", "proposal_id": "P001", "quote": "南側の2台は横一列でなくても、どちらも北向きですし"}],
    "s5_clear_conflict": [
        {"utt": "A-r1-1", "kind": "swap request (written as relative moves; v0 has no swap kind)", "quote": "ベンチ1とベンチ2の場所を入れ替えて"},
        {"utt": "A-r3-1", "kind": "question to the other person (not scored)", "quote": "Bさん、5m以上離したいのはどういう理由からですか？"},
        {"utt": "B-r3-1", "kind": "question to the other person (not scored)", "quote": "ベンチ1であることが大事なのはどうしてですか？"},
        {"utt": "A-r4-1", "kind": "hold with a stated reason (no agreeable layout now)", "quote": "今は合意できる配置がないと思うので、保留にします"},
        {"utt": "B-r4-1", "kind": "hold", "quote": "今回は私も保留にします"}],
}
ANNOTATED_AT = "2026-12-08 (after the FH run; rules fixed before the run)"
