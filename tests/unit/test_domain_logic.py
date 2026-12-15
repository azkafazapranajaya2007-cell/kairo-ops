from __future__ import annotations

import pytest

from kairo_ops.domain.calculators import (
    calculate_downtime_loss,
    classify_severity,
    compute_z_score,
    score_supplier,
)
from kairo_ops.domain.guardrails import FinancialPolicy, evaluate_po_guardrails
from kairo_ops.domain.models import ApprovalStatus, IncidentSeverity, SupplierProfile


def test_compute_z_score_detects_spike() -> None:
    baseline = [60.0, 60.5, 59.8, 60.2, 60.1, 59.9]
    z = compute_z_score(72.0, baseline)
    assert z > 40.0
    assert classify_severity(z) == IncidentSeverity.CRITICAL


def test_compute_z_score_flatline_safe() -> None:
    baseline = [50.0, 50.0, 50.0, 50.0]
    assert compute_z_score(55.0, baseline) == 0.0


def test_calculate_downtime_loss() -> None:
    hourly, total = calculate_downtime_loss(
        nominal_units_per_hr=100.0,
        current_units_per_hr=40.0,
        contribution_margin_per_unit_idr=50_000.0,
        expected_repair_and_lead_hours=6.0,
    )
    assert hourly == 3_000_000.0
    assert total == 18_000_000.0


def test_score_supplier_prefers_faster_vendor_when_downtime_is_expensive() -> None:
    cheap_slow = SupplierProfile(
        supplier_id="SUP-A",
        name="Murah Lambat",
        sku="BRG-01",
        unit_price_idr=2_000_000.0,
        lead_time_hours=24.0,
        reliability_score=0.95,
    )
    pricey_fast = SupplierProfile(
        supplier_id="SUP-B",
        name="Cepat Andal",
        sku="BRG-01",
        unit_price_idr=3_500_000.0,
        lead_time_hours=4.0,
        reliability_score=0.99,
    )
    # High downtime cost: IDR 2,000,000/hour -> fast supplier saves 20h * 2M = 40M
    score_a = score_supplier(cheap_slow, quantity=1, hourly_margin_loss_idr=2_000_000.0)
    score_b = score_supplier(pricey_fast, quantity=1, hourly_margin_loss_idr=2_000_000.0)
    assert score_b < score_a


def test_guardrail_blocks_liquidity_breach() -> None:
    policy = FinancialPolicy(
        available_cash_idr=25_000_000.0,
        min_cash_reserve_idr=20_000_000.0,  # Free cash only 5M
        max_single_po_idr=15_000_000.0,
    )
    verdict = evaluate_po_guardrails(
        po_total_idr=8_000_000.0,
        projected_loss_saved_idr=30_000_000.0,
        policy=policy,
    )
    assert verdict.status == ApprovalStatus.BLOCKED_BY_GUARDRAIL
    assert any("LIQUIDITY_BREACH" in note for note in verdict.notes)


def test_guardrail_passes_healthy_po() -> None:
    policy = FinancialPolicy(
        available_cash_idr=100_000_000.0,
        min_cash_reserve_idr=20_000_000.0,
        max_single_po_idr=25_000_000.0,
    )
    verdict = evaluate_po_guardrails(
        po_total_idr=6_000_000.0,
        projected_loss_saved_idr=24_000_000.0,
        policy=policy,
    )
    assert verdict.status == ApprovalStatus.PENDING_HITL
    assert verdict.net_financial_benefit_idr == pytest.approx(18_000_000.0)
