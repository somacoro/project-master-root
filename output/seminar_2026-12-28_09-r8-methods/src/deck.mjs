/* Rebuild in the seminar directory. Geometry in CSS px. Typography in pt. */
import fs from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {createRequire} from "node:module";
import {execFileSync} from "node:child_process";
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');process.chdir(root);
const tools=process.env.SKILL_DIR+'/container_tools/';
const {defineLayoutSlot,fillLayoutSlot,addSlideNumber}=await import(tools+'native_layout_slots.mjs');
const {makeSpeakerNotesParagraphs,finalizePresentation}=await import(tools+'artifact_tool_utils.mjs');
const req=createRequire(root+'/work/runtime.cjs');
const {Presentation,PresentationFile}=await import(req.resolve('@oai/artifact-tool'));
const F='Hiragino Sans';
// Typographic grid, native tables and site drawings adapted from the 22 Dec seminar source.
const N='#102F4B', C='#15191D', M='#344650', T='#006B62', X=T, Y='#6C4189', B='#125DA7', O='#B4430B', W='#FFFFFF',L='#E4F4EF',H='#F1F6F8',L2='#E7F1FA';
const sourceDeck=path.join(root,'work','reference.pptx');
const fontPolicy={basis:'reference',families:[F],referencePath:sourceDeck,referenceSha256:'679594ec3203263ed79804575734d86c63058b0e999a06ffde2f582c5f3e376e'};
const P=Presentation.create({slideSize:{width:1280,height:720}});
const pos=(left,top,width,height)=>({left,top,width,height});
const sty=(pt,color=C,bold=false,alignment='left',more={})=>({typeface:F,fontSize:pt+'pt',bold,color,alignment,verticalAlignment:'middle',wrap:'none',autoFit:'none',insets:{left:0,top:0,right:0,bottom:0},...more});
const read=async f=>JSON.parse(await fs.readFile('assets/'+f+'.json','utf8'));
const D={...await read('layouts'),...await read('examples')},Q=await read('quotes'),R=await read('checked');
const bib=await read('first-citations');
const master=P.masters.add('研究内容'),lay=P.layouts.add('本文と補足');lay.setParentLayoutId(master.id);
const cm=P.masters.add('表紙'),cl=P.layouts.add('題目');cl.setParentLayoutId(cm.id);
const slot=(l,name,type,index,p,style)=>defineLayoutSlot(l,{name,type,index,position:p,style});
const title=slot(lay,'Title','title',0,pos(54,43,1176,65),sty(31.5,N,true));
const sub=slot(lay,'Subtitle','subtitle',1,pos(56,112,1170,45),sty(18,M));
const source=slot(lay,'Source','body',2,pos(56,669,1108,36),sty(11,M));
const sec=slot(lay,'Section','body',3,pos(56,10,1168,31),sty(13,T,true));
const cover=slot(cl,'Title','title',0,pos(35,173,1210,202),sty(42,N,true,'center'));
addSlideNumber(master,{position:pos(1166,668,58,38),style:sty(14,N,true,'right')});
const slides=[],tables=[],mapGroups=[],sizing=[];let s,sl,id=0;
function widthcheck(v,w,pt,loc) {
 for(let str of v.split('\n')){
 const est=[...str].reduce((ss,c)=>ss+(/[,. :!iIlt]/.test(c)?.31:/[A-Za-z0-9()/%+\-²]/.test(c)?.60:1),0)*pt*4/3;
 if(est>w*1.008)sizing.push([id,loc,Math.ceil(est-w),str]);
 }
}
function page(section,t,subtitle,src) {
 if(!sl?.cues && id)throw Error('notes '+id);
 if(/[。.]\s*$/.test(t)||/[。.]\s*$/.test(subtitle))throw Error('heading '+t);
 id++;s=P.slides.add({layoutId:id===1?cl.id:lay.id});s.background.fill=id===1?'#F1F7F6':W;
 const credit=bib[id],foot=credit?credit.lines.join('\n'):src.split('　　').slice(1).join('　　');
 sl={id,title:t,subtitle,section,foot,ref:src,quotes:[],fig:[]};slides.push(sl);
 fillLayoutSlot(s,id===1?cover:title,t);
 if(id!==1){fillLayoutSlot(s,sub,subtitle);
 const footbox=fillLayoutSlot(s,source,foot);
 if(credit){
    footbox.position=pos(56,credit.top,1128,credit.h);
    // Align wrapped references with the author's name and separate the works.
    footbox.text.set(credit.lines.map((row,i)=>({
      marginLeft:i>0&&!row.startsWith('[') ? 29*12700 : 0,
      indent:0,spaceBefore:i>0&&row.startsWith('[')?(id===4?250:id===5?450:200):0,spaceAfter:0,
      runs:[row]
    })));
    footbox.text.style=sty(11,M);
    for(const row of credit.lines){
      const label=row.match(/^\[\d+\]/)?.[0];
      if(label){
       const token=footbox.text.getRange(foot.lastIndexOf(row),label.length);
       token.color=N;token.bold=true;
      }
    }
 }
 fillLayoutSlot(s,sec,section);
 widthcheck(t,1176,31.5,'title');widthcheck(subtitle,1170,18,'sub');widthcheck(foot,credit?1128:1108,11,'foot')}
}
// Formula geometry is in slide pixels. An editable Office equation and a TeX fallback share one tree.
const eqs=JSON.parse(await fs.readFile('work/formula/list.json','utf8'));
function eq(key,x,y,w,h,pt,align='center'){
  const f=eqs[key]; if(!f)throw Error(key);
  const [nw,nh]=f.sizeEm.map(a=>a*pt*4/3);
  if(nw>w+1||nh>h+1)throw Error('Formula area '+[key,nw,nh,w,h]);
  const fx=align==='left'?x:x+(w-nw)/2,fy=y+(h-nh)/2;
  sl.math??=[];sl.math.push({key,x,y,w,h,fx,fy,nw,nh,pt,align});
  const ph=s.shapes.add({name:'Equation '+key,geometry:'textbox',position:pos(x,y,w,h),fill:'none',line:{fill:'none',width:0}});
  ph.text='';ph.text.style=sty(pt,N,false,align);
}


function note(cues,refs=[]){
 if(sl.math?.length)refs=[...refs,...sl.math.map(u=>'再編集用 LaTeX　'+eqs[u.key].latex)];
 sl.cues=Array.isArray(cues)?cues:[cues];sl.sources=[sl.ref?'修士論文09-r8　'+sl.ref:'渡邊聡磨『複数人の自然言語対話に基づく個人別の選好推定と広場の配置設計支援』第9稿修正版8、表紙、1.2節、8章。',...refs];
 s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:sl.cues,sources:sl.sources})
}
function quote(key,v=Q[key]){if(!Q[key]?.includes(v.replaceAll('\n','')))throw Error('quote '+key+' '+v);sl.quotes.push({key,text:v.replaceAll('\n','')});return '「'+v+'」'}
function tx(x,y,w,h,v,pt=18,c=C,b=false,align='left',nm='本文',more={}){
 if(nm==='Panel heading'&&/[。.]\s*$/.test(v))throw Error(v);
 widthcheck(v,w,pt,nm);
 const q=s.shapes.add({name:nm,geometry:'textbox',position:pos(x,y,w,h),fill:'none',line:{fill:'none',width:0}});
 q.text=v;q.text.style=sty(pt,c,b,align,more);return q;
}
const head=(x,y,w,v,pt=19,c=N,align='left')=>tx(x,y,w,41,v,pt,c,true,align,'Panel heading');
const mid=(x,y,w,v,pt=18,c=C,b=false,h=42)=>tx(x,y,w,h,v,pt,c,b,'center');
const line=(x,y,w,v,pt=18,c=C,b=false,h=43)=>tx(x,y,w,h,v,pt,c,b);
const end=(v,y=585,pt=19)=>tx(56,y,1168,68,v,pt,T,true,'center','結論');
function shape(g,x,y,w,h,fill,stroke='none',sw=0,name='図形',extra={}){return s.shapes.add({name,geometry:g,position:pos(x,y,w,h),fill,line:{style:'solid',fill:stroke,width:sw},...extra})}
function tb(x,y,ws,hs,rows,{pt=17,hp=16,right=[],center=[],bold=[0],hi=[],inks={},pad=13,noHeader=false}={}){
 const w=ws.reduce((a,b)=>a+b),h=hs.reduce((a,b)=>a+b);
 if(w+x>1232||h+y>665||hs.length!==rows.length)throw Error('Table '+id);
 const t=s.tables.add({rows:rows.length,columns:ws.length,left:x,top:y,width:w,height:h,columnWidths:ws,values:rows});
 tables.push(id);t.styleOptions={headerRow:false,bandedRows:false,firstColumn:false};
 for(let i=0;i<rows.length;i++){
 t.rows[i].height=hs[i];
 for(let j=0;j<ws.length;j++){
 const cell=t.getCell(i,j),key=i+','+j,em=hi.includes(i),color=inks[key]||((typeof inks[j]==='string')?inks[j]:null);
 cell.fill=noHeader?(j===0?L:'#F3FAF8'):i===0?N:em?L:i%2===0?H:W;cell.anchor='center';cell.margins={left:pad,right:pad,top:2,bottom:2};
 cell.text.style=sty(i?pt:hp,noHeader?(j===0?T:N):!i?W:color||(em?T:C),(!i&&!noHeader)||bold.includes(j)||!!color||em,right.includes(j)?'right':center.includes(j)?'center':'left');
 let edge={style:'solid',width:.7,fill:W};cell.borders={top:edge,bottom:{...edge,fill:'#BFD2D9'},left:edge,right:edge};
 widthcheck(rows[i][j],ws[j]-pad*2,i?pt:hp,'table '+key)
 }}
 return t;
}
function pair(x,y,w,label,body,{c=N,pt=18,h=90,sz=19}={}){
 head(x,y,w,label,sz,c);tx(x,y+47,w,h,body,pt,C,false,'left','説明',{verticalAlignment:'top'});
}
function block(y,index,lead,body,c=T){
 tx(56,y+1,99,68,index,index.startsWith('RQ')?23:29,c,true);
 head(163,y,1060,lead,20,N);tx(163,y+47,1060,80,body,17.5,C,false,'left','説明',{verticalAlignment:'top'});
}
function plan(key,left,top,width,opt={}){
 const {add=[],move=[],focus=[],ghost=null,east=false,words=[],remove=null,tablemark=false}=opt;
 const d=D[key],isL=key.startsWith('L'),hh=isL?26:41.5,k=width/(isL?32:42.5),X=x=>left+k*x,Y=y=>top+(hh-y)*k;
 const prefix='配置_'+key+'_';let index=0;
 // Site, editable ground polygons, scaled plant/furniture symbols and change annotations share
 // one coordinate frame. Labels sit inside open areas. Highlight rings intentionally encircle the edit.
 const obj=(g,x,y,w,h,f,l='none',lw=0,n='物体',more={})=>shape(g,x,y,w,h,f,l,lw,prefix+(++index)+'_'+n,more);
 function pathShape(ps,fill,stroke,lw,close,tag,dashed=false){
  const xs=ps.map(p=>X(p[0])),ys=ps.map(p=>Y(p[1])),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(.15,Math.max(...xs)-x),h=Math.max(.15,Math.max(...ys)-y);
  const cmds=ps.map((p,i)=>({[i?'lineTo':'moveTo']:{x:xs[i]-x,y:ys[i]-y}}));if(close)cmds.push({close:true});
  obj('custom',x,y,w,h,fill,stroke,lw,tag,{customPaths:[{width:w,height:h,commands:cmds}],line:{fill:stroke,width:lw,style:dashed?'dashed':'solid'}});
 }
 function area(a,f,stroke,lw,n){obj('rect',X(a[0]),Y(a[3]),k*(a[2]-a[0]),k*(a[3]-a[1]),f,stroke,lw,n)}
 const ring=(x,y,r,col,tag)=>obj('ellipse',X(x)-r*k,Y(y)-r*k,2*r*k,2*r*k,'none',col,2.4,tag);
 pathShape(d.boundary,'#F0F5F7',N,2,true,'敷地');
 if(d.lawn)area(d.lawn,'#C4EAD6','#4B9C78',1.4,'芝生');
 if(d.pave)area(d.pave,'#FFDCAB','#B96820',1.4,'舗装');
 if(d.facility?.length)pathShape(d.facility,'#90A4B4','none',0,true,'施設');
 if(d.roof)area(d.roof,'#FFDBAC',O,2,'屋根');
 if(isL||east)pathShape([[isL?16:21.25,0],[isL?16.001:21.251,hh]],'none','#5D7185',1.6,false,'東西境界',true);
 for(const [x,y,w,h] of d.stages||[])obj('rect',X(x-w/2),Y(y+h/2),k*w,k*h,'#9DABBF',N,1.7,'ステージ');
 const rad=k*(isL?.69:.74);
 d.trees.forEach(([x,y])=>obj('ellipse',X(x)-rad,Y(y)-rad,rad*2,rad*2,'#77B6A8','#256A5B',.95,'既存樹木'));
 d.addedTrees.forEach(([x,y])=>obj('diamond',X(x)-k*1.08,Y(y)-k*1.08,k*2.16,k*2.16,'#087664','#004B49',.7,'新植'));
 if(ghost){const [gx,gy]=ghost;obj('rect',X(gx)-k*1.4,Y(gy)-k*.61,2.8*k,1.22*k,'none',B,2,'移動前',{line:{fill:B,width:2.2,style:'dashed'}});
 if(isL){
 pathShape([[14,19],[14,14.5],[26.9,4.4],[29,2]],'none',B,2.35,false,'移動の向き');
 pathShape([[27.3,2.6],[29.2,1.8],[28.7,3.8]],B,B,1,true,'矢印の先端');
 }}
 for(const [x,y,w,h] of d.tables||[]){obj('rect',X(x-w/2),Y(y+h/2),k*w,k*h,'#FFFFFF',N,1.55,'テーブル');if(tablemark)ring(x,y,1.85,O,'追加位置')}
 d.benches.forEach(([x,y,w,h],i)=>{
 let sc=isL?1.37:1.26;const a=Math.max(5,k*w*sc),b=Math.max(5,k*h*sc);
 const col=move.includes(i)||focus.includes(i)?B:add.includes(i)?'#D74808':N;
 let mark=obj('rect',X(x)-a/2,Y(y)-b/2,a,b,col,W,.65,move.includes(i)?'移動先':add.includes(i)?'追加ベンチ':'ベンチ');
 if(d.rotations[i])mark.position.rotation=d.rotations[i];
 if(focus.includes(i)||move.includes(i)||add.includes(i))ring(x,y,isL?1.86:2.00,col,'変更箇所')
 });
 if(remove){const [x,y]=remove;for(const t of [-1,1])pathShape([[x-.95,y-.95*t],[x+.95,y+.95*t]],'none','#A42137',2.5,false,'撤去位置')}
 for(const [x,y,v,w=154,col=T,pt=14] of words){
 const h=v.includes('\n')?60:33;tx(X(x)-w/2,Y(y)-h/2,w,h,v,pt,col,true,'center',prefix+(++index)+'_注記');
 }
 sl.fig.push(key);mapGroups.push({id,prefix,key,label:(opt.label||key)+'　'+(d.shown===null?'説明用の配置例':d.shown?'提示済み':'未提示')+'　'+d.sourceTag,scale:k,left,top,width});
}
const lawn=(v='727.5',pt=15)=>[[21.5,20.5,'芝生\n'+v+' m²',165,T,pt]];
const lng=[[14.2,20.5,'芝生\n351 m²',91,T,13]];
function trio(arr,{y=163,size=298,cap=17,capy=0}={}){
 const ltr=arr[0][0].startsWith('L');const py=y+52;
 for(const [i,[key,title,caption,opt={},c=N]] of arr.entries()){
  const x=56+396*i,ww=376;head(x,y,ww,title,18,c,'center');
  plan(key,x+(ww-size)/2,py,size,{...opt,label:title});
  mid(x,capy||py+size*(ltr?26/32:41.5/42.5)+11,ww,caption,cap,C,true,caption.includes('\n')?68:40)
 }
}
const intro='研究背景',meth='提案手法',test='実験設計と発話の解釈',control='RQ2　統制比較',dia='RQ3　本人役との対話',retro='RQ3　保存履歴の再分析',rev='RQ3　提案方式による対話',disc='考察と結論';
const supp=(n,v)=>'補足 '+n+'　'+v;
const loc1='[1] 境南ふれあい広場公園の近似環境。武蔵野市環境部緑のまち推進課「境南ふれあい広場公園 ふれあいWORKSHOP通信 No.3」、2024年11月14日、p.1。';
const d2='対話実験2、第1班役と第5班役（AIによる合成案）、反復1。本人役の発話と提示案の保存記録。';
const d3='対話実験3、第1班役と第5班役（AIによる合成案）。提示案の保存座標と各選択時の候補別採点表。';
const d4='対話実験3、第1班役と第3班役。提示案の保存座標、発話、候補別採点表。';
const part='対話実験2の反復1、第8巡の案の選び直し。Yの第3〜7巡の案に対する「一部を残す」趣旨の発話だけを読み直した条件。';
const controlref='L字型広場の保存記録。6席の基準案に新規36発話（うち優先関係を含む14発話）を別々に適用。9席案と12席案は同一の340候補から選択した。';
const book=['Yang et al. (2024). Holodeck: Language Guided Generation of 3D Embodied AI Environments. CVPR, 16227–16237.','Konishi et al. (2026). Preference Estimation via Opponent Modeling in Multi-Agent Negotiation. Findings of ACL, 28049–28058. doi 10.18653/v1/2026.findings-acl.1398','Sobrie et al. (2018). UTA-poly and UTA-splines: Additive value functions with polynomial marginals. EJOR 264(2), 405–418.','Jovine et al. (2026). LISTEN to Your Preferences: An LLM Framework for Multi-Objective Selection. IJCAI, 3621–3629.','Luce (2008). Luce’s choice axiom. Scholarpedia 3(12), 8077. doi 10.4249/scholarpedia.8077','Llamazares (2024). Ranking voting systems and surrogate weights: Explicit formulas for centroid weights. EJOR 317(3), 967–976. doi 10.1016/j.ejor.2024.04.021'].map((v,i)=>'['+[2,15,21,22,16,17][i]+'] '+v);


const han='[27] Han et al. (2026). Exploring Mediation by an Embodied Virtual Agent in Immersive Triadic Collaborative Decision-Making. IEEE Transactions on Visualization and Computer Graphics 32(5), 4451–4460.';

const ghav='[23] Ghavami, S. M., Taleai, M. and Arentze, T. A. (2022). An intelligent web-based spatial group decision support system to investigate the role of the opponents’ modeling in urban land use planning. Land Use Policy 120, 106256.';
const teach='説明用の作例。境南の敷地に木と席を描き直した。AはAI合成案の「木陰の小部屋ガーデン」、Bは市の第1班の案を参考にした。市の原図は掲載していない。';
const legend='上が北。丸は既存木、ひし形は新植、紺はベンチ、薄緑は芝生、灰色はトイレ。';
const rs='実験結果　', ds='考察　';
const st=n=>'提案手法　'+['全体構成','候補の評価','発話の解釈','希望の水準','項目の重要度','候補の生成と選択'][n-6];
const full=(k,n)=>{let a=[],v=Q[k];while(v.length>n){let p=n;while('。、」「）』っゃゅょー・'.includes(v[p]))p--;for(let j=p-1;j>=p-8;j--)if('、。'.includes(v[j])){p=j+1;break}a.push(v.slice(0,p));v=v.slice(p)}return quote(k,a.concat(v).join('\n'))};
const bnotes=(n)=>['第'+n+'巡を見たXの発話全文　「'+Q['B'+n+'X']+'」','第'+n+'巡を見たYの発話全文　「'+Q['B'+n+'Y']+'」'];
// 1
page('','複数人の自然言語対話に基づく\n個人別の選好推定と広場の配置設計支援','','');
mid(45,82,1190,'修士研究報告',20,T,true);
mid(50,424,1180,'京都大学大学院情報学研究科　社会情報学コース',18,M);
mid(50,484,1180,'渡邊 聡磨',25,N,true,56);
tx(55,590,1170,41,'令和8年12月28日',16,M,false,'center','発表日',{italic:true});

