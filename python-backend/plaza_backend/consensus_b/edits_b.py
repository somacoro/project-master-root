"""ベンチの追加・削除の開発版（edit-dev-v0、v2.5-dev、2026-12-08）。開発専用・未採用。段階Aの凍結版（consensus_pub）は変更しない。

段階Aの経路は「物体の集合は公開初期配置のまま」を前提にしている（validate_g_output は初期の ID 集合との完全一致を要求し、
解釈の検証・記録の参照・生成器の変数はどれも initial_layout から作る）。ここではその前提を、両方式（FH・RG）に同じ形で外す:

  編集権限（scene_public["edit"]["permission"]）… 公開。追加・削除できる種類、台数の上下限、1案あたりの追加・削除の上限、
      新しい ID の規則（種類#番号、番号は発行済みの最大より大きい。削除済み ID は再利用しない）、固定物（木）は対象外。
  編集の状態（scene_public["edit"]["state"]）… 公開。現在の公開配置（直前の有効な案。初回は初期配置）、発行済み ID、削除済み ID。
      参照できる物体 ＝ 現在の公開配置の物体（＋固定物）。案が出るたびに更新する。
  共通の検証 validate_g_output_edit … FH の偽応答も RG の生成結果も同じ関数で検証する（片方だけの例外を足さない）。
      既存の幾何検証（spatial.reconstruct.geometry_violations: 敷地・重なり）は無効化しない。
  開発用の記録（台数の希望・中央を空ける希望）… 凍結版のスキーマに無い意味。I の偽応答（台本）から入り、凍結版の記録とは
      別の表に置く。凍結版の操作は凍結版の検証・記録の経路をそのまま通る。
  削除された物体を参照する記録 … 状態は変えない（本人の撤回でも充足でもない）。生成器の入力・充足表では「対象が削除された
      （未評価）」として別に示し、生成器の選択では未充足（d=1）として数える（削除で不満が消えることを防ぐ）。
  RG の生成器（EditAwareNumericGenerator）… 編集なし・追加1・削除1（各候補）の在庫を列挙し、それぞれ compromise-v1 の数値探索
      （generator_pub.numeric_generate、変更なし）で配置を作り、暫定の辞書式キーで1つを選ぶ。どの編集・対象・位置を選んだかは
      生成器の選択として記録する。
  固定在庫の「不足による不能」… 追加が許される種類では、1案で許される追加まで含めた台数で判定する（凍結版の precheck は
      候補の在庫ごとにだけ使う）。
"""
import copy
import math
import re


from ..consensus import compromise as V1
from ..consensus.assign import match_hungarian
from ..consensus.model import SharedScene
from ..consensus_pub import generator_pub as GP
from ..consensus_pub import roles as ROLES
from ..consensus_pub.boundary import build_public_context
from ..consensus_pub.session_pub import PublicSession
from ..consensus_pub.llm_io import BudgetStop
from ..spatial.reconstruct import geometry_violations
from . import EDIT_DEV_VERSION

ID_RX = re.compile(r"^([a-z]+)#(\d+)$")
DEV_OPS = ("dev_count_wish", "dev_clear_zone")

EDIT_PERMISSION_DEV = {
    "permission_version": "edit-permission-dev-v0",
    "types": {"bench": {"add": True, "remove": True, "min_count": 1, "max_count": 5}},
    "per_proposal": {"max_adds": 1, "max_removes": 1},
    "fixed_objects": "公開の固定物（木）は追加・削除・移動しない。在庫で count=1・ids を持つ名前付きの可動物は削除しない",
    "id_rule": "追加する物体の ID は『種類#番号』。番号はその種類でこれまでに発行した最大より大きい。削除済みの ID は再利用しない",
    "edits_field": "案は edits={added:[{id,type}], removed:[id]} を付けてよい。付ける場合は直前の公開配置との差と一致すること"
                   "（付けなければ差から作る）",
    "reference_rule": "参照できる可動物は現在の公開配置（直前の有効な案。初回は初期配置）にある物体だけ",
}

SELECTION_DEV = {
    "selection_version": "edit-selection-dev-v0",
    "candidates": "編集なし、許される種類ごとに追加1、削除してよい各物体の削除1（1案あたりの上限内・台数の上下限内）",
    "solver": "各候補の在庫で generator_pub.numeric_generate（compromise-v1、変更なし）を同じ設定で実行",
    "key": "(幾何違反, 不可条件の違反, F' を 1e-6 で丸めた値, 編集の数, 候補の順)",
    "F_prime": "人物ごとの D'_p = (Σω·D_p + Σ追加の d) / (Σω + 追加の件数)。追加の d: 台数の希望は (不足台数＋超過台数)^2、"
               "対象が削除された記録は 1。F' = mean_p D'_p + smoothmax_p D'_p（compromise-v1 と同じ τ）",
    "new_object_seed": "追加する物体の初期位置は、0.5m 格子のうち既存の物体（固定物を含む）の中心から最も遠い点、向き 0°（生成器の規則）",
    "clear_zone": "中央を空ける希望は、現在の候補の在庫の該当種類の各物体について『点からの中心距離 ≥ 半径』を構成要素とする1件の希望へ"
                  "展開して数値探索へ渡す（物体の外形ではなく中心で近似）",
    "status": "暫定・未採用（段階Bの規則としては相談・承認の後に決める）",
}


