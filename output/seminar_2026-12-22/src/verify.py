"""Compare the released slide text, visible PDF, notes, and a rehearsal script."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET
from collections import Counter
import re, json, subprocess, unicodedata as ud, hashlib
w=Path("work")
deck=json.loads((w/'talk.json').read_text())
read=lambda s: json.loads((w/s).read_text())
proof=read('validation.json')
assert hashlib.sha256((w/'checked.pptx').read_bytes()).hexdigest()==proof['finalSha256']
assert all(not proof[t]['finding_count'] for t in ('packageIntegrity','presentationLayout'))
ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
clean=lambda s: re.sub(r'\s+','',ud.normalize('NFKC',s))
def gettext(el):
 return ''.join(el.xpath('.//a:t/text()',namespaces=ns))
def run(*cmd):return subprocess.check_output(cmd,text=True)
pdf=run('pdftotext','-layout','work/checked.pdf','-').split('\f')
if not pdf[-1].strip():pdf.pop()
assert len(pdf)==len(deck)
print('Slides',len(deck))
statistics=Counter()
problems=[]
with ZipFile(w/'checked.pptx') as z:
 for i,(s,v) in enumerate(zip(deck,pdf),1):
  assert s['id']==i
  slide=ET.fromstring(z.read('ppt/slides/slide%d.xml'%i))
  notes=ET.fromstring(z.read('ppt/notesSlides/notesSlide%d.xml'%i))
  nt=clean(gettext(notes))
  for key in ('script','point','link','ref','src'):
   assert clean(s[key]) in nt,(i,key)
  # The spoken paragraphs are contiguous. Time and visual cues come after them.
  if s['sec']:
   paragraphs=[gettext(t) for t in notes.findall('.//a:p',ns)]
   off=paragraphs.index('Notes')+1
   assert paragraphs[off:off+len(s['readAloud'])]==s['readAloud'],i
   assert paragraphs[off+len(s['readAloud'])].startswith('【目安 '),i
  txt=gettext(slide)
  if i>1:
   for credit in s['src'].splitlines():
    assert clean(credit) in clean(txt) and clean(credit) in clean(v),(i,credit)
  for item in [s['sub'],s['title'],*s['items']]:
   if isinstance(item,str) and not item.startswith(('図　','配置図　')):
    assert clean(item) in clean(txt),(i,item)
  assert not any(p in v+nt+txt for p in ['/Users/', 'project-master-root', 'doc/thesis_', 'file://', 'work/', '�','TODO','TBD'])
  for name in ('p:grpSp','a:tbl','p:pic','p:sp'):
   statistics[name]+=len(slide.xpath('.//'+name,namespaces=ns))
  a=Counter(clean(txt)); b=Counter(clean(v))
  if i>1:a.update(str(i))
  if a!=b:problems.append((i,dict(a-b),dict(b-a)))
  assert (w/('final-%02d.png'%i)).stat().st_size>5000
print('Native objects',statistics)
print('Text differences',problems)
assert not problems
for name,d in json.loads(Path('assets/layouts.json').read_text()).items():
 assert 3*len(d['benches'])==d['seats'],name
print('Speaker notes, visible text and seating totals OK')
exec(compile(Path('src/script.py').read_text(),'src/script.py','exec'))

assert all('\n\n'.join(x['readAloud']) in Path(f).read_text() for x in deck if x['sec'] for f in ['発表原稿.md','読み上げ用.md'])
print('Reading copy matches the speaker notes.')

# Verify the spoken paragraphs by reading all three products independently.
oraltext=Path('読み上げ用.md').read_text()
fulltext=Path('発表原稿.md').read_text()
voicepages=re.split(r'^## \d+　[^\n]+\n\n\*\*[^\n]+\n\n',oraltext,flags=re.M)[1:]
parts=re.findall(r'^\*\*原稿\*\*\n\n(.*?)\n\n\*\*指す箇所\*\*',fulltext,re.M|re.S)
assert len(parts)==len(voicepages)==20
extracted=[]
with ZipFile(w/'checked.pptx') as z:
 for i,it in enumerate(deck,1):
  sl=ET.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
  n=ET.fromstring(z.read(f'ppt/notesSlides/notesSlide{i}.xml'))
  ps=n.xpath('.//p:sp[p:nvSpPr/p:nvPr/p:ph[@type="body"]]//a:p',namespaces=ns)
  t=[gettext(k) for k in ps]
  j=t.index('Sources')
  assert t[0]=='Notes' and t[j-2:j]==['','']
  for k in [0,j]:assert ps[k].xpath('a:r/a:rPr[@b="1" or @b="true"]',namespaces=ns)
  for k in list(range(1,j-2))+list(range(j+1,len(ps))):
   assert ps[k].xpath('a:pPr/a:buChar',namespaces=ns),(i,k)
  assert t[j+1:]==[v for v in [*it['src'].splitlines(),it['ref']] if v]
  if i<=20:
   stop=next(k for k,s in enumerate(t) if s.startswith('【目安 '))
   spoken='\n\n'.join(t[1:stop])
   assert spoken==voicepages[i-1].strip()==parts[i-1],i
   assert not re.search(r'でしょうか|[？?]|ございますか|ませんか。|ますか。',spoken)
   extracted.append(spoken)
  if i<=5:assert '席' not in gettext(sl)+gettext(n)
  for node in sl.xpath('.//a:rPr/a:solidFill/a:srgbClr',namespaces=ns):
   header=node.xpath('ancestor::a:tr[not(preceding-sibling::a:tr)]',namespaces=ns)
   assert node.get('val')==('FFFFFF' if header else '000000'),(i,node.get('val'))
  for src in (gettext(sl),gettext(n),pdf[i-1]):
   assert not re.search(r'修士論文|修論|第[0-9４]+稿|未公刊|thesis_submission|pw-v\d+|第\d+章|表6\.\d+|図6\.\d+',src)
  if i in (2,10):
   for k,grp in enumerate(sl.xpath('.//p:grpSp',namespaces=ns)):
    labels=[]
    for el in grp.xpath('p:sp',namespaces=ns):
     tag=el.xpath('p:nvSpPr/p:cNvPr/@name',namespaces=ns)[0].split('_')[-1]
     labels.append(tag)
     if tag in ('ベンチ','追加ベンチ','移動先'):
      assert el.xpath('p:spPr/a:solidFill/a:srgbClr/@val',namespaces=ns)==[{'ベンチ':'102E4C','追加ベンチ':'C2470B','移動先':'126ACC'}[tag]]
     if tag=='移動前':assert el.xpath('p:spPr/a:ln/a:prstDash[@val!="solid"]',namespaces=ns)
    assert [labels.count(j) for j in ['ベンチ','追加ベンチ','移動先','移動前','矢印の先端']]==[[2,0,0,0,0],[1,1,1,1,1],[2,2,0,0,0]][k+(i==10)]
  if 21<=i<=33:
   import posixpath
   r,k=([ (1,j) for j in (0,1,2,3,10) ] + [(2,j) for j in (0,1,2,3,4,5,6,10)])[i-21]
   assert it['turn']==dict(r=r,k=k)
   rr=json.loads(Path('src/dialogues.json').read_text())['records'][f'r{r}B'][f'P{k:03d}']
   assert ('第'+str(k)+'案' if k else '初発') in it['title']
   rels=ET.fromstring(z.read(f'ppt/slides/_rels/slide{i}.xml.rels'))
   files={e.attrib['Id']:e.attrib['Target'] for e in rels}
   hashes=[]
   for a in sl.xpath('.//a:blip',namespaces=ns):
    rel=files[next(iter(a.attrib.values()))]
    hashes.append(hashlib.sha256(z.read(posixpath.normpath(posixpath.join('ppt/slides',rel)).lstrip('/'))).hexdigest())
   assert hashes==[rr['sha256']],i
   ab=rr['order']
   assert ab==(['G3','G4'] if r==1 else ['G4','G3'])
   for k2,g in enumerate(ab):
    q=rr[g]
    assert it['items'][2+2*k2].replace('\n','')==q and q in gettext(sl) and q in fulltext,(i,g)
    assert re.sub(r'\s','',q) in re.sub(r'\s','',pdf[i-1]),(i,g)
   assert gettext(sl).index(rr[ab[0]]) < gettext(sl).index(rr[ab[1]])
  if i in (15,17):
   first=i==15
   rr=json.loads(Path('src/dialogues.json').read_text())['records']['r1B' if first else 'r2B']['P003' if first else 'P006']
   quotes=re.findall(r'([34])班役「([^「」]*)」',gettext(sl))
   assert ['G'+u for u,v in quotes]==rr['order'],(i,quotes)
   for u,v in quotes:assert v in rr['G'+u],(i,u,v)
   labels=[q.xpath('p:sp/p:nvSpPr/p:cNvPr/@name',namespaces=ns) for q in sl.xpath('.//p:grpSp',namespaces=ns)]
   assert [[sum(v.endswith('_'+t) for v in li) for t in ('追加ベンチ','対象ベンチ')] for li in labels]==([[0,0],[2,0]] if first else [[0,1],[1,1]])
assert len(deck)==50 and deck[19]['title']=='まとめ'
assert '西側にもにぎわいが広がると思います' in extracted[15] and '西側にもにぎわいが広がると思います' in deck[29]['items'][4].replace('\n','')
assert extracted[-1].endswith('以上です。') and sum(it['sec'] for it in deck)<900
(w/'spoken-from-pptx.json').write_text(json.dumps(extracted,ensure_ascii=False,indent=2))
for f in ['発表原稿.md','読み上げ用.md','想定問答.md']:
 assert not re.search(r'修士論文|修論|第[0-9４]+稿|未公刊|thesis_submission|pw-v\d+|第\d+章|表6\.\d+|図6\.\d+',Path(f).read_text())
qa=Path('想定問答.md').read_text()
assert [int(v) for v in re.findall(r'^### (\d+)．',qa,re.M)]==list(range(1,20))
assert len(re.findall('^参照スライド',qa,re.M))==19
print('Notes and scripts match verbatim on all 20 main slides. Footers, Q&A, quote text, map colors and timing verified.')
