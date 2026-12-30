🇬🇧 English · [🇩🇪 Deutsch](Home-DE)

# EV Assistant Wiki

The full documentation for EV Assistant lives here. The [README](https://github.com/weskona/ev_assistant#readme) stays short on purpose — features, installation, and a quick pointer to these pages. Start with **Configuration** if you're setting up the integration for the first time.

**Status:** stable since 1.0.0 — services, sensor IDs and attributes, config keys and WebSocket commands only change in a breaking way with the next major version, see [FAQ / Troubleshooting](FAQ-Troubleshooting#stability-promise-since-100).

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/overview-en.png" alt="Overview page of the Glow panel" width="100%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/profil-analyse.png" alt="Profile & analysis" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/laden-kosten.png" alt="Charging & costs" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/einstellungen.png" alt="Settings and maintenance" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/menu-lademodus.png" alt="Charge mode menu" width="49%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-ladungen.png" alt="All charges dialog" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-fahrten.png" alt="All trips dialog" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-autarkie.png" alt="Self-sufficiency dialog" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-bestaetigen.png" alt="Confirm an external charge" width="49%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/handy.png" alt="Phone layout" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/handy-kosten.png" alt="Costs on the phone" width="49%">
</p>

_Demo data from the Glow card project; some screenshots show the German interface._

## Reference

- **[Configuration](Configuration)** — the full 9-step setup flow, every option explained.
- **[Sensors & Entities](Sensors-and-Entities)** — every sensor/binary sensor this integration exposes, with all attributes.
- **[Services](Services)** — every service call, with parameters.
- **[Panel Tour](Panel-Tour)** — a walkthrough of the sidebar panel (the Glow card): its four pages, and what happened to the classic panel.
- **[How It Works (diagrams)](How-It-Works)** — seven diagrams: overview, charge and trip detection, usage profile, key figures, storage and the panel.

## Deep dives

- **[Automatic evcc Mode Control](Automatic-evcc-Mode-Control)** — how the day-ahead `pv`/`now` decision, the PV-surplus carryover, the real-time override, its economic cap, the home-battery priority, and the charge plan all fit together, with worked examples.
- **[Charge Control: a Day in Diagrams](Charge-Control-Day-Walkthrough)** — the same logic as timelines: one diagram per situation, with all mode changes.
- **[External Charge Detection](External-Charge-Detection-Deep-Dive)** — the exact state machine behind `ChargeDetector`: starting/ending a session, the regen-braking guard, merging a falsely split session, and the plausibility checks.
- **[Usage Profile & Recency-Weighting](Usage-Profile-Deep-Dive)** — the live-SoC ratchet vs. the trip log, the 8-day sliding window model, vacation exclusion, and the migration for existing installs.
- **[Tips and Tricks](Tips-and-Tricks)** — Home Assistant tricks that work around a real EV Assistant limitation, e.g. handling multiple possible drivers for trip location without any code change.
- **[Architecture & Contributing](Architecture-and-Contributing)** — the module layout, why the engine/coordinator split matters, and a step-by-step guide to adding a new sensor.
- **[FAQ / Troubleshooting](FAQ-Troubleshooting)** — setup issues plus behavior questions that come up once the automatic evcc control is running, e.g. "why is my car charging right now", "why did it charge overnight instead of waiting for solar", "the mode shows `smart` in evcc, is that a bug".

## Other resources

- [CHANGELOG](https://github.com/weskona/ev_assistant/blob/main/CHANGELOG.md) — what changed in each version.
- [Issues](https://github.com/weskona/ev_assistant/issues) — bug reports and feature requests.
- [README (Deutsch)](https://github.com/weskona/ev_assistant/blob/main/README.de.md) — the German mirror of the main README.
