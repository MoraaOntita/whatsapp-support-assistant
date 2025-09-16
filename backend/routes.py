import logging
from fastapi import APIRouter

from .api.rag import router as rag_router
from .api.whatsapp import router as whatsapp_router
from .api.web_auth import router as web_auth_router

logger = logging.getLogger(__name__)
router = APIRouter()

# -----------------------------
# Include Web Authentication routes
# -----------------------------
router.include_router(
    web_auth_router,
    prefix="/web",
    tags=["Web Auth"]
)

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
