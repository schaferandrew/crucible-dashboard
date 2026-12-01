# crucible-dashboard

The results dashboard for [Crucible](https://github.com/schaferandrew/crucible), a harness that runs local and
cloud LLMs on real-world tasks. It is a static SvelteKit app available at
[schaferandrew.com/crucible-dashboard/](https://www.schaferandrew.com/crucible-dashboard/).

## How it fits together

```
crucible run  ──►  crucible publish  ──►  bundle/          immutable run, score, status and catalog records
                                            │
                          crucible site-data│ (CI)          resolves models, makers, setups and run state
                                            ▼
                                     static/data/           per-suite index + cells, per-run detail files
                                            │
                                  vite build│ (CI)          prerendered SvelteKit pages
                                            ▼
                                     GitHub Pages  /crucible-dashboard/
```

This repository owns the published format-3 bundle in `bundle/`, including run outputs and dashboard display configuration.

- **Records are never hand-edited.** Fixes go into Crucible's registry and are applied by `crucible site-data`,
  or a run is republished.
- **Data-driven.** Tasks, areas, sections, tiers, labels and thresholds come from the suite catalogs. Unknown
  data renders generically and never throws.
- **Filters drill down.** The first view shows everything (Combined by default); filters narrow on demand.
- `noindex`, and not linked from the portfolio navbar.

## Repository layout

| Path                | What                                                                                                   |
| ------------------- | ------------------------------------------------------------------------------------------------------ |
| `src/lib/core/`     | typed, pure scoring (no DOM, no Svelte): types, context + URL codec, scope, scoring, format, normalize |
| `src/lib/pages/`    | page views, components, shaping helpers and adjacent tests, grouped by page                            |
| `src/lib/ui/`       | shared controls, layout, feedback and tables in named subfolders; visual tokens and heat colours       |
| `src/lib/`          | data access, links, navigation and shared labels                                                       |
| `src/routes/`       | route loaders, prerender entries and small wrappers for the implemented page views                     |
| `tests/`            | golden parity tests and their allowlist (`allowlist.ts`)                                               |
| `scripts/`          | `link-data.mjs` (dev data link), `check-size.mjs` (size budget)                                        |
| `static/data/`      | generated site data (gitignored)                                                                       |
| `docs/rewrite/`     | behaviour spec, data inventory, jank audit, golden numbers and diff, data model                        |
| `.crucible-version` | the Crucible ref CI installs `crucible site-data` from                                                 |

## Development

Node 20 or newer (CI uses 22), SvelteKit 2, Svelte 5 (runes), TypeScript strict, Vitest.

Keep UI assets local: use inline SVG icons and system or self-hosted fonts. Do not add Google font/icon
packages, remotely hosted fonts or icons, or third-party tracking scripts. Browser smoke checks assert
that dashboard flows make no third-party resource requests.

```bash
npm install
npm run data:gen  # generate static/data from GitHub (needs git + uv; see below)
npm run dev       # http://localhost:5173/crucible-dashboard/
npm run check     # svelte-check (types)
npm run lint      # prettier --check and eslint
npm test          # unit tests plus parity with docs/rewrite/golden-numbers.json (needs static/data)
npm run build     # prerendered static site in build/
npm run test:ui   # browser smoke checks against a running dev server (Playwright Chromium required)
npm run size      # size budget on the build: index.json <= 100 KB, first-load JS+CSS <= 150 KB (gzip)
```

**Data.** `static/data/` is generated from this checkout’s `bundle/`. Run `npm run data:gen` on the
results branch to preview changes before merging. The command installs Crucible at the ref in
`.crucible-version`, runs `crucible site-data`, and links its output to `static/data`. To link an
existing output folder, use `CRUCIBLE_SITE_DATA=<folder> npm run data`. CI uses the same bundle, and
the Deploy workflow publishes changes on pushes to `main`. See Crucible’s `docs/site-data-format.md`
for the generated data contract.

**URLs.** Everything is served under `/crucible-dashboard/`, in dev too. View state is query parameters with
today's names: `?mode=chat&suite=v3&exclude=forge&harness=pi&where=local&hw=m5-pro-48gb&quant=q4_k_m&provisional=1`.
No `mode` means Combined (when a suite has two or more sections).

**Parity.** `tests/parity.test.ts` rebuilds the golden leaderboards from the real `index.json` files. Differences
are allowed only through a rule in `tests/allowlist.ts` that says why; `WRITE_GOLDEN_DIFF=1 npm test` rewrites
`docs/rewrite/golden-diff.md`.

**CI.** `.github/workflows/ci.yml` (pull requests) lints, type-checks, tests, builds and checks the size budget.
The browser smoke suite also runs against the built site in CI. `deploy.yml` runs the build checks on `main`
and publishes to GitHub Pages. Both generate the data first, and both need read access to the Crucible and site repos (a `CRUCIBLE_READ_TOKEN` secret while those are private).

Work happens on branches. Keep the portfolio cutover separate from cleanup and UI fixes.

## Run pages and the SPA fallback

`/run/<uuid>/` is **not prerendered** (B-21). There are thousands of runs and each is one small JSON file, so
prerendering them all would add thousands of near-identical HTML files to every deploy for no reader benefit.
Instead `adapter-static` is configured with `fallback: '404.html'`: GitHub Pages serves `404.html` for any path it
doesn't have, and SvelteKit's client router then renders the run route from the URL, so
`https://<host>/crucible-dashboard/run/<uuid>/` works as a deep link.

Trade-offs: the first response for a run link has HTTP status 404 (the page still renders; browsers and people don't
care, crawlers would, and every page is `noindex` anyway); the run page needs JavaScript and shows nothing before it
runs; a real typo in any URL gets the same shell and then the in-app "Page not found". Everything else is prerendered
as before.

## Screenshots

`npm run shots -- --page <name> --new <path> --live <url> --port <dev-port>` (see docs/rewrite/phase-4-guide.md).

## Model corrections

A run records `model.base` as it was on the machine, and published runs are never edited. Fixing how a
model reads is an **upload**, not an edit: one small timestamped file in `bundle/corrections/`.

```bash
crucible corrections add --to bundle \
  --base lfm3-omni-2b@q8_0 --to-base liquid/lfm3-omni-2b --maker liquid \
  --reason "LM Studio key with the quant tag; artifact LiquidAI/LFM3-Omni-2B-GGUF"
```

Several machines can upload without ever touching the same bytes. At build time
`scripts/merge-corrections.mjs` folds `bundle/corrections/*.json` oldest-first, keeps the **newest**
fragment per `model.base` (and per recorded publisher spelling), and writes:

- `bundle/corrections.json` — the list the legacy page reads;
- `bundle/registry/models.json` — the same fixes as registry aliases, which is what `crucible
site-data` resolves identity from when `bundle/registry/` exists.

`bundle/registry/models.base.json` holds the reviewed models. Edit that file to add a canonical
model, and regenerate `models.json` from it and the fragments. The remaining registry files hold
the makers, packagers, machines, and overrides. Validate fragments with
`crucible corrections check --bundle bundle`; never guess a maker — if the answer isn't in the run's own
`artifact` or `publisher`, ask.
