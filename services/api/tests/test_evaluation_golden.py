import json
from pathlib import Path
from typing import Any, cast
from uuid import UUID

import pytest

from app.evaluations import EvaluationInput, EvaluationOutput, validate_evaluation

COMPETENCY_ID = UUID("00000000-0000-0000-0000-000000000101")
RUBRIC_ID = UUID("00000000-0000-0000-0000-000000000102")
PLAN_ID = UUID("00000000-0000-0000-0000-000000000103")
TURN_ID = UUID("00000000-0000-0000-0000-000000000104")
GOLDEN_PATH = Path(__file__).parent / "golden" / "evaluation_cases.v1.json"


def _load_cases() -> list[dict[str, Any]]:
    document = cast(dict[str, Any], json.loads(GOLDEN_PATH.read_text(encoding="utf-8")))
    assert document["version"] == "evaluation-golden.v1"
    return cast(list[dict[str, Any]], document["cases"])


def _build(case: dict[str, Any]) -> tuple[EvaluationInput, EvaluationOutput]:
    text = str(case["turn_text"])
    evidence = []
    if case["quote"] is not None:
        evidence = [
            {
                "turn_id": TURN_ID,
                "start_offset": 0,
                "end_offset": len(text),
                "quote_snapshot": case["quote"],
            }
        ]
    data = EvaluationInput.model_validate(
        {
            "rubric_version_id": RUBRIC_ID,
            "interview_plan_id": PLAN_ID,
            "transcript_version": 1,
            "competencies": [
                {
                    "id": COMPETENCY_ID,
                    "name": "Resolução de problemas",
                    "weight": 100,
                    "expected_evidence": ["Ação", "Resultado"],
                    "question_ids": ["required-1"],
                }
            ],
            "turns": [
                {
                    "id": TURN_ID,
                    "speaker": "candidate",
                    "text": text,
                    "question_id": "required-1",
                    "is_final": True,
                }
            ],
            "covered_question_ids": ["required-1"] if case["covered"] else [],
        }
    )
    output = EvaluationOutput.model_validate(
        {
            "schema_version": "1.0",
            "prompt_version": "competency-evaluator.v1",
            "rubric_version_id": RUBRIC_ID,
            "interview_plan_id": PLAN_ID,
            "transcript_version": 1,
            "competencies": [
                {
                    "competency_id": COMPETENCY_ID,
                    "outcome": case["outcome"],
                    "score": case["score"],
                    "confidence": case["confidence"],
                    "evidence": evidence,
                    "missing_evidence": (
                        ["Ação e resultado verificável"]
                        if case["outcome"] == "insufficient_evidence"
                        else []
                    ),
                    "contradictions": case["contradictions"],
                    "rationale": "Referência humana sintética versionada.",
                }
            ],
        }
    )
    return data, output


@pytest.mark.parametrize("case", _load_cases(), ids=lambda case: str(case["name"]))
def test_evaluation_golden_policy(case: dict[str, Any]) -> None:
    data, output = _build(case)

    if case["expected"] == "invalid":
        with pytest.raises(ValueError, match="does not match"):
            validate_evaluation(output, data)
        return

    validation = validate_evaluation(output, data)
    if case["expected"] == "manual_review":
        assert validation.requires_manual_review is True
        assert validation.weighted_score is None
    else:
        assert validation.requires_manual_review is False
        assert validation.weighted_score == case["score"]
