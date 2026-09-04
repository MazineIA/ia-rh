from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.evaluations import (
    EvaluationInput,
    EvaluationOutcome,
    EvaluationOutput,
    FakeEvaluationProvider,
    build_evaluation_provider,
    validate_evaluation,
)


def _fixture() -> tuple[EvaluationInput, dict[str, object]]:
    competency_id = uuid4()
    rubric_id = uuid4()
    plan_id = uuid4()
    turn_id = uuid4()
    text = "Eu reduzi o tempo de processamento em 30% após revisar o fluxo."
    data = EvaluationInput.model_validate(
        {
            "rubric_version_id": rubric_id,
            "interview_plan_id": plan_id,
            "transcript_version": 1,
            "competencies": [
                {
                    "id": competency_id,
                    "question_ids": ["required-1"],
                    "name": "Resolução de problemas",
                    "weight": 100,
                }
            ],
            "turns": [
                {
                    "id": turn_id,
                    "speaker": "candidate",
                    "text": text,
                    "question_id": "required-1",
                    "is_final": True,
                }
            ],
            "covered_question_ids": ["required-1"],
        }
    )
    output: dict[str, object] = {
        "schema_version": "1.0",
        "prompt_version": "competency-evaluator.v1",
        "rubric_version_id": rubric_id,
        "interview_plan_id": plan_id,
        "transcript_version": 1,
        "competencies": [
            {
                "competency_id": competency_id,
                "outcome": "scored",
                "score": 4,
                "confidence": 0.9,
                "evidence": [
                    {
                        "turn_id": turn_id,
                        "start_offset": 0,
                        "end_offset": len(text),
                        "quote_snapshot": text,
                    }
                ],
                "missing_evidence": [],
                "contradictions": [],
                "rationale": "A resposta descreve ação e resultado mensurável.",
            }
        ],
    }
    return data, output


def _first_competency(output: dict[str, object]) -> dict[str, object]:
    competencies = output["competencies"]
    assert isinstance(competencies, list)
    competency = competencies[0]
    assert isinstance(competency, dict)
    return competency


def test_valid_literal_evidence_allows_scored_result() -> None:
    data, raw = _fixture()
    validation = validate_evaluation(EvaluationOutput.model_validate(raw), data)

    assert validation.requires_manual_review is False


def test_punctuation_and_spacing_normalization_is_allowed() -> None:
    data, raw = _fixture()
    citation = _first_competency(raw)["evidence"]
    assert isinstance(citation, list) and isinstance(citation[0], dict)
    citation[0]["quote_snapshot"] = (
        "eu reduzi o tempo de processamento em 30 após revisar o fluxo"
    )

    validation = validate_evaluation(EvaluationOutput.model_validate(raw), data)

    assert validation.requires_manual_review is False


def test_score_without_evidence_is_rejected_by_closed_schema() -> None:
    _, raw = _fixture()
    _first_competency(raw)["evidence"] = []

    with pytest.raises(ValidationError, match="requires a score and evidence"):
        EvaluationOutput.model_validate(raw)


def test_tampered_quote_is_rejected() -> None:
    data, raw = _fixture()
    citation = _first_competency(raw)["evidence"]
    assert isinstance(citation, list) and isinstance(citation[0], dict)
    citation[0]["quote_snapshot"] = "Inventei um resultado que não está na fala."

    with pytest.raises(ValueError, match="does not match"):
        validate_evaluation(EvaluationOutput.model_validate(raw), data)


def test_non_final_or_agent_turn_cannot_be_evidence() -> None:
    data, raw = _fixture()
    altered = data.model_copy(deep=True)
    altered.turns[0].is_final = False

    with pytest.raises(ValueError, match="final candidate turn"):
        validate_evaluation(EvaluationOutput.model_validate(raw), altered)


def test_uncovered_competency_cannot_receive_score() -> None:
    data, raw = _fixture()
    data.covered_question_ids = []

    with pytest.raises(ValueError, match="uncovered competency"):
        validate_evaluation(EvaluationOutput.model_validate(raw), data)


def test_insufficient_evidence_has_no_implicit_zero_and_requires_review() -> None:
    data, raw = _fixture()
    data.covered_question_ids = []
    competency = _first_competency(raw)
    competency.update(
        {
            "outcome": "insufficient_evidence",
            "score": None,
            "confidence": 0.1,
            "evidence": [],
            "missing_evidence": ["Resultado verificável"],
            "rationale": "A pergunta obrigatória não foi coberta.",
        }
    )

    output = EvaluationOutput.model_validate(raw)
    validation = validate_evaluation(output, data)

    assert output.competencies[0].outcome is EvaluationOutcome.INSUFFICIENT_EVIDENCE
    assert output.competencies[0].score is None
    assert validation.requires_manual_review is True
    assert any(reason.startswith("uncovered_competency:") for reason in validation.review_reasons)


def test_high_score_low_confidence_and_contradiction_require_review() -> None:
    data, raw = _fixture()
    competency = _first_competency(raw)
    competency["confidence"] = 0.4
    competency["contradictions"] = ["O resultado relatado variou entre dois turnos."]

    validation = validate_evaluation(EvaluationOutput.model_validate(raw), data)

    assert validation.requires_manual_review is True
    assert len(validation.review_reasons) == 2


def test_different_rubric_or_duplicate_competency_is_rejected() -> None:
    data, raw = _fixture()
    other = deepcopy(raw)
    other["rubric_version_id"] = uuid4()
    with pytest.raises(ValueError, match="different rubric"):
        validate_evaluation(EvaluationOutput.model_validate(other), data)

    competency = deepcopy(_first_competency(raw))
    competencies = raw["competencies"]
    assert isinstance(competencies, list)
    competencies.append(competency)
    with pytest.raises(ValueError, match="unique"):
        validate_evaluation(EvaluationOutput.model_validate(raw), data)


def test_unknown_competency_is_rejected() -> None:
    data, raw = _fixture()
    _first_competency(raw)["competency_id"] = UUID("00000000-0000-0000-0000-000000000001")

    with pytest.raises(ValueError, match="Every rubric competency"):
        validate_evaluation(EvaluationOutput.model_validate(raw), data)


@pytest.mark.anyio
async def test_fake_provider_generates_only_valid_synthetic_evidence() -> None:
    data, _ = _fixture()
    provider = FakeEvaluationProvider()

    output = EvaluationOutput.model_validate(await provider.generate(data))
    validation = validate_evaluation(output, data)

    assert output.competencies[0].score == 3
    assert validation.requires_manual_review is False


@pytest.mark.anyio
async def test_fake_provider_marks_missing_coverage_as_insufficient() -> None:
    data, _ = _fixture()
    data.covered_question_ids = []

    output = EvaluationOutput.model_validate(await FakeEvaluationProvider().generate(data))
    validation = validate_evaluation(output, data)

    assert output.competencies[0].score is None
    assert validation.requires_manual_review is True


def test_fake_provider_is_forbidden_in_production() -> None:
    with pytest.raises(RuntimeError, match="forbidden in production"):
        build_evaluation_provider(Settings(environment="production"))
