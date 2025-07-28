import os
import json
from pathlib import Path
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document

def load_text_files(directory: str):
    docs = []
    for file in Path(directory).glob("*.txt"):
        with open(file, "r", encoding="utf-8") as f:
            content = f.read()
            docs.append(Document(text=content, metadata={"source": str(file)}))
    return docs

def chunk_documents(documents, chunk_size=512, chunk_overlap=50):
    splitter = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    nodes = []
    for doc in documents:
        chunks = splitter.get_nodes_from_documents([doc])
        nodes.extend(chunks)
    return nodes

def save_chunks(chunks, output_path="artifacts/chunks.json"):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump([chunk.to_dict() for chunk in chunks], f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    blog_docs = load_text_files("artifacts/blog")
    drive_docs = load_text_files("artifacts/drive")

    all_docs = blog_docs + drive_docs
    print(f"📄 Loaded {len(all_docs)} documents.")

    chunks = chunk_documents(all_docs)
    print(f"✂️ Generated {len(chunks)} chunks.")

    save_chunks(chunks)
    print("✅ Chunks saved to artifacts/chunks.json")
