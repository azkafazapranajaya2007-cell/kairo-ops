from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from kairo_ops.adapters.inbound.twin_sim import FaultMode, IndustrialDigitalTwin
from kairo_ops.adapters.outbound.sqlite_repo import SqliteErpRepository
from kairo_ops.application.orchestrator import KairoOrchestrator


class FaultInjectionRequest(BaseModel):
    machine_id: str
    fault_mode: FaultMode
    duration_ticks: int = 8


class PoDecisionRequest(BaseModel):
    approve: bool


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self._connections:
            self._connections.remove(ws)

    async def broadcast(self, message: str) -> None:
        dead: list[WebSocket] = []
        for ws in self._connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


def create_app(db_path: str | Path = "kairo_ops.db") -> FastAPI:
    repo = SqliteErpRepository(db_path=db_path)
    orchestrator = KairoOrchestrator(repo=repo)
    twin = IndustrialDigitalTwin()
    ws_manager = ConnectionManager()

    async def build_snapshot() -> dict[str, object]:
        policy = await repo.get_financial_policy()
        incidents = await repo.list_incidents()
        pos = await repo.list_po_drafts()
        audits = await repo.list_audit_logs()
        telemetry = {
            mid: frame.model_dump(mode="json")
            for mid, frame in orchestrator.latest_telemetry.items()
        }
        return {
            "telemetry": telemetry,
            "policy": {
                "available_cash_idr": policy.available_cash_idr,
                "min_cash_reserve_idr": policy.min_cash_reserve_idr,
                "max_single_po_idr": policy.max_single_po_idr,
            },
            "incidents": [i.model_dump(mode="json") for i in incidents],
            "po_drafts": [p.model_dump(mode="json") for p in pos],
            "audit_logs": audits,
        }

    async def simulation_loop() -> None:
        while True:
            frames = twin.step_all()
            for frame in frames:
                await orchestrator.process_telemetry(frame)
            snapshot = await build_snapshot()
            await ws_manager.broadcast(json.dumps(snapshot))
            await asyncio.sleep(1.0)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await repo.initialize()
        # Warm up baseline window with 15 nominal ticks before starting live stream
        for _ in range(15):
            for frame in twin.step_all():
                await orchestrator.process_telemetry(frame)
        task = asyncio.create_task(simulation_loop())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="Kairo-Ops Command Center", version="0.1.0", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def serve_dashboard() -> str:
        html_path = Path(__file__).resolve().parents[2] / "web" / "index.html"
        return html_path.read_text(encoding="utf-8")

    @app.get("/api/state")
    async def get_state() -> dict[str, object]:
        return await build_snapshot()

    @app.post("/api/inject-fault")
    async def inject_fault(req: FaultInjectionRequest) -> dict[str, str]:
        ok = twin.inject_fault(req.machine_id, req.fault_mode, req.duration_ticks)
        if not ok:
            raise HTTPException(status_code=404, detail="Unknown machine_id")
        await repo.append_audit_log(
            actor="DIGITAL-TWIN",
            action="FAULT_INJECTED",
            details=f"Injected {req.fault_mode} into {req.machine_id} for {req.duration_ticks}t.",
        )
        return {"status": "injected", "machine_id": req.machine_id, "fault": req.fault_mode}

    @app.post("/api/po/{po_id}/decide")
    async def decide_po(po_id: UUID, req: PoDecisionRequest) -> dict[str, object]:
        updated = await orchestrator.decide_po(po_id, req.approve)
        if updated is None:
            raise HTTPException(status_code=404, detail="Purchase Order not found")
        return updated.model_dump(mode="json")

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await ws_manager.connect(ws)
        try:
            snapshot = await build_snapshot()
            await ws.send_text(json.dumps(snapshot))
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(ws)

    return app


app = create_app()
