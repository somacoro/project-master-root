"""公開環境の文脈（pw-env-v13、開発版・未採用）。v11 の PublicEnv11 と同じ文脈（評価器・解釈の文脈・提示済みの案）を、場面クラスを Scene13 にして作る。

PublicEnv（consensus_w10.surface10）は場面クラスを fast7.FastEnvScene に固定しているので、文脈を作る間だけ、その参照を Scene13 に替える（旧版のファイルは変えない）。
Scene13 は旧来の種類だけの配置で FastEnvScene と同じ値を返す（前半の H1-B・単体テストで照合済み）。固定する範囲・尺度・地表の層は基準の spec から一度だけ決める（旧版と同じ）。
候補の提供者 provider13 は permissions13.enumerate13 で通常 2 編集を全列挙し、提示済みの案から ID の台帳を作り直す。
"""
import contextlib
import types

from ..consensus_w import candidates as CA
from ..consensus_w7 import fast7 as F7
from ..consensus_w10 import surface10 as SF10
from ..consensus_w11 import env11 as E11
from . import geometry13 as G13
from . import permissions13 as P13

ENV13_VERSION = "pw-env-v13"


@contextlib.contextmanager
def scene13_class():
    shim = types.SimpleNamespace(**{k: getattr(F7, k) for k in dir(F7) if not k.startswith("__")})
    shim.FastEnvScene = G13.Scene13
    saved = SF10.F7
    SF10.F7 = shim
    try:
        yield
    finally:
        SF10.F7 = saved


class PublicEnv13(E11.PublicEnv11):
    version13 = ENV13_VERSION

    def __init__(self, spec, settings=None, surface_layers=None, annotations=None, name=None, with_paved_center=False):
        with scene13_class():
            super().__init__(spec, settings, surface_layers, annotations, name, with_paved_center)

    def context(self, spec_cs=None, settings=None, proposals=(), fast=True, freeze=True, surface_aware_values=True):
        if not fast:
            raise ValueError("v13 の文脈は Scene13（高速版）だけで作る")
        with scene13_class():
            cx = super().context(spec_cs, settings, proposals, fast=True, freeze=freeze, surface_aware_values=surface_aware_values)
        cx["env13"] = {"version": ENV13_VERSION, "scene_class": type(cx["scene"]).__name__}
        return cx


def provider13(budget=None, log=None, typed_only=None):
    """pipeline13 の cand_provider。fn(base_id, next_id, base_state, cx, named) → (候補, 記録)。"""
    def fn(base_id, next_id, base_state, cx, named_ids=()):
        sc = cx["scene"]
        states = [p["state"] for p in cx["props"].values()]
        led = P13.IdLedger.from_history(sc.spec, states)
        cands, stat = P13.enumerate13(sc, base_state, f"{next_id}_", base_id, list(named_ids), ledger=led, budget=budget, typed_only=typed_only)
        stat = dict(stat, set_hash=CA.candidate_set_hash(cands), ledger_used=len(led.used))
        if log is not None:
            log[base_id] = stat
        return cands, stat
    return fn
