"""履歴圧縮型の選択用メモリの別版（compress-v2 ／ compress-mem-v2、2026-12-04 第1段階）。compress-v1（compress.py）は変えない。

変更は「既知の適用情報の出力漏れ」の修正だけ（新しい範囲推定・一般化・更新式・特徴・質問方策は足さない）:
- evaluation_constraints の各評価に、元の証拠（dp_evidence）に既にある適用範囲（kind・確認の回答 ID・範囲の抜き出し）・
  課題・手番を出す。v1 は評価の範囲を落としていた（compress-v1 の Q7・O1 で C が「別のベンチの評価が当てはまるとは限らない」とした原因）。
  範囲の種類の説明は、既存の v1.1 の定義（distance_pref.ANSWERS・stated.v11_scope_kind）の言い換えで、新しい解釈ではない。
- preferences に課題（task）を出す（v1 は範囲を出していたが課題を落としていた）。
- uncertain（範囲不明の言明）に、意味・対象・課題・元の範囲（unknown を含む）を出す。評価の範囲不明には、抜き出し・手番・課題を出す。
- restrictions（窓に見える利用者の制限）に、意味と範囲の抜き出し（scope_span）を出す。

変えないもの:
- 窓の規則（compress.window_start・windowed_common）。F・R の入力は v1 と同じ（バイト一致）。
- 何を入れるか（有効な V・評価からの制約・窓に見える R・未確定）。範囲不明は持ち越さない（uncertain のまま）。撤回・置換・例外・失効した値は入れない。
- 元データに無い適用情報は補わない。対象 ID だけから一般的な好みや転用禁止へ変換しない。読み方の説明（reading_guide）は v1 と同じ。
"""
from . import compress as CP1

VERSION = "compress-v2"
MEMORY_VERSION = "compress-mem-v2"
READING_GUIDE = CP1.READING_GUIDE           # v1 と同じ（出力の欄を足しただけ）
MEANING_JA = {**CP1.MEANING_JA, "operation_target": "今回の操作目標", "relative_wish": "相対的な希望・訂正"}
# 既存の v1.1 の範囲の種類（distance_pref.SCOPES）の説明。ANSWERS（確認の選択肢）と stated.v11_scope_kind の対応の言い換え。
SCOPE_KIND_JA = {"general": "普段の好み（どのベンチにも。撤回まで続き、課題の終了でも残る）",
                 "task": "今回の課題の間、どのベンチにも（課題の終了で失効）",
                 "this_object": "このベンチだけ（同じ要求系列の中）",
                 "exception": "一時的な例外",
                 "unknown": "範囲が言われていない"}

window_start = CP1.window_start
windowed_common = CP1.windowed_common


def _turn_of_request(snap):
    m = {}
    for e in snap.get("turn_map") or []:
        if e.get("turns"):
            m[e["request_id"]] = min(e["turns"])
    return m


def _eval_scope(ev):
    """dp_evidence の scope から、既にある情報だけを出す（補完しない）。"""
    sc = (ev or {}).get("scope") or {}
    k = sc.get("kind")
    if k is None:
        return None
    out = {"kind": k, "meaning": SCOPE_KIND_JA.get(k, k)}
    if sc.get("confirmed_by"):
        out["confirmed_by"] = f"範囲の確認への回答（{sc['confirmed_by']}）"
    if sc.get("source_span"):
        out["said"] = sc["source_span"]
    return out


def build_memory(snap, w0):
    st, g = snap["state"], snap["gate"]
    if st is None or st.get("unsupported"):
        return None, {"reason": "unsupported"}
    dpe = {e["evidence_id"]: e for e in snap.get("dp_evidence") or []}
    rturn = _turn_of_request(snap)
    prefs = []
    for x in st.get("stated_by_user") or []:
        if x.get("meaning") not in CP1.MEANING_JA:
            continue
        row = {"id": x["id"], "meaning": CP1.MEANING_JA[x["meaning"]], "value": x["value"], "said": x.get("said"), "turn": x.get("turn"),
               "about_object": x.get("about_object"), "task": x.get("task"), "scope": x.get("scope")}
        for k in ("range_m", "value_m"):
            if x.get(k) is not None:
                row[k] = x[k]
        prefs.append(row)
    eb = st.get("estimated_boundaries") or {}
    evc = None
    if eb.get("status") in CP1.STATUS_JA:
        evs = []
        for s in eb.get("sources") or []:
            ev = dpe.get(s.get("evidence_id"))
            row = {"id": s.get("evidence_id"), "evaluation": CP1.EVAL_JA.get(s["evaluation"], s["evaluation"]),
                   "distance_of_presented_proposal_m": s["distance_m"], "about_object": s.get("about_object"), "said": s.get("said"),
                   "turn": rturn.get((ev or {}).get("request_id")), "task": (ev or {}).get("task_id")}
            sc = _eval_scope(ev)
            if sc is None and s.get("scope"):
                sc = {"kind": s["scope"], "meaning": SCOPE_KIND_JA.get(s["scope"], s["scope"])}
            if sc is not None:
                row["scope"] = sc
            evs.append(row)
        evc = {"status": CP1.STATUS_JA[eb["status"]], "constraints": eb.get("constraints"), "evaluations": evs}
    restr = []
    for r in g.get("restrictions") or []:
        if not (isinstance(r.get("turn"), int) and r["turn"] >= w0):
            continue
        row = {"id": r["statement_id"], "meaning": MEANING_JA.get(r.get("meaning"), r.get("meaning")), "value": r["value_text"],
               "restriction": r["kind_ja"], "about_object": r.get("about_object"), "task": r.get("task"), "turn": r["turn"],
               "said": r.get("source_span")}
        if r.get("scope_span"):
            row["scope_said"] = r["scope_span"]
        restr.append(row)
    unc = []
    for x in st.get("uncertain") or []:
        k = x.get("kind")
        if k == "stated_scope_unknown":
            row = {"id": x.get("id"), "meaning": CP1.MEANING_JA.get(x.get("meaning"), x.get("meaning_ja") or x.get("meaning")),
                   "value": x.get("value"), "said": x.get("said"), "turn": x.get("turn"), "about_object": x.get("about_object"),
                   "task": x.get("task"), "scope": x.get("scope"), "why": "範囲（どのベンチに・いつまで）が言われていない"}
            for kk in ("range_m", "value_m"):
                if x.get(kk) is not None:
                    row[kk] = x[kk]
            unc.append(row)
        elif k == "evaluation_scope_unknown":
            ev = dpe.get(x.get("evidence_id"))
            unc.append({"id": x.get("evidence_id"), "evaluation": CP1.EVAL_JA.get(x.get("evaluation"), x.get("evaluation")),
                        "distance_of_presented_proposal_m": x.get("distance_m"), "about_object": x.get("about_object"),
                        "said": (ev or {}).get("source_span"), "turn": rturn.get((ev or {}).get("request_id")), "task": (ev or {}).get("task_id"),
                        "why": "評価の範囲が言われていない"})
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
    """戻り値 (common, 状態欄, 記録)。F・R は compress-v1 と同じ。C だけ compress-mem-v2。"""
    if cond in ("F", "R"):
        return CP1.condition_input(cond, snap)
    if cond == "C":
        c, info = windowed_common(snap)
        mem, rec = build_memory(snap, info["window_start"])
        return c, mem, {"window": info, "memory": rec}
    raise ValueError(cond)
