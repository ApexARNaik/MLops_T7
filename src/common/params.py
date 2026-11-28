"""Shared parameter loader for DVC params.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - serving image omits PyYAML
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PARAMS_PATH = REPO_ROOT / "params.yaml"


def load_params(params_path: Path | str = DEFAULT_PARAMS_PATH) -> dict[str, Any]:
    """Load parameters from params.yaml, returning an empty dict if missing."""
    if yaml is None:
        return {}
    path = Path(params_path)
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def get_seed(params_path: Path | str = DEFAULT_PARAMS_PATH, default: int = 42) -> int:
    """Return the global random seed from params.yaml."""
    params = load_params(params_path)
    return int(params.get("seed", default))
