"""pw-dev-v19: 意味処理の局所修正（依頼【2】。V19-2）。研究 API を使わない。

  sem … ① Q9r の再確認（D15-43 の保存実応答と原発話の正しい組合せ、実質的な期待条件）
        ② 数量の対照（継続希望と今回限りの操作依頼。総数・増分・最低水準・上限・厳密一致・維持・範囲別・非『台』の単位・置換・撤回・失効・重複）を、抽出相当 → 変換 → 記録 → 達成条件 → 候補採点まで追う
        ③ 回帰（v18 の変換の対照 25・先行の希望つきの対照 7・保存した実応答 60 件の再変換）
入力の種類を対照ごとに記録する: saved_structured_output（保存した実応答の構造化出力）・artificial_correct（人工の正しい解釈）・rule_fill（公開発話への規則補完。対象の発話に規則の経路のイベントがあれば数える）。
候補採点の確認は、候補ごとに評価側の測定（evaluate14.Measurer と物体の直接の計数）で独立に判定した達成と、支援側の達成条件の met を全候補で突き合わせる。
"""
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v18_sem as S18  # noqa: E402  v18 の対照と見方（読むだけ）
import spatial_step2_pw_v19 as M  # noqa: E402
import spatial_step2_pw_v19_cs as CS  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w2.geo import point_in_scope  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w17 import score17 as SC17  # noqa: E402
from plaza_backend.consensus_w19 import interpret19 as I19  # noqa: E402

A, K, V, KB, M17 = S18.A, S18.K, S18.V, S18.KB, S18.M17
RUN19, EVAL_DIR = M.RUN19, M.EVAL_DIR
FILES_S = M.FILES + (__file__, CS.__file__)
IMPL_S = ("python-backend/analysis/spatial_step2_pw_v19_sem.py", "python-backend/plaza_backend/consensus_w19/interpret19.py", "python-backend/plaza_backend/consensus_w19/records19.py", "python-backend/plaza_backend/consensus_w19/pipeline19.py")
mk, q, lab, view, has, count = S18.mk, S18.q, S18.lab, S18.view, S18.has, S18.count
D43_TEXT = "東側にも西側にもベンチを1台ずつ置いてほしいです。"
D43_TEXT_V18 = "東と西にベンチを1台ずつ置いてほしいです。"
PRIOR = [("round0", "Z", "座れる場所を増やしてほしいです。", [K.W("seats", "座れる場所を増やしてほしい")])]
BASE_OPS = [("PT_004", "tree"), ("PT_005", "tree"), ("VG_g1_2_190", "bench"), ("VG_g4_2_193", "bench")]


def convert19(evidence, text, base, rules19=None):
    C = M17.ctx17()
    cx = C["cx"][base]
    utt = {"utterance_id": "u", "person": "Z", "text": text, "base_proposal_id": base}
    bv = I13.BaseValues(C["spec"], cx["X"].geo, C["states"])
    out = {"evidence": [dict(copy.deepcopy(e), evidence_id=f"ev{j + 1}") for j, e in enumerate(evidence)]}
    r = I19.interpret19(out, utt, cx["X"], cx["vocab"], cx["order"], rules=KB.INT12, scene_spec=C["spec"], base_values=bv, iprime_version=IP16.IPRIME16_VERSION, output_origin="artificial", rules19=rules19)
    return r["events"]


def view19(evs):
    out = view(evs)
    for v, e in zip(out, evs):
        qq = e.get("quantity") if isinstance(e.get("quantity"), dict) else {}
        v.update(status19=e.get("status19"), reason=e.get("reason"), per_scope=qq.get("per_scope") or e.get("per_scope19"), q_direction=qq.get("direction"), form19=(e.get("quantity19") or {}).get("form"),
                 has_utterance=bool(e.get("utterance_id")), has_span=bool(e.get("span")), stated19=bool(e.get("stated19") or e.get("quantity_stated")), scope_labels=(e.get("target") or {}).get("scope_labels") if isinstance(e.get("target"), dict) else None)
    return out


# ------------------------------------------------------------------------------------ 数量の対照（対話）
def base_given():
    """方式の選択に依らない人工の基準案 P001（初期配置に新しい木 2 本とベンチ 2 台を足した配置）。"""
    spec = K.H.env_cfg(["Z"], "E13_base", 4, None)[0]
    from plaza_backend.consensus_w13 import geometry13 as G13
    sc = G13.Scene13(spec)
    st = V.step(sc, sc.initial_state(), [V.add(s, t) for s, t in BASE_OPS[:2]])          # 1 回の編集は 2 操作まで（v15 の base_states と同じ 2 段）
    st = V.step(sc, st, [V.add(s, t) for s, t in BASE_OPS[2:]])
    return [{"proposal_id": "P001", "state": st.to_json(), "base_proposal_id": "P000"}]


class Indep:
    """評価側の独立の測定。v12・v13 の項目と席数は evaluate14.Measurer、ベンチの台数は物体の直接の計数（東西は固定の範囲）。"""

    def __init__(self, scene):
        self.scopes = V.fixed_scopes()
        self.m = EV14.Measurer(scene, self.scopes, V.surface_model(scene))
        self.scene = scene

    def value(self, state, item, label=None):
        st = state if isinstance(state, SW.State) else SW.State.from_json(state)
        if item == "bench_count":
            return float(sum(1 for o in st.objects.values() if o["type"] == "bench" and (label is None or point_in_scope(self.scopes[label], o["x"], o["z"], self.scene.W, self.scene.H) is True)))
        return self.m.value(st, item, label)


def P(kind, item, label=None, n=None, add=None, per=None):
    """独立の判定の仕様。kind: ge・le・eq（合計と n）、dge（基準案の値 + add 以上）、per（各範囲で基準案から +k）、none（対象の発話からの達成条件がない）。"""
    return {"kind": kind, "item": item, "label": label, "n": n, "add": add, "per": per}


def pred_ok(spec, val, base):
    k = spec["kind"]
    if k == "per":
        return all(val[lab] - base[lab] >= kk - 1e-9 for lab, kk in spec["per"].items())
    v, b = val[spec["label"]], base[spec["label"]]
    if k == "ge":
        return v >= spec["n"] - 1e-9
    if k == "le":
        return v <= spec["n"] + 1e-9
    if k == "eq":
        return abs(v - spec["n"]) <= 1e-9
    if k == "dge":
        return v >= b + spec["add"] - 1e-9
    raise ValueError(k)


