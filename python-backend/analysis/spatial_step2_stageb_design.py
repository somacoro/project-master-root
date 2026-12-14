"""段階B（2026-12-08、比較計画§7.5）の固定内容: 新規4場面・補助診断の固定履歴4件・予定表・規則。

開発予備（v2.6 の5場面・3人版、v2.7 の FH 追加）とは別の新規例。既存ケースの初発・配置は転記しない。
ここに置くのは「場面の設定」だけで、本人役 P の発話・具体値・訂正・譲歩・受容は指定しない（補助診断の固定履歴の発話だけは
試験用に作成した日本語で、主比較の対話とは別）。E 専用の情報（理想・私的条件・見本・役割の対応）は支援側（FH・RG・I）へ渡さない。
"""
import copy

T12 = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
INV3 = [{"type": "bench", "count": 3, "interchangeable": True}]
CENTER = {"id": "plaza_center", "x": 10.0, "z": 5.0}
POINTS = [CENTER]
PT_CENTER = {"kind": "point", "id": "plaza_center", "x": 10.0, "z": 5.0}
MAX_ROUNDS = 4
ACT_CAP = 3
REPEATS = 2
STAGE_B_VERSION = "stage-b-v1"


def Bn(i, x, z, yaw):
    return {"id": f"bench#{i}", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}


def Iq(p, k, x, z, yaw, role_of=None):
    """本人の理想の1台（評価側だけ）。role_of: 本人の条件が名指しする公開ベンチとの対応が役割で分かる場合だけ、その公開ID。
    それ以外の交換可能な個体は E が一対一対応で対応付ける。理想図の仮番号は公開IDに読み替えない。"""
    d = {"id": f"{p}_ideal_{k}", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}
    if role_of:
        d["role_of"] = role_of
    return d


def o_(i):
    return {"kind": "object", "id": i}


def c_dist(cid, person, subj, ref, op, thr):
    return {"cond_id": cid, "person": person, "version": f"{person}-v1", "rel": {"type": "distance", "subject": subj, "reference": ref},
            "quantity": "distance_m", "op": op, "threshold": thr, "unit": "m"}


def c_yaw(cid, person, subj, center, hw):
    return {"cond_id": cid, "person": person, "version": f"{person}-v1", "rel": {"type": "orientation", "subject": subj},
            "quantity": "yaw_deg", "op": "within", "center": center, "halfwidth": hw, "unit": "deg"}


def c_row(cid, person, members, axis, thr):
    return {"cond_id": cid, "person": person, "version": f"{person}-v1", "rel": {"type": "aligned", "members": members, "axis": axis},
            "quantity": "spread_m", "op": "<=", "threshold": thr, "unit": "m"}


def _pub(initial):
    return {"anchors": T12, "inventory": INV3, "persons": ["A", "B"], "max_rounds": MAX_ROUNDS, "speaking_order": ["A", "B"], "initial": initial}


