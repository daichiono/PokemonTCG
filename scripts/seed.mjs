import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
const spec = readFileSync('PokemonTCG_Codex_Design_v3.md', 'utf8');
const sections = spec.split('## 7. 初期データ')[1].split('## 8.')[0].split('### ').slice(1);
const ids = ['water', 'old-water', 'slowking', 'lucario', 'rayquaza', 'dragapult'];
const short = ['イルカマン', 'スターミー', 'ヤドキング', 'ルカリオZ', 'レックウザ', 'ドラパルト'];
const colors = ['#259dca', '#688aaa', '#986cc3', '#c98436', '#279e82', '#6b79ce'];
const cards = [];
const decks = sections.map((section, i) => {
  const lines = section.trim().split('\n');
  const [name, rest] = lines[0].split(' Ver');
  const version = rest.match(/^[\d.]+/)[0];
  const items = [];
  const categories = ['pokemon', 'goods', 'supporter', 'stadium', 'energy'];
  lines.filter(l => /^- (ポケモン|グッズ|サポート|スタジアム|エネ)/.test(l)).forEach((line, c) => {
    const content = line.slice(line.indexOf('：') + 1).trim();
    const entries = content === '伝説の溶岩洞 左2・右2' ? ['伝説の溶岩洞 左2', '伝説の溶岩洞 右2'] : content.split('、');
    entries.forEach((entry, j) => {
      const m = entry.trim().match(/^(.*?)[×]?([0-9]+)$/);
      if (!m) throw Error(entry);
      const cardId = `provisional:${ids[i]}:${c}:${j}`;
      cards.push({ id: cardId, name: m[1].trim(), category: categories[c], verification: 'unverified', set_code: null, card_number: null, effect_text: null, source: 'PokemonTCG_Codex_Design_v3.md §7' });
      items.push({ card_id: cardId, quantity: Number(m[2]) });
    });
  });
  return { id: ids[i], name: i===0 ? name.replace(/^水：/,"イルカマン：") : i===1 ? name.replace(/^旧水：/,"スターミー：") : name, short_name: short[i], color: colors[i], status: i === 1 ? 'retired' : 'active', version: { id: `${ids[i]}-v${version}`, version, status: 'confirmed', parent_version_id: null, ruleset_id: 'rules-unconfirmed', content_hash: null, items }, guide: lines.find(l => /^- (ガイド|課題)：/.test(l))?.replace(/^- (ガイド|課題)：/, '').replace('旧水の複数版','スターミーの複数版') ?? null, notes: i === 0 ? '購入済み・到着待ち。未対戦。所持枚数は未確認。' : i === 1 ? '過去成績は複数版を含む可能性あり。' : null };
});
const pairs = [[1,2,3,3],[1,3,2,5],[1,4,0,2],[1,5,0,2],[2,3,5,3],[2,4,2,0],[2,5,1,1],[3,4,0,2],[3,5,1,1],[4,5,2,0]];
const historical_pair_totals = pairs.map(([a,b,wins_a,wins_b], i) => ({id:`history-${i+1}`,deck_a_id:ids[a],deck_b_id:ids[b],wins_a,wins_b,cutoff_match_no:35,source:'PokemonTCG_Codex_Design_v3.md §8（#36〜38控除済み）'}));
const matches = [
  {id:'match-36',match_no:36,deck_a_id:'rayquaza',deck_b_id:'dragapult',winner_side:'A',notes:'ドラパルト側のエネ不足の可能性、攻撃開始タイミングが難しい。断定しない。',factors:[{side:'B',tag:'エネ不足の可能性',evidence:'reported',certainty:'hypothesis'}]},
  {id:'match-37',match_no:37,deck_a_id:'dragapult',deck_b_id:'lucario',winner_side:'A',notes:'ボムが機能しなかった。',factors:[{side:'B',tag:'ボムが機能せず',evidence:'reported',certainty:'reported'}]},
  {id:'match-38',match_no:38,deck_a_id:'dragapult',deck_b_id:'slowking',winner_side:'A',notes:'エネ十分、序盤キュレムで枯らされずドラパルト2体完成。',factors:[{side:'A',tag:'ドラパルト2体完成',evidence:'reported',certainty:'reported'}]}
].map(m => ({...m,version_a_id:null,version_b_id:null,first_side:null,played_at:null,prizes_a:null,prizes_b:null,source:'PokemonTCG_Codex_Design_v3.md §8'}));
matches.push(JSON.parse(readFileSync('Shared/seed/match-39.json','utf8')).match);
matches.push(JSON.parse(readFileSync('Shared/seed/match-40.json','utf8')).match);
const seed = {schema_version:'1.0.0',source:'PokemonTCG_Codex_Design_v3.md',cards,decks,historical_pair_totals,matches};
mkdirSync('Shared/seed',{recursive:true});
writeFileSync('Shared/seed/dashboard.json',JSON.stringify(seed,null,2)+'\n');
console.log(decks.map(d => `${d.short_name}: ${d.version.items.reduce((n,x)=>n+x.quantity,0)}`).join('\n'));
