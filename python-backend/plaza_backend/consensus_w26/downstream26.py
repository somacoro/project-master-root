"""I′ の応答を、支援処理（pipeline26）の解釈・人物別記録・達成条件・採点の対象へ入れる確認（pw-downstream-v26、開発版・未採用）。downstream25 から analysis/spatial_step2_pw_v26_gen.py で機械的に作った。差は pipeline26 と rules26。

旧い対話の公開発話のうち、応答のある発話だけを、元の巡に置く。間の巡の発話は入れない（空の巡）。提示済みの案は旧い対話の有効案。どの案も B が選んだものではないので、選択の結果・方式の良し悪しは述べない。
"""
import json

from ..consensus_w4 import roles as R4
from ..consensus_w13 import env13 as EN13
from ..consensus_w16 import iprime16 as IP16
from ..consensus_w19 import config19 as C19
from . import pipeline26 as PL26


def run_downstream26(E, rules, state, outs, upto=None, select=False, modes=("B",), origin="mock", row_hook=None, rules26=None):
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
    return PL26.run_support26(inp, rules=rules, rules26=rules26, raw_outputs={k: json.loads(v) if isinstance(v, str) else v for k, v in outs.items()}, failures={}, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider() if select else None, select=select, modes=list(modes),
                              select_rounds={last} if select else None, iprime_version=IP16.IPRIME16_VERSION, output_origin=origin, ignore_internal_termination=True, row_hook=row_hook)
