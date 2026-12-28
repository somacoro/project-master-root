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
D.update(js('assets/examples.json'))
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
assert len(slides)==len(pages)==69 and len(pdftext)==70
eqs=[];inventory=js('assets/methods.json');latex=js('assets/latex.json')
import io, posixpath
from openpyxl import load_workbook
c='{http://schemas.openxmlformats.org/drawingml/2006/chart}'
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
        assert all(any('ぁ'<=c<='龯' for c in par) for par in s['cues'])
        assert strings(ns)==['Notes',*s['cues'],'Sources',*s['sources']],i
        pars=list(ns.iter(a+'p'));spos=3+len(s['cues'])
        assert all(pars[x].find('.//'+a+'rPr').get('b')=='1' for x in (0,spos))
        assert strings(pars[spos])==['Sources'] and all(not strings(pars[k]) for k in (spos-2,spos-1))
        assert len(list(ns.iter(a+'buChar')))==len(s['cues'])+len(s['sources'])
        notes.append('## '+str(i).zfill(2)+'　'+('補足'+str(i-29)+'　' if i>29 else '')+s['title'].replace('\n','')+'\n\n'+'\n\n'.join(s['cues'])+'\n\n**参照箇所**\n\n'+'\n'.join('- '+v for v in s['sources']))
        body=''.join(strings(root))
        assert not any(c in t+body for c in ['\ufffd','\u25a1','\x00'])
        assert not re.search(r'09-r3|修正版3|利用目的はAIで補|v3[01]|未公刊|研究経過報告書|/Users/',body+''.join(strings(ns)))
        extra=''
        if i==8:
            runs=[(''.join(strings(r)),next((v.get('val') for v in r.iter(a+'srgbClr')),None)) for r in root.iter(a+'r')]
            for label,number in [('0.5',2),('19/30',1),('11/30',1),('重要度',2)]:
                assert runs.count((label,'125DA7'))>=number, (label,runs)
            for label,number in [('(9 / 24)',2),('(294.5 / 297)',1),('(530.5 / 665.5)',1),('満足度',2)]:
                assert runs.count((label,'B4430B'))>=number, (label,runs)
        if i in [10,11,12]:
            label,num={10:('items',24),11:('types',19),12:('fields',18)}[i]
            assert len(inventory[label])==num and inventory['X']['span'] in body
            rows=[row for tab in root.findall('.//'+a+'tbl')[:3] for row in tab.findall(a+'tr')[1:]]
            assert len(rows)==num
            for row,(idx,name,unit,en) in zip(rows,inventory[label]):
                expected=norm(idx+name.replace('LLMが返した解釈の程度','LLMの解釈の程度')+(unit if i!=11 else ''))
                actual=norm(''.join(strings(row)))
                assert expected==actual,(idx,expected,actual)
                assert en in ''.join(s['cues']+s['sources']),(en,i)
                if (i==10 and int(idx)==12) or (i==11 and int(idx)==1) or (i==12 and int(idx) in [1,3,4,6,7,9]):
                    assert row.find('.//'+a+'rPr').get('b')=='1',(i,idx)
        eqset=s.get('math',[])
        assert len(root.findall('.//{*}oMath'))==len(root.findall('.//{*}svgBlip'))==len(eqset)
        for desc in eqset:
            key=desc['key'];eqs.append(key)
            assert latex[key] in ''.join(strings(ns)),key
            assert z.read('ppt/media/formula-'+key+'.svg').find(b'<path')>0
            with Image.open(w/f'final-{i:02d}.png') as im:
                x,y,dx,dy=[desc[k] for k in ['fx','fy','nw','nh']]
                roi=im.convert('L').crop((x,y,x+dx,y+dy))
                assert sum(roi.histogram()[:195])>max(12,dx*dy*.009),(key,'blank')
        if i==13:
            chart=et.fromstring(z.read('ppt/slides/charts/chart1.xml'))
            curves=list(chart.iter(c+'ser'))
            assert len(curves)==3 and chart.find('.//'+c+'scatterChart') is not None
            for bden,series in zip([727.5,360,None],curves):
                xx,yy=([float(x.text) for x in series.find(c+axis).iter(c+'v')] for axis in ['xVal','yVal'])
                if bden:
                    assert xx==[0,120,240,351,360,480,600,720,727.5]
                    assert all(abs(y-min(x/bden,1))<1e-12 for x,y in zip(xx,yy))
                else:assert xx==[351,351] and yy==[0,.975]
            for num in ('0.482','0.975'):assert t.count(num)==2
        if i==64:
            chart=et.fromstring(z.read('ppt/slides/charts/chart2.xml'))
            extra=''.join(strings(chart))+'0.000.250.500.751.00'
            for den,curve in zip([9,69],chart.iter(c+'ser')):
                vals=[x.text for x in curve.iter(c+'v')]
                label=vals[1:12]
                assert list(map(int,label))==list(range(0,31,3)) and len(vals)==23
                assert all(abs(float(y)-min(float(x)/den,1))<1e-9 for x,y in zip(label,vals[12:]))
                extra+=vals[0]
            extra+=''.join(label)
        if i in (13,64):
            import posixpath
            num,denominators,xs=(1,(727.5,360),[0,120,240,351,360,480,600,720,727.5]) if i==13 else (2,(9,69),range(0,31,3))
            # Read the workbook that belongs to this precise chart regardless of archive order.
            rr=et.fromstring(z.read(f'ppt/slides/charts/_rels/chart{num}.xml.rels'))
            target=next(e.get('Target') for e in rr if e.get('Type').endswith('/package'))
            filename=posixpath.normpath(posixpath.join('ppt/slides/charts',target)).lstrip('/')
            wb=load_workbook(io.BytesIO(z.read(filename)),data_only=True)
            rows=list(wb.active.values)
            assert any('4.3節' in str(z0) for row in rows for z0 in row)
            for idx,xv in enumerate(xs,1):
                for col,denom in enumerate(denominators):
                    assert float(rows[idx][2*col])==xv
                    assert abs(float(rows[idx][2*col+1])-min(xv/denom,1))<1e-10
        diff=Counter(norm(body+extra)+(str(i) if i>1 else ''));diff.subtract(norm(t))
        assert not +diff and (not -diff or i==13),(i,+diff,-diff)
        if i==13:
            for caption in ['芝生の面積と満足度','破線は351 m²','現在量を維持','360 m²で十分','芝生の利用可能面積','0.00','0.25','0.50','0.75','1.00']:
                assert norm(caption) in norm(t),caption
        for fname in ('title','section','subtitle','foot'):
            for line in s[fname].splitlines():
                if not any(norm(line) in norm(x) for x in t.splitlines()):markers.append((i,fname,line))
        for quote in s['quotes']:
            assert quote['text'] in Q[quote['key']] and quote['text'] in body
        gr=root.findall('.//'+p+'grpSp');ref=[g for g in groups if g['id']==i]
        assert len(gr)==len(ref)==len(s['fig'])
        for el,d in zip(gr,ref):compare(el,d)
        if i==46:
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
assert len(maps)==44 and len(D)==30
assert {m['layout'] for m in maps}==D.keys()
assert not markers,markers
assert len(eqs)==23 and len(set(eqs))==23
assert r['presentationLayout']['warning_count']==0
for validator in ('fontSelection','nativeTableArithmetic','nativeChartTitles','nativeChartValidation','firstPartyImport'):
    assert r[validator]['passed']
