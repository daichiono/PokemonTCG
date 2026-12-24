"""Compute a search decision outside the Qt thread; commit only on that thread."""
from PySide6.QtCore import QThread

from poketcgsim.agents.versions import observe_version, choose_version


class SearchWorker(QThread):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.cancelled = False
        self.generation = session._generation
        self.position = (session.history.branch_id, session.history.position)
        self.version = session.history.ai_version
        self.observation = observe_version(self.version, session._state, session.current,
                                          session.history.path[:session.history.position+1])
        sample = self.observation['_search_sample']
        def active_sample(seed):
            if self.cancelled or self.isInterruptionRequested():
                raise RuntimeError('探索をキャンセルしました')
            return sample(seed)
        self.observation['_search_sample'] = active_sample
        self.deck = session.deck_records[session.current]['deck_id']
        self.strategy, self.seed = session.history.ai_config['policy'], session.ai_seed
        self.result, self.error = None, None

    def run(self):
        try:
            if not self.cancelled and not self.isInterruptionRequested():
                self.result = choose_version(self.version, self.observation, self.deck, self.strategy, self.seed)
        except Exception as error:
            self.error = error

    def applicable(self, session):
        return (not self.cancelled and not self.isInterruptionRequested() and session is self.session and session.can_ai_step
                and session._generation == self.generation
                and (session.history.branch_id, session.history.position) == self.position)

    def cancel(self):
        self.cancelled = True
        self.requestInterruption()
