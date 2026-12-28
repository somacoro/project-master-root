"""Validation of exported materials. No study engine, network or model calls."""
from pathlib import Path
from collections import Counter, defaultdict
import json, os, re, math, subprocess, unicodedata as ud, zipfile, hashlib
from lxml import etree as et
from PIL import Image
os.chdir(Path(__file__).resolve().parents[1])
w=Path("work")
def js(file):
    return json.loads(Path(file).read_text(encoding="utf-8"))
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(v):
    return re.sub(r"\s","",ud.normalize("NFKC",v))
def output(*args):
    result=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    assert not result.stderr,result.stderr
    return result.stdout.decode("utf8")
ppt,pdf=w/"checked.pptx",w/"checked.pdf"
pdftext=output("pdftotext","-layout",pdf,"-").split("\f")
(w/'pages.txt').write_text("\f".join(pdftext),encoding='utf-8')
bbox=et.fromstring(output("pdftotext","-bbox-layout",pdf,"-").encode(),et.XMLParser(no_network=True))
pages=bbox.xpath('//*[local-name()="page"]')
fontinfo=output('pdffonts',pdf).splitlines()[2:]
assert fontinfo and all(f.split()[-5:-2]==['yes']*3 for f in fontinfo)
r=js(w/'validation.json')
assert r['finalSha256']==sha(ppt)
for k in ['packageIntegrity','presentationLayout']:
    assert r[k]['finding_count']==0
slides,groups=js(w/'talk.json'),js(w/'groups.json')
D,Q,R=[js('assets/'+f+'.json') for f in ['layouts','quotes','checked']]
a='{http://schemas.openxmlformats.org/drawingml/2006/main}'
p='{http://schemas.openxmlformats.org/presentationml/2006/main}'
def strings(x):
    return [e.text for e in x.iter(a+'t') if e.text]
def coords(el,w='x',h='y'):
    return [int(el.get(s))/9525.0 for s in (w,h)]
err=[];maps=[];counts=Counter();tables=[];notes=[];per=[];markers=[]
def match(x,y):
    assert len(x)==len(y)
    err.extend(abs(b-c) for b,c in zip(x,y))
    assert max(err)<0.002,(x,y)
def compare(group,d):
    k=d['key'];data=D[k];scale=d['scale']
    assert abs(d['width']-scale*(32 if k.startswith('L') else 42.5))<0.001
    def XY(x,y):
        return [d['left']+x*scale, d['top']+((26 if k.startswith('L') else 41.5)-y)*scale]
    xf=group.find(p+'grpSpPr/'+a+'xfrm')
    for off in ['off','ext']:
        assert xf.find(a+off).attrib==xf.find(a+'ch'+off.capitalize()).attrib
    lists={'芝生':'lawn','舗装':'pave','屋根':'roof','テーブル':'tables','ステージ':'stages',
           '既存樹木':'trees','新植':'addedTrees','ベンチ':'benches','移動先':'benches','追加ベンチ':'benches','敷地':'boundary','施設':'facility'}
    used=Counter()
    for sp in group.findall(p+'sp'):
        name=sp.find(p+'nvSpPr/'+p+'cNvPr').get("name")
        assert name.startswith(d["prefix"]),name
        label=name.split('_')[-1]
        if label not in lists:continue
        source=lists[label]; records=data[source]
        xf=sp.find(p+'spPr/'+a+'xfrm')
        lx,ty=coords(xf.find(a+'off'));wid,ht=coords(xf.find(a+'ext'),'cx','cy')
        idx=used[source]
        if source in ['boundary','facility']:
            nodes=sp.findall('.//'+a+'path//'+a+'pt')
            assert len(nodes)==len(records)
            for node,point in zip(nodes,records):
                dx,dy=coords(node)
                match([lx+dx,ty+dy],XY(*point))
        elif source in ['lawn','pave','roof']:
            x1,y1,x2,y2=records
            match([lx,ty,lx+wid,ty+ht],XY(x1,y2)+XY(x2,y1))
        else:
            item=records[idx]
            match([lx+wid/2,ty+ht/2],XY(*item[:2]))
            if source in ['tables','stages']:
                match([wid,ht],[q*scale for q in item[2:]])
            if source=='benches':
                assert (wid>ht)==(item[2]>item[3])
                assert abs((int(xf.get('rot',0))/60000-data['rotations'][idx]+180)%360-180)<0.001
        used[source]+=1
    for source in set(lists.values()):
        n=int(bool(data.get(source))) if source in ['lawn','pave','roof','boundary','facility'] else len(data.get(source,[]))
        assert n==used[source],(k,source,n,used[source])
    assert used['benches']*3==data['seats']
    counts.update(used)
    maps.append(dict(slide=d['id'],layout=k,candidate=data['sourceTag'],shown=data['shown'],pixels_per_metre=round(scale,6),objects=used))
