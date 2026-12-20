import {test} from 'node:test';
import assert from 'node:assert/strict';
import {authMode,verifyAccessToken,sha256,sameOriginJson,pinnedKeys} from '../PokeTCGDashboard/worker/auth.mjs';
import worker from '../PokeTCGDashboard/worker/index.mjs';

const config={issuer:'https://example-team.cloudflareaccess.com',audience:'lab-audience',emails:['one@example.invalid','two@example.invalid']};
const now=1700000000;
const keys=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const publicKey={...await crypto.subtle.exportKey('jwk',keys.publicKey),kid:'test-key',alg:'RS256',use:'sig'};
const b64=v=>Buffer.from(JSON.stringify(v)).toString('base64url');
const claims={iss:config.issuer,aud:[config.audience],exp:now+3600,iat:now,sub:'user-1',email:config.emails[0]};
async function token(payload=claims,header={alg:'RS256',kid:'test-key'}){
  const content=b64(header)+'.'+b64(payload);
  const signature=await crypto.subtle.sign('RSASSA-PKCS1-v1_5',keys.privateKey,new TextEncoder().encode(content));
  return content+'.'+Buffer.from(signature).toString('base64url');
}
const verify=value=>verifyAccessToken(value,config,async(issuer,kid)=>{
  assert.equal(issuer,config.issuer);assert.equal(kid,'test-key');return [publicKey];
},now);

test('Access verifies RS256, issuer, audience and both allowed members',async()=>{
  const a=await verify(await token());assert.equal(a.name,config.emails[0]);
  const b=await verify(await token({...claims,email:config.emails[1],sub:'user-2'}));assert.equal(b.name,config.emails[1]);
});
test('Access rejects unauthorized email, expired/future, wrong issuer or audience and malformed JWT',async()=>{
  for(const changes of [{email:'third@example.invalid'},{exp:now},{nbf:now+1},{iat:now+100},{iss:'https://other.cloudflareaccess.com'},{aud:['other']},{aud:config.audience},{sub:''}]){
    assert.equal(await verify(await token({...claims,...changes})),null);
  }
  for(const value of [null,'a.b.c','x'.repeat(16001),await token(claims,{alg:'none',kid:'test-key'}),await token(claims,{alg:'HS256',kid:'test-key'})])assert.equal(await verify(value),null);
});
test('Access rejects signature tampering and unknown or duplicate key',async()=>{
  const valid=await token();
  const [h,p,s]=valid.split('.');
  const modified=h+'.'+b64({...claims,email:config.emails[1]})+'.'+s;
  assert.equal(await verify(modified),null);
  assert.equal(await verifyAccessToken(valid,config,async()=>[],now),null);
  assert.equal(await verifyAccessToken(valid,config,async()=>[publicKey,publicKey],now),null);
  assert.equal(await verifyAccessToken(valid,config,async()=>{throw Error('network');},now),null);
  assert.notEqual(p,b64({...claims,email:config.emails[1]}));
});
test('mode fails closed, local credentials only usable on loopback, Access requires one or two allowlisted emails and expected HTTPS origin',async()=>{
  const env={AUTH_MODE:'local',LOCAL_MEMBER1_HASH:await sha256('a'),LOCAL_MEMBER2_HASH:await sha256('b')};
  assert.equal(authMode(env,new URL('http://127.0.0.1:8787')), 'local');
  assert.equal(authMode(env,new URL('https://example.com')),null);
  assert.equal(authMode({...env,LOCAL_MEMBER2_HASH:env.LOCAL_MEMBER1_HASH},new URL('http://localhost')),null);
  assert.equal(authMode({},new URL('http://localhost')),null);
  const access={AUTH_MODE:'access',APP_ORIGIN:'https://lab.example.invalid',ACCESS_ISSUER:config.issuer,ACCESS_AUDIENCE:config.audience,ACCESS_ALLOWED_EMAILS:config.emails.join(',')};
  assert.equal(authMode(access,new URL(access.APP_ORIGIN)),'access');
  assert.equal(authMode({...access,ACCESS_ALLOWED_EMAILS:'one@example.invalid'},new URL(access.APP_ORIGIN)),'access');
  for(const emails of ['', 'one@example.invalid,one@example.invalid','one@example.invalid,two@example.invalid,three@example.invalid'])assert.equal(authMode({...access,ACCESS_ALLOWED_EMAILS:emails},new URL(access.APP_ORIGIN)),null);
  assert.equal(authMode({...access,ACCESS_ISSUER:'https://attacker.example'},new URL(access.APP_ORIGIN)),null);
  assert.equal(authMode(access,new URL('https://other.example.invalid')),null);
  const denied=await worker.fetch(new Request('http://127.0.0.1:8787/api/snapshot'),{});
  assert.equal(denied.status,503);
  const unauth=await worker.fetch(new Request(access.APP_ORIGIN+'/api/snapshot'),access);
  assert.equal(unauth.status,401);
});
test('write requires matching Origin, JSON and same-origin fetch metadata',()=>{
  const make=headers=>new Request('https://lab.example.invalid/api/matches',{method:'POST',headers});
  assert.equal(sameOriginJson(make({origin:'https://lab.example.invalid','content-type':'application/json'})),true);
  for(const headers of [{origin:'https://evil.invalid','content-type':'application/json'},{'content-type':'application/json'},{origin:'https://lab.example.invalid','content-type':'text/plain'},{origin:'https://lab.example.invalid','content-type':'application/json','sec-fetch-site':'cross-site'}])assert.equal(sameOriginJson(make(headers)),false);
});

