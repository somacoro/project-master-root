import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import crypto from 'node:crypto';
import { Presentation, PresentationFile } from '@oai/artifact-tool';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.resolve(HERE, '../..');
const ROOT = path.resolve(OUT, '../../..');

if (process.argv.includes('--probe')) {
  const p = Presentation.create({ slideSize: { width: 1280, height: 720 } });
  const s = p.slides.add();
  const t = s.tables.add({ rows: 2, columns: 3, left: 60, top: 100, width: 1160, height: 200, values: [['A','B','C'],['D','E','F']] });
  const objects = {table:t, cell:t.getCell(0,0), text:t.getCell(0,0).text, rows:t.rows, columns:t.columns, presentation:p, slide:s};
  for (const [name,obj] of Object.entries(objects)) console.log(name, Object.keys(obj||{}), Object.getOwnPropertyNames(Object.getPrototypeOf(obj||{})));
  console.log('row0', t.rows[0]);
  console.log('rowProto', Object.getOwnPropertyNames(Object.getPrototypeOf(t.rows[0])));
  console.log('column0', t.columns.get(0));
  console.log('cell textStyle', t.getCell(0,0).textStyle);
  console.log('textStyleProto', Object.getOwnPropertyNames(Object.getPrototypeOf(t.getCell(0,0).textStyle)));
  console.log('margins', t.getCell(0,0).margins);
  console.log('snap', JSON.stringify(t.toSnapshot()));
  console.log('help', await p.help('tables', {depth:3}));
  const runtime=await fs.readFile('/Users/coro/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs','utf8');
  const ln=runtime.split('\n')[143];
  for(const pos of [25216]) console.log('ENCODE',pos,ln.slice(pos-300,pos+300));
  process.exit(0);
}

const W=1280, H=720;
const C={ink:'#182838',muted:'#526579',line:'#D7E0E7',pale:'#F3F6F9',blue:'#2F73B5',orange:'#BB681F',green:'#2B8264',lightBlue:'#EAF2F9',lightGreen:'#EDF6F1',lightOrange:'#FFF3E8',red:'#B4483E'};
const FONT='Hiragino Sans';
const SCRATCH=HERE, PREVIEW=path.join(HERE,'preview'), VERIFY=path.join(HERE,'verification');
const FIG=path.join(ROOT,'doc/presentations/2026-12-08_materials/figures');
const GUIDE=path.join(ROOT,'doc/presentations/2026-12-08_manual_powerpoint_guide.md');
const MANUSCRIPT=path.join(ROOT,'doc/presentations/2026-12-08_materials/manuscript_main.md');
const inspect=[];
let page=0;
const p=Presentation.create({slideSize:{width:W,height:H}});
p.theme.colorScheme={name:'Research',themeColors:{accent1:C.blue,accent2:C.orange,accent3:C.green,bg1:'#FFFFFF',bg2:C.pale,tx1:C.ink,tx2:C.muted}};