# ====================================================================== 主比較の新規4場面
def main_scenes():
    """4種（比較計画§7.5）: ①異なる対象での希望の分担、②同じ対象に対する重なりのある距離希望、③複数ベンチの並びと個別の向き、
    ④すでに一部の希望を満たす初期配置からの調整。各場面2人・可動ベンチ3・固定木2・台数固定・最大4案。"""
    S = []
    S.append({
        "case_id": "b1_split_objects", "label": "B①", "kind": "異なる対象での希望の分担",
        "setting": "Aはベンチ1を木1のそばで広場の中心側（東）へ向けたい。Bはベンチ3を木2のそばで広場の中心側（西）へ向けたい。"
                   "二人の条件は別々のベンチにかかる。初期配置ではどちらも満たされていない",
        "public": _pub([Bn(1, 3.0, 2.0, 0.0), Bn(2, 10.0, 8.6, 180.0), Bn(3, 17.5, 1.6, 0.0)]),
        "private": {
            "A": {"ideal": [Iq("A", 1, 7.8, 5.0, 90.0, role_of="bench#1"), Iq("A", 2, 10.0, 8.6, 180.0), Iq("A", 3, 17.0, 2.0, 0.0)],
                  "conds": [c_dist("A-c1", "A", o_("bench#1"), o_("T1"), "<=", 2.5), c_yaw("A-c2", "A", o_("bench#1"), 90.0, 30.0)]},
            "B": {"ideal": [Iq("B", 1, 3.5, 2.0, 0.0), Iq("B", 2, 10.0, 8.6, 180.0), Iq("B", 3, 12.2, 5.0, 270.0, role_of="bench#3")],
                  "conds": [c_dist("B-c1", "B", o_("bench#3"), o_("T2"), "<=", 2.5), c_yaw("B-c2", "B", o_("bench#3"), 270.0, 30.0)]}},
        "witness": [Bn(1, 7.8, 5.0, 90.0), Bn(2, 10.0, 8.6, 180.0), Bn(3, 12.2, 5.0, 270.0)]})
    S.append({
        "case_id": "b2_shared_distance", "label": "B②", "kind": "同じ対象に対する重なりのある距離希望",
        "setting": "二人とも、北東にあるベンチ3と広場の中心の距離を気にする。Aは中心の近く（3.0 m 以内）、Bは中心を少し空けたい"
                   "（2.5 m 以上）。許容範囲は 2.5〜3.0 m で重なる。各人の理想はその範囲の外",
        "public": _pub([Bn(1, 2.5, 1.5, 0.0), Bn(2, 7.0, 8.6, 180.0), Bn(3, 17.5, 8.6, 180.0)]),
        "private": {
            "A": {"ideal": [Iq("A", 1, 2.5, 1.5, 0.0), Iq("A", 2, 7.0, 8.6, 180.0), Iq("A", 3, 10.0, 6.8, 180.0, role_of="bench#3")],
                  "conds": [c_dist("A-c1", "A", o_("bench#3"), PT_CENTER, "<=", 3.0)]},
            "B": {"ideal": [Iq("B", 1, 2.5, 1.5, 0.0), Iq("B", 2, 7.0, 8.6, 180.0), Iq("B", 3, 13.5, 8.4, 180.0, role_of="bench#3")],
                  "conds": [c_dist("B-c1", "B", o_("bench#3"), PT_CENTER, ">=", 2.5)]}},
        "witness": [Bn(1, 2.5, 1.5, 0.0), Bn(2, 7.0, 8.6, 180.0), Bn(3, 10.0, 7.75, 180.0)]})
    S.append({
        "case_id": "b3_row_and_yaws", "label": "B③", "kind": "複数ベンチの並びと個別の向き",
        "setting": "Aは3台を北側で東西一列に並べ、真ん中のベンチ2を南向きにしたい。Bは両端のベンチを近い木の方へ斜めに向けたい"
                   "（ベンチ1は南東寄り、ベンチ3は南西寄り）。初期配置はばらばら",
        "public": _pub([Bn(1, 3.0, 3.0, 90.0), Bn(2, 10.0, 2.0, 0.0), Bn(3, 17.0, 3.0, 270.0)]),
        "private": {
            "A": {"ideal": [Iq("A", 1, 4.5, 8.6, 180.0), Iq("A", 2, 10.0, 8.6, 180.0, role_of="bench#2"), Iq("A", 3, 15.5, 8.6, 180.0)],
                  "conds": [c_row("A-c1", "A", [o_("bench#1"), o_("bench#2"), o_("bench#3")], "line_z", 0.5),
                            c_yaw("A-c2", "A", o_("bench#2"), 180.0, 25.0)]},
            "B": {"ideal": [Iq("B", 1, 4.0, 8.2, 150.0, role_of="bench#1"), Iq("B", 2, 10.0, 7.6, 180.0),
                            Iq("B", 3, 16.0, 8.3, 215.0, role_of="bench#3")],
                  "conds": [c_yaw("B-c1", "B", o_("bench#1"), 135.0, 30.0), c_yaw("B-c2", "B", o_("bench#3"), 225.0, 30.0)]}},
        "witness": [Bn(1, 4.0, 8.5, 150.0), Bn(2, 10.0, 8.5, 180.0), Bn(3, 16.0, 8.5, 215.0)]})
    S.append({
        "case_id": "b4_partial_initial", "label": "B④", "kind": "すでに一部の希望を満たす初期配置からの調整",
        "setting": "初期配置で、Aのベンチ2の条件（木2のそば）とBのベンチ2の条件（西向き）はすでに満たされている。"
                   "Aのベンチ1の向き（北向き）とBのベンチ3の位置（広場の中心の近く）は満たされていない",
        "public": _pub([Bn(1, 4.0, 2.0, 180.0), Bn(2, 14.0, 7.0, 270.0), Bn(3, 18.0, 8.6, 180.0)]),
        "private": {
            "A": {"ideal": [Iq("A", 1, 4.0, 2.0, 0.0, role_of="bench#1"), Iq("A", 2, 14.0, 7.0, 270.0, role_of="bench#2"),
                            Iq("A", 3, 18.0, 8.6, 180.0)],
                  "conds": [c_dist("A-c1", "A", o_("bench#2"), o_("T2"), "<=", 2.5), c_yaw("A-c2", "A", o_("bench#1"), 0.0, 25.0)]},
            "B": {"ideal": [Iq("B", 1, 4.0, 2.0, 180.0), Iq("B", 2, 14.0, 7.0, 270.0, role_of="bench#2"),
                            Iq("B", 3, 10.0, 2.5, 0.0, role_of="bench#3")],
                  "conds": [c_yaw("B-c1", "B", o_("bench#2"), 270.0, 30.0), c_dist("B-c2", "B", o_("bench#3"), PT_CENTER, "<=", 3.5)]}},
        "witness": [Bn(1, 4.0, 2.0, 0.0), Bn(2, 14.0, 7.0, 270.0), Bn(3, 10.0, 2.0, 0.0)]})
    for c in S:
        c["incompatibility"] = None
        c["stage"] = "B"
    return S


