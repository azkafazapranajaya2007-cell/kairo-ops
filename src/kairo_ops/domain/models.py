from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class MachineStatus(StrEnum):
    NOMINAL = "NOMINAL"
    DEGRADING = "DEGRADING"
    CRITICAL = "CRITICAL"
    OFFLINE = "OFFLINE"


class IncidentSeverity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ApprovalStatus(StrEnum):
    PENDING_HITL = "PENDING_HITL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    BLOCKED_BY_GUARDRAIL = "BLOCKED_BY_GUARDRAIL"


class MachineTelemetry(BaseModel):
    """Raw operational telemetry emitted by the Digital Twin or OT gateway."""

    model_config = ConfigDict(frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    machine_id: str = Field(..., min_length=2, examples=["CNC-MILL-01"])
    temperature_c: float = Field(..., ge=-50.0, le=500.0)
    vibration_mm_s: float = Field(..., ge=0.0, le=100.0)
    rpm: float = Field(..., ge=0.0, le=50000.0)
    output_units_per_hr: float = Field(..., ge=0.0)
    status: MachineStatus = MachineStatus.NOMINAL


class SparePart(BaseModel):
    """Inventory record for critical replacement components in ERP."""

    sku: str = Field(..., min_length=3, examples=["BRG-7208-CERAMIC"])
    name: str
    compatible_machine_id: str
    stock_on_hand: int = Field(..., ge=0)
    reorder_point: int = Field(..., ge=0)
    unit_cost_idr: float = Field(..., gt=0.0)


class SupplierProfile(BaseModel):
    """Vendor performance metrics for autonomous procurement scoring."""

    supplier_id: str
    name: str
    sku: str
    unit_price_idr: float = Field(..., gt=0.0)
    lead_time_hours: float = Field(..., gt=0.0)
    reliability_score: float = Field(..., ge=0.0, le=1.0)
    payment_terms_days: int = Field(default=30, ge=0)


class IncidentAssessment(BaseModel):
    """Deterministic + Agentic evaluation of a detected machine anomaly."""

    incident_id: UUID = Field(default_factory=uuid4)
    detected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    machine_id: str
    severity: IncidentSeverity
    anomaly_z_score: float
    trigger_metric: str
    estimated_downtime_hours: float = Field(..., gt=0.0)
    hourly_margin_loss_idr: float = Field(..., ge=0.0)
    total_projected_loss_idr: float = Field(..., ge=0.0)
    required_sku: str
    stock_shortfall: int = Field(..., ge=0)


class PurchaseOrderDraft(BaseModel):
    """Proposed procurement action awaiting Human-in-the-Loop (HITL) gate."""

    po_id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    supplier_id: str
    supplier_name: str
    sku: str
    quantity: int = Field(..., gt=0)
    total_amount_idr: float = Field(..., gt=0.0)
    expected_lead_time_hours: float
    net_financial_benefit_idr: float
    reasoning_trace: str
    guardrail_notes: list[str] = Field(default_factory=list)
    status: ApprovalStatus = ApprovalStatus.PENDING_HITL
