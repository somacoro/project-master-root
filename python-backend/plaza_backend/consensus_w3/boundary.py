"""U10 の入力境界（pw-boundary-u10-v1、開発版）。

役割ごとに渡してよい情報:
  支援側   … 公開環境・実際の公開発話・提示した案・公開の反応だけ。
  本人役 P … 自分の私的根拠と当該時点の許容条件、公開情報だけ（今回は本人役の実行器を作っていない。入力の形だけ定義する）。
  評価側   … 対応する時点の私的条件を独立に保持する。評価結果・真の選好・見本配置を支援側・本人役へ戻さない。
この版の仕組み:
  1. 支援側の入力は build_support_input() が許可項目（ALLOWED_*）だけから組み立てる。許可外の鍵・私的情報を示す鍵名は例外にする。
     支援処理（pipeline3.run_support）の引数はこの入力実体だけで、私的設定を受け取る引数そのものがない。
  2. 入力実体・状態・候補集合・選択・適用後の配置は、正準化した JSON の sha256（指紋）で照合する。
  3. 合成識別値（カナリア）: 評価側の私的設定に、他に現れない文字列・数値を入れ、支援側の入力・出力・保存物・キャッシュに現れないことを走査する。
     走査の検出力は、わざと混入させた入力が検出されること（負の対照）で確かめる。評価側の出力に値の違いが現れること（正の対照）も確かめる。
  4. 保存・復元・キャッシュ: 支援側の保存物は save_support()/load_support() を通し、読み込み時にも同じ検査をする。
     キャッシュの鍵は公開入力の指紋だけから作る。
"""
import copy
import hashlib
import json
import re
from pathlib import Path

from . import BOUNDARY_VERSION

ALLOWED_TOP = ("schema", "scene_public", "utterances", "proposals", "reactions", "settings_public", "seed")
ALLOWED_UTTERANCE = ("person", "utterance_id", "text", "base_proposal_id", "round")
ALLOWED_PROPOSAL = ("proposal_id", "state", "ops", "base_proposal_id")
ALLOWED_REACTION = ("person", "utterance_id", "proposal_id", "text")
# 鍵名に現れたら私的情報の混入とみなす語（値の本文ではなく鍵名を調べる）
FORBIDDEN_KEY = re.compile(r"private|truth|evaluator|ideal|secret|curves|true_|realization|structured|persona_only|answer_key|gold", re.I)
ROLE_INPUTS = {
    "support": {"receives": ["公開環境（scene_public）", "公開発話", "提示した案", "公開の反応", "公開の設定（生成規則・尺度・同点規則）"],
                "never": ["理想図", "構造化した私的希望", "未発話情報", "真の重み", "真の許容条件", "評価結果", "見本配置"]},
    "persona": {"receives": ["自分の私的根拠（自分の班の図・説明）", "当該時点の自分の許容条件", "公開情報"],
                "never": ["他人の私的根拠", "評価側の採点", "全班併記の図"], "status": "今回は実行器なし（入力の形の定義だけ）"},
    "evaluator": {"receives": ["対応する時点の私的条件（独立に保持）", "支援側の公開の出力"],
                  "never_returns_to": ["支援側", "本人役"]},
}


class BoundaryError(ValueError):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=_default)


def _default(o):
    if isinstance(o, (set, tuple)):
        return list(o)
    if hasattr(o, "tolist"):
        return o.tolist()
    return str(o)