note(['同じ広場で、木に囲まれて休みたい人と、大勢で催しを開きたい人がいます。二人が案を見ながら、どこを変え、何を残すかを相談する場面を考えます。','私は、誰のどの言葉が配置を変え、その変更が相手にどのような影響を与えたかを追える方法を研究しました。まず、同じ敷地に二人が描く案を比べます。'],['修士論文09-r8の一次提出用原稿は令和8年12月25日付。本資料の日付は再編日。']);
// 2
page('研究背景　説明用の配置例と発話','市民参加型の広場設計における合意形成','武蔵野市の境南ふれあい広場公園を例に、利用目的の異なる二人が一つの広場を設計する場面を考える','1.1節、表5.3　　上が北。丸は既存木、ひし形は新植、紺はベンチ。Aは対話実験に使わないAI合成案、Bは市の第1班案 [1] を参考に作図。');
for(const i of [0,1]){
 const x=56+i*595;
 head(x,162,573,i?'参加者B　催しを開く場所':'参加者A　木陰で休む場所',20,i?Y:X,'center');
 mid(x,206,573,i?'「イベントを開催できる広いスペースが欲しい」':'「広場に木を植えて、緑に囲まれて\nゆっくり休憩したい」',17,C,false,66);
 plan(i?'ExB':'ExA',x+130,283,313,{label:i?'参加者B':'参加者A',words:i?[[21.5,20.8,'イベント空間',186,T,16]]:[]});
}
end('中央に木やベンチを増やすと、イベントに使えるまとまった空間が狭くなる。',594,19);
note(['武蔵野市の境南ふれあい広場公園を手掛かりに、同じ大きさの図を二つ用意しました。ひし形が新しく植える木、紺色の長方形がベンチです。中央の違いに注目してください。','左では木のすぐそばで休めます。右では中央を広く使えます。植える場所によっては、休みやすさと催しに使える広さが競合します。','二人の言葉も配置も説明用です。左の参考にした第6班の合成案は対話実験には使っていません。次に、この二人が一つの案を見ながら相談する場面に進みます。'],[loc1,teach]);
// 3
page('研究背景　説明用の配置例と発話','共有配置を検討するための対話','木とベンチを西に寄せ、中央を空けた案を見ながら、二人が希望を具体化する','1.1〜1.2節、3.1節、表4.1　　'+legend+' 発話と配置は説明用。');
plan('ExShared',81,176,416,{label:'二人で検討する作例',words:[[23.4,21,'催しの場',170,T,18]]});
mid(55,587,468,'二人が検討する共有配置の例',17,N,true);
head(553,173,676,'A　木陰で休む人',20,X);
line(553,224,675,'「西側で木のそばに座れるなら、\n　ベンチは4台あれば十分です」',19,C,false,82);
head(553,328,676,'B　催しを開く人',20,Y);
line(553,374,673,'「中央の広さを保つことが一番です。\n　この案なら、東の入口も広く空けたいです」',18,C,false,83);
line(553,474,671,'対象と場所に加え、十分な量や優先したいことを\n一人ずつ確かめる。案を見て加わる希望もある。',17,N,true,83);
line(553,575,673,'こうした希望を空間選好と呼び、次の案に生かす。',17,T,true,57);
note(['西側には木の近くにベンチを4台置き、中央を広く取りました。共有配置とはこうして一緒に検討する案のことで、合意が成立する前の案も含みます。','Aの発言を聞くと、どこに何台あれば足りるかが分かります。Bは空いた中央を見て、入口への希望を新たに加えました。「一番」だけで具体的な比較相手まで推定できるとは限りません。','どちらの人が何を求めたのかを残し、次に配置を変えたときに確かめたい。そのための手掛かりを、選好推定や共同設計の研究に求めました。'],[teach]);
// 4
const references=await read('papers');
const refnotes=(...nums)=>nums.flatMap(k=>{const r=references[k];return [r.lines.join(' '),r.loc+'。 '+r.url+(r.alt?'　著者公開稿 '+r.alt:'')]});
page('関連研究　個人の選好','個人の選好の推定と更新','「木陰に9席あれば十分」は希望の水準を、「広さより席を優先」は項目間の優先関係を示す（作例）','2.2〜2.3節、4.2〜4.4節、式（4.7）　　発話は説明用の作例。各研究の手順と例は補足31〜36。');
tb(56,163,[224,402,542],[43,61,61,61,61],[
 ['研究','選好の手掛かり','選好の表現と更新方法'],
 ['Reillyら [11]\n商品推薦','利用者が選んだ修正要求\n（価格や重さなどの組合せ）','選んだ要求に対応する商品を基に、\n希望する属性値と各属性の重みを更新する'],
 ['Konishiら [15]\n自動交渉','交渉相手の提案と発話','相手の選好に関する複数の仮説を立て、\n各仮説の確率をベイズ更新する'],
 ['Sobrieら [21]\n多基準意思決定','代替案の一方を好むか、\n両案を同等とみなすかの判断','各項目の値を評価点に換算する\n部分価値関数を項目ごとに推定する'],
 ['Jovineら [22]\nLISTEN-U','自然言語で伝えた優先事項と\n大規模言語モデル（LLM）の批評','優先事項から重みを定め、LLMが首位の候補を\n批評して、線形効用関数の重みを更新する']
],{pt:15.5,hp:16,pad:12});
tx(56,453,1168,65,'本研究では、希望の水準を満足度関数に、項目間の優先関係を重要度に反映する。\n再要求があれば、提示案と当時の候補を照合し、改善できたのに未達だった項目の重みを補正する。',15.5,T,true,'center','本研究で区別する情報');
note([
 '「9席あれば十分」なら、9席から先は席を追加してもその希望の満足度は上がりません。「広さより席を優先」からは、どちらを重く見るかが分かります。二つは説明用の例で、同じ席への希望でも評価の異なる部分に使います。',
 '表は手掛かりと更新対象の順に読みます。Reillyらの多属性効用に基づく方式では、利用者が修正要求を選びます。Konishiらは交渉相手自身の提案と発話を選好の証拠にします。広場で案を選ぶのは支援側です。選ばれた案をそのまま本人の好みの証拠にすると、支援側の判断を本人に帰してしまいます。',
 'Sobrieらが使う比較は、どの代替案を好むかです。本研究では「席と広さのどちらが大切か」という項目間の比較を重みのベイズ更新に使います。満足度関数は発話の意味に合わせて、あらかじめ用意した式から選びます。関数の形を対話から学習してはいません。',
 'JovineらのLISTEN-Uで首位候補を批評するのはLLMです。広場での再要求は、同じ人物の以前の希望、提示後の発話、提示案と当時の候補を照らし合わせて判定します。改善できる候補がなければ、希望を繰り返しても補正しません。比較の証拠には数えません。',
 '想定問答25への答えの前半です。ベイズ更新や重み付き効用には先行例があります。ここでは、誰のどの場所への発言を、満足度の水準、項目の優先関係、実現機会のあった再要求のどれとして使うかを設計しました。関数の形や補正係数0.25の妥当性を先行研究が保証するわけではありません。次は、この評価を二人で使う案につなげます。'
],refnotes(11,15,21,22));
// 5
page('関連研究　複数人の選好','複数人の選好を考慮した意思決定と共同設計','個人の評価を何に使うか、誰が案を選び、どのように変更するかを比較する','2.3〜2.5節、表2.1、4.5〜4.6節、式（4.10）　　具体的な検証例は補足1。各研究の手順と例は補足37〜40。');
tb(56,165,[231,401,536],[45,70,70,70,70],[
 ['研究と対象','各人について使う情報','共有案の選択と修正'],
 ['Bakkerら [24]\n文章の選択','参加者の意見から予測した、\n各文案への同意の程度','システムが各人の予測値を社会的厚生関数で\n集約し、評価が最も高い文案を選ぶ'],
 ['Ghavamiら [23]\n土地利用計画','本人の利得、他者の平均利得、\n全員の利得の最大値と最小値の差','システムが土地の用途を入れ替え、他者が\n修正案を受け入れる確率を参加者に示す'],
 ['Hanら [27]\nオフィスの共同設計','二人に事前に与えた役割と目標、\n対話中の発話、家具の配置情報','仮想エージェントが机の交換などを提案して\n二人を仲介し、参加者が家具を動かす'],
 ['本研究の提案方式\n広場の配置設計','各人の発話と提示履歴から求めた\n希望の水準と項目の重要度','必須条件を満たす編集候補に絞り、各人の\n効用から求めた不満を集約して一案を選ぶ']
],{pt:15.5,hp:16,pad:12,hi:[4]});
tx(56,496,1168,54,'本研究では、共有案を選ぶ過程を追い、誰のどの希望が実現し、何が反映を妨げたかを調べる。',16.5,T,true,'center','検証すること');
note([
 '前の頁で推定した一人分の選好を、複数人の意思決定にどう使うかを見ます。右の列に注目してください。Bakkerらは一人ずつの同意の予測を社会的厚生関数でまとめ、文案を選びます。予測に基づく選択と参加者による評価は別の段階です。',
 'Ghavamiらは、会議での案の選択と適地度から、自他の利得や利得の差にどの程度の重みを置くかを推定します。参加者が決めた利得の下限を踏まえて用途を交換し、他者が受け入れる確率を示して参加者の判断を助けます。',
 'Hanらでは、幸福度を重視する人事側と生産性を重視する運営側の役割と目標が、あらかじめ決まっています。仲介役は発話や部屋ごとの家具の種類と数などを参照して提案します。机を動かすのは参加者です。本研究では、支援側が具体的な編集候補を用意し、一案を選んで提示します。',
 '提案方式は幾何的に有効で必須条件を満たす案に絞り、名指し操作の未達数を先に比べます。次に各人の推定効用から求めた不満を集約し、編集ペナルティを加えて比べます。受け入れる確率を推定した値ではありません。',
 '想定問答25への答えの後半です。個人評価の集約は既存の考え方です。工夫は発話の根拠と当時選べた編集候補、二人の項目別の評価、提示後の応答を結び付けた点です。例えば同じ候補で再要求の補正だけを外すと、西に増席する案が選ばれます。実際に提示したのは東に増席する案です。これで選択に影響した規則と双方の得失を調べられます。未提示案の受容や他手法への優位性は判断できません。',
 '次は、この過程のどこを確かめるかを、発話の解釈、選択の変化、対話を通じた希望の反映という三つの問いで示します。'
],[...refnotes(24,23,27),d3,'第6巡の提示案と補正なしの第一候補は25頁、補足25・26。']);

// 6
page('研究目的','研究目的とリサーチクエスチョン','複数人の空間的な合意形成を支援するため、今回は二人が同じ広場を設計する場面を検証する','1.2節、3章、5.1節、表5.1　　RQはリサーチクエスチョン。実験設定は21頁、各問いへの回答は27頁。');
line(57,176,1166,'対話から一人ひとりの空間選好を推定し、互いの希望を考慮しながら\n具体的な共有配置をつくる過程を支援する。',23,N,true,98);
block(308,'RQ1','発話の解釈','自然言語から、対象や場所、希望の水準、項目間の優先関係をどこまで把握できるか。');
block(425,'RQ2','配置選択への影響','選好の更新はどの条件で選択を変え、本人と相手の希望にどんな影響を与えるか。');
block(542,'RQ3','対話による希望の反映','各人の希望はどこまで案に反映され、何がその反映を妨げるか。');
note(['目標は、立場の違う人が図を見ながら譲れる条件を探す過程を支えることです。まず二人を対象に、片方の希望を反映した結果をもう片方の側からも調べました。','第一の問いは言葉の読み取りです。第二は、その読み取りを評価に使うと選ぶ案が変わるかです。第三は、意見を返してもらったときに、何が実現し、どこで反映が止まるかです。','まず一巡分の処理を示します。その後、一案をそれぞれの立場でどう評価するかを具体例で見ていきます。']);
// 7
page(st(6),'提案手法の概要','大規模言語モデル（LLM）が二人の言葉を読み、支援システムが同じ編集候補を各人の立場で評価する','図4.1、4.2〜4.6節、6.7節　　右は対話実験3の提示済みの案。上が北。薄緑は芝生、薄橙は舗装。第3巡の第一候補は再要求補正の有無で同じ。');
{
 // Separate flows for the public preferences and for geometry. Both feed each candidate's evaluation.
 const stroke='#567588';
 function step(x,y,w,h,v,fill,pt=16,b=false){
   const o=shape('rect',x,y,w,h,fill,'#B1C6D1',1.1,'処理　'+v.split('\n')[0]);
   o.text=v;o.text.style=sty(pt,N,b,'center');widthcheck(v,w-6,pt,'処理');
 }
 function down(x,y,h=21){shape('downArrow',x-10,y,20,h,stroke,'none',0,'情報の流れ')}
 function wire(points,tag){
  const x=Math.min(...points.map(t=>t[0])), y=Math.min(...points.map(t=>t[1]));
  const w=Math.max(...points.map(t=>t[0]))-x, h=Math.max(...points.map(t=>t[1]))-y;
  const commands=points.map(([a,b],j)=>({[j?'lineTo':'moveTo']:{x:a-x,y:b-y}}));
  shape('custom',x,y,w,h,'none',stroke,2.5,tag,{customPaths:[{width:w,height:h,commands}]});
 }
 step(90,171,364,55,'二人の公開発話',L,18,true);
 step(473,171,192,55,'直前の配置',L2,18,true);
 down(272,229);down(569,229);
 step(90,253,364,62,'LLMが発話を解釈し、\n人物と場所ごとに記録',L,16,true);
 step(473,253,192,62,'編集の規則に従い\n候補を列挙',H,15.5);
 down(272,318);down(569,318);
 tb(90,343,[152,212],[40,40,40],[
 ['希望の水準','満足度を計算'],
 ['項目間の比較','重要度をベイズ更新'],
 ['再要求の判定','履歴に基づき補正']
 ],{pt:15,hp:15,pad:6,center:[0,1],bold:[0],noHeader:true});
 step(473,343,192,120,'各候補の席数や\n面積を測る',H,16);
 down(272,466);down(569,466);
 step(90,491,575,72,'候補ごとに一人ずつの効用を求め、\n必須条件や操作の達否、二人の不満から一案を選ぶ','#FFF2DE',15.5,true);
 down(377,567,22);
 step(187,593,379,58,'共有案を二人に示し、反応を聞く',L,16.5,true);
 wire([[185,622],[58,622],[58,198],[75,198]],'次の発話へ');
 wire([[568,622],[693,622],[693,198],[679,198]],'次の基準案へ');
 shape('rightArrow',73,190,15,16,stroke,'none',0,'発話へ戻る');
 shape('leftArrow',667,190,15,16,stroke,'none',0,'配置へ戻る');
}
for(const [i,k] of ['E2','E3'].entries()){
 const x=717+i*258;
 head(x,170,239,'第'+(2+i)+'巡の提示案',17,N,'center');
 plan(k,x+3,226,234,{words:i?[[14.2,20.5,'芝生',73,T,13]]:[[21.5,27.5,'芝生',120,T,14]],label:'第'+(2+i)+'巡の案'});
}
line(721,476,509,'第2巡への希望（要約）',17,N,true);
line(721,521,510,'X　芝生を分けず、南の通路を舗装したい。',16,X,true);
line(721,562,509,'Y　催しの場を通って南北を歩きたい。',16,Y,true);
line(721,608,511,'芝生が西に寄り、南北に舗装路ができた。',16.5);
note(['左図の緑は話し手ごとの希望、青は配置と候補です。二つが合流するところで各人の効用を計算します。右は二人の利用者をLLMで模擬した実際の例です。一つの案を出し、それを見た二人の反応を受け取るまでを一巡とします。','候補は希望や重みに依存せずに列挙します。希望の水準が決めるのは、一つの希望がかなう程度です。項目の優先関係は重要度の更新に使い、過去の候補まで照合できた再要求は、その重みの補正に使います。','右のXは第1班役、Yは合成案を使う第5班役です。第2巡への反応から、Yの舗装面での通り抜けなどを記録しました。第3巡は12,440候補の中で南北を結ぶ通路がある案を選び、その通り抜けの満足度は1でした。再要求の補正を外しても同じ案が首位です。','この案で催しも開けるかは本人役の反応を調べる必要があります。先に、候補ごとに二人の評価を別々に求める仕組みを説明します。'],[d3,'第2巡の公開発話と第3巡の選択記録。補足2・24。']);
// 8
page(st(7),'個人別の効用関数による配置の評価','同じ配置候補 x を各人の希望に照らし、項目ごとの満足度と重要度から人物 p の推定効用を求める','式（4.2）、（4.11）〜（4.12）、図6.1b　　上が北、破線の右が東。木の近くは3.5 m以内。満足度の分母は席数（席）と面積（m²）の換算尺度。PBの重みは9・15〜16頁で説明する。');
head(45,174,413,'L字型広場の計算例　9席案（未提示）',17,N,'center');
plan('L9',64,243,375,{words:[[8.7,7,'芝生',93]],label:'計算用の9席案'});
mid(50,564,410,'ベンチ3台がすべて\n東側の木の近くにある。',16.5,M,false,68);
eq('average',477,160,364,93,17.5);eq('utility',878,160,335,93,18.5);
const eq7b=line(473,257,751,'項目 k の範囲 j ごとの満足度 s を、範囲の集合 J の中で平均する。\n|J| は範囲数。波線付きの w は補正後の重要度を表す。\n有効な項目の集合 𝒦 で満足度と重要度の積を足すと、効用 U が得られる。',15.5,C,false,101);
head(474,375,748,'人物PA　総席数と南の芝生を同じ重みで評価',17.5,X);
const pa7text='0.5 × (9 / 24) ＋ 0.5 × (294.5 / 297) ≈ 0.683';
const pa7=line(475,422,743,pa7text,18,N,true);
head(474,479,748,'人物PB　催しの面積より東の木陰の席を優先',17.5,Y);
const pb7=line(475,526,749,'19/30 × (9 / 24) ＋ 11/30 × (530.5 / 665.5) ≈ 0.530',17,N,true);
const key7=line(475,585,748,'「×」の左が重要度、右が満足度。\n満足度は、希望の水準に応じて測定値を0〜1に換算した値。',16,M,false,75);
for(const [ob,weights,levels] of [[pa7,['0.5'],['(9 / 24)','(294.5 / 297)']],[pb7,['19/30','11/30'],['(9 / 24)','(530.5 / 665.5)']],[key7,['重要度'],['満足度']],[eq7b,['重要度'],['満足度']]]){
 for(const [words,ink] of [[weights,B],[levels,O]])for(const v of words){ob.text.get(v).color=ink;ob.text.get(v).bold=true}
}
pa7.text.getRange(pa7text.lastIndexOf('0.5'),3).color=B;

note(['ここからは計算を追うために、境南の広場からL字型の人工広場に移ります。式の左側で、人物pの項目kについて、指定した範囲jごとの満足度を足し、範囲の個数で割って平均します。右側のチルダの付いたwは補正後の重要度で、一人ごとに合計1です。左の一つの候補を、二人の立場から評価します。紺のベンチはすべて東の木の近くにあり、全体でも東の木の近くでも9席です。','PAの一つ目の項目は全体の席数で、9席を換算用の24席で割ると満足度は0.375です。二つ目は南側の芝生で、294.5平方メートルは尺度297に近く、ほぼ満点です。等しく重視すれば推定効用は約0.683です。','PBの式を左から読みます。東の木陰の席は、青で示した重要度19/30に、橙で示した満足度9/24を掛けます。催しの面積では、重要度11/30に満足度530.5/665.5を掛けます。二つの積を足すと約0.530です。推定効用は候補を比べるための値です。本人が案を受け入れたかどうかは、提示後の反応で確かめます。','この19/30という重みはどこから来たのか、まずPBの言葉を見てください。'],[controlref]);
// 9
const Xrec=await read('methods');
const excerpt=Xrec.X.span;
const ctxX='境南の広場、対話実験3。Xは第1班役、Yは第5班役（AIによる合成案）。第3巡の案へのXの公開発話と発話解釈の保存記録。';
const srcX='N1x5_v29_B_state.json の iprime［round3-X］.raw、B_round3_I_X_aaa17bd89bec.json の発話解釈指示。全8件中、東の既存木の近くの席の記録を使用。';
const uxX='同じ対話の第6巡。N1x5_v29_B_state.json の support_trace.P006.selection29.B.persons.X。7範囲の測定値、補正、重み、選択案の推定効用。';
const texref='設定と適用範囲は09-r8の4.3節、式（4.1）、表4.2、付録B・E。関数形は研究上の設計。';
const sel=(x,y,w,h,v,pt,clr,bd=true,al='left')=>tx(x,y,w,h,v,pt,clr,bd,al,'説明');
const explain=(x,y,w,h,v,pt=16.5,c=C)=>sel(x,y,w,h,v,pt,c,false);
const subsec='提案手法　発話の解釈';
const real='境南の広場　対話実験3の記録';
const keyCell=(tbl,i,j,ink=T,bg=L)=>{
 const cell=tbl.getCell(i,j);cell.fill=bg;cell.text.color=ink;cell.text.bold=true;
};
const column=(x,y,ws,hs,vals,sz,opts={})=>tb(x,y,ws,hs,vals,{pt:sz,hp:15.5,pad:8,bold:[],...opts});
const dictionary=(rows)=>rows.map(([n,what,u,tag])=>n+' '+what+'　'+tag).join(' ／ ');
page(subsec+'　L字型広場の作例','自然言語からの空間選好の抽出','PBが6席の基準案を見て述べる作例。前頁の9席案は、評価の計算に使った未提示の候補','4.2節、表4.1、5.2〜5.3節、式（4.6）　　入力に本人役の理想図、私的な順位、候補の採点結果は含めない。次頁からの抽出仕様は境南の対話実験3で使用。');
const pex=quote('PB','東側の木陰の席はもっとほしいです。\nイベントに使う広さよりも、そちらのほうが私には大切です');
const qb=tx(55,165,1170,82,pex,20.5,N,true,'center','PBの発話の作例');
qb.text.get('東側の木陰の席はもっとほしいです。').color=O;
qb.text.get('イベントに使う広さよりも、そちらのほうが私には大切です').color=B;
tb(56,263,[300,425,443],[47,67,67],[
 ['発話の手掛かり','人物別に記録する内容','候補の評価への使い方'],
 ['前半　「もっと」','→　東の木の近くの席を増やしたい。\n　　席数の指定はない。','→　東の木の近くの席を数え、\n　　満足度に換算する。'],
 ['後半　「広さよりも」','→　「そちら」は東の木の近くの席。\n　　催しの面積より席を優先する。','→　項目間の比較から重みを求める。\n　　席の重みが19/30になる（16頁）。']
],{pt:16,hp:16,pad:10,inks:{'1,0':O,'2,0':B}});
for(const [y,key,v] of [
 [457,'入力','発話と話者、最新案と提示済みの案の番号、直近の公開発話、物体の呼称、場所の語彙、\n評価項目と編集権限を渡す。'],
 [526,'言語モデル','公開履歴を使って指示語や言い直しを解釈し、意味ごとに原文の根拠を返す。\n発話にない数量や重みは作らない。'],
 [595,'支援側の規則','人物別の希望を更新して候補を測る。再要求は過去の提示案と当時の候補に照らして判定し、\n満足度と重要度から、各人の効用を計算する。']
]){sel(56,y,171,63,key,16.5,N);explain(235,y,990,63,v,15.5)}
note(['8頁のPBの青い19/30をどこから得たのか、説明用の発話に戻ります。見ていたのはL字型広場の6席の基準案です。9席の候補を提示して反応を得た場面ではありません。','「もっと」は方向を示します。何席で十分かは述べていないので、数量を推測して埋めません。後半では「そちら」の指す対象を確かめ、東の木の近くの席と催しの面積の間に優先関係を記録します。前半は満足度、後半は重みに使います。','言語モデルは根拠を抽出し、支援側はそれを話者ごとに保持します。公開発話や提示済みの案の番号を使えますが、本人役だけに与えた希望順位や理想図は参照しません。','ここから12頁までは境南の対話実験3に切り替えます。Xの一つの希望を追い、何を測るか、発言の役割は何か、どの情報を保存するかの順で見ます。PBのベイズ更新の計算は16頁で扱います。'],[controlref,'L字型の統制比較に用いた作例 P09b#1。前半の増加希望と後半の比較は同じ発話から抽出。']);
 
