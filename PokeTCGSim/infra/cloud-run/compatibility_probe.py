"""Small deterministic five-deck contract; no learning/strength evaluation."""
import json
from hashlib import sha256
from pathlib import Path
import sys

from poketcgsim.agents.versions import choose_version,observe_version
from poketcgsim.replay.history import ReplayHistory,printing_hash
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.server.service import ALLOWED_AI
from poketcgsim.simulation.official_match import start_official_match
from poketcgsim.storage.recipe_catalog import load_catalog
from poketcgsim.teaching.records import encoded,fingerprint,plain
from poketcgsim.ui.session import ManualMatch


def contract():
    catalog=load_catalog();rows=[]
    for index,own in enumerate(('water-v1.0','lucario-v2.1','rayquaza-v1.0','dragapult-v1.0','slowking-v2.9')):
        opponent='lucario-v2.1' if own=='water-v1.0' else 'water-v1.0';seed=6044650+index
        state=start_official_match(catalog.snapshot(),own,opponent,seed,first=index%2)
        decks=[]
        for actor,identifier in enumerate((own,opponent)):
            v=catalog.version(identifier)
            decks.append({'deck_id':v.deck_id,'name':v.short_name,'version_id':v.version_id,'version':v.version,
                          'recipe_hash':v.recipe_hash,'printing_hash':printing_hash(state,actor)})
        ai=ALLOWED_AI[index%2];history=ReplayHistory(state,decks,{'controllers':('human','ai'),'policy':'deck','seed':seed+1000003},ai)
        match=ManualMatch.from_history(history);match.replay_mode=False;trace=[]
        for _ in range(8):
            before=match._state
            if before.phase=='finished':break
            observation=observe_version(ai,before,before.current,match.history.path)
            if before.current==1:
                decision=choose_version(ai,observation,catalog.family(opponent),'deck',seed+1000003)
                match._commit_actions((decision.selected.action,),decision)
            else:match.submit(0,match._generation)
            restored=ReplayHistory.from_document(json.loads(json.dumps(match.history.document())))
            assert state_hash(restored.current.state)==state_hash(match._state)
            trace.append({'state':state_hash(match._state),'observation':sha256(encoded(observation).encode()).hexdigest(),
                          'rng':sha256(encoded(match._state.rng).encode()).hexdigest()})
        rows.append({'version':own,'AI':ai,'seed':seed,'trace':trace})
    return {'schema':'s14-m2a2-compat-contract-1','fingerprint':fingerprint(),'fixtures':rows,'python':sys.version.split()[0],
            'functional_boundaries':sum(len(r['trace']) for r in rows),'Qt_loaded':any(k.startswith(('PySide6','shiboken6')) for k in sys.modules)}


if __name__=='__main__':print(json.dumps(contract(),sort_keys=True))
