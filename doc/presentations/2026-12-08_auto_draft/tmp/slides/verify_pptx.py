from pathlib import Path
from zipfile import ZipFile
import json
import re
import hashlib
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]
ROOT = OUT.parents[2]
PPTX = OUT / 'output.pptx'
NS = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main', 'p': 'http://schemas.openxmlformats.org/presentationml/2006/main'}

with ZipFile(PPTX) as z:
    assert z.testzip() is None
    slides = sorted((n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)), key=lambda n: int(re.search(r'(\d+)\.xml', n)[1]))
    notes = sorted((n for n in z.namelist() if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml', n)), key=lambda n: int(re.search(r'(\d+)\.xml', n)[1]))
    assert len(slides) == len(notes) == 12
    sx = [ET.fromstring(z.read(n)) for n in slides]
    nx = [ET.fromstring(z.read(n)) for n in notes]
    txt = [''.join(s.itertext()) for s in sx]
    visible = ['\n'.join(t.text or '' for t in s.findall('.//a:t', NS)) for s in sx]
    notes_text = ['\n'.join(t.text or '' for t in s.findall('.//a:t', NS)) for s in nx]
    size = ET.fromstring(z.read('ppt/presentation.xml')).find('p:sldSz', NS)
    assert int(size.attrib['cx']) * 9 == int(size.attrib['cy']) * 16
    assert all('正確な出典' in n for n in notes_text)
    assert '選択用メモリ欄に入れない' in visible[4]
    assert '現在要求と直近履歴は、別入力として残る。' in visible[4]
    assert '状態形成にも選択にも入力しない' in visible[4]
    assert '30%以上の入力削減と、CによるRの適合回復は、同じ時点では観測されなかった' in visible[8].replace('\n', '')
    assert '90%割引' in notes_text[9]
    assert '旧F/R' in visible[5]
    assert '50/78' in visible[10] and '45/78' in visible[10]
    assert all(len(s.findall('.//a:tbl', NS)) > 0 for s in [sx[2], sx[4], sx[5]])
    assert len(sx[3].findall('.//p:sp', NS)) >= 20
    assert all(len(s.findall('.//p:pic', NS)) == 1 for s in sx[6:10])
    report = {
        'pptx': str(PPTX), 'slide_count': len(slides), 'notes_count': len(notes),
        'aspect_ratio': '16:9', 'editable_text_runs_by_slide': [len(s.findall('.//a:t', NS)) for s in sx],
        'editable_table_rows_by_slide': [len(s.findall('.//a:tbl', NS)) for s in sx],
        'provided_data_images': ['M07:fig03', 'M08:fig04', 'M09:fig05', 'M10:fig06'],
        'figure05_title_corrected': True, 'input_boundary_verified': True,
        'native_powerpoint_app_display': 'not checked',
    }
    (HERE / 'verification' / 'extracted_text.json').write_text(json.dumps({'slides': visible, 'notes': notes_text}, ensure_ascii=False, indent=2))

hashes = json.loads((HERE / 'verification' / 'source_hashes.json').read_text())
for rel, expected in hashes.items():
    assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected, rel
report['source_files_unchanged_since_build'] = True
records = [json.loads(n) for n in (HERE / 'inspect.ndjson').read_text().splitlines()]
outside = [r for r in records if r.get('bbox') and (r['bbox'][0] < 0 or r['bbox'][1] < 0 or r['bbox'][0]+r['bbox'][2] > 1280.5 or r['bbox'][1]+r['bbox'][3] > 720.5)]
assert not outside, outside
report['authored_objects_within_slide'] = True
(HERE / 'verification' / 'final_checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps(report, ensure_ascii=False, indent=2))
