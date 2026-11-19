"""PreferenceLearner（差し替え可能）。

共通入力 LearningInput（採用1回につき1件。再生用に保存する）:
  episode_id, proposal_id, relation_id, delta_f{feature_id: Δ}, evidence[]（その時点の根拠と状態）
出力: (new_weights, audit)

- no_update: 更新しない
- no_separation: 全採用差分 m=1、direction_guard なし
- explicit_retained_delta: 有効かつ関連する保持根拠のある特徴だけ m=1（二値マスク）、
  direction_guard で根拠極性と逆向きの成分を除外、w ← Π_{||w||≤cap}(w + η m⊙Δf)
"""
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


class NoUpdate(BaseLearner):
    learner_id = "no_update"

    def mask(self, inp, fids):
        return {k: 0 for k in fids}, [], [], ["no_update: 常に更新しない"]


class NoSeparation(BaseLearner):
    learner_id = "no_separation"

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
        decisions, related = [], []
        for ev in inp["evidence"]:
            d = {"evidence_id": ev["evidence_id"], "feature_id": ev["feature_id"], "scope": ev["scope"],
                 "polarity": ev["polarity"]}
            if ev["status"] != "active":
                d.update(decision="inactive", reason=f"根拠の状態が {ev['status']}")
            elif ev["feature_id"] not in fids:
                d.update(decision="unsupported_feature", reason=f"特徴 {ev['feature_id']} は現feature_setに無い")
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
        audit["relation_features"] = self.cfg["retained_evidence"]["relation_feature_map"].get(inp["relation_id"])
        audit["evidence_decisions"] = self._decisions
        return new, audit


LEARNERS = {c.learner_id: c for c in (NoUpdate, NoSeparation, ExplicitRetainedDelta)}


def make_learner(learner_id, cfg):
    if learner_id not in LEARNERS:
        raise ValueError(f"unknown learner {learner_id}")
    return LEARNERS[learner_id](cfg)


def replay(inputs, feature_ids, cfg, learner_ids=None):
    """同じ採用記録を各学習器に再生する。戻り値 {learner_id: {"weights": .., "trace": [..]}}。"""
    out = {}
    for lid in learner_ids or list(LEARNERS):
        learner = make_learner(lid, cfg)
        w = {k: 0.0 for k in feature_ids}
        trace = []
        for inp in inputs:
            w, audit = learner.update(w, inp)
            trace.append(audit)
        out[lid] = {"weights": w, "trace": trace}
    return out
