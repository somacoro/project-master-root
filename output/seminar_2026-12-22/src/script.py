"""Create the rehearsal document from the slide and notes content."""
from pathlib import Path
import json,re
deck=json.loads(Path('work/talk.json').read_text())
body=[s for s in deck if s['sec']]
last=body[-1]['id']
total=sum(s['sec'] for s in body)
chars=sum(len(p) for s in body for p in s['readAloud'])
def stamp(sec):return f'{sec//60:02d}:{sec%60:02d}'
def plain(t):return t.replace('\n','').replace('　',' ')
def cell(t):return t.replace('\n','<br>').replace('|','&#124;')
def table(row):return '| '+' | '.join(cell(v) for v in row)+' |'
pauses=sum(s['pause'] for s in body)
voice=total-pauses
d=['# '+plain(deck[0]['title']),'','2026年12月22日　ゼミ発表原稿　渡邊 聡磨','',
 f'本編は{last}枚。読み上げ約**{stamp(voice)}**（{chars:,}字、毎分約{round(chars*60/voice)}字）と図表を見る間**{pauses}秒**を合わせて**{stamp(total)}**。話速を仮定した見積もりで、実測はしていない。読み上げるのは各ページの「原稿」だけ。つなぎの文もここに含む。','',
 '[読み上げ用](読み上げ用.md)　[発表用PDF](広場の配置設計支援.pdf)　[想定問答19問](想定問答.md)','',
 '## 時間配分','','| 枚 | 開始 | 終了 | 読み | 間 | タイトル |','|---:|---:|---:|---:|---:|---|']
start=0
for s in body:
 end=start+s['sec']
 d.append(table([str(s['id']),stamp(start),stamp(end),str(s['sec']-s['pause'])+'秒',str(s['pause'])+'秒',plain(s['title'])]))
 start=end
d+=['','## 質疑用の補足と発表後の個別相談','','| 通し番号 | 補足 | 内容 |','|---:|---:|---|']
for s in deck[last:]:
 d.append(table([str(s['id']),str(s['id']-last),s['title']]))
d+=['','## 発表の進め方','',
 '- 各ページの「原稿」を読む。ノートの【目安】以降は指す箇所や出典。20枚目で本編を終える。',
 '- 2・5枚目は説明用。6枚目は左の発話、右の配置、下の評価・選択・提示、外側の戻り矢印の順に指す。終了条件を判定してから必要な次案を作る。',
 '- 7枚目は実験用の入力。8枚目の計算対象は2枚目中央の3台案。9枚目の3行目で、相手の重みは方式間で同じことと案ごとの効用の差を区別する。10枚目の6発話と2発話は別の話者。集約の事後分析は48枚目。',
 '- 11～14枚目は二人分の人工履歴を用いた探索的な比較。11枚目の1組を12・13枚目で追う。14枚目の8件は全方式共通で、二人の重点が同時に改善した数ではない。',
 '- 15～17枚目は同じ方式Bの対話から異なる経過の二例を事後選定。初発も応答順も異なり、単一の要因の効果は切り分けられない。反復1のAとBは同じ配置でも発話が異なる。引用はすべて当該対話のBから取得した。',
 '- 質疑では21～25枚目と26～33枚目を順に送ると、左の提示図と右の原発話が一緒に替わる。初発は互いに見せていない。以降は先に話した役の発話をもう一方が読めた。未提示の再評価は44～45枚目。必要条件・受容・終了は46枚目。',
 '- 18枚目右は第3班用の図の例。19枚目の本比較8対話は教授相談後に決める案。予備の2対話分は別枠。質疑中はまとめを表示し、個別の相談は50枚目を開く。','']
start=0
for s in deck:
 i=s['id'];end=start+s['sec']
 if i==last+1:d+=['---','','# 補足資料','','21～49枚目は質疑用。50枚目はゼミ終了後の個別相談用。いずれも発表時間に含めない。','']
 d+=['## '+str(i)+'　'+plain(s['title']),'']
 if s['sec']:
  d+=[f'**{stamp(start)}～{stamp(end)}　読み {s["sec"]-s["pause"]}秒・間 {s["pause"]}秒**　'+s['focus'],'','**原稿**','','\n\n'.join(s['readAloud']),'','**指す箇所**　'+s['point'],'']
  if i==last:d+=['**終了時**　'+s['link'],'']
 d+=['**スライド本文**','']
 if s['sub']:d+=[s['sub'],'']
 items=s['items']
 if 'turn' in s:
  # The original verbal responses are already in the native text boxes. Do not duplicate them here.
  items=[items[0],items[1]+'　'+plain(items[2]),items[3]+'　'+plain(items[4]),items[5]]
 panels={2:(2,3,['配置','領域','方位','ベンチ','台数とイベント面積']),
          10:(0,2,['方式と選択案','領域','方位','ベンチ','イベント面積']),
          12:(0,4,['案','芝生','配置図の内容','編集と基準','席数']),
          45:(0,3,['配置','提示の有無','配置図の内容','制約','三条件を満たす候補'])}
 if i in panels:
  a,n,cols=panels[i]
  size=len(cols)
  r=[cols]+[items[k:k+size] for k in range(a,a+n*size,size)]
  items=items[:a]+[r]+items[a+n*size:]
 for a in items:
  if isinstance(a,list):
   d+=['',table(a[0]),table(['---']*len(a[0]))]+[table(rr) for rr in a[1:]]+['']
  elif a.strip():d.append('- '+plain(a))
 if not s['sec'] and s['point']:
  d+=['','**'+s['focus']+'**','','**個別相談用の説明原稿**','',s['script'],'','**指す箇所**　'+s['point'],'','**必要なときだけ追加する相談**','',s['link']]
 elif not s['sec']:d+=['','**回答の要点**　'+s['script']]
 if '\n' in s['src']:
  d+=['','**出典・根拠**','']+['- '+v for v in s['src'].replace('\n    ',' ').splitlines()]+['']
 else:d+=['','**出典・根拠**　'+s['src'].removeprefix('出典　'),'']
 if s['ref']:d+=[re.sub(r'https?://[^\s]+',lambda m:'<'+m[0]+'>',s['ref']),'']
 start=end
Path('発表原稿.md').write_text('\n'.join(d))
print('Script',len(body),stamp(total),chars,'characters')

oral=['# ゼミ発表　読み上げ用','','本編20枚　読み上げの見積もり '+stamp(voice)+'、間を含めて '+stamp(total)+'（未実測）　[図表・出典付きの発表原稿](発表原稿.md)','']
sec=0
for page in body:
 i=page['id']
 oral+=[f"## {i}　{plain(page['title'])}",'',f"**{stamp(sec)}～{stamp(sec+page['sec'])}**　読み {page['sec']-page['pause']}秒　間 {page['pause']}秒",'','\n\n'.join(page['readAloud']),'']
 sec+=page['sec']
Path('読み上げ用.md').write_text('\n'.join(oral))
