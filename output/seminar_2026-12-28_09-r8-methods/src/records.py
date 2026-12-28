"""Verify first citations, page references and slide preservation. Update handouts."""
from pathlib import Path
from collections import Counter
from lxml import etree as et
from hashlib import sha256
import os, re, json, unicodedata, zipfile, subprocess, shutil
os.chdir(Path(__file__).resolve().parents[1])
base=Path.cwd()
prev=base.with_name('seminar_2026-12-28_09-r8-reorganized-fix3')
rel=base.with_name('seminar_2026-12-28_09-r8-related')
w=Path('work')
thesis=base.parents[1]/'doc/thesis_submission/releases/thesis-20261225-reading09-r8.pdf'
def readpdf(p):return subprocess.check_output(['pdftotext','-layout',p,'-']).decode()
def h(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def norm(x):return re.sub(r'\s+','',unicodedata.normalize('NFKC',x))
def page(x):
 n=int(x)
 return str(n if n<10 or n>61 else 13 if n==10 else 15 if n==11 else n+8)
def plus(x):return re.sub(r'[0-9]+',lambda m:page(m[0]),x)
def shift(x):
 return re.sub(r'(?<!印刷)(?<!原論文)(?<![0-9])[0-9]+(?:[、・〜～][0-9]+)*頁',lambda m:plus(m[0]),x)
def markdown(x):
 return re.sub(r'^\| ([0-9][0-9、〜・左右～]*) \|',lambda m:plus(m[0]),shift(x),flags=re.M)
s=read(w/'talk.json')
papers=read('assets/papers.json')
src=readpdf(thesis).split('\f参考文献\n')[-1]
src=re.sub(r'\n\s*54\n\f','\n',src)
src=re.sub(r'UTA-\n\s*splines','UTA-splines',src)
src=re.sub(r'(?<=[A-Za-z])-\n\s*(?=[a-z])','',src)
out=readpdf(w/'checked.pdf').split('\f')[:-1]
orig=readpdf(w/'reference.pdf').split('\f')[:-1]
assert len(out)==69 and len(orig)==61
first={1:2,11:4,15:4,21:4,22:4,24:5,23:5,27:5,16:15,17:22}
assert read(w/'after.json')['first']=={str(k):v for k,v in first.items()}
provenance={}
changes=read(w/'page-changes.json')
new=changes['content']
old_text=0
with zipfile.ZipFile(w/'checked.pptx') as z,zipfile.ZipFile(w/'reference.pptx') as old:
 for ref,i in first.items():
  e=f'[{ref}] '+src.split(f'[{ref}] ')[1].split(f'[{ref+1}] ')[0].strip()
  assert next(k+1 for k,p in enumerate(out) if f'[{ref}]' in norm(p))==i
  assert norm(e) in norm(out[i-1]),(ref,e)
  node=et.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
  box=next(el for el in node.findall('.//{*}sp') if el.find('.//{*}cNvPr').get('name')=='Source')
  assert norm(e) in norm(''.join(t.text or '' for t in box.iter('{*}t')))
  assert 518<=int(box.find('.//{*}xfrm/{*}off').get('y'))/9525<=670
  if str(ref) in papers:
   assert norm(e)==norm(''.join(papers[str(ref)]['lines']))
   assert norm(e) in norm(''.join(s[i-1]['sources']))
  provenance[ref]=dict(page=i,citation=' '.join(papers[str(ref)]['lines']) if str(ref) in papers else next(l for l in s[i-1]['foot'].splitlines() if l.startswith('['+str(ref)+']')))
 for n in range(1,70):
  if n in new:continue
  o=n-8*int(n>=21)
  for kind,part in [('slides','slide'),('notesSlides','notesSlide')]:
   old_name=f'ppt/{kind}/{part}{o}.xml'
   new_name=f'ppt/{kind}/{part}{n}.xml'
   b=old.read(old_name)
   assert z.read(new_name)==shift(b.decode('utf-8')).encode('utf-8'),(kind,n)
   assert (z.read(new_name)!=b)==(n in changes[kind])
  if n not in changes['slides']:
   def unpaged(txt,num):
    if num==1:return norm(txt)
    return norm(re.sub(r'(?<=\s)'+str(num)+r'(?=\s*$)','',txt))
   assert unpaged(orig[o-1],o)==unpaged(out[n-1],n),(o,n)
   old_text+=1
 for k in old.namelist():
  if k in ['ppt/embeddings/chart-data-snapshot-001.xlsx','ppt/slides/charts/chart1.xml']: continue
  if k.startswith(('ppt/embeddings/','ppt/slides/charts/','ppt/slideMasters/','ppt/slideLayouts/')):
   assert z.read(k)==old.read(k)
assert old_text==44
report=dict(first_appearance=provenance,thesis=thesis.name,thesis_sha256=h(thesis),original_hash=h(w/'reference.pptx'),content_changes=new,page_reference_changes=changes,unchanged_bodies=old_text,unchanged_including_updated_page_references=49)
Path('checks/references.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print('Confirmed all 10 first appearances against the thesis and checked the 49 carried-over slides and notes.')


# The upper page references use the revised deck. The numbering in the cited papers stays fixed.
questions=shift((prev/'想定問答.md').read_text()).replace('09-r8 関連研究改訂版','09-r8 提案手法改訂版').replace('補足1を22、補足40を61とする通し番号','補足1を30、補足40を69とする通し番号')
locations={4:'8〜9、13〜19、32〜35',5:'15〜19、22、27、39〜42',9:'15〜19、25、27、33〜34、54〜55',10:'17、19、25、54〜55',21:'17〜19、25、54〜55',22:'10、19、32、55、57',24:'9〜12、27、38',25:'4〜5、9〜20、22〜25、30、49、59〜69',27:'7、9〜12、31',28:'13〜14、24、32、51',29:'7、17〜19、25、53〜55',30:'8、19〜20、35、40〜41'}
for n,pos in locations.items():
 questions,nsub=re.subn('^(### '+str(n)+'　.*?)(（[0-9、〜・]+頁）)$',lambda m:m[1]+'（'+pos+'頁）',questions,flags=re.M)
 assert nsub==1,n
additional={
 4:'19頁の同じ行を左から見ると、東の既存木の近くの席は6席です。尺度30席で割った0.20が満足度、再要求の補正後の5/27（約0.185）が重みです。この二つを掛けた約0.037が、この項目の効用への寄与です。六つの項目の寄与を足すと約0.393になります。',
 9:'15〜16頁のPBはL字型広場の説明用の作例です。各仮説の更新前の確率に比較の尤度を掛け、積の総和で割ります。事前確率が違えば、尤度の大小だけで更新後の順は決まりません。仮説（0.7、0.3）の確率は約0.156、全仮説で平均した席の重みは19/30です。境南のXにはこの比較を適用していません。',
 21:'第1〜3巡の各選択では、提示案は東の既存木近くが0席、当時の候補は最大6席でした。同じ場所・項目の希望が繰り返されても倍率は重ねません。第4・5巡後に失効する反応がなかったため、第6巡でも根拠が残りました。舗装はトイレ周辺と南の二つの範囲を平均するので、7範囲の評価に対して重みは6個です。',
 27:'10〜12頁のXの発話で説明すると、24は何を測るか、19は発話がどんな役割を果たすか、18は一つの根拠に持たせる欄の数です。8件あるうちの1件では、物体名はベンチ、項目は既存木の近くの席、場所は東です。数量と比較が空欄なら、この記録から十分量や比較相手は補いません。話者と提示案番号は別に管理します。',
 28:'14頁の18席も式の違いを見る計算例です。12席で十分なら1、上限12席なら2/3、ちょうど12席なら0.8です。7式のうち、実際の対話や選び直しで用いた規則と固定作例で確かめた規則は32頁に分けました。'}
for n,t in additional.items():
 target='### '+str(n+1)+'　';questions=questions.replace(target,t+'\n\n'+target)
assert re.findall(r'^### (\d+)　',questions,flags=re.M)==list(map(str,range(1,31)))
assert all(1<=int(i)<=69 for i in re.findall(r'(\d+)頁',questions))
assert '研究ごとの原文と解説は補足30（59頁）' in questions
Path('想定問答.md').write_text(questions)

oldrecord=(prev/'出典記録.md').read_text()
rec=markdown(oldrecord[:oldrecord.index('## 今回の改訂')]).replace('関連研究改訂版の出典記録','提案手法改訂版の出典記録')
rec+='''## 今回の改訂

- [関連研究改訂版](../seminar_2026-12-28_09-r8-reorganized-fix3/) の本編21枚と補足40枚を基にした。編集前の9〜11頁が新9〜19頁。以降は8頁ずつ後に移る。補足番号は維持した。[修正指示書](../スライド修正指示_09-r8_抽出と満足度と重み.md) の旧番号との対応は [確認と再生成](確認と再生成.md) を参照。
- 4・5頁の関連研究、補足1（30頁）の独自性と検証範囲、補足30（59頁）の文献案内、補足31〜40（60〜69頁）の詳細比較に対応する解説は [関連研究の読み方](関連研究の読み方と発表者ノート.md) と [想定問答25](想定問答.md)。書誌と原論文の対応は下の公刊資料にまとめた。
- 8・9・16・33・35頁のPBはL字型広場の作例。10〜12・17・19・54〜55頁のXは境南での対話実験3の記録。13・14頁の七つの関数の比較と18頁の4項目の補正は説明例。

### 提案手法の照合箇所

[発話解釈の指示](../../doc/research/spatial_consensus/step2_v2/pref_weights/v29/runs/nd29-d5-20261224a/final_bodies/bodies/N1x5_v29/B_round3_I_X_aaa17bd89bec.json) は request.messages、[対話実験3の保存結果](../../doc/research/spatial_consensus/step2_v2/pref_weights/v29/runs/nd29-d5-20261224a/states/N1x5_v29_B_state.json) は下表の発話解釈・候補評価の部分を参照。資料に必要な値と和名の対応を [methods.json](assets/methods.json)、数式を [latex.json](assets/latex.json) に保存した。元の実行ファイルと私的な役設定は配布資料に含めていない。

| 頁 | 論文・原記録 | 対応 |
|---|---|---|
| 8、19 | 4.3節、式（4.2） | 各人の希望を項目ごとにまとめ、複数範囲は等しく平均。項目ごとの満足度と補正後の重みの積を足す。 |
| 9、16 | 表4.1、式（4.3）〜（4.6）、5.3節 | PBは6席案を基準とし、9席案は計算用の未提示候補。比較を1件反映し、東の席の重みは19/30、催しの面積は11/30。 |
| 10〜12 | 4.2節、表4.1、付録E、発話解釈の指示、iprime["round3-X"].raw | 8件のうち6番目の根拠。19種類の01が記録の01欄、24項目の12が03欄。物体はベンチ、場所は東、方向は増加。08と10は空欄。発話全体は12頁のノート。 |
| 13〜14、32 | 式（4.1）、表4.2、付録B・E | 境南の芝生351 m²と18席を用いた関数の計算例。数量上限が未確定のときの扱いも区別した。 |
| 15〜16、33 | 式（4.3）〜（4.6）、[15][16] | 各仮説の直前の確率に尤度を掛け、全仮説で正規化。0.156は特定の仮説の確率、0.633は席の基礎重み。 |
| 17〜18、34、54 | 式（4.7）、付録E、6.7節、[結果書](../../doc/research/spatial_consensus/step2_v2/pref_weights/v29/results_v29_2026-12-24.md) | 第1〜3巡で東の既存木近くは提示0席、各回の候補は最大6席。第4・5巡後も根拠が残った。倍率1.25は試行用の設定。比較方向を守る規則と失効条件は補足5。 |
| 19、25、55 | 図6.6、6.7節、support_trace.P006.selection29.B.persons.X | Xは比較の抽出0件、7範囲、6項目、補正3項目。満足度0.20と重み5/27を分けて表示。Xの効用は未丸めで約0.392866941。東の席だけの効果には帰属できない。 |
| 20、35〜36 | 式（4.8）〜（4.12）、図6.7 | 必須条件と名指し操作を先に比較。第1・3班役の別の対話から、変更なし、増席、撤去と机の追加を示した。 |
| 31 | iprime["round2-Y"].raw | Yの発話から抽出された6件のうち舗装に関する2件。「中央」は登録済み、「芝生の南側」は敷地の南とは確定できない。 |

'''

other=markdown(oldrecord[oldrecord.index('## 正本と参照範囲'):oldrecord.index('## 公刊資料')])
other=other.replace('9頁のPBは統制比較の','9頁のPBは、統制比較に使った説明用の作例').replace('13、32頁は表4.2','13・14、32頁は表4.2')
other=other.replace('グラフは横軸0〜720 m²を120 m²ずつ標本化し、維持と目標指定の2系列を示した。','横軸は芝生の利用可能面積。0〜727.5 m²の代表点と折れ点を用い、目標と維持の2本の線を数値軸で表示。351 m²の補助線と2点を加えた。')
other=other.replace('8、9、15、33、35、40頁','8、9、15〜16、33、35、40頁').replace('15、34頁の4項目は式4.7の説明例。1項目だけが有効なら','18頁の4項目は式4.7の説明例。1項目だけに補正を適用する場合、その重みは')
other=other.replace('25、54〜55頁は','19、25、54〜55頁は').replace('8〜9、22、39〜40 |','8〜9、16、22、39〜40 |')
rec+=other
pub=oldrecord[oldrecord.index('## 公刊資料'):oldrecord.index('## 09-r8の発話を直接引用した箇所')]
pub=pub.replace('| 11 | [16]','| 15 | [16]').replace('| 14 | [17]','| 22 | [17]')
for ref,i in first.items():
 assert f'| {i} | [{ref}]' in pub
 assert norm(provenance[ref]['citation']) in norm(pub)
rec+=pub
rec+='''## 作例と本人役の発話の掲載箇所

[発話原文](assets/quotes.json) と連続部分を照合した。PBは計算用の作例。第1班役Xの第3巡後の抜粋は10〜12頁と17頁で共通。全文は12頁のノートにある。23頁の「一部は芝生を残しつつ」は24・49頁と同じB7Y。43頁の受容の言葉はA3G3とA3G4に共通する。38頁の芝生と座席の例は論文6.1節。2〜4・11・13・14・18頁の説明例や、図の説明、意図の要約は本人役の直接引用から除いた。

| 頁 | 記録 | 範囲 | 掲載した文 |
|---|---|---|---|
'''
quotes=read('assets/quotes.json')
for entry in s:
 for q in entry['quotes']:
  key,t=q['key'],q['text']
  assert t in quotes[key]
  how='説明用の作例' if key=='PB' else '全文' if t==quotes[key] else '連続抜粋'
  rec+=f'| {entry["id"]} | {key} | {how} | {t} |\n'
Path('出典記録.md').write_text(rec)
guide=(prev/'関連研究の読み方と発表者ノート.md').read_text()
guide=markdown(guide[:guide.index('## 該当頁の発表者ノート')]).replace('関連研究改訂版に対応','提案手法改訂版に対応')+'## 該当頁の発表者ノート\n\n'
talk=Path('発表者ノート.md').read_text()
pages=re.split(r'(?=^## \d\d　)',talk,flags=re.M)
assert len(pages)==70
guide+='\n\n'.join(pages[i].strip() for i in [4,5,30]+list(range(59,70)))+'\n'
Path('関連研究の読み方と発表者ノート.md').write_text(guide)
for k in ('validation.json','page-changes.json'):
 shutil.copyfile(w/k,Path('checks')/k)
for f in ['出典記録.md','発表者ノート.md','想定問答.md','関連研究の読み方と発表者ノート.md','確認と再生成.md']:
 for link in re.findall(r'\]\(([^)]+)\)',Path(f).read_text()):
  if not link.startswith(('https://','http://','#')):
   assert Path(link.split('#')[0]).exists(),(f,link)
assert h(next(prev.glob('広*.pptx')))==h(w/'reference.pptx')
assert h(next(prev.glob('広*.pdf')))==h(w/'reference.pdf')
print('Saved the 30 questions, source record and annotated reading guide.')

