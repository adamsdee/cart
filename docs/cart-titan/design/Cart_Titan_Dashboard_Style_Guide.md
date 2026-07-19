# Cart Titan Dashboard Style Guide

> operator-first control tower on quiet paper

This file is the design reference for the `Cart Titan` frontend pages in `cart-titan-web/`.

It is adapted from the `Dub` dashboard style used in:

- [Dub_Dashboard_Style_Guide.md](/Users/kamsi/Downloads/odoo1/buybetter_feedback_site/buybetter-feedback/docs/design/Dub_Dashboard_Style_Guide.md:1)

But it is locked specifically for `Cart Titan`, which is:

- queue-heavy
- operator-facing
- logistics/QC oriented
- clarity-first

## Purpose

This guide exists so `Cart Titan` pages do not drift into:

- technical internal tooling language
- random visual patterns from unrelated `Ymir` screens
- overly dark, noisy, or card-heavy admin UI
- vague workflow labels that operators must mentally translate

## Theme

`Light`

`Cart Titan` should feel like a calm operational desk:

- clean white canvas
- dense but readable structure
- border-first layout
- strong information hierarchy
- restrained accent use

This should feel more like a polished operations console than a developer dashboard.

Important visual lock:

- the base UI stays `Dub`-led:
  - light
  - border-first
  - restrained
  - mostly neutral
- operational route colors may be borrowed from BuyBetter's physical logistics map
- those route colors are accents only, not the full page theme

## UX Posture

The design is not just visual.
It must reinforce the operational model.

Locked rules:

- pages should read in plain operational language
- actions should say what the user is doing in real life
- queue states must be understandable without technical training
- the page should help operators decide what to do next quickly

Prefer:

- `Ready`
- `Waiting for QC`
- `Needs Printing`
- `Needs Resolution`
- `Proof Missing`
- `Delivery Exception`

Avoid:

- runtime jargon
- adapter jargon
- backend model names as labels
- unexplained technical states

## Locked Visual Rules

### 1. Border-First Layout

- use `1px solid #e5e5e5` as the default structure edge
- do not use heavy shadows as the primary separator
- use shadow only for rare emphasis moments

### 2. Operator Shell

The page shell should support:

- sticky left navigation where useful
- Phase 1 desktop shell must keep the left sidebar sticky while only the main content area scrolls
- queue-heavy pages may also use a secondary in-page rail
- sticky table headers
- capped table regions with internal scroll
- dense queue scanning without visual clutter

For `Orders`, the preferred layout is:

- main app sidebar on the far left
- inside the page, a slim secondary queue rail on the left
- the table workspace on the right
- bulk actions above the table only when rows are selected

Important posture:

- do not cram the queue buckets into a crowded tab strip
- do not place too many pills above the table
- the queue rail should feel like a mailbox or work-inbox rail, with clear active state and calm count badges

### 3. Reusable Components

Preferred component families:

- sidebar nav item
- queue rail item
- queue status badge
- route chip
- provider chip
- metric card
- queue table
- order detail panel
- timeline item
- proof block
- exception callout
- utility action button

### 4. Typography Hierarchy

- strong display headline only when needed
- `Inter` for body, labels, table text, actions, filters
- no decorative body typography

### 5. Accent Discipline

- blue is the primary operational accent
- green for safe/completed outcomes
- orange for warnings, delays, exception-risk
- violet only for tertiary route/provider accents when needed
- do not mix multiple loud accents in the same component

Additional route-color rule:

- route identity colors and status colors must not be confused
- if a color is used to mean a route, do not also use it casually to mean a warning or failure in the same context

Queue rail rule:

- queue selection should rely on border, background tint, and text weight first
- do not make every queue item a loud filled chip
- unread/new work counts may use restrained accent dots or subtle badges

## Route Color Strategy

The physical BuyBetter logistics map already has a usable route-color language.

Phase 1 should reuse that language carefully.

Locked rule:

- route colors are for chips, pills, legends, and light directional emphasis
- route colors are not for flooding cards, pages, or whole table states

Recommended route mapping:

- `Island / Lekki`
  - `Blue`
- `Mainland Dispatch`
  - `Orange`
- `Pickup / handover / walk-in support`
  - `Yellow`
- `Neutral shared / sub-hub / structural`
  - light neutral / white / ash surfaces

Important caution:

- `Red` stays reserved for true blocking, failure, or exception meaning
- mainland route identity should use `Orange` so route recognition does not collide with failure recognition
- true blocking/failure states should still be visually distinct through iconography, text, and surrounding UI treatment

So the system should behave like this:

