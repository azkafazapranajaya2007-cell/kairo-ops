from __future__ import annotations

from dataclasses import dataclass

from kairo_ops.domain.models import ApprovalStatus


@dataclass(frozen=True)
class FinancialPolicy:
    """Hard corporate financial boundaries enforced on autonomous agents."""

    available_cash_idr: float
    min_cash_reserve_idr: float
    max_single_po_idr: float
    min_net_benefit_ratio: float = 1.15


@dataclass(frozen=True)
class GuardrailVerdict:
    """Result of deterministic policy validation."""

    status: ApprovalStatus
    notes: list[str]
    net_financial_benefit_idr: float


def evaluate_po_guardrails(
    po_total_idr: float,
    projected_loss_saved_idr: float,
    policy: FinancialPolicy,
) -> GuardrailVerdict:
    """Validate a proposed Purchase Order against hard liquidity and ROI rules."""
    notes: list[str] = []
    blocked = False

    net_benefit = round(projected_loss_saved_idr - po_total_idr, 2)
    free_spendable_cash = policy.available_cash_idr - policy.min_cash_reserve_idr

    if po_total_idr > free_spendable_cash:
        blocked = True
        notes.append(
            f"LIQUIDITY_BREACH: PO amount (IDR {po_total_idr:,.0f}) exceeds free spendable "
            f"cash above reserve (IDR {max(0.0, free_spendable_cash):,.0f})."
        )

    if po_total_idr > policy.max_single_po_idr:
        blocked = True
        notes.append(
            f"AUTHORITY_CAP_EXCEEDED: PO amount (IDR {po_total_idr:,.0f}) exceeds autonomous "
            f"single-order cap (IDR {policy.max_single_po_idr:,.0f})."
        )

    required_value = po_total_idr * policy.min_net_benefit_ratio
    if projected_loss_saved_idr < required_value:
        blocked = True
        notes.append(
            f"ROI_THRESHOLD_UNMET: Projected loss saved (IDR {projected_loss_saved_idr:,.0f}) "
            f"is below {policy.min_net_benefit_ratio:.2f}x PO cost (IDR {required_value:,.0f})."
        )

    if not blocked:
        notes.append("ALL_GUARDRAILS_PASSED: Ready for Human-in-the-Loop (HITL) approval.")
        return GuardrailVerdict(
            status=ApprovalStatus.PENDING_HITL,
            notes=notes,
            net_financial_benefit_idr=net_benefit,
        )

    return GuardrailVerdict(
        status=ApprovalStatus.BLOCKED_BY_GUARDRAIL,
        notes=notes,
        net_financial_benefit_idr=net_benefit,
    )
