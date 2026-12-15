# Website theme packages

PAC requires no configuration. The worker uses the unmodified static page when
`PAC_DATA_DIR/display_identity.json` is absent. That same optional file accepts
either the original [six label fields](display-identity.md) or one selector.

```json
{"theme":"meridian-test"}
```

Install a trusted directory under the worker's existing data root before startup.
The [synthetic fixture](../tests/fixtures/themes/meridian-test/theme.json) is a
complete example. Copy the whole fixture directory for a disposable local trial.
It is outside discovery until installed. No upload, web editor, registry or
database entry is involved.

```text
PAC_DATA_DIR/
  display_identity.json
  themes/
    meridian-test/
      theme.json
      logo.png
      wordmark.png
      favicon.png
```

A minimal example of `theme.json` follows.

```json
{
  "schemaVersion": 1,
  "presentationApi": 1,
  "revision": 1,
  "id": "meridian-test",
  "displayName": "Meridian Test Cargo",
  "metaTitle": "Meridian Test Cargo · Flight Operations",
  "palette": {"--brand":"#005A59", "--action":"#005887"},
  "darkPalette": {"--brand":"#007A75"}
}
```

## Contract

* Each JSON file is a regular UTF-8 file of at most 32 KiB. Duplicate keys,
  unexpected fields and mixed selector and label forms are invalid. Use the
  original identity field constraints and increment revision on edits. The
  manifest id must equal its direct child directory name. Discovery skips
  symlinked directories and requires a regular `theme.json`. No request or
  manifest field supplies a path.
* Supply a nonempty `palette`. Optional `darkPalette` overrides individual
  entries when the existing resolved theme is dark, including automatic mode.
  Both maps accept only six or eight hex digits following #. Omitted roles retain
  the underlying values. The only [approved properties](semantic-tokens.md) are
  `--brand`, `--brand-wash`, `--action`, `--action-hover`, `--action-wash`,
  `--nav-active`, `--nav-active-bg`, `--nav-menu-active` and `--nav-menu-wash`.
  Check contrast manually across modes and layouts. Validation covers syntax
  and role isolation. Component-specific dark overrides can still take precedence.
* Supply all three fixed-name, single-frame PNGs. Each input is at most 1 MiB,
  2048 pixels per side and 1,048,576 pixels total. Use a compact square logo,
  a transparent light horizontal wordmark for dark surfaces and a square icon.
  The worker decodes and re-encodes them with the existing Pillow dependency.
  Only these sanitized bytes are served, by SHA-256 at `/theme-assets/<digest>.png`.
  Other files are ignored. Keep package directories under deployment control.
* Each worker builds one snapshot. Selection, validation, required slot or image
  failures discard the whole customization and fall back to PAC. Restore missing
  shipped PAC assets from the release. No runtime filesystem lookups, arbitrary
  CSS, scripts or templates come from the package.
* Keep these inputs separately under shared data. Install or replace complete
  packages while workers are stopped and restart them together. All workers
  must serve the same hashes. Reload old tabs after replacement. Restore the
  previous selector and package or remove the selector and restart to return to
  PAC. There is no live reload. Use unversioned `/` or `/static/index.html`
  through Flask. Their ETags cover the rendered document and revision. Changed
  artwork produces new immutable URLs. Existing versioned static links retain
  their original cache policy. Forward the asset path to Flask as well.

## Scope and remaining inventory

The PAC document stays directly servable. Header link and image attributes serve
as presentation slots independent of adjacent styles and copy. Ambiguous slots
fail closed. The legacy title, site name, Organization and icon still have
checked anchors. The package adds root color declarations after the normal
stylesheets. The JS bundle reads the approved header values for the home page,
footer artwork, pay statement, crew card, recap and profile and livery fallbacks.
The map stand marker uses the same wordmark. Original static URLs still work.

| Remaining surface | Ownership or limitation |
|---|---|
| Network and track pages | Standalone documents also loaded in the network and shipment frames |
| Dispatch and dispatch-classic, load-planner, load-planner-all and load-planner-727 | Independent flight paperwork, print and planner styling |
| Badge login, Academy, radio-flight, unicom, unicom-flight and unicom-ivao | Separate entry documents with local artwork and labels |
| Discord frame, ratings badges, partner marks | External or third-party content |
| Home story, legal and privacy text, recruiting, news, help, application copy | Staff or PAC editorial ownership, including remaining PAC references |
| Aircraft illustrations, photographs, card and recap canvas exports, signatures | Embedded artwork or independent rendering paths |
| Social card titles, share image, domains, contacts, structured URL and links | PAC publishing and integration settings |
| Identifiers, callsigns, APIs, messages and desktop ACARS | Operational or separate clients |

Run `python tools/run_tests.py theme_package` in an isolated checkout with the
project's browser dependencies. Keep new roles or asset slots behind explicit
validation and test absent configuration, PAC defaults and package isolation.