# ------------------------------------------------------------------ 公開の編集状態
def named_ids(spec):
    out = set()
    for inv in spec["movable_inventory"]:
        if inv.get("ids") and inv["count"] == 1:
            out.update(inv["ids"])
    return out


def _max_issued(ids):
    mx = {}
    for i in ids:
        m = ID_RX.match(i)
        if m:
            mx[m.group(1)] = max(mx.get(m.group(1), 0), int(m.group(2)))
    return mx


def initial_edit_state(initial_layout):
    ids = sorted(o["id"] for o in initial_layout)
    return {"state_version": EDIT_DEV_VERSION, "current_layout": copy.deepcopy(sorted(initial_layout, key=lambda o: o["id"])),
            "current_from": "initial", "issued_ids": ids, "retired_ids": [], "max_issued": _max_issued(ids)}


def next_state(state, layout, proposal_id, edits):
    s = copy.deepcopy(state)
    s["current_layout"] = copy.deepcopy(layout)
    s["current_from"] = proposal_id
    s["issued_ids"] = sorted(set(s["issued_ids"]) | {a["id"] for a in edits["added"]})
    s["retired_ids"] = sorted(set(s["retired_ids"]) | set(edits["removed"]))
    s["max_issued"] = _max_issued(s["issued_ids"])
    return s


def counts_of(layout):
    c = {}
    for o in layout:
        c[o["type"]] = c.get(o["type"], 0) + 1
    return c


def reference_scene_public(scene_public):
    """参照の検証に使う形: initial_layout を現在の公開配置へ置き換えた写し（凍結版の文脈作成・記録の検証をそのまま使うため）。"""
    sp = copy.deepcopy(scene_public)
    sp["initial_layout"] = copy.deepcopy(scene_public["edit"]["state"]["current_layout"])
    return sp


# ------------------------------------------------------------------ 共通の検証（FH・RG の両方）
def validate_g_output_edit(out, g_input):
    """戻り値: (検証後の出力, 問題の list)。凍結版 validate_g_output の『初期 ID 集合と完全一致』を、公開の編集権限・状態に対する
    検証へ置き換える。幾何は凍結版と同じ geometry_violations。"""
    probs = []
    if not isinstance(out, dict) or out.get("status") not in GP.STATUSES:
        return {"status": "invalid_output", "layout": None}, ["status"]
    if out["status"] != "proposed":
        return dict(out, layout=None), probs
    sp = g_input["scene_public"]
    spec, perm, st = sp["spec"], sp["edit"]["permission"], sp["edit"]["state"]
    base = {o["id"]: o["type"] for o in st["current_layout"]}
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    named = named_ids(spec)
    lay = out.get("layout")
    if not isinstance(lay, list):
        return dict(out, status="invalid_output", layout=None), ["layout_not_list"]
    got, clean, added = set(), [], []
    for o in lay:
        if not isinstance(o, dict) or not isinstance(o.get("id"), str) or o["id"] in got:
            probs.append(f"bad or duplicate id {o.get('id') if isinstance(o, dict) else o}")
            continue
        oid = o["id"]
        if oid in anchors:
            probs.append(f"fixed object in layout {oid}")
            continue
        if oid in base:
            typ = base[oid]
            if o.get("type") not in (None, typ):
                probs.append(f"type changed {oid}: {typ}->{o.get('type')}")
                continue
        else:
            m = ID_RX.match(oid)
            if not m:
                probs.append(f"bad new id {oid}")
                continue
            typ = m.group(1)
            if typ not in spec["types"] or typ == "tree":
                probs.append(f"unknown or fixed type in new id {oid}")
                continue
            if o.get("type") not in (None, typ):
                probs.append(f"new id {oid} does not match type {o.get('type')}")
                continue
            if oid in st["retired_ids"]:
                probs.append(f"reused retired id {oid}")
                continue
            if oid in st["issued_ids"] or int(m.group(2)) <= st["max_issued"].get(typ, 0):
                probs.append(f"new id {oid} not above issued max {typ}#{st['max_issued'].get(typ, 0)}")
                continue
            if not (perm["types"].get(typ) or {}).get("add"):
                probs.append(f"adding {typ} not permitted")
                continue
            added.append({"id": oid, "type": typ})
        try:
            x, z, y = float(o["x"]), float(o["z"]), float(o["yaw_deg"]) % 360.0
        except (KeyError, TypeError, ValueError):
            probs.append(f"non-numeric pose {oid}")
            continue
        if not all(map(math.isfinite, (x, z, y))):
            probs.append(f"non-finite pose {oid}")
            continue
        got.add(oid)
        clean.append({"id": oid, "type": typ, "x": x, "z": z, "yaw_deg": y})
    removed = sorted(set(base) - got)
    for r in removed:
        if r in named:
            probs.append(f"removing named object {r} not permitted")
        elif not (perm["types"].get(base[r]) or {}).get("remove"):
            probs.append(f"removing {base[r]} not permitted ({r})")
    pp = perm["per_proposal"]
    if len(added) > pp["max_adds"]:
        probs.append(f"too many additions {len(added)} > {pp['max_adds']}")
    if len(removed) > pp["max_removes"]:
        probs.append(f"too many removals {len(removed)} > {pp['max_removes']}")
    cnt = counts_of(clean)
    for t, rule in perm["types"].items():
        n = cnt.get(t, 0)
        if not rule["min_count"] <= n <= rule["max_count"]:
            probs.append(f"count of {t} {n} outside [{rule['min_count']},{rule['max_count']}]")
    decl = out.get("edits")
    if decl is not None:
        try:
            da = sorted(a["id"] for a in decl.get("added") or [])
            dr = sorted(decl.get("removed") or [])
        except (AttributeError, KeyError, TypeError):
            da, dr = None, None
        if da != sorted(a["id"] for a in added) or dr != removed:
            probs.append(f"declared edits {decl} do not match the layout difference (added {[a['id'] for a in added]}, removed {removed})")
    if probs:
        return dict(out, status="invalid_output", layout=None, edit_problems=probs), probs
    clean.sort(key=lambda o: o["id"])
    scene = SharedScene(spec, clean)
    gv = geometry_violations(GP._objs(clean, scene), spec)
    edits = {"added": added, "removed": removed}
    if gv:
        return dict(out, status="geometry_violation", layout=None, geometry_violations=gv, rejected_layout=clean, edits=edits), \
            [f"geometry: {len(gv)}"]
    return dict(out, layout=clean, geometry_violations=[], edits=edits), probs


