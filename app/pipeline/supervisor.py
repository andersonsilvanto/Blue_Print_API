import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from app.models_config import ModelsConfig
from app.pipeline.contracts import (
    PipelineRunResponse,
    RunState,
    TaskSpec,
    TaskState,
    TransitionEvent,
)
from app.quota import ProviderQuotaManager
from app.resilience import ProviderHealthRegistry

_ALLOWED_TRANSITIONS: dict[TaskState, set[TaskState]] = {
    TaskState.PENDENTE: {TaskState.PLANEJADA},
    TaskState.PLANEJADA: {
        TaskState.EM_EXECUCAO,
        TaskState.BLOQUEADA_POR_COTA,
        TaskState.FALHA_REQUER_CORRECAO,
        TaskState.AGUARDANDO_APROVACAO_HUMANA,
        TaskState.REPROVADA,
    },
    TaskState.EM_EXECUCAO: {
        TaskState.EM_VALIDACAO,
        TaskState.BLOQUEADA_POR_COTA,
        TaskState.FALHA_REQUER_CORRECAO,
        TaskState.AGUARDANDO_APROVACAO_HUMANA,
        TaskState.REPROVADA,
    },
    TaskState.EM_VALIDACAO: {
        TaskState.EM_EXECUCAO,
        TaskState.APROVADA,
        TaskState.FALHA_REQUER_CORRECAO,
        TaskState.AGUARDANDO_APROVACAO_HUMANA,
        TaskState.REPROVADA,
    },
    TaskState.BLOQUEADA_POR_COTA: {
        TaskState.PLANEJADA,
        TaskState.REPROVADA,
    },
    TaskState.FALHA_REQUER_CORRECAO: {
        TaskState.PLANEJADA,
        TaskState.REPROVADA,
    },
    TaskState.AGUARDANDO_APROVACAO_HUMANA: {
        TaskState.PLANEJADA,
        TaskState.REPROVADA,
    },
    TaskState.APROVADA: set(),
    TaskState.REPROVADA: set(),
}
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9_.:/-]{1,256}$")


class PipelineStateError(RuntimeError):
    pass


class PipelineSupervisor:
    def __init__(self, state_dir: Path | None = None) -> None:
        configured_dir = state_dir or (
            Path(__file__).resolve().parents[2] / ".context" / "runs"
        )
        self.state_dir = configured_dir.resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def create_run(
        self,
        task_id: str,
        *,
        run_id: str | None = None,
        checkpoint: str | None = None,
    ) -> RunState:
        state = RunState(
            run_id=run_id or uuid4().hex,
            task_id=task_id,
            checkpoint=checkpoint,
        )
        if self._path_for(state.run_id).exists():
            raise PipelineStateError("A pipeline run with this identifier exists.")
        self._persist(state)
        return state

    def load_run(self, run_id: str) -> RunState:
        path = self._path_for(run_id)
        try:
            serialized_state = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise PipelineStateError("The pipeline run does not exist.") from exc
        try:
            return RunState.model_validate_json(serialized_state)
        except ValidationError as exc:
            raise PipelineStateError("The persisted pipeline state is invalid.") from exc

    def transition(
        self,
        run_id: str,
        to_state: TaskState,
        *,
        agent: str,
        model: str | None,
        reason: str,
        evidence: list[str],
    ) -> RunState:
        state = self.load_run(run_id)
        if to_state not in _ALLOWED_TRANSITIONS[state.state]:
            raise PipelineStateError(
                f"Transition from {state.state.value} to {to_state.value} is not allowed."
            )
        if not evidence or any(not item.strip() for item in evidence):
            raise PipelineStateError("A state transition requires evidence.")
        if not _SAFE_IDENTIFIER.fullmatch(reason):
            raise PipelineStateError("Transition reasons must be safe identifiers.")
        if not _SAFE_IDENTIFIER.fullmatch(agent):
            raise PipelineStateError("Agent names must be safe identifiers.")
        if model is not None and not _SAFE_IDENTIFIER.fullmatch(model):
            raise PipelineStateError("Model names must be safe identifiers.")
        if any(not _SAFE_IDENTIFIER.fullmatch(item) for item in evidence):
            raise PipelineStateError("Evidence must contain safe identifiers only.")

        event = TransitionEvent(
            from_state=state.state,
            to_state=to_state,
            agent=agent,
            model=model,
            reason=reason,
            evidence=evidence,
        )
        updated_state = state.model_copy(
            update={
                "state": to_state,
                "history": [*state.history, event],
            }
        )
        self._persist(updated_state)
        return updated_state

    def consume_attempt(self, run_id: str, *, max_attempts: int) -> RunState:
        state = self.load_run(run_id)
        if state.attempts_consumed >= max_attempts:
            raise PipelineStateError("The task attempt limit has been reached.")
        updated_state = state.model_copy(
            update={"attempts_consumed": state.attempts_consumed + 1}
        )
        self._persist(updated_state)
        return updated_state

    def run_initial_pipeline(
        self,
        task_spec: TaskSpec,
        config: ModelsConfig,
        health: ProviderHealthRegistry,
        quota_manager: ProviderQuotaManager,
        *,
        gate1_alias: str = "raciocinio",
        gate2_alias: str = "rapido",
        workspace_root: Path | None = None,
        gate1_completion_adapter: Callable[..., Any] | None = None,
        gate2_completion_adapter: Callable[..., Any] | None = None,
    ) -> PipelineRunResponse:
        from app.pipeline.gate1_spec import execute_gate1
        from app.pipeline.gate2_coder import execute_gate2

        gate1_result = execute_gate1(
            task_spec,
            config,
            health,
            quota_manager,
            self,
            alias=gate1_alias,
            completion_adapter=gate1_completion_adapter,
            approve_on_success=False,
        )
        diagnostics = [item.code for item in gate1_result.diagnostics]
        if (
            gate1_result.project_spec is None
            or gate1_result.run_state.state is not TaskState.EM_VALIDACAO
        ):
            return PipelineRunResponse(
                run_id=gate1_result.run_state.run_id,
                state=gate1_result.run_state.state,
                project_spec=gate1_result.project_spec,
                diagnostics=diagnostics,
            )

        gate2_result = execute_gate2(
            task_spec,
            gate1_result.project_spec,
            config,
            health,
            quota_manager,
            self,
            gate1_result.run_state.run_id,
            alias=gate2_alias,
            workspace_root=workspace_root,
            completion_adapter=gate2_completion_adapter,
        )
        diagnostics.extend(gate2_result.diagnostics)
        return PipelineRunResponse(
            run_id=gate2_result.run_state.run_id,
            state=gate2_result.run_state.state,
            project_spec=gate1_result.project_spec,
            diffs=list(gate2_result.diffs),
            diagnostics=diagnostics,
        )

    def _path_for(self, run_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_id):
            raise PipelineStateError("The pipeline run identifier is invalid.")
        path = (self.state_dir / f"{run_id}.json").resolve()
        if path.parent != self.state_dir:
            raise PipelineStateError("The pipeline run path is invalid.")
        return path

    def _persist(self, state: RunState) -> None:
        path = self._path_for(state.run_id)
        temporary_path = path.with_suffix(".json.tmp")
        try:
            temporary_path.write_text(
                json.dumps(
                    state.model_dump(mode="json"),
                    ensure_ascii=True,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            temporary_path.replace(path)
        except OSError as exc:
            raise PipelineStateError("The pipeline state could not be persisted.") from exc
