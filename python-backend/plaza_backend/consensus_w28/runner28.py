"""対話の実行処理（pw-runner-v28、開発版）。runner25 と同じ処理で、版の名前だけを今回のものにする。対話の順番・終了判定・提案・保存は runner24 のまま。

方式の適用不能（method_not_applicable）は、共通の『配置のない試行』の規則で扱う: 試行に数え、2 回続けば終わる。別の方式へは切り替えない。
"""
from ..consensus_w25 import runner25 as RN25
from . import RUNNER28_VERSION


class Runner28(RN25.Runner25):
    def __init__(self, cfg, transport):
        super().__init__(cfg, transport)
        if self.state.get("resumed", 0) == 0 and not self.state["utterances"]:
            self.state["version"] = RUNNER28_VERSION
