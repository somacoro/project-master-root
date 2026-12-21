"""本人役の資料と指示文（pw-persona-v21、開発版・未採用）。persona20 は変えない。私的資料の文はこのモジュールに置かない（仕様のファイルから読む）。

v20 からの差（依頼【2】）:
  1. 本人役の私的資料を、原資料の説明文の文ごとに区分して渡す（利用目的・空間構成・具体例・必要条件・不要）。原図の色と記号の凡例の文は渡さず、研究用の図の凡例を渡す。
     開発用の仮の欄（source_note・figure_refs・未作成の必要条件の置き場）は本文に入れない
  2. 画像 1 は、原資料に近い抽象度の研究用ゾーニング図（zoning21）。指示文の画像 1 の説明をそれに合わせる
  3. 必要条件が明示されている場合と、明示されていない場合の受け入れの方針を指示文に書く。現在の配置から数えた量・本人の希望の数量を区別する
  4. 仕様の検査（check_spec21）: 文の連結が原資料の説明文と一致する、示す文に原資料にない数字がない、必要条件は原資料の文への参照を持つ
"""
import copy
import re

from ..consensus_w20 import persona20 as P20
from . import PERSONA21_VERSION

KINDS21 = {"purpose": "利用目的", "layout": "空間構成", "example": "具体例", "necessary": "必要条件", "not_required": "不要", "source_figure_legend": "原図の凡例"}
PRESENTED_KINDS21 = ("purpose", "layout", "example", "necessary", "not_required")
IMAGE1_LABEL21 = "あなただけに見える図（あなたの班の計画案を、研究用にゾーニング図として描き直したもの）"
IMAGE2_LABEL21 = "全員に見えている現在の配置図"
NO_CONDITIONS_NOTE21 = "必要条件として明示されたものはありません。"

# PERSONA_PROMPT20 からの置き換え（各 1 回）。出力の 4 区分・出力仕様・終了の説明は変えない
REPLACEMENTS21 = (
    ("Q1",
     "- private はあなただけに見える情報です。description はあなたが思い描く広場の説明、conditions_now はあなたが案を受け入れるための条件です。他の参加者にも進行役にも見えていません。",
     "- private はあなただけに見える情報です。heading はあなたの班の計画案の見出し、description は計画案の説明の文の一覧で、各文に kind（利用目的＝やりたい活動や使い方、空間構成＝望ましい場所や物の関係、"
     "具体例＝できれば実現したいイメージ、不要＝なくてもよいと明示されたもの）が付いています。conditions_now.necessary_conditions は、案を受け入れるために必ず満たしてほしい条件です（空のこともあります）。"
     "figure_legend は画像1 の凡例です。他の参加者にも進行役にも見えていません。"),
    ("Q2",
     "- 画像1 はあなただけに見える模式図（あなたの希望を研究用の図にした配置例）です。画像2 は全員に見えている現在の配置図です（まだ案がない時は初期の配置）。図の中の ID は public.objects の ID と同じです。",
     "- 画像1 はあなただけに見える図です（あなたの班の計画案を、研究用にゾーニング図として描き直したもの）。ゾーンのおおよその位置と広がりを示す図で、物の数や正確な位置は決めていません。"
     "画像2 は全員に見えている現在の配置図です（まだ案がない時は初期の配置）。画像2 の中の ID は public.objects の ID と同じです。"),
    ("Q3",
     "  current_proposal_id はいま有効な最新の案、latest_attempt は直前の試行、objects と quantities_now は現在の配置の物の一覧と数量です。",
     "  current_proposal_id はいま有効な最新の案、latest_attempt は直前の試行、objects と quantities_now は現在の配置の物の一覧と数量です。quantities は配置から数えた現在の量で、あなたの希望の数量ではありません。"),
    ("Q4",
     "- 受け入れの方針: conditions_now の条件は、受け入れるための必要条件です。条件を満たさない案は受け入れないでください。条件を満たす場合も、description にあるあなたの実現したい使い方や配置、まだ残っている希望を踏まえて、"
     "いまの案をそのまま受け入れられるかをあなたが判断してください。条件を満たすかは、画像2 と数量から自分で判断してください。",
     "- 受け入れの方針: conditions_now.necessary_conditions に条件がある時は、それを満たさない案は受け入れないでください。満たすかは、画像2 と数量から自分で判断してください。"
     "条件を満たす場合も、条件が一つもない場合も、description の利用目的と空間構成、まだ残っている希望を踏まえて、いまの案をそのまま受け入れられるかをあなたが判断してください。"
     "具体例は、できれば実現したいことです。それだけを理由に受け入れを見送る必要はありません。"),
    ("Q5",
     "- 無理に意見を変えたり、譲ったり、優先順位を付けたり、画像1 と同じ配置を求めたり、要望を足したり、受け入れたりする必要はありません。他の参加者の発言を踏まえて考えを述べるのは自由です。",
     "- 無理に意見を変えたり、対立したり、譲ったり、優先順位を付けたり、数を挙げたり、画像1 と同じ配置を求めたり、要望を足したり、受け入れたりする必要はありません。他の参加者の発言を踏まえて考えを述べるのは自由です。"),
    ("Q6",
     "- description と conditions_now に書かれていない数値や条件を作らないでください。話すことがなければ utterance を null にしてください。",
     "- private に書かれていない数値の条件（最低いくつ、など）を、あなたの条件として新しく作らないでください。いまの案や数量を見て、増やしたい・減らしたい・このままでよいと述べるのは自由です。話すことがなければ utterance を null にしてください。"),
)