for n in set(g['id'] for g in groups):
    assert len({g['scale'] for g in groups if g['id']==n})==1
assert len(slides)==len(pages)==39 and len(pdftext)==40
with zipfile.ZipFile(ppt) as z:
    assert z.testzip() is None
    doc=et.fromstring(z.read('ppt/presentation.xml'))
    sz=doc.find(p+'sldSz')
    assert [sz.get(s) for s in ('cx','cy')]==['12192000','6858000']
    assert not any('vbaProject' in s for s in z.namelist())
    for i,(s,t,pg) in enumerate(zip(slides,pdftext,pages),1):
        root=et.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
        ns=et.fromstring(z.read(f'ppt/notesSlides/notesSlide{i}.xml'))
        assert s['id']==i and s['cues'] and s['sources']
        assert strings(ns)==['Notes',*s['cues'],'Sources',*s['sources']],i
        pars=list(ns.iter(a+'p'));spos=3+len(s['cues'])
        assert all(pars[x].find('.//'+a+'rPr').get('b')=='1' for x in (0,spos))
        assert strings(pars[spos])==['Sources'] and all(not strings(pars[k]) for k in (spos-2,spos-1))
        assert len(list(ns.iter(a+'buChar')))==len(s['cues'])+len(s['sources'])
        notes.append('## '+str(i).zfill(2)+'　'+s['title'].replace('\n','')+'\n\n'+'\n\n'.join(s['cues'])+'\n\n**参照箇所**\n\n'+'\n'.join('- '+v for v in s['sources']))
        body=''.join(strings(root))
        assert not any(c in t+body for c in ['\ufffd','\u25a1','\x00'])
        assert not re.search(r'09-r3|修正版3|利用目的はAIで補|v3[01]|未公刊|研究経過報告書|/Users/',body+''.join(strings(ns)))
        diff=Counter(norm(body)+(str(i) if i>1 else ''));diff.subtract(norm(t))
        assert not +diff and not -diff,(i,+diff,-diff)
        for fname in ('title','section','subtitle','foot'):
            for line in s[fname].splitlines():
                if not any(norm(line) in norm(x) for x in t.splitlines()):markers.append((i,fname,line))
        for quote in s['quotes']:
            assert quote['text'] in Q[quote['key']] and quote['text'] in body
        gr=root.findall('.//'+p+'grpSp');ref=[g for g in groups if g['id']==i]
        assert len(gr)==len(ref)==len(s['fig'])
        for el,d in zip(gr,ref):compare(el,d)
        if i==32:
            area=js('assets/area_table64.json')
            for row in list(root.iter(a+'tr'))[1:]:
                cells=[''.join(strings(el)) for el in row.findall(a+'tc')]
                other,rep=re.search('第(3|5)班　([12])',cells[0]).groups()
                key='N1x'+other+'_r'+rep+('_FH' if cells[1]=='全履歴LLM' else '_B')
                assert [float(n) for n in cells[-2:]]==[area[key]['lawn_area'],area[key]['surf_paved_total']]
                assert cells[3]==('第'+str(area[key]['first_y'])+'巡' if area[key]['first_y'] else 'なし')
                assert [int(v) for v in cells[2].split('/')]==R['trials'][key][::-1]
        nt=len(root.findall('.//'+a+'tbl'))
        tables.extend([i]*nt)
        png=w/f'final-{i:02d}.png'
        with Image.open(png) as im:
            assert im.size in [(1280,720),(1280,721)]
            im.verify()
        words=pg.xpath('.//*[local-name()="word"]')
        width,height=[float(pg.get(f)) for f in ('width','height')]
        assert abs(width/height-16/9)<0.0001 and words
        boxes=[[float(b.get(f)) for f in ('xMin','yMin','xMax','yMax')] for b in words]
        assert all(x>0 and y>0 and x2<width and y2<height for x,y,x2,y2 in boxes)
        if i>1:assert any(b.text==str(i) and bb[0]>880 and bb[1]>494 for b,bb in zip(words,boxes))
        for j,(x,y,X,Y) in enumerate(boxes):
            for k in range(j):
                u,v,U,V=boxes[k]
                if min(X,U)-max(x,u)>min(X-x,U-u)*0.40 and min(Y,V)-max(y,v)>min(Y-y,V-v)*0.50:
                    markers.append((i,'overlap',words[j].text,words[k].text))
        per.append(dict(slide=i,chars=len(norm(t)),tables=nt,plans=s['fig'],notes=len(s['cues']),quotes=[v['key'] for v in s['quotes']],sha256_png=sha(png)))
