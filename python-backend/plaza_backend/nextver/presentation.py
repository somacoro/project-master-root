"""状態の提示方法だけを変える開発比較（2026-12-03 深夜、API の結果を見る前に固定）。版: state-presentation-v1

- 共通プロンプト sel-ab-v3: sel-ab-v2 から、preference_state の各欄の説明の段落だけを
  「読み方は preference_state.reading_guide にある」という中立の文に置き換えた。A・B0・B1 で同じ文。
- B0: v15 開発診断の B と同じ状態（保存済みの b-state-v1）に、sel-ab-v2 のシステム文にあった状態の説明を
  reading_guide として移したもの（事実・説明の内容は同じ。置き場所だけが違う）。
- B1: 同じ b-state-v1 から作る、提示だけを変えた版（b-state-v1-presentation-b1）。新しい事実・正解は足さない。
  - 利用者が言ったこと（原文・数値・手番・原文から読み取った範囲）と、システムの保守的な保存の扱いを分けて示す。
  - 保存の扱い: applicable_now／kept_unconfirmed（範囲が言われていないため保留）／not_carried_by_system_policy
    （前の要求の操作目標・相対的な希望、期限が言われていない言明の課題終了での失効など、システムの方針）／
    restricted_by_user（利用者が言った対象の限定・例外・今回だけ・言い直し）。
  - 未確定は「好みが無い」「当てはまらないと確定」とは違う、片側の境界は希望帯全体や最適距離ではない、
    状態に無いことは履歴に判断材料が無いという意味ではない、と読み方に書く。
  - 境界の仮説の幅（L・U の範囲）は示さない（観測ではなく派生量で、帯と読み違えやすいため）。評価した案の距離と評価、制約の式は示す。
  - 未確定の情報を一般的な好みへ昇格させない（保存の扱いの印は変えない）。
更新式・質問の方策・抽出・証拠の採用規則・範囲と期限・候補・距離の定義は変えない。
"""
import copy

from . import selector as SEL

VERSION = "state-presentation-v1"
PROMPT_VERSION_V3 = "sel-ab-v3"
_V2_STATE_PARAGRAPH = """- preference_state は、システムがこれまでの観測から整理した利用者の情報です。null の場合は提供されていません（好みが無いという意味ではありません）。
  stated_by_user は利用者が明言し、今回の対象・課題に当てはまる内容。estimated_boundaries は提示した案への評価から推定した受容境界の制約で、L・U の範囲は境界の仮説が取り得る範囲です（利用者の受容帯・希望帯そのものではありません）。
  uncertain は適用範囲が言われていない等で未確定の情報、not_applicable は別の物体・別の課題・別の要求について述べられた情報です。
  状態に無いことは、利用者が否定したことを意味しません。"""
_V3_STATE_PARAGRAPH = """- preference_state は、システムがこれまでの観測から整理した補助情報です。読み方は preference_state.reading_guide に書かれています。null の場合は提供されていません（好みが無いという意味ではありません）。"""
assert SEL.SYSTEM_PROMPT_AB.count(_V2_STATE_PARAGRAPH) == 1, "sel-ab-v2 の状態の段落が見つからない"
SYSTEM_PROMPT_AB_V3 = SEL.SYSTEM_PROMPT_AB.replace(_V2_STATE_PARAGRAPH, _V3_STATE_PARAGRAPH)

# B0: sel-ab-v2 のシステム文にあった状態の説明（同じ文を移しただけ）
B0_READING_GUIDE = [
    "stated_by_user は利用者が明言し、今回の対象・課題に当てはまる内容。",
    "estimated_boundaries は提示した案への評価から推定した受容境界の制約で、L・U の範囲は境界の仮説が取り得る範囲です（利用者の受容帯・希望帯そのものではありません）。",
    "uncertain は適用範囲が言われていない等で未確定の情報、not_applicable は別の物体・別の課題・別の要求について述べられた情報です。",
    "状態に無いことは、利用者が否定したことを意味しません。",
]

