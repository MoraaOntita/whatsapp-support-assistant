import logging
from fastapi import APIRouter

from .api.rag import router as rag_router
from .api.whatsapp import router as whatsapp_router

logger = logging.getLogger(__name__)
router = APIRouter()

# -----------------------------
# Include RAG routes
# -----------------------------
router.include_router(
    rag_router,
    prefix="/rag",
    tags=["RAG"]
)

# -----------------------------
# Include WhatsApp webhook routes
# -----------------------------
router.include_router(
    whatsapp_router,
    prefix="/whatsapp",
    tags=["WhatsApp"]
)

logger.info("API routes initialized successfully")
