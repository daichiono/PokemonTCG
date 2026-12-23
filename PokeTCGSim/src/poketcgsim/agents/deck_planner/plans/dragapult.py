from . import Plan,finish_possible

def generate(e):
    line=[p for p in e.field if e.definition(p.stack[-1]).id in ('official:46779','official:46780','official:48656')]
    if not line:return []
    return [Plan('DRAGAPULT_COUNTERS','ドラパルト：進化・打点とダメカン配分',tuple(p.stack[0] for p in line),
        {'counter_phase':e.o['phase']=='phantom_counters','public_targets':tuple((p.stack[0],e.remaining_hp(p)) for p in e.opposing),
         'adrena_sources':tuple(p.stack[0] for p in e.field if e.definition(p.stack[-1]).ability=='adrena_brain'),
         'finish_possible':finish_possible(e)})]

def relevance(e,a):
    if a.kind in ('phantom_counters','adrena_brain'):
        target=e.pokemon(a.target,e.opposing)
        return 8+(1/e.remaining_hp(target)) if target and e.remaining_hp(target)>0 else 0
    if a.kind=='attack':return 7
    target=e.pokemon(a.target,e.field)
    if a.kind in ('evolve','rare_candy') and a.card and e.definition(a.card).id=='official:48656':return 7
    if a.kind in ('attach','switch','retreat') and target and e.definition(target.stack[-1]).id=='official:48656':return 6
    return 0

def progress(e):return (sum(e.remaining_hp(p)<=0 for p in e.opposing),int(e.o['phase']=='phantom_counters'),int(bool(e.active and e.definition(e.active.stack[-1]).id=='official:48656' and e.best_damage(e.active)>0)),sum(e.definition(p.stack[-1]).id=='official:48656' for p in e.field))
