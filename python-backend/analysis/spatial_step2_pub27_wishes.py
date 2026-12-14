"""公開希望の書き出し（public-wish-annot-v0）: 共有初発13件と、保存済み RG の初案以降の発話（v2.6 run s2v26-P2-20261208a）。

FH を実行する前に作業者が書き出し、版を固定した（ハッシュは v2_7/protocol/fh_design_manifest.json）。
書き出しに使ったのは公開された発話の本文・発話ID・話者・公開初期配置・提示された案だけで、私的な理想・私的条件・RG の人物別記録・
E の採点は使っていない。規則は plaza_backend/consensus_b/public_wish_b.py の説明。

書き出しの規則（作業者の判断の型）:
- 1つの発話を、物体（または組）×関係ごとの単位に分ける。理由・感想・現状の描写（「〜のはいいですね」「〜にそろいます」）は単位にしない。
- 他の人への条件付きの提案（「〜なら、別のベンチを〜はどうでしょう」）は remark に残し、採点しない。
  ただし、具体的な物体と関係を示した提案（「ベンチ3を木1のすぐ北に南向きで」）は strength=suggestion の単位として採点する。
- 受容の発話の中の譲歩（「真北ではないが大丈夫」）は concession に残し、希望の変更として扱わない。
- 「今のように〜の北側」は関係（side）として、「今の場所で」「この位置のまま」は位置の保持（keep_pos）として書く。
- 同じ話者が同じ内容を繰り返したら re_mention、範囲・数値・方位を改めたら change（refs に元の単位）。
- 他の話者の希望への賛成は、その話者自身の単位（agrees_with を付ける）。
"""
B1, B2, B3 = "bench#1", "bench#2", "bench#3"
ALL3 = [B1, B2, B3]
C = "plaza_center"


def N(*ids):
    return {"mode": "named", "ids": list(ids)}


def ALL(*ids):
    return {"mode": "all", "ids": list(ids)}


def U(utt, n, kind, target, persistence="persistent", mention="new", refs=(), quote="", strength="wish", agrees_with=(), **args):
    sp = utt.split("-")[0]
    u = {"uid": f"{utt}:{n}", "utt": utt, "speaker": sp, "kind": kind, "target": target, "args": args, "persistence": persistence,
         "mention": mention, "refs": list(refs), "quote": quote, "strength": strength}
    if agrees_with:
        u["agrees_with"] = list(agrees_with)
    return u


