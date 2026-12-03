"""述べられた距離（stated-distance-v1、次版 v15-dev）。

利用者が数値・範囲・相対量で述べた距離を、意味ごとに別の記録として保持する。すべてを acceptable に変換しない。
- operation_target      今回の操作目標（「このベンチを3〜4m離して」）。その要求（同じ要求系列）の中だけ
- preferred_band        適用範囲を伴う希望帯（「普段は3〜4mくらいが好き」）。範囲（物体・期間）が言われた分だけ持ち越す
- acceptance_statement  受容の言明（「3〜4mならどこでもよい」）。両端を受容とする（L <= a、b <= U）。範囲の外が嫌だとは扱わない
- relative_wish         相対的な希望・訂正（「もう少し近づけて」「あと1m寄せて」）。今の指示として実行するだけで、境界を作らない
- no_preference         距離にこだわりが無いという明言。「何も言われていない」「範囲が分からない」とは別に記録する
提示案への「近すぎる／遠すぎる／このくらいがよい」は、従来どおり distance_pref（v1.1）の証拠にする（ここでは扱わない）。

1 つの発話から複数の記録を作れる（例: 「普段は3〜4mが好きだが、今日はこのベンチだけ6m以上」→ 希望帯（一般）と操作目標（例外））。
同じ発話から作った記録は同じ observation_id を持ち、独立した複数の観測とは数えない。

意味・対象・範囲の構造化は解釈器（interp-prompt-v6）が行い、lang.validate_stated が原文・数値・単位と照合する。
適用の判定・状態の組み立ては、この固定コードで行う（LLM に式を作らせない）。
"""
import copy

from .. import distance_pref as DP

VERSION = "stated-distance-v1"
STATE_VERSION = "b-state-v1"
KINDS = ("operation_target", "preferred_band", "acceptance_statement", "relative_wish", "no_preference")
VALUE_TYPES = {"operation_target": ("range", "point", "at_least", "at_most"),
               "preferred_band": ("range", "point", "at_least", "at_most"),
               "acceptance_statement": ("range", "point", "at_least", "at_most"),
               "relative_wish": ("delta",),
               "no_preference": ("none",)}
OBJECTS = ("this_object", "all_benches", "unknown")
DURATIONS = ("this_request", "this_task", "lasting", "unknown")
DIRECTIONS = ("closer", "farther")
BAND_KINDS = ("preferred_band", "no_preference")       # 同じ範囲の新しい言明が古いものを置き換える
LOCAL_KINDS = ("operation_target", "relative_wish")    # その要求の中だけ
MEANING_JA = {"operation_target": "今回の操作目標", "preferred_band": "適用範囲を伴う希望帯", "acceptance_statement": "受容の言明",
              "relative_wish": "相対的な希望・訂正", "no_preference": "距離にこだわりが無いという明言"}

# 意味ごとの使い道（対応表）。doc/research/nextver_v15/README.md §2 と同じ内容
USAGE = {
    "operation_target": {"store": True, "current_request": "同じ要求（要求系列）の候補選択で、A・B 共通の current_request に入れる",
                         "interval_estimate": False, "selection_llm": "後続の要求では B の not_applicable（別の要求の操作目標）としてだけ示す"},
    "preferred_band": {"store": True, "current_request": "同じ要求で述べた場合は適用する",
                       "interval_estimate": False,
                       "selection_llm": "B の stated_by_user（範囲が合う時）／uncertain（範囲不明）／not_applicable（別の物体・課題・期限切れ）"},
    "acceptance_statement": {"store": True, "current_request": "同じ要求で述べた場合は適用する",
                             "interval_estimate": True,
                             "selection_llm": "B の stated_by_user と estimated_boundaries（L <= a、b <= U。1 つの観測として数える）"},
    "relative_wish": {"store": True, "current_request": "解釈器の edit として実行する（従来どおり）。同じ要求系列の中だけ A・B 共通の current_request に入れる",
                      "interval_estimate": False, "selection_llm": "後続の要求には渡さない（受容境界・一般的な好みにしない）"},
    "no_preference": {"store": True, "current_request": "同じ要求で述べた場合は適用する", "interval_estimate": False,
                      "selection_llm": "B の stated_by_user（範囲が合う時）。「情報が無い」「範囲不明」とは別"},
    "distance_evaluation": {"store": True, "current_request": "v1.1 の要求系列の層（同じ系列）で使う", "interval_estimate": True,
                            "selection_llm": "B の estimated_boundaries（境界の制約と仮説の範囲。受容帯・希望帯そのものとして示さない）"},
}

