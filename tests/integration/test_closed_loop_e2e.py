from __future__ import annotations

from pathlib import Path

import pytest

from kairo_ops.adapters.inbound.twin_sim import FaultMode, IndustrialDigitalTwin
from kairo_ops.adapters.outbound.sqlite_repo import SqliteErpRepository
from kairo_ops.application.orchestrator import KairoOrchestrator
from kairo_ops.domain.models import ApprovalStatus


@pytest.mark.asyncio
async def test_closed_loop_fault_to_po_approval(tmp_path: Path) -> None:
    db_file = tmp_path / "test_kairo.db"
    repo = SqliteErpRepository(db_path=db_file)
    await repo.initialize()

    orchestrator = KairoOrchestrator(repo=repo, window_size=15, z_threshold=3.0, cooldown_ticks=10)
    twin = IndustrialDigitalTwin(seed=101)

    # 1. Warm-up baseline window with nominal telemetry
    for _ in range(12):
        for frame in twin.step_all():
            incident, po = await orchestrator.process_telemetry(frame)
            assert incident is None
            assert po is None

    # 2. Inject BEARING_WEAR into CNC-MILL-01 (stock=0, affordable spare part -> PENDING_HITL)
    assert twin.inject_fault("CNC-MILL-01", FaultMode.BEARING_WEAR, duration_ticks=5)
    triggered_po = None
    for frame in twin.step_all():
        incident, po = await orchestrator.process_telemetry(frame)
        if frame.machine_id == "CNC-MILL-01":
            assert incident is not None
            assert po is not None
            assert po.status == ApprovalStatus.PENDING_HITL
            assert po.supplier_name == "Nippon Bearing Express"
            triggered_po = po

    assert triggered_po is not None

    # 3. Human-in-the-Loop operator approves the PO
    approved = await orchestrator.decide_po(triggered_po.po_id, approve=True)
    assert approved is not None
    assert approved.status == ApprovalStatus.APPROVED

    # 4. Inject SPINDLE_OVERLOAD into ROBOT-WELD-03 (expensive servo -> BLOCKED_BY_GUARDRAIL)
    assert twin.inject_fault("ROBOT-WELD-03", FaultMode.SPINDLE_OVERLOAD, duration_ticks=5)
    for frame in twin.step_all():
        incident, po = await orchestrator.process_telemetry(frame)
        if frame.machine_id == "ROBOT-WELD-03":
            assert incident is not None
            assert po is not None
            assert po.status == ApprovalStatus.BLOCKED_BY_GUARDRAIL
