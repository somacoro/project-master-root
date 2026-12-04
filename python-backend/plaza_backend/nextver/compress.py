"""履歴圧縮型の最小検証の選択入力（compress-v1、2026-12-04）。既存の v15・gate-vr-v2 の部品は変えない。

条件（同じ候補選択 LLM・共通プロンプト sel-ab-v3・同じ候補と順・現在要求・配置・参照木・生成設定）:
- F  全履歴 A: 選択入力の対話履歴は history_max_turns（80）までの全履歴、状態欄 null（A と同じ本文）。
- R  直近履歴のみ: 対話履歴・提示案を直近の窓に絞る。状態欄 null。
- C  R と同じ直近履歴＋実際に推定した状態から作る小さな選択用メモリ（状態欄だけが R と違う）。旧 GH の履歴の置き換え・注記は使わない。

直近の窓（選択結果を見る前に固定。システムが観測できる要求系列・手番だけを使う）:
- 現在要求の要求系列（進行中の訂正を含む）は、途中で切らずに全部残す。
- その直前に完了した要求系列を 1 つ残す（「こっちのベンチも」のような現在要求の理解に要る直前のやり取り）。
  要求系列は turn_map の family_id（無ければ要求 ID）で数える。知識の記録だけの要求（言明・撤回）も 1 つの要求系列とする。
- それより前の手番（完了した過去の要求系列・前の課題）は落とす。窓の開始以後の、要求に属さない手番
  （採否・課題終了・配置の復元の通知）は残す。presented_proposals も窓の開始以後の手番の案だけにする。
- 窓は利用者の撤回を意味しない。現在要求の構造化（対象・参照木・今回の操作目標）は全条件共通の欄にある。

選択用メモリ（compress-mem-v1。既存の状態 b-state-v1・V/R（gate-vr-v2）・証拠の記録から構成。新しい推定はしない）:
- preferences: 今回に適用できる希望帯・受容の言明・こだわりなし（V の stated）。原文の抜き出し・手番・範囲の言葉・ID つき。
- evaluation_constraints: 今回に適用できる評価からの境界の制約（片側・両側）と、評価した案の距離。L・U の仮説の範囲は出さない。
- restrictions: 利用者の撤回・言い直し・例外・対象限定・課題限定（R）のうち、出所の手番が窓の中に見えるものだけ
  （窓に見えない制限付きの値は再掲しない。古い希望を復活させないため、有効な好みにも入れない）。
- uncertain: 範囲が言われていない言明・評価、抽出・検証で捨てた発言、評価の矛盾。確定した好みとは別に示す。
- 何も無ければメモリは null（C は R と同じ入力）。原ログ・証拠台帳は監査用に別に保持する（選択入力の削減とは別）。
"""
import copy

from . import gated_v2 as GD2

VERSION = "compress-v1"
MEMORY_VERSION = "compress-mem-v1"
CONDITIONS = {"F": "llm_A_history", "R": "llm_A_history", "C": "llm_B_state"}     # 選択の記録上の条件名（共通の選択器で呼ぶ）
MEANING_JA = {"preferred_band": "希望帯", "acceptance_statement": "受容の言明", "no_preference": "距離のこだわりなし"}
EVAL_JA = {"too_close": "近すぎる", "too_far": "遠すぎる", "acceptable": "この距離でよい"}
STATUS_JA = {"lower_side_only": "近い側（これより近いと近すぎる）だけの制約", "upper_side_only": "遠い側（これより遠いと遠すぎる）だけの制約",
             "both_sides_constrained": "近い側と遠い側の両方の制約"}
READING_GUIDE = [
    "この欄は、直近の対話履歴に無い過去のやり取りも含めて、今回の対象の距離についてシステムが整理した記憶です。原文の抜き出し（said）と手番（turn）を残しています。",
    "preferences は、利用者が述べ、今回の対象・課題に当てはまる好みです。",
    "evaluation_constraints は、提示した案への評価から分かる境界の制約です。片側だけの制約は、希望する帯全体や最適な距離を表しません。",
    "restrictions は、利用者が取り消した・言い直した・限定した・一時的な例外とした距離の指定で、今回の好みの根拠にしません。",
    "uncertain は、範囲（どのベンチに・いつまで）が言われていない等で、今回に当てはまるか確定していない情報です。",
    "記憶に無いことは、利用者が否定したことを意味しません。今回の指示（current_request）が優先します。",
]


def window_start(snap):
    """直近の窓の開始手番（固定の規則）。戻り値 (開始手番, 記録)。"""
    h = snap["common"]["dialogue_history"]
    t_cur = h[-1]["turn"]
    tm = snap.get("turn_map") or []
    unit = lambda e: e.get("family_id") or ("req:" + e["request_id"])
    fam_now = (snap.get("ctx") or {}).get("family_id")
    ongoing = [e for e in tm if fam_now and e.get("family_id") == fam_now]
    start_now = min([min(e["turns"]) for e in ongoing if e.get("turns")] + [t_cur])
    first = {}
    for e in tm:
        if not e.get("turns") or (fam_now and e.get("family_id") == fam_now):
            continue
        u = unit(e)
        first[u] = min(first.get(u, 10 ** 9), min(e["turns"]))
    before = [(t, u) for u, t in first.items() if t < start_now]
    if not before:
        return h[0]["turn"], {"rule": "no_previous_family", "ongoing_start": start_now, "previous_unit": None}
    t_prev, u_prev = max(before)
    return t_prev, {"rule": "ongoing_family_plus_previous_family", "ongoing_start": start_now, "previous_unit": u_prev, "previous_start": t_prev}