NOTES_FOR_SELECTOR = [
    "状態に無いことは、利用者が否定したことを意味しない。",
    "estimated_boundaries の L・U の範囲は、受容境界の仮説が取り得る範囲で、利用者の受容帯・希望帯そのものではない。",
    "current_request（今回の指示・操作目標）は、ここにある好みより優先する。",
]


def settings(config):
    base = {"version": VERSION, "value_domain_m": [0.0, 30.0], "acceptance_to_interval": True, "preferred_band_to_interval": False,
            "max_not_applicable_in_state": 12, "max_drops_in_state": 5}
    return {**base, **((config or {}).get("stated_distance") or {})}


def new_state(cfg):
    return {"version": VERSION, "settings": dict(cfg), "items": [], "observations": [], "drops": [], "events": [],
            "seq": {"item": 0, "observation": 0, "event": 0}}


def _next(st, kind, prefix):
    st["seq"][kind] += 1
    return f"{prefix}{st['seq'][kind]:03d}"


def _log(st, event, **kw):
    e = {"event_id": _next(st, "event", "se"), "event": event, **kw}
    st["events"].append(e)
    return e


def value_text(v):
    t = v.get("type")
    f = lambda x: f"{x:g}m"
    if t == "range":
        return f"{v['a_m']:g}〜{v['b_m']:g}m"
    if t == "point":
        return f"{f(v['a_m'])}くらい"
    if t == "at_least":
        return f"{f(v['a_m'])}以上"
    if t == "at_most":
        return f"{f(v['b_m'] if v.get('b_m') is not None else v['a_m'])}以下"
    if t == "delta":
        d = {"closer": "木に近づける", "farther": "木から離す"}.get(v.get("direction"), "動かす")
        return (f"あと{v['a_m']:g}m " if v.get("a_m") is not None else "") + d
    return "距離のこだわりなし"


def v11_scope_kind(scope):
    """受容の言明を v1.1 の推定（distance_pref）へ入れるときの範囲の種類。v1.1 の層で、言明と同じ意味・期限を表せる場合だけ返す。
    - どのベンチも＋lasting → general（撤回まで。課題の終了でも残る。言明も lasting で残る）
    - どのベンチも＋この課題 → task（同じ課題。課題の終了で両方とも失効）
    - どちらかの軸が不明、またはこの要求だけ → unknown（同じ要求系列だけ。言明も同じ要求の外では保留・適用しない）
    - このベンチだけ＋この要求 → this_object（同じ系列・同じ対象）
    - このベンチだけ＋この課題／lasting、例外 → None。v1.1 には「同じ物体で系列・課題を越えて続く」層が無く、入れると
      課題の終了で区間の証拠だけが失効し、言明（lasting）と期限が食い違う（2026-12-03 夜の修正）。区間推定へは入れず、言明の欄だけで扱う。"""
    if scope.get("exception"):
        return None
    o, d = scope.get("objects"), scope.get("duration")
    if o == "all_benches" and d == "lasting":
        return "general"
    if o == "all_benches" and d == "this_task":
        return "task"
    if o == "this_object" and d in ("this_task", "lasting"):
        return None
    if o == "this_object" and d == "this_request":
        return "this_object"
    return "unknown"


