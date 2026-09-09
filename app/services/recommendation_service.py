from dataclasses import dataclass


@dataclass(frozen=True)
class Recommendation:
    action: str
    priority: str
    deadline_days: int
    reason: str


def generate_recommendation(
    risk_score: float,
    risk_level: str,
    detections: list,
) -> Recommendation:
    """
    Convert actual AI detections + calculated risk into
    an actionable maintenance recommendation.

    The AI detections are produced by the real YOLO model.
    This function is the decision/business layer after AI + risk.
    """

    strongest_detection = None

    if detections:
        strongest_detection = max(
            detections,
            key=lambda detection: (
                float(getattr(detection, "confidence", 0)),
                float(
                    {
                        "critical": 4,
                        "high": 3,
                        "medium": 2,
                        "low": 1,
                    }.get(
                        str(
                            getattr(
                                detection,
                                "severity",
                                "low",
                            )
                        ).lower(),
                        0,
                    )
                ),
            ),
        )

    detection_type = (
        str(
            getattr(
                strongest_detection,
                "detection_type",
                "infrastructure defect",
            )
        )
        if strongest_detection
        else "infrastructure defect"
    )

    severity = (
        str(
            getattr(
                strongest_detection,
                "severity",
                "low",
            )
        ).lower()
        if strongest_detection
        else "low"
    )

    confidence = (
        float(
            getattr(
                strongest_detection,
                "confidence",
                0,
            )
        )
        if strongest_detection
        else 0.0
    )

    # Critical risk or critical AI evidence.
    if risk_score >= 70 or severity == "critical":
        return Recommendation(
            action=(
                f"Dispatch emergency repair for the detected "
                f"{detection_type.lower()} and secure the affected area."
            ),
            priority="Critical",
            deadline_days=2,
            reason=(
                f"Risk score {risk_score:.1f} with "
                f"{detection_type} detected at "
                f"{confidence:.1f}% confidence."
            ),
        )

    # High-risk infrastructure.
    if risk_score >= 50 or risk_level.lower() == "high":
        return Recommendation(
            action=(
                f"Schedule priority repair for the detected "
                f"{detection_type.lower()} and perform a field inspection."
            ),
            priority="High",
            deadline_days=7,
            reason=(
                f"Risk score {risk_score:.1f} indicates elevated "
                f"infrastructure risk."
            ),
        )

    # Moderate risk.
    if risk_score >= 30:
        return Recommendation(
            action=(
                f"Schedule a field inspection for the detected "
                f"{detection_type.lower()} and plan routine maintenance."
            ),
            priority="Moderate",
            deadline_days=14,
            reason=(
                f"Risk score {risk_score:.1f} indicates moderate "
                f"infrastructure risk."
            ),
        )

    # Low risk / weak evidence.
    return Recommendation(
        action=(
            f"Monitor the detected {detection_type.lower()} "
            f"and include it in the next routine inspection."
        ),
        priority="Low",
        deadline_days=30,
        reason=(
            f"Risk score {risk_score:.1f} does not currently "
            f"indicate urgent intervention."
        ),
    )
