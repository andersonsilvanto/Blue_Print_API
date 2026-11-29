import difflib
import html
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from app.pipeline.contracts import (
    CodeProposal,
    DocumentationProposal,
    ProjectSpec,
    QAReport,
    TaskSpec,
)
from app.pipeline.paths import (
    ProposalPathError,
    normalize_allowed_files,
    normalize_workspace_path,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
DocumentationType = Literal["technical_4a", "final_4b"]


class Gate4Error(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Gate4BlockedError(Gate4Error):
    pass


class DocumentationEvidenceError(Gate4Error):
    pass


@dataclass(frozen=True)
class Gate4Result:
    proposal: DocumentationProposal
    diff: str


def execute_gate4(
    task: TaskSpec,
    project_spec: ProjectSpec,
    code_proposal: CodeProposal,
    qa_report: QAReport,
    *,
    doc_type: DocumentationType = "technical_4a",
    target_file: str | None = None,
    workspace_root: Path | None = None,
) -> Gate4Result:
    if not qa_report.passed:
        raise Gate4BlockedError("gate3_qa_failed")

    root = (workspace_root or _PROJECT_ROOT).resolve()
    try:
        changed_paths = _validated_change_paths(
            task,
            project_spec,
            code_proposal,
            root,
        )
    except ProposalPathError as exc:
        raise DocumentationEvidenceError("proposal_scope_invalid") from exc

    output_path = target_file or _default_target(task.task_id, doc_type)
    if not output_path or output_path != output_path.strip() or "\x00" in output_path:
        raise Gate4Error("documentation_target_invalid")
    lexical_path = PurePosixPath(output_path.replace("\\", "/"))
    if (
        lexical_path.is_absolute()
        or PureWindowsPath(output_path).is_absolute()
        or ".." in lexical_path.parts
        or ".." in PureWindowsPath(output_path).parts
    ):
        raise Gate4Error("documentation_target_invalid")
    _reject_symlink_target(root, lexical_path.as_posix())
    try:
        relative_target, resolved_target = normalize_workspace_path(
            output_path,
            root,
        )
    except ProposalPathError as exc:
        raise Gate4Error("documentation_target_invalid") from exc
    if PurePosixPath(relative_target).suffix.casefold() != ".md":
        raise Gate4Error("documentation_target_must_be_markdown")
    if resolved_target.exists() and not resolved_target.is_file():
        raise Gate4Error("documentation_target_not_a_file")

    evidence_sources = [
        "ProjectSpec.technical_objective",
        "ProjectSpec.acceptance_criteria",
        "CodeProposal.changes",
        "QAReport.passed",
        "QAReport.execution_mode",
        "QAReport.checks_executed",
        *changed_paths,
    ]
    proposal = DocumentationProposal(
        doc_type=doc_type,
        target_file=relative_target,
        content_markdown=_render_documentation(
            task,
            project_spec,
            code_proposal,
            qa_report,
            changed_paths,
            doc_type,
        ),
        evidence_sources=evidence_sources,
        limitations=_limitations(qa_report),
        requires_human_approval=True,
    )
    validate_evidence_sources(
        proposal,
        task,
        project_spec,
        code_proposal,
        qa_report,
        workspace_root=root,
    )
    return Gate4Result(
        proposal=proposal,
        diff=_documentation_diff(proposal, resolved_target),
    )


def validate_evidence_sources(
    proposal: DocumentationProposal,
    task: TaskSpec,
    project_spec: ProjectSpec,
    code_proposal: CodeProposal,
    qa_report: QAReport,
    *,
    workspace_root: Path | None = None,
) -> None:
    if not qa_report.passed:
        raise Gate4BlockedError("gate3_qa_failed")
    if not proposal.evidence_sources:
        raise DocumentationEvidenceError("documentation_sources_missing")
    if len(set(proposal.evidence_sources)) != len(proposal.evidence_sources):
        raise DocumentationEvidenceError("documentation_sources_duplicated")

    root = (workspace_root or _PROJECT_ROOT).resolve()
    try:
        changed_paths = _validated_change_paths(
            task,
            project_spec,
            code_proposal,
            root,
        )
        allowed_paths = normalize_allowed_files(task.allowed_files, root)
    except ProposalPathError as exc:
        raise DocumentationEvidenceError("proposal_scope_invalid") from exc

    valid_sources = {
        "TaskSpec.task_id",
        "TaskSpec.objective",
        "TaskSpec.allowed_files",
        "TaskSpec.acceptance_criteria",
        "ProjectSpec.technical_objective",
        "ProjectSpec.files_involved",
        "ProjectSpec.input_contracts",
        "ProjectSpec.output_contracts",
        "ProjectSpec.acceptance_criteria",
        "ProjectSpec.risks",
        "CodeProposal.changes",
        "CodeProposal.test_notes",
        "QAReport.passed",
        "QAReport.execution_mode",
        "QAReport.checks_executed",
        "QAReport.findings",
    }
    if not task.allowed_files:
        valid_sources.discard("TaskSpec.allowed_files")
    if not task.acceptance_criteria:
        valid_sources.discard("TaskSpec.acceptance_criteria")
    if not project_spec.files_involved:
        valid_sources.discard("ProjectSpec.files_involved")
    if not project_spec.input_contracts:
        valid_sources.discard("ProjectSpec.input_contracts")
    if not project_spec.output_contracts:
        valid_sources.discard("ProjectSpec.output_contracts")
    if not project_spec.risks:
        valid_sources.discard("ProjectSpec.risks")
    if not code_proposal.test_notes:
        valid_sources.discard("CodeProposal.test_notes")
    if not qa_report.findings:
        valid_sources.discard("QAReport.findings")

    valid_sources.update(allowed_paths)
    valid_sources.update(changed_paths)
    if any(source not in valid_sources for source in proposal.evidence_sources):
        raise DocumentationEvidenceError("documentation_source_unverifiable")

    source_set = set(proposal.evidence_sources)
    has_execution_record = any(
        source.startswith("QAReport.") for source in source_set
    )
    has_scope_record = any(
        source in changed_paths
        or source.startswith(("ProjectSpec.", "TaskSpec."))
        for source in source_set
    )
    if not has_execution_record or not has_scope_record:
        raise DocumentationEvidenceError("documentation_sources_insufficient")


def _validated_change_paths(
    task: TaskSpec,
    project_spec: ProjectSpec,
    code_proposal: CodeProposal,
    workspace_root: Path,
) -> list[str]:
    allowed_paths = normalize_allowed_files(task.allowed_files, workspace_root)
    planned_paths = (
        normalize_allowed_files(project_spec.files_involved, workspace_root)
        if project_spec.files_involved
        else allowed_paths
    )
    changed_paths: list[str] = []
    seen_paths: set[str] = set()
    for change in code_proposal.changes:
        relative, _ = normalize_workspace_path(change.file_path, workspace_root)
        normalized = relative.casefold()
        if normalized not in allowed_paths or normalized not in planned_paths:
            raise ProposalPathError("proposal_outside_approved_scope")
        if normalized in seen_paths:
            raise ProposalPathError("duplicate_file_change")
        seen_paths.add(normalized)
        changed_paths.append(relative)
    if not changed_paths:
        raise ProposalPathError("proposal_has_no_changes")
    return changed_paths


def _default_target(task_id: str, doc_type: DocumentationType) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", task_id).strip("-") or "task"
    if doc_type == "technical_4a":
        return f"docs/technical/{slug}-technical.md"
    return f"docs/final/{slug}-final.md"


def _render_documentation(
    task: TaskSpec,
    project_spec: ProjectSpec,
    code_proposal: CodeProposal,
    qa_report: QAReport,
    changed_paths: list[str],
    doc_type: DocumentationType,
) -> str:
    title = (
        "Technical implementation record"
        if doc_type == "technical_4a"
        else "Final delivery review"
    )
    sections = [
        f"# {title}",
        "",
        "## Objective",
        f"- {_markdown_text(project_spec.technical_objective)}",
        "",
        "## Approved scope",
        *_markdown_list(changed_paths),
        "",
        "## Acceptance criteria specified in Gate 1",
        *_markdown_list(project_spec.acceptance_criteria),
        "",
        "## QA evidence",
        f"- Passed: `{str(qa_report.passed).lower()}`",
        f"- Execution mode: `{_markdown_text(qa_report.execution_mode)}`",
        "",
        "### Checks executed",
        *_markdown_list(qa_report.checks_executed),
        "",
        "## Review notes",
        f"- Task: `{_markdown_text(task.task_id)}`",
        f"- Proposed files: `{len(code_proposal.changes)}`",
    ]
    if project_spec.input_contracts:
        sections.extend(
            [
                "",
                "## Input contracts",
                *_markdown_list(project_spec.input_contracts),
            ]
        )
    if project_spec.output_contracts:
        sections.extend(
            [
                "",
                "## Output contracts",
                *_markdown_list(project_spec.output_contracts),
            ]
        )
    sections.extend(
        [
            "",
            "## Limitations",
            *_markdown_list(_limitations(qa_report)),
            "",
            "## Evidence sources",
            *_markdown_list(
                [
                    "ProjectSpec.technical_objective",
                    "ProjectSpec.acceptance_criteria",
                    "CodeProposal.changes",
                    "QAReport.passed",
                    "QAReport.execution_mode",
                    "QAReport.checks_executed",
                    *changed_paths,
                ]
            ),
        ]
    )
    return "\n".join(sections) + "\n"


def _limitations(qa_report: QAReport) -> list[str]:
    limitations = [
        "The code and documentation proposals remain dry-run artifacts until human approval.",
        "The report covers only the checks listed in QAReport.checks_executed.",
    ]
    if qa_report.execution_mode == "static_only":
        limitations.append("Proposed code was not executed.")
    return limitations


def _markdown_list(values: list[str]) -> list[str]:
    return [f"- {_markdown_text(value)}" for value in values] or ["- None recorded."]


def _markdown_text(value: str) -> str:
    flattened = " ".join(value.split())
    return html.escape(flattened, quote=False).replace("`", "\\`")


def _reject_symlink_target(root: Path, relative_target: str) -> None:
    current = root
    for part in PurePosixPath(relative_target).parts:
        current = current / part
        if current.is_symlink():
            raise Gate4Error("documentation_target_symlink_rejected")


def _documentation_diff(proposal: DocumentationProposal, target: Path) -> str:
    try:
        original_lines = (
            target.read_text(encoding="utf-8").splitlines(keepends=True)
            if target.is_file()
            else []
        )
    except (OSError, UnicodeError) as exc:
        raise Gate4Error("documentation_target_unreadable") from exc

    from_file = f"a/{proposal.target_file}" if target.is_file() else "/dev/null"
    to_file = f"b/{proposal.target_file}"
    return "".join(
        difflib.unified_diff(
            original_lines,
            proposal.content_markdown.splitlines(keepends=True),
            fromfile=from_file,
            tofile=to_file,
        )
    )
