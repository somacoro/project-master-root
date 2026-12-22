"""予期しない内部例外の扱い（pw-faults-v24、開発版・未採用）。通常の無効な提案・応答の形式不正と区別する。

区分（送信・再試行・停止の扱い）
  通常の無効な提案     … 検証が決まった区分で返す（invalid・no_agreement など）。対話を続ける。送り直さない
  応答の形式不正       … 検証関数が決まった符号で返す（schema_*・invalid_json・finish_reason:* など）。1 論理呼び出し 2 試行まで
  予期しない内部例外   … 応答の検証関数・提案の検証と適用・支援処理・配置図と物理量の計算の中で起きた例外。LLM の誤りとして扱わない。再試行・次の方式・後続の送信を止める（停止の理由 internal_exception）
旧版が内部例外を technical_failure・validation_exception に変えて返す場合も、converted24 で見つけて同じ扱いにする。
例外の文（message）は対話の内容を含みうるので、通常の記録には種類・段階・場所・文のハッシュだけを残す。
"""
import hashlib
import traceback
from pathlib import Path

from ..consensus_w14 import runner14 as RN

REASON24 = "internal_exception"
MEANING24 = "予期しない内部例外（検証・適用・支援処理など）。再試行・次の方式・後続の送信をしない"


class InternalFault24(RN.StopRun):
    """停止を保存した後に送出する。文の先頭が停止の理由になる（Runner14.run が terminated.reason に使う）。"""

    def __init__(self, stage, info):
        super().__init__(f"{REASON24}:{stage}:{info.get('error_type')}")
        self.stage, self.info = stage, info


def describe24(e):
    """例外の、記録に残してよい要約。"""
    tb = traceback.extract_tb(e.__traceback__) if getattr(e, "__traceback__", None) else []
    return {"error_type": type(e).__name__, "where": [f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in tb[-4:]], "message_sha16": hashlib.sha256(str(e).encode("utf-8", "replace")).hexdigest()[:16]}


def converted24(prop):
    """旧版の処理が内部例外を技術失敗に変えた提案か。戻り値: 要約 or None。"""
    if not isinstance(prop, dict):
        return {"error_type": f"proposal_is_{type(prop).__name__}", "where": [], "message_sha16": None}
    d = prop.get("detail") if isinstance(prop.get("detail"), dict) else {}
    f = str(prop.get("failure") or "")
    if f.startswith("validation_exception") or d.get("exception"):
        return {"error_type": str(d.get("exception") or f.split(":", 1)[-1]), "where": ["converted_to_technical_failure"], "message_sha16": hashlib.sha256(str(d.get("message")).encode("utf-8", "replace")).hexdigest()[:16]}
    return None


class FixedFaultError24(RuntimeError):
    """試験用: 決めた段階で内部例外を起こす。"""
