# M19 paired simulation results

M19 in the comparison tables uses the known 24-hour exposure window of this simulator. The controller defaults to open-ended risk. The table below separates these two configurations.

Of 20 historical missions where M18 increased critical shortfall against M17, 20 recovered to M17 or better and 0 still exceeded M17. M19 introduced 0 increases on other historical missions.

Historical pools replay, fresh and holdout. Those three cohorts were used previously. Only the independent cohort uses new missions. The historical total and its component rows overlap.

## Critical shortfall against M17

| Cohort | Missions | Higher under M18 | Resolved | Persistent | New under M19 | Higher under M19 |
|---|---:|---:|---:|---:|---:|---:|
| replay | 600 | 4 | 4 | 0 | 0 | 0 |
| fresh | 600 | 11 | 11 | 0 | 0 | 0 |
| holdout | 600 | 5 | 5 | 0 | 0 | 0 |
| historical | 1800 | 20 | 20 | 0 | 0 | 0 |
| independent | 600 | 10 | 10 | 0 | 0 | 0 |

## Totals and risk

Energy is in kWh. Critical cases count missions with any critical shortfall. CVaR90 averages the worst 10% of mission shortfalls, weighting the last observation fractionally when needed.

| Cohort | Policy | Costly vs M13 | Critical cases | Critical total | Worst | CVaR90 | Flexible gap |
|---|---|---:|---:|---:|---:|---:|---:|
| historical | M13 | 0 | 905 | 59999.317 | 321.910 | 159.302 | 564513.912 |
| historical | M17 | 80 | 903 | 59239.521 | 321.910 | 158.589 | 566832.867 |
| historical | M18 | 75 | 902 | 59140.772 | 321.910 | 158.551 | 567076.653 |
| historical | M19 | 72 | 901 | 59064.689 | 321.910 | 158.528 | 567322.674 |
| independent | M13 | 0 | 305 | 20778.023 | 256.024 | 168.090 | 197454.018 |
| independent | M17 | 13 | 305 | 20519.856 | 256.024 | 167.585 | 198317.033 |
| independent | M18 | 16 | 304 | 20503.560 | 256.024 | 167.585 | 198391.457 |
| independent | M19 | 12 | 304 | 20474.046 | 256.024 | 167.585 | 198481.270 |

## M19 minus M18

Negative changes indicate lower shortfalls or fewer costly missions. Brackets show paired 95% bootstrap intervals.

| Cohort | Commands changed in missions | Critical improved / tied / worse | Critical change | Flexible change | Costly change |
|---|---:|---:|---:|---:|---:|
| replay | 50 | 19 / 581 / 0 | -19.021 [-31.935, -8.747] | +78.530 [+41.895, +117.700] | -3 [-8, +2] |
| fresh | 48 | 21 / 579 / 0 | -25.316 [-40.791, -12.505] | +102.100 [+53.052, +155.618] | +2 [-3, +8] |
| holdout | 43 | 19 / 581 / 0 | -31.746 [-50.065, -15.913] | +65.390 [+20.186, +111.355] | -2 [-5, +0] |
| historical | 141 | 59 / 1741 / 0 | -76.083 [-102.500, -51.998] | +246.020 [+171.358, +326.499] | -3 [-11, +5] |
| independent | 43 | 22 / 578 / 0 | -29.513 [-46.147, -14.945] | +89.813 [+45.615, +136.917] | -4 [-8, -1] |

- **Historical** had 0 critical increases against M18 totaling 0.000 kWh. The largest was 0.000 kWh. 10 missions left the costly category, 65 remained and 7 entered it.
- **Independent** had 0 critical increases against M18 totaling 0.000 kWh. The largest was 0.000 kWh. 4 missions left the costly category, 12 remained and 0 entered it.

## Open-ended risk sensitivity

Without a known terminal tick, the controller continues to consider supplemental charging through the last reading. Both settings use the same calibrated predictor.

| Cohort | Costly vs M13 | Higher critical vs M17 | Higher critical vs M18 | Critical kWh | Flexible gap kWh |
|---|---:|---:|---:|---:|---:|
| replay | 22 | 0 | 0 | 20372.747 | 187422.701 |
| fresh | 29 | 0 | 0 | 18460.619 | 189546.394 |
| holdout | 30 | 0 | 0 | 20231.324 | 190454.299 |
| historical | 81 | 0 | 0 | 59064.689 | 567423.394 |
| independent | 14 | 0 | 0 | 20474.046 | 198502.285 |

## Interpretation

A costly mission has at least one larger gap than M13 and no smaller gap. The six metrics cover critical energy, flexible energy, oxygen, water, food and scrubber loss hours. Trade-offs can change the costly count even if one outcome worsens. Comparisons use a tolerance of 1e-8.

Each of 2,000 bootstrap draws resamples complete matched missions within each mission horizon with replacement using seed 18017. The intervals describe scenario sampling under this simulator. They exclude model error. Zero observed regressions cannot establish that regressions are impossible.

[Mission IDs and changes](cases.csv) · [Detailed totals and affected IDs](summary.json)
