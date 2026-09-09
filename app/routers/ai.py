from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Asset, AIDetection, Complaint, User
from app.schemas.ai import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIDetectionOut,
)
from app.services.ai_service import analyze_image


router = APIRouter(prefix="/ai", tags=["AI"])


@router.post(
    "/analyze",
    response_model=AIAnalyzeResponse,
)
def analyze(
    payload: AIAnalyzeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles("citizen", "admin")
    ),
):
    if not db.get(Asset, payload.assetId):
        raise HTTPException(
            status_code=404,
            detail="Asset not found",
        )

    if payload.complaintId:
        complaint = db.get(
            Complaint,
            payload.complaintId,
        )

        if not complaint:
            raise HTTPException(
                status_code=404,
                detail="Complaint not found",
            )

        if complaint.asset_id != payload.assetId:
            raise HTTPException(
                status_code=400,
                detail="Complaint does not belong to the specified asset",
            )

    rows = analyze_image(
        db,
        asset_id=payload.assetId,
        image_url=payload.imageUrl,
        complaint_id=payload.complaintId,
    )

    db.commit()

    for row in rows:
        db.refresh(row)

    detections = [
        AIDetectionOut(
            id=row.id,
            assetId=row.asset_id,
            detectionType=row.detection_type,
            confidence=row.confidence,
            severity=row.severity,
            imageUrl=row.image_url,
            createdAt=row.created_at,
        )
        for row in rows
    ]

    return AIAnalyzeResponse(
        detections=detections,
        totalDetections=len(detections),
    )


@router.get(
    "/detections/{asset_id}",
    response_model=list[AIDetectionOut],
)
def detections(
    asset_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(
        require_roles("admin")
    ),
):
    if not db.get(Asset, asset_id):
        raise HTTPException(
            status_code=404,
            detail="Asset not found",
        )

    rows = db.scalars(
        select(AIDetection)
        .where(
            AIDetection.asset_id == asset_id
        )
        .order_by(
            AIDetection.created_at.desc()
        )
    ).all()

    return [
        AIDetectionOut(
            id=r.id,
            assetId=r.asset_id,
            detectionType=r.detection_type,
            confidence=r.confidence,
            severity=r.severity,
            imageUrl=r.image_url,
            createdAt=r.created_at,
        )
        for r in rows
    ]