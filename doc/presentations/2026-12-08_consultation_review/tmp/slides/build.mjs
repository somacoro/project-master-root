import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {Presentation,PresentationFile} from '@oai/artifact-tool';
import {Canvas} from 'skia-canvas';
import {intro,related,comparison,outro} from './root_content.mjs';
import {appendix} from './appendix_content.mjs';

const HERE=path.dirname(fileURLToPath(import.meta.url)), OUT=path.resolve(HERE,'../..'), ROOT=path.resolve(OUT,'../../..');
const EVD=path.join(OUT,'evidence'), PREVIEW=path.join(HERE,'preview'), VERIFY=path.join(HERE,'verification');
const W=1280,H=720,FONT='Hiragino Sans W3';
const measure=new Canvas(1,1).getContext('2d');
const INK='#111111',MUTED='#555555',LINE='#B8B8B8';
const records=[],issues=[];
const readJSON=async f=>JSON.parse(await fs.readFile(f,'utf8'));
const old=await readJSON(path.join(EVD,'old_slides.json'));
const distance=await readJSON(path.join(EVD,'distance_slides.json'));
const state=await readJSON(path.join(EVD,'state_slides.json'));
const raw=[...intro,...related,...comparison,...old,...distance,...state,...outro,...appendix];
raw.splice(2,0,{id:'R00',section:'関連研究：全体像',title:'関連研究を、学習・記憶・選択・評価の役割で整理する',kind:'bullets',bodySize:27,body:[
'数値による選好学習：Comparative Language Feedback（CoRL2024）。相対訂正と受容境界の違いを整理する。AdaPA（NeurIPS2025）は付録。',
'選好メモリ：CIPHER（NeurIPS2024）、Before You Say It（UIST2026）。文章・規則を作り、条件に応じて後続LLMへ渡す先行例。',
'空間編集・候補選択：SPHERE（ISMAR2026）、Cooperative Design Optimization（UIST2025）。距離への接地と選択器の役割を比べる。',
'評価：BenchPreS（EMNLP2026）は適用と抑制。PrefEval・LongMemEval（ICLR2025）、Lost in Simulation（ACL2026）は付録。'],notes:'助教指定の論文はない。直近の主要会議の公開一次資料を確認し、数値の選好学習と選好記憶によるLLM支援の両方を選定した。2024年は基礎となる方式、2025〜2026年は直近の比較・位置付けとして役割を区別する。対象10本は全て各1〜2枚で説明し、本文/付録の位置はresearch_index.mdに示す。採択区分と根拠の範囲はresearch_selection.md。',sources:['research_selection.md','research_index.md','https://proceedings.mlr.press/v270/yang25e.html','https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html','https://www.ieeeismar.net/2026/papers/','https://aclanthology.org/2026.emnlp-main.1040/'],foot:'選定10本：基礎2024／直近2025〜2026。対象・理由・位置は関連研究索引'});
const mainExperiments={O08:['E11','E12'],O09:['E11','E12'],O10:['E11'],O11:['E13'],O12:['E13'],O13:['E13'],O14:['E13'],D07:['E14','E15'],D08:['E14','E15'],D09:['E14','E15'],D10:['E16'],D11:['E16'],D12:['E16'],D13:['E17'],S05:['E18','E19'],S06:['E20'],S07:['E20'],S08:['E20'],S12:['E25','E26'],S13:['E25','E26'],S14:['E27'],S15:['E27'],S16:['E27'],S17:['E27'],S18:['E27'],S19:['E28']};
for(const d of raw)if(mainExperiments[d.id])d.experiments=mainExperiments[d.id];
for(const d of raw){if(d.body)d.body=d.body.map(t=>t.replaceAll('\n',''));if(d.columns)for(const c of d.columns)c.body=c.body.map(t=>t.replaceAll('\n',''));}
for(const d of raw)if(d.flow)d.flow=d.flow.map(v=>({...v,text:v.text.replaceAll('\n','・')}));
const dflow=raw.find(d=>d.id==='D01');
if(dflow){dflow.flow[1].text='評価語・対象・木・範囲を抽出、実距離dを計算';dflow.flow[2].text='原文・d・対象・範囲・有効性を証拠ごとに保持';dflow.flow[4].text='区間外距離コスト＋変更コストで候補IDを選択';}
const cipherResult=raw.find(d=>d.id==='R02b');
cipherResult.bodySize=27;cipherResult.body=[
'要約・メール作成で、編集履歴の直接検索や文脈なしの選好より編集距離を抑えた。主実験はGPT-4利用者役。',
'人7名の出力比較・3名の指定選好編集評価も実施。本人の未知の好みを継続して学ぶ人実験とは別。',
'短い入力・低い照会費用は編集履歴を直接使う方式との比較。基礎エージェントより常に安いとは言わない。',
'本研究は距離証拠の意味・範囲・期限・撤回を具体化する。同事実の文章メモリは未比較で、形式の優位は未確立。'];
const beforeResult=raw.find(d=>d.id==='R05b');beforeResult.kind='bullets';beforeResult.bodySize=27;beforeResult.body=['発話行動の予測スコア（LLM judge）：局所文脈0.463、全履歴0.502、規則0.597。',...beforeResult.body];delete beforeResult.table;
const odelta=raw.find(d=>d.id==='O03');odelta.body[0]='Δfはepisode開始時から採用後までの特徴差、η=0.3。\nmは有効・関連する根拠がある特徴だけ1。';
raw.find(d=>d.id==='S17').title='入力合計29.0%減と、状態による適合回復を分ける';
raw.find(d=>d.id==='R04b').title='SPHERE：指定プロフィールと形状変化をまたぐ適応';
raw.find(d=>d.id==='O11').title='D2：利用者役との対話は、方式ごとの提案で分岐した';
const pe=raw.find(d=>d.id==='A05');pe.title='PrefEval：提示形式と後続利用を評価する';pe.bodySize=27;pe.body=[
'ICLR2025本会議。1,000固有の選好・質問を3表現に展開し、20話題・3,000例を評価する。',
'明示文・選択への反応・人物設定の対話→無関係な会話→最終質問。生成と四択を採点する。',
'Zero-shot／Reminder／RAG等を比較。GPT-4oの旅行/レストラン・10ターンでは0.07→0.98（Reminder）。',
'保持形式は条件で異なり、共通台帳の保存法は提案しない。距離境界・撤回・配置判断、人の満足は本研究から未比較。'];
for(const d of raw.filter(d=>d.id.startsWith('J')))d.title=d.title.replace('実保存','').replace('保存された','').replace('実送信','').replace('の全キー',' 全キー');
const s18=raw.find(d=>d.id==='S18');s18.table.rows=s18.table.rows.map(row=>row.map(cell=>cell.replace('$0.1413（27.9%減）','$0.1413')));

