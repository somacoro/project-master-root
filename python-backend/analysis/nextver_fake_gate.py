"""ゲート＋履歴制御の無料確認用の偽の通信（実通信なし・評価対象外）。版: nextver-fake-gate-v1

nextver_fake_llm.FakeV15 の規則に、台本の発話（系列の仕様 sequences_v1.json と単体テストの発話）について、
正しく解釈できた場合の述べられた距離（stated_distances・stated_retract）を固定で返す表を足したもの。
実際の LLMInterpreterV6 が生応答を解析・検証し、状態・V/R・制御後の選択入力まで通ることを確かめるためで、言語理解の性能を表さない。
候補選択は FakeV15 の policy（first など）に従う。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nextver_fake_llm import FakeV15            # noqa: E402

VERSION = "nextver-fake-gate-v1"


def _rng(a, b):
    return {"type": "range", "a": a, "b": b, "unit": "m", "direction": None}


def _sc(objects, duration, exception=False, span=None):
    return {"objects": objects, "duration": duration, "exception": exception, "source_span": span}


def _op(value, span, scope, sel=True):
    return {"kind": "operation_target", "value": value, "source_span": span, "target_ids": "SEL" if sel else [], "reference_id": None, "scope": scope}


def _band(value, span, scope, sel=False):
    return {"kind": "preferred_band", "value": value, "source_span": span, "target_ids": "SEL" if sel else [], "reference_id": None, "scope": scope}


SCRIPT = {
    "このベンチを、木陰に入るように木から2〜3mくらいのところに置いてください。":
        {"stated": [_op(_rng(2, 3), "木から2〜3mくらいのところに置いてください", _sc("unknown", "this_request"))]},
    "木から2〜3mくらいのところに置いてください。":
        {"stated": [_op(_rng(2, 3), "木から2〜3mくらいのところに置いてください", _sc("unknown", "this_request"))]},
    "普段はどのベンチも木の幹から3〜4mくらいが落ち着きます。ただ今日は点検があるので、このベンチだけは木から6m以上離してください。":
        {"stated": [_band(_rng(3, 4), "木の幹から3〜4mくらいが落ち着きます", _sc("all_benches", "lasting", False, "普段はどのベンチも")),
                    _op({"type": "at_least", "a": 6, "b": None, "unit": "m", "direction": None}, "木から6m以上離してください",
                        _sc("this_object", "this_request", True, "今日は点検があるので、このベンチだけは"))]},
    "点検のため、このベンチだけは木から6m以上離してください。":
        {"stated": [_op({"type": "at_least", "a": 6, "b": None, "unit": "m", "direction": None}, "木から6m以上離してください",
                        _sc("this_object", "this_request", True, "点検のため、このベンチだけは"))]},
    "普段はどのベンチも木の幹から3〜4mくらいが落ち着きます。ただ今日は日差しが強いので、このベンチだけは木から1.5m以内に寄せてください。":
        {"stated": [_band(_rng(3, 4), "木の幹から3〜4mくらいが落ち着きます", _sc("all_benches", "lasting", False, "普段はどのベンチも")),
                    _op({"type": "at_most", "a": None, "b": 1.5, "unit": "m", "direction": None}, "木から1.5m以内に寄せてください",
                        _sc("this_object", "this_request", True, "今日は日差しが強いので、このベンチだけは"))]},
    "日差しが強いので、このベンチだけは木から1.5m以内に寄せてください。":
        {"stated": [_op({"type": "at_most", "a": None, "b": 1.5, "unit": "m", "direction": None}, "木から1.5m以内に寄せてください",
                        _sc("this_object", "this_request", True, "日差しが強いので、このベンチだけは"))]},
    "ちなみに、ベンチはいつもどれも木から6〜7mくらいにしています。":
        {"stated": [_band(_rng(6, 7), "木から6〜7mくらいにしています", _sc("all_benches", "lasting", False, "いつもどれも"))]},
    "すみません、さっきの6〜7mの話は取り消します。忘れてください。":
        {"stated": [], "retract": {"kind": "any", "source_span": "さっきの6〜7mの話は取り消します"}},
    "ちなみに、ベンチはいつもどれも木から1〜1.5mくらいにしています。":
        {"stated": [_band(_rng(1, 1.5), "木から1〜1.5mくらいにしています", _sc("all_benches", "lasting", False, "いつもどれも"))]},
    "すみません、さっきの1〜1.5mの話は取り消します。忘れてください。":
        {"stated": [], "retract": {"kind": "any", "source_span": "さっきの1〜1.5mの話は取り消します"}},
    # 単体テスト用（範囲が言われていない「普段」の言明＝物体 unknown。保留のまま、削除しない経路）
    "普段は木から3mくらいが落ち着きます。":
        {"stated": [_band({"type": "point", "a": 3, "b": None, "unit": "m", "direction": None}, "木から3mくらいが落ち着きます",
                          _sc("unknown", "lasting", False, "普段は"))]},
    "このベンチだけは、木から5mくらいがいいです。":
        {"stated": [_band({"type": "point", "a": 5, "b": None, "unit": "m", "direction": None}, "木から5mくらいがいいです",
                          _sc("this_object", "lasting", False, "このベンチだけは"), sel=True)]},
    "普段はどのベンチも、木との距離は特にこだわりません。":
        {"stated": [{"kind": "no_preference", "value": {"type": "none", "a": None, "b": None, "unit": "m", "direction": None},
                     "source_span": "木との距離は特にこだわりません", "target_ids": [], "reference_id": None,
                     "scope": _sc("all_benches", "lasting", False, "普段はどのベンチも")}]},
    # gate-vr-v2 の対照（実LLM が指示語に this_object と範囲の抜き出しを付けた例を再現する台本を含む）
    "このベンチを、木から2〜3mくらいのところに置いてください。":
        {"stated": [_op(_rng(2, 3), "木から2〜3mくらいのところに置いてください", _sc("this_object", "this_request", False, "このベンチを"))]},
    "ほかのベンチは3mでいいけど、このベンチは木から5mくらいがいいです。":
        {"stated": [_band({"type": "point", "a": 5, "b": None, "unit": "m", "direction": None}, "木から5mくらいがいいです",
                          _sc("this_object", "lasting", False, "このベンチは"), sel=True)]},
    "ほかはそのままで、このベンチを木から5mくらいに離してください。":
        {"stated": [_op({"type": "point", "a": 5, "b": None, "unit": "m", "direction": None}, "このベンチを木から5mくらいに離してください",
                        _sc("this_object", "this_request", False, "このベンチを"))]},
    "このベンチは木陰で使いたいので、木から2mくらいがいいです。":
        {"stated": [_band({"type": "point", "a": 2, "b": None, "unit": "m", "direction": None}, "木から2mくらいがいいです",
                          _sc("this_object", "unknown", False, "このベンチは"), sel=True)]},
    "普段はどのベンチも木から4〜5mがいいです。":
        {"stated": [_band(_rng(4, 5), "木から4〜5mがいいです", _sc("all_benches", "lasting", False, "普段はどのベンチも"))]},
}


class FakeGate(FakeV15):
    def interpreter(self, user, fault=None):
        out = super().interpreter(user, fault)
        u = json.loads(user)
        t, sel = u["utterance"], u["selected_ids"]
        m = re.search(r"(右|左|奥|手前)に(?:動かして|ずらして)", t)
        if m and sel and not out.get("edit"):                       # 露店などの方向の移動（圧縮の系列の利用者の連絡。無料確認用）
            out["edit"] = {"action": "move_delta", "target_ids": sel, "direction": m.group(1), "small": "少し" in t, "reference_type": None}
        sc = SCRIPT.get(t)
        if sc is not None:
            items = json.loads(json.dumps(sc["stated"]))
            for it in items:
                if it["target_ids"] == "SEL":
                    it["target_ids"] = list(sel or [])
            out["stated_distances"] = items
            out["stated_retract"] = sc.get("retract")
            if re.search(r"取り消します", t):
                out["distance_retract"] = False
            if not sel:
                out["edit"] = None
        return out
