from datetime import date, datetime, timedelta, timezone
import math
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2 import functions as geofunc
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import Alert, Asset, Complaint, Contractor, Upload, User, WorkOrder
from app.schemas.work_order import (
    WorkOrderCreate,
    WorkOrderOut,
    WorkOrderUpdate,
)
from app.services.audit_service import audit
from app.services.ids import new_id
from app.services.verification_service import verify_repair
from app.services.contractor_metrics import persist_metrics


router = APIRouter(
    prefix="/work-orders",
    tags=["Work Orders"],
)


def asset_coordinates(db: Session, asset_id: str) -> tuple[float, float]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Work-order asset not found")
    # Passing the loaded Geography value mirrors the existing asset serializer.
    # The class-level ST_X(Asset.geom) expression is emitted as ST_X(geography),
    # which PostGIS does not define.
    longitude, latitude = db.execute(
        select(geofunc.ST_X(asset.geom), geofunc.ST_Y(asset.geom))
    ).one()
    return float(latitude), float(longitude)


def distance_km(latitude: float, longitude: float, other_latitude: float, other_longitude: float) -> float:
    radians = math.radians
    lat_delta = radians(other_latitude - latitude)
    lon_delta = radians(other_longitude - longitude)
    arc = math.sin(lat_delta / 2) ** 2 + math.cos(radians(latitude)) * math.cos(radians(other_latitude)) * math.sin(lon_delta / 2) ** 2
    return 6371 * 2 * math.atan2(math.sqrt(arc), math.sqrt(1 - arc))


