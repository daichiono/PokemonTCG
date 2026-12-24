"""Explicit safe Dashboard handoff. No HTTP, execution or database writes."""
from hashlib import sha256
import json
from pathlib import Path
from poketcgsim.simulation.comparison_analysis import read_comparison,analyze_snapshot
from poketcgsim.simulation.comparison_tactics import public_tactics
from poketcgsim.storage.snapshot import content_hash
from poketcgsim.storage.recipe_catalog import require
from poketcgsim.storage.checkpoint import write_json
from poketcgsim.storage.recipe_catalog import RecipeCatalog
from poketcgsim.storage.official_decks import load_reference

SCHEMA='s13-dashboard-report-1'


def dashboard_report(path):
    manifest,status,reports=read_comparison(path)
    analysis=analyze_snapshot(manifest,status,reports)
    analysis['schema']='s13-dashboard-analysis-1'
    analysis.pop('unscored_conditions')
    for version in analysis['versions']:version['breakdowns'].pop('seed')
    for comparison in analysis['comparisons']:comparison['breakdowns'].pop('seed')
    def compact(value):
        if isinstance(value,dict):
            value.pop('complete_seed_deltas_pt',None)
            for child in value.values():compact(child)
        elif isinstance(value,list):
            for child in value:compact(child)
    compact(analysis)
    pins=manifest['frozen']['fingerprints']
    catalog=RecipeCatalog.from_document(manifest['frozen']['catalog']);reference_details=[]
    for version in catalog.versions:
        try:reference=load_reference(catalog.version(version))
        except (ValueError,OSError):reference=None
        matched=reference is not None and content_hash(reference)==pins['references'][version]
        reference_details.append({'version_id':version,'reference_scope':reference.get('reference_scope','公式デッキ参照') if matched else '凍結参照の本文は未確認',
                                  'physical_printings_confirmed':reference.get('physical_printings_of_new_provisional_IDs_confirmed') if matched else None})
    observations=[]
    for index,r in sorted(reports.items()):
        observations.append({'id':index,**{k:r.get(k) for k in ('recipe_versions','versions','seed','first','completed','winner','reason','steps','turns','state_hash','first_attack')},
                             'tactical':public_tactics(r.get('tactical'))})
    payload={'analysis':analysis,'reference_details':reference_details,'observations':observations,'observations_hash':content_hash(observations),
             'fingerprints':{k:pins[k] for k in ('engine_version','card_effect_revision','AI_sources','executor_sources','references')}|
                            {'AI_profile_hashes':{k:content_hash(v) for k,v in pins['AI_profiles'].items()}}}
    # Hash exact UTF-8 bytes to avoid Python/JS integral-float canonicalization differences.
    raw=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    return {'schema':SCHEMA,'source':'simulation-local','payload_json':raw,'content_hash':'sha256:'+sha256(raw.encode('utf-8')).hexdigest()}


def export_dashboard(path,output):
    require(not Path(output).exists(),'出力先の既存ファイルは上書きしません')
    document=dashboard_report(path);write_json(output,document);return document