function shape(s,g,x,y,w,h,fill='#FFFFFF',stroke=C.line,sw=1){
  return s.shapes.add({geometry:g,position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:stroke,width:sw}});
}
function text(s,txt,x,y,w,h,size=28,{color=C.ink,bold=false,align='left',valign='top',role='body',fill='#00000000'}={}){
  const b=shape(s,'rect',x,y,w,h,fill,'#00000000',0);
  b.text=txt; b.text.fontSize=size; b.text.typeface=FONT; b.text.color=color; b.text.bold=bold;
  b.text.alignment=align; b.text.verticalAlignment=valign; b.text.insets={left:0,right:0,top:0,bottom:0}; b.text.wrap=true;
  inspect.push({kind:'textbox',slide:page,role,text:txt,textChars:txt.length,textLines:txt.split('\n').length,bbox:[x,y,w,h],fontSize:size});
  return b;
}
function addSlide(title,{smallTitle=false}={}){
  const s=p.slides.add(); page++; s.background.fill='#FFFFFF';
  text(s,'12/8 報告・助教相談',64,22,650,26,17,{color:C.muted,role:'header'});
  text(s,`M${String(page).padStart(2,'0')}  /  12`,1080,22,136,26,17,{color:C.muted,align:'right',role:'page'});
  if(title) text(s,title,64,68,1152,smallTitle?92:64,smallTitle?33:39,{bold:true,role:'title'});
  return s;
}
function source(s,txt){ text(s,txt,64,680,1152,24,16,{color:C.muted,role:'source'}); }
function note(s,body,sources){
  const all=`${body}\n\n【正確な出典】\n${sources.map(a=>'・'+a).join('\n')}\n\n【原稿の優先順位】\n${path.relative(ROOT,GUIDE)} 第5節を優先。詳細は ${path.relative(ROOT,MANUSCRIPT)} の対応Mページ。`;
  s.speakerNotes.setText(all); inspect.push({kind:'notes',slide:page,text:all,textChars:all.length});
}
function panel(s,x,y,w,h,{fill=C.pale,stroke=C.line,accent=null}={}){
  const b=shape(s,'roundRect',x,y,w,h,fill,stroke,1);
  if(accent) shape(s,'rect',x,y,5,h,accent,accent,0); return b;
}
function arrow(s,x,y,w,h,dir='right',color=C.muted){return shape(s,dir+'Arrow',x,y,w,h,color,color,0);}
function box(s,x,y,w,h,title,body,{fill=C.pale,color=C.ink,size=25,tsize=26}={}){
  const b=panel(s,x,y,w,h,{fill});
  text(s,title,x+18,y+14,w-36,38,tsize,{bold:true,color});
  text(s,body,x+18,y+57,w-36,h-65,size,{color}); return b;
}
function nativeTable(s,vals,x,y,widths,heights,{fontSize=24,headerFill=C.ink,firstColBold=false}={}){
  const w=widths.reduce((a,b)=>a+b,0), h=heights.reduce((a,b)=>a+b,0);
  const tables=[]; let rowY=y;
  for(let r=0;r<vals.length;r++){
    const t=s.tables.add({rows:1,columns:vals[0].length,left:x,top:rowY,width:w,height:heights[r],values:[vals[r]]});
    t.setColumnWidths(widths); t.fill='#FFFFFF'; tables.push(t); rowY+=heights[r];
    for(let c=0;c<vals[r].length;c++){
      const cell=t.getCell(0,c);
      cell.textStyle.typeface=FONT; cell.textStyle.fontSize=r===0?fontSize:fontSize;
      cell.textStyle.bold=r===0||(c===0&&firstColBold); cell.textStyle.color=r===0?'#FFFFFF':C.ink;
      cell.text.fontSize=fontSize; cell.text.bold=r===0||(c===0&&firstColBold); cell.text.color=r===0?'#FFFFFF':C.ink;
      if (vals[r][c].startsWith('PRELUDE')) {cell.text.fontSize=21;cell.textStyle.fontSize=21;}
      cell.textStyle.wrap=true; cell.text.alignment='left'; cell.text.verticalAlignment='middle';
      cell.textStyle.insets={left:16,right:16,top:10,bottom:10};
      cell.margins={left:16,right:16,top:10,bottom:10};
      cell.fill=r===0?headerFill:(r%2===1?'#F2F6F9':'#FFFFFF');
      cell.borders={top:{fill:C.line,width:1,style:'solid'},bottom:{fill:C.line,width:1,style:'solid'},left:{fill:C.line,width:1,style:'solid'},right:{fill:C.line,width:1,style:'solid'}};
    }
  }
  inspect.push({kind:'table',slide:page,role:'comparison table',values:vals,bbox:[x,y,w,h],fontSize}); return tables;
}
async function image(s,name,x,y,w,h,alt){
  const bytes=await fs.readFile(name); const im=s.images.add({blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),fit:'contain',alt});
  im.position={left:x,top:y,width:w,height:h}; inspect.push({kind:'image',slide:page,role:alt,path:name,bbox:[x,y,w,h]}); return im;
}
function maskTitle(s,x,y,w,h){shape(s,'rect',x,y,w,h,'#FFFFFF','#FFFFFF',0);}

