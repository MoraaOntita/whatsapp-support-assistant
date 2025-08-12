import os
import logging
from typing import List, Optional
from dotenv import load_dotenv
from pinecone import Pinecone
import asyncio
import yaml
from pathlib import Path

from openai import OpenAI

# Uncomment if using rich for nicer output:
# from rich import print as rprint
# from rich.panel import Panel

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger(__name__)

class RAGRetriever:
    def __init__(
        self,
        index_name: Optional[str] = None,
        environment: Optional[str] = None,
        api_key: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        top_k: int = 5,
        model: str = "text-embedding-3-small",
    ):
        self.index_name = index_name or os.getenv("PINECONE_INDEX_NAME")
        self.environment = environment or os.getenv("PINECONE_ENVIRONMENT")
        self.api_key = api_key or os.getenv("PINECONE_API_KEY")
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        self.top_k = top_k
        self.model = model

        if not self.api_key:
            raise ValueError("Missing Pinecone API key (PINECONE_API_KEY).")
        if not self.openai_api_key:
            raise ValueError("Missing OpenAI API key (OPENAI_API_KEY).")
        if not self.index_name or not self.environment:
            raise ValueError("Missing Pinecone index_name or environment.")

        config_path = Path(__file__).parent.parent / "indexing" / "embeddings" / "config.yaml"
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)
        self.dimension = config.get("pinecone", {}).get("dimension")

        self.pc = Pinecone(api_key=self.api_key)
        existing_indexes = [idx.name for idx in self.pc.list_indexes().indexes]
        if self.index_name not in existing_indexes:
            raise ValueError(f"Pinecone index '{self.index_name}' does not exist.")

        self.index = self.pc.Index(self.index_name)
        self.openai_client = OpenAI(api_key=self.openai_api_key)

    async def embed_query(self, query: str) -> List[float]:
        logger.info("Generating embedding for query...")
        response = await asyncio.to_thread(
            self.openai_client.embeddings.create,
            input=query,
            model=self.model,
        )
        embedding = response.data[0].embedding
        if len(embedding) != self.dimension:
            raise ValueError(f"Embedding dimension mismatch. Expected {self.dimension} but got {len(embedding)}")
        return embedding

    async def retrieve(self, query: str, top_k: Optional[int] = None):
        top_k = top_k or self.top_k
        embedding = await self.embed_query(query)

        logger.info(f"Querying Pinecone for top {top_k} results...")
        response = await asyncio.to_thread(
            self.index.query,
            vector=embedding,
            top_k=top_k,
            include_metadata=True,
        )
        matches = response.matches if hasattr(response, "matches") else []
        logger.info(f"Retrieved {len(matches)} matches.")
        return matches

async def main():
    retriever = RAGRetriever()
    print("Welcome to LagosMum AI Retriever! Type your query and press Enter. Type 'exit' to quit.")

    while True:
        query = input("\nEnter your query: ")
        if query.strip().lower() == "exit":
            print("Goodbye! Have a Lovely day!")
            break
        if not query.strip():
            print("Please enter a non-empty query.")
            continue

        results = await retriever.retrieve(query)
        
        print(f"\nTop {len(results)} results:")
        for i, match in enumerate(results, 1):
            snippet = match.metadata.get("text") if match.metadata else None
            snippet_clean = snippet.replace("\n", " ").strip()[:200] if snippet else "No snippet available."
            
            # Plain terminal output:
            print(f"{i}. ID: {match.id}, Score: {match.score:.4f}")
            print(f"   Snippet: {snippet_clean}{'...' if len(snippet_clean) == 200 else ''}")
            
            # Or, for richer formatting, uncomment below and comment above print:
            # rprint(Panel(f"[bold]Result {i}[/bold]\nID: {match.id}\nScore: {match.score:.4f}\n\n{snippet_clean}"))

        print("-" * 40)

if __name__ == "__main__":
    asyncio.run(main())
