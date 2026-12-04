import {Canvas} from 'skia-canvas';
const c=new Canvas(1,1),ctx=c.getContext('2d');ctx.font='27px "Hiragino Sans W3"';
for(const t of ['構造化・数理','人工入力・LLM利用者役の診断','v15 A/B／短・長F/R/C','H3','あいうえお'])console.log(t,ctx.measureText(t).width);
