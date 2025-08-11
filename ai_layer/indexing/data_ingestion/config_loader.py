import yaml
from pathlib import Path
from typing import Any, Union

def load_config(path: Union[str, Path]) -> dict[str, Any]:
    """
    Load YAML config from a given path (string or Path).
    """
    path = Path(path)  # Convert to Path if it's a string
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)