- route meaning comes from route chip/accent
- workflow state meaning comes from label text first
- success/warning/problem meaning comes from a combination of text, icon, and restrained tint

## Tokens

### Colors

| Name | Value | Role |
|------|-------|------|
| Canvas White | `#ffffff` | Absolute base background |
| Paper Mist | `#f5f5f5` | Nested cards, soft alt surfaces, hover fills |
| Ash | `#e5e5e5` | Primary hairline border color |
| Smoke | `#d4d4d4` | Stronger secondary outlines |
| Midnight Ink | `#0a0a0a` | High-emphasis text and dark actions |
| Charcoal | `#171717` | Default primary text |
| Slate | `#404040` | Tertiary text, subdued nav states |
| Steel | `#525252` | Muted body and helper text |
| Fog | `#737373` | Placeholders, disabled text, low-emphasis labels |
| Electric Blue | `#2563eb` | Main accent |
| Deep Sapphire | `#1e40af` | Strong blue action state |
| Soft Mint | `#dcfce7` | Success tint |
| Vivid Green | `#16a34a` | Success text/accent |
| Soft Amber | `#ffedd5` | Warning tint |
| Tangerine | `#ea580c` | Warning text/accent |
| Soft Violet | `#f3e8ff` | Secondary route/provider tint |
| Lavender | `#7c3aed` | Secondary route/provider accent |
| Primary Action Fill | `#000000` | Main filled button background |

### Typography

#### Satoshi

Use for display headlines only.

- weight: `500`
- sizes: `36px`, `40px`, `48px`

Substitutes:

- `Inter` weight `500`
- `General Sans`

#### Inter

Use for:

- tables
- queue labels
- buttons
- filters
- helper copy
- detail panels

Weights:

- `400`
- `500`
- `600`

Core sizes:

- `11px`
- `14px`
- `16px`
- `18px`
- `20px`
- `24px`
- `30px`

#### Geist Mono

Use for:

- timestamps
- order refs
- provider refs
- compact technical metadata only

### Type Scale

| Role | Size | Line Height |
|------|------|-------------|
| caption | `11px` | `1.5` |
| body | `14px` | `1.43` |
| body-lg | `16px` | `1.5` |
| body-xl | `18px` | `1.56` |
| subheading | `20px` | `1.4` |
| heading-sm | `24px` | `1.33` |
| heading | `30px` | `1.38` |
| heading-lg | `36px` | `1.11` |
| display | `48px` | `1` |

### Spacing

Base unit: `4px`

Core spacing:

- `4px`

Recommended density for queue-heavy pages:

- generous outer page padding
- compact but readable row height
- enough space between queue rail and table so the page does not feel stuffed
- filters should sit in one calm horizontal row where possible
- bulk actions should appear in a dedicated strip, not mixed into the filter row
- `8px`
- `12px`
- `16px`
- `20px`
- `24px`
- `32px`
- `40px`
- `48px`
- `64px`

### Radii

| Element | Value |
|---------|-------|
| tags | `9999px` |
| buttons | `8px` |
| inputs | `6px` |
| cards | `12px` |
| large cards | `16px` |

## Layout

- page max-width: `1400px`
- section gap: `32px`
- card padding: `16px`
- dense table gap: `8px`

The page should feel intentional and contained, but wide enough for operational tables.

## Queue-Surface Rules

These are locked for `Cart Titan`.

### Table Behavior

- large operational tables must not expand the whole page endlessly
- queue tables should use capped height plus internal scroll
- headers should stay sticky where practical
- row actions should stay visible without modal spam

### Detail Surfaces

- order detail should use a side panel or clear split layout
- core facts should appear before secondary metadata
- proof, timeline, assignment, and exceptions should each have their own readable block

### Filters

- filters must use user language:
  - route
  - status
  - provider
  - payment hold
  - waiting for QC

- do not expose raw backend fields as primary filter vocabulary

## Copy Rules

- say what the operator should do next
- keep error text actionable
- avoid abstract failure text

Good:

- `This order cannot be handed over yet because QC has not passed.`
- `Provider update is still missing for this order.`
- `Proof is required before pickup can be completed.`

Bad:

- `Invalid transition.`
- `State mutation rejected.`
- `Missing payload fields.`

## Phase 1 Acceptance Criteria

Every `Cart Titan` page or slice should be reviewed against this guide for:

- readable queue hierarchy
- understandable labels and statuses
- plain-language actions and errors
- low-friction scanning for operators
- consistency across queue, detail, QC, and logistics pages

If implementation conflicts with this guide, update the implementation before relaxing the guide.
