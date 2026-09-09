from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import Contractor, User, WorkOrder
from app.schemas.work_order import (
    WorkOrderCreate,
    WorkOrderOut,
    WorkOrderUpdate,
)
from app.services.audit_service import audit
from app.services.ids import new_id
from app.services.verification_service import verify_repair


router = APIRouter(
    prefix="/work-orders",
    tags=["Work Orders"],
)


def serialize(w: WorkOrder) -> WorkOrderOut:
    return WorkOrderOut(
        id=w.id,
        assetId=w.asset_id,
        complaintId=w.complaint_id,
        contractorId=w.contractor_id,
        issue=w.issue,
        requiredAction=w.required_action,
        priority=w.priority,
        status=w.status,
        riskScore=w.risk_score,
        createdAt=w.created_at,
        deadline=w.deadline,
        beforeImage=w.before_image,
        afterImage=w.after_image,
        notes=w.notes,
        verificationStatus=w.verification_status,
        verificationConfidence=w.verification_confidence,
    )


# ---------------------------------------------------------------------------
# LIST WORK ORDERS
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=list[WorkOrderOut],
)
def list_work_orders(
    status: str | None = None,
    priority: str | None = None,
    contractorId: str | None = Query(default=None),
    assetId: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(WorkOrder).order_by(
        WorkOrder.created_at.desc()
    )

    if user.role == "contractor":
        contractor = db.scalar(
            select(Contractor).where(
                Contractor.user_id == user.id
            )
        )

        if not contractor:
            return []

        stmt = stmt.where(
            WorkOrder.contractor_id == contractor.id
        )

    elif user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )

    elif contractorId:
        stmt = stmt.where(
            WorkOrder.contractor_id == contractorId
        )

    if status:
        stmt = stmt.where(
            WorkOrder.status == status
        )

    if priority:
        stmt = stmt.where(
            WorkOrder.priority == priority
        )

    if assetId:
        stmt = stmt.where(
            WorkOrder.asset_id == assetId
        )

    return [
        serialize(w)
        for w in db.scalars(stmt).all()
    ]


# ---------------------------------------------------------------------------
# GET SINGLE WORK ORDER
# ---------------------------------------------------------------------------

@router.get(
    "/{work_order_id}",
    response_model=WorkOrderOut,
)
def get_work_order(
    work_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    w = db.get(
        WorkOrder,
        work_order_id,
    )

    if not w:
        raise HTTPException(
            status_code=404,
            detail="Work order not found",
        )

    if user.role == "contractor":
        contractor = db.scalar(
            select(Contractor).where(
                Contractor.user_id == user.id
            )
        )

        if not contractor or w.contractor_id != contractor.id:
            raise HTTPException(
                status_code=403,
                detail="Work order is not assigned to you",
            )

    elif user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )

    return serialize(w)


# ---------------------------------------------------------------------------
# CREATE WORK ORDER
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=WorkOrderOut,
    status_code=201,
)
def create_work_order(
    payload: WorkOrderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles("admin")
    ),
):
    if (
        payload.contractorId
        and not db.get(
            Contractor,
            payload.contractorId,
        )
    ):
        raise HTTPException(
            status_code=404,
            detail="Contractor not found",
        )

    w = WorkOrder(
        id=new_id("WO"),
        asset_id=payload.assetId,
        complaint_id=payload.complaintId,
        contractor_id=payload.contractorId,
        issue=payload.issue,
        required_action=payload.requiredAction,
        priority=payload.priority,
        status="Pending",
        deadline=payload.deadline,
    )

    db.add(w)

    audit(
        db,
        actor_type="ADMIN",
        actor_id=user.id,
        event_type="WORK_ORDER_CREATED",
        description=f"Work order {w.id} created",
        asset_id=w.asset_id,
    )

    db.commit()
    db.refresh(w)

    return serialize(w)


# ---------------------------------------------------------------------------
# UPDATE WORK ORDER
# ---------------------------------------------------------------------------

