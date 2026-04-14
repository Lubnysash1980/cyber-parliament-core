import crypto from 'crypto';
export function sha256(d){return crypto.createHash('sha256').update(JSON.stringify(d)).digest('hex');}
export function doubleSha256(d){return sha256(Buffer.from(sha256(d),'hex'));}
export class Seal{constructor(h='GENESIS'){this.lastHash=sha256(h);this.logHash=this.lastHash;this.blocked=false;}
sign(d){if(this.blocked)throw Error('Seal blocked');const p={data:d,prevHash:this.lastHash,ts:Date.now()};const h=doubleSha256(JSON.stringify(p));this.lastHash=h;this.logHash=sha256(this.logHash+h);return{...p,sealHash:h};}
verify(s){const{data,prevHash,ts,sealHash}=s;const e=doubleSha256(JSON.stringify({data,prevHash,ts}));return e===sealHash;}
block(){this.blocked=true;}unblock(){this.blocked=false;}isBlocked(){return this.blocked;}}
