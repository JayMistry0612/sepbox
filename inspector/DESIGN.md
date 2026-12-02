# SEPBox Inspector — Workbench Design Contract

> **Scope:** Authoritative visual and component specification for `inspector/`. Every Stage 1 and Stage 2 change must conform to this contract.

---

## 1. Reference Density & Structural Philosophy

- **Reference Aesthetics:** Vercel Logs / Stripe Workbench.
- **High-Density Scannability:** Compact control heights (`28px` segmented controls, `44px` top telemetry bar, tight tabular rows) with zero decorative filler.
- **Hairline Structural Borders:** Use crisp `1px` borders (`#222228` subtle, `#2E2E36` strong) to divide panes, panels, and interactive controls. Zero drop-shadow card stacks.
- **Sharp Geometry:** Tight radii (`3px`–`6px` / `rounded-sm`–`rounded-md`). Never use `rounded-2xl` or pill-heavy SaaS bloat.

---

## 2. Color Tokens

Defined in `src/app/globals.css` via Tailwind v4 `@theme inline`.

### Surfaces
| Token | Hex | Tailwind Class | Usage |
| :--- | :--- | :--- | :--- |
| Canvas | `#09090B` | `bg-canvas` | App root background, top telemetry bar, deep code blocks |
| Panel | `#111114` | `bg-panel` | Primary pane containers, table surfaces, dialogs |
| Elevated / Hover | `#18181C` | `bg-elevated` / `hover:bg-elevated` | Active tabs, row hover, interactive pills, control inputs |

### Borders
| Token | Hex | Tailwind Class | Usage |
| :--- | :--- | :--- | :--- |
| Subtle Border | `#222228` | `border-border-subtle` | Pane dividers, table row hairlines, resting buttons/inputs |
| Strong Border | `#2E2E36` | `border-border-strong` | Hover/focus borders, active tab triggers, dialog frames |

### Text
| Token | Hex | Tailwind Class | Usage |
| :--- | :--- | :--- | :--- |
| Primary | `#F2F2EE` | `text-text-primary` | Headings, active labels, endpoint paths, primary values |
| Secondary | `#A1A1AA` | `text-text-secondary` | Supporting copy, inactive tabs, latencies, secondary metadata |
| Muted | `#63636E` | `text-text-muted` | Section micro-labels, timestamps, idle indicators, placeholders |

### Brand & Semantic Status
| Token | Hex | Tailwind Class | Usage |
| :--- | :--- | :--- | :--- |
| Brand Accent | `#C85228` | `bg-accent` / `text-accent` | SEPBox cube mark, primary brand highlights, active switches |
| Brand Accent Hover | `#F27A4B` | `hover:bg-accent-hover` | Interactive hover states on brand-accented controls |
| 2xx Success | `#10B981` | `text-status-2xx` | `2xx` HTTP codes, `LIVE ENGINE` indicator, healthy webhooks |
| 4xx / Chaos Armed | `#F59E0B` | `text-status-4xx` / `text-chaos-armed` | `4xx` HTTP codes, Chaos `ARMED` state, sandbox warnings |
| 5xx Error | `#EF4444` | `text-status-5xx` | `5xx` HTTP codes, failed webhook deliveries, error counts |

---

## 3. Typography

- **UI Chrome:** `Geist` (`--font-geist`, mapped to `font-sans`) for navigation, labels, controls, and descriptions.
- **Technical Data:** `JetBrains Mono` (`--font-jetbrains-mono`, mapped to `font-mono`) with `font-variant-numeric: tabular-nums` (`.mono-data` / `.tabular-nums`) for:
  - HTTP methods & status codes
  - Request latencies & timestamps
  - `X-Request-ID` & UUIDs
  - Stellar `G...` signing keys & `C...` Soroban contract IDs
  - JSON payloads, TOML output, and cURL commands

---

## 4. Component Primitives

All interactive primitives must use **Radix UI** + **`lucide-react`** (`14px`–`16px`, `strokeWidth={1.75}`):
- **Switches:** `@radix-ui/react-switch` (`src/components/Switch.tsx`) — compact `16px × 28px` track.
- **Segmented Controls / Tabs:** `@radix-ui/react-tabs` (`src/components/SegmentedControl.tsx`) — `h-7` (`28px`) container with `1px` border.
- **Sliders:** `@radix-ui/react-slider` (`src/components/Slider.tsx`) — hairline `2px` track, `12px` crisp thumb.
- **Modals & Drawers:** `@radix-ui/react-dialog` (`src/components/ProbeModal.tsx`, `src/components/RequestDrawer.tsx`) — accessible focus trap, `Esc` dismiss, `1px` border, opaque `#09090B/80` scrim (no heavy blur).
- **Tooltips:** `@radix-ui/react-tooltip` for compact badge/contract metadata hints.
- **Brand Mark Only:** Only the SEPBox isometric cube mark (`SepboxCubeMark` in `src/components/Icons.tsx`) may be rendered as a custom inline SVG.

---

## 5. Banned Anti-Patterns

- **No floating KPI stat card strips** (all top-level metrics live inline inside the `44px` telemetry bar).
- **No purple, cyan, or neon gradients** anywhere in backgrounds, buttons, or borders.
- **No glowing borders or heavy drop shadows** (`shadow-xl`, `box-shadow` glows).
- **No `rounded-2xl` bloat** on containers or cards.
- **No hand-rolled raw `<div>` modals, `<input type="range">` sliders, raw `role="switch"` buttons, or custom inline SVG UI icons.**