# Page-specific guards for the 28 December presentation.
def has(n,*parts):
    for val in parts:assert norm(val) in norm(pdftext[n-1]),(n,val)
has(1,'令和8年12月28日','渡邊聡磨')
has(2,'説明用の配置例','AI合成案','[1]','中央')
has(3,'配置例','4台','西側')
has(4,'[11]','[15]','[21]','[22]','LISTEN-U','部分価値関数','ベイズ更新','提示案と当時の候補','希望の水準を満足度関数に')
has(5,'[24]','[23]','[27]','社会的厚生関数','役割と目標','発話','配置情報','参加者が家具を動かす','必須条件を満たす編集候補')
has(30,'242件','340候補','提示案は東に2台','Xの推定効用','同じ')
has(6,'RQ1','RQ2','RQ3','過程を支援')
has(7,'第2巡','第3巡','希望の水準','再要求','第一候補')
has(8,'L字型広場の計算例','19/30','11/30','「×」の左が重要度、右が満足度','0.530','0.683','席')
has(9,'PB','数量','優先','言語モデル','公開履歴')
has(10,'24の評価項目','項目12','可否','席・人')
has(11,'19種類','種類01','十分量','案全体の受容')
has(12,'18欄','8件のうち','1件','19種類','24項目')
has(13,'0.481','0.482','0.975','729','727.5','H','351 m²')
has(14,'0.8','0.4','上限','保留')
has(15,'更新前の確率に尤度を掛け','仮説','基礎重み','正規化')
has(16,'PB','0.7','9仮説')
has(17,'当時の候補','第1〜3巡','0席','最大6席')
has(18,'4項目','1.25倍','0.25','正規化')
has(19,'0.185','0.20','0.148','5/27','4/27','7範囲','6項目')
has(20,'必須条件','名指し','不満','0.5 m')
has(21,'第5班役','第1・3・4班役','LLM','人工広場','基本方式','提案方式')
has(22,'36発話','14発話','8発話','340候補','等重みの案に比べて3席','39 m²','530.5 m²','491.5 m²','東は両案とも9席')
has(23,'第7巡','第8巡','7台','9台','舗装','242件','3件','1件')
has(24,'未提示','提示済み','総面積は351 m²','舗装 348.25 m²','3,311位','4時点中1時点')
has(25,'東半分かつ南半分','1 cm','未提示','提示済み','補正なし','補正あり','0.717')
has(26,'第3班役','66,176件中1件')
has(27,'期待した解釈（事前に認めた別解を含む）','RQ1','RQ2','RQ3','50/50件','47/50件','28発話中0件','12回の選択中10回','ベイズ更新は0回')
has(28,'発話の解釈','候補生成','測定','先に比べる条件','得失の比較','未検証')
has(29,'36発話中8発話','提案方式の2対話','再要求の補正','12回の選択のうち1回','増席位置が西から東','双方が受け入れた案はなかった','五つの段階','合意形成','未検証')
has(36,'直後の選択','後の巡','小数第9位','識別値','提示しない')
has(37,'10回','6回','無効な試行','望む配置図')
has(41,'標準の集約条件では','8/36','0/36')
has(46,'芝生は利用可能面積','舗装は総面積','Yの初受容')
has(49,'第2〜10巡','242件','第7巡以降','1件','3件')
has(51,'増席を肯定','維持の基準','支援側','−0.051','＋0.036','未提示')
has(52,'未提示','反復2','提示済み','全履歴LLM方式','入口まで届いていない','南北の通り抜け')
has(53,'273 m²')
has(54,'第1巡','第2巡','第3巡','第5巡','0席','第4・5巡')
has(56,'希望の順位','最大2件','受容に必要な数量条件','6案すべて','28発話中0件','12回の選択中10回')
has(57,'69席','30席','頭打ち','2.3倍','未検証')
has(59,'第1・3・4班役','AI合成案','発話はすべてLLMが生成')
for nbr,n in [(1,2),(11,4),(15,4),(21,4),(22,4),(24,5),(23,5),(27,5),(16,15),(17,22)]:
    has(59,f'[{nbr}]')
    has(n,f'[{nbr}]')
