"""FH に渡す公開操作仕様と、FH 形式の編集の検証（pw-fhops-v13、開発版・未採用）。実 API は呼ばない。FH の入力の組み立て・終了判定・実行は後半。

提案方式の候補生成（permissions13.enumerate13）と同じ規則（check13／apply13）で検証する。FH の出力の編集の形は v12（fh-edit-v12）と同じで、置き場 ID・形の名前・物体 ID で指定する。
  {"op":"add_object","type":t,"slot":置き場ID} / {"op":"move_object","id":物体ID,"slot":置き場ID} / {"op":"remove_object","id":物体ID} / {"op":"set_region_variant","id":領域ID,"variant":形の名前}
追加する物体の ID は FH が決めない（共通側の台帳が発行する）。座標・向きを書いた時は、置き場の値と違えば無効。
"""
from . import FHOPS13_VERSION
from . import permissions13 as P13

OP_KEYS = {"add_object": ("type", "slot"), "move_object": ("id", "slot"), "remove_object": ("id",), "set_region_variant": ("id", "variant")}


def op_spec_for_fh(scene, state):
    """FH の入力に入れる公開操作仕様（permissions13.public_op_spec と同じ内容。提案方式の内部記録・候補・順位は含めない）。"""
    d = P13.public_op_spec(scene, state)
    d["fhops_version"] = FHOPS13_VERSION
    return d


def parse_ops(ops):
    """形式の検査（鍵の有無だけ）。戻り値: (編集の一覧 or None, 誤り or None)。"""
    if not isinstance(ops, list):
        return None, "schema_ops"
    out = []
    for o in ops:
        if not isinstance(o, dict) or o.get("op") not in OP_KEYS:
            return None, "schema_op"
        if any(o.get(k) in (None, "") for k in OP_KEYS[o["op"]]):
            return None, f"schema_missing:{o['op']}"
        if o["op"] == "add_object" and o.get("id"):
            return None, "schema_id_on_add"                       # 追加の ID は共通側が発行する
        out.append({k: o[k] for k in ("op", "type", "id", "slot", "variant", "x", "z", "yaw_deg") if k in o})
    return out, None


def validate_fh_ops(scene, state, ops, named=(), ledger=None):
    """FH 形式の編集を、候補生成と同じ関数で検証・適用する。戻り値は permissions13.apply13 と同じ（ok・stage・failure・detail・state・ops）。"""
    parsed, err = parse_ops(ops)
    if parsed is None:
        return {"ok": False, "stage": "schema", "failure": err, "detail": [err], "state": state, "ops": ops, "typed": None}
    return P13.apply13(scene, state, parsed, named, ledger)
