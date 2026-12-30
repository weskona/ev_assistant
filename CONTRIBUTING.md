# Contributing to EV Assistant

This is a solo-maintained hobby project — contributions are welcome, but please keep expectations proportionate to that.

## Reporting bugs / requesting features

Open a [GitHub Issue](https://github.com/weskona/ev_assistant/issues). For a bug, include your Home Assistant version and, ideally, a debug log (`custom_components.ev_assistant: debug` — see the README's Troubleshooting section).

## Pull requests

1. Fork the repo and create a branch off `main`.
2. Make your change.
3. Before opening the PR, make sure both of these pass locally:

   ```bash
   ruff check .
   pip install -r requirements_test.txt   # first time only
   pytest tests -q
   ```

4. Open the PR against `main` with a short description of what changed and why.

## Beta releases

Risky changes (for example to stored data) first go to the long-lived branch `beta` and are tested as a pre-release before they reach `main`:

1. Open the PR against `beta`. Set the version in `custom_components/ev_assistant/manifest.json` to `X.Y.Z-beta.N` (for example `1.1.3-beta.1`) and add a `## [X.Y.Z-beta.N]` section to both `CHANGELOG.md` files.
2. After the merge, the workflow "Auto tag" creates the tag `vX.Y.Z-beta.N` and the "Release" workflow builds a **pre-release**. In HACS it is only offered with "Show beta versions"; normal users stay on the stable release.
3. Further fixes during the beta phase raise `N`. When the beta has proven itself, the change goes to `main` with the stable version `X.Y.Z` (and a `## [X.Y.Z]` section), which creates the stable release.
4. Keep `beta` current by merging `main` into it after each stable release.

## The Glow card

The panel's interface, the Glow card (`custom_components/ev_assistant/frontend/mg-car-dashboard.js`), was written by [deepblue120](https://github.com/deepblue120) and has lived in this repository since 1.1.3-beta.8; there is no synchronisation with another repository any more. Changes to the card are normal pull requests (target `beta`, see above):

- Add an entry to [docs/glow-card/CHANGELOG.md](docs/glow-card/CHANGELOG.md) and raise `VERSION` at the top of the card.
- Every text goes through `T("…")` with an English entry in `I18N.en`; check with `node scripts/glow/check-i18n.mjs` (also `node --check` on the card). The workflow "Glow card check" runs both.
- The card talks to the integration through the WebSocket commands and the panel configuration (`api_version`, see `docs/stable-interfaces.md`). Changes there belong in the same pull request as the matching change of the integration, and raise `_PANEL_API_VERSION` and `EVA_API_VERSION` together if they are incompatible.

## The wiki

The wiki lives in this repository under `docs/wiki/` (English pages plain, German pages with the suffix `-DE`, images in `docs/wiki/images/`) and is copied to the GitHub wiki by the workflow "Sync wiki" when it changes on `main`. **Do not edit the wiki in the GitHub web interface:** the next sync overwrites it (pages deleted in `docs/wiki/` are deleted there too). Wiki changes are normal pull requests (target `beta`, see above), merged into `main` with the release they describe, so the wiki matches the stable version.

- Every page exists in English and German with the same structure (same headings, images, code blocks) and links to its twin.
- `python3 scripts/check_wiki.py` checks links, anchors, images (under 1 MB, with alt text), Mermaid blocks and the DE/EN pairs; the workflow "Wiki check" runs it on every change.
- Name the version from which a feature applies ("since 1.1.3").

## Stable interfaces

[docs/stable-interfaces.md](docs/stable-interfaces.md) ([Deutsch](docs/stable-interfaces.de.md)) lists the services, entities, config keys, WebSocket commands and the panel configuration that stay stable within 1.x. It is generated from the code. If you add, rename or remove one of them, run

```bash
python3 .github/scripts/gen_interfaces.py
```

and commit the result; `tests/test_stable_interfaces.py` fails otherwise. Adding something is fine. A removed or renamed entry in the diff of that page is a **breaking change** (needs a major version and a CHANGELOG entry).

## Persisted data

The coordinator keeps its whole persistent state in one dict (`self.data`) that is written to the store and read back on the next start, so every key is a contract with the data users already have on disk. `tests/ha/test_data_contract.py` fails when a key of `_empty_data()` is renamed, removed or gets another default. If that is intended, think about a migration in `async_setup()` first, then regenerate the snapshot:

```bash
UPDATE_DATA_CONTRACT=1 pytest tests/ha/test_data_contract.py
```

## Code conventions

This codebase follows two conventions fairly strictly throughout `engine.py`/`coordinator.py`/etc. — please match them:

- **Docstrings explain *why*, not just *what*.** Code that's easy to read from the signature alone doesn't need repeating in prose; docstrings exist to capture the reasoning, edge cases, and trade-offs a reader couldn't otherwise infer.
- **External dependencies degrade gracefully.** A missing/unavailable entity, a failed evcc request, malformed input — these return `None`/an empty value and let the caller decide what to do, rather than raising and taking down the integration.

`ruff` (config in `pyproject.toml`) enforces basic style; it won't catch the above, code review will.
