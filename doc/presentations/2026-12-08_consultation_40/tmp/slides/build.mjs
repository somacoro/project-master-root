import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {Presentation,PresentationFile} from '@oai/artifact-tool';
import {Canvas} from 'skia-canvas';
import {intro,research,comparison,outro} from './root_content.mjs';

const HERE=path.dirname(fileURLToPath(import.meta.url));
const OUT=path.resolve(HERE,'../..'), ROOT=path.resolve(OUT,'../../..');
const EVD=path.join(OUT,'evidence'), PREVIEW=path.join(HERE,'preview'), VERIFY=path.join(HERE,'verification');
await Promise.all([PREVIEW,VERIFY].map(p=>fs.mkdir(p,{recursive:true})));
const readJSON=async f=>JSON.parse(await fs.readFile(f,'utf8'));
const old=await readJSON(path.join(OUT,'../2026-12-08_consultation_review/slide_data.json'));
const methods=await readJSON(path.join(EVD,'methods_old_distance.json'));
const state=await readJSON(path.join(EVD,'methods_state_memory.json'));
const appendix=await readJSON(path.join(EVD,'appendix_spoken.json'));
const main=[...intro,...research,comparison,...methods,...state,...outro];
if(main.length!==39||appendix.length!==34)throw new Error(`Wrong counts ${main.length}/${appendix.length}`);
const slides=[...main,...appendix].map((d,i)=>({...d,origin_id:d.id||`ROOT${i}`,id:i<39?`M${String(i+1).padStart(2,'0')}`:d.id,page:i+1,part:i<39?'本編':'付録'}));
for(const d of slides){
  if(d.code)d.code=d.code.replaceAll('落ち着きます\n。','落ち着きます。').replaceAll('落ち着きます\n"','落ち着きます"');
  d.references=[...new Set(d.references||d.sources||[])];
  if(!d.spoken?.trim())throw new Error('Missing spoken '+d.id);
  d.notes_full=`① 話す説明\n${d.spoken.trim()}\n\n② 参照用の出典・実装注記（読み上げ不要）\n${d.references.map(s=>'・'+s).join('\n')}\nページID：${d.id}／新版${d.page}ページ\n旧ページ：${(d.old_pages||[]).join('・')}`;
}
const FONT='Hiragino Sans W3',INK='#111111',MUTED='#555555',LINE='#B8B8B8';
const ctx=new Canvas(1,1).getContext('2d'),segmenter=new Intl.Segmenter('ja',{granularity:'word'});
const records=[],issues=[],bottoms=[];
const protectedWords=['利用者役','敷地対角長','場合','現行','選好','反証','受容区間','距離区間','配置候補','制限制御','採点分母','固有機会','崩れなかった','両立不能','扱わない','示さない','なかった','H3=0','上限80','7〜25項目'];
const protectedRE=new RegExp('('+protectedWords.join('|')+')','g');
function tokensFor(input){
  const raw=input.split(protectedRE).flatMap(t=>protectedWords.includes(t)?[t]:[...segmenter.segment(t)].map(x=>x.segment));
  const a=[];let open='',quoted=false;
  for(const t of raw){if(!t)continue;if(t==='"'){if(quoted&&a.length){a[a.length-1]+=t;quoted=false;}else{open+=t;quoted=true;}continue;}if(/^[（「『【(\[{]+$/.test(t)){open+=t;continue;}const v=open+t;open='';if(/^[、。）」』】)\]}，,％%]/.test(v)&&a.length)a[a.length-1]+=v;else a.push(v);}
  if(open)a.push(open);return a;
}
function widthOf(s,size,bold=false){ctx.font=`${bold?'bold ':''}${size}px "${FONT}"`;return ctx.measureText(s).width;}
function wrap(txt,width,size,bold=false){
  const lines=[];
  for(const input of String(txt).split('\n')){
    const tokens=tokensFor(input);let line='';
    for(const token of tokens){
      if(widthOf(line+token,size,bold)>width-8&&line){
        if(/^[、。）」』】％%]/.test(token)&&widthOf(line+token,size,bold)<=width){line+=token;continue;}
        lines.push(line.trimEnd());line='';
      }
      if(widthOf(token,size,bold)>width-8){
        for(const c of token){if(widthOf(line+c,size,bold)>width-8&&line){lines.push(line.trimEnd());line='';}line+=c;}
      }else line+=(line?token:token.trimStart());
    }
    lines.push(line.trimEnd());
  }
  return lines.join('\n');
}
const nl=s=>String(s).split('\n').length;
function titleWrap(t){
  let value=wrap(t,1152,40,true),parts=value.split('\n');
  if(parts.length!==2||widthOf(parts[1],40,true)>440)return value;
  const a=tokensFor(String(t)),opts=[];
  for(let i=1;i<a.length;i++){
    const left=a.slice(0,i).join(''),right=a.slice(i).join('');
    if(/^[、。）」』】]/.test(right))continue;
    const wa=widthOf(left,40,true),wb=widthOf(right,40,true);
    if(Math.max(wa,wb)>1144)continue;
    opts.push({text:left+'\n'+right,score:Math.abs(wa-wb)-(/[：／、]$/.test(left)?150:0)});
  }
  opts.sort((x,y)=>x.score-y.score);return opts[0]?.text||value;
}
const p=Presentation.create({slideSize:{width:1280,height:720}});
p.theme.colorScheme={name:'Consultation',themeColors:{accent1:'#333333',accent2:'#666666',accent3:'#999999',bg1:'#FFFFFF',bg2:'#F5F5F5',tx1:INK,tx2:MUTED}};
function shape(s,g,x,y,w,h,fill='#FFFFFF',line=LINE,sw=1){return s.shapes.add({geometry:g,position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:line,width:sw}});}
function text(s,d,t,x,y,w,h,size=28,opt={}){
  const {bold=false,color=INK,align='left',role='body',wrapped=true}=opt;
  const value=wrapped?wrap(t,w,size,bold):String(t),b=shape(s,'rect',x,y,w,h,'#00000000','#00000000',0);
  b.text=value;b.text.typeface=FONT;b.text.fontSize=size;b.text.bold=bold;b.text.color=color;b.text.alignment=align;b.text.verticalAlignment='top';b.text.insets={left:0,right:0,top:0,bottom:0};b.text.wrap=false;
  records.push({kind:'textbox',slide:d.page,id:d.id,role,text:value,textChars:value.length,textLines:nl(value),fontSize:size,bbox:[x,y,w,h]});
  const need=nl(value)*size*1.21;if(need>h+6)issues.push({id:d.id,origin:d.origin_id,role,need,h,text:value});
  return b;
}
function bullets(s,d,items,x,y,w,size=28,gap=13){
  for(const b of items||[]){const v=wrap(b,w-32,size),h=nl(v)*size*1.29;text(s,d,'・',x,y,30,h,size,{wrapped:false});text(s,d,v,x+32,y,w-32,h,size,{wrapped:false});y+=h+gap;}
  return y-(items?.length?gap:0);
}
function formula(s,d,items,x,y,w){
  for(const f of Array.isArray(items)?items:items?[items]:[]){const v=wrap(f,w,32),h=nl(v)*42;text(s,d,v,x,y,w,h,32,{role:'formula',wrapped:false});y+=h+13;}
  return y;
}
function table(s,d,t,x,y,w,size=27){
  const vals=[t.headers,...t.rows],widths=t.widths.map(n=>n*w),ystart=y;
  for(let r=0;r<vals.length;r++){
    const row=vals[r].map((v,c)=>wrap(v,widths[c]-28,size,r===0));
    const h=Math.max(...row.map(n=>nl(n)))*size*1.29+16;
    const tbl=s.tables.add({rows:1,columns:row.length,left:x,top:y,width:w,height:h,values:[row]});tbl.setColumnWidths(widths);
    for(let c=0;c<row.length;c++){
      const cell=tbl.getCell(0,c);cell.textStyle.typeface=FONT;cell.text.fontSize=size;cell.text.bold=r===0;cell.text.color=INK;cell.text.alignment='left';cell.text.verticalAlignment='middle';cell.text.wrap=false;cell.textStyle.wrap=false;cell.margins={left:14,right:14,top:8,bottom:8};cell.fill=r===0?'#EFEFEF':'#FFFFFF';cell.borders={top:{style:'solid',fill:LINE,width:.7},bottom:{style:'solid',fill:LINE,width:.7},left:{style:'solid',fill:LINE,width:.7},right:{style:'solid',fill:LINE,width:.7}};
      records.push({kind:'tablecell',slide:d.page,id:d.id,role:r===0?'table header':'table cell',text:row[c],textChars:row[c].length,textLines:nl(row[c]),fontSize:size,bbox:[x+widths.slice(0,c).reduce((a,b)=>a+b,0),y,widths[c],h]});
    }
    y+=h;
  }
  records.push({kind:'table',slide:d.page,id:d.id,role:'editable table',values:vals,bbox:[x,ystart,w,y-ystart]});return y;
}
function code(s,d,value,caption,x,y,w){
  if(caption){const v=wrap(caption,w,21),h=nl(v)*27;text(s,d,v,x,y,w,h,21,{role:'example caption',color:MUTED,wrapped:false});y+=h+8;}
  const v=wrap(value,w-28,27),h=nl(v)*32.5;
  shape(s,'rect',x,y,w,h+16,'#FAFAFA','#D0D0D0',.7);text(s,d,v,x+14,y+6,w-28,h+6,27,{role:'saved example',wrapped:false});return y+h+16;
}
function content(s,d,x=64,y=180,w=1152){
  if(d.lead?.length)y=bullets(s,d,d.lead,x,y,w,27,10)+18;
  if(d.kind==='flow'){
    let fy=y;const boxW=740,boxH=78,gap=13;
    for(const [i,v]of d.flow.entries()){
      shape(s,'rect',x,fy,boxW,boxH,'#FFFFFF','#888888',1);
      text(s,d,v.heading,x+14,fy+5,boxW-28,34,27,{bold:true,role:'flow heading'});
      text(s,d,v.text.replaceAll('\n','・'),x+14,fy+41,boxW-28,34,27,{role:'flow detail'});
      if(i<d.flow.length-1)shape(s,'downArrow',x+355,fy+boxH+2,30,10,'#777777','#777777',0);fy+=boxH+gap;
    }
    y=Math.max(fy-gap,bullets(s,d,d.aside||[],840,y,376,27,15));
  }else if(d.kind==='split'){
    const cw=(w-40)/2;let high=y;
    d.columns.forEach((c,i)=>{
      const cx=x+i*(cw+40),heading=wrap(c.heading,cw,29,true),hh=nl(heading)*37;
      text(s,d,heading,cx,y,cw,hh,29,{bold:true,role:'column heading',wrapped:false});let cy=y+hh+15;
      if(c.formula)cy=formula(s,d,c.formula,cx,cy,cw)+10;
      if(c.table)cy=table(s,d,c.table,cx,cy,cw,27)+15;
      if(c.code)cy=code(s,d,c.code,c.codeCaption,cx,cy,cw)+15;
      if(c.caption){const v=wrap(c.caption,cw,27),h=nl(v)*35;text(s,d,v,cx,cy,cw,h,27);cy+=h+12;}
      if(c.body?.length)cy=bullets(s,d,c.body,cx,cy,cw,27,12);
      high=Math.max(high,cy);
    });y=high;
  }else{
    if(d.formula)y=formula(s,d,d.formula,x,y,w)+3;
    if(d.table)y=table(s,d,d.table,x,y,w,27)+18;
    if(d.code)y=code(s,d,d.code,d.codeCaption,x,y,w)+18;
  }
  if(d.body?.length)y=bullets(s,d,d.body,x,y+(d.kind==='split'?15:0),w,d.kind==='bullets'?28:27,13);
  if(d.takeaway){const v=wrap(d.takeaway,w,27),h=nl(v)*35;text(s,d,v,x,y+15,w,h,27,{bold:true,role:'takeaway',wrapped:false});y+=h+15;}
  return y;
}
for(const d of slides){
  const s=p.slides.add();s.background.fill='#FFFFFF';
  text(s,d,`${d.part}｜${d.section}`,64,22,1010,24,17,{color:MUTED,role:'section'});
  text(s,d,`${d.page} / 73`,1090,22,126,24,17,{color:MUTED,align:'right',role:'page'});
  text(s,d,titleWrap(d.title),64,56,1152,104,40,{bold:true,role:'title',wrapped:false});
  shape(s,'rect',64,165,1152,1.2,'#888888','#888888',0);
  const bottom=content(s,d);bottoms.push({id:d.id,origin:d.origin_id,page:d.page,bottom});
  if(bottom>661)issues.push({id:d.id,origin:d.origin_id,role:'content bottom',bottom});
  text(s,d,d.foot||'出典は発表者ノートを参照',64,682,1060,25,16,{color:MUTED,role:'source'});
  text(s,d,d.id,1096,682,120,25,16,{color:MUTED,align:'right',role:'id',wrapped:false});
  s.speakerNotes.setText(d.notes_full);
}
await fs.writeFile(path.join(OUT,'slide_data.json'),JSON.stringify(slides,null,2));
await fs.writeFile(path.join(HERE,'inspect.ndjson'),records.map(x=>JSON.stringify(x)).join('\n')+'\n');
await fs.writeFile(path.join(VERIFY,'layout_precheck.json'),JSON.stringify({issues,bottoms},null,2));
if(issues.length){console.log(JSON.stringify(issues,null,2));throw new Error(`${issues.length} layout issues before render`);}

