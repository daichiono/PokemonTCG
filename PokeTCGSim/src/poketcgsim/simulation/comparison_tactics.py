"""Public aggregate telemetry only; never changes observations or chosen actions."""
SCHEMA='s13-tactics-1'
DEFINITIONS={
    'mulligans':'Initial setup redraw count for each player; not a causal accident rate.',
    'first_evolution':'First successful evolve or rare_candy operation.',
    'first_attack':'First attack operation; copy selection is a separate operation.',
    'first_direct_damage':'First attack/copy_attack/jet_bench/cruel_target resolution emitting positive damage (not damage_counters).',
    'turn_unit':'Global turn, starting at 1. Own turn = (global turn + 1) // 2 for actions by that player.',
    'limits':'Effect-only attacks, energy shortage, follow-up readiness and causal accident rates are not measured.'}


class TacticalObserver:
    def __init__(self):
        self.data={'schema':SCHEMA,'mulligans':None,**{k:[None,None] for k in ('first_evolution','first_attack','first_direct_damage')}}

    def start(self,state):self.data['mulligans']=list(state.mulligans)

    def __call__(self,before,decision,observation,after,events):
        side=before.current;kind=decision.selected.action.kind
        for field,yes in (
            ('first_evolution',kind in ('evolve','rare_candy')),
            ('first_attack',kind=='attack'),
            ('first_direct_damage',kind in ('attack','copy_attack','jet_bench','cruel_target') and any(e.kind=='damage' and e.actor==side and e.value>0 for e in events))):
            if yes and self.data[field][side] is None:self.data[field][side]=before.turn


class ObservedPair:
    def __init__(self,pair,observer):self.pair,self.observer=pair,observer
    def start(self,decks,seed,first):
        state=self.pair.start(decks,seed,first);self.observer.start(state);return state


def public_tactics(value):
    if not isinstance(value,dict) or value.get('schema')!=SCHEMA:return None
    result={'schema':SCHEMA}
    for field in ('mulligans','first_evolution','first_attack','first_direct_damage'):
        values=value.get(field)
        if values is not None and (not isinstance(values,list) or len(values)!=2 or any(v is not None and (type(v) is not int or v<(0 if field=='mulligans' else 1)) for v in values)):
            raise ValueError('戦術指標の形式が不正です')
        result[field]=values
    return result
