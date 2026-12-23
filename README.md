# MarsOps

**Power management for a simulated six-person Mars habitat**

Research release 0.20.0 · Python 3.14 · [MIT license](LICENSE)

[**Launch the 3D mission console ↗**](https://todos125m.github.io/MarsOps/) · [Explore the results](evidence/adaptive20/report.md) · [Run the experiments](#quick-start) · [Controller design](docs/m20.md) · [Data sources](DATA_SOURCES.md)

When a reactor comes back online, should a habitat recharge its batteries immediately or keep the farm lights on? MarsOps tests that decision by replaying identical failures under different control policies. It tracks unserved power, oxygen, water, food and carbon dioxide removal over missions lasting 90, 180 or 500 days.

## Explore a mission in 3D

[Open the English replay in your browser](https://todos125m.github.io/MarsOps/). Select a 90-, 180- or 500-day mission, drag to orbit the habitat and select a module to inspect its capacity. Jump to a fault, a repair or a lighting shift. The slider covers every simulated hour.

The nine replays are deliberately selected examples. For each duration the exporter selects the largest critical energy saving in extended monitoring, the most shifted lighting in the replay cohort and the largest critical shortfall among new missions without a repeat fault. The comparison table uses all 3,600 missions. The three-dimensional habitat is illustrative. Recorded end-of-hour values come from M20, with a static view when WebGL is unavailable.

To rebuild the console data, run `python -m scripts.replay20` from the repository root and open `docs/index.html`. The exporter checks simulated results against the published M20 records before writing the frames. The website uses local assets and requires no simulation server.

## What changed in M20

M20 estimates when another failure might occur and can move missed farm lighting to hours with surplus generation. Across **3,600 paired simulations**, no mission had a larger critical energy shortfall than under the open-ended M19 controller.

| Mission set | Missions | Costly under M19 | Costly under M20 | Critical energy saved |
|---|---:|---:|---:|---:|
| Historical replay | 2,400 | 95 | 78 | 0.00 kWh |
| New scenarios | 600 | 26 | 25 | 0.00 kWh |
| Extended monitoring | 600 | 21 | 21 | 53.79 kWh |

**Why the distinction matters.** The 17.9% reduction in historical costly missions came from rescheduling lighting. With that feature disabled, all 95 cases remained. Only one costly case disappeared on the new standard scenarios. During extended monitoring, nine missions saw smaller critical shortages. The older controller stopped processing sensor data after 24 hours, so this comparison also measures the benefit of longer monitoring.

A mission counts as *costly* when at least one of six resource deficits increases relative to the fixed M13 reference and none decreases. The term describes resource losses, not money. Zero increases in critical shortfall still allows shortages in both policies.

[Full comparison and confidence intervals](evidence/adaptive20/report.md) · [Mission-level CSV](evidence/adaptive20/cases.csv) · [Machine-readable summary](evidence/adaptive20/summary.json)

## Quick start

Use Python 3.14 from the repository root. The published experiments use the standard library and bundled data. Once cloned, the commands below run offline without Java, API keys or additional packages.

```sh
git clone https://github.com/todos125m/MarsOps.git
cd MarsOps
python -m unittest discover -s tests
python -m scripts.report20
```

The test suite checks the models, dispatch rules and reports. The last command rebuilds the [M20 report](evidence/adaptive20/report.md) from stored mission outputs.

### Rerun the simulation

```sh
python -m scripts.compare20
python -m scripts.report20
```

The comparison uses seven worker processes and rewrites the campaign outputs in [evidence/adaptive20](evidence/adaptive20/). To refit the timing model first, run `python -m scripts.train20`. Use a separate checkout if you want to preserve the original files for comparison.

## How a decision is made

```mermaid
flowchart LR
    S[Sensor readings] --> F[Failure timing]
    F --> P[Robust MPC]
    E[Stored energy and load forecasts] --> P
    P --> G[Safety checks]
    G --> D[Hourly dispatch]
    D --> L[Surplus lighting]
    D --> H[Habitat state]
    L --> H
    H --> E
```

1. **Estimate failure timing.** The latest four sensor readings update the probability of a repeat failure and its likely onset over the next four hours. Monitoring continues as long as readings arrive.
2. **Plan reserves.** Model predictive control (MPC) compares charging plans over 30 hours. It weighs expected losses and conditional value at risk (CVaR), which measures losses in the worst part of the forecast distribution.
3. **Dispatch one hour.** The controller checks the proposed command against resource limits. The lighting scheduler can use energy left after ordinary demand and battery charging. Deferred work expires after 48 hours.

## Research record

| Release | Research question | Evidence |
|---|---|---|
| [M20](docs/m20.md) | Can continuous monitoring and delayed lighting reduce losses? | [Timing model](docs/horizon20.md) · [Paired trials](evidence/adaptive20/report.md) |
| [M19](docs/m19.md) | How does risk calibration affect charging decisions? | [Calibration](docs/calibration19.md) · [Exposure sensitivity](evidence/adaptive19/report.md) |
| [M18](docs/m18.md) | How do physical estimates change reserve planning? | [Planning assumptions](docs/physics18.md) · [Controller comparison](evidence/integration18/report.md) |
| M17 | How closely do individual models match measurements? | [Viking 2](evidence/physics17/weather/summary.json) · [Opportunity](evidence/physics17/dust/results.json) · [LG M50](evidence/physics17/battery/summary.json) |

The original M17 methods notes are in Persian. The [English data guide](DATA_SOURCES.md) explains their inputs, processing and attribution.

## Scope and limitations

The campaign uses synthetic failures and simplified resource balances. Weather and dust measurements come from different Martian sites. Battery measurements come from individual cells tested on Earth. The simulator assumes delayed lighting delivers equivalent service. That assumption needs crop experiments. These results cannot establish flight readiness or crew safety.

This repository includes Python client code for an optional BioSim integration. The Java engine and historical development environment are separate from the reproducible experiments above. MarsOps is an independent project with no NASA affiliation or endorsement.

## License and attribution

The original MarsOps software and accompanying documentation are distributed under the [MIT License](LICENSE). Third-party materials retain their own terms. The LG M50 measurements are shared under [CC BY 4.0](evidence/physics17/battery/LICENSE.md). See [Data sources and notices](DATA_SOURCES.md) for the NASA Planetary Data System archives, attribution details and BioSim references.