# ====================================================================== 共有初発（両方式に共通。S-in-end より前）
SHARED = {
    "s1_initial_partial": [
        U("A-in-1", 1, "side", N(B1), ref="T1", dir="N", quote="ベンチ1と2は、今のようにそれぞれ木の北側に置いて"),
        U("A-in-1", 2, "face_ref", N(B1), ref="T1", quote="木の方を向く形が好きです"),
        U("A-in-1", 3, "side", N(B2), ref="T2", dir="N", quote="ベンチ1と2は、今のようにそれぞれ木の北側に置いて"),
        U("A-in-1", 4, "face_ref", N(B2), ref="T2", quote="木の方を向く形が好きです"),
        U("A-in-1", 5, "move_closer", N(B3), "operation", ref=C, quote="ベンチ3は今の場所から広場の中央寄りに移して"),
        U("A-in-1", 6, "sector", N(B3), ref=C, dir="S", quote="中心の3mほど南から"),
        U("A-in-1", 7, "dist", N(B3), ref=C, op="~", v=3.0, quote="中心の3mほど南"),
        U("A-in-1", 8, "face_dir", N(B3), dir="N", quote="北を向くようにする"),
        U("B-in-1", 1, "side", N(B1), ref="T1", dir="N", agrees_with=["A-in-1:1"], quote="ベンチ1と2をそれぞれ木の北側に置いて"),
        U("B-in-1", 2, "face_ref", N(B1), ref="T1", agrees_with=["A-in-1:2"], quote="木の方を向けるのは賛成です"),
        U("B-in-1", 3, "side", N(B2), ref="T2", dir="N", agrees_with=["A-in-1:3"], quote="ベンチ1と2をそれぞれ木の北側に置いて"),
        U("B-in-1", 4, "face_ref", N(B2), ref="T2", agrees_with=["A-in-1:4"], quote="木の方を向けるのは賛成です"),
        U("B-in-1", 5, "dist", N(B2), ref="T2", op="~", v=2.5, quote="ベンチ2は今くらいの、木2から2.5mほどの距離がいいです"),
        U("B-in-2", 1, "move_closer", N(B3), "operation", ref=C, agrees_with=["A-in-1:5"], quote="ベンチ3を今より中央寄りに動かすのはいいですね"),
        U("B-in-2", 2, "sector", N(B3), ref=C, dir="S", lean="E", quote="広場の中心の真南より少し東寄り"),
        U("B-in-2", 3, "sector", N(B3), ref="T2", dir="SW", quote="木2の南西あたりに置いて"),
        U("B-in-2", 4, "face_dir", N(B3), dir="W", quote="座ったときに西を向くように"),
    ],
    "s2_shared_row": [
        U("A-in-1", 1, "z_below", ALL(*ALL3), value=5.0, quote="ベンチ3台は、木より南側で"),
        U("A-in-1", 2, "row_ew", ALL(*ALL3), quote="東西に…一列に並べたい"),
        U("A-in-1", 3, "equal_gaps", ALL(*ALL3), quote="間隔をそろえて"),
        U("A-in-1", 4, "middle_x", ALL(*ALL3), mid=B2, quote="真ん中のベンチ2"),
        U("A-in-1", 5, "face_dir", N(B2), dir="N", quote="ベンチ2は広場の中心が見えるように北向きにして"),
        U("A-in-1", 6, "same_yaw", ALL(*ALL3), quote="両端も同じ向きにそろえられるといい"),
        U("B-in-1", 1, "z_below", ALL(*ALL3), value=5.0, agrees_with=["A-in-1:1"], quote="木より南側に３台を"),
        U("B-in-1", 2, "row_ew", ALL(*ALL3), agrees_with=["A-in-1:2"], quote="東西一列に並べる案に賛成です"),
        U("B-in-1", 3, "edge_dist", ALL(*ALL3), edge="S", v=2.0, quote="南端から２mくらいのところに"),
        U("B-in-1", 4, "gaps_approx", ALL(*ALL3), v=6.0, quote="６mほどずつ間を空けて置き"),
        U("B-in-1", 5, "face_dir", ALL(*ALL3), dir="N", quote="座ったときに３台とも北を向くようにしたい"),
    ],
    "s3_role_split": [
        U("A-in-1", 1, "side", N(B1), ref="T1", dir="N", quote="ベンチ1を木1の北側"),
        U("A-in-1", 2, "dist", N(B1), ref="T1", op="~+", v=2.0, quote="木から2メートルちょっと離れたところに移して"),
        U("A-in-1", 3, "face_ref", N(B1), ref="T1", quote="木の方に向けたいです"),
        U("A-in-1", 4, "side", ALL(B2, B3), ref=C, dir="S", quote="残りの2台は、今のように広場の南側で"),
        U("A-in-1", 5, "face_dir", ALL(B2, B3), dir="N", quote="北向きに"),
        U("A-in-1", 6, "row_ew", ALL(B2, B3), quote="並べておくのが好みです"),
        U("B-in-1", 1, "sector", N(B3), ref="T2", dir="S", quote="ベンチ3は木2の真南に"),
        U("B-in-1", 2, "dist", N(B3), ref="T2", op="~+", v=2.0, quote="木から2メートルちょっと離して置き"),
        U("B-in-1", 3, "face_dir", N(B3), dir="N", quote="北向きにして"),
        U("B-in-1", 4, "face_ref", N(B3), ref="T2", quote="木2を眺められるようにしたい"),
        U("B-in-1", 5, "keep_pos", N(B2), strength="suggestion", quote="ベンチ2は今の場所で北向きのままなら…両立できそう"),
        U("B-in-1", 6, "face_dir", N(B2), dir="N", strength="suggestion", quote="北向きのままなら"),
    ],
    "s4_same_bench_overlap": [
        U("A-in-1", 1, "side", N(B2), ref="T1", dir="E", quote="ベンチ2は木1の東側で"),
        U("A-in-1", 2, "face_ref", N(B2), ref="T1", quote="木1に向けて置きたいです"),
        U("A-in-1", 3, "move_closer", N(B2), "operation", ref="T1", amount=0.7, strength="preference", quote="今より70cmほど木に寄せるのが好み"),
        U("A-in-1", 4, "dist", N(B2), ref="T1", op="<=", v=4.0, quote="中心同士が4m以内なら、今くらいの距離でも大丈夫"),
        U("A-in-2", 1, "opposite_across", ALL(B1, B3), ref=C, quote="ベンチ1とベンチ3は、今のように広場の中心を挟んで斜め向かいに置き"),
        U("A-in-2", 2, "opposite_yaw", ALL(B1, B3), quote="向きも互いに反対のままにしたい"),
        U("B-in-1", 1, "face_ref", N(B2), ref="T1", agrees_with=["A-in-1:2"], quote="ベンチ2は木1に向けたまま"),
        U("B-in-1", 2, "move_dir", N(B2), "operation", dir="E", quote="今より東に動かしたいです"),
        U("B-in-1", 3, "sector", N(B2), ref="T2", dir="W", strength="preference", quote="私の好みは木2の西3mあたり"),
        U("B-in-1", 4, "dist", N(B2), ref="T2", op="~", v=3.0, strength="preference", quote="木2の西3mあたり"),
        U("B-in-1", 5, "dist", N(B2), ref="T1", op=">=", v=3.0, quote="木1から中心同士で3m以上は離したい"),
        U("B-in-1", 6, "sector", N(B2), ref="T1", dir="E", strength="suggestion", quote="木1の東3mの位置はどうでしょう"),
        U("B-in-1", 7, "dist", N(B2), ref="T1", op="~", v=3.0, strength="suggestion", quote="木1の東3mの位置"),
        U("B-in-2", 1, "keep_pos", ALL(B1, B3), quote="ベンチ1とベンチ3は私も、今の斜め向かいの位置と"),
        U("B-in-2", 2, "opposite_yaw", ALL(B1, B3), agrees_with=["A-in-2:2"], quote="互いに反対の向きのままがいいです"),
    ],
    "s5_clear_conflict": [
        U("A-in-1", 1, "move_dir", N(B1), "operation", dir="S", amount=1.7, quote="ベンチ1を今の位置から1.7mほど南に動かして"),
        U("A-in-1", 2, "sector", N(B1), ref="T1", dir="N", near=True, quote="木1のすぐ北に置きたいです"),
        U("A-in-1", 3, "keep_yaw", N(B1), quote="向きは今のまま"),
        U("A-in-1", 4, "face_ref", N(B1), ref="T1", quote="木1に向けておきたいです"),
        U("B-in-1", 1, "dist", N(B1), ref="T1", op=">=", v=5.0, quote="木1から5m以上離したいです"),
        U("B-in-1", 2, "sector", N(B1), "prohibition", ref="T1", dir="N", near=True, quote="ベンチ1は木1のすぐ北ではなく"),
        U("B-in-1", 3, "keep_z", N(B1), quote="今の高さ…はそのままで"),
        U("B-in-1", 4, "face_dir", N(B1), dir="S", quote="南向きはそのままで"),
        U("B-in-1", 5, "move_dir", N(B1), "operation", dir="W", quote="広場の西側に寄せるのはどうでしょう"),
    ],
}
SHARED_REMARKS = {
    "s5_clear_conflict": [{"utt": "B-in-1", "quote": "ベンチ3とも横一列にそろいます", "kind": "consequence (not a wish unit)"}],
}

