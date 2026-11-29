import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from app.pipeline.contracts import (
    CheckFinding,
    CodeProposal,
    FileChangeProposal,
    ProjectSpec,
    QAReport,
    SandboxConfig,
    TaskSpec,
)
from app.pipeline.paths import (
    ProposalPathError,
    normalize_allowed_files,
    normalize_workspace_path,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_CODE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".go",
    ".java",
    ".js",
    ".jsx",
    ".py",
    ".rb",
    ".rs",
    ".sh",
    ".ts",
    ".tsx",
}
_SECRET_ASSIGNMENT = re.compile(
    r"""(?i)\b(?:api[_-]?key|secret|password|passwd|token|access[_-]?token|private[_-]?key)\b\s*[:=]\s*(['"])([^'"\r\n]{8,})\1"""
)
_KNOWN_SECRET = re.compile(
    r"(?i)\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|"
    r"AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)
_FORBIDDEN_CALL = re.compile(r"\b(?:eval|exec)\s*\(", re.IGNORECASE)
_SHELL_TRUE = re.compile(r"\bshell\s*=\s*True\b", re.IGNORECASE)
_PLACEHOLDERS = {
    "changeme",
    "dummy",
    "example",
    "placeholder",
    "redacted",
    "replace_me",
    "test",
    "xxx",
    "your_api_key",
    "your-token",
}
_DOCKER_TEST_RUNNER = (
    "import importlib.util, unittest\n"
    "if importlib.util.find_spec('pytest') is not None:\n"
    "    import pytest\n"
    "    raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', '/workspace']))\n"
    "suite = unittest.defaultTestLoader.discover('/workspace', pattern='test*.py')\n"
    "if suite.countTestCases() == 0:\n"
    "    raise SystemExit(5)\n"
    "result = unittest.TextTestRunner().run(suite)\n"
    "raise SystemExit(0 if result.wasSuccessful() else 1)\n"
)


def build_docker_command(
    config: SandboxConfig,
    workspace_path: Path,
    *,
    executable: str = "docker",
) -> list[str]:
    _validate_docker_settings(config)
    if not config.network_disabled:
        raise ValueError("The Docker sandbox requires network isolation.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./:_@-]*", config.image):
        raise ValueError("The Docker image name is invalid.")
    resolved_workspace = workspace_path.resolve()
    home = Path.home().resolve()
    if (
        not resolved_workspace.is_dir()
        or not resolved_workspace.name.startswith(".gate3-sandbox-")
        or resolved_workspace == home
        or home.is_relative_to(resolved_workspace)
    ):
        raise ValueError("Docker may mount only the isolated temporary workspace.")

    return [
        executable,
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--memory",
        config.memory_limit,
        "--cpus",
        config.cpu_limit,
        "--pids-limit",
        "64",
        "--user",
        "65534:65534",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--mount",
        f"type=bind,source={resolved_workspace},target=/workspace,readonly",
        "--workdir",
        "/workspace",
        "--entrypoint",
        "python",
        config.image,
        "-B",
        "-c",
        _DOCKER_TEST_RUNNER,
    ]


def execute_gate3(
    task: TaskSpec,
    project_spec: ProjectSpec,
    proposal: CodeProposal,
    config: SandboxConfig | None = None,
    *,
    workspace_root: Path | None = None,
) -> QAReport:
    sandbox_config = config or SandboxConfig()
    root = (workspace_root or _PROJECT_ROOT).resolve()
    try:
        changes = _validate_proposal_paths(task, project_spec, proposal, root)
    except ProposalPathError:
        finding = CheckFinding(
            tool="scope_validation",
            file_path="<proposal>",
            severity="error",
            message="A proposed path violates the approved workspace scope.",
        )
        return _report(
            sandbox_config.mode,
            ["scope_validation"],
            [finding],
            "The proposal was blocked by scope validation.",
        )

    checks = ["python_ast", "security_pattern_scan"]
    findings = _run_static_checks(changes)
    python_changes = [
        (change, relative_path)
        for change, relative_path in changes
        if PurePosixPath(relative_path).suffix.casefold() == ".py"
    ]
    if python_changes:
        checks.append("ruff")
        findings.extend(
            _run_ruff(python_changes, sandbox_config.timeout_seconds)
        )

    if sandbox_config.mode == "static_only":
        return _report(
            sandbox_config.mode,
            checks,
            findings,
            (
                "Static checks passed; proposed code was not executed."
                if not _has_errors(findings)
                else "Static checks found issues; proposed code was not executed."
            ),
        )

    if _has_errors(findings):
        return _report(
            sandbox_config.mode,
            checks,
            findings,
            "Static checks failed; isolated execution was not started.",
        )
    if not sandbox_config.network_disabled:
        findings.append(
            CheckFinding(
                tool="docker_sandbox",
                file_path="<sandbox>",
                severity="error",
                message="Isolated execution requires the network to be disabled.",
            )
        )
        return _report(
            sandbox_config.mode,
            checks,
            findings,
            "Docker isolation settings are not sufficiently restrictive.",
        )

    test_files = [
        (change, relative_path)
        for change, relative_path in changes
        if PurePosixPath(relative_path).suffix.casefold() == ".py"
        and PurePosixPath(relative_path).name.casefold().startswith("test")
    ]
    if not test_files:
        findings.append(
            CheckFinding(
                tool="docker_unittest",
                file_path="<sandbox>",
                severity="error",
                message="No proposed Python test files are available to execute.",
            )
        )
        return _report(
            sandbox_config.mode,
            checks,
            findings,
            "Isolated execution requires proposed Python tests.",
        )

    docker_path = shutil.which("docker")
    if docker_path is None:
        findings.append(
            CheckFinding(
                tool="docker_sandbox",
                file_path="<sandbox>",
                severity="error",
                message="Docker is unavailable; isolated execution was not run.",
            )
        )
        return _report(
            sandbox_config.mode,
            [*checks, "docker_availability"],
            findings,
            "Docker isolation was requested but Docker is unavailable.",
        )

    try:
        with tempfile.TemporaryDirectory(
            prefix=".gate3-sandbox-",
            dir=root,
        ) as temporary_workspace:
            staged_workspace = Path(temporary_workspace)
            _stage_proposal(changes, staged_workspace)
            command = build_docker_command(
                sandbox_config,
                staged_workspace,
                executable=docker_path,
            )
            result = subprocess.run(
                command,
                cwd=staged_workspace,
                capture_output=True,
                text=True,
                timeout=sandbox_config.timeout_seconds,
                check=False,
                shell=False,
            )
    except subprocess.TimeoutExpired:
        findings.append(
            CheckFinding(
                tool="docker_sandbox",
                file_path="<sandbox>",
                severity="error",
                message="The isolated checks exceeded the configured time limit.",
            )
        )
        summary = "Docker isolated execution timed out."
    except (OSError, ValueError):
        findings.append(
            CheckFinding(
                tool="docker_sandbox",
                file_path="<sandbox>",
                severity="error",
                message="Docker was unavailable or the isolated run could not start.",
            )
        )
        summary = "Docker isolated execution could not be started."
    else:
        if result.returncode == 0:
            summary = "Docker isolated checks passed."
        else:
            details = {
                5: "No executable tests were discovered in the isolated workspace.",
                125: "Docker daemon unavailable or rejected the isolated run.",
            }.get(
                result.returncode,
                f"Isolated checks failed with exit code {result.returncode}.",
            )
            findings.append(
                CheckFinding(
                    tool="docker_tests",
                    file_path="<sandbox>",
                    severity="error",
                    message=details,
                )
            )
            summary = "Docker isolated checks failed."

    return _report(
        sandbox_config.mode,
        [*checks, "docker_tests"],
        findings,
        summary,
    )


def _validate_proposal_paths(
    task: TaskSpec,
    project_spec: ProjectSpec,
    proposal: CodeProposal,
    workspace_root: Path,
) -> list[tuple[FileChangeProposal, str]]:
    allowed_files = normalize_allowed_files(task.allowed_files, workspace_root)
    planned_files = (
        normalize_allowed_files(project_spec.files_involved, workspace_root)
        if project_spec.files_involved
        else allowed_files
    )
    seen: set[str] = set()
    normalized_changes: list[tuple[FileChangeProposal, str]] = []
    for change in proposal.changes:
        relative, _ = normalize_workspace_path(change.file_path, workspace_root)
        normalized = relative.casefold()
        if normalized not in allowed_files or normalized not in planned_files:
            raise ProposalPathError("proposal_outside_approved_scope")
        if normalized in seen:
            raise ProposalPathError("duplicate_file_change")
        seen.add(normalized)
        normalized_changes.append((change, relative))
    return normalized_changes


def _run_static_checks(
    changes: list[tuple[FileChangeProposal, str]],
) -> list[CheckFinding]:
    findings: list[CheckFinding] = []
    for change, relative_path in changes:
        source = change.content
        if PurePosixPath(relative_path).suffix.casefold() == ".py":
            try:
                parsed = ast.parse(source, filename=relative_path)
            except SyntaxError as exc:
                findings.append(
                    CheckFinding(
                        tool="python_ast",
                        file_path=relative_path,
                        severity="error",
                        message="Python syntax validation failed.",
                        line=exc.lineno,
                    )
                )
            else:
                findings.extend(_python_security_findings(parsed, relative_path))
        findings.extend(_text_security_findings(source, relative_path))
    return findings


def _python_security_findings(
    parsed: ast.Module,
    file_path: str,
) -> list[CheckFinding]:
    findings: list[CheckFinding] = []
    for node in ast.walk(parsed):
        if not isinstance(node, ast.Call):
            continue
        function_name = (
            node.func.id
            if isinstance(node.func, ast.Name)
            else node.func.attr
            if isinstance(node.func, ast.Attribute)
            else ""
        )
        if function_name in {"eval", "exec"}:
            findings.append(
                CheckFinding(
                    tool="security_pattern_scan",
                    file_path=file_path,
                    severity="error",
                    message="Dynamic code execution is not permitted.",
                    line=node.lineno,
                )
            )
        if any(
            keyword.arg == "shell"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
            for keyword in node.keywords
        ):
            findings.append(
                CheckFinding(
                    tool="security_pattern_scan",
                    file_path=file_path,
                    severity="error",
                    message="Subprocess calls must not enable a shell.",
                    line=node.lineno,
                )
            )
    return findings


def _text_security_findings(source: str, file_path: str) -> list[CheckFinding]:
    findings: list[CheckFinding] = []
    patterns = (
        (_SECRET_ASSIGNMENT, "Potential hardcoded credential detected."),
        (_KNOWN_SECRET, "Potential hardcoded credential detected."),
        (_PRIVATE_KEY, "Private key material detected."),
    )
    for pattern, message in patterns:
        for match in pattern.finditer(source):
            if pattern is _SECRET_ASSIGNMENT:
                value = match.group(2).strip().casefold()
                if value in _PLACEHOLDERS or value.startswith("your_"):
                    continue
            findings.append(
                CheckFinding(
                    tool="security_pattern_scan",
                    file_path=file_path,
                    severity="error",
                    message=message,
                    line=source.count("\n", 0, match.start()) + 1,
                )
            )

    if PurePosixPath(file_path).suffix.casefold() not in _CODE_SUFFIXES:
        return findings
    if PurePosixPath(file_path).suffix.casefold() != ".py":
        for pattern, message in (
            (_FORBIDDEN_CALL, "Dynamic code execution is not permitted."),
            (_SHELL_TRUE, "Subprocess calls must not enable a shell."),
        ):
            for match in pattern.finditer(source):
                findings.append(
                    CheckFinding(
                        tool="security_pattern_scan",
                        file_path=file_path,
                        severity="error",
                        message=message,
                        line=source.count("\n", 0, match.start()) + 1,
                    )
                )
    return findings


def _run_ruff(
    python_changes: list[tuple[FileChangeProposal, str]],
    timeout_seconds: int,
) -> list[CheckFinding]:
    findings: list[CheckFinding] = []
    try:
        with tempfile.TemporaryDirectory(prefix="gate3-ruff-") as directory:
            temporary_root = Path(directory)
            file_paths: dict[str, str] = {}
            for index, (change, relative_path) in enumerate(python_changes):
                temporary_file = temporary_root / f"proposal_{index}.py"
                temporary_file.write_text(change.content, encoding="utf-8")
                file_paths[temporary_file.name] = relative_path
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ruff",
                    "check",
                    "--output-format=json",
                    *file_paths,
                ],
                cwd=temporary_root,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
                shell=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        return [
            CheckFinding(
                tool="ruff",
                file_path="<proposal>",
                severity="error",
                message="Ruff could not complete the isolated static check.",
            )
        ]

    try:
        diagnostics = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        diagnostics = None
    if not isinstance(diagnostics, list):
        diagnostics = None

    if diagnostics is not None:
        for diagnostic in diagnostics:
            if not isinstance(diagnostic, dict):
                continue
            filename = Path(str(diagnostic.get("filename", ""))).name
            code = diagnostic.get("code")
            location = diagnostic.get("location")
            line = (
                location.get("row")
                if isinstance(location, dict)
                and isinstance(location.get("row"), int)
                else None
            )
            findings.append(
                CheckFinding(
                    tool="ruff",
                    file_path=file_paths.get(filename, "<proposal>"),
                    severity="error",
                    message=(
                        f"Ruff reported {code}."
                        if isinstance(code, str)
                        else "Ruff reported a lint issue."
                    ),
                    line=line,
                )
            )
    if result.returncode != 0 and not findings:
        findings.append(
            CheckFinding(
                tool="ruff",
                file_path="<proposal>",
                severity="error",
                message="Ruff could not complete the isolated static check.",
            )
        )
    return findings


