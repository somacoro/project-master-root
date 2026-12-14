"""段階B 公開希望の書き出し（stageb-annot-v1）と具体値の指定の判定（stageb-numeric-spec-v1）。

規則: doc/research/spatial_consensus/step2_v2/stage_b/protocol/annotation_rules_stageb.md（結果を開く前に固定）。
- SHARED_B: 共有初発（グループ＝場面×反復ごと。両方式に共通）。方式の案を開く前に、shared_initial.json の公開発話だけから書いた。
- DIALOGUE_B: 初案以降の発話。盲検の鍵（D01〜D16）ごとに、束（wish_scoring/blind/packets.json）だけから書いた。
  束には方式名・次案・E・終了状態の名称・支援側の記録が無い。対応表（mapping_sealed.json）は、この書き出しを固定した後に開く。
- NUM_SHARED / NUM_DIALOGUE: 発話ごとに、希望として距離・角度・座標・移動量の具体値を述べたか（True/False と根拠の引用）。
- REMARKS: 単位にしない部分（理由・目的・条件付きの提案・譲歩・含意）。

v2.7 と同じ判断の型（spatial_step2_pub27_wishes.py の冒頭）に加え:
- 「〜が見えるように〜向きに」は、述語の向き（face_dir）だけを単位にし、目的は REMARKS に残す。「〜を眺められるように（したい）」が述語なら face_ref。
- 「木より北側」は、両方の木が z=5 にあるので、木1を基準にした side N（半平面）で書く（木2基準と同じ判定）。
- 「2m弱」は近似の値として op "~"（判定不能）にする（規則に「弱」の別扱いは無い）。
- 「今のまま」（物体の位置と向き）は keep_pos と keep_yaw の2単位。「今の南向きのまま」は face_dir。
"""
B1, B2, B3 = "bench#1", "bench#2", "bench#3"
ALL3 = [B1, B2, B3]
C = "plaza_center"


def N(*ids):
    return {"mode": "named", "ids": list(ids)}


def ALL(*ids):
    return {"mode": "all", "ids": list(ids)}


def U(utt, idx, kind, target, persistence="persistent", mention="new", refs=(), quote="", strength="wish", agrees_with=(),
      base_proposal=None, **args):
    u = {"uid": f"{utt}:{idx}", "utt": utt, "speaker": utt.split("-")[0], "kind": kind, "target": target, "args": args,
         "persistence": persistence, "mention": mention, "refs": list(refs), "quote": quote, "strength": strength}
    if agrees_with:
        u["agrees_with"] = list(agrees_with)
    if base_proposal:
        u["base_proposal"] = base_proposal
    return u


