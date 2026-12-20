const ok = (data, status=200) => Response.json(data,{status,headers:{'Cache-Control':'no-store'}});
class Invalid extends Error {}
function requireValue(condition,message){if(!condition)throw new Invalid(message);}
const string=(v,max=500)=>typeof v==='string'&&v.trim().length>0&&v.length<=max;
const nullableInt=(v,max)=>v===null||Number.isSafeInteger(v)&&v>=0&&v<=max;
const id=()=>crypto.randomUUID();
const now=()=>new Date().toISOString();
const auditStatement=(db,action,entity,details,actor)=>db.prepare('INSERT INTO audit_log(id,action,entity_id,created_at,details,actor_id) VALUES (?,?,?,?,?,?)').bind(id(),action,entity,now(),JSON.stringify(details),actor.id);
const prep=(db,sql,...params)=>db.prepare(sql).bind(...params);
async function all(db,sql,...params){return (await prep(db,sql,...params).all()).results;}
async function one(db,sql,...params){return prep(db,sql,...params).first();}
async function versions(db,deck){
  const list=await all(db,'SELECT * FROM deck_versions WHERE deck_id=? ORDER BY rowid DESC',deck);
  const items=await all(db,'SELECT r.version_id,r.card_id,r.quantity FROM recipe_items r JOIN deck_versions v ON v.id=r.version_id WHERE v.deck_id=? ORDER BY r.position',deck);
  return list.map(v=>({...v,items:items.filter(i=>i.version_id===v.id).map(({card_id,quantity})=>({card_id,quantity}))}));
}
function recipeStatements(db,version,items){return items.map((item,i)=>prep(db,'INSERT INTO recipe_items(version_id,card_id,quantity,position) VALUES (?,?,?,?)',version,item.card_id,item.quantity,i));}
async function validateRecipe(db,items){
  requireValue(Array.isArray(items)&&items.length<=200,'レシピが不正です');
  requireValue(items.every(i=>i&&string(i.card_id)&&Number.isInteger(i.quantity)&&i.quantity>=1&&i.quantity<=60),'枚数は1〜60の整数です');
  requireValue(new Set(items.map(i=>i.card_id)).size===items.length,'同じカードIDが重複しています');
  const cards=new Set((await all(db,'SELECT id FROM cards')).map(c=>c.id));
  requireValue(items.every(i=>cards.has(i.card_id)),'未登録カードがあります');
}
async function validateMatch(db,b){
  requireValue(b&&string(b.deck_a_id)&&string(b.deck_b_id)&&b.deck_a_id!==b.deck_b_id,'異なるデッキを指定してください');
  requireValue(['A','B'].includes(b.winner_side)&&[null,'A','B'].includes(b.first_side),'勝者または先後が不正です');
  requireValue(typeof b.notes==='string'&&b.notes.length<=5000,'メモが長すぎます');
  requireValue(b.played_at===null||typeof b.played_at==='string'&&Number.isFinite(Date.parse(b.played_at))&&/^\d{4}-\d{2}-\d{2}$/.test(b.played_at)&&new Date(b.played_at).toISOString().slice(0,10)===b.played_at,'日付が不正です');
  requireValue(nullableInt(b.prizes_a,6)&&nullableInt(b.prizes_b,6),'残サイドは0〜6または未確認です');
  for(const side of ['a','b']){
    requireValue(await one(db,'SELECT id FROM decks WHERE id=?',b['deck_'+side+'_id']),'デッキが存在しません');
    const version=b['version_'+side+'_id'];
    requireValue(version===null||await one(db,"SELECT id FROM deck_versions WHERE id=? AND deck_id=? AND status='confirmed'",version,b['deck_'+side+'_id']),'使用版がデッキに所属していません');
  }
  requireValue(Array.isArray(b.factors)&&b.factors.length<=30&&b.factors.every(f=>f&&['A','B'].includes(f.side)&&string(f.tag,100)&&['reported','inferred'].includes(f.evidence)&&['reported','hypothesis'].includes(f.certainty)),'勝敗要因が不正です');
}
const matchFields=b=>[b.deck_a_id,b.deck_b_id,b.winner_side,b.notes,b.version_a_id,b.version_b_id,b.first_side,b.played_at,b.prizes_a,b.prizes_b];
const factorStatements=(db,match,factors)=>factors.map((f,i)=>prep(db,'INSERT INTO match_factors VALUES (?,?,?,?,?,?)',match,i,f.side,f.tag,f.evidence,f.certainty));
function csvCell(v){const s=String(v??'');return '"'+(/^[=+\-@\t\r]/.test(s)?"'"+s:s).replaceAll('"','""')+'"';}
export async function manage(request,db,path,digest,actor){
  const audit=(db,action,entity,details={})=>auditStatement(db,action,entity,details,actor);
  const method=request.method;
  const parts=path.split('/').slice(2).map(decodeURIComponent);
  const [kind,key,action]=parts;
  const known=['versions','decks','matches','guides','purchases','backup','cards'];
  if(!known.includes(kind))return null;
  try{
    if(method==='GET'){
      if(kind==='decks'&&key&&action==='versions')return ok(await versions(db,key));
      if(kind==='versions'&&!key)return ok(await all(db,'SELECT id,deck_id,version,status FROM deck_versions ORDER BY rowid'));
      if(kind==='versions'&&key){const v=await one(db,'SELECT deck_id FROM deck_versions WHERE id=?',key);return v?ok((await versions(db,v.deck_id)).find(x=>x.id===key)):ok({error:'版が見つかりません'},404);}
      if(kind==='guides')return ok(await all(db,'SELECT * FROM guides ORDER BY rowid'));
      if(kind==='purchases')return ok(await all(db,'SELECT * FROM purchase_items ORDER BY rowid'));
      if(kind==='matches'&&key==='cancelled')return ok(await all(db,'SELECT m.*,c.cancelled_at FROM matches m JOIN cancelled_matches c ON c.match_id=m.id ORDER BY m.match_no'));
      if(kind==='matches'&&key==='history-csv'){
        const history=await all(db,'SELECT * FROM historical_pair_totals ORDER BY rowid');
        const columns=['deck_a_id','deck_b_id','wins_a','wins_b','cutoff_match_no','source'];
        return new Response('\ufeff'+[columns.join(','),...history.map(row=>columns.map(k=>csvCell(row[k])).join(','))].join('\r\n'),{headers:{'Content-Type':'text/csv; charset=utf-8','Content-Disposition':'attachment; filename=history.csv'}});
      }
      if(kind==='matches'&&key==='csv'){
        const matches=await all(db,'SELECT m.* FROM matches m LEFT JOIN cancelled_matches c ON c.match_id=m.id WHERE c.match_id IS NULL ORDER BY match_no');
        const header=['match_no','deck_a_id','deck_b_id','version_a_id','version_b_id','winner_side','first_side','played_at','prizes_a','prizes_b','notes'];
        const csv=[header.join(','),...matches.map(m=>header.map(k=>csvCell(m[k])).join(','))].join('\r\n');
        return new Response('\ufeff'+csv,{headers:{'Content-Type':'text/csv; charset=utf-8','Content-Disposition':'attachment; filename="matches.csv"'}});
      }
      if(kind==='backup'){
        const tables=['cards','decks','deck_versions','current_versions','recipe_items','historical_pair_totals','matches','match_factors','inventory','cancelled_matches','guides','purchase_items','audit_log','match_requests','imported_exports'];
        const payload=Object.fromEntries(await Promise.all(tables.map(async t=>[t,await all(db,'SELECT * FROM '+t+' ORDER BY rowid')])));
        return ok({schema_version:'1.2.0',source:'dashboard-backup',export_id:id(),created_at:now(),payload,content_hash:await digest(payload)});
      }
      return null;
    }
    if(!['POST','PATCH','DELETE'].includes(method))return null;
    if(request.headers.get('origin')!==new URL(request.url).origin||!request.headers.get('content-type')?.startsWith('application/json'))return ok({error:'同一オリジンのJSONが必要です'},403);
    let b;try{b=await request.json();}catch{return ok({error:'JSONが不正です'},400);}
    requireValue(b&&typeof b==='object'&&!Array.isArray(b),'入力が不正です');
    if(kind==='cards'&&method==='POST'&&!key){
      requireValue(string(b.name,150)&&['pokemon','goods','supporter','stadium','energy'].includes(b.category),'カード名と分類を入力してください');
      const cardId='provisional:manual:'+id();
      await db.batch([prep(db,"INSERT INTO cards VALUES (?,?,?,'unverified',NULL,NULL,NULL,'user-reported')",cardId,b.name.trim(),b.category),prep(db,'INSERT INTO inventory VALUES (?,NULL,NULL,NULL)',cardId),audit(db,'card.create',cardId)]);
      return ok({id:cardId},201);
    }
    if(kind==='decks'&&method==='POST'&&!key){
      requireValue(string(b.name,150)&&string(b.short_name,40)&&string(b.version,30),'名称・略称・版を入力してください');
      requireValue(string(b.family,100),'系統を入力してください');
      let items=[],rules='rules-unconfirmed',parent=null;
      if(b.copy_version_id){const original=await one(db,'SELECT * FROM deck_versions WHERE id=?',b.copy_version_id);requireValue(original,'複製元がありません');items=await all(db,'SELECT card_id,quantity FROM recipe_items WHERE version_id=? ORDER BY position',original.id);rules=original.ruleset_id;parent=original.id;}
      const deck=id(),version=id();
      await db.batch([prep(db,"INSERT INTO decks(id,name,short_name,color,status,guide,notes,family) VALUES (?,?,?,'#498f80','planned',NULL,NULL,?)",deck,b.name.trim(),b.short_name.trim(),b.family.trim()),prep(db,"INSERT INTO deck_versions VALUES (?,?,?,'draft',?,?,NULL)",version,deck,b.version.trim(),parent,rules),...recipeStatements(db,version,items),prep(db,'INSERT INTO current_versions VALUES (?,?)',deck,version),audit(db,'deck.create',deck,{parent})]);
      return ok({id:deck,version_id:version},201);
    }
    if(kind==='decks'&&method==='PATCH'&&key&&!action){
      requireValue(['active','retired','planned'].includes(b.status),'状態が不正です');
      const d=await one(db,'SELECT * FROM decks WHERE id=?',key);requireValue(d,'デッキが見つかりません');
      if(b.status==='active')requireValue(await one(db,"SELECT v.id FROM current_versions c JOIN deck_versions v ON v.id=c.version_id WHERE c.deck_id=? AND v.status='confirmed'",key),'先に版を確定してください');
      await db.batch([prep(db,'UPDATE decks SET status=? WHERE id=?',b.status,key),audit(db,'deck.status',key,{before:d.status,after:b.status})]);return ok({id:key});
    }
    if(kind==='decks'&&method==='POST'&&key&&action==='versions'){
      requireValue(string(b.version,30),'版名を入力してください');
      const parent=await one(db,'SELECT * FROM deck_versions WHERE id=? AND deck_id=?',b.parent_version_id,key);requireValue(parent,'親版が見つかりません');
      requireValue(!await one(db,'SELECT id FROM deck_versions WHERE deck_id=? AND version=?',key,b.version.trim()),'同じ版名があります');
      const items=await all(db,'SELECT card_id,quantity FROM recipe_items WHERE version_id=? ORDER BY position',parent.id);
      const version=id();
      await db.batch([prep(db,"INSERT INTO deck_versions VALUES (?,?,?,'draft',?,?,NULL)",version,key,b.version.trim(),parent.id,parent.ruleset_id),...recipeStatements(db,version,items),audit(db,'version.create',version,{parent:parent.id})]);return ok({id:version},201);
    }
    if(kind==='versions'&&key&&method==='PATCH'){
      const v=await one(db,'SELECT * FROM deck_versions WHERE id=?',key);requireValue(v,'版が見つかりません');
      if(action==='activate'){
        requireValue(v.status==='confirmed','確定版のみ現行版にできます');
        await db.batch([prep(db,'UPDATE current_versions SET version_id=? WHERE deck_id=?',key,v.deck_id),audit(db,'version.activate',key)]);return ok({id:key});
      }
      requireValue(v.status==='draft','確定版は編集できません');
      if(action==='confirm'){
        const items=await all(db,'SELECT card_id,quantity FROM recipe_items WHERE version_id=? ORDER BY position',key);
        requireValue(items.reduce((n,i)=>n+i.quantity,0)===60,'60枚にしてください');
        const contentHash=await digest(items);
        await db.batch([prep(db,"UPDATE deck_versions SET status='confirmed',content_hash=? WHERE id=?",contentHash,key),audit(db,'version.confirm',key)]);return ok({id:key});
      }
      requireValue(!action,'操作が不正です');await validateRecipe(db,b.items);
      await db.batch([prep(db,'DELETE FROM recipe_items WHERE version_id=?',key),...recipeStatements(db,key,b.items),audit(db,'version.update',key)]);return ok({id:key});
    }
    if(kind==='matches'&&method==='POST'&&!key){
      requireValue(string(b.request_id,100),'登録IDが必要です');
      const prior=await one(db,'SELECT match_id FROM match_requests WHERE request_id=?',b.request_id);
      if(prior)return ok({id:prior.match_id});
      await validateMatch(db,b);
      const match=id();
      try{await db.batch([prep(db,"INSERT INTO matches(id,match_no,deck_a_id,deck_b_id,winner_side,notes,version_a_id,version_b_id,first_side,played_at,prizes_a,prizes_b,source) SELECT ?,MAX(35,COALESCE(MAX(match_no),35))+1,?,?,?,?,?,?,?,?,?,?,'user-reported' FROM matches",match,...matchFields(b)),prep(db,'INSERT INTO match_requests VALUES (?,?)',b.request_id,match),...factorStatements(db,match,b.factors),audit(db,'match.create',match)]);}catch(error){const existing=await one(db,'SELECT match_id FROM match_requests WHERE request_id=?',b.request_id);if(existing)return ok({id:existing.match_id});throw error;}
      return ok({id:match},201);
    }
    if(kind==='matches'&&key&&['PATCH','DELETE'].includes(method)){
      const original=await one(db,'SELECT * FROM matches WHERE id=? AND id NOT IN (SELECT match_id FROM cancelled_matches)',key);requireValue(original,'対戦が見つからないか取消済みです');
      if(method==='DELETE'){requireValue(b.confirm===true,'取消確認が必要です');await db.batch([prep(db,'INSERT INTO cancelled_matches VALUES (?,?)',key,now()),audit(db,'match.cancel',key,original)]);return ok({id:key});}
      await validateMatch(db,b);
      const originalFactors=await all(db,'SELECT * FROM match_factors WHERE match_id=? ORDER BY position',key);
      await db.batch([prep(db,'UPDATE matches SET deck_a_id=?,deck_b_id=?,winner_side=?,notes=?,version_a_id=?,version_b_id=?,first_side=?,played_at=?,prizes_a=?,prizes_b=? WHERE id=?',...matchFields(b),key),prep(db,'DELETE FROM match_factors WHERE match_id=?',key),...factorStatements(db,key,b.factors),audit(db,'match.edit',key,{...original,factors:originalFactors})]);return ok({id:key});
    }
    if(kind==='guides'&&['POST','PATCH'].includes(method)){
      requireValue(string(b.body,5000)&&['opening','middle','late','matchup','general'].includes(b.phase)&&['reported','hypothesis'].includes(b.evidence),'ガイド入力が不正です');
      requireValue(await one(db,"SELECT id FROM deck_versions WHERE id=? AND status='confirmed'",b.version_id),'確定版を選択してください');
      requireValue(b.opponent_deck_id===null||await one(db,'SELECT id FROM decks WHERE id=?',b.opponent_deck_id),'対面が不正です');
      const guide=key||id();
      if(key)requireValue(await one(db,'SELECT id FROM guides WHERE id=?',key),'ガイドがありません');
      const stmt=key?prep(db,'UPDATE guides SET version_id=?,opponent_deck_id=?,phase=?,body=?,evidence=?,updated_at=? WHERE id=?',b.version_id,b.opponent_deck_id,b.phase,b.body,b.evidence,now(),guide):prep(db,'INSERT INTO guides VALUES (?,?,?,?,?,?,?)',guide,b.version_id,b.opponent_deck_id,b.phase,b.body,b.evidence,now());
      await db.batch([stmt,audit(db,key?'guide.edit':'guide.create',guide)]);return ok({id:guide});
    }
    if(kind==='purchases'&&['POST','PATCH'].includes(method)){
      requireValue(string(b.description,150)&&['needed','ordered','arrived','held'].includes(b.status)&&typeof b.note==='string'&&b.note.length<=1000,'購入項目が不正です');
      requireValue(b.quantity===null||Number.isSafeInteger(b.quantity)&&b.quantity>0,'必要枚数は正整数または未確認です');
      requireValue(b.card_id===null||await one(db,'SELECT id FROM cards WHERE id=?',b.card_id),'カードが見つかりません');
      const purchase=key||id();
      if(key)requireValue(await one(db,'SELECT id FROM purchase_items WHERE id=?',key),'購入項目がありません');
      const stmt=key?prep(db,'UPDATE purchase_items SET card_id=?,description=?,quantity=?,status=?,note=? WHERE id=?',b.card_id,b.description,b.quantity,b.status,b.note,purchase):prep(db,'INSERT INTO purchase_items VALUES (?,?,?,?,?,?)',purchase,b.card_id,b.description,b.quantity,b.status,b.note);
      await db.batch([stmt,audit(db,key?'purchase.edit':'purchase.create',purchase)]);return ok({id:purchase});
    }
    return null;
  }catch(error){if(error instanceof Invalid)return ok({error:error.message},400);console.error(error);return ok({error:'保存に失敗しました'},409);}
}
