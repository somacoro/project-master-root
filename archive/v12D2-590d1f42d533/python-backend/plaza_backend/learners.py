"""PreferenceLearner（差し替え可能）。

共通入力 LearningInput（採用1回につき1件。再生用に保存する）:
  episode_id, proposal_id, relation_id, delta_f{feature_id: Δ}, evidence[]（その時点の根拠と状態）
出力: (new_weights, audit)

- no_update: 更新しない
- no_separation: 全採用差分 m=1、direction_guard なし
- explicit_retained_delta: 有効かつ関連する保持根拠のある特徴だけ m=1（二値マスク）、
  direction_guard で根拠極性と逆向きの成分を除外、w ← Π_{||w||≤cap}(w + η m⊙Δf)
- explicit_net_delta（案A, 比較用）: 同じ関連判定で、根拠ごとに Δf を符号付き累積 S_e、寄与 c_e=η·guard(S_e)、
  台帳 u に (c_e − c_e^old) だけを加え、w = Π(u)。仕様: doc/research/net_delta_spec_and_prereg_2026-11-21.md

- explicit_direct_state（比較用）: 配置差分を使わず、最新の一般的好みの極性 s_k に固定値 α を掛けた w = Π(α s)。
  仕様: doc/research/state_formation_spec_2026-11-25.md §6

学習接続の版（settings の connection_version / temporary_version。キーが無い旧設定は v1 の挙動）:
- user_relations_v2: 利用者が指定した関係の列 learning_relations で関連判定する（無ければ relation_id）。
- exclude_episode_v1: 一時的目的の episode は、関連判定・guard より前に除外する（no_separation を除く）。

状態を持つ学習器のため step(weights, inp, state) → (new_weights, audit, new_state) を共通の入口とする。
"""
import copy
import math

LEARNER_VERSION = "learners-v1"


def project_l2(w, cap):
    norm = math.sqrt(sum(v * v for v in w.values()))
    if norm <= cap or norm == 0:
        return dict(w), 1.0, norm
    s = cap / norm
    return {k: v * s for k, v in w.items()}, s, norm


class BaseLearner:
    learner_id = "base"
    assigns_state = False

    def __init__(self, cfg):
        self.eta = cfg["eta"]
        self.cap = cfg["norm_cap"]
        self.cfg = cfg

    def mask(self, inp, feature_ids):
        """(mask{fid:0/1}, used_evidence_ids, contradictions, notes)"""
        raise NotImplementedError

    def update(self, weights, inp):
        fids = list(weights)
        delta = {k: inp["delta_f"].get(k, 0.0) for k in fids}
        m, used, contradictions, notes = self.mask(inp, fids)
        add = {k: self.eta * m[k] * delta[k] for k in fids}
        raw = {k: weights[k] + add[k] for k in fids}
        new, scale, norm = project_l2(raw, self.cap)
        audit = {
            "learner_id": self.learner_id, "learner_version": LEARNER_VERSION,
            "episode_id": inp["episode_id"], "proposal_id": inp["proposal_id"],
            "relation_id": inp["relation_id"],
            "eta": self.eta, "norm_cap": self.cap,
            "weights_before": dict(weights), "raw_delta_f": delta, "mask": m,
            "additive_update": add, "pre_projection_norm": norm, "projection_scale": scale,
            "weights_after": new, "updated": any(abs(new[k] - weights[k]) > 0 for k in fids),
            "used_evidence_ids": used, "contradictions": contradictions, "notes": notes,
        }
        return new, audit

    excludes_temporary = True

    def is_temporary(self, inp):
        return bool(self.excludes_temporary and inp.get("temporary")
                    and self.cfg.get("temporary_version") == "exclude_episode_v1")

    def temporary_audit(self, weights, inp):
        fids = list(weights)
        return {"learner_id": self.learner_id, "learner_version": LEARNER_VERSION,
                "episode_id": inp["episode_id"], "proposal_id": inp["proposal_id"], "relation_id": inp["relation_id"],
                "eta": self.eta, "norm_cap": self.cap, "weights_before": dict(weights),
                "raw_delta_f": {k: inp["delta_f"].get(k, 0.0) for k in fids}, "mask": {k: 0 for k in fids},
                "additive_update": {k: 0.0 for k in fids}, "pre_projection_norm": None, "projection_scale": 1.0,
                "weights_after": dict(weights), "updated": False, "used_evidence_ids": [], "contradictions": [],
                "excluded_temporary": True, "relation_features": None,
                "evidence_decisions": [{"evidence_id": e["evidence_id"], "feature_id": e["feature_id"], "scope": e["scope"],
                                        "polarity": e["polarity"], "decision": "excluded_temporary",
                                        "reason": "一時的目的の episode（guard とは別の除外）"} for e in inp["evidence"]],
                "notes": ["excluded_temporary: 一時的目的の編集のため、採用差分を好みの学習に使わない"]}

    def step(self, weights, inp, state=None):
        """状態を持たない学習器は state をそのまま返す。"""
        if self.is_temporary(inp):
            return dict(weights), self.temporary_audit(weights, inp), state
        new, audit = self.update(weights, inp)
        return new, audit, state

    def on_evidence(self, weights, evidence, state=None):
        """根拠の記録時に状態を変える方式だけが上書きする。None は変更なし。"""
        return None


