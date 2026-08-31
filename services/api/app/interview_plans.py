from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings


class PlannedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    competency_id: UUID
    text: str = Field(min_length=1, max_length=2_000)
    required: bool
    expected_evidence: list[str] = Field(min_length=1, max_length=10)
    max_followups: int = Field(ge=0, le=2)
    estimated_seconds: int = Field(ge=30, le=300)


class CompetencyCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    competency_id: UUID
    question_ids: list[str] = Field(min_length=1, max_length=5)


class InterviewPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(pattern=r"^1\.0$")
    prompt_version: str = Field(pattern=r"^interview-planner\.v1$")
    language: str = Field(pattern=r"^(pt-BR|en-US)$")
    duration_seconds: int = Field(ge=600, le=1_200)
    questions: list[PlannedQuestion] = Field(min_length=1, max_length=15)
    coverage: list[CompetencyCoverage] = Field(min_length=1, max_length=5)


class PlanningInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: str
    duration_seconds: int
    competencies: list[dict[str, object]]
    profile_data: dict[str, object]


class InterviewPlanProvider(Protocol):
    name: str
    model: str

    async def generate(self, planning_input: PlanningInput) -> dict[str, object]: ...


class FakeInterviewPlanProvider:
    """Deterministic provider restricted to synthetic tests and development."""

    name = "fake"
    model = "deterministic-plan-1"

    async def generate(self, planning_input: PlanningInput) -> dict[str, object]:
        questions: list[dict[str, object]] = []
        coverage: list[dict[str, object]] = []
        for index, competency in enumerate(planning_input.competencies, start=1):
            question_id = f"required-{index}"
            questions.append(
                {
                    "id": question_id,
                    "competency_id": competency["id"],
                    "text": competency["question"],
                    "required": True,
                    "expected_evidence": competency["expected_evidence"],
                    "max_followups": 1,
                    "estimated_seconds": 120,
                }
            )
            coverage.append({"competency_id": competency["id"], "question_ids": [question_id]})
        return {
            "schema_version": "1.0",
            "prompt_version": "interview-planner.v1",
            "language": planning_input.language,
            "duration_seconds": planning_input.duration_seconds,
            "questions": questions,
            "coverage": coverage,
        }


class UnconfiguredInterviewPlanProvider:
    name = "unconfigured"
    model = "unconfigured"

    async def generate(self, planning_input: PlanningInput) -> dict[str, object]:
        del planning_input
        raise RuntimeError("Interview plan provider is not configured")


class InvalidFakeInterviewPlanProvider:
    name = "fake-invalid"
    model = "invalid-output-1"

    async def generate(self, planning_input: PlanningInput) -> dict[str, object]:
        del planning_input
        return {"unexpected": "invalid synthetic output"}


def build_interview_plan_provider(settings: Settings) -> InterviewPlanProvider:
    if settings.interview_plan_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError("The fake interview plan provider is forbidden in production")
        return FakeInterviewPlanProvider()
    if settings.interview_plan_provider == "fake_invalid":
        if settings.environment != "test":
            raise RuntimeError("The invalid fake provider is restricted to tests")
        return InvalidFakeInterviewPlanProvider()
    return UnconfiguredInterviewPlanProvider()


def validate_plan(plan: InterviewPlan, competencies: list[dict[str, object]]) -> None:
    competency_by_id = {UUID(str(item["id"])): item for item in competencies}
    question_by_id = {item.id: item for item in plan.questions}
    if len(question_by_id) != len(plan.questions):
        raise ValueError("Question identifiers must be unique")
    coverage_by_id = {item.competency_id: item for item in plan.coverage}
    if set(coverage_by_id) != set(competency_by_id):
        raise ValueError("Every rubric competency must have coverage")
    for competency_id, competency in competency_by_id.items():
        coverage = coverage_by_id[competency_id]
        questions = [question_by_id.get(question_id) for question_id in coverage.question_ids]
        if any(question is None for question in questions):
            raise ValueError("Coverage references an unknown question")
        required = [
            question for question in questions if question is not None and question.required
        ]
        if not required or not any(
            question.text.strip() == str(competency["question"]).strip() for question in required
        ):
            raise ValueError("The mandatory rubric question must be preserved")
    estimated = sum(
        question.estimated_seconds + question.max_followups * 60 for question in plan.questions
    )
    if estimated > plan.duration_seconds - 120:
        raise ValueError("Question budget exceeds interview duration")
