"""Optional evidence rebuild. Read stored records only. Does not import any study code."""
from pathlib import Path
import copy, json, lzma, hashlib, os, numpy as np
O=Path(__file__).resolve().parents[1]
os.chdir(O.parents[1])
P=Path('doc/research/spatial_consensus/step2_v2/pref_weights')
R=P/'v29/runs'
V=P/'v28/runs/nd28-main-20261223a'
S=Path('doc/thesis_submission')
T=S/'releases/source-draft09-r8'
L=Path('output/seminar_2026-12-22')
files={Path('python-backend/plaza_backend/consensus_w/scene_w.py'),Path('python-backend/plaza_backend/consensus_w25/quantities25.py')}
files.update(Path('output') / root / leaf for root in ('seminar_2026-12-22','seminar_2026-12-22_system') for leaf in ('広場の配置設計支援.pptx','src/deck.mjs','再生成.md'))
def load(f):
 f=Path(f);files.add(f)
 with (lzma.open(f) if f.suffix=='.xz' else f.open('rb')) as z:return json.load(z)
def save(f,obj):(O/'assets'/f).write_text(json.dumps(obj,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
files.update([S/'releases/thesis-20261225-reading09-r8.pdf',T/'references.bib',T/'appendices/technical.tex',*T.glob('figures/*.tex'),*T.glob('chapters/*.tex'),L/'src/layout_sources.md',L/'src/deck.mjs',L/'src/group.py'])
files.update(S/'notes'/f for f in ['slides09.md','reproducibility09.md','review09-r8.md','inputs-draft09-r7.sha256','changes-draft09-r8.diff'])
files.update([T/'metadata.tex', *T.glob('frontmatter/abstract*.tex'), S/'releases/files-draft09-r8.sha256',Path("output/スライド修正指示_09-r8_20261225.md")])
files.update(P.glob('review_sensitivity*.md'))
for k in (6,19,28,29):files.update((P/f'v{k}').glob(f'results_v{k}_*.md'))
for k,z in [(29,'rerequest29 weights29 satisfaction29 select29 support29 criteria29'),(28,'select28'),(13,'fhops13 permissions13')]:
 files.update(Path('python-backend/plaza_backend')/f'consensus_w{k}'/(i+'.py') for i in z.split())
files.add(Path('doc/ideal_image/sakaiminami/README.md'))
files.update(Path('doc/ideal_image/sakaiminami')/f'group{k}.{ext}' for k in (1,6) for ext in ('png','json'))
files.add(S/'notes/literature.md')
files.update(Path('python-backend/plaza_backend/consensus_w29')/(n+'.py') for n in ('iprime29','interpret29','records29','control29'))
assert [load(P/('v21/protocol/persona_and_evaluator_only/persona_spec_g'+k+'.json'))['origin'] for k in ('1','5')]==['real_material','ai_synthesized']
R1=P/'v6/r2/runs/pw-r2-20261215b/dialogues'
a=load(R1/'r1A/state.json');r=load(R1/'r2B/state.json')
J=load(L/'assets/layouts.json')
maps={k:J[k] for k in ['L0','L9','L12','C0','CA','CB','CR','R5','R6','R5alt']}
q=load(P/'v6/supp_v5/evaluator_only/supp_representative.json')['P09b#1']
# Primary evaluation only. The second pass is a repeat on the same 36 utterances.
rows=[v for v in load(P/'v6/supp_v5/evaluator_only/supp_rows.json') if v['rep']==1]
declared=[v for v in rows if v['focus']['status']=='stated']
switched=[v for v in rows if v['mode_comparison']['llm']['A_vs_B_differ']]
assert len(rows)==len(set(v['case'] for v in rows))==36 and len(declared)==14 and len(switched)==8
assert all(v in declared and v['mode_comparison']['llm']['pair_A_B']==[maps['L9']['sourceTag'],maps['L12']['sourceTag']] for v in switched)
assert all(v['check_against_saved']['candidate_set_340_and_hash'] and not v['mode_comparison']['llm']['B_vs_E_differ'] for v in rows)
control={v['case']:[v['speaker'],v['focus']['focus'],v in switched] for v in declared}
assert [[sum(v[:2]==[who,item] for v in control.values()),sum(v==[who,item,True] for v in control.values())] for who,item in [('PA','seats'),('PB','rest_seats'),('PA','lawn_area')]]==[[6,6],[2,2],[6,0]]
for key,mode in [('L9','A'),('L12','B'),('L12','E')]:
 z=q['features_chosen_llm'][mode]
 assert q['chosen']['llm'][mode]==maps[key]['sourceTag']
 assert [z[k] for k in ['seats','rest_seats','event_area','lawn_area']]==[maps[key][k] for k in ['seats','eastTreeSeats','eventArea','lawnArea']]
c5=load(next(P.glob('v19/**/C5_temp_persist_CS0_round1.json.xz')))['table']
assert len(c5['common'])==12334
for mode,key in zip('ABE',['CA','CB','CB']):assert maps[key]['sourceTag']==c5['modes'][mode]['chosen_cand_id']
assert maps['CR']['scores']['B']['rank']==2355
for n in (5,6):
 obs=[(o['x'],o['z']) for o in r['proposals'][n-1]['state']['objects'] if o['type']=='bench']
 assert all(min(max(abs(t[0]-x),abs(t[1]-y)) for t in obs)<.001 for x,y,*_ in maps[f'R{n}']['benches'])
def readstate(n):
 return load(next(R.glob(f'nd29-d{n}*/states/*_state.json')))
d=readstate(5);e=readstate(3)
states={x.stem[:-6]:load(x) for x in sorted((V/'states').glob('*_state.json'))}
b=states['N1x5_r1_B'];f=states['N1x5_r1_FH'];f8=states['N1x5_r2_FH']
assert [u['text'] for u in b['utterances'][:2]]==[u['text'] for u in f['utterances'][:2]]
def rect(sh):
 assert sh['type']=='rect'
 return [sh[k] for k in ('x0','z0','x1','z1')]
def at(p,n):return next(z for z in p['proposals'] if z.get('proposal_id')==f'P{n:03}' and z.get('valid',True))
def snap(key,rec,n,ops=(),tag=None):
 z=at(rec,n);roles=z['state'];objs=copy.deepcopy(roles['objects'])
 regions={s['id']:s for s in roles['regions'] if 'variant' in s}
 reg={k:v['shape'] for k,v in regions.items() if v['variant']!='none'}
 for op in ops:
  if isinstance(op,str):
   typ,i,var=op.split('|');assert typ=='set_region_variant'
   reg[i]=regions[i]['variants'][var]
  elif op['op']=='add_object':objs.append(op)
  elif op['op']=='remove_object':
   assert sum(u['id']==op['id'] for u in objs)==1
   objs=[u for u in objs if u['id']!=op['id']]
  else:raise ValueError(op)
 base=maps['C0']
 xy=lambda o:[o['x'],o['z']]
 existing=[xy(o) for o in objs if o['id'].startswith('T')]
 assert sorted(existing)==sorted(base['trees'])
 bench=[o for o in objs if o['type']=='bench']
 def coords(o,w,h):
  assert o['yaw_deg']%90==0
  return xy(o)+([h,w] if o['yaw_deg']%180 else [w,h])
 quant=z.get('public_quantities',{})
 M=dict(boundary=base['boundary'],facility=base['facility'],trees=existing,addedTrees=[xy(o) for o in objs if o['id'].startswith('ntree')],benches=[coords(o,2,.8) for o in bench],benchIds=[o['id'] for o in bench],rotations=[0]*len(bench),tables=[coords(o,1.6,1.1) for o in objs if o['type']=='table'],stages=[coords(o,6,4) for o in objs if o['type']=='stage'],seats=3*len(bench),lawn=rect(reg['R_lawn_c']),pave=rect(reg['R_pave']) if 'R_pave' in reg else None,roof=None,sourceTag=tag or z.get('cand_id') or z['proposal_id'],shown=not ops,source=(rec.get('dialogue') or rec.get('did'))+' '+rec['method']+' '+z['proposal_id'])
 if not ops and quant:
  assert M['seats']==quant['seats']['value']
  M['lawnArea']=quant['lawn_area']['value'];M['pavedTotal']=quant['surf_paved_total']['value']
 maps[key]=M
for key,rec,nums in [('B',b,[4,7,8]),('F',f,[4]),('F',f8,[8]),('E',d,[2,3,5,6]),('T',e,[4,5,6]),('G',a,[2,3])]:
 for n in nums:snap(key+str(n),rec,n)
rep={z.stem[7:]:load(z) for z in sorted(R.glob('pw*/v3/replay_*.json'))}
assert sum(y['n_candidates'] for y in rep.values())==241469
p=rep['r1_P008']['systems']['RP_Yretain'];alt=p['layouts']['D3']
assert alt['cand_id']=='P008_22501' and p['focus'][0]['best']['D1']['rank']==3311
snap('split',b,7,alt['ops'],alt['cand_id'])
maps['split'].update(lawnArea=alt['raw']['lawn_area|site'],paveMeasure=alt['raw']['surf_paved|geo:中央'])
assert maps['split']['lawnArea']==351 and maps['split']['paveMeasure']==348.25
# Same lawn/pavement extents in distinct dialogues. Only the FH plan elicited reactions.
assert all(maps['F8'][k]==maps['split'][k] for k in ('lawn','pave','boundary','trees'))
assert sorted((z['person'],z['about'],z['reaction_choice']) for z in f8['utterances'] if z['round']==8)==[('X','P008','request_change'),('Y','P008','request_change')]
assert maps['F8']['shown'] and not maps['split']['shown'] and at(f8,8)['valid']
assert maps['F8']['lawn']==[8,21,35,34] and maps['F8']['pave']==[8,7,35,20]
assert maps['F8']['pavedTotal']==maps['F8']['lawnArea']==351
assert (len(maps['F8']['benches']),len(maps['F8']['addedTrees']))==(1,1)
assert (len(maps['split']['benches']),len(maps['split']['addedTrees']))==(7,3)
scores={}
for k in ('base','D0','D3'):
 y=p['layouts'][k]['by_scale']['D3']
 scores[k]={**y['U'],'F+M':y['F_plus_M']}
assert [round(scores['D3'][i]-scores['D0'][i],3) for i in ('X','Y','F+M')]==[-.051,.036,-.018]
assert all(z['chosen']['D2']==z['chosen']['D3'] for v in rep.values() for z in v['systems'].values())
def table(j):return load(next(R.glob(f'nd29-d{j}*/tables29/*/B/P006.json.xz')))
t=table(5);assert t['cand_id'][7699]=='P006_07699'
snap('west',d,5,t['ops'][7699],t['cand_id'][7699])
added=[m[:2] for m in maps['E6']['benches'][-2:]]
assert added==[[21.26,4.77],[34.37,4.05]] and all(x>21.25 and z<20.75 for x,z in added)
u=table(3)
i,ops=next((k,s) for k,s in enumerate(u['ops']) if any(o.get('slot')=='TB_VB_siteS_120' for o in s))
snap('desk',e,5,ops,u['cand_id'][i])
assert len(maps['desk']['addedTrees'])==2 and maps['desk']['tables'][0][:2]==[18,2.5]
gap={n:load(next(R.glob(f'pw*/v6/gaps_N1x{n}*.json')))['rows'][-1] for n in (3,5)}
lawn_changes=[row['lawn_changed_pave_kept'] for row in load(next(R.glob('pw*/v6/gaps_N1x5*.json')))['rows'][3:]]
assert [(r['n'],r['max_area']) for r in lawn_changes]==[(775,273),(1755,273),(2707,273)]
assert gap[5]['top_without_adjustment']['n']==116 and gap[5]['n_top_with_adjustment']==1
assert gap[3]['table']['within_3m_of_south_edge_bench']['best_rank']==36755
assert [(row['n'],row['best_rank']) for row in [gap[3]['pave'][key] for key in ('toilet_surround','south_path')]]==[(32,21820),(470,164)]
npz=next(R.glob('nd29-d5*/tables29/*/B/P006.npz'));files.add(npz)
with np.load(npz,allow_pickle=False) as tab:
 units={k:tab[k][[7699,11342]].tolist() for k in ['U:X','U:Y','col:seats|geo:西','col:seats_near_existing|geo:東']}
assert units['col:seats|geo:西']==[18,12] and units['col:seats_near_existing|geo:東']==[0,6]
assert [round(t,3) for k in ['U:X','U:Y'] for t in units[k]]==[.385,.393,.717,.717]
calls=[];ev=[]
for rec in [d,e]:
 assert len(rec['utterances'])==14 and all(o['reaction_choice']=='request_change' for o in rec['utterances'][2:])
 for z in rec['iprime'].values():ev+=json.loads(z['raw'])['evidence']
 for k,v in rec['support_trace'].items():
  h=v['selection29']['B'];x=list(h['persons'].values())
  assert all(not a['comparisons'] for a in x)
  calls.append([rec['dialogue'],k,any(any(a['r_used'].values()) for a in x),h['chosen']!=h['first_without_adjustment']])
assert len(ev)==165 and all(not z.get('comparison') for z in ev)
assert [sum(c[i] for c in calls) for i in (2,3)]==[10,1]
evx=d['support_trace']['P006']['selection29']['B']['persons']['X']['rerequest']['evidence']
assert sorted(z['utterance_id'] for z in evx if z.get('scope_key')=='geo:東' and z['parent']=='seats_near_existing')==['round1-X','round2-X','round3-X']
for n in range(2,7):
 path=next(R.glob(f'nd29-d5*/tables29/*/B/P{n:03}.npz'));files.add(path)
 with np.load(path,allow_pickle=False) as tab:
  central=tab['col:surf_paved|geo:中央']>0
  assert central.any() and (tab['col:route_center_through|site'][central]==1).all() and (tab['col:route_center_through_paved|site'][central]==0).all()
# Retrospective evidence only. Read existing counts, ranks and component scores.
xx=d['support_trace']['P006']['selection29']['B']['persons']['X']
h='seats_near_existing';item=next(u for u in xx['items'] if u['parent']==h and u['scope_key']=='geo:東')
assert (xx['K'],item['value'],item['s'])==(6,6,.2) and round(xx['b'][h],3)==.167 and round(xx['w'][h],3)==.185
assert set(k for k,v in xx['r_used'].items() if v)=={h,'lawn_area','surf_paved'}
comparison={}
for n in range(2,11):
 m=load(V/f'tables/N1x5_r1/B/P{n:03}.json.xz');tab=m['table28'];idx=m['items']['Y'].index('surf_paved')
 pos=[(k,v) for k,v in m['rows'].items() if v[0]==0 and v[8][idx]>0]
 key,y=min(pos,key=lambda z:z[1][4]);chosen=m['rows'][m['chosen']]
 assert len(pos)==242 and (y[2]<chosen[2])==(n>=7)
 assert all(any(z['person']=='X' and z['item']=='lawn_area' and bit=='0' for z,bit in zip(tab['conditions'],tab['extra'][k][6])) for k,v in pos)
 if n==8:
  assert (key,chosen[1],y[1],chosen[2],y[2])==('P008_22501',1,3,1.207314184,1.185778084)
  assert key==maps['split']['sourceTag'] and m['chosen']==maps['B8']['sourceTag']
  def unmet(candidate):
   return sorted((z['person'],z['item'],z['key'][4]) for z,bit in zip(tab['conditions'],tab['extra'][candidate][6]) if bit=='0' and z.get('ranking28',True))
  assert unmet(m['chosen'])==[('X','surf_paved','geo:南')]
  assert unmet(key)==[('X','lawn_area','site'),('X','lawn_area','use:R_lawn_c'),('Y','lawn_area','use:R_lawn_c')]
  assert sorted((z['key'][4],float(z['key'][6])) for z in tab['conditions'] if z['item']=='rest_seats' and z['utterance_id']=='round7-Y' and z.get('origin28')=='maintain')==[('geo:北',6.),('geo:西',15.)]
 comparison[n]=dict(paved=len(pos),chosen=[m['chosen'],*chosen[1:3]],best_paved=[key,*y[1:3]],lowest_paved_score=min(val[2] for _,val in pos))
assert all((z['lowest_paved_score']<z['chosen'][2])==(n>=7) for n,z in comparison.items())
save('trace.json',dict(paving=comparison,east=dict(K=xx['K'],base=xx['b'][h],adjusted=xx['w'][h],value=item['value'],s=item['s'],corrected=[k for k,v in xx['r_used'].items() if v])))
trials={k:[len(v['proposals']),sum(a['valid'] for a in v['proposals'])] for k,v in states.items()}
assert sorted(trials.values())==[[7,5],[9,6],[9,7]]+[[10,10]]*5
quotes={'PB':q['utterance'],'PA':load(P/'v6/supp_v5/evaluator_only/supp_representative.json')['P01b#1']['utterance']}
for code,record,rnds in [('A',a,[2,3]),('R',r,[5]),('B',b,[4,7,8]),('F',f,[4]),('F',f8,[8]),('E',d,[1,2,3,6]),('T',e,[3,5,6])]:
 for z in record['utterances']:
  if z['round'] in rnds or z['round'] in ['round'+str(n) for n in rnds]:quotes[code+str(z['round']).replace('round','')+z['person']]=z['text']
assert '入口まで届いていない' in quotes['F8X'] and '南北の通り抜けが分かりにくくなった' in quotes['F8Y']
for z in states['N1x3_r2_B']['utterances']:
 if z['person']=='Y' and z['round'] in (6,10):quotes['W'+str(z['round'])+'Y']=z['text']
assert '西側のテーブル' in quotes['W6Y'] and '南側にはまだテーブルがない' in quotes['W10Y']
# Independent record of the two area definitions in Table 6.4.
area={}
for key,v in states.items():
 z=[a for a in v['proposals'] if a['valid']][-1]
 q=z['public_quantities']
 def shapearea(sh):
  return (sh['x1']-sh['x0'])*(sh['z1']-sh['z0'])
 accepted=[u for u in v['utterances'] if u['reaction_choice']=='accept']
 assert all(u['person']=='Y' for u in accepted)
 first_y=int(accepted[0]['about'][1:]) if accepted else None
 assert first_y=={'N1x3_r1_FH':3,'N1x3_r2_FH':3,'N1x5_r1_FH':4,'N1x5_r2_B':3}.get(key)
 area[key]={'first_y':first_y,'last':z['proposal_id'],'lawn_rect':sum(shapearea(o['shape']) for o in z['state']['regions'] if o.get('id')=='R_lawn_c' and o.get('variant')!='none'),**{f:q[f]['value'] for f in ('lawn_area','surf_paved_total','surf_paved')}}
assert [(k,x['last']) for k,x in area.items() if x['lawn_rect']!=x['lawn_area']]==[('N1x3_r1_B','P010'),('N1x3_r2_B','P010'),('N1x3_r2_FH','P007'),('N1x5_r1_B','P010')]
save('area_table64.json',area)
assert 'この案を受け入れます。' in quotes['A3G4']
assert '芝生を狭めずに' in quotes['T3X']
assert all('いいですね' in quotes[k] for k in ['T5X','T5Y'])
assert all('一部は芝生を残しつつ' in quotes[k] for k in ['B7Y'])
# Check the displayed evidence fields and chronology against the actual saved turns.
q=load(P/'v6/supp_v5/evaluator_only/supp_representative.json')['P09b#1']
assert q['utterance']==quotes['PB'] and q['speaker']=='PB'
evidence=q['llm_evidence']
assert evidence[0]['item']=='rest_seats' and evidence[0]['scope']['labels']==['東']
assert evidence[1]['comparison']==dict(preferred='rest_seats',over='event_area',form='explicit')
assert all(i['span'] in q['utterance'] and i['persistence']=='persistent' for i in evidence)
out2=json.loads(d['iprime']['round2-Y']['raw'])['evidence']
op=[i for i in out2 if i['type']=='op_request' and i['item']=='surf_paved']
assert len(op)==2 and all(i['span'] in quotes['E2Y'] and i['persistence']=='this_turn' and i['quantity'] is None and i['direction']=='+' for i in op)
assert any(i['scope']['labels']==['中央'] for i in op)
assert any(i['scope']['text']=='芝生の南側' and i['scope']['type']=='undefined_place' for i in op)
third=d['support_trace']['P003']['selection29']['B']
assert third['chosen']==third['first_without_adjustment'] and third['n_candidates']==12440
assert third['persons']['Y']['r_used']['route_center_through_paved']==1
assert any(i['parent']=='route_center_through_paved' and i['s']==1 for i in third['persons']['Y']['items'])
for n in (7,8):
 for speaker in ('X','Y'):
  z=next(i for i in b['utterances'] if i['person']==speaker and i['round']==n)
  assert z['text']==quotes[f'B{n}{speaker}'] and z['about']==f'P{n:03}'
save('evidence.json',{'PB':evidence,'E2Y':op,'E3':{k:third[k] for k in ['chosen','first_without_adjustment','n_candidates']}})
save('quotes.json',quotes);save('layouts.json',maps)
save('checked.json',dict(control=dict(n=len(rows),priorities=control,n_switched=len(switched)),lawn_changes=lawn_changes,scores=scores,units=units,trials=trials,calls=calls,desk=u['cand_id'][i],comparison_evidence=0,replay={k:{z:v['chosen'] for z,v in val['systems'].items()} for k,val in rep.items()}))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
release={S/Path(x[66:]):x[:64] for x in (S/'releases/files-draft09-r8.sha256').read_text().splitlines() if x}
assert release and all(sha(k)==v for k,v in release.items())
print('Matched 09-r8 release digests:',len(release))
known={Path(x[66:]):x[:64] for x in (S/'notes/inputs-draft09-r7.sha256').read_text().splitlines() if x}
assert all(sha(k)==known[k] for k in files&known.keys())
(O/'assets/inputs.sha256').write_text(''.join(f'{sha(x)}  {x}\n' for x in sorted(files)),encoding='utf-8')
print('Saved',len(maps),'layouts,',len(quotes),'public turns/examples,',len(files),'file digests,',len(files&known.keys()),'matched thesis input digests.')
print(i,u['cand_id'][i],trials,scores,units)
