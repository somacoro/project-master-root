"""候補集合の切替（pw-dev-v19、開発版・未採用）。config12.ScheduledEnv の候補の提供者に、列挙に使った基準状態の記録を足す（列挙の内容は変えない）。

config12.ScheduledEnv.cand_provider は、候補集合の spec（spec_cs）がある設定で、基準案に形の候補を持たせた写し（rebase_state）から候補を列挙する。
v18 までは、その写しが提供者の中だけにあり、適用の側（pipeline）は提示済みの基準案そのものに適用していた。ここでは同じ写しを meta の
enum_base_state19 として返し、pipeline19 が apply19 に渡す（記録には鍵だけを残す）。
"""
from ..consensus_w import candidates as CA
from ..consensus_w11 import env11 as E11
from ..consensus_w12.config12 import ScheduledEnv
from ..consensus_w14.keys14 import state_key
from .apply19 import layout_key19, variants_sig19


class ScheduledEnv19(ScheduledEnv):
    def cand_provider(self):
        def cand(base_id, next_id, base_state, cx, named_ids=()):
            k = int(base_id[1:])
            _, name, spec_cs, fn = self.setting_for(k)
            st = E11.carry_over(base_state, cx["scene"].spec) if spec_cs is not None else base_state
            cands, meta = fn(base_id, next_id, st, cx, list(named_ids))
            self.log[base_id] = {"round_index": k, "setting": name, "n": len(cands), "set_hash": CA.candidate_set_hash(cands), "scene_id": cx["scene"].spec.get("scene_id"), "n_slots": len(cx["scene"].spec.get("slots") or []),
                                 "enum_base": {"state_key": state_key(st), "layout_key": layout_key19(st), "variants": variants_sig19(st.to_json()["regions"]), "carried_over": spec_cs is not None}}
            return cands, dict(meta or {}, setting=name, enum_base19=dict(self.log[base_id]["enum_base"]), enum_base_state19=st.to_json())
        return cand