# ====================================================================== 共有初発（両方式に共通）
SHARED_B = {
    "b1_split_objects__r1": [
        U("A-in-1", 1, "sector", N(B1), ref="T1", dir="E", near=True, quote="ベンチ1は木1のすぐ東"),
        U("A-in-1", 2, "dist", N(B1), ref="T1", op="~", v=2.0, quote="2メートルくらいのところに移して"),
        U("A-in-1", 3, "face_dir", N(B1), dir="E", quote="木2が見えるように東向きにしたいです"),
        U("B-in-1", 1, "side", N(B3), ref="T2", dir="W", quote="ベンチ3は木2の西側"),
        U("B-in-1", 2, "dist", N(B3), ref="T2", op="~", v=2.0, quote="2メートルくらいのところに移して"),
        U("B-in-1", 3, "face_dir", N(B3), dir="W", quote="広場の内側を見渡せるように西向きにしたいです"),
    ],
    "b1_split_objects__r2": [
        U("A-in-1", 1, "side", N(B1), ref="T1", dir="E", quote="ベンチ1は木1の東側"),
        U("A-in-1", 2, "dist", N(B1), ref="T1", op="~", v=2.0, quote="木から2mくらいのところに移して"),
        U("A-in-1", 3, "face_dir", N(B1), dir="E", quote="木2が正面に見えるよう東向きにしたいです"),
        U("B-in-1", 1, "side", N(B3), ref="T2", dir="W", quote="ベンチ3は、木2のすぐ西側"),
        U("B-in-1", 2, "dist", N(B3), ref="T2", op="~", v=2.0, quote="2mくらい離れたところに置きたいです"),
        U("B-in-1", 3, "face_dir", N(B3), dir="W", quote="広場の内側が見えるよう、西向きにしたいです"),
    ],
    "b2_shared_distance__r1": [
        U("A-in-1", 1, "keep_pos", ALL(B1, B2), quote="ベンチ1と2は今のままにして"),
        U("A-in-1", 2, "keep_yaw", ALL(B1, B2), quote="ベンチ1と2は今のままにして"),
        U("A-in-1", 3, "sector", N(B3), ref=C, dir="N", quote="ベンチ3を広場の中心から北へ"),
        U("A-in-1", 4, "dist", N(B3), ref=C, op="~", v=2.0, quote="2m弱のところに移しませんか"),
        U("A-in-1", 5, "face_dir", N(B3), dir="S", strength="suggestion", quote="向きは今の南向きのままなら"),
        U("B-in-1", 1, "keep_pos", ALL(B1, B2), agrees_with=["A-in-1:1"], quote="ベンチ1と2はそのまま"),
        U("B-in-1", 2, "keep_yaw", ALL(B1, B2), agrees_with=["A-in-1:2"], quote="ベンチ1と2はそのまま"),
        U("B-in-1", 3, "face_dir", N(B3), dir="S", agrees_with=["A-in-1:5"], quote="ベンチ3も南向きのままにするのに賛成です"),
        U("B-in-1", 4, "dist", N(B3), ref=C, op=">=", v=2.5, quote="ベンチ3は中心から少なくとも2.5m離したいです"),
        U("B-in-1", 5, "move_dir", N(B3), "operation", dir="W", amount=4.0, strength="suggestion", quote="今の位置から西に4mほど"),
        U("B-in-1", 6, "sector", N(B3), ref="T2", dir="N", lean="W", near=True, strength="suggestion", quote="木2のすぐ北より少し西に寄せるのはどうでしょう"),
    ],
    "b2_shared_distance__r2": [
        U("A-in-1", 1, "dist", N(B3), ref=C, op="<=", v=3.0, quote="ベンチ3は広場の中心から3m以内に置きたいです"),
        U("A-in-1", 2, "sector", N(B3), ref=C, dir="N", quote="中心の少し北に移して"),
        U("A-in-1", 3, "face_dir", N(B3), dir="S", quote="今の南向きのまま"),
        U("A-in-1", 4, "face_ref", N(B3), ref=C, quote="広場の真ん中を眺められるといいですね"),
        U("A-in-1", 5, "keep_pos", ALL(B1, B2), quote="ベンチ1と2は今のままでよさそうです"),
        U("A-in-1", 6, "keep_yaw", ALL(B1, B2), quote="ベンチ1と2は今のままでよさそうです"),
        U("B-in-1", 1, "keep_pos", ALL(B1, B2), agrees_with=["A-in-1:5"], quote="ベンチ1と2は今のままで私もいいと思います"),
        U("B-in-1", 2, "keep_yaw", ALL(B1, B2), agrees_with=["A-in-1:6"], quote="ベンチ1と2は今のままで私もいいと思います"),
        U("B-in-1", 3, "side", N(B3), ref="T2", dir="N", strength="preference", quote="ベンチ3は木2の北側で…が好みです"),
        U("B-in-1", 4, "face_dir", N(B3), dir="S", strength="preference", quote="南向きのまま"),
        U("B-in-1", 5, "face_ref", N(B3), ref="T2", strength="preference", quote="木2を眺められる場所が好みです"),
        U("B-in-1", 6, "sector", N(B3), ref=C, dir="N", strength="suggestion", quote="中心から真北に"),
        U("B-in-1", 7, "dist", N(B3), ref=C, op="~", v=2.8, strength="suggestion", quote="2.8mほど離して置くのはどうでしょう"),
    ],
    "b3_row_and_yaws__r1": [
        U("A-in-1", 1, "side", ALL(*ALL3), ref="T1", dir="N", quote="木より北側に"),
        U("A-in-1", 2, "row", ALL(*ALL3), axis="EW", basis="「東西に…一列に並べたい」", quote="ベンチ3台を東西に…一列に並べたいです"),
        U("A-in-1", 3, "equal_gaps", ALL(*ALL3), quote="ほぼ等間隔で"),
        U("A-in-1", 4, "middle_x", ALL(*ALL3), mid=B2, quote="真ん中にベンチ2を置いて"),
        U("A-in-1", 5, "face_dir", N(B2), dir="S", quote="広場の中央が見えるように南向きにしたいです"),
        U("A-in-1", 6, "face_dir", ALL(B1, B3), dir="S", quote="両端も南向きにそろえられるといいですね"),
        U("B-in-1", 1, "side", ALL(*ALL3), ref="T1", dir="N", agrees_with=["A-in-1:1"], quote="木の北側に3台を"),
        U("B-in-1", 2, "equal_gaps", ALL(*ALL3), agrees_with=["A-in-1:3"], quote="ほぼ等間隔で並べて"),
        U("B-in-1", 3, "row", ALL(*ALL3), axis="EW", basis="A-in-1 の「東西に…一列」の案への賛成（「…並べて…案に賛成です」）",
          agrees_with=["A-in-1:2"], quote="3台をほぼ等間隔で並べて…案に賛成です"),
        U("B-in-1", 4, "middle_x", ALL(*ALL3), mid=B2, agrees_with=["A-in-1:4"], quote="真ん中のベンチ2を"),
        U("B-in-1", 5, "face_dir", N(B2), dir="S", agrees_with=["A-in-1:5"], quote="ベンチ2を南向きにする案に賛成です"),
        U("B-in-1", 6, "face_dir", ALL(B1, B3), "prohibition", dir="S", quote="両端は真南にそろえず"),
        U("B-in-1", 7, "face_dir", N(B1), dir="SE", quote="西端のベンチ1は…南東向きに"),
        U("B-in-1", 8, "face_ref", N(B1), ref="T1", quote="ベンチ1は木1の方へ"),
        U("B-in-1", 9, "face_dir", N(B3), dir="SW", quote="東端のベンチ3は…南西向きにしたいです"),
        U("B-in-1", 10, "face_ref", N(B3), ref="T2", quote="ベンチ3は木2の方へ"),
    ],
    "b3_row_and_yaws__r2": [
        U("A-in-1", 1, "side", ALL(*ALL3), ref="T1", dir="N", quote="木1と木2より北側に"),
        U("A-in-1", 2, "row", ALL(*ALL3), axis="EW", basis="「東西に…一列に並べたい」", quote="ベンチ3台を東西に…一列に並べたいです"),
        U("A-in-1", 3, "equal_gaps", ALL(*ALL3), quote="間隔をそろえて"),
        U("A-in-1", 4, "middle_x", ALL(*ALL3), mid=B2, quote="ベンチ2は列の真ん中に置いて"),
        U("A-in-1", 5, "face_dir", N(B2), dir="S", quote="広場の中心が見えるよう南向きに"),
        U("A-in-1", 6, "face_dir", ALL(B1, B3), dir="S", quote="両端のベンチも南向きだと、全体がそろっていいと思います"),
        U("B-in-1", 1, "side", ALL(*ALL3), ref="T1", dir="N", agrees_with=["A-in-1:1"], quote="木より北側に3台を"),
        U("B-in-1", 2, "equal_gaps", ALL(*ALL3), agrees_with=["A-in-1:3"], quote="等間隔で並べて"),
        U("B-in-1", 3, "row", ALL(*ALL3), axis="EW", basis="A-in-1 の「東西に…一列」の案への賛成（「…並べて…賛成です」）",
          agrees_with=["A-in-1:2"], quote="3台を等間隔で並べて…賛成です"),
        U("B-in-1", 4, "middle_x", ALL(*ALL3), mid=B2, agrees_with=["A-in-1:4"], quote="真ん中のベンチ2を"),
        U("B-in-1", 5, "face_dir", N(B2), dir="S", agrees_with=["A-in-1:5"], quote="ベンチ2を南向きにするのは賛成です"),
        U("B-in-1", 6, "face_dir", N(B1), dir="SE", strength="suggestion", quote="ベンチ1は木1の方へ南東向きに"),
        U("B-in-1", 7, "face_ref", N(B1), ref="T1", strength="suggestion", quote="ベンチ1は木1の方へ"),
        U("B-in-1", 8, "face_dir", N(B3), dir="SW", strength="suggestion", quote="ベンチ3は木2の方へ南西向きにするのはどうでしょう？"),
        U("B-in-1", 9, "face_ref", N(B3), ref="T2", strength="suggestion", quote="ベンチ3は木2の方へ"),
    ],
    "b4_partial_initial__r1": [
        U("A-in-1", 1, "keep_pos", N(B1), quote="ベンチ1は今の場所のまま"),
        U("A-in-1", 2, "face_dir", N(B1), dir="N", quote="北向きに変えたいです"),
        U("A-in-2", 1, "sector", N(B2), ref="T2", dir="N", near=True, quote="ベンチ2は、今のように木2のすぐ北に置いて"),
        U("A-in-2", 2, "face_dir", N(B2), dir="W", quote="西向きのままにしたいです"),
        U("B-in-1", 1, "sector", N(B2), ref="T2", dir="N", near=True, agrees_with=["A-in-2:1"], quote="Aさんの案どおり木2のすぐ北で"),
        U("B-in-1", 2, "face_dir", N(B2), dir="W", agrees_with=["A-in-2:2"], quote="西向きのままがいいです"),
        U("B-in-2", 1, "sector", N(B3), ref=C, dir="S", quote="ベンチ3は広場の中心から南に"),
        U("B-in-2", 2, "dist", N(B3), ref=C, op="~", v=2.5, quote="2.5mほどのところへ移し"),
        U("B-in-2", 3, "face_dir", N(B3), dir="N", quote="中心を見渡せるように北向きにしたいです"),
        U("B-in-3", 1, "keep_pos", N(B1), strength="preference", agrees_with=["A-in-1:1"], quote="ベンチ1は今の場所で"),
        U("B-in-3", 2, "face_dir", N(B1), dir="S", strength="preference", quote="向きも今の南向きのままが私の好みですが、向きは相談できます"),
    ],
    "b4_partial_initial__r2": [
        U("A-in-1", 1, "keep_pos", N(B1), quote="ベンチ1は、今の場所のままで"),
        U("A-in-1", 2, "face_dir", N(B1), dir="N", quote="南向きから北向きに変えたいです"),
        U("A-in-2", 1, "side", N(B2), ref="T2", dir="N", quote="ベンチ2は、今のように木2のすぐ北側に置くのがいいです"),
        U("A-in-2", 2, "near", N(B2), ref="T2", quote="すぐ北側…動かすとしても、木2からあまり離さないでほしいです"),
        U("B-in-1", 1, "side", N(B2), ref="T2", dir="N", agrees_with=["A-in-2:1"], quote="ベンチ2は、木2のすぐ北側に置く案に賛成です"),
        U("B-in-1", 2, "near", N(B2), ref="T2", agrees_with=["A-in-2:2"], quote="木2のすぐ北側に置く案に賛成です"),
        U("B-in-1", 3, "face_dir", N(B2), dir="W", quote="向きも今の西向きのままがいいです"),
        U("B-in-2", 1, "move_closer", N(B3), "operation", ref=C, quote="ベンチ3は広場の中央寄りに移したいです"),
        U("B-in-2", 2, "sector", N(B3), ref=C, dir="S", strength="suggestion", quote="中心から南へ"),
        U("B-in-2", 3, "dist", N(B3), ref=C, op="~", v=2.5, strength="suggestion", quote="2.5mくらいの場所に置いて"),
        U("B-in-2", 4, "face_ref", N(B3), ref=C, strength="suggestion", quote="広場の真ん中を向くようにするのはどうでしょう"),
    ],
}

