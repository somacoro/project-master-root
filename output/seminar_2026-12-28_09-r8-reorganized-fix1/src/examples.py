"""Teaching drawings only. No simulation, evaluation or use as actual proposals."""
import json
from pathlib import Path
a=Path(__file__).resolve().parents[1]/'assets'
base=json.loads((a/'layouts.json').read_text())['B7']
def diagram(label,trees,chairs):
    return {**{k:base[k] for k in ['boundary','facility','trees']},'lawn':[8,7,35,34],
       'benches':[[x,z,2,.8] for x,z in chairs],'rotations':[0]*len(chairs),'seats':3*len(chairs),
       'tables':[],'stages':[],'addedTrees':trees,'pave':None,'roof':None,
       'shown':None,'sourceTag':label,'source':'説明用の配置例。境南の敷地に作図'}
result={
 'ExA':diagram('休憩を重視した作例',[[8,30],[12,29],[10,24],[17,22],[22,21],[21,26],[28,28],[32,27],[30,23],[11,16],[16,14],[11,10],[24,12],[29,13],[26,17]],[[10,27],[19.5,24],[30,25.5],[13,13],[27,14.8],[18.5,18.8]]),
 'ExB':diagram('催しを重視した作例',[[6,26],[5,17],[7,11],[36.7,28]],[[6,23.5],[5.5,14.5],[37.7,25.5]]),
 'ExShared':diagram('休憩場所を西に寄せる作例',[[7,30],[11.5,29],[8,24.5],[12,21],[8,18.5],[12,14],[7,12],[36.7,28]],[[9.5,27],[10,22.8],[10.2,16.5],[9.5,11.5],[37.7,25.5]])}
(a/'examples.json').write_text(json.dumps(result,ensure_ascii=False,indent=1)+'\n')
