🇬🇧 English · [🇩🇪 Deutsch](Automatic-evcc-Mode-Control-DE)

# Automatic evcc Mode Control — Deep Dive

This page is the full explanation of what `evcc_mode_control_enabled` does, step by step, with worked examples — the [Configuration](Configuration) page and the `evcc_mode_control`/`evcc_charge_plan` entries on [Sensors & Entities](Sensors-and-Entities) only cover the quick reference. This page explains *why* a particular mode was chosen on a particular day.

> **Visual walkthrough:** [Charge Control: a Day in Diagrams](Charge-Control-Day-Walkthrough) shows the same logic as timelines.

## The day-ahead baseline

`engine.determine_evcc_mode(available_kwh, min_kwh, target_kwh)` is a pure comparison:

- `available_kwh >= target_kwh` → **`pv`** — the battery already covers the rest of today plus tomorrow's typical usage, pure solar charging, no rush.
- `available_kwh < min(min_kwh, target_kwh)` → **`now`** — it doesn't, force full grid charging.

`available_kwh` is simply current SoC × usable battery capacity.

This used to be a three-tier decision with a distinct `minpv` middle tier, gated by comparing the battery against a rolling 1-2 day buffer (tomorrow *and* the day after). A production incident showed why that was a problem: it forced overnight grid pre-charging for a shortfall entirely against the *day-after-tomorrow's* forecast, even though tomorrow's own need was already covered — and that second day's forecast gets reassessed with fresher, more accurate data once it's actually next, making the early reaction mostly wasted grid usage. The buffer window (`EVCC_MODE_TARGET_DAYS`) was reduced from 2 to 1, at which point `min_kwh` and `target_kwh` cover the exact same single-day window and coincide — collapsing the decision to the two-way choice above. `minpv` is still a mode you'll see written to evcc, just from elsewhere: the real-time PV-surplus override below, the weekly full-charge override, or an active [charge plan](#charge-plan).

## Building the requirement: `min_kwh` / `target_kwh`

Both are built from the same weekday usage profile (a recency-weighted sliding window over the last 8 observed days per weekday, sourced from the live-SoC discharge tracker — see [Sensors & Entities](Sensors-and-Entities)):

```
raw        = rest_heute + profile[tomorrow]   # profile[tomorrow] only in the evening, see below
min_kwh    = raw + buffer_km * consumption / 100
target_kwh = raw + buffer_km * consumption / 100   # identical to min_kwh, see above
```