class NoUpdate(BaseLearner):
    learner_id = "no_update"

    def mask(self, inp, fids):
        return {k: 0 for k in fids}, [], [], ["no_update: 常に更新しない"]


class NoSeparation(BaseLearner):
    learner_id = "no_separation"
    excludes_temporary = False          # 分離しない比較方式なので一時的目的も区別しない

    def mask(self, inp, fids):
        return {k: 1 for k in fids}, [], [], ["no_separation: 採用差分の全特徴を更新（根拠・方向を問わない）"]


class ExplicitRetainedDelta(BaseLearner):
    """関連判定は要求関係と特徴の対応表だけで行う（scope を問わない）。Δf は関連判定に使わない。"""
    learner_id = "explicit_retained_delta"

    def judge(self, inp, fids):
        """各根拠の判定 [{evidence_id, feature_id, decision, reason}] と、関連根拠のリスト。"""
        re_cfg = self.cfg["retained_evidence"]
        rmap = re_cfg["relation_feature_map"]
        rel = inp["relation_id"]
        relation_feats = rmap.get(rel)
        if self.cfg.get("connection_version") == "user_relations_v2" and inp.get("learning_relations"):
            rels = inp["learning_relations"]
            rel = " ＋ ".join(rels)
            found = [rmap[r] for r in rels if r in rmap]
            relation_feats = sorted({f for fs in found for f in fs}) if found else None
        self._relation_feats = relation_feats
        decisions, related = [], []
        for ev in inp["evidence"]:
            d = {"evidence_id": ev["evidence_id"], "feature_id": ev["feature_id"], "scope": ev["scope"],
                 "polarity": ev["polarity"]}
            if ev["status"] != "active":
                d.update(decision="inactive", reason=f"根拠の状態が {ev['status']}")
            elif ev["feature_id"] not in fids:
                d.update(decision="unsupported_feature", reason=f"特徴 {ev['feature_id']} は現feature_setに無い")
            elif ev["scope"] == "temporary":
                d.update(decision="temporary_scope", reason="一時的な事情として述べられた根拠は学習に使わない")
            elif ev["scope"] in ("current_edit", "uncertain") and ev["episode_id"] != inp["episode_id"]:
                d.update(decision="other_episode",
                         reason=f"{ev['scope']} 根拠は {ev['episode_id']} 内だけで有効（今回 {inp['episode_id']}）")
            elif relation_feats is None:
                d.update(decision="unrelated", reason=f"要求関係 {rel} は対応表に無い")
            elif ev["feature_id"] not in relation_feats:
                shown = "、".join(relation_feats) if relation_feats else "なし"
                d.update(decision="unrelated",
                         reason=f"要求関係 {rel} の対応特徴は [{shown}] で {ev['feature_id']} を含まない")
            else:
                d.update(decision="related", reason=f"要求関係 {rel} ↔ {ev['feature_id']}（対応表）")
                related.append(ev)
            decisions.append(d)
        return decisions, related

    def mask(self, inp, fids):
        decisions, evs = self.judge(inp, fids)
        notes = []
        # 同一特徴は最新の根拠の極性を使う（episodeにつき1回、二値マスク）
        latest = {}
        for ev in sorted(evs, key=lambda e: e["seq"]):
            latest[ev["feature_id"]] = ev
        superseded_in_episode = {e["evidence_id"] for e in evs} - {e["evidence_id"] for e in latest.values()}
        m = {k: 0 for k in fids}
        contradictions, used = [], []
        by_id = {d["evidence_id"]: d for d in decisions}
        for eid in superseded_in_episode:
            by_id[eid].update(decision="related_not_used", reason="同じ特徴のより新しい根拠を優先")
        for fid, ev in latest.items():
            d = inp["delta_f"].get(fid, 0.0)
            if self.cfg["direction_guard"] and ev["polarity"] * d < 0:
                contradictions.append({"feature_id": fid, "evidence_id": ev["evidence_id"],
                                       "polarity": ev["polarity"], "delta": d,
                                       "action": "excluded_by_direction_guard"})
                by_id[ev["evidence_id"]].update(decision="excluded_by_direction_guard",
                                                reason=f"根拠極性 {ev['polarity']:+d} と Δf {d:+.4f} が逆向き")
                continue
            if ev["polarity"] == 0:
                continue
            m[fid] = 1
            used.append(ev["evidence_id"])
            by_id[ev["evidence_id"]].update(decision="used")
        if not latest:
            notes.append(f"要求関係 {inp['relation_id']} に関連する有効根拠なし: 加算更新しない")
        self._decisions = decisions
        return m, used, contradictions, notes

    def update(self, weights, inp):
        new, audit = super().update(weights, inp)
        audit["relation_features"] = self._relation_feats
        audit["learning_relations"] = inp.get("learning_relations")
        audit["evidence_decisions"] = self._decisions
        return new, audit