B1_READING_GUIDE = [
    "この preference_state は、対話履歴から自動で整理した部分的な補助情報で、対話履歴の代わりではありません。状態に情報が無いことは、対話履歴に判断材料が無いという意味ではありません。",
    "user_statements は、利用者が実際に言った距離についての発言です（said は原文の抜き出し、turn は手番）。user_stated_scope は、システムが原文から読み取った適用範囲で、unknown はその点が言われていないことを表します。",
    "system_storage は、システムが保守的に決めた保存の扱いで、利用者が言ったことではありません。",
    "system_storage が kept_unconfirmed の発言は、適用範囲が言われていないためシステムが保留しているだけです。好みが無いことも、今回に当てはまらないと確定したことも意味しません。",
    "system_storage が not_carried_by_system_policy の発言（前の要求のための操作目標・相対的な希望、期限が言われていない発言の課題終了での失効など）は、システムの保存の方針で持ち越していないだけで、利用者が今回は違うと言ったわけではありません。",
    "system_storage が restricted_by_user の発言は、利用者が自分で言った制限（このベンチだけ、点検などの一時的な例外、今回の展示だけ、言い直し・取り消し）があるものです。この制限は守ってください。",
    "evaluations は、提示した案（その距離）への利用者の評価です。boundary_constraints は評価から分かる境界の制約で、片側だけの制約は、希望する距離の帯全体や最適な距離を表しません。",
    "unreadable_statements は、システムが数値などを確かめられず保存しなかった発言です。発言そのものは対話履歴にあります。",
    "今回の指示（current_request）は、過去の好みより優先します。",
]

EVAL_JA = {"too_close": "近すぎる", "too_far": "遠すぎる", "acceptable": "この距離でよい"}
USER_RESTRICTION = {"superseded": "後の発言で言い直された", "retracted": "利用者が取り消した",
                    "exception_other_object_or_task": "利用者が一時的な例外と言った（別の物体・別の課題）",
                    "other_object": "利用者が対象を限定した", "other_object_type": "利用者が対象を限定した",
                    "other_task": "利用者が今回の課題に限ると言った", "this_request_only": "利用者がその要求に限ると言った"}


def present_b0(state):
    """B0: 保存済みの状態に、sel-ab-v2 のシステム文の説明を reading_guide として移す。"""
    if state is None:
        return None
    s = copy.deepcopy(state)
    s["reading_guide"] = list(B0_READING_GUIDE)
    return s


def _storage(section, x):
    """保存の扱いの分類（固定の規則。保存済みの状態の欄・理由・原文から読み取った範囲だけを使う）。"""
    if section == "stated":
        return "applicable_now", "利用者が述べた範囲が、今回の対象・課題に当てはまる"
    if section == "held":
        return "kept_unconfirmed", "適用範囲（どのベンチに・いつまで）が言われていないため、システムが保留している"
    sc = x.get("scope") or {}
    why = x.get("reason") or ""
    local = x.get("meaning") in ("operation_target", "relative_wish")
    if why in ("superseded", "retracted"):
        return "restricted_by_user", USER_RESTRICTION[why]
    if sc.get("exception"):
        return "restricted_by_user", "利用者が一時的な例外と言った"
    if not local:
        if why in USER_RESTRICTION:
            return "restricted_by_user", USER_RESTRICTION[why]
        if why == "task_ended" and sc.get("duration") == "this_task":
            return "restricted_by_user", "利用者が今回の課題に限ると言い、その課題が終わった"
        if why == "task_ended" and sc.get("objects") == "this_object":
            return "not_carried_by_system_policy", "対象は限定されているが期限が言われておらず、課題の終わりでシステムが失効させた"
        if why == "task_ended":
            return "not_carried_by_system_policy", "期限が言われていないため、課題の終わりでシステムが失効させた"
        return "not_carried_by_system_policy", f"システムの保存の方針（{why}）"
    if why == "task_ended":
        return "not_carried_by_system_policy", "その要求のための指示として扱い、課題の終わりでシステムが失効させた"
    return "not_carried_by_system_policy", "前の要求のための指示として扱い、システムは持ち越していない"


