"""V/R ゲート gate-vr-v2（2026-12-04）。gate-vr-v1（gate.py、系列診断 v1 の凍結に含まれるので変えない）からの最小修正。

修正点: R の「対象限定」を、解釈器の objects=this_object と範囲の抜き出しがあることだけで決めない。次を区別する。
- 今回の操作対象の指定（「このベンチを動かして」「こっちのベンチも」）         → R にしない（operation_target_designation）
- 利用者が述べた転用制限                                                    → R（user_object_limit）
    限定・特別扱いの語（だけ・のみ・に限って・限定・専用・特別・別扱い）が範囲の抜き出しにある、または
    発話が他の物体の扱いの違いを述べる（「ほかのベンチは〜だが、このベンチは」「他と違って」）。
    ただし「ほかはそのまま」「ほかは動かさないで」のような、今回の操作の範囲だけの言い方は転用制限にしない。
- 判断できないもの（「このベンチは木陰で使いたいので」のように、物体を話題にしているだけ）→ R にしない。
  一般的な好みにも変えない（stated.applicability の扱い、A と同じ生履歴に任せる）。記録は not_restricted に残す。
撤回・言い直し・一時的な例外・課題限定（今回だけ・この展示の間）の扱いは v1 と同じ。V の判定も v1 と同じ。
限定の語の有無だけに依存しない（他の物体との対比で限定が成り立つ例、指示語だけの例をテストで対照にする）。
"""
import copy
import re

from . import gate as G1
from . import stated as SD

VERSION = "gate-vr-v2"
LIMIT_WORDS = re.compile(r"だけ|のみ|に限って|に限り|に限る|限定|専用|特別|別扱い")
OTHERS = re.compile(r"(?:ほか|他|残り|それ以外|別)の?(?:ベンチ|もの|物)?(?:は|には|と違って|とは違って|と違い|とは別)")
OPERATION_ONLY = re.compile(r"そのまま|動かさ|触ら|今のまま|変えず|変えない|いじら")
DESIGNATION = re.compile(r"^(?:この|その|あの|こっちの|そっちの|あっちの|こちらの|そちらの|あちらの|中央の|真ん中の|右の|左の|奥の|手前の)?"
                         r"(?:ベンチ|これ|それ|あれ|こっち|こちら|そっち|そちら)(?:を|も|が|に|で)?[、。]?$")
ROLE_JA = {"user_transfer_restriction": "利用者が述べた転用制限", "operation_target_designation": "今回の操作対象の指定",
           "undeterminable": "判断できない（物体を話題にしているだけ）", "undeterminable_no_user_words": "判断できない（範囲の言葉が無い）"}


def object_scope_role(it):
    """objects=this_object の記録が、利用者の述べた転用制限かを判定する。this_object でなければ None。"""
    sc = it.get("scope") or {}
    if sc.get("objects") != "this_object":
        return None
    span = (sc.get("source_span") or "").strip()
    text = it.get("source_text") or ""
    if not span:
        return "undeterminable_no_user_words"
    if LIMIT_WORDS.search(span):
        return "user_transfer_restriction"
    for m in OTHERS.finditer(text):
        tail = text[m.end(): m.end() + 12]
        if not OPERATION_ONLY.search(tail):
            return "user_transfer_restriction"
    if DESIGNATION.match(span):
        return "operation_target_designation"
    return "undeterminable"


def _r_kind(it, ctx):
    sc = it.get("scope") or {}
    if it["status"] == "retracted":
        return "user_retraction", "retracted_by_user"
    if it["status"] == "superseded":
        return "user_replacement", "superseded_by_user"
    if sc.get("exception"):
        if it.get("target_object_id") != ctx.get("target_id"):
            return "user_exception", "exception_other_object"
        if it.get("task_id") != ctx.get("task_id") or it["status"] == "task_ended":
            return "user_exception", "exception_task_over"
        return None, "exception_same_object_task_other_request"
    if sc.get("objects") == "this_object" and it.get("target_object_id") and it["target_object_id"] != ctx.get("target_id"):
        role = object_scope_role(it)
        if role == "user_transfer_restriction":
            return "user_object_limit", "object_limit_other_object"
        if role is not None:
            return None, f"object_scope_{role}"
    if G1._user_scope(it) and sc.get("duration") == "this_task" and it.get("task_id") != ctx.get("task_id"):
        return "user_task_limit", "task_limit_other_task"
    return None, None


def restrictions(st, ctx):
    out, nonr = [], []
    if st is None:
        return out, nonr
    for it in st["items"]:
        if G1._other_tree(it, ctx):
            nonr.append({"statement_id": it["statement_id"], "why": "other_reference_tree"})
            continue
        cls, why = SD.applicability(it, ctx)
        if cls == "applicable" and it["status"] == "active":
            continue
        kind, rwhy = _r_kind(it, ctx)
        if kind:
            p = G1._prov(it, kind, rwhy, ctx)
            if kind == "user_object_limit":
                p["object_scope_role"] = object_scope_role(it)
            out.append(p)
        else:
            nonr.append({"statement_id": it["statement_id"], "why": rwhy or why, "status": it["status"], "meaning": it["source_kind"],
                         "class": "held" if cls == "held" else "system_policy_or_other",
                         **({"object_scope_role": object_scope_role(it)} if object_scope_role(it) else {})})
    base = [r for r in out if r["kind"] in ("user_exception", "user_object_limit", "user_task_limit") and r["request_family"]]
    have = {r["statement_id"] for r in out}
    for it in st["items"]:
        if it["statement_id"] in have:
            continue
        for r in base:
            if it.get("request_family_id") == r["request_family"] and it["value_text"] == r["value_text"] and it["statement_id"] != r["statement_id"]:
                cls, _ = SD.applicability(it, ctx)
                if cls == "applicable" and it["status"] == "active":
                    continue
                p = G1._prov(it, "same_family_restatement", f"restates {r['statement_id']}", ctx)
                p["restates"] = r["statement_id"]
                out.append(p)
                have.add(it["statement_id"])
                nonr[:] = [x for x in nonr if x["statement_id"] != it["statement_id"]]
                break
    return out, nonr


def assess(st, state, ctx, dp=None):
    """V は gate-vr-v1 と同じ規則。R だけ restrictions（v2）で作り直す。"""
    g = G1.assess(st, state, ctx, dp)
    if state is None or state.get("unsupported"):
        g["version"] = VERSION
        return g
    R, nonr = restrictions(st, ctx)
    absent = [x for x in g["V_absent_reasons"] if x != "system_policy_not_carried"] if not g["V"] else []
    if not g["V"]:
        if any(x.get("class") == "system_policy_or_other" for x in nonr):
            absent.append("system_policy_not_carried")
        absent = [x for x in absent if x != "no_evidence"] or ["no_evidence"]
    V = g["V"]
    branch = ("V_and_R" if R else "V_only") if V else ("R_only" if R else "none")
    return {**g, "version": VERSION, "R": bool(R), "branch": branch, "restrictions": R, "not_restricted": nonr,
            "V_absent_reasons": [] if V else absent}
