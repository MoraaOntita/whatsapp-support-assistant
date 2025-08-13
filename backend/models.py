# Pydantic request/response models
from pydantic import BaseModel
from typing import List, Any


class QueryRequest(BaseModel):
    query: str
    use_streaming: bool = False


class Match(BaseModel):
    id: str
    score: float
    text: str


class QueryResponse(BaseModel):
    answer: str
    matches: List[Any]  # can later be refined to List[Match]
