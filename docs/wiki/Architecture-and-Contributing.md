🇬🇧 English · [🇩🇪 Deutsch](Architecture-and-Contributing-DE)

# Architecture & Contributing

A tour of how the codebase is organized, for anyone wanting to read the code or contribute a change. For PR mechanics and the two core code conventions (docstrings explain *why*, external dependencies degrade gracefully), see [CONTRIBUTING.md](https://github.com/weskona/ev_assistant/blob/main/CONTRIBUTING.md) first — this page goes deeper into *why* the codebase is shaped the way it is and walks through adding something new.

## The module layout

| File | Role |
|---|---|
| `engine.py` | **Pure logic only.** No Home Assistant imports, no I/O. Every calculation — charge detection, mode decisions, cost math, usage-profile windows — lives here as plain functions/classes operating on plain values. This is what makes it exhaustively unit-testable without spinning up a fake Home Assistant instance. |
| `coordinator.py` | **The HA wiring.** `EvAssistantCoordinator` reads configured entities, calls into `engine.py` for every decision, persists state (`homeassistant.helpers.storage.Store`), and exposes services. By far the largest file, even though parts were split off (next row) — it's the one place that actually talks to Home Assistant, evcc, and disk. |
| `data_transfer.py` / `maintenance.py` / `charge_cards.py` / `leasing.py` / `notifications.py` | **Split off from `coordinator.py`** (before 1.0): trip-log import/export and backup/restore (`DataTransfer`), maintenance plan (`Maintenance`), charging cards (`ChargeCards`), leasing mileage budget (`Leasing`), push and persistent notifications (`Notifications`). Each class holds no state of its own, only a reference to the coordinator ("host"); the state stays in the coordinator, which keeps all these methods with the same names and signatures and just passes the calls through. |
| `sensor.py` / `binary_sensor.py` | Thin `SensorEntity`/`BinarySensorEntity` subclasses. A sensor's job is almost always just "read one thing from the coordinator and format it" — the coordinator, not the sensor class, holds any actual logic. |
| `entity.py` | The shared `EvAssistantEntity` base class (device grouping via `DeviceInfo`). |
| `config_flow.py` | The 9-step setup flow and its identical options-flow counterpart. |
| `const.py` | Every `CONF_*`/`DEFAULT_*` constant, each with a comment explaining what it gates and why it's opt-in/off-by-default where applicable. |
| `evcc_client.py` | A minimal REST client for evcc's own `/api/state`/`/api/sessions` — no evcc-specific logic beyond fetching, degrading to `None`/`[]` on any failure. |
| `diagnostics.py` / `websocket_api.py` | Diagnostics download support and the panel's websocket commands, respectively. |
| `frontend/ev-assistant-glow-panel.js` / `frontend/mg-car-dashboard.js` | The sidebar panel: a small wrapper custom element that embeds the Glow card. The card file is a copy of a pinned release of [glow-dashboard](https://github.com/deepblue120/glow-dashboard) (`frontend/GLOW_VERSION`), synchronized by a workflow and never edited by hand; the wrapper hands the panel configuration (`api_version`) to it. |

## Why the engine/coordinator split matters in practice

If you're fixing a bug or adding a feature, ask first: *is this a decision, or is it plumbing?* A decision (should the mode be `pv` or `minpv`, is this SoC delta plausible, what's tomorrow's typical need) belongs in `engine.py` as a pure function with its own unit tests in `tests/test_engine.py`. Plumbing (which entity to read, when to call the decision function, what to persist) belongs in `coordinator.py`, tested at the HA level in `tests/ha/*.py`.

Getting this split right is what makes `tests/test_engine.py` able to test hundreds of edge cases in milliseconds, no HA instance required — and it's the main thing code review will push back on if a PR puts real decision logic inline in `coordinator.py` instead.

## Tests

- **`tests/test_engine.py`** — pure `engine.py` logic. No `hass` fixture needed; runs as plain Python.
- **`tests/ha/*.py`** — HA-level wiring, one file per feature area (e.g. `test_evcc_mode_control.py`, `test_urlaub_ausreisser.py`). Uses `pytest-homeassistant-custom-component` with `MockConfigEntry`; nearly every file has its own small `_make_coordinator(hass, coordinators, entry_id, options=None)` helper at the top.

**Important:** anything importing `custom_components.ev_assistant.*` by dotted path only resolves *after* the `hass` fixture has run (it's what makes the custom integration importable in the test environment) — always do that import inside a test function, never at module level. A module-level import will pass locally by accident (if your working directory happens to contain a real `custom_components/` folder) but fail in CI.

Run everything with:

```bash
ruff check .
pytest tests -q
```

**End-to-end in a real HA instance (no car needed):**
- External charge: call `ev_assistant.simulate_event` with `config_entry_id`, `soc_start: 32`, `soc_end: 74`. Expect a notification and `binary_sensor ... External Charge Detection Open` to turn on. Confirm via the panel.
- Trip: call `ev_assistant.simulate_trip` with `config_entry_id`, `km: 12.5`. Confirm via the panel, then call `export_fahrtenbuch` (Developer tools → Actions, with response) and verify the CSV text in the response.

## Walkthrough: adding a new sensor

1. **Decide where the logic lives.** If it's a genuinely new calculation, add a pure function to `engine.py` with tests in `tests/test_engine.py` first.
2. **Add a coordinator method** in `coordinator.py` that gathers whatever entities/state it needs and calls into `engine.py`. Add HA-level tests in the relevant `tests/ha/*.py` file (or a new one). If the method was split off (see the module table), change it in its class; the pass-through in the coordinator stays unchanged, and `tests/ha/test_split_delegates.py` checks signature and forwarding.
3. **Add the sensor class** in `sensor.py`: subclass `EvAssistantEntity, SensorEntity`, set `_attr_translation_key`, implement `__init__(self, coordinator, entry): super().__init__(coordinator, entry, "your_key")` and a `native_value` property (and `extra_state_attributes` if it needs any). Register the instance in `async_setup_entry`'s list.
4. **Add translations**: the same `"your_key": {"name": "..."}` entry under `entity.sensor` in `strings.json`, `translations/de.json`, and `translations/en.json` — all three, or the entity falls back to its raw key as a name.
5. **Document it**: a row in the [Sensors & Entities](Sensors-and-Entities) wiki page (both English and German), and a `CHANGELOG.md` entry (root **and** the copy under `custom_components/ev_assistant/CHANGELOG.md` — this project deliberately keeps two copies in sync, since HACS reads the nested one).
6. **Run `ruff check .` and `pytest tests -q`** before opening the PR.

## Stable interfaces (since 1.0.0)

Since 1.0.0 the services and their parameters, the unique IDs and documented attributes of the sensors, the config-flow and options keys and the WebSocket commands `ev_assistant/*` only change in a breaking way with the next major version. [docs/stable-interfaces.md](https://github.com/weskona/ev_assistant/blob/main/docs/stable-interfaces.md) is generated from the code by `.github/scripts/gen_interfaces.py`, and a test fails when the code and that page differ. If you add, rename or remove a service, field or entity, run the script and look at the diff: a removed or renamed entry is a breaking change and needs a major version and a CHANGELOG entry. Additive changes (new services, optional fields, entities, attributes, config keys with a default) are allowed. See also [FAQ / Troubleshooting](FAQ-Troubleshooting#stability-promise-since-100).

## Deployment note (maintainer-specific, not needed for a PR)

Releases are tag-triggered (`vX.Y.Z` → GitHub Actions builds `ev_assistant.zip` and creates a release). Since 0.99.60 the tag is created automatically: after a merge to `main` that raises the version in `manifest.json`, `auto-tag.yml` waits for a green `Validate` on that commit, checks that both `CHANGELOG.md` files have a `## [X.Y.Z]` section, tags the commit (stable versions `X.Y.Z` only) and starts `release.yml` via `workflow_dispatch` on the tag (a tag pushed with the built-in token does not trigger other workflows by itself). Merges without a version bump, such as the Glow card syncs, create nothing. Raising the version and writing the CHANGELOG entry stays manual; a tag pushed by hand works as before. A release bundling several versions' worth of changes gets its GitHub release body patched afterward to include all the bundled `CHANGELOG.md` sections, since the auto-created release only includes the single version matching the pushed tag.

**Release guard:** before a release is published, `.github/scripts/check_release.py` checks that `manifest.json` exists, is not empty, is valid JSON with `domain`/`name`/`version`, that `version` equals the tag without the `v` (suffix tags such as `v0.99.42-glow.2` are compared in full), that `hacs.json` is valid and that `CHANGELOG.md` has a section for the version (error for stable tags, warning for pre-releases). `release.yml` runs it against the checkout and again against the finished `ev_assistant.zip`, after hassfest, Ruff and pytest (`validate.yml` is reused; the HACS validation is left out in the tag context because it already runs on every push to `main`). Since 0.99.59 it also fails when the zip lacks a panel module, the Glow card or `GLOW_VERSION`, and it requires the two `CHANGELOG.md` files to be identical. Tests: `tests/test_check_release.py`.

**Glow card copy:** `frontend/mg-car-dashboard.js` is a verbatim copy of [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard) at the tag in `frontend/GLOW_VERSION`; it is never edited here (changes belong upstream). `sync-glow.yml` opens a pull request when a newer `v*` tag exists (daily and on demand), and `glow-sync-check.yml` fails a pull request whose card file differs from that tag. Since 0.99.65 the PR also raises the patch version in the manifest and adds a `## [X.Y.Z]` section to both `CHANGELOG.md` files, so merging it creates the release by itself (`auto-tag.yml`); the CHANGELOG text is only the card version and can be completed in the PR before merging. The bump only happens if the current version is already tagged. If `main` moves while a sync PR is open (manifest and CHANGELOG conflict), running `Sync Glow card` again rebuilds the PR from the current `main`.
