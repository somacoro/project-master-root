"""v15 の評価経路（暫定版 v3＋B0）。版: nextver-eval-v3b0-1（2026-12-03 深夜）

固定履歴の評価と、将来の分岐する対話の評価で、同じ処理を使う:
- 共通プロンプト sel-ab-v3（presentation.SYSTEM_PROMPT_AB_V3）、A は状態欄 null、B は presentation.present_b0(状態)。
- 状態は SessionServiceV15.ab_inputs（解釈器 v6 の出力から、その選択時点までの観測で作った状態）。
- SessionServiceEval は、どの条件の選択でも、選択の直前の A・B 共通の入力と状態を eval_snapshot として記録する
  （N で固定履歴を作るときの機会の入力になる。API の追加の呼び出しは無い）。
- A／B の条件の選択は ABSelectorV3 で行う（v2 の ABSelector は使わない）。版は選択の meta と _versions に残す。
既存のファイル（session.py・selector.py・presentation.py）は変えない（v15 の開発診断・提示の比較の凍結を保つ）。
"""
import copy

from ..selectors import SelectorError
from . import NEXTVER_VERSION
from . import presentation as PR
from . import stated as SD
from .selector import CONDITIONS as AB_CONDS
from .session import SessionServiceV15

EVAL_VERSION = "nextver-eval-v3b0-1"
VERSIONS = {"eval": EVAL_VERSION, "nextver": NEXTVER_VERSION, "selector_prompt": PR.PROMPT_VERSION_V3, "state_presentation": "b0",
            "presentation": PR.VERSION, "interp_prompt": "interp-prompt-v6", "stated": SD.VERSION, "b_state": SD.STATE_VERSION}


def state_for(cond, state):
    """条件ごとの状態欄（A は null、B は B0 の提示）。固定履歴の評価もこの関数を使う。"""
    if cond == "llm_A_history":
        return None
    if cond == "llm_B_state":
        return PR.present_b0(state)
    raise ValueError(f"unknown A/B condition {cond}")


class SessionServiceEval(SessionServiceV15):
    def ab_selector(self):
        if self._ab is None:
            self._ab = PR.ABSelectorV3(self.config, transport=self._transport, api_key=self._api_key)
        return self._ab

    def _versions(self):
        return {**super()._versions(), **VERSIONS}

    def _select(self, s, edit, scene, cands, utterance, dres=None):
        cond = s.pref["selection_condition"]
        rid = (getattr(s, "_nv_ctx", None) or {}).get("rid")
        if cond in AB_CONDS:
            s.pref["selection_condition"] = "no_preference"          # 比較用の記録（API なし）だけを親で作る
            try:
                _, comparisons = SessionServiceV15.__mro__[1]._select(self, s, edit, scene, cands, utterance, dres)
            finally:
                s.pref["selection_condition"] = cond
            common, state, ctx = self.ab_inputs(s, edit, scene, cands, utterance, dres, rid)
            sel = self.ab_selector()
            sel.call_meta = {"session_id": s.session_id}
            selection = sel.select(common, state_for(cond, state), cond)
        else:
            selection, comparisons = super()._select(s, edit, scene, cands, utterance, dres)
            common, state, ctx = self.ab_inputs(s, edit, scene, cands, utterance, dres, rid)
        selection.setdefault("meta", {})
        selection["meta"]["eval_snapshot"] = {"common": copy.deepcopy(common), "state": copy.deepcopy(state), "ctx": ctx,
                                              "request_id": rid, "versions": dict(VERSIONS)}
        return selection, comparisons
