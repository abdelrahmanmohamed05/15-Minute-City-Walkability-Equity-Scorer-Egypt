"""Print the simulator's calibration error per area and category.

Run from the repository root:

    backend\\.venv\\Scripts\\python.exe backend\\scripts\\calibrate_simulator.py

For every area and service category with enough recorded walking times, the
predicted nearest time (straight-line distance times the calibrated detour,
divided by the walking speed) is compared with the recorded nearest time. The
table reports the median absolute error in minutes and the share of home
locations within +/-2 minutes.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.data_loader import DataService  # noqa: E402
from app.services.simulator_service import SimulatorService  # noqa: E402

AREAS = ("obour_city", "heliopolis", "nasr_city")


def main() -> int:
    simulator = SimulatorService(DataService())
    rows = []
    for area_id in AREAS:
        rows.extend(simulator.calibration_report(area_id))

    header = (
        f"{'area':<14} {'category':<18} {'detour':>7} {'samples':>8} {'med err':>8} "
        f"{'±2 min':>8} {'origins':>8} note"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        median_error = row["median_abs_error_min"]
        within = row["within_2min_share"]
        note = "area fallback" if row["used_area_fallback"] else ""
        print(
            f"{row['area_id']:<14} {row['category']:<18} "
            f"{row['detour_factor']:>7.3f} {row['detour_samples']:>8} "
            f"{'-' if median_error is None else f'{median_error:.2f}':>8} "
            f"{'-' if within is None else f'{within * 100:.1f}%':>8} "
            f"{row['valid_origin_count']:>8} {note}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