function wrap(txt,width,size,bold=false){
  measure.font=`${bold?'bold ':''}${size}px "${FONT}"`;const max=width-size-4,lines=[];
  for(const input of String(txt).split('\n')){
    let s='';const tokens=input.match(/[A-Za-z0-9_]+(?:[.\-/][A-Za-z0-9_]+)*|./gu)||[''];
    for(const token of tokens){
      if(measure.measureText(s+token).width>max&&s){
        if(/^[、。）」』】％%]$/.test(token)&&measure.measureText(s+token).width<width-3){s+=token;continue;}
        lines.push(s.trimEnd());s='';
      }
      if(measure.measureText(token).width>max){for(const c of token){if(measure.measureText(s+c).width>max&&s){lines.push(s);s='';}s+=c;}}else s+=token;
    }lines.push(s.trimEnd());
  }
  return lines.join('\n');
}
function titleWrap(t,w,size){
  const value=wrap(t,w-32,size,true),parts=value.split('\n');
  if(parts.length!==2)return value;
  measure.font=`bold ${size}px "${FONT}"`;
  if(measure.measureText(parts[1]).width>w*0.38)return value;
  const full=String(t).replaceAll('\n',''),options=[];
  for(let i=1;i<full.length;i++){
    if(/[A-Za-z0-9_]/.test(full[i-1])&&/[A-Za-z0-9_]/.test(full[i]))continue;
    if(/^[、。）」』]/.test(full.slice(i)))continue;
    const a=full.slice(0,i),b=full.slice(i),wa=measure.measureText(a).width,wb=measure.measureText(b).width;
    if(Math.max(wa,wb)>w-74)continue;
    const semantic=/[、：:／]/.test(full[i-1])?-100:0;
    options.push({a,b,score:Math.abs(wa-wb)+semantic});
  }
  options.sort((a,b)=>a.score-b.score);return options.length?options[0].a+'\n'+options[0].b:value;
}
const nLines=s=>String(s).split('\n').length;
const bulletH=(a,width=1116,size=29)=>a.reduce((sum,t)=>sum+nLines(wrap(t,width,size))*size*1.32+17,0);
const tableRows=(d,size=27)=>[d.table.headers,...d.table.rows].map((row,r)=>Math.max(...row.map((v,i)=>nLines(wrap(v,d.table.widths[i]*1152-32,size,r===0))))*size*1.38+18);