def windowed_common(snap):
    w0, info = window_start(snap)
    c = copy.deepcopy(snap["common"])
    full_h = c["dialogue_history"]
    c["dialogue_history"] = [x for x in full_h if x["turn"] >= w0]
    c["presented_proposals"] = [p for p in c.get("presented_proposals") or [] if p.get("description_turn", 0) >= w0]
    info.update(window_start=w0, turns_full=len(full_h), turns_window=len(c["dialogue_history"]),
                dropped_turns=[x["turn"] for x in full_h if x["turn"] < w0],
                presented_full=len(snap["common"].get("presented_proposals") or []), presented_window=len(c["presented_proposals"]))
    return c, info


def build_memory(snap, w0):
    st, g = snap["state"], snap["gate"]
    if st is None or st.get("unsupported"):
        return None, {"reason": "unsupported"}
    prefs = []
    for x in st.get("stated_by_user") or []:
        if x.get("meaning") not in MEANING_JA:
            continue
        row = {"id": x["id"], "meaning": MEANING_JA[x["meaning"]], "value": x["value"], "said": x.get("said"), "turn": x.get("turn"),
               "about_object": x.get("about_object"), "scope": x.get("scope")}
        for k in ("range_m", "value_m"):
            if x.get(k) is not None:
                row[k] = x[k]
        prefs.append(row)
    eb = st.get("estimated_boundaries") or {}
    evc = None
    if eb.get("status") in STATUS_JA:
        evc = {"status": STATUS_JA[eb["status"]], "constraints": eb.get("constraints"),
               "evaluations": [{"evaluation": EVAL_JA.get(s["evaluation"], s["evaluation"]), "distance_of_presented_proposal_m": s["distance_m"],
                                "about_object": s.get("about_object"), "said": s.get("said"), "id": s.get("evidence_id")} for s in eb.get("sources") or []]}
    restr = [{"id": r["statement_id"], "value": r["value_text"], "restriction": r["kind_ja"], "about_object": r.get("about_object"),
              "task": r.get("task"), "turn": r["turn"], "said": r.get("source_span")}
             for r in g.get("restrictions") or [] if isinstance(r.get("turn"), int) and r["turn"] >= w0]
    unc = []
    for x in st.get("uncertain") or []:
        k = x.get("kind")
        if k == "stated_scope_unknown":
            unc.append({"id": x.get("id"), "value": x.get("value"), "said": x.get("said"), "turn": x.get("turn"),
                        "why": "範囲（どのベンチに・いつまで）が言われていない"})
        elif k == "evaluation_scope_unknown":
            unc.append({"id": x.get("evidence_id"), "evaluation": EVAL_JA.get(x.get("evaluation"), x.get("evaluation")),
                        "distance_of_presented_proposal_m": x.get("distance_m"), "why": "評価の範囲が言われていない"})
        elif k == "extraction_dropped":
            unc.append({"said": x.get("said"), "turn": x.get("turn"), "why": "システムが数値などを確かめられず保存しなかった発言"})
    if eb.get("status") == "conflict":
        unc.append({"why": "評価どうしが矛盾している", "detail": eb.get("conflict_reason")})
    rec = {"preferences": len(prefs), "evaluation_constraints": bool(evc), "restrictions_visible": len(restr),
           "restrictions_hidden_by_window": sum(1 for r in g.get("restrictions") or [] if not (isinstance(r.get("turn"), int) and r["turn"] >= w0)),
           "uncertain": len(unc), "V_absent_reasons": g.get("V_absent_reasons")}
    if not (prefs or evc or restr or unc):
        return None, rec
    mem = {"memory_version": MEMORY_VERSION,
           "about": {"target_object_id": (st.get("about") or {}).get("target_object_id"), "reference_tree_id": (st.get("about") or {}).get("reference_tree_id"),
                     "task_id": (st.get("about") or {}).get("task_id")},
           "preferences": prefs, "evaluation_constraints": evc, "restrictions": restr, "uncertain": unc, "reading_guide": list(READING_GUIDE)}
    return mem, rec


def condition_input(cond, snap):
    """戻り値 (common, 状態欄, 記録)。F は A と同じ本文。R・C は窓の common を共有し、C だけ状態欄にメモリを入れる。"""
    if cond == "F":
        c, s = GD2.condition_input("llm_A_history", snap)
        return c, s, {"window": None}
    c, info = windowed_common(snap)
    if cond == "R":
        return c, None, {"window": info}
    if cond == "C":
        mem, rec = build_memory(snap, info["window_start"])
        return c, mem, {"window": info, "memory": rec}
    raise ValueError(cond)
