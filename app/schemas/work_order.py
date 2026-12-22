from datetime import date, datetime
from pydantic import BaseModel


class WorkOrderCreate(BaseModel):
    assetId: str
    contractorId: str | None = None
    complaintId: str | None = None
    issue: str
    requiredAction: str
    priority: str = "Moderate"
    deadline: date | None = None


class WorkOrderUpdate(BaseModel):
    status: str | None = None
    contractorId: str | None = None
    deadline: date | None = None
    priority: str | None = None
    requiredAction: str | None = None
    beforeImage: str | None = None
    afterImage: str | None = None
    afterLatitude: float | None = None
    afterLongitude: float | None = None
    afterAccuracyM: float | None = None
    notes: str | None = None
    workQuantity: float | None = None
    workUnit: str | None = None
    actualMaterials: str | None = None
    plannedQuantity: float | None = None
    plannedUnit: str | None = None
    plannedMaterials: str | None = None
    quantityChecked: bool | None = None
    materialsChecked: bool | None = None
    inspectionStatus: str | None = None
    inspectionNote: str | None = None
    verificationStatus: str | None = None
    verificationConfidence: float | None = None
    verificationReason: str | None = None


class WorkOrderOut(BaseModel):
    id: str
    assetId: str
    complaintId: str | None
    contractorId: str | None
    issue: str
    requiredAction: str
    priority: str
    status: str
    riskScore: float | None
    createdAt: datetime
    deadline: date | None
    beforeImage: str | None
    afterImage: str | None
    afterLatitude: float | None = None
    afterLongitude: float | None = None
    afterAccuracyM: float | None = None
    afterCapturedAt: datetime | None = None
    afterSha256: str | None = None
    plannedQuantity: float | None = None
    plannedUnit: str | None = None
    plannedMaterials: str | None = None
    workQuantity: float | None = None
    workUnit: str | None = None
    actualMaterials: str | None = None
    quantityChecked: bool = False
    materialsChecked: bool = False
    inspectionRequired: bool = False
    inspectionStatus: str = "Not selected"
    inspectionNote: str | None = None
    inspectionBy: str | None = None
    inspectionAt: datetime | None = None
    paymentReadiness: str = "On hold"
    startedAt: datetime | None = None
    completedAt: datetime | None = None
    assetLatitude: float | None = None
    assetLongitude: float | None = None
    notes: str | None
    verificationStatus: str
    verificationConfidence: float | None
    verificationReason: str | None = None
    verificationBy: str | None = None
    verifiedAt: datetime | None = None