assert len(maps)==36 and len(D)==27
assert {m['layout'] for m in maps}==D.keys()
assert not markers,markers
# Numbering and case-specific checks for the December 25 submission.
def has(n,*parts):
    for val in parts:assert norm(val) in norm(pdftext[n-1]),(n,val)
has(1,"令和8年12月25日")
has(2,'第5班（AIによる合成案）','第1班（市の班別案）','LLM','提示済み')
has(3,'第7巡','第8巡','7台','9台','舗装')
has(4,'RQ1','RQ2','RQ3','[27]','[15]')
has(5,'基準案','編集候補','人物別','反応')
has(7,'ベイズ更新','過去の希望','提示量','当時の候補','1.25倍')
has(8,'未達数','必須条件','名指しした物体','編集ペナルティ')
has(9,'50/50件','47/50件','28発話','順位和重み方式')
has(10,'等重みの案に比べて3席','39 m²','530.5 m²','491.5 m²')
has(11,'36発話','14発話','8発話','標準の集約条件では','18時点')
has(12,'市の班別案','5対話','30席')
has(13,'全履歴LLM方式（FH）','最大2編集','8対話中4対話','理由')
has(14,'第2〜10巡','242件','第7巡以降','1件','3件')
has(15,'芝生が残れば満点','項目と重みを保って','提示済み','未提示','総面積は351 m²','舗装 348.25 m²','3,311位','4時点中1時点')
has(16,'増席を肯定','維持の基準','支援側','−0.051','＋0.036','未提示')
has(17,'273 m²')
has(18,'東半分かつ南半分','1 cm','未提示','提示済み')
has(19,'第3班役','66,176件中1件')
has(20,'希望の順位','最大2件','受容に必要な数量条件','6案すべて','28発話中0件','12回の選択中10回')
has(21,'発話の解釈','候補生成','測定','先に比べる条件','得失の比較','未提示の再評価')
has(22,'方式の優越は未検証','五つの段階')
has(23,'10回','6回','無効な試行','望む配置図')
has(24,'直後の選択','後の巡','小数第9位','識別値')
has(29,'標準の集約条件では','8/36','0/36')
has(32,'芝生は利用可能面積','舗装は総面積','Yの初受容')
has(34,'未提示','反復2','提示済み','全履歴LLM方式','入口まで届いていない','南北の通り抜け')
has(35,'第1巡','第2巡','第3巡','第5巡','0席','第4・5巡')
has(36,'1 / 6','3 × 1.25','0.167','0.185','0.20','6席','提示済み')
has(37,'69席','30席','頭打ち','2.3倍','未検証')
has(39,'第1・3・4班役','同じ敷地図','発話はすべてLLMが生成')
for nbr,n in [(1,2),(15,4),(16,7),(17,9),(27,4)]:
    has(39,f'[{nbr}]');has(n,f'[{nbr}]')
for j,keys in [(2,['B7X','B7Y']),(3,['B8X','B8Y']),(34,['F8X','F8Y']),(35,['E1X','E2X','E3X']),(36,['E6X'])]:
    assert [i['key'] for i in slides[j-1]['quotes']]==keys
for j,fig in [(2,['B7']),(3,['B7','B8']),(15,['B7','B8','split']),(18,['E5','west','E6']),(34,['split','F8']),(35,['E5']),(36,['E6'])]:
    assert slides[j-1]['fig']==fig
assert not D['split']['shown'] and D['F8']['shown'] and not D['west']['shown']
assert D['F8']['source']=='N1x5_r2 FH P008'
assert all(D['split'][k]==D['F8'][k] for k in ['lawn','pave'])
assert [m[:2] for m in D['E6']['benches'][-2:]]==[[21.26,4.77],[34.37,4.05]]
assert D['B7']['benches']==D['B8']['benches'][:7] and len(D['B8']['benches'])==9
assert [v['n'] for v in R['lawn_changes']]==[775,1755,2707]
c=R['control']
assert (c['n'],len(c['priorities']),sum(v[-1] for v in c['priorities'].values()),c['n_switched'])==(36,14,8,8)
tr=js("assets/trace.json")
assert tr['paving']['8']['best_paved'][0]==D['split']['sourceTag'] and tr['paving']['8']['best_paved'][1]==3
assert tr['paving']['8']['chosen'][0]==D['B8']['sourceTag']
assert [item['pixels_per_metre'] for item in maps if item['slide']==35]==[item['pixels_per_metre'] for item in maps if item['slide']==36]
assert all(x in Q[k] for k,x in [('W6Y','西側のテーブル'),('W10Y','南側にはまだテーブルがない')])
assert all(1<=int(n)<=39 for v in slides for n in re.findall(r'(\d+)頁',' '.join(v['cues'])))
assert all(s['sources'][0].startswith('修士論文09-r8') for s in slides[1:])
assert all(x["paved"]==242 and (x["lowest_paved_score"]<x["chosen"][2])==(int(n)>=7) for n,x in tr["paving"].items())
assert len(tr['east']['corrected'])==3 and tr['east']['K']==6 and tr['east']['value']==6
assert {s['id'] for s in slides if s['section'].startswith('補足')}==set(range(23,40))
for j,txt in enumerate(pdftext[:39],1):
    assert set(map(int,re.findall(r'補足\s*(\d+)',txt)))<=set(range(1,18))
    if j<39:assert '修士論文09-r8' not in txt
    if j>1:assert slides[j-1]['ref'] and slides[j-1]['foot']
    assert not re.search(r'従来方式|改訂方式|編集費用|第[0-9〜・]+案|P\d{3}_\d{5}|N1x|09-r[1-7]|修正版[1-7]',norm(txt+' '.join(slides[j-1]['cues']+slides[j-1]['sources'])))
    for m in {x["shown"] for x in maps if x['slide']==j}:has(j,'提示済み' if m else '未提示')


