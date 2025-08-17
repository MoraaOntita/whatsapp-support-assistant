from pydantic import BaseModel
from typing import List, Any, Optional

class QueryRequest(BaseModel):
    query: str
    use_streaming: bool = False
    source: str  # "web" | "whatsapp"
    phone_number: Optional[str] = None  # only for whatsapp users

class Match(BaseModel):
    id: str
    score: float
    text: str

class QueryResponse(BaseModel):
    answer: str
    matches: List[Any]  # can later be refined to List[Match]
