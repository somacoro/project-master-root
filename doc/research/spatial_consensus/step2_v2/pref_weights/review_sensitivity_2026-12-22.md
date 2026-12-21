# 集約式による選択の変化と評価の範囲（2026-12-22）

提出用第3稿修正版1の査読を契機とした、保存結果に対する**事後分析**。対象は SC2PW-V5 の v6 補足、SC2PW-V19、SC2PW-V17。RES-11 の解釈と THS-03〜05 のための記録。事前条件、選択・採点の原値、集約式、今後の実験条件は変更していない。研究 API 0 回・0 米ドル。末尾に評価側で完結する再計算手順を載せる。

<a id="sensitivity"></a>
## 1　どの比較が集約式に依存したか

不満を D＝round₉(1−U)、平均を μ、最大を m とする。比較したのは平均不満に加える第2項だけである。現行の τ＝0.05 は [compromise-v1 から引き継いだ設定](method_pw.md)。離散候補の列挙には微分可能性が不要で、0.05 が最適だという検証もない。主な対照は厳密な最大。半分・倍の値も、事後的な感度の点検として併記した。いずれもパラメータ選定には使わない。

| 第2項 | L字型 A–B | B–E | A–E | v19 で現行と首位同点群が同じ表×方式 |
|---|---:|---:|---:|---:|
| 現行 τ＝0.05 | 8/36 | 0/36 | 8/36 | 基準 108 |
| 厳密最大 | 0/36 | 8/36 | 8/36 | 108/108 |
| τ＝0.025 | 6/36 | 2/36 | 8/36 | 108/108 |
| τ＝0.10 | 6/36 | 0/36 | 6/36 | 108/108 |

件数が同じでも内訳は違う。主評価反復の実抽出経路で、τ＝0.025 の A–B 差6件は下表の PA 総席優先の6件。τ＝0.10 は A 側の選択も変わり、P01a・P02a・P03a・P04a・P07a・P07b で A が x、B が y を選ぶ。

**L字型**　値は選択が異なる発話数。主評価・確認反復の各回、実抽出・期待解釈の両経路でそれぞれ同じ。反復や経路を独立標本に数えない。[v6 補足](v6/results_v6_2026-12-15.md)の保存解釈・重み・範囲を固定した。各36件のうち21件は全方式で評価入力と操作目標が共通で、集約式を共通に替えても方式間の差は生じない。この21件で集約式を替えたときの案自体の不変性は調べていない。残る15件（比較14件と丸め差のある P16a）は幾何違反・操作目標・十分性なし。各340候補について東側の木近傍席と全域の座席を区別し、記録された重みが付く項目だけで再計算した。現行の選択・首位の効用・総合値・費用込みの値・同点数が一致し、調べた4設定ともこの15件で首位同点なし。

| B が x→y に変わる発話 | 比較 | 現行の x−y | 厳密最大の x−y |
|---|---|---:|---:|
| P01b, P02b, P05a, P05b, P06a, P06b | PA 総席を優先 | −0.019284123 | +0.004368582 |
| P09b, P20a | PB 東の木近傍席を優先 | −0.000856391 | +0.000981405 |

差は編集費込みの丸め後の値。小さい方を選ぶ。x＝P002_00108（12席）、y＝P002_00128（9席）。この8件で A は y、E は x を維持した。**8回の独立した空間上の成功と数えることはできない**。PB の例では重点の東側木近傍席は両案9席で、PB 単独の第一候補も y のまま。イベント面積の重みが下がったことによる効用差の縮小が、PA との集約を通じて効いた。選択差は重点の改善とも異なる。

