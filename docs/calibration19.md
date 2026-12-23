# M19 four-hour risk recalibration

The controller passes contiguous pairs of the original M13 probability and three raw sensor channels to `calibrated(history)`. The current observation is last. Start a new history after a gap or a recovery reset. Inference uses the latest four pairs and returns a probability for the next four hourly ticks. It does not set the control threshold.

The logistic model combines the current probability and its clipped log odds with the minimum channel mean over up to three ticks, the positive excess of the current channel mean over preceding levels, a short slope, excess above a spike magnitude of 1.5 and an early-window indicator. A persistent high reading can therefore receive a different estimate from an isolated spike. The fit uses the M13 regularized logistic optimizer and separate standardization learned only on the calibration training episodes.

The synthetic mixed generator uses keys dev19-cal-fit-0 through dev19-cal-fit-799 for fitting and dev19-cal-audit-0 through dev19-cal-audit-399 for evaluation. Every episode has a fresh frozen M13 predictor. Scoring excludes readings at and after the first failure. Only ticks 0 through 19 are eligible so that all labels have a full four-hour observation window, even when failure is absent. Estimates in the final four ticks are outside this evaluation.

| Held-out development metric | M13 | Recalibrated |
|---|---:|---:|
| Mean squared probability error (Brier) | 0.048271 | 0.047247 |
| Expected calibration error, ten equal-width bins | 0.010468 | 0.008574 |

Both scores weight ticks equally. Adjacent observations from one episode are dependent. These results measure synthetic probability accuracy. Operational utility, distribution shifts and the tradeoff between false alerts and unserved power require separate paired evaluation. [Fitted model, counts and reliability bins](../evidence/adaptive19/calibration.json)

Run `python -m scripts.calibrate19` to regenerate the artifact and `python -m unittest discover -s tests -p test_calibration19.py -v` for independent checks.

