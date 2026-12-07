"""公開操作のスキーマ（pub-op-schema-v1、2026-12-07）。v2.1 で追加。

実コード（plaza_backend/consensus/relations2.measure・prefs._check_components・compromise.Problem）が実際に必要とする項目から作った。
境界（boundary.sanitize_public_op）が許可項目だけで組み立て直した操作に対して、次を検証する。どれかに違反した操作は「形式不正」で、
状態へ適用しない（一部の成分だけを使わない）。

- 関係の種類ごとの必須の参照・参照の種類・対象数・軸（REL_SPEC）。関係の測定に使わない参照が付いていれば拒否する
  （意味が違う関係を取り違えた可能性があるため。例: orientation に reference）。
- 量の名前（種類ごと。coord は軸ごと）・単位の一致・有限値・値の範囲（MAX_ABS）・lo ≤ hi・非負の量・
  角度の帯は center／halfwidth／period=360 の形（0 ≤ halfwidth ≤ 180）、長さ・割合の帯は lo／hi の形（少なくとも一方）。
- 成分の数（1〜MAX_COMPONENTS）。
- 記録 ID（変更・撤回・重要度）の形式と所有者（ID の接頭辞が話者）。変更の成分番号の範囲と、その成分の種類に無い量は
  check_against_records（話者本人の記録が必要）で検証する。

公開経路で使わない関係: point_symmetric（中心点 center を公開操作の許可項目に持たず、measure が center を要するため。
受け入れると生成器の測定で例外になる）。意味として必要なら record_unsupported（未対応の意味）として記録する。
一般的な同義判定・重み・群の展開はここでは扱わない（RES-05）。
"""
from ..consensus.relations2 import QUANTITIES

OP_SCHEMA_VERSION = "pub-op-schema-v1"
MAX_COMPONENTS = 8
MAX_ABS = 1000.0            # m・deg・frac の値の絶対値の上限（桁違いの値を形式不正にする。敷地外の希望自体は有効で、生成器が扱う）
NONNEG_QUANTITIES = ("distance_m", "spread_m", "pos_residual_m", "lateral_m")
ANGLE_PERIOD = 360.0

# 参照の種類: movable = 可動物体の共有 ID またはスロット（話者の「どれか1台」）、any = 物体（可動・固定）・公開点・スロット、
#            oriented = 向きを持つもの（物体・スロット。公開点は向きが無いので不可）
REL_SPEC = {
    "distance": {"refs": {"subject": "movable", "reference": "any"}},
    "direction": {"refs": {"subject": "movable", "reference": "any"}},
    "direction_local": {"refs": {"subject": "movable", "reference": "oriented"}},
    "orientation": {"refs": {"subject": "movable"}},
    "faces": {"refs": {"subject": "movable", "reference": "any"}},
    "facing_pair": {"members": ("movable", 2, 2)},
    "same_orientation": {"members": ("movable", 2, 2)},
    "aligned": {"members": ("movable", 2, None), "axis": "line_or_none"},
    "mirror_group": {"members": ("movable", 2, None), "axis": "mirror"},
    "between": {"refs": {"subject": "movable"}, "ends": ("any", 2, 2)},
    "coord": {"refs": {"subject": "movable"}, "axis": "xz"},
}
PUBLIC_TYPES = tuple(REL_SPEC)
NOT_IN_PUBLIC_PATH = {"point_symmetric": "center point is not a public-op field; measure() would fail"}
REF_FIELDS = ("subject", "reference", "members", "ends")


def quantities_for(rel):
    t = rel.get("type")
    if t == "coord":
        return {f"{rel.get('axis')}_m": "m"} if rel.get("axis") in ("x", "z") else {}
    return dict(QUANTITIES.get(t, {}))


def _ref_kind_ok(ref, need, ctx):
    k = ref.get("kind")
    if need == "movable":
        return k == "slot" or (k == "object" and ref.get("id") in ctx["movable_ids"])
    if need == "oriented":
        return k in ("object", "slot")
    return k in ("object", "point", "slot")


def _ref_id(ref):
    return (ref.get("kind"), ref.get("id"))


