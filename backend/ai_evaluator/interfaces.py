from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class EvaluationRequest:
    kind: str                                  # "registration" | "match_report"
    data: dict = field(default_factory=dict)


class IAIEvaluator(ABC):
    @abstractmethod
    def evaluate(self, request: EvaluationRequest) -> dict:
        """Kontrak: kembalikan dict dengan kunci grade, similarity_score, notes.

        Dikembalikan sebagai dict (bukan objek) karena AI vendor sungguhan
        juga mengembalikan JSON yang belum tentu valid.
        """