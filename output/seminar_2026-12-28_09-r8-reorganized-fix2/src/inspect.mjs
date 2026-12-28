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
const edit=await pres.inspect({select:'$.slides[1,3,9,12]',include:['id','index','layout','title','elements.id','elements.kind','elements.name','elements.text','elements.position','notes.text']});
const full=await pres.inspect({select:'$.slides[*]',include:['index','title','elements.text','notes.text']});
const first={};for(const slide of full.records) for (const c of slide.elements.flatMap(e=>[...(e.text||'').matchAll(/\[(\d+)\]/g)])){first[c[1]]??=slide.index+1}
console.log(pres.slides.items.length,masters,edit.recordCount,first);
if (pres.slides.items.length!==50 || JSON.stringify(first)!==JSON.stringify({1:2,15:4,16:10,17:13,23:4,27:4})) throw Error('Citation map: '+JSON.stringify(first));
await fs.writeFile('work/'+tag+'.json',JSON.stringify({masters,placeholders,layout:layout.ndjson,slide:edit.records,first},null,2));
