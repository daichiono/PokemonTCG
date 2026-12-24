import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {RequestQuota,createGateway} from '../PokeTCGSim/infra/cloud-run/play-gateway.mjs';

function setup(){
  const sql=new DatabaseSync(':memory:');sql.exec(readFileSync('PokeTCGSim/infra/cloud-run/quota/0001_play_quota.sql','utf8'));
  const db={prepare(query){return {bind(...args){return {async first(){return sql.prepare(query).get(...args)??null;}};}};}};
  let now=Date.UTC(2026,11,24);const clock=()=>now;
  return {sql,db,clock,advance(value){now=value;}};
}
const request=(path='/catalog',options={})=>new Request('https://fixture.invalid/api/play/v1'+path,options);

test('quota schema is disabled by default, absent/failed storage never permits a forward',async()=>{
  const f=setup();try{
    await assert.rejects(new RequestQuota(f.db,f.clock).reserve(),/quota_unavailable/);
    const gateway=createGateway({authorize:async()=>({token:'fixture'}),clock:f.clock});let calls=0;
    const env={PLAY_PROXY_ENABLED:'approved',PLAY_QUOTA:f.db,APP_ORIGIN:'https://fixture.invalid',PLAY_TARGET_ORIGIN:'https://fixture.run.app',PLAY_CLOUD_RUN:{async fetch(){calls++;return Response.json({ok:true});}}};
    assert.equal((await gateway(request(),env)).status,503);assert.equal(calls,0);
  }finally{f.sql.close();}
});

test('6000 actual reservations settle once; 6001st rejected across new gate instances',async()=>{
  const f=setup();try{
    f.sql.exec('UPDATE play_quota_config SET enabled=1');const quota=new RequestQuota(f.db,f.clock);
    for(let i=0;i<6000;i++){const id=await quota.reserve();await quota.settle(id,0);await quota.settle(id,0);}
    await assert.rejects(new RequestQuota(f.db,f.clock).reserve(),/monthly_quota_limit/);
    assert.equal(f.sql.prepare('SELECT requests FROM play_quota_months').get().requests,6000);
    assert.equal(f.sql.prepare('SELECT execution_ms FROM play_quota_months').get().execution_ms,6000000);
  }finally{f.sql.close();}
});

test('concurrent final slot and unknown outcomes cannot overspend; new month keeps old leases',async()=>{
  const f=setup();try{
    f.sql.exec("UPDATE play_quota_config SET enabled=1; INSERT INTO play_quota_months VALUES('2026-12',5999,0)");
    const quota=new RequestQuota(f.db,f.clock),results=await Promise.allSettled([quota.reserve(),quota.reserve()]);
    assert.equal(results.filter(r=>r.status==='fulfilled').length,1);
    const id=results.find(r=>r.status==='fulfilled').value;
    f.advance(Date.UTC(2027,0,1));await quota.reserve();await quota.settle(id,1);
    assert.equal(f.sql.prepare("SELECT execution_ms FROM play_quota_months WHERE month='2027-01'").get().execution_ms,60000);
    f.advance(Date.UTC(2026,11,31));await assert.rejects(quota.reserve(),/quota_unavailable/);
  }finally{f.sql.close();}
});

test('gateway reserves before forwarding, strips service/user headers and forwards only original verified JWT',async()=>{
  const f=setup();try{
    f.sql.exec('UPDATE play_quota_config SET enabled=1');let forwarded;
    const env={PLAY_PROXY_ENABLED:'approved',PLAY_QUOTA:f.db,APP_ORIGIN:'https://fixture.invalid',PLAY_TARGET_ORIGIN:'https://fixture.run.app',PLAY_CLOUD_RUN:{async fetch(r){forwarded=r;return Response.json({ok:true},{headers:{'Set-Cookie':'service-secret','X-Serverless-Authorization':'not-public'}});}}};
    const gateway=createGateway({authorize:async()=>({token:'verified-fixture'}),clock:f.clock});
    const response=await gateway(request('/catalog',{headers:{'Authorization':'forged','Cookie':'secret','X-Owner':'forged','X-Serverless-Authorization':'forged'}}),env);
    assert.equal(response.status,200);assert.equal(forwarded.headers.get('Authorization'),'Bearer verified-fixture');
    for(const key of ['Cookie','X-Owner','X-Serverless-Authorization'])assert.equal(forwarded.headers.get(key),null);
    assert.equal(response.headers.get('Set-Cookie'),null);assert.equal(response.headers.get('X-Serverless-Authorization'),null);
    f.sql.exec("UPDATE play_quota_months SET requests=6000 WHERE month='2026-12'");forwarded=null;
    assert.equal((await gateway(request(),env)).status,429);assert.equal(forwarded,null);
  }finally{f.sql.close();}
});

test('gateway counts invalid paths/auth/origins and fails closed on ambiguous upstream without refund',async()=>{
  const f=setup();try{
    f.sql.exec('UPDATE play_quota_config SET enabled=1');let calls=0;
    const env={PLAY_PROXY_ENABLED:'approved',PLAY_QUOTA:f.db,APP_ORIGIN:'https://fixture.invalid',PLAY_TARGET_ORIGIN:'https://fixture.run.app',PLAY_CLOUD_RUN:{async fetch(){calls++;throw new Error('transport ACK unknown');}}};
    const denied=createGateway({authorize:async()=>null,clock:f.clock});assert.equal((await denied(request(),env)).status,401);
    const gateway=createGateway({authorize:async()=>({token:'fixture'}),clock:f.clock});
    assert.equal((await gateway(request('/unknown'),env)).status,404);
    assert.equal((await gateway(request('/games',{method:'POST',headers:{Origin:'https://evil.invalid','Content-Type':'application/json'},body:'{}'}),env)).status,403);
    assert.equal(calls,0);assert.equal((await gateway(request(),env)).status,503);assert.equal(calls,1);
    assert.equal(f.sql.prepare('SELECT requests FROM play_quota_months').get().requests,4);
    assert.equal(f.sql.prepare('SELECT COUNT(*) n FROM play_quota_attempts WHERE settled=0').get().n,1);
  }finally{f.sql.close();}
});

test('valid same-origin JSON posts are bounded and forwarded without browser credentials',async()=>{
  const f=setup();try{
    f.sql.exec('UPDATE play_quota_config SET enabled=1');let calls=0;
    const env={PLAY_PROXY_ENABLED:'approved',PLAY_QUOTA:f.db,APP_ORIGIN:'https://fixture.invalid',PLAY_TARGET_ORIGIN:'https://fixture.run.app',PLAY_CLOUD_RUN:{async fetch(r){calls++;assert.equal(await r.text(),'{"fixture":true}');return Response.json({ok:true});}}};
    const gateway=createGateway({authorize:async()=>({token:'fixture'}),clock:f.clock});
    const options={method:'POST',headers:{Origin:env.APP_ORIGIN,'Content-Type':'application/json','Sec-Fetch-Site':'same-origin'},body:'{"fixture":true}'};
    assert.equal((await gateway(request('/games',options),env)).status,200);
    assert.equal((await gateway(request('/games',{...options,body:'x'.repeat(8193)}),env)).status,413);
    assert.equal(calls,1);assert.equal(f.sql.prepare('SELECT requests FROM play_quota_months').get().requests,2);
  }finally{f.sql.close();}
});
