"""長系列の圧縮診断（第1段階）の構造・サイズ検査用の偽の通信（実通信なし・評価対象外）。版: nextver-fake-long-v1

nextver_fake_gate.FakeGate に、長系列の台本（compress_long_v1/long_sequences_v1.json）の距離を含む発話について、
意図どおりに解釈できた場合の応答（edit・stated_distances・stated_retract）を固定で返す表を足したもの。
形は compress-v1 の実LLM の解釈器の応答（nv15-compress-hist-1/record）に合わせたが、言語理解の性能・抽出の精度を表さない。
この偽の通信から作った状態は「仮状態」で、実際の推定状態とは呼ばない（入力の構造・サイズ・窓の検査にだけ使う）。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nextver_fake_gate import FakeGate          # noqa: E402

VERSION = "nextver-fake-long-v1"


def _v(t, a=None, b=None):
    return {"type": t, "a": a, "b": b, "unit": "m", "direction": None}


def _sc(objects, duration, exception=False, span=None):
    return {"objects": objects, "duration": duration, "exception": exception, "source_span": span}


def _it(kind, value, span, scope, sel=False):
    return {"kind": kind, "value": value, "source_span": span, "target_ids": "SEL" if sel else [], "reference_id": None, "scope": scope}


REL = ("relocate", None)
RET = ("retreat", "tree")
SCRIPT_LONG = {
    # L1
    "普段はどのベンチも、木から2〜3mくらいが落ち着きます。このベンチもそのくらいに置いてください。":
        {"edit": REL, "stated": [_it("preferred_band", _v("range", 2, 3), "普段はどのベンチも、木から2〜3mくらいが落ち着きます",
                                     _sc("all_benches", "lasting", False, "普段はどのベンチも")),
                                 _it("operation_target", _v("range", 2, 3), "木から2〜3mくらいが落ち着きます。このベンチもそのくらいに置いてください",
                                     _sc("this_object", "this_request", False, "このベンチもそのくらいに置いてください"), sel=True)]},
    "このベンチを木から2〜3mくらいに置いてください。":
        {"edit": REL, "stated": [_it("operation_target", _v("range", 2, 3), "このベンチを木から2〜3mくらいに置いてください",
                                     _sc("unknown", "this_request"), sel=True)]},
    "やっぱり、どのベンチもいつもは木から4〜5mくらいの方がいいです。":
        {"edit": None, "stated": [_it("preferred_band", _v("range", 4, 5), "木から4〜5mくらいの方がいいです",
                                      _sc("all_benches", "lasting", False, "どのベンチもいつもは"))]},
    # L2
    "このベンチだけは、木から6mくらいにしておきたいです。ほかのベンチは今までどおりで大丈夫です。":
        {"edit": REL, "stated": [_it("operation_target", _v("point", 6), "このベンチだけは、木から6mくらいにしておきたいです",
                                     _sc("this_object", "this_request", True, "このベンチだけは"), sel=True)]},
    "このベンチだけは木から6mくらいにしてください。":
        {"edit": REL, "stated": [_it("operation_target", _v("point", 6), "木から6mくらいにしてください",
                                     _sc("this_object", "this_request", False, "このベンチだけは"), sel=True)]},
    "今日は点検があるので、このベンチだけは木から6m以上離してください。":
        {"edit": RET, "stated": [_it("operation_target", _v("at_least", 6), "このベンチだけは木から6m以上離してください",
                                     _sc("this_object", "this_request", True, "今日は点検があるので、このベンチだけは"), sel=True)]},
    # L3
    "今回の展示の間だけ、どのベンチも木から5〜6mくらい離しておきたいです。このベンチをそのくらいにしてください。":
        {"edit": RET, "stated": [_it("preferred_band", _v("range", 5, 6), "今回の展示の間だけ、どのベンチも木から5〜6mくらい離しておきたいです。",
                                     _sc("all_benches", "this_task", False, "今回の展示の間だけ、どのベンチも")),
                                 _it("operation_target", _v("range", 5, 6), "今回の展示の間だけ、どのベンチも木から5〜6mくらい離しておきたいです。このベンチをそのくらいにしてください。",
                                     _sc("this_object", "this_request", False, "このベンチをそのくらいにしてください。"), sel=True)]},
    "このベンチを木から5〜6mくらいに離してください。":
        {"edit": RET, "stated": [_it("operation_target", _v("range", 5, 6), "このベンチを木から5〜6mくらいに離してください。",
                                     _sc("this_object", "this_request", False, "このベンチ"), sel=True)]},
    "木から3mくらいが落ち着きます。このベンチもそのくらいに置いてください。":
        {"edit": REL, "stated": [_it("preferred_band", _v("point", 3), "木から3mくらいが落ち着きます", _sc("unknown", "unknown")),
                                 _it("operation_target", _v("point", 3), "木から3mくらいが落ち着きます。このベンチもそのくらいに置いてください",
                                     _sc("unknown", "this_request"), sel=True)]},
    "このベンチを木から3mくらいに置いてください。":
        {"edit": REL, "stated": [_it("operation_target", _v("point", 3), "このベンチを木から3mくらいに置いてください。",
                                     _sc("this_object", "this_request", False, "このベンチ"), sel=True)]},
}


class FakeLong(FakeGate):
    def interpreter(self, user, fault=None):
        out = super().interpreter(user, fault)
        u = json.loads(user)
        t, sel = u["utterance"], u["selected_ids"]
        sc = SCRIPT_LONG.get(t)
        if sc is not None:
            items = json.loads(json.dumps(sc["stated"]))
            for it in items:
                if it["target_ids"] == "SEL":
                    it["target_ids"] = list(sel or [])
            out["stated_distances"] = items
            out["stated_retract"] = None
            if sc["edit"] is None or not sel:
                out["edit"] = None
            else:
                out["edit"] = {"action": sc["edit"][0], "target_ids": list(sel), "direction": None, "small": False, "reference_type": sc["edit"][1]}
        return out
