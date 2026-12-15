# Kairo-Ops (`v0.1.0`) — Autonomous OT-to-ERP Closed-Loop Orchestrator

[![Release](https://img.shields.io/badge/release-v0.1.0-10b981?style=flat-square)](https://github.com/azkafazapranajaya2007-cell/kairo-ops)
[![Architecture](https://img.shields.io/badge/Architecture-Hexagonal_%26_Closed--Loop-a855f7?style=flat-square)](#system-architecture)
[![Type Safety](https://img.shields.io/badge/Mypy-Strict_100%25-38bdf8?style=flat-square)](#quality-gates--quickstart)
[![CI Status](https://img.shields.io/badge/Quality_Gate-Ruff_%2B_Pytest_7%2F7-f59e0b?style=flat-square)](#quality-gates--quickstart)

**Kairo-Ops** is a zero-hardware, full-software **Closed-Loop Operational Technology (OT) to Enterprise Resource Planning (ERP) Orchestrator**. It bridges real-time industrial telemetry anomaly detection (`IndustrialDigitalTwin`) with deterministic downtime unit economics, multi-criteria supplier scoring, hard financial liquidity guardrails, and a **Human-in-the-Loop (HITL)** WebSocket Command Center.

---

## Core Architectural Layers

| Layer / Module | Domain Responsibility | Execution & Governance Role |
| :--- | :--- | :--- |
| **`domain/calculators.py`** | SPC Anomaly & Unit Economics Engine | Computes sensor-floor Z-scores, hourly contribution margin bleed, and risk-adjusted vendor total economic cost. |
| **`domain/guardrails.py`** | Corporate Financial Policy Gate | Enforces hard free-cash liquidity reserves, single-PO authority caps, and minimum ROI thresholds (`BLOCKED_BY_GUARDRAIL`). |
| **`application/orchestrator.py`** | Autonomous Closed-Loop State Machine | Evaluates sliding telemetry windows, isolates baseline pollution, drafts optimal Purchase Orders, and logs reasoning traces. |
| **`adapters/inbound/twin_sim.py`** | Zero-Hardware Industrial Digital Twin | Simulates multi-machine production telemetry (`CNC-MILL-01`, `PRESS-HYD-02`, `ROBOT-WELD-03`) with live fault injection. |
| **`adapters/outbound/sqlite_repo.py`** | Async ERP Persistence & Audit Ledger | Stores spare-part inventory, supplier SLAs, PO approval states, and immutable governance audit trails via `aiosqlite`. |

---

## System Architecture

```text
+-------------------------------------------------------------------+
|         Inbound: Industrial Digital Twin Simulator (Rp 0)         |
|   [CNC-MILL-01]   [PRESS-HYD-02]   [ROBOT-WELD-03] + Fault API    |
+---------------------------------+---------------------------------+
                                  |
             Real-Time Telemetry Frames (1 Hz Async Loop)
                                  |
                                  v
+-------------------------------------------------------------------+
|              Kairo-Ops Hexagonal Core (v0.1.0)                    |
|  • SPC Z-Score Detector (Noise-Floor Stabilized Sliding Window)   |
|  • Deterministic Downtime Unit Economics & Vendor Optimizer       |
|  • Hard Financial Guardrails & Human-in-the-Loop (HITL) Gate      |
+-----------------+----------------+----------------+---------------+
                  |                |                |
                  v                v                v
        [SQLite ERP Ledger]  [WebSocket UI]  [Audit Trail Log]
```

---

## Verification Scenarios (`localhost:8000`)

1. **Autonomous Procurement & HITL Approval (`CNC-MILL-01`):** Injecting `BEARING_WEAR` triggers a vibration Z-score spike, detects zero warehouse stock for `BRG-7208-CERAMIC`, selects *Nippon Bearing Express* (`4.0h` lead time) to minimize margin bleed, passes all liquidity guardrails, and queues a `PENDING_HITL` Purchase Order for operator sign-off.
2. **Liquidity & Authority Guardrail Enforcement (`ROBOT-WELD-03`):** Injecting `SPINDLE_OVERLOAD` triggers procurement evaluation for `SERVO-ARM-X9` (`IDR 28,500,000`), which is automatically intercepted and rejected (`BLOCKED_BY_GUARDRAIL`) because it breaches free spendable cash above corporate reserve and single-order authority caps.

---

## Quality Gates & Quickstart

```bash
# 1. Setup isolated environment & install strict dev tooling
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 2. Run international quality gates (Ruff format/lint, Mypy strict, Unit & E2E Pytest)
make check

# 3. Launch live Digital Twin & WebSocket Command Center at http://localhost:8000
make run
```

---

## Author

**Azka Faza Pranajaya (Az)** — Information Systems, Telkom University Jakarta
