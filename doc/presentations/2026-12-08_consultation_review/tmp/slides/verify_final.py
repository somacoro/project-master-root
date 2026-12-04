from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import xml.etree.ElementTree as ET
import json,hashlib,re

HERE=Path(__file__).resolve().parent
OUT=HERE.parents[1]
ROOT=OUT.parents[2]
NS={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
data=json.loads((OUT/'slide_data.json').read_text())
with ZipFile(OUT/'output.pptx') as z:
    assert z.testzip() is None
    for n in z.namelist():
        if n.endswith('.xml'): ET.fromstring(z.read(n))
    paths=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)],key=lambda x:int(re.search(r'(\d+)\.xml',x)[1]))
    notes=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml',n)],key=lambda x:int(re.search(r'(\d+)\.xml',x)[1]))
    assert len(paths)==len(notes)==len(data)==116
    sx=[ET.fromstring(z.read(n)) for n in paths]
    nx=[ET.fromstring(z.read(n)) for n in notes]
    st=['\n'.join(t.text or '' for t in s.findall('.//a:t',NS)) for s in sx]
    nt=['\n'.join(t.text or '' for t in n.findall('.//a:t',NS)) for n in nx]
    assert all('【出典】' in n for n in nt)
    fonts=Counter(t.attrib.get('typeface') for s in sx for t in s.findall('.//a:latin',NS))
    print('Fonts',dict(fonts))
    assert fonts.get('Hiragino Sans W3',0)>0
    sz=ET.fromstring(z.read('ppt/presentation.xml')).find('p:sldSz',NS)
    assert int(sz.attrib['cx'])*9==int(sz.attrib['cy'])*16
    combined='\n'.join(st)
    for text in ['0.00161603','preference_state','task_weights','L_range','U_range','preferences','evaluation_constraints','restrictions','uncertain','50/78','45/78','29.0%','27.9%']:
        assert text in combined,text
    byid={d['id']:st[i] for i,d in enumerate(data)}
    assert '単純加算' in byid['O05']
    assert '最終−0.3' in byid['O05'].replace('\n','')
    assert '状態形成' in '\n'.join(st)
    assert '11.6486' in combined and '12.1486' in combined
    assert 'candidate_id' in combined
    assert not any(s.findall('.//p:pic',NS) for s in sx)
    report={
      'slides':len(paths),'notes':len(notes),'main':sum(not d['section'].startswith('付録') for d in data),
      'appendix':sum(d['section'].startswith('付録') for d in data),'aspect':'16:9',
      'font':'Hiragino Sans W3','all_slide_xml_parses':True,
      'editable_text_runs':sum(len(s.findall('.//a:t',NS)) for s in sx),
      'editable_table_objects':sum(len(s.findall('.//a:tbl',NS)) for s in sx),
      'editable_shape_objects':sum(len(s.findall('.//p:sp',NS)) for s in sx),
      'raster_slide_images':0,'native_powerpoint_app':'not checked',
    }
    (HERE/'verification'/'extracted_final_text.json').write_text(json.dumps({'slides':st,'notes':nt},ensure_ascii=False,indent=2))

research=Counter(d['research'] for d in data if d.get('research'))
assert len(research)==10 and all(1<=v<=2 for v in research.values()),research
experiments=set(e for d in data for e in d.get('experiments',[]))
assert experiments=={f'E{i:02}' for i in range(1,29)}
assert json.loads((HERE/'verification'/'layout_precheck.json').read_text())==[]
assert json.loads((HERE/'verification'/'source_path_check.json').read_text())==[]
protected=json.loads((HERE/'verification'/'protected_hashes.json').read_text())
for rel,expected in protected.items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==expected,rel
report.update({'research_papers':dict(research),'all_28_experiments_indexed':True,'protected_originals_unchanged':True,'source_path_check':True,'layout_precheck':True})
(HERE/'verification'/'final_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2))
