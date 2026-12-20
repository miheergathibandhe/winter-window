# Winter Window Design System (`DESIGN.md`)

## 1. Direction — "First Light"

An editorial winter-dawn observatory. The page opens inside a deep midnight "window" with a slow aurora glow, then crosses onto a frosted morning canvas where the data lives. The contrast between night and first light is the product story: check the air before you leave.

Influences used in this redesign:

- **Taste Skill** ([Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill)) — dashboard-first hierarchy, controls paired with their results, clear model labels, and browser-based responsive review.
- **Inspira UI** ([unovue/inspira-ui](https://github.com/unovue/inspira-ui)) — adaptable visual treatments and restrained motion; the Vue components are references, not copied React code.
- **UI/UX Pro Max** ([nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)) — product-specific tokens, contrast, keyboard focus, reduced motion, and responsive checks.
- **awesome-claude-design** ([rohitg00/awesome-claude-design](https://github.com/rohitg00/awesome-claude-design)) — use a consistent design system and avoid generic visual defaults; no gallery assets or branding are reused.

## 2. Color Palette & Roles

| Token | Value | Role |
| --- | --- | --- |
| `--bg` | `#EDF3F1` | Frosted morning canvas |
| `--surface` | `#FBFDFC` | Light cards and dock |
| `--surface-tint` | `#F2F7F5` | Hover and inset tiles |
| `--ink` | `#0B1C24` | Primary ink, dark buttons, active city row |
| `--ink-2` | `#3C5159` | Secondary copy |
| `--ink-3` | `#5B7078` | Muted metadata (AA on light surfaces) |
| `--accent` | `#0C8C96` | Selection, teal line, links |
| `--accent-bright` | `#7FE0DA` | Focus and glow on dark surfaces |
| `--warm` | `#F2B26B` | Sunrise halo and alert accents |
| `--good` | `#1B9A76` | Leave now / good band |
| `--cautious` | `#D18A22` | Wait / cautious band |
| `--bad` | `#D95663` | Poor band / PM2.5 line |

Hero night background: `radial-gradient(120% 120% at 82% -20%, #154552 0%, #0B2732 40%, #06151C 100%)` with teal, blue, and amber aurora blooms at low opacity.

## 3. Typography

- **Display — Space Grotesk (400–700):** verdict headline, window time, brand wordmark, section titles, and the alert headline. Tight tracking and medium weight give the planner a modern, technical voice.
- **UI — DM Sans (400–700):** controls, body copy, labels, and tables. Friendly and highly readable at small sizes.
- **Data — IBM Plex Mono (400–600, tabular numbers):** timestamps, scores, visibility, PM2.5, wind, and coordinates.
- Hero headline: `clamp(42px, 4.7vw, 66px)`, line-height `1.02`, tracking `-0.045em`, with the time window on its own accent line.
- No uppercase micro-labels above sections; labels stay in sentence case and at readable sizes.

## 4. Layout & Components

- **Typography:** Space Grotesk (display), DM Sans (UI/body), IBM Plex Mono (data), all loaded from Google Fonts with system fallbacks.
- **Hero:** brand + mode switch, then an asymmetric `1.45fr / 0.9fr` split — verdict copy on the left, frosted spotlight window ticket on the right.
- **Search dock:** a raised white command surface that overlaps the hero edge (`-58px`) and holds the city/route form plus quick picks.
- **Workspace:** `1.7fr / 0.95fr`. Main column: 12-hour chart and reference tabs. Rail: dark alerts card and the `Across India` city list with rank numbers, mini score bars, and a dark active row.
- **Chart:** light inset frame, teal visibility area + rose PM2.5 line, 1 km fog line, highlighted best window, dark hover tooltip, and a dark selected-hour inspector below. Missing hours break the curves instead of bridging the gap.
- **Dock/hero layering:** hero z-index layering lets the white search dock bridge night and morning.

## 5. Motion

- Hero copy and ticket enter once with a short fade-up (staggered 120 ms).
- Aurora blobs drift slowly; the live dot pulses; the ticket has a pointer-following spotlight.
- All motion is disabled or reduced under `prefers-reduced-motion`.

## 6. Responsive Rules

- `<= 1100px`: hero stacks, workspace becomes one column, alerts and city board sit side by side.
- `<= 760px`: mobile dock, single-column rail, stacked legend/source grids, 6-column, then 4-column bar ribbon, full-width tabs.
- Touch targets are at least 40px, inputs are 48px, and no section scrolls horizontally.
