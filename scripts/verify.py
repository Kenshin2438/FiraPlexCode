#!/usr/bin/env python3
"""Verify every expected Stage 2 face for the selected Nerd Font variant(s).

Checks canonical names, style metadata, UPM, icon coverage and FiraCode's
contextual ligatures. With the dev dependency uharfbuzz installed, also checks
that representative operators actually shape with default OpenType features.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

from _common import (
    STAGE2_DIR,
    STYLES,
    is_fixed_pitch,
    load_config,
    make_logger,
    resolve_variants,
    stage2_font,
    variant_family,
    variant_ids,
)

try:
    import uharfbuzz as hb
except ImportError:
    hb = None

log = make_logger("verify")

TARGET_UPM = 1950
# Nerd Fonts' Custom C icon (BMP) and Material Design vector-square (Plane 15).
REQUIRED_ICONS = (0xE61E, 0xF0001)
LIGATURE_MARKERS = {"--": "hyphen_hyphen.liga", "==": "equal_equal.liga"}


def verify_ligatures(font: TTFont, path: Path, errors: list[str]) -> None:
    if "GSUB" not in font:
        errors.append("missing GSUB table - ligatures cannot work")
        return
    gsub = font["GSUB"].table
    features = gsub.FeatureList.FeatureRecord if gsub.FeatureList else []
    lookups = [
        index
        for record in features
        if record.FeatureTag == "calt"
        for index in record.Feature.LookupListIndex
    ]
    lookup_count = len(gsub.LookupList.Lookup) if gsub.LookupList else 0
    if not lookups or any(not 0 <= index < lookup_count for index in lookups):
        errors.append("GSUB 'calt' feature missing valid lookups")
    missing = set(LIGATURE_MARKERS.values()) - set(font.getGlyphOrder())
    if missing:
        errors.append(f"missing ligature glyphs: {', '.join(sorted(missing))}")
    if hb is None or not lookups or missing:
        return

    hb_font = hb.Font(hb.Face(path.read_bytes()))

    def shape(text: str, features: dict[str, bool]) -> set[int]:
        # Include Latin letters so HarfBuzz shapes the operator in a text run.
        buffer = hb.Buffer()
        buffer.add_str(f"a {text} b")
        buffer.guess_segment_properties()
        hb.shape(hb_font, buffer, features)
        return {info.codepoint for info in buffer.glyph_infos}

    for text, marker in LIGATURE_MARKERS.items():
        gid = font.getGlyphID(marker)
        if gid not in shape(text, {}) or gid in shape(text, {"calt": False}):
            errors.append(f"HarfBuzz did not shape {text!r} to {marker!r} only with default calt")


def verify_one(path: Path, family: str, style_key: str, fixed_pitch: bool) -> list[str]:
    """Return all detected problems in one expected TTF face."""
    errors: list[str] = []
    style = STYLES[style_key]

    def expect(label: str, actual, expected) -> None:
        if actual != expected:
            errors.append(f"{label}={actual!r}, expected {expected!r}")

    try:
        with TTFont(path) as font:
            expect("container flavor", font.flavor, None)
            if "glyf" not in font or "loca" not in font:
                errors.append("missing TrueType outline tables")
            names = {
                1: family,
                2: style.subfamily,
                4: f"{family} {style.subfamily}",
                6: f"{family.replace(' ', '')}-{style.ps_subfamily}",
                16: family,
                17: style.subfamily,
            }
            for name_id, value in names.items():
                record = font["name"].getName(name_id, 3, 1, 0x409)
                expect(f"Windows name[{name_id}]", record.toUnicode() if record else None, value)

            os2, head, post = font["OS/2"], font["head"], font["post"]
            expect("OS/2.usWeightClass", os2.usWeightClass, 700 if style.is_bold else 400)
            expect("head.unitsPerEm", head.unitsPerEm, TARGET_UPM)
            expect("post.italicAngle", post.italicAngle, style.italic_angle)
            expect("post.isFixedPitch", bool(post.isFixedPitch), fixed_pitch)
            for bit, label, expected in (
                (0, "italic", style.is_italic),
                (5, "bold", style.is_bold),
                (6, "regular", not (style.is_bold or style.is_italic)),
                (9, "oblique", False),
            ):
                expect(f"OS/2.fsSelection {label}", bool(os2.fsSelection & (1 << bit)), expected)
            expect("head.macStyle bold", bool(head.macStyle & 1), style.is_bold)
            expect("head.macStyle italic", bool(head.macStyle & 2), style.is_italic)

            cmap = font.getBestCmap() or {}
            for codepoint in REQUIRED_ICONS:
                if cmap.get(codepoint, ".notdef") == ".notdef":
                    errors.append(f"missing Nerd Fonts icon U+{codepoint:04X}")
            verify_ligatures(font, path, errors)
    except Exception as exc:
        errors.append(f"could not verify font: {exc}")
    return errors


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=[*variant_ids(cfg), "all"], default="all")
    parser.add_argument("--dir", type=Path, default=STAGE2_DIR, help="Stage 2 TTF directory.")
    args = parser.parse_args()

    selected = resolve_variants(cfg, args.variant)
    if not selected:
        log("no configured variants to verify")
        return 1
    if hb is None:
        log("uharfbuzz not installed; skipping the shaping check (install dev dependencies)")

    failed = 0
    for variant in selected:
        for style_key, style in STYLES.items():
            path = stage2_font(args.dir, cfg, variant, style_key)
            if not path.is_file() or path.stat().st_size == 0:
                errors = ["missing or empty expected TTF"]
            else:
                errors = verify_one(
                    path, variant_family(cfg, variant), style_key, is_fixed_pitch(variant, style)
                )
            if errors:
                failed += 1
                log(f"FAIL  {path}")
                for error in errors:
                    log(f"        - {error}")
            else:
                log(f"ok    {path}")

    count = len(selected) * len(STYLES)
    if failed:
        log(f"{failed} of {count} expected TTFs failed verification")
        return 1
    log(f"all {count} TTFs passed verification")
    return 0


if __name__ == "__main__":
    sys.exit(main())
