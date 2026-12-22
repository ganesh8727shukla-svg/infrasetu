from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Complaint, AIDetection, RiskScore
from app.services.ai_service import resolve_image_source
from app.services.ids import new_id


def calculate_asset_risk(
    db: Session,
    asset: Asset,
) -> RiskScore:
    complaints = db.scalars(
        select(Complaint)
        .where(Complaint.asset_id == asset.id)
        .order_by(Complaint.created_at.desc())
    ).all()

    report_signatures = set()
    for complaint in complaints:
        image_hash = complaint.image_sha256
        if not image_hash and complaint.image_url:
            source = resolve_image_source(complaint.image_url)
            image_path = Path(source)
            if image_path.is_file():
                image_hash = sha256(image_path.read_bytes()).hexdigest()
        report_signatures.add(image_hash or f"complaint:{complaint.id}")
    complaint_count = len(report_signatures)

    current_complaint_id = (
        complaints[0].id
        if complaints
        else None
    )

    if current_complaint_id:
        detections = db.scalars(
            select(AIDetection)
            .where(
                AIDetection.asset_id == asset.id,
                AIDetection.complaint_id == current_complaint_id,
            )
            .order_by(AIDetection.created_at.desc())
        ).all()
    else:
        detections = []

    highest_confidence = (
        max(float(d.confidence) for d in detections)
        if detections
        else 0.0
    )

    severity_weights = {
        "low": 10,
        "medium": 30,
        "high": 60,
        "critical": 100,
    }

    strongest_severity = "none"
    strongest_severity_score = 0.0

    for detection in detections:
        severity = (
            detection.severity or "low"
        ).lower()

        severity_score = severity_weights.get(
            severity,
            10,
        )

        if severity_score > strongest_severity_score:
            strongest_severity_score = severity_score
            strongest_severity = severity

    detection_count = len(detections)

    detection_density_score = min(
        detection_count * 3,
        20,
    )

    current_year = datetime.now(
        timezone.utc
    ).year

    if asset.construction_year:
        age = max(
            0,
            current_year - asset.construction_year,
        )

        age_score = min(
            age * 1.5,
            15,
        )
    else:
        age = None
        age_score = 0.0

    complaint_score = min(
        complaint_count * 5,
        15,
    )

    ai_evidence = (
        highest_confidence * 0.60
        + strongest_severity_score * 0.40
    )

    ai_evidence_score = min(
        ai_evidence * 0.50,
        50,
    )

    score = min(
        100.0,
        round(
            ai_evidence_score
            + detection_density_score
            + complaint_score
            + age_score,
            2,
        ),
    )

    if score >= 70:
        level = "critical"
    elif score >= 50:
        level = "high"
    else:
        level = "moderate"

    factors = [
        {
            "key": "aiEvidence",
            "label": "AI evidence",
            "value": f"{ai_evidence_score:.1f} / 50",
            "score": round(
                ai_evidence_score,
                2,
            ),
            "maxScore": 50,
            "details": {
                "confidence": round(
                    highest_confidence,
                    2,
                ),
                "severity": strongest_severity,
                "severityScore": strongest_severity_score,
            },
        },
        {
            "key": "detectedDefects",
            "label": "Detected defects",
            "value": f"{detection_count} / 20",
            "score": round(
                detection_density_score,
                2,
            ),
            "maxScore": 20,
            "details": {
                "detections": detection_count,
            },
        },
        {
            "key": "distinctReports",
            "label": "Distinct reports",
            "value": f"{complaint_count} / 15",
            "score": round(
                complaint_score,
                2,
            ),
            "maxScore": 15,
            "details": {
                "distinctEvidenceReports": complaint_count,
            },
        },
        {
            "key": "assetAge",
            "label": "Asset age",
            "value": (
                f"{age} years"
                if age is not None
                else "Unknown"
            ),
            "score": round(
                age_score,
                2,
            ),
            "maxScore": 15,
            "details": {
                "ageYears": age,
            },
        },
    ]

    risk = RiskScore(
        id=new_id("RISK"),
        asset_id=asset.id,
        score=score,
        level=level,
        factors=factors,
    )

    asset.risk_score = score

    for complaint in complaints:
        complaint.risk_score = score

    db.add(risk)

    return risk