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
  symlinked directories and requires a regular `theme.json`. The manifest can supply only
  approved image basenames. Requests never supply filesystem paths.
* Supply a nonempty `palette`. Optional `darkPalette` overrides individual
  entries when the existing resolved theme is dark, including automatic mode.
  Both maps accept only six or eight hex digits following #. Omitted roles retain
  the underlying values. The original [palette properties](semantic-tokens.md) are
  `--brand`, `--brand-wash`, `--action`, `--action-hover`, `--action-wash`,
  `--nav-active`, `--nav-active-bg`, `--nav-menu-active` and `--nav-menu-wash`.
  Additional optional roles are described under Header, controls and guidance below.
  Check contrast manually across modes and layouts. Validation covers syntax
  and role isolation. Component-specific dark overrides can still take precedence.
* Supply the three required standard images. Their default filenames are
  `logo.png`, `wordmark.png` and `favicon.png`. See the artwork inventory below
  for filename overrides, optional slots and limits. Only sanitized images
  are served, by SHA-256 at `/theme-assets/<digest>.png`. Keep packages under
  deployment control. No arbitrary CSS, scripts or templates are loaded.
* Keep these inputs separately under shared data. Install or replace complete
  packages while workers are stopped and restart them together. All workers
  must serve the same hashes. Reload old tabs after replacement. Restore the
  previous selector and package or remove the selector and restart to return to
  PAC. There is no live reload. Use unversioned `/` or `/static/index.html`
  through Flask. Their ETags cover the rendered document and revision. Changed
  artwork produces new immutable URLs. Versioned static links retain their original
  cache policy except for seasonal shell requests. Forward the asset path to Flask as well.

## Optional public website

Add `"publicWebsite": true` to enable an independent static site under the
selected package. See [installation, entry URLs and script isolation](public-website.md).

## Artwork slots and seasonal overrides

Place image files alongside `theme.json` in the selected package. Keep existing
Phase 3 filenames or specify replacements in `assets`. The selector stays
`{"theme":"meridian-test"}` in `PAC_DATA_DIR/display_identity.json`. This example
assumes the named files have been installed in that directory's
`themes/meridian-test/` folder.

```json
{
  "schemaVersion": 1,
  "presentationApi": 1,
  "revision": 2,
  "id": "meridian-test",
  "displayName": "Meridian Test Cargo",
  "metaTitle": "Meridian Test Cargo · Flight Operations",
  "palette": {"--brand": "#005A59", "--action": "#005887"},
  "assets": {
    "logo": "Company Mark.png",
    "wordmark": "Light lettering.webp",
    "favicon": "favicon.png",
    "ill-ramp-night": "Evening ramp.jpg",
    "fleet-B77F": "Freighter.jpeg"
  },
  "seasonal": {
    "12": {
      "wordmark": "Winter.png",
      "ill-ramp-night": "Snow.webp"
    }
  }
}
```

All slots accept static PNG, WebP or JPEG. The recommendations below are in
pixels. Use transparency for marks on colored backgrounds. Keep important
details centered for cropped mobile views.

| Slot | Purpose | Recommended size |
|---|---|---|
| `logo` | Organization logo, pay statement and livery fallback | 800 × 600 or 512 × 512 |
| `wordmark` | Header, home and footer, profile and card marks, stand marker | 500 × 134, light on transparent |
| `favicon` | Browser tab | 64 × 64 |
| `ill-ramp-night` | Public home background | 1280 × 720 |
| `ill-briefing-room` | Signed-in home background | 1280 × 720 |
| `ill-hq-dusk` | Company story headquarters illustration | 1024 × 576 |
| `ill-main-deck-pac` | Paperwork card | 640 × 360 |
| `ill-767-main-deck-loading` | Cargo loading card | 640 × 360 |
| `ill-hangar-777f` | Maintenance card | 640 × 360 |
| `ill-ake-lower-hold` | Lower hold card | 640 × 360 |
| `fleet-<code>` | One image per aircraft type for home and fleet thumbnails, fleet details, zoom, airframe history and livery fallback | 1280 × 720 |

Approved fleet suffixes are `A306F`, `A332F`, `B722F`, `B732F`, `B733F`,
`B738F`, `B742F`, `B744F`, `B748F`, `B752F`, `B763F`, `B77F` and `MD11F`.
Use the exact case. Fleet overrides affect presentation only. An explicit livery
preview takes precedence. Existing aircraft records, uploads and API data stay
unchanged. Each replacement uses a single sanitized image. PAC responsive
sources and the existing thumbnail pipeline still apply to unselected slots.

### Validation and caching

* Use a regular file in the package directory. Names start with an ASCII letter
  or digit, followed by up to 119 ASCII letters, digits, spaces, dots, hyphens or
  underscores before the extension. Use .png, .webp, .jpg or .jpeg in either
  case. The contents must match. No paths, links, URLs, device names, animated
  images, HTML or SVG. The existing limits are 1 MiB per input, 2048 pixels
  per side and 1,048,576 pixels total per image. Resize larger originals in the
  deployment collection before installation.
* Pillow applies EXIF orientation, strips metadata and re-encodes pixels as PNG.
  All months share a 64 MiB limit on unique sanitized images per worker. Only
  digest URLs appear in the document. Package filenames remain private.
* `assets` and `seasonal` are optional. Use two-digit calendar months from
  `"01"` through `"12"`. For each slot, a valid month override wins, followed by
  the standard package image, then the application's ordinary decoration.
  Missing or corrupt optional images are skipped. A broken required standard
  logo, wordmark or favicon, invalid mapping, unknown slot, unsafe filename or
  excess snapshot size disables the package and restores PAC.
* Workers prepare the standard page and configured variants at startup. Each
  shell request selects the UTC month. No calendar restart or scheduled task
  is needed. An open tab keeps its current artwork until a reload or new page
  load. Seasonal shells revalidate even at `/static/index.html?v=...`. The ETag
  changes with the rendered content. Previously loaded tabs can still request
  earlier months' immutable digests from the same installation. Installing
  different files or changing the manifest still requires restarting workers.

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
| Unmapped photos, instructional cargo guide images, card and recap canvas exports, signatures | Embedded artwork or independent rendering paths |
| Social card titles, share image, domains, contacts, structured URL and links | PAC publishing and integration settings |
| Identifiers, callsigns, APIs, messages and desktop ACARS | Operational or separate clients |

Run `python tools/run_tests.py theme_package` in an isolated checkout with the
project's browser dependencies. Keep new roles or asset slots behind explicit
validation and test absent configuration, PAC defaults and package isolation.

### Header, controls and guidance

Both palettes accept optional hex colors for `--header-bg`, `--header-fg`,
`--accent-text`, `--outline-fg`, `--outline-border` and `--outline-surface`.
Use `--decor-progress` for onboarding and achievement progress. Selected controls
use `--selection` and `--selection-wash`. Links and interactive accents use
`--interaction` and `--interaction-wash`. Existing status and focus colors
retain their own roles. Check text contrast against the actual surface in each mode.

The optional top-level integer `wordmarkWidth` accepts 64 through 320 CSS pixels.
The header limits the image to the available width, 36% of the viewport and
48 pixels of height, preserving the artwork's aspect ratio.

The [Capitol Logistics V2 candidate](../examples/themes/cpx-v2/theme.json)
reuses the three V1 artwork files and December mapping. To preview it, copy
the V1 package into an isolated data directory and replace only its theme.json.
