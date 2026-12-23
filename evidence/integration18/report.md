# M18 paired simulation results

M13 is the fixed reference for costly missions. M17 uses RobustMPC and M18 uses PhysicsMPC. Results cover matched simulations. They do not establish real-world reliability. Replay and fresh retain earlier M16 scenario IDs. Only holdout uses new scenario IDs. Energy is in kWh.

## Mission totals and tail risk

| Cohort | Policy | Missions | Costly vs M13 | With critical deficit | Critical total | Worst | CVaR90 | Flexible gap |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| replay | M13 | 600 | 0 | 318 | 20663.484 | 318.469 | 158.957 | 186549.044 |
| replay | M17 | 600 | 25 | 317 | 20432.231 | 318.469 | 157.935 | 187236.211 |
| replay | M18 | 600 | 21 | 317 | 20391.767 | 318.469 | 157.844 | 187310.026 |
| fresh | M13 | 600 | 0 | 295 | 18823.026 | 235.817 | 146.399 | 188368.507 |
| fresh | M17 | 600 | 27 | 295 | 18514.046 | 234.589 | 145.803 | 189326.233 |
| fresh | M18 | 600 | 24 | 294 | 18485.935 | 234.336 | 145.791 | 189417.011 |
| holdout | M13 | 600 | 0 | 292 | 20512.807 | 321.910 | 171.995 | 189596.362 |
| holdout | M17 | 600 | 28 | 291 | 20293.243 | 321.910 | 171.418 | 190270.424 |
| holdout | M18 | 600 | 30 | 291 | 20263.070 | 321.910 | 171.408 | 190349.617 |

## Changes from M17 to M18

Negative changes mean smaller gaps or fewer costly missions. Brackets give paired 95% bootstrap intervals.

| Cohort | Different commands | Critical improved / tied / worse | Critical change | Flexible change | Costly change |
|---|---:|---:|---:|---:|---:|
| replay | 73 | 32 / 564 / 4 | -40.464 [-63.869, -21.289] | +73.815 [+17.750, +133.586] | -4 [-11, +2] |
| fresh | 76 | 28 / 561 / 11 | -28.111 [-50.229, -8.170] | +90.778 [+28.282, +158.551] | -3 [-9, +3] |
| holdout | 61 | 22 / 573 / 5 | -30.174 [-58.094, -7.627] | +79.193 [+24.076, +138.028] | +2 [-3, +7] |

- **replay** had 299 repeat failures. Of the previously costly cases, 7 left that category and 18 remained. 3 became costly. Across missions with higher critical deficits, the increases totaled 2.484 kWh. The largest increase was 1.321 kWh.
- **fresh** had 307 repeat failures. Of the previously costly cases, 6 left that category and 21 remained. 3 became costly. Across missions with higher critical deficits, the increases totaled 10.971 kWh. The largest increase was 2.319 kWh.
- **holdout** had 305 repeat failures. Of the previously costly cases, 2 left that category and 26 remained. 4 became costly. Across missions with higher critical deficits, the increases totaled 9.564 kWh. The largest increase was 3.581 kWh.

## Six-gap comparison against M13

| Cohort | Policy | Better | Tied | Worse (costly) | Trade-off | Critical higher than M13 |
|---|---|---:|---:|---:|---:|---:|
| replay | M17 | 0 | 510 | 25 | 65 | 0 |
| replay | M18 | 0 | 509 | 21 | 70 | 0 |
| fresh | M17 | 0 | 494 | 27 | 79 | 0 |
| fresh | M18 | 0 | 496 | 24 | 80 | 0 |
| holdout | M17 | 0 | 507 | 28 | 65 | 0 |
| holdout | M18 | 0 | 500 | 30 | 70 | 0 |

## Calibration ablation

The neutral run keeps the new charging rules and uses the original load and PV profiles with nominal stored energy. Compare these rows with M18 above to isolate the joint contribution of the planning adjustments.

| Cohort | Neutral costly | Neutral critical total | Neutral with deficit | Neutral flexible gap |
|---|---:|---:|---:|---:|
| replay | 19 | 20418.793 | 318 | 187228.623 |
| fresh | 23 | 18507.114 | 294 | 189296.589 |
| holdout | 28 | 20289.627 | 291 | 190251.395 |

## Interpretation

A mission is costly when at least one gap increases against M13 and none decreases, using a tolerance of 1e-8. The six gaps cover critical energy, flexible energy, oxygen, water, food and scrubber loss hours. A trade-off can leave the costly category even when a particular outcome worsens. The critical counts in the first table measure actual shortages. The second table compares their magnitude between policies.

CVaR90 averages the highest 10% of mission deficits with fractional weighting at the cutoff. Each of 2,000 bootstrap draws resamples matched missions with replacement within each horizon, using seed 18017. Intervals describe scenario sampling under the simulator. They exclude model error. An interval of zero width does not rule out rare failures outside these scenarios.

[Horizon totals](summary.csv) · [All mission deltas](cases.csv) · [Affected IDs and detailed results](summary.json)
