from pydantic import BaseModel, Field, field_validator


class TranslationRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    source: str = Field(default="en", min_length=2, max_length=5)
    target: str = Field(min_length=2, max_length=5)

    @field_validator("source", "target")
    @classmethod
    def normalize_language_code(cls, value: str) -> str:
        return value.strip().lower()
