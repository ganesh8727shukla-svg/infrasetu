from collections import OrderedDict
from hashlib import sha256
from pathlib import Path
from threading import RLock
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session
from ultralytics import YOLO

from app.models import AIDetection
from app.services.ids import new_id

MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "NILSMS_best.pt"
if not MODEL_PATH.exists():
    raise FileNotFoundError(f"YOLO model not found at: {MODEL_PATH}")

model = YOLO(str(MODEL_PATH))
CLASS_NAMES = {
    0: "Longitudinal",
    1: "Transverse",
    2: "Alligator",
    3: "Pothole",
}

_MODEL_LOCK = RLock()
_PREDICTION_CACHE: OrderedDict[str, tuple[dict, ...]] = OrderedDict()
_MAX_CACHED_IMAGES = 256


def get_severity(confidence: float, detection_type: str) -> str:
    if detection_type == "Pothole":
        if confidence >= 0.70:
            return "critical"
        if confidence >= 0.40:
            return "high"
        if confidence >= 0.20:
            return "medium"
        return "low"

    if confidence >= 0.70:
        return "high"
    if confidence >= 0.40:
        return "medium"
    return "low"


def resolve_image_source(image_url: str) -> str:
    parsed = urlparse(image_url)
    filename = Path(parsed.path).name
    project_root = Path(__file__).resolve().parents[2]

    if filename:
        upload_path = project_root / "storage" / "uploads" / filename
        if upload_path.is_file():
            return str(upload_path)

    local_path = Path(image_url)
    if local_path.is_file():
        return str(local_path)

    return image_url


def predict_defects(image_source: str | Path, *, confidence: float = 0.10) -> list[dict]:
    """Run serialized, cached CPU inference so identical bytes get identical detections."""
    source = str(image_source)
    local_path = Path(source)
    cache_key = None
    if local_path.is_file():
        image_digest = sha256(local_path.read_bytes()).hexdigest()
        cache_key = f"{image_digest}:{confidence:.4f}:640"

    with _MODEL_LOCK:
        if cache_key is not None and cache_key in _PREDICTION_CACHE:
            _PREDICTION_CACHE.move_to_end(cache_key)
            return [dict(row) for row in _PREDICTION_CACHE[cache_key]]

        results = model.predict(
            source=source,
            imgsz=640,
            conf=confidence,
            device="cpu",
            verbose=False,
            stream=False,
            augment=False,
        )
        if not results:
            raise ValueError("YOLO returned no prediction result.")

        result = results[0]
        detections = []
        if result.boxes is not None:
            for box in result.boxes:
                class_id = int(box.cls[0].item())
                score = round(float(box.conf[0].item()), 8)
                detections.append({
                    "classId": class_id,
                    "detectionType": CLASS_NAMES.get(class_id, f"Class {class_id}"),
                    "confidence": score,
                })

        detections.sort(key=lambda row: (row["classId"], -row["confidence"]))
        if cache_key is not None:
            _PREDICTION_CACHE[cache_key] = tuple(dict(row) for row in detections)
            _PREDICTION_CACHE.move_to_end(cache_key)
            while len(_PREDICTION_CACHE) > _MAX_CACHED_IMAGES:
                _PREDICTION_CACHE.popitem(last=False)
        return detections


SUPPORTED_ISSUE_CLASSES = {
    "Pothole": {"Pothole"},
    "Crack": {"Longitudinal", "Transverse", "Alligator"},
    "Road surface damage": {"Longitudinal", "Transverse", "Alligator", "Pothole"},
}


def validate_report_image(image_source: str | Path, issue_type: str) -> dict:
    """Check supported issue types; route unsupported ones to manual review."""
    detections = predict_defects(image_source)
    public_detections = [
        {
            "detectionType": row["detectionType"],
            "confidence": round(row["confidence"] * 100, 2),
        }
        for row in detections
    ]
    accepted = [row for row in detections if row["confidence"] >= 0.20]
    expected = SUPPORTED_ISSUE_CLASSES.get(issue_type)
    matches = [row for row in accepted if expected and row["detectionType"] in expected]

    if matches:
        return {
            "status": "relevant",
            "message": "The photo shows a road defect this model can check. The officer will still confirm the asset and location.",
            "detectedDefects": public_detections,
        }

    if accepted:
        return {
            "status": "needs_review",
            "message": "The photo contains a detected road defect, but it does not match the selected issue type. It can be submitted for officer review.",
            "detectedDefects": public_detections,
        }

    if expected:
        return {
            "status": "not_relevant",
            "message": "The photo does not show a clear pothole or road crack for this issue. Choose another clear photo that shows the affected road surface and matches the selected issue.",
            "detectedDefects": public_detections,
        }

    return {
        "status": "needs_review",
        "message": "The current model cannot check this issue type. Add a clear photo of the affected infrastructure; an officer will review it.",
        "detectedDefects": public_detections,
    }


def analyze_image(
    db: Session,
    *,
    asset_id: str,
    image_url: str,
    complaint_id: str | None = None,
) -> list[AIDetection]:
    image_source = resolve_image_source(image_url)
    if not image_source.startswith(("http://", "https://")) and not Path(image_source).is_file():
        raise FileNotFoundError(f"Image not found: {image_source}")

    # Re-analysis of the same complaint and stored upload must not append duplicate rows.
    if complaint_id:
        existing = db.scalars(
            select(AIDetection)
            .where(
                AIDetection.complaint_id == complaint_id,
                AIDetection.image_url == image_url,
            )
            .order_by(AIDetection.created_at.asc())
        ).all()
        if existing:
            return existing

    detections = []
    for prediction in predict_defects(image_source):
        detection_type = prediction["detectionType"]
        detection = AIDetection(
            id=new_id("DET"),
            asset_id=asset_id,
            complaint_id=complaint_id,
            image_url=image_url,
            detection_type=detection_type,
            confidence=prediction["confidence"] * 100,
            severity=get_severity(prediction["confidence"], detection_type),
        )
        db.add(detection)
        detections.append(detection)

    return detections