// Add pages instead of reducing important text when a table/code is dense.
const slides=[];
for(const d of raw){
  if(d.kind==='table'){
    const hs=tableRows(d), groups=[];let g=[],height=hs[0];
    d.table.rows.forEach((r,i)=>{if(height+hs[i+1]>460&&g.length){groups.push(g);g=[];height=hs[0];}g.push(r);height+=hs[i+1];});
    if(g.length)groups.push(g);
    groups.forEach((rows,k)=>{const sub={...d,id:groups.length>1?d.id+'-'+(k+1):d.id,title:d.title+(groups.length>1?`（${k+1}/${groups.length}）`:''),table:{...d.table,rows},body:[]};slides.push(sub);});
    const last=slides.at(-1); const th=tableRows(last).reduce((a,b)=>a+b,0);
    if(d.body?.length){if(th+24+bulletH(d.body,1116,27)<=460)last.body=d.body;else slides.push({...d,id:d.id+'-解釈',kind:'bullets',title:d.title+'：解釈',body:d.body,table:undefined});}
  }else if(d.kind==='code'){
    const ch=nLines(wrap(d.code,1120,26))*34.5+(d.codeCaption?nLines(wrap(d.codeCaption,1152,22))*29+10:0)+38;
    if(ch+bulletH(d.body||[],1116,27)>460){slides.push({...d,body:[]});if(d.body?.length)slides.push({...d,id:d.id+'-説明',kind:'bullets',title:d.title+'：説明',code:undefined,body:d.body});}else slides.push({...d});
  }else if(d.kind==='bullets'&&bulletH(d.body,1116,d.bodySize||29)>450){
    let group=[],height=0,idx=1;const groups=[];
    for(const b of d.body){const bh=bulletH([b],1116,d.bodySize||29);if(group.length&&height+bh>450){groups.push(group);group=[];height=0;}group.push(b);height+=bh;}if(group.length)groups.push(group);
    for(const group of groups)slides.push({...d,id:d.id+'-'+idx,title:d.title+`（${idx++}/${groups.length}）`,body:group});
  }else slides.push({...d});
}

