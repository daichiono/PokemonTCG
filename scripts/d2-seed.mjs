import fs from 'node:fs';
import { hash } from './canonical.mjs';
const seed=JSON.parse(fs.readFileSync('Shared/seed/dashboard.json','utf8'));
const sql=[];
const value=v=>v===null?'NULL':typeof v==='number'?String(v):"'"+String(v).replaceAll("'","''")+"'";
function insert(table,row){sql.push('INSERT INTO '+table+' ('+Object.keys(row).join(',')+') VALUES ('+Object.values(row).map(value).join(',')+');');}
for(const card of seed.cards){insert('cards',card);insert('inventory',{card_id:card.id,owned:null,ordered:null,held:null});}
for(const {version, ...deck} of seed.decks){
  insert('decks',deck);
  const {items,...metadata}=version;
  insert('deck_versions',{...metadata,deck_id:deck.id,content_hash:hash(items)});
  insert('current_versions',{deck_id:deck.id,version_id:version.id});
  items.forEach((item,position)=>insert('recipe_items',{version_id:version.id,...item,position}));
}
for(const pair of seed.historical_pair_totals)insert('historical_pair_totals',pair);
// Keep the original 38-match migration separate from later data migrations.
for(const {factors,...match} of seed.matches.filter(m=>m.match_no<=38)){insert('matches',match);factors.forEach((factor,position)=>insert('match_factors',{match_id:match.id,position,...factor}));}
fs.writeFileSync('PokeTCGDashboard/migrations/0002_seed.sql',sql.join('\n')+'\n');
