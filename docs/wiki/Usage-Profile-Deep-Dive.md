🇬🇧 English · [🇩🇪 Deutsch](Usage-Profile-Deep-Dive-DE)

🇬🇧 English · [🇩🇪 Deutsch](Usage-Profile-Deep-Dive-DE)

# Usage Profile & Recency-Weighting — Deep Dive

How ev_assistant learns your vehicle's (and optionally your house's) typical daily energy need, and why it now adapts within weeks instead of years. See [Sensors & Entities](Sensors-and-Entities#usage-profile) for the sensor reference; this page explains the model behind it.

## Two different sources, one purpose

- **`usage_profile()`** — derived from the trip log (`verbrauch_kwh` per trip, or `km × vehicle_avg_consumption` as an estimate). This is what the "Your week" card on the panel's Profile & analysis page and the `usage_profile`/`usage_profile_tomorrow` sensors show — a simple, driving-only view.
- **`vehicle_discharge_usage_profile()`** — derived from a **live-SoC ratchet** that tracks the vehicle's *total* net discharge (driving **and** standby drain, e.g. climate preconditioning while parked) continuously from every SoC reading. This is the profile that actually feeds [automatic evcc mode control](Automatic-evcc-Mode-Control) — trip-only figures would miss standby drain and short trips whose SoC drop only gets reported later, while parked between them.

Until 24-09-2026, the mode-control profile fell back to the trip-log figure for any weekday the live tracker hadn't observed yet (mainly the first 1-2 weeks after setup). That fallback was removed entirely (0.98.2) rather than fixed, because it didn't exclude vacation days the way the live tracker does, and would have needed its own vacation-correction logic to match — a fresh install now simply treats an unobserved weekday as 0 kWh need until the tracker catches up, which takes about two weeks.

## The sliding window (0.98.3)

Both the vehicle and (optional) house profile used to be a lifetime cumulative average: `total kWh ÷ number of days observed` since setup. That adapts extremely slowly — a genuinely changed usage pattern (new commute, a seasonal shift) barely moves a multi-year average.

The data model is now a **sliding window of the last `USAGE_PROFILE_WINDOW_DAYS` (8) observed calendar days per weekday**:

```
{"0": [{"date": "2026-09-01", "kwh": 5.2}, {"date": "2026-09-08", "kwh": 6.1}, ...],
 "1": [...], ..., "6": [...]}
```

The average shown anywhere (`usage_profile`, `evcc_mode_control`'s buffer calculation, etc.) is simply the mean of whatever's currently in that weekday's list — the list itself is both the sum and the denominator, which is also what makes the vacation correction below trivial. A day that hasn't been observed yet is just absent from its list (not assumed to be 0 kWh), and once the window has 8 entries for a weekday, adding a 9th evicts the oldest — that eviction *is* the recency weighting, nothing more exotic than "keep the most recent N."

**Concretely**: if your commute changes and adds 5 kWh to every Tuesday going forward, the sliding window fully reflects the new normal after 8 Tuesdays (roughly two months). A lifetime average over two years of history would barely have moved by then.

### Nightly rollover fills in the zeros

A day where the vehicle genuinely wasn't used still needs to count as "observed 0 kWh" for that weekday, or the average would be biased upward by only ever recording days with actual discharge. A nightly rollover hook (`_update_vehicle_discharge_profile()`) walks every calendar day since the last rollover and adds a zero-kWh window entry for any day not already covered by a real booking — `append_recent_weekday_day(..., kwh=0.0, ...)` is additive, so if a real booking already exists for that date it's a no-op, not a double-count.

### Vacation exclusion

A day correctly excluded as vacation (`urlaub_entity` active) simply never gets a window entry at all — it's not counted as a "0 kWh day", which would otherwise pull the average down. If the vacation switch was flipped on *after* the trip already started (a documented production incident), the `urlaub_seit` service retroactively removes that day's entry from the window. Because the sliding window stores one aggregated entry per calendar day rather than a log of individual events, this correction works at calendar-day granularity — it removes the whole day's booking, not just the portion after the exact switch-flip timestamp. In practice that's the relevant case anyway ("I forgot to flip vacation mode before I left this morning").

### Outlier damping (unchanged, orthogonal)

`clamp_weekday_contribution()` caps how far a single day's contribution can pull the current window average before it's added — this is unrelated to the window mechanism itself and applies the same way it always has, just against the window's current average instead of a lifetime one.

## Typical morning departure (0.99.48)

Since 0.99.53 the earliest departure (`frueh_roh`) is the deadline for the [gentle top-up](Automatic-evcc-Mode-Control#gentle-top-up) (since 1.1.3 a single early outlier no longer sets it: from 10 valid measurements on, the earliest 10 % of the measurements — one of 10 to 19 — are left out if they are early outliers; two or more early days, or fewer than 10 measurements, count as before); since 0.99.61 an optional entity or calendar goes first and the fallback time can be set per weekday or switched off (see [Automatic evcc Mode Control](Automatic-evcc-Mode-Control#gentle-top-up)). Nothing here is wired into charge plans. The plug profile (`plug_window`) additionally derives the **typical morning departure (unplugging) per weekday**, for THIS vehicle only (evcc `vehicleName`; another vehicle on the same loadpoint counts as unplugged).

- **Capture:** an unplugged edge creates a candidate (time = start of the unplugged state, ±15 s poll accuracy). It is confirmed only after the vehicle stayed unplugged for 10 minutes; re-plugging earlier discards it. **Since 0.99.61 the whole day is measured** (before: only the first departure between 04:00 and 12:00, so midday, late and night shifts never produced a measurement). All confirmed departures of a calendar day are stored (up to 6), `erste_abfahrt` stays the first one, and the **2nd and 3rd departure of each weekday get their own statistics** (`folge`), so the deadline can be the next departure from now on (home at noon, leaving again at 12:30). A departure shortly before midnight that is only confirmed after midnight is booked on the day it happened. Nights without plugging in and days without any unplug give **no measurement** (not 0).
- **Uncertain times:** if the gap to the previous successful evcc poll is larger than 3 poll intervals (evcc unreachable, Home Assistant restart) when the edge is detected, the entry is flagged `abfahrt_unsicher`. It stays in the raw data but is not used for the statistics.
- **Holiday:** the holiday flag (`urlaub`) is frozen on the day entry; the service `urlaub_seit` marks plug entries retroactively (nothing is deleted). Marked days are not counted.
- **Statistics per weekday** (minutes since midnight; times are never averaged): median and MAD; an outlier is `|t − median| > max(3 × MAD, 45 min)`; **typical** = median of the non-outliers; **earliest** = earliest non-outlier (10th percentile from 10 values on); **confidence** = share of the measurements within 45 minutes of the median — below 0.6 the weekday is "inconsistent" (no time), below 4 valid measurements "not reliable yet" (no time). **Since 0.99.49 a second, separate rule:** if more than 25 % of the valid measurements are outliers (`PLUG_DEPARTURE_MAX_OUTLIER_SHARE`), the weekday is also "inconsistent". Example: 5 × 07:00 + 3 × 05:30 has a confidence of 0.625 (would have been "ok"), but an outlier share of 0.375 — the car left early on 3 of 8 days, so no typical time is shown. The two rules are kept apart on purpose: with a MAD of up to 15 minutes the outlier share equals 1 − confidence, with a larger MAD it is only smaller, so merging them would also discard widely spread weekdays without outliers. **`frueh_roh` (0.99.49):** the earliest valid value INCLUDING outliers (from 4 valid measurements on, also for "inconsistent"), plus `n_ausreisser_frueh` (outliers earlier than the median). `frueh` hides outliers and is only for the display of the typical time — **for any later charge planning use `frueh_roh`, not `frueh`.** The raw data is kept, outliers are only counted.
- **Window:** 12 entries per weekday for the plug profile (`PLUG_WINDOW_ENTRIES`), independent of the usage profiles' 8. The average plug duration is calculated as before, now over up to 12 entries. Entries from before 0.99.48 stay valid but give no departure measurement.

**Backfill (0.99.61):** the service `rebuild_departure_profile` ([Services](Services)) rebuilds departures from the trip log: a trip that starts at the home place begins a few minutes after unplugging (checked against the wallbox: within 2 minutes). Days with a measured departure, today, vacation days and trips recorded late (more than 30 minutes after their end, e.g. after an odometer outage) are skipped; departures less than 45 minutes apart count as one. Such days are marked `quelle: fahrtenbuch` and do not count in the average plug duration. The recorder (7 days) and evcc's `/api/sessions` (`finished` is the end of charging, not the unplugging) are not usable for this.

Limits: it takes about 4 valid measurements per weekday (and per departure number) until a time is shown, unless the trip log is used to fill it; the old `letzter_disconnect` is overwritten on every edge and is not a departure. Unplugging is not exactly the departure time. The sensor is `morning_departure` ([Sensors & Entities](Sensors-and-Entities)), the display is the section "Typische Abfahrt" in the Steckerprofil card ([Panel Tour](Panel-Tour)).

## Migration

Existing installations weren't reset to empty when this shipped. A one-time, idempotent migration converts each weekday's old lifetime total/count into a single synthetic window entry (dated "yesterday", so it's the first thing evicted once real data starts flowing in) — your existing average carries over as day 1 of the new window instead of disappearing.