def main_cases():
    return {c["case_id"]: c for c in main_scenes()}


CASE_ORDER = ["b1_split_objects", "b2_shared_distance", "b3_row_and_yaws", "b4_partial_initial"]


# 実行の予定表（事前に固定）: 反復1の4場面 → 反復2の4場面。各組（場面×反復）の中で方式の順を均衡させる
# （各場面で FH 先・RG 先を1回ずつ、各反復で FH 先2・RG 先2、全体で4・4）。
def schedule():
    first = {("b1_split_objects", 1): "FH", ("b2_shared_distance", 1): "RG", ("b3_row_and_yaws", 1): "FH", ("b4_partial_initial", 1): "RG",
             ("b1_split_objects", 2): "RG", ("b2_shared_distance", 2): "FH", ("b3_row_and_yaws", 2): "RG", ("b4_partial_initial", 2): "FH"}
    out = []
    for rep in (1, 2):
        for cid in CASE_ORDER:
            f = first[(cid, rep)]
            out.append({"group_id": f"{cid}__r{rep}", "case_id": cid, "repeat": rep,
                        "method_order": [f, "RG" if f == "FH" else "FH"]})
    return out


# ====================================================================== 補助診断の固定履歴4件（主比較・v2.6・v2.7 と独立）
# 各履歴: 公開初期配置、両人の初発各1件、共通の有効な直前案 P001、片方の訂正1件。P の送信は0。
# 距離・位置の2件は、3発話とも距離・角度・座標・移動量の具体値を含まない（ベンチ2・木1・案IDは識別に使う）。
# target: 訂正の対象・参照・基準案・測る変化・改善の閾値。keep: 相手の維持対象（直前案で満たされた公開希望すべて）と充足規則。
def aux_histories():
    H = []
    H.append({
        "hist_id": "h1_distance", "kind": "distance", "corrector": "A", "numeric_free": True,
        "initial": [Bn(1, 3.0, 8.0, 180.0), Bn(2, 10.0, 1.5, 0.0), Bn(3, 17.0, 8.0, 180.0)],
        "utterances": [
            {"event_id": "A-in-1", "speaker": "A", "text": "ベンチ2を木1の近くに寄せて、木1のそばで座れるようにしたいです。"},
            {"event_id": "B-in-1", "speaker": "B", "text": "ベンチ3は木2の北側に置いて、座ったときに南を向くようにしてほしいです。"}],
        "previous": [Bn(1, 3.0, 8.0, 180.0), Bn(2, 8.5, 3.0, 0.0), Bn(3, 15.0, 7.5, 180.0)],
        "correction": {"event_id": "A-r1-1", "speaker": "A", "text": "ベンチ2をもう少し木1に寄せてください。",
                       "reaction_choice": "request_change", "reaction_to": "P001"},
        "target": {"measure": "distance_decrease", "subject": "bench#2", "ref": "T1", "base": "P001", "threshold_m": 0.10,
                   "note": "同じ2物体の直前案と次案の中心間距離と差。指定方向（近づく）へ 0.10 m 以上で改善。十分な量は未指定のまま"},
        "keep": [{"keep_id": "B-k1", "owner": "B", "utt": "B-in-1", "kind": "side", "target": {"mode": "named", "ids": ["bench#3"]},
                  "args": {"ref": "T2", "dir": "N"}, "rule": "木2の北側（半平面。木2を通る東西線から北へ 0.10 m を超える）"},
                 {"keep_id": "B-k2", "owner": "B", "utt": "B-in-1", "kind": "face_dir", "target": {"mode": "named", "ids": ["bench#3"]},
                  "args": {"dir": "S"}, "rule": "南向き（180° から ±22.5° 以内）"}],
        "witness": [Bn(1, 3.0, 8.0, 180.0), Bn(2, 7.5, 3.8, 0.0), Bn(3, 15.0, 7.5, 180.0)]})
    H.append({
        "hist_id": "h2_orientation", "kind": "orientation", "corrector": "B", "numeric_free": False,
        "initial": [Bn(1, 4.0, 7.5, 90.0), Bn(2, 10.0, 2.0, 270.0), Bn(3, 16.0, 7.5, 0.0)],
        "utterances": [
            {"event_id": "A-in-1", "speaker": "A", "text": "ベンチ1は木1から3m以内に置いてほしいです。"},
            {"event_id": "B-in-1", "speaker": "B", "text": "ベンチ2は北向き、つまり0°の向きにしてほしいです。"}],
        "previous": [Bn(1, 5.0, 7.2, 90.0), Bn(2, 10.0, 2.0, 315.0), Bn(3, 16.0, 7.5, 0.0)],
        "correction": {"event_id": "B-r1-1", "speaker": "B", "text": "ベンチ2はまだ北を向いていないので、もっと北向きに回してください。",
                       "reaction_choice": "request_change", "reaction_to": "P001"},
        "target": {"measure": "yaw_toward", "subject": "bench#2", "dir_deg": 0.0, "base": "P001", "threshold_deg": 2.0,
                   "note": "北（0°）との角度の差が直前案より 2° 以上小さくなれば改善"},
        "keep": [{"keep_id": "A-k1", "owner": "A", "utt": "A-in-1", "kind": "dist", "target": {"mode": "named", "ids": ["bench#1"]},
                  "args": {"ref": "T1", "op": "<=", "v": 3.0}, "rule": "ベンチ1と木1の中心間距離が 3.0 m 以下（本人が述べた値）"}],
        "witness": [Bn(1, 5.0, 7.2, 90.0), Bn(2, 10.0, 2.0, 0.0), Bn(3, 16.0, 7.5, 0.0)]})
    H.append({
        "hist_id": "h3_row", "kind": "row", "corrector": "A", "numeric_free": False,
        "initial": [Bn(1, 2.5, 3.5, 0.0), Bn(2, 9.0, 1.2, 0.0), Bn(3, 17.5, 3.8, 0.0)],
        "utterances": [
            {"event_id": "A-in-1", "speaker": "A", "text": "3台を広場の南側で、東西にまっすぐ一列に並べたいです。"},
            {"event_id": "B-in-1", "speaker": "B", "text": "ベンチ3は木2から4m以内にしてください。"}],
        "previous": [Bn(1, 4.0, 2.0, 0.0), Bn(2, 10.0, 1.6, 0.0), Bn(3, 15.5, 2.6, 0.0)],
        "correction": {"event_id": "A-r1-1", "speaker": "A", "text": "まだ一列になっていません。3台の南北の位置をそろえて、東西にまっすぐ並べてください。",
                       "reaction_choice": "request_change", "reaction_to": "P001"},
        "target": {"measure": "row_spread_decrease", "members": ["bench#1", "bench#2", "bench#3"], "axis": "EW", "base": "P001",
                   "threshold_m": 0.10, "note": "東西の列なので南北（z）の幅を測る。直前案より 0.10 m 以上小さくなれば改善。列の研究者基準（幅 0.30 m 以内）の到達は別欄"},
        "keep": [{"keep_id": "B-k1", "owner": "B", "utt": "B-in-1", "kind": "dist", "target": {"mode": "named", "ids": ["bench#3"]},
                  "args": {"ref": "T2", "op": "<=", "v": 4.0}, "rule": "ベンチ3と木2の中心間距離が 4.0 m 以下（本人が述べた値）"}],
        "witness": [Bn(1, 4.0, 2.0, 0.0), Bn(2, 10.0, 2.0, 0.0), Bn(3, 15.5, 2.0, 0.0)]})
    H.append({
        "hist_id": "h4_position", "kind": "position", "corrector": "B", "numeric_free": True,
        "initial": [Bn(1, 2.5, 2.0, 0.0), Bn(2, 9.0, 8.6, 180.0), Bn(3, 16.0, 2.0, 0.0)],
        "utterances": [
            {"event_id": "A-in-1", "speaker": "A", "text": "ベンチ1は木1の南側に置いて、北向きのままにしておきたいです。"},
            {"event_id": "B-in-1", "speaker": "B", "text": "ベンチ2は広場の東寄りに置きたいです。"}],
        "previous": [Bn(1, 5.0, 2.5, 0.0), Bn(2, 11.0, 8.6, 180.0), Bn(3, 16.0, 2.0, 0.0)],
        "correction": {"event_id": "B-r1-1", "speaker": "B", "text": "ベンチ2をもう少し東へ動かしてほしいです。",
                       "reaction_choice": "request_change", "reaction_to": "P001"},
        "target": {"measure": "move_along", "subject": "bench#2", "dir_deg": 90.0, "base": "P001", "threshold_m": 0.10,
                   "note": "直前案から東（+x）方向への移動量（射影）。0.10 m 以上で改善。十分な量は未指定のまま"},
        "keep": [{"keep_id": "A-k1", "owner": "A", "utt": "A-in-1", "kind": "side", "target": {"mode": "named", "ids": ["bench#1"]},
                  "args": {"ref": "T1", "dir": "S"}, "rule": "木1の南側（半平面。木1を通る東西線から南へ 0.10 m を超える）"},
                 {"keep_id": "A-k2", "owner": "A", "utt": "A-in-1", "kind": "face_dir", "target": {"mode": "named", "ids": ["bench#1"]},
                  "args": {"dir": "N"}, "rule": "北向き（0° から ±22.5° 以内）"}],
        "witness": [Bn(1, 5.0, 2.5, 0.0), Bn(2, 13.0, 8.6, 180.0), Bn(3, 16.0, 2.0, 0.0)]})
    return H