class ExplicitNetDelta(ExplicitRetainedDelta):
    """案A: 関連する往復による証拠の過大計上を抑える比較用方式（既定ではない）。

    理想距離の推定・好み変更・一時的要求の区別は扱わない。
    """
    learner_id = "explicit_net_delta"

    @staticmethod
    def initial_state(fids):
        return {"ledger": {}, "u": {k: 0.0 for k in fids}}

    def step(self, weights, inp, state=None):
        fids = list(weights)
        if self.is_temporary(inp):
            return dict(weights), self.temporary_audit(weights, inp), state
        st = copy.deepcopy(state) if state else self.initial_state(fids)
        for k in fids:
            st["u"].setdefault(k, 0.0)
        ledger = st["ledger"]
        # 1.4 置換・失効した根拠は凍結（寄与は u に残し、以後更新しない）
        frozen_now = []
        for ev in inp["evidence"]:
            e = ledger.get(ev["evidence_id"])
            if e and not e["frozen"] and ev["status"] != "active":
                e["frozen"], e["frozen_reason"] = True, ev["status"]
                frozen_now.append(ev["evidence_id"])
        decisions, evs = self.judge(inp, fids)
        by_id = {d["evidence_id"]: d for d in decisions}
        latest = {}
        for ev in sorted(evs, key=lambda e: e["seq"]):
            latest[ev["feature_id"]] = ev
        for e in evs:
            if latest[e["feature_id"]]["evidence_id"] != e["evidence_id"]:
                by_id[e["evidence_id"]].update(decision="related_not_used", reason="同じ特徴のより新しい根拠を優先")
        delta = {k: inp["delta_f"].get(k, 0.0) for k in fids}
        mask = {k: 0 for k in fids}
        rows, used, contradictions, notes = [], [], [], []
        for fid, ev in latest.items():
            eid = ev["evidence_id"]
            e = ledger.setdefault(eid, {"feature_id": fid, "polarity": ev["polarity"], "sum": 0.0,
                                        "contribution": 0.0, "frozen": False, "episodes": []})
            if inp["episode_id"] in e["episodes"]:
                by_id[eid].update(decision="already_counted", reason=f"{inp['episode_id']} は累積済み（再送）")
                continue
            e["episodes"].append(inp["episode_id"])
            old_c = e["contribution"]
            e["sum"] += delta[fid]
            s_net = e["sum"]
            guarded = self.cfg["direction_guard"] and ev["polarity"] * s_net < 0
            new_c = 0.0 if guarded else self.eta * s_net
            e["contribution"] = new_c
            st["u"][fid] += new_c - old_c            # 前回の寄与との差だけを加える（累積寄与を二重加算しない）
            mask[fid] = 1
            used.append(eid)
            rows.append({"evidence_id": eid, "feature_id": fid, "polarity": ev["polarity"], "delta": delta[fid],
                         "net_sum": s_net, "contribution_old": old_c, "contribution_new": new_c,
                         "contribution_diff": new_c - old_c, "guarded": guarded})
            by_id[eid].update(decision="accumulated",
                              reason=f"S={s_net:+.4f}（今回Δf {delta[fid]:+.4f}）→ 寄与 {old_c:+.4f}→{new_c:+.4f}"
                                     + ("（正味が根拠と逆向きのため寄与0）" if guarded else ""))
            if guarded:
                contradictions.append({"feature_id": fid, "evidence_id": eid, "polarity": ev["polarity"],
                                       "net_sum": s_net, "action": "net_guarded_to_zero"})
        if not latest:
            notes.append(f"要求関係 {inp['relation_id']} に関連する有効根拠なし: 累積しない")
        new_w, scale, norm = project_l2(st["u"], self.cap)
        audit = {
            "learner_id": self.learner_id, "learner_version": LEARNER_VERSION,
            "episode_id": inp["episode_id"], "proposal_id": inp["proposal_id"], "relation_id": inp["relation_id"],
            "eta": self.eta, "norm_cap": self.cap, "weights_before": dict(weights), "raw_delta_f": delta,
            "mask": mask, "additive_update": {k: sum(r["contribution_diff"] for r in rows if r["feature_id"] == k)
                                              for k in fids},
            "ledger_u": dict(st["u"]), "net_rows": rows, "frozen_now": frozen_now,
            "pre_projection_norm": norm, "projection_scale": scale, "weights_after": new_w,
            "updated": any(abs(new_w[k] - weights[k]) > 1e-15 for k in fids),
            "used_evidence_ids": used, "contradictions": contradictions, "notes": notes,
            "relation_features": self._relation_feats,
            "learning_relations": inp.get("learning_relations"),
            "evidence_decisions": decisions,
        }
        return new_w, audit, st