def _stage_proposal(
    changes: list[tuple[FileChangeProposal, str]],
    workspace: Path,
) -> None:
    root = workspace.resolve()
    for change, relative_path in changes:
        target = root.joinpath(*PurePosixPath(relative_path).parts)
        resolved_target = target.resolve()
        if not resolved_target.is_relative_to(root):
            raise ValueError("A proposal path escaped the isolated workspace.")
        resolved_target.parent.mkdir(parents=True, exist_ok=True)
        resolved_target.write_text(change.content, encoding="utf-8")


def _validate_docker_settings(config: SandboxConfig) -> None:
    memory_match = re.fullmatch(
        r"([1-9][0-9]*)([bkmg]?)",
        config.memory_limit,
        re.IGNORECASE,
    )
    if memory_match is None:
        raise ValueError("The Docker memory limit is invalid.")
    memory_value = int(memory_match.group(1))
    unit = memory_match.group(2).casefold()
    multiplier = {"": 1, "b": 1, "k": 1024, "m": 1024**2, "g": 1024**3}[unit]
    if memory_value * multiplier > 4 * 1024**3:
        raise ValueError("The Docker memory limit exceeds the safety maximum.")

    if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|[0-9]+m)", config.cpu_limit):
        raise ValueError("The Docker CPU limit is invalid.")
    cpu_value = (
        int(config.cpu_limit[:-1]) / 1000
        if config.cpu_limit.endswith("m")
        else float(config.cpu_limit)
    )
    if not 0 < cpu_value <= 4:
        raise ValueError("The Docker CPU limit exceeds the safety maximum.")


def _report(
    mode: str,
    checks: list[str],
    findings: list[CheckFinding],
    summary: str,
) -> QAReport:
    return QAReport(
        passed=not _has_errors(findings),
        execution_mode=mode,
        checks_executed=checks,
        findings=findings,
        summary=summary,
    )


def _has_errors(findings: list[CheckFinding]) -> bool:
    return any(finding.severity == "error" for finding in findings)
