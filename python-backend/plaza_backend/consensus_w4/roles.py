"""役割別の入力（pw-roles-u10-v2、開発版）。U10 の条件は変えない。v3 の boundary（支援側の入力実体）を使い、次を足す。

支援側 … 公開環境・公開発話・提示した案・公開の反応・公開の設定＋「確定済みイベント」（公開発話の解釈。私的情報ではない）。
          理想図・未発話の希望・真の重み・許容条件を受け取る項目はない。
本人役 … 自分の私的根拠（自分の班の説明・自分の図への参照）・当該時点の自分の条件・公開情報（公開環境の説明・公開発話・提示された案の
          公開の配置と公開の数量）。次は渡さない: 方式名・重み更新の方式・実効重み・候補の数と順位・推定効用・同点規則・抽出イベント・
          評価側の採点・他人の私的根拠。build_persona_input() は支援側の設定（settings_public）を引数に取らない（渡す経路がない）。
          v3 の Session.persona_view は support_view 全体（方式の設定・手入力イベントを含む）を本人役に渡す形だった。v4 では使わない。
評価側 … 対応する時点の私的条件と、支援側の公開の出力。評価結果を支援側・本人役へ戻さない。
検査: 許可リスト（鍵名）＋禁止鍵名の走査＋識別値（合成の文字列・数値）の走査。保存・復元も同じ検査を通す。
送信: このモジュールは送信しない。build_persona_request() は「送るとしたらこの本文」を組み立てるだけ（無送信確認用）。
"""
import base64
import copy
import json
import re
from pathlib import Path

from ..consensus_w import scene_w as SW
from ..consensus_w3 import boundary as B
from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene
from . import ROLES_VERSION

ALLOWED_TOP4 = B.ALLOWED_TOP + ("confirmed_events",)
ALLOWED_EVENTLOG = ("version", "utterances", "events")
ALLOWED_EVENT_ROW = ("event_id", "utterance_id", "person", "base_proposal_id", "seq", "source", "extractor_version", "records_version", "event", "event_sha")
PERSONA_TOP = ("schema", "role", "person", "turn", "own_private", "public")
PERSONA_OWN = ("description", "conditions_now", "figure_refs", "source_note")
PERSONA_PUBLIC = ("scene", "utterances", "proposals", "current_proposal_id")
PERSONA_UTT = ("person", "utterance_id", "text", "round", "base_proposal_id")
PERSONA_PROP = ("proposal_id", "base_proposal_id", "changes_text", "public_quantities", "layout", "figure_ref")
PERSONA_SCENE = ("site", "regions", "objects_initial", "edit_rules_text")
# 本人役の入力の鍵名に現れたら、内部設定・評価側・他人の情報の混入とみなす語
PERSONA_FORBIDDEN_KEY = re.compile(r"method|(^|_)modes?($|_)|weight|rank|score|posterior|hypoth|evaluator|truth|candidate|tie_rule|(^|_)ties($|_)|setting|manual|extract|"
                                   r"event_id|event_log|(^|_)events$|utility|curves|gold|answer|other_private|structured|realization|U_by|selection|(^|_)norm($|_)|slots|"
                                   r"confirmed|budget|(^|_)seed($|_)", re.I)
ITEM_JA = {"lawn_area": "芝生の広さ（最大のまとまり, m²）", "event_area": "イベントに使えるまとまった空き（m²）", "seats": "座席数", "rest_seats": "木の近くの座席数",
           "bench_count": "ベンチの台数"}


class RoleBoundaryError(B.BoundaryError):
    pass