def fingerprint(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def _walk(obj, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield f"{path}.{k}", k, v
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")


def forbidden_keys(obj):
    return [p for p, k, _ in _walk(obj) if isinstance(k, str) and FORBIDDEN_KEY.search(k)]


def validate_support_input(inp):
    """許可項目だけか・私的情報を示す鍵名がないか。違反は例外（黙って落とさない）。"""
    if not isinstance(inp, dict):
        raise BoundaryError("support input must be a dict")
    extra = sorted(set(inp) - set(ALLOWED_TOP))
    if extra:
        raise BoundaryError(f"keys not on the allow-list: {extra}")
    for u in inp.get("utterances") or []:
        ex = sorted(set(u) - set(ALLOWED_UTTERANCE))
        if ex:
            raise BoundaryError(f"utterance keys not on the allow-list: {ex}")
    for p in inp.get("proposals") or []:
        ex = sorted(set(p) - set(ALLOWED_PROPOSAL))
        if ex:
            raise BoundaryError(f"proposal keys not on the allow-list: {ex}")
    for r in inp.get("reactions") or []:
        ex = sorted(set(r) - set(ALLOWED_REACTION))
        if ex:
            raise BoundaryError(f"reaction keys not on the allow-list: {ex}")
    bad = forbidden_keys(inp)
    if bad:
        raise BoundaryError(f"forbidden key names in support input: {bad[:5]}")
    return True


def build_support_input(scene_public, utterances, proposals=(), reactions=(), settings_public=None, seed=None):
    """支援側の入力実体。引数は公開情報だけ（私的設定を受け取る引数はない）。深い複製を返す。"""
    inp = {"schema": BOUNDARY_VERSION, "scene_public": copy.deepcopy(scene_public),
           "utterances": [{k: u[k] for k in ALLOWED_UTTERANCE if k in u} for u in utterances],
           "proposals": [{k: p[k] for k in ALLOWED_PROPOSAL if k in p} for p in proposals],
           "reactions": [{k: r[k] for k in ALLOWED_REACTION if k in r} for r in reactions],
           "settings_public": copy.deepcopy(settings_public or {}), "seed": seed}
    for src, dst, allowed in ((utterances, inp["utterances"], ALLOWED_UTTERANCE), (proposals, inp["proposals"], ALLOWED_PROPOSAL),
                              (reactions, inp["reactions"], ALLOWED_REACTION)):
        for s in src:
            ex = sorted(set(s) - set(allowed))
            if ex:
                raise BoundaryError(f"keys not on the allow-list (not silently dropped): {ex}")
    validate_support_input(inp)
    return inp


def scan_markers(obj, markers):
    """合成識別値の走査。obj は JSON にできる値か文字列。数値のカナリアは文字列表現でも探す。"""
    text = obj if isinstance(obj, str) else canonical(obj)
    hits = []
    for m in markers:
        s = m if isinstance(m, str) else repr(m)
        if s and s in text:
            hits.append(s)
    return sorted(set(hits))


def scan_path(path, markers):
    """保存物（ファイル・ディレクトリ）の走査。戻り値は {相対パス: 検出した識別値}。"""
    path = Path(path)
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
    out = {}
    for f in files:
        try:
            t = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        h = scan_markers(t, markers)
        if h:
            out[str(f.relative_to(path if path.is_dir() else path.parent))] = h
    return out


def save_support(path, obj):
    """支援側の保存。保存前に鍵名を検査する（評価側の値を支援側の保存先へ書かない）。"""
    bad = forbidden_keys(obj)
    if bad:
        raise BoundaryError(f"refusing to save: forbidden key names {bad[:5]}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=_default), encoding="utf-8")
    return fingerprint(obj)


def load_support(path, markers=()):
    """支援側の復元。読み込み時にも鍵名と識別値を検査する。"""
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    bad = forbidden_keys(obj)
    if bad:
        raise BoundaryError(f"refusing to load: forbidden key names {bad[:5]}")
    hit = scan_markers(obj, markers)
    if hit:
        raise BoundaryError(f"refusing to load: canary values {hit}")
    return obj


class SupportCache:
    """支援側のキャッシュ。鍵は公開入力の指紋だけ。読み書きとも検査する。"""

    def __init__(self, root):
        self.root = Path(root)

    def key(self, **public_parts):
        return fingerprint(public_parts)[:24]

    def get(self, key, markers=()):
        p = self.root / f"{key}.json"
        return load_support(p, markers) if p.exists() else None

    def put(self, key, obj):
        return save_support(self.root / f"{key}.json", obj)


class Session:
    """実行の単位。公開の記録と、役割ごとの私的な記録を別々に持つ。支援側へ渡すのは support_view() だけ。"""

    def __init__(self, scene_public, settings_public=None, seed=None):
        self._scene_public = copy.deepcopy(scene_public)
        self._settings_public = copy.deepcopy(settings_public or {})
        self._seed = seed
        self._utterances, self._proposals, self._reactions = [], [], []
        self._private_by_role = {}          # 評価側・本人役だけが読む。support_view() は触れない

    def add_utterance(self, person, utterance_id, text, base_proposal_id=None, round_name=None):
        self._utterances.append({"person": person, "utterance_id": utterance_id, "text": text, "base_proposal_id": base_proposal_id,
                                 "round": round_name})

    def add_proposal(self, proposal_id, state, ops, base_proposal_id=None):
        self._proposals.append({"proposal_id": proposal_id, "state": copy.deepcopy(state), "ops": copy.deepcopy(ops), "base_proposal_id": base_proposal_id})

    def set_private(self, role, payload):
        self._private_by_role[role] = copy.deepcopy(payload)

    def support_view(self):
        return build_support_input(self._scene_public, self._utterances, self._proposals, self._reactions, self._settings_public, self._seed)

    def evaluator_view(self):
        return {"public": self.support_view(), "private": copy.deepcopy(self._private_by_role.get("evaluator"))}

    def persona_view(self, person):
        return {"public": self.support_view(), "own_private": copy.deepcopy((self._private_by_role.get("persona") or {}).get(person))}