const indexPage={id:'NAV',section:'索引',kind:'table',title:'相談する論点に応じて、必要なページを選ぶ',body:[],notes:'本編全体を一度に発表することを前提にせず、関連研究・方式・実験・補足へ移動するための索引。',sources:['この資料のページ構成'],foot:'詳細な関連研究・実験索引は別ファイルにも収録',table:{headers:['論点','ページ'],rows:[],widths:[0.64,0.36]}};
slides.splice(2,0,indexPage);
slides.forEach((d,i)=>d.page=i+1);
const sections=['関連研究','四方式の違い','旧重み方式','距離区間方式','全履歴＋状態','直近履歴＋メモリ','全体の到達点','助教への相談','付録'];
function sectionRange(term){const found=slides.filter(d=>d.section?.startsWith(term));if(!found.length)return '—';return `${found[0].page}〜${found.at(-1).page}`;}
const z=slides.filter(d=>d.section==='全体の到達点'||d.section==='助教への相談');
indexPage.table.rows=[['関連研究（R01〜R06）',sectionRange('関連研究')],['四方式と旧重みD1・D2',sectionRange('四方式の違い')+'／'+sectionRange('旧重み方式')],['距離区間・数理・v14対話',sectionRange('距離区間方式')],['全履歴＋状態／直近＋メモリ',sectionRange('全履歴＋状態')+'／'+sectionRange('直近履歴＋メモリ')],['到達点・相談／付録',`${z[0].page}〜${z.at(-1).page}／${sectionRange('付録')}`]];

const p=Presentation.create({slideSize:{width:W,height:H}});
p.theme.colorScheme={name:'Consultation',themeColors:{accent1:'#275C89',accent2:'#68583A',accent3:'#3F694D',bg1:'#FFFFFF',bg2:'#F5F5F5',tx1:INK,tx2:MUTED}};
function sh(s,g,x,y,w,h,fill='#FFFFFF',line=LINE,sw=1){return s.shapes.add({geometry:g,position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:line,width:sw}});}
function tx(s,d,t,x,y,w,h,size=29,{bold=false,color=INK,align='left',role='body',wrapped=true}={}){
  const value=wrapped?(role==='title'?titleWrap(t,w,size):wrap(t,w,size,bold)):String(t),b=sh(s,'rect',x,y,w,h,'#00000000','#00000000',0);
  b.text=value;b.text.typeface=FONT;b.text.fontSize=size;b.text.bold=bold;b.text.color=color;b.text.alignment=align;b.text.verticalAlignment='top';b.text.insets={left:0,right:0,top:0,bottom:0};b.text.wrap=false;
  records.push({kind:'textbox',slide:d.page,id:d.id,role,text:value,textChars:value.length,textLines:nLines(value),fontSize:size,bbox:[x,y,w,h]});
  const need=nLines(value)*size*1.21;
  if(need>h+6)issues.push({id:d.id,role,need,h,text:value});return b;
}
function bullets(s,d,items,x=64,y=188,w=1152,size=29){
  for(const b of items||[]){const val=wrap(b,w-34,size),h=nLines(val)*size*1.32;tx(s,d,'・',x,y,30,h,size,{wrapped:false});tx(s,d,val,x+34,y,w-34,h,size,{wrapped:false});y+=h+17;}
  return y;
}
function table(s,d,y=188){
  const vals=[d.table.headers,...d.table.rows],widths=d.table.widths.map(v=>v*1152),heights=tableRows(d);
  for(let r=0;r<vals.length;r++){
    const row=vals[r].map((v,c)=>wrap(v,widths[c]-32,27,r===0)),t=s.tables.add({rows:1,columns:row.length,left:64,top:y,width:1152,height:heights[r],values:[row]});t.setColumnWidths(widths);
    for(let c=0;c<row.length;c++){const cell=t.getCell(0,c);cell.textStyle.typeface=FONT;cell.text.fontSize=27;cell.text.bold=r===0;cell.text.color=INK;cell.text.alignment='left';cell.text.verticalAlignment='middle';cell.text.wrap=false;cell.textStyle.wrap=false;cell.margins={left:16,right:16,top:8,bottom:8};cell.fill=r===0?'#EFEFEF':'#FFFFFF';cell.borders={top:{style:'solid',fill:LINE,width:0.7},bottom:{style:'solid',fill:LINE,width:0.7},left:{style:'solid',fill:LINE,width:0.7},right:{style:'solid',fill:LINE,width:0.7}};}
    y+=heights[r];
  }
  records.push({kind:'table',slide:d.page,id:d.id,values:vals,bbox:[64,188,1152,heights.reduce((a,b)=>a+b,0)]});
  if(d.body?.length)y=bullets(s,d,d.body,64,y+22,1152,27);
  return y;
}

