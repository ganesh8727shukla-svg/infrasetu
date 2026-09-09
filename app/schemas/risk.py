from datetime import datetime
from typing import Any

from pydantic import BaseModel


class RiskFactor(BaseModel):
    key: str
    label: str
    value: str
    score: float
    maxScore: float
    details: dict[str, Any] = {}


class RiskOut(BaseModel):
    assetId: str
    score: float
    level: str
    factors: list[RiskFactor]
    calculatedAt: datetime


class AlertOut(BaseModel):
    id: str
    assetId: str
    level: str
    riskScore: float
    issue: str
    aiConfidence: float | None
    recommendedAction: str
    createdAt: datetime
    resolved: bool
    workOrderId: str | None