# ------------------------------------------------------------------ 開発用の記録（台数・中央を空ける）
def validate_dev_op(op, speaker, scene_public):
    """戻り値: (正規化した操作 or None, 問題)。"""
    if not isinstance(op, dict) or op.get("op") not in DEV_OPS:
        return None, "not a dev op"
    if op.get("actor") not in (None, speaker):
        return None, "actor_is_not_the_speaker"
    pl = op.get("payload")
    if not isinstance(pl, dict):
        return None, "payload_not_object"
    spec = scene_public["spec"]
    types = scene_public["edit"]["permission"]["types"]
    if op["op"] == "dev_count_wish":
        t = pl.get("type")
        if t not in types:
            return None, f"type {t} not editable"
        lo, hi = pl.get("min"), pl.get("max")
        for v in (lo, hi):
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
                return None, "min/max must be non-negative integers or null"
        if lo is None and hi is None:
            return None, "min or max required"
        if lo is not None and hi is not None and lo > hi:
            return None, "min > max"
        return {"op": op["op"], "actor": speaker, "payload": {"type": t, "min": lo, "max": hi}}, None
    pts = {p["id"]: p for p in spec["public_points"]}
    pid, r = pl.get("point"), pl.get("radius_m")
    if pid not in pts:
        return None, f"unknown public point {pid}"
    if not isinstance(r, (int, float)) or isinstance(r, bool) or not 0 < float(r) <= 10:
        return None, "radius_m must be in (0, 10]"
    tl = pl.get("types") or sorted(types)
    if not isinstance(tl, list) or any(t not in spec["types"] or t == "tree" for t in tl):
        return None, "types must be movable types"
    return {"op": op["op"], "actor": speaker, "payload": {"point": pid, "x": pts[pid]["x"], "z": pts[pid]["z"],
                                                         "radius_m": float(r), "types": sorted(tl)}}, None


class DevEditTable:
    """開発用の記録の表（公開発話由来。凍結版の記録とは別）。撤回の操作はこの開発版に無い（物体の削除では状態を変えない）。"""

    def __init__(self):
        self.records, self._n = [], {}

    def apply(self, op, ev):
        owner = op["actor"]
        k = "c" if op["op"] == "dev_count_wish" else "z"
        self._n[(owner, k)] = self._n.get((owner, k), 0) + 1
        rid = f"{owner}:{k}{self._n[(owner, k)]:03d}"
        rec = {"record_id": rid, "kind": "count_wish" if k == "c" else "clear_zone", "owner": owner, "status": "active",
               "payload": copy.deepcopy(op["payload"]), "origin": {"event_id": ev["event_id"], "utterance_id": ev.get("utterance_id"),
                                                                   "text": ev.get("text"), "kind": "public_utterance"}}
        self.records.append(rec)
        return {"status": "applied", "record_id": rid, "op": op["op"]}

    def active(self):
        return [copy.deepcopy(r) for r in self.records if r["status"] == "active"]


def object_refs(rel):
    """関係が参照する物体の ID（スロット・点は除く）。"""
    out = set()
    for k in ("subject", "reference"):
        r = rel.get(k)
        if isinstance(r, dict) and r.get("kind") == "object":
            out.add(r.get("id"))
    for k in ("members", "ends"):
        for r in rel.get(k) or []:
            if isinstance(r, dict) and r.get("kind") == "object":
                out.add(r.get("id"))
    return out


def _all_refs(rec):
    out = set()
    for c in rec.get("components") or []:
        out |= object_refs(c["rel"])
    return out