for num,ids in [(11,[52]),(15,[53,54]),(21,[55,56]),(22,[57]),(24,[58,59]),(23,[60]),(27,[61])]:
    for idx in ids:has(idx+8,f'[{num}]')
for j,keys in [(39,['B7X','B7Y']),(40,['B8X','B8Y']),(44,['F8X','F8Y']),(46,['E1X','E2X','E3X']),(47,['E6X'])]:
    assert [i['key'] for i in slides[j+7]['quotes']]==keys
    if j in (39,40):
        for key in keys:
            assert Q[key] in ''.join(slides[22]['cues'])
            assert any(v['text']==Q[key] for v in slides[j+7]['quotes'])
for j,fig in [(2,['ExA','ExB']),(3,['ExShared']),(7,['E2','E3']),(15,['B7','B8']),(16,['B8','split']),(17,['E5','west','E6']),(44,['split','F8']),(46,['E5']),(47,['E6'])]:
    assert slides[j-1+8*int(j>=12)]['fig']==fig
assert D['ExA']['boundary']==D['ExB']['boundary']==D['ExShared']['boundary']==D['B7']['boundary']
assert all(D[u]['shown'] is None for u in ['ExA','ExB','ExShared'])
ee=js('assets/evidence.json')
assert ee['E3']['chosen']==ee['E3']['first_without_adjustment']==D['E3']['sourceTag']
assert ee['PB'][1]['comparison']['preferred']=='rest_seats' and ee['E2Y'][0]['span'] in Q['E2Y']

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
assert [item['pixels_per_metre'] for item in maps if item['slide']==54]==[item['pixels_per_metre'] for item in maps if item['slide']==55]
assert all(x in Q[k] for k,x in [('W6Y','西側のテーブル'),('W10Y','南側にはまだテーブルがない')])
assert all(1<=int(n)<=69 for v in slides for n in re.findall(r'(\d+)頁',' '.join(v['cues'])))
assert all(s['sources'][0].startswith('修士論文09-r8') for s in slides[1:])
assert all(x["paved"]==242 and (x["lowest_paved_score"]<x["chosen"][2])==(int(n)>=7) for n,x in tr["paving"].items())
assert len(tr['east']['corrected'])==3 and tr['east']['K']==6 and tr['east']['value']==6
assert {s['id'] for s in slides if s['section'].startswith('補足')}==set(range(30,70))
for j,txt in enumerate(pdftext[:69],1):
    assert set(map(int,re.findall(r'補足\s*(\d+)',txt)))<=set(range(1,41))
    if j<59:assert '修士論文09-r8' not in txt
    if j>1:assert slides[j-1]['ref'] and slides[j-1]['foot']
    assert not re.search(r'従来方式|改訂方式|編集費用|第[0-9〜・]+案|P\d{3}_\d{5}|09-r[1-7]|修正版[1-7]',norm(txt+' '.join(slides[j-1]['cues'])))
    for m in {x["shown"] for x in maps if x['slide']==j}:has(j,'説明用の配置例' if m is None else '提示済み' if m else '未提示')


