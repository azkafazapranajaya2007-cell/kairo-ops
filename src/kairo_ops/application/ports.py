from __future__ import annotations

from typing import Protocol
from uuid import UUID

from kairo_ops.domain.guardrails import FinancialPolicy
from kairo_ops.domain.models import (
    ApprovalStatus,
    IncidentAssessment,
    MachineTelemetry,
    PurchaseOrderDraft,
    SparePart,
    SupplierProfile,
)


class TelemetryEventBusPort(Protocol):
    """Abstract event bus for publishing and consuming OT telemetry streams."""

    async def publish_telemetry(self, telemetry: MachineTelemetry) -> None: ...


class ErpRepositoryPort(Protocol):
    """Abstract persistence contract for ERP inventory, suppliers, incidents, and POs."""

    async def get_machine_baseline_config(self, machine_id: str) -> tuple[float, float, str]:
        """Return (nominal_units_per_hr, margin_per_unit_idr, primary_spare_part_sku)."""
        ...

    async def get_spare_part(self, sku: str) -> SparePart | None: ...

    async def list_suppliers_for_sku(self, sku: str) -> list[SupplierProfile]: ...

    async def get_financial_policy(self) -> FinancialPolicy: ...

    async def save_incident(self, incident: IncidentAssessment) -> None: ...

    async def save_po_draft(self, po: PurchaseOrderDraft) -> None: ...

    async def update_po_status(
        self, po_id: UUID, status: ApprovalStatus
    ) -> PurchaseOrderDraft | None: ...

    async def list_incidents(self) -> list[IncidentAssessment]: ...

    async def list_po_drafts(self) -> list[PurchaseOrderDraft]: ...

    async def append_audit_log(self, actor: str, action: str, details: str) -> None: ...

    async def list_audit_logs(self) -> list[dict[str, str]]: ...
