import {authMode,authenticate,login,logout,sameOriginJson} from './auth.mjs';
import {manage} from './manage.mjs';
import {simulation} from './simulation.mjs';
import { pairStats, deckStats } from '../src/lib/stats.mjs';
async function rows(db,sql,...params){return (await db.prepare(sql).bind(...params).all()).results;}
async function snapshot(db){
  const [cards,decks,versions,items,historical_pair_totals,matches,factors]=await Promise.all([
    rows(db,'SELECT * FROM cards ORDER BY rowid'),rows(db,'SELECT * FROM decks ORDER BY rowid'),
    rows(db,'SELECT v.* FROM deck_versions v JOIN current_versions c ON c.version_id=v.id ORDER BY v.rowid'),
    rows(db,'SELECT version_id,card_id,quantity FROM recipe_items ORDER BY position'),
    rows(db,'SELECT * FROM historical_pair_totals ORDER BY rowid'),rows(db,'SELECT * FROM matches WHERE id NOT IN (SELECT match_id FROM cancelled_matches) ORDER BY match_no'),
    rows(db,'SELECT * FROM match_factors ORDER BY position')]);
  return {schema_version:'1.0.0',source:'PokemonTCG_Codex_Design_v3.md',cards,decks:decks.map(d=>{
    const version={...versions.find(v=>v.deck_id===d.id)}; delete version.deck_id;
    return {...d,version:{...version,items:items.filter(i=>i.version_id===version.id).map(({card_id,quantity})=>({card_id,quantity}))}};
  }),historical_pair_totals,matches:matches.map(m=>({...m,factors:factors.filter(f=>f.match_id===m.id).map(({side,tag,evidence,certainty})=>({side,tag,evidence,certainty}))}))};
}
function canonical(v){if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';if(v!==null&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';return JSON.stringify(v);}
async function digest(v){const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(canonical(v)));return 'sha256:'+Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');}
const json=(v,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'no-store'}});
async function apiHandler(request,env,actor){
  const url=new URL(request.url);
  const path=url.pathname;
  try{
    const simulated=await simulation(request,env.DB,path,actor);
    if(simulated)return simulated;
    const managed=await manage(request,env.DB,path,digest,actor);
    if(managed)return managed;
    if(path.startsWith('/api/inventory/') && request.method==='PATCH'){
      if(request.headers.get('origin')!==url.origin||!request.headers.get('content-type')?.startsWith('application/json'))return json({error:'同一オリジンのJSONが必要です'},403);
      const id=decodeURIComponent(path.slice('/api/inventory/'.length));
      let body;try{body=await request.json();}catch{return json({error:'JSONが不正です'},400);}
      if(!body||Object.keys(body).sort().join(',')!=='held,ordered,owned'||!Object.values(body).every(v=>v===null||Number.isSafeInteger(v)&&v>=0))return json({error:'枚数は0以上の整数または未確認です'},400);
      const result=await env.DB.prepare('UPDATE inventory SET owned=?,ordered=?,held=? WHERE card_id=?').bind(body.owned,body.ordered,body.held,id).run();
      return result.meta.changes?json({card_id:id,...body}):json({error:'カードが見つかりません'},404);
    }
    if(path==='/api/import' && request.method==='POST'){
      if(request.headers.get('origin')!==url.origin||!request.headers.get('content-type')?.startsWith('application/json'))return json({error:'同一オリジンのJSONが必要です'},403);
      let body;try{body=await request.json();}catch{return json({error:'JSONが不正です'},400);}
      const {envelope,confirm}=body??{};
      const data=await snapshot(env.DB);
      const {inventory,...incoming}=envelope?.payload??{};
      const current=await rows(env.DB,'SELECT * FROM inventory ORDER BY rowid');
      if(envelope?.schema_version!=='1.1.0'||envelope.source!=='dashboard-local'||typeof envelope.export_id!=='string'||!envelope.export_id||typeof envelope.created_at!=='string'||!Number.isFinite(Date.parse(envelope.created_at))||canonical(incoming)!==canonical(data)||!Array.isArray(inventory)||inventory.length!==current.length||new Set(inventory.map(i=>i?.card_id)).size!==current.length||!inventory.every(i=>i&&Object.keys(i).sort().join(',')==='card_id,held,ordered,owned'&&current.some(c=>c.card_id===i.card_id)&&['owned','ordered','held'].every(k=>i[k]===null||Number.isSafeInteger(i[k])&&i[k]>=0))||envelope.content_hash!==await digest(envelope.payload))return json({error:'版・ハッシュ・データ整合性が一致しません'},400);
      if(await env.DB.prepare('SELECT export_id FROM imported_exports WHERE export_id=?').bind(envelope.export_id).first())return json({error:'取り込み済みです'},409);
      const changes=inventory.filter(i=>canonical(i)!==canonical(current.find(c=>c.card_id===i.card_id)));
      if(confirm!==true)return json({changes:changes.map(i=>({before:current.find(c=>c.card_id===i.card_id),after:i})),count:changes.length});
      await env.DB.batch([env.DB.prepare('INSERT INTO imported_exports VALUES (?,?,?)').bind(envelope.export_id,envelope.content_hash,new Date().toISOString()),...changes.map(i=>env.DB.prepare('UPDATE inventory SET owned=?,ordered=?,held=? WHERE card_id=?').bind(i.owned,i.ordered,i.held,i.card_id))]);
      return json({count:changes.length});
    }
    if(request.method!=='GET')return json({error:'Method not allowed'},405);
    if(path==='/api/inventory')return json(await rows(env.DB,'SELECT * FROM inventory ORDER BY rowid'));
    const data=await snapshot(env.DB);
    if(path==='/api/snapshot')return json(data);
    if(path==='/api/cards')return json(data.cards);
    if(path==='/api/decks')return json(data.decks);
    if(path==='/api/matches')return json({matches:data.matches,historical_pair_totals:data.historical_pair_totals});
    if(path==='/api/stats')return json(data.decks.map(d=>({id:d.id,...deckStats(data,d.id),pairs:data.decks.filter(o=>o.id!==d.id).map(o=>({id:o.id,...pairStats(data,d.id,o.id)}))})));
    if(path==='/api/guides')return json(data.decks.map(d=>({version_id:d.version.id,body:d.guide})));
    if(path==='/api/export'){
      const payload={...data,inventory:await rows(env.DB,'SELECT * FROM inventory ORDER BY rowid')};
      return json({schema_version:'1.1.0',source:'dashboard-local',export_id:crypto.randomUUID(),created_at:new Date().toISOString(),payload,content_hash:await digest(payload)});
    }
    if(path.startsWith('/api/decks/')||path.startsWith('/api/versions/')){
      const id=decodeURIComponent(path.split('/').at(-1));
      const deck=data.decks.find(d=>path.startsWith('/api/decks/')?d.id===id:d.version.id===id);
      return deck?json(path.startsWith('/api/decks/')?deck:deck.version):json({error:'Not found'},404);
    }
    return json({error:'Not found'},404);
  }catch(error){console.error(error);return json({error:'データ取得に失敗しました'},500);}
}
const publicAsset=path=>['/manifest.webmanifest','/sw.js','/icon-192.png','/icon-512.png','/icon-maskable.png','/apple-touch-icon.png'].includes(path)||/^\/assets\/[A-Za-z0-9._-]+\.(js|css)$/.test(path);
function secure(response) {
  const headers=new Headers(response.headers);
  headers.set('Cache-Control','private, no-store, max-age=0');
  headers.set('X-Content-Type-Options','nosniff');
  headers.set('X-Frame-Options','DENY');
  headers.set('Referrer-Policy','no-referrer');
  headers.set('Permissions-Policy','camera=(), microphone=(), geolocation=()');
  headers.set('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'");
  return new Response(response.body,{status:response.status,statusText:response.statusText,headers});
}
async function route(request,env){
  const url=new URL(request.url),path=url.pathname;
  const mode=authMode(env,url);
  if(!mode)return json({error:'認証設定が未完了です'},503);
  const read=request.method==='GET'||request.method==='HEAD';
  if(mode==='local'&&read&&publicAsset(path))return env.ASSETS.fetch(request);
  if(mode==='local'&&path==='/api/auth/login')return login(request,env);
  let authFailure;
  const actor=await authenticate(request,env,mode,code=>{authFailure=code;});
  if(path==='/login'&&mode==='local'&&read){
    if(actor)return Response.redirect(new URL('/',url),302);
    return env.ASSETS.fetch(new Request(new URL('/',url),request));
  }
  if(!actor){
    if(mode==='local'&&read&&!path.startsWith('/api/'))return Response.redirect(new URL('/login',url),302);
    return json({error:'認証が必要です',...(mode==='access'&&authFailure?{code:authFailure}:{})},401);
  }
  if(path==='/api/auth/session'&&request.method==='GET')return json(actor);
  if(path==='/api/auth/logout')return logout(request,env,mode);
  if(path.startsWith('/api/')){
    if(!read&&!sameOriginJson(request))return json({error:'同一オリジンのJSONが必要です'},403);
    return apiHandler(request,env,actor);
  }
  if(!read)return json({error:'Method not allowed'},405);
  if(path==='/login')return Response.redirect(new URL('/',url),302);
  return env.ASSETS.fetch(request);
}
export default {async fetch(request,env){
  try{return secure(await route(request,env));}
  catch(error){console.error('Request failed',error instanceof Error?error.message:'unknown');return secure(json({error:'処理に失敗しました'},500));}
}};
