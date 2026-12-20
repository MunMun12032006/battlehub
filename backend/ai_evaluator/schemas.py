from typing import Literal

from pydantic import BaseModel, Field


class GradingSummary(BaseModel):
    grade: Literal["A", "B", "C", "D"]
    similarity_score: float = Field(ge=0.0, le=1.0)
    notes: str = Field(min_length=1, max_length=500)


class EvaluationResult(GradingSummary):
    """Hasil evaluasi yang dikirim ke API."""
    kind: Literal["registration", "match_report"]
    subject_id: int
    source: Literal["ai", "fallback"] = "ai"   # "fallback" dipakai di Materi 8
    attempts: int = Field(default=1, ge=1)