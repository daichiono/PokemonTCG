// Shared strict handoff contract and precompiled Worker validation (no runtime eval).
import {writeFileSync} from 'node:fs';
import Ajv from 'ajv/dist/2020.js';
import standalone from 'ajv/dist/standalone/index.js';
const str={type:'string',maxLength:2000},id={type:'string',pattern:'^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$'},hex={type:'string',pattern:'^[a-f0-9]{64}$'},hash={type:'string',pattern:'^sha256:[a-f0-9]{64}$'};
const int={type:'integer',minimum:0,maximum:9007199254740991},num={type:'number'},bool={type:'boolean'};
const nil=s=>({anyOf:[s,{type:'null'}]}),arr=(s,max=200000)=>({type:'array',items:s,maxItems:max}),obj=p=>({type:'object',properties:p,required:Object.keys(p),additionalProperties:false}),ref=n=>({$ref:'#/$defs/'+n});
const pair=s=>({...arr(s,2),minItems:2});
const dict=s=>({type:'object',maxProperties:500,propertyNames:{type:'string',pattern:'^[A-Za-z0-9_./-]{1,250}$'},additionalProperties:s});
const dimensions={opponent_recipe:arr(ref('summaryCell')),opponent_AI:arr(ref('summaryCell')),opponent_condition:arr(ref('summaryCell')),start_order:arr(ref('summaryCell')),placement:arr(ref('summaryCell'))};
const breakdowns=obj(dimensions),pairedBreakdowns=obj(Object.fromEntries(Object.keys(dimensions).map(k=>[k,arr(ref('pairedCell'))])));
const defs={
  quantiles:obj({observed:int,mean_when_observed:nil(num),median_when_observed:nil(num),p95_when_observed:nil(num)}),
  turnMetric:obj({planned_views:int,pending:int,not_collected:int,completed_without_event:int,incomplete_without_event:int,observed:int,mean_when_observed:nil(num),median_when_observed:nil(num),p95_when_observed:nil(num),not_observed_fraction:nil(num),unit:{const:'global turn'},own_turn_when_observed:ref('quantiles')}),
  mulligan:obj({planned_views:int,pending:int,not_collected:int,completed_without_event:int,incomplete_without_event:int,observed:int,mean_when_observed:nil(num),median_when_observed:nil(num),p95_when_observed:nil(num),mulligan_rate:nil(num),unit:{const:'setup redraw count'}}),
  summary:obj({planned_views:int,unique_physical_conditions:int,completed_views:int,wins:int,losses:int,draws:int,pending:int,error:int,timeout:int,step_limit:int,completion_rate:nil(num),win_rate:nil(num),score_rate:nil(num),planned_win_rate_bounds:nil(pair(num)),planned_score_rate_bounds:nil(pair(num)),tactical:obj({mulligans:ref('mulligan'),first_evolution:ref('turnMetric'),first_attack:ref('turnMetric'),first_direct_damage:ref('turnMetric')})}),
  summaryCell:obj({key:{anyOf:[str,int]},summary:ref('summary')}),
  delta:obj({planned_pairs:int,jointly_completed_pairs:int,unscored_pairs:int,joint_complete_delta_pt:nil(num),planned_delta_bounds_pt:nil(pair(num)),planned_seed_blocks:int,complete_seed_blocks:int,complete_block_delta_pt:nil(num),complete_block_95pct_pt:nil(pair(num)),CI_unavailable_reason:nil(str)}),
  pairedCell:obj({key:{anyOf:[str,int]},score:ref('delta'),win:ref('delta')}),
  recipe:obj({id,deck_id:id,version:str,status:{const:'confirmed'},parent_version_id:nil(id),ruleset_id:str,content_hash:hash,items:arr(obj({card_id:{type:'string',pattern:'^[A-Za-z0-9:._-]{1,200}$'},quantity:{type:'integer',minimum:1,maximum:60}}),200)}),
  config:obj({before:id,after:id,ais:arr(id,4),opponents:arr(pair(id),20),seed:{type:'integer',minimum:-9007199254740991,maximum:9007199254740991},seed_count:{type:'integer',minimum:1,maximum:10000},workers:{type:'integer',minimum:1,maximum:4},first:{enum:['both','first','second']},placements:{enum:['both','p1','p2']},step_limit:{type:'integer',minimum:1,maximum:1000},timeout_seconds:{type:'number',exclusiveMinimum:0,maximum:3600},max_seconds:{type:'number',minimum:5,maximum:7200},memory_mib:{type:'integer',minimum:128,maximum:4096},strategy:{enum:['deck','common','random']}}),
  analysis:obj({schema:{const:'s13-dashboard-analysis-1'},source:{const:'simulation-version-comparison'},manifest_hash:hash,input_results_hash:hash,analysis_source_sha256:hex,
    method:obj({confidence:{const:.95},method:{const:'percentile bootstrap of complete paired seed blocks'},resamples:{const:2000},random_seed:{const:91217},minimum_seed_blocks:{const:2},multiplicity:str,point:str,missing:str,limitations:str}),
    metric_definitions:obj({mulligans:str,first_evolution:str,first_attack:str,first_direct_damage:str,turn_unit:str,limits:str}),conditions:ref('config'),recipe_metadata:arr(ref('recipe'),22),
    physical:obj({schema:{const:'s13-version-comparison-1'},status:{enum:['ready','running','paused','finished','finished_with_incomplete','error']},physical_planned:int,physical_recorded:int,physical_pending:int,physical_completed:int,physical_draws:int,incomplete_reasons:obj({error:int,timeout:int,step_limit:int}),logical_views:int,elapsed_seconds:{type:'number',minimum:0},stop_reason:nil(str),active:bool,cooldown_until:nil(num)}),
    versions:arr(obj({recipe:id,ai:id,overall:ref('summary'),breakdowns}),8),comparisons:arr(obj({ai:id,before:id,after:id,score:ref('delta'),win:ref('delta'),breakdowns:pairedBreakdowns}),4),
    AI_interactions:arr({allOf:[ref('interaction')]},6),AI_tendency_reversal_requires_review:bool,automatic_adoption:{const:false},human_records_included:{const:false},notices:arr(str,20)}),
  interaction:obj({left_ai:id,right_ai:id,direction:{const:'right version delta minus left version delta'},...Object.fromEntries([])}),
  tactics:obj({schema:{const:'s13-tactics-1'},mulligans:nil(pair(nil(int))),first_evolution:nil(pair(nil(int))),first_attack:nil(pair(nil(int))),first_direct_damage:nil(pair(nil(int)))})
};
defs.interaction=obj({...defs.interaction.properties,...defs.delta.properties});
const payload=obj({analysis:ref('analysis'),reference_details:arr(obj({version_id:id,reference_scope:str,physical_printings_confirmed:nil(bool)}),22),observations:arr(obj({id:int,recipe_versions:pair(id),versions:pair(id),seed:{type:'integer'},first:{enum:[0,1]},completed:bool,winner:nil({enum:[0,1]}),reason:str,steps:nil(int),turns:nil(int),state_hash:nil(hex),first_attack:nil(pair(nil(int))),tactical:nil(ref('tactics'))})),observations_hash:hash,
  fingerprints:obj({engine_version:str,card_effect_revision:str,AI_sources:dict(hex),executor_sources:dict(hex),references:dict(hash),AI_profile_hashes:dict(hash)})});
const schema={$schema:'https://json-schema.org/draft/2020-12/schema',$id:'https://poketcg.local/simulation-report-payload-1',...payload,$defs:defs};
writeFileSync('Shared/schemas/simulation-report.schema.json',JSON.stringify(schema,null,2)+'\n');
const ajv=new Ajv({code:{source:true,esm:true},strict:true});const validate=ajv.compile(schema);
const code=standalone(ajv,validate).replaceAll('require("ajv/dist/runtime/ucs2length").default','ucs2length.default');
writeFileSync('PokeTCGDashboard/worker/simulation-validator.mjs','/* Generated by scripts/simulation-schema.mjs. */\n/* eslint-disable */\nimport ucs2length from "ajv/dist/runtime/ucs2length.js";\n'+code);
