"""Check exported coordinates and image identities against the local evidence snapshots."""
import json,hashlib,zipfile
from pathlib import Path
from lxml import etree as ET
ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
d=json.loads(Path('assets/layouts.json').read_text())
groups=json.loads(Path('work/groups.json').read_text())
def rect(obj):
 xf=obj.find('p:spPr/a:xfrm',ns)
 return [int(xf.find('a:off',ns).get(k)) for k in ('x','y')]+[int(xf.find('a:ext',ns).get(k)) for k in ('cx','cy')]
count=0
with zipfile.ZipFile('work/checked.pptx') as doc:
 hashes={hashlib.sha256(doc.read(i)).hexdigest() for i in doc.namelist() if i.startswith('ppt/media/')}
 assert hashes=={hashlib.sha256(f.read_bytes()).hexdigest() for f in Path('assets').glob('*.png') if f.stem not in ('r2-p2','r2-p3')}
 scales={}
 for m in groups:
  slide=m['id']
  root=ET.fromstring(doc.read('ppt/slides/slide%d.xml'%slide))
  key=m['prefix'].split('_')[1]
  data=d[key]
  scenes=root.xpath('//p:grpSp[p:sp/p:nvSpPr/p:cNvPr[starts-with(@name, $prefix)]]',prefix=m['prefix'],namespaces=ns)
  assert len(scenes)==1
  objs=[(o.find('p:nvSpPr/p:cNvPr',ns).get('name').split('_')[-1],rect(o)) for o in scenes[0].findall('p:sp',ns)]
  l,t,w,h=objs[0][1]
  sx=w/max(a[0] for a in data['boundary']);sy=h/max(a[1] for a in data['boundary'])
  assert abs(sx-sy)<0.1 and abs(scales.setdefault(slide,sx)-sx)<0.1
  for k,names in [('trees',('既存樹木',)),('addedTrees',('新植',)),('benches',('ベンチ','追加ベンチ','移動先'))]:
   # The dotted outline for the old position is separate from the added or moved object.
   parts=[rect for tag,rect in objs if tag in names]
   assert len(parts)==len(data[k]),(key,k,len(parts),len(data[k]))
   for (x,y,a,b),v in zip(parts,data[k]):
    assert abs(x+a/2-(l+v[0]*sx))<4 and abs(y+b/2-(t+h-v[1]*sy))<4,(key,k,v)
    count+=1
  for k,tag in [('lawn','芝生'),('roof','屋根')]:
   if not data[k]:continue
   x,y,a,b=next(r for n,r in objs if n==tag)
   assert max(abs(q-v) for q,v in zip([(x-l)/sx,(t+h-y-b)/sy,(x+a-l)/sx,(t+h-y)/sy],data[k]))<0.0001
print('Coordinate checks passed for %d tree and bench symbols on %d plans. Media hashes match.'%(count,len(groups)))
