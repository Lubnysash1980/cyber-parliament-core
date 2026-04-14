import {Seal} from './seal.js';
import fs from 'fs';
const C={levels:7,coresPerLevel:5,workersPerCore:3,repairThreshold:0.03,biasFile:'parliament_bias.json',timeDeviation:{enabled:true,nightFactor:0.8,dayFactor:1.2}};
export class CyberParliament{constructor(c={}){this.c={...C,...c};this.s=new Seal();this.b=this._l();this.h=[];this.pb=false;}
_l(){try{return JSON.parse(fs.readFileSync(this.c.biasFile)).bias;}catch(e){return 1.0;}}_s(){try{fs.writeFileSync(this.c.biasFile,JSON.stringify({bias:this.b,logHash:this.s.logHash}));}catch(e){}}
_w(i,b,id){let v=0;for(let x=0;x<20;x++)v+=Math.sin(i+id+x)*Math.cos(x);return v*b;}
_c(i,b,cid){let a=[];for(let w=0;w<this.c.workersPerCore;w++)a.push(this._w(i,b,cid*100+w));a.sort((x,y)=>x-y);return a[Math.floor(a.length/2)];}
_lv(i,b,lid){let a=[];for(let c=0;c<this.c.coresPerLevel;c++)a.push(this._c(i,b,lid*1000+c));a.sort((x,y)=>x-y);return a[Math.floor(a.length/2)];}
_con(l){let r=l*(0.98+0.04*Math.sin(Date.now()/10000));return(l+r)/2;}
_r(p,c){let ch=Math.abs(c-p)/(Math.abs(p)||1);if(ch>this.c.repairThreshold)this.b*=0.97;else this.b*=1.001;this.b=Math.min(5,Math.max(0.2,this.b));this._s();}
blockSeal(){this.s.block();console.warn('⚠️ Parliament blocked Seal');}
blockParliament(){this.pb=true;console.warn('⚠️ Seal blocked Parliament');}
process(i,h=new Date().getHours()){if(this.pb)throw Error('Parliament blocked');let s=i;if(this.c.timeDeviation.enabled){let f=1;if(h>=0&&h<6)f=this.c.timeDeviation.nightFactor;else if(h>=12&&h<18)f=this.c.timeDeviation.dayFactor;s*=f;}
let out=[];
for(let l=1;l<=this.c.levels;l++){let loc=this._lv(s,this.b,l);let o=this._con(loc);let sg;try{sg=this.s.sign({lvl:l,input:s,output:o,bias:this.b,hour:h});}catch(e){if(e.message==='Seal blocked'){this.s.unblock();sg=this.s.sign({lvl:l,input:s,output:o,bias:this.b,hour:h});}else throw e;}
out.push(sg);this._r(s,o);s=o;}
let last=out[out.length-1];if(!this.s.verify(last)){console.error('❌ Invalid seal');this.blockSeal();let avg=this.h.slice(-10).reduce((a,b)=>a+b.output,0)/10;this._r(avg,s);}
if(Math.abs(this.b-1.0)>0.03){console.warn('⚠️ Bias >3% -> Seal blocks Parliament');this.blockParliament();}
this.h.push({ts:Date.now(),output:s,bias:this.b});if(this.h.length>50)this.h.shift();return{output:s,logHash:this.s.logHash.slice(0,16),levels:out};}
getStatus(){return{bias:this.b,historyLength:this.h.length,lastOutput:this.h.slice(-1)[0]?.output,sealBlocked:this.s.isBlocked(),parliamentBlocked:this.pb};}}
