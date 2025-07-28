import os
import json
import yaml
from pathlib import Path
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document

# --- Load config ---
with open("ai_layer/chunking/config.yaml", "r") as f:
    config = yaml.safe_load(f)["chunking"]

BLOG_DIR = config["input_dirs"]["blog"]
DRIVE_DIR = config["input_dirs"]["drive"]
CHUNK_SIZE = config.get("chunk_size", 512)
CHUNK_OVERLAP = config.get("chunk_overlap", 50)
OUTPUT_PATH = config.get("output_path", "artifacts/chunks.json")

def load_text_files(directory: str):
    docs = []
    for file in Path(directory).rglob("*.txt"):
        with open(file, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
            text = "\n".join(lines)
            title = lines[0].strip() if lines else ""

            metadata = {
                "title": title,
                "source_type": "blog" if "blog" in str(file).lower() else "drive"
            }

            docs.append(Document(text=text, metadata=metadata))
    return docs

def chunk_documents(documents, chunk_size=512, chunk_overlap=50):
    splitter = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    nodes = []
    for doc in documents:
        chunks = splitter.get_nodes_from_documents([doc])
        nodes.extend(chunks)
    return nodes

def save_chunks(chunks, output_path):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump([chunk.to_dict() for chunk in chunks], f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    blog_docs = load_text_files(BLOG_DIR)
    drive_docs = load_text_files(DRIVE_DIR)

    all_docs = blog_docs + drive_docs
    print(f"Loaded {len(all_docs)} documents.")

    chunks = chunk_documents(all_docs, CHUNK_SIZE, CHUNK_OVERLAP)
    print(f"Generated {len(chunks)} chunks.")

    save_chunks(chunks, OUTPUT_PATH)
    print(f"Chunks saved to {OUTPUT_PATH}")