function markdownContent(d){
  const a=[];
  if(d.lead)a.push(d.lead.map(x=>'- '+x).join('\n'));
  if(d.formula)a.push('```text\n'+(Array.isArray(d.formula)?d.formula:[d.formula]).join('\n')+'\n```');
  if(d.flow)a.push(d.flow.map(x=>`- **${x.heading}**：${x.text}`).join('\n')+'\n\n'+(d.aside||[]).map(x=>'- '+x).join('\n'));
  if(d.table)a.push('|'+d.table.headers.join('|')+'|\n|'+d.table.headers.map(()=>'---').join('|')+'|\n'+d.table.rows.map(r=>'|'+r.map(x=>String(x).replaceAll('|','／').replaceAll('\n','<br>')).join('|')+'|').join('\n'));
  if(d.code)a.push((d.codeCaption||'')+'\n\n```json\n'+d.code+'\n```');
  if(d.columns)for(const col of d.columns)a.push('**'+col.heading+'**\n\n'+markdownContent(col));
  if(d.caption)a.push(d.caption);
  if(d.body?.length)a.push(d.body.map(x=>'- '+x).join('\n'));
  if(d.takeaway)a.push('**'+d.takeaway+'**');
  return a.join('\n\n');
}
const manuscript=['# 助教相談・12/8報告用 再構成版\n\n本編39枚＋付録34枚、合計73枚。2026-12-04作成。画面・口語ノートは同じ元データから生成しています。\n'];
for(const d of slides)manuscript.push(`## ${String(d.page).padStart(3,'0')} ${d.id} ${d.title}\n\n旧ページ：${d.old_pages.join('・')}\n\n### スライド本文\n\n${markdownContent(d)}\n\n### スピーカーノート全文\n\n\`\`\`text\n${d.notes_full}\n\`\`\`\n\n---\n`);
await fs.writeFile(path.join(OUT,'manuscript.md'),manuscript.join('\n'));
const index=['# ページ索引\n\n本編39枚／付録34枚。付録は旧83〜116の順序を維持しています。\n','|新版|ID|部|タイトル|旧ページ|','|---|---|---|---|---|'];
for(const d of slides)index.push(`|${d.page}|${d.id}|${d.part}|${d.title}|${d.old_pages.join('・')}|`);
await fs.writeFile(path.join(OUT,'page_index.md'),index.join('\n')+'\n');
const mapping=['# 旧116枚から新版73枚への対応\n\n本編は説明の重複を統合しています。付録34枚は1対1で保持しています。詳細な保存キーは旧資料と別資料にも残しています。\n','|旧ページ|旧ID・タイトル|新版ページ・ID|扱い|','|---|---|---|---|'];
const unmapped=[];
for(const o of old){const targets=slides.filter(d=>d.old_pages.includes(o.page));if(!targets.length)unmapped.push(o);mapping.push(`|${o.page}|${o.id} ${o.title}|${targets.map(d=>d.page+' '+d.id).join('／')||'未対応'}|${o.page>=83?'付録を保持':targets.length?'要点・条件・結果を統合':'未対応'}|`);}
await fs.writeFile(path.join(OUT,'old_to_new.md'),mapping.join('\n')+'\n');
await fs.writeFile(path.join(VERIFY,'unmapped_pages.json'),JSON.stringify(unmapped,null,2));
if(unmapped.length)throw new Error('Old pages unmapped: '+unmapped.map(d=>d.page));
const sources=['# 出典対応\n\n旧原稿と保存結果への参照を保持しています。ここでの作業は既存資料の再構成です。\n','|新版|ID|内容|参照・実装対応|','|---|---|---|---|'];
for(const d of slides)sources.push(`|${d.page}|${d.id}|${d.title}|${d.references.map(x=>x.replaceAll('|','／').replaceAll('\n','<br>')).join('<br>')}|`);
await fs.writeFile(path.join(OUT,'source_map.md'),sources.join('\n')+'\n');
const ri=['# 関連研究索引\n\n本編10本・13枚。CIPHER・SPHERE・Before You Say Itを各2枚、他7本を各1枚。付録の既存補足は維持しています。\n','|研究ID|本編ページ|タイトル|付録補足|','|---|---|---|---|'];
for(const id of [...new Set(main.map(d=>d.research).filter(Boolean))]){const m=slides.filter(d=>d.part==='本編'&&d.research===id),a=slides.filter(d=>d.part==='付録'&&d.research===id);ri.push(`|${id}|${m.map(d=>d.page).join('・')}|${m[0].title}|${a.map(d=>d.page).join('・')||'—'}|`);}
await fs.writeFile(path.join(OUT,'research_index.md'),ri.join('\n')+'\n');
for(const f of ['saved_examples.json','appendix_saved_examples.md'])await fs.copyFile(path.join(OUT,'../2026-12-08_consultation_review',f),path.join(OUT,f));
const protection=path.join(VERIFY,'protected_hashes.json');let hashes={};try{hashes=await readJSON(protection);}catch{}
for(const f of ['2026-12-08_consultation_review/output.pptx','2026-12-08_consultation_review/manuscript.md','2026-12-08_consultation_review/slide_data.json','2026-12-08_consultation_review_check.md','2026-12-08_materials.zip']){
  const abs=path.join(OUT,'..',f),h=crypto.createHash('sha256').update(await fs.readFile(abs)).digest('hex');if(hashes[f]&&hashes[f]!==h)throw new Error('Original changed '+f);hashes[f]=h;
}
await fs.writeFile(protection,JSON.stringify(hashes,null,2));
if(process.argv.includes('--precheck')){console.log('Precheck passed:39 main +34 appendix');process.exit(0);}
const logfile=path.join(VERIFY,'render_verify_loops.ndjson');let prev='';try{prev=await fs.readFile(logfile,'utf8');}catch{}
const loop=prev.trim()?prev.trim().split('\n').length+1:1;if(loop>3)throw new Error('3 render loops exhausted');
await fs.appendFile(logfile,JSON.stringify({loop,started:new Date().toISOString(),slides:slides.length})+'\n');
const previousPreviewHashes={};
for(let i=1;i<=73;i++){const f=`slide-${String(i).padStart(3,'0')}.png`;try{previousPreviewHashes[f]=crypto.createHash('sha256').update(await fs.readFile(path.join(PREVIEW,f))).digest('hex');}catch{}}
await fs.writeFile(path.join(VERIFY,`before_loop_${loop}_preview_hashes.json`),JSON.stringify(previousPreviewHashes,null,2));
for(let i=0;i<slides.length;i++){
  const b=await p.export({slide:p.slides.items[i],format:'png',scale:1});await fs.writeFile(path.join(PREVIEW,`slide-${String(i+1).padStart(3,'0')}.png`),new Uint8Array(await b.arrayBuffer()));
  if((i+1)%10===0)console.log(`Rendered ${i+1}/73`);
}
const pptx=await PresentationFile.exportPptx(p);await pptx.save(path.join(OUT,'output.pptx'));
console.log(`Saved39 main +34 appendix: ${path.join(OUT,'output.pptx')}`);
