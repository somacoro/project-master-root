"""Keep the approved pages and their notes. Add the mathematical content before the final checks."""
from pathlib import Path
import re,zipfile,json,copy,hashlib
from lxml import etree as ET
from chart import native_chart
w=Path('work');src=w/'reference.pptx'
assert hashlib.sha256(src.read_bytes()).hexdigest()=='679594ec3203263ed79804575734d86c63058b0e999a06ffde2f582c5f3e376e'
s=json.loads((w/'talk.json').read_text())
F=json.loads((w/'formula/list.json').read_text())
ns={'mc':'http://schemas.openxmlformats.org/markup-compatibility/2006','m':'http://schemas.openxmlformats.org/officeDocument/2006/math','a14':'http://schemas.microsoft.com/office/drawing/2010/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships','asvg':'http://schemas.microsoft.com/office/drawing/2016/SVG/main'}
def q(prefix,key):return '{'+ns[prefix]+'}'+key
P=lambda k:q('p',k)
A=lambda k:q('a',k)
def xml(tree):return ET.tostring(tree,xml_declaration=True,encoding='utf-8')
def strings(x):return [e.text or '' for e in ET.fromstring(x).iter(A('t'))]
def step(m):
 n=int(m[1])
 return str(n if n<10 or m.string[m.start()-3:m.start()]=='原論文' else 13 if n==10 else 15 if n==11 else n+8)+'頁'
def eqplace(b,items):
 tree=ET.fromstring(b)
 for item in items:
  key=item['key'];d=F[key];relbase='rIdEq'+key
  sp=next(v for v in tree.findall('.//'+P('sp')) if v.find('.//'+P('cNvPr')).get('name')=='Equation '+key)
  gid=sp.find('.//'+P('cNvPr')).get('id')
  size=str(round(item['pt']*100))
  alt=ET.Element(q('mc','AlternateContent'),nsmap=ns)
  choice=ET.SubElement(alt,q('mc','Choice'),Requires='a14')
  native=copy.deepcopy(sp)
  native.find('.//'+P('cNvPr')).set('name','数式　'+key)
  al='l' if item['align']=='left' else 'ctr'
  jc='left' if al=='l' else 'center'
  raw=d['xml'].replace('@SIZE@',size)
  xmlns=' '.join('xmlns:'+k+'="'+v+'"' for k,v in ns.items())
  node=ET.fromstring(f'''<p:txBody {xmlns}><a:bodyPr lIns="0" rIns="0" tIns="0" bIns="0" anchor="ctr" wrap="none"><a:noAutofit/></a:bodyPr>
   <a:lstStyle/><a:p><a:pPr algn="{al}"><a:defRPr sz="{size}"/></a:pPr>
   <a14:m><m:oMathPara><m:oMathParaPr><m:jc m:val="{jc}"/></m:oMathParaPr>
   <m:oMath>{raw}</m:oMath></m:oMathPara></a14:m><a:endParaRPr sz="{size}"/></a:p></p:txBody>''')
  if native.find(P('txBody')) is None:native.append(node)
  else:native.replace(native.find(P('txBody')),node)
  choice.append(native)
  x,y,cx,cy=[round(item[k]*9525) for k in ['fx','fy','nw','nh']]
  fallback=ET.SubElement(alt,q('mc','Fallback'))
  fallback.append(ET.fromstring(f'''<p:pic {xmlns}><p:nvPicPr><p:cNvPr id="{gid}" name="数式プレビュー　{key}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>
  <p:blipFill><a:blip r:embed="{relbase}png"><a:extLst><a:ext uri="{{96DAC541-7B7A-43D3-8B79-37D633B846F1}}"><asvg:svgBlip r:embed="{relbase}svg"/></a:ext></a:extLst></a:blip><a:stretch><a:fillRect/></a:stretch></p:blipFill>
  <p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></p:spPr></p:pic>'''))
  sp.getparent().replace(sp,alt)
 return xml(tree)
def mathrels(b,items):
 r=ET.fromstring(b)
 for item in items:
  k=item['key']
  for ext in ('png','svg'):
   ET.SubElement(r,r[0].tag,Id='rIdEq'+k+ext,Target='../media/formula-'+k+'.'+ext,Type=ns['r']+'/image')
 return xml(r)
changed={*range(8,21),*range(31,36),54,55}
log={'content':sorted(changed),'slides':[],'notesSlides':[]}
chart='ppt/slides/charts/chart1.xml';book='ppt/embeddings/chart-data-snapshot-001.xlsx'
with zipfile.ZipFile(src) as old,zipfile.ZipFile(w/'candidate.pptx') as full,zipfile.ZipFile(w/'revised.pptx','w',compression=zipfile.ZIP_DEFLATED) as out:
 ch,wb=native_chart(full.read(chart),old.read(book))
 usefresh={'ppt/presentation.xml','ppt/_rels/presentation.xml.rels','[Content_Types].xml','docProps/app.xml',chart}
 for name in full.namelist():
  data=full.read(name)
  m=re.fullmatch(r'ppt/(slides|notesSlides)/(_rels/)?(slide|notesSlide)(\d+)\.xml(\.rels)?',name)
  if m and (n:=int(m[4])) not in changed:
   prev=n-8*int(n>=21)
   prevname=name[:m.start(4)]+str(prev)+name[m.end(4):]
   before=old.read(prevname)
   if m[5]:
    data=before.replace(f'/slides/slide{prev}.xml'.encode(),f'/slides/slide{n}.xml'.encode()).replace(f'/notesSlides/notesSlide{prev}.xml'.encode(),f'/notesSlides/notesSlide{n}.xml'.encode())
   else:
    data2=re.sub(r'(\d+)頁',step,before.decode('utf-8')).encode('utf-8')
    assert strings(data2)==strings(data), (name,[(a[:57],b[:57]) for a,b in zip(strings(data2),strings(data)) if a!=b][:4])
    if data2!=before:log[m[1]].append(n)
    data=data2
  elif m and m[1]=='slides' and (items:=s[int(m[4])-1].get('math')):data=(mathrels if m[5] else eqplace)(data,items)
  elif not m and name not in usefresh and name in old.namelist():data=old.read(name)
  if name==chart:data=ch
  if name=='[Content_Types].xml':
   ct=ET.fromstring(data);ctns=ct.tag.split('}')[0]+'}'
   for child in ET.fromstring(old.read(name)):
    if child.get('Extension') and child.get('Extension') not in {e.get('Extension') for e in ct}:ct.insert(0,child)
   for suffix,cttype in [('svg','image/svg+xml'),('png','image/png')]:
    if suffix not in {e.get('Extension') for e in ct}:ct.insert(0,ET.Element(ctns+'Default',Extension=suffix,ContentType=cttype))
   data=xml(ct)
  out.writestr(name,data)
 for name in sorted(set(old.namelist())-set(full.namelist())):
  assert 'embeddings/' in name or 'charts/' in name,name
  out.writestr(name,wb if name==book else old.read(name))
 for k in sorted({i['key'] for sl in s for i in sl.get('math',[])}):
  for ext in ('png','svg'):out.write(w/'formula'/(k+'.'+ext),'ppt/media/formula-'+k+'.'+ext)
Path('work/page-changes.json').write_text(json.dumps(log,indent=2)+'\n')
print('Changed pages',log)