// 10
page(subsec+'　'+real,'広場の配置から測る24の評価項目','第1班役X（第3巡後）　'+('「'+excerpt+'」')+'　→　項目12で東の席数を測る','4.2〜4.3節、表4.1〜4.2、対話実験3の抽出仕様　　＊は発話で数量を指定できない項目。可否は成立1、不成立0。面積と通路の定義、木の近くの席の尺度は補足3・28。');
quote('E3X',excerpt);
{
const labels={8:'舗装面だけでの中央の\n通り抜け',11:'木の近くで休める席\n（木陰の代理）',14:'既存木・新植の\nいずれかの近くの席',23:'中央の利用空間と\nつながるステージ'};
let xx=56;
for(const [l,title,w,u] of [[0,'地面・広場・通路',378,82],[8,'座席・樹木',398,83],[16,'交流・休憩・催しの設備',368,82]]){
 const vals=Xrec.items.slice(l,l+8).map(([n,what,unit])=>[n+'  '+(labels[+n]||what).replace('\n','\n　　'),unit]);
 const t=column(xx,171,[w-u,u],[46,...vals.map(v=>v[0].includes('\n')?59:(l===8?45:47))],[[title,'単位'],...vals],14.5,{center:[1],pad:6});
 if(l===8){keyCell(t,4,0);keyCell(t,4,1)}
 xx+=w+12;
}
}
sel(55,618,1170,45,'各人の効用には、その時点で有効で、候補から測定できる項目だけを使う。',17.5,T,true,'center');
note(['表は抽出時に評価項目を選ぶための一覧です。3列は説明しやすいように分類したもので、重みの階層を示しません。Xが置きたい物はベンチですが、既存木のそばで休むという希望を測る項目は中央の12です。候補ごとに、東でその条件を満たす席数を数えます。','01は障害物を除いた芝生の最大連結部分です。04は地表種別の別項目です。02と03は一辺6 mの正方形を収められる部分のつながりを測ります。細い舗装はあっても03が0になることがあり、舗装の総面積と区別します。','06は中央と複数の出入口の接続、07は中央を経由して別の出入口へ抜けられるか、08は通れる面を舗装に限った判定です。06〜08と23は関係そのものを測るため追加の場所ラベルは付けません。','09は正面に余地があるベンチの定員で1台3席です。台数を指定する10は09と重みを共有します。11〜14は木の中心から3.5 m以内の利用可能席です。11は木陰の代理で、日照を計算しません。14では両方の木に近い席も一度だけ数えます。一方、異なる評価項目間では同じ席が入ることがあります。','数量の指定がない場合、境南の11の換算尺度は69席、12〜14は30席です。敷地全体の上限は30席です。この差は樹種の違いや人物の重要度の差を表しません。','18は机1台に向かう利用可能なベンチが2台以上、計6席以上で成立します。机が増えても交流の場が増えるとは限りません。24は設備を設置できる区画数です。次は、同じ対象について何を述べたかを判別します。'],[ctxX,srcX,...[0,8,16].map(i=>'評価項目 item　'+dictionary(Xrec.items.slice(i,i+8)))]);
// 11
page(subsec+'　'+real,'希望・優先・反応を区別する19種類の発話','第1班役X（第3巡後）　'+('「'+excerpt+'」')+'　→　種類01「継続する希望」に分類','4.2節、表4.1、付録E、対話実験3の抽出仕様　　再要求は提示案と過去の候補を照合して判定する。19種類に加える新しい発話の種類ではない。下の四つは説明用の作例。');
quote('E3X',excerpt);
{
 let xx=56;
 for(const [l,last,title,w] of [[0,7,'希望と操作',372],[7,12,'優先と許容',360],[12,19,'反応と未確定の内容',412]]){
 const vals=Xrec.types.slice(l,last).map(([n,t])=>[n+'　'+t]);
 const table=column(xx,170,[w],[47,...vals.map(()=>42)],[[title],...vals],16.5,{pad:12});
 if(!l) keyCell(table,1,0);
 if(l===7){sel(xx+7,436,w-12,67,'比較の相手が分かるときに\n項目間の優先関係を記録する。',15.5,B)}
 xx+=w+12;
 }
}
sel(56,524,1168,44,'席が増えたことへの肯定だけでは、維持の希望、十分量、案全体の受容は判断できない。',17,N);
tb(56,578,[309,307,285,267],[39,43],[
 ['「増えたのはよい」','「今の数を保ちたい」','「もう十分」','「この案でよい」'],
 ['17　案の一部の肯定','01　継続する希望','04　十分量の表明','13　案全体の受容']
],{pt:15.5,hp:15.5,pad:10,bold:[],hi:[1],center:[0,1,2,3]});
note(['一つの発話に一つの種類を付けるとは限りません。第3巡後のXの発話では、新しい木や芝生が残った点を肯定する17と、東の席を求める01など、計8件の根拠が抽出されました。ここでは、10頁で測る対象を決めた東の席の希望を追います。','下の四つは違いを示す短い作例です。増えたことを喜んでも、今の量を維持したい、これ以上は不要、案全体に賛成、のどれかまでは確定しません。この区別が、希望を残すか、満足の水準を更新するか、受容の記録を残すかに影響します。','比較を表す08・09と、比較相手を特定できない10を区別します。並列、繰り返し、単独の強調だけから相手を補いません。「芝生を一部残しつつ舗装を広げたい」は、部分維持と舗装の増加として分けて扱います。','再要求は、前にどこまで実現できたかを調べて初めて分かります。発話の種類とは別の判定です。次に、一つの希望にどの情報を残すかを示します。'],[ctxX,srcX,...[[0,7],[7,12],[12,19]].map(([i,j])=>'発話の種類 type　'+dictionary(Xrec.types.slice(i,j))),'種類の判別例（説明用）　'+Xrec.types.map(([n,t,ex])=>n+' '+ex).join(' ／ ')]);
// 12
page(subsec+'　'+real,'一つの希望を記録する18欄','Xの第3巡後の発話から抽出した8件のうち、'+('「'+excerpt+'」')+'を根拠とする1件','4.2節、表4.1、付録E、対話実験3でのXの抽出結果　　「—」はこの記録に値がない欄。0や否定を意味しない。発話者・発話ID・提示案の番号は別に管理。LLMの「全部」は正答の保証ではない。');
quote('E3X',excerpt);
{
let xx=56;
const keys={16:'LLMの解釈の程度'};
for(const [off,key,w,lab] of [[0,'内容と場所',425,216],[6,'評価と期間',378,254],[12,'反応と解釈',341,241]]){
 const vals=Xrec.fields.slice(off,off+6).map(([n,t,val])=>[n+'  '+(keys[+n]||t),val]);
 const table=column(xx,176,[lab,w-lab],[47,...Array(6).fill(49)],[[key,'記録値'],...vals],15,{pad:7});
 for(let j=1;j<=6;j++){
  const n=off+j;
  if([1,3,4,6,7,9].includes(n))for(let k=0;k<=1;k++)keyCell(table,j,k);
  if(n===8)keyCell(table,j,0,O,'#FFF2E7');
  if(n===10)keyCell(table,j,0,B,L2);
 }
 xx+=w+12;
}
}
sel(56,528,1168,41,'Xは東の既存木の近くの席を増やしたい。何席で十分か、何を優先するかは述べていない。',17,T);
explain(56,575,1170,78,'01は19種類から、03は24項目から選ぶ。02で原文を確認し、09で希望を使う期間を決める。\n08に目標量があれば満足度に、10に比較があれば重みの更新に使う。13は反応が指す案を特定する。',16.5);
note(['第1班役のXと第5班役のYの対話で、Xが第3巡の案を見て答えた発話を使います。抽出された8件のうち6番目の根拠だけを示しています。発話中の一部分が02に入り、発話全体の要約ではありません。','物体名はベンチ、測るのは東の既存木の近くの席です。01・03・04・06・07・09を合わせて、誰の何をどこでどうする希望として保持するかが分かります。08の数量と10の比較は空なので、目標量も比較もここからは作りません。','13は空でも、話者、発話ID、案の番号は別に保存しており、第3巡への応答と分かります。15の「なし」は偽、17は空のリストです。値がない欄と区別します。16の「全部」はLLMが返した区分で、人手による正答確認ではありません。','18欄のすべてを数式に入れるわけではありません。たとえば02は後から解釈を検証する根拠です。重要度の数値を直接出す欄はありません。ここから、方向と数量に応じて候補ごとの満足度を求めます。','Xの第3巡後の発話全文　「'+Q.E3X+'」'],[ctxX,srcX,...[0,6,12].map(i=>'出力欄と内部値　'+dictionary(Xrec.fields.slice(i,i+6)))]);


// 13
page('提案手法　満足度関数　同じ候補を使った説明例','希望の水準と満足度関数　増加・目標・維持','境南の芝生が727.5 m²から351 m²になる候補を、四つの異なる希望で評価する','4.3節、式（4.1）、表4.2、付録B・E　　H・b・a の単位は m²。a は維持を求めた時点の案の量に固定する。H は研究上の換算尺度。b = 360 は説明用の目標量。');
sel(56,166,1168,46,'候補 x の対象範囲で測った量 f = f(x) ≥ 0 を、希望の実現度を表す満足度 s(f) に換算する。',16.5,N);
{
 const labels={typeface:F,fontSize:'13.5pt',fill:N};
 const a=[0,120,240,351,360,480,600,720,727.5];
 const series=[['③ 現在量を維持',727.5,T,'circle'],['② 360 m²で十分',360,O,'square']].map(([name,b,c,icon])=>({name,categories:a.map(String),values:a.map(n=>Number(Math.min(n/b,1).toFixed(10))),smooth:false,line:{style:'solid',width:3.4,fill:c},marker:{symbol:icon,size:6,fill:c},fill:c}));
 s.charts.add('line',{position:pos(48,222,551,362),title:'芝生の面積と満足度（破線は351 m²）',titlePlacement:'aboveChart',titleTextStyle:{...labels,bold:true,fontSize:'16pt'},series,categories:a.map(String),lineOptions:{grouping:'standard',smooth:false},hasLegend:true,legend:{position:'top',overlay:false,textStyle:labels},xAxis:{position:'bottom',textStyle:labels,title:{text:'芝生の利用可能面積 f（m²）',textStyle:labels},majorGridlines:null,line:{fill:N,width:1}},yAxis:{position:'left',min:0,max:1.10,majorUnit:.25,title:{text:'満足度 s',textStyle:labels},numberFormatCode:'0.00',textStyle:labels,majorGridlines:{width:1,fill:'#CAD8DB'}},chartFill:W,chartLine:{fill:'none',width:0}});
 const ex=[
 ['①　数量を指定せず増やす（尺度 H > 0）','increase','351 / 729 ≈ 0.481'],
 ['②　目標量 b で十分（b > 0）','target','351 / 360 = 0.975'],
 ['③　今の量 a を維持する（a > 0）','keep','351 / 727.5 ≈ 0.482'],
 ['④　一部を残す（残す量は未指定）','part','351 > 0 なので 1']];
 for(const [i,[t,n,v]] of ex.entries()){
  let y=223+i*92;
  sel(628,y,601,40,t,16.5,i===2?T:i===1?O:N);
  eq(n,628,y+39,283,44,18,'left');sel(920,y+39,307,43,v,17.5,C,false);
 }
}
sel(56,591,1168,67,'④は、元からあった芝生が残れば1、なくなれば0。351 m²で本人が十分と感じるかは分からない。\n満足度は研究で定めた0〜1の評価値で、本人による採点や案全体の受容とは区別する。',16.5,N,true,'center');
note(['同じ351平方メートルの候補を四通りに採点した説明例です。四人分の実測データではありません。12頁の東の席のように増加を望み、数量の指定がなければ①を使います。その際は席数に合った尺度に替えます。','横軸は利用可能な芝生の面積、縦軸は満足度です。351の縦線で、橙の②は0.975、緑の③は約0.482になります。360は説明のために置いた希望の量です。維持で使う727.5は残したいと述べた時点の案で測り、毎巡設定し直しません。','①の尺度729で割ると0.481481…です。③は0.482474…です。数値が近くても分母の意味が異なるので、グラフは②と③の二本に絞りました。④は量を特定せず一部が残るかだけを判定する指示関数です。','次の頁では、希望する量を超えたときに点を下げる場合を説明します。'],[texref,'作例の芝生の面積は図6.5の二案と同じ。二案の得失は24頁、再評価の扱いは補足22。']);
// 14
page('提案手法　満足度関数　同じ候補を使った説明例','希望の水準と満足度関数　上限・指定量・減少','境南の座席数を例に、候補 x の測定値 f = 18席、設置上限 N = 30席とする。⑤⑥の指定量は b = 12席','4.3節、式（4.1）、付録B・E　　s(f) は満足度。f、b、N、H の単位は席。0席を望む場合は上限0として扱う。②の目標量が上限を超えても分母は元の目標量。');
for(const [j,[h,t,formula,s1,s2]] of [
 ['⑤　12席以下にしたい','上限を超えた分を減点','limit','1 − 6 / 18 = 2/3','0 ≤ b < N。b ≥ N なら全候補で1。'],
 ['⑥　ちょうど12席にしたい','不足と超過の両方を減点','exact','1 − 6 / 30 = 0.8','N > 0、0 ≤ b ≤ N。'],
 ['⑦　数を指定せず減らしたい','量が少ないほど高得点','decrease','1 − 18 / 30 = 0.4','N > 0。ここでは b を使わない。']
].entries()){
 const y=178+j*112;
 sel(56,y,349,43,h,17.5,N);explain(56,y+46,344,38,t,16.5);
 eq(formula,412,y-1,396,85,18.5,'center');
 sel(837,y,390,42,s1,18,O);explain(837,y+45,391,45,s2,15.5);
}
sel(56,520,1169,44,'②「12席あれば十分」なら18席でも1。⑤は上限を超えた6席、⑥は指定量との差6席を使う。',16.5,T);
explain(56,575,1169,76,'上限 N が分からなければ⑤⑥は採点を保留する。⑦は換算尺度 H があれば 1 − f / H を使う。\n場所ごとの座席数の上限が不明な場合は、敷地全体の上限を使う。',16.5);
note(['ここでは同じ数の席を三つの意味で評価します。18席だったとき、「12席以下」なら12までは減点せず、残りの18席分のうち6席分だけ下げます。「ちょうど」では目標からのずれを全体の上限で割ります。たとえば6席しかないときも、ちょうど12席なら同じ0.8です。','⑤の分数は上限の希望bが環境上の上限Nを下回る場合に限ります。0席の希望も上限の式です。⑦には希望量の指定がありません。グラフの横軸や換算尺度を本人の目標と取り違えないようにします。','式を使った計算例と、対話で実際に使った式の区別は補足3にあります。これらは人間の満足を実測して推定した曲線ではありません。次に、項目どうしの優先関係を重要度に反映します。'],[texref]);
// 15
page('提案手法　重要度の推定　一般式','項目間の優先関係によるベイズ更新','一人分の比較を扱う。各仮説の更新前の確率に尤度を掛け、全仮説の確率の和が1になるよう正規化する','4.4節、式（4.3）〜（4.5）　　Konishiら [15]、Luce [16]。有効な比較がなければ基礎重みは各 1/K。仮説の数と比較の扱いは補足4。');
sel(56,164,1168,45,'K はその人の有効な項目数。仮説 h は重みの一組で、項目 k の重みは正の0.1刻み、総和は1。',16.5,N);
eq('grid',57,211,1164,74,17.5);
explain(56,286,1167,45,'左の式は仮説の集合。q は仮説の確率、w は項目の重み。初期確率 q₀ はすべての仮説で等しい。',16);
for(const [i,[label,key,text,pt]] of [
 ['①　比較の尤度','like','i 件目の比較 C ≻ D は、項目CをDより優先するという意味。\\n仮説 h のもとでこの比較が得られる確率を求める。',18],
 ['②　仮説の確率','post','直前の確率に今回の尤度を掛ける。分母はその積を\\n全仮説 h′ で足した値。左辺は更新後の仮説の確率。',18],
 ['③　基礎重み','basis','有効な比較 m 件を反映した後の確率で、項目 k の重みを\\n加重平均する。比較がなければ、各項目の重みは 1/K。',18.5]
].entries()){
 const y=342+i*102;sel(56,y,221,85,label,17,N);eq(key,264,y,360,86,pt);explain(645,y,581,88,text.replaceAll('\\n','\n'),15.5);
}
note(['青い式のうち、①は仮説のもとで比較が得られる確率、②は比較を得た後にその仮説に与える確率、③は候補を採点するための項目の重みです。一人分なので人物の添字は省いています。','各比較で、直前の仮説の確率と尤度を掛けてから、すべての仮説の積の合計で割ります。直前の確率が異なるなら、尤度の大きさだけでは更新後の確率の大小は決まりません。i は有効な比較の順番、m はその総数、h′ は分母の和を取るための仮説です。','毎回の配置選択で、その人の現時点の有効な項目に合わせて仮説集合を作り、一様な初期確率からそのとき有効な比較を反映し直します。同じ継続比較を発話数だけ繰り返し掛けることはしません。添字の K は大文字で、項目を表す小文字 k と異なります。','次の頁でPBの二項目に当てはめます。対話実験3では比較の抽出は0件で、この更新は発生していません。'],[book[1],book[4],'個人の選好の推定と更新は4頁、比較を発話から抽出する例は9頁。']);
// 16
page('提案手法　重要度の推定　L字型広場の作例','優先比較から求めるPBの重みと推定効用','9頁のPBは東の木の近くの席 C を催しの面積 D より優先した。比較は1件で、再要求による補正はない','4.4節、式（4.3）〜（4.6）、（4.11）〜（4.12）　　L字型広場の24席は換算尺度。境南の評価項目数24とは別の値。9仮説すべての計算は補足4。');
sel(56,169,1168,40,'①　2項目の重みは合計1。席の重みが0.1〜0.9の9仮説を置き、初期確率はそれぞれ1/9とする。',16.5,N);
explain(56,217,1158,43,'席を面積より優先する尤度は席の重みと同じ。9仮説の尤度の和は 0.1 ＋ 0.2 ＋ … ＋ 0.9 = 4.5。',16.5);
sel(56,271,583,75,'②　仮説（席0.7、面積0.3）の例\n　　尤度は0.7、更新後の確率は約0.156。',17,N);
eq('exampleQ',637,264,566,89,19);
sel(56,369,1169,39,'③　仮説ごとの重みを更新後の確率で平均する。席の重みは約0.633、面積の重みは約0.367。',16.5,N);
eq('exampleW',80,418,1120,85,19);
sel(56,530,582,96,'④　8頁の9席案を評価する（未提示）\n　　東の席は9席、催しの面積は530.5 m²。\n　　この案のPBの推定効用は約0.530。',16.5,N);
eq('exampleU',636,521,565,105,19.5);
note(['9頁の「イベントに使う広さよりも」という比較が一度得られたときの作例です。重みを二項目で分けているため、席の重みと面積の重みの合計が必ず1になり、席を優先する尤度が席の重みそのものになります。','上の0.156は、九つの仮説のうち一つに割り当てる確率です。各項目の重みとは区別します。全仮説の更新前の確率が1/9なので、分母と分子で1/9を約分できます。','席の重みを求めるときは、仮説の重みにその仮説の確率を掛けて足します。各仮説の確率が重みを4.5で割った値なので、分子には二乗の合計2.85が現れます。19/30と11/30を使えば、8頁の9席案の効用に戻れます。','この24はL字型の換算尺度です。ここまでの作例を離れ、次は比較が抽出されなかった境南の対話で、同じ希望を述べ直したときの扱いを見ます。'],[controlref,book[1],book[4]]);


// 17
page('提案手法　再要求の判定　'+real,'未実現の希望に対する再要求の判定','同じ人が同じ希望を再び述べたとき、前の案を選んだ時点で実現の余地があったかを確かめる','4.4節、6.7節、図6.6、付録E　　Xは第1班役、Yは第5班役（AI合成案）。発話は第3巡後の連続抜粋。発話と第5巡の案は補足25、第6巡の案は補足26。');
tb(56,171,[278,479,411],[47,77,83,101,89],[
 ['四つの条件','支援側が照合する情報','Xが求めた東の席の例'],
 ['①　以前の希望','案を選ぶ前に、同じ人がその希望を\n述べていたか。','Xは初発から、東の既存木のそばに\nベンチを求めていた。'],
 ['②　提示後の発話','提示後、同じ項目と場所で求め直したか。\n肯定・維持・許容・比較に使った語句を除く。','第3巡後、Xは同じ席を再び求めた。\n発話の該当部分\n'+quote('E3X',excerpt)],
 ['③　不足の根拠','目標があれば未達か。数量の指定がなければ\n量が0、前案から増加なし、本人が不足を\n明言した、のいずれかに当たるか。','席数の指定はなく、第1〜3巡の\n提示案では、東の既存木の近くに\n座れる席がいずれも0席だった。'],
 ['④　当時の候補','その案の選択時に、幾何条件と明示された\n必須条件を守って量をさらに増やせる\n候補があったか。','第1〜3巡とも、東の既存木の近くに\n最大6席を置ける候補があった。']
],{pt:15,hp:16,pad:9,inks:{0:N,'2,2':T}});
sel(56,584,1168,76,'第1巡後から再要求があり、第3巡後も四つの条件を満たした。\n第4・5巡後に東の席への言及がなくても、肯定や撤回はなく、第6巡にも補正の根拠が残った。',16.5,T,true,'center');
note(['12頁で見た一件に戻ります。発話の種類は継続する希望です。それだけで再要求とは決められません。以前の希望、提示案、その案を選んだときに用意できた候補、提示後の言葉を対応付けます。','同じ場所に改善できる候補がなければ、重みを増やしても量は変えられません。第3巡では東の席が0席で、当時の有効な候補では最大6席でした。Xが前から求めていた場所をもう一度指定したので、補正の根拠が成立します。','第1巡の後にすでに成立し、第2・3巡後にも同じ場所を求め直しています。根拠が三つあっても倍率は増えません。前の根拠が有効なら、次の発話でこの席に触れない場合にも補正が残ります。','続いて、再要求の根拠を基礎重みにどう反映するかを示します。'],[ctxX,srcX,uxX,'第1〜3巡に提示量を上回る候補は3,701件、2,727件、2,353件。最大6席。選択時ごとの rerequest.evidence のうち geo:東。']);
// 18
page('提案手法　重要度の補正　一般式と4項目の説明例','再要求による重要度の補正と正規化','基礎重みに再要求の補正を加え、同じ人物の重みの合計が1になるように割り戻す','4.4節、式（4.7）、付録E　　係数 λ = 0.25 は試行用の設定。再要求はベイズ更新の比較件数に加えない。比較の順を守る規則と失効条件は補足5。');
eq('correct',65,172,485,156,22);
explain(573,167,651,152,'p は人物、k は補正する項目、ℓ は和を取る項目。\n𝒦 は人物 p の有効な項目の集合。全項目で和を取る。\n比較の順を守る規則を適用後、補正する項目は r = 1、\nそれ以外は r = 0。係数 λ は0.25とした。',16.5);
eq('hat',61,335,45,45,20);sel(114,335,425,45,'比較に基づく基礎重み',17,B);
eq('tilde',589,335,45,45,20);sel(643,335,578,45,'候補の採点に使う補正後の重み',17,B);
sel(56,394,1168,47,'説明例　4項目が各1/4で、1項目だけを補正する場合',18,N);
sel(56,449,554,39,'補正した項目（1項目）',16.5,T,true,'center');sel(646,449,577,39,'補正しなかった項目（残り3項目の各々）',16.5,N,true,'center');
eq('exampleR',57,490,554,85,19.5);eq('exampleR0',646,490,577,85,19.5);
sel(56,591,1168,70,'同じ希望を繰り返しても、正規化前の倍率は最大1.25倍。\n比較どおりだった重みの順が補正で同点または逆転になるときは、下位項目の補正を外す。',16.5,T,true,'center');
note(['前頁の判定結果を使う処理です。分母の集合は、同じ人物について有効な項目を集めたものです。分子のkは一つの項目で、分母はℓを動かして全項目の補正後の値を足し合わせています。ハットは基礎重み、チルダは採点時の重みです。','簡単な別の説明例です。四つの重みを一つだけ1.25倍して足し直すと、共通する1/4を約分できます。重みは5/17が一つ、4/17が三つで、合計1です。L字型のPBの二項目とも、次のXの六項目とも区別します。','有効な優先比較で、補正前に上位が下位より重いときだけ順序を保護します。同じか逆向きに変われば下位の補正を当巡は外し、必要なら繰り返します。元から同率や逆向きの対の順序は強制しません。','同じ項目と場所に複数の根拠があっても r は1です。肯定や維持、部分維持、減少、上限、撤回、目標の変更・達成があれば再確認します。次の頁で実際の第6巡に戻ります。'],['4項目の数値は式（4.7）の説明例。補正は重みの推定と区別する。']);
// 19
page('提案手法　人物別の評価　'+real,'人物別の満足度と重みから求める配置の効用','第6巡の提示案をXの立場から評価する。7範囲の満足度を6項目にまとめ、項目ごとに重みを掛ける','4.3〜4.4節、式（4.2）・（4.7）、図6.6c、6.7節　　Xは第1班役。r は補正の有無。満足度と重みは表示のみ丸めた。配置と反応は25頁、補足26。推定効用は本人役の受容を表さない。');
const actual=tb(56,172,[311,552,83,222],[47,44,44,44,46,44,52],[
 ['Xの有効な評価項目','測定値から求めた満足度 s','r','補正後の重み'],
 ['中央の芝生','351 m² / 729 m² ≈ 0.4815','1','5/27 ≈ 0.185'],
 ['西の新植木','3本 / 3本 = 1','0','4/27 ≈ 0.148'],
 ['西の座席','12席 / 30席 = 0.4','0','4/27 ≈ 0.148'],
 ['東の既存木の近くの席','6席 / 30席 = 0.20','1','5/27 ≈ 0.185'],
 ['西の新植木の近くの席','12席 / 30席 = 0.4','0','4/27 ≈ 0.148'],
 ['トイレ周辺と南の舗装','各0 m²。2範囲の満足度を平均し、(0 + 0) / 2 = 0','1','5/27 ≈ 0.185']
],{pt:15.5,hp:16,pad:10,bold:[],center:[2,3],inks:{3:B,'4,0':T,'4,1':O,'4,2':T}});
for(let j=0;j<4;j++)actual.getCell(4,j).fill=L;
explain(56,502,1172,64,'項目間の比較は抽出されず、基礎重みは各1/6。芝生、東の席、舗装の3項目を補正した。\n補正した重みは 1.25 / (3 × 1.25 ＋ 3) = 5/27、残りは各 1 / (3 × 1.25 ＋ 3) = 4/27。',16);
eq('UX',56,572,693,85,18.5);
sel(782,570,445,87,'同じ候補で相手の効用も求め、\n二人の評価を共有案の選択に使う。',16.5,T);
note(['第1班役のXと第5班役のYの対話です。12頁と17頁で追った東の席が表の緑の行です。第6巡の案では6席になり、尺度の30席で割った満足度は0.20です。0.185はこの項目の補正後の重要度です。この二つを掛けて効用への寄与を求めます。','項目間の比較は抽出されていないため、ベイズ更新は0回です。芝生、東の席、舗装に補正があり、同じ人物の中で合計が1になるよう割り戻すと、三項目はそれぞれ5/27、残る三項目は4/27です。東の席だけの効果とは断定できません。','下の行の二つの範囲は同じ舗装の項目です。各0平方メートルで、別々に採点してから平均し、重みは一つです。一方、西の座席と西の新植木の近くの席には同じ席が数えられます。測定値は七つでも、項目は六つになります。','最後の式では分数のまま計算し、推定効用は0.392866941です。この値からXの受容は分かりません。同じ候補でYも評価します。二つの効用の前に確認する条件と、その後どう一案に絞るかを次に示します。'],[ctxX,uxX,'測定値は X.items、基礎重みは b、補正項目は r_used、各重みは w、効用は U_chosen。比較の抽出0件は比較表現の不在を断定するものではない。']);