class ExplicitDirectState(BaseLearner):
    """比較用: 一般的好みの極性だけを状態にする有界方式（配置差分を使わない。真の重要度の推定ではない）。

    w = Π(α s)、s_k は特徴 k の最新の有効な一般的根拠の極性。代入なので繰り返し・再送で大きくならない。
    """
    learner_id = "explicit_direct_state"
    assigns_state = True            # 状態を「有効な根拠の集合」から毎回代入する（差分を加算しない）

    def _derive(self, fids, evidence):
        latest = {}
        for ev in sorted(evidence, key=lambda e: e["seq"]):
            if ev["scope"] == "general" and ev["status"] == "active" and ev["feature_id"] in fids and ev["polarity"] != 0:
                latest[ev["feature_id"]] = ev
        alpha = self.cfg["direct_state"]["alpha"]
        u = {k: (alpha * (1 if latest[k]["polarity"] > 0 else -1) if k in latest else 0.0) for k in fids}
        w, scale, norm = project_l2(u, self.cap)
        return w, latest, scale, norm

    def _audit(self, weights, new, latest, scale, norm, evidence, trigger, inp=None):
        used = {e["evidence_id"] for e in latest.values()}
        dec = []
        for e in evidence:
            if e["evidence_id"] in used:
                d, why = "used", "最新の有効な一般的根拠の極性を状態へ代入"
            elif e["scope"] != "general":
                d, why = "not_general", f"scope={e['scope']} は本方式では使わない"
            else:
                d, why = "inactive", f"状態 {e['status']} または現feature_setに無い"
            dec.append({"evidence_id": e["evidence_id"], "feature_id": e["feature_id"], "scope": e["scope"],
                        "polarity": e["polarity"], "decision": d, "reason": why})
        zero = {k: 0.0 for k in weights}
        return {"learner_id": self.learner_id, "learner_version": LEARNER_VERSION, "trigger": trigger,
                "episode_id": (inp or {}).get("episode_id"), "proposal_id": (inp or {}).get("proposal_id"),
                "relation_id": (inp or {}).get("relation_id"), "alpha": self.cfg["direct_state"]["alpha"],
                "norm_cap": self.cap, "weights_before": dict(weights),
                "raw_delta_f": {k: (inp or {}).get("delta_f", {}).get(k, 0.0) for k in weights},
                "mask": {k: 0 for k in weights}, "additive_update": zero, "pre_projection_norm": norm,
                "projection_scale": scale, "weights_after": new,
                "updated": any(abs(new[k] - weights[k]) > 1e-15 for k in weights), "used_evidence_ids": sorted(used),
                "contradictions": [], "evidence_decisions": dec,
                "notes": ["explicit_direct_state: 配置差分を使わない（極性×固定α。重要度の推定ではない）"]}

    def on_evidence(self, weights, evidence, state=None):
        new, latest, scale, norm = self._derive(list(weights), evidence)
        return new, self._audit(weights, new, latest, scale, norm, evidence, "evidence"), state

    def step(self, weights, inp, state=None):
        new, latest, scale, norm = self._derive(list(weights), inp["evidence"])
        return new, self._audit(weights, new, latest, scale, norm, inp["evidence"], "accept", inp), state


