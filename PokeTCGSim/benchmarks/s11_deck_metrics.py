"""J2-only labels; frozen J1B outcome/timing meter remains unchanged."""
from collections import Counter
from s11_selective_metrics import SelectiveMeter

class DeckMeter(SelectiveMeter):
    def __init__(self,*args):super().__init__(*args);self.deck_counts=Counter();self.plan_kinds=Counter()
    def inspect(self,before,decision,obs,after,events):
        if obs['player']==self.side and hasattr(decision,'deckplan'):
            info=decision.deckplan;r=decision.selective
            self.deck_counts['decisions']+=1
            self.plan_kinds.update(p['kind'] for p in info['plans'])
            self.deck_counts['plugin_triggered']+=any(t.startswith('J2_') for t in r['triggers'])
            self.deck_counts['conditional_plan_judgments']+=any(p['conditional'] for p in info['plans'])
            self.deck_counts['certified_same_first_action']+=bool(r.get('certified_continuation'))
            self.deck_counts['conditional_prefixes']+=len(r.get('conditional_prefixes',[]))
        super().inspect(before,decision,obs,after,events)
    def result(self,report):
        result=super().result(report);result['deck_planner']={'counts':dict(self.deck_counts),'plan_kinds':dict(self.plan_kinds)}
        return result
