"""Apply the four slide-local footer edits to the approved deck. Keep notes and all other package parts."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as et
import json,hashlib
original=Path('work/reference.pptx')
assert hashlib.sha256(original.read_bytes()).hexdigest()=='163696cd267f6eeb76a1361a80dea23280763849e00f48268a63b126f356ce89'
d='{http://schemas.openxmlformats.org/drawingml/2006/main}'
p='{http://schemas.openxmlformats.org/presentationml/2006/main}'
bib=json.loads(Path('assets/first-citations.json').read_text())
def name(o):return o.find('.//'+p+'cNvPr').get('name')
def plain(o):return ''.join(x.text or '' for x in o.iter(d+'t'))
with ZipFile(original) as orig,ZipFile('work/candidate.pptx') as authored, ZipFile('work/revised.pptx','w') as result:
    revised={}
    for no in (2,4,10,13):
        key=f'ppt/slides/slide{no}.xml'
        base=et.fromstring(orig.read(key))
        new=et.fromstring(authored.read(key))
        o=base.find(p+'cSld/'+p+'spTree')
        n=new.find(p+'cSld/'+p+'spTree')
        assert len(n)==len(o)
        counter=0
        for b,item in zip(o[2:],n[2:]):
            assert b.tag==item.tag and name(b)==name(item)
            if name(b)=='Source':
                assert plain(item)==''.join(bib[str(no)]['lines'])
                for part in ('spPr','txBody'):
                    b.replace(b.find(p+part),item.find(p+part))
                counter+=1
                continue
            assert plain(item)==plain(b),(no,plain(b)[:36])
            if no==4 and b.tag==p+'graphicFrame':
                b.replace(b.find(p+'xfrm'),item.find(p+'xfrm'))
                for oldrow,newrow in zip(b.iter(d+'tr'),item.iter(d+'tr')):
                    oldrow.set('h',newrow.get('h'))
                counter+=1
            if (no==4 and name(b)=='結論') or (no==13 and plain(b).startswith(('6発話でPA','2発話でPB','標準の集約条件では順位'))):
                s=b.find(p+'spPr')
                s.replace(s.find(d+'xfrm'),item.find(p+'spPr/'+d+'xfrm'))
                counter+=1
        assert counter=={2:1,4:3,10:1,13:4}[no],(no,counter)
        revised[key]=et.tostring(base,encoding='utf-8',xml_declaration=True,standalone=True)
    for e in orig.infolist():
        result.writestr(e,revised[e.filename] if e.filename in revised else orig.read(e))
print('Edited slides',list(revised))