def split_by_current(view, current_ids, anchors):
    """現在の公開配置に無い物体を参照する記録を target_removed へ分ける（状態は変えない）。"""
    keep = {"wishes": [], "hard_limits": [], "accept_conds": [], "op_targets": [], "importance": dict(view.get("importance") or {})}
    removed = []
    keymap = {"wishes": "wish_id", "hard_limits": "limit_id", "accept_conds": "cond_id", "op_targets": "target_id"}
    for cat, key in keymap.items():
        for r in view.get(cat) or []:
            refs = {i for i in _all_refs(r) if i not in anchors}
            gone = sorted(i for i in refs if i not in current_ids)
            if gone:
                removed.append({"record_id": r[key], "table": cat, "owner": r["owner"], "removed_objects": gone,
                                "store_status": r.get("status"), "status_in_view": "target_removed",
                                "note": "対象の物体が現在の公開配置に無い。本人の撤回でも充足でもない（記録の状態は変えない）"})
            else:
                keep[cat].append(r)
    return keep, removed


def expand_clear_zone(rec, layout):
    """中央を空ける希望 → 現在の在庫の該当種類の各物体の『点からの中心距離 ≥ 半径』を構成要素とする1件の希望（数値探索用）。"""
    pl = rec["payload"]
    comps = [{"rel": {"type": "distance", "subject": {"kind": "object", "id": o["id"]},
                      "reference": {"kind": "point", "id": pl["point"], "x": pl["x"], "z": pl["z"]}},
              "bands": {"distance_m": {"lo": pl["radius_m"], "hi": None, "unit": "m", "source": "stated"}}}
             for o in sorted(layout, key=lambda o: o["id"]) if o["type"] in pl["types"]]
    if not comps:
        return None
    return {"wish_id": rec["record_id"], "owner": rec["owner"], "version": 1, "status": "active", "components": comps,
            "scope": {"status": "stated", "objects": [c["rel"]["subject"]["id"] for c in comps]}, "durability": "task",
            "origin": dict(rec["origin"], expanded_from=rec["record_id"])}


def count_shortfall(rec, layout):
    n = counts_of(layout).get(rec["payload"]["type"], 0)
    lo, hi = rec["payload"]["min"], rec["payload"]["max"]
    return (max(0, lo - n) if lo is not None else 0) + (max(0, n - hi) if hi is not None else 0), n


def solve_view(view, dev_records, layout, anchors):
    """生成器・充足表へ渡す形: 凍結版の記録（現在の物体を参照するものだけ）＋中央を空ける希望の展開。"""
    keep, removed = split_by_current(view, {o["id"] for o in layout}, anchors)
    for r in dev_records:
        if r["kind"] == "clear_zone":
            w = expand_clear_zone(r, layout)
            if w:
                keep["wishes"].append(w)
    return keep, removed


# ------------------------------------------------------------------ 充足表（両方式で同じ定義）
def per_person_table_edit(g_like, layout):
    """g_like: {"scene_public", "state_view"(凍結版の記録), "dev_records", "params"}。layout は検証後の配置。"""
    p = copy.deepcopy(V1.PARAMS)
    p.update(g_like.get("params") or {})
    spec = g_like["scene_public"]["spec"]
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    keep, removed = solve_view(g_like["state_view"], g_like.get("dev_records") or [], layout, anchors)
    scene = SharedScene(spec, layout)
    prob = V1.Problem(scene, keep, layout, p, with_move=False)
    tab = V1._person_table(prob, layout, p)
    for r in g_like.get("dev_records") or []:
        row = tab.setdefault(r["owner"], {"dissatisfaction_D": None, "wishes_satisfied": 0, "wishes_active": 0, "unmet_wishes": [],
                                          "met_wishes": [], "op_targets": [], "hard_limits": [], "accept_conds": [], "bindings": {}})
        if r["kind"] == "count_wish":
            sf, n = count_shortfall(r, layout)
            row.setdefault("dev_count_wishes", []).append({"id": r["record_id"], "type": r["payload"]["type"], "min": r["payload"]["min"],
                                                          "max": r["payload"]["max"], "count": n, "satisfied": sf == 0, "shortfall": sf})
        else:
            row.setdefault("dev_clear_zones", []).append({"id": r["record_id"], "satisfied": r["record_id"] in row["met_wishes"],
                                                         "note": "希望の表（met/unmet）にも同じ ID で入る（展開した1件の希望）"})
    for r in removed:
        row = tab.setdefault(r["owner"], {"dissatisfaction_D": None, "wishes_satisfied": 0, "wishes_active": 0, "unmet_wishes": [],
                                          "met_wishes": [], "op_targets": [], "hard_limits": [], "accept_conds": [], "bindings": {}})
        row.setdefault("target_removed", []).append(r)
    return tab


# ------------------------------------------------------------------ RG の生成器（編集つき）
def _seed_pose(layout, spec):
    pts = [(a["x"], a["z"]) for a in spec["fixed_anchors"]] + [(o["x"], o["z"]) for o in layout]
    W, H = spec["plaza"]["width_m"], spec["plaza"]["depth_m"]
    best = None
    for i in range(2, int(2 * W) - 1):
        for j in range(2, int(2 * H) - 1):
            x, z = i / 2.0, j / 2.0
            d = min(math.hypot(x - a, z - b) for a, b in pts) if pts else 0.0
            if best is None or d > best[0] + 1e-12:
                best = (d, x, z)
    return {"x": best[1], "z": best[2], "yaw_deg": 0.0, "clearance_m": round(best[0], 4)}