@router.put(
    "/{work_order_id}",
    response_model=WorkOrderOut,
)
def update_work_order(
    work_order_id: str,
    payload: WorkOrderUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    w = db.get(
        WorkOrder,
        work_order_id,
    )

    if not w:
        raise HTTPException(
            status_code=404,
            detail="Work order not found",
        )

    # ------------------------------------------------------------------
    # PERMISSION CHECK
    # ------------------------------------------------------------------

    if user.role == "contractor":
        contractor = db.scalar(
            select(Contractor).where(
                Contractor.user_id == user.id
            )
        )

        if (
            not contractor
            or w.contractor_id != contractor.id
        ):
            raise HTTPException(
                status_code=403,
                detail="Work order is not assigned to you",
            )

        # Contractor can submit evidence, but cannot manually
        # determine the verification result.
        if (
            payload.verificationStatus is not None
            or payload.verificationConfidence is not None
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "Contractor cannot finalize verification"
                ),
            )

    elif user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )

    data = payload.model_dump(
        exclude_unset=True
    )

    # ------------------------------------------------------------------
    # STATUS UPDATE
    # ------------------------------------------------------------------

    if "status" in data:
        w.status = data["status"]

        if data["status"] == "In Progress":
            audit(
                db,
                actor_type="CONTRACTOR",
                actor_id=user.id,
                event_type="WORK_STARTED",
                description=f"{w.id} started",
                asset_id=w.asset_id,
            )

    # ------------------------------------------------------------------
    # REPAIR EVIDENCE
    # ------------------------------------------------------------------

    evidence_submitted = False

    if "beforeImage" in data:
        w.before_image = data["beforeImage"]
        evidence_submitted = True

    if "afterImage" in data:
        w.after_image = data["afterImage"]
        evidence_submitted = True

    if "notes" in data:
        w.notes = data["notes"]

    if evidence_submitted:
        w.verification_status = "Analysing"
        w.verification_confidence = None

        audit(
            db,
            actor_type="CONTRACTOR",
            actor_id=user.id,
            event_type="REPAIR_EVIDENCE_SUBMITTED",
            description=(
                f"Repair evidence submitted for {w.id}"
            ),
            asset_id=w.asset_id,
        )

        # --------------------------------------------------------------
        # Run automated verification only when both images exist.
        # --------------------------------------------------------------

        if w.before_image and w.after_image:

            try:
                verification = verify_repair(
                    before_image=w.before_image,
                    after_image=w.after_image,
                )

                w.verification_status = (
                    verification.status
                )

                w.verification_confidence = (
                    verification.confidence
                )

                audit(
                    db,
                    actor_type="AUTOMATED SYSTEM",
                    actor_id="AI-VERIFICATION",
                    event_type="REPAIR_VERIFICATION_COMPLETED",
                    description=(
                        f"Repair verification for {w.id}: "
                        f"{verification.status}"
                    ),
                    asset_id=w.asset_id,
                    system_decision=verification.reason,
                    metadata={
                        "workOrderId": w.id,
                        "verificationStatus": (
                            verification.status
                        ),
                        "verificationConfidence": (
                            verification.confidence
                        ),
                    },
                )

            except Exception as exc:
                # Verification failure should not destroy the
                # contractor's submitted evidence.
                w.verification_status = "Needs Review"
                w.verification_confidence = None

                audit(
                    db,
                    actor_type="AUTOMATED SYSTEM",
                    actor_id="AI-VERIFICATION",
                    event_type="REPAIR_VERIFICATION_ERROR",
                    description=(
                        f"Automated verification failed for "
                        f"{w.id}"
                    ),
                    asset_id=w.asset_id,
                    system_decision=str(exc),
                    metadata={
                        "workOrderId": w.id,
                    },
                )

    # ------------------------------------------------------------------
    # ADMIN VERIFICATION OVERRIDE
    # ------------------------------------------------------------------

    if user.role == "admin":

        if "verificationStatus" in data:
            w.verification_status = (
                data["verificationStatus"]
            )

        if "verificationConfidence" in data:
            w.verification_confidence = (
                data["verificationConfidence"]
            )

        if (
            "verificationStatus" in data
            or "verificationConfidence" in data
        ):
            audit(
                db,
                actor_type="ADMIN",
                actor_id=user.id,
                event_type="WORK_ORDER_VERIFIED",
                description=(
                    f"Admin verification updated for {w.id}"
                ),
                asset_id=w.asset_id,
                system_decision=(
                    f"Status: {w.verification_status}, "
                    f"Confidence: "
                    f"{w.verification_confidence}"
                ),
            )

    # ------------------------------------------------------------------
    # SAVE
    # ------------------------------------------------------------------

    db.commit()
    db.refresh(w)

    return serialize(w)