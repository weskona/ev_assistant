# Changelog

All notable changes to the EV Assistant integration. Format inspired by [Keep a Changelog](https://keepachangelog.com/), versioning in `manifest.json`.

## [1.1.3-beta.13] - 2026-12-31

### Fixed

- **Late-booked evcc sessions now land in the right period.** When a session is assigned to the vehicle later, or changes in evcc after it was booked, the automatic booking raised the running total and therefore also the *current* day, week, month and year, even if the session began in an earlier period. The baselines of the periods that began after the session are now shifted by the same amount, so only the periods the session actually began in change (a counter-booking works the same way). The total "since setup" is unchanged. Suggested by mtchecker in issue #126.

## [1.1.3-beta.12] - 2026-12-31

### Fixed

- **Home charging kWh sensor no longer `total_increasing`.** The reconciliation with evcc's session log can lower the total when a session shrinks in evcc (a counter-booking). Home Assistant's recorder reads a drop on a `total_increasing` sensor as a meter reset and can distort the long-term statistics; the sensor is now `total`, like *Total kWh*. Home Assistant may show a repair hint about changed statistics metadata for this sensor once after the update (issue #126).

## [1.1.3-beta.11] - 2026-12-30

### Security

- **Exports are no longer public.** *Create backup*, *Export trip log* and *Export event log* used to write their files to `/config/www/`, and Home Assistant serves everything there under `/local/` **without any login**. Anyone who knew or guessed the file name (it contains the entry ID) could read the trip log with start and destination places, the charge history with prices and providers, and the event log. The three services now return the text as a service response (`filename`, `content`), and the panel saves it through your logged-in connection; nothing is written to `www/` any more. The safety copy that *Restore backup* makes first now goes to `/config/.storage/`. **On update, old export files of this integration (`ev_assistant_backup_*`, `ev_assistant_fahrtenbuch_*`, `ev_assistant_event_log_*`) are moved from `www/` to `/config/ev_assistant_exports/`** (moved, not deleted, so an existing backup is kept; a warning in the log lists the files). Automations that used the old `/local/...` links need to use the service response instead.
- **Places no longer in sensor attributes.** The attributes of *Last charge cost* and *Last trip km* no longer carry the provider (charging location) and start/destination places; every Home Assistant user can read attributes and the recorder stores them. The data is unchanged in the trip log and charge history; the panel reads it through its own connection. Open trips still list their suggested places (the panel needs them to pre-fill the confirmation form).
- **Event log only for administrators.** The WebSocket command `ev_assistant/event_log` and the service `export_event_log` are for administrators only (the log mentions technical details such as the evcc host); the panel hides the event log block for other users.
- **Who sees what (documented):** every logged-in Home Assistant user who opens the panel sees the trip log (with places) and the charge history, because the panel needs them to be operated by everybody; backup, restore, reset and the event log are for administrators.
- **Backup, restore and reset only for administrators.** The services `export_backup`, `restore_backup` and `reset_lifetime_kpis` refuse calls from non-administrator users; automations, scripts and YAML calls without a user still work. In the panel those blocks (backup, restore, reset) are hidden for non-administrators; everything else in the panel works for every user as before.
## [1.1.3-beta.10] - 2026-12-30

### Changed

- **No more HA Core warning "custom integration 'ev_assistant' has an update listener and should use it for scheduling a reload"** (it stops working in Home Assistant 2026.12). The update listener that only reloaded the entry is gone; the reload is now triggered explicitly where the settings change: when you finish the options flow, and when the weekly full charge, the evcc target SoC maximum or the minimum solar share is changed from the panel. Behaviour is the same as before, and the minimum Home Assistant version stays 2024.4. Preparation for the HACS default store.

## [1.1.3-beta.9] - 2026-12-30

### Added

- **Glow card as a dashboard card, switchable in the panel** (issue #12). In the panel under *Settings → Dashboard card* (administrators only) you can switch the card on: EV Assistant then loads it on every Home Assistant page, so `type: custom:mg-car-dashboard` works on normal dashboards without adding a Lovelace resource (use `ev_assistant_entry` / the card options as described in the wiki). The switch is off by default and applies to the whole instance; switching it off takes effect on the next page load. It is stored in `.storage/ev_assistant.settings`. If you already load the card as a resource from HACS or `/config/www`, leave the switch off (or remove that resource); two copies are harmless, the first one loaded wins. New WebSocket commands `ev_assistant/settings_get` (all users) and `ev_assistant/settings_set` (administrators), listed in `docs/stable-interfaces.md`. Card version 4.1.0.

## [1.1.3-beta.8] - 2026-12-30

### Changed

- **The Glow card now lives in this repository** (issue #12). Until now EV Assistant copied the card from deepblue120's own repository (`glow-dashboard`) and updated it automatically. From now on the card is part of EV Assistant and is maintained here, by deepblue120 (the author of the card, now a contributor of this project) and weskona together; the history up to v4.0.14 stays in `glow-dashboard`. The card looks and works exactly as before (the file is unchanged, still v4.0.14). The automatic copying (`GLOW_VERSION`, the workflows "Sync Glow card" and "Glow sync check") is gone; the workflow "Glow card check" now checks every change of the card (valid JavaScript, all texts translated). The license of the card (MIT, deepblue120) and of the bundled font (SIL OFL) are part of the integration (`frontend/LICENSE-glow-card.txt`, `frontend/OFL-Outfit.txt`); changes of the card are listed in `docs/glow-card/CHANGELOG.md`; the README names deepblue120 under credits. If you load the card separately as a Lovelace resource from `glow-dashboard`, you can keep doing so; the switch to load the bundled card on dashboard pages comes with 1.1.3-beta.9.

## [1.1.3-beta.7] - 2026-12-30

### Fixed

- **A single early outlier no longer sets the departure deadline of a weekday** (issue #138, reported by @deepblue120). The earliest valid departure of a weekday (`frueh_roh`) deliberately includes outliers, so that a systematically early day is not hidden behind a "typical" time. With 11 measurements, one real trip at 00:06 among otherwise late-morning departures set the deadline for soft recharging to 00:06. From 10 valid measurements on, the earliest 10 % of the measurements (one of 10 to 19) are now left out of `frueh_roh` if they are early outliers. Two or more early days, or fewer than 10 measurements, behave as before. The typical time, status and confidence are unchanged.

## [1.1.3-beta.6] - 2026-12-30

### Added

- **Home charging without evcc now shows start time, duration and SoC in "Laden & Kosten"** (issue #127, follow-up by @markusdlugi). Sessions of the generic method were listed with their end time only. EV Assistant now also stores the start time and the SoC at the start and at the end of the session (new optional fields `start_ts`, `soc_start`, `soc_end` in `home_sessions`), and the panel receives them as start (so the duration follows), `socStart` and `socEnd`. Only sessions that begin after the update get these fields; earlier sessions cannot be reconstructed and keep showing the end time. A session that was running during a restart has no start (the start is unknown) and no SoC. The SoC is omitted if it is not plausible (end below start), and it is only as exact as the vehicle's SoC sensor at that moment.

## [1.1.3-beta.5] - 2026-12-30

### Fixed

- **Trip start SoC is taken before the trip, not after its first kilometres** (issue #135, reported by @markusdlugi). Vehicles whose SoC arrives bundled (whole percent, about every 15 minutes, SoC a few milliseconds before the odometer) were logged with the SoC of the moment the trip was detected, which already contained the first stretch of the trip: a short trip started and ended at the same value and showed 0 kWh, and longer trips lost their first part. Consumption per temperature and the average consumption were too low as a result. A trip now starts with the SoC at the end of the previous trip (after any correction), or after the last charge in between. A drop while parked counts towards the new trip (preconditioning, first stretch of the drive) if it is younger than 2 hours; an older drop is standby loss and moves the reference down. EV Assistant now keeps the last SoC values for this (new stored key `soc_history`).
- **The late end-of-trip SoC correction now only applies within 45 minutes** (was 24 hours). A small drop (up to 1.5 percentage points) that arrives hours after a trip is usually the start of the next trip, not a delayed end value of the previous one, and used to be booked to the wrong trip. Trips that were already recorded wrongly are not repaired automatically.

## [1.1.3-beta.4] - 2026-12-30

### Fixed

- **Reconciliation `reconcile_home_sessions` now also corrects the period values (day, week, month, year)** (issue #126, reported by @mtchecker). Beta 2 added the whole correction to every period baseline, so it vanished from all periods: the running total was right, but month and year still showed the old values. Now each current period is raised by the amount that can be proven from evcc's log: a finished session that began in the period must be part of that period's value, so the value can never be lower than the sum of those sessions (energy and cost). The preview lists this per period (`perioden`: log sum, current value, difference). The period part also runs when the running total is already correct, which repairs installations that already ran the Beta 2 reconciliation: run the service again (first as a preview, then with `apply: true`); the total is not raised a second time. Values are never lowered. It is a lower bound: if a correction cannot be assigned to a period unambiguously, it stays untouched. The backup `home_totals_vor_abgleich` now also records the applied differences.

## [1.1.3-beta.3] - 2026-12-29

### Fixed

- **"Laden & Kosten" now shows home charging without evcc** (issue #127, reported by @markusdlugi). With the home charging method "generic" (wallbox sensors, no evcc) the home sessions were recorded and counted correctly in the "Heimladen" sensors, but the panel built its list only from evcc's session log, which is empty without evcc. The bars "Heim PV" / "Heim Netz" stayed at 0 and the period figures (energy, cost, average price, €/100 km) counted public charges only. Without evcc, the panel now receives EV Assistant's own home sessions in the same form as evcc sessions (time, energy, cost, solar share). Sessions of the generic method carry no duration, so the panel shows none. No change for installations with evcc.

## [1.1.3-beta.2] - 2026-12-29

### Added

- **Service `reconcile_home_sessions`: compare the home charging totals with evcc's session log** (issue #126, second step). Shows per vehicle how much energy and cost evcc's log contains that the running totals lack, for example sessions that were assigned later or grew after booking before version 1.1.3. By default it is a **preview only** (the response of the action, visible in Developer tools → Actions, "Perform action" with response); nothing changes. With `apply: true` the difference is added to the totals (kWh and cost); the period values (day, week, month, year) are shifted by the same amount so the correction does not show up as charging today, and "since setup" rises. The totals are never lowered. It is a minimum correction: sessions that have left evcc's rolling log cannot be detected. The previous totals stay in `home_totals_vor_abgleich`, and the event log shows `home_sessions_abgeglichen`.

## [1.1.3-beta.1] - 2026-12-29

### Fixed

- **Home charging totals now book evcc sessions that were assigned to the vehicle later or whose values changed afterwards** (issue #126, reported by @mtchecker). Until now the running totals (kWh and costs, "since setup" and the periods based on them) used a watermark per vehicle: a finished evcc session was added once if it was newer than everything counted before, and never looked at again. Two cases fell through: (1) a session that was later assigned to the vehicle in evcc (older than the watermark) was never counted; (2) a session that had been counted with a small intermediate value kept that value even though its energy grew later. EV Assistant now keeps a persistent session register (new stored keys `home_session_ledger` and `home_session_ledger_seeded`): per finished evcc session with a vehicle, what has been booked for it, keyed by the evcc ID plus the creation time (the ID restarts after an evcc database reset). New sessions are booked in full even when they are older than the watermark; a known session whose energy, cost or vehicle changed is corrected by the difference; sessions that drop out of evcc's rolling log stay in the totals and are not counted twice. The event log shows `home_sessions_nachgebucht` with the number of sessions and the kWh/costs booked afterwards. Existing installations are migrated once: sessions up to the watermark count as already booked at their current values, so past misbookings are not corrected automatically (a preview and reconciliation for existing installations is planned as a separate step). **Beta:** installable through HACS with "Show beta versions".

## [1.1.2] - 2026-12-28

### Fixed

- **Soft recharge: the hold on `now` no longer hangs on the SoC rounding.** The SoC comes in whole percent (0.5 kWh steps at 50 kWh), the target in kWh with decimals. At 28 % (14.0 kWh) against a target of 14.04 kWh the hold `sofort_zu_langsam` was only released one full SoC step later, so the mode stayed on `now` although the target was reached (2026-12-28, twice in one day). A shortfall within half an SoC step now counts as reached, for the hold as well.
- **Soft recharge: no short "car is still needed today" horizon once the day's need is driven.** During the day the 2 h limit applied even when the rest of today was already 0 (51 km driven), so the reserve was refilled with `now` at full power. With rest of today = 0 the time until the next departure now counts (at most 8 hours), as in the evening, so the car charges gently (`minpv`, `sofort_sanft`) as long as the minimum power is enough in time. The reserve itself (buffer) is still held.

## [1.1.1] - 2026-12-21

### Changed

- **Glow card updated from v4.0.11 to v4.0.14** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.11...v4.0.14)).

## [1.1.0] - 2026-12-18

### Added

- **New attribute `fahrten_nach_temperatur` on the sensor "Estimated range" (`range_estimate`).** It shows how many trips and kilometres stand behind each temperature band of the trip log statistics (`{"0-10°C": {"fahrten": 14, "km": 212.4}, ...}`), including bands that have fewer than the 3 trips needed for an average in `verbrauch_nach_temperatur`. So you can see how reliable a band value is and why a band is still missing. Display only: the calculation, `verbrauch_nach_temperatur` and the range estimate are unchanged. Suggested by @deepblue120 in #121 (the card part, "14 trips · 212 km" under each bar, goes into the Glow card in glow-dashboard).

## [1.0.0] - 2026-12-10

First stable release. From 1.0 on, the services and their parameters, the unique IDs and documented attributes of the sensors, the config-flow and options keys, and the WebSocket commands `ev_assistant/*` (with the `api_version` of the panel configuration) only change in a breaking way with the next major version, and every such change is announced here (see the README, section "Status & Known Limitations"). No functional changes compared to 0.99.94.

### Changed

- README: the status section describes the stability promise of 1.x instead of the 0.x notice.

## [0.99.94] - 2026-12-06

### Fixed

- **The lists of open charges and trips no longer go into the recorder.** The attributes `offene_fahrten` (sensor "Fahrt ausstehend", binary sensor "Fahrt Erfassung offen") and `offene_ladungen` (sensor "Fremdladung ausstehend", binary sensor "Fremdladung offen") hold every unconfirmed entry; without automatic confirmation the list grows until it exceeds the 16 KB limit of recorder attributes, after which the recorder drops the whole record and logs a warning on every change (observed 2026-12-06: about 7,000 warnings on two test entries). They are now excluded from the recorder (`_unrecorded_attributes`); the live state and the panel still see the full list, only the history does not keep it.
- **`home_sessions` counted a charging session several times.** evcc's `sessionEnergy` and `sessionPrice` are cumulative over the whole session (it ends only when the car is unplugged), but an entry was written every time the charging power dropped below the threshold, so a session with several pauses (soft charging near the threshold, evcc pauses) stood in the list with growing intermediate values. That inflated the total cost (`kosten_gesamt`), the solar share and the kWh sum of home charging (observed 2026-12-06: 308 entries, 1,443 kWh and 286.58 EUR for 67 real sessions and 432 kWh in the counter; the energy balance and the counter were not affected, they come from evcc's own session log). A new entry now replaces the previous one while the evcc session is still open (car still plugged in, the charging segment continues where the previous entry stopped - evcc's `sessionEnergy` at its start equals the previous value, whereas a new evcc session starts near 0 - kWh and cost not lower, at most 12 hours apart; without that information nothing is replaced, a duplicate is better than a lost entry). **The existing list is cleaned once** (when evcc's session log has been read successfully): entries whose time falls into the window of the same evcc session are reduced to the latest one, entries without a matching evcc session stay untouched; the event log gets `home_sessions_bereinigt` with the counts and sums before and after, and the old list is kept in `home_sessions_vor_bereinigung` (can be removed from the storage once the result has been checked).

## [0.99.93] - 2026-11-28

### Fixed

- **In the evening the soft recharge no longer jumps to `now` (full power) when the next departure is only tomorrow.** The 2-hour limit of the daytime protection ("the car may still be needed today", `sofort_zu_langsam`) also applied after sunset: on 2026-11-28 at 20:01 (SoC 18 %, departure the next day 09:21, 13 h away) the missing 6.5 kWh up to the buffer could not be charged at minimum power within 2 h, so the car charged at 10 kW. In the evening (sun below the horizon and not before 12:00, without a sun state from 18:00 - the same rule as for tomorrow's need) the time until the next departure now counts (at most 8 hours), exactly like after midnight with a departure today. The car charges softly (`minpv`, `sofort_sanft`) as long as the minimum power reaches the need in time, only if not it stays at `now`. A "now" that the daytime protection already held is re-evaluated once when the evening horizon applies (the hold now remembers which horizon it was set under: new key `lang` inside the persisted `evcc_now_halt`; a hold from an older version has none and is re-evaluated once). During the day (sun up) nothing changes.

## [0.99.92] - 2026-11-24

### Changed

- **Glow card updated from v4.0.9 to v4.0.11** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.9...v4.0.11)).

## [0.99.91] - 2026-11-18

### Changed

- **The option "Home consumption includes the wallbox" now sits directly under the home consumption field** (it was at the end of the step), is labelled "The home consumption meter includes the car (wallbox energy is subtracted)", and the home consumption field is now titled "Home consumption (excluding battery charging)" instead of "excluding vehicle/battery", since the car is included or not depending on that option.

## [0.99.90] - 2026-11-18

### Added

- **New option "Home consumption includes the wallbox" (off by default, in the evcc & wallbox step and the home charging step).** Tick it if your home consumption meter measures the total consumption including the car: the wallbox energy (wallbox energy meter) is then subtracted, both from the daily reading of the house profile and from the live tick of the solar share estimate for home charging. Do not tick it if the meter only measures grid import or already excludes the car. Without a wallbox energy reading nothing is booked into the house profile. Existing setups are unchanged.

### Changed

- **Glow card updated from v4.0.8 to v4.0.9** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.8...v4.0.9)). The vacation calendar in the settings now also shows the events of the vacation calendar (display only, hatched, with the time on partial days) and asks again each time the settings are opened.

## [0.99.89] - 2026-11-18

### Added

- **Vacation days are visible without the card: the `evcc_mode_control` sensor now has the attributes `urlaub_zeitraeume` (the days set by hand) and `urlaub_kalender_termine` (the events read from the vacation calendar, with `start`, `ende`, `von`, `bis`), next to `urlaub_aktiv`.** You can see them under Developer tools → States, for example to check that the calendar is read and when an event starts, before the card shows them. Only today's and future entries (back to yesterday), at most 10 each, so the attribute set stays small. No new entity, no new setting.

### Changed

- **The range now comes from the live SoC and the kilometres driven, not from the trip log, and the temperature works smoothly instead of in hard bands.** Until now the estimated range and every km value of the charge control (minimum, target, rest of today, buffer, the km charge plan) used the consumption from the trip log: the temperature band of the trip log, otherwise the last 30 days of trips. Many short trips (heating, SoC rounded to whole percent) pushed that average up (for a van in the cold bands about 33 kWh/100 km, while the long trips needed 20), and at a band limit (for example 10.0 °C) the range jumped by half. Now EV Assistant keeps a daily log from the live SoC counter (`vehicle_discharge_kwh_total`) and the odometer (new stored keys `range_snap`, `range_tage`, `range_temp_acc`; it fills up from the first midnight after the update). The consumption is the energy per kilometre of the last 60 days, weighted by recency (half-life 30 days) and by how close each day's mean outside temperature is to the current one (a smooth bell curve of 4 °C instead of the bands 0/10/20 °C), so there is no step at a band limit. Only days with at least 15 km count, so days with only short trips do not drag the figure up; days with an implausible consumption (outside 8 to 40 kWh/100 km) are ignored. Without outside temperature, or while there is no day near the current temperature, only the recency counts. Until at least 80 km of such days are logged, the lifetime average from the energy balance (charged kWh divided by km driven since setup) applies. The trip log no longer enters the range or the km conversion; it is still used for the trip log itself and its statistics (`verbrauch_nach_temperatur` and the temperature band stay on the sensor as trip log statistics).
- The sensor `range_estimate` shows where the consumption comes from: `verbrauch_quelle` (`live_soc` or `lebenszeit`) and, for `live_soc`, `live_soc_tage` (the number of days used).
- The km values of the charge control use the same consumption and therefore change with it: a km buffer or a km target converts to a different number of kWh than before (for example 20 km at 26 instead of 33 kWh/100 km is 5.2 instead of 6.6 kWh). The kWh targets themselves still come from the live SoC profiles.

## [0.99.88] - 2026-11-17

### Added

- **Vacation calendar as a source (`urlaub_kalender_entity`).** A new optional setting in the evcc & wallbox step takes a `calendar` entity (for example `calendar.familien_urlaub`). Every event counts as vacation **from its start time to its end**, not as whole days: trips and consumption inside that time window are left out of the weekday usage profiles (live SoC, trip log, house, plug window) and the automatic evcc control pauses, while everything before the start counts as usual. A half working day before leaving, or the drive to work and back, still counts; the drive to the airport after the start does not. All-day events cover whole days (the end date is exclusive, as in Home Assistant). It works in addition to the vacation switch (`urlaub_entity`) and the days set in the panel.
- The calendar is read at start (after a short delay) and every 30 minutes with `calendar.get_events` (35 days back to 400 days ahead). Every read replaces the stored time windows, so deleted or changed events follow. If the calendar cannot be read, the last state is kept and one entry is written to the event log (and one when it can be read again).
- Profiles that keep a whole day as a single sum cannot tell the time of day: the house profile and the empty day entries of the vehicle profile treat a day as vacation if the events cover at least half of it (12 hours). A day that is only partly covered, like the start day at 14:00, therefore stays in the house profile if the vacation starts after noon.
- The WebSocket command `ev_assistant/urlaub` also returns `kalender_konfiguriert` and `kalender_termine` (read-only): for every event `start` and `ende` (local time, ISO) and `von`/`bis` (the local days it touches, both included; an event that ends exactly at midnight ends on the day before), so a calendar in the card can show upcoming events next to the days set by hand.
- Not changed: events do not remove past days retroactively (the time window applies when a booking is made); use the Vacation calendar in the panel or `urlaub_seit` for that. No existing service, entity or config key changes; without the new setting nothing changes. New stored keys `urlaub_kalender_intervalle` and `urlaub_kalender_fehler`.

## [0.99.87] - 2026-11-17

### Added

- **Take back a vacation that was applied to past days (`ev_assistant.urlaub_rueckgaengig`).** The service `urlaub_seit` ("Backdate…" in the card) and setting vacation days in the calendar remove whole days from the live-SoC and house profile windows and mark them in the plug profile. That could not be undone, and the card only says "Vacation backdated" without showing which days (seen 2026-11-17: today's day with 19.0 kWh was removed by accident and would never have been booked). Now EV Assistant remembers what the last application removed or marked and the new service puts it back: removed day values return (added to what was booked for that day since), the "decided" marks and the vacation marks in the plug profile disappear, and a calendar range that caused it is removed again. After every backdated application a notification lists the affected days and kWh and names the service. Only the last application can be taken back. New stored key `urlaub_rueckgaengig`; no existing service, entity or config key changes.

### Fixed

- **Special trips of today no longer count as "used today".** Marking a trip as a special trip (`sonderfahrt`) only deducted it from the day value of the live-SoC profile, but the live counter behind "Rest heute" (used today) still contained it, so after a marked 69 km trip the rest of today looked used up. For trips of today the day baseline of that counter now moves by the trip's consumption, so "used today" is measured from the live SoC without the special trip; taking the mark back reverses it. Trips already marked before this fix: set the mark off and on again.

## [0.99.86] - 2026-11-17

### Changed

- **Glow card updated from v4.0.7 to v4.0.8** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.7...v4.0.8)).
- New in the card: a **"Sonderfahrt" switch** in the edit-trip dialog (shown only if ev_assistant offers the `sonderfahrt` service; it is called after `edit_trip` when the switch changed) with a badge in the trip log, and a **vacation calendar** under "Urlaub" in the settings (month view, tap a start and an end day, list of the set periods with a remove button; shown only if `set_urlaub_zeitraum` exists, reads `ev_assistant/urlaub`). They use the services of 0.99.84 and 0.99.85 and stay hidden on older versions. Removing days up to today warns that already removed consumption values do not come back.

## [0.99.85] - 2026-11-17

### Added

- **Vacation calendar, backend: set vacation days and ranges (`ev_assistant.set_urlaub_zeitraum`, WebSocket `ev_assistant/urlaub`).** Until now vacation was only a switch (`urlaub_entity`) that was read at the moment of booking, so there was no list of vacation days and nothing to look at afterwards. EV Assistant now stores vacation days itself as ranges. The new service sets (`aktiv` on, the default) or removes (`aktiv` off) a single day (`von` only) or a range (`von` to `bis`, both included), also for future days. Set days count exactly like the switch: the weekday profiles (live SoC, house, trip log, plug window) leave them out and the automatic evcc control pauses. The switch, if configured, still works in addition to the calendar. The WebSocket command `ev_assistant/urlaub` returns the stored ranges (`zeitraeume`, each `von`/`bis` as ISO date), `schalter_konfiguriert`, `schalter_aktiv` and `aktiv_heute`, for a calendar in the card. Ranges that overlap or touch are merged, removing a day from the middle of a range splits it.
- When a range is set, the days up to today are removed from the live-SoC and house profile windows and marked as vacation in the plug profile, like `urlaub_seit` but for exactly those days. Removing a range later does not restore the removed values. The profile books for a day are checked against the calendar for the day itself (the day of the observation or the trip, the finished day at the nightly rollover), not against today.
- The card has no calendar yet (it is a request to glow-dashboard); until then set days from Developer tools → Actions. No existing service, entity or config key changes. New stored key `urlaub_zeitraeume`.

## [0.99.84] - 2026-11-17

### Added

- **Mark a single trip as a special trip (`ev_assistant.sonderfahrt`).** A trip you would not normally make on that weekday (for example 69 km on a Tuesday) no longer distorts the weekday profile, and the rest of that day stays in. The new service takes the trip's `erfasst_ts` and `aktiv` (default on; off takes the mark back). A marked trip is left out of the trip-log profile and the departure times like a holiday trip, and its consumption is deducted from that day's value of the live-SoC profile (the one the charge control uses). Until now only the whole day could be dropped (`urlaub_seit`). Limits: the deducted amount is the consumption recorded in the trip log, so it is an approximation of what the live-SoC profile booked. If the trip's consumption is not yet fully in the day's value, the remainder is deducted from the next booking of that day. The service is idempotent; marking a trip again or taking the mark back restores the values. The card has no button for it yet, call the service from Developer tools → Actions. New field `sonderfahrt` (and `sonderfahrt_abzug_kwh`) on the trip record; no existing behaviour, service or config key changes.

## [0.99.83] - 2026-11-15

### Fixed

- **Automatic charge control: tomorrow's need only counts in the evening.** Until now the target (`min_kwh`/`target_kwh`) was "rest of today + tomorrow + buffer" all day, so right after midnight the car already charged from the grid for the next day (e.g. Sunday 00:43 for Monday). The need of tomorrow now only counts in the evening: sun below the horizon and not before 12:00 (without a known sun state: from 18:00). Before that, only the rest of today plus the buffer counts. At midnight the need stays continuous: the rest of the new day replaces "tomorrow" of the evening before. New helper `engine.tomorrow_need_due()`.

## [0.99.82] - 2026-11-13

### Changed

- **Glow card updated from v4.0.5 to v4.0.7** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.5...v4.0.7)).

## [0.99.81] - 2026-11-13

### Fixed

- **Soft recharge: "now" is no longer held after its deadline has passed.** The hold against flapping keeps `now` once it was chosen because of the departure deadline ("frist"), until the available energy reaches the need. It did not check whether that deadline still applied. If the vehicle was not plugged in, nothing was charged, so after the departure the hold kept `now` (shown as "Schnell", "Lädt jetzt mit voller Leistung") although the next departure was almost a day away: the vehicle would have charged at full power from the grid as soon as it was plugged in (seen 2026-11-13: deadline 07:34 passed, next one Saturday 09:15, car at 14 %, never plugged in). The hold now remembers the deadline it was set for (`evcc_now_halt.frist`) and ends when that departure is over or the deadline moves to another day; then the charge control calculates again and sets `now` again only under real deadline pressure. A hold stored by an older version has no deadline and is re-evaluated once. The hold for "sofort_zu_langsam" is unchanged. Not a new interface: one more key inside the persisted `evcc_now_halt`.

## [0.99.80] - 2026-11-12

### Changed

- **Trip log: the start location suggestion is now the end location of the last recorded trip** (#95, idea from ksFPV). At the start of a trip the integration used to freeze the current person zone, which is already wrong when the location or vehicle report arrives late. A vehicle normally starts where it was parked last, so the suggestion is now the end location of the chronologically last trip: a confirmed trip (its end location, also if you corrected it) or a still open one (its end-location suggestion, only if it is the more recent one; on equal time the confirmed trip wins). If the last trip has no end location, or there is no trip yet, it falls back to the person zone as before (no look-back to an older trip, its end would be stale). The start location stays editable, existing trips are unchanged, there is no new option. The separate trip archive is not consulted: the last trip is practically always in the current list. If a trip was not recorded or an end location is wrong, the suggestion can be wrong too, it stays a suggestion.

## [0.99.79] - 2026-11-12

### Fixed

- **"Charge before PV" recommendation now uses the PV that is left for the car** (e.g. "Laden kann warten" / "Laden empfehlenswert" on the Profile & analysis page). It compared the battery plus the **raw** PV forecast for the whole house with tomorrow's need, so it could say "charging can wait" while the charge control correctly charged: with 19.4 kWh forecast, 26.0 kWh expected house consumption and 13.0 of 20.1 kWh needed in the battery, the card showed "PV for the car: 0 km" next to "Akku plus PV-Prognose decken den Bedarf". The recommendation now subtracts tomorrow's house consumption from the forecast (house usage profile, same calculation as the charge control, never below 0). Without a house usage profile, or without a value for tomorrow's weekday, it stays with the raw forecast as before. The binary sensor `charge_before_pv_recommended` gets the additional attribute `pv_fuer_auto_morgen_kwh`; `pv_prognose_morgen_kwh` (raw forecast) is unchanged. In such cases the recommendation can now flip from "can wait" to "charging recommended".

## [0.99.78] - 2026-11-07

### Added

- **Pre-conditioning: optional entities for the Glow card** (#92, wish from deepblue120). If your vehicle integration offers pre-conditioning (e.g. the command status plus a "start" and a "stop" button, as for the Citroën ë-C3 via Stellantis), you can enter them in step 7 (trip log) of the setup/options flow: **Pre-conditioning status** (`precondition_status_entity`, sensor, binary sensor or climate) and the two buttons **start** and **stop** (`precondition_start_entity`, `precondition_stop_entity`, only `button` entities). EV Assistant itself does not trigger anything and reads nothing from them: the three entity IDs only go into the panel configuration (`entities`, like the other source entities), so a Glow card that supports it can show the status and the buttons and press them through Home Assistant. Without these fields nothing changes and the card keeps the section hidden (like leasing without a contract). Additive: no change to existing keys, services or `api_version` (still 1); the new keys are in the [stable interfaces](docs/stable-interfaces.md) list. The card part follows in a Glow release.

### Changed

- **Glow card updated from v4.0.4 to v4.0.5** ([glow-dashboard#54](https://github.com/deepblue120/glow-dashboard/issues/54), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.4...v4.0.5)): on the "Your week" tile, a weekday with inconsistent departure times (the "?") now shows the earliest measured departure (`frueh_roh`) instead of only the question mark. The data was already on the sensor, no integration change.

## [0.99.77] - 2026-11-05

### Added

- **Stable interfaces page** (`docs/stable-interfaces.md`, `docs/stable-interfaces.de.md`): the services (with fields), entity keys, config-flow keys, WebSocket commands and the panel configuration with its `api_version`, which are meant to stay stable within 1.x. The page is generated from the code by `.github/scripts/gen_interfaces.py`; `tests/test_stable_interfaces.py` (also part of the "Engine tests" CI job) fails when code and page differ, so a changed interface always shows up in a diff. The test helpers `simulate_event` and `simulate_trip` are marked as not part of the promise.
- **Safety net for restructuring the coordinator** (tests only, no behavior change): `tests/ha/test_data_contract.py` pins the persisted data (every key and default of `_empty_data()` in `tests/ha/data_contract/empty_data.json`, the store names and version), checks that loading and saving never loses a key (also an unknown one from a newer version), and fixes the format of the backup export/restore and of the trip-log CSV export and import. A renamed or removed key fails the test with a hint that existing user data would be lost and a migration is needed.

### Changed

- **Glow card updated from v4.0.3 to v4.0.4** ([glow-dashboard#52](https://github.com/deepblue120/glow-dashboard/issues/52), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.3...v4.0.4)): three displays from the removed classic panel are back in the card. The charge control shows the target and the minimum / target / rest of today / PV for the car in km (only with a known consumption, otherwise % or kWh); the gentle top-up shows its state and reason with the local times; the typical morning departure of a weekday shows a hint when earlier measurements were dropped as outliers. The data was already on the sensors, no integration change. Synchronized by hand instead of the automatic sync PR, because that one would have raised the version and created a release before 1.0.
- **Internal: notifications moved out of `coordinator.py`** into `notifications.py` (class `Notifications`): the push and persistent notifications for external charges, trips, SoC thresholds and Tankerkönig (10 methods, about 160 lines). Third step of splitting the coordinator before 1.0 (#12). **No behavior change:** the coordinator keeps all these methods with the same names and signatures and passes the calls through (checked mechanically by `tests/ha/test_split_delegates.py`); the state stays in the coordinator, and the other moved classes keep sending their reminders through the same coordinator methods.
- **Internal: maintenance plan, charging cards and leasing moved out of `coordinator.py`** into `maintenance.py` (`Maintenance`), `charge_cards.py` (`ChargeCards`) and `leasing.py` (`Leasing`): about 580 lines in 22 methods (add/edit/delete/mark done, due dates and reminders, the four maintenance data migrations, price tiers, accrued costs, leasing key figures and threshold notices). Second step of splitting the coordinator before 1.0 (#12). **No behavior change:** the coordinator keeps all these methods with the same names and signatures and passes the calls through (checked mechanically by `tests/ha/test_split_delegates.py` for every moved method, 22 plus the five of the first step); the state stays in the coordinator. The moved code is identical apart from `self.` becoming `host.` (checked on the syntax trees for all 22 methods). The three module-level constants only used by that code moved with it.
- **Internal: import, export and backup moved out of `coordinator.py`** into `data_transfer.py` (class `DataTransfer`): the trip-log import and CSV export, the event-log export and the backup export/restore (about 260 lines). First step of splitting the coordinator before 1.0 (#12). **No behavior change:** the coordinator keeps its methods (`async_import_fahrtenbuch`, `async_export_fahrtenbuch`, `async_export_event_log`, `async_export_backup`, `async_restore_backup`) and passes the calls through, so services, panel and tests see the same interface; the state stays in the coordinator. The moved code is unchanged apart from `self.` becoming `host.` (checked automatically on the syntax trees). The format of the backup and the CSV is pinned by `tests/ha/test_data_contract.py`.
- **No more silent `except Exception: pass`.** 14 places swallowed every error around `persistent_notification.create/.dismiss` (charge, trip, maintenance, leasing, charge-plan notices, export confirmations) without a trace; they now go through one helper (`_persistent_notification()`): a missing service is a debug line, every other error is a warning in the log, and the action itself (confirming a charge, exporting, ...) still never fails because of it. The same for two listener unsubscribes (debug line) and the panel removal. The panel-registration warning carries the traceback when debug logging is on, and the cache-key lookup only catches `OSError`. `tests/test_no_silent_except.py` fails when a broad handler with only `pass` comes back.

### Removed

- **Service `ev_assistant.set_usage_profile_buffer_pct` is removed.** Since 0.99.52 the percentage buffer is only a fallback for an unknown consumption, the buffer is set in km (`set_usage_profile_buffer_km`, the Glow card uses it), and since the classic panel went away (0.99.76) no interface called the percentage service any more. Automations or scripts that call it must drop the call (use `set_usage_profile_buffer_km`). The stored percentage value stays valid as the fallback; its runtime override is discarded when the data is loaded.
- The services `simulate_event`, `simulate_trip` (test helpers) and `rebuild_departure_profile` (maintenance) stay.

## [0.99.76] - 2026-11-04

### Removed

- **The classic panel is gone: the Glow card is now the only panel** (phase 5 of #12). `frontend/ev-assistant-panel.js` (7,400 lines) is deleted. The sidebar entry "EV Assistant" shows the Glow card from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard) under the unchanged URL path `/ev-assistant` (bookmarks and dashboard links keep working). The former second entry "EV Assistant (klassisch)" and the old path `/ev-assistant-glow` disappear.
- **Services `ev_assistant.set_panel_layout` and `ev_assistant.set_hidden_tabs` are removed** (they only configured the classic panel: card layout and hidden tabs). Automations or scripts that call them must drop those calls. Stored values are discarded when the data is loaded; the attributes `panel_layout` and `hidden_tabs` of the "count" sensor are gone (`lade_modus` stays).

### Changed

- The panel module now also busts the browser cache when only the Glow card file changes (a sync pull request replaces `mg-car-dashboard.js` without touching the wrapper); before, a card update could keep showing the old card until the browser cache expired.
- `check_release.py --zip` no longer requires the classic panel, only the wrapper, the Glow card and `GLOW_VERSION`.

### Honest limits

- The Glow card does not show everything the classic panel did: the outlier details of the typical morning departure (`frueh_roh`, `n_ausreisser_frueh`, `n_ausreisser`), the range-in-km values of the charge control (`min_km`, `target_km`, `rest_heute_km`, `pv_fuer_auto_km`, `usable_kwh`) and the state of the gentle top-up (waiting for sunset). The data is still on the sensors' attributes. Missing display details are requests to the card, see #12.
- The wiki pages "Panel Tour" and "Panel Customization Guide" describe the removed classic panel and are outdated.

## [0.99.75] - 2026-11-04

### Fixed

- **Glow panel: on the iPhone (Companion app) the top of the page, including the tab bar, sat under the status bar (clock, battery, camera) and could not be tapped.** The Glow card tried to measure the status-bar height itself; three card updates (v4.0.1 to v4.0.3) did not fix it in the iOS app. The Glow panel is now registered without `handle_safe_area`, so Home Assistant adds the safe-area padding (`--safe-area-inset-top`/`-bottom`) around the panel itself, the same way it does for any other custom panel. The classic panel is unchanged: it still opts out and handles the notch itself.

## [0.99.74] - 2026-11-04

### Changed

- **Glow card updated from v4.0.2 to v4.0.3** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.2...v4.0.3)).

## [0.99.73] - 2026-11-04

### Changed

- **Glow card updated from v4.0.1 to v4.0.2** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.1...v4.0.2)).

## [0.99.72] - 2026-11-04

### Changed

- **Glow card updated from v4.0.0 to v4.0.1** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v4.0.0...v4.0.1)).

## [0.99.71] - 2026-11-02

### Changed

- **Glow card updated from v3.5.34 to v4.0.0** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v3.5.34...v4.0.0)).

## [0.99.70] - 2026-10-31

### Changed

- **Glow card updated from v3.5.33 to v3.5.34** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v3.5.33...v3.5.34)).

## [0.99.69] - 2026-10-28

### Changed

- **Glow card updated from v3.5.32 to v3.5.33** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v3.5.32...v3.5.33)).