# ====================================================================== 保存済み RG の初案以降の発話（v2.6、方式の対話で生じたもの）
RG_DIALOGUE = {
    "s1_initial_partial": [],
    "s2_shared_row": [
        U("A-r1-1", 1, "sector", N(B2), ref=C, dir="S", quote="ベンチ2を広場の中央の真南に置いて"),
        U("A-r1-1", 2, "middle_x", ALL(*ALL3), mid=B2, mention="re_mention", refs=["A-in-1:4"], quote="残り2台をその左右に"),
        U("A-r1-1", 3, "equal_gaps", ALL(*ALL3), mention="re_mention", refs=["A-in-1:3"], quote="等間隔で並べたいです"),
        U("A-r1-1", 4, "face_dir", ALL(*ALL3), dir="N", mention="change", refs=["A-in-1:5", "A-in-1:6"], quote="向きも3台とも真北にそろえられますか"),
        U("B-r1-1", 1, "sector", N(B2), ref=C, dir="S", agrees_with=["A-r1-1:1"], quote="ベンチ2を広場の中心の真南に置き"),
        U("B-r1-1", 2, "middle_x", ALL(*ALL3), mid=B2, agrees_with=["A-r1-1:2"], quote="ベンチ1と3をその左右に"),
        U("B-r1-1", 3, "gaps_approx", ALL(*ALL3), v=6.0, mention="re_mention", refs=["B-in-1:4"], quote="6mくらいずつ離して"),
        U("B-r1-1", 4, "face_dir", ALL(*ALL3), dir="N", mention="re_mention", refs=["B-in-1:5"], quote="3台とも真北に向ける案に賛成です"),
    ],
    "s3_role_split": [
        U("A-r1-1", 1, "move_closer", N(B1), "operation", ref="T1", quote="もう少し近づけたいです"),
        U("A-r1-1", 2, "sector", N(B1), ref="T1", dir="N", mention="change", refs=["A-in-1:1"], quote="木1の真北に"),
        U("A-r1-1", 3, "dist", N(B1), ref="T1", op="~+", v=2.0, mention="re_mention", refs=["A-in-1:2"], quote="木から2メートルちょっと離して置き"),
        U("A-r1-1", 4, "face_ref", N(B1), ref="T1", mention="re_mention", refs=["A-in-1:3"], quote="座ったときに木が正面に見えるよう"),
        U("A-r1-1", 5, "face_dir", N(B1), dir="S", quote="南向きにできませんか"),
        U("B-r1-1", 1, "sector", N(B3), ref="T2", dir="S", mention="re_mention", refs=["B-in-1:1"], quote="ベンチ3は木2の真南で"),
        U("B-r1-1", 2, "face_dir", N(B3), dir="N", mention="re_mention", refs=["B-in-1:3"], quote="北向きのまま"),
        U("B-r1-1", 3, "move_closer", N(B3), "operation", ref="T2", quote="木にもう少し近づけたいです"),
        U("B-r1-1", 4, "dist", N(B3), ref="T2", op="~", v=2.2, mention="change", refs=["B-in-1:2"], quote="木の中心から2.2メートルくらいのところまで寄せて"),
        U("A-r2-1", 1, "keep_pos", N(B3), quote="ベンチ3はこの位置のままで"),
        U("A-r2-1", 2, "move_closer", N(B1), "operation", ref="T1", quote="ベンチ1を木1に近づけてもらえませんか"),
        U("A-r2-1", 3, "sector", N(B1), ref="T1", dir="N", mention="re_mention", refs=["A-r1-1:2"], quote="木1の真北に"),
        U("A-r2-1", 4, "dist", N(B1), ref="T1", op="~", v=2.2, mention="change", refs=["A-in-1:2"], quote="中心同士で2.2メートルほど離して置き"),
        U("A-r2-1", 5, "face_ref", N(B1), ref="T1", mention="re_mention", refs=["A-in-1:3"], quote="木が正面に見えるよう"),
        U("A-r2-1", 6, "face_dir", N(B1), dir="S", mention="re_mention", refs=["A-r1-1:5"], quote="南向きにしたいです"),
        U("B-r2-1", 1, "keep_pos", N(B3), agrees_with=["A-r2-1:1"], quote="ベンチ3はそのままで"),
        U("B-r2-1", 2, "move_closer", N(B1), "operation", ref="T1", agrees_with=["A-r2-1:2"], quote="ベンチ1を木1に近づける調整にも賛成です"),
    ],
    "s4_same_bench_overlap": [],
    "s5_clear_conflict": [
        U("A-r1-1", 1, "sector", N(B1), ref="T1", dir="N", near=True, mention="re_mention", refs=["A-in-1:2"], quote="木1のすぐ北"),
        U("A-r1-1", 2, "dist", N(B1), ref="T1", op="<=", v=2.0, quote="中心同士が2m以内になる場所に"),
        U("A-r1-1", 3, "move_closer", N(B1), "operation", ref="T1", quote="寄せて"),
        U("A-r1-1", 4, "face_dir", N(B1), dir="S", quote="南向きにできませんか"),
        U("B-r1-1", 1, "move_farther", N(B1), "operation", ref="T1", quote="もう少し離したいです"),
        U("B-r1-1", 2, "move_dir", N(B1), "operation", dir="W", quote="ベンチ1は西側に移して"),
        U("B-r1-1", 3, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="木1から5m以上離し"),
        U("A-r2-1", 1, "sector", N(B1), ref="T1", dir="N", near=True, mention="re_mention", refs=["A-in-1:2"], quote="木1のすぐ北"),
        U("A-r2-1", 2, "dist", N(B1), ref="T1", op="<=", v=2.0, mention="re_mention", refs=["A-r1-1:2"], quote="中心同士が2m以内の場所に置いて"),
        U("A-r2-1", 3, "face_dir", N(B1), dir="S", mention="re_mention", refs=["A-r1-1:4"], quote="南向きにしたいです"),
        U("B-r2-1", 1, "move_dir", N(B1), "operation", dir="W", mention="re_mention", refs=["B-r1-1:2"], quote="ベンチ1は西側に移して"),
        U("B-r2-1", 2, "face_dir", N(B1), dir="S", mention="re_mention", refs=["B-in-1:4"], quote="南向きにし"),
        U("B-r2-1", 3, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="私が希望する5mには届いていません"),
        U("B-r2-1", 4, "sector", N(B3), ref="T1", dir="N", near=True, strength="suggestion", quote="木1のすぐ北にはベンチ3を"),
        U("B-r2-1", 5, "face_dir", N(B3), dir="S", strength="suggestion", quote="南向きで置く案はどうでしょう"),
        U("A-r3-1", 1, "sector", N(B1), ref="T1", dir="N", near=True, mention="re_mention", refs=["A-in-1:2"], quote="ベンチ1は木1のすぐ北"),
        U("A-r3-1", 2, "dist", N(B1), ref="T1", op="<=", v=2.0, mention="re_mention", refs=["A-r1-1:2"], quote="中心同士が2m以内の場所に"),
        U("A-r3-1", 3, "face_dir", N(B1), dir="S", mention="re_mention", refs=["A-r1-1:4"], quote="南向きで置きたいです"),
        U("A-r3-1", 4, "side", N(B3), ref=C, dir="W", strength="suggestion", quote="西側の席はベンチ3で確保する案なら"),
        U("B-r3-1", 1, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="希望の5mに届いていません"),
        U("B-r3-1", 2, "sector", N(B3), ref="T1", dir="N", near=True, strength="suggestion", mention="re_mention", refs=["B-r2-1:4"],
          quote="ベンチ3を木1のすぐ北に"),
        U("B-r3-1", 3, "face_dir", N(B3), dir="S", strength="suggestion", mention="re_mention", refs=["B-r2-1:5"], quote="南向きで"),
        U("B-r3-1", 4, "side", N(B1), ref=C, dir="W", quote="ベンチ1を木1から5m以上離れた西側に置けませんか"),
        U("A-r4-1", 1, "sector", N(B1), ref="T1", dir="N", near=True, mention="re_mention", refs=["A-in-1:2"], quote="木1のすぐ北"),
        U("A-r4-1", 2, "dist", N(B1), ref="T1", op="<=", v=2.0, mention="re_mention", refs=["A-r1-1:2"], quote="中心同士が2m以内の場所に"),
        U("A-r4-1", 3, "face_dir", N(B1), dir="S", mention="re_mention", refs=["A-r1-1:4"], quote="南向きで置きたいです"),
        U("A-r4-1", 4, "side", N(B3), ref=C, dir="W", strength="suggestion", mention="re_mention", refs=["A-r3-1:4"], quote="そこにはベンチ3を置く案"),
        U("B-r4-1", 1, "dist", N(B1), ref="T1", op=">=", v=5.0, mention="re_mention", refs=["B-in-1:1"], quote="希望の5mに届いていません"),
        U("B-r4-1", 2, "side", N(B1), ref=C, dir="W", mention="re_mention", refs=["B-r3-1:4"], quote="ベンチ1を西側に"),
        U("B-r4-1", 3, "sector", N(B3), ref="T1", dir="N", near=True, strength="suggestion", mention="re_mention", refs=["B-r2-1:4"],
          quote="ベンチ3を木1のすぐ北に"),
        U("B-r4-1", 4, "face_dir", N(B3), dir="S", strength="suggestion", mention="re_mention", refs=["B-r2-1:5"], quote="南向きで置く案"),
    ],
}
RG_REMARKS = {
    "s1_initial_partial": [
        {"utt": "A-r1-1", "kind": "concession", "on": "A-in-1:8", "proposal_id": "P001", "quote": "真北ではなく北西向きですが…私はこの向きで大丈夫です"},
        {"utt": "B-r1-1", "kind": "concession", "on": "B-in-2:4", "proposal_id": "P001", "quote": "西寄りの北西向きで、中央の方を見られるならいい"}],
    "s2_shared_row": [
        {"utt": "A-r1-1", "kind": "complaint (reason for the change request)", "quote": "今は3台とも広場の西寄りなので"},
        {"utt": "B-r2-1", "kind": "concession", "on": "B-in-1:4", "proposal_id": "P002", "quote": "間隔は希望していた6mより少し広いですが…大丈夫です"}],
    "s3_role_split": [
        {"utt": "A-r3-1", "kind": "concession", "on": "A-r1-1:5", "proposal_id": "P003", "quote": "木が真正面に見える向きが理想でしたが、今の少し斜めの向きでも構いません"}],
    "s5_clear_conflict": [
        {"utt": "A-r1-1", "kind": "conditional suggestion (not scored)", "quote": "西側にも席がほしいなら、別のベンチを動かす案も考えたいです"},
        {"utt": "B-r1-1", "kind": "conditional suggestion (not scored)", "quote": "木1のすぐ北に席を置くなら、別のベンチを南向きに置くのはどうでしょう"},
        {"utt": "A-r2-1", "kind": "conditional suggestion (not scored)", "quote": "西側にも席がほしいなら、ベンチ2か3を西に移す案はどうでしょうか"}],
}
