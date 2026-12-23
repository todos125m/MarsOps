# M20 conditional failure timing

Call `marsops.system.horizon20.estimate(history)` with contiguous pairs of original M13 probability and three sensor readings, oldest first. Start a new history when observations are interrupted. The return value contains the probability of first failure in the next four hourly ticks, four conditional probabilities for ticks 1 through 4 and the corresponding mean lead in hours. Multiply each weight by the four-tick probability for unconditional event mass. The remaining mass belongs to no failure within the window.

The model uses the latest four channel means, their sustained level and variation, current channel disagreement, and the M13 probability and log odds. The earliest available reading fills missing lags. No elapsed hour, restoration timestamp, alarm threshold or future observation is supplied to the timing model. The inherited M13 probability still reflects the frozen predictor's own initial history handling.

One logistic regression estimates four-tick event probability. Three more estimate the probability of failure at each of ticks 1, 2 and 3 conditional on a failure in the window and no earlier failure. Each stage takes its fraction of the remaining mass. Tick 4 receives the residual. All fits reuse the M13 regularized optimizer on their own training subsets.

## Offline development audit

The continuous mixed generator follows the M13 plant and measurement streams for 52 hours with no reset at hour 24. Ticks 0 through 47 are eligible before first failure, leaving four hours of follow-up even for the last prediction. Windows are truncated at failure before any sensor observation of that failure is consumed. The plant and sensor prefixes are covered by regression tests.

Training uses dev20-horizon-fit-0 through dev20-horizon-fit-699. A separate 350-episode development audit uses dev20-horizon-audit-0 through dev20-horizon-audit-349, with 9,373 eligible windows and 1,147 positive windows. The timing comparisons use positive windows only.

| Metric | Comparator | M20 |
|---|---:|---:|
| Event Brier score vs frozen M13 | 0.040834 | 0.040176 |
| Lead mean absolute error vs constant 2.5 h | 0.999564 h | 0.818387 h |
| Conditional four-class Brier score vs uniform timing | 0.750000 | 0.663944 |

These are overlapping synthetic windows. Their errors are correlated within a trajectory. A better conditional timing estimate does not guarantee better outcomes under a controller or on real hardware.

Run `python -m scripts.train20` to rebuild the [coefficients and reliability bins](../evidence/adaptive20/horizon.json). Run `python -m unittest discover -s tests -p test_horizon20.py -v` to verify causal indexing, generator equivalence, normalization and inputs.

