from dataclasses import dataclass

from app.services.ai_service import model, resolve_image_source


@dataclass(frozen=True)
class VerificationResult:
    status: str
    confidence: float
    reason: str


def _run_yolo(image_url: str):
    """
    Run the existing YOLO model against a repair-evidence image.
    """

    image_source = resolve_image_source(image_url)

    results = model.predict(
        source=image_source,
        imgsz=640,
        conf=0.10,
        device="cpu",
        verbose=False,
        stream=False,
    )

    if not results:
        return []

    result = results[0]

    if result.boxes is None or len(result.boxes) == 0:
        return []

    detections = []

    for box in result.boxes:
        class_id = int(box.cls[0].item())
        confidence = float(box.conf[0].item())

        detections.append(
            {
                "class_id": class_id,
                "confidence": confidence,
            }
        )

    return detections


def verify_repair(
    before_image: str,
    after_image: str,
) -> VerificationResult:
    """
    Compare before/after repair evidence using the existing
    infrastructure-defect YOLO model.

    The model detects defects. The verification layer checks
    whether defect evidence has reduced after the repair.

    This is evidence-based verification, not a dedicated
    before/after repair classifier.
    """

    if not before_image:
        return VerificationResult(
            status="Needs Review",
            confidence=0.0,
            reason="Before-repair image is missing.",
        )

    if not after_image:
        return VerificationResult(
            status="Needs Review",
            confidence=0.0,
            reason="After-repair image is missing.",
        )

    before = _run_yolo(before_image)
    after = _run_yolo(after_image)

    before_count = len(before)
    after_count = len(after)

    # ------------------------------------------------------------
    # No defect detected before repair
    # ------------------------------------------------------------

    if before_count == 0:
        if after_count == 0:
            return VerificationResult(
                status="Needs Review",
                confidence=50.0,
                reason=(
                    "No road defect was detected in either image. "
                    "Automated verification cannot confirm that a "
                    "repair was performed."
                ),
            )

        return VerificationResult(
            status="Failed",
            confidence=80.0,
            reason=(
                "No defect was detected before repair, but defect "
                "evidence is present in the after-repair image."
            ),
        )

    # ------------------------------------------------------------
    # Defect count reduction
    # ------------------------------------------------------------

    reduction = (
        (before_count - after_count)
        / before_count
    )

    # Complete disappearance of detected defects.
    if after_count == 0:
        return VerificationResult(
            status="Verified",
            confidence=95.0,
            reason=(
                f"YOLO detected {before_count} defect(s) before "
                "repair and none after repair."
            ),
        )

    # Strong reduction.
    if reduction >= 0.50:
        confidence = min(
            90.0,
            70.0 + (reduction * 30.0),
        )

        return VerificationResult(
            status="Verified",
            confidence=round(confidence, 2),
            reason=(
                f"Detected defect evidence decreased from "
                f"{before_count} to {after_count} after repair."
            ),
        )

    # Some improvement, but not enough for automatic approval.
    if reduction > 0:
        confidence = 50.0 + (reduction * 20.0)

        return VerificationResult(
            status="Needs Review",
            confidence=round(confidence, 2),
            reason=(
                f"Some defect evidence decreased from "
                f"{before_count} to {after_count}, but the "
                "remaining evidence requires manual review."
            ),
        )

    # No improvement.
    return VerificationResult(
        status="Failed",
        confidence=85.0,
        reason=(
            f"YOLO detected {before_count} defect(s) before repair "
            f"and {after_count} after repair. No reduction in "
            "detected defect evidence was observed."
        ),
    )