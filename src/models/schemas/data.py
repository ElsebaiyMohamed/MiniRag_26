from typing import Any, Optional

from pydantic import BaseModel, Field


class ProcessRequest(BaseModel):
    chunker: Optional[str] = 'default'
    chunk_size: Optional[int] = 1000
    overlap_size: Optional[int] = 20
    do_reset: Optional[int] = 0

class RetrievedDocument(BaseModel):
    text: str
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)
