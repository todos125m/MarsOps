# M20 paired simulation results

Of the 95 historical missions classified as costly under M19, 17 left that category and 78 remained. M20 introduced 0 other costly missions, bringing the total to 78.

M19 uses its open-ended default throughout. Historical combines replay, fresh, holdout and independent. These four names refer to earlier experiments. Unseen tests new standard missions. Extended tests 48 hours of continuous post-repair stress separately.

## Costly missions against M13

| Cohort | Missions | M19 | Removed | Persistent | Introduced | M20 |
|---|---:|---:|---:|---:|---:|---:|
| replay | 600 | 22 | 6 | 16 | 0 | 16 |
| fresh | 600 | 29 | 4 | 25 | 0 | 25 |
| holdout | 600 | 30 | 6 | 24 | 0 | 24 |
| independent | 600 | 14 | 1 | 13 | 0 | 13 |
| historical | 2400 | 95 | 17 | 78 | 0 | 78 |
| unseen | 600 | 26 | 1 | 25 | 0 | 25 |
| extended | 600 | 21 | 0 | 21 | 0 | 21 |

A mission is costly when at least one of six gaps exceeds M13 and none improves, with tolerance 1e-8. The six gaps cover critical power, flexible loads, oxygen, water, food and scrubber loss hours. A trade-off can leave this category while still worsening a particular outcome.

## Critical and flexible energy

Energy is in kWh. Cases count missions with a positive critical shortfall above tolerance. CVaR90 averages the worst 10% of shortfalls by empirical mass.

| Cohort | Policy | Costly | Critical cases | Critical total | Worst | CVaR90 | Flexible gap |
|---|---|---:|---:|---:|---:|---:|---:|
| historical | M13 | 0 | 1210 | 80777.340 | 321.910 | 161.736 | 761967.930 |
| historical | M17 | 93 | 1208 | 79759.376 | 321.910 | 161.115 | 765149.900 |
| historical | M18 | 91 | 1206 | 79644.332 | 321.910 | 161.086 | 765468.111 |
| historical | M19 | 95 | 1205 | 79538.735 | 321.910 | 161.067 | 765925.680 |
| historical | M20 | 78 | 1205 | 79538.735 | 321.910 | 161.067 | 759683.587 |
| unseen | M13 | 0 | 306 | 19921.435 | 356.507 | 155.823 | 194212.716 |
| unseen | M17 | 24 | 306 | 19687.397 | 356.507 | 154.875 | 194873.963 |
| unseen | M18 | 26 | 306 | 19670.921 | 356.507 | 154.904 | 194962.766 |
| unseen | M19 | 26 | 306 | 19636.487 | 356.507 | 154.782 | 195054.995 |
| unseen | M20 | 25 | 306 | 19636.487 | 356.507 | 154.782 | 193669.188 |
| extended | M13 | 0 | 320 | 21366.513 | 327.727 | 169.680 | 219874.278 |
| extended | M17 | 23 | 316 | 21076.634 | 327.727 | 168.882 | 220747.771 |
| extended | M18 | 21 | 316 | 21039.466 | 327.727 | 168.965 | 220864.161 |
| extended | M19 | 21 | 315 | 21006.920 | 327.727 | 168.825 | 220990.898 |
| extended | M20 | 21 | 315 | 20953.128 | 324.264 | 168.273 | 219584.052 |

## Lighting ablation

Both variants use the same M20 controller. Plain disables lighting rescheduling. Deferred energy counts postponed lighting requests. Shifted energy counts delivery at a later time. The two amounts overlap and should not be added.

| Cohort | Plain costly | Plain critical higher vs M19 | Plain critical kWh | Plain flexible gap | M20 flexible gap | Missions with shifted lighting | Deferred kWh | Shifted kWh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| historical | 95 | 0 | 79538.735 | 765925.680 | 759683.587 | 515 | 666912.824 | 6242.093 |
| unseen | 26 | 0 | 19636.487 | 195054.995 | 193669.188 | 117 | 170176.820 | 1385.807 |
| extended | 21 | 0 | 20953.128 | 221114.047 | 219584.052 | 115 | 192372.905 | 1529.995 |

Extended had 169 late repeat failures out of 501 repeat failures across the 48-hour window. Late means onset at hour 24 or later after repair. Command changes compare only farm, extraction and recovery fractions. They exclude the delivery of shifted lighting energy.

## Per-mission changes in critical shortfall

Excess counts only increases under M20. Improvements on other missions do not offset those increases.

| Cohort | Reference | Lower | Tied | Higher | Sum of increases | Largest increase |
|---|---|---:|---:|---:|---:|---:|
| historical | M17 | 133 | 2267 | 0 | 0.000 | 0.000 |
| historical | M18 | 81 | 2319 | 0 | 0.000 | 0.000 |
| historical | M19 | 0 | 2400 | 0 | 0.000 | 0.000 |
| unseen | M17 | 32 | 568 | 0 | 0.000 | 0.000 |
| unseen | M18 | 23 | 577 | 0 | 0.000 | 0.000 |
| unseen | M19 | 0 | 600 | 0 | 0.000 | 0.000 |
| extended | M17 | 55 | 545 | 0 | 0.000 | 0.000 |
| extended | M18 | 38 | 562 | 0 | 0.000 | 0.000 |
| extended | M19 | 9 | 591 | 0 | 0.000 | 0.000 |

## M20 minus M19

Negative changes mean smaller gaps or fewer costly missions. Brackets show 95% paired bootstrap intervals.

| Cohort | Missions with changed commands | Critical change | Flexible change | Costly change |
|---|---:|---:|---:|---:|
| historical | 0 | +0.000 [+0.000, +0.000] | -6242.093 [-6811.319, -5690.560] | -17 [-25, -10] |
| unseen | 0 | +0.000 [+0.000, +0.000] | -1385.807 [-1634.519, -1133.836] | -1 [-3, +0] |
| extended | 9 | -53.793 [-99.375, -16.457] | -1406.846 [-1708.401, -1115.526] | +0 [+0, +0] |

Each of 2,000 draws resamples paired missions within each horizon using seed 18017. The intervals describe sampling uncertainty under the simulation. They exclude model error. A sample with zero regressions cannot establish operational safety.

[All missions and regression flags](cases.csv) · [Detailed results and affected IDs](summary.json)
