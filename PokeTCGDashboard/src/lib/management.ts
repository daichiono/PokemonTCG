import type Seed from '../../../Shared/seed/dashboard.json';

export type Card = typeof Seed.cards[number];
export type RecipeItem = {card_id:string;quantity:number};
export type Version = {id:string;deck_id?:string;version:string;status:'draft'|'confirmed';parent_version_id:string|null;ruleset_id:string;content_hash:string|null;items:RecipeItem[]};
export type Deck = Omit<typeof Seed.decks[number],'version'> & {family?:string|null;version:Version};
export type Factor = {side:'A'|'B';tag:string;evidence:'reported'|'inferred';certainty:'reported'|'hypothesis'};
export type Match = {id:string;match_no:number;deck_a_id:string;deck_b_id:string;winner_side:'A'|'B';first_side:'A'|'B'|null;version_a_id:string|null;version_b_id:string|null;played_at:string|null;prizes_a:number|null;prizes_b:number|null;notes:string;source:string;factors:Factor[]};
export type Snapshot = Omit<typeof Seed,'decks'|'matches'> & {decks:Deck[];matches:Match[]};
export type Guide = {id:string;version_id:string;opponent_deck_id:string|null;phase:string;body:string;evidence:string;updated_at:string};
export type Purchase = {id:string;card_id:string|null;description:string;quantity:number|null;status:string;note:string};
export async function api<T>(path:string,method='GET',body?:unknown):Promise<T>{
  const response=await fetch('/api/'+path,{method,...(body===undefined?{}:{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
  const value=await response.json();
  if(!response.ok)throw Error(value.error??'処理に失敗しました');
  return value as T;
}
