# Independent public website

## Install or remove a site

Start with a valid [website theme package](theme-packages.md) selected in
`PAC_DATA_DIR/display_identity.json`. Use the existing shared data directory on
each worker. Place the public build output inside that package. Only the
`website` subtree is public. Keep secrets, source files, backups and the theme
manifest outside it.

```text
PAC_DATA_DIR/
  display_identity.json           {"theme":"meridian-test"}
  themes/meridian-test/
    theme.json
    logo.png
    wordmark.png
    favicon.png
    website/
      index.html
      flying/index.html
      assets/css/site.css
      assets/js/routes.js
      assets/art/mark.svg
      assets/art/crossing.svg
```

1. For a local demonstration, copy [the synthetic package](../tests/fixtures/themes/meridian-test)
   into the installation's `themes` directory and copy the **contents** of
   [the example site](../tests/fixtures/public-website) into its `website` directory.
   Neither fixture is automatically discovered.
2. Add `"publicWebsite": true` at the top level of the installed `theme.json`.
   Retain the required identity, palette and artwork. Increment `revision`.
3. Forward `/`, `/website/` and its descendants, `/static/index.html` and
   `/theme-assets/` to Flask. Keep the response security headers intact. Never
   expose the underlying data directory through a static server.
4. Restart workers together after changing the manifest. Visit `/` as a guest
   and verify application submission, login, dashboard, sign-out and bookmarks.
   Replace website files atomically. Ordinary page and asset edits revalidate
   on the next request without restarting the application.

Omit the flag or set it to false and restart to restore the existing themed
application home. A missing, linked, oversized or unreadable index, invalid UTF-8,
missing HTML root tag or non-boolean flag disables the website at startup.
An invalid parent package retains its normal PAC fallback. If the enabled
index disappears during service, the site entry redirects to the application.
Missing secondary files return 404. The server cannot check every template
link, script or layout.

## Link to PAC

Use relative website links and absolute application paths. No customer script
or stylesheet is injected into the application.

```html
<a href="flying/">How to join</a>
<a href="/static/index.html#apply">Apply to fly</a>
<a href="/static/index.html#dashboard">Pilot login</a>
<a href="/static/index.html#handbook">Pilot handbook</a>
<a href="/website/">Airline website</a>
<p>Active pilots: <!--pac:pilots--></p>
```

| Entry | Behavior when enabled |
|---|---|
| `/` | Guests reach the public site. Signed-in pilots reach the existing app. First-run setup and query-string entries stay in PAC. |
| `/#dashboard`, other PAC bookmarks and `/#set-password=…` | Existing fragments go to the application. Flask cannot see URL fragments, so a short first-party entry page directs guest traffic before any template JavaScript runs. With scripting disabled it offers both links. |
| `/website/` | Direct public landing page, including for signed-in pilots. Use this URL for static indexing and links from outside PAC. |
| `/static/index.html#dashboard` | PAC shows its existing login when needed and then the pilot dashboard. Existing badge and setup rules still apply. |
| `/static/index.html#apply` | Guest entry focuses the existing application form. Normal staff approval and password setup still apply. |
| Pilot account → Sign out | The app posts to the existing `/api/auth/logout` endpoint and returns through `/`. No GET logout link or credentials belong in the public template. |

The server substitutes seven optional numeric comment markers in HTML using
the same read-only totals as `GET /api/va/home`. Use `<!--pac:pilots-->`,
`<!--pac:flights-->`, `<!--pac:hours-->`, `<!--pac:cargo-->` (lb),
`<!--pac:distance-->`, `<!--pac:routes-->` or `<!--pac:stations-->` as text.
There is no template language or new public API. No profile, flight record,
session or staff data is substituted. Live client polling or more datasets
would require separate review of a narrow, anonymous data interface.

## Adapting an HTML5 export

Use UTF-8 .html or .htm documents up to 2 MiB with an explicit html element.
Directory URLs with a trailing slash serve index.html. Bundle scripts, fonts,
styles and media locally. Replace site-root asset links with relative links or
prefix them with `/website/`. Remove external trackers, remote scripts, form
handlers and any server-side template syntax. Use links for login and applications.

Supported public assets include CSS, JS and MJS, PNG, JPEG, GIF, WebP, AVIF,
ICO and SVG, MP4, WebM and VTT, WOFF, WOFF2, TTF and OTF. Video requests support
byte ranges. Use ASCII names starting with a letter, digit, underscore, @ or
hyphen. Interior spaces, dots, plus signs and parentheses are also accepted.
No dotfiles, traversal, links, device names, directory listings, configuration
files or server code. Publish only public files. An allowed extension cannot
make confidential content safe.

## Security boundary

A script with normal application-origin privileges could make credentialed API
requests even when session cookies are HttpOnly. Each public HTML response
therefore uses a Content Security Policy sandbox with scripts enabled and
**no same-origin permission**. The document has an opaque browser origin.
It cannot read PAC cookies or storage. Fetch and XHR, forms, frames, workers,
popups, external resources and base URL overrides are blocked. Local scripts,
inline code and styles, local media and data images are supported. Anonymous
CORS applies only to public assets for fonts and modules. PAC API rules and
cookies remain unchanged. Do not weaken CSP or add credentialed CORS.

Only install reviewed code. A public script can still change what visitors see,
follow links, imitate login screens or direct users elsewhere. The sandbox
does not replace authorization, CSRF defenses, proxy configuration or source
review. For less trusted content, host it separately on an unrelated origin
without PAC cookies, leave the package flag off and use absolute portal links.
For platforms without descriptor-relative file opens, publish only from a
trusted directory with no concurrent structural changes during requests.
No upload or editor is provided.
