"""個別に切り替える規則の一覧（pw-rules-v10、開発版・未採用）。全て既定は「切」で、その時 v9 の全て切（＝v6・R2 の実行経路）と同じ結果になる。

v9 から引き継ぐ規則（rules9 と同じ名前・値）:
  unit・level・maintain・accept・unmet_count・meaning_rule・meaning_eval・beyond_min
v10 で足す規則:
  meaning_source   … 希望の意味を読む文。"span"＝I′ の根拠部分（取得経路 ②）、"full_text"＝根拠部分を公開の原発話の節の境界まで広げた文（③）
  fulltext_fill    … I′ の技術失敗で解釈のない発話を、公開の原発話全文の追加解釈（③）で補う。確定イベントのログは技術失敗のまま変えず、補った記録は別に残す
  suff_map         … 十分性を反映する評価。"legacy"＝v9 まで（項目・範囲が同じ線形の評価にだけ効く。代理評価には効かない）、
                      "matched"＝同じ対象・測定量（席数／まとまり／面積）・範囲の評価にだけ反映する。測定量が不明な十分性は未確定として保存し、どの評価にも反映しない
  withdraw_cascade … 希望の撤回時に、同じ人物・項目・範囲の最低水準・維持の下限・十分性・条件付きの希望も無効にする（切なら v9 と同じ: 希望と意味だけ）
  move             … 個別の移動の依頼を数える範囲。"off"／"moved"（対象を動かす）／"closer"（＋移動先に近づく）／"relation"（＋移動先の関係）
  move_count       … 移動の依頼の数え方。"per_wish"＝一つの発話の依頼は 1 件、"per_check"＝確認項目ごと
  op_priority      … 操作間の優先。"off"／"edits"（候補が実際に含む編集から判定。併用を許す読み）／"edits_strict"（増設を含めば未達とする厳しい読み。感度確認）
  priority_source  … 操作間の優先を読む文。"span"＝I′ の依頼の根拠部分（②）、"full_text"＝公開の原発話全文（③）。I′ の構造化項目（①）に欄はない
  cond_wish        … 「移すなら」の条件付きの希望。"off"＝記録するだけ（v9 と同じ）、"on"＝対象を移動する候補に限り、評価できる条件を達成条件にする。
                      "on+req"（条件書の保存後に足した値）＝"on" に加えて、I′ が種類を今回の依頼（op_request）としながら condition_text に「（対象）を移すなら」を取り出していた証拠も、
                      無条件の今回の操作目標ではなく条件付きの希望・移動する場合の条件として扱う
  cond_gather      … 条件付きの「集まりを残す」の判定。"keep_base"＝基準案の最大のまとまりの席数以上、"threshold"＝研究者設定の席数以上
  dedup            … 候補の重複除去。"physical"＝物理配置の鍵（旧版）、"named_id"＝名指しされた対象の ID の位置を鍵に足す
  surface          … 地表の語のある希望を地表別の項目に付け替え、地表別の評価器を使う（True＝v9 の付け替えの規則）。
                      "ext"（条件書の保存後に足した値）＝付け替えを surface10.retarget_event で行う（撤回・不要の表明も付け替え、「こだわらず」などの否定を地表の希望に読まない）
どの規則も正式には採用していない（決定記録 O-pw35〜55）。
"""
from ..consensus_w9.rules9 import RULES9_OFF, rules9 as _rules9
from . import RULES10_VERSION

RULES10_NEW = {"meaning_source": "span", "fulltext_fill": False, "suff_map": "legacy", "withdraw_cascade": False, "move": "off", "move_count": "per_wish",
               "op_priority": "off", "priority_source": "span", "cond_wish": "off", "cond_gather": "keep_base", "dedup": "physical", "surface": False}
RULES10_OFF = dict(RULES9_OFF, **RULES10_NEW)
CHOICES = {"meaning_source": ("span", "full_text"), "fulltext_fill": (False, True), "suff_map": ("legacy", "matched"), "withdraw_cascade": (False, True),
           "move": ("off", "moved", "closer", "relation"), "move_count": ("per_wish", "per_check"), "op_priority": ("off", "edits", "edits_strict"),
           "priority_source": ("span", "full_text"), "cond_wish": ("off", "on", "on+req"), "cond_gather": ("keep_base", "threshold"), "dedup": ("physical", "named_id"), "surface": (False, True, "ext")}


def rules10(**kw):
    """既定（全て切）に、指定した規則だけを重ねる。知らない名前・値は例外にする。"""
    r = dict(RULES10_OFF)
    for k, v in kw.items():
        if k not in r:
            raise KeyError(f"unknown rule {k}")
        r[k] = v
    _rules9(**{k: r[k] for k in RULES9_OFF})
    for k, vs in CHOICES.items():
        if r[k] not in vs:
            raise ValueError(f"bad rule value {k}={r[k]!r}")
    return r


def v9_part(rules):
    return {k: rules[k] for k in RULES9_OFF}


def is_v9_equivalent(rules):
    """v10 で足した規則が全て既定（v9 の同じ規則と同じ結果になるはずの条件）。"""
    return all(rules[k] == v for k, v in RULES10_NEW.items())


def is_v6_equivalent(rules):
    return rules == RULES10_OFF


def need_move(rules):
    """個別の物体の移動の読み（v7 の move）が要る規則が一つでも入っているか。"""
    return rules["move"] != "off" or rules["cond_wish"] != "off" or rules["op_priority"] != "off" or rules["dedup"] == "named_id"


def interpret7_rules(rules):
    return {"unit": bool(rules["unit"]), "level": bool(rules["level"]), "maintain": bool(rules["maintain"]), "move": need_move(rules)}


def describe(rules):
    return {"version": RULES10_VERSION, "rules": dict(rules), "changed_from_v6": sorted(k for k, v in rules.items() if RULES10_OFF[k] != v),
            "changed_from_v9_defaults": sorted(k for k, v in RULES10_NEW.items() if rules[k] != v)}
