from __future__ import annotations

import math
from collections.abc import Sequence

from kairo_ops.domain.models import IncidentSeverity, SupplierProfile


def compute_z_score(
    current_value: float,
    baseline_window: Sequence[float],
    min_std: float = 0.0,
) -> float:
    """Compute sample Z-score of current_value against a historical baseline window.

    Applies an optional physical sensor noise floor (min_std) to prevent false alarms
    when small-sample variance collapses near zero.
    """
    n = len(baseline_window)
    if n < 2:
        return 0.0

    mean = sum(baseline_window) / n
    variance = sum((x - mean) ** 2 for x in baseline_window) / (n - 1)
    effective_std = max(math.sqrt(variance), min_std)

    if effective_std < 1e-9:
        return 0.0

    return (current_value - mean) / effective_std


def classify_severity(max_z_score: float) -> IncidentSeverity:
    """Map absolute Z-score magnitude to standardized operational severity."""
    abs_z = abs(max_z_score)
    if abs_z >= 4.5:
        return IncidentSeverity.CRITICAL
    if abs_z >= 3.5:
        return IncidentSeverity.HIGH
    if abs_z >= 2.5:
        return IncidentSeverity.MEDIUM
    return IncidentSeverity.LOW


def calculate_downtime_loss(
    nominal_units_per_hr: float,
    current_units_per_hr: float,
    contribution_margin_per_unit_idr: float,
    expected_repair_and_lead_hours: float,
) -> tuple[float, float]:
    """Calculate hourly margin loss and total projected loss over recovery duration.

    Returns:
        (hourly_margin_loss_idr, total_projected_loss_idr)
    """
    lost_units_per_hr = max(0.0, nominal_units_per_hr - current_units_per_hr)
    hourly_loss = lost_units_per_hr * max(0.0, contribution_margin_per_unit_idr)
    total_loss = hourly_loss * max(0.0, expected_repair_and_lead_hours)
    return round(hourly_loss, 2), round(total_loss, 2)


def score_supplier(
    supplier: SupplierProfile,
    quantity: int,
    hourly_margin_loss_idr: float,
    repair_install_hours: float = 2.0,
) -> float:
    """Evaluate supplier total economic impact (lower effective cost = better score).

    Combines direct procurement outlay, downtime cost incurred while waiting for
    delivery, reliability risk penalty, and working-capital credit benefit.
    """
    direct_cost = supplier.unit_price_idr * quantity
    total_recovery_hours = supplier.lead_time_hours + repair_install_hours
    downtime_exposure = hourly_margin_loss_idr * total_recovery_hours

    # Risk-adjusted penalty for imperfect supplier reliability
    unreliability_penalty = (1.0 - supplier.reliability_score) * (direct_cost + downtime_exposure)

    # Small working-capital benefit for longer payment terms (0.05% per credit day)
    credit_benefit = direct_cost * (supplier.payment_terms_days * 0.0005)

    effective_economic_cost = (
        direct_cost + downtime_exposure + unreliability_penalty - credit_benefit
    )
    return round(effective_economic_cost, 2)
