// Embedded previews for versions that cannot edit Office Math.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
const sharp=createRequire(path.resolve('work/nodeenv.cjs'))('sharp');
const folder='work/formula/';
const names=Object.keys(JSON.parse(await fs.readFile(folder+'list.json','utf8')));
for(const name of names){
 const svg=await fs.readFile(folder+name+'.svg');
 const sized=Buffer.from(svg.toString().replace(/(width|height)="([0-9.]+)pt"/g,(_,axis,n)=>axis+'="'+(Number(n)*12)+'px"'));
 await sharp(sized,{density:72}).png().toFile(folder+name+'.png');
}