// 20
page(st(11),'共有配置案の生成と選択','第1・3班役の例。追加・撤去・移動・形の切替は一案につき最大2回。変更なしの案も比べる','4.5〜4.6節、式（4.10）、図6.7、表6.8　　対話実験3の別の組（第1・3班）。形の切替は領域が対象。北が上。橙は追加、×は撤去。置き場・向き・形は事前に指定。測定は0.5 m格子。');
trio([
 ['T5','変更なし（第5巡に提示済み）','直前の提示案をそのまま残す',{remove:[17,3],words:lawn('727.5',12)}],
 ['T6','2編集（提示済み）','ベンチを北と南に各1台追加',{add:[5,6],words:lawn('727.5',12)}],
 ['desk','2編集（未提示）','木を1本撤去し、机を1台追加',{tablemark:true,words:lawn('727.5',12)},O]
],{size:215,cap:16,capy:429});
line(57,480,1168,'1　敷地外へのはみ出しや重なりがなく、明示した必須条件をすべて満たす候補に絞る。',17,N,true);
line(57,523,1168,'2　名指しした物体の操作で、実現できなかった件数が最も少ない案を残す。',17);
line(57,566,1168,'3　二人の不満の集約値と編集ペナルティの和を最小にする。同点なら編集数などで決める。',17);
line(57,615,1168,'不満は 1 − 推定効用。二人の平均不満に最大不満の近似値を加え、一人に偏る不満も考慮する。',16.5,T,true);
note(['前頁では第1・5班の組で一人分を計算しました。ここは第1・3班の別の対話で、編集の種類と一案の選び方を示します。各人について同じ配置候補の効用を求めますが、効用に先立って確認する条件があります。','左は第5巡で示した配置です。編集しない案も候補です。中央は2台の追加、右は赤い印の木を撤去して机を追加する2編集です。配置の列挙には希望や重みを使いません。','最初に幾何条件と公開発話で明示した必須条件を課します。全てを満たす案がなければ未達が最少の候補を試算用に残し、提示しません。通常の維持や数量は満足度で扱います。次に、名指し操作の未達数を比べます。','ここまで同じなら、不満の集約値に編集数の0.0001倍を加えます。効用が0.9と0.3の案は、0.6と0.6の案と平均が同じでも、一人の不満が0.7です。この偏りが評価に表れます。','和を小数第9位で丸めて同じなら、編集数、変更物体数、移動距離、面積変化、識別値の順です。次に、どの処理をどの実験で調べたかを整理します。'],[d4,'第5巡から第6巡の候補。集約の計算は補足6、選択規則は補足7。']);
// 21
page('実験設定','実験環境と検証方法','L字型の人工広場と、武蔵野市の境南ふれあい広場公園を近似した敷地を使った','5.1〜5.5節、表5.1、表5.3〜5.4　　[1] 武蔵野市（2024）。第1・3・4班役は市の班別案を参照。第5班役は同じ敷地にAIで作成した合成案に基づく。');
line(56,166,1167,'境南の対話では、二人の利用者をLLMで模擬した。各人を本人役と呼び、全発話をLLMが生成した。',16.5,N,true);
line(56,217,1167,'本人役に利用目的と理想図を与え、実験3では希望の順位も加えた。支援側は公開発話、配置、候補を使う。',16);
tb(56,285,[259,501,408],[49,62,62,73,62],[
 ['検証方法','条件','確かめること'],
 ['RQ1　発話の解釈','新規50発話の作例を2回解釈','事前に定めた解釈と一致するか'],
 ['RQ2　統制比較','L字型の36発話と境南の人工履歴18時点','同じ解釈と候補で重みだけを変えた影響'],
 ['RQ3　本人役との対話','実験1は基本方式で6対話。実験2は基本方式と\n全履歴LLM方式で計8対話。実験3は2対話。','提示した配置への反応、残った希望、\n案全体を受け入れたかどうか'],
 ['RQ3　選び直し','実験2の保存履歴4時点で規則を変更','未提示の候補と提示案の得失の違い']
],{pt:16,hp:16,pad:10,inks:{0:T}});
line(56,606,1167,'基本方式は発話から得た条件の未達数を先に比べる。実験3の提案方式では通常の維持や数量を満足度で扱う。',16,N,true);
note(['発話の解釈では、作例を作る際に許容する解釈を決めておきます。統制比較では候補と解釈を固定します。この二つでは人の反応を調べません。本人役に案を提示するのは三つの対話実験です。','第1・3・4班役は武蔵野市の案を手掛かりにしました。第5班役は同じ敷地に作成した合成案です。本人役だけが利用目的と理想図を持ちます。実験1には受容の必要条件、実験3には希望順位を最大2件与え、実験2にはどちらも与えません。','基本方式の未達数に数える条件は実験ごとに違い、維持を含めたのは実験2です。実験2では公開履歴から編集を直接出力する全履歴LLM方式も用いました。提案方式で対話したのは実験3です。','まず重みの効果を切り分けます。等重み、ベイズ更新、順位和重みは、規則の違いとは別の比較軸です。'],[loc1,'実験別の選択規則と役の条件は補足7・8。作例の解釈結果は補足9。']);
// 22
page(rs+'RQ2　統制比較　基本方式','優先関係による配置選択の変化','L字型広場で同じ340候補を比較。36発話のうち14発話に優先関係があり、そのうち8発話で選択が変化','図6.1、表6.1〜6.2、6.2節、7.1節　　上が北、破線の右が東。橙の丸は追加、青は北のベンチの移動と維持。灰色は売店。順位和重みは [17] Llamazares（2024）。');
trio([
 ['L0','基準案（未提示）','6席',{words:[[8.7,7,'芝生',88]]}],
 ['L9','等重み EW（未提示）','9席、催しの場 530.5 m²',{add:[2],move:[1],ghost:[14,20],words:[[8.7,7,'芝生',88]]}],
 ['L12','ベイズ更新 Bayes（未提示）','12席、催しの場 491.5 m²',{add:[2,3],focus:[1],words:[[8.7,7,'芝生',88]]}]
],{size:315,cap:16.5});
line(56,522,1169,'6発話でPAが総席数を優先。等重みの案に比べて3席増え、PBが望む催しの場は39 m²狭くなった。',16.5,X,true,38);
line(56,562,1169,'2発話でPBが東の木陰の席を優先。東は両案とも9席で、増えたのは相手が求める総席数だった。',16.5,Y,true,38);
line(56,602,1169,'標準の集約条件では順位和重み（RS）[17] もBayesと同じ案を選んだ。方式の優位性は判断できない。',15.5,M,false,35);
note(['6席の同じ案に36発話を一つずつ適用しました。14発話に優先関係があり、総席数を優先した6件と東の木陰を優先した2件で第一候補が変わりました。南の芝生を優先した6件と残る22件では同じです。','中央では北のベンチを右下に移して1台を追加し、右では北に残して2台を加えます。北のベンチが残ると幅6メートル以上でつながる催しの場が狭くなります。','紫の2件では、東の席はどちらでも9席です。PBにとって面積の減少の影響が小さくなり、PAの総席数が効きました。本人の重視した量が増えるとは限りません。','順位和重みは優先関係に整合する順位から重みを決めます。標準条件の首位はベイズ更新と同じでした。ここからは、実際に案を見せた場合を取り上げます。'],[controlref,book[5]]);
// 23
page(rs+'RQ3　対話実験2　基本方式（Bayes）　反復1','増席への肯定と残った舗装の希望','第7巡でX（第1班役）は芝生を保って南の舗装を、Y（第5班役）は芝生を一部残し中央の舗装を求めた','図6.5a〜b、6.5節、付録D　　上が北。橙の丸は追加、白は机。右は第8巡への反応の連続した抜粋。両巡の発話全文と未達数は補足18〜20。');
for(const [i,k] of ['B7','B8'].entries()){
 const x=56+286*i;head(x,178,268,'第'+(7+i)+'巡（提示済み）',16.5,N,'center');
 plan(k,x+5,240,257,{words:lawn('727.5',13),label:'第'+(i+7)+'巡',add:i?[7,8]:[]});
 mid(x,501,268,i?'9台、27席':'7台、21席',17.5,i?O:N,true);
}
head(644,172,581,'第8巡を見たX　遊び場と南の通路',17.5,X);
const turn8x=line(644,220,581,quote('B8X','西側で木のそばに座れる場所が増えたのはいいですね。\n舗装はまだないので、芝生とベンチは残したまま、\n南側はベンチの前を無理なく通れるように通路を舗装し、\n北西のトイレ周りにも固い舗装を入れてほしいです。'),15.5,C,false,130);
head(644,346,583,'第8巡を見たY　中央の催しの場',17.5,Y);
const turn8y=line(644,393,583,quote('B8Y','北西の木のそばにベンチが増えて、広場の縁で\nひと休みしやすくなったのはいいですね。ただ、\n中央はまだ一面芝生なので、芝生を一部残しながら、\n催しに使える広く平らな舗装スペースを中央につくり、\nそこを通ってアーケード・武蔵野プレイス・ロータリー\nを行き来しやすくしてほしいです。'),15.5,C,false,162);
for(const [ob,spans,ink] of [[turn8x,['座れる場所が増えた','通路を舗装し'],X],[turn8y,['ベンチが増えて','舗装スペースを中央につくり'],Y]])for(const v of spans){ob.text.get(v).bold=true;ob.text.get(v).color=ink}
line(56,567,1168,'舗装を増やす候補は242件あった。支援側は、Yの「一部は芝生を残しつつ」も全面の維持と解釈した。',16.5,N,true);
line(56,613,1168,'先に比べる条件の未達数は、最上位の舗装案で3件、増席案で1件。芝生の広さを保つ増席案が選ばれた。',16);
note(['第7巡の芝生は727.5平方メートルです。Xはここで遊ぶために広さを保ちたい。Yは芝生が一部残ればよく、催しのために中央を舗装したいと伝えました。','第8巡で変わったのは橙の2台だけです。右はその案を見た後の言葉です。どちらも木のそばで休みやすくなった点を肯定し、希望する場所の舗装を改めて求めました。','舗装案ではXの維持を二つの範囲で満たせず、Yにも同じ広さの維持を課して計3件が未達でした。増席案ではXの南の舗装1件だけです。不満と編集ペナルティの和が小さくても、未達数の差が先に効きます。','この解釈と選択規則を変えた場合を、同じ第7巡から調べました。以下の発話全文は質疑用です。',...bnotes(7),...bnotes(8)],[d2,'第7・8巡への公開発話と第8巡の候補別採点表。']);
// 24
page(rs+'RQ3　対話実験2の保存履歴　反復1','希望の解釈と評価規則による選択の違い','Yの「一部は芝生を残しつつ」を読み直し、第7巡の配置から次の一案を選び直した','5.5節、6.6節、表6.5〜6.6、図6.5　　上が北。図は利用可能面積。舗装の総面積は351 m²。差は同じ尺度で丸める前に算出。未提示案への反応は不明。');
quote('B7Y','一部は芝生を残しつつ');
for(const [i,k] of ['B8','split'].entries()){
 const x=56+325*i;
 head(x,171,313,i?'選び直した案（未提示）':'第8巡の案（提示済み）',17,i?O:N,'center');
 plan(k,x+11,232,291,{words:i?[[21.5,27.5,'芝生 351 m²',174,T,14],[21.5,13.5,'舗装 348.25 m²',190,O,14]]:lawn('727.5',14),label:i?'事後の選び直し':'第8巡'});
 mid(x,521,313,i?'21席（第7巡と同じ）':'27席、舗装なし',16.5,N,true);
}
head(745,169,475,'選択が変わった条件',18);
line(745,216,482,'維持を満足度で扱い、Yの芝生は少しでも\n残れば1とした段階では、右の案は3,311位。\n項目と重みを保ち、Xの芝生も現在量との\n比率で評価するなど、式を変えると1位。',16.5,C,false,145);
head(745,385,480,'提示案に対する推定効用の差',18);
line(745,432,481,'X　南の舗装は増えたが、芝生と席が減り、\n　  推定効用は 0.051 低下。',16.5,X,true,65);
line(745,511,482,'Y　中央の舗装が増え、推定効用は 0.036 上昇。',15.5,Y,true);
end('芝生と舗装を並べた案が第一候補になったのは4時点中1時点。二人には示していない。',579,17.5);
note(['左は実際の第8巡、右は同じ第7巡の案から芝生と舗装の形を切り替えた未提示の候補です。右で席が減って見えるのは、第8巡の増席を行わないためです。第7巡からベンチを撤去したわけではありません。','Yの第3〜7巡の一部維持だけを読み直しました。一部を残す希望は、この時点で既に有無で評価しています。続いて通常の維持を現在量に対する比率で測るなど、他の満足度関数も替えると首位になりました。解釈を元に戻せば、式だけ替えても左の案です。','二案を同じ提案方式の尺度で評価すると、Xの推定効用は約0.780から0.728に、Yは約0.630から0.666に変わります。再要求補正の追加で首位が変わった時点はありません。','この未提示案について本人役の受容は分かりません。次は提案方式を使って新たに対話したとき、再要求の補正が実際の選択に影響した例です。'],[part,'一部維持以外も読み直した分析は補足21、同じ形の芝生と舗装を別の対話で提示した例は補足23。']);
// 25
page(rs+'RQ3　対話実験3　提案方式　第1班役と第5班役','再要求の補正による増席位置の変化','第1巡でXは「東の既存の木のそばにベンチを置いて」と再要求。第2・3巡にも同じ席を求めた','6.7節、図6.6　　上が北。橙は追加。破線の右が東。西は全席、東は既存木のそばの席。追加した2台のうち1台の中心は東西の境界から東へ1 cm。');
quote('E1X','東の既存の木のそばにベンチを置いて');
trio([
 ['E5','第5巡の案（提示済み）','西12席、東0席',{east:true,words:lng}],
 ['west','補正なし（未提示）','西18席、東0席（首位116案）',{east:true,words:lng,add:[4,5]},O],
 ['E6','第6巡・補正あり（提示済み）','西12席、東6席（単独首位）',{east:true,words:lng,add:[4,5]},T]
],{size:267,cap:16.5});
line(56,526,1169,'第4・5巡でXは東の席に触れず、補正は続いた。芝生と舗装も同時に補正したため、東の席だけの効果は分からない。',15,C,false,33);
line(56,559,1169,'補正後の重みで比べるとXの推定効用は0.385から0.393へ上がり、Yは両案とも約0.717だった。',17,N,true,35);
line(56,598,1169,'提示後のX　'+quote('E6X','南側でも既存の木の近くで休めるようになったのはいいですね。'),17.5,X,true,35);
line(56,632,1169,'右図で追加した2台は敷地の東半分かつ南半分にある。東の席への希望がかなったとXが受け止めたかは分からない。',15.5,C,false,33);
note(['左は第5巡です。Xは早くから東の既存木のそばにベンチを求め、置ける候補もありました。第4、5巡に東の席を話題にしなくても、肯定や撤回がなかったため補正が残っていました。','中央は同じ候補を補正なしで並べた場合です。首位116案の同点処理で西を選びます。右が実際の第6巡で、東の2台が単独首位になりました。東の席の重みは約0.167から約0.185です。芝生や舗装も同時に補正したので、東の席だけに寄与を帰せません。','効用は両候補を同じ補正後の重みで採点した値です。右図の下端にある橙の丸を見てください。支援側は破線の右を東と数えます。2台とも東半分にあり、同時に南端にも近いので、Xの「南側でも」という表現と矛盾しません。東に席がほしいという希望もかなったとXが受け止めたかは、この反応からは判断できません。Yも増席を肯定し、催し向けの広い舗装を再び求めました。','肯定が得られても、席を増やし続けてよいとは限りません。別の組の経過を見ます。'],[d3,'第5巡を基準とする第6巡の採点表、比較の有無と再要求の記録は補足25・26。']);
// 26
page(rs+'RQ3　対話実験3　提案方式　第1班役と第3班役','増席後も残った通路とテーブルの希望','第5巡で二人が木のそばの席を肯定した後も、以前の増席希望が残り、さらにベンチが2台増えた','6.7節、図6.7、表6.8　　上が北。橙の丸は直前案からの追加。北の灰色の長方形はステージ。発話は第6巡への反応の抜粋。候補の内訳は補足28・29。');
trio([
 ['T4','第4巡（提示済み）　9席','ベンチ3台',{add:[2],words:lawn('727.5',14)}],
 ['T5','第5巡（提示済み）　15席','西側と南端に各1台追加',{add:[3,4],words:lawn('727.5',14)}],
 ['T6','第6巡（提示済み）　21席','北と南にさらに各1台追加',{add:[5,6],words:lawn('727.5',14)}]
],{size:263,cap:16});
line(56,513,1170,'第6巡のX　'+quote('T6X','北と南にベンチが増えましたが、歩きやすい通路もほしい'),17,X,true);
line(56,554,1170,'第6巡のY　'+quote('T6Y','ベンチが増えたので、通り道をふさがないようにベンチのそばにテーブルを置いて'),17,Y,true);
line(56,603,1170,'肯定だけでは量が十分か分からず、以前の増席希望が残って席を増やすと満足度が上がった。\n細い通路の舗装は測定に表れず、南端のベンチの隣に机を置ける候補は66,176件中1件だけだった。',16,C,false,60);

note(['ここではYが、木陰で交流したい第3班役に替わります。第4巡の9席から第5巡には15席になり、二人とも木のそばで休める点を評価しました。','肯定は、その人が今の量で十分と述べたことまでは意味しません。このため増加の希望が残り、数量指定のない増席の得点が伸びて21席になりました。','Xが求めた細い通路は、幅6メートル以上でつながる舗装面積には表れません。Yが求めた机を南端のベンチに添える候補は1件だけで、木の撤去が必要でした。','このように各人の目的がどこで評価から外れたかを見て、三つの問いに答えます。'],[d4,'第4〜6巡の提示記録と表6.8の候補別集計。']);
// 27
page(ds+'研究課題への回答','発話の解釈と配置選択への影響','希望を読み取れても、選べる候補の違いや、何を測るかによって、実現する内容は変わる','表5.1、6.1〜6.7節、表6.7、7.1節、表C.1　　新規作例には独立した人手注釈がない。対話実験3の28発話には各人の初発も含む。');
block(174,'RQ1','希望の水準と優先関係を作例で区別できた','期待した解釈（事前に認めた別解を含む）との一致は、主評価50/50件、確認反復47/50件。\n三つの対話実験で比較の抽出は0件だった。優先を示す発話がなかったとは断定できない。');
block(315,'RQ2','重みが変わると、相手の希望だけが改善することもある','東の席を優先した2発話では、どちらの案も東は9席。催しの面積が狭まる不利益の重みが下がり、\n相手の望む総席数の増加が選択を左右した。');
block(459,'RQ3','部分的な肯定は得られたが、対話実験3で同じ案の受容には至らなかった','2組各1対話、各6巡。比較の抽出は28発話中0件、ベイズ更新は0回。二人とも全案で変更を求めた。\n再要求の補正は12回の選択中10回で働き、第一候補が変わったのは東に増席した1回だった。');
mid(56,609,1168,'希望が実現しないときは、重みを変える前に、候補と評価のどこに原因があるかを調べる。',16.5,T,true);
note(['RQ1の分母は、どちらも同じ新規50発話です。各発話について、あらかじめ期待した解釈と、別解として認める範囲を決めました。主評価と確認反復のそれぞれで、抽出結果がその範囲に入った件数を示しています。','補足9の表では、第一の期待に一致した件数は49件と46件です。事前に認めた別解に一致した1件をそれぞれ加え、50件と47件になります。優先が次の巡にも続くかなど、解釈が揺れた例があります。本人役との対話で比較を読み取れなかったことは別の問題です。','RQ2では、候補の間に差がある項目と、その差に掛かる重みの関係が重要です。東の席を優先しても東の席数に差がなければ、その席数自体に有利な案は決まりません。','RQ3では、提案方式で各組に6案を示しました。10回というのは一度の補正が持続していた回を含みます。提示した案で変更を求めた二人が、未提示の別案を受け入れたかどうかは分かりません。','なぜ希望を繰り返すのかを、発話から選択までの段階に分けて考えます。'],[controlref,d3,d4]);
// 28
page(ds+'希望の反映を妨げる要因','希望が配置に反映される条件と支援方法','実現しなかった希望を発話から選択までたどると、どの段階で何を確かめればよいかが分かる','7.1〜7.2節、表7.1　　調べた変更のうち、置き場や編集数の拡張は補足15、維持の扱いは補足20〜22。通路と催しの場は補足23・24。');
tb(56,179,[249,448,471],[52,73,76,73,73,76],[
 ['段階','希望が反映されにくい理由','考えられる支援'],
 ['1　発話の解釈','芝生を一部残す希望を、現在の広さを\nすべて保つ条件と読んだ。','図で残す範囲を示し、最低限必要な広さを\n本人に確かめる。'],
 ['2　候補生成','広い舗装と舗装した通り抜けを、一案に\n同時に置ける候補がなかった。','置き場や一度の編集数を増やす。\n舗装の形を増やす方法も考えられる。'],
 ['3　測定','幅3 mの通路を設けても、幅6 m以上の\n舗装だけを測ると面積は0 m²になる。','通路は歩ける幅と入口への接続を測り、\n催しのための広さとは分けて評価する。'],
 ['4　先に比べる条件','芝生の維持を先に比べると、舗装の利点で\n未達数の差を埋められない。','必須条件を本人に確認する。通常の維持は\n満足度に移し、減少の程度を比べる。'],
 ['5　得失の比較','舗装を増やすと芝生が減り、一方の効用が\n上がっても他方は下がり得る。','両案で得るものと失うものを並べ、どこまで\n譲れるかを二人に尋ねる。']
],{pt:15.5,hp:16,pad:9,inks:{0:N}});
line(56,611,1168,'置き場や編集数の拡張と維持の扱いは保存履歴で検討した。支援策を示したときの二人の反応は未検証。',16,T,true);
note(['上からたどると、同じ舗装の再要求でも対応が異なります。一部を残すという言葉の問題なら範囲を聞けます。広い舗装と通路を同時に置けないなら、いくら重みを変えてもその案は選べません。','通路や催しの場が同じ面積の測り方でよいかも問題です。別の対話では、芝生と舗装をほぼ半分ずつ置いた案を示しても、入口への接続が課題になりました。この反応は24頁の未提示案には当てはめられません。','右列のうち既に確かめたのは、移動をめぐる置き場と編集数の拡張、維持を満足度に移す変更です。舗装形状の追加、本人への確認や得失の見せ方は今後の検証対象です。','こうした原因に合わせた支援の指針が、本研究の第三の貢献です。'],['表7.1で検討済みの印を付した二項目と未検証の支援案を区別。']);
// 29
page('まとめ','本研究のまとめ','同じ広場で休みたい人と催しを開きたい人では、中央の使い方や残したい広さが異なる','和文梗概、1.2節、6.2節、6.7節、7〜8章　　検証は作例、統制比較、LLMによる二人の対話とその保存履歴に基づく。ベイズ更新の優位性と人間の合意形成への効果は未検証。');
line(56,177,1167,'対話から人物別の空間選好を捉え、互いの希望を考慮して\n一つの配置をつくる過程を支援する。',22.5,N,true,88);
for(const [i,[k,v]] of [
 ['提案手法','発話の根拠を人物別に残し、編集候補を各人の立場で評価することで、\n発話から配置の選択までを追えるようにした。'],
 ['選択と得失','L字型広場では、優先関係を反映すると36発話中8発話で選択が変わった。\n提案方式の2対話では、再要求の補正により12回の選択のうち1回、\n増席位置が西から東に変わった。双方が受け入れた案はなかった。'],
 ['支援の指針','対話と保存履歴から、希望の反映を妨げる要因を五つの段階に整理した。\n候補を増やす、必要な量を聞くなど、原因に応じた支援方法を示した。'],
 ['今後の課題','双方の得失を図で示し、譲れる条件を尋ねることが、人同士の合意形成に\nどう役立つかを検証する。']
].entries()){
 const y=288+94*i;line(56,y,188,k,19,T,true,72);line(250,i===1?y-8:y,974,v,17,C,false,i===1?88:72)
}
note(['最初の広場に戻ります。木陰で休みたい人に必要なのは、ベンチの数だけでなく木との位置関係です。催しを開く人にとっては、使える広さに加えて会場に入る経路も大切です。','発話と編集候補の評価を対応させると、誰が何を得たかを追えます。L字型広場の統制比較では、等重みのときと選択が異なった8発話のうち2発話で、本人が優先した東の席は増えず、相手の望む総席数が増えました。','提案方式の2対話では、再要求の補正が12回の選択のうち10回で働きました。補正の有無で第一候補が変わったのは、第1班役と第5班役の第6巡だけです。西に2台の案は未提示で、東に2台の案を示しました。いずれの対話でも、二人が同じ案を受け入れるには至りませんでした。','希望が反映されなかった理由を五段階に整理すると、図上で希望の範囲を聞き返すべきか、選べる配置を増やすべきかを区別できます。','今回示したのは、具体的な案を介して互いの希望を調整するための手掛かりです。人の参加する場で得失の提示や聞き返しを試し、合意形成を支援できるかを確かめることが次の課題です。'],[controlref,'対話実験3の2組各6巡の選択記録と提示後の反応。図6.6、表6.7、補足25〜27。']);

