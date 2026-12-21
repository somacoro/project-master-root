"""pw-dev-v20: 自然対話の比較条件案と調整過程の評価基準（依頼【5】と作業中の追記。V20-5）。研究 API を使わない。

  dialog … (1) 本人役の指示文の受容方針の明確化（consensus_w20.persona20.PERSONA_PROMPT20）: 置き換え 3 か所だけ・4 区分・方式の語なし・FH と B で同じ指示
           (2) 本人役の私的設定の構成要素の区分（本人役に提示する理想図・説明・利用目的・数量・受容の必要条件と、評価専用の参考基準。由来＝原資料／研究者の補完／AI 合成、
               提示の有無、支援側・評価側の入力）。班 1・3・5 の資料は評価側のスクリプトだけが読み、内容は評価側の領域、共通の記録には区分と数だけ
           (3) 必要条件の初回充足と公開の明示受容の別々の記録（evaluate20.sufficiency_acceptance20）を、保存した模擬対話と対照で確かめる
           (4) 調整過程の観察の基準（実行前に書く）と、公開発話だけからの候補の抽出（人手の符号化の前段）を模擬対話と対照の文で試す
           (5) 8 対話・12 対話の設計と結果の役割、情報の流れ、私的設定・図・数値条件を変える時の影響範囲と再確認の項目
本人役の設定・受容条件・評価指標は開発案（本比較の正式条件にしない）。新しい理想図は作らない。本人役設定の全面変更はしない。
"""
import copy
import hashlib
import json
import logging
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_cf as CF  # noqa: E402  読むだけ
import spatial_step2_pw_v20 as M  # noqa: E402
import spatial_step2_pw_v20_trace as TR  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w18 import evaluate18 as E18  # noqa: E402
from plaza_backend.consensus_w18 import runner18 as RN18  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import evaluate20 as E20  # noqa: E402
from plaza_backend.consensus_w20 import persona20 as P20  # noqa: E402

