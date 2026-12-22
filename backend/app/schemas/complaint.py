from datetime import datetime

from pydantic import BaseModel, Field, field_validator


MAX_DESCRIPTION_WORDS = 150


class ComplaintCreate(BaseModel):
    assetId: str
    issueType: str
    description: str = Field(min_length=1)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    imageUrl: str = Field(min_length=1)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        description = value.strip()
        if len(description.split()) < 2:
            raise ValueError("Description must contain at least 2 words.")
        if len(description.split()) > MAX_DESCRIPTION_WORDS:
            raise ValueError(f"Description must not exceed {MAX_DESCRIPTION_WORDS} words.")
        return description


class ComplaintOut(BaseModel):
    id: str
    assetId: str
    citizenId: str
    issueType: str
    description: str
    aiStatus: str
    riskScore: float | None
    status: str
    submittedBy: str
    latitude: float
    longitude: float
    imageUrl: str | None
    createdAt: datetime
    workOrderId: str | None = None
