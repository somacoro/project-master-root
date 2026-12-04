from pathlib import Path
import json, hashlib, csv

ROOT=Path('/Users/coro/project-master-root')
OUT=ROOT/'doc/presentations/2026-12-08_consultation_review/evidence'
NV=ROOT/'doc/research/nextver_v15'
core=['plaza_backend/nextver/stated.py','plaza_backend/nextver/session.py','plaza_backend/nextver/selector.py','plaza_backend/nextver/presentation.py','plaza_backend/nextver/compress.py','plaza_backend/nextver/compress_v2.py','plaza_backend/nextver/gate_v2.py','plaza_backend/nextver/lang.py','plaza_backend/nextver/interpreter.py','plaza_backend/session.py','plaza_backend/distance_pref.py']
checks={}
for rel in ['freeze_prelim_v1.json','freeze_dev_diag_v1.json','compress_v1/freeze_compress_pre_v1.json','compress_long_v1/freeze_long_design_v1.json']:
 fz=json.loads((NV/rel).read_text()); rows={}
 for f in core:
  if f in fz.get('files',{}):
   cur=hashlib.sha256((ROOT/'python-backend'/f).read_bytes()).hexdigest()
   rows[f]={'matches':cur==fz['files'][f],'frozen_sha256':fz['files'][f],'current_sha256':cur}
 checks[rel]={'freeze_id':fz.get('freeze_id'), 'files':rows}
