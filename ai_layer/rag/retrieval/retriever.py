import os
import asyncio
import logging
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from dotenv import load_dotenv
from functools import lru_cache

load_dotenv()

from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone  # v3 client
from pinecone import ServerlessSpec
from typing import Tuple


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

@dataclass
class Document:
    id: str
    page_content: str
    metadata: Dict[str, Any]

class LagosMumsRetriever:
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

        # Cache Pinecone vector store to avoid recreating on each call
        self._vector_store_cache: Dict[str, Pinecone] = {}

    def _index_optimization_hook(self):
        logger.info("Running index optimization (stub)")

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

    def _get_vector_store(self, embeddings: OpenAIEmbeddings):
        pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

        try:
            visible = [i["name"] for i in pc.list_indexes()]
            logger.info(f"Pinecone visible indexes: {visible}")
        except Exception as e:
            logger.warning(f"Could not list Pinecone indexes: {e}")
            visible = []

        if self.index_name not in visible:
            raise ValueError(
                f"Index '{self.index_name}' not found in current Pinecone environment."
            )

        logger.info(f"Connecting fresh Pinecone vector store for index: {self.index_name}")
        pinecone_index = pc.Index(self.index_name)
        return PineconeVectorStore(pinecone_index, embeddings)


    @lru_cache(maxsize=128)
    def _cached_embed_text(self, text: str, model_name: str) -> List[float]:
        """
        Cache embeddings for repeated queries to avoid re-embedding.
        NOTE: This is sync because LangChain embeddings are sync,
        if async embeddings, use async cache library.
        """
        embedding_model = OpenAIEmbeddings(model=model_name)
        return embedding_model.embed_query(text)

    async def _retrieve_dense(self, query: str, top_k: int, embeddings: OpenAIEmbeddings) -> List[Document]:
        vector_store = self._get_vector_store(embeddings)
        retriever = vector_store.as_retriever(search_kwargs={"k": top_k})

        # Use 'invoke' async call wrapped in thread
        results = await asyncio.to_thread(retriever.invoke, query)

        return [
            Document(
                id=doc.metadata.get("id", ""),
                page_content=doc.page_content,
                metadata=doc.metadata,
            )
            for doc in results
        ]

    async def _retrieve_sparse(self, query: str, top_k: int) -> List[Document]:
        logger.info("Running sparse retrieval (stub)")
        if self.sparse_searcher:
            return await self.sparse_searcher.search(query, top_k)
        return []

    def _combine_results(
        self,
        dense_results: List[Document],
        sparse_results: List[Document],
        top_k: int,
    ) -> List[Document]:
        combined = {doc.id: doc for doc in sparse_results}
        for doc in dense_results:
            combined[doc.id] = doc
        merged = list(combined.values())
        logger.info(f"Combined results count: {len(merged)}")
        return merged[:top_k]

    async def retrieve(self, raw_query: str, top_k: Optional[int] = None) -> List[Document]:
        if not raw_query.strip():
            raise ValueError("Query must not be empty")

        top_k = top_k or self.top_k

        self._index_optimization_hook()

        query = raw_query
        if self.query_rewriter:
            query = await self.query_rewriter.rewrite(raw_query)
            logger.info(f"Rewritten query: {query}")

        embeddings = self._select_embedding_model(query)

        # Run dense and sparse retrieval concurrently for speed
        dense_task = asyncio.create_task(self._retrieve_dense(query, top_k, embeddings))
        sparse_task = asyncio.create_task(self._retrieve_sparse(query, top_k))

        dense_results, sparse_results = await asyncio.gather(dense_task, sparse_task)

        combined_results = self._combine_results(dense_results, sparse_results, top_k)

        # Run reranker and context_expander concurrently if both exist
        rerank_task = None
        expand_task = None

        if self.reranker:
            rerank_task = asyncio.create_task(self.reranker.rerank(query, combined_results))
        if self.context_expander:
            expand_task = asyncio.create_task(self.context_expander.expand(combined_results))

        # Await results
        if rerank_task and expand_task:
            combined_results, expanded_results = await asyncio.gather(rerank_task, expand_task)
            # Assume context_expander returns final docs after reranking (adjust if your logic differs)
            combined_results = expanded_results
        elif rerank_task:
            combined_results = await rerank_task
        elif expand_task:
            combined_results = await expand_task

        logger.info(f"Returning {len(combined_results)} results after all enhancements")
        return combined_results
