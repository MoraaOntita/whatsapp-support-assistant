from fastapi import APIRouter, HTTPException, Depends
from .models import QueryRequest, QueryResponse
import logging

from ai_layer.rag.config_loader import load_config
from ai_layer.rag.retrieval.retriever import LagosMumsRetriever
from ai_layer.rag.generation.generator import RAGGenerator

from .dependencies.supabase_client import store_chat_history, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()

config = load_config()
retriever = LagosMumsRetriever(config=config)
generator = RAGGenerator(config=config)


@router.post("/rag/query", response_model=QueryResponse)
async def rag_query(request: QueryRequest, user=Depends(get_current_user)):
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        # Retrieve relevant documents from Pinecone
        matches = await retriever.retrieve(request.query)
        if not matches:
            return QueryResponse(answer="No results found.", matches=[])

        # Generate context-aware answer
        answer = await generator.generate(
            request.query,
            matches,
            use_streaming=request.use_streaming
        )

        # Store chat history in Supabase asynchronously
        await store_chat_history(user["id"], request.query, answer)

        return QueryResponse(answer=answer, matches=matches)

    except Exception as e:
        logger.exception(f"Error processing query '{request.query}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/health")
async def health_check():
    return {"status": "ok"}
