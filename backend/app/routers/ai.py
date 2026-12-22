from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from PIL import Image as PILImage, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Asset, AIDetection, Complaint, User
from app.schemas.ai import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIDetectionOut,
)
from app.services.ai_service import analyze_image, validate_report_image


router = APIRouter(prefix="/ai", tags=["AI"])


@router.post("/validate-report-image")
async def validate_report_photo(
    file: UploadFile = File(...),
    issueType: str = Form(...),
    _: User = Depends(require_roles("citizen")),
):
    """Check supported issue photos before they are attached to a report."""
    content_type = (file.content_type or "").lower()
    if content_type not in settings.allowed_upload_type_list:
        raise HTTPException(status_code=415, detail="Choose a JPG, PNG, or WebP photo.")

    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Image must be smaller than 10 MB.")

    try:
        with PILImage.open(BytesIO(content)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(status_code=415, detail="This file is not a readable image.") from exc

    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[content_type]
    with TemporaryDirectory(prefix="infrasetu-photo-check-") as temp_dir:
        image_path = Path(temp_dir) / f"report{suffix}"
        image_path.write_bytes(content)
        try:
            return validate_report_image(image_path, issueType)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail="Photo validation is temporarily unavailable.") from exc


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