LEARNERS = {c.learner_id: c for c in (NoUpdate, NoSeparation, ExplicitRetainedDelta, ExplicitNetDelta,
                                      ExplicitDirectState)}


def make_learner(learner_id, cfg):
    if learner_id not in LEARNERS:
        raise ValueError(f"unknown learner {learner_id}")
    return LEARNERS[learner_id](cfg)


# ---------------------------------------------------------------- 適用範囲（scope_v3）
# 式は変えず、根拠を適用範囲で分けて同じ式を別々に適用する。仕様: doc/research/scope_v3/spec_2026-11-25.md
RETENTION_V3 = "scope_v3"
# scope_v4 = scope_v3 ＋ 今回配置への明示的評価を、関連する編集の採用後に同じ課題内だけ使う
# （仕様: doc/research/scope_v4/spec_2026-11-26.md）。出典を混ぜないよう、一般的好み・課題方針とは別の状態に持つ。
RETENTION_V4 = "scope_v4"


def is_scoped(cfg):
    return cfg.get("retention_version") in (RETENTION_V3, RETENTION_V4)


def scoped_evidence(evidence, which, cfg):
    """which: general / task。scope_v3・v4 以外では従来どおり全根拠を general 側へ渡す（task は空）。"""
    if not is_scoped(cfg):
        return evidence if which == "general" else []
    want = "general" if which == "general" else "task_policy"
    return [{**e, "scope": "general", "retained_as": which} for e in evidence if e["scope"] == want]


def has_task_state(learner, cfg):
    return is_scoped(cfg) and learner.learner_id not in ("no_update", "no_separation")


def has_evaluation_state(learner, cfg):
    return cfg.get("retention_version") == RETENTION_V4 and has_task_state(learner, cfg)


def established_evaluations(inp, fids, cfg):
    """採用で成立した「今回配置への評価」。全明示方式で共通の条件（同じ episode・関連する要求・方向の整合・例外でない）。

    戻り値 (成立した evidence_id の集合, 判定の一覧)。既存の関連判定と direction_guard をそのまま使う。
    """
    if cfg.get("retention_version") != RETENTION_V4:
        return set(), []
    gate = ExplicitRetainedDelta(cfg)
    if gate.is_temporary(inp):
        return set(), [{"evidence_id": e["evidence_id"], "feature_id": e["feature_id"], "scope": e["scope"], "polarity": e["polarity"],
                        "decision": "excluded_temporary", "reason": "操作の例外の episode"}
                       for e in inp["evidence"] if e["scope"] == "current_edit" and e["status"] == "active"]
    g = {**inp, "evidence": [e for e in inp["evidence"] if e["scope"] == "current_edit" and e["status"] == "active"]}
    _, used, _, _ = gate.mask(g, fids)
    by_id = {e["evidence_id"]: e for e in g["evidence"]}
    ok = set()
    for d in gate._decisions:
        if d["evidence_id"] in used:
            # 方向の整合: 評価の向きへ実際に動いたこと。0 は不成立（動きのない採用から直接方式だけが成立しないように）
            if by_id[d["evidence_id"]]["polarity"] * inp["delta_f"].get(d["feature_id"], 0.0) > 1e-12:
                ok.add(d["evidence_id"])
            else:
                d.update(decision="no_aligned_change", reason="採用した編集で、その特徴が評価の向きに変化していない")
    return ok, gate._decisions


def evaluation_evidence(learner, inp, established):
    """評価の状態へ渡す根拠。差分方式は今回成立した分だけ（採用1回につき1回）、直接方式は同じ課題で成立済みの分も含む。"""
    out = []
    for e in inp["evidence"]:
        now = e["evidence_id"] in established
        kept = (learner.assigns_state and e["scope"] == "current_edit" and e["status"] == "adopted"
                and e.get("adopted_task_id") == inp.get("task_id"))
        if now or kept:
            out.append({**e, "scope": "general", "status": "active", "retained_as": "evaluation"})
    return out


