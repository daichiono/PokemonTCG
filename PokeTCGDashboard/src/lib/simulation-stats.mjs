// Public aggregate calculations shared by import validation and seed drill-down.
export function ensure(value,message='Simulationの条件・集計が一致しません'){if(!value)throw Error(message);}
export const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const avg=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:null;
const quantiles=a=>{const v=[...a].sort((a,b)=>a-b);return {observed:v.length,mean_when_observed:avg(v),median_when_observed:v.length?(v[Math.floor((v.length-1)/2)]+v[Math.floor(v.length/2)])/2:null,p95_when_observed:v.length?v[Math.ceil(.95*v.length)-1]:null};};
export const dimensions={opponent_recipe:r=>r.opponent_recipe,opponent_AI:r=>r.opponent_ai,opponent_condition:r=>r.opponent_recipe+' / '+r.opponent_ai,start_order:r=>r.first===r.side?'first':'second',placement:r=>'P'+(r.side+1)};
export function jobsFor(c){
  ensure(Number.isSafeInteger(c.seed+c.seed_count)&&Math.abs(c.seed)+c.seed_count<2**53);
  const logical=2*c.ais.length*c.opponents.length*c.seed_count*(c.first==='both'?2:1)*(c.placements==='both'?2:1);
  ensure(logical<=20000,'Dashboardは1比較20,000視点までです。切り詰めずに取り込みを停止しました');
  ensure(c.before!==c.after&&new Set(c.ais).size===c.ais.length&&c.ais.length>0&&c.opponents.length>0&&new Set(c.opponents.map(canonical)).size===c.opponents.length);
  const jobs=new Map(),sides=c.placements==='both'?[0,1]:[c.placements==='p1'?0:1];
  for(let seed=c.seed;seed<c.seed+c.seed_count;seed++)for(const focal of [c.before,c.after])for(const ai of c.ais)for(const [opponent_recipe,opponent_ai] of c.opponents)for(const side of sides){
    const recipes=side===0?[focal,opponent_recipe]:[opponent_recipe,focal],ais=side===0?[ai,opponent_ai]:[opponent_ai,ai];
    const firsts=c.first==='both'?[0,1]:[c.first==='first'?side:1-side];
    for(const first of firsts){const key=canonical([recipes,ais,seed,first]);if(!jobs.has(key))jobs.set(key,{id:jobs.size,recipes,ais,seed,first,views:[]});jobs.get(key).views.push({focal,ai,opponent_recipe,opponent_ai,side});}
  }
  return [...jobs.values()];
}
export function rowsFor(payload){
  const jobs=jobsFor(payload.analysis.conditions),reports=new Map();
  for(const r of payload.observations){
    ensure(!reports.has(r.id)&&jobs[r.id]);const j=jobs[r.id];
    ensure(canonical([r.recipe_versions,r.versions,r.seed,r.first])===canonical([j.recipes,j.ais,j.seed,j.first]));
    ensure(r.completed||r.winner===null&&['error','timeout','step_limit'].includes(r.reason));
    reports.set(r.id,r);
  }
  return {jobs,reports,views:jobs.flatMap(j=>j.views.map(v=>({...v,id:j.id,seed:j.seed,first:j.first,report:reports.get(j.id)??null})))};
}
export function group(rows,fn){const map=new Map();for(const r of rows){const k=fn(r);if(!map.has(k))map.set(k,[]);map.get(k).push(r);}return map;}
const score=(r,win=false)=>!r.report?.completed?null:r.report.winner===null?(win?0:.5):Number(r.report.winner===r.side);
function tactics(rows){
  return Object.fromEntries(['mulligans','first_evolution','first_attack','first_direct_damage'].map(field=>{
    const values=[],n={pending:0,not_collected:0,completed_without_event:0,incomplete_without_event:0};
    for(const row of rows){const r=row.report;const data=r?.tactical;const array=data?data[field]:field==='first_attack'?r?.first_attack:null;
      if(!r)n.pending++;else if(!array)n.not_collected++;else if(array[row.side]!==null){const value=array[row.side];ensure(Number.isSafeInteger(value)&&value>=(field==='mulligans'?0:1));values.push(value);}
      else n[r.completed?'completed_without_event':'incomplete_without_event']++;
    }
    const result={planned_views:rows.length,...n,...quantiles(values)};
    if(field==='mulligans')Object.assign(result,{mulligan_rate:values.length?values.filter(v=>v>0).length/values.length:null,unit:'setup redraw count'});
    else {const den=values.length+n.completed_without_event+n.incomplete_without_event;Object.assign(result,{not_observed_fraction:den?(n.completed_without_event+n.incomplete_without_event)/den:null,unit:'global turn',own_turn_when_observed:quantiles(values.map(v=>Math.floor((v+1)/2)))});}
    return [field,result];
  }));
}
export function summary(rows){
  const counts={wins:0,losses:0,draws:0,pending:0,error:0,timeout:0,step_limit:0},values=[];
  for(const row of rows){const r=row.report;if(!r)counts.pending++;else if(!r.completed)counts[r.reason]++;else{const v=score(row);values.push(v);counts[r.winner===null?'draws':v===1?'wins':'losses']++;}}
  const n=rows.length,missing=n-values.length,sum=values.reduce((a,b)=>a+b,0);
  return {planned_views:n,unique_physical_conditions:new Set(rows.map(r=>r.id)).size,completed_views:values.length,...counts,completion_rate:n?values.length/n:null,win_rate:values.length?counts.wins/values.length:null,score_rate:avg(values),planned_win_rate_bounds:n?[counts.wins/n,(counts.wins+missing)/n]:null,planned_score_rate_bounds:n?[sum/n,(sum+missing)/n]:null,tactical:tactics(rows)};
}
const context=r=>canonical([r.opponent_recipe,r.opponent_ai,r.side,r.first,r.seed]);
function differences(newer,older,win=false){
  const old=new Map(older.map(r=>[context(r),r]));ensure(old.size===older.length&&newer.length===older.length);
  return newer.map(r=>{ensure(old.has(context(r)));const x=score(r,win),y=score(old.get(context(r)),win);return {seed:r.seed,key:context(r),value:x===null||y===null?null:x-y,low:(x??0)-(y??1),high:(x??1)-(y??0)};});
}
function delta(values){
  const full=[...group(values,r=>r.seed).values()].filter(v=>v.every(r=>r.value!==null)).map(v=>avg(v.map(r=>r.value))),joint=values.filter(r=>r.value!==null);
  return {planned_pairs:values.length,jointly_completed_pairs:joint.length,unscored_pairs:values.length-joint.length,joint_complete_delta_pt:joint.length?100*avg(joint.map(r=>r.value)):null,planned_delta_bounds_pt:values.length?[100*avg(values.map(r=>r.low)),100*avg(values.map(r=>r.high))]:null,planned_seed_blocks:new Set(values.map(r=>r.seed)).size,complete_seed_blocks:full.length,complete_block_delta_pt:full.length?100*avg(full):null,_full:full};
}
export function paired(newer,older){return {score:delta(differences(newer,older)),win:delta(differences(newer,older,true))};}
export function assertEqual(expected,actual){
  if(typeof expected==='number'){ensure(typeof actual==='number'&&Math.abs(expected-actual)<1e-8);return;}
  if(expected===null||typeof expected!=='object'){ensure(expected===actual);return;}
  if(Array.isArray(expected)){ensure(Array.isArray(actual)&&expected.length===actual.length);expected.forEach((v,i)=>assertEqual(v,actual[i]));return;}
  ensure(actual&&typeof actual==='object');for(const [k,v] of Object.entries(expected))assertEqual(v,actual[k]);
}
function checkDelta(expected,actual){
  const {_full,...rest}=expected;assertEqual(rest,actual);
  if(_full.length<2)ensure(actual.complete_block_95pct_pt===null&&typeof actual.CI_unavailable_reason==='string');
  else{const ci=actual.complete_block_95pct_pt;ensure(Array.isArray(ci)&&ci.length===2&&ci[0]<=ci[1]&&ci[0]>=100*Math.min(..._full)-1e-8&&ci[1]<=100*Math.max(..._full)+1e-8&&actual.CI_unavailable_reason===null,'95%区間の範囲・対応seedが不正です');}
}
function cells(rows,fn,actual,check){const groups=group(rows,fn);ensure(groups.size===actual.length&&new Set(actual.map(c=>canonical(c.key))).size===actual.length);for(const cell of actual){ensure(groups.has(cell.key));check(groups.get(cell.key),cell);}}
export function verifyStatistics(payload){
  const a=payload.analysis,{jobs,reports,views}=rowsFor(payload),physical={physical_planned:jobs.length,physical_recorded:reports.size,physical_pending:jobs.length-reports.size,physical_completed:0,physical_draws:0,incomplete_reasons:{error:0,timeout:0,step_limit:0},logical_views:views.length};
  for(const r of reports.values())if(r.completed){physical.physical_completed++;physical.physical_draws+=Number(r.winner===null);}else physical.incomplete_reasons[r.reason]++;
  assertEqual(physical,a.physical);
  if(a.physical.status==='finished'||a.physical.status==='finished_with_incomplete')ensure(physical.physical_pending===0&&(a.physical.status==='finished'?physical.physical_completed===physical.physical_planned:physical.physical_completed<physical.physical_planned));
  const groups=group(views,r=>canonical([r.focal,r.ai])),c=a.conditions;
  ensure(groups.size===a.versions.length&&new Set(a.versions.map(v=>canonical([v.recipe,v.ai]))).size===a.versions.length);
  for(const v of a.versions){const rows=groups.get(canonical([v.recipe,v.ai]));ensure(rows);assertEqual(summary(rows),v.overall);for(const [name,fn] of Object.entries(dimensions))cells(rows,fn,v.breakdowns[name],(part,cell)=>assertEqual(summary(part),cell.summary));}
  ensure(a.comparisons.length===c.ais.length&&new Set(a.comparisons.map(v=>v.ai)).size===c.ais.length);
  const deltas=[];
  for(const comp of a.comparisons){ensure(c.ais.includes(comp.ai)&&comp.before===c.before&&comp.after===c.after);const newer=groups.get(canonical([c.after,comp.ai])),older=groups.get(canonical([c.before,comp.ai]));const d=paired(newer,older);checkDelta(d.score,comp.score);checkDelta(d.win,comp.win);deltas.push(d.score.joint_complete_delta_pt);
    for(const [name,fn] of Object.entries(dimensions)){const old=group(older,fn);cells(newer,fn,comp.breakdowns[name],(part,cell)=>{const d=paired(part,old.get(cell.key));checkDelta(d.score,cell.score);checkDelta(d.win,cell.win);});}
  }
  ensure(a.AI_interactions.length===c.ais.length*(c.ais.length-1)/2);let interaction=0;
  for(let i=0;i<c.ais.length;i++)for(let j=i+1;j<c.ais.length;j++){
    const x=differences(groups.get(canonical([c.after,c.ais[i]])),groups.get(canonical([c.before,c.ais[i]]))),y=new Map(differences(groups.get(canonical([c.after,c.ais[j]])),groups.get(canonical([c.before,c.ais[j]]))).map(r=>[r.key,r]));
    const rows=x.map(r=>{const s=y.get(r.key);return {seed:r.seed,value:r.value===null||s.value===null?null:s.value-r.value,low:s.low-r.high,high:s.high-r.low};});
    const actual=a.AI_interactions[interaction++];ensure(actual.left_ai===c.ais[i]&&actual.right_ai===c.ais[j]);checkDelta(delta(rows),actual);
  }
  ensure(a.AI_tendency_reversal_requires_review===(deltas.some(d=>d!==null&&d>0)&&deltas.some(d=>d!==null&&d<0)));
  return {jobs,reports,views};
}
export function seedDetails(payload,ai,seed){const {views}=rowsFor(payload),c=payload.analysis.conditions;const rows=views.filter(r=>r.seed===seed&&r.ai===ai);const before=rows.filter(r=>r.focal===c.before),after=rows.filter(r=>r.focal===c.after);const d=paired(after,before);const clean=v=>{const result={...v};delete result._full;return {...result,complete_block_95pct_pt:null,CI_unavailable_reason:'単一seedの区間は算出しません'};};return {before:summary(before),after:summary(after),score:clean(d.score),win:clean(d.win)};}