# Confirm displayed numerical examples and saved comparisons. No candidate search.
def fmt(i,v,n):
    st=f'{v:.{n}f}'
    assert st in norm(pdftext[i-1]),(i,st)
for i,v in [(6,351/727.5),(6,(1+351/727.5)/2),(25,19/30),(25,11/30),(26,1.25/4.25),(26,1/4.25),(27,.375*19/30+530.5/665.5*11/30),(37,15/69),(37,21/69),(36,tr['east']['base']),(36,tr['east']['adjusted'])]:
    fmt(i,v,3)
for k in ('chosen','best_paved'):fmt(14,tr['paving']['8'][k][2],4)
fmt(36,tr['east']['s'],2)
def smooth(x,y):
    return .05*math.log(math.exp(x/.05)+math.exp(y/.05))
for d1,d2 in [(.1,.7),(.4,.4)]:
    fmt(27,smooth(d1,d2),3);fmt(27,(d1+d2)/2+smooth(d1,d2),3)
for weight in (.5,19/30,2/3):
    for seats,event in [(9,530.5),(12,491.5)]:
        pa=(seats/24+294.5/297)/2
        pb=weight*9/24+(1-weight)*event/665.5
        f=1-(pa+pb)/2+smooth(1-pa,1-pb)
        fmt(28,f+.0002,6)
        if seats==9 and weight==19/30:
            fmt(28,smooth(1-pa,1-pb),6);fmt(28,1-(pa+pb)/2,6)
for k in ('X','Y','F+M'):
    v0,v1=[R['scores'][m][k] for m in ['D0','D3']]
    for v in (v0,v1,abs(v1-v0)):fmt(16,v,3)
for k in ['U:X','U:Y']:
    for v in R['units'][k]:fmt(18,v,3)
assert len(R['calls'])==12 and sum(x[2] for x in R['calls'])==10 and sum(x[3] for x in R['calls'])==1
assert len({x[0] for x in R['calls']})==2
assert R['comparison_evidence']==0
assert R['desk']==D['desk']['sourceTag'] and R['replay']['r1_P008']['RP_Yretain']['D3']==D['split']['sourceTag']
assert R['replay']['r1_P008']['RP']['D3']==D['B8']['sourceTag']
for i in R['replay'].values():
    assert all(j['D2']==j['D3'] for j in i.values())
for n in range(1,23):
    assert not slides[n-1]['section'].startswith('補足')
assert sum(s['section'].startswith('補足') for s in slides)==17
assert all(s['section'].startswith('補足 '+str(i)+'　') for i,s in enumerate(slides[22:],1))
assert tables==[4,6,8,9,11,14,16,20,21,23,24,25,27,28,29,32,33,37]
Path('発表者ノート.md').write_text('# '+slides[0]['title'].replace('\n','')+'\n\n2026年12月25日　渡邊 聡磨　研究内容の共有用（09-r8）\n\n本編は1〜22頁、補足は23〜39頁。ページごとの説明と出典はPowerPointに埋め込んだ発表者ノートと同じです。\n\n'+'\n\n'.join(notes)+'\n',encoding='utf-8')
report=dict(edition='09-r8',slides=len(slides),main=22,appendix=17,notes=len(notes),native_table_slides=tables,plots=len(maps),unique_layouts=len(D),objects=counts,max_xml_error_px=max(err),pdf_embedded_font_subsets=len(fontinfo),pdf_pages=len(pages),text_overlap_flags=markers,package_findings=0,layout_findings=0,pptx_sha256=sha(ppt),pdf_sha256=sha(pdf),pages=per,plans=maps)
Path('checks/verification.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print(json.dumps({k:v for k,v in report.items() if k not in ['pages','plans']},ensure_ascii=False))