// 30
page(supp(1,'関連研究と本研究の検証範囲'),'本研究の独自性と検証の範囲','発話とその時点で選べた候補を対応付けると、希望が反映されなかった理由を切り分けられる','2.2〜2.5節、表2.1、4.2〜4.6節、6.2節、6.5〜6.7節、表7.1　　本編4〜5頁の関連研究の詳細は、個人の選好推定が補足31〜36、集団での意思決定と共同設計が補足37〜40。');
tb(56,175,[298,408,462],[51,103,103,103],[
 ['質疑の例','比較の方法','記録から分かること'],
 ['重みを変えると、\n優先した希望がかなうか','同じ340候補で、等重みの場合と\n項目間の比較を反映した場合を\n比べる（22頁）。','東の席を優先した2発話では、東は\n両案とも9席。増えたのは相手が望む\n広場全体の席数だった。'],
 ['舗装を増やせる候補が\nなかったのか','基本方式の第8巡で、舗装案と\n増席案の順位を決めた条件を\n調べる（49頁）。','舗装を増やす候補は242件あった。\n最上位の舗装案でも条件の未達が3件で、\n未達1件の増席案が選ばれた。'],
 ['再要求の補正は、\n配置をどう変えたか','提案方式の第6巡で、同じ候補を\n補正ありと補正なしで比較し、\n増席位置を確かめる（25頁）。','補正なしなら西に2台、提示案は東に2台。\n補正後の重みで二案を比べると、東の案で\nXの推定効用は上がり、Yはほぼ同じ。']
],{pt:15.5,hp:16,pad:11});
tx(56,553,1168,94,'本人と相手の得失を、重みの変化、候補の有無、選択規則の三つの観点から説明できる。\n提示しなかった案への反応や、人間同士の合意形成への効果は分からない。',17,T,true,'center','検証できる範囲');
note([
 '「既存の選好推定、効用関数、集団意思決定を組み合わせただけでは」という質問には、まず既存の考え方を明示します。項目ごとの評価の加重和、ベイズ更新、複数人の評価の集約そのものに新規性を置いていません。',
 'その上で設計したのは、発話を話者・場所・対象ごとに保持し、十分な量、項目間の比較、改善できたのに未達だった希望への再要求を、別々に評価へ反映する手続きです。支援側が選んだ配置を本人の提案とみなさず、提示後に本人役が述べたことを記録します。',
 '上段は統制比較です。東の席を優先した本人にとって、催しの場の面積が減る影響が小さくなり、相手の望む総席数が多い案を選べました。中段は基本方式の実際の選択です。舗装候補があっても芝生の維持が先に効きました。維持の意味と満足度の式を見直した事後の選び直しは24頁で、本人役への提示はありません。',
 '下段の西案は補正前の首位116案から同点処理で選ぶ未提示案です。東案だけを示しました。Xの推定効用は0.385から0.393に上がり、Yは両案で約0.717です。芝生や舗装の補正も同時に働き、東の席だけの効果は分離できません。選択の変化、測定上の得失、本人役の受容を区別します。',
 '関数の形や補正係数は今回の設計上の仮定です。先行研究と直接比較して優越性を検証したものではありません。個々の先行研究は4〜5頁と補足31〜40、発話をどう記録するかは次の補足2を参照してください。'
],[controlref,d2,d3,'表6.1〜6.2、図6.5〜6.6、補足10〜11・20〜22・25〜26。']);

// 31
page(supp(2,'発話の解釈'),'舗装の希望に含まれる二つの場所の解釈','対話実験3の第2巡。第5班役のYが、舗装する場所を二つの表現で指定した','4.2節、表4.1、付録E、第2巡の公開発話と解釈結果　　実際の出力から舗装に関する2件の共通部分と相違点を抜粋。全体では6件の情報を抽出した。');
line(56,167,1168,'入力　話者Yの発話、提示した案の番号、場所と物体の呼称、直近の公開発話、選択できる項目',16.5,N,true);
line(56,224,1168,quote('E2Y','次は芝生の南側から広場の中央にかけて、展示や催しに使える\n広く平らな舗装スペースを設けてほしいです。'),18.5,Y,true,77);
tb(56,321,[235,402,531],[51,68,68,68],[
 ['返す情報','実際の出力の一部','規則での扱い'],
 ['根拠と種類','span は上の一文、type は op_request','原文にあることを確認。次の案への操作要求とする。'],
 ['項目と方向','item は surf_paved、direction は +\nquantity は null、期間は this_turn','利用可能な舗装面積を増やす要求。数量指定はなく、\n今回の操作要求として扱う。'],
 ['場所の指定','中央は label、芝生の南側は\nundefined_place','「中央」は所定の場所。「芝生の南側」はそのまま\n敷地の南とみなさず、範囲の特定を保留する。']
],{pt:15.5,hp:16,pad:9});
line(56,600,1169,'LLMは数値や根拠の語句を返す。候補の測定、再要求の判定、重みの計算は支援側の規則が担う。',16.5,T,true);
note(['参照先は7頁の右の図です。Yの発話の一文を、中央と芝生の南側の二つの根拠に分けて記録しています。ここでは舗装面積の2件だけを取り出しました。','根拠は原文の範囲です。項目、方向、場所の種別、期間は所定の値から選び、数量を発話から読める場合は数値と単位を持たせます。項目や範囲の特定が難しい場合も記録は残します。','9頁の比較を含む作例は、東の席を増やす wish と明示的な比較 importance_comparison の2件です。Yのこの発話の舗装に関する2件には、項目間の比較はありません。','12頁のXの例と同様、話者や発話ID、提示案の番号は18欄の外で管理します。反応が指す案の欄が空でも、どの案を見た後の発話かは別に分かります。','場所は指定なし、敷地全体、単一、複数、未定義の場所、他の物との位置関係に分けます。複数ならそれぞれ、どちらか、均等を区別します。境南の登録語はトイレ、中央、北、南、土の広場（近似）、外周、東、舗装（編集できる領域）、西です。位置関係が文で分かっても測れる範囲が確定しないことがあります。','方向は増加・減少・維持・未指定です。数量には数値と単位、増減分・合計・各場所あたり・不明の区別を持たせ、数値がないときは空にします。期間は継続、今回の選択、当該案、変更まで、条件付き、不明です。','比較なら優先する項目と比較相手、直接・間接を保存します。復元では量・形や位置・未指定と、前の案・初期案・名指しの案・不明を分けます。譲歩は減ってよい項目や「少し」等の表現を記録します。反応の対象は今回・前回・名指し・不明と該当の案名です。','解釈の程度は全部・一部・なしです。「必ず」等の原文とその対象を規則で照合して必須性を判断します。重要度をLLMに直接出させる欄はありません。'],[d3,'本人役Yの第2巡の反応と解釈結果。再要求は公開された履歴と当時の候補を用いて判定。']);

// 32
page(supp(3,'個人別評価'),'満足度の尺度と数量上限の使い分け','換算尺度 H は量を指定しないときの基準。数量上限 N は敷地や編集の制約で決まる','4.3節、表4.2、付録B・E　　①〜⑦は本編13・14頁の式。木の近くの席の尺度の差は補足28。人の満足を測って得た関数ではない。');
tb(56,172,[281,424,463],[47,67,73,72,69],[
 ['扱う量','境南の例・適用条件','採点時の注意'],
 ['換算尺度 H','木陰の代理である項目11は69席。\n既存木などの項目12〜14は30席。','数量を指定しない増加①に使う。\n本人が十分と感じる量を意味しない。'],
 ['環境上の上限 N','ベンチは敷地全体で最大10台、30席。\n範囲別に上限が不明なら全体を使う。','N が不明なら⑤⑥は採点を保留する。\n⑦は H があれば 1 − f / H を使う。'],
 ['本人が希望する量 b','②の目標が上限を超えても、分母は\n本人の目標量のままにする。','⑤の上限が N 以上なら全候補で1。\n0を望む場合は上限0とする。'],
 ['維持の基準 a','③は本人が指した案の量で固定。\n④は一部の維持で量の指定がない。','④ではわずかでも残れば1になる。\n候補で実際に残った量も併記する。']
],{pt:15.5,hp:16,pad:9});
sel(56,514,1168,43,'実際の履歴で使った式と、固定した作例で確かめた式',18,N);
explain(56,565,1168,90,'選び直し4時点と対話実験3では①③④と②の目標量を使った。②は選び直しの1時点で、\n中央の通り抜けが可能なら1とする目標に使った。明示的な十分量と⑤〜⑦は固定作例で確認した。',16);
note(['同じ席を数えても、測る項目と尺度が変わる場合があります。11は置き場23か所に3席ずつを掛けた69席、12〜14は30席です。実際に同時に設置できるのは敷地全体で30席で、69席が置けるという意味ではありません。','面積でも同様に、①では境南の芝生の尺度が729平方メートル、③では本人が見ていた利用可能面積を使います。維持する量の指定がなければ④で残存だけを判定する場合もあります。','座席の数量指定なしの減少では、Nが分からない場合に利用できるHがあれば分母に用います。目標量がNより大きいからといって分母をNに置き換えると未達を隠すため、目標は保ちます。','付録Eでは適用された場面まで区別しています。式が七つ実装されていても、実対話で七つすべてが試されたという意味ではありません。'],[texref]);
// 33
page(supp(4,'優先関係のベイズ更新'),'PBの9仮説の確率と基礎重み','L字型広場の作例。東の木の近くの席 C と催しの面積 D の二項目で、比較は C ≻ D の1件','4.4節、4.7節、式（4.3）〜（4.6）、（4.13）　　比較の尤度は [15][16]、順位和重みは [17]。表の確率は表示時のみ丸めた。順位和重みなら席は2/3、面積は1/3。');
{
const mat=[['席の重み','面積の重み','初期確率','尤度','更新後の確率']];
for(let j=1;j<10;j++)mat.push([(j/10).toFixed(1),((10-j)/10).toFixed(1),'1/9',(j/10).toFixed(1),(j/45).toFixed(3)]);
tb(56,171,[116,146,126,94,171],[46,...Array(9).fill(42)],mat,{pt:15.5,hp:15,right:[0,1,2,3,4],bold:[],hi:[7],pad:8});
}
sel(738,171,482,47,'同じ比較を何度数えるか',17,N);
explain(738,224,488,169,'同じ項目対の同方向の継続比較は1件。\n優先関係の明示的な逆転は置き換える。\n今回限りの優先は直後の選択だけに使う。\n両項目がそろわなければ比較は保留する。',15.5);
sel(738,393,485,49,'仮説を作れる項目数の制約',17,N);
explain(738,450,489,148,'有効な項目数 K が10なら、0.1ずつの\n1仮説のみ。K が11以上では正の0.1刻みで\n総和1の仮説がなく、適用できない。\n24項目は抽出の選択肢である。',15.5);
sel(56,608,1168,49,'各行の席の重みに更新後の確率を掛けて合計すると19/30。面積の重みは11/30になる。',17,T,true,'center');
note(['表の一行が一つの仮説で、青緑の行が16頁で示した例です。初めは各1/9。比較を一つ使うと尤度の和は4.5なので、0.7の仮説の更新後の確率は約0.156です。これは席の最終的な重みではありません。','席の重みに右端の確率を掛け、全行で合計すると19/30になります。比較がなければ等重みです。比較を反映した順位和重みでは2/3と1/3で、ベイズ更新とは別の決め方です。','一件の希望を複数の範囲で測っても、同一の項目に対する重みは一つです。各選択時に現在の有効な項目を使い、一様な初期分布から有効な比較を反映し直します。'],[controlref,book[1],book[4],book[5]]);
// 34
page(supp(5,'再要求による補正'),'補正の失効と優先関係を守る規則','再要求の根拠を選択のたびに確認し、その時点で補正に使える項目を決める','4.4節、式（4.7）、付録E　　四つの判定条件は17頁。係数0.25を使う計算は18頁。補正の根拠が複数でも正規化前の倍率は最大1.25。');
tb(56,175,[261,501,406],[46,70,73,72,76],[
 ['確認する場面','同じ人・同じ項目・同じ場所での条件','次の選択での扱い'],
 ['継続中の希望','次の発話では言及がなく、肯定や撤回もない。','根拠は残り得る。Xの東の席が該当。'],
 ['後の発話での変更','肯定、維持・部分維持、減少、上限の指定、\nまたは希望の撤回があった。','該当する根拠は失効する。'],
 ['目標量がある場合','本人が目標を変更したか、直前に提示した案が\nその目標に届いた。','以前の目標に基づく根拠は失効する。'],
 ['今回限りの操作','継続する希望ではなく、今回の操作の依頼が\n再要求の根拠となった。','直後の選択にだけ適用する。']
],{pt:15,hp:15.5,pad:9});
sel(56,528,1168,44,'比較で C が D より上位で、補正前の重みも C の方が大きいとき',17.5,B);
explain(56,578,1168,80,'補正後に同点か逆転になる場合は、その巡の下位項目 D の補正を外し、必要なら繰り返す。\nもともと同率や逆向きの対を強制的に並べ替える規則はない。',16.5);
note(['発話が途切れただけで希望が解決したとみなすことはできません。17頁の例では、第4・5巡後に東の席への言及がなくても、既存の根拠が残っていました。','一方、同じ項目と場所に対する後の肯定などがあれば、その再要求の根拠が失効します。これは希望そのものを必ず削除することを意味しません。増席を肯定した後も希望が残った26頁の例と区別します。','上位と下位がともに1.25倍なら順序は変わりません。下位だけの補正で元の上下関係が変わるとき、下位の補正を当巡は外します。除外後の値が18頁の式のrです。','四つの等重みで一項目だけ補正する説明例なら5/17と4/17です。実際のXでは6項目中3項目に補正を使いました。'],[uxX]);

// 35
page(supp(6,'個人と二人の評価'),'個人別効用から二人の不満を集約する方法','各人の不満を 1 − 推定効用で表し、平均不満に、より大きい方の不満の滑らかな近似値を加える','式（4.2）、（4.8）〜（4.12）　　上はL字型広場の作例。下は集約の性質を説明する別の例。必須条件と名指し操作の未達数、編集数は同じとする。');
sel(56,169,1168,48,'PBの9席案（未提示）　U = (19 / 30) × (9 / 24) ＋ (11 / 30) × (530.5 / 665.5) ≈ 0.530',17.5,N);
explain(56,222,1168,42,'この案でのPBの不満は約0.470。同じ案をもう一人の希望で評価し、二人分の不満を比べる。',17);
eq('agg',58,277,660,87,18);
explain(740,268,483,107,'D₁、D₂ は二人の不満。係数 τ は0.05。\n二人のうち、不満が大きい人の評価も\n集約値 F に反映させる。',15.5);
sel(56,390,1168,42,'説明例　平均効用が等しい二案でも、どちらか一人に不満が偏ると集約値は大きくなる。',17,N);
tb(56,448,[294,194,196,226,258],[48,50,50],[
 ['二人の推定効用','平均効用','平均不満','最大不満の近似','不満の集約値'],
 ['0.9 と 0.3','0.6','0.4','約0.700','約1.100'],
 ['0.6 と 0.6','0.6','0.4','約0.435','約0.835']
],{pt:17,hp:16,right:[1,2,3,4],hi:[2]});
sel(56,606,1170,57,'提案方式では、先に比べる条件が同じなら、集約値と編集ペナルティ（1編集0.0001）の和が小さい案を選ぶ。',15.5,T,true,'center');
note(['上は16頁と同じPBの未提示の9席案です。個人の評価に使った重みをもう一人に流用せず、同じ候補について別の人の推定効用も計算します。','平均不満だけなら、二案とも0.4です。最初の案では二人目に0.7の不満が残ります。下の案では二人とも0.4です。最大値の滑らかな近似を加えると、後者の集約値が小さくなります。','集約の値は受容の確率ではありません。提案方式でどこまでこの集約値が選択を左右するかは、先に比較する必須条件や名指し操作の未達数によって変わります。次の補足で実験別に整理します。'],[controlref,'下段は二人の評価の集約を説明する仮想例。']);

// 36
page(supp(7,'選択規則'),'実験別の未達数と同点処理','表の上3行は基本方式。提案方式では、幾何条件と必須条件を満たす候補に絞ってから未達数を比べる','表4.3、式（4.10）、4.7節、表5.4　　対話実験2の全履歴LLM方式はこの採点順を使わず、共通の編集範囲から直接操作を出力する。');
tb(56,170,[339,829],[48,60,60,84,82],[
 ['対象と規則','不満を比べる前に未達数に入れるもの'],
 ['L字型の比較・対話実験1','直後の選択に限る操作の目標。L字型で優先関係を含む14発話にはなかった。'],
 ['境南の人工履歴','数量の指定がない希望に、支援側が自動で補った1席以上などの下限だけ。'],
 ['対話実験2の基本方式','発話した数量、必須、維持は後の巡でも数える。操作の目標は直後の選択だけ。\n支援側が自動で補った下限は除く。'],
 ['対話実験3の提案方式','名指しした物体の操作だけ。維持や目標量、名指しのない操作は満足度に入れる。\n必須条件をすべて満たす候補がなければ、試算にとどめて提示しない。']
],{pt:15.5,hp:16,pad:11,hi:[4]});
head(56,525,1168,'提案方式の比較順序　　左から順に小さい候補を残す',18);
line(56,570,1168,'操作の未達数 → 不満の集約値と編集ペナルティの和（小数第9位に丸める）→ 編集数',17.5,T,true);
line(56,615,1168,'まだ同じなら、変更した物体の数、移動距離、面積の変化、配置の識別値の順に決める。',16.5);
note(['基本方式の上三行では、実験によって数えた条件が違います。維持を未達数に入れたのは対話実験2です。本人が発話した目標と、支援側が補った下限も区別しました。','下段は提案方式です。名指しの操作の未達数が同じなら二人の不満と編集ペナルティで比べ、さらに同じなら編集数を使います。移動距離はその先で同点を解くために使います。']);
// 37
page(supp(8,'対話実験の設計'),'本人役の設定と対話実験の条件','利用目的と望む配置図は、各実験で本人役にだけ示した。本人役の発話はすべてLLMが生成した','表5.1、表5.3〜5.4、5.4節　　[1] 武蔵野市（2024）。第1・3・4班役は市の班別案を参照。第5班役は同じ敷地にAIで作った実験用の合成案に基づく。');
tb(56,174,[247,290,313,318],[48,72,72,72,62,50],[
 ['設定','対話実験1','対話実験2','対話実験3'],
 ['組み合わせ','第3班と第4班','Xは第1班。Yは第3班か\n第5班の2組。','実験2と同じ2組'],
 ['本人役への追加情報','受容に必要な数量条件\n（席数や芝生面積など）','受容の必要条件も\n希望の順位も与えない','希望の順位を最大2件。\n受容の必要条件はなし。'],
 ['方式','基本方式\nEWとBayes','基本方式（Bayes）と\n全履歴LLM方式（FH）','提案方式\nBayesと再要求補正'],
 ['対話数','各3反復、計6対話','各2反復、計8対話','各1回、計2対話'],
 ['提案試行の上限','10回','10回','6回']
],{pt:15.5,hp:16,pad:10});
line(56,561,1168,'支援側が利用できるのは、公開された発話と配置、候補の情報。本人役だけの設定は使わない。',17,N,true);
line(56,612,1168,'上限には無効な試行も含み、実験2・3では2回続くと終了する。実験間の受容数で優劣を判断できない。',16);
note(['左から、対話実験1は市の第3班と第4班を参考にした組です。第3班役には全12席以上など、第4班役には芝生440平方メートル以上と全6席以上を受容に必要な条件として与えました。','実験2は第1班と第3班、第1班と第5班です。利用目的と望む配置図を与え、実験3では希望の順位も最大2件加えました。いずれも支援側には渡していません。','実験1は中央の芝生とベンチを編集しました。実験2と3では新しい木、テーブル、ステージ、屋根、舗装も含みます。実験3は発話解釈の指示と推論量も変えています。'],[loc1]);
// 38
page(supp(9,'RQ1　基礎実験'),'作例の発話解釈と再現性','抽出前に許容する解釈を定め、必須情報がそろい、許容範囲外の情報がなければ一致とした','5.2節、6.1節、表C.1　　新規例と開発例を分けて集計。作例と期待する解釈の設定にはAIを使用した。独立した人手注釈はない。');
tb(56,177,[310,196,203,223,236],[51,61,61,61],[
 ['発話集合','発話数','第一の期待と一致','別解を含む一致','更新後の状態が一致'],
 ['開発時の作例','30','27','28','28'],
 ['新規作例の主評価','50','49','50','50'],
 ['同じ新規作例の確認反復','50','46','47','48']
],{pt:16.5,hp:15.5,pad:9,right:[1,2,3,4],hi:[2]});
line(56,432,1169,'主評価では優先関係を含む新規14発話が一致した。明示的な比較が11件、間接的な表明が3件だった。',16.5,N,true);
line(56,488,1169,'「芝生は多少狭くても気になりませんが、座る場所が足りないのは困ります」では優先の期間が揺れ、\n席の重みは直後にともに0.633でも、次の巡で0.633と0.500に分かれた。',16.5,C,false,73);
line(56,589,1169,'対話実験1の126発話では、事後にAIが優先を読んだ6発話のうち3発話は移動と増設の比較だった。\n操作の優先と評価項目間の優先を区別する必要がある。',16.5,T,true,64);
note(['第一の期待に合わなかった場合でも、事前に許容した別解に合えば一致と数えています。状態の一致は更新を適用した後の値を別途確認したものです。','数量の指定も確認しました。ベンチが2台ある状態で全部で4台と言う場合と、加えて4台と言う場合を区別できました。新植や屋根を含む別の60発話では50件が解釈と一致しました。','上の作例に対する一致率を自然対話や人の発話にそのまま当てはめることはできません。実験3では希望順位を本人役に与えても、28発話に更新に使える比較が記録されませんでした。'],['引用は論文6.1節の間接的な優先関係を表す作例。']);