**境南 v19**　[実行時の索引](v19/runs/pw-v19-20261221a/v4/v4c_run.json)にある人工履歴6本×3巡×2集合。圧縮36表のハッシュ一致。延べ869,004候補、3方式計2,607,012行で保存効用から再構成した現行 F と編集費込みの値がともに一致。幾何違反の有無、未達数、9桁に丸めた費用込みの値が最上位の候補を**操作鍵の集合ごと**照合した。全て同じ集合なので、編集数・物理的変化・名指しID等を用いる既存の同点処理の結果も保たれる。下位順位の一致までは意味しない。どの設定でも CS0、CS1 **それぞれ** A–B は1/18、B–E は0/18。履歴5第1巡の「新植2本−芝生拡大と新植1本」の差は A で −0.017839474→−0.020884774、B で +0.035884345→+0.038017832（現行→厳密）。固定履歴上での選び直しであり、後続発話を生成していない。[v20 の照合と限界](v20/results_v20_2026-12-22.md#v20-ver)を維持する。

**解釈**　2人の不満の絶対差を g とすると、厳密最大からの上乗せは τ log(1＋exp(−g/τ))。同じ平均なら現行の F＝2μ＋τ log(2 cosh(g/(2τ))) で、g に関する微分は tanh(g/(2τ))/2 ≥ 0。したがって格差の小さい案を選好するが、厳密な F＝2μ＋g/2 より格差への感度が弱い。均等時に最大となるのは**近似誤差**であり、現行の F そのものではない。最大誤差は τ log 2（0.05 で約0.03466）。同人数でこの定数を引いても候補間の差は消えない。平均の異なる二案では順が変わり得る。最も不利な人を厳密に優先する規則、公平性に対する人の判断のいずれも検証していない。

<a id="weights"></a>
## 2　一比較で B と E の差が小さい理由

[現行尤度](../../../../../python-backend/plaza_backend/consensus_w/weights.py)の指数1、一様事前、評価可能な K 項目中 C＞D の1比較が1回有効という条件を置く。次は今回の導出である。

- 連続単体の一様分布では S＝wC＋wD と T＝wC/S は独立で、T は一様。尤度 T により T の事後密度は 2t、S の平均は 2/K のまま。したがって (C,D,他の各項目) の期待重みは (4/(3K), 2/(3K), 1/K)。
- 順位重み E は整合する順列にわたる 2(K＋1−r)/(K(K＋1)) の平均。2つの順位を重複なく選んだときの小さい方と大きい方の平均は (K＋1)/3 と 2(K＋1)/3。他の各項目の順位の平均は (K＋1)/2。上記と同じ**平均**が得られる。
- [実装の正格子](../../../../../python-backend/plaza_backend/consensus_w13/weights13.py)では整数 nᵢ≥1 の和を N＝10 とする。j＝nC＋nD を固定すると nC は 1,…,j−1 に一様。尤度 nC/j の条件付き平均は 1/2 なので j の分布は不変。事後の nC の平均は Σi²/Σi＝(2j−1)/3、nD は (j＋1)/3。E[j]＝2N/K より、現行 B は C で連続値より 1/(3N) 小さく、D で同じだけ大きい。他は変わらない。K＝2 では B の上位が 19/30、E は 2/3。K＝3 では B は (37/90,23/90,1/3)、E は (4/9,2/9,1/3)。仮説数は 9 個から K−1 個を選ぶ組合せ、K＝5,6 で最大126、K＝10 は等重み1点、K≥11 は格子なし。上限は現在の刻みと正値制約に由来する。
- 比較が複数なら一般に一致しない。例えば3項目で C＞D、C＞H の2証拠を乗じると E の C は 1/2。連続一様の場合は wC＝x として wD を 0 から 1−x まで積分すると、事後密度は −x² log x/(1＋x) に比例する。C の期待値は ∫₀¹(−x³ log x)/(1＋x)dx ÷ ∫₀¹(−x² log x)/(1＋x)dx ≈ 0.53326。これは理論例。現行の反復・訂正の記録規則と区別する。

v19 の CS0 で2人×18時点のうち、適用された比較がない21人時点では B と E の重みは同じ、1件の15人時点では異なる。CS1 を独立な反復に数えない。[結果書§6](v19/results_v19_2026-12-21.md#v19-review)では B–E の順位差もある。第一候補の一致は数理的必然ではなく、上記の L 字型の反転が反例になる。ベイズ固有の優位・不要性を結論しない。

<a id="scale"></a>
## 3　履歴5第1巡で両者の重点を改善する案が選ばれなかった理由

[原結果・代表候補](v19/results_v19_2026-12-21.md#v19-review)の CS0 P002_05556、CS1 P002_22404（B で2,355位、3,847位）と、B・E が選んだ芝生拡大＋西側新植1本を比較した。両案とも未達1、2操作、編集費0.0002。屋根とベンチを置くと、代わりに新植の条件が残る。支援側の下限・評価側の条件・本人役の反応を区別する。後者の反応は未観測。

| 屋根とベンチの案から見た差（屋根案−芝生案） | 重点項目 | もう一項目 | B の効用差 |
|---|---:|---:|---:|
| X | 屋根下 +3/30 | 芝生 −286.5/729 | 約 −0.0808 |
| Y | 総席 +3/30 | 西の新植 −1/3 | 約 −0.0589 |

B ではともに重点の重みが 19/30。**両人とも**他の項目の損失が重点の利得を上回る。ここでは単調な効用集約の選び方だけを替えても、両人の推定効用が低い方を厳密に優位にはできない。この二案の効用差だけでは正確な順位は決まらず、候補集合の構成にも依存する。

**仮想の重みの検算**　X の屋根下と Y の総席を同時に重み w、各人のもう一項目を 1−w と仮置きする。個人の無差別点は X 約0.7972、Y 約0.7692。物理量から現行の集約（τ＝0.05、丸め前）を計算すると、二案の交点は w≈0.785521。別途、保存満足度（6桁）を用いて両 CS の全候補を確認した。0.785 では芝生・新植、0.786 では屋根・ベンチの満足度の組が首位になる。これは重みを共通に動かした局所的な事後検算で、片方だけを変えた場合や別の配置に用いる閾値ではない。この場面で各人に1件ずつの比較を適用した B、E ともこの値には達しない。

**尺度**　この二案の満足度の差の比は 0.3930/0.1≈3.93、0.3333/0.1≈3.33。両案とも2操作で、屋根下席は被覆と着席の組合せに依存し、1操作当たりの一般的効果には換算できない。別項目の木近傍3席を仮に分母 3/69 とした場合の値は約9.04、7.67。v19 の36表×3方式×2人で木近傍席を効用項目に含む記録は0。上限69に対して設置上限30なら **この項目** の不満の下限が39/69、人物全体への寄与は項目重み倍である。別の候補集合にも同じ制約があるかは別途確認が要る。旧 R2 の増席には希望の持続、十分性の適用先、操作目標も関わり、線形尺度を単独原因と認定しない。

<a id="v17"></a>
## 4　v17 の期待値の作成順の追補

[v17 結果書§2.4](v17/results_v17_2026-12-21.md#v17-spec)の4発話は v16 由来の部分。[固定時の開示2件](v17/protocol/evaluator_only/diag17_expected.json)と[採点明細](v17/runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json)を照合した。期待する構造化出力等を変換した後で L2 の期待を定めたと明記されたのは、D15-43・45・47・49 と v17 での D15-46・47・48（47が重複）。[最終条件](v17/protocol/final_conditions_v17.json)の期待値ハッシュと一致。固定は12/21 15:34:03、[実行記録](v17/runs/pw-i16-20261221a/run_manifest.json)は15:35:31、初回応答は15:35:35（日本時間）。実応答の取得に先立つ。模擬変換を参照したことは変換器と期待値の依存であり、実応答に合わせて期待を書き換えた証拠はない。

| 事後層別の基準 | 変換を見たと明記 | 残りの生成必須 | 禁止のみ |
|---|---:|---:|---:|
| v16 由来のみ | 4/4 | 36/38 | 18/18 |
| v17 の追加を含む（採用する開示範囲） | 6/6 | 34/36 | 18/18 |

L2 の原採点は必要記録40/42、不合格は D15-20・40。禁止のみの合格を必要な記録の生成成功に加えない。残り36件にも独立した人手注釈はなく、両群の差から模擬変換参照の効果は推定できない。L1 の抽出および新規50発話の別検証と混ぜない。実装は [v17 の採点・開示](../../../../../python-backend/analysis/spatial_step2_pw_v17.py)を参照する。

[旧 R2 の照合](v7/results_v7_2026-12-16.md)は120反応から技術失敗3件を除く117件。別セッションの AI 照合による受容92件のうち53件は以前からの希望の併記。人間もこの受容区分を支持すると主張する場合に、公開履歴と提示案を見せ、方式・AI判定・私的条件を伏せた独立な複数人の照合を優先する。採否が割れやすい既出希望・新規要求の併記、明示受容・保留・不受容を区別する。評価者別の件数・分割表・一致率と不一致理由を記録し、抽出法・単位とカテゴリに適する場合のみ κ 等を補う。層化した少数例を全117件の一致率として扱わない。実利用者を対象にした対話の有効性は別の問いである。

## 5　研究と執筆での扱い（提案）

- RQ2 は重みの更新が共有案に反映される条件と希望別の帰結を問う。L字型と履歴5の違いを並べる。RQ1 は期待作成の依存と入力範囲を開示し、RQ3 は本人役の反応と AI の事後照合を分ける。集約や尺度を変更した再実験、標準的な社会厚生関数との全面比較はこの分析から要求しない。
- 今後の FH 対 B は方式全体の探索的比較として扱う。現行の集約・尺度・操作上限を固定する案を優先し、予備と本比較を分離。方式間の公開情報と編集権限を共通にする。尺度を変更するなら別条件として事前に版を固定し、候補・尺度の共通性と無送信回帰を再確認する。対話枝を変えた後の未観測反応には遡及しない。送信承認は別。
- [既存の選好推定の調査](../../../related_work/konishi_nl_opponent_modeling.md)と[評価の調査](../../../related_work/spatial_consensus_evaluation.md)を参照した。尺度範囲と重みの関係は [Fischer (1995)](https://doi.org/10.1006/obhd.1995.1048) と接続できる。尺度間の交換関係・加法性は本方式のモデル化の仮定。人間の選好独立性を実証したとはいえない。[Panickssery ら (2024)](https://papers.nips.cc/paper_files/paper/2024/hash/7f1f0218e45f5414c79c0679633e47bc-Abstract-Conference.html) の自己評価に関する注意と、別モデルによる本研究の受容照合の妥当性は別に検討する。一致の評価には [Artstein & Poesio (2008)](https://aclanthology.org/J08-4004/) を参照。上の数式・件数は本研究の条件からの導出・再計算である。

## 6　再計算

2026-12-22 に末尾の手順を一括確認した際の所要時間は約10秒（手元の環境での検算のみ）。v21 後の文書追補に先立ち、[終了時の文書9件](v21/protocol/docs_at_close.json.gz)を保存した。[終了時の一覧](v21/runs/pw-v21-20261222a/manifest.rerun1.json)の照合では、この9件に限り圧縮内の同名の相対パスの本文を UTF-8 に戻したものを使う。原条件・結果のファイルを変更しない。

リポジトリのルートから Python 3 の標準ライブラリで下記を実行する。保存物を読むだけで、支援処理には渡さない。候補生成や抽出、実験の再実行を伴わない。集約は [select.py](../../../../../python-backend/plaza_backend/consensus_w/select.py)、L字型は [select3.py](../../../../../python-backend/plaza_backend/consensus_w3/select3.py) と [select5.py](../../../../../python-backend/plaza_backend/consensus_w5/select5.py)、境南は [pipeline19.py](../../../../../python-backend/plaza_backend/consensus_w19/pipeline19.py) と [select10.py](../../../../../python-backend/plaza_backend/consensus_w10/select10.py) に対応する。出力の順は現行、厳密、半分、倍。最後の diff は首位群が変わった表の件数（空なら差なし）。

```python
from pathlib import Path
import json, math, lzma, hashlib, collections, functools
p = Path("doc/research/spatial_consensus/step2_v2/pref_weights")
read = lambda path: json.loads(path.read_bytes())
taus = (.05, 0, .025, .1)
@functools.lru_cache(50000)
def costs(x,y,edit):
    a,b = round(1-x,9),round(1-y,9)
    m = max(a,b)
    ff = [(a+b)/2+(m+t*math.log(sum(math.exp((d-m)/t) for d in (a,b))) if t else m) for t in taus]
    return round(ff[0],9),[round(f+edit,9) for f in ff]

q = p/'v4/runs/pw-v4-20261214a/support/priority'
ls = read(p/'v6/supp_v5/evaluator_only/supp_details_by_call.json')
cand = read(q/'candidates_LS_normal.json')
sc = read(q/'scores_LS_normal__U0_none.json')
assert read(p/'v6/supp_v5/evaluator_only/supp_summary.json')['source']['candidate_set']==dict(n=340,set_hash=cand['set_hash'])
assert cand['set_hash']=='0ac9662d5ea1cd3e' and cand['n']==340
assert [c['cand_id'] for c in cand['candidates']]==sc['candidate_order']
assert cand['meta']['excluded']['geometry']==0
east = sc['by_mode']['s_by_person_item']['PB']['rest_seats']
assert all(v*8==round(v*8) for v in east)
for rep in (1,2):
    for path in ('llm','expected'):
        gaps = collections.Counter()
        n = same = 0
        for rec in ls.values():
            if rec['rep']!=rep:
                continue
            n += 1
            modes = rec[path]
            def state(m):
                return [[r[k] for k in ('weights','subs','sufficiency','held')] for r in m['persons'].values()]+[m['op_goals_at_chosen']]
            if state(modes['A'])==state(modes['B'])==state(modes['E']):
                assert len({modes[m]['chosen'] for m in 'ABE'})==1
                same += 1
                continue
            winners = {}
            for mode in 'ABE':
                m = modes[mode]
                people = m['persons']
                assert not m['op_goals_at_chosen'] and all(not v['sufficiency'] and set(v['subs'])==set(v['weights']) for v in people.values())
                assert people['PB']['subs']['rest_seats']==['geo:東']
                rows = []
                for i,c in enumerate(cand['candidates']):
                    f,ch = c['features'],c['change']
                    s = dict(lawn_area=f['lawn_area']/297,seats=f['seats']/24,event_area=f['event_area']/665.5,rest_seats=east[i])
                    u = [sum(w*s[k] for k,w in v['weights'].items()) for v in people.values()]
                    f0,cv = costs(*u,.0001*c['n_edits'])
                    tie = (c['n_edits'],ch['objects_changed'],ch['move_distance_m'],ch['region_area_change_m2'],c['physical_key'])
                    rows.append((cv,tie,c['cand_id'],u,f0))
                tops = [min(rows,key=lambda a:(a[0][j],a[1])) for j in range(len(taus))]
                cv,_,key,u,f0 = tops[0]
                assert key==m['chosen'] and cv[0]==m['aggregate']['chosen']['F+M'] and f0==m['aggregate']['chosen']['F'], (rec['case'],mode,key,cv,m['aggregate'])
                assert [round(v,9) for v in u]==[v['chosen']['U'] for v in people.values()]
                assert sum(a[0][0]==cv[0] for a in rows)==m['n_ties']
                assert all(sum(a[0][j]==row[0][j] for a in rows)==1 for j,row in enumerate(tops))
                winners[mode] = [x[2] for x in tops]
                if mode=='B' and rep==1 and path=='llm' and tops[0][2]!=tops[1][2]:
                    print(rec['case'],winners[mode],[round(a-b,9) for a,b in zip(cv,tops[1][0])])
            for a,b in ('AB','BE','AE'):
                for i,t in enumerate(taus):
                    gaps[a+b,t] += winners[a][i]!=winners[b][i]
                    if rep==1 and path=='llm' and a+b=='AB' and winners[a][i]!=winners[b][i]:
                        print(t,rec['case'],winners[a][i],winners[b][i])
        print(rep,path,n,same,gaps)

pr = p/'v17/protocol'
exp = pr/'evaluator_only/diag17_expected.json'
assert read(pr/'final_conditions_v17.json')['scoring']['expected_file_sha256']==hashlib.sha256(exp.read_bytes()).hexdigest()
print(read(exp)['disclosures'][:2])
run17 = p/'v17/runs/pw-i16-20261221a'
first = json.loads((run17/'responses.jsonl').read_text().splitlines()[0])
print(read(pr/'final_conditions_v17.json')['created_at'],read(run17/'run_manifest.json')['created_at'],first['at'])
rr = read(p/'v7/runs/pw-v7-20261216a/accept/evaluator_only/accept_rows.json')
print(len(rr),collections.Counter((r['collation_reaction'],r['collation_accept']) for r in rr if r['comparable']))
detail = read(p/'v17/runs/pw-v17-20261221a/evaluator_only/score/real/score_detail.json')['per']
required = {i:v['L2d']['final_ok'] for i,v in detail.items() if v['L2d']['requires_events']}
print('failed', [k for k,b in required.items() if not b])
for disclosed in ({43,45,47,49},{43,45,46,47,48,49}):
    group = {'D15-'+str(i) for i in disclosed}
    assert group<=required.keys()
    for each in (group,required.keys()-group,detail.keys()-required.keys()):
        print(sum(detail[i]['L2d']['final_ok'] for i in each),len(each))

def delta(w):
    def score(x,y):
        d,e = 1-x,1-y
        return (d+e)/2 + max(d,e) + .05*math.log1p(math.exp(-abs(d-e)/.05))
    roof = score(w*3/30+(1-w)*441/729,w*9/30)
    grass = score((1-w)*727.5/729,w*6/30+(1-w)/3)
    return roof-grass
lo,hi = .785,.786
assert delta(lo)>0>delta(hi)
for _ in range(40):
    w = (lo+hi)/2
    if delta(w)>0:
        lo = w
    else:
        hi = w
print('crossing',lo,hi)

d = p/'v19/runs/pw-v19-20261221a'
counts = collections.Counter()
diff = collections.Counter()
for run,info in read(d/'v4/v4c_run.json')['runs'].items():
    for r,rr in info['rounds'].items():
        t = rr['table']
        raw = Path(t['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == t['sha256']
        z = json.loads(lzma.decompress(raw))['table']
        cs,ms = z['common'],z['modes']
        counts['tables'] += 1
        counts['candidates'] += len(cs)
        assert len(cs)==t['n']
        if run.endswith('CS0'):
            for person in 'XY':
                b = ms['B']
                n = sum(len(b[k][person]) for k in ('comparisons_applied','situational_applied'))
                counts['B evidence',n,b['weights'][person]==ms['E']['weights'][person]] += 1
        for mode in 'ABE':
            mm = ms[mode]
            assert all('rest_seats' not in x for x in mm['weights'].values())
            rows = mm['rows']
            assert cs.keys()==rows.keys()
            best = [(math.inf,)]*len(taus)
            ids = [set() for _ in taus]
            for key,c in cs.items():
                f,total,rank,x,y = rows[key]
                assert abs(c['M']-.0001*c['n_edits'])<1e-12
                f1,vs = costs(x,y,c['M'])
                assert f==f1 and total==vs[0],(run,r,mode,f,f1,total,vs[0])
                for j,v in enumerate(vs):
                    h = (c['geom']>0,c['unmet'],v)
                    if h<best[j]:
                        best[j],ids[j] = h,{key}
                    elif h==best[j]:
                        ids[j].add(key)
            assert mm['chosen']==rr['by_mode'][mode]['chosen'] and mm['chosen'] in ids[0]
            assert len(ids[0])==mm['n_ties']
            for j,tau in enumerate(taus):
                if ids[j]!=ids[0]:
                    diff[tau,mode] += 1
                    print('changed',run,r,tau,mode,len(ids[0]),len(ids[j]),bool(ids[0]&ids[j]))
            if run.startswith('C5') and r=='round1' and mode=='B':
                roof_id = 'P002_05556' if run.endswith('CS0') else 'P002_22404'
                rk = next(k for k,c in cs.items() if c['cand_id']==roof_id)
                print(run,'roof rank',rows[rk][2],cs[rk]['s'])
                for label in 'ABE':
                    two = [ms[k]['chosen'] for k in 'AB']
                    print(run,label,'tree minus grass', [round(a-b,9) for a,b in zip(*[costs(*ms[label]['rows'][q][3:],cs[q]['M'])[1] for q in two])])
                for w in (.785,.786):
                    def pairval(key):
                        c = cs[key]
                        sx,sy = c['s']['X'],c['s']['Y']
                        u = [w*sx['covered_seats']+(1-w)*sx['lawn_area'],w*sy['seats']+(1-w)*sy['planted_trees']]
                        return (c['geom']>0,c['unmet'],costs(*u,c['M'])[1][0])
                    zmin = min(cs,key=pairval)
                    print(w,cs[zmin]['s'],pairval(zmin))
print(counts, diff)
```