for(const d of slides){
  const s=p.slides.add();s.background.fill='#FFFFFF';
  tx(s,d,d.section,64,22,1020,25,17,{color:MUTED,role:'section'});
  tx(s,d,`${d.page} / ${slides.length}`,1090,22,126,25,17,{color:MUTED,align:'right',role:'page'});
  tx(s,d,d.title,64,60,1152,104,40,{bold:true,role:'title'});
  sh(s,'rect',64,169,1152,1.2,'#888888','#888888',0);
  let bottom=188;
  if(d.kind==='bullets')bottom=bullets(s,d,d.body,64,188,1152,d.bodySize||29);
  else if(d.kind==='table')bottom=table(s,d);
  else if(d.kind==='formula'){
    for(const f of (Array.isArray(d.formula)?d.formula:[d.formula])){const v=wrap(f,1152,33),h=nLines(v)*46+10;tx(s,d,v,64,bottom,1152,h,33,{role:'formula',wrapped:false});bottom+=h+12;}
    bottom=bullets(s,d,d.body,64,bottom+14,1152,27);
  }else if(d.kind==='code'){
    if(d.codeCaption){const capH=nLines(wrap(d.codeCaption,1152,22))*29;tx(s,d,d.codeCaption,64,bottom,1152,capH,22,{color:MUTED,role:'code caption'});bottom+=capH+10;}
    const code=wrap(d.code,1120,26),h=nLines(code)*34.5;
    sh(s,'rect',64,bottom,1152,h+20,'#FAFAFA','#D0D0D0',0.7);
    tx(s,d,code,80,bottom+8,1120,h+8,26,{role:'saved/input example',wrapped:false});bottom+=h+38;
    bottom=bullets(s,d,d.body,64,bottom,1152,27);
  }else if(d.kind==='split'){
    let high=188;d.columns.forEach((col,i)=>{const x=64+i*592;tx(s,d,col.heading,x,188,560,45,29,{bold:true,role:'column heading'});high=Math.max(high,bullets(s,d,col.body,x,249,560,27));});bottom=high;
    if(d.body?.length)bottom=bullets(s,d,d.body,64,bottom+12,1152,26);
  }else if(d.kind==='flow'){
    const fh=70,gap=17;d.flow.forEach((v,i)=>{const y=188+i*(fh+gap);sh(s,'rect',64,y,740,fh,'#FFFFFF','#888888',1);tx(s,d,v.heading,80,y+6,700,30,25,{bold:true,role:'flow heading'});tx(s,d,v.text,80,y+37,700,31,25,{role:'flow text'});if(i<d.flow.length-1)sh(s,'downArrow',418,y+fh+3,30,12,'#777777','#777777',0);});
    bottom=Math.max(188+d.flow.length*(fh+gap)-gap,bullets(s,d,d.aside||[],840,188,376,26));
  }else throw new Error('Unknown kind '+d.kind+' '+d.id);
  if(d.takeaway){const h=nLines(wrap(d.takeaway,1152,26))*34;tx(s,d,d.takeaway,64,bottom+12,1152,h,26,{bold:true,role:'takeaway'});bottom+=h+12;}
  if(bottom>657)issues.push({id:d.id,role:'content bottom',bottom});
  tx(s,d,d.foot||'出典は発表者ノートを参照',64,682,1060,26,16,{color:MUTED,role:'source'});
  tx(s,d,d.id,1096,682,120,26,16,{color:MUTED,align:'right',role:'slide id',wrapped:false});
  s.speakerNotes.setText(`${d.notes||''}\n\n【画面に示す内容】\n${(d.body||[]).join('\n')}\n\n【出典】\n${(d.sources||[]).map(v=>'・'+v).join('\n')}\n\n【ページID】${d.id} / ${d.page}`);
}