def serialize(w: WorkOrder, db: Session, include_asset_coords: bool = True) -> WorkOrderOut:
    asset_latitude, asset_longitude = asset_coordinates(db, w.asset_id) if include_asset_coords else (None, None)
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
        afterLatitude=w.after_latitude,
        afterLongitude=w.after_longitude,
        afterAccuracyM=w.after_accuracy_m,
        afterCapturedAt=w.after_captured_at,
        afterSha256=w.after_sha256,
        plannedQuantity=w.planned_quantity, plannedUnit=w.planned_unit, plannedMaterials=w.planned_materials,
        workQuantity=w.work_quantity, workUnit=w.work_unit, actualMaterials=w.actual_materials,
        quantityChecked=w.quantity_checked, materialsChecked=w.materials_checked,
        inspectionRequired=w.inspection_required, inspectionStatus=w.inspection_status,
        inspectionNote=w.inspection_note, inspectionBy=w.inspection_by, inspectionAt=w.inspection_at,
        paymentReadiness=w.payment_readiness,
        startedAt=w.started_at,
        completedAt=w.completed_at,
        assetLatitude=asset_latitude,
        assetLongitude=asset_longitude,
        notes=w.notes,
        verificationStatus=w.verification_status,
        verificationConfidence=w.verification_confidence,
        verificationReason=w.verification_reason,
        verificationBy=w.verification_by, verifiedAt=w.verified_at,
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
        serialize(w, db, include_asset_coords=False)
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

    return serialize(w, db)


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
    complaint = None
    if payload.complaintId:
        complaint = db.get(Complaint, payload.complaintId)
        if not complaint:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if complaint.asset_id != payload.assetId:
            raise HTTPException(
                status_code=422,
                detail="Complaint and work order must reference the same asset",
            )
        if complaint.work_order_id:
            raise HTTPException(
                status_code=409,
                detail="A work order already exists for this complaint",
            )

    if payload.contractorId:
        assigned_contractor = db.get(Contractor, payload.contractorId)
        if not assigned_contractor:
            raise HTTPException(status_code=404, detail="Contractor not found")
        if assigned_contractor.license_status != "ACTIVE" or not assigned_contractor.license_number:
            raise HTTPException(status_code=409, detail="Only a contractor with an officer-approved licence can receive work")

    inspection_required = payload.priority in {"Critical", "High"} or secrets.randbelow(100) < 15
    w = WorkOrder(
        id=new_id("WO"),
        asset_id=payload.assetId,
        complaint_id=payload.complaintId,
        contractor_id=payload.contractorId,
        issue=payload.issue,
        required_action=payload.requiredAction,
        priority=payload.priority,
        status="Assigned" if payload.contractorId else "Pending",
        deadline=payload.deadline,
        inspection_required=inspection_required,
        inspection_status="Required" if inspection_required else "Not selected",
    )

    db.add(w)
    db.flush()
    if w.inspection_required:
        audit(db, actor_type="AUTOMATED SYSTEM", actor_id="SITE-INSPECTION-SAMPLER", event_type="SITE_INSPECTION_SAMPLED", description=f"Work order {w.id} selected for an independent site inspection", asset_id=w.asset_id, system_decision="Priority rule" if w.priority in {"Critical", "High"} else "15% random sample")

    if complaint:
        complaint.work_order_id = w.id
        complaint.status = "Work Order Created"

    audit(
        db,
        actor_type="ADMIN",
        actor_id=user.id,
        event_type="WORK_ORDER_CREATED",
        description=f"Work order {w.id} created",
        asset_id=w.asset_id,
    )

    db.flush()
    if w.contractor_id:
        contractor = db.get(Contractor, w.contractor_id)
        if contractor:
            persist_metrics(db, contractor)
    db.commit()
    db.refresh(w)

    return serialize(w, db)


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

    data = payload.model_dump(exclude_unset=True)
    if w.status == "Completed" and (
        any(key in data for key in {"contractorId", "deadline", "priority", "requiredAction"})
        or ("status" in data and data["status"] != "Exception Review")
    ):
        raise HTTPException(
            status_code=409,
            detail="Reopen the completed work order for follow-up before changing it",
        )

    # ------------------------------------------------------------------
    # PERMISSION CHECK
    # ------------------------------------------------------------------
    admin_only_fields = {"plannedQuantity", "plannedUnit", "plannedMaterials", "quantityChecked", "materialsChecked", "inspectionStatus", "inspectionNote"}
    if user.role != "admin" and any(key in data for key in admin_only_fields):
        raise HTTPException(status_code=403, detail="Only an officer can set work scope checks or record a site inspection")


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

        if contractor.license_status != "ACTIVE" or not contractor.license_number:
            raise HTTPException(status_code=403, detail="Your contractor licence is awaiting officer verification")

        if "beforeImage" in data:
            raise HTTPException(status_code=403, detail="Before evidence is stored with the work order and cannot be replaced by a contractor")

        if any(key in data for key in {
            "contractorId", "deadline", "priority", "requiredAction",
            "verificationStatus", "verificationConfidence", "verificationReason",
        }):
            raise HTTPException(
                status_code=403,
                detail="Contractors cannot change assignment or verification decisions",
            )

        if "status" in data and data["status"] != "In Progress":
            raise HTTPException(
                status_code=403,
                detail="Contractors can only start an assigned work order",
            )

        if "status" in data and w.status not in {"Assigned", "In Progress", "Exception Review"}:
            raise HTTPException(
                status_code=409,
                detail="This work order is not ready to start",
            )

        if "afterImage" in data and w.status != "In Progress":
            raise HTTPException(
                status_code=409,
                detail="Start the work order before submitting repair evidence",
            )

        if any(key in data for key in {"afterLatitude", "afterLongitude", "afterAccuracyM"}) and "afterImage" not in data:
            raise HTTPException(status_code=422, detail="Location metadata must accompany a new after photo")

        if "afterImage" in data:
            if payload.workQuantity is None or payload.workQuantity <= 0 or not (payload.workUnit or "").strip():
                raise HTTPException(status_code=422, detail="Enter the completed quantity and its unit")
            if len((payload.actualMaterials or "").strip()) < 5:
                raise HTTPException(status_code=422, detail="List the materials used for this repair")
            if not w.before_image:
                raise HTTPException(status_code=409, detail="Stored before-repair evidence is missing; an officer must resolve this work order")
            latitude = data.get("afterLatitude")
            longitude = data.get("afterLongitude")
            accuracy = data.get("afterAccuracyM")
            if latitude is None or longitude is None or accuracy is None:
                raise HTTPException(status_code=422, detail="Capture the after photo with precise site location enabled")
            if accuracy < 0 or accuracy > 250:
                raise HTTPException(status_code=422, detail="Location accuracy must be 250 metres or better")
            upload = db.scalar(select(Upload).where(Upload.url == data["afterImage"], Upload.uploaded_by == user.id))
            if not upload or not upload.sha256:
                raise HTTPException(status_code=422, detail="The after photo must be uploaded by this contractor before submission")
            uploaded_at = upload.created_at
            if uploaded_at.tzinfo is None:
                uploaded_at = uploaded_at.replace(tzinfo=timezone.utc)
            age = datetime.now(timezone.utc) - uploaded_at
            if age < timedelta(seconds=0) or age > timedelta(minutes=15):
                raise HTTPException(status_code=409, detail="Capture and upload a fresh after photo within 15 minutes")
            asset_latitude, asset_longitude = asset_coordinates(db, w.asset_id)
            evidence_distance_km = distance_km(latitude, longitude, asset_latitude, asset_longitude)
            asset = db.get(Asset, w.asset_id)
            match_limit_km = 2.0
            if asset and asset.type.lower() in {"road", "highway"}:
                match_limit_km = max(2.0, min(25.0, float(asset.length_km or 0.0) / 2 + 1.0))
            if evidence_distance_km > match_limit_km:
                raise HTTPException(status_code=409, detail=f"Captured location is {evidence_distance_km:.1f} km from the assigned asset (allowed radius {match_limit_km:.1f} km). Move to the work site and capture the after photo again.")
            reused = db.scalar(select(WorkOrder.id).where(WorkOrder.after_sha256 == upload.sha256, WorkOrder.id != w.id).limit(1))
            if reused:
                raise HTTPException(status_code=409, detail="This exact photo was already used as repair evidence for another work order. Capture a new after photo at this site.")
            before_upload_hash = db.scalar(select(Upload.sha256).where(Upload.url == w.before_image))
            if before_upload_hash and before_upload_hash == upload.sha256:
                raise HTTPException(status_code=409, detail="The after photo is identical to the stored before photo. Capture the repaired site again.")
            w.after_latitude = latitude
            w.after_longitude = longitude
            w.after_accuracy_m = accuracy
            w.after_captured_at = uploaded_at
            w.after_sha256 = upload.sha256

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

    if user.role == "admin" and "contractorId" in data:
        contractor_id = data["contractorId"]
        contractor = db.get(Contractor, contractor_id) if contractor_id else None
        if contractor_id and not contractor:
            raise HTTPException(status_code=404, detail="Contractor not found")
        previous_contractor_id = w.contractor_id
        if contractor and previous_contractor_id != contractor_id and (contractor.license_status != "ACTIVE" or not contractor.license_number):
            raise HTTPException(status_code=409, detail="Only a contractor with an officer-approved licence can receive work")
        if previous_contractor_id != contractor_id:
            w.contractor_id = contractor_id
            w.status = "Assigned" if contractor_id else "Pending"
            audit(
                db,
                actor_type="ADMIN",
                actor_id=user.id,
                event_type="CONTRACTOR_ASSIGNED" if contractor_id else "CONTRACTOR_UNASSIGNED",
                description=(
                    f"Contractor {contractor_id} assigned to {w.id}"
                    if contractor_id else f"Contractor removed from {w.id}"
                ),
                asset_id=w.asset_id,
                system_decision=contractor_id or "Unassigned",
            )

    if user.role == "admin":
        if "deadline" in data:
            w.deadline = data["deadline"]
        if "priority" in data:
            w.priority = data["priority"]
            if w.priority in {"Critical", "High"}:
                w.inspection_required = True
                if w.inspection_status not in {"Passed", "Failed"}:
                    w.inspection_status = "Required"
        if "requiredAction" in data:
            w.required_action = data["requiredAction"]

    # ------------------------------------------------------------------
    # STATUS UPDATE
    # ------------------------------------------------------------------

    if "status" in data:
        requested_status = data["status"]
        previous_status = w.status
        if user.role == "admin":
            if requested_status not in {"Pending", "Assigned", "Exception Review"}:
                raise HTTPException(status_code=422, detail="Use verification review to close a work order")
            if requested_status == "Assigned" and not w.contractor_id:
                raise HTTPException(status_code=422, detail="Assign a contractor before setting this order to Assigned")
        w.status = requested_status

        if requested_status == "In Progress":
            if previous_status != "In Progress":
                w.started_at = datetime.now(timezone.utc)
            audit(
                db,
                actor_type="CONTRACTOR",
                actor_id=user.id,
                event_type="WORK_STARTED",
                description=f"{w.id} started",
                asset_id=w.asset_id,
            )
        elif user.role == "admin" and requested_status == "Exception Review":
            w.payment_readiness = "On hold"
            w.completed_at = None
            w.verification_by = None
            w.verified_at = None
            if w.complaint:
                w.complaint.status = "Work Order Created"
            audit(
                db,
                actor_type="ADMIN",
                actor_id=user.id,
                event_type="WORK_ORDER_REOPENED",
                description=f"Work order {w.id} reopened for follow-up",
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
    if "afterImage" in data and user.role == "contractor":
        w.work_quantity = payload.workQuantity
        w.work_unit = payload.workUnit.strip()
        w.actual_materials = payload.actualMaterials.strip()
        w.quantity_checked = False
        w.materials_checked = False
        w.inspection_status = "Required" if w.inspection_required else "Not selected"
        w.inspection_note = None
        w.inspection_by = None
        w.inspection_at = None
        w.payment_readiness = "On hold"
        w.verification_by = None
        w.verified_at = None
    if user.role == "admin":
        if "plannedQuantity" in data:
            w.planned_quantity = data["plannedQuantity"]
        if "plannedUnit" in data:
            w.planned_unit = (data["plannedUnit"] or "").strip() or None
        if "plannedMaterials" in data:
            w.planned_materials = (data["plannedMaterials"] or "").strip() or None
        if "quantityChecked" in data:
            w.quantity_checked = bool(data["quantityChecked"])
        if "materialsChecked" in data:
            w.materials_checked = bool(data["materialsChecked"])
        if w.quantity_checked and (w.planned_quantity is None or w.planned_quantity <= 0 or not w.planned_unit or w.work_quantity is None or not w.work_unit):
            raise HTTPException(status_code=422, detail="Enter both planned and reported quantities and units before checking quantities")
        if w.quantity_checked and w.planned_unit.casefold() != w.work_unit.casefold():
            raise HTTPException(status_code=409, detail="Planned and reported quantity units do not match")
        if w.materials_checked and (not w.planned_materials or not w.actual_materials):
            raise HTTPException(status_code=422, detail="Enter planned and reported materials before checking materials")
        if any(key in data for key in {"plannedQuantity", "plannedUnit", "plannedMaterials"}):
            audit(db, actor_type="ADMIN", actor_id=user.id, event_type="WORK_SCOPE_UPDATED", description=f"Approved work scope updated for {w.id}", asset_id=w.asset_id, metadata={"plannedQuantity": w.planned_quantity, "plannedUnit": w.planned_unit, "plannedMaterials": w.planned_materials})

    if evidence_submitted:
        w.status = "Verification"
        w.verification_status = "Analysing"
        w.verification_confidence = None
        w.verification_reason = None

        audit(
            db,
            actor_type="CONTRACTOR",
            actor_id=user.id,
            event_type="REPAIR_EVIDENCE_SUBMITTED",
            description=(
                f"Repair evidence submitted for {w.id}"
            ),
            asset_id=w.asset_id,
            metadata=({"sha256": w.after_sha256, "latitude": w.after_latitude, "longitude": w.after_longitude, "accuracyM": w.after_accuracy_m, "distanceToAssetKm": round(evidence_distance_km, 3), "workQuantity": w.work_quantity, "workUnit": w.work_unit, "actualMaterials": w.actual_materials} if user.role == "contractor" and "afterImage" in data else None),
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
                w.verification_reason = verification.reason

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
                w.verification_reason = "Automated verification could not complete. An authorized reviewer must inspect the submitted evidence."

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

    if user.role == "admin" and "inspectionStatus" in data:
        inspection_status = data["inspectionStatus"]
        inspection_note = (data.get("inspectionNote") or "").strip()
        if not w.inspection_required:
            raise HTTPException(status_code=409, detail="This work order was not selected for a site inspection")
        if w.status not in {"Verification", "Exception Review"}:
            raise HTTPException(status_code=409, detail="Record the site inspection after contractor evidence is submitted")
        if inspection_status not in {"Passed", "Failed"} or len(inspection_note) < 10:
            raise HTTPException(status_code=422, detail="Choose Passed or Failed and record an inspection note of at least 10 characters")
        w.inspection_status = inspection_status
        w.inspection_note = inspection_note
        w.inspection_by = user.id
        w.inspection_at = datetime.now(timezone.utc)
        if inspection_status == "Failed":
            w.status = "Exception Review"
            w.verification_status = "Needs Review"
            w.payment_readiness = "On hold"
        audit(db, actor_type="ADMIN", actor_id=user.id, event_type=f"SITE_INSPECTION_{inspection_status.upper()}", description=f"Independent site inspection {inspection_status.lower()} for {w.id}", asset_id=w.asset_id, system_decision=inspection_note, metadata={"workOrderId": w.id})

    # ------------------------------------------------------------------
    # ADMIN VERIFICATION OVERRIDE
    # ------------------------------------------------------------------

    if user.role == "admin":

        if "verificationStatus" in data:
            decision = data["verificationStatus"]
            if decision not in {"Verified", "Rejected", "Needs Review"}:
                raise HTTPException(status_code=422, detail="Unsupported verification decision")
            if decision == "Verified" and not (w.before_image and w.after_image):
                raise HTTPException(status_code=409, detail="Before and after evidence are required before approval")
            if decision == "Verified" and not (w.after_sha256 and w.after_captured_at and w.after_latitude is not None and w.after_longitude is not None):
                raise HTTPException(status_code=409, detail="Fresh after evidence with server upload hash and site location is required before approval")
            if decision == "Verified" and (not w.quantity_checked or not w.materials_checked):
                raise HTTPException(status_code=409, detail="An officer must check reported quantities and materials against the approved work scope before verification")
            if decision == "Verified" and w.inspection_required and w.inspection_status != "Passed":
                raise HTTPException(status_code=409, detail="A sampled work order requires a passed independent site inspection before verification")
            if decision == "Verified" and w.inspection_required and w.inspection_by == user.id:
                raise HTTPException(status_code=409, detail="A different officer must review and approve a sampled work order after the site inspection")
            if decision == "Verified" and len((payload.verificationReason or "").strip()) < 10:
                raise HTTPException(status_code=422, detail="Add a review note describing the photo and site checks before approval")
            w.verification_status = (
                decision
            )
            w.verification_by = user.id
            w.verified_at = datetime.now(timezone.utc)
            if decision == "Verified":
                w.status = "Completed"
                w.payment_readiness = "Ready for finance review"
                w.completed_at = datetime.now(timezone.utc)
                if w.complaint:
                    w.complaint.status = "Resolved"
                if w.asset:
                    w.asset.status = "Operational"
                    w.asset.last_inspection = date.today()
                for alert in db.scalars(select(Alert).where(Alert.work_order_id == w.id)).all():
                    alert.resolved = True
            elif decision == "Rejected":
                w.payment_readiness = "On hold"
                w.completed_at = None
                w.status = "Exception Review"
                if w.complaint:
                    w.complaint.status = "Work Order Created"
            else:
                w.payment_readiness = "On hold"
                w.completed_at = None
                w.status = "Verification"

        if "verificationConfidence" in data:
            w.verification_confidence = (
                data["verificationConfidence"]
            )

        if "verificationReason" in data:
            w.verification_reason = data["verificationReason"]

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
                    f"{w.verification_confidence}; "
                    f"Reason: {w.verification_reason or 'No review note'}"
                ),
                metadata={"quantityChecked": w.quantity_checked, "materialsChecked": w.materials_checked, "inspectionRequired": w.inspection_required, "inspectionStatus": w.inspection_status, "inspectionBy": w.inspection_by, "verifiedBy": w.verification_by, "verifiedAt": w.verified_at.isoformat() if w.verified_at else None, "paymentReadiness": w.payment_readiness},
            )

    # ------------------------------------------------------------------
    # SAVE
    # ------------------------------------------------------------------

    db.flush()
    if w.contractor_id:
        contractor = db.get(Contractor, w.contractor_id)
        if contractor:
            persist_metrics(db, contractor)
    db.commit()
    db.refresh(w)

    return serialize(w, db)
