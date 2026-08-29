from uuid import uuid4

import pytest

from app.domain.candidates import Application, ApplicationStatus, transition_application


def _application(status: ApplicationStatus) -> Application:
    return Application(
        organization_id=uuid4(),
        candidate_id=uuid4(),
        vacancy_id=uuid4(),
        rubric_version_id=uuid4(),
        status=status,
    )


def test_application_follows_the_defined_state_machine() -> None:
    application = _application(ApplicationStatus.DRAFT)
    path = [
        ApplicationStatus.INVITED,
        ApplicationStatus.INTERVIEW_IN_PROGRESS,
        ApplicationStatus.INTERVIEW_COMPLETED,
        ApplicationStatus.REVIEW_READY,
        ApplicationStatus.REVIEWED,
        ApplicationStatus.ADVANCED,
    ]
    for target in path:
        assert transition_application(application, target) == target


def test_application_rejects_impossible_transition() -> None:
    application = _application(ApplicationStatus.DRAFT)
    with pytest.raises(ValueError, match="Invalid application transition"):
        transition_application(application, ApplicationStatus.ADVANCED)
