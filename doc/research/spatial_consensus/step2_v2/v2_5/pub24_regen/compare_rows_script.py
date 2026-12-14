import json, sys, os, hashlib
from pathlib import Path
old=Path(sys.argv[1]); new=Path(sys.argv[2])
IGN={"saved_at","at","elapsed_sec","source_sha256","assumptions","stage_a_cost_basis"}
def strip(o):
    if isinstance(o,dict): return {k:strip(v) for k,v in o.items() if k not in IGN}
    if isinstance(o,list): return [strip(x) for x in o]
    return o
def walkdiff(a,b,path=""):
    out=[]
    if type(a)!=type(b): return [path or "/"]
    if isinstance(a,dict):
        for k in sorted(set(a)|set(b)):
            if k not in a or k not in b: out.append(f"{path}/{k}"); continue
            out+=walkdiff(a[k],b[k],f"{path}/{k}")
    elif isinstance(a,list):
        if len(a)!=len(b): return [path+f"[len {len(a)}!={len(b)}]"]
        for i,(x,y) in enumerate(zip(a,b)): out+=walkdiff(x,y,f"{path}[{i}]")
    elif a!=b: out.append(path)
    return out
rows=[]
for f in sorted(new.rglob("*")):
    if f.is_dir() or f.name in ("stdout_all.txt","time_all.txt","compare_with_v2_4.json"): continue
    rel=f.relative_to(new); o=old/rel
    r={"file":str(rel),"exists_in_v2_4":o.exists()}
    if o.exists():
        r["byte_identical"]=hashlib.sha256(o.read_bytes()).hexdigest()==hashlib.sha256(f.read_bytes()).hexdigest()
        if f.suffix==".json":
            d=walkdiff(strip(json.loads(o.read_text())),strip(json.loads(f.read_text())))
            r["diff_paths_excluding_time_and_source_hash"]=d[:20]; r["n_diff"]=len(d)
        elif f.suffix==".jsonl":
            r["n_diff"]=0 if r["byte_identical"] else -1
        else:
            r["n_diff"]=0 if r["byte_identical"] else -1
    rows.append(r)
print(json.dumps(rows,ensure_ascii=False,indent=1))
