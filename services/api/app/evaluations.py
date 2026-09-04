import re
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import Settings


class EvaluationOutcome(StrEnum):
    SCORED = "scored"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class TranscriptTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    speaker: str = Field(pattern=r"^(candidate|agent)$")
    text: str = Field(min_length=1, max_length=20_000)
    question_id: str | None = Field(default=None, max_length=64)
    is_final: bool


class EvidenceCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: UUID
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    quote_snapshot: str = Field(min_length=1, max_length=4_000)

    @model_validator(mode="after")
    def offsets_are_ordered(self) -> EvidenceCitation:
        if self.end_offset <= self.start_offset:
            raise ValueError("Evidence end offset must be greater than start offset")
        return self


class CompetencyEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    competency_id: UUID
    outcome: EvaluationOutcome
    score: int | None = Field(default=None, ge=1, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence: list[EvidenceCitation] = Field(max_length=20)
    missing_evidence: list[str] = Field(max_length=20)
    contradictions: list[str] = Field(max_length=20)
    rationale: str = Field(min_length=1, max_length=4_000)

    @model_validator(mode="after")
    def outcome_matches_score_and_evidence(self) -> CompetencyEvaluation:
        if self.outcome is EvaluationOutcome.SCORED and (
            self.score is None or not self.evidence
        ):
            raise ValueError("A scored competency requires a score and evidence")
        if self.outcome is EvaluationOutcome.INSUFFICIENT_EVIDENCE and (
            self.score is not None or self.evidence or not self.missing_evidence
        ):
            raise ValueError(
                "Insufficient evidence requires no score or citations and an explicit gap"
            )
        return self


class EvaluationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(pattern=r"^1\.0$")
    prompt_version: str = Field(pattern=r"^competency-evaluator\.v1$")
    rubric_version_id: UUID
    interview_plan_id: UUID
    transcript_version: int = Field(ge=1)
    competencies: list[CompetencyEvaluation] = Field(min_length=1, max_length=5)


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rubric_version_id: UUID
    interview_plan_id: UUID
    transcript_version: int = Field(ge=1)
    competencies: list[dict[str, object]] = Field(min_length=1, max_length=5)
    turns: list[TranscriptTurn]
    covered_question_ids: list[str]


class EvaluationValidation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requires_manual_review: bool
    review_reasons: list[str]
    weighted_score: float | None = Field(default=None, ge=1, le=5)


class EvaluationProvider(Protocol):
    name: str
    model: str

    async def generate(self, data: EvaluationInput) -> dict[str, object]: ...


class FakeEvaluationProvider:
    """Deterministic evaluator restricted to synthetic development and tests."""

    name = "fake"
    model = "deterministic-evaluator-1"

    async def generate(self, data: EvaluationInput) -> dict[str, object]:
        final_candidate_turns = [
            turn for turn in data.turns if turn.is_final and turn.speaker == "candidate"
        ]
        results: list[dict[str, object]] = []
        for competency in data.competencies:
            raw_question_ids = competency["question_ids"]
            if not isinstance(raw_question_ids, list):
                raise ValueError("Competency question identifiers are invalid")
            question_ids = [str(item) for item in raw_question_ids]
            matching_turn = next(
                (turn for turn in final_candidate_turns if turn.question_id in question_ids),
                None,
            )
            if matching_turn is None or not set(question_ids).intersection(
                data.covered_question_ids
            ):
                raw_expected = competency.get("expected_evidence")
                missing_evidence = (
                    [str(item) for item in raw_expected]
                    if isinstance(raw_expected, list)
                    else ["candidate evidence"]
                )
                results.append(
                    {
                        "competency_id": competency["id"],
                        "outcome": "insufficient_evidence",
                        "score": None,
                        "confidence": 0.0,
                        "evidence": [],
                        "missing_evidence": missing_evidence,
                        "contradictions": [],
                        "rationale": "No covered final candidate turn was available.",
                    }
                )
                continue
            quote = matching_turn.text[:4_000]
            results.append(
                {
                    "competency_id": competency["id"],
                    "outcome": "scored",
                    "score": 3,
                    "confidence": 0.8,
                    "evidence": [
                        {
                            "turn_id": matching_turn.id,
                            "start_offset": 0,
                            "end_offset": len(quote),
                            "quote_snapshot": quote,
                        }
                    ],
                    "missing_evidence": [],
                    "contradictions": [],
                    "rationale": "Synthetic deterministic result for development only.",
                }
            )
        return {
            "schema_version": "1.0",
            "prompt_version": "competency-evaluator.v1",
            "rubric_version_id": data.rubric_version_id,
            "interview_plan_id": data.interview_plan_id,
            "transcript_version": data.transcript_version,
            "competencies": results,
        }


class InvalidFakeEvaluationProvider:
    name = "fake-invalid"
    model = "invalid-evaluator-output-1"

    async def generate(self, data: EvaluationInput) -> dict[str, object]:
        del data
        return {"unexpected": "invalid synthetic output"}


class UnconfiguredEvaluationProvider:
    name = "unconfigured"
    model = "unconfigured"

    async def generate(self, data: EvaluationInput) -> dict[str, object]:
        del data
        raise RuntimeError("Evaluation provider is not configured")


def build_evaluation_provider(settings: Settings) -> EvaluationProvider:
    if settings.evaluation_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError("The fake evaluation provider is forbidden in production")
        return FakeEvaluationProvider()
    if settings.evaluation_provider == "fake_invalid":
        if settings.environment != "test":
            raise RuntimeError("The invalid fake evaluation provider is restricted to tests")
        return InvalidFakeEvaluationProvider()
    return UnconfiguredEvaluationProvider()


def _normalize_quote(value: str) -> str:
    return re.sub(r"[^\w]+", " ", value.casefold(), flags=re.UNICODE).strip()


def validate_evaluation(
    output: EvaluationOutput, data: EvaluationInput
) -> EvaluationValidation:
    if output.rubric_version_id != data.rubric_version_id:
        raise ValueError("Evaluation references a different rubric version")
    if output.interview_plan_id != data.interview_plan_id:
        raise ValueError("Evaluation references a different interview plan")
    if output.transcript_version != data.transcript_version:
        raise ValueError("Evaluation references a different transcript version")

    expected_competency_ids = {UUID(str(item["id"])) for item in data.competencies}
    actual_competency_ids = [item.competency_id for item in output.competencies]
    if len(actual_competency_ids) != len(set(actual_competency_ids)):
        raise ValueError("Competency evaluations must be unique")
    if set(actual_competency_ids) != expected_competency_ids:
        raise ValueError("Every rubric competency must be evaluated exactly once")

    turns = {turn.id: turn for turn in data.turns if turn.is_final}
    review_reasons: list[str] = []
    competency_inputs = {UUID(str(item["id"])): item for item in data.competencies}
    covered_questions = set(data.covered_question_ids)

    for result in output.competencies:
        competency = competency_inputs[result.competency_id]
        raw_question_ids = competency["question_ids"]
        if not isinstance(raw_question_ids, list):
            raise ValueError("Competency question identifiers are invalid")
        question_ids = {str(item) for item in raw_question_ids}
        if not question_ids.intersection(covered_questions):
            if result.outcome is not EvaluationOutcome.INSUFFICIENT_EVIDENCE:
                raise ValueError("An uncovered competency cannot receive a score")
            review_reasons.append(f"uncovered_competency:{result.competency_id}")

        for citation in result.evidence:
            turn = turns.get(citation.turn_id)
            if turn is None or turn.speaker != "candidate":
                raise ValueError("Evidence must reference a final candidate turn")
            if citation.end_offset > len(turn.text):
                raise ValueError("Evidence offsets exceed the referenced turn")
            excerpt = turn.text[citation.start_offset : citation.end_offset]
            if _normalize_quote(excerpt) != _normalize_quote(citation.quote_snapshot):
                raise ValueError("Evidence quote does not match the referenced turn")

        if result.score is not None and result.score >= 4 and result.confidence < 0.6:
            review_reasons.append(f"high_score_low_confidence:{result.competency_id}")
        if result.contradictions:
            review_reasons.append(f"contradiction:{result.competency_id}")
        if result.outcome is EvaluationOutcome.INSUFFICIENT_EVIDENCE:
            review_reasons.append(f"insufficient_evidence:{result.competency_id}")

    weights: dict[UUID, int] = {}
    for item in data.competencies:
        raw_weight = item.get("weight")
        if not isinstance(raw_weight, int):
            raise ValueError("Evaluation competency weights must be integers")
        weights[UUID(str(item["id"]))] = raw_weight
    if sum(weights.values()) != 100:
        raise ValueError("Evaluation competency weights must total 100")
    weighted_score = None
    if not review_reasons and all(result.score is not None for result in output.competencies):
        weighted_score = round(
            sum(
                result.score * weights[result.competency_id] / 100
                for result in output.competencies
                if result.score is not None
            ),
            2,
        )
    return EvaluationValidation(
        requires_manual_review=bool(review_reasons),
        review_reasons=list(dict.fromkeys(review_reasons)),
        weighted_score=weighted_score,
    )