(OUT/'state_freeze_hash_checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
assert all(row['matches'] for info in checks.values() for row in info['files'].values())
print(json.dumps(checks,ensure_ascii=False,indent=2))
for rel in ['compress_long_v1/stage2/opportunities.jsonl','compress_long_v1/stage2/input_checks.json','nv15-prelim-hist-1/opportunities.jsonl','dev-diag-1/report.json','present-cmp-1/report.json','nv15-prelim-ab-1/report.json']:
 p=NV/rel
 if not p.exists(): print('MISSING',rel);continue
 obj=json.loads(p.read_text().splitlines()[0]) if p.suffix=='.jsonl' else json.loads(p.read_text())
 print('KEYS',rel,list(obj) if isinstance(obj,dict) else type(obj),str(obj)[:800])
longrows=[json.loads(x) for x in (NV/'compress_long_v1/stage2/opportunities.jsonl').read_text().splitlines()]
print('SNAPKEYS',list(longrows[0]['snapshot']))
print('INPUTCHECK POINTKEYS',list(json.loads((NV/'compress_long_v1/stage2/input_checks.json').read_text())['points'][0]))
print('COMMITTEDKEYS',list(json.loads((NV/'compress_long_v1/stage2/nv15-cmplong-hist-1/sessions/L1/committed_scene.json').read_text())))
samples={}
for i,o in enumerate(longrows):
 snap=o['snapshot']
 samples[o['opp_id']]={'source':f'doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl:L{i+1}', 'snapshot_keys':list(snap), 'common':snap['common'], 'state':snap.get('state'), 'stated_items':snap.get('stated_items'), 'dp_evidence':snap.get('dp_evidence'), 'gate':snap.get('gate')}
(OUT/'state_actual_samples.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2))
print('SAMPLESTATE',json.dumps(samples['L1|E1']['state'],ensure_ascii=False)[:10000])
for rel in ['compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl','compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl','compress_v1/nv15-compress-hist-1/opportunities.jsonl','dev-diag-1/plan.json']:
 p=NV/rel
 o=json.loads(p.read_text().splitlines()[0]) if p.suffix=='.jsonl' else json.loads(p.read_text())
 print('NEWKEYS',rel,list(o));print('ROWPREVIEW',str(o)[:1000])
compact={}
for i,o in enumerate(longrows):
 snap=o['snapshot']; key=o['opp_id']
 compact[key]={'source':f'doc/research/nextver_v15/compress_long_v1/stage2/opportunities.jsonl:L{i+1}', 'observed_utterances':[r for r in snap['common']['dialogue_history'] if r['role']=='user'], 'stated_items':snap['stated_items'], 'selection_state':snap['state'],'current_request':snap['common']['current_request'],'dp_evidence':snap['dp_evidence']}
for kind,rel in [('compress','compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl'),('prelim','nv15-prelim-ab-1/api_calls.jsonl')]:
 for i,line in enumerate((NV/rel).read_text().splitlines()):
  o=json.loads(line)
  req=o.get('transport',{}).get('request')
  if not req:continue
  msgs=req.get('messages',[]);user=next((json.loads(m['content']) for m in msgs if m['role']=='user'),None)
  if not user:continue
  state=user.get('preference_state')
  if kind=='compress':
   cell=o.get('ledger',{}).get('cell','')
   if not cell.endswith('|C|r0'):continue
   key='|'.join(cell.split('|')[:2])
   compact[key]['actual_C_payload']={'source':f'doc/research/nextver_v15/{rel}:L{i+1}','preference_state':state,'dialogue_history':user['dialogue_history'],'current_request':user['current_request'],'reference_tree_id':user['reference_tree_id'],'candidate_0':user['candidates'][0]}
  elif state and state.get('stated_by_user') and 'prelim_B_applied' not in compact:
   compact['prelim_B_applied']={'source':f'doc/research/nextver_v15/{rel}:L{i+1}','preference_state':state,'current_request':user['current_request'],'history_length':len(user['dialogue_history']),'reference_tree_id':user['reference_tree_id'],'candidate_0':user['candidates'][0], 'ledger':o['ledger']}
(OUT/'state_snippets.json').write_text(json.dumps(compact,ensure_ascii=False,indent=2))
committed_rel='nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json'
committed=json.loads((NV/committed_rel).read_text())
compact['prelim_persisted']={'source':'doc/research/nextver_v15/'+committed_rel,'top_level_keys':list(committed),'preference_keys':list(committed['preference_state']),'stated_items':committed['preference_state']['stated']['items']}
(OUT/'state_snippets.json').write_text(json.dumps(compact,ensure_ascii=False,indent=2))
print('COMPACT_PAYLOAD',json.dumps(compact['L1|E1']['actual_C_payload'],ensure_ascii=False))
print('PRELIM_PAYLOAD',json.dumps(compact.get('prelim_B_applied'),ensure_ascii=False)[:9000])
for key in ['L1|E1','L1|E3','L2|E1','L3|E1','L3|E2','L3|E3']:
 print('POINT',key,'ITEMS',json.dumps([{k:x.get(k) for k in ['statement_id','source_kind','source_span','scope','status','value','task_id','turn']} for x in compact[key]['stated_items']],ensure_ascii=False))
 print('MEM',key,json.dumps(compact[key]['actual_C_payload']['preference_state'],ensure_ascii=False)[:6000])
metrics={}
for name,rel in [('development','dev-diag-1/report.json'),('presentation','present-cmp-1/report.json'),('preliminary','nv15-prelim-ab-1/report.json'),('short_v1','compress_v1/nv15-compress-sel-1/report.json'),('short_v2','compress_long_v1/stage2/nv15-cmplong-short-1/report_short_v2.json'),('long','compress_long_v1/stage2/nv15-cmplong-sel-1/report.json')]:
 o=json.loads((NV/rel).read_text());metrics[name]={'source':'doc/research/nextver_v15/'+rel,'report':o}
with (ROOT/'doc/presentations/2026-12-08_materials/ledger/experiment_ledger.csv').open(encoding='utf-8-sig') as f:
 metrics['ledger']=[r for r in csv.DictReader(f) if int(r['id'][1:])>=18]
lengths={}
for name,rel in [('preliminary','nv15-prelim-hist-1/opportunities.jsonl'),('short','compress_v1/nv15-compress-hist-1/opportunities.jsonl'),('long','compress_long_v1/stage2/opportunities.jsonl')]:
 oo=[json.loads(x) for x in (NV/rel).read_text().splitlines()]; ll=[len(x['snapshot']['common']['dialogue_history']) for x in oo if x.get('snapshot')]
 lengths[name]={'min':min(ll),'max':max(ll),'unique_points':len(ll),'by_point':{x['opp_id']:len(x['snapshot']['common']['dialogue_history']) for x in oo if x.get('snapshot')}}
metrics['history_lengths_recomputed']=lengths
(OUT/'state_metrics_verified.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2))
print('HISTORY',json.dumps(lengths,ensure_ascii=False))
for r in metrics['ledger']:print('LEDGER',r['id'],r['series_users_layouts'],r['unique_opportunities'],r['repeats'],r['turn_unit_and_range'])
aggregated={}
for name,rel in [('long','compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl'),('short_v1','compress_v1/nv15-compress-sel-1/selections.jsonl')]:
 rows=[json.loads(x) for x in (NV/rel).read_text().splitlines()];out={}
 opprel='compress_long_v1/stage2/opportunities.jsonl' if name=='long' else 'compress_v1/nv15-compress-hist-1/opportunities.jsonl'
 defined={x['opp_id']:bool(x.get('truth')) for x in [json.loads(x) for x in (NV/opprel).read_text().splitlines()]}
 for c in ['F','R','C']:
  rr=[x for x in rows if x['cond']==c]
  out[c]={'selections':len(rr),'defined':sum(defined[x['opp_id']] for x in rr),'success':sum(x.get('success') or 0 for x in rr),'input_tokens':sum(x.get('prompt_tokens') or 0 for x in rr),'ledger_cost':round(sum(x.get('cost_usd') or 0 for x in rr),6)}
 out['C_F_input_reduction']=1-out['C']['input_tokens']/out['F']['input_tokens']
 out['C_F_cost_reduction']=1-out['C']['ledger_cost']/out['F']['ledger_cost']
 aggregated[name]=out
(OUT/'state_numeric_recount.json').write_text(json.dumps(aggregated,ensure_ascii=False,indent=2))
print('RECOUNT',json.dumps(aggregated,ensure_ascii=False))
