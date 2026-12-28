"""Verify first citations, page references and slide preservation. Update handouts."""
from pathlib import Path
from collections import Counter
from lxml import etree as et
from hashlib import sha256
import os, re, json, unicodedata, zipfile, subprocess, shutil
os.chdir(Path(__file__).resolve().parents[1])
base=Path.cwd()
prev=base.with_name('seminar_2026-12-28_09-r8-reorganized')
rel=base.with_name('seminar_2026-12-28_09-r8-related')
w=Path('work')
thesis=base.parents[1]/'doc/thesis_submission/releases/thesis-20261225-reading09-r8.pdf'
def readpdf(p):return subprocess.check_output(['pdftotext','-layout',p,'-']).decode()
def h(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def norm(x):return re.sub(r'\s+','',unicodedata.normalize('NFKC',x))
def plus(x):return re.sub(r'[0-9]+',lambda m:str(int(m[0])+int(int(m[0])>=5)),x)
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
assert len(out)==61 and len(orig)==60
first={1:2,11:4,15:4,21:4,22:4,24:5,23:5,27:5,16:11,17:14}
assert read(w/'after.json')['first']=={str(k):v for k,v in first.items()}
provenance={}
changes=read(w/'page-changes.json')
new=[4,5,22,51]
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
 for n in range(1,62):
  if n in new:continue
  o=n-int(n>=6)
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
  if k.startswith(('ppt/embeddings/','ppt/slides/charts/','ppt/slideMasters/','ppt/slideLayouts/')):
   assert z.read(k)==old.read(k)
assert old_text==50
report=dict(first_appearance=provenance,thesis=thesis.name,thesis_sha256=h(thesis),original_hash=h(w/'reference.pptx'),content_changes=new,page_reference_changes=changes,unchanged_bodies=old_text,unchanged_including_updated_page_references=57)
Path('checks/references.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print('Confirmed all 10 first appearances against the thesis and checked the 57 carried-over slides and notes.')

# Permanent handouts use the numbering in the 61-page PDF.
questions=shift((prev/'想定問答.md').read_text()).replace('09-r8再編版','09-r8 関連研究改訂版').replace('補足1を21とする通し番号','補足1を22、補足40を61とする通し番号')
q25="""### 25　既存の選好推定、効用関数、集団意思決定を組み合わせただけではないか（4〜5、11〜12、14〜17、22、41、51〜61頁）

**口頭での回答**　比較に基づくベイズ更新、重み付き効用、複数人の評価の集約には先行例があります。私が設計したのは、誰がどの場所で何を求めたかを、その時点で実際に選べた編集候補に結び付ける手続きです。例えば、希望が繰り返されたときには、前の提示案で実現しなかったことと、当時もっと改善できる候補があったことを照合します。候補がなかった場合と、選択規則のために選ばなかった場合を区別し、選択を変えた規則と双方への影響を検証できます。

**既存研究から採り入れた考え方と、広場での設計**

- Reillyら [11] は利用者が選んだ修正要求を、Konishiら [15] は交渉相手自身の提案と発話を利用します。広場では支援側が案を選びます。それを参加者の提案として数えると、システムの選択を本人の意向と取り違えます。本人が述べた希望の水準を満足度関数に、項目間の比較を重要度のベイズ更新に使い、提示後の再要求は履歴と照合して別に補正します。
- Sobrieら [21] は代替案を比べた判断から部分価値関数を推定します。Jovineら [22] のLISTEN-Uでは言語モデルが首位候補を批評します。本研究では、発話の意味に応じて用意した満足度関数を選び、本人役が実際に述べた反応を使います。関数形と補正係数0.25は本研究の設定です。これらの論文が当該設定の妥当性を実証したわけではありません。
- Bakkerら [24] は個人別の同意の予測から文案を選択します。Ghavamiら [23] は土地利用の修正案が他者に受け入れられる確率を示します。Hanら [27] では二人の役割と目標を事前に設定し、仲介役は発話や家具の配置情報を使って提案し、参加者が操作します。本研究では、支援側が編集候補を列挙し、必須条件などを確認したうえで各人の推定効用から不満を集約して配置を選びます。効用、実際の配置変更、提示後の反応を別々に確認します。

**実際に何を検証できたか**　14頁の統制比較では、東の席を優先した2発話で案が変わっても、東は両案とも9席でした。増えたのは相手の望む総席数です。41頁の基本方式では舗装候補が242件ありましたが、維持などの条件の未達数が先に効きました。17頁の対話では、同じ候補を再要求の補正なしで比べると西に2台、実際に提示した案では東に2台です。補正後の同じ重みで比べるとXの推定効用は0.385から0.393に上がり、Yはどちらも約0.717です。複数項目の補正が同時に働きました。西の案への反応や、人間の合意形成への効果、先行手法に対する優位性は分かりません。

**示す図表**　要点は補足1（22頁）。研究ごとの原文と解説は補足30（51頁）の案内から参照できます。

"""
questions=questions[:questions.index('### 25　')]+q25+questions[questions.index('### 26　'):]
assert re.findall(r'^### (\d+)　',questions,flags=re.M)==list(map(str,range(1,31)))
assert all(1<=int(i)<=61 for i in re.findall(r'(\d+)頁',questions))
Path('想定問答.md').write_text(questions)


oldrecord=(prev/'出典記録.md').read_text()
rec = markdown(oldrecord[:oldrecord.index('## 公刊資料')])
citations = markdown(oldrecord[oldrecord.index('## 各頁の直接引用の一覧'):])
rec=rec.replace('研究共有・公聴会用再編版の出典記録','研究共有・公聴会用　関連研究改訂版の出典記録')
rec=rec.replace('頁は表紙を1とするスライドの番号。','本編は1〜21頁、補足は22〜61頁。頁は表紙を1とする通し番号。')
rec=rec.replace('## 正本と参照範囲','''## 今回の改訂

- [関連研究補足版](../seminar_2026-12-28_09-r8-related/) の本編20枚・補足40枚を基にした。旧4頁を4・5頁の比較表に分け、補足1を22頁の質疑用比較表、補足30を51頁の文献案内とした。旧5頁以降は通し番号に1を加えた。補足番号は維持した。
- 発表者ノート、[想定問答25](想定問答.md)、[関連研究の読み方](関連研究の読み方と発表者ノート.md) に、既存手法から取り入れた考え方、今回設計した規則、検証できた範囲を記した。文献ごとの原文の該当箇所は[公刊資料](#公刊資料)に示す。
- 4頁冒頭の二つの発言は説明用の作例。実際の対話での引用に含めない。52〜61頁でも説明のための作例、原論文の実験、09-r8の結果を区別する。補足1の数値は14・17・31・41・46・47頁と同じ保存結果を使った。

## 正本と参照範囲''')
rec=re.sub(r'^- \[論文保存版の照合票\].*','- [初版の入力照合記録](assets/inputs.sha256) はリポジトリ直下を基準とする。論文の版は [09-r8の照合票](../../doc/thesis_submission/releases/files-draft09-r8.sha256) に対応。今回の改訂で照合した原稿・スライド・文献の記録は [references.json](checks/references.json) を参照。',rec,flags=re.M)
rec=rec.replace('| 22、51 | 09-r8参考文献、保存版の references.bib | 初出の頁に短い書誌を掲載。公刊資料の番号を維持。 |','| 4〜5、22、51〜61 | 09-r8の2.2〜2.5節、表2.1、4.2〜4.6節、参考文献、下記の原論文 | 4・5頁に著者、題名、掲載先、年を記載。51頁は初出と補足の索引。研究ごとの手順、具体例、論文の実験は52〜61頁。 |')
assert '印刷47頁' in rec and '| 44右 |' in rec and '| 16、44左 |' in rec
citations=citations.replace('2〜3、10頁の作例','2〜4、10頁の作例')
citations=citations.replace('## 各頁の直接引用の一覧','## 09-r8の発話を直接引用した箇所')
meta={
 1:('musashino2024','補足8','武蔵野市のワークショップ資料1頁。敷地、班別案と本人役の区別。','[敷地資料](../../doc/ideal_image/sakaiminami/README.md)'),
 11:('reilly','補足31','3.2節の多属性効用を使う方式。利用者が選ぶ複合的な修正要求に対応する商品を新たな基準にして、希望属性値と重みを更新。4節に利用者実験。'),
 15:('konishiACL','補足32・33','3.1〜3.3節、式（5）。相手の提案と発話の手掛かりから仮説の確率を更新。広場では支援側が提示した配置を本人の提案として扱わない。'),
 21:('sobrie','補足34・35','著者公開稿の2節、表1・2、図1、結論。代替案間の優劣や同等の判断から、項目ごとに多項式やスプラインで表す部分価値関数を推定。引用年は掲載誌の2018年。'),
 22:('jovine','補足36','IJCAI掲載書誌・要旨と著者公開稿3.2節、Algorithm 1。LISTEN-Uでは自然言語の優先事項から初期重みを設定し、言語モデルが首位の候補を批評して再調整する。LISTEN-Tとは区別。','[IJCAI](https://ijcai.org/proceedings/2026/403)・[著者公開稿](https://arxiv.org/pdf/2510.25799)'),
 24:('bakker','補足37・38','図1および原論文5頁。個別の同意の予測と社会的厚生関数による文案選択、参加者による評価を区別。広場の集約式や係数とは別。'),
 23:('ghavami','補足39','3.2節の式（4）、4.2節の式（5）と会議の手順。本人の利得、他者の平均利得、利得の範囲を考慮。用途を交換した案について他者の受容確率を示す。'),
 27:('han','補足40','4453〜4454頁、3.1節・3.2節。役割と目標は実験前に指定。仲介には発話、部屋ごとの家具の種類・数などを利用。4457頁のP7・P8の例では机の交換を提案し、参加者が家具を操作。手元の掲載論文PDFを照合。','[原論文のDOI](https://doi.org/10.1109/TVCG.2026.3679103)'),
 16:('luce','補足4','比較の尤度に利用する選択確率の考え方。仮説の設定と事前分布は09-r8第4章。','[原文](https://doi.org/10.4249/scholarpedia.8077)'),
 17:('llamazaresRS','補足10・11','順位和重みの参照先。実験の比較条件は09-r8第5章。','[DOI](https://doi.org/10.1016/j.ejor.2024.04.021)')}
rec+='''## 公刊資料

[第2章](../../doc/thesis_submission/releases/source-draft09-r8/chapters/02_related.tex)、[文献情報](../../doc/thesis_submission/releases/source-draft09-r8/references.bib)、[既存の文献確認記録](../../doc/thesis_submission/notes/literature.md) に対応。初出時の表記は09-r8の参考文献とPDFおよびPowerPointの脚注で照合した。未公刊の修士論文は引用していない。

| 初出頁 | 文献番号・キー | 詳細 | 原文の対応箇所と本資料での扱い | 参照先 |
|---|---|---|---|---|
'''
bibfile=Path('../../doc/thesis_submission/releases/source-draft09-r8/references.bib').read_text()
for n,i in first.items():
 key,guide,content,*link=meta[n]
 assert '{'+key+',' in bibfile
 url=link[0] if link else '[原文]('+papers[str(n)]['url']+')'
 rec+=f'| {i} | [{n}] '+chr(96)+key+chr(96)+f' | {guide} | {content} | {url} |\n'
rec+='\n### 初出時の書誌\n\n'+'\n\n'.join(v['citation'] for k,v in provenance.items())+'\n\n'
rec+='4・5頁の比較は各研究が扱う情報と手続きを対照したもの。関数形、尺度、補正係数0.25、集約の設定は09-r8の研究上の仮定で、これらの論文が妥当性を裏付けたとは扱わない。先行研究と本研究の性能を直接比較した実験はない。\n\n'
Path('出典記録.md').write_text(rec+citations)

guide=(rel/'関連研究の読み方と発表者ノート.md').read_text()
front=markdown(guide[guide.index('## まず区別'):guide.index('## 発表者ノート')])
front=front.replace('仮想空間での二人の話し合いに仲介役が加わり、家具の変更を助言する。','役割と目標を与えられた二人を、発話や家具の情報を使う仮想エージェントが仲介する。')
guide='# 関連研究7本の読み方と発表者ノート\n\n全61頁の関連研究改訂版に対応。本編4・5頁で比較し、補足1（22頁）で本研究の記録を使って独自性と検証の範囲を説明する。補足30（51頁）は索引。各研究の詳細は補足31〜40（52〜61頁）を参照。\n\n'+front+'## 該当頁の発表者ノート\n\n'
talk=Path('発表者ノート.md').read_text()
pages=re.split(r'(?=^## \d\d　)',talk,flags=re.M)
assert len(pages)==62
guide+='\n\n'.join(pages[i].strip() for i in [4,5,22]+list(range(51,62)))+'\n'
Path('関連研究の読み方と発表者ノート.md').write_text(guide)
for f in ['出典記録.md','発表者ノート.md','想定問答.md','関連研究の読み方と発表者ノート.md']:
 for link in re.findall(r'\]\(([^)]+)\)',Path(f).read_text()):
  if not link.startswith(('https://','http://','#')):
   assert Path(link.split('#')[0]).exists(),(f,link)
assert all((rel/f.name).exists() for f in rel.glob('*.pptx'))
assert h(next(rel.glob('*.pptx')))==h(w/'reference.pptx')
assert h(next(rel.glob('広*.pdf')))==h(w/'reference.pdf')
for k in ('validation.json','page-changes.json'):
 shutil.copyfile(w/k,Path('checks')/k)
print('Saved the 30 questions, source record and annotated reading guide.')

