import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync} from 'node:fs';
import {hash} from '../scripts/canonical.mjs';
import {deckStats,versionStats} from '../PokeTCGDashboard/src/lib/stats.mjs';
const input=JSON.parse(readFileSync('Shared/seed/lucario-v2.2.json','utf8'));
const dir='PokeTCGDashboard/migrations';
function setup(){const db=new DatabaseSync(':memory:');for(const file of readdirSync(dir).filter(f=>f.endsWith('.sql')&&f<'0013').sort())db.exec(readFileSync(`${dir}/${file}`,'utf8'));return db;}
const migration=readFileSync(`${dir}/0013_lucario_v22.sql`,'utf8');
test('Lucario 2.2: append-only, idempotent, 60 cards, +5/-5, ACE SPEC, ownership and separated results',()=>{
 const db=setup();
 try{
  const rows=table=>db.prepare(`SELECT * FROM ${table} ORDER BY rowid`).all();
  const tables=['cards','deck_versions','recipe_items','matches','match_factors','historical_pair_totals','inventory','guides','purchase_items'];
  const before=Object.fromEntries(tables.map(t=>[t,rows(t)]));
  const oldDecks=rows('decks'),oldCurrent=rows('current_versions');
  const stats=()=>({decks:rows('decks'),matches:rows('matches'),historical_pair_totals:rows('historical_pair_totals')});
  const priorStats=deckStats(stats(),'lucario');
  db.exec(migration);const once=Object.fromEntries([...tables,'decks','current_versions','audit_log'].map(t=>[t,rows(t)]));
  db.exec(migration);for(const [t,value] of Object.entries(once))assert.deepEqual(rows(t),value,`idempotent ${t}`);
  for(const [t,values] of Object.entries(before))assert.deepEqual(rows(t).slice(0,values.length),values,`preserves ${t}`);
  assert.deepEqual(rows('decks').filter(d=>d.id!=='lucario'),oldDecks.filter(d=>d.id!=='lucario'));
  assert.deepEqual(rows('current_versions').filter(d=>d.deck_id!=='lucario'),oldCurrent.filter(d=>d.deck_id!=='lucario'));
  assert.equal(db.prepare("SELECT version_id FROM current_versions WHERE deck_id='lucario'").get().version_id,input.version.id);
  const recipe=id=>db.prepare('SELECT card_id,quantity FROM recipe_items WHERE version_id=? ORDER BY position').all(id).map(x=>({...x}));
  const actual=recipe(input.version.id);assert.deepEqual(actual,input.version.items);assert.equal(hash(actual),input.version.content_hash);
  assert.equal(actual.reduce((n,x)=>n+x.quantity,0),60);
  const parent=recipe(input.parent_version_id),map=new Map(parent.map(x=>[x.card_id,x.quantity]));
  const ids=new Set([...map.keys(),...actual.map(x=>x.card_id)]);let added=0,removed=0;
  for(const id of ids){const diff=(actual.find(x=>x.card_id===id)?.quantity??0)-(map.get(id)??0);added+=Math.max(0,diff);removed+=Math.max(0,-diff);}
  assert.equal(added,5);assert.equal(removed,5);
  const names=db.prepare("SELECT c.name,r.quantity FROM recipe_items r JOIN cards c ON c.id=r.card_id WHERE r.version_id='lucario-v2.2'").all();
  assert.deepEqual(names.filter(x=>['プライムキャッチャー','マキシマムベルト'].includes(x.name)).map(x=>({...x})),[{name:'マキシマムベルト',quantity:1}]);
  const category=db.prepare("SELECT c.category,sum(r.quantity) n FROM recipe_items r JOIN cards c ON c.id=r.card_id WHERE version_id='lucario-v2.2' GROUP BY c.category").all();
  assert.deepEqual(Object.fromEntries(category.map(x=>[x.category,x.n])),{energy:10,goods:17,pokemon:20,stadium:1,supporter:12});
  for(const c of input.cards)assert.deepEqual({...db.prepare('SELECT * FROM inventory WHERE card_id=?').get(c.id)},{card_id:c.id,owned:null,ordered:null,held:null});
  assert.equal(actual.find(x=>x.card_id==='provisional:lucario:0:0').quantity,3);
  assert.deepEqual(deckStats(stats(),'lucario'),priorStats);
  assert.deepEqual(versionStats(stats(),'lucario-v2.2'),{wins:0,losses:0});
  assert.deepEqual(versionStats(stats(),'lucario-v2.1'),{wins:2,losses:0});
  assert.equal(db.prepare("SELECT count(*) n FROM guides WHERE version_id='lucario-v2.2'").get().n,5);
  assert.equal(db.prepare('PRAGMA foreign_key_check').all().length,0);
 }finally{db.close();}
});
test('registration refuses an unexpected active parent rather than overwriting a later version',()=>{
 const db=setup();try{
  db.exec("INSERT INTO deck_versions VALUES('lucario-future','lucario','9.9','draft','lucario-v2.1','rules-unconfirmed',NULL); UPDATE current_versions SET version_id='lucario-future' WHERE deck_id='lucario';");
  db.exec('BEGIN');assert.throws(()=>db.exec(migration),/CHECK constraint/);db.exec('ROLLBACK');
  assert.equal(db.prepare("SELECT version_id FROM current_versions WHERE deck_id='lucario'").get().version_id,'lucario-future');
  assert.equal(db.prepare("SELECT count(*) n FROM deck_versions WHERE id='lucario-v2.2'").get().n,0);
 }finally{db.close();}
});
