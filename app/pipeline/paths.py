from pathlib import Path, PurePosixPath, PureWindowsPath


class ProposalPathError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normalize_allowed_files(
    allowed_paths: list[str],
    workspace_root: Path,
) -> set[str]:
    normalized: set[str] = set()
    for path in allowed_paths:
        relative, _ = normalize_workspace_path(path, workspace_root)
        normalized.add(relative.casefold())
    return normalized


def normalize_workspace_path(path: str, workspace_root: Path) -> tuple[str, Path]:
    if not path or path != path.strip() or "\x00" in path:
        raise ProposalPathError("invalid_proposal_path")
    posix_path = PurePosixPath(path.replace("\\", "/"))
    windows_path = PureWindowsPath(path)
    if ".." in posix_path.parts or ".." in windows_path.parts:
        raise ProposalPathError("path_traversal_rejected")
    if windows_path.drive and not windows_path.is_absolute():
        raise ProposalPathError("invalid_proposal_path")

    root = workspace_root.resolve()
    is_absolute = posix_path.is_absolute() or windows_path.is_absolute()
    try:
        candidate = (
            Path(path).resolve()
            if is_absolute
            else root.joinpath(*posix_path.parts).resolve()
        )
    except (OSError, RuntimeError) as exc:
        raise ProposalPathError("invalid_proposal_path") from exc
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ProposalPathError("path_outside_workspace") from exc
    if not relative.parts:
        raise ProposalPathError("invalid_proposal_path")
    return relative.as_posix(), candidate
