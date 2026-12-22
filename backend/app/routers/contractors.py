from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import Contractor, User, WorkOrder
from app.schemas.contractor import ContractorOut, LicenseReviewRequest
from app.services.contractor_metrics import calculate_metrics
from app.services.audit_service import audit

router = APIRouter(prefix="/contractors", tags=["Contractors"])


def serialize(c: Contractor, db: Session) -> ContractorOut:
    metrics = calculate_metrics(db, c.id)
    return ContractorOut(
        id=c.id, name=c.name, licenseStatus=c.license_status,
        licenseNumber=c.license_number, licenseReviewedAt=c.license_reviewed_at,
        licenseReviewedBy=c.license_reviewed_by, licenseReviewNote=c.license_review_note,
        district=c.district, activeOrders=metrics["activeOrders"],
        completedOrders=metrics["completedOrders"],
        averageCompletionDays=metrics["averageCompletionDays"],
        performanceScore=metrics["performanceScore"],
        verificationRate=metrics["verificationRate"],
        repeatDamageRate=metrics["repeatDamageRate"],
    )


@router.get("", response_model=list[ContractorOut])
def list_contractors(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    return [serialize(c, db) for c in db.scalars(select(Contractor).order_by(Contractor.name)).all()]


@router.get("/{contractor_id}", response_model=ContractorOut)
def get_contractor(
    contractor_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    c = db.get(Contractor, contractor_id)
    if not c:
        raise HTTPException(404, "Contractor not found")
    if user.role == "contractor" and c.user_id != user.id:
        raise HTTPException(403, "Not your contractor profile")
    if user.role not in {"admin", "contractor"}:
        raise HTTPException(403, "Insufficient permissions")
    return serialize(c, db)


@router.put("/{contractor_id}/license-review", response_model=ContractorOut)
def review_contractor_license(
    contractor_id: str,
    payload: LicenseReviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    contractor = db.get(Contractor, contractor_id)
    if not contractor:
        raise HTTPException(status_code=404, detail="Contractor not found")
    status = payload.licenseStatus
    number = payload.licenseNumber.strip().upper()
    note = payload.reviewNote.strip()
    if status == "ACTIVE" and len(number) < 5:
        raise HTTPException(status_code=422, detail="A registration or licence number is required before activation")
    previous = contractor.license_status
    contractor.license_number = number
    contractor.license_status = status
    contractor.license_reviewed_at = datetime.now(timezone.utc)
    contractor.license_reviewed_by = user.id
    contractor.license_review_note = note
    audit(
        db,
        actor_type="ADMIN",
        actor_id=user.id,
        event_type="CONTRACTOR_LICENSE_REVIEWED",
        description=f"Contractor licence review updated for {contractor.id}",
        system_decision=f"{previous} -> {status}",
        metadata={"licenseNumber": number, "status": status, "reviewNote": note},
    )
    db.commit()
    db.refresh(contractor)
    return serialize(contractor, db)
