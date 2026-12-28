"""Group the native, real-coordinate shapes of each plan in PowerPoint."""
import re, zipfile, json
from lxml import etree as ET
p='{http://schemas.openxmlformats.org/presentationml/2006/main}'
a='{http://schemas.openxmlformats.org/drawingml/2006/main}'
labels={'L0':'基準','L9':'移動と追加','L12':'増設','C0':'基準','CA':'木を2本追加','CB':'芝生と木','CR':'屋根とベンチ','S2':'反復1の第2案','S3':'反復1の第3案','R2':'提示した第2案','R5':'提示した第5案','R6':'提示した第6案','R5alt':'未提示の移動案','R2alt':'3編集','R2plus':'置き場を拡張'}
maps=json.load(open('work/groups.json'))
count=0
with zipfile.ZipFile('work/raw.pptx') as z,zipfile.ZipFile('work/candidate.pptx','w',compression=zipfile.ZIP_DEFLATED) as out:
 for file in z.namelist():
  b=z.read(file)
  if file in ('docProps/core.xml','docProps/app.xml'):
   xml=ET.fromstring(b)
   talk=json.load(open('work/talk.json'))
   props=dict(title=talk[0]['title'].replace('\n',''),creator='渡邊 聡磨',lastModifiedBy='渡邊 聡磨',
              Slides=str(len(talk)),Notes=str(len(talk)),PresentationFormat='Widescreen')
   for item in xml:
    local=ET.QName(item).localname
    if local in props:item.text=props[local]
   b=ET.tostring(xml,encoding='UTF-8',xml_declaration=True)
  match=re.fullmatch(r'ppt/slides/slide(\d+)\.xml',file)
  if match:
   root=ET.fromstring(b)
   tree=root.find('.//'+p+'spTree')
   for m in [v for v in maps if v['id']==int(match[1])]:
    children=[o for o in tree.findall(p+'sp') if o.find(p+'nvSpPr/'+p+'cNvPr').get('name','').startswith(m['prefix'])]
    start=tree.index(children[0])
    assert all(tree.index(o)==start+i for i,o in enumerate(children))
    rect=[]
    for o in children:
     xf=o.find(p+'spPr/'+a+'xfrm')
     x,y=[int(xf.find(a+'off').get(t)) for t in ('x','y')]
     w,h=[int(xf.find(a+'ext').get(t)) for t in ('cx','cy')]
     rect.append((x,y,x+w,y+h))
    x,y,x2,y2=[f(t) for t,f in zip(zip(*rect),[min,min,max,max])]
    g=ET.Element(p+'grpSp',nsmap={'a':a[1:-1]})
    nv=ET.SubElement(g,p+'nvGrpSpPr')
    ET.SubElement(nv,p+'cNvPr',id=str(9100+count),name='平面図　'+labels[m['prefix'].split('_')[1]])
    ET.SubElement(nv,p+'cNvGrpSpPr');ET.SubElement(nv,p+'nvPr')
    xf=ET.SubElement(ET.SubElement(g,p+'grpSpPr'),a+'xfrm')
    for key1,key2 in [('off','ext'),('chOff','chExt')]:
     ET.SubElement(xf,a+key1,x=str(x),y=str(y))
     ET.SubElement(xf,a+key2,cx=str(x2-x),cy=str(y2-y))
    for child in children:g.append(child)
    tree.insert(start,g)
    count+=1
   if tree.find(p+'grpSp') is not None:b=ET.tostring(root,encoding='UTF-8',xml_declaration=True,standalone=True)
  out.writestr(file,b)
assert count==len(maps)
print('Plan groups',count)
