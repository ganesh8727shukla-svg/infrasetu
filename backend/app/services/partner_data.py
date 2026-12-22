"""Import and summarize records supplied by partner departments."""
from datetime import date, datetime, timezone
import csv
from urllib.parse import urlparse

from sqlalchemy import select, func

from app.models import Asset, AIDetection, Complaint, WorkOrder
from app.models.partner_record import PartnerRecord
from app.services.geo import point
from app.services.ids import new_id


def required(row, key):
    value = (row.get(key) or "").strip()
    if not value:
        raise ValueError(f"{key} is required")
    return value


def parse_record(kind, row, db):
    external_id = required(row, "external_id")
    if kind == "asset":
        code = required(row, "asset_code")
        lat = float(required(row, "latitude"))
        lon = float(required(row, "longitude"))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("coordinates are outside the valid range")
        asset_type = required(row, "type").title()
        if asset_type not in {"Road", "Highway", "Bridge", "Flyover", "Tunnel", "Culvert"}:
            raise ValueError("unsupported asset type")
        length = float(row["length_km"]) if row.get("length_km") else None
        if length is not None and length <= 0:
            raise ValueError("length_km must be positive")
        return external_id, {
            "code": code, "name": required(row, "name"), "type": asset_type,
            "latitude": lat, "longitude": lon, "district": required(row, "district"),
            "location": (row.get("location") or "").strip(), "length": length,
        }, None
    if kind == "observation":
        asset_id = required(row, "asset_id")
        if not db.get(Asset, asset_id):
            raise ValueError("asset_id was not found")
        observed = date.fromisoformat(required(row, "observed_on"))
        image_url = (row.get("imagery_url") or "").strip()
        if image_url and (urlparse(image_url).scheme != "https" or not urlparse(image_url).netloc):
            raise ValueError("imagery_url must be an HTTPS link supplied by the provider")
        return external_id, {"observed_on": observed.isoformat(), "label": required(row, "label"),
                             "note": required(row, "note"), "imagery_url": image_url}, asset_id
    if kind == "license":
        expiry = date.fromisoformat(required(row, "valid_until"))
        status = required(row, "status").upper()
        if status not in {"ACTIVE", "SUSPENDED", "EXPIRED"}:
            raise ValueError("status must be ACTIVE, SUSPENDED or EXPIRED")
        return external_id, {"number": required(row, "license_number").upper(),
                             "organisation": required(row, "organisation"),
                             "valid_until": expiry.isoformat(), "status": status}, None
    if kind == "field":
        complaint_id = required(row, "complaint_id")
        complaint = db.get(Complaint, complaint_id)
        if not complaint:
            raise ValueError("complaint_id was not found")
        label = required(row, "defect_present").lower()
        if label not in {"true", "false"}:
            raise ValueError("defect_present must be true or false")
        observed = date.fromisoformat(required(row, "observed_on"))
        detections = db.scalars(select(AIDetection).where(AIDetection.complaint_id == complaint_id)).all()
        return external_id, {"complaint_id": complaint_id, "defect_present": label == "true",
                             "predicted_present": any(d.confidence >= 20 for d in detections),
                             "observed_on": observed.isoformat(),
                             "inspector": required(row, "inspector"),
                             "prediction_available": complaint.ai_status == "Completed" and bool(complaint.image_url)}, complaint.asset_id
    raise ValueError("unknown record type")


def import_rows(db, kind, source, stream):
    """Validate a CSV as one transaction. The caller decides whether to commit."""
    if not source.strip():
        raise ValueError("source is required")
    count = 0
    seen = set()
    for line, row in enumerate(csv.DictReader(stream), 2):
        try:
            external_id, payload, asset_id = parse_record(kind, row, db)
            if external_id in seen:
                raise ValueError("duplicate external_id in file")
            seen.add(external_id)
            record = db.scalar(select(PartnerRecord).where(
                PartnerRecord.kind == kind, PartnerRecord.source == source,
                PartnerRecord.external_id == external_id))
            if kind == "asset":
                existing = db.scalar(select(Asset).where(Asset.asset_code == payload["code"]))
                if existing and (not record or record.asset_id != existing.id):
                    raise ValueError("asset code already belongs to another record")
                asset = existing
                if asset is None:
                    asset = Asset(id=new_id("AST"), asset_code=payload["code"])
                    db.add(asset)
                asset.name = payload["name"]
                asset.type = payload["type"]
                asset.geom = point(payload["longitude"], payload["latitude"])
                asset.district = payload["district"]
                asset.location = payload["location"]
                asset.length_km = payload["length"]
                db.flush()
                asset_id = asset.id
            if record is None:
                record = PartnerRecord(kind=kind, source=source, external_id=external_id)
                db.add(record)
            record.asset_id = asset_id
            record.payload = payload
            record.updated_at = datetime.now(timezone.utc)
            db.flush()
            count += 1
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"CSV line {line}: {exc}") from exc
    return count


def field_metrics(db):
    records = db.scalars(select(PartnerRecord).where(PartnerRecord.kind == "field")
                         .order_by(PartnerRecord.updated_at.desc())).all()
    seen = set()
    counts = {"truePositive": 0, "falsePositive": 0, "trueNegative": 0, "falseNegative": 0}
    for record in records:
        data = record.payload
        if data["complaint_id"] in seen:
            continue
        seen.add(data["complaint_id"])
        if not data["prediction_available"]:
            continue
        actual, predicted = data["defect_present"], data["predicted_present"]
        key = ("truePositive" if actual else "falsePositive") if predicted else (
            "falseNegative" if actual else "trueNegative")
        counts[key] += 1
    total = sum(counts.values())
    tp, fp, fn = counts["truePositive"], counts["falsePositive"], counts["falseNegative"]
    return {**counts, "samples": total,
            "accuracy": round((tp + counts["trueNegative"]) / total, 4) if total else None,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "recall": round(tp / (tp + fn), 4) if tp + fn else None}


def license_match(db, contractor, registry=None):
    number = (contractor.license_number or "").strip().upper()
    if not number:
        return {"result": "No licence number"}
    rows = registry if registry is not None else db.scalars(
        select(PartnerRecord).where(PartnerRecord.kind == "license")
        .order_by(PartnerRecord.updated_at.desc())).all()
    matches = [r for r in rows if r.payload["number"] == number]
    if not matches:
        return {"result": "No registry match"}
    if len(matches) != 1:
        return {"result": "Multiple registry matches", "sources": [r.source for r in matches]}
    record = matches[0]
    data = record.payload
    if data["organisation"].strip().casefold() != contractor.name.strip().casefold():
        result = "Organisation differs"
    elif data["status"] != "ACTIVE" or date.fromisoformat(data["valid_until"]) < date.today():
        result = "Inactive or expired"
    else:
        result = "Registry match"
    return {"result": result, "source": record.source, "validUntil": data["valid_until"],
            "registryStatus": data["status"], "updatedAt": record.updated_at.isoformat()}
