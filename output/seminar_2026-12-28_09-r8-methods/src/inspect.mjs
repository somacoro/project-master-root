import fs from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';
const req=createRequire(path.resolve('work/runtime.cjs'));
const {PresentationFile,FileBlob}=await import(req.resolve('@oai/artifact-tool'));
const [f,tag]=process.argv.slice(2);
const pres=await PresentationFile.importPptx(await FileBlob.load(f));
const layout=await pres.inspect({kind:'layout',maxChars:4500});
const masters=pres.masters.items.map(x=>[x.name,x.id]);
const placeholders=pres.layouts.items.map(x=>[x.name,x.placeholders.summary()]);
const edit=await pres.inspect({select:'$.slides[7,8,9,10,11,12,13,14,15,16,17,18,19]',include:['id','index','layout','title','elements.id','elements.kind','elements.name','elements.text','elements.position','notes.text']});
const full=await pres.inspect({select:'$.slides[*]',include:['index','title','elements.text','notes.text']});
const first={};for(const slide of full.records) for (const c of slide.elements.flatMap(e=>[...(e.text||'').matchAll(/\[(\d+)\]/g)])){first[c[1]]??=slide.index+1}
console.log(pres.slides.items.length,masters,edit.recordCount,first);
const expected=tag==='before'?{1:2,11:4,15:4,16:11,17:14,21:4,22:4,23:5,24:5,27:5}:{1:2,11:4,15:4,16:15,17:22,21:4,22:4,23:5,24:5,27:5};
if(pres.slides.items.length!==(tag==='before'?61:69) || JSON.stringify(first)!==JSON.stringify(expected)) throw Error('Citations: '+JSON.stringify(first));
await fs.writeFile('work/'+tag+'.json',JSON.stringify({masters,placeholders,layout:layout.ndjson,slide:edit.records,first},null,2));
