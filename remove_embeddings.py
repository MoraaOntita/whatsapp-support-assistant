import os
from pinecone import Pinecone
from dotenv import load_dotenv

load_dotenv()

def delete_all_vectors(index_name: str, api_key: str):
    pc = Pinecone(api_key=api_key)
    index = pc.Index(index_name)

    # Delete all vectors by passing an empty filter (match all)
    print(f"Deleting all vectors from index '{index_name}'...")
    index.delete(delete_all=True)
    print("All vectors deleted.")

if __name__ == "__main__":
    api_key = os.getenv("PINECONE_API_KEY")
    index_name = os.getenv("PINECONE_INDEX_NAME")

    if not api_key or not index_name:
        raise ValueError("PINECONE_API_KEY and PINECONE_INDEX_NAME must be set in environment")

    delete_all_vectors(index_name, api_key)