// M01
{
  const s=addSlide('');
  text(s,'対話から得た選好を、\n後続の配置判断へ使えるか',64,76,1152,116,44,{bold:true,role:'title'});
  text(s,'3D配置を見ながら伝えた希望を、次の「いい感じに」にも反映したい。',64,206,1152,40,27);
  panel(s,64,280,498,96,{fill:C.lightBlue,stroke:'#D0E0EE'});
  text(s,'「普段は3〜4mが落ち着く」',85,302,455,54,29,{bold:true,color:C.blue});
  arrow(s,284,388,42,42,'down',C.muted);
  panel(s,64,442,498,96,{fill:C.lightGreen,stroke:'#CEE3D8'});
  text(s,'「別のベンチもいい感じに」',85,465,455,48,29,{bold:true,color:C.green});
  await image(s,path.join(ROOT,'doc/presentations/2026-12-08/assets/legacy_scene_preview.png'),612,268,604,318,'旧版の画面例');
  text(s,'旧版の画面例',612,594,604,26,18,{color:C.muted,align:'right',role:'caption'});
  text(s,'対象：ベンチと木の距離、単一物体の移動',64,554,530,48,22,{color:C.muted});
  panel(s,64,625,1152,43,{fill:C.lightGreen,stroke:C.lightGreen});
  text(s,'今回：推定状態が、直近履歴だけでは失われる情報を補った。',82,633,1116,32,27,{bold:true,color:C.green});
  text(s,'全履歴を上回る適合は示せていない。人の満足への効果は未評価。',64,682,1152,24,19,{color:C.muted,role:'limitation'});
  note(s,'研究全体の目標と今回の到達点を分けて話す。主張・比較・人の実験の範囲を相談する。対象距離はベンチと木の水平中心距離の1種類。\n画像は「旧版の画面例」。撮影日時と現行版との一致は未確認で、現行distance UIの動作や人の実験の証拠として使わない。氏名・所属は供給資料から確認できず補っていない。',['doc/14_current_status_2026-12-02.md §0〜1','doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md','doc/presentations/2026-12-08/assets/legacy_scene_preview.png','doc/presentations/2026-12-08/assets/legacy_scene_provenance.json']);
}
// M02
{
  const s=addSlide('同じ移動でも、持ち越せる意味は違う');
  const cols=[
    ['今回の操作目標','「このベンチを\n3〜4mに」','同じ要求の中だけで使う',C.blue,C.lightBlue],
    ['範囲付きの希望','「普段はどのベンチも\n3〜4mが好き」','合う対象・場面へ使う',C.green,C.lightGreen],
    ['局所的な例外','「今日はこのベンチ\nだけ離して」','一般の好みにしない',C.orange,C.lightOrange]
  ];
  cols.forEach((a,i)=>{
    const x=64+i*392; panel(s,x,190,368,340,{fill:a[4],stroke:C.line,accent:a[3]});
    text(s,a[0],x+24,216,320,44,28,{bold:true,color:a[3]});
    text(s,a[1],x+24,290,320,110,28,{bold:true});
    arrow(s,x+164,405,38,38,'down',a[3]);
    text(s,a[2],x+20,465,328,46,24,{align:'center',bold:true,color:a[3]});
  });
  text(s,'「もう少し寄せて」だけから、\n最適距離や一般的な好みは決めない。',64,574,1152,76,30,{bold:true,align:'center'});
  source(s,'出典：方法の仕様（stated・distance_pref）');
  note(s,'座標の変化だけでは編集の理由が分からない。同じ最終位置でも、操作目標・持続する希望・局所的な例外を区別する必要がある。\n一方、慎重に保留すると使えたはずの情報を取りこぼす側面もある（M08）。',['python-backend/plaza_backend/nextver/stated.py（USAGE・applicability）','python-backend/plaza_backend/distance_pref.py']);
}
// M03
{
  const s=addSlide('関連研究に対する差分候補');
  nativeTable(s,[
    ['研究','既に扱っていること','本研究の差分候補'],
    ['SPHERE\n（2026）','VR編集後の配置・履歴から、\n幾何に接地した空間選好を\n記憶・転用','提示案への距離評価を、\n範囲・期限・撤回と結び付けて\n後続選択へ使う'],
    ['Before You\nSay It\n（2026）','日常会話から条件・例外付き\n規則を更新。全履歴・要約と\n比較','操作目標・希望・受容を区別し、\n実距離と適用条件から\n配置判断を評価'],
    ['PRELUDE／\nCIPHER\n（NeurIPS 2024）','文脈付き文章選好を記憶。\n編集履歴の直接利用方式より\n短い入力・低い照会費用','距離制約と保留の得失を評価。\n構造化形式の優位は未比較']
  ],64,154,[244,446,462],[50,138,138,138],{fontSize:24,firstColBold:true});
  text(s,'外部メモリ・文脈付き適用・入力短縮そのものを新規性とは扱わない。',64,644,1152,32,24,{bold:true});
  source(s,'出典：SPHERE（2026）／Before You Say It（2026）／CIPHER（NeurIPS 2024）');
  note(s,'既存の方式が距離や文脈を扱えないとは言わない。本研究の列は差分候補で、新規性確定ではない。\nSPHEREはセッション終了後の終端配置・全操作履歴からメモリを形成し、near/farを物体中心距離へ接地する。Before You Say Itの課題は発話行動の予測。CIPHERの短い入力・低い照会費用は編集履歴を直接使う検索方式との比較で、基礎エージェントより常に安いという意味ではない。',['https://arxiv.org/html/2610.02023v1#S2.SS2','https://arxiv.org/html/2608.13454v1#S4','https://proceedings.nips.cc/paper_files/paper/2024/hash/f75744612447126da06767daecce1a84-Abstract-Conference.html','https://arxiv.org/html/2404.15269v3','doc/research/related_work/sphere.md','doc/research/related_work/before_you_say_it.md','doc/research/related_work/cipher.md']);
}
// M04 editable simplified method flow
{
  const s=addSlide('記録と、選択へ渡すメモリを分ける');
  box(s,64,168,312,134,'発話＋対象・提示案','原文と、案の実距離',{fill:C.lightBlue});
  arrow(s,384,213,44,28);
  box(s,436,168,340,134,'LLM解釈＋Python検証','意味・対象・範囲\n原文・数値・単位を照合',{size:24});
  arrow(s,784,213,44,28);
  box(s,836,168,380,134,'監査用の記録','根拠・距離・対象・課題\n範囲・撤回・失効',{size:24});
  arrow(s,1006,310,40,34,'down');
  box(s,836,356,380,146,'今回への適用判定','適用可能／未確定／不適用',{size:24});
  arrow(s,784,411,44,28,'left');
  box(s,436,356,340,146,'Cの選択用メモリ','有効な希望・評価制約\n既知範囲・未確定情報',{fill:C.lightGreen,size:24,color:C.green});
  arrow(s,384,411,44,28,'left');
  box(s,64,356,312,146,'共通の候補選択LLM','F：全履歴　R：直近履歴\nC：直近履歴＋メモリ',{size:23,tsize:25,fill:C.lightBlue});
  arrow(s,198,510,36,30,'up',C.blue);
  panel(s,64,548,1152,64,{fill:C.lightBlue,stroke:'#CBDEED'});
  text(s,'現在要求・配置・候補は全条件共通　／　現在の指示を優先',84,566,1112,38,27,{bold:true,color:C.blue});
  text(s,'評価用真値と、その時点より未来の発話は、状態形成・選択に入力しない。',64,638,1152,35,25,{bold:true,color:C.red});
  source(s,'出典：compress-v2・stated・session・selector（図01を参考に簡略化）');
  note(s,'この図はガイド指定の簡略処理図で、元のfig01は参考にした。原文・根拠・対象・課題・要求系列・有効性を記録し、今回の文脈への適用を判定する。提示案の距離は幾何計算から求め、LLMに推測させない。\n現在要求・配置・候補はメモリ経由ではなく全条件の共通入力である。観測済みの局所操作・失効情報は監査記録に残すが、評価専用の真値や未来の発話は状態形成にも選択にも入力しない。\nLLM訓練や特徴式生成ではない。本比較の選好状態は重み更新を主処理としない。F/R/Cが共通の候補選択LLMを使う比較を示す概念図。',['python-backend/plaza_backend/nextver/session.py','python-backend/plaza_backend/nextver/stated.py（current_request_info）','python-backend/plaza_backend/nextver/lang.py','python-backend/plaza_backend/nextver/compress.py（window_start）','python-backend/plaza_backend/nextver/compress_v2.py（build_memory）','python-backend/plaza_backend/nextver/selector.py（make_common）','doc/presentations/2026-12-08_materials/figures/fig01_method_flow.png']);
}
// M05
{
  const s=addSlide('何を使い、何を推論しないか');
  nativeTable(s,[
    ['入力例','使い道','推論しないこと'],
    ['このベンチを3〜4mに','今回の要求へ共通に使う','持続的な好みにしない'],
    ['普段はどのベンチも\n3〜4mが好き','範囲が合えばメモリへ','最適点・受容境界と\n同一視しない'],
    ['案に「遠すぎる」','実距離dとU＜dを記録','距離や範囲を\n勝手に補わない'],
    ['希望の範囲が不明／\n採用だけ','前者は未確定、\n後者は操作結果','一般化しない／採用だけ\nから受容を推定しない']
  ],64,150,[384,354,414],[44,62,76,76,86],{fontSize:23});
  panel(s,64,516,1152,88,{fill:C.lightGreen,stroke:'#D3E6DA'});
  text(s,'「選択用メモリ欄に入れない」≠「Cの全入力から除く」',84,530,1112,34,27,{bold:true,color:C.green});
  text(s,'現在要求と直近履歴は、別入力として残る。',84,570,1112,30,24);
  text(s,'評価用真値・未来の発話は、状態形成にも選択にも入力しない。',64,629,1152,36,26,{bold:true,color:C.red});
  source(s,'出典：stated.USAGE・compress_v2・distance_pref（全行版は準備済み資料A29）');
  note(s,'観測済みの局所操作や撤回・失効情報は監査記録に残る。過去の局所操作目標、窓外の撤回・失効値、L・U仮説の範囲はCの「選択用メモリ欄」に入れない。これはCの全入力から除去するという意味ではなく、現在要求は共通入力、直近履歴はR/Cの別入力として残る。\n適用できる希望・評価制約・既知範囲・未確定情報・窓内の利用者の制限を選択用メモリへ示す。\n評価用真値・未来の発話は、監査用状態の形成にも選択にも使わない。「渡さないものも全て監査記録に残る」とは説明しない。\n「3mくらい」は文脈により操作目標にもなる。範囲不明の例は、希望として「木から3mくらいが落ち着く」と述べたが、対象・期間が未確定な場合。採用だけから受容を推定せず、未知の範囲は未確定として残す。全行版は供給資料A29（本ファイルに付録は追加していない）。',['python-backend/plaza_backend/nextver/stated.py（USAGE: operation_target・preferred_band・acceptance_statement・relative_wish・no_preference・distance_evaluation）','python-backend/plaza_backend/nextver/compress_v2.py','python-backend/plaza_backend/distance_pref.py']);
}
// M06
{
  const s=addSlide('F・R・Cで、履歴と状態の効果を分ける');
  const cards=[['F：全履歴','全履歴',C.blue,C.lightBlue],['R：直近履歴','現在要求の系列＋\n直前の完了系列1つ',C.orange,C.lightOrange],['C：直近＋状態','Rと同じ入力＋\n実際に形成したメモリ',C.green,C.lightGreen]];
  cards.forEach((a,i)=>{const x=64+i*392; panel(s,x,144,368,108,{fill:a[3],accent:a[2]});text(s,a[0],x+20,156,328,34,26,{bold:true,color:a[2]});text(s,a[1],x+20,197,328,54,22);});
  nativeTable(s,[
    ['条件','短系列','長系列'],
    ['データ','人工8系列・16時点','人工3系列・8時点'],
    ['全選択','16時点×2＝32／条件','8時点×2＝16／条件'],
    ['距離採点','区間あり14時点×2＝28','区間あり6時点×2＝12'],
    ['履歴長','F 7〜25手番','F 20〜70手番'],
    ['直近窓','R/Cとも4手番＋対応する提示案','R/Cとも4手番＋対応する提示案'],
    ['取得','旧F/R等を再利用、C新版を取得','全48選択を新規取得']
  ],64,272,[194,479,479],[40,43,43,43,43,48,50],{fontSize:22,firstColBold:true});
  text(s,'人工台本＋規則反応＋実LLM解釈の固定履歴。履歴上限80。',64,604,1152,30,24,{bold:true});
  text(s,'同じモデル・候補・配置・現在要求。R/Cは状態欄だけが異なる。',64,642,1152,29,23,{color:C.muted});
  source(s,'出典：長系列の計画・結果／短系列の結果');
  note(s,'人工台本＋規則反応＋実LLM解釈の固定履歴診断である。自由に話すペルソナや現方式の閉ループ評価ではない。2反復は利用者数を増やしたという意味ではない。評価区間は設計者が台本の意図から定義し、人の満足を測ったものではない。\n短は人工8系列16固有時点×2＝全32選択／条件、そのうち区間あり14時点×2＝28を距離採点。F7〜25手番。長は人工3系列8固有時点×2＝全16選択／条件、そのうち区間あり6時点×2＝12を距離採点。F20〜70手番、履歴上限80。R/Cは4手番＋対応する窓内提示案1件。\n短は旧F/Rと入力不変の旧Cを再利用し、新版Cを取得。長は全48選択を同時期に新規取得。同じモデル・生成設定・候補順・現在要求・配置・参照木を使い、RとCは状態欄以外の一致を検査済み。',['doc/research/nextver_v15/compress_long_v1/plan_long_2026-12-04.md','doc/research/nextver_v15/compress_long_v1/long_sequences_v1.json','doc/research/nextver_v15/compress_long_v1/stage2/input_checks.json','doc/research/nextver_v15/compress_v1/compress_results_2026-12-04.md']);
}
// M07, data figures are the supplied PNGs as requested.
{
  const s=addSlide('');
  await image(s,path.join(FIG,'fig03_fit_short_long.png'),24,94,1232,624,'短・長系列の模擬区間内率（図03）');
  maskTitle(s,24,94,1232,44);
  text(s,'状態は直近履歴の欠落を補った',64,64,1152,55,39,{bold:true,role:'title'});
  note(s,'短系列：F28/28、R2/28、C新版26/28。旧版C25/28は準備済み資料A26。長系列：F12/12、R4/12、C10/12。\n長のC対R改善6セルは3固有時点×2反復。C対Fの差2セルは範囲不明の1固有時点×2反復。\n短F/Rはcompress-v1の旧選択を再利用し送信本文の一致を確認。C v2は新規28セル＋入力不変の旧C4セル。Fの補助14回は旧候補と14/14一致。長は全48選択を新規取得。\n成績は評価側の模擬区間内率であり、人の満足や統計的同等性ではない。状態が短い入力で判断を補った観測で、質問なしで一般的好みを発見したことや、全履歴と同等であることは示さない。全体は10/12対12/12である。',['doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json（main・pairs）','doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-short-1/report_short_v2.json（main_C_v2_with_reused_F_R）','doc/presentations/2026-12-08_materials/verification/verification_report.md（長・短系列）','doc/presentations/2026-12-08_materials/figures/fig03_fit_short_long.png']);
}
// M08
{
  const s=addSlide('全履歴との差は、範囲不明を保留した1時点');
  text(s,'Fは2.94m、Cは3.54m。評価区間の外0.04mも併記する。',64,138,1152,38,27,{bold:true,color:C.green});
  await image(s,path.join(FIG,'fig04_l3e3_distance.png'),24,190,1232,429,'L3・E3の選択距離と境界拡大（図04）');
  maskTitle(s,24,190,1232,30);
  text(s,'「木から3mくらいが落ち着く」は、対象・期間が未確定の希望。',64,637,1152,34,25);
  source(s,'出典：L3・E3の入力・選択理由／input_checks');
  note(s,'L3・E3：台本の利用者は一般的な意図だが、発話上の適用範囲が未確定（「木から3mくらいが落ち着きます」）。Cは未確定の「3mくらい」を使わず、移動量最小の3.54mを選択。Fは原文から2.94mを選択。Rも3.54m。\n評価区間[2.5,3.5]mでCは上端から0.04m外。Cの2反復が長系列の2/12＝16.7ポイント差になる。二値指標の差と距離差を併記する。区間・許容誤差は結果に合わせて変更していない。\nCには範囲不明の情報がuncertain 1として残り、単なる記録欠落とは異なる。保守的適用の取りこぼしの側面。短系列Q8・O2にも同じ型の差がある。',['doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl（L3|E3の6セル・理由）','doc/research/nextver_v15/compress_long_v1/stage2/input_checks.json（L3|E3・uncertain 1）','doc/presentations/2026-12-08_materials/figures/fig04_l3e3_distance.png']);
}
// M09 exact corrected title, no plot/axis/legend/conditions covered.
{
  const s=addSlide('');
  await image(s,path.join(FIG,'fig05_input_reduction.png'),30,130,1220,543,'長系列8時点の入力削減率（図05）');
  maskTitle(s,30,130,1220,28);
  text(s,'30%以上の入力削減と、CによるRの適合回復は、\n同じ時点では観測されなかった',64,58,1152,82,32,{bold:true,role:'corrected figure title'});
  text(s,'全8時点の入力合計はF比29.0%減。30%以上の4時点にはメモリなし1・C失敗1を含む。',64,681,1152,25,20,{bold:true,color:C.muted});
  note(s,'図05のタイトルはガイドの訂正文へ変更：\n「30%以上の入力削減と、CによるRの適合回復は、同じ時点では観測されなかった」。元画像上部タイトルだけを白い図形で隠し、訂正文を編集可能な文字で配置。プロット・軸・凡例・条件脚注は保持。\n全8時点・2反復のprompt_tokens合計でCはF比29.0%減。時点別削減率の単純平均ではない。メモリ増分はメモリあり6時点で428〜594トークン、null2時点。実API入力のC−Rで測定。\n30%以上の削減4/8時点の内訳はメモリありで成功2（Rも成功）・メモリなし1・C失敗1。CがRを回復した3時点も8.2%・25.9%・13.7%は削減しており、「削減と回復が両立しない」という一般的な意味ではない。\n対象はF20〜70手番、直近窓4項目＋窓内の提示案1件、新規取得。3人工系列から一般的な有界メモリ・長期利用耐性は結論しない。',['doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json（inputs_by_point・per_opportunity・eval_point_api）','doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl（prompt_tokens）','doc/presentations/2026-12-08_materials/figures/fig05_input_reduction.png']);
}
// M10
{
  const s=addSlide('入力削減は、総費用削減と同じではない');
  text(s,'選択費用は27.9%減。状態形成込みの利益は、配分・キャッシュ前提に依存。',64,132,1152,36,25,{bold:true,color:C.green});
  await image(s,path.join(FIG,'fig06_cost_measured_vs_model.png'),24,172,1232,498,'実測使用量による選択費用とモデル収支（図06）');
  maskTitle(s,24,172,1232,27);
  text(s,'長系列・評価時点16セル／条件。費用は台帳推計で、請求額ではない。',64,685,1152,23,19,{color:C.muted});
  note(s,'左は実測使用量×保存した設定単価による評価時点16セル／条件の選択費用。F$0.196、R$0.129、C$0.141、CはF比27.9%減。台帳推計で請求額ではなく、解釈費用は別。解釈74送信で$0.659、通信結果不明1回の予約$0.030を含む。\n右は全系列のモデル収支で、全提案をF/Cで閉ループ実行した実測総費用ではない。3系列×各22提案の推定payloadによる試算。キャッシュ割引なしで抽出を共通処理とすれば+$0.050〜0.051／系列、追加部分配分は−$0.017〜−0.021、全額負担は−$0.16〜−0.19。\nキャッシュ割引50%・90%は未確認の感度シナリオ。90%割引を置くと共通処理の場合も負になる。配分は厳密な上下限ではなく感度シナリオ。単一候補呼出しを除く保守的基準とキャッシュ感度は準備済み資料A28。実行全体$1.511558は研究のデータ取得費用。',['doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md §5','doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/report.json（eval_point_api・interpretation_actual・costs_prefix_model_estimate.all_proposals）','python-backend/data/api_ledger.jsonl','python-backend/analysis/nextver_compress_long.py（prefix_costs）','doc/presentations/2026-12-08_materials/figures/fig06_cost_measured_vs_model.png']);
}
// M11
{
  const s=addSlide('支持されたことと、残る限界');
  panel(s,64,178,552,380,{fill:C.lightGreen,stroke:'#D0E2D8',accent:C.green});
  text(s,'支持された観測',90,204,500,46,31,{bold:true,color:C.green});
  text(s,'明示情報から形成した状態が、\n人工固定履歴で\n直近窓の欠落を補い、\n後続の配置判断を回復した。',90,286,500,220,30,{bold:true});
  panel(s,640,178,576,380,{fill:C.pale,accent:C.muted});
  text(s,'未支持・未検証',666,204,524,46,31,{bold:true,color:C.muted});
  text(s,'全履歴を上回る品質\n構造化形式そのものの優位\n自然対話での訂正負担、人の満足\n状態形成込みの一般的な費用利益',666,286,524,220,28);
  text(s,'旧版の負の結果も保持：独立予備 A 50/78・B 45/78、H3は2回とも不支持。',64,603,1152,55,25,{bold:true});
  source(s,'出典：長系列結果§6／独立予備評価／数理評価');
  note(s,'主張を、明示された情報の意味・適用条件を管理し、短い文脈で判断を回復したという観測と限界に限定する。相対訂正だけから持続的好みを発見した結果ではない。\n支持：実距離・対象から採点した後続配置判断が人工固定履歴で回復。未支持・未検証：全履歴への優位、構造化対文章、範囲不明の解決、自由対話での現方式の閉ループ、人の反映感・訂正負担、一般的総費用利益。\n全履歴へ状態を足すA/Bの独立予備評価はA50/78・B45/78であり、この比較では適合改善・誤転用抑制とも支持されない。圧縮C対Rとは別の問い（準備済み資料A19〜A22）。旧版の負の結果（A17）も残す。本ファイルは本編12枚に限定しているため、付録相当の説明はこのノートと原資料を参照。\n数理評価は距離推定・範囲分離を支持した一方、要求系列の性能寄与H3は2回とも不支持（A14・A15）。数理条件で働く処理と、実LLMでの機能範囲を分けて論文へ記述する。',['doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md §6','doc/research/nextver_v15/prelim_eval_results_2026-12-03.md','doc/research/distance_v1/README.md','doc/research/distance_v1/c2c3_results_2026-12-03.md','doc/presentations/2026-12-08_materials/manuscript_appendix.md（A14・A15・A17・A19〜A22）']);
}
// M12
{
  const s=addSlide('助教に相談したい3点');
  const a=[
    ['1','中心の主張','「選好証拠の意味・範囲を管理し、\n短い入力で判断を回復」を\n修論の柱にできるか。',C.blue,C.lightBlue],
    ['2','残すべき比較','F/R/Cと数理比較でよいか。\n文章メモリ、同入力予算の\n直近履歴は必須か。',C.green,C.lightGreen],
    ['3','人の実験','約10名×20分で、本人の希望を\n伝えた後の委任・反映感・\n訂正負担をどう調べるか。',C.orange,C.lightOrange]
  ];
  a.forEach((v,i)=>{const y=161+i*136; panel(s,64,y,1152,116,{fill:v[4],accent:v[3]});text(s,v[0],88,y+20,58,66,47,{bold:true,color:v[3]});text(s,v[1],166,y+36,280,45,29,{bold:true,color:v[3]});text(s,v[2],478,y+18,708,88,26);});
  panel(s,64,605,1152,54,{fill:C.ink,stroke:C.ink});
  text(s,'12/8 報告　 →　 12/26 一次提出　 →　 1/15頃 最終提出',82,619,1116,36,27,{bold:true,color:'#FFFFFF',align:'center'});
  source(s,'出典：研究目的と期限（doc/14）／長系列結果§8／人の実験準備資料');
  note(s,'相談したいのは中心の主張・必要比較・人の実験の役割。中心は、選好証拠の意味と適用条件を管理し、短い入力で後続判断を回復したことと限界にできるか。F/R/Cと数理アブレーションに加え、同じ事実の自然言語メモリや同じトークン予算の直近履歴が必須か。\n人実験は約10名×20分の予備比較を候補とし、本人の短期希望を伝えた後の委任・反映感・訂正／確認負担に絞るかを相談する。F対Cを基本候補とするが、実験は中止とも準備完了とも決めていない。所属先の手続き・承認・研究者のリハーサル後に募集・実施する。10名で同等性や長期の好みの識別を主張しない。\n期限のみ12/8報告、12/26一次提出、1/15頃最終提出を表示。追加実験・人実験の日程は未確定。',['doc/14_current_status_2026-12-02.md §1','doc/research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md §8','doc/human_study_v2/README.md']);
}