# ------------------------------------------------------------------ 支援側
def validate_support_input4(inp):
    if not isinstance(inp, dict):
        raise RoleBoundaryError("support input must be a dict")
    extra = sorted(set(inp) - set(ALLOWED_TOP4))
    if extra:
        raise RoleBoundaryError(f"keys not on the allow-list: {extra}")
    B.validate_support_input({k: v for k, v in inp.items() if k != "confirmed_events"})
    ce = inp.get("confirmed_events")
    if ce:
        ex = sorted(set(ce) - set(ALLOWED_EVENTLOG))
        if ex:
            raise RoleBoundaryError(f"event-log keys not on the allow-list: {ex}")
        for r in ce.get("events") or []:
            ex = sorted(set(r) - set(ALLOWED_EVENT_ROW))
            if ex:
                raise RoleBoundaryError(f"event-row keys not on the allow-list: {ex}")
        bad = B.forbidden_keys(ce)
        if bad:
            raise RoleBoundaryError(f"forbidden key names in confirmed events: {bad[:5]}")
    return True


def build_support_input4(scene_public, utterances, proposals=(), reactions=(), settings_public=None, seed=None, confirmed_events=None):
    inp = B.build_support_input(scene_public, utterances, proposals, reactions, settings_public, seed)
    if confirmed_events:
        inp["confirmed_events"] = copy.deepcopy(confirmed_events)
    validate_support_input4(inp)
    return inp


# ------------------------------------------------------------------ 本人役に見せる公開情報
def public_scene_for_persona(spec):
    """公開環境の説明（本人役用）。尺度・置き場・候補生成の設定は入れない。"""
    site = {k: copy.deepcopy(spec["site"][k]) for k in ("width_m", "depth_m", "axes", "shape", "landmarks", "entries") if k in spec["site"]}
    perm = spec.get("edit_permission", {})
    can = [t for t, v in perm.get("types", {}).items() if v.get("add") or v.get("move") or v.get("remove")]
    fixed = [t for t, v in perm.get("types", {}).items() if not (v.get("add") or v.get("move") or v.get("remove"))]
    rules = f"追加・移動・撤去できる物体: {can}。動かせない物体: {fixed}。芝生は用意された形から選んで変える。"
    return {"site": site,
            "regions": [{"id": r["id"], "use": r.get("use"), "labels": list(r.get("labels") or []), "shape_now": r.get("variant")} for r in spec["initial"]["regions"]],
            "objects_initial": [{"id": o["id"], "type": o["type"], "x": o["x"], "z": o["z"]} for o in spec["initial"]["objects"]],
            "edit_rules_text": rules}


def _ops_ja(ops):
    t = []
    for o in ops or []:
        if o["op"] == "set_region_variant":
            t.append(f"領域 {o['id']} の形を {o['variant']} に変更")
        elif o["op"] == "add_object":
            t.append(f"{o.get('type', 'bench')} {o['id']} を (x={o.get('x')}, z={o.get('z')}) に追加")
        elif o["op"] == "remove_object":
            t.append(f"{o['id']} を撤去")
        elif o["op"] == "move_object":
            t.append(f"{o['id']} を (x={o.get('x')}, z={o.get('z')}) へ移動")
    return "、".join(t) or "変更なし"


