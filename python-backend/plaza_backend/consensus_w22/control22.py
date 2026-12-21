"""実行条件の固定と停止の状態（pw-control-v22、開発版・未採用）。

v21 では、保存した対話の状態を実行条件を照合せずに読み込み、条件の署名は人物と図の対応・本人役の本文を区別しなかった（図は集合として並べ替えて入れていた）。
v22 の扱い:
  1. 実行条件（run_conditions22）: 全ての役割のモデル設定・指示文・検証の版、環境・候補集合・編集権限・初期配置・公開の場面、上限・費用停止の規則・単価、対話ごとの人物 → 班・本人役の本文・図の対応、コードのハッシュ。
     鍵ごとのハッシュを持ち、違う鍵の名前を示す（私的資料の中身は持たない）
  2. RunControl22: 実行の置き場ごとに run_conditions.json を最初に一度だけ書く。2 回目からは、状態・応答・適用済みの提案を読む前に照合し、違えば ConditionMismatch22（何も書き換えない・送らない）
  3. 対話の状態にも条件の署名を入れ、runner22 が状態を読み込む前に照合する（置き場の記録がない・別の置き場から写した状態でも止まる）
  4. 停止（halt.json）: 境界違反・承認の不一致・台帳の説明できない不一致・条件の不一致・上限・課金不明の上限などで止めたら、後続の方式・対話を始めない。再起動しても解除しない（原因を直した後は、新しい実行 ID と承認で行う）
"""
import copy
import hashlib
import json
from pathlib import Path

from . import CONTROL22_VERSION

HALT_REASONS22 = {
    "boundary_stop": "情報境界の違反・由来を確認できない一致", "approval_stop": "承認記録・実行 ID・設計・上限・本文と設計の不一致", "ledger_mismatch": "台帳・試行の記録の説明できない不一致", "condition_mismatch": "保存した実行条件との不一致",
    "cap_reached": "通信の試行の上限", "budget_cap_reached": "費用停止", "billing_unknown_limit": "課金不明の通算の上限", "transport_auth_config": "認証・設定の不備", "bound_exceeded": "実際の入力トークンが上界を超えた",
    "implementation_error": "実装上の異常（同じ異常が続く対話を始めない）", "unhandled_exception": "想定していない例外"}


class ConditionMismatch22(RuntimeError):
    def __init__(self, where, keys):
        super().__init__(f"condition_mismatch:{where}: {', '.join(keys)}")
        self.where, self.keys = where, list(keys)


def sha22(o):
    return hashlib.sha256((o if isinstance(o, bytes) else json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8"))).hexdigest()


def key_hashes22(cond):
    """条件を、鍵（2 段目まで）ごとのハッシュの表にする。"""
    out = {}
    for k, v in cond.items():
        if isinstance(v, dict):
            for q, w in v.items():
                out[f"{k}.{q}"] = sha22(w)[:24]
        else:
            out[k] = sha22(v)[:24]
    return out


def diff_keys22(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def persona_row22(group, private):
    """対話の人物 1 人の条件の記録（中身は持たない）。private: 本人役の本文の private の欄（図のハッシュつき）。"""
    return {"group": group, "private_sha256": sha22({k: v for k, v in private.items() if k != "figure_sha256"}), "figure_sha256": private.get("figure_sha256")}


def run_conditions22(common, dialogues):
    """common: 役割・環境・上限などの条件（呼び出し側が作る）。dialogues: {対話: {"methods": [...], "persons": {人物: persona_row22}}}。"""
    return {"control_version": CONTROL22_VERSION, **copy.deepcopy(common), "dialogues": copy.deepcopy(dialogues)}


def dialogue_condition22(cond, dialogue):
    """一つの対話の状態に入れる条件の署名（共通の条件＋その対話の人物の対応）。"""
    c = {k: v for k, v in cond.items() if k != "dialogues"}
    c["dialogue"] = {"name": dialogue, **(cond["dialogues"].get(dialogue) or {"missing": True})}
    ks = key_hashes22(c)
    return {"sha256": sha22(ks), "keys": ks}


class RunControl22:
    """実行の置き場ごとの条件の固定と停止。"""

    def __init__(self, run_dir, cond):
        self.dir, self.cond = Path(run_dir), cond
        self.keys = key_hashes22(cond)
        self.sha256 = sha22(self.keys)
        self.cp, self.hp = self.dir / "run_conditions.json", self.dir / "halt.json"

    def open(self):
        """最初の実行なら条件を書く。2 回目からは照合する（違えば何も書かずに ConditionMismatch22）。"""
        if self.cp.exists():
            old = json.loads(self.cp.read_text(encoding="utf-8"))
            if old.get("sha256") != self.sha256:
                raise ConditionMismatch22("run", diff_keys22(old.get("keys") or {}, self.keys) or ["(sha256)"])
            return "same"
        left = [p.name for d in ("states", "ledgers") for p in (self.dir / d).glob("*") if p.is_file()] if self.dir.exists() else []
        if [x for x in left if x.endswith("_state.json") or x.startswith("journal")]:
            raise ConditionMismatch22("run", ["run_conditions.json がないのに状態・試行の記録がある"])
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cp.write_text(json.dumps({"version": CONTROL22_VERSION, "sha256": self.sha256, "keys": self.keys, "conditions": self.cond}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return "new"

    def halted(self):
        return json.loads(self.hp.read_text(encoding="utf-8")) if self.hp.exists() else None

    def halt(self, reason, detail=None, **where):
        """停止を保存する（最初の理由を残す。上書きしない）。"""
        if self.hp.exists():
            return self.halted()
        row = {"reason": reason, "meaning": HALT_REASONS22.get(reason), "detail": str(detail)[:300] if detail is not None else None, **where, "rule": "後続の方式・対話を始めない。再起動しても解除しない"}
        self.dir.mkdir(parents=True, exist_ok=True)
        self.hp.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return row
