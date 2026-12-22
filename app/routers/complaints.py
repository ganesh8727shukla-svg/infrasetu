from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2 import functions as geofunc
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import Complaint, User, Asset, Upload
from app.schemas.complaint import ComplaintCreate, ComplaintOut
from app.services.audit_service import audit
from app.services.geo import point
from app.services.ai_service import resolve_image_source, validate_report_image
from app.services.ids import new_id
from app.services.pipeline_service import run_complaint_pipeline

import traceback
from hashlib import sha256
from pathlib import Path


router = APIRouter(prefix="/complaints", tags=["Complaints"])


def serialize(db: Session, c: Complaint) -> ComplaintOut:
    """
    Convert database Complaint into frontend ComplaintOut.
    """

    lon, lat = db.execute(
        select(
            geofunc.ST_X(c.geom),
            geofunc.ST_Y(c.geom),
        )
    ).one()

    return ComplaintOut(
        id=c.id,
        assetId=c.asset_id,
        citizenId=c.citizen_id,
        issueType=c.issue_type,
        description=c.description,
        aiStatus=c.ai_status,
        riskScore=c.risk_score,
        status=c.status,
        submittedBy=c.citizen.name,
        latitude=float(lat),
        longitude=float(lon),
        imageUrl=c.image_url,
        createdAt=c.created_at,
        workOrderId=c.work_order_id,
    )


# ---------------------------------------------------------------------------
# LIST COMPLAINTS
# ---------------------------------------------------------------------------

@router.get("", response_model=list[ComplaintOut])
def list_complaints(
    status: str | None = None,
    citizenId: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Complaint).order_by(
        Complaint.created_at.desc()
    )

    if user.role == "citizen":
        stmt = stmt.where(
            Complaint.citizen_id == user.id
        )

    elif user.role == "admin":
        if citizenId:
            stmt = stmt.where(
                Complaint.citizen_id == citizenId
            )

    else:
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )

    if status:
        stmt = stmt.where(
            Complaint.status == status
        )

    complaints = db.scalars(stmt).all()

    return [
        serialize(db, complaint)
        for complaint in complaints
    ]


# ---------------------------------------------------------------------------
# GET SINGLE COMPLAINT
# ---------------------------------------------------------------------------

@router.get(
    "/{complaint_id}",
    response_model=ComplaintOut,
)
def get_complaint(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    complaint = db.get(
        Complaint,
        complaint_id,
    )

    if not complaint:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found",
        )

    if (
        user.role == "citizen"
        and complaint.citizen_id != user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="Not your complaint",
        )

    if user.role not in {
        "admin",
        "citizen",
    }:
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )

    return serialize(
        db,
        complaint,
    )


# ---------------------------------------------------------------------------
# CREATE COMPLAINT
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=ComplaintOut,
    status_code=201,
)
def create_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles("citizen")
    ),
):
    """
    Create a citizen complaint.

    IMPORTANT:
    The complaint is committed BEFORE the automated pipeline runs.
    Therefore, if the AI/risk/work-order pipeline has an internal error,
    the citizen's report is still safely stored.
    """

    # ---------------------------------------------------------------
    # Validate asset
    # ---------------------------------------------------------------

    asset = db.get(
        Asset,
        payload.assetId,
    )

    if not asset:
        raise HTTPException(
            status_code=404,
            detail="Asset not found",
        )

    image_hash = None
    if payload.imageUrl:
        uploaded_image = db.scalar(
            select(Upload).where(
                Upload.url == payload.imageUrl,
                Upload.uploaded_by == user.id,
            )
        )
        if not uploaded_image:
            raise HTTPException(
                status_code=422,
                detail="Upload the image through this account before submitting the report.",
            )

        image_source = resolve_image_source(payload.imageUrl)
        image_path = Path(image_source)
        if not image_path.is_file():
            raise HTTPException(
                status_code=422,
                detail="The uploaded image is no longer available. Please choose it again.",
            )

        validation = validate_report_image(image_source, payload.issueType)
        if validation["status"] == "not_relevant":
            raise HTTPException(status_code=422, detail=validation["message"])
        image_hash = sha256(image_path.read_bytes()).hexdigest()

    # ---------------------------------------------------------------
    # Create complaint
    # ---------------------------------------------------------------

    complaint = Complaint(
        id=new_id("CMP"),
        asset_id=payload.assetId,
        citizen_id=user.id,
        issue_type=payload.issueType,
        description=payload.description.strip(),
        geom=point(
            payload.longitude,
            payload.latitude,
        ),
        image_url=payload.imageUrl,
        image_sha256=image_hash,
        ai_status="Pending",
        risk_score=None,
        status="Reported",
    )

    try:
        db.add(complaint)

        # Flush so ID/database values exist.
        db.flush()

        # -----------------------------------------------------------
        # SAVE THE COMPLAINT FIRST
        # -----------------------------------------------------------

        db.commit()
        db.refresh(complaint)

    except Exception as exc:
        db.rollback()

        print("\n========================================")
        print("COMPLAINT CREATION FAILED")
        print("========================================")
        print(str(exc))
        traceback.print_exc()
        print("========================================\n")

        raise HTTPException(
            status_code=500,
            detail=f"Unable to save complaint: {exc}",
        )

    # ---------------------------------------------------------------
    # RUN AUTOMATED PIPELINE
    # ---------------------------------------------------------------
    #
    # This is intentionally AFTER the first commit.
    #
    # If AI/risk/work-order processing fails, the complaint remains
    # saved instead of returning a failed submission to the citizen.
    # ---------------------------------------------------------------

    try:
        run_complaint_pipeline(
            db,
            complaint,
        )

        audit(
            db,
            actor_type="AUTOMATED SYSTEM",
            actor_id="AI-ENGINE",
            event_type="COMPLAINT_PIPELINE_COMPLETED",
            description=(
                f"Complaint {complaint.id} processed"
            ),
            asset_id=complaint.asset_id,
            system_decision=(
                "AI -> RISK -> WORK ORDER"
            ),
            metadata={
                "complaintId": complaint.id,
                "risk": complaint.risk_score,
            },
        )

        db.commit()
        db.refresh(complaint)

        print(
            f"[complaints] Pipeline completed successfully "
            f"for {complaint.id}"
        )

    except Exception as exc:
        # -----------------------------------------------------------
        # Pipeline failure must NOT delete the complaint.
        # -----------------------------------------------------------

        db.rollback()

        print("\n========================================")
        print(
            f"[complaints] PIPELINE ERROR for {complaint.id}"
        )
        print("========================================")
        print(str(exc))
        traceback.print_exc()
        print("========================================\n")

        # Reload the already-committed complaint.
        complaint = db.get(
            Complaint,
            complaint.id,
        )

        if not complaint:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Complaint was created but could "
                    "not be reloaded."
                ),
            )

    return serialize(
        db,
        complaint,
    )