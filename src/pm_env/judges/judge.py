from abc import ABC, abstractmethod

from pm_env.schemas.scoring import Scoring
from pm_env.schemas.transcript import Transcript


class Judge(ABC):
    @abstractmethod
    def evaluate(self, transcript: Transcript) -> Scoring: ...