def describe_proposals(scene_public, proposals, norm=None, figure_refs=None):
    """提示した案の公開の説明（本人役用）。公開の配置と、配置から数えた公開の数量だけ（効用・順位・重みは入れない）。"""
    scene = EnvScene(scene_public)
    ev = S3.Evaluator3(scene, norm or scene.normalization())
    out = []
    for p in proposals:
        st = SW.State.from_json(p["state"])
        f = scene.features(st)
        f.pop("_masks", None)
        c = {"cand_id": p["proposal_id"], "state": st.to_json(), "features": f}
        by_area = {}
        for lab, sc in ev.rv.scopes.items():
            if sc.get("unresolved") or lab in ("外周", "中央通路"):
                continue
            g = {"kind": "geographic", "label": lab}
            by_area[lab] = {"座席数": ev.value(c, "seats", g), "木の近くの座席数": ev.value(c, "rest_seats", g), "ベンチの台数": ev.value(c, "bench_count", g)}
        out.append({"proposal_id": p["proposal_id"], "base_proposal_id": p.get("base_proposal_id"), "changes_text": _ops_ja(p.get("ops")),
                    "public_quantities": {"全体": {ITEM_JA[k]: f[k] for k in ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")}, "範囲別": by_area},
                    "layout": {"benches": [{"id": o["id"], "x": o["x"], "z": o["z"]} for o in st.to_json()["objects"] if o["type"] == "bench"],
                               "regions": [{"id": r["id"], "use": r.get("use"), "shape_now": r.get("variant")} for r in st.to_json()["regions"]]},
                    "figure_ref": (figure_refs or {}).get(p["proposal_id"])})
    return out


# ------------------------------------------------------------------ 本人役の入力
def persona_forbidden_keys(obj):
    return [p for p, k, _ in B._walk(obj) if isinstance(k, str) and PERSONA_FORBIDDEN_KEY.search(k)]


def validate_persona_input(pi):
    if not isinstance(pi, dict):
        raise RoleBoundaryError("persona input must be a dict")
    for name, obj, allowed in (("top", pi, PERSONA_TOP), ("own_private", pi.get("own_private") or {}, PERSONA_OWN), ("public", pi.get("public") or {}, PERSONA_PUBLIC),
                               ("scene", (pi.get("public") or {}).get("scene") or {}, PERSONA_SCENE)):
        ex = sorted(set(obj) - set(allowed))
        if ex:
            raise RoleBoundaryError(f"persona input: {name} keys not on the allow-list: {ex}")
    for u in pi["public"].get("utterances") or []:
        ex = sorted(set(u) - set(PERSONA_UTT))
        if ex:
            raise RoleBoundaryError(f"persona input: utterance keys not on the allow-list: {ex}")
    for p in pi["public"].get("proposals") or []:
        ex = sorted(set(p) - set(PERSONA_PROP))
        if ex:
            raise RoleBoundaryError(f"persona input: proposal keys not on the allow-list: {ex}")
    bad = persona_forbidden_keys(pi)
    if bad:
        raise RoleBoundaryError(f"persona input: forbidden key names {bad[:5]}")
    if pi.get("role") != "persona" or not pi.get("person"):
        raise RoleBoundaryError("persona input: role/person missing")
    return True


def build_persona_input(person, own_private, scene_for_persona, utterances, proposal_descriptions, current_proposal_id=None, turn=None):
    """本人役の入力。引数に支援側の設定・記録・選択結果がない（渡す経路がない）。"""
    for src, allowed, name in ((own_private, PERSONA_OWN, "own_private"),):
        ex = sorted(set(src) - set(allowed))
        if ex:
            raise RoleBoundaryError(f"{name}: keys not on the allow-list (not silently dropped): {ex}")
    for u in utterances:
        ex = sorted(set(u) - set(PERSONA_UTT) - {"round"})
        if ex:
            raise RoleBoundaryError(f"utterance keys not on the allow-list (not silently dropped): {ex}")
    pi = {"schema": ROLES_VERSION, "role": "persona", "person": person, "turn": turn, "own_private": copy.deepcopy(own_private),
          "public": {"scene": copy.deepcopy(scene_for_persona), "utterances": [{k: u[k] for k in PERSONA_UTT if k in u} for u in utterances],
                     "proposals": copy.deepcopy(list(proposal_descriptions)), "current_proposal_id": current_proposal_id}}
    validate_persona_input(pi)
    return pi


def save_persona(path, pi, other_markers=()):
    """本人役の入力の保存。保存前に許可リスト・禁止鍵名・他人や内部設定の識別値を検査する。"""
    validate_persona_input(pi)
    hit = B.scan_markers(pi, other_markers)
    if hit:
        raise RoleBoundaryError(f"refusing to save persona input: markers of others/internal settings {hit}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(pi, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")
    return B.fingerprint(pi)


def load_persona(path, other_markers=()):
    pi = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_persona_input(pi)
    hit = B.scan_markers(pi, other_markers)
    if hit:
        raise RoleBoundaryError(f"refusing to load persona input: markers of others/internal settings {hit}")
    return pi


# ------------------------------------------------------------------ 実行の単位
class Session4:
    """公開の記録と、役割ごとの私的な記録を別々に持つ。本人役の入力は公開の記録と本人の私的な記録だけから作る。"""

    def __init__(self, scene_public, settings_public=None, seed=None):
        self._scene_public = copy.deepcopy(scene_public)
        self._settings_public = copy.deepcopy(settings_public or {})      # 支援側だけ
        self._seed = seed
        self._utterances, self._proposals = [], []
        self._confirmed = None                                            # 支援側だけ（公開発話の解釈）
        self._private = {"persona": {}, "evaluator": None}

    def add_utterance(self, person, utterance_id, text, base_proposal_id=None, round_name=None):
        self._utterances.append({"person": person, "utterance_id": utterance_id, "text": text, "base_proposal_id": base_proposal_id, "round": round_name})

    def add_proposal(self, proposal_id, state, ops, base_proposal_id=None):
        self._proposals.append({"proposal_id": proposal_id, "state": copy.deepcopy(state), "ops": copy.deepcopy(ops), "base_proposal_id": base_proposal_id})

    def set_confirmed_events(self, log_json):
        self._confirmed = copy.deepcopy(log_json)

    def set_persona_private(self, person, payload):
        self._private["persona"][person] = copy.deepcopy(payload)

    def set_evaluator_private(self, payload):
        self._private["evaluator"] = copy.deepcopy(payload)

    def support_view(self):
        return build_support_input4(self._scene_public, self._utterances, self._proposals, (), self._settings_public, self._seed, self._confirmed)

    def persona_view(self, person, turn=None, figure_refs=None):
        own = self._private["persona"].get(person)
        if own is None:
            raise RoleBoundaryError(f"no private basis registered for {person}")
        cur = self._proposals[-1]["proposal_id"] if self._proposals else None
        return build_persona_input(person, own, public_scene_for_persona(self._scene_public), self._utterances,
                                   describe_proposals(self._scene_public, self._proposals, self._settings_public.get("norm"), figure_refs), cur, turn)

    def evaluator_view(self):
        return {"public": self.support_view(), "private": copy.deepcopy(self._private["evaluator"])}


# ------------------------------------------------------------------ 無送信の要求本文
def build_persona_request(pi, system_prompt, images=(), model=None, max_completion_tokens=1000, detail="high"):
    """本人役へ「送るとしたらこの本文」（Chat Completions の形。consensus_b.images_b.build_chat_request_mm と同じ部品の並び）。送信しない。
    images: [{"label", "path" または "bytes", "class"}]。"""
    parts = [{"type": "text", "text": B.canonical(pi)}]
    meta = []
    for k, a in enumerate(images, 1):
        b = a.get("bytes") if a.get("bytes") is not None else Path(a["path"]).read_bytes()
        parts.append({"type": "text", "text": f"[画像{k}] {a['label']}"})
        parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode("ascii"), "detail": detail}})
        meta.append({"n": k, "label": a["label"], "class": a.get("class"), "bytes": len(b), "base64_chars": 4 * ((len(b) + 2) // 3), "path": str(a.get("path")) if a.get("path") else None})
    req = {"model": model, "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": parts}],
           "max_completion_tokens": max_completion_tokens, "response_format": {"type": "json_object"}}
    return req, meta


def redact_request(req):
    """保存用の写し（画像の data URL を省く）。"""
    r = copy.deepcopy(req)
    for p in r["messages"][1]["content"]:
        if p.get("type") == "image_url":
            p["image_url"]["url"] = "data:image/png;base64,<omitted>"
    return r
