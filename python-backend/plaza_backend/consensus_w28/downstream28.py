"""保存した応答の再入力（pw-dev-v28）。consensus_w26/downstream26.py から analysis/spatial_step2_pw_v28_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。

差: 解釈に interpret28、人物別記録に RecordStore28、選択に select28（selection_rule）を使う。rules26・rules28・selection_rule は呼ぶ側が必ず渡す（既定値で補わない）。
"""
import json

from ..consensus_w4 import roles as R4
from ..consensus_w13 import env13 as EN13
from ..consensus_w16 import iprime16 as IP16
from ..consensus_w19 import config19 as C19
from . import pipeline28 as PL28


def run_downstream28(E, rules, state, outs, upto=None, select=False, modes=("B",), origin="mock", row_hook=None, rules26=None, rules28=None, selection_rule=None):
    """outs: {発話 ID: 応答の文（JSON）または復号した応答}。upto: 最後の巡（既定は応答のある最後の発話の巡）。select=True の時だけ、最後の巡で候補を列挙して採点の対象を確かめる。"""
    us = [u for u in state["utterances"] if u["utterance_id"] in outs]
    last = max(u["round"] for u in us) if upto is None else upto
    have = {u["round"] for u in us}
    cfg = dict(E["cfg"], apply_mode="B", max_proposals=None, empty_rounds=[f"round{k}" for k in range(last + 1) if k not in have])
    env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
    sched = C19.ScheduledEnv19(env, cfg, [(0, E["cs"], None, EN13.provider13(log={}))])
    rows = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": f"round{u['round']}", "text": u["text"], "base_proposal_id": u.get("about") or "P000"} for u in us]
    given = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p.get("base_proposal_id") or "P000"} for p in state["proposals"][:last] if p.get("valid")]
    inp = R4.build_support_input4(E["spec"], rows, given, (), cfg, None, None)
    return PL28.run_support28(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule, raw_outputs={k: json.loads(v) if isinstance(v, str) else v for k, v in outs.items()}, failures={}, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider() if select else None, select=select, modes=list(modes),
                              select_rounds={last} if select else None, iprime_version=IP16.IPRIME16_VERSION, output_origin=origin, ignore_internal_termination=True, row_hook=row_hook)
