from typing import cast
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError

from app.authorization import ActorContext
from app.domain.candidates import (
    ApplicationStatus,
    InterviewPlanStatus,
    InterviewSessionStatus,
    transition_application,
)
from app.domain.evaluations import EvaluationRun, EvaluationRunStatus
from app.domain.organizations import MembershipRole
from app.evaluations import (
    EvaluationInput,
    EvaluationOutput,
    EvaluationProvider,
    TranscriptTurn,
    validate_evaluation,
)
from app.interview_plans import InterviewPlan
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository
from app.repositories.evaluations import EvaluationRunRepository
from app.repositories.interview_plans import InterviewPlanRepository
from app.repositories.interview_sessions import InterviewSessionRepository
from app.repositories.interview_turns import InterviewTurnRepository
from app.repositories.vacancies import RubricRepository


class EvaluationService:
    def __init__(
        self,
        runs: EvaluationRunRepository,
        sessions: InterviewSessionRepository,
        turns: InterviewTurnRepository,
        plans: InterviewPlanRepository,
        rubrics: RubricRepository,
        applications: ApplicationRepository,
        audit: AuditRepository,
        provider: EvaluationProvider,
        second_pass_enabled: bool = False,
    ) -> None:
        self._runs = runs
        self._sessions = sessions
        self._turns = turns
        self._plans = plans
        self._rubrics = rubrics
        self._applications = applications
        self._audit = audit
        self._provider = provider
        self._second_pass_enabled = second_pass_enabled

    async def evaluate_completed(self, interview_session_id: UUID) -> EvaluationRun:
        existing = await self._runs.get_latest_for_session(interview_session_id)
        if existing is not None:
            return existing

        interview_session = await self._sessions.get(interview_session_id, for_update=True)
        if interview_session is None:
            raise HTTPException(status_code=404, detail="Interview session not found")
        if interview_session.status is not InterviewSessionStatus.COMPLETED:
            raise HTTPException(
                status_code=409, detail="Only completed interviews can be evaluated"
            )

        plan_run = await self._plans.get(interview_session.interview_plan_id)
        if plan_run is None or plan_run.status is not InterviewPlanStatus.APPROVED:
            raise HTTPException(status_code=409, detail="Approved interview plan is unavailable")
        rubric = await self._rubrics.get_with_competencies(plan_run.rubric_version_id)
        if rubric is None or rubric.id != plan_run.rubric_version_id:
            raise HTTPException(status_code=409, detail="Frozen evaluation rubric is unavailable")
        application = await self._applications.get(interview_session.application_id)
        if application is None:
            raise HTTPException(status_code=409, detail="Interview application is unavailable")

        try:
            plan = InterviewPlan.model_validate(plan_run.plan_json)
        except ValidationError as error:
            raise HTTPException(
                status_code=409, detail="Frozen interview plan is invalid"
            ) from error
        question_ids_by_competency = {
            coverage.competency_id: coverage.question_ids for coverage in plan.coverage
        }
        competencies = [
            {
                "id": competency.id,
                "name": competency.name,
                "weight": competency.weight,
                "expected_evidence": competency.expected_evidence,
                "anchors": competency.anchors,
                "question_ids": question_ids_by_competency.get(competency.id, []),
            }
            for competency in rubric.competencies
        ]
        persisted_turns = await self._turns.list_final(interview_session.id)
        evaluation_input = EvaluationInput(
            rubric_version_id=rubric.id,
            interview_plan_id=plan_run.id,
            transcript_version=1,
            competencies=competencies,
            turns=[
                TranscriptTurn(
                    id=turn.id,
                    speaker=turn.speaker.value,
                    text=turn.text,
                    question_id=turn.question_id,
                    is_final=turn.is_final,
                )
                for turn in persisted_turns
            ],
            covered_question_ids=interview_session.covered_question_ids,
        )

        output: EvaluationOutput | None = None
        validation_json: dict[str, object] | None = None
        raw_output: dict[str, object] | None = None
        error_code: str | None = None
        attempts = 0
        for attempt_number in range(1, 3):
            attempts = attempt_number
            try:
                raw_output = await self._provider.generate(evaluation_input)
                output = EvaluationOutput.model_validate(raw_output)
                validation = validate_evaluation(output, evaluation_input)
                validation_json = validation.model_dump(mode="json")
                break
            except (RuntimeError, ValidationError, ValueError) as error:
                error_code = type(error).__name__

        secondary_raw_output: dict[str, object] | None = None
        secondary_output: EvaluationOutput | None = None
        secondary_validation_json: dict[str, object] | None = None
        secondary_error_code: str | None = None
        raw_review_reasons = (
            validation_json.get("review_reasons") if validation_json is not None else None
        )
        review_reasons = raw_review_reasons if isinstance(raw_review_reasons, list) else []
        needs_second_pass = any(
            str(reason).startswith("high_score_low_confidence:")
            for reason in review_reasons
        )
        if self._second_pass_enabled and needs_second_pass:
            try:
                secondary_raw_output = await self._provider.generate(evaluation_input)
                secondary_output = EvaluationOutput.model_validate(secondary_raw_output)
                secondary_validation = validate_evaluation(secondary_output, evaluation_input)
                secondary_validation_json = secondary_validation.model_dump(mode="json")
            except (RuntimeError, ValidationError, ValueError) as error:
                secondary_error_code = type(error).__name__

        status = (
            EvaluationRunStatus.READY
            if output is not None
            and validation_json is not None
            and not validation_json["requires_manual_review"]
            else EvaluationRunStatus.MANUAL_REVIEW
        )
        run = await self._runs.add(
            application_id=application.id,
            interview_session_id=interview_session.id,
            rubric_version_id=rubric.id,
            interview_plan_id=plan_run.id,
            transcript_version=1,
            status=status,
            attempts=attempts,
            provider=self._provider.name,
            model=self._provider.model,
            model_config={
                "temperature": 0,
                "second_pass_enabled": self._second_pass_enabled,
            },
            raw_output=(
                cast(dict[str, object], jsonable_encoder(raw_output)) if raw_output else None
            ),
            validated_output=output.model_dump(mode="json") if output else None,
            validation=validation_json,
            secondary_raw_output=(
                cast(dict[str, object], jsonable_encoder(secondary_raw_output))
                if secondary_raw_output
                else None
            ),
            secondary_validated_output=(
                secondary_output.model_dump(mode="json") if secondary_output else None
            ),
            secondary_validation=secondary_validation_json,
            secondary_error_code=secondary_error_code,
            error_code=error_code if output is None else None,
        )
        if application.status is ApplicationStatus.INTERVIEW_COMPLETED:
            transition_application(application, ApplicationStatus.REVIEW_READY)
        elif application.status is not ApplicationStatus.REVIEW_READY:
            raise HTTPException(status_code=409, detail="Application cannot enter review")
        await self._audit.record(
            actor_user_id=None,
            action=f"evaluation.{run.status.value}",
            target_type="evaluation_run",
            target_id=run.id,
        )
        return run


class EvaluationReviewService:
    def __init__(
        self,
        runs: EvaluationRunRepository,
        applications: ApplicationRepository,
        actor: ActorContext,
    ) -> None:
        self._runs = runs
        self._applications = applications
        self._actor = actor

    async def get_latest(self, application_id: UUID) -> EvaluationRun:
        self._actor.require_role(
            MembershipRole.OWNER,
            MembershipRole.RECRUITER,
            MembershipRole.REVIEWER,
        )
        application = await self._applications.get(application_id)
        if application is None:
            raise HTTPException(status_code=404, detail="Application not found")
        run = await self._runs.get_latest_for_application(application.id)
        if run is None:
            raise HTTPException(status_code=404, detail="Evaluation not found")
        return run
