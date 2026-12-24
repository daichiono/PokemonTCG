import validate from './simulation-validator.mjs';
import {ensure,canonical,verifyStatistics} from '../src/lib/simulation-stats.mjs';
export const MAX_BYTES=8*1024*1024;
export async function rawHash(s){return 'sha256:'+Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),b=>b.toString(16).padStart(2,'0')).join('');}
// Reject duplicate keys before parsing, including escaped aliases. No opaque input is retained.
export function strictJson(text){
  let pos=0;const white=()=>{while(/\s/.test(text[pos]??'!'))pos++;};
  const string=()=>{const start=pos++;while(pos<text.length){const c=text[pos++];if(c==='"')return JSON.parse(text.slice(start,pos));if(c==='\\')pos++;}throw Error('JSON文字列が不正です');};
  function value(depth){ensure(depth<64,'JSONの階層が深すぎます');white();const c=text[pos];
    if(c==='{'){pos++;white();const keys=new Set();if(text[pos]==='}'){pos++;return;}while(true){white();ensure(text[pos]==='"');const key=string();ensure(!keys.has(key),'JSONキーが重複しています');keys.add(key);white();ensure(text[pos++]===':');value(depth+1);white();const end=text[pos++];if(end==='}')return;ensure(end===',');}}
    if(c==='['){pos++;white();if(text[pos]===']'){pos++;return;}while(true){value(depth+1);white();const end=text[pos++];if(end===']')return;ensure(end===',');}}
    if(c==='"'){string();return;}const token=/^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/.exec(text.slice(pos));ensure(token);pos+=token[0].length;
  }
  value(0);white();ensure(pos===text.length);return JSON.parse(text);
}
export async function validateEnvelope(envelope){
  ensure(envelope&&canonical(Object.keys(envelope).sort())===canonical(['content_hash','payload_json','schema','source']),'Dashboard専用JSONを選択してください');
  ensure(envelope.schema==='s13-dashboard-report-1'&&envelope.source==='simulation-local'&&typeof envelope.payload_json==='string','Dashboard専用JSONの版が不正です');
  ensure(new TextEncoder().encode(envelope.payload_json).length<=MAX_BYTES,'8MiBの上限を超えています');
  ensure(new TextDecoder().decode(new TextEncoder().encode(envelope.payload_json))===envelope.payload_json,'Unicode文字列が不正です');
  ensure(envelope.content_hash===await rawHash(envelope.payload_json),'交換JSONのハッシュが一致しません');
  const payload=strictJson(envelope.payload_json);ensure(validate(payload),'Simulation JSONの項目・型・版が不正です');
  ensure(payload.observations.every((r,i)=>i===0||payload.observations[i-1].id<r.id),'対戦IDの順序または重複が不正です');
  ensure(payload.observations_hash===await rawHash(canonical(payload.observations)),'対戦結果のハッシュが一致しません');
  const stats=verifyStatistics(payload),a=payload.analysis,c=a.conditions;
  const ids=new Set([c.before,c.after,...c.opponents.map(v=>v[0])]);
  ensure(a.recipe_metadata.length===ids.size&&new Set(a.recipe_metadata.map(v=>v.id)).size===ids.size);
  ensure(payload.reference_details.length===ids.size&&new Set(payload.reference_details.map(v=>v.version_id)).size===ids.size&&payload.reference_details.every(v=>ids.has(v.version_id)));
  for(const recipe of a.recipe_metadata){ensure(ids.has(recipe.id)&&recipe.items.reduce((n,i)=>n+i.quantity,0)===60&&new Set(recipe.items.map(i=>i.card_id)).size===recipe.items.length);ensure(recipe.content_hash===await rawHash(canonical(recipe.items)),'レシピのハッシュが一致しません');}
  ensure(a.recipe_metadata.find(v=>v.id===c.before).deck_id===a.recipe_metadata.find(v=>v.id===c.after).deck_id);
  const signatureRows=payload.observations.map(r=>({id:r.id,signature:canonical(r)}));
  return {payload,...stats,signatureRows,id:envelope.content_hash.slice(7),semanticHash:await rawHash(canonical(payload)),
          planSignature:canonical({conditions:a.conditions,recipes:a.recipe_metadata,fingerprints:payload.fingerprints}),envelope};
}