# ------------------------------------------------------------------ 記録
def record(st, dp, dp_cfg, validated, *, request_id, turn, utterance, task_id, family_id, scene, selected_ids, reference_id,
           extractor):
    """検証済みの言明（lang.validate_stated の stated）を記録する。戻り値は作った記録のリスト。
    family_id は候補選択の前に分かっている系列（続き）なら入れる。新しい要求なら None で、提案の成立後に patch_family で埋める。"""
    if not validated:
        return []
    oid = _next(st, "observation", "ob")
    st["observations"].append({"observation_id": oid, "request_id": request_id, "turn": turn, "utterance": utterance,
                               "n_items": len(validated), "task_id": task_id})
    objs = {o["object_id"]: o for o in scene["objects"]}
    made = []
    for v in validated:
        tids = [t for t in (v.get("target_ids") or []) if t in objs] or list(selected_ids or [])
        target = tids[0] if len(tids) == 1 else None
        ttype = objs[target]["type_id"] if target else "bench"
        ref = v.get("reference_id") or reference_id
        sid = _next(st, "item", "ds")
        scope = dict(v["scope"])
        if v["kind"] == "operation_target":
            scope["duration"] = "this_request"            # 操作目標はその要求の中だけ（lang でも同じ規則）
        item = {"statement_id": sid, "observation_id": oid, "request_id": request_id, "turn": turn,
                "source_text": utterance, "source_span": v["source_span"], "source_kind": v["kind"],
                "value": dict(v["value"]), "value_text": value_text(v["value"]),
                "target_object_id": target, "target_type": ttype, "target_cue": v.get("target_cue") or "unknown",
                "reference_object_id": ref, "task_id": task_id, "request_family_id": family_id,
                "scope": scope, "status": "active", "supersedes": [], "superseded_by": None, "retracted_by": None,
                "ended_reason": None, "dp_evidence_ids": [], "extractor": extractor}
        _supersede_older(st, dp, item, request_id)
        st["items"].append(item)
        if v["kind"] == "acceptance_statement" and st["settings"].get("acceptance_to_interval", True) and target and ref:
            if v11_scope_kind(item["scope"]) is None:
                item["interval_evidence"] = "not_derived:scope_not_representable_in_v1.1"
            else:
                item["dp_evidence_ids"] = _acceptance_to_dp(dp, item)
                item["interval_evidence"] = "derived:" + v11_scope_kind(item["scope"])
        made.append(item)
        _log(st, "stated_recorded", statement_id=sid, observation_id=oid, kind=v["kind"], request_id=request_id)
    return made


def _same_axes(a, b):
    return (a["scope"].get("objects"), a["scope"].get("duration"), bool(a["scope"].get("exception"))) == \
           (b["scope"].get("objects"), b["scope"].get("duration"), bool(b["scope"].get("exception")))


def _supersede_older(st, dp, new, request_id):
    """希望帯・こだわりなしの新しい言明は、同じ範囲（物体・期間・例外）・同じ参照木の古い言明を置き換える。
    範囲のどちらかが不明なら、同じ要求系列・同じ対象の中だけで置き換える。受容の言明・操作目標は自動では置き換えない。"""
    if new["source_kind"] not in BAND_KINDS:
        return
    unknown = "unknown" in (new["scope"].get("objects"), new["scope"].get("duration"))
    for old in st["items"]:
        if old["status"] != "active" or old["source_kind"] not in BAND_KINDS or not _same_axes(old, new):
            continue
        if old["reference_object_id"] != new["reference_object_id"]:
            continue
        if (new["scope"].get("objects") == "this_object" or unknown) and old["target_object_id"] != new["target_object_id"]:
            continue
        if unknown and not (old["request_id"] == new["request_id"] or
                            (old["request_family_id"] and old["request_family_id"] == new["request_family_id"])):
            continue
        old["status"], old["superseded_by"] = "superseded", new["statement_id"]
        new["supersedes"].append(old["statement_id"])
        _log(st, "stated_superseded", old=old["statement_id"], new=new["statement_id"], request_id=request_id)


def _acceptance_to_dp(dp, item):
    """受容の言明を v1.1 の推定へ入れる（acceptable として両端。片側の言明は言われた端だけ）。1 つの観測として印を付ける。"""
    v = item["value"]
    pts = {"range": [v["a_m"], v["b_m"]], "point": [v["a_m"]], "at_least": [v["a_m"]],
           "at_most": [v["b_m"] if v.get("b_m") is not None else v["a_m"]]}.get(v["type"], [])
    kind = v11_scope_kind(item["scope"])
    ids = []
    for d in pts:
        eid = DP._next(dp, "evidence", "dv")
        dp["evidence"].append({
            "evidence_id": eid, "request_id": item["request_id"], "utterance_id": item["request_id"], "source_span": item["source_span"],
            "source_kind": "acceptance_statement", "extractor_version": item["extractor"], "evaluated_proposal_id": None,
            "evaluated_is_current": False, "scene_revision": None, "target_object_id": item["target_object_id"],
            "target_type": item["target_type"], "reference_object_id": item["reference_object_id"],
            "reference_policy": dp["settings"]["reference_policy"], "distance_m": round(float(d), 4), "feedback_kind": "acceptable",
            "explicit_distance_evaluation": False, "episode_id": None, "request_family_id": item["request_family_id"],
            "task_id": item["task_id"],
            "scope": {"kind": kind, "object_id": item["target_object_id"] if kind in ("this_object", "exception", "unknown") else None,
                      "object_type": item["target_type"], "task_id": item["task_id"], "confirmed_by": None,
                      "source_span": item["scope"].get("source_span")},
            "status": "active", "duplicate_of": None, "supersedes": None, "superseded_by": None, "retracted_by": None,
            "ended_reason": None, "scope_inherited": None, "statement_id": item["statement_id"], "observation_id": item["observation_id"]})
        ids.append(eid)
    DP.log(dp, "acceptance_statement_added", evidence_ids=ids, statement_id=item["statement_id"], request_id=item["request_id"])
    return ids


