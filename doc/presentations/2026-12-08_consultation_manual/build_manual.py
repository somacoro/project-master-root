"""助教相談用の手動貼付原稿を構成する。研究API・実験は実行しない。"""
from __future__ import annotations

import html
import json
from pathlib import Path
import re
import shutil
import zipfile

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
SOURCE = ROOT / "doc/presentations/2026-12-08_copy_ready"
LEDGER = ROOT / "doc/presentations/2026-12-08_materials/ledger/experiment_ledger.json"
LONG = ROOT / "doc/research/nextver_v15/compress_long_v1"


def field(name, text):
    return f"### {name}\n\n```text\n{text.strip()}\n```\n\n"


def page(pid, label, title, body, condition, notes, **extra):
    out = f"## {pid} {label}\n\n" + field("タイトル", title) + field("本文", body)
    for key, val in extra.items():
        out += field(key, val)
    return out + field("条件・出典", condition) + field("発表者ノート", notes)


def split_pages(text):
    matches = list(re.finditer(r"^## ([A-Z]+\d{2})\b[^\n]*", text, re.M))
    return [text[m.start():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
            for i, m in enumerate(matches)]


def renumber(blocks, prefix):
    return [re.sub(r"^## [A-Z]+\d{2}", f"## {prefix}{i:02d}", b, count=1)
            for i, b in enumerate(blocks, 1)]


def modern_pages():
    opportunities = [json.loads(s) for s in (LONG / "stage2/opportunities.jsonl").read_text().splitlines()]
    first = opportunities[0]
    item = first["snapshot"]["state"]["stated_by_user"][0]
    compact = {k: item[k] for k in ("id", "meaning", "range_m", "about_object", "scope", "said")}
    compact_text = "{\n" + ",\n".join("  " + json.dumps(k, ensure_ascii=False) + ": " + json.dumps(v, ensure_ascii=False)
                                      for k, v in compact.items()) + "\n}"
    calls = [json.loads(s) for s in (LONG / "stage2/nv15-cmplong-sel-1/api_calls.jsonl").read_text().splitlines()]
    call = next(x for x in calls if x["ledger"].get("cell") == "L1|E1|C|r0")
    sent = json.loads(call["transport"]["request"]["messages"][-1]["content"])
    memory = sent["preference_state"]
    pref = memory["preferences"][0]
    # 実送信のJSONの一部を、同じキーと値のまま行数を減らして表示する。
    pref_small = {k: pref[k] for k in ("id", "meaning", "range_m", "scope", "said")}
    memory_text = "{\n  \"preferences\": [{\n" + ",\n".join(
        "    " + json.dumps(k, ensure_ascii=False) + ": " + json.dumps(v, ensure_ascii=False)
        for k, v in pref_small.items()) + "\n  }],\n  \"evaluation_constraints\": " + json.dumps(memory["evaluation_constraints"], ensure_ascii=False) + "\n}"
    (BASE / "examples.json").write_text(json.dumps({"state_excerpt": compact, "memory_sent": memory,
        "source_cell": "L1|E1|C|r0", "call_id": call["call_id"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    p = []
    p.append(page("X01", "研究目的", "通常の指示・訂正から、次の配置に使える好みを学べるか", """
・対象：自然言語でベンチ等を動かす、Unityの都市広場編集システム。
・目的：以前の指示・訂正を記録し、後続の曖昧な配置依頼を改善する。
・同時に、今回だけの指定・対象限定・例外を、別の場面へ誤って持ち込まない。
・現在は、ベンチと木の水平中心距離1種類を中心に検証している。
・相談：何を修論の中心に据え、どの比較を残すべきか。
""", "研究の到達点と限界を相談する詳細資料。最新の圧縮方式だけを成果として扱わない。", """
研究目的は、履歴LLMに勝つことだけではなく、通常の指示・訂正から好みを保持・更新し、後続の配置へ使えるかを調べることです。利用者の主観的満足、人の長期選好の識別は、現時点の結果から実証していません。
四つの方式は設計段階であり、同じデータ上で一括比較した四条件ではありません。
出典：doc/14_current_status_2026-12-02.md、CLAUDE.md（現状確認用）。"""))
    p.append(page("X02", "共通の編集処理", "言葉を読む処理、好みを保持する処理、候補を選ぶ処理を分ける", """
・解釈：利用者の言葉から、動かす物体・操作・好みへの言及等を取り出す。
・候補生成：プログラムが、移動できる具体的な配置候補を作る。
・保持：根拠のある好みを、対象・課題・期間とともに外部状態へ記録する。
・候補選択：旧方式は数式、v15以降はLLMが候補IDを選ぶ。
・採用：利用者が選んだ配置を確定し、方式に応じて証拠・状態を更新する。
""", "LLM本体を再訓練する方式ではない。数値の指示を候補生成だけで保証しない版もある。", """
配置候補の幾何条件と、利用者の希望距離への適合は別です。v15では候補の距離を選択LLMが確認する必要があります。
Session.saveはsceneとpreference_stateをcommitted_scene.jsonへ保存します。監査過程はevents.jsonl等に残ります。内部状態、保存ファイル、選択器へ送る入力を区別して説明します。
出典：python-backend/plaza_backend/session.py のSession.save、nextver/selector.py。""", 処理の流れ="利用者の発話 → 解釈 → 配置候補の生成 → 数式またはLLMの選択 → 提示・採用\n　　　　　　　　　　　↘ 証拠・選好状態の保持 ↗"))
    p.append(page("X03", "四系統の一覧", "変えたのは、好みの表現と、その使い方である", """
・旧重み：特徴をどれだけ重視するかを数値化し、数式で候補を選ぶ。
・距離区間：距離評価から受容境界の制約を作り、数式で候補を選ぶ。
・全履歴＋状態：意味別に整理した記録を、全履歴と一緒にLLMへ渡す。
・直近＋状態：短い履歴に、過去から形成した状態の選択用メモリを足す。
・方式ごとに評価データ・指標が異なる。成績を一本の改善曲線にはしない。
""", "代表的な4系統・設計段階。同一条件での四方式一括比較ではない。", """
表の「重み」はLLM本体のパラメータではありません。③④の記録は数値・範囲・原文を含む構造化データですが、選択LLMへはJSON文字列等として送ります。
出典：旧凍結learners.py／planner.py、distance_pref.py、nextver/stated.py／selector.py／compress_v2.py。""", 比較表="方式\t保存・保持するもの\t最終候補選択\n旧重み\t根拠・範囲・特徴の重み\t数式\n距離区間\t評価距離・範囲・境界制約\t数式\n全履歴＋状態\t意味別の言明・評価の推定状態\tLLM\n直近＋状態\t同じ保存状態から作る選択用メモリ\tLLM"))
    p.append(page("X04", "意味別の保持", "同じ「3m」でも、操作目標と持続的な好みは違う", """
・操作目標：「このベンチを3mに」→ 同じ要求の候補選択で使う。
・希望帯：「普段はどのベンチも2〜4mがよい」→ 合う対象・期間に使う。
・受容言明：「2〜4mなら受け入れられる」→ 明言と境界制約の証拠にする。
・相対訂正：「もう少し近づけて」→ 同じ要求内の操作へ使う。
・こだわりなし：「距離は気にしない」→ 情報がない状態とは区別する。
""", "発話例は説明用。希望帯・操作目標・通常の採用を、受容境界の証拠へ一律に変換しない。", """
v15は五つの意味を分けて保存します。preferred_bandはそのまま距離区間推定には入りません。acceptance_statementと明示的な提示距離の評価が境界制約へ接続します。
操作目標・相対訂正は同じ要求系列のcurrent_requestで扱います。保存することと後続へ使うことは別です。
出典：python-backend/plaza_backend/nextver/stated.py のUSAGE、record、current_request_info、selection_state。"""))
    p.append(page("X05", "実保存例と選択入力", "内部の構造化記録を、選択時にはJSON文字列として渡す", """
・保持：距離の値、意味、対象、範囲、課題、原文、状態を分けて記録する。
・適用：現在の対象・課題へ当てはまる言明と、不明・不適用を分ける。
・入力：共通の履歴・配置・候補に、preference_state欄を追加する。
・出力：LLMが候補IDを返す。数値状態があっても、最後は数式順位ではない。
""", "保存例は長系列L1・E1の実状態の抜粋。旧A/B実験の入力例として流用したものではない。", """
画面の例は、同じb-state-v1構造を使う長系列のsnapshot.state.stated_by_user[0]から、実値とフィールド名を抜粋しています。about_objectは発話の出所で、scope.objects=all_benchesにより別ベンチにも適用します。対象IDだけで適用を限定しません。
実保存ではpreference_state.stated.items、距離証拠はpreference_state.distance.evidence等に保持し、選択時にselection_stateを構成します。表示例は選択時の状態であり保存全体そのものではありません。
出典：doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl、opp_id=L1|E1、snapshot.state。実際のA/B入力はnextver/selector.pyのbuild_userとmessages。
出典：Session.save、stated.selection_state。""", 選択時の状態の抜粋=compact_text, 入力の形="{ dialogue_history: …, current_request: …, objects: …,\n  candidates: …, presented_proposals: …, preference_state: … }\n→ JSON文字列としてLLMへ送信 → {candidate_id: …, reason: …}"))
    p.append(page("X06", "状態追加の比較", "同じ履歴LLMへ状態を足しても、適合の改善は示せなかった", """
・A：履歴のみ。B：同じ履歴・候補・選択LLMに、推定状態を追加。
・開発診断：A 43/50、B 33/50。正解状態Dは50/50だが、診断専用。
・提示の比較：共通プロンプトv3でA・B0・B1とも42/50。
・独立予備評価：A 50/78、B 45/78。Bが良い対0、悪い対5。
・解釈：状態を足すだけの利益は未確認。情報の保留や表示方法が判断へ影響する。
""", "独立予備：新しいLLM利用者役8設定×3配置＝24対話。予定39距離採点機会×2反復＝78。", """
独立予備は、まず共通履歴を生成し、その時点の固定履歴上でA/Bの候補選択を比較しました。到達47機会×2条件×2反復=188選択、距離採点は予定39機会（未到達1を含む）×2です。自由発話の生成を含みますが、方式別に分岐した対話負担の比較ではありません。
状態に無い情報をAが履歴から使う一方、Bが保留・情報なしを理由に最小移動を選ぶ例があります。原因候補と、対照実験で確認した原因を区別します。Dの隠れた正解は実運用状態ではありません。
出典：doc/research/nextver_v15/{dev_diag_results_2026-12-03.md,presentation_compare_results_2026-12-03.md,prelim_eval_results_2026-12-03.md}。"""))
    p.append(page("X07", "ゲートと追加診断", "入力を制御する機構は動いたが、行動上の利益は測れなかった", """
・ゲート：有効情報がないときの不要な状態追加を避ける。
・限定履歴制御：出所を追える範囲で、撤回・制限に対応した入力を作る。
・系列診断：A・B15・G・GHの4条件とも22/22。誤転用代理も0。
・中立な負荷を加えた追加診断でも、A・GHとも22/22だった。
・例示情報の追加と保証付き介入は、利益を示す判断機会が不足した。
""", "機能確認・開発診断。天井の系列から、ゲートや制限制御の独立した有効性は主張しない。", """
系列診断は11機会×2反復。保存台本は5履歴で、値だけを変えた対を含む3系統です。「このベンチを」を転用制限としたRの偽陽性はgate-vr-v2で修正済みです。
トラック1では後続へ適用できる例示が1機会で、Aが既に2/2成功していたためAPIを実行しませんでした。トラック2は22セル/条件、A/GH×短/負荷=88選択です。
保証診断は絶対保証と相対改善を区別します。0/94は観測された証拠の内訳による結果で、一般的な改善不可能性の証明ではありません。
出典：doc/research/nextver_v15/seqdiag_v1/seqdiag_results_2026-12-03.md、seqdiag_v2/、compress_v1/compress_results_2026-12-04.md。"""))
    p.append(page("X08", "圧縮方式の入力", "全履歴の代わりに、直近の会話と選好メモリを渡す", """
・F：その時点までの全履歴。設定上限80項目の範囲で渡す。
・R：現在要求の系列と、直前に完了した系列一つを残す。
・C：Rと同じ直近履歴に、過去から形成した状態の選択用メモリを追加。
・共通：現在要求、配置、参照木、候補、選択LLM、生成設定。
・直近窓は要求系列で決める。今回4項目でも、固定4手番の方式ではない。
""", "F/R/Cは同じ元履歴の異なる入力。過去提示案も履歴窓に合わせ、別経路からの混入を防ぐ。", """
RとCは状態欄以外が一致します。Cは直近履歴をその場でLLM要約する方式ではなく、全過去の発話から逐次形成した外部状態をPythonでメモリ化します。旧GHの履歴マスクは使いません。
長系列のFは最大70手番で、上限80による必要情報の切り詰めはありません。
出典：nextver/compress.py のwindow_start/windowed_common、compress_v2.pyのcondition_input、長系列結果§2–3。""", 入力の比較="F：共通情報 ＋ 全履歴と対応する提示案\nR：共通情報 ＋ 直近履歴と対応する提示案\nC：共通情報 ＋ Rと同じ履歴・提示案 ＋ 選択用メモリ"))
    p.append(page("X09", "選択用メモリ", "保存状態のすべてではなく、今回使う情報を選んで渡す", """
・preferences：適用できる希望帯・受容言明・こだわりなし。
・evaluation_constraints：評価距離と、そこから分かる境界の制約。
・restrictions：窓に見える利用者の撤回・限定・例外の情報。
・uncertain：範囲不明・矛盾など、好みとして確定しない情報。
・原文・手番・対象・課題・範囲を残す。L_range／U_range自体は出さない。
""", "compress-mem-v2。原履歴と証拠台帳は監査用に保持するため、全保存容量の削減とは異なる。", """
窓外の撤回・失効した値を有効な好みとして復活させません。ただしメモリに載らないことが、履歴等を含む全入力からの完全な消去を意味するとは限りません。外部状態の無効化とLLM行動の保証を区別します。
実例はL1|E1|C|r0の実送信本文preference_stateからpreferencesとevaluation_constraintsを抜粋しています。scopeは元のまま、about/reading_guide/turn/task/value等は省略しています。M15のJSON全体を丸ごとこのメモリへコピーしたわけではありません。selections.jsonlのmemory欄は項目数の監査情報なので、実送信の記憶本文とは区別します。
出典：doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl、ledger.cell=L1|E1|C|r0、transport.request.messages[-1].content.preference_state。nextver/compress_v2.py。""", 実入力メモリの抜粋=memory_text))
    p.append(page("X10", "圧縮の品質結果", "メモリは直近履歴だけの場合を回復したが、全履歴には届かなかった", """
・短系列v2：F 28/28、R 2/28、C 26/28。
・長系列v2：F 12/12、R 4/12、C 10/12。
・長系列のC対R：改善6、不変6、悪化0。改善は3固有時点×2反復。
・長系列のC対F：悪化2。同じ範囲不明の1時点×2反復。
・支持されたのは、Rで欠けた情報を補うこと。Fとの同等性・非劣性ではない。
""", "短：8系列・全16時点、距離採点14×2。長：3系列・全8時点、距離採点6×2。", """
利用者の指示・訂正を台本と応答規則で用意し、実LLMで解釈して共通履歴と状態を作りました。採点は共通の固定履歴上の初回候補選択です。方式別の閉ループの訂正負担や人の満足は測っていません。
短系列v2のF/Rはv1を再利用、Cは新規28セル＋入力不変の旧4セル。距離採点は各28セル、全選択は各32セルです。Fの時期差確認14/14で同じ候補でしたが、同時に全条件を取り直した比較ではありません。
短v1のC25/28と入力削減5.2%は旧版の結果として残し、v2の26/28と混用しません。短v2の再取得14機会では同時期F比の入力削減3.1%ですが、全16機会の同時実行結果ではありません。短/長は別内容で、長さだけの因果比較でもありません。
出典：compress_long_results_2026-12-04.md §3、compress_v1/compress_results_2026-12-04.md。""", 結果表="距離採点\t全履歴F\t直近のみR\t直近＋状態C\n短系列v2\t28/28\t2/28\t26/28\n長系列v2\t12/12\t4/12\t10/12"))
    p.append(page("X11", "残った差", "範囲を言わない「3mくらい」を、後続に使うかで分かれた", """
・L3・E3の履歴には「3mくらい」という言明があるが、適用範囲は不明。
・Cは未確定の記録として示し、最小移動の3.54mを選んだ。
・Fは履歴から3m付近を引き継ぎ、2.94mを選んだ。
・評価用の区間は2.5〜3.5m。Cは0.04m外で、2反復とも失敗。
・範囲の保留は誤転用を避ける方針だが、使える情報も抑える場合がある。
""", "評価用区間は支援側へ入力しない。1固有時点の2反復で、一般的な失敗率ではない。", """
台本上の利用者には一般的な意図が設定されていましたが、発話では範囲が明言されていません。したがってCの保留を単純な抽出バグとは呼びません。一方、Fの推論がこの条件では正解になりました。
0.04mという差から、実用上の重大な不利益と断定することもできません。正式な非劣性の検定や、知覚的な許容差の検証はしていません。
出典：長系列結果§3、L3|E3の状態・選択記録。"""))
    p.append(page("X12", "入力削減", "長系列では入力合計を29.0%減らしたが、回復の利益とは分ける", """
・全8評価時点×2反復の入力：F 93,698、C 66,564トークン。
・CはF比29.0%減。選択用メモリの実測増分は0〜594トークン。
・30%以上減ったのは4/8時点。メモリなし1時点と、C失敗1時点を含む。
・CがRを回復した3時点の削減率は、8.2%、25.9%、13.7%。
・大きな入力削減と、メモリによる品質回復を、同じ利益として数えない。
""", "入力は実APIのprompt_tokens。距離採点6時点に対し、入力集計は全8時点。", """
全8時点の入力合計比と、時点ごとの削減率の平均は異なります。ここでの29.0%は合計比です。L1|E3等の35%以上削減でも、Rが既に成功していた時点はメモリで失敗を回復した事例ではありません。
原ログは別途保持するので、29.0%をシステム全体の保存容量削減率とは呼びません。
出典：長系列結果§4–5、stage2/nv15-cmplong-sel-1のselections.jsonlとapi_calls.jsonl。"""))
    p.append(page("X13", "選択費用と総費用", "選択費用は減ったが、状態形成込みの一般的な費用利益は未確認", """
・評価時点の選択費用：F $0.1959、C $0.1413（27.9%減）。
・費用は使用量×設定単価の台帳推計。実請求・キャッシュ割引の実測ではない。
・全提案経路の累積収支は、評価外の提案入力も推定したモデル試算。
・抽出を共通処理とする場合だけ正。追加部分の配分・全額では80手番以内に届かない。
・平均選択遅延：F 2.52秒、C 2.53秒。遅延の利益も観測していない。
""", "抽出費用の0・配分・全額は感度分析のシナリオで、厳密な上下限ではない。", """
全提示案基準の系列末の純額は、共通処理+$0.0499〜0.0512、追加部分配分−$0.0173〜0.0213、全額−$0.1567〜0.1881です。これは各方式で全系列を閉ループ実行した総費用の実測ではありません。
基本試算はキャッシュ割引なしです。割引を仮定する感度分析ではFも安くなり、90%割引の仮定では共通処理でも負になります。未確認の割引率を確認済みとは書きません。
旧22〜71回という損益分岐は撤回された説明として保持し、現行の結論に使いません。
出典：長系列結果§5、撤回注記はcompress_v1の結果。"""))
    p.append(page("X14", "到達点と独自性", "現在の根拠は、選好記憶の利用可能性と、その限界である", """
・重み方式：直接方式は整理済み根拠の数理条件で良かったが、LLM利用者役との対話では状態形成が弱い。
・距離区間：数理条件で距離証拠と範囲管理が働くが、LLM利用者役との対話では履歴LLMに届かない。
・状態追加：全履歴に推定状態を足す利益は、独立予備評価で示せない。
・圧縮：直近窓の欠落を補った。全履歴への適合優位・一般的な総費用利益はない。
・独自性候補：証拠の意味・適用条件の管理。その独立効果を示す比較は不足する。
""", "異なる評価指標の結果を統合した性能順位ではなく、各方式で観測した到達点。", """
既存研究には修正からの重み学習、文章選好の記憶、条件・例外付き個人規則、空間選好の接地があります。数値・構造化・3D・入力短縮の存在だけで新規性は確定しません。
同じ入力予算の履歴や一般的な選好メモリ、同じ事実の文章メモリ、意味/範囲管理を外した比較は、主張に応じて検討が必要です。現段階で追加実験を決定するものではありません。
出典：本資料の各実験、関連研究原稿、長系列結果§6–8。""", 対応表="既存研究で扱うこと\t本研究の観測\t残る確認\n編集からの選好形成\t明言・評価を意味別に保持\t普通の訂正から形成できるか\n条件付き記憶の利用\t窓外情報を補いRを回復\t単純な記憶方式との差\n空間・数値への接地\t距離証拠・範囲・撤回を管理\t管理自体の行動上の利益\n入力の短縮\t長系列の入力合計29.0%減\t品質を揃えた総費用利益"))
    p.append(page("X15", "助教への相談", "修論の中心主張と、残す比較を相談したい", """
・中心主張：数値による選好学習、証拠・適用条件の管理、編集支援の開発評価のどこへ置くか。
・必要な比較：現在のF/R/Cと数理比較で何が言え、何が不足するか。
・残り期間：追加検証と執筆をどう配分するか。
・人実験：実施するなら、本人の短期的な希望の反映・訂正負担など、何を確かめるか。
""", "12/8報告、12/26一次提出。人実験は実施・中止とも、この資料では決めない。", """
「全履歴LLMより優れた新手法」という結論は、現時点で成立していません。一方、どの証拠を保持・適用すると何が起きるかを切り分けた開発と評価の蓄積があります。これをどの主張に絞って論文にするかを相談します。
人実験を行うだけでアルゴリズムの新規性が確立するわけではありません。目的、必要な比較、残作業、実施可能性を分けて判断します。"""))
    return p


def appendix():
    ledger = json.loads(LEDGER.read_text())
    old = (SOURCE / "manuscript_appendix.md").read_text()
    descriptions = {}
    for b in split_pages(old):
        pid = re.match(r"## (A\d+)", b).group(1)
        m = re.search(r"### 比較する方式・判断の仕組み\s*\n(.*?)(?=\n### |\Z)", b, re.S)
        descriptions[pid] = re.sub(r"\s+", " ", m.group(1).strip()) if m else ""
    blocks = []
    for i, e in enumerate(ledger["experiments"], 1):
        body = f"・方式・入力：{descriptions.get(e['appendix'], e['name'])}\n・結果：{e['finding']}\n・限界：{e['limitation']}"
        condition = f"{e['data_type_label']}。{e['series_users_layouts']}\n採点分母：{e['score_denominator']}。反復：{e['repeats']}。"
        notes = (f"元実験ID：{e['id']}、旧付録：{e['appendix']}。\n版：{e['version']}\n"
                 f"固有機会：{e['unique_opportunities']}\n手番：{e['turn_unit_and_range']}\n窓・上限：{e['window_rule_and_cap']}\n"
                 f"再利用：{e['reuse']}\n費用：{e['cost_definition']}\n出典：{e['sources']}\n"
                 "これは保存済み実験の説明であり、この手動原稿の作成時に再実験していません。")
        blocks.append(page(f"A{i:02d}", e["name"], e["name"], body, condition, notes))
    blocks.append(page("A29", "技術確認と人手確認", "機構の動作確認と、研究上の有効性を分ける", """
・実装経路、保存・復元、二重採用、入力一致、凍結などの技術確認を実施した。
・v12の手順1〜19は利用者申告で確認済み。現行distance版の確認とは別。
・現方式の人への有効性、閉ループの訂正負担は未検証。
・各版の人手ラベル確認は別管理。未確認のhuman_checksを確認済みに変更しない。
・請求実績、実運用のキャッシュ割引、PowerPointアプリでの表示は別途確認する。
""", "自動テスト・モック・人手操作・実LLMの有効性評価を同じ件数へ合算しない。", """
旧実験索引T04の「人による手動確認は未実施」はv12手順について誤記でした。copy_ready版A30の訂正を優先し、この別版に反映します。記録欄が空ということだけで、利用者申告で確認した操作を未実施へ戻しません。
技術確認の詳細T01〜T11はdoc/presentations/2026-12-08_materials/ledger/technical_checks.csv、訂正はdoc/presentations/2026-12-08_copy_ready/manuscript_appendix.md A30。
この手動版自体はPPTXを生成していないため、PowerPointの描画確認は行っていません。"""))
    blocks.append(page("A30", "記号と分母の辞書", "同じ記号でも、実験ごとに意味が違う", """
・旧D1/D2：なし・履歴・差分・直接。gapは候補集合内の最良との差。
・距離数理：Sは提案、Fは固定区間、Pは範囲をまとめる、Rは反復の区別なし。
・v15：Aは履歴、Bは履歴＋推定状態、Dは診断専用の正解状態。
・圧縮：Fは全履歴、Rは直近、Cは直近＋メモリ。
・2反復は同じ機会への2回の選択であり、2人・2系列ではない。
""", "方式名は画面上でも日本語を添え、F/Rだけで意味を説明しない。", """
手番数は主に選択入力のdialogue_history項目数で、LLM利用者役の意思決定ターン数とは別です。固定履歴上の選択数、距離採点できる機会数、独立の系列数を分けます。
「全履歴」は上限内の全履歴です。初期は上限30、v14以降は80。短/長圧縮は必要な過去情報が上限内に残っています。"""))
    return blocks


def render_inline(s):
    s = html.escape(s)
    s = re.sub(r"\[([^]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def render_field(text):
    # 貼付欄はコードブロックを優先。LaTeXも実行せず文字列として保持する。
    chunks = re.findall(r"```(?:text|latex|json)?\n(.*?)\n```", text, re.S)
    if chunks:
        return "\n".join("<pre>" + html.escape(c) + "</pre>" for c in chunks)
    return "<pre>" + html.escape(text.strip()) + "</pre>"


def build_html(documents):
    nav, articles, count = [], [], 0
    for group, filename, blocks in documents:
        nav.append(f"<h2>{html.escape(group)}</h2>")
        for block in blocks:
            head = re.match(r"## ([A-Z]+\d+)\s*(.*)", block)
            pid, desc = head.groups()
            nav.append(f'<a href="#{pid}">{pid} {html.escape(desc)}</a>')
            fields = list(re.finditer(r"^### (.+)$", block, re.M))
            sections = []
            for j, match in enumerate(fields):
                label = match.group(1)
                text = block[match.end():fields[j + 1].start() if j + 1 < len(fields) else len(block)]
                ident = f"copy-{pid}-{j}"
                sections.append(f'<section><header><strong>{html.escape(label)}</strong><button data-copy="{ident}">コピー</button></header><div id="{ident}" class="copy">{render_field(text)}</div></section>')
            articles.append(f'<article id="{pid}"><h2>{pid} {html.escape(desc)}</h2><p class="origin">{html.escape(filename)}</p>{"".join(sections)}</article>')
            count += 1
    template = '''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>助教相談：PowerPoint貼付原稿</title><style>
*{box-sizing:border-box}body{margin:0;background:#fff;color:#111;font-family:"Hiragino Kaku Gothic ProN","Hiragino Kaku Gothic Pro","Hiragino Sans",sans-serif;font-weight:300;line-height:1.8}nav{position:fixed;left:0;top:0;bottom:0;width:280px;overflow:auto;padding:20px;border-right:1px solid #ccc}nav h2{font-size:16px}nav a{display:block;color:#222;font-size:13px;margin:8px 0;text-decoration:none}main{max-width:1100px;margin-left:300px;padding:24px}h1{font-size:25px;font-weight:400}h2{font-size:22px;font-weight:400}article{margin:36px 0 64px;scroll-margin-top:16px}.intro{border:1px solid #aaa;padding:18px}section{border:1px solid #ccc;margin:12px 0}header{padding:8px 14px;border-bottom:1px solid #ddd;display:flex;justify-content:space-between;gap:12px;align-items:center}header strong{font-weight:400}button{border:1px solid #777;background:#fff;padding:5px 15px;font:inherit;cursor:pointer}.copy{padding:14px 18px}pre{font:inherit;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}.origin{font-size:12px;color:#555}.tip{font-size:14px}#status{position:fixed;bottom:15px;right:20px;border:1px solid #444;background:#fff;padding:8px 15px;display:none}@media(max-width:850px){nav{position:static;width:auto;max-height:240px;border-bottom:1px solid #aaa}main{margin:0;padding:16px}}@media print{nav,button,.intro,#status,.origin{display:none}main{margin:0}article{break-before:page}section{break-inside:avoid}}
</style><nav><strong>助教相談用・詳細原稿</strong><p class="tip">全__COUNT__枚。すべてを順に発表する必要はありません。</p>__NAV__</nav>
<main><h1>PowerPointへそのまま貼る原稿</h1><div class="intro">タイトル→タイトル欄、本文・保存例・数式→画面上の別テキスト枠、条件・出典→下部、発表者ノート→ノートへ貼ります。各欄の「コピー」を使ってください。数式入力用LaTeXは通常の本文欄ではなく、PowerPointの数式欄へ入力します。表示が変換されない場合は「数式」のUnicode版を使えます。<br>白背景・黒文字、ヒラギノ角ゴシックW3。見出し28〜32pt、本文20〜24ptを目安とし、詰まるページは分けてください。<br>手順・推奨順は同じフォルダのREADME.mdとslide_index.mdを参照。原稿内に実験結果と説明例を区別してあります。</div>__ARTICLES__</main><div id="status" role="status"></div>
<script>
function tell(s){let n=document.getElementById('status');n.textContent=s;n.style.display='block';setTimeout(()=>n.style.display='none',2400)}
function fallback(n){let t=document.createElement('textarea');t.value=n.innerText;t.style.cssText='position:fixed;left:-10000px;top:0';document.body.appendChild(t);t.select();let ok=document.execCommand('copy');t.remove();if(!ok)throw Error('copy failed')}
document.addEventListener('click',async e=>{let b=e.target.closest('button[data-copy]');if(!b)return;let n=document.getElementById(b.dataset.copy);try{if(navigator.clipboard&&window.isSecureContext)await navigator.clipboard.writeText(n.innerText);else fallback(n);tell('コピーしました')}catch(err){try{fallback(n);tell('コピーしました')}catch(e){tell('この欄の文章を選択してコピーしてください')}}});
</script></html>'''
    (BASE / "copy_ready.html").write_text(template.replace("__COUNT__", str(count)).replace("__NAV__", "".join(nav)).replace("__ARTICLES__", "\n".join(articles)), encoding="utf-8")
    return count


def build():
    modern = modern_pages()
    numeric = split_pages((BASE / "parts/methods_numeric.md").read_text())
    # 境界の説明と実保存例を分割し、20〜24ptで貼りやすい分量にする。
    n6 = numeric[5]
    saved = re.search(r"### 保存例\s*\n```text\n(.*?)\n```", n6, re.S).group(1)
    notes = re.search(r"### 発表者ノート\s*\n```text\n(.*?)\n```", n6, re.S).group(1)
    numeric[5] = re.sub(r"### 保存例\s*\n```text\n.*?\n```\s*", "", n6, count=1, flags=re.S)
    numeric[5] = numeric[5].replace("1・3・5mは説明例。保存例はC2のR5/sim-303-0/distance_Sで観測した別の記録。", "1・3・5mは説明用の数値例。実際の保存例は次ページ。")
    numeric.insert(6, page("N99", "距離区間方式：実際の保存", "評価距離を、対象・参照木・範囲と結び付けて記録する", """
・評価の種類は言葉から解釈し、距離は提示した配置からプログラムで計算する。
・どのベンチ・どの木・どの要求への評価かを、証拠IDに結び付ける。
・保存例は範囲unknown。別のベンチや次の課題へ自動で一般化しない。
・撤回した証拠は無効化し、適用できる有効証拠から推定を再構成する。
""", "実記録：v14 C2のR5/sim-303-0/distance_S。前ページの1・3・5mの説明例とは別。", notes, 保存例=saved))
    main = renumber(modern[:3] + numeric + modern[3:], "M")
    for n in range(1, 10):
        main = [b.replace(f"N{n:02d}", f"M{n + 3:02d}") for b in main]
    core = split_pages((BASE / "parts/related_core.md").read_text())
    learning = split_pages((BASE / "parts/related_learning_eval.md").read_text())
    # 最新の中核→評価→数値学習の基礎。原稿内の確認メモは別ファイルへ残す。
    related = renumber(core + learning, "R")
    app = appendix()
    headers = {
        "manuscript_main.md": "# 助教相談用：本編の貼付原稿\n\n2026-12-04。各欄のtextブロックだけを対応するPowerPoint欄へ貼る。本文に制作指示を混ぜない。研究API・実験の再実行はしていない。\n\n",
        "related_work.md": "# 助教相談用：関連研究の貼付原稿\n\n2026-12-04。11論文・17枚。特定の助教指定論文はない。直近の主要会議を中心に、数値学習の基礎2本も含める。論文の成果と本研究への分析を区別する。\n\n",
        "manuscript_appendix.md": "# 助教相談用：全実験と補足の貼付原稿\n\n2026-12-04。A01〜A28は既存実験ID E01〜E28と対応する。旧資料の付録番号とは異なる。研究結果は変更せず、既存台帳から説明を構成した。\n\n",
    }
    docs = [("本編", "manuscript_main.md", main), ("関連研究", "related_work.md", related), ("付録", "manuscript_appendix.md", app)]
    for _, name, blocks in docs:
        (BASE / name).write_text(headers[name] + "\n\n---\n\n".join(blocks) + "\n", encoding="utf-8")
    figures = BASE / "figures"
    figures.mkdir(exist_ok=True)
    for name in ("fig03_fit_short_long.png", "fig04_l3e3_distance.png", "fig05_input_reduction.png", "fig06_cost_measured_vs_model.png"):
        shutil.copy2(SOURCE / "figures" / name, figures / name)
    index = ["# スライド索引と作成順", "", "2026-12-04。詳細資料なので全ページを通して発表する必要はない。", "",
             "## 最初に作るページ", "", "1. M01〜M03：目的・共通処理・四方式の違い", "2. M04〜M12：数値方式の保持・数式・主要実験", "3. M13〜M21：状態追加、圧縮、品質と入力の結果", "4. M22〜M24：費用、到達点、相談事項", "5. R01〜R17：各論文の説明。まずR01〜R06を使い、必要に応じて他を追加", "6. A01〜A30：全実験と補足", "",
             "## 助教相談での提示順の案", "", "M01 → R01〜R08（必要な論文を選択）→ M02〜M24。", "関連研究をすべて説明すると長くなるため、残りは質疑時に開けるよう索引に残す。", "各論文の原稿は1〜2枚ずつ用意してあり、紹介を1枚の比較表だけにはしていない。", "",
             "## 一覧", "", "| 区分 | ID | 内容 |", "|---|---|---|"]
    for group, _, blocks in docs:
        for b in blocks:
            m = re.match(r"## (\w+)\s*(.*)", b)
            index.append(f"| {group} | {m[1]} | {m[2]} |")
    index = [s.replace("M04〜M12", "M04〜M13").replace("M13〜M21", "M14〜M22").replace("M22〜M24", "M23〜M25").replace("M02〜M24", "M02〜M25") for s in index]
    (BASE / "slide_index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    manifest = {"date": "2026-12-04", "kind": "manual_copy_manuscript", "research_api_calls": 0,
                "groups": {g: len(b) for g, _, b in docs},
                "pages": [{"group":g, "file":n, "id":re.match(r"## (\w+)",b)[1]} for g,n,bs in docs for b in bs],
                "examples": {"state": "stage2/opportunities.jsonl:L1|E1:snapshot.state.stated_by_user[0]",
                             "memory": "stage2/nv15-cmplong-sel-1/api_calls.jsonl:L1|E1|C|r0:transport.request.messages[-1].content.preference_state"}}
    count = build_html(docs)
    manifest["total_slides"] = count
    (BASE / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"groups": manifest["groups"], "total": count}, ensure_ascii=False))


if __name__ == "__main__":
    build()
