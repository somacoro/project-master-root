from pathlib import Path
import json,re
HERE=Path(__file__).resolve().parent
OUT=HERE.parents[1]
ROOT=OUT.parents[2]
slides=json.loads((OUT/'slide_data.json').read_text())
missing=[]
for d in slides:
    for s in sum([x.split('、') for x in d.get('sources',[])],[]):
        m=re.match(r'((?:doc/|archive/|python-backend/|evidence/)[^:\s（]+)',s)
        if not m: continue
        rel=m[1]
        if any(c in rel for c in '{}*'): continue
        p=(OUT if rel.startswith('evidence/') else ROOT)/rel
        if not p.exists(): missing.append({'id':d['id'],'page':d['page'],'source':s,'path':str(p)})
print(json.dumps(missing,ensure_ascii=False,indent=2))
(HERE/'verification'/'source_path_check.json').write_text(json.dumps(missing,ensure_ascii=False,indent=2))
