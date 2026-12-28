"""pw-dev-v29: D1〜D3 の採点を、選択の本体（consensus_w29）を使わずに書き直して、保存した再生の結果と照合する。送信しない。

  /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v29_indep.py <反復 1|2> <案の番号 2|8>
入力は runs/pw-v29-20261224a/ の v2/measure（候補ごとの測定値）と v3/replay（重み・項目・選んだ案）。測定値そのものは測り直さない。
"""
import glob
import json
import lzma
import sys
from pathlib import Path

import numpy as np
r,k=int(sys.argv[1]),int(sys.argv[2]); tag=f"r{r}_P{k:03d}"
R = str(Path(__file__).resolve().parents[2] / "doc/research/spatial_consensus/step2_v2/pref_weights/v29/runs/pw-v29-20261224a") + "/"
z=np.load(R+f"v2/measure/{tag}.npz"); meta=json.load(open(R+f"v2/measure/{tag}_meta.json"))
c=json.loads(lzma.open(R+f"v2/measure/{tag}_cands.json.xz").read()); ids=c["cand_id"]
col={a:z["M"][:,j].astype(float) for j,(a,_,_) in enumerate(meta["pairs"])}
rep=json.load(open(sorted(glob.glob(R+f"v3/replay_{tag}*.json"),key=lambda x:(len(x),x))[-1]))
H={"lawn_area":729.0,"event_area":1621.75,"surf_paved":1621.75,"seats":30.0,"rest_seats":69.0,"seats_near_existing":30.0,"seats_near_planted":30.0,"seats_near_any_tree":30.0,"social_spots":3.0,"social_seats":30.0,"trees_preserved":29.0,"route_center_through":1.0,"route_center_through_paved":1.0,"stage_count":1.0,"stage_center_link":1.0,"table_count":3.0,"planted_trees":3.0}
miss=set()
def sat(i,st):
    nm=f"{i['item']}|{i['scope_key']}"; n=col[nm]; t=i["type"]; a=i.get("a"); q=i.get("q")
    h=i.get("H") or H.get(i["item"]); 
    if t in("increase","op_increase"): return np.clip(n/h,0,1)
    if t=="maintain": return np.clip(n/h,0,1) if st=="D1" else np.minimum(n/a,1)
    if t=="retain_part": return (n>1e-9)*1.0
    if t in("target",): return np.clip(n/h,0,1) if st=="D1" else np.minimum(n/q,1)
    if t=="op_target": return np.minimum(n/q,1)
    raise KeyError(t)
print(tag,len(ids)); 
for s,S in rep["systems"].items():
    for st in ("D1","D2","D3"):
        if not S["chosen"].get(st): print(s,st,"候補なし"); continue
        D=[]; skip=[]
        for p,P in S["persons"].items():
            U=0
            g={}
            for i in P["items"]:
                g.setdefault(i["parent"],[]).append(i)
            for par,L in g.items():
                w=P["w"][par] if st=="D3" else 1.0/P["K"]
                vs=[]
                for i in L:
                    try: vs.append(sat(i,st))
                    except (KeyError,TypeError) as e: skip.append((p,i["item"],i["type"],str(e)[:60]))
                if vs: U=U+w*np.mean(vs,axis=0)
            D.append(1-U)
        D=np.array(D); m=D.max(0); T=D.mean(0)+m+0.05*np.log(np.exp((D-m)/0.05).sum(0))+1e-4*z["n_edits"]
        ok=z["geom"]==0
        best=np.where(ok,T,9).min(); L=S["layouts"][st]; j=ids.index(L["cand_id"])
        print(s,st,"選択",L["cand_id"],"別計算の F+M %.6f"%T[j],"最小 %.6f"%best,"一致" if abs(T[j]-best)<1e-6 else "!!","保存した U",{p:round(v,6) for p,v in L["by_scale"][st]["U"].items()},"別計算",[round(1-x[j],6) for x in D],"未対応",skip[:3])