def enumerate_inventories(base, scene_public, view, dev_records):
    spec, perm, st = scene_public["spec"], scene_public["edit"]["permission"], scene_public["edit"]["state"]
    named = named_ids(spec)
    cnt = counts_of(base)
    out = [{"edit": {"added": [], "removed": []}, "layout": copy.deepcopy(base), "label": "no_edit"}]
    if perm["per_proposal"]["max_adds"] >= 1:
        for t, rule in sorted(perm["types"].items()):
            if rule["add"] and cnt.get(t, 0) + 1 <= rule["max_count"]:
                nid = f"{t}#{st['max_issued'].get(t, 0) + 1}"
                seed = _seed_pose(base, spec)
                lay = copy.deepcopy(base) + [{"id": nid, "type": t, "x": seed["x"], "z": seed["z"], "yaw_deg": seed["yaw_deg"]}]
                out.append({"edit": {"added": [{"id": nid, "type": t}], "removed": []}, "layout": sorted(lay, key=lambda o: o["id"]),
                            "label": f"add:{nid}", "seed": seed})
    if perm["per_proposal"]["max_removes"] >= 1:
        for o in sorted(base, key=lambda o: o["id"]):
            rule = perm["types"].get(o["type"])
            if rule and rule["remove"] and o["id"] not in named and cnt.get(o["type"], 0) - 1 >= rule["min_count"]:
                out.append({"edit": {"added": [], "removed": [o["id"]]}, "layout": [x for x in copy.deepcopy(base) if x["id"] != o["id"]],
                            "label": f"remove:{o['id']}"})
    return out


def _smoothmax(vals, tau):
    m = max(vals)
    return m + tau * math.log(sum(math.exp((v - m) / tau) for v in vals))


def f_prime(per_person, view, dev_records, removed, layout, params):
    iw = params["importance_weight"]
    persons = sorted(set(per_person) | {r["owner"] for r in dev_records} | {r["owner"] for r in removed})
    rows = {}
    for p in persons:
        ws = [w for w in view["wishes"] if w["owner"] == p]
        wsum = sum(iw[view["importance"].get(w["wish_id"], "unknown")] for w in ws)
        D = (per_person.get(p) or {}).get("dissatisfaction_D")
        extra = []
        for r in dev_records:
            if r["owner"] == p and r["kind"] == "count_wish":
                sf, _ = count_shortfall(r, layout)
                extra.append(("count", r["record_id"], float(sf) ** 2))
        for r in removed:
            if r["owner"] == p and r["table"] == "wishes":
                extra.append(("target_removed", r["record_id"], 1.0))
        num = (wsum * (D or 0.0)) + sum(e[2] for e in extra)
        den = wsum + len(extra)
        rows[p] = {"D": D, "wsum": wsum, "extra": [{"kind": k, "id": i, "d": d} for k, i, d in extra],
                   "D_prime": round(num / den, 6) if den > 0 else 0.0}
    vals = [r["D_prime"] for r in rows.values()] or [0.0]
    ag = params["aggregation"]
    F = ag["mean_weight"] * sum(vals) / len(vals) + ag["max_weight"] * _smoothmax(vals, ag["softmax_tau"])
    return round(F, 6), rows


