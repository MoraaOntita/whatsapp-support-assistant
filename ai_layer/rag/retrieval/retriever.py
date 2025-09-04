import os
import asyncio
import logging
import hashlib
import json
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from dotenv import load_dotenv
from functools import lru_cache

import redis.asyncio as aioredis
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# ---------------- Redis Setup ----------------
REDIS_URL = os.getenv("REDIS_URL")

_redis_client: Optional[aioredis.Redis] = None

async def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            REDIS_URL,
            encoding="utf-8",
            decode_responses=True
        )
    return _redis_client

def query_hash(query: str, top_k: int) -> str:
    return hashlib.sha256(f"{query}:{top_k}".encode()).hexdigest()


# ---------------- Document Class ----------------
@dataclass
class Document:
    id: str
    page_content: str
    metadata: Dict[str, Any]


# ---------------- LagosMums Retriever ----------------
class LagosMumsRetriever:
    _pinecone_client: Optional[Pinecone] = None  # Persistent Pinecone client

    def __init__(
        self,
        config: dict,
        query_rewriter=None,
        reranker=None,
        context_expander=None,
    ):
        self.config = config
        self.index_name = os.getenv("PINECONE_INDEX_NAME")
        self.top_k = config.get("retrieval", {}).get("top_k", 5)

        if not self.index_name:
            raise ValueError("PINECONE_INDEX_NAME environment variable is not set")

        self.embedding_models = {
            "default": config.get("openai", {}).get("embedding_model"),
            "parenting": "text-embedding-3-small",
            "pregnancy": "text-embedding-3-small",
            "education": "text-embedding-3-small",
            "community": "text-embedding-3-small",
            "events": "text-embedding-3-small",
            "digital": "text-embedding-3-small",
        }

        self.sparse_searcher = None  # Optional sparse retriever stub

        self.query_rewriter = query_rewriter
        self.reranker = reranker
        self.context_expander = context_expander

    # ---------------- Index Optimization ----------------
    def _index_optimization_hook(self):
        # Only offline optimization, skip during request
        logger.debug("Index optimization is offline. Skipping per-request.")

    # ---------------- Embedding Model Selection ----------------
    def _select_embedding_model(self, query: str) -> OpenAIEmbeddings:
        query_lower = query.lower()
        domain = "default"
        if any(keyword in query_lower for keyword in ["baby", "newborn", "pregnancy", "expecting"]):
            domain = "pregnancy"
        elif any(keyword in query_lower for keyword in ["parent", "parenting", "caregiver", "family"]):
            domain = "parenting"
        elif any(keyword in query_lower for keyword in ["school", "education", "learning", "child development"]):
            domain = "education"
        elif any(keyword in query_lower for keyword in ["community", "mum of the month", "stories"]):
            domain = "community"
        elif any(keyword in query_lower for keyword in ["event", "conference", "workshop", "training"]):
            domain = "events"
        elif any(keyword in query_lower for keyword in ["facebook", "instagram", "social media", "digital"]):
            domain = "digital"

        model_name = self.embedding_models.get(domain, self.embedding_models["default"])
        logger.info(f"Selected embedding model for domain '{domain}': {model_name}")
        return OpenAIEmbeddings(model=model_name)

    # ---------------- Persistent Pinecone Vector Store ----------------
    def _get_vector_store(self, embeddings: OpenAIEmbeddings):
        if LagosMumsRetriever._pinecone_client is None:
            LagosMumsRetriever._pinecone_client = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

        pc = LagosMumsRetriever._pinecone_client

        try:
            visible = [i["name"] for i in pc.list_indexes()]
        except Exception as e:
            logger.warning(f"Could not list Pinecone indexes: {e}")
            visible = []

        if self.index_name not in visible:
            raise ValueError(f"Index '{self.index_name}' not found in current Pinecone environment.")

        pinecone_index = pc.Index(self.index_name)
        return PineconeVectorStore(pinecone_index, embeddings)

    # ---------------- Sync Embedding Cache ----------------
    @lru_cache(maxsize=128)
    def _cached_embed_text(self, text: str, model_name: str) -> List[float]:
        embedding_model = OpenAIEmbeddings(model=model_name)
        return embedding_model.embed_query(text)

    # ---------------- Dense Retrieval ----------------
    async def _retrieve_dense(self, query: str, top_k: int, embeddings: OpenAIEmbeddings) -> List[Document]:
        vector_store = self._get_vector_store(embeddings)
        retriever = vector_store.as_retriever(search_kwargs={"k": top_k})
        results = await asyncio.to_thread(retriever.invoke, query)
        return [Document(id=doc.metadata.get("id", ""), page_content=doc.page_content, metadata=doc.metadata)
                for doc in results]

    # ---------------- Sparse Retrieval ----------------
    async def _retrieve_sparse(self, query: str, top_k: int) -> List[Document]:
        logger.info("Running sparse retrieval (stub)")
        if self.sparse_searcher:
            return await self.sparse_searcher.search(query, top_k)
        return []

    # ---------------- Combine Dense + Sparse ----------------
    def _combine_results(self, dense_results: List[Document], sparse_results: List[Document], top_k: int) -> List[Document]:
        combined = {doc.id: doc for doc in sparse_results}
        for doc in dense_results:
            combined[doc.id] = doc
        merged = list(combined.values())
        logger.info(f"Combined results count: {len(merged)}")
        return merged[:top_k]

    # ---------------- Main Retrieve Method ----------------
    async def retrieve(self, raw_query: str, top_k: Optional[int] = None) -> List[Document]:
        if not raw_query.strip():
            raise ValueError("Query must not be empty")

        top_k = top_k or self.top_k
        redis_conn = await get_redis()
        qhash = query_hash(raw_query, top_k)

        # --- Redis Cache Check ---
        cached = await redis_conn.get(qhash)
        if cached:
            logger.info(f"Cache hit for query: {raw_query[:50]}...")
            docs_data = json.loads(cached)
            return [Document(**doc) for doc in docs_data]

        # --- Offline index optimization ---
        self._index_optimization_hook()

        # --- Query Rewriting ---
        query = raw_query
        if self.query_rewriter:
            query = await self.query_rewriter.rewrite(raw_query)
            logger.info(f"Rewritten query: {query}")

        embeddings = self._select_embedding_model(query)

        # --- Run dense + sparse retrieval concurrently ---
        dense_task = asyncio.create_task(self._retrieve_dense(query, top_k, embeddings))
        sparse_task = asyncio.create_task(self._retrieve_sparse(query, top_k))
        dense_results, sparse_results = await asyncio.gather(dense_task, sparse_task)

        combined_results = self._combine_results(dense_results, sparse_results, top_k)

        # --- Reranker + Context Expander ---
        rerank_task = asyncio.create_task(self.reranker.rerank(query, combined_results)) if self.reranker else None
        expand_task = asyncio.create_task(self.context_expander.expand(combined_results)) if self.context_expander else None

        if rerank_task and expand_task:
            rerank_results, expand_results = await asyncio.gather(rerank_task, expand_task)
            combined_results = expand_results  # or merge as needed
        elif rerank_task:
            combined_results = await rerank_task
        elif expand_task:
            combined_results = await expand_task

        # --- Cache results in Redis ---
        await redis_conn.set(qhash, json.dumps([doc.__dict__ for doc in combined_results]), ex=600)

        logger.info(f"Returning {len(combined_results)} documents for query: {raw_query[:50]}...")
        return combined_results