V, H = CF.V, CF.H
FILES_D = M.FILES + (__file__,)
IMPL_D = ("python-backend/analysis/spatial_step2_pw_v20_dlg.py", "python-backend/plaza_backend/consensus_w20/persona20.py", "python-backend/plaza_backend/consensus_w20/evaluate20.py")
GROUP_DIR = "doc/ideal" + "_image/sakaiminami"
SCENES = {"1x3": (1, 3), "1x5": (1, 5)}
# 本人役の私的設定と評価側の参考の構成要素（既存の構造: private{description, conditions_now} と画像 1。新しい仕組みは作らない）
ELEMENTS = [
    {"element": "理想図（画像 1）", "key": "画像 1（private.figure_sha256 で識別）", "category": "望ましい配置の例（班の計画案の図）", "presented_to_persona": True, "support_input": False, "evaluator": "参考（理想配置との差の基準。V20-6）",
     "origin": {"1_4": "実資料由来（ワークショップのゾーニング案の図）", "5_7": "AI 合成案の図"}, "quantities": "図に描かれた記号・領域の数（例: 円・帯・矢印）。本人の必要条件・理想数量として扱わない。数の読み取りの規則はない（読み取るなら研究者の目視で、由来を付けて評価側に記録する）"},
    {"element": "見出し（concept）", "key": "班の資料の concept", "category": "利用目的の要約", "presented_to_persona": "未定（v19 の模擬の私的資料には入れていない。説明に含めるかは判断事項）", "support_input": False, "evaluator": "参考",
     "origin": {"1_4": "実資料由来（班の見出し）", "5_7": "AI 合成"}, "quantities": "なし"},
    {"element": "説明（description）", "key": "private.description", "category": "利用目的・望ましい配置・できれば実現したい希望（一つの文章の中に混ざる。区別の欄はない）", "presented_to_persona": True, "support_input": False, "evaluator": "参考",
     "origin": {"1_4": "研究者が原資料のゾーニング案・見出し・注釈から文章化（原資料の転記ではない。選好の重み・必須条件・許容範囲は設定していない）", "5_7": "AI 合成"}, "quantities": "説明の中の数（評価側で数だけ数える）"},
    {"element": "受容の必要条件（conditions_now）", "key": "private.conditions_now", "category": "受容の必要条件", "presented_to_persona": True, "support_input": False, "evaluator": "評価側の条件（真の許容条件。評価側の領域）",
     "origin": {"1_4": "研究者の設定（原資料にない。未作成）", "5_7": "研究者の設定（未作成）"}, "quantities": "設定するなら数値の有無・由来を条件ごとに付ける（原資料由来／研究者の補完）"},
    {"element": "現在の公開配置図（画像 2）", "key": "public.image", "category": "公開の配置", "presented_to_persona": True, "support_input": "公開の配置（物体と操作）として", "evaluator": "測定の対象", "origin": {"all": "公開環境 E13_base と提示した案から描く"},
     "quantities": "公開の数量（public.proposals[].quantities・quantities_now。配置から数えた値）"},
    {"element": "公開の発話・明示反応・変更内容", "key": "public.utterances・proposals", "category": "公開の履歴", "presented_to_persona": True, "support_input": "発話の文（反応の欄は FH の入力から外す）", "evaluator": "重点（focus_public20）・明示受容", "origin": {"all": "対話の中で生じる"},
     "quantities": "変更内容と公開の数量"},
    {"element": "評価専用の参考基準", "key": "evaluator_only（評価側の条件・理想配置との差の定義・未発話の関係）", "category": "評価専用", "presented_to_persona": False, "support_input": False, "evaluator": "評価専用", "origin": {"all": "研究者の設定"},
     "quantities": "条件のしきい値。本人役・支援側の入力に含めない（U10 で照合）"},
]
IMPACT = [
    {"change": "理想図を、具体的な配置例を示す模式図（物の数・位置まで描く図）に替える", "affects": ["本人役の最終送信予定本文（画像のハッシュ・大きさ・トークンの上界）", "U10 の目印（新しい図のハッシュ）と正常対照・違反対照", "理想配置との差の基準（V20-6。物体の対応が付けやすくなる）",
                                                                          "図に描いた数量の由来の記録（研究者の補完になる）", "PERSONA_PROMPT の画像 1 の説明", "費用の見積り"],
     "recheck": ["本人役の私的設定の区分表（由来・提示の有無）", "U10 の最終再走査", "偽通信の本文のハッシュの対応", "費用と時間", "発話の観察の基準（図の数量を本人の条件と読まない）"], "not_affected": ["支援側の処理（I′・人物別記録・候補・選択）", "FH の入力", "公開環境・候補集合"]},
    {"change": "理想図を、原資料に近い抽象度のゾーニング図のままにする（今の 1〜4 班の図）", "affects": ["PERSONA_PROMPT19・20 の画像 1 の説明（『研究用の図にした配置例』）と図の実物の食い違い", "理想配置との差（物体の対応が付かない部分が多い。領域の面積・重なりが中心）"],
     "recheck": ["画像 1 の説明の文言（判断事項）"], "not_affected": ["支援側の処理", "FH の入力", "費用（図の大きさが同じなら）"]},
    {"change": "受容の必要条件に数値の条件を入れる／入れない", "affects": ["本人役の受容の判断（数値があると数量を根拠にした受容・不受容になりやすい）", "評価側の必要条件の初回充足の判定（数値がないと評価側で測れない条件が増える＝評価不能）",
                                                       "U10 の目印（数値の条件の文字列）", "本人役の最終送信予定本文の大きさ"],
     "recheck": ["評価側の条件の作成と保存（評価側の領域）", "必要条件の初回充足の記録の対照", "U10", "費用", "数値の由来（原資料由来か研究者の補完か）の記録"], "not_affected": ["支援側の処理（条件は支援側に渡さない）", "FH の入力"]},
    {"change": "説明（description）を利用目的・配置の例・希望・必要条件の欄に分ける", "affects": ["私的設定の形（private の鍵）と PERSONA_PROMPT の読み方の説明", "U10 の照合の対象の鍵", "本人役の本文の大きさ"],
     "recheck": ["PERSONA_PROMPT の改版（全面変更に当たるかの判断）", "U10", "偽通信", "費用"], "not_affected": ["支援側の処理", "FH の入力"]},
]
COORD = {
    "rule": "公開発話・提示した案・明示反応・測定から追える事実だけを記録する。本人役の心理・動機は推し量らない。自動の抽出は人手の符号化の候補を出すだけで、符号は人が付ける（付けた人を記録する）",
    "unit": "発話（本人役×巡）。届いた公開情報（その時点の他者の発話・提示済みの案）と次の発言機会を記録に付ける",
    "items": [
        {"id": "K1", "label": "他者の希望への言及", "evidence": "発話の文に、他者が先に公開で述べた希望の項目の語、または他者を指す語がある", "auto_candidate": "語の規則（evaluate18.word_target・他者を指す語）", "not": "同じ項目を自分の希望として先に述べている時は言及にしない（候補には残す）"},
        {"id": "K2", "label": "他者の希望を取り込んだ具体的な提案", "evidence": "同じ発話に、自分の希望の項目と他者の希望の項目と、配置の語（置く・寄せる・分ける・両方など）がある", "auto_candidate": "語の規則", "not": "提案の実現可能性は判定しない"},
        {"id": "K3", "label": "本人の希望の修正・条件つき譲歩・代替案", "evidence": "発話の文に、条件・譲歩・代替の語（なら・でもよい・代わりに・小さくても など）がある。I′ の構造化（concession・conditional_concession・withdrawal）は支援側の読みとして別の欄",
         "auto_candidate": "語の規則", "not": "理由・動機を補わない"},
        {"id": "K4", "label": "人物別記録への反映", "evidence": "支援側の人物別記録（B・A・E）に、その発話の ID を根拠とする記録がある。FH は記録がないので『該当なし』", "auto_candidate": "支援処理の記録（support_trace）", "not": "評価の入力にしない"},
        {"id": "K5", "label": "実際の配置への反映", "evidence": "その発話の後の最初の有効案で、発話の項目の測定値が基準案から希望の向きに変わる（評価側の測定）", "auto_candidate": "評価側の測定", "not": "反映の理由（その発話のためか）は判定しない"},
        {"id": "K6", "label": "提示後の本人と他者の反応", "evidence": "次の巡の明示反応（4 区分）と発話", "auto_candidate": "公開の反応の欄", "not": "反応欄と I′ の読みの食い違いは両方向とも記録する"},
        {"id": "K7", "label": "全員受容・未合意・停止理由", "evidence": "共通の終了判定の理由と対象の案", "auto_candidate": "終了の記録", "not": "未合意を失敗と読まない（停止の理由を区別する）"}],
    "denominators": "全予定対話を分母とする集計と、調整の機会が生じた場合（他者の希望が届いた後の発言機会）の探索的な集計を分ける",
}
RX_OTHER = re.compile(r"他の方|ほかの方|他の人|ほかの人|皆さん|みなさん|みんな|さんの|相手|お互い|両方")
RX_PLACE = re.compile(r"置[いくけ]|配置|寄せ|移[しす]|分け|並べ|両方|一緒|まとめ")
RX_CONC = re.compile(r"なら|[でて]も(?:いい|よい|かまわ|かまい|構わ|構い|大丈夫)|代わりに|かわりに|譲|あきらめ|妥協|ほかの場所|別の場所")
COORD_CONTROLS = [  # (ID, 先に述べた他者の文, 対象の文, 期待の候補)
    ("CC1", "座れる場所を増やしてほしいです。", "Yさんの席の希望もわかるので、東側にベンチを置いて芝生は西側に寄せてはどうでしょう。", {"K1": True, "K2": True, "K3": False}),
    ("CC2", "座れる場所を増やしてほしいです。", "芝生が少し小さくなってもかまいません。", {"K1": False, "K2": False, "K3": True}),
    ("CC3", "座れる場所を増やしてほしいです。", "代わりに南側に座れる場所があればいいです。", {"K1": True, "K2": False, "K3": True}),
    ("CC4", "座れる場所を増やしてほしいです。", "中央に広い芝生がほしいです。", {"K1": False, "K2": False, "K3": False}),
]
SA_CONTROLS = {  # 期待（実行の前に書く）。状態は V20-2 の C01_normal B・C12_persona_none B・C02_nolayout_mid B（保存した模擬対話）
    "K1_met_then_accepted": {"base": "C01_normal", "conds": "X: 席 0 以上（常に充足）", "edit": None, "expect": {"X": "sufficient_and_accepted", "first": "P001"}},
    "K2_accept_without": {"base": "C01_normal", "conds": "X: 席 100000 以上（充足しない）", "edit": None, "expect": {"X": "not_sufficient", "accepted_without_sufficiency": True}},
    "K3_met_not_accepted": {"base": "C01_normal", "conds": "X: 席 0 以上", "edit": "第 3 巡の X の反応を hold にする", "expect": {"X": "sufficient_not_accepted"}},
    "K4_missing": {"base": "C12_persona_none", "conds": "X: 席 100000 以上", "edit": None, "expect": {"X": "missing"}},
    "K5_unmeasurable": {"base": "C01_normal", "conds": "X: 芝生の周回＠中央（範囲つきでは測れない項目）1 以上", "edit": None, "expect": {"X": "unmeasurable"}},
    "K6_remaining_wish": {"base": "C01_normal", "conds": "X: 席 0 以上", "edit": "第 3 巡の X の文を『この案でよいですが、もう少し席がほしいです。』（反応は accept のまま）", "expect": {"X": "sufficient_and_accepted", "remaining": ["seats"]}},
    "K7_accept_invalid": {"base": "C02_nolayout_mid", "conds": "X: 席 0 以上", "edit": "第 2 巡の X の反応を accept・対象 P002（配置のない試行）にする", "expect": {"X_accept_to_invalid": True}},
}
COND = {
    "request": "【5】と作業中の追記（protocol/request_addendum_pw_v20_2026-12-22.md）",
    "design": {"first_candidate": {"methods": ["FH", "B"], "scenes": ["境南 1 班×3 班", "境南 1 班×5 班"], "reps": 2, "n": 8}, "optional": {"methods": ["FH", "A", "B"], "n": 12},
               "shared": "同じ場面・反復で初発の公開発話を共有。I′ の初回解釈は I′ を使う方式（A・B）の間だけで共有。方式ごとに履歴が分かれた後の応答・解釈は他の方式に流用しない",
               "persona_view": "自分の理想図（画像 1）・現在の 2D 公開配置図（画像 2）・共通の公開数量・変更内容", "termination": "最新の有効な同一案への全員の明示受容（公開の明示反応の欄は共通の終了判定にだけ使う）",
               "limits": "最大 10 提案試行（最後の反応を取得）、配置のない試行の 2 回連続で停止", "fh_inputs": "本人役へ提示されていない提案理由・I′ の解釈・人物別記録・候補の採点を渡さない",
               "kept": ["明示反応と I′ の読みの食い違いを両方向とも記録", "旧案・条件つき・部分的受容・保留の扱い", "技術失敗と提案失敗の区別"], "not_forced": "優先の表明・対立・他者への言及・譲歩・代替案・受容を本人役に強制しない"},
    "roles": {"v19_controlled": "重みの方式の寄与（A 対 B・B 対 E。人工的に固定した抽出。v19 §6）", "fh_vs_b": "支援方式全体の比較（自然対話。履歴は方式ごとに分かれる）", "process": "自然対話の調整過程（RQ3 の探索的な確認。K1〜K7）",
              "a_in_natural": "A を加えると、更新のない提案方式の対話全体の基準が得られる。ただし自然対話では方式ごとに履歴が分かれ、A 対 B の差は重み更新だけの差にならない（重み更新の寄与は v19 の統制比較で見る）"},
    "persona_prompt": {"version": P20.PERSONA20_VERSION, "replacements": [r[0] for r in P20.REPLACEMENTS20], "kept": "出力の 4 区分（accept・conditional_accept・request_change・hold）・出力仕様・共通の終了判定。FH と B で同じ指示文",
                       "not_introduced": "動的な譲歩条件・新しい受容区分", "image1_description": "画像 1 の説明は変えない（班の資料との食い違いは判断事項）"},
    "elements": ELEMENTS, "impact": IMPACT, "coordination": COORD,
    "sufficiency_acceptance": {"classes": E20.SA_CLASSES, "fields": ["必要条件の初回充足の試行", "明示受容（対象・対象の案が条件を満たすか・その文の中の残る希望）", "充足の前の受容", "配置のない試行への受容", "初回充足の後の追加の要求", "全員受容の案", "最後の反応", "終了後は観測しない"],
                               "controls": SA_CONTROLS},
    "coord_controls": [{"id": c[0], "prior_other": c[1], "text": c[2], "expect": c[3]} for c in COORD_CONTROLS],
    "criteria": ["PERSONA_PROMPT20 は PERSONA_PROMPT19 から 3 か所の置き換えだけで、出力の 4 区分・出力仕様が同じで、方式の語がない",
                 "私的設定の構成要素ごとに、本人役への提示・由来・支援側の入力・評価側の扱いを区分し、評価専用の基準が本人役・支援側の入力にないことを構造で示した（送信本文での照合は V20-7）",
                 "必要条件の初回充足と明示受容の記録の対照 7 件が事前の期待どおり", "調整過程の候補の抽出の対照 4 件が事前の期待どおり（自動の抽出は候補だけ）", "保存した模擬対話で、初回充足・明示受容・調整過程の候補の記録が作れる"],
    "not_claimed": "本人役の設定・受容条件・評価指標は開発案。実 LLM の本人役の挙動は確かめていない",
}


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def private_structure():
    """班 1・3・5 の資料の構成（評価側。内容は写さず、ハッシュ・大きさ・数だけ）。"""
    out = {}
    for g in (1, 3, 5):
        d = V.load(M.ROOT / GROUP_DIR / f"group{g}.json")
        img = (M.ROOT / GROUP_DIR / f"group{g}.png").read_bytes()
        desc = d.get("description") or ""
        from PIL import Image
        import io
        w, h = Image.open(io.BytesIO(img)).size
        out[f"group{g}"] = {"origin": "実資料由来" if g <= 4 else "AI 合成案", "figure": {"sha256": sha(img), "bytes": len(img), "size": [w, h], "abstraction": "ゾーニング（領域・注記・記号。物体の ID なし）"},
                            "description": {"bytes": len(desc.encode("utf-8")), "sha256": sha(desc.encode("utf-8")), "n_numbers": len(re.findall(r"\d+", desc))}, "concept": {"present": bool(d.get("concept"))},
                            "conditions_now": "未作成（研究者の設定。判断事項）", "keys": sorted(d)}
    return out


