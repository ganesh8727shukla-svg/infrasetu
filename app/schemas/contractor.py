from datetime import datetime

from pydantic import BaseModel, Field


class ContractorOut(BaseModel):
    id: str
    name: str
    licenseStatus: str
    licenseNumber: str | None
    licenseReviewedAt: datetime | None
    licenseReviewedBy: str | None
    licenseReviewNote: str | None
    district: str | None
    activeOrders: int
    completedOrders: int
    averageCompletionDays: float
    performanceScore: float
    verificationRate: float
    repeatDamageRate: float


class LicenseReviewRequest(BaseModel):
    licenseStatus: str = Field(pattern=r"^(ACTIVE|SUSPENDED|UNDER REVIEW)$")
    licenseNumber: str = Field(min_length=5, max_length=100)
    reviewNote: str = Field(min_length=10, max_length=1000)
