# Website color roles

The first rule of [app.css](../static/app.css) owns the shared custom properties.
The existing stylesheets, inline declarations and generated views consume them in
their original order. No loader or administrator setting is required.
[Display identity](display-identity.md) controls selected labels only. Its JSON
does not accept CSS, palette names or arbitrary styling.

See [theme packages](theme-packages.md#header-controls-and-guidance) for optional header, wordmark, accent, outline and decorative progress overrides.

## Contract

Set presentation roles on the document root. A custom property that references
another property resolves on the element where the alias is declared. Both the
theme attribute and these aliases live on the same element, so the dark wash
follows the current theme, including automatic switches.

| Purpose | Properties | PAC defaults |
|---|---|---|
| Airline decoration, Classic header and Loadsheet brand block | `--brand`, `--brand-wash` | Red and wash |
| Active navigation and rail | `--nav-active`, `--nav-active-bg` | Red and 16% red |
| Open menu item | `--nav-menu-active`, `--nav-menu-wash` | #bd0000 and #fff0ef |
| Primary button, hover and ghost hover | `--action`, `--action-hover`, `--action-wash` | Red, deep red and wash |
| Selected rows, controls and staff tabs | `--selection`, `--selection-wash` | Red and wash |
| Links and interaction feedback | `--interaction`, `--interaction-wash` | Red and wash |
| Default focus, accent focus, list focus and navigation focus | `--focus-ring`, `--focus-accent`, `--focus-wash`, `--focus-nav` | Amber, red, wash and #e8ac27 |
| Caution and prominent warnings | `--caution`, `--warning`, `--warning-wash`, `--warning-deep` | Amber, red, wash and deep red |
| Errors and destructive actions | `--error`, `--error-wash` | Red and wash |
| Counters, unread items and progress | `--notification`, `--notification-wash`, `--progress` | Red, wash and red |
| Cargo priority and dangerous goods | `--cargo-critical`, `--cargo-high`, `--cargo-hazard`, `--cargo-hazard-wash` | Red, red stripe, red and wash |
| Maintenance | `--maintenance-due`, `--maintenance-grounded`, `--maintenance-cleared`, `--maintenance-aog`, `--maintenance-wash` | #ffc845, red, #1f9d55, #b00000 and wash |
| Flight progress and failure | `--flight-progress`, `--flight-failed`, `--flight-failed-wash` | Red, red and wash |

Red is `--red` (#c80000), deep red is `--red-deep` (#9a0000), wash is
`--red-wash` (#fbeaea in light and #3a1e21 in dark), and amber is
`--amber` (#f2a900). These remain shared PAC defaults. Existing
`--ok-ink`, `--ok-wash`, `--warn-ink` and `--warn-wash` still convey
delivery and advisory states. Component-specific dark styles retain precedence.

## Extension and limits

* Override only the first four rows for an airline palette. Keep text and icons
  legible on their backgrounds. Preserve staff tab selection because its focus
  ring uses the current foreground. Never recolor a priority, warning, focus
  indicator or financial result to match an airline.
* Legacy red remains on map symbols, charts, scores, achievements, shared tags,
  payment and next-step notices, fuel results and some component details.
  Those uses stay fixed until individually reviewed. A literal color in an
  illustration, custom avatar frame or map legend may be intentional.
* Standalone documents and embedded frames own their own styles. CSS properties
  do not cross document boundaries. Fixed wordmark images, aircraft artwork,
  embedded text, generated documents and remaining PAC copy still require
  separate review. The desktop client is independent.
* Keep selector order, media queries, specificity and existing preference keys.
  Refresh version keys for changed immutable stylesheets. Exercise Classic and
  Loadsheet in light, dark and automatic modes on desktop and mobile.
  Run `python tools/run_tests.py semantic_tokens_browser` with Chromium installed.
  See [theme packages](theme-packages.md) for the deployment allowlist.
  The [synthetic palette](../tests/test_semantic_tokens_browser.py) exists only
  in that test. Compare rendered indicators and keyboard focus as well as
  checking the default screenshots.
