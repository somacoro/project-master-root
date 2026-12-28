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
d+=['','## 発表の進め方','','- 図や表の中で見る場所が変わるところで段落を分けた。話者ノートも同じ順で、最後の【目安】以降は読み上げない。','- 2・5枚目の発話は説明用。6枚目は発話と配置を別々に追い、評価で合流するところを示す。7枚目は実際に入力した作例。8枚目の計算対象は2枚目中央の3台案。9枚目は優先関係を直接与えた計算例。表の3行目で、方式間の重みの一致と案ごとの効用の差を区別する。','- 10枚目の6発話と2発話は別の人の発話。現行設定の配置比較を説明してから、平均に加える値を替えた事後分析へ進む。境南の延べ108件の照合は補足17、重みの理論例は補足18。','- 11～14枚目の比較は、二人の発話と解釈を固定した探索的な分析。照合した範囲では選択結果への影響を示す差は見つからなかった。保存36表のハッシュ照合と、代表3組9表の再計算を区別する。','- 15・16枚目は反復1と2の方式Bから、経過が異なる二例を事後に選定。同一方式で希望の反映と最終案への賛否を比べる。初発と応答順も異なるため、一つの要因の効果は切り分けられない。反復1の方式Aは全10案の図がBと同じでも、発話は異なる。引用はすべて当該反復のB。公開図と原発話は20・21枚目、事後に選び直した未提示案は32・33枚目。','- 17枚目右は第3班用の図の例。各本人役には自分の班の図を渡す。18枚目の本比較8対話は教授相談後に決める案で、予備2対話は別枠。19枚目の「以上です」で終了し、質疑中はまとめを表示する。',
'- 残り時間が少ない場合は、8枚目は重みと満足度の違い、11枚目は上2行、14枚目は11件中8件に注目する。補足06は重みの計算、補足11は候補を絞った場合の逆転、補足12は8件の内訳。','']
start=0
for s in deck:
 i=s['id'];end=start+s['sec']
 if i==last+1:d+=['---','','# 補足資料','','20～37枚目は質疑用。38枚目はゼミ終了後の個別相談用。いずれも発表時間に含めない。','']
 d+=['## '+str(i)+'　'+plain(s['title']),'']
 if s['sec']:
  d+=[f'**{stamp(start)}～{stamp(end)}　読み {s["sec"]-s["pause"]}秒・間 {s["pause"]}秒**　'+s['focus'],'','**原稿**','','\n\n'.join(s['readAloud']),'','**指す箇所**　'+s['point'],'']
  if i==last:d+=['**終了時**　'+s['link'],'']
 d+=['**スライド本文**','']
 if s['sub']:d+=[s['sub'],'']
 items=s['items']
 panels={2:(2,3,['配置','領域','方位','ベンチ','台数とイベント面積']),
          10:(0,2,['方式と選択案','領域','方位','ベンチ','イベント面積']),
          12:(0,4,['案','芝生','配置図の内容','編集と基準','席数']),
          33:(0,3,['配置','提示の有無','配置図の内容','制約','三条件を満たす候補'])}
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
 if i in (20,21):
  case='r1B' if i==20 else 'r2B'
  dialogue=json.loads(Path('src/dialogues.json').read_text())['records'][case]
  d+=['**公開発話の原文**','','旧版の本人役対話 '+case+'。初発は同じ反復の方式間で共通。以下は案ごとに話者別に掲載し、発言順は示していない。','']
  for k in ([0,2,3,10] if i==20 else [0,2,5,6,10]):
   pid=f'P{k:03d}'
   d+=['**'+('初発' if k==0 else f'第{k}案を見た後（{pid}）')+'**','']
   for role in ('G3','G4'):d+=['- 第'+role[1]+'班役「'+dialogue[pid][role]+'」']
   d+=['']
 start=end
Path('発表原稿.md').write_text('\n'.join(d))
print('Script',len(body),stamp(total),chars,'characters')

oral=['# ゼミ発表　読み上げ用','','本編19枚　読み上げの見積もり '+stamp(voice)+'、間を含めて '+stamp(total)+'（未実測）　[図表・出典付きの発表原稿](発表原稿.md)','']
sec=0
for page in body:
 i=page['id']
 oral+=[f"## {i}　{plain(page['title'])}",'',f"**{stamp(sec)}～{stamp(sec+page['sec'])}**　読み {page['sec']-page['pause']}秒　間 {page['pause']}秒",'','\n\n'.join(page['readAloud']),'']
 sec+=page['sec']
Path('読み上げ用.md').write_text('\n'.join(oral))
