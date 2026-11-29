from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models_config import DataClass, Tier

SafeIdentifier = Annotated[
    str,
    Field(pattern=r"^[A-Za-z0-9_.:/-]{1,256}$"),
]


class TaskState(StrEnum):
    PENDENTE = "PENDENTE"
    PLANEJADA = "PLANEJADA"
    EM_EXECUCAO = "EM_EXECUCAO"
    EM_VALIDACAO = "EM_VALIDACAO"
    APROVADA = "APROVADA"
    BLOQUEADA_POR_COTA = "BLOQUEADA_POR_COTA"
    FALHA_REQUER_CORRECAO = "FALHA_REQUER_CORRECAO"
    AGUARDANDO_APROVACAO_HUMANA = "AGUARDANDO_APROVACAO_HUMANA"
    REPROVADA = "REPROVADA"


class TaskSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    objective: str = Field(min_length=1)
    allowed_files: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    related_docs: list[str] = Field(default_factory=list)
    data_class: DataClass = "internal"
    min_tier: Tier = "T2"
    max_attempts: int = Field(default=3, gt=0)


class FunctionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    technical_objective: str = Field(min_length=1)
    files_involved: list[str] = Field(default_factory=list)
    input_contracts: list[str] = Field(default_factory=list)
    output_contracts: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list, min_length=1)
    risks: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_acceptance_criteria(self) -> "FunctionSpec":
        if not self.acceptance_criteria:
            raise ValueError("FunctionSpec requires testable acceptance criteria.")
        return self


class ProjectSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    technical_objective: str = Field(min_length=1)
    files_involved: list[str] = Field(default_factory=list)
    input_contracts: list[str] = Field(default_factory=list)
    output_contracts: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list, min_length=1)
    risks: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    functions: list[FunctionSpec] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_acceptance_criteria(self) -> "ProjectSpec":
        if not self.acceptance_criteria:
            raise ValueError("ProjectSpec requires testable acceptance criteria.")
        return self


class TransitionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    from_state: TaskState
    to_state: TaskState
    agent: SafeIdentifier
    model: SafeIdentifier | None = None
    reason: SafeIdentifier
    evidence: list[SafeIdentifier] = Field(min_length=1)


class RunState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    task_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    state: TaskState = TaskState.PENDENTE
    history: list[TransitionEvent] = Field(default_factory=list)
    attempts_consumed: int = Field(default=0, ge=0)
    checkpoint: SafeIdentifier | None = None


class SchemaDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt: int = Field(gt=0)
    code: Literal["invalid_json", "invalid_project_spec"]
    fields: list[str] = Field(default_factory=list)


class FileChangeProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(min_length=1)
    action: Literal["create", "modify"]
    content: str
    rationale: str = Field(min_length=1)


class CodeProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1)
    changes: list[FileChangeProposal] = Field(default_factory=list)
    test_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_changes(self) -> "CodeProposal":
        if not self.changes:
            raise ValueError("CodeProposal must include at least one file change.")
        return self


class PipelineRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_spec: TaskSpec
    gate1_alias: str = Field(default="raciocinio", min_length=1)
    gate2_alias: str = Field(default="rapido", min_length=1)


class PipelineRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    state: TaskState
    project_spec: ProjectSpec | None = None
    diffs: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
