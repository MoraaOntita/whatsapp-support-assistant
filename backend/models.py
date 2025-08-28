from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000, description="User's query")
    use_streaming: bool = False
    source: Literal["web", "whatsapp"]
    phone_number: Optional[str] = Field(
        None,
        pattern=r"^\+?[1-9]\d{1,14}$", # E.164 format
        description="Phone number in E.164 format (e.g., +1234567890)",
    ) 


class Match(BaseModel):
    id: str = Field(..., description="Unique identifier of the matched document")
    score: float = Field(..., ge=0.0, le=1.0, description="Similarity score (0–1)")
    text: str = Field(..., description="Extracted text passage")


class QueryResponse(BaseModel):
    answer: str = Field(..., description="Generated response")
    matches: List[Match] = Field(default_factory=list, description="List of matched documents")
