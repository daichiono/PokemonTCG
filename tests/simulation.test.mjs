import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync} from 'node:fs';
import {simulation} from '../PokeTCGDashboard/worker/simulation.mjs';
import {rawHash,strictJson,validateEnvelope} from '../PokeTCGDashboard/worker/simulation-contract.mjs';
import {canonical,seedDetails,jobsFor,group,summary,paired,dimensions} from '../PokeTCGDashboard/src/lib/simulation-stats.mjs';
const fixture=JSON.parse(readFileSync('Shared/fixtures/simulation-report.json','utf8'));
const legacy=JSON.parse(readFileSync('Shared/fixtures/simulation-legacy-report.json','utf8'));
const actor={id:'unit-test-member'};
function setup(){
  const sql=new DatabaseSync(':memory:');for(const file of readdirSync('PokeTCGDashboard/migrations').filter(f=>f.endsWith('.sql')).sort())sql.exec(readFileSync('PokeTCGDashboard/migrations/'+file,'utf8'));
  const db={prepare(query){return {bind(...params){const p=sql.prepare(query);return {async all(){return {results:p.all(...params)};},async first(){return p.get(...params)??null;},async run(){return p.run(...params);}};}};},async batch(statements){sql.exec('BEGIN');try{for(const s of statements)await s.run();sql.exec('COMMIT');}catch(e){sql.exec('ROLLBACK');throw e;}}};
  return {sql,db};
}
const request=(envelope,confirm=false)=>new Request('http://127.0.0.1/api/simulations/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({envelope,confirm})});
async function altered(change){const e=structuredClone(fixture),p=JSON.parse(e.payload_json);await change(p);e.payload_json=JSON.stringify(p);e.content_hash=await rawHash(e.payload_json);return e;}

test('Simulation strict schema, byte hash and Python numeric parity; old A metrics stay missing',async()=>{
  const data=await validateEnvelope(fixture);assert.equal(data.jobs.length,16);assert.equal(data.payload.analysis.human_records_included,false);
  const seed=seedDetails(data.payload,data.payload.analysis.conditions.ais[0],data.payload.analysis.conditions.seed);assert.equal(seed.score.complete_block_95pct_pt,null);
  const old=await validateEnvelope(legacy);assert.ok(old.payload.analysis.versions.every(v=>v.overall.tactical.mulligans.not_collected===v.overall.planned_views));
  assert.throws(()=>strictJson('{"a":1,"\\u0061":2}'),/重複/);assert.throws(()=>strictJson('['.repeat(65)+'0'+']'.repeat(65)),/階層/);
  await assert.rejects(validateEnvelope({...fixture,payload_json:fixture.payload_json+' '}),/ハッシュ/);
});

test('Simulation rejects hidden fields, schema changes, arithmetic, seed, recipe hash and excessive plans',async()=>{
  for(const change of [p=>p.observations[0].hand=['private'],p=>p.analysis.schema='future',p=>p.analysis.versions[0].overall.wins++,p=>p.observations[0].seed++,p=>p.analysis.comparisons[0].score.complete_block_95pct_pt=[-200,200],p=>p.analysis.recipe_metadata[0].items[0].quantity++,p=>p.analysis.conditions.seed_count=10000]){
    await assert.rejects(validateEnvelope(await altered(change)));
  }
});

test('Simulation preview writes nothing; confirmed import is isolated, duplicate blocked, round-trip exact',async()=>{
  const {sql,db}=setup();try{
    const oldTables=sql.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'simulation_%'").all().map(r=>r.name);
    const snapshot=()=>Object.fromEntries(oldTables.map(t=>[t,sql.prepare(`SELECT * FROM "${t}" ORDER BY rowid`).all()]));const before=snapshot();
    let response=await simulation(request(fixture),db,'/api/simulations/import',actor);assert.equal(response.status,200,await response.clone().text());
    assert.equal(sql.prepare('SELECT count(*) n FROM simulation_reports').get().n,0);
    response=await simulation(request(fixture,true),db,'/api/simulations/import',actor);assert.equal(response.status,201,await response.clone().text());const id=(await response.json()).id;
    assert.equal((await simulation(request(fixture,true),db,'/api/simulations/import',actor)).status,409);
    const download=await simulation(new Request('http://127.0.0.1/api/simulations/'+id+'/export'),db,'/api/simulations/'+id+'/export',actor);
    assert.deepEqual(await download.json(),fixture);assert.deepEqual(snapshot(),before);
    const list=await simulation(new Request('http://127.0.0.1/api/simulations'),db,'/api/simulations',actor);assert.equal((await list.json()).total,1);
  }finally{sql.close();}
});

test('Simulation recipe mismatch and conflicting condition are refused without partial writes',async()=>{
  const {sql,db}=setup();try{
    const mismatch=await altered(async p=>{const r=p.analysis.recipe_metadata.find(r=>r.id==='lucario-v2.2');r.items[0].quantity++;r.items.find((x,i)=>i>0&&x.quantity>1).quantity--;r.content_hash=await rawHash(canonical(r.items));});
    assert.equal((await simulation(request(mismatch,true),db,'/api/simulations/import',actor)).status,400);
    const validated=await validateEnvelope(fixture);
    sql.prepare('INSERT INTO simulation_conditions VALUES (?,?,?)').run(validated.payload.analysis.manifest_hash,validated.signatureRows[0].id,'different');
    assert.equal((await simulation(request(fixture,true),db,'/api/simulations/import',actor)).status,409);
    assert.equal(sql.prepare('SELECT count(*) n FROM simulation_reports').get().n,0);
    // The trigger protects the race after a friendly precheck, with atomic rollback.
    await assert.rejects(db.batch([db.prepare('INSERT INTO simulation_reports VALUES (?,?,?,?,?,?,?,?,?,?,?,?)').bind('race','m','o','a','semantic','x','y',0,0,0,'now','test'),db.prepare('INSERT INTO simulation_conditions VALUES (?,?,?) ON CONFLICT DO NOTHING').bind(validated.payload.analysis.manifest_hash,validated.signatureRows[0].id,'other')]));
    assert.equal(sql.prepare("SELECT count(*) n FROM simulation_reports WHERE id='race'").get().n,0);
  }finally{sql.close();}
});

test('Simulation allows newer status snapshots, rejects equivalent formatting and frozen-plan conflicts',async()=>{
  const {sql,db}=setup();try{
    assert.equal((await simulation(request(fixture,true),db,'/api/simulations/import',actor)).status,201);
    const formatting=await altered(()=>{});assert.equal((await simulation(request(formatting,true),db,'/api/simulations/import',actor)).status,409);
    const newer=await altered(p=>{p.analysis.physical.elapsed_seconds+=1;});
    assert.equal((await simulation(request(newer,true),db,'/api/simulations/import',actor)).status,201);
    assert.equal(sql.prepare('SELECT count(*) n FROM simulation_conditions').get().n,16);
    const changed=await altered(p=>{p.analysis.conditions.workers=p.analysis.conditions.workers===4?2:4;});
    assert.equal((await simulation(request(changed,true),db,'/api/simulations/import',actor)).status,409);
  }finally{sql.close();}
});

test('Simulation chunks preserve Unicode and do not exceed D1 value size',async()=>{
  const {sql,db}=setup();try{
    const e=await altered(p=>{p.analysis.notices=[...p.analysis.notices,'🌱'.repeat(900)];});
    const r=await simulation(request(e,true),db,'/api/simulations/import',actor);assert.equal(r.status,201,await r.clone().text());const id=(await r.json()).id;
    const out=await simulation(new Request('http://127.0.0.1/api/simulations/'+id+'/export'),db,'/api/simulations/'+id+'/export',actor);assert.deepEqual(await out.json(),e);
    assert.ok(sql.prepare('SELECT payload_text FROM simulation_parts').all().every(r=>Buffer.byteLength(r.payload_text)<2_000_000));
    assert.equal(canonical([1,1.0]),'[1,1]');
  }finally{sql.close();}
});

test('Simulation 10,000 synthetic conditions, missing outcomes, chunked storage and pagination',async()=>{
  const p=JSON.parse(fixture.payload_json),a=p.analysis,c=a.conditions;
  c.ais=[c.ais[0]];c.seed_count=5000;c.first='first';c.placements='p1';a.manifest_hash='sha256:'+'f'.repeat(64);
  const jobs=jobsFor(c);assert.equal(jobs.length,10000);
  p.observations=jobs.filter(j=>j.id!==0).map(j=>({id:j.id,recipe_versions:j.recipes,versions:j.ais,seed:j.seed,first:j.first,completed:j.id!==1,winner:null,reason:j.id===1?'step_limit':'synthetic_test_only',steps:0,turns:0,state_hash:'0'.repeat(64),first_attack:[null,null],tactical:null}));
  const reports=new Map(p.observations.map(r=>[r.id,r])),views=jobs.flatMap(j=>j.views.map(v=>({...v,id:j.id,seed:j.seed,first:j.first,report:reports.get(j.id)??null})));
  a.physical={...a.physical,status:'paused',physical_planned:10000,physical_recorded:9999,physical_pending:1,physical_completed:9998,physical_draws:9998,incomplete_reasons:{error:0,timeout:0,step_limit:1},logical_views:10000};
  a.versions=[c.before,c.after].map(recipe=>{const rows=views.filter(r=>r.focal===recipe);return {recipe,ai:c.ais[0],overall:summary(rows),breakdowns:Object.fromEntries(Object.entries(dimensions).map(([name,fn])=>[name,[...group(rows,fn)].map(([key,rows])=>({key,summary:summary(rows)}))]))};});
  const clean=d=>{const result={...d,complete_block_95pct_pt:[0,0],CI_unavailable_reason:null};delete result._full;return result;};
  const newer=views.filter(r=>r.focal===c.after),older=views.filter(r=>r.focal===c.before),pairs=(x,y)=>{const d=paired(x,y);return {score:clean(d.score),win:clean(d.win)};};
  a.comparisons=[{ai:c.ais[0],before:c.before,after:c.after,...pairs(newer,older),breakdowns:Object.fromEntries(Object.entries(dimensions).map(([name,fn])=>{const old=group(older,fn);return [name,[...group(newer,fn)].map(([key,rows])=>({key,...pairs(rows,old.get(key))}))];}))}];
  a.AI_interactions=[];a.AI_tendency_reversal_requires_review=false;a.notices=['合成データによる保存容量試験。実対戦・強さの根拠ではありません。'];
  p.observations_hash=await rawHash(canonical(p.observations));const envelope={schema:fixture.schema,source:fixture.source,payload_json:JSON.stringify(p),content_hash:await rawHash(JSON.stringify(p))};
  assert.ok(Buffer.byteLength(envelope.payload_json)>2_000_000);
  const {sql,db}=setup();try{
    const r=await simulation(request(envelope,true),db,'/api/simulations/import',actor);assert.equal(r.status,201,await r.clone().text());
    const id=(await r.json()).id;assert.ok(sql.prepare('SELECT count(*) n FROM simulation_parts').get().n>20);
    assert.equal(sql.prepare('SELECT count(*) n FROM simulation_conditions').get().n,9999);
    const downloaded=await simulation(new Request('http://127.0.0.1/api/simulations/'+id+'/export'),db,'/api/simulations/'+id+'/export',actor);assert.deepEqual(await downloaded.json(),envelope);
    const empty=await simulation(new Request('http://127.0.0.1/api/simulations?offset=30'),db,'/api/simulations',actor);assert.equal((await empty.json()).reports.length,0);
  }finally{sql.close();}
});