def check_rel(rel, ctx):
    """清書済みの rel（boundary._clean_components の出力）を検証。戻り値: 問題の list（空なら可）。"""
    t = rel.get("type")
    if t in NOT_IN_PUBLIC_PATH:
        return [{"where": "rel.type", "issue": "relation_not_supported_in_public_path", "type": t}]
    spec = REL_SPEC.get(t)
    if spec is None:
        return [{"where": "rel.type", "issue": "unknown_relation_type"}]
    probs = []
    used = set(spec.get("refs", {})) | ({"members"} if "members" in spec else set()) | ({"ends"} if "ends" in spec else set())
    for f in REF_FIELDS:
        if f not in used and rel.get(f) is not None:
            probs.append({"where": f"rel.{f}", "issue": "ref_not_used_by_type", "type": t})
    for f, need in spec.get("refs", {}).items():
        r = rel.get(f)
        if r is None:
            probs.append({"where": f"rel.{f}", "issue": "missing_required_ref", "type": t})
        elif not _ref_kind_ok(r, need, ctx):
            probs.append({"where": f"rel.{f}", "issue": "ref_kind_not_allowed", "need": need})
    for f in ("members", "ends"):
        if f not in spec:
            continue
        need, lo, hi = spec[f]
        lst = rel.get(f)
        if not isinstance(lst, list):
            probs.append({"where": f"rel.{f}", "issue": "missing_required_ref", "type": t})
            continue
        if len(lst) < lo or (hi is not None and len(lst) > hi):
            probs.append({"where": f"rel.{f}", "issue": "bad_member_count", "n": len(lst), "min": lo, "max": hi})
        if any(not _ref_kind_ok(r, need, ctx) for r in lst):
            probs.append({"where": f"rel.{f}", "issue": "ref_kind_not_allowed", "need": need})
        ids = [_ref_id(r) for r in lst]
        if len(set(ids)) != len(ids):
            probs.append({"where": f"rel.{f}", "issue": "duplicate_ref"})
    if rel.get("subject") is not None:
        s = _ref_id(rel["subject"])
        if rel.get("reference") is not None and _ref_id(rel["reference"]) == s:
            probs.append({"where": "rel.reference", "issue": "reference_equals_subject"})
        if any(_ref_id(r) == s for r in rel.get("ends") or []):
            probs.append({"where": "rel.ends", "issue": "end_equals_subject"})
    ax = spec.get("axis")
    a = rel.get("axis")
    if ax is None and a is not None:
        probs.append({"where": "rel.axis", "issue": "axis_not_used_by_type", "type": t})
    elif ax == "xz" and a not in ("x", "z"):
        probs.append({"where": "rel.axis", "issue": "axis_must_be_x_or_z"})
    elif ax == "line_or_none" and a not in (None, "line_x", "line_z"):
        probs.append({"where": "rel.axis", "issue": "axis_must_be_line_x_line_z_or_null"})
    elif ax == "mirror" and not (isinstance(a, dict) and a.get("kind") in ("line_x", "line_z")):
        probs.append({"where": "rel.axis", "issue": "mirror_axis_must_be_object_with_kind"})
    return probs


def check_band(qn, unit, band):
    """清書済みの帯を量 qn（単位 unit）について検証。"""
    w = f"bands.{qn}"
    probs = []
    if band.get("unit") != unit:
        return [{"where": f"{w}.unit", "issue": "unit_mismatch", "expected": unit}]
    vals = [band.get(k) for k in ("lo", "hi", "center", "halfwidth", "stated_value") if band.get(k) is not None]
    if any(abs(v) > MAX_ABS for v in vals):
        probs.append({"where": w, "issue": "value_out_of_range", "max_abs": MAX_ABS})
    if unit == "deg":
        if band.get("lo") is not None or band.get("hi") is not None:
            probs.append({"where": w, "issue": "angle_band_must_use_center_halfwidth_period"})
        if band.get("center") is None or band.get("halfwidth") is None or band.get("period") != ANGLE_PERIOD:
            probs.append({"where": w, "issue": "angle_band_needs_center_halfwidth_and_period_360"})
        elif not 0.0 <= band["halfwidth"] <= 180.0:
            probs.append({"where": w, "issue": "halfwidth_out_of_range"})
    else:
        if any(band.get(k) is not None for k in ("center", "halfwidth", "period")):
            probs.append({"where": w, "issue": "linear_band_must_use_lo_hi"})
        lo, hi = band.get("lo"), band.get("hi")
        if lo is None and hi is None:
            probs.append({"where": w, "issue": "band_without_lo_or_hi"})
        if lo is not None and hi is not None and lo > hi:
            probs.append({"where": w, "issue": "lo_greater_than_hi"})
        if qn in NONNEG_QUANTITIES and any(v is not None and v < 0 for v in (lo, hi)):
            probs.append({"where": w, "issue": "negative_value_for_nonnegative_quantity"})
    return probs


def check_component(comp, ctx):
    probs = check_rel(comp["rel"], ctx)
    if probs:
        return probs
    qs = quantities_for(comp["rel"])
    if not comp.get("bands"):
        return [{"where": "bands", "issue": "component_without_bands"}]
    for qn, b in comp["bands"].items():
        if qn not in qs:
            probs.append({"where": f"bands.{qn}", "issue": "quantity_not_of_relation_type", "type": comp["rel"]["type"]})
            continue
        probs += check_band(qn, qs[qn], b)
    return probs


def record_owner_ok(record_id, speaker):
    return isinstance(record_id, str) and record_id.split(":", 1)[0] == speaker


