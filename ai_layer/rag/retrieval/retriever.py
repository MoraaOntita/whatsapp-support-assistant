import asyncio
import logging
import os
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone

from ai_layer.rag.config_loader import load_config

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s"
)
logger = logging.getLogger(__name__)


class RAGRetriever:
    def __init__(self, config: dict):
        self.config = config

        # Override with env vars if present
        self.pinecone_api_key = os.getenv("PINECONE_API_KEY")
        self.index_name = os.getenv("PINECONE_INDEX_NAME")
        self.embedding_model = config.get("openai", {}).get("embedding_model")
        self.top_k = self.config.get("retrieval", {}).get("top_k", 5)

        self._validate_config()

        # Initialize Pinecone
        self.pc = Pinecone(api_key=self.pinecone_api_key)
        self._validate_index()

        # LangChain embeddings + vector store
        self.embeddings = OpenAIEmbeddings(model=self.embedding_model)
        self.vector_store = PineconeVectorStore(index_name=self.index_name, embedding=self.embeddings)

    def _validate_config(self):
        if not self.pinecone_api_key:
            raise ValueError("Missing Pinecone API key.")
        if not self.index_name:
            raise ValueError("Missing Pinecone index name.")
        if not self.embedding_model:
            raise ValueError("Missing OpenAI embedding model.")

    def _validate_index(self):
        existing_indexes = [idx.name for idx in self.pc.list_indexes().indexes]
        if self.index_name not in existing_indexes:
            raise ValueError(f"Pinecone index '{self.index_name}' does not exist.")

    async def retrieve(self, query: str, top_k: Optional[int] = None) -> List[dict]:
        if not query.strip():
            raise ValueError("Query must not be empty.")

        top_k = top_k or self.top_k
        logger.info(f"Retrieving top {top_k} results for query: {query}")

        try:
            retriever = self.vector_store.as_retriever(search_kwargs={"k": top_k})
            results = await asyncio.to_thread(retriever.invoke, query)
            logger.info(f"Retrieved {len(results)} results.")
            return results
        except Exception as e:
            logger.error(f"Error retrieving documents: {e}", exc_info=True)
            raise


async def main():
    config = load_config()
    retriever = RAGRetriever(config)

    print("Welcome to LagosMum AI Retriever! Type 'exit' to quit.")
    while True:
        query = input("\nEnter your query: ").strip()
        if query.lower() == "exit":
            print("Goodbye! Have a lovely day!")
            break
        if not query:
            print("Please enter a non-empty query.")
            continue

        try:
            results = await retriever.retrieve(query)
            print(f"\nTop {len(results)} results:")
            for i, doc in enumerate(results, 1):
                snippet = doc.page_content.strip().replace("\n", " ")[:200]
                print(f"{i}. {snippet}{'...' if len(snippet) == 200 else ''}")
        except Exception as e:
            print(f"Error: {e}")
        print("-" * 40)


if __name__ == "__main__":
    asyncio.run(main())
