from fastapi import APIRouter, HTTPException, Depends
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
    """
    Handle RAG query requests from web or WhatsApp.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        # Validate user for web requests
        if request.source == "web" and not user:
            raise HTTPException(status_code=401, detail="Unauthorized")

        # Determine identifier for caching
        identifier = user["id"] if request.source == "web" else request.phone_number
        cache_key = normalize_cache_key(request.query, request.source, identifier)

        # Attempt to fetch from cache
        cached = await get_cache(cache_key)
        if cached:
            logger.info(f"Cache hit for {cache_key}")
            return QueryResponse(answer=cached["answer"], matches=cached["matches"])

        logger.info(f"Cache miss for {cache_key}")

        # Retrieve documents
        matches = await retriever.retrieve(request.query)
        if not matches:
            return QueryResponse(answer="No results found.", matches=[])

        # Generate answer
        answer = await generator.generate(
            request.query,
            matches,
            use_streaming=request.use_streaming
        )

        # Store chat in Supabase
        if request.source == "web":
            await store_chat_history(
                user_id=user["id"],
                phone_number=None,
                query=request.query,
                answer=answer,
                source="web"
            )
        elif request.source == "whatsapp":
            await store_chat_history(
                user_id=None,
                phone_number=request.phone_number,
                query=request.query,
                answer=answer,
                source="whatsapp"
            )
        else:
            raise HTTPException(status_code=400, detail="Invalid source")

        # Save to cache (answer + matches)
        await set_cache(cache_key, {"answer": answer, "matches": matches}, ttl=600)

        return QueryResponse(answer=answer, matches=matches)

    except Exception as e:
        logger.exception(f"Error processing query '{request.query}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
