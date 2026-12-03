from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    searchQuery: str = Field(min_length=1, max_length=12000)
    provider: str | None = Field(default=None, pattern="^(gemini|groq)$")


class HealthResponse(BaseModel):
    status: str
    message: str
    provider: str