def step_scoped(learner, rec, inp, cfg):
    """rec: {"weights","state","task_weights","task_state",("evaluation_weights","evaluation_state")}。

    戻り値 (新しい rec, general の監査, task の監査 or None)。評価の監査は rec["evaluation_audit"]（scope_v4 だけ）。
    """
    v3 = is_scoped(cfg)
    g_inp = {**inp, "evidence": scoped_evidence(inp["evidence"], "general", cfg)}
    w, audit, st = learner.step(rec["weights"], g_inp, rec.get("state"))
    out = {"weights": w, "state": st, "task_weights": rec.get("task_weights"), "task_state": rec.get("task_state")}
    t_audit = None
    if v3:
        audit["retained_as"] = "general"
        # 範囲のために使わなかった根拠も、理由つきで監査に残す
        for e in inp["evidence"]:
            if e["scope"] != "general":
                audit.setdefault("evidence_decisions", []).append({
                    "evidence_id": e["evidence_id"], "feature_id": e["feature_id"], "scope": e["scope"], "polarity": e["polarity"],
                    "decision": "task_scope" if e["scope"] == "task_policy" else "scope_limited",
                    "reason": "課題方針の状態で扱う" if e["scope"] == "task_policy" else f"適用範囲 {e['scope']}: 一般的好みへ反映しない"
                    + ("（成立すれば評価の状態で扱う）" if e["scope"] == "current_edit" and has_evaluation_state(learner, cfg) else "")})
        audit["scope_filtered"] = [{"evidence_id": e["evidence_id"], "scope": e["scope"]} for e in inp["evidence"]
                                   if e["scope"] not in ("general", "task_policy")]
        if has_task_state(learner, cfg):
            t_inp = {**inp, "evidence": scoped_evidence(inp["evidence"], "task", cfg)}
            tw, t_audit, ts = learner.step(rec.get("task_weights") or {k: 0.0 for k in rec["weights"]}, t_inp, rec.get("task_state"))
            t_audit["retained_as"] = "task"
            out.update(task_weights=tw, task_state=ts)
        if has_evaluation_state(learner, cfg):
            fids = list(rec["weights"])
            est, decisions = established_evaluations(inp, fids, cfg)
            e_inp = {**inp, "evidence": evaluation_evidence(learner, inp, est)}
            ew, e_audit, es = learner.step(rec.get("evaluation_weights") or {k: 0.0 for k in fids}, e_inp, rec.get("evaluation_state"))
            e_audit.update(retained_as="evaluation", established_evaluation_ids=sorted(est), establish_decisions=decisions,
                           task_id=inp.get("task_id"))
            out.update(evaluation_weights=ew, evaluation_state=es, evaluation_audit=e_audit)
    return out, audit, t_audit


def effective_weights(general, task, active_task_features, cap, use_general=True, use_task=True,
                      evaluation=None, evaluation_features=(), use_evaluation=True):
    """候補選択に使う重み。特徴ごとに、有効な課題方針（非0）→ 同じ課題で成立した評価（非0）→ 一般的好み、の順に1つを使う。"""
    w = {}
    for k in general:
        t = (task or {}).get(k, 0.0) if (use_task and k in active_task_features) else 0.0
        if t == 0.0 and use_evaluation and k in evaluation_features:
            t = (evaluation or {}).get(k, 0.0)
        w[k] = t if t != 0.0 else (general[k] if use_general else 0.0)
    return project_l2(w, cap)[0]


def replay(inputs, feature_ids, cfg, learner_ids=None):
    """同じ採用記録を各学習器に再生する。戻り値 {learner_id: {"weights": .., "trace": [..]}}。

    task_weights は採用時点の課題方針の状態（リセット・撤回は採用の記録に含まれないため再生しない）。
    """
    out = {}
    for lid in learner_ids or [x for x in LEARNERS if x != "explicit_direct_state" or "direct_state" in cfg]:
        learner = make_learner(lid, cfg)
        rec = {"weights": {k: 0.0 for k in feature_ids}, "state": None, "task_weights": {k: 0.0 for k in feature_ids},
               "task_state": None, "evaluation_weights": {k: 0.0 for k in feature_ids}, "evaluation_state": None}
        trace = []
        for inp in inputs:
            rec, audit, _ = step_scoped(learner, rec, inp, cfg)
            trace.append(audit)
        out[lid] = {"weights": rec["weights"], "trace": trace, "state": rec["state"], "task_weights": rec["task_weights"],
                    "evaluation_weights": rec.get("evaluation_weights")}
    return out
