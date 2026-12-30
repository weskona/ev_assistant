🇬🇧 English · [🇩🇪 Deutsch](External-Charge-Detection-Deep-Dive-DE)

# External Charge Detection — Deep Dive

The principle in one sentence: **if the battery SoC rises while the home-charging signal is off, the car must be charging elsewhere.** No GPS, no manufacturer API, no list of charging stations needed. This page walks through exactly how `ChargeDetector` (engine.py) turns a raw stream of SoC readings into confirmed external-charge sessions from that one idea, including its edge cases.

## The core parameters

| Parameter | Default | Role |
|---|---|---|
| `start_delta` | 1.0 (config default; the pure `ChargeDetector` class itself defaults to 3.0, but the config flow always applies 1.0) | Minimum SoC rise above the last resting value to start a session. |
| `noise` | 0.5 | Jitter tolerance while tracking the session's peak SoC. Must be smaller than `start_delta` — enforced in the config flow — otherwise noise alone could reach `start_delta` and every reading would look like a charge start. |
| `idle_timeout_s` | 600 (10 min) | Ends a session if no new peak is reached for this long — but only when no plug signal is configured (see below). |
| `drop_ends` | 1.0 | Ends a session immediately once SoC drops this many points below the tracked peak. |

## Starting a session

A session starts when `soc - anchor_soc >= start_delta`. The "anchor" is the last resting SoC value — wherever the vehicle was sitting before this rise began.

A rise does **not** start a session while the home-charging signal is on, and — since 0.99.32 — not while the vehicle is confirmed connected to **your own charge point** (see the next section). In both cases the anchor simply follows the SoC.

## Not while connected to your own charge point (`home_connected`)

After a home charge ends, the SoC can keep creeping up for hours (BMS cell rebalancing: 60 → 61 → 62 %) while the car is still plugged into the wallbox and the charging power is long 0 W. Once "home charging" is off, such a rise would look exactly like a charge at a foreign station. So the detector gets one more signal, `home_connected` — "the vehicle is connected to your own charge point" — and while it is true, no external charge is started, however large the rise; the anchor just follows the SoC.

The signal comes from, in this order:

1. the optional **wallbox "connected" sensor** (`wallbox_connected_entity`, see [Configuration](Configuration)), if configured;
2. otherwise evcc's charge-point field `connected` of the configured charge point — if evcc reports a *different* vehicle on that charge point (multi-vehicle household), it is not used for this vehicle.

**Only effective with one of the two.** Without either, `home_connected` stays unknown and the behaviour is unchanged. The optional plug sensor (`plug_entity`) is deliberately **not** used for this: it is also "on" at a foreign charging station, where the rise is exactly the external charge to be detected.
## Tracking the peak, and what `noise` actually gates

While a session is active, each new reading only updates the tracked peak if it exceeds `peak_soc + noise`. A reading that doesn't clear that bar is otherwise inert — it neither raises the peak nor resets the "last rise" timestamp used for the idle timeout, and it doesn't trigger the drop-ends check either. This is what makes `noise` purely a *stability* filter on the peak, separate from `start_delta` (which only gates whether a session starts at all).

## Ending a session — three different paths

1. **A real drop**: `soc < peak_soc - drop_ends` → the session finalizes immediately. This is the fast, confident path — the vehicle actually started discharging again (drove away).
2. **Idle timeout** — *only* when no plug entity is configured (`plugged_in is None` for every sample): no new peak for `idle_timeout_s` seconds → finalize. This is a timing-based guess, since without a plug signal there's no other way to know the session is really over.
3. **Confirmed unplugged** (`plug_entity` configured, debounced): ends the session *immediately*, regardless of `idle_timeout_s`. This is why configuring `plug_entity` is worth it for a vehicle with coarse/infrequent SoC reporting — a confirmed "plugged in" state actively **suppresses** the idle-timeout path entirely, so a session simply never times out while the car is still connected, no matter how long between real SoC updates.

## The regen-braking guard

Without a plug signal, any SoC rise while driving (e.g. from regenerative braking) could look like the start of an external charge. With `plug_entity` configured, a SoC rise while *confirmed unplugged* is checked against `IMPLAUSIBLE_REGEN_DELTA_PCT` (15 percentage points): below that, it's treated as normal regen and just moves the tracked anchor up without starting a session; at or above it, it's judged far too large for regen and treated as a real charge that was missed during a telemetry gap — a session starts anyway.

## Merging a falsely split session

Even with reasonable settings, a coarse/infrequent SoC source can occasionally still trip the idle timeout mid-charge, ending a session that then "restarts" moments later as a second one. Before creating a new pending entry, a newly finalized charge is checked against the most recent still-pending one: if its `soc_start` is at or above the previous entry's `soc_end` (minus a small tolerance, 0.5 points) — i.e. **no real SoC drop happened in between**, meaning no driving occurred — it's merged into the existing entry instead of creating a second, separate pending charge.

## The plausibility check (`MAX_PLAUSIBLE_CHARGE_KW = 150`)

Three independent guards, each rejects only the implausible *piece*, not the whole detector state:

- **At the start step**: the rise that would *start* a session is checked the same way (SoC rise vs. the time since the anchor). A brief dip that recovers — e.g. 79 % → 74 % for 2.5 s (wake-up glitch) and straight back — would otherwise move the anchor down and make the recovery look like a 74 → 79 % charge; four points in 2.5 s is physically impossible, so the anchor is just moved and nothing starts. Real charges, including ones missed over long telemetry gaps, are unaffected (their rise spans enough time).

- **Mid-session, per rise-step**: if a single incremental rise implies more than 150 kW (computed purely from the SoC delta and elapsed time), that one sample is ignored — the peak and "last rise" timestamp don't advance for it, but the session otherwise continues normally. This catches a momentary sensor glitch (e.g. a multi-percent jump within milliseconds) without discarding an otherwise-real session.
- **Whole session, at finalization**: if the *entire* session's average implied charging rate exceeds 150 kW, the whole session is discarded rather than logged as an implausible external charge. A genuinely long session (e.g. one that spans a multi-day telemetry gap) stays unaffected, since its long real duration keeps the average rate low even for a large SoC jump.

None of these checks touches a SoC *drop* — that's a completely separate code path (driving/standby discharge) that these guards don't watch at all.

## Which energy figure gets used

If a vehicle power entity is configured and reported real power during the session, that power-integration figure is used — it's more precise than a plain SoC-delta estimate. But it's checked for plausibility first: if the power-based energy is implausibly low compared to what the SoC delta alone implies (below 60% of the SoC-based estimate — e.g. a power sensor that silently stopped reporting mid-session), it falls back to the SoC-delta estimate instead of trusting an obviously-too-low power reading. Without a power entity at all, it's always the SoC-delta estimate (`soc_delta% × usable_kWh`).