(Since 0.99.52 the buffer is a fixed km surcharge, see [Buffer in km](#buffer-in-km); before it was `raw * (1 + buffer_pct / 100)`.)

**Tomorrow's need only counts in the evening (since 0.99.83).** `profile[tomorrow]` is part of the requirement only when the sun is below the horizon **and** it is not before 12:00 (without a known sun state: from 18:00). During the day and after midnight only `rest_heute` plus the buffer counts, so the car no longer charges from the grid right after midnight for the next day (e.g. Sunday 00:43 for Monday). At midnight the requirement stays continuous: the rest of the new day replaces "tomorrow" of the evening before.

`rest_heute` is today's own remaining need — the weekday average, tapered down proportional to how much of today has already elapsed (`remaining_today_kwh()`), minus what's already been used today (the "used today" baselines of the vehicle and the house roll over at 00:00:03 since 0.99.66; before, at 00:05, the need was understated for the first five minutes and then jumped), minus today's forecasted PV surplus (`pv_forecast_today_remaining_entity`, net of the house's own remaining need if `home_consumption_entity` is configured).

### The PV-surplus carryover

Here's the part that surprised us in production, back when the buffer window was still 2 days: today's PV forecast doesn't only offset *today's* need — any of it left over after that also reduces tomorrow's requirement, because that leftover surplus will (once actually captured by a normal `pv`-mode charge) raise the battery's starting point for tomorrow. The mechanism itself is unchanged by the buffer-window reduction — it's just narrower in scope now, only ever crediting against tomorrow:

```
pv_ueberschuss_nach_heute = max(0, pv_fuer_auto - rest_heute_roh)
raw = max(0, (rest_heute + profile[tomorrow]) - pv_ueberschuss_nach_heute)
```

**The incident that motivated this (2026-09-24, buffer window still 2 days at the time):** Thursday, 06:00, `available_kwh = 21.5`, buffer 30%. Weekday profile: Friday (tomorrow) 9.75 kWh, Saturday (day after) 16.5 kWh — a big weekend-trip day. Today's own need was already fully covered by today's forecast, and there was `32.5 kWh` of solar still forecasted for today beyond that.

Without the carryover: `target_raw = 9.75 + 16.5 = 26.25` → `target_kwh = 34.1`. `available_kwh (21.5) < target_kwh (34.1)` → **`minpv`**, charging from the grid at 6am even though it's a sunny day.

With the carryover: leftover surplus `28.8 kWh` (32.5 minus the tiny bit today still needed) more than covers the whole `26.25 kWh` window → `target_raw = 0` → **`pv`**. The car waits for solar as intuitively expected.

**The second incident, later the same day, that led to shrinking the buffer to 1 day:** even with the carryover fixed, the car still charged from the grid overnight on a different evening — this time because the forecast fell just short (32.5 kWh forecasted vs. a 34.12 kWh two-day target), even though tomorrow's own need (12.68 kWh) was comfortably covered on its own. The shortfall was purely against the day-after's estimate. Since that day gets a fresh, more accurate forecast once it's actually next, pre-charging a full day early traded a small, still-uncertain gap for real, immediate grid usage — not a good trade. Hence the buffer window reduction described above.

**A current, simple example:** usage profile says 8 kWh/day, buffer 30 km at 20 kWh/100 km (6 kWh), 45 kWh usable, 40% SoC (18 kWh) available. Required = 8 + 6 = 14 kWh → 18 kWh already covers it, so evcc gets `pv`.

The `evcc_mode_control` sensor's `pv_ueberschuss_puffer_kwh` attribute shows exactly how much surplus was credited this way, so you can see this mechanism working (or not) on any given morning.

## The real-time layer: catching small surplus

The day-ahead baseline above is recomputed roughly once a minute — intentionally slow, day-scale logic. On top of it, a faster layer reacts to the *current* PV surplus (grid export, capped at the real PV generation since 0.99.60) and can upgrade `pv` → `minpv` in real time (never the other direction):

- Surplus below `wallbox_min_power_w` (default 1380 W = 6 A × 230 V) but still positive → in pure `pv` mode the wallbox wouldn't draw anything at all (an EV charger can't modulate below its minimum current), so the surplus would just be exported. The override upgrades to `minpv` so it gets used, topped up with a bit of grid power to reach the minimum.
- A 100 W hysteresis band prevents flapping once it's in `minpv`: it only drops back to `pv` once surplus clears the threshold by that margin.
- **Two protection conditions (since 0.99.55):** the step-up only happens with real PV generation (evcc `pvPower` > 0 W) and a surplus of at least **15 %** of `wallbox_min_power_w` (210 W at 1400 W). Tiny surpluses at dusk or at night (balance noise of a few watts) are fed in instead of being topped up with grid power. Once in `minpv`, it stays until the surplus falls below that threshold minus the 100 W band. Without a PV measurement in evcc (`pvPower` missing) only the minimum share applies. The economic cap below still applies in addition; the stricter condition wins.
- **Battery export is not PV surplus (since 0.99.60):** the surplus is derived from the grid power, which also contains energy the house battery exports. It is therefore capped at the real PV generation (`min(surplus, pvPower)`) before the checks above and before the economic cap. Example: 700 W export with only 38 W PV (dusk, the battery discharges more than the house needs) counts as 38 W and never raises `pv` to `minpv`. Before the cap, such export started short charging bursts from battery and grid. Without a PV measurement nothing is capped.

### The economic cap

Charging with a mostly-grid top-up to catch a small solar dribble isn't automatically a good deal: solar used for charging isn't free either — every kWh not exported instead forgoes the feed-in tariff. `evcc_realtime_override_min_solar_share` (a percentage, off by default) gates the upgrade: it only happens if the resulting blended price implies at least that much solar share.

```
blended_price = (surplus_w × feed-in tariff + grid_topup_w × grid price) / wallbox_min_power_w
```

The equivalent price ceiling for your configured share is computed **fresh every cycle** from evcc's own live tariffs (`tariffFeedIn`/`tariffGrid`), not stored as a fixed number — so it stays correct automatically if your tariff changes. A sensible starting point is 50% (the exact midpoint between your feed-in tariff and grid price): `ceiling = (feed_in + grid) / 2`. The Analyse panel tab has a "Wirtschaftlichkeit Netz-Zuschuss" card visualizing this live (see [Panel Tour](Panel-Tour)).