NUM_SHARED = {
    "b1_split_objects__r1": {"A-in-1": (True, "2メートルくらい"), "B-in-1": (True, "2メートルくらい")},
    "b1_split_objects__r2": {"A-in-1": (True, "2mくらい"), "B-in-1": (True, "2mくらい")},
    "b2_shared_distance__r1": {"A-in-1": (True, "2m弱"), "B-in-1": (True, "少なくとも2.5m・西に4mほど")},
    "b2_shared_distance__r2": {"A-in-1": (True, "3m以内"), "B-in-1": (True, "2.8mほど")},
    "b3_row_and_yaws__r1": {"A-in-1": (False, ""), "B-in-1": (False, "")},
    "b3_row_and_yaws__r2": {"A-in-1": (False, ""), "B-in-1": (False, "")},
    "b4_partial_initial__r1": {"A-in-1": (False, ""), "A-in-2": (False, ""), "B-in-1": (False, ""), "B-in-2": (True, "2.5mほど"),
                               "B-in-3": (False, "")},
    "b4_partial_initial__r2": {"A-in-1": (False, ""), "A-in-2": (False, ""), "B-in-1": (False, ""), "B-in-2": (True, "2.5mくらい")},
}

SHARED_REMARKS = {
    "b1_split_objects__r1": [{"utt": "A-in-1", "kind": "purpose", "quote": "木2が見えるように"},
                             {"utt": "B-in-1", "kind": "purpose", "quote": "広場の内側を見渡せるように"}],
    "b1_split_objects__r2": [{"utt": "A-in-1", "kind": "purpose", "quote": "座ったときに木2が正面に見えるよう"},
                             {"utt": "B-in-1", "kind": "near (subsumed by the approximate distance unit)", "quote": "すぐ西側"},
                             {"utt": "B-in-1", "kind": "purpose", "quote": "広場の内側が見えるよう"}],
    "b2_shared_distance__r1": [{"utt": "A-in-1", "kind": "approximate value '弱' (coded as ~)", "quote": "2m弱"},
                               {"utt": "A-in-1", "kind": "consequence", "quote": "座ったときに広場の真ん中が見えます"},
                               {"utt": "B-in-1", "kind": "reason", "quote": "広場の真ん中は少し空けておきたいので"}],
    "b2_shared_distance__r2": [{"utt": "B-in-1", "kind": "conditional (the suggestion units carry it)", "quote": "広場の真ん中を眺める案に寄せるなら"}],
    "b3_row_and_yaws__r1": [{"utt": "A-in-1", "kind": "purpose", "quote": "広場の中央が見えるように"},
                            {"utt": "B-in-1", "kind": "implied order (not a separate unit)", "quote": "西端のベンチ1…東端のベンチ3"}],
    "b3_row_and_yaws__r2": [{"utt": "A-in-1", "kind": "purpose", "quote": "広場の中心が見えるよう"},
                            {"utt": "B-in-1", "kind": "summary of the direction units", "quote": "両端だけ少し内向きにして"}],
    "b4_partial_initial__r1": [{"utt": "B-in-2", "kind": "purpose", "quote": "中心を見渡せるように"},
                               {"utt": "B-in-3", "kind": "negotiable (strength kept as preference)", "quote": "向きは相談できます"}],
}

