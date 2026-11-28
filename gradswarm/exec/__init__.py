"""Execution sandbox and artifact helpers (A2 design track)."""
from .artifacts import (  # noqa: F401
    next_artifact_id,
    register_file,
    register_text,
    sha256_file,
    sha256_text,
    validate_code_artifacts,
)
from .sandbox import ExecResult, Sandbox  # noqa: F401