## [0.99.68] - 2026-10-25

### Changed

- **Glow card updated from v3.5.30 to v3.5.32** (automatic sync from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard), [changes](https://github.com/deepblue120/glow-dashboard/compare/v3.5.30...v3.5.32)).

## [0.99.67] - 2026-10-24

### Changed

- **The Glow panel is now the main panel.** The sidebar entry of the Glow card is now called **"EV Assistant"** (icon `mdi:ev-station`) and, as Home Assistant sorts the panels by title, stands first. The classic panel is called **"EV Assistant (klassisch)"** (icon `mdi:car-electric-outline`) and shows a note that it will be removed in a later release. The URL paths do not change (`/ev-assistant` stays the classic panel, `/ev-assistant-glow` the Glow panel), so bookmarks and dashboard links keep working. Nothing is removed yet; the classic panel is planned to go away in a later release (weskona/ev_assistant#12, phase 5) once the Glow panel has proven itself as the default.
- The Glow panel covers what the classic panel does: charges, trips, charging cards, maintenance, leasing, vacation, backup, event log, trip log import/export, and the interface is available in English. Only the layout options of the classic panel (`set_panel_layout`, `set_hidden_tabs`) have no counterpart.

### Honest limits

- The sidebar order is the default order by title; anyone who rearranged the sidebar keeps their own order. A user who had pinned the old entry sees the new name there.
- The services `set_panel_layout` and `set_hidden_tabs` only affect the classic panel and will be removed together with it.

## [0.99.66] - 2026-10-23

### Changed

- **The soft recharge first charges with `minpv` and only switches to `now` towards the end.** Until now the deadline check used the *minimum* power (1.38 kW with one phase, `minpv` always charges single-phase) as its yardstick and switched to `now` as soon as `minpv` alone could not reach the need by the deadline, e.g. 9.3 kWh missing and 5.9 hours left meant full power (11 kW) right away (Issue #65). Now the yardstick is the power of `now` (maximum current x phases of the charge point, reduced by 15 % for ramp-up and phase switching): `minpv` keeps charging, the shortfall shrinks, and only when even `now` would barely make it before the deadline (plus the 0.5 h reserve) does the control switch to `now` (`frist`). The `now` that follows is then short. Example: 10 kWh missing, 7 h left, 11 kW wallbox: `minpv` until about 04:20, then `now` for about an hour.
- Unchanged: the "sofort" part (today's need within 2 h, or up to 8 h until a departure that is still ahead today) keeps its yardstick; the hold time (`now` because of `frist` stays until the need is reached); without a known maximum power of the charge point (no `effectiveMaxCurrent` from evcc) everything works as before.

### Fixed

- **The need jumped at 00:05 every night (and caused two mode changes in a few minutes).** The "used so far today" baselines of the house and of the vehicle (live SoC) were only rolled over at 00:05, the other period baselines already at 00:00:03. Until 00:05 the consumption of yesterday counted as "used today": the remaining need of the day looked too low and the PV credit too high (e.g. need 20.2 kWh at 00:04 and 27.2 kWh at 00:05, house remaining 5.1 kWh instead of 26.2 kWh), the control said `nicht_noetig`, and at 00:05 it switched to `sofort_sanft`/`frist` (Issue #65). Both rollovers now also run at 00:00:03 (they need no statistics; the run at 00:05 changes nothing), and a baseline that still belongs to yesterday counts as "nothing used yet today".
- **The consumption average flapped around a temperature band limit.** With an outside temperature hovering around 10 °C at night the average consumption switched between two bands (29.9 and 20.3 kWh/100 km), and with it the usage buffer (8.96 and 6.08 kWh), the need (by about 2.9 kWh) and the mode, minute by minute. The temperature band now has a hysteresis of 1 °C (`TEMP_BUCKET_HYSTERESIS_C`): near a limit the band chosen last stays.

### Honest limits

- The late `now` relies on the estimated power of `now`. If the car or the charge point charges slower than maximum current x phases (a single-phase onboard charger, a house limit), `now` starts too late and the need may not be reached by the deadline. The 15 % reduction and the 0.5 h reserve are a margin, not a guarantee; the need (`min`) itself already contains the usage buffer.

## [0.99.65] - 2026-10-22

### Changed

- **Glow card updated from v3.5.29 to v3.5.30** (from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard)): new window "Autarkie" with the savings of home charging (glow-dashboard#41).
- **The Glow card sync now also creates the release.** The pull request of the `Sync Glow card` workflow raises the patch version in the manifest and adds a `## [X.Y.Z]` section to both `CHANGELOG.md` files, so merging it creates the release automatically (`auto-tag.yml`). Before, a merged Glow update stayed unreleased until a manual version bump (0.99.64 was released without the Glow card of v3.5.30). The bump only happens if the current version is already tagged; the changelog text is just the card version and can be completed in the pull request before merging.

## [0.99.64] - 2026-10-21

### Changed

- **The weekly full charge now charges through to 100 %.** Until now the full charge counted as done at 98 % (`VOLLLADUNG_SOC_THRESHOLD`, held for 2 minutes), the weekly counter restarted, the target fell back to the daily target and the charge ended at about 98 %. Now, when the full charge was due, the car keeps charging up to 100 % after the 98 % are reached: the weekly counter still restarts at 98 %, but the target stays at 100 % (and the mode as before: `minpv` if the full charge was forced, otherwise `pv` with the raised target). The follow-up ends at SoC 99.5 % or more, after 90 minutes (some cars stop at 99 %) or when the car is unplugged. It only starts if the full charge was due when 98 % were reached, so a manual charge to 98 % does not trigger it. Attributes of the evcc mode control sensor: `balancing_nachlauf` (follow-up active), `balancing_aktiv` and `balancing_erzwungen` include it. The event log has `vollladung_nachlauf` (start) and `vollladung_nachlauf_ende`.

### Honest limits

- The 98 % threshold and the 2-minute confirmation stay (many vehicles never report exactly 100 %); only the charging continues. A car that stops at 99 % holds the target at 100 % for up to 90 minutes without drawing power.
- The follow-up state is kept across restarts, but after a restart in the middle of the full charge it only starts if the full charge was due within the 15 minutes before 98 % were reached.

## [0.99.63] - 2026-10-21

### Fixed

- **Soft recharge delivered no energy when the maximum target SoC was below the car's SoC (Issue #65).** In the soft recharge (`minpv`, `nachladen_sanft` / `sofort_sanft`) evcc's minimum SoC is 0 and the need is reached through the charge target (`limitSoc`). That target was capped at "maximum target SoC for automatic charging", e.g. 20 %, while the car already stood at 24 %: evcc had nothing to charge, `minpv` delivered no energy for hours, and when the deadline check finally ran out of time the control escalated to `now` with the minimum SoC (56 %) and full power. In the soft recharge the charge target now never falls below the minimum need (the cap still applies to the comfort target and the surplus target raise, and to `pv` and `now` as before). With a maximum of 80 % or any value above the need nothing changes.

### Honest limits

- A maximum target SoC far below the daily need is contradictory (the need wants 56 %, the cap 20 %). The soft recharge now follows the need; if you want the car never above the cap, switch the soft recharge off or raise the need's inputs (usage buffer).
- At midnight the PV forecast of the new day can briefly lower the need (observed in #65: `min` 15.99 kWh at 23:59, 5.68 kWh at 00:00, 23.8 kWh at 00:05), which causes two mode changes within minutes. This is not changed here.
- The cause was derived from the numbers in the event log of #65 (target 20 % written in every step, usable capacity about 41 kWh, SoC about 24 %) and reproduced with a test; the actual configuration value was not seen.

## [0.99.62] - 2026-10-20

### Fixed

- **After midnight the soft recharge jumped to `now` and charged at full power (e.g. 11 kW) instead of softly.** At 0:00 the remaining need of the day (`rest_heute`) starts again with the full weekday average, so the car suddenly lacked "today's need plus buffer" and the check only allowed 2 hours for it at minimum power (`sofort_zu_langsam`). The next departure was still hours away (e.g. 07:30). If the next departure is still ahead **today**, the time until then (at most 8 hours) is now used instead of the 2 hours; the car charges softly (`minpv`, `sofort_sanft`) as long as the minimum power reaches the need in time. Only if it does not, it stays at `now`. During the day (next departure only tomorrow) nothing changes: the car may still be needed today, so the short horizon stays.
- **A rare, inconsistent second departure could set a hard deadline (since 0.99.61).** The 2nd and 3rd departure of a weekday are only used for the deadline when their statistics are `ok`, and with the earliest non-outlier time instead of the earliest value including outliers. Before, a single errand at 12:10 on a weekday with scattered second trips made "now" a deadline in 10 minutes and the control switched to `now`. The first departure keeps the cautious earliest value.

### Honest limits

- The unknown number of phases is still assumed as 1 phase for the minimum power (lowest assumption), so the "can it be done softly" estimate stays pessimistic on a wallbox with automatic phase switching. Setting the phases in evcc makes it accurate.
- The cause after midnight was derived from the code and reproduced with a test, not observed on a real system.

## [0.99.61] - 2026-10-20

### Added

- **Departure time for every usage pattern (soft recharge deadline).** Until now only the first departure between 04:00 and 12:00 was measured, so midday, late and night shifts always stayed on the 06:00 fallback. The deadline is now determined in this order:
  1. **Entity or calendar (new, optional, `evcc_departure_entity`):** an `input_datetime`, a timestamp sensor, a calendar (start of the next event) or the phone's "next alarm". A time within the next 36 hours is used as the deadline and takes precedence. Good for shift work.
  2. **Statistics of the weekday:** the whole day is measured now (04-12 before). All confirmed departures of a day are stored (up to 6) and the 1st, 2nd and 3rd departure of each weekday get their own statistics. The deadline is the next departure from now on, so a second trip the same day (home at noon, leaving at 12:30) is taken into account. The earliest valid value of a departure counts, so an additional late departure never makes the deadline later.
  3. **Fallback time per weekday (new options `evcc_departure_fallback_mon` ... `_sun`):** an empty field uses the general fallback time (default 06:00).
  4. **No deadline (new option `evcc_departure_fallback_enabled`, off):** without statistics and without an entity there is no deadline and thus no time pressure; only the PV surplus decides (irregular departures, second car).
- **Service `rebuild_departure_profile`: recalculate departures retroactively.** The recorder only keeps a few days, but the trip log holds months. The service takes every trip that starts at the home place (zone `home`, optional field `home_ort` for another name) and books its start time as a departure in the plug profile; a trip starts a few minutes after unplugging (checked against the wallbox: within 2 minutes). Skipped are days that already have a measured departure, today, vacation days and trips that were recorded late (more than 30 minutes after the end, e.g. after an odometer outage, their start time is unreliable). Departures less than 45 minutes apart count as one. Days booked this way are marked `quelle: fahrtenbuch`, have no plug duration (they are ignored in the average plug duration) and are rewritten on every run; the service can be run as often as you like and returns the number of booked days. The event log gets `abfahrtsprofil_nachgerechnet`.
- `frist_quelle` of the evcc mode control sensor now shows `entitaet`, `profil`, `fallback` or `keine`; every change is written to the event log as `abfahrt_frist_quelle_geaendert`. Every confirmed departure after the first is logged as `steck_abfahrt` with its number. The sensor "Typische Morgen-Abfahrt" shows the 2nd and 3rd departure per weekday under `folge`.

### Fixed

- A departure shortly before midnight that was only confirmed after midnight was dropped. It is now booked on the day it happened.

### Honest limits

- The statistics need about 4 valid measurements per weekday (and per departure number) before they are used; until then the fallback time applies. Existing data only contains first departures between 04:00 and 12:00 and is kept; later departures are collected from now on, or can be filled from the trip log with the service `rebuild_departure_profile`.
- With changing shifts (early/late week) a weekday is "uneinheitlich"; the earliest value is used as deadline, which is cautious. For exact times use the entity or calendar option.
- The 2nd/3rd departure statistics assume a similar number of trips per day; with 2 trips on one day and 3 on another the numbering is blurred (also flagged "uneinheitlich").
- The sensor name "Typische Morgen-Abfahrt" is unchanged although it covers the whole day now. It still shows the typical first departure of tomorrow.
- Only the Glow card is translated; the classic panel stays German.

## [0.99.60] - 2026-10-20

### Changed

- **Glow card updated from v3.5.27 to v3.5.29** (from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard)):
  - **English interface.** The card reads the language from Home Assistant (`hass.locale.language` / `hass.language`): `en…` shows English, everything else German, so nothing changes for existing users. The new card option `language: de|en` fixes it explicitly. Dates and numbers follow the language (glow-dashboard#38).
  - **Font bundled with the card.** "Outfit" is embedded; the card no longer loads it from `fonts.googleapis.com`, so there is no request to Google (IP address) and no different look without internet (glow-dashboard#39).
  - Select lists are uniform and date fields only open the calendar (v3.5.28).

### Fixed

- **The real-time override treated battery export as PV surplus.** The surplus is derived from the grid power (`-gridPower`), which also contains energy the house battery exports to the grid. With almost no PV (dusk: 38 W) and the battery discharging more than the house needed, about 700 W of export counted as "PV surplus": the override raised `pv` to `minpv` every few minutes, evcc released the wallbox, and the car charged in bursts of about 4 minutes with roughly 1.4 kW from the battery and the grid. The minimum share and the minimum solar share price cap were calculated on battery power as well. The surplus is now capped at the real PV generation (`min(surplus, PV power)`) before any of these checks, so battery export alone never raises the mode. The attribute `pv_override_mischpreis_kwh` uses the same capped value. Without a PV meter in evcc nothing changes.

### Honest limits

- The classic panel (`ev-assistant-panel.js`) is still German only; the translation covers the Glow card.
- With real PV surplus the behavior is unchanged; the change only matters when the battery exports more than the PV generates.
- The "raise the target SoC while there is surplus" rule (`ueberschuss_ziel_erweitert_aktiv`) still only requires PV power above 0 and is not capped by this change. It does not start a charge on its own in mode `pv`.

## [0.99.59] - 2026-10-19

### Added

- **Second sidebar panel "EV Assistant Glow" (stable, preview).** It embeds the Glow card from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard) (copy in `frontend/mg-car-dashboard.js`, pinned in `frontend/GLOW_VERSION`, currently v3.5.27) through the wrapper `frontend/ev-assistant-glow-panel.js`. The classic panel is unchanged and stays the default; Glow appears next to it. As planned in #12 this is step 2 for stable releases; the classic panel is only removed after the remaining gaps are closed (phase 4) and Glow has run as a second panel for a release.
- The panel configuration now carries `api_version: 1`. The Glow card compares it with the version it expects and warns on a mismatch; a test keeps both in sync (`_PANEL_API_VERSION` vs. `EVA_API_VERSION` in the card).
- Release check (`check_release.py --zip`) fails when the zip lacks one of the panel modules, the Glow card or `GLOW_VERSION`.
- CI check `glow-sync-check.yml`: the card copy must equal `deepblue120/glow-dashboard` at the tag in `GLOW_VERSION` (never edit it by hand).

### Changed

- **Glow sync moved to `main`.** `sync-glow.yml` now opens its pull requests against `main` (it no longer touches the manifest version; releases still come from a `v*` tag). The separate pre-release channel is retired: the workflows `glow-prerelease.yml` and `merge-main-into-glow.yml` and the `-glow.N` pre-releases of the branch `glow-panel` are no longer used, testers get Glow through the normal stable releases.

### Honest limits

- The Glow card does not cover everything the classic panel does yet: no "visible tabs" / "panel layout" (the services `set_hidden_tabs` / `set_panel_layout` only affect the classic panel), the outlier details of the plug profile (0.99.48/0.99.49) and the house usage profile are missing or reduced. Use the classic panel for those until phase 4 of #12 is done.
- The card loads its font from `fonts.googleapis.com`; without internet access it falls back to a system font.
- The card is third-party code that runs in the Home Assistant frontend with access to `hass`. Updates arrive as pull requests that need a manual merge.

## [0.99.58] - 2026-10-18

### Fixed

- **Fast charges with a coarsely reporting cloud SoC were not detected (Issue #56).** Since the plausibility check on the start step (0.99.25) the detector measured the time since the last 60-second *tick* instead of since the last real SoC report. A source reporting the SoC in steps (e.g. +4 to +14 pp every 3-5 minutes during DC fast charging) made every step look like a jump within at most 60 s (+5 pp = about 198 kW, +14 pp = about 554 kW, above the 150 kW limit), so it was dropped as a "sensor glitch" -- without any log entry, so neither `fremdladung_erkannt` nor `fremdladung_verworfen` appeared. Now only a real SoC report moves the time anchor; the periodic re-feed of the unchanged value no longer does (`ChargeSample.fresh`). Fine SoC sources and AC charging were not affected. The protection from the 2026-09-29 incident (SoC 79 -> 74 for 2.5 s -> back, no charge) is unchanged.

### Added

- **Event log entry `fremdladung_unplausibel` for dropped charges.** The three plausibility checks (start step, single step during a charge, overall rate of a finished session) used to drop silently. Each drop is now written to the event log with the SoC from/to, the time span and the implied kW, e.g. `Start: SoC 34->48%, 60 s, ~554 kW > 150 kW, verworfen`. The same drop is logged only once (the single-step check would otherwise repeat on every 60-second tick), and at most one entry per check every 10 minutes. The throttle lives in memory only.

### Honest limits

- Charges that were missed since 0.99.25 are not detected retroactively. They can be added manually with the service `log_charge` (start/end time, kWh, price).
- The very first step can still be dropped if the last real report of the starting value is less than about 3.7 minutes old (e.g. +14 pp = 9.2 kWh AC within under 3.7 minutes exceeds 150 kW). If the source only reports on change, that report is usually much older, so this rarely applies.

## [0.99.57] - 2026-10-17

### Added

- **Service `set_evcc_realtime_override_min_solar_share` (Issue #49).** Sets the minimum solar share of the economic cap (`evcc_realtime_override_min_solar_share`, 0 to 100 %) without the options flow, e.g. from a dashboard card. Like `set_evcc_mode_control_target_soc_max` it writes the value permanently to the config entry (short reload), so the options flow shows the same value afterwards. Without `min_solar_share` (or `null`) the option is removed: every PV surplus below the minimum charge power is then topped up with grid power. Values are clamped to 0..100; each change is logged as `evcc_min_solar_anteil_geaendert`.
- New attribute `pv_override_min_solar_share_pct` on the evcc mode control sensor: the configured percentage itself, `null` if not set (until now only the derived price ceiling `pv_override_max_mischpreis_kwh` existed). Like the other attributes it is only present while the evcc control is active.
- **Maintenance: different first interval (Issue #48).** New optional fields per maintenance point, `erst_km_intervall` and `erst_zeit_intervall_monate` (services `add_maintenance`/`edit_maintenance`, panel add/edit form): they replace the regular interval until the point has been marked done for the first time, e.g. first inspection after 12,500 km / 12 months, then every 25,000 km / 24 months. Each criterion is replaced on its own (only a first km interval: time stays regular). A new counter `erledigt_anzahl` is incremented by `mark_maintenance_done`; `edit_maintenance` can correct it (0 = first interval applies again). The result of the maintenance sensor shows `intervall_phase` (`erst`/`regulaer`) and the effective `km_intervall_wirksam`/`zeit_intervall_wirksam` (only for points with a first interval); the panel shows the effective interval and target km. A first interval is not a due criterion of its own. Points without first-interval values behave exactly as before.

### Honest limits

- The minimum solar share service is unrelated to the fixed minimum share of the surplus (15 % of the wallbox minimum power, since 0.99.55), which is not configurable.
- Maintenance: existing points are migrated to `erledigt_anzahl` 1 if they have a `last_done`, otherwise 0 -- a `last_done` that was only a start value counts as done there (correct it with `edit_maintenance`). Due dates still roll from the actual completion, so a first inspection done at 13,000 km makes the next one due at 38,000 km, not at 37,500 km. The "Inspektion" template is unchanged.

## [0.99.56] - 2026-10-17

### Changed

- **Base mode `pv`: the target SoC written to evcc is always the configured maximum target SoC.** Before, the target followed the shrinking need (e.g. 23 % → 12 % overnight in 1 % steps) and every step rewrote min SoC, target and mode (19 to 91 `pv→pv` writes per day since 3 Oct.). In `pv` evcc does not charge without surplus anyway, so a high target costs nothing and a target that falls during clouds would only stop a running charge. A higher target (balancing 100 %) still wins; `minpv`/`now` keep the profile target; "base mode" means the mode before the real-time override. Under a real-time step-up to `minpv` the high target applies at once (the grid share is only the gap to the minimum power; 0.99.55 protection applies).
- **`min_soc` is only rewritten from a change of 5 percentage points** (while mode and target are unchanged, and never for a change from or to 0). So `min_soc` can lag the current profile value by up to 4 points (about 2 kWh at 50 kWh usable).
- **Surplus target raise now holds through clouds** (in `pv` mode now moot for the written target because of the rule above; the state is still tracked, e.g. for restore after restart). Once active (unchanged activation: base mode `pv`, target below the ceiling, surplus > 0, PV power > 0, 5 minutes continuous), the raised target stays as long as the base mode is `pv` and real PV power (> 0 W) is present, even with a surplus of 0 or below. Before, the target fell back to the profile target after 5 minutes of cloud, evcc stopped if the car was above it, and re-raising took at least 5 minutes plus evcc's switch-on delay. It is lowered after 5 minutes of continuous missing PV power (or unknown), immediately at sunset (`sun.sun` below the horizon) and immediately when the base mode is no longer `pv` (the base mode is checked, not the real-time override result: if the override steps up to `minpv` at a small surplus the raise stays only while the base mode is `pv`). Highest target wins as before (balancing 100 % stays); real-time override, balancing, restore after restart and the change gate are unchanged.
- Event log: new entry `ziel_anhebung_geaendert` (`an`/`aus`, reason `ueberschuss_da`, `pv_weg`, `sonne_unten`, `modus_nicht_pv`) and the field `ziel_anhebung=an|aus` in `evcc_modus_geschrieben`.

### Fixed

- **Buffer slider in km mode now goes up to 300 km.** The panel set the slider maximum to 100 in every mode, so a buffer above 100 km (options and service allow up to 300 km) was clamped by the browser and looked like 100; touching the slider would have lowered it. The server now exposes `puffer_km_max` on `usage_profile_tomorrow`; km mode uses it (fallback 300, step 5), percent mode stays at 100 (step 1). If the current value exceeds the maximum, the maximum is raised to it, and if it is not a multiple of 5 the step is 1 so that displaying never changes it.

### Honest limits

- Holding without surplus relies on the 0.99.55 protection of the real-time override; a small risk remains at dusk with a surplus of at least 15 % of the wallbox minimum power while PV power is still above 0 W. The hold time constant (5 minutes) is unchanged.

## [0.99.55] - 2026-10-16

### Changed

- **Real-time PV override: two protection conditions against balance noise.** `apply_realtime_pv_override()` (pv -> minpv) now steps up only with real PV generation (`pvPower` > 0 W) and a surplus of at least 15 % of the wallbox minimum power (`EVCC_REALTIME_OVERRIDE_MIN_SURPLUS_PCT_DEFAULT`, e.g. 210 W at 1400 W). Very small surpluses at dusk or at night are fed in instead of being topped up with grid power (incident 0.93.4: 3 to 13 W had triggered ~1.4 kW of grid charging). Once at minpv, it stays until the surplus falls below the threshold minus the dead band (never below 0). Without a PV measurement in evcc (`pvPower` missing) only the minimum share applies. Dead band, price cap (the stricter condition wins), the surplus value shown, surplus target boost, balancing and everything else are unchanged; the surplus is deliberately not capped to the PV power (a feeding house battery still stays at pv).
- Event log: `evcc_modus_geschrieben` now also records `pv_w` (PV power) and `ueberschuss_w` (surplus).

### Honest limits

- The 15 % default is derived from the last 2 weeks: real cloud cases were above about 400 W, noise cases at 4 to 119 W. PV power was only recorded from 2026-10-09, so earlier up-steps (incl. several at night) could not be reconstructed with values. The threshold is a constant, not an option.
### Fixed

- **Configure/setup flow: HTTP 500 after step 2 on Home Assistant 2026.9.** The "fallback departure time" field added in 0.99.53 used `vol.Match(...)`, which Home Assistant's form serialization (probatio, Core 2026.9) cannot convert. Showing the evcc step then raised `ValueError: unable to serialize schema`, so the dialog stayed on step 2 and every further click showed a misleading "not a valid option at 'lade_modus'". The field is now a plain text field; the `HH:MM` format is checked in the step itself (field error "Please enter a time in HH:MM format" instead of silently ignoring a bad value).

### Added

- Regression test that runs every config/options-flow form through Home Assistant's own serialization (the existing flow tests call the step methods directly and never reached it).

### Changed

- Panel: free text (card, provider, maintenance, location and vehicle names, event log) is now HTML-escaped before it is put into the page. A name containing `"` no longer truncates the value when editing, and `<...>` is no longer interpreted as HTML.
- Minimum Home Assistant version in the READMEs now matches `hacs.json` (2024.4).

## [0.99.54] - 2026-10-16

### Fixed

- **Configure/setup flow: HTTP 500 after step 2 on Home Assistant 2026.9.** The "fallback departure time" field added in 0.99.53 used `vol.Match(...)`, which Home Assistant's form serialization (probatio, Core 2026.9) cannot convert. Showing the evcc step then raised `ValueError: unable to serialize schema`, so the dialog stayed on step 2 and every further click showed a misleading "not a valid option at 'lade_modus'". The field is now a plain text field; the `HH:MM` format is checked in the step itself (field error "Please enter a time in HH:MM format" instead of silently ignoring a bad value).

### Added

- Regression test that runs every config/options-flow form through Home Assistant's own serialization (the existing flow tests call the step methods directly and never reached it).

### Changed

- Panel: free text (card, provider, maintenance, location and vehicle names, event log) is now HTML-escaped before it is put into the page. A name containing `"` no longer truncates the value when editing, and `<...>` is no longer interpreted as HTML.
- Minimum Home Assistant version in the READMEs now matches `hacs.json` (2024.4).

## [0.99.53] - 2026-10-15

### Changed

- **Gentle top-up: evcc "now" only when needed, the need until tomorrow is topped up after sunset (option, default on).** A "now" from `determine_evcc_mode()` (grid charging at full power) is softened as long as the minimum current still reaches the target in time. Only exception point: directly after `determine_evcc_mode()` in `_evcc_mode_targets()`; every other base mode (pv/minpv) is unchanged, and so are the need calculation, `determine_evcc_mode()`, weekly balancing, real-time PV override, surplus target boost, manual mode, vacation pause, charge plan, battery priority and the change gate.
  - Rest of today (net of PV) plus buffer is "sofort" (never more than `min_kwh`). If the missing part cannot be charged at minimum power within 2 h (reserve 0.5 h): stays **"now"** (`sofort_zu_langsam`), else **"minpv"** (`sofort_sanft`).
  - Otherwise (below `min_kwh`): with the sun up and enough time until the next departure the mode is **"pv"** (`wartet_auf_sonnenuntergang`); after sunset it is **"minpv"** (`nachladen_sanft`). If the minimum current would no longer make it until departure, the gate opens early and it is **"now"** (`frist`), e.g. 12 kWh at 1.4 kW with departure 05:30 from about 20:25.
  - Hold time against flapping: "now" chosen because of `frist` or `sofort_zu_langsam` stays until the available energy reaches the respective threshold. State persists in the stored data; it is cleared on reaching the goal and on pause, manual mode, vacation or active charge plan.
  - Departure deadline = next departure: `frueh_roh` of the weekday that is still ahead (today if not yet reached, else tomorrow), without a reliable value the fallback time (new option, default 06:00). Minimum power = `effectiveMinCurrent` (else `minCurrent`, else 6 A) x phases x 0.23 kW; phases = `phasesConfigured` if set, else 1 (lowest assumption, `phasesActive` deliberately not used).
  - Without `sun.sun` (missing/unknown) the gate counts as open: gentle charging, never "now" just because of that.
- **`min_soc` 0 in exactly the softened case.** evcc's own Min-SoC charges at full power immediately, independent of the mode (`minSocNotReached` -> fast charging), which would undo the softening. So when a base "now" was softened, `min_soc = 0` is written to evcc; if it stays "now" the calculated Min-SoC is written as before.
- Panel (display only, card "Automatic charge control"): a status line under "Mindestens bis morgen" ("Nachladen ab Sonnenuntergang (ca. 18:40)", "Lädt sanft, fertig ca. 03:10", "Dringend: Frist 06:30"). "Mindestens bis morgen" derives its SoC from `min_kwh`, since the written `min_soc` can be 0.

### Added

- Options "Sanftes Nachladen" (default on; off = exactly the previous behaviour) and "Rückfall-Abfahrtszeit" (HH:MM, default 06:00).
- Attributes on `sensor.*evcc_mode_control` (None with the option off): `nachladen_status` ("nicht_noetig", "wartet_auf_sonnenuntergang", "sanft", "sofort_sanft", "frist", "sofort_zu_langsam"), `nachladen_grund`, `nachladen_ab` (sunset timestamp, only while waiting), `abfahrt_frist`, `frist_quelle` ("profil" | "fallback"), `sofort_kwh`, `sofort_km` (consumption known). Event log: category `evcc_nachladen_status` on every status change, `nachladen_grund` in `evcc_modus_geschrieben`.
- `engine.zu_langsam()`, `engine.evcc_now_entschaerfen()` (pure, tested).

### Honest limits

- "now" now only happens when the backlog is too big or the deadline is close. Gentle charging takes longer: e.g. 4.8 kWh at 1.4 kW about 3.4 h.
- The minimum power is an estimate (phases, current); it is re-evaluated every minute, so a wrong estimate shows up in the next cycle, not never.
- Before sunset nothing is charged from the grid for tomorrow, except under deadline pressure.
- Missing `sun.sun` means gentle charging instead of "now".
- With no measured departure yet (a reliable weekday value needs about 4 weeks of data) the deadline is the fallback time; the real departure may be later, then the deadline pressure starts earlier than necessary.
- In the softened case `min_soc = 0` is written, so evcc's own safety net for an HA outage is weaker: evcc then only follows its mode (pv waits for sun).

## [0.99.52] - 2026-10-15

### Changed

- **Buffer in km instead of % (fixed surcharge, not reduced by PV).** The safety buffer for the usage profile is now a fixed surcharge in km (default 30 km, option range 0..300, step 5) instead of a percentage. It is converted to kWh with the consumption currently in use (`verbrauch_kwh_100km`, i.e. the temperature band) and added to the need **after** the PV deduction, so it stays as a minimum reserve even on sunny days. It applies to `min_kwh`, `target_kwh` and the tomorrow-need (`benoetigt_kwh`, hence "charge before PV" too). The calculation of the need itself (profile, rest of today, PV deduction, surplus for tomorrow), `determine_evcc_mode()` and everything else is unchanged.
- **Existing installations change from a 20 % surcharge to 30 km.** The new option has its own key, so a stored percentage is not carried over. With about 22 kWh/100 km that is roughly 6.6 kWh fixed instead of 20 % of the need, so the buffer is usually larger and no longer shrinks with a small need: with a fully PV-covered need `min_kwh` is now the buffer (e.g. 6.6 kWh) instead of 0. That can change how often "charge before PV" triggers. Set the option to 0 for no buffer.
- **Panel:** with a known consumption the buffer slider works in km (0-100, step 5), label "Puffer 30 km", small "ca. 4,8 kWh"; the reset deletes the km override. The usage profile KPI "% Puffer" becomes "km Puffer". Without a known consumption the slider stays in % with a hint.
- Options flow: the percentage field is replaced by the km field. A stored percentage stays untouched (invisible) and is only used as fallback.

### Added

- Service `set_usage_profile_buffer_km` (runtime override, `buffer_km` missing or `null` resets, clamped to 0..300, part of backup/restore like the percentage override). The service `set_usage_profile_buffer_pct` stays registered unchanged; its description now names it as the fallback value.
- `engine.apply_usage_buffer()` (pure, tested).
- Attributes `puffer_art` ("km" | "prozent"), `puffer_km`, `puffer_kwh` on the tomorrow-need sensor and on `sensor.*evcc_mode_control` (contract for the Glow card; the latter also `puffer_prozent`). `puffer_prozent` keeps its meaning (the percentage fallback value).

### Honest limits

- The km buffer needs a known consumption; without it the percentage (default 20 %) applies as before, `puffer_art` says which one is in use. The conversion uses the consumption in the current temperature band, so the same 30 km are more or fewer kWh in winter than in summer.
- The fixed buffer is also charged on days with a lot of PV: the car is kept at least that far above the need (that is the point of a minimum reserve).

## [0.99.51] - 2026-10-15

### Changed

- **Usage profile tab shows range (km) first too (display only).** The weekday chart "Ø Bedarf pro Wochentag (ca. km)" and the KPIs "km verfügbar", "km benötigt morgen" and "km PV-Prognose morgen" show km as the main value, the kWh value in the label/tooltip (same tooltip as the charge-control card: estimate from your real consumption in the current temperature band, can differ from the on-board display). The house usage profile and the plug profile are unchanged (kWh and clock times). Without a known consumption the tab falls back to kWh as before.

### Added

- **Server attributes (contract for the Glow card), only when the consumption is known** (same consumption as `range_estimate_km()`): `km_je_wochentag` (per weekday) on the usage profile sensor, `roh_km` and `benoetigt_km` on the tomorrow-need sensor, `verfuegbare_km`, `benoetigt_morgen_km` and `pv_prognose_morgen_km` on the "charge before PV recommended" binary sensor. The kWh attributes stay unchanged.

## [0.99.50] - 2026-10-15

### Changed

- **Charge control shows range (km) first, SoC and kWh second (display only; nothing written to evcc and no control logic changed).** Card "Automatic charge control": new first row "Reichweite jetzt", "Min-SoC" is now "Mindestens bis morgen", "Ziel-SoC" is "Ziel", "Max. Ziel-SoC" is "Maximal laden bis" (slider label "ca. 175 km · 64 %"), "Rest-Bedarf heute" and "Sonne reicht für" are in km. SoC and kWh are shown small below; the technical terms and the kWh chain stay as tooltips. The charge-plan popup (slider label, feedback "Erreichbar: +90 km (12,5 kWh), fertig ca. 07:20"), the plan status and the wallbox line "Min-Limit · Ladelimit" are km-first as well. The sliders stay SoC (evcc unit). Without a known consumption the panel falls back to % / kWh as before.
- **One conversion, on the server.** The panel no longer back-calculates `usable_kwh` from `available_kwh / soc` (rounding error at low SoC); it uses the server attributes. `RangeEstimateSensor` no longer duplicates the consumption selection but uses the same method as `range_estimate_km()` and the charge-plan km conversion (temperature band, else rolling 30 days, else lifetime). The server text `erwartung` is km-first too ("Erreichbar: +65 km (12,5 kWh), ..."), "Knapp: ..." when tight; without a consumption it stays the kWh text.

### Added

- **Attributes on `sensor.*evcc_mode_control` (contract for the Glow card).** Always present when the consumption is known, also when the automatic control is off: `usable_kwh`, `verbrauch_kwh_100km` (the one in use), `km_pro_prozent`, `reichweite_km` (identical to the state of the range estimate sensor, missing if the SoC is unknown). With active control additionally `min_km`, `target_km`, `target_soc_max_km`, `rest_heute_km`, `pv_fuer_auto_km`. Values are unrounded (1 decimal); the display rounds to 5 km below 100 km and to 10 km above. If the consumption is unknown, all these keys are missing (no 0, no None).
- `engine.soc_to_km()`, `engine.kwh_to_km()`, `engine.round_km_display()` (pure, tested; None for unknown or non-positive consumption/usable kWh, never negative).

### Honest limits

- The km values are an estimate from your real consumption in the current temperature band; they can differ from the on-board display. The target time may have different weather (another band), so the same SoC can mean another range then. The unit is always km (`odo_unit` "mi" only affects the odometer display; consumption is per 100 km).

## [0.99.49] - 2026-10-15

### Added

- **Typical morning departure: early outliers are now visible (display only, still nothing wired into evcc mode control or charge plans).** `frueh` is the earliest NON-outlier, so with 5 x 07:00 and 3 x 05:30 it stayed at 07:00 and the weekday was "ok", although the car left at 05:30 on 3 of 8 days. New fields per weekday in the attribute `je_wochentag` of the sensor "Typische Morgen-Abfahrt": `frueh_roh` (earliest valid value INCLUDING outliers, set from 4 valid measurements on, also for "uneinheitlich") and `n_ausreisser_frueh` (outliers earlier than the median; `n_ausreisser` stays the total). The panel line for tomorrow adds "frühester Wert inkl. Ausreißer HH:MM (N frühe Ausreißer)" when that value is earlier than `frueh` or the weekday is inconsistent. The weekday row (typical time) is unchanged.
- **New status rule:** if the share of outliers among the valid measurements is above `PLUG_DEPARTURE_MAX_OUTLIER_SHARE` (0.25), the weekday is "uneinheitlich" (no typical time). Median, MAD, window edge, holiday handling and the existing confidence rule (`PLUG_DEPARTURE_CONSISTENCY_MIN`, 0.6) are unchanged. It is a separate rule on purpose: with a MAD of up to 15 minutes the outlier share equals 1 - confidence, with a larger MAD it is only smaller, so merging both into "confidence >= 0.75" would also discard widely spread weekdays without outliers that are "ok" today. Example: 5 x 07:00 + 3 x 05:30 has confidence 0.625 (previously "ok") but an outlier share of 0.375 (now "uneinheitlich").

### Changed

- **CI: new job "Engine-Tests (ohne HA)" in `validate.yml`** (installs only `pytest`, runs `tests/test_engine.py`, `tests/test_const.py`, `tests/test_check_release.py`). It protects the promise that the engine tests need no Home Assistant; `release.yml` depends on it through the reusable validate workflow. `test_engine.py` imported `drop_negative_weekday_days` via `custom_components.ev_assistant.engine` (pulls in `__init__.py` and `homeassistant`) and failed without HA; it now uses `from engine import ...` like the rest of the file. No product code changed.

### Limits (honest)

- **For any later charge planning use `frueh_roh`, not `frueh`:** `frueh` deliberately hides outliers and is only meant for the display of the typical time. The share rule only catches an early (or late) minority above 25 %; a single early day (below 25 %) stays visible only as `frueh_roh` / `n_ausreisser_frueh`.

## [0.99.48] - 2026-10-14

### Added

- **Typical morning departure (unplugging), per weekday and per vehicle:** a new diagnostic sensor "Typische Morgen-Abfahrt" (`morning_departure`, timestamp) shows the typical departure for tomorrow's weekday; the existing "Steckerprofil" card in the panel gets a section "Typische Abfahrt (Abstecken, morgens)" with one time per weekday (`HH:MM`, `n/4` while there are too few measurements, `?` if inconsistent, `–` without measurement) and a line for tomorrow (typical, earliest, valid measurements, outliers, holiday days not counted). **Display only: nothing is wired into evcc mode control or charge plans.**
  - Capture: the departure candidate is created when the vehicle goes from plugged to unplugged (time = start of the unplugged state) and is only confirmed after it stayed unplugged for 10 minutes (re-plugging earlier discards it). Only the first confirmed departure of a calendar day counts, and only between 04:00 and 12:00 local time. Nights without plugging in and days without a morning unplug yield no measurement (not 0).
  - Uncertain times: if the gap to the previous successful evcc poll is larger than 3 poll intervals (evcc unreachable, Home Assistant restart) at the moment of the detection, the entry is flagged uncertain. Uncertain departures stay in the raw data but are not used for the statistics.
  - Holiday: the holiday flag is frozen on the day entry; the service `urlaub_seit` additionally marks plug entries from the given date on (idempotent, nothing is deleted). Marked days are not counted.
  - Statistics (pure, tested): median and MAD of the minutes since midnight (times are never averaged); outlier if `|t - median| > max(3 * MAD, 45 min)`; typical = median of the non-outliers, earliest = earliest non-outlier (10th percentile from 10 values on); confidence = share of the measurements within 45 minutes of the median, below 0.6 "inconsistent" (no time); below 4 valid measurements "not reliable yet" (no time). Raw data is kept, outliers are only counted.
  - The plug profile now keeps 12 entries per weekday (`PLUG_WINDOW_ENTRIES`, before: 8 shared with the usage profiles), so the average plug duration is also computed over up to 12 weeks; the calculation itself is unchanged. Old entries without the new fields stay valid but yield no departure measurement.
  - The attributes `heute` and `tage` of the "Steck-Zeitfenster" sensor are no longer written to the recorder database (`_unrecorded_attributes`); they stay visible in the state and in the diagnostics.

### Changed

- **Plug profile is now per vehicle:** the plug state counts only if evcc reports THIS vehicle on the loadpoint (`vehicleName`); another vehicle on the same loadpoint counts as unplugged. While evcc has not yet identified the vehicle (several vehicles in evcc), the previous state is kept (no edge). If the vehicle cannot be matched to an evcc vehicle, the loadpoint state is used as before.

### Limits (honest)

- The build-up takes about 4 weeks per weekday (at least 4 valid measurements); there is **no backfill**: `letzter_disconnect` of the existing entries is overwritten on every edge and is not the morning departure, and evcc's `/api/sessions` only knows charging sessions (`finished` = end of charging, no `connectedDuration`).
- Unplugging is not exactly the departure time (the car may stand unplugged for a while), accuracy about ±15 s of the poll plus the habits of the household.

## [0.99.47] - 2026-10-13

### Fixed

- **House usage profile: Monday was broken (negative kWh):** on Monday 2026-09-28 the formula of the house consumption sensor was changed (wallbox energy subtracted), so its counter dropped by about 70 kWh once, and the profile booked **−69.75 kWh** for that day – a consumption cannot be negative. Worse, the automatic outlier damping (`clamp_weekday_contribution`) limits a new daily value to 3 × the weekday average; with a *negative* average the threshold is negative too, so every further Monday was set to exactly that threshold (−69.75 → −70.47 → −117.45 kWh) instead of its real value (about 28 kWh).
  - The damping is skipped when the weekday average is zero or negative (nothing to judge "extreme" against).
  - A negative daily value of the house counter (counter went backwards) is no longer booked into the profile; it is logged in the event log (`hausprofil_tag_verworfen`) and the baseline is reset as before.
  - **Repair of existing data at startup:** negative daily values are removed from the house profile (idempotent, event log `hausprofil_repariert`), so no manual editing is needed; Monday falls back to the remaining values until new Mondays are recorded.

## [0.99.46] - 2026-10-13

### Added

- **Vehicle image upload in the panel (Settings tab):** a new card "Fahrzeugbild" at the top of the Einstellungen tab lets you pick a JPEG/PNG/WebP file, shows the current image as a preview and has a button to remove it. The file goes through Home Assistant's standard path (`POST /api/file_upload` → `file_id` → `set_vehicle_image`, see 0.99.45), so the same processing and limits apply (≤ 10 MB, metadata removed, resized). Obvious problems (wrong format, too large) are reported immediately in the card; errors of the service appear in the card and as a toast. The preview follows the image entity (`entities.vehicle_image`) and is updated when the image is set or removed from elsewhere (e.g. by the Glow card).

## [0.99.45] - 2026-10-13

### Added

- **Optional vehicle image per vehicle (config entry)** – backend only, for external cards (the Glow card draws it; the classic panel is unchanged). Upload goes through Home Assistant's standard path: `POST /api/file_upload` returns a `file_id`, then the new service **`ev_assistant.set_vehicle_image`** (`config_entry_id`, `file_id`) stores it; **`ev_assistant.clear_vehicle_image`** (`config_entry_id`) removes it. The image is served by a new **image entity** "Vehicle image" (unique_id `<entry_id>_vehicle_image`; read its entity id from `entities.vehicle_image`, it depends on language and vehicle name), which always exists per entry, is hidden but enabled, and is `unknown` while there is no image. It is also part of the panel configuration as `entities.vehicle_image` (top level and in every `vehicles[i].entities`), and its entity id is stable from the start, so the panel is not re-registered on set/clear. EV Assistant delivers **no placeholder**: without an image the card shows its own, and must not request `image_proxy` while the state is `unknown` (it would answer HTTP 500).
  - **Processing:** only JPEG, PNG and WebP; raw size ≤ 10 MB, ≤ 50 megapixels (checked from the header *before* decoding, against decompression bombs); EXIF orientation is applied, then **all metadata is dropped** (phone photos contain GPS); aspect ratio kept, longest side ≤ 1200 px; re-encoded as JPEG (cut-out images with transparency as WebP with alpha), quality lowered step by step towards roughly 300 KB.
  - **Storage:** a file `<config>/ev_assistant_images/<entry_id>.jpg|webp`, written atomically. Never in `self.data`, the store or entity attributes. It is deleted when the vehicle is **removed** (`async_remove_entry`), not on unload/reload; orphaned files are cleaned up at setup. Home Assistant's own backups include the folder; the EV Assistant data backup (`export_backup`/`restore_backup`) stays data-only and does **not** contain images; diagnostics do not include them. The event log records only "set"/"cleared" without content.
  - **Errors are never silent:** unknown `config_entry_id`/`file_id`, wrong format, too large, too many pixels, unreadable file → `ServiceValidationError` with a translated message; I/O problems → `HomeAssistantError`.
- **Requirements:** the integration now depends on Home Assistant's `file_upload`, and `hacs.json` raises the minimum Home Assistant version to **2024.4.0** (Pillow, used for the processing, is part of Home Assistant core since then; it is not added to `requirements`).

## [0.99.44] - 2026-10-12

### Fixed

- **A weekly full charge was marked as completed because of a single SoC outlier:** the vehicle's SoC sensor briefly reported 98 % for two seconds (87 → 98 → 85 → 87 %), and `vollladung_letzter_ts` was set immediately, so `balancing_faellig` turned `false`, the forced `minpv` stage ended and the car stopped at 87 %. A full charge now counts as reached only after the SoC has stayed **at or above 98 % for 2 minutes in a row** (`VOLLLADUNG_CONFIRM_SECONDS`, `engine.vollladung_confirm()`); if it drops below, the wait starts over. The check also runs in the regular one-minute update, because a SoC that stays at 98–100 % reports no further values.

## [0.99.43] - 2026-10-12

### Fixed

- **Weekly full charge was no longer forced in the evening although tomorrow's PV would not reach the car** (follow-up to 0.99.42): the check "does tomorrow's PV cover the need?" used the raw forecast (`pv_forecast_entity`), which is for the whole house. In the evening a 7.8 kWh forecast looked sufficient for the missing 6.5 kWh (× 1.2), so the mode dropped from `minpv` to `pv` and the car stopped at 87 %, although the house consumes most of that PV. It now uses the forecast **minus the expected house consumption** (house usage profile of tomorrow's weekday, including battery charging). Without a house profile (or no value for that weekday) it no longer relies on tomorrow and forces at the end of the solar day as before 0.99.42.

### Changed

- **Release guard in CI** (after 0.99.39 shipped with an empty `manifest.json`): `.github/scripts/check_release.py` checks, before a release is published, that `manifest.json` exists, is not empty, is valid JSON, has `domain`/`name`/`version`, that `version` equals the tag without the `v` (also for suffix tags such as `v0.99.42-glow.2`, compared in full), that `hacs.json` is valid JSON and that `CHANGELOG.md` has a section for the version (error for stable tags, warning for pre-releases). `release.yml` runs it against the checkout and again against the finished `ev_assistant.zip`; `glow-prerelease.yml` runs it before it publishes a Glow pre-release. In addition, `release.yml` now runs hassfest, Ruff and pytest (reusing `validate.yml`) before it creates the release; the HACS validation is left out in the tag context because it already runs on every push to `main`. Tested by `tests/test_check_release.py`. No change to the integration code.

## [0.99.42] - 2026-10-12

### Fixed

- **A due weekly balancing full charge stopped at midnight:** the "force" stage (`minpv` + 100 %) was tied to "PV remainder forecast for today ≤ 0.3 kWh". At 00:00 that forecast jumps to the new day's full forecast, so the stage dropped out and the charge paused until the next morning. The decision is now based on whether the PV that is still to come can finish the charge:
  - **Forced** (`balancing_erzwungen`) when the PV left for the car (forecast minus remaining house consumption) is less than the energy needed up to 100 % × 1.2 (`WEEKLY_BALANCING_PV_MARGIN`) – so in winter with hardly any PV a full charge still gets completed – or when the solar day is over **and** tomorrow's forecast (`pv_forecast_entity`) does not cover the need either.
  - **Not forced** when the PV is sufficient, also during the night: the target stays at 100 % and the charge may pause overnight and finish with surplus the next morning. After sunset (today's remainder 0) with a sunny tomorrow, grid power is no longer forced either.
  - Without a configured today-remainder forecast the fallback is the night (23:00 until 06:00, `WEEKLY_BALANCING_NIGHT_END_HOUR`) instead of only from 23:00, so the charge does not stop at midnight.

## [0.99.41] - 2026-10-12

### Fixed

- **A running PV charge was interrupted by a reload of the integration or a Home Assistant restart** (#27): the state of the surplus target raise (`ueberschuss_ziel_erweitert_aktiv`) lived only in memory. After every reload (e.g. changing the maximum target SoC, which reloads the entry) or restart it started as "inactive", so the first cycle wrote the raw profile target as evcc's charge limit; if the vehicle SoC was above it, evcc stopped charging immediately, and the raise only came back after the 300 s hold time plus evcc's own enable delay.
  - The flag is now persisted together with a timestamp that is refreshed every cycle while the raise is active (saved at most every 5 min, plus on change and on shutdown/reload). After a reload or restart it is **restored if the state is at most 15 minutes old** (`EVCC_UEBERSCHUSS_ZIEL_RESTORE_MAX_AGE_S`); after a longer outage, a missing or implausible timestamp (e.g. clock jump) it starts "inactive" conservatively, as before. The change timer (`pending_since_ts`) stays volatile. A restore is logged in the event log (`ueberschuss_ziel_wiederhergestellt`).
  - The flag itself is persisted rather than derived from "last written target ≥ maximum target SoC": that fails exactly when the maximum is *raised* (85 → 100, last written 85).
  - **Not changed (deliberately):** the suggestion to always set the limit to the maximum target SoC in daily mode `pv` and drop the surplus raise with its debounce. `apply_realtime_pv_override()` has no night-noise gate (only `pv_surplus_w > 0`; the price cap is optional and off by default), so without the limit at the daily need a 3–13 W balance noise could again charge from the grid (incident 2026-09-21).

## [0.99.40] - 2026-10-12

### Fixed

- **0.99.39 shipped with an empty `manifest.json`** (release packaging error), so Home Assistant could not load the integration from that release. 0.99.40 contains the identical code with a valid manifest. **Do not install 0.99.39.**

## [0.99.39] - 2026-10-12

### Fixed

- **Glow card: the full-charge button no longer pulsed / showed "charging to 100 %" although the full charge was running** (follow-up to 0.99.38): `balancing_aktiv` now means "override in effect" (target 100 %), i.e. as soon as the full charge is due, not only once `minpv` is forced at the end of the solar day. New attribute `balancing_erzwungen` is true only for the forced end-of-day stage.
- Panel: the balancing status says "Active — charging to 100 %" only while the car is actually charging; otherwise "Due — charges to 100 % as soon as the car charges".

## [0.99.38] - 2026-10-12

### Fixed

- **Due weekly balancing full charge did nothing until the end of the day, even with a full home battery and sunshine:** the time gate (PV remainder forecast ≤ 0.3 kWh, or 23:00 without a forecast) held back the *whole* override, so the car stayed at the daily maximum target SoC (default 80 %) while surplus went to the grid. Now there are two stages: as soon as the full charge is due, the **target SoC is raised to 100 %** while the mode stays unchanged (pv; the real-time PV override may still add `minpv` where the grid top-up is economical), so surplus charges the car right away without forcing grid power. At the end of the solar day the gate still **forces `minpv` + 100 %** as before to finish the charge. The maximum target SoC still does not apply to a due balancing charge.
  - The opportunistic surplus target raise no longer lowers a higher target (e.g. 100 % of a due balancing charge) back to the maximum target SoC.
  - `balancing_aktiv` keeps its meaning (forced `minpv` + 100 %); `balancing_faellig` is true as soon as the charge is due.
  - How surplus is split between home battery and car is still decided by evcc (battery priority settings there).

## [0.99.37] - 2026-10-10

### Fixed

- **Charge plan was set in evcc, but the plan sensor and the cards showed "no plan"** (glow-dashboard#19, second part): evcc stores a charge plan *per vehicle* (`vehicles{...}.plan`) and shows it on the charge point only while the car is **plugged in**. `sensor.<vehicle>_evcc_ladeplan` (and with it the plan display of the cards/panels) only read the charge point, so with the car unplugged it stayed `unknown` right after `set_evcc_charge_plan` had succeeded. The Glow card waits for exactly that sensor and, after its 12 s timeout, then reported a vehicle assignment problem ("ev_assistant finds no vehicle titled …") although the plan was already stored in evcc. The sensor now falls back to the plan stored at the vehicle (target time and SoC; expired plans are ignored; no projected start/end, as evcc does not provide them for an unplugged car). When the car is plugged in, the charge-point values are used as before.
  - **Control logic unchanged:** the fallback is display-only. The profile-based mode control is still paused only while the charge point reports a plan, i.e. not for a plan on an unplugged vehicle.
  - Note for card authors: a missing plan sensor value after a successful service call is not proof of a failed call; errors are reported by the service itself since 0.99.35.

## [0.99.36] - 2026-10-10

### Fixed

- **With several vehicles the panels could open on a random one after a restart** (seen live: after a restart the Glow panel showed a TEST entry without data instead of the main vehicle — "no data"): the top-level context of the panel configuration (the vehicle a panel starts with; the Glow panel builds its card from it) was the entry that registered the panel *last*, and after a restart the setup order of the entries is random. It is now always the **first loaded entry in the order of the config entries**, independent of who registers last (and, after unloading an entry, the next loaded one). The list of all vehicles (`vehicles`) is unchanged. With a single vehicle nothing changes.

## [0.99.35] - 2026-10-10

### Fixed

- **evcc write services failed silently** (reported in deepblue120/glow-dashboard#19: charge-plan card "plan is not set, unclear error, target -"): `set_evcc_charge_plan`, `set_evcc_charge_plan_range_km`, `clear_evcc_charge_plan` and `set_evcc_manual_mode` returned `False` internally for several different reasons — evcc not configured, evcc not reachable / not polled yet, no matching vehicle, no charge point, evcc rejecting the write, and (range variant) no consumption value yet — and the service handlers ignored it. The call ended "successfully", and a card or automation never learned that nothing had happened; the only trace was a generic warning that named neither the expected vehicle name nor the vehicles evcc knows.
  - **Now the services raise a concrete error**: a `ServiceValidationError` for things the user can fix (evcc not set up, no/ambiguous matching vehicle — with the expected name and the titles evcc knows, naming the option "Vehicle name in evcc" to adjust —, charge point not found, no consumption value yet) and a `HomeAssistantError` for evcc not reachable / not polled yet / write rejected. The messages are short, translated (new `exceptions` block, de/en) and shown directly by cards and in the HA UI; the panel shows them as a toast.
  - **Behaviour change for automations**: calls that used to run through "silently" despite a wrong configuration now fail with an error. That is intended, but visible — add error handling (`continue_on_error`) where a failure must not stop a script. `clear_evcc_manual_mode` cannot fail and is unchanged.
- **Vehicle matching between EV Assistant and evcc was one-sided**: the evcc vehicle title had to be contained in your configured name (or "make model"). With a longer evcc title (evcc "Peugeot e-Rifter", configured "e-Rifter") nothing matched, without any hint. Matching is now done in both directions on the normalised names, an **exact match wins**, the shorter string needs at least 3 characters (so "id" no longer matches almost everything), and **several matches are reported as ambiguous** instead of silently taking the first. There is deliberately **no** "evcc knows exactly one vehicle, use that" fallback (two EV Assistant entries on one evcc would write into the same vehicle) — the error names the single title so it is one click to fix. Write path (vehicle key) and sessions path (vehicle title, auto-detected names) now use the same matching function.
  - Not changed: with an *explicitly configured* evcc vehicle name the sessions/home-kWh path still uses that name as typed (its totals are keyed by it), so a name that only partially matches an evcc title works for writing but not for the sessions filter — set the option to the exact evcc title.
- **Log and event log**: a failed vehicle assignment is now logged as a warning with the expected name (raw and normalised) and the evcc vehicles (key → title), no host or URL. Service calls log every time; the cyclic mode control logs once per combination of expected name and evcc titles, and writes one entry to the event log when the assignment breaks and one when it works again. The background automation never raises.

## [0.99.34] - 2026-10-09

### Added

- **Configured source entities in the panel config**: besides `soc_entity`, the panel configuration now also carries the other configured source entities under their option keys — `home_entity` (wallbox charging power), `power_entity` (vehicle charging power), `wallbox_energy_entity`, `wallbox_connected_entity`, `wallbox_charging_entity`, `plug_entity`, `motor_entity`, `odo_entity`, `gps_entity`, `outside_temp_entity`. The panel config is readable by any frontend via `get_panels`, so custom dashboard cards can show driving status, plug, charging power etc. from the same sources the detection relies on instead of asking users to enter every entity a second time. Only entity IDs are exposed (no templates, notification targets or the evcc host); unset fields are simply absent. The panel itself is unchanged.

## [0.99.33] - 2026-10-09

### Added

- **Leasing: contractual tolerance for excess / under-driven kilometres** (issue #9): two new optional fields in the leasing step, "tolerance for excess km" and "tolerance for under-driven km" (`leasing_toleranz_mehr_km` / `leasing_toleranz_minder_km`, in km, set independently like the two prices). It is modelled as a **free allowance (Freibetrag)**: the first X km of deviation from the contract mileage are free, only the part beyond is charged (or credited). Example: with 2,500 km tolerance and a projected +3,000 km, only 500 km are charged.
  - Projected extra cost / credit are computed on the chargeable part only. Inside the tolerance (and with a price set) they are shown as `0.00` instead of disappearing; the projections carry the new fields `kostenpflichtige_km` and `innerhalb_toleranz`, the sensor attributes mirror the tolerance values. The panel's leasing tab shows the tolerance in the contract block and marks the cost line "(innerhalb Toleranz)" / "(nach Toleranz)".
  - **Status and notification**: the status "ueber" (and with it the "budget exceeded" push) now only triggers once the linear projection is actually chargeable, i.e. above the included km **plus the excess tolerance** (still with the existing 2 % noise buffer). Between 100 % and the end of the tolerance the status stays "knapp" — allowance used up, nothing to pay. "knapp" itself (from 90 % of the included km) is unchanged. `resterlaubte_km` and `verbleibendes_tagesbudget_km` stay based on the contract's included km.
  - **Nothing changes without the new fields**: empty = 0 = exactly the previous behaviour for existing installs.
  - **Limit, stated plainly**: contracts with a *threshold* ("Freigrenze" — nothing up to X km, but once exceeded *all* excess km are charged) are **not** covered; the tolerance here is always a free allowance on the part above it. Already-sent "exceeded" notifications are not repeated when a tolerance is added later (the notification state is tied to the contract's start km and end date).
  - Config-flow labels now come with descriptions for all leasing fields (de/en).

## [0.99.32] - 2026-10-07

### Fixed

- **BMS rebalancing after the end of a charge was detected as an external charge** (issue #7): after charging stops the SoC can keep creeping up (60 → 61 → 62 % over several hours) while the car is still connected to the wallbox and the charging power is long 0 W. As soon as "home charging" went false, every rise was checked against the start threshold like a charge at a foreign charger. The charge detector now gets a new signal "vehicle is connected to your own charge point" and does not start an external charge while it is true — the anchor simply follows the SoC. The signal comes from the optional wallbox "connected" sensor (if configured), otherwise from evcc's charge-point field `connected` (if the evcc connection is set up; if evcc reports a *different* vehicle on the charge point, it is not used).
  **Only effective with evcc or a configured wallbox "connected" sensor.** Without either, behaviour is unchanged — the manual workaround (raising the start threshold) remains the only protection there. The optional plug sensor (`plug_entity`) is deliberately *not* used for this: it is also "on" at a foreign charging station, where the rise is exactly the external charge to be detected.

## [0.99.31] - 2026-10-04

### Fixed

Findings of a code review across the whole integration (several of them in the 0.99.27–0.99.30 changes):

- **Period values (today/week/month/year) could be wiped to 0 / show the whole since-setup total**: the daily rollover (and the sessions refresh) re-seeded all period baselines at 0 whenever the home-charging source returned nothing at that moment (evcc unreachable at 00:05, wallbox meter not ready after a restart), because the missing value counted as 0 and every baseline above it was discarded as "impossible". Updates are now skipped while the home source is pending/unavailable and baselines already exist.
- **"This week" baseline was deleted in weeks that contain a month or year change** (since 0.99.21): the consistency check assumed year ≤ month ≤ week ≤ day, but a week can start before the month it ends in (e.g. Mon 28 Sep with the month starting 1 Oct) and then correctly has the *lower* baseline. Baselines are now ordered by their real start date.
- **A too-high "year" baseline wiped the (correct) month and week baselines** (seen live after the 0.99.30 split migration: a year baseline that had been re-seeded late sat above the month/week baselines, and the consistency check deleted those instead): the year baseline is now lowered to the smallest later baseline instead of deleting the others — the year starts before every other period, its baseline can never be higher.
- **Home-charging "since setup" lost the energy charged since a reset** (0.99.29 self-repair): for wallbox-meter installs the repaired start value is now 0 (the raw value already is the energy since the reset) instead of the current raw value.
- **evcc session sync could skip the baseline repair (0.99.28)**: without an explicitly configured evcc vehicle name the sessions request can finish before evcc's state, so the vehicle was still unknown; the one-time migration then never ran for it. It now has its own "seeded" marker per vehicle, and `_home_kwh()` waits for both the sessions and (if needed) the state before falling back to the site-wide statistic. A *failed* sessions request (returned as an empty list) no longer counts as "loaded" either.
- **Home-charging sessions without evcc were shrunk by factor 1000 by the 0.99.27 Wh→kWh migration** (they were already in kWh): `preis_je_kwh` of the session statistics showed e.g. 245 €/kWh. They are repaired once at startup where the damage is unambiguous (kWh < 0.1 with an implausible price above 5 €/kWh). Sessions that cost 0 € or were below ~0.5 kWh cannot be recognised and stay as they are (tiny weight in the solar-share average).
- **Solar/cost estimate without evcc raised a TypeError on every tick** when PV generation, house consumption or the wallbox meter had no value yet at session start (e.g. inverter asleep after a restart); the anchors are now set on the first valid tick.
- **Unload never removed the panel and services**: the flag keys stored next to the coordinators in `hass.data[DOMAIN]` kept it from ever being empty. Config-entry lookups (services, websocket) also ignore those internal keys now.
- **Config flow**: battery efficiency (0.1–1.0) and usable capacity (1–500 kWh) are range-checked; an efficiency of 0 used to crash the charge detector with a division by zero on the first SoC rise.
- **Maintenance due date**: a tiny daily mileage (e.g. after a holiday) could overflow the date and raise in the maintenance sensor/odometer update; no due date is shown instead.
- **evcc client** no longer raises on an empty or truncated JSON body (e.g. while evcc restarts).

- **Odometer stuck forever after a gap above 1500 km** (or after a replaced speedometer/sensor): readings that jumped more than 1500 km up or more than 10 km down were ignored, but the stored reference never advanced, so every later reading was ignored as well — even across restarts. A rejected value that repeats three times in a row (±1 km) is now accepted as the new reading; after a downward reset the "since setup" start and the odometer period baselines are shifted so the driven distance continues instead of going negative.
- **Options flow could not clear `home_consumption_entity` / `battery_charge_entity`** (they appear in both the evcc and the home-charging step, and the mode step pre-copies the skipped path's value): fields the user clears in the active step are now really removed.
- **Average-distance sensors ignored miles** (`odo_avg_*`, projected year): the statistic sum is now converted like the other odometer sensors.
- **evcc min/target-SoC scope probe was cached as failed forever**: a failed probe (mistyped vehicle name on first activation, evcc briefly unreachable) was persisted as `None` and never retried, so min-SoC was silently never written. Failures are now only throttled in memory (10 minutes) and never persisted; an old persisted `None` is retried too.
- **House usage profile booked a missed multi-day rollover as a single day** (HA down over midnight): that rollover is no longer booked.
- **Trip dates used the process time zone** (`date.fromtimestamp`): now the Home Assistant time zone.
- **Archiving could drop a charge/trip recorded during the archive write** (stale list snapshot): archived entries are now removed from the *current* lists by identity.
- **Period rollover ran only at 00:05**: charging between 00:00 and 00:05 still counted for the previous period; the cost/kWh/odometer period rollover now also runs right after midnight.
- **Startup edge cases in the home-charging tracker**: a restart-suppression flag survived when the first reading after a restart said "not charging" (the next genuinely new session got no solar/cost estimate), and a charge start while the SoC entity had no value yet was lost; both are handled.
- **evcc manual mode was not reset** when the car was unplugged while evcc was unreachable (the unknown state overwrote "was connected").
- **Maintenance overview** compared remaining days with remaining kilometres when picking the most urgent point; kilometres are now converted via the daily mileage (40 km/day assumed if unknown).
- **evcc URLs**: the vehicle name is URL-encoded.

Known and not changed: home-charging sessions without evcc that were shrunk by the 0.99.27 migration but cost 0 € or were below ~0.5 kWh cannot be recognised, so they stay too small (negligible weight in the solar-share average).

## [0.99.30] - 2026-10-04

### Fixed

- **"Last external charge" showed the most recently *entered* charge, not the most recent one in time** (GitHub issue #6, ElBartko): new charges are always inserted at the top of the history (entry order), and the "(letzte)" sensors (cost, kWh, price, duration, charging power) as well as `last_price` simply read position 0. A charge added retroactively for an earlier month therefore pushed the really latest charge out of all "last" values. They now use the entry with the latest charge time (`start_ts`, falling back to `erfasst_ts`; ties go to the later-recorded entry); `last_price` is re-derived the same way on add/edit/delete instead of via "was it at index 0". Derived at read time, so existing data is correct right after the update.
- **Retroactively added external charges were counted in the *current* day/week/month/year** (same issue): the period sensors (`cost_*`, `kwh_*`, plus the panel's vehicle-overview and monthly hero values) were snapshot deltas of the *total* (home + external + charge-card fees) — a charge entered today for August increased the total after October's baseline was frozen and so showed up as "this month". The period value is now split: baseline delta of the non-external part (home charging + charge-card fees, unchanged snapshot logic) **plus external charges filtered live from the history by charge time** (`start_ts`, else `erfasst_ts`) — same period definitions as before (calendar day, ISO week Mon–Sun, calendar month/year in the local time zone). "Previous period" (`differenz_vorperiode`) is split the same way. The history is limited to 24 months, so the current year is always fully covered; filtering a few hundred entries per read is negligible, no cache needed.
- **Existing installs**: the external part corrects itself immediately and retroactively for all current periods (it is computed fresh from the history). The stored baselines still contained the old *total*; they are split once on first start (flag `period_baselines_split_migrated`) using `external at snapshot ≈ lifetime external − charges recorded since the period began`. This is an approximation: if a baseline was not set at the beginning of its period but later (e.g. by the 0.99.19+ self-healing in the middle of a month), the home-charging part of that one period can be slightly off until the next rollover.
- Not changed: charge-card fees with a start date in the past (`add_ladekarte`) can cause the same kind of retroactive jump — separate follow-up.

## [0.99.29] - 2026-10-03

### Fixed

- **"Kennzahlen seit Einrichtung" reset froze home charging at the old value without evcc** (GitHub issue #1, fugazzy: "Heimladen 236 kWh 55,20 €, but EV 0 € in the combustion comparison and 0 € this month, even though I charged at home"): the reset moved the wallbox-meter anchor (`wallbox_energy_start`) to "now", so the wallbox-based home-kWh counter started again at 0 — but the monotonic high-water mark (`home_kwh_last_known`) kept the old value. `_home_kwh()` therefore kept returning 236, the new start value was set to 236 as well, and "since setup" stayed at 0 until another 236 kWh had been charged. The reset now clears the high-water mark first. Not affected: installs using evcc's session log (since 0.99.28 they have no such guard).
- **Self-repair for installs already frozen this way**: if the wallbox/statistics-based value is *below* the high-water mark while the stored start value equals that high-water mark (impossible in healthy operation), both anchors are set to the current value and the event log notes `home_baseline_repariert`. The displayed value then simply continues from the next charge. Nothing is lost that the reset hadn't already zeroed on purpose.
- Note: the home-charging *cost* shown without evcc was never zero by itself — it is derived as home kWh × home price whenever no evcc cost is available, so it was frozen together with the kWh. A solar-share-aware cost estimate without evcc remains a separate follow-up.

## [0.99.28] - 2026-10-03

### Fixed

- **Home-charging kWh ("Ladeort-Aufschlüsselung" / overview) did not add up new charging sessions** (GitHub issue #5): the structural cause, as opposed to the symptom treatment in 0.99.19–0.99.22. Two things combined:
  1. **Start race**: right after HA started, before the first evcc sessions request had finished, `_home_kwh()` fell back to evcc's *site-wide lifetime* statistic (`statistics.total.chargedKWh`) and stored that as both the "since setup" start value and the monotonic high-water mark (`home_kwh_last_known`). The real per-vehicle session sum never reaches that number, so "since setup" stayed at 0 forever (the cost figure was unaffected — it has no such fallback). The reporter's export shows exactly this: start = last-known = 2370.0 while the sessions only add up to ~200 kWh.
  2. **Re-summing the whole evcc log on every refresh**: the sum could structurally never exceed what evcc's session log currently shows. The 0.99.19+ "never decrease" guard only hid drops, it did not fix this.
- **New approach — watermark instead of live re-summing**: per vehicle, the `created` timestamp of the last counted session is persisted (`home_session_watermark`) together with running totals (`home_kwh_accumulated`, `home_cost_accumulated`). On each refresh only *finished* sessions newer than the watermark are added once. Energy/cost already counted stays counted even if the session later disappears from evcc's log (deleted, rolling window, DB reset). A still-running session is added only temporarily for the live display and never frozen at a partial value. `_home_kwh()` also no longer falls back to the site-wide statistic while the first sessions request is still pending.
- **Migration for existing installs** (runs once per vehicle, noted in the event log when it changes something): the running total starts at `max(visible session sum, previous high-water mark)`, so the displayed value never drops and also does not jump up (sessions that evcc already lost cannot be reconstructed). **Poisoned baselines are repaired**: if the stored "since setup" start value is larger than everything evcc's log can show — impossible in healthy operation — it is reset so that "since setup" counts the sessions created since the integration was set up. Affected installs will therefore see their home-charging kWh/cost **jump up once to the correct value**; that is the fix, not a new bug.
- The period-baseline self-healing from 0.99.19–0.99.22 is intentionally kept: the watermark prevents new breaks, but the one-time baseline repair can lower the total once, which that logic then absorbs.

## [0.99.27] - 2026-10-02

### Fixed

- **Charging power shown in watts instead of kilowatts (factor 1000 too high)** (GitHub issue #4: "6100 kW instead of 6.1 kW"): evcc reports a loadpoint's `chargePower` in **watts**, but it was passed to the panel unchanged and shown with a "kW" label. The panel's "is charging" threshold (`> 0.05`, i.e. 50 W if kW) was also being compared against raw watts. Fixed once at the source (new `engine.watt_to_kw()`, used in `evcc_live_attrs()`) so the displayed value and the threshold are consistent; negative/invalid values map to 0/none. The panel code itself is unchanged.
- **evcc `sessionEnergy` (watt-hours) was stored and treated as kWh, so the home-charging "price per kWh" was off by a factor of 1000** (found while fixing the above): evcc's `sessionEnergy` is in **Wh**, but `home_sessions` stored it as `kwh` (e.g. `250.0` next to a cost of `0.02` €, i.e. really 0.25 kWh). The solar-share average was unaffected (it only uses ratios), but `preis_je_kwh` (total cost ÷ summed "kWh") was ~1000× too low. New sessions are now converted (`engine.wh_to_kwh()`), the live `session_energy` attribute is in kWh as well, and **existing `home_sessions` are migrated once on startup** (÷ 1000, guarded by the new `home_sessions_wh_migrated` flag since the division is not idempotent).

## [0.99.26] - 2026-09-30

### Fixed

- **"Tankerkönig nicht verfügbar" notification (mobile push + persistent) after every HA restart, and fuel price never picked up if the sensors weren't registered yet** (GitHub issue #1): `_wire_tankerkoenig_price()` ran once at setup and reported "unavailable" immediately whenever no valid price was readable at that instant. At HA startup the Tankerkönig sensors usually still have no state, so this fired on every restart — the persistent notification cleared itself once the first price arrived, but the push message could not be recalled. Worse, if the entity registry contained no matching sensors yet (fresh install, or Tankerkönig set up after EV Assistant), the function gave up completely without registering any listener, so the fuel price stayed unresolved for the rest of the HA session. Now: (1) a 10-minute grace period before any "unavailable" message (cancelled as soon as the first valid price arrives), (2) when no sensors are found yet, EV Assistant listens for new entity-registry entries and wires them as they appear (also picking up further stations added later), (3) `tankerkoenig` was added to the manifest's `after_dependencies` so it loads first when both are present. After the grace period a still-missing price source is reported once, as before.

## [0.99.25] - 2026-09-29

### Fixed

- **False external charge from a brief SoC dip that recovers** (report: "wieder eine nicht korrekte fremdladung ... durch einen kurzen peak nach unten"): the raw CAN-bus SoC sat at 79 % for 1h38m, dropped to 74 % for 2.5 s (wake-up glitch, plug sensor flickered at the same moment) and jumped back to 78/79 %. The detector's anchor followed the dip down, so the recovery looked like a 74 → 79 % charge; the 0.99.x plausibility check only looked at the *whole session* (142 kW, just under the 150 kW ceiling) and at steps *after* a charge had already started. The same per-step rate check is now also applied to the step that would *start* a charge (SoC rise vs. time since the anchor) — 4 percentage points in 2.5 s is physically impossible, so the anchor is just moved and no charge is started. Real charges (including ones missed over long telemetry gaps) are unaffected, as their rise spans enough time.

## [0.99.24] - 2026-09-29

### Fixed

- **"Automatische Ladesteuerung" card still selectable in "nur auswärts" mode** (feedback: "bei nur fremdladen ist die automatische ladesteuerungskarte immer noch auswählbar"): evcc/the automatic mode-/SoC-control exclusively concern home charging — both the "evcc" and "Heimladen" config-flow steps are skipped entirely for this mode, so the card could never show anything (it stayed correctly hidden at runtime, same as before) but was still wrongly offered as a choice in the panel-layout picker, same root cause as 0.99.23's `hero_secondary`/`location` fix.

## [0.99.23] - 2026-09-29

### Fixed

- **Panel layout customization: visibility/size "leaked" between mode-specific cards sharing one key** (bug report: "im panel auch karten auswählbar die nix mit nur fremdladen zu tun haben, und ac dc aufschlüsselung zb wird garnich angezeigt" / "die karten mal vernünftig den jeweiligen lademodi zuweisen"): `hero_secondary` used to build either the vehicle-SoC card or the "Letzte Ladung" card depending on charge mode, and `location` either "Ladeorte" or "AC/DC-Aufschlüsselung" — sharing one key meant hiding one of a pair in one mode silently hid the *other* card too as soon as you switched to the mode where it applies, with no way to tell them apart. Each of these four cards now has its own stable key (`soc`/`last_charge`, `ladeorte`/`acdc`) — visibility, size and ordering are now independent per card, and each only ever shows up as selectable in the panel-layout picker for the mode it actually applies to.

## [0.99.22] - 2026-09-29

### Fixed

- **0.99.21's cross-period check could itself be defeated by a subtle side effect of 0.99.19's first self-heal pass**: while iterating through today's incident, the week baseline had briefly (and wrongly) been recalibrated against an also-still-incomplete total, erasing the very reference value 0.99.21 needed to detect the day baseline as inconsistent. Added a third, more direct check: a period baseline with a negative "prev" (a fully completed period can never show negative consumption/cost) is always self-evidently wrong and gets discarded, regardless of what any other period's baseline currently says. This is what finally clears the incident from 2026-09-29 without depending on any other, possibly also-affected reference point.

## [0.99.21] - 2026-09-29

### Fixed

- **The already-recorded, bogus "kWh/Kosten heute" baseline (from before 0.99.19/0.99.20) still didn't correct itself**: the self-heal added in 0.99.19 only compared a stored baseline against the *current* total — but external (non-home) charging is added on top, so the current total had already climbed back above the understated baseline by the time the self-heal ran, making it look "normal" even though it wasn't. Added a second check that compares each period's baseline against the next-longer period's baseline (day vs. week vs. month vs. year) — a later period must never show a lower value than an earlier one, since the tracked total only grows. That catches exactly this case, since the week/month/year baselines predate the incident and stayed correct.

## [0.99.20] - 2026-09-29

### Fixed

- **0.99.19's fix didn't fully take effect after a restart**: `async_setup()` seeded `kwh_periods`/`cost_periods` synchronously, before the very first evcc-sessions fetch (scheduled moments earlier, but not yet run) had a chance to complete — capturing a baseline that was momentarily missing the home-charging share entirely (`_ev_kwh_total_since_setup()`'s `home_kwh or 0.0` fallback), which then produced the same kind of bogus "since today/this week" jump once real data arrived a few seconds later. That synchronous seed is now skipped whenever an evcc client is configured; `_refresh_evcc_sessions()` (see 0.99.19) seeds it instead, once real data is actually available.

## [0.99.19] - 2026-09-29

### Fixed

- **"kWh (heute)"/"Kosten (heute)" showed a bizarrely large value (e.g. 93.3 kWh for a single day)** (bug report: "warun hab ich heute über 90 kwh verbrauch?"): root cause was evcc's own charging-session logbook for the vehicle losing older sessions (a rolling retention window in the addon) — `_home_kwh()`/`_home_cost()` re-summed evcc's *entire currently-visible* session log on every refresh and treated it, unguarded, as the complete lifetime home-charging total. When that log shrank, the lifetime total appeared to drop overnight, and every "since period start" display (today/this week/...) misread the drop as an implausible surge once new (smaller) session data arrived again. Both methods now clamp against the last known value (never allowed to decrease) — mirroring the same self-guard pattern already used elsewhere in this integration for exactly this failure class. Additionally, `kwh_periods`/`cost_periods` day/week/month/year baselines now self-heal: a stored baseline that's arithmetically impossible (above the current total) is discarded and recalibrated without inventing a "vs. previous period" value, instead of silently carrying a false comparison forward until the next real rollover.

## [0.99.18] - 2026-09-29

### Changed

- **Manual-mode and charge-plan sections also share one row now** (feedback: "modus und kadeplan auch in eine zeile" — same compacting request as 0.99.17, extended to the remaining two sections): one shared divider/margin instead of two. Each section keeps its own independent visibility condition (manual mode gated by the profile-based control being enabled, charge plan gated by evcc supporting it) — only the layout got denser.

## [0.99.17] - 2026-09-29

### Changed

- **More compact "Automatische Ladesteuerung" card layout** (feedback: "das layout der karte muss kompakter werden. die ist zu groß" — after 0.99.16 merged three cards' worth of content into this one card): the status list (Min-/Ziel-SoC, Rest-Bedarf, PV fürs Auto, ...) is now a 2-column grid instead of a single stacked column; the Max-Ziel-SoC and Puffer sliders now sit side by side in one row instead of two separate stacked sections; the Pause and Wöchentliche-Vollladung toggles likewise share one row. Each control keeps its own independent visibility condition exactly as before — only the layout got denser, one shared divider/margin per row instead of one per control. Falls back to single-column on very narrow phone screens.

## [0.99.16] - 2026-09-29

### Changed

- **Consolidated the panel's automatic-charging-related cards into one** (feedback: "option im panel wöchentliche vollladung auch in die automatische ladesteuerungskarte verschieben genau wie ladeplan. puffer auch"): the "Wöchentliche Vollladung (Balancing)" toggle and the "Puffer (Min-/Ziel-SoC)" slider (previously part of the Wallbox card) and the entire "Ladeplan" card (previously its own card) now live as sections inside the "Automatische Ladesteuerung" card — no more hunting across three cards for closely related settings. Each section keeps its own independent visibility condition exactly as before (buffer/balancing show whenever evcc is configured, independent of whether the profile-based mode control itself is enabled; the charge plan section shows whenever evcc supports it) — only their location moved, not their behavior. The "Ladeplan" card is removed from the panel-layout customization list as a result (nothing to configure separately for it anymore).

## [0.99.15] - 2026-09-29

### Added

- **Max. Ziel-SoC (0.99.14) jetzt auch direkt in der Karte "Automatische Ladesteuerung" einstellbar** (Nutzerfeedback: "in der automatischen ladesteuerungskarte gibt es kein feld dafür zum direkten einstellen im panel"): neuer Schieberegler in der Panel-Karte, kein Umweg mehr über den Options-Flow nötig. Schreibt wie der Wochen-Vollladung-Schalter direkt in die Konfiguration (kurzer Neuladen der Integration), damit der Options-Flow nie einen abweichenden Wert zeigt. Neuer Service `set_evcc_mode_control_target_soc_max`.

## [0.99.14] - 2026-09-29

### Added

- **New field: max. target SoC for the automatic evcc charge control** (feature request: "füge in der automatischen ladesteuerung ein feld hinzu mit der sich das soc ziel setzen läßt. standard 80%", clarified: "das soll auch für die automatische ladung dann das max sein. um nicht immer bis 100% zu laden"): the daily profile-based target SoC that `CONF_EVCC_MODE_CONTROL_ENABLED` writes to evcc is now capped at a configurable percentage (default 80%) — protects the vehicle battery from being charged to 100% every single day, which many manufacturers say accelerates battery aging. The cap also applies to the opportunistic-surplus target boost (raising the target when real PV surplus would otherwise go to waste) — it now boosts up to the cap instead of always to 100%. Deliberately does **not** affect the separate, opt-in weekly full charge for cell balancing, which still reaches a true 100% when due, since that's the whole point of that feature. New `target_soc_max` attribute on the "evcc Modus-Steuerung" sensor for transparency.

## [0.99.13] - 2026-09-28

### Fixed

- **Trip log sensor attributes exceeded Home Assistant's 16KB state-attribute limit** (log finding: "State attributes for sensor.*_fahrt_km_letzte exceed maximum size of 16384 bytes", 1019 occurrences across all 3 configured vehicles in ~7 hours): `LastTripSensor` used to attach the *entire* trip log (`fahrtenbuch`, up to `FAHRTEN_MAX_MONATE` = 24 months of entries) as a single sensor attribute. Since trips are logged far more often than charges, this list grows large enough over 24 months to blow past HA's limit — "Attributes will not be stored" and a flagged database-performance risk. `LastCostSensor`'s `historie` attribute has the identical structural issue (same 24-month, unbounded-count list), just less likely to hit the limit in practice since charges happen far less often than trips — fixed the same way as a precaution. Both sensors now only expose the fields of their own latest entry, matching every other "last X" sensor in this integration. The panel gets the full, sorted list via two new dedicated WebSocket commands instead (`ev_assistant/trips`, `ev_assistant/charges`) — the same pattern already used for the event log (`ev_assistant/event_log`), which hit this exact class of problem before.

## [0.99.12] - 2026-09-28

### Fixed

- **Wallbox card (generic/non-evcc "Home only" charging) showed no charging power while charging** (bug report: "die nur zuhause wallboxkarte. zeigt keine ladeleistung"): the live power figure was sourced exclusively from `power_entity`, which is the *vehicle's own* charge-power sensor used for external-charge estimates — on a plain home-charging setup without that (common, since it's unrelated to home charging), it's simply not configured, so the card always showed "—". It now reads the actual wallbox charge power directly off `home_entity` itself (which is exactly this — a live power reading, only thresholded at >0.1 kW for the charging/not-charging detection), falling back to `power_entity` only if `home_entity` turns out to carry a non-numeric (text/boolean) signal instead.

## [0.99.11] - 2026-09-27

### Changed

- **Reorganized the home-charging setup flow** (Issue #1/#2 discussion): the "evcc" step previously mixed real evcc control fields with generic ones (`wallbox_energy_entity`, `home_price_kwh`/`home_price_entity`) that also work without evcc. A new field, "how do you charge at home?" (evcc vs. generic wallbox sensors), on the mode step now determines whether the "evcc" step or a new "Heimladen" step appears — never both. Existing installs get a sensible default derived from whether `evcc_host` is already set, so nothing changes for current evcc users, and installs without evcc (e.g. a plain wallbox setup) automatically land on the generic path without having to touch anything. Switchable at any time; values for the currently-hidden path are kept, never deleted. All fields keep their existing storage keys — this is a pure options-flow layout change, not a data migration. `wallbox_energy_entity` (from "Ladeleistung") and `home_price_kwh`/`home_price_entity` (from "Kostenvergleich") moved into the new step, alongside the rest of the home-charging sensor group. `home_entity` (wallbox charge power, the plug/session-detection signal) moved into "Ladeleistung" instead, since it needs no evcc equivalent and is required by both paths equally. `home_consumption_entity`/`battery_charge_entity` stay configurable in **both** "evcc" (they already fed the evcc mode control's usage profile) and "Heimladen" (needed there for the new estimate below) — the same two fields, shown in whichever step is currently active.
- **Consistent `device_class` filtering on the home-charging energy meter fields**: `home_consumption_entity`, `battery_charge_entity`, and the new `pv_generation_entity` now filter to `energy`-class sensors in their entity picker, matching `wallbox_energy_entity`'s existing filter — previously only the latter was filtered, the others showed every sensor.
- **`home_kwh`'s `evcc_solaranteil_pct`/`evcc_kosten_gesamt`/`evcc_preis_je_kwh` attributes renamed to `solaranteil_pct`/`kosten_gesamt`/`preis_je_kwh`** (dropped the now-inaccurate "evcc_" prefix, since the underlying data can now come from either the evcc or the generic path below). Not used anywhere in the panel; only relevant if you scripted against these attribute names directly.
- **Fixed missing field labels for `home_consumption_entity`/`battery_charge_entity` in the "evcc & Wallbox" step**: these showed the raw internal field name instead of "Hausverbrauch (ohne Auto/Speicher)"/"Speicherladung (optional, ...)" ever since they were restored to that step (see above) — the translation strings only existed for the "Heimladen" step, not for their other, independent appearance here.

### Added

- **Solar share/cost estimate for home charging sessions without evcc**: with evcc, `home_sessions` already gets each session's solar share and cost from evcc's own session log; without evcc there was no equivalent at all. The new "Heimladen" step adds two more optional fields, PV generation (cumulative kWh meter) and feed-in price, which — together with the already-existing home consumption meter and wallbox energy meter — let ev_assistant estimate the same figures itself, computed exactly like evcc's own real-time PV override: a tick-based integration triggered on every PV/home-consumption/battery-charge/wallbox-energy update while a home session is open, splitting each tick's charged energy into solar vs. grid share and pricing it with the same blended-price formula used elsewhere (`blended_charge_price()`), not a rough "PV covers the car first" approximation. If a home battery meter (`battery_charge_entity`) is also configured, its charging draw counts toward the household's own PV consumption too, the same way it already does for the evcc mode control's usage profile — otherwise a charging home battery would look like extra surplus available for the car. Deliberately all-or-nothing on the four *required* sensors (PV generation, home consumption, wallbox energy, feed-in price) plus the home electricity price used for the grid share: missing even one means no estimate for that session, rather than a partial or approximate one — `battery_charge_entity` itself stays optional-additive, same as for the usage profile. A restart or reload while a session is already in progress also produces no estimate for that specific session, rather than a partial one covering only the time since restart — the point where a session was already open across a restart is tracked (and cleared once that session actually ends) specifically to avoid ever showing a session-spanning-a-restart's incomplete numbers as if they were the whole session's.
- **Wallbox card (Overview (Beta) tab) now works without evcc too** (bug report: "die wallboxkarte wird bei nur zuhause laden nicht angezeigt"): the card was entirely built around evcc's own live status and was always hidden without evcc configured, even for "Home only"/"Mixed" charging via the generic path above. It now shows a live charging status (charging/not charging, current power, duration) sourced from the same signals the generic path already uses for session detection (`home_entity`, `power_entity`, optionally `plug_entity` for a distinguishable "plugged in but idle" state) — no new sensors to configure. The evcc-only parts of the card (mode pill, min-/target-SoC limits, weekly-full-charge/buffer controls) simply don't appear without evcc, since there's no generic equivalent for any of them. The live solar share while a generic session is still in progress isn't shown (it's only known once the session ends, unlike evcc's own real-time figure) — shown as "wird berechnet" rather than a wrong or approximated number; the ring and last-session stats (kWh/duration/price/solar%) already worked for both paths and are unchanged.
- **Two new optional fields in the "Heimladen" step, "Wallbox verbunden"/"Wallbox lädt"** (request: "im schritt wallbox, sensoren auswählbar machen die den status zeigen"): if your wallbox's own integration already exposes its own "connected"/"charging" status sensors, you can select them here — they then take priority over the charge-power/plug-entity-derived detection above for the Wallbox card's status, closer to what the wallbox itself reports. Both independently optional; without them, nothing changes.

## [0.99.10] - 2026-09-27

### Documentation

- **Clarified that `gps_entity` should prefer a location entity from the vehicle itself** (e.g. from a vehicle cloud integration like VW We Connect/MySkoda, or a GPS module) over a person/smartphone entity, wherever available (Issue #2 discussion): a person entity only tracks where that entity is, not who's actually driving, so with multiple possible drivers in a household the location suggestion can point to the wrong person's location. `gps_entity` already technically accepted a vehicle-side entity (any `sensor`/`device_tracker`/`person` domain), this only adds the missing explanation — no schema or behavior change.

## [0.99.9] - 2026-09-27

### Added

- **Hideable panel tabs** (Issue #2, follow-up feedback): a new "Sichtbare Tabs" card on the Einstellungen tab lets you hide Leasing, Ladekarten and Wartung from the tab bar if you don't use them. Persisted server-side via a new `set_hidden_tabs` service (same pattern as the existing `set_panel_layout`/Übersicht-Beta card customization — a `hidden_tabs` attribute on the count sensor, not browser localStorage, so it carries across devices), with unknown tab IDs silently dropped. If the currently open tab gets hidden, the panel switches to Übersicht (Beta) automatically. Leasing is additionally always hidden on its own whenever no leasing contract is configured, independent of this list — nothing to manually hide if it's already invisible.

## [0.99.8] - 2026-09-27

### Added

- **Category dropdown + free-text search for the event log view** (Einstellungen tab): the dropdown's options are built from whatever categories actually appear in the fetched log, not a hand-maintained copy of the categories `_log_event()` can produce — it stays correct automatically as new categories get added. Search matches against both the entry text and its category, case-insensitive. Filter state persists across the periodic refetch (doesn't get reset every 30 seconds).

## [0.99.7] - 2026-09-27

### Added

- **Scrollable, quasi-live event log view directly on the Einstellungen tab**, instead of only a download button: a new `ev_assistant/event_log` websocket command returns the in-memory event log on demand (deliberately not exposed as an entity attribute — 14 days of entries can reach several tens of KB, which would otherwise unnecessarily bloat the recorder and risk hitting HA's attribute-size warning). The panel refetches it whenever the tab is open and the last fetch is more than 30 seconds old, giving a "quasi live" feel without a full push/subscription mechanism. Newest entries first, monospace, scroll position preserved across refreshes unless already at the top.

## [0.99.6] - 2026-09-27

### Added

- **Backup & restore for the persistent data** (`export_backup`/`restore_backup` services + a new "Datensicherung" card on the Einstellungen tab): backs up everything in the Store (trip log, charge history, charging cards, maintenance plan, all "since setup" anchors, event log) as a downloadable JSON file, and can restore it again later. Deliberately scoped to data only — never the integration's configuration (evcc host, entity IDs, thresholds), since restoring stale config alongside data could silently point the integration at entities that no longer exist. Restore has three safeguards: the panel requires typing "WIEDERHERSTELLEN" to enable the button (stronger than the panel's usual click-to-reveal confirmation, given this replaces literally everything), the current state is automatically backed up first under its own filename before being overwritten, and the integration reloads afterwards so every in-memory cache derived from the old data gets rebuilt cleanly rather than potentially running stale until next restart.

## [0.99.5] - 2026-09-27

### Added

- **New "Einstellungen" panel tab**: a dedicated home for cross-cutting, less-frequently-used actions. Currently holds the event log export (moved from the Analyse tab) and the new lifetime-KPI reset below.
- **New `reset_lifetime_kpis` service + panel form**: resets the "since setup" reference points for consumption (kWh/100km), savings and CO2 savings (`odo_start`, `savings_home_kwh_start`, `savings_home_cost_start`, `wallbox_energy_start`) — for cases where these were permanently skewed by bad sensor data in the first days after setup (Issue #2: a VW iD3 owner reported an implausible 1,944.8 kWh/100km, see the matching fix below). Without any input, each anchor resets to the current absolute value — the delta becomes 0 until new trips/charges accumulate, which is expected, not a bug. Optionally, the actual correct "since setup" value for home kWh, home cost and/or km driven can instead be entered, and the anchor is back-calculated so the delta matches exactly. Deliberately does NOT touch the trip log, charge history, leasing budget or maintenance plan — those use independent baselines already.

### Fixed

- **`_evcc_vehicle_key()`/`_evcc_vehicle_api_key()` vehicle-name matching is now robust against punctuation and diacritics** (e.g. "ID.3", "ID 3" and "id3" now all match each other, as does "Škoda" against "Skoda"): previously, a failed match (different formatting between the configured make/model and evcc's own vehicle title) silently made `_home_kwh()` fall back to evcc's site-wide lifetime charging statistic instead of the precise per-vehicle session sum, permanently freezing the "since setup" home-kWh baseline on the wrong (much larger) number — the root cause of the 1,944.8 kWh/100km report above.
- **New repair issue when that risky fallback is actually in use**: if the automatic vehicle match fails (and no explicit `evcc_vehicle_name` is configured) while a wallbox energy entity is configured, a repair issue now points out that `evcc_vehicle_name` should be set manually — instead of silently and permanently skewing home_kwh with no indication anything was wrong. Non-blocking: the fallback can legitimately be the only value available in some setups.

## [0.99.4] - 2026-09-27

### Changed

- **Weekly full-charge balancing now waits for the end of the solar day instead of triggering the moment it's due**: previously, becoming due mid-day (e.g. 13:29) immediately forced `minpv`/target 100%, cutting off the rest of that day's PV that would otherwise have been captured normally. It now additionally waits for today's PV forecast to be (nearly) used up before actually forcing the charge — falling back to a fixed local hour (23:00) if `pv_forecast_today_remaining_entity` isn't configured, since it could otherwise never trigger at all. The `evcc_mode_control` sensor's `balancing_faellig` (due, interval only) and `balancing_aktiv` (actually forcing right now) attributes can now genuinely differ — "due" without "active" means it's overdue but still waiting out the rest of today's solar.

## [0.99.3] - 2026-09-27

### Documentation

- **Clarified the expected unit for `home_consumption_entity`/`battery_charge_entity`** (evcc step): both are summed as raw cumulative meter readings (`coordinator.py::_house_combined_reading_kwh()`), so both must be a rising kWh counter, not an instantaneous power sensor — `home_consumption_entity` already said "kWh" but not "cumulative"/"not power"; `battery_charge_entity` didn't mention either at all. No behavior change.

## [0.99.2] - 2026-09-26

### Fixed

- **Panel top bar overlapped by the iPhone Dynamic Island/notch**: `handle_safe_area=True` (added in an earlier release to stop HA's own safe-area wrapper from freezing touch scrolling) means the panel has to carve out the notch clearance itself, which it never actually did. Whichever bar is actually topmost now gets `env(safe-area-inset-top)` added as padding — the appbar normally, but the vehicle switcher bar when more than one vehicle is configured (it's inserted above the appbar in that case, and was still missed by an initial fix that only touched the appbar). The main scroll area's bottom padding grows by `env(safe-area-inset-bottom)` (home-indicator clearance) the same way.
- **Panel layout slightly wider than the viewport on iOS** (a few pixels of horizontal overflow/cut-off edge), caused by `box-sizing` defaulting to `content-box` everywhere except one isolated input field — padding on `.appbar`/`.vt-bar`/`.main` was adding to their assigned width instead of being included in it. Now `box-sizing: border-box` globally.

**Tested**: iPhone 16 Pro (Dynamic Island), portrait. **Not tested**: other notch shapes/older iPhones, Android devices with a punch-hole camera, landscape orientation — the `env()` values should adapt automatically on any device that reports them, but this hasn't been verified beyond the one device.

## [0.99.1] - 2026-09-26

### Fixed

- **evcc mode control repeatedly rewrote mode/SoC every cycle when the computed target SoC was 0%**: found via the new event log (0.99.0) — 5 identical rewrites in a row, one per minute. Root cause: evcc doesn't mirror a written `limitSoc=0` back as `effectiveLimitSoc=0` — it treats 0 as "no limit set" and reports the vehicle's own configured default instead (e.g. 80%), so the live-state comparison never converged. `minSoc=0` was never affected — evcc mirrors that one correctly. `target_soc == 0` is now excluded from the live comparison, the same way an already-`None` value already was.

## [0.99.0] - 2026-09-26

### Added

- **Persistent event log for bug reports**: a rolling, restart-surviving log of what happened over roughly the last 14 days — mode changes (with the min/target/available kWh behind the decision, plus whether the real-time PV override or weekly balancing caused it), external charges and trips detected/confirmed/discarded, repair-issue transitions (entity gone stale/recovered, evcc SoC-scope probe failed/recovered), vacation mode activated/ended, evcc connectivity lost/restored, and the weekly full-charge toggle. New `export_event_log` service writes it as a plain-text file to `www/`, and the Analyse panel tab has a "Ereignisprotokoll" card with a direct download button. Intended so other users can attach the file to a bug report without needing access to their instance — always on, no config toggle, and small enough (discrete events only, not raw sensor polling) that 14 days of history stays a few KB.

## [0.98.9] - 2026-09-24

### Changed

- **Day-ahead forward buffer (`EVCC_MODE_TARGET_DAYS`) reduced from 2 days to 1**: production incident — the vehicle grid-charged overnight even though tomorrow's own need (`min_kwh`, 12.68 kWh) was comfortably covered by the forecast (32.5 kWh); the shortfall (1.62 kWh) was only against the *day-after-tomorrow's* estimate baked into the 2-day `target_kwh` (34.12 kWh). That second day gets re-assessed with a fresher, more accurate forecast once it's actually the next day, so pre-charging for it a full day early trades a small, still-uncertain forecast gap for real, immediate grid usage. `target_kwh` now covers the same next-day window as `min_kwh`, so on a typical day the two coincide and the mode decision collapses to a simple `now`/`pv` choice — the anticipatory `minpv` nudge based on a future day's forecast is gone. The moment-to-moment `minpv` behavior (the real-time PV-surplus override that tops up with grid power whenever live solar surplus is positive but below the wallbox's minimum power, e.g. towards evening or on a low-PV day) is a separate mechanism (`engine.apply_realtime_pv_override()`) and is unaffected.

## [0.98.8] - 2026-09-24

### Removed

- **Classic "Übersicht" panel tab removed**: superseded by "Übersicht (Beta)", which has covered the same ground (and more) since 0.98.0. The removed source is kept for reference in `archive/legacy-overview-panel.js` (not shipped with the integration). No config or entities are affected — this only changes the panel's tab bar.

## [0.98.7] - 2026-09-24

### Added

- **Optional economic cap on the real-time PV-surplus override** (`evcc_realtime_override_min_solar_share`, a minimum solar share in %, off by default): the existing real-time override (upgrades `pv` to `minpv` when there's a real but sub-threshold PV surplus, so it isn't wasted to the grid) previously did this unconditionally for any positive surplus, however small — but solar power used for charging isn't actually free, since every kWh not exported instead forgoes the feed-in tariff. Filling most of the gap with grid power at the (much higher) grid price is a worse trade the smaller the surplus gets. Setting a minimum acceptable solar share now gates the upgrade: the equivalent blended-price ceiling (`engine.blended_charge_price()`/`min_solar_share_price_ceiling()`) is computed fresh every cycle from evcc's own live tariffs (`tariffFeedIn`/`tariffGrid`) rather than stored as a fixed price, so it stays correct automatically if the tariff changes (provider switch, dynamic pricing). The `evcc_mode_control` sensor's new `pv_override_mischpreis_kwh`/`pv_override_max_mischpreis_kwh` attributes show the current blended price and the configured ceiling.
- **New "Wirtschaftlichkeit Netz-Zuschuss" card in the Analyse panel tab**: visualizes the above as a scale from the feed-in tariff to the grid price, with markers for the current blended price and the configured threshold. The current-price marker is computed continuously in the panel itself from the always-present `pv_ueberschuss_w`/`wallbox_min_power_w` attributes rather than from `pv_override_mischpreis_kwh` (which is only set within the narrow real-surplus-below-threshold window) — an earlier version tied directly to that attribute made the marker disappear and reappear with every brief crossing of the threshold.

## [0.98.6] - 2026-09-24

### Changed

- **Day-ahead buffer now credits leftover PV surplus forecasted for today**: `min_kwh`/`target_kwh` (tomorrow's/the buffer window's requirement) previously only compared today's own already-PV-adjusted need against future days' full historical average, ignoring that any of today's forecasted solar beyond today's own need would, once captured, also raise the battery's starting balance for tomorrow. A single unusually high-consumption day inside the 2-day buffer window (e.g. a planned weekend trip) could therefore force overnight grid pre-charging well in advance, even on a day with abundant solar forecast that alone would cover the whole window (production incident: the vehicle charged from the grid all night ahead of a high-usage Saturday, despite a full day of solar ahead that would have covered it). `_evcc_mode_targets()` now also subtracts today's leftover forecasted surplus from the buffer requirement before applying it. The new `pv_ueberschuss_puffer_kwh` attribute on the `evcc_mode_control` sensor shows how much surplus was credited this way.

## [0.98.5] - 2026-09-23

### Added

- **Optional: prioritize vehicle charging over the home battery while plugged in** (`evcc_battery_priority_enabled` option, off by default): production incident — with evcc's home-battery priority threshold (`prioritySoc`) fixed at 100%, the battery always charged to full first on any PV-surplus day. On a day the vehicle left right as the battery reached 100%, it got essentially no charge, and the leftover surplus after that went to the grid instead of ever reaching the vehicle. When enabled, ev_assistant now lowers evcc's site-wide `prioritySoc` while the vehicle is connected (new `EvccClient.async_set_priority_soc()`), giving it full priority over the battery for PV surplus — and restores the previously observed threshold once the vehicle disconnects, rather than resetting to a hardcoded value, so a preference set directly in evcc's own UI is respected. Only affects how PV *charging* surplus is split between wallbox and battery — does not touch battery discharge behavior at all (controlled separately, e.g. by a household's own battery-dispatch automation).

## [0.98.4] - 2026-09-23

### Added

- **Plug-in time window tracking (observation only)**: new diagnostic sensor and panel card ("Steckerprofil", in the Usage Profile tab) showing, per weekday, the average duration the vehicle is plugged in at the wallbox, plus the raw window of recent days (first-connect/last-disconnect times, capped to the last 8 observed days). Sourced from evcc's own loadpoint `connected` state (not the separate, optional `plug_entity` config), polled on the existing evcc state-refresh cycle — a plug-in session spanning midnight is split across the two calendar days automatically, since each poll tick is attributed to whichever day it actually occurs in. Purely informational for now; does not influence charge mode/SoC control.

## [0.98.3] - 2026-09-23

### Changed

- **Vehicle and house usage profiles now use a recency-weighted sliding window instead of a lifetime average**: both were previously a simple cumulative total ÷ day count since setup, which adapts very slowly to a genuinely changed usage pattern (new commute, seasonal change, ...) the longer an installation has been running. Each weekday now keeps only the last 8 observed calendar days (`USAGE_PROFILE_WINDOW_DAYS`) instead of the full history, so recent behavior dominates the average within weeks rather than years. Existing installations are migrated automatically on first startup after this update: the previous lifetime average per weekday becomes a single seed entry in the new window (dated "yesterday"), so nobody's profile resets to empty — it's gradually replaced by real recent data as the window fills.
- **Vacation correction (`urlaub_seit` service) simplified**: with the sliding-window model, retroactively excluding a day wrongly booked as normal (e.g. vacation started mid-drive, before the vacation switch was flipped) is now a straightforward removal of that calendar day's window entry, replacing the previous event-log-replay mechanism. This makes the correction calendar-day-granular instead of exact-timestamp-granular (a day with multiple bookings is now excluded as a whole rather than split at the exact vacation-start moment) — a minor precision tradeoff in a rare edge case, in exchange for substantially simpler logic.

## [0.98.2] - 2026-09-23

### Changed

- **Vehicle usage profile for evcc control no longer falls back to the trip log**: `_effective_vehicle_usage_profile()` previously filled in any weekday still missing Live-SoC discharge data (typically only during the first 1-2 weeks after installation) with the less accurate trip-log-based estimate, which — unlike the Live-SoC tracker — didn't exclude vacation days from its own average. Removed rather than fixed, since a fresh installation is expected to take about two weeks to build a reliable profile anyway; a weekday with no Live-SoC data yet is now simply treated as 0 kWh need (conservative) until real data accumulates.

## [0.98.1] - 2026-09-23

### Changed

- **Vehicle/house remaining-today-kWh calculation now tapers by time of day**: previously compared today's already-used kWh against a flat full-day weekday average regardless of the current time, so e.g. at 44% SoC and 8pm the profile could still recommend topping up, even though the typical weekday need was already effectively covered by that point in the day. `remaining_today_kwh()` now scales the weekday average down proportional to the elapsed fraction of the day before subtracting today's usage (a soft decay), so the recommended remaining need for today naturally approaches zero as the day progresses.

## [0.98.0] - 2026-09-23

### Added

- **Beta panel card customization**: users can now choose which cards appear on the Beta panel (intended to become the final panel) and in what order/size, via a new "Anpassen" (gear) button — cards can be hidden/shown, reordered by drag-and-drop, and resized to 1/3, 1/2, 2/3 or full width, allowing side-by-side layouts. Persisted server-side (new `set_panel_layout` service, exposed via the `count` sensor's `panel_layout` attribute) so the layout is the same across devices/sessions instead of a local browser preference. Hiding a card keeps it available in the customize list for later re-adding, rather than removing it permanently. Drag-and-drop uses a pointer-events-based ghost+placeholder implementation (not native HTML5 drag-and-drop, which lacks touch support), so reordering works the same on touch and mouse.

## [0.97.1] - 2026-09-23

### Fixed

- **External-charge detection had no plausibility check on the implied charging rate**: raw SoC readings from some vehicle sources (e.g. WiCAN/CAN-bus) occasionally spike (documented, known tradeoff — not filtered at the sensor). Two production cases were logged as completed external charges despite being physically impossible: a 3 percentage-point jump in 12 milliseconds, and a 23 percentage-point jump in 7 seconds. `ChargeDetector` now discards a detected charge if its implied charging power (energy / duration) exceeds 150 kW (`MAX_PLAUSIBLE_CHARGE_KW`) — both for the session as a whole and for each individual rise step while a session is already active (so a spike mid-session can't hide behind time already spent charging legitimately). A genuine charge missed during a real multi-day telemetry gap stays unaffected, since its long real duration keeps the computed rate low; a pure SoC drop (e.g. sensor freezing then reporting a real lower value later) was already unaffected by this detector (it doesn't watch decreases at all).
- **Pending charges/trips popup showed both categories together**: clicking the "external charges" pill or the "trips" pill opened the same popup showing whichever categories currently had open items, regardless of which pill was clicked. Each pill now shows only its own category, with a matching popup title.

## [0.97.0] - 2026-09-23

### Added

- **Ladeplan popup redesign**: the "Ladeplan" card's inline form is now a "Ladeplan anlegen" button that opens a centered popup, instead of an always-visible form on the card itself.
- **Combined %/km slider**: target charge is now a single slider (backed by SoC%, the unit evcc actually uses) that displays the equivalent range in km alongside it, replacing the earlier separate %/km inputs — no more unit-toggle sync issues, since there's only one underlying value. The slider can't be dragged below the current SoC (charging can't reduce it) and starts at the current SoC on first open.
- **Live reachability preview**: before submitting, the popup now shows a short, color-coded (green/orange/red) estimate of whether the target is reachable by the deadline — energy needed, estimated finish time, and buffer — recalculated on every slider or time change. Uses a new `max_charge_power_kw` field in `evcc_live_attrs()` so the client can replicate the server-side reachability calculation before the plan is actually set.
- **Ready-to-charge status badge**: the popup's first row now shows whether the vehicle is connected/ready to charge (or already charging), based on the same connected/charging signals as the wallbox status card.

### Fixed

- **Popup slider stopped responding to any dynamic update after the first render**: its internal element references were stored in the same object that gets reset on every tab switch, so the min-clamp, current-position marker, and live feedback all silently stopped working right after the popup was first built — the popup itself kept working (its "open"/"close" state lives outside that object), but nothing dynamic inside it ever updated again.
- **Reopening the popup reset an already-adjusted target value** back to a fixed default instead of keeping what was set.

## [0.96.2] - 2026-09-22

### Fixed

- **Charge plan reachability check used the wrong phase count**: the loadpoint's maximum charging power estimate (used by the reachability/clamping check added in 0.96.0) used `phasesActive`, the *momentary* number of active phases, which is `1` simply because the vehicle isn't actively charging right now — a forward-looking "what's achievable by the deadline" estimate needs the maximum *possible* phase count instead. Now prefers `phasesConfigured` when the installation is fixed to a specific phase count, falls back to 1 phase when the charger is hardware-limited to single-phase (`chargerSinglePhase`), and otherwise assumes 3 phases as the best case for an auto/1p3p-capable charger. Previously underestimated max charging power (e.g. 3.7 kW instead of 11 kW), causing unnecessarily conservative clamping.

### Added

- **Charge plan outcome estimate in the panel**: after setting a charge plan, the "Ladeplan" card now shows a live "Erwartung" (estimate) row: energy still needed, estimated charging duration and completion time at the loadpoint's current max power, and whether the deadline looks comfortable or tight — recalculated on every poll from the current SoC and charging power, not a one-time message. Deliberately not a persistent notification, just an in-panel attribute (`EvccChargePlanSensor`'s new `erwartung` attribute).

## [0.96.1] - 2026-09-22

### Added

- **Log the consumption estimate used for km→SoC% charge-plan conversion**: `async_set_evcc_charge_plan_range_km()` now logs (INFO) the target range, resulting SoC%, consumption estimate and usable capacity it used — production incident: the same 150 km input produced two different SoC% results a few minutes apart, because the underlying (rolling/temperature-band) consumption estimate had shifted between calls; without this log, which exact value was actually used at the time couldn't be reconstructed afterward.

## [0.96.0] - 2026-09-22

### Added

- **Charge plan reachability check**: `async_set_evcc_charge_plan()` (and therefore `set_evcc_charge_plan_range_km()`, which calls it internally) now checks whether the requested target SoC is actually achievable by the deadline, given the currently available kWh and the loadpoint's live maximum charging power (`effectiveMaxCurrent` × active phases × 230V) — a simple linear estimate, not a reproduction of evcc's own tariff/plan optimization, but enough for a reachability warning. If not achievable, the target is clamped to the maximum reachable SoC instead of being silently forwarded to evcc, and a persistent notification explains what was requested vs. what's actually possible. No check (request passed through unchanged) when available kWh or max charging power aren't known yet.

## [0.95.1] - 2026-09-22

### Changed

- **"Ladeplan" panel card now shows current SoC and remaining range**: a new "Aktuell" row (always visible, independent of whether a plan is active) shows the vehicle's current SoC% and `range_estimate` sensor value, so there's context for what target to enter into the form.

## [0.95.0] - 2026-09-22

### Added

- **Manual evcc mode override, scoped to the current session**: new `set_evcc_manual_mode` service (mode selector in the "Automatische Ladesteuerung" panel card) writes a chosen mode (`pv`/`minpv`/`now`) directly to evcc and pauses the profile-based mode/min/target-SoC control the same way the existing manual pause does — but unlike that pause, it resets automatically once the vehicle disconnects (`clear_evcc_manual_mode` also ends it early), instead of needing to be switched back off by hand. Mirrors evcc's own new "Always charge: once" semantics rather than the old persistent pause.
- **Charge plan target as remaining range (km), not just SoC%**: new `set_evcc_charge_plan_range_km` service (with a %/km toggle in the "Ladeplan" panel card) converts a target range in km to the equivalent target SoC% — using the same consumption estimate the "Restreichweite" display already uses (temperature-band-specific where available, else the rolling 30-day average) — then sets evcc's own charge plan exactly as `set_evcc_charge_plan` already does with a direct SoC% input.

## [0.94.2] - 2026-09-22

### Changed

- **Panel mode labels updated to evcc 0.316.0's new naming**: "Nur PV"/"Nur Solar (PV)" → "Smart", "Min+PV" → "Smart + Immer laden", "Sofort (Netz)"/"Sofort" → "Schnell" — matches evcc's own renamed mode wording (`pv`→`smart`, `now`→`fast`/`schnell`) so the panel stays consistent with evcc's own UI. Internal values (`pv`/`minpv`/`now`) are unchanged, only the displayed labels.

## [0.94.1] - 2026-09-22

### Fixed

- **evcc mode control's live-drift detection broke against evcc 0.316.0's "Mode Redesign"**: since that release (out today, our own evcc add-on already auto-updated), evcc's loadpoint state reports `mode: "smart"` instead of `"pv"`, and `"minpv"` no longer appears on the read path at all — replaced by a separate `alwaysCharge` (`off`/`on`/`once`) field. Writing `pv`/`minpv` still works (evcc keeps accepting them as deprecated aliases), but our own read-side comparison (self-heal drift check against evcc's live state, and the panel's live wallbox mode display) compared against the old `pv`/`minpv` strings directly, so every cycle looked like a mismatch — a working-but-noisy state that also lost the actual self-heal capability (it could no longer tell a genuine drift from evcc's own normal echo). New `engine.normalize_evcc_mode()` translates `smart`+`alwaysCharge` back into our `pv`/`minpv`/`now` vocabulary before comparing or displaying; falls through unchanged for older evcc versions that still report `pv`/`minpv` directly.

## [0.94.0] - 2026-09-22

### Changed

- **Equivalent full-cycles sensor's discharge side now uses the Live-SoC ratchet instead of the trip log**: `equivalent_full_cycles_from_totals()` previously summed `|delta_soc|` from logged trips, which silently skips any trip missing a `delta_soc` (e.g. a WiCAN connectivity gap at trip start/end) — the same trip-log completeness gap already fixed for the usage-profile sensors in 0.93.2/0.93.3. Now uses the continuous Live-SoC discharge total (kWh), converted to percentage points via the fixed configured usable-battery-kWh (not the aging-sensitive estimated capacity, so a cycle counts the same over the battery's life) — also more complete going forward, since it captures standby/parasitic discharge between trips that the trip log never tracked at all. The charging side (foreign + home sessions) is unchanged. **Expect a one-time drop** in the displayed value on upgrade: the Live-SoC ratchet only started counting when that feature was introduced, so it doesn't cover the vehicle's earlier trip-log history — accepted deliberately (2026-09-22) as the more-correct baseline going forward, rather than papering over it with an estimated backfill offset.

## [0.93.4] - 2026-09-22

### Fixed

- **Opportunistic PV-surplus target-SoC extension (v0.93.1) could trigger real nighttime grid charging on zero PV**: its `pv_surplus_w` input is derived purely from `-gridPower`, which can stay slightly positive for minutes at a time from pure grid/battery balancing noise alone (production incident 2026-09-21, ~21:13–21:18: 3–13 W of "surplus" with genuine PV production at exactly 0 W, home load fully covered by battery discharge) — the extension can't tell that apart from a real, if tiny, solar surplus, so it raised `target_soc` to 100 and the vehicle charged for several minutes drawing over 1.5 kW straight from the grid, the opposite of its purpose. Now additionally requires real, positive PV production (`pvPower` from the evcc site state) before activating — pure balance noise around zero grid power with zero actual PV output no longer qualifies.

## [0.93.3] - 2026-09-22

### Changed

- **"Nutzungsprofil (morgen benötigt)" and the charge-before-PV recommendation now also use the effective (live-SoC-preferred) profile**: `usage_profile_tomorrow()`/`charge_before_pv_recommended()` were a separate, older advisory feature deliberately left on the plain trip log when the live-SoC profile preference was introduced for the evcc mode control. After unifying `UsageProfileSensor` in 0.93.2, this became the last inconsistency — the same weekday's number could differ between the "Nutzungsprofil" card and this recommendation. Unified per user request, since the live-SoC profile is simply more accurate wherever it has data for a given weekday.

## [0.93.2] - 2026-09-22

### Changed

- **"Nutzungsprofil" sensor now shows the effective (live-SoC-preferred) usage profile, not just the trip log**: it previously always read `usage_profile()` (pure trip-log average per weekday), which the evcc mode control itself had already stopped using per-weekday as soon as live-SoC discharge data became available for that weekday (`_effective_vehicle_usage_profile()`, since a much earlier release) — the panel's most prominent usage-profile sensor was silently showing a value that no longer mattered for the actual charging decisions, confusing to reconcile against the mode-control's own numbers. Now reads the effective profile directly, with a new `quelle` (source) attribute showing per weekday whether `live_soc` or `fahrtenbuch` is currently authoritative. The pure trip-log values remain visible on the separate `usage_profile()`/`*_live_soc_verbrauch_gesamt` sensors as before. `usage_profile_tomorrow()`/`charge_before_pv_recommended()` (a separate, older advisory feature) intentionally still use the plain trip log, unchanged.

## [0.93.1] - 2026-09-20

### Changed

- **Opportunistic PV-surplus target-SoC extension (v0.93.0) now also activates below the wallbox's pure-solar floor**: previously required `pv_surplus_w >= wallbox_min_power_w` to activate at all, which meant a real, sustained but insufficient-for-pure-`pv` surplus late in the day (user example: 1280 W against a 1400 W floor, for 3 hours) got completely wasted — even though the already-existing real-time PV-mode override (v0.89.0) already upgrades `pv`→`minpv` for exactly this case, it couldn't help because the target ceiling itself was never raised. Now activates on any real positive surplus; the existing mode override picks pure `pv` or `minpv`-with-small-grid-top-up as before, so this reuses the same accepted trade-off as the pre-target phase instead of introducing a new one.

## [0.93.0] - 2026-09-20

### Added

- **Opportunistic PV-surplus target-SoC extension**: once the daily usage-profile need is met (evcc mode control already at `pv`), a real, sustained PV surplus large enough for pure-solar charging (≥ `wallbox_min_power_w`) now temporarily raises the written `target_soc`/evcc `limitSoc` to 100 instead of leaving it capped at the profile's actual need — previously any surplus beyond that cap was wasted (exported/into the home battery) even though the vehicle could have taken it, since evcc's own `limitSoc` is a hard ceiling regardless of mode. Solar-only: only ever activates on `mode == "pv"`, never `minpv`/`now`, so it can't trigger grid charging beyond the profile's own need. New `engine.apply_opportunistic_surplus_target()` debounces the activate/deactivate transition with a 5-minute hold time (not a power-band hysteresis like the existing real-time PV-mode override) — production data from 2026-09-19 showed multi-kW surplus swings within a single minute (fast-moving clouds, a home-battery-full event) that a power band alone couldn't filter, and this lever is a real evcc charging-limit change, not just a diagnostic mode value, so unfiltered flapping would mean actual wallbox start/stop cycling. Always on wherever evcc mode control is enabled, no separate toggle. `evcc_mode_control` sensor's `target_soc` reflects the raised value directly; new `ueberschuss_ziel_erweitert_aktiv` attribute shows whether the extension is currently active.

## [0.92.0] - 2026-09-19

### Added

- **`gesamt_autarkie_pct` on `charging_location_breakdown`**: the solar self-sufficiency share of the vehicle's *total* charged energy — home + external combined, not just home charging (the existing `heim.solar_pct` only ever covered home sessions). External charging always counts as 0% solar (charger power mix is unknown), computed from figures already gathered for this sensor (home kWh, home solar %, external kWh) — no new data source. Shown in the panel's "Ladeort-Aufschlüsselung" card (Analyse tab) next to the existing EUR/100km KPI.

## [0.91.0] - 2026-09-19

### Added

- **evcc charge plan (target-time charging) control**: a new, independently usable complement to the automatic mode/SoC control — sets evcc's own charging plan via the new `set_evcc_charge_plan`/`clear_evcc_charge_plan` services (or the new "Ladeplan" panel card), so evcc itself decides *when* to charge (tariff-/PV-optimized) to hit a specific deadline ("80% by 7am"), the same mechanism its own UI's charging plan uses. Solves a case the profile-based mode control doesn't cover — a hard deadline vs. its rolling 1-2 day buffer. Only needs `evcc_host`, no `evcc_mode_control_enabled`. While a plan is active, the automatic mode/SoC control steps back entirely (regardless of whether the plan was set via ev_assistant or evcc's own UI) so the two mechanisms never fight over the loadpoint. New `evcc_charge_plan` diagnostic sensor mirrors the live plan status.

## [0.90.0] - 2026-09-18

### Changed

- **evcc mode control now self-heals against live drift, not just its own write cache**: `_async_apply_evcc_mode_control()` previously only re-wrote to evcc when its own computed recommendation changed compared to the last value *it itself* had written — it had no way to notice when evcc's actual state had silently diverged (e.g. an evcc add-on restart falling back to its own config defaults, discovered live: a Warp3 loadpoint reset to mode `off`/limit 80% after two evcc restarts ~55 minutes apart, while ev_assistant's own record still showed the correct `minpv`/100% it had written 5 hours earlier and therefore never re-asserted it). Left unfixed, this could permanently block the weekly full-charge balancing feature, since the vehicle would never actually reach 100% again. It now also compares against evcc's live loadpoint state (`mode`/`effectiveMinSoc`/`effectiveLimitSoc`) and re-writes whenever either has drifted.

### Added

- **`set_evcc_mode_control_pause` service + panel toggle**: the drift self-healing above means a manual mode/SoC change made directly in evcc's own UI now only survives until the next control cycle (~1 minute), not indefinitely as before — this service (and a matching toggle in the "Automatische Ladesteuerung" panel card) holds off write-back until switched back off, for when a deliberate manual change needs to stick for a while. New `evcc_mode_control` sensor attribute `pausiert` reflects the current state.

## [0.89.0] - 2026-09-18

### Added

- **Real-time PV surplus override for automatic evcc mode control**: a second, faster decision layer on top of the existing usage-profile-based mode (which only re-evaluates roughly once a minute on a day-scale profile). It reacts to the *current* PV surplus (site PV minus grid export, from the already-polled live evcc feed — no extra evcc call) and can upgrade `pv` to `minpv` in real time, never the other way, and only while the usage profile itself still recommends `pv`. Fixes the case where a real but insufficient surplus (e.g. 1200 W against a 1380 W wallbox floor) charges nothing at all in pure `pv` mode and gets fed into the grid unused, when `minpv` would gladly take it. New optional `wallbox_min_power_w` field (evcc/Wallbox step, default 1380 W = 6A × 230V single-phase) plus a 100 W hysteresis band against flapping on a surplus that hovers right at the threshold. Deliberately does **not** count PV currently charging a home battery as "surplus" — that's already put to good use, not wasted, so this can't fight a battery-protection priority set up in evcc itself. `evcc_mode_control` sensor gained `pv_override_aktiv`/`pv_ueberschuss_w` attributes.

## [0.88.3] - 2026-09-17

### Docs

- **Beta-readiness pass ahead of the public launch**: added an honest "Status & Known Limitations" section to both READMEs (and the bundled `custom_components/ev_assistant/README.md`) — active 0.x/pre-1.0 status, disclosure that real-world testing so far has mostly been on one setup (Stellantis vehicle, one evcc version, one wallbox), and the known limitations around SoC signal quality, usage-profile buildup time (no history backfill), and the evcc write control being opt-in. Enhanced the bug report issue template with fields for HACS version, vehicle SoC-reporting behavior, evcc version/write-control status, and wallbox setup, plus a mandatory Diagnostics-download checkbox; the feature request template now asks whether a request is evcc-related.

## [0.88.2] - 2026-09-17

### Changed

- **Weekly full charge panel switch now stays in sync with the options flow**: it previously used a pure runtime override (like the buffer slider), so opening the options flow after flipping it in the panel showed a stale/seemingly-wrong value. It now writes directly into the config entry instead, the same place the options flow itself saves to — at the cost of a brief integration reload on every toggle, an acceptable trade for a switch that's flipped rarely (unlike the buffer slider, which stays a pure runtime override for exactly that reason).

## [0.88.1] - 2026-09-17

### Fixed

- **`set_weekly_full_charge_enabled`/`set_usage_profile_buffer_pct` rejected an explicit `null`**: both services reset their runtime override when the field is *omitted*, but passing it explicitly as `null` (e.g. from a REST call rather than just leaving the field out) failed schema validation with a 400 instead of doing the same reset — `vol.Coerce(float)`/`bool` don't accept `None`. Both now also accept an explicit `null`.

## [0.88.0] - 2026-09-17

### Added

- **Optional weekly full charge for cell balancing**: if enabled and at least a configurable number of days (default 7) have passed since the last time the SoC reached ~100% (98% threshold — many vehicles never report exactly 100%), evcc control now overrides the usual profile-based target with target SoC 100%/mode `minpv` until 100% is actually reached, then resets the counter. A manual full charge counts exactly the same as a triggered one — the tracker doesn't distinguish why 100% was reached, so a manual top-up makes a forced one unnecessary. Toggle is also available directly from the Wallbox card in the panel (runtime override, no integration reload needed), with the interval itself staying a rarer options-flow-only setting. **Scope, stated plainly**: this only ever sets target SoC + mode. It does **not** control *where* the charging power comes from — that's still entirely evcc's own job. "minpv" simply uses evcc's own configured minimum charge power as a floor plus whatever solar surplus is available; a home battery's discharge lockout (if you want one during a forced charge) is an evcc setting you already control there, not something this integration touches.

## [0.87.0] - 2026-09-15

### Added

- **Retroactive vacation correction for the live-SoC discharge tracker**: found in production — the discharge tracker confirms a SoC drop within `VEHICLE_DISCHARGE_CONFIRM_SECONDS` (60s), while `CONF_URLAUB_ENTITY` is only checked at that same moment. If the vacation switch is flipped *during* a trip rather than before leaving (observed live: departure 15:05, switch flipped sometime mid-drive), the tracker had already confirmed and booked the first part of that trip into the normal weekday bucket before the switch caught up — with no way to undo it afterwards. Every confirmed booking is now also logged to `vehicle_discharge_events` (timestamp, weekday, applied kWh — kept for `VEHICLE_DISCHARGE_EVENTS_MAX_DAYS`, not a permanent history like the trip log), and a new service `urlaub_seit` lets you reclassify everything booked from a given timestamp onward as vacation, subtracting it from the affected weekday's total. The nightly rollover's day-counter logic was also hardened: it now tracks which calendar days have already been finally decided (`vehicle_discharge_counted_dates`) instead of re-evaluating the live vacation switch for a day it — or a correction — already resolved, which previously risked re-deciding (and corrupting) an already-corrected day. No automatic trigger for the vacation switch itself — deciding *when* vacation actually started stays outside this integration's scope.

## [0.86.0] - 2026-09-10

### Added

- **Trip log now catches up on delayed SoC reporting at trip end**: found in production data — a trip's recorded `soc_end` freezes whatever SoC value was last known the moment the trip is detected as finished, but the vehicle's SoC sensor often reports the true value only later while parked. A cross-check of 54 real trip-to-trip gaps showed this isn't a time-dependent standby drain (a 5-minute gap and a 20-hour gap showed the exact same ~0.5-1 percentage point discrepancy) — it's the trip's own final SoC arriving late, then vanishing into the gap between trips (credited to neither). A trip is now retroactively corrected if a small (≤1.5 percentage points), later-arriving drop shows up within 24 hours — size, not elapsed time, is what distinguishes a delayed reading from a genuinely new event (a real second trip or standby drain), so the window is intentionally generous while the threshold stays tight. Works whether the trip is still pending confirmation or already logged (`trip_auto_confirm` on). Existing trips are not retroactively touched — this only improves accuracy for trips going forward.

## [0.85.0] - 2026-09-09

### Changed

- **Temperature-band consumption (feeds the range estimate) now weights by distance instead of averaging per-trip ratios**: previously each trip's own kWh/100km figure counted equally toward a band's average, regardless of length — a very short trip (where whole-percent SoC quantization is a much larger *relative* error) distorted the band's number just as much as a long, precise one. It's now sum of kWh divided by sum of km across all trips in the band, which weights naturally by distance and averages out short-trip quantization noise instead of amplifying it. Internal storage format changed (`temp_bucket_totals` now keeps `sum_kwh`/`sum_km` instead of `sum_pct`) — existing accumulated bands are not migrated (the underlying values aren't convertible) and simply rebuild from newly confirmed trips; each band needs its usual minimum of 3 trips again before it's shown.

## [0.84.0] - 2026-09-09

### Fixed

- **Live-SoC discharge tracker could get stuck "pending" indefinitely**: the 0.79.0 confirmation window only re-evaluates when a *new* state-changed event arrives for the SoC entity — if the vehicle simply stops reporting for hours (observed live: 3+ hours with the same value), an already-confirmable drop never got the second look it needed and stayed unbooked the entire time, with the sensor visibly stuck. The existing 60-second periodic check (already used for plug/motor re-detection) now also re-feeds the last known SoC value into the discharge tracker — a pending candidate that's simply been sitting long enough now confirms on the next tick instead of waiting for another live event, still correctly credited to the weekday it was first observed.

## [0.83.0] - 2026-09-09

### Fixed

- **Live-SoC discharge tracker could permanently orphan a day's consumption after a missed nightly rollover**: found live in production — the daily rollover that maintains each weekday's day-count (needed for the average's denominator, see 0.81.0) runs once at 00:05 and has no catch-up mechanism; if Home Assistant happened to be restarting exactly then, that calendar day's count was skipped entirely. Since 0.81.0 split kWh-booking (at confirmation time) from day-counting (at rollover time), a skipped rollover left a weekday's already-booked kWh with no matching day-count (an "orphaned" total that could never average correctly) while the following day's rollover incorrectly picked up a day-count with no kWh at all. The rollover now catches up on every calendar day between the last successful rollover and today, not just "yesterday". The two affected days in the live data were corrected directly.

## [0.82.0] - 2026-09-07

### Added

- **Usage-profile buffer slider on the Wallbox card** (Overview Beta tab): adjust the safety buffer used by the evcc mode/SoC control and the "charge before solar" recommendation directly, without opening the integration's options (which would trigger a full reload of every entity). Dragging the slider commits on release, a small reset button clears it back to the configured value. Implemented as a runtime override (new `set_usage_profile_buffer_pct` service) rather than writing to the config entry's options, specifically to avoid that reload.

## [0.81.0] - 2026-09-07

### Fixed

- **Live-SoC discharge tracker could attribute a whole day's consumption to the wrong weekday**: the 0.79.0 confirmation-window fix (against sensor glitches) introduced a side effect — weekday attribution was still based on "what changed since the last daily rollover", but a confirmation can now be delayed for days (e.g. the vehicle simply not reporting while parked). A drop first observed on Monday but only confirmed on Thursday was being booked entirely onto Thursday, silently corrupting the whole point of a per-weekday profile. Booking now happens immediately at confirmation time, attributed to the weekday the drop was *first observed* (`pending_since`), not the weekday of the confirmation — mirroring how trip-log entries have always used their own start time rather than whenever they happen to get confirmed. The daily rollover itself now only maintains the per-weekday day-count (needed for the average's denominator); it no longer touches the kWh totals.

## [0.80.0] - 2026-09-07

### Added

- **New diagnostic sensor "Live SoC Consumption Total"** (`vehicle_discharge_total`): the live-SoC discharge tracker's lifetime accumulator (`vehicle_discharge_kwh_total`, see 0.76.0/0.79.0) was previously only visible by inspecting the integration's internal storage directly — no entity exposed it at all. Now surfaced as its own sensor, with the per-weekday averages (same data as the internal usage profile) plus the current reference SoC and any not-yet-confirmed drop candidate (`pending_soc`/`pending_since`, see 0.79.0's glitch-confirmation window) as attributes — useful to see live whether the tracker is currently holding back an unconfirmed reading instead of booking it.

## [0.79.0] - 2026-09-07

### Fixed

- **Live-SoC discharge tracker (0.76.0) no longer permanently books brief sensor glitches as real consumption**: a confirmed production incident showed `vehicle_discharge_kwh_total` accumulating 5-15x the actual trip-log consumption on every single day since the feature launched — root cause was the vehicle's SoC sensor occasionally reporting a wildly wrong value for a few seconds (e.g. 68% → 37% → 68% within 2 seconds) before recovering on its own. The original design assumed such a glitch would "cancel itself out" (booked once as a fake drop, then reversed by an equally fake rise on recovery) — that assumption was wrong: a rise only lifts the reference point back up, it never subtracts the earlier bad booking, so every glitch left a permanent, one-way scar in the lifetime total. `vehicle_discharge_update()` now requires a drop to be confirmed by a second, close reading at least `VEHICLE_DISCHARGE_CONFIRM_SECONDS` (60s) after it first appears before booking anything — an isolated glitch that recovers on the very next reading is now discarded entirely, with no effect on genuine standby-drain detection (which by nature persists for minutes, not seconds).
- **Note on existing data**: this fix only prevents *future* glitches from being booked — `vehicle_discharge_kwh_total` and the weekday averages derived from it already contain several days of inflated figures from before this fix. Not corrected automatically (no reliable way to know how much of a given day's booked total was real vs. glitch after the fact).

## [0.78.0] - 2026-09-02

### Added

- **Optional vacation mode (`urlaub_entity`)**: a new optional entity picker (`input_boolean`/`switch`/`binary_sensor`) in the evcc & Wallbox step (setup and options flow) that, while "on", excludes affected days entirely — not counted as zero — from all three weekday usage-profile sources: the trip-log-based profile, the live-SoC discharge profile (0.76.0), and the house usage profile (0.75.0). Exclusion happens at booking time and is frozen on the trip record for later delete/edit, so it can't drift depending on when the vacation switch is toggled afterwards. While active, the automatic evcc mode/SoC control (0.75.0) pauses entirely — no new `now`/`minpv` gets forced, whatever evcc or manual state was already in place stays untouched. The `evcc_mode_control` diagnostic sensor now always exposes an `urlaub_aktiv` attribute (independent of whether the control feature itself is enabled), and the Usage Profile tab shows a small "Urlaub" badge while active. Off by default (no entity configured) — existing behavior is unchanged.
- **Automatic outlier damping for the weekday usage profiles**: a single unusually high day (a one-off long trip, extra home consumption from a visitor, ...) no longer skews a weekday's average for weeks afterwards. Any contribution exceeding 3x the current average for that weekday is clamped down to exactly that multiple, applied consistently at all three ingestion points above. No effect during the initial ramp-up (no average yet for that weekday), and no user-facing setting — purely internal. For trip-log entries, the applied (possibly clamped) value is now frozen on the record itself, so deleting or editing a trip later reverses exactly what was originally booked instead of recomputing against a since-changed average.

## [0.77.0] - 2026-09-02

### Changed

- **Overview (Beta) tab redesigned** (`_buildUebersichtBeta()` — the classic Overview tab is untouched): hero card (this month's cost so far, plus last month's total once known) next to a vehicle SoC row; a wallbox status card that always keeps the same layout regardless of state (charging/connected/not connected — no more swapping rows in/out), showing live-or-last-session solar/grid split, the live evcc mode, and min-/target-SoC limits; KPI row; and, as horizontal proportion bars instead of number tables, a combustion-car comparison and the home/external charging-location breakdown. All in **Away only** mode: the wallbox card and SoC row are replaced by the last confirmed external charge (unchanged from before), the location breakdown stays an AC/DC split (unchanged). Two new design tokens: `--accent-2` (a cyan/petrol accent for vehicle/charging state, kept distinct from the existing `--c-trip` teal and from `--accent`, which stays reserved for savings/CO2/solar) and `--font-mono` (a local monospace stack, no web-font import) for the new number readouts.
- **`evcc_live_attrs()` corrected for vehicle-scoped SoC limits**: `limit_soc` now reads evcc's `effectiveLimitSoc` (falling back to the raw `limitSoc` on older evcc versions), and a new `min_soc` field reads `effectiveMinSoc` — the raw `limitSoc`/`minSoc` loadpoint fields stay at 0/unset whenever evcc manages that particular limit on the vehicle instead of the loadpoint (see 0.75.0/0.76.0's `min_soc_scope`/`limit_soc_scope`), so the old `limit_soc` mapping silently showed 0 in that case regardless of the actually-configured limit. Also adds `connected` (distinct from `charging` — a vehicle can be plugged in without currently drawing power, e.g. paused or already at its target SoC), needed for the new wallbox card's charging/connected/not-connected distinction.
- **Note on scope, for transparency**: a real multi-month spending history (the "Ausgaben über die letzten Monate" bar chart from the original design) was intentionally **not** built in this pass — `cost_periods` only ever tracks the current period plus exactly one completed-previous-period value, no full series. The raw data to derive one exists (external-charge history up to 24 months plus an unbounded archive, evcc's own home-session log) and could be aggregated on the fly without new storage, but that's real new aggregation logic, not something to build silently as a side effect of a visual redesign — left as a follow-up.

## [0.76.1] - 2026-09-01

### Changed

- **Docs**: README logo switched from a relative path to the repo's absolute raw-GitHub URL — HACS and some embedded README viewers render outside the GitHub repo context, where the relative path (`custom_components/ev_assistant/brand/logo.png`) resolved to nothing and the image was simply missing. The absolute URL renders everywhere.

## [0.76.0] - 2026-09-01

### Added

- **Live-SoC-based net discharge tracking for the automatic evcc mode/SoC control**: the usage profile feeding `evcc_mode_control` (see 0.75.0) previously derived its weekday kWh averages purely from confirmed trip-log entries — each trip's own `delta_soc`. For vehicles that only report SoC in coarse whole-percent steps, several short trips in a row often show 0% delta each (too little real discharge to cross a full percentage point within one trip), while the eventual real drop gets reported later, while the car is parked between trips — landing in no trip record at all and silently disappearing from the profile entirely. A new live SoC ratchet (`vehicle_discharge_update()`, same noise tolerance as the existing charge-detection state machine, reusing `noise` from step 5) tracks the vehicle's total net discharge continuously — driving *and* standby drain alike — independent of individual trip records, so nothing gets lost between them. Trip-log entries and their own consumption figures (e.g. `Trip Log Avg Consumption`) are untouched — this only feeds the evcc control's own profile, per weekday, preferring the new live-tracked figure once available and falling back to the existing trip-based one meanwhile (no regression for the very first 1-2 weeks after upgrading, while the new tracker builds up its own history from scratch — it can't be backfilled, no historical SoC log exists to reconstruct from).

## [0.75.1] - 2026-09-01

### Added

- **Automatic evcc mode/SoC control surfaced on the Overview (Beta) tab**: a new "Automatische Ladesteuerung" card (hidden unless the feature — see `evcc_mode_control_enabled`, 0.75.0 — is actually on) shows the currently steered mode (`pv`/`minpv`/`now`, color-coded), min-/target-SoC, remaining today's need with the full PV/house calculation chain as a tooltip, how much of the PV forecast is left over for the car, and when evcc was last actually written. A separate warning row appears if either the min-SoC or target-SoC evcc scope couldn't be determined (see the `evcc_soc_scope_failed` repair issue), without hiding the rest of the card — the mode keeps getting set either way.

## [0.75.0] - 2026-08-31

### Added

- **Automatic evcc mode/SoC control from the usage profile** (opt-in, off by default via the new `evcc_mode_control_enabled` option): instead of only *recommending* whether to charge before tomorrow's solar surplus (unchanged — see `charge_before_pv_recommended`/`usage_profile_tomorrow`), ev_assistant can now actually write evcc's charge mode (`pv`/`minpv`/`now`) and the vehicle's min/target SoC, computed from the same weekday usage profile but looking further ahead (rest of today + tomorrow for the minimum, rest of today + the next two days for the target). Only writes to evcc when the computed recommendation actually changes — never on a fixed schedule — so a manual override made directly in evcc's own UI sticks around until the next real change instead of being silently reverted. Uses `POST` against evcc's REST API (verified against a live evcc 0.314.5 instance during development — its control endpoints reject `PUT` with a 404, despite older evcc docs describing `PUT`). Whether evcc exposes min-SoC and target-SoC per loadpoint or per vehicle is probed **independently for each** and cached separately (`evcc_min_soc_scope`/`evcc_limit_soc_scope`) — recent evcc versions moved min-SoC to the vehicle only while target-SoC remains settable both ways, so a single shared scope (as originally implemented) silently dropped min-SoC updates; if either probe fails, a repair issue (`evcc_soc_scope_failed`) is raised and only that one property is skipped, the mode (and the other SoC value, if its scope works) keep getting set. Vehicle-scoped writes resolve evcc's actual internal vehicle key (e.g. `db:8`) via a new `_evcc_vehicle_api_key()`, not the display title `_evcc_vehicle_key()` returns for the (unrelated) home-charging-session lookup — evcc's vehicle endpoints 400 on the title. New diagnostic sensor `evcc_mode_control` exposes the live computed values (mode, min/target SoC and kWh, PV/house breakdown, both SoC scopes) regardless of whether a write has happened yet.
- **Optional house usage profile** (`home_consumption_entity`, `battery_charge_entity`) for the control above: without it, an optionally configured "PV forecast remaining today" (`pv_forecast_today_remaining_entity` — a new, separate entity from the existing "PV forecast tomorrow" field, for a different time span) would be credited entirely to the vehicle, overstating how much solar surplus is actually left over once the house (and an optional home battery not already counted in the consumption meter) has taken its share. Deliberately kept minimal — just a per-weekday average from a single cumulative energy counter, built up the same way as the vehicle's usage profile (a few days of history before it has any effect, silently 0 kWh until then). New diagnostic sensor `house_usage_profile` exposes it (weekday averages, plus whether a home-consumption entity is configured and whether battery charging is included), and the panel's Usage Profile tab shows it as its own bar-chart card below the vehicle profile — unlike the vehicle chart, it doesn't wait for a full 7 days to show anything, and a not-yet-observed weekday renders as a dashed placeholder instead of a misleading 0 kWh bar.

## [0.74.6] - 2026-08-30

### Fixed

- **Touch scrolling on the panel could freeze mid-gesture on the Companion app (iOS confirmed, likely Android too), needing a new swipe to continue** — regressed by Home Assistant 2026.8, which started wrapping custom panels in its own safe-area padding by default (for notches/status bars). The panel's `:host{height:100%}` flex layout assumes it owns the full viewport itself, and the added wrapper conflicted with that. Panel registration now passes `handle_safe_area=True` (only on cores that support it — the parameter doesn't exist before 2026.8) to opt back out of the wrapper, matching the panel's pre-2026.8 behavior.

## [0.74.5] - 2026-08-30

### Added

- **Pending charge/trip pill + popup on the Overview (Beta) tab**: when a charge or trip is awaiting confirmation, a blinking pill now appears at the top of the tab ("1 offene Fremdladung" / "N offene Fahrten", separately for charges and trips). Clicking it opens a popup with the same confirm/discard cards as the Vehicle tab's "Laufende Erfassung" card, so a pending item can be resolved without leaving the Beta tab.

### Fixed

- **Mouse-wheel / touch scrolling didn't work on any tab's main content area** — only right over the panel's own (thin) scrollbar, or in a narrow strip above the tab content, would actually scroll; the content area itself just sat there. Cross-platform (desktop Chrome, Android Companion App couldn't scroll at all; iOS was unaffected). Root cause: `overscroll-behavior: contain` on the panel's main scroll container (`.main`), added in 0.21.2 to stop an expanded history list's scroll-chaining from bouncing the outer page on mobile — under certain layouts it instead suppressed the container's own wheel/touch scrolling entirely. Removed from `.main`; kept on the expanded history list itself where the original fix still applies.

## [0.74.4] - 2026-08-27

### Changed

- **Panel branding: icon and accent color now match the logo**: the sidebar icon and the panel's own header logo changed from `mdi:car-electric` to `mdi:ev-station`; the panel's accent color (active tabs, primary buttons, SoC bars, chips, vehicle card border, etc. — everywhere the `--accent` CSS variable is used) changed from blue (`#3b82f6`) to the logo's actual green (`#8fbd39`, extracted from `brand/logo.png`). The "Fahrzeug" tab keeps `mdi:car-electric` (reverted after initial rollout). Semantic energy-flow colors (solar green, Fremdladung blue, trip teal) are unaffected — they're independent of the accent variable.

## [0.74.3] - 2026-08-26

### Added

- **Logo**: added a horizontal logo (`brand/logo.png`, `logo@2x.png`) alongside the existing icon for HA brands/HACS display, and a refreshed higher-resolution icon (`icon@2x.png`). The logo now appears at the top of all three READMEs (English, German, integration-folder).

## [0.74.2] - 2026-08-25

### Fixed

- **Savings vs. combustion vehicle drifted even while the car was parked**: the fuel-price average used for the comparison was time-weighted — the currently-active price kept accumulating weight for every second that passed, whether or not the car actually drove, so a fuel price change (or simply time passing) could shift the entire cost comparison retroactively even with zero new kilometers driven. Now weighted by kilometers driven instead (matching how the home electricity price already works, weighted by kWh charged) — the average, and therefore the savings estimate, only moves when the car actually drives. Existing installations get a one-time reset of the accumulator (the old time-weighted history can't be meaningfully converted to a km-weighted one), starting fresh from the current odometer reading; no other data is affected.

## [0.74.1] - 2026-08-23

### Changed

- **Wartung: HU/TÜV edit form no longer shows a km field**: the add form was already preset-aware (HU/TÜV only shows due date + interval, no km field, since 0.73.0) — the edit form for an existing HU/TÜV entry still showed an (always-empty) km field under "Fälligkeit", inconsistent with how it was created. Editing an HU/TÜV entry now shows the same two-field structure as adding one. Internally, maintenance entries now carry a `typ` marker set at creation time (`"tuev"`/`"inspektion"`/`null` for free-form) so the edit form can tell them apart reliably — inferring it from which criteria happen to be set would misclassify a free-form entry that coincidentally has the same field combination. Existing HU/TÜV entries are migrated once, automatically, by exact name match ("HU/TÜV") — Inspektion and free-form entries are untouched and keep showing all fields as before. No data loss: hiding the km field for an HU/TÜV entry omits it from the save request entirely rather than sending an empty value, so a hidden field never clears a stored value (relevant for any HU/TÜV entry created before this update that happens to have a km value set).
- **Wartung: preset shortened from "HU/TÜV" to "HU"**: the add form's preset dropdown, the auto-filled name, and the two in-panel hint texts (empty-state and the "both fields required" hint) now say just "HU" instead of "HU/TÜV". Existing entries created from that preset (name still literally "HU/TÜV") are renamed to "HU" automatically, once — but only entries recognized as HU via the `typ` marker above; a free-form entry that happens to be named "HU/TÜV" without being HU-preset-created, or an HU entry the user already renamed to something else themselves, are both left alone.

## [0.74.0] - 2026-08-23

### Changed

- **evcc: direct addon access instead of the evcc_intg integration**: EV Assistant now talks to the evcc add-on's own REST API (`/api/state`, `/api/sessions`) directly instead of reading entities auto-discovered from the `evcc_intg` integration. This removes a fragile naming-guess heuristic (loadpoint-prefix/`configvehicle` entity-ID matching, which could silently break on a loadpoint rename or an evcc_intg version change) and drops the evcc_intg runtime dependency entirely — evcc_intg can now be removed without affecting EV Assistant. The evcc step in the config flow now asks for the evcc host (e.g. `http://192.168.178.1:7070`, optional — without it, evcc-derived fields simply stay unavailable, exactly as when evcc_intg wasn't installed before) instead of showing nothing and discovering ~18 entity IDs silently in the background; a new intermediate step appears only if evcc manages more than one charge point, to pick which one belongs to this vehicle. The panel's live overview values (charge power, mode, SoC, tariffs, PV/grid/battery power, session stats) now come from a single `evcc_live` attribute on the home-kWh sensor instead of ~18 separate evcc_intg entities, and the home-charging logbook is fetched through EV Assistant's own websocket command instead of evcc_intg's. As a side effect, the home-kWh/home-cost per-vehicle figures (previously evcc_intg's own "extended vehicle data" statistic, often unavailable) are now derived from evcc's session log directly and available whenever evcc has any charging history for the vehicle.
- **Migration for existing installations**: on first load after updating, the old (now-unused) evcc_intg-discovered entity-ID config keys are removed automatically. No other settings are affected — existing installations keep working exactly as before evcc-wise (evcc fields simply stay unavailable, matching the "evcc_intg not installed" case that already existed). **Action required to keep evcc data flowing**: open the integration's Configure dialog (Settings → Devices & Services → EV Assistant → Configure) and go through to step 3/9, "EV Assistant - evcc & Wallbox" — enter the evcc add-on's host there (e.g. `http://192.168.178.1:7070`) and finish the wizard (the rest of the steps just keep your existing values). No entities to re-map, no data lost by skipping this — it's a one-time addition of a single field.

## [0.73.1] - 2026-08-22

### Changed

- **HU/TÜV form: month-only due date, stricter validation**: "Festes Fälligkeitsdatum" is now a month/year picker (`<input type="month">`) instead of a full day picker, everywhere it appears (add form, all presets, and each item's edit form) — HU/TÜV is due by end-of-month, not a specific day, and no other use of this field in the feature needs day precision either. The panel stores it as the *last* day of the chosen month (not the first), since `wartung_status()` treats it as a literal deadline — storing the first day would make the item look overdue for the entire month. Existing items with a full exact date keep working unchanged (nothing to migrate — the day is simply irrelevant to the calculation and gets truncated for display); the next time such a field is actually re-saved through the panel, it silently normalizes to the new end-of-month convention. No service/engine change — `festes_datum` is still a plain date string at the API level.
- **HU/TÜV form: field order and required fields**: the due date now comes before the interval field (previously reversed), and both are now required together for this preset specifically — stricter than the general "at least one of km/interval/date" rule, since a HU/TÜV item without both a known date *and* a recurrence interval can't auto-advance itself when marked done. The Kosten field is removed from the HU/TÜV preset's fields (still present for Inspektion and free-form items).

## [0.73.0] - 2026-08-22

### Changed

- **Wartung: Zeit-Intervalle jetzt in Monaten, mit echter Kalenderarithmetik**: time-based maintenance intervals are now entered and stored in months (`zeit_intervall_monate`) instead of days, and due dates are computed with real calendar-month arithmetic (`engine.add_months()`) rather than a fixed 730-day-style approximation — e.g. Jan 31 + 1 month lands on Feb 28 (or 29 in a leap year, correctly clamped to the target month's actual length), and 24 months from a given month lands on the same month 2 years later. Existing items with the old `zeit_intervall_tage` are migrated once on upgrade (rounded via a 30.44-day month average — exact for the old built-in presets' 730 days, which becomes exactly 24 months, approximate for any custom day count entered by hand — days genuinely don't map onto calendar months exactly).
- **Wartung: marking a fixed-date item done now advances its due date**: an item with *both* a fixed due date and a month interval (the HU/TÜV pattern: a known next appointment that also recurs) now has that fixed date automatically advanced by the interval when marked done — counted from the actual completion date, not the old due date. This is a deliberate choice: completing it early pulls the next due date forward too, rather than preserving the original once-booked rhythm. A fixed date with no interval (a genuine one-off) is untouched, same as before.
- **Wartung: presets reduced to HU/TÜV and Inspektion**: the other four (seasonal tire change, cabin filter, brake fluid, tire age) are removed from the preset dropdown — they were generic rules of thumb more than genuinely useful defaults. This only affects the *selection list*; any existing item created from a removed preset is untouched (presets are only read once, at creation time, never referenced afterward). The add form now also shows only the fields each preset actually uses (HU/TÜV: fixed date + interval; Inspektion: km interval + interval + last service; no preset: everything), instead of one flat, undifferentiated row of 8 fields.
- **Wartung: per-item reminder override**: each item can now optionally override the global "due soon" warning window — in months for the time-based side, in km for the km-based side — instead of always using the one global default for every item. Falls back to the global default when unset.
- **Wartung: add/edit forms restructured into labeled groups**: Grunddaten, Fälligkeit (with an explicit "at least one required, earliest wins" hint), Letzter Service, Erinnerung, and Kosten, replacing the flat field row from 0.72.0.

## [0.72.0] - 2026-08-22

### Changed

- **Wartung: km-Rest bei kombinierten Fälligkeitskriterien sichtbar**: a maintenance item with more than one criterion (e.g. "every 20,000 km OR every 730 days") only showed the days-based countdown in the list; the km side was invisible unless it happened to be the winning criterion. The row now leads with the earliest-due criterion ("zuerst fällig: in 313 Tagen (1.7.2027)") and, whenever a km interval is also configured, adds a second line with the actual remaining distance and target ("noch 4.200 km bis 20.000 km") — no duplicate line when km is the only known criterion. No engine change was needed for this — `engine.wartung_status()` already returned `rest_km` alongside a winning non-km criterion; the panel just wasn't showing it.
- **Wartung: Formular in Gruppen statt einer flachen Feldreihe**: the add form (and the per-item edit form) is now split into labeled sections — Grunddaten (Vorlage + Name, with a hint that picking a preset only pre-fills fields below), Fälligkeit (the three interval fields, with an explicit "at least one required, earliest wins" hint), Letzter Service (km + date paired), and Kosten — instead of 8 same-looking fields in a row. Save/Cancel moved to their own row at the end. The edit form now also disables Save when clearing all three criteria would leave none (previously only enforced server-side, silently doing nothing on click). Groups collapse to a single column on narrow screens. No service/data model change — layout and validation hints only.

## [0.71.4] - 2026-08-22

### Changed

- **Scroll arrow buttons refined once more**: now a small rounded square with a thin border, using the same text color as the tab labels (and the same hover color shift). Purely cosmetic, no behavior change.

## [0.71.3] - 2026-08-22

### Fixed

- **Scroll arrow buttons didn't match the tab bar's design**: the chevron buttons added in 0.71.2 reused the small bordered/boxed icon-button style from list-row actions (edit/delete), which looked out of place next to the flat, borderless tabs. They're now styled to match the tab bar itself — no border/background, full appbar height, same hover color transition as the tabs.

## [0.71.2] - 2026-08-22

### Changed

- **Tab bar / vehicle-switch bar scrolling now uses arrow buttons**: the mouse-wheel scrolling added in 0.71.1 worked but felt unnatural as the only way to reach hidden tabs. Both bars now show a left/right chevron button whenever they actually overflow (hidden again once scrolled all the way to that end, and entirely absent when everything already fits), scrolling by a chunk with a smooth animation on click. Mouse-wheel scrolling over either bar still works as well. Panel-only, no data change.

## [0.71.1] - 2026-08-22

### Fixed

- **Tab bar not scrollable on desktop**: the top tab bar and the (2+ vehicle) vehicle-switch bar scroll horizontally on overflow, but the scrollbar is intentionally hidden and a desktop mouse only produces vertical wheel scroll — with more tabs than fit (now 8, since the Wartung tab), there was no way to reach the hidden ones with a mouse (touch/trackpad swipe already worked). Vertical wheel input over either bar now scrolls it horizontally when it has overflow. Panel-only, no data change.

## [0.71.0] - 2026-08-22

### Added

- **Vehicle maintenance tracking ("Wartung")**: a new "Wartung" panel tab and 4 services (`add_maintenance`, `edit_maintenance`, `delete_maintenance`, `mark_maintenance_done`) for tracking recurring maintenance items (HU/TÜV, inspection, seasonal tire change, brake fluid, ...) per vehicle. Each item can have a km interval, a time interval (days), and/or a fixed due date — any combination, and whichever comes due first decides the status ("OK" / "due soon" / "overdue"), shown as a colored indicator plus "due in X days"/"in Y km". Optional presets (`tuev`, `inspektion`, `reifenwechsel_saisonal`, `innenraumfilter`, `bremsfluessigkeit`, `reifenalter`) only pre-fill the add form's fields as a starting point — every value stays freely editable, and the intervals themselves are common defaults, not manufacturer-specific figures. A new `wartung_faellig` sensor exposes the count of due/overdue items plus the full list as an attribute, and an opt-in notification (like the leasing-budget one) fires once when an item newly becomes due or overdue, without repeating on every check while the status doesn't improve.
- **Honesty about the km-based due date**: when only a km interval is set (no fixed date), the "due in X days" figure is a *projection* based on the vehicle's recent driving pace (rolling 30-day average) — it shifts as driving pace changes and is not an exact date, unlike a fixed-date or already-logged last-service date. If driving pace is unknown (e.g. right after setup), the km criterion is compared by distance only ("due in X km"), without a projected date.

## [0.70.3] - 2026-08-22

### Fixed

- **Vehicle card ignored the charging mode**: the mode switch (0.60.0) made the Overview tab mode-aware, but the Vehicle tab's charge/cost charts, solar-share chart, and the Home Charging/External Charging cards still always showed both, regardless of the configured mode — a "home only" setup saw a meaningless external-charging card (and vice versa for "away only"), with data that conceptually doesn't exist in that mode. The Vehicle tab now hides what doesn't apply, matching the Overview tab: "home only" drops the External Charging card and its chart legend/row; "away only" additionally drops the Home Charging card and the solar-share chart entirely (solar only ever applies to home charging). "Mixed" (the default) is unchanged. Panel-only, no sensor/data change.

## [0.70.2] - 2026-08-20

### Fixed

- **External charge history displayed out of chronological order**: the `historie` attribute (feeding the panel's charge history list) reflected storage/confirmation order instead of the actual charge time (`start_ts`) — a manually logged or later-confirmed charge could show up in the wrong position relative to other charges, even though its displayed date was already correct. Now sorted by `start_ts` descending (falling back to `erfasst_ts` for the rare entry missing it), matching how the trip log is ordered. `native_value` (e.g. `last_cost`) is unaffected — it intentionally still reflects the most recently *confirmed* entry, not the chronologically latest one.
- Applied the same fix to the trip log's `fahrtenbuch` attribute: `edit_trip`'s optional `start_ts` correction didn't re-sort the list either, so a corrected trip could likewise end up in the wrong position.

## [0.70.1] - 2026-08-20

### Changed

- **Test coverage for the HA wiring layer**: `engine.py`'s pure logic has had a thorough pytest suite for a while, but `coordinator.py`/`config_flow.py`/`__init__.py` (Home Assistant setup, config/options flow, storage, entry lifecycle) had none. Added `pytest-homeassistant-custom-component` as a test-only dependency (`requirements_test.txt`) and a new `tests/ha/` suite covering: `_carry_forward()` not losing evcc/wallbox config across a `nur_auswaerts` mode switch and back; `_migrate_lifetime_baselines()` backfilling identical totals from an existing installation's history and staying idempotent on a second run; the fahrten/history archiving roundtrip (entries move to the archive, never vanish, `export_fahrtenbuch`/`import_fahrtenbuch` still see them, cumulative metrics stay unchanged); and the config-entry lifecycle (setup creates the coordinator/entities, unload cleans up `hass.data` without a `KeyError` and flushes a pending debounced save). Pure test hardening — no behavior change, and no impact on the shipped integration (the new files live outside `custom_components/ev_assistant/`, so they're not part of the HACS release). CI gained its first pytest job (`.github/workflows/validate.yml`), running both the existing engine suite and the new one together.

## [0.70.0] - 2026-08-20

### Added

- **Trip log / charge history archiving**: `fahrten` (trip log) and `history` (external charges) used to grow without bound (documented in `diagnostics.py` since v0.20.1) -- over several years of leasing this inflated both the frequently-saved `.storage` file and every uncached full scan. Entries older than `FAHRTEN_MAX_MONATE`/`HISTORY_MAX_MONATE` (`const.py`, default 24 months each) are now moved daily into a separate, unboundedly-growing archive file -- never deleted. `export_fahrtenbuch` merges the archive with the current list, so the CSV export stays complete; a repeated `import_fahrtenbuch` also checks the archive for duplicates so re-importing doesn't create dupes for already-archived trips.
- **Guarantee**: savings, €/100km, total kWh/cost, equivalent full cycles, the AC/DC and provider breakdowns, and the consumption-by-temperature-band/weekday averages stay *exactly* unchanged by archiving -- as of this version they're computed from running lifetime totals (maintained incrementally on every add/edit/delete) instead of scanning the full list, so trimming old detail entries can no longer affect them. On upgrade, these totals are backfilled once from the existing history before the first archiving run, so nothing is lost for existing installations either.
- What's honestly affected: no data is lost (see above), but after archiving, the "full" trip/charge list exposed via entity attributes (`fahrtenbuch`/`historie`) and rendered in the panel only shows the last `FAHRTEN_MAX_MONATE`/`HISTORY_MAX_MONATE` months -- use the `export_fahrtenbuch` service for the complete record. Two intentionally accepted, purely cosmetic approximations, neither affecting any total/average shown anywhere: a provider's display casing (e.g. "EnBW" vs. "enbw") can fall back to an older spelling if the single most recent charge for that provider is later deleted, until the provider is used again; the PV-charging weekday profile (`usage_profile`) still estimates trips with no SoC data using the CURRENT lifetime average consumption (same behavior as before), not the value that was current at the time of that specific trip.

## [0.69.1] - 2026-08-19

### Changed

- **"Verteilung nach Anbieter" card refinement**: each provider row now leads with its share of the total (%) instead of the raw kWh/EUR figure, with the raw total and the average price per kWh shown as a smaller secondary line underneath. The bar itself now spans the card's full width below the label/percentage line instead of being squeezed between them. Panel-only, no backend/data change.

## [0.69.0] - 2026-08-19

### Added

- **Provider tracking for external charges ("Anbieter")**: `log_charge`/`edit_charge` gained an optional `anbieter` field for the charging network/operator name (e.g. "EnBW", "Ionity", "Aral pulse") — free text, not a fixed catalog. The panel's manual-entry form, the pending-charge confirmation card, and the history edit form all suggest previously used names (typing anything else still works), and a set provider shows as a 🏢 badge in the charge history. This is deliberately a *different* thing from a charging card (`karte_id`, added in 0.67.0): a charging card is what you paid with, the provider is where you charged — a charge can have either, both, or neither, tracked completely independently.
- New `anbieter`/`bekannte_anbieter` attributes on `charging_location_breakdown`: a breakdown by provider (kWh, cost, count, shares, €/kWh), matched case-insensitively so "EnBW"/"enbw" merge into one bucket, with charges missing a provider grouped under "Unbekannt" rather than dropped. As with the home/external split, Ladekarten base fees are **not** split across providers — a subscription fee isn't tied to one charging session. `bekannte_anbieter` is the distinct provider list (most recently used first) that feeds the panel's suggestions.
- New "Verteilung nach Anbieter" card in the Analyse tab, using the existing horizontal-bar style — shown once at least two provider buckets exist (a single bucket, e.g. everything under "Unbekannt", says nothing) and hidden entirely in **Home only** mode, where no external charging happens.

## [0.68.0] - 2026-08-19

### Added

- **Charging card price tiers**: some providers offer a reduced introductory monthly fee for the first few months, then raise it to the regular price. Charging cards now track a list of fee tiers (each with its own start date) instead of a single flat fee — the accrued cost is calculated piecewise per tier, so a price change is reflected exactly from the date it took effect, not applied retroactively to earlier (cheaper) months. Existing cards with a single fee keep working unchanged (read as a one-tier list automatically).
- Two new services: `add_ladekarte_preisstufe` (add or correct a fee tier by date) and `delete_ladekarte_preisstufe` (remove one again). The earliest tier can't be deleted — a card always needs at least one known fee. `edit_ladekarte`'s `monatliche_gebuehr` now corrects only the earliest tier (fixing a typo at setup) — an actual price change goes through `add_ladekarte_preisstufe` instead, since editing an ambiguous "the fee" wouldn't say which tier is meant once there's more than one.
- The panel's Ladekarten tab shows each card's current fee plus its price history, with a small form to add a new tier ("Preisänderung") and a delete action per tier (except the earliest).

## [0.67.0] - 2026-08-19

### Added

- **Charging card management ("Ladekarten")**: track subscription cards from external-charging providers with a monthly base fee (e.g. an ADAC e-Charge card), independent of individual charges. New "Ladekarten" panel tab (always visible, shows a plain empty-state hint until at least one card exists) to add/edit/delete cards. Three new services: `add_ladekarte`, `edit_ladekarte`, `delete_ladekarte`.
- The accrued base fee (active days since the card's start date ÷ an average 30.44-day month × the monthly fee — a deliberate approximation, since real billing happens in monthly jumps, not continuously) now automatically flows into the vehicle's overall external-charging cost: savings vs. combustion, EUR/100km, and the cost_day/week/month/year sensors. It deliberately does **not** affect the per-kWh price shown for external charging or the home/external cost split — a subscription fee isn't tied to any specific kWh or charging location, and blending it in would distort both. New sensor `ladekarten_kosten` (unknown without any card configured).
- `log_charge`/`edit_charge` gained an optional `karte_id` to note which card was used for a given charge — purely informational, shown as a badge in the charge history, has no effect on any cost calculation. Available as a dropdown in both the manual-entry and edit forms once at least one card exists.

## [0.66.2] - 2026-08-19

### Added

- **kWh Today/Week/Month/Year on the Vehicle card**: the "Kosten" column now also shows the new `kwh_day`/`kwh_week`/`kwh_month`/`kwh_year` sensors (added in 0.66.0) side by side with the existing cost figures, renamed to "Kosten & kWh". Panel-only change, no backend/logic change.

## [0.66.1] - 2026-08-18

### Added

- **Icon attribution**: the app icon is based on the "ev-station" glyph from Material Design Icons (Pictogrammers, Apache License 2.0), placed on a custom hexagon tile — was missing any attribution until now. Added `custom_components/ev_assistant/brand/NOTICE` plus a Credits/Danksagung section in both READMEs. Docs only, no code/logic change.

## [0.66.0] - 2026-08-18

### Added

- **kWh period sensors and month-over-month comparison**, completing the Beta Overview hero that previously had to omit both: new `kwh_day`/`kwh_week`/`kwh_month`/`kwh_year` sensors (combined home + external kWh since setup, minus that period's baseline — the same pattern as the existing `cost_day`/`cost_week`/`cost_month`/`cost_year` sensors), plus a new `differenz_vorperiode` attribute on both the cost and kWh period sensors, showing the just-completed period's total once a rollover has happened (e.g. last month's full cost/kWh, visible starting this month). Missing on the very first period after setup or after updating to this version — no guessed value. The Beta Overview tab's hero card now shows "X kWh this month · Δ ±Y EUR vs. last month" underneath the cost figure, each part shown only when actually available. Classic Overview tab is untouched.

### Changed

- **Performance: `charging_location_breakdown`/`ac_charging_kwh`/`dc_charging_kwh`/`leasing_km_vor_ruecklauf` no longer compute their underlying data twice per state read.** Each of these sensors' `native_value` and `extra_state_attributes` called the same coordinator calculation independently — up to 6 calls per update cycle across the three charging-location sensors, 3 for leasing (including the leasing-notification check). No visible value change, same freshness as before: `leasing_stats()` now caches its result per coordinator update (safe — an odometer/date/trip-log/contract-identity cache key covers everything it reads, and any config change already triggers a full coordinator reload); `charging_location_stats()` deliberately stays uncached — verified that home kWh/cost update on every single home-charging power sample, independent of any existing version counter, so a version-keyed cache would freeze the charging-location breakdown for the entire duration of an active home charge. Its three consuming sensors instead compute it once per actual coordinator update via a `_handle_coordinator_update()` hook, cutting redundant calls from 6 to 3 per cycle without any staleness risk.

## [0.65.0] - 2026-08-17

### Added

- **New "Übersicht (Beta)" tab**, parallel to the existing Overview tab (which stays unchanged as the default) — an alternative dashboard layout for comparison, before it eventually replaces the classic one in a separate step. Built entirely from already-existing sensors/attributes, no new calculation logic: a "Kosten diesen Monat" hero card, KPI tiles (EUR/100km, savings vs. combustion, CO2 saved), a bar chart of spending over time (day/week/month/year), a cost/CO2 comparison, and the charging-location breakdown. Mode-adaptive: in "Nur auswärts" mode the status card shows the last confirmed charge instead of a live wallbox status, and instead of the home/external charging-location breakdown only the AC/DC split of external charging is shown (marked as an estimate). Cards/rows for values that don't apply are omitted entirely rather than shown empty or as 0.
- Two values (kWh this month, change vs. previous month) don't exist in the backend as their own period sensors (only cost and odometer periods are tracked) and were deliberately not newly calculated, to stay pure frontend logic — the hero and KPI row therefore only show the values that actually exist.

## [0.64.0] - 2026-08-17

### Fixed

- **A grossly underestimated charging power no longer overrides a clear SoC delta.** Field case: a detected external charge from 42% to 100% SoC (58 percentage points, plausibly ~26 kWh) was estimated at only 2.45 kWh — a factor of 10 too low. Cause: `ChargeDetector._energy()` unconditionally preferred the energy integrated from reported charging power as soon as any positive value existed at all, regardless of how large and plausible the SoC delta was. With coarse/gappy telemetry (e.g. the Stellantis app reports power and SoC only rarely and irregularly), `_integrate_power()` integrates linearly between two randomly available data points — if both happen to be low (e.g. shortly before charging starts and after the charge curve has tapered off), the genuinely high charging phase in between is completely missed.
- The SoC-based estimate is now always computed too, as soon as an SoC delta exists, and compared against the (battery-kWh normalized) power-based estimate. If the power estimate falls below 60% of the SoC estimate (`IMPLAUSIBLE_POWER_RATIO`, a new internal tunable in `const.py`), it's considered implausibly low and the SoC estimate is used instead — made visible via the new `energy_source` value `"soc_power_implausible"`, so diagnostics/history show why the power reading wasn't used. If power is at or above the SoC estimate, the previous behavior is preserved exactly — even when the SoC reading is coarse and the power reading is the more reliable, higher source, nothing gets overwritten.
- Additionally, `_integrate_power()` no longer bridges gaps of more than one hour (`MAX_POWER_GAP_S`) between two power readings linearly, but discards the contribution for that span instead — a gap that long isn't a reliable basis for assuming a given power level throughout. Only affects genuine outages/very infrequent reporting; normal reporting intervals (e.g. every 15-20 min) are unaffected.
- **Remaining limitation**: both estimators are still imperfect even with this check in place — the SoC estimate depends on the configured usable capacity (nameplate, not the actual, aging-dependent capacity), and the power estimate remains inaccurate below the 60% threshold with persistently gappy telemetry, with no third, independent source to correct it. The check only prevents a *clearly* too-low power reading from overriding a plausible SoC estimate — it doesn't make either estimate more accurate on its own.

## [0.63.1] - 2026-08-17

### Changed

- **AC/DC external-charge classification: diagnosed the underlying data, limitation now documented instead of implicit.** Checked what `dauer_min` is actually derived from in every case: for automatically detected charges it's already the pure charging-window duration (the detector ends the measurement at the last confirmed SoC/power rise, not at the later finalization — any idle time afterwards doesn't count). For manually logged or subsequently corrected charge end times, however, the duration comes from a freely entered timestamp in the panel that was previously just labeled "Ende" — if someone enters the unplug time there instead of the actual charge-end time, the resulting average power comes out too low and a genuine DC charge can be misclassified as AC. There's no more precise stored value for this case, so nothing is guessed — instead, the limitation is now named in `ac_dc_breakdown()`'s docstring and the classification is explicitly documented as an estimate. The 22 kW threshold stays unchanged, since the bias only ever runs one direction (DC→AC, never the reverse) and comes from the data entry, not from where the threshold sits.
- The two affected form fields are now labeled **"Ladeende (nicht Abstecken)"** instead of just "Ende" (manual entry and correction of an external charge), to avoid this mix-up at the source.
- The "Fremdladung nach AC/DC" section of the charging-location breakdown on the Analyse tab now itself notes that this is an estimate derived from average power, not a direct AC/DC measurement.

## [0.63.0] - 2026-08-16

### Added

- **AC/DC breakdown for external charging**: the "Ladeort-Aufschlüsselung" (charging location) analysis now splits external charges into AC and DC, alongside the existing home/external split. There's no direct AC/DC signal anywhere in the data, so it's derived from the average power per charge (kWh ÷ duration) against a 22 kW threshold — realistic 3-phase AC charging can't exceed that. Charges missing kWh or duration (e.g. a fully manual entry without an end time) are excluded rather than guessed. Shown on the Analyse tab's Ladeort-Aufschlüsselung card, and available via the `ac_dc` attribute on `charging_location_breakdown`.
- **Two new sensors**, `ac_charging_kwh` and `dc_charging_kwh`: the AC/DC-classified kWh of external charging as first-class sensor states (`state_class: total`), with cost/count/price/share as attributes — for direct dashboard/automation use without needing an attribute template.

## [0.62.0] - 2026-08-16

### Fixed

- **A large SoC jump while "confirmed unplugged" is no longer silently discarded as regenerative braking.** Found live: a vehicle's telemetry (SoC + plug sensor) went unavailable for ~4 days; when it reconnected, the SoC had jumped 39 points in one sample and the plug sensor happened to read "unplugged" at that instant (the car had been charged and unplugged again in the meantime) — the detector treated the whole thing as regen and never flagged a charge. Regenerative braking realistically can't move SoC more than a few points in one gap, so a jump of 15 points or more while confirmed unplugged is now treated as a charge that was missed during a detection gap and starts a session anyway, instead of just moving the anchor and discarding it. Smaller jumps (genuine regen) are unaffected — this only changes behavior at a threshold no legitimate regen event should ever reach.
- This doesn't recover charges already missed before this update (the detector's internal state has already moved on) — those can be added retroactively via the new manual-entry form (see 0.61.0) if you still know the values.

## [0.61.0] - 2026-08-16

### Added

- **Manually log an external charge from scratch**: `log_charge` already supported creating a standalone entry without a detected pending charge, but the panel had no form for it. There's now a "Manuell erfassen" button in the External Charging card's history section, opening a form for start/end time, kWh, price, SoC start/end, and the optional start/blocking/time fees — useful for a forgotten charge, or for anyone whose setup doesn't reliably auto-detect external charging in the first place (e.g. no SoC entity delta pattern to key off of).
- `log_charge` gained `end_ts` and `soc_start`/`soc_end` parameters for this case: `end_ts` combines with `start_ts` into the session duration, `soc_start`/`soc_end` combine into `delta_soc` — both computed the same way `edit_charge` already did for corrections. Only effective for a genuinely standalone entry; a confirmed detected charge keeps using its own measured duration and SoC values, same as before.

## [0.60.0] - 2026-08-16

### Added

- **Charging mode**: a new setup step (step 2, right after vehicle details) lets you tell EV Assistant how you actually charge — **Home only**, **Mixed** (the default), or **Away only**. It's purely a visibility switch, not a calculation change: engine.py doesn't know or care about it, a pure external charger is simply the case where the home-charging numbers are 0. In **Away only** mode, the evcc/wallbox and charge-power setup steps are skipped, and the Overview panel tab shows only what's actually relevant to a pure external charger (spending over time, total kWh/cost, EUR/100 km, combustion-vehicle cost/CO2 comparison) instead of the home/PV/evcc flow diagram and cards, which would otherwise sit there empty or show a trivial "100% external" split.
- **Existing installations are unaffected**: there's no stored value for this on installations from before this version, and everywhere that reads it treats a missing value as **Mixed** — identical to how the integration already behaved. No migration, no version bump on the config entry; it's a plain default-on-read, the same pattern already used for every other optional setting in this integration.
- **Switching modes never deletes data.** Changing to "Away only" only stops showing/using the home-related steps and cards — any evcc/wallbox values you'd already entered stay exactly as they were in storage. Switching back to "Mixed" or "Home only" brings those steps back pre-filled with whatever was there before you switched away. Verified by hand: set up evcc/wallbox values, switch to "Away only" and back through the options flow, confirm the values survived untouched.

## [0.59.0] - 2026-08-16

### Added

- **Blocking fee and time fee for external charging**: alongside the existing start fee, `log_charge`/`edit_charge` now accept an optional `block_fee` (e.g. for overstaying after charging finished) and `time_fee` (for networks that bill by charging duration instead of/alongside kWh) — kept as three separate fields since a single receipt can list several of them at once. Each shows as its own line in the trip/charge history next to the price, and all three add into the total cost the same way the start fee already did.

## [0.58.0] - 2026-08-15

### Changed

- **Trip history now shows kWh/100km alongside the absolute kWh figure**. Each trip in the trip log only showed its total consumption for that trip (e.g. "4.0 kWh" for a 25 km trip) with nothing indicating it wasn't a per-100km rate — easy to misread as one. Now both numbers are shown side by side (here: "4.0 kWh" and "16.0 kWh/100km").

## [0.57.1] - 2026-08-15

### Fixed

- **Push/email notifications for external-charge and trip detection weren't arriving at all** — neither the mobile push nor the email. `notify.send_message`'s current schema only accepts `message`/`title`; the extra `data` payload these two notification types sent (an actionable "Enter" button, a tag, `persistent: true`) is no longer accepted at all, and made the *entire* service call fail with a 400 before it reached any target. SoC-threshold and leasing-budget notifications were unaffected since they never sent `data`. The action button and tag-based replacement/grouping for these two notification types are gone as a result — the persistent in-HA notification (Settings → Notifications) still carries the same information and is unaffected.

## [0.57.0] - 2026-08-15

### Changed

- **Global vehicle switcher for multi-vehicle setups**. If you have more than one vehicle configured, the picker to switch between them used to live only inside the "Fahrzeug" tab, even though it silently affected every other tab (Übersicht, Nutzungsprofil, Analyse, Leasing) too — there was just no visible way to change vehicles from those tabs. It's now its own row above the tab bar, always visible, and switching vehicles now fully rebuilds whichever tab you're currently looking at instead of only the "Fahrzeug" tab. Renamed that tab from "Fahrzeuge" to "Fahrzeug" (singular) to match — it shows one vehicle's details, the switcher (not the tab) is what handles multiple. With only one vehicle configured, nothing changes: no switcher row, no extra space, panel looks exactly as before.

### Fixed

- **Config flow could fail on a brand-new vehicle at the notifications step.** `DEFAULT_NOTIFY_EVENTS`/`DEFAULT_SOC_THRESHOLDS` were tuples (intentionally, to avoid a shared mutable default across config entries), but the multi-select fields backing them require a list, and reject a tuple outright — surfaced while testing the vehicle switcher above with a freshly added second vehicle. In practice this never affected the real setup wizard in a browser (the form always submits an explicit list, even for pre-checked defaults), only a fully scripted/automated flow submission — but it's now fixed regardless.

## [0.56.0] - 2026-08-15

### Changed

- **Leasing tab: more context, clearer labels**. Live testing of 0.55.0's leasing tracker showed the tab wasn't self-explanatory enough on its own, so it now also shows: the contract's start/end date and how many days have elapsed vs. remain, the odometer reading at contract start, the total included mileage, kilometers driven since contract start, the target-to-date, kilometers still allowed until contract end, and — if configured — the per-km overage price and/or underage credit price. The ambiguous "Tempo" label is now "Ø km/Tag", and the two projection columns are labeled "Linear — Ø seit Vertragsbeginn" / "Rollierend — Ø letzte 30 Fahrtage" instead of the previous shorthand. The progress bar now shows the actual odometer progress against the total included mileage (e.g. "235 von 700 km, 33.6 %") with a marker for where the linear plan says you should be today, instead of an abstract pace percentage.
- `sensor.<vehicle>_kilometerbudget_vor_rucklauf` now also exposes the raw contract inputs as attributes (`vertrag_start_km`, `vertrag_start_datum`, `vertrag_end_datum`, `vertrag_inkl_km`, `preis_mehr_km`/`preis_minder_km` if set) and a new `resterlaubte_km` (kilometers still allowed until contract end, independent of remaining days) — so the panel (and anything else reading the sensor) doesn't need to look up the config separately.

## [0.55.0] - 2026-08-15

### Added

- **Leasing mileage budget tracker**: new optional setup step ("Leasing-Kilometerbudget") lets you enter your contract's starting odometer reading, start/end date, included total mileage, and (optionally) a per-km price for overage and/or credit for underage. Purely additive — leave it empty and nothing changes: no new sensor state, no panel content. Once configured, a new `sensor.<vehicle>_kilometerbudget_vor_rucklauf` reports how far you are ahead of or behind the straight-line plan (`km_vor_ruecklauf`), with the full breakdown as attributes: km driven under the contract (against the contract's own starting odometer — deliberately **not** the same "km driven" figure used elsewhere, which only counts since this integration was set up), the target-to-date, two independent end-of-contract projections (linear from the contract start, and rolling from your last 30 driving days), the projected over/under-mileage and €-estimate for each, remaining daily budget, and a status (`im_budget` / `knapp` / `ueber`).
- **New "Leasing" panel tab**: Soll/Ist bar plus both projections side by side. Shows a plain "set this up in options" hint instead of empty cards until the feature is configured; missing values (e.g. no rolling pace yet, no price configured) are hidden rather than shown as 0 or "n/a".
- **Optional push notification** (`leasing`, not enabled by default — opt in via the notify-events step) when the linear projection first crosses into "knapp" or "ueber", with hysteresis so a projection hovering near the line doesn't re-notify on every update; a contract identity change (different start-km/end-date) resets the notification state.

**Limits, on purpose**: both projections are estimates, not guarantees — linear smooths over your whole contract to date, rolling reacts faster to a recent change in driving habits but overreacts to short blips; the status/notification threshold is based on the linear projection only. An under-mileage credit only ever shows up if you've entered a price for it — many leasing contracts simply don't refund unused kilometers, and the tracker doesn't assume one where you haven't said so. Everything is km-based against the same odometer entity as the rest of the integration; if your odometer reports in miles, the existing mi→km conversion applies, but the contract fields themselves are entered in your odometer's unit.

## [0.54.0] - 2026-08-14

### Added

- **"So verteilt sich deine Ladung" — charging location breakdown**: new `sensor.<vehicle>_ladeort_aufschlusselung` (state: home's share of total kWh) with the full split as attributes — kWh, cost, share (%), and price/kWh for home and external charging separately, home's solar share (evcc-sourced, see 0.53.0), and a vehicle-wide EUR/100km figure. No new pricing/PV/tariff logic — this purely consolidates numbers `home_kwh`/`home_cost`/the confirmed external-charge totals already compute elsewhere. Shown on the Analyse tab. **Limits, on purpose**: solar share only covers home charging evcc actually controlled (external charging never has a solar share); EUR/100km is deliberately vehicle-wide, never per location — you drive on a mix of both, so kilometers can't be attributed to one charging source; home cost is only as accurate as evcc's own data (or the configured home price as a fallback).

## [0.53.0] - 2026-08-14

### Added

- **evcc-sourced solar share and cost for home charging**: `home_kwh` now carries `evcc_solaranteil_pct` (kWh-weighted solar share), `evcc_kosten_gesamt` (summed session cost), and `evcc_preis_je_kwh` (derived from the two) as attributes, sourced from evcc's own per-session `session_energy`/`session_solar_percentage`/`session_price` entities (configured in step 2, if evcc exposes them for your setup). No pricing/tariff/PV logic of our own — we only read what evcc already computed. **Only covers home charging that evcc actually controlled**: external charges never populate these fields, and a session without a matching evcc entity (or one evcc doesn't expose for your setup) simply doesn't contribute — no zeros, no guessing. Session cost is evcc's `sessionPrice` (verified against evcc_intg's own source: a separate `sessionPricePerKWh` field exists for the per-kWh price, so this one is treated as a session total and summed, not multiplied by kWh).

## [0.52.0] - 2026-08-14

### Added

- **Equivalent full cycles sensor**: new `sensor.<vehicle>_aquivalente_vollzyklen`, summing SoC throughput from your trip log (discharge) and both external and home charging (charge) into a single "equivalent full cycles" count (0%→100%→0% counts as 1 cycle) — the complement to `battery_capacity`, since real battery warranties are usually specified in both cycles and years. Shown on the Analyse tab next to battery capacity.

## [0.51.0] - 2026-08-13

### Added

- **Temperature-aware range estimate**: an optional `outside_temp_entity` (step 6 — Trip Log; accepts a plain temperature sensor or a `weather.*` entity) groups your trip consumption into four bands (<0°C, 0–10°C, 10–20°C, >20°C). Once a band has at least 3 trips, `range_estimate` uses that band's average instead of the flat rolling 30-day figure — the current temperature, its consumption band, and the full per-band breakdown are exposed as attributes (`aussentemperatur`, `temperaturband_aktuell`, `verbrauch_nach_temperatur`).
- **New "Analyse" panel tab**: the measured battery capacity sensor (moved off the vehicle card) and the new temperature/consumption breakdown now live on their own tab, keeping the main vehicle card focused on day-to-day numbers.

## [0.50.0] - 2026-08-13

### Added

- **Measured battery capacity sensor**: new `sensor.<vehicle>_batteriekapazitat_gemessen`, a rolling average of implied battery capacity derived from your own charging history — from external charges with a wide SoC swing (≥20 percentage points), and from home charging sessions once a measured charge efficiency is available. The absolute value typically runs above the vehicle's real usable capacity (charging losses aren't modeled — there's no independent second measurement to calibrate them out, unlike AC efficiency for home sessions), so it's not meant to be compared 1:1 against a spec sheet; a decline over months/years is the actual aging signal to watch, not the single current value. Requires at least 2 qualifying sessions before showing anything.

## [0.49.0] - 2026-08-11

### Added

- **Estimated range sensor**: new `sensor.<vehicle>_geschatzte_reichweite`, calculated from the current SoC and your actual rolling 30-day consumption (falls back to the lifetime average until 30 days/50 km of trip history are available) instead of a generic manufacturer figure. Shown alongside CO₂ savings on the vehicle card in the panel.
- **Plausibility flag for SoC-delta-estimated trip consumption**: when a trip has no directly-reported consumption, it's estimated from the SoC drop during the trip — but that estimate is only as good as the SoC readings at trip start/end, and a temporary vehicle connectivity gap can freeze one of them at trip start or end, producing a wildly wrong number. Trips whose resulting estimate falls outside a plausible ~8–40 kWh/100km band (trips under 5 km are exempt — whole-percent SoC quantization alone distorts the ratio at that distance) are now marked `verbrauch_unsicher` and shown with a ⚠️ in the panel's trip history, instead of being displayed as if certain. Manually entering a real consumption value (e.g. from the vehicle's app) always clears the flag.

### Fixed

- **The estimated range sensor (and other live-SoC-dependent values) could show a stale reading**: the coordinator only pushed an update to entities after a charge event fully finished, not on every routine SoC sample — so a value depending directly on the *current* SoC (rather than an accumulated total) could lag behind the real state by a long margin. Routine detection runs now always push the update.

## [0.48.0] - 2026-08-11

### Added

- **Repair issues for stuck source entities**: if a configured source entity (vehicle SOC, odometer, plug/motor sensor, wallbox charge power, vehicle charge power, wallbox energy meter, location suggestion, home electricity/fuel price) is unavailable, unknown, or removed for at least 30 minutes, a Repair issue now appears (Settings → System → Repairs) explaining exactly what's affected, instead of the integration silently continuing to compute estimates from stale data. Clears automatically once the entity recovers.
- **Duplicate-vehicle protection**: adding a vehicle now sets a unique ID from its SoC entity, so accidentally configuring the same vehicle twice is rejected with a clear message. Existing installs are migrated automatically (no action needed).
- Set up [ruff](https://docs.astral.sh/ruff/) linting (`pyproject.toml`) and added it as a third CI check alongside HACS and hassfest validation.

### Fixed

- **Two test functions silently never ran**: `test_get_state_load_state_ueberlebt_simulierten_neustart` and `test_load_state_ohne_gespeicherten_zustand_ist_no_op` each existed twice (once for `ChargeDetector`, once for `TripDetector`) — Python silently keeps only the last definition of a duplicate top-level function name, so the `ChargeDetector` versions were replaced by the `TripDetector` versions and never executed. Found by the new ruff CI check. Renamed so both run; both pass.
- `zip()` without `strict=True` in the Tankerkönig price-averaging loop (harmless in practice since both lists are always the same length by construction, but now explicit).
- `async_unload_entry` used `.pop(entry.entry_id)` without a default, which would raise `KeyError` instead of failing gracefully in the unlikely case it's called for an entry that never finished setup.

## [0.47.0] - 2026-08-11

### Added

- **Diagnostics support**: Settings → Devices & Services → EV Assistant → ⋮ → Download Diagnostics now works. Includes the full config and coordinator state for troubleshooting; trip-log locations (`start_ort`/`end_ort`/`trip_start_zone`) are redacted, and the trip/charge history is capped to the newest 20 entries (with a total count alongside) to keep the file a reasonable size.
- CI now also runs [hassfest](https://developers.home-assistant.io/blog/2020/04/16/hassfest/) validation on every push/PR, in addition to the existing HACS validation.

### Fixed

- **A HA crash exactly in the few seconds after a trip started could lose the trip's start location/SoC** (introduced in 0.44.0's delayed-write change): the routine per-sample trip-detector save was batched, but freezing the start location suggestion and start SoC at the idle→driving transition needs to save immediately — losing it would silently attribute the *previous* trip's start location/SoC to this one once it's confirmed. Now saves immediately at that specific moment; the routine per-sample mirror in between stays batched.
- `manifest.json`: declared `http`/`recorder` as `after_dependencies` (used defensively for the sidebar panel and long-term-statistics queries; hassfest was flagging their absence) and sorted manifest keys alphabetically as hassfest requires.

## [0.46.0] - 2026-08-10

### Fixed

- **A pending batched write (from 0.44.0's delayed-save change) could be lost on a config entry reload**: Home Assistant's own delayed-save protection only flushes on a full HA shutdown, not when a single entry is unloaded/reloaded — which happens on every Configure/Reconfigure. `async_shutdown()` now explicitly flushes any pending write first, so a reconfigure right after a routine sensor update (SoC/odometer/wallbox-energy) can no longer drop it.

## [0.45.0] - 2026-08-10

### Changed

- **Trip-log aggregate calculations (average consumption, daily kWh, weekday usage profile) are now cached instead of recomputed from the full trip log on every single coordinator update** (every SoC/odometer/wallbox-energy sample) — since the trip log has grown unbounded and without a size cap since 0.20.1, this was doing full-list work far more often than needed. Results are now cached and only recomputed when a trip is actually added, edited, deleted, or imported (or, for the usage profile, once per calendar day). No behavior change for users — trip log entries are still kept indefinitely, nothing is capped or dropped.
- Removed the unused `HISTORY_MAX` constant, a leftover from before 0.20.1 removed the (now long-gone) 100-entry history cap.

## [0.44.0] - 2026-08-10

### Fixed

- **SoC threshold notifications (added in 0.43.0) fired retroactively for every already-passed threshold at the start of a charging session**: e.g. plugging in at 85% with thresholds at 50/60/70/80/90/100% immediately notified for 50/60/70/80% at once, even though those had been reached in a previous session, not just now. Thresholds already at or below the current SoC when a session starts are now silently seeded as "already notified" instead — only thresholds actually crossed after that point fire a notification.
- **Bulk trip import (`import_fahrtenbuch`) could give multiple imported trips the same `erfasst_ts`**, since it read `int(time.time())` fresh in a tight loop with no delay between rows — `erfasst_ts` is the sole lookup key for `edit_trip`/`delete_trip`, so editing/deleting one imported trip could silently affect a different one. Each imported row now gets a unique offset from a single base timestamp.
- **Auto-discovered evcc entities (PV power, grid power, session data, etc.) were never removed from the stored configuration once evcc stopped reporting them** (e.g. after renaming/removing a loadpoint in evcc) — they'd persist as stale, dead entity references indefinitely. Reconfigure now drops any previously-discovered evcc key that isn't found again this run, as long as evcc discovery found at least one entity (so a temporary evcc outage doesn't wipe everything).
- **Five statistics sensors used the wrong state class for values that can decrease**: `total_kwh`, `total_cost`, `count`, `trip_count`, and `total_trip_km` were `total_increasing`, but `edit_charge`/`delete_charge`/`edit_trip`/`delete_trip` can lower their backing totals — Home Assistant's recorder treats a decrease on a `total_increasing` sensor as a meter reset, which can corrupt long-term statistics. Changed to `total` (no reset semantics). The two sensors that mirror genuinely monotonic physical counters (odometer, raw wallbox energy meter) were left unchanged.
- **The "external charge open"/"trip open" binary sensors could miss UI updates** when only the open count changed (e.g. 1 → 2 simultaneously open external charges) without the on/off state itself changing — added `force_update`, matching the existing fix on the sibling `pending_estimate` sensor.
- **A brief odometer sensor glitch while parked (e.g. briefly reporting 0) could corrupt the next trip's distance**: `TripDetector` tracked the resting-position anchor without a floor while idle, unlike the guard already in place while driving. The anchor can no longer drop below the last confirmed odometer value.
- **`noise` could be configured `>=` `start_delta`**, silently breaking charge detection (every reading would look like a charge start) despite the setup text saying it must always be smaller. Now validated on save, with a clear error instead of a silent footgun.

### Changed

- **Persistence writes are now batched for frequent, non-critical state** (sensor mirror values, plug/motor debounce state, daily rollovers, price-averaging bookkeeping, the routine per-sample detector snapshots) using a 10s delayed write instead of writing to disk immediately on every single update — previously every SoC/odometer/wallbox-energy sample triggered an immediate synchronous save. Actually important events (new/edited/deleted charges and trips, pending confirmations, imports) still save immediately; Home Assistant still flushes pending writes on an orderly shutdown.

## [0.43.0] - 2026-08-10

### Fixed

- **Clearing an optional entity field via Configure (e.g. vehicle charge-power or wallbox energy meter) didn't actually remove it**: the options flow only ever wrote the new values into the config entry's `options`, while every read site falls back to `options.get(key) or data.get(key)` — so a field cleared in the form correctly disappeared from `options`, but the original value set during initial setup remained in `data` and kept being used regardless. The options flow now writes the fully-resolved configuration directly into `data` (fields outside the 7-step forms, e.g. legacy template overrides, are preserved untouched) and clears `options`, so a cleared field is actually gone afterwards.

### Added

- **Reworked notifications (step 4, "Notifications")**: the old free-text `notify_service` field is replaced by `notify_entities`, a multi-select picker for one or more modern `notify.*` target devices (phone, tablet, email, ...), sent via the unified `notify.send_message` service instead of the legacy per-service `notify.<name>` call. A new `notify_events` multi-select chooses which events additionally push to those devices — external charge detected (the previous, now-optional default), SoC threshold reached, trip detected, Tankerkönig unavailable. The persistent HA notification for external-charge/trip/Tankerkönig events keeps appearing automatically regardless of this selection.
- **SoC threshold notifications**: a new `soc_thresholds` multi-select (50/60/70/80/90/100%) fires a notification once per threshold as the battery crosses it during any charging session in progress — home or external. The set of already-notified thresholds is persisted and resets once the session ends, so a restart mid-session doesn't cause repeats and a new session re-arms all thresholds.

### Changed

- Expanded the config-flow help text for `power_is_ac`, the wallbox charge-power entity (step 2), and the wallbox energy meter (step 3) to explain exactly when each setting has an effect (only with a vehicle charge-power sensor configured; only a home-charging on/off signal, never an energy value; only evaluated during home charging for efficiency calibration and price weighting).

## [0.42.0] - 2026-08-08

### Fixed

- **A brief regenerative-braking SoC uptick while driving (unplugged) could be misdetected as the start of an external charge**: the charge detector only checked the confirmed plug state (`plug_entity`) when deciding whether to *end* a session, not when deciding whether to *start* one — so a few percentage points of recovered SoC from regen braking, with no external charger involved at all, could kick off a spurious "Fremdladung". With a `plug_entity` configured, a SoC rise now only starts a new detection while the vehicle is confirmed plugged in; a rise while confirmed unplugged just moves the internal reference point forward instead (so the same recovered SoC isn't re-evaluated on the next reading). Setups without `plug_entity` configured are unaffected — SoC rises still start detection as before.

## [0.41.0] - 2026-08-06

### Added

- **Cost column in the vehicle card**: a new column between the km grid and the ICE comparison shows combined home + external charging cost for today/week/month/year, from the existing `cost_day`/`cost_week`/`cost_month`/`cost_year` sensors (introduced in 0.36.0, not previously surfaced in the panel).

## [0.40.0] - 2026-08-06

### Changed

- **`edit_charge` now supports correcting any field of an external-charge history entry, not just kWh/price**: `kwh`/`price_kwh` are now optional (only given fields change, same model as `edit_trip`), and new optional fields `start_ts`, `end_ts`, `soc_start`, `soc_end` were added. `kosten` is always re-derived from the effective kWh/price/fee; `soc_start`/`soc_end` changes recompute `delta_soc`; `end_ts` is converted to `dauer_min` together with the effective `start_ts`. The panel's history edit form gained matching Start/End/SoC fields.

## [0.39.0] - 2026-08-06

### Added

- **External charging start/blocking fee**: new optional `start_fee` field on `log_charge` and `edit_charge` — some charging networks/points bill a flat fee on top of the kWh price (e.g. a start or blocking fee). New `engine.charge_cost()` adds it to the stored cost; entries carry a `startgebuehr` value (0 for older entries or when none is entered). The panel's pending-charge confirmation form and history edit form both gained an optional "Startgebühr" input; history entries with a fee show it as a separate line next to the price.

## [0.38.0] - 2026-08-06

### Added

- **Usage Profile PV forecast**: new optional config field `pv_forecast_entity` (step 6) — point it at any sensor entity providing tomorrow's solar-yield forecast (e.g. Solcast's "Forecast Tomorrow" or Forecast.Solar's "Estimated Energy Production - Tomorrow"; kWh or Wh, auto-converted). With it configured, `Charge Before Solar Recommended` lets tomorrow's expected PV generation cover a shortfall the current battery charge alone can't, instead of only comparing the battery charge to tomorrow's typical need. New `pv_prognose_morgen_kwh` attribute on the binary sensor; shown as an extra KPI in the "Usage Profile" panel tab when configured. Without this field, behavior is unchanged from 0.37.0.

## [0.37.0] - 2026-08-06

### Added

- **Usage Profile**: a new `weekday_usage_profile()` calculation buckets the trip log's kWh consumption by weekday and averages it over how often that weekday has occurred since your first logged trip, answering "do I need to charge tonight, or can charging wait for tomorrow's solar surplus?" purely from your own driving history. New sensors `Usage Profile` (today's weekday average, with all 7 weekday averages as attributes) and `Usage Profile (Needed Tomorrow)` (tomorrow's average plus a configurable safety buffer), a new `Available kWh` sensor (SoC × usable battery capacity), and a new `Charge Before Solar Recommended` binary sensor that turns on when available kWh is below tomorrow's buffered need. New optional config field `usage_profile_buffer_pct` (default 20 %) in step 6.
- **New "Usage Profile" panel tab**: a bar chart of average kWh per weekday (today and tomorrow highlighted), plus available kWh, tomorrow's need, and a plain-language charge-tonight-or-wait recommendation.

## [0.36.0] - 2026-08-06

### Added

- **New `CO2 Savings vs. ICE Vehicle` sensor**: parallel to the existing cost comparison, estimates kg CO2 saved vs. the reference combustion car — `(combustion fuel use × its CO2 factor) − (EV kWh used × co2_per_kwh_g)`. New optional config field `co2_per_kwh_g` (grid CO2 intensity, g/kWh, default 380 — a rough German-grid-average estimate) in step 7. The combustion-side CO2 factor is a fixed constant per fuel type (taken from `tankerkoenig_fuel_type` if set, otherwise gasoline).
- **New `External vs. Home Charging Price Difference` sensor**: the weighted-average price actually paid for external charging minus the home electricity price (both €/kWh, since setup) — a direct answer to "how much more does charging away from home cost me per kWh".
- **New `Cost (Today/Week/Month/Year)` sensors**: combined home + external charging cost within the current calendar period, using the same period-baseline-and-rollover mechanism already used for the driven-km period sensors.

## [0.35.0] - 2026-08-05

### Fixed

- **`Home Charging kWh (total)` and `Home Charging Cost (total)` now show the full evcc cumulative history, not just since the ev_assistant upgrade**: v0.33.0 introduced a reference-delta mechanism to normalise evcc's own cumulative counters so that `Vehicle Avg Consumption` reflected only the period since ev_assistant was set up. That was correct for the consumption calculation, but the same subtraction was mistakenly also applied to the display sensors — so after upgrading to v0.33.0 both sensors showed only the kWh/cost accumulated since the upgrade, losing all earlier evcc history. The display sensors now return evcc's raw cumulative value without any subtraction.
- **Savings and kWh/100 km use a separate "since ev_assistant setup" baseline**: the per-setup normalisation that v0.33.0 intended is now stored in two new fields (`savings_home_kwh_start` / `savings_home_cost_start`), captured once the first time the coordinator runs after installation. The display sensors show the full evcc total; the cost comparison and average consumption calculation accumulate from the point ev_assistant was first configured. For new installations this is automatic. Existing installations that upgraded through v0.33.0 have the baseline set at upgrade time — the display sensors now show the correct full history, and savings/kWh100km accumulate from the upgrade point onward (no further action required).

## [0.34.0] - 2026-08-05

### Fixed

- **`edit_trip` failed with "extra keys not allowed @ data['start_ts']" when correcting a trip's date/time**: the service's actual validation schema (registered in `__init__.py`) was never updated to accept `start_ts`/`end_ts` when that capability was added in 0.31.0 — only `services.yaml` (UI documentation) and the coordinator/panel side were. The handler now also accepts and forwards both fields. Verified live (edited and reverted a real trip's `start_ts`). Audited all other services' schemas against `services.yaml` for the same class of mismatch — none found.

## [0.33.0] - 2026-08-05

### Fixed

- **`Vehicle Avg Consumption` (and home-charging cost) could be wildly inflated when using evcc's own cumulative statistics for home kWh/cost** (evcc's site-wide total-charged-kWh statistic, or its per-vehicle `chargedEnergy`/`cost` session statistic). Those are evcc's own counters, running since evcc itself was set up — not since EV Assistant was configured. Used directly, a counter that's been running far longer than EV Assistant's own km-driven tracking produces a home-kWh figure for a much longer period than the km in the denominator, wildly overstating kWh/100 km (reported case: 980 kWh/100 km instead of the correct ~20). All three of these now establish a reference value the first time they're read (same principle already used for the wallbox-energy-meter fallback) and only count the delta since then. Note: for existing installations this resets the affected figure to 0 at upgrade time — there's no way to recover what evcc's counter was at EV Assistant's actual setup time, so it starts accumulating fresh from the upgrade.

## [0.32.0] - 2026-08-05

### Fixed

- **evcc vehicle auto-detection (used when `evcc_vehicle_name` isn't set) no longer parses the config entry title**: same underlying issue as the panel vehicle name fix in 0.31.0 — the title-parsing regex only handled the current `"EV Assistant (Manufacturer Model)"` format, not older entries created without parentheses. Now built directly from the manufacturer/model configuration instead.

## [0.31.0] - 2026-08-05

### Added

- **New optional `trip_auto_confirm` setting**: a detected trip is added to the trip log immediately instead of waiting as a "pending" entry for manual start/end-location confirmation. Start/end location come from the GPS location suggestion (`gps_entity`) if configured, otherwise stay empty (still editable later via `edit_trip`).

### Fixed

- **Panel vehicle name no longer shows a leftover "EV Assistant" prefix**: the name was previously parsed out of the config entry's title with a regex that only handled the current `"EV Assistant (Manufacturer Model)"` format — entries created under an older title format (`"EV Assistant Manufacturer Model"`, no parentheses) still showed the full un-stripped title. The panel now gets the vehicle name directly from the same manufacturer/model configuration the HA device name is already built from, independent of the entry title's format.

## [0.30.0] - 2026-08-04

### Added

- **`gps_entity` (trip log location suggestion) now also accepts plain `sensor` entities**, not just `person`/`device_tracker`. Its state is used the same way as before: resolved against a matching `zone.*` entity for a friendly name if possible, otherwise used as-is — so a `sensor` whose state is already a readable location name (e.g. a vehicle-reported location) works directly.

## [0.29.0] - 2026-08-04

### Added

- **Optional motor/driving sensor (`motor_entity`, `motor_debounce_s`) for trip detection**: a second signal for vehicles whose odometer updates too coarsely/infrequently for the existing standstill-timeout detection to reliably derive trip start/end. When configured, a confirmed "driving" state starts/continues a trip even without a fresh odometer reading, and a confirmed "not driving" is treated the same as "no odometer movement" — `trip_idle_timeout_s` still provides the grace period for brief stops (e.g. stop-start at a red light), so a momentary motor-off reading mid-trip does not end it. Distance is always taken from the odometer regardless of this signal; a genuine odometer increase is never ignored even if the motor signal says otherwise. Debounced (default 60 s, configurable) against brief flaky readings from the source — shorter than the plug sensor's default, since the actual tolerance for normal driving pauses already comes from `trip_idle_timeout_s`.
- Internally renamed `PlugDebouncer` to `SignalDebouncer` in `engine.py`, since it's now shared between the plug and motor signals (no functional change).

## [0.28.0] - 2026-08-04

### Fixed

- **External charges on vehicles with coarse/infrequent SoC reporting no longer split into multiple pending entries**: `idle_timeout_s` finalizes a session once no new SoC peak has been seen for that long — vehicles whose SoC only ticks every 10-20+ minutes (e.g. some manufacturer cloud APIs) could trip that timeout mid-charge, splitting one continuous external charge into several separate "pending" entries. A newly detected charge is now merged into the previous still-open one whenever there was no SoC drop in between (a real drop only happens if the car was actually driven, i.e. genuinely separate charge stops) — independent of the vehicle's reporting cadence.

### Added

- **Optional plug/connectivity sensor (`plug_entity`, `plug_debounce_s`)**: a more direct alternative to the fix above, for vehicles that expose a plug-state `binary_sensor` (e.g. via an OBD/CAN dongle). When configured, a confirmed "plugged in" overrides `idle_timeout_s` entirely — the session never times out while the car stays connected — and a confirmed "unplugged" ends it immediately. Debounced (default 300 s, configurable) against brief flaky readings from the source before either state is trusted.
- **`edit_trip` service can now correct any field of a confirmed trip log entry**, including its date/time (`start_ts`/`end_ts`), distance (`km`), odometer readings (`odo_start`/`odo_end`), SoC (`soc_start`/`soc_end`), and consumption (`verbrauch_kwh`) — previously only the start/end location could be corrected. Changing `km` adjusts the running trip-log total by the difference; changing `start_ts` also updates the entry's `datum` (used by the CSV export); changing `soc_start`/`soc_end` recomputes `delta_soc` and, unless given explicitly, `verbrauch_kwh`. The panel's trip-history edit form now has date/time fields alongside the existing ones.

## [0.27.0] - 2026-08-03

### Added

- **New sensor `Trip Log Avg Consumption`**: average kWh consumed per trip,
  across all trip-log entries with known consumption — either imported
  directly (`verbrauch_kwh`) or derived from SoC delta for detected trips.
- **New sensor `Vehicle Avg Consumption`**: overall average consumption in
  kWh/100 km since setup, from the energy balance (total charged kWh, home +
  external, ÷ km driven) — a distance-weighted figure independent of
  whether every individual trip was confirmed in the trip log. Shown in the
  vehicle card next to the odometer.
- **Detected trips now record consumption too**: previously only imported
  trips carried a `verbrauch_kwh` value; detected trips only had the raw
  `delta_soc`. Confirming a detected trip now also computes and stores
  `verbrauch_kwh` (`delta_soc × usable battery kWh`, clamped to ≥ 0), so
  every trip-log entry — detected or imported — has a consistent
  consumption figure. The panel's trip history now shows this per-entry.
- Root README (EN + DE) documentation updated to match: Tankerkönig
  auto-detection, `import_fahrtenbuch`, and the full evcc-based home
  kWh/price priority chain were previously undocumented there.

## [0.26.0] - 2026-08-03

### Fixed

- **SOC bar in Übersicht now reads from configured `soc_entity`**: previously
  the bar read from `evcc_vehicle_soc` (the evcc vehicle SOC entity). It now
  reads from the separately configured `soc_entity`, falling back to
  `evcc_vehicle_soc` if no `soc_entity` is set.

## [0.25.0] - 2026-08-03

### Fixed

- **Home charging cost now uses evcc's per-vehicle cost directly**: when
  `sensor.evcc_charging_sessions_vehicles` is available (evcc tracks cost
  per vehicle with the actual per-session tariff), that cost is used
  directly instead of multiplying kWh × the site-wide average price — the
  site-wide average blends in sessions from other vehicles at the same
  site, systematically underestimating the effective price for the vehicle
  in question.
- **Active charging session no longer appears in home charging history**:
  evcc creates a session record as soon as charging starts (with `finished`
  = null); the history list now filters out sessions without a finished
  timestamp so only completed sessions are shown.
- **Cost/100 km now uses odometer-based km (gefahrene_km) instead of trip
  log km**: the savings sensor's `gefahrene_km` attribute (odometer delta
  since setup) is the correct denominator — trip log km only counts
  confirmed trips and will always be lower, making the per-100-km costs
  appear inflated.

### Added

- **Locale-aware number formatting throughout the panel**: all displayed
  numbers (kWh, EUR, kW, km, €/kWh, chart axes) now respect the HA locale
  setting (`Settings → Profile → Number format`). German users see commas
  as decimal separators (e.g. `11,40`), US users see dots — without any
  manual configuration.
- **Bar chart value labels replaced by hover tooltip**: bar charts no
  longer show per-bar value labels (which overlapped in monthly view with
  30 bars). Hovering over any bar now shows a floating tooltip with the
  formatted value above it.
- **Cost-per-100-km labels renamed** from "/100km EV" / "/100km Verb." to
  "Kosten/100km EV" / "Kosten/100km Verb." for clarity.

## [0.24.0] - 2026-08-03

### Fixed

- **Home-charging price used time-weighted averaging, which is wrong for
  home charging**: a fluctuating home electricity price was averaged by how
  long each value was in effect — fine for fuel (driving doesn't correlate
  with fuel-price swings), but wrong for home charging, since smart/tariff-
  scheduled charging (e.g. via evcc) deliberately happens during cheap
  windows. The old approach blended in expensive hours where zero charging
  happened, systematically overestimating the effective price paid. Now
  kWh-weighted: each price is weighted by how much was actually charged
  while it was in effect (via the wallbox energy meter), so periods with no
  charging contribute zero weight.
- **Home-charging kWh/cost now prefer evcc's own statistics when
  available**: `sensor.evcc_stat_total_charged_kwh` /
  `sensor.evcc_stat_total_avg_price` (auto-discovered from the evcc
  integration) take priority over the wallbox-meter-based calculation when
  present — evcc already tracks and weights this correctly itself. Guarded
  by requiring a wallbox energy meter to also be configured for that
  vehicle, since these evcc statistics are site-wide, not per vehicle —
  without the guard, a second vehicle at the same evcc site would wrongly
  inherit the first vehicle's home-charging total.

## [0.23.0] - 2026-08-03

### Added

- **`import_fahrtenbuch` service**: bulk-import historical trips from another
  trip-log app/export directly into the trip log, bypassing the odometer
  detector entirely. Each entry: local-time `start`/`ende`, `start_ort`,
  `ziel_ort`, `strecke` (km), optionally `verbrauch_kwh`/`avg_verbrauch`/
  `avg_speed`. Odometer values stay empty (the source has none). Re-running
  the same import is safe — entries already present (same start time) are
  skipped rather than duplicated. Accepts either a plain list or the whole
  source file's `{"trips": [...]}` shape directly, since pasting the full
  file as-is into the field is an easy mistake.

### Fixed

- **"km driven today/this week/..." didn't reset at midnight if the car
  didn't drive right away**: the day/week/month/year baselines only rolled
  over as a side effect of a *new* odometer reading, so a parked car kept
  showing yesterday's distance until its first reading of the new day. A
  daily check (already scheduled for the LTS statistics refresh) now rolls
  the baselines over using the last known odometer value, independent of
  whether the car has moved yet.
- Trip log CSV export showed the literal text `None` for the odometer
  columns of imported trips (which have no odometer values) — now left
  blank instead.

## [0.22.0] - 2026-08-03

### Added

- **Time-weighted fuel/home-electricity price averaging**: when the fuel price or home
  electricity price comes from a live entity, the cost comparison no longer applies its
  current instantaneous reading to the entire distance/energy tracked since setup. Every
  reading is now weighted by how long it was actually in effect, so a price that fluctuates
  (e.g. a dynamic tariff or fuel-price tracker) is averaged correctly over time instead of
  distorting the whole comparison with whatever value happens to be live right now.
- **Tankerkönig auto-detection for the fuel price**: pick a fuel type (`super`, `super_e10`,
  `diesel`) in step 7 and EV Assistant automatically discovers every station configured in
  the core Tankerkönig integration, always using the cheapest currently *open* one — no
  manual price entity or custom template sensor needed. Takes priority over a manually
  linked fuel-price entity, which in turn takes priority over a fixed value.
- **Graceful degradation when Tankerkönig becomes unavailable**: the comparison keeps
  calculating with the last known good price rather than dropping out entirely. A persistent
  notification appears in Home Assistant for as long as Tankerkönig can't produce a single
  valid reading (fuel type never found, integration removed, ...), and is dismissed
  automatically once a valid price returns.
- New sensor `... Fuel Price (Selected)`: shows the raw price currently in effect for the
  comparison (whichever of the three sources — Tankerkönig, entity, or fixed — is active),
  with a `quelle` attribute naming the active source. Historized via Long-Term Statistics.

## [0.21.3] - 2026-08-02

### Fixed

- **Scrolling any history card in the panel could still jump the page back to the top** —
  the 0.21.2 `overscroll-behavior` fix addressed scroll-chaining at a list's boundary, but the
  actual root cause was that `hass` is set extremely often (near-every sensor change in the
  whole HA instance), and each update rebuilds list DOM when its content changed — including
  mid-scroll, which reset the scroll container. Scroll position is now captured before every
  reactive update and corrected back **only when it actually changed** as a side effect of that
  update, not written unconditionally on every tick.
- **First attempt at the above fixed the jump but introduced scroll stutter/jank**: writing
  `scrollTop`/`window.scrollY` back on every single `hass` update — even unchanged — was
  fighting the browser's native momentum-scroll animation on mobile. Now a no-op on the vast
  majority of updates (nothing rebuilt), only intervening on the rare tick that actually reset
  the scroll position.

## [0.21.2] - 2026-08-02

### Fixed

- **Vehicle card SOC was never shown**: it read exclusively from the optional `evcc_vehicle_soc`
  entity, auto-discovered from evcc — but that discovery only recognized one evcc naming scheme
  (loadpoint-prefixed, `sensor.{loadpoint}_vehicle_soc`) and silently found nothing on installs
  where evcc exposes vehicle data under a `configvehicle` namespace instead
  (`sensor.evcc_{vehicle}_configvehicle_soc`). The vehicle card now reads SOC from the vehicle's
  own `soc_entity` (step 1, always configured, the same source the detection engine already
  trusts) instead of depending on evcc auto-discovery at all.
- **evcc auto-discovery missed vehicle SOC/limit-SOC on `configvehicle`-style evcc_intg setups**:
  added recognition for `sensor.evcc_{vehicle}_configvehicle_soc` /
  `..._configvehicle_limitsoc`, alongside the existing loadpoint-based pattern. Fixes the
  Übersicht tab's live SOC bar for these installs too.
- **Confirmed trips never got a SOC value**: the trip detector snapshotted the start/end
  location for the GPS suggestion, but never actually captured the vehicle's SOC at trip
  start/end — the history display and `log_trip` handling for `soc_start`/`soc_end`/`delta_soc`
  (added in 0.21.1) had nothing to read, since the snapshot itself was never implemented. Now
  captured the same restart-safe way as the location suggestion. Takes effect from the next
  detected trip onward — already-confirmed trips are unaffected.
- **Scrolling the trip-log (or any expanded history) card on mobile could bounce the whole page
  back to the top**: classic scroll-chaining — reaching the end of the inner scrollable list
  without `overscroll-behavior: contain` let the scroll gesture propagate to the outer page.
  Added `overscroll-behavior: contain` (+ `-webkit-overflow-scrolling: touch`) to the expanded
  history list and the panel's main scroll container.
- **`NameError: name 'dt_util' is not defined`** on every coordinator update, breaking the
  "expected km/year since first registration" sensor (`odo_annual_from_reg`) added in 0.21.0 —
  `homeassistant.util.dt` was used but never imported in `sensor.py`.

## [0.21.1] - 2026-08-02

### Fixed

- **Trip log history entries** now display correctly as cards — matching the visual style of home and external charging history entries (card background, border, border-radius).
- **Date/time formatting** in trip entries now uses the proper German locale format (`dd.MM.yyyy HH:mm`) from the actual `start_ts` Unix timestamp, replacing the raw ISO date string. The end time (`bis HH:MM`) and trip duration are shown inline.
- **Trip route** (`start_ort → end_ort`) moved to its own last line, consistent with the requested layout.

### Added

- **SOC consumption in trip history**: confirmed trip records now store `soc_start`, `soc_end`, and `delta_soc` from the detected pending trip. The history entry shows the SOC drop (e.g. `85 → 63% (−22%)`), a teal SOC consumption bar, and average speed (km/h) computed from start/end timestamps.
- **German README** (`README.de.md`) — full German translation with language switcher. The English `README.md` links to it below the badge row.

## [0.21.0] - 2026-08-02

### Added

- **`last_charge_power` sensor** — average charge power (kW) for the most recently confirmed external charge, calculated from kWh ÷ duration. Sessions shorter than 5 minutes are excluded; implausible values outside 1–350 kW are suppressed and the sensor returns `unknown`.
- **Ø charge power in external charging history** — each external charge history entry in the panel now shows the average charge power (kW) next to the kWh figure, computed from the same kWh/duration data.
- **Ø charge power in home charging history** — same Ø power column added to the evcc home-charging session history in the panel.
- **Odometer period sensors** (all `entity_category: diagnostic`, `state_class` set for LTS): `odo_day_km`, `odo_week_km`, `odo_month_km`, `odo_year_km` — km driven since the start of the current day / ISO week / calendar month / calendar year. Period baselines are stored persistently in coordinator storage and update on rollover. Glitch-protected: backwards odometer jumps and implausibly large forward jumps are silently rejected.
- **LTS-based average and projection sensors** (all `entity_category: diagnostic`, `state_class: measurement`): `odo_avg_day`, `odo_avg_week`, `odo_avg_month`, `odo_avg_year` (rolling averages from 30/30/90/365-day LTS sum deltas), `odo_year_projected` (calendar-year extrapolation from Jan 1; returns `unknown` until ≥ 7 days into the year), `odo_annual_from_reg` (annual rate since the first-registration date configured in step 1). These sensors query `statistics_during_period` from the HA recorder at 00:05 each day; they require the configured odometer entity to have recorded Long-Term Statistics in HA.
- **All sensors now carry `state_class`** — enabling Long-Term Statistics recording for every EV Assistant sensor. Previously several sensors lacked a `state_class` and were therefore not included in LTS.
- **Verbrenner-Vergleich section in vehicle card** — below the km grid, a second column now shows Ersparnis (total savings, green), EV costs, estimated combustion cost, and cost per 100 km for both EV and combustion reference. Values are read directly from the `savings` sensor attributes; no new backend sensors required.

### Changed

- **Renamed sensors**: `pending_estimate` (previously "Fremdladung Schätzung") is now **"Fremdladung ausstehend"**; `trip_pending_estimate` (previously "Fahrt Schätzung") is now **"Fahrt ausstehend"**. Translation keys are unchanged; HA entity IDs are unaffected.
- **Vehicle card km section redesigned** — replaced the three stacked KPI rows with a compact 2-column grid: driven km per period (today / week / month / year) on the left, average and projected km on the right. The overall vehicle card now uses a side-by-side layout with km on the left and the Verbrenner-Vergleich on the right, separated by a vertical divider.
- **Chart card is now mobile-responsive** — on screens ≤ 600 px the three charts (charging overview, cost overview, solar share) stack vertically with horizontal dividers between them. The chart card header is reorganised: period pills and the week/month navigation now sit in a flex-column block, keeping the header compact on narrow screens.

## [0.20.2] - 2026-08-02

### Fixed

- Removed `evcc_intg` from `dependencies` in `manifest.json` — HA cannot resolve custom (HACS) integrations as hard dependencies, causing ev_assistant and potentially other integrations to fail loading entirely.

## [0.20.1] - 2026-08-02

### Fixed

- External charge history and trip log no longer drop old entries — the 100-entry cap (`HISTORY_MAX`) has been removed. All records are kept indefinitely in HA storage.

## [0.20.0] - 2026-08-02

### Changed

- **Config flow reduced from 9 to 7 steps**: the `grundsignale` step (SOC entity, home-charging entity) and the `wallbox` step (evcc live entities) have been removed. SOC entity is now in step 1 (vehicle details) and is a **required** field; home-charging entity (wallbox charge power) moved to step 2 alongside the evcc vehicle name.
- **All evcc entities auto-discovered**: `evcc_intg` is now declared as a Home Assistant dependency. During setup the integration automatically reads all enabled entities from the evcc integration config entry and maps them to the corresponding `CONF_EVCC_*` keys — no manual entity selection needed for PV, grid, battery, tariff, and loadpoint entities.
- **Step 2 (evcc) simplified**: only two optional fields remain — the vehicle name in evcc (for filtering home-charging history) and the wallbox charge power entity (yes/no signal for "currently charging at home").
- **All template fields removed** (`soc_template`, `home_template`, `power_template`, `wallbox_energy_template`) — direct entity selection is now used exclusively.
- Translation files (`de.json`, `en.json`, `strings.json`) completely rewritten to match the new 7-step structure with updated step numbers and labels.

### Added

- **Home charging kWh via evcc vehicle statistics**: the coordinator now reads `sensor.evcc_charging_sessions_vehicles` to get per-vehicle total home-charging energy directly from evcc. Falls back to wallbox energy meter delta if the evcc vehicle key cannot be resolved.
- **Auto-detection of evcc vehicle key**: if no vehicle name is configured manually, the coordinator attempts to match the config entry title (e.g. `EV Assistant (VW ID4)`) against the vehicle keys in the evcc charging-sessions sensor attributes.

### Fixed

- `verbrenner_price_entity` in the cost-comparison step was using the home-price entity selector instead of its own dedicated entity selector.

## [0.19.0] - 2026-08-01

### Added

- **Fully redesigned Fahrzeuge panel — a complete EV dashboard**: the Fahrzeuge tab is now a three-column vehicle dashboard: home charging (evcc sessions), external charging, and trip log. Each column shows overall totals, the last session, and the full history — all in one merged card. When more than one vehicle is configured, pill-style tabs appear to switch between them.
- **Vehicle card with SOC and name**: the vehicle overview now shows the vehicle name and current SOC as a large number with a color-coded bar (red < 20 %, orange < 40 %, green otherwise), sourced from the configured evcc vehicle SoC entity.
- **Home charging history** (evcc sessions) now includes SOC (start → end + delta), price per kWh, and a SOC progress bar per entry.
- **SOC progress bar in external charging history**: same bar as in home charging, colored in grid blue.
- **Color-coded card design** following HA energy dashboard colors: PV amber (`#ff9800`) for home charging, grid blue (`#488fc2`) for external charging, teal (`#14b8a6`) for the trip log — with a color top border, icon background, and tinted KPI values.
- **"Last session" section as a tinted block**: the last session's KPIs are grouped in a distinct `--bg-2` block within the summary card.
- **KPI improvements**: values are centered and distributed evenly across the full card width; vertical dividers between individual KPIs.
- **Tab switch animation**: switching between vehicles triggers a smooth fade-in transition.
- **Hover effects** on all history entries.
- **Summary and history merged into one card**: no separate history card — the history section flows directly below the summary within the same card.

### Changed

- Vehicle card icon changed from `mdi:car-info` to `mdi:car-electric`.

## [0.18.2] - 2026-08-01

### Added

- **Multi-vehicle tab support in the Fahrzeuge view**: when more than one EV Assistant config entry is configured, pill-style tabs appear at the top of the Fahrzeuge view to switch between vehicles. Each tab shows the vehicle name (extracted from the entry title). Switching tabs resets per-vehicle state (pending forms, history, filters) while keeping shared state (evcc session cache). The backend now collects all ev_assistant config entries into a `vehicles` array in the panel config so the frontend has complete entity maps and config IDs for each vehicle. Unloading one entry re-registers the panel with the remaining entries.

## [0.18.1] - 2026-07-31

### Fixed

- **Confirming a pending external charge in the panel could silently do nothing**: clicking
  "Bestätigen" while the price field was still empty (only kWh gets prefilled with the
  estimate, price never does) just no-op'd with zero feedback — easy to mistake for a broken
  button. The confirm button is now disabled until both kWh and price are valid numbers (with
  a tooltip explaining why), for both the pending-charge and pending-trip forms, instead of
  silently rejecting the click.

### Changed

- **Redesigned the pending-charge/pending-trip capture cards** ("Laufende Erfassung") to match
  the visual polish of the history cards: icon + title + date/duration at the top, the
  estimate (kWh + SoC range, or km) shown prominently, then the input fields, then clearly
  separated actions — replacing the previous plain single-row layout.
- **Wired up the GPS/zone location suggestion for pending trips** in the panel
  (`start_ort_vorschlag`/`end_ort_vorschlag`, added in 0.15.0) — previously only used by the
  Lovelace card, the panel's trip form now prefills Start-/Zielort from it too when available.

## [0.18.0] - 2026-07-31

### Removed

- **MQTT support removed entirely** — breaking change if you configured any signal (SoC,
  home-charging, vehicle charging power, wallbox energy meter) via its MQTT-topic field, or
  relied on the outbound event-publish MQTT topic. Every signal must now come from an HA entity
  instead. If your source is MQTT-based (e.g. WiCAN Pro), set up Home Assistant's own `mqtt`
  integration to expose it as a `sensor` entity first, then point EV Assistant at that entity —
  the per-signal Jinja template field still works exactly as before for unit conversions. The
  `mqtt` integration is no longer a hard dependency of EV Assistant.

### Changed

- **Config/options flow: "Wallbox" and "evcc" are now two separate steps** instead of one mixed
  step — no more mixing this vehicle's live loadpoint state with site-wide evcc data in a single
  form. **Wallbox** (step 8) covers this vehicle's live charging state at the evcc charge point
  (power, status, mode, phases, vehicle SoC, limit SoC, session energy/solar/price, duration).
  **evcc** (step 9) covers data that applies to the whole evcc installation, not just this charge
  point (PV/grid/home-battery power, tariffs, all-time statistics), plus the new **vehicle name in
  evcc** field (see below). All 9 steps are renumbered consistently (previously drifted between
  "N/7" and "N/8" after the trip-log step was added in an earlier release).

### Added

- **Heimladen-Historie (home-charging history)** in the panel's Fahrzeuge tab: evcc's own
  charging-session log, fetched live via evcc_intg's `sessions` websocket command — no new
  backend service needed, and no separate configuration beyond evcc_intg itself being set up.
  Read-only (evcc owns this data), same last-5/expand/scroll card layout as the external-charge
  history.
  - **Vehicle name in evcc** (new optional config field, step 9): if evcc manages more than one
    vehicle, the panel's Heimladen-Historie gets a dropdown filter (defaulting to this configured
    vehicle, still freely switchable in the panel itself) instead of showing every vehicle's home
    charges mixed together.
  - **Solar-share evaluation**: each session shows its own solar percentage (when evcc reports
    one), plus an energy-weighted average across the currently visible/filtered sessions.
- **Fremdladung-Historie (external-charge history)** in the panel gained several refinements:
  - Start/end SoC shown per entry, with the delta (e.g. "41% → 82% (+41%)"), for automatically
    detected charges.
  - End time and charge duration shown next to the (start-time-based) date, when the underlying
    detection data is available.
  - Deleting an entry now opens an expanding confirm panel with explicit "Löschen"/"Abbrechen"
    buttons, matching the editing interaction, instead of an inline double-click guard on the
    delete icon.
  - The list now shows the last 5 by default with an "show all / show less" toggle that expands
    the list into a scrollable area — no entries are ever removed from the underlying history,
    only the display is affected. Toggling no longer jumps the page/panel scroll position.

## [0.16.1] - 2026-07-26

### Added

- **Donut charge power gauge** in the Übersicht hero card: an SVG ring shows the current
  wallbox charge power relative to the dynamic maximum (`phases_active × 3.68 kW` at 16 A).
  The arc is split into solar (green) and grid (blue) segments based on the session's
  solar percentage. When the wallbox is idle the ring is empty.

## [0.16.0] - 2026-07-26

### Added

- **Sidebar panel**: EV Assistant now registers a custom sidebar panel automatically when the
  integration is set up — no manual dashboard setup required. The panel uses the same
  registration approach as omnibattery (`panel_custom.async_register_panel`).
  - **Übersicht tab**: Wallbox system status (WARP 3 Pro via evcc) — connection state,
    charge mode badge, phase badge, SOC bar with limit marker, live KPIs (charge power,
    session kWh, solar %, session price, duration), current tariff (grid / feed-in), and
    all-time wallbox statistics.
  - **Fahrzeuge tab**: Per-vehicle detail — external charging (totals + last session),
    home charging totals, trip log (last trip, count, total km), vehicle info
    (odometer, charging efficiency, savings vs. combustion), and a running-session
    estimate card shown only when a charge or trip is actively being recorded.
- **Panel cache-busting**: module URL includes the JS file's mtime so browser always
  picks up updates after an integration reload without a version bump.

## [0.15.3] - 2026-07-24

### Fixed

- **Notification titles/messages (detected external charge, detected trip, CSV export) were
  hardcoded German text regardless of the HA UI language** — unlike entity names and config-flow
  text, free-form notification bodies aren't covered by `strings.json`/`translations/*.json`, so
  they always read in German even on an English-locale install. The coordinator now picks
  English or German wording based on `hass.config.language`, matching whichever language the
  rest of the UI already shows.
- **README's English section still showed old German entity-name fragments** (e.g.
  `sensor ... Heimladen kWh (gesamt)`, `binary_sensor ... Fremdladung Erfassung offen`) left over
  from before the 0.15.2 translation fix, plus some narrative prose still in German ("Fremdladung",
  "Fahrtenbuch" used as English words). Updated throughout to the new English entity names and
  terminology — the German section is untouched, this only affects the 🇬🇧 half of the README.

## [0.15.2] - 2026-07-24

### Fixed

- **`translations/en.json` was a byte-for-byte copy of the German `strings.json`/`de.json`**,
  so English-locale HA installs saw German config-flow titles/descriptions and German entity
  names (e.g. "Heimladen kWh (gesamt)" instead of "Home Charging kWh (Total)"). Replaced with an
  actual English translation, same keys/structure as `strings.json`. Purely a display-text
  change — `entity_id`/`unique_id` are unaffected (translation_key-based names resolve live per
  UI language and are never baked into the registry unless manually renamed), so already-created
  devices/entities keep working exactly as before, just with correct English labels for English
  UI users.

## [0.15.1] - 2026-07-24

### Fixed

- **"Heimladen kWh (gesamt)" (and the analogous km-driven comparison) could show a large,
  meaningless negative value after swapping the underlying wallbox-energy or odometer entity**:
  both `wallbox_energy_start` and `odo_start` are reference values frozen on the very first valid
  reading and never touched again, by design (see the original comments) — but if you later
  reconfigure `wallbox_energy_entity`/`odo_entity` to point at a *different* entity (e.g. a
  placeholder/dummy sensor while no wallbox exists yet), the old reference still refers to the
  previous entity's absolute value. `current(new entity) - reference(old entity)` then produces
  an arbitrary, often deeply negative number instead of "unknown". The coordinator now also
  remembers which entity/topic each reference was captured against
  (`wallbox_energy_start_source`/`odo_start_source`) and re-captures the reference automatically
  the next time the configured source no longer matches. Existing installs upgrading to this
  version keep their current reference as-is (no source recorded yet ⇒ no forced reset) — only a
  reconfiguration *after* upgrading triggers a fresh capture. Does not retroactively fix a value
  that's already gone negative from a swap made before this update; use
  `ev_assistant.simulate_event`/a manual data correction for that.

## [0.15.0] - 2026-07-24

### Added

- **Automatic start/end location suggestion for the Fahrtenbuch**: a new optional `gps_entity`
  config field (step 6, "Fahrtenbuch") accepts a `person` or `device_tracker` entity (e.g. the
  driver's phone). When a trip starts and ends, the entity's current HA zone (e.g. "Home") is
  captured as a `start_ort_vorschlag`/`end_ort_vorschlag` suggestion on the pending trip —
  exposed as attributes on the existing pending-trip sensor/binary sensor. This does **not**
  replace manual confirmation via `log_trip`: it's a prefill suggestion, not an automatic
  entry, so a typo-prone or momentarily out-of-zone location can still be corrected by hand.
  Falls back to no suggestion (empty, as before) if `gps_entity` isn't configured or the
  location isn't inside any known zone. `engine.py::TripDetector` gained a public `active`
  property so the coordinator can detect the idle→driving transition and snapshot the location
  at that exact moment, without teaching the (deliberately GPS-agnostic) detector about zones.

## [0.14.1] - 2026-07-20

### Added

- **`edit_trip`/`delete_trip` services for the Fahrtenbuch**, completing the CRUD set introduced
  in 0.14.0 (`edit_charge`/`delete_charge` already existed for external charges). `edit_trip`
  corrects the start/end location of an already-confirmed entry (distance/odometer stay
  detector-only, not editable). `delete_trip` fully removes an entry and adjusts the running
  totals — not reversible, mirroring `delete_charge`.

## [0.14.0] - 2026-07-20

### Added

- **Fahrtenbuch (trip log)**: trips are now detected automatically from the same odometer
  entity/sensor used for the cost comparison (step 1), no GPS needed — a new `TripDetector`
  (`engine.py`) segments the monotonically increasing odometer into individual trips, separated
  by stationary periods, mirroring the existing `ChargeDetector` architecture (state persists
  across restarts the same way). Each detected trip is confirmed manually via the new
  `ev_assistant.log_trip` service with a start/end location; `ev_assistant.discard_pending_trip`
  discards a false positive, and `ev_assistant.simulate_trip` creates a synthetic one for testing.
  New sensors: trip pending estimate/binary sensor, last trip distance, trip count, total
  logged km. A new config-flow step ("Fahrtenbuch", step 6/7) tunes the minimum trip distance
  and the stationary timeout that ends a trip. `ev_assistant.export_fahrtenbuch` writes the full
  history as a CSV file to `www/` for download/tax purposes. No purpose (business/private) or
  comment field by design — this is a plain distance/location log, not a compliance tool.

## [0.13.0] - 2026-07-20

### Changed

- **Rewrote every config flow step's description and field labels for clarity**, continuing the 0.12.1/0.12.2 charging-power/wallbox-meter clarification across the whole flow: usable battery capacity now explicitly says it means the *net* value, not a manufacturer's larger gross/factory figure; first-registration date and odometer entity now say they're display-only (except the odometer's role as the cost-comparison distance basis); the home-charging signal (step 2) now explicitly disambiguates itself from the unrelated charging-power field in step 3; step 4's output fields now explain that a persistent notification always appears regardless, with `notify.*`/MQTT being additive; step 5's fields now explain what each detection threshold actually does and the `noise` < `start_delta` requirement inline instead of only in the README. The README's setup walkthrough was updated to match.

## [0.12.2] - 2026-07-20

### Changed

- **Clarified the wallbox energy meter's field label/description too**, as the counterpart to 0.12.1's charging-power clarification: it explicitly says it's a *cumulative* kWh counter of your *own* wallbox (never a momentary reading), relevant only while charging at home — as opposed to the charging-power field, which is a momentary vehicle-telemetry reading relevant during external charges. Step 3's description now spells out both fields side by side so the contrast is explicit.

## [0.12.1] - 2026-07-20

### Changed

- **Clarified what "Ladeleistung" (charging power, step 3) actually means**: the field name/description previously didn't say where the reading should come from, which read as if it should be your home wallbox's power sensor. It's actually read from the vehicle's own telemetry — `power_kw` is only integrated by the detector *during an external charge*, i.e. exactly when the car isn't plugged into your wallbox, so a wallbox-sourced reading would report nothing during the scenario this field exists for. Relabeled the field ("Fahrzeug-Ladeleistung") and reworded the step 3 description, the "power is AC-side" toggle, and the related README sections (energy estimation methods, worked examples) to say so explicitly.

## [0.12.0] - 2026-07-20

### Added

- **Home electricity price can now be a live entity, not just a fixed value**: the cost comparison's `home_price_kwh` (step 6) gets a sibling `home_price_entity` field, mirroring how the fuel price already works — link it to a dynamic-tariff sensor and it takes precedence over the fixed value whenever both are set. Its last known good value is persisted and restored on restart/outage, same as the fuel price. The `... Ersparnis ggü. Verbrenner` sensor gets a new `heimstrompreis_live` attribute alongside the existing `kraftstoffpreis_live`.

### Changed

- **`Ladewirkungsgrad (gemessen)` is now a diagnostic entity**: it reflects the calibration status of a config-flow-provided setting (`charge_efficiency`) rather than a core charge-tracking metric, matching the existing diagnostic treatment of `Kilometerstand` and `Erstzulassung`.

## [0.11.1] - 2026-07-20

### Fixed

- **Fuel-price entity's value wasn't remembered across restarts**: if `verbrenner_price_entity` went `unavailable` right after a restart (before reporting a fresh value), the savings comparison had nothing to fall back to until the entity reported again — even though the entity's last known value was perfectly usable. The last valid reading is now persisted and restored on startup, so the comparison keeps working through brief entity outages and restarts.

## [0.11.0] - 2026-07-19

### Added

- **A running (not-yet-finalized) Fremdladung detection now survives HA restarts**: the detector's anchor/peak/session state was only ever kept in memory, so any restart silently discarded an in-progress detection — a genuine external charge in progress could be lost without a trace. This state is now persisted (`engine.py::ChargeDetector.get_state()`/`load_state()`) alongside history/pending, and restored automatically on setup. Verified with a test that simulates a restart mid-session and confirms the resulting `ChargeEvent` is identical to one without a restart in between.

## [0.10.1] - 2026-07-19

### Changed

- **`start_delta` default lowered from 3 % to 1 %**: 3 percentage points turned out to be too insensitive for slower-updating or coarser SoC sources (e.g. some cloud-based telemetry), where a real external charge could go unnoticed for a while. 1 % is more responsive while still safely above the `noise` default (0.5 %) — keep `start_delta` above `noise` to avoid false detections from ordinary sensor jitter (now called out explicitly in the README).

## [0.10.0] - 2026-07-16

### Added

- **Cost comparison vs. a combustion car**: new step 6 in the config flow (`home_price_kwh`, `verbrenner_l_100km`, `verbrenner_price_per_liter`, and an optional `verbrenner_price_entity` that overrides the fixed fuel price when set). Distance driven is tracked via the odometer entity from step 1 (delta since first seen); home-charging kWh via the wallbox energy meter from step 3 (same delta pattern). All inputs are optional — the new sensors simply show `unknown` until their required data is available.
- New sensors: `... Heimladen kWh (gesamt)`, `... Heimladen Kosten (gesamt)`, and the headline `... Ersparnis ggü. Verbrenner` (with `gefahrene_km`, `heimladen_kosten`, `fremdladen_kosten`, `kosten_ev_gesamt`, `kosten_verbrenner_geschaetzt`, `kraftstoffpreis_live` attributes).
- New pure function `engine.py::calculate_savings` (unit-tested) for the underlying math.

## [0.9.0] - 2026-07-15

### Added

- **Charging duration**: new `... Fremdladung Ladezeit (letzte)` sensor shows how long the most recently confirmed external charge took (detection start to end, in minutes). Previously `duration_min` was computed by the detector but discarded once a charge was confirmed — it's now carried into the history record (`dauer_min`) instead of being lost.

## [0.8.3] - 2026-07-15

### Fixed

- **`idle_timeout_s` never fired if the SoC value stopped changing entirely** (e.g. battery reaches 100 % and the source sensor only reports on change): detection re-evaluation only ran when a *new* SoC sample arrived, so an active session's idle-timeout condition was never checked once the last SoC update happened. Added a periodic 60 s re-check (using the last known signal values) so a stuck-at-plateau session still finalizes on schedule instead of staying silently active forever.

## [0.8.2] - 2026-07-15

### Fixed

- **Home-charging entity picker was filtered to `device_class: power` (e.g. a wallbox's charging-power sensor) but the parsing logic only matched text/boolean values (`"on"`, `"charging"`, ...)** — a numeric power reading like `"7.4"` never matched, so home-charging was silently never detected for anyone using a real power sensor as recommended by the picker. Numeric values are now compared against a 0.1 kW threshold; non-numeric values still fall back to the original text match (e.g. evcc's own `"charging"`/`"on"` status), so existing setups keep working unchanged.

## [0.8.1] - 2026-07-15

### Fixed

- **Editing/deleting a non-newest history entry didn't show up in the UI without a manual reload**: `edit_charge`/`delete_charge` on an older entry (not the most recent charge) correctly updated the stored data, but the last-cost sensor's `historie` attribute — which the [EV Assistant Card](https://github.com/weskona/ev-assistant-card)'s History list reads — didn't get pushed to Home Assistant's state machine, since the sensor's own `native_value` (tied to only the newest entry) hadn't changed. Added `force_update` to the affected sensors so attribute-only changes are always written through. Verified live: repeated the exact failing scenario before and after the fix.

## [0.8.0] - 2026-07-15

### Added

- **Odometer entity picker** in the Vehicle step (step 1): pick your car's mileage sensor (filtered to `device_class: distance`) to have it mirrored on the EV Assistant device itself, grouped with the rest of the vehicle's sensors instead of living only on the source integration's device. Purely a display passthrough — no detection logic depends on it. Optional, no MQTT topic alternative (it's not a detection signal).
- New `... Kilometerstand` sensor (mirrors the configured odometer entity's value and unit) and `... Erstzulassung` sensor (exposes the first-registration date already collected in step 1 as a proper `date`-typed sensor instead of only living in config). Both are diagnostic entities.

## [0.7.0] - 2026-07-15

### Added

- **`ev_assistant.delete_charge` service**: fully removes an already-confirmed history entry (e.g. a falsely detected charge that wasn't actually an external charge), identified by its `erfasst_ts` attribute. Running totals (kWh/cost/count) are adjusted by the removed amount; if the deleted entry was the most recent one, `last_price` resets to the new most recent entry's price (or 0.0 if history is now empty). Not reversible.

## [0.6.2] - 2026-07-14

### Fixed

- **0.6.1's `zip_release` broke HACS's ability to see/install the release entirely**: the release zip wrapped everything under `custom_components/ev_assistant/` (plus `hacs.json`/`README.md`/`LICENSE` at the root), but HACS's `zip_release` mode expects the integration's files directly at the zip root (verified byte-for-byte against HACS's own `hacs.zip` release asset, which has `manifest.json` etc. at the top level, no `custom_components/hacs/` wrapper). The release workflow now zips the *contents* of `custom_components/ev_assistant/` directly.

## [0.6.1] - 2026-07-14

### Fixed

- **HACS download counter always showed 0**: `hacs.json` didn't set `zip_release`/`filename`, so HACS silently fell back to GitHub's auto-generated source archive for each release instead of the `ev_assistant.zip` asset our release workflow uploads — and GitHub only tracks download counts for actual uploaded release assets, not auto-generated source archives. Added `"zip_release": true, "filename": "ev_assistant.zip"` so HACS fetches the tracked asset.

## [0.6.0] - 2026-07-14

### Added

- **`ev_assistant.edit_charge` service**: corrects the kWh/price of an already-confirmed history entry (e.g. a typo noticed after the fact), identified by its `erfasst_ts` attribute. Running totals (kWh/cost) are adjusted by the difference rather than recomputed from the full history, so older entries that have aged out of the stored history (see `HISTORY_MAX`) don't distort the totals.
- The last-cost sensor now also exposes a `historie` attribute with the full stored history list, so tools like the [EV Assistant Card](https://github.com/weskona/ev-assistant-card) can list and select any past entry to correct.

## [0.5.1] - 2026-07-14

### Fixed

- Added the required `brand/icon.png` so the repository passes HACS's brand-assets validation check (previously failed with "does not provide brand assets and is not listed in the Home Assistant brands repository").

## [0.5.0] - 2026-07-14

### Fixed

- **Data loss when a second external charge was detected before the first was confirmed**: `pending` was a single record that got silently overwritten by the next detection (e.g. two charging stops on a road trip before you got around to confirming either) — the first charge's estimate was lost with no notification, no history entry, nothing. `pending` is now a list; detections are appended, never overwritten.

### Added

- `ev_assistant.log_charge` and `ev_assistant.discard_pending` now accept an optional `start_ts` to pick which of several simultaneously pending charges to act on (the value comes from that charge's own `start_ts` attribute). Without it, the oldest pending charge is used (FIFO) — existing automations that don't pass `start_ts` keep working unchanged.
- The pending-charge notification now lists **all** currently open charges (not just the newest) when there's more than one, still using a single notification that replaces itself rather than spamming multiple.
- `binary_sensor ... Fremdladung Erfassung offen` and `sensor ... Fremdladung Schätzung` gained `anzahl_offen` (count) and `offene_ladungen` (the full list) attributes; the oldest charge's own fields remain flattened at the top level for backward compatibility.
- Existing stored data (single dict or `None`) is migrated automatically to the new list format on first startup after upgrading — verified with the exact scenario that surfaced this gap (a real pending charge survived the migration with all its data intact).

## [0.4.3] - 2026-07-14

### Added

- **[EV Assistant Card](https://github.com/weskona/ev-assistant-card)**: a new dedicated Lovelace card, recommended over the `packages/ev_assistant_ui.yaml` helper-entity approach. README updated to point to it.

### Changed

- Sensors now use `_attr_translation_key` instead of hardcoded `_attr_name` (matching the sibling `tariffy` integration's pattern), with the same display text as before — no user-visible change, but this makes the sensors' role machine-discoverable by translation key/unique_id for tools like the new card above.

## [0.4.2] - 2026-07-14

### Documentation

- Substantially expanded README (English first, then German): a detailed "how it works" explanation of the detection state machine, a full worked walkthrough of what happens step by step when an external charge is detected, an "energy estimation methods" reference table for the three calculation sources (`soc`/`power_ac`/`power_dc`), a `Sensors in detail` table replacing the old plain entity list, and a dedicated "example calculations" section covering all four calculations the integration performs (external-charge SoC estimate, power-sensor estimate, efficiency-calibration sample, and logging the real receipt) — all worked examples verified against the actual `engine.py` logic, not just hand-calculated.
- Fixed a small ASCII-transliteration typo in the pending-charge notification text (`geschaetzt` → `geschätzt`).

## [0.4.1] - 2026-07-14

### Fixed

- **`packages/ev_assistant_ui.yaml` broken since v0.4.0's multi-vehicle support**: the bundled save/discard automations never passed `config_entry_id`, which became a required field in `ev_assistant.log_charge`/`discard_pending` — so pressing those buttons always failed validation. The `ev_assistant_pending`/`ev_assistant_logged` events (and the MQTT `.../erfasst` payload) now include `config_entry_id`, and the package automations capture it from the triggering event via a new `input_text.ev_assistant_config_entry_id` helper.
- Removed the price prefill step in that same package, which read a hardcoded entity id (`sensor.ev_assistant_letzter_preis`) that no longer matches the vehicle-based device name — `input_number` already retains its last entered value across restarts, so the prefill was redundant as well as broken.

## [0.4.0] - 2026-07-14

### Added

- **Config flow redesign**: initial setup and editing (Configure) now walk through the same 5 focused steps — Vehicle, Basic signals, Charging power, Output, Detection fine-tuning — instead of a 2-step setup followed by a single 17-field options mega-page.
- **Automatic charge-efficiency calibration**: a new optional wallbox energy meter field (cumulative kWh counter) lets EV Assistant learn the real AC→battery efficiency from your own home-charging sessions (SoC delta vs. measured wallbox energy). After 3 valid sessions the rolling average automatically replaces the manual value for all calculations, live, no restart needed. New sensor `... Ladewirkungsgrad (gemessen)`.
- **Vehicle-based device name**: the HA device is now named after the vehicle (`{Manufacturer} {Model}`, e.g. "Peugeot e-2008") instead of the generic hardcoded "EV Assistant". Existing entries are migrated automatically.
- **Entity pickers filtered by device class**: SoC entity picker restricted to `sensor` + `device_class: battery`; charging-power/home-charging pickers to `power`; the new wallbox energy meter picker to `energy` — much less scrolling through unrelated entities.
- `config_entry_id` is now included in the `ev_assistant_pending`/`ev_assistant_logged` events and in the MQTT `.../erfasst` payload, so automations (including the bundled `packages/ev_assistant_ui.yaml`) can tell which vehicle a charge belongs to when running more than one instance.

### Changed

- Manufacturer + model are now required fields (previously optional free text), as are vehicle and usable battery capacity — SoC and home-charging fields are visually marked as required (`*`) even though they technically allow either an entity or an MQTT topic.
- Sensors renamed with a `Fremdladung` prefix (e.g. "Anzahl Ladungen" → "Fremdladung Anzahl") to distinguish them from the new, unrelated efficiency-calibration sensor, which is derived from home charging, not external charging.
- Proper German umlauts throughout entity friendly names and config-flow text (previously ASCII transliterations like `Schaetzung`, `Entitaet`).
- `packages/ev_assistant_ui.yaml` updated to pass the now-required `config_entry_id` to `log_charge`/`discard_pending`, captured automatically from the triggering event; the fragile prefill of the last price from a hardcoded entity id was removed in favor of `input_number`'s own built-in value persistence.

### Removed

- **KBA/HSN/TSN manufacturer lookup**: only identified the manufacturer from the official German vehicle registry list, not the actual model/variant, so it added a config step without adding real value. Replaced by simple, direct manufacturer/model text fields.

### Documentation

- Bilingual README (English first, then German), including a documented known limitation for the bundled UI package files.
- Added `tests/test_engine.py` coverage for the new `EfficiencyCalibrator`/`average_efficiency` logic (8 new tests, 17 total, all pure-Python/pytest, no Home Assistant dependency).