def record_drops(st, drops, *, request_id, turn, task_id):
    for d in drops or []:
        st["drops"].append({"request_id": request_id, "turn": turn, "task_id": task_id, "reasons": d.get("reasons"),
                            "raw_kind": (d.get("raw") or {}).get("kind") if isinstance(d.get("raw"), dict) else None,
                            "raw_span": str((d.get("raw") or {}).get("source_span") or "")[:80] if isinstance(d.get("raw"), dict) else ""})


def patch_family(st, dp, request_id, family_id):
    """提案が成立して系列が決まった後、その要求の記録に系列を入れる（受容の言明から作った v1.1 の証拠も）。"""
    n = 0
    for it in st["items"]:
        if it["request_id"] == request_id and it["request_family_id"] is None and family_id:
            it["request_family_id"] = family_id
            n += 1
            for e in dp["evidence"]:
                if e["evidence_id"] in it["dp_evidence_ids"]:
                    e["request_family_id"] = family_id
    if n:
        _log(st, "family_patched", request_id=request_id, family_id=family_id, n=n)
    return n


def retract(st, dp, spec, request_id):
    """「さっきの距離の好みは取り消す」。指定の種類の最新の有効な言明を撤回する（受容の言明から作った v1.1 の証拠も）。"""
    kind = (spec or {}).get("kind") or "any"
    pool = [it for it in st["items"] if it["status"] == "active" and it["source_kind"] in ("preferred_band", "acceptance_statement", "no_preference")
            and (kind == "any" or it["source_kind"] == kind)]
    if not pool:
        _log(st, "stated_retract_nothing", request_id=request_id, retract_kind=kind)
        return []
    it = pool[-1]
    it["status"], it["retracted_by"] = "retracted", request_id
    if it["dp_evidence_ids"]:
        DP.retract(dp, it["dp_evidence_ids"], request_id, reason="stated_retraction")
    _log(st, "stated_retracted", statement_id=it["statement_id"], request_id=request_id)
    return [it["statement_id"]]


def end_task(st, task_id, request_id):
    """課題の終了: その課題で述べられた、期間が「一般（lasting）」でない言明を失効させる（例外も失効）。一般は残す。"""
    ended = []
    for it in st["items"]:
        if it["status"] == "active" and it["task_id"] == task_id and \
                (it["scope"].get("duration") != "lasting" or it["scope"].get("exception")):
            it["status"], it["ended_reason"] = "task_ended", "task_end"
            ended.append(it["statement_id"])
    _log(st, "task_ended", task_id=task_id, ended=ended, request_id=request_id)
    return ended


# ------------------------------------------------------------------ 適用の判定
def applicability(it, ctx):
    """後続の候補選択に、この言明を使えるか。戻り値 (区分, 理由)。区分: applicable／held（未確定）／not_applicable。
    ctx: target_id, target_type, reference_id, task_id, family_id, request_id"""
    if it["status"] != "active":
        return "not_applicable", it["status"]
    same_req = it["request_id"] == ctx["request_id"] or (it["request_family_id"] and it["request_family_id"] == ctx.get("family_id"))
    same_target = it["target_object_id"] is None or it["target_object_id"] == ctx["target_id"]
    if it["reference_object_id"] and ctx.get("reference_id") and it["reference_object_id"] != ctx["reference_id"]:
        return "not_applicable", "other_reference_tree"
    if it["reference_object_id"] is None:
        return ("applicable", "same_request") if (same_req and same_target) else ("held", "reference_tree_unresolved")
    if it["source_kind"] in LOCAL_KINDS:
        return ("applicable", "same_request") if (same_req and same_target) else ("not_applicable", f"{it['source_kind']}_of_other_request")
    if same_req and same_target:
        return "applicable", "same_request"
    sc = it["scope"]
    if sc.get("exception"):
        return ("applicable", "exception_same_object_task") if (it["target_object_id"] == ctx["target_id"] and it["task_id"] == ctx["task_id"]) \
            else ("not_applicable", "exception_other_object_or_task")
    if sc.get("objects") == "unknown" or sc.get("duration") == "unknown":
        return "held", "scope_unknown"
    if sc["duration"] == "this_request":
        return "not_applicable", "this_request_only"
    if sc["objects"] == "this_object" and it["target_object_id"] != ctx["target_id"]:
        return "not_applicable", "other_object"
    if sc["objects"] == "all_benches" and it["target_type"] != ctx["target_type"]:
        return "not_applicable", "other_object_type"
    if sc["duration"] == "this_task" and it["task_id"] != ctx["task_id"]:
        return "not_applicable", "other_task"
    return "applicable", f"scope_{sc['objects']}_{sc['duration']}"


