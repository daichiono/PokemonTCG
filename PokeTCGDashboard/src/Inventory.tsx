import { useEffect, useState } from 'react';

type Card = {id:string;name:string;category:string;verification:string};
type Counts = {card_id:string;owned:number|null;ordered:number|null;held:number|null};
const labels = {owned:'所持',ordered:'購入済み未到着',held:'保留'} as const;
const categories: Record<string,string> = {pokemon:'ポケモン',goods:'グッズ・どうぐ',supporter:'サポート',stadium:'スタジアム',energy:'エネルギー'};

function CardRow({card,initial,onSaved}:{card:Card;initial:Counts;onSaved:(counts:Counts)=>void}) {
  const [values,setValues]=useState(initial);
  const [status,setStatus]=useState('');
  const [busy,setBusy]=useState(false);
  async function save() {
    setBusy(true);setStatus('');
    try {
      const {owned,ordered,held}=values;
      const response=await fetch('/api/inventory/'+encodeURIComponent(card.id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({owned,ordered,held})});
      if(!response.ok)throw Error();
      setStatus('保存済み');onSaved(values);
    } catch {setStatus('保存できませんでした');}
    finally {setBusy(false);}
  }
  const valid=Object.keys(labels).every(key=>{const v=values[key as keyof typeof labels];return v===null||Number.isSafeInteger(v)&&v>=0;});
  return <article className="inventory-row"><div><h3>{card.name}</h3><p>{categories[card.category]} · 印刷版・効果未確認</p><small>{card.id}</small></div><div className="count-fields">{Object.entries(labels).map(([key,label])=><label key={key}>{label}<input type="number" min="0" step="1" value={values[key as keyof typeof labels]??''} placeholder="未確認" onChange={e=>{setValues(v=>({...v,[key]:e.target.value===''?null:Number(e.target.value)}));setStatus('未保存');}}/></label>)}</div><div className="save-area"><button disabled={!valid||busy} onClick={save}>保存</button><small role="status">{status}</small></div></article>;
}
export function Inventory({cards}:{cards:Card[]}) {
  const [counts,setCounts]=useState<Counts[]|null>(null);
  const [error,setError]=useState('');
  const [query,setQuery]=useState('');
  const [category,setCategory]=useState('');
  const [preview,setPreview]=useState<{envelope: unknown; changes:{before:Counts;after:Counts}[]; count:number}|null>(null);
  const [importStatus,setImportStatus]=useState('');
  const [revision,setRevision]=useState(0);
  async function importFile(file:File) {
    setPreview(null);setImportStatus('');
    try {if(file.size>2_000_000)throw Error('ファイルが大きすぎます');const envelope:unknown=JSON.parse(await file.text());const r=await fetch('/api/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({envelope,confirm:false})});const result=await r.json();if(!r.ok)throw Error(result.error);setPreview({envelope,...result});}catch(e){setImportStatus(e instanceof Error?e.message:'読込失敗');}
  }
  async function confirmImport(){if(!preview)return;try{const r=await fetch('/api/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({envelope:preview.envelope,confirm:true})});const result=await r.json();if(!r.ok)throw Error(result.error);setImportStatus('取り込み完了');setPreview(null);const updated=await fetch('/api/inventory');setCounts(await updated.json());setRevision(v=>v+1);}catch(e){setImportStatus(e instanceof Error?e.message:'取込失敗');}}
  useEffect(()=>{fetch('/api/inventory').then(r=>{if(!r.ok)throw Error();return r.json();}).then(setCounts).catch(()=>setError('所持情報を取得できませんでした'));},[]);
  const filtered=cards.filter(c=>c.name.includes(query)&&(!category||c.category===category));
  return <><div className="heading"><div className="eyebrow">CARD COLLECTION</div><h1>カードマスター・所持管理</h1><p>仮IDごとに確認できた枚数を記録できます。</p></div><div className="notice">印刷版未確認の{cards.length}件を保持しています。同名カードは別の仮IDとして表示します。空欄は未確認、0は確認済みのゼロです。仮ID間の合算・デッキ割当は印刷版確認後に行います。</div><section className="panel inventory-panel"><div className="inventory-toolbar"><label>カード名<input value={query} onChange={e=>setQuery(e.target.value)} placeholder="カード名で検索"/></label><label>カテゴリ<select value={category} onChange={e=>setCategory(e.target.value)}><option value="">すべて</option>{Object.entries(categories).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></label><a className="export-button" href="/api/export" download="poketcg-snapshot.json">交換JSONを保存</a><label>交換JSONの復元<input type="file" accept=".json,application/json" onChange={e=>{const file=e.target.files?.[0];if(file)void importFile(file);e.target.value='';}}/></label></div>{importStatus&&<p role="status">{importStatus}</p>}{preview&&<div className="notice"><h3>所持情報の差分：{preview.count}件</h3>{preview.changes.map(c=><p key={c.after.card_id}>{cards.find(x=>x.id===c.after.card_id)?.name}：{Object.keys(labels).map(k=>{const key=k as keyof typeof labels;return labels[key]+' '+(c.before[key]??'未確認')+' → '+(c.after[key]??'未確認');}).join(' / ')}</p>)}<button className="export-button" onClick={confirmImport}>差分を承認して復元</button> <button onClick={()=>setPreview(null)}>取消</button></div>}<p className="inventory-result">{filtered.length} / {cards.length} 件</p>{error||(!counts?'読み込み中…':filtered.map(card=>{const initial=counts.find(c=>c.card_id===card.id);return initial&&<CardRow key={card.id+revision} card={card} initial={initial} onSaved={saved=>setCounts(items=>items?.map(i=>i.card_id===saved.card_id?saved:i)??null)}/>;}))}</section></>;
}

export function RecipeInventory({items,cards}:{items:{card_id:string;quantity:number}[];cards:Card[]}) {
  const [counts,setCounts]=useState<Counts[]|null>(null);
  const [error,setError]=useState(false);
  useEffect(()=>{fetch('/api/inventory').then(r=>{if(!r.ok)throw Error();return r.json();}).then(setCounts).catch(()=>setError(true));},[]);
  return <section className="panel recipe-inventory"><h2>現行レシピの所持・不足</h2><p className="footnote">同じカードIDの所持枚数と比較します。注文・保留は所持に含めません。空欄の所持枚数は未確認です。</p>{error?<p>所持情報を取得できませんでした。</p>:!counts?<p>読み込み中…</p>:items.map(item=>{const owned=counts.find(c=>c.card_id===item.card_id)?.owned??null;return <div className="recipe-row" key={item.card_id}><span>{cards.find(c=>c.id===item.card_id)?.name}</span><span>必要{item.quantity} · 所持{owned??'未確認'} · 不足{owned===null?'未確認':Math.max(0,item.quantity-owned)}</span></div>;})}<LinkToInventory/></section>;
}
function LinkToInventory(){return <a href="/cards">所持枚数を確認・編集</a>;}