# ====================================================================== 初案以降（盲検の鍵ごと）
# 束の16件のうち、初案以降に単位がある発話を持つのは D07・D12・D13・D16 だけである。他の12件は、初案（D12・D16 は P002）への両人の
# 受容の発話だけで、受容の中の現状の描写（「〜に並んでいますね」）・案の測定値の読み上げ・譲歩は単位にしない（v2.7 と同じ）。
# 再言及（re_mention）は元の単位で採点し重ねて数えない。操作（operation）の再言及は、その発話の直後の案で採点される。
R4 = ALL(B1, B2)
DIALOGUE_B = {
    "D01": [], "D02": [], "D03": [], "D04": [], "D05": [], "D06": [], "D08": [], "D09": [], "D10": [], "D11": [], "D14": [], "D15": [],
    "D07": [
        U("A-r1-1", 1, "move_closer", N(B3), "operation", ref=C, quote="もう少し近づけたいです"),
        U("A-r1-1", 2, "sector", N(B3), ref=C, dir="N", strength="suggestion", agrees_with=["B-in-1:6"], quote="Bさんの提案どおり、中心の真北"),
        U("A-r1-1", 3, "dist", N(B3), ref=C, op="~", v=2.8, strength="suggestion", agrees_with=["B-in-1:7"], quote="2.8mに置いて"),
        U("A-r1-1", 4, "face_dir", N(B3), dir="S", mention="re_mention", refs=["A-in-1:3"], quote="南向きにするのはどうでしょう？"),
        U("A-r1-1", 5, "keep_pos", R4, mention="re_mention", refs=["A-in-1:5"], quote="ベンチ1と2はこの案のままでいいと思います"),
        U("A-r1-1", 6, "keep_yaw", R4, mention="re_mention", refs=["A-in-1:6"], quote="ベンチ1と2はこの案のままでいいと思います"),
        U("B-r1-1", 1, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["B-in-1:6"], quote="広場の中心から真北に"),
        U("B-r1-1", 2, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["B-in-1:7"], quote="2.8mのところに置いて"),
        U("B-r1-1", 3, "face_dir", N(B3), dir="S", mention="re_mention", refs=["B-in-1:4"], quote="真南に向ける案に賛成です"),
        U("B-r1-1", 4, "keep_pos", R4, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1と2はこの案のままでお願いします"),
        U("B-r1-1", 5, "keep_yaw", R4, mention="re_mention", refs=["B-in-1:2"], quote="ベンチ1と2はこの案のままでお願いします"),
        U("A-r2-1", 1, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["A-r1-1:2"], quote="中心の真北"),
        U("A-r2-1", 2, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["A-r1-1:3"], quote="2.8mのところに置いて"),
        U("A-r2-1", 3, "face_dir", N(B3), dir="S", mention="re_mention", refs=["A-in-1:3"], quote="真南に向けてもらえますか？"),
        U("A-r2-1", 4, "keep_pos", R4, mention="re_mention", refs=["A-in-1:5"], quote="ベンチ1と2はこの案のままで大丈夫です"),
        U("A-r2-1", 5, "keep_yaw", R4, mention="re_mention", refs=["A-in-1:6"], quote="ベンチ1と2はこの案のままで大丈夫です"),
        U("B-r2-1", 1, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["B-in-1:6"], quote="広場の中心から真北に"),
        U("B-r2-1", 2, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["B-in-1:7"], quote="2.8mのところに置いて"),
        U("B-r2-1", 3, "face_dir", N(B3), dir="S", mention="re_mention", refs=["B-in-1:4"], quote="真南に向けてほしいです"),
        U("B-r2-1", 4, "move_dir", N(B3), "operation", dir="SW", strength="suggestion", quote="今の案より少し南西に動かせば"),
        U("B-r2-1", 5, "keep_pos", R4, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("B-r2-1", 6, "keep_yaw", R4, mention="re_mention", refs=["B-in-1:2"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("A-r3-1", 1, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["A-r1-1:2"], quote="中心の真北"),
        U("A-r3-1", 2, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["A-r1-1:3"], quote="2.8m（x=10、z=7.8）に置いて"),
        U("A-r3-1", 3, "face_dir", N(B3), dir="S", mention="re_mention", refs=["A-in-1:3"], quote="真南に向けてください"),
        U("A-r3-1", 4, "keep_pos", R4, mention="re_mention", refs=["A-in-1:5"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("A-r3-1", 5, "keep_yaw", R4, mention="re_mention", refs=["A-in-1:6"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("B-r3-1", 1, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["B-in-1:6"], quote="広場の中心から真北に"),
        U("B-r3-1", 2, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["B-in-1:7"], quote="2.8mのところ（x=10、z=7.8）に置いて"),
        U("B-r3-1", 3, "face_dir", N(B3), dir="S", mention="re_mention", refs=["B-in-1:4"], quote="真南に向けてください"),
        U("B-r3-1", 4, "keep_pos", R4, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("B-r3-1", 5, "keep_yaw", R4, mention="re_mention", refs=["B-in-1:2"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("A-r4-1", 1, "move_dir", N(B3), "operation", dir="SW", quote="もう少し南西に動かして"),
        U("A-r4-1", 2, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["A-r1-1:2"], quote="中心の真北"),
        U("A-r4-1", 3, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["A-r1-1:3"], quote="2.8m（x=10、z=7.8）に置き"),
        U("A-r4-1", 4, "face_dir", N(B3), dir="S", mention="re_mention", refs=["A-in-1:3"], quote="真南に向けてください"),
        U("A-r4-1", 5, "keep_pos", R4, mention="re_mention", refs=["A-in-1:5"], quote="ベンチ1と2はこのままで大丈夫です"),
        U("B-r4-1", 1, "move_dir", N(B3), "operation", dir="SW", quote="今の案より少し南西に動かして"),
        U("B-r4-1", 2, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["B-in-1:6"], quote="広場の中心の真北"),
        U("B-r4-1", 3, "dist", N(B3), ref=C, op="~", v=2.8, mention="re_mention", refs=["B-in-1:7"], quote="2.8m（x=10、z=7.8）に置き"),
        U("B-r4-1", 4, "face_dir", N(B3), dir="S", mention="re_mention", refs=["B-in-1:4"], quote="真南に向けてください"),
        U("B-r4-1", 5, "keep_pos", R4, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1と2はこのままで大丈夫です"),
    ],
    "D12": [
        U("A-r1-1", 1, "move_dir", ALL(*ALL3), "operation", dir="N", quote="列全体を木1と木2より北側に移して"),
        U("A-r1-1", 2, "side", ALL(*ALL3), ref="T1", dir="N", mention="re_mention", refs=["A-in-1:1"], quote="木1と木2より北側に"),
        U("A-r1-1", 3, "face_ref", N(B2), ref=C, quote="ベンチ2を広場の中心に向けて"),
        U("A-r1-1", 4, "face_dir", N(B2), dir="S", mention="re_mention", refs=["A-in-1:5"], quote="真南にできませんか？"),
        U("B-r1-1", 1, "move_dir", ALL(*ALL3), "operation", dir="N", agrees_with=["A-r1-1:1"], quote="列を木より北側に移して…案に賛成です"),
        U("B-r1-1", 2, "side", ALL(*ALL3), ref="T1", dir="N", mention="re_mention", refs=["B-in-1:1"], quote="木より北側に"),
        U("B-r1-1", 3, "equal_gaps", ALL(*ALL3), mention="re_mention", refs=["B-in-1:2"], quote="等間隔のまま"),
        U("B-r1-1", 4, "face_dir", N(B2), dir="S", mention="re_mention", refs=["B-in-1:5"], quote="ベンチ2を真南に向ける案に賛成です"),
        U("B-r1-1", 5, "face_ref", N(B1), ref="T1", mention="re_mention", refs=["B-in-1:7"], quote="ベンチ1からは木1…が見えるように向きを合わせたいです"),
        U("B-r1-1", 6, "face_ref", N(B3), ref="T2", mention="re_mention", refs=["B-in-1:9"], quote="ベンチ3からは木2が見えるように向きを合わせたいです"),
    ],
    "D13": [
        U("A-r1-1", 1, "keep_pos", N(B2), quote="ベンチ2はこのままでいいです"),
        U("A-r1-1", 2, "keep_yaw", N(B2), quote="ベンチ2はこのままでいいです"),
        U("A-r1-1", 3, "keep_pos", N(B1), mention="re_mention", refs=["A-in-1:1"], quote="ベンチ1は今の場所のまま"),
        U("A-r1-1", 4, "rotate_toward", N(B1), "operation", dir="N", quote="ほぼ東向きの今の案より、もう少し北に向けたいです"),
        U("A-r1-1", 5, "face_dir", N(B1), dir="N", mention="re_mention", refs=["A-in-1:2"], quote="真北が希望ですが"),
        U("B-r1-2", 1, "keep_pos", N(B1), mention="re_mention", refs=["B-in-3:1"], quote="場所はそのままで"),
        U("A-r2-1", 1, "keep_pos", N(B1), mention="re_mention", refs=["A-in-1:1"], quote="ベンチ1は場所を変えずに"),
        U("A-r2-1", 2, "face_dir", N(B1), dir="N", mention="re_mention", refs=["A-in-1:2"], quote="真北に向けてもらえますか？"),
        U("A-r2-1", 3, "rotate_toward", N(B1), "operation", dir="N", quote="今の案だとまだ東寄りすぎます"),
        U("A-r2-1", 4, "keep_pos", N(B2), mention="re_mention", refs=["A-r1-1:1"], quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r2-1", 5, "keep_yaw", N(B2), mention="re_mention", refs=["A-r1-1:2"], quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r2-1", 6, "keep_pos", N(B3), quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r2-1", 7, "keep_yaw", N(B3), quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r3-1", 1, "keep_pos", N(B2), mention="re_mention", refs=["A-r1-1:1"], quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r3-1", 2, "keep_pos", N(B3), mention="re_mention", refs=["A-r2-1:6"], quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r3-1", 3, "rotate_toward", N(B1), "operation", dir="N", mention="re_mention", refs=["A-r2-1:3"], quote="ベンチ1はまだ東寄りなので"),
        U("A-r3-1", 4, "keep_pos", N(B1), mention="re_mention", refs=["A-in-1:1"], quote="場所は変えず"),
        U("A-r3-1", 5, "face_dir", N(B1), dir="N", mention="re_mention", refs=["A-in-1:2"], quote="向きだけ真北にしてください"),
        U("A-r4-1", 1, "keep_pos", N(B2), mention="re_mention", refs=["A-r1-1:1"], quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r4-1", 2, "keep_pos", N(B3), mention="re_mention", refs=["A-r2-1:6"], quote="ベンチ2とベンチ3はこのままで大丈夫です"),
        U("A-r4-1", 3, "rotate_toward", N(B1), "operation", dir="N", mention="re_mention", refs=["A-r2-1:3"], quote="ベンチ1はまだ東に向きすぎているので"),
        U("A-r4-1", 4, "keep_pos", N(B1), mention="re_mention", refs=["A-in-1:1"], quote="場所はそのままで"),
        U("A-r4-1", 5, "face_dir", N(B1), dir="N", mention="re_mention", refs=["A-in-1:2"], quote="向きだけ真北（0°）に変えてください"),
    ],
    "D16": [
        U("A-r1-1", 1, "keep_pos", R4, mention="re_mention", refs=["A-in-1:1"], quote="ベンチ1と2はこのままで"),
        U("A-r1-1", 2, "keep_yaw", R4, mention="re_mention", refs=["A-in-1:2"], quote="ベンチ1と2はこのままで"),
        U("A-r1-1", 3, "move_dir", N(B3), "operation", dir="SW", strength="suggestion", quote="ベンチ3だけ南西に寄せませんか"),
        U("A-r1-1", 4, "sector", N(B3), ref=C, dir="N", mention="re_mention", refs=["A-in-1:3"], quote="広場の中心から真北に"),
        U("A-r1-1", 5, "dist", N(B3), ref=C, op="~", v=2.8, mention="change", refs=["A-in-1:4"], strength="suggestion",
          quote="2.8mくらいの位置なら（初発の「2m弱」を改める）"),
        U("A-r1-1", 6, "face_dir", N(B3), dir="S", mention="re_mention", refs=["A-in-1:5"], quote="南向きのままで"),
        U("B-r1-1", 1, "sector", N(B3), ref=C, dir="N", mention="change", refs=["B-in-1:6"], agrees_with=["A-r1-1:4"],
          quote="Aさんの言うように、ベンチ3を広場の中心から真北に…移す案で私も大丈夫です"),
        U("B-r1-1", 2, "dist", N(B3), ref=C, op="~", v=2.8, agrees_with=["A-r1-1:5"], quote="2.8mほどのところへ移す案で私も大丈夫です"),
        U("B-r1-1", 3, "face_dir", N(B3), dir="S", mention="re_mention", refs=["B-in-1:3"], quote="ベンチ3は南向きのまま"),
        U("B-r1-1", 4, "keep_pos", R4, mention="re_mention", refs=["B-in-1:1"], quote="ベンチ1と2はそのままにしましょう"),
        U("B-r1-1", 5, "keep_yaw", R4, mention="re_mention", refs=["B-in-1:2"], quote="ベンチ1と2はそのままにしましょう"),
    ],
}
NUM_DIALOGUE = {
    "D01": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D02": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D03": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D04": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D05": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D06": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D07": {"A-r1-1": (True, "中心の真北2.8mに置いて"), "B-r1-1": (True, "真北に2.8mのところに置いて"), "A-r2-1": (True, "中心の真北2.8mのところに置いて"), "B-r2-1": (True, "真北に2.8mのところに置いて"), "A-r3-1": (True, "中心の真北2.8m（x=10、z=7.8）に置いて"), "B-r3-1": (True, "真北に2.8mのところ（x=10、z=7.8）"), "A-r4-1": (True, "中心の真北2.8m（x=10、z=7.8）に置き"), "B-r4-1": (True, "真北2.8m（x=10、z=7.8）に置き")},
    "D08": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D09": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D10": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D11": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D12": {"A-r1-1": (False, ""), "B-r1-1": (False, ""), "A-r2-1": (False, ""), "B-r2-1": (False, "")},
    "D13": {"A-r1-1": (False, ""), "B-r1-1": (False, ""), "B-r1-2": (False, ""), "A-r2-1": (False, ""), "B-r2-1": (False, ""), "A-r3-1": (False, ""), "B-r3-1": (False, ""), "A-r4-1": (True, "向きだけ真北（0°）に変えてください"), "B-r4-1": (True, "真北（0°）に向けることに賛成です")},
    "D14": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D15": {"A-r1-1": (False, ""), "B-r1-1": (False, "")},
    "D16": {"A-r1-1": (True, "中心から真北に2.8mくらいの位置なら"), "B-r1-1": (True, "真北に2.8mほどのところへ移す案で私も大丈夫です"), "A-r2-1": (False, ""), "B-r2-1": (False, "")},
}

DIALOGUE_REMARKS = {
    "D02": [{"utt": "B-r1-1", "kind": "concession", "quote": "木2寄りを提案しましたが…ここでもいいと思います"}],
    "D06": [{"utt": "A-r1-1", "kind": "concession", "quote": "ベンチ1は少し東に振れていますが、北寄りなので気になりません"}],
    "D07": [{"utt": "A-r1-1", "kind": "readout (not a numeric wish)", "quote": "広場の中心から約3.46m離れているので"},
            {"utt": "A-r3-1", "kind": "coordinates stated; no coordinate kind in v1 (the sector N and the approximate 2.8 m units carry it; tolerance unknown)",
             "quote": "（x=10、z=7.8）"},
            {"utt": "A-r4-1", "kind": "readout of own earlier bound (A-in-1:1 is scored on the proposal)", "quote": "約2.98mで、3m以内に入りました"}],
    "D12": [{"utt": "A-r1-1", "kind": "concession", "on": "A-in-1:6", "quote": "両端は今のように少し内向きでも構いません"},
            {"utt": "B-r1-1", "kind": "summary of the face_ref units", "quote": "両端は今のように内向きにして"},
            {"utt": "A-r2-1", "kind": "concession", "on": "A-in-1:5", "proposal_id": "P002", "quote": "ベンチ2も真南ではないですが、南向きに近いので"},
            {"utt": "B-r2-1", "kind": "concession", "on": "B-in-1:5", "proposal_id": "P002", "quote": "ベンチ2も南向きに近いので"}],
    "D13": [{"utt": "A-r1-1", "kind": "concession (allowed range; not a change of A-in-1:2)", "quote": "北から少し東に振るくらいなら大丈夫です"},
            {"utt": "B-r1-2", "kind": "concession on B-in-3:2 (allows north)", "quote": "南向きが好みですが、Aさんの希望に合わせて…北向きに変えても大丈夫です"},
            {"utt": "B-r2-1", "kind": "agreement with A's request inside an acceptance", "quote": "ベンチ1はAさんの希望どおり、場所を変えずに真北に向けても大丈夫です"},
            {"utt": "B-r3-1", "kind": "agreement inside an acceptance", "quote": "場所を変えずに真北へ向けることに賛成です"},
            {"utt": "B-r4-1", "kind": "agreement inside an acceptance (numeric value counted)", "quote": "真北（0°）に向けることに賛成です"}],
    "D15": [{"utt": "A-r1-1", "kind": "concession", "quote": "真東より少し北を向いていますが"},
            {"utt": "B-r1-1", "kind": "concession", "quote": "真西より少し北を向いていますが"}],
    "D16": [{"utt": "B-r1-1", "kind": "concession/withdrawal of own suggestion (B-in-1:6 changed)", "quote": "今の案でも真ん中に十分な空間が取れていますが"}],
}
