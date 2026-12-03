#!/usr/bin/env python3
"""Export AuroraView brand SVG masters to multi-resolution PNG/ICO assets and sync repo targets.

Usage:
    vx uv run --with resvg-py --with pillow python scripts/export_brand_assets.py
"""

from __future__ import annotations

import io
import shutil
from pathlib import Path

import resvg_py
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BRAND_DIR = ROOT / "assets" / "brand"
EXPORTS_DIR = BRAND_DIR / "exports"

APPICON_SVG = BRAND_DIR / "auroraview-appicon.svg"
FAVICON_SVG = BRAND_DIR / "auroraview-favicon.svg"
HORIZONTAL_DARK_SVG = BRAND_DIR / "auroraview-logo-horizontal-dark.svg"
HORIZONTAL_LIGHT_SVG = BRAND_DIR / "auroraview-logo-horizontal-light.svg"
STACKED_DARK_SVG = BRAND_DIR / "auroraview-logo-stacked-dark.svg"
STACKED_LIGHT_SVG = BRAND_DIR / "auroraview-logo-stacked-light.svg"
SOCIAL_BANNER_SVG = BRAND_DIR / "auroraview-social-banner.svg"
ARCH_DARK_SVG = BRAND_DIR / "auroraview-architecture-dark.svg"
ARCH_LIGHT_SVG = BRAND_DIR / "auroraview-architecture-light.svg"

ICON_SIZES = [16, 24, 32, 48, 64, 128, 256, 512, 1024]
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def render_svg_bytes(svg_path: Path, width: int, height: int) -> bytes:
    """Render an SVG file to PNG bytes at exact width x height."""
    return resvg_py.svg_to_bytes(
        svg_path=str(svg_path),
        width=width,
        height=height,
    )


def write_png(svg_path: Path, out_path: Path, width: int, height: int) -> None:
    """Render SVG and write PNG file."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    png_bytes = render_svg_bytes(svg_path, width, height)
    out_path.write_bytes(png_bytes)
    print(f"  [PNG] {out_path.relative_to(ROOT)} ({width}x{height})")


def build_multi_res_ico(out_path: Path) -> None:
    """Build a multi-resolution Windows .ico using optical small-size SVG for <=32px."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    images = []
    for size in ICO_SIZES:
        src = FAVICON_SVG if size <= 32 else APPICON_SVG
        png_bytes = render_svg_bytes(src, size, size)
        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        images.append(img)

    # Save with largest frame first and append all other exact resolutions
    largest = images[-1]
    largest.save(
        out_path,
        format="ICO",
        sizes=[(s, s) for s in ICO_SIZES],
        append_images=images[:-1],
    )
    print(f"  [ICO] {out_path.relative_to(ROOT)} (sizes: {ICO_SIZES})")


def copy_asset(src: Path, dst: Path) -> None:
    """Copy a file to destination, creating parent directories."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    print(f"  [SYNC] {dst.relative_to(ROOT)}")


def main() -> None:
    print("Exporting AuroraView v2 brand assets...")
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Multi-resolution icon PNGs (optical favicon master for <=32px, full appicon for >=48px)
    for size in ICON_SIZES:
        src = FAVICON_SVG if size <= 32 else APPICON_SVG
        write_png(src, EXPORTS_DIR / f"auroraview-icon-{size}.png", size, size)

    # 2. Apple touch icon (180x180)
    write_png(APPICON_SVG, EXPORTS_DIR / "apple-touch-icon.png", 180, 180)

    # 3. Multi-resolution Windows ICO
    ico_master = EXPORTS_DIR / "auroraview.ico"
    build_multi_res_ico(ico_master)

    # 4. Horizontal & stacked lockup PNGs (2x retina)
    write_png(HORIZONTAL_DARK_SVG, EXPORTS_DIR / "auroraview-logo-horizontal-dark.png", 1360, 320)
    write_png(HORIZONTAL_LIGHT_SVG, EXPORTS_DIR / "auroraview-logo-horizontal-light.png", 1360, 320)
    write_png(STACKED_DARK_SVG, EXPORTS_DIR / "auroraview-logo-stacked-dark.png", 920, 720)
    write_png(STACKED_LIGHT_SVG, EXPORTS_DIR / "auroraview-logo-stacked-light.png", 920, 720)

    # 5. GitHub Social Preview banner (1280x640) & Architecture diagrams (2x retina)
    write_png(SOCIAL_BANNER_SVG, EXPORTS_DIR / "auroraview-social-banner.png", 1280, 640)
    write_png(ARCH_DARK_SVG, EXPORTS_DIR / "auroraview-architecture-dark.png", 1680, 1140)
    write_png(ARCH_LIGHT_SVG, EXPORTS_DIR / "auroraview-architecture-light.png", 1680, 1140)

    # 6. Sync runtime, docs, and gallery icon targets across the repository
    print("Syncing assets across repository...")
    sync_pairs = [
        # assets/icons/ (used by Rust crates, packager, CLI, tray)
        (EXPORTS_DIR / "auroraview-icon-32.png", ROOT / "assets" / "icons" / "auroraview-32.png"),
        (EXPORTS_DIR / "auroraview-icon-64.png", ROOT / "assets" / "icons" / "auroraview-64.png"),
        (EXPORTS_DIR / "auroraview-icon-256.png", ROOT / "assets" / "icons" / "auroraview-256.png"),
        (ico_master, ROOT / "assets" / "icons" / "auroraview.ico"),
        (
            EXPORTS_DIR / "auroraview-logo-horizontal-light.png",
            ROOT / "assets" / "icons" / "auroraview-logo-text.png",
        ),
        # assets/images/
        (
            EXPORTS_DIR / "auroraview-icon-512.png",
            ROOT / "assets" / "images" / "auroraview-logo.png",
        ),
        (
            EXPORTS_DIR / "auroraview-logo-horizontal-light.png",
            ROOT / "assets" / "images" / "auroraview-logo-text.png",
        ),
        # crates/auroraview-desktop/assets/icons/
        (
            EXPORTS_DIR / "auroraview-icon-32.png",
            ROOT / "crates" / "auroraview-desktop" / "assets" / "icons" / "auroraview-32.png",
        ),
        # docs/public/ (VitePress site)
        (EXPORTS_DIR / "auroraview-icon-512.png", ROOT / "docs" / "public" / "logo.png"),
        (APPICON_SVG, ROOT / "docs" / "public" / "logo.svg"),
        (FAVICON_SVG, ROOT / "docs" / "public" / "favicon.svg"),
        (ico_master, ROOT / "docs" / "public" / "favicon.ico"),
        # gallery/public/ (Gallery app)
        (
            EXPORTS_DIR / "auroraview-icon-256.png",
            ROOT / "gallery" / "public" / "auroraview-logo.png",
        ),
        (FAVICON_SVG, ROOT / "gallery" / "public" / "logo.svg"),
        (ico_master, ROOT / "gallery" / "public" / "favicon.ico"),
    ]
    for src, dst in sync_pairs:
        copy_asset(src, dst)

    print("Done.")


if __name__ == "__main__":
    main()
