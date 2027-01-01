🇬🇧 English · [🇩🇪 Deutsch](Panel-Tour-DE)

# Panel Tour

EV Assistant registers one **sidebar panel** automatically — no extra setup beyond the integration itself. The sidebar entry **"EV Assistant"** (`/ev-assistant`, icon `mdi:ev-station`) shows the **Glow card** (`mg-car-dashboard`) from [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard). Since 0.99.76 it is the **only** panel; the former classic panel was removed (see [What happened to the classic panel](#what-happened-to-the-classic-panel)).

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/overview-en.png" alt="Overview page of the Glow panel" width="100%">
</p>

If you have more than one vehicle (more than one EV Assistant integration entry), an arrow next to the vehicle name opens a vehicle selection; every page shows the selected vehicle's data. With a single vehicle it stays out of the way.

The card has four pages, switched in the bar at the top:

| Page | What it is for |
|---|---|
| [Overview](#overview) | The vehicle now: SoC, range, status, live charging, history, charge management, trip log, leasing/usage. |
| [Profile & analysis](#profile--analysis) | Your week, what tomorrow needs, and longer-term analyses. |
| [Charging & costs](#charging--costs) | Every charge of a chosen period with sums, breakdown and the comparison against a combustion car. |
| [Settings](#settings) | Maintenance, charging cards, vacation, vehicle image, data backup, event log. |

## Overview

- **Vehicle**: name, SoC with bar and range, the status (driving / plugged in / charging), last trip, last charge, and KPIs (average consumption, odometer, costs this year, total savings).
- **Charging**: the live session — kWh so far, power, current per phase, duration, solar share (ring), PV/grid split, costs and price. A menu button next to it opens the charge-mode menu.
- **History**: bars of the charged energy per day/hour (6 h, 24 h, 3 d, 7 d, 30 d) split into PV/battery and grid, with the state-of-charge curve over it.
- **Charge management** (needs evcc, see [Automatic evcc Mode / SoC Control](Automatic-evcc-Mode-Control)): the mode — *Automatic* (EV Assistant steers evcc from your usage profile), *Manual* (Smart · off / once / always, or Fast), *Full charge* (the weekly balancing charge) — plus the **charge limit**, the **minimum solar share** of the economic cap, the **buffer** (in km when the consumption is known, see [Buffer in km](Automatic-evcc-Mode-Control#buffer-in-km)) and the **charge plan**: a target (in % or km) and a time, set and cleared right in the card. While the consumption is known, the card shows the target with "≈ km" and below it minimum / target / rest of today / PV for the car (without a known consumption it stays at % or kWh); with the gentle top-up active it also shows its state with reason and times.
- **Trip log**: the latest trips; the arrow opens the full list with editing, deleting and logging a trip by hand. Since 0.99.84 (card v4.0.8) the edit dialog has a **"Sonderfahrt"** (special trip) switch; special trips carry a golden "Sonderfahrt" badge in the list (see `sonderfahrt` on [Services](Services)). The switch only appears if ev_assistant offers the `sonderfahrt` service. On save the card calls `edit_trip` and then `sonderfahrt`, but only if the switch was changed.

  Schematic sketch (not a screenshot):

  ```
  Edit trip
  ┌──────────────────────────────────────┐
  │ Start place [ Home               ]   │
  │ End place   [ Work               ]   │
  │ km          [ 43                 ]   │
  │ …                                    │
  │ Special trip                 ( ●  )  │  ← new (only if the service exists)
  │                                      │
  │        [ Cancel ]  [ Save ]          │
  └──────────────────────────────────────┘
  Trip log list:  Tue 17.11.  Home → Work  43 km  [Special trip]
  ```
- **Leasing / Usage** tile: with a leasing contract, the mileage budget (kilometers still allowed, remaining daily budget, a marker where the linear plan says you should be today); otherwise the usage figures. Without a contract the leasing part stays hidden (see `leasing_km_vor_ruecklauf` on [Sensors & Entities](Sensors-and-Entities)).

**Open charges and trips.** When a charge or trip is waiting for confirmation, the card says so and a dialog lets you confirm it (with the real kWh/price from the receipt, charging card and provider) or discard it. "All charges" lists every charge; they can be edited or deleted there later.

## Profile & analysis

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/profil-analyse.png" alt="Profile & analysis" width="100%">
</p>

- **Your week**: per weekday the average driving (range in km, kWh in the tooltip), the house consumption, the hours the vehicle is typically plugged in, and the typical morning **departure** (`HH:MM`; `n/4` while fewer than 4 valid measurements exist; `?` if the times are inconsistent (on such a weekday the card shows the earliest measured departure next to the question mark since Glow card v4.0.5); `–` without a measurement; if earlier measurements were dropped as outliers, a hint with the earliest measurement appears on that weekday). Tomorrow and today are highlighted. See [Usage Profile Deep Dive](Usage-Profile-Deep-Dive) and the sensors `usage_profile`, `house_usage_profile`, `plug_window`, `morning_departure` on [Sensors & Entities](Sensors-and-Entities). The vehicle profile needs at least 7 days of trip log before it shows anything; the house profile fills day by day, a weekday never observed stays empty instead of showing 0.
- **Tomorrow**: a plain-language recommendation ("charging can wait"), what is available, what tomorrow needs, the buffer, how much of the forecast PV yield is left for the car (needs `pv_forecast_entity`, see [Configuration](Configuration)); since 0.99.79 the recommendation uses exactly this PV that is left for the car (forecast minus the expected house consumption), not the raw forecast, so it agrees with the charge control, and how long the energy lasts according to the profile.
- **Analysis** (tap a tile for details): battery capacity and equivalent full cycles, consumption by outside temperature (needs `outside_temp_entity`; since 1.1.1, card v4.0.14, with Glow v4.0.13: under each bar the number of trips and the kilometres, e.g. "14 trips" and below it "212 km", or "1 trip"; bands with fewer than 3 trips are shown in grey instead of a consumption value, with the hint "Not enough trips yet (min. 3) for an average", so you can see that data is already being collected there; a dashed line shows the average over all temperatures, "Ø x kWh/100 km", weighted by kilometres over the bands that have a value, otherwise the average consumption of EV Assistant; needs EV Assistant 1.1.0 or newer for the attribute `fahrten_nach_temperatur`, without it the card stays as before; suggested by @deepblue120 in #121), costs per 100 km, self-sufficiency (the dialog shows the PV share of your home charging and its savings), the charging locations (home vs. external, with an AC/DC split), fast charging and the top provider (`charging_location_breakdown`).
- **Grid top-up** ("Netz-Zuschuss"): the [economic cap](Automatic-evcc-Mode-Control) as a scale from the feed-in tariff to the grid price, with the current blended price and the threshold — shown whenever evcc reports live tariffs.

## Charging & costs

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/laden-kosten.png" alt="Charging & costs" width="100%">
</p>

- **Period**: day, week, month, year or total, with previous/next navigation.
- **Charged**: bars per day by source (home PV, home grid, external AC, external DC), plus energy, costs, average price, distance, consumption and EUR/100 km — each compared with the previous period.
- **Breakdown**: kWh, cost and price per source, including charging-card fees. Home PV is valued at the feed-in tariff, the rest of the home cost counts as grid.
- **Charges in the period**: sortable by date, amount or cost; tap one to open it. Home charging without evcc (generic wallbox method) is listed too, since 1.1.3; sessions that begin after the update also show start time, duration and SoC at start and end (earlier ones show the end time only).
- **Combustion-car comparison**: savings in the period and since setup, EUR/100 km against the combustion car, liters and CO₂ saved (from the settings of the comparison, see [Configuration](Configuration)).

## Settings

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/einstellungen.png" alt="Settings and maintenance" width="100%">
</p>

- **Maintenance**: recurring items (HU/TÜV, inspection, tires, or freely named) with a status (OK / due soon / overdue), the earliest-due criterion, the last service and optional costs; mark done, edit, delete. See the `wartung_faellig` sensor and the `*_maintenance` services on [Services](Services).
- **Charging cards**: subscription cards of external-charging providers with a monthly fee, start and optional end date, fee tiers (e.g. when a reduced introductory price ends) and the accrued cost. A card is *what you paid with*; the **provider** field of a charge is *where you charged*, and a charge can have either, both or neither (see `anbieter` on `charging_location_breakdown`).
- **Vacation**: starts a vacation (also retroactively) so the days do not count into the usage profile and the evcc control pauses (`urlaub_entity`, see [Configuration](Configuration)).

  **Vacation calendar** (since 0.99.85, card v4.0.8): a tile below the vacation card, shown only if ev_assistant offers `set_urlaub_zeitraum`. Month view, week starts on Monday, you can page into the past and future; set vacation days are marked, today is outlined. Tap the start day first, then the end day; the same day twice sets a single day. Whether days are set or removed depends on the start day (if it already lies in a vacation range, days are removed). Removing days up to and including today asks first and warns that consumption values already removed do not come back. Below, a list of the current and upcoming ranges with a remove button each. If the vacation switch is on, a note says so. Since 0.99.90 (card v4.0.9) the calendar also shows the events of the vacation calendar (`urlaub_kalender_entity`, since 0.99.88): **read-only**, hatched, with the time on partial days; in the list they have no remove button, and the legend tells "by hand" from "from calendar (display only)". The card asks again each time the settings are opened. Since 0.99.92 the card is v4.0.11 (sync only). The card still only says "Vacation backdated" after `urlaub_seit`; the notification in Home Assistant that lists the days is new (0.99.87, see `urlaub_rueckgaengig` on [Services](Services)).

  Schematic sketch (not a screenshot):

  ```
  Settings › Vacation
  ┌──────────────────────────────────────┐
  │  ‹   December 2026   ›               │
  │  Mo  Tu  We  Th  Fr  Sa  Su          │
  │  .   1   2   3   4   5   6           │
  │  7   8   9  10  11  12  13           │
  │ 14  15  16  17  18  19  20           │
  │ 21  22  23 [24][25][26][27]          │  ← set vacation days
  │[28][29][30][31]  .   .   .           │
  │                                      │
  │  Ranges                              │
  │  24.12.2026 – 31.12.2026   [Remove]  │
  └──────────────────────────────────────┘
  Tap: start day, then end day. Same day twice = a single day.
  ```

  Schematic sketch (not a screenshot), vacation days set by hand and events from the vacation calendar:

  ```
  Settings › Vacation                    ‹  December 2026  ›
   Mo  Tu  We  Th  Fr  Sa  Su
   …  22  23 [24][25][26][27]      [..] = set by hand (solid)
  [28]{29}{30}{31}  .   .   .       {..} = from calendar (hatched)
        from 14:00                   "from 14:00" = partial day, only the time from the start counts
   ■ by hand   ▨ from calendar (display only)
   Current and upcoming ranges
    24.12.2026 – 28.12.2026            [Remove]
    29.12.2026 14:00 – 31.12.2026   ▨ from calendar
  ```
- **Vehicle image**: upload an optional picture (JPEG/PNG/WebP, up to 10 MB); metadata such as GPS is removed. The image goes through Home Assistant's standard upload and the `set_vehicle_image` / `clear_vehicle_image` services (see [Services](Services); the contract for external cards is on [Sensors and Entities](Sensors-and-Entities#vehicle-image-for-external-cards)).
- **Data**: *Backup* (administrators only) downloads the complete persistent data (trip log, charge history, charging cards, maintenance plan, all "since setup" anchors, event log — never the configuration) as a JSON file; *Restore* reads such a file back and replaces everything (a safety backup is taken first and the integration reloads, see `export_backup` / `restore_backup` on [Services](Services)). The **trip log** can be exported and imported as CSV/JSON. **Key figures since setup** can be reset or corrected by hand if bad sensor data skewed them (not reversible, see `reset_lifetime_kpis`).
- **Event log**: the last ~14 days of the persistent event log (mode changes, detected/confirmed/discarded charges and trips, repair-issue transitions) as a live view and as a download for bug reports (see `export_event_log` on [Services](Services)). Administrators only since 1.1.3; other users do not see this block.
- **Dashboard card** (administrators only, since 1.1.3): see below.

## Dashboard card and who sees what

The panel is the Glow card, which now lives in this repository (author: [deepblue120](https://github.com/deepblue120), who maintains it here together with weskona; the history up to v4.0.14 stays in `glow-dashboard`). Under *Settings → Dashboard card* an administrator can switch the card **on**: EV Assistant then loads it on every Home Assistant page, so `type: custom:mg-car-dashboard` works on normal dashboards without a Lovelace resource (add `car: {ev_assistant_entry: <config entry ID>}` or the card options as in the card's own settings). The switch is **off by default** and applies to the whole instance; switching it off takes effect on the next page load. If you already load the card as a resource from `glow-dashboard`, HACS or `/config/www`, leave the switch off or remove that resource (two copies are harmless, the first one loaded wins). The setting is stored in `.storage/ev_assistant.settings`.

**Who sees what:** every logged-in Home Assistant user can use the panel, so every user sees the trip log (with start and destination places) and the charge history in it. Administrators only: backup, restore, resetting the key figures, the event log and the dashboard-card switch (services `export_backup`, `restore_backup`, `reset_lifetime_kpis`, `export_event_log` and the event-log command refuse other users; automations and scripts without a user still work). Exports are never written to `/config/www`, because Home Assistant serves that folder without login; the panel saves them through your logged-in connection.

## What happened to the classic panel

The classic panel "EV Assistant (klassisch)" was removed in **0.99.76** (issue #12). Where its tabs went:

| Former tab | Now |
|---|---|
| Overview (Beta) | Overview |
| Vehicle (home/external charging, trip log) | Overview (trip log, charge history) and Charging & costs |
| Usage Profile | Profile & analysis |
| Analysis | Profile & analysis and Charging & costs |
| Leasing | Leasing tile on the Overview |
| Ladekarten, Wartung | Settings |
| Einstellungen | Settings |

Gone without a replacement: the options to **hide tabs** and to **rearrange the cards** (the services `set_hidden_tabs` and `set_panel_layout` were removed; automations that call them must drop those calls). Three displays of the classic panel came back with Glow card v4.0.4 (EV Assistant 0.99.77): the range in km on the charge control (target and minimum / target / rest of today / PV for the car), the state and reason of the [gentle top-up](Automatic-evcc-Mode-Control#gentle-top-up), and a hint on the typical morning departure when earlier measurements were dropped as outliers.

## Technical details

- **Configuration**: the panel hands its configuration (vehicle selection, entities, config entry, evcc vehicle name) to the card, together with `api_version` (currently `1`). The card compares it with the version it expects and warns on a mismatch.
- **Language**: the card follows the Home Assistant user language (`hass.locale.language`): `en…` shows English, everything else German. Numbers and dates follow your HA locale.
- **Font**: the card bundles its font ("Outfit"); it makes no request to Google Fonts and looks the same without internet access.
- **Card copy**: the integration ships the card file. The version is in `frontend/GLOW_VERSION`; the file is synchronized from glow-dashboard and never edited in this repository (see [Architecture and Contributing](Architecture-and-Contributing)). The card also works on its own as a Lovelace card from glow-dashboard.
- **If it does not appear**: the Home Assistant log shows "EV Assistant Panel konnte nicht registriert werden" (a warning with the reason). After an update, reload the page with a hard refresh (Ctrl+Shift+R) or restart the Companion app; the panel adds a cache key from the card file's modification time to its URL.

_Demo data from the Glow card project; some screenshots show the German interface._
