# M18 planning profiles

The adapter maps three M17 calibrations into separate planning assumptions. It takes one observed state, a clock and a site choice. It returns immutable values, leaves telemetry and simulator state untouched and never reads a fault schedule or a future observation.

```python
from marsops.system.physics18 import forecast

f = forecast(state, site="VL2", horizon=30, current_a=5.0,
             hour=mission_hour, ls0_deg=0.0)
pv_kw = profile[j][0] * f.pv_factor[j]
critical_kw = profile[j][1] + f.critical_delta[j]
```

The first element is the observed hour. It always has a PV multiplier of 1 and a critical demand change of 0 kW. The profile length is 1 to 720 hourly ticks. The generic campaign uses a window clock. When available, supply the absolute hour from that clock plus the known window origin. In live mode, the state hour is already absolute. Default season is solar longitude 0° at the start of the simulation. The seasonal clock follows the M03 orbital model and local solar time starts at midnight. This gives a reproducible scenario without assigning historical calendar dates to the synthetic campaign.

## Separate site alternatives

| Site | PV adjustment | Critical demand adjustment |
|---|---|---|
| generic | None | None |
| VL2 | None | Viking 2 heating anomaly |
| Opportunity | Relative optical attenuation | None |

For VL2, the harmonic climatology at latitude 47.64° predicts temperature at hourly midpoints. The change in positive heating degrees below 20 °C since the current midpoint is multiplied by 0.012 kW/°C, matching the heating coefficient in the live simulator. The change is capped at ±0.75 kW, with reductions also limited to 20% of the observed critical demand. This transfers the diurnal heating variation without replacing the observed total. Pressure has no validated demand mapping, so it is not used. M17 provides no calibrated storm temperature response.

For Opportunity, current optical depth is persisted until the next sol boundary. In subsequent sols the M17 seasonal curve is blended with the current observation using the trained half-life of eight sols. The campaign attenuation formula yields a multiplier of (1 + 0.6 × current opacity) / (1 + 0.6 × predicted opacity), clipped to [0.75, 1.25]. It preserves zero solar output at night. The current hourly opacity stands in for a sol-level observation. This is a planning approximation since the calibration targets daytime medians at 880 nm. The same multiplier in a live model tests sensitivity, without calibrating the more detailed beam and diffuse response of M03.

Only one site can be selected in a call. The campaign represents generic forcing. Neither site makes it a reconstruction of the corresponding lander or rover site. The two historical records describe different locations.

## Battery stress

Every site permits a separate bench-current scenario. The scalar capacity_factor is the ratio of the fitted usable energy at the supplied current to the fitted energy at 0.5 A. It is 1 at 0.5 A and about 0.9444 at 5 A. The accepted interval is 0.5 to 7.5 A. The fixed coefficients come from LG M50 training cells 02 and 03, with a regression test against the M17 fit.

Apply the factor once when budgeting usable stored energy in the planner. Repeated compounding would invent energy losses. It is a sensitivity assumption for a bench cell, with no mapping from pack current to per-cell current. It does not estimate pack efficiency or authorize changing physical inventory. The clipping bounds, temperature transfer, opacity proxy and capacity scaling require independent validation before any operational inference.

## Checks

Run `python -m unittest discover -s tests -p test_physics18.py -v` from the project root. Tests cover the neutral case, isolated site inputs, absolute clock conversion, horizon prefix consistency, first-tick identity, input validation and battery coefficients.

