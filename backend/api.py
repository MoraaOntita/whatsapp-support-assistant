from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
import logging

from .models import QueryRequest, QueryResponse
from ai_layer.rag.config_loader import load_config
from ai_layer.rag.retrieval.retriever import LagosMumsRetriever
from ai_layer.rag.generation.generator import RAGGenerator
from .dependencies.supabase_client import store_chat_history, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()

# Load RAG config and initialize retriever + generator once at startup
config = load_config()
retriever = LagosMumsRetriever(config=config)
generator = RAGGenerator(config=config)


@router.post("/rag/query", response_model=QueryResponse)
async def rag_query(
    request: QueryRequest,
    user: Optional[dict] = Depends(get_current_user)  # optional, required only for "web"
):
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        # Retrieve relevant documents
        matches = await retriever.retrieve(request.query)
        if not matches:
            return QueryResponse(answer="No results found.", matches=[])

        # Generate context-aware answer
        answer = await generator.generate(
            request.query,
            matches,
            use_streaming=request.use_streaming
        )

        # Store chat history based on source
        if request.source == "web":
            if not user:
                raise HTTPException(status_code=401, detail="Authentication required for web requests")

            await store_chat_history(
                user_id=user["id"],
                phone_number=None,
                query=request.query,
                answer=answer,
                source="web"
            )

        elif request.source == "whatsapp":
            if not request.phone_number:
                raise HTTPException(status_code=400, detail="Phone number is required for WhatsApp requests")

            await store_chat_history(
                user_id=None,
                phone_number=request.phone_number,
                query=request.query,
                answer=answer,
                source="whatsapp"
            )

        else:
            raise HTTPException(status_code=400, detail="Invalid source")

        return QueryResponse(answer=answer, matches=matches)

    except Exception as e:
        logger.exception(f"Error processing query '{request.query}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/health")
async def health_check():
    return {"status": "ok"}
