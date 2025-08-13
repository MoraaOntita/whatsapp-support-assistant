# FastAPI entry point
from fastapi import FastAPI
from dotenv import load_dotenv
import logging

from .api import router as rag_router

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s"
)

app = FastAPI(
    title="LagosMum AI Backend",
    version="1.0.0"
)

# Include routes
app.include_router(rag_router)

@app.get("/")
async def root():
    return {"message": "Welcome to the LagosMum AI Backend"}
