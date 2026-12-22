from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Contractor, WorkOrder


ACTIVE_STATUSES = {"Assigned", "In Progress", "Verification", "Exception Review"}
REVIEWED_OUTCOMES = {"Verified", "Rejected", "Needs Review", "Failed"}


def calculate_metrics(db: Session, contractor_id: str) -> dict[str, float | int]:
    orders = db.scalars(
        select(WorkOrder).where(WorkOrder.contractor_id == contractor_id)
    ).all()
    completed = [order for order in orders if order.status == "Completed"]
    reviewed = [order for order in orders if order.verification_status in REVIEWED_OUTCOMES]
    verified = [order for order in reviewed if order.verification_status == "Verified"]
    verification_rate = 100.0 * len(verified) / len(reviewed) if reviewed else 0.0

    timed = [
        order for order in completed
        if order.started_at is not None and order.completed_at is not None
        and order.completed_at >= order.started_at
    ]
    average_days = (
        sum((order.completed_at - order.started_at).total_seconds() / 86400 for order in timed) / len(timed)
        if timed else 0.0
    )

    deadline_orders = [order for order in completed if order.deadline is not None and order.completed_at is not None]
    on_time_rate = (
        100.0 * sum(order.completed_at.date() <= order.deadline for order in deadline_orders) / len(deadline_orders)
        if deadline_orders else 100.0 if completed else 0.0
    )

    repeated = 0
    eligible_for_repeat = [order for order in completed if order.completed_at is not None]
    for order in eligible_for_repeat:
        later = any(
            other.id != order.id
            and other.asset_id == order.asset_id
            and other.contractor_id == contractor_id
            and order.completed_at < other.created_at <= order.completed_at + timedelta(days=90)
            for other in orders
        )
        if later:
            repeated += 1
    repeat_rate = 100.0 * repeated / len(completed) if completed else 0.0

    score = (
        0.60 * verification_rate + 0.30 * on_time_rate + 0.10 * (100.0 - repeat_rate)
        if completed else 0.0
    )
    return {
        "activeOrders": sum(order.status in ACTIVE_STATUSES for order in orders),
        "completedOrders": len(completed),
        "averageCompletionDays": round(average_days, 1),
        "verificationRate": round(verification_rate, 1),
        "repeatDamageRate": round(repeat_rate, 1),
        "performanceScore": round(score, 1),
    }


def persist_metrics(db: Session, contractor: Contractor) -> None:
    metrics = calculate_metrics(db, contractor.id)
    contractor.active_orders = int(metrics["activeOrders"])
    contractor.completed_orders = int(metrics["completedOrders"])
    contractor.average_completion_days = float(metrics["averageCompletionDays"])
    contractor.verification_rate = float(metrics["verificationRate"])
    contractor.repeat_damage_rate = float(metrics["repeatDamageRate"])
    contractor.performance_score = float(metrics["performanceScore"])