def build_prompt21(base=None):
    s = base if base is not None else P20.PERSONA_PROMPT20
    for rid, old, new in REPLACEMENTS21:
        if s.count(old) != 1:
            raise ValueError(f"{rid}: 置き換え元が一度だけ現れない（{s.count(old)} 回）")
        s = s.replace(old, new)
    return s


PERSONA_PROMPT21 = build_prompt21()

RX_DIGIT = re.compile(r"[0-9０-９]+|[一二三四五六七八九十百千]+(?=席|台|本|基|脚|㎡|m|メートル|人|か所|箇所|個|つ(?![いくけ]))")
RX_NECESSARY = re.compile(r"必ず(?!しも)|なければならない|不可欠|必須|以上|以下|未満|まで(?:に|は)|少なくとも|最低|最大|上限|下限")
RX_PROHIBIT = re.compile(r"してはいけない|してはならない|禁止|不可(?!欠)|置かない|設けない|なくす|撤去")
RX_NOT_REQUIRED = re.compile(r"必要はない|なくても(?:よい|いい|かまわない)|必ずしも")


def split_sentences21(text):
    """説明文を文に分ける（句点で区切る。句点は文に含める）。連結すると元の文字列に戻る。"""
    out, cur = [], ""
    for ch in text:
        cur += ch
        if ch == "。":
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def detect_explicit21(sentences):
    """原資料の文から、数量・必要条件の語・不可の語・不要の語を規則で拾う（区分の照合用。文の番号を返す）。"""
    out = {"quantity": [], "necessary_word": [], "prohibition_word": [], "not_required_word": []}
    for i, s in enumerate(sentences):
        if RX_DIGIT.search(s):
            out["quantity"].append(i)
        if RX_NOT_REQUIRED.search(s):
            out["not_required_word"].append(i)
        elif RX_NECESSARY.search(s):
            out["necessary_word"].append(i)
        if RX_PROHIBIT.search(s):
            out["prohibition_word"].append(i)
    return out