def current_request_info(st, ctx):
    """A・B 共通の current_request に入れる、この要求（同じ要求系列）の操作目標・相対的な希望。"""
    out = {"operation_targets": [], "relative_wishes": []}
    for it in st["items"]:
        if it["source_kind"] not in LOCAL_KINDS:
            continue
        cls, _ = applicability(it, ctx)
        if cls == "applicable":
            key = "operation_targets" if it["source_kind"] == "operation_target" else "relative_wishes"
            v = it["value"]
            row = {"value": it["value_text"], "said": it["source_span"], "turn": it["turn"], "type": v.get("type")}
            if v.get("type") == "range":
                row["range_m"] = [v["a_m"], v["b_m"]]
            elif v.get("type") in ("point", "at_least"):
                row["value_m"] = v["a_m"]
            elif v.get("type") == "at_most":
                row["value_m"] = v["b_m"] if v.get("b_m") is not None else v["a_m"]
            elif v.get("type") == "delta":
                row.update(direction=v.get("direction"), amount_m=v.get("a_m"))
            out[key].append(row)
    return out


def _brief(it, cls, why):
    row = {"id": it["statement_id"], "meaning": it["source_kind"], "meaning_ja": MEANING_JA[it["source_kind"]], "value": it["value_text"],
           "said": it["source_span"], "turn": it["turn"], "about_object": it["target_object_id"], "task": it["task_id"],
           "scope": {k: it["scope"].get(k) for k in ("objects", "duration", "exception")}}
    v = it["value"]
    if v.get("type") == "range":
        row["range_m"] = [v["a_m"], v["b_m"]]
    elif v.get("type") in ("point", "at_least"):
        row["value_m"] = v["a_m"]
    elif v.get("type") == "at_most":
        row["value_m"] = v["b_m"] if v.get("b_m") is not None else v["a_m"]
    row["applies" if cls == "applicable" else "reason"] = why
    return row


def selection_state(st, dp, dp_cfg, ctx):
    """B に渡す選好状態（b-state-v1）。その選択時点までに記録された観測だけから作る（後続の発話・評価側の真値は使わない）。
    明言（stated_by_user）・評価からの推定（estimated_boundaries）・未確定（uncertain）・適用しない（not_applicable）を分ける。"""
    stated, uncertain, notap = [], [], []
    for it in st["items"]:
        if it["source_kind"] in LOCAL_KINDS:
            cls, why = applicability(it, ctx)
            if cls != "applicable" and it["status"] in ("active", "task_ended"):
                notap.append(_brief(it, "not_applicable", why if it["status"] == "active" else it["status"]))
            continue                                       # この要求の操作目標・相対的希望は current_request（A・B 共通）
        cls, why = applicability(it, ctx)
        if cls == "applicable":
            stated.append(_brief(it, cls, why))
        elif cls == "held":
            uncertain.append({**_brief(it, cls, why), "kind": "stated_scope_unknown" if why == "scope_unknown" else why})
        elif it["status"] in ("active", "task_ended", "superseded"):
            notap.append(_brief(it, cls, why))
    est = estimated_boundaries(dp, dp_cfg, ctx)
    for eid in est.pop("_held_unknown", []):
        e = next((x for x in dp["evidence"] if x["evidence_id"] == eid), None)
        if e:
            uncertain.append({"kind": "evaluation_scope_unknown", "evidence_id": eid, "evaluation": e["feedback_kind"],
                              "distance_m": e["distance_m"], "about_object": e["target_object_id"], "task": e["task_id"]})
    drops = [d for d in st["drops"] if d["task_id"] == ctx["task_id"]][-st["settings"].get("max_drops_in_state", 5):]
    for d in drops:
        uncertain.append({"kind": "extraction_dropped", "turn": d["turn"], "reasons": d["reasons"], "said": d["raw_span"]})
    cap = st["settings"].get("max_not_applicable_in_state", 12)
    return {"state_version": STATE_VERSION, "stated_version": VERSION,
            "about": {"target_object_id": ctx["target_id"], "reference_tree_id": ctx.get("reference_id"),
                      "reference_how": ctx.get("reference_how"), "task_id": ctx["task_id"]},
            "stated_by_user": stated, "estimated_boundaries": est, "uncertain": uncertain, "not_applicable": notap[-cap:],
            "counts": {"stated_applicable": len(stated), "uncertain": len(uncertain), "not_applicable": len(notap),
                       "not_applicable_shown": len(notap[-cap:])},
            "notes": list(NOTES_FOR_SELECTOR)}


