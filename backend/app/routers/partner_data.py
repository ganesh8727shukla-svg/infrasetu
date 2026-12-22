from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Asset, Contractor, User, WorkOrder
from app.models.partner_record import PartnerRecord
from app.services.audit_service import audit
from app.services.partner_data import field_metrics, license_match
from app.services.pilot_metrics import snapshot

router = APIRouter(prefix="/partner-data", tags=["Department records"])


@router.get("/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    records = db.scalars(select(PartnerRecord)).all()
    sources = {}
    for record in records:
        key = (record.kind, record.source)
        entry = sources.setdefault(key, {"kind": record.kind, "source": record.source,
                                        "records": 0, "updatedAt": record.updated_at})
        entry["records"] += 1
        entry["updatedAt"] = max(entry["updatedAt"], record.updated_at)
    district_key = func.coalesce(func.nullif(Asset.district, ""), "Unspecified")
    districts = {}
    for district, count in db.execute(select(district_key, func.count(Asset.id)).group_by(district_key)):
        districts[district] = {"district": district, "assets": count, "orders": 0, "completed": 0,
                               "measuredCompletions": 0, "averageRepairDays": None}
    completed = WorkOrder.status == "Completed"
    duration = case((completed & (WorkOrder.completed_at >= WorkOrder.started_at),
                     func.extract("epoch", WorkOrder.completed_at - WorkOrder.started_at) / 86400))
    rows = db.execute(select(district_key, func.count(WorkOrder.id),
                             func.sum(case((completed, 1), else_=0)),
                             func.count(duration), func.avg(duration))
                      .join(Asset, WorkOrder.asset_id == Asset.id).group_by(district_key))
    for district, total, closed, measured, average in rows:
        districts[district].update(orders=total, completed=int(closed or 0),
                                   measuredCompletions=measured,
                                   averageRepairDays=round(float(average), 2) if average is not None else None)
    registry = [r for r in records if r.kind == "license"]
    contractors = [{"id": c.id, "name": c.name, **license_match(db, c, registry)}
                   for c in db.scalars(select(Contractor)).all()]
    return {"sources": list(sources.values()), "fieldValidation": field_metrics(db),
            "requestTimings": snapshot(),
            "districts": list(districts.values()), "licenses": contractors}


@router.get("/finance")
def finance_queue(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    orders = db.scalars(select(WorkOrder).where(
        WorkOrder.payment_readiness == "Ready for finance review")).all()
    records = db.scalars(select(PartnerRecord).where(PartnerRecord.kind == "finance")).all()
    by_order = {r.external_id: r.payload for r in records}
    return [{"workOrderId": w.id, "assetId": w.asset_id, "contractorId": w.contractor_id,
             "quantity": w.work_quantity, "unit": w.work_unit, "materials": w.actual_materials,
             "handoff": by_order.get(w.id)} for w in orders]


class FinanceHandoff(BaseModel):
    status: Literal["Acknowledged", "Returned"]
    reference: str = Field(min_length=3, max_length=150)
    note: str = Field(min_length=10, max_length=1000)


@router.put("/finance/{work_order_id}")
def record_handoff(work_order_id: str, payload: FinanceHandoff,
                   db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    order = db.get(WorkOrder, work_order_id)
    if not order:
        raise HTTPException(404, "Work order not found")
    if order.payment_readiness != "Ready for finance review":
        raise HTTPException(409, "Work order is not ready for finance review")
    if not payload.reference.strip() or len(payload.note.strip()) < 10:
        raise HTTPException(422, "Enter a reference and a review note")
    record = db.scalar(select(PartnerRecord).where(
        PartnerRecord.kind == "finance", PartnerRecord.source == "department handoff",
        PartnerRecord.external_id == work_order_id))
    if record is None:
        record = PartnerRecord(kind="finance", source="department handoff", external_id=work_order_id,
                               asset_id=order.asset_id)
        db.add(record)
    record.payload = {"status": payload.status, "reference": payload.reference.strip(),
                      "note": payload.note.strip(), "recordedBy": user.id}
    record.updated_at = datetime.now(timezone.utc)
    if payload.status == "Returned":
        order.payment_readiness = "On hold"
    audit(db, actor_type="ADMIN", actor_id=user.id, event_type="FINANCE_HANDOFF_RECORDED",
          description=f"Finance handoff {payload.status.lower()} for {order.id}", asset_id=order.asset_id,
          metadata=record.payload)
    db.commit()
    return record.payload
