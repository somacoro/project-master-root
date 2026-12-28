"""pw-dev-v31 の事前条件を書く（一度だけ。上書きしない。送信しない）。python-backend/ で PLAZA_API_DISABLED=1 を付けて動かす。"""
import datetime
import hashlib
import json
import sys
from pathlib import Path

P = Path(__file__).resolve().parent
ROOT = P.parents[6]
sys.path[:0] = [str(ROOT / "python-backend"), str(ROOT / "python-backend/analysis")]
import spatial_step2_pw_v31_lib as M  # noqa: E402
from plaza_backend.consensus_w29 import iprime29 as IP  # noqa: E402
from plaza_backend.consensus_w29 import persona29 as P29  # noqa: E402
from plaza_backend.consensus_w31 import persona31 as P31  # noqa: E402

h = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()  # noqa: E731
A, B = P29.PERSONA_PROMPT29.splitlines(), P31.PERSONA_PROMPT31.splitlines()
D = {
 "kind": "prereg_v31", "run_id": "pw-v31-20261224a", "fixed_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
 "label": "v29 の 2 対話と v30 の事後分析を見た後に設計した、最終稿に向けた限定的な追加の観察。独立した検証ではない",
 "status": "準備だけ。研究 API の実送信は未承認（今回の送信の承認額は 0 米ドル）",
 "purpose": "優先関係を伝えやすい教示の下で、公開発話→人物別の比較の抽出→適用→ベイズ更新→配置選択→本人と相手の希望への影響→実際の提示後の反応を追う",
 "not_success_criteria": ["比較の抽出件数", "重みの更新の回数", "配置の変更", "合意（受容）の増加"],
 "known_before": ["v29 の 2 対話（公開発話 28 件・12 選択）では、比較の抽出が 0 件、重み b は全て等重み、双方の受容は 0", "v30 の事後の読み（開発担当の AI）でも、明確な比較・条件付きの許容は 0 件、別解のある発話が 18 件",
                  "v30 の保存表の計算では、比較が 1 件入ると第一候補が変わりうる時点があった", "この文書を書く時点で、v31 の実対話は 1 件もない"],
 "change": {
  "what": "本人役の指示文の 2 か所だけ（persona31.REPLACEMENTS31）",
  "lines_before": [x for x in A if x not in B], "lines_after": [x for x in B if x not in A],
  "prompt_sha256": {"before_v29": h(P29.PERSONA_PROMPT29), "after_v31": h(P31.PERSONA_PROMPT31)},
  "kept": ["無理な対立・譲歩・数量・同じ配置・追加の要望・受け入れを求めない条件", "発言は 1〜3 文、話すことがなければ null", "順位の欄の説明文（この順序だけから新しい必須条件を作らない など）", "出力の形・反応の欄・受け入れの方針", "私的資料・順位・図・公開の場面"],
  "not_done": ["比較の表現の強制", "発話の形式の指定", "私的な順位の機械的な公開", "支援側からの優先順位の質問"],
  "note": "『無理に～優先順位を付けたり～する必要はありません』の列挙から優先順位の部分だけを除いた。追加文は依頼の原文のまま（改行だけを詰めた）"},
 "fixed": {
  "dialogues": {"d5": "境南 1 班×5 班、1 対話、最大 6 提案", "d3": "境南 1 班×3 班、1 対話、最大 6 提案"}, "start": "新しい初発から。v29 の発話・応答・提案を引き継がない",
  "method": "v29 の改訂方式 B（D3）。consensus_w29 の解釈・記録・評価・重み・選択・進行・送信を変えずに読み込む。v30 の F1・F2 は実対話に接続しない",
  "same_as_v29": ["研究用のゾーニング図", "利用目的・計画案の文", "私的な順位（v29 の設定ファイルを読む）", "公開環境・編集の権限・候補集合 CS2", "モデル gpt-6.2-sol", "本人役 low・出力上限 1,000・画像 2 枚", "I′ medium・出力上限 8,000・画像 0 枚", "service_tier default", "I′ の指示・語彙", "終了条件"],
  "i_prompt_sha256": h(IP.SYSTEM_PROMPT29), "FH": "実行しない"},
 "comparison_scope": {
  "reference": "v29 の 2 対話（nd29-d5-20261224a・nd29-d3-20261224a）は参照条件。同じ日の別の時刻に、教示だけが違う設定で 1 本ずつ実施した既存の記録",
  "say": ["v31 の 2 対話で何が述べられ、抽出・適用・選択・反応でどう扱われたか", "同じ履歴・同じ候補で、比較と補正の有無を替えた時の計算上の差", "v29 の 2 対話との、件数・内容の記述的な違い"],
  "not_say": ["教示の効果（各条件 1 本ずつで、無作為割付でも同時の比較でもなく、発話の揺れと分けられない）", "人の参加者が同じように優先を述べること", "方式の一般的な優劣・合意の改善", "I′ の抽出精度"],
  "note": "v29 との比較に使う発話の読みは、v30 で固定した注釈（同じ開発担当の AI）。区分の名前は違うが、比較と数える条件は v30 の A・B と同じにした"},
 "judgment": {
  "unit": "1 発話の中の 1 つのまとまり。1 発話に複数の行を作ってよい。どの区分にも当たらない発話は none を 1 行",
  "kinds": {
   "direct_comparison": "直接的な項目間比較。話者自身の言葉に、2 つの項目を比べる表現がある（A より B、A でなく B を優先、いちばん大切なのは A で B はその次 など）。相手の項目が文中に特定できない『A が一番大事』だけなら undecidable_or_multiple とし、特定できない側を書く",
   "indirect_comparison": "間接的な項目間比較。一方は控えめ・減ってもよい・なくてもよいと述べ、かつ、他方は譲れない・困る・外せないなど、通常の希望を超える強さを述べる。一方が通常の希望だけの時は undecidable_or_multiple",
   "conditional_concession": "条件付きの譲歩・許容。一方の減少や変更を認める表明（〜なら減ってもよい、〜してもかまわない）。交換の相手がある時は preferred と over を書き、ない時は over だけを書いて preferred に『なし』と書く",
   "both_or_maintain": "両立の要求・維持の要求（〜を残したまま〜を、〜せずに〜を）。比較に数えない",
   "order_or_this_time": "操作の順序・今回限りの要求（まず、次は、今回は〜を置いて）。項目どうしの重要度を述べていなければ比較に数えない。『今回は A より B を優先』のように 2 項目を比べていれば direct_comparison とし、period を this_turn にする",
   "undecidable_or_multiple": "判定不能、または複数の読みが成り立つ。成り立つ読みと、決められない理由を書く。比較に数えない",
   "none": "希望・肯定・再要求・受容などだけで、上のどれにも当たらない"},
  "counted_as_comparison": ["direct_comparison", "indirect_comparison"],
  "not_evidence_of_priority": ["希望の列挙", "言及の順番", "繰り返し・再要求の回数", "肯定・維持だけ", "『まず』『次は』だけ", "強い語が 1 つの項目に付いただけ"],
  "fields": ["utterance_id", "kind", "span（原文のまま）", "preferred", "over", "scope（場所。述べていなければ『なし』）", "period（persistent・this_turn・conditional・unknown）", "alt（別の読み）", "reason"],
  "allowed": "当該発話と、本人がその時点までに見た公開の発話・反応の欄・案の変更文・公開の数値・公開の配置図（compare の packet が作る束）",
  "not_allowed": ["同じ巡の相手の発話", "後の巡の発話・反応・案", "I′ の応答・人物別の記録・重み・採点・選択の理由", "私的な図・資料・順位"],
  "judge": "開発を担当した AI（Claude）1 名。独立した人手の評価ではない。盲検でもない（開発の過程で、教示の変更・私的な順位の設定・方式の中身・v29 と v30 の結果を知っている。実行の管理のために、対話の終わり方・試行数・費用は判断の前に知りうる）",
  "order": "束を作る→判断を書く→judge で一度だけ固定する→その後に抽出・選択の分析（compare の run）を作る。固定の後に読みを変えたい時は、元の判断を残して事後の別解として足す"},
 "extraction_check": {
  "chain": ["I′ の原応答（type・span・comparison・persistence・condition_text・change_marker）", "受け側の扱い（used・held・rejected と理由）", "人物別の記録（継続の比較・当巡の優先・譲歩、状態、向き、有効期間、根拠の発話）", "重みの計算に渡った比較（applied／held と理由）"],
  "classes": ["一致（項目の対・向き・有効期間が合う）", "項目か向きか期間が違う", "判断では比較だが抽出されていない", "判断では比較でないが抽出された", "抽出されたが、受け側で退けられた・保留された", "記録されたが、評価の項目になく重みに入らない"],
  "judged_undecidable": "判断が undecidable_or_multiple の発話から比較が抽出された時は、誤りとも一致とも数えず、別に示す"},
 "private_priority_check": {
  "where": "評価側だけ（protocol/evaluator_only・runs の evaluator_only）。支援側・本人役・判断の束に戻さない",
  "rule": "公開発話の比較の両方の項目が、v29 で固定した評価仕様（eval_priority_v29.json）の順位つきの 2 つの希望に、親項目と範囲の両方で対応する時だけ、向きの一致・不一致を判定する。片方だけの対応・関連する項目だけの対応・範囲の違い・範囲が決まらない時は『対応不能』と理由を書く",
  "limit": "私的な順位は研究者が置いた役柄の設定で、実際の班の重要度ではない。一致は公開された内容が設定に沿ったことだけを示す"},
 "four_conditions": {
  "conditions": {"A": "等重み", "B": "ベイズ更新だけ", "A+R": "等重み＋再要求の補正", "B+R": "ベイズ更新＋再要求の補正（実対話の条件）"},
  "switch": "重みの計算（base_weights・adjust）に渡す比較の一覧を空にするか、係数 λ を 0 にするかだけ。A・A+R も、B と同じ計算経路（posterior13、格子 0.1・β=1、10 桁の丸め）に空の比較を渡す",
  "held_constant": ["原発話", "I′ の応答と解釈", "人物別の希望", "評価の項目（条件付きの譲歩による緩和を含む）", "候補集合", "幾何の制約", "明示の必須", "名指しの操作の未達数", "満足度", "再要求の元の根拠 r", "集約", "編集のペナルティ", "丸め", "同点の規則"],
  "formula": "w_i ∝ b_i(1+0.25 r_i)。b と w を別々に保存する",
  "drop_rule": "比較の向きを守る補正の除外は、条件ごとに計算し直す。比較のない A+R では除外は起きない。元の r・実際に使った r・除外の理由・元から同率か逆向きの組を保存する",
  "first": "B+R で、保存した全候補の F+M・順位・満足度・効用・測定値・候補 ID・第一候補・重みを再現する。再現できない時点では方式差を確定せず、原因と影響を書く",
  "points": "比較が 1 件以上、重みの計算に渡った全ての選択（以前の発話の継続する比較を含む）。渡っていない選択は、4 条件の対象でないと書き、再現の確認だけを行う",
  "pairs": {"A→B": "ベイズ更新の有無（補正なし）", "A+R→B+R": "ベイズ更新の有無（補正あり）。補正の除外規則の影響を含む", "B→B+R": "再要求の補正の有無（比較あり）", "A→A+R": "再要求の補正の有無（比較なし）"},
  "record_separately": ["比較の適用・保留（件数と理由）", "基礎重み b の数値差（絶対差が 1e-9 を超える項目）", "補正後の重み w の数値差（同じ）", "F+M・順位が変わった候補数", "第一候補の変化"],
  "two_persons": "二人の比較が同時に使われた時点では、差を一人に帰属させない。その時点で第一候補が変わり、人物ごとの説明が要る時だけ、保存した同じ候補で一人ずつ比較を外す事後の確認（compare の off）を検討する。行ったかどうかと理由を書く",
  "limit": "同じ履歴での 1 回の選び直し。条件を替えた時の後の対話・未提示の案への反応は分からない"},
 "denominators": {
  "utterances": "本人役の発話（発話なし・技術失敗は別に数える）", "comparisons": "公開発話で表明（判断）・I′ で抽出・人物別の記録・重みの計算に渡った・適用された・保留された を別々に数える",
  "selections": "案を選んだ時点（配置なしの試行を含む）", "four_conditions": "比較が重みの計算に渡った選択", "last_reaction": "最後の案への反応は記録するが、その後に選択がないので、選択への寄与の分母に入れない",
  "zero_cases": "比較が表明されない・解釈できない・評価の項目がなく保留された場合も、件数 0・理由つきで結果に残す"},
 "effects": {
  "per_item": "編集前の案（基準案）と比べ、その人の公開の希望の項目・範囲の生の量が、求めた向きに変わったら改善、同じなら維持、逆なら悪化。満足度と物理量を併記し、十分性・利用目的の達成とは別に書く",
  "priority_item": "公開発話の比較で優先された側の項目。私的な順位は使わない",
  "utility": "2 つの案の推定効用は、同じ時点・同じ評価・同じ重みで比べる。B+R の重みでの値を主に使い、他の条件の重みでの値も、どの重みか書いて併記する。推定効用は計算上の値で、本人の満足ではない",
  "why_not_chosen": ["測定不能", "候補集合の中に改善がない", "改善する候補はあるが、幾何か明示の必須で外れる", "名指しの操作の段で下になる", "F+M（評価）で下になる", "編集数・同点の規則で下になる"],
  "reactions": {"accept": "反応の欄が accept で、対象が最新の有効案", "conditional": "conditional_accept", "re_request": "前に述べた項目・範囲の希望を、提示の後に再び求めた", "alternative": "前に述べていない別の変更を求めた", "concession": "判断で conditional_concession とした発話"},
  "not_inferred": "提示していない案への反応・受容",
  "no_priority_stated": "優先の表明がない対話でも、公開の希望ごとに、初期の配置と最後の有効案の量、残った希望を示す"},
 "concession_rule": {
  "live": "実対話は v29 のまま。譲歩の後の言い直しで譲歩が失効しない既知の不備があることを承知で使う",
  "when": "条件付きの譲歩が抽出され、後の発話で同じ人が同じ項目を言い直した時だけ、人物・項目・場所・有効期間・解除の根拠を公開発話で確認し、その時点の保存結果で F1（v30。親項目の単位）を入れた時との差を見る（compare の f1）",
  "report": "不備が選択に影響した可能性のある時点と、その後の履歴への影響を書く。成功例を得るための再送はしない"},
 "stop": {
  "immediately": ["情報境界の違反", "承認・実行 ID・設計・実装の不一致", "費用・試行・論理呼び出しの上限を超えるおそれ", "予期しない実装の例外", "台帳・送信・精算の不一致"],
  "budget_rule": "A（送信の前に最大額を予約し、上限を超えるなら送らない）", "attempts": "各呼び出し最大 2 試行。SDK の自動再試行なし。課金不明は最大額で留保し、同じ呼び出しを送り直さない。課金不明が通算 2 件で止める",
  "technical_failure": "その対話を技術的に未完了として終え、差し替えない。未完了は受容・配置なしに読み替えず、別に数える"},
 "dialogue_end": ["最新の同じ有効案への双方の明示の受容", "配置のない試行が 2 回連続", "最大 6 回の提案試行の後の最後の反応"],
 "second_dialogue": {
  "order": "d5（1 班×5 班）→ d3（1 班×3 班）",
  "all_required": ["第 1 対話が、決めた終わり方のどれかまで進み、停止の記録がない", "台帳・送信・精算の照合が全て合い、課金不明が 0", "保存物の走査（情報境界）と、本文の公開履歴の照合が合格", "全ての試行に、状態・採点表・配置図が揃う", "保存した採点と第一候補を、保存物から再現できる", "実装・設定が第 1 対話と同じ", "第 2 対話の見込みが上限の中"],
  "not_used": ["受容の有無", "比較・重みの更新の有無", "配置の良し悪し", "発話の内容", "日時・速報の完成（v29 の条件は流用しない）"],
  "if_fails": "第 2 対話を始めず、原因と影響を記録して著者に報告する。条件を合格の側に緩めない"},
 "after": "比較・更新・配置の変化・受容が 0 件でも、固定した 2 対話と照合で終える。結果を理由にした追加の対話・教示の調整と再実行・新しい改善版の開発はしない",
 "candidate_limits_not_approved": {"per_dialogue": {"logical_calls": 28, "attempts": 56, "usd": 4.0}, "total": {"logical_calls": 56, "attempts": 112, "usd": 8.0}, "note": "実施の候補。新しい承認の本文が保存されるまで、承認記録を作れない。v29 の承認・実行 ID・残額は使わない"},
 "candidate_run_ids": {"d5": "nd31-d5-20261224a", "d3": "nd31-d3-20261224a"},
 "sources": {"request": "protocol/request_pw_v31_2026-12-24.md", "priority_setting": "../v29/protocol/persona_and_evaluator_only/persona_priority_v29.json（読むだけ）", "eval_spec": "../v29/protocol/evaluator_only/eval_priority_v29.json（読むだけ）", "v30_annotation": "../v30/（判断の基準は prereg_stage1_v30.json）"},
}
p = P / "prereg_v31.json"
if p.exists():
    raise SystemExit("すでにある。上書きしない")
txt = json.dumps(D, ensure_ascii=False, indent=1) + "\n"
M.check_normal(txt, "prereg", p.name)
p.write_text(txt, encoding="utf-8")
g = hashlib.sha256(p.read_bytes()).hexdigest()
(P / "prereg_v31.sha256").write_text(f"{g}  prereg_v31.json\n", encoding="utf-8")
if not M.POSTHOC.exists():
    M.POSTHOC.write_text(json.dumps({"kind": "posthoc_additions_v31", "prereg_sha256": g, "note": "事前条件の後に足した・変えたこと。元の記録は書き換えない", "entries": []}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(g, D["fixed_at"], len(D["change"]["lines_before"]), len(D["change"]["lines_after"]))
