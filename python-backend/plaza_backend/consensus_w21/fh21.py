"""全履歴 LLM 方式（FH）の出力の形式の検査（pw-fh-v21、開発版・未採用）。fh13・v14 の make_fh は変えない。

v13〜v20 からの差（依頼【4】）: 操作列（ops）の欠落・null・不正な型・明示的な空の一覧を区別する。
  fh13.parse_output は `d.get("ops") or []` で読むので、ops の欄がない・null・空文字・0・空の辞書が、全て空の操作列になっていた。
  status が proposed で空の操作列は、配置が基準案と同じ有効案（変更なし）として扱われ、形式不正が有効な変更なし案になりえた。
  v21 の扱い:
    ops の欄がない・null・一覧でない型 … 形式不正（schema_ops_missing・schema_ops_null・schema_ops_type）。通信の再試行の対象で、2 回とも不正なら技術失敗（未完了として止める）
    status=proposed で明示的な空の一覧 … 形式は正しいが編集のない提案。有効な変更なし案にしない（invalid＝配置のない試行。変更なしは status=no_change で表す）
    status=no_change・no_agreement は、明示的な空の一覧だけを受け付ける
"""
import json

from ..consensus_w import scene_w as SW
from ..consensus_w12 import fh12 as FH12
from ..consensus_w13 import fh13 as FH13
from ..consensus_w13 import permissions13 as P13
from ..consensus_w14.keys14 import state_key

FH21_VERSION = "pw-fh-v21"
OPS_FORMS21 = ("missing", "null", "wrong_type", "empty_list", "list")


def ops_form21(d):
    if not isinstance(d, dict) or "ops" not in d:
        return "missing"
    o = d["ops"]
    if o is None:
        return "null"
    if not isinstance(o, list):
        return "wrong_type"
    return "empty_list" if not o else "list"


def parse_output21(text):
    """戻り値: (出力 or None, 誤り or None)。出力には ops_form（操作列の形）を付ける。"""
    try:
        d = json.loads(text) if isinstance(text, str) else text
    except Exception:
        return None, "invalid_json"
    if not isinstance(d, dict) or d.get("status") not in FH12.OUTPUT_STATUS:
        return None, "schema_status"
    form = ops_form21(d)
    if form in ("missing", "null"):
        return None, f"schema_ops_{form}"
    if form == "wrong_type":
        return None, "schema_ops_type"
    ops, err = FH13.FO.parse_ops(d["ops"])
    if ops is None:
        return None, err
    if d["status"] != "proposed" and ops:
        return None, "schema_ops_with_non_proposal"
    return {"status": d["status"], "ops": ops, "reason": d.get("reason"), "ops_form": form}, None


def validator21(r):
    return parse_output21((r or {}).get("text"))[1]


def make_fh21(sc):
    """v14 の make_fh と同じ流れ（検証・適用）。形式の検査を parse_output21 にし、proposed で空の操作列を無効な提案にする。"""
    def f(base_state, raw, nid, base_pid, hist_states):
        b = {"proposal_id": nid, "base_proposal_id": base_pid}
        if raw is None:
            return dict(b, kind="technical_failure", valid=False, has_layout=False, state=None, notice="技術失敗（提案なし）")
        out, err = parse_output21(raw)
        if out is None:
            return dict(b, kind="technical_failure", valid=False, has_layout=False, state=None, notice="技術失敗（出力の形が不正）", failure=err)
        st = SW.State.from_json(base_state)
        if out["status"] == "no_agreement":
            return dict(b, kind="no_agreement", valid=False, has_layout=False, state=None, notice="FH が合意案を出さなかった（配置なし）", reason=out.get("reason"), ops_form=out["ops_form"])
        if out["status"] == "no_change":
            return dict(b, kind="no_change", valid=True, has_layout=True, ops=[], state=base_state, state_key=state_key(st), layout=FH13._layout(st), reason=out.get("reason"), ops_form=out["ops_form"])
        if out["ops_form"] == "empty_list":
            return dict(b, kind="invalid", valid=False, has_layout=False, state=None, notice="提案の編集が無効（編集のない提案）", failure="proposed_with_empty_ops", ops_proposed=[], ops_form="empty_list")
        led = P13.IdLedger.from_history(sc.spec, [SW.State.from_json(x) for x in hist_states])
        res = FH13.FO.validate_fh_ops(sc, st, out["ops"], ledger=led)
        if res["ok"]:
            s2 = res["state"]
            return dict(b, kind="proposed", valid=True, has_layout=True, ops=res["ops"], state=s2.to_json(), state_key=state_key(s2), layout=FH13._layout(s2), reason=out.get("reason"), ops_form="list")
        return dict(b, kind="invalid", valid=False, has_layout=False, state=None, notice=f"提案の編集が無効（{res['failure']}）", failure=res["failure"], ops_proposed=out["ops"], ops_form="list")
    return f