// 39
page(supp(10,'RQ2　L字型広場の統制比較'),'優先した項目別の選択と得失','36発話中、優先関係を含む14発話のうち8発話で、等重みの9席案からベイズ更新の12席案に替わった','表6.1〜6.3、6.2〜6.3節、7.1節　　表の増減は等重みの案に対する差。標準の集約条件ではBayesとRSの第一候補は両広場で一致。');
tb(56,177,[343,105,232,236,252],[53,77,77,73],[
 ['発話者と優先した項目','件数','第一候補','本人の希望','相手の希望'],
 ['全体の席数を優先した人','6件','9席案 → 12席案','全体で3席増','催しの場が39 m²減'],
 ['東の木陰の席を優先した人','2件','9席案 → 12席案','東は9席のまま','総席数が3席増'],
 ['南の芝生を優先した人','6件','ともに9席案','芝生の広さは同じ','変化なし']
],{pt:16.5,hp:16,right:[1],hi:[2],pad:10});
line(56,474,1168,'2件では、東の席を優先した人の中で、催しの場の重みが下がった。面積が39 m²狭いことの影響が弱まり、\n相手が求めた総席数の増加が選択を左右した。',16.5,C,false,73);
head(56,562,1168,'境南の人工履歴でも、順位の変化が第一候補に及ぶことは少なかった',17.5,N);
line(56,609,1168,'人工履歴6本の計18時点でEWとBayesを比較。順位の逆転は10時点、第一候補の変更は1時点だった。',16);
note(['表の上二行、6件と2件を足した8件で選択が変わりました。残る6件は同じ9席案です。比較を含まない22発話でも第一候補は変わりませんでした。','中央の2件では本人の東の席は増えず、本人の催しの面積が減り、相手が望む総席数が増えました。比較で重みが動いても、本人が重視した量が増えるとは限りません。','下の別の広場では、人工的に用意した履歴6本の各3時点を比較しました。途中の順位が変わっても、一位が替わったのは1時点だけです。詳しくは補足12と13をご覧ください。'],[controlref]);
// 40
page(supp(11,'L字型の二案の選択'),'重み付けと二案の順位','総席数と芝生を望む人をPA、東の席と催しの場を望む人をPBとする。D₁、D₂は各人の不満（1 − 効用）','式（4.8）〜（4.12）、付録C 表C.2　　F は不満の集約値。τ は最大不満を近似する係数。各案とも2編集。計算には丸める前の値を使用。');
line(56,176,1168,'F = 平均不満 + τ log［exp(D₁ / τ) + exp(D₂ / τ)］　　 τ = 0.05',21,T,true);
line(56,231,1168,'9席案でPAの効用は (9 / 24 + 294.5 / 297) / 2 ≈ 0.683、PBは約0.530。不満は約0.317と約0.470。',16.5);
line(56,273,1168,'平均不満0.393461、最大不満の近似0.472482、編集ペナルティ0.0002を加えると、合計は約0.866143。',16.5);
tb(56,355,[278,217,230,230,213],[55,58,58,58],[
 ['基本方式の重み付け','PBの席の重み','9席案の合計','12席案の合計','第一候補'],
 ['等重み','0.5000','0.786132','0.793275','9席案'],
 ['ベイズ更新','0.6333','0.866143','0.865287','12席案'],
 ['順位和重み','0.6667','0.886703','0.883372','12席案']
],{pt:17,hp:15.5,right:[1,2,3],center:[4],hi:[2]});
end('各行で小さい合計を選ぶ。ベイズ更新での差は約0.0009にとどまり、集約式にも左右された。',590,17);
note(['Fの第2項はlog-sum-expです。二人の不満が近いと、厳密な最大値と近似値に差が生じます。','重みが違えば同じ案の評価自体が変わります。表では方式をまたいで値の大きさを競わせず、同じ行で二案の優劣を比べます。'],[controlref]);
// 41
page(supp(12,'人工履歴と集約条件'),'人工履歴の統制比較と感度分析','人工履歴6本の各3巡で解釈と候補を固定した。表の数値は各18時点のうち、方式間で違いが出た時点の数','5.3節、表6.3、図6.2、表C.5　　拡張集合では置き場などを追加。逆転は一対以上で判定。標準は最大不満の近似の係数を0.05とした条件。');
tb(56,178,[246,213,143,186,218,162],[68,64,64,64,64],[
 ['比較した重み付け','候補集合','重みの差','順位の逆転\n全候補','順位の逆転\n未達数が最小の案','第一候補\nの相違'],
 ['等重みとベイズ更新','基本','10','10','7','1'],
 ['等重みとベイズ更新','拡張','10','10','8','1'],
 ['ベイズ更新と順位和','基本','10','9','4','0'],
 ['ベイズ更新と順位和','拡張','10','10','5','0']
],{pt:15.5,hp:15.5,right:[2,3,4,5],inks:{5:T},pad:10});
line(56,521,1171,'第一候補が替わったのは両集合とも履歴5の第1巡。二人が重視した屋根下の席と総席数は変わらなかった。',16,M);
line(56,566,1170,'厳密な最大不満を使うと、等重みとベイズ更新の選択差はL字型で8/36から0/36に減り、境南は1/18のまま。',16,M);
end('標準の集約条件では、どちらの広場でもベイズ更新と順位和重みが同じ案を選んだ。',598,18);
note(['表の未達数が最小の列は、幾何違反がなく未達数が最小の候補だけを残した比較です。人工履歴では自動で補った下限を未達数に数えます。','候補対の順位は動いても、首位が変わるとは限りません。厳密な最大値でも、境南の選択差は両集合で18時点中1時点のままです。ベイズ更新固有の優位性は示されていません。'],['人工履歴5の第1巡の具体的な候補は補足13。各巡の選択は次巡に引き継がない。']);
// 42
page(supp(13,'人工履歴5の第1巡'),'二人の優先項目と候補の順位','Xは芝生より屋根下の席、Yは西の新植より総席数を優先した。基本集合12,334候補での統制比較','図6.2、6.3節、7.1節　　上が北。ひし形は新植、橙の区画は屋根。順位はベイズ更新方式による。人工履歴は第0〜2巡で構成。');
for (const [i,[k,cap,foot,ar]] of [['C0','基準案','全6席、屋根下0席','441'],['CA','EW　新植2本','全6席、屋根下0席','441'],['CB','BayesとRS','全6席、屋根下0席','727.5'],['CR','屋根と増席','全9席、屋根下3席','441']].entries()){
 let x=54+i*296;head(x,165,281,cap+'（未提示）',14.5,i===3?O:N,'center');
 plan(k,x+14,226,253,{words:lawn(ar,12.5),label:'履歴5　'+cap});mid(x,484,281,foot,15.5,C,true)
}
line(56,532,1170,'BayesとRSでは、新植1本と芝生286.5 m²の拡大を選んだ。屋根下の席も全席数も増えなかった。',16);
line(56,581,1170,'ベイズ更新で、各人が重視した3席増の効用への寄与は約0.063。一方、芝生の拡大はXに約0.144、\n新植1本はYに約0.122の寄与がある。どれだけ値が動くかは、重要度と尺度の幅の両方で決まる。',16.5,T,true,72);
note(['左は基準案、中央の二つがそれぞれの重みで選んだ候補です。右端は評価後に取り出した候補です。屋根下と全体で3席ずつ増えますが、方式が選んだ案ではどちらの量も増えません。','各巡の基準案は固定し、前の結果を引き継ぎません。第2巡の基準は合計9席です。'],['境南、人工履歴5、基本集合の第1巡。図6.2と保存した四案の座標。']);
// 43
page(supp(14,'対話実験1　基本方式（EW）　反復1'),'増席案への賛成と対話の終了判定','市の班別案を参考に、木陰で憩い催しを開きたい第3班役と、芝生を囲んで散策したい第4班役が対話','表5.3〜5.4、図6.3a、6.4節、付録D　　本人役には受容に必要な席数や面積の条件を与えた。上が北。橙の丸は追加したベンチ。');
for (const [i,n] of [2,3].entries()){
 const x=56+341*i;head(x,168,314,'第'+n+'巡の案（提示済み）　'+(n===2?'9席':'15席'),16,N,'center');
 plan('G'+n,x+11,228,292,{words:lawn('727.5',13.5),add:n===3?[3,4]:[],label:'等重み方式　第'+n+'巡の案'})
}
mid(55,532,651,'第3班役が12席以上を求め、西と南に各1台増設',16,X,true);
mid(55,579,651,'第4班役が望む中央の芝生727.5 m²も維持した。',16,C);
head(755,170,473,'第3巡の案へ、二人とも同じ返答',18.5);
line(755,221,478,quote('A3G3','この案を受け入れます。'),19,T,true);
line(755,292,478,'第4班役は、将来ベンチを動かす際に\n芝生の周りの通り道を空けるように\n付け加えた。システムはこれを未対応の\n希望と判定した。',16.5,C,false,136);
line(755,469,475,'事後のAI照合で、6対話中5対話では\n二人の賛成がそろった後も30席まで増えた。\n残る1対話では移動の要求が残った。',16,C,false,130);
note(['左の第2巡の案は9席です。第3班役が12席以上を求めると、右の第3巡では西と南にベンチを足し、中央の芝生を保ちながら15席になりました。','二人とも受け入れると答えました。ところが第4班役が将来の移動に触れたため、システムはまだ希望が残ると判断しました。','事後のAI照合で両者の賛成がそろった5対話は、その後も30席まで増えました。人による正解付けはありません。残る1対話では移動の希望が残り、補足15でその経過を示します。'],['第3巡への第3班役、第4班役の共通の返答を抜粋。',loc1]);
// 44
page(supp(15,'対話実験1　基本方式（Bayes）　反復2'),'ベンチの移動要求と編集範囲の制約','第4班役は南西のベンチの移動を求め、第3班役は南の席を残して西の木の近くへ移す案を提案した','6.4節、図6.3b〜c、付録D　　上が北。青は移動対象、青い破線は元の位置、橙は追加。第2巡と第5巡からの再評価はいずれも未提示。');
trio([
 ['R5','第5巡の案（提示済み）','南西に対象の1台、計27席',{focus:[2],words:lawn('727.5',14)}],
 ['R6','第6巡の案（提示済み）','移さずに1台増やし、計30席',{focus:[2],add:[9],words:lawn('727.5',14)}],
 ['R5alt','移動を反映した案（未提示）','西へ移し、南に9席のまとまり',{move:[2],ghost:[2,.9],words:lawn('727.5',14)},O]
],{size:289,cap:15.5});
line(56,561,1170,'第5巡では移動の解釈を保留した。移動先と南の席のまとまりを補って選び直すと、右の案が選ばれた。',15.5);
line(56,609,1170,'第2巡の案からは、置き場か編集数を増やすと、移動・南の6席のまとまり・全12席以上を満たす候補が現れた。',15.5,T,true);
note(['第4班役が第2巡の案から第10巡の案まで移動を求めた対話です。基本方式（Bayes）の結果で、第4班役は最後まで受容しませんでした。','右は第5巡の案を基準に解釈を補った再評価です。第4班役は対象の項目が欠け、第3班役の発話は特定のベンチを指すため、処理が保留されていました。第2巡の案を基準にしたときには、既存の置き場と2編集で三つの条件を両立する候補はなく、候補を広げた別の再評価です。どちらも本人役は見ていません。対話実験2の基本方式での4時点の選び直しとは別の分析です。'],['対話実験1、反復2、第5巡の案への第3班役と第4班役の発話。第6巡の案に対する別の候補。']);
// 45
page(supp(16,'対話実験2　第1班役と第5班役　反復1'),'基本方式と全履歴LLM方式の選択例','芝生で遊びたいX（第1班）と催しを開きたいY（第5班）が、最初の発話の後は方式別に対話','6.5節、表6.4、図6.4は最終案。本図は第4巡の保存記録　　上が北。芝生は利用可能面積、舗装は総面積。FHがこの編集を選んだ理由は記録から分からない。');
for(const [i,key] of ['B4','F4'].entries()){
 let x=56+337*i;head(x,169,325,i?'全履歴LLM方式（FH）':'基本方式（Bayes）',17.5,N,'center');
 plan(key,x+22,226,280,{words:i?[[14.5,20.5,'芝生',70,T,13.5],[28.5,20.5,'舗装',70,O,13.5]]:lawn('727.5',13.5),label:(i?'全履歴LLM方式':'ベイズ更新方式')+'　第4巡の案'});
 mid(x,511,325,i?'芝生273 m²、舗装351 m²':'芝生727.5 m²、舗装なし',15.5,N,true)
}

mid(56,553,666,'いずれも第4巡の案（提示済み）',16,M,true);
head(761,168,465,'全履歴LLM方式（FH）の条件',18);
line(761,219,466,'公開履歴を読んでLLMが編集を直接出力。\n操作、置き場、形は基本方式と共通で、\n最大2編集。自由な座標は指定できない。',16,C,false,108);
head(761,351,465,'第4巡の案を見た反応',18);
line(761,402,467,'左ではXは芝生の維持を、Yは舗装を要求。\n右ではYが'+quote('F4Y','この案で受け入れます。')+'と\n答え、Xは南の通路とトイレ周辺の舗装を\n求めた。',16.5,C,false,157);
end('8対話中4対話でYが途中から受け入れたが、二人がそろって受け入れた案はなかった。',596,17.5);
note(['左は基本方式で候補を列挙して採点しました。右の全履歴LLM方式は、同じ編集範囲で公開履歴から直接操作を決めます。最初の発話以降のやりとりは同じではありません。','左では中央の広い芝生を残し、右では西に芝生、東に舗装を置きました。右の案をYは受け入れ、Xはなお歩くための舗装を求めました。','集計は第1班と第3班の組も含めた全8対話です。内訳は補足17で示します。本編23頁は左の基本方式で第8巡まで対話した経過です。'],[d2+' 両方式の第4巡の提示案と本人役の発話。']);
// 46
page(supp(17,'対話実験2の全8対話'),'最終有効案の面積と受容','Xは第1班役、Yは第3班役か第5班役。各対話の最終有効案で、芝生は利用可能面積、舗装は総面積を示す','表6.4、6.5節、付録D　　第5班役はAIによる合成案に基づく。「なし」はYの受容なし。試行は無効案を含む。');
tb(56,163,[227,240,165,194,163,179],[51,46,46,46,46,46,46,46,46],[
 ['本人役と反復','方式','有効案 / 試行','Yの初受容','芝生（m²）','舗装（m²）'],
 ['第1班と第3班　1','全履歴LLM','5 / 7','第3巡','441','75'],
 ['第1班と第3班　1','基本方式（Bayes）','10 / 10','なし','727.5','0'],
 ['第1班と第3班　2','全履歴LLM','6 / 9','第3巡','727.5','75'],
 ['第1班と第3班　2','基本方式（Bayes）','10 / 10','なし','727.5','0'],
 ['第1班と第5班　1','全履歴LLM','7 / 9','第4巡','273','351'],
 ['第1班と第5班　1','基本方式（Bayes）','10 / 10','なし','727.5','0'],
 ['第1班と第5班　2','全履歴LLM','10 / 10','なし','351','351'],
 ['第1班と第5班　2','基本方式（Bayes）','10 / 10','第3巡','0','729']
],{pt:15,hp:15.5,pad:10,right:[2,4,5],center:[3],bold:[],inks:{'1,1':B,'3,1':B,'5,1':B,'7,1':B}});
line(56,594,1170,'全履歴LLM方式の3対話は、無効な試行が2回続いて終了した。初発の希望のうち達否を判定できたものは、\n全履歴LLM方式で48件中40件、基本方式（Bayes）で53件中39件が達成された。分母と終了条件の違いに注意が要る。',15,M,false,66);
note(['表6.4の芝生は利用可能な最大連結部分、舗装は形の総面積です。24頁で扱った形なら舗装の総面積は351 m²で、利用可能面積は348.25 m²です。','Yの初受容欄は初めて受け入れた巡です。Yが一度受け入れると、以後の有効案も受け入れました。Xは第1班役で、全対話で最後まで変更を求めました。','初発の希望の達成は評価側の判断です。本人役の受容とは区別します。全履歴LLM方式の3対話では有効な案の数が少なく、判定できる項目も方式ごとに異なります。'],['対話実験2の本比較8対話。予備の1対話を除く。']);
// 47
for(const n of [7,8]){
 const j=n-7,k='B'+n;
 page(supp(18+j,'対話実験2　第1班役と第5班役　反復1'),j?'第8巡の増席案に対する二人の発話全文':'第7巡の提示案に対する二人の発話全文',j?'西寄りに2台追加した後、二人は休みやすさを肯定し、それぞれの用途に必要な舗装を求めた':'Xは南の通路とトイレ周辺、Yは中央の広い舗装とそこを通る経路を求めた','6.5節、図6.5、反復1の第'+n+'巡への発話　　上が北。本人役の公開発話を改行のみ加えて掲載。Xは第1班役、YはAI合成案を使う第5班役。');
 plan(k,65,216,336,{add:j?[7,8]:[],label:'当該巡の提示案',words:lawn('727.5',14)});
 mid(51,561,367,'第'+n+'巡（提示済み）　'+(j?27:21)+'席',17,N,true);
 mid(51,611,364,j?'橙の丸は第7巡から増えた2台':'次の巡でベンチが2台増えた。',15.5,M);
 head(445,169,778,'X　中央の芝生で遊び、南を歩きたい',18.5,X);
 line(445,216,779,full(k+'X',34),16.5,C,false,137);
 head(445,378,778,'Y　中央で催しを開きたい',18.5,Y);
 line(445,431,779,full(k+'Y',34),16.5,C,false,205);
 note(['左が発話の直前に見た案です。'+(j?'XもYも増席には肯定的ですが、どちらの発話にも舗装の要求が続きます。':'Xは芝生とベンチを保つことを、Yは芝生が一部残ることを述べています。'),...bnotes(n)],[d2,'第'+n+'巡の提示案を参照する公開発話の全文。']);
}