await fs.mkdir(PREVIEW,{recursive:true});await fs.mkdir(VERIFY,{recursive:true});
await fs.writeFile(path.join(HERE,'inspect.ndjson'),records.map(v=>JSON.stringify(v)).join('\n')+'\n');
await fs.writeFile(path.join(VERIFY,'layout_precheck.json'),JSON.stringify(issues,null,2));
await fs.writeFile(path.join(OUT,'slide_data.json'),JSON.stringify(slides,null,2));
if(issues.length&&!process.argv.includes('--allow-layout')){console.log(JSON.stringify(issues,null,2));throw new Error(`${issues.length} layout issues before render`);}

// User-requested copy manuscript and traceable source map.
const manuscript=['# 助教相談用・研究全体の詳細版\n\n2026-12-04。ページIDとPPTXページ番号は一致対応。保存例の抜粋は省略を明記。\n'];
const sourceMap=['# 主要数値・数式・例の出典対応\n','|ページ|ID|主張・図表|追跡先|','|---|---|---|---|'];
for(const d of slides){
  manuscript.push(`## ${String(d.page).padStart(3,'0')} ${d.id} ${d.title}\n\n### スライド本文\n`);
  if(d.formula)manuscript.push((Array.isArray(d.formula)?d.formula:[d.formula]).map(f=>'    '+f).join('\n')+'\n');
  if(d.flow)manuscript.push(d.flow.map(v=>`- **${v.heading}**：${v.text}`).join('\n')+'\n\n'+(d.aside||[]).map(v=>'- '+v).join('\n'));
  if(d.table)manuscript.push('|'+d.table.headers.join('|')+'|\n|'+d.table.headers.map(()=>'---').join('|')+'|\n'+d.table.rows.map(row=>'|'+row.map(v=>v.replaceAll('\n','<br>')).join('|')+'|').join('\n'));
  if(d.code)manuscript.push((d.codeCaption||'')+'\n\n```json\n'+d.code+'\n```');
  if(d.columns)manuscript.push(d.columns.map(v=>`**${v.heading}**\n\n`+v.body.map(t=>'- '+t).join('\n')).join('\n\n'));
  if(d.body?.length)manuscript.push(d.body.map(v=>'- '+v).join('\n'));
  if(d.takeaway)manuscript.push('**'+d.takeaway+'**');
  manuscript.push(`\n### 発表者ノート\n\n${d.notes||''}\n\n### 出典\n\n${(d.sources||[]).map(v=>'- '+v).join('\n')}\n\n---\n`);
  sourceMap.push(`|${d.page}|${d.id}|${d.title.replaceAll('|','／')}|${(d.sources||[]).join('<br>').replaceAll('|','／')}|`);
}
await fs.writeFile(path.join(OUT,'manuscript.md'),manuscript.join('\n\n'));
await fs.writeFile(path.join(OUT,'source_map.md'),sourceMap.join('\n'));
const rids=[...new Set(slides.map(d=>d.research).filter(Boolean))];
const names={R01:'Trajectory Improvement and Reward Learning from Comparative Language Feedback',R02:'PRELUDE／CIPHER: Aligning LLM Agents by Learning Latent Preference from User Edits',R03:'Cooperative Design Optimization through Natural Language Interaction',R04:'SPHERE',R05:'Before You Say It',R06:'BenchPreS',R07:'PrefEval',R08:'LongMemEval',R09:'Lost in Simulation',R10:'AdaPA-Agent / Adaptive Preference Arithmetic'};
const ri=['# 関連研究索引\n\n選定理由はresearch_selection.md。日付は2026-12-04。\n','|ID|論文|PPTXページ|一次資料|','|---|---|---|---|'];
for(const id of rids){const a=slides.filter(d=>d.research===id);ri.push(`|${id}|${names[id]||a[0].title}|${a.map(d=>d.page).join('・')}|${[...new Set(a.flatMap(v=>v.sources.filter(v=>v.startsWith('http'))))].join('<br>')}|`);}
await fs.writeFile(path.join(OUT,'research_index.md'),ri.join('\n'));
const ex=['# 実験索引（全28群）\n\n各実験の分母・履歴・反復・再利用・費用定義は元台帳を併記したexperiment_ledger.csvを参照。\n','|実験ID|名前|本文・付録の参照ページ|主要結果|','|---|---|---|---|'];
const ledger=await readJSON(path.join(ROOT,'doc/presentations/2026-12-08_materials/ledger/experiment_ledger.json'));
const rows=Array.isArray(ledger)?ledger:(ledger.experiments||ledger.rows||[]);
for(const row of rows){const ps=slides.filter(d=>d.experiments?.includes(row.id));ex.push(`|${row.id}|${row.name}|${ps.map(d=>d.page).join('・')||'元台帳参照'}|${(row.finding||'').replaceAll('|','／')}|`);}
await fs.writeFile(path.join(OUT,'experiment_index.md'),ex.join('\n'));
const reviewRows=rows.map(r=>({...r}));for(const r of reviewRows){if(['E04','E05'].includes(r.id))r.date='実行日未記録（設定版名から推測しない）';if(r.id==='E17')r.score_denominator='C2到達29機会、C3到達28機会';}
const csvKeys=Object.keys(rows[0]);const csvCell=v=>'"'+String(v??'').replaceAll('"','""')+'"';
await fs.writeFile(path.join(OUT,'experiment_ledger.csv'),csvKeys.map(csvCell).join(',')+'\n'+reviewRows.map(r=>csvKeys.map(k=>csvCell(r[k])).join(',')).join('\n')+'\n');
await fs.copyFile(path.join(ROOT,'doc/presentations/2026-12-08_materials/ledger/experiment_ledger.csv'),path.join(OUT,'experiment_ledger_source.csv'));
await fs.copyFile(path.join(ROOT,'doc/presentations/2026-12-08_materials/ledger/experiment_ledger.json'),path.join(OUT,'experiment_ledger_source.json'));

