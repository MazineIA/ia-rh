from dataclasses import dataclass
from enum import StrEnum

from voice_agent.providers import FollowupRequest, LanguageModelProvider


class InterviewerState(StrEnum):
    READY = "ready"
    WAITING_ANSWER = "waiting_answer"
    CLOSING = "closing"
    COMPLETED = "completed"


class InterviewerActionType(StrEnum):
    ASK_REQUIRED = "ask_required"
    ASK_FOLLOWUP = "ask_followup"
    REPEAT = "repeat"
    CLOSE = "close"


@dataclass(frozen=True)
class PlannedQuestion:
    id: str
    text: str
    expected_evidence: tuple[str, ...]
    max_followups: int
    estimated_seconds: int


@dataclass(frozen=True)
class InterviewerAction:
    type: InterviewerActionType
    text: str
    question_id: str | None


@dataclass(frozen=True)
class InterviewerCheckpoint:
    state: InterviewerState
    current_question_index: int
    followups_used: int
    asked_question_ids: tuple[str, ...]


class InterviewOrchestrator:
    def __init__(
        self,
        questions: tuple[PlannedQuestion, ...],
        llm: LanguageModelProvider,
        *,
        duration_seconds: int,
        closing_reserve_seconds: int = 120,
    ) -> None:
        if not questions:
            raise ValueError("Interview plan requires at least one question")
        if duration_seconds < 600 or closing_reserve_seconds < 30:
            raise ValueError("Interview time budget is invalid")
        self._questions = questions
        self._llm = llm
        self._duration_seconds = duration_seconds
        self._closing_reserve_seconds = closing_reserve_seconds
        self._state = InterviewerState.READY
        self._current_question_index = 0
        self._followups_used = 0
        self._asked_question_ids: list[str] = []

    def start(self) -> InterviewerAction:
        if self._state is not InterviewerState.READY:
            raise ValueError("Interview has already started")
        return self._ask_required()

    def repeat_current(self) -> InterviewerAction:
        if self._state is not InterviewerState.WAITING_ANSWER:
            raise ValueError("There is no active question to repeat")
        question = self._questions[self._current_question_index]
        return InterviewerAction(InterviewerActionType.REPEAT, question.text, question.id)

    async def receive_final_transcript(
        self, transcript: str, *, elapsed_seconds: int
    ) -> InterviewerAction:
        if self._state is not InterviewerState.WAITING_ANSWER:
            raise ValueError("A final transcript is not expected in the current state")
        if elapsed_seconds >= self._duration_seconds - self._closing_reserve_seconds:
            return self._close()
        question = self._questions[self._current_question_index]
        decision = await self._llm.decide_followup(
            FollowupRequest(
                question_id=question.id,
                mandatory_question=question.text,
                expected_evidence=question.expected_evidence,
                candidate_transcript=transcript,
            )
        )
        if (
            decision.needs_followup
            and decision.followup_text
            and self._followups_used < question.max_followups
        ):
            self._followups_used += 1
            return InterviewerAction(
                InterviewerActionType.ASK_FOLLOWUP,
                decision.followup_text[:500],
                question.id,
            )
        self._current_question_index += 1
        self._followups_used = 0
        if self._current_question_index >= len(self._questions):
            return self._close()
        return self._ask_required()

    def complete_closing(self) -> None:
        if self._state is not InterviewerState.CLOSING:
            raise ValueError("Interview is not closing")
        self._state = InterviewerState.COMPLETED

    def checkpoint(self) -> InterviewerCheckpoint:
        return InterviewerCheckpoint(
            state=self._state,
            current_question_index=self._current_question_index,
            followups_used=self._followups_used,
            asked_question_ids=tuple(self._asked_question_ids),
        )

    def _ask_required(self) -> InterviewerAction:
        question = self._questions[self._current_question_index]
        if question.id not in self._asked_question_ids:
            self._asked_question_ids.append(question.id)
        self._state = InterviewerState.WAITING_ANSWER
        return InterviewerAction(InterviewerActionType.ASK_REQUIRED, question.text, question.id)

    def _close(self) -> InterviewerAction:
        self._state = InterviewerState.CLOSING
        return InterviewerAction(
            InterviewerActionType.CLOSE,
            "Obrigado pela participação. A equipe responsável informará os próximos passos.",
            None,
        )
