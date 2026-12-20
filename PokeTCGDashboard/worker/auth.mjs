const SESSION_NAME = 'poketcg_session';
const SESSION_SECONDS = 8 * 60 * 60;
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal:true});
const keyCache = new Map();

export function isLoopback(url) {
  return ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname);
}

function localCredentials(env) {
  const members = [
    {id:'member1', name:'メンバー1', hash:env.LOCAL_MEMBER1_HASH},
    {id:'member2', name:'メンバー2', hash:env.LOCAL_MEMBER2_HASH}
  ];
  if (members.some(m => !/^[a-f0-9]{64}$/.test(m.hash ?? '')) || members[0].hash === members[1].hash) return null;
  return members;
}

function accessConfig(env) {
  const issuer = env.ACCESS_ISSUER;
  const audience = env.ACCESS_AUDIENCE;
  const emails = (env.ACCESS_ALLOWED_EMAILS ?? '').split(',').map(s=>s.trim().toLowerCase());
  if (!/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(issuer ?? '') ||
      typeof audience !== 'string' || !audience.trim() ||
      emails.length < 1 || emails.length > 2 || new Set(emails).size !== emails.length || emails.some(e=>!/^\S+@\S+\.\S+$/.test(e))) return null;
  return {issuer,audience,emails};
}

export function authMode(env, url) {
  if (env.AUTH_MODE === 'local') return isLoopback(url) && localCredentials(env) ? 'local' : null;
  if (env.AUTH_MODE === 'access') {
    try {
      const origin = new URL(env.APP_ORIGIN);
      if (origin.protocol !== 'https:' || origin.origin !== env.APP_ORIGIN || origin.origin !== url.origin || isLoopback(origin)) return null;
      return accessConfig(env) ? 'access' : null;
    } catch { return null; }
  }
  return null;
}

export async function sha256(value) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',encoder.encode(value))),b=>b.toString(16).padStart(2,'0')).join('');
}

function equalHash(a,b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let diff=0;
  for(let i=0;i<a.length;i++)diff |= a.charCodeAt(i)^b.charCodeAt(i);
  return diff===0;
}

function randomToken() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,'0')).join('');
}

function cookieToken(request) {
  const parts=(request.headers.get('cookie')??'').split(';').map(s=>s.trim()).filter(s=>s.startsWith(SESSION_NAME+'='));
  if(parts.length!==1)return null;
  const token=parts[0].slice(SESSION_NAME.length+1);
  return /^[a-f0-9]{64}$/.test(token)?token:null;
}

function cookie(value,url,seconds) {
  return SESSION_NAME+'='+value+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+seconds+(url.protocol==='https:'?'; Secure':'');
}

function decodeBase64Url(value) {
  if(!/^[A-Za-z0-9_-]+$/.test(value))throw Error('invalid base64url');
  const input=value.replaceAll('-','+').replaceAll('_','/');
  return Uint8Array.from(atob(input.padEnd(Math.ceil(input.length/4)*4,'=')),c=>c.charCodeAt(0));
}

async function signingKeys(issuer, kid) {
  const cached=keyCache.get(issuer);
  if(cached&&cached.expires>Date.now()&&cached.keys.some(k=>k.kid===kid))return cached.keys;
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),8000);
  let response;
  try{response=await fetch(issuer+'/cdn-cgi/access/certs',{redirect:'error',signal:controller.signal,headers:{Accept:'application/json'}});}
  catch{throw Error(controller.signal.aborted?'KEYS_TIMEOUT':'KEYS_FETCH_ERROR');}
  finally{clearTimeout(timeout);}
  if(!response.ok)throw Error('KEYS_HTTP_'+response.status);
  let body;
  try{body=await response.json();}catch{throw Error('KEYS_BAD_JSON');}
  if(!Array.isArray(body.keys))throw Error('KEYS_BAD_JSON');
  keyCache.set(issuer,{keys:body.keys,expires:Date.now()+300000});
  return body.keys;
}