class EditAwareNumericGenerator:
    """RG の開発版生成器（G 入力: 公開の場面・編集権限と状態・基準配置・記録）。"""
    name = "numeric_edit_dev"
    input_kind = "G"
    version = EDIT_DEV_VERSION

    def generate(self, g_input):
        sp = g_input["scene_public"]
        spec = sp["spec"]
        anchors = {a["id"] for a in spec["fixed_anchors"]}
        p = copy.deepcopy(V1.PARAMS)
        p.update(g_input.get("params") or {})
        base = g_input["base_layout"]
        view_all = g_input["state_view"]
        dev_records = view_all.get("dev_records") or []
        frozen_view = {k: view_all[k] for k in ("wishes", "hard_limits", "accept_conds", "op_targets", "importance")}
        cands = enumerate_inventories(base, sp, frozen_view, dev_records)
        rows = []
        for k, c in enumerate(cands):
            keep, removed = solve_view(frozen_view, dev_records, c["layout"], anchors)
            sub = {"role": "G", "contract": g_input["contract"], "proposal_id": g_input["proposal_id"], "round": g_input["round"],
                   "based_on": g_input.get("based_on"),
                   "scene_public": {"spec": spec, "initial_layout": copy.deepcopy(c["layout"]), "persons": sp["persons"]},
                   "base_layout": copy.deepcopy(c["layout"]), "state_view": keep, "params": g_input.get("params") or {}}
            rec = GP.numeric_generate(sub)
            row = {"k": k, "label": c["label"], "edit": c["edit"], "seed": c.get("seed"), "status": rec["status"],
                   "target_removed": [r["record_id"] for r in removed]}
            if rec["status"] == "proposed":
                F, per = f_prime(rec.get("per_person") or {}, keep, dev_records, removed, rec["layout"], p)
                n_edits = len(c["edit"]["added"]) + len(c["edit"]["removed"])
                row.update(F_prime=F, per_person=per, n_edits=n_edits, layout=rec["layout"], key=[0, 0, F, n_edits, k],
                           terms=(rec.get("search_state") or {}).get("terms"))
            else:
                row.update(reason=(rec.get("search_state") or {}).get("precheck") or (rec.get("search_state") or {}).get("note"))
            rows.append(row)
        ok = [r for r in rows if r["status"] == "proposed"]
        out = {"gen_version": f"{GP.GEN_VERSION}+{EDIT_DEV_VERSION}", "selection": SELECTION_DEV,
               "edit_search": [{k: v for k, v in r.items() if k != "layout"} for r in rows]}
        if not ok:
            first = rows[0]
            st = "proven_infeasible" if all(r["status"] == "proven_infeasible" for r in rows) else "search_not_found"
            out.update(status=st, layout=None, search_state={"searched": True, "edit_candidates": len(rows),
                                                             "note": "no permitted inventory produced a valid layout",
                                                             "first_candidate": first.get("reason")},
                       ask={"to": list(sp["persons"]), "what": "条件を満たす案を見つけられませんでした。条件の確認か変更をお願いします。"})
            return out
        best = min(ok, key=lambda r: tuple(r["key"]))
        out.update(status="proposed", layout=best["layout"], edits=best["edit"],
                   search_state={"searched": True, "edit_candidates": len(rows), "chosen": best["label"], "chosen_key": best["key"],
                                 "terms": best.get("terms")})
        return out


# ------------------------------------------------------------------ I の出力の検証（開発用の操作と現在の公開配置）
def validate_i_llm_output_edit(obj, i_input):
    """凍結版 validate_i_llm_output を、(1) 開発用の操作を分けて検証し、(2) 残りを現在の公開配置を参照の基準にして検証する。
    削除済み ID の参照は unknown object として拒否される（retired_ids に入っていれば理由に明記）。"""
    if not isinstance(obj, dict) or not isinstance(obj.get("ops", []), list):
        return ROLES.validate_i_llm_output(obj, i_input)
    sp = i_input["scene_public"]
    dev, rest = [], []
    for op in obj.get("ops") or []:
        (dev if isinstance(op, dict) and op.get("op") in DEV_OPS else rest).append(op)
    for op in dev:
        _, why = validate_dev_op(op, i_input["event"]["speaker"], sp)
        if why:
            return False, f"invalid dev op: {why}"
    o2 = dict(obj, ops=rest)
    if obj.get("status") == "ok" and dev and not rest:
        o2["status"] = "no_op"
    retired = set(sp["edit"]["state"]["retired_ids"])
    used = set()
    for op in rest:
        if isinstance(op, dict):
            for c in ((op.get("payload") or {}).get("components") or []):
                if isinstance(c, dict) and isinstance(c.get("rel"), dict):
                    used |= object_refs(c["rel"])
    if used & retired:
        return False, f"invalid ops: reference to removed object(s) {sorted(used & retired)} (retired_object)"
    i2 = dict(i_input, scene_public=reference_scene_public(sp))
    ok, why = ROLES.validate_i_llm_output(o2, i2)
    if ok and dev:
        why = (why or []) + [{"dev_ops": [op["op"] for op in dev]}]
    return ok, why


class DevSplitInterpreter:
    """I（凍結版 LLMInterpreter 等）の出力から開発用の操作を分け、凍結版の検証・記録の経路には残りだけを渡す。"""

    def __init__(self, inner):
        self.inner = inner
        self.version = f"{getattr(inner, 'version', '?')}+dev-split"
        self.last_dev_ops = []

    def interpret(self, i_input):
        out = self.inner.interpret(i_input)
        ops = out.get("ops") or []
        self.last_dev_ops = [op for op in ops if isinstance(op, dict) and op.get("op") in DEV_OPS]
        out = dict(out, ops=[op for op in ops if not (isinstance(op, dict) and op.get("op") in DEV_OPS)])
        if self.last_dev_ops:
            out["notes"] = list(out.get("notes") or []) + [{"dev_ops_split": [op["op"] for op in self.last_dev_ops]}]
        return out


