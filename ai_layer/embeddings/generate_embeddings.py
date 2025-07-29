import os
import json
from llama_index.core import VectorStoreIndex, Settings, StorageContext, Document
from llama_index.embeddings.huggingface import HuggingFaceEmbedding


def load_chunks(json_path: str) -> list[Document]:
    with open(json_path, "r") as f:
        data = json.load(f)
    return [Document.from_dict(chunk) for chunk in data]


def generate_embeddings(
    chunks_path: str = "artifacts/chunks.json",
    model_name: str = "BAAI/bge-small-en-v1.5",
    persist_dir: str = "artifacts/vector_index"
):
    print("Loading chunks...")
    documents = load_chunks(chunks_path)

    print(f"Loading embedding model: {model_name}...")
    embed_model = HuggingFaceEmbedding(model_name=model_name)
    Settings.embed_model = embed_model  # Global setting

    print("Building vector index...")
    index = VectorStoreIndex.from_documents(documents)

    print(f"Saving index to {persist_dir}...")
    index.storage_context.persist(persist_dir=persist_dir)

    print("Embeddings generation complete.")


if __name__ == "__main__":
    generate_embeddings()
