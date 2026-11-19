"""SessionService: 確定配置と未採用提案を分離し、採用だけが版を進め、学習する。

episode: 確定配置X0に対する一連の発話・提案。最初の発話で開き、採用または却下で閉じる。
         episode内の再提案は訂正（correction_of）として扱い、採用は1回だけ学習する。
"""
import copy
import json
import threading
import time
import uuid
from pathlib import Path

from .config import BACKEND_ROOT, load_catalog
from .events import EventLogger
from .features import FeatureRegistry, feature_delta
from .interpreter import MockInterpreter
from .learners import make_learner
from .planner import Planner, PlanError, summarize
from .scene import SceneError, normalize_scene


def make_interpreter(config):
    llm = config.get("llm") or {}
    if llm.get("provider") and llm.get("model"):
        from .llm_interpreter import LLMInterpreter
        return LLMInterpreter(config)
    return MockInterpreter(config)


class Session:
    def __init__(self, session_id, scene, pref, directory, run_id):
        self.session_id = session_id
        self.committed = scene
        self.pref = pref
        self.proposals = {}          # proposal_id -> record（メモリのみ）
        self.request_cache = {}      # request_id -> response（冪等性）
        self.dir = directory
        self.log = EventLogger(directory / "events.jsonl", run_id, session_id)

    @property
    def revision(self):
        return self.committed["scene_revision"]

    def save(self):
        tmp = self.dir / "committed_scene.json.tmp"
        tmp.write_text(json.dumps({"scene": self.committed, "preference_state": self.pref},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.dir / "committed_scene.json")

    def pending(self):
        return next((p for p in self.proposals.values() if p["status"] == "pending"), None)


class SessionService:
    def __init__(self, config, data_dir=None, interpreter=None):
        self.config = config
        self.catalog = load_catalog(config)
        self.registry = FeatureRegistry(config)
        self.planner = Planner(config, self.registry)
        self.interpreter = interpreter or make_interpreter(config)
        self.lcfg = config["learner"]
        self.data_dir = Path(data_dir) if data_dir else BACKEND_ROOT / config["data_dir"]
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = uuid.uuid4().hex
        self.sessions = {}
        self.lock = threading.RLock()   # 同一プロセス内の変更処理を直列化

    # ---------------------------------------------------------------- helpers
    def _versions(self):
        return {
            "config_version": self.config["config_version"],
            "catalog_version": self.catalog["catalog_version"],
            "interpreter_id": self.interpreter.id,
            "llm_connected": bool(getattr(self.interpreter, "is_llm", False)),
            "feature_set_version": self.registry.feature_set_version,
            "feature_ids": self.registry.feature_ids,
        }

    def _initial_pref(self, learner_id):
        if learner_id not in self.lcfg["available"]:
            raise SceneError("schema_invalid", f"unknown learner_id {learner_id}")
        ids = self.lcfg["available"] if self.lcfg.get("shadow_all") else [learner_id]
        return {
            "active_learner_id": learner_id,
            "feature_set_version": self.registry.feature_set_version,
            "learners": {lid: {"weights": {f: 0.0 for f in self.registry.feature_ids}, "update_count": 0,
                               "last_audit": None} for lid in ids},
            "learner_settings": {k: self.lcfg[k] for k in ("eta", "norm_cap", "direction_guard", "retained_evidence")},
            "evidence": [], "evidence_seq": 0,
            "episode_seq": 0, "current_episode": None,
            "learning_inputs": [],
        }

    def weights(self, s, learner_id=None):
        return dict(s.pref["learners"][learner_id or s.pref["active_learner_id"]]["weights"])

    def get(self, session_id):
        with self.lock:
            if session_id in self.sessions:
                return self.sessions[session_id]
            d = self.data_dir / session_id
            f = d / "committed_scene.json"
            if not f.exists():
                raise SceneError("session_not_found", f"session not found: {session_id}")
            saved = json.loads(f.read_text(encoding="utf-8"))
            s = Session(session_id, saved["scene"], saved["preference_state"], d, self.run_id)
            s.log.emit("session_restored", None, s.revision)
            self.sessions[session_id] = s
            return s

    # -------------------------------------------------------------------- API
    def create_session(self, raw_scene, session_id=None, request_id=None, learner_id=None):
        with self.lock:
            learner_id = learner_id or self.lcfg["id"]
            pref = self._initial_pref(learner_id)
            scene = normalize_scene(raw_scene, self.catalog)
            sid = session_id or ("s-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
            d = self.data_dir / sid
            if d.exists():
                raise SceneError("session_exists", f"session already exists: {sid}")
            d.mkdir(parents=True)
            scene["session_id"] = sid
            scene["scene_revision"] = 0
            from .geometry import validate_scene
            violations = validate_scene(scene)
            s = Session(sid, scene, pref, d, self.run_id)
            (d / "initial_scene.json").write_text(json.dumps(scene, ensure_ascii=False, indent=2), encoding="utf-8")
            (d / "config_snapshot.json").write_text(json.dumps({"config": self.config, "catalog": self.catalog},
                                                               ensure_ascii=False, indent=2), encoding="utf-8")
            s.save()
            s.log.emit("session_started", request_id, 0, versions=self._versions(),
                       active_learner_id=learner_id, initial_violations=violations)
            self.sessions[sid] = s
            return {"status": "ok", "session_id": sid, "scene": scene, "initial_violations": violations,
                    "versions": self._versions(), "research": self.research_view(s)}

    def state(self, session_id):
        with self.lock:
            s = self.get(session_id)
            p = s.pending()
            return {"status": "ok", "session_id": s.session_id, "scene": s.committed,
                    "preference_state": s.pref, "pending_proposal_ids": [p["proposal_id"]] if p else [],
                    "features": self.registry.evaluate(s.committed), "research": self.research_view(s)}

    # ---------------------------------------------------------------- episode
    def _episode(self, s, rid):
        ep = s.pref["current_episode"]
        if ep is None:
            s.pref["episode_seq"] += 1
            ep = {"episode_id": f"e{s.pref['episode_seq']:03d}", "base_scene_revision": s.revision,
                  "utterance_ids": [], "proposal_ids": []}
            s.pref["current_episode"] = ep
            s.log.emit("episode_opened", rid, s.revision, episode_id=ep["episode_id"])
        ep["utterance_ids"].append(rid)
        return ep

    def _close_episode(self, s, rid, outcome):
        ep = s.pref["current_episode"]
        if ep is None:
            return None
        expired = []
        for ev in s.pref["evidence"]:
            if ev["episode_id"] == ep["episode_id"] and ev["scope"] in ("current_edit", "uncertain") \
                    and ev["status"] == "active":
                ev["status"] = "expired"
                expired.append(ev["evidence_id"])
        s.pref["current_episode"] = None
        s.log.emit("episode_closed", rid, s.revision, episode_id=ep["episode_id"], outcome=outcome,
                   proposal_ids=ep["proposal_ids"], expired_evidence_ids=expired)
        return ep["episode_id"]

    def _record_evidence(self, s, rid, ep, drafts):
        out = []
        pending = s.pending()
        for d in drafts:
            s.pref["evidence_seq"] += 1
            ev = {**d, "evidence_id": f"ev{s.pref['evidence_seq']:03d}", "seq": s.pref["evidence_seq"],
                  "utterance_id": rid, "episode_id": ep["episode_id"], "created_revision": s.revision,
                  "related_proposal_id": pending["proposal_id"] if pending else None,
                  "status": "active", "supported_feature": d["feature_id"] in self.registry.feature_ids,
                  "label_source": self.interpreter.id}
            if ev["scope"] == "general":
                # 一般的好みは同一特徴の新しい明示的言及で置換（暫定: general_replacement）
                for old in s.pref["evidence"]:
                    if old["scope"] == "general" and old["feature_id"] == ev["feature_id"] and old["status"] == "active":
                        old["status"] = "superseded"
                        old["superseded_by"] = ev["evidence_id"]
            s.pref["evidence"].append(ev)
            out.append(ev)
            s.log.emit("evidence_recorded", rid, s.revision, evidence=ev)
        return out

    # ---------------------------------------------------------------- propose
    def propose(self, session_id, req):
        with self.lock:
            s = self.get(session_id)
            rid = req.get("request_id") or uuid.uuid4().hex
            if rid in s.request_cache:
                return s.request_cache[rid]
            resp = self._propose(s, rid, req)
            s.request_cache[rid] = resp
            s.save()
            return resp

    def _propose(self, s, rid, req):
        t0 = time.perf_counter()
        base = req.get("base_scene_revision")
        s.log.emit("utterance_received", rid, s.revision, utterance=req.get("utterance"),
                   selected_ids=req.get("selected_ids", []), structured_intent=req.get("intent"),
                   base_scene_revision=base)
        if base != s.revision:
            return self._fail(s, rid, "stale_revision", f"base_scene_revision {base} != committed {s.revision}")
        try:
            interp = self.interpreter.interpret(s.committed, req.get("utterance"),
                                                req.get("selected_ids", []), req.get("intent"))
        except Exception as e:   # LLM失敗等。確定状態・重みは不変
            return self._fail(s, rid, "provider_error", repr(e))
        s.log.emit("interpretation_completed", rid, s.revision, interpretation=interp)
        notes = [f"表記揺れを補正: {n['from']}→{n['to']}" for n in interp.get("normalized", [])]
        if interp["status"] == "failed":
            # 根拠付きの失敗（例: 好み＋未対応操作）でも根拠は記録しない。操作の失敗を優先して返す
            return self._fail(s, rid, interp.get("error_code") or "interpretation_failed", interp["message"],
                              interpretation_notes=notes)
        ep = self._episode(s, rid)
        evidence = self._record_evidence(s, rid, ep, interp["evidence"])
        if interp["status"] == "clarification_required":
            s.log.emit("clarification", rid, s.revision, message=interp["message"], code=interp.get("error_code"))
            return {"status": "clarification_required", "request_id": rid, "message": interp["message"],
                    "error": {"code": interp.get("error_code") or "clarification", "message": interp["message"]},
                    "interpretation_notes": notes, "evidence_recorded": evidence, "scene_revision": s.revision,
                    "research": self.research_view(s)}
        if interp["edit"] is None:
            # 好み・評価だけ: 配置・重み・版は不変
            return {"status": "knowledge_recorded", "request_id": rid, "evidence_recorded": evidence,
                    "interpretation_notes": notes,
                    "message": self._knowledge_message(evidence), "scene_revision": s.revision,
                    "research": self.research_view(s)}
        edit = interp["edit"]
        weights = self.weights(s)
        try:
            ranked, f_before, stats = self.planner.plan(s.committed, edit, weights)
        except PlanError as e:
            return self._fail(s, rid, e.code, str(e), evidence_recorded=evidence, interpretation_notes=notes, **e.extra)
        best = ranked[0]
        prev = s.pending()
        if prev:
            prev["status"] = "superseded"
        pid = "p-" + uuid.uuid4().hex[:10]
        cand = best["scene"]
        cand["scene_revision"] = s.revision    # 未確定。版は採用時のみ進む
        changed = edit["resolved_target_ids"]
        proposal = {
            "proposal_id": pid, "base_scene_revision": s.revision, "episode_id": ep["episode_id"],
            "parent_proposal_id": prev["proposal_id"] if prev else None,
            "correction_of": prev["proposal_id"] if prev else None,
            "status": "pending", "intent": edit, "changed_object_ids": changed, "scene": cand,
            "features_before": f_before, "features_after": best["features"],
            "weights_used": weights, "learner_id_used": s.pref["active_learner_id"],
            "selected": summarize(best), "top_candidates": [summarize(c) for c in ranked[:5]],
            "planner_stats": stats,
            "description": self._describe(edit, best, stats, weights),
        }
        ep["proposal_ids"].append(pid)
        s.proposals[pid] = proposal
        ms = (time.perf_counter() - t0) * 1000
        s.log.emit("candidates_generated", rid, s.revision, proposal_id=pid, planner_stats=stats,
                   top_candidates=proposal["top_candidates"], weights_used=weights)
        s.log.emit("proposal_presented", rid, s.revision, proposal_id=pid, episode_id=ep["episode_id"],
                   changed_object_ids=changed, intent=edit, selected=proposal["selected"], processing_ms=ms)
        return {"status": "proposed", "request_id": rid, "proposal": proposal, "evidence_recorded": evidence,
                "interpretation_notes": notes,
                "processing_ms": ms, "research": self.research_view(s, proposal)}

    def _knowledge_message(self, evidence):
        parts = []
        for ev in evidence:
            name = self.registry.name(ev["feature_id"]) if ev["supported_feature"] else ev["feature_id"] + "(未実装特徴)"
            sign = "+" if ev["polarity"] > 0 else "-"
            scope = {"general": "一般的な好み", "current_edit": "今回の配置への評価"}.get(ev["scope"], ev["scope"])
            parts.append(f"{name}{sign}（{scope}）")
        return "好みを記録しました: " + "、".join(parts) + "。配置と重みは変更していません。"

    def _describe(self, edit, best, stats, weights):
        tid = "、".join(edit["resolved_target_ids"])
        mv = f"{best['moved_m']:.1f}m"
        weighted = any(abs(v) > 1e-12 for v in weights.values())
        if edit["action"] == "move_delta":
            d = edit["delta_m"]
            return f"{tid} を x{d['x']:+.1f}m, z{d['z']:+.1f}m 移動する案です。ほかの物体はそのままです。"
        how = ("現在の推定選好と変更量で" if weighted else "選好が未学習のため変更量が最小になるよう")
        if edit["action"] == "approach":
            return (f"{tid} を {stats['reference_id']} に近づける案です（{mv}移動、候補{stats['feasible']}件から"
                    f"{how}選択）。ほかの物体はそのままです。")
        return (f"{tid} の置き場所を変える案です（{mv}移動、候補{stats['feasible']}件から{how}選択）。"
                "ほかの物体はそのままです。")

    def _fail(self, s, rid, code, message, interpretation_notes=None, **extra):
        s.log.emit("failure", rid, s.revision, code=code, message=message, interpretation_notes=interpretation_notes,
                   **extra)
        return {"status": "failed", "request_id": rid, "error": {"code": code, "message": message, **extra},
                "interpretation_notes": interpretation_notes or [],
                "scene_revision": s.revision, "research": self.research_view(s)}

    # --------------------------------------------------------------- feedback
    def feedback(self, session_id, req):
        with self.lock:
            s = self.get(session_id)
            rid = req.get("request_id") or uuid.uuid4().hex
            if rid in s.request_cache:
                return s.request_cache[rid]
            pid, decision = req.get("proposal_id"), req.get("decision")
            p = s.proposals.get(pid)
            s.log.emit("feedback_received", rid, s.revision, proposal_id=pid, decision=decision)
            if p is None:
                return self._fail(s, rid, "proposal_not_found", f"unknown proposal {pid}")
            if decision not in ("accept", "reject"):
                return self._fail(s, rid, "schema_invalid", "decision must be accept or reject")
            # 同じ提案への同じ決定の再送は、最初の結果を返す（二重更新なし）
            if p.get("feedback_result") and p["feedback_result"]["decision"] == decision:
                return {**p["feedback_result"], "duplicate": True, "request_id": rid}
            if p["status"] != "pending":
                return self._fail(s, rid, "proposal_not_pending", f"proposal status is {p['status']}")
            if decision == "reject":
                p["status"] = "rejected"
                self._close_episode(s, rid, "rejected")
                s.save()
                result = {"status": "ok", "decision": "reject", "proposal_id": pid,
                          "scene": s.committed, "scene_revision": s.revision, "learning_audit": None}
            else:
                if p["base_scene_revision"] != s.revision:
                    p["status"] = "stale"
                    resp = self._fail(s, rid, "stale_revision", "proposal is based on an old revision")
                    s.request_cache[rid] = resp
                    return resp
                result = self._accept(s, rid, p)
            result["research"] = self.research_view(s)
            p["feedback_result"] = result
            s.request_cache[rid] = {**result, "request_id": rid}
            return {**result, "request_id": rid, "duplicate": False}

    def _accept(self, s, rid, p):
        x0 = s.committed
        new_scene = copy.deepcopy(p["scene"])
        new_scene["scene_revision"] = s.revision + 1
        f0 = self.registry.evaluate(x0)
        f1 = self.registry.evaluate(new_scene)
        ep = s.pref["current_episode"]
        inp = {
            "episode_id": p["episode_id"], "proposal_id": p["proposal_id"],
            "relation_id": p["intent"]["relation_id"], "action": p["intent"]["action"],
            "target_ids": p["changed_object_ids"], "correction_count": len(ep["proposal_ids"]) - 1 if ep else 0,
            "base_scene_revision": x0["scene_revision"], "feature_set_version": self.registry.feature_set_version,
            "features_before": f0["values_by_id"], "features_after": f1["values_by_id"],
            "delta_f": feature_delta(f0, f1),
            # その時点の根拠（状態つき）を複写して保存し、後で各学習器へ再生できるようにする
            "evidence": copy.deepcopy([e for e in s.pref["evidence"]]),
        }
        audits = {}
        for lid, st in s.pref["learners"].items():
            learner = make_learner(lid, s.pref["learner_settings"])
            new_w, audit = learner.update(st["weights"], inp)
            st["weights"], st["last_audit"] = new_w, audit
            st["update_count"] += int(audit["updated"])
            audits[lid] = audit
        s.pref["learning_inputs"].append(inp)
        s.committed = new_scene
        p["status"] = "accepted"
        self._close_episode(s, rid, "accepted")
        s.save()
        active = s.pref["active_learner_id"]
        s.log.emit("scene_committed", rid, s.revision, proposal_id=p["proposal_id"],
                   changed_object_ids=p["changed_object_ids"], episode_id=p["episode_id"])
        s.log.emit("learning_updated", rid, s.revision, proposal_id=p["proposal_id"], active_learner_id=active,
                   learning_input=inp, audits=audits)
        return {"status": "ok", "decision": "accept", "proposal_id": p["proposal_id"], "scene": s.committed,
                "scene_revision": s.revision, "learning_audit": audits[active], "shadow_audits": audits}

    # ----------------------------------------------------------- research view
    def research_view(self, s, proposal=None):
        """Unity の研究者パネル用（JsonUtility で読めるよう配列のみで構成）。

        weights は「使用中（候補選択に使う）」1方式と「比較専用」に分けて返す。
        比較専用の重みは候補選択に一切使わない（同じ採用記録での比較表示のため）。
        """
        f_now = self.registry.evaluate(s.committed)["values_by_id"]
        f_prop = proposal["features_after"]["values_by_id"] if proposal else {}
        active = s.pref["active_learner_id"]
        feats = [{"feature_id": k, "name": self.registry.name(k), "committed": f_now[k] or 0.0,
                  "has_proposal": k in f_prop, "proposal": f_prop.get(k) or 0.0} for k in self.registry.feature_ids]

        def row(lid, st):
            return {"learner_id": lid, "active": lid == active, "update_count": st["update_count"],
                    "weights": [{"feature_id": k, "name": self.registry.name(k), "value": v}
                                for k, v in st["weights"].items()]}
        learners = [row(lid, st) for lid, st in s.pref["learners"].items()]
        evid = [{"evidence_id": e["evidence_id"], "feature_id": e["feature_id"], "polarity": e["polarity"],
                 "scope": e["scope"], "status": e["status"], "episode_id": e["episode_id"],
                 "source_span": e["source_span"], "supported": e["supported_feature"]} for e in s.pref["evidence"]]
        audit = s.pref["learners"][active]["last_audit"]
        lines = []
        if audit:
            lines.append(f"最終採用 {audit['episode_id']} 要求関係 {audit['relation_id']}  "
                         f"使用中の重み更新={'あり' if audit['updated'] else 'なし'}")
            for k in audit["mask"]:
                lines.append(f"  {k}: Δf={audit['raw_delta_f'][k]:+.4f} m={audit['mask'][k]} "
                             f"w {audit['weights_before'][k]:+.4f}→{audit['weights_after'][k]:+.4f}")
            lines.append(f"  使用根拠: {', '.join(audit['used_evidence_ids']) or 'なし'}  射影係数={audit['projection_scale']:.3f}")
            if "relation_features" in audit:
                rf = audit["relation_features"]
                lines.append(f"  関係→特徴の対応: {'、'.join(rf) if rf else '対応特徴なし'}")
            for d in audit.get("evidence_decisions", []):
                lines.append(f"  {d['evidence_id']} {d['feature_id']} → {d['decision']}: {d.get('reason', '')}")
            for n in audit["notes"]:
                lines.append("  " + n)
        if proposal:
            st = proposal["planner_stats"]
            rel = proposal["intent"]["relation_id"]
            rf = self.lcfg["retained_evidence"]["relation_feature_map"].get(rel)
            lines.append(f"提案の要求関係: {rel} → 学習対象になり得る特徴: "
                         f"{'、'.join(rf) if rf else 'なし（採用しても明示方式では加算しない）'}")
            lines.append(f"候補{st['generated']}件 幾何除外{st['rejected_geometry']} 指示除外"
                         f"{st['rejected_instruction']} 採用可{st['feasible']} λ={st['lambda']}  "
                         f"使用重み={proposal['learner_id_used']}")
            for i, c in enumerate(proposal["top_candidates"][:3]):
                lines.append(f"  #{i + 1} {c['label']} score={c['score']:+.4f} U={c['utility']:+.4f} "
                             f"cost={c['change_cost']:.4f} 移動{c['moved_m']:.1f}m")
        ep = s.pref["current_episode"]
        return {"active_learner_id": active, "feature_set_version": self.registry.feature_set_version,
                "interpreter_id": self.interpreter.id, "config_version": self.config["config_version"],
                "episode_id": ep["episode_id"] if ep else "", "features": feats, "learners": learners,
                "active_weights": row(active, s.pref["learners"][active])["weights"],
                "evidence": evid, "audit_lines": lines}
