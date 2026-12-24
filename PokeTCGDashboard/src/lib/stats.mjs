// Historical aggregates contain only #1–35; individual records begin at #36.
export function historicalMatchCount(data) {
  return data.historical_pair_totals.reduce((total,pair)=>total+pair.wins_a+pair.wins_b,0);
}
export function pairStats(data, a, b) {
  let wins = 0, losses = 0;
  for (const p of data.historical_pair_totals) {
    if (p.deck_a_id === a && p.deck_b_id === b) { wins += p.wins_a; losses += p.wins_b; }
    if (p.deck_b_id === a && p.deck_a_id === b) { wins += p.wins_b; losses += p.wins_a; }
  }
  for (const m of data.matches) {
    if (![m.deck_a_id,m.deck_b_id].includes(a) || ![m.deck_a_id,m.deck_b_id].includes(b) || a === b) continue;
    const winner = m.winner_side === 'A' ? m.deck_a_id : m.deck_b_id;
    if (winner === a) wins++; else losses++;
  }
  return {wins,losses,total:wins+losses,rate:wins+losses ? wins/(wins+losses)*100 : null};
}
export function deckStats(data, id) {
  return data.decks.filter(d=>d.id !== id).reduce((s,d)=> {
    const p = pairStats(data,id,d.id); return {wins:s.wins+p.wins,losses:s.losses+p.losses};
  },{wins:0,losses:0});
}
export function rate(wins, losses) { return wins+losses ? `${(wins/(wins+losses)*100).toFixed(1)}%` : '—'; }
export function inTarget(wins, losses) { const p = wins/(wins+losses); return wins+losses > 0 && p >= .45 && p <= .55; }
export function currentVersionCount(data, versionId) { return data.matches.filter(m=>m.version_a_id === versionId || m.version_b_id === versionId).length; }
export function versionStats(data, versionId) {
  const rows=data.matches.filter(m=>m.version_a_id===versionId||m.version_b_id===versionId);
  const wins=rows.filter(m=>(m.winner_side==='A'?m.version_a_id:m.version_b_id)===versionId).length;
  return {wins,losses:rows.length-wins};
}