// An operator-provisioned, short-lived snapshot of the issuer's public keys is
// only used when the Worker cannot reach the issuer. Never accept an expired
// snapshot, a different issuer, or a key that was absent from a successful JWKS response.
export function pinnedKeys(value,issuer,kid,now=Date.now()) {
  try {
    const snapshot=JSON.parse(value);
    const maxAge=7*24*60*60*1000;
    if(snapshot.issuer!==issuer||!Number.isFinite(snapshot.fetched_at)||!Number.isFinite(snapshot.expires_at)||
       snapshot.fetched_at>now+30000||snapshot.expires_at<=now||snapshot.expires_at-snapshot.fetched_at>maxAge||
       !Array.isArray(snapshot.keys))return null;
    const matches=snapshot.keys.filter(k=>k.kid===kid&&k.kty==='RSA'&&(!k.alg||k.alg==='RS256')&&(!k.use||k.use==='sig'));
    return matches.length===1?snapshot.keys:null;
  }catch{return null;}
}

// Key source is the configured team domain, never a URL supplied by the token.
export async function verifyAccessToken(token, config, getKeys=signingKeys, now=Math.floor(Date.now()/1000), reject=()=>{}) {
  const fail=code=>{reject(code);return null;};
  try {
    if(typeof token!=='string'||token.length>16000)return fail('TOKEN_MISSING_OR_INVALID');
    const parts=token.split('.');
    if(parts.length!==3)return fail('TOKEN_FORMAT');
    const [headerPart,payloadPart,signaturePart]=parts;
    const header=JSON.parse(decoder.decode(decodeBase64Url(headerPart)));
    const claims=JSON.parse(decoder.decode(decodeBase64Url(payloadPart)));
    if(header.alg!=='RS256'||typeof header.kid!=='string'||header.kid.length>256)return fail('TOKEN_ALGORITHM');
    if(claims.iss!==config.issuer)return fail('TOKEN_ISSUER');
    if(!Array.isArray(claims.aud)||!claims.aud.includes(config.audience))return fail('TOKEN_AUDIENCE');
    if(!Number.isFinite(claims.exp)||claims.exp<=now||
       (claims.nbf!==undefined&&(!Number.isFinite(claims.nbf)||claims.nbf>now))||
       (claims.iat!==undefined&&(!Number.isFinite(claims.iat)||claims.iat>now+30)))return fail('TOKEN_TIME');
    if(typeof claims.sub!=='string'||!claims.sub||typeof claims.email!=='string'||!config.emails.includes(claims.email.toLowerCase()))return fail('TOKEN_IDENTITY');
    let keys;
    try{keys=await getKeys(config.issuer,header.kid);}catch(error){return fail(typeof error?.message==='string'&&/^KEYS_(TIMEOUT|FETCH_ERROR|HTTP_\d{3}|BAD_JSON)$/.test(error.message)?error.message:'KEYS_UNAVAILABLE');}
    const matching=keys.filter(k=>k.kid===header.kid&&k.kty==='RSA'&&(!k.alg||k.alg==='RS256')&&(!k.use||k.use==='sig'));
    if(matching.length!==1)return fail('KEY_NOT_FOUND');
    const key=await crypto.subtle.importKey('jwk',matching[0],{name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'},false,['verify']);
    if(!await crypto.subtle.verify('RSASSA-PKCS1-v1_5',key,decodeBase64Url(signaturePart),encoder.encode(headerPart+'.'+payloadPart)))return fail('SIGNATURE_INVALID');
    return {id:claims.sub,name:claims.email,mode:'access'};
  }catch{return fail('TOKEN_VERIFICATION_ERROR');}
}

export async function authenticate(request,env,mode,reject=()=>{}) {
  if(mode==='access'){
    // Cloudflare may forward the application JWT as the browser authorization cookie.
    // Prefer the assertion header; only use a unique cookie when that header is absent.
    const header=request.headers.get('Cf-Access-Jwt-Assertion');
    const cookies=(request.headers.get('cookie')??'').split(';').map(value=>value.trim()).filter(value=>value.startsWith('CF_Authorization='));
    const token=header??(cookies.length===1?cookies[0].slice('CF_Authorization='.length):null);
    let keySource='live';
    async function keysFor(issuer,kid){
      try{return await signingKeys(issuer,kid);}
      catch(error){
        if(!/^KEYS_(FETCH_ERROR|TIMEOUT|HTTP_5\d\d)$/.test(error?.message??''))throw error;
        const keys=pinnedKeys(env.ACCESS_PINNED_JWKS,issuer,kid);
        if(!keys)throw error;
        keySource='pinned';
        return keys;
      }
    }
    const identity=await verifyAccessToken(token,accessConfig(env),keysFor,Math.floor(Date.now()/1000),reject);
    return identity?{...identity,keySource}:null;
  }
  if(mode!=='local')return null;
  const token=cookieToken(request);
  if(!token)return null;
  const hash=await sha256(token);
  const session=await env.DB.prepare('SELECT * FROM local_sessions WHERE token_hash=? AND expires_at>?').bind(hash,Math.floor(Date.now()/1000)).first();
  if(!session)return null;
  const member=localCredentials(env).find(m=>m.id===session.user_id);
  if(!member||!equalHash(member.hash,session.credential_hash))return null;
  return {id:member.id,name:member.name,mode:'local'};
}

const json=(data,status=200,headers={})=>Response.json(data,{status,headers:{...headers,'Cache-Control':'no-store'}});
export function sameOriginJson(request) {
  return request.headers.get('origin')===new URL(request.url).origin &&
    /^application\/json(?:;|$)/i.test(request.headers.get('content-type')??'') &&
    (!request.headers.get('sec-fetch-site')||request.headers.get('sec-fetch-site')==='same-origin');
}

export async function login(request,env) {
  if(request.method!=='POST')return json({error:'Method not allowed'},405);
  if(!sameOriginJson(request))return json({error:'同一オリジンのJSONが必要です'},403);
  let input;
  try{
    const body=await request.text();
    if(body.length>2048)return json({error:'入力が不正です'},400);
    input=JSON.parse(body);
  }catch{return json({error:'入力が不正です'},400);}
  if(typeof input?.password!=='string'||input.password.length>256||typeof input.member!=='string')return json({error:'認証情報が不正です'},401);
  const members=localCredentials(env);
  const hash=await sha256(input.password);
  const member=members.find(m=>m.id===input.member&&equalHash(m.hash,hash));
  if(!member)return json({error:'メンバーまたはアクセスキーが違います'},401);
  const token=randomToken(),tokenHash=await sha256(token),now=Math.floor(Date.now()/1000);
  const prior=cookieToken(request);
  const statements=[env.DB.prepare('DELETE FROM local_sessions WHERE expires_at<=?').bind(now)];
  if(prior)statements.push(env.DB.prepare('DELETE FROM local_sessions WHERE token_hash=?').bind(await sha256(prior)));
  statements.push(env.DB.prepare('INSERT INTO local_sessions VALUES (?,?,?,?)').bind(tokenHash,member.id,member.hash,now+SESSION_SECONDS));
  await env.DB.batch(statements);
  return json({id:member.id,name:member.name,mode:'local'},200,{'Set-Cookie':cookie(token,new URL(request.url),SESSION_SECONDS)});
}

export async function logout(request,env,mode) {
  if(request.method!=='POST')return json({error:'Method not allowed'},405);
  if(!sameOriginJson(request))return json({error:'同一オリジンのJSONが必要です'},403);
  if(mode==='access')return json({redirect:'/cdn-cgi/access/logout'});
  const token=cookieToken(request);
  if(token)await env.DB.prepare('DELETE FROM local_sessions WHERE token_hash=?').bind(await sha256(token)).run();
  return json({redirect:'/login'},200,{'Set-Cookie':cookie('',new URL(request.url),0)});
}
