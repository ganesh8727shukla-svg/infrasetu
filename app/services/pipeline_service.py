from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    Complaint,
    WorkOrder,
    Contractor,
)
from app.services.ai_service import analyze_image
from app.services.risk_service import calculate_asset_risk
from app.services.recommendation_service import (
    generate_recommendation,
)
from app.services.ids import new_id


def run_complaint_pipeline(
    db: Session,
    complaint: Complaint,
):
    """
    Complete server-side complaint processing pipeline.

    Flow:

        Complaint
            ↓
        Real YOLO AI analysis
            ↓
        Risk calculation
            ↓
        Recommendation
            ↓
        Alert / Work Order
            ↓
        Contractor assignment
            ↓
        Complaint status

    The AI model is NOT hardcoded here.
    `analyze_image()` calls the actual YOLO model.

    Work-order lifecycle:

        No contractor available
            → Pending

        Contractor assigned
            → Assigned

        Contractor starts work
            → In Progress

        Repair evidence submitted
            → Verification

        AI verification succeeds
            → Completed
    """

    # ------------------------------------------------------------------
    # 1. START AI PROCESSING
    # ------------------------------------------------------------------

    complaint.ai_status = "Analysing"
    db.flush()

    detections = []

    # ------------------------------------------------------------------
    # 2. RUN ACTUAL YOLO MODEL
    # ------------------------------------------------------------------

    if complaint.image_url:
        detections = analyze_image(
            db,
            asset_id=complaint.asset_id,
            image_url=complaint.image_url,
            complaint_id=complaint.id,
        )

        db.flush()

    # ------------------------------------------------------------------
    # 3. AI COMPLETE
    # ------------------------------------------------------------------

    complaint.ai_status = "Completed"
    db.flush()

    # ------------------------------------------------------------------
    # 4. CALCULATE RISK
    # ------------------------------------------------------------------

    risk = calculate_asset_risk(
        db,
        complaint.asset,
    )

    db.flush()

    complaint.risk_score = risk.score

    # ------------------------------------------------------------------
    # 5. GENERATE RECOMMENDATION
    # ------------------------------------------------------------------

    recommendation = generate_recommendation(
        risk_score=float(risk.score),
        risk_level=risk.level,
        detections=detections,
    )

    # ------------------------------------------------------------------
    # 6. FIND AVAILABLE CONTRACTOR
    # ------------------------------------------------------------------

    contractor = db.execute(
        select(Contractor)
        .order_by(
            Contractor.active_orders.asc()
        )
        .limit(1)
    ).scalar_one_or_none()

    # ------------------------------------------------------------------
    # 7. CREATE WORK ORDER FOR HIGH / CRITICAL RISK
    # ------------------------------------------------------------------

    work_order = None

    if risk.score >= 50:

        # --------------------------------------------------------------
        # Determine deadline from recommendation
        # --------------------------------------------------------------

        deadline = (
            date.today()
            + timedelta(
                days=recommendation.deadline_days
            )
        )

        # --------------------------------------------------------------
        # Determine initial work-order state.
        #
        # If a contractor was successfully selected, the order is
        # already assigned and should not remain in "Pending".
        #
        # If no contractor is available, keep it Pending so that
        # government administrators can assign it later.
        # --------------------------------------------------------------

        initial_status = (
            "Assigned"
            if contractor
            else "Pending"
        )

        work_order = WorkOrder(
            id=new_id("WO"),
            asset_id=complaint.asset_id,
            complaint_id=complaint.id,
            contractor_id=(
                contractor.id
                if contractor
                else None
            ),
            issue=complaint.issue_type,
            required_action=recommendation.action,
            priority=recommendation.priority,
            status=initial_status,
            risk_score=risk.score,
            deadline=deadline,
        )

        db.add(work_order)
        db.flush()

        complaint.work_order_id = work_order.id
        complaint.status = "Work Order Created"

        # --------------------------------------------------------------
        # Get strongest AI detection for alert
        # --------------------------------------------------------------

        strongest_detection = None

        if detections:
            strongest_detection = max(
                detections,
                key=lambda detection: float(
                    detection.confidence
                ),
            )

        # --------------------------------------------------------------
        # Create alert
        # --------------------------------------------------------------

        alert = Alert(
            id=new_id("ALR"),
            asset_id=complaint.asset_id,
            work_order_id=work_order.id,
            level=risk.level,
            risk_score=risk.score,
            issue=complaint.issue_type,
            ai_confidence=(
                strongest_detection.confidence
                if strongest_detection
                else None
            ),
            recommended_action=recommendation.action,
        )

        db.add(alert)

    # ------------------------------------------------------------------
    # 8. MODERATE / LOW RISK
    # ------------------------------------------------------------------

    else:
        complaint.status = "Under Assessment"

    # ------------------------------------------------------------------
    # 9. RETURN PIPELINE RESULTS
    # ------------------------------------------------------------------

    return (
        detections,
        risk,
        work_order,
        recommendation,
    )