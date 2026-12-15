from __future__ import annotations

from collections import defaultdict, deque
from uuid import UUID

from kairo_ops.application.ports import ErpRepositoryPort
from kairo_ops.domain.calculators import (
    calculate_downtime_loss,
    classify_severity,
    compute_z_score,
    score_supplier,
)
from kairo_ops.domain.guardrails import evaluate_po_guardrails
from kairo_ops.domain.models import (
    ApprovalStatus,
    IncidentAssessment,
    IncidentSeverity,
    MachineTelemetry,
    PurchaseOrderDraft,
)


class KairoOrchestrator:
    """Closed-loop OT-to-ERP anomaly detection and autonomous procurement engine."""

    def __init__(
        self,
        repo: ErpRepositoryPort,
        window_size: int = 20,
        min_warmup_samples: int = 8,
        z_threshold: float = 3.2,
        cooldown_ticks: int = 12,
    ) -> None:
        self._repo = repo
        self._window_size = window_size
        self._min_warmup_samples = min_warmup_samples
        self._z_threshold = z_threshold
        self._cooldown_ticks = cooldown_ticks

        self._temp_history: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=window_size))
        self._vib_history: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=window_size))
        self._cooldown_counter: dict[str, int] = defaultdict(int)
        self._latest_telemetry: dict[str, MachineTelemetry] = {}

    @property
    def latest_telemetry(self) -> dict[str, MachineTelemetry]:
        return dict(self._latest_telemetry)

    async def process_telemetry(
        self, telemetry: MachineTelemetry
    ) -> tuple[IncidentAssessment | None, PurchaseOrderDraft | None]:
        """Ingest one telemetry frame, evaluate statistical drift, and trigger ERP workflow."""
        mid = telemetry.machine_id
        self._latest_telemetry[mid] = telemetry

        if self._cooldown_counter[mid] > 0:
            self._cooldown_counter[mid] -= 1

        temp_window = self._temp_history[mid]
        vib_window = self._vib_history[mid]

        # Collect sufficient baseline samples before enabling anomaly detection
        if len(temp_window) < self._min_warmup_samples:
            temp_window.append(telemetry.temperature_c)
            vib_window.append(telemetry.vibration_mm_s)
            return None, None

        z_temp = compute_z_score(telemetry.temperature_c, temp_window, min_std=0.6)
        z_vib = compute_z_score(telemetry.vibration_mm_s, vib_window, min_std=0.12)

        # Only append nominal points to keep baseline unpolluted by spikes
        if max(abs(z_temp), abs(z_vib)) < self._z_threshold:
            temp_window.append(telemetry.temperature_c)
            vib_window.append(telemetry.vibration_mm_s)
            return None, None

        if self._cooldown_counter[mid] > 0:
            return None, None

        # Trigger anomaly assessment
        self._cooldown_counter[mid] = self._cooldown_ticks
        if abs(z_vib) >= abs(z_temp):
            peak_z = round(z_vib, 2)
            trigger_metric = f"vibration_mm_s ({telemetry.vibration_mm_s:.2f} mm/s)"
        else:
            peak_z = round(z_temp, 2)
            trigger_metric = f"temperature_c ({telemetry.temperature_c:.1f} C)"

        severity = classify_severity(peak_z)
        if severity == IncidentSeverity.LOW:
            return None, None

        return await self._run_erp_response(telemetry, peak_z, trigger_metric, severity)

    async def _run_erp_response(
        self,
        telemetry: MachineTelemetry,
        peak_z: float,
        trigger_metric: str,
        severity: IncidentSeverity,
    ) -> tuple[IncidentAssessment, PurchaseOrderDraft | None]:
        mid = telemetry.machine_id
        nominal_units, margin_per_unit, sku = await self._repo.get_machine_baseline_config(mid)
        part = await self._repo.get_spare_part(sku)
        suppliers = await self._repo.list_suppliers_for_sku(sku)

        stock_on_hand = part.stock_on_hand if part else 0
        reorder_target = part.reorder_point if part else 1
        shortfall = max(0, (reorder_target + 1) - stock_on_hand)

        # Choose optimal supplier if procurement is needed, else estimate internal repair time
        repair_install_hours = 2.5
        best_supplier = None
        if shortfall > 0 and suppliers:
            hourly_est, _ = calculate_downtime_loss(
                nominal_units, telemetry.output_units_per_hr, margin_per_unit, 1.0
            )
            best_supplier = min(
                suppliers,
                key=lambda s: score_supplier(s, shortfall, hourly_est, repair_install_hours),
            )
            recovery_hours = best_supplier.lead_time_hours + repair_install_hours
        else:
            recovery_hours = repair_install_hours

        hourly_loss, total_loss = calculate_downtime_loss(
            nominal_units_per_hr=nominal_units,
            current_units_per_hr=telemetry.output_units_per_hr,
            contribution_margin_per_unit_idr=margin_per_unit,
            expected_repair_and_lead_hours=recovery_hours,
        )

        incident = IncidentAssessment(
            machine_id=mid,
            severity=severity,
            anomaly_z_score=peak_z,
            trigger_metric=trigger_metric,
            estimated_downtime_hours=round(recovery_hours, 2),
            hourly_margin_loss_idr=hourly_loss,
            total_projected_loss_idr=total_loss,
            required_sku=sku,
            stock_shortfall=shortfall,
        )
        await self._repo.save_incident(incident)
        await self._repo.append_audit_log(
            actor="KAIRO-DETECTOR",
            action="INCIDENT_DETECTED",
            details=(
                f"{mid} triggered {severity} anomaly on {trigger_metric} (Z={peak_z}). "
                f"Projected downtime loss: IDR {total_loss:,.0f}."
            ),
        )

        if shortfall == 0 or best_supplier is None:
            await self._repo.append_audit_log(
                actor="KAIRO-AGENT",
                action="INTERNAL_STOCK_ALLOCATED",
                details=f"SKU {sku} available on hand ({stock_on_hand} units). No PO required.",
            )
            return incident, None

        po_total = round(best_supplier.unit_price_idr * shortfall, 2)
        policy = await self._repo.get_financial_policy()
        verdict = evaluate_po_guardrails(
            po_total_idr=po_total,
            projected_loss_saved_idr=total_loss,
            policy=policy,
        )

        reasoning = (
            f"Detected {severity} drift on {mid} via {trigger_metric} (Z={peak_z}). "
            f"Warehouse stock for {sku} is {stock_on_hand} (shortfall {shortfall} units). "
            f"Selected {best_supplier.name} (lead time {best_supplier.lead_time_hours}h, "
            f"reliability {best_supplier.reliability_score:.0%}) to mitigate "
            f"IDR {hourly_loss:,.0f}/hr margin bleed. "
            f"Net economic benefit: IDR {verdict.net_financial_benefit_idr:,.0f}."
        )

        po_draft = PurchaseOrderDraft(
            incident_id=incident.incident_id,
            supplier_id=best_supplier.supplier_id,
            supplier_name=best_supplier.name,
            sku=sku,
            quantity=shortfall,
            total_amount_idr=po_total,
            expected_lead_time_hours=best_supplier.lead_time_hours,
            net_financial_benefit_idr=verdict.net_financial_benefit_idr,
            reasoning_trace=reasoning,
            guardrail_notes=verdict.notes,
            status=verdict.status,
        )
        await self._repo.save_po_draft(po_draft)
        await self._repo.append_audit_log(
            actor="KAIRO-AGENT",
            action=f"PO_DRAFT_{verdict.status}",
            details=(
                f"PO {po_draft.po_id} for {shortfall}x {sku} via {best_supplier.name} "
                f"(IDR {po_total:,.0f}) -> {verdict.status}."
            ),
        )
        return incident, po_draft

    async def decide_po(self, po_id: UUID, approve: bool) -> PurchaseOrderDraft | None:
        """Human-in-the-Loop (HITL) decision handler."""
        new_status = ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED
        updated = await self._repo.update_po_status(po_id, new_status)
        if updated is not None:
            await self._repo.append_audit_log(
                actor="HUMAN-OPERATOR",
                action=f"PO_{new_status}",
                details=f"Operator set PO {po_id} ({updated.sku}) to {new_status}.",
            )
        return updated