def check_spec21(spec, source_description, source_heading):
    """仕様の検査。戻り値: {鍵: bool}。"""
    sents = spec["sentences"]
    joined = "".join(s["text"] for s in sents if s.get("source") == "description")
    presented = [s for s in sents if s.get("presented")]
    det = detect_explicit21([s["text"] for s in sents])
    ids = {s["id"] for s in sents}
    nec = [s for s in sents if "necessary" in s["kinds"]]
    zones = spec.get("zones") or []
    return {
        "sentences_join_equals_source": joined == source_description,
        "heading_equals_source": spec.get("heading") == source_heading,
        "every_sentence_has_kind": all(s["kinds"] and all(k in KINDS21 for k in s["kinds"]) for s in sents),
        "legend_sentences_not_presented": all((not s.get("presented")) == ("source_figure_legend" in s["kinds"]) for s in sents),
        "presented_kinds_valid": all(all(k in PRESENTED_KINDS21 for k in s["kinds"]) for s in presented),
        "explicit_quantity_matches_rule": sorted(spec["explicit"]["quantities"]) == sorted(sents[i]["id"] for i in det["quantity"]),
        "not_required_matches_rule": sorted(spec["explicit"]["not_required"]) == sorted(sents[i]["id"] for i in det["not_required_word"]),
        "necessary_matches_rule": sorted(spec["explicit"]["necessary_conditions"]) == sorted(sents[i]["id"] for i in det["necessary_word"]) == sorted(s["id"] for s in nec),
        "prohibition_matches_rule": sorted(spec["explicit"]["prohibitions"]) == sorted(sents[i]["id"] for i in det["prohibition_word"]),
        "zones_reference_source": all(z.get("from") and all((f in ids) or str(f).startswith("figure:") for f in z["from"]) for z in zones) and bool(zones),
        "zones_have_no_counts": all("count" not in z and "n_objects" not in z for z in zones),
        "zone_labels_have_no_new_digits": not any(RX_DIGIT.search(z.get("label") or "") for z in zones),
    }


def figure_legend21(spec, category_labels):
    """研究用の図の凡例の文（本人役に渡す）。ゾーンごとに、位置・区分・ラベル。"""
    rows = [f"{z['position']}: {z['label'].replace(chr(10), '')}（{category_labels[z['category']]}）" for z in spec.get("zones") or []]
    rows += [f"{r['position']}: {r['label'].replace(chr(10), '')}（{category_labels[r['category']]}）" for r in spec.get("routes") or []]
    rows += [f"{r['position']}: {r['label'].replace(chr(10), '')}（{category_labels[r['category']]}）" for r in spec.get("links") or []]
    return rows + ["ゾーンの位置と広がりはおおよそです。物の数や正確な位置は決めていません。"]


def private21(spec, figure_sha256, category_labels):
    """本人役の本文の private の欄（実入力相当）。figure_sha256 は送る前に取り除く（send21）。"""
    presented = [s for s in spec["sentences"] if s.get("presented")]
    desc = [{"text": s["text"], "kind": [KINDS21[k] for k in s["kinds"] if k != "necessary"]} for s in presented if any(k != "necessary" for k in s["kinds"])]
    nec = [{"text": s["text"]} for s in presented if "necessary" in s["kinds"]]
    return {"heading": spec["heading"], "description": desc,
            "conditions_now": {"necessary_conditions": nec, "note": None if nec else NO_CONDITIONS_NOTE21},
            "figure_legend": figure_legend21(spec, category_labels), "figure_sha256": figure_sha256}


def private_markers21(spec):
    """他の人物・支援側の本文に入ってはいけない文字列（この人物の私的資料の文・見出し・凡例の行）。"""
    out = [s["text"] for s in spec["sentences"] if len(s["text"]) >= 10] + [spec["heading"]]
    out += [z["label"].replace("\n", "") for z in spec.get("zones") or [] if len(z["label"].replace("\n", "")) >= 10]
    return out


def copy_private21(p):
    return copy.deepcopy(p)


__all__ = ["PERSONA21_VERSION", "PERSONA_PROMPT21", "REPLACEMENTS21", "build_prompt21", "private21", "check_spec21", "split_sentences21", "detect_explicit21", "figure_legend21", "private_markers21", "KINDS21", "IMAGE1_LABEL21", "IMAGE2_LABEL21"]
