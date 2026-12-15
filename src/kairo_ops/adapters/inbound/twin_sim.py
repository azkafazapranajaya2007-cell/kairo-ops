from __future__ import annotations

import random
from dataclasses import dataclass
from enum import StrEnum

from kairo_ops.domain.models import MachineStatus, MachineTelemetry


class FaultMode(StrEnum):
    NONE = "NONE"
    BEARING_WEAR = "BEARING_WEAR"
    COOLANT_FAILURE = "COOLANT_FAILURE"
    SPINDLE_OVERLOAD = "SPINDLE_OVERLOAD"


@dataclass
class VirtualMachineSpec:
    machine_id: str
    base_temp_c: float
    base_vib_mm_s: float
    base_rpm: float
    nominal_output_hr: float
    fault_mode: FaultMode = FaultMode.NONE
    fault_ticks_remaining: int = 0


class IndustrialDigitalTwin:
    """Zero-hardware software simulator for industrial production machinery."""

    def __init__(self, seed: int | None = 42) -> None:
        self._rng = random.Random(seed)
        self._machines: dict[str, VirtualMachineSpec] = {
            "CNC-MILL-01": VirtualMachineSpec(
                machine_id="CNC-MILL-01",
                base_temp_c=62.0,
                base_vib_mm_s=1.8,
                base_rpm=12000.0,
                nominal_output_hr=120.0,
            ),
            "PRESS-HYD-02": VirtualMachineSpec(
                machine_id="PRESS-HYD-02",
                base_temp_c=54.0,
                base_vib_mm_s=2.4,
                base_rpm=1800.0,
                nominal_output_hr=200.0,
            ),
            "ROBOT-WELD-03": VirtualMachineSpec(
                machine_id="ROBOT-WELD-03",
                base_temp_c=48.0,
                base_vib_mm_s=1.1,
                base_rpm=3200.0,
                nominal_output_hr=90.0,
            ),
        }

    def list_machine_ids(self) -> list[str]:
        return list(self._machines.keys())

    def inject_fault(self, machine_id: str, fault_mode: FaultMode, duration_ticks: int = 8) -> bool:
        spec = self._machines.get(machine_id)
        if spec is None:
            return False
        spec.fault_mode = fault_mode
        spec.fault_ticks_remaining = duration_ticks
        return True

    def step_all(self) -> list[MachineTelemetry]:
        """Advance simulation by one tick across all virtual machines."""
        frames: list[MachineTelemetry] = []
        for spec in self._machines.values():
            temp = spec.base_temp_c + self._rng.gauss(0.0, 0.45)
            vib = max(0.1, spec.base_vib_mm_s + self._rng.gauss(0.0, 0.08))
            rpm = max(0.0, spec.base_rpm + self._rng.gauss(0.0, 25.0))
            output = max(0.0, spec.nominal_output_hr + self._rng.gauss(0.0, 1.5))
            status = MachineStatus.NOMINAL

            if spec.fault_ticks_remaining > 0:
                spec.fault_ticks_remaining -= 1
                if spec.fault_mode == FaultMode.BEARING_WEAR:
                    vib += self._rng.uniform(4.8, 6.5)
                    temp += self._rng.uniform(6.0, 10.0)
                    output *= 0.45
                    status = MachineStatus.CRITICAL
                elif spec.fault_mode == FaultMode.COOLANT_FAILURE:
                    temp += self._rng.uniform(22.0, 32.0)
                    output *= 0.30
                    status = MachineStatus.CRITICAL
                elif spec.fault_mode == FaultMode.SPINDLE_OVERLOAD:
                    vib += self._rng.uniform(3.2, 4.5)
                    rpm *= 0.65
                    output *= 0.50
                    status = MachineStatus.DEGRADING

                if spec.fault_ticks_remaining == 0:
                    spec.fault_mode = FaultMode.NONE

            frames.append(
                MachineTelemetry(
                    machine_id=spec.machine_id,
                    temperature_c=round(temp, 2),
                    vibration_mm_s=round(vib, 3),
                    rpm=round(rpm, 1),
                    output_units_per_hr=round(output, 1),
                    status=status,
                )
            )
        return frames
