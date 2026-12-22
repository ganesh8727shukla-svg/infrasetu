from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Asset, Complaint, WorkOrder, User
from app.schemas.analytics import (
    OverviewOut,
    HealthOut,
    RiskAnalyticsOut,
    WorkOrderAnalyticsOut,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def current_month_label() -> str:
    return datetime.now(timezone.utc).strftime("%b %Y")


@router.get("/overview", response_model=OverviewOut)
def overview(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    total = db.scalar(
        select(func.count(Asset.id))
    ) or 0

    healthy = db.scalar(
        select(func.count(Asset.id)).where(
            Asset.health_score >= 70
        )
    ) or 0

    high = db.scalar(
        select(func.count(Asset.id)).where(
            Asset.risk_score >= 50,
            Asset.risk_score < 70,
        )
    ) or 0

    critical = db.scalar(
        select(func.count(Asset.id)).where(
            Asset.risk_score >= 70
        )
    ) or 0

    active = db.scalar(
        select(func.count(WorkOrder.id)).where(
            WorkOrder.status.in_(["Pending", "In Progress"])
        )
    ) or 0

    pending = db.scalar(
        select(func.count(WorkOrder.id)).where(
            WorkOrder.verification_status != "Verified"
        )
    ) or 0

    pct = lambda n: round((n / total * 100), 1) if total else 0.0

    return OverviewOut(
        totalAssets=total,
        totalTrend="0%",
        healthy=healthy,
        healthyPct=pct(healthy),
        highRisk=high,
        highRiskPct=pct(high),
        critical=critical,
        criticalPct=pct(critical),
        activeWorkOrders=active,
        pendingVerification=pending,
    )


@router.get("/health", response_model=HealthOut)
def health(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """
    Real asset health analytics.

    Health classification:
      >= 70 = Healthy
      40-69.99 = At Risk
      < 40 = Critical
    """

    rows = db.execute(
        select(
            Asset.health_score,
            func.count(Asset.id),
        )
        .where(Asset.health_score.is_not(None))
        .group_by(Asset.health_score)
    ).all()

    distribution = [
        {
            "key": "healthy",
            "name": "Healthy",
            "value": 0,
        },
        {
            "key": "moderate",
            "name": "At Risk",
            "value": 0,
        },
        {
            "key": "critical",
            "name": "Critical",
            "value": 0,
        },
    ]

    for score, count in rows:
        if score is None:
            continue

        if score >= 70:
            distribution[0]["value"] += count
        elif score >= 40:
            distribution[1]["value"] += count
        else:
            distribution[2]["value"] += count

    # Current real network health.
    # We have current asset health values, but no historical health table,
    # so we do not invent previous months.
    average_health = db.scalar(
        select(func.avg(Asset.health_score)).where(
            Asset.health_score.is_not(None)
        )
    )

    trend = []

    if average_health is not None:
        trend.append(
            {
                "month": current_month_label(),
                "health": round(float(average_health), 2),
            }
        )

    return HealthOut(
        distribution=distribution,
        trend=trend,
    )


@router.get("/risk", response_model=RiskAnalyticsOut)
def risk(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """
    Real mean risk score by district.
    """

    rows = db.execute(
        select(
            Asset.district,
            func.avg(Asset.risk_score),
        )
        .where(
            Asset.district.is_not(None),
            Asset.risk_score.is_not(None),
        )
        .group_by(Asset.district)
        .order_by(Asset.district)
    ).all()

    result = []

    for district, average_risk in rows:
        result.append(
            {
                "district": district,
                "risk": round(float(average_risk), 2),
            }
        )

    return RiskAnalyticsOut(
        byDistrict=result
    )


@router.get(
    "/work-orders",
    response_model=WorkOrderAnalyticsOut,
)
def work_order_analytics(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """
    Real work-order analytics.

    Current database data is used directly.
    Historical months are not fabricated when no historical
    records exist.
    """

    month = current_month_label()

    # ---------------------------------------------------------
    # CURRENT WORK-ORDER COUNTS
    # ---------------------------------------------------------

    reported = db.scalar(
        select(func.count(Complaint.id))
    ) or 0

    created = db.scalar(
        select(func.count(WorkOrder.id))
    ) or 0

    completed = db.scalar(
        select(func.count(WorkOrder.id)).where(
            WorkOrder.status.in_(
                [
                    "Completed",
                    "Closed",
                    "Verified",
                ]
            )
        )
    ) or 0

    verified = db.scalar(
        select(func.count(WorkOrder.id)).where(
            WorkOrder.verification_status == "Verified"
        )
    ) or 0

    # ---------------------------------------------------------
    # VERIFICATION RATE
    # ---------------------------------------------------------

    verification_percentage = (
        round((verified / created) * 100, 1)
        if created
        else 0.0
    )

    # ---------------------------------------------------------
    # REPAIR TIME
    # ---------------------------------------------------------
    #
    # Current WorkOrder model has created_at but does NOT have
    # completed_at.
    #
    # Therefore we only calculate actual repair time for records
    # where a completion timestamp can be inferred from an
    # existing verification timestamp in the future.
    #
    # Until completed_at exists, zero is the honest value.
    #

    repair_days = 0.0

    # ---------------------------------------------------------
    # EXPENDITURE
    # ---------------------------------------------------------
    #
    # project_cost belongs to Asset and represents project cost,
    # NOT actual repair expenditure.
    #
    # Therefore we do not falsely present project cost as repair
    # expenditure.
    #

    expenditure = 0.0

    return WorkOrderAnalyticsOut(
        trend=[
            {
                "month": month,
                "reported": reported,
                "created": created,
                "completed": completed,
                "verified": verified,
            }
        ],
        verificationRate=[
            {
                "month": month,
                "rate": verification_percentage,
            }
        ],
        repairTime=[
            {
                "month": month,
                "days": repair_days,
            }
        ],
        expenditure=[
            {
                "month": month,
                "crore": expenditure,
            }
        ],
    )
