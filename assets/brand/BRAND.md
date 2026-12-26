# AuroraView Brand & Logo Guidelines (v2)

> **Single Source of Truth**: All AuroraView brand assets are authored as lossless SVG masters in `assets/brand/` and rasterized deterministically via `scripts/export_brand_assets.py`.

## Design Concept — Aurora Aperture (v2)

AuroraView v2 evolves the original geometric flat-top **A** and aurora spectrum into a crisp, scalable **WebView Aperture** emblem:

- **Midnight Aurora Viewport**: Rounded squircle (`rx = 112 / 512`) with a luminous aurora gradient border ensures crisp, high-contrast legibility on both light (`#FFFFFF`) and dark (`#0D1117`) surfaces.
- **Flat-Top Geometric A**: Preserves the signature flat-top silhouette from v1, paired with a flowing aurora ribbon crossbar.
- **Window Dots**: Three subtle aurora dots (`#5EEAD4`, `#38BDF8`, `#A855F7`) anchor the WebView / desktop window identity at standard sizes (`>= 48px`), while `auroraview-favicon.svg` provides an optically bolder variant for small sizes (`16px–32px`).

## Color Tokens

| Role | Hex | Usage |
|------|-----|-------|
| Aurora Mint | `#5EEAD4` / `#2DD4BF` | Primary gradient start, highlight dot |
| Aurora Cyan | `#38BDF8` / `#0EA5E9` | Gradient midpoint, active accent |
| Aurora Indigo | `#6366F1` / `#818CF8` | Depth transition |
| Aurora Violet | `#A855F7` / `#8B5CF6` | Primary gradient end |
| Midnight Base | `#0B1120` → `#1E1B4B` | App icon container fill |
| Wordmark (Dark Theme) | `#F8FAFC` | `AURORA` on dark surfaces |
| Wordmark (Light Theme) | `#0F172A` | `AURORA` on light surfaces |

## Official Tagline

```
Rust-Powered WebView for Python & DCC
```

## Asset Matrix

| File | Purpose | Target Platforms / Scenarios |
|------|---------|------------------------------|
| `auroraview-appicon.svg` | Primary icon master | Desktop apps, Docs hero, Gallery, Avatars (`>= 48px`) |
| `auroraview-favicon.svg` | Optical small-size icon | Taskbar `16/24/32px`, System Tray, Browser Favicon |
| `auroraview-mark.svg` | Borderless pure A mark | Inline badges, stickers, transparent overlays |
| `auroraview-mono-dark.svg` | Single-color `#0F172A` | Light print, watermarks, monochrome docs |
| `auroraview-mono-light.svg` | Single-color `#F8FAFC` | Dark print, watermarks, dark overlays |
| `auroraview-logo-horizontal-dark.svg` | Dark horizontal lockup | GitHub README dark mode, dark docs navbar, banners |
| `auroraview-logo-horizontal-light.svg` | Light horizontal lockup | GitHub README light mode, light docs navbar, slides |
| `auroraview-logo-stacked-dark.svg` | Dark vertical lockup | Dark slide decks, posters, cover cards |
| `auroraview-logo-stacked-light.svg` | Light vertical lockup | Light slide decks, print covers, PyPI |
| `auroraview-social-banner.svg` | 1280×640 promo card | GitHub Social Preview, release announcements |

## Regenerating All Raster Assets

Never edit exported PNG/ICO files manually. Edit the SVG masters in `assets/brand/` and run:

```bash
vx uv run --with resvg-py --with pillow python scripts/export_brand_assets.py
```

This automatically regenerates:
- Multi-resolution PNGs (`16`, `24`, `32`, `48`, `64`, `128`, `256`, `512`, `1024`) in `assets/brand/exports/`
- Multi-resolution Windows `auroraview.ico` (`16, 24, 32, 48, 64, 128, 256`)
- `apple-touch-icon.png` (`180×180`), horizontal/stacked PNGs, and `social-banner.png` (`1280×640`)
- Synced runtime & documentation icons in `assets/icons/`, `assets/images/`, `crates/auroraview-desktop/assets/icons/`, `docs/public/`, and the independent [Gallery](https://github.com/try-auroraview/auroraview-gallery) checkout
