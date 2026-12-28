"""Keep all unedited package parts in the approved master, including chart and worksheet."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as et
import hashlib
a=Path('work/reference.pptx')
assert hashlib.sha256(a.read_bytes()).hexdigest()=='4671a13f13402c396a9931f07597d239bea3df5199daadfb8f5d79a7c737c3c1'
d='{http://schemas.openxmlformats.org/drawingml/2006/main}'
p='{http://schemas.openxmlformats.org/presentationml/2006/main}'
changed=[7,16,18,20]
with ZipFile(a) as orig, ZipFile('work/candidate.pptx') as rev, ZipFile('work/revised.pptx','w') as result:
    revised={}
    for i in changed:
        k=f'ppt/slides/slide{i}.xml'
        base=et.fromstring(orig.read(k))
        new=et.fromstring(rev.read(k))
        o=base.find(p+'cSld/'+p+'spTree')
        n=new.find(p+'cSld/'+p+'spTree')
        assert len(n)==len(o)+(i==16)
        def paragraph(el): return ''.join(t.text or '' for t in el.iter(d+'t'))
        def ident(el): return el.find('.//'+p+'cNvPr')
        edits=0
        for idx,item in enumerate(n):
            if idx==len(o):
                assert i==16 and paragraph(item).startswith('右図で追加した2台')
                ident(item).set('id','149')
                o.append(item)
                continue
            old=o[idx]
            assert item.tag==old.tag
            if old.tag!=p+'sp': continue
            assert ident(old).get('name')==ident(item).get('name')
            if ident(old).get('name')=='Title': assert paragraph(old)==paragraph(item)
            if paragraph(old)!=paragraph(item) or (i==16 and idx>=len(o)-3) or (i==7 and (paragraph(old).startswith('s は各希望') or paragraph(old).startswith('0.5 ×'))):
                for part in ('spPr','txBody'):
                    old.replace(old.find(p+part),item.find(p+part))
                edits+=1
        allids=[e.get('id') for e in o.iter(p+'cNvPr')]
        assert len(allids)==len(set(allids)),(i,allids)
        print(f'Slide {i}, changed text boxes {edits+int(i==16)}')
        revised[k]=et.tostring(base,encoding='utf-8',xml_declaration=True,standalone=True)
        k=f'ppt/notesSlides/notesSlide{i}.xml'
        revised[k]=rev.read(k)
    for item in orig.infolist():
        result.writestr(item,revised[item.filename] if item.filename in revised else orig.read(item))