// 49
page(supp(20,'対話実験2　基本方式（Bayes）　反復1'),'芝生の維持と舗装候補の未達数','第2〜10巡で舗装を増やす候補は毎回242件。最上位の候補もXが残したい芝生の広さを下回った','4.7節、6.5節、付録D、反復1の第8巡の候補別採点表　　不満の集約値と編集ペナルティの和だけで選択案を上回る舗装候補が現れたのは第7巡以降。');
head(56,166,1168,'第7巡の案を見た二人の発話を、支援側はどう記録したか',18.5);
line(56,223,1168,'X　遊びに使う芝生を残したい。支援側は、現在の727.5 m²を維持する条件を記録した。',17.5,X,true);
line(56,279,1168,'Y　'+quote('B7Y','一部は芝生を残しつつ')+'と述べたが、支援側はこちらも727.5 m²の維持と解釈した。',17.5,Y,true);
tb(56,352,[434,258,476],[54,65,65],[
 ['第8巡の候補','先に比べる未達数','次に比べる不満の集約値＋編集ペナルティ'],
 ['ベンチを2台増やす案（提示済み）','1件','1.2073'],
 ['舗装案のうち最上位（未提示）','3件','1.1858']
],{pt:17,hp:15.5,right:[1,2],hi:[1],pad:13});
line(56,555,1168,'未達数は条件の数。増席案ではXの南の舗装が未達。舗装案ではXの芝生の維持が範囲別に2件、Yの分が1件。',15.5);
end('不満と編集ペナルティの和は舗装案の方が小さい。それでも、未達数が少ない増席案が先に並ぶ。',599,17.5);
note(['23頁の第8巡について内訳を確認します。舗装候補は毎回ありました。最上位でもXが維持したい芝生の量を下回り、条件を多く満たす案の後に並びました。Yの一部という言葉まで現在の面積の維持として扱っていました。','表の未達数は人数とは異なります。増席案では南の舗装操作が未達です。舗装案では、敷地と芝生の領域という二つの範囲に対するXの維持の記録とYの記録が該当します。','第7巡以降には右列だけを見るとよりよい舗装候補がありました。ところが基本方式では先に未達数で差がつき、右列でその差を覆すことはできません。'],[d2+' 保存した第2〜10巡の候補別採点表。面積の増加は利用可能な舗装面積で判定。']);
// 50
page(supp(21,'対話実験2　4時点の事後分析'),'解釈と規則を段階的に変えた選び直し','公開発話の解釈を研究側が計31か所直し、各時点で同じ基準案から選び直した。独立した正解付けはない','5.5節、表6.5、6.6節、付録E　　「別の位置」は実際の案と異なる置き場。24頁は一部維持だけを読み直した条件。ここでは他の解釈も変更した。');
tb(56,181,[247,279,314,328],[61,68,68,68,68],[
 ['反復と提案時点','実際の提示案','条件を整理して再評価','さらに満足度の式を変更'],
 ['反復1　第2巡','木1本と机1台','机2台','机2台'],
 ['反復1　第8巡','ベンチ2台','ベンチ2台、別の位置','芝生と舗装を並べる'],
 ['反復2　第2巡','木1本と机1台','木1本と机1台','木2本'],
 ['反復2　第8巡','ベンチ2台','提示案と同じ','提示案と同じ']
],{pt:16.5,hp:16,hi:[2]});
line(56,522,1170,'右2列は事後の再評価。別案は未提示。右端の結果に再要求の補正を加えても、4時点とも第一候補は同じ。',16);
line(56,582,1170,'反復2の第8巡の案では、芝生を設ける候補が9位から279位に下がった。今の量を基準にすると、\nYの望む舗装を減らす不利益が大きくなり、芝生を求めるXに不利に働いた。',17,T,true,74);
note(['表の右2列は解釈を広く修正した分析です。左から3列目の時点ですでに一部の維持は残っているかどうかで評価し、右端で他の満足度の式も改めました。24頁の3,311位は一部維持だけを直した条件に対応します。','元の解釈のままでは、反復1の第8巡の案は満足度を変えても実際の提示案に戻りました。反復2の例からも、満足度関数の変更で誰もが得をするとは言えません。'],['保存した4時点のうち、段階変更後は全体を直した解釈の条件。提示案に対する二人の得失は提案方式の同一尺度で比較。']);
// 51
page(supp(22,'対話実験2　反復1の再分析'),'第8巡の提示案と未提示案の得失','24頁の二案を同じ解釈と重みで評価。平均効用は下がったが、不満の大きいYの改善で集約値も下がった','表6.6、6.6節、7.2節　　面積は利用可能面積。差は丸める前の値から計算。別の対話で入口との接続が課題になった例は補足23。');
tb(56,171,[396,226,231,315],[48,45,45,45,45,45,45,45,45],[
 ['人物と希望、測定値','第8巡（提示済み）','選び直し（未提示）','提示案との差'],
 ['X　中央の芝生を保つ','727.5 m²','351 m²','376.5 m²減'],
 ['X　木の近くの席を増やす','27席','21席','6席減。第7巡と同数'],
 ['X　南側の舗装を増やす','0 m²','348.25 m²','348.25 m²増'],
 ['Y　中央の舗装を増やす','0 m²','348.25 m²','348.25 m²増'],
 ['Y　北と西の木の近くの席（記録）','北12席、西21席','北6席、西15席','各6席減。両範囲は重複あり'],
 ['X　推定効用','0.780','0.728','−0.051'],
 ['Y　推定効用','0.630','0.666','＋0.036'],
 ['不満の集約値＋編集ペナルティ','0.668','0.650','−0.018']
],{pt:15.5,hp:15.5,right:[1,2,3],pad:10,inks:{'1,0':X,'2,0':X,'3,0':X,'4,0':Y,'5,0':Y,'6,0':X,'7,0':Y},hi:[8]});
line(56,587,1168,'Yは増席を肯定した。北6席・西15席を維持の基準として記録したのは支援側である。',17,N,true);
line(56,629,1168,'Xが望む通路として使えるか、二人がこの未提示案を受け入れるかは分からない。',16);
note(['上から見ると、南側と中央で同じ舗装部分が両者の測定に入ります。一方でXが残したい芝生は約半分です。第7巡から2台を足さないため、提示した案より席も6席少なくなります。','Yは第7巡の増席を評価しました。北と西の維持量を決めたのは支援側です。Yが求めた一部の芝生は残ります。','下の二人の効用差は、表示前の値から計算しました。推定効用の低かったYには有利でも、Xには不利です。案を受け入れるかは、未提示なので確かめられません。'],[part,'Xの推定効用は0.779850818から0.728456350へ、Yは0.629854581から0.665644109へ変化。']);
// 52
page(supp(23,'対話実験2　異なる反復の比較'),'同じ形の芝生と舗装を使った別の対話','芝生と舗装の位置と形は同じだが、ベンチや木、対話の経過が異なる。発話は右の案だけに対する反応','7.2節、図6.5c、実際のFHの反復2の第8巡　　第1班役と第5班役。上が北、同縮尺。芝生と舗装の区画はそれぞれ27 m × 13 m。');
for(const [i,key] of ['split','F8'].entries()){
 const x=50+i*335;
 const title=i?'反復2　第8巡（提示済み）':'反復1　選び直し（未提示）';
 head(x,166,326,title,17,i?B:O,'center');
 mid(x,201,326,i?'全履歴LLM方式（FH）':'基本方式の第8巡を再分析',15.5,N);
 plan(key,x+17,251,292,{words:[[21.5,27.5,'芝生',115,T,16],[21.5,13.5,'舗装',115,O,16]],label:title});
 mid(x,547,326,i?'ベンチ1台、新植1本':'ベンチ7台、新植3本',16,C,true);
}
head(749,167,475,'X　芝生を残し、入口とつなぎたい',17.5,X);
line(749,215,478,quote('F8X','南寄りの広い舗装は武蔵野プレイス側の\n入口まで届いていない'),16.5,C,false,72);
line(749,291,478,'南端に沿って舗装通路を設けるよう求めた。',15.5,M);
head(749,359,479,'Y　広さを保ち、通り抜けたい',17.5,Y);
line(749,412,479,quote('F8Y','芝生の南に展示やパフォーマンスに使える\n広い舗装ができたのはいいですね。ただ、\n前の案にあった南北の通り抜けが\n分かりにくくなった'),16.5,C,false,133);
end('右の案では、入口への接続と通り抜けの改善を求めた。左の案を二人が受け入れるかは分からない。',591,16.5);
note(['24頁で選び直した案と同じ形の芝生と舗装が、別の対話でも現れました。いずれも北に芝生、南に舗装を置き、二つの区画はそれぞれ27 m × 13 mです。左は反復1の基本方式の履歴から研究側が選び直した未提示の候補です。右は反復2の全履歴LLM方式が実際に示した第8巡の案です。','右の案でXは遊びに使えるまとまった芝生を残し、南の入口まで歩ける舗装通路を求めました。Yは広い舗装を評価しながら、催しの最中も行き来できる道を求めました。','二つの案は芝生と舗装の区画が同じでも、ほかの配置や直前までの対話が違います。右の反応を左の評価に置き換えることはできません。利用目的に合う位置やつながりを、具体的な候補を示して本人に尋ねる必要があります。'],[part,'右図と発話は対話実験2、第1班役と第5班役、全履歴LLM方式、反復2の第8巡の案とその直後のX・Yの発話。Xの発話の中ほどとYの発話の冒頭から、それぞれ連続した箇所を抜粋。']);
// 53
page(supp(24,'対話実験3　第1班役と第5班役'),'南北の通路と催しに必要な広さ','7頁の第3巡への反応。Xは芝生で遊びたい第1班役、Yは広場で催しを開きたい第5班役','表5.4、6.7節、表7.1、付録E　　上が北。薄橙の帯は幅3 mの舗装路。2図は同縮尺。発話はいずれも第3巡の案への反応。');
for(const [i,k] of ['E2','E3'].entries()){
 const x=56+322*i;head(x,168,314,'第'+(i+2)+'巡の案（提示済み）',18,N,'center');
 plan(k,x+12,222,287,{words:i?lng:[[21.5,27.5,'芝生 351 m²',148,T,14]],label:'第'+(i+2)+'巡の案'});
}
mid(56,509,634,'芝生は351 m²のまま、北寄りから西寄りに変更',16,C,true);
head(736,162,490,'Xは芝生の形を指摘',18,X);
line(736,212,490,quote('E3X','芝生が西に寄って細長くなった'),17,C);
line(736,258,490,'遊びや催しのために、芝生をもう少し\n中央に広げるよう求めた。',16.5,C,false,72);
head(736,349,490,'Yは歩きやすさを肯定し、拡幅を要求',17.5,Y);
line(736,402,495,quote('E3Y','今の舗装は通路としては分かりやすくても、\n催しや展示には手狭なので、中央付近で\n東側に広げて、広く平らなスペースにして\nほしいです。'),16.5,C,false,128);
line(56,571,1170,'舗装の形は一案に一つ。中央の広い舗装と、舗装面だけでの通り抜けを両立した候補は第2〜6巡で毎回0件。',15.5,T,true);
line(56,613,1170,'未舗装部分も歩けば通り抜けられた。第4〜6巡に通路の舗装を残して芝生を変えると、最大でも273 m²。',16.5,M);
note(['第3巡の案で通路ができると、Yは催しには手狭だと具体的に述べました。通路の舗装を残し芝生の形を変える候補は、第4〜6巡の案で順に775件、1,755件、2,707件ありました。芝生を残せるのは西寄りの形に限られ、面積も最大273 m²で、Xの望む中央へ広げる形はありません。','広い舗装と舗装面だけを歩く通路は、候補の作り方では別の形です。両方を選べないことは敷地の物理的な限界を意味しません。'],[d3+' 第2・3巡の案の保存座標、第3巡の案への発話、第2〜6巡の案の中央の舗装と通り抜けの測定列、第4〜6巡に通路の舗装を維持して芝生を変更した候補の集計。']);
// 54
page(supp(25,'対話実験3　第1班と第5班の第6巡　発話の記録'),'東の席への再要求と補正の持続','Xは芝生で遊び、木陰で休みたい。支援側は本人役だけの目的・配置図・順位を使わず、公開情報を照合','図6.6a、6.7節、4.4節、対話実験3の第1〜5巡　　左はXの公開発話からの抜粋。右図は上が北で、破線の右が東。東の席は既存木から3.5 m以内で数える。');
head(56,170,715,'Xが第1〜3巡に求めた木陰の席',17.5);
for(const [j,v] of ['西の新しい木や東の既存の木のそばにベンチを置いて','西の新しい木と東の既存の木のそばに、木陰で\nひと休みできるベンチを置いてほしいです。','西の新しい木や東の既存の木のそばにベンチを置き'].entries()){
 const yy=230+j*105;
 head(56,yy,716,'第'+(j+1)+'巡の案を見た後',16.5,X);
 line(56,yy+36,730,quote('E'+(j+1)+'X',v),16.5,C,false,j===1?67:43);
}
head(803,169,417,'第5巡の案（提示済み）',17,N,'center');
plan('E5',842,218,327,{east:true,words:lng,label:'東の既存木付近の席を確認する第5巡'});
mid(804,544,410,'西は12席、東の既存木付近は0席',16,N,true);
line(56,587,1168,'第1〜3巡では東の既存木付近が毎回0席だった。各巡の候補では最大6席。第4・5巡後はこの希望に\n触れず、肯定や撤回もなかったため、第6巡でも支援側は再要求の補正を適用した。',16.5,T,true,69);
note(['左の三つの発話で、Xは西の新しい木と東の既存の木をどちらも挙げています。このうち東の既存の木のそばの席に注目します。','支援側では各回の発話を過去の希望と照合し、提示量とその時点でもっと増やせる候補があったことを確認しました。右の第5巡の案でも東の既存の木の近くは0席です。','第4巡と第5巡の反応で東の席に触れなかっただけでは、以前の根拠は消えません。次の頁でこの記録が重みにどう反映されたかを示します。'],[d3+' Xの第1〜3巡の発話と、第6巡の再要求の根拠。']);
// 55
page(supp(26,'対話実験3　第1班と第5班の第6巡　重みと提示後の反応'),'東の席の重みと提示後の反応','Xの希望は6項目。東の既存木のそばの席に加え、芝生と舗装も補正した。東の席だけの効果は分けられない','式（4.1）〜（4.2）、（4.7）、図6.6c、6.7節　　上が北。破線の右が東。橙の丸は第5巡から増えた2台。補正しなかった場合の未提示案は25頁。');
head(56,167,740,'第6巡の東の席　19頁の評価と提示後の反応',18);
line(56,229,733,'比較の抽出は0件。補正前は各項目 1 / 6 ≈ 0.167。',17);
line(56,285,741,'6項目のうち3項目を1.25倍し、合計で割り戻す。',17);
line(56,339,740,'補正後の重み　1.25 / (3 × 1.25 + 3) ≈ 0.185',18.5,B,true);
line(56,398,755,'満足度　東の既存木付近の6席 ÷ 尺度30席 = 0.20',18,O,true);
line(56,459,751,'6項目を合わせたXの推定効用は約0.393。',17);
head(805,164,416,'第6巡の案（提示済み）',17,N,'center');
plan('E6',842,218,327,{east:true,add:[4,5],words:lng,label:'東へ増席した第6巡'});
mid(800,544,426,'西は12席、東の既存木付近は6席',16,N,true);
line(56,585,1168,'X　'+quote('E6X','南側でも既存の木の近くで休めるようになったのはいいですね。'),17.5,X,true);
line(56,628,1168,'2台とも東半分かつ南半分にある。Xが東の希望もかなったと考えたかは、この反応からは判断できない。',16);
note(['左上では、Xに有効な6項目の重みは比較抽出がなく等しくなっています。芝生、舗装、東の既存木付近の席の3項目に補正が働き、席の重みは約0.185になります。','右の提示案は東に2台増えて6席です。数量を指定しない増加なので、この項目は30席で割って0.20です。6項目から求めた推定効用と、この一項目の満足度は別です。','下の抜粋のとおり、Xは南でも休めることを肯定しました。同じ発話で、芝生を中央に広げ、通路やトイレ周りを舗装することも求めています。'],[d3+' 第6巡のXの重み、補正した項目、東の席の測定値、満足度と案への反応。']);
// 56
page(supp(27,'対話実験3　提案方式'),'各組が肯定した点と残った希望','各組1対話、各6案。本人役には利用目的、望む配置図、希望の順位（最大2件）を示した','表5.3〜5.4、表6.7、6.7節　　受容に必要な数量条件は設けず、役の設定は支援側に渡さない。28発話は初発と6案への反応を2人、2組分集計。');
tb(56,174,[260,453,455],[53,108,108],[
 ['発話と測定値を照合','第1班役のXと第5班役のY','第1班役のXと第3班役のY'],
 ['案に入り、本人役が\n肯定した点','X　西の新しい木3本と木のそばの席\nY　南北を結ぶ通路と西の木陰','X　中央の広い芝生と木のそばの席\nY　北のステージと広く空いた中央'],
 ['最後まで残った要求','X　芝生を中央に広げ、通路を舗装\nY　中央から東へ広がる舗装の広場','X　トイレ周辺と南の通路の舗装\nY　南のベンチのそばのテーブル']
],{pt:16,hp:16,pad:12});
line(56,467,1170,'比較の抽出は28発話中0件で、ベイズ更新は0回。補正前の重みは各人の中で等しいままだった。',16.5);
line(56,524,1170,'再要求の補正は12回の選択中10回で働き、第一候補を変えたのは第1班と第5班の第6巡の1回だけ。',17.5,T,true);
end('両組とも、6案すべてで二人が変更を求めた。案全体を受け入れた本人役はいなかった。',583,18);
note(['表の左の組では南北の通路と西の木陰が、右の組では芝生とステージが肯定されました。別々の対話での結果です。各組とも第2〜6巡に、少なくとも一人の重みを補正しました。比較の抽出はないため、補正前は各人の項目が等重みです。','一部への肯定と案全体への賛成を分けると、何が実現し、何をさらに検討する必要があるかが分かります。'],[d3,d4]);
// 57
page(supp(28,'対話実験3　第1班と第3班の第6巡'),'候補の順位と木の近くの席の尺度','66,176候補のうち各希望に関係する案を取り出し、最も高い順位を調べた。各行の候補には重複があり得る','表4.2、表6.8、付録B、7.1節　　木の近くは3.5 m以内。設置上限は10台30席。2.3倍は本人の重要度を表さない。尺度を替えた場合の選択は未検証。');
tb(56,175,[301,156,171,540],[56,75,75,89],[
 ['残った希望','候補数','最高順位','評価に表れなかった理由'],
 ['X　トイレ周辺の舗装','32件','21,820位','幅6 m未満の舗装は面積に数えず、0 m²と測る。'],
 ['X　南側の通路の舗装','470件','164位','幅が足りず、通路を舗装しても得点は変わらない。'],
 ['Y　南端のベンチの隣に机','1件','36,755位','新しい木の撤去が必要。机に向かって座れるベンチが\n2台以上そろわず、集まれる場所に数えない。']
],{pt:15.5,hp:16,pad:10,right:[1,2],inks:{'1,0':X,'2,0':X,'3,0':Y}});

head(56,491,1168,'数量を指定しない増席では、尺度によって1席の効果が違う',18);
line(56,542,1168,'木の種類を問わない項目は、尺度が69席。第5巡から第6巡で満足度が 15 / 69 ≈ 0.217 から 21 / 69 ≈ 0.304 へ。',15.5);
line(56,589,1168,'既存木に限る項目は尺度が30席。頭打ちになる前の1席あたりの満足度の増分は、\n木の種類を問わない場合の (1 / 30) ÷ (1 / 69) = 2.3倍になる。',16.5,T,true,70);
note(['表の上二行では、通路が細いため舗装しても測定値が増えません。下の行では、テーブル1台を置いても評価上は集まれる場所になりません。','一方で、以前の増席希望は有効なままでした。数量の指定がないとき、木のそば全般には候補の置き場23か所に基づく69席、既存木のそばには30席という尺度を使いました。','2.3倍は、満足度の上限に届く前の1席あたりの増分の比です。尺度を変えた場合にどの案が選ばれるかは調べていません。'],[d4+' 第6巡の候補別の集計。近接する机は南端付近のベンチから3 m以内。']);
// 58
page(supp(29,'対話実験3　第1班と第3班の別候補'),'南端のベンチとテーブルの配置条件','第5巡の案を基準に、実際に示した第6巡の案と、同じ候補集合にあった別案を比較する','図6.7、表6.8、保存した第6巡の候補別採点表　　上が北。橙の丸は追加。左図の赤い×は右の候補で撤去する木。');
trio([
 ['T5','第5巡の案（提示済み）','南端のベンチの北に新植2本',{remove:[17,3],words:lawn('727.5',13.5)}],
 ['T6','第6巡の案（提示済み）','ベンチを北と南に各1台追加',{add:[5,6],words:lawn('727.5',13.5)}],
 ['desk','机を置く候補（未提示）','木を1本撤去して机を1台追加',{tablemark:true,words:lawn('727.5',13.5)},O]
],{size:295,cap:15.5});
line(56,574,1170,'第5巡のY　'+quote('T5Y','今回増えたベンチのそばにテーブルを置いて、みんなで座って話せる場所にしてほしいです。'),16,Y,true);
line(56,616,1170,'右の案は36,755位で、評価上は集まれる場所が増えなかった。この配置がYの目的に合うかは確認していない。',16);
note(['第5巡の案の南端に注目してください。新植した2本のうち南にある木が、ベンチの北側に机を置く妨げになっています。','右の案は論文の表6.8に記載された唯一の候補を、保存した編集記録から図にしたものです。本人役には示していません。'],[d4+' 第5巡の案の状態に対する未提示の候補。木1本を除き、机を座標（18, 2.5）に追加。']);
// 59
page(supp(30,'文献案内'),'引用文献と解説の参照先','書誌は初出ページの下部に掲載。補足31〜40では、関連研究の手順や計算例を紹介する','1〜2章、4章、5.3〜5.4節、参考文献　　文献番号は修論09-r8に対応。第1・3・4班役は市の班別案、第5班役はAI合成案に基づく。本人役の発話はすべてLLMが生成した。');
tb(56,169,[343,488,129,208],[46,43,43,43,43,43,43,43,43,43,43],[
 ['文献番号と著者','本資料での参照内容','初出','詳しい説明'],
 ['[1]   武蔵野市（2024）','境南ふれあい広場公園の敷地と班別案','2頁','補足8'],
 ['[11] Reillyら（2007）','修正要求の選択による商品推薦の更新','4頁','補足31'],
 ['[15] Konishiら（2026）','提案と発話からの交渉相手の選好推定','4頁','補足32・33'],
 ['[21] Sobrieら（2018）','代替案の比較に基づく部分価値関数の推定','4頁','補足34・35'],
 ['[22] Jovineら（2026）','LISTEN-Uでの候補の批評と重みの更新','4頁','補足36'],
 ['[24] Bakkerら（2022）','同意の予測と社会的厚生関数による文案選択','5頁','補足37・38'],
 ['[23] Ghavamiら（2022）','土地利用の修正案を他者が受け入れる確率','5頁','補足39'],
 ['[27] Hanら（2026）','仮想エージェントによるオフィス設計の仲介','5頁','補足40'],
 ['[16] Luce（2008）','項目間の比較を述べる確率のモデル','15頁','補足4'],
 ['[17] Llamazares（2024）','優先順位から重みを求める順位和重み','22頁','補足10']
],{pt:15.5,hp:16,pad:10,center:[2,3]});
note([
 '文献番号とスライド番号は異なります。例えば文献番号15のKonishiらの研究は4頁が初出で、解説は補足32と33です。四つの選好推定の研究は4頁、三つの集団意思決定と共同設計の研究は5頁にまとめました。いずれも修論の参考文献番号を使っています。',
 '敷地資料からは第1・3・4班の案を参考にしました。第5班は同じ敷地に作った実験用の合成案です。実在の参加者の発話を引用したものではありません。',
 '文献16と17は比較から重みを更新する方法と比較条件の参照先です。今回の係数や関数形は研究上の設定です。次の補足からは、論文中の例と、仕組みを説明するための作例を分けて示します。'
],[loc1,...refnotes(11,15,21,22,24,23,27),book[4],book[5]]);

