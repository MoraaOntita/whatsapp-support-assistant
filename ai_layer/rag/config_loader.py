import yaml
from pathlib import Path

def load_config(config_path: str = None):
    """
    Loads YAML configuration for the RAG system.
    
    Args:
        config_path (str, optional): Path to the config YAML file.
    
    Returns:
        dict: Loaded configuration dictionary.
    """
    config_file = Path(config_path or Path(__file__).parent / "config.yaml")
    if not config_file.exists():
        raise FileNotFoundError(f"Config file not found: {config_file}")

    with open(config_file, "r") as f:
        return yaml.safe_load(f)