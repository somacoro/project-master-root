"""全履歴 LLM 方式（FH）の操作形式の明示と、出力の検査（pw-fh-v22、開発版・未採用）。fh13・fhops13・fh21 は変えない。

照合で分かったこと（v21 の最終送信予定本文と fhops13.parse_ops・fh21.parse_output21）:
  - 検証は ops の各要素に op の欄（操作の名前）を要求するが、本文の operations.op_format は操作ごとの欄の表（{"add_object": {"type", "slot"}}）だけで、op の欄を書いていない。指示文も『編集は operations の操作だけ』とだけ書く
  - status と ops の関係（proposed は 1 件以上、no_change・no_agreement は明示的な空の一覧）が書かれていない。欠落・null・proposed での空の一覧は不正・無効になる
  - parse_ops は欄の有無だけを見る。op や slot が一覧・辞書などの時、辞書の鍵の照会で例外（TypeError）になり、応答を受けた後・記録の前に止まる
v22:
  1. 指示文 CONTRACT22: 出力の JSON の形、status の意味と ops の関係、操作ごとの必須欄（op を含む）、追加では id を書かないこと、値の型を書く。どの操作・種類・場所がよいかは書かない（例の値は「種類」「置き場 ID」などの欄の説明だけ）
  2. 入力 public_input22: operations.op_format の各行に op の欄を足す。ほかの内容は fh13 と同じ
  3. 検査 parse_output22: 欄の型を先に見る（op・type・id・slot・variant は空でない文字列、x・z・yaw_deg は数）。形式不正は再試行の対象、2 回とも不正なら技術失敗。区分は v21 と同じ（形式不正／内容上無効／明示的な変更なし／合意案なし）
  4. 適用 make_fh22: 検証・適用の中の例外を技術失敗（検証中の例外）にする。例外の種類を残し、応答・試行・精算の記録は送信処理が先に保存する（transport22）
"""
import json

from ..consensus_w12 import fh12 as FH12
from ..consensus_w13 import fh13 as FH13
from ..consensus_w13 import fhops13 as FO
from ..consensus_w21 import fh21 as FH21
from . import FH22_VERSION

CONTRACT22 = FH13.CONTRACT.replace("追加する物体の ID は書かない。出力は JSON {status, ops, reason}（status は proposed・no_change・no_agreement）。", "") + """
出力は次の形の JSON だけ:
{"status": "proposed・no_change・no_agreement のどれか一つ", "ops": [編集の一覧], "reason": "理由の文字列"}
- status と ops の関係: proposed は今の配置を変える案を出す時で、ops に 1 件以上の編集を書く。no_change は今の配置のままを次の案として示す時、no_agreement は案を出せない時で、どちらも ops は空の一覧 [] にする。ops の欄は省略せず、null にしない。
- ops の各要素は、操作の名前を書く欄 op と、その操作の必須の欄を持つオブジェクト。値は全て文字列で、入力にある名前・ID をそのまま書く:
  物体の追加: {"op": "add_object", "type": "種類", "slot": "置き場 ID"}（id は書かない。追加した物体の ID は受け付けた後に付く）
  物体の移動: {"op": "move_object", "id": "物体 ID", "slot": "置き場 ID"}
  物体の撤去: {"op": "remove_object", "id": "物体 ID"}
  領域の形の切替: {"op": "set_region_variant", "id": "領域 ID", "variant": "形の名前"}
- 必須の欄が欠けた編集、一覧にない操作の名前、文字列でない値は受け付けられない。"""
STR_FIELDS22, NUM_FIELDS22 = ("op", "type", "id", "slot", "variant"), ("x", "z", "yaw_deg")
STATUS22 = FH12.OUTPUT_STATUS


def op_format22():
    """operations.op_format の各行に op の欄を足したもの（操作ごとの必須欄は検証の表 fhops13.OP_KEYS から作る）。"""
    names = {"type": "種類", "slot": "置き場 ID", "id": "物体 ID", "variant": "形の名前"}
    out = {}
    for op, keys in FO.OP_KEYS.items():
        out[op] = {"op": op, **{k: ("領域 ID" if op == "set_region_variant" and k == "id" else names[k]) for k in keys}}
    return out


def public_input22(scene, state, history, proposals, round_k, current_pid, latest_valid_pid):
    d = FH13.public_input(scene, state, history, proposals, round_k, current_pid, latest_valid_pid)
    d["contract"] = CONTRACT22
    d["operations"] = dict(d["operations"], op_format=op_format22())
    return d


def _type_errors(ops):
    for i, o in enumerate(ops):
        if not isinstance(o, dict):
            return f"schema_op_not_object:{i}"
        if "op" not in o:
            return f"schema_op_field_missing:{i}"
        for k in STR_FIELDS22:
            if k in o and o[k] is not None and not isinstance(o[k], str):
                return f"schema_field_type:{k}:{i}"
        for k in NUM_FIELDS22:
            if k in o and o[k] is not None and (isinstance(o[k], bool) or not isinstance(o[k], (int, float))):
                return f"schema_field_type:{k}:{i}"
    return None


def parse_output22(text):
    """戻り値: (出力 or None, 誤り or None)。型の検査の後、欄の有無と status の関係は v21 と同じ規則（parse_output21）。"""
    try:
        d = json.loads(text) if isinstance(text, str) else text
    except Exception:  # noqa: BLE001
        return None, "invalid_json"
    if not isinstance(d, dict):
        return None, "schema_not_object"
    if not isinstance(d.get("status"), str) or d["status"] not in STATUS22:
        return None, "schema_status"
    if isinstance(d.get("ops"), list):
        e = _type_errors(d["ops"])
        if e:
            return None, e
    return FH21.parse_output21(d)


def validator22(r):
    return parse_output22((r or {}).get("text") if isinstance(r, dict) else None)[1]


def make_fh22(sc):
    """v21 の make_fh21 と同じ検証・適用。形式の検査は parse_output22。検証・適用の中の例外は技術失敗にして種類を残す。"""
    inner = FH21.make_fh21(sc)

    def f(base_state, raw, nid, base_pid, hist_states):
        b = {"proposal_id": nid, "base_proposal_id": base_pid}
        if raw is not None:
            out, err = parse_output22(raw)
            if out is None:
                return dict(b, kind="technical_failure", valid=False, has_layout=False, state=None, notice="技術失敗（出力の形が不正）", failure=err)
        try:
            return inner(base_state, raw, nid, base_pid, hist_states)
        except Exception as e:  # noqa: BLE001
            return dict(b, kind="technical_failure", valid=False, has_layout=False, state=None, notice="技術失敗（検証中の例外）", failure=f"validation_exception:{type(e).__name__}", detail={"exception": type(e).__name__, "message": str(e)[:200]})
    return f