test('Worker Access session endpoint accepts a signed allowlisted token and refuses invalid token before DB',async()=>{
  const origin='https://protected-lab.example.invalid';
  const env={AUTH_MODE:'access',APP_ORIGIN:origin,ACCESS_ISSUER:config.issuer,ACCESS_AUDIENCE:config.audience,ACCESS_ALLOWED_EMAILS:config.emails.join(',')};
  const realFetch=globalThis.fetch;
  let requests=0;
  globalThis.fetch=async url=>{
    assert.equal(url,config.issuer+'/cdn-cgi/access/certs');
    requests++;
    return Response.json({keys:[publicKey]});
  };
  try{
    const current=Math.floor(Date.now()/1000);
    const valid=await token({...claims,iat:current,exp:current+3600});
    const access=await worker.fetch(new Request(origin+'/api/auth/session',{headers:{'Cf-Access-Jwt-Assertion':valid}}),env);
    assert.equal(access.status,200);
    assert.equal((await access.json()).name,config.emails[0]);
    assert.equal(requests,1);
    const onlyOne={...env,ACCESS_ALLOWED_EMAILS:config.emails[0]};
    const other=await token({...claims,iat:current,exp:current+3600,email:config.emails[1]});
    assert.equal((await worker.fetch(new Request(origin+'/api/auth/session',{headers:{'Cf-Access-Jwt-Assertion':valid}}),onlyOne)).status,200);
    assert.equal((await worker.fetch(new Request(origin+'/api/auth/session',{headers:{'Cf-Access-Jwt-Assertion':other}}),onlyOne)).status,401);
    assert.equal((await worker.fetch(new Request(origin+'/api/auth/session',{headers:{cookie:'CF_Authorization='+valid}}),onlyOne)).status,200);
    assert.equal((await worker.fetch(new Request(origin+'/api/auth/session',{headers:{cookie:'CF_Authorization='+other}}),onlyOne)).status,401);
    assert.equal((await worker.fetch(new Request(origin+'/api/auth/session',{headers:{cookie:'CF_Authorization='+valid+'; CF_Authorization='+other}}),onlyOne)).status,401);
    assert.equal((await worker.fetch(new Request(origin+'/api/auth/session',{headers:{'Cf-Access-Jwt-Assertion':'invalid',cookie:'CF_Authorization='+valid}}),onlyOne)).status,401);
    assert.match(access.headers.get('cache-control'),/no-store/);
    const denied=await worker.fetch(new Request(origin+'/api/snapshot',{headers:{'Cf-Access-Jwt-Assertion':await token({...claims,iat:current,exp:current+3600,email:'third@example.invalid'})}}),env);
    assert.equal(denied.status,401);
    assert.equal(requests,1);
  } finally {globalThis.fetch=realFetch;}
});
test('Worker uses only fresh issuer-pinned public keys during a network failure and still verifies the JWT',async()=>{
  const origin='https://fallback-lab.example.invalid',issuer='https://fallback-team.cloudflareaccess.com';
  const nowMs=Date.now(),snapshot={issuer,fetched_at:nowMs,expires_at:nowMs+3600000,keys:[publicKey]};
  const json=JSON.stringify(snapshot);
  assert.deepEqual(pinnedKeys(json,issuer,'test-key',nowMs),[publicKey]);
  assert.equal(pinnedKeys(json,issuer,'unknown',nowMs),null);
  assert.equal(pinnedKeys(json,issuer,'test-key',snapshot.expires_at),null);
  assert.equal(pinnedKeys(json,config.issuer,'test-key',nowMs),null);
  assert.equal(pinnedKeys(JSON.stringify({...snapshot,expires_at:nowMs+8*86400000}),issuer,'test-key',nowMs),null);
  const env={AUTH_MODE:'access',APP_ORIGIN:origin,ACCESS_ISSUER:issuer,ACCESS_AUDIENCE:config.audience,ACCESS_ALLOWED_EMAILS:config.emails[0],ACCESS_PINNED_JWKS:json};
  const realFetch=globalThis.fetch;
  globalThis.fetch=async()=>{throw Error('network unavailable');};
  try{
    const current=Math.floor(nowMs/1000);
    const valid=await token({...claims,iss:issuer,iat:current,exp:current+3600});
    const request=jwt=>new Request(origin+'/api/auth/session',{headers:{'Cf-Access-Jwt-Assertion':jwt}});
    const response=await worker.fetch(request(valid),env);
    assert.equal(response.status,200);assert.equal((await response.json()).keySource,'pinned');
    assert.equal((await worker.fetch(request(valid),{...env,ACCESS_PINNED_JWKS:JSON.stringify({...snapshot,expires_at:nowMs-1})})).status,401);
    const [h,,signature]=valid.split('.');
    const forged=h+'.'+b64({...claims,iss:issuer,iat:current,exp:current+7200})+'.'+signature;
    assert.equal((await worker.fetch(request(forged),env)).status,401);
    const other=await token({...claims,iss:issuer,iat:current,exp:current+3600,email:config.emails[1]});
    assert.equal((await worker.fetch(request(other),env)).status,401);
  }finally{globalThis.fetch=realFetch;}
});
