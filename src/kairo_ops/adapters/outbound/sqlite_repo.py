from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import aiosqlite

from kairo_ops.domain.guardrails import FinancialPolicy
from kairo_ops.domain.models import (
    ApprovalStatus,
    IncidentAssessment,
    PurchaseOrderDraft,
    SparePart,
    SupplierProfile,
)


class SqliteErpRepository:
    """Async SQLite persistence adapter implementing ErpRepositoryPort."""

    def __init__(self, db_path: str | Path = "kairo_ops.db") -> None:
        self._db_path = str(db_path)

    async def initialize(self) -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS machine_configs (
                    machine_id TEXT PRIMARY KEY,
                    nominal_units_per_hr REAL NOT NULL,
                    margin_per_unit_idr REAL NOT NULL,
                    primary_sku TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS spare_parts (
                    sku TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    compatible_machine_id TEXT NOT NULL,
                    stock_on_hand INTEGER NOT NULL,
                    reorder_point INTEGER NOT NULL,
                    unit_cost_idr REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS suppliers (
                    supplier_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    unit_price_idr REAL NOT NULL,
                    lead_time_hours REAL NOT NULL,
                    reliability_score REAL NOT NULL,
                    payment_terms_days INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS financial_policy (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    available_cash_idr REAL NOT NULL,
                    min_cash_reserve_idr REAL NOT NULL,
                    max_single_po_idr REAL NOT NULL,
                    min_net_benefit_ratio REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    detected_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS po_drafts (
                    po_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL
                );
                """
            )
            await self._seed_defaults(db)
            await db.commit()

    async def _seed_defaults(self, db: aiosqlite.Connection) -> None:
        cursor = await db.execute("SELECT COUNT(*) FROM machine_configs")
        row = await cursor.fetchone()
        if row and row[0] > 0:
            return

        await db.executemany(
            "INSERT INTO machine_configs VALUES (?, ?, ?, ?)",
            [
                ("CNC-MILL-01", 120.0, 45_000.0, "BRG-7208-CERAMIC"),
                ("PRESS-HYD-02", 200.0, 30_000.0, "VALVE-HYD-PRO"),
                ("ROBOT-WELD-03", 90.0, 25_000.0, "SERVO-ARM-X9"),
            ],
        )

        await db.executemany(
            "INSERT INTO spare_parts VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    "BRG-7208-CERAMIC",
                    "High-Speed Ceramic Spindle Bearing",
                    "CNC-MILL-01",
                    0,
                    1,
                    4_200_000.0,
                ),
                (
                    "VALVE-HYD-PRO",
                    "Proportional Hydraulic Relief Valve",
                    "PRESS-HYD-02",
                    2,
                    1,
                    3_500_000.0,
                ),
                (
                    "SERVO-ARM-X9",
                    "6-Axis Precision Servo Actuator",
                    "ROBOT-WELD-03",
                    0,
                    0,
                    28_000_000.0,
                ),
            ],
        )

        await db.executemany(
            "INSERT INTO suppliers VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                ("SUP-01", "PT Presisi Nusantara", "BRG-7208-CERAMIC", 4_100_000.0, 36.0, 0.91, 30),
                (
                    "SUP-02",
                    "Nippon Bearing Express",
                    "BRG-7208-CERAMIC",
                    5_400_000.0,
                    4.0,
                    0.99,
                    45,
                ),
                ("SUP-03", "Kyoto Robotics Supply", "SERVO-ARM-X9", 28_500_000.0, 12.0, 0.98, 30),
            ],
        )

        await db.execute(
            "INSERT INTO financial_policy VALUES (1, ?, ?, ?, ?)",
            (55_000_000.0, 30_000_000.0, 20_000_000.0, 1.15),
        )

        await db.execute(
            "INSERT INTO audit_logs (timestamp, actor, action, details) VALUES (?, ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(),
                "SYSTEM-INIT",
                "ERP_SEEDED",
                "Initialized default plant machinery, inventory, suppliers, and guardrails.",
            ),
        )

    async def get_machine_baseline_config(self, machine_id: str) -> tuple[float, float, str]:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "SELECT nominal_units_per_hr, margin_per_unit_idr, primary_sku "
                "FROM machine_configs WHERE machine_id = ?",
                (machine_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                return 100.0, 20_000.0, "GEN-PART-01"
            return float(row[0]), float(row[1]), str(row[2])

    async def get_spare_part(self, sku: str) -> SparePart | None:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("SELECT * FROM spare_parts WHERE sku = ?", (sku,))
            row = await cursor.fetchone()
            if row is None:
                return None
            return SparePart(
                sku=str(row[0]),
                name=str(row[1]),
                compatible_machine_id=str(row[2]),
                stock_on_hand=int(row[3]),
                reorder_point=int(row[4]),
                unit_cost_idr=float(row[5]),
            )

    async def list_suppliers_for_sku(self, sku: str) -> list[SupplierProfile]:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("SELECT * FROM suppliers WHERE sku = ?", (sku,))
            rows = await cursor.fetchall()
            return [
                SupplierProfile(
                    supplier_id=str(r[0]),
                    name=str(r[1]),
                    sku=str(r[2]),
                    unit_price_idr=float(r[3]),
                    lead_time_hours=float(r[4]),
                    reliability_score=float(r[5]),
                    payment_terms_days=int(r[6]),
                )
                for r in rows
            ]

    async def get_financial_policy(self) -> FinancialPolicy:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("SELECT * FROM financial_policy WHERE id = 1")
            row = await cursor.fetchone()
            if row is None:
                return FinancialPolicy(50_000_000.0, 20_000_000.0, 15_000_000.0, 1.15)
            return FinancialPolicy(
                available_cash_idr=float(row[1]),
                min_cash_reserve_idr=float(row[2]),
                max_single_po_idr=float(row[3]),
                min_net_benefit_ratio=float(row[4]),
            )

    async def save_incident(self, incident: IncidentAssessment) -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO incidents VALUES (?, ?, ?)",
                (
                    str(incident.incident_id),
                    incident.model_dump_json(),
                    incident.detected_at.isoformat(),
                ),
            )
            await db.commit()

    async def save_po_draft(self, po: PurchaseOrderDraft) -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO po_drafts VALUES (?, ?, ?)",
                (str(po.po_id), po.model_dump_json(), po.created_at.isoformat()),
            )
            await db.commit()

    async def update_po_status(
        self, po_id: UUID, status: ApprovalStatus
    ) -> PurchaseOrderDraft | None:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM po_drafts WHERE po_id = ?", (str(po_id),)
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            po = PurchaseOrderDraft.model_validate_json(str(row[0]))
            if po.status == ApprovalStatus.BLOCKED_BY_GUARDRAIL:
                return po
            updated = po.model_copy(update={"status": status})
            await db.execute(
                "UPDATE po_drafts SET payload_json = ? WHERE po_id = ?",
                (updated.model_dump_json(), str(po_id)),
            )
            await db.commit()
            return updated

    async def list_incidents(self) -> list[IncidentAssessment]:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM incidents ORDER BY detected_at DESC LIMIT 25"
            )
            rows = await cursor.fetchall()
            return [IncidentAssessment.model_validate_json(str(r[0])) for r in rows]

    async def list_po_drafts(self) -> list[PurchaseOrderDraft]:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM po_drafts ORDER BY created_at DESC LIMIT 25"
            )
            rows = await cursor.fetchall()
            return [PurchaseOrderDraft.model_validate_json(str(r[0])) for r in rows]

    async def append_audit_log(self, actor: str, action: str, details: str) -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO audit_logs (timestamp, actor, action, details) VALUES (?, ?, ?, ?)",
                (datetime.now(UTC).isoformat(), actor, action, details),
            )
            await db.commit()

    async def list_audit_logs(self) -> list[dict[str, str]]:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "SELECT timestamp, actor, action, details FROM audit_logs ORDER BY id DESC LIMIT 40"
            )
            rows = await cursor.fetchall()
            return [
                {
                    "timestamp": str(r[0]),
                    "actor": str(r[1]),
                    "action": str(r[2]),
                    "details": str(r[3]),
                }
                for r in rows
            ]
