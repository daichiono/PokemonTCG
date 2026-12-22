"""I2-only public event attribution. The frozen I1/H modules are unchanged."""
from s11_ablation_metrics import TacticalMeter


class CauseMeter(TacticalMeter):
    def __init__(self,*args):
        super().__init__(*args)
        self.origins={}
        self.caused_prizes={'ability':0,'attack':0,'unknown':0}
        self.win_cause=None

    def inspect(self,before,decision,obs,after,events):
        action=decision.selected.action
        actor=action.actor
        ability=action.kind in ('bomb','adrena_brain')
        attack=action.kind in ('attack','copy_attack','phantom_counters','jet_bench','trifrost_targets','steel_choice','cruel_target')
        cause='ability' if ability else 'attack' if attack else None
        # A public KO carries its victim's public field cards. No hidden zone is read.
        for event in events:
            if event.kind=='knockout':
                beneficiary=1-event.actor
                self.origins[beneficiary]=cause or 'unknown'
        for owner in (0,1):
            taken=len(before.players[owner].prizes)-len(after.players[owner].prizes)
            if taken>0 and owner==self.side:
                self.caused_prizes[self.origins.get(owner,'unknown')]+=taken
        if after.phase=='finished' and after.winner==self.side:
            if action.kind in ('prize','bomb_prize'):
                self.win_cause=self.origins.get(self.side,'unknown')
            elif any(e.kind=='knockout' for e in events):
                self.win_cause=cause or 'unknown'
            else:
                self.win_cause='other'
        super().inspect(before,decision,obs,after,events)

    def result(self,report):
        result=super().result(report)
        result['public_event_prize_causes']=self.caused_prizes
        result['public_event_win_cause']=self.win_cause
        result['causal_scope']='public KO origin to mandatory prize choices; unsupported residual effects labelled unknown'
        return result