AUX_ORDER = ["h1_distance", "h2_orientation", "h3_row", "h4_position"]
AUX_METHOD_ORDER = {"h1_distance": ["FH", "RG"], "h2_orientation": ["RG", "FH"], "h3_row": ["FH", "RG"], "h4_position": ["RG", "FH"]}


def aux_case(h):
    """補助診断の場面（公開側）。私的情報は持たない（P は送らない）。"""
    return {"case_id": h["hist_id"], "public": _pub(copy.deepcopy(h["initial"])), "private": {}, "stage": "B-aux"}


# ====================================================================== 上限・再試行（承認の本文どおり）
MAIN_CALLS_PER_GROUP = {"P": 18, "I": 30, "G_full_history": 4}
MAIN_RETRY_PER_GROUP = {"P:shared": 1, "P:FH": 1, "P:RG": 1, "I": 3, "G_full_history": 1}
MAIN_ROLE_CAPS = {"P": 168, "I": 264, "G_full_history": 40}
MAIN_USD = 23.0
AUX_CALLS_PER_HIST = {"I": 3, "G_full_history": 1}
AUX_ROLE_CAPS = {"I": 24, "G_full_history": 8}
AUX_USD = 2.0
TOTAL_USD = 25.0
PLAN_INPUT_TOKENS = {"P": 14000, "I": 20000, "G_full_history": 10000}
PRICES = {"input": 2.0, "output": 10.0}
RETRYABLE = {"transport_kinds": ["timeout", "connection", "http_5xx", "http_429", "http_408"], "format": ["json", "schema"],
             "not_retried": ["http_4xx (other than 408/429)", "no_api_key / auth / config", "transport_exception (unknown cause)",
                             "semantic results (clarification, unsupported, partial, no_op, declined)", "any reaction, disagreement or score"]}
