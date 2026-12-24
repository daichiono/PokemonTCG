// Unmounted preparation module. No resource creation or existing auth changes.
import {authMode,authenticate,sameOriginJson} from '../../../PokeTCGDashboard/worker/auth.mjs';

const json=(error,status)=>Response.json({error},{status,headers:{'Cache-Control':'private, no-store'}});
const allowedPath=/^\/api\/play\/v1\/(catalog|games(?:\/[a-f0-9]{32}(?:\/(actions|advance|capture\/revoke))?)?)$/;

export class GateError extends Error {
  constructor(status,code){super(code);this.status=status;this.code=code;}
}

export class RequestQuota {
  constructor(db,clock=Date.now){this.db=db;this.clock=clock;}
  async reserve(){
    const id=crypto.randomUUID().replaceAll('-','');
    const month=new Date(this.clock()).toISOString().slice(0,7);
    try {
      const row=await this.db.prepare('INSERT INTO play_quota_attempts(id,month) VALUES(?,?) RETURNING id,month').bind(id,month).first();
      if(!row||row.id!==id)throw new Error('reservation missing');
      return id;
    } catch(error){
      if(String(error?.message).includes('play_quota_exceeded'))throw new GateError(429,'monthly_quota_limit');
      throw new GateError(503,'quota_unavailable');
    }
  }
  async settle(id,elapsed){
    const charged=Math.min(60000,Math.ceil(Math.max(0,elapsed))+1000);
    await this.db.prepare('UPDATE play_quota_attempts SET settled=1,charged_ms=? WHERE id=? AND settled=0 RETURNING id').bind(charged,id).first();
  }
}

async function defaultAuthorize(request,env){
  if(authMode(env,new URL(request.url))!=='access')return null;
  const actor=await authenticate(request,env,'access');
  if(!actor)return null;
  const header=request.headers.get('Cf-Access-Jwt-Assertion');
  const cookies=(request.headers.get('cookie')??'').split(';').map(v=>v.trim()).filter(v=>v.startsWith('CF_Authorization='));
  const token=header??(cookies.length===1?cookies[0].slice('CF_Authorization='.length):null);
  return token?{token}:null;
}

async function bounded(stream,limit){
  if(!stream)return new Uint8Array();
  const reader=stream.getReader(),chunks=[];let size=0;
  try {
    for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;
      if(size>limit){await reader.cancel();throw new GateError(413,'body_too_large');}chunks.push(value);}
  } finally {reader.releaseLock();}
  const result=new Uint8Array(size);let offset=0;
  for(const chunk of chunks){result.set(chunk,offset);offset+=chunk.byteLength;}return result;
}

export function createGateway({authorize=defaultAuthorize,clock=Date.now}={}){
  return async function handle(request,env){
    // Explicit local kill switch; enabled only by a separately approved deployment.
    if(env.PLAY_PROXY_ENABLED!=='approved')return json('play_disabled',503);
    let quota,lease,started=clock(),complete=false;
    try {
      const target=new URL(env.PLAY_TARGET_ORIGIN);
      if(target.protocol!=='https:'||target.origin!==env.PLAY_TARGET_ORIGIN||!target.hostname.endsWith('.run.app')
        ||target.hostname.includes('---')||target.username||target.password||!env.PLAY_CLOUD_RUN?.fetch)throw new GateError(503,'play_configuration_invalid');
      quota=new RequestQuota(env.PLAY_QUOTA,clock);lease=await quota.reserve();
      const url=new URL(request.url);
      if(!allowedPath.test(url.pathname))throw new GateError(404,'play_not_found');
      if(!['GET','POST'].includes(request.method))throw new GateError(405,'method_not_allowed');
      const actor=await authorize(request,env);
      if(!actor)throw new GateError(401,'authentication_required');
      if(url.origin!==env.APP_ORIGIN)throw new GateError(403,'origin_not_allowed');
      if(request.method==='POST'&&!sameOriginJson(request))throw new GateError(403,'same_origin_JSON_required');
      const body=request.method==='POST'?await bounded(request.body,8192):undefined;
      const headers=new Headers({'Authorization':'Bearer '+actor.token,'Origin':env.APP_ORIGIN,'Sec-Fetch-Site':'same-origin'});
      if(body)headers.set('Content-Type','application/json');
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),60000);
      try {
        const upstream=await env.PLAY_CLOUD_RUN.fetch(new Request(target.origin+url.pathname+url.search,
          {method:request.method,headers,body,redirect:'manual',signal:controller.signal}));
        const content=await bounded(upstream.body,1024*1024);complete=true;
        if(upstream.status>=300&&upstream.status<400)throw new GateError(502,'upstream_redirect_refused');
        if(!upstream.headers.get('content-type')?.startsWith('application/json'))throw new GateError(502,'invalid_upstream_response');
        // Never return upstream cookies/service-auth headers or credentials.
        return new Response(content,{status:upstream.status,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
      } finally {clearTimeout(timer);}
    } catch(error){
      if(error instanceof GateError){complete=true;return json(error.code,error.status);}
      return json('play_unavailable',503);
    } finally {
      if(lease&&complete){try{await quota.settle(lease,clock()-started);}catch{/* retain full reservation on ambiguous outcome */}}
    }
  };
}
