"""Retain each approved source page with only internal slide number references shifted.
Use the new native artifact-tool content and order for the four revised pages.
"""
from pathlib import Path
import zipfile, re, hashlib, json
from lxml import etree as ET
original=Path('work/reference.pptx')
assert hashlib.sha256(original.read_bytes()).hexdigest()=='8065e6e5391b137e7adae22bcb4f175b4fe8483b631297695158a4b876691740'
ns='{http://schemas.openxmlformats.org/drawingml/2006/main}'
def strings(x):return [e.text or '' for e in ET.fromstring(x).iter(ns+'t')]
def shift(m):
 n=int(m[1])
 return str(n+(n>4 and m.string[m.start()-3:m.start()]!='原論文'))+'頁'
changed={4,5,22,51}
log={}
with zipfile.ZipFile(original) as old,zipfile.ZipFile('work/candidate.pptx') as full,zipfile.ZipFile('work/revised.pptx','w',compression=zipfile.ZIP_DEFLATED) as out:
 usefresh={'ppt/presentation.xml','ppt/_rels/presentation.xml.rels','[Content_Types].xml','docProps/app.xml'}
 for name in full.namelist():
  data=full.read(name)
  m=re.fullmatch(r'ppt/(slides|notesSlides)/(_rels/)?(slide|notesSlide)(\d+)\.xml(\.rels)?',name)
  if m and (n:=int(m[4])) not in changed:
   prev=n-int(n>4)
   prevname=name[:m.start(4)]+str(prev)+name[m.end(4):]
   before=old.read(prevname)
   if m[5]:
    data=before.replace(f'/slides/slide{prev}.xml'.encode(),f'/slides/slide{n}.xml'.encode()).replace(f'/notesSlides/notesSlide{prev}.xml'.encode(),f'/notesSlides/notesSlide{n}.xml'.encode())
   else:
    oldtext=strings(before)
    patched=re.sub(r'(\d+)頁',shift,before.decode('utf-8')).encode('utf-8')
    vals=strings(patched)
    assert vals==strings(data), (name,[(a[:60],b[:60]) for a,b in zip(vals,strings(data)) if a!=b][:3])
    if vals!=oldtext:log.setdefault(m[1],[]).append(n)
    data=patched
  elif not m and name not in usefresh and name in old.namelist():data=old.read(name)
  if name=='[Content_Types].xml':
   ct=ET.fromstring(data)
   for child in ET.fromstring(old.read(name)):
    if child.get('Extension') and child.get('Extension') not in {e.get('Extension') for e in ct}:ct.append(child)
   data=ET.tostring(ct,xml_declaration=True,encoding='utf-8')
  out.writestr(name,data)
 for name in set(old.namelist())-set(full.namelist()):
  assert 'embeddings/' in name or 'charts/' in name, name
  out.writestr(name,old.read(name))
Path('work/page-changes.json').write_text(json.dumps(log,indent=2)+'\n')
print('Page references',log)
