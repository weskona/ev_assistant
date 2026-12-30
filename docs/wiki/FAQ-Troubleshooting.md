🇬🇧 English · [🇩🇪 Deutsch](FAQ-Troubleshooting-DE)

# FAQ / Troubleshooting

Setup issues and general troubleshooting first, then practical behavior questions that tend to come up once [automatic evcc mode control](Automatic-evcc-Mode-Control) is running.

Enable debug logging for more detail than the panel/sensors show:

```yaml
logger:
  logs:
    custom_components.ev_assistant: debug
```

## Stability promise (since 1.0.0)

Version 1.0.0 is the first stable release (functionally the same as 0.99.94). Within 1.x only the next major version changes the following in a breaking way, and every such change is announced in the [CHANGELOG](https://github.com/weskona/ev_assistant/blob/main/custom_components/ev_assistant/CHANGELOG.md):

- the **services** and their parameters (except the test helpers `simulate_event` and `simulate_trip`),
- the **unique IDs and documented attributes** of the sensors and binary sensors,
- the **config-flow and options keys**,
- the **WebSocket commands** `ev_assistant/*` and the `api_version` of the panel configuration.

What can still change: the numbers behind the automatic control (thresholds, estimates, recommendations), new sensors, attributes and services (additive), and the panel (the card of glow-dashboard). The full list is generated from the code: [docs/stable-interfaces.md](https://github.com/weskona/ev_assistant/blob/main/docs/stable-interfaces.md); the README section is "Status & Known Limitations".

## Setup & general

**Every SoC increase gets detected as an external charge, even when charging at home.** The wallbox charge-power entity (see [Configuration](Configuration), step 3) is missing or not reporting correctly — without it, EV Assistant has no way to tell home charging from external charging.

**The "Profile & analysis" page / `usage_profile` sensor stays `unknown` or empty.** It needs at least 7 days of trip-log history before it shows anything, so every weekday has been observed at least once — see [Sensors & Entities](Sensors-and-Entities). Keep confirming (or manually logging) trips and it fills in on its own.

**`evcc_mode_control` sets the charge mode but not min-/target-SoC, or an `evcc_soc_scope_failed` repair issue appears.** evcc couldn't be probed for its SoC scope (loadpoint-level vs. vehicle-level — this varies by evcc version, and the two can even differ from each other, see [Automatic evcc Mode Control](Automatic-evcc-Mode-Control)). The mode keeps getting set regardless; only the affected SoC limit is skipped until the next successful probe.

**All the energy estimates look off by a consistent factor.** Double-check the usable battery capacity entered in [Configuration](Configuration) step 1 — it's the *net* usable kWh your car can actually charge to/from, not the larger gross/factory figure some manufacturers advertise. Every SoC-based kWh estimate in the integration scales directly off this one number.

**Home-charging kWh/consumption (kWh/100km) suddenly looks absurdly high, or an `evcc_vehicle_match_fallback` repair issue appears.** The automatic matching between your configured make/model and evcc's own vehicle title failed (differently-formatted names, e.g. "ID.3" vs "iD3" — this specific case is fixed as of 0.99.5, but any other mismatch has the same effect), so home kWh silently fell back to evcc's site-wide lifetime charging statistic instead of this vehicle's own session history. Fix: set "evcc Fahrzeugname" in the options to the exact title evcc shows for this vehicle, then use `reset_lifetime_kpis` (see [Services](Services)) to re-baseline the now-corrected figure.

**One trip is split into several short trips with absurd average speeds (cloud odometer).** If the odometer sensor only reports in bursts (e.g. Tronity, updates every 8 to 13 minutes), a trip is ended between two bursts because the "standstill-to-trip-end timeout" (`trip_idle_timeout_s`) is shorter than the update interval. The trip then breaks into partial trips, and since the duration is derived from the update times, their average speeds look absurd. Remedy: set the standstill-to-trip-end timeout clearly above the update interval (e.g. 900 to 1200 s; the end of a trip is then recognized later), and/or enter a motor/driving entity (`motor_entity`) as movement signal, e.g. a derived movement sensor that only goes to "off" after 10 to 15 minutes without a change (see [Configuration](Configuration), step 7). Example from issue #101.

**The options dialog shows `home_includes_wallbox` instead of a label.** After an update restart Home Assistant completely; the translation cache otherwise keeps the raw name (see [Home consumption including the car](Configuration#home-consumption-including-the-car-since-09990)).

**A day was applied as vacation retroactively by mistake.** Call `urlaub_rueckgaengig` (Developer tools → Actions, choose the vehicle). It puts back what the last backdated application (`urlaub_seit` or setting calendar days in the past) removed or marked. Only the last application can be taken back (since 0.99.87).

**Is my vacation calendar being read?** Look in the event log for `urlaub_kalender_aktualisiert` (it shows the number of time windows). The exact times are in the answer of `ev_assistant/urlaub` (`kalender_termine`, see [Services](Services#websocket-commands)). Since 0.99.88.

## Automatic evcc mode control behavior

### "Why is my car charging right now?"

Check the `evcc_mode_control` sensor's state and attributes:

- **State `minpv`**: this mode never pauses — it charges continuously with at least `wallbox_min_power_w`, PV or not, because `available_kwh` is below the comfortable `target_kwh` buffer. Compare `verfuegbare_kwh` against `min_kwh`/`target_kwh` to see why. If PV is low right now, most of the power is coming from the grid — that's expected for this tier, not a bug.
- **State `now`**: `verfuegbare_kwh` is below even `min_kwh` (tomorrow's typical need) — an urgent full grid charge.
- **State `pv` but still drawing some grid power**: that's the [real-time override](Automatic-evcc-Mode-Control#the-real-time-layer-catching-small-surplus) topping up a small solar surplus that's real but below the wallbox's minimum charge power — check `pv_ueberschuss_w` and `pv_override_mischpreis_kwh`.

### "It charged from the grid overnight even though there was plenty of solar forecast for today"

This was a real production incident (actually two, back to back) — see the [PV-surplus carryover](Automatic-evcc-Mode-Control#the-pv-surplus-carryover) section for the full story. Make sure `pv_forecast_today_remaining_entity` is actually configured; without it, today's own PV can't offset anything and the buffer is computed from historical averages alone. If it *is* configured, check `pv_ueberschuss_puffer_kwh` on the `evcc_mode_control` sensor — it shows exactly how much surplus was credited that morning.

### "The blended price / mischpreis looks high even though the car is charging from PV"

The `pv_override_mischpreis_kwh`/live "Wirtschaftlichkeit Netz-Zuschuss" scale is computed from the **whole site's** net grid power (`gridPower`), not from the car's own charging session specifically. The car can be getting priority for whatever solar exists while the rest of the house (base load, a home battery also charging) still pushes the site as a whole into net import at that instant. It's a real-time snapshot and will fluctuate with clouds and house load — a momentarily high reading doesn't mean the car stopped using solar.

### "Should I set the economic cap (minimum solar share), and what value?"

It's off by default (any positive surplus below `wallbox_min_power_w` gets topped up with grid power, unconditionally). A reasonable starting point is **50%** — the exact midpoint between your feed-in tariff and grid price. Below that, more than half the top-up would be grid-sourced, at your (usually much higher) grid price. There's no universally "correct" number — it's a trade-off between "never waste a drop of solar" (0%, current default behavior) and "only ever nudge PV-only charging along a little" (a high share, closer to feed-in price). Watch `pv_override_mischpreis_kwh` for a while without a cap set to get a feel for your own typical values before choosing one.

### "evcc's own UI shows `smart` mode, not `pv`/`minpv` — is that a bug?"

No — evcc 0.316.0 renamed `pv` to `smart` and replaced `minpv` with a separate `alwaysCharge` field (`on`/`once`/`off`). ev_assistant translates transparently in both directions: it still *writes* `pv`/`minpv` (evcc maps them automatically), and *reads back* `smart` + `alwaysCharge` and translates it back to `pv`/`minpv` for its own comparisons and the panel display. You'll only ever see `pv`/`minpv`/`now` in ev_assistant's own sensors and panel, regardless of your evcc version's internal naming.

### "The vehicle's own SoC sensor and evcc disagree"

This is almost always a source-freshness issue, not a bug in either system — check whether the vehicle's own telemetry connection (cloud API, OBD dongle, MQTT bridge) is actually online and recently updated. A stale reading on one side (e.g. a WiCAN/MQTT bridge that dropped off after a network blip) will show a frozen value while the other side keeps updating live.

### "Home battery priority is enabled but `prioritySoc` doesn't seem to change"

Check that the vehicle is actually reported as `connected` by evcc's loadpoint — the override only activates while connected, and only if `evcc_battery_priority_enabled` is on. It restores your own previously-observed `prioritySoc` on disconnect rather than a hardcoded value, so if you never had one set before enabling this feature, check `evcc_battery_priority_baseline_soc` in the integration's stored data isn't stuck at an unexpected value from an earlier session.

### "My usage profile reset / looks different after upgrading"

Two changes are relevant here:

- **0.98.2**: the vehicle usage profile no longer falls back to the (less accurate) trip log for a weekday without Live-SoC data yet — a fresh install now genuinely needs ~1-2 weeks to build up a full profile, with no earlier (if inaccurate) fallback in the meantime.
- **0.98.3**: both vehicle and house profiles switched from a lifetime average to an 8-observation sliding window per weekday. Existing installations were migrated automatically (the old lifetime average became a single seed entry, so nobody's profile reset to empty) — but the profile will now adapt to recent behavior changes within weeks rather than taking years to move, which can look like a "different" number than you remembered even though nothing is wrong.