RECORD_KIND = {"wish_id": "w", "limit_id": "h", "cond_id": "a"}
OP_RECORD_KEY = {"change_wish": "wish_id", "withdraw_wish": "wish_id", "set_importance": "wish_id",
                 "withdraw_hard_limit": "limit_id", "withdraw_accept_cond": "cond_id"}
RECORD_TABLE = {"wish_id": "wishes", "limit_id": "hard_limits", "cond_id": "accept_conds"}


def check_record_ref(kind, op, speaker):
    """変更・撤回・重要度の操作の記録 ID（形式・種類・所有者）。記録の存在は check_against_records。"""
    key = OP_RECORD_KEY.get(kind)
    if key is None:
        return []
    rid = op.get(key)
    if rid is None:
        return [{"where": key, "issue": "missing_record_id"}]
    if rid.split(":", 1)[-1][:1] != RECORD_KIND[key]:
        return [{"where": key, "issue": "record_id_kind_mismatch"}]
    if not record_owner_ok(rid, speaker):
        return [{"where": key, "issue": "record_not_owned_by_speaker"}]
    return []


def check_against_records(op, records):
    """話者本人の有効な記録（I 入力の speaker_records）に照らした検証: 対象の存在、変更の成分番号の範囲と量。"""
    kind = op.get("op")
    key = OP_RECORD_KEY.get(kind)
    if key is None:
        return []
    table = records.get(RECORD_TABLE[key]) or []
    rec = next((r for r in table if r.get(key) == op.get(key)), None)
    if rec is None:
        return [{"where": key, "issue": "record_not_found_among_speaker_active_records"}]
    if kind != "change_wish":
        return []
    probs = []
    comps = rec["components"]
    for idx, bands in ((op.get("payload") or {}).get("changes") or {}).get("bands", {}).items():
        k = int(idx)
        if not 0 <= k < len(comps):
            probs.append({"where": "changes.bands", "issue": "component_index_out_of_range", "index": k, "n_components": len(comps)})
            continue
        qs = quantities_for(comps[k]["rel"])
        for qn, b in bands.items():
            if qn not in qs:
                probs.append({"where": f"changes.bands.{idx}.{qn}", "issue": "quantity_not_of_component_type"})
            else:
                probs += [dict(p, where=f"changes.bands.{idx}.{p['where']}") for p in check_band(qn, qs[qn], b)]
    return probs


# ------------------------------------------------------------------ I への提示用（プロンプトに実際に入れる構造の説明）
def schema_text():
    """I のプロンプトに入れる操作スキーマの説明（REL_SPEC・QUANTITIES から生成し、手書きの説明とずれないようにする）。"""
    lines = ["参照 ref: {\"kind\":\"object\",\"id\":共有ID} | {\"kind\":\"point\",\"id\":公開点ID} | "
             "{\"kind\":\"slot\",\"id\":\"<話者>:s1\",\"type\":\"bench\"}（交換可能な物体の「どれか1台」。同じ発話内で同じ物を指すなら同じ id）",
             "帯 band: 長さ・割合 {\"lo\":数|null,\"hi\":数|null,\"unit\":\"m\"|\"frac\",\"source\":出所}（lo≤hi、少なくとも一方）。"
             "角度 {\"center\":度,\"halfwidth\":度(0〜180),\"period\":360,\"unit\":\"deg\",\"source\":出所}",
             "出所 source: stated（本人が数値を述べた）| word_sector（方位語の8区分）| system_criterion（システムの判定基準）| "
             "stated_value_with_system_criterion | system_step_rule（量を述べない相対訂正の既定幅）",
             "成分 component: {\"rel\":{...},\"bands\":{量名:band}}。関係の種類ごとの必須項目と量:"]
    names = {"movable": "可動物体のIDかslot", "any": "物体・公開点・slot", "oriented": "物体かslot（向きを持つもの）"}
    for t, spec in REL_SPEC.items():
        parts = [f"{f}={names[n]}" for f, n in spec.get("refs", {}).items()]
        for f in ("members", "ends"):
            if f in spec:
                need, lo, hi = spec[f]
                parts.append(f"{f}=[{names[need]}]×{lo}{'' if hi == lo else ('〜' + str(hi) if hi else '以上')}")
        if spec.get("axis") == "xz":
            parts.append("axis=\"x\"|\"z\"")
        elif spec.get("axis") == "line_or_none":
            parts.append("axis=\"line_x\"|\"line_z\"|null")
        elif spec.get("axis") == "mirror":
            parts.append("axis={\"kind\":\"line_x\"|\"line_z\",\"value\":null|数,\"id\":null}")
        qs = "x_m または z_m（axis に合わせる）" if t == "coord" else ", ".join(f"{q}[{u}]" for q, u in QUANTITIES[t].items())
        lines.append(f"- {t}: {'; '.join(parts)}; 量: {qs}")
    lines.append(f"- point_symmetric は公開経路では使わない（未対応の意味として unsupported に書く）")
    return "\n".join(lines)