const protectedPaths=['doc/presentations/2026-12-08_auto_draft/output.pptx','doc/presentations/2026-12-08_manual_powerpoint_guide.md','doc/presentations/2026-12-08_materials.zip'];
const protection=path.join(VERIFY,'protected_hashes.json');let expected={};try{expected=await readJSON(protection);}catch{}
for(const f of protectedPaths){const h=crypto.createHash('sha256').update(await fs.readFile(path.join(ROOT,f))).digest('hex');if(expected[f]&&expected[f]!==h)throw new Error('Protected source changed: '+f);expected[f]=h;}
await fs.writeFile(protection,JSON.stringify(expected,null,2));
if(process.argv.includes('--precheck')){console.log('Precheck passed: '+slides.length+' slides');process.exit(0);}
const log=path.join(VERIFY,'render_verify_loops.ndjson');let prior='';try{prior=await fs.readFile(log,'utf8');}catch{}const loop=prior.trim()?prior.trim().split('\n').length+1:1;if(loop>3)throw new Error('3-loop render cap reached');
for(let i=0;i<p.slides.items.length;i++){const b=await p.export({slide:p.slides.items[i],format:'png',scale:1});await fs.writeFile(path.join(PREVIEW,`slide-${String(i+1).padStart(3,'0')}.png`),new Uint8Array(await b.arrayBuffer()));}
await fs.appendFile(log,JSON.stringify({loop,slides:slides.length,rendered:slides.length,time:new Date().toISOString()})+'\n');
try{const b=await PresentationFile.exportPptx(p);await b.save(path.join(OUT,'output.pptx'));}catch(err){console.error(err.stack);process.exit(1);}
console.log(`Saved ${slides.length} slides: ${path.join(OUT,'output.pptx')}`);