def qty_controls():
    """(ID, 群, 入力の種類, [第 1 巡の (文, 根拠)], [第 2 巡の (文, 根拠)] か None, 第 1 巡の独立の判定, 第 2 巡の独立の判定, v19 の期待（説明→関数(ctx)）, 意味)。
    基準案 P001 は新しい木 2 本（西 2）・ベンチ 2 台（東 1・西 1）・机 0・屋根 0。候補の範囲（1 回の編集は 2 操作まで）で、新しい木は 0〜3 本、机・屋根は 0〜2、ベンチは 0〜4 台。数量は達成・非達成の両方の候補がある値にした。判定の仕様 None＝対象の発話からの達成条件がないこと。期待は意味から書く（v18 の動作は対比として記録するだけ）。"""
    W = lambda t, **kw: (t, [mk(type="wish", span=t, **kw)])  # noqa: E731
    OP = lambda t, **kw: (t, [mk(type="op_request", persistence="this_turn", span=t, **kw)])  # noqa: E731
    LOOK = (M17.LOOK, [])
    c = []
    held = lambda st: (lambda x: any(e["kind"] == "held13" and e["status19"] == st and e["has_utterance"] and e["has_span"] and e["stated19"] and e["item"] for e in x["events1"]))  # noqa: E731
    no_wish = lambda item: (lambda x: not any(k.startswith(item) for k in (x["r1"]["active"] or [])) and item not in (x["r1"]["weights_B"] or {}))  # noqa: E731
    one = lambda rn: (lambda x: x[rn]["n_target_conditions"] == 1)  # noqa: E731
    zero = lambda rn: (lambda x: x[rn]["n_target_conditions"] == 0)  # noqa: E731
    c.append(("QD01_wish_total", "総数（継続・条件の語なし）", "artificial_correct", [W("新しい木は全部で3本にしてほしいです。", item="planted_trees", quantity=q(3, "本", "total"))], [LOOK], P("ge", "planted_trees", n=3), P("ge", "planted_trees", n=3),
              {"継続の下限の水準 1 つ（基準案が変わった次巡にも同じ条件）": lambda x: one("r1")(x) and one("r2")(x), "厳密な一致は未確定として残す": lambda x: any(e["kind"] == "level_goal" and e["exact_unsettled"] for e in x["events1"])},
              "合計 3 本。『ちょうど』か『以上』かは述べていないので、両方の読みに共通する下限だけを適用"))
    c.append(("QD02_wish_max", "上限（継続・非『台』）", "artificial_correct", [W("新しい木は2本までにしてほしいです。", item="planted_trees", quantity=q(2, "本", "total"))], [LOOK], P("le", "planted_trees", n=2), P("le", "planted_trees", n=2),
              {"上限の条件 1 つが次巡にも続く": lambda x: one("r1")(x) and one("r2")(x), "増やす希望・下限にしない": lambda x: no_wish("planted_trees")(x) and not any(e["kind"] == "level_goal" for e in x["events1"])}, "2 本以下。増やしたい表明ではない"))
    c.append(("QD03_wish_exact", "厳密一致（継続・非『台』）", "artificial_correct", [W("新しい木はちょうど2本にしてほしいです。", item="planted_trees", quantity=q(2, "本", "total"))], [LOOK], P("eq", "planted_trees", n=2), P("eq", "planted_trees", n=2),
              {"下限と上限の 2 条件（同じ条件の重複ではない）": lambda x: x["r1"]["n_target_conditions"] == 2 and x["r2"]["n_target_conditions"] == 2}, "ちょうど 2 本"))
    c.append(("QD04_wish_delta", "増分（継続）", "artificial_correct", [W("新しい木をあと1本植えてほしいです。", item="planted_trees", direction="+", quantity=q(1, "本", "delta"))], [LOOK], P("dge", "planted_trees", add=1), P("ge", "planted_trees", n=3),
              {"下限は発話時の基準案の値 + 1（＝3）で固定し、基準案が変わった次巡に足し直さない": lambda x: one("r1")(x) and one("r2")(x) and x["r2"]["target_levels"] == [3]}, "発話の時点の案から 1 本増やす。次の案でさらに 1 本を求める意味ではない"))
    c.append(("QD05_wish_min_scope", "最低水準（継続・範囲つき）", "artificial_correct", [W("西側に新しい木を少なくとも3本はほしいです。", item="planted_trees", scope=lab("西"), direction="+", quantity=q(3, "本", "unknown"))], [LOOK],
              P("ge", "planted_trees", "西", n=3), P("ge", "planted_trees", "西", n=3), {"西の範囲の下限 1 つ": lambda x: one("r1")(x) and x["r1"]["target_scopes"] == ["geo:西"]}, "西側で 3 本以上"))
    c.append(("QD06_wish_max_scope", "上限（継続・範囲つき）", "artificial_correct", [W("西側の新しい木は2本までにしてほしいです。", item="planted_trees", scope=lab("西"), quantity=q(2, "本", "total"))], [LOOK],
              P("le", "planted_trees", "西", n=2), P("le", "planted_trees", "西", n=2), {"西の範囲の上限 1 つ": lambda x: one("r1")(x) and x["r1"]["target_scopes"] == ["geo:西"]}, "西側で 2 本以下"))
    c.append(("QD07_op_total_dai", "総数（今回限り・『台』）", "artificial_correct", [OP("今回は机を合計1台にしてほしいです。", item="table_count", direction="+", quantity=q(1, "台", "total"))], [LOOK], P("ge", "table_count", n=1), None,
              {"今回だけの条件 1 つで、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x), "継続の希望・水準にしない": lambda x: not any(e["kind"] in ("level_goal", "wish") for e in x["events1"])}, "今回の案で机が合計 1 台以上（ちょうどとは述べていない）"))
    c.append(("QD08_op_exact_dai", "厳密一致（今回限り・『台』）", "artificial_correct", [OP("今回は机をちょうど1台にしてほしいです。", item="table_count", direction="+", quantity=q(1, "台", "total"))], [LOOK], P("eq", "table_count", n=1), None,
              {"今回だけの条件 1 つで、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x)}, "今回の案で机がちょうど 1 台（2 台は満たさない）"))
    c.append(("QD09_op_exact_hon", "厳密一致（今回限り・非『台』）", "artificial_correct", [OP("今回は新しい木をちょうど2本にしてほしいです。", item="planted_trees", direction="+", quantity=q(2, "本", "total"))], [LOOK], P("eq", "planted_trees", n=2), None,
              {"今回だけの条件 1 つで、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x)}, "今回の案で新しい木がちょうど 2 本（3 本は満たさない）"))
    c.append(("QD10_op_max_hon", "上限（今回限り・非『台』）", "artificial_correct", [OP("今回は新しい木を2本までにしてほしいです。", item="planted_trees", direction="+", quantity=q(2, "本", "total"))], [LOOK], None, None,
              {"下限・厳密一致の条件にしない（達成条件 0）": lambda x: zero("r1")(x) and zero("r2")(x), "未対応の記録に原発話・対象・数量・理由を残す": held("unsupported")}, "今回の案で 2 本以下。今回だけの上限の形がないので適用せず、未対応として残す"))
    c.append(("QD11_op_delta_hon", "増分（今回限り・非『台』）", "artificial_correct", [OP("今回は新しい木をあと1本植えてほしいです。", item="planted_trees", direction="+", quantity=q(1, "本", "delta"))], [LOOK], P("dge", "planted_trees", add=1), None,
              {"今回だけの条件 1 つで、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x)}, "今回の案で基準案から 1 本以上増やす"))
    c.append(("QD12_op_per_scope_bench_real", "範囲別（今回限り・保存した実応答 D15-43）", "saved_structured_output", [(D43_TEXT, "REAL:D15-43")], [LOOK], P("per", "bench_count", per={"東": 1, "西": 1}), None,
              {"今回だけの条件 1 つ（東西の両方を含む）で、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x), "東・西のそれぞれの数量 1 を保持する": lambda x: any(e["kind"] == "op_goal" and e["per_scope"] == {"東": 1, "西": 1} for e in x["events1"]),
               "継続の希望・水準にしない": lambda x: not any(e["kind"] in ("level_goal", "wish") for e in x["events1"]), "読みの根拠（増分の読み・採らなかった合計の読み）を記録する": lambda x: any(e["form19"] == "per_scope_each" for e in x["events1"])},
              "東側と西側のそれぞれにベンチを 1 台ずつ置く（今回の操作の依頼）。構造化出力は種類 op_request・向き +・今回だけ。各範囲で基準案から +1 と読む"))
    c.append(("QD13_op_per_scope_tree", "範囲別（今回限り・非『台』）", "artificial_correct", [OP("東側にも西側にも屋根を1基ずつ置いてほしいです。", item="roof_count", scope=lab("東", "西", logic="each"), direction="+", quantity=q(1, "基", "per_scope_each"))], [LOOK],
              P("per", "roof_count", per={"東": 1, "西": 1}), None, {"今回だけの条件 1 つ（東西の両方を含む）で、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x),
                                                                       "東・西のそれぞれの数量 1 を保持する": lambda x: any(e["kind"] == "op_goal" and e["per_scope"] == {"東": 1, "西": 1} for e in x["events1"])}, "東側と西側のそれぞれに屋根を 1 基ずつ置く"))
    c.append(("QD14_wish_per_scope_tree", "範囲別（継続の希望）", "artificial_correct", [W("東側にも西側にも新しい木を1本ずつほしいです。", item="planted_trees", scope=lab("東", "西", logic="each"), direction="+", quantity=q(1, "本", "per_scope_each"))], [LOOK], None, None,
              {"片方の範囲だけの水準にしない（達成条件 0）": lambda x: zero("r1")(x) and zero("r2")(x), "保留の記録に東・西の両方の数量を残す": lambda x: any(e["kind"] == "held13" and e["status19"] == "held" and e["per_scope"] == {"東": 1, "西": 1} for e in x["events1"])},
              "東西それぞれに 1 本ずつほしい（追加か合計かを述べていない継続の希望）。水準にせず保留"))
    rf = "屋根は少なくとも2基はほしいです。"
    c.append(("QD15_min_replaced", "下限の変更", "artificial_correct", [W(rf, item="roof_count", direction="+", quantity=q(2, "基", "unknown"))], [W("屋根は少なくとも1基はほしいです。", item="roof_count", direction="+", quantity=q(1, "基", "unknown"))],
              P("ge", "roof_count", n=2), P("ge", "roof_count", n=1), {"次巡の下限は新しい値 1 の 1 条件だけ（古い下限 2 と重複計上しない）": lambda x: x["r2"]["n_item_conditions"] == 1 and x["r2"]["item_levels"] == [1]}, "下限を 2 → 1 に言い直す。後の表明だけが有効"))
    tm = "新しい木は2本までにしてほしいです。"
    c.append(("QD16_max_replaced", "上限の変更", "artificial_correct", [W(tm, item="planted_trees", quantity=q(2, "本", "total"))], [W("新しい木は3本までにしてほしいです。", item="planted_trees", quantity=q(3, "本", "total"))],
              P("le", "planted_trees", n=2), P("le", "planted_trees", n=3), {"次巡の上限は新しい値 3 の 1 条件だけ": lambda x: x["r2"]["n_item_conditions"] == 1 and x["r2"]["item_levels"] == [3]}, "上限を 2 → 3 に言い直す。後の表明だけが有効"))
    c.append(("QD17_max_withdrawn", "上限の撤回", "artificial_correct", [W(tm, item="planted_trees", quantity=q(2, "本", "total"))], [("やっぱり木の本数の上限は取り下げます。", [mk(type="withdrawal", span="木の本数の上限は取り下げます", item="planted_trees", change_marker=True)])],
              P("le", "planted_trees", n=2), None, {"撤回の後、上限の条件が失効する": lambda x: x["r2"]["n_item_conditions"] == 0}, "上限を取り下げる"))
    t4 = "新しい木は少なくとも3本はほしいです。"
    c.append(("QD18_min_withdrawn", "下限の撤回", "artificial_correct", [W(t4, item="planted_trees", direction="+", quantity=q(3, "本", "unknown"))], [("やっぱり木はいりません。取り下げます。", [mk(type="withdrawal", span="木はいりません。取り下げます", item="planted_trees", change_marker=True)])],
              P("ge", "planted_trees", n=3), None, {"撤回の後、下限の条件と希望が失効する": lambda x: x["r2"]["n_item_conditions"] == 0 and not any(k.startswith("planted_trees") for k in (x["r2"]["active"] or []))}, "希望と下限を取り下げる"))
    c.append(("QD19_min_repeated", "同じ下限の繰り返し", "artificial_correct", [W(t4, item="planted_trees", direction="+", quantity=q(3, "本", "unknown"))], [W(t4, item="planted_trees", direction="+", quantity=q(3, "本", "unknown"))],
              P("ge", "planted_trees", n=3), P("ge", "planted_trees", n=3), {"同じ達成条件を二重に数えない（次巡の条件は 1 つ）": lambda x: x["r2"]["n_item_conditions"] == 1}, "同じ下限をもう一度述べる"))
    c.append(("QD20_wish_maintain", "維持（継続・数量なし）", "artificial_correct", [W("新しい木は今の数のままにしてほしいです。", item="planted_trees", direction="maintain")], [LOOK], P("ge", "planted_trees", n=2), P("ge", "planted_trees", n=2),
              {"基準案の値（2 本）を下回らない条件 1 つ": lambda x: one("r1")(x) and x["r1"]["target_levels"] == [2]}, "今の本数を保つ。減らさないことは確実に読める（増やしてよいかは述べていない）"))
    c.append(("QD21_wish_max_seats_old", "上限（継続・旧 4 項目の席）", "artificial_correct", [W("席は12席までにしてほしいです。", item="seats", quantity=q(12, "席", "total"))], [LOOK], None, None,
              {"下限・増やす向きの条件にしない（達成条件 0）": lambda x: zero("r1")(x), "未対応の記録に原発話・対象・数量・理由を残す": held("unsupported"), "向き未確定の希望を作らない": lambda x: not any(e["kind"] == "wish" and e["item"] == "seats" for e in x["events1"])},
              "席は 12 席以下。旧 4 項目に上限の形がないので適用せず、未対応として残す"))
    c.append(("QD22_wish_min_bench_old", "最低水準（継続・旧 4 項目のベンチの台数）", "artificial_correct", [W("ベンチは少なくとも3台はほしいです。", item="bench_count", direction="+", quantity=q(3, "台", "unknown"))], [LOOK], None, None,
              {"達成条件にしない（席数に読み替えない）": lambda x: zero("r1")(x), "未対応の記録に原発話・対象（ベンチの台数）・数量・理由を残す": held("unsupported")}, "ベンチ 3 台以上。旧 4 項目に台数の水準の形がないので適用せず、対象を残した未対応にする"))
    c.append(("QD23_op_min_bench_old", "最低水準（今回限り・ベンチの台数）", "artificial_correct", [OP("今回はベンチを少なくとも3台にしてほしいです。", item="bench_count", direction="+", quantity=q(3, "台", "total"))], [LOOK], P("ge", "bench_count", n=3), None,
              {"今回だけの条件 1 つ（合計 3 以上。ちょうど 3 ではない）で、次巡には失効する": lambda x: one("r1")(x) and zero("r2")(x)}, "今回の案でベンチが合計 3 台以上（4 台も満たす）"))
    c.append(("QD24_op_max_bench_old", "上限（今回限り・ベンチの台数）", "artificial_correct", [OP("今回はベンチを3台までにしてほしいです。", item="bench_count", direction="+", quantity=q(3, "台", "total"))], [LOOK], None, None,
              {"厳密一致・下限の条件にしない（達成条件 0）": lambda x: zero("r1")(x), "未対応の記録に原発話・対象・数量・理由を残す": held("unsupported")}, "今回の案でベンチ 3 台以下。適用せず未対応として残す"))
    return c


def _qty_task(args):
    cid, version, r1, r2, p1, p2 = args
    t0 = time.time()
    real = {k: A.real_evidence(r)[0] for k, r in A.real_rows().items()} if any(ev == "REAL:D15-43" for _, ev in r1) else {}
    fix = lambda rows: [(t, real["D15-43"] if ev == "REAL:D15-43" else ev) for t, ev in rows]  # noqa: E731
    r1, r2 = fix(r1), fix(r2 or [(M17.LOOK, [])])
    script = list(PRIOR) + [("round1", "Z", t, ev) for t, ev in r1] + [("round2", "Z", t, ev) for t, ev in r2]
    n0 = len(PRIOR)
    uids1 = [f"Z-{n0 + i}" for i in range(len(r1))]
    uids2 = [f"Z-{n0 + len(r1) + i}" for i in range(len(r2))]
    item = (p1 or p2 or {}).get("item") or next((e.get("item") for _, ev in r1 for e in ev if isinstance(e, dict) and e.get("item")), None)
    item = I13.ALIASES.get(item, item)
    store, indep = {}, {}

    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode != "B":
            return None
        rn = cx["round"]
        if "m" not in indep:
            indep["m"] = Indep(cx["scene"])
        Mz = indep["m"]
        by = {c["cand_id"]: c for c in cands}
        spec = p1 if rn == "round1" else p2
        target = uids1 + (uids2 if rn == "round2" else [])
        labels = sorted({None} | ({spec["label"]} if spec and spec["kind"] != "per" else set()) | (set(spec["per"]) if spec and spec["kind"] == "per" else set()), key=str)
        base_val = {lb: Mz.value(base_cand["state"], item, lb) for lb in labels} if item else {}
        n_met_sys = n_met_ind = mism = n_skip = 0
        ex = []
        conds_first = None
        for x in r["rows"]:
            cs_item = [cn for cn in x["conditions"] if cn.get("item") == item and cn.get("person") == "Z"]
            cs = [cn for cn in cs_item if cn.get("utterance_id") in target]
            if conds_first is None:
                conds_first = (cs, cs_item)
            n_skip += sum(1 for cn in cs if cn.get("skipped") or cn.get("met") is None)
            sys_met = all(cn.get("met") is True for cn in cs) if cs else None
            if spec is not None and item:
                val = {lb: Mz.value(by[x["cand_id"]]["state"], item, lb) for lb in labels}
                ind = pred_ok(spec, val, base_val)
                n_met_ind += ind
                n_met_sys += bool(sys_met)
                if sys_met is None or bool(sys_met) != ind:
                    mism += 1
                    if len(ex) < 3:
                        ex.append({"cand_id": x["cand_id"], "value": val, "system_met": sys_met, "independent_met": ind})
        cs, cs_item = conds_first or ([], [])
        brief = lambda cn: {k: cn.get(k) for k in ("source", "record_kind", "item", "scope_key", "valid", "utterance_id", "key")}  # noqa: E731
        store[rn] = {"n_candidates": len(r["rows"]), "base_value": {str(k): v for k, v in base_val.items()}, "n_target_conditions": len(cs), "target_conditions": [brief(cn) for cn in cs], "n_item_conditions": len(cs_item),
                     "item_conditions": [brief(cn) for cn in cs_item], "n_skipped": n_skip, "independent": None if spec is None else {"spec": {k: v for k, v in spec.items() if v is not None}, "n_met_independent": n_met_ind, "n_met_system": n_met_sys,
                                                                                                                                     "n_mismatch": mism, "examples": ex}}
        return None
    given = base_given()
    pipe = "v19" if version == "v19" else "v18"
    rec, log, _ = CS.run_history19(script, ["Z"], cs="CS0", given=given, select_rounds={1, 2}, hook=hook, max_proposals=4, pipeline=pipe, sched_version="v19" if pipe == "v19" else "v12",
                                   origin="artificial")
    interp = {it["utterance_id"]: it for it in rec["interpretation"]}
    rounds = {rr["round"]: rr for rr in rec["rounds"]}

    def rview(rn):
        rr = rounds.get(rn)
        if rr is None:
            return None
        v = S18.rec_view(rr)
        st = store.get(rn) or {}
        num = lambda key: next((x for x in reversed(key) if isinstance(x, (int, float)) and not isinstance(x, bool)), None)  # noqa: E731  条件の鍵の中の水準の値（下限の鍵と上限の鍵で位置が違う。PH19-2）
        lv = lambda rows: sorted({num(cn["key"]) for cn in rows if isinstance(cn.get("key"), (list, tuple)) and cn.get("source") in ("level", "max_level13") and num(cn["key"]) is not None})  # noqa: E731
        return dict(st, active=v["active"], weights_B=v["weights_B"], levels=v["levels"], lists=v["lists"], op_goals=v["op_goals"], ops=v["ops"], terminated=rr.get("terminated"),
                    target_levels=lv(st.get("target_conditions") or []), item_levels=lv(st.get("item_conditions") or []), target_scopes=sorted({cn.get("scope_key") for cn in st.get("target_conditions") or []}))
    # 対象の発話のイベント。対話の基準案 P001 は v17 の文脈の P002（新しい木 2 本＋ベンチ 2 台）と同じ配置なので、同じ変換をその文脈でやり直して見る（対話に渡ったイベントと同じ規則・同じ基準値）
    evs1 = []
    for t, ev in r1:
        evs1 += view19(convert19(ev, t, "P002")) if pipe == "v19" else view19(S18.convert(ev, t, "P002", "v18")[0])
    routes = sorted({e.get("route") for e in evs1 if e.get("route")})
    return cid, version, {"events1": evs1, "routes_in_target_utterance": routes, "r1": rview("round1"), "r2": rview("round2"), "terminated": rec.get("terminated"),
                          "interp_added": {u: ((interp.get(u) or {}).get("added") or {}).get("v19") for u in uids1}, "sec": round(time.time() - t0, 1)}


SEM_COND = {
    "request": "【2】", "purpose": "Q9r の再確認、数量の経路（継続希望と今回限りの操作依頼）の抽出相当→変換→記録→達成条件→候補採点の確認と局所修正（interpret19）、v18 の既存対照の回帰",
    "input_kinds": {"saved_structured_output": "v17 の保存した実応答の構造化出力（新しい抽出ではない）", "artificial_correct": "人工の正しい解釈（AI が書いた構造化の根拠）", "rule_fill": "公開発話への規則補完（対象の発話に規則の経路のイベントがあれば数える）"},
    "parts": {
        "1_q9r": {"utterance": D43_TEXT, "v18_text_used": D43_TEXT_V18, "note": "v18 の Q9r は別の文面（原発話と違う）で保存実応答を通し、期待は常に真の関数だった。範囲の文（span）が発話にないので検証で落ち、確認（clarification）1 件だけになっていた",
                  "expected": ["正しい組合せでは検証を通り、対象（ベンチの台数）・範囲（東・西）・数量（各 1 台）・今回だけが 1 つの操作の目標に保持される", "継続の希望・水準・席数への読み替えを作らない",
                               "各範囲で基準案から +1 の読みは、構造化の向き + と種類 op_request による規則の読みとして根拠を記録し、採らなかった読み（各範囲の合計が 1 以上）を残す", "候補採点: 東西の両方で 1 台以上増える候補だけが達成（独立の計数と全候補で一致）"],
                  "old_results": "旧版と v18 の合否は変えない。v18 の Q9r の判定は空（常に真）だったことを記録する"},
        "2_quantity": "qty_controls の 24 対照（基準案は方式に依らない人工の案 P001。第 1 巡に対象の発話、第 2 巡に次の発話か『見ました』）。pipeline18 と pipeline19 の両方で通し、期待（意味から書いた関数）は v19 で判定する",
        "3_regression": {"conv": "v18 の変換の対照 25 件を interpret19 で変換し、v18 の期待の関数を当てる。変わってよいのは Q10b（ベンチの台数の希望: 対象のない未対応 → 対象を残した未対応）だけ",
                         "dialogue": "v18 の先行の希望つきの対照 7 件（不要・十分性・禁止・撤回・当巡だけの許容・条件つきの希望・受容だけ）を pipeline19 で通し、v18 の期待の関数と、v18 の保存結果（記録・重み・選択）との一致",
                         "reconvert60": "保存した実応答 60 件を interpret18 と interpret19 で再変換し、イベントの差のある発話を出す。差は数量の形の対象（範囲ごとの数量の注記）に限られ、v17 の L2 の期待での判定が変わらない"}},
    "criteria": ["Q9r: 正しい組合せで、対象・範囲・数量・今回だけが保持され、継続の希望・水準を作らない（v15・v18・v19）", "Q9r: v19 は読みの根拠と採らなかった読みを記録する", "数量の対照: v19 の期待を全て満たす",
                 "数量の対照: 独立の判定のある対照で、支援側の達成（met）と独立の達成が全候補で一致する（不一致 0・判定の飛ばし 0）", "数量の対照: 適用しない形は、原発話・対象・数量・理由を持つ記録（保留・未対応の区分つき）になる",
                 "回帰: v18 の変換の対照で、v18 の期待が変わるのは Q10b だけ", "回帰: 先行の希望つきの対照 7 件が v18 の期待を満たし、v18 の保存結果と記録・重み・選択が同じ", "回帰: 保存した実応答 60 件の再変換で、差は範囲ごとの数量の注記だけで、L2 の判定が変わらない"],
    "not_done": "60 発話の再送・I′ の指示文の変更・解釈器の再設計。旧 4 項目の上限・台数の水準の実装（適用せず未対応として残す）",
    "authoring": "対照と期待は AI が作成（自己点検）。v18 の動作を見た後に書いた（事前の独立の期待ではない）。期待は発話の意味から書き、v18 の動作は対比として記録する",
}


def _dlg19(args):
    cid, prior, text, ev = args
    script = list(prior) + [("round1", "Z", text, ev), ("round2", "Z", M17.LOOK, [])]
    rec, _, _ = CS.run_history19(script, ["Z"], cs="CS0", given=(), select_rounds=None, max_proposals=4, ignore_internal_termination=False)
    return cid, "v19", [S18.rec_view(rr) for rr in rec["rounds"]], rec.get("terminated")


def cmd_sem(a):
    from multiprocessing import Pool
    M.conditions("V19-2_sem", SEM_COND)
    with M.Unit("V19-2_sem", files=FILES_S, impl_files=IMPL_S, implemented="interpret19（今回の依頼の上限・非『台』の厳密一致・範囲ごとの数量・旧 4 項目の上限と台数・向き - の上限）・records19（上限の置換・撤回での数量の水準の失効）と対照") as u:
        crit, out = {}, {}
        cdir = EVAL_DIR / "sem"
        cdir.mkdir(parents=True, exist_ok=True)
        ck = CS.sig8({"w19": [V.file_sha(HERE.parent / "plaza_backend/consensus_w19" / f) for f in ("apply19.py", "config19.py", "pipeline19.py", "interpret19.py", "records19.py")], "tasks": "v1"})
        ck18 = CS.sig8({"v18": "pipeline18（変えない）", "tasks": "v1"})          # v18 の対比の実行は v19 のコードに依らない（v19 の修正の後もやり直さない）
        rows = A.real_rows()
        real = {k: A.real_evidence(r)[0] for k, r in rows.items()}
        # ---- ① Q9r
        q9 = {}
        for label, text in (("correct_pairing", D43_TEXT), ("v18_text", D43_TEXT_V18)):
            e15, _ = S18.convert(real["D15-43"], text, "P002", "v15")
            e18, _ = S18.convert(real["D15-43"], text, "P002", "v18")
            e19 = convert19(real["D15-43"], text, "P002")
            q9[label] = {"text": text, "v15": view19(e15), "v18": view19(e18), "v19": view19(e19)}
        okq = lambda v: (len(v) == 1 and v[0]["kind"] == "op_goal" and v[0]["item"] == "bench_count" and v[0]["per_scope"] == {"東": 1, "西": 1} and v[0]["valid"] == "this_turn" and v[0]["q_mode"] == "per_scope_each")  # noqa: E731
        cp = q9["correct_pairing"]
        crit["Q9r: 正しい組合せで、対象・範囲・数量・今回だけが保持され、継続の希望・水準を作らない（v15・v18・v19）"] = all(okq(cp[v]) for v in ("v15", "v18", "v19"))
        crit["Q9r: v19 は読みの根拠と採らなかった読みを記録する"] = cp["v19"][0]["form19"] == "per_scope_each" and cp["v18"][0]["form19"] is None
        v18sem = V.load(sorted((M.OUT18 / "runs/pw-v18-20261221a/v2").glob("v2_sem*.json"))[-1])
        old_row = next((x for x in (v18sem.get("conversion_controls") or v18sem.get("results", {}).get("conversion_controls") or {}).get("rows", []) if x["id"] == "Q9r"), None)
        out["q9r"] = {"real_evidence": real["D15-43"], "conversions": q9,
                      "v18_saved_row": None if old_row is None else {"text": old_row["text"], "v18_checks": old_row["v18_checks"], "v15_checks": old_row["v15_checks"], "source": old_row.get("source")},
                      "finding": "v18 の Q9r は原発話と違う文面で通したため、範囲の文が発話になく検証で落ち、確認 1 件だけになっていた。期待の関数は常に真で、v15 の期待は空だった（実質判定なし）。"
                                 "正しい組合せでは v15 の時点から、対象・東西・各 1 台・今回だけが 1 つの操作の目標に保持される。v18 の合否（11/11）は変えない",
                      "reading": {"applied": "各範囲で基準案から +1（今回の操作の依頼）", "basis": "構造化出力の種類 op_request・向き +・mode per_scope_each（I′ の出力）と、旧経路の規則（向き + なら増分）",
                                  "not_applied": "各範囲の合計が 1 以上（既にあれば満たす）。発話は『置いてほしい』という操作の依頼で、増分の読みを不当な読み替えとは判断しない。継続の水準にはしていない",
                                  "residual": "東西に既にベンチがある案でも追加を求める読みになる。確認の問いは出さない"}}
        # ---- ② 数量の対照
        ctl = qty_controls()
        tasks = [(c[0], ver, c[3], c[4], c[5], c[6]) for c in ctl for ver in ("v18", "v19")]
        res = {}
        todo = []
        for t in tasks:
            p = cdir / f"cache_qty_{t[0]}_{t[1]}.json"
            if p.exists() and V.load(p).get("key") == (ck if t[1] == "v19" else ck18):
                res[(t[0], t[1])] = V.load(p)["out"]
            else:
                todo.append(t)
        if a.only:
            todo = [t for t in todo if t[0].startswith(a.only)]
        if todo:
            with Pool(min(a.procs, len(todo))) as pool:
                for cid, ver, o in pool.imap_unordered(_qty_task, todo, chunksize=1):
                    V.jdump(cdir / f"cache_qty_{cid}_{ver}.json", {"key": ck if ver == "v19" else ck18, "out": o})
                    res[(cid, ver)] = V.load(cdir / f"cache_qty_{cid}_{ver}.json")["out"]
        qrows, ok_exp, ok_ind, ok_rec = [], True, True, True
        for cid, grp, kind, r1, r2, p1, p2, exp, meaning in ctl:
            if (cid, "v19") not in res:
                continue
            x19, x18 = res[(cid, "v19")], res.get((cid, "v18"))
            checks = {}
            for d, f in exp.items():
                try:
                    checks[d] = bool(f(x19))
                except Exception as e:  # noqa: BLE001
                    checks[d] = False
                    checks[d + "（判定の例外）"] = repr(e)[:120]
            ind = {rn: (x19[rn] or {}).get("independent") for rn in ("r1", "r2")}
            ind_ok = all(v is None or (v["n_mismatch"] == 0) for v in ind.values()) and all(((x19[rn] or {}).get("n_skipped") or 0) == 0 for rn in ("r1", "r2"))
            none_ok = all((sp is not None) or ((x19[rn] or {}).get("n_target_conditions") == 0 or cid in ("QD17_max_withdrawn", "QD18_min_withdrawn")) for rn, sp in (("r1", p1), ("r2", p2)))
            ok_exp &= all(v is True for v in checks.values())
            ok_ind &= ind_ok and none_ok
            ind18 = {rn: ((x18 or {}).get(rn) or {}).get("independent") for rn in ("r1", "r2")} if x18 else None
            row = {"id": cid, "group": grp, "input_kind": kind, "meaning": meaning, "utterances": {"round1": [t for t, _ in r1], "round2": [t for t, _ in (r2 or [])]}, "v19_checks": checks,
                   "v19": {"events_round1": x19["events1"], "routes_in_target_utterance": x19["routes_in_target_utterance"], "round1": x19["r1"], "round2": x19["r2"], "interp_log": x19["interp_added"]},
                   "independent_ok_v19": ind_ok and none_ok,
                   "v18": None if x18 is None else {"events_round1": x18["events1"], "round1": {k: (x18["r1"] or {}).get(k) for k in ("n_target_conditions", "target_conditions", "independent", "n_item_conditions", "active", "weights_B")},
                                                    "round2": {k: (x18["r2"] or {}).get(k) for k in ("n_target_conditions", "target_conditions", "independent", "n_item_conditions", "item_levels")}},
                   "v18_independent_mismatch": None if not ind18 else {rn: (v or {}).get("n_mismatch") for rn, v in ind18.items()},
                   "v18_vs_v19_differs": None if x18 is None else json.dumps([(x18[rn] or {}).get("target_conditions") for rn in ("r1", "r2")], sort_keys=True, default=str) != json.dumps([(x19[rn] or {}).get("target_conditions") for rn in ("r1", "r2")], sort_keys=True, default=str)}
            qrows.append(row)
        unsup = [r for r in qrows if any(e.get("kind") == "held13" for e in r["v19"]["events_round1"])]
        ok_rec = all(all(e["has_utterance"] and e["has_span"] and e["status19"] in ("held", "unsupported", "no_op") and e["item"] for e in r["v19"]["events_round1"] if e.get("kind") == "held13" and str(e.get("rule", "")).startswith("interpret19")) for r in unsup)
        out["quantity_controls"] = {"n": len(qrows), "n_planned": len(ctl), "base": {"proposal": "P001（初期配置＋新しい木 2 本＋ベンチ 2 台。方式の選択に依らない人工の案）", "ops": BASE_OPS}, "rows": qrows,
                                    "v19_all_expectations_met": [r["id"] for r in qrows if all(v is True for v in r["v19_checks"].values())], "v19_not_met": [r["id"] for r in qrows if not all(v is True for v in r["v19_checks"].values())],
                                    "v18_independent_mismatch_ids": [r["id"] for r in qrows if r["v18_independent_mismatch"] and any(v for v in r["v18_independent_mismatch"].values())],
                                    "changed_v18_to_v19": [r["id"] for r in qrows if r["v18_vs_v19_differs"]]}
        crit["数量の対照: v19 の期待を全て満たす"] = ok_exp and len(qrows) == len(ctl)
        crit["数量の対照: 独立の判定のある対照で、支援側の達成（met）と独立の達成が全候補で一致する（不一致 0・判定の飛ばし 0）"] = ok_ind and len(qrows) == len(ctl)
        crit["数量の対照: 適用しない形は、原発話・対象・数量・理由を持つ記録（保留・未対応の区分つき）になる"] = ok_rec and bool(unsup)
        disc = {r["id"]: {rn: (None if not (r["v19"][k] or {}).get("independent") else (0 < r["v19"][k]["independent"]["n_met_independent"] < r["v19"][k]["n_candidates"])) for rn, k in (("r1", "round1"), ("r2", "round2"))} for r in qrows}
        out["quantity_controls"]["discriminating"] = disc
        out["quantity_controls"]["not_discriminating"] = {k: v for k, v in disc.items() if any(x is False for x in v.values())}
        # ---- ③ 回帰: 変換の対照
        tab, changed = [], []
        for cid, grp, src, text, base, ev, e15, e18 in S18.conv_controls(real):
            v18, _ = S18.convert(ev, text, base, "v18")
            v19 = convert19(ev, text, base)
            r18 = {d: bool(f(view(v18))) for d, f in e18}
            r19 = {d: bool(f(view(v19))) for d, f in e18}
            key = lambda vw: json.dumps([{k: x[k] for k in ("kind", "item", "bound", "level", "q_mode", "q_value", "valid")} for x in vw], sort_keys=True, ensure_ascii=False)  # noqa: E731
            if r18 != r19:
                changed.append(cid)
            tab.append({"id": cid, "v18_expectations_on_v18": r18, "v18_expectations_on_v19": r19, "events_differ": key(view(v18)) != key(view(v19)), "v19_events": view19(v19) if key(view(v18)) != key(view(v19)) else None})
        out["regression_conversion"] = {"n": len(tab), "expectation_changed_ids": changed, "events_differ_ids": [x["id"] for x in tab if x["events_differ"]], "rows": tab,
                                        "note": "Q10b は v18 の期待（対象のない未対応 kind=unsupported）が、v19 で対象を残した未対応（held13・status19=unsupported）に変わる（意図した変更）"}
        crit["回帰: v18 の変換の対照で、v18 の期待が変わるのは Q10b だけ"] = changed == ["Q10b"]
        # ---- ③ 回帰: 先行の希望つきの対照
        prior, dl = S18.dlg_controls()
        dres = {}
        todo = []
        for cid, text, ev, exp in dl:
            p = cdir / f"cache_dlg_{cid}.json"
            if p.exists() and V.load(p).get("key") == ck:
                dres[cid] = V.load(p)["out"]
            else:
                todo.append((cid, prior, text, ev))
        if todo and not a.only:
            with Pool(min(a.procs, len(todo))) as pool:
                for cid, ver, views, term in pool.imap_unordered(_dlg19, todo, chunksize=1):
                    V.jdump(cdir / f"cache_dlg_{cid}.json", {"key": ck, "out": {"views": views, "terminated": term}})
                    dres[cid] = V.load(cdir / f"cache_dlg_{cid}.json")["out"]
        saved18 = {r[0]: r[2] for r in V.load(M.OUT18 / "runs/pw-v18-20261221a/evaluator_only/sem/cache_dialogue_controls.json")["results"] if r[1] == "v18"}   # v18 の保存した対話の見方（pipeline18）
        drows, ok_d, ok_same = [], True, True
        for cid, text, ev, exp in dl:
            if cid not in dres:
                continue
            vs = dres[cid]["views"]
            cur = next((v for v in vs if v["round"] == "round1"), None)
            nxt = next((v for v in vs if v["round"] == "round2"), None) or cur
            chk = {d: bool(f(cur, nxt)) for d, f in exp.items()}
            ok_d &= all(chk.values())
            old = saved18.get(cid)
            cmpk = ("wishes", "active", "levels", "sufficiency", "comparisons", "weights_B", "ops", "conflicts15", "conditions")
            same = None
            if old:
                same = json.dumps([{k: v.get(k) for k in cmpk} for v in old], sort_keys=True, ensure_ascii=False, default=str) == json.dumps([{k: v.get(k) for k in cmpk} for v in vs], sort_keys=True, ensure_ascii=False, default=str)
                ok_same &= same
            drows.append({"id": cid, "text": text, "v19_checks": chk, "same_as_v18_saved": same, "rounds": vs})
        out["regression_dialogue"] = {"n": len(drows), "rows": drows, "compared_fields": "wishes・active・levels・sufficiency・comparisons・weights_B・ops・conflicts15・conditions（選んだ案の達成条件）", "n_compared_with_v18_saved": sum(1 for r in drows if r["same_as_v18_saved"] is not None)}
        crit["回帰: 先行の希望つきの対照 7 件が v18 の期待を満たし、v18 の保存結果と記録・重み・選択が同じ"] = ok_d and ok_same and len(drows) == 7 and all(r["same_as_v18_saved"] is not None for r in drows)
        # ---- ③ 回帰: 保存した実応答 60 件の再変換
        exp17 = V.load(A.EXPECTED17)
        by = {x["id"]: x for x in exp17["items"]}
        diffs, l2_change, n = [], [], 0
        for did in sorted(real):
            if real[did] is None:
                continue
            n += 1
            x = by[did]
            e18, _ = S18.convert(real[did], x["text"], x["base"], "v18")
            e19 = convert19(real[did], x["text"], x["base"])
            s = lambda evs: [{k: v_[k] for k in ("kind", "item", "bound", "level", "q_mode", "q_value", "valid", "direction")} for v_ in view(evs)]  # noqa: E731
            a18, a19 = SC17.score_l2(e18, x["l2"])["ok"], SC17.score_l2(e19, x["l2"])["ok"]
            if a18 != a19:
                l2_change.append(did)
            ann = [e for e in e19 if "provenance19" in e]
            if s(e18) != s(e19) or ann:
                diffs.append({"id": did, "text": x["text"], "events_differ": s(e18) != s(e19), "v19_annotated": [{"kind": e.get("kind"), "rule": e.get("rule"), "form": (e.get("quantity19") or {}).get("form"), "stated19": bool(e.get("stated19"))} for e in ann],
                              "v18": view(e18) if s(e18) != s(e19) else None, "v19": view19(e19) if s(e18) != s(e19) else None})
        out["regression_reconvert60"] = {"n": n, "ids_events_differ": [d["id"] for d in diffs if d["events_differ"]], "ids_annotated_only": [d["id"] for d in diffs if not d["events_differ"]], "l2_changed_ids": l2_change, "rows": diffs,
                                         "note": "v17 の採点値（L2 58/60 ほか）は変えない。ここは v18 と v19 の変換の差だけを見る"}
        crit["回帰: 保存した実応答 60 件の再変換で、差は範囲ごとの数量の注記だけで、L2 の判定が変わらない"] = n == 60 and not l2_change and not [d for d in diffs if d["events_differ"]]
        u.criteria = crit
        doc = M.head("V19-2_sem", "semantic_local_fixes_v19", FILES_S, criteria=crit, rules19=dict(I19.RULES19_DEFAULT), rules19r={"max_replace19": True, "withdraw_stated_levels19": True}, **out,
                     unverified=["実 LLM が上限・厳密一致・範囲ごとの数量をどの欄に出すか（v16 の指示文には数量の条件の欄がなく、条件は範囲の文の語から読む）", "旧 4 項目の上限・台数の水準（適用しない未対応の記録にした。実装していない）",
                                 "数量つきの維持（『今の 1 本のまま』）は v15 の保留のまま", "減らす数量の希望（『2 本減らして』）は v15 の保留のまま", "3 つ以上の範囲・『どちらか』の範囲の数量"])
        u.save("v2/v2_sem.json", doc)
        u.findings = [f"Q9r: 正しい組合せで東西・各 1 台・今回だけが保持される（v18 の判定は空だった）", f"数量の対照 {len(qrows)}/{len(ctl)}。v18 で独立の判定と不一致 {len(out['quantity_controls']['v18_independent_mismatch_ids'])} 件、v19 で期待未達 {len(out['quantity_controls']['v19_not_met'])} 件",
                      f"基準 {sum(crit.values())}/{len(crit)}"]
        u.unverified = doc["unverified"]
        M.show(crit)
        print("v19 not met:", out["quantity_controls"]["v19_not_met"], "| v18 mismatch:", out["quantity_controls"]["v18_independent_mismatch_ids"], "| changed:", out["quantity_controls"]["changed_v18_to_v19"])


COMMANDS = {"sem": cmd_sem}