def estimated_boundaries(dp, dp_cfg, ctx):
    """v1.1 の層の選び方（S）で、適用できる評価（と受容の言明）から境界の制約を示す。根拠なし・片側未同定・矛盾を分ける。"""
    if not ctx.get("reference_id"):
        return {"status": "reference_tree_unresolved", "sources": [], "_held_unknown": []}
    layer, est, audit = DP.estimate_for(dp, "S", dp_cfg, target_id=ctx["target_id"], target_type=ctx["target_type"],
                                        reference_id=ctx["reference_id"], task_id=ctx["task_id"], family_id=ctx.get("family_id"),
                                        episode_id=None)
    used = set(est.get("used_evidence_ids") or [])
    src = [{"evidence_id": e["evidence_id"], "source": e.get("source_kind", "distance_evaluation"), "evaluation": e["feedback_kind"],
            "distance_m": round(e["distance_m"], 2), "scope": e["scope"]["kind"], "about_object": e["target_object_id"], "said": e["source_span"]}
           for e in dp["evidence"] if e["evidence_id"] in used]
    st = est.get("status")
    if st == "no_evidence":
        status = "no_applicable_evaluation"
    elif st == "conflict":
        status = "conflict"
    elif st == "identified_enough_for_ranking":
        status = "both_sides_constrained"
    elif st == "partially_identified":
        status = "lower_side_only" if est.get("lower_side_identified") else "upper_side_only"
    else:
        status = st
    out = {"status": status, "layer": layer, "sources": src, "_held_unknown": list(audit.get("held_unknown_scope") or [])}
    if st in ("identified_enough_for_ranking", "partially_identified"):
        c2 = {k: (round(v, 2) if isinstance(v, (int, float)) else v) for k, v in (est.get("constraints") or {}).items()}
        out["constraints"] = DP.describe(c2)               # 候補の距離と同じ 2 桁（A・B 共通の数値精度）
        out["boundary_hypotheses_m"] = {"L_range": est.get("L_range") if est.get("lower_side_identified") else None,
                                        "U_range": est.get("U_range") if est.get("upper_side_identified") else None,
                                        "note": "受容境界 L・U の仮説が取り得る範囲。利用者の受容帯・希望帯そのものではない"}
    if st == "conflict":
        out["conflict_reason"] = est.get("conflict_reason")
    return out


def public(st):
    return copy.deepcopy(st)


# ------------------------------------------------------------------ 今回の数値の操作目標の達成（記録用。候補は変えない）
POINT_TOLERANCE_M = 0.5        # 「4mくらい」の許容幅。2026-12-03 夜、開発診断の結果を見る前に固定（暫定値・実証済みではない）


def satisfies_target(d, t):
    """候補の参照木までの距離 d が、今回の操作目標 t（current_request_info の行）を満たすか。判定できなければ None。"""
    if d is None:
        return None
    ty = t.get("type")
    if ty == "range":
        lo, hi = t["range_m"]
        return lo - 1e-9 <= d <= hi + 1e-9
    if ty == "point":
        return abs(d - t["value_m"]) <= POINT_TOLERANCE_M + 1e-9
    if ty == "at_least":
        return d >= t["value_m"] - 1e-9
    if ty == "at_most":
        return d <= t["value_m"] + 1e-9
    return None

