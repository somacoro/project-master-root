"""比較用の統合設定（pw-config-v12、開発版・未採用）。どの規則・候補集合・編集権限・評価を接続したかを一つの名前で切り替える。

プロファイル（rules は rules12 に渡す規則、permission は permissions12 の名前、candidates は候補集合の作り方）
  v10_INT-C   … v10 の統合条件（回帰）
  v11_X1・v11_S-act・v11_S-cond・v11_S-net … v11 の P002 の診断条件（回帰）
  int12_base  … 暫定の基本方針（下の BASE_POLICY）。正式採用ではない
候補集合の設定は巡ごとに切り替えられる（ScheduledEnv）。提示済みの案ごとに、その時点の公開環境と候補生成の設定を記録し、後で足した置き場・形を過去の巡の判断に使わない。
"""
import copy

from ..consensus_w11 import env11 as E11
from .rules12 import describe, rules12

CONFIG12_VERSION = "pw-config-v12"
INT_C = {"unit": True, "level": True, "maintain": True, "meaning_rule": True, "meaning_eval": True, "unmet_count": "dedup", "suff_map": "matched", "dedup": "named_id", "move": "relation", "op_priority": "edits", "cond_wish": "on"}
FT = dict(INT_C, fulltext_fill=True, priority_source="full_text", meaning_source="full_text")
PROFILES = {
    "v10_INT-C": {"rules": INT_C, "permission": "P2", "note": "v10 の統合条件（回帰）"},
    "v11_X1": {"rules": FT, "permission": "P2", "note": "v11 の X1（原発話全文の補い）"},
    "v11_S-act": {"rules": dict(FT, add_place="action"), "permission": "P2", "note": "v11 の S-act"},
    "v11_S-cond": {"rules": dict(FT, add_place="action_cond"), "permission": "P2", "note": "v11 の S-cond（「移すなら」の対象が未確定でも無条件に数える）"},
    "v11_S-net": {"rules": dict(FT, add_place="net"), "permission": "P2", "note": "v11 の S-net"},
    "int12_base": {"rules": dict(FT, add_place="cond_or_hold", cond_valid="this_turn_explicit", cond_record=True, surface_bind=True, expire_removed=True, path="diag", object_items=True, nat_hold=True),
                   "permission": "P2", "note": "暫定の基本方針（未採用）"},
}
BASE_POLICY = [
    "同一人物の同等な達成条件の重複は 1 件（unmet_count=dedup。鍵に測定量・単位の類・適用条件・参照案を含む）",
    "範囲への追加・席数の純増・全体の最低水準・座席のまとまりは別の条件（add_place、level、meaning_eval）",
    "存在・増加・維持・最低条件・十分性・重要度・今回の依頼・条件付き譲歩・受容を区別（v9〜v11 の記録の種類）",
    "名指しの対象 ID・操作内容・参照案・根拠発話・範囲・有効期間・変更履歴を保持（dedup=named_id、記録の history）",
    "撤去・再作成で前の対象への希望を別の物体に当てない（expire_removed、until_moved_chain）",
    "十分性は人物・項目・範囲・測定量の対応を確認（suff_map=matched、surface_bind）",
    "撤回に依存する記録だけ失効し、独立に成立した希望は残す（withdraw_cascade は切のまま。連動は v10・v11 の人工対照で確認済みの別条件）",
    "「移すなら」の対象を特定できない追加の依頼は保留（add_place=cond_or_hold）",
    "条件の有効期間は今回限りを基本とし、明示の継続の語がある時だけ継続（cond_valid=this_turn_explicit）",
]


def profile(name):
    p = copy.deepcopy(PROFILES[name])
    p["name"] = name
    p["rules_full"] = rules12(**p["rules"])
    p["describe"] = describe(p["rules_full"])
    return p


class ScheduledEnv:
    """巡ごとに候補集合の設定を切り替える文脈と候補の提供者。schedule: [(最初の巡の番号, 名前, spec_cs または None, 候補の作り方 fn)]（番号の昇順）。
    fn(base_id, next_id, base_state, cx, named) → (候補, meta)。記録 log に、巡ごとに使った設定の名前と候補集合のハッシュを残す。"""

    def __init__(self, env, settings, schedule):
        self.env, self.settings, self.schedule = env, settings, sorted(schedule, key=lambda t: t[0])
        self.log = {}
        self._cx = {}

    def setting_for(self, k):
        cur = self.schedule[0]
        for t in self.schedule:
            if t[0] <= k:
                cur = t
        return cur

    def context_provider(self):
        def ctx(plist):
            k = len(plist)
            _, name, spec_cs, _ = self.setting_for(k)
            key = (k, name, tuple(g["proposal_id"] for g in plist))
            if key not in self._cx:
                self._cx[key] = self.env.context(spec_cs, self.settings, plist)
            return self._cx[key]
        return ctx

    def cand_provider(self):
        def cand(base_id, next_id, base_state, cx, named_ids=()):
            k = int(base_id[1:])
            _, name, spec_cs, fn = self.setting_for(k)
            st = E11.carry_over(base_state, cx["scene"].spec) if spec_cs is not None else base_state
            cands, meta = fn(base_id, next_id, st, cx, list(named_ids))
            from ..consensus_w import candidates as CA
            self.log[base_id] = {"round_index": k, "setting": name, "n": len(cands), "set_hash": CA.candidate_set_hash(cands), "scene_id": cx["scene"].spec.get("scene_id"),
                                 "n_slots": len(cx["scene"].spec.get("slots") or [])}
            return cands, dict(meta or {}, setting=name)
        return cand
