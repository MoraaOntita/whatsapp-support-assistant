import yaml
import os
import json
from pathlib import Path
from typing import List, Dict
from llama_index.core.schema import Document
from chunking.logger import get_logger

logger = get_logger(__name__)

def load_config(config_path: Path) -> Dict:
    try:
        with open(config_path, "r") as f:
            return yaml.safe_load(f)
    except Exception as e:
        logger.exception(f"Failed to load config from {config_path}: {e}")
        raise

def load_text_files(directory: str, source_type: str) -> List[Document]:
    documents = []
    for file_path in Path(directory).rglob("*.txt"):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
                text = "\n".join(lines)
                title = lines[0].strip() if lines else ""

                metadata = {
                    "title": title,
                    "source_type": source_type,
                    "source_path": str(file_path)
                }

                documents.append(Document(text=text, metadata=metadata))
        except Exception as e:
            logger.warning(f"Failed to load file {file_path}: {e}")
    return documents

def save_chunks(chunks, output_path: str):
    try:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([chunk.to_dict() for chunk in chunks], f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.exception(f"Failed to save chunks to {output_path}: {e}")
        raise