// Inspect editable authored content and produce all-slide previews before export.
await fs.mkdir(PREVIEW,{recursive:true}); await fs.mkdir(VERIFY,{recursive:true});
const log=path.join(VERIFY,'render_verify_loops.ndjson');
let prior=''; try{prior=await fs.readFile(log,'utf8');}catch{}
const loop=prior.trim()?prior.trim().split('\n').length+1:1;
if(loop>3) throw new Error('3 render/verify loops reached');
const originals=[GUIDE,MANUSCRIPT,...['fig01_method_flow.png','fig03_fit_short_long.png','fig04_l3e3_distance.png','fig05_input_reduction.png','fig06_cost_measured_vs_model.png'].map(n=>path.join(FIG,n))];
const hashes={}; for(const f of originals) hashes[path.relative(ROOT,f)]=crypto.createHash('sha256').update(await fs.readFile(f)).digest('hex');
await fs.writeFile(path.join(SCRATCH,'inspect.ndjson'),inspect.map(a=>JSON.stringify(a)).join('\n')+'\n');
await fs.writeFile(path.join(VERIFY,'source_hashes.json'),JSON.stringify(hashes,null,2));
await fs.writeFile(path.join(SCRATCH,'presentation_snapshot.json'),JSON.stringify(p.toSnapshot(),null,2));
await fs.writeFile(path.join(SCRATCH,'presentation_proto.json'),JSON.stringify(p.toProto(),null,2));
for(let i=0;!process.argv.includes('--export-only')&&i<p.slides.items.length;i++){
  const render=await p.export({slide:p.slides.items[i],format:'png',scale:1});
  await fs.writeFile(path.join(PREVIEW,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await render.arrayBuffer()));
  console.log(`Rendered M${String(i+1).padStart(2,'0')}`);
}
if(!process.argv.includes('--export-only')) await fs.appendFile(log,JSON.stringify({loop,slides:12,rendered:12,timestamp:new Date().toISOString(),pptx:path.join(OUT,'output.pptx'),preview:PREVIEW})+'\n');
try {
  function checkFinite(obj,loc='p') {if(typeof obj==='number'&&!Number.isFinite(obj)) console.error('NONFINITE',loc,obj);else if(obj&&typeof obj==='object')for(const [k,v]of Object.entries(obj))checkFinite(v,loc+'.'+k);}
  checkFinite(p.toProto());
  const pptx=await PresentationFile.exportPptx(p); await pptx.save(path.join(OUT,'output.pptx'));
} catch(err) { console.error('PPTX_EXPORT_ERROR',err.stack?.slice(0,4000)); process.exit(1); }
console.log(path.join(OUT,'output.pptx'));
