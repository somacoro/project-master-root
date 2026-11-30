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

from . import temporality
from .config import BACKEND_ROOT, load_catalog
from .events import EventLogger
from .features import FeatureRegistry, feature_delta
from .interpreter import MockInterpreter
from .learners import RETENTION_V4, effective_weights, has_task_state, is_scoped, make_learner, scoped_evidence, step_scoped
from .planner import AMOUNT_NEAREST, Planner, PlanError, ref_distance, ref_key, ref_label, summarize
from .scene import SceneError, normalize_scene
from .selectors import CONDITIONS, HistoryLLMSelector, SelectorError, select_by_weights
from . import distance_pref as DP

DIST_CONDS = {"distance_S": "S", "distance_P": "P", "distance_R": "R", "distance_F": "F"}   # distance_evidence_v1 の条件
MEMORY_COND = "context_memory_llm"      # 条件 M（selectors.ContextMemorySelector）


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
    def __init__(self, config, data_dir=None, interpreter=None, history_selector=None):
        self.config = config
        self.catalog = load_catalog(config)
        self.registry = FeatureRegistry(config)
        self.planner = Planner(config, self.registry)
        self.interpreter = interpreter or make_interpreter(config)
        self._history_selector = history_selector
        self.lcfg = config["learner"]
        # 版キーが無い旧設定（config/frozen/config_v7_*.json）は従来の規則のまま動く
        self.correction_version = (config.get("interaction") or {}).get("correction_version", "preview_base_v1")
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

    def memory_selector(self):
        if getattr(self, "_memory_selector", None) is None:
            from .selectors import ContextMemorySelector
            self._memory_selector = ContextMemorySelector(self.config)
        return self._memory_selector

    def history_selector(self):
        if self._history_selector is None:
            self._history_selector = HistoryLLMSelector(self.config)   # 未設定なら SelectorError
        return self._history_selector

    def _initial_pref(self, learner_id, selection_condition="explicit_state"):
        if learner_id not in self.lcfg["available"]:
            raise SceneError("schema_invalid", f"unknown learner_id {learner_id}")
        if selection_condition in DIST_CONDS and not self.config.get("distance_pref"):
            raise SceneError("schema_invalid", "distance_* 条件には config.distance_pref が必要")
        if selection_condition not in CONDITIONS and selection_condition not in DIST_CONDS and selection_condition != MEMORY_COND:
            raise SceneError("schema_invalid", f"unknown selection_condition {selection_condition}")
        ids = self.lcfg["available"] if self.lcfg.get("shadow_all") else [learner_id]
        return {
            "active_learner_id": learner_id,
            "selection_condition": selection_condition,
            "dialogue": [],
            "feature_set_version": self.registry.feature_set_version,
            "learners": {lid: {"weights": {f: 0.0 for f in self.registry.feature_ids}, "update_count": 0,
                               "last_audit": None, "state": None,
                               # 課題方針の状態（scope_v3）。一般的好みの重み・履歴とは別に持つ
                               "task_weights": {f: 0.0 for f in self.registry.feature_ids}, "task_state": None,
                               "task_last_audit": None, "task_update_count": 0,
                               # 今回配置への評価の状態（scope_v4）。課題終了で失効し、一般的好みへは移さない
                               "evaluation_weights": {f: 0.0 for f in self.registry.feature_ids}, "evaluation_state": None,
                               "evaluation_last_audit": None, "evaluation_update_count": 0} for lid in ids},
            "task": {"task_id": "t001", "seq": 1, "started_revision": 0},
            "learner_settings": {**{k: self.lcfg[k] for k in ("eta", "norm_cap", "direction_guard", "retained_evidence")},
                                 **{k: self.lcfg[k] for k in ("connection_version", "temporary_version", "temporary_scope_version",
                                                                "direct_state", "retention_version")
                                    if k in self.lcfg}},
            "correction_version": self.correction_version,
            "evidence": [], "evidence_seq": 0,
            "episode_seq": 0, "current_episode": None,
            "learning_inputs": [],
            # distance_evidence_v1（旧方式の重み・根拠とは別の状態。config.distance_pref が無い旧設定では None）
            "distance": DP.new_state(DP.settings(self.config)) if self.config.get("distance_pref") else None,
        }

    def weights(self, s, learner_id=None, use_general=True, use_task=True, use_evaluation=True):
        """候補選択に使う重み。scope_v3・v4 では出典ごとの状態から特徴ごとに1つを使う（更新履歴は別）。"""
        st = s.pref["learners"][learner_id or s.pref["active_learner_id"]]
        if not is_scoped(s.pref["learner_settings"]):
            return dict(st["weights"])
        return effective_weights(st["weights"], st.get("task_weights"), self.active_task_features(s),
                                 s.pref["learner_settings"]["norm_cap"], use_general, use_task,
                                 st.get("evaluation_weights"), self.evaluation_features(s), use_evaluation)

    @staticmethod
    def active_task_features(s):
        return {e["feature_id"] for e in s.pref["evidence"] if e["scope"] == "task_policy" and e["status"] == "active"}

    @staticmethod
    def evaluation_features(s):
        """同じ課題で、関連する編集の採用により成立した評価がある特徴（scope_v4）。"""
        return {e["feature_id"] for e in s.pref["evidence"] if e["scope"] == "current_edit" and e["status"] == "adopted"}

    def _derive_on_evidence(self, s, rid):
        """根拠の記録・撤回の時点で状態が決まる方式（explicit_direct_state）を、適用範囲ごとに更新する。"""
        ls = s.pref["learner_settings"]
        for lid, st in s.pref["learners"].items():
            ln = make_learner(lid, ls)
            r = ln.on_evidence(st["weights"], scoped_evidence(s.pref["evidence"], "general", ls), st.get("state"))
            if r is None:
                continue
            st["weights"], audit, st["state"] = r
            st["last_audit"] = audit
            st["update_count"] += int(audit["updated"])
            s.log.emit("state_updated_by_evidence", rid, s.revision, learner_id=lid, audit=audit, retained_as="general")
            if has_task_state(ln, ls):
                tw, ta, ts = ln.on_evidence(st["task_weights"], scoped_evidence(s.pref["evidence"], "task", ls), st.get("task_state"))
                st["task_weights"], st["task_state"], st["task_last_audit"] = tw, ts, ta
                st["task_update_count"] += int(ta["updated"])
                if ta["updated"]:
                    s.log.emit("task_state_updated_by_evidence", rid, s.revision, learner_id=lid, audit=ta, retained_as="task",
                               task_id=s.pref["task"]["task_id"])

    def _clear_task_features(self, s, rid, features, reason, kind="task"):
        """課題方針（kind=task）・評価（kind=evaluation）の失効。その状態の重みを 0 に戻す（一般的好みの重みは変えない）。"""
        for lid, st in s.pref["learners"].items():
            before = dict(st.get(f"{kind}_weights") or {})
            if not any(abs(before.get(f, 0.0)) > 0 for f in features) and not st.get(f"{kind}_state"):
                continue
            st[f"{kind}_weights"] = {k: (0.0 if k in features else v) for k, v in before.items()}
            ts = st.get(f"{kind}_state")
            if ts and "ledger" in ts:       # 案A: 失効した方針の寄与を台帳からも外す
                for f in features:
                    ts["u"][f] = 0.0
                for e in ts["ledger"].values():
                    if e["feature_id"] in features:
                        e.update(contribution=0.0, frozen=True, frozen_reason=reason)
            s.log.emit(f"{kind}_state_cleared", rid, s.revision, learner_id=lid, reason=reason, features=sorted(features),
                       weights_before=before, weights_after=dict(st[f"{kind}_weights"]), task_id=s.pref["task"]["task_id"])

    def reset_task(self, session_id, request_id=None, reason="task_reset"):
        """配置課題の終了・リセット。課題方針と、この課題で成立した評価を失効させ、一般的好みと確定配置は残す。"""
        with self.lock:
            s = self.get(session_id)
            rid = request_id or uuid.uuid4().hex
            early = self._guard(s, rid)
            if early is not None:
                return early
            if s.pending() is not None:
                return self._fail(s, rid, "pending_proposal", "提示中の案を採用・却下・撤回してから課題を終了してください")
            self._close_episode(s, rid, reason)
            ended = []
            for e in s.pref["evidence"]:
                if (e["scope"] == "task_policy" and e["status"] == "active") or \
                        (e["scope"] == "current_edit" and e["status"] == "adopted"):
                    e["status"], e["ended_reason"] = "task_ended", reason
                    ended.append(e["evidence_id"])
            old = s.pref.setdefault("task", {"task_id": "t001", "seq": 1, "started_revision": 0})["task_id"]
            self._clear_task_features(s, rid, set(self.registry.feature_ids), reason)
            self._clear_task_features(s, rid, set(self.registry.feature_ids), reason, "evaluation")
            if s.pref.get("distance"):
                DP.end_task(s.pref["distance"], old, rid)
            s.pref["task"] = {"task_id": f"t{s.pref['task']['seq'] + 1:03d}", "seq": s.pref["task"]["seq"] + 1,
                              "started_revision": s.revision}
            self._say(s, "ここまでの配置課題を終了しました。")
            s.log.emit("task_ended", rid, s.revision, task_id=old, new_task_id=s.pref["task"]["task_id"], reason=reason,
                       ended_evidence_ids=ended)
            resp = {"status": "ok", "request_id": rid, "ended_task_id": old, "task_id": s.pref["task"]["task_id"],
                    "ended_evidence_ids": ended, "scene_revision": s.revision, "research": self.research_view(s)}
            s.request_cache[rid] = resp
            s.save()
            return resp

    def restore_layout(self, session_id, layout_scene, request_id=None, reason="evaluation_layout_restore", notice=None):
        """評価手順用（2026-12-02、ペルソナ評価の課題2の開始配置）: 確定配置の全物体の位置・回転を layout_scene に揃える。
        学習・証拠・距離の状態・選好は変更しない（配置の復元から学習証拠を作らない）。復元前後の配置を events に記録する。
        通常の reset_task・Unity の動作は変えない。notice があれば中立の通知として対話履歴（H・M にも見える）へ入れる。"""
        with self.lock:
            s = self.get(session_id)
            rid = request_id or uuid.uuid4().hex
            early = self._guard(s, rid)
            if early is not None:
                return early
            if s.pending() is not None:
                return self._fail(s, rid, "pending_proposal", "提示中の案を採用・却下・撤回してから配置を戻してください")
            src = {o["object_id"]: o for o in layout_scene["objects"]}
            if set(src) != {o["object_id"] for o in s.committed["objects"]}:
                return self._fail(s, rid, "layout_mismatch", "復元する配置の物体の集合が確定配置と違います")
            pose = lambda sc: {o["object_id"]: {"position_m": copy.deepcopy(o["position_m"]), "yaw_deg": o.get("yaw_deg")}
                               for o in sc["objects"]}
            before = pose(s.committed)
            new_scene = copy.deepcopy(s.committed)
            for o in new_scene["objects"]:
                o["position_m"] = copy.deepcopy(src[o["object_id"]]["position_m"])
                if "yaw_deg" in src[o["object_id"]]:
                    o["yaw_deg"] = src[o["object_id"]]["yaw_deg"]
            from .geometry import validate_scene
            errs = validate_scene(new_scene)
            if errs:
                return self._fail(s, rid, "invalid_layout", "復元する配置が幾何の検査を通りません", details=errs)
            new_scene["scene_revision"] = s.revision + 1
            s.committed = new_scene
            if notice:
                self._say(s, notice)
            s.log.emit("layout_restored", rid, s.revision, reason=reason, before=before, after=pose(new_scene),
                       learning="none", task_id=(s.pref.get("task") or {}).get("task_id"), notice=notice)
            resp = {"status": "ok", "request_id": rid, "scene": s.committed, "scene_revision": s.revision, "before": before,
                    "after": pose(new_scene)}
            s.request_cache[rid] = resp
            s.save()
            return resp

    def _retract(self, s, rid, items):
        """明示的な撤回。対象の範囲が決められなければ (None, 確認文) を返し、何も変えない。"""
        plan = []
        v4 = s.pref["learner_settings"].get("retention_version") == RETENTION_V4
        for r in items:
            act = [e for e in s.pref["evidence"] if e["feature_id"] == r["feature_id"]
                   and ((e["status"] == "active" and e["scope"] in ("general", "task_policy"))
                        or (v4 and e["status"] in ("active", "adopted") and e["scope"] == "current_edit"))]
            # 成立した評価はこの課題だけのものなので、課題方針と同じ側として扱う
            side = lambda e: "general" if e["scope"] == "general" else "task_policy"
            if r.get("scope") in ("general", "task_policy"):
                act = [e for e in act if side(e) == r["scope"]]
            if len({side(e) for e in act}) > 1:
                return None, "取り消すのは、この課題での方針ですか、ふだんの好みですか？"
            plan.append((r, act))
        done = []
        for r, act in plan:
            for e in act:
                e["status"], e["retracted_by"], e["retract_span"] = "retracted", rid, r.get("source_span")
                done.append(e["evidence_id"])
                if e["scope"] == "task_policy":
                    self._clear_task_features(s, rid, {e["feature_id"]}, "retracted")
                elif e["scope"] == "current_edit":
                    self._clear_task_features(s, rid, {e["feature_id"]}, "retracted", "evaluation")
            s.log.emit("evidence_retracted", rid, s.revision, request=r, evidence_ids=[e["evidence_id"] for e in act],
                       note=None if act else "撤回の対象となる有効な方針・好みがない")
        if done:
            self._derive_on_evidence(s, rid)
        return done, None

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
    def create_session(self, raw_scene, session_id=None, request_id=None, learner_id=None,
                       selection_condition=None, meta=None):
        with self.lock:
            learner_id = learner_id or self.lcfg["id"]
            selection_condition = selection_condition or self.config["selection"]["default_condition"]
            if selection_condition == "history_llm":
                self.history_selector()          # 未接続なら開始前に失敗させる（黙って別方式にしない）
            if selection_condition == MEMORY_COND:
                self.memory_selector()
            pref = self._initial_pref(learner_id, selection_condition)
            pref["session_meta"] = meta or {}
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
                       active_learner_id=learner_id, selection_condition=selection_condition,
                       session_meta=pref["session_meta"], initial_violations=violations)
            self.sessions[sid] = s
            return {"status": "ok", "session_id": sid, "scene": scene, "initial_violations": violations,
                    "versions": self._versions(), "research": self.research_view(s)}

    def state(self, session_id):
        with self.lock:
            s = self.get(session_id)
            p = s.pending()
            return {"status": "ok", "session_id": s.session_id, "scene": s.committed,
                    "preference_state": s.pref, "pending_proposal_ids": [p["proposal_id"]] if p else [],
                    "pending_proposal": p,          # 応答を失った画面が、提示中の案と照合できるように
                    "last_request_id": (s.pref.get("handled_requests") or [None])[-1], "aborted": bool(s.pref.get("aborted")),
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
            if ev["episode_id"] == ep["episode_id"] and ev["scope"] in ("current_edit", "uncertain", "temporary") \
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
                  "label_source": (d.get("matched") or {}).get("by") or self.interpreter.id}
            if ev["scope"] in ("general", "task_policy"):
                # 一般的好み・課題方針は、それぞれ同じ範囲・同じ特徴の新しい明示的言及で置換（暫定: general_replacement）
                ev["task_id"] = (s.pref.get("task") or {}).get("task_id") if ev["scope"] == "task_policy" else None
                for old in s.pref["evidence"]:
                    if old["scope"] == ev["scope"] and old["feature_id"] == ev["feature_id"] and old["status"] == "active":
                        old["status"] = "superseded"
                        old["superseded_by"] = ev["evidence_id"]
            s.pref["evidence"].append(ev)
            out.append(ev)
            s.log.emit("evidence_recorded", rid, s.revision, evidence=ev)
        if out:      # 根拠の記録時に状態を変える方式（explicit_direct_state）だけが動く
            self._derive_on_evidence(s, rid)
        return out

    def _scope_temporary(self, s, drafts, temporary, utterance=None):
        """一時的な発話の中で、標識を含む general 根拠は一般的好みにしない（scope=temporary、学習に使わない）。"""
        if s.pref["learner_settings"].get("temporary_version") != "exclude_episode_v1":
            return drafts
        if s.pref["learner_settings"].get("temporary_scope_version") == temporality.VERSION:
            out = []
            for d in drafts:
                if d["scope"] == "general":
                    j, why = temporality.judge(utterance, d.get("source_span", ""), self.config["interpreter"], temporary)
                    if j != "keep":
                        # unclear は一般的好みへ昇格させず、捨てもしない（この episode 内だけの uncertain）
                        v3 = is_scoped(s.pref["learner_settings"])   # v3・v4 は捨てずに範囲を限定
                        d = {**d, "scope": "temporary" if (j == "temporary" and not v3) else "uncertain", "scope_original": "general"}
                    d = {**d, "temporal_judgement": {"version": temporality.VERSION, "result": j, "reason": why}}
                out.append(d)
            return out
        if not temporary:
            return drafts
        marks = self.config["interpreter"].get("temporary_markers", [])
        return [{**d, "scope": "temporary", "scope_original": d["scope"]}
                if d["scope"] == "general" and any(m in d.get("source_span", "") for m in marks) else d for d in drafts]

    def _connect(self, s, ep, edit, pending):
        """利用者が指定した関係の列（v2）。戻り値 (新しい列, 種別)。提案が成立したときだけ episode へ書き込む。"""
        rels = list(ep.get("user_relations") or [])
        free = ("relocate_free", "move_direction")
        rec = {"relation_id": edit["relation_id"], "action": edit["action"],
               "reference": ref_key(edit), "targets": edit["resolved_target_ids"]}
        same_target = bool(pending) and pending["intent"]["resolved_target_ids"] == edit["resolved_target_ids"]
        semantic = edit["action"] in ("approach", "retreat", "clear_center")
        if not pending or not rels:
            return [{**rec, "kind": "initial"}], "initial"
        if same_target and semantic and all(r["relation_id"] in free for r in rels):
            return rels + [{**rec, "kind": "added"}], "added"
        if edit.get("relative_to_preview"):
            if semantic and not any(r["reference"] == rec["reference"] and r["action"] in ("approach", "retreat") for r in rels):
                return rels + [{**rec, "kind": "added_other_reference"}], "added_other_reference"
            return rels, "amount"
        return [{**rec, "kind": "replaced"}], "replaced"

    def _apply_correction_v2(self, s, ep, edit, pending, kind, rels):
        """訂正 v2 の基準配置と必須条件を edit に書き込み、基準配置を返す。"""
        edit["connection_kind"] = kind
        ref = edit["action"] in ("approach", "retreat")
        if kind == "added" and ref:
            edit["hold"] = "committed_and_preview"
            edit["preview_scene"] = pending["scene"]
            return s.committed
        if kind == "added" and edit["action"] == "clear_center":
            if pending["intent"]["action"] == "relocate":
                edit["clear_min_move_m"] = pending["intent"]["min_move_m"]
            return s.committed
        if ref:
            # 利用者が述べた向きと同じなら確定配置に対しても成り立つこと。逆向きの戻し（近すぎる等）には課さない
            stated = [r for r in rels if r["reference"] == ref_key(edit) and r["action"] in ("approach", "retreat")]
            if kind != "amount" or any(r["action"] == edit["action"] for r in stated):
                edit["hold"] = "committed"
        if edit.get("relative_to_preview") and pending:
            edit["cost_basis"] = "preview"
            return pending["scene"]
        return s.committed

    # ------------------------------------------------------- 再送・中止（通信断、scope_v4 仕様 §5）
    def _guard(self, s, rid):
        """再送なら最初の結果を返す。再起動で結果を失った再送は二度処理しない。中止済みの試行は更新しない。"""
        if rid in s.request_cache:
            return s.request_cache[rid]
        if s.pref.get("aborted"):
            return self._fail(s, rid, "session_aborted", "この試行は中止されています。新しいセッションを開始してください")
        done = s.pref.setdefault("handled_requests", [])
        if rid in done:
            return self._fail(s, rid, "request_result_unavailable",
                              "この操作は処理済みですが、結果を返せません（サーバの再起動など）。もう一度は処理しません")
        done.append(rid)          # 状態と同じ保存に含まれる（状態が変わったのに記録がない、を作らない）
        return None

    def abort(self, session_id, request_id=None, reason="technical_failure", detail=None):
        """試行を技術的失敗として閉じる。確定配置・記録は残し、以後の更新を断る。"""
        with self.lock:
            s = self.get(session_id)
            rid = request_id or uuid.uuid4().hex
            if rid in s.request_cache:
                return s.request_cache[rid]
            if not s.pref.get("aborted"):
                p = s.pending()
                s.pref["aborted"] = {"reason": reason, "detail": detail, "revision": s.revision,
                                     "pending_proposal_id": p["proposal_id"] if p else None}
                if p:
                    p["status"] = "aborted"
                s.log.emit("trial_aborted", rid, s.revision, **s.pref["aborted"])
                s.save()
            resp = {"status": "ok", "request_id": rid, "aborted": True, "scene_revision": s.revision}
            s.request_cache[rid] = resp
            return resp

    # ---------------------------------------------------------------- propose
    def propose(self, session_id, req):
        with self.lock:
            s = self.get(session_id)
            rid = req.get("request_id") or uuid.uuid4().hex
            early = self._guard(s, rid)
            if early is not None:
                return early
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
        pending = s.pending()
        context = {"pending": {"proposal_id": pending["proposal_id"], "intent": pending["intent"]}} if pending else None
        if s.pref.get("distance"):          # 距離の評価・確認への回答の解釈用（評価できる提示案があるか、保留中の確認）
            dq = next((q for q in reversed(s.pref["distance"]["questions"]) if q["status"] == "pending"), None)
            context = {**(context or {}), "has_presented": bool(s.pref.get("last_presented_proposal_id")),
                       "distance_question": {"question_id": dq["question_id"], "text": dq["text"]} if dq else None}
        utter = req.get("utterance")
        if utter:
            s.pref["dialogue"].append({"turn": len(s.pref["dialogue"]) + 1, "role": "user", "text": utter})
        try:
            if req.get("structured_evidence") is not None:
                # 候補選択の切り分け用: 人手ラベルの根拠を構造化して与える（解釈器を通さない）。発話文は履歴に残る
                interp = self.interpreter.interpret(s.committed, utter, req.get("selected_ids", []), req.get("intent"),
                                                    context=context) if req.get("intent") else \
                    {"status": "ok", "edit": None, "evidence": [], "message": None, "normalized": [], "withdraw": None}
                interp = {**interp, "interpreter_id": "structured",
                          "temporary_purpose": bool(req.get("structured_temporary")),
                          "evidence": [{"feature_id": e["feature_id"], "polarity": e["polarity"], "scope": e["scope"],
                                        "source_span": e.get("source_span") or utter or "",
                                        "evidence_type": "placement_evaluation" if e["scope"] == "current_edit"
                                        else "general_preference", "matched": {"by": "structured_label"}}
                                       for e in req["structured_evidence"]]}
            else:
                interp = self.interpreter.interpret(s.committed, utter, req.get("selected_ids", []), req.get("intent"),
                                                    context=context)
        except SelectorError as e:
            return self._fail(s, rid, e.code, str(e))
        except Exception as e:   # LLM失敗等。確定状態・重みは不変
            return self._fail(s, rid, "provider_error", repr(e))
        s.log.emit("interpretation_completed", rid, s.revision, interpretation=interp)
        notes = [f"表記揺れを補正: {n['from']}→{n['to']}" if "from" in n else
                 (n["note"] if "note" in n else
                  f"未解釈の語: 「{n['uninterpreted']}」は解釈していません（通常の操作・好みとして処理）")
                 for n in interp.get("normalized", [])]
        if interp["status"] == "failed":
            # 根拠付きの失敗（例: 好み＋未対応操作）でも根拠は記録しない。操作の失敗を優先して返す
            return self._fail(s, rid, interp.get("error_code") or "interpretation_failed", interp["message"],
                              interpretation_notes=notes)
        if interp.get("withdraw"):
            pending["status"] = "withdrawn"
            self._close_episode(s, rid, "withdrawn")
            self._say(s, "提案を取り消しました。確定配置のままです。")
            s.log.emit("proposal_withdrawn", rid, s.revision, proposal_id=pending["proposal_id"])
            return {"status": "withdrawn", "request_id": rid, "proposal_id": pending["proposal_id"],
                    "message": "提案を取り消しました。確定配置・重みは変わりません。", "interpretation_notes": notes,
                    "scene_revision": s.revision, "research": self.research_view(s)}
        dist_out = self._distance_inputs(s, rid, req, interp, pending, utter) if s.pref.get("distance") else None
        if dist_out and dist_out.get("error"):
            return self._fail(s, rid, dist_out["error"], dist_out["message"], interpretation_notes=notes, distance=dist_out)
        ep = self._episode(s, rid)
        # scope_v3 かつ v4 以降のプロンプトは「この操作だけの例外」を直接返す。無い場合は従来の temporary_purpose を使う
        v3 = is_scoped(s.pref["learner_settings"])
        temporary = bool(interp["edit_exception"] if v3 and interp.get("edit_exception") is not None
                         else interp.get("temporary_purpose")) or bool(req.get("structured_temporary"))
        retractions = (req.get("structured_retractions") or interp.get("retractions") or []) if v3 else []
        if retractions:
            done, ask = self._retract(s, rid, retractions)
            if ask:
                s.log.emit("clarification", rid, s.revision, message=ask, code="retract_scope_ambiguous")
                return {"status": "clarification_required", "request_id": rid, "message": ask,
                        "error": {"code": "retract_scope_ambiguous", "message": ask}, "interpretation_notes": notes,
                        "evidence_recorded": [], "scene_revision": s.revision, "research": self.research_view(s)}
            notes = notes + (["取り消しました: " + "、".join(done)] if done else ["取り消す方針・好みがありません"])
        if temporary and not ep.get("temporary"):
            ep["temporary"] = True
            s.log.emit("episode_marked_temporary", rid, s.revision, episode_id=ep["episode_id"], utterance=utter)
        evidence = self._record_evidence(s, rid, ep, self._scope_temporary(s, interp["evidence"], temporary, utter))
        if interp["status"] == "clarification_required":
            s.log.emit("clarification", rid, s.revision, message=interp["message"], code=interp.get("error_code"))
            return {"status": "clarification_required", "request_id": rid, "message": interp["message"],
                    "error": {"code": interp.get("error_code") or "clarification", "message": interp["message"]},
                    "interpretation_notes": notes, "evidence_recorded": evidence, "scene_revision": s.revision,
                    "research": self.research_view(s)}
        if interp["edit"] is None:
            # 好み・評価だけ: 配置・重み・版は不変（距離の評価・範囲の回答・撤回もここ。確定版は進めない）
            msg = self._knowledge_message(evidence)
            if dist_out and dist_out.get("message"):
                msg = (msg + " " if evidence else "") + dist_out["message"]
            return {"status": "knowledge_recorded", "request_id": rid, "evidence_recorded": evidence,
                    "interpretation_notes": notes, "distance": dist_out,
                    "message": msg, "scene_revision": s.revision,
                    "research": self.research_view(s)}
        edit = interp["edit"]
        if edit.get("relative_to_preview") is True:          # 構造化指示での直前提案基準の訂正
            edit["relative_to_preview"] = pending["proposal_id"] if pending else None
        relative = edit.get("relative_to_preview")
        base_scene = pending["scene"] if (relative and pending) else s.committed
        v2 = self.correction_version == "committed_reference_v2"
        rels, kind = self._connect(s, ep, edit, pending)
        committed_ref = None
        if v2:
            base_scene = self._apply_correction_v2(s, ep, edit, pending, kind, rels)
            committed_ref = s.committed
        if v2 and pending and kind in ("added", "added_other_reference", "amount"):
            edit["inherited_from"] = pending["proposal_id"]
            edit["requirement_replaced"] = pending["intent"]["action"] != edit["action"] and kind == "amount"
        elif v2:
            pass
        elif relative and pending:
            same_dir = pending["intent"]["action"] == edit["action"]
            edit["requirement_replaced"] = not same_dir
            edit["inherited_from"] = pending["proposal_id"]
            ep.setdefault("corrections", []).append({"proposal_of": pending["proposal_id"], "relation_id": edit["relation_id"],
                                                     "purpose": edit.get("correction_purpose")})
        else:
            ep["root_relation_id"] = edit["relation_id"]
        weights = self.weights(s)
        try:
            cands, f_before, stats = self.planner.generate(base_scene, edit, committed_ref)
            edit.pop("preview_scene", None)
            dres = None
            if s.pref.get("distance") and len(edit["resolved_target_ids"]) == 1:
                # 候補選択の前に、新しい要求か続きかを決める（v1.1）。系列の確定は提案が成立した後
                dres = DP.resolve_family(s.pref["distance"], edit["resolved_target_ids"][0], s.pref["task"]["task_id"],
                                         bool(req.get("continues_family") or interp.get("continues_previous")),
                                         pending.get("request_family_id") if pending else None)
            selection, comparisons = self._select(s, edit, base_scene, cands, utter, dres)
        except PlanError as e:
            return self._fail(s, rid, e.code, str(e), evidence_recorded=evidence, interpretation_notes=notes, **e.extra)
        except SelectorError as e:
            return self._fail(s, rid, e.code, str(e), evidence_recorded=evidence, interpretation_notes=notes,
                              selector_meta=e.meta)
        if v2:     # 提案が成立したときだけ、関係の列を更新する（失敗した要求で学習の接続を変えない）
            if kind in ("initial", "replaced"):
                ep["root_relation_id"] = edit["relation_id"]
            else:
                ep.setdefault("corrections", []).append({"proposal_of": pending["proposal_id"], "kind": kind,
                                                         "relation_id": edit["relation_id"],
                                                         "purpose": edit.get("correction_purpose")})
        ep["user_relations"] = rels
        family = None
        if dres is not None:
            family = DP.commit_family(s.pref["distance"], dres, edit["resolved_target_ids"][0], (edit.get("reference") or {}).get("object_id"),
                                      s.pref["task"]["task_id"], ep["episode_id"])
        by_id = {c["candidate_id"]: c for c in self.planner.rank(cands, weights)}
        ranked = self.planner.rank(cands, weights)
        best = by_id[selection["candidate_id"]]
        prev = pending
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
            "weights_used": weights if s.pref["selection_condition"] == "explicit_state" else {},
            "learner_id_used": s.pref["active_learner_id"],
            "selection_condition": s.pref["selection_condition"], "selection": selection,
            "comparison_selections": comparisons, "candidate_set_id": stats["candidate_set_id"],
            "candidate_ids": [c["candidate_id"] for c in cands], "base_is_preview": bool(relative and pending),
            "root_relation_id": ep.get("root_relation_id"), "connection_kind": kind,
            "user_relations": copy.deepcopy(rels), "temporary": bool(ep.get("temporary")),
            "selected": {**summarize(best), "candidate_id": best["candidate_id"]},
            "top_candidates": [summarize(c) for c in ranked[:5]],
            "planner_stats": stats,
            "request_family_id": family[0] if family else None, "family_link": family[1] if family else None,
            "distance_audit": (comparisons.get("_distance") if isinstance(comparisons, dict) else None),
            "description": self._describe(edit, best, stats, weights if s.pref["selection_condition"] == "explicit_state" else {},
                                          s.pref["selection_condition"]),
        }
        proposal["description_neutral"] = self._describe_neutral(edit, best, stats)
        self._say(s, proposal["description_neutral"])   # 履歴LLMへ渡す履歴にも条件名を含めない
        ep["proposal_ids"].append(pid)
        s.proposals[pid] = proposal
        s.pref["last_presented_proposal_id"] = pid
        ms = (time.perf_counter() - t0) * 1000
        s.log.emit("candidates_generated", rid, s.revision, proposal_id=pid, planner_stats=stats,
                   candidate_set_id=stats["candidate_set_id"], candidate_ids=proposal["candidate_ids"],
                   selection=selection, comparison_selections=comparisons, weights_used=proposal["weights_used"],
                   # 後から提案の質を計算できるよう、全候補の位置・特徴と、比較用の状態を残す
                   state_weights={lid: self.weights(s, lid) for lid in s.pref["learners"]},
                   state_weights_general={lid: dict(st["weights"]) for lid, st in s.pref["learners"].items()},
                   state_weights_task={lid: dict(st.get("task_weights") or {}) for lid, st in s.pref["learners"].items()},
                   state_weights_evaluation={lid: dict(st.get("evaluation_weights") or {}) for lid, st in s.pref["learners"].items()},
                   active_task_features=sorted(self.active_task_features(s)),
                   evaluation_features=sorted(self.evaluation_features(s)),
                   active_evidence=[{k: e[k] for k in ("evidence_id", "feature_id", "polarity", "scope", "source_span", "episode_id")}
                                    for e in s.pref["evidence"] if e["status"] in ("active", "adopted")],
                   episode_exception=bool(ep.get("temporary")),
                   committed_features=self.registry.evaluate(s.committed)["values_by_id"],
                   candidates=[{"candidate_id": c["candidate_id"], "target_positions": c["target_positions"],
                                "features": c["features"]["values_by_id"], "moved_m": c["moved_m"],
                                "change_cost": c["change_cost"]} for c in cands])
        s.log.emit("proposal_presented", rid, s.revision, proposal_id=pid, episode_id=ep["episode_id"],
                   changed_object_ids=changed, intent=edit, selected=proposal["selected"], processing_ms=ms,
                   connection_kind=kind, user_relations=rels, temporary=bool(ep.get("temporary")),
                   base_is_preview=proposal["base_is_preview"], parent_proposal_id=proposal["parent_proposal_id"],
                   features_after=best["features"]["values_by_id"],
                   target_geometry=self._target_geometry(s.committed, cand, changed),
                   description_neutral=proposal["description_neutral"], proposed_scene=cand)
        return {"status": "proposed", "request_id": rid, "proposal": proposal, "evidence_recorded": evidence,
                "interpretation_notes": notes, "distance": dist_out,
                "processing_ms": ms, "research": self.research_view(s, proposal)}

    # ----------------------------------------------------- distance_evidence_v1
    def _distance_reference(self, scene, proposal=None, given=None):
        """参照木の ID。明示された ID（発話・構造化）→ 提示案の要求の参照（ID）→ 場面に木が1本だけならその木。
        明示された ID が木として見つからない場合は、ほかの規則へ切り替えず None（推定へ入れない）。"""
        trees = [o["object_id"] for o in scene["objects"] if o["type_id"] == "tree"]
        if given:
            return given if given in trees else None
        r = ((proposal or {}).get("intent") or {}).get("reference") or {}
        if r.get("object_id") in trees:
            return r["object_id"]
        return trees[0] if len(trees) == 1 else None

    def _distance_inputs(self, s, rid, req, interp, pending, utter):
        """距離の評価・範囲の回答・撤回を処理する（配置・確定版・旧方式の状態は変えない）。"""
        st, task = s.pref["distance"], s.pref["task"]["task_id"]
        out = {"evidence": [], "question": None, "answered": None, "retracted": [], "skipped": [], "message": ""}
        msgs = []
        ans = req.get("scope_answer") or interp.get("scope_answer")
        if ans:
            qid = ans.get("question_id") or next((q["question_id"] for q in reversed(st["questions"]) if q["status"] == "pending"), None)
            q, err = DP.answer(st, qid, ans.get("answer"), rid) if qid else (None, "no_pending_question")
            out["answered"] = {"question_id": qid, "answer": ans.get("answer"), "error": err}
            msgs.append("範囲の回答を記録しました。" if not err else "対応する確認がありません。")
            s.log.emit("distance_scope_answer", rid, s.revision, **out["answered"])
        rt = req.get("distance_retract") or interp.get("distance_retract")
        if rt:
            ids = rt.get("evidence_ids") or ([e["evidence_id"] for e in st["evidence"] if e["status"] == "active"][-1:] if rt.get("latest") else [])
            out["retracted"] = DP.retract(st, ids, rid)
            msgs.append("距離の評価を取り消しました。" if out["retracted"] else "取り消す距離の評価がありません。")
            s.log.emit("distance_retracted", rid, s.revision, evidence_ids=out["retracted"])
        fbs = req.get("distance_feedback") or interp.get("distance_feedback")
        for fb in ([fbs] if isinstance(fbs, dict) else (fbs or [])):
            pid = fb.get("proposal_id") or (pending["proposal_id"] if pending else s.pref.get("last_presented_proposal_id"))
            prop = s.proposals.get(pid) if pid else None
            if prop is None:
                out["skipped"].append({"reason": "no_evaluated_proposal", "feedback": fb})
                continue
            tgt = fb.get("target_id") or (prop["changed_object_ids"][0] if len(prop["changed_object_ids"]) == 1 else None)
            ref = self._distance_reference(prop["scene"], prop, fb.get("reference_id"))
            if tgt is None or ref is None:
                out["skipped"].append({"reason": "explicit_reference_not_a_tree" if fb.get("reference_id") else "target_or_reference_unresolved",
                                       "feedback": fb})
                continue
            ev, why = DP.add_evaluation(st, kind=fb.get("kind"), proposal=prop, target_id=tgt, reference_id=ref, request_id=rid,
                                        source_span=fb.get("source_span") or utter or "", task_id=task,
                                        scope=fb.get("scope") if (fb.get("scope") or {}).get("kind") else None,   # 空 = 範囲未確定
                                        extractor=fb.get("extractor") or interp.get("interpreter_id") or self.interpreter.id,
                                        current_proposal_id=pending["proposal_id"] if pending else None)
            if why:
                out["skipped"].append({"reason": why, "feedback": fb})
                continue
            if fb.get("supersedes"):
                DP.supersede(st, fb["supersedes"], ev["evidence_id"], rid)
            out["evidence"].append(ev["evidence_id"])
            if ev.get("scope_inherited"):
                msgs.append("（この要求で確認済みの範囲を使います）" if not str(ev["scope_inherited"]).startswith("differs") else "")
            q, how = DP.maybe_ask(st, ev, task)
            if q:
                out["question"] = {**{k: q[k] for k in ("question_id", "text", "options")}, "shown_as": how}   # new / reshown
                if not any(d.get("question_id") == q["question_id"] for d in s.pref["dialogue"]):
                    s.pref["dialogue"].append({"turn": len(s.pref["dialogue"]) + 1, "role": "system", "text": q["text"],
                                               "question_id": q["question_id"]})     # 履歴LLM 等にも観察可能な確認として渡す
            msgs.append(f"距離の評価を記録しました（{ev['target_object_id']}–{ev['reference_object_id']} {ev['distance_m']:.1f}m："
                        f"{ {'too_close': '近すぎる', 'too_far': '遠すぎる', 'acceptable': 'この距離でよい'}[ev['feedback_kind']] }）。")
            s.log.emit("distance_evidence_added", rid, s.revision, evidence=ev)
        if out["skipped"]:
            s.log.emit("distance_evidence_skipped", rid, s.revision, skipped=out["skipped"])
            if not out["evidence"] and not rt and not ans and interp.get("edit") is None:
                return {**out, "error": "distance_evaluation_unresolved",
                        "message": "どの案・どの木との距離への評価か分からないため、記録していません。"}
        if out["question"]:
            msgs.append(out["question"]["text"])
        out["message"] = " ".join(msgs)
        out["estimates"] = self._distance_summary(s)
        return out if (fbs or rt or ans) else None

    def _distance_summary(self, s, target_id=None, target_type="bench", reference_id=None):
        st = s.pref["distance"]
        refs = sorted({e["reference_object_id"] for e in st["evidence"]})
        out = []
        for ref in ([reference_id] if reference_id else refs):
            for mode in ("S",):
                layer, est, audit = DP.estimate_for(st, mode, DP.settings(self.config), target_id=target_id or "", target_type=target_type,
                                                    reference_id=ref, task_id=s.pref["task"]["task_id"], family_id=None, episode_id=None)
                out.append({"reference_id": ref, "mode": mode, "layer": layer, "estimate": DP.public(est)})
        return out

    def _distance_select(self, s, edit, scene, cands, dres=None):
        """distance_* 条件の選択（同じ候補集合）。どの条件でも4方式すべてを比較用に記録する。
        参照木: 要求で明示された木の ID → 場面に木が1本ならその木 → 有効な証拠の参照木（最新）。
        要求系列: dres（候補選択の前に決めたもの）。新しい要求なら局所層は空（旧系列の局所・範囲不明を持ち越さない）。"""
        cfg, st = DP.settings(self.config), s.pref["distance"]
        tids = edit["resolved_target_ids"]
        trees = [o["object_id"] for o in scene["objects"] if o["type_id"] == "tree"]
        given = (edit.get("reference") or {}).get("object_id")
        ref = given if given in trees else self._distance_reference(scene, None, None)
        if ref is None:          # 木が複数で指定なし: 有効な証拠の参照木（最新）を使う。無ければ個人化しない
            act = [e for e in st["evidence"] if e["status"] == "active"]
            ref = act[-1]["reference_object_id"] if act else None
        out, audit = {}, {"reference_id": ref, "target_ids": tids, "settings_version": cfg["version"], "modes": {}}
        lam = self.planner.cfg["change_cost_weight"]
        ep = s.pref["current_episode"] or {}
        fam = (dres or {}).get("family_id")
        audit["family_resolution"] = dres
        for name, mode in DIST_CONDS.items():
            if len(tids) != 1 or ref is None:
                layer, est, au = "none", {"status": "unsupported", "used_evidence_ids": []}, {"reason": "対象が1つでない、または参照木が決められない"}
            else:
                ttype = next(o["type_id"] for o in scene["objects"] if o["object_id"] == tids[0])
                layer, est, au = DP.estimate_for(st, mode, cfg, target_id=tids[0], target_type=ttype, reference_id=ref,
                                                 task_id=s.pref["task"]["task_id"], family_id=fam, episode_id=ep.get("episode_id"))
            scored = []
            for c in cands:
                d = DP.center_distance(c["scene"], tids[0], ref) if (len(tids) == 1 and ref) else None
                pen = cfg["alpha_per_scale"] * DP.cost(est, d, cfg) if (d is not None and est.get("_hyps")) else 0.0
                scored.append((-(pen + lam * c["change_cost"]), c, d, pen))
            scored.sort(key=lambda x: (-round(x[0], 12), round(x[1]["change_cost"], 12), x[1]["candidate_index"]))
            best = scored[0]
            out[name] = {"condition": name, "candidate_id": best[1]["candidate_id"], "ranked_ids": [x[1]["candidate_id"] for x in scored],
                         "rationale": f"距離の推定（{layer}・{est['status']}）による区間外距離の平均×α＋変更コストが最小の候補",
                         "score": best[0], "distance_m": None if best[2] is None else round(best[2], 4), "penalty": round(best[3], 6),
                         "meta": {"selector_version": DP.VERSION}}
            used = set(est.get("used_evidence_ids") or [])
            # 監査用の写し（2026-12-02）: 使った証拠の選択時点の状態。選択には影響しない
            snap = [{"evidence_id": e["evidence_id"], "status": e["status"], "scope_kind": e["scope"]["kind"],
                     "target_object_id": e["target_object_id"], "reference_object_id": e["reference_object_id"],
                     "request_family_id": e["request_family_id"], "episode_id": e["episode_id"], "task_id": e["task_id"]}
                    for e in st["evidence"] if e["evidence_id"] in used]
            audit["modes"][name] = {"layer": layer, "estimate": DP.public(est), "audit": au, "family_id": fam, "used_snapshot": snap,
                                    "task_id": s.pref["task"]["task_id"]}
        out["_distance"] = audit
        return out

    def _say(self, s, text):
        s.pref["dialogue"].append({"turn": len(s.pref["dialogue"]) + 1, "role": "system", "text": text})

    def _select(self, s, edit, scene, cands, utterance, dres=None):
        """使用中の条件で選び、API不要の他条件の選択も比較用に記録する（同じ候補集合）。"""
        cond = s.pref["selection_condition"]
        zero = {k: 0.0 for k in self.registry.feature_ids}
        comparisons = {"no_preference": select_by_weights(self.planner, cands, zero, "no_preference"),
                       "explicit_state": select_by_weights(self.planner, cands, self.weights(s), "explicit_state")}
        comparisons["explicit_state"]["learner_id"] = s.pref["active_learner_id"]
        if is_scoped(s.pref["learner_settings"]):
            # 一般的好み・課題方針・評価の効果を分けるための記録（候補集合は同じ。提案には使わない）。both は「全部」の意味
            arms = (("both", True, True, True), ("general_only", True, False, False), ("task_only", False, True, False))
            if s.pref["learner_settings"].get("retention_version") == RETENTION_V4:
                arms += (("evaluation_only", False, False, True),)
            for lid in s.pref["learners"]:
                for name, g, t, ev in arms:
                    r = select_by_weights(self.planner, cands, self.weights(s, lid, g, t, ev), f"{lid}:{name}")
                    comparisons[f"{lid}:{name}"] = r
        if s.pref.get("distance"):
            comparisons.update(self._distance_select(s, edit, scene, cands, dres))
        if cond == MEMORY_COND:
            mem = s.pref.setdefault("context_memory", {"entries": [], "last_turn": 0, "version": "ctx-mem-v1"})
            selection = self.memory_selector().select(mem, s.pref["dialogue"], s.pref["task"]["task_id"], utterance or "", scene, cands,
                                                      self.registry, edit["resolved_target_ids"])
            return selection, {k: ({kk: vv for kk, vv in v.items() if kk != "ranked_ids"} if isinstance(v, dict) else v)
                               for k, v in comparisons.items()}
        if cond == "history_llm":
            hist = [d for d in s.pref["dialogue"]]
            selection = self.history_selector().select(hist, utterance or "", scene, cands, self.registry,
                                                       edit["resolved_target_ids"])
        else:
            selection = comparisons[cond]
        return selection, {k: ({kk: vv for kk, vv in v.items() if kk != "ranked_ids"} if isinstance(v, dict) else v)
                           for k, v in comparisons.items()}

    def _knowledge_message(self, evidence):
        parts = []
        for ev in evidence:
            name = self.registry.name(ev["feature_id"]) if ev["supported_feature"] else ev["feature_id"] + "(未実装特徴)"
            sign = "+" if ev["polarity"] > 0 else "-"
            scope = {"general": "一般的な好み", "current_edit": "今回の配置への評価", "temporary": "今回だけの事情（学習に使わない）",
                     "task_policy": "この課題での方針", "uncertain": "適用範囲が不明（今回のやり取りだけ）"}.get(ev["scope"], ev["scope"])
            parts.append(f"{name}{sign}（{scope}）")
        return "好みを記録しました: " + "、".join(parts) + "。配置と重みは変更していません。"

    def _describe_neutral(self, edit, best, stats):
        """利用者用の説明（条件・選好の有無を示さない）。"""
        tid = "、".join(edit["resolved_target_ids"])
        mv = f"{best['moved_m']:.1f}m"
        if self.correction_version == "committed_reference_v2":
            mv = "元の位置から" + mv
            if edit["action"] in ("approach", "retreat") and len(edit["resolved_target_ids"]) == 1:
                d1 = ref_distance(best["scene"], edit["resolved_target_ids"][0], edit)
                word, near = ref_label(edit)
                if stats.get("amount_version") == AMOUNT_NEAREST and edit.get("cost_basis") == "preview":
                    # 判定の基準（直前の案での距離）と同じ値を示す
                    mv = f"{mv}移動、{near}まで 直前の案 {stats['d_old_m']:.1f}m→{d1:.1f}m"
                else:
                    mv = f"{mv}移動、{near}まで {stats['nearest_committed_m']:.1f}m→{d1:.1f}m" \
                        if "nearest_committed_m" in stats else f"{mv}移動、{near}まで {d1:.1f}m"
                act = {"approach": f"{word}に近づける", "retreat": f"{word}から離す"}[edit["action"]]
                if edit.get("connection_kind") == "amount" and "hold" not in edit:
                    act = f"直前の案より{word}" + ("に近づける" if edit["action"] == "approach" else "から離す")
                return f"{tid} を{act}案です（{mv}）。ほかの物体はそのままです。"
        act = {"move_delta": "動かす", "approach": f"{stats.get('reference_id', '')} に近づける",
               "retreat": f"{stats.get('reference_id', '')} から離す", "clear_center": "中央から外す",
               "relocate": "置き直す"}.get(edit["action"], "動かす")
        return f"{tid} を{act}案です（{mv}移動）。ほかの物体はそのままです。"

    def _describe(self, edit, best, stats, weights, condition="explicit_state"):
        tid = "、".join(edit["resolved_target_ids"])
        mv = f"{best['moved_m']:.1f}m"
        weighted = any(abs(v) > 1e-12 for v in weights.values())
        if edit["action"] == "move_delta":
            d = edit["delta_m"]
            return f"{tid} を x{d['x']:+.1f}m, z{d['z']:+.1f}m 移動する案です。ほかの物体はそのままです。"
        how = {"no_preference": "好みを使わず変更量が最小になるよう",
               "history_llm": "対話履歴から（履歴LLMが）"}.get(condition) or \
            ("現在の推定選好と変更量で" if weighted else "選好が未学習のため変更量が最小になるよう")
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
            early = self._guard(s, rid)
            if early is not None:
                return early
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
            s.pref["dialogue"].append({"turn": len(s.pref["dialogue"]) + 1, "role": "user_feedback",
                                       "text": {"accept": "採用", "reject": "却下"}[decision]})
            if s.pref.get("distance"):         # 通常の採否は距離の証拠にしない（記録だけ）
                DP.record_plain(s.pref["distance"], "plain_" + decision, pid, rid)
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
            "task_id": (s.pref.get("task") or {}).get("task_id"),
            # 学習の関連判定は episode の元の要求（root）の関係で行う。プレビューへの訂正は根拠にしない
            "relation_id": (ep or {}).get("root_relation_id") or p["intent"]["relation_id"],
            "final_relation_id": p["intent"]["relation_id"], "action": p["intent"]["action"],
            "user_relations": copy.deepcopy((ep or {}).get("user_relations") or []),
            "learning_relations": [r["relation_id"] for r in (ep or {}).get("user_relations") or []],
            "temporary": bool((ep or {}).get("temporary")),
            "preview_corrections": list((ep or {}).get("corrections", [])),
            "target_ids": p["changed_object_ids"], "correction_count": len(ep["proposal_ids"]) - 1 if ep else 0,
            "base_scene_revision": x0["scene_revision"], "feature_set_version": self.registry.feature_set_version,
            "features_before": f0["values_by_id"], "features_after": f1["values_by_id"],
            "delta_f": feature_delta(f0, f1),
            "target_geometry": self._target_geometry(x0, new_scene, p["changed_object_ids"]),
            # その時点の根拠（状態つき）を複写して保存し、後で各学習器へ再生できるようにする
            "evidence": copy.deepcopy([e for e in s.pref["evidence"]]),
        }
        audits, task_audits, evaluation_audits, established = {}, {}, {}, set()
        for lid, st in s.pref["learners"].items():
            ls = s.pref["learner_settings"]
            rec, audit, t_audit = step_scoped(make_learner(lid, ls), st, inp, ls)
            st.update(weights=rec["weights"], state=rec["state"], last_audit=audit)
            st["update_count"] += int(audit["updated"])
            audits[lid] = audit
            if t_audit is not None:
                st.update(task_weights=rec["task_weights"], task_state=rec["task_state"], task_last_audit=t_audit)
                st["task_update_count"] = st.get("task_update_count", 0) + int(t_audit["updated"])
                task_audits[lid] = t_audit
            if rec.get("evaluation_audit") is not None:
                ea = rec["evaluation_audit"]
                st.update(evaluation_weights=rec["evaluation_weights"], evaluation_state=rec["evaluation_state"],
                          evaluation_last_audit=ea)
                st["evaluation_update_count"] = st.get("evaluation_update_count", 0) + int(ea["updated"])
                evaluation_audits[lid] = ea
                established = set(ea["established_evaluation_ids"])     # 成立条件は全方式で共通
        for ev in s.pref["evidence"]:
            if ev["evidence_id"] in established:
                for old in s.pref["evidence"]:      # 同じ課題・同じ特徴の新しい評価が古い評価を置き換える
                    if old["scope"] == "current_edit" and old["status"] == "adopted" and old["feature_id"] == ev["feature_id"]:
                        old["status"], old["superseded_by"] = "superseded", ev["evidence_id"]
                ev.update(status="adopted", adopted_task_id=inp["task_id"], adopted_episode_id=inp["episode_id"],
                          adopted_proposal_id=p["proposal_id"], adopted_revision=new_scene["scene_revision"])
        inp["established_evaluation_ids"] = sorted(established)
        s.pref["learning_inputs"].append(inp)
        s.committed = new_scene
        p["status"] = "accepted"
        self._close_episode(s, rid, "accepted")
        s.save()
        active = s.pref["active_learner_id"]
        s.log.emit("scene_committed", rid, s.revision, proposal_id=p["proposal_id"],
                   changed_object_ids=p["changed_object_ids"], episode_id=p["episode_id"])
        s.log.emit("learning_updated", rid, s.revision, proposal_id=p["proposal_id"], active_learner_id=active,
                   learning_input=inp, audits=audits, task_audits=task_audits, evaluation_audits=evaluation_audits,
                   task_id=(s.pref.get("task") or {}).get("task_id"))
        return {"status": "ok", "decision": "accept", "proposal_id": p["proposal_id"], "scene": s.committed,
                "scene_revision": s.revision, "learning_audit": audits[active], "shadow_audits": audits, "task_audits": task_audits,
                "evaluation_audits": evaluation_audits}

    @staticmethod
    def _target_geometry(x0, x1, ids):
        """対象の位置と最寄り樹木までの中心距離（採用前後）。特徴値の増減と距離の遠近は一致しないことがある。"""
        import math
        out = {}
        for oid in ids:
            row = {}
            for tag, sc in (("before", x0), ("after", x1)):
                o = next(o for o in sc["objects"] if o["object_id"] == oid)
                trees = [t for t in sc["objects"] if t["type_id"] == "tree" and t["object_id"] != oid]
                px, pz = o["position_m"]["x"], o["position_m"]["z"]
                row[f"{tag}_xz"] = [round(px, 3), round(pz, 3)]
                row[f"{tag}_nearest_tree_m"] = (round(min(math.hypot(px - t["position_m"]["x"], pz - t["position_m"]["z"])
                                                          for t in trees), 4) if trees else None)
            out[oid] = row
        return out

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
        if is_scoped(s.pref["learner_settings"]):
            st = s.pref["learners"][active]
            lines.insert(0, f"課題 {s.pref['task']['task_id']}  有効な課題方針: {'、'.join(sorted(self.active_task_features(s))) or 'なし'}  "
                         + " ".join(f"{k}: 好み{st['weights'][k]:+.4f}／方針{st['task_weights'][k]:+.4f}"
                                    + (f"／評価{st['evaluation_weights'][k]:+.4f}" if "evaluation_weights" in st else "")
                                    for k in st["weights"]))
        dlines, dq = self._distance_view(s, proposal)
        return {"active_learner_id": active, "selection_condition": s.pref.get("selection_condition", "explicit_state"),
                "distance_lines": dlines, "distance_question_id": (dq or {}).get("question_id", ""),
                "distance_question_text": (dq or {}).get("text", ""),
                "feature_set_version": self.registry.feature_set_version,
                "interpreter_id": self.interpreter.id, "config_version": self.config["config_version"],
                "episode_id": ep["episode_id"] if ep else "", "features": feats, "learners": learners,
                # 候補選択に使う重みは explicit_state 条件のときだけ。他条件では空（重みは比較専用）
                "active_weights": ([{"feature_id": k, "name": self.registry.name(k), "value": v}
                                    for k, v in self.weights(s).items()]
                                   if s.pref.get("selection_condition", "explicit_state") == "explicit_state" else []),
                "evidence": evid, "audit_lines": lines,
                # 課題方針と一般的好みを分けた表示（scope_v3 のときだけ中身がある）
                **self._task_view(s, active)}

    def _distance_view(self, s, proposal=None):
        """研究者表示（距離の証拠・推定・保留中の確認）。利用者表示には推定値を出さない。"""
        st = s.pref.get("distance")
        if not st:
            return [], None
        name = {"too_close": "近すぎる", "too_far": "遠すぎる", "acceptable": "この距離でよい"}
        lines = [f"距離 {st['version']}  課題 {s.pref['task']['task_id']}"]
        for e in st["evidence"]:
            lines.append(f"  {e['evidence_id']} {name[e['feedback_kind']]} {e['target_object_id']}–{e['reference_object_id']} {e['distance_m']:.2f}m "
                         f"範囲={e['scope']['kind']} 系列={e['request_family_id']} 状態={e['status']}")
        qc = DP.question_counts(st)
        lines.append(f"  確認: 新規{qc['new']} 再表示{qc['reshown']} 回答{qc['answered']} 取消{qc['cancelled']} 失効{qc['expired']} 保留{qc['pending']}")
        for row in self._distance_summary(s):
            est = row["estimate"]
            lines.append(f"  推定（{row['reference_id']}、提案方式の一般・課題層）: {est['status']} {est.get('text', '')}")
        if proposal and proposal.get("distance_audit"):
            m = proposal["distance_audit"]["modes"].get(s.pref["selection_condition"]) or proposal["distance_audit"]["modes"]["distance_S"]
            sel = (proposal.get("comparison_selections") or {}).get(s.pref["selection_condition"]) or {}
            lines.append(f"  この提案（{s.pref['selection_condition']}）: 層={m['layer']} 推定={m['estimate']['status']} "
                         f"距離={sel.get('distance_m')} 系列={proposal.get('request_family_id')}（{proposal.get('family_link')}）")
        q = next((x for x in reversed(st["questions"]) if x["status"] == "pending"), None)     # 保留中が複数なら最新（回答は質問IDで対応づく）
        return lines, q

    def _task_view(self, s, active):
        if not is_scoped(s.pref["learner_settings"]):
            return {"task_id": "", "task_policies": [], "general_weights": [], "task_weights": [],
                    "task_evaluations": [], "evaluation_weights": []}
        st = s.pref["learners"][active]
        wl = lambda w: [{"feature_id": k, "name": self.registry.name(k), "value": v} for k, v in w.items()]
        shown = lambda e: (f"{self.registry.name(e['feature_id']) if e['supported_feature'] else e['feature_id']}"
                           f"{'+' if e['polarity'] > 0 else '-'}「{e['source_span']}」")
        return {"task_id": s.pref["task"]["task_id"],
                "task_policies": [shown(e) for e in s.pref["evidence"] if e["scope"] == "task_policy" and e["status"] == "active"],
                "task_evaluations": [shown(e) for e in s.pref["evidence"]
                                     if e["scope"] == "current_edit" and e["status"] == "adopted"],
                "general_weights": wl(st["weights"]), "task_weights": wl(st["task_weights"]),
                "evaluation_weights": wl(st.get("evaluation_weights") or {k: 0.0 for k in st["weights"]})}
