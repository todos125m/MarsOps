# MarsOps 0.20.0 | Research release

[Controller design and reproduction](docs/m20.md) · [Simulation results](evidence/adaptive20/report.md) · [Mission-level CSV](evidence/adaptive20/cases.csv)

M20 monitors available post-repair telemetry without a terminal exposure tick. It also schedules delayed farm lighting when generation would otherwise spill. On 2,400 archived missions the costly count fell from 95 to 78. None of the 3,600 paired missions had a larger critical deficit than open-ended M19.

The historical reduction depends on the assumption that delayed lighting provides equivalent service. Disabling rescheduling leaves all 95 cases. On 600 unseen missions the count fell from 26 to 25. On 600 extended stress missions it stayed at 21 while critical shortfall fell by 53.79 kWh. This is a simulation study with synthetic failure streams and separate physical calibration experiments. The results do not establish operational safety.

## MarsOps 0.19.0 | Adaptive risk calibration

[Controller and reproduction](docs/m19.md) · [Paired results](evidence/adaptive19/report.md) · [Mission-level CSV](evidence/adaptive19/cases.csv)

Both M19 configurations resolved all 20 historical critical regressions and the 10 additional regressions on 600 independent missions. Critical energy shortfall fell by 105.60 kWh across 2,400 simulations compared with M18. Neither configuration increased critical shortfall in any tested pair.

The costly count depends on the exposure assumption. With the known simulator window, it fell from 75 to 72 on historical missions and from 16 to 12 on independent missions. With the default open-ended risk assumption, the counts were 81 and 14. The bounded configuration increased flexible shortfall by 335.83 kWh overall. Operational use remains unvalidated.

## MarsOps 0.18.0 | Physics-informed reserve planning

[Controller and reproduction](docs/m18.md) · [Paired report](evidence/integration18/report.md) · [Results by mission](evidence/integration18/cases.csv)

The optional M18 controller reduced simulated critical shortfall by 98.75 kWh across 1,800 missions. On the 600 new missions, costly cases rose from 28 to 30. The advisory default remains unchanged.

## M17 measurement checks

MarsOps studies how a simulated six-person Mars habitat might allocate limited power during equipment failures. M17 asks a narrower question. How closely do individual models match archived measurements?

This repository contains the Python source and a reproducible subset of experiments. The inputs include discharge tests on individual LG M50 cells, atmospheric opacity measured by the Opportunity rover and binned weather records from the Viking landers. The experiments use different instruments, locations and units. Their errors should be interpreted separately.

## Reproduce locally

Run these commands from the repository root with Python 3.11 or newer. The battery, dust and weather experiments use the standard library and the checked-in data. No network connection, API key or Java installation is needed for these three checks.

```sh
python -m unittest discover -s tests -p "test_*17.py" -v
python -m scripts.battery17
python -m scripts.dust17
python -m scripts.weather17
```

The scripts verify the input hashes and regenerate their own result files in [evidence/physics17](evidence/physics17/). Use a disposable copy to retain the exact delivered output bytes. The dust script also supports an optional `--fetch` flag to retrieve the archive product again. A local run does not need this flag.

## What the checks show

| Experiment | Held-out observations | Reference MAE | Model MAE |
|---|---|---:|---:|
| [Battery discharge](evidence/physics17/battery/summary.json) | Cell 04 at four currents | 0.50883 Wh, training mean | 0.08937 Wh |
| [Dust opacity](evidence/physics17/dust/results.json) | 923 observed sols, 4001–5106 | 0.04251, last observed value | 0.04122 |
| [Viking 2 air temperature](evidence/physics17/weather/summary.json) | 7,510 bins across 353 sols | 21.8425 °C, M16 | 4.47295 °C |
| [Viking 2 pressure](evidence/physics17/weather/summary.json) | 4,127 bins across 348 sols | 203.454 Pa, M16 | 17.959 Pa |

MAE is the mean absolute error. Lower values indicate closer agreement within a row.

**Battery.** The fit uses cells 02 and 03 at 0.5, 2.5, 5 and 7.5 A. Cell 04 was held out, but the currents were already represented in training. Four discharge endpoints from one cell cannot validate a full battery pack, temperature extremes, aging or repeated charge cycles. [Method and limitations in Persian](docs/battery17.md).

**Dust.** The model blends the previous observation with a seasonal estimate. It uses sols through 3300 for training and sols 3301–4000 to choose the decay parameter. The held-out test is sequential. Once each observation is scored, it becomes available for the next prediction. The comparison with persistence measures the incremental benefit of this forecast when observations are available. [Method in Persian](docs/dust17.md) · [Paired observations and forecasts](evidence/physics17/dust/heldout.csv).

**Weather.** The [Viking archive](evidence/physics17/weather/raw/) includes two landers. The experiment uses Viking 2 only, fitting a site-specific seasonal and daily climate model on sols 1–669 and evaluating it on sols 670–1050. Temperature and pressure have different availability. M16 is the previous generic model. On the smaller subset with data from the same time bin 669 sols earlier, M17 also improves on repeating the previous year. Temperature MAE falls from 4.92 to 4.41 °C and pressure MAE from 21.65 to 18.75 Pa. This comparison concerns one location and does not establish performance at other sites. [Method and limitations](docs/weather17.md).

## Scope and credits

The [Python package](marsops/) retains broader simulation and controller code for context. Earlier campaign histories, generated dashboards, Java integration artifacts and release bundles are outside this snapshot. Legacy entry points can depend on those files or additional libraries. The supported reproduction path above covers the M17 measurement checks. The M18 campaign has its own reproduction instructions above.

See [data sources and notices](DATA_SOURCES.md) for author credits, archive identifiers, licenses and processing notes. The [LG M50 dataset](https://doi.org/10.5281/zenodo.4032561) is shared under CC BY 4.0. The [MER opacity archive](https://doi.org/10.17189/1518992) and [Viking observations](https://pds-atmospheres.nmsu.edu/PDS/data/vl_1001/data/vl_tbin.lbl) are credited to their respective data providers.

This independent research prototype has no NASA endorsement. Component-level comparisons do not demonstrate operational safety, crew survival or improved controller performance. No software license has been assigned in this snapshot.
