"""Paired schedule sensitivity at fixed initial reserves and identical double faults."""

import csv
import json
import os

from marsops.integrations.biosim import BioSimAdapter, parse_scenario

from .build import build, read_profile
from .run import DEST, simulate, summary


def main():
    c = read_profile()
    if c["schedule"][-1] != ["leisure", 2, 1]:
        raise ValueError("This experiment expects the supplied baseline schedule")
    c["schedule"][-1] = ["mission", 2, 3]
    xml = build(c)
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "higher_workload.biosim").write_bytes(xml)
    with BioSimAdapter(
        "http://127.0.0.1:" + os.environ.get("BIOSIM_PORT", "18039")
    ) as api:
        rows = simulate(api, c, "double", 144)
    report = summary(rows)
    report["scenario"] = parse_scenario(xml).digest
    report["engine"] = os.environ.get("BIOSIM_REV", "unverified")
    (DEST / "higher_workload.json").write_text(json.dumps(report, indent=2))
    with (DEST / "higher_workload.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(report["first_flags"], report["daily"][0])


if __name__ == "__main__":
    main()