# Confirm displayed numerical examples and saved comparisons. No candidate search.
def fmt(i,v,n):
    st=f'{v:.{n}f}'
    assert st in norm(pdftext[i-1]),(i,st)
for i,v in [(8,(9/24+294.5/297)/2),(8,.375*19/30+530.5/665.5*11/30),(13,351/729),(13,351/727.5),(13,351/360),(19,5/27),(19,4/27),(57,15/69),(57,21/69)]:
    fmt(i,v,3)
for k in ('chosen','best_paved'):fmt(49,tr['paving']['8'][k][2],4)
x6=inventory['X6']
assert (inventory['nX'],inventory['nY'],x6['K'],len(inventory['measure']))==(8,6,6,7)
assert len(inventory['X'])==18 and inventory['X']['type']=='wish' and inventory['X']['item']=='seats_near_existing'
assert inventory['X']['quantity']==inventory['X']['comparison']==None
assert [v[1:3] for v in inventory['east']]==[[0,6]]*3 and x6['comparisons']==[]
assert sum(x6['r_used'].values())==3 and all(abs(v-1/6)<1e-9 for v in x6['b'].values())
assert all(abs(x6['w'][k]-(4+r)/27)<1e-12 for k,r in x6['r_used'].items())
def sum_product(xx,yy):return sum(x*y for x,y in zip(xx,yy))
ux=5/27*(351/729+6/30+0)+4/27*(3/3+12/30+12/30)
assert abs(ux-x6['U_chosen'])<1e-9 and '0.393' in latex['UX']
hyp=[i/10 for i in range(1,10)];post=[v/sum(hyp) for v in hyp]
assert abs(sum(post)-1)<1e-12 and abs(sum_product(hyp,post)-19/30)<1e-12
for key,val in [('exampleQ',post[6]),('exampleW',19/30),('exampleW',11/30),('exampleU',19/30*9/24+11/30*530.5/665.5),('exampleR',5/17),('exampleR0',4/17),('UX',ux)]:
    assert f'{val:.3f}' in latex[key],key
