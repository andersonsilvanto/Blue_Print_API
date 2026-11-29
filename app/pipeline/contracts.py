from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


class SandboxConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["static_only", "docker_isolated"] = "static_only"
    network_disabled: bool = True
    timeout_seconds: int = Field(default=30, gt=0, le=300)
    memory_limit: str = "256m"
    cpu_limit: str = "0.5"
    image: str = "python:3.12-slim"


class CheckFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(min_length=1)
    file_path: str
    severity: Literal["info", "warning", "error"]
    message: str = Field(min_length=1)
    line: int | None = Field(default=None, gt=0)


class QAReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    execution_mode: str
    checks_executed: list[str] = Field(default_factory=list)
    findings: list[CheckFinding] = Field(default_factory=list)
    summary: str


class DocumentationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_type: Literal["technical_4a", "final_4b"]
    target_file: str = Field(min_length=1)
    content_markdown: str = Field(min_length=1)
    evidence_sources: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    requires_human_approval: bool = True


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    reviewer: str = Field(min_length=1, max_length=128)
    notes: str = ""

    @field_validator("reviewer")
    @classmethod
    def normalize_reviewer(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Reviewer must not be empty.")
        return normalized


class PipelineRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_spec: TaskSpec
    gate1_alias: str = Field(default="raciocinio", min_length=1)
    gate2_alias: str = Field(default="rapido", min_length=1)
    sandbox_config: SandboxConfig = Field(default_factory=SandboxConfig)


class PipelineRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    state: TaskState
    project_spec: ProjectSpec | None = None
    diffs: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
    qa_report: QAReport | None = None
    documentation_proposals: list[DocumentationProposal] = Field(
        default_factory=list
    )
    documentation_diffs: list[str] = Field(default_factory=list)
    documentation_status: Literal[
        "not_started",
        "pending_human_approval",
        "approved",
        "rejected",
    ] = "not_started"


class PipelineApprovalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    state: TaskState
    documentation_status: Literal["approved", "rejected"]
