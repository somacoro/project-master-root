"""Check the bibliography against the actual thesis PDF and confirm the edit boundary."""
import hashlib, json, re, subprocess, unicodedata, zipfile
from pathlib import Path
from lxml import etree
base=Path(__file__).resolve().parents[1]
original=base.with_name('seminar_2026-12-28_09-r8-reorganized-fix1')
thesis=base.parents[1]/'doc/thesis_submission/releases/thesis-20261225-reading09-r8.pdf'
def readpdf(path):
    return subprocess.check_output(['pdftotext','-layout',str(path),'-']).decode()
def norm(s):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
source=readpdf(thesis).split('\f参考文献\n')[-1]
source=re.sub(r'\n\s*54\n\f','\n',source)
source=re.sub(r'(?<=[A-Za-z])-\n\s*(?=[a-z])','',source)
out=readpdf(base/'work/checked.pdf').split('\f')
old=readpdf(next(original.glob('広*.pdf'))).split('\f')
assert len(old)==len(out)==51
first={1:2,15:4,23:4,27:4,16:10,17:13}
changed=sorted(set(first.values()))
assert [i+1 for i,(a,b) in enumerate(zip(old,out)) if norm(a)!=norm(b)]==changed
ref={}
with zipfile.ZipFile(base/'work/checked.pptx') as z,zipfile.ZipFile(base/'work/reference.pptx') as a:
    assert set(z.namelist())==set(a.namelist())
    assert {k for k in z.namelist() if z.read(k)!=a.read(k)}=={f'ppt/slides/slide{i}.xml' for i in changed}
    for n,i in first.items():
        e=f'[{n}] '+source.split(f'[{n}] ')[1].split(f'[{n+1}] ')[0].strip()
        assert next(k+1 for k,p in enumerate(out) if f'[{n}]' in norm(p))==i
        assert norm(e) in norm(out[i-1]),(n,e)
        assert sum(norm(e) in norm(page) for page in out)==1
        root=etree.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
        box=next(s for s in root.findall('.//{*}sp') if s.find('.//{*}cNvPr').get('name')=='Source')
        assert norm(e) in norm(''.join(v.text or '' for v in box.iter('{*}t')))
        assert 546<=int(box.find('.//{*}xfrm/{*}off').get('y'))/9525<=670
        ref[n]={'first_slide':i,'work':re.sub(r'\s+',' ',e) if n>1 else norm(e)}
assert (base/'発表者ノート.md').read_bytes()==(original/'発表者ノート.md').read_bytes()
data=dict(thesis=thesis.name,thesis_sha256=sha(thesis),references=ref,changed_slides=changed,changed_notes=[],source_presentation_sha256=sha(base/'work/reference.pptx'))
(base/'checks/references.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
print('Checked all six first citations in the PPTX and PDF. Only the four intended slide parts changed.')

