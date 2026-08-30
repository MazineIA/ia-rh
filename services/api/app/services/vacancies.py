from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from fastapi import HTTPException, status

from app.authorization import ActorContext
from app.domain.organizations import MembershipRole
from app.domain.vacancies import RubricStatus, RubricVersion, Vacancy, VacancyStatus
from app.repositories.audit import AuditRepository
from app.repositories.vacancies import RubricRepository, VacancyRepository


class VacancyService:
    def __init__(
        self,
        vacancies: VacancyRepository,
        rubrics: RubricRepository,
        audit: AuditRepository,
        actor: ActorContext,
    ) -> None:
        self._vacancies = vacancies
        self._rubrics = rubrics
        self._audit = audit
        self._actor = actor

    def _require_editor(self) -> None:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)

    async def create_vacancy(self, *, title: str, description: str, language: str) -> Vacancy:
        self._require_editor()
        vacancy = await self._vacancies.add(
            title=title.strip(),
            description=description.strip(),
            language=normalize_language(language),
        )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="vacancy.created",
            target_type="vacancy",
            target_id=vacancy.id,
        )
        return vacancy

    async def create_rubric(
        self, *, vacancy_id: UUID, competencies: list[dict[str, object]]
    ) -> RubricVersion:
        self._require_editor()
        vacancy = await self._vacancies.get(vacancy_id)
        if vacancy is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vacancy not found")
        if not 1 <= len(competencies) <= 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A rubric must contain between one and five competencies",
            )
        if sum(cast(int, item["weight"]) for item in competencies) != 100:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Competency weights must total 100",
            )
        names = [str(item["name"]).strip().casefold() for item in competencies]
        if len(names) != len(set(names)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Competency names must be unique",
            )
        if any(
            not str(item["question"]).strip()
            or not all(value.strip() for value in cast(list[str], item["expected_evidence"]))
            or not {"1", "3", "5"}.issubset(cast(dict[str, str], item["anchors"]))
            for item in competencies
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Each competency requires a question, evidence, and anchors 1, 3, and 5",
            )

        rubric = await self._rubrics.add(
            vacancy_id=vacancy_id,
            version=await self._rubrics.next_version(vacancy_id),
        )
        for item in competencies:
            await self._rubrics.add_competency(
                rubric_version_id=rubric.id,
                name=str(item["name"]).strip(),
                weight=cast(int, item["weight"]),
                question=str(item["question"]).strip(),
                expected_evidence=cast(list[str], item["expected_evidence"]),
                anchors=cast(dict[str, str], item["anchors"]),
            )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="rubric.created",
            target_type="rubric_version",
            target_id=rubric.id,
        )
        return rubric

    async def publish_rubric(self, rubric_id: UUID, vacancy_id: UUID) -> RubricVersion:
        self._require_editor()
        rubric = await self._rubrics.get_with_competencies(rubric_id)
        if rubric is None or rubric.vacancy_id != vacancy_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rubric not found")
        if rubric.status == RubricStatus.PUBLISHED:
            return rubric
        if not rubric.competencies or any(
            not competency.question.strip() or not competency.expected_evidence
            for competency in rubric.competencies
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Every competency requires a question and expected evidence",
            )
        rubric.snapshot = {
            "version": rubric.version,
            "competencies": [
                {
                    "id": str(item.id),
                    "name": item.name,
                    "weight": item.weight,
                    "question": item.question,
                    "expected_evidence": item.expected_evidence,
                    "anchors": item.anchors,
                }
                for item in sorted(rubric.competencies, key=lambda value: value.name)
            ],
        }
        rubric.status = RubricStatus.PUBLISHED
        rubric.published_at = datetime.now(UTC)
        vacancy = await self._vacancies.get(rubric.vacancy_id)
        if vacancy is not None:
            vacancy.status = VacancyStatus.PUBLISHED
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="rubric.published",
            target_type="rubric_version",
            target_id=rubric.id,
        )
        return rubric


def normalize_language(language: str) -> str:
    aliases = {
        "pt": "pt-BR",
        "pt-br": "pt-BR",
        "en": "en-US",
        "en-us": "en-US",
    }
    try:
        return aliases[language.strip().casefold()]
    except KeyError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Supported vacancy languages are pt-BR and en-US",
        ) from error
