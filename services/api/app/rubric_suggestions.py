from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings


class SuggestedCompetency(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    weight: int = Field(ge=1, le=100)
    question: str = Field(min_length=1, max_length=2_000)
    expected_evidence: list[str] = Field(min_length=1, max_length=10)
    anchors: dict[str, str]


class RubricSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(pattern=r"^1\.0$")
    prompt_version: str = Field(pattern=r"^rubric-generator\.v1$")
    language: str = Field(pattern=r"^(pt-BR|en-US)$")
    competencies: list[SuggestedCompetency] = Field(min_length=1, max_length=5)


class RubricSuggestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    language: str


class RubricSuggestionProvider(Protocol):
    name: str
    model: str

    async def generate(self, data: RubricSuggestionInput) -> dict[str, object]: ...


class FakeRubricSuggestionProvider:
    name = "fake"
    model = "deterministic-rubric-1"

    async def generate(self, data: RubricSuggestionInput) -> dict[str, object]:
        portuguese = data.language == "pt-BR"
        return {
            "schema_version": "1.0",
            "prompt_version": "rubric-generator.v1",
            "language": data.language,
            "competencies": [
                {
                    "name": "Resolução de problemas" if portuguese else "Problem solving",
                    "weight": 100,
                    "question": (
                        "Descreva um problema difícil que você resolveu."
                        if portuguese
                        else "Describe a difficult problem you solved."
                    ),
                    "expected_evidence": (
                        ["Contexto", "Ação", "Resultado"]
                        if portuguese
                        else ["Context", "Action", "Result"]
                    ),
                    "anchors": {
                        "1": "Evidência ausente" if portuguese else "Missing evidence",
                        "3": "Evidência suficiente" if portuguese else "Sufficient evidence",
                        "5": "Evidência forte" if portuguese else "Strong evidence",
                    },
                }
            ],
        }


class UnconfiguredRubricSuggestionProvider:
    name = "unconfigured"
    model = "unconfigured"

    async def generate(self, data: RubricSuggestionInput) -> dict[str, object]:
        del data
        raise RuntimeError("Rubric suggestion provider is not configured")


class InvalidFakeRubricSuggestionProvider:
    name = "fake-invalid"
    model = "invalid-output-1"

    async def generate(self, data: RubricSuggestionInput) -> dict[str, object]:
        del data
        return {"unexpected": "invalid synthetic output"}


def build_rubric_suggestion_provider(settings: Settings) -> RubricSuggestionProvider:
    if settings.rubric_suggestion_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError("The fake rubric suggestion provider is forbidden in production")
        return FakeRubricSuggestionProvider()
    if settings.rubric_suggestion_provider == "fake_invalid":
        if settings.environment != "test":
            raise RuntimeError("The invalid fake provider is restricted to tests")
        return InvalidFakeRubricSuggestionProvider()
    return UnconfiguredRubricSuggestionProvider()


def validate_rubric_suggestion(suggestion: RubricSuggestion) -> None:
    if sum(item.weight for item in suggestion.competencies) != 100:
        raise ValueError("Competency weights must total 100")
    names = [item.name.strip().casefold() for item in suggestion.competencies]
    if len(names) != len(set(names)):
        raise ValueError("Competency names must be unique")
    if any(
        not {"1", "3", "5"}.issubset(item.anchors)
        or not all(item.anchors[key].strip() for key in ("1", "3", "5"))
        for item in suggestion.competencies
    ):
        raise ValueError("Each competency requires anchors 1, 3, and 5")