def smooth(x,y):
    return .05*math.log(math.exp(x/.05)+math.exp(y/.05))
for d1,d2 in [(.1,.7),(.4,.4)]:
    fmt(35,smooth(d1,d2),3);fmt(35,(d1+d2)/2+smooth(d1,d2),3)
for weight in (.5,19/30,2/3):
    for seats,event in [(9,530.5),(12,491.5)]:
        pa=(seats/24+294.5/297)/2
        pb=weight*9/24+(1-weight)*event/665.5
        f=1-(pa+pb)/2+smooth(1-pa,1-pb)
        fmt(40,f+.0002,6)
        if seats==9 and weight==19/30:
            fmt(40,smooth(1-pa,1-pb),6);fmt(40,1-(pa+pb)/2,6)
for k in ('X','Y','F+M'):
    v0,v1=[R['scores'][m][k] for m in ['D0','D3']]
    for v in (v0,v1,abs(v1-v0)):fmt(51,v,3)
for k in ['U:X','U:Y']:
    for v in R['units'][k]:fmt(25,v,3)
assert len(R['calls'])==12 and sum(x[2] for x in R['calls'])==10 and sum(x[3] for x in R['calls'])==1
assert len({x[0] for x in R['calls']})==2
assert R['comparison_evidence']==0
assert R['desk']==D['desk']['sourceTag'] and R['replay']['r1_P008']['RP_Yretain']['D3']==D['split']['sourceTag']
assert R['replay']['r1_P008']['RP']['D3']==D['B8']['sourceTag']
for i in R['replay'].values():
    assert all(j['D2']==j['D3'] for j in i.values())

assert all(s['section'].startswith('補足 '+str(i)+'　') for i,s in enumerate(slides[29:],1))
assert len(tables)==46
from pypdf import PdfReader
reader=PdfReader(pdf)
assert len(reader.outline)==69
assert len(set(s['title'] for s in slides))==69
for page,entry in enumerate(reader.outline):
    assert reader.get_destination_page_number(entry)==page
    assert norm(entry.title)==norm(slides[page]['title'])
Path('発表者ノート.md').write_text('# '+slides[0]['title'].replace('\n','')+'\n\n2026年12月28日　渡邊 聡磨　研究共有・公聴会用　提案手法改訂版（09-r8）\n\n本編は1〜29頁、補足は30〜69頁。ページごとの説明と出典はPowerPointに埋め込んだ発表者ノートと同じです。\n\n'+'\n\n'.join(notes)+'\n',encoding='utf-8')
report=dict(edition='09-r8',slides=len(slides),main=29,appendix=40,chart_pages=[13,64],native_equations=eqs,example_utility_X=ux,inventory_counts=[24,19,18],bookmarks=len(reader.outline),notes=len(notes),native_table_slides=tables,plots=len(maps),unique_layouts=len(D),objects=counts,max_xml_error_px=max(err),pdf_embedded_font_subsets=len(fontinfo),pdf_pages=len(pages),text_overlap_flags=markers,package_findings=0,layout_findings=0,pptx_sha256=sha(ppt),pdf_sha256=sha(pdf),pages=per,plans=maps)
Path('checks/verification.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print(json.dumps({k:v for k,v in report.items() if k not in ['pages','plans']},ensure_ascii=False))

