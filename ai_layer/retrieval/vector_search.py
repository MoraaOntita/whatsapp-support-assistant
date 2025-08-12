from openai import OpenAI
from pinecone import Pinecone

class VectorRetriever:
    def __init__(self, pinecone_api_key: str, index_name: str, openai_api_key: str):
        # Create Pinecone client instance
        self.pinecone_client = Pinecone(api_key=pinecone_api_key)

        # Connect to the existing index (no creation here)
        self.index = self.pinecone_client.Index(index_name)

        # OpenAI client
        self.client = OpenAI(api_key=openai_api_key)

    def embed_text(self, text: str) -> list:
        response = self.client.embeddings.create(
            input=text,
            model="text-embedding-3-small"
        )
        return response.data[0].embedding

    def retrieve(self, query: str, top_k: int = 5) -> list:
        query_vector = self.embed_text(query)
        results = self.index.query(vector=query_vector, top_k=top_k, include_metadata=True)
        return results.matches
