from fastapi import APIRouter, HTTPException, Depends, Query
import logging

from ..models import QueryRequest, QueryResponse
from ai_layer.rag.config_loader import load_config
from ai_layer.rag.retrieval.retriever import LagosMumsRetriever
from ai_layer.rag.generation.generator import RAGGenerator
from ..dependencies.auth import get_current_user
from ..dependencies.supabase_client import store_chat_history
from ..dependencies.cache import get_cache, set_cache, normalize_cache_key

logger = logging.getLogger(__name__)
router = APIRouter()

# -----------------------------
# Load RAG config & initialize retriever + generator once
# -----------------------------
config = load_config()
retriever = LagosMumsRetriever(config=config)
generator = RAGGenerator(config=config)


@router.post("/query", response_model=QueryResponse)
async def rag_query(request: QueryRequest, user=Depends(get_current_user)):
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        # Validate user for web requests
        if request.source == "web" and not user:
            raise HTTPException(status_code=401, detail="Unauthorized")

        # Determine identifier for caching
        identifier = user["id"] if request.source == "web" else request.phone_number
        cache_key = normalize_cache_key(request.query, request.source, identifier)

        # Attempt cache
        cached = await get_cache(cache_key)
        if cached:
            logger.info(f"Cache hit for {cache_key}")
            return QueryResponse(answer=cached["answer"], matches=cached["matches"])

        logger.info(f"Cache miss for {cache_key}")

        # Retrieve documents
        matches = await retriever.retrieve(request.query)
        if not matches:
            return QueryResponse(answer="No results found.", matches=[])

        # Generate answer (critical path)
        answer = await generator.generate(
            request.query,
            matches,
            use_streaming=request.use_streaming
        )

        # Send response to user ASAP
        response = QueryResponse(answer=answer, matches=matches)

        # Offload Supabase + cache in background
        import asyncio
        if request.source == "web":
            asyncio.create_task(store_chat_history(
                user_id=user["id"],
                phone_number=None,
                query=request.query,
                answer=answer,
                source="web"
            ))
        elif request.source == "whatsapp":
            asyncio.create_task(store_chat_history(
                user_id=None,
                phone_number=request.phone_number,
                query=request.query,
                answer=answer,
                source="whatsapp"
            ))

        asyncio.create_task(set_cache(cache_key, {"answer": answer, "matches": matches}, ttl=600))

        return response

    except Exception as e:
        logger.exception(f"Error processing query '{request.query}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.get("/history")
async def get_chat_history(user_id: str = Query(..., description="User ID")):
    """
    Fetch all chat history for a user from Supabase.
    """
    try:
        from ..dependencies.supabase_client import supabase

        # Fetch chat history
        res = supabase.table("chat_history").select("*").eq("user_id", user_id).order("created_at", desc=False).execute()
        if res.error:
            return {"history": []}

        history = [
            {"query": row["query"], "answer": row["answer"], "created_at": row["created_at"]}
            for row in res.data
        ]
        return {"history": history}

    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.exception(f"Failed to fetch chat history: {e}")
        return {"history": []}
