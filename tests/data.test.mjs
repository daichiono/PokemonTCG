import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import Ajv from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';
import {deckStats,pairStats,inTarget,rate,currentVersionCount,historicalMatchCount} from '../PokeTCGDashboard/src/lib/stats.mjs';
import {DatabaseSync} from 'node:sqlite';
import {readdirSync} from 'node:fs';
import {canonical,hash} from '../scripts/canonical.mjs';
const read=p=>JSON.parse(readFileSync(p,'utf8'));
const data=read('Shared/seed/dashboard.json');
const schema=read('Shared/schemas/dashboard-seed.schema.json');
const ajv=new Ajv({allErrors:true});addFormats(ajv);ajv.addSchema(schema);
const envelope=ajv.compile(read('Shared/schemas/exchange.schema.json'));
test('JSON Schema 2020-12: seed / exchange / round-trip',()=>{
 assert.equal(ajv.validate(schema.$id,data),true,JSON.stringify(ajv.errors));
 const fixture=read('Shared/fixtures/exchange-v1.json'); assert.equal(envelope(fixture),true,JSON.stringify(envelope.errors));
 assert.deepEqual(JSON.parse(JSON.stringify(fixture)).payload,data);assert.equal(fixture.content_hash,hash(data));assert.equal(canonical(data),readFileSync('Shared/fixtures/canonical-payload.txt','utf8'));
});
test('unknown schema major / extra fields / invalid quantity rejected',()=>{
 const fixture=read('Shared/fixtures/exchange-v1.json');fixture.schema_version='2.0.0';assert.equal(envelope(fixture),false);
 const copy=structuredClone(data);copy.cards[0].invented=true;assert.equal(ajv.validate(schema.$id,copy),false);delete copy.cards[0].invented;copy.decks[0].version.items[0].quantity=0;assert.equal(ajv.validate(schema.$id,copy),false);
});
test('all six recipes exactly 60; quantities positive; references and IDs unique',()=>{
 assert.equal(data.decks.length,6);const cardIds=new Set(data.cards.map(c=>c.id));assert.equal(cardIds.size,data.cards.length);
 assert.equal(new Set(data.decks.map(d=>d.id)).size,6);assert.equal(new Set(data.decks.map(d=>d.version.id)).size,6);
 for(const d of data.decks){assert.equal(d.version.items.reduce((n,x)=>n+x.quantity,0),60,d.id);for(const item of d.version.items){assert.ok(item.quantity>0);assert.ok(cardIds.has(item.card_id));}}
 assert.equal(data.cards.find(c=>c.name==='伝説の溶岩洞 左')?.category,'stadium');
 assert.equal(data.cards.find(c=>c.name==='伝説の溶岩洞 右')?.category,'stadium');
});
test('35 aggregate + 5 real records = 40; no fabricated #1–35 or future #41',()=>{
 assert.equal(historicalMatchCount(data),35);assert.deepEqual(data.matches.map(m=>m.match_no),[36,37,38,39,40]);
 assert.equal(new Set(data.matches.map(m=>m.id)).size,5);assert.equal(historicalMatchCount(data)+data.matches.length,40);assert.equal(new Set(data.historical_pair_totals.map(p=>[p.deck_a_id,p.deck_b_id].sort().join('|'))).size,10);
});
test('all specified win-loss totals, each side sums to 40',()=>{
 const expected={'rayquaza':[7,3],'slowking':[11,8],'dragapult':[6,6],'lucario':[11,11],'old-water':[5,12],'water':[0,0]};let wins=0,losses=0;
 for(const [id,[w,l]] of Object.entries(expected)){const s=deckStats(data,id);assert.deepEqual(s,{wins:w,losses:l},id);wins+=s.wins;losses+=s.losses;}assert.equal(wins,40);assert.equal(losses,40);assert.equal((wins+losses)/2,40);assert.equal(rate(11,11),'50.0%');assert.equal(rate(7,3),'70.0%');
});
test('pair orientation mirrors and no old-water data inherited by new water',()=>{
 const expected=[['old-water','slowking',3,3],['old-water','lucario',2,5],['old-water','rayquaza',0,2],['old-water','dragapult',0,2],['slowking','lucario',5,3],['slowking','rayquaza',2,0],['slowking','dragapult',1,2],['lucario','rayquaza',1,2],['lucario','dragapult',2,2],['rayquaza','dragapult',3,0]];
 for(const [a,b,w,l] of expected){const s=pairStats(data,a,b);assert.equal(s.wins,w);assert.equal(s.losses,l);}
 for(const a of data.decks)for(const b of data.decks.filter(d=>d.id!==a.id)){const ab=pairStats(data,a.id,b.id),ba=pairStats(data,b.id,a.id);assert.equal(ab.wins,ba.losses);assert.equal(ab.losses,ba.wins);}
 assert.equal(rate(0,0),'—');assert.equal(rate(7,2),'77.8%');assert.equal(inTarget(45,55),true);assert.equal(inTarget(55,45),true);assert.equal(inTarget(0,0),false);
});
test('unknown information remains null; versions excluded; #38 explanation preserved',()=>{
 for(const m of data.matches.filter(m=>m.match_no<=38)){assert.equal(m.version_a_id,null);assert.equal(m.version_b_id,null);assert.equal(m.played_at,null);assert.equal(m.first_side,null);assert.notEqual(m.deck_a_id,m.deck_b_id);}
 const counts={lucario:2,dragapult:1,rayquaza:1};for(const d of data.decks)assert.equal(currentVersionCount(data,d.version.id),counts[d.id]??0);
 assert.match(data.matches.find(m=>m.match_no===38).notes,/エネ十分.*キュレム.*ドラパルト2体/);
 assert.equal(data.matches[0].factors[0].certainty,'hypothesis');for(const c of data.cards)assert.equal(c.effect_text,null);
});
test('match #40 migration is idempotent, keeps prior records and recipes, and adds both hypotheses',()=>{
 const input=read('Shared/seed/match-40.json');
 assert.deepEqual(data.matches.find(m=>m.match_no===40),input.match);
 const db=new DatabaseSync(':memory:');
 const dir='PokeTCGDashboard/migrations';
 try{
   for(const file of readdirSync(dir).filter(f=>f.endsWith('.sql')&&f<'0011').sort())db.exec(readFileSync(`${dir}/${file}`,'utf8'));
   const recipes=()=>db.prepare('SELECT * FROM recipe_items ORDER BY version_id,position').all();
   const versions=()=>db.prepare('SELECT * FROM deck_versions ORDER BY id').all();
   const prior=()=>db.prepare('SELECT * FROM matches WHERE match_no<40 ORDER BY match_no').all();
   const previous=recipes(),previousVersions=versions(),previousMatches=prior();
   const migration=readFileSync(`${dir}/0011_match_40.sql`,'utf8');
   db.exec(migration);db.exec(migration);
   assert.deepEqual(recipes(),previous);assert.deepEqual(versions(),previousVersions);assert.deepEqual(prior(),previousMatches);
   assert.equal(db.prepare('SELECT count(*) n FROM matches').get().n,5);
   const {factors,...match}=input.match;
   assert.deepEqual({...db.prepare('SELECT * FROM matches WHERE match_no=40').get()},match);
   assert.deepEqual(db.prepare('SELECT side,tag,evidence,certainty FROM match_factors WHERE match_id=? ORDER BY position').all(match.id).map(f=>({...f})),factors);
   for(const guide of input.guides)assert.deepEqual({...db.prepare('SELECT id,version_id,opponent_deck_id,phase,body,evidence FROM guides WHERE id=?').get(guide.id)},guide);
   assert.equal(db.prepare('SELECT sum(wins_a+wins_b) n FROM historical_pair_totals').get().n,35);
 }finally{db.close();}
});
test('match #39 source and D1 migration are identical, idempotent and keep recipes unchanged',()=>{
 const input=read('Shared/seed/match-39.json');
 assert.deepEqual(data.matches.find(m=>m.match_no===39),input.match);
 const db=new DatabaseSync(':memory:');
 const dir='PokeTCGDashboard/migrations';
 try{
   for(const file of readdirSync(dir).filter(f=>f.endsWith('.sql')&&f<'0010').sort())db.exec(readFileSync(`${dir}/${file}`,'utf8'));
   const recipes=()=>db.prepare('SELECT * FROM recipe_items ORDER BY version_id,position').all();
   const versions=()=>db.prepare('SELECT * FROM deck_versions ORDER BY id').all();
   const previous=recipes(),previousVersions=versions();
   const migration=readFileSync(`${dir}/0010_match_39.sql`,'utf8');
   db.exec(migration);db.exec(migration);
   assert.deepEqual(recipes(),previous);assert.deepEqual(versions(),previousVersions);
   assert.equal(db.prepare('SELECT count(*) n FROM matches').get().n,4);
   const record=db.prepare('SELECT * FROM matches WHERE match_no=39').get();
   const {factors,...match}=input.match;assert.deepEqual({...record},match);
   const persistedFactors=db.prepare('SELECT side,tag,evidence,certainty FROM match_factors WHERE match_id=? ORDER BY position').all(match.id).map(f=>({...f}));
   assert.deepEqual(persistedFactors,factors);
   const guide=db.prepare('SELECT id,version_id,opponent_deck_id,phase,body,evidence FROM guides WHERE id=?').get(input.guide.id);
   assert.deepEqual({...guide},input.guide);
   assert.equal(db.prepare('SELECT sum(wins_a+wins_b) n FROM historical_pair_totals').get().n,35);
 }finally{db.close();}
});
