# Design System Master File

> **LOGIC:** When building or refining a page, first check `design-system/kls-vdit-campus-events/pages/[page-name].md`.
> If that file exists, its rules **override** this Master file.
> If not, follow the rules below.

---

**Project:** KLS VDIT Campus Events (CS&E / AI & ML, Haliyal)
**Generated:** 2026-11-27
**Mode:** Dual-Mode — Persuade (Unauthenticated Entry Landing) + Operate (Authenticated Role-Gated Portal)

---

## Global Rules

### Color Palette (Warm Limestone Folio + Carbon Ink + Prussian Cobalt)

| Role | Hex / Value | CSS Variable | Usage |
| --- | --- | --- | --- |
| Canvas | `#F5F2EB` | `--canvas-bg` | Main page background (warm rag limestone) |
| Folio Surface | `#FCFBF7` | `--surface-base` | Landing preview frame, dashboard cards, modals |
| Stonewell Surface | `#EAE4D7` | `--surface-subtle` | Secondary buttons, inputs, active rows, table headers |
| Inset Surface | `#E2DACB` | `--surface-inset` | Hover state for stonewell controls |
| Primary Text | `#16181D` | `--text-primary` | Headings, carbon-ink primary buttons, primary values |
| Secondary Text | `#484D58` | `--text-secondary` | Descriptions, table cells, secondary controls |
| Muted Text / Icons | `#5D626E` | `--text-muted` | Captions, metadata labels, stroke icons |
| Accent Primary | `#1D4ED8` / `#1E40AF` | `--accent-primary` | Focus rings, selected pills, primary links, chart series |
| Semantic Positive | `#15803D` | `--semantic-positive` | Verified check-ins, active pass status, positive charts |
| Highlight / Warning | `#A16207` / `#854D0E` | `--semantic-amber` | Timers, rating stars, neutral sentiment, warning states |
| Destructive / Alert | `#C2410C` / `#9A3412` | `--semantic-vermilion` | 403 banners, negative sentiment, delete/logout actions |
| Hairline Border | `rgba(22, 24, 29, 0.12)` | `--border-hairline` | Single-level surface separation without nested box noise |

### Typography

- **Interface Font:** `Schibsted Grotesk` (`400`–`700`, self-hosted) — neutral architectural geometry
- **Numeric & ID Font:** `JetBrains Mono` (`400`–`700`, self-hosted) with `tabular-nums` for USNs, pass IDs (`REG-*`, `EVT-*`), timestamps, and KPI figures
- **Scale & Ratio:** `h1` `2.75rem–3rem`, `h2` `1.5rem`, `h3` `1.125rem`, `h4` `1rem`, `body` `1rem`, compact UI/meta `0.75rem–0.875rem` (`12px` minimum floor)

### Spacing & Radius

- Base 4px rhythm (`4px`, `8px`, `12px`, `16px`, `20px`, `24px`, `32px`, `48px`, `64px`)
- Buttons & inputs: `8px` (`rounded-[8px]`), equal sibling heights (`44px` landing CTAs, `36px` workspace actions, `32px` compact header controls)
- Outer cards / preview panels: `12px–16px` radius with `20px` internal padding (`1px` hairline dividers instead of nested bordered cards)

### Icons & Assets

- Single unified vector set: `24x24` `stroke-width="1.5"` Lucide-geometry inline SVG icons (`w-4 h-4` default), colored via muted/secondary/primary text roles
- Zero emojis as UI icons; zero empty `<img src="">` placeholders

### Interaction, Async & Motion

- `cursor: pointer` on all buttons, selects, and interactive rows; `opacity: 0.5; cursor: not-allowed` on disabled controls
- Visible `2px` `#4c8bf5` `:focus-visible` ring and `Escape` key dismissal on modals
- Async views (`#events-grid`, `#tickets-list`, `#attendance-log-table`, `#admin-pricing-rules-table`) show `animate-pulse` skeleton placeholders while fetching
- Single deceleration curve `cubic-bezier(0.22, 1, 0.36, 1)` (`150ms` state transitions), respecting `prefers-reduced-motion: reduce`

---

## Pre-Delivery Checklist

- [x] No emojis used as UI icons (unified SVG icon system)
- [x] `cursor: pointer` and disabled styling on interactive controls
- [x] Hover states with `150ms` transitions and zero layout-shifting scale jumps
- [x] Contrast >= 4.5:1 for body and muted metadata text on dark Ink surfaces
- [x] Visible `:focus-visible` ring and keyboard `Escape` modal dismissal
- [x] `prefers-reduced-motion` disables decorative/skeleton pulsing animations
- [x] Responsive across `390px` mobile and `1280px` desktop with zero horizontal overflow
- [x] Fixed header `64px` paired cleanly with `top-16` sticky tab bar
