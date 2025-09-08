from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import os
import sys
import logging
from contextlib import asynccontextmanager

from .routes import router as api_router
from .dependencies.cache import get_redis

# Load environment variables
load_dotenv()

# -----------------------------
# Logging
# -----------------------------
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("backend")

# -----------------------------
# Validate critical environment variables
# -----------------------------
required_env_vars = [
    "OPENAI_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_KEY",
    "SUPABASE_ANON_KEY",
]

missing = [var for var in required_env_vars if not os.getenv(var)]
if missing:
    raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")

# -----------------------------
# Lifespan context for startup/shutdown
# -----------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting LagosMum AI Backend...")

    # Initialize Redis client
    redis_client = None
    try:
        redis_client = await get_redis()
        await redis_client.ping()
        logger.info("Redis connected successfully")
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        raise

    yield  # Application runs here

    # Shutdown
    if redis_client:
        await redis_client.close()
        logger.info("Redis client closed")

# -----------------------------
# FastAPI App
# -----------------------------
app = FastAPI(
    title="LagosMum AI Backend",
    version="1.0.0",
    lifespan=lifespan
)

# -----------------------------
# Middleware
# -----------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # adjust for frontend domains in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# Include all API routes
# -----------------------------
app.include_router(api_router)

# -----------------------------
# Root / health endpoints
# -----------------------------
@app.get("/")
async def root():
    return {"message": "Welcome to the LagosMum AI Backend"}

@app.get("/health")
async def health_check():
    return {"status": "ok"}