def _statement(section, x):
    st, why = _storage(section, x)
    row = {"turn": x.get("turn"), "said": x.get("said"), "value": x.get("value"), "about_object": x.get("about_object"), "task": x.get("task"),
           "system_meaning": x.get("meaning_ja"), "user_stated_scope": x.get("scope"),
           "system_storage": {"status": st, "why": why}}
    for k in ("range_m", "value_m"):
        if x.get(k) is not None:
            row[k] = x[k]
    return row


def present_b1(state):
    """B1: 同じ観測事実の提示だけを変えた版。保存済みの b-state-v1 だけから作る（新しい事実を足さない）。"""
    if state is None:
        return None
    if state.get("unsupported"):
        return {"state_version": VERSION + "-b1", "unsupported": state["unsupported"], "reading_guide": list(B1_READING_GUIDE)}
    rows = [_statement("stated", x) for x in state.get("stated_by_user") or []]
    rows += [_statement("held", x) for x in state.get("uncertain") or [] if x.get("kind") == "stated_scope_unknown"]
    rows += [_statement("notap", x) for x in state.get("not_applicable") or []]
    rows.sort(key=lambda r: (r["turn"] is None, r["turn"] or 0))
    eb = state.get("estimated_boundaries") or {}
    evals = [{"evaluation": EVAL_JA.get(s["evaluation"], s["evaluation"]), "distance_of_presented_proposal_m": s["distance_m"],
              "about_object": s.get("about_object"), "said": s.get("said"), "source": s.get("source"),
              "system_storage": {"status": "applicable_now", "why": f"評価の範囲（{s.get('scope')}）が今回に当てはまる"}}
             for s in eb.get("sources") or []]
    evals += [{"evaluation": EVAL_JA.get(x.get("evaluation"), x.get("evaluation")), "distance_of_presented_proposal_m": x.get("distance_m"),
               "about_object": x.get("about_object"),
               "system_storage": {"status": "kept_unconfirmed", "why": "評価の適用範囲が言われていないため、システムが保留している"}}
              for x in state.get("uncertain") or [] if x.get("kind") == "evaluation_scope_unknown"]
    side = {"both_sides_constrained": "近い側と遠い側の両方に制約がある", "lower_side_only": "近い側（これより近いと近すぎる）だけの制約",
            "upper_side_only": "遠い側（これより遠いと遠すぎる）だけの制約", "conflict": "評価どうしが矛盾している",
            "no_applicable_evaluation": "今回に当てはまる評価は無い", "reference_tree_unresolved": "参照する木が決まらない"}.get(eb.get("status"), eb.get("status"))
    bc = {"status": side}
    if eb.get("constraints"):
        bc["constraints"] = eb["constraints"]
    if eb.get("conflict_reason"):
        bc["conflict_reason"] = eb["conflict_reason"]
    unread = [{"turn": x.get("turn"), "said": x.get("said")} for x in state.get("uncertain") or [] if x.get("kind") == "extraction_dropped"]
    return {"state_version": VERSION + "-b1", "about": state.get("about"), "reading_guide": list(B1_READING_GUIDE),
            "user_statements": rows, "evaluations": evals, "boundary_constraints": bc, "unreadable_statements": unread}


def b1_has_facts(b1):
    """B1 が A に足す観測事実を持つか（発言・評価・読めなかった発言のどれかがある）。無ければ A と同じ情報量として数える。"""
    return bool(b1 and (b1.get("user_statements") or b1.get("evaluations") or b1.get("unreadable_statements")))


class ABSelectorV3(SEL.ABSelector):
    """共通プロンプト sel-ab-v3（A・B0・B1 で同じ）。応答の検証・再試行・失敗の扱いは ABSelector と同じ。"""

    def __init__(self, config, transport=None, api_key=None):
        super().__init__(config, transport=transport, api_key=api_key)
        self.id = self.id.replace(SEL.PROMPT_VERSION, PROMPT_VERSION_V3)

    def messages(self, common, state):
        import json
        return [{"role": "system", "content": SYSTEM_PROMPT_AB_V3},
                {"role": "user", "content": json.dumps(SEL.build_user(common, state), ensure_ascii=False)}]
