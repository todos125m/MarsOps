"""Fresh Java simulations, independent of archived validation traces."""

import json
import sys
from pathlib import Path

from .live import EVENTS, Bridge, run

ROOT = Path("evidence/m08")
DAYS = (90, 180, 500)
PARTIAL = ((1056, "nuclear", 0.12), *EVENTS[1:])
REPEAT = (PARTIAL[0], (1073, "nuclear", 0.12), *PARTIAL[1:])
# Baseline keeps v0.5 protected rules. The partial outage does not trigger those rules.
TRIALS = {
    "repeat_old": ("protected", REPEAT),
    "repeat": ("repair", REPEAT),
    "baseline": ("protected", PARTIAL),
    "nominal": ("ice", None),
    "crisis": ("repair", None),
    "partial": ("repair", PARTIAL),
}


def main(names):
    for name in names:
        case, events = TRIALS[name]
        dest = ROOT / name
        dest.mkdir(exist_ok=True, parents=True)
        records = []
        with Bridge() as bridge:
            for d in DAYS:
                policy = None
                if name not in ("baseline", "repeat_old"):
                    from .decision import Agent

                    policy = Agent()
                r = run(bridge, case, d, events=events, policy=policy, destination=dest)
                (dest / f"{case}_{d}.csv").replace(dest / f"{d}.csv")
                r["trial"] = name
                records.append(r)
                print(
                    name,
                    d,
                    r["first_flags"],
                    r["totals"]["critical_unmet_kwh"],
                    r["alive"],
                    flush=True,
                )
        (dest / "runs.json").write_text(json.dumps(records, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(sys.argv[1:] or list(TRIALS))
