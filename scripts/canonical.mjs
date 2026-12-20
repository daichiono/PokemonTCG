import { createHash } from 'node:crypto';
export function canonical(value) {
  if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
  if(value!==null&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';
  return JSON.stringify(value);
}
export function hash(payload) {return 'sha256:'+createHash('sha256').update(canonical(payload),'utf8').digest('hex');}
