---
name: Audio Scrobbler App
description: A self-hosted, full-stack application for tracking, analysing, and sharing your music listening history.
colors:
  primary: "#0066FF"
  neutral-bg: "#F7F7F7"
  surface: "#FFFFFF"
  border: "#E5E5E5"
  text-primary: "#111111"
  text-secondary: "#888888"
typography:
  display:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "clamp(2rem, 5vw, 3.5rem)"
    fontWeight: 600
    lineHeight: 1.1
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: "8px"
  md: "12px"
spacing:
  sm: "8px"
  md: "16px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: "8px 16px"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.md}"
    padding: "16px"
---

# Design System: Audio Scrobbler App

## Overview

**Creative North Star: "The Focused Utility"**

A highly functional, data-dense interface inspired by productivity tools like Linear, Notion, and iOS Settings. The aesthetic is strictly flat and utilitarian, prioritising clarity, information density, and speed over decoration.

## Colors

A reductive, monochromatic palette anchored by a customisable signature accent colour.

### Primary & Accent Palette
Users can personalise their signature accent colour in *Settings → General*. The palette consists of 8 curated song-title presets that dynamically customise the primary colour token (`--color-primary`, `--color-accent`) and all derived shades via modern CSS `color-mix()`:
- **Blue Monday** (`#0066FF`, New Order - Default)
- **Green Eyes** (`#117A37`, Coldplay - tuned for WCAG AA ≥ 4.5:1 contrast)
- **Red Red Wine** (`#D11640`, UB40 - tuned for WCAG AA ≥ 4.5:1 contrast)
- **Purple Rain** (`#7C3AED`, Prince)
- **Fool's Gold** (`#B45309`, The Stone Roses - tuned for WCAG AA ≥ 4.5:1 contrast)
- **Paint It Black** (`#475569`, The Rolling Stones - slate)
- **Pretty in Pink** (`#BE185D`, The Psychedelic Furs - tuned for WCAG AA ≥ 4.5:1 contrast)
- **Orange Crush** (`#C2410C`, R.E.M. - tuned for WCAG AA ≥ 4.5:1 contrast)

### Neutral
- **Off-White Background** (#F7F7F7): The canvas for all views.
- **White Surface** (#FFFFFF): Used for cards and content containers.
- **Hairline Border** (#E5E5E5): Used for the 0.5px borders separating elements.
- **Primary Text** (#111111): High contrast text for readability.
- **Secondary Text** (#888888): Muted grey for metadata, timestamps, and secondary lists.

### Named Rules
**The One Voice Rule.** The blue accent is used sparingly (≤5% of any screen). Its rarity is the point, signalling only actionable elements or primary data points.

## Typography

**Display Font:** Inter (with system sans-serif fallback)
**Body Font:** Inter (with system sans-serif fallback)

**Character:** Clean, legible, and unopinionated. The typography gets out of the way of the data.

### Hierarchy
- **Display** (600, clamp(2rem, 5vw, 3.5rem), 1.1): Page titles and primary charts.
- **Headline** (500, 20px, 1.3): Section headers and card titles.
- **Body** (400, 14px, 1.5): General interface text and list rows.
- **Label** (500, 12px, 1.4): Metadata and secondary information.

## Layout

Compact and structured. Uses a strict grid to maintain alignment across dense data views, maximising vertical space for lists.

## Elevation & Depth

No shadows, no gradients, no tonal layering. Depth is established purely through contrast and 0.5px hairline borders separating white cards from the off-white background.

### Named Rules
**The Flat-By-Default Rule.** Shadows and gradients are strictly prohibited. Depth is conveyed via structural borders.

## Shapes

Utilitarian geometric forms. 
- **Cards and Containers:** 8px to 12px rounded corners.
- **Borders:** 0.5px hairlines.

## Components

### Buttons
- **Shape:** 8px radius.
- **Primary:** Blue accent with white text.

### Cards / Containers
- **Corner Style:** 12px radius.
- **Background:** White surface.
- **Border:** 0.5px hairline border.
- **Shadow Strategy:** None.
- **Internal Padding:** 16px.

### Lists
- **Style:** Compact rows with minimal padding to maximise data density. Muted grey secondary text for metadata.

### Navigation
- **Style:** Segmented tabs instead of dropdown menus for faster spatial memory and less interaction overhead.
- **Icons:** Outline style exclusively.

## Do's and Don'ts

### Do:
- **Do** use segmented tabs for view switching.
- **Do** use outline icons for all iconography.
- **Do** keep list rows compact to show more scrobbles at once.
- **Do** use a 0.5px border for dividing content and framing cards.

### Don't:
- **Don't** use any box-shadows or drop-shadows (Exception: `RetroJukebox.module.css` which is intentionally skeuomorphic).
- **Don't** use gradients anywhere in the UI (Exception: `RetroJukebox.module.css`).
- **Don't** use dropdown menus for primary navigation or filtering where segmented tabs could fit.
- **Don't** modify or restyle `RetroJukebox.jsx` or `RetroJukebox.module.css` during global theme/accent restyles.

## Year Wrapped (deliberate exception)

The Year Wrapped story (`frontend/src/components/wrapped/`) is a celebratory, shareable surface, so it is allowed to be bolder than the rest of the app. It stays flat (no gradients, no shadows) and keeps the 0.5px hairlines, but:

- It has its own **fixed palette**: near-black `#121417`, warm paper `#f3efe6`, and the person's accent colour. It deliberately ignores light/dark mode and the skins, so the story and the picture people share look the same for everyone. All 8 accent presets work because the accent is only used for shapes, bars, covers and highlights, and text is always ink or paper (or on-accent, large and bold only).
- It uses **bold flat decoration**: accent-coloured stripes, rings, dots and arcs behind the text, headings set in solid boxes, and oversized numbers.
- Its two parts are told apart by background: **Part 1 (music)** is near-black, **Part 2 (gigs)** is paper, and each part opens with an accent-coloured title card.
- Cover art and artist pictures are shown wherever a list names them; names are always shown in full (no truncation).

The banner and the year cards on Reports are normal themed UI and follow the usual rules.

## Skins

The application architecture supports selectable visual skins built on a unified skins framework:

- **Classic:** The focused, utilitarian base described in this document. Always remains pixel-identical across releases. Unscoped styles in `frontend/src/styles.css`. It is the base layer every skin builds on, and a choice in Settings, but no longer the default skin.
- **Sleeve (Idea B):** An album-led, immersive dark aesthetic dynamically derived from artwork dominant colours. Detailed in [`docs/design/sleeve-skin.md`](docs/design/sleeve-skin.md). Scoped under `[data-skin="sleeve"]`.
- **Timeline (Idea A, the default for new accounts since v0.57.0):** A calm, data-first vertical rail of plays with quiet gaps and hourly charts. Detailed in [`docs/design/timeline-skin.md`](docs/design/timeline-skin.md). Scoped under `[data-skin="timeline"]`.

All skins adhere to the core design system rules:
- **Flat-By-Default:** Zero gradients and zero box-shadows across all skin stylesheets.
- **Token Contract:** Every skin must map the required semantic tokens in `frontend/src/skins/tokens.contract.js`.
- **Protected Code:** The Retro Jukebox (`RetroJukebox.jsx` and `RetroJukebox.module.css`) is protected and remains untouched in all skins.
- **Framework Spec:** Architectural invariants and governance are defined in [`docs/design/skins-framework.md`](docs/design/skins-framework.md).



