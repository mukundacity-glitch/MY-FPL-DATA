from typing import Protocol, Mapping, Any
class Candidate(Protocol):
    model_id: str
    def predict(self, evidence: Mapping[str, Any]) -> list[dict]: ...
