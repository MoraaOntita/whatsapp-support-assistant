# backend/main.py
from fastapi import FastAPI
from dotenv import load_dotenv
import logging

from .api import router as rag_router
from .dependencies.cache import get_redis, redis_client

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s"
)

app = FastAPI(
    title="LagosMum AI Backend",
    version="1.0.0"
)


@app.on_event("startup")
async def startup_event():
    logging.info("Starting LagosMum AI Backend...")
    # Warm up Redis connection
    try:
        r = await get_redis()
        await r.ping()
        logging.info("Redis connection established")
    except Exception as e:
        logging.error(f"Failed to connect to Redis: {e}")


@app.on_event("shutdown")
async def shutdown_event():
    logging.info("Shutting down LagosMum AI Backend...")
    global redis_client
    if redis_client:
        try:
            await redis_client.close()
            logging.info("Redis connection closed")
        except Exception as e:
            logging.error(f"Error closing Redis: {e}")


# Include routes
app.include_router(rag_router)

@app.get("/")
async def root():
    return {"message": "Welcome to the LagosMum AI Backend"}

@app.get("/health")
async def health_check():
    return {"status": "ok"}
