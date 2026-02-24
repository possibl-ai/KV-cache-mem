from enum import Enum
from pathlib import Path

import yaml


class Scope(str, Enum):
    PLATFORM = "platform"
    ORG = "org"
    TENANT = "tenant"
    USER = "user"


_CONFIG_DIR = Path(__file__).resolve().parent


def load_models() -> dict:
    """Load model tier definitions from models.yaml."""
    path = _CONFIG_DIR / "models.yaml"
    with path.open() as f:
        return yaml.safe_load(f)


def load_defaults() -> dict:
    """Load default LOD config and thresholds from defaults.yaml."""
    path = _CONFIG_DIR / "defaults.yaml"
    with path.open() as f:
        return yaml.safe_load(f)