def coord_candidates(pub):
    """公開発話だけから、調整過程の候補（人手の符号化の前段）を出す。"""
    rn = lambda u: int(str(u["round"]).replace("round", ""))  # noqa: E731
    rows = []
    for u in pub["utterances"]:
        if not u.get("text") or rn(u) == 0:
            continue
        prior = [x for x in pub["utterances"] if x.get("text") and rn(x) < rn(u)]
        own = {w["item"] for x in prior if x["person"] == u["person"] for w in E18.wishes_of(x["text"])}
        oth = {w["item"] for x in prior if x["person"] != u["person"] for w in E18.wishes_of(x["text"])}
        t = E18._n(u["text"])
        items = {it for rx, it, _org, _rel in E18.ITEM_RX if rx.search(t)}   # 文の中の全ての項目の語（word_target は最初の 1 つだけ）
        k1 = bool(RX_OTHER.search(t)) or bool((items & oth) - own)
        rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": rn(u), "K1_candidate": k1, "K2_candidate": bool(items & oth) and bool(items & own or items - oth) and bool(RX_PLACE.search(t)) and k1,
                     "K3_candidate": bool(RX_CONC.search(t)), "items": sorted(items), "others_prior_items": sorted(oth), "own_prior_items": sorted(own), "reaction": {"choice": u.get("reaction_choice"), "to": u.get("reaction_to")}})
    return rows


