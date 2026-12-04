"""Read saved results only; no imports of experimental modules and no API calls."""
from pathlib import Path
import json, hashlib

ROOT=Path('/Users/coro/project-master-root')
OUT=ROOT/'doc/presentations/2026-12-08_consultation_review/evidence'
D=ROOT/'doc/research/distance_v1'

def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def lines(path): return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]

hash_checks=[]
for manifest, folder in [('frozen_hashes_math.json','v13-distance-v1-2026-11-28'),('frozen_hashes_math_v11.json','v14-dist-v1.1-2026-12-01')]:
    f=read(D/manifest)
    for rel in ['plaza_backend/distance_pref.py','plaza_backend/session.py','analysis/dist_sim.py','analysis/dist_report.py']:
        p=ROOT/'archive'/folder/'python-backend'/rel
        hash_checks.append({'freeze_id':f['freeze_id'],'source':str(p.relative_to(ROOT)),'match':sha(p)==f['files'][rel],'sha256':sha(p)})
f=read(D/'freeze_dist_persona_2026-12-03.json')
for rel in ['plaza_backend/distance_pref.py','plaza_backend/selectors.py','plaza_backend/planner.py','plaza_backend/session.py']:
    p=ROOT/'archive/v14-dist-v1.1-2026-12-01/python-backend'/rel
    hash_checks.append({'freeze_id':f['freeze_id'],'source':str(p.relative_to(ROOT)),'match':sha(p)==f['files']['python-backend/'+rel],'sha256':sha(p)})
for rel in ['plaza_backend/session.py','plaza_backend/distance_pref.py']:
    p=ROOT/'python-backend'/rel
    hash_checks.append({'freeze_id':f['freeze_id'],'source':str(p.relative_to(ROOT)),'match':sha(p)==f['files']['python-backend/'+rel],'sha256':sha(p),'note':'Working-tree file accepted only because its SHA-256 exactly matches the experimental freeze.'})

math=[]
for run in ['sim-unseen-1','sim-indep505-v11']:
    r=read(D/run/'report/report.json')
    math.append({'run':run,'sequences':r['sequences'],'hypotheses':r['hypotheses'],'judgement_prereg':r['judgement_prereg'],'failures':r['failures']})

fn=D/'dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json'
state=read(fn)['preference_state']
config=read(fn.parent/'config_snapshot.json')
events=lines(fn.parent/'events.jsonl')
proposals=[{'line':i+1,'event':e} for i,e in enumerate(events) if e.get('event_type') in ('proposal_created','candidate_selected')]
event_types=sorted(set(e['event_type'] for e in events))
selected=[]
def find_audit(obj, loc):
    if isinstance(obj,dict):
        if 'distance_S' in obj and isinstance(obj['distance_S'],dict) and 'candidate_id' in obj['distance_S']:
            selected.append({'location':loc,'distance_S':obj['distance_S'],'distance_audit':obj.get('_distance')})
        for k,v in obj.items(): find_audit(v,loc+'.'+k)
    elif isinstance(obj,list):
        for i,v in enumerate(obj): find_audit(v,f'{loc}[{i}]')
for i,e in enumerate(events): find_audit(e,f'events.jsonl:{i+1}')

v14=read(D/'dist-C2-t0/report_v3_combined/report.json')
out={'hash_checks':hash_checks,'math_results':math,'v14_report':v14,'actual_record':{
    'path':str(fn.relative_to(ROOT)),'state_key':'preference_state.distance','settings':state['distance']['settings'],
    'evidence':state['distance']['evidence'],'questions':state['distance']['questions'],
    'source_dialogue':state['dialogue'],'event_types':event_types,'selector_audits':selected,
    'config':config}}
history_counts={'dialogue_history':[],'new_dialogue':[]}
for run in ['dist-C2-t0','dist-C3-t1']:
    for row in lines(D/run/'record/api_calls.jsonl'):
        for m in row.get('transport',{}).get('request',{}).get('messages',[]):
            if m.get('role')!='user': continue
            try: user=json.loads(m.get('content',''))
            except (ValueError,TypeError): continue
            if not isinstance(user,dict): continue
            for k in history_counts:
                if isinstance(user.get(k),list): history_counts[k].append(len(user[k]))
out['history_lengths_saved_inputs']={k:{'n':len(v),'min':min(v),'max':max(v)} for k,v in history_counts.items() if v}
(OUT/'distance_facts.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
(OUT/'distance_full_saved_state.json').write_text(json.dumps(state['distance'],ensure_ascii=False,indent=2))
call0=lines(D/'dist-C2-t0/record/api_calls.jsonl')[0]
print('CALL0_KEYS',list(call0))
print('CALL0_NESTED_KEYS',{k:list(v) for k,v in call0.items() if isinstance(v,dict)})
print('HISTORY_LENGTHS',out['history_lengths_saved_inputs'])