// Additional references, first citing the source with its original thesis number.
{
const paper = {
 11:['Reillyら','商品推薦','2.2節、4.4節',[
 '[11] Reilly, J., Zhang, J., McGinty, L., Pu, P. and Smyth, B.: Evaluating Compound Critiquing Recommenders: A Real-User Study,',
 'Proc. 8th ACM Conf. on Electronic Commerce, pp. 114–123 (2007).'],
 'https://site.uottawa.ca/~nelkadri/CSI5389/Papers/35-Compound_Critiquing_Recommenders.pdf','§3.2（MAUT）と§4（利用者実験の所要回数）'],
 15:['Konishiら','自動交渉','2.3節、4.4節',[
 '[15] Konishi, Y. et al.: Preference Estimation via Opponent Modeling in Multi-Agent Negotiation,',
 'Findings of the Association for Computational Linguistics: ACL 2026, pp. 28049–28058 (2026).'],
 'https://aclanthology.org/2026.findings-acl.1398.pdf','§§3.1–3.3（提案と発話の利用）、§§4.1–4.3、表1（交渉条件と結果）'],
 21:['Sobrieら','項目ごとの価値','2.3節、4.3節、付録B',[
 '[21] Sobrie, O., Gillis, N., Mousseau, V. and Pirlot, M.: UTA-poly and UTA-splines: Additive value functions with polynomial marginals,',
 'European Journal of Operational Research, Vol. 264, No. 2, pp. 405–418 (2018).'],
 'https://arxiv.org/pdf/1603.02626','公開原稿の表1・2、図1（4案の例）。掲載誌は修論文献[21]に対応'],
 22:['Jovineら','選択と重みの調整','2.3節、4.3〜4.4節',[
 '[22] Jovine, A. S., Ye, T., Bahk, F., Wang, J., Ford, M., Shmoys, D. B. and Frazier, P. I.: LISTEN to Your Preferences:',
 'An LLM Framework for Multi-Objective Selection, Proc. 35th International Joint Conf. on Artificial Intelligence, pp. 3621–3629 (2026).'],
 'https://ijcai.org/proceedings/2026/0403.pdf','§3.2、Algorithm 1（LISTEN-U）、§4.1（航空便等の課題）'],
 24:['Bakkerら','合意文の選択','2.3節、4.6節',[
 '[24] Bakker, M. A., Chadwick, M. J., Sheahan, H. R., Tessler, M. H., Campbell-Gillingham, L., Balaguer, J., McAleese, N., Glaese, A.,',
 'Aslanides, J., Botvinick, M. M. and Summerfield, C.: Fine-tuning language models to find agreement among humans with diverse',
 'preferences, Advances in Neural Information Processing Systems 35, pp. 38176–38189 (2022).'],
 'https://proceedings.neurips.cc/paper_files/paper/2022/file/f978c8f3b5f399cae464e85f72e28503-Paper-Conference.pdf','図1、原論文5頁の社会的厚生関数、要旨（意見を除いた比較）'],
 23:['Ghavamiら','土地利用計画','2.3〜2.5節、表2.1、4.5〜4.6節',[
 '[23] Ghavami, S. M., Taleai, M. and Arentze, T. A.: An intelligent web-based spatial group decision support system to investigate',
 'the role of the opponents’ modeling in urban land use planning, Land Use Policy, Vol. 120, p. 106256 (2022).'],
 'https://pure.tue.nl/ws/portalfiles/portal/206952569/1_s2.0_S0264837722002836_main.pdf','§3.2、式(4)（評価）、§4.2、式(5)（交換と会議の進め方）、§4.3（対象地）'],
 27:['Hanら','オフィスの共同設計','2.4〜2.5節、表2.1、4.5〜4.6節',[
 '[27] Han, B., Dong, Z., Zhang, J., Wen, R., Hirai, T., Clark, A. and Piumsomboon, T.: Exploring Mediation by an Embodied Virtual Agent',
 'in Immersive Triadic Collaborative Decision-Making, IEEE Transactions on Visualization and Computer Graphics, Vol. 32, No. 5,',
 'pp. 4451–4460 (2026).'],
 'https://doi.org/10.1109/TVCG.2026.3679103','pp.4453–4454（環境と仲介）、p.4457（P7とP8の会話例）']
};
const begin=(no,t,subtitle,src,part='')=>{
 const p=paper[no],i=id+1,lines=p[3];
 bib[i]={top:lines.length===3?637:653,h:lines.length===3?66:51,lines};
 page(supp(i-29,'関連研究　'+(i<66?'個人の選好':'複数人の評価と提案')+'　'+p[0]+' ['+no+']　'+p[1]+(part?'　'+part:'')),t,subtitle,p[2]+'　　'+src);
};
const notes=(n,cues,more=[])=>note(cues,[paper[n][3].join(' '),paper[n][5]+'。 '+paper[n][4],...more]);
const summary=(v,y=578,pt=18)=>mid(56,y,1168,v,pt,T,true,52);
const desc=(x,y,w,v,pt=17.5,h=86,c=C)=>tx(x,y,w,h,v,pt,c,false,'left','説明',{verticalAlignment:'top'});
const sh=(x,y,w,v,c=N)=>head(x,y,w,v,18.5,c);

// 60
begin(11,'商品のどこを変えたいかを選ぶと、推薦がどう変わるか',
 'Reillyらは、価格や重さをまとめて変える選択肢を示し、利用者が選んだ組合せから好みを更新した',
 '商品推薦のうちMAUT方式。PCの価格・質量・選択は説明用の作例。広場の再要求は補足5。');
sh(56,171,1168,'ノートPCの推薦　　価格と重さを使った説明用の作例');
tb(56,224,[248,180,185,555],[52,61,61,61],[
 ['候補','価格','重さ','今のPCから変わる点'],
 ['今のPC','12万円','1.2 kg','比較の基準'],
 ['候補Aを選択','9万円','1.5 kg','3万円安くなり、0.3 kg重くなる'],
 ['候補B','14万円','0.9 kg','2万円高くなり、0.3 kg軽くなる']
],{right:[1,2],hi:[2],pt:17.5});
sh(56,478,1168,'選んだPCを次の基準にする');
desc(56,526,1168,'価格と重さの目標を9万円と1.5 kgに移し、以前の目標との差に応じて各項目の重みも変える。',17.5,49);
summary('広場では、同じ希望が再び出たとき、前の案でどこまで実現できたかも調べる。');
notes(11,[
 '例えば「もっと安く」とだけ伝えた人が、少し重くなってもよいかは分かりません。二つの変化をまとめて選んでもらえば、どんな交換条件なら選ぶのかを観察できます。ここでは二つの候補に絞っています。',
 '論文で比較された二つの方式のうち、多属性効用理論を使うMAUT方式を取り上げました。まず効用の高い商品を5件選び、基準の商品と比べた変更点を示します。選んだ変更に対応する商品が、次に比べる基準になります。',
 '利用者実験では、商品を決めるまでの平均回数が少ない方式はPCとカメラで異なりました。重みを更新すればいつも早く決まるとはいえません。',
 '広場では、同じ人が席をもう一度求めた時に、直前の提示案と、それよりも席を増やせた候補を調べます。条件を満たしたときにだけ重みを補正します。発話の回数だけで重要度は決まりません。'
]);

// 61
begin(15,'交渉相手の提案と発言から、何を重視するかを推定する',
 'スポーツ施設の建設をめぐり6体のAIが交渉する。全員の最低条件を満たす案は720案中3案',
 '原論文の表1から、全員が相手の選好を推定する2条件を抜粋。各条件500試行。','1 / 2');
sh(56,179,1168,'提案と発言を組み合わせる理由');
desc(56,229,1168,'一案に五つの論点が含まれるため、案だけではどの論点を重視したか絞りにくい。\n言語モデルで賛否や優先順位を読み取り、案と発言の両方を説明しやすい仮説の確率を高める。',17.5,90);
sh(56,332,1168,'6者全員が合意した試行の割合　　原論文の表1から抜粋');
tb(56,389,[535,345,288],[52,57,57],[
 ['全員が推定に使う情報','各条件の試行数','全員合意率'],
 ['交渉相手の提案履歴','500回','56%'],
 ['交渉相手の提案履歴と発言','500回','62%']
],{right:[1,2],hi:[2],pt:17.5});
summary('広場の案を作るのは支援システム。本人が何を優先するかは、本人の発言から読み取る。',576,17.5);
notes(15,[
 '交渉相手の選好を推定する方法は、相手モデリングと呼ばれます。相手自身が持ち出した提案には、その人がどの組合せを望むかが一部表れると考えます。',
 '一つの提案には複数の論点が含まれるので、それだけではどれを重視したか絞れません。論点や選択肢を好む、反対する、二つを比べるといった発言も手掛かりにして、仮説の確率をベイズ則で更新します。',
 '表はBase-OM（all）とProposed（all）の全員合意率です。どちらも全員が互いの選好を推定します。最低条件を満たす案が3通りというのは課題の性質で、合意率は500回交渉した結果です。この差を広場での効果量として使うことはできません。',
 '広場でシステムが芝生を広げたことから、本人は舗装より芝生を重視すると決めつけると、システムの選択を根拠に同じ選択を強めてしまいます。そこで本人の発話に現れた項目間の比較を使います。'
]);

// 62
begin(15,'ベイズ更新で、席の重みはどう変わるか',
 '「催しの広さより席を優先したい」と聞いた場合を、重みの仮説を二つに絞って考える',
 'ベイズ更新の説明用に作った2仮説の例。原論文の実験値とは区別する。修論の9仮説の計算は補足4。','2 / 2');
sh(56,174,1168,'広場に置き換えた作例　　発言を聞く前は、二つの仮説が同じくらい確からしい');
tb(56,231,[252,190,230,258,238],[53,68,68],[
 ['仮説','席の重み','聞く前の確率','発言の出やすさ','聞いた後の確率'],
 ['席を重視する人','0.8','50%','0.8','80%'],
 ['広さを重視する人','0.2','50%','0.2','20%']
],{right:[1,2,3,4],hi:[1],pt:18});
line(56,439,1168,'仮説ごとに、聞く前の確率に発言の出やすさを掛ける。0.5 × 0.8 と 0.5 × 0.2 の比は 4 対 1。',16.5);
sh(56,504,1168,'席を重視する確率と、席に付ける重みは別の値');
line(56,548,1168,'席の重みを、聞いた後の確率で平均する。聞く前は 0.50、聞いた後は 0.8 × 80% ＋ 0.2 × 20% ＝ 0.68。',17);
summary('同じ希望を繰り返したときの補正は、このベイズ更新と分けて行う。',594,17.5);
notes(15,[
 'このページは仕組みを理解するための作例です。Konishiらの交渉実験で得た値や、広場の対話で観測した値とは異なります。二つの仮説で、席と広さの重みは順に（0.8、0.2）と（0.2、0.8）とします。',
 '0.8と0.2は、各仮説が正しいとすると席を優先すると言いそうな度合いです。これを尤度と呼びます。事前確率を掛けると0.5×0.8＝0.4と0.5×0.2＝0.1です。合計0.5で割ると、発言後の仮説の確率は80%と20%になります。',
 '次に各仮説での席の重みを、仮説の確率で平均します。発言前は0.50、発言後は0.68です。80%は仮説の確率です。席の満足度に掛けるのは0.68です。',
 '修論のL字型広場の作例は仮説を9通り置くため、約0.633になります。対話実験3では優先比較の抽出が0件でした。この作例から実対話でも更新が生じたと読むことはできません。'
],['[16] Luce, R. D. (2008). Luce’s choice axiom. Scholarpedia 3(12), 8077. https://doi.org/10.4249/scholarpedia.8077','本資料の15頁、補足4・5。']);

// 63
begin(21,'合計が同じ4案に、どうして好みの差がつくのか',
 'Sobrieらは、どの案を好むかという判断から、項目ごとに測定値を点数へ換算する関数を推定した',
 '公開原稿の表1・2と図1をもとに再構成。曲線の列はUTA-polyの例。','1 / 2');
sh(56,171,1168,'原論文の例　　aとbは同じくらい好ましく、cはdより好ましいとする');
tb(56,226,[113,157,157,196,263,282],[50,52,52,52,52],[
 ['案','項目1','項目2','想定した順位','直線で換算した合計点','曲線で換算した合計点'],
 ['a','100','0','同率1位','0.50','0.50'],
 ['b','0','100','同率1位','0.50','0.50'],
 ['c','25','75','2位','0.50','0.46'],
 ['d','75','25','3位','0.50','0.33']
],{pt:17,hp:15.5,center:[0,3],right:[1,2,4,5],inks:{'3,5':T,'4,5':T}});
desc(56,506,1168,'aとbが同点になるよう、両項目を同じ割合で換算すると、どの案も合計100を200で割って0.50になる。\n項目ごとに点の伸び方を変えれば、cとdの好みの差も表せる。',17,75);
summary('この「値を何点と見るか」が、広場の研究でいう満足度関数に対応する。',587,18);
notes(21,[
 '表は原論文の説明例です。項目1と項目2の値は、全ての案で計100になります。右から二列目は各項目を一本の直線で換算した場合です。',
 'aとbを同点にしようとすると、どちらの100点も同じ価値でなければなりません。どちらの項目も0から100まで一定の割合で点が増えるとすれば、cとdを区別できません。',
 'この論文では、項目ごとの部分価値関数を足して案の点数を作ります。好みの順序を手掛かりに、一つの多項式や、区間ごとの多項式を滑らかにつないだスプラインを当てはめます。表の右端は多項式を用いたUTA-polyの例です。',
 '測った量が増えるほど点は原則として下がりませんが、どこでどれだけ点が伸びるかは変えられます。ここが項目の重みだけを調整する方法との違いです。'
]);

// 64
begin(21,'「9席あれば十分」なら、席の重みを下げてよいか',
 '修論の規則を使った作例。木の種類を問わず、木の近くにある席を数える',
 '修論で定めた換算規則の説明例。木の種類を問わない「木の近くの席」を対象とする。','2 / 2');
{
 const labels={typeface:F,fontSize:'14pt',fill:N},a=[0,3,6,9,12,15,18,21,24,27,30];
 const series=[['9席で十分',9,O,'square'],['数量の指定なし',69,T,'circle']].map(([name,b,c,icon])=>({name,categories:a.map(String),values:a.map(n=>Number(Math.min(n/b,1).toFixed(10))),smooth:false,line:{style:'solid',width:3.8,fill:c},marker:{symbol:icon,size:6,fill:c},fill:c}));
 s.charts.add('line',{position:pos(53,173,597,386),title:'木の近くの席数と満足度',titlePlacement:'aboveChart',titleTextStyle:{...labels,bold:true,fontSize:'17pt'},series,categories:a.map(String),lineOptions:{grouping:'standard',smooth:false},hasLegend:true,legend:{position:'top',overlay:false,textStyle:labels},xAxis:{position:'bottom',textStyle:labels,title:{text:'席数（席）',textStyle:labels},majorGridlines:null,line:{fill:N,width:1}},yAxis:{position:'left',min:0,max:1,majorUnit:.25,title:{text:'満足度',textStyle:labels},numberFormatCode:'0.00',textStyle:labels,majorGridlines:{width:1,fill:'#CAD8DB'}},chartFill:W,chartLine:{fill:'none',width:0}});
}
sh(678,177,542,'「9席あれば十分」',O);
desc(678,229,543,'6席で約0.67、9席で1になる。\n9席から12席へ増やしても点は同じ。',17.5,79);
sh(678,326,543,'「もっと増やしたい」',T);
desc(678,379,546,'十分な量が分からないため、修論では\n席数を換算用の69席で割る。設置上限の\n30席でも、満足度は約0.435にとどまる。',17,130);
line(678,511,546,'尺度の根拠は、置き場23か所 × 3席。',17,N,true);
summary('重みを下げると、9席に届く前の増席まで低く評価してしまう。そこで9席から先だけ点を止める。',580,17);
notes(21,[
 '9席あれば十分という人も、今3席しかなければ増席を非常に重視するかもしれません。単に席の重みを小さくすると、まだ足りないときの増席まで評価が下がります。そこで必要量に達した後の点の伸び方を変えます。',
 'この図は修論の規則を使った説明用の計算です。橙色は席数を9で割って1で止めます。緑色は数量を指定せず増やす希望の例です。木の種類を問わない項目では、置き場の数に基づく69席を尺度にしています。境南で置けるベンチは10台、計30席までです。',
 '30÷69は約0.435ですが、当人が43.5%しか満足しないと測れたわけではありません。上限まで全席が木の近くにあると仮定した場合の換算値です。',
 'Sobrieらは案の優劣から関数を推定します。広場では発言を分類し、設計者があらかじめ決めた関数を選びます。Sobrieらの論文は分母69の根拠ではありません。'
],['図は修論第2.3節の9席の例と第4.3節の満足度関数、表4.2、付録Bを使った説明用の計算。']);

// 65
begin(22,'言語モデルが自分で選んだ便を見直すと、何が変わるか',
 'LISTEN-Uでは、言語モデルが本人の希望と首位の候補を見比べ、重みを調整する',
 '航空便選択の説明用に作った2便、2項目の例。論文の比較方式LISTEN-Tとは別。');
sh(56,173,1168,'説明用の作例　　利用者の希望は「旅費を抑えたいけれど、乗り継ぎは避けたい」');
tb(56,231,[216,207,206,273,266],[53,62,62],[
 ['候補','運賃','乗り継ぎ','最初の得点','見直し後の得点'],
 ['A便','2万円','1回','0.7','0.4'],
 ['B便','3万円','なし','0.3','0.6']
],{right:[1,2,3,4],inks:{'1,3':T,'2,4':T},pt:18});
desc(56,431,1168,'安い便、直行便に各1点を与える。安さの重みを0.7、直行の重みを0.3にすると、A便が首位。',17.5,47);
desc(56,500,1168,'言語モデルがA便の乗り継ぎを問題と判断し、重みを0.4と0.6に変える。全候補を採点し直すと、\n直行のB便が首位になる。',17,76);
summary('広場では、案を見た本人役の発言を受けて、希望の水準や重みを更新する。',587,18);
notes(22,[
 '例えば二つの候補しかないとします。Aは安いので安さが1、乗り継ぎがあるので直行が0。Bは逆に0と1です。重みを掛けて足せば表の得点になります。この便も数値も説明用です。',
 'LISTEN-Uは本人が最初に書いた希望から、言語モデルが数値項目の重みを決めます。全候補を共通の尺度に換算して採点し、首位の候補については実際の価格や数値以外の属性も読ませます。言語モデル自身に批評させ、重みを見直して、全候補をもう一度採点します。',
 'Reillyらでは利用者が変更の組合せを選びました。ここでは批評するのも言語モデルです。広場では案を見た各本人役の反応を受け、何席で十分かと席をどれだけ重視するかを別々に記録します。',
 'この手順が調整するのは線形の効用関数の重みです。9席を超えたら点を上げないという換算方法は別に決める必要があります。'
]);

// 66
begin(24,'意見の異なる人が、そろって賛同できそうな文をどう選ぶか',
 'Bakkerらは、3〜5人の意見をもとに複数の文案を作り、一人ずつの賛同の予測から候補を絞った',
 '原論文の図1に沿った要約。速度制限は原論文の問いの一例。','1 / 2');
sh(56,171,1168,'問いの例　　道路の制限速度を下げるべきか');
tb(56,225,[290,878],[50,65,65,65,65],[
 ['段階','誰が何をするか'],
 ['意見を書く','参加者が一人ずつ自分の考えを書く。言語モデルが複数の文案を作る。'],
 ['賛同を予測する','各人の意見と文案を照らし、モデルが一人ずつの賛同の度合いを予測する。'],
 ['一案を選ぶ','各人の予測値を集団の得点にまとめ、最も高い文案を選ぶ。'],
 ['本人に確かめる','参加者が、選ばれた文案や他の条件の文案への賛同を7段階で評価する。']
],{pt:17,hi:[3]});
summary('広場でも、候補を比べるための推定効用と、提示後に本人役が示す受容を区別する。',565,17.5);
notes(24,[
 '例えば、制限速度を下げると安全になるという人と、移動時間を心配する人がいたとします。この二つの理由は説明用に補ったものです。最初に一人ひとりの意見文を別々に集めるのがポイントです。',
 '文案を生成する言語モデルと、各人がその文案をどう評価しそうかを予測するモデルには、別の仕事があります。後者は、人が実際に文案を評価したデータから学習しています。',
 '論文では一部の人の意見を文案の生成から外す条件も調べました。自分の意見が含まれなかった人は、その文案に異議を示しやすくなりました。',
 '広場で選ぶのは、言葉で書かれた合意文に代わる具体的な配置です。測った席数や面積から個人別の効用を計算します。本人役が同意したかどうかは、別途、提示後の発話を見ます。'
]);

// 67
begin(24,'同じ二人の評価でも、まとめ方で首位が変わる',
 '一人ずつの予測値を集団の得点に変える規則を、社会的厚生関数という。平均と最低点の二通りを比べる',
 '2人の仮想得点で集約だけを説明した作例。実際の参加者の回答や原論文の結果ではない。','2 / 2');
sh(56,169,1168,'説明用の作例　　賛同の予測を0〜1で表し、1に近いほど賛同しやすいとする');
tb(56,222,[245,208,208,254,253],[50,66,66],[
 ['文案','甲の予測値','乙の予測値','二人の平均','二人の最低点'],
 ['案A','0.90','0.40','0.65','0.40'],
 ['案B','0.60','0.60','0.60','0.60']
],{right:[1,2,3,4],inks:{'1,3':T,'2,4':T},pt:18});
sh(56,429,555,'平均を最大にすると案A',N);
sh(655,429,566,'最低点を最大にすると案B',N);
desc(56,479,552,'甲の高い得点が平均を押し上げる。\nただし、乙の予測値は0.40にとどまる。',17.5,80);
desc(655,479,569,'賛同しにくい人の得点に注目すると、\n案Bでは二人とも0.60になる。',17.5,80);
summary('広場では、先の条件が同じなら、平均不満、最大不満の近似値、編集の負担の合計を最小にする。',569,17);
notes(24,[
 '同じ得点表を、列を変えて二度読みます。平均ならAの0.65がBの0.60を上回ります。低い方の点ならAの0.40よりBの0.60が高くなります。',
 'この表は、Bakkerらが扱った集約方法の両端を二人で説明した例です。原論文の人による評価は7段階で、表の0から1の値は説明用です。どちらのルールが一般に望ましいかは、この計算だけでは決まりません。',
 '広場の提案方式は、まず配置の制約、明示された必須条件、名指し操作の未達数を確認します。その先で各人の推定効用を1から引き、平均不満と最大不満の近似値、編集ペナルティの合計を小さくします。',
 '同じ二人の評価でもまとめ方で選ぶ案が変わり得ます。希望の優先度を推定する問題と、二人の評価をどう扱うかという問題を分けて考える理由です。'
],['本資料20頁、補足6・7。修論の式（4.10）。']);

// 68
begin(23,'土地の使い方を変えると、ほかの担当者は受け入れるか',
 'Ghavamiらは、住宅・商業・教育・医療・緑地の各担当者が、288区画の使い方を話し合う過程を調べた',
 '原論文の2回の会議を要約。緑地と住宅の入れ替えは仕組みを示す作例。');
sh(56,173,1168,'仕組みを示す作例　　緑地をどの区画に移すか');
desc(56,221,1168,'「その土地が緑地にどれだけ向くか」を点数で表す。緑地担当者が改善幅の下限を決めると、\nシステムはその下限を超える改善が見込める区画で、緑地と住宅の場所を入れ替える。',17,84);
tb(56,325,[229,481,458],[53,85,85],[
 ['会議','システムが扱う情報','担当者がすること'],
 ['第1回','選択から、本人の得点、他者の平均点、\n最高点と最低点の差の重みを推定','各案が自分やほかの担当者にとって\nどのくらい良いかを見て選ぶ。'],
 ['第2回','前回の推定を使い、ほかの担当者が\n修正案を受け入れる確率を表示','予測を参考に変更の下限を調整し、\n候補から望む案を選ぶ。']
],{pt:16.5,hp:16});
summary('広場では、支援側が各人の希望を配置ごとに採点し、一案を選んで二人に提示する。',578,17.5);
notes(23,[
 '担当者は、例えば緑地をどこに移せば緑地に向く場所を増やせるかを考えます。区画の用途を交換するので、緑地の総区画数を増やさずに場所を変えられます。緑地と住宅の交換は説明用です。',
 '第1回の会議では、各担当者がどの案を選ぶかを記録します。自分の担当用途に適した度合い、他者の平均、全員の最大値と最小値の差を、どの程度重く見ているかを推定します。',
 '第2回は、他者が変更を受け入れそうかという予測を案の修正時に示します。各担当者が案を選び、全員が一致しなければ最多の支持を得た案を次の検討の出発点にします。予測値と実際の選択は区別します。',
 '広場の提案方式が出すのは本人の受容確率ではありません。席や面積などを測って編集候補を評価し、一案を二人に見せてから双方の反応を確認します。'
]);

// 69
begin(27,'目標の違う二人に、仮想空間の仲介役は何を提案したか',
 'Hanらのオフィス設計では、二人が同じ予算の中で、幸福度と生産性をそれぞれ重視して家具を選んだ',
 '原論文のP7・P8とエージェントの会話を要約。点数は提案時の説明。');
sh(56,170,1168,'原論文の相談例　　今の部屋の幸福度を維持しながら、生産性を上げたい');
tb(56,226,[284,884],[52,62,62,80],[
 ['誰の立場か','相談の内容と提案'],
 ['人事担当のP7','今の部屋の幸福度に満足している。'],
 ['業務担当のP8','生産性が低い。幸福度を下げずに改善する方法を尋ねた。'],
 ['仮想エージェント','標準の机を上位の机に交換するよう勧めた。\n生産性が1点、幸福度が2点上がると説明した。']
],{pt:17,hi:[3]});
line(56,505,1168,'家具を実際に動かすのは参加者。点数は実験用に家具ごとに設定されている。',16.5);
summary('広場では、支援側が編集できる候補を列挙し、各人の希望がどこまで実現するかを比べる。',569,17.5);
notes(27,[
 '同じ架空のオフィスを二人で設計する研究です。家具の種類に、費用、幸福度、生産性の点数があらかじめ設定されています。参加者が人事と業務の役割を分担しました。',
 '論文中のやり取りの要約です。P7は今の幸福度を評価し、P8は生産性の不足を問題にしました。仲介役は標準の机から上位の机への交換を提案しました。表の点数は提案時の説明で、この会話だけから実際に交換したとも二人が合意したともいえません。',
 '原論文は、仲介役がいない条件、音声だけの条件、仮想空間内に姿もある条件で共同作業を調べました。机の得点の差は、仲介役の有無による実験効果とは別です。',
 'この修論の焦点は、本人ごとの発話、希望の水準と重要度、編集候補、選択、提示後の反応を対応付けることです。提案に希望が入らなかったとき、候補がなかったのか、比較で他の候補を選んだのかまで調べられます。'
]);
}


if(slides.length!==69)throw Error('slide count');
if (!sl.cues)throw Error('missing notes');
console.log('Width review',sizing);
await fs.writeFile("work/talk.json",JSON.stringify(slides,null,2));
await fs.writeFile("work/groups.json",JSON.stringify(mapGroups));
await (await PresentationFile.exportPptx(P)).save("work/raw.pptx");
const py=process.env.RUNTIME_PYTHON;
execFileSync(py,["-B","src/group.py"],{stdio:"inherit"});
execFileSync(py,["-B","src/preserve.py"],{stdio:"inherit"});
const out=path.join(root,'work','checked-'+Date.now());await fs.mkdir(out);
const owners=[...new Set(tables)];
await finalizePresentation({
 workspaceDir:root,candidatePath:path.join(root,'work/revised.pptx'),sourcePresentationPath:sourceDeck,finalPath:path.join(out,'talk.pptx'),pythonExecutable:py,
 integrityValidatorPath:tools+"inspect_presentation_package_integrity.py",layoutValidatorPath:tools+"inspect_presentation_layout_geometry.py",
 explicitTotalSlideCount:69,
 layoutArgs:['--cover-role','preserve','--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry',...owners.flatMap(n=>['--require-native-table-slide',String(n)])],
 requiredNativeTableOwnerSlides:owners,requiredNativeChartOwnerSlides:[13,64],requiredEmbeddedWorkbookChartOwnerSlides:[13,64],fontPolicy,verifyArtifactToolImport:true,receiptPath:out+'.validation.json'});
await fs.copyFile(path.join(out,'talk.pptx'),'work/checked.pptx');
await fs.copyFile(out+'.validation.json','work/validation.json');