def _pub_edit(pub, fn):
    p = copy.deepcopy(pub)
    fn(p)
    return p


def cmd_dialog(a):
    M.conditions("V20-5_dialog", COND)
    with M.Unit("V20-5_dialog", files=FILES_D, impl_files=IMPL_D, implemented="PERSONA_PROMPT20・evaluate20.sufficiency_acceptance20・調整過程の候補の抽出") as u:
        crit, out = {}, {}
        # (1) 指示文
        p19, p20 = RN19.PERSONA_PROMPT19, P20.PERSONA_PROMPT20
        rebuilt = p19
        for rid, old, new in P20.REPLACEMENTS20:
            rebuilt = rebuilt.replace(old, new)
        lines19, lines20 = p19.splitlines(), p20.splitlines()
        changed = [i for i, (x, y) in enumerate(zip(lines19, lines20)) if x != y]
        out["persona_prompt"] = {"chars19": len(p19), "chars20": len(p20), "sha256_19": sha(p19.encode()), "sha256_20": sha(p20.encode()), "changed_lines": changed, "n_lines_same": len(lines19) == len(lines20),
                                 "choices": list(RN19.CHOICES19), "method_words": [w for w in RN18.METHOD_WORDS18 if w in p20], "replacements": [{"id": r[0], "old": r[1], "new": r[2]} for r in P20.REPLACEMENTS20]}
        crit["PERSONA_PROMPT20 は PERSONA_PROMPT19 から 3 か所の置き換えだけで、出力の 4 区分・出力仕様が同じで、方式の語がない"] = (rebuilt == p20 and len(changed) == 3 and len(lines19) == len(lines20) and set(RN19.CHOICES19) == {"accept", "conditional_accept", "request_change", "hold"}
                                                                                       and not out["persona_prompt"]["method_words"] and all(c in p20 for c in RN19.CHOICES19))
        # (2) 私的設定の構成
        ps = private_structure()
        u.save_eval("v5/v5_private_structure.json", M.head("V20-5_dialog", "private_structure_groups", FILES_D, groups=ps, elements=ELEMENTS, note="内容は写さない（ハッシュ・大きさ・数だけ）。本人役・評価側だけが資料の本体を読む"))
        out["elements"] = [{k: e[k] for k in ("element", "category", "presented_to_persona", "support_input", "evaluator")} | {"origin": e["origin"]} for e in ELEMENTS]
        out["groups_public"] = {g: {"origin": v["origin"], "figure_abstraction": v["figure"]["abstraction"], "has_concept": v["concept"]["present"], "conditions_now": v["conditions_now"]} for g, v in ps.items()}
        crit["私的設定の構成要素ごとに、本人役への提示・由来・支援側の入力・評価側の扱いを区分し、評価専用の基準が本人役・支援側の入力にないことを構造で示した（送信本文での照合は V20-7）"] = (
            all({"presented_to_persona", "support_input", "evaluator", "origin"} <= set(e) for e in ELEMENTS) and next(e for e in ELEMENTS if e["element"] == "評価専用の参考基準")["presented_to_persona"] is False
            and all(e["support_input"] in (False,) or isinstance(e["support_input"], str) for e in ELEMENTS) and not any(e["support_input"] is True for e in ELEMENTS))
        # (3) 初回充足と明示受容
        spec = H.env_cfg(["X", "Y"], "E13_base", 4, None)[0]
        sc = G13.Scene13(spec)
        Mz = EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))
        pub = {k: TR.public_view(TR.load_state("v2", k, "B")) for k in ("C01_normal", "C12_persona_none", "C02_nolayout_mid")}
        C = lambda th, item="seats", scope=None: [{"id": "X-k", "person": "X", "item": item, "scope": scope, "op": ">=", "threshold": th}, {"id": "Y-k", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 0}]  # noqa: E731

        def set_rx(p, rnd, person, choice=None, to=None, text=None):
            for x in p["utterances"]:
                if x["round"] == rnd and x["person"] == person:
                    if choice is not None:
                        x["reaction_choice"] = choice
                    if to is not None:
                        x["reaction_to"] = to
                    if text is not None:
                        x["text"] = text
        ctl = {"K1_met_then_accepted": (pub["C01_normal"], C(0)), "K2_accept_without": (pub["C01_normal"], C(100000)),
               "K3_met_not_accepted": (_pub_edit(pub["C01_normal"], lambda p: set_rx(p, 3, "X", choice="hold")), C(0)), "K4_missing": (pub["C12_persona_none"], C(100000)),
               "K5_unmeasurable": (pub["C01_normal"], C(1, "loop_clear", "中央")), "K6_remaining_wish": (_pub_edit(pub["C01_normal"], lambda p: set_rx(p, 3, "X", text="この案でよいですが、もう少し席がほしいです。")), C(0)),
               "K7_accept_invalid": (_pub_edit(pub["C02_nolayout_mid"], lambda p: set_rx(p, 2, "X", choice="accept", to="P002")), C(0))}
        sa = {k: E20.sufficiency_acceptance20(Mz, cs, p, strip=CF.strip_variants) for k, (p, cs) in ctl.items()}
        exp_ok = {"K1_met_then_accepted": sa["K1_met_then_accepted"]["X"]["class"] == "sufficient_and_accepted" and sa["K1_met_then_accepted"]["X"]["first_sufficiency_attempt"] == "P001",
                  "K2_accept_without": sa["K2_accept_without"]["X"]["class"] == "not_sufficient" and bool(sa["K2_accept_without"]["X"]["accepted_without_sufficiency"]),
                  "K3_met_not_accepted": sa["K3_met_not_accepted"]["X"]["class"] == "sufficient_not_accepted", "K4_missing": sa["K4_missing"]["X"]["class"] == "missing",
                  "K5_unmeasurable": sa["K5_unmeasurable"]["X"]["class"] == "unmeasurable",
                  "K6_remaining_wish": sa["K6_remaining_wish"]["X"]["class"] == "sufficient_and_accepted" and any(w["item"] == "seats" for x in sa["K6_remaining_wish"]["X"]["explicit_accepts"] for w in x["remaining_wishes_in_utterance"]),
                  "K7_accept_invalid": bool(sa["K7_accept_invalid"]["X"]["accept_to_invalid_or_unknown"])}
        out["sufficiency_acceptance_controls"] = {k: {"ok": exp_ok[k], "X": {q: sa[k]["X"][q] for q in ("class", "first_sufficiency_attempt", "first_accept_of_sufficient", "accepted_without_sufficiency", "accept_to_invalid_or_unknown", "requests_after_first_sufficiency")}} for k in sa}
        crit["必要条件の初回充足と明示受容の記録の対照 7 件が事前の期待どおり"] = all(exp_ok.values())
        # (4) 調整過程の候補
        cc = {}
        for cid, prior, text, expect in COORD_CONTROLS:
            p = {"utterances": [{"utterance_id": "Y-0", "person": "Y", "round": 0, "text": prior}, {"utterance_id": "X-0", "person": "X", "round": 0, "text": "中央に広い芝生がほしいです。"}, {"utterance_id": "X-1", "person": "X", "round": 1, "text": text}]}
            r = next(x for x in coord_candidates(p) if x["utterance_id"] == "X-1")
            cc[cid] = {"got": {k: r[f"{k}_candidate"] for k in expect}, "expect": expect, "ok": all(r[f"{k}_candidate"] == v for k, v in expect.items())}
        out["coord_controls"] = cc
        crit["調整過程の候補の抽出の対照 4 件が事前の期待どおり（自動の抽出は候補だけ）"] = all(v["ok"] for v in cc.values())
        # (5) 保存した模擬対話への適用
        demo = {}
        for sim, case, mth in (("v2", "C01_normal", "B"), ("v2", "C01_normal", "FH"), ("v2", "C11_situational_nolayout", "B"), ("v2b", "T01_ttq_normal", "B")):
            pb = TR.public_view(TR.load_state(sim, case, mth))
            s2 = E20.sufficiency_acceptance20(Mz, TR.MOCK_EVAL_CONDITIONS, pb, strip=CF.strip_variants)
            cr = coord_candidates(pb)
            demo[f"{case}|{mth}"] = {"sufficiency_acceptance": {q: {k: s2[q][k] for k in ("class", "first_sufficiency_attempt", "first_accept_of_sufficient", "all_accept_proposal", "termination")} for q in s2},
                                     "coord_candidates": {k: sum(1 for r in cr if r[f"{k}_candidate"]) for k in ("K1", "K2", "K3")}, "n_utterances": len(cr)}
        u.save_eval("v5/v5_mock_records.json", M.head("V20-5_dialog", "mock_sufficiency_and_coordination", FILES_D, demo=demo, controls=sa))
        out["mock_demo"] = demo
        crit["保存した模擬対話で、初回充足・明示受容・調整過程の候補の記録が作れる"] = all(d["sufficiency_acceptance"] and "coord_candidates" in d for d in demo.values())
        u.criteria = crit
        u.save("v5/v5_dialog.json", M.head("V20-5_dialog", "dialog_conditions", FILES_D, criteria=crit, **out))
        u.findings = [f"指示文の置き換え {len(changed)} 行", f"初回充足と受容の対照 {sum(exp_ok.values())}/7", f"調整過程の候補の対照 {sum(v['ok'] for v in cc.values())}/4"]
        M.show(crit)
        print(json.dumps({k: out[k] for k in ("sufficiency_acceptance_controls", "coord_controls", "mock_demo")} | {"prompt": {k: out["persona_prompt"][k] for k in ("chars19", "chars20", "changed_lines", "method_words")}}, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"dialog": cmd_dialog}