# ------------------------------------------------------------------ 会話（編集つきの開発版）
class EditSession(PublicSession):
    """凍結版 PublicSession の開発用の下位クラス。公開の場面へ編集権限・状態を加え、案ごとに参照の基準（現在の公開配置）を更新する。
    案の検証は validate_g_output_edit（FH・RG 共通）。凍結版の終了・反応・取引の規則はそのまま使う。"""

    def __init__(self, scene_public, interpreter, generator, max_rounds=4, gen_params=None, permission=None):
        sp = copy.deepcopy(scene_public)
        sp["edit"] = {"permission": copy.deepcopy(permission or EDIT_PERMISSION_DEV), "state": initial_edit_state(sp["initial_layout"])}
        super().__init__(sp, DevSplitInterpreter(interpreter) if interpreter is not None else None, generator, max_rounds, gen_params)
        self.dev = DevEditTable()
        self.edit_log = []
        self._sync_reference()

    def _sync_reference(self):
        cur = self.scene_public["edit"]["state"]["current_layout"]
        self.scene = SharedScene(self.scene_public["spec"], cur)
        self.store.scene = self.scene
        c = build_public_context(reference_scene_public(self.scene_public))
        for k in ("movable_ids", "movable_types", "slot_types"):
            self.ctx[k] = c[k]

    # 開発用の操作（I の出力から分けたもの）は、凍結版の取引が通った後に同じ発話の記録として加える
    def _utterance(self, d, entry):
        if isinstance(self.interp, DevSplitInterpreter):
            self.interp.last_dev_ops = []
        super()._utterance(d, entry)
        dev = list(getattr(self.interp, "last_dev_ops", []) or [])
        if not dev:
            return
        outcome = (entry.get("interpretation") or {}).get("outcome")
        if outcome not in ("ok", "partial"):
            entry["dev_edit_results"] = [{"status": "not_applied", "code": f"interpretation_{outcome}"}]
            return
        res, clean = [], []
        for op in dev:
            c, why = validate_dev_op(op, d["speaker"], self.scene_public)
            if why:
                res.append({"status": "rejected", "code": "dev_op_invalid", "detail": why})
                entry["dev_edit_results"] = res + [{"status": "not_applied", "code": "dev_tx_rolled_back"}]
                return
            clean.append(c)
        entry["dev_edit_results"] = [self.dev.apply(c, d) for c in clean]

    def edit_state_view(self):
        v = self.store.active()
        v["dev_records"] = self.dev.active()
        return v

    def build_g_input(self, pid):
        inp = super().build_g_input(pid)
        if inp["role"] == "G":
            inp["state_view"] = self.edit_state_view()
        return inp

    def build_g_input_state_only(self, pid):
        inp = super().build_g_input_state_only(pid)
        inp["state_view"] = self.edit_state_view()
        return inp

    def _g_like(self, g_input):
        sv = g_input.get("state_view") if g_input["role"] == "G" else self.edit_state_view()
        return {"scene_public": g_input["scene_public"], "state_view": {k: sv[k] for k in ("wishes", "hard_limits", "accept_conds",
                                                                                          "op_targets", "importance")},
                "dev_records": sv.get("dev_records") or [], "params": self.gen_params}

    def _propose(self, d):
        """凍結版 _propose と同じ流れ。違いは (1) 検証が validate_g_output_edit、(2) 充足表が per_person_table_edit、
        (3) 案が出たら編集の状態（現在の公開配置・発行済み・削除済み ID）と参照の基準を更新し、変更前後を edit_log に残すこと。"""
        import traceback
        self.round_no += 1
        pid = f"P{self.round_no:03d}"
        based_on = self.last_layout_pid
        g_input = self.build_g_input(pid)
        io = {"role": g_input["role"], "event_id": d["event_id"], "input": g_input}
        before = copy.deepcopy(self.scene_public["edit"]["state"])
        try:
            if self._fail_next:
                self._fail_next = False
                raise RuntimeError("injected technical failure: test")
            raw = self.gen.generate(g_input)
            out, probs = validate_g_output_edit(raw, g_input)
        except BudgetStop:
            raise
        except Exception as e:      # noqa: BLE001
            failure = getattr(e, "failure", None) or {"role": g_input["role"], "final_class": "exception", "rule": "failure-class-v1",
                                                      "attempts": [], "exception_type": type(e).__name__}
            failure = dict(failure, stage="propose", proposal_id=pid, generator=getattr(self.gen, "name", "?"))
            prop = {"proposal_id": pid, "round": self.round_no, "based_on": based_on, "status": "technical_failure",
                    "error": f"{type(e).__name__}: {e}", "traceback_tail": traceback.format_exc().splitlines()[-3:],
                    "versions": self.store.versions(), "layout": None, "generator": getattr(self.gen, "name", "?"), "failure": failure}
            io["output"] = {"status": "technical_failure", "error": prop["error"], "failure": failure}
            self.role_io.append(io)
            self._register(prop)
            self._finish("technical_failure", {"proposal_id": pid, "error": prop["error"], "failure": failure})
            return {"status": "technical_failure", "proposal_id": pid, "error": prop["error"], "failure": failure}
        io["output"] = {k: copy.deepcopy(v) for k, v in raw.items() if k not in ("params", "reasons")}
        self.role_io.append(io)
        prop = {"proposal_id": pid, "round": self.round_no, "based_on": based_on, "status": out["status"],
                "layout": copy.deepcopy(out.get("layout")), "search_state": copy.deepcopy(out.get("search_state")),
                "ask": copy.deepcopy(out.get("ask")), "validation_problems": probs, "generator": getattr(self.gen, "name", "?"),
                "gen_version": out.get("gen_version"), "params_hash": out.get("params_hash"), "versions": self.store.versions(),
                "op_targets_used": sorted(t["target_id"] for t in (g_input.get("state_view") or {}).get("op_targets", []))}
        for key in ("geometry_violations", "rejected_layout", "reason_claimed", "edits", "edit_problems"):
            if key in out:
                prop[key] = copy.deepcopy(out[key])
        log = {"proposal_id": pid, "generator": prop["generator"], "status": prop["status"], "validation_problems": probs,
               "before": {"from": before["current_from"], "ids": [o["id"] for o in before["current_layout"]],
                          "counts": counts_of(before["current_layout"])},
               "declared_edits": copy.deepcopy(raw.get("edits")) if isinstance(raw, dict) else None}
        if prop["status"] == "proposed":
            prop["per_person"] = per_person_table_edit(self._g_like(g_input), prop["layout"])
            self.store.consume_op_targets(pid)
            self.last_layout = copy.deepcopy(prop["layout"])
            self.last_layout_pid = pid
            self.scene_public["edit"]["state"] = next_state(before, prop["layout"], pid, out["edits"])
            self._sync_reference()
            log.update(after={"from": pid, "ids": [o["id"] for o in prop["layout"]], "counts": counts_of(prop["layout"])},
                       edits=copy.deepcopy(out["edits"]), state_after=copy.deepcopy(self.scene_public["edit"]["state"]))
        else:
            log.update(after=None, note="no layout published; the public layout and reference basis are unchanged")
        self.edit_log.append(log)
        self._register(prop)
        return {"status": prop["status"], "proposal_id": pid}


