from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.domain.candidates import (
    ApplicationStatus,
    InterviewPlanStatus,
    InterviewSessionStatus,
    InterviewTurnSpeaker,
)
from app.domain.evaluations import EvaluationRunStatus
from app.evaluations import FakeEvaluationProvider, InvalidFakeEvaluationProvider
from app.services.evaluations import EvaluationService


def _context() -> dict[str, Any]:
    organization_id = uuid4()
    application = SimpleNamespace(id=uuid4(), status=ApplicationStatus.INTERVIEW_COMPLETED)
    competency = SimpleNamespace(
        id=uuid4(),
        name="Resolução de problemas",
        weight=100,
        expected_evidence=["Contexto", "Ação", "Resultado"],
        anchors={"1": "Ausente", "3": "Suficiente", "5": "Forte"},
    )
    plan_id = uuid4()
    rubric_id = uuid4()
    session = SimpleNamespace(
        id=uuid4(),
        organization_id=organization_id,
        application_id=application.id,
        interview_plan_id=plan_id,
        status=InterviewSessionStatus.COMPLETED,
        covered_question_ids=["required-1"],
    )
    plan = SimpleNamespace(
        id=plan_id,
        rubric_version_id=rubric_id,
        status=InterviewPlanStatus.APPROVED,
        plan_json={
            "schema_version": "1.0",
            "prompt_version": "interview-planner.v1",
            "language": "pt-BR",
            "duration_seconds": 600,
            "questions": [
                {
                    "id": "required-1",
                    "competency_id": str(competency.id),
                    "text": "Descreva um problema que resolveu.",
                    "required": True,
                    "expected_evidence": ["Contexto", "Ação", "Resultado"],
                    "max_followups": 1,
                    "estimated_seconds": 120,
                }
            ],
            "coverage": [
                {"competency_id": str(competency.id), "question_ids": ["required-1"]}
            ],
        },
    )
    rubric = SimpleNamespace(id=rubric_id, competencies=[competency])
    turn = SimpleNamespace(
        id=uuid4(),
        speaker=InterviewTurnSpeaker.CANDIDATE,
        text="Analisei o fluxo, corrigi o gargalo e reduzi o tempo em 30%.",
        question_id="required-1",
        is_final=True,
    )
    return {
        "application": application,
        "session": session,
        "plan": plan,
        "rubric": rubric,
        "turn": turn,
    }


def _service(
    context: dict[str, Any], provider: Any, *, second_pass_enabled: bool = False
) -> tuple[EvaluationService, Any]:
    runs = SimpleNamespace(
        get_latest_for_session=AsyncMock(return_value=None),
        add=AsyncMock(
            side_effect=lambda **values: SimpleNamespace(id=uuid4(), **values)
        ),
    )
    service = EvaluationService(
        runs=cast(Any, runs),
        sessions=cast(Any, SimpleNamespace(get=AsyncMock(return_value=context["session"]))),
        turns=cast(
            Any, SimpleNamespace(list_final=AsyncMock(return_value=[context["turn"]]))
        ),
        plans=cast(Any, SimpleNamespace(get=AsyncMock(return_value=context["plan"]))),
        rubrics=cast(Any, SimpleNamespace(
            get_with_competencies=AsyncMock(return_value=context["rubric"])
        )),
        applications=cast(
            Any, SimpleNamespace(get=AsyncMock(return_value=context["application"]))
        ),
        audit=cast(Any, SimpleNamespace(record=AsyncMock())),
        provider=provider,
        second_pass_enabled=second_pass_enabled,
    )
    return service, runs


@pytest.mark.anyio
async def test_completed_interview_creates_ready_immutable_run() -> None:
    context = _context()
    service, runs = _service(context, FakeEvaluationProvider())

    run = await service.evaluate_completed(context["session"].id)

    assert run.status is EvaluationRunStatus.READY
    assert context["application"].status is ApplicationStatus.REVIEW_READY
    values = runs.add.await_args.kwargs
    assert values["attempts"] == 1
    assert values["validated_output"] is not None
    assert values["validation"]["weighted_score"] == 3.0
    assert values["error_code"] is None


@pytest.mark.anyio
async def test_invalid_provider_retries_once_and_queues_manual_review() -> None:
    context = _context()
    invalid = InvalidFakeEvaluationProvider()
    provider = SimpleNamespace(
        name=invalid.name,
        model=invalid.model,
        generate=AsyncMock(side_effect=invalid.generate),
    )
    service, runs = _service(context, provider)

    run = await service.evaluate_completed(context["session"].id)

    assert provider.generate.await_count == 2
    assert run.status is EvaluationRunStatus.MANUAL_REVIEW
    values = runs.add.await_args.kwargs
    assert values["attempts"] == 2
    assert values["validated_output"] is None
    assert values["error_code"] == "ValidationError"


@pytest.mark.anyio
async def test_existing_run_makes_evaluation_idempotent() -> None:
    context = _context()
    service, runs = _service(context, FakeEvaluationProvider())
    existing = SimpleNamespace(id=uuid4(), status=EvaluationRunStatus.READY)
    runs.get_latest_for_session.return_value = existing

    result = cast(Any, await service.evaluate_completed(context["session"].id))

    assert result is existing
    runs.add.assert_not_awaited()


@pytest.mark.anyio
async def test_in_progress_interview_cannot_be_evaluated() -> None:
    context = _context()
    context["session"].status = InterviewSessionStatus.IN_PROGRESS
    service, runs = _service(context, FakeEvaluationProvider())

    with pytest.raises(Exception, match="Only completed interviews"):
        await service.evaluate_completed(context["session"].id)

    runs.add.assert_not_awaited()


@pytest.mark.anyio
async def test_high_score_low_confidence_triggers_preserved_second_pass() -> None:
    class SecondaryProvider:
        name = "synthetic-secondary"
        model = "synthetic-secondary-1"

        def __init__(self) -> None:
            self.calls = 0

        async def generate(self, data: Any) -> dict[str, object]:
            self.calls += 1
            raw = await FakeEvaluationProvider().generate(data)
            competencies = raw["competencies"]
            assert isinstance(competencies, list) and isinstance(competencies[0], dict)
            competencies[0]["score"] = 4
            competencies[0]["confidence"] = 0.4 if self.calls == 1 else 0.9
            return raw

    context = _context()
    provider = SecondaryProvider()
    service, runs = _service(context, provider, second_pass_enabled=True)

    run = await service.evaluate_completed(context["session"].id)

    assert provider.calls == 2
    assert run.status is EvaluationRunStatus.MANUAL_REVIEW
    values = runs.add.await_args.kwargs
    assert values["validated_output"]["competencies"][0]["confidence"] == 0.4
    assert values["secondary_validated_output"]["competencies"][0]["confidence"] == 0.9
    assert values["secondary_error_code"] is None