## Max. target SoC

The daily profile-based target SoC written to evcc is capped at a configurable percentage (`evcc_mode_control_target_soc_max`, default **80 %**), so the car isn't charged to 100 % every single day — which many manufacturers say accelerates battery aging. The cap also applies when the target is boosted to take up real PV surplus that would otherwise go to waste: it boosts up to the cap instead of always to 100 %. It deliberately does **not** limit the separate, opt-in [weekly full charge](#everything-that-can-override-the-profile-based-mode) for cell balancing, which still reaches a true 100 % when due. The active cap is visible as the `target_soc_max` attribute of the "evcc Modus-Steuerung" sensor, and it can be changed in the charge management of the panel's Overview page as well as in the options.

**Exception: the [gentle top-up](#gentle-top-up) (since 0.99.63).** When the need itself is charged softly (`minpv`, `nachladen_sanft` / `sofort_sanft`), evcc's minimum SoC is 0 and the need is reached through the charge target (`limitSoc`). The target therefore never falls below the minimum need there, even if the cap is lower. Why: with a cap of 20 % and a car already at 24 % evcc has nothing to charge, `minpv` delivered no energy for hours, and the control only escalated to `now` at full power once the deadline check ran out of time (issue #65). The cap still limits the comfort target and the surplus raise, and in `pv` and `now` nothing changed (`now` reaches the need through the minimum SoC). With a cap above the need (e.g. the default 80 %) this makes no difference. A cap far below the daily need is contradictory: the need wants more than the cap allows.

## Range (km) first

Since 0.99.50 the panel shows charge control as **range in km first**, with SoC and kWh as a small second line. The server is the only place that converts: `usable_kwh` (the configured usable capacity, the same one `available_kwh` uses) and one consumption in kWh/100 km — since 0.99.89 taken from the live SoC and the kilometres driven (see [Where the consumption comes from](#where-the-consumption-comes-from-since-09989) below), else the lifetime average. The same consumption drives the range estimate sensor, the charge-plan km conversion and the feedback text ("Erreichbar: +90 km (12,5 kWh), fertig ca. 07:20"). The attributes are listed under `evcc_mode_control` in [Sensors & Entities](Sensors-and-Entities) (contract for the Glow card). Nothing written to evcc changed; the sliders stay SoC.

Honest limits: km is an **estimate** from your real consumption of the last 60 days, weighted towards days with a temperature close to the current one (since 0.99.89), and can differ from the on-board display; at the target time the weather (and thus the consumption) may differ; the unit is always km (`odo_unit` "mi" only affects the odometer display). Without a known consumption everything falls back to % / kWh.

### Where the consumption comes from (since 0.99.89)

Until 0.99.88 the consumption behind "Estimated Range" and every km value of the charge control (minimum, target, rest of today, buffer, the km charge plan) came from the trip log: the temperature band, otherwise the last 30 days. Many short trips (heating, SoC rounded to whole percent) pushed that average up, and at a band limit (for example 10.0 °C) the range jumped.

- **Daily log:** since 0.99.89 EV Assistant keeps a daily log from the live SoC counter (`vehicle_discharge_kwh_total`) and the odometer (stored keys `range_snap`, `range_tage`, `range_temp_acc`; it fills up from the first midnight after the update).
- **Consumption:** the energy per kilometre of the **last 60 days**, weighted by recency (half-life 30 days) and by how close each day's mean outside temperature is to the current one (**a smooth bell curve of 4 °C instead of hard bands**, so there is no step at a band limit). Only **days with at least 15 km** count; days with an implausible consumption (outside 8 to 40 kWh/100 km) are ignored. Without an outside temperature, or while no day lies near the current temperature, only the recency counts.
- **Fallback:** until at least **80 km** of such days are logged, the **lifetime average** applies (charged kWh divided by km driven since setup). In winter it is often too optimistic (summer values) until enough days exist.
- **Trip log:** it no longer enters the range or the km conversion of the charge control; it only serves the trip log itself and its statistics (`verbrauch_nach_temperatur` and the temperature band stay on the sensor as trip-log statistics).
- **Attributes:** the sensor "Estimated Range" (`range_estimate`) shows `verbrauch_quelle` (`live_soc` or `lebenszeit`) and, for `live_soc`, `live_soc_tage` (number of days used).
- **Effect on the charge control:** a km buffer or a km target converts to a different number of kWh than before. Example (from the CHANGELOG): 20 km at 26 instead of 33 kWh/100 km are 5.2 instead of 6.6 kWh. The kWh targets themselves still come from the live SoC profiles.

## Home battery priority (separate mechanism)

`evcc_battery_priority_enabled` is unrelated to the mode decision above — it's about evcc's own `prioritySoc` setting (how much PV surplus the home battery gets before the vehicle does). A `prioritySoc` fixed at 100% means the battery always fills up completely first on any PV-surplus day; if the vehicle leaves right around when that happens, it gets essentially no solar charge. When enabled, ev_assistant lowers `prioritySoc` while the vehicle is plugged in (giving it priority over the battery) and restores your own setting once it disconnects. This only affects how *charging* surplus is split — it has no effect on the battery's *discharge* behavior.

## Charge Plan

A separate, opt-in-by-use complement to everything above: sets evcc's own charging plan (target-time charging) via the `set_evcc_charge_plan` service (`config_entry_id`, `target_soc`, `target_time` as a Unix timestamp) or the charge plan in the charge management of the panel's Overview page — "the car needs to be at 80% by 7am tomorrow." evcc then decides itself *when* to charge (tariff-/PV-optimized) to hit that deadline, the same mechanism its own UI's charging plan uses. Only needs `evcc_host` configured, no `evcc_mode_control_enabled`.

This solves a case the day-ahead baseline above doesn't: a hard deadline. The `pv`/`now` decision only looks at tomorrow's typical usage, never a specific clock time.

**While a plan is active** (`evcc_charge_plan` sensor has a state), the automatic mode/SoC control above steps back entirely and writes nothing — regardless of whether the plan was set through ev_assistant or directly in evcc's own UI, so the two mechanisms never fight over the loadpoint. It resumes automatically as soon as the plan is cleared (`clear_evcc_charge_plan` service, or clearing the plan in the panel), or once evcc's own plan naturally expires.

## Everything that can override the profile-based mode

In priority order, roughly:

1. **Vacation** (`urlaub_entity` active) — the whole control pauses, nothing is written. Since 0.99.85 the vacation calendar (service `set_urlaub_zeitraum`) works in addition to the switch with the same consequences: the usage profiles leave the days out and the control pauses. The `urlaub_aktiv` attribute of the `evcc_mode_control` sensor is true if the switch is on, today lies in a range set by hand, or (since 0.99.88) a calendar event of the vacation calendar is running, see [below](#vacation-calendar-as-a-source-since-09988).
2. **Weekly full-charge balancing** (`weekly_full_charge_enabled`) — as soon as it is due (interval elapsed since the last full charge ≥ 98 %), the target SoC is raised to **100 %**; the daily maximum target SoC does not apply to it. Since 0.99.64 the charge goes **through to 100 %**: at 98 % the full charge counts as done (the weekly counter restarts), but the target stays at 100 % until the car reaches 99.5 %, after 90 minutes (some cars stop at 99 %) or when it is unplugged (`balancing_nachlauf`, event log `vollladung_nachlauf` / `vollladung_nachlauf_ende`). It only starts if the full charge was due when 98 % were reached, a manual charge to 98 % does not trigger it. It has two stages:
   - **Stage 1 — due:** target 100 %, mode unchanged (`pv`). Surplus (sun, full home battery) is charged into the car right away, without forcing grid power. The real-time PV override may still add `minpv` where the grid top-up is economical.
   - **Stage 2 — forced:** `minpv` + 100 %, i.e. grid power is allowed. This happens when the PV that is still to come cannot finish the charge: the PV left for the car (remaining-today forecast minus remaining house consumption) is less than the energy needed up to 100 % × 1.2, or the solar day is over (forecast ≤ 0.3 kWh) **and** tomorrow's forecast (`pv_forecast_entity`) does not cover the need either. So in winter with hardly any PV a full charge still gets completed. If the PV is sufficient it is *not* forced, also not at night: the charge may pause overnight and finish with surplus the next morning (at 00:00 the remaining-today forecast jumps to the new day's forecast).
   - Without a configured remaining-today forecast entity the fallback is the night, 23:00 until 06:00 local time.
   The `evcc_mode_control` sensor's attributes: `balancing_faellig` and `balancing_aktiv` (override in effect, target 100 % — the Glow card pulses its button while the car is charging) are true from stage 1 on; `balancing_erzwungen` only in stage 2.
3. **A manual mode or the write-back pause** (`set_evcc_manual_mode`, `set_evcc_mode_control_pause`) — the panel keeps showing the computed recommendation, but nothing is written to evcc until it's cleared.
4. **An active charge plan** (`set_evcc_charge_plan`) — the automatic control steps back entirely; evcc's own tariff-/PV-optimized planning takes over.
5. The day-ahead `pv`/`now` baseline + PV-surplus carryover (above).
6. The real-time override + economic cap (above), only ever `pv` → `minpv`.
7. The opportunistic surplus target raise (`target_soc` → the maximum target SoC while real surplus is available and mode is already `pv`). **Since 0.99.56, in base mode `pv` the written target is always the maximum target SoC** (a higher balancing target wins); `min_soc` is only rewritten when it changes by at least 5 percentage points. The behaviour described next (holding through clouds) is therefore part of this rule. It switches on after 5 minutes of continuous surplus and real PV power. Since 0.99.56 it then **stays on through clouds** (surplus ≤ 0) as long as the base mode is `pv` and real PV power is present — in `pv` mode evcc does not charge without surplus anyway, and lowering the target would only stop a running charge. It switches off after 5 minutes without PV power, immediately at sunset (sun below the horizon) or as soon as the base mode is no longer `pv`. The change is logged as `ziel_anhebung_geaendert` with the reason (`ueberschuss_da`, `pv_weg`, `sonne_unten`, `modus_nicht_pv`). A small remaining risk at dusk now only exists with a surplus of at least 15 % of the wallbox minimum power (real-time override protection). Its on/off state is persisted for up to 15 minutes, so a reload of the integration (e.g. after changing the maximum target SoC) or a Home Assistant restart does not interrupt a running PV charge; after a longer outage it starts "inactive" again.

## Vacation calendar as a source (since 0.99.88)

The optional setting **"Vacation calendar"** (`urlaub_kalender_entity`, a `calendar` entity such as `calendar.familien_urlaub`) works **in addition to** the vacation switch (`urlaub_entity`) and to the days set in the panel (`urlaub_zeitraeume`). Without the setting nothing changes.

- **Time window from the start time:** An event counts as vacation from its start time to its end, not as whole days. Trips and consumption inside that window are left out of the weekday usage profiles (live SoC, trip log, house, plug profile) and the automatic evcc control pauses. Everything before counts as usual: for example a half working day with the drive there and back before the vacation starts at 14:00; the drive to the airport afterwards does not count. **All-day events** cover whole days (the end is exclusive, as in Home Assistant).
- **Reading:** shortly after the start and then every 30 minutes with `calendar.get_events` (35 days back to 400 days ahead). Every read replaces the stored state, so deleted or changed events follow. If the calendar cannot be read, the last state is kept and the event log gets an entry (`urlaub_kalender_fehler`, and `urlaub_kalender_wieder_lesbar` when it can be read again). A change writes `urlaub_kalender_aktualisiert` with the number of time windows to the event log.
- **Limits:**
  - The time windows apply at the moment of booking, **not retroactively**. If an event is only created after the trip, the consumption stays booked. For that use the vacation calendar in the panel and `urlaub_seit`.
  - Profiles that keep a whole day as a single sum (house consumption, empty day entries of the vehicle profile) do not know the time of day. There a day counts as vacation if the events cover at least half of it (12 hours). A start at 14:00 leaves the start day in the house profile, a start at 10:00 takes it out.
  - The plug profile (morning departure) marks a day as vacation entirely as soon as it lies in a vacation at any time, as with the switch.
  - All events of the calendar count, there is no filter by title. Best use a calendar of its own for vacation.
- **`urlaub_aktiv`:** the attribute of the `evcc_mode_control` sensor is true if the switch is on, today lies in a range set by hand, or a calendar event is running right now.
- **`urlaub_kalender_termine` (since 0.99.89):** the same sensor lists the events read from the vacation calendar with `start`, `ende`, `von`, `bis`, next to `urlaub_zeitraeume` (the days set by hand). Only today's and future events (back to yesterday), at most 10. Visible under Developer tools → States, for example to check that the calendar is read and when an event starts.

## Buffer in km

Since 0.99.52 the safety buffer is a **fixed surcharge in km** (option, default 30 km, 0–300), not a percentage. It is converted to kWh with the consumption currently in use (`verbrauch_kwh_100km`, see [Where the consumption comes from](#where-the-consumption-comes-from-since-09989)) and added to the need **after** the PV deduction, so it stays as a minimum reserve even on sunny days and is not reduced by the PV forecast. It applies to `min_kwh`, `target_kwh` and the "needed tomorrow" value ("charge before PV" included). With a fully PV-covered need `min_kwh` is therefore the buffer itself, not 0.

- Resolution: runtime override (service `set_usage_profile_buffer_km`, `null` resets; the panel's buffer setting works in km) before the option.
- Unknown consumption: the old percentage (option/override, default 20 %) is the fallback; the attribute `puffer_art` (`km` | `prozent`) says which one applies. `puffer_km`, `puffer_kwh`, `puffer_prozent` are on `usage_profile_tomorrow` and `evcc_mode_control`.
- Existing installations switch from a 20 % surcharge to 30 km (the km option has its own key). The stored percentage stays untouched.

## Gentle top-up

Since 0.99.53 (option, default on; off = exactly the previous behaviour) a base `now` from the decision above is softened as long as the minimum charge power still reaches the target in time. Everything else (need calculation, `determine_evcc_mode()`, weekly balancing, real-time PV override, surplus target raise, manual mode, vacation pause, charge plan) is unchanged; the softening sits directly after the base decision and only touches a `now`.

- *Rest of today (net of PV) plus buffer* is the "sofort" part (never above `min_kwh`). If its shortfall cannot be charged at minimum power within 2 h (plus a 0.5 h reserve) the mode stays `now` (`sofort_zu_langsam`), otherwise `minpv` (`sofort_sanft`). **Since 0.99.62:** if the next departure is still ahead *today*, the time until then (at most 8 h) is used instead of the 2 h. Reason: at 0:00 the remaining need of the day starts again with the full weekday average, so the car suddenly lacked "today's need plus buffer" and switched to `now` at full power (e.g. 11 kW) although the departure was still hours away. **Since 0.99.93:** the 2-hour limit (`sofort_zu_langsam`, "the car may still be needed today") applies **during the day**. In the **evening** (sun below the horizon and not before 12:00, without a sun state from 18:00 — the same rule as for tomorrow's need) the time until the next departure counts (at most 8 hours), exactly as after midnight with a departure today. The car then charges softly (`minpv`, `sofort_sanft`) as long as the minimum power reaches the need in time, only otherwise it stays at `now`. Example (from the CHANGELOG): on 2026-11-28 at 20:01 (SoC 18 %, next departure the next day at 09:21, 13 h away) the missing 6.5 kWh up to the buffer could not be charged at minimum power within 2 h, so the car charged at 10 kW; now the 8 h horizon counts and the mode is `minpv`. **Since 1.1.2** the 2-hour limit applies during the day only while there is still need left today (`rest_heute_kwh` above 0.05 kWh). If the day's need is already driven (rest of today = 0), the time until the next departure counts during the day as well (at most 8 hours), and the reserve (buffer) is refilled gently with `minpv` instead of `now` (case 2026-12-28: 51 km driven, reserve refilled at 10 kW). **Intended reserve rule (during the day, while there is still need left today):** if the battery is below "rest of today plus buffer", the mode stays `now` (`sofort_zu_langsam`) even without a deadline, as long as the reserve cannot be reached with the minimum power within the next roughly two hours.
- Otherwise, below `min_kwh`: sun up and enough time until the next departure → `pv` (`wartet_auf_sonnenuntergang`); after sunset → `minpv` (`nachladen_sanft`). It charges with `minpv` first and only switches to `now` (`frist`) **towards the end**, when even `now` would barely make it before departure (since 0.99.66; `minpv` always charges single-phase, so 1.38 kW). The power of `now` is the charge point's maximum current × phases, reduced by 15 %, plus 0.5 h reserve. Example: 12 kWh missing with departure 05:30 on an 11 kW wallbox → `minpv` all evening and night, `now` from about 03:45 for the last stretch (before 0.99.66: `now` from about 20:25). Without a known maximum power from evcc the old rule applies (minimum power as yardstick).
- Hold time: a `now` chosen because of `frist` or `sofort_zu_langsam` stays until the available energy reaches its threshold (no flapping at the boundary); it survives a restart and is cleared on pause, manual mode, vacation or an active charge plan. **Since 0.99.81 the hold for `frist` ends with its deadline:** it remembers the deadline it was set for (`evcc_now_halt.frist`) and ends as soon as that departure is over or the deadline moves to another day; then the control calculates again and sets `now` again only under real deadline pressure. Before, a never-plugged-in car stayed on "Fast" after the departure. The hold for `sofort_zu_langsam` is unchanged. **Since 0.99.93** a `now` that the daytime protection held is re-evaluated once when the evening horizon applies: the hold remembers under which horizon it was set (new key `lang` inside `evcc_now_halt`; a hold from an older version has none and is re-evaluated once). During the day nothing changes. **Since 1.1.2** the hold compensates the SoC rounding: a shortfall within half an SoC step (0.5 % of the usable capacity, 0.25 kWh at 50 kWh) counts as reached. Before, it only released one full SoC step later (case 2026-12-28: 14.0 of 14.04 kWh, `now` stayed although the 28 % target was reached).
- Deadline = the next departure (`abfahrt_frist`, source in `frist_quelle`). Order since 0.99.61: (1) **entity or calendar** (optional `evcc_departure_entity`: `input_datetime`, timestamp sensor, calendar — start of the next event — or the phone's "next alarm"; a time within the next 36 hours is used and takes precedence, `entitaet`), (2) **statistics of the weekday**: the next departure that is still ahead today, otherwise the first one of tomorrow — the 1st departure with its earliest valid time (`frueh_roh`, cautious even when inconsistent), the 2nd and 3rd only when their statistics are `ok` and with the earliest non-outlier time (`frueh`; since 0.99.62, so a rare errand cannot set a hard deadline) (`profil`; a reliable value needs about 4 measurements, the whole day is measured, see [Usage Profile Deep Dive](Usage-Profile-Deep-Dive#typical-morning-departure-09948)), (3) **fallback time per weekday** (options `evcc_departure_fallback_mon` … `_sun`, an empty field uses the general `evcc_departure_fallback_time`, default 06:00; `fallback`), (4) **no deadline** (option `evcc_departure_fallback_enabled` off): without statistics and entity there is no time pressure and only the PV surplus decides (`keine`; irregular departures, second car). Changes of the source are logged as `abfahrt_frist_quelle_geaendert`. With changing shifts a weekday is "inconsistent" and the earliest value is used (cautious); use the entity or calendar for exact times. Minimum power = minimum current × phases × 0.23 kW, phases = configured phases else 1 (lowest assumption).
- **`min_soc` 0 in the softened case:** evcc's own Min-SoC charges at full power immediately, independent of the mode, so exactly then `min_soc = 0` is written. evcc's own safety net for an HA outage is weaker in that case.
- No `sun.sun` → gentle charging (`minpv`), never `now` because of that.

Attributes on `evcc_mode_control`: `nachladen_status`, `nachladen_grund`, `nachladen_ab`, `abfahrt_frist`, `frist_quelle`, `sofort_kwh`, `sofort_km`. The event log has `evcc_nachladen_status` on every status change. The classic panel showed this as a status line ("Nachladen ab Sonnenuntergang (ca. 18:40)", "Lädt sanft, fertig ca. 03:10" or "Dringend: Frist 06:30"); the Glow card shows it as a line in the charge management with state, reason and the local times (`nachladen_ab`, `abfahrt_frist`), only while the option is on.

Honest limits: gentle charging takes longer (4.8 kWh at 1.4 kW about 3.4 h); the minimum power is an estimate, re-evaluated every minute; before sunset nothing is charged from the grid for tomorrow unless the deadline is close.

## Example: notify when forced grid charging kicks in

If you rely on solar and have this feature enabled, this automation fires whenever the computed mode drops all the way to `now` — the usage profile decided your current battery plus expected solar won't cover tomorrow, so grid charging is being forced. The exact `entity_id` below depends on your vehicle's device name.

```yaml
automation:
  - alias: "EV Assistant: forced grid charging"
    trigger:
      - platform: state
        entity_id: sensor.your_vehicle_evcc_mode_control
        to: "now"
    action:
      - service: notify.notify
        data:
          title: "EV charging forced from the grid"
          message: >
            evcc mode switched to "now" — {{ state_attr('sensor.your_vehicle_evcc_mode_control', 'rest_heute_kwh') }} kWh still needed today, not enough solar/battery to cover it.
```