# ------------------------------------------------------------------ 評価側（E）: 台数が変わる配置と理想の差、証拠配置
def score_vs_ideal(ideal, layout, spec):
    """本人の理想（評価側だけ）と配置の差。名前付き・固定物は固定対応、同種の交換可能な物体は一対一（match_hungarian、
    費用 = 中心距離 + 0.01×向きの誤差）。不足・余剰・対応数・位置差[m]・向き差[deg] を分けて返す。対応 0 なら位置・向きは未評価。
    理想の台数から『必須の条件』は推定しない（条件は別に与えたものだけ）。"""
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    T = [dict(o) for o in ideal if o["id"] not in anchors]
    P = [dict(o) for o in layout if o["id"] not in anchors]
    m = match_hungarian(T, P, spec)
    pairs = [r for r in m["pairs"] if not r["is_anchor"]]
    n = len(pairs)
    yaws = [r["yaw_err_deg"] for r in pairs if r["yaw_err_deg"] is not None]
    return {"rule": "ideal-diff-variable-count-dev-v0", "n_ideal": len(T), "n_layout": len(P), "matched": n,
            "shortage": len(m["missed"]), "surplus": len(m["spurious"]), "missed_ideal_ids": m["missed"], "surplus_layout_ids": m["spurious"],
            "pos_diff_mean_m": round(sum(r["pos_err_m"] for r in pairs) / n, 4) if n else None,
            "yaw_diff_mean_deg": round(sum(yaws) / len(yaws), 3) if yaws else None,
            "evaluated": n > 0, "pairs": pairs, "tie_swaps": m["tie_swaps"]}


def check_witness(witness, initial_layout, permission, spec, max_rounds, private_fns):
    """評価側の証拠配置: 敷地・重なり（geometry_violations）、固定物、許される編集での到達（初期配置から何案で届くか）、私的条件。"""
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    init = {o["id"]: o["type"] for o in initial_layout}
    probs = []
    ids = [o["id"] for o in witness]
    if len(set(ids)) != len(ids):
        probs.append("duplicate ids")
    if anchors & set(ids):
        probs.append(f"fixed objects in witness {sorted(anchors & set(ids))}")
    added = [o for o in witness if o["id"] not in init]
    removed = sorted(set(init) - set(ids))
    mx = _max_issued(init)
    for o in added:
        m = ID_RX.match(o["id"])
        if not m or m.group(1) != o["type"] or int(m.group(2)) <= mx.get(o["type"], 0):
            probs.append(f"bad new id {o['id']}")
        if not (permission["types"].get(o["type"]) or {}).get("add"):
            probs.append(f"adding {o['type']} not permitted")
    for r in removed:
        if not (permission["types"].get(init[r]) or {}).get("remove") or r in named_ids(spec):
            probs.append(f"removing {r} not permitted")
    cnt = counts_of(witness)
    for t, rule in permission["types"].items():
        if not rule["min_count"] <= cnt.get(t, 0) <= rule["max_count"]:
            probs.append(f"count of {t} outside bounds")
    pp = permission["per_proposal"]
    need = max(math.ceil(len(added) / pp["max_adds"]) if added else 0, math.ceil(len(removed) / pp["max_removes"]) if removed else 0)
    gv = geometry_violations(GP._objs(witness, SharedScene(spec, witness)), spec)
    priv = {p: bool(fn(witness, spec["fixed_anchors"])) for p, fn in private_fns.items()}
    return {"geometry_violations": gv, "edit_problems": probs, "added": [o["id"] for o in added], "removed": removed,
            "proposals_needed": need, "reachable": not probs and need <= max_rounds, "private_ok": priv,
            "witness_ok": not gv and not probs and need <= max_rounds and all(priv.values())}
