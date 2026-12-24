import {validateEnvelope,MAX_BYTES,rawHash,strictJson} from './simulation-contract.mjs';
import {ensure,canonical} from '../src/lib/simulation-stats.mjs';
const json=(v,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'no-store'}});
const prep=(db,sql,...params)=>db.prepare(sql).bind(...params);
async function all(db,sql,...params){return (await prep(db,sql,...params).all()).results;}
async function payloadFor(db,id){
  const report=await prep(db,'SELECT * FROM simulation_reports WHERE id=?',id).first();
  if(!report)return null;
  const parts=await all(db,'SELECT part,payload_text FROM simulation_parts WHERE report_id=? ORDER BY part',id);
  ensure(parts.length&&parts.every((p,i)=>p.part===i),'Simulationの保存断片が不正です');
  const raw=parts.map(p=>p.payload_text).join('');ensure(await rawHash(raw)==='sha256:'+id,'Simulationの保存ハッシュが不正です');
  return {report,raw};
}
export async function simulation(request,db,path,actor){
  if(path!=='/api/simulations'&&!path.startsWith('/api/simulations/'))return null;
  const url=new URL(request.url),key=path.split('/')[3],action=path.split('/')[4];
  try{
    if(request.method==='GET'){
      if(path==='/api/simulations'){
        const offset=Number(url.searchParams.get('offset')??0);ensure(Number.isSafeInteger(offset)&&offset>=0);
        return json({reports:await all(db,'SELECT * FROM simulation_reports ORDER BY imported_at DESC,id LIMIT 30 OFFSET ?',offset),total:(await prep(db,'SELECT count(*) AS total FROM simulation_reports').first()).total});
      }
      ensure(/^[a-f0-9]{64}$/.test(key??''));const saved=await payloadFor(db,key);if(!saved)return json({error:'Simulation結果がありません'},404);
      if(action==='export')return json({schema:'s13-dashboard-report-1',source:'simulation-local',content_hash:'sha256:'+key,payload_json:saved.raw});
      ensure(!action);return json({report:saved.report,payload:strictJson(saved.raw)});
    }
    if(request.method!=='POST'||path!=='/api/simulations/import')return json({error:'Method not allowed'},405);
    const content=Number(request.headers.get('content-length')??0);ensure(content<=MAX_BYTES*2,'ファイルが大きすぎます');
    const reader=request.body?.getReader();ensure(reader);let size=0;const chunks=[];
    while(true){const {value,done}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_BYTES*2){await reader.cancel();throw Error('ファイルが大きすぎます');}chunks.push(value);}
    const raw=new Uint8Array(size);let offset=0;for(const chunk of chunks){raw.set(chunk,offset);offset+=chunk.byteLength;}
    const body=strictJson(new TextDecoder('utf-8',{fatal:true}).decode(raw));ensure(body&&Object.keys(body).sort().join(',')==='confirm,envelope'&&typeof body.confirm==='boolean');
    const validated=await validateEnvelope(body.envelope),{payload,id,signatureRows}=validated,a=payload.analysis;
    if(await prep(db,'SELECT id FROM simulation_reports WHERE id=? OR semantic_hash=?',id,validated.semanticHash).first())return json({error:'同じSimulation結果は取り込み済みです'},409);
    const plan=await prep(db,'SELECT identity_signature FROM simulation_plans WHERE manifest_hash=?',a.manifest_hash).first();
    if(plan&&plan.identity_signature!==validated.planSignature)return json({error:'同じ比較指紋の凍結条件が矛盾しています'},409);
    for(const r of a.recipe_metadata){
      const v=await prep(db,'SELECT * FROM deck_versions WHERE id=?',r.id).first();ensure(v&&['deck_id','version','status','parent_version_id','ruleset_id'].every(k=>v[k]===r[k]),'Dashboardの保存版が一致しません: '+r.id);
      const items=await all(db,'SELECT card_id,quantity FROM recipe_items WHERE version_id=? ORDER BY position',r.id);
      ensure(canonical(items)===canonical(r.items)&&(v.content_hash===null||v.content_hash===r.content_hash),'Dashboardのレシピが一致しません: '+r.id);
    }
    // Precheck for friendly errors; the SQL trigger also enforces this inside the atomic batch.
    for(let start=0;start<signatureRows.length;start+=200){
      const incoming=signatureRows.slice(start,start+200);
      const conflicts=await all(db,'SELECT c.condition_id FROM simulation_conditions c JOIN json_each(?) j ON c.condition_id=json_extract(j.value,\'$.id\') WHERE c.manifest_hash=? AND c.signature<>json_extract(j.value,\'$.signature\') LIMIT 1',JSON.stringify(incoming),a.manifest_hash);
      if(conflicts.length)return json({error:'同じ条件IDの保存結果が矛盾しています'},409);
    }
    const preview={id,manifest_hash:a.manifest_hash,before:a.conditions.before,after:a.conditions.after,ais:a.conditions.ais,recorded:a.physical.physical_recorded,planned:a.physical.physical_planned,completed:a.physical.physical_completed};
    if(!body.confirm)return json(preview);
    const statements=[prep(db,'INSERT INTO simulation_plans VALUES (?,?) ON CONFLICT DO NOTHING',a.manifest_hash,validated.planSignature),prep(db,'INSERT INTO simulation_reports VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',id,a.manifest_hash,payload.observations_hash,a.analysis_source_sha256,validated.semanticHash,a.conditions.before,a.conditions.after,a.physical.physical_recorded,a.physical.physical_planned,a.physical.physical_completed,new Date().toISOString(),actor.id)];
    let part=0,start=0;
    while(start<body.envelope.payload_json.length){let end=Math.min(start+100000,body.envelope.payload_json.length);if(end<body.envelope.payload_json.length&&/[\uD800-\uDBFF]/.test(body.envelope.payload_json[end-1]))end--;statements.push(prep(db,'INSERT INTO simulation_parts VALUES (?,?,?)',id,part++,body.envelope.payload_json.slice(start,end)));start=end;}
    for(let start=0;start<signatureRows.length;start+=200)statements.push(prep(db,"INSERT INTO simulation_conditions SELECT ?,json_extract(value,'$.id'),json_extract(value,'$.signature') FROM json_each(?) WHERE true ON CONFLICT DO NOTHING",a.manifest_hash,JSON.stringify(signatureRows.slice(start,start+200))));
    try{await db.batch(statements);}catch(e){if(/simulation_(?:condition|plan)_conflict|UNIQUE constraint/.test(String(e)))return json({error:'重複または凍結条件の矛盾により取り込みを取り消しました'},409);throw e;}
    return json(preview,201);
  }catch(error){return json({error:error instanceof Error?error.message:'Simulationを処理できませんでした'},400);}
}
