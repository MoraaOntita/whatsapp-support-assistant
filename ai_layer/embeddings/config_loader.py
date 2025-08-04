import yaml
from pathlib import Path
from typing import Any

def load_config(path: Path) -> dict[str, Any]:
    """
    Load YAML config from a given path.
    """
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)
